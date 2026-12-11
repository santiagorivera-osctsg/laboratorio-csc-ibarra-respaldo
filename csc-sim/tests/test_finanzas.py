import os
import sys
import unittest
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import finanzas as fin  # noqa: E402
import glpi_finanzas as gf  # noqa: E402
import inventario as inv  # noqa: E402


class Fichas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fichas = fin.fichas(inv.hosts())

    def test_todos_los_equipos_tienen_ficha_menos_kpi_y_entidad_externa(self):
        sin = {h["host"] for h in inv.hosts()} - set(self.fichas)
        self.assertEqual(sin, {"CSC-KPI", "SIS-ECU911-IBARRA"})

    def test_es_estable_entre_corridas(self):
        otra = fin.fichas(inv.hosts())
        self.assertEqual(otra["CAM-U046"], self.fichas["CAM-U046"])

    def test_lo_del_cliente_no_tiene_valor_ni_activo_fijo(self):
        for codigo in ("OLT-001", "FDT-007", "SRV-GESTOR-OLT"):
            f = self.fichas[codigo]
            self.assertTrue(f["del_cliente"])
            self.assertEqual((f["valor"], f["activo"], f["contrato"]), (0, None, None))

    def test_activos_fijos_unicos_y_solo_con_valor(self):
        activos = [f["activo"] for f in self.fichas.values() if f["activo"]]
        self.assertEqual(len(activos), len(set(activos)))
        self.assertTrue(all(f["valor"] for f in self.fichas.values() if f["activo"]))

    def test_fechas_de_la_implementacion_antes_de_operar(self):
        for f in self.fichas.values():
            self.assertLess(f["compra"], f["entrega"])
            self.assertLessEqual(f["entrega"], f["instalacion"])
            self.assertLess(f["instalacion"], fin.INICIO_OPERACION)

    def test_capex_dentro_del_presupuesto(self):
        r = fin.resumen(self.fichas)
        capex = next(p[4] for p in fin.PRESUPUESTOS if p[0] == fin.PPTO_CAPEX)
        self.assertLess(r["capex"], capex)
        self.assertAlmostEqual(sum(r["caja_capex"]), r["capex"], places=2)       # caja 70/20/10 = 100 %
        self.assertAlmostEqual(r["iva"], r["capex"] * 0.15, places=2)

    def test_cada_contrato_existe(self):
        for f in self.fichas.values():
            if f["contrato"]:
                self.assertIn(f["contrato"], fin.CONTRATOS)

    def test_inventario_de_zabbix_cabe_en_sus_campos(self):
        for f in self.fichas.values():
            for campo, valor in fin.inventario_zabbix(f).items():
                self.assertLessEqual(len(valor), 64, (f["codigo"], campo))
        z = fin.inventario_zabbix(self.fichas["CAM-U046"])
        self.assertTrue(z["contract_number"].startswith("CSC-CT-2025-01"))
        self.assertEqual(z["asset_tag"], self.fichas["CAM-U046"]["activo"])

    def test_meses(self):
        self.assertEqual(fin.meses(date(2025, 11, 15), date(2026, 1, 3)),
                         [date(2025, 11, 1), date(2025, 12, 1), date(2026, 1, 1)])


class Sql(unittest.TestCase):
    def ids(self):
        return {"proveedores": {}, "presupuestos": {n: i for i, (n, *_) in enumerate(fin.PRESUPUESTOS, 1)},
                "contratos": {n: i for i, n in enumerate(fin.CONTRATOS, 1)}, "estado_proyecto": 2,
                "estado_cerrado": 3, "responsable": 1, "grupo_proyecto": 1,
                "grupos": {g: i for i, g in enumerate(gf.TARIFA_HORA, 1)}}

    def test_genera_sql_completo(self):
        fichas = fin.fichas(inv.hosts())
        activos = {"CAM-U046": ("Peripheral", 29, 5), "OLT-001": ("NetworkEquipment", 3, 0)}
        s = gf.sql(fichas, activos, self.ids(), hoy=date(2026, 12, 11))
        self.assertIn("ON DUPLICATE KEY UPDATE", s)
        self.assertIn(fin.DEL_CLIENTE, s)
        self.assertEqual(s.count("INSERT INTO glpi_infocoms"), 2)
        self.assertEqual(s.count("INSERT INTO glpi_contracts_items"), 1)            # la OLT no tiene contrato
        self.assertTrue(s.rstrip().endswith("COMMIT;"))


if __name__ == "__main__":
    unittest.main()
