"""Tráfico simulado de las aplicaciones del CSC para el módulo APM de Zabbix (trazas, métricas y logs OpenTelemetry).

Cada operación genera una traza con sus llamadas internas (portal → API → CAD → base de datos, VMS → grabación, etc.).
La latencia y los errores siguen a las fallas activas en Zabbix: si el CAD o su base de datos tienen un problema, sus
trazas se vuelven lentas o fallan. Todo es ficticio; se envía por OTLP al proxy del CSC.
"""
import logging
import os
import random
import threading
import time
from contextlib import contextmanager

from opentelemetry import metrics, trace
from opentelemetry._logs import set_logger_provider
from opentelemetry.exporter.otlp.proto.grpc._log_exporter import OTLPLogExporter
from opentelemetry.exporter.otlp.proto.grpc.metric_exporter import OTLPMetricExporter
from opentelemetry.exporter.otlp.proto.grpc.trace_exporter import OTLPSpanExporter
from opentelemetry.sdk._logs import LoggerProvider, LoggingHandler
from opentelemetry.sdk._logs.export import BatchLogRecordProcessor
from opentelemetry.sdk.metrics import MeterProvider
from opentelemetry.sdk.metrics.export import PeriodicExportingMetricReader
from opentelemetry.sdk.resources import Resource
from opentelemetry.sdk.trace import TracerProvider
from opentelemetry.sdk.trace.export import BatchSpanProcessor
from opentelemetry.trace import SpanKind, Status, StatusCode

OPERACIONES_POR_S = 3
TRABAJADORES = 4
CONSULTA_FALLAS_S = 30
ENVIO_METRICAS_S = 30
VELOCIDAD = float(os.environ.get("APM_VELOCIDAD", "1"))      # las pruebas lo suben para no esperar

# servicio → host de Zabbix cuyos problemas lo afectan
SERVICIOS = {
    "portal-ciudadano": "APP-PORTAL", "api-gateway": "APP-API", "cad-despacho": "APP-CAD",
    "bd-incidentes": "DB-INCIDENTES-01", "notificaciones": "APP-NOTIF", "vms-gestion": "SRV-VMS-MGMT",
    "vms-grabacion": "SRV-VMS-REC-01", "lpr-analitica": "SRV-LPR-01", "bd-placas": "DB-LPR-01",
    "integracion-ecu911": "SIS-ECU911-IBARRA",
}


def log(*a):
    print("[apm]", *a, flush=True)


# ------------------------------------------------------------------ estado de las fallas
class Salud:
    """Factor de lentitud y probabilidad de error de cada servicio según los problemas abiertos en Zabbix."""

    def __init__(self):
        self.estado = {}

    def actualizar(self, problemas):
        """problemas: {host: [(nombre, severidad)]}"""
        nuevo = {}
        for servicio, host in SERVICIOS.items():
            ps = problemas.get(host, [])
            caida = any(s >= 4 for _, s in ps)
            lenta = any(s in (2, 3) for _, s in ps)
            nuevo[servicio] = (6.0 if caida else 3.0 if lenta else 1.0, 0.6 if caida else 0.08 if lenta else 0.005)
        self.estado = nuevo

    def de(self, servicio):
        return self.estado.get(servicio, (1.0, 0.005))


def problemas_por_host(api):
    """{host: [(problema, severidad)]} de los triggers en problema de los hosts de las aplicaciones."""
    trs = api.call("trigger.get", {"filter": {"value": 1, "host": list(SERVICIOS.values())}, "monitored": True,
                                   "output": ["description", "priority"], "expandDescription": True, "selectHosts": ["host"]})
    out = {}
    for t in trs:
        for h in t["hosts"]:
            out.setdefault(h["host"], []).append((t["description"], int(t["priority"])))
    return out


# ------------------------------------------------------------------ telemetría
class Telemetria:
    """Un proveedor de trazas, métricas y logs por servicio (cada servicio es un recurso OpenTelemetry distinto)."""

    def __init__(self, destino):
        self.trazadores, self.metricas, self.logs = {}, {}, {}
        for servicio, host in SERVICIOS.items():
            rec = Resource.create({"service.name": servicio, "service.namespace": "csc-ibarra", "deployment.environment": "laboratorio",
                                   "host.name": host, "service.version": "2026.12"})
            tp = TracerProvider(resource=rec)
            tp.add_span_processor(BatchSpanProcessor(OTLPSpanExporter(endpoint=destino, insecure=True)))
            mp = MeterProvider(resource=rec, metric_readers=[PeriodicExportingMetricReader(
                OTLPMetricExporter(endpoint=destino, insecure=True), export_interval_millis=ENVIO_METRICAS_S * 1000)])
            lp = LoggerProvider(resource=rec)
            lp.add_log_record_processor(BatchLogRecordProcessor(OTLPLogExporter(endpoint=destino, insecure=True)))
            registro = logging.getLogger(servicio)
            registro.setLevel(logging.INFO)
            registro.propagate = False
            registro.addHandler(LoggingHandler(logger_provider=lp))
            medidor = mp.get_meter("csc-ibarra")
            self.trazadores[servicio] = tp.get_tracer("csc-ibarra")
            self.logs[servicio] = registro
            self.metricas[servicio] = {
                "duracion": medidor.create_histogram("http.server.request.duration", unit="s", description="Duración de las peticiones"),
                "errores": medidor.create_counter("csc.peticiones.errores", description="Peticiones con error"),
            }


class Simulador:
    def __init__(self, tel, salud, rnd=None):
        self.tel, self.salud, self.rnd = tel, salud, rnd or random.Random()

    @contextmanager
    def tramo(self, servicio, nombre, base_ms, tipo=SpanKind.INTERNAL, **atributos):
        """Un tramo de la traza: espera el tiempo simulado y marca error según la salud del servicio."""
        lento, p_error = self.salud.de(servicio)
        with self.tel.trazadores[servicio].start_as_current_span(nombre, kind=tipo, attributes=atributos) as s:
            t0 = time.time()
            yield s
            time.sleep(max(0.001, self.rnd.lognormvariate(0, 0.35) * base_ms * lento / 1000 / VELOCIDAD))
            fallo = self.rnd.random() < p_error
            if fallo:
                s.set_status(Status(StatusCode.ERROR, "tiempo de espera agotado" if lento > 2 else "error interno"))
                s.set_attribute("http.response.status_code", 503 if lento > 2 else 500)
            elif tipo == SpanKind.SERVER:
                s.set_attribute("http.response.status_code", 200)
            dur = time.time() - t0
            if tipo == SpanKind.SERVER:
                self._registrar(servicio, nombre, dur, fallo)
            if fallo:
                raise RuntimeError(f"{servicio}: {nombre} falló")

    def _registrar(self, servicio, nombre, dur, fallo):
        m = self.tel.metricas[servicio]
        m["duracion"].record(dur, {"http.route": nombre})
        lg = self.tel.logs[servicio]
        if fallo:
            m["errores"].add(1, {"http.route": nombre})
            lg.error("%s falló tras %.0f ms", nombre, dur * 1000)
        elif dur > 1.0:
            lg.warning("%s lento: %.0f ms", nombre, dur * 1000)
        elif self.rnd.random() < 0.2:
            lg.info("%s atendido en %.0f ms", nombre, dur * 1000)

    # -------------------------------------------- operaciones del CSC
    def alerta_ciudadana(self):
        with self.tramo("portal-ciudadano", "POST /api/alertas", 40, SpanKind.SERVER, **{"http.request.method": "POST", "csc.canal": "botón de pánico"}):
            with self.tramo("api-gateway", "POST /alertas", 15, SpanKind.SERVER):
                with self.tramo("cad-despacho", "crear incidente", 60, SpanKind.SERVER):
                    with self.tramo("bd-incidentes", "INSERT incidentes", 12, SpanKind.CLIENT, **{"db.system": "postgresql"}):
                        pass
                    with self.tramo("notificaciones", "enviar SMS a la unidad", 120, SpanKind.SERVER):
                        pass

    def consulta_operador(self):
        with self.tramo("cad-despacho", "GET /incidentes/activos", 30, SpanKind.SERVER, **{"http.request.method": "GET"}):
            with self.tramo("bd-incidentes", "SELECT incidentes abiertos", 18, SpanKind.CLIENT, **{"db.system": "postgresql"}):
                pass

    def ver_camara(self):
        cam = f"CAM-U{self.rnd.randint(1, 105):03d}"
        with self.tramo("vms-gestion", "GET /camaras/{id}/video", 25, SpanKind.SERVER, **{"csc.camara": cam}):
            with self.tramo("vms-grabacion", "abrir flujo RTSP", 90, SpanKind.CLIENT, **{"csc.camara": cam}):
                pass

    def lectura_placa(self):
        with self.tramo("lpr-analitica", "procesar placa", 70, SpanKind.SERVER):
            with self.tramo("bd-placas", "SELECT lista de alertas", 8, SpanKind.CLIENT, **{"db.system": "postgresql"}):
                pass

    def sincronizar_ecu911(self):
        with self.tramo("cad-despacho", "sincronizar con ECU 911", 20, SpanKind.SERVER):
            with self.tramo("integracion-ecu911", "POST /eventos", 150, SpanKind.CLIENT):
                pass

    def una(self):
        op = self.rnd.choices([self.alerta_ciudadana, self.consulta_operador, self.ver_camara, self.lectura_placa, self.sincronizar_ecu911],
                              [2, 5, 6, 4, 1])[0]
        try:
            op()
        except RuntimeError:
            pass                  # el error ya quedó en la traza, la métrica y el log


def vigilar_fallas(salud):
    from zbx import API, ZabbixError
    import requests
    api = None
    while True:
        try:
            if api is None:
                api = API(os.environ["ZBX_URL"], os.environ.get("ZBX_USER", "Admin"), os.environ["ZBX_PASSWORD"])
                api.wait_ready(log=log)
            salud.actualizar(problemas_por_host(api))
        except (ZabbixError, requests.RequestException, RuntimeError) as e:
            log(f"no se pudo leer las fallas de Zabbix: {e}")
            api = None
        time.sleep(CONSULTA_FALLAS_S)


def trabajar(sim):
    """Operaciones seguidas con pausas aleatorias: entre todos los trabajadores, ~OPERACIONES_POR_S por segundo."""
    while True:
        sim.una()
        time.sleep(sim.rnd.expovariate(OPERACIONES_POR_S / TRABAJADORES))


def main():
    destino = os.environ.get("OTLP_DESTINO", "proxy-csc:4317")
    salud = Salud()
    threading.Thread(target=vigilar_fallas, args=(salud,), daemon=True).start()
    sim = Simulador(Telemetria(destino), salud)
    log(f"enviando trazas, métricas y logs de {len(SERVICIOS)} servicios a {destino}")
    for _ in range(TRABAJADORES):
        threading.Thread(target=trabajar, args=(sim,), daemon=True).start()
    while True:
        time.sleep(60)
        log("activo · servicios afectados: " + (", ".join(s for s, (f, _) in salud.estado.items() if f > 1) or "ninguno"))


if __name__ == "__main__":
    main()
