"""Mesa de ayuda: conecta Zabbix con GLPI usando la integración oficial de Zabbix 8 (tipo de medio «GLPI»).

    lab/glpi.sh     (lo ejecuta dentro de csc-sim con los tokens de .env)

· Cada alarma grave (alta o crítica) de los equipos del CSC abre un ticket en GLPI; las actualizaciones se agregan como
  seguimientos y, cuando Zabbix confirma la recuperación, el ticket queda resuelto. Nadie lo cierra a mano.
· Solo la causa raíz: Zabbix no genera problemas de los triggers que dependen de otro activo. CSC-KPI no abre tickets.
· Usa la API clásica de GLPI (app token + user token), que la imagen oficial trae lista; la v2 exige un cliente OAuth.
"""
import os
import secrets

from etapa5 import PREFIJO, _uno, grupos_csc, guardar, mensaje
from zbx import API

SEVERIDAD_MIN = 4                     # 4 = alta, 5 = crítica: lo mismo que registra la bitácora
# El ticket se abre en el paso 2 (un minuto después). Zabbix no ejecuta un paso mientras el trigger depende de otro
# que está en problema: así, si la cámara y el puerto PoE caen en el mismo ciclo, solo la causa raíz abre ticket.
ESPERA = "1m"
URL_GLPI = os.environ.get("GLPI_URL", "http://glpi")
URL_ZABBIX = os.environ.get("ZABBIX_URL_PUBLICA", "http://localhost:8080")      # enlace del ticket a la alarma
URL_GLPI_PUBLICA = os.environ.get("GLPI_URL_PUBLICA", "http://localhost:8092")   # enlace de la alarma al ticket
GRUPO = PREFIJO + "Mesa de ayuda GLPI"
USUARIO = "mesa-glpi"
ACCION = PREFIJO + "Alarmas graves: tickets en GLPI"


def log(*a):
    print("[glpi]", *a, flush=True)


def parametros_glpi(actuales, url, app_token, user_token):
    """Parámetros del tipo de medio con la URL y los tokens del laboratorio. Devuelve una lista nueva."""
    nuevos = {"glpi_url": url, "glpi_legacy_api": "true", "glpi_app_token": app_token, "glpi_user_token": user_token}
    return [{"name": p["name"], "value": nuevos.get(p["name"], p["value"])} for p in actuales]


APERTURA = {"default_msg": 0, "subject": "Alarma grave: {EVENT.NAME}",       # el nombre de la severidad en Zabbix está en inglés
            "message": "Inicio: {EVENT.DATE} {EVENT.TIME}\nEquipo: {HOST.NAME}\nCódigo: {HOST.HOST}\nAlarma: {EVENT.NAME}\n"
                       "Severidad: {EVENT.SEVERITY}\nDato: {EVENT.OPDATA}\nEvento de Zabbix: {EVENT.ID}"}
CIERRE = {"default_msg": 0, "subject": "Resuelta en {EVENT.DURATION}: {EVENT.NAME}",
          "message": "Zabbix confirmó la recuperación el {EVENT.RECOVERY.DATE} a las {EVENT.RECOVERY.TIME} "
                     "(duración {EVENT.DURATION}).\nEquipo: {HOST.NAME}\nAlarma: {EVENT.NAME}"}
ACTUALIZACION = {"default_msg": 0, "subject": "Actualizada: {EVENT.NAME}",
                 "message": "{USER.FULLNAME} {EVENT.UPDATE.ACTION} la alarma el {EVENT.UPDATE.DATE} a las {EVENT.UPDATE.TIME}.\n"
                            "{EVENT.UPDATE.MESSAGE}\nEstado: {EVENT.STATUS} · Severidad: {EVENT.SEVERITY}"}


def accion_glpi(mediatypeid, usrgrpid, grupos, kpi_hostid):
    condiciones = [{"conditiontype": 0, "operator": 0, "value": g} for g in grupos]
    condiciones += [{"conditiontype": 4, "operator": 5, "value": str(SEVERIDAD_MIN)},
                    {"conditiontype": 16, "operator": 11}]                  # no suprimido (mantenimiento)
    if kpi_hostid:
        condiciones.append({"conditiontype": 1, "operator": 1, "value": kpi_hostid})
    return {"eventsource": 0, "status": 0, "esc_period": ESPERA,
            "filter": {"evaltype": 0, "conditions": condiciones},
            "operations": [{**mensaje(mediatypeid, usrgrpid, desde=2, hasta=2),
                            "opmessage": {**APERTURA, "mediatypeid": mediatypeid}}],
            "recovery_operations": [{"operationtype": 11, "opmessage": CIERRE}],
            "update_operations": [{"operationtype": 12, "opmessage": ACTUALIZACION}]}


def tipo_de_medio(api, app_token, user_token):
    m = _uno(api, "mediatype.get", {"name": ["GLPI"]}, ["mediatypeid", "parameters"])
    if not m:
        raise SystemExit("Zabbix no tiene el tipo de medio «GLPI» (viene con Zabbix 7.4 o posterior)")
    api.call("mediatype.update", {"mediatypeid": m["mediatypeid"], "status": 0,
                                  "event_menu_url": URL_GLPI_PUBLICA + "/front/ticket.form.php?id={EVENT.TAGS.__zbx_glpi_problem_id}",
                                  "event_menu_name": "GLPI: ticket {EVENT.TAGS.__zbx_glpi_problem_id}",
                                  "parameters": parametros_glpi(m["parameters"], URL_GLPI, app_token, user_token)})
    return m["mediatypeid"]


def macro_global(api, macro, valor):
    actual = api.call("usermacro.get", {"globalmacro": True, "filter": {"macro": macro}, "output": ["globalmacroid"]})
    if actual:
        api.call("usermacro.updateglobal", {"globalmacroid": actual[0]["globalmacroid"], "value": valor})
    else:
        api.call("usermacro.createglobal", {"macro": macro, "value": valor})


def destinatario(api, mediatypeid, grupos):
    """Grupo y usuario sin acceso a la web: Zabbix solo los usa para enviar las alarmas a GLPI."""
    usrgrpid = guardar(api, "usergroup", "usrgrpid", GRUPO,
                       {"gui_access": 3, "hostgroup_rights": [{"id": g, "permission": 2} for g in grupos]})
    datos = {"name": "Mesa de ayuda", "surname": "GLPI", "usrgrps": [{"usrgrpid": usrgrpid}],
             "roleid": _uno(api, "role.get", {"name": ["User role"]}, ["roleid"])["roleid"],
             "medias": [{"mediatypeid": mediatypeid, "sendto": "GLPI", "severity": 63, "period": "1-7,00:00-24:00"}]}
    actual = _uno(api, "user.get", {"username": [USUARIO]}, ["userid"])
    if actual:
        api.call("user.update", {"userid": actual["userid"], **datos})
    else:
        api.call("user.create", {"username": USUARIO, "passwd": secrets.token_urlsafe(24), **datos})   # nunca inicia sesión
        log("usuario creado:", USUARIO)
    return usrgrpid


def configurar(api, app_token, user_token):
    grupos = grupos_csc(api)
    mediatypeid = tipo_de_medio(api, app_token, user_token)
    macro_global(api, "{$ZABBIX.URL}", URL_ZABBIX)
    if URL_GLPI.startswith("http://"):        # GLPI va por HTTP dentro de la red interna; solo afecta a esta integración
        macro_global(api, '{$HTTP.TLS.VERIFY:"GLPI"}', "none")
    usrgrpid = destinatario(api, mediatypeid, grupos)
    kpi = _uno(api, "host.get", {"host": ["CSC-KPI"]}, ["hostid"])
    guardar(api, "action", "actionid", ACCION, accion_glpi(mediatypeid, usrgrpid, grupos, kpi and kpi["hostid"]))
    log(f"GLPI conectado: alarmas altas y críticas de {len(grupos)} grupos abren tickets en {URL_GLPI}")


def main():
    faltan = [v for v in ("GLPI_APP_TOKEN", "GLPI_USER_TOKEN") if not os.environ.get(v)]
    if faltan:
        raise SystemExit("faltan " + ", ".join(faltan) + " (los crea lab/glpi.sh en .env)")
    api = API(os.environ["ZBX_URL"], os.environ.get("ZBX_USER", "Admin"), os.environ["ZBX_PASSWORD"])
    api.login()
    configurar(api, os.environ["GLPI_APP_TOKEN"], os.environ["GLPI_USER_TOKEN"])


if __name__ == "__main__":
    main()
