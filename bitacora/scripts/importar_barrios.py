"""Convierte la delimitación barrial oficial de Ibarra (GeoJSON en UTM 17S, EPSG:32717) a WGS84 para la app.

Uso: python3 -I scripts/importar_barrios.py <delimitacion_barrial_Ibarra.json> src/data/barrios-ibarra.json

- 148 polígonos de barrios/comunidades de las 5 parroquias urbanas (DPA 2021).
- Zona = parroquia, con el nombre corto que usa el Inventario Georeferenciado (SAGRARIO → El Sagrario,
  GUAYAQUIL DE ALPACHACA → Alpachaca, LA DOLOROSA DE PRIORATO → Priorato).
- Coordenadas simplificadas (Douglas-Peucker, 1,5 m) y redondeadas a 6 decimales (~0,1 m) para aligerar el bundle.
Sin dependencias: la proyección inversa UTM se calcula aquí (WGS84, zona 17, hemisferio sur).
"""
import json, math, sys

src, out = sys.argv[1], sys.argv[2]
ZONA = {"SAGRARIO": "El Sagrario", "SAN FRANCISCO": "San Francisco", "CARANQUI": "Caranqui",
        "GUAYAQUIL DE ALPACHACA": "Alpachaca", "LA DOLOROSA DE PRIORATO": "Priorato"}
titulo = lambda s: " ".join(w.capitalize() if len(w) > 2 or i == 0 else w.lower() for i, w in enumerate(s.lower().split()))

A, F = 6378137.0, 1 / 298.257223563
E2 = F * (2 - F); EP2 = E2 / (1 - E2); K0 = 0.9996
def utm_a_wgs84(x, y, zona=17, sur=True):
    x -= 500000.0
    if sur: y -= 10000000.0
    m = y / K0
    mu = m / (A * (1 - E2 / 4 - 3 * E2**2 / 64 - 5 * E2**3 / 256))
    e1 = (1 - math.sqrt(1 - E2)) / (1 + math.sqrt(1 - E2))
    p = (mu + (3 * e1 / 2 - 27 * e1**3 / 32) * math.sin(2 * mu) + (21 * e1**2 / 16 - 55 * e1**4 / 32) * math.sin(4 * mu)
         + (151 * e1**3 / 96) * math.sin(6 * mu) + (1097 * e1**4 / 512) * math.sin(8 * mu))
    c1, t1 = EP2 * math.cos(p)**2, math.tan(p)**2
    n1 = A / math.sqrt(1 - E2 * math.sin(p)**2)
    r1 = A * (1 - E2) / (1 - E2 * math.sin(p)**2) ** 1.5
    d = x / (n1 * K0)
    lat = p - (n1 * math.tan(p) / r1) * (d**2 / 2 - (5 + 3 * t1 + 10 * c1 - 4 * c1**2 - 9 * EP2) * d**4 / 24
                                          + (61 + 90 * t1 + 298 * c1 + 45 * t1**2 - 252 * EP2 - 3 * c1**2) * d**6 / 720)
    lon = (d - (1 + 2 * t1 + c1) * d**3 / 6 + (5 - 2 * c1 + 28 * t1 - 3 * c1**2 + 8 * EP2 + 24 * t1**2) * d**5 / 120) / math.cos(p)
    return math.degrees(lon) + (zona * 6 - 183), math.degrees(lat)

def simplificar(pts, tol):
    """Douglas-Peucker sobre coordenadas métricas (UTM)."""
    if len(pts) < 4: return pts
    (x1, y1), (x2, y2) = pts[0], pts[-1]
    dx, dy = x2 - x1, y2 - y1
    largo = math.hypot(dx, dy) or 1e-9
    i, dmax = 0, -1.0
    for k in range(1, len(pts) - 1):
        d = abs(dy * pts[k][0] - dx * pts[k][1] + x2 * y1 - y2 * x1) / largo if (dx or dy) else math.hypot(pts[k][0] - x1, pts[k][1] - y1)
        if d > dmax: i, dmax = k, d
    if dmax <= tol: return [pts[0], pts[-1]]
    return simplificar(pts[:i + 1], tol)[:-1] + simplificar(pts[i:], tol)

d = json.load(open(src))
crs = (d.get("crs") or {}).get("properties", {}).get("name", "")
if "32717" not in crs: sys.exit(f"Se esperaba EPSG:32717 y llegó {crs!r}")
features, antes, despues = [], 0, 0
for f in d["features"]:
    pr = f["properties"]
    anillos = []
    for anillo in f["geometry"]["coordinates"]:
        antes += len(anillo)
        s = simplificar([tuple(p[:2]) for p in anillo], 1.5)
        if len(s) < 4: s = [tuple(p[:2]) for p in anillo]
        despues += len(s)
        anillos.append([[round(c, 6) for c in utm_a_wgs84(x, y)] for x, y in s])
    features.append({"type": "Feature", "geometry": {"type": "Polygon", "coordinates": anillos},
                     "properties": {"barrio": titulo(pr["nam"].strip()), "zona": ZONA.get(pr["DPA_DESPAR"].strip(), titulo(pr["DPA_DESPAR"])),
                                    "tipo": titulo(pr.get("txt") or "Barrio"), "id": pr.get("id")}})
json.dump({"type": "FeatureCollection", "name": "Delimitación barrial de Ibarra (DPA 2021) · WGS84",
           "fuente": "delimitacion_barrial_Ibarra.json (EPSG:32717)", "features": features},
          open(out, "w"), ensure_ascii=False, separators=(",", ":"))
print(f"{len(features)} polígonos · vértices {antes} → {despues} → {out}")
