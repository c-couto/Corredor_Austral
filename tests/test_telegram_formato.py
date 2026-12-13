"""El mensaje de Telegram: un bloque ordenado por cruce, con viñetas."""

import unittest
from datetime import timedelta

from corredor import conditions

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run


class FormatoTelegram(TempDataDir):
    def texto(self, gusts=None):
        add_run(NOW - timedelta(minutes=5), gusts or {"punta_delgada": 30, "bahia_azul": 30, "punta_arenas": 30,
                                                       "porvenir": 30, "rio_verde": 30}, "NORMAL")
        return conditions.summary_text(conditions.snapshot(now=NOW, fetch_forecast=False))

    def test_bloque_de_un_cruce(self):
        add_forecast(NOW, [30] * 48)
        lineas = self.texto().split("\n")
        i = next(k for k, l in enumerate(lineas) if "Primera Angostura" in l)
        self.assertEqual(lineas[i], "🟢 Primera Angostura: TABSA: NORMAL")
        self.assertEqual(lineas[i + 1], "• Se espera cruce normal")
        self.assertRegex(lineas[i + 2], r"^• Ráfagas \d+ km/h$")
        self.assertRegex(lineas[i + 3], r"^• Probabilidad de suspensión: \d+ %$")
        self.assertEqual(lineas[i + 4], "")                     # línea en blanco antes de "Próximas 24 h"
        self.assertTrue(lineas[i + 5].startswith("Próximas 24 h: "))

    def test_un_bloque_por_cruce_separados_por_linea_en_blanco(self):
        t = self.texto()
        for nombre in ("Primera Angostura", "Punta Arenas ↔ Porvenir", "Río Verde"):
            self.assertIn(f"\n\n🟢 {nombre}" if nombre != "Primera Angostura" else "🟢 Primera Angostura", t)
        self.assertNotIn("\n\n\n", t)
        self.assertNotIn(" · ráfagas", t)                       # ya no va todo en una sola línea

    def test_sin_datos_de_viento(self):
        add_run(NOW - timedelta(minutes=5), {"ushuaia": 20}, "NORMAL")
        t = conditions.summary_text(conditions.snapshot(now=NOW, fetch_forecast=False))
        self.assertIn("• Sin datos de viento", t)


if __name__ == "__main__":
    unittest.main()
