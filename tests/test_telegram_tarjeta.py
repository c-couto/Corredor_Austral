"""La tarjeta (imagen) se manda por Telegram junto al aviso de texto, sin cortar nada si falla."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from corredor import alerts
from corredor.channels import telegram

from .helpers import TempDataDir, fake_urlopen

ENV = {"TELEGRAM_BOT_TOKEN": "123:SECRETO", "TELEGRAM_CHAT_ID": "@canal"}


class FotoTest(TempDataDir):
    def jpg(self):
        d = tempfile.mkdtemp()
        p = Path(d) / "t.jpg"
        p.write_bytes(b"\xff\xd8JPGDATA\xff\xd9")
        return p

    def test_multipart_lleva_campos_y_archivo(self):
        cuerpo, tipo = telegram.multipart({"chat_id": "@canal", "caption": "hola"}, "photo", "x.jpg",
                                          b"BYTES", "image/jpeg")
        limite = tipo.split("boundary=")[1]
        self.assertTrue(tipo.startswith("multipart/form-data"))
        self.assertIn(b'name="chat_id"\r\n\r\n@canal', cuerpo)
        self.assertIn(b'name="photo"; filename="x.jpg"', cuerpo)
        self.assertIn(b"BYTES", cuerpo)
        self.assertTrue(cuerpo.endswith(f"--{limite}--\r\n".encode()))

    def test_sin_configurar_no_manda_foto(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            self.assertFalse(telegram.send_photo(self.jpg()))

    def test_manda_la_foto_a_sendphoto(self):
        with mock.patch.dict(os.environ, ENV, clear=True), fake_urlopen([{"ok": True}]) as m:
            self.assertTrue(telegram.send_photo(self.jpg(), "leyenda"))
        req = m.call_args[0][0]
        self.assertTrue(req.full_url.endswith("/sendPhoto"))
        self.assertIn(b"JPGDATA", req.data)
        self.assertIn(b"leyenda", req.data)

    def test_el_token_no_aparece_en_el_error_de_la_foto(self):
        with mock.patch.dict(os.environ, ENV, clear=True), \
                fake_urlopen([ValueError("fallo en https://api.telegram.org/bot123:SECRETO/sendPhoto")]):
            with self.assertRaises(RuntimeError) as ctx:
                telegram.send_photo(self.jpg())
        self.assertNotIn("SECRETO", str(ctx.exception))


class NotifyConTarjetaTest(TempDataDir):
    def test_manda_texto_y_despues_la_tarjeta(self):
        with mock.patch("corredor.alerts.telegram.send", return_value=True), \
                mock.patch("corredor.alerts.telegram.send_photo") as foto, \
                mock.patch("corredor.mensaje.tarjeta_jpg", return_value=Path("x.jpg")), \
                mock.patch("corredor.alerts.snapshot"):
            out = alerts.notify(force=True)
        foto.assert_called_once()
        self.assertIn("Tarjeta enviada", out)

    def test_si_falla_la_tarjeta_el_aviso_no_se_corta(self):
        with mock.patch("corredor.alerts.telegram.send", return_value=True), \
                mock.patch("corredor.mensaje.tarjeta_jpg", side_effect=RuntimeError("sin chrome")), \
                mock.patch("corredor.alerts.snapshot"):
            out = alerts.notify(force=True)       # no lanza
        self.assertIn("No se pudo mandar la tarjeta", out)

    def test_sin_telegram_no_se_intenta_la_tarjeta(self):
        with mock.patch("corredor.alerts.telegram.send", return_value=False), \
                mock.patch("corredor.mensaje.tarjeta_jpg") as t, \
                mock.patch("corredor.alerts.snapshot"):
            alerts.notify(force=True)
        t.assert_not_called()


if __name__ == "__main__":
    unittest.main()
