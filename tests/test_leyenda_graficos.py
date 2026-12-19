"""Leyenda de los gráficos: dice qué es cada barra y cada color, sin jerga."""

import re

from corredor import config, web


class LeyendaTest(__import__("unittest").TestCase):
    def test_explica_medido_y_pronostico_con_palabras_simples(self):
        h = web._leyenda()
        self.assertIn("llena = ya pasó (medida)", h)
        self.assertIn("solo contorno = por venir (pronóstico)", h)
        self.assertNotIn(">Medido<", h)
        self.assertNotIn(">probable<", h)

    def test_colores_dicen_de_que_riesgo_hablan_y_usan_los_cortes_reales(self):
        h = web._leyenda()
        alto, medio = (int(round(c * 100)) for c, _ in config.RISK_LEVELS[:2])
        self.assertIn("riesgo de que TABSA suspenda", h)
        self.assertIn(f"menos de {medio} %", h)
        self.assertIn(f"{medio} a {alto} %", h)
        self.assertIn(f"más de {alto} %", h)
        self.assertIn("suspensión probable", h)

    def test_franja_de_fondo_solo_con_cierre(self):
        self.assertNotIn("Franja de fondo", web._leyenda())
        self.assertIn("Franja de fondo: Suspendido (TABSA)", web._leyenda(con_cierre=True))

    def test_medida_y_pronostico_no_usan_dos_verdes_parecidos(self):
        css = web.CSS
        past = re.search(r"\.lg-past\{[^}]*\}", css).group(0)
        fc = re.search(r"\.lg-fc\{[^}]*\}", css).group(0)
        self.assertNotIn("--ok", past + fc)
