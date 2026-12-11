"""Carga histórica sintética del CSC Ibarra (por defecto 60 días) con SLA global ≈ 99.97 % (meta cumplida también mes a mes).

Pasos:
 1. Borra y vuelve a crear todo lo del CSC (hosts sin datos: Zabbix evalúa alarmas en orden cronológico).
 2. Crea servicios y SLA con fecha efectiva = inicio del periodo.
 3. Mantiene apagada la compresión de TimescaleDB hasta que la historia queda guardada.
 4. Genera una agenda de incidentes realista y la "reproduce" desde hace 60 días hasta hoy,
    enviando los valores con su fecha histórica (paso de 10 min; 1 min alrededor de los incidentes de SLA).

Uso (con la simulación en vivo detenida):
    docker compose stop csc-sim
    docker compose run --rm csc-sim python historico.py
    docker compose up -d csc-sim
"""
import argparse
import os
import random
import sys
import time
from datetime import datetime

import requests

import inventario as inv
import provision
import simulate
from zbx import API, send

SERVER = os.environ.get("ZBX_SERVER", "zabbix-server")
PORT = int(os.environ.get("ZBX_PORT", "10051"))
ESPERA_ENVIO = 180      # s: con la caché de historia llena, el servidor tarda en responder


def log(*a):
    print("[historico]", *a, flush=True)


# --------------------------------------------------------------------------- agenda
def agenda(inicio, fin, seed=2026):
    """Lista de eventos (tipo, objetivo, desde, hasta, extra, afecta_sla)."""
    r = random.Random(seed)
    dia = 86400
    ev = []

    def add(tipo, obj, t0, minutos, sla=False, **extra):
        t0 = int(t0 // 60 * 60)
        t1 = t0 + int(minutos * 60)
        if t1 < fin:
            ev.append((tipo, obj, t0, t1, extra, sla))

    def hora(d, h_min=0, h_max=24):
        return inicio + d * dia + r.uniform(h_min, h_max) * 3600

    cams = [c["id"] for c in inv.CAMARAS]
    fats = sorted({c["fat"] for c in inv.CAMARAS})
    dias = int((fin - inicio) // dia)

    # ---- Incidentes de servicio: 24 min en 60 días; 12 son de terceros (FDT y OLT del cliente) y quedan fuera del SLA,
    #      repartidos para que cada mes cumpla también la meta de 99.97 %.
    sla = [
        (13, 14.2, "corte_fdt", "FDT-007", 9),               # corte de fibra rural, empalme provisional
        (22, 9.7, "app_caida", "APP-NOTIF", 4),             # caída del servicio de notificaciones
        (31, 3.33, "servidor_vms_caido", "SRV-VMS-REC-02", 3),  # reinicio no planificado del servidor de grabación
        (39, 16.1, "db_caida", "DB-LPR-01", 2),             # caída de la BD de placas
        (48, 11.5, "app_caida", "APP-GIS", 3),              # caída del mapa GIS
        (54, 22.8, "caida_olt", "OLT-002", 3),              # reinicio de la OLT San Antonio
    ]
    escala = dias / 60
    for d, h, tipo, obj, mins in sla:
        # el corte de la FDT y la caída de la OLT son del cliente: se registran, pero quedan fuera del SLA
        add(tipo, obj, inicio + int(d * escala) * dia + h * 3600, mins, sla=True, tercero=tipo in ("corte_fdt", "caida_olt"))
    # Mantenimiento programado (excluido del SLA): mismo instante que provision.build_slas
    add("app_caida", "APP-CAD", inicio + 27 * dia + 2 * 3600, 40, sla=True, mantenimiento=True)

    # ---- Fallas que NO afectan el SLA (ruido operativo realista)
    for d in range(dias):
        for _ in range(r.choices([1, 2, 3, 4, 5], [10, 25, 30, 20, 15])[0]):
            add("camara_caida", r.choice(cams), hora(d), r.uniform(5, 45))
        if r.random() < 0.8:
            add("camara_sin_video", r.choice(cams), hora(d), r.uniform(5, 20))
        if r.random() < 0.35:
            add("falla_switch_nodo", "SWN-" + r.choice(cams)[4:], hora(d), r.uniform(10, 60))
        if r.random() < 0.4:
            add("camara_sin_grabar", r.choice(cams), hora(d), r.uniform(10, 30))
        if r.random() < 0.3:
            obj = r.choice(fats + list(inv.FDTS))
            add("degradacion_optica", obj, hora(d), r.uniform(30, 240), db=round(r.uniform(4.5, 7.0), 1))
        if r.random() < 0.25:
            add("corte_fat", r.choice(fats), hora(d, 7, 20), r.uniform(45, 300))
        if r.random() < 0.4:
            add("db_lenta", r.choice(["DB-INCIDENTES-01", "DB-VMS-01", "DB-LPR-01"]), hora(d, 8, 20), r.uniform(10, 40))
        if r.random() < 0.5:
            add("app_lenta", r.choice(list(inv.APP_SERV)), hora(d, 7, 22), r.uniform(10, 30))
        if r.random() < 0.15:
            add("replica_atrasada", "DB-INCIDENTES-02", hora(d), r.uniform(10, 30))
        if r.random() < 0.1:
            add("ataque_firewall", "FW-CSC-01", hora(d), r.uniform(15, 60))
        if r.random() < 0.3:
            add("puerta_abierta", "AMB-DC-CSC", hora(d, 8, 19), r.uniform(2, 10))
    # eventos puntuales (fechas fijas para que no se crucen y aíslen una central)
    for d, h, tipo, obj, mins in [
        (4, 15.5, "caida_isp", "WAN-ISP-01", 35), (35, 10.2, "caida_isp", "WAN-ISP-01", 22),
        (9, 1.5, "corte_enlace", "ENL-E02", 190),          # vandalismo en cable aéreo, reparación nocturna
        (44, 13.1, "corte_enlace", "ENL-E01", 40),         # el anillo reenruta: sin impacto
        (17, 18.3, "falla_energia", "SAI", 30), (41, 6.6, "falla_energia", "CAR", 25),
        (25, 14.0, "falla_energia", "CSC", 120),           # corte eléctrico del barrio: arranca el generador
        (33, 15.0, "temperatura_alta", "AMB-DC-CSC", 40),
        (19, 9.0, "falla_disco", "STG-NAS-01", 2 * 24 * 60),
    ]:
        add(tipo, obj, inicio + int(d * escala) * dia + h * 3600, mins)
    ev.sort(key=lambda e: e[2])
    return ev


def linea_de_tiempo(inicio, fin, paso, ev):
    ts = set(range(inicio, fin, paso))
    for tipo, obj, t0, t1, extra, sla in ev:
        if sla:
            ts.update(range(t0 - 180, t1 + 240, 60))
    return sorted(t for t in ts if inicio <= t < fin)


def sla_esperado(inicio, fin, ev):
    caida = sum(t1 - t0 for _, _, t0, t1, extra, sla in ev
                if sla and not extra.get("mantenimiento") and not extra.get("tercero"))
    return caida, 100 * (1 - caida / (fin - inicio))


# --------------------------------------------------------------------------- envío
def esperar_servidor(api, clock, intentos=40):
    """Espera a que el servidor GUARDE un valor antiguo. Que lo acepte no basta: con la compresión
    activa responde "processed" y luego descarta lo anterior al periodo comprimido."""
    host, key = "CSC-KPI", "csc.kpi.cams_total"
    for i in range(intentos):
        try:
            ok, _ = send(SERVER, PORT, [(host, key, 145, clock + i)])
        except OSError:
            ok = 0
        time.sleep(15)
        if ok:
            it = api.call("item.get", {"filter": {"key_": key}, "host": host, "output": ["itemid", "value_type"]})
            if it and api.call("history.get", {"itemids": [it[0]["itemid"]], "history": int(it[0]["value_type"]),
                                               "time_from": clock, "time_till": clock + i, "limit": 1}):
                return True
        log(f"esperando que Zabbix guarde datos históricos ({i + 1}/{intentos})…")
    return False


def esperar_guardado(api, ultimos, intentos=240):
    """Espera a que los valores del último instante enviado (y por tanto los anteriores) estén en la base."""
    meta = {(h, k): int(c) for h, k, _, c in ultimos}
    hosts = sorted({h for h, _ in meta})
    for i in range(intentos):
        try:
            items = api.call("item.get", {"filter": {"host": hosts}, "output": ["key_", "lastclock"], "selectHosts": ["host"]})
        except requests.RequestException as e:      # base ocupada guardando: se reintenta, no se repite la carga
            log(f"la API tarda en responder ({e.__class__.__name__}); se reintenta")
            time.sleep(15)
            continue
        reloj = {(x["hosts"][0]["host"], x["key_"]): int(x["lastclock"]) for x in items}
        faltan = sum(1 for hk, c in meta.items() if reloj.get(hk, 0) < c)
        if not faltan:
            return True
        if i % 4 == 0:
            log(f"esperando que Zabbix termine de guardar: faltan {faltan} de {len(meta)} métricas")
        time.sleep(15)
    return False


def reproducir(inicio, fin, paso, ev, dry=False, lote=6000):
    sim = simulate.Sim(proxies=False)      # la historia se carga directo al servidor
    ticks = linea_de_tiempo(inicio, fin, paso, ev)
    log(f"{len(ticks)} instantes a simular · ~{len(ticks) * 1590 / 1e6:.1f} M valores")
    buf, enviados, rechazados = [], 0, 0
    prev, dia_log, t_ini = ticks[0] - paso, None, time.time()
    for t in ticks:
        activos = {}
        for tipo, obj, t0, t1, extra, sla in ev:
            if t0 > t:
                break
            if t < t1:
                activos.setdefault(tipo, {})[obj] = extra
        V, _, _ = sim.tick(now=t, ev=activos, dt=max(60, t - prev))
        prev = t
        buf.extend(V)
        if len(buf) >= lote:
            if not dry:
                ok, fail = send(SERVER, PORT, buf, lote=2000, timeout=ESPERA_ENVIO)
                enviados += ok
                rechazados += fail
            else:
                enviados += len(buf)
            buf = []
        d = datetime.fromtimestamp(t).strftime("%Y-%m-%d")
        if d != dia_log:
            dia_log = d
            if datetime.fromtimestamp(t).day in (1, 8, 15, 22) or t == ticks[0]:
                log(f"simulando {d} · {enviados:,} valores enviados, {rechazados:,} rechazados · {time.time() - t_ini:.0f}s")
    if buf:
        if not dry:
            ok, fail = send(SERVER, PORT, buf, lote=2000, timeout=ESPERA_ENVIO)
            enviados += ok
            rechazados += fail
        else:
            enviados += len(buf)
    return enviados, rechazados, V


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=int(os.environ.get("HISTORICO_DIAS", "60")))
    ap.add_argument("--paso", type=int, default=600, help="segundos entre muestras (fuera de incidentes)")
    ap.add_argument("--sin-reset", action="store_true", help="no borrar hosts (solo si aún no tienen datos)")
    ap.add_argument("--simular", action="store_true", help="solo muestra la agenda y el SLA esperado")
    a = ap.parse_args()

    inicio = inv.periodo_inicio(a.dias)
    fin = int(time.time() // 60 * 60)
    ev = agenda(inicio, fin)
    caida, sla = sla_esperado(inicio, fin, ev)
    log(f"periodo: {datetime.fromtimestamp(inicio):%Y-%m-%d %H:%M} → {datetime.fromtimestamp(fin):%Y-%m-%d %H:%M} ({a.dias} días)")
    log(f"eventos: {len(ev)} · con impacto en SLA: {sum(1 for e in ev if e[5] and not e[4].get('mantenimiento'))} "
        f"({caida / 60:.0f} min) · SLA global esperado {sla:.4f} %")
    if a.simular:
        for tipo, obj, t0, t1, extra, s in ev:
            if s:
                print(f"   {datetime.fromtimestamp(t0):%Y-%m-%d %H:%M}  {(t1 - t0) / 60:>4.0f} min  {tipo:20} {obj}"
                      f"{'  (mantenimiento, excluido)' if extra.get('mantenimiento') else ''}")
        return

    ejecutar(a.dias, a.paso, reset=not a.sin_reset, inicio=inicio, fin=fin, ev=ev)


def ejecutar(dias=60, paso=600, reset=True, inicio=None, fin=None, ev=None):
    inicio = inicio or inv.periodo_inicio(dias)
    fin = fin or int(time.time() // 60 * 60)
    ev = ev or agenda(inicio, fin)
    api = API(os.environ.get("ZBX_URL"), os.environ.get("ZBX_USER", "Admin"), os.environ.get("ZBX_PASSWORD", "zabbix"))
    log("Zabbix API", api.wait_ready(log=log))
    # Zabbix descarta lo que cae en el periodo comprimido: la compresión va apagada durante la carga.
    provision.compresion_timescaledb(api, activa=False)
    try:
        if reset:
            log("borrando lo existente del CSC para cargar la historia en orden…")
            provision.reset(api)
        hid = provision.provision(api, inicio=inicio, con_proxies=False, compresion=False)
        if not esperar_servidor(api, inicio - 3600):
            log("ERROR: el servidor no guarda datos históricos. ¿La simulación en vivo sigue corriendo, "
                "falta la macro de trapper o la compresión sigue activa?")
            sys.exit(1)
        t0 = time.time()
        ok, fail, ultimos = reproducir(inicio, fin, paso, ev)
        log(f"envío listo: {ok:,} valores aceptados, {fail:,} rechazados en {(time.time() - t0) / 60:.1f} min")
        if esperar_guardado(api, ultimos):
            log(f"historia guardada en la base en {(time.time() - t0) / 60:.1f} min")
        else:
            log("AVISO: Zabbix no confirmó que guardó toda la historia; revisa los datos antiguos")
    finally:
        provision.compresion_timescaledb(api)
    if os.environ.get("LAB_PROXIES", "0") == "1":
        provision.asignar_proxies(api, hid)
    return ok, fail


if __name__ == "__main__":
    main()
