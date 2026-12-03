"""El aviso del zarpe anterior caído también va en el mensaje de Telegram."""

import unittest
from datetime import timedelta
from unittest import mock

from corredor import alerts, conditions

from .test_aviso_zarpe import NOW, snap, tabsa
from .helpers import TempDataDir

CANCELADO = [("2026-12-01", "15:00", "Porvenir", "CANCELADO"),
             ("2026-12-01", "18:00", "Punta Arenas", "NORMAL")]


class AvisoEnTelegram(TempDataDir):
    def test_el_resumen_lo_trae_en_el_bloque_de_porvenir(self):
        tabsa(CANCELADO)
        t = conditions.summary_text(snap())
        self.assertIn("Confirmá con TABSA el de las 18:00 (Punta Arenas → Porvenir)", t)
        self.assertEqual(t.count("que por ahora figura normal"), 1)
        self.assertLess(t.index("Punta Arenas ↔ Porvenir"), t.index("que por ahora figura normal"))
        self.assertLess(t.index("que por ahora figura normal"), t.index("Río Verde"))

    def test_llega_en_el_mensaje_de_cambio_de_estado(self):
        tabsa(CANCELADO)
        cambio = [{"subject": "2026-12-01 15:00 Porvenir -> Punta Arenas", "previous": "NORMAL",
                   "current": "CANCELADO"}]
        with mock.patch("corredor.alerts.snapshot", return_value=snap()):
            t = alerts.change_message(cambio, [])
        self.assertIn("NORMAL → CANCELADO", t)
        self.assertIn("que por ahora figura normal", t)

    def test_sin_zarpe_caido_el_mensaje_no_cambia(self):
        tabsa([("2026-12-01", "15:00", "Porvenir", "NORMAL"),
               ("2026-12-01", "18:00", "Punta Arenas", "NORMAL")])
        self.assertNotIn("que por ahora figura normal", conditions.summary_text(snap()))

    def test_con_datos_viejos_no_va(self):
        tabsa(CANCELADO, leido=NOW - timedelta(hours=5))
        self.assertNotIn("que por ahora figura normal", conditions.summary_text(snap()))


if __name__ == "__main__":
    unittest.main()
