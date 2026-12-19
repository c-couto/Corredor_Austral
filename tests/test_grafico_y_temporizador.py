"""Gráfico de suspensiones reales por día (Historial) y temporizador del próximo zarpe (Próximos zarpes)."""

import re
import shutil
import subprocess
import tempfile
import unittest
from datetime import timedelta
from pathlib import Path

from corredor import conditions, model, web

from .helpers import TempDataDir
from .test_web_alerts import NOW, add_forecast, add_run
from .test_web_limpieza import add_sailing

TODOS = {"punta_delgada": 30, "punta_arenas": 30, "porvenir": 30, "rio_verde": 30}


def con_historia():
    """Un temporal en Primera Angostura el día 15 y zarpes cancelados el 16 (uno leído antes como normal)."""
    add_run(NOW - timedelta(days=2, hours=5), TODOS, "NORMAL")
    add_run(NOW - timedelta(days=2, hours=3), {**TODOS, "punta_delgada": 95}, "SUSPENDIDO")
    add_run(NOW - timedelta(days=2, hours=1), TODOS, "NORMAL")
    add_sailing(NOW - timedelta(days=1, hours=9), "2026-11-16", "09:00", "Punta Arenas", "Porvenir", "NORMAL")
    add_sailing(NOW - timedelta(days=1, hours=8), "2026-11-16", "09:00", "Punta Arenas", "Porvenir", "CANCELADO")
    add_sailing(NOW - timedelta(days=1, hours=8), "2026-11-16", "15:00", "Punta Arenas", "Porvenir", "CANCELADO")
    add_sailing(NOW - timedelta(days=1, hours=8), "2026-11-16", "11:00", "Porvenir", "Punta Arenas", "NORMAL")
    add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
    add_forecast(NOW, [30] * 48)
    return conditions.snapshot(now=NOW, fetch_forecast=False)


class SuspensionesPorDiaTest(TempDataDir):
    def test_los_totales_coinciden_con_los_que_cuenta_el_modelo(self):
        snap = con_historia()
        for key in ("primera_angostura", "punta_arenas_porvenir", "rio_verde"):
            total = sum(d.get(key, 0) for d in snap.susp_dias.values())
            self.assertEqual(total, model.events_for(key), key)

    def test_cada_suspension_cae_en_su_dia_y_su_cruce(self):
        snap = con_historia()
        self.assertEqual(snap.susp_dias["2026-11-15"], {"primera_angostura": 1})
        self.assertEqual(snap.susp_dias["2026-11-16"], {"punta_arenas_porvenir": 2})   # 09:00 (releído) y 15:00
        self.assertNotIn("2026-11-17", snap.susp_dias)

    def test_el_grafico_esta_en_el_historial_con_el_detalle_de_cada_dia(self):
        snap = con_historia()
        html = web.render(snap, now=NOW, pagina="historial")
        graf = html.split('<svg class="gsus"')[1].split("</svg>")[0]
        self.assertIn("<title>Dom 15/11 · Primera Angostura: 1</title>", graf)
        self.assertIn("<title>Lun 16/11 · Punta Arenas", graf)
        self.assertIn("<title>Mar 17/11 · sin suspensiones</title>", graf)
        self.assertIn("3 suspensiones en", html)
        self.assertIn('role="img"', html)
        self.assertNotIn('class="gsus"', web.render(snap, now=NOW))   # no está en la portada

    def test_sin_suspensiones_lo_dice_y_no_dibuja(self):
        add_run(NOW - timedelta(days=3), TODOS, "NORMAL")
        add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
        html = web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW, pagina="historial")
        self.assertNotIn('<svg class="gsus"', html)
        self.assertIn("Sin suspensiones registradas desde que empezamos a medir", html)

    def test_no_pasa_de_90_dias(self):
        add_run(NOW - timedelta(days=200), {"punta_delgada": 30}, "NORMAL")
        add_run(NOW - timedelta(days=5, hours=3), {"punta_delgada": 95}, "SUSPENDIDO")
        add_run(NOW - timedelta(days=5, hours=2), {"punta_delgada": 30}, "NORMAL")
        add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
        html = web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW, pagina="historial")
        graf = html.split('<svg class="gsus"')[1].split("</svg>")[0]
        self.assertEqual(graf.count("<g><title>"), 90)


class TemporizadorTest(TempDataDir):
    def snap(self, estado="NORMAL"):
        add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
        add_sailing(NOW - timedelta(minutes=5), "2026-11-17", "18:00", "Punta Arenas", "Porvenir", estado)
        add_sailing(NOW - timedelta(minutes=5), "2026-11-17", "20:00", "Porvenir", "Punta Arenas", "NORMAL")
        return conditions.snapshot(now=NOW, fetch_forecast=False)

    def test_cuenta_regresiva_hasta_el_proximo_zarpe_de_tabsa(self):
        snap = self.snap()
        s = snap.next_sailing()
        html = web.render(snap, now=NOW)
        caja = html.split('id="prox-zarpe"')[1].split("</div></div>")[0]
        self.assertIn(f'data-t="{int(s.departure_utc.timestamp() * 1000)}"', html)
        self.assertIn(f'<b id="prox-t">{conditions.fmt_duration(s.departure_utc - NOW)}</b>', caja)
        self.assertIn("Próximo zarpe: hoy 18:00 · Punta Arenas → Porvenir", caja)
        self.assertIn("horario leído de TABSA a las", caja)
        self.assertNotIn("data-parado", html.split('id="prox-zarpe"')[1].split(">")[0])

    def test_si_tabsa_lo_cancela_no_hay_cuenta_ni_ferri_en_camino(self):
        html = web.render(self.snap("CANCELADO"), now=NOW)
        cabecera = html.split('id="prox-zarpe"')[1].split(">")[0]
        self.assertIn("data-parado=1", cabecera)
        self.assertIn('class="prox parado"', html)
        self.assertIn('<b id="prox-t">Cancelado</b>', html)
        self.assertNotIn("Próximo zarpe:", html)

    def test_sin_zarpes_no_hay_temporizador(self):
        add_run(NOW - timedelta(minutes=5), TODOS, "NORMAL")
        html = web.render(conditions.snapshot(now=NOW, fetch_forecast=False), now=NOW)
        self.assertNotIn("prox-zarpe", html)

    def test_en_la_pagina_de_punta_arenas_porvenir_tambien(self):
        self.assertIn('id="prox-zarpe"', web.render(self.snap(), now=NOW, ruta="punta_arenas_porvenir"))
        self.assertNotIn('id="prox-zarpe"', web.render(self.snap(), now=NOW, ruta="rio_verde"))

    def test_respeta_movimiento_reducido(self):
        self.assertIn("prefers-reduced-motion:reduce){.prox-linea i{transition:none}", web.CSS)

    @unittest.skipUnless(shutil.which("node"), "hace falta node")
    def test_el_script_del_temporizador_es_javascript_valido(self):
        with tempfile.TemporaryDirectory() as d:
            f = Path(d) / "prox.js"
            f.write_text(web.PROX_JS, encoding="utf-8")
            r = subprocess.run(["node", "--check", str(f)], capture_output=True, text=True)
            self.assertEqual(r.returncode, 0, r.stderr)


if __name__ == "__main__":
    unittest.main()
