"""Web: la vista de computadora usa todo el ancho y el celular no se toca."""

import unittest

from corredor import web


class Escritorio(unittest.TestCase):
    def test_hay_diseno_de_pantalla_completa(self):
        self.assertIn("@media (min-width:1024px)", web.CSS)
        self.assertIn("max-width:1400px", web.CSS)
        self.assertIn("@media (min-width:1700px)", web.CSS)

    def test_los_tres_cruces_van_en_tres_columnas_iguales(self):
        self.assertIn(".cruces{display:grid;grid-template-columns:repeat(3,minmax(0,1fr))", web.CSS)

    def test_el_diseno_grande_no_afecta_al_celular(self):
        # todo lo nuevo vive dentro de media queries de pantalla grande
        antes = web.CSS.split("@media (min-width:1024px)")[0]
        self.assertNotIn("max-width:1400px", antes)


if __name__ == "__main__":
    unittest.main()
