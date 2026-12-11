import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import inventario as inv  # noqa: E402


class Terceros(unittest.TestCase):
    def setUp(self):
        self.hosts = {h["host"]: h for h in inv.hosts()}

    def test_olt_fibra_troncal_y_gestion_de_olt_son_del_cliente(self):
        for h in ("OLT-001", "FDT-007", inv.GESTOR_OLT):
            self.assertEqual(self.hosts[h]["sla"], "TERCERO_OLT", h)
            self.assertEqual(self.hosts[h]["tags"]["responsable"], "tercero")

    def test_energia_publica_de_centrales_y_centro_de_datos(self):
        for h in ("RECT-CSC-01", "RECT-SAI-01", "UPS-CSC-01"):
            self.assertEqual(self.hosts[h]["sla"], "TERCERO_ENERGIA", h)

    def test_lo_propio_sigue_contando_para_el_sla(self):
        self.assertEqual(self.hosts["RTR-CSC-01"]["sla"], "TRANSPORTE")
        self.assertEqual(self.hosts["APP-CAD"]["sla"], "CAD")
        self.assertEqual(self.hosts["GEN-CSC-01"]["tercero"], None)       # el generador es del CSC
        self.assertNotIn("responsable", self.hosts["CAM-U101"]["tags"])

    def test_la_gestion_de_olt_pertenece_a_la_red_de_acceso(self):
        self.assertEqual(self.hosts[inv.GESTOR_OLT]["servicio"], "ACCESO")


if __name__ == "__main__":
    unittest.main()
