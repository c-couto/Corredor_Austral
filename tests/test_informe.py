"""Informe mensual: cuenta lo que pasó, dice lo que no sabe y no toca los datos."""

import contextlib
import io
import unittest
from datetime import datetime, timedelta, timezone

from corredor import cli, informe, storage
from corredor.timeutil import format_ts

from .helpers import TempDataDir

INI = datetime(2026, 11, 30, 3, 0, tzinfo=timezone.utc)   # 00:00 local del 30/11
FIN = datetime(2026, 12, 2, 3, 0, tzinfo=timezone.utc)
AHORA = datetime(2026, 12, 5, 12, 0, tzinfo=timezone.utc)


def lecturas(estados, cruce="primera_angostura", inicio=INI, cada=timedelta(minutes=30)):
    for i, estado in enumerate(estados):
        ts = format_ts(inicio + cada * i)
        storage.append_rows(storage.TABSA_STATE, [{"ts_utc": ts, "crossing": cruce, "status": estado, "icon": ""}])
        storage.append_rows(storage.WEATHER, [
            {"ts_utc": ts, "place": p, "wind_kmh": 40, "gust_kmh": 90 if estado != "NORMAL" else 30,
             "wind_dir_deg": 270, "forecast_gust_max_24h_kmh": 90, "source": "test"}
            for p in ("punta_delgada", "bahia_azul")])


def zarpe(fecha, hora, estado, origen="Punta Arenas", destino="Porvenir", leido="2026-12-01T00:00:00Z"):
    storage.append_rows(storage.TABSA_SAILINGS, [{"ts_utc": leido, "date": fecha, "origin": origen,
                                                  "destination": destino, "boarding": "", "departure": hora,
                                                  "status": estado, "icon": ""}])


class InformeTest(TempDataDir):
    def calcular(self):
        return informe.calcular(INI, FIN, now=AHORA)

    def test_una_suspension_con_duracion_y_rafaga(self):
        lecturas(["NORMAL", "NORMAL", "SUSPENDIDO", "SUSPENDIDO", "SUSPENDIDO", "NORMAL", "NORMAL"])
        corte, = self.calcular().cruces["Primera Angostura"]
        self.assertEqual(corte.estado, "SUSPENDIDO")
        self.assertEqual(corte.duracion(FIN), timedelta(hours=1.5))
        self.assertEqual(corte.rafaga_max, 90)

    def test_porcentaje_normal_y_lecturas(self):
        lecturas(["NORMAL"] * 4 + ["SUSPENDIDO"] * 2 + ["NORMAL"] * 4)   # 9 intervalos: 1 h de 4,5 h
        inf = self.calcular()
        self.assertEqual(inf.lecturas, 10)
        self.assertAlmostEqual(inf.horas_normal["Primera Angostura"], 100 * (1 - 1 / 4.5), places=3)

    def test_un_hueco_se_informa_y_no_cuenta_como_normal(self):
        lecturas(["NORMAL", "NORMAL"])
        lecturas(["NORMAL", "NORMAL"], inicio=INI + timedelta(hours=10))
        inf = self.calcular()
        self.assertEqual(len(inf.huecos), 1)
        self.assertIn("sin lecturas", informe.html(inf).lower())

    def test_corte_que_empezo_antes_se_recorta_al_periodo(self):
        lecturas(["SUSPENDIDO"] * 8 + ["NORMAL"], inicio=INI - timedelta(hours=3))   # sigue hasta 1 h después
        corte, = self.calcular().cruces["Primera Angostura"]
        self.assertEqual((corte.inicio, corte.duracion(FIN)), (INI, timedelta(hours=1)))

    def test_corte_posterior_no_entra(self):
        lecturas(["NORMAL", "SUSPENDIDO", "NORMAL"], inicio=FIN + timedelta(hours=1))
        self.assertEqual(self.calcular().cruces["Primera Angostura"], [])

    def test_zarpes_cancelados_y_otra_causa(self):
        lecturas(["NORMAL", "NORMAL"])
        zarpe("2026-11-30", "09:00", "NORMAL")
        zarpe("2026-11-30", "15:00", "CANCELADO", "Porvenir", "Punta Arenas")
        zarpe("2026-12-01", "09:00", "SUSPENDIDO")
        zarpe("2026-12-01", "09:00", "CANCELADO", leido="2026-12-01T10:00:00Z")   # gana la lectura más nueva
        zarpe("2026-12-20", "09:00", "CANCELADO")                                  # fuera del período
        storage.append_rows(storage.EVENTS, [{"ts_utc": "2026-12-02T00:00:00Z", "mode": "mar",
                                              "place": "2026-12-01 09:00 Punta Arenas",
                                              "kind": "zarpe_no_clima", "note": "avería"}])
        inf = self.calcular()
        self.assertEqual(inf.zarpes_programados, 3)
        self.assertEqual([(z.fecha, z.hora, z.causa) for z in inf.zarpes_afectados],
                         [("2026-11-30", "15:00", "viento / clima"),
                          ("2026-12-01", "09:00", "otra causa (anotada a mano)")])

    def test_zarpes_de_otras_rutas_no_cuentan(self):
        zarpe("2026-11-30", "09:00", "CANCELADO", "Punta Arenas", "Puerto Williams")
        self.assertEqual(self.calcular().zarpes_programados, 0)

    def test_sin_datos_no_falla(self):
        inf = self.calcular()
        self.assertEqual(inf.lecturas, 0)
        self.assertIn("Sin registros", informe.html(inf))
        self.assertIsNone(inf.horas_normal["Primera Angostura"])

    def test_html_escapa_y_trae_el_aviso(self):
        lecturas(["NORMAL", "SUSPENDIDO", "NORMAL"])
        texto = informe.html(self.calcular())
        self.assertIn("No es un documento oficial", texto)
        self.assertNotIn("<script", texto)

    def test_csv_con_una_fila_por_suspension_y_zarpe(self):
        lecturas(["NORMAL", "SUSPENDIDO", "NORMAL"])
        zarpe("2026-11-30", "15:00", "CANCELADO")
        filas = informe.csv_filas(self.calcular())
        self.assertEqual([f[0] for f in filas], ["tipo", "suspension", "zarpe"])

    def test_periodo_de_un_mes(self):
        desde, hasta = informe.periodo_mes("2026-12")
        self.assertEqual((hasta - desde).days, 31)
        self.assertEqual(informe.periodo_mes("2026-11")[1], desde)
        self.assertEqual(informe.periodo_mes("2026-12")[1], datetime(2027, 1, 1, 3, 0, tzinfo=timezone.utc))

    def test_el_comando_guarda_html_y_csv_sin_tocar_los_datos(self):
        lecturas(["NORMAL", "SUSPENDIDO", "NORMAL"])
        antes = (self.data_dir / "auto" / "tabsa_estado.csv").read_bytes()
        salida = self.data_dir.parent / "inf.html"
        with contextlib.redirect_stdout(io.StringIO()):
            cli.main(["informe", "--mes", "2026-11", "--out", str(salida), "--csv"])
        self.assertTrue(salida.exists() and salida.with_suffix(".csv").exists())
        self.assertEqual((self.data_dir / "auto" / "tabsa_estado.csv").read_bytes(), antes)

    def test_mes_mal_escrito(self):
        with self.assertRaises(SystemExit):
            cli.main(["informe", "--mes", "noviembre"])


if __name__ == "__main__":
    unittest.main()
