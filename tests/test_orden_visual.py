"""Orden visual en pantalla grande: cuadros del mismo tamaño y sin huecos, y cada dato una sola vez."""

import re
from datetime import timedelta
from unittest import mock

from corredor import config, conditions, forecast, web

from .helpers import TempDataDir
from .test_paginas_herramientas import preparar
from .test_web_alerts import NOW, add_forecast, add_run
from .test_web_limpieza import add_sailing

TODOS = {"punta_delgada": 30, "punta_arenas": 30, "porvenir": 30, "rio_verde": 30}


def portada(telegram="https://t.me/corredor", **kw):
    snap = preparar(**kw)
    with mock.patch.object(config, "TELEGRAM_URL", telegram):
        return web.render(snap, now=NOW)


class BotonesParejosTest(TempDataDir):
    def test_los_seis_cuadros_viven_en_una_sola_grilla(self):
        html = portada()
        grilla = html.split('<nav class="atajos"')[1].split("</nav>")[0]
        self.assertEqual(len(re.findall(r"<a [^>]*href=", grilla)), 6)   # 4 botones + Telegram + En vivo
        for texto in ("¿A qué hora salgo?", "Antes de cruzar", "Próximos zarpes", "Semáforo para tu web",
                      "avisos en Telegram", "Ver ferris en vivo"):
            self.assertIn(texto, grilla)
        self.assertEqual(html.count('class="avisos"'), 1)
        self.assertEqual(html.count('id="envivo"'), 1)

    def test_el_script_de_en_vivo_queda_fuera_de_la_grilla_y_una_sola_vez(self):
        html = portada()
        self.assertNotIn("<script", html.split('<nav class="atajos"')[1].split("</nav>")[0])
        self.assertEqual(html.count('location.protocol === "file:"'), 1)

    def test_sin_telegram_no_queda_un_hueco(self):
        html = portada(telegram="")
        self.assertNotIn('class="avisos"', html)
        self.assertIn(".atajos>a:last-child:nth-child(3n+2){grid-column:span 2}", web.CSS)   # el último ocupa el hueco
        self.assertIn(".atajos>a:last-child:nth-child(3n+1){grid-column:1/-1}", web.CSS)

    def test_dos_columnas_en_tablet_y_tres_en_escritorio_igual_que_el_panel_hoy(self):
        tablet = web.CSS.split("@media (min-width:700px){\n  .atajos{")[1].split("}")[0]
        self.assertIn("repeat(2,minmax(0,1fr))", tablet)
        escritorio = web.CSS.split("@media (min-width:1024px){\n  .atajos{")[1].split("}")[0]
        self.assertIn("repeat(3,minmax(0,1fr))", escritorio)

    def test_la_portada_sigue_llevando_telegram_antes_de_las_tarjetas(self):
        html = portada()
        self.assertLess(html.index('class="avisos"'), html.index('<article class="card route'))


def con_pronostico_en_todos_los_puntos():
    add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
    forecast.save(forecast.format_ts(NOW), "test", {lugar: {"hourly": [
        {"t": forecast.format_ts(NOW + timedelta(hours=i)), "wind": 15, "gust": 30, "dir": 270} for i in range(48)]}
        for lugar in ("punta_delgada", "bahia_azul", "punta_arenas", "porvenir", "rio_verde")})
    return conditions.snapshot(now=NOW, fetch_forecast=False)


class SinRepetirTest(TempDataDir):
    def test_si_los_tres_cruces_dicen_lo_mismo_se_dice_una_vez(self):
        html = web.render(con_pronostico_en_todos_los_puntos(), now=NOW)
        hoy = html.split('id="hoy"')[1].split("</section>")[0]
        frase = "Sin riesgo relevante de suspensión por viento en las próximas 24 h."
        self.assertEqual(hoy.count(frase), 1)
        self.assertIn('<p class="hoy-comun">', hoy)
        self.assertEqual(hoy.count("<em>"), 3)   # los tres cruces siguen mostrando su estado

    def test_si_dicen_cosas_distintas_cada_uno_la_suya(self):
        add_run(NOW - timedelta(minutes=5), {**TODOS, "punta_delgada": 120}, "NORMAL")
        add_forecast(NOW, [120] * 48)
        hoy = web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW).split('id="hoy"')[1].split("</section>")[0]
        self.assertNotIn('<p class="hoy-comun">', hoy)
        self.assertGreaterEqual(hoy.count("<small>"), 2)

    def test_la_pagina_de_un_cruce_no_usa_la_frase_comun(self):
        snap = preparar()
        self.assertNotIn('<p class="hoy-comun">', web.render(snap, now=NOW, ruta="rio_verde"))


class SinHuecosTest(TempDataDir):
    def test_zarpes_y_mas_informacion_se_estiran_juntos(self):
        css = web.CSS
        self.assertIn("main>section#zarpes,main>section#mas-info{align-self:stretch}", css)
        html = portada()
        self.assertIn('<section class="card" id="mas-info">', html)
        for k in ("historial", "metodo", "camion", "plan-flota"):
            self.assertIn(f'href="{k}/"><span class="ico"', html)

    def test_sin_zarpes_mas_informacion_ocupa_todo_el_ancho(self):
        self.assertIn('<section class="card ancha" id="mas-info">', portada(con_zarpes=False))

    def test_la_pagina_de_un_cruce_lleva_sus_herramientas_en_su_columna(self):
        html = web.render(preparar(), now=NOW, ruta="primera_angostura")
        columna = html.split('<div class="wrap uno">')[1].split("</main>")[0]
        i_plan, i_fin = columna.index('id="planificador"'), columna.index("\n</div>\n")
        self.assertLess(i_plan, i_fin)   # el planificador está dentro de la columna, no suelto en la grilla
        pap = web.render(preparar(), now=NOW, ruta="punta_arenas_porvenir").split('<div class="wrap uno">')[1]
        self.assertLess(pap.index('id="zarpes"'), pap.index("\n</div>\n"))

    def test_encabezado_compacto_en_paginas_internas(self):
        snap = preparar()
        self.assertIn('class="wx-strip"', web.render(snap, now=NOW))
        for kw in ({"ruta": "rio_verde"}, {"pagina": "historial"}):
            html = web.render(snap, now=NOW, **kw)
            self.assertNotIn('class="wx-strip"', html)
            self.assertIn('<header class="hero compacto">', html)
            self.assertIn('id="clk"', html)   # el reloj y el clima siguen

    def test_la_lista_de_viaje_estira_cada_casilla_a_la_altura_de_su_fila(self):
        self.assertIn(".lista-viaje li{display:flex}.lista-viaje label{flex:1;", web.CSS)

    def test_el_grafico_de_un_cruce_no_se_agranda_de_mas(self):
        self.assertIn(".cruces.uno .chartbox{max-width:720px", web.CSS)
