"""Renderiza páginas que se arman con JavaScript usando Chrome/Edge "headless".

No instala nada: usa el navegador que ya está en la máquina (los servidores de
GitHub Actions traen Google Chrome; en Windows sirve Chrome o Edge).
Se puede forzar uno con la variable de entorno CHROME_PATH.
"""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

_CANDIDATES_PATH = ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser", "chrome", "msedge")
_CANDIDATES_WIN = (
    r"%ProgramFiles%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Google\Chrome\Application\chrome.exe",
    r"%LocalAppData%\Google\Chrome\Application\chrome.exe",
    r"%ProgramFiles(x86)%\Microsoft\Edge\Application\msedge.exe",
    r"%ProgramFiles%\Microsoft\Edge\Application\msedge.exe",
)
_CANDIDATES_MAC = (
    "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
    "/Applications/Microsoft Edge.app/Contents/MacOS/Microsoft Edge",
)


class BrowserNotFound(RuntimeError):
    pass


def find_browser() -> str:
    """Ruta del navegador a usar, o BrowserNotFound."""
    env = os.environ.get("CHROME_PATH", "").strip()
    if env:
        return env
    for name in _CANDIDATES_PATH:
        found = shutil.which(name)
        if found:
            return found
    for raw in _CANDIDATES_WIN if sys.platform == "win32" else _CANDIDATES_MAC:
        path = Path(os.path.expandvars(raw))
        if path.exists():
            return str(path)
    raise BrowserNotFound("no se encontró Chrome/Chromium/Edge (se puede indicar con CHROME_PATH)")


def render_dom(url: str, wait_ms: int = 15000, timeout_s: int = 90) -> str:
    """Abre `url`, deja correr el JavaScript hasta `wait_ms` y devuelve el HTML resultante."""
    with tempfile.TemporaryDirectory(prefix="corredor-chrome-") as profile:
        cmd = [
            find_browser(),
            "--headless=new",
            "--disable-gpu",
            "--no-first-run",
            "--no-default-browser-check",
            "--disable-extensions",
            "--mute-audio",
            f"--user-data-dir={profile}",
            f"--virtual-time-budget={wait_ms}",
            "--dump-dom",
            url,
        ]
        if os.environ.get("CI"):  # servidores de GitHub: máquina descartable
            cmd.insert(1, "--no-sandbox")
        result = subprocess.run(cmd, capture_output=True, timeout=timeout_s)
    html = result.stdout.decode("utf-8", errors="replace")
    if result.returncode != 0 or "<html" not in html.lower():
        err = result.stderr.decode("utf-8", errors="replace").strip().splitlines()[-1:] or [""]
        raise RuntimeError(f"el navegador terminó con código {result.returncode}: {err[0][:200]}")
    return html


def screenshot_jpg(html: str, out: Path, width: int, height: int, quality: int = 90, scale: float = 1.0) -> Path:
    """Dibuja `html` en Chrome (sin pantalla) y guarda la captura como JPG en `out`.

    Usa el protocolo de depuración de Chrome con el cliente WebSocket que ya tiene el proyecto
    (`ais/websocket.py`): la captura por línea de comandos solo sabe hacer PNG.
    """
    import base64
    import json
    import time
    import urllib.request

    from ais import websocket as ws

    with tempfile.TemporaryDirectory(prefix="corredor-chrome-", ignore_cleanup_errors=True) as profile:
        pagina = Path(profile) / "tarjeta.html"
        pagina.write_text(html, encoding="utf-8")
        cmd = [find_browser(), "--headless=new", "--disable-gpu", "--no-first-run", "--no-default-browser-check",
               "--disable-extensions", "--mute-audio", "--hide-scrollbars", "--remote-debugging-port=0",
               f"--user-data-dir={profile}", f"--window-size={width},{height}", "about:blank"]
        if os.environ.get("CI"):
            cmd.insert(1, "--no-sandbox")
        proc = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            archivo_puerto, puerto = Path(profile) / "DevToolsActivePort", None
            for _ in range(100):   # hasta ~20 s a que Chrome diga en qué puerto escucha
                if archivo_puerto.exists() and archivo_puerto.read_text().strip():
                    puerto = archivo_puerto.read_text().split()[0]
                    break
                time.sleep(0.2)
            if puerto is None:
                raise RuntimeError("Chrome no abrió el puerto de control")
            paginas = json.load(urllib.request.urlopen(f"http://127.0.0.1:{puerto}/json", timeout=10))
            destino = next(p for p in paginas if p["type"] == "page")
            con = ws.connect(destino["webSocketDebuggerUrl"], timeout=60)
            n = [0]

            def llamar(metodo, **params):
                n[0] += 1
                con.send_text(json.dumps({"id": n[0], "method": metodo, "params": params}))
                while True:
                    m = json.loads(con.recv())
                    if m.get("id") == n[0]:
                        if "error" in m:
                            raise RuntimeError(f"Chrome: {m['error']}")
                        return m.get("result")

            llamar("Emulation.setDeviceMetricsOverride", width=width, height=height,
                   deviceScaleFactor=scale, mobile=False)
            llamar("Page.navigate", url=pagina.as_uri())
            time.sleep(1.5)   # que cargue y se dibuje (la tarjeta no usa nada de internet)
            foto = llamar("Page.captureScreenshot", format="jpeg", quality=quality)
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(base64.b64decode(foto["data"]))
            con.close()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)   # Windows no deja borrar el perfil mientras Chrome siga abierto
            except subprocess.TimeoutExpired:
                proc.kill()
    return out
