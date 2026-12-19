"""Web: el planificador se resume en una frase cuando todo está tranquilo."""

import unittest
from datetime import timedelta

from corredor import conditions, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run

TODOS = {"punta_delgada": 30, "bahia_azul": 30, "punta_arenas": 30, "porvenir": 30, "rio_verde": 30}


class Planificador(TempDataDir):
    def html(self):
        add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
        add_forecast(NOW, [30] * 48)
        return web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW, pagina="a-que-hora-salgo")

    def test_la_grilla_va_dentro_de_un_desplegable(self):
        h = self.html()
        self.assertEqual(h.count('id="plan-det"'), 1)
        self.assertIn("Ver todas las horas", h)
        self.assertLess(h.index('id="plan-det"'), h.index('id="plan-grid"'))

    def test_el_script_resume_si_todo_es_riesgo_bajo(self):
        js = web.JS
        self.assertIn("Todo tranquilo", js)
        self.assertIn("lvl(mx)==='bajo'", js)
        # con riesgo medio o alto el desplegable queda abierto
        self.assertIn("det.open=!calm", js)


if __name__ == "__main__":
    unittest.main()
