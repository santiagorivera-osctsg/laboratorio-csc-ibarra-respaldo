"""Una instalación nueva no debe quedar con la contraseña de fábrica de Admin."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import main
from zbx import ZabbixError


class ApiFalsa:
    clave_real = "zabbix"
    actualizaciones = []

    def __init__(self, url, usuario, clave):
        self.clave = clave

    def wait_ready(self, log=print):
        if self.clave != ApiFalsa.clave_real:
            raise ZabbixError("user.login: Incorrect user name or password")
        return "8.0.0"

    def call(self, metodo, p):
        if metodo == "user.get":
            return [{"userid": "1"}]
        ApiFalsa.actualizaciones.append(p)
        ApiFalsa.clave_real = p["passwd"]
        return {"userids": ["1"]}


class ClaveAdmin(unittest.TestCase):
    def setUp(self):
        ApiFalsa.clave_real, ApiFalsa.actualizaciones = "zabbix", []
        p = mock.patch.object(main, "API", ApiFalsa)
        p.start()
        self.addCleanup(p.stop)

    def test_cambia_la_inicial_una_sola_vez(self):
        with mock.patch.dict(os.environ, {"ZBX_PASSWORD": "Nueva-123", "ZBX_URL": "x"}):
            self.assertTrue(main.asegurar_clave_admin(lambda *a: None))
            self.assertFalse(main.asegurar_clave_admin(lambda *a: None))
        self.assertEqual(ApiFalsa.actualizaciones, [{"userid": "1", "current_passwd": "zabbix", "passwd": "Nueva-123"}])

    def test_laboratorio_local_con_la_clave_de_fabrica_no_cambia_nada(self):
        with mock.patch.dict(os.environ, {"ZBX_PASSWORD": "zabbix", "ZBX_URL": "x"}):
            self.assertFalse(main.asegurar_clave_admin(lambda *a: None))
        self.assertEqual(ApiFalsa.actualizaciones, [])


if __name__ == "__main__":
    unittest.main()
