#!/usr/bin/env python3
"""Carpeta de canciones de Asuka para el PC de Dani (29/12/2026).

Se ejecuta desde el PC (tarea programada «Athena canciones», scripts\\bajar_canciones.ps1):
  1. `canciones_pc.py exportar`: todas las canciones de ~/jarvis/nexus/canciones pasan a ~/jarvis/canciones_pc,
     ordenadas por estilo, con nombre legible, etiquetas (título, Asuka, estilo, año, letra) y portada si la hay.
     Además, la letra en un .txt por canción. Solo se procesa lo nuevo.
  2. `canciones_pc.py paquete LISTA`: con la lista de lo que el PC ya tiene (ruta relativa + tamaño), hace un .zip
     en /tmp con lo que le falta, para bajarlo de una vez.
"""
import json
import re
import subprocess
import sys
import unicodedata
import zipfile
from pathlib import Path

CANC = Path.home() / "jarvis/nexus/canciones"
PORTADAS = Path.home() / "jarvis/web_asuka/portadas"
DEST = Path.home() / "jarvis/canciones_pc"
ZIP = Path("/tmp/canciones_nuevas.zip")
sys.path.insert(0, str(Path(__file__).resolve().parent))
try:
    from web_asuka import NOMBRE_ESTILO, _slug
except Exception:
    NOMBRE_ESTILO = {}

    def _slug(t):
        t = unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode()
        return re.sub(r"[^a-z0-9]+", "-", t.lower()).strip("-")


def _limpio(t: str) -> str:
    """Nombre válido en Windows."""
    t = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "", t).strip(" .")
    return re.sub(r"\s+", " ", t)[:90] or "Sin título"


def _estilo(g: str) -> str:
    return _limpio(NOMBRE_ESTILO.get(g, (g or "otras").replace("_", " ").capitalize()))


def exportar() -> None:
    ind = json.loads((CANC / "indice.json").read_text(encoding="utf-8"))
    hechas = 0
    for c in ind:
        src = CANC / c.get("archivo", "")
        if not src.exists():
            continue
        titulo = (c.get("titulo") or src.stem).strip()
        m = re.search(r"_(\d+)\.mp3$", src.name)
        ver = f" (versión {m.group(1)})" if m else ""
        carpeta = DEST / _estilo(c.get("genero", ""))
        carpeta.mkdir(parents=True, exist_ok=True)
        mp3 = carpeta / f"{_limpio(titulo)}{ver}.mp3"
        letra = (c.get("letra") or "").strip()
        if letra:
            txt = carpeta / f"{_limpio(titulo)} - letra.txt"
            if not txt.exists():
                txt.write_text(f"{titulo}\nAsuka Kamado Ackerman · {_estilo(c.get('genero', ''))}\n\n{letra}\n",
                               encoding="utf-8-sig")
        if mp3.exists() and mp3.stat().st_mtime >= src.stat().st_mtime:
            continue
        portada = PORTADAS / f"{_slug(titulo)}.jpg"
        cmd = ["ffmpeg", "-v", "error", "-y", "-i", str(src)]
        if portada.exists():
            cmd += ["-i", str(portada), "-map", "0:a", "-map", "1:v", "-c:v", "mjpeg", "-disposition:v", "attached_pic",
                    "-metadata:s:v", "title=Portada", "-metadata:s:v", "comment=Cover (front)"]
        else:
            cmd += ["-map", "0:a"]
        cmd += ["-c:a", "copy", "-id3v2_version", "3", "-metadata", f"title={titulo}{ver}",
                "-metadata", "artist=Asuka Kamado Ackerman", "-metadata", "album_artist=Asuka Kamado Ackerman",
                "-metadata", f"album=Canciones de Asuka · {_estilo(c.get('genero', ''))}",
                "-metadata", f"genre={_estilo(c.get('genero', ''))}", "-metadata", f"date={c.get('fecha', '')[:4]}",
                "-metadata", "comment=Música creada con IA (ACE-Step) para Asuka", "-metadata", f"lyrics={letra}",
                str(mp3) + ".tmp.mp3"]
        r = subprocess.run(cmd, capture_output=True, text=True)
        tmp = Path(str(mp3) + ".tmp.mp3")
        if r.returncode != 0 or not tmp.exists():       # si falla el etiquetado, al menos la canción tal cual
            tmp.unlink(missing_ok=True)
            mp3.write_bytes(src.read_bytes())
        else:
            tmp.replace(mp3)
        hechas += 1
    total = sum(1 for _ in DEST.rglob("*.mp3"))
    print(f"exportadas nuevas: {hechas} · en la carpeta: {total}")


def paquete(lista: str) -> None:
    tiene = {}
    for linea in Path(lista).read_text(encoding="utf-8-sig", errors="replace").splitlines():
        if "\t" in linea:
            ruta, tam = linea.rsplit("\t", 1)
            tiene[unicodedata.normalize("NFC", ruta.replace("\\", "/"))] = tam.strip()
    faltan = []
    for f in sorted(DEST.rglob("*")):
        if f.is_file() and not f.name.endswith(".tmp.mp3"):
            rel = unicodedata.normalize("NFC", f.relative_to(DEST).as_posix())
            if tiene.get(rel) != str(f.stat().st_size):
                faltan.append((f, rel))
    ZIP.unlink(missing_ok=True)
    if faltan:
        with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_STORED) as z:
            for f, rel in faltan:
                z.write(f, rel)
    print(f"faltan: {len(faltan)}")


if __name__ == "__main__":
    if sys.argv[1:2] == ["paquete"]:
        paquete(sys.argv[2])
    else:
        exportar()
