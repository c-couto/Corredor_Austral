"""Zarpes cancelados por una causa que no es el clima: se anotan a mano y no entran a entrenar ni a evaluar."""

import argparse
import unittest
from datetime import datetime, timedelta, timezone

from corredor import cli, evaluacion, model, storage
from corredor.timeutil import format_ts, local_to_utc

from .helpers import TempDataDir

LEIDO = datetime(2026, 12, 6, 14, 0, tzinfo=timezone.utc)


def zarpe(dia, hora, origen, estado, leido=LEIDO):
    storage.append_rows(storage.TABSA_SAILINGS, [{
        "ts_utc": format_ts(leido), "date": dia, "origin": origen,
        "destination": "Porvenir" if origen == "Punta Arenas" else "Punta Arenas",
        "departure": hora, "status": estado}])


def clima(t, rafaga=40):
    storage.append_rows(storage.WEATHER, [
        {"ts_utc": format_ts(t), "place": p, "gust_kmh": rafaga, "wind_kmh": rafaga / 2, "wind_dir_deg": 250}
        for p in ("punta_arenas", "porvenir")])


def marcar(fecha, hora, origen, revertir=False, nota="avería"):
    cli.cmd_causa_zarpe(argparse.Namespace(fecha=fecha, hora=hora, origen=origen, nota=nota, revertir=revertir))


class CausaZarpe(TempDataDir):
    def setUp(self):
        super().setUp()
        sale = local_to_utc("2026-12-06", "12:30")
        for k in range(3):                       # 3 lecturas dentro de la hora del zarpe
            t = sale + timedelta(minutes=10 * k)
            clima(t)
            zarpe("2026-12-06", "12:30", "Porvenir", "CANCELADO", leido=t)

    def test_sin_marca_cuenta_como_suspension(self):
        self.assertEqual(model.events_for("punta_arenas_porvenir"), 1)
        self.assertEqual(len(model.samples_for("punta_arenas_porvenir")), 3)
        self.assertEqual(sum(o.y for o in evaluacion.observaciones("punta_arenas_porvenir")), 1)

    def test_marcado_no_entra_a_nada(self):
        marcar("2026-12-06", "12:30", "Porvenir")
        self.assertEqual(model.events_for("punta_arenas_porvenir"), 0)
        self.assertEqual(model.samples_for("punta_arenas_porvenir"), [])            # se saca, no cuenta como normal
        self.assertEqual(evaluacion.observaciones("punta_arenas_porvenir"), [])

    def test_no_afecta_a_otros_zarpes(self):
        zarpe("2026-12-06", "16:00", "Punta Arenas", "NORMAL", leido=local_to_utc("2026-12-06", "16:00"))
        clima(local_to_utc("2026-12-06", "16:00"))
        marcar("2026-12-06", "12:30", "Porvenir")
        self.assertEqual(len(model.samples_for("punta_arenas_porvenir")), 1)

    def test_se_puede_deshacer_y_gana_la_ultima(self):
        marcar("2026-12-06", "12:30", "Porvenir")
        marcar("2026-12-06", "12:30", "Porvenir", revertir=True)
        self.assertEqual(model.events_for("punta_arenas_porvenir"), 1)
        self.assertEqual(model.non_weather_sailings(), set())

    def test_zarpe_inexistente_no_se_anota(self):
        with self.assertRaises(SystemExit):
            marcar("2026-12-06", "13:45", "Porvenir")
        self.assertEqual(storage.read_rows(storage.EVENTS), [])

    def test_la_nota_queda_guardada_y_el_origen_no_distingue_tildes_ni_mayusculas(self):
        marcar("2026-12-06", "12:30", "porvenir", nota="avería, según TABSA por teléfono")
        (fila,) = storage.read_rows(storage.EVENTS)
        self.assertEqual(fila["kind"], model.CAUSA_NO_CLIMA)
        self.assertIn("según TABSA", fila["note"])
        self.assertEqual(model.non_weather_sailings(), {("2026-12-06", "12:30", "porvenir")})


def fila(hora_local, rafaga, y, dia=6):
    t = local_to_utc(f"2026-12-{dia:02d}", hora_local)
    return {"ruta": "punta_arenas_porvenir", "t": t, "estado": "CANCELADO" if y else "NORMAL", "y": y, "rafaga0": rafaga}


class Sospechosos(unittest.TestCase):
    def test_cancelado_con_menos_viento_que_uno_que_salio(self):
        filas = [fila("09:30", 70, 0), fila("12:30", 45, 1), fila("16:00", 80, 1)]
        self.assertEqual([f["rafaga0"] for f in evaluacion.sospechosos(filas)], [45])

    def test_ninguno_si_todos_los_cancelados_tenian_mas_viento(self):
        self.assertEqual(evaluacion.sospechosos([fila("09:30", 60, 0), fila("12:30", 71, 1)]), [])

    def test_otro_dia_no_se_compara(self):
        self.assertEqual(evaluacion.sospechosos([fila("09:30", 90, 0, dia=5), fila("12:30", 45, 1, dia=6)]), [])

    def test_el_informe_los_lista_con_el_comando(self):
        L = evaluacion._sin_explicacion_de_viento([fila("09:30", 70, 0), fila("12:30", 45, 1)])
        self.assertIn("causa-zarpe 2026-12-06 12:30", "\n".join(L))
        self.assertIn("ninguno", evaluacion._sin_explicacion_de_viento([fila("12:30", 71, 1)])[0])


if __name__ == "__main__":
    unittest.main()
