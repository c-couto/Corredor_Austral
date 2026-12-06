"""El mensaje para compartir: texto ordenado para WhatsApp y una tarjeta en JPG.

    python -m corredor whatsapp                 # el texto, listo para pegar
    python -m corredor tarjeta [--out x.jpg]    # la imagen (necesita Chrome/Edge; GitHub Actions ya lo trae)

Los dos salen de la MISMA foto de la situación (`conditions.snapshot`) que la web y Telegram, así que
nunca dicen cosas distintas. Solo lee datos.
"""

from __future__ import annotations

from datetime import timedelta
from html import escape
from pathlib import Path

from . import __version__, config, model
from .conditions import (OFFICIAL_EMOJI, LEVEL_EMOJI, Snapshot, closure_windows, fmt_local, is_normal, pct,
                         prob_mostrada, verdict)

BARRA_LARGO = 10
TARJETA_ANCHO, TARJETA_ALTO = 1080, 1350       # 4:5: se ve entera en el chat de WhatsApp

COLOR = {"bajo": "#34d399", "medio": "#fbbf24", "alto": "#f87171", None: "#8aa0b4", "nd": "#8aa0b4"}
ETIQUETA = {"bajo": "CRUCE NORMAL", "medio": "ATENCIÓN", "alto": "PROBABLE SUSPENSIÓN", None: "SIN DATOS", "nd": "SIN DATOS"}


# ------------------------------------------------------------------ texto de WhatsApp

def barra(p: float | None) -> str:
    """▰▰▰▱▱▱▱▱▱▱ : la probabilidad de un vistazo."""
    llenos = 0 if p is None else min(BARRA_LARGO, max(0, round(p * BARRA_LARGO)))
    return "▰" * llenos + "▱" * (BARRA_LARGO - llenos)


def _proximas_24h(r) -> str:
    ventanas = closure_windows(r, "medio", 24)
    if ventanas:
        desde, hasta, peor = ventanas[0]
        que = "probable suspensión" if peor == "alto" else "puede suspenderse"
        return f"{que} entre {fmt_local(desde.t, '%H:%M')} y {fmt_local(hasta.t + timedelta(hours=1), '%H:%M')}"
    return "sin riesgo relevante" if r.hours else "sin pronóstico"


def whatsapp_text(snap: Snapshot) -> str:
    """Texto ordenado con el formato de WhatsApp (*negrita*, _cursiva_). Una tarjeta por cruce."""
    cabecera = "🌉 *CORREDOR AUSTRAL*"
    cuando = f"_Cruces del Estrecho · {fmt_local(snap.latest)} (hora Magallanes)_" if snap.latest else "_Cruces del Estrecho_"
    lineas = [cabecera, cuando]
    for r in snap.routes:
        estado, texto_oficial = snap.official_for(r)
        emoji = OFFICIAL_EMOJI[is_normal(estado)] if estado else LEVEL_EMOJI[r.level]
        _, frase = verdict(snap, r)
        lineas += ["", "━━━━━━━━━━━━━━━", f"{emoji} *{r.name.upper()}*", f"_{frase}_", ""]
        lineas.append(f"🏛️ TABSA: {texto_oficial.removeprefix('TABSA: ')}")
        if r.gust_kmh is not None:
            lineas.append(f"💨 Ráfagas: *{r.gust_kmh:.0f} km/h*")
            p, proximo = prob_mostrada(snap, r)
            lineas.append(f"📊 Prob. de suspensión{' del próximo zarpe' if proximo else ''}: *{pct(p)}*")
            lineas.append(f"      {barra(p)}")
        else:
            lineas.append("💨 Sin datos de viento")
        lineas.append(f"🕐 Próx. 24 h: {_proximas_24h(r)}")
    lineas += ["", "━━━━━━━━━━━━━━━"]
    if snap.is_stale():
        lineas += ["⚠️ _Datos desactualizados: confirmá con TABSA._", ""]
    lineas += ["_La probabilidad es una estimación por viento, no el estado oficial._",
               f"🔗 Estado oficial: {config.OFFICIAL_URL}"]
    if config.SITE_URL:
        lineas.append(f"📲 Más info: {config.SITE_URL}")
    return "\n".join(lineas)


# ------------------------------------------------------------------ tarjeta (imagen)

def _grafico_24h(r) -> str:
    """Barras de la probabilidad hora a hora de las próximas 24 h (SVG), con el color de cada nivel."""
    horas = r.hours[:24]
    ancho, alto, hueco = 940, 56, 4
    if not horas:
        return f'<div class="sinpron">Sin pronóstico</div>'
    w = (ancho - hueco * (len(horas) - 1)) / len(horas)
    barras = []
    for i, h in enumerate(horas):
        alt = max(4.0, h.p * alto)
        x = i * (w + hueco)
        barras.append(f'<rect x="{x:.1f}" y="{alto - alt:.1f}" width="{w:.1f}" height="{alt:.1f}" rx="3" '
                      f'fill="{COLOR[model.level_for_prob(h.p)]}"/>')
    # marcas de hora local cada 6 h
    marcas = "".join(
        f'<text x="{i * (w + hueco):.1f}" y="{alto + 24}" class="eje">{fmt_local(h.t, "%H h")}</text>'
        for i, h in enumerate(horas) if i % 6 == 0)
    return (f'<svg viewBox="0 0 {ancho} {alto + 30}" width="100%" role="img" aria-label="Probabilidad de suspensión '
            f'hora a hora, próximas 24 horas">{"".join(barras)}{marcas}</svg>')


def _bloque_cruce(snap: Snapshot, r) -> str:
    estado, texto_oficial = snap.official_for(r)
    nivel, frase = verdict(snap, r)
    color = COLOR[nivel]
    viento = f"{r.gust_kmh:.0f} km/h" if r.gust_kmh is not None else "s/d"
    p, proximo = prob_mostrada(snap, r)
    return f"""
  <section class="cruce" style="--c:{color}">
    <div class="fila">
      <div>
        <h2>{escape(r.name)}</h2>
        <div class="etq" style="color:{color}">{escape(ETIQUETA.get(nivel, ETIQUETA[None]))}</div>
      </div>
      <div class="grande" style="color:{color}">{escape(pct(p))}<small>{'prob. próximo zarpe' if proximo else 'prob. de suspensión'}</small></div>
    </div>
    <div class="datos">
      <div><b>{escape(texto_oficial.removeprefix('TABSA: '))}</b><span>TABSA (oficial)</span></div>
      <div><b>{viento}</b><span>ráfagas ahora</span></div>
      <div><b>{escape(_proximas_24h(r))}</b><span>próximas 24 h</span></div>
    </div>
    {_grafico_24h(r)}
  </section>"""


def tarjeta_html(snap: Snapshot) -> str:
    cuando = fmt_local(snap.latest) if snap.latest else "—"
    atrasado = ('<div class="aviso">Datos desactualizados: confirmá con TABSA</div>' if snap.is_stale() else "")
    return f"""<!doctype html>
<html lang="es"><head><meta charset="utf-8"><title>Corredor Austral</title>
<style>
*{{box-sizing:border-box;margin:0}}
body{{width:{TARJETA_ANCHO}px;height:{TARJETA_ALTO}px;overflow:hidden;color:#eaf2f8;
  font-family:"Segoe UI","Helvetica Neue",Roboto,"Noto Sans",Arial,sans-serif;
  background:linear-gradient(160deg,#0a2236 0%,#07121c 55%,#050b12 100%);padding:40px 70px 0}}
header{{display:flex;justify-content:space-between;align-items:flex-end;margin-bottom:22px}}
.marca{{font-size:46px;font-weight:800;letter-spacing:.5px}}
.marca span{{color:#38bdf8}}
.sub{{font-size:24px;color:#9db4c8;margin-top:6px}}
.hora{{text-align:right;font-size:26px;color:#cfe0ee;line-height:1.3}}
.hora small{{display:block;font-size:20px;color:#8aa0b4}}
.cruce{{background:#0e2336;border:2px solid #1b3a54;border-left:12px solid var(--c);border-radius:26px;
  padding:20px 34px 12px;margin-bottom:18px}}
.fila{{display:flex;justify-content:space-between;align-items:center}}
h2{{font-size:38px;font-weight:700}}
.etq{{font-size:22px;font-weight:800;letter-spacing:1.6px;margin-top:4px}}
.grande{{font-size:70px;font-weight:800;line-height:1;text-align:right}}
.grande small{{display:block;font-size:19px;font-weight:500;color:#9db4c8;margin-top:6px}}
.datos{{display:flex;gap:16px;margin:14px 0 12px}}
.datos div{{flex:1;background:#0a1b2b;border-radius:14px;padding:10px 16px}}
.datos b{{display:block;font-size:22px;font-weight:600;line-height:1.25}}
.datos span{{font-size:17px;color:#8aa0b4}}
.eje{{fill:#8aa0b4;font-size:17px}}
.sinpron{{color:#8aa0b4;font-size:20px;padding:20px 0}}
.aviso{{background:#4a3410;color:#fde68a;border-radius:12px;padding:10px 18px;font-size:22px;margin-bottom:16px}}
footer{{position:absolute;left:70px;right:70px;bottom:34px;display:flex;justify-content:space-between;
  font-size:20px;color:#8aa0b4;border-top:1px solid #1b3a54;padding-top:16px}}
</style></head>
<body>
<header>
  <div><div class="marca">Corredor <span>Austral</span></div><div class="sub">Cruces del Estrecho de Magallanes</div></div>
  <div class="hora">{escape(cuando)}<small>hora de Magallanes (UTC-3)</small></div>
</header>
{atrasado}{"".join(_bloque_cruce(snap, r) for r in snap.routes)}
<footer>
  <span>Estimación por viento · estado oficial: tabsa.cl</span>
  <span>Prototipo v{__version__}{(' · ' + escape(config.SITE_URL.replace('https://', '').rstrip('/'))) if config.SITE_URL else ''}</span>
</footer>
</body></html>"""


def tarjeta_jpg(snap: Snapshot, out: Path) -> Path:
    from .browser import screenshot_jpg
    return screenshot_jpg(tarjeta_html(snap), Path(out), TARJETA_ANCHO, TARJETA_ALTO, quality=90, scale=1.0)
