"""Generador APM: la salud de cada servicio sigue a los problemas de Zabbix y las trazas tienen sus llamadas internas.
Necesita el SDK de OpenTelemetry: se ejecuta en la imagen zabbix-apm."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    from opentelemetry.sdk.trace import TracerProvider
    from opentelemetry.sdk.trace.export import SimpleSpanProcessor
    from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter
    import apm
except ImportError:
    apm = None


class Nulo:
    def __getattr__(self, _):
        return lambda *a, **k: None


@unittest.skipUnless(apm, "sin OpenTelemetry")
class Generador(unittest.TestCase):
    def simulador(self, problemas=None):
        self.exp = InMemorySpanExporter()
        tp = TracerProvider()
        tp.add_span_processor(SimpleSpanProcessor(self.exp))
        tel = type("T", (), {})()
        tel.trazadores = {s: tp.get_tracer("t") for s in apm.SERVICIOS}
        tel.metricas = {s: {"duracion": Nulo(), "errores": Nulo()} for s in apm.SERVICIOS}
        tel.logs = {s: Nulo() for s in apm.SERVICIOS}
        salud = apm.Salud()
        salud.actualizar(problemas or {})
        if not problemas:
            salud.estado = {s: (1.0, 0.0) for s in apm.SERVICIOS}      # sanos: sin errores al azar
        return apm.Simulador(tel, salud, random.Random(1))

    def test_salud_segun_severidad(self):
        s = apm.Salud()
        s.actualizar({"APP-CAD": [("caído", 5)], "DB-INCIDENTES-01": [("lenta", 3)]})
        self.assertEqual((s.de("cad-despacho")[0], s.de("bd-incidentes")[0], s.de("vms-gestion")), (6.0, 3.0, (1.0, 0.005)))

    def test_alerta_ciudadana_recorre_toda_la_cadena(self):
        self.simulador().alerta_ciudadana()
        tramos = {t.name: t for t in self.exp.get_finished_spans()}
        self.assertEqual(set(tramos), {"POST /api/alertas", "POST /alertas", "crear incidente", "INSERT incidentes", "enviar SMS a la unidad"})
        self.assertEqual(len({t.context.trace_id for t in tramos.values()}), 1)
        self.assertEqual(tramos["INSERT incidentes"].parent.span_id, tramos["crear incidente"].context.span_id)

    def test_servicio_caido_produce_errores(self):
        sim = self.simulador({"APP-CAD": [("CAD caído", 5)]})
        for _ in range(20):
            sim.una()
        cad = [t for t in self.exp.get_finished_spans() if t.name in ("crear incidente", "GET /incidentes/activos", "sincronizar con ECU 911")]
        self.assertTrue(cad and any(t.status.status_code.name == "ERROR" for t in cad))


if __name__ == "__main__":
    unittest.main()
