"""El proyecto promete funcionar desde Python 3.10 (y GitHub lo prueba). Estas pruebas corren en cualquier versión y
avisan si alguien escribe algo que solo existe desde 3.12: una barra invertida dentro de {} en una f-string
(PEP 701). En 3.10 eso es un error de sintaxis y se caen TODAS las pruebas de la web (pasó el 15/12/2026)."""

import ast
import sys
import unittest
from pathlib import Path

RAIZ = Path(__file__).resolve().parent.parent


def barras_en_f_strings(path: Path) -> list[str]:
    src = path.read_text(encoding="utf-8")
    malos = []
    for nodo in ast.walk(ast.parse(src)):
        if isinstance(nodo, ast.JoinedStr):
            for v in nodo.values:
                if isinstance(v, ast.FormattedValue):
                    expr = ast.get_source_segment(src, v.value) or ""
                    if "\\" in expr:
                        malos.append(f"{path.relative_to(RAIZ)}:{v.value.lineno}: {expr[:60]}")
    return malos


class CompatibilidadTest(unittest.TestCase):
    def test_sin_barras_invertidas_dentro_de_f_strings(self):
        archivos = [*(RAIZ / "corredor").rglob("*.py"), *(RAIZ / "ais").rglob("*.py")]
        malos = [m for a in archivos for m in barras_en_f_strings(a)]
        self.assertEqual(malos, [], "Python 3.10 no acepta esto: sacá la expresión de la f-string")

    def test_el_detector_encuentra_el_error(self):
        from tempfile import TemporaryDirectory
        malo = "x = 1\ny = f'{x.replace(\"a\", \"\\\\n\")}'\n"   # barra invertida dentro de {}
        with TemporaryDirectory() as d:
            f = Path(d) / "x.py"
            f.write_text(malo, encoding="utf-8")
            if sys.version_info < (3, 12):   # 3.10/3.11 ya lo rechazan solas: es justamente el error
                with self.assertRaises(SyntaxError):
                    ast.parse(malo)
                return
            global RAIZ
            viejo, RAIZ = RAIZ, Path(d)
            try:
                self.assertEqual(len(barras_en_f_strings(f)), 1)
            finally:
                RAIZ = viejo


if __name__ == "__main__":
    unittest.main()
