"""Crea en Zabbix todo lo del CSC Ibarra: grupos, plantillas, hosts, dependencias, mapa y dashboards.

Es idempotente: se puede ejecutar varias veces; crea lo que falte y actualiza hosts.
Con --reset borra antes todo lo creado por este script (hosts, plantillas, grupos CSC, mapa y dashboards).
"""
import argparse
import functools
import os
import sys

import diagnostico
import inventario as inv
import etapa5
import finanzas
import plantillas_lab
import snmpred
from plantillas import HISTORY, PLANTILLAS, SLA_TRIGGERS, TRENDS, VALUEMAPS
from zbx import API, ZabbixError

MAPA = "CSC Ibarra · Topología de red"
DASH = ["CSC Ibarra · Centro de operaciones", "CSC Ibarra · Cámaras", "CSC Ibarra · SLA e histórico", "CSC Ibarra · Analítica de video"]
SLA_NOMBRES = ["SLA global CSC Ibarra (periodo)", "SLA global CSC Ibarra (mensual)", "SLA por servicio (mensual)"]
SLA_TERCEROS = "Afectaciones de terceros (informativo, fuera del SLA)"
ORIGEN = {"tag": "origen", "value": "csc-sim"}
TPL_GROUP = "Templates/CSC Simulación"
# Zabbix 8.0: los items trapper solo aceptan datos de {$TRAPPER.ALLOWED_HOSTS} (por defecto 127.0.0.1).
# El simulador corre en otro contenedor, así que se permiten las redes privadas de Docker.
TRAPPER_ALLOWED = os.environ.get("TRAPPER_ALLOWED_HOSTS", "127.0.0.1,::1,10.0.0.0/8,172.16.0.0/12,192.168.0.0/16")


def log(*a):
    print("[provision]", *a, flush=True)


# ------------------------------------------------------------------ helpers
def ensure_hostgroup(api, name, cache):
    if name in cache:
        return cache[name]
    r = api.call("hostgroup.get", {"filter": {"name": [name]}, "output": ["groupid"]})
    gid = r[0]["groupid"] if r else api.call("hostgroup.create", {"name": name})["groupids"][0]
    cache[name] = gid
    return gid


def ensure_templategroup(api, name):
    r = api.call("templategroup.get", {"filter": {"name": [name]}, "output": ["groupid"]})
    return r[0]["groupid"] if r else api.call("templategroup.create", {"name": name})["groupids"][0]


def ensure_template(api, spec, tgid):
    tech = spec["host"]
    r = api.call("template.get", {"filter": {"host": [tech]}, "output": ["templateid"]})
    if r:
        tid = r[0]["templateid"]
    else:
        tid = api.call("template.create", {
            "host": tech, "name": spec["name"], "groups": [{"groupid": tgid}],
            "description": "Plantilla generada por csc-sim para la demo del Centro de Seguridad Ciudadana.",
        })["templateids"][0]
        log("plantilla creada:", spec["name"])

    # macros de la plantilla (incluye hosts permitidos para trapper)
    deseadas = dict(spec["macros"])
    deseadas["{$TRAPPER.ALLOWED_HOSTS}"] = TRAPPER_ALLOWED
    actuales = {m["macro"]: m for m in api.call("usermacro.get", {"hostids": [tid], "output": ["hostmacroid", "macro", "value"]})}
    for macro, valor in deseadas.items():
        if macro not in actuales:
            api.call("usermacro.create", {"hostid": tid, "macro": macro, "value": valor})
        elif actuales[macro]["value"] != valor:
            api.call("usermacro.update", {"hostmacroid": actuales[macro]["hostmacroid"], "value": valor})

    # value maps
    vms = {v["name"]: v["valuemapid"] for v in api.call("valuemap.get", {"hostids": [tid], "output": ["valuemapid", "name"]})}
    for name, maps in VALUEMAPS.items():
        if name not in vms:
            vms[name] = api.call("valuemap.create", {
                "hostid": tid, "name": name,
                "mappings": [{"value": a, "newvalue": b} for a, b in maps]})["valuemapids"][0]

    # items faltantes
    items_act = {i["key_"]: i for i in api.call("item.get", {"templateids": [tid], "output": ["itemid", "key_", "history", "value_type", "trends"]})}
    existing = set(items_act)
    for it in items_act.values():
        upd = {}
        if it["history"] != HISTORY:
            upd["history"] = HISTORY
        if it["value_type"] in ("0", "3") and it.get("trends") != TRENDS:
            upd["trends"] = TRENDS
        if upd:
            api.call("item.update", dict(upd, itemid=it["itemid"]))
    nuevos = []
    for key, name, vtype, units, comp, vmap in spec["items"]:
        if key in existing:
            continue
        it = {"hostid": tid, "name": name, "key_": key, "type": 2, "value_type": vtype,
              "units": units, "history": HISTORY, "tags": [{"tag": "componente", "value": comp}]}
        if vtype in (0, 3):
            it["trends"] = TRENDS
        if vmap:
            it["valuemapid"] = vms[vmap]
        nuevos.append(it)
    if nuevos:
        api.call("item.create", nuevos)

    # triggers faltantes
    trig_act = {t["description"]: t for t in api.call("trigger.get", {"templateids": [tid], "output": ["triggerid", "description", "expression", "priority"],
                                                                         "expandExpression": True, "selectTags": ["tag", "value"]})}
    nuevos_t = []
    for desc, expr, prio, tag in spec["triggers"]:
        tags = [{"tag": "componente", "value": tag}]
        if desc in SLA_TRIGGERS:
            tags.append({"tag": "sla", "value": "{$SLA.SERVICIO}"})
        if desc in trig_act:
            ta = trig_act[desc]
            upd = {}
            if sorted((t["tag"], t["value"]) for t in ta.get("tags", [])) != sorted((t["tag"], t["value"]) for t in tags):
                upd["tags"] = tags
            esperado = expr.replace("@T", tech)
            if "expression" in ta and ta["expression"].replace(" ", "") != esperado.replace(" ", ""):
                upd["expression"] = esperado
            if "priority" in ta and int(ta["priority"]) != prio:
                upd["priority"] = prio
            if upd:
                api.call("trigger.update", dict(upd, triggerid=ta["triggerid"]))
                log(f"trigger actualizado: {desc} ({', '.join(upd)})")
            continue
        nuevos_t.append({"description": desc, "expression": expr.replace("@T", tech), "priority": prio,
                         "manual_close": 1, "tags": tags})
    if nuevos_t:
        api.call("trigger.create", nuevos_t)
    return tid


def tpl_ids_for(h, tids):
    out = [tids["servidor"], tids["vms"]] if h["tpl"] == "vms" else [tids[h["tpl"]]]
    if "snmp_equipo" in tids and h["host"] in snmpred.EQUIPOS:
        out.append(tids["snmp_equipo"])
        if h["tpl"] == "olt":
            out.append(tids["snmp_ont"])
    if "rtsp" in tids and h["host"] in plantillas_lab.CAMARAS_REALES:
        out.append(tids["rtsp"])
        if h["host"] in plantillas_lab.CAMARAS_IA:
            out.append(tids["analitica"])
    return out


@functools.lru_cache(maxsize=1)
def fichas_economicas():
    return finanzas.fichas(inv.hosts())


def ensure_host(api, h, tids, gcache):
    groups = [{"groupid": ensure_hostgroup(api, g, gcache)} for g in h["groups"]]
    tags = [{"tag": k, "value": str(v)} for k, v in h["tags"].items()]
    inventory = {"location_lat": f"{h['lat']:.6f}", "location_lon": f"{h['lon']:.6f}",
                 "site_city": "Ibarra", "site_country": "Ecuador"}
    if h["ip"]:
        inventory["oob_ip"] = h["ip"]
    ex = h.get("extra", {})
    if h["tpl"] == "camara":
        inventory.update({"type": ex["tipo"], "location": f"{ex['zona']} · {ex['fat']} / {ex['fdt']} / {ex['olt']}",
                          "hardware": f"ONT {ex['ont']}", "notes": f"Pérdida óptica de diseño {ex['loss_db']} dB · margen {ex['margin_db']} dB"})
    inventory.update(finanzas.inventario_zabbix(fichas_economicas().get(h["host"])))  # serie, activo, compra, garantía
    templates = [{"templateid": t} for t in tpl_ids_for(h, tids)]
    tags.append({"tag": "servicio", "value": inv.SERVICIOS.get(h["servicio"], "Soporte")})
    params = {"name": h["name"], "groups": groups, "tags": tags, "inventory_mode": 0,
              "macros": [{"macro": "{$SLA.SERVICIO}", "value": h["sla"]}],      # TERCERO_* fuera del SLA
              "inventory": inventory, "templates": templates,
              "description": "Host simulado (datos ficticios) · demo CSC Ibarra basada en diseño FibraPlan."}
    # Zabbix rechaza enlazar una plantilla SNMP si el host aún no tiene interfaz SNMP: va primero
    puerto = snmpred.EQUIPOS.get(h["host"]) if "snmp_equipo" in tids else None
    r = api.call("host.get", {"filter": {"host": [h["host"]]}, "output": ["hostid"]})
    if r:
        params["hostid"] = r[0]["hostid"]
        if puerto:
            plantillas_lab.interfaz_snmp(api, params["hostid"], puerto)
        api.call("host.update", params)
        return r[0]["hostid"], False
    params["host"] = h["host"]
    if puerto:
        params["interfaces"] = [plantillas_lab.datos_interfaz(puerto)]
    return api.call("host.create", params)["hostids"][0], True


def host_triggers(api, hostids):
    """{hostid: {descripcion_expandida_sin_host: triggerid}} usando la descripción de plantilla."""
    out = {}
    for t in api.call("trigger.get", {"hostids": hostids, "output": ["triggerid", "description"],
                                      "selectHosts": ["hostid"]}):
        out.setdefault(t["hosts"][0]["hostid"], {})[t["description"]] = t["triggerid"]
    return out


def add_dependency(api, trig, dep, estado):
    """Acumula dependencias; se aplican todas juntas en aplicar_dependencias()."""
    estado.setdefault("deps", {}).setdefault(trig, [])
    if dep not in estado["deps"][trig]:
        estado["deps"][trig].append(dep)
    return 1


def aplicar_dependencias(api, estado):
    ok = err = 0
    for trig, deps in estado.get("deps", {}).items():
        try:
            api.call("trigger.update", {"triggerid": trig, "dependencies": [{"triggerid": d} for d in deps]})
            ok += 1
        except ZabbixError as e:
            err += 1
            if err == 1:
                log("aviso dependencia:", e)
            if err >= 3 and ok == 0:
                log("aviso: esta versión de Zabbix no permite dependencias en triggers heredados; se omiten")
                break
    return ok


def dependencies(api, hid):
    """Correlación: cámara → FDT → OLT → router. Así un corte muestra la causa raíz y no 30 alarmas."""
    trig = host_triggers(api, list(hid.values()))
    D_CAM = "Cámara sin conexión: {HOST.NAME}"
    D_FDT = "Posible corte de fibra en {HOST.NAME}: todas sus cámaras fuera de línea"
    D_OLT = "OLT sin respuesta: {HOST.NAME}"
    D_RTR = "Router sin respuesta: {HOST.NAME}"
    n = 0
    est = {}
    D_SW = "Switch del nodo sin respuesta: {HOST.NAME}"
    D_ONT = "ONT fuera de línea: {HOST.NAME}"
    for cm in inv.CAMARAS:
        D_PORT = "Puerto de cámara caído en {HOST.NAME}"
        a = trig.get(hid.get(cm["id"]), {}).get(D_CAM)
        b = trig.get(hid.get(cm["sw"]), {}).get(D_PORT)
        if a and b:
            add_dependency(api, a, b, est)          # cámara sin conexión ⟵ puerto PoE caído (causa raíz)
        for d_video in ("Flujo RTSP real caído: {HOST.NAME}", "Cámara no está grabando: {HOST.NAME}"):
            v = trig.get(hid.get(cm["id"]), {}).get(d_video)
            if v and a:
                add_dependency(api, v, a, est)      # sin video ni grabación ⟵ cámara sin conexión
        cadena = [(cm["id"], D_CAM), (cm["sw"], D_SW), (cm["ont_host"], D_ONT), (cm["fdt"], D_FDT)]
        for (h1, d1), (h2, d2) in zip(cadena, cadena[1:]):
            a = trig.get(hid.get(h1), {}).get(d1)
            b = trig.get(hid.get(h2), {}).get(d2)
            if a and b:
                n += add_dependency(api, a, b, est); est['ok'] = est.get('ok') or n > 0
    for fid, (olt, _, _) in inv.FDTS.items():
        a = trig.get(hid[fid], {}).get(D_FDT)
        b = trig.get(hid[olt], {}).get(D_OLT)
        if a and b:
            n += add_dependency(api, a, b, est); est['ok'] = est.get('ok') or n > 0
    for sid, s in inv.SITIOS.items():
        a = trig.get(hid[s["olt"]], {}).get(D_OLT)
        b = trig.get(hid[s["router"]], {}).get(D_RTR)
        if a and b:
            n += add_dependency(api, a, b, est); est['ok'] = est.get('ok') or n > 0
    # Energía pública: si las baterías de la central (o la UPS del centro de datos) se agotan, la causa raíz es el corte
    # eléctrico (tercero) y no el router o el servidor que se apaga por eso.
    D_BAT = "Baterías críticas en {HOST.NAME} (< 25 %)"
    for sid, s in inv.SITIOS.items():
        a = trig.get(hid[s["router"]], {}).get(D_RTR)
        b = trig.get(hid[s["rect"]], {}).get(D_BAT)
        if a and b:
            n += add_dependency(api, a, b, est)
    bat_ups = trig.get(hid.get("UPS-CSC-01"), {}).get(D_BAT)
    for h, _, tpl, _, _ in inv.CSC_CORE:
        if tpl in ("servidor", "vms", "storage", "db", "app") and bat_ups:
            for desc, t in trig.get(hid.get(h), {}).items():
                if desc in SLA_TRIGGERS:
                    n += add_dependency(api, t, bat_ups, est)
    e = inv.ECU911
    a = trig.get(hid.get(e["host"]), {}).get("Sin comunicación con {HOST.NAME}")
    b = trig.get(hid.get(e["enlace"]), {}).get("Enlace caído: {HOST.NAME}")
    if a and b:
        n += add_dependency(api, a, b, est)
    n = aplicar_dependencias(api, est)
    log(f"dependencias configuradas: {n} triggers")


# ------------------------------------------------------------------ mapa
def icon_ids(api):
    imgs = api.call("image.get", {"output": ["imageid", "name"], "filter": {"imagetype": 1}})
    by = {i["name"].lower(): i["imageid"] for i in imgs}

    def pick(*words):
        for w in words:
            cands = sorted([n for n in by if w in n], key=lambda n: ("(64)" not in n, "(48)" not in n, n))
            if cands:
                return by[cands[0]]
        return imgs[0]["imageid"]

    return {"router": pick("router"), "switch": pick("switch"), "server": pick("server"),
            "firewall": pick("firewall", "router"), "cloud": pick("cloud"), "db": pick("database", "disk", "server"),
            "storage": pick("disk_array", "storage", "san", "server"), "power": pick("ups", "power", "generator", "server"),
            "cabinet": pick("rack", "patch", "network", "switch"), "camera": pick("video", "camera", "webcam", "notebook", "server"),
            "ont": pick("hub", "network", "switch"), "building": pick("satellite", "cloud", "network")}


def borrar_mapas(api):
    ms = api.call("map.get", {"search": {"name": "CSC Ibarra"}, "startSearch": True, "output": ["sysmapid", "name"]})
    # primero el principal (referencia a los submapas), luego los submapas
    for m in sorted(ms, key=lambda x: x["name"] != MAPA):
        api.call("map.delete", [m["sysmapid"]])


def build_submaps(api, hid, ic):
    """Un mapa por FDT con cada nodo de videovigilancia: ONT → switch PoE → cámara."""
    ids = {}
    for fid, (olt, _, _) in inv.FDTS.items():
        cams = [c for c in inv.CAMARAS if c["fdt"] == fid]
        sel, links, n = [], [], 0

        def el(host, x, y, icon, label):
            nonlocal n
            n += 1
            sel.append({"selementid": str(n), "elementtype": 0, "elements": [{"hostid": hid[host]}],
                        "iconid_off": ic[icon], "x": x, "y": y, "label": label})
            return str(n)

        cols = 8
        e_olt = el(olt, 360, 40, "switch", "{HOST.NAME}")
        e_fdt = el(fid, 760, 40, "cabinet", "{HOST.HOST}\n{HOST.NAME}")
        links.append({"selementid1": e_olt, "selementid2": e_fdt, "label": "Feeder GPON", "color": "1E88E5"})
        for i, c in enumerate(cams):
            x = 90 + (i % cols) * 190
            y = 200 + (i // cols) * 380
            e_ont = el(c["ont_host"], x, y, "ont", "{HOST.HOST}")
            e_sw = el(c["sw"], x, y + 110, "switch", "{HOST.HOST}")
            e_cam = el(c["id"], x, y + 220, "camera", c["id"] + "\n" + c["tipo"])
            links += [{"selementid1": e_fdt, "selementid2": e_ont, "label": c["fat"], "color": "1E88E5"},
                      {"selementid1": e_ont, "selementid2": e_sw, "label": "Eth", "color": "2E7D32"},
                      {"selementid1": e_sw, "selementid2": e_cam, "label": "PoE", "color": "F9A825"}]
        nombre = f"CSC Ibarra · Nodos {fid} ({len(cams)} cámaras)"
        ids[fid] = api.call("map.create", {"name": nombre, "width": 1660, "height": 200 + ((len(cams) - 1) // cols + 1) * 380,
                                           "label_type": 0, "expand_problem": 1, "highlight": 1,
                                           "selements": sel, "links": links})["sysmapids"][0]
    log(f"submapas de nodos creados: {len(ids)}")
    return ids


def build_map(api, hid):
    borrar_mapas(api)
    ic = icon_ids(api)
    try:
        sub = build_submaps(api, hid, ic)
    except ZabbixError as e:
        log("aviso: submapas de nodos:", e)
        sub = {}
    P = {}  # host -> (x, y, icono)
    P.update({"WAN-ISP-01": (1000, 50, "cloud"), "WAN-ISP-02": (1300, 50, "cloud"),
              "FW-CSC-01": (1000, 170, "firewall"), "FW-CSC-02": (1300, 170, "firewall"),
              "SW-CORE-01": (1000, 290, "switch"), "SW-CORE-02": (1300, 290, "switch"),
              "SW-DC-01": (330, 290, "switch"), "SW-SALA-01": (1700, 290, "switch"),
              "RTR-CSC-01": (1150, 450, "router"), "RTR-SAI-01": (700, 620, "router"), "RTR-CAR-01": (1650, 620, "router"),
              "OLT-001": (1150, 780, "switch"), "OLT-002": (700, 780, "switch"), "OLT-003": (1650, 780, "switch"),
              "ENL-E01": (900, 520, "cloud"), "ENL-E02": (1175, 640, "cloud"), "ENL-E03": (1420, 520, "cloud"),
              "RECT-CSC-01": (1010, 420, "power"),
              inv.ECU911["enlace"]: (1440, 450, "cloud"), inv.ECU911["host"]: (1760, 450, "building"), "RECT-SAI-01": (560, 620, "power"), "RECT-CAR-01": (1790, 620, "power")})
    xs = {"FDT-006": 600, "FDT-007": 760, "FDT-001": 950, "FDT-002": 1050, "FDT-003": 1150, "FDT-004": 1250,
          "FDT-005": 1350, "FDT-008": 1550, "FDT-009": 1650, "FDT-010": 1750}
    for f, x in xs.items():
        P[f] = (x, 940, "cabinet")
    grid = [["SRV-VMS-MGMT", "SRV-VMS-REC-01", "SRV-VMS-REC-02", "SRV-VMS-REC-03"],
            ["STG-NAS-01", "SRV-LPR-01", "SRV-VIDEOWALL", "SRV-BACKUP-01"],
            ["DB-INCIDENTES-01", "DB-INCIDENTES-02", "DB-VMS-01", "DB-LPR-01"],
            ["APP-CAD", "APP-PORTAL", "APP-API", "APP-GIS"],
            ["APP-NOTIF", "APP-VMS-WEB", "SRV-AD-01", "CSC-KPI"],
            ["UPS-CSC-01", "GEN-CSC-01", "AMB-DC-CSC"]]
    for r, fila in enumerate(grid):
        for c, h in enumerate(fila):
            icon = "db" if h.startswith("DB") else "storage" if h.startswith("STG") else \
                "power" if h[:3] in ("UPS", "GEN", "AMB") else "server"
            P[h] = (90 + c * 150, 420 + r * 110, icon)

    sel, sid = [], {}
    for i, (h, (x, y, icon)) in enumerate(P.items(), start=1):
        if h not in hid:
            continue
        sid[h] = str(i)
        if h in sub:   # el FDT abre su submapa de nodos (ONT, switch PoE, cámara)
            ncam = sum(1 for c in inv.CAMARAS if c["fdt"] == h)
            sel.append({"selementid": str(i), "elementtype": 1, "elements": [{"sysmapid": sub[h]}],
                        "iconid_off": ic[icon], "x": x, "y": y, "label": f"{h}\n{ncam} nodos · clic para abrir"})
            continue
        sel.append({"selementid": str(i), "elementtype": 0, "elements": [{"hostid": hid[h]}],
                    "iconid_off": ic[icon], "x": x, "y": y, "label": "{HOST.HOST}\n{HOST.NAME}" if h.startswith(("FDT", "ENL")) else "{HOST.NAME}"})

    trig = host_triggers(api, list(hid.values()))
    lnk_down = "Enlace caído: {HOST.NAME}"

    def L(a, b, label="", trig_host=None, color="2E7D32"):
        if a not in sid or b not in sid:
            return None
        d = {"selementid1": sid[a], "selementid2": sid[b], "label": label, "color": color}
        t = trig_host and trig.get(hid[trig_host], {}).get(lnk_down)
        if t:
            d["linktriggers"] = [{"triggerid": t, "drawtype": 2, "color": "DD0000"}]
        return d

    links = [L("WAN-ISP-01", "FW-CSC-01", "1G"), L("WAN-ISP-02", "FW-CSC-02", "500M"),
             L("FW-CSC-01", "FW-CSC-02", "HA", color="888888"),
             L("FW-CSC-01", "SW-CORE-01", "10G"), L("FW-CSC-02", "SW-CORE-02", "10G"),
             L("SW-CORE-01", "SW-CORE-02", "2×40G"), L("SW-CORE-01", "SW-DC-01", "10G"), L("SW-CORE-02", "SW-DC-01", "10G"),
             L("SW-CORE-02", "SW-SALA-01", "10G"),
             L("SW-CORE-01", "RTR-CSC-01", "10G"), L("SW-CORE-02", "RTR-CSC-01", "10G"),
             L("RTR-CSC-01", "ENL-E01", "E01"), L("ENL-E01", "RTR-SAI-01", "E01", "ENL-E01"),
             L("RTR-SAI-01", "ENL-E02", "E02"), L("ENL-E02", "RTR-CAR-01", "E02", "ENL-E02"),
             L("RTR-CAR-01", "ENL-E03", "E03"), L("ENL-E03", "RTR-CSC-01", "E03", "ENL-E03"),
             L("RTR-CSC-01", inv.ECU911["enlace"], "100G", inv.ECU911["enlace"], color="1565C0"),
             L(inv.ECU911["enlace"], inv.ECU911["host"], "100G", inv.ECU911["enlace"], color="1565C0")]
    for s in inv.SITIOS.values():
        links.append(L(s["router"], s["olt"], "2×10G"))
        links.append(L(s["rect"], s["router"], "−48V", color="AA8800"))
    for f, (olt, _, _) in inv.FDTS.items():
        links.append(L(olt, f, "GPON"))
    links = [l for l in links if l]
    # Las líneas que pasan por los ENL heredan el color rojo del trigger del enlace
    for l in links:
        if "linktriggers" not in l:
            for e in ("ENL-E01", "ENL-E02", "ENL-E03"):
                if sid.get(e) in (l["selementid1"], l["selementid2"]):
                    t = trig.get(hid[e], {}).get(lnk_down)
                    if t:
                        l["linktriggers"] = [{"triggerid": t, "drawtype": 2, "color": "DD0000"}]
    for l in links:
        if "linktriggers" in l:
            l["indicator_type"] = 1
    base = {"name": MAPA, "width": 1900, "height": 1040, "label_type": 0,
            "expand_problem": 1, "highlight": 1, "selements": sel}
    try:
        mid = api.call("map.create", dict(base, links=links))["sysmapids"][0]
    except ZabbixError as e:
        log("aviso: mapa con indicadores rechazado; se crea sin colorear enlaces:", e)
        plain = [{k: v for k, v in l.items() if k not in ("linktriggers", "indicator_type")} for l in links]
        mid = api.call("map.create", dict(base, links=plain))["sysmapids"][0]
    log("mapa creado:", MAPA)
    return mid


# ------------------------------------------------------------------ dashboards
def widget(t, name, x, y, w, h, fields, view_mode=0):
    return {"type": t, "name": name, "x": x, "y": y, "width": w, "height": h, "view_mode": view_mode, "fields": fields}


def gfields(gids, prefix="groupids"):
    return [{"type": 2, "name": f"{prefix}.{i}", "value": g} for i, g in enumerate(gids)]


def _sin_alt(widgets):
    return [{k: v for k, v in w.items() if k != "_alt"} for w in widgets if w]


def create_dashboard(api, name, widgets=None, display_period=30, paginas=None):
    """paginas: [(nombre, widgets)] para un dashboard de varias páginas; si no, una sola página con `widgets`."""
    paginas = paginas or [("", widgets)]
    # público (solo lectura) para que los usuarios del CSC lo vean; se actualiza en su lugar porque los reportes
    # programados lo referencian y Zabbix no deja borrarlo
    params = {"name": name, "display_period": display_period, "auto_start": 0, "private": 0,
              "pages": [dict({"widgets": _sin_alt(w)}, **({"name": n} if n else {})) for n, w in paginas]}
    try:
        _crear_o_actualizar(api, params)
        log("dashboard creado:", name)
        return
    except ZabbixError as e:
        log(f"aviso: dashboard completo rechazado ({e}); probando widget por widget")
    params["pages"] = [dict({"widgets": _widgets_validos(api, name, w)}, **({"name": n} if n else {})) for n, w in paginas]
    if any(p["widgets"] for p in params["pages"]):
        _crear_o_actualizar(api, params)
        log(f"dashboard creado: {name} (con widgets omitidos)")


def _crear_o_actualizar(api, params):
    actual = api.call("dashboard.get", {"filter": {"name": [params["name"]]}, "output": ["dashboardid"]})
    if actual:
        api.call("dashboard.update", dict(params, dashboardid=actual[0]["dashboardid"]))
    else:
        api.call("dashboard.create", params)


def _widgets_validos(api, name, widgets):
    """Prueba cada widget (y sus variantes _alt) en un dashboard temporal y devuelve los que Zabbix acepta."""
    ok = []
    for w in [w for w in widgets if w]:
        variantes = [w] + [dict(w, fields=f) for f in w.get("_alt", [])]
        for v in variantes:
            v = {k: val for k, val in v.items() if k != "_alt"}
            try:
                test = {"name": name + " (prueba)", "pages": [{"widgets": [v]}]}
                did = api.call("dashboard.create", test)["dashboardids"][0]
                api.call("dashboard.delete", [did])
                ok.append(v)
                break
            except ZabbixError as e:
                err = e
        else:
            log(f"  widget omitido '{w['name']}': {err}")
    return ok


def build_dashboards(api, gcache, hid, mapid):
    all_csc = [g for n, g in gcache.items() if n.startswith("CSC/")]
    geo = [g for n, g in gcache.items() if n.startswith("CSC/") and not n.startswith("CSC/Nodos")]
    cams = [gcache[n] for n in gcache if n.startswith("CSC/Cámaras/") and not n.startswith("CSC/Cámaras/Zona")]
    infra = [g for n, g in gcache.items() if n.startswith("CSC/") and not n.startswith("CSC/Cámaras")]
    ibarra = "0.3400,-78.1300,13"

    kpi_items = {i["key_"]: i["itemid"] for i in api.call("item.get", {"hostids": [hid["CSC-KPI"]], "output": ["itemid", "key_"]})}

    def item_w(key, name, x, w=12):
        if key not in kpi_items:
            return None
        wd = widget("item", name, x, 0, w, 3, [{"type": 4, "name": "itemid.0", "value": kpi_items[key]}])
        wd["_alt"] = [[{"type": 4, "name": "itemid", "value": kpi_items[key]}]]
        return wd

    w1 = [item_w("csc.kpi.cams_online", "Cámaras en línea", 0), item_w("csc.kpi.avail", "Disponibilidad", 12),
          item_w("csc.kpi.cams_rec", "Cámaras grabando", 24), item_w("csc.kpi.video_total", "Video al CSC", 36),
          item_w("csc.kpi.incidents", "Incidentes abiertos (CAD)", 48), item_w("csc.kpi.events", "Fallas simuladas activas", 60)]
    w1 = [w for w in w1 if w]
    w1 += [
        widget("geomap", "Mapa de cámaras e infraestructura · Ibarra", 0, 3, 44, 12,
               gfields(geo) + [{"type": 1, "name": "default_view", "value": ibarra},
                               {"type": 1, "name": "reference", "value": "CSCGM"}]),
        widget("problems", "Problemas activos", 44, 3, 28, 12,
               gfields(all_csc) + [{"type": 0, "name": "show_tags", "value": 3}]),
        widget("problemsbysv", "Problemas por grupo", 0, 15, 72, 5, gfields(all_csc)),
    ]
    if mapid:
        wm = widget("map", "Topología de red", 0, 20, 72, 16, [{"type": 8, "name": "sysmapid", "value": mapid}])
        wm["_alt"] = [[{"type": 8, "name": "sysmapid.0", "value": mapid}]]
        w1.append(wm)
    create_dashboard(api, DASH[0], w1)

    w2 = [
        widget("honeycomb", "Estado de las 145 cámaras", 0, 0, 72, 10,
               gfields(cams) + [{"type": 1, "name": "items.0", "value": "Estado de conexión"},
                                {"type": 1, "name": "primary_label", "value": "{HOST.HOST}"},
                                {"type": 1, "name": "thresholds.0.color", "value": "E45959"},
                                {"type": 1, "name": "thresholds.0.threshold", "value": "0"},
                                {"type": 1, "name": "thresholds.1.color", "value": "59DB8F"},
                                {"type": 1, "name": "thresholds.1.threshold", "value": "1"}]),
        widget("geomap", "Cámaras por ubicación", 0, 10, 40, 12,
               gfields(cams) + [{"type": 1, "name": "default_view", "value": ibarra},
                                {"type": 1, "name": "reference", "value": "CSCGC"}]),
        widget("problems", "Problemas de cámaras y planta externa", 40, 10, 32, 12,
               gfields(cams + [gcache["CSC/Planta externa/FDT"], gcache["CSC/Red/OLT GPON"]])),
    ]
    create_dashboard(api, DASH[1], w2)
    _ = infra



# ------------------------------------------------------------------ servicios y SLA
def build_services_terceros(api):
    """Árbol aparte, fuera del servicio integral: afectaciones de terceros (sla=TERCERO_*). Solo informa."""
    existentes = {s["name"]: s["serviceid"] for s in api.call("service.get", {"output": ["serviceid", "name"],
                  "filter": {"name": [inv.TERCEROS_RAIZ, *inv.TERCEROS.values()]}})}
    hijos = []
    for orden, (code, nombre) in enumerate(inv.TERCEROS.items()):
        if nombre not in existentes:
            existentes[nombre] = api.call("service.create", {
                "name": nombre, "algorithm": 2, "sortorder": orden,
                "problem_tags": [{"tag": "sla", "operator": 0, "value": code}],
                "tags": [ORIGEN, {"tag": "nivel", "value": "tercero"}, {"tag": "codigo", "value": code}],
                "description": "Afectación de un tercero: se gestiona, pero no entra en el cálculo del SLA del CSC.",
            })["serviceids"][0]
        hijos.append({"serviceid": existentes[nombre]})
    if inv.TERCEROS_RAIZ not in existentes:
        existentes[inv.TERCEROS_RAIZ] = api.call("service.create", {
            "name": inv.TERCEROS_RAIZ, "algorithm": 2, "sortorder": 99, "children": hijos,
            "tags": [ORIGEN, {"tag": "nivel", "value": "terceros"}],
            "description": "Red del cliente (OLT, fibra troncal y su gestión) y energía pública. Fuera del SLA.",
        })["serviceids"][0]
        log("servicios de terceros creados")
    return existentes


def build_services(api):
    """Árbol: raíz «CSC Ibarra · Servicio integral» con un hijo por servicio de negocio.
    Cada hijo se pone en falla con los problemas que llevan el tag sla=<código>."""
    build_services_terceros(api)
    raiz = api.call("service.get", {"filter": {"name": [inv.SERVICIO_RAIZ]}, "output": ["serviceid"]})
    if raiz:
        ids = {s["name"]: s["serviceid"] for s in api.call("service.get", {"tags": [{"tag": "origen", "value": "csc-sim", "operator": 1}],
                                                                           "output": ["serviceid", "name"]})}
        return ids[inv.SERVICIO_RAIZ], ids
    hijos = []
    ids = {}
    for orden, (code, nombre) in enumerate(inv.SERVICIOS.items()):
        sid = api.call("service.create", {
            "name": nombre, "algorithm": 2, "sortorder": orden,
            "problem_tags": [{"tag": "sla", "operator": 0, "value": code}],
            "tags": [ORIGEN, {"tag": "nivel", "value": "servicio"}, {"tag": "codigo", "value": code}],
            "description": f"Servicio de negocio del CSC Ibarra. Se considera caído con problemas que llevan el tag sla={code}.",
        })["serviceids"][0]
        hijos.append({"serviceid": sid})
        ids[nombre] = sid
    rid = api.call("service.create", {
        "name": inv.SERVICIO_RAIZ, "algorithm": 2, "sortorder": 0, "children": hijos,
        "tags": [ORIGEN, {"tag": "nivel", "value": "global"}, {"tag": "sla", "value": "global"}],
        "description": "Servicio integral del Centro de Seguridad Ciudadana: cae si cae cualquiera de sus servicios.",
    })["serviceids"][0]
    ids[inv.SERVICIO_RAIZ] = rid
    log(f"servicios creados: {len(ids)}")
    return rid, ids


def terceros_historicos(api, inicio):
    """Alarmas de terceros registradas antes de esta regla, con el sla de un servicio: se excluyen por su periodo.
    Las nuevas ya llevan sla=TERCERO_* y no afectan el SLA."""
    nombres = [h["host"] for h in inv.hosts() if h["tercero"]]
    hostids = [h["hostid"] for h in api.call("host.get", {"filter": {"host": nombres}, "output": ["hostid"]})]
    if not hostids:
        return []
    evs = api.call("event.get", {"source": 0, "object": 0, "value": 1, "time_from": inicio, "hostids": hostids,
                                 "tags": [{"tag": "sla", "operator": 4}], "selectTags": ["tag", "value"],
                                 "selectHosts": ["host"], "output": ["clock", "name", "r_eventid"]})
    evs = [e for e in evs if not any(t["tag"] == "sla" and t["value"].startswith("TERCERO") for t in e["tags"])]
    rids = [e["r_eventid"] for e in evs if e["r_eventid"] != "0"]
    fin = {r["eventid"]: int(r["clock"]) for r in (api.call("event.get", {"eventids": rids, "output": ["eventid", "clock"]})
                                                  if rids else [])}
    ventanas = {}                 # Zabbix no acepta dos periodos iguales: las alarmas del mismo corte van juntas
    for e in sorted(evs, key=lambda x: int(x["clock"])):
        if e["r_eventid"] in fin and fin[e["r_eventid"]] > int(e["clock"]):
            host = e["hosts"][0]["host"] if e["hosts"] else ""
            ventanas.setdefault((int(e["clock"]), fin[e["r_eventid"]]), []).append(f"{host} · {e['name']}")
    return [{"name": ("Tercero · " + v[0] + (f" (+{len(v) - 1} alarmas)" if len(v) > 1 else ""))[:255],
             "period_from": a0, "period_to": a1} for (a0, a1), v in sorted(ventanas.items())]


def build_slas(api, inicio):
    existentes = {s["name"]: s for s in api.call("sla.get", {"filter": {"name": SLA_NOMBRES + [SLA_TERCEROS]},
                                                           "output": ["slaid", "name"], "selectExcludedDowntimes": "extend"})}
    # Mantenimiento programado excluido del SLA (actualización del CAD, 40 min de madrugada)
    mant = inicio + 27 * 86400 + 2 * 3600
    excl = [{"name": "Mantenimiento programado · actualización CAD", "period_from": mant, "period_to": mant + 40 * 60}]
    previo = next((s for s in existentes.values() if s["name"] in SLA_NOMBRES), None)
    if previo:      # el inicio del periodo se mueve con los días: las exclusiones propias ya creadas se conservan tal cual
        excl = [{k: x[k] for k in ("name", "period_from", "period_to")} for x in previo.get("excluded_downtimes", [])
                if not x["name"].startswith("Tercero ·")] or excl
    excl += terceros_historicos(api, inicio)
    defs = [
        (SLA_NOMBRES[0], 4, inv.SLO_GLOBAL, [{"tag": "nivel", "operator": 0, "value": "global"}]),
        (SLA_NOMBRES[1], 2, inv.SLO_GLOBAL, [{"tag": "nivel", "operator": 0, "value": "global"}]),
        (SLA_NOMBRES[2], 2, inv.SLO_SERVICIO, [{"tag": "nivel", "operator": 0, "value": "servicio"}]),
    ]
    def clave(lista):
        return sorted((x["name"], int(x["period_from"]), int(x["period_to"])) for x in lista)
    out = {}
    for nombre, periodo, slo, stags in defs:
        if nombre in existentes:
            s = existentes[nombre]
            out[nombre] = s["slaid"]
            if clave(s.get("excluded_downtimes", [])) != clave(excl):
                api.call("sla.update", {"slaid": s["slaid"], "excluded_downtimes": excl})
                log(f"SLA {nombre}: {len(excl) - 1} periodos de terceros excluidos")
            continue
        out[nombre] = api.call("sla.create", {
            "name": nombre, "period": periodo, "slo": slo, "effective_date": inicio,
            "timezone": "America/Guayaquil", "status": 1, "service_tags": stags,
            "excluded_downtimes": excl,
            "description": "SLA de la demo CSC Ibarra (datos sintéticos).",
        })["slaids"][0]
        log("SLA creado:", nombre)
    if SLA_TERCEROS in existentes:
        out[SLA_TERCEROS] = existentes[SLA_TERCEROS]["slaid"]
    else:
        out[SLA_TERCEROS] = api.call("sla.create", {
            "name": SLA_TERCEROS, "period": 2, "slo": inv.SLO_SERVICIO, "effective_date": inicio,
            "timezone": "America/Guayaquil", "status": 1, "service_tags": [{"tag": "nivel", "operator": 0, "value": "tercero"}],
            "description": "Solo informativo: disponibilidad afectada por la red del cliente (OLT, fibra troncal y su gestión) "
                           "y por la energía pública. No entra en el SLA del CSC.",
        })["slaids"][0]
        log("SLA creado:", SLA_TERCEROS)
    return out, excl


def grafica(nombre, x, y, w, h, series, desde="now-60d"):
    """series: [(nombre visible del host, item, color)]"""
    f = [{"type": 1, "name": "time_period.from", "value": desde}, {"type": 1, "name": "time_period.to", "value": "now"}]
    alt = [{"type": 1, "name": "time_from", "value": desde}, {"type": 1, "name": "time_to", "value": "now"}]
    for i, (host, item, color) in enumerate(series):
        for lst in (f, alt):
            lst += [{"type": 1, "name": f"ds.{i}.hosts.0", "value": host},
                    {"type": 1, "name": f"ds.{i}.items.0", "value": item},
                    {"type": 1, "name": f"ds.{i}.color", "value": color}]
    wd = widget("svggraph", nombre, x, y, w, h, f)
    wd["_alt"] = [alt]
    return wd


def build_dashboard_analitica(api):
    colores = ["1E88E5", "FB8C00", "43A047", "8E24AA"]
    clases = [("Personas", "Analítica · Personas*"), ("Vehículos", "Analítica · Vehículos*"), ("Bicicletas", "Analítica · Bicicletas*"),
              ("Cuadros analizados por segundo", "Analítica · Cuadros*")]
    create_dashboard(api, DASH[3], [
        grafica(f"{titulo} · última hora", 36 * (i % 2), 8 * (i // 2), 36, 8,
                [(f"{c}*", item, color) for c, color in zip(plantillas_lab.CAMARAS_IA, colores)], "now-1h")
        for i, (titulo, item) in enumerate(clases)])


def build_sla_dashboard(api, hid, slas, servicios):
    raiz = servicios.get(inv.SERVICIO_RAIZ)

    def sla_w(nombre, x, y, w, h, slaid, serviceid=None, periodos=6):
        f = [{"type": 10, "name": "slaid.0", "value": slaid}, {"type": 0, "name": "show_periods", "value": periodos}]
        alt = [{"type": 10, "name": "slaid", "value": slaid}, {"type": 0, "name": "show_periods", "value": periodos}]
        if serviceid:
            f.append({"type": 9, "name": "serviceid.0", "value": serviceid})
            alt.append({"type": 9, "name": "serviceid", "value": serviceid})
        wd = widget("slareport", nombre, x, y, w, h, f)
        wd["_alt"] = [alt]
        return wd

    w = [
        sla_w("SLA global · últimos 60 días (meta 99.97 %)", 0, 0, 36, 5, slas[SLA_NOMBRES[0]], raiz, 1),
        sla_w("SLA global por mes", 36, 0, 36, 5, slas[SLA_NOMBRES[1]], raiz, 3),
        sla_w("SLA por servicio · mes actual", 0, 5, 72, 9, slas[SLA_NOMBRES[2]], None, 1),
        grafica("Disponibilidad de cámaras · 60 días", 0, 14, 36, 8, [("CSC Ibarra · Indicadores generales", "Disponibilidad de cámaras", "1E88E5")]),
        grafica("Video recibido en el CSC · 60 días", 36, 14, 36, 8, [("CSC Ibarra · Indicadores generales", "Video total recibido en el CSC", "43A047")]),
        grafica("Tráfico del anillo IP/MPLS · 60 días", 0, 22, 36, 8, [("Enlace E01*", "Tráfico entrante", "FB8C00"), ("Enlace E02*", "Tráfico entrante", "8E24AA"), ("Enlace E03*", "Tráfico entrante", "00ACC1")]),
        grafica("Tiempo de respuesta del CAD · 60 días", 36, 22, 36, 8, [("Sistema de despacho*", "Tiempo de respuesta", "E53935")]),
    ]
    if SLA_TERCEROS in slas:
        w.append(sla_w("Afectaciones de terceros por mes · informativo, fuera del SLA (OLT, fibra troncal, energía pública)",
                       0, 30, 72, 5, slas[SLA_TERCEROS], None, 3))
    create_dashboard(api, DASH[2], w)



# ------------------------------------------------------------------ proxies, TimescaleDB y host de la Mac
def ensure_proxies(api):
    ids = {p["name"]: p["proxyid"] for p in api.call("proxy.get", {"filter": {"name": list(inv.PROXIES.values())},
                                                                     "output": ["proxyid", "name"]})}
    for sid, nombre in inv.PROXIES.items():
        if nombre not in ids:
            ids[nombre] = api.call("proxy.create", {"name": nombre, "operating_mode": 0,
                                                     "description": f"Proxy activo de la central {inv.SITIOS[sid]['nombre']}"})["proxyids"][0]
            log("proxy creado:", nombre)
    return ids


def asignar_proxies(api, hid):
    """Cada host de una central queda monitoreado por el proxy de esa central; el núcleo, por el servidor."""
    pids = ensure_proxies(api)
    grupos = {}
    for h in inv.hosts():
        prox = inv.PROXIES.get(h["sitio"])
        grupos.setdefault(prox, []).append(hid[h["host"]])
    for prox, hosts in grupos.items():
        extra = {"monitored_by": 1, "proxyid": pids[prox]} if prox else {"monitored_by": 0}
        try:
            api.call("host.massupdate", dict(extra, hosts=[{"hostid": x} for x in hosts]))
        except ZabbixError:
            for x in hosts:
                api.call("host.update", dict(extra, hostid=x))
    log("hosts asignados a proxies: " + ", ".join(f"{p or 'servidor'} {len(v)}" for p, v in grupos.items()))


def compresion_timescaledb(api, activa=True):
    try:
        api.call("housekeeping.update", {"hk_history_global": 1, "hk_history": HISTORY,
                                         "hk_trends_global": 1, "hk_trends": TRENDS,
                                         "compression_status": int(activa), "compress_older": "7d"})
        log("TimescaleDB: compresión " + ("activada para datos de más de 7 días" if activa else "desactivada durante la carga histórica"))
    except ZabbixError as e:
        log("aviso: no se pudo cambiar la compresión (¿base sin TimescaleDB?):", e)


def host_mac(api, gcache):
    nombre = os.environ.get("MAC_AGENT_HOST", "").strip()
    if not nombre:
        return
    tpl = api.call("template.get", {"filter": {"name": ["macOS by Zabbix agent"]}, "output": ["templateid"]})
    if not tpl or api.call("host.get", {"filter": {"host": [nombre]}, "output": ["hostid"]}):
        return
    api.call("host.create", {"host": nombre, "name": nombre, "templates": [{"templateid": tpl[0]["templateid"]}],
                             "groups": [{"groupid": ensure_hostgroup(api, "Workstations", gcache)}],
                             "interfaces": [{"type": 1, "main": 1, "useip": 0, "ip": "", "dns": "host.docker.internal", "port": "10050"}]})
    log("host de la Mac creado:", nombre)


def scripts_red(api, gcache):
    """Ping y Traceroute simulados en el menú de cada host del CSC. Son webhooks: no ejecutan comandos."""
    gid = ensure_hostgroup(api, "CSC", gcache)          # aplica también a los subgrupos CSC/…
    for nombre, orden in (("Ping simulado", "ping"), ("Traceroute simulado", "traceroute")):
        js = ("var p = JSON.parse(value), r = new HttpRequest();\n"
              f"return r.get('http://csc-sim:{diagnostico.PUERTO}/{orden}?host=' + encodeURIComponent(p.host));")
        params = {"name": nombre, "type": 5, "scope": 2, "command": js, "timeout": "10s", "groupid": gid, "host_access": 2,
                  "menu_path": "Red CSC", "parameters": [{"name": "host", "value": "{HOST.HOST}"}],
                  "description": "Simulado según el estado actual de la red y las fallas activas. No envía paquetes reales."}
        r = api.call("script.get", {"filter": {"name": [nombre]}, "output": ["scriptid"]})
        if r:
            api.call("script.update", dict(params, scriptid=r[0]["scriptid"]))
        else:
            api.call("script.create", params)
            log("acción de host creada:", nombre)


# ------------------------------------------------------------------ reset
def reset(api):
    for name in DASH:
        for d in api.call("dashboard.get", {"filter": {"name": [name]}, "output": ["dashboardid"]}):
            api.call("dashboard.delete", [d["dashboardid"]])
    borrar_mapas(api)
    sl = api.call("sla.get", {"filter": {"name": SLA_NOMBRES + [SLA_TERCEROS]}, "output": ["slaid"]})
    if sl:
        api.call("sla.delete", [x["slaid"] for x in sl])
    sv = api.call("service.get", {"tags": [{"tag": "origen", "value": "csc-sim", "operator": 1}], "output": ["serviceid"]})
    if sv:
        api.call("service.delete", [x["serviceid"] for x in sv])
    names = [h["host"] for h in inv.hosts()]
    hs = api.call("host.get", {"filter": {"host": names}, "output": ["hostid"]})
    if hs:
        api.call("host.delete", [h["hostid"] for h in hs])
    ts = api.call("template.get", {"filter": {"host": [p["host"] for p in PLANTILLAS.values()] + plantillas_lab.NOMBRES},
                                   "output": ["templateid"]})
    if ts:
        api.call("template.delete", [t["templateid"] for t in ts])
    gs = api.call("hostgroup.get", {"search": {"name": "CSC/"}, "startSearch": True, "output": ["groupid"]})
    if gs:
        api.call("hostgroup.delete", [g["groupid"] for g in gs])
    log(f"reset: {len(hs)} hosts, {len(ts)} plantillas, {len(gs)} grupos eliminados")


# ------------------------------------------------------------------ main
def opcional(nombre, paso, *args):
    """Un paso que no debe detener el aprovisionamiento si esta versión de Zabbix lo rechaza."""
    try:
        return paso(*args)
    except ZabbixError as e:
        log(f"aviso: {nombre}:", e)


def plantillas_etapa2(api, tgid, tids):
    """Plantillas SNMP, RTSP y analítica (etapas 2 y 4). Devuelve si quedaron disponibles."""
    if os.environ.get("SNMP_AGENTE", "0") != "1":
        return False
    creadas = opcional("plantillas SNMP/RTSP", plantillas_lab.crear, api, tgid, log)
    if creadas is None:
        return False
    tids.update(creadas)
    return True


def provision(api, inicio=None, con_proxies=None, compresion=True):
    if con_proxies is None:
        con_proxies = os.environ.get("LAB_PROXIES", "0") == "1"
    tgid = ensure_templategroup(api, TPL_GROUP)
    tids = {k: ensure_template(api, spec, tgid) for k, spec in PLANTILLAS.items()}
    lab2 = plantillas_etapa2(api, tgid, tids)
    gcache, hid, creados = {}, {}, 0
    lista = inv.hosts()
    for i, h in enumerate(lista, 1):
        hid[h["host"]], nuevo = ensure_host(api, h, tids, gcache)
        creados += nuevo
        if i % 25 == 0:
            log(f"hosts {i}/{len(lista)}")
    log(f"hosts listos: {len(lista)} ({creados} nuevos)")
    dependencies(api, hid)
    mapid = None
    try:
        mapid = build_map(api, hid)
    except ZabbixError as e:
        log("aviso: no se pudo crear el mapa:", e)
    try:
        build_dashboards(api, gcache, hid, mapid)
    except ZabbixError as e:
        log("aviso: no se pudieron crear los dashboards:", e)
    if lab2:
        opcional("dashboard de analítica", build_dashboard_analitica, api)
    if os.environ.get("ETAPA5", "0") == "1":
        etapa5.crear(api, gcache, ensure_hostgroup, create_dashboard, widget, gfields, grafica, opcional)
    if compresion:
        compresion_timescaledb(api)
    opcional("host de la Mac", host_mac, api, gcache)
    opcional("ping y traceroute simulados", scripts_red, api, gcache)
    if con_proxies:
        asignar_proxies(api, hid)
    try:
        _, servicios = build_services(api)
        slas, _ = build_slas(api, inicio or inv.periodo_inicio())
        build_sla_dashboard(api, hid, slas, servicios)
    except ZabbixError as e:
        log("aviso: servicios/SLA:", e)
    return hid


def main(argv=None):
    return main_args(argv)


def main_args(argv):
    ap = argparse.ArgumentParser()
    ap.add_argument("--reset", action="store_true", help="borra todo lo del CSC antes de crear")
    ap.add_argument("--solo-reset", action="store_true", help="solo borra, no crea")
    a = ap.parse_args(argv)
    api = API(os.environ.get("ZBX_URL", "http://localhost:8080/api_jsonrpc.php"),
              os.environ.get("ZBX_USER", "Admin"), os.environ.get("ZBX_PASSWORD", "zabbix"))
    log("Zabbix API", api.wait_ready(log=log))
    if a.reset or a.solo_reset:
        reset(api)
    if not a.solo_reset:
        provision(api)


if __name__ == "__main__":
    try:
        main()
    except ZabbixError as e:
        log("ERROR:", e)
        sys.exit(1)
