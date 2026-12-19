"""Una página por cruce (/primera-angostura/, etc.): título propio, solo lo suyo, rutas "../" y sitemap."""

import json
import re
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest import mock

from corredor import config, conditions, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run


class PaginasPorCruceTest(TempDataDir):
    def setUp(self):
        super().setUp()
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 30, "punta_arenas": 30, "porvenir": 30, "rio_verde": 30}, "NORMAL")
        add_forecast(NOW, [30] * 48)
        self.snap = conditions.snapshot(now=NOW, fetch_forecast=False)

    def pagina(self, clave, url=""):
        with mock.patch.object(config, "SITE_URL", url):
            return web.render(self.snap, now=NOW, ruta=clave)

    def test_titulo_y_descripcion_propios(self):
        html = self.pagina("primera_angostura")
        self.assertIn("<title>Estado de la barcaza Primera Angostura hoy · Corredor Austral</title>", html)
        desc = re.search(r'<meta name="description" content="([^"]+)"', html).group(1)
        self.assertIn("Primera Angostura", desc)
        self.assertNotIn("Río Verde", desc)
        self.assertIn("ferry Punta Arenas–Porvenir", self.pagina("punta_arenas_porvenir"))

    def test_solo_su_cruce(self):
        html = self.pagina("rio_verde")
        self.assertEqual(html.count('<article class="card route'), 1)
        self.assertIn('id="cruce-rio_verde"', html)
        self.assertNotIn('id="cruce-primera_angostura"', html)
        self.assertEqual(html.count('<nav class="vistazo uno"'), 1)

    def test_secciones_segun_el_cruce(self):
        self.assertIn('id="planificador"', self.pagina("primera_angostura"))
        self.assertNotIn('id="planificador"', self.pagina("rio_verde"))
        self.assertNotIn('id="historial"', self.pagina("primera_angostura"))
        self.assertNotIn('id="antes-de-cruzar"', self.pagina("rio_verde"))   # la guía tiene su propia página

    def test_rutas_relativas_a_la_portada(self):
        html = self.pagina("primera_angostura")
        for archivo in ("manifest.webmanifest", "icon-192.png", "apple-touch-icon.png"):
            self.assertIn(f'href="../{archivo}"', html)
        self.assertIn("register('../sw.js')", html)
        self.assertNotIn('href="en-vivo/', html)

    def test_enlaces_entre_paginas(self):
        html = self.pagina("primera_angostura")
        self.assertIn('href="../punta-arenas-porvenir/"', html)
        self.assertIn('href="../rio-verde/"', html)
        self.assertIn('<a href="../">Ver todos los cruces</a>', html)
        portada = web.render(self.snap, now=NOW)
        for slug in web.RUTA_SLUG.values():
            self.assertIn(f'href="{slug}/"', portada)

    def test_canonical_y_migas_con_direccion(self):
        html = self.pagina("rio_verde", "https://ejemplo.test/web")
        self.assertIn('<link rel="canonical" href="https://ejemplo.test/web/rio-verde/">', html)
        bloques = [json.loads(b) for b in re.findall(r'application/ld\+json">(.*?)</script>', html, re.S)]
        tipos = {b["@type"] for b in bloques}
        self.assertTrue({"WebPage", "BreadcrumbList"} <= tipos)
        self.assertNotIn("FAQPage", tipos)   # las preguntas están en "Antes de cruzar", no acá

    def test_build_site_escribe_las_tres_paginas_y_el_sitemap(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(config, "SITE_URL", "https://ejemplo.test/web"), \
                mock.patch("corredor.web.snapshot", return_value=self.snap), \
                mock.patch("corredor.web.tarjeta_jpg", side_effect=RuntimeError("sin chrome")):
            web.build_site(Path(d))
            for slug in web.RUTA_SLUG.values():
                self.assertTrue((Path(d) / slug / "index.html").exists())
            mapa = (Path(d) / "sitemap.xml").read_text(encoding="utf-8")
            for slug in web.RUTA_SLUG.values():
                self.assertIn(f"<loc>https://ejemplo.test/web/{slug}/</loc>", mapa)
