"""En sombra: ¿máximo o promedio de las ráfagas de las dos orillas de Punta Arenas–Porvenir?"""

import unittest
from datetime import datetime, timedelta, timezone

from corredor import model, sombra

T0 = datetime(2026, 12, 1, 12, tzinfo=timezone.utc)


def caso(i, pa, porv, y):
    return (T0 + timedelta(hours=i), {"punta_arenas": pa, "porvenir": porv}, y)


def casos_donde_gana_el_promedio():
    """Una orilla a veces exagera: el máximo da falsas alarmas, el promedio no."""
    out = []
    for i in range(20):                       # días tranquilos
        out.append(caso(2 * i, 30, 30, 0))
    for i in range(20, 26):                   # una orilla sola con viento fuerte, TABSA normal
        out.append(caso(2 * i, 90, 25, 0))
    for i in range(26, 36):                   # temporal de verdad: viento fuerte en las dos
        out.append(caso(2 * i, 85, 85, 1))
    return out


class Agregado(unittest.TestCase):
    def test_pocos_casos_no_opina(self):
        c = sombra.comparar_agregado([caso(0, 30, 30, 0)])
        self.assertIn("todavía no se puede evaluar", c["veredicto"])

    def test_el_promedio_gana_cuando_una_orilla_exagera(self):
        # mezclo normales y temporales en las dos mitades del tiempo
        casos = casos_donde_gana_el_promedio()
        reordenado = sorted(casos, key=lambda c: (c[0].hour * 7 + c[0].day) % 13)
        for i, (_, g, y) in enumerate(reordenado):
            reordenado[i] = (T0 + timedelta(hours=i), g, y)
        c = sombra.comparar_agregado(reordenado)
        m = c["metricas"]["todo"]
        self.assertLess(m["promedio de los dos puntos"]["brier"], m["máximo de los dos puntos (el actual)"]["brier"])
        self.assertEqual(m["promedio de los dos puntos"]["rojo_falsas"], 0)
        self.assertGreater(m["máximo de los dos puntos (el actual)"]["rojo_falsas"], 0)

    def test_agregados(self):
        self.assertEqual(sombra.AGREGADOS["promedio de los dos puntos"]([60, 80]), 70)
        self.assertEqual(sombra.AGREGADOS["máximo de los dos puntos (el actual)"]([60, 80]), 80)

    def test_no_toca_el_modelo_real(self):
        antes = model.route_vector({"punta_arenas": {"gust_kmh": "90", "wind_kmh": "40", "wind_dir_deg": "250"},
                                    "porvenir": {"gust_kmh": "30", "wind_kmh": "20", "wind_dir_deg": "250"}},
                                   ("punta_arenas", "porvenir"))
        sombra.comparar_agregado([])
        self.assertEqual(antes[0], 90.0)       # el modelo real sigue usando el máximo


if __name__ == "__main__":
    unittest.main()
