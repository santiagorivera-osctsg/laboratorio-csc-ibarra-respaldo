"""Alarma grave de Zabbix → falla en la bitácora → cierre al resolverse."""
import json
import os
import sys
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import fallas

T0 = 1_790_000_000


class ZabbixFalso:
    def __init__(self):
        self.triggers, self.eventos = [], {}

    def alarma(self, eid, host, nombre, clock=T0, prio=4):
        self.triggers.append({"priority": str(prio), "hosts": [{"host": host, "name": host + " visible"}],
                              "lastEvent": {"eventid": eid, "clock": str(clock), "name": nombre, "value": "1"}})
        self.eventos[eid] = {"eventid": eid, "r_eventid": "0", "clock": str(clock)}

    def resolver(self, eid, clock):
        self.triggers = [t for t in self.triggers if t["lastEvent"]["eventid"] != eid]
        self.eventos["r" + eid] = {"eventid": "r" + eid, "r_eventid": "0", "clock": str(clock)}
        self.eventos[eid]["r_eventid"] = "r" + eid

    def call(self, metodo, p):
        if metodo == "hostgroup.get":
            return [{"groupid": "1", "name": "CSC/Cámaras"}, {"groupid": "2", "name": "Linux servers"}]
        if metodo == "trigger.get":
            assert p["skipDependent"] and p["min_severity"] == 4 and p["groupids"] == ["1"]
            return self.triggers
        return [self.eventos[e] for e in p["eventids"] if e in self.eventos]


class Ciclo(unittest.TestCase):
    def setUp(self):
        self.z, self.r, self.vistas = ZabbixFalso(), fallas.Registro(), {}

    def ciclo(self, t):
        self.vistas = fallas.ciclo(self.z, self.r, self.vistas, T0 + t)
        return self.r.listar()

    def test_abre_una_vez_y_cierra_con_la_hora_de_zabbix(self):
        self.z.alarma("10", "RTR-SAI-01", "Router caído")
        self.ciclo(6)
        self.ciclo(11)
        f, = self.ciclo(16)
        self.assertEqual((f["estado"], f["nombre"], f["inicio"]), ("Abierta", "RTR-SAI-01 visible", fallas.iso(T0)))
        self.z.resolver("10", T0 + 90)
        f, = self.ciclo(100)
        self.assertEqual((f["estado"], f["cierre"]), ("Cerrada", fallas.iso(T0 + 90)))

    def test_espera_el_margen_de_la_causa_raiz(self):
        self.z.alarma("10", "RTR-SAI-01", "Router caído")
        self.assertEqual(self.ciclo(5), [])

    def test_agrupa_camara_y_switch_y_cierra_al_resolverse_ambas(self):
        self.z.alarma("10", "SWN-U046", "Puerto caído")
        self.z.alarma("11", "CAM-U046", "Flujo caído", T0 + 4)
        f, = self.ciclo(15)
        self.assertEqual((f["equipo"], len(f["alarmas"])), ("CAM-U046", 2))
        self.z.resolver("10", T0 + 30)
        self.assertEqual(self.ciclo(31)[0]["estado"], "Abierta")
        self.z.resolver("11", T0 + 40)
        self.assertEqual(self.ciclo(41)[0]["estado"], "Cerrada")

    def test_corte_de_gabinete_es_una_sola_falla(self):
        cam = next(c for c in fallas.inv.CAMARAS if c["fdt"] == "FDT-003")
        self.z.alarma("10", "OLT-001", f"{cam['id']}: corte de fibra (LOS) en pon1/9 de OLT-001")
        self.z.alarma("11", "FDT-003", "Posible corte de fibra", T0 + 2)
        self.z.alarma("12", "CSC-KPI", "Disponibilidad menor a 95 %")
        f, = self.ciclo(14)
        self.assertEqual((f["equipo"], f["titulo"], len(f["alarmas"])), ("FDT-003", "Posible corte de fibra", 2))

    def test_gabinete_que_llega_despues_absorbe_las_fallas_de_sus_camaras(self):
        cam = next(c for c in fallas.inv.CAMARAS if c["fdt"] == "FDT-003")
        self.z.alarma("10", cam["id"], "Cámara sin conexión")
        self.ciclo(14)
        self.z.alarma("11", "FDT-003", "Posible corte de fibra", T0 + 30)
        f, = self.ciclo(45)
        self.assertEqual((f["equipo"], f["inicio"], len(f["alarmas"])), ("FDT-003", fallas.iso(T0), 2))
        self.assertTrue(any("Se une FT-00001" in t["e"] for t in f["traza"]))

    def test_alarma_cerrada_a_mano_no_reabre_su_falla(self):
        self.z.alarma("10", "CAM-U046", "Caída")
        self.ciclo(15)
        self.z.eventos["10"]["r_eventid"] = "c10"            # cierre manual: el trigger sigue en problema
        self.z.eventos["c10"] = {"eventid": "c10", "r_eventid": "0", "clock": str(T0 + 20)}
        for t in (25, 30, 35):
            self.ciclo(t)
        self.assertEqual([f["estado"] for f in self.r.listar()], ["Cerrada"])

    def test_hora_con_zona(self):
        self.assertRegex(fallas.iso(T0), r"[+-]\d\d:\d\d$")

    def test_ont_de_un_nodo_se_agrupa_con_su_camara(self):
        self.z.alarma("10", "CAM-U017", "Cámara sin conexión")
        self.z.alarma("11", "OLT-001", "CAM-U017: nodo sin energía (dying gasp) en pon1/10")
        self.assertEqual([f["equipo"] for f in self.ciclo(14)], ["CAM-U017"])

    def test_sintoma_que_asoma_al_recuperarse_la_causa_no_abre_falla(self):
        self.z.alarma("20", "CAM-U046", "Cámara sin conexión")     # ocurrió hace rato; su causa raíz la ocultaba
        self.assertEqual(self.ciclo(90), [])
        self.assertEqual(self.ciclo(120), [])
        self.z.resolver("20", T0 + 125)
        self.assertEqual(self.ciclo(200), [])

    def test_sintoma_que_persiste_tras_la_gracia_si_abre_falla(self):
        self.z.alarma("20", "CAM-U046", "Cámara sin conexión")
        self.assertEqual(self.ciclo(90), [])
        self.assertEqual(len(self.ciclo(151)), 1)

    def test_nueva_alarma_tras_el_cierre_abre_otra_falla(self):
        self.z.alarma("10", "CAM-U046", "Caída")
        self.ciclo(15)
        self.z.resolver("10", T0 + 30)
        self.ciclo(31)
        self.z.alarma("12", "CAM-U046", "Caída", T0 + 60)
        self.assertEqual([f["estado"] for f in self.ciclo(72)], ["Abierta", "Cerrada"])

    def test_alarma_borrada_en_zabbix_no_deja_la_falla_abierta(self):
        self.z.alarma("10", "CAM-U046", "Caída")
        self.ciclo(15)
        self.z.triggers, self.z.eventos = [], {}
        f, = self.ciclo(30)
        self.assertEqual(f["estado"], "Cerrada")
        self.assertIn("ya no existe", f["traza"][1]["e"])

    def test_si_zabbix_falla_no_se_cierra_nada(self):
        self.z.alarma("10", "CAM-U046", "Caída")
        self.ciclo(15)
        self.z.call = lambda *a: (_ for _ in ()).throw(OSError("sin red"))
        with self.assertRaises(OSError):
            self.ciclo(30)
        self.assertEqual(self.r.listar()[0]["estado"], "Abierta")


class Http(unittest.TestCase):
    def setUp(self):
        z, self.r = ZabbixFalso(), fallas.Registro()
        z.alarma("10", "CAM-U046", "Caída")
        fallas.ciclo(z, self.r, {}, T0 + 15)
        self.s = fallas.crear_servidor(self.r, {"ok": 0.0}, 0)
        threading.Thread(target=self.s.serve_forever, daemon=True).start()
        self.addCleanup(self.s.server_close)
        self.addCleanup(self.s.shutdown)

    def pedir(self, ruta, datos=None, tipo="application/json"):
        cuerpo = None if datos is None else json.dumps(datos).encode()
        try:
            with urlopen(Request(f"http://127.0.0.1:{self.s.server_port}{ruta}", cuerpo, {"Content-Type": tipo})) as r:
                return r.status, json.load(r)
        except HTTPError as e:
            with e:
                return e.code, json.load(e)

    def test_lista_e_informa_desconexion(self):
        cod, d = self.pedir("/fallas")
        self.assertEqual((cod, d["conectado"], d["fallas"][0]["id"]), (200, False, "FT-00001"))

    def test_gestion_solo_una_vez_y_nota(self):
        self.assertEqual(self.pedir("/fallas/FT-00001/gestion", {"por": "Ana"})[1]["estado"], "En gestión")
        self.assertEqual(self.pedir("/fallas/FT-00001/gestion", {"por": "Ana"})[0], 409)
        cod, f = self.pedir("/fallas/FT-00001/nota", {"por": "Ana", "nota": "En camino"})
        self.assertEqual((cod, f["traza"][-1]["e"], f["traza"][-1]["por"]), (200, "Nota: En camino", "Ana"))

    def test_rechaza_entradas_invalidas(self):
        self.assertEqual(self.pedir("/fallas/FT-00001/nota", {"por": "Ana", "nota": " "})[0], 400)
        self.assertEqual(self.pedir("/fallas/FT-00001/nota", [1])[0], 400)
        self.assertEqual(self.pedir("/fallas/FT-00099/nota", {"por": "A", "nota": "x"})[0], 404)
        self.assertEqual(self.pedir("/fallas/FT-00001/gestion", {"por": "A"}, "text/plain")[0], 415)
        self.assertEqual(self.pedir("/fallas/FT-00001/nota", {"por": "A", "nota": "x" * 9000})[0], 413)
        anidado = Request(f"http://127.0.0.1:{self.s.server_port}/fallas/FT-00001/nota", b"[" * 5000, {"Content-Type": "application/json"})
        with self.assertRaises(HTTPError) as e:
            urlopen(anidado)
        e.exception.close()
        self.assertEqual(e.exception.code, 400)


if __name__ == "__main__":
    unittest.main()
