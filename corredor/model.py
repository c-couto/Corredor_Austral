"""Modelo de riesgo: probabilidad de que un cruce NO esté normal, aprendida de nuestros datos.

Cómo aprende (todo con Python puro, sin costo):
  - Cada lectura de TABSA es un ejemplo: viento en ese momento -> estado real.
      * Primera Angostura y Río Verde: tabla "Estado del cruce".
      * Punta Arenas ↔ Porvenir: estado de cada salida programada, observado
        dentro de la hora anterior o posterior a su horario.
  - Variables: ráfaga, viento medio y dirección del viento (seno y coseno).
  - Regresión logística con regularización (evita "memorizar" pocos casos).

Protecciones:
  - Mientras no haya datos suficientes (config.MODEL_MIN_*), se usa una regla
    base: una curva sobre la ráfaga (config.PRIOR_*).
  - Las suspensiones se cuentan por EVENTO (un temporal = 1, aunque dure 7 lecturas)
    y cada zarpe cancelado una sola vez. Contar lecturas inflaba los números: con
    2 temporales ya parecía que había 10 suspensiones.
  - El modelo aprendido solo reemplaza a la regla base si predice MEJOR que ella
    en datos que no usó para aprender (los más recientes), medido con el puntaje
    de Brier (error cuadrático de la probabilidad; más bajo es mejor).

Se reentrena una vez por día dentro del workflow y se guarda en data/model/modelo.json.
"""

from __future__ import annotations

import bisect
import json
import math
import unicodedata
from dataclasses import asdict, dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

from . import config, storage
from .sources import num
from .timeutil import format_ts, local_to_utc, parse_ts

FEATURES = ("rafaga_kmh", "viento_kmh", "dir_seno", "dir_coseno")
SAILING_WINDOW = timedelta(hours=1)
WEATHER_GAP = timedelta(minutes=35)  # una lectura sin clima propio usa el de la corrida vecina
MIN_TEST_EVENTS = 2  # temporales distintos que debe tener la prueba con datos nuevos

# Puertos de cada cruce con horario. TABSA publica en la misma tabla otras rutas
# (Puerto Natales -> Puerto Edén, Punta Arenas -> Puerto Williams...) que NO son de este cruce.
SCHEDULED_PORTS: dict[str, frozenset[str]] = {
    "punta_arenas_porvenir": frozenset({"punta arenas", "porvenir"}),
}


def _port(name: str) -> str:
    """Nombre de puerto normalizado: sin tildes, en minúsculas y sin espacios de más."""
    plain = unicodedata.normalize("NFKD", name or "").encode("ascii", "ignore").decode()
    return " ".join(plain.lower().split())


# Zarpes que se canceló por un motivo que NO es el clima (avería, tripulación...), anotados a mano con
# `python -m corredor causa-zarpe`. Se guardan en la tabla manual de eventos (sin formato nuevo).
CAUSA_NO_CLIMA = "zarpe_no_clima"
CAUSA_REVERTIDA = "zarpe_clima_revertido"   # deshace una nota equivocada: gana la última


def sailing_key(date: str, departure: str, origin: str) -> tuple[str, str, str]:
    return (date.strip(), departure.strip(), _port(origin))


def non_weather_sailings() -> set[tuple[str, str, str]]:
    """Zarpes (fecha, hora, puerto de origen) marcados como cancelados por una causa que no es el clima."""
    estado: dict[tuple[str, str, str], bool] = {}
    for r in sorted(storage.read_rows(storage.EVENTS), key=lambda r: r["ts_utc"]):
        if r["kind"] in (CAUSA_NO_CLIMA, CAUSA_REVERTIDA):
            partes = (r["place"] or "").split(None, 2)
            if len(partes) == 3:
                estado[sailing_key(*partes)] = r["kind"] == CAUSA_NO_CLIMA
    return {k for k, marcado in estado.items() if marcado}


def is_route_sailing(row: dict, route_key: str) -> bool:
    """True si el zarpe (fila de tabsa_programados) es del cruce `route_key`."""
    ports = SCHEDULED_PORTS.get(route_key)
    if not ports:
        return False
    origin, destination = _port(row.get("origin", "")), _port(row.get("destination", ""))
    return origin != destination and origin in ports and destination in ports


# ------------------------------------------------------------------ utilidades

def sigmoid(z: float) -> float:
    if z >= 0:
        return 1 / (1 + math.exp(-z))
    e = math.exp(z)
    return e / (1 + e)


def level_for_prob(p: float | None) -> str | None:
    if p is None:
        return None
    for limit, name in config.RISK_LEVELS:
        if p >= limit:
            return name
    return "bajo"


def prior_probability(gust_kmh: float | None, route: str | None = None) -> float | None:
    """Regla base: curva sobre la ráfaga. Cada cruce puede tener la suya (config.PRIOR_BY_ROUTE)."""
    if gust_kmh is None:
        return None
    center, scale = config.PRIOR_BY_ROUTE.get(route, (config.PRIOR_CENTER_KMH, config.PRIOR_SCALE_KMH))
    return sigmoid((gust_kmh - center) / scale)


def vector(gust: float, wind: float | None, dir_deg: float | None) -> list[float]:
    wind = wind if wind is not None else gust * 0.6
    if dir_deg is None:
        s = c = 0.0
    else:
        s, c = math.sin(math.radians(dir_deg)), math.cos(math.radians(dir_deg))
    return [gust, wind, s, c]


def is_disrupted(status: str) -> int:
    """1 si el estado NO es normal (suspendido, cerrado, demorado...), 0 si es normal."""
    return 0 if status.strip().upper() == "NORMAL" else 1


def model_path() -> Path:
    return config.DATA_DIR.joinpath(*config.MODEL_PATH_PARTS)


# ------------------------------------------------------------------ modelo

@dataclass
class RouteModel:
    kind: str = "prior"                 # "prior" (regla base) | "trained" (aprendido)
    weights: list[float] = field(default_factory=list)
    bias: float = 0.0
    means: list[float] = field(default_factory=list)
    stds: list[float] = field(default_factory=list)
    n_samples: int = 0
    n_positive: int = 0                 # lecturas no normales
    n_events: int = 0                   # suspensiones contadas por evento / zarpe
    trained_utc: str = ""
    reason: str = ""                    # por qué se usa este modelo (se muestra en la web)
    metrics: dict = field(default_factory=dict)
    route: str = ""                     # a qué cruce pertenece (elige su regla base)

    def predict(self, gust: float | None, wind: float | None = None, dir_deg: float | None = None) -> float | None:
        if gust is None:
            return None
        return self.predict_vector(vector(gust, wind, dir_deg))

    def predict_vector(self, x: list[float]) -> float:
        if self.kind != "trained":
            return prior_probability(x[0], self.route or None)
        z = self.bias + sum(w * (xi - m) / s for w, xi, m, s in zip(self.weights, x, self.means, self.stds))
        return sigmoid(z)


def _solve(a: list[list[float]], b: list[float]) -> list[float]:
    """Resuelve a·x = b (eliminación gaussiana con pivoteo; matrices chicas)."""
    n = len(b)
    m = [row[:] + [b[i]] for i, row in enumerate(a)]
    for col in range(n):
        piv = max(range(col, n), key=lambda r: abs(m[r][col]))
        m[col], m[piv] = m[piv], m[col]
        if abs(m[col][col]) < 1e-12:
            raise ArithmeticError("sistema singular")
        for r in range(col + 1, n):
            f = m[r][col] / m[col][col]
            for c in range(col, n + 1):
                m[r][c] -= f * m[col][c]
    x = [0.0] * n
    for r in range(n - 1, -1, -1):
        x[r] = (m[r][n] - sum(m[r][c] * x[c] for c in range(r + 1, n))) / m[r][r]
    return x


def _fit(xs: list[list[float]], ys: list[int], l2: float = 0.01, iters: int = 25):
    """Regresión logística regularizada por el método de Newton (converge en ~10 pasos)."""
    n, k = len(xs), len(xs[0])
    means = [sum(x[j] for x in xs) / n for j in range(k)]
    stds = [math.sqrt(sum((x[j] - means[j]) ** 2 for x in xs) / n) or 1.0 for j in range(k)]
    zs = [[1.0] + [(x[j] - means[j]) / stds[j] for j in range(k)] for x in xs]  # 1.0 = término fijo
    lam = max(1.0, l2 * n)  # regularización (no se aplica al término fijo)
    beta = [0.0] * (k + 1)
    for _ in range(iters):
        grad = [0.0] * (k + 1)
        hess = [[0.0] * (k + 1) for _ in range(k + 1)]
        for z, y in zip(zs, ys):
            p = sigmoid(sum(bj * zj for bj, zj in zip(beta, z)))
            wgt, err = p * (1 - p), p - y
            for i in range(k + 1):
                grad[i] += err * z[i]
                for j in range(i, k + 1):
                    hess[i][j] += wgt * z[i] * z[j]
        for i in range(k + 1):
            for j in range(i):
                hess[i][j] = hess[j][i]
            if i:
                grad[i] += lam * beta[i]
                hess[i][i] += lam
        step = _solve(hess, grad)
        beta = [bj - sj for bj, sj in zip(beta, step)]
        if max(abs(s) for s in step) < 1e-6:
            break
    return beta[1:], beta[0], means, stds


def brier(probs: list[float], ys: list[int]) -> float:
    return sum((p - y) ** 2 for p, y in zip(probs, ys)) / len(ys)


def auc(probs: list[float], ys: list[int]) -> float | None:
    """Probabilidad de que un caso suspendido tenga más riesgo que uno normal."""
    pos = [p for p, y in zip(probs, ys) if y]
    neg = [p for p, y in zip(probs, ys) if not y]
    if not pos or not neg:
        return None
    wins = sum(1.0 if p > q else 0.5 if p == q else 0.0 for p in pos for q in neg)
    return wins / (len(pos) * len(neg))


def distinct_events(samples: list[tuple[datetime, list[float], int]]) -> int:
    """Temporales distintos dentro de una serie: cada paso de normal a no normal cuenta 1.
    Una serie que ya empieza "en suspensión" no suma ese primero (puede venir de antes)."""
    n, prev = 0, 1
    for _, _, y in sorted(samples, key=lambda s: s[0]):
        n += bool(y) and not prev
        prev = y
    return n


def train(samples: list[tuple[datetime, list[float], int]], now: datetime | None = None,
          events: int | None = None, route: str | None = None) -> RouteModel:
    """Entrena con [(hora, variables, 1 si no normal)] y decide si supera a la regla base.

    `events`: suspensiones contadas por evento (ver events_for). Es lo que decide si hay
    suficientes; si no se pasa, se usan las lecturas no normales."""
    now = now or datetime.now(timezone.utc)
    samples = sorted(samples, key=lambda s: s[0])
    n, pos = len(samples), sum(y for _, _, y in samples)
    ev = pos if events is None else events
    base = dict(n_samples=n, n_positive=pos, n_events=ev, trained_utc=format_ts(now), route=route or "")
    if n < config.MODEL_MIN_SAMPLES or ev < config.MODEL_MIN_POSITIVES or pos == 0 or pos == n:
        return RouteModel(kind="prior", **base, reason=(
            f"Regla base: hacen falta al menos {config.MODEL_MIN_POSITIVES} suspensiones distintas "
            f"(temporales o zarpes cancelados) y {config.MODEL_MIN_SAMPLES} muestras (hay {ev} y {n})."))

    # Validación: aprende con el 80 % más viejo y se prueba con el 20 % más reciente, que NO usó.
    # Sin esa prueba no hay "aprendido": un modelo medido con los mismos datos que aprendió
    # siempre parece bueno. Y la prueba tiene que incluir al menos 2 temporales distintos.
    cut = int(n * 0.8)
    train_s, test_s = samples[:cut], samples[cut:]
    test_events = distinct_events(test_s)
    test_ok = (test_events >= MIN_TEST_EVENTS and sum(1 - y for _, _, y in test_s) >= 2
               and 0 < sum(y for _, _, y in train_s) < len(train_s))
    if not test_ok:
        return RouteModel(kind="prior", **base, reason=(
            f"Regla base: todavía no hay datos nuevos para probar el modelo "
            f"(el 20 % más reciente necesita al menos {MIN_TEST_EVENTS} suspensiones distintas; tiene {test_events})."))
    w, b, m, s = _fit([x for _, x, _ in train_s], [y for _, _, y in train_s])
    trial = RouteModel(kind="trained", weights=w, bias=b, means=m, stds=s, route=route or "")
    ys = [y for _, _, y in test_s]
    p_model = [trial.predict_vector(x) for _, x, _ in test_s]
    p_prior = [prior_probability(x[0], route) for _, x, _ in test_s]
    metrics = {
        "evaluado_en": "datos nuevos (20 % más reciente)",
        "temporales_prueba": test_events,
        "brier_modelo": round(brier(p_model, ys), 4),
        "brier_regla_base": round(brier(p_prior, ys), 4),
        "auc_modelo": None if auc(p_model, ys) is None else round(auc(p_model, ys), 3),
    }
    if metrics["brier_modelo"] >= metrics["brier_regla_base"]:
        return RouteModel(kind="prior", **base, metrics=metrics,
                          reason="Regla base: el modelo aprendido todavía no predice mejor que ella.")

    w, b, m, s = _fit([x for _, x, _ in samples], [y for _, _, y in samples])  # final, con todo
    return RouteModel(kind="trained", weights=w, bias=b, means=m, stds=s, **base, metrics=metrics,
                      reason=f"Aprendido de {n} muestras con {ev} suspensiones distintas.")


# ------------------------------------------------------------------ datos de entrenamiento

def _weather_runs() -> dict[str, dict[str, dict]]:
    runs: dict[str, dict[str, dict]] = {}
    for r in storage.read_rows(storage.WEATHER):
        runs.setdefault(r["ts_utc"], {})[r["place"]] = r
    return runs


def route_vector(by_place: dict[str, dict], places) -> list[float] | None:
    rows = [by_place[p] for p in places if p in by_place]
    gusts = [g for g in (num(r["gust_kmh"]) for r in rows) if g is not None]
    if not gusts:
        return None
    winds = [w for w in (num(r["wind_kmh"]) for r in rows) if w is not None]
    return vector(max(gusts), max(winds) if winds else None, num(rows[0]["wind_dir_deg"]))


def _weather_finder(places):
    """Función hora -> variables del clima de esa corrida o, si el clima falló justo ahí, de la corrida
    con clima más cercana (hasta WEATHER_GAP). Sin esto se perdía la etiqueta de TABSA, también de
    suspensiones reales, cada vez que Open-Meteo no respondía."""
    runs = _weather_runs()
    usable = sorted((parse_ts(ts), x) for ts, x in ((ts, route_vector(bp, places)) for ts, bp in runs.items()) if x)
    times = [t for t, _ in usable]

    def find(t: datetime) -> list[float] | None:
        i = bisect.bisect_left(times, t)
        near = [j for j in (i - 1, i) if 0 <= j < len(times)]
        if not near:
            return None
        j = min(near, key=lambda j: abs(times[j] - t))
        return usable[j][1] if abs(times[j] - t) <= WEATHER_GAP else None

    return find


def samples_for(route_key: str) -> list[tuple[datetime, list[float], int]]:
    route = config.ROUTES[route_key]
    weather_at = _weather_finder(route["places"])
    out = []
    if route.get("tabsa"):
        for r in storage.read_rows(storage.TABSA_STATE):
            if r["crossing"] == route["tabsa"] and r["status"]:
                ts = parse_ts(r["ts_utc"])
                x = weather_at(ts)
                if x:
                    out.append((ts, x, is_disrupted(r["status"])))
    if route.get("scheduled"):
        excluidos = non_weather_sailings()
        for r in storage.read_rows(storage.TABSA_SAILINGS):
            if not r["status"] or not is_route_sailing(r, route_key):
                continue
            if sailing_key(r["date"], r["departure"], r["origin"]) in excluidos:
                continue   # causa que no es el clima: no enseña nada sobre el viento
            ts = parse_ts(r["ts_utc"])
            if abs(ts - local_to_utc(r["date"], r["departure"])) <= SAILING_WINDOW:
                x = weather_at(ts)
                if x:
                    out.append((ts, x, is_disrupted(r["status"])))
    return out


def events_for(route_key: str) -> int:
    """Cuántas suspensiones DISTINTAS hubo: cada vez que el estado pasa de normal a no normal
    cuenta 1 (un temporal de 3,5 h es 1, no 7 lecturas), y cada zarpe cancelado cuenta 1
    aunque TABSA lo haya mostrado en varias lecturas (se toma el último estado leído)."""
    route = config.ROUTES[route_key]
    n = 0
    if route.get("tabsa"):
        rows = sorted((r for r in storage.read_rows(storage.TABSA_STATE)
                       if r["crossing"] == route["tabsa"] and r["status"]), key=lambda r: r["ts_utc"])
        prev = 0
        for r in rows:
            cur = is_disrupted(r["status"])
            n += cur and not prev
            prev = cur
    if route.get("scheduled"):
        last: dict[tuple, tuple[str, str]] = {}
        excluidos = non_weather_sailings()
        for r in storage.read_rows(storage.TABSA_SAILINGS):
            if (r["status"] and is_route_sailing(r, route_key)
                    and sailing_key(r["date"], r["departure"], r["origin"]) not in excluidos):
                k = (r["date"], r["departure"], _port(r["origin"]))
                if k not in last or r["ts_utc"] >= last[k][0]:
                    last[k] = (r["ts_utc"], r["status"])
        n += sum(is_disrupted(st) for _, st in last.values())
    return n


# ------------------------------------------------------------------ guardar / cargar

def train_all(now: datetime | None = None) -> dict[str, RouteModel]:
    models = {key: train(samples_for(key), now, events=events_for(key), route=key) for key in config.ROUTES}
    path = model_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"version": 1, "trained_utc": format_ts(now or datetime.now(timezone.utc)),
               "features": FEATURES, "routes": {k: asdict(m) for k, m in models.items()}}
    path.write_text(json.dumps(payload, ensure_ascii=False, indent=1) + "\n", encoding="utf-8", newline="\n")
    return models


def load() -> dict[str, RouteModel]:
    models = {key: RouteModel(reason="Regla base: todavía no se entrenó el modelo.", route=key) for key in config.ROUTES}
    path = model_path()
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            for key, m in data.get("routes", {}).items():
                if key in models:
                    models[key] = RouteModel(**{**m, "route": key})
        except (ValueError, TypeError) as e:
            print(f"[aviso] modelo ilegible, se usa la regla base: {e}")
    return models


def is_stale(now: datetime | None = None) -> bool:
    """True si el modelo no se entrenó hoy (UTC)."""
    now = now or datetime.now(timezone.utc)
    path = model_path()
    if not path.exists():
        return True
    try:
        trained = parse_ts(json.loads(path.read_text(encoding="utf-8"))["trained_utc"])
    except (ValueError, KeyError):
        return True
    return trained.date() != now.date()
