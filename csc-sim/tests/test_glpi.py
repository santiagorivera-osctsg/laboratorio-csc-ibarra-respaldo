"""Integración Zabbix → GLPI: parámetros de la integración oficial y acción que abre y resuelve tickets."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import glpi_zbx as gz

PARAMS = [{"name": "glpi_url", "value": "<PLACE GLPI URL>"}, {"name": "glpi_legacy_api", "value": "false"},
          {"name": "glpi_app_token", "value": ""}, {"name": "glpi_user_token", "value": "<PLACE GLPI USER TOKEN>"},
          {"name": "severity_high", "value": "High"}]


class Parametros(unittest.TestCase):
    def test_completa_url_y_tokens_con_la_api_clasica(self):
        p = {x["name"]: x["value"] for x in gz.parametros_glpi(PARAMS, "http://glpi", "app", "usr")}
        self.assertEqual((p["glpi_url"], p["glpi_legacy_api"], p["glpi_app_token"], p["glpi_user_token"]),
                         ("http://glpi", "true", "app", "usr"))

    def test_conserva_los_demas_y_no_modifica_la_lista_original(self):
        nuevos = gz.parametros_glpi(PARAMS, "http://glpi", "app", "usr")
        self.assertIn({"name": "severity_high", "value": "High"}, nuevos)
        self.assertEqual(PARAMS[0]["value"], "<PLACE GLPI URL>")


class Accion(unittest.TestCase):
    def setUp(self):
        self.a = gz.accion_glpi("7", "30", ["10", "11"], "99")
        self.cond = self.a["filter"]["conditions"]

    def test_solo_alarmas_graves_de_los_grupos_del_csc(self):
        self.assertIn({"conditiontype": 4, "operator": 5, "value": "4"}, self.cond)
        self.assertIn({"conditiontype": 0, "operator": 0, "value": "10"}, self.cond)
        self.assertIn({"conditiontype": 0, "operator": 0, "value": "11"}, self.cond)

    def test_excluye_el_indicador_general_y_lo_suprimido(self):
        self.assertIn({"conditiontype": 1, "operator": 1, "value": "99"}, self.cond)
        self.assertIn({"conditiontype": 16, "operator": 11}, self.cond)

    def test_espera_un_paso_para_que_solo_abra_la_causa_raiz(self):
        op = self.a["operations"][0]
        self.assertEqual((op["esc_step_from"], op["esc_step_to"]), (2, 2))
        self.assertEqual(self.a["esc_period"], "1m")

    def test_abre_por_la_integracion_y_resuelve_al_recuperarse(self):
        op = self.a["operations"][0]
        self.assertEqual((op["opmessage"]["mediatypeid"], op["opmessage_grp"]), ("7", [{"usrgrpid": "30"}]))
        self.assertEqual(self.a["recovery_operations"][0]["operationtype"], 11)
        self.assertEqual(self.a["update_operations"][0]["operationtype"], 12)

    def test_mensajes_en_espanol_con_equipo_y_severidad(self):
        apertura = self.a["operations"][0]["opmessage"]
        cierre = self.a["recovery_operations"][0]["opmessage"]
        self.assertEqual(apertura["default_msg"], 0)
        self.assertTrue(apertura["subject"].startswith("Alarma"))
        self.assertIn("{HOST.NAME}", apertura["message"])
        self.assertIn("{EVENT.SEVERITY}", apertura["message"])
        self.assertTrue(cierre["subject"].startswith("Resuelta"))

    def test_sin_indicador_general_no_agrega_la_exclusion(self):
        cond = gz.accion_glpi("7", "30", ["10"], None)["filter"]["conditions"]
        self.assertFalse(any(c["conditiontype"] == 1 for c in cond))


if __name__ == "__main__":
    unittest.main()
