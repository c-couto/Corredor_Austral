"""App instalable: manifiesto, ícono PNG, service worker y enlaces en la web."""

import json
import struct
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from corredor import conditions, pwa, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_run


class Pwa(unittest.TestCase):
    def test_manifiesto_instalable_con_rutas_relativas(self):
        m = pwa.manifest()
        self.assertEqual(m["display"], "standalone")
        self.assertEqual((m["start_url"], m["scope"]), ("./", "./"))   # funciona en una subcarpeta
        tamanos = {i["sizes"] for i in m["icons"]}
        self.assertEqual(tamanos, {"192x192", "512x512"})
        self.assertTrue(all(not i["src"].startswith("/") for i in m["icons"]))
        json.dumps(m)

    def test_icono_es_un_png_valido_del_tamano_pedido(self):
        datos = pwa.icono_png(64)
        self.assertEqual(datos[:8], b"\x89PNG\r\n\x1a\n")
        ancho, alto = struct.unpack(">II", datos[16:24])
        self.assertEqual((ancho, alto), (64, 64))

    def test_service_worker_usa_red_primero_y_deja_en_vivo_afuera(self):
        sw = pwa.service_worker()
        self.assertIn("addEventListener('fetch'", sw)
        self.assertIn("/en-vivo/", sw)
        self.assertIn("cache.match", sw)

    def test_escribir_crea_todos_los_archivos(self):
        with tempfile.TemporaryDirectory() as d:
            pwa.escribir(Path(d))
            for nombre in pwa.ARCHIVOS:
                self.assertTrue((Path(d) / nombre).stat().st_size > 0, nombre)


class EnLaWeb(TempDataDir):
    def test_la_pagina_enlaza_el_manifiesto_y_tiene_el_aviso_sin_conexion(self):
        add_run(NOW - timedelta(minutes=5), {"punta_delgada": 30}, "NORMAL")
        html = web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW)
        self.assertIn('rel="manifest" href="manifest.webmanifest"', html)
        self.assertIn('rel="apple-touch-icon"', html)
        self.assertIn('id="offline"', html)
        self.assertIn('id="btn-app"', html)
        self.assertIn("serviceWorker.register('sw.js')", html)


if __name__ == "__main__":
    unittest.main()
