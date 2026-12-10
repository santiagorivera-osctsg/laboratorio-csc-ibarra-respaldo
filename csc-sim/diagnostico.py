"""Ping y traceroute simulados sobre la red del CSC Ibarra.

Los equipos son ficticios: no se envía ningún paquete. La respuesta se calcula con el último ciclo del
simulador, así que refleja las fallas activas y el reenrutamiento del anillo. El origen es la sala de monitoreo.

El simulador atiende por HTTP dentro de la red de Docker (Zabbix lo llama con un webhook):
    GET /ping?host=CAM-U001      GET /traceroute?host=RTR-SAI-01
Desde la terminal:
    python diagnostico.py ping CAM-U001
"""
import random
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urlparse
from urllib.request import urlopen

import inventario as inv

PUERTO = 8090
PAQUETES = 5
SALTOS_MAX = 30
SALTOS_SIN_RESPUESTA = 3        # líneas "* * *" que se muestran antes de resumir
SALTOS_BUCLE = 10               # saltos que se muestran de un bucle de enrutamiento
MS_LAN = 0.3

CAMS = {}
for _i, _c in enumerate(inv.CAMARAS):
    for _h in (_c["id"], _c["ont_host"], _c["sw"]):
        CAMS[_h] = (_i, _c)
HOSTS = {h["host"]: h for h in inv.hosts()}
IP_ENLACE = {"ENL-E01": "10.255.1.1", "ENL-E02": "10.255.2.1", "ENL-E03": "10.255.3.1", "ENL-ECU911": "10.255.9.1"}
SIN_IP = {"fdt": "es un gabinete pasivo de fibra", "kpi": "es un grupo de indicadores"}


def _ip(host):
    h = HOSTS.get(host)
    if h is None or h["tpl"] in SIN_IP:     # planta pasiva (FDT, FAT)
        return ""
    if host in IP_ENLACE:
        return IP_ENLACE[host]
    if h["ip"]:
        return h["ip"]
    if host in CAMS:
        i = CAMS[host][0]
        return f"100.{65 if host == CAMS[host][1]['ont_host'] else 66}.{i // 250}.{i % 250 + 2}"
    n = [x[0] for x in inv.CSC_CORE].index(host)
    return f"10.16.40.{n + 10}"


class Red:
    """Foto de la red en el último ciclo: valores enviados a Zabbix y fallas activas."""

    def __init__(self, valores, ev):
        self.v = {(h, k): x for h, k, x, _ in valores}
        self.ev = ev

    def val(self, host, key, defecto=0.0):
        return self.v.get((host, key), defecto)

    def on(self, tipo, obj):
        return obj in self.ev.get(tipo, {})

    def salto(self, host, up=True, l3=False, ms=MS_LAN, loss=0.0):
        return {"host": host, "ip": _ip(host), "up": bool(up), "l3": l3,
                "ms": ms, "loss": loss, "icmp": not self.on("icmp_bloqueado", host)}

    def _enlace(self, lid, destino):
        """Salto al router del otro extremo del enlace."""
        return self.salto(destino, self.val(lid, "csc.lnk.status") and self.val(destino, "csc.rtr.up"), True,
                          self.val(lid, "csc.lnk.latency"), self.val(lid, "csc.lnk.loss"))

    def hasta_sitio(self, sid):
        """(saltos, aviso) hasta el router de la central, por el lado del anillo que esté disponible."""
        r = {k: s["router"] for k, s in inv.SITIOS.items()}
        base = [self.salto("SW-CORE-01", self.val("SW-CORE-01", "csc.sw.up"), True),
                self.salto(r["CSC"], self.val(r["CSC"], "csc.rtr.up"), True)]
        if sid == "CSC":
            return base, None
        if self.on("bucle_enrutamiento", sid):
            return base, "bucle"
        otro = "CAR" if sid == "SAI" else "SAI"
        directo, largo = ("ENL-E01", "ENL-E03") if sid == "SAI" else ("ENL-E03", "ENL-E01")
        if self.val(directo, "csc.lnk.status"):
            return base + [self._enlace(directo, r[sid])], None
        if self.val(largo, "csc.lnk.status") and self.val("ENL-E02", "csc.lnk.status"):
            return base + [self._enlace(largo, r[otro]), self._enlace("ENL-E02", r[sid])], "reenrutado"
        return base, "sin ruta"

    def ruta(self, host):
        """(saltos hasta el destino, aviso). Los saltos l3=False no aparecen en un traceroute real."""
        h = HOSTS[host]
        tpl = h["tpl"]
        core = [self.salto("SW-CORE-01", self.val("SW-CORE-01", "csc.sw.up"), True)]
        if host in inv.ENLACES:
            e = inv.ENLACES[host]
            cerca, lejos = (e["b"], e["a"]) if e["b"] == "CSC" else (e["a"], e["b"])
            saltos, aviso = self.hasta_sitio(cerca)
            if aviso in ("bucle", "sin ruta"):
                return saltos, aviso
            fin = self._enlace(host, inv.SITIOS[lejos]["router"])
            return saltos + [{**fin, "host": host, "ip": _ip(host), "icmp": not self.on("icmp_bloqueado", host)}], aviso
        if tpl in ("enlace", "externo"):
            lnk = inv.ECU911["enlace"]
            up = self.val(lnk, "csc.lnk.status") and (tpl == "enlace" or self.val(host, "csc.ext.up"))
            return self.hasta_sitio("CSC")[0] + [self.salto(host, up, True, self.val(lnk, "csc.lnk.latency"),
                                                            self.val(lnk, "csc.lnk.loss"))], None
        if tpl == "wan":
            fw = next((f for f in ("FW-CSC-01", "FW-CSC-02") if self.val(f, "csc.fw.ha_role") == 1), "FW-CSC-01")
            return core + [self.salto(fw, self.val(fw, "csc.fw.up"), True),
                           self.salto(host, self.val(host, "csc.wan.status"), True, self.val(host, "csc.wan.latency"),
                                      self.val(host, "csc.wan.loss"))], None
        if h["sitio"] in inv.SITIOS or host.startswith("RECT-"):
            return self._ruta_central(host, h)
        if host == "SW-CORE-01":
            return core, None
        estado = {"firewall": "csc.fw.up", "switch": "csc.sw.up", "servidor": "csc.srv.up", "vms": "csc.srv.up",
                  "storage": "csc.stg.up"}.get(tpl)
        dc = [] if tpl in ("firewall", "switch", "energia", "generador", "ambiente") else \
            [self.salto("SW-DC-01", self.val("SW-DC-01", "csc.sw.up"))]
        # Bases de datos y aplicaciones: el servidor responde ping aunque el servicio esté caído
        return core + dc + [self.salto(host, self.val(host, estado) if estado else True, True)], None

    def _ruta_central(self, host, h):
        sid = h["sitio"]
        s = inv.SITIOS[sid]
        saltos, aviso = self.hasta_sitio(sid)
        if aviso in ("bucle", "sin ruta") or host == s["router"]:
            return saltos, aviso
        if host == s["rect"]:
            return saltos + [self.salto(host, True, True)], aviso
        olt = self.salto(s["olt"], self.val(s["olt"], "csc.olt.up"), host == s["olt"])
        if host == s["olt"]:
            return saltos + [olt], aviso
        c = CAMS[host][1]
        cam = self.salto(c["id"], self.val(c["id"], "csc.cam.online"), True, self.val(c["id"], "csc.cam.latency"),
                         self.val(c["id"], "csc.cam.loss"))
        nodo = [olt,
                self.salto(c["fdt"], not self.on("corte_fdt", c["fdt"]), ms=0),
                self.salto(c["fat"], not self.on("corte_fat", c["fat"]), ms=0),
                self.salto(c["ont_host"], self.val(c["ont_host"], "csc.ont.status"), host == c["ont_host"], ms=1.2),
                self.salto(c["sw"], self.val(c["sw"], "csc.poe.up"), host == c["sw"]), cam]
        fin = next(i for i, x in enumerate(nodo) if x["host"] == host)
        return saltos + nodo[:fin + 1], aviso


# --------------------------------------------------------------------------- salida
def _rtt(saltos, rnd):
    return max(0.05, sum(x["ms"] for x in saltos) * rnd.uniform(0.92, 1.12))


def _llega(saltos, rnd):
    return all(rnd.random() * 100 >= x["loss"] for x in saltos)


def _diagnostico(red, host, saltos, aviso):
    trayecto = "Trayecto: sala → " + " → ".join(x["host"] + ("" if x["up"] else " ✗") for x in saltos)
    caido = next((x["host"] for x in saltos if not x["up"]), None)
    if caido:
        txt = f"sin respuesta desde {caido}"
    elif aviso == "bucle":
        txt = "bucle de enrutamiento: los routers se devuelven el paquete hasta agotar el TTL"
    elif aviso == "sin ruta":
        txt = "central aislada: los dos lados del anillo están caídos"
    elif not saltos[-1]["icmp"]:
        txt = f"{host} está operativo, pero bloquea ICMP"
    else:
        txt = "destino alcanzable" + (", por el otro lado del anillo" if aviso == "reenrutado" else "")
        servicio = {"db": "csc.db.up", "app": "csc.app.up"}.get(HOSTS[host]["tpl"])
        if servicio and not red.val(host, servicio):
            txt = "el servidor responde, pero el servicio está caído"
    return f"\n{trayecto}\nDiagnóstico: {txt}\n(simulado: no se enviaron paquetes reales)"


def ping(red, host, rnd=random):
    saltos, aviso = red.ruta(host)
    ip, gw = _ip(host), saltos[-1]["ip"]
    out, rtts = [f"PING {host} ({ip}) 56(84) bytes of data."], []
    entero = all(x["up"] for x in saltos)
    errores = 0
    for seq in range(1, PAQUETES + 1):
        if entero and aviso in ("bucle", "sin ruta"):
            errores += 1
            out.append(f"From {gw} icmp_seq={seq} " + ("Time to live exceeded" if aviso == "bucle" else "Destination Net Unreachable"))
        elif entero and saltos[-1]["icmp"] and _llega(saltos, rnd):
            rtts.append(_rtt(saltos, rnd))
            out.append(f"64 bytes from {ip}: icmp_seq={seq} ttl={64 - sum(x['l3'] for x in saltos[:-1])} time={rtts[-1]:.2f} ms")
        else:
            out.append(f"Request timeout for icmp_seq {seq}")
    err = f", +{errores} errors" if errores else ""
    out += ["", f"--- {host} ping statistics ---",
            f"{PAQUETES} packets transmitted, {len(rtts)} received{err}, {100 * (PAQUETES - len(rtts)) / PAQUETES:.0f}% packet loss"]
    if rtts:
        out.append(f"rtt min/avg/max = {min(rtts):.2f}/{sum(rtts) / len(rtts):.2f}/{max(rtts):.2f} ms")
    return "\n".join(out) + "\n" + _diagnostico(red, host, saltos, aviso)


def traceroute(red, host, rnd=random):
    saltos, aviso = red.ruta(host)
    out = [f"traceroute to {host} ({_ip(host)}), {SALTOS_MAX} hops max, 60 byte packets"]
    n = 0

    def linea(x, previos, sufijo=""):
        nonlocal n
        n += 1
        t = [f"{_rtt(previos, rnd):.2f} ms{sufijo}" if x["icmp"] and _llega(previos, rnd) else "*" for _ in range(3)]
        out.append(f"{n:2}  " + ("* * *" if t == ["*"] * 3 else f"{x['host']} ({x['ip']})  " + "  ".join(t)))

    def silencio():
        nonlocal n
        for _ in range(SALTOS_SIN_RESPUESTA):
            n += 1
            out.append(f"{n:2}  * * *")
        out.append(f"    … sin respuesta hasta el salto {SALTOS_MAX}")

    for i, x in enumerate(saltos):
        if not x["up"]:
            silencio()
            break
        if x["l3"]:
            linea(x, saltos[:i + 1])
    else:
        if aviso == "sin ruta":
            linea(saltos[-1], saltos, " !N")
        elif aviso == "bucle":
            sid = HOSTS[host]["sitio"] if HOSTS[host]["sitio"] in inv.SITIOS else \
                next(s for s in ("SAI", "CAR") if red.on("bucle_enrutamiento", s))
            par = [red.salto(inv.SITIOS[sid]["router"], l3=True, ms=1.8), saltos[-1]]
            camino = list(saltos)
            for i in range(SALTOS_BUCLE - len(saltos)):
                camino.append({**par[i % 2], "ms": 1.8})
                linea(camino[-1], camino)
            out.append(f"    … el bucle continúa hasta el salto {SALTOS_MAX}")
        elif not saltos[-1]["icmp"]:
            silencio()
    return "\n".join(out) + "\n" + _diagnostico(red, host, saltos, aviso)


ORDENES = {"ping": ping, "traceroute": traceroute}


def responder(orden, host, red):
    """(código HTTP, texto)"""
    if orden not in ORDENES:
        return 404, "Usa /ping?host=… o /traceroute?host=…"
    if host not in HOSTS:
        return 404, "Ese equipo no existe en la simulación del CSC Ibarra."
    tpl = HOSTS[host]["tpl"]
    if tpl in SIN_IP:
        return 200, f"{host} no tiene dirección IP: {SIN_IP[tpl]}. Prueba con un equipo activo, por ejemplo CAM-U001 u OLT-001."
    if red is None:
        return 503, "El simulador aún no completa su primer ciclo. Intenta de nuevo en un minuto."
    return 200, ORDENES[orden](red, host)


# --------------------------------------------------------------------------- servicio HTTP
class Servicio:
    def __init__(self, puerto=PUERTO):
        self.red = None
        servicio = self

        class Manejador(BaseHTTPRequestHandler):
            def do_GET(self):
                u = urlparse(self.path)
                host = parse_qs(u.query).get("host", [""])[0]
                try:
                    cod, txt = responder(u.path.strip("/"), host, servicio.red)
                except Exception as e:
                    print(f"[diagnostico] error en {u.path} {host!r}: {e!r}", flush=True)
                    cod, txt = 500, "No se pudo calcular el diagnóstico. Revisa los registros de csc-sim."
                cuerpo = txt.encode("utf-8")
                self.send_response(cod)
                self.send_header("Content-Type", "text/plain; charset=utf-8")
                self.send_header("Content-Length", str(len(cuerpo)))
                self.end_headers()
                self.wfile.write(cuerpo)

            def log_message(self, *a):
                pass

        self.http = ThreadingHTTPServer(("", puerto), Manejador)
        threading.Thread(target=self.http.serve_forever, daemon=True).start()

    def actualizar(self, valores, ev):
        self.red = Red(valores, ev)


def main(argv):
    if len(argv) != 2 or argv[0] not in ORDENES:
        print("uso: python diagnostico.py ping|traceroute EQUIPO   (ejemplo: ping CAM-U001)")
        return 2
    try:
        with urlopen(f"http://localhost:{PUERTO}/{argv[0]}?host={quote(argv[1].upper())}", timeout=10) as r:
            print(r.read().decode("utf-8"))
        return 0
    except HTTPError as e:
        print(e.read().decode("utf-8"))
    except URLError:
        print("El simulador aún está arrancando. Revisa: docker compose logs --tail 5 csc-sim")
    return 1


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
