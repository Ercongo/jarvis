"""Videoclips dibujados de la canción ENTERA (01/01/2027).

Dani: «vídeoclip de las canciones completas simulando sus letras con dibujos, que sea la canción entera». Decisiones de
Dani: el estilo de dibujo cambia según el estilo de la canción; se publica en la web y en YouTube; la letra en modo
karaoke (cada palabra se ilumina al cantarla); uno a la semana, con el mejor tema nuevo.

Cómo se hace (gratis):
  1. Se elige la canción: la marcada como favorita más nueva que no tenga videoclip; si no, la más nueva.
  2. Sincronización: faster-whisper (en el portátil) escucha la canción con marcas de tiempo por palabra y se encaja la
     letra escrita (que es la buena) sobre lo que ha oído; lo que no oye bien se reparte entre lo que sí.
  3. Escenas: los versos se agrupan en 14-24 escenas de ~7-12 s; la IA escribe qué dibujo ilustra cada una.
  4. Dibujos: en Kaggle con el LoRA de Asuka (así es siempre la misma chica), en horizontal (1344x768), sin el LoRA de
     piel realista ni el grano (son dibujos).
  5. Montaje en el portátil con ffmpeg: cada dibujo con un movimiento de cámara suave, fundidos, la letra en karaoke
     (subtítulos ASS con \\kf), el título al principio y el aviso de IA. 1920x1080 para YouTube y 1280x720 para la web.
  6. Publicación: YouTube (vídeo normal, marcado como contenido sintético) y la web (se guardan los 6 últimos).
Los martes de 11 a 18 h, si Kaggle está libre. Órdenes: «nexus, videoclip dibujado [de <título>]», «nexus, quita/pon
los videoclips dibujados».
"""
from __future__ import annotations

import difflib
import json
import random
import re
import shutil
import subprocess
import time
import unicodedata
from pathlib import Path

NX = Path.home() / "jarvis/nexus"
CARPETA = NX / "videoclips_dibujo"
INDICE = CARPETA / "indice.json"

ESTILO_BASE = "no text, no letters, no words, no logos, no watermark, original characters only"
ESTILOS = {
    "comic": "inked graphic novel illustration, bold black ink lines, flat vivid colors, halftone shading, dramatic "
             "comic panel composition",
    "acuarela": "soft watercolor illustration on textured paper, loose brush strokes, washed pastel colors, gentle light",
    "manga": "original manga-style digital illustration, clean line art, cel shading, vibrant colors, cinematic anime "
             "lighting (original design, not from any existing series)",
    "navidad": "warm storybook christmas illustration, gouache painting, cozy golden lights, soft grain",
    "folk": "vibrant mediterranean folk poster illustration, gouache, bold shapes, warm sunny colors, andalusian details",
    "solemne": "respectful chiaroscuro oil painting illustration, candlelight, deep shadows, muted colors",
    "noche": "neon synthwave illustration, dark city at night, glowing magenta and cyan lights, painterly digital art",
    "epico": "epic painterly fantasy illustration, dramatic sky, cinematic lighting, rich textures",
}
ESTILO_DE = {"rock": "comic", "punk": "comic", "metal": "comic", "rap": "comic", "himno": "comic",
             "vikinga": "epico", "synthpop_nocturno": "noche", "poptrap": "manga", "anime": "manga", "pop": "manga",
             "cantautor": "acuarela", "lofi": "acuarela", "bachata": "acuarela", "romantica": "acuarela",
             "reyes": "navidad", "villancico_flamenco": "navidad", "pop_navideno": "navidad", "nochevieja": "navidad",
             "sevillanas": "folk", "rumba": "folk", "fandangos": "folk", "copla": "folk", "rumba_indie": "folk",
             "cumbia": "folk", "salsa": "folk", "verano": "folk", "cumple": "manga", "halloween": "comic",
             "marcha_procesional": "solemne"}
ETIQUETA = re.compile(r"^\s*\[([^\]]+)\]\s*$")


def _norm(t: str) -> str:
    t = unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9ñ]+", "", t)


def _indice() -> list[dict]:
    try:
        return json.loads(INDICE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []


def elegir(nx, titulo: str = "") -> dict | None:
    """La canción: la pedida; si no, la favorita más nueva sin videoclip; si no, la más nueva con letra."""
    hechos = {x.get("titulo", "").lower() for x in _indice()}
    carpeta = NX / "canciones"
    ind = [c for c in nx._indice(carpeta) if (carpeta / c.get("archivo", "")).exists() and (c.get("letra") or "").strip()
           and "[" in c.get("letra", "")]
    if titulo:
        t = _norm(titulo)
        return next((c for c in reversed(ind) if _norm(c.get("titulo", "")) == t), None) or \
            next((c for c in reversed(ind) if t in _norm(c.get("titulo", ""))), None)
    libres = [c for c in ind if c.get("titulo", "").lower() not in hechos]
    fav = [c for c in libres if str(c.get("favorita", "")).lower() in ("true", "1", "si", "sí")]
    pool = sorted(fav or libres, key=lambda c: c.get("fecha", ""))
    return pool[-1] if pool else None


# ------------------------------------------------------------------ sincronización de la letra
def lineas_de(letra: str) -> list[dict]:
    out, parte = [], ""
    for ln in letra.splitlines():
        m = ETIQUETA.match(ln)
        if m:
            parte = m.group(1).strip()
            continue
        if ln.strip():
            out.append({"texto": ln.strip(), "parte": parte, "palabras": ln.strip().split()})
    return out


def sincronizar(mp3: Path, letra: str, log=print) -> tuple[list[dict], float]:
    """Cada línea con su inicio y fin, y cada palabra con el suyo: [{texto, parte, ini, fin, tiempos: [(i, f)]}]."""
    lineas = lineas_de(letra)
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(mp3)], capture_output=True, text=True).stdout.strip() or 0)
    oidas = []
    try:
        from faster_whisper import WhisperModel
        m = WhisperModel("small", device="cpu", compute_type="int8")
        estribillo = " ".join(x["texto"] for x in lineas if "chorus" in x["parte"].lower())[:400]
        import numpy as np                               # el audio, decodificado con ffmpeg (PyAV nuevo falla)
        crudo = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                               capture_output=True, check=True, timeout=300).stdout
        audio = np.frombuffer(crudo, dtype=np.int16).astype(np.float32) / 32768.0
        segs, _ = m.transcribe(audio, language="es", word_timestamps=True, vad_filter=False, beam_size=1,
                               initial_prompt=estribillo or None, condition_on_previous_text=False)
        for s in segs:
            for w in (s.words or []):
                if _norm(w.word):
                    oidas.append((_norm(w.word), float(w.start), float(w.end)))
    except Exception as ex:
        log(f"videoclip dibujado: sin sincronización fina ({ex!r})"[:200])
    letra_pal = [(_norm(p), i) for i, ln in enumerate(lineas) for p in ln["palabras"] if _norm(p)]
    tiempos: list[tuple[float, float] | None] = [None] * len(letra_pal)
    if oidas:
        sm = difflib.SequenceMatcher(None, [p for p, _ in letra_pal], [o[0] for o in oidas], autojunk=False)
        for a, b, n in sm.get_matching_blocks():
            for k in range(n):
                tiempos[a + k] = (oidas[b + k][1], oidas[b + k][2])
    acertadas = sum(1 for t in tiempos if t)
    # lo que no se ha oído: se reparte entre las palabras conocidas de alrededor (o por toda la parte cantada)
    ini_voz = next((t[0] for t in tiempos if t), min(12.0, dur * 0.08))
    fin_voz = next((t[1] for t in reversed(tiempos) if t), dur - min(10.0, dur * 0.06))
    conocidos = [(-1, ini_voz)] + [(i, t[0]) for i, t in enumerate(tiempos) if t] + [(len(tiempos), fin_voz)]
    for (i0, t0), (i1, t1) in zip(conocidos, conocidos[1:]):
        huecos = i1 - i0 - 1
        if huecos <= 0:
            continue
        paso = max(0.15, (t1 - t0) / (huecos + 1))
        for k in range(1, huecos + 1):
            tiempos[i0 + k] = (t0 + paso * k, t0 + paso * k + paso * 0.9)
    for ln in lineas:
        ln["tiempos"] = []
    for (p, i), t in zip(letra_pal, tiempos):
        lineas[i]["tiempos"].append(t)
    ult = 0.0
    for ln in lineas:                                   # siempre hacia delante y sin pisarse
        ts = [t for t in ln["tiempos"] if t] or [(ult, ult + 2.0)]
        ln["ini"] = max(ult, ts[0][0])
        ln["fin"] = max(ln["ini"] + 0.8, ts[-1][1])
        ult = ln["ini"]
    log(f"videoclip dibujado: letra sincronizada ({acertadas} de {len(letra_pal)} palabras oídas)")
    return lineas, dur


# ------------------------------------------------------------------ escenas y dibujos
def escenas(nx, c: dict, lineas: list[dict], dur: float) -> list[dict]:
    grupos, actual = [], []
    for ln in lineas:
        if actual and (ln["parte"] != actual[0]["parte"] or ln["ini"] - actual[0]["ini"] > 9.0):
            grupos.append(actual)
            actual = []
        actual.append(ln)
    if actual:
        grupos.append(actual)
    es = [{"ini": 0.0, "texto": "(intro instrumental: presenta el mundo de la canción)"}] if lineas and lineas[0]["ini"] > 4 else []
    for g in grupos:
        es.append({"ini": g[0]["ini"] - 0.4, "texto": " / ".join(x["texto"] for x in g)})
    if lineas and dur - lineas[-1]["fin"] > 8:
        es.append({"ini": lineas[-1]["fin"] + 1.0, "texto": "(final instrumental: cierre de la historia)"})
    while len(es) > 24:                                  # demasiadas: se juntan las más cortas
        k = min(range(1, len(es)), key=lambda i: es[i]["ini"] - es[i - 1]["ini"])
        es[k - 1]["texto"] += " / " + es[k]["texto"]
        del es[k]
    es[0]["ini"] = 0.0
    for a, b in zip(es, es[1:]):
        a["fin"] = b["ini"]
    es[-1]["fin"] = dur
    estilo = ESTILO_DE.get(c.get("genero", ""), "manga")
    lista = "\n".join(f"{i + 1}. {e['texto'][:220]}" for i, e in enumerate(es))
    r = nx._ia("Diriges videoclips ilustrados. Devuelve SOLO JSON, las descripciones en inglés.",
               f"Canción «{c.get('titulo')}» ({c.get('genero')}) de Asuka: chica de 26 años, de Sevilla, gamer, motera, "
               f"pelo rojo rizado largo y gafas finas de metal. Tema: {c.get('tema', '')}.\nPara cada escena, un dibujo "
               "que CUENTE lo que dice ese trozo de letra (imágenes concretas, no abstractas), con continuidad: los "
               "mismos sitios y la misma ropa de Asuka a lo largo del vídeo, y algún plano sin ella (sitios, objetos). "
               "Nada sexual, sin perros, sin personajes de series o juegos existentes, sin texto dentro del dibujo.\n"
               f"{lista}\n\nJSON: {{\"ropa\": \"ONLY her clothes for the whole video (no hair, no body), in English\", \"escenas\": "
               "[{\"n\": 1, \"ella\": true/false, \"dibujo\": \"scene description in English, 25-45 words\"}, …]}",
               max_tokens=3000)
    ropa = str(r.get("ropa") or "a black leather jacket over a dark hoodie")[:160]
    porn = {int(x.get("n", 0)): x for x in (r.get("escenas") or []) if isinstance(x, dict)}
    for i, e in enumerate(es):
        x = porn.get(i + 1) or {"ella": True, "dibujo": "she looks at the city at dusk, thoughtful"}
        quien = (f"asukaka, a young woman with long deep red curly hair and thin metal glasses, wearing {ropa}, "
                 if x.get("ella", True) else "")
        e["prompt"] = f"{ESTILOS[estilo]}. {quien}{str(x.get('dibujo', ''))[:400]}. {ESTILO_BASE}"
        e["ella"] = bool(x.get("ella", True))
    return es


def lanzar(nx, titulo: str = "", prueba: bool = False) -> str:
    import nexus_lora
    c = elegir(nx, titulo)
    if not c:
        nx.e["videoclip_dibujo"] = {"estado": "sin_cancion"}
        nx._guardar()
        return "No hay canción nueva con letra para el videoclip dibujado."
    mp3 = NX / "canciones" / c["archivo"]
    lineas, dur = sincronizar(mp3, c["letra"], nx.log)
    es = escenas(nx, c, lineas, dur)
    semilla = random.randint(1, 10 ** 6)
    trabajos = [{"nombre": f"vd{time.strftime('%m%d')}_{i:02d}", "prompt": e["prompt"][:1900], "n": 1,
                 "semilla": semilla + i, "ancho": 1344, "alto": 768} for i, e in enumerate(es)]
    lo = nx.e.get("lora", {})
    nexus_lora.lanzar_fotos(trabajos, minutos=120, fuerza=float(lo.get("fuerza", 1.0)), realismo=0.0, grano=0.0)
    nx.e["videoclip_dibujo"] = {"estado": "lanzado", "t": time.time(), "cancion": c["archivo"], "prueba": prueba,
                                "titulo": c.get("titulo", ""), "genero": c.get("genero", ""), "dur": dur,
                                "escenas": [{k: e[k] for k in ("ini", "fin", "texto")} | {"nombre": t["nombre"]}
                                            for e, t in zip(es, trabajos)],
                                "lineas": [{"texto": x["texto"], "ini": x["ini"], "fin": x["fin"],
                                            "tiempos": x["tiempos"]} for x in lineas]}
    nx._guardar()
    return (f"Videoclip dibujado de «{c.get('titulo')}» en marcha: {len(es)} dibujos en Kaggle "
            f"({ESTILO_DE.get(c.get('genero', ''), 'manga')}), la canción entera con la letra en karaoke. ~40 min.")


# ------------------------------------------------------------------ montaje
def _ass_tiempo(s: float) -> str:
    s = max(0.0, s)
    return f"{int(s // 3600)}:{int(s % 3600 // 60):02d}:{s % 60:05.2f}"


def _ass(vd: dict, destino: Path, ancho: int, alto: int) -> Path:
    fs = int(alto * 0.058)
    cab = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {ancho}
PlayResY: {alto}
WrapStyle: 0

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Letra,DejaVu Sans,{fs},&H003F31E0,&H00FFFFFF,&H00120718,&H96000000,1,0,0,0,100,100,0,0,1,{max(3, fs // 14)},2,2,80,80,{int(alto * 0.07)},1
Style: Titulo,DejaVu Sans,{int(fs * 1.7)},&H00FFFFFF,&H00FFFFFF,&H00120718,&H96000000,1,0,0,0,100,100,1,0,1,{max(4, fs // 10)},3,5,80,80,0,1
Style: Aviso,DejaVu Sans,{int(fs * 0.45)},&H00DDDDDD,&H00DDDDDD,&H00000000,&H96000000,0,0,0,0,100,100,0,0,1,2,1,3,40,40,30,1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ev = []
    t_titulo = min(6.0, max(3.0, (vd["lineas"][0]["ini"] if vd["lineas"] else 6.0) - 0.5))
    ev.append(f"Dialogue: 1,{_ass_tiempo(0.3)},{_ass_tiempo(t_titulo)},Titulo,,0,0,0,,{{\\fad(500,500)}}"
              f"{vd['titulo']}\\N{{\\fs{int(fs * 0.7)}}}Asuka Kamado Ackerman")
    ev.append(f"Dialogue: 1,{_ass_tiempo(0.3)},{_ass_tiempo(8)},Aviso,,0,0,0,,{{\\fad(400,400)}}"
              "Música, voz e ilustraciones creadas con IA")
    lns = vd["lineas"]
    for i, ln in enumerate(lns):
        ini = max(0.0, ln["ini"] - 0.35)
        sig = lns[i + 1]["ini"] - 0.4 if i + 1 < len(lns) else ln["fin"] + 1.5
        fin = max(ln["fin"] + 0.3, min(sig, ln["fin"] + 1.5))
        palabras = ln["texto"].split()
        ts = ln.get("tiempos") or []
        trozos, cursor = [], ini
        for k, p in enumerate(palabras):
            t = ts[k] if k < len(ts) and ts[k] else None
            p_ini = t[0] if t else cursor
            p_fin = t[1] if t else p_ini + 0.3
            espera = max(0, int(round((p_ini - cursor) * 100)))
            canta = max(5, int(round((p_fin - p_ini) * 100)))
            if espera:
                trozos.append(f"{{\\k{espera}}}")
            trozos.append(f"{{\\kf{canta}}}{p.replace('{', '(').replace('}', ')')} ")
            cursor = p_ini + canta / 100
        ev.append(f"Dialogue: 0,{_ass_tiempo(ini)},{_ass_tiempo(fin)},Letra,,0,0,0,,{{\\fad(150,150)}}" + "".join(trozos).rstrip())
    destino.write_text(cab + "\n".join(ev) + "\n", encoding="utf-8")
    return destino


def montar(vd: dict, dibujos: dict[str, Path], mp3: Path, destino: Path, ancho: int = 1920, alto: int = 1080) -> Path:
    tmp = destino.parent / f"_tmp{ancho}"
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    fps = 30
    clips = []
    ultimo = None
    for i, e in enumerate(vd["escenas"]):
        img = dibujos.get(e["nombre"]) or ultimo
        if not img:
            continue
        ultimo = img
        d = max(0.5, e["fin"] - e["ini"])
        n = max(2, int(round(d * fps)))
        zin = i % 2 == 0                                 # alterna acercarse y alejarse, y la dirección del paseo
        z = f"min(1+{0.10 / n:.6f}*on,1.10)" if zin else f"max(1.10-{0.10 / n:.6f}*on,1)"
        x = "iw/2-(iw/zoom/2)" + ("+on*0.15" if i % 3 == 1 else "-on*0.15" if i % 3 == 2 else "")
        vf = (f"scale={ancho * 2}:{alto * 2}:force_original_aspect_ratio=increase,crop={ancho * 2}:{alto * 2},"
              f"zoompan=z='{z}':x='max(0,min({x},iw-iw/zoom))':y='ih/2-(ih/zoom/2)':d={n}:s={ancho}x{alto}:fps={fps},"
              f"fade=t=in:st=0:d=0.3,fade=t=out:st={max(0, d - 0.3):.2f}:d=0.3,format=yuv420p")
        out = tmp / f"e{i:02d}.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(img), "-vf", vf, "-frames:v", str(n), "-c:v",
                        "libx264", "-preset", "veryfast", "-crf", "20", "-r", str(fps), str(out)],
                       check=True, timeout=1800)
        clips.append(out)
    lista = tmp / "lista.txt"
    lista.write_text("".join(f"file '{p.name}'\n" for p in clips))
    mudo = tmp / "mudo.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy",
                    str(mudo)], check=True, cwd=tmp, timeout=900)
    ass = _ass(vd, tmp / "letra.ass", ancho, alto)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(mudo), "-i", str(mp3), "-vf", f"ass={ass.name}",
                    "-map", "0:v", "-map", "1:a", "-c:v", "libx264", "-preset", "veryfast",
                    "-crf", "21" if ancho >= 1920 else "25", "-c:a", "aac", "-b:a", "192k" if ancho >= 1920 else "128k",
                    "-movflags", "+faststart", "-shortest", str(destino.resolve())], check=True, cwd=tmp, timeout=3600)
    shutil.rmtree(tmp, ignore_errors=True)
    return destino


def recoger(nx, st: str) -> str:
    import nexus_lora
    vd = nx.e.get("videoclip_dibujo") or {}
    vd["estado"] = "montando"                        # 01/01: antes ponía «fallido» desde el principio y confundía
    nx.e["videoclip_dibujo"] = vd

    def fallo(txt: str) -> str:
        vd["estado"] = "fallido"
        nx._guardar()
        return txt
    try:
        pngs, inf = nexus_lora.recoger_fotos()
    except Exception as ex:
        return fallo(f"No he podido bajar los dibujos del videoclip: {str(ex)[:120]}")
    dibujos = {p.stem: p for p in pngs if p.stem.startswith("vd")}
    if len(dibujos) < max(4, len(vd.get("escenas", [])) // 2):
        return fallo(f"El videoclip dibujado ha fallado en Kaggle ({st}, {len(dibujos)} dibujos); lo reintento la semana que viene.")
    slug = re.sub(r"[^a-z0-9]+", "-", _norm_esp(vd.get("titulo") or "videoclip")).strip("-")[:50] or "videoclip"
    d = CARPETA / f"{time.strftime('%Y%m%d')}-{slug}"
    d.mkdir(parents=True, exist_ok=True)
    for k, p in dibujos.items():
        shutil.copy2(p, d / p.name)
    dibujos = {p.stem: p for p in d.glob("vd*.png")}
    mp3 = NX / "canciones" / vd["cancion"]
    try:
        grande = montar(vd, dibujos, mp3, d / f"{slug}-1080p.mp4")
        web = montar(vd, dibujos, mp3, d / f"{slug}-720p.mp4", 1280, 720)
    except Exception as ex:
        return fallo(f"No he podido montar el videoclip dibujado: {str(ex)[:160]}")
    yt = ""
    # 01/01/2027, Dani: «quiero que lo hagas automatizado… que la suba a YouTube y a la web»: se publica siempre, salvo
    # que se active a mano la revisión previa (videoclip_dibujo_revisar)
    if vd.get("prueba") and nx.e.get("videoclip_dibujo_revisar"):
        vd["estado"], vd["video"] = "prueba", str(grande)
        nx._guardar()
        return (f"Prueba del videoclip dibujado de «{vd.get('titulo')}» montada (sin publicar): {grande}")
    if getattr(nx, "youtube", None) and nx.youtube.conectado:
        try:
            ind = nx._indice(NX / "canciones")
            letra = next((x.get("letra", "") for x in ind if x.get("archivo") == vd["cancion"]), "")
            letra = re.sub(r"(?m)^\s*\[[^\]]+\]\s*\n?", "", letra).strip()
            desc = (f"«{vd.get('titulo')}» · Asuka Kamado Ackerman\nVideoclip ilustrado con la canción entera y la letra.\n"
                    "Música, voz e ilustraciones creadas con IA (Asuka es un personaje digital).\n"
                    + (f"🌐 Todas sus canciones gratis y sus videoclips: {nx.web_url()}\n" if hasattr(nx, "web_url") and nx.web_url() else "")
                    + "\nLetra:\n" + letra)
            r = nx.youtube.subir(grande, f"{vd.get('titulo')} · Asuka (videoclip con letra)"[:100], desc,
                                 ["Asuka", "música IA", "videoclip", "lyric video", vd.get("genero", "")], True)
            yt = f"https://www.youtube.com/watch?v={r.get('id')}" if r.get("id") else ""
        except Exception as ex:
            nx.log(f"videoclip dibujado: YouTube: {ex!r}"[:200])
    ind = _indice()
    ind.append({"titulo": vd.get("titulo"), "cancion": vd["cancion"], "fecha": time.strftime("%Y-%m-%d"),
                "web": str(web), "video": str(grande), "youtube": yt})
    INDICE.write_text(json.dumps(ind, ensure_ascii=False, indent=1), encoding="utf-8")
    vd["estado"], vd["youtube"] = "hecho", yt
    nx.e["videoclip_dibujo_semana"] = time.strftime("%G-%V")
    nx._guardar()
    try:
        nx._diario("material", f"Videoclip dibujado de «{vd.get('titulo')}»", ruta=str(grande))
    except Exception:
        pass
    if hasattr(nx, "actualizar_web"):
        try:
            nx._en_hilo("web", nx.actualizar_web)
        except Exception:
            pass
    return (f"Videoclip dibujado de «{vd.get('titulo')}» listo: la canción entera con {len(dibujos)} dibujos y la "
            f"letra en karaoke." + (f" En YouTube: {yt}" if yt else " (YouTube no estaba conectado: queda en la web).")
            + " Sale en la web esta noche.")


def _norm_esp(t: str) -> str:
    return unicodedata.normalize("NFKD", t.lower()).encode("ascii", "ignore").decode()


def en_hilo(nx, titulo: str = "", avisar: bool = False, prueba: bool = False) -> None:
    """Preparar (sincronizar la letra y escribir las escenas) lleva unos minutos: en su propio hilo."""
    import threading
    nx.e["videoclip_dibujo"] = {"estado": "preparando", "t_hilo": time.time()}
    nx._guardar()

    def h():
        try:
            r = lanzar(nx, titulo, prueba)
        except Exception as ex:
            r = f"No he podido preparar el videoclip dibujado: {str(ex)[:160]}"
            nx.e["videoclip_dibujo"] = {"estado": "fallido"}
            nx._guardar()
        nx.log("nexus: " + r)
        if avisar:
            nx.avisar("Asuka: " + r)
    threading.Thread(target=h, daemon=True, name="videoclip-dibujado").start()


def rutina(nx) -> None:
    """Martes de 11 a 18 h, una vez por semana, si Kaggle está libre. Vigila el lote lanzado y lo recoge."""
    try:
        import nexus_kaggle
        import nexus_lora
        if not nexus_kaggle.disponible() or not nx.e.get("videoclip_dibujo_auto", True):
            return
        import threading
        vd = nx.e.get("videoclip_dibujo") or {}
        if vd.get("estado") in ("preparando", "montando") and time.time() - vd.get("t_hilo", 0) < 2 * 3600:
            return                                       # ya está en marcha en su hilo
        if vd.get("estado") == "lanzado":
            if time.time() - vd.get("t", 0) < 15 * 60:
                return
            st = nexus_lora.estado(nexus_lora.SLUG_FOTOS)
            if st in ("running", "queued") and time.time() - vd.get("t", 0) < 3 * 3600:
                return
            vd["estado"], vd["t_hilo"] = "montando", time.time()   # el montaje tarda: fuera del bucle principal
            nx._guardar()
            threading.Thread(target=lambda: nx.avisar("Asuka: " + recoger(nx, st)), daemon=True,
                             name="videoclip-dibujado").start()
            return
        ocupado = any((nx.e.get(k) or {}).get("estado") in ("lanzado", "running", "queued")
                      for k in ("kaggle", "canciones_kaggle", "fotos_kaggle", "asmr", "videoclip"))
        semana = time.strftime("%G-%V")
        if (time.strftime("%a") == "Tue" and 11 <= int(time.strftime("%H")) < 18 and not ocupado
                and nx.e.get("videoclip_dibujo_semana") != semana
                and time.time() - nx.e.get("videoclip_dibujo_intento", 0) > 3 * 3600):
            nx.e["videoclip_dibujo_intento"] = time.time()
            en_hilo(nx)
    except Exception as ex:
        nx.log(f"nexus: videoclip dibujado: {ex!r}"[:300])
