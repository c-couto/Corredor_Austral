"""En el celular la página abierta se congela en segundo plano: al volver tiene que recargarse sola."""

import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from corredor import pwa, web

CARPETA = Path(__file__).resolve().parent.parent / "paginas" / "en-vivo"

# Simula un navegador mínimo: se puede adelantar el reloj y avisar que la pestaña volvió a primer plano.
PRUEBA = r"""
const fs = require('fs');
let ahora = 1000000, recargas = 0, visible = 'visible';
const oyentes = {}, docOyentes = {};
global.Date = class extends Date { static now() { return ahora; } };
global.location = { protocol: 'https:', hash: '', reload() { recargas++; } };
Object.defineProperty(global, 'navigator', { value: { onLine: true }, configurable: true, writable: true });
global.document = { get visibilityState() { return visible; }, getElementById: () => null, querySelectorAll: () => [],
  addEventListener(t, f) { (docOyentes[t] = docOyentes[t] || []).push(f); } };
global.addEventListener = (t, f) => { (oyentes[t] = oyentes[t] || []).push(f); };
global.setInterval = () => 0; global.matchMedia = () => ({ matches: false, addEventListener() {} });
global.window = global;
const codigo = fs.readFileSync(process.argv[2], 'utf8');
new Function(codigo)();
const volver = () => { (docOyentes.visibilitychange || []).forEach((f) => f()); (oyentes.pageshow || []).forEach((f) => f({})); };
volver();                         // recién cargada: no recarga
if (recargas !== 0) throw new Error('recargó de más: ' + recargas);
ahora += 4 * 60e3; volver();      // 4 min: todavía es fresca
if (recargas !== 0) throw new Error('recargó antes de 5 min');
ahora += 2 * 60e3; volver();      // 6 min: vieja -> recarga
if (recargas < 1) throw new Error('no recargó con datos viejos');
const n = recargas; visible = 'hidden'; ahora += 3600e3; volver();   // en segundo plano no recarga
if (recargas !== n) throw new Error('recargó estando oculta');
visible = 'visible'; navigator.onLine = false; volver();              // sin conexión no recarga
if (recargas !== n) throw new Error('recargó sin conexión');
console.log('ok');
"""


@unittest.skipUnless(shutil.which("node"), "sin node")
class RecargaAlVolverTest(unittest.TestCase):
    def correr(self, codigo):
        with tempfile.TemporaryDirectory() as d:
            js, prueba = Path(d, "c.js"), Path(d, "t.js")
            js.write_text(codigo, encoding="utf-8")
            prueba.write_text(PRUEBA, encoding="utf-8")
            r = subprocess.run(["node", str(prueba), str(js)], capture_output=True, text=True)
        self.assertEqual(r.returncode, 0, r.stderr)

    def test_web_recarga_al_volver_si_pasaron_mas_de_5_minutos(self):
        self.correr(web.PWA_JS.replace("%%", "%"))

    def test_en_vivo_tiene_la_misma_regla(self):
        app = (CARPETA / "app.js").read_text(encoding="utf-8")
        self.assertIn("Date.now() - cargadaA > 3e5", app)
        self.assertIn('addEventListener("visibilitychange", alVolver)', app.replace("document.", ""))


class ServiceWorkerTest(unittest.TestCase):
    def test_pide_siempre_datos_nuevos_a_la_red(self):
        sw = pwa.service_worker()
        self.assertIn("cache: 'no-cache'", sw)       # no usar la copia del navegador (dura 10 min en GitHub Pages)
        self.assertIn("corredor-v2", sw)             # versión nueva: limpia las copias viejas del celular
        self.assertIn("/en-vivo/", sw)
