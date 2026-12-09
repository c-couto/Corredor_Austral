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


TEXTO_PRUEBA = ("🧪 Mensaje de prueba de Corredor Austral. Si lo ves, los avisos están bien "
                "configurados. No indica ningún cambio en los cruces.")


def prueba() -> tuple[bool, str]:
    """Manda el mensaje de prueba. Devuelve (¿todo bien?, explicación). Nunca muestra el token ni el chat."""
    if not is_configured():
        return False, ("No se envió: faltan los Secrets TELEGRAM_BOT_TOKEN y/o TELEGRAM_CHAT_ID "
                       "(Settings → Secrets and variables → Actions → Secrets).")
    try:
        send(TEXTO_PRUEBA)
    except RuntimeError as e:
        error = str(e)
        if "401" in error or "404" in error:
            pista = "El token no es válido: revisá TELEGRAM_BOT_TOKEN."
        elif "400" in error or "403" in error:
            pista = ("Revisá TELEGRAM_CHAT_ID (@nombre_del_canal) y que el bot sea administrador "
                     "del canal, con permiso para publicar.")
        else:
            pista = "Puede ser un problema de conexión: probá de nuevo en unos minutos."
        return False, f"No se envió. {pista} ({error})"

    # El error que no se nota: los avisos van a un lado y el botón de la web lleva a otro.
    chat = os.environ["TELEGRAM_CHAT_ID"].strip()
    boton = config.TELEGRAM_URL
    if not boton:
        return True, ("Enviado. Falta la Variable CORREDOR_TELEGRAM_URL: la web todavía no muestra "
                      "el botón para suscribirse.")
    distinto = chat.startswith("@") and boton.casefold() != f"https://t.me/{chat[1:]}".casefold()
    if distinto or chat.isdigit():  # un número sin signo es un chat privado, no un canal
        return False, (f"Enviado, PERO no es al canal del botón de la web ({boton}): quien se suscriba "
                       "no va a recibir nada. TELEGRAM_CHAT_ID y CORREDOR_TELEGRAM_URL tienen que ser "
                       "el mismo canal.")
    return True, f"Enviado. Comprobá que el mensaje apareció en {boton}"
