"""Cada herramienta en su página (no una sola página larga): botones en la portada, barra que lleva a cada una,
próximos zarpes a la vista, enlaces que no se rompen y sitemap."""

import json
import re
import tempfile
from datetime import timedelta
from pathlib import Path
from unittest import mock

from corredor import config, conditions, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run
from .test_web_limpieza import add_sailing

TODOS = {"punta_delgada": 30, "punta_arenas": 30, "porvenir": 30, "rio_verde": 30}


def preparar(con_pronostico=True, con_zarpes=True):
    add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
    if con_pronostico:
        add_forecast(NOW, [30] * 48)
    if con_zarpes:
        add_sailing(NOW - timedelta(minutes=5), "2026-11-17", "18:00", "Punta Arenas", "Porvenir", "NORMAL")
        add_sailing(NOW - timedelta(minutes=5), "2026-11-17", "20:00", "Porvenir", "Punta Arenas", "NORMAL")
    return conditions.snapshot(now=NOW, fetch_forecast=False)


class PortadaTest(TempDataDir):
    def setUp(self):
        super().setUp()
        self.html = web.render(preparar(), now=NOW)

    def test_los_cuatro_botones(self):
        botones = self.html.split('<nav class="atajos"')[1].split("</nav>")[0]
        for destino in ('href="a-que-hora-salgo/"', 'href="antes-de-cruzar/"', 'href="#zarpes"', 'href="semaforo/"'):
            self.assertIn(destino, botones)
        for texto in ("¿A qué hora salgo?", "Antes de cruzar", "Próximos zarpes", "Semáforo para tu web"):
            self.assertIn(texto, botones)

    def test_proximos_zarpes_a_la_vista_y_sin_plegar(self):
        zarpes = self.html.split('id="zarpes"')[1].split("</section>")[0]
        self.assertIn('<div class="sec plano"><h2>Próximos zarpes Punta Arenas ↔ Porvenir</h2>', zarpes)
        self.assertNotIn("<details", zarpes)
        self.assertIn("<table>", zarpes)

    def test_la_portada_ya_no_lleva_las_herramientas(self):
        for i in ("planificador", "camion", "antes-de-cruzar", "historial", "como-nos-fue", "metodo", "para-tu-web", "flota"):
            self.assertNotIn(f'id="{i}"', self.html)
        self.assertIn('id="hoy"', self.html)
        self.assertIn('id="cruces"', self.html)

    def test_enlaces_a_las_paginas_de_datos(self):
        mas = self.html.split('id="mas-info"')[1].split("</section>")[0]
        for k in ("historial", "metodo", "camion", "plan-flota"):
            self.assertIn(f'href="{k}/"', mas)

    def test_barra_con_la_pagina_actual_marcada(self):
        nav = self.html.split('<nav class="snav"')[1].split("</nav>")[0]
        self.assertEqual(nav.count('aria-current="page"'), 1)
        self.assertIn('href="./" aria-current="page">Inicio', nav)
        self.assertIn('href="#zarpes">Zarpes', nav)

class PaginaDeHerramientaTest(TempDataDir):
    def setUp(self):
        super().setUp()
        self.snap = preparar()

    def pagina(self, clave, url=""):
        with mock.patch.object(config, "SITE_URL", url):
            return web.render(self.snap, now=NOW, pagina=clave)

    def test_titulo_y_descripcion_propios(self):
        titulos = set()
        for clave, datos in web.PAGINAS.items():
            if clave == "como-nos-fue":   # sin predicciones guardadas no hay página; se prueba en test_resultados
                continue
            html = self.pagina(clave)
            t = re.search(r"<title>(.*?)</title>", html).group(1)
            self.assertEqual(t, f"{datos['titulo']} · Corredor Austral")
            titulos.add(t)
            desc = re.search(r'<meta name="description" content="([^"]+)"', html).group(1)
            self.assertEqual(desc, datos["desc"])
        self.assertEqual(len(titulos), len(web.PAGINAS) - 1)   # ninguno repetido

    def test_rutas_relativas_canonical_y_migas(self):
        html = self.pagina("historial", "https://ejemplo.test/web")
        for archivo in ("manifest.webmanifest", "icon-192.png", "apple-touch-icon.png"):
            self.assertIn(f'href="../{archivo}"', html)
        self.assertIn("register('../sw.js')", html)
        self.assertIn('<link rel="canonical" href="https://ejemplo.test/web/historial/">', html)
        tipos = {json.loads(b)["@type"] for b in re.findall(r'application/ld\+json">(.*?)</script>', html, re.S)}
        self.assertEqual(tipos, {"WebPage", "BreadcrumbList"})
        self.assertIn('<a href="../">Corredor Austral</a> › Historial de suspensiones', html)

    def test_solo_la_guia_lleva_las_preguntas_para_google(self):
        self.assertIn("FAQPage", self.pagina("antes-de-cruzar"))
        for k in ("historial", "metodo", "a-que-hora-salgo", "semaforo"):
            self.assertNotIn("FAQPage", self.pagina(k))

    def test_la_barra_marca_la_pagina_y_lleva_a_la_portada(self):
        html = self.pagina("antes-de-cruzar")
        nav = html.split('<nav class="snav"')[1].split("</nav>")[0]
        self.assertIn('aria-current="page">Antes de cruzar</a>', nav)
        self.assertIn('href="../"', nav)
        self.assertIn('href="../#zarpes"', nav)
        self.assertEqual(nav.count('aria-current="page"'), 1)

    def test_no_repite_el_resto_de_la_portada(self):
        html = self.pagina("metodo")
        self.assertNotIn('id="hoy"', html)
        self.assertNotIn('id="cruces"', html)
        self.assertNotIn('class="atajos"', html)

    def test_el_semaforo_trae_su_script_y_el_planificador_sus_datos(self):
        self.assertIn('id="emb-codigo"', self.pagina("semaforo"))
        self.assertIn("emb-datos", self.pagina("semaforo"))
        self.assertIn('id="plan-data"', self.pagina("a-que-hora-salgo"))

    def test_plan_flota_en_su_pagina(self):
        self.assertIn('id="flota"', self.pagina("plan-flota"))


class SinDatosTest(TempDataDir):
    def test_sin_pronostico_no_hay_planificador_ni_camion(self):
        html = web.render(preparar(con_pronostico=False), now=NOW)
        for k in ("a-que-hora-salgo", "camion"):
            self.assertNotIn(f'href="{k}/"', html)
            self.assertNotIn(k, web._paginas_disponibles(conditions.snapshot(now=NOW, fetch_forecast=False), []))

    def test_sin_zarpes_no_hay_boton_ni_atajo(self):
        html = web.render(preparar(con_zarpes=False), now=NOW)
        self.assertNotIn('href="#zarpes"', html)
        self.assertNotIn('id="zarpes"', html)

    def test_sin_predicciones_no_hay_pagina_como_nos_fue(self):
        html = web.render(preparar(), now=NOW)
        self.assertNotIn('href="como-nos-fue/"', html)


class SitioCompletoTest(TempDataDir):
    def construir(self, **kw):
        snap = preparar(**kw)
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        with mock.patch.object(config, "SITE_URL", "https://ejemplo.test/web"), \
                mock.patch("corredor.web.snapshot", return_value=snap), \
                mock.patch("corredor.web.tarjeta_jpg", side_effect=RuntimeError("sin chrome")):
            web.build_site(Path(d.name))
        return Path(d.name)

    def test_escribe_una_pagina_por_herramienta_y_las_lista_en_el_sitemap(self):
        out = self.construir()
        mapa = (out / "sitemap.xml").read_text(encoding="utf-8")
        for k in ("a-que-hora-salgo", "antes-de-cruzar", "historial", "metodo", "camion", "semaforo", "plan-flota"):
            self.assertTrue((out / k / "index.html").exists(), k)
            self.assertIn(f"<loc>https://ejemplo.test/web/{k}/</loc>", mapa)
        self.assertFalse((out / "como-nos-fue").exists())          # sin predicciones guardadas todavía
        self.assertNotIn("como-nos-fue", mapa)
        self.assertNotIn("/embed/", mapa)

    def test_ningun_enlace_interno_queda_roto(self):
        out = self.construir()
        for pagina in out.rglob("index.html"):
            if "embed" in pagina.parts or "en-vivo" in pagina.parts:
                continue
            html = pagina.read_text(encoding="utf-8")
            for href in re.findall(r'<a [^>]*href="([^"#:][^"#]*)"', html):
                # en-vivo/ se copia aparte (pages.yml) y los .jpg/.png son archivos sueltos
                if href.startswith(("http", "mailto", "tel", "//", "en-vivo/", "../en-vivo/")) or href.endswith((".jpg", ".png")):
                    continue
                destino = (pagina.parent / href).resolve()
                destino = destino / "index.html" if destino.is_dir() or href.endswith("/") else destino
                self.assertTrue(destino.exists(), f"{pagina.relative_to(out)} enlaza a {href}, que no existe")

    def test_sin_pronostico_no_se_escriben_esas_paginas(self):
        out = self.construir(con_pronostico=False)
        self.assertFalse((out / "a-que-hora-salgo").exists())
        self.assertFalse((out / "camion").exists())
        self.assertTrue((out / "historial" / "index.html").exists())
