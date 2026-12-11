"""Ficha económica sintética del CSC Ibarra, con la lógica de PresuPlan: país ECUADOR, USD (TRM 1), CeCo OPERACIONES,
IVA 15 % (los valores van sin IVA), renta 25 %, CAPEX de la implementación 2025 (caja 70 % al arrancar, 20 % en el mes,
10 % a 30 días) y OPEX mensual de la operación por cuenta del modelo presupuestal.

Es la fuente única: provision.py escribe la ficha de cada equipo en el inventario de Zabbix (serie, activo fijo,
fabricante, modelo, contrato, compra, instalación y fin de garantía) y glpi_finanzas.py la lleva a GLPI (información
financiera, contratos con sus costos, presupuestos, proyecto y costos de los tickets). Todo es ficticio.
"""
import hashlib
from datetime import date, timedelta

PAIS, MONEDA, TRM, CECO, IVA, RENTA = "ECUADOR", "USD", 1.0, "OPERACIONES", 0.15, 0.25
CAJA_CAPEX = (0.70, 0.20, 0.10)          # inversión inmediata, pagado en el mes, a 30 días (modelo PresuPlan)
PROYECTO = "CSC Ibarra · Implementación y operación"
INICIO_OPERACION = date(2025, 9, 1)
DEL_CLIENTE = "Propiedad del cliente (red GPON): sin valor para OSC"

PROVEEDOR_CCTV = "Mayorista de videovigilancia"
PROVEEDOR_RED = "Mayorista de redes y telecomunicaciones"
PROVEEDOR_SERVIDORES = "Mayorista de servidores y almacenamiento"
PROVEEDOR_SOFTWARE = "Fabricante de software de seguridad ciudadana"
PROVEEDOR_ENERGIA = "Servicio técnico de energía"
PROVEEDOR_OBRA = "Contratista de obra civil y fibra"
PROVEEDORES_NUEVOS = [
    (PROVEEDOR_CCTV, "Cámaras, domos PTZ y lectores de placas"),
    (PROVEEDOR_RED, "ONT, switches, routers y firewalls"),
    (PROVEEDOR_SERVIDORES, "Servidores, almacenamiento de video y bases de datos"),
    (PROVEEDOR_SOFTWARE, "CAD, VMS, GIS, portal ciudadano y notificaciones"),
    (PROVEEDOR_OBRA, "Instalación de nodos, postes y tendido de fibra del anillo"),
]

# Contratos de soporte de la operación: nombre → (proveedor, tipo, cuenta del modelo, USD por mes o por año, meses)
CONTRATO_CCTV = "Soporte y repuestos de cámaras"
CONTRATO_INTERNET = "Acceso a Internet dedicado"
CONTRATO_ENERGIA = "Mantenimiento de UPS y generador"
CONTRATO_RED = "Soporte de red y transporte"
CONTRATO_PLATAFORMA = "Soporte de plataforma de servidores"
CONTRATO_SOFTWARE = "Licencias y soporte de software"
CONTRATOS = {
    CONTRATO_CCTV: ("Servicio técnico de cámaras", "Soporte y mantenimiento", "Mantenimiento y Adecuaciones",
                    2450, "mes", 36),
    CONTRATO_INTERNET: ("Proveedor de Internet", "Servicio", "Licencias y Conectividad", 1350, "mes", 24),
    CONTRATO_ENERGIA: (PROVEEDOR_ENERGIA, "Soporte y mantenimiento", "Mantenimiento y Adecuaciones", 980, "mes", 24),
    CONTRATO_RED: (PROVEEDOR_RED, "Soporte y mantenimiento", "Honorarios", 2900, "mes", 36),
    CONTRATO_PLATAFORMA: (PROVEEDOR_SERVIDORES, "Soporte y mantenimiento", "Mantenimiento y Adecuaciones",
                          2100, "mes", 36),
    CONTRATO_SOFTWARE: (PROVEEDOR_SOFTWARE, "Licenciamiento", "Licencias y Conectividad", 38000, "año", 36),
}

NUMERO_CONTRATO = {nombre: f"CSC-CT-2025-{i:02d}" for i, nombre in enumerate(CONTRATOS, start=1)}

PPTO_CAPEX = "CSC Ibarra · CAPEX implementación 2025"
PPTO_OPEX_2025 = "CSC Ibarra · OPEX operación 2025"
PPTO_OPEX_2026 = "CSC Ibarra · OPEX operación 2026"
PRESUPUESTOS = [  # nombre, tipo, desde, hasta, valor USD sin IVA
    (PPTO_CAPEX, "CAPEX", date(2025, 1, 1), date(2025, 12, 31), 1_120_000),
    (PPTO_OPEX_2025, "OPEX", date(2025, 9, 1), date(2025, 12, 31), 175_000),
    (PPTO_OPEX_2026, "OPEX", date(2026, 1, 1), date(2026, 12, 31), 470_000),
]


def ppto_opex(dia):
    return PPTO_OPEX_2025 if dia.year == 2025 else PPTO_OPEX_2026


# Rubros del proyecto que no son equipos (los equipos van en la información financiera de cada activo)
COSTOS_PROYECTO_CAPEX = [  # cuenta, detalle, USD, desde, hasta
    ("Honorarios", "Ingeniería de detalle y diseño de la red (FibraPlan)", 48_000, date(2025, 2, 1), date(2025, 3, 31)),
    ("Mantenimiento y Adecuaciones", "Instalación y obra civil de 145 nodos (postes, cajas, acometidas)", 94_250,
     date(2025, 4, 1), date(2025, 8, 15)),
    ("Herramientas y Equipos", "Fusionadora, OTDR y herramientas de campo", 12_400, date(2025, 3, 1), date(2025, 3, 31)),
    ("Honorarios", "Puesta en marcha e integración con el ECU 911", 26_000, date(2025, 8, 1), date(2025, 8, 31)),
    ("Gastos de personal", "Capacitación de operadores y supervisores", 9_600, date(2025, 8, 15), date(2025, 8, 31)),
]
COSTOS_PROYECTO_MES = [  # cuenta, detalle, USD por mes
    ("Gastos de Personal (Proyectos)", "Técnicos de campo, red y plataforma en sitio", 18_500),
    ("Servicio de Transporte", "Movilidad de las cuadrillas de campo", 1_150),
    ("Materiales y Repuestos", "Stock de repuestos (fuentes, conectores, empalmes)", 650),
]
COSTOS_PROYECTO_ANIO = [("Seguros", "Póliza de equipos contra robo y daño", 8_900)]
FASES = [  # nombre, desde, hasta, % avance
    ("Ingeniería y diseño", date(2025, 2, 1), date(2025, 3, 31), 100),
    ("Suministro de equipos", date(2025, 3, 1), date(2025, 6, 30), 100),
    ("Instalación por zonas", date(2025, 4, 1), date(2025, 8, 15), 100),
    ("Puesta en marcha e integración", date(2025, 8, 1), date(2025, 8, 31), 100),
    ("Operación y soporte (36 meses)", INICIO_OPERACION, date(2028, 8, 31), 45),
]

# Perfil por equipo: (cuenta, fabricante, modelo, USD sin IVA, garantía meses, vida útil años, proveedor, contrato)
CAMARAS = {
    "Domo fija 1080p": ("Materiales y Repuestos", "Genérico CCTV", "Domo IP 1080p IR", 420, 36, 5),
    "Bala fija 1080p": ("Materiales y Repuestos", "Genérico CCTV", "Bala IP 1080p IR", 390, 36, 5),
    "PTZ 4K": ("Materiales y Repuestos", "Genérico CCTV", "Domo PTZ 4K 32×", 1850, 36, 5),
    "LPR lectura de placas": ("Materiales y Repuestos", "Genérico CCTV", "Cámara LPR 2 MP", 2600, 36, 5),
}
PERFILES = {  # prefijo del host → perfil
    "ONT": ("Materiales y Repuestos", "Nokia", "G-010G-Q", 95, 36, 5, PROVEEDOR_RED, CONTRATO_RED),
    "SWN": ("Materiales y Repuestos", "Genérico industrial", "Switch PoE 4 puertos", 340, 36, 5, PROVEEDOR_RED,
            CONTRATO_RED),
    "RTR": ("Herramientas y Equipos", "Nokia", "7250 IXR-e", 11_500, 36, 5, PROVEEDOR_RED, CONTRATO_RED),
    "FW": ("Herramientas y Equipos", "Genérico seguridad", "Firewall NGFW 10G", 14_500, 36, 5, PROVEEDOR_RED,
           CONTRATO_RED),
    "SW-CORE": ("Herramientas y Equipos", "Genérico red", "Switch 48×10G", 9_800, 36, 5, PROVEEDOR_RED, CONTRATO_RED),
    "SW-DC": ("Herramientas y Equipos", "Genérico red", "Switch 24×10G", 6_200, 36, 5, PROVEEDOR_RED, CONTRATO_RED),
    "SW-SALA": ("Herramientas y Equipos", "Genérico red", "Switch 48×1G PoE", 2_400, 36, 5, PROVEEDOR_RED,
                CONTRATO_RED),
    "SRV-VMS-REC": ("Herramientas y Equipos", "Genérico servidores", "Servidor de grabación 2U", 12_500, 36, 3,
                    PROVEEDOR_SERVIDORES, CONTRATO_PLATAFORMA),
    "SRV-LPR": ("Herramientas y Equipos", "Genérico servidores", "Servidor GPU 2U", 18_000, 36, 3,
                PROVEEDOR_SERVIDORES, CONTRATO_PLATAFORMA),
    "SRV-VIDEOWALL": ("Herramientas y Equipos", "Genérico servidores", "Controlador de videowall", 9_500, 36, 3,
                      PROVEEDOR_SERVIDORES, CONTRATO_PLATAFORMA),
    "SRV-BACKUP": ("Herramientas y Equipos", "Genérico servidores", "Servidor de respaldo 2U", 6_800, 36, 3,
                   PROVEEDOR_SERVIDORES, CONTRATO_PLATAFORMA),
    "SRV": ("Herramientas y Equipos", "Genérico servidores", "Servidor 1U", 6_500, 36, 3, PROVEEDOR_SERVIDORES,
            CONTRATO_PLATAFORMA),
    "STG": ("Herramientas y Equipos", "Genérico almacenamiento", "NAS 480 TB", 68_000, 36, 3, PROVEEDOR_SERVIDORES,
            CONTRATO_PLATAFORMA),
    "DB": ("Herramientas y Equipos", "Genérico servidores", "Servidor de base de datos 2U", 9_800, 36, 3,
           PROVEEDOR_SERVIDORES, CONTRATO_PLATAFORMA),
    "UPS": ("Herramientas y Equipos", "Genérico energía", "UPS 40 kVA", 18_500, 24, 5, PROVEEDOR_ENERGIA,
            CONTRATO_ENERGIA),
    "RECT": ("Herramientas y Equipos", "Genérico energía", "Rectificador −48 V", 4_200, 24, 5, PROVEEDOR_ENERGIA,
             CONTRATO_ENERGIA),
    "GEN": ("Herramientas y Equipos", "Genérico energía", "Generador diésel 150 kVA", 32_000, 24, 10,
            PROVEEDOR_ENERGIA, CONTRATO_ENERGIA),
    "AMB": ("Materiales y Repuestos", "Genérico energía", "Sensor de temperatura y puerta", 650, 12, 5,
            PROVEEDOR_ENERGIA, CONTRATO_ENERGIA),
    "ENL": ("Mantenimiento y Adecuaciones", "Obra propia", "Tramo de fibra del anillo", 38_000, 12, 10,
            PROVEEDOR_OBRA, CONTRATO_RED),
    "WAN": ("Licencias y Conectividad", "Proveedor de Internet", "Acceso dedicado", 0, 0, 0, "Proveedor de Internet",
            CONTRATO_INTERNET),
}
APLICACIONES = {
    "APP-CAD": 52_000, "APP-PORTAL": 24_000, "APP-API": 15_000, "APP-GIS": 21_000, "APP-NOTIF": 9_500,
    "APP-VMS-WEB": 12_000,
}
DEL_CLIENTE_PREFIJOS = ("OLT-", "FDT-", "SRV-GESTOR-OLT")
SIN_FICHA = ("CSC-KPI", "SIS-")

# Fechas de suministro e instalación por grupo de equipos (la implementación de 2025)
COMPRAS = {
    "nucleo": (date(2025, 3, 10), 25), "acceso": (date(2025, 4, 7), 70), "obra": (date(2025, 4, 1), 100),
    "software": (date(2025, 6, 2), 60),
}


def _azar(texto, n):
    """Entero estable 0..n-1 a partir de un texto (misma ficha en cada corrida y en Zabbix y GLPI)."""
    return int(hashlib.sha256(texto.encode()).hexdigest()[:8], 16) % n


def perfil(h):
    """(cuenta, fabricante, modelo, valor, garantía, vida, proveedor, contrato) o None si no tiene ficha."""
    codigo = h["host"]
    if codigo.startswith(SIN_FICHA):
        return None
    if codigo.startswith(DEL_CLIENTE_PREFIJOS):
        return ("—", "Del cliente", "", 0, 0, 0, "Operador de la red GPON del cliente", None)
    if codigo.startswith("CAM-"):
        tipo = h.get("extra", {}).get("tipo", "Domo fija 1080p")
        return (*CAMARAS[tipo], PROVEEDOR_CCTV, CONTRATO_CCTV)
    if codigo in APLICACIONES:
        return ("Licencias y Conectividad", "Licencia perpetua", h["name"], APLICACIONES[codigo], 12, 3,
                PROVEEDOR_SOFTWARE, CONTRATO_SOFTWARE)
    for prefijo in sorted(PERFILES, key=len, reverse=True):
        if codigo.startswith(prefijo):
            return PERFILES[prefijo]
    return None


def _grupo_compra(codigo):
    if codigo.startswith(("CAM-", "ONT-", "SWN-")):
        return "acceso"
    if codigo.startswith("ENL-"):
        return "obra"
    if codigo.startswith("APP-"):
        return "software"
    return "nucleo"


def ficha(h, n):
    """Ficha económica del equipo `h` (dict de inventario.hosts()); `n` es su número de activo. None si no aplica."""
    p = perfil(h)
    if not p:
        return None
    cuenta, fabricante, modelo, valor, garantia, vida, proveedor, contrato = p
    codigo = h["host"]
    del_cliente = codigo.startswith(DEL_CLIENTE_PREFIJOS)
    base, ventana = COMPRAS[_grupo_compra(codigo)]
    compra = base + timedelta(days=_azar(codigo + "c", ventana))
    entrega = compra + timedelta(days=7 + _azar(codigo + "e", 14))
    instalacion = min(entrega + timedelta(days=5 + _azar(codigo + "i", 30)), INICIO_OPERACION - timedelta(days=1))
    orden = 1 + _azar(_grupo_compra(codigo) + proveedor, 40)
    return {
        "codigo": codigo, "cuenta": cuenta, "fabricante": fabricante, "modelo": modelo, "valor": valor,
        "garantia_meses": garantia, "vida_anios": vida, "proveedor": proveedor, "contrato": contrato,
        "del_cliente": del_cliente, "activo": f"CSC-AF-{n:05d}" if valor else None,
        "serie": f"{codigo.split('-')[0]}{_azar(codigo, 10**8):08d}",
        "compra": compra, "entrega": entrega, "instalacion": instalacion,
        "fin_garantia": _mas_meses(instalacion, garantia) if garantia else None,
        "orden": None if del_cliente or not valor else f"OC-2025-{orden:03d}",
        "factura": None if del_cliente or not valor else f"001-001-{_azar(proveedor, 9000) + orden * 37:09d}",
        "guia": None if del_cliente or not valor else f"GR-{compra:%Y%m}-{_azar(codigo + 'g', 999):03d}",
        "instalador": PROVEEDOR_OBRA if _grupo_compra(codigo) in ("acceso", "obra") else "OSC · equipo de implementación",
    }


def _mas_meses(dia, meses):
    anio, mes = divmod(dia.month - 1 + meses, 12)
    return date(dia.year + anio, mes + 1, min(dia.day, 28))


def fichas(hosts):
    """{código: ficha} de todos los equipos, con números de activo estables por orden de código."""
    out, n = {}, 0
    for h in sorted(hosts, key=lambda x: x["host"]):
        p = perfil(h)
        if p and p[3]:                               # solo lo que tiene valor es activo fijo de OSC
            n += 1
        f = ficha(h, n)
        if f:
            out[h["host"]] = f
    return out


def inventario_zabbix(f):
    """Campos del inventario de Zabbix (texto, máx. 64) que llevan la ficha económica."""
    if not f:
        return {}
    inv = {"serialno_a": f["serie"], "vendor": f["fabricante"][:64], "model": (f["modelo"] or "")[:64],
           "installer_name": f["instalador"][:64], "date_hw_purchase": f"{f['compra']:%Y-%m-%d}",
           "date_hw_install": f"{f['instalacion']:%Y-%m-%d}"}
    if f["activo"]:
        inv["asset_tag"] = f["activo"]
    if f["contrato"]:
        inv["contract_number"] = f"{NUMERO_CONTRATO[f['contrato']]} · {f['contrato']}"[:64]
    if f["fin_garantia"]:
        inv["date_hw_expiry"] = f"{f['fin_garantia']:%Y-%m-%d}"
    return inv


def meses(desde, hasta):
    """Primer día de cada mes entre `desde` y `hasta` (incluidos)."""
    out, d = [], date(desde.year, desde.month, 1)
    while d <= hasta:
        out.append(d)
        d = _mas_meses(d, 1)
    return out


def resumen(fs):
    """Totales de la inversión (sin IVA), útiles para el reporte y las pruebas."""
    capex = sum(f["valor"] for f in fs.values() if not f["del_cliente"])
    obra = sum(x[2] for x in COSTOS_PROYECTO_CAPEX)
    return {"equipos": capex, "proyecto": obra, "capex": capex + obra, "iva": round((capex + obra) * IVA, 2),
            "caja_capex": [round((capex + obra) * p, 2) for p in CAJA_CAPEX]}
