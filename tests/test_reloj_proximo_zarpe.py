"""El reloj grande de Punta Arenas–Porvenir muestra el % del PRÓXIMO ZARPE; los otros cruces, el del momento."""

import unittest
from datetime import datetime, timedelta, timezone

from corredor import __version__, conditions, forecast, web
from corredor.timeutil import format_ts

from .helpers import TempDataDir
from .test_aviso_zarpe import NOW, tabsa
from .test_web_alerts import add_run


class RelojProximoZarpe(TempDataDir):
    def _snap(self):
        add_run(NOW - timedelta(minutes=5), {"punta_arenas": 40, "porvenir": 40, "punta_delgada": 40,
                                             "bahia_azul": 40, "rio_verde": 40})
        tabsa([("2026-12-01", "15:00", "Punta Arenas", "NORMAL")])
        # pronóstico: viento fuerte a las 15:00 locales (18:00 UTC) para que el zarpe tenga su propio %
        forecast.save(format_ts(NOW), "test", {lugar: {"hourly": [
            {"t": format_ts(NOW.replace(minute=0) + timedelta(hours=i)), "wind": 30,
             "gust": 90 if i == 1 else 20, "dir": 270} for i in range(12)]}
            for lugar in ("punta_arenas", "porvenir")})
        return conditions.snapshot(now=NOW, fetch_forecast=False)

    def test_punta_arenas_porvenir_usa_el_proximo_zarpe(self):
        snap = self._snap()
        nxt = snap.next_sailing()
        self.assertIsNotNone(nxt)
        self.assertIsNotNone(nxt.p)
        pap = snap.route("punta_arenas_porvenir")
        html = web._gauge_de(snap, pap)
        self.assertIn("próximo zarpe", html)            # para lectores de pantalla (aria-label)
        self.assertIn("<span>prob. de<br>suspensión</span>", html)   # a la vista: la misma palabra que los demás cruces
        self.assertIn(f"<b>{round(nxt.p * 100)}<small>", html)
        # y es distinto del % del momento (ráfaga baja ahora, fuerte a la hora del zarpe)
        self.assertNotEqual(round(nxt.p * 100), round(pap.p_now * 100))

    def test_los_otros_cruces_usan_el_momento(self):
        snap = self._snap()
        pa = snap.route("primera_angostura")
        html = web._gauge_de(snap, pa)
        self.assertNotIn("próximo", html)
        self.assertIn("prob. de", html)

    def test_sin_zarpes_vuelve_al_momento(self):
        add_run(NOW - timedelta(minutes=5), {"punta_arenas": 40, "porvenir": 40})
        snap = conditions.snapshot(now=NOW, fetch_forecast=False)
        html = web._gauge_de(snap, snap.route("punta_arenas_porvenir"))
        self.assertNotIn("próximo", html)

    def test_version_nueva(self):
        self.assertEqual(__version__, "0.5.0")


if __name__ == "__main__":
    unittest.main()
