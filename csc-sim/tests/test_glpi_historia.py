import collections
import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import glpi_catalogo as cat  # noqa: E402
import glpi_historia as g  # noqa: E402
import historico  # noqa: E402

DIA, HORA = 86400, 3600
MANT = 1794034800                      # ventana del CAD: inicio + 27 días + 2 h
INICIO = MANT - 27 * DIA - 2 * HORA
AHORA = INICIO + 61 * DIA


def plan():
    return g.plan(historico.agenda(INICIO, INICIO + 60 * DIA), INICIO, INICIO + 60 * DIA, AHORA, AHORA, MANT)


class Plan(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tickets, cls.problemas, cls.cambios = plan()

    def test_es_determinista(self):
        otro = plan()[0]
        self.assertEqual([t["clave"] for t in otro], [t["clave"] for t in self.tickets])
        self.assertEqual([t["date"] for t in otro], [t["date"] for t in self.tickets])

    def test_una_alarma_por_falla_de_la_agenda_sin_el_mantenimiento(self):
        eventos = [e for e in historico.agenda(INICIO, INICIO + 60 * DIA)
                   if e[0] in cat.ALARMAS and not e[4].get("mantenimiento")]
        self.assertEqual(sum(t["clase"] == "alarma" for t in self.tickets), len(eventos))

    def test_terceros_sin_sla_y_en_su_categoria(self):
        terceros = [t for t in self.tickets if not t["sla"]]
        self.assertTrue(terceros)
        for t in terceros:
            self.assertTrue(t["categoria"].startswith(cat.TERCEROS), t["nombre"])
            self.assertEqual(t["grupo"], "TERC")
        self.assertIn("FDT-007", {t["host"] for t in terceros})
        self.assertIn("OLT-002", {t["host"] for t in terceros})

    def test_fechas_en_orden(self):
        for t in self.tickets:
            self.assertLessEqual(t["date"], t["take"])
            if t["solve"]:
                self.assertLess(t["take"], t["solve"])
            if t["close"]:
                self.assertLess(t["solve"], t["close"])
                self.assertLess(t["close"], AHORA)
            self.assertEqual(t["estado"] == 6, t["close"] is not None)

    def test_solo_quedan_abiertas_solicitudes_recientes(self):
        abiertos = [t for t in self.tickets if t["estado"] < 5]
        for t in abiertos:
            self.assertEqual(t["clase"], "solicitud")
            self.assertLess(AHORA - t["date"], 48 * HORA)
            self.assertIsNone(t["solve"])

    def test_la_mayoria_cumple_el_sla(self):
        con_sla = [t for t in self.tickets if t["sla"] and t["solve"]]
        tarde = [t for t in con_sla if t["solve"] - t["date"] > cat.NIVELES[t["prioridad"]][2] * HORA]
        self.assertLess(len(tarde) / len(con_sla), 0.08)

    def test_encuestas_solo_en_solicitudes_cerradas(self):
        for t in self.tickets:
            if t["satisfaccion"]:
                self.assertEqual((t["clase"], t["estado"]), ("solicitud", 6))
        notas = collections.Counter(t["satisfaccion"][2] for t in self.tickets if t["satisfaccion"])
        self.assertGreater(notas[5], notas[1])

    def test_problemas_y_cambios_enlazan_tickets_existentes(self):
        claves = {t["clave"] for t in self.tickets}
        for x in self.problemas + self.cambios:
            self.assertTrue(set(x["tickets"]) <= claves, x["nombre"])
        self.assertIn("Actualización del sistema de despacho (CAD)", [c["nombre"] for c in self.cambios])


class Sql(unittest.TestCase):
    def test_escapa_comillas_y_barras(self):
        self.assertEqual(g.q("O'Brien \\ x"), "'O''Brien \\\\ x'")
        self.assertEqual(g.q(None), "NULL")
        self.assertEqual(g.q(3.9), "3")

    def test_fechas_en_utc(self):
        self.assertEqual(g.dt(0), "1970-01-01 00:00:00")

    def test_solo_borra_lo_sintetico(self):
        for linea in g.borrar_sql([], []):
            if "glpi_tickets" in linea and linea.startswith("DELETE FROM glpi_tickets "):
                self.assertIn(f"LIKE '{cat.MARCA}%'", linea)


if __name__ == "__main__":
    unittest.main()
