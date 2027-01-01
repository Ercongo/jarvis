"""La web de Asuka (29/12/2026): Athena la construye y la sube sola a GitHub Pages cada noche.

- Página estática (plantilla en web_asuka_plantilla/): redes, su música (escuchar, descargar, letra, por estilo y
  fiesta), últimos vídeos, galería, quién es y «Detrás de la IA», contacto para marcas. Se instala como app (PWA).
- Datos en datos.json, que se rehace con lo que hay: canciones de nexus/canciones (una versión de cada una, a 128 kbps),
  fotos ya publicadas en Instagram (nunca las del día sensual), vídeos publicados con enlace y los enlaces de sus redes.
- Se sube con git por SSH, con una clave de despliegue solo para ese repositorio (~/.ssh/asuka_web). Sin la clave o sin
  el usuario de GitHub puesto, la web se construye igual y queda lista para subir.
- Nada se sirve desde el portátil y no hay cookies ni contador de visitas.
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import unicodedata
from pathlib import Path

AQUI = Path(__file__).parent
PLANTILLA = AQUI / "web_asuka_plantilla"
SITIO = Path.home() / "jarvis" / "web_asuka"
CLAVE = Path.home() / ".ssh" / "asuka_web"
CFG_COMENTARIOS = Path.home() / ".config" / "athena-web" / "supabase.json"   # la guarda Dani (guardar_supabase.sh)
LIMITE_MB = 850                  # GitHub Pages admite ~1 GB: se dejan fuera las canciones más antiguas si no caben

CATEGORIA = {"villancico_flamenco": "Navidad", "pop_navideno": "Navidad", "reyes": "Navidad", "nochevieja": "Navidad",
             "sevillanas": "Feria", "fandangos": "Feria", "rumba": "Feria", "marcha_procesional": "Semana Santa",
             "verano": "Verano", "copla": "Andalucía", "halloween": "Halloween", "romantica": "San Valentín",
             "cumple": "Cumpleaños"}
NOMBRE_ESTILO = {"villancico_flamenco": "Villancico flamenco", "pop_navideno": "Pop navideño", "reyes": "Balada de Reyes",
                 "nochevieja": "Fiesta de Nochevieja", "sevillanas": "Sevillanas", "fandangos": "Fandangos",
                 "rumba": "Rumba", "marcha_procesional": "Marcha procesional", "verano": "Canción del verano",
                 "copla": "Copla", "halloween": "Halloween", "romantica": "Balada romántica", "cumple": "Cumpleaños",
                 "cantautor": "Cantautor", "rumba_indie": "Rumba indie", "synthpop_nocturno": "Synth-pop nocturno",
                 "poptrap": "Pop trap", "lofi": "Lo-fi"}
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
NOMBRE_RED = {"instagram": "Instagram", "tiktok": "TikTok", "threads": "Threads", "youtube": "YouTube",
              "pinterest": "Pinterest", "facebook": "Facebook"}


def _slug(t: str) -> str:
    t = unicodedata.normalize("NFD", t.lower())
    t = "".join(c for c in t if unicodedata.category(c) != "Mn")
    return re.sub(r"[^a-z0-9]+", "-", t).strip("-")[:60] or "cancion"


def _fecha_txt(iso: str) -> str:
    try:
        a, m, d = iso[:10].split("-")
        return f"{int(d)} {MESES[int(m) - 1][:3]} {a}"
    except (ValueError, IndexError):
        return ""


def _ffprobe_dur(ruta: Path) -> float:
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(ruta)],
                           capture_output=True, text=True, timeout=60)
        return float(r.stdout.strip() or 0)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return 0.0


def _foto(origen: Path, destino: Path, w: int, h: int) -> bool:
    if destino.exists() and destino.stat().st_mtime >= origen.stat().st_mtime:
        return True
    try:
        from PIL import Image, ImageOps
        im = ImageOps.exif_transpose(Image.open(origen)).convert("RGB")
        im = ImageOps.fit(im, (w, h), Image.LANCZOS, centering=(0.5, 0.3))
        destino.parent.mkdir(parents=True, exist_ok=True)
        im.save(destino, quality=84, optimize=False, progressive=True)
        return True
    except Exception:
        return False


def _likes(nx) -> dict:
    """url de Instagram → puntuación (me gusta ×10 + alcance), de los datos que Athena ya recoge cada día."""
    out = {}
    for f in nx.e.get("rendimiento", []):
        if f.get("url"):
            out[f["url"].rstrip("/")] = int(f.get("me_gusta") or 0) * 10 + int(f.get("reach") or 0)
    return out


def _fotos_publicadas(nx, ref: Path) -> list[Path]:
    """Fotos ya publicadas en Instagram (sin las del día sensual), las de más «me gusta» primero. Dani puede fijar la
    portada y fotos de la galería, y ocultar las que no quiera (desde Nexus o Telegram)."""
    cfg = nx.e.get("web") or {}
    ocultas = set(cfg.get("fotos_ocultas") or [])
    likes = _likes(nx)
    puntos: dict = {}
    vistas, out = set(), []
    for c in reversed(nx.e.get("cola", [])):
        if c.get("estado") != "publicado" or c.get("red") != "instagram" or c.get("tipo") not in ("foto", "carrusel"):
            continue
        arch = str(c.get("foto_base") or c.get("archivo") or "")
        if "sensual" in arch or c.get("sensual"):
            continue
        nombre = Path(arch).name.split(".instagram")[0].split(".facebook")[0]
        for cand in (ref / nombre, ref / (Path(nombre).stem + ".jpg"), ref / (Path(nombre).stem + ".png")):
            if cand.exists() and cand.name not in vistas and cand.name not in ocultas:
                vistas.add(cand.name)
                out.append(cand)
                puntos[cand.name] = likes.get(str(c.get("url", "")).rstrip("/"), -1)
                break
            if cand.exists():
                break
    if len(out) < 12:                                   # al principio: las aptas más nuevas del índice
        for x in reversed(nx._indice(ref)):
            if x.get("apta") == "publica" and not x.get("cosplay") and (ref / x["archivo"]).exists() \
                    and x["archivo"] not in vistas and x["archivo"] not in ocultas:
                vistas.add(x["archivo"])
                out.append(ref / x["archivo"])
            if len(out) >= 24:
                break
    # las de más «me gusta» delante (a igualdad, la más nueva); las fijadas por Dani, primero de todo
    orden = {f.name: i for i, f in enumerate(out)}
    out.sort(key=lambda f: (-puntos.get(f.name, -1), orden[f.name]))
    fijas = [ref / n for n in (cfg.get("galeria_fija") or []) if (ref / n).exists() and n not in ocultas]
    portada = cfg.get("portada")
    if portada and (ref / portada).exists():
        fijas = [ref / portada] + [f for f in fijas if f.name != portada]
    nombres = {f.name for f in fijas}
    return fijas + [f for f in out if f.name not in nombres]


def ranking_fotos(nx, n: int = 24) -> list[dict]:
    """Para el panel de Nexus: las fotos candidatas con sus «me gusta» y si están fijadas u ocultas."""
    from nexus import REF
    cfg = nx.e.get("web") or {}
    likes = _likes(nx)
    filas, vistas = [], set()
    for c in reversed(nx.e.get("cola", [])):
        if c.get("estado") != "publicado" or c.get("red") != "instagram" or c.get("tipo") not in ("foto", "carrusel"):
            continue
        arch = str(c.get("archivo") or "")
        if "sensual" in arch:
            continue
        nombre = Path(arch).name.split(".instagram")[0].split(".facebook")[0]
        nombre = nombre if (REF / nombre).exists() else Path(nombre).stem + ".jpg"
        if not (REF / nombre).exists() or nombre in vistas:
            continue
        vistas.add(nombre)
        url = str(c.get("url", "")).rstrip("/")
        fila = next((f for f in nx.e.get("rendimiento", []) if str(f.get("url", "")).rstrip("/") == url), {})
        filas.append({"archivo": nombre, "rel": f"referencias/{nombre}", "me_gusta": fila.get("me_gusta"),
                      "alcance": fila.get("reach"), "puntos": likes.get(url, -1), "dia": c.get("dia", ""),
                      "portada": cfg.get("portada") == nombre, "fija": nombre in (cfg.get("galeria_fija") or []),
                      "oculta": nombre in (cfg.get("fotos_ocultas") or [])})
        if len(filas) >= n:
            break
    return sorted(filas, key=lambda f: -f["puntos"])


def construir(nx) -> dict:
    """Rehace la web en ~/jarvis/web_asuka. Devuelve un resumen."""
    from nexus import NX, REF
    SITIO.mkdir(parents=True, exist_ok=True)
    for f in PLANTILLA.rglob("*"):                      # la plantilla (página, app, fuentes, iconos)
        if f.is_file():
            d = SITIO / f.relative_to(PLANTILLA)
            d.parent.mkdir(parents=True, exist_ok=True)
            if not d.exists() or d.read_bytes() != f.read_bytes():
                shutil.copy2(f, d)
    fotos = _fotos_publicadas(nx, REF)

    # canciones: una versión de cada título, la más nueva primero
    cand = NX / "canciones"
    elegidas, titulos = [], set()
    ocultas_c = {o.lower() for o in ((nx.e.get("web") or {}).get("canciones_ocultas") or [])}
    for c in sorted(nx._indice(cand), key=lambda x: x.get("fecha", ""), reverse=True):
        t = (c.get("titulo") or "").strip()
        if not t or t.lower() in titulos or not (cand / c["archivo"]).exists():
            continue
        if t.lower() in ocultas_c or _slug(t) in ocultas_c:
            titulos.add(t.lower())
            continue
        titulos.add(t.lower())
        elegidas.append(c)
    canciones, usados, total = [], set(), 0
    # 01/01/2027: videoclips dibujados (la canción entera con karaoke): los 6 últimos van en la web, en 720p
    try:
        vids = json.loads((NX / "videoclips_dibujo" / "indice.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        vids = []
    todos_vids = vids
    vids = [v for v in vids if Path(v.get("web", "")).exists()][-6:]
    videoclip_de = {str(v.get("titulo", "")).lower(): v for v in vids}
    (SITIO / "videoclips").mkdir(exist_ok=True)
    # apartado «Videoclips» de la web: los 6 últimos se ven en la propia web; los anteriores, con su enlace a YouTube
    videoclips = []
    for v in reversed(todos_vids):
        vs = "vc-" + _slug(str(v.get("titulo", "videoclip")))
        poster = SITIO / "videoclips" / f"{vs}.jpg"
        fuente = v.get("web") if Path(v.get("web", "")).exists() else v.get("video", "")
        if not poster.exists() and fuente and Path(fuente).exists():
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "25", "-i", fuente, "-frames:v", "1", "-vf",
                            "scale=640:-2", "-q:v", "4", str(poster)], capture_output=True, timeout=120)
        local = v in vids
        if local:
            dv = SITIO / "videoclips" / f"{vs}.mp4"
            if not dv.exists() or dv.stat().st_size != Path(v["web"]).stat().st_size:
                shutil.copy2(v["web"], dv)
            total += dv.stat().st_size / 1e6
        if not local and not v.get("youtube"):
            continue
        videoclips.append({"titulo": v.get("titulo", ""), "video": f"videoclips/{vs}.mp4" if local else "",
                           "poster": f"videoclips/{vs}.jpg" if poster.exists() else "", "youtube": v.get("youtube", ""),
                           "fecha_txt": _fecha_txt(v.get("fecha", ""))})
    (SITIO / "canciones").mkdir(exist_ok=True)
    (SITIO / "portadas").mkdir(exist_ok=True)
    for c in elegidas:
        slug = _slug(c["titulo"])
        while slug in usados:
            slug += "-b"
        usados.add(slug)
        mp3 = SITIO / "canciones" / f"{slug}.mp3"
        if not mp3.exists():
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(cand / c["archivo"]), "-codec:a", "libmp3lame",
                                "-b:a", "128k", "-ar", "44100", "-metadata", f"title={c['titulo']}",
                                "-metadata", "artist=Asuka Kamado Ackerman", "-metadata", "comment=Creada con IA",
                                str(mp3)], capture_output=True, timeout=600)
            if r.returncode != 0:
                continue
        tam = mp3.stat().st_size / 1e6
        if total + tam > LIMITE_MB:                    # no cabe: las más antiguas se quedan fuera
            mp3.unlink(missing_ok=True)
            continue
        total += tam
        portada = SITIO / "portadas" / f"{slug}.jpg"
        if fotos and not portada.exists():
            idx = int(hashlib.md5(slug.encode()).hexdigest(), 16) % len(fotos)
            _foto(fotos[idx], portada, 512, 512)
        dur = _ffprobe_dur(mp3)
        g = c.get("genero", "")
        letra = re.sub(r"\n{3,}", "\n\n", (c.get("letra") or "").strip())
        vc = videoclip_de.get(c["titulo"].lower())
        vc_web = f"videoclips/vc-{_slug(vc['titulo'])}.mp4" if vc else ""
        canciones.append({
            "videoclip": vc_web, "youtube": (vc or {}).get("youtube", ""),
            "id": slug, "titulo": c["titulo"], "mp3": f"canciones/{slug}.mp3", "descarga": f"Asuka - {c['titulo']}.mp3",
            "portada": f"portadas/{slug}.jpg" if portada.exists() else "icono-512.png",
            "estilo": NOMBRE_ESTILO.get(g, g.replace("_", " ").capitalize() or "Canción"),
            "categoria": CATEGORIA.get(g) or ("Su día a día" if str(c.get("tema", "")).startswith("temporada") else "Gaming y anime"), "letra": letra, "fecha": c.get("fecha", ""),
            "fecha_txt": _fecha_txt(c.get("fecha", "")), "duracion": f"{int(dur // 60)}:{int(dur % 60):02d}" if dur else ""})
    con_video = {Path(x["video"]).name for x in videoclips if x.get("video")}
    for f in (SITIO / "videoclips").glob("*.mp4"):       # los que ya no están entre los 6 últimos
        if f.name not in con_video:
            f.unlink()
    vivos = {Path(x["mp3"]).name for x in canciones}
    for f in (SITIO / "canciones").glob("*.mp3"):       # las que ya no están
        if f.name not in vivos:
            f.unlink()
            (SITIO / "portadas" / (f.stem + ".jpg")).unlink(missing_ok=True)

    # galería (12) y foto principal
    (SITIO / "fotos").mkdir(exist_ok=True)
    galeria = []
    for i, f in enumerate(fotos[:12]):
        d = SITIO / "fotos" / f"{i + 1:02d}.jpg"
        if _foto(f, d, 600, 750) or d.exists():
            galeria.append({"src": f"fotos/{d.name}?v={int(f.stat().st_mtime)}", "alt": "Asuka, imagen generada con IA"})
    for f in (SITIO / "fotos").glob("*.jpg"):
        if int(f.stem) > len(galeria):
            f.unlink()
    # 01/01/2027: portada y fondo elegidos por Dani (~/jarvis/web_asuka_extra); si no están, la foto con más «me gusta»
    extra = Path.home() / "jarvis/web_asuka_extra"
    portada_dani = next((extra / n for n in ("portada.jpg", "portada.png", "portada.webp") if (extra / n).exists()), None)
    fondo_dani = next((extra / n for n in ("fondo.jpg", "fondo.png", "fondo.webp") if (extra / n).exists()), None)
    portada_ancha = False
    if portada_dani:
        from PIL import Image
        with Image.open(portada_dani) as im:
            portada_ancha = im.width / im.height > 1.2
            w = min(1920, im.width)
            h = round(w * im.height / im.width)
        _foto(portada_dani, SITIO / "portada.jpg", w, h)
        _foto(portada_dani, SITIO / "portada-og.jpg", 1200, 630)
    elif fotos:
        _foto(fotos[0], SITIO / "portada.jpg", 800, 1000)
        _foto(fotos[0], SITIO / "portada-og.jpg", 1200, 630)
    # 01/01/2027: carrusel de portada con las imágenes de Dani (~/jarvis/web_asuka_extra/carrusel, por orden de nombre)
    carrusel = []
    dc = extra / "carrusel"
    (SITIO / "carrusel").mkdir(exist_ok=True)
    fuentes_c = sorted(p for p in dc.glob("*") if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")) if dc.exists() else []
    for i, f in enumerate(fuentes_c, 1):
        d = SITIO / "carrusel" / f"{i:02d}.jpg"
        if _foto(f, d, 1920, 1080):
            carrusel.append(f"carrusel/{d.name}?v={int(f.stat().st_mtime)}")
    for f in (SITIO / "carrusel").glob("*.jpg"):
        if int(f.stem) > len(carrusel):
            f.unlink()
    if carrusel:
        portada_ancha = True
        _foto(fuentes_c[0], SITIO / "portada.jpg", 1920, 1080)
        _foto(fuentes_c[0], SITIO / "portada-og.jpg", 1200, 630)
    if fondo_dani:
        from PIL import Image
        with Image.open(fondo_dani) as im:
            w = min(1600, im.width)
            h = round(w * im.height / im.width)
        _foto(fondo_dani, SITIO / "fondo.jpg", w, h)
    else:
        (SITIO / "fondo.jpg").unlink(missing_ok=True)

    # vídeos publicados con enlace
    videos, textos = [], set()
    for c in reversed(nx.e.get("cola", [])):
        if c.get("estado") != "publicado" or c.get("tipo") not in ("video", "reel") or not c.get("url"):
            continue
        if c.get("red") not in ("tiktok", "instagram", "youtube"):
            continue
        tx = re.split(r"(?<=[.!?])\s|\n", re.sub(r"#\S+", "", c.get("texto") or "").strip())[0][:160]
        clave = tx.lower()[:60]
        if not tx or clave in textos:
            continue
        textos.add(clave)
        videos.append({"url": c["url"], "texto": tx, "red": NOMBRE_RED.get(c["red"], c["red"]),
                       "fecha_txt": _fecha_txt(c.get("publicado_t") or c.get("dia", ""))})
        if len(videos) >= 9:
            break

    enl = nx.enlaces()
    cu = nx.e.get("cuentas") or {}
    if (cu.get("instagram") or {}).get("usuario"):
        enl.setdefault("threads", f"https://www.threads.net/@{cu['instagram']['usuario']}")
    orden = ["instagram", "tiktok", "youtube", "threads", "facebook", "pinterest"]
    redes = [{"red": r, "nombre": NOMBRE_RED[r], "url": enl[r]} for r in orden if enl.get(r)]
    ident = nx.e.get("id", {})
    wcfg = nx.e.get("web") or {}
    com = {}
    try:
        k = json.loads(CFG_COMENTARIOS.read_text())
        com = {"url": k["url"], "clave": k["publica"]}          # solo la PÚBLICA va a la web
    except (OSError, ValueError, KeyError):
        pass
    datos = {
        "actualizado": _fecha_txt(time.strftime("%Y-%m-%d")),
        "lema": wcfg.get("lema") or "Pelirroja de Sevilla. Xbox, anime y peso muerto. Humor seco, estética oscura.",
        "bio": wcfg.get("bio") or ((ident.get("bios") or {}).get("youtube") or "").replace("✦ creadora digital IA", "").strip(),
        "comentarios": com,
        "correo": ident.get("correo", ""), "foto_principal": f"portada.jpg?v={int(time.time() // 86400)}",
        "portada_ancha": portada_ancha, "carrusel": carrusel,
        "fondo": f"fondo.jpg?v={int(fondo_dani.stat().st_mtime)}" if fondo_dani else "",
        "redes": redes, "canciones": canciones, "videos": videos, "fotos": galeria,
        "videoclips": videoclips}
    nuevo = json.dumps(datos, ensure_ascii=False, indent=1)
    dj = SITIO / "datos.json"
    if not dj.exists() or dj.read_text(encoding="utf-8") != nuevo:
        dj.write_text(nuevo, encoding="utf-8")
    return {"canciones": len(canciones), "mb": round(total), "fotos": len(galeria), "videos": len(videos),
            "redes": len(redes)}


def _git(*args, timeout=600) -> subprocess.CompletedProcess:
    env = dict(os.environ, GIT_SSH_COMMAND=f"ssh -i {CLAVE} -o IdentitiesOnly=yes -o StrictHostKeyChecking=accept-new")
    return subprocess.run(["git", *args], cwd=SITIO, capture_output=True, text=True, timeout=timeout, env=env)


def publicar(usuario: str) -> str:
    """Sube la web a github.com/<usuario>/<usuario>.github.io (rama main). Devuelve qué pasó."""
    if not usuario:
        return "web construida; falta el usuario de GitHub de Asuka para subirla"
    if not CLAVE.exists():
        return "web construida; falta la clave de despliegue (~/.ssh/asuka_web)"
    remoto = f"git@github.com:{usuario}/{usuario}.github.io.git"
    if not (SITIO / ".git").exists():
        _git("init", "-q", "-b", "main")
        _git("config", "user.name", "Asuka (Athena)")
        _git("config", "user.email", f"{usuario}@users.noreply.github.com")
    if _git("remote", "get-url", "origin").returncode != 0:
        _git("remote", "add", "origin", remoto)
    else:
        _git("remote", "set-url", "origin", remoto)
    _git("add", "-A")
    if not _git("status", "--porcelain").stdout.strip():
        return "web al día (sin cambios)"
    _git("commit", "-q", "-m", f"Web de Asuka {time.strftime('%Y-%m-%d %H:%M')}")
    r = _git("push", "-q", "-u", "origin", "main", timeout=1800)
    if r.returncode != 0:
        return f"no he podido subir la web: {r.stderr.strip()[-200:]}"
    return f"web subida a https://{usuario}.github.io"


def clave_publica() -> str:
    """Crea (si no existe) la clave de despliegue y devuelve la parte pública, que es la que se pega en GitHub."""
    if not CLAVE.exists():
        CLAVE.parent.mkdir(mode=0o700, exist_ok=True)
        subprocess.run(["ssh-keygen", "-t", "ed25519", "-N", "", "-C", "athena-web-asuka", "-f", str(CLAVE)],
                       capture_output=True, timeout=60, check=True)
    return (CLAVE.with_suffix(".pub")).read_text().strip()


# ---------------------------------------------------------------- comentarios y dedicatorias (moderación)
RX_PRIVADO = re.compile(r"(https?://|www\.|\.(com|es|net|org)\b|@\w+\.\w+|(\+34)?\s?[6789]\d{2}[\s.-]?\d{3}[\s.-]?\d{3}|"
                        r"\b(calle|c/|avda|avenida|plaza)\s+\w+\s+\d+)", re.I)


def _sb(metodo: str, ruta: str, cuerpo=None):
    import urllib.request
    k = json.loads(CFG_COMENTARIOS.read_text())
    h = {"apikey": k["secreta"], "Content-Type": "application/json", "Prefer": "return=representation"}
    if k["secreta"].startswith("eyJ"):
        h["Authorization"] = "Bearer " + k["secreta"]
    req = urllib.request.Request(f"{k['url']}/rest/v1/{ruta}", method=metodo, headers=h,
                                 data=json.dumps(cuerpo).encode() if cuerpo is not None else None)
    with urllib.request.urlopen(req, timeout=30) as r:
        t = r.read().decode() or "[]"
    return json.loads(t)


def comentarios_activos() -> bool:
    return CFG_COMENTARIOS.exists()


def pendientes(limite: int = 30) -> list[dict]:
    return _sb("GET", f"comentarios?select=id,creado,cancion,tipo,nombre,para,texto,estado,motivo&estado=eq.pendiente"
                      f"&order=creado.asc&limit={limite}")


def ultimos(limite: int = 40) -> list[dict]:
    return _sb("GET", f"comentarios?select=id,creado,cancion,tipo,nombre,para,texto,estado,motivo"
                      f"&order=creado.desc&limit={limite}")


def marcar(cid: int, estado: str, motivo: str = "") -> None:
    _sb("PATCH", f"comentarios?id=eq.{int(cid)}", {"estado": estado, "motivo": motivo[:200] or None})


def borrar(cid: int) -> None:
    _sb("DELETE", f"comentarios?id=eq.{int(cid)}")


def limpiar_rechazados() -> None:
    """Los no publicados se borran a los 30 días (lo dice la página de privacidad)."""
    import datetime as _dt
    hace = (_dt.datetime.utcnow() - _dt.timedelta(days=30)).strftime("%Y-%m-%dT%H:%M:%S")
    _sb("DELETE", f"comentarios?estado=eq.rechazado&creado=lt.{hace}")


def moderar(nx) -> list[dict]:
    """Revisa los pendientes: lo limpio se publica, lo claramente malo se rechaza y lo dudoso queda para Dani.
    Devuelve los dudosos (para avisarle por Telegram)."""
    dudosos = []
    for c in pendientes():
        if c.get("motivo"):                               # ya revisado y esperando a Dani
            continue
        todo = f"{c.get('nombre', '')} {c.get('para') or ''} {c.get('texto', '')}"
        if RX_PRIVADO.search(todo):
            marcar(c["id"], "rechazado", "enlace o dato personal")
            continue
        try:
            v = nx._ia("Moderas los comentarios y dedicatorias de la web de una creadora digital (personaje IA). "
                       "Devuelve SOLO JSON.",
                       "Mensaje para publicar en una web pública:\n"
                       f"Nombre: {c.get('nombre')}\nPara: {c.get('para') or '-'}\nTexto: {c.get('texto')}\n\n"
                       "Reglas: NO se publican insultos, acoso, odio, amenazas, contenido sexual, nada que implique a "
                       "menores de forma inapropiada, datos personales (apellidos completos, direcciones, teléfonos, "
                       "centros), spam o publicidad, suplantación, política o religión en tono ofensivo. SÍ se publican "
                       "saludos, cariño, dedicatorias, opiniones sobre las canciones (también críticas educadas).\n"
                       'JSON: {"veredicto": "publicar" | "rechazar" | "dudoso", "motivo": "corto"}', max_tokens=200)
            ver, mot = str(v.get("veredicto", "dudoso")).lower(), str(v.get("motivo", ""))[:120]
        except Exception as ex:
            ver, mot = "dudoso", f"no se ha podido revisar ({str(ex)[:60]})"
        if ver.startswith("publ"):
            marcar(c["id"], "publicado", "")
        elif ver.startswith("rech"):
            marcar(c["id"], "rechazado", mot or "no cumple las normas")
        else:
            marcar(c["id"], "pendiente", "dudoso: " + (mot or "revisar"))
            dudosos.append(dict(c, motivo=mot))
    return dudosos
