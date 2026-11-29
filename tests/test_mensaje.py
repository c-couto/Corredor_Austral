"""Mensaje de WhatsApp ordenado y tarjeta JPG: mismos datos que la web, sin abrir el navegador."""

import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest import mock

from corredor import conditions, config, mensaje, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run


class MensajeTest(TempDataDir):
    def setUp(self):
        super().setUp()
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 100, "bahia_azul": 100,
                                             "punta_arenas": 40, "porvenir": 40, "rio_verde": 30}, "SUSPENDIDO")
        add_forecast(NOW, [100] * 6 + [30] * 42)
        self.snap = conditions.snapshot(NOW, fetch_forecast=False)

    def test_barra(self):
        self.assertEqual(mensaje.barra(0.0), "▱" * 10)
        self.assertEqual(mensaje.barra(1.0), "▰" * 10)
        self.assertEqual(mensaje.barra(0.5), "▰" * 5 + "▱" * 5)
        self.assertEqual(mensaje.barra(None), "▱" * 10)

    def test_texto_ordenado_con_formato_de_whatsapp(self):
        t = mensaje.whatsapp_text(self.snap)
        self.assertIn("*CORREDOR AUSTRAL*", t)
        for r in self.snap.routes:
            self.assertIn(f"*{r.name.upper()}*", t)          # un bloque en negrita por cruce
        self.assertEqual(t.count("━━━━━━━━━━━━━━━"), len(self.snap.routes) + 1)
        self.assertIn("Prob. de suspensión", t)
        self.assertIn(config.OFFICIAL_URL, t)
        self.assertNotIn("**", t)                            # WhatsApp usa *uno* solo

    def test_mismos_numeros_que_la_web(self):
        r = next(x for x in self.snap.routes if x.key == "primera_angostura")
        self.assertIn(f"*{conditions.pct(r.p_now)}*", mensaje.whatsapp_text(self.snap))
        self.assertIn(conditions.pct(r.p_now), mensaje.tarjeta_html(self.snap))

    def test_tarjeta_html_trae_los_tres_cruces_y_no_usa_internet(self):
        h = mensaje.tarjeta_html(self.snap)
        for r in self.snap.routes:
            self.assertIn(r.name, h)
        self.assertNotIn("http://", h.replace("http://www.w3.org/2000/svg", ""))
        self.assertNotIn("src=", h)
        self.assertEqual(h.count("<svg"), sum(1 for r in self.snap.routes if r.hours))   # un gráfico por cruce con pronóstico

    def test_tarjeta_sin_pronostico_no_se_rompe(self):
        for r in self.snap.routes:
            r.hours = []
        self.assertIn("Sin pronóstico", mensaje.tarjeta_html(self.snap))

    def test_tarjeta_jpg_usa_el_navegador_con_el_tamano_correcto(self):
        with mock.patch("corredor.browser.screenshot_jpg", return_value=Path("x.jpg")) as sh:
            mensaje.tarjeta_jpg(self.snap, Path("x.jpg"))
        args = sh.call_args.args
        self.assertEqual((args[2], args[3]), (mensaje.TARJETA_ANCHO, mensaje.TARJETA_ALTO))

    def test_web_usa_el_texto_nuevo_y_el_boton_solo_si_hay_imagen(self):
        sin = web.render(self.snap, NOW)
        self.assertNotIn("tarjeta.jpg", sin)
        self.assertIn("wa.me/?text=", sin)
        self.assertIn("%F0%9F%8C%89", sin)                   # 🌉 del texto nuevo
        con = web.render(self.snap, NOW, tarjeta=True)
        self.assertIn('href="tarjeta.jpg"', con)
        self.assertIn("navigator.share", con)                # celular: menú de compartir con la imagen
        self.assertIn("createObjectURL", con)                # compu: descarga real del archivo
        self.assertNotIn("navigator.share", sin)

    def test_si_falla_chrome_la_web_sale_igual(self):
        import tempfile
        with mock.patch("corredor.web.tarjeta_jpg", side_effect=RuntimeError("sin chrome")), \
                tempfile.TemporaryDirectory() as d:
            p = web.build_site(Path(d))
            self.assertTrue(p.exists())
            self.assertNotIn("tarjeta.jpg", p.read_text(encoding="utf-8"))

    def test_si_chrome_anda_la_web_ofrece_la_imagen(self):
        import tempfile
        with mock.patch("corredor.web.tarjeta_jpg") as t, tempfile.TemporaryDirectory() as d:
            p = web.build_site(Path(d))
            t.assert_called_once()
            self.assertEqual(t.call_args.args[1], Path(d) / "tarjeta.jpg")
            self.assertIn('href="tarjeta.jpg"', p.read_text(encoding="utf-8"))


if __name__ == "__main__":
    unittest.main()
