"""Modelo EN SOMBRA: probar datos nuevos (marea y dirección del viento respecto del cruce) sin arriesgar nada.

Qué hace
  - Arma, para cada lectura de entrenamiento, los datos de siempre (ráfaga, viento, dirección) MÁS:
      * viento transversal y longitudinal al cruce: ráfaga × |sen| y × |cos| del ángulo entre de dónde
        viene el viento y el eje del cruce (el de los ferris en OpenStreetMap);
      * marea (solo Primera Angostura, el único lugar con nivel del mar guardado): nivel (m), cuánto
        sube o baja por hora (m/h) y su valor absoluto (la corriente es más fuerte a media marea).
  - Entrena con eso un modelo "sombra" y lo compara con la regla base y con el MISMO modelo sin los datos
    nuevos, en datos que no usó para aprender. Solo informa si mejora.

  - Aparte, para Punta Arenas ↔ Porvenir: ¿sirve una ola ESTIMADA con el viento y los km de mar abierto que
    recorre (la costa sale de OpenStreetMap, scripts/calcular_fetch.py)? Open-Meteo no mide olas en el
    interior del Estrecho; la oficial de la Capitanía para operar en la rampa de Punta Arenas es 1 m.

  - Aparte, para Punta Arenas ↔ Porvenir: ¿sirve saber que el zarpe anterior del mismo día ya se canceló?
    Solo usa lo que se sabía en el momento de cada lectura (nunca información posterior). Aunque sirviera,
    ayudaría únicamente con pocas horas de anticipación, no a 24 h.

Qué NO hace
  - No se muestra en la web, no avisa por Telegram, no reemplaza ni cambia ninguna predicción.
  - No escribe nada en data/ (se calcula en memoria cada vez que se corre).
  - No se usa en la recolección ni en el entrenamiento diario.

Usa las mismas protecciones que el modelo real: nada hasta tener 8 suspensiones distintas y 60 muestras,
y la prueba con datos nuevos tiene que incluir al menos 2 temporales distintos.

    python -m corredor.sombra          # se imprime también al final de python -m corredor.evaluacion
"""

from __future__ import annotations

import bisect
import math
import sys
from datetime import datetime, timedelta

from . import config, model, storage
from .sources import num
from .timeutil import local_to_utc, parse_ts

# Eje de cada cruce: (salida, llegada) = los extremos del camino de los ferris en OpenStreetMap
# (vías 49793837, 164993132 y 86335223; ver paginas/en-vivo/datos/). (lat, lon).
EJES: dict[str, tuple[tuple[float, float], tuple[float, float]]] = {
    "primera_angostura": ((-52.4566991, -69.5457476), (-52.4945736, -69.5199923)),     # Punta Delgada → Bahía Azul
    "rio_verde": ((-52.654196, -71.4698616), (-52.6518224, -71.4638205)),               # Isla Riesco → Villa Ponsomby
    "punta_arenas_porvenir": ((-53.3046949, -70.4347761), (-53.1211734, -70.8667496)),  # Porvenir → Punta Arenas
}
# Lugar cuyo nivel del mar se usa como marea del cruce (solo está guardado en SNAPSHOT_PLACES).
LUGAR_MAREA: dict[str, str] = {"primera_angostura": "punta_delgada"}
TOLERANCIA_EMISION = timedelta(hours=2)   # el pronóstico de marea no puede ser más viejo que esto

FEATURES_VIENTO = ("rafaga_transversal", "rafaga_longitudinal")
FEATURES_MAREA = ("marea_nivel_m", "marea_tasa_m_h", "marea_tasa_abs")


def rumbo(a: tuple[float, float], b: tuple[float, float]) -> float:
    """Rumbo (grados, 0 = norte) de a hacia b."""
    la1, lo1, la2, lo2 = map(math.radians, (a[0], a[1], b[0], b[1]))
    y = math.sin(lo2 - lo1) * math.cos(la2)
    x = math.cos(la1) * math.sin(la2) - math.sin(la1) * math.cos(la2) * math.cos(lo2 - lo1)
    return (math.degrees(math.atan2(y, x)) + 360) % 360


def eje_grados(ruta: str) -> float:
    a, b = EJES[ruta]
    return rumbo(a, b)


def viento_respecto_del_eje(rafaga: float, dir_deg: float | None, eje: float) -> tuple[float, float]:
    """(transversal, longitudinal) en km/h: ráfaga × |sen| y × |cos| del ángulo viento–eje."""
    if dir_deg is None:
        return 0.0, 0.0
    ang = math.radians(dir_deg - eje)
    return rafaga * abs(math.sin(ang)), rafaga * abs(math.cos(ang))


class Mareas:
    """Nivel del mar (m) tal como lo pronosticaba la última corrida anterior a cada momento."""

    def __init__(self, rows: list[dict] | None = None):
        rows = storage.read_rows(storage.FORECAST_SNAPSHOTS) if rows is None else rows
        por_lugar: dict[str, dict[datetime, dict[datetime, float]]] = {}
        for r in rows:
            nivel = num(r.get("sea_level_m"))
            if nivel is None:
                continue
            por_lugar.setdefault(r["place"], {}).setdefault(parse_ts(r["issued_utc"]), {})[parse_ts(r["valid_utc"])] = nivel
        self.emisiones = {lugar: sorted(d) for lugar, d in por_lugar.items()}
        self.datos = por_lugar

    def en(self, lugar: str, t: datetime) -> tuple[float, float] | None:
        """(nivel en m, cambio por hora en m/h) en `t`, o None si no hay pronóstico de esa hora."""
        ems = self.emisiones.get(lugar)
        if not ems:
            return None
        i = bisect.bisect_right(ems, t) - 1
        if i < 0 or t - ems[i] > TOLERANCIA_EMISION:
            return None
        niveles = self.datos[lugar][ems[i]]
        h0 = t.replace(minute=0, second=0, microsecond=0)
        a, b = niveles.get(h0), niveles.get(h0 + timedelta(hours=1))
        if a is None or b is None:
            return None
        frac = (t - h0).total_seconds() / 3600
        return a + (b - a) * frac, b - a


def nombres_de_datos(ruta: str) -> tuple[str, ...]:
    extra = FEATURES_VIENTO + (FEATURES_MAREA if ruta in LUGAR_MAREA else ())
    return tuple(model.FEATURES) + extra


def extender(ruta: str, ts: datetime, x: list[float], mareas: Mareas | None) -> list[float] | None:
    """Vector de siempre (ráfaga, viento, sen, cos) + los datos nuevos. None si falta la marea."""
    sen, cos = x[2], x[3]
    dir_deg = None if (sen == 0 and cos == 0) else (math.degrees(math.atan2(sen, cos)) + 360) % 360
    trans, long_ = viento_respecto_del_eje(x[0], dir_deg, eje_grados(ruta))
    out = list(x) + [trans, long_]
    if ruta in LUGAR_MAREA:
        m = mareas.en(LUGAR_MAREA[ruta], ts) if mareas else None
        if m is None:
            return None
        out += [m[0], m[1], abs(m[1])]
    return out


def muestras(ruta: str, mareas: Mareas | None = None) -> list[tuple[datetime, list[float], int]]:
    """Las mismas lecturas del modelo real, con los datos nuevos agregados (se descartan las sin marea)."""
    mareas = mareas or (Mareas() if ruta in LUGAR_MAREA else None)
    out = []
    for ts, x, y in model.samples_for(ruta):
        e = extender(ruta, ts, x, mareas)
        if e is not None:
            out.append((ts, e, y))
    return out


# ------------------------------------------------------------------ comparación

def _entrenar(train: list, cols: int, ruta: str) -> model.RouteModel:
    w, b, m, s = model._fit([x[:cols] for _, x, _ in train], [y for _, _, y in train])
    return model.RouteModel(kind="trained", weights=w, bias=b, means=m, stds=s, route=ruta)


def comparar(ruta: str, mares: Mareas | None = None, eventos: int | None = None) -> dict:
    """Compara, en el 20 % más reciente: regla base · mismo modelo sin datos nuevos · modelo sombra."""
    datos = sorted(muestras(ruta, mares), key=lambda s: s[0])
    n = len(datos)
    ev = model.events_for(ruta) if eventos is None else eventos
    res = {"ruta": ruta, "muestras": n, "temporales": ev, "datos": nombres_de_datos(ruta)}
    if n < config.MODEL_MIN_SAMPLES or ev < config.MODEL_MIN_POSITIVES:
        res["veredicto"] = (f"todavía no se puede evaluar: hacen falta {config.MODEL_MIN_POSITIVES} "
                            f"suspensiones distintas y {config.MODEL_MIN_SAMPLES} muestras (hay {ev} y {n})")
        return res
    cut = int(n * 0.8)
    train, test = datos[:cut], datos[cut:]
    test_ev = model.distinct_events(test)
    if (test_ev < model.MIN_TEST_EVENTS or sum(1 - y for _, _, y in test) < 2
            or not 0 < sum(y for _, _, y in train) < len(train)):
        res["veredicto"] = (f"todavía no se puede evaluar: el 20 % más reciente necesita al menos "
                            f"{model.MIN_TEST_EVENTS} suspensiones distintas (tiene {test_ev})")
        return res
    ys = [y for _, _, y in test]
    base4 = _entrenar(train, len(model.FEATURES), ruta)
    sombra = _entrenar(train, len(datos[0][1]), ruta)
    b_regla = model.brier([model.prior_probability(x[0], ruta) for _, x, _ in test], ys)
    b_base4 = model.brier([base4.predict_vector(x[:len(model.FEATURES)]) for _, x, _ in test], ys)
    b_sombra = model.brier([sombra.predict_vector(x) for _, x, _ in test], ys)
    res.update(temporales_prueba=test_ev, brier_regla_base=b_regla, brier_mismo_modelo_sin_datos_nuevos=b_base4,
               brier_sombra=b_sombra)
    mejora = (1 - b_sombra / b_base4) * 100 if b_base4 else 0.0
    res["mejora_pct"] = mejora
    res["veredicto"] = (f"MEJORA {mejora:.0f} % el error frente al mismo modelo sin los datos nuevos"
                        if b_sombra < b_base4 else "no mejora: sigue igual o peor que el modelo sin los datos nuevos")
    return res


def exploracion(ruta: str, mares: Mareas | None = None) -> list[tuple[str, float, float, float]]:
    """Pista descriptiva (NO una conclusión): por dato, promedio con el cruce suspendido y con el cruce
    normal, y la diferencia en desvíos estándar. [(nombre, prom_suspendido, prom_normal, diferencia)]"""
    datos = muestras(ruta, mares)
    sus = [x for _, x, y in datos if y]
    nor = [x for _, x, y in datos if not y]
    if not sus or not nor:
        return []
    out = []
    for i, nombre in enumerate(nombres_de_datos(ruta)):
        if nombre in ("dir_seno", "dir_coseno"):
            continue
        todos = [x[i] for _, x, _ in datos]
        media = sum(todos) / len(todos)
        sd = math.sqrt(sum((v - media) ** 2 for v in todos) / len(todos)) or 1.0
        ms, mn = sum(x[i] for x in sus) / len(sus), sum(x[i] for x in nor) / len(nor)
        out.append((nombre, ms, mn, (ms - mn) / sd))
    return out


# ------------------------------------------------------------------ "la vuelta ya se canceló" (Porvenir)

RUTA_ZARPES = "punta_arenas_porvenir"
DATO_PREVIO = "zarpe_anterior_cancelado"


class Zarpes:
    """Zarpes de Punta Arenas ↔ Porvenir con todas sus lecturas, para saber QUÉ SE SABÍA en cada momento."""

    def __init__(self, rows: list[dict] | None = None):
        rows = storage.read_rows(storage.TABSA_SAILINGS) if rows is None else rows
        self.lecturas: dict[tuple, list[tuple[datetime, int]]] = {}
        self.salida: dict[tuple, datetime] = {}
        excluidos = model.non_weather_sailings()
        for r in rows:
            if not r["status"] or not model.is_route_sailing(r, RUTA_ZARPES):
                continue
            if model.sailing_key(r["date"], r["departure"], r["origin"]) in excluidos:
                continue
            try:
                sale = local_to_utc(r["date"], r["departure"])
            except ValueError:
                continue
            k = (r["date"], r["departure"], r["origin"])
            self.salida[k] = sale
            self.lecturas.setdefault(k, []).append((parse_ts(r["ts_utc"]), model.is_disrupted(r["status"])))
        for v in self.lecturas.values():
            v.sort()

    def estado(self, k: tuple, t: datetime) -> int | None:
        """Último estado leído hasta `t` (nunca uno posterior). None si todavía no se había leído."""
        vistos = [y for ts, y in self.lecturas[k] if ts <= t]
        return vistos[-1] if vistos else None

    def anterior(self, k: tuple) -> tuple | None:
        """El zarpe previo del MISMO día (normalmente en sentido contrario). El de ayer no cuenta."""
        previos = [o for o in self.salida if o[0] == k[0] and self.salida[o] < self.salida[k]]
        return max(previos, key=lambda o: self.salida[o], default=None)

    def anterior_cancelado(self, k: tuple, t: datetime) -> int:
        a = self.anterior(k)
        return int(a is not None and self.estado(a, t) == 1)


def muestras_previo(zarpes: Zarpes | None = None) -> list[tuple[datetime, list[float], int]]:
    """Las lecturas del modelo real de Porvenir + 1 si el zarpe anterior ya figuraba cancelado."""
    zarpes = zarpes or Zarpes()
    clima = model._weather_finder(config.ROUTES[RUTA_ZARPES]["places"])
    out = []
    for k, lecturas in zarpes.lecturas.items():
        for ts, y in lecturas:
            if abs(ts - zarpes.salida[k]) > model.SAILING_WINDOW:
                continue
            x = clima(ts)
            if x:
                out.append((ts, x + [float(zarpes.anterior_cancelado(k, ts))], y))
    return sorted(out, key=lambda s: s[0])


def comparar_previo(zarpes: Zarpes | None = None, eventos: int | None = None) -> dict:
    """Mismo modelo con y sin el dato, en el 20 % más reciente. Mismas protecciones que el modelo real."""
    return _comparar_un_dato(muestras_previo(zarpes), eventos)


def _comparar_un_dato(datos: list, eventos: int | None = None) -> dict:
    """Punta Arenas ↔ Porvenir: el modelo de siempre (4 datos) contra el mismo con UN dato más (el último de
    cada muestra), en el 20 % más reciente. Mismas protecciones que el modelo real."""
    n = len(datos)
    ev = model.events_for(RUTA_ZARPES) if eventos is None else eventos
    res = {"muestras": n, "temporales": ev}
    if n < config.MODEL_MIN_SAMPLES or ev < config.MODEL_MIN_POSITIVES:
        res["veredicto"] = (f"todavía no se puede evaluar: hacen falta {config.MODEL_MIN_POSITIVES} "
                            f"suspensiones distintas y {config.MODEL_MIN_SAMPLES} muestras (hay {ev} y {n})")
        return res
    cut = int(n * 0.8)
    train, test = datos[:cut], datos[cut:]
    test_ev = model.distinct_events(test)
    if (test_ev < model.MIN_TEST_EVENTS or sum(1 - y for _, _, y in test) < 2
            or not 0 < sum(y for _, _, y in train) < len(train)):
        res["veredicto"] = (f"todavía no se puede evaluar: el 20 % más reciente necesita al menos "
                            f"{model.MIN_TEST_EVENTS} suspensiones distintas (tiene {test_ev})")
        return res
    ys = [y for _, _, y in test]
    sin = _entrenar(train, len(model.FEATURES), RUTA_ZARPES)
    con = _entrenar(train, len(model.FEATURES) + 1, RUTA_ZARPES)
    b_regla = model.brier([model.prior_probability(x[0], RUTA_ZARPES) for _, x, _ in test], ys)
    b_sin = model.brier([sin.predict_vector(x[:len(model.FEATURES)]) for _, x, _ in test], ys)
    b_con = model.brier([con.predict_vector(x) for _, x, _ in test], ys)
    res.update(temporales_prueba=test_ev, brier_regla_base=b_regla, brier_mismo_modelo_sin_datos_nuevos=b_sin,
               brier_sombra=b_con)
    res["veredicto"] = (f"MEJORA {(1 - b_con / b_sin) * 100:.0f} % el error frente al mismo modelo sin el dato"
                        if b_con < b_sin else "no mejora: sigue igual o peor que el modelo sin el dato")
    return res


def conteo_previo(zarpes: Zarpes | None = None) -> dict:
    """Descriptivo, UNA vez por zarpe ya terminado: ¿qué pasó con el siguiente cuando el anterior se canceló?

    `con_aviso`: casos en que el siguiente todavía figuraba NORMAL cuando ya se veía cancelado el anterior
    (solo ahí el dato adelanta algo); `horas_aviso`: cuánto antes de que TABSA cancelara el siguiente."""
    zarpes = zarpes or Zarpes()
    res = {"tras_cancelado": [0, 0], "tras_normal": [0, 0], "con_aviso": [0, 0], "horas_aviso": []}
    ultima = max((v[-1][0] for v in zarpes.lecturas.values()), default=None)
    for k, lecturas in zarpes.lecturas.items():
        a = zarpes.anterior(k)
        if a is None or ultima is None or zarpes.salida[k] > ultima:
            continue
        final = lecturas[-1][1]
        visto = next((ts for ts, y in zarpes.lecturas[a] if y), None)
        grupo = res["tras_cancelado" if visto and visto <= zarpes.salida[k] else "tras_normal"]
        grupo[0] += 1
        grupo[1] += final
        if visto and visto <= zarpes.salida[k] and zarpes.estado(k, visto) == 0:
            res["con_aviso"][0] += 1
            res["con_aviso"][1] += final
            caida = next((ts for ts, y in lecturas if y and ts > visto), None)
            if caida:
                res["horas_aviso"].append((caida - visto).total_seconds() / 3600)
    return res


# ------------------------------------------------------------------ oleaje estimado (Porvenir)

# km de mar abierto que recorre el viento hasta el punto medio del cruce Punta Arenas ↔ Porvenir, según de dónde
# sopla (grados, 0 = viene del norte). Salen de la costa de OpenStreetMap con scripts/calcular_fetch.py
# (rayos desde -53,2129 / -70,6508, promedio de ±11° por dirección, tope 150 km).
FETCH_KM: dict[float, float] = {
    0.0: 44.1, 22.5: 53.5, 45.0: 23.8, 67.5: 15.6, 90.0: 13.1, 112.5: 13.6, 135.0: 28.2, 157.5: 76.9,
    180.0: 55.8, 202.5: 61.3, 225.0: 30.9, 247.5: 21.1, 270.0: 19.2, 292.5: 17.2, 315.0: 20.3, 337.5: 30.6,
}
G = 9.81
DATO_OLA = "ola_estimada_m"


def fetch_km(dir_deg: float) -> float:
    """Fetch (km) para un viento que viene de `dir_deg`, interpolando entre las dos direcciones vecinas."""
    d = dir_deg % 360
    a = int(d // 22.5) * 22.5
    f = (d - a) / 22.5
    return FETCH_KM[a] * (1 - f) + FETCH_KM[(a + 22.5) % 360] * f


def ola_estimada_m(viento_kmh: float, dir_deg: float | None) -> float:
    """Altura aproximada de la ola (m) levantada por el viento sobre un mar de largo limitado (fórmula de
    fetch limitado del Shore Protection Manual, con tope de mar totalmente desarrollado). Es una ESTIMACIÓN
    gruesa, no una medición: no sabe de profundidad, corrientes ni de olas que vienen de afuera."""
    u = max(viento_kmh / 3.6, 0.1)
    f = (fetch_km(dir_deg) if dir_deg is not None else sum(FETCH_KM.values()) / len(FETCH_KM)) * 1000
    return min(0.0016 * u * math.sqrt(f / G), 0.243 * u * u / G)


def muestras_ola() -> list[tuple[datetime, list[float], int]]:
    """Las lecturas del modelo real de Porvenir + la ola estimada con el viento (y su dirección) de esa lectura."""
    out = []
    for ts, x, y in model.samples_for(RUTA_ZARPES):
        dir_deg = None if (x[2] == 0 and x[3] == 0) else (math.degrees(math.atan2(x[2], x[3])) + 360) % 360
        out.append((ts, x + [ola_estimada_m(x[1], dir_deg)], y))
    return sorted(out, key=lambda s: s[0])


def comparar_ola(eventos: int | None = None) -> dict:
    return _comparar_un_dato(muestras_ola(), eventos)


def texto_ola() -> list[str]:
    datos = muestras_ola()
    c = comparar_ola()
    L = ["■ Punta Arenas ↔ Porvenir · dato nuevo: ola ESTIMADA con el viento y el largo de mar abierto (no medida)",
         f"  Muestras: {c['muestras']} · suspensiones distintas: {c['temporales']}",
         f"  Veredicto: {c['veredicto']}"]
    if "brier_sombra" in c:
        L.append(f"  Error (Brier) en datos nuevos: regla base {c['brier_regla_base']:.3f} · sin el dato "
                 f"{c['brier_mismo_modelo_sin_datos_nuevos']:.3f} · con el dato {c['brier_sombra']:.3f}")
    sus = [x[-1] for _, x, y in datos if y]
    nor = [x[-1] for _, x, y in datos if not y]
    if sus and nor:
        ys = [y for _, _, y in datos]
        L.append("  Pista (no es una conclusión; la ola sale del viento, así que avisa lo mismo que la ráfaga):")
        L.append(f"    ola estimada con el cruce suspendido: promedio {sum(sus) / len(sus):.2f} m, máx. {max(sus):.2f} m"
                 f" · normal: promedio {sum(nor) / len(nor):.2f} m, máx. {max(nor):.2f} m")
        L.append(f"    AUC (1 = separa perfecto): ráfaga {model.auc([x[0] for _, x, _ in datos], ys):.3f}"
                 f" · ola estimada {model.auc([x[-1] for _, x, _ in datos], ys):.3f}")
    L.append("")
    return L


# ------------------------------------------------------------------ ¿máximo o promedio de las dos orillas?

AGREGADOS = {"máximo de los dos puntos (el actual)": max,
             "promedio de los dos puntos": lambda g: sum(g) / len(g)}


def zarpes_con_viento() -> list[tuple[datetime, dict[str, float], int]]:
    """Un caso por zarpe: (hora de salida, ráfaga en cada punto, 1 si no salió normal)."""
    from . import evaluacion
    clima = evaluacion.Clima()
    lugares = config.ROUTES[RUTA_ZARPES]["places"]
    out = []
    for o in evaluacion.observaciones(RUTA_ZARPES):
        i = bisect.bisect_left(clima.tiempos, o.t)
        cerca = sorted((j for j in (i - 1, i) if 0 <= j < len(clima.tiempos)),
                       key=lambda j: abs(clima.tiempos[j] - o.t))
        if not cerca or abs(clima.tiempos[cerca[0]] - o.t) > evaluacion.TOLERANCIA_CLIMA:
            continue
        corrida = clima.corridas[clima.ts[cerca[0]]]
        gustos = {p: num(corrida[p]["gust_kmh"]) for p in lugares if p in corrida}
        if len(gustos) == len(lugares) and None not in gustos.values():
            out.append((o.t, gustos, o.y))
    return out


def _metricas_agregado(casos, agregar) -> dict:
    ys = [y for _, _, y in casos]
    gs = [agregar(list(g.values())) for _, g, _ in casos]
    ps = [model.prior_probability(g, RUTA_ZARPES) for g in gs]
    return {"auc": model.auc(ps, ys), "brier": model.brier(ps, ys),
            "rojo_detectadas": sum(p >= 0.5 for p, y in zip(ps, ys) if y),
            "rojo_falsas": sum(p >= 0.5 for p, y in zip(ps, ys) if not y)}


def comparar_agregado(casos=None) -> dict:
    """Con la MISMA regla base: ¿predice mejor el máximo o el promedio de las ráfagas de las dos orillas?
    Se mide en todos los zarpes y en cada mitad del tiempo por separado (si solo gana en una, no sirve).
    Solo informa: el modelo real sigue usando el máximo."""
    casos = sorted(zarpes_con_viento() if casos is None else casos, key=lambda c: c[0])
    res = {"zarpes": len(casos), "no_normales": sum(y for _, _, y in casos)}
    mitad = len(casos) // 2
    partes = {"todo": casos, "primera mitad": casos[:mitad], "segunda mitad": casos[mitad:]}
    if len(casos) < 30 or res["no_normales"] < config.MODEL_MIN_POSITIVES:
        res["veredicto"] = (f"todavía no se puede evaluar: hacen falta 30 zarpes y {config.MODEL_MIN_POSITIVES} "
                            f"no normales (hay {len(casos)} y {res['no_normales']})")
        return res
    res["metricas"] = {}
    for nombre, cs in partes.items():
        if 0 < sum(y for _, _, y in cs) < len(cs):
            res["metricas"][nombre] = {a: _metricas_agregado(cs, f) for a, f in AGREGADOS.items()}
    claves = list(AGREGADOS)
    gana = all(m[claves[1]]["brier"] < m[claves[0]]["brier"] and m[claves[1]]["auc"] >= m[claves[0]]["auc"]
               for k, m in res["metricas"].items() if k != "todo")
    res["veredicto"] = ("el PROMEDIO predice mejor que el máximo en las dos mitades" if gana and len(res["metricas"]) == 3
                        else "no hay evidencia clara de que el promedio gane al máximo")
    return res


def texto_agregado() -> list[str]:
    c = comparar_agregado()
    L = ["■ Punta Arenas ↔ Porvenir · ¿máximo o promedio de las ráfagas de Punta Arenas y Porvenir?",
         f"  Zarpes medidos: {c['zarpes']} · no normales: {c['no_normales']}",
         f"  Veredicto: {c['veredicto']}"]
    for parte, por_agregado in c.get("metricas", {}).items():
        for nombre, m in por_agregado.items():
            L.append(f"    {parte:14} {nombre:38} AUC {m['auc']:.3f} · Brier {m['brier']:.3f} · "
                     f"rojo: {m['rojo_detectadas']} detectadas, {m['rojo_falsas']} falsas alarmas")
    L.append("")
    return L


def texto_previo() -> list[str]:
    zarpes = Zarpes()
    c, n = comparar_previo(zarpes), conteo_previo(zarpes)
    L = ["■ Punta Arenas ↔ Porvenir · dato nuevo: el zarpe anterior del mismo día ya figura cancelado",
         f"  Muestras: {c['muestras']} · suspensiones distintas: {c['temporales']}",
         f"  Veredicto: {c['veredicto']}"]
    if "brier_sombra" in c:
        L.append(f"  Error (Brier) en datos nuevos: regla base {c['brier_regla_base']:.3f} · sin el dato "
                 f"{c['brier_mismo_modelo_sin_datos_nuevos']:.3f} · con el dato {c['brier_sombra']:.3f}")
    L.append("  Conteo (no es una conclusión), un caso por zarpe:")
    L.append(f"    con el anterior cancelado : {n['tras_cancelado'][1]} de {n['tras_cancelado'][0]} se cancelaron")
    L.append(f"    con el anterior normal    : {n['tras_normal'][1]} de {n['tras_normal'][0]} se cancelaron")
    L.append(f"    el siguiente seguía NORMAL cuando se canceló el anterior: {n['con_aviso'][0]} veces, "
             f"y {n['con_aviso'][1]} terminaron canceladas")
    if n["horas_aviso"]:
        L.append("    horas entre ver el anterior cancelado y que TABSA cancelara el siguiente: "
                 + ", ".join(f"{h:.1f}" for h in sorted(n["horas_aviso"])))
    L.append("")
    return L


# ------------------------------------------------------------------ informe

def texto(rutas: list[str] | None = None) -> str:
    L = ["MODELO EN SOMBRA · solo informa; no se muestra ni cambia ninguna predicción", ""]
    mareas = Mareas()
    for ruta in rutas or list(config.ROUTES):
        c = comparar(ruta, mareas if ruta in LUGAR_MAREA else None)
        L.append(f"■ {config.ROUTES[ruta]['name']} · datos nuevos: "
                 f"{', '.join(c['datos'][len(model.FEATURES):])}  (eje {eje_grados(ruta):.0f}°)")
        L.append(f"  Muestras con todos los datos: {c['muestras']} · suspensiones distintas: {c['temporales']}")
        L.append(f"  Veredicto: {c['veredicto']}")
        if "brier_sombra" in c:
            L.append(f"  Error (Brier, menor es mejor) en datos nuevos: regla base {c['brier_regla_base']:.3f} · "
                     f"mismo modelo sin datos nuevos {c['brier_mismo_modelo_sin_datos_nuevos']:.3f} · "
                     f"sombra {c['brier_sombra']:.3f}")
        pistas = exploracion(ruta, mareas if ruta in LUGAR_MAREA else None)
        if pistas:
            L.append("  Pista (no es una conclusión): promedio con el cruce suspendido vs. normal "
                     "(diferencia en desvíos estándar)")
            for nombre, ms, mn, d in pistas:
                L.append(f"    {nombre:22} {ms:8.2f} vs {mn:8.2f}   ({d:+.2f})")
        L.append("")
    if rutas is None or RUTA_ZARPES in rutas:
        L += texto_previo()
        L += texto_ola()
        L += texto_agregado()
    L.append("Con pocas suspensiones cualquier diferencia puede ser casualidad: no sacar conclusiones antes de tener 8.")
    return "\n".join(L)


def main(argv: list[str] | None = None) -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    print(texto())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
