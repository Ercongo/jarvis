"""Efectos de sonido CC0 de Freesound para los reels de Asuka (17/12/2026).

- La clave la guardó Dani en ~/.config/athena-freesound/clave (600); aquí sólo se lee, nunca se muestra.
- Sólo licencia «Creative Commons 0» (sin atribución obligatoria). Se guarda autor e id igualmente.
- Banco local en nexus/sonidos/<categoría>/: se descarga una vez (vista previa HQ en mp3) y se reutiliza;
  se rellena como mucho una vez por semana, así casi no se gastan peticiones a la API.
- sonorizar(): añade un «whoosh» suave en cada corte y, si la escena lo pide, un ambiente muy bajo por debajo
  de la música. Si algo falla, devuelve el vídeo original sin tocar.
"""
from __future__ import annotations

import json
import random
import re
import subprocess
import time
import urllib.parse
import urllib.request
from pathlib import Path

from perfil import DATOS

CLAVE = Path.home() / ".config" / "athena-freesound" / "clave"
BANCO = DATOS / "nexus" / "sonidos"
API = "https://freesound.org/apiv2/search/text/"
POR_CATEGORIA = 12          # whoosh
POR_AMBIENTE = 4            # ambientes (pesan más)
RELLENO_DIAS = 7

# categoría -> (búsqueda, filtro de duración en segundos)
CATEGORIAS = {
    "whoosh": ("whoosh swoosh transition", "[0.3 TO 1.6]"),
    "calle": ("city street ambience people", "[20 TO 70]"),
    "noche": ("city night ambience", "[20 TO 70]"),
    "gimnasio": ("gym ambience", "[20 TO 70]"),
    "lluvia": ("rain ambience window", "[20 TO 70]"),
    "cafeteria": ("cafe ambience", "[20 TO 70]"),
    "parque": ("park birds ambience", "[20 TO 70]"),
    "casa": ("fireplace crackling", "[20 TO 70]"),
}

# palabras del texto del reel -> ambiente
PISTAS = [
    ("gimnasio", r"\b(gym|gimnasio|entreno|entrenar|pesas|cardio|pierna|sentadilla|fitness)\b"),
    ("lluvia", r"\b(lluvia|llueve|lloviendo|paraguas|tormenta)\b"),
    ("cafeteria", r"\b(caf[eé]|cafeter[ií]a|desayuno|brunch|merienda|tostada)\b"),
    ("noche", r"\b(noche|nocturn\w*|luces|cena|terraza de noche)\b"),
    ("parque", r"\b(parque|maría luisa|jard[ií]n|picnic|naturaleza|río|guadalquivir)\b"),
    ("casa", r"\b(manta|sof[aá]|casa|cama|peli|serie|domingo de manta|gaming|jugando|consola|stream)\b"),
    ("calle", r"\b(calle|centro|triana|plaza|tiendas|paseo|compras|sevilla|giralda|alameda)\b"),
]


def disponible() -> bool:
    return CLAVE.exists() and CLAVE.stat().st_size > 10


def _clave() -> str:
    return CLAVE.read_text().strip()


def _indice(cat: str) -> dict:
    f = BANCO / cat / "indice.json"
    try:
        return json.loads(f.read_text())
    except Exception:
        return {"sonidos": [], "relleno": 0}


def _buscar(cat: str, pagina: int = 1) -> list[dict]:
    q, dur = CATEGORIAS[cat]
    params = {"query": q, "filter": f'license:"Creative Commons 0" duration:{dur}', "sort": "rating_desc",
              "page_size": "30", "page": str(pagina), "fields": "id,name,username,license,duration,previews,avg_rating"}
    req = urllib.request.Request(API + "?" + urllib.parse.urlencode(params),
                                 headers={"Authorization": f"Token {_clave()}", "User-Agent": "Athena/1.0"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.load(r).get("results", [])


def rellenar(cat: str, forzar: bool = False) -> int:
    """Descarga hasta POR_CATEGORIA sonidos CC0 de la categoría. Devuelve cuántos hay en el banco."""
    if not disponible():
        return 0
    d = BANCO / cat
    d.mkdir(parents=True, exist_ok=True)
    ind = _indice(cat)
    ind["sonidos"] = [s for s in ind["sonidos"] if (d / s["archivo"]).exists()]
    conocidos = {s["archivo"] for s in ind["sonidos"]}
    for f in d.glob("*.mp3"):                         # descargas de una pasada cortada
        if f.name not in conocidos and f.stat().st_size > 2000 and f.stem.isdigit():
            ind["sonidos"].append({"id": int(f.stem), "archivo": f.name, "licencia": "CC0"})
            (d / "indice.json").write_text(json.dumps(ind, ensure_ascii=False, indent=1))
    if not forzar and (len(ind["sonidos"]) >= (POR_CATEGORIA if cat == "whoosh" else POR_AMBIENTE) or time.time() - ind.get("relleno", 0) < RELLENO_DIAS * 86400):
        return len(ind["sonidos"])
    cupo = POR_CATEGORIA if cat == "whoosh" else POR_AMBIENTE
    tengo = {s["id"] for s in ind["sonidos"]}
    try:
        res = _buscar(cat)
    except Exception:
        return len(ind["sonidos"])
    random.shuffle(res)
    for s in res:
        if len(ind["sonidos"]) >= cupo:
            break
        lic = s.get("license", "")
        if s["id"] in tengo or not ("publicdomain/zero" in lic or "Creative Commons 0" in lic):
            continue
        url = (s.get("previews") or {}).get("preview-hq-mp3")
        if not url:
            continue
        archivo = f"{s['id']}.mp3"
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "Athena/1.0"})
            with urllib.request.urlopen(req, timeout=60) as r:
                (d / archivo).write_bytes(r.read())
        except Exception:
            continue
        ind["sonidos"].append({"id": s["id"], "archivo": archivo, "nombre": s.get("name", "")[:80],
                               "autor": s.get("username", ""), "licencia": "CC0",
                               "duracion": round(float(s.get("duration") or 0), 2)})
        (d / "indice.json").write_text(json.dumps(ind, ensure_ascii=False, indent=1))   # se guarda tras cada uno
        time.sleep(1.1)   # por debajo del límite de 60/min
    ind["relleno"] = time.time()
    (d / "indice.json").write_text(json.dumps(ind, ensure_ascii=False, indent=1))
    return len(ind["sonidos"])


def rellenar_todo(forzar: bool = False) -> dict:
    return {c: rellenar(c, forzar) for c in CATEGORIAS}


def _uno(cat: str, descargar: bool = True) -> Path | None:
    if descargar and rellenar(cat) == 0:
        return None
    s = [x for x in _indice(cat)["sonidos"] if (BANCO / cat / x["archivo"]).exists()]
    return BANCO / cat / random.choice(s)["archivo"] if s else None


def ambiente_para(texto: str) -> str | None:
    t = (texto or "").lower()
    for cat, rx in PISTAS:
        if re.search(rx, t):
            return cat
    return None


def _duracion(v: Path) -> float:
    r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(v)],
                       capture_output=True, text=True, timeout=60)
    return float(r.stdout.strip() or 0)


def _tiene_audio(v: Path) -> bool:
    r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a", "-show_entries", "stream=index",
                        "-of", "csv=p=0", str(v)], capture_output=True, text=True, timeout=60)
    return bool(r.stdout.strip())


def sonorizar(video: Path, cortes: list[float], texto: str = "", ambiente: bool = True) -> tuple[Path, str]:
    """Mezcla whooshes en los cortes (segundos) y un ambiente bajo. Sustituye el vídeo; devuelve (ruta, resumen)."""
    video = Path(video)
    if not disponible():
        return video, "sin clave de Freesound"
    try:
        total = _duracion(video)
        cortes = [c for c in cortes if 0.4 < c < total - 0.3][:12]
        entradas, filtros, etiquetas = [], [], []
        n = 1
        base = "[0:a]" if _tiene_audio(video) else None
        if base is None:
            entradas += ["-f", "lavfi", "-t", f"{total:.2f}", "-i", "anullsrc=r=44100:cl=stereo"]
            base = f"[{n}:a]"
            n += 1
        etiquetas.append(base)
        for i, c in enumerate(cortes):
            w = _uno("whoosh")
            if not w:
                break
            ms = int(max(0.0, c - 0.25) * 1000)
            entradas += ["-i", str(w)]
            filtros.append(f"[{n}:a]atrim=0:1.4,afade=t=out:st=1.0:d=0.4,volume=0.30,"
                           f"aformat=sample_rates=44100:channel_layouts=stereo,adelay={ms}|{ms}[w{i}]")
            etiquetas.append(f"[w{i}]")
            n += 1
        cat = ambiente_para(texto) if ambiente else None
        amb = _uno(cat, descargar=False) if cat else None   # los ambientes se bajan aparte, no en mitad del reel
        if cat and not amb:
            import threading
            threading.Thread(target=rellenar, args=(cat,), daemon=True, name=f"freesound-{cat}").start()
        if amb:
            entradas += ["-stream_loop", "-1", "-i", str(amb)]
            filtros.append(f"[{n}:a]atrim=0:{total:.2f},highpass=f=120,volume=0.10,afade=t=in:d=0.8,"
                           f"afade=t=out:st={max(0, total - 1.0):.2f}:d=1.0,"
                           "aformat=sample_rates=44100:channel_layouts=stereo[amb]")
            etiquetas.append("[amb]")
            n += 1
        if len(etiquetas) == 1:
            return video, "sin sonidos en el banco"
        filtros.append("".join(etiquetas) + f"amix=inputs={len(etiquetas)}:duration=first:normalize=0,"
                       "alimiter=limit=0.89[out]")
        tmp = video.with_name(video.stem + "_sfx.mp4")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), *entradas, "-filter_complex", ";".join(filtros),
                        "-map", "0:v", "-map", "[out]", "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
                        "-movflags", "+faststart", "-t", f"{total:.2f}", str(tmp)],
                       check=True, timeout=600, capture_output=True)
        if _duracion(tmp) < total - 0.5:
            tmp.unlink(missing_ok=True)
            return video, "la mezcla salió corta; dejo el original"
        tmp.replace(video)
        partes = [f"{len(etiquetas) - 1 - (1 if amb else 0)} whoosh"]
        if amb:
            partes.append(f"ambiente {cat}")
        return video, ", ".join(partes)
    except Exception as ex:
        return video, f"error al sonorizar: {str(ex)[:120]}"


def estado_texto() -> str:
    if not disponible():
        return "Freesound: sin clave."
    tot = {c: len(_indice(c)["sonidos"]) for c in CATEGORIAS}
    return "Freesound (CC0): " + ", ".join(f"{c} {n}" for c, n in tot.items())
