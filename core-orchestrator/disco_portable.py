"""
El disco duro portátil de Athena (5/12/2026): copia, instalador para otros PC y todas las herramientas vistas.

Órdenes (voz o Telegram):
  «prepara el disco portátil» / «actualiza el disco portátil»   → todo (motor, instalador, modelos, herramientas, copia)
  «actualiza la copia del disco portátil»                         → solo la copia cifrada y el motor (rápido)
  «estado del disco portátil»                                     → qué hay, cuándo se actualizó y cuánto ocupa
Con el disco enchufado, Athena lo pone al día sola: copia cifrada y motor cada día, herramientas cada semana.

Qué queda en el disco (carpeta AthenaPortable, más CopiasAthena de siempre):
  LEEME.md                 cómo instalar Athena en otro PC, paso a paso
  CATALOGO.md              todas las herramientas vistas (las que usa Athena y las que no), para qué valen y qué piden
  instalar_athena.sh       instalador para Ubuntu: comprueba el equipo, instala lo necesario y abre el asistente
  motor/                   el código de Athena SIN nada personal (lo mismo que va a GitHub: respeta .gitignore)
  instalador/              apt.txt, requirements.txt, wheels/ (paquetes de Python sin internet), python.txt
  modelos/                 voces de Piper, Whisper y los modelos propios (LoRA de Asuka…), que no son secretos
  herramientas/<nombre>/   cada repositorio clonado + instalar.sh; las apps sin repositorio llevan su script
  ../CopiasAthena          copia de seguridad CIFRADA (restic) de memoria, ajustes y claves: solo se abre con
                           la contraseña de las copias. Nada personal va sin cifrar en el disco.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Callable

HOME = Path.home()
JARVIS = HOME / "jarvis"
PROYECTO = HOME / "jarvis-proyecto"
VENV = JARVIS / "venv"
ESTADO = HOME / ".config/athena-disco.json"
CARPETA = "AthenaPortable"

# ------------------------------------------------------------------------------------------------ catálogo
# uso: «athena» = lo usa Athena hoy · «visto» = analizado y no usado (sirve en otros PC) · «video» = de los vídeos
# req: qué equipo pide. Lo que va contra las normas (AutoSocial, descargas de vídeos ajenos…) no entra.
CATALOGO = [
    # --- lo que usa Athena
    {"clave": "ollama", "nombre": "Ollama", "uso": "athena", "repo": "ollama/ollama", "clonar": False,
     "que": "IA local de reserva (qwen3 pequeño) sin internet", "req": "CPU; mejor con AVX2 y 8 GB",
     "instalar": "curl -fsSL https://ollama.com/install.sh | sh && ollama pull qwen3:1.7b"},
    {"clave": "restic", "nombre": "restic", "uso": "athena", "repo": "restic/restic", "clonar": False,
     "que": "copias de seguridad cifradas", "req": "cualquiera",
     "instalar": "sudo apt install -y restic"},
    {"clave": "moneyprinterturbo", "nombre": "MoneyPrinterTurbo", "uso": "athena",
     "repo": "harry0703/MoneyPrinterTurbo", "que": "vídeos narrados con metraje y subtítulos", "req": "CPU, 4 GB",
     "instalar": "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"},
    {"clave": "wan2gp", "nombre": "Wan2GP (Wan, SkyReels, LTX)", "uso": "athena", "repo": "deepbeepmeep/Wan2GP",
     "que": "vídeo desde foto o texto (lo usa Athena en Kaggle)", "req": "GPU NVIDIA 6-12 GB (o Kaggle T4)",
     "instalar": "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python wgp.py"},
    {"clave": "ai-toolkit", "nombre": "ai-toolkit (ostris)", "uso": "athena", "repo": "ostris/ai-toolkit",
     "que": "entrenar el LoRA de Asuka (Z-Image)", "req": "GPU NVIDIA 16 GB (Kaggle T4 con trucos)",
     "instalar": "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"},
    {"clave": "ace-step", "nombre": "ACE-Step 1.5", "uso": "athena", "repo": "ace-step/ACE-Step-1.5",
     "que": "canciones de Asuka (en Kaggle)", "req": "GPU NVIDIA 8 GB",
     "instalar": "pip install uv && uv sync && uv run acestep"},
    {"clave": "capcero", "nombre": "CapCero", "uso": "athena", "repo": "charliebusbus/capcero",
     "que": "ideas de su revisión de sonido y ritmo (ya copiadas a Athena)", "req": "CPU",
     "instalar": "ver README"},
    {"clave": "open-webui", "nombre": "Open WebUI", "uso": "athena", "repo": "open-webui/open-webui",
     "que": "chat web tipo ChatGPT con Ollama y documentos", "req": "CPU, 4 GB; Python 3.11",
     "instalar": "uv venv --python 3.11 .venv && .venv/bin/pip install open-webui && .venv/bin/open-webui serve"},
    {"clave": "comfyui", "nombre": "ComfyUI", "uso": "athena", "repo": "Comfy-Org/ComfyUI",
     "que": "imágenes y vídeo por nodos", "req": "GPU NVIDIA 6 GB+ (en CPU, muy lento)",
     "instalar": "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt && .venv/bin/python main.py"},
    {"clave": "obsidian-skills", "nombre": "obsidian-skills", "uso": "athena", "repo": "kepano/obsidian-skills",
     "que": "formato de notas de la bóveda de Obsidian", "req": "ninguno", "instalar": "son textos"},
    {"clave": "archify", "nombre": "archify", "uso": "athena", "repo": "tt-a1i/archify",
     "que": "diagramas", "req": "Node", "instalar": "ver README"},
    {"clave": "hyperframes", "nombre": "HyperFrames", "uso": "athena", "repo": "heygen-com/hyperframes",
     "que": "vídeos animados con HTML", "req": "Node + Chromium", "instalar": "ver README"},
    {"clave": "public-apis", "nombre": "public-apis", "uso": "athena", "repo": "public-apis/public-apis",
     "que": "lista de APIs gratis (de aquí salen festivos, polen, gasolineras…)", "req": "ninguno",
     "instalar": "es una lista"},
    {"clave": "skyreels", "nombre": "SkyReels V2", "uso": "athena", "repo": "SkyworkAI/SkyReels-V2",
     "que": "vídeos largos desde foto (Athena lo usa dentro de Wan2GP)", "req": "GPU NVIDIA 12 GB+",
     "instalar": "mejor desde Wan2GP"},
    # --- vistos, no usados por Athena (sirven en otros PC)
    {"clave": "voicestudio", "nombre": "VoiceStudio", "uso": "visto", "repo": "debpalash/VoiceStudio",
     "que": "voz y doblaje (ojo: el modelo por defecto no es comercial)", "req": "GPU NVIDIA recomendable",
     "instalar": "ver README"},
    {"clave": "sadtalker", "nombre": "SadTalker", "uso": "visto", "repo": "OpenTalker/SadTalker",
     "que": "foto + audio → cara hablando", "req": "GPU NVIDIA 4-6 GB; Python 3.8-3.10",
     "instalar": "uv venv --python 3.10 .venv && .venv/bin/pip install -r requirements.txt && bash scripts/download_models.sh"},
    {"clave": "stable-diffusion-webui", "nombre": "Stable Diffusion WebUI (A1111)", "uso": "visto",
     "repo": "AUTOMATIC1111/stable-diffusion-webui", "que": "imágenes (estancado; mejor ComfyUI)",
     "req": "GPU NVIDIA 4 GB+", "instalar": "bash webui.sh"},
    {"clave": "local-rag", "nombre": "Local RAG (jonfairbanks)", "uso": "visto", "repo": "jonfairbanks/local-rag",
     "que": "chatear con tus documentos sin internet", "req": "Ollama; Python 3.14; 8 GB", "instalar": "ver README"},
    {"clave": "rag-ollama", "nombre": "RAG local con Ollama (tutorial)", "uso": "visto",
     "repo": "ThomasJanssen-tech/Local-RAG-with-Ollama", "que": "ejemplo para aprender RAG", "req": "Ollama",
     "instalar": "python3 -m venv .venv && .venv/bin/pip install -r requirements.txt"},
    {"clave": "openmontage", "nombre": "OpenMontage", "uso": "visto", "repo": "calesthio/OpenMontage",
     "que": "estudio de vídeo dirigido por un agente de programación", "req": "Python 3.10+, Node 22, FFmpeg",
     "instalar": "make setup"},
    {"clave": "nvai-open", "nombre": "NVAI-open", "uso": "visto", "repo": "Mantux775/NVAI-open",
     "que": "estudio de IA local todo en uno (Windows/Mac)", "req": "GPU 12 GB+; no Linux", "instalar": "ver README"},
    {"clave": "nano-banana", "nombre": "Awesome Nano Banana images", "uso": "visto",
     "repo": "PicoTrex/Awesome-Nano-Banana-images", "que": "recetario de prompts de edición de imagen",
     "req": "ninguno", "instalar": "es una lista"},
    {"clave": "postiz", "nombre": "Postiz", "uso": "visto", "repo": "gitroomhq/postiz-app",
     "que": "programar publicaciones en redes con APIs oficiales", "req": "Docker, PostgreSQL, Redis",
     "instalar": "docker compose up -d (ver docs)"},
    {"clave": "acestep-cpp", "nombre": "acestep.cpp", "uso": "visto", "repo": "ServeurpersoCom/acestep.cpp",
     "que": "ACE-Step en CPU (C++)", "req": "CPU con AVX2", "instalar": "cmake -B build && cmake --build build"},
    {"clave": "30-days-python", "nombre": "30 Days of Python", "uso": "visto", "repo": "Asabeneh/30-Days-Of-Python",
     "que": "curso de Python", "req": "ninguno", "instalar": "es un curso"},
    {"clave": "linutil", "nombre": "linutil", "uso": "visto", "repo": "ChrisTitusTech/linutil",
     "que": "caja de herramientas para poner a punto Linux", "req": "Linux", "instalar": "curl -fsSL https://christitus.com/linux | sh"},
    {"clave": "omniroute", "nombre": "OmniRoute", "uso": "athena", "repo": "cheaper-inference/OmniRoute", "clonar": False,
     "que": "segundo cerebro: reparte las preguntas entre IAs gratis (Groq, Gemini, HF…)", "req": "Node 22 o 24",
     "instalar": "bash ~/jarvis/instalar_omniroute.sh   (o: npm install -g omniroute)"},
    {"clave": "skill-seekers", "nombre": "Skill Seekers", "uso": "visto", "repo": "yusufkaraaslan/Skill_Seekers",
     "que": "convierte webs de documentación, repos y PDF en «skills» para Claude y en notas para un RAG",
     "req": "Python 3.10+", "instalar": "python3 -m venv .venv && .venv/bin/pip install skill-seekers"},
    {"clave": "nanobrowser", "nombre": "Nanobrowser", "uso": "visto", "repo": "nanobrowser/nanobrowser",
     "que": "extensión de Chrome/Firefox: una IA que navega y rellena webs por ti, con tu propia clave",
     "req": "Chrome o Firefox + clave de una IA", "instalar": "xdg-open https://addons.mozilla.org/en-US/firefox/addon/nanobrowser-ai   # o la Chrome Web Store"},
    {"clave": "obliteratus", "nombre": "OBLITERATUS", "uso": "visto", "repo": "elder-plinius/OBLITERATUS",
     "que": "investigación: quita las negativas («abliteration») a modelos abiertos. AGPL-3.0. Athena NO lo usa para el "
            "contenido de Asuka (las redes lo prohíben)", "req": "GPU NVIDIA (o su cuaderno de Colab)",
     "instalar": "python3 -m venv .venv && .venv/bin/pip install -e ."},
    {"clave": "taaft", "nombre": "There's An AI For That", "uso": "visto", "repo": "", "clonar": False,
     "que": "directorio de más de 40.000 IAs (filtro «Free mode» / «100% free») para buscar herramientas nuevas",
     "req": "navegador (bloquea a los programas: se usa a mano)", "instalar": "xdg-open https://theresanaiforthat.com"},
    # --- de los vídeos del 5/12/2026
    {"clave": "openclaw", "nombre": "OpenClaw", "uso": "video", "repo": "openclaw/openclaw",
     "que": "agente de código abierto que hace tareas en el ordenador (lo que ya es Athena)",
     "req": "Node 22+; una IA de pago o local", "instalar": "npm install -g openclaw@latest && openclaw onboard"},
    {"clave": "n8n", "nombre": "n8n", "uso": "video", "repo": "n8n-io/n8n", "clonar": False,
     "que": "automatizaciones entre apps por bloques", "req": "Node 20+ o Docker", "instalar": "npx n8n"},
    {"clave": "lmstudio", "nombre": "LM Studio", "uso": "video", "repo": "", "clonar": False,
     "que": "IA local con interfaz: elige modelos que caben en tu PC", "req": "CPU con AVX2 (el portátil de Athena NO)",
     "instalar": "bash instalar.sh  (descarga el AppImage oficial de lmstudio.ai)"},
]

SCRIPT_LMSTUDIO = """#!/bin/bash
# LM Studio necesita un procesador con AVX2.
grep -q avx2 /proc/cpuinfo || { echo "Este procesador no tiene AVX2: LM Studio no funciona aquí. Usa Ollama."; exit 1; }
mkdir -p ~/Aplicaciones && cd ~/Aplicaciones
echo "Descarga el AppImage de Linux desde https://lmstudio.ai/download y guárdalo en ~/Aplicaciones"
xdg-open https://lmstudio.ai/download 2>/dev/null || true
"""


def _sh(cmd: list[str] | str, timeout: int = 3600, cwd: Path | None = None) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, cwd=cwd, shell=isinstance(cmd, str))


def _leer() -> dict:
    try:
        return json.loads(ESTADO.read_text())
    except (OSError, ValueError):
        return {}


def _guardar(d: dict) -> None:
    ESTADO.parent.mkdir(parents=True, exist_ok=True)
    ESTADO.write_text(json.dumps(d, ensure_ascii=False, indent=1))


def _montar_usb() -> None:
    """Monta las particiones de discos USB que estén sin montar (udisksctl, sin contraseña desde la sesión de
    Athena). Se salta las pequeñas (EFI, arranque)."""
    try:
        j = json.loads(_sh(["lsblk", "-J", "-b", "-o", "NAME,SIZE,TRAN,FSTYPE,MOUNTPOINT,TYPE"], timeout=20).stdout)
    except (ValueError, subprocess.TimeoutExpired):
        return
    for dev in j.get("blockdevices", []):
        if dev.get("tran") != "usb":
            continue
        for p in dev.get("children", []) or []:
            if (p.get("type") == "part" and not p.get("mountpoint") and int(p.get("size") or 0) > 4 * 1024 ** 3
                    and p.get("fstype") in ("ext4", "exfat", "vfat", "ntfs", "btrfs", "xfs")):
                # gio pide el montaje al monitor de discos de la sesión gráfica (vale aunque Athena se haya
                # reiniciado por ssh); si no hay, udisksctl
                env = {**os.environ, "XDG_RUNTIME_DIR": f"/run/user/{os.getuid()}",
                       "DBUS_SESSION_BUS_ADDRESS": f"unix:path=/run/user/{os.getuid()}/bus"}
                r = subprocess.run(["gio", "mount", "-d", f"/dev/{p['name']}"], capture_output=True, timeout=60, env=env)
                if r.returncode:
                    _sh(["udisksctl", "mount", "--no-user-interaction", "-b", f"/dev/{p['name']}"], timeout=60)


def disco(minimo_gb: float = 20) -> Path | None:
    """Dónde va AthenaPortable en el disco USB: la raíz si se puede escribir; si el disco es el Ubuntu arrancable
    de Athena («ASISTENTE»), su carpeta personal (/home/<usuario>), que es nuestra."""
    _montar_usb()
    candidatos = []
    for base in (Path("/media") / os.environ.get("USER", ""), Path("/run/media") / os.environ.get("USER", "")):
        if base.is_dir():
            for d in sorted(base.iterdir()):
                if d.is_dir():
                    candidatos.append(d)
                    try:                                    # el Ubuntu arrancable: su /home/<quien sea nuestro uid>
                        candidatos += sorted(h for h in (d / "home").iterdir() if h.stat().st_uid == os.getuid())
                    except OSError:
                        pass
    candidatos = [d for d in candidatos if d.is_dir() and os.access(d, os.W_OK)]
    for d in candidatos:
        if (d / CARPETA).is_dir():
            return d
    for d in candidatos:
        try:
            if shutil.disk_usage(d).free > minimo_gb * 1024 ** 3:
                return d
        except OSError:
            continue
    return None


def athena_del_disco(d: Path) -> str:
    """Si el disco es el Ubuntu arrancable de Athena (motor en /opt/jarvis), pone al día SU código (solo los .py,
    .sh y la interfaz de core-orchestrator; no toca datos, ajustes ni claves)."""
    raiz_disco = d.parent.parent if d.parent.name == "home" else d
    destino = raiz_disco / "opt/jarvis/core-orchestrator"
    origen = d / CARPETA / "motor/core-orchestrator"
    if not destino.is_dir() or not os.access(destino, os.W_OK) or not origen.is_dir():
        return ""
    r = _sh(["rsync", "-a", "--exclude=*.json", "--exclude=__pycache__", f"{origen}/", f"{destino}/"], timeout=1800)
    return ("Athena arrancable del disco: código al día" if r.returncode == 0
            else f"Athena arrancable: rsync {r.returncode}")


def _gb(p: Path) -> float:
    r = _sh(["du", "-sb", str(p)], timeout=600)
    try:
        return int(r.stdout.split()[0]) / 1024 ** 3
    except (IndexError, ValueError):
        return 0.0


# ------------------------------------------------------------------------------------------------ piezas
def motor(raiz: Path) -> str:
    """El código sin nada personal: ~/jarvis-proyecto (la exportación limpia que va a GitHub, con su instalar.sh,
    scripts/ y portable/), sin JSON, .env ni cachés."""
    if not (PROYECTO / "core-orchestrator/jarvis.py").exists():
        return "motor: falta ~/jarvis-proyecto"
    (raiz / "motor").mkdir(parents=True, exist_ok=True)
    r = _sh(["rsync", "-a", "--delete", "--exclude=.git", "--exclude=*.json", "--exclude=.env", "--exclude=__pycache__",
             "--exclude=*.pyc", f"{PROYECTO}/", str(raiz / "motor")], timeout=1800)
    n = sum(1 for _ in (raiz / "motor").rglob("*") if _.is_file())
    return f"motor: {n} archivos" + ("" if r.returncode == 0 else f" (rsync {r.returncode})")


def instalador(raiz: Path, con_wheels: bool = True) -> str:
    d = raiz / "instalador"
    d.mkdir(parents=True, exist_ok=True)
    (d / "apt.txt").write_text(_sh(["apt-mark", "showmanual"], timeout=120).stdout)
    py = VENV / "bin/python"
    (d / "python.txt").write_text(_sh([str(py), "--version"]).stdout + _sh(["lsb_release", "-ds"]).stdout)
    req = _sh([str(py), "-m", "pip", "freeze", "--exclude-editable"], timeout=300).stdout
    req = "\n".join(l for l in req.splitlines() if l and " @ file:" not in l and not l.startswith("-e "))
    (d / "requirements.txt").write_text(req + "\n")
    txt = f"instalador: {len(req.splitlines())} paquetes de Python"
    if con_wheels:
        r = _sh([str(py), "-m", "pip", "download", "-q", "-r", str(d / "requirements.txt"), "-d", str(d / "wheels")],
                timeout=7200)
        txt += ", wheels " + ("al día" if r.returncode == 0 else "incompletas (lo que falte se baja de internet)")
    return txt


def modelos(raiz: Path) -> str:
    d = raiz / "modelos"
    d.mkdir(parents=True, exist_ok=True)
    hecho = []
    for origen, nombre in ((JARVIS / "voces", "voces"), (JARVIS / "modelos", "propios"),
                           (HOME / ".cache/huggingface/hub", "huggingface")):
        if origen.is_dir():
            filtro = ["--include=*/", "--include=*faster-whisper*/**", "--exclude=*"] if nombre == "huggingface" else []
            _sh(["rsync", "-a", "-m", *filtro, f"{origen}/", str(d / nombre)], timeout=7200)
            hecho.append(nombre)
    return "modelos: " + (", ".join(hecho) or "ninguno")


def herramientas(raiz: Path) -> str:
    d = raiz / "herramientas"
    d.mkdir(parents=True, exist_ok=True)
    ok, fallos = 0, []
    for h in CATALOGO:
        dest = d / h["clave"]
        try:
            if h.get("repo") and h.get("clonar", True):
                if (dest / ".git").is_dir():
                    r = _sh(["git", "-C", str(dest), "pull", "-q", "--ff-only"], timeout=1800)
                else:
                    r = _sh(["git", "clone", "-q", "--depth", "1", f"https://github.com/{h['repo']}", str(dest)],
                            timeout=3600)
                if r.returncode:
                    fallos.append(h["nombre"])
                    continue
            dest.mkdir(parents=True, exist_ok=True)
            guion = SCRIPT_LMSTUDIO if h["clave"] == "lmstudio" else (
                "#!/bin/bash\n# " + h["nombre"] + ": " + h["que"] + "\n# Pide: " + h["req"] + "\n"
                'cd "$(dirname "$0")"\n' + (f'echo "{h["instalar"]}"; ls README* 2>/dev/null'
                                             if re.match(r"^(ver |es |son |mejor )", h["instalar"]) else h["instalar"]) + "\n")
            (dest / "instalar.sh").write_text(guion)
            (dest / "instalar.sh").chmod(0o755)
            ok += 1
        except Exception:
            fallos.append(h["nombre"])
    for extra, nombre in ((HOME / "fotovideo", "fotovideo"),):     # FotoVideo: el código, sin su entorno
        if extra.is_dir():
            _sh(["rsync", "-a", "--delete", "--exclude=.venv", "--exclude=salidas", "--exclude=__pycache__",
                 "--exclude=*.mp4", f"{extra}/", str(d / nombre)], timeout=1800)
    return f"herramientas: {ok} listas" + (f"; sin bajar: {', '.join(fallos)}" if fallos else "")


def copia_cifrada(raiz: Path) -> str:
    import copias
    res = copias.copia(raiz.parent / "CopiasAthena")
    return f"copia cifrada: {res.get('files_new', 0)} nuevos, {res.get('files_changed', 0)} cambiados"


def documentos(raiz: Path) -> None:
    filas = {"athena": [], "visto": [], "video": []}
    for h in CATALOGO:
        enlace = (f"[{h['repo']}](https://github.com/{h['repo']})" if h.get("repo")
                  else "theresanaiforthat.com" if h["clave"] == "taaft" else "lmstudio.ai")
        filas[h["uso"]].append(f"| {h['nombre']} | {enlace} | {h['que']} | {h['req']} | `herramientas/{h['clave']}/instalar.sh` |")
    cab = "| Herramienta | Origen | Para qué | Qué pide | Instalar |\n|---|---|---|---|---|\n"
    (raiz / "CATALOGO.md").write_text(
        f"# Catálogo de herramientas · {time.strftime('%d/%m/%Y')}\n\n"
        "Todas las herramientas que hemos visto con Athena. Cada carpeta de `herramientas/` lleva el código "
        "(si es un repositorio) y un `instalar.sh`. Antes de instalar, mira la columna «Qué pide».\n\n"
        "## Las que usa Athena\n\n" + cab + "\n".join(filas["athena"]) +
        "\n\n## Vistas y no usadas (útiles en un PC con más potencia)\n\n" + cab + "\n".join(filas["visto"]) +
        "\n\n## De los vídeos (OpenClaw, n8n y LM Studio)\n\n" + cab + "\n".join(filas["video"]) +
        "\n\nNo están a propósito: AutoSocial (sube con cookies y esquiva la detección de duplicados), "
        "YuE (pide 24 GB de VRAM y prohíbe el uso comercial) y ace-step-ui (sin licencia).\n")
    (raiz / "LEEME.md").write_text(f"""# Athena portátil · actualizado el {time.strftime('%d/%m/%Y %H:%M')}

## Instalar Athena en otro PC (Ubuntu 24.04 o más nuevo)
1. Enchufa este disco y abre una terminal en esta carpeta (`AthenaPortable`).
2. Ejecuta `bash instalar_athena.sh`. Pedirá tu contraseña de Ubuntu para instalar programas (sudo).
3. Mira el equipo (RAM, AVX2, gráfica), deja las voces y Whisper del disco y pregunta si quieres **empezar limpio**
   o **recuperar el perfil** de la copia cifrada `../CopiasAthena` (pide la contraseña de las copias).
4. Sigue el instalador oficial (`motor/instalar.sh`): programas, Athena en `~/jarvis`, Python (con los paquetes del
   disco si los hay), inicio automático y el asistente de configuración en http://127.0.0.1:8765/asistente.
5. Para meter el sistema entero en otro disco: `motor/portable/` (construir_disco.sh, clonar_ssd.sh). Con una sola pantalla: «minimízate», «vuelve», «modo ventana» o Ctrl+Alt+A.

## Qué hay aquí
- `motor/`: el código de Athena sin datos personales.
- `instalador/`: lista de programas (`apt.txt`), de paquetes de Python (`requirements.txt`) y los paquetes ya bajados.
- `modelos/`: voces, Whisper y modelos propios.
- `herramientas/`: el catálogo entero (ver `CATALOGO.md`).
- `../CopiasAthena`: copia de seguridad cifrada. Sin la contraseña no se puede leer.

## Recuperar solo la copia
`restic -r ../CopiasAthena restore latest --target ~/recuperado`  (pide la contraseña)
""")


INSTALAR = r"""#!/bin/bash
# Instalador de Athena desde el disco portátil (Ubuntu). Uso: bash instalar_athena.sh
# Comprueba el equipo, deja las voces y Whisper del disco, ofrece recuperar el perfil cifrado y luego usa el
# instalador oficial del proyecto (motor/instalar.sh), con los paquetes de Python del disco si los hay.
set -u
AQUI="$(cd "$(dirname "$0")" && pwd)"
J="$HOME/jarvis"
echo "== Athena: comprobando el equipo"
RAM=$(awk '/MemTotal/{printf "%d", $2/1024/1024}' /proc/meminfo)
AVX2=$(grep -q avx2 /proc/cpuinfo && echo sí || echo no)
GPU=$(lspci 2>/dev/null | grep -iE 'vga|3d' | grep -io 'nvidia\|amd\|intel' | head -1)
echo "RAM: ${RAM} GB · núcleos: $(nproc) · AVX2: ${AVX2} · gráfica: ${GPU:-no consta}"
[ "$RAM" -lt 6 ] && echo "Aviso: con menos de 6 GB irá justa (sin IA local)."
[ "$AVX2" = "no" ] && echo "Aviso: sin AVX2 no funcionan LM Studio ni algunos modelos locales; Ollama sí."
read -r -p "¿Seguimos? [s/N] " R; [ "${R,,}" = "s" ] || exit 0

echo "== Voces, Whisper y modelos del disco"
mkdir -p "$J"
[ -d "$AQUI/modelos/voces" ] && rsync -a "$AQUI/modelos/voces/" "$J/voces/"
[ -d "$AQUI/modelos/propios" ] && rsync -a "$AQUI/modelos/propios/" "$J/modelos/"
[ -d "$AQUI/modelos/huggingface" ] && mkdir -p "$HOME/.cache/huggingface/hub" && \
    rsync -a "$AQUI/modelos/huggingface/" "$HOME/.cache/huggingface/hub/"

echo "== Perfil"
read -r -p "¿Recuperar tu perfil de la copia cifrada (memoria, ajustes y claves)? [s/N] " R
if [ "${R,,}" = "s" ] && [ -f "$AQUI/../CopiasAthena/config" ]; then
  command -v restic >/dev/null || sudo apt-get install -y restic
  echo "Escribe la contraseña de las copias cuando la pida restic."
  restic -r "$AQUI/../CopiasAthena" restore latest --target "$HOME/athena-recuperado" && \
    echo "Recuperado en ~/athena-recuperado. Copia a ~/jarvis lo que quieras (config.json, memoria, saber…)."
else
  echo "Empiezas limpio: el asistente de configuración te pedirá las claves (Groq, Telegram…)."
fi

OPC=""
read -r -p "¿Instalar también la IA local sin internet (Ollama, unos 2 GB)? [s/N] " R
[ "${R,,}" = "s" ] && OPC="--con-ollama"
[ -d "$AQUI/instalador/wheels" ] && export PIP_FIND_LINKS="$AQUI/instalador/wheels"
echo "== Instalador del proyecto"
exec bash "$AQUI/motor/instalar.sh" $OPC
"""


def preparar(completo: bool = True, log: Callable[[str], None] = print) -> str:
    d = disco()
    if not d:
        return "No veo el disco portátil enchufado (o no tiene 20 GB libres)."
    raiz = d / CARPETA
    raiz.mkdir(exist_ok=True)
    partes = []
    pasos = [("motor", lambda: motor(raiz)), ("arrancable", lambda: athena_del_disco(d)),
             ("copia", lambda: copia_cifrada(raiz))]
    if completo:
        pasos += [("instalador", lambda: instalador(raiz)), ("modelos", lambda: modelos(raiz)),
                  ("herramientas", lambda: herramientas(raiz))]
    for nombre, paso in pasos:
        try:
            hecho = paso()
            if hecho:
                partes.append(hecho)
            else:
                continue
        except Exception as ex:
            partes.append(f"{nombre}: falló ({str(ex)[:120]})")
        log(f"disco portátil: {partes[-1]}")
    documentos(raiz)
    (raiz / "instalar_athena.sh").write_text(INSTALAR)
    (raiz / "instalar_athena.sh").chmod(0o755)
    e = _leer()
    e["ultima"] = time.strftime("%Y-%m-%d %H:%M")
    e["ultima_t"] = time.time()
    if completo:
        e["completa_t"] = time.time()
    e["disco"] = d.name
    _guardar(e)
    libre = shutil.disk_usage(d).free / 1024 ** 3
    nombre = d.parent.parent.name if d.parent.name == "home" else d.name
    return (f"Disco portátil {nombre} al día. " + "; ".join(partes) +
            f". Ocupa {_gb(raiz):.1f} GB y quedan {libre:.0f} GB libres.")


class DiscoPortable:
    def __init__(self, log: Callable[[str], None], avisar: Callable[[str], None] | None = None):
        self.log = log
        self.avisar = avisar
        self._ocupado = False
        threading.Thread(target=self._vigilar, daemon=True).start()

    def _lanzar(self, completo: bool) -> bool:
        if self._ocupado:
            return False

        def hilo():
            self._ocupado = True
            try:
                txt = preparar(completo, self.log)
            except Exception as ex:
                txt = f"Disco portátil: no he podido terminar ({ex!r})"[:300]
            finally:
                self._ocupado = False
            self.log(f"disco portátil: {txt}"[:400])
            if self.avisar:
                self.avisar(txt)
        threading.Thread(target=hilo, daemon=True).start()
        return True

    def _vigilar(self) -> None:
        """Con el disco enchufado: copia y motor cada día; todo (herramientas, wheels…) cada semana."""
        time.sleep(600)
        while True:
            try:
                e = _leer()
                d = disco()
                if d and (d / CARPETA).is_dir() and not self._ocupado:
                    if time.time() - e.get("completa_t", 0) > 7 * 86400:
                        self._lanzar(True)
                    elif time.time() - e.get("ultima_t", 0) > 20 * 3600:
                        self._lanzar(False)
            except Exception as ex:
                self.log(f"disco portátil: vigilancia {ex!r}"[:200])
            time.sleep(1800)

    def manejar(self, texto: str):
        from herramientas import normalizar
        from sistema import Respuesta
        t = normalizar(texto).strip(" .?¿!¡")
        if not re.search(r"\bdisco (duro )?portatil\b|\bdisco duro (externo|usb)\b", t):   # «disco usb» es de copias
            return None
        if re.search(r"\b(estado|como (esta|va)|que hay|cuanto ocupa)\b", t):
            e = _leer()
            d = disco()
            if not d:
                return Respuesta("No veo el disco portátil enchufado." +
                                 (f" La última vez se puso al día el {e['ultima']}." if e.get("ultima") else ""))
            raiz = d / CARPETA
            if not raiz.is_dir():
                return Respuesta(f"Veo el disco {d.name}, pero aún no lo he preparado. Dime «prepara el disco portátil».")
            return Respuesta(f"Disco {d.name}: actualizado el {e.get('ultima', '¿?')}, "
                             f"{len(CATALOGO)} herramientas en el catálogo y "
                             f"{shutil.disk_usage(d).free / 1024 ** 3:.0f} GB libres.")
        if re.search(r"\b(prepara|actualiza|pon al dia|sincroniza|rellena|copia)\w*\b", t):
            solo_copia = bool(re.search(r"\bcopia\b", t)) and not re.search(r"\b(todo|herramientas|instalador)\b", t)
            if not disco():
                return Respuesta("No veo el disco portátil enchufado al portátil, o no tiene 20 GB libres.")
            if not self._lanzar(not solo_copia):
                return Respuesta("Ya estoy con el disco portátil; te aviso al terminar.")
            return Respuesta("Me pongo con el disco portátil: " + (
                "copia cifrada y código. Tardo unos minutos." if solo_copia else
                "código, instalador, modelos, todas las herramientas y la copia cifrada. La primera vez tarda bastante "
                "(baja los repositorios); te aviso por Telegram al terminar."))
        return None


if __name__ == "__main__":
    print(preparar("--rapido" not in sys.argv))
