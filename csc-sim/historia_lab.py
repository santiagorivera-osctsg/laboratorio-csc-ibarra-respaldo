"""Historia sintética de una semana para la analítica de video (Zabbix) y el APM (ClickHouse).

    docker compose run --rm csc-sim python historia_lab.py              # 7 días de ambos
    docker compose run --rm csc-sim python historia_lab.py --solo apm   # o: --solo analitica

Solo llena el pasado: se detiene donde empiezan los datos en vivo. La analítica no pasa de 7 días porque TimescaleDB
comprime lo anterior y Zabbix descarta lo que llega a periodos comprimidos.
Las trazas siguen a las fallas que Zabbix registró en las aplicaciones: en esos periodos salen lentas o con errores.
"""
import argparse
import json
import math
import os
import random
import time

import requests

import apm_modelo as am
import plantillas_lab
from zbx import API, send

DIA = 86400
MARGEN_COMPRESION_S = 3600         # la analítica no se acerca al límite de 7 días de TimescaleDB
PASO_ANALITICA_S = 60
FPS_ANALITICA = (0.94, 1.0)        # medido en vivo con ANALITICA_INTERVALO_S = 1,0 (0,97); si cambia el intervalo, ajustar
SEGUNDOS_POR_OPERACION = 20        # una operación cada 20 s de promedio en la historia del APM
LOTE_CH = 20000

# cámara → máximo típico de (personas, bicicletas, vehículos) según su video de muestra
PERFIL = {"CAM-U046": (2, 1, 1), "CAM-U101": (3, 0, 0), "CAM-U071": (1, 0, 0), "CAM-U078": (1, 0, 2)}


def log(*a):
    print("[historia]", *a, flush=True)


def actividad(t):
    """0–1 según la hora del día en Ecuador (UTC−5): poca gente de madrugada, picos a media mañana y a la tarde."""
    h = (t / 3600 - 5) % 24
    return max(0.08, 0.55 + 0.45 * math.sin((h - 7) / 24 * 2 * math.pi) * (1 if 6 <= h <= 22 else 0.3))


# ------------------------------------------------------------------ analítica (Zabbix)
def valores_analitica(cam, t, rnd):
    tope = PERFIL[cam]
    a = actividad(t)
    conteo = [min(m, sum(rnd.random() < a * 0.7 for _ in range(m))) if m else 0 for m in tope]
    return {"csc.ia.estado": 1, "csc.ia.fps": round(rnd.uniform(*FPS_ANALITICA), 2), "csc.ia.personas": conteo[0],
            "csc.ia.bicicletas": conteo[1], "csc.ia.vehiculos": conteo[2]}


def inicio_en_vivo(api, cam):
    it = api.call("item.get", {"host": cam, "filter": {"key_": "csc.ia.estado"}, "output": ["itemid"]})
    h = api.call("history.get", {"itemids": [it[0]["itemid"]], "history": 3, "sortfield": "clock", "sortorder": "ASC", "limit": 1}) if it else []
    return int(h[0]["clock"]) if h else int(time.time())


def analitica(api, dias, rnd):
    desde = int(time.time()) - min(dias * DIA, 7 * DIA - MARGEN_COMPRESION_S)
    servidor = os.environ.get("ZBX_PROXY_CSC", "proxy-csc")
    total = 0
    for cam in plantillas_lab.CAMARAS_IA:
        hasta = inicio_en_vivo(api, cam) - PASO_ANALITICA_S
        vals = [(cam, k, v, t) for t in range(desde, hasta, PASO_ANALITICA_S) for k, v in valores_analitica(cam, t, rnd).items()]
        ok, mal = send(servidor, 10051, vals, lote=2000, timeout=120)
        total += ok
        log(f"analítica {cam}: {ok:,} valores aceptados, {mal:,} rechazados")
    return total


# ------------------------------------------------------------------ APM (ClickHouse)
def fallas_de_aplicaciones(api, desde):
    """{host: [(inicio, fin, severidad)]} de los problemas que Zabbix registró en los hosts de las aplicaciones."""
    hosts = {h["hostid"]: h["host"] for h in api.call("host.get", {"filter": {"host": list(am.SERVICIOS.values())}, "output": ["host"]})}
    evs = api.call("event.get", {"hostids": list(hosts), "time_from": desde, "value": 1, "source": 0, "object": 0,
                                 "output": ["eventid", "clock", "r_eventid", "severity"], "selectHosts": ["hostid"]}) if hosts else []
    fines = {e["eventid"]: int(e["clock"]) for e in api.call("event.get", {"eventids": [e["r_eventid"] for e in evs if e["r_eventid"] != "0"],
                                                                           "output": ["eventid", "clock"]})} if evs else {}
    out = {}
    for e in evs:
        fin = fines.get(e["r_eventid"], int(time.time()))
        for h in e["hosts"]:
            out.setdefault(hosts[h["hostid"]], []).append((int(e["clock"]), fin, int(e["severity"])))
    return out


def tramos(arbol, t0, traza, padre, fallas, rnd, filas, logs):
    """Genera recursivamente los tramos de una operación. Devuelve (fin, falló)."""
    servicio, nombre, base, tipo, hijos = arbol
    lento, p_error = am.salud([s for a, b, s in fallas.get(am.SERVICIOS[servicio], []) if a <= t0 <= b])
    span, inicio, fin, fallo_hijo = f"{rnd.getrandbits(64):016x}", t0, t0 + 0.001, False
    for h in hijos:
        fin, f = tramos(h, fin, traza, span, fallas, rnd, filas, logs)
        fallo_hijo = fallo_hijo or f
    fin += rnd.lognormvariate(0, 0.35) * base * lento / 1000
    fallo = fallo_hijo or rnd.random() < p_error
    mensaje = f"RuntimeError: {servicio}: {nombre} falló" if fallo else ""
    attrs = {"http.response.status_code": "503" if fallo and lento > 2 else "500" if fallo else "200"} if tipo == "Server" else {}
    filas.append({"Timestamp": inicio, "TraceId": traza, "SpanId": span, "ParentSpanId": padre, "SpanName": nombre, "SpanKind": tipo,
                  "ServiceName": servicio, "ResourceAttributes": am.recurso(servicio), "ScopeName": "csc-ibarra",
                  "SpanAttributes": attrs, "Duration": int((fin - inicio) * 1e9), "StatusCode": "Error" if fallo else "Unset",
                  "StatusMessage": mensaje})
    if tipo == "Server" and (fallo or fin - inicio > 1 or rnd.random() < 0.2):
        nivel, num = ("ERROR", 17) if fallo else ("WARN", 13) if fin - inicio > 1 else ("INFO", 9)
        texto = f"{nombre} falló tras {(fin - inicio) * 1000:.0f} ms" if fallo else f"{nombre} {'lento' if nivel == 'WARN' else 'atendido en'} {(fin - inicio) * 1000:.0f} ms"
        logs.append({"Timestamp": fin, "TraceId": traza, "SpanId": span, "TraceFlags": 1, "SeverityText": nivel, "SeverityNumber": num,
                     "ServiceName": servicio, "Body": texto, "ResourceAttributes": am.recurso(servicio), "ScopeName": servicio})
    return fin, fallo


def insertar(tabla, filas):
    url = os.environ.get("CLICKHOUSE_URL", "http://clickhouse:8123")
    auth = ("zabbix", os.environ.get("CLICKHOUSE_CLAVE", ""))
    for i in range(0, len(filas), LOTE_CH):
        cuerpo = "\n".join(json.dumps({**f, "Timestamp": f"{f['Timestamp']:.9f}"}, ensure_ascii=False) for f in filas[i:i + LOTE_CH])
        r = requests.post(url, params={"query": f"INSERT INTO zabbix.{tabla} FORMAT JSONEachRow", "date_time_input_format": "best_effort"},
                          data=cuerpo.encode(), auth=auth, timeout=120)
        r.raise_for_status()


def primera_traza_en_vivo():
    url = os.environ.get("CLICKHOUSE_URL", "http://clickhouse:8123")
    r = requests.post(url, data="SELECT toUnixTimestamp64Nano(min(Timestamp)) FROM zabbix.otel_traces WHERE SpanName != ''",
                      auth=("zabbix", os.environ.get("CLICKHOUSE_CLAVE", "")), timeout=30)
    r.raise_for_status()
    ns = int(r.text.strip() or 0)
    return ns / 1e9 if ns else time.time()


def apm(api, dias, rnd):
    hasta = primera_traza_en_vivo() - 60
    desde = hasta - dias * DIA
    fallas = fallas_de_aplicaciones(api, int(desde))
    nombres, pesos = zip(*[(k, v[0]) for k, v in am.OPERACIONES.items()])
    filas, logs, t = [], [], desde
    while t < hasta:
        arbol = am.OPERACIONES[rnd.choices(nombres, pesos)[0]][1]
        tramos(arbol, t, f"{rnd.getrandbits(128):032x}", "", fallas, rnd, filas, logs)
        t += rnd.expovariate(actividad(t) / SEGUNDOS_POR_OPERACION)
    insertar("otel_traces", filas)
    insertar("otel_logs", logs)
    log(f"APM: {len(filas):,} tramos y {len(logs):,} logs desde {time.strftime('%d/%m %H:%M', time.localtime(desde))}; "
        f"{sum(f['StatusCode'] == 'Error' for f in filas):,} tramos con error; fallas de Zabbix usadas: {sum(map(len, fallas.values()))}")
    return len(filas)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--dias", type=int, default=7)
    ap.add_argument("--solo", choices=["apm", "analitica"])
    args = ap.parse_args(argv)
    api = API(os.environ["ZBX_URL"], os.environ.get("ZBX_USER", "Admin"), os.environ["ZBX_PASSWORD"])
    api.wait_ready(log=lambda *a: None)
    rnd = random.Random(2026)
    if args.solo != "apm":
        analitica(api, args.dias, rnd)
    if args.solo != "analitica":
        apm(api, args.dias, rnd)


if __name__ == "__main__":
    main()
