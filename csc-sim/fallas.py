"""Registro de fallas técnicas para la bitácora local: abre una falla por cada alarma grave de Zabbix y la cierra
cuando se resuelve.

· Consulta la API de Zabbix (no requiere usuarios ni acciones nuevas). Si se reinicia, retoma las alarmas abiertas.
· Solo registra la causa raíz: Zabbix oculta las alarmas que dependen de otra activa (skipDependent).
· Las alarmas del mismo nodo (cámara, switch PoE y ONT) van en una sola falla, que se cierra al resolverse todas.
  Si el gabinete FDT de ese nodo ya tiene una falla abierta, se suman a ella.
· CSC-KPI no se registra: es un indicador general, consecuencia de otras fallas.

HTTP (puerto 8099): GET /fallas · POST /fallas/<id>/gestion {"por"} · POST /fallas/<id>/nota {"por","nota"}
"""
import json
import os
import traceback
import re
import sqlite3
import threading
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import inventario as inv
import requests

from zbx import API, ZabbixError

PUERTO = 8099
CONSULTA_S = 5
EDAD_MIN_S = 10          # margen para que Zabbix registre también la causa raíz
RECIENTE_S = 15          # una alarma vista después de esto estaba oculta por su causa raíz…
GRACIA_S = 60            # …y solo se registra si sigue activa tras este tiempo: casi siempre se está recuperando
SEVERIDAD_MIN = 4        # 4 = alta, 5 = desastre
MAX_CUERPO = 8192
MAX_TEXTO = 1000
MAX_LISTA = 500
MAX_CONECTOR = 5 * 1024 * 1024
SEVERIDADES = {4: "Alta", 5: "Crítica"}

NODO = {h: c for c in inv.CAMARAS for h in (c["id"], c["sw"], c["ont_host"])}

CAMARAS = {c["id"]: c for c in inv.CAMARAS}
EXCLUIDOS = {"CSC-KPI"}


def camara_de(alarma):
    """Cámara del nodo afectado. Las alarmas de ONT que reporta la OLT empiezan con el código: «CAM-U017: corte…»."""
    return NODO.get(alarma["host"]) or CAMARAS.get(alarma["nombre"].split(":")[0])


def iso(clock):
    """Hora con zona (−05:00): el navegador puede estar en otra zona horaria."""
    return datetime.fromtimestamp(int(clock)).astimezone().isoformat(timespec="seconds")


def por_hora(traza):
    return sorted(traza, key=lambda x: x["t"])


def log(*a):
    print("[fallas]", *a, flush=True)


class Registro:
    """Fallas en SQLite: una fila por falla, con el detalle en JSON."""

    def __init__(self, ruta=":memory:"):
        self.lock = threading.RLock()
        self.db = sqlite3.connect(ruta, check_same_thread=False)
        self.db.execute("CREATE TABLE IF NOT EXISTS fallas (n INTEGER PRIMARY KEY AUTOINCREMENT, abierta INTEGER NOT NULL, datos TEXT NOT NULL)")
        # toda alarma registrada alguna vez: una alarma cerrada a mano en Zabbix sigue activa y no debe reabrir su falla
        self.db.execute("CREATE TABLE IF NOT EXISTS alarmas (eventid TEXT PRIMARY KEY)")
        self.db.execute("INSERT OR IGNORE INTO alarmas SELECT json_extract(a.value, '$.eventid') FROM fallas, json_each(fallas.datos, '$.alarmas') a")
        self.db.commit()

    def _leer(self, donde="", args=()):
        filas = self.db.execute(f"SELECT n, datos FROM fallas {donde}", args).fetchall()
        return [{"id": f"FT-{n:05d}", **json.loads(d)} for n, d in filas]

    def _guardar(self, f):
        datos = json.dumps({k: v for k, v in f.items() if k != "id"}, ensure_ascii=False)
        with self.db:
            self.db.execute("UPDATE fallas SET abierta = ?, datos = ? WHERE n = ?", (int(f["estado"] != "Cerrada"), datos, int(f["id"][3:])))
        return f

    def listar(self):
        with self.lock:
            return self._leer("ORDER BY abierta DESC, n DESC LIMIT ?", (MAX_LISTA,))

    def abiertas(self):
        with self.lock:
            return self._leer("WHERE abierta = 1")

    def abrir(self, alarma):
        """alarma: {eventid, nombre, severidad, clock, host, equipo}"""
        cam = camara_de(alarma)
        clave = cam["id"] if cam else alarma["host"]
        item = {"eventid": alarma["eventid"], "nombre": alarma["nombre"], "inicio": iso(alarma["clock"]), "fin": None}
        traza = {"t": iso(alarma["clock"]), "e": "Alarma: " + alarma["nombre"], "por": "Zabbix"}
        with self.lock:
            with self.db:
                if not self.db.execute("INSERT OR IGNORE INTO alarmas VALUES (?)", (alarma["eventid"],)).rowcount:
                    return None
            abiertas = self.abiertas()
            por_equipo = {f["equipo"]: f for f in abiertas}
            f = por_equipo.get(clave) or (por_equipo.get(cam["fdt"]) if cam else None)
            if f:
                return self._guardar({**f, "severidad": max(f["severidad"], alarma["severidad"]),
                                      "alarmas": [*f["alarmas"], item], "traza": por_hora([*f["traza"], traza])})
            nueva = {"equipo": clave, "nombre": clave if cam else alarma["equipo"], "zona": cam["zona"] if cam else "",
                     "titulo": alarma["nombre"], "severidad": alarma["severidad"], "inicio": item["inicio"],
                     "estado": "Abierta", "cierre": None, "alarmas": [item], "traza": [traza]}
            if alarma["host"] in inv.FDTS:
                nueva = self._absorber(nueva, [f for f in abiertas if CAMARAS.get(f["equipo"], {}).get("fdt") == alarma["host"]])
            with self.db:
                n = self.db.execute("INSERT INTO fallas (abierta, datos) VALUES (1, ?)", (json.dumps(nueva, ensure_ascii=False),)).lastrowid
            return {"id": f"FT-{n:05d}", **nueva}

    def _absorber(self, nueva, previas):
        """Une a la falla del gabinete las fallas de sus cámaras que se abrieron antes que ella."""
        for f in previas:
            with self.db:
                self.db.execute("DELETE FROM fallas WHERE n = ?", (int(f["id"][3:]),))
            nota = {"t": nueva["inicio"], "e": f"Se une {f['id']} ({f['nombre']}): misma causa", "por": "Sistema"}
            nueva = {**nueva, "inicio": min(nueva["inicio"], f["inicio"]), "estado": "En gestión" if f["estado"] == "En gestión" else nueva["estado"],
                     "severidad": max(nueva["severidad"], f["severidad"]), "alarmas": [*nueva["alarmas"], *f["alarmas"]],
                     "traza": por_hora([*nueva["traza"], *f["traza"], nota])}
            log(f"{f['id']} unida a la falla del gabinete")
        return nueva

    def resolver(self, fines):
        """fines: {eventid: (clock, motivo)}. Cierra la falla cuando no le quedan alarmas activas."""
        cerradas = []
        with self.lock:
            for f in self.abiertas():
                nuevas = [a for a in f["alarmas"] if not a["fin"] and a["eventid"] in fines]
                if not nuevas:
                    continue
                alarmas = [{**a, "fin": iso(fines[a["eventid"]][0])} if a in nuevas else a for a in f["alarmas"]]
                traza = por_hora(f["traza"] + [{"t": iso(fines[a["eventid"]][0]), "e": f"{fines[a['eventid']][1]}: {a['nombre']}", "por": "Zabbix"} for a in nuevas])
                f = {**f, "alarmas": alarmas, "traza": traza}
                if all(a["fin"] for a in alarmas):
                    cierre = max(a["fin"] for a in alarmas)
                    f = {**f, "estado": "Cerrada", "cierre": cierre,
                         "traza": traza + [{"t": cierre, "e": "Falla cerrada: no quedan alarmas activas", "por": "Sistema"}]}
                    cerradas.append(f)
                self._guardar(f)
        return cerradas

    def anotar(self, id_, por, texto, gestion=False):
        with self.lock:
            f = next(iter(self._leer("WHERE n = ?", (int(id_[3:]),))), None)
            if not f:
                return 404, {"error": "La falla no existe."}
            if gestion and f["estado"] != "Abierta":
                return 409, {"error": f"La falla ya está en estado «{f['estado']}»."}
            f = {**f, "estado": "En gestión" if gestion else f["estado"],
                 "traza": [*f["traza"], {"t": iso(time.time()), "e": texto, "por": por}]}
            return 200, self._guardar(f)


# ------------------------------------------------------------------ Zabbix
def causas_raiz(api):
    grupos = [g["groupid"] for g in api.call("hostgroup.get", {"output": ["groupid", "name"]}) if g["name"] == "CSC" or g["name"].startswith("CSC/")]
    if not grupos:
        return []
    trs = api.call("trigger.get", {"groupids": grupos, "filter": {"value": 1}, "min_severity": SEVERIDAD_MIN, "skipDependent": True,
                                   "monitored": True, "output": ["triggerid", "priority"], "selectHosts": ["host", "name"],
                                   "selectLastEvent": ["eventid", "clock", "name", "value"]})
    out = []
    for t in trs:
        e = t.get("lastEvent")
        if e and e["value"] == "1" and t["hosts"][0]["host"] not in EXCLUIDOS:
            out.append({"eventid": e["eventid"], "nombre": e["name"], "severidad": int(t["priority"]), "clock": int(e["clock"]),
                        "host": t["hosts"][0]["host"], "equipo": t["hosts"][0]["name"]})
    return sorted(out, key=lambda a: (a["host"] not in inv.FDTS, a["clock"], int(a["eventid"])))   # el gabinete, primero


def resueltas(api, eventids, ahora):
    """{eventid: (clock, motivo)} de las alarmas registradas que ya no están activas."""
    if not eventids:
        return {}
    evs = {e["eventid"]: e["r_eventid"] for e in api.call("event.get", {"eventids": eventids, "output": ["eventid", "r_eventid"]})}
    rec = [r for r in evs.values() if r != "0"]
    reloj = {e["eventid"]: int(e["clock"]) for e in api.call("event.get", {"eventids": rec, "output": ["eventid", "clock"]})} if rec else {}
    fines = {e: (reloj.get(r, ahora), "Resuelta") for e, r in evs.items() if r != "0"}
    return {**fines, **{e: (ahora, "La alarma ya no existe en Zabbix") for e in eventids if e not in evs}}


def ciclo(api, reg, vistas, ahora=None):
    """vistas: {eventid: hora en que se vio como causa raíz}, tal como lo devolvió el ciclo anterior."""
    ahora = int(ahora or time.time())
    raices = causas_raiz(api)
    vistas = {a["eventid"]: vistas.get(a["eventid"], ahora) for a in raices}
    for a in raices:
        visto = vistas[a["eventid"]]
        if visto - a["clock"] <= RECIENTE_S:
            lista = ahora - a["clock"] >= EDAD_MIN_S
        else:
            lista = ahora - visto >= GRACIA_S
        f = reg.abrir(a) if lista else None
        if f:
            log(f"{f['id']} {'abierta' if len(f['alarmas']) == 1 else 'actualizada'}: {a['nombre']}")
    pend = [a["eventid"] for f in reg.abiertas() for a in f["alarmas"] if not a["fin"]]
    for f in reg.resolver(resueltas(api, pend, ahora)):
        log(f"{f['id']} cerrada: {f['titulo']}")
    return vistas


# ------------------------------------------------------------------ HTTP
def texto(v):
    return v.strip()[:MAX_TEXTO] if isinstance(v, str) else ""


def crear_servidor(reg, estado, puerto=PUERTO):
    class Manejador(BaseHTTPRequestHandler):
        def responder(self, cod, datos):
            cuerpo = json.dumps(datos, ensure_ascii=False).encode()
            self.send_response(cod)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def do_GET(self):
            if self.path == "/conector":
                return self.responder(200, dict(conector))
            if self.path != "/fallas":
                return self.responder(404, {"error": "Ruta no encontrada."})
            self.responder(200, {"conectado": time.time() - estado["ok"] < 60, "fallas": reg.listar()})

        def do_POST(self):
            if self.path == "/conector":
                return self.recibir_conector()
            m = re.fullmatch(r"/fallas/(FT-\d{5,12})/(gestion|nota)", self.path)
            if not m:
                return self.responder(404, {"error": "Ruta no encontrada."})
            # exigir JSON impide que otra página web envíe el formulario sin permiso (CORS)
            if self.headers.get_content_type() != "application/json":
                return self.responder(415, {"error": "Se espera JSON."})
            try:
                n = int(self.headers.get("Content-Length", 0))
                if not 0 < n <= MAX_CUERPO:
                    return self.responder(413, {"error": "Contenido vacío o demasiado largo."})
                d = json.loads(self.rfile.read(n))
            except (ValueError, RecursionError):
                return self.responder(400, {"error": "JSON inválido."})
            por, nota = (texto(d.get("por")), texto(d.get("nota"))) if isinstance(d, dict) else ("", "")
            if not por or (m[2] == "nota" and not nota):
                return self.responder(400, {"error": "Faltan el usuario o la nota."})
            gestion = m[2] == "gestion"
            self.responder(*reg.anotar(m[1], por, "Falla tomada en gestión" if gestion else "Nota: " + nota, gestion))

        def recibir_conector(self):
            """Conector de Zabbix (un evento JSON por línea): solo se cuentan, como ejemplo de integración."""
            n = int(self.headers.get("Content-Length", 0) or 0)
            if not 0 < n <= MAX_CONECTOR:
                return self.responder(413, {"error": "Contenido vacío o demasiado largo."})
            lineas = [x for x in self.rfile.read(n).splitlines() if x.strip()]
            conector["eventos"] += len(lineas)
            conector["ultimo"] = iso(time.time())
            self.responder(200, {"recibidos": len(lineas)})

        def log_message(self, *a):
            pass

    conector = {"eventos": 0, "ultimo": None}
    return ThreadingHTTPServer(("", puerto), Manejador)


def main():
    reg, estado = Registro(os.environ.get("FALLAS_DB", "/datos/fallas.db")), {"ok": 0.0}
    threading.Thread(target=crear_servidor(reg, estado).serve_forever, daemon=True).start()
    api, vistas = None, {}
    while True:
        try:
            if api is None:
                nueva = API(os.environ["ZBX_URL"], os.environ.get("ZBX_USER", "Admin"), os.environ["ZBX_PASSWORD"])
                log("Zabbix API", nueva.wait_ready(log=log))
                api = nueva
            vistas = ciclo(api, reg, vistas)
            estado["ok"] = time.time()
        except (ZabbixError, requests.RequestException, RuntimeError) as e:   # Zabbix reiniciando o sesión vencida
            log(f"no se pudo consultar Zabbix: {e}")
            if api:
                try:
                    api.call("user.logout", [])
                except (ZabbixError, requests.RequestException):
                    pass                  # la sesión ya no existe: no hay nada que cerrar
            api = None
            time.sleep(10)
        except Exception:                 # error propio: se registra completo y se reintenta sin perder la sesión
            log("error inesperado:\n" + traceback.format_exc())
            time.sleep(10)
        time.sleep(CONSULTA_S)


if __name__ == "__main__":
    main()
