"""Importa el «Inventario Georeferenciado.xlsx» (hoja Entidades Publicas) como base oficial de cámaras.

Uso: python3 -I scripts/importar_inventario.py <Inventario Georeferenciado.xlsx> src/data [--previa camaras-kml.json] [--reporte diferencias.csv]
(antes: python3 -I scripts/importar_barrios.py … → src/data/barrios-ibarra.json)

Genera src/data/camaras-ibarra.json: cámaras con coordenadas EXACTAS del inventario (sin redondear), barrio, zona,
dirección, referencia, propietario, analítica, marca/modelo y si la cámara tiene megáfono.
- Barrio y zona: polígono de la delimitación barrial (barrios-ibarra.json) que contiene el poste. Fuera de los
  polígonos (parroquias rurales y periferia) se usan BARRIO y PARROQUIA del inventario.
- --reporte escribe los postes cuyo barrio del inventario no coincide con el polígono.

- Nodo = poste (misma coordenada). Se nombra con el prefijo del código de su PTZ (IBA-035), o de la primera cámara.
- Posición: DOMO → PTZ, FIJAn → Fn, LPRn → Ln.
- El inventario no trae azimut: se reutiliza el del poste más cercano de la base anterior (KML, ≤80 m) y su tipo de vía;
  las fijas/LPR se reparten a +120° entre sí. Sin vecino: 0°, 120°, 240°.
- No se copian IP, serial ni firmware: el JSON va dentro del bundle web.
"""
import json, math, re, sys, unicodedata
from collections import OrderedDict, defaultdict

import csv
import openpyxl

src, out_dir = sys.argv[1], sys.argv[2].rstrip("/")
RURALES = {"SAN ANTONIO", "AMBUQUI", "LA ESPERANZA", "SALINAS", "LITA", "ANGOCHAGUA", "LA CAROLINA"}
norm = lambda s: unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().strip().upper()
txt = lambda v: re.sub(r"\s+", " ", str(v)).strip() if v not in (None, "") else ""
titulo = lambda s: " ".join(w.capitalize() if len(w) > 2 or i == 0 else w.lower() for i, w in enumerate(s.lower().split()))

ws = openpyxl.load_workbook(src, data_only=True).worksheets[0]
filas = [r for r in ws.iter_rows(values_only=True) if any(v is not None for v in r)]
cab = [norm(c) for c in filas[0]]
col = lambda nombre: cab.index(nombre)
I = {k: col(k) for k in ["CODIGO", "TIPO CAMARA", "ANALITICA", "DIRECCION", "LATITUD", "LONGITUD", "PARROQUIA", "BARRIO",
                          "SECTOR / REFERENCIA", "ENTIDADES / PROPIETARIO", "MARCA", "MODELO", "MEGAFONO", "ESTADO"]}

# delimitación barrial oficial (polígonos WGS84)
try:
    POLIGONOS = json.load(open(f"{out_dir}/barrios-ibarra.json"))["features"]
except FileNotFoundError:
    POLIGONOS = []
def _dentro(x, y, anillo):
    c, j = False, len(anillo) - 1
    for i in range(len(anillo)):
        (xi, yi), (xj, yj) = anillo[i], anillo[j]
        if (yi > y) != (yj > y) and x < (xj - xi) * (y - yi) / (yj - yi) + xi: c = not c
        j = i
    return c
def poligono(lat, lon):
    for f in POLIGONOS:
        r = f["geometry"]["coordinates"]
        if _dentro(lon, lat, r[0]) and not any(_dentro(lon, lat, h) for h in r[1:]): return f["properties"]
    return None

# base anterior (KML) para heredar azimut y tipo de vía
# (--previa <json>: base KML anterior; p. ej. git show <commit>:src/data/camaras-ibarra.json)
try:
    previas = json.load(open(sys.argv[sys.argv.index("--previa") + 1] if "--previa" in sys.argv else f"{out_dir}/camaras-ibarra.json"))
    previas = [c for c in previas if c.get("posicion") in ("F1", "PTZ") and "barrio" not in c]
except FileNotFoundError:
    previas = []
def metros(a, b):
    return math.hypot((a[0] - b[0]) * 110540, (a[1] - b[1]) * 111320 * math.cos(math.radians(a[0])))
def vecino(lat, lon):
    f1 = [c for c in previas if c["posicion"] == "F1"]
    mejor = min(f1, key=lambda c: metros((lat, lon), (c["lat"], c["lon"])), default=None)
    return mejor if mejor and metros((lat, lon), (mejor["lat"], mejor["lon"])) <= 80 else None

postes: "OrderedDict[tuple, list]" = OrderedDict()
for r in filas[1:]:
    codigo = txt(r[I["CODIGO"]])
    if not codigo or r[I["LATITUD"]] in (None, ""): continue
    lat, lon = float(r[I["LATITUD"]]), float(r[I["LONGITUD"]])
    postes.setdefault((lat, lon), []).append(r)

def pos(r):
    m = re.search(r"-(DOMO|DOM|PTZ|FIJA|LPR)(\d*)", txt(r[I["CODIGO"]]).upper())
    if not m or m.group(1) in ("DOMO", "DOM", "PTZ") or norm(r[I["TIPO CAMARA"]]) == "PTZ": return "PTZ"
    return ("L" if m.group(1) == "LPR" else "F") + (m.group(2) or "1")

camaras, sin_vecino, diferencias, dentro_poligono = [], 0, [], 0
for (lat, lon), rs in postes.items():
    rs.sort(key=lambda r: ({"P": 0, "F": 1, "L": 2}[pos(r)[0]], txt(r[I["CODIGO"]])))
    base = next((r for r in rs if pos(r) == "PTZ"), rs[0])
    m = re.match(r"^(.*?)-(DOMO|DOM|PTZ|FIJA|LPR)", txt(base[I["CODIGO"]]).upper())
    nodo = m.group(1) if m else txt(base[I["CODIGO"]])
    v = vecino(lat, lon)
    sin_vecino += v is None
    az0 = v["azimut"] if v else 0
    inv_barrio, inv_zona = titulo(txt(base[I["BARRIO"]])), titulo(txt(base[I["PARROQUIA"]]))
    pg = poligono(lat, lon)
    barrio, zona = (pg["barrio"], pg["zona"]) if pg else (inv_barrio, inv_zona)
    if pg and norm(pg["barrio"]) != norm(inv_barrio):
        diferencias.append([nodo, lat, lon, inv_barrio, inv_zona, pg["barrio"], pg["zona"]])
    dentro_poligono += pg is not None
    for r in rs:
        p = pos(r)
        k = int(p[1:] or 1) - 1 if p != "PTZ" else 0
        tipo = "Domo PTZ" if p == "PTZ" else "Lectura de placas" if p[0] == "L" else "Fija"
        camaras.append({
            "codigo": txt(r[I["CODIGO"]]), "nodo": nodo, "posicion": p, "tipo": tipo,
            "sitio": zona, "barrio": barrio,
            "ambito": "rural" if norm(r[I["PARROQUIA"]]) in RURALES else "urbano",
            "lat": lat, "lon": lon,
            "azimut": 0 if p == "PTZ" else round(az0 + 120 * k) % 360, "fov": 360 if p == "PTZ" else 35 if p[0] == "L" else 120,
            "via": v.get("via") if v else None, "alias": [],
            "direccion": txt(r[I["DIRECCION"]]), "referencia": txt(r[I["SECTOR / REFERENCIA"]]),
            "propietario": txt(r[I["ENTIDADES / PROPIETARIO"]]), "analitica": txt(r[I["ANALITICA"]]),
            "modelo": " ".join(x for x in (txt(r[I["MARCA"]]), txt(r[I["MODELO"]])) if x),
            "megafono": bool(txt(r[I["MEGAFONO"]])),
        })


json.dump(camaras, open(f"{out_dir}/camaras-ibarra.json", "w"), ensure_ascii=False, indent=0)
if "--reporte" in sys.argv:
    with open(sys.argv[sys.argv.index("--reporte") + 1], "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh, delimiter=";")
        w.writerow(["Nodo", "Latitud", "Longitud", "Barrio inventario", "Parroquia inventario", "Barrio delimitación", "Zona delimitación"])
        w.writerows(diferencias)
print(f"{len(postes)} postes · {len(camaras)} cámaras · {len({c['barrio'] for c in camaras})} barrios · "
      f"{len({c['nodo'] for c in camaras if c['megafono']})} postes con megáfono · {sin_vecino} sin azimut heredado · "
      f"{dentro_poligono} postes dentro de la delimitación barrial · {len(diferencias)} con barrio distinto al inventario")
