"""Guion de demo: provoca una falla, muestra cada paso (Zabbix, diagnóstico, bitácora, correo) y la repara.

    lab/demo.sh fibra            # corte de fibra en un gabinete: 16 cámaras caen, una sola falla en la bitácora
    lab/demo.sh anillo           # corte de un enlace del anillo: el tráfico se reenruta, el servicio sigue
    lab/demo.sh aglomeracion     # la analítica avisa de una posible aglomeración en CAM-U101
    lab/demo.sh fibra --auto     # sin pausas (para ensayar)

Durante la demo se apagan las fallas al azar. Al terminar, o con Ctrl+C, deja escenarios.json y Zabbix como estaban.
"""
import argparse
import json
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Callable

import requests

import diagnostico
from zbx import API

ESCENARIOS_JSON = os.environ.get("ESCENARIOS", "/app/escenarios.json")
FALLAS_URL = "http://fallas:8099/fallas"
MAILPIT_URL = "http://mailpit:8025/api/v1/search"
DIAG_URL = f"http://127.0.0.1:{diagnostico.PUERTO}"
ESPERA_ALARMA_S = 240
ESPERA_CIERRE_S = 300
CONSULTA_S = 5
PAUSA_AUTO_S = 20

AZUL, MAGENTA, VERDE, GRIS, NEGRITA, FIN = "\033[38;5;27m", "\033[38;5;197m", "\033[32m", "\033[90m", "\033[1m", "\033[0m"


def titulo(n, texto):
    print(f"\n{AZUL}{NEGRITA}── Paso {n} · {texto}{FIN}", flush=True)


def ok(texto):
    print(f"   {VERDE}✔{FIN} {texto}", flush=True)


def nota(texto):
    print(f"   {GRIS}{texto}{FIN}", flush=True)


def esperar(descripcion, prueba, limite):
    """Repite `prueba` hasta que devuelva algo o venza el plazo. Muestra el tiempo transcurrido."""
    t0 = time.time()
    while time.time() - t0 < limite:
        r = prueba()
        if r:
            return r, time.time() - t0
        print(f"\r   {GRIS}{descripcion}… {time.time() - t0:3.0f} s{FIN}", end="", flush=True)
        time.sleep(CONSULTA_S)
    print()
    return None, limite


# ------------------------------------------------------------------ escenarios
@dataclass
class Escenario:
    nombre: str
    relato: str
    alarma: str                 # texto que aparece en el nombre del problema en Zabbix
    activar: Callable
    reparar: Callable
    diagnosticar: str = ""      # equipo para el traceroute simulado
    asunto: str = ""            # texto del asunto del correo (si no, el de la alarma)
    llega_a_bitacora: bool = True
    notas: list = field(default_factory=list)


def evento(tipo, objetivo):
    def cambiar(datos, activo):
        evs = [e for e in datos["eventos"] if not (e["tipo"] == tipo and e["objetivo"] == objetivo)]
        return {**datos, "eventos": evs + ([{"tipo": tipo, "objetivo": objetivo, "activo": True}] if activo else [])}
    return cambiar


def macro_aglomeracion(api, valor):
    host = api.call("host.get", {"filter": {"host": ["CAM-U101"]}, "output": ["hostid"]})[0]["hostid"]
    actual = api.call("usermacro.get", {"hostids": [host], "filter": {"macro": "{$PERSONAS.MAX}"}, "output": ["hostmacroid"]})
    if actual:
        api.call("usermacro.delete", [m["hostmacroid"] for m in actual])
    if valor is not None:
        api.call("usermacro.create", {"hostid": host, "macro": "{$PERSONAS.MAX}", "value": str(valor)})


def escenarios(api, archivo):
    fibra, anillo = evento("corte_fdt", "FDT-003"), evento("corte_enlace", "ENL-E01")
    return {
        "fibra": Escenario("Corte de fibra en el gabinete FDT-003",
                           "Una excavación corta la fibra que alimenta el gabinete FDT-003 (zona Urbano Centro).",
                           "corte de fibra", lambda: archivo.cambiar(fibra, True), lambda: archivo.cambiar(fibra, False), "CAM-U017",
                           asunto="Posible corte de fibra",
                           notas=["Zabbix oculta las alarmas de las 16 cámaras: depende del gabinete (correlación por causa raíz).",
                                  "La bitácora abre una sola falla y suma las alarmas de las cámaras en su seguimiento."]),
        "anillo": Escenario("Corte del enlace E01 del anillo (CSC ↔ San Antonio)",
                            "Se cae el enlace de 10G entre el CSC y San Antonio de Ibarra.",
                            "Enlace caído", lambda: archivo.cambiar(anillo, True), lambda: archivo.cambiar(anillo, False), "RTR-SAI-01",
                            notas=["El tráfico se reenruta por el otro lado del anillo (E02 + E03): las cámaras siguen en línea.",
                                   "El traceroute muestra el camino alternativo."]),
        "aglomeracion": Escenario("Posible aglomeración frente a CAM-U101",
                                  "La analítica de video cuenta más personas de las permitidas frente a la cámara CAM-U101.",
                                  "aglomeración", lambda: macro_aglomeracion(api, 1), lambda: macro_aglomeracion(api, None),
                                  llega_a_bitacora=False,
                                  notas=["Para la demo el umbral baja a 1 persona (los videos de muestra llegan a 3).",
                                         "Es una alerta de severidad baja: queda en Zabbix, no abre falla técnica."]),
    }


class Archivo:
    """escenarios.json del usuario: se respalda al empezar y se restaura igual al terminar."""

    def __init__(self, ruta):
        self.ruta = ruta
        with open(ruta, encoding="utf-8") as f:
            self.original = f.read()

    def escribir(self, datos):
        with open(self.ruta, "w", encoding="utf-8") as f:
            f.write(json.dumps(datos, ensure_ascii=False, indent=2) + "\n")

    def preparar(self):
        datos = json.loads(self.original)
        self.escribir({**datos, "auto": False, "eventos": [{**e, "activo": False} for e in datos.get("eventos", [])]})

    def cambiar(self, cambio, activo):
        with open(self.ruta, encoding="utf-8") as f:
            self.escribir(cambio(json.load(f), activo))

    def restaurar(self):
        with open(self.ruta, "w", encoding="utf-8") as f:
            f.write(self.original)


# ------------------------------------------------------------------ consultas
def problema(api, texto, desde):
    for p in api.call("problem.get", {"time_from": int(desde) - 60, "output": ["eventid", "name", "severity", "clock"], "recent": False}):
        if texto.lower() in p["name"].lower():
            return p
    return None


def problema_resuelto(api, eventid):
    ev = api.call("event.get", {"eventids": [eventid], "output": ["r_eventid"]})
    return bool(ev) and ev[0]["r_eventid"] != "0"


def falla(texto, desde, cerrada=False):
    try:
        fs = requests.get(FALLAS_URL, timeout=5).json()["fallas"]
    except (requests.RequestException, ValueError, KeyError):
        return None
    for f in fs:
        alarmas = " ".join(a["nombre"] for a in f["alarmas"]).lower()
        if texto.lower() in alarmas and time.mktime(time.strptime(f["inicio"][:19], "%Y-%m-%dT%H:%M:%S")) >= desde - 120:
            if not cerrada or f["estado"] == "Cerrada":
                return f
    return None


def correo(texto, desde):
    try:
        msgs = requests.get(MAILPIT_URL, params={"query": f'subject:"{texto}"'}, timeout=5).json().get("messages", [])
    except (requests.RequestException, ValueError):
        return None
    nuevos = [m for m in msgs if m.get("Created", "")[:19] >= time.strftime("%Y-%m-%dT%H:%M:%S", time.gmtime(desde - 5))]
    return nuevos or None


def traceroute(host):
    try:
        return requests.get(f"{DIAG_URL}/traceroute", params={"host": host}, timeout=10).text
    except requests.RequestException as e:
        return f"(traceroute no disponible: {e})"


# ------------------------------------------------------------------ guion
def provocar(esc, api, t0):
    titulo(1, "Se produce la falla")
    print(f"   {esc.relato}")
    esc.activar()
    p, s = esperar("Zabbix detectando la falla", lambda: problema(api, esc.alarma, t0), ESPERA_ALARMA_S)
    if not p:
        print(f"   {MAGENTA}Zabbix no mostró la alarma a tiempo.{FIN}")
        return None
    print()
    ok(f"Zabbix: «{p['name']}» (severidad {p['severity']}) en {s:.0f} s · http://localhost:8080 → Problemas")
    for n in esc.notas:
        nota(n)
    return p


def mostrar_impacto(esc, t0):
    paso = 2
    if esc.diagnosticar:
        titulo(paso, f"Diagnóstico desde la sala: traceroute a {esc.diagnosticar}")
        print("\n".join("   " + linea for linea in traceroute(esc.diagnosticar).strip().splitlines()))
        paso += 1
    if esc.llega_a_bitacora:
        titulo(paso, "La bitácora registra la falla técnica")
        f, s = esperar("Esperando la bitácora", lambda: falla(esc.alarma, t0), ESPERA_ALARMA_S)
        if f:
            print()
            ok(f"{f['id']} · {f['titulo']} · {len(f['alarmas'])} alarmas · http://localhost:8091/fallas")
        titulo(paso + 1, "Se avisa por correo a Supervisión")
        m, s = esperar("Esperando el correo", lambda: correo(esc.asunto or esc.alarma, t0), ESPERA_ALARMA_S)
        if m:
            print()
            destinos = sorted({d["Address"] for x in m for d in x["To"]})
            ok(f"«{m[0]['Subject'][:80]}» → {', '.join(destinos)} · http://localhost:8025")
            nota("Si nadie la reconoce en 20 minutos, Zabbix escala el aviso a Dirección.")


def reparar(esc, api, p, auto):
    if auto:
        nota(f"Modo automático: se repara en {PAUSA_AUTO_S} s.")
        time.sleep(PAUSA_AUTO_S)
    else:
        input(f"\n   {NEGRITA}Presiona Enter para reparar la falla…{FIN}")
    titulo("final", "Se repara y todo vuelve a la normalidad")
    esc.reparar()
    t1 = time.time()
    _, s = esperar("Zabbix confirmando la recuperación", lambda: problema_resuelto(api, p["eventid"]), ESPERA_CIERRE_S)
    print()
    ok(f"Zabbix resolvió la alarma en {s:.0f} s")
    if esc.llega_a_bitacora:
        f, _ = esperar("Esperando el cierre en la bitácora", lambda: falla(esc.alarma, t1 - ESPERA_CIERRE_S, cerrada=True), ESPERA_CIERRE_S)
        if f:
            print()
            ok(f"La bitácora cerró {f['id']} sola, con la hora de recuperación de Zabbix")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Guion de demo del laboratorio CSC Ibarra")
    ap.add_argument("escenario", choices=["fibra", "anillo", "aglomeracion"])
    ap.add_argument("--auto", action="store_true", help="sin pausas")
    args = ap.parse_args(argv)
    api = API(os.environ["ZBX_URL"], os.environ.get("ZBX_USER", "Admin"), os.environ["ZBX_PASSWORD"])
    api.wait_ready(log=lambda *a: None)
    archivo = Archivo(ESCENARIOS_JSON)
    esc = escenarios(api, archivo)[args.escenario]
    print(f"\n{MAGENTA}{NEGRITA}Demo · {esc.nombre}{FIN}")
    nota("Abre lado a lado: Zabbix http://localhost:8080 · bitácora http://localhost:8091/fallas · "
         "mosaico http://localhost:8090 · correo http://localhost:8025")
    try:
        archivo.preparar()
        nota("Fallas al azar desactivadas durante la demo.")
        t0 = time.time()
        p = provocar(esc, api, t0)
        if p:
            mostrar_impacto(esc, t0)
            reparar(esc, api, p, args.auto)
    except KeyboardInterrupt:
        print(f"\n   {MAGENTA}Demo interrumpida.{FIN}")
    finally:
        esc.reparar()
        archivo.restaurar()
        nota("escenarios.json y Zabbix quedaron como estaban.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
