"""Inventario del Centro de Seguridad Ciudadana (CSC) Ibarra.

Planta de acceso (OLT, FDT, FAT, ONT, 145 cámaras, routers, enlaces IP/MPLS y
energía): tomada del diseño FibraPlan "Videovigilancia Ibarra 145 nodos".
Núcleo del CSC (firewalls, switches, servidores, bases de datos, aplicaciones):
infraestructura FICTICIA para la demo.
"""
import csv
import os
import random

AQUI = os.path.dirname(os.path.abspath(__file__))

# --------------------------------------------------------------------------
# Sitios (FibraPlan)
# --------------------------------------------------------------------------
SITIOS = {
    "CSC": {"nombre": "Central OLT Ibarra Centro (centro de monitoreo)", "lat": 0.3513, "lon": -78.1225,
            "olt": "OLT-001", "router": "RTR-CSC-01", "rect": "RECT-CSC-01", "mgmt": "10.16.0"},
    "SAI": {"nombre": "Central OLT San Antonio de Ibarra", "lat": 0.3378, "lon": -78.1655,
            "olt": "OLT-002", "router": "RTR-SAI-01", "rect": "RECT-SAI-01", "mgmt": "10.19.0"},
    "CAR": {"nombre": "Central OLT Caranqui – Sur", "lat": 0.3268, "lon": -78.1232,
            "olt": "OLT-003", "router": "RTR-CAR-01", "rect": "RECT-CAR-01", "mgmt": "10.23.0"},
}
OLT_SITIO = {v["olt"]: k for k, v in SITIOS.items()}

FDTS = {
    "FDT-001": ("OLT-001", 0.3443104, -78.1246401), "FDT-002": ("OLT-001", 0.3656918, -78.1272519),
    "FDT-003": ("OLT-001", 0.3580795, -78.110258), "FDT-004": ("OLT-001", 0.3443337, -78.1438187),
    "FDT-005": ("OLT-001", 0.3791826, -78.1073414), "FDT-006": ("OLT-002", 0.3368163, -78.1697246),
    "FDT-007": ("OLT-002", 0.3751189, -78.165646), "FDT-008": ("OLT-003", 0.3307642, -78.1203104),
    "FDT-009": ("OLT-003", 0.3291047, -78.136449), "FDT-010": ("OLT-003", 0.3165037, -78.1127242),
}

# Anillo IP/MPLS 10G (FibraPlan: E01, E02, E03)
ENLACES = {
    "ENL-E01": {"a": "CSC", "b": "SAI", "nombre": "Enlace E01 · CSC ↔ San Antonio (10G)", "lat_ms": 0.9},
    "ENL-E02": {"a": "SAI", "b": "CAR", "nombre": "Enlace E02 · San Antonio ↔ Caranqui (10G)", "lat_ms": 1.1},
    "ENL-E03": {"a": "CAR", "b": "CSC", "nombre": "Enlace E03 · Caranqui ↔ CSC (10G)", "lat_ms": 0.7},
}

VMS_REC = ["SRV-VMS-REC-01", "SRV-VMS-REC-02", "SRV-VMS-REC-03"]

# Interconexión externa: 100G desde el router de borde del CSC al SIS ECU 911 Ibarra
# (ubicación aproximada, solo para el mapa de la demo)
ECU911 = {"enlace": "ENL-ECU911", "host": "SIS-ECU911-IBARRA", "cap_gbps": 100, "lat_ms": 0.6,
          "lat": 0.3489, "lon": -78.1290, "camaras_compartidas": 60}


def _tipo_camara(cam, zona):
    n = int(cam[-3:])
    if cam.startswith("CAM-U"):
        return ("PTZ 4K", 9.0) if n % 4 == 0 else ("Domo fija 1080p", 6.5)
    if "Corredor" in zona:
        return ("LPR lectura de placas", 5.0)
    return ("Bala fija 1080p", 6.0)


def cargar_camaras():
    cams = []
    with open(os.path.join(AQUI, "camaras.csv"), encoding="utf-8") as f:
        for i, r in enumerate(csv.DictReader(f, delimiter=";")):
            tipo, mbps = _tipo_camara(r["CAM"], r["ZONA"])
            rng = random.Random(r["CAM"])
            loss = float(r["LOSS"])
            cams.append({
                "id": r["CAM"], "zona": r["ZONA"], "ont": r["ONT"], "fat": r["FAT"], "fdt": r["FDT"],
                "olt": r["OLT"], "sitio": OLT_SITIO[r["OLT"]],
                "lat": float(r["LAT"]), "lon": float(r["LON"]),
                "loss_db": loss, "margin_db": float(r["MARGIN"]),
                # OLT GPON clase B+: Tx ~ +3 dBm → Rx ONT = Tx − pérdida
                "rx_base": round(3.0 - loss + rng.uniform(-0.4, 0.4), 2),
                "tipo": tipo, "mbps": mbps * rng.uniform(0.9, 1.1),
                "ambito": "Urbano" if r["CAM"].startswith("CAM-U") else "Rural",
                "vms": VMS_REC[i % 3],
                "sw": "SWN-" + r["CAM"][4:],              # switch PoE industrial del nodo
                "ont_host": r["ONT"],                      # ONT Nokia G-010G-Q del nodo
                "ip": f"100.64.{i // 250}.{(i % 250) + 2}",
            })
    return cams


CAMARAS = cargar_camaras()


def _off(lat, lon, i, paso=0.00035):
    """Pequeño desplazamiento para que los equipos del CSC no queden encimados en el mapa."""
    cols = 6
    return round(lat + (i // cols) * paso, 6), round(lon + (i % cols) * paso, 6)


# --------------------------------------------------------------------------
# Núcleo del CSC (FICTICIO) — host: (nombre visible, plantilla, grupo, extra)
# --------------------------------------------------------------------------
CSC_CORE = [
    ("WAN-ISP-01", "Internet · ISP principal (1 Gbps)", "wan", "CSC/Red/Internet", {"ip": "200.10.20.1", "cap": 1000}),
    ("WAN-ISP-02", "Internet · ISP respaldo (500 Mbps)", "wan", "CSC/Red/Internet", {"ip": "190.50.60.1", "cap": 500}),
    ("FW-CSC-01", "Firewall perimetral 01 (HA activo)", "firewall", "CSC/Seguridad/Firewalls", {"ip": "10.16.0.2", "rol": 1}),
    ("FW-CSC-02", "Firewall perimetral 02 (HA pasivo)", "firewall", "CSC/Seguridad/Firewalls", {"ip": "10.16.0.3", "rol": 0}),
    ("SW-CORE-01", "Switch núcleo 01 (48×10G)", "switch", "CSC/Red/Switches", {"ip": "10.16.0.4", "puertos": 48}),
    ("SW-CORE-02", "Switch núcleo 02 (48×10G)", "switch", "CSC/Red/Switches", {"ip": "10.16.0.5", "puertos": 48}),
    ("SW-DC-01", "Switch centro de datos (servidores)", "switch", "CSC/Red/Switches", {"ip": "10.16.0.6", "puertos": 48}),
    ("SW-SALA-01", "Switch sala de monitoreo (operadores)", "switch", "CSC/Red/Switches", {"ip": "10.16.0.7", "puertos": 24}),
    ("SRV-VMS-MGMT", "VMS · Servidor de gestión", "servidor", "CSC/Servidores/Video", {"ip": "10.16.10.10"}),
    ("SRV-VMS-REC-01", "VMS · Servidor de grabación 01", "vms", "CSC/Servidores/Video", {"ip": "10.16.10.11"}),
    ("SRV-VMS-REC-02", "VMS · Servidor de grabación 02", "vms", "CSC/Servidores/Video", {"ip": "10.16.10.12"}),
    ("SRV-VMS-REC-03", "VMS · Servidor de grabación 03", "vms", "CSC/Servidores/Video", {"ip": "10.16.10.13"}),
    ("STG-NAS-01", "Almacenamiento de video (480 TB)", "storage", "CSC/Servidores/Video", {"ip": "10.16.10.20"}),
    ("SRV-LPR-01", "Analítica · Lectura de placas (GPU)", "servidor", "CSC/Servidores/Analítica", {"ip": "10.16.10.30"}),
    ("SRV-VIDEOWALL", "Controlador de videowall", "servidor", "CSC/Servidores/Video", {"ip": "10.16.10.40"}),
    ("SRV-AD-01", "Directorio y autenticación", "servidor", "CSC/Servidores/Infraestructura", {"ip": "10.16.20.10"}),
    ("SRV-BACKUP-01", "Respaldo", "servidor", "CSC/Servidores/Infraestructura", {"ip": "10.16.20.20"}),
    ("SRV-GESTOR-OLT", "Gestión de OLT · Nokia Altiplano (del cliente)", "servidor", "CSC/Servidores/Gestión de OLT",
     {"ip": "10.16.20.30"}),
    ("DB-INCIDENTES-01", "BD Incidentes · PostgreSQL primaria", "db", "CSC/Bases de datos", {"ip": "10.16.30.10", "rol": "primaria"}),
    ("DB-INCIDENTES-02", "BD Incidentes · PostgreSQL réplica", "db", "CSC/Bases de datos", {"ip": "10.16.30.11", "rol": "replica"}),
    ("DB-VMS-01", "BD del VMS (eventos de video)", "db", "CSC/Bases de datos", {"ip": "10.16.30.20", "rol": "primaria"}),
    ("DB-LPR-01", "BD Placas leídas (series de tiempo)", "db", "CSC/Bases de datos", {"ip": "10.16.30.30", "rol": "primaria"}),
    ("APP-CAD", "Sistema de despacho de emergencias (CAD)", "app", "CSC/Aplicaciones", {"url": "https://cad.csc.local", "db": "DB-INCIDENTES-01"}),
    ("APP-PORTAL", "Portal y app ciudadana (botón de pánico)", "app", "CSC/Aplicaciones", {"url": "https://ciudadano.csc.local", "db": "DB-INCIDENTES-01"}),
    ("APP-API", "API Gateway de integración", "app", "CSC/Aplicaciones", {"url": "https://api.csc.local", "db": None}),
    ("APP-GIS", "Mapa operativo GIS", "app", "CSC/Aplicaciones", {"url": "https://gis.csc.local", "db": None}),
    ("APP-NOTIF", "Notificaciones SMS / Push", "app", "CSC/Aplicaciones", {"url": "https://notif.csc.local", "db": None}),
    ("APP-VMS-WEB", "Cliente web del VMS", "app", "CSC/Aplicaciones", {"url": "https://vms.csc.local", "db": "DB-VMS-01"}),
    ("UPS-CSC-01", "UPS centro de datos 40 kVA", "energia", "CSC/Energía", {"sitio": "CSC", "autonomia_min": 25}),
    ("GEN-CSC-01", "Generador eléctrico 150 kVA", "generador", "CSC/Energía", {"sitio": "CSC"}),
    ("AMB-DC-CSC", "Sensor ambiental centro de datos", "ambiente", "CSC/Energía", {"sitio": "CSC"}),
]


CSC_CORE_IDX = {h: extra for h, _, _, _, extra in CSC_CORE}


# Servicios de negocio (árbol de servicios y SLA en Zabbix)
SERVICIOS = {
    "ACCESO": "Videovigilancia · red de acceso GPON",
    "TRANSPORTE": "Transporte IP/MPLS (anillo 10G)",
    "VIDEO": "Grabación y almacenamiento de video",
    "BD": "Bases de datos",
    "INFRA": "Infraestructura del centro de datos",
    "CAD": "Despacho de emergencias (CAD)",
    "PORTAL": "Portal y app ciudadana",
    "API": "API de integración",
    "GIS": "Mapa operativo GIS",
    "NOTIF": "Notificaciones SMS / Push",
    "VMSWEB": "Cliente web del VMS",
    "ECU911": "Interconexión SIS ECU 911 Ibarra",
}
SERVICIO_RAIZ = "CSC Ibarra · Servicio integral"

# Afectaciones de terceros: la red del cliente (OLT, fibra troncal y el sistema que gestiona las OLT) y la energía
# pública. Sus alarmas se atienden igual, pero llevan sla=TERCERO_* en lugar del código del servicio: no entran en el
# cálculo del SLA y se informan aparte (servicios y SLA informativos, sección propia en el reporte, categoría en GLPI).
GESTOR_OLT = "SRV-GESTOR-OLT"
TERCEROS = {"TERCERO_OLT": "Terceros · OLT, fibra troncal y gestión de OLT (cliente)",
            "TERCERO_ENERGIA": "Terceros · Energía pública (corte masivo)"}
CAUSA_TERCERO = {"TERCERO_OLT": "OLT y fibra troncal del cliente", "TERCERO_ENERGIA": "Energía pública"}
TERCEROS_RAIZ = "Afectaciones de terceros (fuera del SLA)"


def tercero_de(host, tpl):
    """Código TERCERO_* si las alarmas del host son de un tercero; None si cuentan para el SLA."""
    if tpl in ("olt", "fdt") or host == GESTOR_OLT:
        return "TERCERO_OLT"
    if tpl == "energia":                          # rectificadores de las centrales y UPS del centro de datos
        return "TERCERO_ENERGIA"
    return None
SLO_GLOBAL, SLO_SERVICIO = "99.97", "99.9"
APP_SERV = {"APP-CAD": "CAD", "APP-PORTAL": "PORTAL", "APP-API": "API", "APP-GIS": "GIS",
            "APP-NOTIF": "NOTIF", "APP-VMS-WEB": "VMSWEB"}


def servicio_de(host, tpl):
    if host == GESTOR_OLT:
        return "ACCESO"
    if host in APP_SERV:
        return APP_SERV[host]
    if tpl == "externo":
        return "ECU911"
    if tpl in ("camara", "fdt", "olt", "ont", "swpoe"):
        return "ACCESO"
    if tpl in ("router", "enlace"):
        return "TRANSPORTE"
    if tpl in ("vms", "storage") or host == "SRV-VMS-MGMT":
        return "VIDEO"
    if tpl == "db":
        return "BD"
    if tpl == "servidor":
        return "INFRA"
    return "NINGUNO"


# Un proxy Zabbix por central: recolecta localmente y aguanta cortes del anillo
PROXIES = {"CSC": "proxy-csc", "SAI": "proxy-sai", "CAR": "proxy-car"}


def sitio_de(h):
    ex = h.get("extra", {}) or {}
    if h["tpl"] in ("camara", "ont", "swpoe"):
        return ex["sitio"]
    if h["tpl"] == "fdt":
        return OLT_SITIO[FDTS[h["host"]][0]]
    if h["tpl"] in ("router", "olt") or h["host"].startswith("RECT-"):
        return ex["sitio"]
    return "CORE"


def periodo_inicio(dias=60):
    """Medianoche local de hace `dias` días (inicio de la carga histórica y del SLA)."""
    import time as _t
    from datetime import datetime, timedelta
    d = datetime.fromtimestamp(_t.time()).replace(hour=0, minute=0, second=0, microsecond=0) - timedelta(days=dias)
    return int(d.timestamp())


def hosts():
    """Lista de hosts a crear en Zabbix."""
    out = []
    c = SITIOS["CSC"]
    for i, (h, nombre, tpl, grupo, extra) in enumerate(CSC_CORE):
        lat, lon = _off(c["lat"] + 0.0006, c["lon"] - 0.002, i)
        out.append({"host": h, "name": nombre, "tpl": tpl, "groups": [grupo],
                    "lat": lat, "lon": lon, "ip": extra.get("ip", ""),
                    "tags": {"sitio": "CSC Ibarra", "capa": grupo.split("/")[1]}, "extra": extra})

    for sid, s in SITIOS.items():
        n = s["nombre"]
        out.append({"host": s["router"], "name": f"Router de borde · {n} (Nokia 7250 IXR-e)", "tpl": "router",
                    "groups": ["CSC/Red/Routers"], "lat": s["lat"] + 0.0002, "lon": s["lon"],
                    "ip": f"{s['mgmt']}.11", "tags": {"sitio": n, "capa": "Red"}, "extra": {"sitio": sid}})
        olt_n = {"OLT-001": "OLT Ibarra Centro", "OLT-002": "OLT San Antonio de Ibarra", "OLT-003": "OLT Caranqui – Sur"}[s["olt"]]
        out.append({"host": s["olt"], "name": f"{s['olt']} · {olt_n} (Nokia Lightspan MF-2)", "tpl": "olt",
                    "groups": ["CSC/Red/OLT GPON"], "lat": s["lat"], "lon": s["lon"] + 0.0002,
                    "ip": f"{s['mgmt']}.12", "tags": {"sitio": n, "capa": "Acceso GPON", "olt": s["olt"]},
                    "extra": {"sitio": sid}})
        out.append({"host": s["rect"], "name": f"Rectificador −48 V · {n}", "tpl": "energia",
                    "groups": ["CSC/Energía"], "lat": s["lat"] - 0.0002, "lon": s["lon"],
                    "ip": f"{s['mgmt']}.10", "tags": {"sitio": n, "capa": "Energía"},
                    "extra": {"sitio": sid, "autonomia_min": 45}})

    for lid, e in ENLACES.items():
        a, b = SITIOS[e["a"]], SITIOS[e["b"]]
        out.append({"host": lid, "name": e["nombre"], "tpl": "enlace", "groups": ["CSC/Red/Enlaces IP-MPLS"],
                    "lat": round((a["lat"] + b["lat"]) / 2, 6), "lon": round((a["lon"] + b["lon"]) / 2, 6),
                    "ip": "", "tags": {"capa": "Transporte", "enlace": lid}, "extra": e})

    for fid, (olt, lat, lon) in FDTS.items():
        total = sum(1 for cm in CAMARAS if cm["fdt"] == fid)
        out.append({"host": fid, "name": f"{fid} · Gabinete de distribución ({olt})", "tpl": "fdt",
                    "groups": ["CSC/Planta externa/FDT"], "lat": lat, "lon": lon, "ip": "",
                    "tags": {"olt": olt, "fdt": fid, "capa": "Planta externa"}, "extra": {"total": total}})

    e = ECU911
    a = SITIOS["CSC"]
    out.append({"host": e["enlace"], "name": "Enlace 100G · CSC ↔ SIS ECU 911 Ibarra", "tpl": "enlace",
                "groups": ["CSC/Red/Enlaces externos"], "lat": round((a["lat"] + e["lat"]) / 2, 6),
                "lon": round((a["lon"] + e["lon"]) / 2, 6), "ip": "10.255.9.0",
                "tags": {"capa": "Transporte", "enlace": e["enlace"], "entidad": "SIS ECU 911"}, "extra": e})
    out.append({"host": e["host"], "name": "SIS ECU 911 Ibarra (entidad externa)", "tpl": "externo",
                "groups": ["CSC/Entidades externas"], "lat": e["lat"], "lon": e["lon"], "ip": "10.255.9.1",
                "tags": {"capa": "Entidades externas", "entidad": "SIS ECU 911"}, "extra": e})

    for cm in CAMARAS:
        nodo = f"CSC/Nodos por FDT/{cm['fdt']}"
        out.append({"host": cm["ont_host"], "name": f"{cm['ont_host']} · ONT de {cm['id']}", "tpl": "ont",
                    "groups": ["CSC/Nodos de videovigilancia/ONT", nodo], "lat": cm["lat"], "lon": cm["lon"], "ip": "",
                    "tags": {"zona": cm["zona"], "olt": cm["olt"], "fdt": cm["fdt"], "fat": cm["fat"], "camara": cm["id"],
                             "capa": "Nodos de videovigilancia", "equipo": "ONT Nokia G-010G-Q"}, "extra": cm})
        out.append({"host": cm["sw"], "name": f"{cm['sw']} · Switch PoE del nodo {cm['id']}", "tpl": "swpoe",
                    "groups": ["CSC/Nodos de videovigilancia/Switches PoE", nodo], "lat": cm["lat"], "lon": cm["lon"],
                    "ip": "", "tags": {"zona": cm["zona"], "fdt": cm["fdt"], "camara": cm["id"],
                                       "capa": "Nodos de videovigilancia", "equipo": "Switch PoE industrial 4 puertos"}, "extra": cm})
        out.append({"host": cm["id"], "name": f"{cm['id']} · {cm['zona']}", "tpl": "camara",
                    "groups": [f"CSC/Cámaras/{cm['ambito']}", f"CSC/Cámaras/Zona {cm['zona']}", nodo],
                    "lat": cm["lat"], "lon": cm["lon"], "ip": cm["ip"],
                    "tags": {"zona": cm["zona"], "tipo": cm["tipo"], "olt": cm["olt"], "fdt": cm["fdt"],
                             "fat": cm["fat"], "ont": cm["ont"], "vms": cm["vms"], "capa": "Cámaras"},
                    "extra": cm})

    out.append({"host": "CSC-KPI", "name": "CSC Ibarra · Indicadores generales", "tpl": "kpi",
                "groups": ["CSC/Indicadores"], "lat": c["lat"], "lon": c["lon"], "ip": "",
                "tags": {"sitio": "CSC Ibarra", "capa": "Indicadores"}, "extra": {}})
    for h in out:
        h["servicio"] = servicio_de(h["host"], h["tpl"])
        h["sitio"] = sitio_de(h)
        h["tercero"] = tercero_de(h["host"], h["tpl"])
        h["sla"] = h["tercero"] or h["servicio"]           # valor de {$SLA.SERVICIO}: el tag sla de sus alarmas
        if h["tercero"]:
            h["tags"] = {**h["tags"], "responsable": "tercero", "causa_tercero": CAUSA_TERCERO[h["tercero"]]}
    return out


if __name__ == "__main__":
    hs = hosts()
    from collections import Counter
    print(len(hs), "hosts", Counter(h["tpl"] for h in hs))
