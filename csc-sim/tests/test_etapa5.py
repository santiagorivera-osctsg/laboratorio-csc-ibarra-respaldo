"""Etapa 5: los pasos crean o actualizan por nombre y arman parámetros válidos para la API de Zabbix."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import etapa5

T0 = 1_790_000_000


class ApiFalsa:
    def __init__(self, existentes=None):
        self.existentes, self.llamadas = existentes or {}, []

    def call(self, metodo, p):
        self.llamadas.append((metodo, p))
        objeto, accion = metodo.split(".")
        if accion == "get":
            if objeto == "hostgroup":
                grupos = [{"groupid": "1", "name": "CSC"}, {"groupid": "2", "name": "CSC/Red/Routers"}, {"groupid": "3", "name": "Linux servers"}]
                buscado = p.get("search", {}).get("name", "")
                return [g for g in grupos if buscado in g["name"]]
            if objeto == "host":
                return [{"hostid": "9"}]
            return self.existentes.get(objeto, [])
        return {f"{objeto}ids": ["nuevo"]} if objeto != "maintenance" else {"maintenanceids": ["nuevo"]}

    def creados(self, objeto):
        return [p for m, p in self.llamadas if m == f"{objeto}.create"]


class Pasos(unittest.TestCase):
    def test_guardar_crea_o_actualiza_por_nombre(self):
        api = ApiFalsa()
        self.assertEqual(etapa5.guardar(api, "action", "actionid", "A", {"status": 0}), "nuevo")
        api = ApiFalsa({"action": [{"actionid": "7"}]})
        self.assertEqual(etapa5.guardar(api, "action", "actionid", "A", {"status": 0}), "7")
        self.assertEqual(api.llamadas[-1], ("action.update", {"actionid": "7", "status": 0}))

    def test_grupos_csc_excluye_otros(self):
        self.assertEqual(etapa5.grupos_csc(ApiFalsa()), ["1", "2"])

    def test_mantenimientos_pasado_activo_y_futuro(self):
        api = ApiFalsa()
        etapa5.mantenimientos(api, T0)
        m = {p["name"]: p for p in api.creados("maintenance")}
        self.assertEqual(len(m), 5)
        activo = m["Calibración de cámaras PTZ rurales"]
        self.assertTrue(activo["active_since"] < T0 < activo["active_till"])
        self.assertTrue(m["Reemplazo de baterías de la UPS"]["active_till"] < T0)
        self.assertTrue(m["Mantenimiento preventivo de nodos zona Norte"]["active_since"] > T0)
        self.assertEqual(m["Ventana semanal de la red IP/MPLS"]["groups"], [{"groupid": "2"}])

    def test_alarma_grave_escala_a_direccion_sin_reconocer(self):
        api = ApiFalsa()
        etapa5.acciones_problemas(api, {"Supervisores": "s", "Dirección": "d", "Operadores": "o"}, "mt")
        grave = api.creados("action")[0]
        self.assertEqual([o["opmessage_grp"][0]["usrgrpid"] for o in grave["operations"]], ["s", "d"])
        self.assertEqual(grave["operations"][1]["opconditions"], [{"conditiontype": 14, "operator": 0, "value": "0"}])
        self.assertIn({"conditiontype": 4, "operator": 5, "value": "4"}, grave["filter"]["conditions"])

    def test_sin_clave_no_crea_usuarios(self):
        api = ApiFalsa({"role": [{"roleid": "1"}]})
        with mock.patch.dict(os.environ, {"ZBX_LAB_CLAVE_USUARIOS": ""}):
            self.assertEqual(etapa5.usuarios(api, {"Operadores": "o", "Supervisores": "s", "Dirección": "d"}, "mt"), {})
        self.assertEqual(api.creados("user"), [])

    def test_rango_de_la_red_del_csc(self):
        with mock.patch("socket.gethostbyname", return_value="192.168.107.4"):
            self.assertEqual(etapa5.rango_lan_csc(), "192.168.107.1-254")


if __name__ == "__main__":
    unittest.main()


class Historia(unittest.TestCase):
    def test_traza_historica_coherente_y_lenta_en_falla(self):
        import random
        import historia_lab as h
        rnd = random.Random(1)
        arbol = h.am.OPERACIONES["alerta_ciudadana"][1]
        filas, logs = [], []
        h.tramos(arbol, T0, "t" * 32, "", {}, rnd, filas, logs)
        self.assertEqual(len(filas), 5)
        raiz = next(f for f in filas if f["ParentSpanId"] == "")
        self.assertEqual(raiz["SpanName"], "POST /api/alertas")
        self.assertTrue(all(f["Duration"] <= raiz["Duration"] for f in filas))
        lentas = []
        h.tramos(arbol, T0, "u" * 32, "", {"APP-CAD": [(T0 - 1, T0 + 99, 3)]}, random.Random(1), lentas, [])
        cad = lambda fs: next(f["Duration"] for f in fs if f["SpanName"] == "crear incidente")
        self.assertGreater(cad(lentas), cad(filas))

    def test_actividad_de_dia_mayor_que_de_madrugada(self):
        import historia_lab as h
        dia = T0 - T0 % 86400 + 15 * 3600 + 5 * 3600      # 15:00 en Ecuador
        madrugada = T0 - T0 % 86400 + 3 * 3600 + 5 * 3600  # 03:00
        self.assertGreater(h.actividad(dia), h.actividad(madrugada))


class Correo(unittest.TestCase):
    def test_mailpit_por_defecto_y_smtp_real_con_variables(self):
        api = ApiFalsa({"mediatype": [{"mediatypeid": "1"}]})
        with mock.patch.dict(os.environ, {"SMTP_SERVIDOR": "", "SMTP_USUARIO": ""}):
            etapa5.correo(api)
        d = [p for m, p in api.llamadas if m == "mediatype.update"][-1]
        self.assertEqual((d["smtp_server"], d["smtp_port"], d["smtp_authentication"]), ("mailpit", 1025, 0))
        with mock.patch.dict(os.environ, {"SMTP_SERVIDOR": "smtp.ejemplo.ec", "SMTP_PUERTO": "587", "SMTP_SEGURIDAD": "starttls",
                                          "SMTP_USUARIO": "avisos", "SMTP_CLAVE": "x", "SMTP_REMITENTE": "zabbix@ejemplo.ec"}):
            etapa5.correo(api)
        d = [p for m, p in api.llamadas if m == "mediatype.update"][-1]
        self.assertEqual((d["smtp_server"], d["smtp_port"], d["smtp_security"], d["smtp_authentication"], d["username"]),
                         ("smtp.ejemplo.ec", 587, 1, 1, "avisos"))
