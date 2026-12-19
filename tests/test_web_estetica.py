"""Estética fueguina: barra de atajos fija, secciones plegables y colores de la bandera (azul y naranja)."""

import re
from datetime import timedelta

from corredor import conditions, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run


class EsteticaTest(TempDataDir):
    def setUp(self):
        super().setUp()
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 40}, "NORMAL")
        add_forecast(NOW, [40] * 48)
        self.html = web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW)

    def test_cada_atajo_apunta_a_una_seccion_que_existe(self):
        nav = self.html.split('<nav class="snav"')[1].split("</nav>")[0]
        for d in re.findall(r'href="#([^"]+)"', nav):   # los saltos dentro de la portada
            self.assertIn(f'id="{d}"', self.html, f"el atajo #{d} no lleva a ningún lado")
        # y las páginas: la barra lleva a cada herramienta, con la portada marcada como actual
        self.assertIn('<a href="./" aria-current="page">Inicio</a>', nav)
        for k in ("a-que-hora-salgo", "antes-de-cruzar", "historial", "como-nos-fue", "metodo"):
            if k in web._paginas_disponibles(conditions.snapshot(now=NOW, fetch_forecast=False), []):
                self.assertIn(f'href="{k}/"', nav)

    def test_paginas_de_herramientas_con_la_seccion_a_la_vista_y_sin_plegar(self):
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        for k, titulo in (("a-que-hora-salgo", "¿A qué hora salgo?"), ("historial", "Historial"),
                          ("metodo", "Cómo calculamos la probabilidad"), ("antes-de-cruzar", "Antes de cruzar")):
            html = web.render(snap, now=NOW, pagina=k)
            self.assertIn(f'<div class="sec plano"><h2>{titulo}</h2>', html)
            self.assertNotIn(f'<summary><h2>{titulo}</h2>', html)
            self.assertEqual(html.count("<details"), html.count("</details>"))

    def test_cada_details_se_cierra(self):
        self.assertEqual(self.html.count("<details"), self.html.count("</details>"))

    def test_colores_de_la_bandera(self):
        for color in ("#2ea8ff", "#ff8a1f"):
            self.assertIn(color, web.CSS)
        self.assertNotIn("124,92,255", web.CSS)   # se fue el violeta


class PanelSinContradiccionTest(TempDataDir):
    def _panel(self, rafaga):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": rafaga}, "NORMAL")
        add_forecast(NOW, [rafaga] * 48)
        html = web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW)
        return html.split('<nav class="vistazo"')[1].split("</nav>")[0]

    def test_normal_solo_con_riesgo_bajo(self):
        self.assertIn("<em>Normal</em>", self._panel(30))

    def test_con_riesgo_alto_y_tabsa_normal_no_dice_normal(self):
        panel = self._panel(110)
        self.assertNotIn("<em>Normal</em>", panel)
        self.assertIn("Probable suspensión", panel)
        self.assertIn("TABSA: normal", panel)


class UnSoloNivelPorCruceTest(TempDataDir):
    """Cruce con horario: color, frase y número hablan del mismo zarpe; el viento de ahora va en una línea chica."""

    def _snap(self, p_zarpe):
        from types import SimpleNamespace
        from unittest import mock
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 40, "punta_arenas": 110, "porvenir": 110}, "NORMAL")
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        nxt = SimpleNamespace(p=p_zarpe, departure="15:00", status="NORMAL", origin="Punta Arenas", destination="Porvenir", date="2026-12-15")
        patcher = mock.patch.object(conditions.Snapshot, "next_sailing", lambda self: nxt)
        patcher.start()
        self.addCleanup(patcher.stop)
        return snap, snap.route("punta_arenas_porvenir")

    def test_el_nivel_sigue_al_zarpe_y_no_al_momento(self):
        snap, st = self._snap(0.31)
        self.assertGreaterEqual(st.p_now, 0.5)               # ahora el viento da "probable"
        self.assertEqual(conditions.verdict(snap, st)[0], "medio")   # pero el zarpe (31 %) es "medio"

    def test_linea_chica_avisa_del_viento_de_ahora(self):
        snap, st = self._snap(0.31)
        nota = conditions.nota_viento_ahora(snap, st)
        self.assertIn("Ahora el viento es más fuerte", nota)
        self.assertIn("km/h", nota)

    def test_sin_linea_si_el_zarpe_tiene_igual_o_mas_riesgo(self):
        snap, st = self._snap(0.8)
        self.assertEqual(conditions.verdict(snap, st)[0], "alto")
        self.assertIsNone(conditions.nota_viento_ahora(snap, st))

    def test_la_linea_sale_en_la_tarjeta(self):
        snap, st = self._snap(0.31)
        html = web.render(snap, now=NOW)
        self.assertIn("nota-ahora", html)


class SinRepeticionesTest(TempDataDir):
    """Cada cosa una sola vez: leyenda de los gráficos, aviso de 'sin riesgo' y orden de las secciones."""

    def setUp(self):
        super().setUp()
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 30, "punta_arenas": 30, "porvenir": 30, "rio_verde": 30}, "NORMAL")
        add_forecast(NOW, [30] * 48)
        self.snap = conditions.snapshot(now=NOW, fetch_forecast=False)

    def test_la_portada_tiene_una_sola_leyenda(self):
        html = web.render(self.snap, now=NOW)
        self.assertEqual(html.count('<figcaption class="legend">'), 1)
        self.assertEqual(html.count('<svg class="chart"'), 3)

    def test_la_pagina_de_un_cruce_conserva_su_leyenda(self):
        html = web.render(self.snap, now=NOW, ruta="rio_verde")
        self.assertEqual(html.count('<figcaption class="legend">'), 1)

    def test_sin_el_aviso_verde_repetido_en_cada_tarjeta(self):
        html = web.render(self.snap, now=NOW)
        self.assertNotIn("Próximas 48 h: sin riesgo relevante", html)

    def test_lo_abierto_primero_y_lo_plegado_despues(self):
        html = web.render(self.snap, now=NOW)   # la portada: cruces, después los zarpes y después los enlaces
        orden = [html.index(f'id="{i}"') for i in ("cruces", "mas-info")]
        self.assertEqual(orden, sorted(orden))
        for i in ("planificador", "camion", "antes-de-cruzar", "historial", "como-nos-fue", "metodo", "para-tu-web"):
            self.assertNotIn(f'id="{i}"', html)   # cada una vive en su página
