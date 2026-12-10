"""Importa la base real de cámaras (CSV o XLSX) y la agrupa en nodos por coordenada idéntica.

Uso: python3 -I scripts/importar_camaras_base.py <archivo.csv|.xlsx> src/data/camaras-ibarra.json [--hoja NOMBRE]
Columnas reconocidas (encabezado, sin distinguir mayúsculas ni tildes):
  código/codigo/id/cámara · latitud/lat · longitud/lon · tipo (PTZ, fija, LPR) · azimut/ángulo/orientación · fov/apertura · zona/sector/sitio · nodo/poste
- Cámaras con la misma coordenada (6 decimales) forman un nodo; si hay columna «nodo» se usa esa.
- Si falta el azimut de las fijas de un nodo, se reparten en partes iguales (3 fijas → 0°, 120°, 240°).
- FOV por defecto: PTZ 360°, fija 360°/n.º de fijas del nodo.
"""
import csv, json, sys, unicodedata
from collections import OrderedDict

src, out = sys.argv[1], sys.argv[2]
hoja = sys.argv[sys.argv.index("--hoja") + 1] if "--hoja" in sys.argv else None
norm = lambda s: unicodedata.normalize("NFKD", str(s or "")).encode("ascii", "ignore").decode().strip().lower()

if src.lower().endswith((".xlsx", ".xlsm")):
    import openpyxl
    wb = openpyxl.load_workbook(src, data_only=True, read_only=True)
    ws = wb[hoja] if hoja else wb.worksheets[0]
    filas = [list(r) for r in ws.iter_rows(values_only=True)]
else:
    with open(src, newline="", encoding="utf-8-sig") as f:
        muestra = f.read(4096); f.seek(0)
        filas = list(csv.reader(f, delimiter=";" if muestra.count(";") > muestra.count(",") else ","))
cab = [norm(c) for c in filas[0]]
def col(*nombres):
    for i, c in enumerate(cab):
        if any(c == n or c.startswith(n) for n in nombres): return i
    return None
iC, iLat, iLon = col("codigo", "id", "camara"), col("latitud", "lat"), col("longitud", "lon", "lng")
iT, iAz, iF, iZ, iN = col("tipo"), col("azimut", "angulo", "orientacion", "rumbo"), col("fov", "apertura"), col("zona", "sector", "sitio"), col("nodo", "poste", "arreglo")
if None in (iC, iLat, iLon): sys.exit(f"Faltan columnas obligatorias (código, latitud, longitud). Encabezado: {filas[0]}")

nodos: "OrderedDict[str, list]" = OrderedDict()
for r in filas[1:]:
    if not r or r[iC] in (None, "") or r[iLat] in (None, ""): continue
    lat, lon = round(float(str(r[iLat]).replace(",", ".")), 6), round(float(str(r[iLon]).replace(",", ".")), 6)
    clave = str(r[iN]).strip() if iN is not None and r[iN] not in (None, "") else f"{lat:.6f},{lon:.6f}"
    tipo_txt = norm(r[iT]) if iT is not None else ""
    tipo = "Domo PTZ" if "ptz" in tipo_txt or "domo" in tipo_txt else "Lectura de placas" if "lpr" in tipo_txt or "placa" in tipo_txt else "Fija"  # solo PTZ, Fija y LPR
    nodos.setdefault(clave, []).append({"codigo": str(r[iC]).strip(), "lat": lat, "lon": lon, "tipo": tipo,
        "azimut": None if iAz is None or r[iAz] in (None, "") else int(float(str(r[iAz]).replace(",", "."))) % 360,
        "fov": None if iF is None or r[iF] in (None, "") else int(float(str(r[iF]).replace(",", "."))),
        "sitio": str(r[iZ]).strip() if iZ is not None and r[iZ] else "Sin zona"})

camaras = []
for n, (clave, cams) in enumerate(nodos.items(), 1):
    nodo = clave if not clave[0].isdigit() and not clave.startswith("-") else f"NODO-{n:03d}"
    fijas = [c for c in cams if c["tipo"] != "Domo PTZ"]
    for k, c in enumerate(fijas):
        if c["azimut"] is None: c["azimut"] = round(360 * k / max(1, len(fijas)))
        if c["fov"] is None: c["fov"] = round(360 / max(1, len(fijas)))
    kf = 0
    for c in cams:
        if c["tipo"] == "Domo PTZ": c["posicion"], c["fov"], c["azimut"] = "PTZ", c["fov"] or 360, c["azimut"] or 0
        else: kf += 1; c["posicion"] = f"F{kf}"
        camaras.append({**c, "nodo": nodo, "ambito": "rural" if "rural" in norm(c["sitio"]) else "urbano"})

json.dump(camaras, open(out, "w"), ensure_ascii=False, indent=0)
print(f"{len(nodos)} nodos · {len(camaras)} cámaras → {out}")
