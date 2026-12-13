"""En sombra: ola estimada con el viento y el largo de mar abierto (Punta Arenas ↔ Porvenir)."""

import unittest
from datetime import datetime, timezone

from corredor import sombra

from .helpers import TempDataDir
from .test_sombra_vuelta import clima, utc, zarpe


class OlaEstimada(unittest.TestCase):
    def test_tabla_de_fetch_completa_y_razonable(self):
        self.assertEqual(sorted(sombra.FETCH_KM), [i * 22.5 for i in range(16)])
        self.assertTrue(all(0 < km <= 150 for km in sombra.FETCH_KM.values()))

    def test_fetch_interpola_y_da_la_vuelta(self):
        self.assertEqual(sombra.fetch_km(90), sombra.FETCH_KM[90.0])
        medio = sombra.fetch_km(101.25)
        self.assertAlmostEqual(medio, (sombra.FETCH_KM[90.0] + sombra.FETCH_KM[112.5]) / 2)
        esperado = (sombra.FETCH_KM[337.5] + sombra.FETCH_KM[0.0]) / 2        # 348,75° queda entre NNO y N
        self.assertAlmostEqual(sombra.fetch_km(348.75), esperado)
        self.assertEqual(sombra.fetch_km(360 + 90), sombra.fetch_km(90))

    def test_mas_viento_mas_ola(self):
        olas = [sombra.ola_estimada_m(v, 157.5) for v in (10, 30, 50, 70)]
        self.assertEqual(olas, sorted(olas))
        self.assertGreater(olas[-1], olas[0])

    def test_mas_mar_abierto_mas_ola(self):
        self.assertGreater(sombra.ola_estimada_m(50, 157.5), sombra.ola_estimada_m(50, 90))   # 77 km contra 13 km

    def test_nunca_pasa_del_mar_desarrollado(self):
        u = 100 / 3.6
        self.assertLessEqual(sombra.ola_estimada_m(100, 157.5), 0.243 * u * u / sombra.G + 1e-9)
        self.assertGreater(sombra.ola_estimada_m(2, 157.5), 0)

    def test_sin_direccion_usa_el_promedio(self):
        sin = sombra.ola_estimada_m(50, None)
        self.assertGreater(sin, sombra.ola_estimada_m(50, 90))
        self.assertLess(sin, sombra.ola_estimada_m(50, 157.5))


class OlaEnLasMuestras(TempDataDir):
    def test_la_muestra_trae_la_ola_calculada_con_su_viento_y_direccion(self):
        zarpe(utc(18), "15:00", "Porvenir", "NORMAL")
        clima(utc(18))                              # ráfaga 66, viento 35, dirección 230
        muestras = sombra.muestras_ola()
        self.assertEqual(len(muestras), 1)
        self.assertAlmostEqual(muestras[0][1][-1], sombra.ola_estimada_m(35, 230), places=6)
        self.assertEqual(len(muestras[0][1]), 5)    # los 4 datos de siempre + la ola

    def test_con_pocos_datos_no_saca_conclusiones(self):
        zarpe(utc(18), "15:00", "Porvenir", "CANCELADO")
        clima(utc(18))
        self.assertIn("todavía no se puede evaluar", sombra.comparar_ola()["veredicto"])
        self.assertIn("ESTIMADA", "\n".join(sombra.texto_ola()))

    def test_el_informe_la_incluye_y_no_escribe_datos(self):
        zarpe(utc(18), "15:00", "Porvenir", "NORMAL")
        clima(utc(18))
        antes = sorted(p.name for p in self.data_dir.rglob("*") if p.is_file())
        self.assertIn("ola ESTIMADA", sombra.texto(["punta_arenas_porvenir"]))
        self.assertEqual(sorted(p.name for p in self.data_dir.rglob("*") if p.is_file()), antes)


if __name__ == "__main__":
    unittest.main()
