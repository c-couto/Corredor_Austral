"""De noche TABSA dice NORMAL aunque no haya zarpes: esas lecturas no cuentan para medir aciertos."""

import unittest
from datetime import datetime, timezone

from corredor import config, evaluacion, resultados, storage
from corredor.timeutil import format_ts

from .helpers import TempDataDir


def estado(hora_utc, crossing, status, dia=26):
    storage.append_rows(storage.TABSA_STATE, [{
        "ts_utc": format_ts(datetime(2026, 11, dia, hora_utc, 5, tzinfo=timezone.utc)),
        "crossing": crossing, "status": status}])


class HorarioServicio(unittest.TestCase):
    def test_en_servicio(self):
        # hora local = UTC-3
        t = lambda h: datetime(2026, 11, 26, h, 0, tzinfo=timezone.utc)
        self.assertTrue(evaluacion.en_servicio("primera_angostura", t(11)))    # 08:00 local
        self.assertFalse(evaluacion.en_servicio("primera_angostura", t(10)))   # 07:00 local
        self.assertFalse(evaluacion.en_servicio("rio_verde", t(2)))            # 23:00 local: ya cerró
        self.assertTrue(evaluacion.en_servicio("punta_arenas_porvenir", t(5))) # sin horario: siempre

    def test_normal_de_noche_no_cuenta(self):
        with TempDataDir():
            estado(5, "rio_verde", "NORMAL")     # 02:00 local: no cuenta
            estado(15, "rio_verde", "NORMAL")    # 12:00 local: cuenta
            obs = evaluacion.observaciones("rio_verde")
            self.assertEqual(len(obs), 1)
            self.assertEqual(obs[0].t.hour, 15)

    def test_una_suspension_cuenta_siempre(self):
        with TempDataDir():
            estado(5, "rio_verde", "SUSPENDIDO")  # de noche, pero es una suspensión real
            self.assertEqual(len(evaluacion.observaciones("rio_verde")), 1)

    def test_horarios_configurados(self):
        for ruta, (a, b) in config.SERVICE_HOURS.items():
            self.assertIn(ruta, config.ROUTES)
            self.assertTrue(0 <= a < b <= 24)


if __name__ == "__main__":
    unittest.main()
