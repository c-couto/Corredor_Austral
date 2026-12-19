"""Textos que confundían o prometían de más en la web."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from corredor import conditions, model, web

from .helpers import TempDataDir
from .test_web_alerts import add_run

AHORA = datetime(2026, 12, 8, 20, 0, tzinfo=timezone.utc)   # martes 8/12, 17:00 local


class Fechas(unittest.TestCase):
    def test_un_martes_viejo_no_parece_el_de_hoy(self):
        self.assertEqual(web._day_label(AHORA - timedelta(days=14), AHORA), "martes 24/11")

    def test_hoy_ayer_manana_y_dias_que_vienen(self):
        for delta, esperado in ((0, "hoy"), (-1, "ayer"), (1, "mañana"), (2, "jueves")):
            self.assertEqual(web._day_label(AHORA + timedelta(days=delta), AHORA), esperado)


class Textos(TempDataDir):
    def _pagina(self, pagina=None):
        add_run(AHORA - timedelta(minutes=5), {"punta_delgada": 30, "punta_arenas": 30}, "NORMAL")
        return web.render(conditions.snapshot(AHORA, fetch_forecast=False), AHORA, pagina=pagina)

    def test_con_suficientes_zarpes_no_dice_que_faltan(self):
        with mock.patch.object(model, "events_for", return_value=11):
            pagina = self._pagina("metodo")
        self.assertIn("ya hay 11 zarpes cancelados", pagina)
        self.assertNotIn("zarpes cancelados; hay 11", pagina)

    def test_con_pocos_sigue_diciendo_cuantos_faltan(self):
        with mock.patch.object(model, "events_for", return_value=3):
            self.assertIn("hacen falta 8 zarpes cancelados; hay 3", self._pagina("metodo"))

    def test_no_se_promete_seguridad_ni_inmediatez(self):
        pagina = self._pagina()
        self.assertNotIn("es seguro", pagina)
        self.assertNotIn("Aviso inmediato", pagina)

    def test_el_camion_no_muestra_mas_de_95(self):
        with open(web.__file__, encoding="utf-8") as f:
            self.assertIn("pc>95?'Más de 95':pc", f.read())

    def test_al_imprimir_se_conservan_los_colores(self):
        self.assertIn("print-color-adjust:exact", web.CSS)


if __name__ == "__main__":
    unittest.main()
