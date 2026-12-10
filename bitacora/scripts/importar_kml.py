"""Importa los sitios de cámara reales desde el KML de enlaces de fibra (NOLIMITS) y los convierte en nodos tipo arreglo.

Uso: python3 -I scripts/importar_kml.py "<ENLACES DE FIBRA NOLIMITS.kml>" src/data/camaras-ibarra.json [<sesión FibraPlan para calles y zonas>]

- Puntos de cámara: P_CAM_D_*, P_CAM_S_*, IBA-nn-DOMO, IBA-UE-*, CAMARA n (el resto del KML es planta de fibra).
- Puntos a ≤15 m (o con el mismo nombre a ≤60 m) se unen en un sitio (p. ej. P_CAM_S_155 + IBA-155-DOMO, o el mismo poste en dos capas).
- Cada sitio = 1 domo PTZ + 3 fijas a 120° (360°). El KML no trae tipo ni ángulo: el azimut de la fija 1 se alinea
  con la calle OSM más cercana (≤40 m) o, si no hay, con la ruta de fibra más cercana (≤80 m); si no, 0°.
- Tipos posibles: PTZ, Fija y LPR (no hay térmicas). Supuesto: la fija 1 es LPR en 1 de cada 3 sitios sobre vía principal.
- Zona: la del nodo de planificación más cercano (≤1,2 km) o «Parroquias rurales».
"""
import json, math, re, sys
import xml.etree.ElementTree as ET

kml, salida = sys.argv[1], sys.argv[2]
ses_dir = sys.argv[3] if len(sys.argv) > 3 else None
r = ET.parse(kml).getroot()
K = '{%s}' % r.tag.split('}')[0].strip('{')
nom = lambda e: ((e.find(K + 'name').text or '') if e.find(K + 'name') is not None else '').strip()
KX, KY = 111320 * math.cos(math.radians(0.35)), 110540

def clase(n):
    N = n.upper()
    if N.startswith('P_CAM_D'): return 0
    if N.startswith('P_CAM_S'): return 1
    if re.match(r'IBA-\d+-DOMO', N): return 2
    if N.startswith('IBA-UE'): return 3
    if re.match(r'CAMARA\s*\d+', N): return 4
    return None

puntos, rutas = [], []
for p in r.iter(K + 'Placemark'):
    pt, ln = p.find('.//' + K + 'Point'), p.find('.//' + K + 'LineString')
    if pt is not None:
        n = nom(p)
        if clase(n) is None: continue
        lon, lat = [float(v) for v in pt.find(K + 'coordinates').text.strip().split(',')[:2]]
        puntos.append({'nombre': n.split('/')[0].strip(), 'clase': clase(n), 'lat': lat, 'lon': lon})
    elif ln is not None:
        c = [[float(v) for v in t.split(',')[:2]] for t in ln.find(K + 'coordinates').text.split()]
        rutas += [(a[0] * KX, a[1] * KY, b[0] * KX, b[1] * KY, 'fibra') for a, b in zip(c, c[1:])]

# unir puntos a ≤15 m
dist = lambda a, b: math.hypot((a['lon'] - b['lon']) * KX, (a['lat'] - b['lat']) * KY)
sitios = []
for x in sorted(puntos, key=lambda x: x['clase']):
    for s in sitios:
        # mismo poste: ≤15 m, o mismo nombre a ≤60 m (dibujado dos veces en capas distintas)
        if dist(x, s[0]) < 15 or (x['nombre'].upper() == s[0]['nombre'].upper() and dist(x, s[0]) < 60): s.append(x); break
    else: sitios.append([x])

calles, zonas = [], []
if ses_dir:
    osm = json.load(open(f'{ses_dir}/osm.json'))
    for rd in osm['roads']:
        if rd['geometry']['type'] != 'LineString': continue
        c = rd['geometry']['coordinates']
        calles += [(a[0] * KX, a[1] * KY, b[0] * KX, b[1] * KY, rd['tags'].get('highway', '')) for a, b in zip(c, c[1:])]
    zonas = [(p['lat'], p['lon'], p['name'].split(' · ')[1], p['kind']) for p in json.load(open(f'{ses_dir}/session.json'))['points']]

def cercano(segs, x, y):
    best = None
    for ax, ay, bx, by, tag in segs:
        dx, dy = bx - ax, by - ay
        t = max(0, min(1, ((x - ax) * dx + (y - ay) * dy) / ((dx * dx + dy * dy) or 1e-9)))
        d = math.hypot(x - ax - t * dx, y - ay - t * dy)
        if best is None or d < best[0]: best = (d, ax, ay, bx, by, tag, t)
    return best

az = lambda dx, dy: round((math.degrees(math.atan2(dx, dy)) + 360) % 360)
camaras = []
for s in sitios:
    rep = s[0]
    lat, lon = round(rep['lat'], 6), round(rep['lon'], 6)
    x, y = lon * KX, lat * KY
    via, a0 = '', 0
    for segs, lim in ((calles, 40), (rutas, 80)):
        b = cercano(segs, x, y) if segs else None
        if b and b[0] <= lim:
            d, ax, ay, bx, by, via, t = b
            a0 = az(bx - ax, by - ay) if t < 0.5 else az(ax - bx, ay - by)
            break
    zona, ambito = 'Parroquias rurales', 'rural'
    if zonas:
        dz = min(zonas, key=lambda z: math.hypot((z[1] - lon) * KX, (z[0] - lat) * KY))
        if math.hypot((dz[1] - lon) * KX, (dz[0] - lat) * KY) <= 1200: zona, ambito = dz[2], dz[3]
    nodo = re.sub(r'\s+', '_', rep['nombre'].upper())
    otros = sorted({m['nombre'] for m in s} - {rep['nombre']})
    n = int(re.findall(r'\d+', nodo)[0]) if re.findall(r'\d+', nodo) else 0
    lpr = via in ('primary', 'trunk') and n % 3 == 0
    comun = {'nodo': nodo, 'sitio': zona, 'ambito': ambito, 'lat': lat, 'lon': lon, 'via': via or None, 'alias': otros}
    camaras.append({'codigo': f'{nodo}-P', 'posicion': 'PTZ', 'tipo': 'Domo PTZ', 'azimut': a0, 'fov': 360, **comun})
    for k in range(3):
        es_lpr = lpr and k == 0
        camaras.append({'codigo': f'{nodo}-F{k+1}', 'posicion': f'F{k+1}', 'tipo': 'Lectura de placas' if es_lpr else 'Fija',
                        'azimut': (a0 + 120 * k) % 360, 'fov': 35 if es_lpr else 120, **comun})

codigos = [c['codigo'] for c in camaras]
assert len(codigos) == len(set(codigos)), 'códigos de cámara duplicados: ' + str([k for k in set(codigos) if codigos.count(k) > 1][:5])
json.dump(camaras, open(salida, 'w'), ensure_ascii=False, indent=0)
import collections
print(f'{len(puntos)} puntos de cámara → {len(sitios)} sitios → {len(camaras)} cámaras')
print('zonas:', collections.Counter(c['sitio'] for c in camaras if c['posicion'] == 'PTZ').most_common())
print('ángulo desde:', collections.Counter('calle' if c['via'] and c['via'] != 'fibra' else 'fibra' if c['via'] == 'fibra' else 'sin referencia' for c in camaras if c['posicion'] == 'PTZ'))
print('tipos:', collections.Counter(c['tipo'] for c in camaras))
