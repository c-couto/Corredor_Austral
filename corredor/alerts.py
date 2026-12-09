"""Avisos: qué cambió en la última corrida y cómo comunicarlo.

Además, una vez por día (con la primera lectura desde las 7:00) sale un resumen aunque no haya cambios.

Dos tipos de aviso:
  1. Oficial (lo más valioso): TABSA cambió el estado de un cruce o de una salida
     programada (sale de tabsa_cambios.csv).
  2. Anticipo: el riesgo estimado por viento SUBIÓ de nivel (bajo/medio/alto) respecto de las
     últimas horas. Las bajadas no se avisan: salen en el resumen diario.

Solo se avisa lo que detectó la corrida recién hecha (últimos 20 minutos): así,
si una recolección falla, no se repite un aviso viejo.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from . import config, model, storage
from .channels import telegram
from .conditions import LEVEL_EMOJI, OFFICIAL_EMOJI, group_runs, is_normal, route_probability_at, snapshot, summary_text
from .timeutil import parse_ts, to_local

RECENT = timedelta(minutes=20)
RANGO = {"bajo": 0, "medio": 1, "alto": 2}
SALUDO = "☀️ Buenos días. Resumen diario de los cruces."


def toca_resumen_diario(now: datetime | None = None) -> bool:
    """¿La lectura recién hecha es la primera del día desde las 7:00 (hora local)?

    Se deduce de lo ya guardado de TABSA: no hace falta anotar en ningún lado que se mandó.
    """
    now = now or datetime.now(timezone.utc)
    rows = storage.read_rows(storage.TABSA_STATE)
    if not rows:
        return False
    ultima = rows[-1]["ts_utc"]
    local = to_local(parse_ts(ultima))
    if now - parse_ts(ultima) > RECENT:
        return False
    if not config.RESUMEN_DIARIO_DESDE_H <= local.hour < config.RESUMEN_DIARIO_HASTA_H:
        return False
    anterior = next((r["ts_utc"] for r in reversed(rows) if r["ts_utc"] != ultima), None)
    desde = local.replace(hour=config.RESUMEN_DIARIO_DESDE_H, minute=0, second=0, microsecond=0)
    return anterior is None or parse_ts(anterior) < desde


def official_changes(now: datetime | None = None) -> list[dict]:
    """Cambios de estado de TABSA detectados en la última lectura (si es reciente)."""
    now = now or datetime.now(timezone.utc)
    rows = storage.read_rows(storage.TABSA_CHANGES)
    if not rows:
        return []
    last_ts = rows[-1]["ts_utc"]
    if now - parse_ts(last_ts) > RECENT:
        return []
    return [r for r in rows if r["ts_utc"] == last_ts and r["previous"]]  # sin "primera vez que se ve"


def risk_changes(now: datetime | None = None) -> list[tuple[str, str, str]]:
    """[(cruce, nivel anterior, nivel nuevo)] cuando el riesgo SUBE en la última corrida de clima.

    El "nivel" de una corrida es el más alto de las últimas AVISO_RIESGO_MEMORIA_H horas: subir se
    avisa al momento, y para volver a avisar lo mismo tiene que haber pasado ese tiempo más tranquilo.
    """
    now = now or datetime.now(timezone.utc)
    runs = group_runs(storage.read_rows(storage.WEATHER))
    models = model.load()
    memoria = timedelta(hours=config.AVISO_RIESGO_MEMORIA_H)
    out = []
    for key, cfg in config.ROUTES.items():
        r_runs = [(ts, bp) for ts, bp in runs if any(p in bp for p in cfg["places"])]
        if len(r_runs) < 2 or now - parse_ts(r_runs[-1][0]) > RECENT:
            continue

        def nivel(hasta: int) -> str | None:
            fin = parse_ts(r_runs[hasta][0])
            niveles = []
            for ts, bp in reversed(r_runs[:hasta + 1]):
                if fin - parse_ts(ts) > memoria:
                    break
                niveles.append(model.level_for_prob(route_probability_at(key, bp, models[key])))
            return max((n for n in niveles if n), key=RANGO.get, default=None)

        old, new = nivel(len(r_runs) - 2), nivel(len(r_runs) - 1)
        if old and new and RANGO[new] > RANGO[old]:
            out.append((cfg["name"], old, new))
    return out


def _subject_name(subject: str) -> str:
    for cfg in config.ROUTES.values():
        if cfg.get("tabsa") == subject:
            return cfg["name"]
    return f"Salida {subject}"  # salidas programadas: "AAAA-MM-DD HH:MM Origen -> Destino"


def change_message(official: list[dict], risk: list[tuple[str, str | None, str | None]]) -> str:
    lines = []
    if official:
        lines.append("📢 Cambio de estado oficial (TABSA):")
        for r in official:
            lines.append(f"{OFFICIAL_EMOJI[is_normal(r['current'])]} {_subject_name(r['subject'])}: "
                         f"{r['previous']} → {r['current']}")
    if risk:
        if lines:
            lines.append("")
        lines.append("🌬️ Sube el riesgo por viento (estimado):")
        for name, old, new in risk:
            lines.append(f"{LEVEL_EMOJI[new]} {name}: {old} → {new}")
    return "\n".join(lines) + "\n\n" + summary_text(snapshot())


def notify(force: bool = False) -> str:
    """Envía el aviso si hubo cambios, o el resumen diario (o siempre, con force). Devuelve qué hizo."""
    official, risk = official_changes(), risk_changes()
    diario = toca_resumen_diario()
    if not (official or risk or diario) and not force:
        return "Sin cambios: no se envía nada."
    text = change_message(official, risk) if (official or risk) else summary_text(snapshot())
    if diario:  # si además hubo cambios, va todo en un solo mensaje
        text = f"{SALUDO}\n\n{text}"
    sent = telegram.send(text)
    extra = _mandar_tarjeta() if sent else ""
    return ("Enviado por Telegram:\n" if sent else "No enviado (Telegram sin configurar). Mensaje:\n") + text + extra


def _mandar_tarjeta() -> str:
    """Manda la tarjeta (imagen) justo después del texto. Es un extra: si falla, el aviso de texto ya salió
    y NO se corta la recolección; solo se cuenta qué pasó."""
    import tempfile
    from pathlib import Path

    from .mensaje import tarjeta_jpg
    try:
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as d:
            foto = tarjeta_jpg(snapshot(), Path(d) / "tarjeta.jpg")
            telegram.send_photo(foto, "Corredor Austral · estado de los cruces")
        return "\n[Tarjeta enviada por Telegram]"
    except Exception as e:
        return f"\n[No se pudo mandar la tarjeta: {str(e)[:150]}]"
