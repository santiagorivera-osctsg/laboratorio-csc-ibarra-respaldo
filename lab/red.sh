#!/usr/bin/env bash
# Estado de TODA la red simulada del CSC Ibarra, capa por capa (datos en vivo desde Zabbix).
#   uso: lab/red.sh            → resumen completo
#        lab/red.sh FDT-003    → detalle de los nodos (ONT, switch, cámara) de un FDT
cd "$(dirname "$0")/.." || exit 1
docker compose exec -T csc-sim python - "$@" <<'PY'
import os, sys, time
import inventario as inv
from zbx import API
a = API(os.environ["ZBX_URL"], os.environ["ZBX_USER"], os.environ["ZBX_PASSWORD"]); a.login()
V, R, A, G, N = "\033[32m", "\033[31m", "\033[33m", "\033[90m", "\033[0m"

def vals(keys):
    """{(host, key): lastvalue} para claves que empiezan con alguno de los prefijos dados."""
    out = {}
    for k in keys:
        for i in a.call("item.get", {"search": {"key_": k}, "startSearch": True, "monitored": True,
                                     "output": ["key_", "lastvalue", "lastclock"], "selectHosts": ["host"]}):
            if i["lastclock"] == "0":
                out[(i["hosts"][0]["host"], i["key_"])] = None
                continue
            try:
                out[(i["hosts"][0]["host"], i["key_"])] = float(i["lastvalue"])
            except ValueError:
                pass            # ítems de texto (p. ej. descripción SNMP): no se usan en el resumen
    return out

def ok(v, bueno=1):
    if v is None: return f"{G}sin dato{N}"
    return f"{V}OK{N}" if v == bueno else f"{R}CAÍDO{N}"

def bps(v):
    if v is None: return "—"
    for u, d in (("Gbps", 1e9), ("Mbps", 1e6), ("kbps", 1e3)):
        if v >= d: return f"{v / d:.1f} {u}"
    return f"{v:.0f} bps"

d = vals(["csc."])
t = lambda h, k: d.get((h, k))

# ------------------------------------------------ detalle de un FDT
if len(sys.argv) > 1:
    fid = sys.argv[1].upper()
    cams = [c for c in inv.CAMARAS if c["fdt"] == fid]
    if not cams:
        print(f"No existe {fid}. Usa FDT-001 … FDT-010."); sys.exit()
    print(f"\n{fid}  ({inv.FDTS[fid][0]}) · {len(cams)} nodos\n")
    print(f"  {'Cámara':10} {'Zona':22} {'ONT':8} {'Rx dBm':>7} {'Switch':8} {'PoE W':>6} {'Cámara':8} {'Video':8} {'Graba':6}")
    for c in cams:
        rx, pw = t(c["id"], "csc.ont.rx"), t(c["sw"], "csc.poe.power")
        rx_s = "%.1f" % rx if rx is not None else "—"
        pw_s = "%.0f" % pw if pw is not None else "—"
        print(f"  {c['id']:10} {c['zona'][:22]:22} {ok(t(c['ont_host'], 'csc.ont.status')):17} {rx_s:>7} "
              f"{ok(t(c['sw'], 'csc.poe.up')):17} {pw_s:>6} {ok(t(c['id'], 'csc.cam.online')):17} "
              f"{ok(t(c['id'], 'csc.cam.video')):17} {ok(t(c['id'], 'csc.cam.rec'))}")
    sys.exit()

# ------------------------------------------------ resumen
print(f"\n══ CSC Ibarra · estado de la red · {time.strftime('%d/%m/%Y %H:%M:%S')} ══")
kpi = lambda k: t("CSC-KPI", k)
if kpi("csc.kpi.cams_online") is not None:
    print(f"Cámaras en línea {kpi('csc.kpi.cams_online'):.0f}/{kpi('csc.kpi.cams_total'):.0f} "
          f"({kpi('csc.kpi.avail'):.2f} %) · grabando {kpi('csc.kpi.cams_rec'):.0f} · video al CSC {bps(kpi('csc.kpi.video_total'))} "
          f"· incidentes CAD {kpi('csc.kpi.incidents'):.0f} · fallas simuladas {kpi('csc.kpi.events'):.0f}")

print("\n── Centrales (proxy · router · OLT · energía)")
px = {p["name"]: int(time.time()) - int(p.get("lastaccess") or 0) for p in a.call("proxy.get", {"output": ["name", "lastaccess"]})}
for sid, s in inv.SITIOS.items():
    p = inv.PROXIES[sid]
    pe = f"{V}en línea{N}" if px.get(p, 9999) < 120 else f"{R}sin contacto {px.get(p, 0) // 60} min{N}"
    on, tot = t(s["olt"], "csc.olt.onts_online"), t(s["olt"], "csc.olt.onts_total")
    batt, ac = t(s["rect"], "csc.pwr.batt"), t(s["rect"], "csc.pwr.ac")
    ener = (f"{V}red{N}" if ac == 1 else f"{A}baterías {batt:.0f} %{N}") if ac is not None else "—"
    print(f"  {sid}  {s['nombre'][:38]:38} proxy {pe:20} router {ok(t(s['router'], 'csc.rtr.up')):17} "
          f"OLT {ok(t(s['olt'], 'csc.olt.up')):17} ONT {('%d/%d' % (on, tot)) if on is not None else '—':7} energía {ener}")

print("\n── Planta externa (cámaras en línea por FDT)")
fila = []
for fid in inv.FDTS:
    on, tot = t(fid, "csc.fdt.cams_online"), t(fid, "csc.fdt.cams_total")
    col = G if on is None else (V if on == tot else (R if on == 0 else A))
    fila.append(f"{col}{fid} {('%d/%d' % (on, tot)) if on is not None else '—'}{N}")
for i in range(0, len(fila), 5):
    print("  " + "   ".join(fila[i:i + 5]))

print("\n── Enlaces")
for h, nombre in [("ENL-E01", "E01 CSC ↔ San Antonio 10G"), ("ENL-E02", "E02 San Antonio ↔ Caranqui 10G"),
                  ("ENL-E03", "E03 Caranqui ↔ CSC 10G"), (inv.ECU911["enlace"], "100G CSC ↔ SIS ECU 911")]:
    u = t(h, "csc.lnk.util")
    print(f"  {nombre:32} {ok(t(h, 'csc.lnk.status')):17} tráfico {bps(t(h, 'csc.lnk.in')):>10} / {bps(t(h, 'csc.lnk.out')):>10}"
          f"   uso {(f'{u:.2f} %' if u is not None else '—'):>8}")
print(f"  {'Internet ISP principal':32} {ok(t('WAN-ISP-01', 'csc.wan.status'))}      "
      f"{'Internet ISP respaldo':24} {ok(t('WAN-ISP-02', 'csc.wan.status'))}")
st = t(inv.ECU911["host"], "csc.ext.streams")
st_s = "%.0f" % st if st is not None else "—"
print(f"  {'SIS ECU 911 Ibarra':32} {ok(t(inv.ECU911['host'], 'csc.ext.up')):17} cámaras compartidas {st_s}")

print("\n── Núcleo del CSC")
grupos = [("Firewalls", ["FW-CSC-01", "FW-CSC-02"], "csc.fw.up"),
          ("Switches", ["SW-CORE-01", "SW-CORE-02", "SW-DC-01", "SW-SALA-01"], "csc.sw.up"),
          ("Servidores", ["SRV-VMS-MGMT", "SRV-VMS-REC-01", "SRV-VMS-REC-02", "SRV-VMS-REC-03", "SRV-LPR-01",
                          "SRV-VIDEOWALL", "SRV-AD-01", "SRV-BACKUP-01"], "csc.srv.up"),
          ("Bases de datos", ["DB-INCIDENTES-01", "DB-INCIDENTES-02", "DB-VMS-01", "DB-LPR-01"], "csc.db.up"),
          ("Aplicaciones", ["APP-CAD", "APP-PORTAL", "APP-API", "APP-GIS", "APP-NOTIF", "APP-VMS-WEB"], "csc.app.up")]
for nombre, hosts, k in grupos:
    estados = [(h, t(h, k)) for h in hosts]
    caidos = [h for h, v in estados if v == 0]
    resumen = f"{V}{len(hosts) - len(caidos)}/{len(hosts)} OK{N}" if not caidos else f"{R}caídos: {', '.join(caidos)}{N}"
    print(f"  {nombre:16} {resumen}")
fw = [h for h in ("FW-CSC-01", "FW-CSC-02") if t(h, "csc.fw.ha_role") == 1]
print(f"  {'Firewall activo':16} {fw[0] if fw else '—'}  ·  NAS {t('STG-NAS-01', 'csc.stg.used') or 0:.1f} % usado, "
      f"retención {t('STG-NAS-01', 'csc.stg.retention') or 0:.0f} días  ·  UPS {t('UPS-CSC-01', 'csc.pwr.batt') or 0:.0f} %"
      f"  ·  generador {'EN MARCHA' if t('GEN-CSC-01', 'csc.gen.running') == 1 else 'detenido'}"
      f"  ·  temp. DC {t('AMB-DC-CSC', 'csc.env.temp') or 0:.1f} °C")

print("\n── Problemas activos")
probs = a.call("problem.get", {"output": ["name", "severity", "clock"], "selectTags": "extend", "recent": False,
                               "sortfield": ["eventid"], "sortorder": "DESC"})
sev = {5: f"{R}Desastre{N}", 4: f"{R}Alta{N}", 3: f"{A}Media{N}", 2: f"{A}Advertencia{N}", 1: "Info", 0: "—"}
from collections import Counter
c = Counter(int(p["severity"]) for p in probs)
print("  " + "  ".join(f"{sev[k]} {c[k]}" for k in sorted(c, reverse=True)) if probs else f"  {V}sin problemas{N}")
for p in probs[:12]:
    sla = " [SLA]" if any(x["tag"] == "sla" for x in p["tags"]) else ""
    print(f"  {time.strftime('%d/%m %H:%M', time.localtime(int(p['clock'])))}  {sev[int(p['severity'])]:20} {p['name']}{sla}")
if len(probs) > 12:
    print(f"  … y {len(probs) - 12} más (Monitoring → Problems)")
print(f"\nDetalle de un gabinete: lab/red.sh FDT-003   ·   Estado de la plataforma: lab/estado.sh\n")
PY
