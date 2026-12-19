"""Semáforo incrustable: páginas /embed/…, misma palabra y color que la portada, aviso de dato viejo y generador de código."""

import re
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest import mock

from corredor import config, conditions, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run


class SemaforoTest(TempDataDir):
    def setUp(self):
        super().setUp()
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 30, "punta_arenas": 30, "porvenir": 30, "rio_verde": 30}, "NORMAL")
        add_forecast(NOW, [30] * 48)
        self.snap = conditions.snapshot(now=NOW, fetch_forecast=False)

    def test_un_cruce_solo(self):
        html = web.render_embed(self.snap, now=NOW, clave="rio_verde")
        self.assertEqual(html.count("<li "), 1)
        self.assertIn("Río Verde", html)
        self.assertNotIn("Primera Angostura", html)

    def test_los_tres(self):
        html = web.render_embed(self.snap, now=NOW, clave="todos")
        self.assertEqual(html.count("<li "), 3)

    def test_misma_palabra_y_color_que_la_portada(self):
        for st in self.snap.routes:
            lvl, estado, _ = web._estado_cruce(self.snap, st, "")
            html = web.render_embed(self.snap, now=NOW, clave=st.key)
            self.assertIn(f'<li class="v-{lvl}">', html)
            self.assertIn(f"<em>{estado}</em>", html)

    def test_cruce_suspendido_no_dice_normal(self):
        add_run(NOW - timedelta(minutes=2), {"punta_delgada": 100}, "SUSPENDIDO")
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        html = web.render_embed(snap, now=NOW, clave="primera_angostura")
        self.assertIn("<em>Suspendido</em>", html)
        self.assertIn('class="v-alto"', html)

    def test_enlace_de_vuelta_hora_del_dato_y_aviso_de_dato_viejo(self):
        with mock.patch.object(config, "SITE_URL", "https://ejemplo.test/web"):
            html = web.render_embed(self.snap, now=NOW, clave="todos")
        self.assertIn('href="https://ejemplo.test/web/"', html)
        self.assertIn("Corredor Austral</a>", html)
        self.assertIn("Datos de las ", html)
        self.assertRegex(html, r'data-ts="\d{4}-\d\d-\d\dT')
        self.assertIn('id="viejo" hidden', html)          # el aviso existe, oculto: lo muestra el navegador si el dato es viejo
        self.assertIn("Date.parse", html)

    def test_no_se_indexa_y_no_se_cuelga_de_la_portada(self):
        html = web.render_embed(self.snap, now=NOW, clave="todos")
        self.assertIn('content="noindex,follow"', html)
        self.assertNotIn("sw.js", html)

    def test_build_site_escribe_los_cuatro_semaforos(self):
        with tempfile.TemporaryDirectory() as d, mock.patch("corredor.web.snapshot", return_value=self.snap), \
                mock.patch("corredor.web.tarjeta_jpg", side_effect=RuntimeError("sin chrome")):
            web.build_site(Path(d))
            for slug in (*web.RUTA_SLUG.values(), "todos"):
                self.assertTrue((Path(d) / "embed" / slug / "index.html").exists())

    def test_el_sitemap_no_incluye_los_semaforos(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(config, "SITE_URL", "https://ejemplo.test/web"):
            web.escribir_robots_y_sitemap(Path(d))
            self.assertNotIn("embed", (Path(d) / "sitemap.xml").read_text(encoding="utf-8"))

    def test_generador_en_la_portada(self):
        self.assertNotIn('id="para-tu-web"', web.render(self.snap, now=NOW))   # la portada solo lleva el botón
        self.assertIn('href="semaforo/"', web.render(self.snap, now=NOW))
        html = web.render(self.snap, now=NOW, pagina="semaforo")
        self.assertIn('id="para-tu-web"', html)
        self.assertIn('id="emb-codigo"', html)
        for slug in (*web.RUTA_SLUG.values(), "todos"):
            self.assertIn(f'<option value="{slug}">', html)
        self.assertNotIn('id="para-tu-web"', web.render(self.snap, now=NOW, ruta="rio_verde"))
