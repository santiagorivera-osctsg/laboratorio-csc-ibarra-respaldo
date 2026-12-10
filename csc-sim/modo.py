"""Mantenimiento de Zabbix que acompaña al modo liviano: los equipos cuyos servicios se apagan (video, analítica,
monitoreo web) quedan en mantenimiento sin recolección, para que no disparen alarmas falsas.

    python modo.py liviano | completo
"""
import os
import sys
import time

import plantillas_lab
from etapa5 import HOST_WEB
from zbx import API

NOMBRE = "Modo liviano del laboratorio"
DURACION_MAX_S = 30 * 86400


def main(argv):
    if argv not in (["liviano"], ["completo"]):
        print(__doc__)
        return 1
    api = API(os.environ["ZBX_URL"], os.environ.get("ZBX_USER", "Admin"), os.environ["ZBX_PASSWORD"])
    api.wait_ready(log=lambda *a: None)
    for m in api.call("maintenance.get", {"filter": {"name": [NOMBRE]}, "output": ["maintenanceid"]}):
        api.call("maintenance.delete", [m["maintenanceid"]])
    if argv[0] == "completo":
        print("[modo] mantenimiento del modo liviano retirado")
        return 0
    hosts = api.call("host.get", {"filter": {"host": plantillas_lab.CAMARAS_REALES + [HOST_WEB]}, "output": ["hostid"]})
    ahora = int(time.time())
    api.call("maintenance.create", {"name": NOMBRE, "maintenance_type": 1, "active_since": ahora - 60, "active_till": ahora + DURACION_MAX_S,
                                    "description": "Video, analítica y APM apagados para ahorrar recursos (lab/modo.sh liviano).",
                                    "hosts": [{"hostid": h["hostid"]} for h in hosts],
                                    "timeperiods": [{"timeperiod_type": 0, "start_date": ahora - 60, "period": DURACION_MAX_S}]})
    print(f"[modo] {len(hosts)} equipos en mantenimiento sin recolección")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
