"""Estética fueguina: barra de atajos fija, secciones plegables y colores de la bandera (azul y naranja)."""

import re
from datetime import timedelta

from corredor import conditions, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run


class EsteticaTest(TempDataDir):
    def setUp(self):
        super().setUp()
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 40}, "NORMAL")
        add_forecast(NOW, [40] * 48)
        self.html = web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW)

    def test_cada_atajo_apunta_a_una_seccion_que_existe(self):
        nav = self.html.split('<nav class="snav"')[1].split("</nav>")[0]
        destinos = re.findall(r'href="#([^"]+)"', nav)
        self.assertIn("cruces", destinos)
        self.assertIn("planificador", destinos)
        for d in destinos:
            self.assertIn(f'id="{d}"', self.html, f"el atajo #{d} no lleva a ningún lado")

    def test_secciones_secundarias_plegadas_y_planificador_abierto(self):
        self.assertIn('<details class="sec" open><summary><h2>¿A qué hora salgo?</h2>', self.html)
        self.assertIn('<details class="sec"><summary><h2>Historial</h2>', self.html)
        self.assertIn('<details class="sec"><summary><h2>Cómo calculamos la probabilidad</h2>', self.html)

    def test_cada_details_se_cierra(self):
        self.assertEqual(self.html.count("<details"), self.html.count("</details>"))

    def test_colores_de_la_bandera(self):
        for color in ("#2ea8ff", "#ff8a1f"):
            self.assertIn(color, web.CSS)
        self.assertNotIn("124,92,255", web.CSS)   # se fue el violeta


class PanelSinContradiccionTest(TempDataDir):
    def _panel(self, rafaga):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": rafaga}, "NORMAL")
        add_forecast(NOW, [rafaga] * 48)
        html = web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW)
        return html.split('<nav class="vistazo"')[1].split("</nav>")[0]

    def test_normal_solo_con_riesgo_bajo(self):
        self.assertIn("<em>Normal</em>", self._panel(30))

    def test_con_riesgo_alto_y_tabsa_normal_no_dice_normal(self):
        panel = self._panel(110)
        self.assertNotIn("<em>Normal</em>", panel)
        self.assertIn("Probable suspensión", panel)
        self.assertIn("TABSA: normal", panel)
