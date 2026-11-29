"""Envío de mensajes por Telegram (gratis).

Necesita dos variables de entorno, que en GitHub se cargan como Secrets
(NUNCA en el código):
  TELEGRAM_BOT_TOKEN  el token que da @BotFather al crear el bot
  TELEGRAM_CHAT_ID    a dónde mandar: un canal (@nombre_del_canal) o un chat/grupo (número)

Si faltan, no se envía nada y no es un error: así el workflow anda igual
mientras Telegram no esté configurado.
"""

from __future__ import annotations

import os
import urllib.request
import uuid
from pathlib import Path

from .. import config, net

API_URL = "https://api.telegram.org/bot{token}/sendMessage"
PHOTO_URL = "https://api.telegram.org/bot{token}/sendPhoto"


def is_configured() -> bool:
    return bool(os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"))


def send(text: str) -> bool:
    """Envía `text`. Devuelve False si Telegram no está configurado."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not (token and chat_id):
        print("Telegram no configurado (faltan TELEGRAM_BOT_TOKEN / TELEGRAM_CHAT_ID): no se envía.")
        return False
    try:
        net.post_json(API_URL.format(token=token), {
            "chat_id": chat_id,
            "text": text,
            "disable_web_page_preview": True,
        })
    except Exception as e:
        # Que el token nunca aparezca en un mensaje de error (los errores se guardan en el repo).
        raise RuntimeError(f"Telegram: {str(e).replace(token, '***')}") from None
    return True


def multipart(fields: dict[str, str], file_field: str, filename: str, content: bytes,
              content_type: str) -> tuple[bytes, str]:
    """Cuerpo `multipart/form-data` (Telegram lo pide para subir una foto). Devuelve (cuerpo, Content-Type)."""
    limite = uuid.uuid4().hex
    crlf = chr(13) + chr(10)
    partes = []
    for nombre, valor in fields.items():
        partes.append(crlf.join([f"--{limite}", f'Content-Disposition: form-data; name="{nombre}"', "",
                                 valor, ""]).encode("utf-8"))
    partes.append(crlf.join([f"--{limite}",
                             f'Content-Disposition: form-data; name="{file_field}"; filename="{filename}"',
                             f"Content-Type: {content_type}", "", ""]).encode("utf-8"))
    partes.append(content + crlf.encode())
    partes.append(f"--{limite}--{crlf}".encode("utf-8"))
    return b"".join(partes), f"multipart/form-data; boundary={limite}"


def send_photo(path: Path, caption: str = "") -> bool:
    """Envía la imagen (JPG) al mismo chat. Devuelve False si Telegram no está configurado."""
    token = os.environ.get("TELEGRAM_BOT_TOKEN", "").strip()
    chat_id = os.environ.get("TELEGRAM_CHAT_ID", "").strip()
    if not (token and chat_id):
        return False
    cuerpo, tipo = multipart({"chat_id": chat_id, "caption": caption}, "photo", "corredor-austral.jpg",
                             Path(path).read_bytes(), "image/jpeg")
    req = urllib.request.Request(PHOTO_URL.format(token=token), data=cuerpo, method="POST",
                                 headers={"User-Agent": config.USER_AGENT, "Content-Type": tipo})
    try:
        with urllib.request.urlopen(req, timeout=config.HTTP_TIMEOUT_S) as r:
            r.read()
    except Exception as e:
        raise RuntimeError(f"Telegram (foto): {str(e).replace(token, '***')}") from None
    return True
