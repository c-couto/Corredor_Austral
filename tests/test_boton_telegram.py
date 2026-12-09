"""El botón para suscribirse a los avisos por Telegram."""

import unittest
from datetime import datetime, timedelta, timezone
from unittest import mock

from corredor import conditions, config, web

from .helpers import TempDataDir
from .test_web_alerts import add_run

AHORA = datetime(2026, 12, 8, 20, 0, tzinfo=timezone.utc)


class Enlace(unittest.TestCase):
    def test_formas_validas(self):
        for valor in ("@corredor", "t.me/corredor", "https://t.me/corredor", " http://t.me/corredor "):
            self.assertEqual(config.enlace_telegram(valor), "https://t.me/corredor", valor)

    def test_lo_que_no_es_de_telegram_se_ignora(self):
        for valor in ("", "corredor", "https://ejemplo.com/x", "javascript:alert(1)", "t.me/", "@"):
            self.assertEqual(config.enlace_telegram(valor), "", valor)


class Boton(TempDataDir):
    def _pagina(self, url):
        add_run(AHORA - timedelta(minutes=5), {"punta_delgada": 30}, "NORMAL")
        with mock.patch.object(config, "TELEGRAM_URL", url):
            return web.render(conditions.snapshot(AHORA, fetch_forecast=False), AHORA)

    def test_con_canal_aparece_arriba_de_las_tarjetas(self):
        pagina = self._pagina("https://t.me/corredor")
        self.assertIn('<a class="avisos" href="https://t.me/corredor"', pagina)
        self.assertLess(pagina.index('class="avisos"'), pagina.index('<article class="card route'))

    def test_sin_canal_no_se_ofrece(self):
        self.assertNotIn('<a class="avisos"', self._pagina(""))


if __name__ == "__main__":
    unittest.main()
