"""Verificación de documentos con marca OSC: firma (HMAC) del código QR y página pública que muestra emisor, estado y
huella del PDF, sin su contenido.

    python verificacion.py                       # servidor de verificación (puerto 8097), detrás del mosaico en /v/
    python verificacion.py registrar <pdf> <id>  # guarda la huella SHA-256 del PDF ya generado

El registro vive en reportes/registro.json. La clave de firma es VERIFICACION_CLAVE (.env, fuera de git).
"""
import base64
import hashlib
import hmac
import html
import json
import os
import re
import sys
import threading
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PUERTO = 8097
EMISOR = "OSC Top Solutions Group"
REPORTES = os.environ.get("REPORTES", os.path.join(os.path.dirname(os.path.abspath(__file__)), "reportes"))
REGISTRO = os.path.join(REPORTES, "registro.json")
URL_BASE = os.environ.get("VERIFICACION_URL", "http://localhost:8090/v/")
FIRMA_BYTES = 12
_bloqueo = threading.Lock()


def _clave():
    clave = os.environ.get("VERIFICACION_CLAVE", "")
    if not clave:
        raise RuntimeError("falta VERIFICACION_CLAVE: sin clave no se puede firmar ni verificar")
    return clave.encode()


def _b64(b):
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def firmar(doc_id):
    """Token del QR: el id del documento y su firma HMAC-SHA256 truncada."""
    firma = hmac.new(_clave(), doc_id.encode(), hashlib.sha256).digest()[:FIRMA_BYTES]
    return f"{_b64(doc_id.encode())}.{_b64(firma)}"


def comprobar(token):
    """Devuelve el id si la firma es válida; si no, None."""
    m = re.fullmatch(r"([A-Za-z0-9_-]{4,120})\.([A-Za-z0-9_-]{8,40})", token or "")
    if not m:
        return None
    try:
        doc_id = base64.urlsafe_b64decode(m[1] + "=" * (-len(m[1]) % 4)).decode()
    except (ValueError, UnicodeDecodeError):
        return None
    return doc_id if hmac.compare_digest(firmar(doc_id), token) else None


def url(doc_id):
    return URL_BASE + firmar(doc_id)


def leer_registro():
    try:
        with open(REGISTRO, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def registrar(doc_id, **datos):
    with _bloqueo:
        reg = leer_registro()
        reg[doc_id] = {**reg.get(doc_id, {}), **datos}
        os.makedirs(REPORTES, exist_ok=True)
        tmp = REGISTRO + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(reg, f, ensure_ascii=False, indent=2)
        os.replace(tmp, REGISTRO)


def huella(ruta):
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(65536), b""):
            h.update(bloque)
    return h.hexdigest()


# ------------------------------------------------------------------ página pública
ESTILO = """body{margin:0;font:16px/1.5 system-ui,-apple-system,Segoe UI,sans-serif;background:#f4f5fa;color:#1c2430}
.franja{height:8px;background:linear-gradient(90deg,#000086,#ff0057)}main{max-width:560px;margin:40px auto;padding:0 16px}
.tarjeta{background:#fff;border:1px solid #e3e6ef;border-radius:12px;padding:28px}h1{color:#000086;font-size:22px;margin:0 0 4px}
.estado{display:inline-block;margin:16px 0;padding:6px 14px;border-radius:20px;font-weight:700}
.ok{background:#e3f6ec;color:#16794a}.mal{background:#fde7e7;color:#b42318}dl{margin:0}dt{color:#5b6475;font-size:14px;margin-top:12px}
dd{margin:2px 0 0;overflow-wrap:anywhere}code{font-size:13px}p.nota{color:#5b6475;font-size:14px;margin-top:20px}"""


def pagina(token):
    doc_id = comprobar(token)
    datos = leer_registro().get(doc_id) if doc_id else None
    if not doc_id:
        estado, clase, filas = "Firma no válida: este código no fue emitido por OSC", "mal", []
    elif not datos:
        estado, clase, filas = "Documento no registrado", "mal", [("Identificador", doc_id)]
    else:
        estado, clase = "Documento auténtico", "ok"
        filas = [("Emisor", EMISOR), ("Documento", datos.get("documento", "")), ("Identificador", doc_id),
                 ("Emitido", datos.get("emitido", "")), ("Huella SHA-256 del PDF", datos.get("huella", "pendiente"))]
    dl = "".join(f"<dt>{html.escape(k)}</dt><dd>{'<code>' if 'Huella' in k else ''}{html.escape(str(v))}{'</code>' if 'Huella' in k else ''}</dd>"
                 for k, v in filas)
    return (f'<!doctype html><html lang="es"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<title>Verificación de documento · OSC</title><style>{ESTILO}</style></head><body><div class="franja"></div><main><div class="tarjeta">'
            f'<h1>Verificación de documento</h1><div>OSC Top Solutions Group</div><div class="estado {clase}">{html.escape(estado)}</div>'
            f'<dl>{dl}</dl><p class="nota">Esta página confirma el origen del documento y su huella. No muestra su contenido. '
            f'Compare la huella con la del archivo que recibió (por ejemplo, <code>shasum -a 256 archivo.pdf</code>).</p></div></main></body></html>')


def crear_servidor(puerto=PUERTO):
    class Manejador(BaseHTTPRequestHandler):
        def do_GET(self):
            m = re.fullmatch(r"/v/([^/?#]+)", self.path)
            cuerpo = pagina(m[1] if m else "").encode()
            self.send_response(200 if m else 404)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Cache-Control", "no-store")
            self.send_header("Content-Security-Policy", "default-src 'none'; style-src 'unsafe-inline'")
            self.send_header("Content-Length", str(len(cuerpo)))
            self.end_headers()
            self.wfile.write(cuerpo)

        def log_message(self, *a):
            pass

    return ThreadingHTTPServer(("", puerto), Manejador)


def main(argv):
    if len(argv) == 3 and argv[0] == "registrar":
        ruta, doc_id = argv[1], argv[2]
        registrar(doc_id, huella=huella(ruta), pdf=os.path.basename(ruta))
        print(f"[verificación] {doc_id} · SHA-256 {huella(ruta)}")
        return 0
    _clave()
    print(f"[verificación] escuchando en {PUERTO} · registro {REGISTRO}", flush=True)
    crear_servidor().serve_forever()
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))


__all__ = ["firmar", "comprobar", "url", "registrar", "huella", "datetime"]
