"""Lo que se midió en celular (360 px de ancho, 3G): tablas que no se cortan y letra mínima legible."""

import re
import unittest
from datetime import timedelta

from datetime import datetime, timezone

from corredor import conditions, resultados, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_run


class WebMovil(TempDataDir):
    def _pagina(self):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 40}, "NORMAL")
        return web.render(conditions.snapshot(NOW), NOW)

    def test_las_tablas_de_como_nos_fue_se_deslizan_en_vez_de_cortarse(self):
        from . import test_resultados as tr
        tr.estado(tr.E, "NORMAL")
        tr.estado(tr.E + timedelta(hours=3), "SUSPENDIDO")
        tr.pred("primera_angostura", "hora", tr.E, tr.E.replace(minute=0) + timedelta(hours=3), "3", 0.8, 85)
        html = web._como_nos_fue(resultados.calcular(tr.NOW), tr.NOW)
        self.assertIn('<table class="nf"', html)
        self.assertEqual(html.count('<table class="nf"'), html.count('<div class="tscroll"><table class="nf"'))
        self.assertIn(".tscroll{overflow-x:auto}", web.CSS)

    def test_la_leyenda_del_reloj_no_baja_de_9_6_px(self):
        m = re.search(r"\.gauge-in span\{font-size:([0-9.]+)rem", web.CSS)
        self.assertIsNotNone(m)
        self.assertGreaterEqual(float(m.group(1)) * 16, 9.6)

    def test_la_pagina_es_liviana(self):
        # el HTML va solo (sin fuentes ni imágenes externas): en 3G tiene que seguir cargando rápido
        pagina = self._pagina()
        self.assertLess(len(pagina.encode("utf-8")), 150_000)
        self.assertNotRegex(pagina, r'<link[^>]+rel="stylesheet"|<script[^>]+src=')


if __name__ == "__main__":
    unittest.main()
