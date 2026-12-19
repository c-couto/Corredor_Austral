"""Situación por cruce, web, avisos y Telegram."""

import os
import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from corredor import alerts, conditions, forecast, storage, web
from corredor.channels import telegram
from corredor.timeutil import format_ts

from .helpers import TempDataDir, fake_urlopen

NOW = datetime(2026, 11, 17, 15, 0, tzinfo=timezone.utc)  # 12:00 local


def add_run(dt, gusts, status_pa=None):
    ts = format_ts(dt)
    storage.append_rows(storage.WEATHER, [
        {"ts_utc": ts, "place": p, "wind_kmh": g / 2, "gust_kmh": g, "wind_dir_deg": 270,
         "forecast_gust_max_24h_kmh": g, "source": "test"} for p, g in gusts.items()])
    if status_pa:
        storage.append_rows(storage.TABSA_STATE, [{"ts_utc": ts, "crossing": "primera_angostura", "status": status_pa}])


def add_change(dt, subject, previous, current):
    storage.append_rows(storage.TABSA_CHANGES, [
        {"ts_utc": format_ts(dt), "subject": subject, "previous": previous, "current": current}])


def add_forecast(start, gusts):
    forecast.save(format_ts(start), "test", {"punta_delgada": {"hourly": [
        {"t": format_ts(start + timedelta(hours=i)), "wind": g / 2, "gust": g, "dir": 270} for i, g in enumerate(gusts)]}})


class SnapshotTest(TempDataDir):
    def test_estado_oficial_probabilidad_y_pronostico(self):
        add_run(NOW - timedelta(minutes=30), {"punta_delgada": 30, "bahia_azul": 20}, "NORMAL")
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 55, "bahia_azul": 100}, "SUSPENDIDO")
        add_forecast(NOW, [40] * 10 + [90] + [40] * 37)
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        pa = snap.route("primera_angostura")
        self.assertEqual(pa.gust_kmh, 100)
        self.assertEqual(pa.level, "alto")              # 100 km/h: sobre los 94 de la regla base de este cruce
        self.assertEqual((pa.official, pa.official_fresh), ("SUSPENDIDO", True))
        self.assertEqual(len(pa.hours), 48)
        self.assertEqual(pa.peak().gust, 90)
        self.assertEqual([g for _, g in pa.history], [30, 100])
        self.assertEqual(snap.episodes[0].status, "SUSPENDIDO")
        self.assertIsNone(snap.episodes[0].end)          # sigue suspendido

    def test_episodio_con_duracion(self):
        add_run(NOW - timedelta(hours=3), {"punta_delgada": 80}, "SUSPENDIDO")
        add_run(NOW - timedelta(hours=1), {"punta_delgada": 40}, "NORMAL")
        ep = conditions.snapshot(now=NOW, fetch_forecast=False).episodes[0]
        self.assertEqual(ep.duration(NOW), timedelta(hours=2))
        self.assertEqual(conditions.fmt_duration(ep.duration(NOW)), "2 h 00 min")

    def test_sin_datos(self):
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        self.assertIsNone(snap.latest)
        self.assertTrue(snap.is_stale())
        self.assertIn("La probabilidad de suspensión es una estimación", conditions.summary_text(snap))

    def test_proximos_zarpes_solo_de_punta_arenas_porvenir(self):
        ts = format_ts(NOW - timedelta(minutes=5))
        storage.append_rows(storage.TABSA_SAILINGS, [
            {"ts_utc": ts, "date": "2026-11-17", "departure": "18:00", "origin": o, "destination": d, "status": "NORMAL"}
            for o, d in (("Puerto Natales", "Puerto Edén"), ("Punta Arenas", "Puerto Williams"),
                         ("Punta Arenas", "Porvenir"))])
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        self.assertEqual([(s.origin, s.destination) for s in snap.sailings], [("Punta Arenas", "Porvenir")])

    def test_dato_oficial_viejo_no_se_muestra_como_actual(self):
        add_run(NOW - timedelta(hours=5), {"punta_delgada": 30}, "SUSPENDIDO")
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        self.assertEqual(snap.official_for(snap.route("primera_angostura")), (None, "TABSA: sin dato reciente"))


class AlertsTest(TempDataDir):
    def test_aviso_oficial_de_suspension(self):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 80}, "SUSPENDIDO")
        add_change(NOW - timedelta(minutes=35), "primera_angostura", "", "NORMAL")  # primera vez: no se avisa
        add_change(NOW - timedelta(minutes=5), "primera_angostura", "NORMAL", "SUSPENDIDO")
        changed = alerts.official_changes(now=NOW)
        self.assertEqual([(c["subject"], c["current"]) for c in changed], [("primera_angostura", "SUSPENDIDO")])
        with mock.patch.object(conditions.forecast, "load", return_value=None):
            text = alerts.change_message(changed, [])
        self.assertIn("Primera Angostura: NORMAL → SUSPENDIDO", text)

    def test_no_repite_un_aviso_viejo(self):
        add_change(NOW - timedelta(hours=2), "primera_angostura", "NORMAL", "SUSPENDIDO")
        self.assertEqual(alerts.official_changes(now=NOW), [])

    def test_cambio_de_riesgo_por_viento(self):
        add_run(NOW - timedelta(minutes=35), {"punta_delgada": 30})
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 100})
        self.assertIn(("Primera Angostura", "bajo", "alto"), alerts.risk_changes(now=NOW))

    def riesgo(self, *rafagas, cada=timedelta(minutes=30)):
        """Corridas con esas ráfagas en Punta Delgada (la última, hace 5 min) -> avisos de la última."""
        for i, g in enumerate(rafagas):
            add_run(NOW - timedelta(minutes=5) - cada * (len(rafagas) - 1 - i), {"punta_delgada": g})
        return alerts.risk_changes(now=NOW)

    def test_las_bajadas_no_se_avisan(self):
        self.assertEqual(self.riesgo(100, 30), [])

    def test_viento_que_va_y_viene_no_repite_el_aviso(self):
        self.assertEqual(self.riesgo(100, 30, 100), [])

    def test_despues_de_horas_tranquilas_vuelve_a_avisar(self):
        self.assertEqual(self.riesgo(100, *[30] * 14, 100), [("Primera Angostura", "bajo", "alto")])

    def test_sin_cambios_no_envia(self):
        add_run(NOW - timedelta(minutes=35), {"punta_delgada": 30})
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 32})
        self.assertEqual(alerts.risk_changes(now=NOW), [])


class EasyReadingTest(TempDataDir):
    def test_ventanas_de_posible_suspension(self):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 30})
        add_forecast(NOW, [30] * 5 + [85, 95, 100, 85] + [30] * 39)
        st = conditions.snapshot(now=NOW, fetch_forecast=False).route("primera_angostura")
        wins = conditions.closure_windows(st, "medio", 48)
        self.assertEqual(len(wins), 1)
        first, last, worst = wins[0]
        self.assertEqual((first.t, last.t, worst), (NOW + timedelta(hours=5), NOW + timedelta(hours=8), "alto"))
        self.assertIn("probable suspensión entre", conditions.summary_text(conditions.snapshot(now=NOW, fetch_forecast=False)))

    def test_veredicto_prioriza_el_estado_oficial(self):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 20}, "SUSPENDIDO")
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        self.assertEqual(conditions.verdict(snap, snap.route("primera_angostura")),
                         ("alto", "Suspendido según TABSA (suspendido)"))

    def test_veredicto_por_viento(self):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 30}, "NORMAL")
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        self.assertEqual(conditions.verdict(snap, snap.route("primera_angostura")), ("bajo", "Se espera cruce normal"))

    def test_umbrales_de_rafaga_de_la_regla_base(self):
        m = conditions.model.RouteModel()
        self.assertAlmostEqual(conditions.gust_threshold(m, 0.2), 50, delta=0.1)
        self.assertAlmostEqual(conditions.gust_threshold(m, 0.5), 70, delta=0.1)

    def test_describe_el_clima(self):
        self.assertEqual(conditions.describe_weather({"weather_code": 61, "is_day": 1}), ("🌧️", "Lluvia"))
        self.assertEqual(conditions.describe_weather({"weather_code": 0, "is_day": 0}), ("🌙", "Despejado"))
        self.assertEqual(conditions.describe_weather({"symbol": "lightsnow"}), ("🌨️", "Nieve"))
        self.assertEqual(conditions.describe_weather({"weather_code": 3, "gust_kmh": 80})[1], "Nublado, muy ventoso")
        self.assertEqual(conditions.describe_weather(None)[1], "Sin datos")


class TelegramTest(TempDataDir):
    def test_sin_configurar_no_envia(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(telegram.send("hola"))

    def test_envia_con_token_y_chat(self):
        env = {"TELEGRAM_BOT_TOKEN": "123:ABC", "TELEGRAM_CHAT_ID": "@canal"}
        with mock.patch.dict(os.environ, env, clear=True), fake_urlopen([{"ok": True}]) as m:
            self.assertTrue(telegram.send("hola"))
        req = m.call_args[0][0]
        self.assertEqual(req.get_method(), "POST")
        self.assertIn(b'"chat_id": "@canal"', req.data)

    def test_el_token_no_aparece_en_los_errores(self):
        env = {"TELEGRAM_BOT_TOKEN": "123:SECRETO", "TELEGRAM_CHAT_ID": "@canal"}
        with mock.patch.dict(os.environ, env, clear=True), \
                fake_urlopen([ValueError("fallo en https://api.telegram.org/bot123:SECRETO/x")] * 4):
            with self.assertRaises(RuntimeError) as ctx:
                telegram.send("hola")
        self.assertNotIn("SECRETO", str(ctx.exception))


class WebTest(TempDataDir):
    def page(self):
        return web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW)

    def test_pagina_completa(self):
        add_run(NOW - timedelta(minutes=35), {"punta_delgada": 30, "bahia_azul": 30, "punta_arenas": 20})
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 75, "bahia_azul": 60, "punta_arenas": 25}, "NORMAL")
        add_forecast(NOW, [40 + i for i in range(48)])
        html = self.page()
        for text in ("Primera Angostura", "TABSA: NORMAL", "¿A qué hora salgo?",
                     "Cómo calculamos la probabilidad", "Plan Flota", "https://wa.me/?text=",
                     'class="chart"', "Bandera de Tierra del Fuego",
                     'id="clk"', "probabilidad de que TABSA suspenda"):
            self.assertIn(text, html)
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)   # y cada herramienta, en su página
        self.assertIn('id="plan-data"', web.render(snap, now=NOW, pagina="a-que-hora-salgo"))
        metodo = web.render(snap, now=NOW, pagina="metodo")
        self.assertIn("regla base", metodo)
        self.assertIn("Probable suspensión", metodo)
        self.assertIn("Construyendo el historial", web.render(snap, now=NOW, pagina="historial"))
        self.assertIn(" hidden>", html.split('id="atrasado"')[1][:200])  # el cartel existe pero oculto

    def test_aviso_de_datos_viejos_y_sin_planificador(self):
        add_run(NOW - timedelta(hours=5), {"punta_delgada": 30})
        html = self.page()
        self.assertIn("Datos atrasados", html)
        self.assertNotIn(" hidden>", html.split('id="atrasado"')[1][:200])
        self.assertNotIn("¿A qué hora salgo?", html)  # sin pronóstico no hay botón ni página
        self.assertNotIn("a-que-hora-salgo/", html)

    def test_un_solo_numero_encabezado_y_tarjeta(self):
        # El clima "en vivo" de la API dice otra cosa que lo guardado: no debe pisar el viento del encabezado.
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 54, "bahia_azul": 60, "punta_arenas": 20}, "NORMAL")
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        snap.current_weather["punta_delgada"] = {"temp_c": 9, "wind_kmh": 34, "gust_kmh": 99}
        html = web.render(snap, now=NOW)
        hero = html.split('<header class="hero"')[1].split("</header>")[0]
        # Un solo lugar por dato: el viento está en las tarjetas de cruce, no repetido en el encabezado.
        self.assertNotIn("ráfagas", hero)
        self.assertNotIn("99", hero)
        self.assertIn("Datos de hace", hero)
        self.assertNotIn("los mismos valores del encabezado", html)
        self.assertIn(">60<", html)             # la ráfaga de la tarjeta (60), no 54 ni 99

    def test_contraste_del_encabezado_y_botones_activos(self):
        css = web.CSS
        for viejo in ("opacity:.7}", "opacity:.75}", "opacity:.8}", "opacity:.85}"):
            for regla in (".tag{", ".upd{", ".clock>small{", ".wx-strip small{", ".wx-strip span{", ".wx-main small{"):
                fila = next(l for l in css.splitlines() if regla in l)
                self.assertNotIn(regla + "margin:2px 0 0;" + viejo, fila)
        self.assertNotIn("opacity:.7;margin-left", css)                 # los segundos del reloj
        self.assertIn("[aria-pressed=true]{background:var(--brand);border-color:var(--brand);color:#04202e}", css)

    def test_pagina_sin_datos(self):
        self.assertIn("Sin datos todavía", self.page())

    def test_avisa_que_es_un_prototipo(self):
        html = self.page()
        self.assertIn("Prototipo – versión preliminar", html)
        metodo = web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW, pagina="metodo")
        self.assertIn("Predicciones experimentales", metodo)

    def test_textos_externos_se_escapan(self):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 30}, "<script>x</script>")
        html = self.page()
        self.assertNotIn("<script>x</script>", html)
        self.assertIn("&lt;script&gt;", html)


if __name__ == "__main__":
    unittest.main()
