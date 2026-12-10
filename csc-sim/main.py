"""Punto de entrada del contenedor.

1. Si Zabbix aún no tiene la historia del CSC (y HISTORICO_AUTO=1), carga 60 días de datos sintéticos.
2. Si ya la tiene, solo verifica/actualiza la configuración.
3. Arranca la simulación en vivo.
"""
import os
import sys
import time

import historico
import provision
import simulate
from zbx import API, ZabbixError


def log(*a):
    print("[main]", *a, flush=True)


def tiene_historia(api):
    """True si CSC-KPI tiene datos de hace más de 30 días."""
    h = api.call("host.get", {"filter": {"host": ["CSC-KPI"]}, "output": ["hostid"]})
    if not h:
        return False
    items = api.call("item.get", {"hostids": [h[0]["hostid"]], "search": {"key_": "csc.kpi.avail"}, "output": ["itemid"]})
    if not items:
        return False
    viejo = int(time.time()) - 30 * 86400
    tr = api.call("trend.get", {"itemids": [items[0]["itemid"]], "time_till": viejo, "limit": 1, "output": ["clock"]})
    return bool(tr)


def asegurar_clave_admin(log=print):
    """Instalación nueva: Zabbix arranca con Admin/zabbix. Si ZBX_PASSWORD es otra y la inicial todavía sirve,
    se cambia a ZBX_PASSWORD (así ninguna instalación queda con la contraseña de fábrica)."""
    nueva = os.environ.get("ZBX_PASSWORD", "zabbix")
    inicial = os.environ.get("ZBX_CLAVE_INICIAL", "zabbix")
    if nueva == inicial:
        return False
    url, usuario = os.environ.get("ZBX_URL"), os.environ.get("ZBX_USER", "Admin")
    try:
        API(url, usuario, nueva).wait_ready(log=log)
        return False                                  # ya tiene la contraseña definitiva
    except ZabbixError:
        pass
    api = API(url, usuario, inicial)
    api.wait_ready(log=log)                           # si tampoco sirve la inicial, falla con un error claro
    uid = api.call("user.get", {"filter": {"username": [usuario]}, "output": ["userid"]})[0]["userid"]
    api.call("user.update", {"userid": uid, "current_passwd": inicial, "passwd": nueva})
    log(f"contraseña inicial de {usuario} reemplazada por la de ZBX_PASSWORD")
    return True


def main():
    asegurar_clave_admin(log)
    api = API(os.environ.get("ZBX_URL"), os.environ.get("ZBX_USER", "Admin"), os.environ.get("ZBX_PASSWORD", "zabbix"))
    for intento in range(1, 6):
        try:
            log("Zabbix API", api.wait_ready(log=log))
            if os.environ.get("HISTORICO_AUTO", "0") == "1" and not tiene_historia(api):
                log("no hay historia del CSC: se cargan 60 días de datos sintéticos (20–40 min)…")
                historico.ejecutar(int(os.environ.get("HISTORICO_DIAS", "60")))
            elif os.environ.get("SKIP_PROVISION", "0") != "1":
                provision.main_args([])
            break
        except SystemExit:
            raise
        except Exception as e:
            log(f"preparación falló (intento {intento}/5): {e}")
            if intento == 5:
                sys.exit(1)
            time.sleep(20)
    espera = int(os.environ.get("ESPERA_CACHE", "40"))
    log(f"esperando {espera}s a que Zabbix y los proxies carguen la configuración…")
    time.sleep(espera)
    simulate.run(os.environ.get("ZBX_SERVER", "zabbix-server"), int(os.environ.get("ZBX_PORT", "10051")))


if __name__ == "__main__":
    main()
