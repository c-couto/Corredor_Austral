"""Calcula el "fetch" (km de mar abierto que recorre el viento) hacia el punto medio de un cruce.

Se usa para ESTIMAR el oleaje local con el viento (modelo en sombra, `corredor/sombra.py`): el modelo de
oleaje de Open-Meteo no cubre el interior del Estrecho, así que no hay ola medida en Punta Arenas ni Porvenir.

Cómo: baja la costa de OpenStreetMap (natural=coastline, gratis, crédito OpenStreetMap), tira rayos desde el
punto en 72 direcciones (cada 5°) y mide hasta dónde llega cada uno antes de tocar tierra (tope 150 km). Para
cada dirección de donde viene el viento, el fetch es el promedio de los rayos de ±11° alrededor.

    python scripts/calcular_fetch.py                 # baja la costa de internet (≈38 MB, unos segundos)
    python scripts/calcular_fetch.py costa.json      # usa una copia ya bajada

El resultado se pega en FETCH_KM de corredor/sombra.py. No toca los datos del proyecto.
"""

from __future__ import annotations

import json
import math
import sys
import urllib.parse
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from corredor import config  # noqa: E402

BBOX = (-54.3, -72.8, -52.3, -69.0)      # sur, oeste, norte, este
TOPE_KM = 150.0
PASO_GRADOS = 5
SECTORES = 16                              # N, NNE, NE ... (cada 22,5°)
RUMBO_PUNTO = ((-53.3046949, -70.4347761), (-53.1211734, -70.8667496))   # eje Porvenir → Punta Arenas


def bajar_costa() -> dict:
    q = f'[out:json][timeout:120];way["natural"="coastline"]({",".join(map(str, BBOX))});out geom;'
    req = urllib.request.Request("https://overpass-api.de/api/interpreter",
                                 data=urllib.parse.urlencode({"data": q}).encode(),
                                 headers={"User-Agent": config.USER_AGENT})
    with urllib.request.urlopen(req, timeout=170) as r:
        return json.load(r)


def segmentos(costa: dict, lat0: float, lon0: float) -> list[tuple[float, float, float, float]]:
    """Segmentos de costa en km (x = este, y = norte) respecto del punto de partida."""
    kx = 111.32 * math.cos(math.radians(lat0))
    ky = 110.57
    out = []
    for vía in costa["elements"]:
        g = vía.get("geometry") or []
        pts = [((p["lon"] - lon0) * kx, (p["lat"] - lat0) * ky) for p in g]
        out += [(a[0], a[1], b[0], b[1]) for a, b in zip(pts, pts[1:])]
    return out


def rayo_km(segs, rumbo_deg: float) -> float:
    """Distancia (km) hasta la primera costa en esa dirección (0° = norte), tope TOPE_KM."""
    dx, dy = math.sin(math.radians(rumbo_deg)), math.cos(math.radians(rumbo_deg))
    mejor = TOPE_KM
    for x1, y1, x2, y2 in segs:
        ex, ey = x2 - x1, y2 - y1
        den = dx * ey - dy * ex
        if abs(den) < 1e-12:
            continue
        t = (x1 * ey - y1 * ex) / den          # distancia a lo largo del rayo
        u = (x1 * dy - y1 * dx) / den          # posición dentro del segmento (0..1)
        if 0 < t < mejor and 0 <= u <= 1:
            mejor = t
    return mejor


def main(argv: list[str]) -> int:
    costa = json.loads(Path(argv[1]).read_bytes()) if len(argv) > 1 else bajar_costa()
    (la1, lo1), (la2, lo2) = RUMBO_PUNTO
    lat0, lon0 = (la1 + la2) / 2, (lo1 + lo2) / 2
    print(f"Punto medio del cruce: {lat0:.4f}, {lon0:.4f}")
    segs = segmentos(costa, lat0, lon0)
    cerca = [s for s in segs if min(abs(s[0]), abs(s[2])) < TOPE_KM + 5 or min(abs(s[1]), abs(s[3])) < TOPE_KM + 5]
    print(f"{len(segs)} segmentos de costa")
    rayos = {a: rayo_km(cerca, a) for a in range(0, 360, PASO_GRADOS)}
    nombres = ["N", "NNE", "NE", "ENE", "E", "ESE", "SE", "SSE", "S", "SSO", "SO", "OSO", "O", "ONO", "NO", "NNO"]
    print("FETCH_KM = {")
    for i in range(SECTORES):
        centro = i * 360 / SECTORES
        grupo = [rayos[a] for a in rayos if abs((a - centro + 180) % 360 - 180) <= 11.3]
        print(f"    {centro:5.1f}: {sum(grupo) / len(grupo):5.1f},   # {nombres[i]}")
    print("}")
    if sum(1 for v in rayos.values() if v < 0.5) > 10:
        print("OJO: muchos rayos tocan tierra a menos de 500 m: el punto puede estar sobre la costa.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
