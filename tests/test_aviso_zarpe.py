"""Aviso en la web: si el zarpe anterior del mismo día no salió, pedir que se confirme el siguiente."""

import unittest
from datetime import datetime, timedelta, timezone

from corredor import conditions, storage, web
from corredor.timeutil import format_ts

from .helpers import TempDataDir

NOW = datetime(2026, 12, 1, 17, 10, tzinfo=timezone.utc)  # 14:10 local


def tabsa(zarpes, leido=NOW - timedelta(minutes=5)):
    ts = format_ts(leido)
    storage.append_rows(storage.TABSA_SAILINGS, [{
        "ts_utc": ts, "date": dia, "departure": hora, "origin": origen,
        "destination": "Porvenir" if origen == "Punta Arenas" else "Punta Arenas", "status": estado}
        for dia, hora, origen, estado in zarpes])
    storage.append_rows(storage.TABSA_STATE, [{"ts_utc": ts, "crossing": "primera_angostura", "status": "NORMAL"}])


def snap():
    return conditions.snapshot(now=NOW, fetch_forecast=False)


class AvisoZarpe(TempDataDir):
    def test_avisa_el_siguiente_del_mismo_dia(self):
        tabsa([("2026-12-01", "09:00", "Punta Arenas", "NORMAL"),
               ("2026-12-01", "15:00", "Porvenir", "CANCELADO"),
               ("2026-12-01", "18:00", "Punta Arenas", "NORMAL")])
        (a,) = conditions.avisos_zarpe_anterior(snap())
        self.assertEqual((a.anterior["departure"], a.siguiente["departure"]), ("15:00", "18:00"))
        html = web.render(snap(), now=NOW)
        self.assertIn("confirmá con TABSA</a> el de las <b>18:00</b>", html)
        self.assertEqual(html.count("que por ahora figura normal"), 1)

    def test_si_ya_esta_cancelado_o_todo_normal_no_avisa(self):
        tabsa([("2026-12-01", "15:00", "Porvenir", "CANCELADO"),
               ("2026-12-01", "18:00", "Punta Arenas", "CANCELADO")])
        self.assertEqual(conditions.avisos_zarpe_anterior(snap()), [])
        self.assertNotIn("que por ahora figura normal", web.render(snap(), now=NOW))

    def test_el_de_ayer_no_cuenta(self):
        tabsa([("2026-12-01", "18:00", "Punta Arenas", "CANCELADO"),
               ("2026-12-02", "08:00", "Porvenir", "NORMAL")])
        self.assertEqual(conditions.avisos_zarpe_anterior(snap()), [])

    def test_un_zarpe_que_ya_salio_no_se_avisa(self):
        tabsa([("2026-12-01", "09:00", "Punta Arenas", "CANCELADO"),
               ("2026-12-01", "12:00", "Porvenir", "NORMAL")])
        self.assertEqual(conditions.avisos_zarpe_anterior(snap()), [])

    def test_con_datos_viejos_no_se_afirma_nada(self):
        tabsa([("2026-12-01", "15:00", "Porvenir", "CANCELADO"),
               ("2026-12-01", "18:00", "Punta Arenas", "NORMAL")], leido=NOW - timedelta(hours=5))
        self.assertEqual(conditions.avisos_zarpe_anterior(snap()), [])

    def test_no_cambia_la_probabilidad(self):
        tabsa([("2026-12-01", "15:00", "Porvenir", "CANCELADO"),
               ("2026-12-01", "18:00", "Punta Arenas", "NORMAL")])
        antes = [(s.departure, s.p) for s in snap().sailings]
        conditions.avisos_zarpe_anterior(snap())
        self.assertEqual([(s.departure, s.p) for s in snap().sailings], antes)


if __name__ == "__main__":
    unittest.main()
