"""Verificación de documentos: la firma del QR no se puede falsificar y la página no muestra el contenido."""
import os
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import verificacion as v


class Firma(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.dir.cleanup)
        p = mock.patch.multiple(v, REGISTRO=os.path.join(self.dir.name, "registro.json"), REPORTES=self.dir.name)
        p.start()
        self.addCleanup(p.stop)
        e = mock.patch.dict(os.environ, {"VERIFICACION_CLAVE": "clave-de-prueba"})
        e.start()
        self.addCleanup(e.stop)

    def test_firma_valida_y_alterada(self):
        t = v.firmar("RPT-1")
        self.assertEqual(v.comprobar(t), "RPT-1")
        self.assertIsNone(v.comprobar(t[:-1] + ("A" if t[-1] != "A" else "B")))
        self.assertIsNone(v.comprobar("basura"))

    def test_otra_clave_no_valida(self):
        t = v.firmar("RPT-1")
        with mock.patch.dict(os.environ, {"VERIFICACION_CLAVE": "otra"}):
            self.assertIsNone(v.comprobar(t))

    def test_sin_clave_no_firma(self):
        with mock.patch.dict(os.environ, {"VERIFICACION_CLAVE": ""}):
            with self.assertRaises(RuntimeError):
                v.firmar("RPT-1")

    def test_pagina_segun_estado(self):
        self.assertIn("Firma no válida", v.pagina("x.y"))
        self.assertIn("no registrado", v.pagina(v.firmar("RPT-2")))
        v.registrar("RPT-3", documento="Reporte <b>", emitido="hoy", huella="abc")
        p = v.pagina(v.firmar("RPT-3"))
        self.assertIn("Documento auténtico", p)
        self.assertIn("Reporte &lt;b&gt;", p)
        self.assertIn("abc", p)


if __name__ == "__main__":
    unittest.main()
