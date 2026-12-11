"""Catálogo de la mesa de servicio sintética del CSC Ibarra en GLPI: grupos, técnicos, solicitantes, categorías, SLA,
tipos de alarma y textos. Todo es ficticio; lo usa glpi_historia.py."""

MARCA = "HIST-"            # externalid de los tickets sintéticos: así se reconocen y se reemplazan al repetir la carga

GRUPOS = {
    "N1": "Mesa de servicio CSC (N1)",
    "CAMPO_U": "Soporte de campo · Urbano",
    "CAMPO_R": "Soporte de campo · Rural",
    "RED": "Red y transporte (N2)",
    "PLAT": "Plataforma y centro de datos (N2)",
    "APPS": "Aplicaciones (N3)",
    "TERC": "Coordinación con terceros",
}

# login, nombre, apellido, grupo (personas ficticias, sin contraseña: no pueden iniciar sesión)
TECNICOS = [
    ("ana.chamorro", "Ana", "Chamorro", "N1"), ("luis.benalcazar", "Luis", "Benalcázar", "N1"),
    ("diana.pozo", "Diana", "Pozo", "N1"), ("jorge.yepez", "Jorge", "Yépez", "CAMPO_U"),
    ("marco.tito", "Marco", "Tito", "CAMPO_U"), ("paul.cadena", "Paúl", "Cadena", "CAMPO_R"),
    ("rosa.imbaquingo", "Rosa", "Imbaquingo", "CAMPO_R"), ("carlos.andrade", "Carlos", "Andrade", "RED"),
    ("veronica.lara", "Verónica", "Lara", "RED"), ("fernando.ruiz", "Fernando", "Ruiz", "PLAT"),
    ("gabriela.mora", "Gabriela", "Mora", "PLAT"), ("santiago.pazmino", "Santiago", "Pazmiño", "APPS"),
    ("elena.guerrero", "Elena", "Guerrero", "TERC"),
]

# login, nombre, apellido, título (quién pide en la mesa de servicio)
SOLICITANTES = [
    ("op.turno.a", "Operación", "Turno A", "Supervisión de operadores CSC"),
    ("op.turno.b", "Operación", "Turno B", "Supervisión de operadores CSC"),
    ("op.turno.c", "Operación", "Turno C", "Supervisión de operadores CSC"),
    ("policia.upc", "Policía", "Enlace UPC Ibarra", "Enlace policial en el CSC"),
    ("fiscalia.flagrancia", "Fiscalía", "Unidad de Flagrancia", "Requerimientos de video"),
    ("transito.ibarra", "Dirección de Tránsito", "Municipal", "Movilidad y control vial"),
    ("ecu911.enlace", "ECU 911", "Enlace Imbabura", "Coordinación de emergencias"),
    ("coordinacion.csc", "Coordinación", "CSC Ibarra", "Coordinación del centro"),
]

CALENDARIO = "CSC Ibarra · 24×7"
SLM = "CSC Ibarra · Mesa de servicio"
# prioridad GLPI → (nombre, minutos para tomar el caso, horas para resolverlo)
NIVELES = {5: ("Muy alta", 15, 4), 4: ("Alta", 30, 8), 3: ("Media", 60, 24), 2: ("Baja", 240, 72)}

TERCEROS = "Eventos de terceros (fuera del SLA)"
CAT_TERCERO_OLT = f"{TERCEROS} > OLT y fibra troncal del cliente"
CAT_TERCERO_ENERGIA = f"{TERCEROS} > Energía pública"

TIPOS_SOLUCION = ["Reparación en sitio", "Reinicio o ajuste remoto", "Recuperación sin intervención",
                  "Escalado y resuelto por el tercero", "Reemplazo de equipo", "Solicitud atendida"]
CATEGORIAS_TAREA = ["Diagnóstico remoto", "Visita en sitio", "Coordinación con tercero", "Exportación de video",
                    "Configuración", "Mantenimiento preventivo"]
TIPO_SOLICITUD_ZABBIX = "Monitoreo Zabbix"

# tipo de la agenda de historico.py → título, categoría, prioridad, grupo, tipo de solución, solución, tarea
ALARMAS = {
    "camara_caida": ("Cámara sin conexión", "Videovigilancia > Cámara sin conexión", 4, "CAMPO", 0,
                     "Se revisó el nodo: {causa}. La cámara volvió a transmitir y grabar.", "Visita en sitio"),
    "camara_sin_video": ("Flujo de video RTSP caído", "Videovigilancia > Sin video (flujo RTSP)", 3, "N1", 1,
                         "Se reinició el flujo desde el VMS; el video volvió con la calidad normal.", "Diagnóstico remoto"),
    "camara_sin_grabar": ("Cámara no está grabando", "Videovigilancia > Cámara sin grabación", 4, "PLAT", 1,
                          "Se reasignó la grabación en el VMS y se verificó la línea de tiempo.", "Configuración"),
    "falla_switch_nodo": ("Switch del nodo sin respuesta", "Red de acceso GPON > Switch PoE del nodo", 4, "CAMPO", 0,
                          "Se reinició el switch PoE del nodo y se ajustó la conexión de energía.", "Visita en sitio"),
    "degradacion_optica": ("Potencia óptica degradada", "Red de acceso GPON > Degradación óptica", 3, "RED", 0,
                           "Se limpiaron conectores y se rehízo un empalme; la potencia volvió al rango.", "Visita en sitio"),
    "corte_fat": ("Corte de fibra en la caja FAT", "Red de acceso GPON > Corte de fibra en FAT", 4, "RED", 0,
                  "Se fusionó la fibra de la caja FAT y se midió la potencia en las ONT afectadas.", "Visita en sitio"),
    "db_lenta": ("Base de datos lenta", "Plataforma > Bases de datos", 3, "PLAT", 1,
                 "Se identificó una consulta pesada y se ajustó su índice.", "Diagnóstico remoto"),
    "db_caida": ("Base de datos caída", "Plataforma > Bases de datos", 5, "PLAT", 1,
                 "Se reinició el servicio de base de datos y se verificó la integridad.", "Diagnóstico remoto"),
    "replica_atrasada": ("Réplica de base de datos atrasada", "Plataforma > Bases de datos", 3, "PLAT", 2,
                         "La réplica se puso al día al terminar el respaldo nocturno.", "Diagnóstico remoto"),
    "app_lenta": ("Aplicación lenta", "Aplicaciones > Rendimiento", 3, "APPS", 1,
                  "Se liberaron conexiones del servidor de aplicaciones; los tiempos volvieron a lo normal.",
                  "Diagnóstico remoto"),
    "app_caida": ("Aplicación caída", "Aplicaciones > Disponibilidad", 5, "APPS", 1,
                  "Se reinició la aplicación y se confirmó el servicio con los operadores.", "Diagnóstico remoto"),
    "servidor_vms_caido": ("Servidor de grabación sin respuesta", "Plataforma > Servidores de video", 5, "PLAT", 1,
                           "Reinicio no planificado del servidor; se verificó que las cámaras volvieran a grabar.",
                           "Diagnóstico remoto"),
    "falla_disco": ("Disco degradado en el almacenamiento", "Plataforma > Almacenamiento", 4, "PLAT", 4,
                    "Se reemplazó el disco y terminó la reconstrucción del arreglo.", "Visita en sitio"),
    "caida_isp": ("Sin acceso a Internet (ISP)", "Transporte IP/MPLS > Internet (ISP)", 4, "RED", 3,
                  "El proveedor de Internet restableció el servicio; se verificó la VPN con el ECU 911.",
                  "Coordinación con tercero"),
    "corte_enlace": ("Enlace del anillo caído", "Transporte IP/MPLS > Enlace del anillo", 5, "RED", 0,
                     "Se reparó el cable aéreo y el anillo volvió a cerrar.", "Visita en sitio"),
    "ataque_firewall": ("Pico de conexiones bloqueadas en el firewall", "Seguridad > Firewall perimetral", 4, "RED", 1,
                        "Se bloqueó el origen del escaneo y se revisaron las reglas.", "Configuración"),
    "puerta_abierta": ("Puerta del centro de datos abierta", "Centro de datos > Acceso físico", 3, "N1", 2,
                       "Ingreso de personal autorizado; se cerró la puerta y se registró en la bitácora.",
                       "Diagnóstico remoto"),
    "temperatura_alta": ("Temperatura alta en el centro de datos", "Centro de datos > Climatización", 4, "PLAT", 0,
                         "Se limpió el filtro del aire acondicionado y la temperatura bajó al rango.", "Visita en sitio"),
    # terceros: se gestionan, pero quedan fuera del SLA (sin SLA en GLPI)
    "corte_fdt": ("Posible corte de fibra en el gabinete FDT", CAT_TERCERO_OLT, 5, "TERC", 3,
                  "El cliente reparó la fibra troncal; las cámaras de la zona volvieron.", "Coordinación con tercero"),
    "caida_olt": ("OLT sin respuesta", CAT_TERCERO_OLT, 5, "TERC", 3,
                  "El cliente reinició la OLT; se verificó que las ONT volvieran a registrarse.",
                  "Coordinación con tercero"),
    "falla_energia": ("Corte de energía pública", CAT_TERCERO_ENERGIA, 4, "TERC", 3,
                      "La distribuidora restableció la energía; se verificó la carga de las baterías.",
                      "Coordinación con tercero"),
}
CAUSAS_CAMARA = ["conector RJ45 suelto en la caja del nodo", "fuente de la cámara reemplazada",
                 "breaker del poste disparado", "cable dañado por trabajos en la vía", "cámara reiniciada en sitio"]
TERCERO_ESCALADO = {
    "corte_fdt": "Escalado al operador de la red GPON del cliente (fibra troncal).",
    "caida_olt": "Escalado al operador de la red GPON del cliente (OLT).",
    "falla_energia": "Reportado a la distribuidora eléctrica; las baterías sostienen la central mientras dure el corte.",
}

# Solicitudes de la mesa: título, categoría, prioridad, grupo, solicitantes, horas para resolver (min, max), por día
SOLICITUDES = [
    ("Exportación de video para investigación", "Solicitudes > Exportación de video", 3, "N1",
     ["fiscalia.flagrancia", "policia.upc", "transito.ibarra"], (1, 26), 1.6),
    ("Alta o baja de usuario del VMS", "Solicitudes > Accesos y usuarios", 3, "PLAT",
     ["coordinacion.csc", "op.turno.a", "op.turno.b"], (1, 8), 0.35),
    ("Falla en el puesto de operador", "Solicitudes > Puesto de operador", 3, "N1",
     ["op.turno.a", "op.turno.b", "op.turno.c"], (0.5, 6), 0.4),
    ("Ajuste de vista en el videowall", "Solicitudes > Videowall y consolas", 3, "N1",
     ["op.turno.a", "op.turno.b", "op.turno.c", "ecu911.enlace"], (0.5, 4), 0.25),
    ("Reubicación de preset de cámara PTZ", "Solicitudes > Configuración de cámaras", 2, "CAMPO",
     ["policia.upc", "transito.ibarra", "coordinacion.csc"], (4, 60), 0.2),
]
DETALLE_SOLICITUD = {
    "Exportación de video para investigación": "Oficio de requerimiento de video de {cam} entre las {h1} y las {h2} "
                                               "del {fecha}, con cadena de custodia.",
    "Alta o baja de usuario del VMS": "Solicito {accion} del usuario de un operador del {turno} en el VMS.",
    "Falla en el puesto de operador": "El puesto {puesto} {falla}.",
    "Ajuste de vista en el videowall": "Agregar al videowall la vista de {cam} por un operativo en la zona.",
    "Reubicación de preset de cámara PTZ": "Mover el preset de {cam} para cubrir mejor la intersección.",
}
DETALLE_MANTENIMIENTO = "Limpieza de domos, revisión de PoE y ajuste de conectores en los nodos de la zona {zona}."
FALLAS_PUESTO = ["no muestra la segunda pantalla", "tiene el joystick sin respuesta", "pierde la sesión del VMS",
                 "no reproduce audio de la radio"]
MANTENIMIENTO = ("Mantenimiento preventivo de nodos · {zona}", "Solicitudes > Mantenimiento preventivo", 2, "CAMPO")

PROBLEMAS = [
    ("Cortes recurrentes de fibra en cajas FAT", "corte_fat", 6,
     "Varias cajas FAT con cortes por trabajos de terceros en la vía.",
     "Cajas sin protección mecánica en tramos con obra civil frecuente."),
    ("Degradación óptica recurrente en la red de acceso", "degradacion_optica", 2,
     "Potencia óptica bajo el umbral en varias ONT de forma intermitente.",
     "Conectores contaminados y empalmes envejecidos; se planifica limpieza por zonas."),
    ("Flujos RTSP que se caen sin perder la conexión", "camara_sin_video", 2,
     "Cámaras en línea pero sin video en el VMS.",
     "Firmware de algunos modelos con fuga de sesiones RTSP; en análisis con el fabricante."),
    ("Disco degradado en el almacenamiento de video", "falla_disco", 6,
     "El arreglo del STG-NAS-01 entró en modo degradado.", "Disco con sectores defectuosos; reemplazado."),
    ("Vandalismo en el cable aéreo del enlace E02", "corte_enlace", 6,
     "Corte del enlace E02 del anillo IP/MPLS.", "Cable aéreo cortado en un tramo expuesto."),
]
# estados de GLPI: problemas 2 asignado, 6 cerrado; cambios 6 cerrado, 7 aceptado (planificado)
CAMBIOS = [
    ("Actualización del sistema de despacho (CAD)", "mantenimiento", 6,
     "Actualización de versión del CAD en ventana nocturna, excluida del SLA."),
    ("Reemplazo de disco en STG-NAS-01", "falla_disco", 6, "Cambio de disco y reconstrucción del arreglo RAID."),
    ("Protección mecánica del cable aéreo E02", "corte_enlace", 7,
     "Instalar ducto metálico en el tramo expuesto del enlace E02."),
]

CONOCIMIENTO = [
    ("Cámara sin conexión: diagnóstico en tres pasos",
     "<p>1. Revisar en Zabbix si cayó también el switch PoE o la ONT del nodo (la causa raíz suele estar más arriba).</p>"
     "<p>2. Si solo cae la cámara, reiniciar el puerto PoE desde el switch.</p>"
     "<p>3. Si no vuelve, enviar al equipo de campo con el código del nodo.</p>"),
    ("Corte de fibra en un gabinete FDT: escalar al cliente",
     "<p>La OLT, la fibra troncal y los gabinetes FDT son del cliente. El ticket va a la categoría «Eventos de terceros» "
     "y no cuenta para el SLA.</p><p>Registrar el número de caso del cliente en un seguimiento.</p>"),
    ("Exportación de video para Fiscalía o Policía",
     "<p>Verificar el oficio, exportar desde el VMS con marca de agua y huella SHA-256, y registrar la cadena de custodia."
     "</p>"),
    ("Corte de energía pública: qué revisar",
     "<p>Revisar la autonomía de las baterías en Zabbix (rectificadores de cada central y UPS del centro de datos).</p>"
     "<p>Si las baterías llegan a nivel crítico, avisar a la coordinación: la caída se registra como evento de "
     "terceros.</p>"),
    ("Quién atiende cada categoría",
     "<p>N1: alarmas y solicitudes de operadores. Campo: cámaras y nodos. Red: GPON y anillo. Plataforma: servidores, "
     "bases de datos y centro de datos. Aplicaciones: CAD, GIS, portal y notificaciones. Terceros: red del cliente y "
     "energía pública.</p>"),
]

PROVEEDORES = [
    ("Operador de la red GPON del cliente", "OLT, fibra troncal y gabinetes FDT"),
    ("Distribuidora eléctrica regional", "Energía pública"),
    ("Proveedor de Internet", "Acceso a Internet del CSC"),
    ("Servicio técnico de cámaras", "Garantía y repuestos de cámaras"),
    ("Servicio técnico de energía", "Mantenimiento de UPS, rectificadores y generador"),
]
CONTRATOS = [
    ("Soporte y repuestos de cámaras", "Servicio técnico de cámaras", 24),
    ("Acceso a Internet dedicado", "Proveedor de Internet", 12),
    ("Mantenimiento de UPS y generador", "Servicio técnico de energía", 12),
]
