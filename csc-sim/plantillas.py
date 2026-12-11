"""Plantillas Zabbix (items trapper + triggers) para la simulación del CSC.

Tipos de valor: 0 float, 3 entero sin signo, 1 texto corto.
Severidad: 1 info, 2 advertencia, 3 media, 4 alta, 5 desastre.
En las expresiones, @T se reemplaza por el nombre técnico de la plantilla.
"""
F, U, C = 0, 3, 1
EST = "CSC Estado"          # 0 Caído / 1 OK
SINO = "CSC Sí/No"          # 0 No / 1 Sí
HA = "CSC Rol HA"           # 0 Pasivo / 1 Activo

VALUEMAPS = {
    EST: [("0", "Caído"), ("1", "OK")],
    SINO: [("0", "No"), ("1", "Sí")],
    HA: [("0", "Pasivo"), ("1", "Activo")],
}


# Triggers que afectan el SLA (caída real del servicio). Llevan el tag sla={$SLA.SERVICIO};
# el valor de la macro lo define cada host y así cada problema cae en su servicio de negocio.
SLA_TRIGGERS = {
    "Posible corte de fibra en {HOST.NAME}: todas sus cámaras fuera de línea",
    "OLT sin respuesta: {HOST.NAME}",
    "Router sin respuesta: {HOST.NAME}",
    "Servicio de grabación detenido en {HOST.NAME}",
    "Almacenamiento sin respuesta: {HOST.NAME}",
    "Base de datos caída: {HOST.NAME}",
    "Aplicación caída: {HOST.NAME}",
    "Servidor sin respuesta: {HOST.NAME}",
    "Sin comunicación con {HOST.NAME}",
    "Baterías críticas en {HOST.NAME} (< 25 %)",     # corte de energía pública que deja sin respaldo a una central
}
HISTORY, TRENDS = "90d", "365d"


def T(clave, nombre, items, triggers, macros=None):
    return {"host": f"CSC {clave} SIM", "name": nombre, "items": items, "triggers": triggers,
            "macros": macros or {}}


def nodata(key, minutos=5):
    return (f"Sin datos del simulador en {{HOST.NAME}}", f"nodata(/@T/{key},{minutos}m)=1", 1, "simulador")


PLANTILLAS = {
    "analitica": T("Analitica de video", "CSC · Analítica de video (personas y vehículos)", [
        ("csc.ia.estado", "Analítica · Recibe video", U, "", "analítica", SINO),
        ("csc.ia.personas", "Analítica · Personas (máximo simultáneo)", U, "", "analítica", None),
        ("csc.ia.bicicletas", "Analítica · Bicicletas (máximo simultáneo)", U, "", "analítica", None),
        ("csc.ia.vehiculos", "Analítica · Vehículos (máximo simultáneo)", U, "", "analítica", None),
        ("csc.ia.fps", "Analítica · Cuadros analizados por segundo", F, "", "analítica", None),
    ], [
        ("Posible aglomeración en {HOST.NAME} ({$PERSONAS.MAX} personas o más)", "min(/@T/csc.ia.personas,#2)>={$PERSONAS.MAX}", 2, "analítica"),
        ("Analítica de video detenida en {HOST.NAME}", "nodata(/@T/csc.ia.estado,3m)=1", 3, "analítica"),
    ], {"{$PERSONAS.MAX}": "5"}),

    "camara": T("Camara IP", "CSC · Cámara IP + ONT (simulada)", [
        ("csc.cam.online", "Estado de conexión", U, "", "conectividad", EST),
        ("csc.cam.latency", "Latencia ICMP", F, "ms", "conectividad", None),
        ("csc.cam.loss", "Pérdida de paquetes", F, "%", "conectividad", None),
        ("csc.cam.video", "Flujo de video", U, "", "video", EST),
        ("csc.cam.bitrate", "Tasa de bits del video", F, "bps", "video", None),
        ("csc.cam.fps", "Cuadros por segundo", F, "fps", "video", None),
        ("csc.cam.rec", "Grabando en VMS", U, "", "video", SINO),
        ("csc.ont.rx", "ONT · Potencia óptica Rx", F, "dBm", "óptica", None),
        ("csc.cam.temp", "Temperatura interna", F, "°C", "hardware", None),
    ], [
        ("Cámara sin conexión: {HOST.NAME}", "max(/@T/csc.cam.online,#2)=0", 4, "conectividad"),   # 2 muestras seguidas
        ("Cámara sin video: {HOST.NAME}", "last(/@T/csc.cam.online)=1 and last(/@T/csc.cam.video)=0", 3, "video"),
        ("Cámara no está grabando: {HOST.NAME}", "min(/@T/csc.cam.video,2m)=1 and max(/@T/csc.cam.rec,2m)=0", 4, "video"),
        ("Potencia óptica baja en ONT de {HOST.NAME} (< {$RX.WARN} dBm)",
         "last(/@T/csc.cam.online)=1 and last(/@T/csc.ont.rx)<{$RX.WARN}", 2, "óptica"),
        ("Pérdida de paquetes alta en {HOST.NAME} (> 5 %)",
         "min(/@T/csc.cam.online,5m)=1 and avg(/@T/csc.cam.loss,5m)>5", 2, "conectividad"),   # solo si estuvo en línea toda la ventana
        ("Latencia alta en {HOST.NAME} (> 80 ms)", "min(/@T/csc.cam.online,5m)=1 and avg(/@T/csc.cam.latency,5m)>80", 2, "conectividad"),
        ("FPS bajo en {HOST.NAME}", "min(/@T/csc.cam.video,5m)=1 and avg(/@T/csc.cam.fps,5m)<12", 2, "video"),
        nodata("csc.cam.online"),
    ], {"{$RX.WARN}": "-25"}),

    "fdt": T("FDT", "CSC · Gabinete FDT (simulado)", [
        ("csc.fdt.cams_online", "Cámaras en línea", U, "", "planta externa", None),
        ("csc.fdt.cams_total", "Cámaras totales", U, "", "planta externa", None),
        ("csc.fdt.rx_avg", "Potencia Rx promedio de sus ONT", F, "dBm", "óptica", None),
    ], [
        ("Posible corte de fibra en {HOST.NAME}: todas sus cámaras fuera de línea",
         "last(/@T/csc.fdt.cams_total)>0 and last(/@T/csc.fdt.cams_online)=0", 5, "planta externa"),
        ("Más del 30 % de cámaras caídas en {HOST.NAME}",
         "last(/@T/csc.fdt.cams_online)>0 and last(/@T/csc.fdt.cams_online)<last(/@T/csc.fdt.cams_total)*0.7", 4, "planta externa"),
        ("Degradación óptica en {HOST.NAME} (Rx promedio < -24 dBm)",
         "last(/@T/csc.fdt.cams_online)>0 and last(/@T/csc.fdt.rx_avg)<-24", 3, "óptica"),
    ]),

    "olt": T("OLT GPON", "CSC · OLT GPON (simulada)", [
        ("csc.olt.up", "Disponibilidad de gestión", U, "", "conectividad", EST),
        ("csc.olt.cpu", "CPU", F, "%", "hardware", None),
        ("csc.olt.temp", "Temperatura", F, "°C", "hardware", None),
        ("csc.olt.pon_up", "Puertos PON activos", U, "", "gpon", None),
        ("csc.olt.onts_online", "ONT en línea", U, "", "gpon", None),
        ("csc.olt.onts_total", "ONT aprovisionadas", U, "", "gpon", None),
        ("csc.olt.uplink_util", "Utilización del uplink 10G", F, "%", "tráfico", None),
    ], [
        ("OLT sin respuesta: {HOST.NAME}", "last(/@T/csc.olt.up)=0", 5, "conectividad"),
        ("ONT fuera de línea en {HOST.NAME}",
         "last(/@T/csc.olt.up)=1 and last(/@T/csc.olt.onts_total)-last(/@T/csc.olt.onts_online)>0", 1, "gpon"),   # resumen: informativo
        ("Temperatura alta en {HOST.NAME}", "avg(/@T/csc.olt.temp,5m)>55", 3, "hardware"),
        nodata("csc.olt.up"),
    ]),

    "router": T("Router", "CSC · Router IP/MPLS (simulado)", [
        ("csc.rtr.up", "Disponibilidad de gestión", U, "", "conectividad", EST),
        ("csc.rtr.cpu", "CPU", F, "%", "hardware", None),
        ("csc.rtr.mem", "Memoria usada", F, "%", "hardware", None),
        ("csc.rtr.temp", "Temperatura", F, "°C", "hardware", None),
        ("csc.rtr.adj", "Adyacencias IS-IS activas", U, "", "routing", None),
        ("csc.rtr.thru", "Tráfico total conmutado", F, "bps", "tráfico", None),
    ], [
        ("Router sin respuesta: {HOST.NAME}", "last(/@T/csc.rtr.up)=0", 5, "conectividad"),
        ("Adyacencia IS-IS perdida en {HOST.NAME}", "last(/@T/csc.rtr.up)=1 and last(/@T/csc.rtr.adj)<2", 4, "routing"),
        ("CPU alta en {HOST.NAME}", "avg(/@T/csc.rtr.cpu,5m)>85", 3, "hardware"),
        nodata("csc.rtr.up"),
    ]),

    "ont": T("ONT", "CSC · ONT GPON del nodo (simulada)", [
        ("csc.ont.status", "Estado de la ONT", U, "", "gpon", EST),
        ("csc.ont.rx", "Potencia óptica Rx", F, "dBm", "óptica", None),
        ("csc.ont.tx", "Potencia óptica Tx", F, "dBm", "óptica", None),
        ("csc.ont.temp", "Temperatura", F, "°C", "hardware", None),
    ], [
        ("ONT fuera de línea: {HOST.NAME}", "last(/@T/csc.ont.status)=0", 4, "gpon"),
        ("Potencia Rx baja en {HOST.NAME} (< {$RX.WARN} dBm)", "last(/@T/csc.ont.status)=1 and last(/@T/csc.ont.rx)<{$RX.WARN}", 2, "óptica"),
    ], {"{$RX.WARN}": "-25"}),

    "swpoe": T("Switch PoE", "CSC · Switch PoE del nodo (simulado)", [
        ("csc.poe.up", "Disponibilidad", U, "", "conectividad", EST),
        ("csc.poe.cam_link", "Puerto de la cámara", U, "", "puertos", EST),
        ("csc.poe.power", "Potencia PoE entregada", F, "W", "energía", None),
        ("csc.poe.temp", "Temperatura del gabinete", F, "°C", "hardware", None),
    ], [
        ("Switch del nodo sin respuesta: {HOST.NAME}", "last(/@T/csc.poe.up)=0", 4, "conectividad"),
        # causa raíz de una cámara apagada/dañada: alimentación PoE, cable o cámara
        ("Puerto de cámara caído en {HOST.NAME}", "last(/@T/csc.poe.up)=1 and max(/@T/csc.poe.cam_link,#2)=0", 4, "puertos"),
        ("Temperatura alta en gabinete de {HOST.NAME}", "avg(/@T/csc.poe.temp,10m)>65", 2, "hardware"),
    ]),

    "externo": T("Entidad externa", "CSC · Entidad externa interconectada (simulada)", [
        ("csc.ext.up", "Comunicación con la entidad", U, "", "interconexión", EST),
        ("csc.ext.latency", "Latencia", F, "ms", "interconexión", None),
        ("csc.ext.streams", "Cámaras compartidas en vivo", U, "", "video", None),
        ("csc.ext.api", "Integración CAD ↔ entidad", U, "", "integración", EST),
        ("csc.ext.events", "Eventos intercambiados por hora", U, "", "integración", None),
    ], [
        ("Sin comunicación con {HOST.NAME}", "last(/@T/csc.ext.up)=0", 5, "interconexión"),
        ("Integración CAD caída con {HOST.NAME}", "last(/@T/csc.ext.up)=1 and last(/@T/csc.ext.api)=0", 4, "integración"),
        ("Latencia alta hacia {HOST.NAME}", "last(/@T/csc.ext.up)=1 and avg(/@T/csc.ext.latency,5m)>10", 2, "interconexión"),
    ]),

    "enlace": T("Enlace", "CSC · Enlace de transporte (simulado)", [
        ("csc.lnk.status", "Estado operativo", U, "", "transporte", EST),
        ("csc.lnk.in", "Tráfico entrante", F, "bps", "tráfico", None),
        ("csc.lnk.out", "Tráfico saliente", F, "bps", "tráfico", None),
        ("csc.lnk.util", "Utilización", F, "%", "tráfico", None),
        ("csc.lnk.latency", "Latencia", F, "ms", "transporte", None),
        ("csc.lnk.loss", "Pérdida de paquetes", F, "%", "transporte", None),
    ], [
        ("Enlace caído: {HOST.NAME}", "last(/@T/csc.lnk.status)=0", 5, "transporte"),
        ("Utilización alta en {HOST.NAME} (> 80 %)", "avg(/@T/csc.lnk.util,5m)>80", 4, "tráfico"),
        ("Latencia alta en {HOST.NAME}", "last(/@T/csc.lnk.status)=1 and avg(/@T/csc.lnk.latency,5m)>10", 2, "transporte"),
        ("Pérdida de paquetes en {HOST.NAME} (> 5 %)", "last(/@T/csc.lnk.status)=1 and avg(/@T/csc.lnk.loss,5m)>5", 3, "transporte"),
    ]),

    "wan": T("Internet", "CSC · Enlace a Internet (simulado)", [
        ("csc.wan.status", "Estado del enlace", U, "", "internet", EST),
        ("csc.wan.latency", "Latencia a Internet", F, "ms", "internet", None),
        ("csc.wan.loss", "Pérdida de paquetes", F, "%", "internet", None),
        ("csc.wan.in", "Descarga", F, "bps", "tráfico", None),
        ("csc.wan.out", "Subida", F, "bps", "tráfico", None),
        ("csc.wan.util", "Utilización", F, "%", "tráfico", None),
    ], [
        ("Sin Internet por {HOST.NAME}", "last(/@T/csc.wan.status)=0", 4, "internet"),
        ("Latencia alta en {HOST.NAME}", "last(/@T/csc.wan.status)=1 and avg(/@T/csc.wan.latency,5m)>80", 2, "internet"),
        ("Pérdida de paquetes en {HOST.NAME} (> 5 %)", "last(/@T/csc.wan.status)=1 and avg(/@T/csc.wan.loss,5m)>5", 3, "internet"),
        ("Saturación en {HOST.NAME} (> 85 %)", "avg(/@T/csc.wan.util,5m)>85", 3, "tráfico"),
    ]),

    "firewall": T("Firewall", "CSC · Firewall perimetral (simulado)", [
        ("csc.fw.up", "Disponibilidad", U, "", "conectividad", EST),
        ("csc.fw.cpu", "CPU", F, "%", "hardware", None),
        ("csc.fw.mem", "Memoria", F, "%", "hardware", None),
        ("csc.fw.sessions", "Sesiones concurrentes", U, "", "seguridad", None),
        ("csc.fw.thru", "Tráfico inspeccionado", F, "bps", "tráfico", None),
        ("csc.fw.ha_role", "Rol en clúster HA", U, "", "alta disponibilidad", HA),
        ("csc.fw.vpn_up", "Túneles VPN activos", U, "", "seguridad", None),
        ("csc.fw.threats", "Amenazas bloqueadas por minuto", U, "", "seguridad", None),
    ], [
        ("Firewall sin respuesta: {HOST.NAME}", "last(/@T/csc.fw.up)=0", 5, "conectividad"),
        ("CPU alta en {HOST.NAME}", "avg(/@T/csc.fw.cpu,5m)>80", 4, "hardware"),
        ("Posible ataque: sesiones anómalas en {HOST.NAME}", "last(/@T/csc.fw.sessions)>200000", 4, "seguridad"),
        ("Túneles VPN caídos en {HOST.NAME}", "last(/@T/csc.fw.up)=1 and last(/@T/csc.fw.ha_role)=1 and last(/@T/csc.fw.vpn_up)<{$VPN.MIN}", 3, "seguridad"),
        ("Cambio de rol HA en {HOST.NAME}", "change(/@T/csc.fw.ha_role)<>0", 2, "alta disponibilidad"),
    ], {"{$VPN.MIN}": "4"}),

    "switch": T("Switch", "CSC · Switch (simulado)", [
        ("csc.sw.up", "Disponibilidad", U, "", "conectividad", EST),
        ("csc.sw.cpu", "CPU", F, "%", "hardware", None),
        ("csc.sw.temp", "Temperatura", F, "°C", "hardware", None),
        ("csc.sw.ports_up", "Puertos activos", U, "", "puertos", None),
        ("csc.sw.errors", "Errores de interfaz por minuto", U, "", "puertos", None),
        ("csc.sw.thru", "Tráfico total", F, "bps", "tráfico", None),
    ], [
        ("Switch sin respuesta: {HOST.NAME}", "last(/@T/csc.sw.up)=0", 5, "conectividad"),
        ("Errores de interfaz en {HOST.NAME}", "avg(/@T/csc.sw.errors,5m)>50", 2, "puertos"),
        ("Temperatura alta en {HOST.NAME}", "avg(/@T/csc.sw.temp,5m)>60", 3, "hardware"),
    ]),

    "servidor": T("Servidor", "CSC · Servidor (simulado)", [
        ("csc.srv.up", "Disponibilidad", U, "", "conectividad", EST),
        ("csc.srv.cpu", "CPU", F, "%", "rendimiento", None),
        ("csc.srv.mem", "Memoria usada", F, "%", "rendimiento", None),
        ("csc.srv.disk", "Disco del sistema usado", F, "%", "almacenamiento", None),
        ("csc.srv.load", "Carga promedio", F, "", "rendimiento", None),
    ], [
        ("Servidor sin respuesta: {HOST.NAME}", "last(/@T/csc.srv.up)=0", 5, "conectividad"),
        ("CPU alta en {HOST.NAME}", "avg(/@T/csc.srv.cpu,5m)>90", 3, "rendimiento"),
        ("Memoria alta en {HOST.NAME}", "avg(/@T/csc.srv.mem,5m)>92", 3, "rendimiento"),
        ("Disco casi lleno en {HOST.NAME} (> 90 %)", "last(/@T/csc.srv.disk)>90", 4, "almacenamiento"),
    ]),

    "vms": T("VMS Grabacion", "CSC · Servidor de grabación VMS (simulado)", [
        ("csc.vms.service", "Servicio de grabación", U, "", "video", EST),
        ("csc.vms.assigned", "Cámaras asignadas", U, "", "video", None),
        ("csc.vms.recording", "Cámaras grabando", U, "", "video", None),
        ("csc.vms.ingest", "Video recibido", F, "bps", "video", None),
    ], [
        ("Servicio de grabación detenido en {HOST.NAME}", "last(/@T/csc.vms.service)=0", 5, "video"),
        ("Cámaras sin grabar en {HOST.NAME}",
         "last(/@T/csc.vms.service)=1 and last(/@T/csc.vms.assigned)-last(/@T/csc.vms.recording)>0", 2, "video"),
    ]),

    "storage": T("Almacenamiento", "CSC · Almacenamiento de video (simulado)", [
        ("csc.stg.up", "Disponibilidad", U, "", "almacenamiento", EST),
        ("csc.stg.used", "Capacidad usada", F, "%", "almacenamiento", None),
        ("csc.stg.retention", "Retención disponible", F, "días", "almacenamiento", None),
        ("csc.stg.write", "Escritura", F, "bps", "almacenamiento", None),
        ("csc.stg.disks_failed", "Discos con falla", U, "", "hardware", None),
    ], [
        ("Almacenamiento sin respuesta: {HOST.NAME}", "last(/@T/csc.stg.up)=0", 5, "almacenamiento"),
        ("Almacenamiento casi lleno en {HOST.NAME} (> 90 %)", "last(/@T/csc.stg.used)>90", 4, "almacenamiento"),
        ("Retención de video menor a {$RET.MIN} días en {HOST.NAME}", "last(/@T/csc.stg.retention)<{$RET.MIN}", 3, "almacenamiento"),
        ("Disco con falla en {HOST.NAME}", "last(/@T/csc.stg.disks_failed)>0", 4, "hardware"),
    ], {"{$RET.MIN}": "30"}),

    "db": T("Base de datos", "CSC · Base de datos (simulada)", [
        ("csc.db.up", "Servicio de base de datos", U, "", "base de datos", EST),
        ("csc.db.conn", "Conexiones activas", U, "", "base de datos", None),
        ("csc.db.tps", "Transacciones por segundo", F, "tps", "base de datos", None),
        ("csc.db.slow", "Consultas lentas por minuto", U, "", "base de datos", None),
        ("csc.db.lag", "Retraso de replicación", F, "s", "replicación", None),
        ("csc.db.disk", "Disco de datos usado", F, "%", "almacenamiento", None),
    ], [
        ("Base de datos caída: {HOST.NAME}", "last(/@T/csc.db.up)=0", 5, "base de datos"),
        ("Consultas lentas en {HOST.NAME}", "avg(/@T/csc.db.slow,5m)>10", 3, "base de datos"),
        ("Retraso de replicación en {HOST.NAME} (> 30 s)", "last(/@T/csc.db.lag)>30", 4, "replicación"),
        ("Conexiones cerca del máximo en {HOST.NAME}", "last(/@T/csc.db.conn)>{$DB.CONN.MAX}", 3, "base de datos"),
        ("Disco de datos casi lleno en {HOST.NAME}", "last(/@T/csc.db.disk)>85", 4, "almacenamiento"),
    ], {"{$DB.CONN.MAX}": "450"}),

    "app": T("Aplicacion", "CSC · Aplicación web (simulada)", [
        ("csc.app.up", "Disponibilidad HTTP", U, "", "aplicación", EST),
        ("csc.app.resp", "Tiempo de respuesta", F, "ms", "aplicación", None),
        ("csc.app.rpm", "Peticiones por minuto", U, "", "aplicación", None),
        ("csc.app.err", "Errores HTTP 5xx", F, "%", "aplicación", None),
        ("csc.app.users", "Usuarios / operadores conectados", U, "", "negocio", None),
        ("csc.app.queue", "Cola de trabajo pendiente", U, "", "negocio", None),
    ], [
        ("Aplicación caída: {HOST.NAME}", "last(/@T/csc.app.up)=0", 5, "aplicación"),
        ("Aplicación lenta: {HOST.NAME} (> 2 s)", "last(/@T/csc.app.up)=1 and avg(/@T/csc.app.resp,5m)>2000", 3, "aplicación"),
        ("Tasa de errores alta en {HOST.NAME} (> 5 %)", "avg(/@T/csc.app.err,5m)>5", 4, "aplicación"),
        ("Cola de trabajo acumulada en {HOST.NAME}", "last(/@T/csc.app.queue)>500", 3, "negocio"),
    ]),

    "energia": T("Energia", "CSC · UPS / Rectificador (simulado)", [
        ("csc.pwr.ac", "Energía comercial presente", U, "", "energía", SINO),
        ("csc.pwr.batt", "Carga de baterías", F, "%", "energía", None),
        ("csc.pwr.runtime", "Autonomía restante", F, "min", "energía", None),
        ("csc.pwr.load", "Carga", F, "%", "energía", None),
        ("csc.pwr.volt", "Tensión de salida", F, "V", "energía", None),
    ], [
        ("Sin energía comercial: {HOST.NAME} opera con baterías", "last(/@T/csc.pwr.ac)=0", 4, "energía"),
        ("Baterías críticas en {HOST.NAME} (< 25 %)", "last(/@T/csc.pwr.batt)<25", 5, "energía"),
        ("Carga alta en {HOST.NAME}", "avg(/@T/csc.pwr.load,5m)>85", 3, "energía"),
    ]),

    "generador": T("Generador", "CSC · Generador eléctrico (simulado)", [
        ("csc.gen.running", "Generador en marcha", U, "", "energía", SINO),
        ("csc.gen.fuel", "Combustible", F, "%", "energía", None),
        ("csc.gen.fault", "Falla del generador", U, "", "energía", SINO),
    ], [
        ("Generador en marcha: {HOST.NAME}", "last(/@T/csc.gen.running)=1", 2, "energía"),
        ("Falla del generador: {HOST.NAME}", "last(/@T/csc.gen.fault)=1", 5, "energía"),
        ("Combustible bajo en {HOST.NAME} (< 30 %)", "last(/@T/csc.gen.fuel)<30", 4, "energía"),
    ]),

    "ambiente": T("Ambiente", "CSC · Sensor ambiental (simulado)", [
        ("csc.env.temp", "Temperatura", F, "°C", "ambiente", None),
        ("csc.env.hum", "Humedad relativa", F, "%", "ambiente", None),
        ("csc.env.door", "Puerta del centro de datos abierta", U, "", "seguridad física", SINO),
    ], [
        ("Temperatura alta en centro de datos (> 27 °C)", "avg(/@T/csc.env.temp,5m)>27", 4, "ambiente"),
        ("Humedad fuera de rango en centro de datos", "avg(/@T/csc.env.hum,5m)>70 or avg(/@T/csc.env.hum,5m)<30", 2, "ambiente"),
        ("Puerta del centro de datos abierta", "last(/@T/csc.env.door)=1", 2, "seguridad física"),
    ]),

    "kpi": T("KPI", "CSC · Indicadores generales (simulado)", [
        ("csc.kpi.cams_total", "Cámaras totales", U, "", "indicadores", None),
        ("csc.kpi.cams_online", "Cámaras en línea", U, "", "indicadores", None),
        ("csc.kpi.cams_rec", "Cámaras grabando", U, "", "indicadores", None),
        ("csc.kpi.avail", "Disponibilidad de cámaras", F, "%", "indicadores", None),
        ("csc.kpi.video_total", "Video total recibido en el CSC", F, "bps", "indicadores", None),
        ("csc.kpi.incidents", "Incidentes ciudadanos abiertos (CAD)", U, "", "indicadores", None),
        ("csc.kpi.events", "Eventos de falla simulados activos", U, "", "simulador", None),
    ], [
        ("Disponibilidad de cámaras menor a {$AVAIL.MIN} %", "last(/@T/csc.kpi.avail)<{$AVAIL.MIN}", 4, "indicadores"),
        nodata("csc.kpi.cams_online", 3),
    ], {"{$AVAIL.MIN}": "95"}),
}
