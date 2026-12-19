"""Genera la web estática: un solo index.html, sin librerías externas.

"El semáforo del Estrecho":
  - Encabezado: bandera de Tierra del Fuego, reloj en vivo de la región (UTC-3) y clima actual.
  - Por cruce: estado oficial, veredicto en palabras ("Se espera cruce normal"...), probabilidad
    de suspensión, gráfico de ráfagas (24 h medidas + 48 h pronosticadas) sobre zonas de color,
    y en qué horario podría suspenderse.
  - Planificador "¿A qué hora salgo?", próximas salidas a Porvenir, historial, cómo se calcula,
    y espacios comerciales (Plan Flota, "Dónde esperar").

Pensada para el celular y para señal mala en ruta: un archivo de pocos KB.
"""

from __future__ import annotations

import json
import math
import re
import urllib.parse
from datetime import datetime, timedelta, timezone
from html import escape
from pathlib import Path

from . import __version__, config, model, pwa, resultados
from . import guia, resumen_hoy
from .conditions import (RouteStatus, Snapshot, avisos_zarpe_anterior, closure_windows, prob_mostrada, nota_viento_ahora, describe_weather, fmt_duration,
                         gust_threshold, is_normal, pct, snapshot, verdict)
from .mensaje import tarjeta_jpg, whatsapp_text
from .timeutil import fmt_local, format_ts, to_local

WEEKDAYS = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")
WEEKDAYS_LONG = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MONTHS = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
          "octubre", "noviembre", "diciembre")
CARDINALS = ("N", "NE", "E", "SE", "S", "SO", "O", "NO")
STRIP_PLACES = ("punta_arenas", "porvenir", "rio_grande", "ushuaia")  # clima en el encabezado


def _n(value: float | None, unit: str = "") -> str:
    return "–" if value is None else f"{value:.0f}{unit}"


def _cardinal(deg: float | None) -> str:
    return "" if deg is None else CARDINALS[round(deg / 45) % 8]


def _lvl(p: float | None) -> str:
    return model.level_for_prob(p) or "nd"


def _day_label(dt: datetime, now: datetime) -> str:
    d, today = to_local(dt).date(), to_local(now).date()
    if d == today:
        return "hoy"
    if d == today + timedelta(days=1):
        return "mañana"
    if d == today - timedelta(days=1):
        return "ayer"
    if d < today:   # "martes" a secas se lee como si fuera de esta semana (o de hoy)
        return f"{WEEKDAYS_LONG[d.weekday()]} {d.day:02d}/{d.month:02d}"
    return WEEKDAYS_LONG[d.weekday()]


# ------------------------------------------------------------------ bandera

def _star(cx: float, cy: float, r: float) -> str:
    pts = []
    for i in range(10):
        a = -math.pi / 2 + i * math.pi / 5
        rr = r if i % 2 == 0 else r * 0.4
        pts.append(f"{cx + rr * math.cos(a):.0f},{cy + rr * math.sin(a):.0f}")
    return f'<polygon points="{" ".join(pts)}"/>'


# Bandera de la Provincia de Tierra del Fuego (dibujo simplificado en SVG: liviano y nítido).
FLAG_TDF = (
    '<svg class="flag" viewBox="0 0 960 640" role="img" aria-label="Bandera de Tierra del Fuego">'
    '<rect width="960" height="640" fill="#fff"/>'
    '<path fill="#1e85de" d="M190 0H960V640L890 450 540 352 562 265 428 285Z"/>'
    '<path fill="#fd9a2f" d="M0 0 188 90 397 298 285 372H523L845 517 960 640H0Z"/>'
    '<g fill="#fff">' + "".join(_star(*s) for s in (
        (680, 68, 34), (838, 86, 34), (642, 212, 34), (826, 191, 18), (845, 393, 34))) + "</g></svg>"
)


# ------------------------------------------------------------------ encabezado

def _hero(snap: Snapshot, compacto: bool = False) -> str:
    local = to_local(snap.now)
    date = f"{WEEKDAYS_LONG[local.weekday()]} {local.day} de {MONTHS[local.month - 1]}"
    pd = snap.current_weather.get("punta_delgada")
    pa = snap.route("primera_angostura")
    if pd and pa and pa.gust_kmh is not None:
        # Viento y ráfagas del encabezado = los de la tarjeta de Primera Angostura (un solo número).
        pd = {**pd, "wind_kmh": pa.wind_kmh, "gust_kmh": pa.gust_kmh,
              "wind_dir_deg": pa.wind_dir_deg if pa.wind_dir_deg is not None else pd.get("wind_dir_deg")}
    icon, text = describe_weather(pd)
    main = ""
    if pd:
        main = f"""<div class="wx-main">
      <span class="wx-ico" aria-hidden="true">{icon}</span>
      <div><b>{_n(pd.get("temp_c"))}°</b><span>{escape(text)}</span></div></div>"""
    chips = []
    for key in (() if compacto else STRIP_PLACES):   # en las páginas internas, sin la fila de ciudades (ya está en la portada)
        w = snap.current_weather.get(key)
        if not w:
            continue
        ico, txt = describe_weather(w)
        chips.append(f'<li title="{escape(txt)}"><span>{escape(config.PLACE_NAMES[key])}</span>'
                     f'<b>{ico} {_n(w.get("temp_c"))}°</b><small>viento {_n(w.get("wind_kmh"))} km/h</small></li>')
    ago = (f'Datos de hace <span data-ago="{format_ts(snap.latest)}">'
           f'{max(0, round((snap.now - snap.latest).total_seconds() / 60))} min</span> · se actualizan cada 30 min'
           if snap.latest else "Sin datos todavía")
    return f"""
<header class="hero{" compacto" if compacto else ""}"><div class="in">
  <div class="brand">{FLAG_TDF}<div><h1>Corredor Austral <span class="beta">BETA</span></h1>
    <p class="tag">El semáforo del Estrecho de Magallanes</p></div></div>
  <div class="now">
    <div class="clock"><b><span id="clk">{local:%H:%M}</span><small id="clk-s">{local:%S}</small></b>
      <span class="date" id="clk-date">{date}</span><small>Tierra del Fuego y Magallanes · UTC-3</small></div>
    {main}
  </div>
  {f'<ul class="wx-strip">{"".join(chips)}</ul>' if chips else ""}
  <p class="upd">{ago}</p>
</div></header>"""


# ------------------------------------------------------------------ cruce

def _gauge(st: RouteStatus, p=None, proximo: bool = False) -> str:
    """Reloj de probabilidad. Con `proximo` (cruce con horario) el número es el del próximo zarpe."""
    p = st.p_now if p is None and not proximo else p
    de_quien = " del próximo zarpe" if proximo else ""
    leyenda = "prob. de<br>suspensión"   # la misma palabra en todos los cruces
    deg = 0 if p is None else round(p * 360)
    return (f'<div class="gauge g-{_lvl(p)}" style="--deg:{deg}deg" role="img" '
            f'aria-label="Probabilidad de suspensión{de_quien} {pct(p)}">'
            f'<div class="gauge-in"><b>{"–" if p is None else round(p * 100)}<small>%</small></b>'
            f'<span>{leyenda}</span></div></div>')


def _gauge_de(snap: Snapshot, st: RouteStatus) -> str:
    """Punta Arenas–Porvenir: el número grande es el del PRÓXIMO ZARPE (el mismo que dice TABSA arriba),
    no el del momento: así el reloj y el estado oficial hablan del mismo zarpe."""
    p, proximo = prob_mostrada(snap, st)
    return _gauge(st, p, proximo=proximo)


def _official(snap: Snapshot, st: RouteStatus) -> str:
    status, text = snap.official_for(st)
    if config.ROUTES[st.key].get("scheduled") and status:
        nxt = snap.next_sailing()
        text = f"TABSA · próx. zarpe {nxt.departure}: {status}" if nxt else text
    cls = "nd" if status is None else ("ok" if is_normal(status) else "bad")
    return f'<span class="off off-{cls}"><i></i>{escape(text)}</span>'


def _medido(snap: Snapshot) -> str:
    """Aclara de dónde salen los números de la tarjeta: lo medido, no el pronóstico."""
    if not snap.latest:
        return ""
    return (f'<p class="muted small medido">Medido hace <span data-ago="{format_ts(snap.latest)}">'
            f'{fmt_duration(snap.now - snap.latest)}</span> (los mismos valores del encabezado). '
            'El gráfico de abajo mezcla lo medido con el pronóstico.</p>')


def _wind(st: RouteStatus) -> str:
    arrow = ""
    if st.wind_dir_deg is not None:  # la flecha apunta hacia donde VA el viento
        arrow = (f'<svg class="arrow" viewBox="0 0 24 24" style="transform:rotate({(st.wind_dir_deg + 180) % 360:.0f}deg)" '
                 f'aria-hidden="true"><path d="M12 3l5 9h-3.5v9h-3v-9H7z"/></svg>')
    wave = (f'<div><dt>Oleaje</dt><dd>{st.wave_m:.1f}<small> m</small></dd></div>' if st.wave_m is not None else "")
    return f"""<dl class="stats">
      <div><dt>Ráfagas</dt><dd>{_n(st.gust_kmh)}<small> km/h</small></dd></div>
      <div><dt>Viento</dt><dd>{_n(st.wind_kmh)}<small> km/h</small></dd></div>
      <div><dt>Desde</dt><dd>{arrow}<small>{_cardinal(st.wind_dir_deg)}</small></dd></div>
      {wave}</dl>"""


def _chart(snap: Snapshot, st: RouteStatus, leyenda: bool = True) -> str:
    """Barras de ráfagas por hora: últimas 24 h (medidas) + próximas 48 h (pronóstico),
    sobre zonas de color según la probabilidad de suspensión que implica cada ráfaga."""
    now = snap.now
    start, span = now - timedelta(hours=24), timedelta(hours=72)
    past: dict[datetime, float] = {}
    for dt, g in st.history:
        hour = dt.replace(minute=0, second=0, microsecond=0)
        if hour >= start:
            past[hour] = max(past.get(hour, 0.0), g)
    future = [h for h in st.hours if h.t >= now.replace(minute=0, second=0, microsecond=0) and h.t < start + span]
    if not past and not future:
        return '<p class="muted small">Todavía no hay datos para el gráfico.</p>'

    limits = sorted(config.RISK_LEVELS)  # [(0.2, "medio"), (0.5, "alto")]
    thr = [gust_threshold(st.model, p, st.wind_dir_deg) for p, _ in limits]
    gusts = list(past.values()) + [h.gust for h in future if h.gust is not None]
    top = max([100.0, max(gusts) * 1.15] + [t * 1.25 for t in thr if t])
    top = math.ceil(top / 20) * 20

    W, H, L, R, T, B = 360, 180, 30, 6, 18, 34
    pw, ph = W - L - R, H - T - B
    slot = pw / 72

    def x(t: datetime) -> float:
        return L + (t - start).total_seconds() / span.total_seconds() * pw

    def y(g: float) -> float:
        return T + ph - min(g, top) / top * ph

    parts = []
    # Sin fondos de color: el color ya está en cada barra. Solo las dos líneas de umbral.
    for t, (_, name) in zip(thr, limits):
        if t and t < top:
            parts.append(f'<line class="thl t-{name}" x1="{L}" x2="{W - R}" y1="{y(t):.1f}" y2="{y(t):.1f}"/>'
                         f'<text class="ax ax-{name}" x="{L - 4}" y="{y(t) + 3:.1f}" text-anchor="end">{t:.0f}</text>')
    parts.append(f'<text class="ax" x="{L - 4}" y="{y(0) + 3:.1f}" text-anchor="end">0</text>'
                 f'<text class="ax" x="{L - 4}" y="{y(top) + 3:.1f}" text-anchor="end">{top:.0f}</text>')
    # Períodos en que TABSA tuvo el cruce suspendido: franja de fondo, sin texto encima
    # (se explica en la leyenda; con dos suspensiones cerca los textos se pisaban).
    had_closure = False
    for e in snap.episodes:
        if e.name != st.name:
            continue
        s, f = max(e.start, start), min(e.end or now, start + span)
        if f > s:
            had_closure = True
            parts.append(f'<rect class="susp" x="{x(s):.1f}" y="{T}" width="{max(2, x(f) - x(s)):.1f}" height="{ph}">'
                         f'<title>TABSA: {escape(e.status.lower())} {fmt_local(e.start, "%H:%M")}–'
                         f'{fmt_local(e.end, "%H:%M") if e.end else "sigue"}</title></rect>')
    # Barras: medidas (sólidas) y pronóstico (más claras).
    bw = slot * 0.72
    for hour, g in sorted(past.items()):
        p = st.model.predict(g, g * 0.6, st.wind_dir_deg)
        parts.append(f'<rect class="bar l-{_lvl(p)}" x="{x(hour) + (slot - bw) / 2:.1f}" y="{y(g):.1f}" '
                     f'width="{bw:.1f}" height="{y(0) - y(g):.1f}" rx="1">'
                     f'<title>{fmt_local(hour, "%d/%m %H:%M")} · medido {g:.0f} km/h</title></rect>')
    for h in future:
        if h.gust is None:
            continue
        parts.append(f'<rect class="bar fc l-{_lvl(h.p)}" x="{x(h.t) + (slot - bw) / 2:.1f}" y="{y(h.gust):.1f}" '
                     f'width="{bw:.1f}" height="{y(0) - y(h.gust):.1f}" rx="1">'
                     f'<title>{fmt_local(h.t, "%d/%m %H:%M")} · pronóstico {h.gust:.0f} km/h · '
                     f'prob. de suspensión {pct(h.p)}</title></rect>')
    # Eje de tiempo (hora local). Solo cambia lo que se ESCRIBE debajo del gráfico, no los datos:
    #   fila 1: hora cada 6 h (6 h, 12 h, 18 h); a medianoche, una línea que separa los días.
    #   fila 2: el día con su fecha ("Mié 25"), centrado en la parte visible de ese día.
    t0, t1 = to_local(start), to_local(start + span)
    t = t0.replace(minute=0, second=0, microsecond=0) + timedelta(hours=1)
    while t < t1:
        if t.hour % 6 == 0:
            if t.hour == 0:
                parts.append(f'<line class="daysep" x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{T}" y2="{H - 4}"/>')
            else:
                parts.append(f'<line class="tick" x1="{x(t):.1f}" x2="{x(t):.1f}" y1="{T + ph}" y2="{T + ph + 4}"/>'
                             f'<text class="ax" x="{x(t):.1f}" y="{T + ph + 13}" '
                             f'text-anchor="middle">{t.hour} h</text>')
        t += timedelta(hours=1)
    day = t0.replace(hour=0, minute=0, second=0, microsecond=0)
    while day < t1:
        a, b = max(day, t0), min(day + timedelta(days=1), t1)
        if b - a >= timedelta(hours=6):  # un pedacito de día no lleva nombre (no entra)
            parts.append(f'<text class="ax ax-day" x="{(x(a) + x(b)) / 2:.1f}" y="{H - 4}" '
                         f'text-anchor="middle">{WEEKDAYS[day.weekday()]} {day.day}</text>')
        day += timedelta(days=1)
    parts.append(f'<line class="nowl" x1="{x(now):.1f}" x2="{x(now):.1f}" y1="{T - 6}" y2="{T + ph}"/>'
                 f'<text class="ax now-t" x="{x(now):.1f}" y="{T - 8}" text-anchor="middle">ahora</text>')
    parts.append(f'<text class="ax" x="{L + 2}" y="{T - 8}">km/h</text>')
    label = (f"Ráfagas de {st.name}: últimas 24 horas medidas y próximas 48 horas pronosticadas, "
             f"en kilómetros por hora")
    return f"""<figure class="chartbox">
    <svg class="chart" viewBox="0 0 {W} {H}" role="img" aria-label="{escape(label)}">{"".join(parts)}</svg>
    {_leyenda(had_closure) if leyenda else ""}</figure>"""


def _leyenda(con_cierre: bool = False) -> str:
    """Referencias del gráfico, en palabras simples y en tres renglones: qué es cada barra (llena = ya pasó, contorno = por
    venir), qué significa su color (riesgo de que TABSA suspenda) y qué son las líneas punteadas. Las dos formas de las barras
    NO usan verde para distinguirse (el verde ya es "riesgo bajo"). Con varios gráficos juntos se muestra una sola vez."""
    medio, alto = (round(lim * 100) for lim, _ in sorted(config.RISK_LEVELS))
    franja = ('<p><span><i class="lg lg-susp"></i>Franja de fondo: Suspendido (TABSA)</span></p>' if con_cierre else "")
    return f"""<figcaption class="legend">
      <p><b>Cada barra es la ráfaga de viento de una hora (km/h):</b>
        <span><i class="lg lg-past"></i>llena = ya pasó (medida)</span>
        <span><i class="lg lg-fc"></i>solo contorno = por venir (pronóstico)</span></p>
      <p><b>El color dice el riesgo de que TABSA suspenda el cruce:</b>
        <span><i class="dot d-bajo"></i>verde: bajo (menos de {medio} %)</span>
        <span><i class="dot d-medio"></i>amarillo: puede suspenderse ({medio} a {alto} %)</span>
        <span><i class="dot d-alto"></i>rojo: suspensión probable (más de {alto} %)</span></p>
      <p><span><i class="lg lg-linea"></i>Líneas punteadas: la ráfaga desde la que la barra cambia de color</span></p>
      {franja}
    </figcaption>"""


def _windows(snap: Snapshot, st: RouteStatus) -> str:
    if not st.hours:
        return ""
    wins = closure_windows(st, "medio", 48)
    if not wins:
        return ""   # sin riesgo no hay nada que listar: ya lo dice el panel de arriba
    items = []
    for first, last, worst in wins[:3]:
        end = last.t + timedelta(hours=1)
        what = "Probable suspensión" if worst == "alto" else "Puede suspenderse"
        d1, d2 = _day_label(first.t, snap.now), _day_label(end, snap.now)
        if to_local(end).hour == 0 and to_local(end).minute == 0 and d1 != d2:  # termina a medianoche
            span_txt = f'{d1} {fmt_local(first.t, "%H:%M")}–24:00'
        elif d1 == d2:
            span_txt = f'{d1} {fmt_local(first.t, "%H:%M")}–{fmt_local(end, "%H:%M")}'
        else:
            span_txt = f'{d1} {fmt_local(first.t, "%H:%M")} → {d2} {fmt_local(end, "%H:%M")}'
        items.append(f'<li class="w-{worst}"><b>{what}</b> {span_txt}</li>')
    return f'<ul class="wins" aria-label="Horarios con posible suspensión">{"".join(items)}</ul>'


def _closed_phrase(snap: Snapshot, st: RouteStatus, status: str) -> str:
    """Una sola frase (HTML) cuando TABSA informa el cruce no normal: qué pasa y desde cuándo."""
    word = escape(status.strip().lower())
    if config.ROUTES[st.key].get("scheduled"):
        nxt = snap.next_sailing()
        if nxt:
            return (f"TABSA: zarpe de las {escape(nxt.departure)} {word} "
                    f"<small>({escape(nxt.origin)} → {escape(nxt.destination)})</small>")
        return f"TABSA: {word}"
    tabsa = config.ROUTES[st.key].get("tabsa")
    ep = next((e for e in snap.episodes if e.subject == tabsa and e.end is None), None)
    if not ep:
        return f"TABSA: {word}"
    since = fmt_local(ep.start, "%H:%M")
    day = "" if _day_label(ep.start, snap.now) == "hoy" else f"{_day_label(ep.start, snap.now)} "
    return (f'TABSA: {word} desde {day}las {since} '
            f'<small>(hace <span data-ago="{format_ts(ep.start)}">{fmt_duration(snap.now - ep.start)}</span>)</small>')


def _estado_cruce(snap: Snapshot, st: RouteStatus, consejo: str) -> tuple[str, str, str]:
    """(nivel, palabra grande, detalle) de un cruce. Única fuente del panel "Hoy" y del semáforo incrustable."""
    lvl, _ = verdict(snap, st)
    status, _ = snap.official_for(st)
    if status and is_normal(status) is False:
        return lvl, status.capitalize(), "Según TABSA · " + consejo
    # La palabra grande tiene que coincidir con el color: "Normal" solo si el riesgo es bajo.
    # Si TABSA dice normal pero nosotros vemos riesgo, se dice el riesgo y TABSA va en el detalle.
    riesgo = {"bajo": "Sin riesgo", "medio": "Puede suspenderse", "alto": "Probable suspensión"}
    estado = "Normal" if status and lvl in ("bajo", "nd") else riesgo.get(lvl, "Sin datos")
    if status and lvl in ("medio", "alto"):
        consejo = "TABSA: normal · " + consejo
    return lvl, estado, consejo


def _vistazo(snap: Snapshot, solo: str | None = None) -> str:
    """"Hoy": los tres cruces de un vistazo, arriba de todo. Cada uno dice cómo está (color y palabra) y
    qué conviene hacer (cuándo cruzar); el porcentaje y el detalle van en su tarjeta, no acá. Lleva a su tarjeta."""
    consejos = {i.key: i.consejo for i in resumen_hoy.items(snap)}
    datos = []
    for st in (r for r in snap.routes if solo in (None, r.key)):
        datos.append((st, *_estado_cruce(snap, st, consejos.get(st.key, ""))))
    # Si los tres cruces dicen exactamente lo mismo, se dice una sola vez, arriba, y no tres veces iguales.
    comun = datos[0][3] if len(datos) > 1 and len({d[3] for d in datos}) == 1 else ""
    items = []
    for st, lvl, estado, detalle in datos:
        chico = "" if comun else f'<small>{escape(detalle)}</small>'
        items.append(f'<a class="v-{lvl}" href="#cruce-{st.key}"><i></i><span><b>{escape(st.name)}</b>'
                     f'<em>{escape(estado)}</em>{chico}</span></a>')
    nota = f'<p class="hoy-comun">{escape(comun)}</p>' if comun else ""
    return (f'<section class="hoy" id="hoy"><h2>Hoy, {escape(resumen_hoy.titulo_dia(snap))}</h2>{nota}'
            f'<nav class="vistazo{" uno" if solo else ""}" aria-label="Estado de los cruces de un vistazo">' + "".join(items) + "</nav></section>")


def _route_card(snap: Snapshot, st: RouteStatus, enlace: bool = False, leyenda: bool = True) -> str:
    lvl, phrase = verdict(snap, st)
    status, _ = snap.official_for(st)
    closed = bool(status) and is_normal(status) is False
    # Con el cruce ya suspendido por TABSA no se repite la palabra ni se muestra "probabilidad de
    # suspensión": se dice desde cuándo, y el gráfico y las ventanas muestran cuándo baja el viento.
    line = _closed_phrase(snap, st, status) if closed else escape(phrase)
    veredicto = "" if lvl == "bajo" and not closed else f'<p class="verdict v-{lvl}"><i></i><span>{line}</span></p>'
    mas = (f'<a class="ver-mas" href="{RUTA_SLUG[st.key]}/">Ver el cruce completo →</a>' if enlace else "")
    ahora = nota_viento_ahora(snap, st)
    nota = f'<p class="muted small nota-ahora">{escape(ahora)}</p>' if ahora else ""
    return f"""
<article class="card route lvl-{lvl}" id="cruce-{st.key}">
  <header>
    <div><h2>{escape(st.name)}</h2><p class="muted small">{escape(st.detail)}</p>{"" if closed else _official(snap, st)}</div>
    {"" if closed else _gauge_de(snap, st)}
  </header>
  {veredicto}
  {nota}
  {_aviso_zarpe(snap, st)}
  {_wind(st)}
  {_chart(snap, st, leyenda)}
  {_windows(snap, st)}
  {mas}
</article>"""


def _aviso_zarpe(snap: Snapshot, st: RouteStatus) -> str:
    """"Se cayó el zarpe anterior: confirmá el siguiente". Un hecho de TABSA; no toca la probabilidad."""
    if st.key != "punta_arenas_porvenir":
        return ""
    out = []
    for a in avisos_zarpe_anterior(snap):
        antes, despues = a.anterior, a.siguiente
        dia = "" if despues["date"] == to_local(snap.now).strftime("%Y-%m-%d") else \
            f' del {despues["date"][8:10]}/{despues["date"][5:7]}'
        out.append(
            f'<div class="alert" role="status">⚠️ El zarpe de las <b>{escape(antes["departure"])}</b> '
            f'({escape(antes["origin"])} → {escape(antes["destination"])}) figura <b>{escape(antes["status"].lower())}</b>. '
            f'Antes de viajar, <a href="{config.OFFICIAL_URL}" rel="noopener">confirmá con TABSA</a> el de las '
            f'<b>{escape(despues["departure"])}</b>{dia} ({escape(despues["origin"])} → '
            f'{escape(despues["destination"])}), que por ahora figura normal.</div>')
    return "".join(out)


# ------------------------------------------------------------------ secciones

PLANNER_HORAS = 48  # el planificador ("¿A qué hora salgo?") sigue con 48 h; el camión usa las 96


def _planner(snap: Snapshot) -> str:
    st = snap.route(config.PLANNER_ROUTE)
    if not st or not st.hours:
        return ""
    data = {
        "hours": [[int(h.t.timestamp() * 1000), round(h.p, 3)] for h in st.hours[:PLANNER_HORAS]],
        "origins": [[name, hours] for name, hours in config.PLANNER_ORIGINS],
        "offset": config.LOCAL_UTC_OFFSET_H,
        "levels": [[lim, name] for lim, name in config.RISK_LEVELS],
    }
    buttons = "".join(f'<button type="button" data-i="{i}">{escape(n)}</button>'
                      for i, (n, _) in enumerate(config.PLANNER_ORIGINS))
    return f"""
<section class="card" id="planificador">
  <details class="sec" open><summary><h2>¿A qué hora salgo?</h2></summary>
  <p class="muted small">Elegí desde dónde salís: te mostramos la probabilidad de que {escape(st.name)}
  esté suspendido a la hora en que llegarías.</p>
  <div class="seg" role="group" aria-label="Origen">{buttons}</div>
  <p id="plan-best" class="best"></p>
  <details id="plan-det" class="plan-det"><summary>Ver todas las horas</summary>
  <ol id="plan-grid" class="plan"></ol></details>
  <noscript><p class="small">Activá JavaScript para usar el planificador.</p></noscript>
  <script type="application/json" id="plan-data">{json.dumps(data)}</script>
  </details>
</section>"""


CAMION_JS_FN = """/*FN*/function camionResultado(d,dep,horas){var H=3600e3,arr=dep+horas*H,hs=d.hours;if(!hs.length)return{tipo:'sin-datos',arr:arr};
var first=hs[0][0],last=hs[hs.length-1][0];
if(arr<first-H/2)return{tipo:'pasada',arr:arr};
if(arr>last+H/2)return{tipo:'fuera',arr:arr,desde:arr-(last-first),hasta:last};
var best=hs[0];hs.forEach(function(h){if(Math.abs(h[0]-arr)<Math.abs(best[0]-arr))best=h});
var peor=0;hs.forEach(function(h){if(Math.abs(h[0]-arr)<=2*H&&h[1]>peor)peor=h[1]});
return{tipo:'pronostico',arr:arr,p:best[1],peor:peor,lejos:(arr-first)>48*H}}/*FN-END*/"""

CAMION_JS = """(function(){var el=document.getElementById('camion-data');if(!el)return;var d=JSON.parse(el.textContent);var H=3600e3;
%(fn)s
var fi=document.getElementById('cam-sale'),hi=document.getElementById('cam-horas'),out=document.getElementById('cam-res');
function p2(n){return('0'+n).slice(-2)}
function aLocal(ms){return new Date(ms+d.offset*H)}
function fmt(ms){var t=aLocal(ms);return p2(t.getUTCDate())+'/'+p2(t.getUTCMonth()+1)+' '+p2(t.getUTCHours())+':'+p2(t.getUTCMinutes())}
function lvl(p){for(var i=0;i<d.levels.length;i++)if(p>=d.levels[i][0])return d.levels[i][1];return'bajo'}
var DIAS=['domingo','lunes','martes','miércoles','jueves','viernes','sábado'];
function historico(ms){var t=aLocal(ms),c=d.heat[((t.getUTCDay()+6)%%7)+'-'+t.getUTCHours()];
 return c&&c[0]>=20?'Históricamente, los '+DIAS[t.getUTCDay()]+' a esa hora hubo '+c[1]+' lecturas suspendidas de '+c[0]+' (es un conteo, no una probabilidad).':''}
function demora(){if(!d.dur.length)return'';var s=d.dur.slice().sort(function(a,b){return a-b}),m=s[Math.floor(s.length/2)];
 return'Si se suspende, las suspensiones registradas duraron '+(m<1?Math.round(m*60)+' min':m.toFixed(1)+' h')+' (mediana de '+s.length+').'}
function calcular(){var v=fi.value;if(!v){out.textContent='Elegí cuándo sale el camión.';return}
 var dep=Date.parse(v+':00Z')-d.offset*H,horas=Math.max(1,Math.min(200,+hi.value||d.horas)),r=camionResultado(d,dep,horas),h='';
 var llega='Llegaría a Punta Delgada el <b>'+DIAS[aLocal(r.arr).getUTCDay()]+' '+fmt(r.arr)+'</b> (hora local).';
 if(r.tipo==='pronostico'){var pc=Math.round((1-r.p)*100);
  h=llega+'<span class="cam-n b-'+lvl(r.p)+'"><b>'+(pc>95?'Más de 95':pc)+' %%</b> de cruzar sin esperar por viento</span>'+
  '<span class="small">Probabilidad de que TABSA suspenda el cruce a esa hora: '+(pc>95?'menos de 5':Math.round(r.p*100))+' %%'+(r.peor>r.p+.05?' (en la peor hora cercana, '+Math.round(r.peor*100)+' %%)':'')+'. '+(r.lejos?'Es un pronóstico a más de 2 días: menos preciso, volvé a mirarlo más cerca. ':'')+demora()+'</span>'}
 else if(r.tipo==='fuera'){h=llega+'<span class="cam-n b-nd"><b>Todavía sin cálculo</b></span><span class="small">Nuestro pronóstico llega hasta el '+fmt(r.hasta)+'. Más allá de 4 días el viento no es confiable, así que no inventamos un número. <b>Volvé a mirar desde el '+fmt(r.desde)+'</b> (o con el camión en ruta): ahí ya habrá probabilidad. '+historico(r.arr)+'</span>'}
 else if(r.tipo==='pasada'){h=llega+'<span class="small">Esa hora ya pasó: mirá el estado actual del cruce arriba.</span>'}
 else h='Sin pronóstico por ahora.';
 out.innerHTML=h}
var ahora=aLocal(Date.now());fi.value=ahora.getUTCFullYear()+'-'+p2(ahora.getUTCMonth()+1)+'-'+p2(ahora.getUTCDate())+'T'+p2(ahora.getUTCHours())+':00';
hi.value=d.horas;fi.addEventListener('input',calcular);hi.addEventListener('input',calcular);calcular()})();
"""


def _camion(snap: Snapshot) -> str:
    st = snap.route(config.PLANNER_ROUTE)
    if not st or not st.hours:
        return ""
    done = [e for e in snap.episodes if e.subject == config.ROUTES[config.PLANNER_ROUTE].get("tabsa") and e.end]
    data = {
        "hours": [[int(h.t.timestamp() * 1000), round(h.p, 3)] for h in st.hours],
        "offset": config.LOCAL_UTC_OFFSET_H,
        "levels": [[lim, name] for lim, name in config.RISK_LEVELS],
        "heat": {f"{wd}-{hr}": cell for (wd, hr), cell in snap.heat.items()},
        "dur": [round(e.duration(snap.now).total_seconds() / 3600, 2) for e in done],
        "horas": config.TRUCK_TRAVEL_H,
    }
    return f"""
<section class="card" id="camion">
  <details class="sec"><summary><h2>Camión desde {escape(config.TRUCK_ORIGIN)} <span class="beta">BETA</span></h2></summary>
  <p class="muted small">Si un camión sale de {escape(config.TRUCK_ORIGIN)}, ¿llega a tiempo para cruzar {escape(st.name)}?
  Te decimos la probabilidad de que el cruce esté funcionando cuando llegue a Punta Delgada.</p>
  <div class="cam-form">
    <label>Sale (hora local)<input type="datetime-local" id="cam-sale"></label>
    <label>Viaje hasta Punta Delgada (horas)<input type="number" id="cam-horas" min="1" max="200" step="1"></label>
  </div>
  <p class="muted small">Las {config.TRUCK_TRAVEL_H} h son un supuesto (~2.750 km, descansos del chofer y frontera): cambialas
  según tu viaje. Si ya salió, poné la hora en que salió.</p>
  <div id="cam-res" class="best" role="status"></div>
  <script type="application/json" id="camion-data">{json.dumps(data)}</script>
  <script>{CAMION_JS % {"fn": CAMION_JS_FN}}</script>
  </details>
</section>"""


PROX_JS = """(function(){var e=document.getElementById('prox-zarpe');if(!e||e.dataset.parado)return;
var t=+e.dataset.t,r=document.getElementById('prox-t'),f=e.querySelector('.prox-linea i');
function dos(n){return(n<10?'0':'')+n}
function tic(){var s=Math.round((t-Date.now())/1000);
if(s<=0){r.textContent='¡Zarpó!';e.classList.add('zarpo');if(f)f.title='Posición estimada';return false}
var h=Math.floor(s/3600),m=Math.floor(s%3600/60);
r.textContent=h?h+' h '+dos(m)+' min':dos(m)+':'+dos(s%60);return true}
if(tic()){var i=setInterval(function(){if(!tic())clearInterval(i)},1000)}})();
"""


def _proximo_zarpe(snap: Snapshot) -> str:
    """Temporizador del próximo zarpe Punta Arenas ↔ Porvenir, con el horario que publica TABSA.
    Si TABSA lo da por suspendido o cancelado no hay cuenta regresiva ni ferri en camino."""
    s = snap.next_sailing()
    if not s:
        return ""
    parado = not is_normal(s.status)
    cuando = f"{_day_label(s.departure_utc, snap.now)} {escape(s.departure)}"
    leido = (f' · horario leído de TABSA a las {fmt_local(snap.tabsa_latest, "%H:%M")}' if snap.tabsa_latest else "")
    if parado:
        reloj = (f'<b id="prox-t">{escape(s.status.capitalize())}</b>'
                 f'<small>Zarpe de las {escape(s.departure)} ({escape(s.origin)} → {escape(s.destination)}), según TABSA{leido}</small>')
    else:
        reloj = (f'<b id="prox-t">{fmt_duration(s.departure_utc - snap.now)}</b>'
                 f'<small>Próximo zarpe: {cuando} · {escape(s.origin)} → {escape(s.destination)}{leido}</small>')
    return (f'<div class="prox{" parado" if parado else ""}" id="prox-zarpe" data-t="{int(s.departure_utc.timestamp() * 1000)}"'
            f'{" data-parado=1" if parado else ""} role="timer" aria-live="off">'
            f'<div class="prox-ruta"><span>{escape(s.origin)}</span><div class="prox-linea"><i aria-hidden="true">⛴️</i></div>'
            f'<span>{escape(s.destination)}</span></div>'
            f'<div class="prox-reloj">{reloj}</div></div><script>{PROX_JS}</script>')


def _sailings(snap: Snapshot) -> str:
    if not snap.sailings:
        return ""
    rows = []
    for s in snap.sailings[:8]:
        ok = is_normal(s.status)
        rows.append(
            f'<tr><td><b>{escape(s.departure)}</b><br><span class="muted small">{escape(s.date[8:10])}/{escape(s.date[5:7])}</span></td>'
            f'<td>{escape(s.origin)} → {escape(s.destination)}</td>'
            # Normal: solo un ✓ (no repetir "NORMAL" en cada fila); la palabra, cuando NO es normal.
            + (f'<td><span class="tick-ok" title="TABSA: {escape(s.status.lower())}">✓</span></td>' if ok else
               f'<td><span class="off off-bad"><i></i>{escape(s.status)}</span></td>') +
            f'<td><span class="pill b-{_lvl(s.p)}">{pct(s.p)}</span></td></tr>')
    return f"""
<section class="card" id="zarpes">
  <details class="sec" open><summary><h2>Próximos zarpes Punta Arenas ↔ Porvenir</h2></summary>
  {_proximo_zarpe(snap)}
  <table><thead><tr><th>Zarpe</th><th>Sentido</th><th>TABSA</th><th>Prob. susp.</th></tr></thead>
  <tbody>{"".join(rows)}</tbody></table>
  <p class="muted small">✓ = TABSA lo informa normal. "Prob. susp.": nuestra estimación de que ese zarpe se
  suspenda por viento.</p>
  </details>
</section>"""


def _donut(share: float) -> str:
    """Torta (anillo) con la parte habilitada en verde y el resto en rojo."""
    r, c = 26, 2 * math.pi * 26
    ok = max(0.0, min(1.0, share))
    pct_txt = ">99" if 0.99 < ok < 1 else f"{ok * 100:.0f}"
    return (f'<svg class="donut" viewBox="0 0 64 64" aria-hidden="true">'
            f'<circle cx="32" cy="32" r="{r}" class="dn-bad"/>'
            f'<circle cx="32" cy="32" r="{r}" class="dn-ok" stroke-dasharray="{ok * c:.2f} {c:.2f}" '
            f'transform="rotate(-90 32 32)"/>'
            f'<text x="32" y="36" text-anchor="middle">{pct_txt}%</text></svg>')


def _operation(snap: Snapshot) -> str:
    """Cómo operó cada cruce en los últimos 7 días, con lo que publicó TABSA."""
    if not snap.operation:
        return ""
    items = []
    for op in snap.operation:
        if op.total is not None:  # cruce con horario: zarpes
            what = "de los zarpes salieron normal"
            detail = (f"{op.total - op.events} de {op.total} · {op.events} cancelado{'s' if op.events != 1 else ''}"
                      if op.events else f"los {op.total} zarpes")
        else:
            what = "del tiempo habilitado"
            detail = (f"{op.events} suspensi{'ones' if op.events != 1 else 'ón'} · {fmt_duration(op.down)} en total"
                      if op.events else "sin suspensiones")
        items.append(f'<li>{_donut(op.ok_share)}<div><b>{escape(op.name)}</b>'
                     f'<span>{what}</span><small>{detail}</small></div></li>')
    first = min(op.since for op in snap.operation)
    period = ("últimos 7 días" if snap.now - first >= timedelta(days=6, hours=23)
              else f"desde el {fmt_local(first, '%d/%m')}")
    return (f'<h3>Cómo operaron · {period}</h3><ul class="ops">{"".join(items)}</ul>'
            f'<p class="muted small">Según el estado que publica TABSA (lo leemos cada 30 min). Las cancelaciones '
            f'pueden ser por cualquier motivo, no solo viento.</p>')


CRUCE_COLOR = {"primera_angostura": "#2ea8ff", "punta_arenas_porvenir": "#ff8a1f", "rio_verde": "#e7eef5"}
GRAFICO_MAX_DIAS = 90


def _grafico_suspensiones(snap: Snapshot) -> str:
    """Barras por día con las suspensiones REALES que registró TABSA (un temporal = 1; en Punta Arenas–Porvenir,
    cada zarpe cancelado = 1), apiladas por cruce. Mismo criterio que usa el modelo para aprender."""
    if not snap.tabsa_first:
        return ""
    hoy = to_local(snap.now).date()
    desde = max(to_local(snap.tabsa_first).date(), hoy - timedelta(days=GRAFICO_MAX_DIAS - 1))
    dias = [desde + timedelta(days=i) for i in range((hoy - desde).days + 1)]
    claves = list(CRUCE_COLOR)
    por_dia = [{k: snap.susp_dias.get(d.isoformat(), {}).get(k, 0) for k in claves} for d in dias]
    totales = {k: sum(p[k] for p in por_dia) for k in claves}
    if not sum(totales.values()):
        return ('<h3>Suspensiones por día</h3><p class="muted small">Sin suspensiones registradas desde que empezamos a '
                f'medir ({_fecha_corta(desde)}).</p>')
    pico = max(sum(p.values()) for p in por_dia)
    ymax = max(pico, 3)
    paso = 1 if ymax <= 6 else math.ceil(ymax / 4)
    ymax = math.ceil(ymax / paso) * paso
    W, H, ml, mb, mt = 640, 200, 26, 24, 8
    ancho = (W - ml - 6) / len(dias)
    alto = H - mb - mt
    svg = []
    for v in range(0, ymax + 1, paso):
        y = mt + alto - alto * v / ymax
        svg.append(f'<line class="gl" x1="{ml}" x2="{W - 6}" y1="{y:.1f}" y2="{y:.1f}"/><text x="{ml - 5}" y="{y + 3:.1f}" text-anchor="end">{v}</text>')
    for i, (d, p) in enumerate(zip(dias, por_dia)):
        x = ml + i * ancho
        base = mt + alto
        partes = []
        for k in claves:
            if not p[k]:
                continue
            h = alto * p[k] / ymax
            base -= h
            partes.append(f'<rect x="{x + ancho * 0.12:.1f}" y="{base:.1f}" width="{max(ancho * 0.76, 1):.1f}" height="{h:.1f}" '
                          f'rx="1.5" fill="{CRUCE_COLOR[k]}"/>')
        detalle = ", ".join(f"{snap.route(k).name}: {p[k]}" for k in claves if p[k]) or "sin suspensiones"
        svg.append(f'<g><title>{WEEKDAYS[d.weekday()]} {_fecha_corta(d)} · {escape(detalle)}</title>{"".join(partes)}'
                   f'<rect x="{x:.1f}" y="{mt}" width="{ancho:.1f}" height="{alto}" fill="transparent"/></g>')
    cada = 1 if len(dias) <= 10 else math.ceil(len(dias) / 6)
    for i, d in enumerate(dias):
        if i % cada == 0:
            svg.append(f'<text x="{ml + i * ancho + ancho / 2:.1f}" y="{H - 8}" text-anchor="middle">{_fecha_corta(d)}</text>')
    total = sum(totales.values())
    resumen = " · ".join(f"{escape(snap.route(k).name)}: {totales[k]}" for k in claves if snap.route(k))
    leyenda = "".join(f'<li><i style="background:{CRUCE_COLOR[k]}"></i>{escape(snap.route(k).name)}</li>' for k in claves if snap.route(k))
    return (f'<h3>Suspensiones por día</h3>'
            f'<svg class="gsus" viewBox="0 0 {W} {H}" role="img" aria-label="Suspensiones por día: {total} entre el {_fecha_corta(desde)} y el {_fecha_corta(hoy)}. {resumen}">'
            f'{"".join(svg)}</svg>'
            f'<ul class="gsus-leyenda">{leyenda}</ul>'
            f'<p class="muted small">{total} suspensiones en {len(dias)} días según TABSA ({resumen}). Un temporal cuenta como 1 aunque '
            f'dure horas; en Punta Arenas–Porvenir cuenta cada zarpe cancelado. Pasá el dedo o el mouse sobre una barra para ver el detalle.</p>')


def _fecha_corta(d) -> str:
    return f"{d.day:02d}/{d.month:02d}"


def _history(snap: Snapshot) -> str:
    items = []
    for e in snap.episodes[:6]:
        end = f"→ {_day_label(e.end, snap.now)} {fmt_local(e.end, '%H:%M')}" if e.end else '<b class="live">sigue</b>'
        other = "" if e.status.strip().upper() == "SUSPENDIDO" else f' <span class="muted">({escape(e.status.lower())})</span>'
        items.append(f'<li class="{"ep-live" if not e.end else ""}"><b>{escape(e.name)}</b>{other}'
                     f'<span>{_day_label(e.start, snap.now)} {fmt_local(e.start, "%H:%M")} {end}</span>'
                     f'<b class="dur">{fmt_duration(e.duration(snap.now))}</b></li>')
    episodes = (f'<h3>Suspensiones registradas</h3><ul class="episodes">{"".join(items)}</ul>' if items
                else '<p class="muted small">Sin suspensiones registradas desde que empezamos a medir.</p>')
    # El mapa de días y horas solo aparece cuando hay suficientes suspensiones para que diga algo.
    pa_events = sum(1 for e in snap.episodes if e.subject == "primera_angostura")
    heat = ""
    if snap.tabsa_days >= 7 and pa_events >= 5:
        head = "".join(f"<th>{h:02d}</th>" if h % 3 == 0 else "<th></th>" for h in range(24))
        body = []
        for d, name in enumerate(WEEKDAYS):
            cells = []
            for h in range(24):
                n, bad = snap.heat.get((d, h), [0, 0])
                share = bad / n if n else None
                alpha = 0.06 if share is None else 0.12 + 0.88 * share
                cells.append(f'<td style="--a:{alpha:.2f}" title="{name} {h:02d} h · '
                             f'{"sin datos" if share is None else f"{round(share * 100)} % suspendido ({n} lecturas)"}"></td>')
            body.append(f"<tr><th>{name}</th>{''.join(cells)}</tr>")
        heat = (f'<h3>¿Cuándo se suspende? Primera Angostura</h3><div class="heatwrap"><table class="heat">'
                f'<thead><tr><th></th>{head}</tr></thead><tbody>{"".join(body)}</tbody></table></div>'
                f'<p class="muted small">Más oscuro = más veces suspendido en ese día y hora (hora local).</p>')
    elif snap.tabsa_days < 7:
        heat = (f'<div class="progress"><span style="width:{min(100, round(snap.tabsa_days / 7 * 100))}%"></span></div>'
                f'<p class="muted small">Construyendo el historial que TABSA no guarda: {snap.tabsa_days} de 7 días.</p>')
    return f"""
<section class="card" id="historial">
  <details class="sec"><summary><h2>Historial</h2></summary>
  {_operation(snap)}
  {_grafico_suspensiones(snap)}
  {episodes}
  {heat}
  </details>
</section>"""


def _nf(n: float) -> str:
    return f"{n:.2f}".replace(".", ",")


def _como_nos_fue(res: list, now: datetime) -> str:
    """Lo que predijimos con 3, 12 y 24 h de anticipación contra lo que hizo TABSA. Muestra también
    los errores (falsas alarmas y suspensiones que no vimos venir)."""
    con_datos = [r for r in res if r.resumen]
    if not con_datos:
        return ""
    primero = min(d.dia for r in con_datos for d in r.dias)
    dias = (to_local(now).date() - primero).days + 1
    blocks = []
    for r in con_datos:
        unit = "zarpes" if r.unidad == "zarpes" else "horas"
        # La comparación con "sigue igual" solo aparece cuando hay al menos 3 suspensiones: antes no
        # dice nada y repetir "pocos casos" en cada fila era ruido.
        hay_vs = any(c.mejor_que_igual is not None for c in r.resumen.values())
        filas = []
        for a, c in r.resumen.items():
            if not c.n:
                continue
            det = f"{c.detectadas} de {c.sus}" if c.sus else '<span class="muted">no hubo</span>'
            vs = ""
            if hay_vs:
                mejor = c.mejor_que_igual
                vs = ("<td>—</td>" if mejor is None else
                      f'<td><b class="{"nf-ok" if mejor else "nf-mal"}">{"mejor" if mejor else "peor"}</b> '
                      f'<span class="muted small">({_nf(c.brier)} vs {_nf(c.brier_igual)})</span></td>')
            filas.append(f"<tr><td><b>{a} h</b> antes</td><td>{det}</td><td>{c.falsas} de {c.normales}</td>{vs}</tr>")
        if hay_vs:
            base = ("Hoy este cruce usa la regla base: nuestra predicción y la regla base son lo mismo."
                    if all(c.nuestra_es_la_base for c in r.resumen.values() if c.n)
                    else "Regla base (error, menor es mejor): " + " · ".join(
                        f"{a} h {_nf(c.brier_base)}" for a, c in r.resumen.items() if c.brier_base is not None))
        else:
            base = ('Todavía no comparamos contra "sigue igual": hacen falta al menos '
                    f'{resultados.MIN_SUSPENSIONES} suspensiones para que diga algo. '
                    + ("Hoy este cruce usa la regla base." if all(c.nuestra_es_la_base for c in r.resumen.values() if c.n)
                       else ""))
        head_vs = '<th>Contra "sigue igual"</th>' if hay_vs else ""
        dias_rows = []
        for d in reversed(r.dias[-7:]):
            celdas = []
            for a in resultados.ANTICIPACIONES_H:
                c = d.celdas.get(a)
                if not c:
                    celdas.append('<td class="muted">—</td>')
                    continue
                partes = []
                if c.sus:
                    partes.append(f'<span class="{"nf-ok" if c.detectadas == c.sus else "nf-mal"}">'
                                  f'{c.detectadas}/{c.sus} detectadas</span>')
                if c.falsas:
                    partes.append(f'<span class="nf-mal">{c.falsas} falsa{"s" if c.falsas != 1 else ""}</span>')
                celdas.append(f'<td>{" · ".join(partes) if partes else "<span class=nf-ok>✓</span>"}</td>')
            sus = d.sus
            dias_rows.append(f"<tr><td><b>{WEEKDAYS[d.dia.weekday()]} {d.dia.day}</b></td>"
                             f'<td>{(f"{sus} " + (unit[:-1] if sus == 1 else unit)) if sus else "<span class=muted>ninguna</span>"}</td>'
                             f'{"".join(celdas)}</tr>')
        blocks.append(f"""
  <h3>{escape(r.name)}</h3>
  <div class="tscroll"><table class="nf"><thead><tr><th>Anticipación</th><th>Detectadas</th>
  <th>Falsas alarmas</th>{head_vs}</tr></thead><tbody>{"".join(filas)}</tbody></table></div>
  <p class="muted small">{base}</p>
  <details><summary>Día por día</summary>
  <div class="tscroll"><table class="nf"><thead><tr><th>Día</th><th>TABSA suspendió</th><th>3 h</th><th>12 h</th><th>24 h</th></tr></thead>
  <tbody>{"".join(dias_rows)}</tbody></table></div></details>""")
    return f"""
<section class="card" id="como-nos-fue">
  <details class="sec"><summary><h2>Cómo nos fue</h2></summary>
  <p class="small">Lo que predijimos <b>con anticipación</b>, guardado antes de cada hora, contra lo que
  después hizo TABSA. Llevamos {dias} día{"s" if dias != 1 else ""} midiendo (desde el {primero.strftime("%d/%m")}):
  todavía son pocos casos y puede cambiar mucho. Mostramos también los errores.</p>
  {"".join(blocks)}
  <p class="muted small"><b>Detectada</b>: dijimos 50 % o más y TABSA suspendió.
  <b>Falsa alarma</b>: dijimos 50 % o más y TABSA no suspendió. <b>"Sigue igual"</b>: decir que el cruce
  va a estar como estaba al hacer la predicción; si no le ganamos, el modelo no aporta. Cada hora (o zarpe)
  cuenta como un caso, así que un temporal largo suma varios.</p>
  </details>
</section>"""


def _method(snap: Snapshot) -> str:
    rows = []
    for st in snap.routes:
        m = st.model
        tag = ('<span class="pill b-bajo">aprendido</span>' if m.kind == "trained"
               else '<span class="pill b-nd">regla base</span>')
        # Las suspensiones se cuentan por temporal (cruces con estado) o por zarpe cancelado (Porvenir).
        by_state = bool(config.ROUTES[st.key].get("tabsa"))
        unit = "temporales" if by_state else "zarpes cancelados"
        center = config.PRIOR_BY_ROUTE.get(st.key, (config.PRIOR_CENTER_KMH,))[0]
        if m.kind == "trained":
            gain = ""
            bm, br = m.metrics.get("brier_modelo"), m.metrics.get("brier_regla_base")
            if bm is not None and br:
                gain = (f"; probado con datos nuevos: {round((1 - bm / br) * 100)} % menos error "
                        f"que la regla base")
            why = f"Aprendido con {m.n_events or m.n_positive} {unit}{gain}."
        else:
            n = (sum(1 for e in snap.episodes if e.subject == config.ROUTES[st.key]["tabsa"]) if by_state
                 else model.events_for(st.key))
            if n < config.MODEL_MIN_POSITIVES:
                motivo = f"hacen falta {config.MODEL_MIN_POSITIVES} {unit}; hay {n}"
            else:
                motivo = (f"ya hay {n} {unit}, pero el modelo aprendido todavía no demostró con datos nuevos "
                          f"que predice mejor")
            why = f"Regla base ({motivo}). Ráfaga de {center:.0f} km/h = 50 % de probabilidad."
        rows.append(f"<li><b>{escape(st.name)}</b> {tag}<br><span class='muted small'>{why}</span></li>")
    return f"""
<section class="card" id="metodo">
  <details class="sec"><summary><h2>Cómo calculamos la probabilidad</h2></summary>
  <p class="small">Cada media hora guardamos el viento y el estado oficial de TABSA. Con ese historial, un modelo
  aprende <b>con cuánto viento se suspende cada cruce</b> y estima la probabilidad para las próximas horas.
  Se reentrena todos los días y solo reemplaza a la regla base si demuestra predecir mejor.</p>
  <ul class="method">{"".join(rows)}</ul>
  <p class="muted small">Normal: menos de 20 % · Puede suspenderse: desde 20 % · Probable suspensión: desde 50 %.</p>
  <p class="small"><b>Predicciones experimentales:</b> el modelo todavía tiene pocas semanas de datos y puede
  equivocarse. No reemplaza al estado oficial de TABSA.</p>
  </details>
</section>"""


EMBED_ALTO = {"todos": 330}   # alto sugerido del iframe (px); un cruce solo: EMBED_ALTO_UNO
EMBED_ALTO_UNO = 150


def render_embed(snap: Snapshot, now: datetime | None = None, clave: str = "todos") -> str:
    """Semáforo chico para pegar en otra web con un iframe: estado de un cruce (o de los tres), la misma
    palabra y color que la portada, la hora del dato y un enlace de vuelta. Si el dato queda viejo
    (la recolección se cortó) se avisa solo en el navegador: nunca muestra "Normal" con un dato de hace horas."""
    now = now or snap.now
    consejos = {i.key: i.consejo for i in resumen_hoy.items(snap)}
    filas = []
    for st in (r for r in snap.routes if clave in ("todos", r.key)):
        lvl, estado, detalle = _estado_cruce(snap, st, consejos.get(st.key, ""))
        filas.append(f'<li class="v-{lvl}"><i></i><span><b>{escape(st.name)}</b><em>{escape(estado)}</em>'
                     f'<small>{escape(detalle)}</small></span></li>')
    fechas = [x for x in (snap.latest, snap.tabsa_latest) if x]
    mas_viejo = min(fechas) if fechas else None
    ts = format_ts(mas_viejo) if mas_viejo else ""
    hora = fmt_local(mas_viejo, "%H:%M") if mas_viejo else "sin datos"
    home = config.SITE_URL.rstrip("/") + "/" if config.SITE_URL else "../../"
    titulo = "Estado de los cruces del Estrecho" if clave == "todos" else f"Estado de {snap.route(clave).name}"
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="900">
<meta name="robots" content="noindex,follow">
<title>{escape(titulo)} · Corredor Austral</title>
<style>{EMBED_CSS}</style>
</head>
<body>
<main class="sem" id="sem" data-ts="{ts}" data-max-min="{config.CLIMA_ATRASADO_MIN}">
  <ul>{"".join(filas)}</ul>
  <p class="viejo" id="viejo" hidden>Datos desactualizados: confirmá el estado en <a href="{config.OFFICIAL_URL}" target="_blank" rel="noopener">TABSA</a>.</p>
  <footer><span>Datos de las {hora} (hora local)</span>
    <a href="{escape(home)}" target="_blank" rel="noopener">Corredor Austral</a></footer>
</main>
<script>{EMBED_JS}</script>
</body>
</html>
"""


EMBED_CSS = """
*{box-sizing:border-box}html,body{margin:0}
body{font:15px/1.35 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif;background:#0b1a28;color:#e7eef5;--mut:#9fb2c4;--card:#10263a;--line:#1f3a52;--ok:#3ddc97;--mid:#f5b13d;--hi:#ff6b78;--nd:#8a99a8}
body.claro{background:#fff;color:#0f1d2b;--mut:#4d5f70;--card:#f1f6fa;--line:#d4e0ea;--ok:#0f8a55;--mid:#a86400;--hi:#c8283a;--nd:#5d6b78}
.sem{padding:8px}ul{list-style:none;margin:0;padding:0;display:grid;gap:8px}
li{display:flex;gap:10px;align-items:flex-start;background:var(--card);border:1px solid var(--line);border-left:5px solid var(--nd);border-radius:12px;padding:9px 12px}
li i{width:12px;height:12px;border-radius:50%;background:var(--nd);flex:none;margin-top:6px}
li span{display:flex;flex-direction:column;min-width:0}li b{font-size:.92rem}li em{font-style:normal;font-size:1.3rem;font-weight:750;line-height:1.2}li small{font-size:.78rem;color:var(--mut)}
.v-bajo{border-left-color:var(--ok)}.v-bajo i,.v-bajo em{color:var(--ok)}.v-bajo i{background:var(--ok)}
.v-medio{border-left-color:var(--mid)}.v-medio em{color:var(--mid)}.v-medio i{background:var(--mid)}
.v-alto{border-left-color:var(--hi)}.v-alto em{color:var(--hi)}.v-alto i{background:var(--hi)}
.viejo{margin:8px 0 0;padding:8px 10px;border-radius:10px;background:var(--card);border:1px solid var(--mid);font-size:.82rem;font-weight:600}
a{color:#ff8a1f;font-weight:650}body.claro a{color:#b45a00}
footer{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;margin-top:8px;font-size:.72rem;color:var(--mut)}
"""

EMBED_JS = """(function(){if(/[?&]tema=claro/.test(location.search))document.body.classList.add('claro');
var m=document.getElementById('sem'),ts=m&&m.dataset.ts;
if(!ts||(Date.now()-Date.parse(ts))/6e4>+m.dataset.maxMin){document.getElementById('viejo').hidden=false;
document.querySelectorAll('li').forEach(function(l){l.style.opacity='.55'})}})();
"""


def _embed_ui(snap: Snapshot) -> str:
    """Sección "Poné el semáforo en tu web": elegir cruce y tema, ver cómo queda y copiar el código."""
    opciones = "".join(f'<option value="{s}">{escape(snap.route(k).name if k != "todos" else "Los tres cruces")}</option>'
                       for k, s in EMBED_SLUGS.items())
    base = config.SITE_URL.rstrip("/") + "/" if config.SITE_URL else ""
    # "raiz": cómo llegar a la portada desde esta página (/semaforo/ -> ../). Sin dirección pública configurada, la vista
    # previa y el código usan la carpeta de la portada; antes tomaban la de esta página y daban 404 (…/semaforo/embed/…).
    datos = json.dumps({"base": base, "raiz": "../", "alto": EMBED_ALTO, "alto_uno": EMBED_ALTO_UNO,
                        "nombres": {s: (snap.route(k).name if k != "todos" else "los cruces del Estrecho")
                                    for k, s in EMBED_SLUGS.items()}}, ensure_ascii=False).replace("</", "<\\/")
    return f"""
<section class="card" id="para-tu-web">
  <details class="sec"><summary><h2>Poné el semáforo en tu web</h2></summary>
  <div class="emb-que">
    <p><b>¿Qué es?</b> Un cartel chico que muestra, siempre actualizado, si un cruce del Estrecho está <b>normal</b>,
    <b>puede suspenderse</b> o <b>suspendido</b>. Lo pegás en la página de tu hotel, agencia, negocio o medio, y tus clientes ven
    el estado sin tener que preguntarte.</p>
    <ol class="emb-pasos">
      <li><b>Elegí</b> el cruce y el color.</li>
      <li><b>Copiá</b> el código de abajo.</li>
      <li><b>Pegalo</b> en tu página (sirve en WordPress, Wix, Google Sites…; si no sabés cómo, dáselo a quien te hace la web).</li>
    </ol>
    <p class="muted small">Es gratis y sin registro; solo pedimos que dejes el enlace a Corredor Austral.</p>
  </div>
  <div class="cam-form">
    <label>Cruce<select id="emb-cruce">{opciones}</select></label>
    <label>Tema<select id="emb-tema"><option value="">Oscuro</option><option value="claro">Claro</option></select></label>
  </div>
  <iframe id="emb-prev" title="Vista previa del semáforo" loading="lazy" style="border:0;width:100%;max-width:360px"></iframe>
  <label class="emb-cod">Código para pegar en tu página
    <textarea id="emb-codigo" rows="4" readonly></textarea></label>
  <button type="button" class="btn" id="emb-copiar">Copiar código</button>
  <span class="muted small" id="emb-ok" role="status"></span>
  <p class="muted small">Se actualiza solo cada 15 minutos. Si por algún motivo los datos quedan viejos, el semáforo lo avisa en vez de mostrar un estado desactualizado.
  El estado oficial siempre es el de TABSA.</p>
  <script type="application/json" id="emb-datos">{datos}</script>
  </details>
</section>"""


EMBED_UI_JS = """
(function(){var d=document.getElementById('emb-datos');if(!d)return;var D=JSON.parse(d.textContent),
c=document.getElementById('emb-cruce'),t=document.getElementById('emb-tema'),p=document.getElementById('emb-prev'),
cod=document.getElementById('emb-codigo'),ok=document.getElementById('emb-ok');
function base(){return D.base||new URL(D.raiz||'./',location.href).href}
function url(s,tema){return base()+'embed/'+s+'/'+(tema?'?tema='+tema:'')}
function act(){var s=c.value,tema=t.value,alto=s==='todos'?D.alto.todos:D.alto_uno,u=url(s,tema);
p.src=u;p.style.height=alto+'px';
cod.value='<iframe src="'+u+'" width="320" height="'+alto+'" style="border:0;max-width:100%" loading="lazy" title="Estado de '+D.nombres[s]+' - Corredor Austral"></iframe>';ok.textContent='';aviso()}
function aviso(){if(!/^https?:/.test(base()))ok.textContent='Abrí esta página desde la web publicada para copiar un código que funcione.'}
c.addEventListener('change',act);t.addEventListener('change',act);
document.getElementById('emb-copiar').addEventListener('click',function(){cod.select();
var fin=function(){ok.textContent='¡Copiado!'};
if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(cod.value).then(fin,function(){document.execCommand('copy');fin()});
else{document.execCommand('copy');fin()}});
var vis=new IntersectionObserver(function(es){if(es[0].isIntersecting){act();vis.disconnect()}});vis.observe(d.closest('section'));})();
"""


def _donde_esperar(snap: Snapshot) -> str:
    high = any(verdict(snap, r)[0] == "alto" for r in snap.routes)
    contact = escape(config.CONTACT_URL)
    sponsors = "".join(
        f'<li><a href="{escape(s.get("url", "#"))}" rel="noopener sponsored"><b>{escape(s["name"])}</b></a>'
        f' · {escape(s.get("place", ""))}<br><span class="muted small">{escape(s.get("text", ""))}</span></li>'
        for s in config.SPONSORS)
    wait = ""
    if sponsors or contact:
        cta = (f'<p class="small">¿Tenés un negocio cerca de un cruce? <a href="{contact}" rel="noopener">Aparecé acá</a>.</p>'
               if contact else "")
        wait = (f'<section class="card{" glow" if high else ""}"><h2>Dónde esperar</h2>'
                f'{"<p class=small>El cruce puede demorarse: lugares cerca para esperar.</p>" if high else ""}'
                f'{f"<ul class=sponsors>{sponsors}</ul>" if sponsors else ""}{cta}</section>')
    return wait


def _plan_flota(snap: Snapshot) -> str:
    contact = escape(config.CONTACT_URL)
    flota_cta = (f'<a class="btn primary" href="{contact}" rel="noopener">Quiero probarlo gratis</a>' if contact
                 else '<p class="muted small">Próximamente.</p>')
    return f"""
<section class="card flota" id="flota">
  <details class="sec"><summary><h2>Plan Flota <span class="beta">empresas</span></h2></summary>
  <p class="small">Para transportistas que cruzan a Tierra del Fuego: menos camiones esperando en el cruce.</p>
  <ul class="checks">
    <li>Aviso por Telegram cuando cambia el estado de tu ruta (revisamos cada 30 minutos)</li>
    <li>Planificador de salidas para tus choferes</li>
    <li>Informe mensual: suspensiones, horas sin servicio y zarpes cancelados</li>
  </ul>
  {flota_cta}
  </details>
</section>"""


# ------------------------------------------------------------------ página

CSS = """
:root{--bg:#eef3f7;--card:#fff;--fg:#0f1d2b;--muted:#5b6b7b;--line:#dbe3ea;--brand:#0b4f79;--brand2:#14a3b8;
--ok:#14915a;--ok-bg:#d9f6e7;--mid:#c27400;--mid-bg:#ffefcf;--hi:#d62839;--hi-bg:#ffe1e3;--nd:#7b8794;--nd-bg:#e8edf2;
--shadow:0 1px 2px rgba(15,29,43,.06),0 8px 24px rgba(15,29,43,.06)}
:root{color-scheme:dark;--bg:#07121c;--card:#0f1e2b;--fg:#e7eef5;--muted:#93a4b5;--line:#1f3344;
--brand:#2ea8ff;--brand2:#ff8a1f;--ok:#3ddc97;--ok-bg:#0d2c21;--mid:#f5b13d;--mid-bg:#33260b;--hi:#ff6b78;--hi-bg:#3a1418;
--nd:#8a99a8;--nd-bg:#1a2a38;--shadow:none}
*{box-sizing:border-box}html{-webkit-text-size-adjust:100%}
body{margin:0;overflow-x:hidden;background:var(--bg);color:var(--fg);font:16px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
main{max-width:720px;margin:0 auto;padding:0 16px 24px}
.hero{background:radial-gradient(90% 120% at 0 100%,rgba(255,138,31,.28),transparent 60%),radial-gradient(120% 140% at 100% 0,#1e85de 0,#0b4f9a 42%,#06203f 100%);color:#fff;padding:18px 16px 60px;position:relative;overflow:hidden}
.hero:after{content:"";position:absolute;inset:auto -10% -30px -10%;height:90px;background:repeating-radial-gradient(ellipse at 50% 0,rgba(255,255,255,.07) 0 6px,transparent 6px 18px);pointer-events:none}
.hero .in{max-width:720px;margin:0 auto;position:relative;z-index:1}
.brand{display:flex;align-items:center;gap:12px}
.flag{width:54px;height:36px;border-radius:4px;box-shadow:0 2px 8px rgba(0,0,0,.25);flex:none}
h1{font-size:1.4rem;margin:0;letter-spacing:-.01em;line-height:1.15}h2{font-size:1.1rem;margin:0}h3{font-size:.95rem;margin:16px 0 6px}
.tag{margin:2px 0 0;opacity:.95;font-size:.82rem}
.beta{font-size:.62rem;font-weight:800;letter-spacing:.06em;text-transform:uppercase;border:1px solid currentColor;border-radius:99px;padding:1px 7px;vertical-align:middle;opacity:.9}
.now{display:flex;gap:16px;align-items:center;justify-content:space-between;margin-top:16px;flex-wrap:wrap}
.clock b{display:block;font-size:2.6rem;line-height:1;font-weight:750;font-variant-numeric:tabular-nums;letter-spacing:-.02em}
.clock b small{font-size:1rem;font-weight:600;opacity:.95;margin-left:3px}
.clock .date{display:block;font-size:.9rem;margin-top:6px}.clock .date::first-letter{text-transform:uppercase}.clock>small{font-size:.7rem;opacity:.95}
.wx-main{display:flex;gap:10px;align-items:center;background:rgba(255,255,255,.12);border:1px solid rgba(255,255,255,.18);border-radius:14px;padding:8px 12px;backdrop-filter:blur(4px)}
.wx-ico{font-size:2.2rem;line-height:1}.wx-main b{font-size:1.6rem;line-height:1}.wx-main span{display:block;font-size:.85rem;font-weight:600}
.wx-main small{display:block;font-size:.7rem;opacity:.95;max-width:220px}
.wx-strip{list-style:none;padding:0;margin:14px 0 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(78px,1fr));gap:6px}
.wx-strip li{background:rgba(255,255,255,.1);border-radius:10px;padding:6px 8px;font-size:.72rem;line-height:1.25}
.wx-strip span{display:block;opacity:.95}.wx-strip b{display:block;font-size:.95rem}.wx-strip small{opacity:.95}
.upd{margin:10px 0 0;font-size:.72rem;opacity:.95}
.wrap{margin-top:-44px;position:relative;z-index:2}
.muted{color:var(--muted)}.small{font-size:.82rem;margin:.3rem 0}
.alert{background:var(--mid-bg);color:var(--mid);border-radius:12px;padding:10px 12px;font-weight:600;margin:12px 0}
.info{display:flex;gap:10px;background:var(--card);border:1px solid var(--line);border-left:4px solid var(--brand);border-radius:12px;padding:10px 12px;font-size:.84rem;margin:12px 0;box-shadow:var(--shadow)}
.info b{color:var(--brand)}
html{scroll-behavior:smooth}.route{scroll-margin-top:12px}
.vistazo{display:grid;gap:8px;margin:12px 0}
.vistazo a{display:flex;align-items:center;gap:12px;background:var(--card);border:1px solid var(--line);border-left:6px solid var(--nd);border-radius:12px;padding:10px 14px;color:var(--fg);text-decoration:none;box-shadow:var(--shadow)}
.vistazo a:focus-visible{outline:3px solid var(--brand);outline-offset:2px}
.vistazo i{width:14px;height:14px;border-radius:50%;background:var(--nd);flex:none}
.vistazo span{display:flex;flex-direction:column;min-width:0}.vistazo b{font-size:.95rem}
.vistazo em{font-style:normal;font-size:1.25rem;font-weight:750;line-height:1.2}.vistazo small{font-size:.76rem;color:var(--muted)}
.vistazo .v-bajo{border-left-color:var(--ok)}.vistazo .v-bajo em{color:var(--ok)}.vistazo .v-bajo i{background:var(--ok)}
.vistazo .v-medio{border-left-color:var(--mid)}.vistazo .v-medio em{color:var(--mid)}.vistazo .v-medio i{background:var(--mid)}
.vistazo .v-alto{border-left-color:var(--hi)}.vistazo .v-alto em{color:var(--hi)}.vistazo .v-alto i{background:var(--hi)}
@media (min-width:700px){.vistazo{grid-template-columns:repeat(3,1fr)}}
@media (min-width:1024px){
  body{font-size:17px;background:radial-gradient(900px 520px at 8% 0,rgba(30,133,222,.18),transparent 62%),radial-gradient(1000px 640px at 96% 6%,rgba(255,138,31,.10),transparent 62%),#050d16}
  main{max-width:1400px;padding:0 40px 64px;display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:24px;align-items:stretch}
  main>.wrap,main>footer,main>p,main>.actions{grid-column:1/-1;margin-top:0;margin-bottom:0}
  main>.card,main>section{margin:0}
  .proto{font-size:.9rem}
  .hero{padding:26px 40px 96px;background:radial-gradient(800px 420px at 100% 0,rgba(255,138,31,.30),transparent 60%),radial-gradient(700px 400px at 0 100%,rgba(30,133,222,.50),transparent 60%),linear-gradient(135deg,#031225 0,#06285a 60%,#0a1d45 100%)}
  .hero .in{max-width:1320px;display:grid;grid-template-columns:1fr auto;column-gap:40px;align-items:center}
  .hero .brand,.hero .wx-strip,.hero .upd{grid-column:1/-1}
  .flag{width:64px;height:43px}h1{font-size:1.9rem}.tag{font-size:1rem}
  .now{margin-top:14px;grid-column:1/-1;flex-wrap:nowrap}
  .clock b{font-size:4.2rem}.clock b small{font-size:1.6rem}.clock .date{font-size:1.2rem}.clock>small{font-size:.9rem}
  .wx-main{padding:18px 26px;border-radius:22px;gap:18px;background:rgba(255,255,255,.08);border-color:rgba(130,220,255,.35);box-shadow:0 0 40px -8px rgba(30,160,255,.55)}
  .wx-ico{font-size:3.6rem}.wx-main b{font-size:2.8rem}.wx-main span{font-size:1.1rem}.wx-main small{font-size:.9rem;max-width:300px}
  .wx-strip{grid-template-columns:repeat(4,1fr);gap:16px;margin-top:20px}
  .wx-strip li{padding:14px 18px;border-radius:16px;font-size:.95rem;background:rgba(255,255,255,.07);border:1px solid rgba(255,255,255,.12)}
  .wx-strip b{font-size:1.35rem}.upd{font-size:.88rem;margin-top:16px}
  .wrap{margin-top:-64px}
  .wrap>*{margin-top:0;margin-bottom:24px}
  .wrap>.vistazo{margin-top:0}
  .vistazo{gap:24px}
  .vistazo a{padding:22px 26px;gap:18px;border-radius:20px;border:1px solid rgba(var(--rgb,138,153,168),.35);border-left-width:1px;background:linear-gradient(160deg,rgba(18,40,60,.96),rgba(8,20,32,.98));
    box-shadow:0 0 0 1px rgba(255,255,255,.03),0 18px 50px rgba(0,0,0,.45),0 0 44px -12px rgba(var(--rgb,138,153,168),.75);transition:transform .15s,box-shadow .15s}
  .vistazo a:hover{transform:translateY(-3px)}
  .vistazo i{width:20px;height:20px;box-shadow:0 0 16px currentColor}
  .vistazo b{font-size:1.1rem}.vistazo em{font-size:2.4rem;letter-spacing:-.02em;text-shadow:0 0 22px currentColor}.vistazo small{font-size:.92rem;text-wrap:balance}
  .vistazo .v-bajo{--rgb:61,220,151}.vistazo .v-medio{--rgb:245,177,61}.vistazo .v-alto{--rgb:255,107,120}
  .vistazo .v-bajo i{color:var(--ok)}.vistazo .v-medio i{color:var(--mid)}.vistazo .v-alto i{color:var(--hi)}
  .info{font-size:1rem;padding:16px 20px;border-radius:16px}
  .envivo{padding:18px 24px;border-radius:22px}.ev-mapa{width:190px;height:96px}
  .cruces{display:grid;grid-template-columns:repeat(3,minmax(0,1fr));gap:24px;align-items:stretch}.cruces .card{margin:0}
  .card{border-radius:24px;padding:28px;border:1px solid rgba(92,200,255,.16);background:linear-gradient(170deg,rgba(17,38,56,.96),rgba(8,20,32,.98));
    box-shadow:0 0 0 1px rgba(255,255,255,.03),0 22px 60px rgba(0,0,0,.45)}
  .card h2{font-size:1.45rem;margin-bottom:6px}.card h3{font-size:1.1rem}
  .card .small,.card .muted.small{font-size:.95rem}
  .route{border-top:1px solid rgba(var(--rgb,138,153,168),.4);box-shadow:0 0 0 1px rgba(255,255,255,.03),0 22px 60px rgba(0,0,0,.45),0 -2px 36px -10px rgba(var(--rgb,138,153,168),.8)}
  .route.lvl-bajo{--rgb:61,220,151}.route.lvl-medio{--rgb:245,177,61}.route.lvl-alto{--rgb:255,107,120}
  .route header h2{font-size:1.5rem}
  .gauge{width:124px;height:124px;box-shadow:0 0 34px -6px var(--c)}.gauge-in{width:100px;height:100px}
  .gauge-in b{font-size:2.1rem}.gauge-in small{font-size:.9rem}.gauge-in span{font-size:.62rem}
  .off{font-size:.82rem;padding:5px 12px}
  .verdict{font-size:1.25rem;margin-top:18px}
  .stats{gap:26px;margin:18px 0 10px}dt{font-size:.74rem}dd{font-size:2.1rem}dd small{font-size:.9rem}.arrow{width:30px;height:30px}
  .seg button{padding:10px 16px;font-size:.95rem}
  .plan{grid-template-columns:repeat(auto-fill,minmax(78px,1fr));gap:8px}.plan li{padding:9px 6px;font-size:.88rem}.plan li b{font-size:1.1rem}
  .best{font-size:1.1rem}
  table{font-size:.98rem}th,td{padding:11px 8px}
  .actions{justify-content:center;gap:14px}
  footer{text-align:center}
}
@media (min-width:1700px){main{max-width:1560px}.hero .in{max-width:1480px}}
.card{background:var(--card);border:1px solid var(--line);border-radius:16px;padding:16px;margin:12px 0;box-shadow:var(--shadow)}
.card.glow{border-color:var(--mid);box-shadow:0 0 0 3px var(--mid-bg)}
.route{border-top:4px solid var(--nd)}.lvl-bajo{border-top-color:var(--ok)}.lvl-medio{border-top-color:var(--mid)}.lvl-alto{border-top-color:var(--hi)}
.route header{display:flex;justify-content:space-between;gap:12px;align-items:flex-start}.route header>div{min-width:0}
.off{display:inline-flex;align-items:center;gap:6px;font-weight:700;font-size:.76rem;margin-top:6px;border-radius:99px;padding:3px 10px}
.off i{width:8px;height:8px;border-radius:50%;background:currentColor;flex:none}
.off-ok{background:var(--ok-bg);color:var(--ok)}.off-bad{background:var(--hi-bg);color:var(--hi)}.off-nd{background:var(--nd-bg);color:var(--nd)}
.off-bad i,.v-alto i{animation:pulse 1.4s infinite}@keyframes pulse{50%{opacity:.25}}
@media (prefers-reduced-motion:reduce){.off-bad i,.v-alto i{animation:none}}
.verdict{display:flex;align-items:center;gap:8px;font-weight:750;font-size:1.05rem;margin:12px 0 0}
.verdict i{width:12px;height:12px;border-radius:50%;background:var(--nd);flex:none}
.v-bajo{color:var(--ok)}.v-bajo i{background:var(--ok)}.v-medio{color:var(--mid)}.v-medio i{background:var(--mid)}.v-alto{color:var(--hi)}.v-alto i{background:var(--hi)}
.gauge{--c:var(--nd);width:86px;height:86px;flex:none;border-radius:50%;background:conic-gradient(var(--c) var(--deg),var(--nd-bg) 0);display:grid;place-items:center}
.g-bajo{--c:var(--ok)}.g-medio{--c:var(--mid)}.g-alto{--c:var(--hi)}
.gauge-in{width:68px;height:68px;border-radius:50%;background:var(--card);display:grid;place-items:center;align-content:center;line-height:1;text-align:center}
.gauge-in b{font-size:1.4rem;font-variant-numeric:tabular-nums}.gauge-in small{font-size:.7rem}
.gauge-in span{font-size:.6rem;color:var(--muted);text-transform:uppercase;letter-spacing:.04em;line-height:1.15;margin-top:2px}
.stats{display:flex;gap:18px;margin:12px 0 6px;flex-wrap:wrap}.stats div{min-width:0}
dt{font-size:.68rem;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
dd{margin:0;font-size:1.45rem;font-weight:750;font-variant-numeric:tabular-nums;display:flex;align-items:center;gap:4px}dd small{font-size:.75rem;font-weight:500;color:var(--muted)}
.arrow{width:24px;height:24px;fill:var(--brand)}
.chartbox{margin:8px 0 0}.chart{width:100%;height:auto;display:block;overflow:visible}
.thl{stroke-width:1;stroke-dasharray:3 3}.t-medio{stroke:var(--mid)}.t-alto{stroke:var(--hi)}
.bar.l-bajo{fill:var(--ok)}.bar.l-medio{fill:var(--mid)}.bar.l-alto{fill:var(--hi)}.bar.l-nd{fill:var(--nd)}
.bar.fc{fill-opacity:.22;stroke-width:1.3}
.bar.fc.l-bajo{stroke:var(--ok)}.bar.fc.l-medio{stroke:var(--mid)}.bar.fc.l-alto{stroke:var(--hi)}.bar.fc.l-nd{stroke:var(--nd)}
.susp{fill:var(--hi);opacity:.14}
.ax{font-size:10px;fill:var(--muted)}.ax-day{font-weight:700;fill:var(--fg)}.ax-medio{fill:var(--mid);font-weight:700}.ax-alto{fill:var(--hi);font-weight:700}
.tick{stroke:var(--line)}.daysep{stroke:var(--muted);stroke-width:.8;stroke-dasharray:2 3;opacity:.6}.nowl{stroke:var(--fg);stroke-width:1.2;stroke-dasharray:3 2;opacity:.7}.now-t{fill:var(--fg);font-weight:700}
.legend{display:grid;gap:6px;font-size:.78rem;color:var(--muted);margin-top:8px;line-height:1.4}
.legend p{margin:0;display:flex;flex-wrap:wrap;align-items:center;gap:3px 14px}.legend b{color:var(--fg);font-weight:650}
.legend span{display:inline-flex;align-items:center;gap:6px}
.cruces+.legend{justify-content:center;margin:10px 0 0}
.lg{width:12px;height:12px;border-radius:2px;display:inline-block;flex:none}.lg-past{background:#cfe3f5}
.lg-fc{background:rgba(207,227,245,.22);border:1.5px solid #cfe3f5}
.lg-linea{width:16px;height:0;border-top:2px dashed var(--mid);border-radius:0}
.lg-susp{background:var(--hi);opacity:.3}.tick-ok{color:var(--ok);font-weight:800;font-size:1.1rem}
.dot{width:10px;height:10px;border-radius:50%;display:inline-block;flex:none}
.d-bajo{background:var(--ok)}.d-medio{background:var(--mid)}.d-alto{background:var(--hi)}
.verdict small{font-weight:500;font-size:.82rem;opacity:.85}
.nf{font-size:.84rem}.nf th{font-size:.74rem;color:var(--muted)}.nf-ok{color:var(--ok)}.nf-mal{color:var(--hi)}
details summary{cursor:pointer;margin:8px 0;font-weight:600;font-size:.88rem}
.ops{list-style:none;padding:0;margin:8px 0;display:grid;grid-template-columns:repeat(auto-fit,minmax(190px,1fr));gap:10px}
.ops li{display:flex;gap:10px;align-items:center}.ops div{display:flex;flex-direction:column;line-height:1.25;font-size:.85rem}
.ops span{color:var(--muted);font-size:.78rem}.ops small{font-size:.78rem;margin-top:2px}
.donut{width:64px;height:64px;flex:none}.donut circle{fill:none;stroke-width:8}
.dn-bad{stroke:var(--hi)}.dn-ok{stroke:var(--ok)}.donut text{fill:var(--fg);font-size:13px;font-weight:750}
.episodes li{display:flex;flex-wrap:wrap;gap:2px 8px;align-items:baseline;border-left:3px solid var(--hi);padding-left:10px!important}
.episodes li span{color:var(--muted)}.episodes .dur{margin-left:auto}.episodes .ep-live{background:var(--hi-bg)}
.win{font-size:.85rem;margin:10px 0 0;font-weight:600}.win-ok{color:var(--ok)}
.wins{list-style:none;padding:0;margin:10px 0 0;display:grid;gap:6px}
.wins li{border-radius:10px;padding:7px 10px;font-size:.86rem}.wins .w-medio{background:var(--mid-bg);color:var(--mid)}.wins .w-alto{background:var(--hi-bg);color:var(--hi)}
.seg{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0}
.seg button{font:inherit;font-size:.85rem;font-weight:600;padding:8px 12px;border-radius:99px;border:1px solid var(--line);background:var(--bg);color:var(--fg);cursor:pointer}
.seg button[aria-pressed=true]{background:var(--brand);border-color:var(--brand);color:#04202e}
.best{font-weight:600;margin:6px 0 10px}
.cam-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(170px,1fr));gap:10px;margin:10px 0}
.cam-form label{display:grid;gap:4px;font-size:.8rem;color:var(--muted)}
.cam-form input{font:inherit;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:8px 10px;color-scheme:dark}
.cam-n{display:block;margin:8px 0;padding:10px 12px;border-radius:12px;font-weight:600}.cam-n b{font-size:1.5rem;margin-right:6px}
#cam-res .small{display:block;font-weight:400;color:var(--muted)}
.plan{list-style:none;padding:0;margin:0;display:grid;grid-template-columns:repeat(auto-fill,minmax(64px,1fr));gap:6px}
.plan li{border-radius:10px;padding:6px 4px;text-align:center;font-size:.78rem;line-height:1.2;font-variant-numeric:tabular-nums}
.plan li b{display:block;font-size:.95rem}.plan li.top{outline:2px solid var(--brand);outline-offset:1px}
.plan li.pday{grid-column:1/-1;text-align:left;padding:6px 2px 0;font-weight:700;font-size:.8rem;color:var(--muted)}
.plan-det summary{cursor:pointer;color:var(--muted);font-size:.85rem;padding:6px 0}
.plan li.pday::first-letter{text-transform:uppercase}
table{width:100%;border-collapse:collapse}th,td{text-align:left;padding:8px 6px;border-bottom:1px solid var(--line);font-variant-numeric:tabular-nums;vertical-align:middle}
th{font-size:.68rem;color:var(--muted);text-transform:uppercase;letter-spacing:.05em}
.pill{display:inline-block;border-radius:99px;padding:2px 9px;font-weight:700;font-size:.78rem}
.b-bajo{background:var(--ok-bg);color:var(--ok)}.b-medio{background:var(--mid-bg);color:var(--mid)}.b-alto{background:var(--hi-bg);color:var(--hi)}.b-nd{background:var(--nd-bg);color:var(--nd)}
.episodes,.method,.sponsors{list-style:none;padding:0;margin:8px 0}.episodes li,.method li,.sponsors li{padding:8px 0;border-bottom:1px solid var(--line);font-size:.88rem}
.live{color:var(--hi)}
@media print{*{-webkit-print-color-adjust:exact;print-color-adjust:exact}}
.heatwrap{overflow-x:auto}.tscroll{overflow-x:auto}.heat{border-collapse:separate;border-spacing:2px;min-width:420px}
.heat th{font-size:.6rem;padding:0 2px;border:0;text-transform:none}.heat td{height:16px;padding:0;border:0;border-radius:3px;background:color-mix(in srgb,var(--hi) calc(var(--a)*100%),var(--nd-bg))}
.progress{height:8px;background:var(--nd-bg);border-radius:99px;overflow:hidden;margin:12px 0 4px}.progress span{display:block;height:100%;background:linear-gradient(90deg,var(--brand),var(--brand2))}
.flota{background:linear-gradient(160deg,var(--card),var(--bg))}
.checks{padding-left:0;list-style:none;margin:10px 0}.checks li{padding:3px 0 3px 24px;position:relative;font-size:.9rem}
.checks li:before{content:"✓";position:absolute;left:4px;color:var(--ok);font-weight:800}
.offline{text-align:center;margin:0;border-radius:0}
.actions{display:flex;gap:8px;flex-wrap:wrap;margin:16px 0}
.avisos{display:flex;align-items:center;gap:12px;margin:12px 0;padding:12px 14px;border-radius:16px;min-height:48px;background:var(--card);border:1px solid var(--brand);color:var(--fg);text-decoration:none}
.avisos>span:nth-child(2){flex:1;display:grid}.avisos small{color:var(--muted);font-size:.78rem}
.btn{display:inline-block;padding:10px 14px;border-radius:12px;background:var(--card);border:1px solid var(--line);color:var(--fg);text-decoration:none;font-weight:650}
.btn.primary{background:var(--brand);border-color:var(--brand);color:#fff}.btn.wa{background:#25d366;border-color:#25d366;color:#06301a}
footer{margin:24px 0 8px;font-size:.78rem;color:var(--muted)}a{color:var(--brand)}
.proto{background:#ffd23f;color:#3a2a00;text-align:center;font-size:.8rem;line-height:1.35;padding:7px 16px}

/* ---- Estética fueguina: azul y naranja fluor de la bandera, navegación fija y secciones plegables ---- */
.snav{position:sticky;top:0;z-index:30;background:rgba(5,13,22,.9);backdrop-filter:blur(10px);-webkit-backdrop-filter:blur(10px);
  border-bottom:2px solid;border-image:linear-gradient(90deg,#1e85de 0,#1e85de 40%,#fff 50%,#ff8a1f 60%,#ff8a1f 100%) 1}
.snav .in{max-width:1400px;margin:0 auto;display:flex;gap:6px;padding:8px 12px;overflow-x:auto;scrollbar-width:none}
.snav .in::-webkit-scrollbar{display:none}
.snav a{flex:none;color:#cfe3f5;text-decoration:none;font-weight:650;font-size:.82rem;padding:7px 13px;border-radius:99px;border:1px solid transparent;white-space:nowrap}
.snav a:hover{border-color:rgba(46,168,255,.5);color:#fff}
.snav a.on{background:#ff8a1f;color:#1a0d00;box-shadow:0 0 14px rgba(255,138,31,.65)}
.snav a:focus-visible{outline:2px solid #2ea8ff;outline-offset:2px}
html{scroll-padding-top:56px}
details.sec>summary{list-style:none;cursor:pointer;display:flex;align-items:center;justify-content:space-between;gap:12px;margin:0;font-size:inherit;font-weight:inherit}
details.sec>summary::-webkit-details-marker{display:none}
details.sec>summary::after{content:"+";flex:none;width:30px;height:30px;border-radius:50%;display:grid;place-items:center;font-size:1.3rem;font-weight:700;line-height:1;
  color:#ff8a1f;border:1.5px solid #ff8a1f;box-shadow:0 0 10px rgba(255,138,31,.45);transition:transform .2s}
details.sec[open]>summary::after{content:"–";background:#ff8a1f;color:#1a0d00}
details.sec[open]>summary{margin-bottom:12px}
details.sec>summary:focus-visible{outline:2px solid #2ea8ff;outline-offset:4px;border-radius:8px}
.card>details.sec>summary h2::before{content:"";display:inline-block;width:5px;height:1em;margin-right:10px;vertical-align:-.12em;border-radius:3px;
  background:linear-gradient(#2ea8ff,#ff8a1f);box-shadow:0 0 10px rgba(46,168,255,.8)}
.card{border-color:rgba(46,168,255,.22)}
section.card:hover{border-color:rgba(46,168,255,.5)}
.info{border-left-color:#ff8a1f}.info b{color:#ff9d3d}
.avisos{border-color:#2ea8ff;box-shadow:0 0 18px -4px rgba(46,168,255,.6)}
.btn:hover{border-color:#2ea8ff}
.btn.primary{background:#ff8a1f;border-color:#ff8a1f;color:#1a0d00;box-shadow:0 0 16px rgba(255,138,31,.5)}
.progress span{background:linear-gradient(90deg,#2ea8ff,#ff8a1f)}
.heat td{background:color-mix(in srgb,#ff8a1f calc(var(--a)*100%),var(--nd-bg))}
.seg button[aria-pressed=true]{background:#2ea8ff;border-color:#2ea8ff;color:#021524;box-shadow:0 0 12px rgba(46,168,255,.6)}
.plan li.top{outline-color:#ff8a1f}
section.hoy>h2{margin:0 0 10px;padding-top:6px;font-size:1.05rem;color:#ffb366}
@media (min-width:1024px){section.hoy>h2{font-size:1.3rem}}
.lista-viaje{list-style:none;padding:0;margin:6px 0;display:grid;gap:6px}
.lista-viaje li{display:flex}.lista-viaje label{flex:1;display:flex;gap:10px;align-items:flex-start;padding:9px 12px;border-radius:12px;background:var(--bg);cursor:pointer;font-size:.92rem}
.lista-viaje input{width:20px;height:20px;flex:none;margin-top:1px;accent-color:#ff8a1f}
.lista-viaje input:checked+span{color:var(--muted);text-decoration:line-through}
details.faq{border-bottom:1px solid var(--line)}details.faq summary{padding:11px 0;margin:0;font-size:.95rem}
details.faq[open] summary{color:#ff9d3d}details.faq p{margin:0 0 12px}
@media (min-width:1024px){.lista-viaje{grid-template-columns:repeat(2,1fr)}}
.migas{margin:0 0 10px;font-size:.85rem;color:var(--muted)}.migas a{color:#ff9d3d}
a.ver-mas{display:inline-block;margin-top:12px;font-weight:700;color:#ff9d3d;text-decoration:none}a.ver-mas:hover{text-decoration:underline}
.otros-lista{list-style:none;padding:0;margin:8px 0 0;display:flex;flex-wrap:wrap;gap:8px}
.otros-lista a{display:inline-block;padding:9px 14px;border-radius:99px;border:1px solid #2ea8ff;color:#e7eef5;text-decoration:none;font-weight:650}
.otros-lista a:hover{background:#2ea8ff;color:#021524}
@media (min-width:700px){.vistazo.uno{grid-template-columns:1fr}}
@media (min-width:1024px){.cruces.uno{grid-template-columns:minmax(0,1fr)}}
@media (min-width:1024px){main>.wrap.uno{max-width:900px;margin-left:auto;margin-right:auto;width:100%}}
.emb-que{margin:0 0 14px;padding:12px 14px;border-radius:12px;background:var(--bg);border-left:4px solid #ff8a1f}
.emb-que p{margin:0 0 8px}.emb-pasos{margin:0 0 8px;padding-left:22px;display:grid;gap:4px}.emb-pasos li::marker{color:#ff8a1f;font-weight:800}
.emb-cod{display:grid;gap:4px;margin:12px 0 8px;font-size:.8rem;color:var(--muted)}
.sec.plano>h2{margin:0 0 12px}
.cruces.uno .chartbox{max-width:720px;margin-left:auto;margin-right:auto}
.hoy-comun{margin:-4px 0 12px;color:var(--muted);font-size:.95rem}
.hero.compacto .now{margin-top:6px}
@media (min-width:1024px){.hero.compacto{padding-bottom:84px}.hero.compacto .upd{margin-top:8px}}
.card>.sec.plano>h2::before{content:"";display:inline-block;width:5px;height:1em;margin-right:10px;vertical-align:-.12em;border-radius:3px;
  background:linear-gradient(#2ea8ff,#ff8a1f);box-shadow:0 0 10px rgba(46,168,255,.8)}
.atajos{display:grid;grid-template-columns:1fr 1fr;gap:10px;margin:14px 0}
.atajos>a{display:flex;align-items:center;gap:12px;padding:14px;border-radius:14px;text-decoration:none;color:var(--fg);margin:0;min-height:76px;
  background:linear-gradient(160deg,rgba(18,40,60,.96),rgba(8,20,32,.98));border:1px solid rgba(46,168,255,.4);border-bottom:3px solid #ff8a1f}
.atajos>a:hover{border-color:#2ea8ff;transform:translateY(-2px)}
.atajos>a:focus-visible{outline:3px solid #2ea8ff;outline-offset:2px}
.atajos .ico{font-size:1.7rem;line-height:1;flex:none}.atajos .tx{display:grid;gap:2px;min-width:0}
.atajos b{font-size:1rem}.atajos small{color:var(--muted);font-size:.78rem;line-height:1.3}
.atajos>.avisos,.atajos>.envivo{grid-column:1/-1}
.atajos>.avisos{border-bottom:3px solid #ff8a1f}
@media (min-width:700px){
  .atajos{grid-template-columns:repeat(2,minmax(0,1fr));gap:16px}
  .atajos>.avisos,.atajos>.envivo{grid-column:auto}
  .atajos>a:last-child:nth-child(odd){grid-column:1/-1}
  .atajos .ev-mapa{width:96px;height:56px}
}
@media (min-width:1024px){
  .atajos{grid-template-columns:repeat(3,minmax(0,1fr))}
  .atajos>a:last-child:nth-child(odd){grid-column:auto}
  .atajos>a:last-child:nth-child(3n+1){grid-column:1/-1}
  .atajos>a:last-child:nth-child(3n+2){grid-column:span 2}
}
@media (min-width:1024px){.atajos{gap:24px;margin:0 0 24px}.atajos>a{min-height:92px;padding:18px 22px;border-radius:20px}}
.mas-lista{list-style:none;padding:0;margin:8px 0 0;display:grid;gap:8px}
.mas-lista a{display:block;padding:10px 14px;border-radius:12px;border:1px solid var(--line);color:var(--fg);text-decoration:none;font-weight:650}
.mas-lista a{display:flex;align-items:center;gap:12px}
.mas-lista .ico{font-size:1.5rem;line-height:1;flex:none}.mas-lista .tx{display:grid;gap:2px;min-width:0}
.mas-lista a small{display:block;font-weight:400;color:var(--muted);font-size:.8rem}
.mas-lista a:hover{border-color:#2ea8ff}
@media (min-width:700px){.mas-lista{grid-template-columns:1fr 1fr}.mas-lista li:last-child:nth-child(odd){grid-column:1/-1}}
@media (min-width:1024px){
  main>section#zarpes,main>section#mas-info{align-self:stretch}
  #mas-info:not(.ancha){display:flex;flex-direction:column}
  #mas-info:not(.ancha) .mas-lista{flex:1;grid-template-columns:1fr;grid-auto-rows:1fr}
  #mas-info:not(.ancha) .mas-lista li:last-child:nth-child(odd){grid-column:auto}
  #mas-info:not(.ancha) .mas-lista a{height:100%}
  #mas-info.ancha{grid-column:1/-1}.ancha .mas-lista{grid-template-columns:repeat(5,1fr)}
  .ancha .mas-lista li:last-child:nth-child(odd){grid-column:auto}
}
.gsus{width:100%;height:auto;display:block;margin:6px 0}
.gsus text{fill:var(--muted);font-size:10px}.gsus .gl{stroke:var(--line);stroke-width:1}
.gsus-leyenda{list-style:none;padding:0;margin:6px 0;display:flex;flex-wrap:wrap;gap:6px 16px;font-size:.82rem}
.gsus-leyenda i{display:inline-block;width:11px;height:11px;border-radius:3px;margin-right:6px;vertical-align:-1px}
.prox{display:grid;gap:10px;margin:4px 0 14px;padding:14px;border-radius:14px;border:1px solid rgba(46,168,255,.35);
  background:linear-gradient(160deg,rgba(18,40,60,.9),rgba(8,20,32,.95))}
.prox-ruta{display:grid;grid-template-columns:auto 1fr auto;align-items:center;gap:10px;font-weight:650;font-size:.9rem}
.prox-linea{position:relative;height:26px;border-bottom:2px dashed rgba(46,168,255,.55)}
.prox-linea i{position:absolute;left:0;bottom:-6px;font-style:normal;font-size:1.5rem;line-height:1;transition:left 2.5s ease-in-out;filter:drop-shadow(0 0 6px rgba(46,168,255,.7))}
.prox.zarpo .prox-linea i{left:calc(50% - 12px)}
.prox.parado .prox-linea{border-bottom-color:rgba(255,107,120,.6)}.prox.parado .prox-linea i{filter:grayscale(1);opacity:.6}
.prox-reloj{display:flex;flex-wrap:wrap;align-items:baseline;gap:4px 14px}
.prox-reloj b{font-size:2rem;font-weight:800;letter-spacing:-.02em;color:#ff9d3d;text-shadow:0 0 18px rgba(255,138,31,.5);font-variant-numeric:tabular-nums}
.prox.parado .prox-reloj b{color:var(--hi);text-shadow:none;font-size:1.4rem}
.prox-reloj small{color:var(--muted);font-size:.8rem}
@media (prefers-reduced-motion:reduce){.prox-linea i{transition:none}}
.snav a[aria-current=page]{background:#ff8a1f;color:#1a0d00;box-shadow:0 0 14px rgba(255,138,31,.65)}
.emb-cod textarea{font:12px/1.4 ui-monospace,Consolas,monospace;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:8px 10px;resize:vertical}
.cam-form select{font:inherit;color:var(--fg);background:var(--bg);border:1px solid var(--line);border-radius:10px;padding:8px 10px}
@media (max-width:1023px){.card{padding:14px}.vistazo em{font-size:1.15rem}}
.clock b{text-shadow:0 0 28px rgba(46,168,255,.75)}
.clock .date{color:#ffb366;font-weight:650}
.hero .beta{color:#ff9d3d;border-color:#ff8a1f;box-shadow:0 0 10px rgba(255,138,31,.5)}
h1{text-shadow:0 0 22px rgba(46,168,255,.55)}
@media (min-width:1024px){main>section.card{align-self:start}}
"""

JS = """
(function(){var OFF=%(offset)d*3600e3,D=['domingo','lunes','martes','miércoles','jueves','viernes','sábado'],
M=['enero','febrero','marzo','abril','mayo','junio','julio','agosto','septiembre','octubre','noviembre','diciembre'];
function p2(n){return('0'+n).slice(-2)}
var c=document.getElementById('clk'),cs=document.getElementById('clk-s'),cd=document.getElementById('clk-date');
function tick(){var t=new Date(Date.now()+OFF);c.textContent=p2(t.getUTCHours())+':'+p2(t.getUTCMinutes());cs.textContent=p2(t.getUTCSeconds());
cd.textContent=D[t.getUTCDay()]+' '+t.getUTCDate()+' de '+M[t.getUTCMonth()];
document.querySelectorAll('[data-ago]').forEach(function(e){var m=Math.max(0,Math.round((Date.now()-Date.parse(e.dataset.ago))/6e4));
e.textContent=m<60?m+' min':Math.floor(m/60)+' h '+p2(m%%60)+' min'});setTimeout(tick,1000-Date.now()%%1000)}
if(c)tick();
var cartel=document.getElementById('atrasado');if(cartel&&(Date.now()-Date.parse(cartel.dataset.ts))/6e4>+cartel.dataset.maxMin)cartel.hidden=false;
var el=document.getElementById('plan-data');if(!el)return;var d=JSON.parse(el.textContent);
var H=3600e3,btns=document.querySelectorAll('#planificador .seg button'),grid=document.getElementById('plan-grid'),best=document.getElementById('plan-best'),det=document.getElementById('plan-det');
function lvl(p){for(var i=0;i<d.levels.length;i++)if(p>=d.levels[i][0])return d.levels[i][1];return'bajo'}
function hhmm(ms){var t=new Date(ms+d.offset*H);return p2(t.getUTCHours())+':'+p2(t.getUTCMinutes())}
function at(ms){var b=null,bd=1/0;d.hours.forEach(function(h){var x=Math.abs(h[0]-ms);if(x<bd){bd=x;b=h}});return bd<=H?b[1]:null}
function show(i){btns.forEach(function(b,j){b.setAttribute('aria-pressed',j===i)});var drive=d.origins[i][1]*H;
var start=Math.ceil(Date.now()/H)*H,opts=[];for(var k=0;k<24;k++){var dep=start+k*H,p=at(dep+drive);if(p!==null)opts.push([dep,p])}
if(!opts.length){best.textContent='Sin pronóstico para ese horario.';grid.innerHTML='';det.hidden=true;return}
det.hidden=false;
var top=opts.reduce(function(a,b){return b[1]<a[1]-0.02?b:a});
var mx=opts.reduce(function(a,o){return Math.max(a,o[1])},0),calm=lvl(mx)==='bajo';det.open=!calm;
if(calm)best.innerHTML='Todo tranquilo: saliendo desde '+d.origins[i][0]+' en cualquier momento de las próximas '+opts.length+' h, la probabilidad de suspensión no pasa de '+Math.max(1,Math.round(mx*100))+' %%. Salí cuando te quede cómodo.';
else best.innerHTML='Mejor salida desde '+d.origins[i][0]+': <b>'+dia(top[0])+' '+hhmm(top[0])+'</b> · llegás ~'+hhmm(top[0]+drive)+' · prob. de suspensión '+Math.round(top[1]*100)+' %%';
var html='',prev=null;opts.forEach(function(o){var k=dnum(o[0]);if(k!==prev){html+='<li class="pday">'+dia(o[0])+'</li>';prev=k}
html+='<li class="b-'+lvl(o[1])+(o===top?' top':'')+'" title="Llegada ~'+hhmm(o[0]+drive)+'"><b>'+hhmm(o[0])+'</b>'+Math.round(o[1]*100)+' %%</li>'});grid.innerHTML=html}
// Día local (hoy / mañana / nombre) de una hora: la mejor salida puede ser al día siguiente.
function dnum(ms){return Math.floor((ms+d.offset*H)/864e5)}
function dia(ms){var k=dnum(ms)-dnum(Date.now());return k===0?'hoy':k===1?'mañana':['domingo','lunes','martes','miércoles','jueves','viernes','sábado'][new Date(ms+d.offset*H).getUTCDay()]}
btns.forEach(function(b,i){b.addEventListener('click',function(){show(i)})});show(0)})();
"""


# Acceso a la pantalla "Ferris en vivo" (paginas/en-vivo/, se publica en en-vivo/).
# Mini animación: una barcaza zarpa, cruza, gira y vuelve entre las dos rampas.
ENVIVO = """<a class="envivo{parado}" id="envivo" href="en-vivo/index.html">
  <span class="ev-mapa" aria-hidden="true">
    <span class="ev-linea"></span><span class="ev-rampa a"></span><span class="ev-rampa b"></span>
    <svg class="ev-barco" viewBox="0 0 26 66"><path d="M5.5 1.5h15l-1.2 8h-12.6z" fill="#9AA7B4"/>
      <path d="M3.2 8.5h19.6a2 2 0 0 1 2 2v49a4 4 0 0 1-4 4H5.2a4 4 0 0 1-4-4v-49a2 2 0 0 1 2-2z" fill="#F59E42" stroke="#0A1826"/>
      <rect x="3.6" y="10.4" width="18.8" height="33" rx="1" fill="#AEB9C4"/>
      <rect x="5" y="12" width="6.4" height="14" rx=".9" fill="#E9EEF3"/><rect x="14.6" y="12.6" width="6" height="8" rx="1.6" fill="#C8453F"/>
      <rect x="14.6" y="22.6" width="6" height="8" rx="1.6" fill="#3F7FC4"/>
      <rect x="4.6" y="45" width="16.8" height="13.6" rx="1.8" fill="#F3F6F9"/><rect x="6.6" y="45.6" width="12.8" height="1.5" fill="#1E2C3A"/></svg>
  </span>
  <span class="ev-txt"><span class="ev-vivo"><i></i>{etiqueta}</span>
    <b>Ver ferris en vivo</b>
    <small>Los 3 cruces en el mapa: zarpe, cruce y atraque.</small></span>
  <span class="ev-flecha" aria-hidden="true">→</span>
</a>"""

ENVIVO_JS = """/* Si esta página se abrió como archivo (file://), la pantalla En vivo no puede cargar en el mismo
   lugar: se va directo al sitio publicado, donde sí funciona. */
if (location.protocol === "file:") document.getElementById("envivo").href = "https://c-couto.github.io/Corredor_Austral/en-vivo/";"""

ENVIVO_CSS = """
.envivo{display:flex;align-items:center;gap:14px;margin:12px 0;padding:12px 14px;border-radius:16px;text-decoration:none;color:#EAF1F7;
background:radial-gradient(120% 160% at 0 0,#123a5e 0,#0B2C4B 45%,#0A1826 100%);border:1px solid rgba(245,158,66,.45);
box-shadow:0 0 0 1px rgba(245,158,66,.08),0 10px 30px rgba(245,158,66,.12)}
.envivo:hover{border-color:#F59E42}
.ev-mapa{position:relative;flex:none;width:118px;height:62px;border-radius:12px;overflow:hidden;
background:repeating-linear-gradient(115deg,rgba(170,212,245,.07) 0 2px,transparent 2px 11px),#0B2C4B;border:1px solid rgba(169,188,205,.18)}
.ev-linea{position:absolute;left:12px;right:12px;top:50%;border-top:1.5px dashed rgba(169,188,205,.45)}
.ev-rampa{position:absolute;top:50%;width:7px;height:7px;margin-top:-3.5px;border-radius:50%;background:#0A1826;border:1.5px solid #EAF1F7}
.ev-rampa.a{left:6px}.ev-rampa.b{right:6px}
.ev-barco{position:absolute;top:50%;width:11px;height:28px;margin-top:-14px;left:10px;filter:drop-shadow(0 1px 2px rgba(0,0,0,.6));
animation:ev-cruce 12s ease-in-out infinite}
@keyframes ev-cruce{0%,10%{left:10px;transform:rotate(90deg)}44%,52%{left:calc(100% - 21px);transform:rotate(90deg)}
58%{left:calc(100% - 21px);transform:rotate(270deg)}92%,96%{left:10px;transform:rotate(270deg)}100%{left:10px;transform:rotate(450deg)}}
.ev-txt{display:grid;gap:1px;min-width:0;flex:1}
.ev-txt b{font-size:1.05rem}.ev-txt small{font-size:.76rem;color:#A9BCCD}
.ev-vivo{display:inline-flex;align-items:center;gap:6px;font-size:.64rem;font-weight:800;letter-spacing:.1em;color:#FFC27A}
.ev-vivo i{width:7px;height:7px;border-radius:50%;background:#FF4D5E;box-shadow:0 0 0 0 rgba(255,77,94,.6);animation:ev-late 1.6s infinite}
@keyframes ev-late{70%{box-shadow:0 0 0 6px rgba(255,77,94,0)}100%{box-shadow:0 0 0 0 rgba(255,77,94,0)}}
.ev-flecha{font-size:1.3rem;color:#F59E42;flex:none}
.envivo.parado .ev-barco,.envivo.parado .ev-vivo i{animation:none}.envivo.parado .ev-vivo i{background:#9AA7B4}
@media (prefers-reduced-motion:reduce){.ev-barco,.ev-vivo i{animation:none}}
"""


def _datos_atrasados(snap: Snapshot, now: datetime) -> str:
    """Cartel "Datos atrasados": si el dato más viejo (clima o TABSA) pasa de 90 min.

    Se decide al generar la página y otra vez en el navegador (la página puede quedar abierta
    horas o la recolección puede haberse cortado): por eso va siempre, oculta, con la hora del dato.
    """
    fechas = [t for t in (snap.latest, snap.tabsa_latest) if t]
    if not fechas:
        return ""
    mas_viejo = min(fechas)
    minutos = (now - mas_viejo).total_seconds() / 60
    visible = "" if minutos > config.CLIMA_ATRASADO_MIN else " hidden"
    return (f'<div class="alert" id="atrasado" role="status" data-ts="{format_ts(mas_viejo)}" '
            f'data-max-min="{config.CLIMA_ATRASADO_MIN}"{visible}>⚠️ <b>Datos atrasados.</b> El último dato es de hace '
            f'<span data-ago="{format_ts(mas_viejo)}">{fmt_duration(now - mas_viejo)}</span>. '
            'Puede no reflejar la situación actual: confirmá con TABSA.</div>')


# El atributo "download" no alcanza (el celular abre la imagen en vez de bajarla). En el celular se abre el menú
# de compartir con la imagen adjunta (ahí se elige WhatsApp); en la compu (aunque el navegador sepa compartir) se baja el archivo. Si algo falla,
# queda el enlace común, que abre la imagen.
GUIA_JS = """
(function(){var ul=document.getElementById('lista-viaje');if(!ul)return;var K='corredor-lista-v1',st={},out=document.getElementById('lista-estado');
try{st=JSON.parse(localStorage.getItem(K)||'{}')}catch(e){}
var cb=ul.querySelectorAll('input');
function resumen(){var n=0;cb.forEach(function(c){if(c.checked)n++});out.textContent=n===cb.length?'¡Todo listo para salir!':n+' de '+cb.length+' tildados'}
cb.forEach(function(c){c.checked=!!st[c.dataset.k];c.addEventListener('change',function(){st[c.dataset.k]=c.checked;
try{localStorage.setItem(K,JSON.stringify(st))}catch(e){}resumen()})});resumen()})();
"""

TARJETA_JS = """
(function(){var b=document.getElementById('btn-img');if(!b)return;
b.addEventListener('click',function(e){
  e.preventDefault();
  fetch('tarjeta.jpg').then(function(r){return r.blob();}).then(function(blob){
    var f=new File([blob],'corredor-austral.jpg',{type:'image/jpeg'});
    if(/Android|iPhone|iPad|iPod/i.test(navigator.userAgent)&&navigator.canShare&&navigator.canShare({files:[f]})){
      return navigator.share({files:[f],title:'Corredor Austral'}).catch(function(err){
        if(err&&err.name==='AbortError')return;throw err;});}
    var u=URL.createObjectURL(blob),a=document.createElement('a');
    a.href=u;a.download='corredor-austral.jpg';document.body.appendChild(a);a.click();a.remove();
    setTimeout(function(){URL.revokeObjectURL(u);},4000);
  }).catch(function(){window.location.href='tarjeta.jpg';});
});})();
"""


# App instalable (ver corredor/pwa.py): registra el service worker, ofrece instalar y avisa sin conexión.
PWA_JS = """(function(){
var off=document.getElementById('offline');
function red(){if(off)off.hidden=navigator.onLine!==false}
addEventListener('online',red);addEventListener('offline',red);red();
/*BARRA_APP*/
(function(){var st=navigator.standalone||matchMedia('(display-mode: standalone)').matches;if(!st)return;
var ini=new URL('__INICIO__',location.href),aqui=location.pathname.replace(/index\\.html$/,''),casa=aqui===ini.pathname.replace(/index\\.html$/,'');
var css=document.createElement('style');css.textContent='.barra-app{position:fixed;left:12px;bottom:calc(14px + env(safe-area-inset-bottom));z-index:60;display:flex;gap:8px}'
+'.barra-app a,.barra-app button{display:inline-flex;align-items:center;gap:6px;min-height:44px;padding:0 16px;border-radius:22px;border:1px solid rgba(255,255,255,.22);'
+'background:rgba(8,22,36,.92);color:#fff;font:600 .92rem system-ui,sans-serif;text-decoration:none;box-shadow:0 4px 18px rgba(0,0,0,.45);cursor:pointer}'
+'.barra-app svg{width:18px;height:18px}';document.head.appendChild(css);
var b=document.createElement('div');b.className='barra-app';b.setAttribute('role','navigation');b.setAttribute('aria-label','Moverse por la app');
if(!casa){var v=document.createElement('button');v.type='button';
v.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M15 5l-7 7 7 7"/></svg>Volver';
v.addEventListener('click',function(){if(history.length>1)history.back();else location.href=ini.href});b.appendChild(v);
var h=document.createElement('a');h.href=ini.href;
h.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M4 11l8-7 8 7v9h-5v-6H9v6H4z"/></svg>Inicio';b.appendChild(h)}
else{var r=document.createElement('button');r.type='button';
r.innerHTML='<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M20 12a8 8 0 1 1-2.3-5.7M20 4v4h-4"/></svg>Actualizar';
r.addEventListener('click',function(){location.reload()});b.appendChild(r)}
document.body.appendChild(b)})();
var t0=Date.now();
function fresco(){if(document.visibilityState==='visible'&&navigator.onLine!==false&&Date.now()-t0>3e5)location.reload()}
document.addEventListener('visibilitychange',fresco);addEventListener('pageshow',fresco);addEventListener('online',fresco);
addEventListener('focus',fresco);setInterval(fresco,6e4);
if('serviceWorker' in navigator&&/^https?:/.test(location.protocol))navigator.serviceWorker.register('sw.js').catch(function(){});
function abrir(){var t=location.hash&&document.getElementById(location.hash.slice(1));
var d=t&&t.querySelector('details.sec');if(d)d.open=true}
addEventListener('hashchange',abrir);abrir();
var btn=document.getElementById('btn-app'),ev=null;
addEventListener('beforeinstallprompt',function(e){e.preventDefault();ev=e;if(btn)btn.hidden=false});
if(btn)btn.addEventListener('click',function(){if(!ev)return;ev.prompt();ev.userChoice.finally(function(){ev=null;btn.hidden=true})});
addEventListener('appinstalled',function(){if(btn)btn.hidden=true});
var ios=/iPhone|iPad|iPod/i.test(navigator.userAgent),standalone=navigator.standalone||matchMedia('(display-mode: standalone)').matches;
var h=document.getElementById('hint-ios');if(h&&ios&&!standalone)h.hidden=false;
})();
"""


def _guia(snap: Snapshot) -> str:
    """Guía "Antes de cruzar": lista para tildar, preguntas frecuentes y enlaces oficiales."""
    lista = "".join(f'<li><label><input type="checkbox" data-k="{k}"> <span>{escape(t)}</span></label></li>'
                    for k, t in guia.LISTA)
    preguntas = "".join(f'<details class="faq" id="faq-{p.id}"><summary>{escape(p.pregunta)}</summary>'
                        f'<p class="small">{escape(p.respuesta)}</p></details>' for p in guia.preguntas(snap))
    enlaces = "".join(f'<li><a href="{escape(u)}" rel="noopener">{escape(n)}</a> <span class="muted small">· {escape(d)}</span></li>'
                      for n, u, d in guia.ENLACES)
    return f"""
<section class="card" id="antes-de-cruzar">
  <details class="sec"><summary><h2>Antes de cruzar</h2></summary>
  <p class="muted small">Lo que tenés que llevar y saber para viajar a Tierra del Fuego por tierra. Es una guía general:
  las reglas las fijan las autoridades y cambian, así que confirmalas en las fuentes oficiales (abajo). Revisada el {guia.REVISION}.</p>
  <h3>Tu lista de viaje</h3>
  <ul class="lista-viaje" id="lista-viaje">{lista}</ul>
  <p class="muted small" id="lista-estado" aria-live="polite"></p>
  <h3>Preguntas frecuentes</h3>
  {preguntas}
  <h3>Fuentes oficiales</h3>
  <ul class="method">{enlaces}</ul>
  </details>
</section>"""


def _jsonld(datos: dict) -> str:
    """Datos estructurados para Google en un <script>. ("</" se escapa para que nada cierre el script antes de tiempo.)
    Va en una función aparte: Python 3.10 no acepta una barra invertida dentro de una f-string."""
    texto = json.dumps(datos, ensure_ascii=False).replace("</", "<\\/")
    return f'<script type="application/ld+json">{texto}</script>'


def _seo(snap: Snapshot, tarjeta: bool, ruta: str | None = None, pagina: str | None = None) -> str:
    """Título, descripción y datos estructurados para buscadores y para compartir en redes."""
    texto = (PAGINAS[pagina]["desc"] if pagina else
             resumen_hoy.meta_description_ruta(snap, ruta) if ruta else resumen_hoy.meta_description(snap))
    desc = escape(texto, quote=True)
    base = config.SITE_URL.rstrip("/") + "/" if config.SITE_URL else ""
    url = base + (pagina + "/" if pagina else RUTA_SLUG[ruta] + "/" if ruta else "")
    canon = f'<link rel="canonical" href="{escape(url)}">' if url else ""
    og_url = f'<meta property="og:url" content="{escape(url)}">' if url else ""
    datos = {"@context": "https://schema.org", "@type": "WebApplication", "name": "Corredor Austral",
             "description": texto, "inLanguage": "es",
             "applicationCategory": "TravelApplication", "operatingSystem": "Web",
             "areaServed": "Estrecho de Magallanes (Primera Angostura, Río Verde, Punta Arenas–Porvenir)",
             "offers": {"@type": "Offer", "price": "0", "priceCurrency": "ARS"}}
    if url:
        datos["url"] = url
    extra = []
    if ruta or pagina:   # una página dentro del sitio (de un cruce o de una herramienta), con migas de pan
        nombre = PAGINAS[pagina]["nombre"] if pagina else snap.route(ruta).name
        datos = {"@context": "https://schema.org", "@type": "WebPage", "name": _titulo(ruta, pagina), "description": texto,
                 "inLanguage": "es", "isPartOf": {"@type": "WebSite", "name": "Corredor Austral"}, **({"url": url} if url else {})}
        if base:
            extra.append({"@context": "https://schema.org", "@type": "BreadcrumbList", "itemListElement": [
                {"@type": "ListItem", "position": 1, "name": "Corredor Austral", "item": base},
                {"@type": "ListItem", "position": 2, "name": nombre, "item": url}]})
    return (f'<meta name="description" content="{desc}">{canon}<meta name="robots" content="index,follow,max-image-preview:large">'
            f'<meta property="og:type" content="website"><meta property="og:locale" content="es_AR">'
            f'<meta property="og:site_name" content="Corredor Austral">{og_url}'
            f'<meta property="og:title" content="{escape(_titulo(ruta, pagina), quote=True)}">'
            f'<meta property="og:description" content="{desc}">'
            f'<meta name="twitter:card" content="{"summary_large_image" if tarjeta else "summary"}">'
            + "".join(_jsonld(d) for d in (datos, *([guia.faq_jsonld(snap)] if pagina == "antes-de-cruzar" else []), *extra)))


RUTA_SLUG = {"primera_angostura": "primera-angostura", "punta_arenas_porvenir": "punta-arenas-porvenir",
             "rio_verde": "rio-verde"}
EMBED_SLUGS = {**RUTA_SLUG, "todos": "todos"}   # /embed/<cruce>/ y /embed/todos/
# Cómo busca la gente cada cruce (va en el título de su página).
RUTA_TITULO = {"primera_angostura": "Estado de la barcaza Primera Angostura hoy",
               "punta_arenas_porvenir": "Estado del ferry Punta Arenas–Porvenir hoy y próximos zarpes",
               "rio_verde": "Estado de la barcaza Río Verde hoy"}


# Páginas propias de cada herramienta: clave = carpeta (/a-que-hora-salgo/). La portada queda corta y cada
# herramienta vive en su página. "nav" = texto en la barra; "id" = la sección que muestra.
PAGINAS = {
    "a-que-hora-salgo": {"id": "planificador", "nav": "¿A qué hora salgo?", "nombre": "¿A qué hora salgo?",
        "titulo": "¿A qué hora salgo? Mejor hora para cruzar Primera Angostura",
        "desc": "Elegí desde dónde salís y mirá a qué hora conviene llegar al cruce: probabilidad de suspensión por viento hora por hora, con el pronóstico de las próximas 48 horas."},
    "antes-de-cruzar": {"id": "antes-de-cruzar", "nav": "Antes de cruzar", "nombre": "Antes de cruzar",
        "titulo": "Antes de cruzar a Tierra del Fuego: lista de viaje y preguntas frecuentes",
        "desc": "Lista para tildar y preguntas frecuentes para cruzar el Estrecho de Magallanes por tierra: documentos, vehículo, menores, mascotas, horarios y fuentes oficiales."},
    "historial": {"id": "historial", "nav": "Historial", "nombre": "Historial de suspensiones",
        "titulo": "Historial de suspensiones de los cruces del Estrecho de Magallanes",
        "desc": "Cuándo se suspendió cada cruce, cuánto duró y qué días y horas son los peores. Lo que TABSA no guarda, lo guardamos nosotros cada 30 minutos."},
    "como-nos-fue": {"id": "como-nos-fue", "nav": "Cómo nos fue", "nombre": "Cómo nos fue",
        "titulo": "Cómo nos fue: nuestras predicciones contra lo que hizo TABSA",
        "desc": "Comparamos lo que predijimos (ahora, a 3, 12 y 24 horas) con lo que TABSA hizo de verdad, cruce por cruce y con los errores incluidos."},
    "metodo": {"id": "metodo", "nav": "Método", "nombre": "Cómo calculamos la probabilidad",
        "titulo": "Cómo calculamos la probabilidad de suspensión de un cruce",
        "desc": "Qué datos usamos (viento, ráfagas y dirección), cómo se calcula la probabilidad de que TABSA suspenda un cruce y qué tan confiable es."},
    "camion": {"id": "camion", "nav": "Camión", "nombre": "Camión",
        "titulo": "Camión a Tierra del Fuego: ¿llego a tiempo para cruzar?",
        "desc": "Si un camión sale de Buenos Aires, ¿llega a tiempo a Punta Delgada con el cruce funcionando? Estimación según el pronóstico (beta)."},
    "semaforo": {"id": "para-tu-web", "nav": "Semáforo para tu web", "nombre": "Semáforo para tu web",
        "titulo": "Semáforo del cruce para incrustar en tu web",
        "desc": "Copiá un código y mostrá el estado de los cruces del Estrecho, siempre actualizado, en la web de tu hotel, agencia o negocio. Gratis y sin registro."},
    "plan-flota": {"id": "flota", "nav": "Plan Flota", "nombre": "Plan Flota",
        "titulo": "Plan Flota: avisos de cruce para transportistas",
        "desc": "Para empresas de transporte que cruzan a Tierra del Fuego: avisos cuando cambia el estado de tu ruta, planificador de salidas e informe mensual."},
}
# Atajos que se ven en la barra superior (el resto se llega desde la portada).
NAV_PAGINAS = ("a-que-hora-salgo", "antes-de-cruzar", "historial", "como-nos-fue", "metodo")


def _titulo(ruta: str | None, pagina: str | None = None) -> str:
    if pagina:
        return f"{PAGINAS[pagina]['titulo']} · Corredor Austral"
    return f"{RUTA_TITULO[ruta]} · Corredor Austral" if ruta else TITULO_SEO


_SEC_ABRE = re.compile(r'<details class="sec"(?: open)?><summary><h2>(.*?)</h2></summary>', re.S)


def _plano(html: str) -> str:
    """Saca el plegado de una sección: el título queda fijo y el contenido siempre a la vista."""
    m = _SEC_ABRE.search(html)
    if not m:
        return html
    html = html[:m.start()] + f'<div class="sec plano"><h2>{m.group(1)}</h2>' + html[m.end():]
    i = html.rfind("</details>")
    return html[:i] + "</div>" + html[i + len("</details>"):]


def _paginas_disponibles(snap: Snapshot, res: list) -> set[str]:
    """Las páginas que tienen algo que mostrar: el planificador y el camión necesitan pronóstico, y "Cómo nos
    fue" necesita predicciones ya comparadas (`res` = resultados.calcular)."""
    st = snap.route(config.PLANNER_ROUTE)
    con_pronostico = bool(st and st.hours)
    return {k for k in PAGINAS
            if (k not in ("a-que-hora-salgo", "camion") or con_pronostico)
            and (k != "como-nos-fue" or any(r.resumen for r in res))}


TITULO_SEO = "Estado de la barcaza hoy: Primera Angostura, Río Verde y Porvenir · Corredor Austral"


def _nav(snap: Snapshot, pre: str, actual: str | None, hay: set[str]) -> str:
    """Barra fija: lleva a cada página (la actual va marcada). Antes eran saltos dentro de una sola página."""
    items = [("inicio", pre or "./", "Inicio")]
    items += [(k, f"{pre}{k}/", PAGINAS[k]["nav"]) for k in NAV_PAGINAS[:1] if k in hay]
    if snap.sailings:
        items.append(("zarpes", f"{pre}#zarpes", "Zarpes"))
    items += [(k, f"{pre}{k}/", PAGINAS[k]["nav"]) for k in NAV_PAGINAS[1:] if k in hay]
    aqui = ' aria-current="page"'
    links = "".join(f'<a href="{escape(h)}"{aqui if k == actual else ""}>{escape(t)}</a>' for k, h, t in items)
    return f'<nav class="snav" aria-label="Secciones"><div class="in">{links}</div></nav>'


def _atajos(snap: Snapshot, pre: str, hay: set[str], extra: str = "") -> str:
    """Los botones grandes de la portada: lo que más se usa, a un toque. `extra` = los avisos de Telegram y
    el acceso a En vivo, que van en la misma grilla para que todos los cuadros sean del mismo tamaño."""
    botones = [("a-que-hora-salgo", "⏱️", "¿A qué hora salgo?", "La mejor hora para cruzar", f"{pre}a-que-hora-salgo/"),
               ("antes-de-cruzar", "🧳", "Antes de cruzar", "Lista de viaje y preguntas", f"{pre}antes-de-cruzar/")]
    if snap.sailings:
        botones.append(("zarpes", "⛴️", "Próximos zarpes", "Punta Arenas ↔ Porvenir", "#zarpes"))
    botones.append(("semaforo", "🚦", "Semáforo para tu web", "Pegá el estado en tu sitio", f"{pre}semaforo/"))
    return ('<nav class="atajos" aria-label="Herramientas">'
            + "".join(f'<a href="{h}"><span class="ico" aria-hidden="true">{i}</span>'
                      f'<span class="tx"><b>{escape(t)}</b><small>{escape(d)}</small></span></a>'
                      for k, i, t, d, h in botones if k in hay or k == "zarpes")
            + extra + "</nav>")


def _mas_info(snap: Snapshot, pre: str, hay: set[str], ancha: bool = False) -> str:
    """Enlaces a las páginas de datos y de empresas (abajo de la portada)."""
    extra = [("historial", "📊", "Cuándo y cuánto se suspendió cada cruce"),
             ("como-nos-fue", "🎯", "Lo que predijimos contra lo que pasó"),
             ("metodo", "🧮", "Cómo se calcula la probabilidad"),
             ("camion", "🚚", "¿Llega el camión a tiempo?"),
             ("plan-flota", "🏢", "Avisos para transportistas")]
    lis = "".join(f'<li><a href="{pre}{k}/"><span class="ico" aria-hidden="true">{i}</span>'
                  f'<span class="tx"><b>{escape(PAGINAS[k]["nombre"])}</b><small>{escape(d)}</small></span></a></li>'
                  for k, i, d in extra if k in hay)
    return (f'<section class="card{" ancha" if ancha else ""}" id="mas-info"><h2>Más información</h2>'
            f'<ul class="mas-lista">{lis}</ul></section>')


def _avisos_telegram() -> str:
    """Invitación a suscribirse, arriba de todo. Sin canal configurado no se muestra nada."""
    if not config.TELEGRAM_URL:
        return ""
    return (f'<a class="avisos" href="{escape(config.TELEGRAM_URL)}" rel="noopener">'
            f'<span aria-hidden="true">🔔</span><span><b>Recibí los avisos en Telegram</b>'
            f'<small>Cuando TABSA suspende o reanuda un cruce. Gratis; revisamos cada 30 minutos.</small></span>'
            f'<span aria-hidden="true">→</span></a>')


def _envivo(snap: Snapshot) -> str:
    """El acceso a "En vivo" con su barquito. Regla: nunca mostrar un ferri cruzando si TABSA dice que el
    cruce está suspendido o cancelado: con algún cruce parado, el barquito queda quieto y sin "en vivo"."""
    parado = False
    for st in snap.routes:
        status, _ = snap.official_for(st)
        if status and is_normal(status) is False:
            parado = True
    return (ENVIVO.replace("{parado}", " parado" if parado else "")
            .replace("{etiqueta}", "DEMO · hay un cruce suspendido" if parado else "EN VIVO · demo"))


def _otros_cruces(snap: Snapshot, ruta: str) -> str:
    """Enlaces a las otras páginas de cruce y a la portada (sirven al visitante y a Google)."""
    otros = "".join(f'<li><a href="../{RUTA_SLUG[r.key]}/">{escape(r.name)}</a></li>' for r in snap.routes if r.key != ruta)
    return ('<section class="card otros" id="otros-cruces"><h2>Otros cruces</h2>'
            f'<ul class="otros-lista">{otros}<li><a href="../">Ver todos los cruces</a></li></ul></section>')


INFO_PORCENTAJE = ('<div class="info"><span aria-hidden="true">ℹ️</span><div>El <b>%</b> es la <b>probabilidad de que TABSA suspenda el '
                   'cruce</b> por viento. No mide el peligro de cruzar: eso lo deciden TABSA y la autoridad marítima.</div></div>')


def render(snap: Snapshot, now: datetime | None = None, tarjeta: bool = False, ruta: str | None = None,
           pagina: str | None = None, res: list | None = None) -> str:
    """La web. Con `ruta` (clave de un cruce) arma la página de ese cruce; con `pagina` (clave de PAGINAS), la de
    una herramienta (planificador, guía, historial…). Ambas salen en una subcarpeta, por eso los archivos de la
    portada se piden con "../". Sin ninguna de las dos, es la portada: Hoy, los cruces y los próximos zarpes."""
    now = now or snap.now
    pre = "../" if (ruta or pagina) else ""
    res = resultados.calcular(now) if res is None else res   # "Cómo nos fue": una sola vez por página
    hay = _paginas_disponibles(snap, res)
    stale = _datos_atrasados(snap, now)
    wa = "https://wa.me/?text=" + urllib.parse.quote(whatsapp_text(snap))
    tg = (f'<a class="btn" href="{escape(config.TELEGRAM_URL)}" rel="noopener">Avisos por Telegram</a>'
          if config.TELEGRAM_URL else "")
    weather_credit = ('<a href="https://www.met.no/" rel="noopener">MET Norway</a> (CC BY 4.0)'
                      if (snap.forecast_source or config.WEATHER_SOURCE).startswith("met")
                      else '<a href="https://open-meteo.com/" rel="noopener">Open-Meteo</a>')
    if pagina:   # página de una herramienta: solo su sección, sin plegar, y enlaces a la portada
        constructores = {"a-que-hora-salgo": lambda: _planner(snap), "antes-de-cruzar": lambda: _guia(snap),
                         "historial": lambda: _history(snap), "metodo": lambda: _method(snap), "camion": lambda: _camion(snap),
                         "como-nos-fue": lambda: _como_nos_fue(res, now),
                         "semaforo": lambda: _embed_ui(snap), "plan-flota": lambda: _plan_flota(snap)}
        cuerpo = _plano(constructores[pagina]())
        hoy = planner = camion = sailings = antes = history = nos_fue = method = embed_ui = negocio = envivo = ""
        cards = ""
        migas = (f'<p class="migas"><a href="../">Corredor Austral</a> › {escape(PAGINAS[pagina]["nombre"])}</p>')
        otros = ('<section class="card otros" id="otros-cruces"><h2>Seguí por acá</h2><ul class="otros-lista">'
                 '<li><a href="../">Ver el estado de los cruces</a></li>'
                 + "".join(f'<li><a href="../{r}/">{escape(snap.route(k).name)}</a></li>' for k, r in RUTA_SLUG.items() if snap.route(k))
                 + '</ul></section>')
    else:
        cuerpo = ""
        hoy = _vistazo(snap, ruta)
        sailings = _plano(_sailings(snap))   # los próximos zarpes quedan a la vista, sin plegar
        # la portada no lleva el planificador ni el camión (tienen su página); la página de cada cruce, solo lo suyo
        planner, camion = ((_planner(snap), _camion(snap)) if ruta == config.PLANNER_ROUTE else ("", ""))
        if ruta and ruta != "punta_arenas_porvenir":
            sailings = ""
        antes = history = nos_fue = method = embed_ui = ""
        cards = (f'<div class="cruces{" uno" if ruta else ""}" id="cruces">'
                 + "".join(_route_card(snap, r, enlace=not ruta, leyenda=bool(ruta)) for r in snap.routes if ruta in (None, r.key))
                 + "</div>")
        if not ruta:   # tres gráficos juntos: una sola leyenda, debajo de todos
            cards += _leyenda('class="susp"' in cards)
        migas = (f'<p class="migas"><a href="../">Corredor Austral</a> › {escape(snap.route(ruta).name)}</p>' if ruta else "")
        otros = _otros_cruces(snap, ruta) if ruta else ""
        negocio = "" if ruta else _donde_esperar(snap)
        envivo = "" if ruta else _envivo(snap)
    nav = _nav(snap, pre, pagina or ("inicio" if not ruta else None), hay)
    atajos = "" if (ruta or pagina) else _atajos(snap, pre, hay, _avisos_telegram() + envivo)
    mas_info = "" if (ruta or pagina) else _mas_info(snap, pre, hay, ancha=not sailings)
    # en la página de un cruce, sus herramientas van en la misma columna (no sueltas en la grilla de dos columnas)
    en_columna = (planner + sailings + camion) if ruta else ""
    planner, camion, sailings = ("", "", "") if ruta else (planner, camion, sailings)
    # la imagen para compartir (tarjeta.jpg) solo se ofrece si de verdad se generó junto a la página
    img = (f'<a class="btn" id="btn-img" href="{pre}tarjeta.jpg" download="corredor-austral.jpg">'
           'Descargar imagen para compartir</a>' if tarjeta else "")
    img_js = (f"<script>{TARJETA_JS.replace('tarjeta.jpg', pre + 'tarjeta.jpg')}</script>" if tarjeta else "")
    og_img = (f'<meta property="og:image" content="{escape(config.SITE_URL.rstrip("/"))}/tarjeta.jpg">'
              if tarjeta and config.SITE_URL else "")
    return f"""<!doctype html>
<html lang="es">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="refresh" content="900">
<title>{_titulo(ruta, pagina)}</title>
{_seo(snap, tarjeta, ruta, pagina)}
<meta name="theme-color" content="#07121c">
<link rel="manifest" href="{pre}manifest.webmanifest">
<link rel="icon" type="image/png" href="{pre}icon-192.png">
<link rel="apple-touch-icon" href="{pre}apple-touch-icon.png">
<meta name="mobile-web-app-capable" content="yes"><meta name="apple-mobile-web-app-capable" content="yes">
<meta name="apple-mobile-web-app-title" content="Corredor Austral">
<meta name="color-scheme" content="dark">
{og_img}
<style>{CSS}{ENVIVO_CSS}</style>
</head>
<body>
<div class="alert offline" id="offline" role="status" hidden>Sin conexión: estás viendo la última copia guardada en tu
  celular. Puede estar vieja: confirmá con TABSA antes de viajar.</div>
<div class="proto" role="note"><b>Prototipo – versión preliminar.</b> Las predicciones son experimentales:
  confirmá siempre con TABSA antes de viajar.</div>
{nav}
{_hero(snap, compacto=bool(ruta or pagina))}
<main>
<div class="wrap{" uno" if (ruta or pagina) else ""}">
  {stale}
  {migas}
  {hoy}
  {atajos}
  {_avisos_telegram() if ruta else ""}
  {"" if pagina else INFO_PORCENTAJE}
  {cards}
  {en_columna}
  {cuerpo}
  {otros}
</div>
  {planner}
  {sailings}
  {camion}
  {negocio}
  {mas_info}
  <div class="actions">
    <a class="btn wa" href="{escape(wa)}" rel="noopener">Compartir por WhatsApp</a>
    {img}
    {tg}
    <a class="btn" href="{config.OFFICIAL_URL}" rel="noopener">Estado oficial TABSA</a>
    <button type="button" class="btn" id="btn-app" hidden>📲 Instalar la app</button>
  </div>
  <p class="muted small" id="hint-ios" hidden>En iPhone: tocá <b>Compartir</b> y después <b>Agregar a inicio</b> para instalarla.</p>
  <footer>
    <p>Fuentes: estado de cruces de <a href="{config.OFFICIAL_URL}" rel="noopener">TABSA</a> (sitio público) ·
    clima {weather_credit}. Corredor Austral no es un canal oficial de TABSA ni del Gobierno de Tierra del Fuego.</p>
    <p>v{__version__} · generado {fmt_local(now)}</p>
  </footer>
</main>
<script>{JS % {"offset": config.LOCAL_UTC_OFFSET_H}}</script>
<script>{PWA_JS.replace("register('sw.js')", "register('" + pre + "sw.js')").replace("__INICIO__", pre or "./")}</script>
<script>{GUIA_JS}</script>
{'<script>' + ENVIVO_JS + '</script>' if envivo else ''}
{'<script>' + EMBED_UI_JS + '</script>' if pagina == 'semaforo' else ''}
{img_js}
</body>
</html>
"""


def escribir_robots_y_sitemap(out_dir: Path, paginas=None) -> None:
    """robots.txt (siempre) y sitemap.xml (solo si se conoce la dirección pública, CORREDOR_SITE_URL)."""
    base = config.SITE_URL.rstrip("/") + "/" if config.SITE_URL else ""
    robots = "User-agent: *\nAllow: /\n" + (f"Sitemap: {base}sitemap.xml\n" if base else "")
    (out_dir / "robots.txt").write_text(robots, encoding="utf-8", newline="\n")
    if base:
        hoy = to_local(datetime.now(timezone.utc)).strftime("%Y-%m-%d")
        urls = "".join(f"<url><loc>{escape(base + p)}</loc><lastmod>{hoy}</lastmod><changefreq>hourly</changefreq></url>"
                       for p in ("", *(s + "/" for s in RUTA_SLUG.values()), *(k + "/" for k in (PAGINAS if paginas is None else sorted(paginas))), "en-vivo/"))
        (out_dir / "sitemap.xml").write_text(
            '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">'
            f"{urls}</urlset>\n", encoding="utf-8", newline="\n")


def build_site(out_dir: Path) -> Path:
    out_dir.mkdir(parents=True, exist_ok=True)
    path = out_dir / "index.html"
    snap = snapshot()
    try:   # la imagen es un extra: si no hay Chrome o falla, la web sale igual (sin el botón)
        tarjeta_jpg(snap, out_dir / "tarjeta.jpg")
        hay_tarjeta = True
    except Exception as e:
        print(f"AVISO: no se pudo generar tarjeta.jpg ({str(e)[:150]}); la web sale sin ella.")
        hay_tarjeta = False
    res = resultados.calcular(snap.now)   # "Cómo nos fue": se calcula una vez para todas las páginas
    path.write_text(render(snap, tarjeta=hay_tarjeta, res=res), encoding="utf-8", newline="\n")
    for clave, slug in EMBED_SLUGS.items():   # semáforos para incrustar: /embed/<cruce>/ y /embed/todos/
        sub = out_dir / "embed" / slug
        sub.mkdir(parents=True, exist_ok=True)
        (sub / "index.html").write_text(render_embed(snap, clave=clave), encoding="utf-8", newline="\n")
    for clave, slug in RUTA_SLUG.items():   # una página por cruce: /primera-angostura/, etc.
        sub = out_dir / slug
        sub.mkdir(parents=True, exist_ok=True)
        (sub / "index.html").write_text(render(snap, tarjeta=hay_tarjeta, ruta=clave, res=res), encoding="utf-8", newline="\n")
    for clave in sorted(_paginas_disponibles(snap, res)):   # una página por herramienta: /a-que-hora-salgo/, /historial/…
        sub = out_dir / clave
        sub.mkdir(parents=True, exist_ok=True)
        (sub / "index.html").write_text(render(snap, tarjeta=hay_tarjeta, pagina=clave, res=res), encoding="utf-8", newline="\n")
    pwa.escribir(out_dir)   # manifiesto, íconos y service worker: la web se puede instalar
    escribir_robots_y_sitemap(out_dir, _paginas_disponibles(snap, res))
    return path
