"""Ping y traceroute deben reflejar las fallas del simulador."""
import os
import random
import sys
import unittest
from urllib.request import urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import diagnostico as dg
import simulate

AHORA = 1_790_000_000


def red(**ev):
    eventos = {t: (o if isinstance(o, dict) else {o: {}}) for t, o in ev.items()}
    sim = simulate.Sim(proxies=True)
    simulate.rnd.seed(7)
    sim.flaky = {}
    V, _, _ = sim.tick(now=AHORA, ev=eventos, dt=30)
    return dg.Red(V, eventos)


def correr(orden, host, **ev):
    cod, txt = dg.responder(orden, host, red(**ev))
    assert cod == 200, txt
    return txt


class Diagnostico(unittest.TestCase):
    def setUp(self):
        random.seed(3)

    def test_todos_los_equipos_responden_sin_error(self):
        r = red()
        for h in dg.HOSTS:
            for o in dg.ORDENES:
                self.assertEqual(dg.responder(o, h, r)[0], 200, h)

    def test_router_alcanzable(self):
        self.assertIn(" 0% packet loss", correr("ping", "RTR-SAI-01"))

    def test_anillo_reenruta(self):
        self.assertNotIn("RTR-CAR-01", correr("traceroute", "RTR-SAI-01"))
        t = correr("traceroute", "RTR-SAI-01", corte_enlace="ENL-E01")
        self.assertLess(t.index("RTR-CAR-01 ("), t.index("RTR-SAI-01 (10.19.0.11)  "))

    def test_central_aislada_aunque_el_proxy_siga_reportando(self):
        ev = {"ENL-E01": {}, "ENL-E02": {}}
        self.assertIn("Destination Net Unreachable", correr("ping", "OLT-002", corte_enlace=ev))
        self.assertIn("!N", correr("traceroute", "OLT-002", corte_enlace=ev))

    def test_enlace_cortado_no_responde(self):
        self.assertIn("100% packet loss", correr("ping", "ENL-E01", corte_enlace="ENL-E01"))

    def test_corte_de_fibra_senala_el_gabinete(self):
        c = next(c for c in simulate.inv.CAMARAS if c["fdt"] == "FDT-003")
        t = correr("ping", c["id"], corte_fdt="FDT-003")
        self.assertIn("100% packet loss", t)
        self.assertIn("sin respuesta desde FDT-003", t)

    def test_icmp_bloqueado_no_es_caida(self):
        t = correr("ping", "OLT-001", icmp_bloqueado="OLT-001")
        self.assertIn("100% packet loss", t)
        self.assertIn("bloquea ICMP", t)
        self.assertEqual(red(icmp_bloqueado="OLT-001").val("OLT-001", "csc.olt.up"), 1)

    def test_bucle(self):
        self.assertIn("Time to live exceeded", correr("ping", "OLT-002", bucle_enrutamiento="SAI"))
        t = correr("traceroute", "OLT-002", bucle_enrutamiento="SAI")
        self.assertGreaterEqual(t.count("RTR-SAI-01 ("), 3)
        self.assertIn(" 0% packet loss", correr("ping", "OLT-003", bucle_enrutamiento="SAI"))

    def test_latencia_y_perdida_llegan_a_las_metricas(self):
        for h, pre in (("ENL-E01", "lnk"), ("WAN-ISP-01", "wan"), ("ENL-ECU911", "lnk")):
            r = red(latencia_alta={h: {"ms": 200}}, perdida_paquetes={h: {"pct": 100}})
            self.assertGreater(r.val(h, f"csc.{pre}.latency"), 200)
            self.assertEqual(r.val(h, f"csc.{pre}.loss"), 100)
            self.assertIn("100% packet loss", dg.ping(r, h))

    def test_latencia_de_enlace_afecta_a_lo_que_cuelga(self):
        r = red(latencia_alta={"ENL-E01": {"ms": 200}})
        self.assertGreater(dg._rtt(r.ruta("OLT-002")[0], random), 180)
        self.assertLess(dg._rtt(r.ruta("OLT-003")[0], random), 20)

    def test_servicio_caido_pero_servidor_responde(self):
        t = correr("ping", "APP-CAD", app_caida="APP-CAD")
        self.assertIn(" 0% packet loss", t)
        self.assertIn("servicio está caído", t)

    def test_entradas_invalidas(self):
        self.assertEqual(dg.responder("ping", "8.8.8.8; ls", None)[0], 404)
        self.assertEqual(dg.responder("ping", "OLT-001", None)[0], 503)
        self.assertIn("no tiene dirección IP", dg.responder("ping", "FDT-001", None)[1])

    def test_http(self):
        s = dg.Servicio(puerto=0)
        self.addCleanup(s.http.server_close)
        self.addCleanup(s.http.shutdown)
        s.red = red()
        with urlopen(f"http://localhost:{s.http.server_port}/ping?host=OLT-001") as r:
            self.assertIn("PING OLT-001", r.read().decode())


if __name__ == "__main__":
    unittest.main()
