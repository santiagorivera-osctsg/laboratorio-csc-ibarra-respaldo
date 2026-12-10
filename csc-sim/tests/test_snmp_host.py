"""Zabbix exige que el host tenga interfaz SNMP antes de enlazarle una plantilla SNMP."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import inventario as inv
import provision

TIDS = {**{k: k for k in provision.PLANTILLAS}, "snmp_equipo": "snmp", "snmp_ont": "ont"}


class ApiFalsa:
    def __init__(self, existe):
        self.existe, self.llamadas = existe, []

    def call(self, metodo, params):
        self.llamadas.append((metodo, params))
        if metodo == "host.get":
            return [{"hostid": "1"}] if self.existe else []
        return {"hostids": ["1"], "groupids": ["1"], "interfaceids": ["1"]} if metodo.endswith("create") else []


class InterfazAntesDePlantilla(unittest.TestCase):
    def correr(self, existe):
        api = ApiFalsa(existe)
        h = next(x for x in inv.hosts() if x["host"] == "SW-CORE-01")
        provision.ensure_host(api, h, TIDS, {})
        return api.llamadas

    def test_host_existente(self):
        metodos = [m for m, _ in self.correr(True)]
        self.assertIn("host.massadd", metodos)
        self.assertLess(metodos.index("host.massadd"), metodos.index("host.update"))

    def test_host_nuevo(self):
        params = dict(self.correr(False))["host.create"]
        self.assertEqual([(i["type"], i["port"]) for i in params["interfaces"]], [(2, "16121")])


if __name__ == "__main__":
    unittest.main()
