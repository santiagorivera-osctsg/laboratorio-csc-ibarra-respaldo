"""Plantillas de la etapa 2: SNMP real (IF-MIB + tabla de ONT con descubrimiento LLD) y flujos RTSP reales."""
import os

from zbx import ZabbixError

TPL_SNMP = "CSC Equipo SNMP EMULADO"
TPL_ONT = "CSC OLT ONT SNMP EMULADO"
TPL_RTSP = "CSC Flujo RTSP REAL"
NOMBRES = [TPL_SNMP, TPL_ONT, TPL_RTSP]

CAMARAS_REALES = ["CAM-U046", "CAM-U101", "CAM-U071", "CAM-U078", "CAM-U058"]
CAMARAS_IA = CAMARAS_REALES[:4]        # con video en movimiento y analítica; CAM-U058 conserva la imagen de prueba
RTSP_API = os.environ.get("RTSP_API", "http://mediamtx:9997")

MAPAS = {
    "CSC IF estado": [("1", "Arriba"), ("2", "Caída")],
    "CSC ONT estado": [("1", "En línea"), ("2", "Fuera de línea")],
    "CSC ONT causa": [("1", "Normal"), ("2", "Dying gasp (sin energía)"), ("3", "LOS (corte de fibra)"),
                      ("4", "LOF (señal degradada)")],
    "CSC Sí/No": [("0", "No"), ("1", "Sí")],
}
ONT = "1.3.6.1.4.1.99999.1.1.1"


def pre(*pasos):
    return [{"type": t, "params": p, "error_handler": eh, "error_handler_params": ""} for t, p, eh in pasos]


MULT, CPS, JSONPATH, JS = 1, 10, 12, 21


def _vmaps(api, tid):
    act = {v["name"]: v["valuemapid"] for v in api.call("valuemap.get", {"hostids": [tid], "output": ["valuemapid", "name"]})}
    for n, m in MAPAS.items():
        if n not in act:
            act[n] = api.call("valuemap.create", {"hostid": tid, "name": n,
                                                   "mappings": [{"value": a, "newvalue": b} for a, b in m]})["valuemapids"][0]
    return act


def _template(api, host, nombre, tgid, descr, log):
    r = api.call("template.get", {"filter": {"host": [host]}, "output": ["templateid"]})
    if r:
        return r[0]["templateid"], False
    tid = api.call("template.create", {"host": host, "name": nombre, "groups": [{"groupid": tgid}],
                                       "description": descr})["templateids"][0]
    log("plantilla creada:", nombre)
    return tid, True


def crear(api, tgid, log=print):
    """Crea (si faltan) las plantillas de la etapa 2. Devuelve {clave: templateid}."""
    out = {}

    # ------------------------------------------------ equipo SNMP: sistema + interfaces (IF-MIB)
    tid, nuevo = _template(api, TPL_SNMP, "CSC · Equipo por SNMP (agente emulado)", tgid,
                           "Sistema e interfaces por SNMP v2c (IF-MIB) con descubrimiento automático de interfaces.", log)
    out["snmp_equipo"] = tid
    if nuevo:
        vm = _vmaps(api, tid)
        T = TPL_SNMP
        api.call("item.create", [
            {"hostid": tid, "name": "Nombre del equipo (sysName)", "key_": "csc.snmp.sysname", "type": 20,
             "snmp_oid": "1.3.6.1.2.1.1.5.0", "value_type": 1, "delay": "1h", "history": "14d",
             "tags": [{"tag": "componente", "value": "sistema"}]},
            {"hostid": tid, "name": "Descripción (sysDescr)", "key_": "csc.snmp.sysdescr", "type": 20,
             "snmp_oid": "1.3.6.1.2.1.1.1.0", "value_type": 1, "delay": "1h", "history": "14d",
             "tags": [{"tag": "componente", "value": "sistema"}]},
            {"hostid": tid, "name": "Tiempo encendido (sysUpTime)", "key_": "csc.snmp.uptime", "type": 20,
             "snmp_oid": "1.3.6.1.2.1.1.3.0", "value_type": 3, "units": "uptime", "delay": "1m", "history": "90d",
             "trends": "365d", "preprocessing": pre((MULT, "0.01", 0)), "tags": [{"tag": "componente", "value": "sistema"}]},
        ])
        api.call("trigger.create", [
            {"description": "Equipo reiniciado: {HOST.NAME}", "expression": f"last(/{T}/csc.snmp.uptime)<600",
             "priority": 2, "manual_close": 1, "tags": [{"tag": "componente", "value": "sistema"}]},
            {"description": "Sin respuesta SNMP: {HOST.NAME}", "expression": f"nodata(/{T}/csc.snmp.uptime,3m)=1",
             "priority": 4, "manual_close": 1, "tags": [{"tag": "componente", "value": "snmp"}]},
        ])
        rid = api.call("discoveryrule.create", {
            "hostid": tid, "name": "Interfaces de red (IF-MIB)", "key_": "csc.snmp.if.discovery", "type": 20, "delay": "10m",
            "snmp_oid": "discovery[{#IFNAME},1.3.6.1.2.1.31.1.1.1.1,{#IFALIAS},1.3.6.1.2.1.31.1.1.1.18]"})["itemids"][0]
        base = {"ruleid": rid, "hostid": tid, "type": 20, "delay": "1m", "history": "90d"}
        tag = [{"tag": "componente", "value": "interfaz"}, {"tag": "interfaz", "value": "{#IFNAME}"}]
        api.call("itemprototype.create", [
            dict(base, name="Interfaz {#IFNAME} ({#IFALIAS}): estado", key_="csc.snmp.if.oper[{#IFNAME}]",
                 snmp_oid="1.3.6.1.2.1.2.2.1.8.{#SNMPINDEX}", value_type=3, valuemapid=vm["CSC IF estado"], tags=tag),
            dict(base, name="Interfaz {#IFNAME} ({#IFALIAS}): tráfico entrante", key_="csc.snmp.if.in[{#IFNAME}]",
                 snmp_oid="1.3.6.1.2.1.31.1.1.1.6.{#SNMPINDEX}", value_type=3, units="bps", trends="365d",
                 preprocessing=pre((CPS, "", 0), (MULT, "8", 0)), tags=tag),
            dict(base, name="Interfaz {#IFNAME} ({#IFALIAS}): tráfico saliente", key_="csc.snmp.if.out[{#IFNAME}]",
                 snmp_oid="1.3.6.1.2.1.31.1.1.1.10.{#SNMPINDEX}", value_type=3, units="bps", trends="365d",
                 preprocessing=pre((CPS, "", 0), (MULT, "8", 0)), tags=tag),
            dict(base, name="Interfaz {#IFNAME} ({#IFALIAS}): velocidad", key_="csc.snmp.if.speed[{#IFNAME}]",
                 snmp_oid="1.3.6.1.2.1.31.1.1.1.15.{#SNMPINDEX}", value_type=3, units="bps", delay="1h",
                 preprocessing=pre((MULT, "1000000", 0)), tags=tag),
        ])
        api.call("triggerprototype.create", [
            {"description": "Interfaz {#IFNAME} ({#IFALIAS}) caída en {HOST.NAME}",
             "expression": f"last(/{T}/csc.snmp.if.oper[{{#IFNAME}}])=2", "priority": 3, "manual_close": 1,
             "tags": [{"tag": "componente", "value": "interfaz"}]},
            {"description": "Uso alto en {#IFNAME} ({#IFALIAS}) de {HOST.NAME} (> 80 %)",
             "expression": f"avg(/{T}/csc.snmp.if.in[{{#IFNAME}}],5m)>last(/{T}/csc.snmp.if.speed[{{#IFNAME}}])*0.8"
                           f" or avg(/{T}/csc.snmp.if.out[{{#IFNAME}}],5m)>last(/{T}/csc.snmp.if.speed[{{#IFNAME}}])*0.8",
             "priority": 2, "manual_close": 1, "tags": [{"tag": "componente", "value": "interfaz"}]},
        ])

    # ------------------------------------------------ ONT de la OLT (LLD sobre la tabla de ONT)
    tid, nuevo = _template(api, TPL_ONT, "CSC · ONT de la OLT por SNMP (descubrimiento automático)", tgid,
                           "Descubre las ONT desde la OLT y diagnostica la causa de cada caída: dying gasp, LOS o LOF.", log)
    out["snmp_ont"] = tid
    if nuevo:
        vm = _vmaps(api, tid)
        T = TPL_ONT
        rid = api.call("discoveryrule.create", {
            "hostid": tid, "name": "ONT de la OLT", "key_": "csc.snmp.ont.discovery", "type": 20, "delay": "10m",
            "snmp_oid": f"discovery[{{#ONT.SERIE}},{ONT}.2,{{#ONT.CAMARA}},{ONT}.3,{{#ONT.PON}},{ONT}.4]"})["itemids"][0]
        base = {"ruleid": rid, "hostid": tid, "type": 20, "delay": "1m", "history": "90d"}
        tag = [{"tag": "componente", "value": "ont"}, {"tag": "camara", "value": "{#ONT.CAMARA}"}, {"tag": "pon", "value": "{#ONT.PON}"}]
        api.call("itemprototype.create", [
            dict(base, name="ONT {#ONT.SERIE} ({#ONT.CAMARA}, {#ONT.PON}): estado", key_="csc.snmp.ont.estado[{#ONT.CAMARA}]",
                 snmp_oid=f"{ONT}.5.{{#SNMPINDEX}}", value_type=3, valuemapid=vm["CSC ONT estado"], tags=tag),
            dict(base, name="ONT {#ONT.SERIE} ({#ONT.CAMARA}): potencia Rx", key_="csc.snmp.ont.rx[{#ONT.CAMARA}]",
                 snmp_oid=f"{ONT}.6.{{#SNMPINDEX}}", value_type=0, units="dBm", trends="365d",
                 preprocessing=pre((MULT, "0.01", 0)), tags=tag),
            dict(base, name="ONT {#ONT.SERIE} ({#ONT.CAMARA}): causa de la última caída", key_="csc.snmp.ont.causa[{#ONT.CAMARA}]",
                 snmp_oid=f"{ONT}.8.{{#SNMPINDEX}}", value_type=3, valuemapid=vm["CSC ONT causa"], tags=tag),
            dict(base, name="ONT {#ONT.SERIE} ({#ONT.CAMARA}): distancia a la OLT", key_="csc.snmp.ont.dist[{#ONT.CAMARA}]",
                 snmp_oid=f"{ONT}.9.{{#SNMPINDEX}}", value_type=3, units="m", delay="1h", tags=tag),
        ])
        k = lambda x: f"/{T}/csc.snmp.ont.{x}[{{#ONT.CAMARA}}]"
        api.call("triggerprototype.create", [
            {"description": "{#ONT.CAMARA}: corte de fibra (LOS) en {#ONT.PON} de {HOST.NAME}",
             "expression": f"last({k('estado')})=2 and last({k('causa')})=3", "priority": 4, "manual_close": 1,
             "tags": [{"tag": "componente", "value": "ont"}, {"tag": "diagnostico", "value": "LOS"}]},
            {"description": "{#ONT.CAMARA}: nodo sin energía (dying gasp) en {#ONT.PON}",
             "expression": f"last({k('estado')})=2 and last({k('causa')})=2", "priority": 3, "manual_close": 1,
             "tags": [{"tag": "componente", "value": "ont"}, {"tag": "diagnostico", "value": "dying gasp"}]},
            {"description": "{#ONT.CAMARA}: señal degradada (LOF) en {#ONT.PON}, revisar empalmes y conectores",
             "expression": f"last({k('estado')})=2 and last({k('causa')})=4", "priority": 3, "manual_close": 1,
             "tags": [{"tag": "componente", "value": "ont"}, {"tag": "diagnostico", "value": "LOF"}]},
            {"description": "{#ONT.CAMARA}: potencia Rx baja en {#ONT.PON} (< -25 dBm)",
             "expression": f"last({k('estado')})=1 and last({k('rx')})<-25", "priority": 2, "manual_close": 1,
             "tags": [{"tag": "componente", "value": "ont"}]},
        ])

    # ------------------------------------------------ flujo RTSP real (API de MediaMTX)
    tid, nuevo = _template(api, TPL_RTSP, "CSC · Flujo de video RTSP real (MediaMTX)", tgid,
                           "Consulta el estado real del flujo de la cámara en el servidor de video MediaMTX.", log)
    out["rtsp"] = tid
    if nuevo:
        vm = _vmaps(api, tid)
        url = RTSP_API + "/v3/paths/get/{HOST.HOST}"
        base = {"hostid": tid, "type": 19, "url": url, "status_codes": "200,404", "delay": "30s", "history": "90d",
                "tags": [{"tag": "componente", "value": "video real"}]}
        api.call("item.create", [
            dict(base, name="RTSP real: flujo publicado", key_="csc.rtsp.ready", value_type=3, valuemapid=vm["CSC Sí/No"],
                 preprocessing=pre((JS, "var o = JSON.parse(value); return (o.ready === true) ? 1 : 0;", 0))),
            dict(base, name="RTSP real: tasa de bits recibida", key_="csc.rtsp.bitrate", value_type=0, units="bps",
                 trends="365d", preprocessing=pre((JSONPATH, "$.bytesReceived", 1), (CPS, "", 1), (MULT, "8", 0))),
            dict(base, name="RTSP real: clientes viendo el flujo", key_="csc.rtsp.readers", value_type=3,
                 preprocessing=pre((JS, "var o = JSON.parse(value); return (o.readers || []).length;", 0))),
        ])
        api.call("trigger.create", [
            {"description": "Flujo RTSP real caído: {HOST.NAME}", "expression": f"max(/{TPL_RTSP}/csc.rtsp.ready,#2)=0",
             "priority": 4, "manual_close": 1, "tags": [{"tag": "componente", "value": "video real"}]},
        ])
    return out


def datos_interfaz(puerto):
    return {"type": 2, "main": 1, "useip": 0, "ip": "", "dns": "csc-sim", "port": str(puerto),
            "details": {"version": 2, "community": "{$SNMP_COMMUNITY}", "bulk": 1}}


def interfaz_snmp(api, hostid, puerto):
    """Agrega la interfaz SNMP v2c (csc-sim:<puerto>) si el host no la tiene."""
    act = api.call("hostinterface.get", {"hostids": [hostid], "output": ["interfaceid", "type", "port"]})
    if any(i["type"] == "2" for i in act):
        return False
    # Zabbix 8 quitó hostinterface.create; host.massadd agrega sin tocar las interfaces que ya existan
    api.call("host.massadd", {"hosts": [{"hostid": hostid}], "interfaces": [datos_interfaz(puerto)]})
    return True
