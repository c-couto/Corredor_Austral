"""Resumen "Hoy" (una frase por cruce) y datos para Google: título, descripción, canonical, sitemap."""

import json
import re
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest import mock

from corredor import config, conditions, resumen_hoy, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run


class ResumenHoyTest(TempDataDir):
    def snap(self, gusts, status="NORMAL", pron=None):
        add_run(NOW - timedelta(minutes=5), gusts, status)
        add_forecast(NOW, pron if pron is not None else [40] * 48)
        return conditions.snapshot(now=NOW, fetch_forecast=False)

    def test_todo_tranquilo(self):
        snap = self.snap({"punta_delgada": 30, "punta_arenas": 30, "porvenir": 30, "rio_verde": 30})
        pa = next(i for i in resumen_hoy.items(snap) if i.key == "primera_angostura")
        self.assertEqual(pa.nivel, "bajo")
        self.assertIn("Sin riesgo relevante", pa.consejo)
        self.assertEqual(pa.corto, "Primera Angostura normal")

    def test_riesgo_mas_tarde_dice_cruzar_antes(self):
        snap = self.snap({"punta_delgada": 30}, pron=[30] * 4 + [110] * 6 + [30] * 38)
        pa = next(i for i in resumen_hoy.items(snap) if i.key == "primera_angostura")
        self.assertIn("Conviene cruzar antes de las", pa.consejo)
        self.assertIn("riesgo alto", pa.corto)

    def test_suspendido_no_dice_normal(self):
        snap = self.snap({"punta_delgada": 100}, status="SUSPENDIDO", pron=[100] * 6 + [30] * 42)
        pa = next(i for i in resumen_hoy.items(snap) if i.key == "primera_angostura")
        self.assertEqual(pa.nivel, "alto")
        self.assertIn("suspendido según TABSA", pa.corto)
        self.assertIn("reabre cuando TABSA lo informe", pa.consejo)

    def test_frase_del_dia(self):
        snap = self.snap({"punta_delgada": 30})
        h = resumen_hoy.headline(snap)
        self.assertTrue(h.startswith("Hoy, "))
        self.assertIn("Primera Angostura", h)
        self.assertLessEqual(len(resumen_hoy.meta_description(snap)), 301)


class SeoTest(TempDataDir):
    def setUp(self):
        super().setUp()
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 30}, "NORMAL")
        add_forecast(NOW, [30] * 48)
        self.snap = conditions.snapshot(now=NOW, fetch_forecast=False)

    def html(self, url=""):
        with mock.patch.object(config, "SITE_URL", url):
            return web.render(self.snap, now=NOW)

    def test_titulo_y_descripcion_con_la_frase_del_dia(self):
        html = self.html()
        self.assertIn("<title>Estado de la barcaza hoy", html)
        desc = re.search(r'<meta name="description" content="([^"]+)"', html).group(1)
        self.assertIn("Hoy, ", desc)
        self.assertEqual(html.count('<meta name="description"'), 1)

    def test_tarjeta_hoy_y_atajo(self):
        html = self.html()
        self.assertIn('id="hoy"', html)
        self.assertIn('aria-current="page">Inicio</a>', html)

    def test_datos_estructurados_son_json_valido(self):
        html = self.html("https://ejemplo.test/web")
        datos = json.loads(re.search(r'application/ld\+json">(.*?)</script>', html, re.S).group(1))
        self.assertEqual(datos["@type"], "WebApplication")
        self.assertEqual(datos["url"], "https://ejemplo.test/web/")
        self.assertIn('<link rel="canonical" href="https://ejemplo.test/web/">', html)

    def test_sin_direccion_no_hay_canonical_ni_sitemap(self):
        self.assertNotIn("canonical", self.html())
        with tempfile.TemporaryDirectory() as d, mock.patch.object(config, "SITE_URL", ""):
            web.escribir_robots_y_sitemap(Path(d))
            self.assertTrue((Path(d) / "robots.txt").exists())
            self.assertFalse((Path(d) / "sitemap.xml").exists())

    def test_sitemap_con_direccion(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(config, "SITE_URL", "https://ejemplo.test/web"):
            web.escribir_robots_y_sitemap(Path(d))
            mapa = (Path(d) / "sitemap.xml").read_text(encoding="utf-8")
            self.assertIn("<loc>https://ejemplo.test/web/</loc>", mapa)
            self.assertIn("<loc>https://ejemplo.test/web/en-vivo/</loc>", mapa)
            self.assertIn("Sitemap: https://ejemplo.test/web/sitemap.xml", (Path(d) / "robots.txt").read_text())
