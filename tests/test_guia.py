"""Guía "Antes de cruzar": lista para tildar, preguntas visibles = preguntas para Google, atajo y enlaces."""

import json
import re
from datetime import timedelta

from corredor import config, conditions, guia, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run


class GuiaTest(TempDataDir):
    def setUp(self):
        super().setUp()
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 30}, "NORMAL")
        add_forecast(NOW, [30] * 48)
        self.snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        self.html = web.render(self.snap, now=NOW, pagina="antes-de-cruzar")
        self.portada = web.render(self.snap, now=NOW)

    def test_seccion_y_atajo(self):
        self.assertIn('id="antes-de-cruzar"', self.html)
        # la guía vive en su página; la portada y la barra llevan hasta ella
        self.assertIn('<a href="antes-de-cruzar/">Antes de cruzar</a>', self.portada)
        self.assertIn('<a href="antes-de-cruzar/"><span class="ico"', self.portada)
        self.assertNotIn('id="antes-de-cruzar"', self.portada)
        self.assertIn('aria-current="page">Antes de cruzar</a>', self.html)

    def test_cada_pregunta_esta_visible(self):
        for p in guia.preguntas(self.snap):
            self.assertIn(f'id="faq-{p.id}"', self.html)
            self.assertIn(p.pregunta, self.html)

    def test_las_preguntas_para_google_son_las_visibles(self):
        bloques = re.findall(r'application/ld\+json">(.*?)</script>', self.html, re.S)
        faq = next(d for d in map(json.loads, bloques) if d["@type"] == "FAQPage")
        self.assertEqual([q["name"] for q in faq["mainEntity"]], [p.pregunta for p in guia.preguntas(self.snap)])

    def test_las_preguntas_para_google_solo_donde_estan_visibles(self):
        self.assertNotIn("FAQPage", self.portada)   # la portada ya no muestra las preguntas

    def test_ids_unicos_y_lista(self):
        ids = [k for k, _ in guia.LISTA]
        self.assertEqual(len(ids), len(set(ids)))
        self.assertEqual(self.html.count('type="checkbox" data-k='), len(ids))

    def test_horarios_salen_de_la_configuracion(self):
        resp = next(p for p in guia.preguntas(self.snap) if p.id == "horarios").respuesta
        for desde, hasta in config.SERVICE_HOURS.values():
            self.assertIn(f"{desde:02d}:00 a {hasta:02d}:00", resp)
        self.assertIn("orientativos", resp)

    def test_enlaces_oficiales_y_aviso_de_confirmar(self):
        for _, url, _ in guia.ENLACES:
            self.assertIn(f'href="{url}"', self.html)
        self.assertIn("confirmalas en las fuentes oficiales", self.html)
