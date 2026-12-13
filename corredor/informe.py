"""Informe de un período: cuándo y cuánto estuvieron suspendidos los cruces (según TABSA).

Pensado para empresas de transporte y logística: sirve para explicar una demora a un cliente, a la
aseguradora o al área de operaciones. Solo lee los datos guardados; no los toca.

    python -m corredor informe --mes 2026-11          # HTML listo para imprimir o guardar como PDF
    python -m corredor informe --mes 2026-11 --csv    # y además una planilla con cada suspensión

Límites (también figuran en el informe): es un REGISTRO de lo que TABSA publicó, leído cada 30
minutos, así que cada hora puede tener hasta 30 minutos de diferencia. No es un documento oficial.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from html import escape
from pathlib import Path

from . import config, model, storage
from .conditions import _episodes, fmt_duration, is_normal
from .timeutil import fmt_local, local_to_utc, parse_ts, to_local

HUECO = timedelta(minutes=90)   # entre dos lecturas seguidas, más que esto = "sin datos"
ESPERADAS_POR_HORA = 2          # se lee cada 30 minutos

AVISO = ("Este informe es un registro de lo que TABSA publicó en su página, leído cada 30 minutos: "
         "las horas pueden tener hasta 30 minutos de diferencia. No es un documento oficial de TABSA ni de "
         "la autoridad marítima; para una constancia oficial, pedirla a TABSA.")


@dataclass
class Corte:
    """Un período en que un cruce (de una sola ruta) no estuvo normal."""
    cruce: str
    estado: str
    inicio: datetime
    fin: datetime | None      # None = seguía así al terminar el período
    rafaga_max: float | None  # ráfaga máxima medida mientras duró (km/h)

    def duracion(self, hasta: datetime) -> timedelta:
        return (self.fin or hasta) - self.inicio


@dataclass
class Zarpe:
    """Un zarpe programado de Punta Arenas ↔ Porvenir que no salió normal."""
    fecha: str
    hora: str
    origen: str
    destino: str
    estado: str
    causa: str                 # "viento / clima" o "otra causa (anotada a mano)"
    rafaga: float | None       # ráfaga medida a la hora del zarpe (km/h)


@dataclass
class Informe:
    desde: datetime            # UTC, inclusive
    hasta: datetime            # UTC, exclusive (ya recortado a "ahora")
    lecturas: int
    esperadas: int
    huecos: list[tuple[datetime, datetime]]
    datos_desde: datetime | None            # si la recolección empezó después del inicio del período
    cruces: dict[str, list[Corte]]          # nombre del cruce -> cortes (más viejos primero)
    horas_normal: dict[str, float | None]   # nombre del cruce -> % del tiempo observado en servicio normal
    zarpes_programados: int
    zarpes_afectados: list[Zarpe]


def _num(valor) -> float | None:
    try:
        return float(valor)
    except (TypeError, ValueError):
        return None


def periodo_mes(mes: str) -> tuple[datetime, datetime]:
    """'2026-11' -> (primer instante del mes local, primer instante del mes siguiente), en UTC."""
    anio, num = (int(x) for x in mes.split("-"))
    siguiente = date(anio + (num == 12), num % 12 + 1, 1)
    return local_to_utc(f"{anio:04d}-{num:02d}-01", "00:00"), local_to_utc(siguiente.isoformat(), "00:00")


def calcular(desde: datetime, hasta: datetime, now: datetime | None = None) -> Informe:
    now = now or datetime.now(timezone.utc)
    hasta = min(hasta, now)
    estado = [r for r in storage.read_rows(storage.TABSA_STATE)]
    en_periodo = sorted({parse_ts(r["ts_utc"]) for r in estado if desde <= parse_ts(r["ts_utc"]) < hasta})

    huecos = [(a, b) for a, b in zip(en_periodo, en_periodo[1:]) if b - a > HUECO]
    primera = min((parse_ts(r["ts_utc"]) for r in estado), default=None)
    datos_desde = primera if primera and primera > desde else None
    horas = max((hasta - (datos_desde or desde)).total_seconds() / 3600, 0)

    # Cruces con estado propio en TABSA (Primera Angostura, Río Verde).
    tabsa = {cfg["tabsa"]: cfg for cfg in config.ROUTES.values() if cfg.get("tabsa")}
    nombres = {k: cfg["name"] for k, cfg in tabsa.items()}
    cortes: dict[str, list[Corte]] = {}
    normal: dict[str, float | None] = {}
    for key, cfg in tabsa.items():
        clima = model._weather_finder(cfg["places"])
        lista = []
        for ep in sorted(_episodes([r for r in estado if r["crossing"] == key], nombres), key=lambda e: e.start):
            fin = ep.end
            if ep.start >= hasta or (fin and fin <= desde):
                continue
            inicio = max(ep.start, desde)
            fin_rec = min(fin, hasta) if fin else None
            rafagas = [x[0] for x in (clima(t) for t in _puntos(inicio, fin_rec or hasta)) if x]
            lista.append(Corte(cfg["name"], ep.status, inicio, fin_rec, max(rafagas) if rafagas else None))
        cortes[cfg["name"]] = lista
        if len(en_periodo) >= 2:
            observado = (en_periodo[-1] - en_periodo[0]).total_seconds() - sum((b - a).total_seconds() for a, b in huecos)
            parado = sum(min(c.duracion(hasta), hasta - c.inicio).total_seconds() for c in lista)
            normal[cfg["name"]] = max(0.0, 100 * (1 - parado / observado)) if observado > 0 else None
        else:
            normal[cfg["name"]] = None

    programados, afectados = _zarpes(desde, hasta)
    return Informe(desde, hasta, len(en_periodo), int(horas * ESPERADAS_POR_HORA), huecos, datos_desde,
                   cortes, normal, programados, afectados)


def _puntos(a: datetime, b: datetime) -> list[datetime]:
    """Una hora cada 30 minutos entre a y b (siempre incluye a)."""
    out, t = [], a
    while t <= b:
        out.append(t)
        t += timedelta(minutes=30)
    return out


def _zarpes(desde: datetime, hasta: datetime) -> tuple[int, list[Zarpe]]:
    ruta = "punta_arenas_porvenir"
    clima = model._weather_finder(config.ROUTES[ruta]["places"])
    otra_causa = model.non_weather_sailings()
    ultimos: dict[tuple, dict] = {}
    for r in storage.read_rows(storage.TABSA_SAILINGS):
        if model.is_route_sailing(r, ruta) and r["status"]:
            ultimos[(r["date"], r["departure"], model._port(r["origin"]))] = r  # gana la lectura más nueva
    programados, afectados = 0, []
    for (fecha, hora, _), r in sorted(ultimos.items()):
        salida = local_to_utc(fecha, hora)
        if not desde <= salida < hasta:
            continue
        programados += 1
        if is_normal(r["status"]):
            continue
        causa = "otra causa (anotada a mano)" if model.sailing_key(fecha, hora, r["origin"]) in otra_causa \
            else "viento / clima"
        x = clima(salida)
        afectados.append(Zarpe(fecha, hora, r["origin"], r["destination"], r["status"], causa,
                               x[0] if x else None))
    return programados, afectados


# ------------------------------------------------------------------ presentación

def _pct(x: float | None) -> str:
    return "—" if x is None else f"{x:.1f} %".replace(".", ",")


def _susp(n: int) -> str:
    return f"{n} suspensión" if n == 1 else f"{n} suspensiones"


def _raf(x: float | None) -> str:
    return "—" if x is None else f"{x:.0f} km/h"


def _dmy(fecha: str) -> str:
    a, m, d = fecha.split("-")
    return f"{d}/{m}/{a}"


def _fin(c: Corte) -> str:
    return fmt_local(c.fin) if c.fin else "seguía así"


def resumen_texto(inf: Informe) -> str:
    L = [f"INFORME · {fmt_local(inf.desde, '%d/%m/%Y')} al {fmt_local(inf.hasta - timedelta(seconds=1), '%d/%m/%Y')} (UTC-3)",
         f"Lecturas de TABSA: {inf.lecturas} de {inf.esperadas} esperadas"
         + (f" · {len(inf.huecos)} tramos sin datos" if inf.huecos else ""),
         *([f"Los datos de este período empiezan el {fmt_local(inf.datos_desde)}."] if inf.datos_desde else []), ""]
    for nombre, lista in inf.cruces.items():
        total = sum((c.duracion(inf.hasta) for c in lista), timedelta())
        L.append(f"{nombre}: {_susp(len(lista))} · {fmt_duration(total)} sin servicio · "
                 f"normal el {_pct(inf.horas_normal.get(nombre))} del tiempo")
        for c in lista:
            L.append(f"   {fmt_local(c.inicio)} → {_fin(c)} · {fmt_duration(c.duracion(inf.hasta))} · ráfaga máx. {_raf(c.rafaga_max)}")
    L.append(f"Punta Arenas ↔ Porvenir: {len(inf.zarpes_afectados)} de {inf.zarpes_programados} zarpes no salieron normales")
    for z in inf.zarpes_afectados:
        L.append(f"   {_dmy(z.fecha)} {z.hora} {z.origen} → {z.destino} · {z.estado} · {z.causa} · ráfaga {_raf(z.rafaga)}")
    return "\n".join(L)


CSS = """body{font:15px/1.5 system-ui,Segoe UI,Arial,sans-serif;max-width:860px;margin:24px auto;padding:0 16px;color:#0f1d2b}
h1{font-size:1.5rem;margin:.2em 0}h2{font-size:1.15rem;margin:1.6em 0 .4em;border-bottom:2px solid #0b4f79;padding-bottom:3px}
.sub{color:#5b6b7b}table{border-collapse:collapse;width:100%;margin:.4em 0}th,td{border:1px solid #dbe3ea;padding:5px 8px;text-align:left}
th{background:#eef3f7}.kpi{display:flex;gap:12px;flex-wrap:wrap;margin:.6em 0}.kpi div{flex:1 1 150px;border:1px solid #dbe3ea;border-radius:8px;padding:8px 12px}
.kpi b{display:block;font-size:1.4rem}.nota{background:#fff7e0;border:1px solid #e8d28a;border-radius:8px;padding:8px 12px;margin:1em 0;font-size:.9rem}
@media print{body{margin:0}*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}"""


def html(inf: Informe) -> str:
    def tabla(cabecera, filas):
        if not filas:
            return '<p class="sub">Sin registros en el período.</p>'
        th = "".join(f"<th>{escape(c)}</th>" for c in cabecera)
        tr = "".join("<tr>" + "".join(f"<td>{escape(str(c))}</td>" for c in f) + "</tr>" for f in filas)
        return f"<table><tr>{th}</tr>{tr}</table>"

    partes = []
    for nombre, lista in inf.cruces.items():
        total = sum((c.duracion(inf.hasta) for c in lista), timedelta())
        partes.append(
            f"<h2>{escape(nombre)}</h2><div class='kpi'><div><b>{len(lista)}</b>{'suspensión' if len(lista) == 1 else 'suspensiones'}</div>"
            f"<div><b>{escape(fmt_duration(total))}</b>sin servicio</div>"
            f"<div><b>{escape(_pct(inf.horas_normal.get(nombre)))}</b>del tiempo en servicio normal</div></div>"
            + tabla(("Desde", "Hasta", "Duración", "Estado", "Ráfaga máx. medida"),
                    [(fmt_local(c.inicio), _fin(c), fmt_duration(c.duracion(inf.hasta)), c.estado, _raf(c.rafaga_max))
                     for c in lista]))
    partes.append(
        f"<h2>Punta Arenas ↔ Porvenir</h2><div class='kpi'><div><b>{len(inf.zarpes_afectados)} de {inf.zarpes_programados}</b>"
        f"zarpes no salieron normales</div></div>"
        + tabla(("Fecha", "Hora de zarpe", "Ruta", "Estado", "Causa", "Ráfaga medida"),
                [(_dmy(z.fecha), z.hora, f"{z.origen} → {z.destino}", z.estado, z.causa, _raf(z.rafaga))
                 for z in inf.zarpes_afectados]))
    huecos = "".join(f"<li>{escape(fmt_local(a))} a {escape(fmt_local(b))}</li>" for a, b in inf.huecos)
    desde_datos = (f"<p>Los datos de este período empiezan el <b>{escape(fmt_local(inf.datos_desde))}</b>: antes no se registraba.</p>"
                   if inf.datos_desde else "")
    sin_datos = desde_datos + (f"<p>Tramos sin lecturas (el estado en ese lapso se desconoce):</p><ul>{huecos}</ul>" if huecos else "")
    titulo = f"{fmt_local(inf.desde, '%d/%m/%Y')} al {fmt_local(inf.hasta - timedelta(seconds=1), '%d/%m/%Y')}"
    generado = fmt_local(datetime.now(timezone.utc), "%d/%m/%Y %H:%M")
    return (f"<!doctype html><html lang='es'><head><meta charset='utf-8'><meta name='viewport' content='width=device-width,initial-scale=1'>"
            f"<title>Informe de cruces · {escape(titulo)}</title><style>{CSS}</style></head><body>"
            f"<h1>Informe de cruces del Estrecho</h1><p class='sub'>{escape(titulo)} · horas locales (UTC-3) · generado el {escape(generado)}<br>"
            f"Corredor Austral</p>"
            f"<p>Lecturas de TABSA en el período: <b>{inf.lecturas}</b> de {inf.esperadas} esperadas.</p>{sin_datos}"
            f"{''.join(partes)}<p class='nota'>{escape(AVISO)}</p></body></html>")


def csv_filas(inf: Informe) -> list[list[str]]:
    filas = [["tipo", "cruce", "inicio_local", "fin_local", "duracion_min", "estado", "causa", "rafaga_km_h"]]
    for lista in inf.cruces.values():
        for c in lista:
            filas.append(["suspension", c.cruce, fmt_local(c.inicio, "%Y-%m-%d %H:%M"),
                          fmt_local(c.fin, "%Y-%m-%d %H:%M") if c.fin else "",
                          f"{c.duracion(inf.hasta).total_seconds() / 60:.0f}", c.estado, "",
                          "" if c.rafaga_max is None else f"{c.rafaga_max:.0f}"])
    for z in inf.zarpes_afectados:
        filas.append(["zarpe", f"{z.origen} -> {z.destino}", f"{z.fecha} {z.hora}", "", "", z.estado, z.causa,
                      "" if z.rafaga is None else f"{z.rafaga:.0f}"])
    return filas


def guardar(inf: Informe, salida: Path, con_csv: bool = False) -> list[Path]:
    salida.write_text(html(inf), encoding="utf-8")
    hechos = [salida]
    if con_csv:
        csv_path = salida.with_suffix(".csv")
        with csv_path.open("w", newline="", encoding="utf-8-sig") as f:   # utf-8-sig: Excel lo abre bien
            csv.writer(f).writerows(csv_filas(inf))
        hechos.append(csv_path)
    return hechos


def mes_por_defecto(now: datetime | None = None) -> str:
    """El mes en curso (hora local)."""
    return to_local(now or datetime.now(timezone.utc)).strftime("%Y-%m")
