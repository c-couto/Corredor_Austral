"""Resumen de hoy: una frase por cruce que dice cómo está y cuándo conviene cruzar.

Sale de los mismos cálculos que el resto de la web (`conditions`): el estado oficial de TABSA y el nivel
de riesgo del cruce (`verdict`) y las horas con riesgo de las próximas 24 h (`closure_windows`).
Se usa en la tarjeta "Hoy" de la web y en el título/descripción que ve Google (`headline`, `meta_description`).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from . import model
from .conditions import Snapshot, closure_windows, is_normal, verdict
from .timeutil import fmt_local, to_local

DIAS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")
MESES = ("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre",
         "octubre", "noviembre", "diciembre")
HORIZONTE_H = 24


@dataclass
class ItemHoy:
    key: str
    name: str
    nivel: str          # bajo / medio / alto (el mismo color que el resto de la web)
    corto: str          # "Primera Angostura normal"
    consejo: str        # "Conviene cruzar antes de las 17:00; …"


def _hora(dt: datetime, now: datetime) -> str:
    """'17:00', o 'mañana 02:00' si cae otro día local."""
    h = fmt_local(dt, "%H:%M")
    d1, d2 = to_local(dt).date(), to_local(now).date()
    if d1 == d2:
        return h
    return f"mañana {h}" if d1 == d2 + timedelta(days=1) else f"{DIAS[d1.weekday()]} {h}"


def _mejora(st, now: datetime) -> str | None:
    """Primera hora del pronóstico (desde ahora) con riesgo bajo, o None si no hay en el horizonte."""
    for h in st.hours[:HORIZONTE_H]:
        if h.t + timedelta(hours=1) > now and model.level_for_prob(h.p) == "bajo":
            return _hora(h.t, now)
    return None


def _item(snap: Snapshot, st) -> ItemHoy:
    now = snap.now
    status, _ = snap.official_for(st)
    nivel, _frase = verdict(snap, st)
    nivel = nivel if nivel in ("bajo", "medio", "alto") else "bajo"
    if status and is_normal(status) is False:
        mejor = _mejora(st, now)
        consejo = (f"Según el pronóstico el viento afloja hacia las {mejor}, pero el cruce reabre cuando TABSA lo informe."
                   if mejor else "El pronóstico no muestra que el viento afloje en las próximas 24 h.")
        return ItemHoy(st.key, st.name, "alto", f"{st.name} suspendido según TABSA", consejo)
    if not st.hours:
        estado = "normal" if status else "sin dato oficial"
        if nivel != "bajo":
            estado += f" (riesgo {nivel} de suspensión por viento)"
        return ItemHoy(st.key, st.name, nivel, f"{st.name} {estado}",
                       "Sin pronóstico de viento por ahora: confirmá con TABSA antes de salir.")
    estado = "normal" if status else "sin dato oficial"
    wins = closure_windows(st, "medio", HORIZONTE_H)
    if not wins:
        return ItemHoy(st.key, st.name, nivel, f"{st.name} {estado}",
                       f"Sin riesgo relevante de suspensión por viento en las próximas {HORIZONTE_H} h.")
    primero, ultimo, peor = wins[0]
    desde, hasta = primero.t, ultimo.t + timedelta(hours=1)
    fin_pronostico = st.hours[min(len(st.hours), HORIZONTE_H) - 1].t + timedelta(hours=1)
    riesgo = "alto" if peor == "alto" else "medio"
    corto = f"{st.name} {estado} (riesgo {riesgo} de suspensión por viento)"
    if desde > now + timedelta(hours=1):
        consejo = (f"Conviene cruzar antes de las {_hora(desde, now)}: después hay riesgo {riesgo} hasta las "
                   f"{_hora(hasta, now)}.")
    elif now < hasta and hasta < fin_pronostico:
        consejo = f"Hay riesgo {riesgo} hasta las {_hora(hasta, now)}: si podés esperar, cruzá después."
    elif now < hasta:
        consejo = f"Hay riesgo {riesgo} y el pronóstico no muestra mejora en las próximas {HORIZONTE_H} h."
    else:
        consejo = f"El riesgo {riesgo} ya pasó."
    return ItemHoy(st.key, st.name, nivel if nivel != "bajo" else riesgo, corto, consejo)


def items(snap: Snapshot) -> list[ItemHoy]:
    return [_item(snap, st) for st in snap.routes]


def titulo_dia(snap: Snapshot) -> str:
    d = to_local(snap.now)
    return f"{DIAS[d.weekday()]} {d.day} de {MESES[d.month - 1]}"


def headline(snap: Snapshot) -> str:
    """Una frase para toda la página: 'Hoy, martes 15 de diciembre: Primera Angostura normal; …'."""
    cortos = "; ".join(i.corto for i in items(snap))
    return f"Hoy, {titulo_dia(snap)}: {cortos}." if cortos else f"Hoy, {titulo_dia(snap)}."


def meta_description(snap: Snapshot, limite: int = 300) -> str:
    texto = (headline(snap) + " Probabilidad de suspensión por viento, mejor hora para salir y avisos gratis. "
             "Confirmá siempre con TABSA.")
    if len(texto) <= limite:
        return texto
    return texto[:limite].rsplit(" ", 1)[0].rstrip(",;:") + "…"


def meta_description_ruta(snap: Snapshot, key: str, limite: int = 300) -> str:
    """Descripción para Google de la página de UN cruce: su estado de hoy y qué conviene hacer."""
    item = next((i for i in items(snap) if i.key == key), None)
    if item is None:
        return meta_description(snap, limite)
    texto = (f"Hoy, {titulo_dia(snap)}: {item.corto}. {item.consejo} Probabilidad de suspensión por viento, "
             "pronóstico y avisos gratis. Confirmá siempre con TABSA.")
    if len(texto) <= limite:
        return texto
    return texto[:limite].rsplit(" ", 1)[0].rstrip(",;:") + "…"
