"""App instalable (PWA): manifiesto, ícono y service worker, sin dependencias.

Con esto la web se puede "instalar" en el celular (Agregar a inicio) y, si no hay señal,
muestra la última versión que se cargó, avisando que puede estar vieja. Todo con rutas
relativas, para que funcione en una subcarpeta (GitHub Pages: /Corredor_Austral/).
"""

from __future__ import annotations

import json
import math
import struct
import zlib
from pathlib import Path

NOMBRE = "Corredor Austral"
COLOR_FONDO = "#07121c"
VERSION_CACHE = "corredor-v2"   # subirla si cambia qué archivos se guardan

ARCHIVOS = ("manifest.webmanifest", "sw.js", "icon-192.png", "icon-512.png", "apple-touch-icon.png")


def manifest() -> dict:
    return {
        "name": f"{NOMBRE} · el semáforo del Estrecho",
        "short_name": NOMBRE,
        "description": "Estado de los cruces del Estrecho de Magallanes y probabilidad de suspensión por viento.",
        "lang": "es",
        "start_url": "./",
        "scope": "./",
        "display": "standalone",
        "background_color": COLOR_FONDO,
        "theme_color": COLOR_FONDO,
        "icons": [
            {"src": "icon-192.png", "sizes": "192x192", "type": "image/png", "purpose": "any maskable"},
            {"src": "icon-512.png", "sizes": "512x512", "type": "image/png", "purpose": "any maskable"},
        ],
    }


def service_worker() -> str:
    """Primero la red, saltando la copia del navegador (datos frescos, con 5 s de paciencia); sin red, la última copia guardada."""
    return f"""// Generado por corredor/pwa.py
const CACHE = '{VERSION_CACHE}';
const BASE = ['./', 'index.html', 'manifest.webmanifest', 'icon-192.png'];
self.addEventListener('install', e => {{
  e.waitUntil(caches.open(CACHE).then(c => c.addAll(BASE)).then(() => self.skipWaiting()));
}});
self.addEventListener('activate', e => {{
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== CACHE).map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
}});
self.addEventListener('fetch', e => {{
  const req = e.request, url = new URL(req.url);
  if (req.method !== 'GET' || url.origin !== location.origin) return;
  if (url.pathname.includes('/en-vivo/')) return;   // la pantalla En vivo va siempre por la red
  e.respondWith((async () => {{
    const cache = await caches.open(CACHE);
    try {{
      const r = await Promise.race([fetch(req, {{cache: 'no-cache'}}), new Promise((_, no) => setTimeout(no, 5000))]);
      if (r && r.ok) cache.put(req, r.clone());
      return r;
    }} catch (err) {{
      const guardado = await cache.match(req, {{ignoreSearch: true}});
      if (guardado) return guardado;
      if (req.mode === 'navigate') return (await cache.match('index.html')) || (await cache.match('./'));
      throw err;
    }}
  }})());
}});
"""


def icono_png(n: int) -> bytes:
    """Ícono cuadrado n×n: fondo azul/violeta oscuro y un semáforo verde con brillo.

    Todo lo importante queda dentro del 60 % central (zona segura de los íconos "maskable").
    """
    c = (n - 1) / 2
    filas = []
    for y in range(n):
        fila = bytearray([0])
        for x in range(n):
            t = (x + y) / (2 * n)
            r, g, b = 6 + 20 * t, 24 + 2 * t * 10, 43 + 45 * t          # degradé #06182b → #1a1458
            d = math.hypot(x - c, y - c) / n                              # distancia al centro (0–0.7)
            glow = max(0.0, 1 - d / 0.38) ** 2 * 0.55                     # brillo verde alrededor
            r, g, b = r + (61 - r) * glow * .5, g + (220 - g) * glow * .5, b + (151 - b) * glow * .5
            borde = abs(d - 0.215)                                        # anillo
            a = max(0.0, min(1.0, (0.034 - borde) * n / 2 + 0.5))
            centro = max(0.0, min(1.0, (0.105 - d) * n / 2 + 0.5))        # punto central
            k = max(a, centro)
            r, g, b = r + (61 - r) * k, g + (220 - g) * k, b + (151 - b) * k
            fila += bytes((int(r), int(g), int(b)))
        filas.append(bytes(fila))
    crudo = b"".join(filas)

    def trozo(tipo: bytes, datos: bytes) -> bytes:
        cuerpo = tipo + datos
        return struct.pack(">I", len(datos)) + cuerpo + struct.pack(">I", zlib.crc32(cuerpo) & 0xFFFFFFFF)

    return (b"\x89PNG\r\n\x1a\n" + trozo(b"IHDR", struct.pack(">IIBBBBB", n, n, 8, 2, 0, 0, 0))
            + trozo(b"IDAT", zlib.compress(crudo, 9)) + trozo(b"IEND", b""))


def escribir(carpeta: Path) -> None:
    carpeta.mkdir(parents=True, exist_ok=True)
    (carpeta / "manifest.webmanifest").write_text(json.dumps(manifest(), ensure_ascii=False, indent=2),
                                                  encoding="utf-8", newline="\n")
    (carpeta / "sw.js").write_text(service_worker(), encoding="utf-8", newline="\n")
    for nombre, n in (("icon-192.png", 192), ("icon-512.png", 512), ("apple-touch-icon.png", 180)):
        (carpeta / nombre).write_bytes(icono_png(n))
