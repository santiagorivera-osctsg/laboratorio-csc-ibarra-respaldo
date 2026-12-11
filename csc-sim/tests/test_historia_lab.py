"""Historia sintética de la analítica: debe parecerse al valor en vivo para que el gráfico no muestre un escalón."""
import os
import random
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import historia_lab as hl

T0 = 1_790_000_000


class CuadrosPorSegundo(unittest.TestCase):
    def test_fps_como_en_vivo_con_un_analisis_por_segundo(self):
        rnd = random.Random(1)
        fps = [hl.valores_analitica("CAM-U046", T0 + i * 60, rnd)["csc.ia.fps"] for i in range(500)]
        self.assertGreaterEqual(min(fps), 0.94)
        self.assertLessEqual(max(fps), 1.0)


if __name__ == "__main__":
    unittest.main()
