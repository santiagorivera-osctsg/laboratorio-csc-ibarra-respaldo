import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import glpi_cmdb as c  # noqa: E402


def host(nombre, grupos, tags=None, lat="0.35", lon="-78.12", ip="", visible=None, hostid="100"):
    return {"hostid": hostid, "host": nombre, "name": visible or nombre,
            "hostgroups": [{"name": g} for g in grupos],
            "tags": [{"tag": k, "value": v} for k, v in (tags or {}).items()],
            "interfaces": [{"ip": ip}] if ip else [],
            "inventory": {"location_lat": lat, "location_lon": lon, "oob_ip": ""}}


CAM = host("CAM-U101", ["CSC/Cámaras/Urbano", "CSC/Nodos por FDT/FDT-001"],
           {"zona": "Urbano Centro", "tipo": "Domo fija 1080p", "servicio": "Videovigilancia"}, ip="100.64.0.2",
           visible="CAM-U101 · Urbano Centro", hostid="11918")
ONT = host("ONT-00002", ["CSC/Nodos de videovigilancia/ONT"], {"zona": "Urbano Centro", "camara": "CAM-U101"})


class Clasificar(unittest.TestCase):
    def test_camara_es_periferico_con_modelo_de_la_etiqueta(self):
        self.assertEqual(c.clasificar(CAM), {"clase": "Peripheral", "tipo": "Cámara IP", "fabricante": None,
                                             "modelo": "Domo fija 1080p"})

    def test_ont_es_equipo_de_red_nokia(self):
        r = c.clasificar(ONT)
        self.assertEqual((r["clase"], r["fabricante"], r["modelo"]), ("NetworkEquipment", "Nokia", "G-010G-Q"))

    def test_energia_por_prefijo(self):
        self.assertEqual(c.clasificar(host("UPS-CSC-01", ["CSC/Energía"]))["tipo"], "UPS")
        self.assertEqual(c.clasificar(host("RECT-SAI-01", ["CSC/Energía"]))["clase"], "PDU")
        self.assertEqual(c.clasificar(host("AMB-DC-CSC", ["CSC/Energía"]))["clase"], "Peripheral")

    def test_enlaces_son_lineas_y_almacenamiento_es_computador(self):
        self.assertEqual(c.clasificar(host("ENL-ECU911", ["CSC/Red/Enlaces externos"]))["clase"], "Line")
        self.assertEqual(c.clasificar(host("STG-NAS-01", ["CSC/Servidores/Video"]))["tipo"], "Almacenamiento de video")

    def test_indicadores_y_grupos_ajenos_no_son_equipos(self):
        self.assertIsNone(c.clasificar(host("CSC-KPI", ["CSC/Indicadores"])))
        self.assertIsNone(c.clasificar(host("X", ["Otro grupo"])))


class Ubicacion(unittest.TestCase):
    def test_camara_switch_y_ont_comparten_el_nodo(self):
        self.assertEqual(c.ruta_ubicacion(CAM, "Peripheral"), ["Ibarra", "Urbano Centro", "Nodo CAM-U101"])
        self.assertEqual(c.ruta_ubicacion(ONT, "NetworkEquipment"), ["Ibarra", "Urbano Centro", "Nodo CAM-U101"])

    def test_fdt_sitio_y_lineas(self):
        fdt = host("FDT-001", ["CSC/Planta externa/FDT"])
        self.assertEqual(c.ruta_ubicacion(fdt, "PassiveDCEquipment"), ["Ibarra", "Planta externa", "FDT-001"])
        rtr = host("RTR-SAI-01", ["CSC/Red/Routers"], {"sitio": "Central San Antonio"})
        self.assertEqual(c.ruta_ubicacion(rtr, "NetworkEquipment"), ["Ibarra", "Central San Antonio"])
        self.assertIsNone(c.ruta_ubicacion(host("ENL-E01", ["CSC/Red/Enlaces IP-MPLS"]), "Line"))

    def test_coordenadas_fuera_de_ecuador_se_ignoran(self):
        self.assertEqual(c.coordenadas(CAM), (0.35, -78.12))
        self.assertIsNone(c.coordenadas(host("Zabbix server", [], lat="56.97612", lon="24.16553")))
        self.assertIsNone(c.coordenadas(host("X", [], lat="", lon="")))


class Ficha(unittest.TestCase):
    IDS = {("PeripheralType", "Cámara IP"): 1, ("PeripheralModel", "Domo fija 1080p"): 2,
           ("State", "En servicio"): 3, ("State", "Con alarma activa"): 4,
           "ubicacion": {"Ibarra > Urbano Centro > Nodo CAM-U101": 9}}

    def test_campos_del_activo(self):
        clase = {**c.clasificar(CAM), "estado": "Con alarma activa"}
        f = c.ficha(CAM, clase, self.IDS)
        self.assertEqual((f["name"], f["peripheraltypes_id"], f["peripheralmodels_id"], f["states_id"],
                          f["locations_id"], f["otherserial"]), ("CAM-U101", 1, 2, 4, 9, "ZBX-11918"))
        self.assertIn("IP de gestión: 100.64.0.2", f["comment"])
        self.assertIn("filter_host=CAM-U101", f["comment"])

    def test_diferencias_ignora_tipos_y_saltos_de_linea(self):
        actual = {"name": "A", "states_id": 3, "comment": "x\r\ny"}
        self.assertEqual(c.diferencias(actual, {"name": "A", "states_id": "3", "comment": "x\ny"}), {})
        self.assertEqual(c.diferencias(actual, {"states_id": 4}), {"states_id": 4})


class Tickets(unittest.TestCase):
    def test_prefiere_el_codigo_del_host(self):
        contenido = "&lt;p&gt;Equipo: CAM-U101 · Urbano Centro&lt;br&gt;Código: CAM-U101&lt;br&gt;Alarma: x&lt;/p&gt;"
        self.assertEqual(c.nombre_en_ticket(contenido), "CAM-U101")

    def test_tickets_antiguos_usan_el_nombre_visible(self):
        self.assertEqual(c.nombre_en_ticket("<p>Inicio: hoy<br>Equipo: UPS centro de datos 40 kVA<br>Alarma: y</p>"),
                         "UPS centro de datos 40 kVA")
        self.assertIsNone(c.nombre_en_ticket("sin datos"))

    def test_mensaje_original_de_zabbix_en_ingles(self):
        contenido = "<dl><dd><b>Problem name:</b> x</dd><dd><b>Host:</b> CAM-U101 · Urbano Centro</dd></dl>"
        self.assertEqual(c.nombre_en_ticket(contenido), "CAM-U101 · Urbano Centro")



class Terceros(unittest.TestCase):
    def test_equipo_de_tercero_por_etiquetas_de_zabbix(self):
        olt = host("OLT-001", ["CSC/Red/OLT GPON"], {"responsable": "tercero", "causa_tercero": "OLT y fibra troncal del cliente"})
        self.assertEqual(c.causa_tercero(olt), "OLT y fibra troncal del cliente")
        self.assertIsNone(c.causa_tercero(CAM))


class CausaComun(unittest.TestCase):
    from datetime import datetime as _dt
    T0 = _dt(2026, 12, 11, 7, 25)
    NODO = "Ibarra > Urbano Centro > Nodo CAM-U101"

    def t(self, i, minutos, nodo=None, cierre=None):
        from datetime import timedelta
        return {"id": i, "fecha": self.T0 + timedelta(minutes=minutos), "nodo": nodo or self.NODO,
                "cierre": None if cierre is None else self.T0 + timedelta(minutes=cierre)}

    def test_un_ticket_nuevo_del_mismo_nodo_se_une_al_abierto(self):
        self.assertEqual(c.ticket_principal(self.t(30, 3), [self.t(28, 0), self.t(29, 1, "Ibarra > CSC Ibarra")]), 28)

    def test_se_une_al_recien_resuelto_porque_el_flujo_vuelve_tarde(self):
        self.assertEqual(c.ticket_principal(self.t(30, 5), [self.t(28, 0, cierre=4)]), 28)

    def test_un_corte_posterior_del_mismo_nodo_es_una_falla_nueva(self):
        self.assertIsNone(c.ticket_principal(self.t(32, 10), [self.t(28, 0, cierre=4)]))

    def test_otro_nodo_es_una_falla_nueva(self):
        self.assertIsNone(c.ticket_principal(self.t(30, 3, "Ibarra > Urbano Sur > Nodo CAM-U009"), [self.t(28, 0)]))

    def fdt(self, i, minutos, cierre=None, nodo=None, es_fdt=False):
        return {**self.t(i, minutos, nodo, cierre), "fdt": "FDT-001", "es_fdt": es_fdt}

    def test_el_corte_de_la_fdt_reune_las_los_que_llegaron_antes(self):
        f = self.fdt(42, 2, es_fdt=True, nodo="x")
        self.assertEqual(c.ticket_principal(self.fdt(40, 0), [f]), 42)
        self.assertEqual(c.ticket_principal(self.fdt(43, 3, nodo="Ibarra > Urbano Sur > Nodo CAM-U009"), [f]), 42)
        self.assertIsNone(c.ticket_principal(f, [self.fdt(40, 0)]))           # la FDT es la causa raíz

    def test_las_los_abiertas_mientras_la_fdt_seguia_abierta_van_juntas(self):
        self.assertEqual(c.ticket_principal(self.fdt(43, 3), [self.fdt(42, 0, cierre=5, es_fdt=True)]), 42)

    def test_una_fdt_resuelta_hace_rato_no_reune_fallas_nuevas(self):
        self.assertIsNone(c.ticket_principal(self.fdt(50, 30), [self.fdt(42, 0, cierre=5, es_fdt=True)]))

    def test_grupo_de_una_los_reportada_por_la_olt(self):
        cam = host("CAM-U051", ["CSC/Cámaras/Urbano"], {"zona": "Urbano Noreste", "fdt": "FDT-004"})
        fdt = host("FDT-004", ["CSC/Planta externa/FDT"])
        hs = {"CAM-U051": cam, "FDT-004": fdt}
        g = c.grupo_de("Alarma grave: CAM-U051: corte de fibra (LOS) en pon1/9 de OLT-001", "OLT-001", hs)
        self.assertEqual(g, {"fdt": "FDT-004", "nodo": "Ibarra > Urbano Noreste > Nodo CAM-U051", "es_fdt": False})
        self.assertEqual(c.grupo_de("Posible corte de fibra en FDT-004", "FDT-004", hs)["es_fdt"], True)

    def test_solo_agrupa_nodos_de_camara(self):
        self.assertIsNone(c.ticket_principal(self.t(30, 1, "Ibarra > CSC Ibarra"), [self.t(28, 0, "Ibarra > CSC Ibarra")]))
        self.assertIsNone(c.ticket_principal(self.t(28, 0), [self.t(28, 0)]))

    def test_nodo_de_cada_equipo(self):
        self.assertEqual(c.nodo_de(ONT), self.NODO)
        self.assertIsNone(c.nodo_de(host("SRV-AD-01", ["CSC/Servidores/Infraestructura"], {"sitio": "CSC Ibarra"})))


if __name__ == "__main__":
    unittest.main()
