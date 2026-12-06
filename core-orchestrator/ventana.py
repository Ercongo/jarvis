"""
La ventana de la interfaz de Athena, para cuando solo hay una pantalla (5/12/2026).

Órdenes (voz o Telegram):
  «minimízate» / «escóndete» / «minimiza la interfaz»          → se minimiza (sigue oyendo y trabajando)
  «vuelve» / «muéstrate» / «aparece» / «pantalla completa»      → vuelve a pantalla completa, delante
  «modo ventana» / «hazte pequeña» / «ponte en una ventana»     → ventana a la derecha, un tercio de la pantalla
Atajo de teclado: Ctrl+Alt+A la esconde o la saca (lo registra solo en GNOME o Xfce, sin contraseña).
Desde un script:  python3 ventana.py minimizar|mostrar|ventana|alternar|atajo
La ventana se reconoce por el id que guarda arrancar_jarvis.sh (~/.cache/jarvis_ventana) o por su título «Jarvis».
"""

from __future__ import annotations

import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

HOME = Path.home()
ATAJO = "<Primary><Alt>a"


def _sh(*cmd: str, timeout: float = 4) -> str:
    try:
        return subprocess.run(list(cmd), capture_output=True, text=True, timeout=timeout).stdout
    except (OSError, subprocess.TimeoutExpired):
        return ""


def wid() -> str | None:
    """El id de la ventana de la interfaz (hexadecimal, como lo usa wmctrl)."""
    try:
        n = int((HOME / ".cache/jarvis_ventana").read_text().strip(), 16)
        if shutil.which("wmctrl") and f"{n:#010x}" in _sh("wmctrl", "-l").lower():
            return f"{n:#010x}"
    except (OSError, ValueError):
        pass
    for linea in _sh("wmctrl", "-l").splitlines():           # el título de la interfaz siempre empieza por «Jarvis»
        p = linea.split(None, 3)
        if len(p) == 4 and re.match(r"^Jarvis(\b| [—-])", p[3]):
            return p[0]
    if shutil.which("xdotool"):
        ids = _sh("xdotool", "search", "--name", "^Jarvis").split()
        if ids:
            return f"{int(ids[0]):#010x}"
    return None


def minimizada(w: str) -> bool:
    return "_NET_WM_STATE_HIDDEN" in _sh("xprop", "-id", w, "_NET_WM_STATE")


def minimizar() -> bool:
    w = wid()
    if not w:
        return False
    if shutil.which("xdotool"):
        subprocess.run(["xdotool", "windowminimize", str(int(w, 16))], timeout=4)
    else:
        subprocess.run(["wmctrl", "-i", "-r", w, "-b", "add,hidden"], timeout=4)
    return True


def mostrar(completa: bool = True) -> bool:
    w = wid()
    if not w:
        return False
    subprocess.run(["wmctrl", "-i", "-r", w, "-b", "remove,hidden"], timeout=4)
    subprocess.run(["wmctrl", "-i", "-a", w], timeout=4)
    if completa:
        time.sleep(0.2)
        subprocess.run(["wmctrl", "-i", "-r", w, "-b", "add,fullscreen"], timeout=4)
    return True


def en_ventana() -> bool:
    """Ventana normal a la derecha (un tercio del ancho, toda la altura): se ve a la vez que lo demás."""
    w = wid()
    if not w:
        return False
    mostrar(completa=False)
    subprocess.run(["wmctrl", "-i", "-r", w, "-b", "remove,fullscreen"], timeout=4)
    subprocess.run(["wmctrl", "-i", "-r", w, "-b", "remove,maximized_vert,maximized_horz"], timeout=4)
    ancho, alto = 1366, 768
    m = re.search(r"current (\d+) x (\d+)", _sh("xrandr"))
    if m:
        ancho, alto = int(m.group(1)), int(m.group(2))
    try:                                                   # con varias pantallas: la de la interfaz
        from pantallas import geometrias
        g = geometrias().get("interfaz", "")
        mm = re.match(r"(\d+)x(\d+)\+(\d+)\+(\d+)", g)
        if mm:
            ancho, alto, x0, y0 = map(int, mm.groups())
        else:
            x0 = y0 = 0
    except Exception:
        x0 = y0 = 0
    w3 = max(420, ancho // 3)
    time.sleep(0.2)
    subprocess.run(["wmctrl", "-i", "-r", w, "-e", f"0,{x0 + ancho - w3},{y0},{w3},{alto - 40}"], timeout=4)
    return True


def alternar() -> bool:
    w = wid()
    if not w:
        return False
    activa = _sh("xdotool", "getactivewindow").strip() if shutil.which("xdotool") else ""
    if minimizada(w) or (activa and int(activa) != int(w, 16)):
        return mostrar(completa=True)
    return minimizar()


def instalar_atajo() -> str:
    """Ctrl+Alt+A → «python3 ventana.py alternar». GNOME (gsettings) o Xfce (xfconf); sin contraseña. Idempotente."""
    orden = f"{sys.executable} {Path(__file__).resolve()} alternar"
    if shutil.which("xfconf-query") and _sh("pgrep", "-x", "xfce4-session").strip():
        subprocess.run(["xfconf-query", "-c", "xfce4-keyboard-shortcuts", "-p", f"/commands/custom/{ATAJO}",
                        "-n", "-t", "string", "-s", orden], timeout=5)
        return "xfce"
    if shutil.which("gsettings"):
        base = "org.gnome.settings-daemon.plugins.media-keys"
        ruta = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/athena-ventana/"
        actuales = _sh("gsettings", "get", base, "custom-keybindings").strip()
        lista = re.findall(r"'([^']+)'", actuales)
        if ruta not in lista:
            lista.append(ruta)
            subprocess.run(["gsettings", "set", base, "custom-keybindings", str(lista)], timeout=5)
        esquema = f"{base}.custom-keybinding:{ruta}"
        for clave, valor in (("name", "Athena: esconder o mostrar"), ("command", orden), ("binding", ATAJO)):
            subprocess.run(["gsettings", "set", esquema, clave, valor], timeout=5)
        return "gnome"
    return ""


class Ventana:
    """Módulo de órdenes para jarvis.py."""

    def __init__(self, log=print):
        self.log = log
        try:
            hecho = instalar_atajo()
            if hecho:
                log(f"ventana: atajo Ctrl+Alt+A listo ({hecho})")
        except Exception as ex:
            log(f"ventana: no pude crear el atajo ({ex!r})")

    def manejar(self, texto: str):
        from herramientas import normalizar
        from sistema import Respuesta
        t = normalizar(texto).strip(" .?¿!¡")
        t = re.sub(r"^(athena|atenea|jarvis)[, ]+", "", t)
        quien = r"( la interfaz| la ventana| tu ventana| tu pantalla| athena| a athena)?"
        if re.fullmatch(rf"(minimiza\w*|escondete|ocultate|apartate|quitate de en medio|esconde\w*|oculta\w*){quien}", t):
            if not minimizar():
                return Respuesta("No encuentro mi ventana para minimizarla.")
            return Respuesta("Me escondo. Sigo oyéndote; para volver di «vuelve» o pulsa Control, Alt y A.")
        if re.fullmatch(rf"(vuelve|muestrate|aparece|sal|maximizate|ponte en pantalla completa|pantalla completa"
                        rf"|muestra{quien}|vuelve a la pantalla|vuelve a pantalla completa){quien}", t):
            if not mostrar(True):
                return Respuesta("No encuentro mi ventana.")
            return Respuesta("Aquí estoy.")
        if re.fullmatch(r"(modo ventana|ventana pequena|hazte pequena|hazte mas pequena|ponte en (una )?ventana"
                        r"|ponte pequena|ponte a un lado|apartate a un lado)", t):
            if not en_ventana():
                return Respuesta("No encuentro mi ventana.")
            return Respuesta("Me pongo en una ventana a la derecha. Di «pantalla completa» para volver.")
        return None


if __name__ == "__main__":
    accion = sys.argv[1] if len(sys.argv) > 1 else "alternar"
    hecho = {"minimizar": minimizar, "mostrar": mostrar, "ventana": en_ventana, "alternar": alternar,
             "atajo": lambda: bool(print(instalar_atajo() or "sin escritorio compatible"))}.get(accion, alternar)()
    sys.exit(0 if hecho is not False else 1)
