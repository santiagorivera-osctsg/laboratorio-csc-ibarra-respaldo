"""Analítica de video. Necesita numpy y OpenCV: se ejecuta en la imagen zabbix-analitica."""
import json
import os
import sys
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
try:
    import numpy as np
    import analitica as ia
except ImportError:
    ia = None

T0 = 1_790_000_000


@unittest.skipUnless(ia, "sin numpy/OpenCV")
class Modelo(unittest.TestCase):
    def salida(self, *dets):
        """dets: (celda, clase COCO, confianza). Caja de 80×80 centrada en la celda (paso 8)."""
        s = np.zeros((8400, 85), np.float32)
        for celda, clase, conf in dets:
            s[celda, 2:4] = np.log(10)
            s[celda, 4], s[celda, 5 + clase] = 1, conf
        return s

    def test_coordenadas_relativas_a_la_imagen(self):
        celda = 20 * 80 + 40                       # x = 320, y = 160 en la entrada de 640
        (c, p, x, y, w, h), = ia.interpretar(self.salida((celda, 0, 0.9)), 0.5, 1280, 720)
        self.assertEqual((c, p), ("persona", 0.9))
        for v, esperado in zip((x, y, w, h), (560 / 1280, 240 / 720, 160 / 1280, 160 / 720)):
            self.assertAlmostEqual(v, esperado, places=3)

    def test_auto_y_camion_solapados_son_un_vehiculo(self):
        self.assertEqual(len(ia.interpretar(self.salida((1640, 2, 0.8), (1641, 7, 0.7)), 1, 640, 640)), 1)

    def test_descarta_otras_clases_y_baja_confianza(self):
        self.assertEqual(ia.interpretar(self.salida((1640, 16, 0.9), (3000, 0, 0.2)), 1, 640, 640), [])

    def test_recorta_al_borde(self):
        _, _, x, y, w, h = ia.interpretar(self.salida((0, 0, 0.9)), 1, 640, 640)[0]
        self.assertEqual((x, y), (0, 0))
        self.assertAlmostEqual(w, 40 / 640, places=3)

    def test_preparar_no_deforma(self):
        t, r = ia.preparar(np.zeros((360, 640, 3), np.uint8))
        self.assertEqual((t.shape, r, t[0, 0, 359, 0], t[0, 0, 360, 0]), ((1, 3, 640, 640), 1, 0, 114))


@unittest.skipUnless(ia, "sin numpy/OpenCV")
class Conteos(unittest.TestCase):
    P = ["persona", 0.9, 0, 0, 0.1, 0.1]

    def test_envia_el_maximo_simultaneo(self):
        r = ia.Resultados()
        for i, n in enumerate((1, 3, 0)):
            r.agregar(T0 + i, [self.P] * n)
        d = r.cerrar_periodo(30)
        self.assertEqual((d["csc.ia.estado"], d["csc.ia.personas"], d["csc.ia.vehiculos"], d["csc.ia.fps"]), (1, 3, 0, 0.1))

    def test_sin_video_no_envia_conteos(self):
        self.assertEqual(ia.Resultados().cerrar_periodo(30), {"csc.ia.estado": 0, "csc.ia.fps": 0.0})

    def test_olvida_cuadros_viejos_y_detecta_inactividad(self):
        r = ia.Resultados()
        r.agregar(T0, [])
        r.agregar(T0 + 30, [])
        self.assertEqual([c["t"] for c in r.desde(0, T0 + 31)["cuadros"]], [T0 + 30])
        self.assertTrue(r.desde(0, T0 + 31)["activa"])
        self.assertFalse(r.desde(0, T0 + 40)["activa"])

    def test_http(self):
        r = ia.Resultados()
        r.agregar(T0, [])
        r.agregar(T0 + 1, [self.P])
        s = ia.crear_servidor({"CAM-X": r}, 0)
        threading.Thread(target=s.serve_forever, daemon=True).start()
        self.addCleanup(s.server_close)
        self.addCleanup(s.shutdown)
        url = f"http://127.0.0.1:{s.server_port}/detecciones?desde="
        with urlopen(url + str(T0)) as x:
            self.assertEqual(json.load(x)["camaras"]["CAM-X"]["cuadros"], [{"t": T0 + 1, "cajas": [self.P]}])
        with self.assertRaises(HTTPError) as e:
            urlopen(url + "abc")
        e.exception.close()
        self.assertEqual(e.exception.code, 400)


@unittest.skipUnless(ia, "sin numpy/OpenCV")
class Intervalo(unittest.TestCase):
    def test_por_defecto_un_analisis_por_segundo(self):
        self.assertEqual(ia.intervalo_analisis(None), 1.0)

    def test_acepta_valor_valido(self):
        self.assertEqual(ia.intervalo_analisis("0.5"), 0.5)

    def test_limita_para_no_desalinear_recuadros(self):
        self.assertEqual(ia.intervalo_analisis("5"), ia.INTERVALO_MAX_S)
        self.assertEqual(ia.intervalo_analisis("0.1"), ia.INTERVALO_MIN_S)

    def test_valor_invalido_usa_el_de_defecto(self):
        self.assertEqual(ia.intervalo_analisis("rapido"), 1.0)


if __name__ == "__main__":
    unittest.main()
