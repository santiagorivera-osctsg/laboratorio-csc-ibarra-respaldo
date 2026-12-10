"""Genera escenas FICTICIAS referenciales (ilustraciones tipo cámara de videovigilancia) para la data sintética.

Uso: python3 -I scripts/generar_escenas.py public/escenas src/data/escenas-categoria.json src/data/catalogo-incidencias.json

- ~45 escenas × 2 variantes, 1280×720 JPEG, vista elevada de cámara, sin personas reconocibles.
- Todas llevan la marca «ESCENA REFERENCIAL · SINTÉTICA» para no confundirse con evidencia real.
- Asigna a cada categoría del catálogo (CAT-xxx) la escena correspondiente por reglas de palabras clave.
"""
import json, os, random, re, sys
from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageEnhance

OUT, MAPA, CAT = sys.argv[1], sys.argv[2], sys.argv[3]
os.makedirs(OUT, exist_ok=True)
W, H, HOR = 1280, 720, 250
try:
    FONT = ImageFont.truetype('/System/Library/Fonts/Supplemental/Arial Bold.ttf', 18)
except OSError:
    FONT = ImageFont.load_default()

# ───────────── primitivas ─────────────
def esc(y):  # escala por profundidad (perspectiva)
    return 0.25 + (y - HOR) / (H - HOR) * 1.05

def base(d, r, noche=False, rural=False, plaza=False):
    cielo = (70, 82, 110) if noche else (r.randint(150, 185), r.randint(185, 205), r.randint(215, 235))
    d.rectangle([0, 0, W, HOR], fill=cielo)
    if rural:
        d.polygon([(0, HOR), (W, HOR), (W, H), (0, H)], fill=(96, 128, 74))
        for _ in range(6):  # cerros
            x = r.randint(-200, W); d.ellipse([x, HOR - r.randint(60, 140), x + r.randint(300, 600), HOR + 120], fill=(84, 112, 70))
        d.polygon([(560, HOR), (720, HOR), (1000, H), (280, H)], fill=(118, 112, 104))
        return
    d.rectangle([0, HOR, W, H], fill=(170, 168, 160))  # veredas
    if plaza:
        d.polygon([(0, HOR), (W, HOR), (W, H), (0, H)], fill=(186, 170, 150))
        for i in range(0, W, 64):
            d.line([(i, H), (W / 2 + (i - W / 2) * 0.3, HOR)], fill=(170, 154, 136), width=2)
    else:
        d.polygon([(540, HOR), (740, HOR), (1180, H), (100, H)], fill=(96, 98, 102))  # calzada
        for k in range(8):  # línea central
            y1 = HOR + (H - HOR) * (k / 8) ** 1.4; y2 = HOR + (H - HOR) * ((k + 0.5) / 8) ** 1.4
            d.polygon([(640 - 2 * esc(y1), y1), (640 + 2 * esc(y1), y1), (640 + 5 * esc(y2), y2), (640 - 5 * esc(y2), y2)], fill=(235, 220, 120))
    x = 0  # edificios a ambos lados del horizonte
    while x < W:
        w = r.randint(70, 160); h = r.randint(70, 190)
        if 500 < x < 760 and not plaza: x += w; continue
        col = tuple(max(0, c - (40 if noche else 0)) for c in r.choice([(205, 190, 170), (180, 160, 140), (220, 210, 196), (170, 175, 180), (196, 120, 96)]))
        d.rectangle([x, HOR - h, x + w, HOR + 6], fill=col)
        for wy in range(HOR - h + 12, HOR - 10, 26):
            for wx in range(x + 10, x + w - 14, 24):
                d.rectangle([wx, wy, wx + 12, wy + 14], fill=(250, 230, 150) if noche and r.random() < .4 else (90, 110, 130))
        x += w + r.randint(0, 10)

def arbol(d, x, y, s=1.0):
    d.rectangle([x - 5 * s, y - 40 * s, x + 5 * s, y], fill=(95, 70, 50))
    d.ellipse([x - 32 * s, y - 95 * s, x + 32 * s, y - 30 * s], fill=(70, 120, 70))

def persona(d, x, y, r, col=None, s=None):
    s = s or esc(y)
    col = col or r.choice([(60, 80, 140), (150, 60, 60), (60, 120, 90), (110, 90, 70), (200, 160, 60), (90, 90, 100)])
    d.line([(x - 6 * s, y), (x - 3 * s, y - 34 * s)], fill=(50, 50, 60), width=max(2, int(6 * s)))
    d.line([(x + 6 * s, y), (x + 3 * s, y - 34 * s)], fill=(50, 50, 60), width=max(2, int(6 * s)))
    d.rounded_rectangle([x - 11 * s, y - 74 * s, x + 11 * s, y - 32 * s], radius=max(1, int(6 * s)), fill=col)
    d.ellipse([x - 8 * s, y - 92 * s, x + 8 * s, y - 75 * s], fill=(120, 95, 80))  # cabeza sin rasgos

def persona_suelo(d, x, y, r):
    s = esc(y)
    d.rounded_rectangle([x - 40 * s, y - 14 * s, x + 30 * s, y], radius=max(1, int(6 * s)), fill=(80, 80, 120))
    d.ellipse([x + 26 * s, y - 16 * s, x + 44 * s, y], fill=(120, 95, 80))

def auto(d, x, y, r, col=None, s=None, giro=0):
    s = s or esc(y)
    col = col or r.choice([(200, 40, 40), (40, 60, 160), (230, 230, 230), (40, 40, 40), (240, 200, 40), (120, 120, 130), (60, 130, 90)])
    w, h = 120 * s, 46 * s
    pts = [(x - w / 2, y - h * 0.55), (x + w / 2, y - h * 0.55), (x + w / 2, y), (x - w / 2, y)]
    if giro: pts = [(px + (py - y) * giro, py) for px, py in pts]
    d.polygon(pts, fill=col)
    d.polygon([(x - w * .3, y - h * .55), (x + w * .28, y - h * .55), (x + w * .2, y - h), (x - w * .22, y - h)], fill=tuple(int(c * .85) for c in col))
    d.polygon([(x - w * .2, y - h * .58), (x + w * .18, y - h * .58), (x + w * .13, y - h * .92), (x - w * .15, y - h * .92)], fill=(150, 185, 210))
    for wx in (x - w * .3, x + w * .3): d.ellipse([wx - 10 * s, y - 8 * s, wx + 10 * s, y + 10 * s], fill=(25, 25, 25))

def bus(d, x, y, r):
    s = esc(y); w, h = 230 * s, 90 * s
    d.rounded_rectangle([x - w / 2, y - h, x + w / 2, y], radius=max(1, int(8 * s)), fill=(60, 140, 200))
    for k in range(6): d.rectangle([x - w / 2 + 12 * s + k * 36 * s, y - h + 12 * s, x - w / 2 + 40 * s + k * 36 * s, y - h + 40 * s], fill=(160, 200, 225))
    for wx in (x - w * .32, x + w * .32): d.ellipse([wx - 13 * s, y - 10 * s, wx + 13 * s, y + 14 * s], fill=(25, 25, 25))

def moto(d, x, y, r, caida=False):
    s = esc(y)
    if caida:
        d.ellipse([x - 22 * s, y - 16 * s, x + 2 * s, y + 6 * s], fill=(20, 20, 20)); d.ellipse([x + 20 * s, y - 10 * s, x + 44 * s, y + 12 * s], fill=(20, 20, 20))
        d.line([(x - 10 * s, y - 5 * s), (x + 32 * s, y)], fill=(200, 40, 40), width=int(8 * s)); persona_suelo(d, x - 60 * s, y + 8 * s, r)
    else:
        for wx in (x - 22 * s, x + 22 * s): d.ellipse([wx - 12 * s, y - 12 * s, wx + 12 * s, y + 12 * s], fill=(20, 20, 20))
        d.line([(x - 20 * s, y - 10 * s), (x + 20 * s, y - 14 * s)], fill=(200, 40, 40), width=int(9 * s)); persona(d, x, y - 10 * s, r, s=s)

def ambulancia(d, x, y, r):
    s = esc(y); auto(d, x, y, r, col=(245, 245, 245), s=s * 1.2)
    d.rectangle([x - 8 * s, y - 40 * s, x + 8 * s, y - 14 * s], fill=(220, 30, 30)); d.rectangle([x - 18 * s, y - 32 * s, x + 18 * s, y - 22 * s], fill=(220, 30, 30))
    d.rectangle([x - 18 * s, y - 62 * s, x + 18 * s, y - 56 * s], fill=(30, 90, 230))

def patrullero(d, x, y, r):
    s = esc(y); auto(d, x, y, r, col=(235, 235, 240), s=s * 1.1)
    d.rectangle([x - 50 * s, y - 22 * s, x + 50 * s, y - 14 * s], fill=(30, 70, 160))
    d.rectangle([x - 16 * s, y - 56 * s, x - 2 * s, y - 50 * s], fill=(230, 30, 30)); d.rectangle([x + 2 * s, y - 56 * s, x + 16 * s, y - 50 * s], fill=(30, 90, 230))

def fuego(d, x, y, r, s=1.0, humo=True):
    if humo:
        for k in range(9):
            rr = (40 + k * 14) * s; cx = x + k * 12 * s; cy = y - 120 * s - k * 40 * s
            d.ellipse([cx - rr, cy - rr, cx + rr, cy + rr], fill=(110 + k * 6, 110 + k * 6, 112 + k * 6))
    for k in range(7):
        dx = r.randint(-60, 60) * s; h = r.randint(70, 150) * s
        d.polygon([(x + dx - 26 * s, y), (x + dx, y - h), (x + dx + 26 * s, y)], fill=(255, r.randint(90, 160), 20))
        d.polygon([(x + dx - 12 * s, y), (x + dx, y - h * .55), (x + dx + 12 * s, y)], fill=(255, 220, 80))

def cono(d, x, y):
    s = esc(y); d.polygon([(x - 10 * s, y), (x, y - 34 * s), (x + 10 * s, y)], fill=(250, 120, 20)); d.rectangle([x - 6 * s, y - 20 * s, x + 6 * s, y - 15 * s], fill=(250, 250, 250))

def contenedor(d, x, y, r, lleno=True):
    s = esc(y); d.rectangle([x - 50 * s, y - 60 * s, x + 50 * s, y], fill=(40, 110, 60))
    if lleno:
        for _ in range(14):
            bx = x + r.randint(-75, 75) * s; by = y - r.randint(0, 90) * s
            d.ellipse([bx - 14 * s, by - 12 * s, bx + 14 * s, by + 12 * s], fill=r.choice([(40, 40, 40), (90, 90, 90), (200, 200, 190), (60, 60, 120)]))

def puesto(d, x, y, r):
    s = esc(y); col = r.choice([(220, 60, 60), (60, 120, 220), (240, 180, 40)])
    d.rectangle([x - 45 * s, y - 40 * s, x + 45 * s, y], fill=(150, 110, 70)); d.polygon([(x - 55 * s, y - 40 * s), (x + 55 * s, y - 40 * s), (x + 45 * s, y - 70 * s), (x - 45 * s, y - 70 * s)], fill=col)

def banner(d, x, y, r):
    s = esc(y); d.rectangle([x - 70 * s, y - 110 * s, x + 70 * s, y - 70 * s], fill=r.choice([(240, 240, 240), (230, 200, 60), (200, 60, 60)]))
    d.line([(x - 70 * s, y - 110 * s), (x - 70 * s, y)], fill=(80, 60, 40), width=3); d.line([(x + 70 * s, y - 110 * s), (x + 70 * s, y)], fill=(80, 60, 40), width=3)

def agua(d, alto=170):
    d.rectangle([0, H - alto, W, H], fill=(70, 110, 140))
    for y in range(H - alto + 10, H, 22):
        for x in range(0, W, 90): d.arc([x, y, x + 60, y + 14], 0, 180, fill=(150, 185, 210), width=2)

def edificio(d, x, y, w, h, col=(200, 196, 188), noche=False):
    d.rectangle([x, y - h, x + w, y], fill=col)
    for wy in range(int(y - h + 16), int(y - 20), 34):
        for wx in range(int(x + 14), int(x + w - 20), 34): d.rectangle([wx, wy, wx + 18, wy + 20], fill=(250, 230, 150) if noche else (80, 100, 120))

def locales(d, r):
    for x in (120, 520, 920):
        d.rectangle([x, 380, x + 260, 640], fill=r.choice([(200, 190, 175), (180, 170, 150)]))
        d.rectangle([x + 20, 440, x + 240, 640], fill=(130, 130, 135))
        for yy in range(450, 640, 12): d.line([(x + 20, yy), (x + 240, yy)], fill=(110, 110, 115), width=2)

def barreras(d):
    for x in (440, 600, 760):
        d.rectangle([x, 560, x + 120, 600], fill=(240, 240, 240)); d.rectangle([x, 560, x + 40, 600], fill=(230, 60, 30))

def multitud(d, r, n=40, y0=420, y1=700, x0=150, x1=1130):
    for y in sorted(r.uniform(y0, y1) for _ in range(n)): persona(d, r.uniform(x0, x1), y, r)

def marca(img):
    d = ImageDraw.Draw(img, 'RGBA')
    t = 'ESCENA REFERENCIAL · SINTÉTICA · NO ES EVIDENCIA'
    tw = d.textlength(t, font=FONT)
    d.rectangle([W / 2 - tw / 2 - 10, H - 44, W / 2 + tw / 2 + 10, H - 18], fill=(0, 0, 0, 140))
    d.text((W / 2 - tw / 2, H - 41), t, fill=(255, 255, 255, 230), font=FONT)

# ───────────── escenas: (descripción, función de dibujo) ─────────────
def e_calle(d, r):
    base(d, r)
    for y in sorted(r.uniform(330, 690) for _ in range(6)): auto(d, r.uniform(300, 980), y, r)
def e_choque(d, r):
    base(d, r); auto(d, 560, 560, r, giro=.25); auto(d, 650, 580, r, giro=-.3)
    for x in range(520, 760, 23): d.ellipse([x, 600, x + 10, 608], fill=(200, 200, 210))
    cono(d, 470, 640); cono(d, 820, 650)
def e_atropello(d, r):
    base(d, r); auto(d, 560, 520, r); persona_suelo(d, 690, 600, r)
    for x in (230, 280, 1040): persona(d, x, 620, r)
def e_moto(d, r): base(d, r); moto(d, 640, 600, r, caida=True); auto(d, 480, 450, r); auto(d, 820, 400, r)
def e_congestion(d, r):
    base(d, r)
    for y in (330, 380, 440, 510, 590, 680):
        for x in (520 - (y - 250) * .5, 760 + (y - 250) * .5): auto(d, x, y, r)
def e_bus(d, r):
    base(d, r); bus(d, 480, 600, r); auto(d, 780, 470, r)
    for x in (150, 190, 230): persona(d, x, 660, r)
def e_caida(d, r):
    base(d, r, plaza=True); arbol(d, 150, 520); arbol(d, 1130, 540); persona_suelo(d, 640, 600, r)
    for x, y in ((560, 590), (720, 610)): persona(d, x, y, r)
def e_ambulancia(d, r):
    base(d, r); ambulancia(d, 600, 560, r); persona_suelo(d, 820, 640, r); persona(d, 780, 650, r, col=(230, 120, 30)); persona(d, 870, 655, r, col=(230, 120, 30))
def e_multitud(d, r): base(d, r, plaza=True); multitud(d, r, 70, 330, 700, 60, 1220)
def e_marcha(d, r):
    base(d, r); multitud(d, r, 55, 360, 700, 300, 980)
    for x, y in ((640, 430), (520, 520), (760, 600)): banner(d, x, y, r)
def e_rina(d, r):
    base(d, r, plaza=True)
    for x in (300, 960, 1020): persona(d, x, 520, r)
    for dx, dy in ((0, 0), (40, 10), (80, -6), (20, 30)): persona(d, 600 + dx, 600 + dy, r)
def e_noche(d, r):
    base(d, r, noche=True)
    for x in (200, 1080): d.ellipse([x - 30, 330, x + 30, 360], fill=(250, 220, 120))
    auto(d, 380, 640, r); persona(d, 900, 600, r)
def e_sospechosa(d, r): base(d, r); auto(d, 900, 520, r); auto(d, 360, 620, r); persona(d, 470, 620, r, col=(40, 40, 50))
def e_domicilio(d, r):
    base(d, r, plaza=True); edificio(d, 380, 640, 520, 330, col=(220, 200, 170)); d.rectangle([600, 470, 680, 640], fill=(70, 50, 40))
    d.polygon([(760, 400), (840, 400), (835, 470), (765, 470)], fill=(40, 40, 50)); d.line([(770, 405), (830, 465)], fill=(220, 220, 230), width=3); persona(d, 900, 660, r, col=(40, 40, 50))
def e_local(d, r): base(d, r, plaza=True); locales(d, r); persona(d, 470, 680, r)
def e_banco(d, r): base(d, r); edificio(d, 760, 600, 460, 300, col=(190, 196, 205)); auto(d, 520, 620, r, col=(90, 100, 90), s=1.3); persona(d, 640, 640, r, col=(40, 60, 60))
def e_incendio(d, r): base(d, r); edificio(d, 760, 560, 400, 300); fuego(d, 960, 330, r, 1.0); fuego(d, 900, 560, r, .8, humo=False)
def e_forestal(d, r):
    base(d, r, rural=True)
    for k, x in enumerate((300, 520, 760, 980)): fuego(d, x, 420 + r.randint(-30, 30), r, .7, humo=(k == 1))
def e_humo_basura(d, r): base(d, r); contenedor(d, 420, 620, r); fuego(d, 420, 560, r, .6)
def e_inundacion(d, r): base(d, r); auto(d, 800, 520, r); auto(d, 520, 620, r); agua(d, 300)
def e_deslizamiento(d, r):
    base(d, r, rural=True); d.polygon([(380, 680), (520, 480), (700, 470), (900, 690)], fill=(120, 90, 60))
    for x, y in ((480, 600), (620, 560), (760, 640), (560, 650)): d.ellipse([x, y, x + 40, y + 30], fill=(100, 95, 90))
def e_fuga_agua(d, r):
    base(d, r); d.ellipse([480, 590, 820, 680], fill=(110, 140, 165))
    for _ in range(25): d.line([(640, 600), (640 + r.randint(-80, 80), 600 - r.randint(60, 160))], fill=(150, 200, 235), width=4)
def e_alcantarilla(d, r):
    base(d, r); d.ellipse([570, 580, 710, 630], fill=(30, 30, 30))
    for x, y in ((640, 570), (540, 640), (740, 645)): cono(d, x, y)
def e_poste(d, r):
    base(d, r); d.line([(360, 660), (760, 560)], fill=(150, 140, 120), width=22)
    for k in range(4): d.line([(760, 560), (1000 + k * 20, 330 + k * 20)], fill=(30, 30, 30), width=2)
    cono(d, 300, 680)
def e_contenedor(d, r): base(d, r); contenedor(d, 560, 560, r); contenedor(d, 420, 620, r)
def e_vendedor(d, r):
    base(d, r, plaza=True)
    for x, y in ((520, 560), (980, 580), (300, 600), (760, 620)): puesto(d, x, y, r)
    for _ in range(9): persona(d, r.uniform(200, 1100), r.uniform(560, 700), r)
def e_personas_calle(d, r):
    base(d, r, plaza=True); edificio(d, 300, 600, 680, 280, col=(205, 195, 180)); d.rectangle([540, 520, 760, 600], fill=(90, 80, 70))
    persona_suelo(d, 600, 640, r); d.rectangle([700, 600, 760, 640], fill=(120, 100, 80))
def e_libadores(d, r):
    base(d, r, plaza=True); d.ellipse([200, 470, 1080, 720], fill=(90, 140, 80)); arbol(d, 260, 560); arbol(d, 1020, 540)
    for k in range(4): persona(d, 560 + k * 45, 620 + (k % 2) * 12, r); d.rectangle([600 + k * 30, 640, 606 + k * 30, 660], fill=(60, 120, 60))
def e_semaforo(d, r):
    base(d, r); d.rectangle([980, 330, 992, 640], fill=(60, 60, 60)); d.rectangle([968, 300, 1004, 380], fill=(30, 30, 30)); d.ellipse([976, 306, 996, 326], fill=(230, 40, 40))
    auto(d, 520, 600, r); auto(d, 760, 600, r); persona(d, 640, 650, r, col=(230, 200, 40))
def e_animal(d, r):
    base(d, r, rural=r.random() < .5)
    for x in (575, 600, 650, 680): d.line([(x, 600), (x, 650)], fill=(100, 75, 50), width=7)
    d.ellipse([560, 560, 700, 610], fill=(120, 90, 60)); d.ellipse([680, 530, 730, 570], fill=(120, 90, 60))
def e_policia(d, r):
    base(d, r); persona(d, 300, 560, r); patrullero(d, 560, 600, r)
    for x in (700, 740): persona(d, x, 640, r, col=(40, 70, 60))
def e_paquete(d, r):
    base(d, r, plaza=True); patrullero(d, 1000, 560, r); d.line([(420, 560), (860, 560)], fill=(240, 200, 20), width=5)
    d.rectangle([610, 600, 670, 640], fill=(60, 50, 40)); d.line([(420, 680), (860, 680)], fill=(240, 200, 20), width=5)
def e_estadio(d, r):
    d.rectangle([0, 0, W, H], fill=(150, 150, 150)); d.rectangle([0, 430, W, H], fill=(70, 140, 70))
    for y in range(120, 420, 22):
        for _ in range(30): persona(d, r.uniform(0, W), y, r, s=.35)
    d.line([(0, 600), (W, 600)], fill=(240, 240, 240), width=4)
def e_escuela(d, r):
    base(d, r, plaza=True); edificio(d, 260, 560, 760, 260, col=(235, 215, 160)); d.rectangle([560, 440, 720, 560], fill=(120, 80, 60))
    for y in sorted(r.uniform(600, 700) for _ in range(10)): persona(d, r.uniform(300, 980), y, r, s=.6)
def e_hospital(d, r):
    base(d, r); edificio(d, 700, 600, 520, 340, col=(235, 238, 240)); d.rectangle([930, 300, 970, 400], fill=(220, 30, 30)); d.rectangle([900, 330, 1000, 370], fill=(220, 30, 30)); ambulancia(d, 520, 640, r)
def e_laguna(d, r): base(d, r, rural=True); agua(d, 420); d.polygon([(520, 520), (760, 520), (720, 560), (560, 560)], fill=(200, 60, 40)); persona(d, 640, 522, r, s=.6)
def e_aeronave(d, r): base(d, r, rural=True); d.ellipse([540, 120, 760, 190], fill=(70, 80, 70)); d.line([(500, 110), (800, 110)], fill=(40, 40, 40), width=5); d.line([(760, 150), (900, 140)], fill=(70, 80, 70), width=10)
def e_militar(d, r):
    base(d, r, rural=r.random() < .5); auto(d, 560, 600, r, col=(80, 100, 60), s=1.5)
    for x in (760, 800, 840): persona(d, x, 650, r, col=(90, 110, 70))
def e_frontera(d, r):
    base(d, r, rural=True); d.rectangle([420, 520, 860, 540], fill=(230, 30, 30)); d.rectangle([420, 520, 440, 600], fill=(80, 80, 80))
    for x in (900, 940): persona(d, x, 600, r, col=(90, 110, 70))
    auto(d, 640, 640, r)
def e_derrame(d, r):
    base(d, r); d.ellipse([440, 560, 860, 690], fill=(55, 50, 60)); auto(d, 900, 560, r, col=(220, 220, 220), s=1.4)
    for x in (420, 880): cono(d, x, 690)
def e_cierre(d, r):
    base(d, r); barreras(d)
    for x in (420, 560, 720, 880): cono(d, x, 640)
def e_obras(d, r):
    base(d, r); d.polygon([(560, 600), (700, 590), (730, 640), (580, 660)], fill=(60, 55, 50))
    for x, y in ((520, 650), (760, 640)): cono(d, x, y)
def e_parque(d, r):
    base(d, r, plaza=True)
    for x in (150, 400, 880, 1130): arbol(d, x, 560 + r.randint(-30, 40))
    for y in sorted(r.uniform(500, 700) for _ in range(7)): persona(d, r.uniform(200, 1100), y, r)
def e_ruido(d, r):
    base(d, r, noche=True, plaza=True); edificio(d, 360, 620, 560, 330, col=(150, 140, 130), noche=True)
    for x in (420, 470, 860, 900): persona(d, x, 660, r)
def e_grafiti(d, r):
    base(d, r, plaza=True); d.rectangle([200, 400, 1080, 620], fill=(200, 196, 188))
    for _ in range(14): d.line([(r.randint(220, 1060), r.randint(420, 600)), (r.randint(220, 1060), r.randint(420, 600))], fill=r.choice([(220, 40, 40), (40, 80, 220), (30, 30, 30), (40, 170, 70)]), width=8)
    persona(d, 700, 680, r, col=(40, 40, 50))
def e_rescate(d, r):
    base(d, r); edificio(d, 700, 620, 460, 380); auto(d, 520, 640, r, col=(200, 30, 30), s=1.5); d.line([(560, 600), (820, 300)], fill=(200, 200, 200), width=8); persona(d, 800, 330, r, col=(230, 120, 30), s=.7)
def e_rural(d, r):
    base(d, r, rural=True)
    for x in (180, 300, 1000, 1120): arbol(d, x, 470, .8)
    auto(d, 620, 560, r)

ESCENAS = {
 'calle_vehiculos': ('Tránsito en vía urbana', e_calle), 'choque': ('Colisión entre vehículos', e_choque),
 'atropello': ('Peatón en la calzada junto a vehículo detenido', e_atropello), 'moto_caida': ('Motocicleta caída en la vía', e_moto),
 'congestion': ('Congestión vehicular', e_congestion), 'bus': ('Transporte público en parada', e_bus),
 'persona_caida': ('Persona caída en la acera', e_caida), 'ambulancia': ('Atención prehospitalaria en la vía', e_ambulancia),
 'multitud': ('Concentración de personas en espacio público', e_multitud), 'marcha': ('Marcha con pancartas', e_marcha),
 'rina': ('Personas en confrontación (siluetas)', e_rina), 'calle_noche': ('Vía urbana con baja iluminación', e_noche),
 'persona_sospechosa': ('Persona junto a vehículo estacionado', e_sospechosa), 'robo_domicilio': ('Vivienda con acceso forzado', e_domicilio),
 'local_comercial': ('Fachada de locales comerciales', e_local), 'banco': ('Entidad financiera y vehículo blindado', e_banco),
 'incendio_estructural': ('Incendio en edificación', e_incendio), 'incendio_forestal': ('Incendio en vegetación de ladera', e_forestal),
 'humo_basura': ('Fuego en contenedor de basura', e_humo_basura), 'inundacion': ('Calle anegada', e_inundacion),
 'deslizamiento': ('Material de deslizamiento sobre la vía', e_deslizamiento), 'fuga_agua': ('Fuga de agua en la calzada', e_fuga_agua),
 'alcantarilla': ('Pozo de alcantarillado abierto', e_alcantarilla), 'poste_caido': ('Poste y cableado caídos', e_poste),
 'contenedor_lleno': ('Contenedores de basura desbordados', e_contenedor), 'vendedor': ('Comercio informal en espacio público', e_vendedor),
 'personas_calle': ('Persona en situación de calle en portal', e_personas_calle), 'libadores': ('Grupo con bebidas en área verde', e_libadores),
 'semaforo': ('Intersección semaforizada con persona en la calzada', e_semaforo), 'animal_via': ('Animal suelto en la vía', e_animal),
 'policia': ('Presencia policial en la vía', e_policia), 'paquete': ('Objeto abandonado acordonado', e_paquete),
 'estadio': ('Escenario deportivo con público', e_estadio), 'escuela': ('Exterior de unidad educativa', e_escuela),
 'hospital': ('Exterior de casa de salud', e_hospital), 'laguna': ('Espejo de agua con embarcación', e_laguna),
 'aeronave': ('Aeronave en espacio aéreo', e_aeronave), 'militar': ('Vehículo y personal militar', e_militar),
 'frontera': ('Punto de control en vía rural', e_frontera), 'derrame': ('Derrame de líquido en la calzada', e_derrame),
 'cierre_via': ('Vía cerrada con barreras', e_cierre), 'obras_via': ('Daño en la calzada', e_obras),
 'parque': ('Parque y espacio público', e_parque), 'ruido': ('Vivienda con reunión nocturna', e_ruido),
 'grafiti': ('Daño a mobiliario urbano / grafiti', e_grafiti), 'rescate_altura': ('Rescate en altura con escalera', e_rescate),
 'rural': ('Vía rural', e_rural),
}

def generar(nombre, variante):
    r = random.Random(f'{nombre}-{variante}')
    img = Image.new('RGB', (W, H), (128, 128, 128))
    ESCENAS[nombre][1](ImageDraw.Draw(img), r)
    img = ImageEnhance.Color(img.filter(ImageFilter.GaussianBlur(1.1))).enhance(0.8)
    px = img.load()  # ruido de sensor
    for _ in range(9000):
        x, y = r.randrange(W), r.randrange(H); v = r.randint(-25, 25); px[x, y] = tuple(max(0, min(255, k + v)) for k in px[x, y])
    marca(img)
    ruta = f'{OUT}/{nombre}-{variante}.jpg'
    img.save(ruta, 'JPEG', quality=62, optimize=True)
    return '/escenas/' + os.path.basename(ruta)

# ───────────── reglas categoría → escena (orden importa) ─────────────
REGLAS = [
 (r'atropello|arrollamiento', 'atropello'), (r'caíd[oa] de (pasajero|vehículo)|motocicl', 'moto_caida'),
 (r'avión|aére|aeronave', 'aeronave'), (r'congestión', 'congestion'),
 (r'alcoholemia|transporte público|transporte urbano|taxi|estribos|tarifas|combustible con pasajeros', 'bus'),
 (r'accidente|choque|colisión|volcamiento|estrellamiento|encunetamiento|rozamiento|pérdida de carril|neumático', 'choque'),
 (r'velocidad|sentido contrario|carril|licencia|celular|cinturón|luces|adelantamiento|competencias|contravenc|técnico mecánicas|peajes|ámbito geográfico|falta de obra|obstáculos', 'calle_vehiculos'),
 (r'forestal|pasto|maleza|chaparral', 'incendio_forestal'), (r'incendios? en contenedor', 'humo_basura'),
 (r'incendio|conato|estructural|humo / fuego|explosión', 'incendio_estructural'),
 (r'inundac|anegad', 'inundacion'), (r'embarcac|acuátic|marítim|galápagos|inmersión|ecosistema', 'laguna'),
 (r'geológ|deslizam|desastres naturales|causas naturales|hidrometeor|amenazas naturales', 'deslizamiento'),
 (r'fuga de agua|agua contaminada|abastecimiento de agua|suspensión del servicio|hidrante|lavar calzada', 'fuga_agua'),
 (r'alcantarill|taponamiento|rotura|accesorios', 'alcantarilla'), (r'energía|postes|sin servicio', 'poste_caido'),
 (r'derrame|fuga de gas|combustible|materiales peligrosos|hidrocarburo|glp', 'derrame'),
 (r'contenedor|basura|aseo|limpieza|soterramiento', 'contenedor_lleno'),
 (r'cierre de vías|obstrucción|^desalojos', 'cierre_via'), (r'daños? de vías|mantenimiento en vías', 'obras_via'),
 (r'comerci|ambulante', 'vendedor'), (r'estado de calle|personas de calle|vulnerable|abandono', 'personas_calle'),
 (r'libador', 'libadores'), (r'parabrisas|circense', 'semaforo'),
 (r'animal|fauna|flora|abigeato|perros|mascota', 'animal_via'),
 (r'manifestac|marcha|paro|huelga|plantón|desplazados', 'marcha'),
 (r'espectáculo|deportiv|concurrencia masiva|terreno de juego|cancha|graderío|eventos masivos', 'estadio'),
 (r'elecciones|electoral|campaña|eventos ilegales|eventos clandestinos|fiestas clandestinas|clandestin', 'multitud'),
 (r'bomba|explosiv|pirotécn|munición', 'paquete'),
 (r'escándalo en espacio privado|inquilinato|fiestas en vivienda|ruido|sonidos|perifoneo', 'ruido'),
 (r'escándalo', 'multitud'), (r'escapes|vehículos de gas', 'calle_vehiculos'),
 (r'domicilio|vivienda|intrafamiliar', 'robo_domicilio'),
 (r'financier|valores|moneda|lavado|usura|fraude|estafa|extorsión|falsific|suplantación|documento|abuso de confianza', 'banco'),
 (r'unidades económicas|receptación|cachinería|contrabando|aduan|bebidas alcohólicas|comercialización|tierras', 'local_comercial'),
 (r'carros|vehículos?|autopartes|motos|ejes viales', 'persona_sospechosa'),
 (r'altura|colapsad|zanja|ascensor', 'rescate_altura'),
 (r'unidades educativas|bullying|niños|niñas', 'escuela'),
 (r'herida|sin vida|homicid|asesinato|femicid|sicariato|muerte|cadáver|suicid', 'policia'),
 (r'agresión|riña|violencia|disparos|arma', 'rina'),
 (r'sexual|acoso|estupro|violación|trata|explotación|secuestro|exhibicion|prostitución|inmorales|migrantes|órganos|mendicidad', 'calle_noche'),
 (r'policial|boleta|captura|custodia|fuga|detenid|evasión|ficha|falso funcionario|dispositivo electrónico|presencia|resguardo|capturado', 'policia'),
 (r'salud|casa de salud', 'hospital'),
 (r'militar|tiro|entrenamiento|desminado|estratégic|infraestructura|frontera|pasos ilegales|narcotráfico|grupos ilegales|límite', 'militar'),
 (r'daño|patrimonio|señal|grafiti|dispositivos de control|bienes', 'grafiti'),
 (r'extraviado|desapar', 'parque'),
 (r'código plata|clínic|médic|gineco|parto|embarazo|aborto|intoxic|traumat|lesion|caída|exposición|hipotermia|insolación|transporte|ambulancia|consulta|convulsión|dolor|fiebre|alergia|alimentos|drogas|alcohol|quemadura|asfixia|atrapado|amputación|inconsciente', 'ambulancia'),
 (r'consumo de sustancias', 'parque'),
]
DEFECTO = {'SERVICIO DE SEGURIDAD CIUDADANA': 'calle_noche', 'SERVICIO DE TRANSITO Y MOVILIDAD': 'calle_vehiculos', 'SERVICIO DE GESTION DE SINIESTROS': 'ambulancia',
           'GESTION SANITARIA': 'ambulancia', 'SERVICIO DE GESTION DE RIESGOS': 'deslizamiento', 'SERVICIO MILITAR': 'militar', 'SERVICIOS MUNICIPALES': 'parque'}

def escena_de(c):
    t = f"{c['n2']} {c['n3']}".lower()
    if c['n1'] == 'SERVICIO MILITAR':
        if re.search(r'embarcac|acuátic|marítim|derrame', t): return 'laguna'
        if re.search(r'aére|aeronave', t): return 'aeronave'
        if re.search(r'frontera|pasos ilegales|narcotráfico|migra|límite', t): return 'frontera'
        return 'militar'
    if c['n3'].lower().startswith('caída') and 'pasajero' not in t: return 'persona_caida'
    if c['n2'] == 'Rescate' and 'animal' in t: return 'animal_via'
    if c['n2'] == 'Apoyo a instituciones articuladas':
        return {'Bomberos': 'rescate_altura', 'Organismos de tránsito': 'calle_vehiculos', 'Gestión de riesgos': 'deslizamiento', 'Agentes municipales': 'parque'}.get(c['n3'], 'hospital' if 'salud' in t else 'policia')
    for patron, e in REGLAS:
        if re.search(patron, t): return e
    return DEFECTO.get(c['n1'], 'parque')

archivos = {n: [generar(n, v) for v in (1, 2)] for n in ESCENAS}
cat = json.load(open(CAT))
mapa = {c['id']: escena_de(c) for c in cat}
json.dump({'escenas': {n: {'descripcion': ESCENAS[n][0], 'archivos': archivos[n]} for n in ESCENAS}, 'categoria': mapa},
          open(MAPA, 'w'), ensure_ascii=False, indent=0)
import collections
print(len(ESCENAS), 'escenas × 2 →', OUT)
print(collections.Counter(mapa.values()).most_common())
