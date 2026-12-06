"""El acceso a "En vivo" de la página principal: con un cruce suspendido, el barquito queda quieto."""

import unittest
from datetime import timedelta

from corredor import conditions, web

from .test_web_alerts import NOW, add_run
from .helpers import TempDataDir


class EnVivoParado(TempDataDir):
    def _html(self):
        return web._envivo(conditions.snapshot(NOW))

    def test_todo_normal_el_barco_cruza(self):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 30}, "NORMAL")
        html = self._html()
        self.assertNotIn("parado", html)
        self.assertIn("EN VIVO · demo", html)

    def test_con_un_cruce_suspendido_el_barco_no_cruza(self):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 80}, "SUSPENDIDO")
        html = self._html()
        self.assertIn('class="envivo parado"', html)
        self.assertNotIn("EN VIVO", html)
        self.assertIn(".envivo.parado .ev-barco", web.ENVIVO_CSS)  # el CSS lo detiene

    def test_sin_datos_no_se_afirma_nada(self):
        self.assertNotIn("parado", self._html())

    def test_la_pagina_completa_usa_el_acceso_filtrado(self):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 80}, "SUSPENDIDO")
        page = web.render(conditions.snapshot(NOW), NOW)
        self.assertIn("envivo parado", page)
        self.assertNotIn("{parado}", page)
        self.assertNotIn("{etiqueta}", page)


if __name__ == "__main__":
    unittest.main()
