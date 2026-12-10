"""Importa los nodos (arreglos de cámaras) del proyecto «Videovigilancia Ibarra 145 nodos» (FibraPlan, solo lectura)
y calcula el azimut inicial de cada cámara alineándolo con la calle más cercana (OSM del mismo proyecto).

Uso: python3 -I scripts/importar_camaras.py <carpeta de la sesión FibraPlan> src/data/camaras-ibarra.json
El azimut es una estimación de partida (0° = norte, sentido horario); se ajusta en Catálogos › Cámaras.
"""
import json, math, sys

ses_dir, salida = sys.argv[1], sys.argv[2]
ses = json.load(open(f"{ses_dir}/session.json"))
osm = json.load(open(f"{ses_dir}/osm.json"))

VIALES = {"primary", "secondary", "tertiary", "trunk", "residential", "unclassified", "service"}
LAT0 = 0.35
KX = 111320 * math.cos(math.radians(LAT0))
KY = 110540

segs = []
for r in osm["roads"]:
    hw = r["tags"].get("highway")
    if hw not in VIALES or r["geometry"]["type"] != "LineString":
        continue
    c = r["geometry"]["coordinates"]
    for a, b in zip(c, c[1:]):
        segs.append((a[0] * KX, a[1] * KY, b[0] * KX, b[1] * KY, hw))


def mas_cercano(x, y):
    best = None
    for ax, ay, bx, by, hw in segs:
        dx, dy = bx - ax, by - ay
        L2 = dx * dx + dy * dy or 1e-9
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / L2))
        px, py = ax + t * dx, ay + t * dy
        d = math.hypot(x - px, y - py)
        if best is None or d < best[0]:
            best = (d, ax, ay, bx, by, hw, t)
    return best


def azimut(dx, dy):
    return (math.degrees(math.atan2(dx, dy)) + 360) % 360


# Cada nodo (punto del proyecto) es un arreglo de 4 cámaras: 1 domo PTZ + 3 fijas a 120° (cobertura 360°).
camaras = []
for p in ses["points"]:
    base, zona = p["id"].replace("CAM-", ""), p["name"].split(" · ")[1]
    x, y = p["lon"] * KX, p["lat"] * KY
    d, ax, ay, bx, by, hw, t = mas_cercano(x, y)
    a0 = round(azimut(bx - ax, by - ay) if t < 0.5 else azimut(ax - bx, ay - by))  # fija 1 mira a lo largo de la calle
    comun = {"nodo": f"NODO-{base}", "sitio": zona, "ambito": p["kind"], "lat": round(p["lat"], 6), "lon": round(p["lon"], 6), "via": hw}
    camaras.append({"codigo": f"CAM-{base}-P", "posicion": "PTZ", "tipo": "Domo PTZ", "azimut": a0, "fov": 360, **comun})
    # Tipos existentes: PTZ, Fija y LPR (no hay térmicas). Supuesto hasta tener la base real:
    # la fija 1 es LPR en el corredor rural y en 1 de cada 3 nodos sobre vías principales.
    n = int(base[-3:])
    lpr = zona == "Corredor rural" or (hw in ("primary", "trunk") and n % 3 == 0)
    for k in range(3):
        es_lpr = lpr and k == 0
        camaras.append({"codigo": f"CAM-{base}-F{k+1}", "posicion": f"F{k+1}", "tipo": "Lectura de placas" if es_lpr else "Fija",
                        "azimut": (a0 + 120 * k) % 360, "fov": 35 if es_lpr else 120, **comun})

json.dump(camaras, open(salida, "w"), ensure_ascii=False, indent=0)
print(len(ses["points"]), "nodos ·", len(camaras), "cámaras →", salida)
