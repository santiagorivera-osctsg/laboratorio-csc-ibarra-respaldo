"""Plantilla Excel de datos reales del CSC Ibarra, precargada con los datos del laboratorio."""
import sys

sys.path.insert(0, "/Users/oscit/zabbix/csc-sim")
import inventario as inv  # noqa: E402
from openpyxl import Workbook  # noqa: E402
from openpyxl.comments import Comment  # noqa: E402
from openpyxl.drawing.image import Image  # noqa: E402
from openpyxl.formatting.rule import CellIsRule, FormulaRule  # noqa: E402
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side  # noqa: E402
from openpyxl.workbook.defined_name import DefinedName  # noqa: E402
from openpyxl.worksheet.datavalidation import DataValidation  # noqa: E402

SALIDA = sys.argv[1]
LOGO = "/Users/oscit/zabbix/csc-sim/marca/osc-logo.png"
AZUL, MAGENTA, TINTA = "000086", "D6004A", "10123A"
FUENTE = "Arial"
FILA_ENC, FILA_INI, FILA_FIN = 5, 6, 1000          # encabezados en la fila 5; datos de la 6 a la 1000
ESTADOS = ["Pendiente", "Validado sin cambios", "Corregido", "Nuevo", "Dar de baja"]

f_titulo = Font(name=FUENTE, size=16, bold=True, color=AZUL)
f_sub = Font(name=FUENTE, size=10, color="555B70")
f_enc = Font(name=FUENTE, size=10, bold=True, color="FFFFFF")
f_txt = Font(name=FUENTE, size=10, color=TINTA)
f_ej = Font(name=FUENTE, size=10, italic=True, color="7A7F92")
r_enc = PatternFill("solid", fgColor=AZUL)
r_editar = PatternFill("solid", fgColor="FFF6D6")      # amarillo suave: celdas para completar o corregir
r_franja = PatternFill("solid", fgColor=MAGENTA)
borde = Border(bottom=Side(style="thin", color="DDE0EE"))
envolver = Alignment(wrap_text=True, vertical="top")


def banner(ws, titulo, subtitulo, ancho_col):
    ws.row_dimensions[1].height = 34
    ws.row_dimensions[2].height = 18
    img = Image(LOGO)
    img.height, img.width = 30, round(30 * 398 / 96)
    ws.add_image(img, "A1")
    ws["C1"] = titulo
    ws["C1"].font = f_titulo
    ws["C2"] = subtitulo
    ws["C2"].font = f_sub
    for c in range(1, ancho_col + 1):
        ws.cell(row=3, column=c).fill = r_franja
    ws.row_dimensions[3].height = 4


def tabla(wb, nombre, titulo, descripcion, columnas, filas, notas=None):
    """columnas: [(encabezado, ancho, obligatorio)]. filas: listas de valores. Devuelve la hoja."""
    ws = wb.create_sheet(nombre)
    banner(ws, titulo, descripcion, len(columnas))
    for i, (enc, ancho, oblig) in enumerate(columnas, 1):
        c = ws.cell(row=FILA_ENC, column=i, value=enc + (" *" if oblig else ""))
        c.font, c.fill, c.alignment = f_enc, r_enc, Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[c.column_letter].width = ancho
        if notas and enc in notas:
            c.comment = Comment(notas[enc], "OSC")
    ws.row_dimensions[FILA_ENC].height = 32
    for r, fila in enumerate(filas, FILA_INI):
        for i, v in enumerate(fila, 1):
            c = ws.cell(row=r, column=i, value=v)
            c.font, c.border, c.fill = f_txt, borde, r_editar
    # filas vacías para altas nuevas, ya con el formato de edición
    for r in range(FILA_INI + len(filas), FILA_INI + len(filas) + 30):
        for i in range(1, len(columnas) + 1):
            ws.cell(row=r, column=i).fill = r_editar
    ws.freeze_panes = ws.cell(row=FILA_INI, column=2)
    ws.auto_filter.ref = f"A{FILA_ENC}:{ws.cell(row=FILA_ENC, column=len(columnas)).column_letter}{FILA_FIN}"
    return ws


def col(ws, encabezado):
    for c in ws[FILA_ENC]:
        if c.value and c.value.rstrip(" *") == encabezado:
            return c.column_letter
    raise KeyError(encabezado)


def rango(ws, encabezado):
    l = col(ws, encabezado)
    return f"{l}{FILA_INI}:{l}{FILA_FIN}"


def lista(ws, encabezado, nombre_rango, mensaje):
    dv = DataValidation(type="list", formula1=f"={nombre_rango}", allow_blank=True, showErrorMessage=True,
                        errorTitle="Valor no válido", error=mensaje, promptTitle=encabezado, prompt=mensaje, showInputMessage=True)
    dv.add(rango(ws, encabezado))
    ws.add_data_validation(dv)


def decimal(ws, encabezado, minimo, maximo, mensaje):
    dv = DataValidation(type="decimal", operator="between", formula1=str(minimo), formula2=str(maximo), allow_blank=True,
                        showErrorMessage=True, errorTitle="Fuera de rango", error=mensaje, promptTitle=encabezado, prompt=mensaje,
                        showInputMessage=True)
    dv.add(rango(ws, encabezado))
    ws.add_data_validation(dv)


def codigo_unico(ws, encabezado="Código"):
    l = col(ws, encabezado)
    dv = DataValidation(type="custom", formula1=f"COUNTIF(${l}${FILA_INI}:${l}${FILA_FIN},{l}{FILA_INI})=1", allow_blank=True,
                        showErrorMessage=True, errorTitle="Código repetido", error="Ese código ya existe en esta hoja. Cada código debe ser único.")
    dv.add(rango(ws, encabezado))
    ws.add_data_validation(dv)
    ws.conditional_formatting.add(rango(ws, encabezado), FormulaRule(
        formula=[f"AND({l}{FILA_INI}<>\"\",COUNTIF(${l}${FILA_INI}:${l}${FILA_FIN},{l}{FILA_INI})>1)"],
        fill=PatternFill("solid", fgColor="F8C7C7"), font=Font(color="9C0006", bold=True)))


def obligatorios(ws, encabezados):
    """Marca en rojo claro una celda obligatoria vacía en una fila que ya tiene código."""
    a = col(ws, "Código") if "Código" in [c.value.rstrip(" *") for c in ws[FILA_ENC] if c.value] else "A"
    for e in encabezados:
        l = col(ws, e)
        ws.conditional_formatting.add(rango(ws, e), FormulaRule(
            formula=[f"AND(${a}{FILA_INI}<>\"\",{l}{FILA_INI}=\"\")"], fill=PatternFill("solid", fgColor="FBD5DC")))


def estados(ws):
    r = rango(ws, "Estado de validación")
    lista(ws, "Estado de validación", "lst_estado", "Elija: Pendiente, Validado sin cambios, Corregido, Nuevo o Dar de baja.")
    reglas = [("Validado sin cambios", "D9F2E3", "1E6B3C"), ("Corregido", "D9F2E3", "1E6B3C"), ("Nuevo", "DCE6FF", AZUL),
              ("Pendiente", "FFE8B3", "7A4F00"), ("Dar de baja", "E3E4EA", "6B7288")]
    for valor, fondo, letra in reglas:
        ws.conditional_formatting.add(r, CellIsRule(operator="equal", formula=[f'"{valor}"'],
                                                    fill=PatternFill("solid", fgColor=fondo), font=Font(color=letra, bold=True)))


# ------------------------------------------------------------------ datos del laboratorio
def filas_sitios():
    return [[k, s["nombre"], s["lat"], s["lon"], s["olt"], s["router"], s["rect"], s["mgmt"] + ".0/24", "Pendiente", ""]
            for k, s in inv.SITIOS.items()]


def filas_enlaces():
    f = [[k, e["a"], e["b"], e["nombre"], 10, e["lat_ms"], "Pendiente", ""] for k, e in inv.ENLACES.items()]
    x = inv.ECU911
    f.append([x["enlace"], "CSC", "ECU911", "Interconexión 100G CSC ↔ SIS ECU 911 Ibarra", x["cap_gbps"], x["lat_ms"], "Pendiente", ""])
    return f


def filas_fdt():
    return [[k, olt, lat, lon, "", "Pendiente", ""] for k, (olt, lat, lon) in inv.FDTS.items()]


def filas_camaras():
    return [[c["id"], c["ambito"], c["zona"], c["tipo"], "", c["sitio"], c["olt"], c["fdt"], c["fat"], c["ont"], c["sw"], c["vms"],
             c["ip"], c["lat"], c["lon"], c["loss_db"], c["margin_db"], "Pendiente", ""] for c in inv.CAMARAS]


TIPOS_NUCLEO = {"wan": "Enlace a Internet", "firewall": "Firewall", "switch": "Switch", "servidor": "Servidor", "vms": "Servidor de grabación",
                "storage": "Almacenamiento", "db": "Base de datos", "app": "Aplicación", "energia": "UPS", "generador": "Generador",
                "ambiente": "Sensor ambiental"}


def filas_nucleo():
    out = []
    for host, nombre, tpl, grupo, extra in inv.CSC_CORE:
        acceso = extra.get("ip") or extra.get("url") or ""
        detalle = ", ".join(f"{k}: {v}" for k, v in extra.items() if k not in ("ip", "url") and v is not None)
        out.append([host, nombre, TIPOS_NUCLEO.get(tpl, tpl), grupo, acceso, detalle, "Pendiente", ""])
    return out


def filas_servicios():
    f = [[inv.SERVICIO_RAIZ, "Servicio integral (cae si cae cualquier servicio)", float(inv.SLO_GLOBAL), "Pendiente", ""]]
    return f + [[k, n, float(inv.SLO_SERVICIO), "Pendiente", ""] for k, n in inv.SERVICIOS.items()]


# ------------------------------------------------------------------ hojas
def hoja_listas(wb):
    ws = wb.create_sheet("Listas")
    banner(ws, "Listas de valores", "Opciones de las listas desplegables. Agregue valores al final de cada columna si hace falta.", 9)
    listas = {
        "lst_estado": ("Estado de validación", ESTADOS),
        "lst_ambito": ("Ámbito", ["Urbano", "Rural"]),
        "lst_tipo_camara": ("Tipo de cámara", sorted({c["tipo"] for c in inv.CAMARAS}) + ["Domo PTZ", "Fija", "Térmica"]),
        "lst_zona": ("Zona", sorted({c["zona"] for c in inv.CAMARAS})),
        "lst_tipo_nucleo": ("Tipo de equipo del núcleo", sorted(set(TIPOS_NUCLEO.values()))),
        "lst_grupo": ("Grupo en Zabbix", sorted({g for _, _, _, g, _ in inv.CSC_CORE})),
        "lst_vms": ("Servidor de grabación", inv.VMS_REC),
        "lst_si_no": ("Sí / No", ["Sí", "No"]),
        "lst_rol": ("Rol del contacto", ["Operación de sala", "Supervisión de sala", "Soporte de redes", "Soporte de TI", "Dirección del CSC", "Proveedor"]),
    }
    for i, (nombre, (titulo, valores)) in enumerate(listas.items(), 1):
        c = ws.cell(row=FILA_ENC, column=i, value=titulo)
        c.font, c.fill = f_enc, r_enc
        ws.column_dimensions[c.column_letter].width = 30
        for r, v in enumerate(valores, FILA_INI):
            ws.cell(row=r, column=i, value=v).font = f_txt
        # el rango deja 40 filas libres para valores nuevos
        ref = f"Listas!${c.column_letter}${FILA_INI}:${c.column_letter}${FILA_INI + len(valores) + 39}"
        wb.defined_names[nombre] = DefinedName(nombre, attr_text=ref)
    # listas que salen de las propias hojas (un FDT o una central nueva aparece sola en los desplegables)
    for nombre, ref in {"lst_central": f"Sitios!$A${FILA_INI}:$A${FILA_FIN}", "lst_olt": f"Sitios!$E${FILA_INI}:$E${FILA_FIN}",
                        "lst_fdt": f"'Gabinetes FDT'!$A${FILA_INI}:$A${FILA_FIN}"}.items():
        wb.defined_names[nombre] = DefinedName(nombre, attr_text=ref)
    ws.sheet_state = "visible"
    return ws


def hojas_de_datos(wb):
    lat_msg = "Latitud en grados decimales (Ecuador: entre -5 y 2). Ejemplo: 0.344310"
    lon_msg = "Longitud en grados decimales (Ecuador: entre -92 y -75). Ejemplo: -78.124640"
    ws = tabla(wb, "Sitios", "Centrales (sitios)", "Centrales con OLT y router. Una fila por central.",
               [("Código", 10, True), ("Nombre", 46, True), ("Latitud", 12, True), ("Longitud", 12, True), ("OLT", 11, True),
                ("Router", 13, True), ("Rectificador", 14, False), ("Red de gestión", 16, False), ("Estado de validación", 20, True),
                ("Observaciones", 40, False)], filas_sitios(), {"Código": "Código corto de la central (CSC, SAI, CAR…). Lo usan Cámaras y Enlaces."})
    codigo_unico(ws)
    decimal(ws, "Latitud", -5, 2, lat_msg)
    decimal(ws, "Longitud", -92, -75, lon_msg)
    obligatorios(ws, ["Nombre", "Latitud", "Longitud", "OLT", "Router"])
    estados(ws)

    ws = tabla(wb, "Enlaces", "Enlaces del anillo y externos", "Enlaces IP/MPLS entre centrales y la interconexión con el ECU 911.",
               [("Código", 14, True), ("Central A", 12, True), ("Central B", 12, True), ("Nombre", 46, True), ("Capacidad (Gbps)", 14, True),
                ("Latencia típica (ms)", 14, False), ("Estado de validación", 20, True), ("Observaciones", 40, False)], filas_enlaces())
    codigo_unico(ws)
    lista(ws, "Central A", "lst_central", "Elija una central de la hoja Sitios.")
    decimal(ws, "Capacidad (Gbps)", 0.01, 1000, "Capacidad en Gbps, mayor que 0.")
    decimal(ws, "Latencia típica (ms)", 0, 1000, "Latencia en milisegundos.")
    obligatorios(ws, ["Central A", "Central B", "Nombre", "Capacidad (Gbps)"])
    estados(ws)

    ws = tabla(wb, "Gabinetes FDT", "Gabinetes de distribución (FDT)", "Gabinetes de fibra que alimentan los nodos de cámaras.",
               [("Código", 12, True), ("OLT", 11, True), ("Latitud", 12, True), ("Longitud", 12, True), ("Dirección o referencia", 40, False),
                ("Estado de validación", 20, True), ("Observaciones", 40, False)], filas_fdt())
    codigo_unico(ws)
    lista(ws, "OLT", "lst_olt", "Elija una OLT de la hoja Sitios.")
    decimal(ws, "Latitud", -5, 2, lat_msg)
    decimal(ws, "Longitud", -92, -75, lon_msg)
    obligatorios(ws, ["OLT", "Latitud", "Longitud"])
    estados(ws)

    ws = tabla(wb, "Cámaras", "Cámaras y nodos de videovigilancia", "Una fila por cámara, con su nodo (ONT y switch PoE) y su ruta de fibra.",
               [("Código", 12, True), ("Ámbito", 10, True), ("Zona", 24, True), ("Tipo", 22, True), ("Marca y modelo", 24, False),
                ("Central", 10, True), ("OLT", 10, True), ("FDT", 10, True), ("FAT", 12, True), ("ONT", 12, True), ("Switch PoE", 12, True),
                ("Servidor de grabación", 18, True), ("IP de gestión", 14, False), ("Latitud", 12, True), ("Longitud", 12, True),
                ("Pérdida óptica (dB)", 12, False), ("Margen óptico (dB)", 12, False), ("Estado de validación", 20, True), ("Observaciones", 40, False)],
               filas_camaras(), {"Pérdida óptica (dB)": "Pérdida del enlace de fibra hasta la ONT, en dB (diseño o medición OTDR).",
                                 "Marca y modelo": "Dato nuevo: no está en el laboratorio. Complételo con el equipo instalado."})
    codigo_unico(ws)
    lista(ws, "Ámbito", "lst_ambito", "Urbano o Rural.")
    lista(ws, "Zona", "lst_zona", "Elija una zona de la hoja Listas (puede agregar zonas nuevas allí).")
    lista(ws, "Tipo", "lst_tipo_camara", "Elija un tipo de la hoja Listas.")
    lista(ws, "Central", "lst_central", "Elija una central de la hoja Sitios.")
    lista(ws, "OLT", "lst_olt", "Elija una OLT de la hoja Sitios.")
    lista(ws, "FDT", "lst_fdt", "Elija un gabinete de la hoja Gabinetes FDT.")
    lista(ws, "Servidor de grabación", "lst_vms", "Elija un servidor de grabación.")
    decimal(ws, "Latitud", -5, 2, lat_msg)
    decimal(ws, "Longitud", -92, -75, lon_msg)
    decimal(ws, "Pérdida óptica (dB)", 0, 40, "Pérdida entre 0 y 40 dB.")
    decimal(ws, "Margen óptico (dB)", -10, 40, "Margen en dB.")
    obligatorios(ws, ["Ámbito", "Zona", "Tipo", "Central", "OLT", "FDT", "FAT", "ONT", "Switch PoE", "Servidor de grabación", "Latitud", "Longitud"])
    estados(ws)

    ws = tabla(wb, "Núcleo CSC", "Equipos del núcleo del CSC", "Red, seguridad, servidores, bases de datos, aplicaciones y energía del centro de datos.",
               [("Código", 18, True), ("Nombre", 44, True), ("Tipo", 22, True), ("Grupo en Zabbix", 30, True), ("IP o URL", 28, False),
                ("Detalle", 30, False), ("Estado de validación", 20, True), ("Observaciones", 40, False)], filas_nucleo(),
               {"Detalle": "Rol, capacidad u otros datos (ej.: rol: primaria; cap: 1000 Mbps)."})
    codigo_unico(ws)
    lista(ws, "Tipo", "lst_tipo_nucleo", "Elija un tipo de la hoja Listas.")
    lista(ws, "Grupo en Zabbix", "lst_grupo", "Elija un grupo de la hoja Listas.")
    obligatorios(ws, ["Nombre", "Tipo", "Grupo en Zabbix"])
    estados(ws)

    ws = tabla(wb, "Servicios", "Servicios y metas de SLA", "Servicios de negocio que mide el SLA. La meta es el porcentaje de disponibilidad comprometido.",
               [("Código", 30, True), ("Nombre", 50, True), ("Meta SLA (%)", 14, True), ("Estado de validación", 20, True), ("Observaciones", 40, False)],
               filas_servicios())
    codigo_unico(ws)
    decimal(ws, "Meta SLA (%)", 90, 100, "Porcentaje entre 90 y 100 (ej.: 99.97).")
    for r in range(FILA_INI, FILA_INI + len(filas_servicios())):
        ws.cell(row=r, column=3).number_format = "0.00"
    obligatorios(ws, ["Nombre", "Meta SLA (%)"])
    estados(ws)

    ws = tabla(wb, "Contactos", "Contactos para alarmas y reportes", "Personas que reciben avisos de Zabbix y reportes. Dato nuevo: complete con personas reales.",
               [("Código", 10, True), ("Rol", 22, True), ("Nombre", 28, True), ("Cargo", 24, False), ("Correo", 32, True), ("Teléfono", 16, False),
                ("Recibe alarmas", 14, True), ("Recibe reportes", 14, True), ("Estado de validación", 20, True), ("Observaciones", 40, False)],
               [["C-EJ", "Supervisión de sala", "Ejemplo: María Pérez", "Supervisora de turno", "maria.perez@ejemplo.ec", "+593 99 000 0000",
                 "Sí", "Sí", "Nuevo", "FILA DE EJEMPLO: reemplácela o bórrela"]])
    for c in ws[FILA_INI]:
        c.font = f_ej
    codigo_unico(ws)
    lista(ws, "Rol", "lst_rol", "Elija un rol de la hoja Listas.")
    lista(ws, "Recibe alarmas", "lst_si_no", "Sí o No.")
    lista(ws, "Recibe reportes", "lst_si_no", "Sí o No.")
    l = col(ws, "Correo")
    dv = DataValidation(type="custom", formula1=f'AND(ISNUMBER(FIND("@",{l}{FILA_INI})),ISNUMBER(FIND(".",{l}{FILA_INI})))', allow_blank=True,
                        showErrorMessage=True, errorTitle="Correo no válido", error="Escriba un correo completo, por ejemplo nombre@dominio.ec.")
    dv.add(rango(ws, "Correo"))
    ws.add_data_validation(dv)
    obligatorios(ws, ["Rol", "Nombre", "Correo", "Recibe alarmas", "Recibe reportes"])
    estados(ws)


HOJAS = ["Sitios", "Enlaces", "Gabinetes FDT", "Cámaras", "Núcleo CSC", "Servicios", "Contactos"]


def hoja_resumen(wb):
    ws = wb.create_sheet("Resumen", 1)
    banner(ws, "Avance de la validación", "Se calcula solo. Cuando todas las filas tengan estado distinto de Pendiente, la plantilla está lista para entregar.", 9)
    enc = ["Hoja", "Filas", "Pendiente", "Validado sin cambios", "Corregido", "Nuevo", "Dar de baja", "Avance", "Códigos repetidos"]
    anchos = [20, 10, 12, 18, 12, 10, 12, 12, 16]
    for i, (e, a) in enumerate(zip(enc, anchos), 1):
        c = ws.cell(row=FILA_ENC, column=i, value=e)
        c.font, c.fill, c.alignment = f_enc, r_enc, Alignment(wrap_text=True, vertical="center")
        ws.column_dimensions[c.column_letter].width = a
    for r, h in enumerate(HOJAS, FILA_INI):
        hs = wb[h]
        ref = f"'{h}'!"
        cod = f"{ref}$A${FILA_INI}:$A${FILA_FIN}"
        est = f"{ref}${col(hs, 'Estado de validación')}${FILA_INI}:${col(hs, 'Estado de validación')}${FILA_FIN}"
        ws.cell(row=r, column=1, value=h)
        ws.cell(row=r, column=2, value=f"=COUNTA({cod})")
        for i, e in enumerate(ESTADOS, 3):
            ws.cell(row=r, column=i, value=f'=COUNTIF({est},"{e}")')
        ws.cell(row=r, column=8, value=f"=IFERROR((B{r}-C{r})/B{r},0)").number_format = "0%"
        ws.cell(row=r, column=9, value=f'=SUMPRODUCT(({cod}<>"")*(COUNTIF({cod},{cod})>1))')
        for c in ws[r]:
            c.font, c.border = f_txt, borde
    t = FILA_INI + len(HOJAS)
    ws.cell(row=t, column=1, value="Total")
    for i in range(2, 8):
        l = ws.cell(row=t, column=i).column_letter
        ws.cell(row=t, column=i, value=f"=SUM({l}{FILA_INI}:{l}{t - 1})")
    ws.cell(row=t, column=8, value=f"=IFERROR((B{t}-C{t})/B{t},0)").number_format = "0%"
    ws.cell(row=t, column=9, value=f"=SUM(I{FILA_INI}:I{t - 1})")
    for c in ws[t]:
        c.font = Font(name=FUENTE, size=10, bold=True, color=TINTA)
    ws.cell(row=t + 2, column=1, value="¿Lista para entregar?").font = Font(name=FUENTE, size=11, bold=True, color=AZUL)
    ws.cell(row=t + 2, column=3, value=f'=IF(AND(C{t}=0,I{t}=0,B{t}>0),"Sí","No: quedan filas pendientes o códigos repetidos")').font = Font(name=FUENTE, size=11, bold=True)
    ws.conditional_formatting.add(f"H{FILA_INI}:H{t}", CellIsRule(operator="greaterThanOrEqual", formula=["1"],
                                                                  fill=PatternFill("solid", fgColor="D9F2E3"), font=Font(color="1E6B3C", bold=True)))
    ws.conditional_formatting.add(f"I{FILA_INI}:I{t}", CellIsRule(operator="greaterThan", formula=["0"],
                                                                  fill=PatternFill("solid", fgColor="F8C7C7"), font=Font(color="9C0006", bold=True)))


def hoja_instrucciones(wb):
    ws = wb.active
    ws.title = "Instrucciones"
    banner(ws, "Plantilla de datos reales · CSC Ibarra", "OSC Top Solutions Group · Plan integral de monitoreo · versión 1 · diciembre 2026", 6)
    ws.column_dimensions["A"].width = 4
    ws.column_dimensions["B"].width = 26
    ws.column_dimensions["C"].width = 90
    texto = [
        ("h", "Para qué sirve"),
        ("p", "Esta plantilla trae los datos con los que trabaja el laboratorio de monitoreo (diseño FibraPlan y equipos de ejemplo del CSC). "
              "Su tarea es revisarlos, corregirlos con los datos reales y entregar el archivo validado. Con él se configurará la plataforma definitiva."),
        ("h", "Pasos"),
        ("n", "1", "Revise cada hoja en este orden: Sitios, Gabinetes FDT, Enlaces, Cámaras, Núcleo CSC, Servicios y Contactos (las demás dependen de Sitios y Gabinetes FDT)."),
        ("n", "2", "Corrija los valores directamente en las celdas amarillas. Use las listas desplegables cuando aparezcan."),
        ("n", "3", "En cada fila elija el Estado de validación: «Validado sin cambios», «Corregido», «Nuevo» (fila agregada) o «Dar de baja» (el equipo no existe). No borre filas: márquelas «Dar de baja»."),
        ("n", "4", "Para agregar un equipo, escriba en la primera fila amarilla vacía al final de la hoja y márquelo «Nuevo»."),
        ("n", "5", "Explique en Observaciones cualquier corrección que no sea evidente (por ejemplo, «coordenada medida en sitio» o «cámara reubicada»)."),
        ("n", "6", "Revise la hoja Resumen: debe decir «Sí» en «¿Lista para entregar?» (sin filas pendientes y sin códigos repetidos)."),
        ("n", "7", "Complete la sección de aprobación de abajo y envíe el archivo a OSC."),
        ("h", "Cómo leer la plantilla"),
        ("l", "Celda amarilla", "Dato para revisar, corregir o completar."),
        ("l", "Encabezado con *", "Dato obligatorio. Si la fila tiene código y el dato falta, la celda se pinta de rojo claro."),
        ("l", "Código en rojo", "Código repetido en la hoja: cada código debe ser único."),
        ("l", "Lista desplegable", "Valores permitidos. Para agregar una opción (por ejemplo una zona nueva), escríbala al final de su columna en la hoja Listas."),
        ("l", "Coordenadas", "Grados decimales, con punto y signo: latitud 0.344310, longitud -78.124640. Se rechazan valores fuera de Ecuador."),
        ("l", "Fila gris en Contactos", "Ejemplo del formato esperado: reemplácela con un contacto real o bórrela."),
        ("h", "Cuidado con la información"),
        ("p", "Las ubicaciones de las cámaras y los datos de contacto son información sensible. Comparta este archivo solo con el equipo del proyecto y por canales internos."),
        ("h", "Aprobación"),
        ("f", "Revisado por", ""), ("f", "Cargo e institución", ""), ("f", "Fecha de entrega", ""), ("f", "Firma", ""),
    ]
    r = 5
    for item in texto:
        if item[0] == "h":
            r += 1
            ws.cell(row=r, column=2, value=item[1]).font = Font(name=FUENTE, size=12, bold=True, color=AZUL)
        elif item[0] == "p":
            c = ws.cell(row=r, column=2, value=item[1])
            ws.merge_cells(start_row=r, start_column=2, end_row=r, end_column=3)
            c.font, c.alignment = f_txt, envolver
            ws.row_dimensions[r].height = 30
        elif item[0] == "n":
            b = ws.cell(row=r, column=2, value=f"Paso {item[1]}")
            b.font, b.alignment = Font(name=FUENTE, size=10, bold=True, color=MAGENTA), Alignment(vertical="top")
            c = ws.cell(row=r, column=3, value=item[2])
            c.font, c.alignment = f_txt, envolver
            ws.row_dimensions[r].height = 28 if len(item[2]) > 100 else 16
        elif item[0] == "l":
            b = ws.cell(row=r, column=2, value=item[1])
            b.font, b.alignment = Font(name=FUENTE, size=10, bold=True, color=TINTA), Alignment(vertical="top")
            if item[1] == "Celda amarilla":
                b.fill = r_editar
            c = ws.cell(row=r, column=3, value=item[2])
            c.font, c.alignment = f_txt, envolver
        elif item[0] == "f":
            ws.cell(row=r, column=2, value=item[1]).font = Font(name=FUENTE, size=10, bold=True, color=TINTA)
            c = ws.cell(row=r, column=3)
            c.fill, c.border = r_editar, Border(bottom=Side(style="thin", color=AZUL))
            ws.row_dimensions[r].height = 22
        r += 1
    ws.sheet_view.showGridLines = False


def main():
    wb = Workbook()
    hoja_instrucciones(wb)
    hojas_de_datos(wb)
    hoja_resumen(wb)
    hoja_listas(wb)
    wb.calculation.fullCalcOnLoad = True          # Excel recalcula el Resumen al abrir
    wb.save(SALIDA)
    print("guardado", SALIDA, [ws.title for ws in wb.worksheets])


if __name__ == "__main__":
    main()
