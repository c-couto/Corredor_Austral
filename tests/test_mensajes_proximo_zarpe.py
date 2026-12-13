"""Telegram, WhatsApp y la tarjeta muestran el mismo número que la web: el % del próximo zarpe en Porvenir."""

import unittest

from corredor import conditions, mensaje

from .helpers import TempDataDir
from . import test_reloj_proximo_zarpe as reloj


class MensajesProximoZarpe(TempDataDir):
    _snap = reloj.RelojProximoZarpe._snap

    def _datos(self):
        snap = self._snap()
        pap = snap.route("punta_arenas_porvenir")
        p, proximo = conditions.prob_mostrada(snap, pap)
        self.assertTrue(proximo)
        self.assertNotEqual(round(p * 100), round(pap.p_now * 100))
        return snap, pap, conditions.pct(p), conditions.pct(pap.p_now)

    def test_funcion_comun(self):
        snap, pap, _, _ = self._datos()
        p, proximo = conditions.prob_mostrada(snap, snap.route("primera_angostura"))
        self.assertFalse(proximo)
        self.assertEqual(p, snap.route("primera_angostura").p_now)

    def test_texto_corto_telegram(self):
        snap, pap, del_zarpe, ahora = self._datos()
        texto = conditions.summary_text(snap)
        self.assertIn(f"Probabilidad de suspensión: {del_zarpe}", texto)
        self.assertNotIn(f"Probabilidad de suspensión: {ahora}", texto.split("Porvenir")[1].split("Río Verde")[0])

    def test_whatsapp(self):
        snap, pap, del_zarpe, _ = self._datos()
        self.assertIn(f"Prob. de suspensión: *{del_zarpe}*", mensaje.whatsapp_text(snap))

    def test_tarjeta(self):
        snap, pap, del_zarpe, _ = self._datos()
        html = mensaje.tarjeta_html(snap)
        self.assertIn("prob. de suspensión", html)
        self.assertNotIn("próximo zarpe", html.split("<section")[1] if "<section" in html else html)
        self.assertIn(del_zarpe, html)

    def test_otros_cruces_sin_cambios(self):
        snap, *_ = self._datos()
        self.assertIn("Prob. de suspensión: *", mensaje.whatsapp_text(snap))


if __name__ == "__main__":
    unittest.main()
