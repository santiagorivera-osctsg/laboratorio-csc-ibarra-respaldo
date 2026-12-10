"""Marca OSC para los documentos del laboratorio: franja con el degradado de marca, logo horizontal, títulos en azul
OSC y un código QR de verificación (firmado) que se repite en cada página impresa."""
import base64
import os

import verificacion

AZUL, MAGENTA = "#000086", "#ff0057"
LOGO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "marca", "osc-logo.png")


def _logo():
    with open(LOGO, "rb") as f:
        return "data:image/png;base64," + base64.b64encode(f.read()).decode()


def qr_svg(texto):
    import segno
    return segno.make(texto, error="m").svg_inline(scale=3, border=1, dark=AZUL)


def css():
    """Va al final del <style> del documento: reemplaza la paleta y agrega franja y pie de verificación."""
    return f"""
:root{{--azul:{AZUL};--acento:{AZUL}}}
.franja-osc{{height:8px;background:linear-gradient(90deg,{AZUL},{MAGENTA})}}
header{{background:#fff;color:var(--txt);border:1px solid var(--borde);display:flex;gap:24px;align-items:center}}
header h1{{color:{AZUL}}}header p{{opacity:1;color:var(--muted)}}header .badge{{background:#EEF0FB;color:{AZUL}}}
header img.logo-osc{{height:48px;width:auto;flex:none}}
.verif-osc{{display:flex;gap:14px;align-items:center;margin-top:28px;padding:12px 16px;border:1px solid var(--borde);border-radius:12px;background:#fff;font-size:12px;color:var(--muted)}}
.verif-osc svg{{width:84px;height:84px;flex:none}}.verif-osc b{{color:{AZUL}}}
table.pagina-osc{{width:100%;border-collapse:collapse}}table.pagina-osc>thead>tr>td,table.pagina-osc>tfoot>tr>td,table.pagina-osc>tbody>tr>td{{padding:0;border:0}}
.franja-osc{{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
@page{{size:A4;margin:8mm 10mm 8mm}}
@media print{{
  .franja-osc{{margin-bottom:6mm}}
  .verif-osc{{margin:6mm 0 0;border:0;border-top:1px solid var(--borde);border-radius:0;padding:6px 0}}
  .verif-osc svg{{width:64px;height:64px}}
  .wrap{{padding:0;max-width:none}}
}}"""


def cabecera_logo():
    return f'<img class="logo-osc" src="{_logo()}" alt="OSC Top Solutions Group">'


def inicio(doc_id):
    """Abre la tabla de página: el navegador repite thead (franja) y tfoot (QR) en cada hoja impresa."""
    return (f'<table class="pagina-osc"><thead><tr><td><div class="franja-osc"></div></td></tr></thead>'
            f'<tfoot><tr><td>{pie(doc_id)}</td></tr></tfoot><tbody><tr><td>')


def fin():
    return "</td></tr></tbody></table>"


def pie(doc_id):
    enlace = verificacion.url(doc_id)
    return (f'<div class="verif-osc">{qr_svg(enlace)}<div><b>OSC Top Solutions Group</b> · Documento {doc_id}<br>'
            f'Verifique su autenticidad escaneando el código o en {enlace.split("/v/")[0]}/v/…</div></div>')
