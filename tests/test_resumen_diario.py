"""Resumen diario: una sola vez, con la primera lectura desde las 7:00 hora local (10:00 UTC)."""

import unittest
from datetime import timedelta
from unittest import mock

from corredor import alerts, storage
from corredor.timeutil import parse_ts

from .helpers import TempDataDir


class ResumenDiario(TempDataDir):
    def lecturas(self, *horas):
        storage.append_rows(storage.TABSA_STATE, [
            {"ts_utc": ts, "crossing": cruce, "status": "NORMAL", "icon": ""}
            for ts in horas for cruce in ("Primera Angostura", "Rio Verde")])

    def toca(self, *horas, minutos_despues=1):
        self.lecturas(*horas)
        return alerts.toca_resumen_diario(now=parse_ts(horas[-1]) + timedelta(minutes=minutos_despues))

    def test_primera_lectura_desde_las_7(self):
        self.assertTrue(self.toca("2026-12-09T09:35:00Z", "2026-12-09T10:05:00Z"))

    def test_la_segunda_ya_no(self):
        self.assertFalse(self.toca("2026-12-09T10:05:00Z", "2026-12-09T10:20:00Z"))

    def test_antes_de_las_7_no(self):
        self.assertFalse(self.toca("2026-12-09T09:35:00Z"))

    def test_si_la_de_las_7_fallo_sale_con_la_siguiente(self):
        self.assertTrue(self.toca("2026-12-09T09:35:00Z", "2026-12-09T10:35:00Z"))

    def test_pasado_el_mediodia_no(self):
        self.assertFalse(self.toca("2026-12-09T09:35:00Z", "2026-12-09T15:05:00Z"))

    def test_lectura_vieja_no_se_repite(self):
        self.assertFalse(self.toca("2026-12-09T10:05:00Z", minutos_despues=30))

    def test_sin_datos_no(self):
        self.assertFalse(alerts.toca_resumen_diario())

    def avisar(self, diario, cambios=()):
        with mock.patch.object(alerts, "toca_resumen_diario", return_value=diario), \
                mock.patch.object(alerts, "official_changes", return_value=list(cambios)), \
                mock.patch.object(alerts, "risk_changes", return_value=[]), \
                mock.patch.object(alerts, "snapshot"), \
                mock.patch.object(alerts, "summary_text", return_value="RESUMEN"), \
                mock.patch.object(alerts, "_mandar_tarjeta", return_value=""), \
                mock.patch.object(alerts.telegram, "send", return_value=True) as send:
            alerts.notify()
        return [c[0][0] for c in send.call_args_list]

    def test_sin_cambios_manda_el_resumen(self):
        self.assertEqual(self.avisar(True), [alerts.SALUDO + "\n\nRESUMEN"])
        self.assertEqual(self.avisar(False), [])

    def test_con_cambios_va_un_solo_mensaje(self):
        cambio = {"subject": "Primera Angostura", "previous": "NORMAL", "current": "SUSPENDIDO"}
        enviados = self.avisar(True, [cambio])
        self.assertEqual(len(enviados), 1)
        self.assertIn(alerts.SALUDO, enviados[0])
        self.assertIn("NORMAL → SUSPENDIDO", enviados[0])


if __name__ == "__main__":
    unittest.main()
