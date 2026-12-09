"""El mensaje de prueba de Telegram: explica qué falla, sin mostrar el token."""

import contextlib
import io
import os
import unittest
from unittest import mock

from corredor import cli, config
from corredor.channels import telegram

ENTORNO = {"TELEGRAM_BOT_TOKEN": "secreto123", "TELEGRAM_CHAT_ID": "@canal"}
BOTON = "https://t.me/canal"


class PruebaTelegram(unittest.TestCase):
    def probar(self, entorno=ENTORNO, boton=BOTON, falla=None):
        with mock.patch.dict(os.environ, entorno, clear=True), \
                mock.patch.object(config, "TELEGRAM_URL", boton), \
                mock.patch.object(telegram.net, "post_json", side_effect=falla) as post:
            ok, texto = telegram.prueba()
        return ok, texto, post

    def test_envia_una_vez_el_texto_de_prueba(self):
        ok, texto, post = self.probar()
        self.assertTrue(ok)
        self.assertIn(BOTON, texto)
        post.assert_called_once()
        self.assertEqual(post.call_args[0][1]["text"], telegram.TEXTO_PRUEBA)

    def test_sin_secrets_no_envia(self):
        ok, texto, post = self.probar(entorno={})
        self.assertFalse(ok)
        self.assertIn("TELEGRAM_BOT_TOKEN", texto)
        post.assert_not_called()

    def test_errores_con_pista_y_sin_token(self):
        for error, pista in (("HTTP Error 401: Unauthorized", "token"),
                             ("HTTP Error 403: Forbidden", "administrador"),
                             ("timed out secreto123", "conexión")):
            ok, texto, _ = self.probar(falla=OSError(error))
            self.assertFalse(ok)
            self.assertIn(pista, texto)
            self.assertNotIn("secreto123", texto)

    def test_avisa_si_el_boton_lleva_a_otro_lado(self):
        for chat in ("@otro", "123456"):
            ok, texto, _ = self.probar(entorno={**ENTORNO, "TELEGRAM_CHAT_ID": chat})
            self.assertFalse(ok)
            self.assertIn("no es al canal del botón", texto)

    def test_mayusculas_o_id_de_canal_no_son_error(self):
        for chat in ("@Canal", "-1001234567890"):
            self.assertTrue(self.probar(entorno={**ENTORNO, "TELEGRAM_CHAT_ID": chat})[0])

    def test_sin_boton_envia_y_lo_dice(self):
        ok, texto, _ = self.probar(boton="")
        self.assertTrue(ok)
        self.assertIn("CORREDOR_TELEGRAM_URL", texto)

    def test_el_comando_falla_si_algo_esta_mal(self):
        with mock.patch.dict(os.environ, {}, clear=True), contextlib.redirect_stdout(io.StringIO()):
            with self.assertRaises(SystemExit) as e:
                cli.main(["prueba-telegram"])
        self.assertEqual(e.exception.code, 1)


class AccionManual(unittest.TestCase):
    def test_los_comandos_de_la_accion_existen(self):
        texto = (config.ROOT / ".github" / "workflows" / "probar-telegram.yml").read_text(encoding="utf-8")
        for comando in (["notify", "--force"], ["prueba-telegram"]):
            self.assertIn("python3 -m corredor " + " ".join(comando), texto)
            cli.build_parser().parse_args(comando)


if __name__ == "__main__":
    unittest.main()
