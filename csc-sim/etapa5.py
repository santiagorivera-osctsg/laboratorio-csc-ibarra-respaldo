"""Etapa 5: llena con datos simulados los módulos de Zabbix que el resto del laboratorio no usa.

APM (ClickHouse), correo y notificaciones (Mailpit), usuarios y grupos, acciones (problemas, servicios, descubrimiento,
autorregistro e internas), descubrimiento de red, monitoreo web, mantenimientos, correlación de eventos, grupo de
proxies, conector, dashboard «Reporte estratégico» y reportes programados en PDF.

Todo es idempotente: crea lo que falta y actualiza lo que ya existe con el mismo nombre. Lo llama provision.py.
Los usuarios son ficticios; su contraseña común viene de ZBX_LAB_CLAVE_USUARIOS (.env, fuera de git).
"""
import os
import socket
import time
from datetime import datetime, timedelta

import inventario as inv
import plantillas_lab
from zbx import ZabbixError

DOMINIO = "csc-ibarra.lab"
PREFIJO = "CSC · "
GRUPO_WEB = "CSC/Servicios web del laboratorio"
GRUPO_AUTORREGISTRO = "CSC/Servidores autorregistrados"
METADATOS_AUTORREGISTRO = "csc-ibarra-servidor"
HOST_WEB = "WEB-LAB"
DASH_ESTRATEGICO = "CSC Ibarra · Reporte estratégico"
SEVERIDAD_ALTA, SEVERIDAD_MEDIA = 4, 3
HORA = 3600
DIA = 86400

USUARIOS = [  # usuario, nombre, apellido, grupo
    ("operador.a", "Operador", "Turno A", "Operadores"),
    ("operador.b", "Operador", "Turno B", "Operadores"),
    ("operador.c", "Operador", "Turno C", "Operadores"),
    ("supervisor.sala", "Supervisor", "de sala", "Supervisores"),
    ("soporte.redes", "Soporte", "de redes", "Supervisores"),
    ("direccion.csc", "Dirección", "CSC Ibarra", "Dirección"),
]
GRUPOS_USUARIOS = {"Operadores": 2, "Supervisores": 3, "Dirección": 2}    # 2 lectura, 3 lectura y escritura
ROL_GESTION = PREFIJO + "Supervisión y Dirección"
ROL_DE_GRUPO = {"Operadores": "User role", "Supervisores": ROL_GESTION, "Dirección": ROL_GESTION}


def log(*a):
    print("[etapa5]", *a, flush=True)


def _uno(api, metodo, filtro, salida="extend"):
    r = api.call(metodo, {"filter": filtro, "output": salida})
    return r[0] if r else None


def guardar(api, objeto, campo_id, nombre, datos, campo_nombre="name"):
    """Crea o actualiza (por nombre) un objeto de la API. Devuelve su id."""
    actual = _uno(api, f"{objeto}.get", {campo_nombre: [nombre]}, [campo_id])
    if actual:
        api.call(f"{objeto}.update", {campo_id: actual[campo_id], **datos})
        return actual[campo_id]
    r = api.call(f"{objeto}.create", {campo_nombre: nombre, **datos})
    log(f"{objeto} creado: {nombre}")
    return r[f"{campo_id}s"][0]


def grupos_csc(api):
    return [g["groupid"] for g in api.call("hostgroup.get", {"output": ["groupid", "name"]})
            if g["name"] == "CSC" or g["name"].startswith("CSC/")]


# ------------------------------------------------------------------ ajustes generales y APM
def ajustes_generales(api):
    """Hora de Ecuador en la interfaz y en los reportes, y la dirección interna que usa el generador de PDF."""
    api.call("settings.update", {"default_timezone": "America/Guayaquil", "url": "http://zabbix-web:8080/"})


def apm(api):
    clave = os.environ.get("CLICKHOUSE_CLAVE", "")
    if not clave:
        log("aviso: sin CLICKHOUSE_CLAVE, el APM queda sin fuente de datos")
        return
    api.call("settings.update", {"apm_global_db": {"status": 1, "url": "http://clickhouse:8123", "db": "zabbix",
                                                   "authentication_type": 0, "username": "zabbix", "password": clave}})
    for p in api.call("proxy.get", {"output": ["proxyid"]}):
        api.call("proxy.update", {"proxyid": p["proxyid"], "apm": {"data_collection_status": 1}})


# ------------------------------------------------------------------ correo, usuarios y grupos
def correo(api):
    """Por defecto el buzón local Mailpit. En la nube, SMTP_SERVIDOR y compañía apuntan a un servidor de correo real."""
    m = _uno(api, "mediatype.get", {"name": ["Email"]}, ["mediatypeid"])
    e = os.environ.get
    datos = {"mediatypeid": m["mediatypeid"], "status": 0, "smtp_server": e("SMTP_SERVIDOR") or "mailpit",
             "smtp_port": int(e("SMTP_PUERTO") or 1025), "smtp_helo": e("SMTP_HELO") or DOMINIO,
             "smtp_email": e("SMTP_REMITENTE") or f"zabbix@{DOMINIO}",
             "smtp_security": {"": 0, "starttls": 1, "ssl": 2}.get((e("SMTP_SEGURIDAD") or "").lower(), 0),
             "smtp_authentication": 0}
    if e("SMTP_USUARIO"):
        datos.update(smtp_authentication=1, username=e("SMTP_USUARIO"), passwd=e("SMTP_CLAVE", ""))
    api.call("mediatype.update", datos)
    return m["mediatypeid"]


def grupos_de_usuarios(api):
    derechos = grupos_csc(api)
    return {n: guardar(api, "usergroup", "usrgrpid", PREFIJO + n, {"hostgroup_rights": [{"id": g, "permission": p} for g in derechos]})
            for n, p in GRUPOS_USUARIOS.items()}


def rol_gestion(api):
    """Rol tipo Administrador: es el único que Zabbix deja gestionar reportes programados. Lo que cada usuario ve o
    cambia de los equipos lo siguen limitando los permisos de su grupo (Dirección: solo lectura)."""
    return guardar(api, "role", "roleid", ROL_GESTION, {"type": 2, "rules": {
        "api.access": 1, "api.mode": 0, "actions": [{"name": "manage_scheduled_reports", "status": 1}]}})


def usuarios(api, grupos, mediatypeid):
    clave = os.environ.get("ZBX_LAB_CLAVE_USUARIOS", "")
    roles = {"User role": _uno(api, "role.get", {"name": ["User role"]}, ["roleid"])["roleid"], ROL_GESTION: rol_gestion(api)}
    ids = {}
    for usuario, nombre, apellido, grupo in USUARIOS:
        datos = {"name": nombre, "surname": apellido, "roleid": roles[ROL_DE_GRUPO[grupo]], "usrgrps": [{"usrgrpid": grupos[grupo]}],
                 "medias": [{"mediatypeid": mediatypeid, "sendto": [f"{usuario}@{DOMINIO}"], "severity": 63, "period": "1-7,00:00-24:00"}]}
        actual = _uno(api, "user.get", {"username": [usuario]}, ["userid"])
        if actual:
            api.call("user.update", {"userid": actual["userid"], **datos})
            ids[usuario] = actual["userid"]
        elif clave:
            ids[usuario] = api.call("user.create", {"username": usuario, "passwd": clave, **datos})["userids"][0]
            log("usuario creado:", usuario)
    if not clave:
        log("aviso: sin ZBX_LAB_CLAVE_USUARIOS no se crean usuarios nuevos")
    return ids


# ------------------------------------------------------------------ acciones
def mensaje(mediatypeid, grupo, desde=1, hasta=1, condiciones=None):
    op = {"operationtype": 0, "esc_step_from": desde, "esc_step_to": hasta,
          "opmessage": {"default_msg": 1, "mediatypeid": mediatypeid}, "opmessage_grp": [{"usrgrpid": grupo}]}
    if condiciones:
        op["evaltype"], op["opconditions"] = 0, condiciones
    return op


def acciones_problemas(api, grupos, mt):
    por_grupo = [{"conditiontype": 0, "operator": 0, "value": g} for g in grupos_csc(api)]
    sin_reconocer = [{"conditiontype": 14, "operator": 0, "value": "0"}]
    comunes = {"eventsource": 0, "status": 0,
               "recovery_operations": [{"operationtype": 11, "opmessage": {"default_msg": 1}}],
               "update_operations": [{"operationtype": 12, "opmessage": {"default_msg": 1}}]}
    guardar(api, "action", "actionid", PREFIJO + "Alarmas graves: supervisores y escalamiento a Dirección", {
        **comunes, "esc_period": "10m",
        "filter": {"evaltype": 0, "conditions": [*por_grupo, {"conditiontype": 4, "operator": 5, "value": str(SEVERIDAD_ALTA)}]},
        "operations": [mensaje(mt, grupos["Supervisores"]), mensaje(mt, grupos["Dirección"], 3, 3, sin_reconocer)]})
    guardar(api, "action", "actionid", PREFIJO + "Alarmas medias: operadores de sala", {
        **comunes, "esc_period": "1h",
        "filter": {"evaltype": 0, "conditions": [*por_grupo, {"conditiontype": 4, "operator": 0, "value": str(SEVERIDAD_MEDIA)}]},
        "operations": [mensaje(mt, grupos["Operadores"])]})


def accion_servicio(api, grupos, mt):
    raiz = _uno(api, "service.get", {"name": [inv.SERVICIO_RAIZ]}, ["serviceid"])
    if not raiz:
        return
    guardar(api, "action", "actionid", PREFIJO + "Servicio integral degradado: Dirección", {
        "eventsource": 4, "status": 0, "esc_period": "1h",
        "filter": {"evaltype": 0, "conditions": [{"conditiontype": 27, "operator": 0, "value": raiz["serviceid"]}]},
        "operations": [mensaje(mt, grupos["Dirección"])],
        "recovery_operations": [{"operationtype": 11, "opmessage": {"default_msg": 1}}]})


def accion_interna(api, grupos, mt):
    guardar(api, "action", "actionid", PREFIJO + "Métricas que dejan de recolectarse: soporte", {
        "eventsource": 3, "status": 0, "esc_period": "1h",
        "filter": {"evaltype": 0, "conditions": [{"conditiontype": 23, "operator": 0, "value": "0"},
                                                 *[{"conditiontype": 0, "operator": 0, "value": g} for g in grupos_csc(api)]]},
        "operations": [mensaje(mt, grupos["Supervisores"])]})


# ------------------------------------------------------------------ descubrimiento y autorregistro
def rango_lan_csc():
    """Red del CSC en Docker (cambia según el equipo): se deduce de la dirección del proxy del CSC."""
    a, b, c, _ = socket.gethostbyname("proxy-csc").split(".")
    return f"{a}.{b}.{c}.1-254"


def descubrimiento(api, grupos, mt):
    proxy = _uno(api, "proxy.get", {"name": ["proxy-csc"]}, ["proxyid"])["proxyid"]
    chequeos = [{"type": 12}] + [{"type": 8, "ports": p} for p in ("80", "8554", "8888", "10050")]
    regla = guardar(api, "drule", "druleid", PREFIJO + "Barrido de la red del CSC (laboratorio)",
                    {"iprange": rango_lan_csc(), "delay": "10m", "proxyid": proxy, "dchecks": chequeos})
    guardar(api, "action", "actionid", PREFIJO + "Equipo nuevo en la red del CSC: soporte", {
        "eventsource": 1, "status": 0,
        "filter": {"evaltype": 0, "conditions": [{"conditiontype": 18, "operator": 0, "value": regla},
                                                 {"conditiontype": 8, "operator": 0, "value": "2"}]},
        "operations": [{"operationtype": 0, "opmessage": {"default_msg": 0, "mediatypeid": mt, "subject": "Equipo nuevo: {DISCOVERY.IP}",
                                                          "message": "Se descubrió {DISCOVERY.IP} ({DISCOVERY.SERVICE.NAME}) en la red del CSC."},
                        "opmessage_grp": [{"usrgrpid": grupos["Supervisores"]}]}]})


def autorregistro(api, grupos, mt, gcache, ensure_hostgroup):
    gid = ensure_hostgroup(api, GRUPO_AUTORREGISTRO, gcache)
    plantilla = _uno(api, "template.get", {"host": ["Linux by Zabbix agent active"]}, ["templateid"])
    ops = [{"operationtype": 2}, {"operationtype": 4, "opgroup": [{"groupid": gid}]},
           {"operationtype": 10, "opinventory": {"inventory_mode": 1}},
           {"operationtype": 0, "opmessage": {"default_msg": 0, "mediatypeid": mt, "subject": "Servidor autorregistrado: {HOST.HOST}",
                                              "message": "{HOST.HOST} ({HOST.IP}) se registró en Zabbix con metadatos «{HOST.METADATA}»."},
            "opmessage_grp": [{"usrgrpid": grupos["Supervisores"]}]}]
    if plantilla:
        ops.insert(2, {"operationtype": 6, "optemplate": [{"templateid": plantilla["templateid"]}]})
    guardar(api, "action", "actionid", PREFIJO + "Autorregistro de servidores del CSC", {
        "eventsource": 2, "status": 0,
        "filter": {"evaltype": 0, "conditions": [{"conditiontype": 24, "operator": 2, "value": METADATOS_AUTORREGISTRO}]},
        "operations": ops})


# ------------------------------------------------------------------ monitoreo web
ESCENARIOS = [  # nombre, URL, cabecera Host (nginx solo atiende el nombre local)
    ("Mosaico de cámaras", "http://mosaico/", "localhost"),
    ("Bitácora · Fallas técnicas", "http://bitacora/api/fallas", "localhost"),
    ("Video HLS de CAM-U046", "http://mediamtx:8888/CAM-U046/", None),
    ("Buzón de correo (Mailpit)", "http://mailpit:8025/", None),
]


def monitoreo_web(api, gcache, ensure_hostgroup):
    gid = ensure_hostgroup(api, GRUPO_WEB, gcache)
    proxy = _uno(api, "proxy.get", {"name": ["proxy-csc"]}, ["proxyid"])["proxyid"]
    hostid = guardar(api, "host", "hostid", HOST_WEB, {"name": "Servicios web del laboratorio", "groups": [{"groupid": gid}],
                                                         "monitored_by": 1, "proxyid": proxy}, campo_nombre="host")
    for nombre, url, host in ESCENARIOS:
        paso = {"name": nombre, "no": 1, "url": url, "status_codes": "200", "follow_redirects": 1, "timeout": "10s"}
        if host:
            paso["headers"] = [{"name": "Host", "value": host}]
        actual = api.call("httptest.get", {"hostids": [hostid], "filter": {"name": [nombre]}, "output": ["httptestid"]})
        datos = {"delay": "1m", "retries": 2, "steps": [paso]}
        if actual:
            api.call("httptest.update", {"httptestid": actual[0]["httptestid"], **datos})
        else:
            api.call("httptest.create", {"name": nombre, "hostid": hostid, **datos})
            api.call("trigger.create", {"description": f"Falla el servicio web: {nombre}", "priority": 3, "manual_close": 1,
                                        "expression": f"min(/{HOST_WEB}/web.test.fail[{nombre}],#2)<>0",
                                        "tags": [{"tag": "componente", "value": "web"}]})


# ------------------------------------------------------------------ mantenimientos, correlación, proxies y conector
def _hostids(api, nombres):
    return [{"hostid": h["hostid"]} for h in api.call("host.get", {"filter": {"host": nombres}, "output": ["hostid"]})]


def mantenimientos(api, ahora=None):
    ahora = int(ahora or time.time())
    hoy = int(datetime.fromtimestamp(ahora).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    red = [g["groupid"] for g in api.call("hostgroup.get", {"search": {"name": "CSC/Red/"}, "output": ["groupid"]})]
    rurales = [c["id"] for c in inv.CAMARAS if c["ambito"] != "Urbano"][:3]
    planes = [
        ("Actualización mensual del CAD", hoy - 30 * DIA, hoy + 365 * DIA, {"hosts": _hostids(api, ["APP-CAD"])},
         [{"timeperiod_type": 4, "month": 4095, "day": 1, "start_time": 2 * HORA, "period": HORA}],
         "Primer día de cada mes, 02:00–03:00. El SLA lo excluye aparte (mantenimiento programado del servicio)."),
        ("Ventana semanal de la red IP/MPLS", hoy - 30 * DIA, hoy + 365 * DIA, {"groups": [{"groupid": g} for g in red]},
         [{"timeperiod_type": 3, "every": 1, "dayofweek": 64, "start_time": 2 * HORA, "period": 2 * HORA}],
         "Domingos 02:00–04:00: cambios de configuración en routers, OLT y switches."),
        ("Calibración de cámaras PTZ rurales", ahora - HORA, ahora + 5 * HORA, {"hosts": _hostids(api, rurales)},
         [{"timeperiod_type": 0, "start_date": ahora - HORA, "period": 6 * HORA}],
         "En curso: técnico en sitio ajustando presets. Sus alarmas quedan suprimidas."),
        ("Reemplazo de baterías de la UPS", hoy - 3 * DIA, hoy - 2 * DIA, {"hosts": _hostids(api, ["UPS-CSC-01"])},
         [{"timeperiod_type": 0, "start_date": hoy - 3 * DIA + 9 * HORA, "period": 3 * HORA}], "Terminado."),
        ("Mantenimiento preventivo de nodos zona Norte", hoy + 7 * DIA, hoy + 8 * DIA,
         {"hosts": _hostids(api, [c["sw"] for c in inv.CAMARAS if "Norte" in c["zona"]][:10])},
         [{"timeperiod_type": 0, "start_date": hoy + 7 * DIA + 8 * HORA, "period": 6 * HORA}], "Programado: limpieza y revisión de gabinetes."),
    ]
    for nombre, desde, hasta, objetivo, periodos, descripcion in planes:
        guardar(api, "maintenance", "maintenanceid", nombre, {"active_since": desde, "active_till": hasta, "maintenance_type": 0,
                                                             "description": descripcion, "timeperiods": periodos, **objetivo})


def correlacion(api):
    def regla(nombre, valor, activa, descripcion):
        guardar(api, "correlation", "correlationid", PREFIJO + nombre, {
            "description": descripcion, "status": 0 if activa else 1, "operations": [{"type": 0}],
            "filter": {"evaltype": 0, "conditions": [{"type": 4, "tag": "componente", "operator": 0, "value": valor},
                                                     {"type": 5, "tag": "componente", "operator": 0, "value": valor}]}})
    regla("Nueva alerta de aglomeración cierra la anterior", "analítica", True,
          "Solo interesa la aglomeración más reciente: la nueva cierra la alerta previa.")
    regla("Nuevo evento de energía cierra el anterior", "energía", False,
          "Ejemplo desactivado: cerraría alarmas de energía de otras centrales.")


def grupo_de_proxies(api):
    gid = guardar(api, "proxygroup", "proxy_groupid", "Centrales CSC Ibarra", {"failover_delay": "1m", "min_online": "1",
                                                                              "description": "Proxies de las tres centrales del anillo."})
    for p in api.call("proxy.get", {"output": ["proxyid", "name"]}):
        api.call("proxy.update", {"proxyid": p["proxyid"], "proxy_groupid": gid, "local_address": p["name"], "local_port": "10051"})


def conector(api):
    guardar(api, "connector", "connectorid", "Eventos del CSC hacia el registro de fallas", {
        "url": "http://fallas:8099/conector", "data_type": 1, "protocol": 0, "max_records": 500, "timeout": "5s",
        "description": "Envía cada evento de Zabbix al servicio de fallas, que solo los cuenta (ejemplo de integración)."})


# ------------------------------------------------------------------ reporte estratégico y reportes programados
def paginas_estrategicas(api, widget, gfields, grafica):
    kpi = {i["key_"]: i["itemid"] for i in api.call("item.get", {"host": "CSC-KPI", "output": ["key_", "itemid"]})}
    slas = {s["name"]: s["slaid"] for s in api.call("sla.get", {"output": ["slaid", "name"]})}
    raiz = _uno(api, "service.get", {"name": [inv.SERVICIO_RAIZ]}, ["serviceid"])
    csc = grupos_csc(api)
    indicadores = "CSC Ibarra · Indicadores generales"

    def item(nombre, clave, x, w=18, decimales=0):
        """Valor grande con descripción e indicador de cambio, sin la hora (la página ya es «ahora»)."""
        if clave not in kpi:
            return None
        return widget("item", nombre, x, 0, w, 4, [{"type": 4, "name": "itemid.0", "value": kpi[clave]},
                                                   {"type": 0, "name": "show.0", "value": 1}, {"type": 0, "name": "show.1", "value": 2},
                                                   {"type": 0, "name": "show.2", "value": 4}, {"type": 0, "name": "decimal_places", "value": decimales}])

    def sla(nombre, x, y, w, h, nombre_sla, periodos):
        if nombre_sla not in slas:
            return None
        f = [{"type": 10, "name": "slaid.0", "value": slas[nombre_sla]}, {"type": 0, "name": "show_periods", "value": periodos}]
        if raiz:
            f.append({"type": 9, "name": "serviceid.0", "value": raiz["serviceid"]})
        return widget("slareport", nombre, x, y, w, h, f)

    resumen = [
        widget("gauge", "Disponibilidad de cámaras (meta 95 %)", 0, 0, 18, 6,
               [{"type": 4, "name": "itemid.0", "value": kpi.get("csc.kpi.avail", "0")}, {"type": 1, "name": "min", "value": "80"},
                {"type": 1, "name": "max", "value": "100"}, {"type": 1, "name": "thresholds.0.color", "value": "E45959"},
                {"type": 1, "name": "thresholds.0.threshold", "value": "80"}, {"type": 1, "name": "thresholds.1.color", "value": "FFC107"},
                {"type": 1, "name": "thresholds.1.threshold", "value": "95"}, {"type": 1, "name": "thresholds.2.color", "value": "59DB8F"},
                {"type": 1, "name": "thresholds.2.threshold", "value": "98"}]) if "csc.kpi.avail" in kpi else None,
        item("Cámaras en línea", "csc.kpi.cams_online", 18), item("Incidentes ciudadanos abiertos", "csc.kpi.incidents", 36),
        item("Video recibido en el CSC", "csc.kpi.video_total", 54, decimales=1),
        sla("SLA global por mes (meta 99,97 %)", 18, 4, 54, 5, "SLA global CSC Ibarra (mensual)", 3),
        grafica("Disponibilidad de cámaras · 60 días", 0, 9, 36, 8, [(indicadores, "Disponibilidad de cámaras", "1E88E5")]),
        widget("problemsbysv", "Problemas abiertos por área", 36, 9, 36, 8, gfields(csc)),
    ]
    capacidad = [
        grafica("Almacenamiento de video · capacidad usada", 0, 0, 36, 8, [("Almacenamiento de video*", "Capacidad usada", "8E24AA")]),
        grafica("Retención de video disponible (días)", 36, 0, 36, 8, [("Almacenamiento de video*", "Retención disponible", "43A047")]),
        grafica("Utilización del anillo IP/MPLS", 0, 8, 36, 8, [("Enlace E01*", "Utilización", "FB8C00"), ("Enlace E02*", "Utilización", "8E24AA"),
                                                                ("Enlace E03*", "Utilización", "00ACC1")]),
        grafica("Utilización de Internet", 36, 8, 36, 8, [("Internet*", "Utilización", "E53935")]),
    ]
    operacion = [
        widget("toptriggers", "Fallas más frecuentes · 30 días", 0, 0, 40, 10,
               gfields(csc) + [{"type": 1, "name": "time_period.from", "value": "now-30d"}, {"type": 1, "name": "time_period.to", "value": "now"},
                               {"type": 0, "name": "show_lines", "value": 15}]),
        widget("problems", "Problemas graves abiertos", 40, 0, 32, 10, gfields(csc) + [{"type": 0, "name": "severities.0", "value": 4},
                                                                                   {"type": 0, "name": "severities.1", "value": 5}]),
        grafica("Tiempo de respuesta del CAD · 7 días", 0, 10, 36, 7, [("Sistema de despacho*", "Tiempo de respuesta", "E53935")], "now-7d"),
        grafica("Errores HTTP del portal ciudadano · 7 días", 36, 10, 36, 7, [("Portal y app ciudadana*", "Errores HTTP 5xx", "FB8C00")], "now-7d"),
    ]
    colores = ["1E88E5", "FB8C00", "43A047", "8E24AA"]
    analitica = [
        grafica("Personas detectadas · 24 horas", 0, 0, 36, 8, [(f"{c}*", "Analítica · Personas*", k) for c, k in zip(plantillas_lab.CAMARAS_IA, colores)], "now-24h"),
        grafica("Vehículos detectados · 24 horas", 36, 0, 36, 8, [(f"{c}*", "Analítica · Vehículos*", k) for c, k in zip(plantillas_lab.CAMARAS_IA, colores)], "now-24h"),
    ]
    energia = [
        grafica("Batería de la UPS", 0, 0, 36, 8, [("UPS centro de datos*", "Carga de baterías", "43A047")], "now-7d"),
        grafica("Amenazas bloqueadas por el firewall", 36, 0, 36, 8, [("Firewall perimetral 01*", "Amenazas bloqueadas por minuto", "E53935")], "now-7d"),
    ]
    return [("Resumen ejecutivo", resumen), ("Capacidad", capacidad), ("Operación", operacion),
            ("Analítica de video", analitica), ("Energía y seguridad", energia)]


def reportes_programados(api, grupos, ahora=None):
    dash = _uno(api, "dashboard.get", {"name": [DASH_ESTRATEGICO]}, ["dashboardid"])
    admin = _uno(api, "user.get", {"username": ["Admin"]}, ["userid"])
    if not dash or not admin:
        return
    proximo = datetime.fromtimestamp(ahora or time.time()) + timedelta(minutes=10)
    comunes = {"userid": admin["userid"], "dashboardid": dash["dashboardid"], "status": 0,       # 0 = activo
               "user_groups": [{"usrgrpid": grupos["Dirección"], "access_userid": admin["userid"]},
                               {"usrgrpid": grupos["Supervisores"], "access_userid": admin["userid"]}]}
    guardar(api, "report", "reportid", "Resumen diario del CSC", {**comunes, "period": 0, "cycle": 0,
            "start_time": proximo.hour * HORA + proximo.minute * 60, "subject": "CSC Ibarra · resumen del día anterior",
            "message": "Adjunto el reporte estratégico del CSC Ibarra (datos simulados del laboratorio)."})
    guardar(api, "report", "reportid", "Reporte estratégico semanal para Dirección", {**comunes, "period": 1, "cycle": 1, "weekdays": 1,
            "start_time": 8 * HORA, "subject": "CSC Ibarra · reporte estratégico semanal",
            "message": "Adjunto el reporte estratégico de la semana anterior (datos simulados del laboratorio)."})


# ------------------------------------------------------------------ entrada
def crear(api, gcache, ensure_hostgroup, create_dashboard, widget, gfields, grafica, opcional):
    """Cada módulo es un paso opcional: si esta versión de Zabbix rechaza uno, los demás siguen."""
    opcional("ajustes generales", ajustes_generales, api)
    opcional("APM", apm, api)
    mt = opcional("correo", correo, api)
    grupos = opcional("grupos de usuarios", grupos_de_usuarios, api)
    if mt and grupos:
        opcional("usuarios", usuarios, api, grupos, mt)
        opcional("acciones de problemas", acciones_problemas, api, grupos, mt)
        opcional("acción de servicio", accion_servicio, api, grupos, mt)
        opcional("acción interna", accion_interna, api, grupos, mt)
        opcional("descubrimiento", descubrimiento, api, grupos, mt)
        opcional("autorregistro", autorregistro, api, grupos, mt, gcache, ensure_hostgroup)
    opcional("monitoreo web", monitoreo_web, api, gcache, ensure_hostgroup)
    opcional("mantenimientos", mantenimientos, api)
    opcional("correlación de eventos", correlacion, api)
    opcional("grupo de proxies", grupo_de_proxies, api)
    opcional("conector", conector, api)
    opcional("reporte estratégico", lambda: create_dashboard(api, DASH_ESTRATEGICO, paginas=paginas_estrategicas(api, widget, gfields, grafica),
                                                             display_period=60))
    if grupos:
        opcional("reportes programados", reportes_programados, api, grupos)


__all__ = ["crear", "ZabbixError"]
