"""Si el clima falla justo en una corrida, la lectura de TABSA no se pierde para entrenar."""

import unittest
from datetime import datetime, timedelta, timezone

from corredor import model, storage
from corredor.timeutil import format_ts

from .helpers import TempDataDir

T = datetime(2026, 11, 24, 17, 0, tzinfo=timezone.utc)


def clima(t, rafaga):
    storage.append_rows(storage.WEATHER, [
        {"ts_utc": format_ts(t), "place": p, "gust_kmh": rafaga, "wind_kmh": rafaga / 2, "wind_dir_deg": 270}
        for p in ("punta_delgada", "bahia_azul", "punta_arenas", "porvenir")])


def estado(t, status):
    storage.append_rows(storage.TABSA_STATE, [
        {"ts_utc": format_ts(t), "crossing": "primera_angostura", "status": status}])


class MuestrasSinClima(TempDataDir):
    def test_usa_el_clima_de_la_corrida_vecina(self):
        clima(T - timedelta(minutes=30), 90)
        estado(T, "SUSPENDIDO")                       # el clima falló en esta corrida
        (ts, x, y), = model.samples_for("primera_angostura")
        self.assertEqual((ts, x[0], y), (T, 90.0, 1))

    def test_elige_la_corrida_mas_cercana(self):
        clima(T - timedelta(minutes=30), 40)
        clima(T + timedelta(minutes=10), 80)
        estado(T, "NORMAL")
        (_, x, _), = model.samples_for("primera_angostura")
        self.assertEqual(x[0], 80.0)

    def test_clima_demasiado_lejos_no_se_inventa(self):
        clima(T - timedelta(minutes=60), 90)
        estado(T, "SUSPENDIDO")
        self.assertEqual(model.samples_for("primera_angostura"), [])

    def test_zarpe_cancelado_sin_clima_propio(self):
        clima(T - timedelta(minutes=30), 75)
        storage.append_rows(storage.TABSA_SAILINGS, [{
            "ts_utc": format_ts(T), "date": "2026-11-24", "origin": "Porvenir", "destination": "Punta Arenas",
            "departure": "14:00", "status": "CANCELADO"}])
        (_, x, y), = model.samples_for("punta_arenas_porvenir")
        self.assertEqual((x[0], y), (75.0, 1))


if __name__ == "__main__":
    unittest.main()
