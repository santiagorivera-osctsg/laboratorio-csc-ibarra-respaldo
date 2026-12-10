"""Modelo de las aplicaciones del CSC que comparten el generador en vivo (apm.py) y la carga histórica (historia_lab.py).
Sin dependencias: lo usa también la imagen del simulador, que no tiene OpenTelemetry."""

# servicio → host de Zabbix cuyos problemas lo afectan
SERVICIOS = {
    "portal-ciudadano": "APP-PORTAL", "api-gateway": "APP-API", "cad-despacho": "APP-CAD",
    "bd-incidentes": "DB-INCIDENTES-01", "notificaciones": "APP-NOTIF", "vms-gestion": "SRV-VMS-MGMT",
    "vms-grabacion": "SRV-VMS-REC-01", "lpr-analitica": "SRV-LPR-01", "bd-placas": "DB-LPR-01",
    "integracion-ecu911": "SIS-ECU911-IBARRA",
}

# operación → (peso, árbol de tramos). Cada tramo: (servicio, nombre, ms base, tipo, hijos)
OPERACIONES = {
    "alerta_ciudadana": (2, ("portal-ciudadano", "POST /api/alertas", 40, "Server", [
        ("api-gateway", "POST /alertas", 15, "Server", [
            ("cad-despacho", "crear incidente", 60, "Server", [
                ("bd-incidentes", "INSERT incidentes", 12, "Client", []),
                ("notificaciones", "enviar SMS a la unidad", 120, "Server", [])])])])),
    "consulta_operador": (5, ("cad-despacho", "GET /incidentes/activos", 30, "Server", [
        ("bd-incidentes", "SELECT incidentes abiertos", 18, "Client", [])])),
    "ver_camara": (6, ("vms-gestion", "GET /camaras/{id}/video", 25, "Server", [
        ("vms-grabacion", "abrir flujo RTSP", 90, "Client", [])])),
    "lectura_placa": (4, ("lpr-analitica", "procesar placa", 70, "Server", [
        ("bd-placas", "SELECT lista de alertas", 8, "Client", [])])),
    "sincronizar_ecu911": (1, ("cad-despacho", "sincronizar con ECU 911", 20, "Server", [
        ("integracion-ecu911", "POST /eventos", 150, "Client", [])])),
}


def salud(problemas):
    """problemas: lista de severidades abiertas en el host → (factor de lentitud, probabilidad de error)."""
    if any(s >= 4 for s in problemas):
        return 6.0, 0.6
    if any(s in (2, 3) for s in problemas):
        return 3.0, 0.08
    return 1.0, 0.005


def recurso(servicio):
    return {"service.name": servicio, "service.namespace": "csc-ibarra", "deployment.environment": "laboratorio",
            "host.name": SERVICIOS[servicio], "service.version": "2026.12"}
