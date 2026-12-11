"""Analítica de video del laboratorio: cuenta personas, bicicletas y vehículos en las cámaras RTSP.

· Todo se procesa en este equipo con YOLOX-s (ONNX, CPU). No identifica personas, no lee placas ni guarda imágenes.
· Zabbix recibe cada 30 s el máximo simultáneo de cada clase (items csc.ia.*).
· GET /detecciones?desde=<hora> entrega los recuadros de los últimos segundos. Llevan la hora del cuadro para que el
  mosaico los dibuje sobre la imagen correcta: el video HLS llega al navegador con unos segundos de retraso.
"""
import json
import os
import threading
import time
from collections import deque
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

import cv2
import numpy as np

from plantillas_lab import CAMARAS_IA
from zbx import send

PUERTO = 8098
ENTRADA = 640                # lado de la imagen que espera el modelo
CONFIANZA, SOLAPE = 0.45, 0.45
INTERVALO_DEFECTO_S = 1.0    # 1 análisis por segundo y cámara (~1,5 núcleos con 5 cámaras; con 0,5 eran ~3)
INTERVALO_MIN_S = 0.5
INTERVALO_MAX_S = 1.6        # el mosaico acepta recuadros a ≤0,8 s del cuadro (DESFASE_MAX_S): más espacio y parpadean
MEMORIA_S = 20
ENVIO_S = 30
SIN_VIDEO_S = 5
CLASES = {0: "persona", 1: "bicicleta", 2: "vehiculo", 3: "vehiculo", 5: "vehiculo", 7: "vehiculo"}   # COCO
ITEMS = {"persona": "csc.ia.personas", "bicicleta": "csc.ia.bicicletas", "vehiculo": "csc.ia.vehiculos"}


def intervalo_analisis(valor):
    """Segundos entre análisis de cada cámara (variable ANALITICA_INTERVALO_S), dentro del rango que no desalinea el mosaico."""
    try:
        v = float(valor) if valor is not None else INTERVALO_DEFECTO_S
    except ValueError:
        log(f"ANALITICA_INTERVALO_S inválido ({valor!r}), se usa {INTERVALO_DEFECTO_S}")
        return INTERVALO_DEFECTO_S
    return min(INTERVALO_MAX_S, max(INTERVALO_MIN_S, v))


def log(*a):
    print("[ia]", *a, flush=True)


# ------------------------------------------------------------------ modelo
def preparar(img):
    """Escala sin deformar y rellena hasta 640×640. Devuelve (tensor, escala)."""
    alto, ancho = img.shape[:2]
    r = min(ENTRADA / alto, ENTRADA / ancho)
    lienzo = np.full((ENTRADA, ENTRADA, 3), 114, np.uint8)
    chica = cv2.resize(img, (round(ancho * r), round(alto * r)))
    lienzo[:chica.shape[0], :chica.shape[1]] = chica
    return lienzo.transpose(2, 0, 1)[None].astype(np.float32), r


def _rejilla():
    puntos, pasos = [], []
    for paso in (8, 16, 32):
        n = ENTRADA // paso
        y, x = np.meshgrid(np.arange(n), np.arange(n), indexing="ij")
        puntos.append(np.stack((x, y), 2).reshape(-1, 2))
        pasos.append(np.full((n * n, 1), paso))
    return np.concatenate(puntos), np.concatenate(pasos)


REJILLA, PASOS = _rejilla()


def interpretar(salida, escala, ancho, alto):
    """Salida cruda de YOLOX → [[clase, confianza, x, y, ancho, alto]] con coordenadas de 0 a 1."""
    ids = np.array(list(CLASES))
    puntajes = salida[:, 4:5] * salida[:, 5 + ids]
    mejor = puntajes.argmax(1)
    conf = puntajes[np.arange(len(mejor)), mejor]
    ok = conf >= CONFIANZA
    if not ok.any():
        return []
    centro = (salida[ok, :2] + REJILLA[ok]) * PASOS[ok] / escala
    tam = np.exp(salida[ok, 2:4]) * PASOS[ok] / escala
    cajas, conf = np.concatenate((centro - tam / 2, tam), 1), conf[ok]
    clases = [CLASES[int(ids[i])] for i in mejor[ok]]
    out = []
    for c in sorted(set(clases)):        # auto, bus y camión son la misma clase: un solo recuadro por vehículo
        idx = [i for i, x in enumerate(clases) if x == c]
        for k in np.array(cv2.dnn.NMSBoxes(cajas[idx].tolist(), conf[idx].tolist(), CONFIANZA, SOLAPE)).flatten():
            x, y, w, h = cajas[idx[k]]
            x0, y0, x1, y1 = max(0.0, x / ancho), max(0.0, y / alto), min(1.0, (x + w) / ancho), min(1.0, (y + h) / alto)
            out.append([c, round(float(conf[idx[k]]), 2), *(round(float(v), 4) for v in (x0, y0, x1 - x0, y1 - y0))])
    return out


class Detector:
    def __init__(self, ruta, hilos=4):
        import onnxruntime as ort
        op = ort.SessionOptions()
        op.intra_op_num_threads = hilos
        op.add_session_config_entry("session.intra_op.allow_spinning", "0")     # no gastar CPU entre análisis
        self.red = ort.InferenceSession(ruta, op, providers=["CPUExecutionProvider"])
        self.entrada = self.red.get_inputs()[0].name

    def __call__(self, img):
        tensor, escala = preparar(img)
        return interpretar(self.red.run(None, {self.entrada: tensor})[0][0], escala, img.shape[1], img.shape[0])


# ------------------------------------------------------------------ cámaras
def contar(cajas):
    return {c: sum(1 for x in cajas if x[0] == c) for c in ITEMS}


class Resultados:
    """Últimos recuadros de una cámara y máximos del periodo que se envía a Zabbix."""

    def __init__(self):
        self.lock = threading.Lock()
        self.cuadros = deque()
        self.periodo = []

    def agregar(self, t, cajas):
        with self.lock:
            self.cuadros.append({"t": round(t, 3), "cajas": cajas})
            while self.cuadros[0]["t"] < t - MEMORIA_S:
                self.cuadros.popleft()
            self.periodo.append(contar(cajas))

    def desde(self, t, ahora):
        with self.lock:
            activa = bool(self.cuadros) and ahora - self.cuadros[-1]["t"] < SIN_VIDEO_S
            return {"activa": activa, "cuadros": [c for c in self.cuadros if c["t"] > t]}

    def cerrar_periodo(self, segundos):
        with self.lock:
            p, self.periodo = self.periodo, []
        if not p:
            return {"csc.ia.estado": 0, "csc.ia.fps": 0.0}       # sin video no se inventan conteos en cero
        return {"csc.ia.estado": 1, "csc.ia.fps": round(len(p) / segundos, 2), **{k: max(x[c] for x in p) for c, k in ITEMS.items()}}


class Lector(threading.Thread):
    """Lee el flujo sin pausa y conserva solo el último cuadro, para analizar siempre la imagen actual."""

    def __init__(self, cam, url):
        super().__init__(daemon=True)
        self.cam, self.url, self.ultimo = cam, url, None

    def tomar(self):
        c, self.ultimo = self.ultimo, None
        return c

    def run(self):
        conectada = None
        while True:
            try:
                conectada = self._leer(conectada)
            except (cv2.error, ValueError, OSError) as e:      # el hilo no debe morir: se reintenta
                log(f"{self.cam}: error de lectura ({e}), se reintenta")
                conectada = False
            time.sleep(3)

    def _leer(self, conectada):
        """Lee hasta que el flujo se corta. Devuelve si la cámara estaba conectada al terminar."""
        cap = cv2.VideoCapture(self.url, cv2.CAP_FFMPEG, [cv2.CAP_PROP_OPEN_TIMEOUT_MSEC, 5000, cv2.CAP_PROP_READ_TIMEOUT_MSEC, 5000,
                                                             cv2.CAP_PROP_N_THREADS, 1])      # con más hilos el decodificador retiene ~1 s de video
        try:
            while True:
                ok, img = cap.read()
                if ok != conectada:
                    log(f"{self.cam}: {'recibiendo video' if ok else 'sin video, se reintenta'}")
                    conectada = ok
                if not ok:
                    return conectada
                self.ultimo = (time.time(), img)
        finally:
            cap.release()


# ------------------------------------------------------------------ salida
def crear_servidor(res, puerto=PUERTO):
    class Manejador(BaseHTTPRequestHandler):
        def do_GET(self):
            u = urlsplit(self.path)
            try:
                desde = float(parse_qs(u.query).get("desde", ["0"])[0])
            except ValueError:
                return self.send_error(400)
            if u.path != "/detecciones":
                return self.send_error(404)
            ahora = time.time()
            cuerpo = json.dumps({"ahora": ahora, "camaras": {c: r.desde(desde, ahora) for c, r in res.items()}}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *a):
            pass

    return ThreadingHTTPServer(("", puerto), Manejador)


def enviar(res, servidor, puerto):
    previo = time.time()
    while True:
        time.sleep(ENVIO_S)
        ahora = time.time()
        datos = {c: r.cerrar_periodo(ahora - previo) for c, r in res.items()}
        previo = ahora
        try:
            ok, mal = send(servidor, puerto, [(c, k, v, int(ahora)) for c, d in datos.items() for k, v in d.items()])
        except (OSError, ValueError, TypeError) as e:      # el hilo no debe morir: se reintenta en el próximo envío
            log(f"no se pudo enviar a {servidor}: {e}")
            continue
        log(f"valores {ok} ok / {mal} rechazados · " + " · ".join(
            f"{c} {d['csc.ia.personas']}p {d['csc.ia.bicicletas']}b {d['csc.ia.vehiculos']}v" if d["csc.ia.estado"] else f"{c} sin video" for c, d in datos.items()))


def main():
    detector = Detector(os.environ.get("MODELO", "/modelo/yolox_s.onnx"))
    base = os.environ.get("RTSP_URL", "rtsp://mediamtx:8554")
    res = {c: Resultados() for c in CAMARAS_IA}
    lectores = [Lector(c, f"{base}/{c}") for c in CAMARAS_IA]
    for x in lectores:
        x.start()
    threading.Thread(target=crear_servidor(res).serve_forever, daemon=True).start()
    threading.Thread(target=enviar, args=(res, os.environ.get("ZBX_SERVER", "proxy-csc"), int(os.environ.get("ZBX_PORT", "10051"))), daemon=True).start()
    intervalo = intervalo_analisis(os.environ.get("ANALITICA_INTERVALO_S"))
    log(f"analizando {len(res)} cámaras, un análisis cada {intervalo} s")
    while True:
        t0 = time.time()
        for x in lectores:
            cuadro = x.tomar()
            if cuadro:
                res[x.cam].agregar(cuadro[0], detector(cuadro[1]))
        time.sleep(max(0.01, intervalo - (time.time() - t0)))


if __name__ == "__main__":
    main()
