"""En sombra: "el zarpe anterior ya se canceló". Solo con lo que se sabía en cada momento."""

import unittest
from datetime import datetime, timezone

from corredor import model, sombra, storage
from corredor.timeutil import format_ts

from .helpers import TempDataDir


def utc(h, m=0, dia=1):
    return datetime(2026, 12, dia, h, m, tzinfo=timezone.utc)


def zarpe(leido, salida, origen, estado, dia="2026-12-01"):
    destino = "Porvenir" if origen == "Punta Arenas" else "Punta Arenas"
    storage.append_rows(storage.TABSA_SAILINGS, [{
        "ts_utc": format_ts(leido), "date": dia, "origin": origen, "destination": destino,
        "departure": salida, "status": estado}])


def clima(t):
    storage.append_rows(storage.WEATHER, [
        {"ts_utc": format_ts(t), "place": p, "gust_kmh": 66, "wind_kmh": 35, "wind_dir_deg": 230}
        for p in ("punta_arenas", "porvenir")])


V = ("2026-12-01", "15:00", "Porvenir")        # sale 18:00 UTC
I = ("2026-12-01", "18:00", "Punta Arenas")    # sale 21:00 UTC


class Vuelta(TempDataDir):
    def cargar(self):
        zarpe(utc(15), "15:00", "Porvenir", "NORMAL")
        zarpe(utc(15), "18:00", "Punta Arenas", "NORMAL")
        zarpe(utc(17), "15:00", "Porvenir", "CANCELADO")
        zarpe(utc(17), "18:00", "Punta Arenas", "NORMAL")
        zarpe(utc(19), "18:00", "Punta Arenas", "CANCELADO")
        zarpe(utc(20), "18:00", "Punta Arenas", "CANCELADO")

    def test_nunca_usa_informacion_posterior(self):
        self.cargar()
        z = sombra.Zarpes()
        self.assertEqual(z.anterior(I), V)
        self.assertEqual(z.anterior_cancelado(I, utc(16)), 0)   # todavía no se sabía
        self.assertEqual(z.anterior_cancelado(I, utc(17)), 1)
        self.assertEqual(z.anterior_cancelado(V, utc(20)), 0)   # el primero del día no tiene anterior

    def test_el_zarpe_de_ayer_no_cuenta(self):
        zarpe(utc(21, dia=1), "18:00", "Punta Arenas", "CANCELADO")
        zarpe(utc(10, dia=2), "08:00", "Porvenir", "NORMAL", dia="2026-12-02")
        z = sombra.Zarpes()
        self.assertIsNone(z.anterior(("2026-12-02", "08:00", "Porvenir")))

    def test_muestras_con_el_dato_nuevo(self):
        self.cargar()
        for h in (17, 19, 20):
            clima(utc(h))
        m = sombra.muestras_previo()
        self.assertTrue(all(len(x) == len(model.FEATURES) + 1 for _, x, _ in m))
        marcas = {(ts, y): x[-1] for ts, x, y in m}
        self.assertEqual(marcas[(utc(20), 1)], 1.0)             # el de las 18:00, con la vuelta cancelada
        self.assertEqual(marcas[(utc(17), 1)], 0.0)             # la vuelta misma no tenía anterior

    def test_conteo_y_horas_de_aviso(self):
        self.cargar()
        self.assertEqual(sombra.conteo_previo()["tras_cancelado"], [0, 0])   # el de las 18:00 todavía no salió
        zarpe(utc(21, 5), "18:00", "Punta Arenas", "CANCELADO")
        n = sombra.conteo_previo()
        self.assertEqual(n["tras_cancelado"], [1, 1])
        self.assertEqual(n["con_aviso"], [1, 1])
        self.assertEqual(n["horas_aviso"], [2.0])

    def test_sin_datos_suficientes_no_opina(self):
        self.cargar()
        clima(utc(17))
        self.assertIn("todavía no se puede evaluar", sombra.comparar_previo()["veredicto"])

    def test_no_cambia_el_modelo_real(self):
        self.cargar()
        clima(utc(17))
        antes = model.samples_for("punta_arenas_porvenir")
        sombra.texto_previo()
        self.assertEqual(model.samples_for("punta_arenas_porvenir"), antes)
        self.assertEqual(len(antes[0][1]), len(model.FEATURES))


if __name__ == "__main__":
    unittest.main()
