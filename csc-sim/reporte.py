"""Reporte ejecutivo de SLA y operación del CSC Ibarra (HTML), con datos leídos de la API de Zabbix.

    docker compose run --rm csc-sim python reporte.py            # últimos 60 días
    docker compose run --rm csc-sim python reporte.py --dias 30

Se guarda en csc-sim/reportes/ (ábrelo con doble clic; se puede imprimir a PDF desde el navegador).
"""
import argparse
import html
import os
import time
from collections import Counter, defaultdict
from datetime import datetime

import inventario as inv
import marca_osc
import verificacion
from provision import SLA_NOMBRES
from zbx import API, ZabbixError

SALIDA = os.environ.get("REPORTES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "reportes"))
SEV = {0: "Sin clasificar", 1: "Información", 2: "Advertencia", 3: "Media", 4: "Alta", 5: "Desastre"}
SEV_COLOR = {0: "#97AAB3", 1: "#7499FF", 2: "#FFC859", 3: "#FFA059", 4: "#E97659", 5: "#E45959"}
MESES = ["", "enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre", "noviembre", "diciembre"]


def e(x):
    return html.escape(str(x))


def fmt_dur(seg):
    seg = int(seg)
    if seg < 3600:
        return f"{seg // 60} min {seg % 60:02d} s" if seg % 60 else f"{seg // 60} min"
    if seg < 86400:
        return f"{seg // 3600} h {seg % 3600 // 60:02d} min"
    return f"{seg // 86400} d {seg % 86400 // 3600} h"


def union(intervalos):
    tot, fin_act = 0, None
    for a, b in sorted(intervalos):
        if fin_act is None or a > fin_act:
            tot += b - a
            fin_act = b
        elif b > fin_act:
            tot += b - fin_act
            fin_act = b
    return tot


def recortar(intervalos, excl):
    out = []
    for a, b in intervalos:
        partes = [(a, b)]
        for x0, x1 in excl:
            nuevas = []
            for p0, p1 in partes:
                if x1 <= p0 or x0 >= p1:
                    nuevas.append((p0, p1))
                else:
                    if p0 < x0:
                        nuevas.append((p0, x0))
                    if x1 < p1:
                        nuevas.append((x1, p1))
            partes = nuevas
        out += partes
    return out


def svg_linea(puntos, ancho=900, alto=220, ymin=None, ymax=None, color="#1E6FD9", unidad="", meta=None):
    if not puntos:
        return "<p class='muted'>Sin datos</p>"
    xs = [p[0] for p in puntos]
    ys = [p[1] for p in puntos]
    y0 = min(ys) if ymin is None else ymin
    y1 = max(ys) if ymax is None else ymax
    if y1 == y0:
        y1 = y0 + 1
    m = 46
    X = lambda x: m + (x - xs[0]) / max(1, xs[-1] - xs[0]) * (ancho - m - 12)
    Y = lambda y: 12 + (1 - (y - y0) / (y1 - y0)) * (alto - 40)
    path = " ".join(f"{'M' if i == 0 else 'L'}{X(x):.1f},{Y(y):.1f}" for i, (x, y) in enumerate(puntos))
    area = path + f" L{X(xs[-1]):.1f},{Y(y0):.1f} L{X(xs[0]):.1f},{Y(y0):.1f} Z"
    g = []
    for k in range(5):
        v = y0 + (y1 - y0) * k / 4
        g.append(f"<line x1='{m}' x2='{ancho - 12}' y1='{Y(v):.1f}' y2='{Y(v):.1f}' class='grid'/>"
                 f"<text x='{m - 6}' y='{Y(v) + 4:.1f}' class='ax' text-anchor='end'>{v:.{2 if y1 - y0 < 1 else 1 if y1 - y0 < 10 else 0}f}{unidad}</text>")
    pasos = max(1, len(xs) // 8)
    for i in range(0, len(xs), pasos):
        d = datetime.fromtimestamp(xs[i])
        g.append(f"<text x='{X(xs[i]):.1f}' y='{alto - 8}' class='ax' text-anchor='middle'>{d.day} {MESES[d.month][:3]}</text>")
    if meta is not None and y0 <= meta <= y1:
        g.append(f"<line x1='{m}' x2='{ancho - 12}' y1='{Y(meta):.1f}' y2='{Y(meta):.1f}' class='meta'/>"
                 f"<text x='{ancho - 14}' y='{Y(meta) - 4:.1f}' class='ax meta-t' text-anchor='end'>meta {meta}{unidad}</text>")
    return (f"<svg viewBox='0 0 {ancho} {alto}' class='chart'>{''.join(g)}"
            f"<path d='{area}' fill='{color}' opacity='0.10'/><path d='{path}' fill='none' stroke='{color}' stroke-width='2'/></svg>")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dias", type=int, default=60)
    a = ap.parse_args()
    api = API(os.environ.get("ZBX_URL"), os.environ.get("ZBX_USER", "Admin"), os.environ.get("ZBX_PASSWORD", "zabbix"))
    api.login()
    fin = int(time.time())
    inicio = inv.periodo_inicio(a.dias)
    periodo = fin - inicio

    # ---------------- SLA definidos (meta y mantenimientos excluidos)
    slas = {s["name"]: s for s in api.call("sla.get", {"filter": {"name": SLA_NOMBRES}, "output": "extend",
                                                         "selectExcludedDowntimes": "extend"})}
    excl = []
    for s in slas.values():
        for x in s.get("excluded_downtimes", []):
            excl.append((int(x["period_from"]), int(x["period_to"]), x["name"]))
    # los periodos «Tercero · …» los agrega provision para el motor de Zabbix; aquí los terceros se separan por equipo
    excl = sorted(x for x in set(excl) if not x[2].startswith("Tercero ·"))
    excl_iv = [(a0, a1) for a0, a1, _ in excl]
    tercero_de = {h["host"]: h["tercero"] for h in inv.hosts() if h["tercero"]}

    # ---------------- problemas con impacto en SLA (tag sla)
    evs = api.call("event.get", {"source": 0, "object": 0, "value": 1, "time_from": inicio, "time_till": fin,
                                 "tags": [{"tag": "sla", "operator": 4}], "selectTags": "extend",
                                 "selectHosts": ["host", "name"], "output": ["eventid", "clock", "name", "r_eventid", "severity"],
                                 "sortfield": ["clock"]})
    rids = [x["r_eventid"] for x in evs if x["r_eventid"] != "0"]
    rec = {r["eventid"]: int(r["clock"]) for r in (api.call("event.get", {"eventids": rids, "output": ["eventid", "clock"]}) if rids else [])}
    incidentes, por_serv, terceros = [], defaultdict(list), []
    for x in evs:
        t0 = int(x["clock"])
        t1 = rec.get(x["r_eventid"], fin)
        code = next((t["value"] for t in x["tags"] if t["tag"] == "sla"), "")
        host = x["hosts"][0] if x.get("hosts") else {"host": "", "name": ""}
        tercero = code if code.startswith("TERCERO") else tercero_de.get(host["host"])
        if tercero:          # se gestiona y se informa, pero no entra en el cálculo del SLA
            ticket = next((t["value"] for t in x["tags"] if t["tag"] == "__zbx_glpi_problem_id"), "")
            terceros.append({"t0": t0, "t1": t1, "nombre": x["name"], "sev": int(x["severity"]), "causa": tercero,
                             "host": host["name"], "ticket": ticket})
            continue
        mant = any(a0 <= t0 < a1 for a0, a1 in excl_iv)
        incidentes.append({"t0": t0, "t1": t1, "nombre": x["name"], "sev": int(x["severity"]), "code": code,
                           "host": x["hosts"][0]["name"] if x.get("hosts") else "", "mant": mant})
        por_serv[code].append((t0, t1))

    caida_global = union(recortar([iv for v in por_serv.values() for iv in v], excl_iv))
    sli_global = 100 * (1 - caida_global / periodo)
    caida_terceros = union([(t["t0"], t["t1"]) for t in terceros])
    caida_con_terceros = union(recortar([iv for v in por_serv.values() for iv in v] + [(t["t0"], t["t1"]) for t in terceros],
                                        excl_iv))
    sli_con_terceros = 100 * (1 - caida_con_terceros / periodo)        # solo referencial
    slo = float(inv.SLO_GLOBAL)
    presupuesto = periodo * (1 - slo / 100)

    # SLI según el motor de SLA de Zabbix (para contrastar)
    sli_zbx = None
    try:
        sid = slas[SLA_NOMBRES[0]]["slaid"]
        raiz = api.call("service.get", {"filter": {"name": [inv.SERVICIO_RAIZ]}, "output": ["serviceid"]})[0]["serviceid"]
        r = api.call("sla.getsli", {"slaid": sid, "periods": 1, "serviceids": [raiz]})
        sli_zbx = float(r["sli"][-1][0]["sli"])
    except (ZabbixError, KeyError, IndexError, TypeError):
        pass

    # ---------------- por servicio y por mes
    filas_serv = []
    for code, nombre in inv.SERVICIOS.items():
        c = union(recortar(por_serv.get(code, []), excl_iv))
        filas_serv.append((nombre, len(por_serv.get(code, [])), c, 100 * (1 - c / periodo)))
    meses = []
    d = datetime.fromtimestamp(inicio)
    while True:
        m0 = int(datetime(d.year, d.month, 1).timestamp())
        sig = datetime(d.year + (d.month == 12), d.month % 12 + 1, 1)
        m1 = int(sig.timestamp())
        a0, a1 = max(m0, inicio), min(m1, fin)
        if a0 >= fin:
            break
        ivs = [(max(x0, a0), min(x1, a1)) for v in por_serv.values() for x0, x1 in v if x1 > a0 and x0 < a1]
        c = union(recortar(ivs, excl_iv))
        meses.append((f"{MESES[d.month].capitalize()} {d.year}", a1 - a0, c, 100 * (1 - c / (a1 - a0)), a0 > m0 or a1 < m1))
        d = sig

    # ---------------- todos los problemas del periodo (operación)
    todos = api.call("event.get", {"source": 0, "object": 0, "value": 1, "time_from": inicio, "time_till": fin,
                                   "output": ["eventid", "name", "severity", "r_eventid", "clock"], "selectTags": "extend"})
    rids = [x["r_eventid"] for x in todos if x["r_eventid"] != "0"]
    rec2 = {}
    for i in range(0, len(rids), 2000):
        for r in api.call("event.get", {"eventids": rids[i:i + 2000], "output": ["eventid", "clock"]}):
            rec2[r["eventid"]] = int(r["clock"])
    por_sev = Counter(int(x["severity"]) for x in todos)
    mttr = defaultdict(list)
    tipos = Counter()
    for x in todos:
        if x["r_eventid"] in rec2:
            mttr[int(x["severity"])].append(rec2[x["r_eventid"]] - int(x["clock"]))
        nombre = x["name"].split(":")[0].split(" en ")[0].split(" (")[0]
        tipos[nombre] += 1
    capa = Counter(next((t["value"] for t in x["tags"] if t["tag"] == "capa"), "Otros") for x in todos)

    # ---------------- tendencias (trends horarios → diarios)
    kpi = {i["key_"]: i["itemid"] for i in api.call("item.get", {"host": "CSC-KPI", "output": ["itemid", "key_"]})}

    def diario(key, agg="value_avg", escala=1.0):
        if key not in kpi:
            return []
        tr = api.call("trend.get", {"itemids": [kpi[key]], "time_from": inicio, "time_till": fin,
                                    "output": ["clock", "value_avg", "value_min", "value_max"]})
        dias = defaultdict(list)
        for t in tr:
            dias[int(t["clock"]) // 86400 * 86400].append(float(t[agg]))
        return [(k + 43200, sum(v) / len(v) * escala) for k, v in sorted(dias.items())]

    disp = diario("csc.kpi.avail")
    disp_min = diario("csc.kpi.avail", "value_min")
    video = diario("csc.kpi.video_total", escala=1e-6)
    incid = diario("csc.kpi.incidents")
    disp_prom = sum(v for _, v in disp) / len(disp) if disp else 0
    video_tb = sum(v for _, v in video) * 86400 / 8 / 1e6 if video else 0

    # ---------------- HTML
    ok = sli_global >= slo
    color_ok = "#1E9E5A" if ok else "#D64545"
    filas_inc = "".join(
        f"<tr class='{'mant' if i['mant'] else ''}'><td>{datetime.fromtimestamp(i['t0']):%d/%m/%Y %H:%M}</td>"
        f"<td>{e(inv.SERVICIOS.get(i['code'], i['code']))}</td><td>{e(i['nombre'])}</td>"
        f"<td><span class='sev' style='background:{SEV_COLOR[i['sev']]}'>{SEV[i['sev']]}</span></td>"
        f"<td class='num'>{fmt_dur(i['t1'] - i['t0'])}</td>"
        f"<td>{'Mantenimiento programado (excluido)' if i['mant'] else 'Cuenta para SLA'}</td></tr>"
        for i in incidentes) or "<tr><td colspan='6' class='muted'>Sin incidentes con impacto en el periodo</td></tr>"
    filas_ter = "".join(
        f"<tr><td>{datetime.fromtimestamp(t['t0']):%d/%m/%Y %H:%M}</td><td>{e(inv.CAUSA_TERCERO[t['causa']])}</td>"
        f"<td>{e(t['host'])}</td><td>{e(t['nombre'])}</td>"
        f"<td><span class='sev' style='background:{SEV_COLOR[t['sev']]}'>{SEV[t['sev']]}</span></td>"
        f"<td class='num'>{fmt_dur(t['t1'] - t['t0'])}</td><td>{'#' + e(t['ticket']) if t['ticket'] else '—'}</td></tr>"
        for t in terceros) or "<tr><td colspan='7' class='muted'>Sin afectaciones de terceros en el periodo</td></tr>"
    por_causa = defaultdict(list)
    for t in terceros:
        por_causa[t["causa"]].append((t["t0"], t["t1"]))
    kpis_ter = "".join(
        f"<div class='kpi'><div class='l'>{e(inv.CAUSA_TERCERO[c])}</div><div class='v'>{len(por_causa.get(c, []))}</div>"
        f"<div class='s'>{fmt_dur(union(por_causa[c])) if por_causa.get(c) else 'sin afectaciones'}</div></div>"
        for c in inv.CAUSA_TERCERO)
    filas_s = "".join(
        f"<tr><td>{e(n)}</td><td class='num'>{k}</td><td class='num'>{fmt_dur(c) if c else '—'}</td>"
        f"<td class='num'><b>{s:.4f} %</b></td><td class='num'>{inv.SLO_SERVICIO} %</td>"
        f"<td><span class='pill {'ok' if s >= float(inv.SLO_SERVICIO) else 'bad'}'>{'Cumple' if s >= float(inv.SLO_SERVICIO) else 'No cumple'}</span></td></tr>"
        for n, k, c, s in filas_serv)
    filas_m = "".join(
        f"<tr><td>{e(n)}{' <span class=muted>(parcial)</span>' if parcial else ''}</td><td class='num'>{fmt_dur(dur)}</td>"
        f"<td class='num'>{fmt_dur(c) if c else '—'}</td><td class='num'><b>{s:.4f} %</b></td>"
        f"<td><span class='pill {'ok' if s >= slo else 'bad'}'>{'Cumple' if s >= slo else 'No cumple'}</span></td></tr>"
        for n, dur, c, s, parcial in meses)
    filas_sev = "".join(
        f"<tr><td><span class='sev' style='background:{SEV_COLOR[k]}'>{SEV[k]}</span></td><td class='num'>{por_sev[k]}</td>"
        f"<td class='num'>{fmt_dur(sum(mttr[k]) / len(mttr[k])) if mttr[k] else '—'}</td></tr>"
        for k in sorted(por_sev, reverse=True))
    filas_tipo = "".join(f"<tr><td>{e(n)}</td><td class='num'>{c}</td></tr>" for n, c in tipos.most_common(10))
    filas_capa = "".join(f"<tr><td>{e(n)}</td><td class='num'>{c}</td></tr>" for n, c in capa.most_common())
    filas_excl = "".join(f"<li>{datetime.fromtimestamp(a0):%d/%m/%Y %H:%M} – {datetime.fromtimestamp(a1):%H:%M} · {e(n)}</li>" for a0, a1, n in excl) or "<li>Ninguno</li>"
    nota_zbx = (f"El motor de SLA de Zabbix reporta {sli_zbx:.4f} % para el mismo periodo."
                if sli_zbx is not None else "")

    doc_id = f"RPT-{datetime.now():%Y%m%d-%H%M%S}"
    titulo = "Reporte de SLA y operación · Centro de Seguridad Ciudadana Ibarra"
    verificacion.registrar(doc_id, documento=titulo, emitido=datetime.now().astimezone().isoformat(timespec="seconds"))
    doc = f"""<!DOCTYPE html><html lang="es"><head><meta charset="utf-8">
<title>Reporte de SLA · CSC Ibarra · {datetime.fromtimestamp(fin):%d/%m/%Y}</title>
<style>
:root{{--azul:#12355B;--acento:#1E6FD9;--borde:#E3E8EF;--txt:#1C2430;--muted:#6B7686}}
*{{box-sizing:border-box}}body{{font:14px/1.5 -apple-system,Segoe UI,Roboto,Helvetica,Arial,sans-serif;color:var(--txt);margin:0;background:#F5F7FA}}
.wrap{{max-width:1080px;margin:0 auto;padding:32px 28px 60px}}
header{{background:var(--azul);color:#fff;padding:28px 32px;border-radius:14px}}
header h1{{margin:0 0 4px;font-size:24px}}header p{{margin:0;opacity:.85}}
.badge{{display:inline-block;background:rgba(255,255,255,.15);padding:2px 10px;border-radius:20px;font-size:12px;margin-top:10px}}
.kpis{{display:grid;grid-template-columns:repeat(4,1fr);gap:14px;margin:22px 0}}
.kpi{{background:#fff;border:1px solid var(--borde);border-radius:12px;padding:16px 18px}}
.kpi .v{{font-size:26px;font-weight:700;margin-top:4px}}.kpi .l{{color:var(--muted);font-size:12px;text-transform:uppercase;letter-spacing:.04em}}
.kpi .s{{color:var(--muted);font-size:12px}}
section{{background:#fff;border:1px solid var(--borde);border-radius:12px;padding:20px 22px;margin-top:18px}}
h2{{font-size:17px;margin:0 0 4px;color:var(--azul)}}h2+p{{margin:0 0 14px;color:var(--muted)}}
table{{width:100%;border-collapse:collapse}}th,td{{padding:8px 10px;border-bottom:1px solid var(--borde);text-align:left;vertical-align:top}}
th{{font-size:12px;color:var(--muted);font-weight:600;text-transform:uppercase;letter-spacing:.03em;background:#FAFBFC}}
.num{{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}}
.pill{{padding:2px 9px;border-radius:12px;font-size:12px;font-weight:600}}.pill.ok{{background:#E3F6EC;color:#16794A}}.pill.bad{{background:#FDE7E7;color:#B42318}}
.sev{{color:#1C2430;padding:1px 8px;border-radius:4px;font-size:12px;white-space:nowrap}}
tr.mant td{{color:var(--muted);font-style:italic}}
.grid2{{display:grid;grid-template-columns:1fr 1fr;gap:18px}}
.chart{{width:100%;height:auto}}.chart .grid{{stroke:#EEF1F5}}.chart .ax{{font-size:11px;fill:var(--muted)}}
.chart .meta{{stroke:#D64545;stroke-dasharray:4 4}}.chart .meta-t{{fill:#D64545}}
.muted{{color:var(--muted)}}.big{{font-size:40px;font-weight:800;color:{color_ok}}}
.resumen{{display:flex;gap:28px;align-items:center}}.barra{{height:10px;background:#EEF1F5;border-radius:6px;overflow:hidden;margin-top:6px}}
.barra>div{{height:100%;background:{color_ok}}}
footer{{color:var(--muted);font-size:12px;margin-top:28px;text-align:center}}
@media print{{body{{background:#fff}}section,.kpi{{break-inside:avoid}}}}
{marca_osc.css()}
</style></head><body>{marca_osc.inicio(doc_id)}<div class="wrap">
<header>{marca_osc.cabecera_logo()}<div><h1>{titulo}</h1>
<p>Periodo: {datetime.fromtimestamp(inicio):%d/%m/%Y} – {datetime.fromtimestamp(fin):%d/%m/%Y %H:%M} ({periodo / 86400:.0f} días) · Generado {datetime.now():%d/%m/%Y %H:%M}</p>
<span class="badge">Datos sintéticos de demostración · fuente: Zabbix 8.0</span></div></header>

<section><h2>SLA global del servicio integral</h2><p>Disponibilidad del conjunto de servicios distribuidos (cae si cae cualquiera de ellos).</p>
<div class="resumen"><div><div class="big">{sli_global:.4f} %</div><div class="muted">meta {inv.SLO_GLOBAL} % · <b style="color:{color_ok}">{'CUMPLE' if ok else 'NO CUMPLE'}</b></div></div>
<div style="flex:1"><div class="muted">Presupuesto de indisponibilidad usado: {fmt_dur(caida_global)} de {fmt_dur(presupuesto)} ({100 * caida_global / presupuesto:.0f} %)</div>
<div class="barra"><div style="width:{min(100, 100 * caida_global / presupuesto):.0f}%"></div></div>
<p class="muted" style="margin:8px 0 0">{nota_zbx}</p></div></div></section>

<div class="kpis">
<div class="kpi"><div class="l">Incidentes con impacto</div><div class="v">{sum(1 for i in incidentes if not i['mant'])}</div><div class="s">{fmt_dur(caida_global)} en total</div></div>
<div class="kpi"><div class="l">Disponibilidad de cámaras</div><div class="v">{disp_prom:.2f} %</div><div class="s">promedio de 145 cámaras</div></div>
<div class="kpi"><div class="l">Problemas registrados</div><div class="v">{len(todos):,}</div><div class="s">todas las severidades</div></div>
<div class="kpi"><div class="l">Video recibido</div><div class="v">{video_tb:,.0f} TB</div><div class="s">en el periodo</div></div>
</div>

<section><h2>SLA por mes</h2><p>Meta global {inv.SLO_GLOBAL} %.</p>
<table><tr><th>Mes</th><th class="num">Tiempo medido</th><th class="num">Indisponibilidad</th><th class="num">SLA</th><th>Estado</th></tr>{filas_m}</table></section>

<section><h2>SLA por servicio</h2><p>Meta por servicio {inv.SLO_SERVICIO} %. Solo cuentan fallas con impacto real en el servicio.</p>
<table><tr><th>Servicio</th><th class="num">Incidentes</th><th class="num">Indisponibilidad</th><th class="num">SLA</th><th class="num">Meta</th><th>Estado</th></tr>{filas_s}</table></section>

<section><h2>Incidentes con impacto en el SLA</h2><p>Mantenimientos programados excluidos del cálculo:</p><ul>{filas_excl}</ul>
<table><tr><th>Inicio</th><th>Servicio</th><th>Problema</th><th>Severidad</th><th class="num">Duración</th><th>SLA</th></tr>{filas_inc}</table></section>

<section><h2>Afectaciones de terceros (fuera del cálculo del SLA)</h2>
<p>Red del cliente (OLT, fibra troncal y el sistema que gestiona las OLT) y cortes de energía pública que dejan sin respaldo
a una central o al centro de datos. Se atienden y se registran, pero no descuentan disponibilidad del SLA del CSC.</p>
<div class="kpis">{kpis_ter}
<div class="kpi"><div class="l">Tiempo total de terceros</div><div class="v">{fmt_dur(caida_terceros) if terceros else '—'}</div><div class="s">{len(terceros)} incidencias</div></div>
<div class="kpi"><div class="l">SLA si se contaran</div><div class="v">{sli_con_terceros:.4f} %</div><div class="s">solo referencial</div></div></div>
<table><tr><th>Inicio</th><th>Causa</th><th>Equipo</th><th>Problema</th><th>Severidad</th><th class="num">Duración</th><th>Ticket GLPI</th></tr>{filas_ter}</table></section>

<section><h2>Disponibilidad diaria de cámaras</h2><p>Promedio y mínimo diario del porcentaje de cámaras en línea.</p>
{svg_linea(disp, ymin=min([v for _, v in disp_min] + [97]) if disp_min else None, ymax=100, unidad=" %", meta=95)}
{svg_linea(disp_min, ymin=min([v for _, v in disp_min] + [97]) if disp_min else None, ymax=100, unidad=" %", color="#E97659")}</section>

<div class="grid2">
<section><h2>Video recibido en el CSC</h2><p>Promedio diario (Mbps).</p>{svg_linea(video, ancho=520, alto=200, color="#1E9E5A")}</section>
<section><h2>Incidentes ciudadanos abiertos (CAD)</h2><p>Promedio diario.</p>{svg_linea(incid, ancho=520, alto=200, color="#7A5AF8")}</section>
</div>

<div class="grid2">
<section><h2>Problemas por severidad</h2><p>Con tiempo medio de resolución (MTTR).</p>
<table><tr><th>Severidad</th><th class="num">Cantidad</th><th class="num">MTTR</th></tr>{filas_sev}</table></section>
<section><h2>Problemas por capa</h2><p>Dónde se concentran las fallas.</p>
<table><tr><th>Capa</th><th class="num">Problemas</th></tr>{filas_capa}</table></section>
</div>

<section><h2>Problemas más frecuentes</h2><p>Top 10 por tipo.</p>
<table><tr><th>Tipo de problema</th><th class="num">Ocurrencias</th></tr>{filas_tipo}</table></section>

<footer>CSC Ibarra · Reporte generado automáticamente desde Zabbix · Diseño de red basado en FibraPlan «Videovigilancia Ibarra 145 nodos»</footer>
</div>{marca_osc.fin()}</body></html>"""
    os.makedirs(SALIDA, exist_ok=True)
    ruta = os.path.join(SALIDA, f"Reporte_SLA_CSC_Ibarra_{doc_id}.html")
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(doc)
    print(f"[reporte] SLA global {sli_global:.4f} % · {len(incidentes)} incidentes con impacto · "
          f"{len(terceros)} de terceros fuera del SLA ({sli_con_terceros:.4f} % si se contaran) · {len(todos)} problemas")
    print(f"[reporte] guardado en {ruta.replace('/app/', 'csc-sim/')}")
    print(f"[reporte] documento {doc_id}")


if __name__ == "__main__":
    main()
