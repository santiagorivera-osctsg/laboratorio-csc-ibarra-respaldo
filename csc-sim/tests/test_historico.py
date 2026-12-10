"""La historia debe cargarse con la compresión apagada y reactivarla siempre al final.

    python -m unittest discover -s tests
"""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import historico
import provision

INICIO, FIN = 1_000_000, 1_003_600


class OrdenDeCompresion(unittest.TestCase):
    def ejecutar(self, guarda=True, error=None):
        pasos = []

        def reproducir(*a, **k):
            pasos.append("cargar")
            if error:
                raise error
            return 10, 0, [("H", "k", 1, FIN)]

        with mock.patch.object(historico, "API"), \
             mock.patch.object(provision, "reset"), \
             mock.patch.object(provision, "provision", side_effect=lambda *a, **k: pasos.append(("provision", k.get("compresion")))), \
             mock.patch.object(provision, "compresion_timescaledb", side_effect=lambda api, activa=True: pasos.append(("compresion", activa))), \
             mock.patch.object(historico, "esperar_servidor", side_effect=lambda *a: pasos.append("sonda") or guarda), \
             mock.patch.object(historico, "reproducir", side_effect=reproducir), \
             mock.patch.object(historico, "esperar_guardado", side_effect=lambda *a: pasos.append("guardado") or True), \
             mock.patch.dict(os.environ, {"LAB_PROXIES": "0"}):
            try:
                historico.ejecutar(inicio=INICIO, fin=FIN, ev=[("x",)])
            except (SystemExit, OSError) as e:
                pasos.append(type(e).__name__)
        return pasos

    def test_carga_con_compresion_apagada_y_la_reactiva(self):
        self.assertEqual(self.ejecutar(), [("compresion", False), ("provision", False), "sonda", "cargar",
                                           "guardado", ("compresion", True)])

    def test_reactiva_si_la_carga_falla(self):
        self.assertEqual(self.ejecutar(error=OSError("red"))[-2:], [("compresion", True), "OSError"])

    def test_no_carga_si_la_sonda_no_se_guarda(self):
        pasos = self.ejecutar(guarda=False)
        self.assertNotIn("cargar", pasos)
        self.assertEqual(pasos[-2:], [("compresion", True), "SystemExit"])


class Esperas(unittest.TestCase):
    def setUp(self):
        p = mock.patch.object(historico.time, "sleep")
        p.start()
        self.addCleanup(p.stop)

    def test_aceptado_pero_no_guardado_no_basta(self):
        api = mock.Mock()
        api.call.side_effect = lambda m, p: [{"itemid": "1", "value_type": "3"}] if m == "item.get" else []
        with mock.patch.object(historico, "send", return_value=(1, 0)):
            self.assertFalse(historico.esperar_servidor(api, INICIO, intentos=2))

    def test_sonda_guardada(self):
        api = mock.Mock()
        api.call.side_effect = lambda m, p: [{"itemid": "1", "value_type": "3"}] if m == "item.get" else [{"clock": "1"}]
        with mock.patch.object(historico, "send", return_value=(1, 0)):
            self.assertTrue(historico.esperar_servidor(api, INICIO, intentos=2))

    def test_espera_hasta_que_todos_los_items_esten_al_dia(self):
        api = mock.Mock()
        item = lambda c: [{"key_": "k", "lastclock": str(c), "hosts": [{"host": "H"}]}]
        api.call.side_effect = [historico.requests.Timeout(), item(FIN - 600), item(FIN)]
        self.assertTrue(historico.esperar_guardado(api, [("H", "k", 1, FIN)], intentos=4))
        self.assertEqual(api.call.call_count, 3)


if __name__ == "__main__":
    unittest.main()
