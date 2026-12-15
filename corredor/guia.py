"""Guía "Antes de cruzar": qué llevar y qué saber antes de viajar a Tierra del Fuego por tierra.

Texto propio, general y orientativo: las reglas de frontera, sanidad y seguros las fijan las autoridades y
cambian; por eso cada respuesta manda a confirmar en las fuentes oficiales (`ENLACES`). Las preguntas se
muestran en la web y también van como datos estructurados para Google (FAQPage), así que lo visible y lo
que lee Google es lo mismo (`preguntas`).

Dos respuestas se arman con datos propios: el horario de atención de cada cruce (config.SERVICE_HOURS) y la
duración de las suspensiones que registramos (snap.episodes).
"""

from __future__ import annotations

from dataclasses import dataclass

from . import config
from .conditions import Snapshot

REVISION = "15/12/2026"

ENLACES: tuple[tuple[str, str, str], ...] = (
    ("TABSA: estado y horarios de los cruces", config.OFFICIAL_URL, "El estado oficial manda."),
    ("SAG Chile: alimentos, plantas y mascotas", "https://www.sag.gob.cl", "Qué se puede y qué no se puede ingresar a Chile."),
    ("Migraciones Argentina", "https://www.migraciones.gob.ar", "Documentos para viajar, menores de edad."),
    ("ChileAtiende", "https://www.chileatiende.gob.cl", "Trámites y requisitos para ingresar a Chile."),
)

# (id, texto): la lista para tildar. El id es estable porque el navegador guarda qué tildaste.
LISTA: tuple[tuple[str, str], ...] = (
    ("doc", "Documento de identidad vigente de cada persona (DNI/cédula o pasaporte)"),
    ("veh", "Documentos del vehículo, licencia de conducir y seguro que cubra Chile"),
    ("menores", "Autorización de viaje de los padres, si viaja un menor sin ellos"),
    ("mascotas", "Papeles sanitarios de las mascotas, si viajan"),
    ("alimentos", "Sin frutas, verduras, carnes, lácteos ni miel que Chile no deja ingresar"),
    ("tanque", "Tanque lleno y algo de abrigo y comida para esperar"),
    ("estado", "Mirar el estado del cruce y el pronóstico antes de salir"),
    ("avisos", "Activar los avisos de Telegram para enterarte si cambia el estado"),
)


@dataclass
class Pregunta:
    id: str
    pregunta: str
    respuesta: str


def _horarios() -> str:
    nombres = {k: v["name"] for k, v in config.ROUTES.items()}
    partes = [f"{nombres[k]}: {d:02d}:00 a {h:02d}:00" for k, (d, h) in config.SERVICE_HOURS.items() if k in nombres]
    base = "; ".join(partes)
    return (f"Horario aproximado de servicio (hora local): {base}. Punta Arenas ↔ Porvenir sale solo en los zarpes "
            "publicados (mirá la tabla de próximos zarpes). Son horarios orientativos: el oficial es el de TABSA, "
            "y un cruce suspendido por viento puede demorar o cancelar los zarpes.")


def _suspensiones(snap: Snapshot) -> str:
    base = ("Esperá con tranquilidad en un lugar con servicios y no vayas directo a la rampa: TABSA reabre apenas "
            "el viento lo permite. Mirá el estado en esta página y activá los avisos de Telegram para enterarte "
            "cuando se reanuda.")
    cerradas = [e for e in snap.episodes if e.end is not None]
    if len(cerradas) < 2:
        return base
    horas = [e.duration(snap.now).total_seconds() / 3600 for e in cerradas]
    return (base + f" Desde que guardamos datos registramos {len(cerradas)} suspensiones que duraron entre "
            f"{min(horas):.1f} y {max(horas):.1f} horas: son pocas, así que no las tomes como una regla.")


def preguntas(snap: Snapshot) -> list[Pregunta]:
    return [
        Pregunta("documentos", "¿Qué documentos necesito para cruzar?",
                 "Cada persona tiene que llevar su documento de identidad vigente (DNI o cédula, o pasaporte, según su "
                 "nacionalidad). El camino por tierra entre Tierra del Fuego y el continente pasa por Chile, así que hay "
                 "controles de frontera. Si no sos argentino ni chileno, confirmá si necesitás visa."),
        Pregunta("vehiculo", "¿Y para el vehículo?",
                 "Llevá los documentos del vehículo, la licencia de conducir vigente y un seguro que cubra circular en "
                 "Chile (para vehículos argentinos se usa el SOAPEX). Verificá con tu aseguradora antes de salir."),
        Pregunta("menores", "¿Qué necesita un menor de edad?",
                 "Si viaja sin uno de sus padres, o con otra persona, suele pedirse una autorización de viaje firmada por "
                 "los padres y certificada. Confirmá el requisito vigente en Migraciones antes de viajar."),
        Pregunta("mascotas", "¿Puedo viajar con mi mascota?",
                 "Sí, pero para ingresar a Chile se piden papeles sanitarios (certificado veterinario y vacunas al día). "
                 "Revisá el trámite en el SAG antes de viajar y llevá todo impreso."),
        Pregunta("alimentos", "¿Puedo llevar comida?",
                 "Chile controla muy de cerca lo que ingresa: frutas, verduras, carnes, lácteos, miel y semillas suelen "
                 "estar prohibidos o requerir certificado. Lo mejor es no llevarlos y declarar siempre lo que tengas: "
                 "las multas pueden ser altas."),
        Pregunta("horarios", "¿En qué horario funcionan los cruces?", _horarios()),
        Pregunta("llegar", "¿Con cuánta anticipación conviene llegar?",
                 "Llegá con tiempo de sobra, sobre todo en verano, fines de semana largos y feriados, cuando se forman "
                 "filas. Si el viento viene fuerte, el servicio puede demorar o suspenderse: mirá el estado antes de salir."),
        Pregunta("suspension", "¿Qué hago si suspenden el cruce?", _suspensiones(snap)),
        Pregunta("viento", "¿Cómo sé si va a cruzar?",
                 "El estado oficial lo publica TABSA y es el que vale. Nosotros sumamos una estimación de la probabilidad "
                 "de suspensión por viento para las próximas horas, la mejor hora para salir y un aviso por Telegram cuando "
                 "el estado cambia. Es experimental: confirmá siempre con TABSA."),
    ]


def faq_jsonld(snap: Snapshot) -> dict:
    return {"@context": "https://schema.org", "@type": "FAQPage", "inLanguage": "es",
            "mainEntity": [{"@type": "Question", "name": p.pregunta,
                            "acceptedAnswer": {"@type": "Answer", "text": p.respuesta}} for p in preguntas(snap)]}
