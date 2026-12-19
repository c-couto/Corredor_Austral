"""App instalada en el celular (sin barra del navegador): botones Volver / Inicio para moverse."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from corredor import web

PRUEBA = r"""
const fs = require('fs');
const [,, archivo, pathname, standalone] = process.argv;
const hijos = []; let estilos = 0;
const el = () => ({ _h: [], setAttribute() {}, addEventListener(t, f) { this[t] = f; }, appendChild(x) { this._h.push(x); }, append(...x) { this._h.push(...x); }, style: {} });
global.window = global; Object.defineProperty(global, 'navigator', { value: { standalone: standalone === '1', onLine: true }, configurable: true });
global.matchMedia = () => ({ matches: false });
global.location = { href: 'https://x.test' + pathname, pathname, protocol: 'https:', hash: '', reload() {} };
global.history = { length: 3, back() { global.volvio = true; } };
global.addEventListener = () => {};
global.setInterval = () => 0;
const cuerpo = el();
global.document = { visibilityState: 'visible', head: { appendChild() { estilos++; }, append() { estilos++; } }, body: cuerpo,
  createElement: () => el(), getElementById: () => null, querySelectorAll: () => [], addEventListener() {} };
new Function(fs.readFileSync(archivo, 'utf8'))();
const barra = cuerpo._h.find((x) => x.className === 'barra-app');
const textos = barra ? barra._h.map((b) => b.innerHTML.replace(/<[^>]+>/g, '')) : [];
console.log(JSON.stringify(textos));
"""


@unittest.skipUnless(shutil.which("node"), "sin node")
class BarraAppTest(unittest.TestCase):
    def correr(self, pathname, standalone, pre="../"):
        js = web.PWA_JS.replace("%%", "%").replace("__INICIO__", pre)
        with tempfile.TemporaryDirectory() as d:
            a, t = Path(d, "c.js"), Path(d, "t.js")
            a.write_text(js, encoding="utf-8")
            t.write_text(PRUEBA, encoding="utf-8")
            r = subprocess.run(["node", str(t), str(a), pathname, "1" if standalone else "0"], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)
        return r.stdout.strip().splitlines()[-1]

    def test_en_una_pagina_interna_hay_volver_e_inicio(self):
        self.assertEqual(self.correr("/Corredor_Austral/historial/", True), '["Volver","Inicio"]')

    def test_en_la_portada_no_sobran_botones_de_ir_atras(self):
        self.assertEqual(self.correr("/Corredor_Austral/", True, pre="./"), '["Actualizar"]')

    def test_en_el_navegador_comun_no_aparece_nada(self):
        self.assertEqual(self.correr("/Corredor_Austral/historial/", False), "[]")

    def test_la_web_le_pasa_la_direccion_de_inicio(self):
        self.assertNotIn("__INICIO__", web.render.__doc__ or "")
        self.assertIn("__INICIO__", web.PWA_JS)

    def test_en_vivo_tiene_los_mismos_botones(self):
        app = (Path(__file__).resolve().parent.parent / "paginas" / "en-vivo" / "app.js").read_text(encoding="utf-8")
        for t in ("Volver", "Inicio", "barra-app", "display-mode: standalone"):
            self.assertIn(t, app)
