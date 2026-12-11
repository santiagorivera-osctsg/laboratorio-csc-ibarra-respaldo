"""Inventario de GLPI desde Zabbix: equipos, ubicaciones, servicios y tickets vinculados a su equipo.

    servicio glpi-cmdb (perfil mesa): repite el ciclo cada CICLO_S segundos. Zabbix es la fuente: GLPI no se edita a mano.

· Cada host de Zabbix es un activo de GLPI con su clase (cámara → periférico, ONT/switch/OLT/router/firewall → equipo de
  red, servidor → computador, FDT → equipo pasivo, energía → PDU, enlaces → línea, aplicaciones → appliance). El nombre es
  el código técnico del host; el nombre visible, la IP y el enlace a Zabbix van en el comentario.
· Ubicaciones en árbol con coordenadas: Ibarra > zona > nodo de cada cámara (cámara, switch PoE y ONT juntos), las FDT en
  «Planta externa» y el núcleo en su sitio. Los servicios de negocio de Zabbix son appliances con sus equipos.
· Estado: «Con alarma activa» mientras el equipo tiene una alarma alta o crítica en Zabbix; si no, «En servicio».
· Cada ticket que abre Zabbix queda vinculado a su equipo (línea «Código:» o «Equipo:» del ticket).
"""
import html
import os
import re
import time
from datetime import datetime

import requests

from zbx import API

CICLO_S = int(os.environ.get("CMDB_CICLO_S", "60"))
URL_GLPI = os.environ.get("GLPI_URL", "http://glpi")
URL_ZABBIX = os.environ.get("ZABBIX_URL_PUBLICA", "http://localhost:8080")
SEVERIDAD_MIN = 4
RAIZ = "Ibarra"
COORD_IBARRA = (0.3517, -78.1223)
EN_SERVICIO, CON_ALARMA = "En servicio", "Con alarma activa"
LOTE = 100
GRACIA_S = 3 * 60         # un ticket del nodo resuelto hace menos de esto aún es la misma falla (el flujo vuelve tarde)

# Clase de GLPI → (dropdown de tipo, campo, dropdown de modelo, campo); None si la clase no tiene ese campo
CAMPOS = {
    "Peripheral": ("PeripheralType", "peripheraltypes_id", "PeripheralModel", "peripheralmodels_id"),
    "NetworkEquipment": ("NetworkEquipmentType", "networkequipmenttypes_id",
                         "NetworkEquipmentModel", "networkequipmentmodels_id"),
    "Computer": ("ComputerType", "computertypes_id", "ComputerModel", "computermodels_id"),
    "PDU": ("PDUType", "pdutypes_id", "PDUModel", "pdumodels_id"),
    "PassiveDCEquipment": ("PassiveDCEquipmentType", "passivedcequipmenttypes_id",
                           "PassiveDCEquipmentModel", "passivedcequipmentmodels_id"),
    "Line": ("LineType", "linetypes_id", None, None),
    "Appliance": ("ApplianceType", "appliancetypes_id", None, None),
    "Supplier": ("SupplierType", "suppliertypes_id", None, None),
}
CON_INVENTARIO = {"Peripheral", "NetworkEquipment", "Computer", "PDU", "PassiveDCEquipment", "Appliance"}
EN_SERVICIOS = {"Computer", "NetworkEquipment", "Peripheral", "Appliance"}     # lo que GLPI acepta en un appliance

# Grupo de Zabbix (prefijo) → (clase, tipo, fabricante, modelo). El primero que coincide gana.
GRUPOS = [
    ("CSC/Cámaras/", "Peripheral", "Cámara IP", None, None),
    ("CSC/Nodos de videovigilancia/ONT", "NetworkEquipment", "ONT GPON", "Nokia", "G-010G-Q"),
    ("CSC/Nodos de videovigilancia/Switches PoE", "NetworkEquipment", "Switch PoE industrial", None, "4 puertos PoE"),
    ("CSC/Red/OLT GPON", "NetworkEquipment", "OLT GPON", "Nokia", "Lightspan MF-2"),
    ("CSC/Red/Routers", "NetworkEquipment", "Router de borde IP/MPLS", "Nokia", "7250 IXR-e"),
    ("CSC/Red/Switches", "NetworkEquipment", "Switch", None, None),
    ("CSC/Seguridad/Firewalls", "NetworkEquipment", "Firewall", None, None),
    ("CSC/Red/Internet", "Line", "Acceso a Internet (ISP)", None, None),
    ("CSC/Red/Enlaces", "Line", "Enlace de fibra", None, None),
    ("CSC/Planta externa/FDT", "PassiveDCEquipment", "Gabinete de distribución FDT", None, None),
    ("CSC/Bases de datos", "Computer", "Servidor de base de datos", None, None),
    ("CSC/Servidores", "Computer", "Servidor", None, None),
    ("CSC/Aplicaciones", "Appliance", "Aplicación", None, None),
    ("CSC/Servicios web", "Appliance", "Servicio web", None, None),
    ("CSC/Entidades externas", "Supplier", "Entidad externa", None, None),
    ("Zabbix servers", "Computer", "Servidor de monitoreo", None, None),
    ("Workstations", "Computer", "Estación de trabajo", None, None),
]
ENERGIA = {"UPS": ("UPS", None), "GEN": ("Generador eléctrico", None), "RECT": ("Rectificador −48 V", None)}
OMITIR = {"CSC/Indicadores"}          # CSC-KPI no es un equipo


def log(*a):
    print("[cmdb]", *a, flush=True)


def etiquetas(h):
    return {t["tag"]: t["value"] for t in h.get("tags", [])}


def grupos(h):
    return [g["name"] for g in h.get("hostgroups", [])]


def clasificar(h):
    """Clase de GLPI, tipo, fabricante y modelo del host; None si no es un equipo."""
    gs = grupos(h)
    if any(g in OMITIR for g in gs):
        return None
    if "CSC/Energía" in gs:
        pref = h["host"].split("-")[0]
        if pref == "AMB":
            return {"clase": "Peripheral", "tipo": "Sensor ambiental", "fabricante": None, "modelo": None}
        tipo, modelo = ENERGIA.get(pref, ("Equipo de energía", None))
        return {"clase": "PDU", "tipo": tipo, "fabricante": None, "modelo": modelo}
    for pref, clase, tipo, fab, modelo in GRUPOS:
        if any(g.startswith(pref) for g in gs):
            if clase == "Peripheral" and tipo == "Cámara IP":
                modelo = etiquetas(h).get("tipo")
            if h["host"].startswith("STG-"):
                tipo = "Almacenamiento de video"
            return {"clase": clase, "tipo": tipo, "fabricante": fab, "modelo": modelo}
    return None


def coordenadas(h):
    """(lat, lon) si están dentro de Ecuador; la plantilla de Zabbix trae coordenadas de Riga en «Zabbix server»."""
    inv = h.get("inventory") or {}
    try:
        lat, lon = float(inv.get("location_lat") or ""), float(inv.get("location_lon") or "")
    except ValueError:
        return None
    return (lat, lon) if -5.1 < lat < 1.7 and -81.1 < lon < -75.1 else None


def ruta_ubicacion(h, clase):
    """Ruta de la ubicación en GLPI (lista de nombres desde la raíz) o None."""
    t = etiquetas(h)
    if clase in ("Line", "Supplier"):
        return None
    camara = t.get("camara") or (h["host"] if h["host"].startswith("CAM-") else None)
    if camara and t.get("zona"):
        return [RAIZ, t["zona"], "Nodo " + camara]
    if any(g.startswith("CSC/Planta externa") for g in grupos(h)):
        return [RAIZ, "Planta externa", h["host"]]
    if t.get("sitio"):
        return [RAIZ, t["sitio"]]
    if any(g.startswith("CSC/") for g in grupos(h)) or h["host"] == "Zabbix server":
        return [RAIZ, "CSC Ibarra"]
    return None


def ip_de(h):
    for i in h.get("interfaces", []):
        if i.get("ip") and i["ip"] != "127.0.0.1":
            return i["ip"]
    return (h.get("inventory") or {}).get("oob_ip") or ""


def comentario(h):
    lineas = [h["name"]]
    if ip_de(h):
        lineas.append("IP de gestión: " + ip_de(h))
    t = etiquetas(h)
    if t.get("servicio"):
        lineas.append("Servicio: " + t["servicio"])
    lineas.append(f"Zabbix: {URL_ZABBIX}/zabbix.php?action=host.view&filter_host={h['host']}")
    lineas.append("Sincronizado desde Zabbix: no editar en GLPI.")
    return "\n".join(lineas)


def ficha(h, c, ids):
    """Campos del activo en GLPI. `ids` resuelve dropdowns: ids[(dropdown, nombre)] → id; ids['ubicacion'][ruta]."""
    tipo_dd, tipo_campo, modelo_dd, modelo_campo = CAMPOS[c["clase"]]
    f = {"name": h["host"], "comment": comentario(h), "entities_id": 0}
    f[tipo_campo] = ids[(tipo_dd, c["tipo"])]
    if modelo_campo and c["modelo"]:
        f[modelo_campo] = ids[(modelo_dd, c["modelo"])]
    if c["clase"] != "Supplier":
        if c["fabricante"] and c["clase"] not in ("Line", "Appliance"):
            f["manufacturers_id"] = ids[("Manufacturer", c["fabricante"])]
        ruta = ruta_ubicacion(h, c["clase"])
        f["locations_id"] = ids["ubicacion"].get(" > ".join(ruta), 0) if ruta else 0
        f["states_id"] = ids[("State", c["estado"])]
    if c["clase"] in CON_INVENTARIO:
        f["otherserial"] = "ZBX-" + h["hostid"]
    return f


def diferencias(actual, deseado):
    """Campos de `deseado` que cambian respecto de `actual` (texto normalizado). Devuelve un dict nuevo."""
    def norm(v):
        return "" if v is None else str(v).replace("\r\n", "\n").strip()
    return {k: v for k, v in deseado.items() if norm(actual.get(k)) != norm(v)}


def nombre_en_ticket(contenido):
    """Código del host (línea «Código:») o nombre visible («Equipo:» o «Host:») del ticket que abrió Zabbix."""
    texto = re.sub(r"<[^>]+>", "\n", html.unescape(html.unescape(contenido or "")))
    for etiqueta in ("Código", "Equipo", "Host"):      # «Host:» en los primeros tickets, con el mensaje en inglés
        m = re.search(etiqueta + r":\s*([^\n]+)", texto)
        if m:
            return m.group(1).strip()
    return None


class GLPI:
    """API clásica de GLPI (apirest.php) con app token y user token."""

    def __init__(self, url, app_token, user_token, timeout=60):
        self.base, self.timeout = url.rstrip("/") + "/apirest.php", timeout
        self.cab = {"App-Token": app_token, "Content-Type": "application/json"}
        self.user_token = user_token

    def abrir(self):
        r = requests.get(self.base + "/initSession", timeout=self.timeout,
                         headers={**self.cab, "Authorization": "user_token " + self.user_token})
        if r.status_code != 200:
            raise RuntimeError(f"GLPI rechazó la sesión: {r.status_code} {r.text[:200]}")
        self.cab["Session-Token"] = r.json()["session_token"]

    def cerrar(self):
        requests.get(self.base + "/killSession", headers=self.cab, timeout=self.timeout)

    def _pedir(self, metodo, ruta, **kw):
        r = requests.request(metodo, self.base + ruta, headers=self.cab, timeout=self.timeout, **kw)
        if r.status_code >= 400:
            raise RuntimeError(f"GLPI {metodo} {ruta}: {r.status_code} {r.text[:300]}")
        return r.json() if r.text else None

    def todos(self, clase):
        return self._pedir("GET", f"/{clase}", params={"range": "0-99999", "expand_dropdowns": "false"}) or []

    def crear(self, clase, filas):
        ids = []
        for i in range(0, len(filas), LOTE):
            r = self._pedir("POST", f"/{clase}", json={"input": filas[i:i + LOTE]})
            ids += [x.get("id") for x in (r if isinstance(r, list) else [r])]
        return ids

    def actualizar(self, clase, filas):
        for i in range(0, len(filas), LOTE):
            self._pedir("PUT", f"/{clase}", json={"input": filas[i:i + LOTE]})


def leer_zabbix(api):
    hosts = api.call("host.get", {"output": ["hostid", "host", "name", "status"], "selectHostGroups": ["name"],
                                  "selectTags": ["tag", "value"], "selectInterfaces": ["ip"],
                                  "selectInventory": ["location_lat", "location_lon", "oob_ip"]})
    problemas = api.call("problem.get", {"output": ["objectid"], "severities": [4, 5], "suppressed": False})
    con_alarma = set()
    if problemas:
        disp = api.call("trigger.get", {"triggerids": list({p["objectid"] for p in problemas}),
                                        "output": ["triggerid"], "selectHosts": ["host"]})
        con_alarma = {h["host"] for t in disp for h in t["hosts"]}
    servicios = api.call("service.get", {"output": ["name", "description"], "selectParents": ["name"]})
    return hosts, con_alarma, servicios


def asegurar_dropdowns(glpi, pedidos):
    """Crea los dropdowns que falten. `pedidos` = {(dropdown, nombre)}; devuelve {(dropdown, nombre): id}."""
    ids = {}
    for dd in sorted({d for d, _ in pedidos}):
        existentes = {x["name"]: x["id"] for x in glpi.todos(dd)}
        faltan = sorted(n for d, n in pedidos if d == dd and n not in existentes)
        if faltan:
            for n, i in zip(faltan, glpi.crear(dd, [{"name": n, "entities_id": 0, "is_recursive": 1} for n in faltan])):
                existentes[n] = i
            log(f"{dd}: {len(faltan)} nuevos")
        ids.update({(dd, n): existentes[n] for n in existentes})
    return ids


def asegurar_ubicaciones(glpi, rutas, coords):
    """Árbol de ubicaciones; coords[ruta] = (lat, lon) del primer equipo. Devuelve {«a > b»: id}."""
    existentes = {x["completename"]: x for x in glpi.todos("Location")}
    ids = {k: v["id"] for k, v in existentes.items()}
    coords = {**coords, RAIZ: COORD_IBARRA}
    for nivel in range(1, max((len(r) for r in rutas), default=0) + 1):
        nuevas = sorted({tuple(r[:nivel]) for r in rutas if len(r) >= nivel} - {tuple(k.split(" > ")) for k in ids})
        filas = [{"name": r[-1], "locations_id": ids.get(" > ".join(r[:-1]), 0), "entities_id": 0, "is_recursive": 1,
                  **({"latitude": coords[" > ".join(r)][0], "longitude": coords[" > ".join(r)][1]}
                     if " > ".join(r) in coords else {})} for r in nuevas]
        for r, i in zip(nuevas, glpi.crear("Location", filas) if filas else []):
            ids[" > ".join(r)] = i
        if filas:
            log(f"ubicaciones de nivel {nivel}: {len(filas)} nuevas")
    return ids


def sincronizar_activos(glpi, hosts, con_alarma):
    equipos = []
    for h in hosts:
        c = clasificar(h)
        if c:
            equipos.append((h, {**c, "estado": CON_ALARMA if h["host"] in con_alarma else EN_SERVICIO}))
    pedidos = {("State", EN_SERVICIO), ("State", CON_ALARMA)}
    for h, c in equipos:
        tipo_dd, _, modelo_dd, _ = CAMPOS[c["clase"]]
        pedidos.add((tipo_dd, c["tipo"]))
        if modelo_dd and c["modelo"]:
            pedidos.add((modelo_dd, c["modelo"]))
        if c["fabricante"]:
            pedidos.add(("Manufacturer", c["fabricante"]))
    ids = asegurar_dropdowns(glpi, pedidos)
    rutas, coords = [], {}
    for h, c in equipos:
        ruta = ruta_ubicacion(h, c["clase"])
        if ruta:
            rutas.append(ruta)
            if coordenadas(h) and " > ".join(ruta) not in coords:
                coords[" > ".join(ruta)] = coordenadas(h)
    ids["ubicacion"] = asegurar_ubicaciones(glpi, rutas, coords)
    indice = {}
    for clase in CAMPOS:
        actuales = {x["name"]: x for x in glpi.todos(clase)}
        deseados = [ficha(h, c, ids) for h, c in equipos if c["clase"] == clase]
        nuevos = [f for f in deseados if f["name"] not in actuales]
        cambios = [{"id": actuales[f["name"]]["id"], **d} for f in deseados if f["name"] in actuales
                   for d in [diferencias(actuales[f["name"]], f)] if d]
        if nuevos:
            for f, i in zip(nuevos, glpi.crear(clase, nuevos)):
                actuales[f["name"]] = {"id": i, **f}
        if cambios:
            glpi.actualizar(clase, cambios)
        if nuevos or cambios:
            log(f"{clase}: {len(nuevos)} nuevos, {len(cambios)} actualizados")
        indice.update({f["name"]: (clase, actuales[f["name"]]["id"]) for f in deseados})
    return equipos, indice


def sincronizar_servicios(glpi, servicios, equipos, indice, ids_tipo):
    """Cada servicio de negocio de Zabbix es un appliance con los equipos que llevan su etiqueta «servicio»."""
    actuales = {x["name"]: x for x in glpi.todos("Appliance")}
    nuevos = [{"name": s["name"], "entities_id": 0, "is_recursive": 1, "appliancetypes_id": ids_tipo,
               "comment": "Servicio de negocio con SLA en Zabbix. Sincronizado desde Zabbix: no editar en GLPI."}
              for s in servicios if s["name"] not in actuales]
    for f, i in zip(nuevos, glpi.crear("Appliance", nuevos) if nuevos else []):
        actuales[f["name"]] = {"id": i}
    vinculos = {(v["appliances_id"], v["itemtype"], v["items_id"]) for v in glpi.todos("Appliance_Item")}
    deseados = set()
    for s in servicios:
        for p in s.get("parents", []):
            if p["name"] in actuales:
                deseados.add((actuales[p["name"]]["id"], "Appliance", actuales[s["name"]]["id"]))
    for h, c in equipos:
        serv = etiquetas(h).get("servicio")
        if serv in actuales and c["clase"] in EN_SERVICIOS and h["host"] in indice:
            deseados.add((actuales[serv]["id"], *indice[h["host"]]))
    faltan = sorted(deseados - vinculos)
    if faltan:
        glpi.crear("Appliance_Item", [{"appliances_id": a, "itemtype": t, "items_id": i} for a, t, i in faltan])
    if nuevos or faltan:
        log(f"servicios: {len(nuevos)} nuevos, {len(faltan)} equipos vinculados")


def _fecha(texto):
    return datetime.strptime(texto, "%Y-%m-%d %H:%M:%S") if texto else None


def nodo_de(h):
    """Ubicación del nodo de cámara del host (cámara, switch PoE u ONT) o None."""
    c = clasificar(h)
    ruta = ruta_ubicacion(h, c["clase"]) if c else None
    return " > ".join(ruta) if ruta and ruta[-1].startswith("Nodo ") else None


def ticket_principal(nuevo, anteriores, gracia_s=GRACIA_S):
    """Ticket anterior del mismo nodo de cámara que sigue abierto (o se resolvió hace menos de `gracia_s`).
    None si es una falla nueva. Así se agrupa como en la bitácora: una falla por nodo mientras dure."""
    if not (nuevo["nodo"] or "").split(" > ")[-1].startswith("Nodo "):
        return None

    def vigente(a):
        if a["cierre"] is None:
            return a["fecha"] <= nuevo["fecha"]
        return 0 <= (nuevo["fecha"] - a["cierre"]).total_seconds() <= gracia_s
    previos = [a["id"] for a in anteriores if a["nodo"] == nuevo["nodo"] and a["id"] < nuevo["id"] and vigente(a)]
    return min(previos) if previos else None


def unir_duplicado(glpi, nuevo, principal):
    """Marca el ticket como duplicado del principal y lo resuelve; el seguimiento queda en el principal."""
    glpi.crear("Ticket_Ticket", [{"tickets_id_1": nuevo, "tickets_id_2": principal, "link": 2}])
    glpi.crear("ITILFollowup", [{"itemtype": "Ticket", "items_id": nuevo, "content":
                                 f"Misma causa raíz que el ticket #{principal} (mismo nodo de cámara): se atiende ahí."}])
    glpi.actualizar("Ticket", [{"id": nuevo, "status": 5}])


def vincular_tickets(glpi, hosts, indice):
    """Vincula cada ticket sin equipo con el host que nombra y une los del mismo nodo en un solo ticket."""
    por_nombre = {h["name"]: h["host"] for h in hosts}
    nodos = {h["host"]: nodo_de(h) for h in hosts}
    host_de = {ci: n for n, ci in indice.items()}
    previos = {v["tickets_id"]: host_de.get((v["itemtype"], v["items_id"])) for v in glpi.todos("Item_Ticket")}
    tickets = glpi.todos("Ticket")
    fechas = {t["id"]: _fecha(t["date"]) for t in tickets if t.get("date")}
    cierres = {t["id"]: _fecha(t.get("solvedate") or t.get("closedate")) for t in tickets}
    nuevos = []
    for t in tickets:
        if t["id"] in previos or t["id"] not in fechas:
            continue
        nombre = nombre_en_ticket(t.get("content"))
        host = nombre if nombre in indice else por_nombre.get(nombre)
        if host in indice and indice[host][0] != "Supplier":
            clase, i = indice[host]
            nuevos.append(({"tickets_id": t["id"], "itemtype": clase, "items_id": i}, host))
    if not nuevos:
        return
    glpi.crear("Item_Ticket", [v for v, _ in nuevos])
    log(f"tickets vinculados a su equipo: {len(nuevos)}")
    anteriores = [{"id": i, "fecha": fechas[i], "cierre": cierres.get(i), "nodo": nodos.get(h)}
                  for i, h in previos.items() if i in fechas]
    for v, host in sorted(nuevos, key=lambda x: x[0]["tickets_id"]):
        i = v["tickets_id"]
        actual = {"id": i, "fecha": fechas[i], "cierre": cierres.get(i), "nodo": nodos.get(host)}
        principal = ticket_principal(actual, anteriores)
        if principal:
            unir_duplicado(glpi, actual["id"], principal)
            log(f"ticket #{actual['id']} unido al #{principal} (mismo nodo)")
        anteriores.append(actual)


def ciclo(api, glpi):
    hosts, con_alarma, servicios = leer_zabbix(api)
    glpi.abrir()
    try:
        equipos, indice = sincronizar_activos(glpi, hosts, con_alarma)
        tipo = asegurar_dropdowns(glpi, {("ApplianceType", "Servicio de negocio")})[("ApplianceType", "Servicio de negocio")]
        sincronizar_servicios(glpi, servicios, equipos, indice, tipo)
        vincular_tickets(glpi, hosts, indice)
    finally:
        glpi.cerrar()
    return len(equipos), len(con_alarma)


def main():
    faltan = [v for v in ("GLPI_APP_TOKEN", "GLPI_CMDB_TOKEN") if not os.environ.get(v)]
    if faltan:
        raise SystemExit("faltan " + ", ".join(faltan) + " (los crea lab/glpi.sh en .env)")
    api = API(os.environ["ZBX_URL"], os.environ.get("ZBX_USER", "Admin"), os.environ["ZBX_PASSWORD"])
    api.wait_ready(log=log)
    api.login()
    glpi = GLPI(URL_GLPI, os.environ["GLPI_APP_TOKEN"], os.environ["GLPI_CMDB_TOKEN"])
    resumen = None
    while True:
        try:
            r = ciclo(api, glpi)
            if r != resumen:
                log(f"{r[0]} equipos de Zabbix en GLPI; {r[1]} con alarma activa")
                resumen = r
        except Exception as e:          # GLPI o Zabbix reiniciando: se reintenta en el próximo ciclo
            log("ciclo fallido:", e)
            try:
                api.login()
            except Exception:
                pass
        time.sleep(CICLO_S)


if __name__ == "__main__":
    main()
