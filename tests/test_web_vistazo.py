"""Web: panel "de un vistazo" con los tres cruces, y pantalla grande en columnas."""

import re
import unittest
from datetime import timedelta

from corredor import conditions, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run

CRUCES = ("primera_angostura", "punta_arenas_porvenir", "rio_verde")
TODOS = {"punta_delgada": 30, "bahia_azul": 30, "punta_arenas": 30, "porvenir": 30, "rio_verde": 30}


def pagina(snap=None):
    snap = snap or conditions.snapshot(now=NOW, fetch_forecast=False)
    return web.render(snap, now=NOW), snap


def panel(html):
    return re.search(r'<nav class="vistazo".*?</nav>', html, re.S).group(0)


class Vistazo(TempDataDir):
    def test_tres_enlaces_y_cada_uno_lleva_a_su_tarjeta(self):
        add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
        html, _ = pagina()
        enlaces = re.findall(r'href="#(cruce-[a-z_]+)"', panel(html))
        self.assertEqual(enlaces, [f"cruce-{c}" for c in CRUCES])
        for destino in enlaces:
            self.assertEqual(html.count(f'id="{destino}"'), 1)

    def test_el_panel_dice_que_hacer_y_el_porcentaje_va_solo_en_la_tarjeta(self):
        add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
        add_forecast(NOW, [30] * 48)
        html, snap = pagina()
        self.assertIn("Normal", panel(html))
        self.assertIn("Sin riesgo relevante", panel(html))
        self.assertNotIn("Probabilidad de suspensión", panel(html))   # no repetir el % del medidor
        for st in snap.routes:
            p, _ = conditions.prob_mostrada(snap, st)
            self.assertIn(f'aria-label="Probabilidad de suspensión', html)
            self.assertIn(conditions.pct(p), html)

    def test_cruce_suspendido_se_marca_en_rojo_y_sin_probabilidad(self):
        add_run(NOW - timedelta(minutes=5), {**TODOS, "punta_delgada": 100}, "SUSPENDIDO")
        html, _ = pagina()
        primero = panel(html).split("</a>")[0]
        self.assertIn('class="v-alto"', primero)
        self.assertIn("Suspendido", primero)
        self.assertIn("Según TABSA", primero)
        self.assertNotIn("Probabilidad", primero)
        self.assertNotIn("Sin riesgo relevante", primero)

    def test_pantalla_grande_en_columnas_y_celular_en_una(self):
        add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
        html, _ = pagina()
        self.assertIn('<div class="cruces" id="cruces">', html)
        self.assertIn("@media (min-width:1024px)", html)
        self.assertIn("grid-template-columns:repeat(3,minmax(0,1fr))", html)


if __name__ == "__main__":
    unittest.main()
