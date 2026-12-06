"""Control de calidad de los planos de vídeo de Asuka, antes de montarlos (Dani, 15/11/2026).

Fallos que vio Dani en los vídeos generados por IA: tazas que flotan o se convierten en móviles, objetos que aparecen y
desaparecen, y una cara que deja de ser la suya. Aquí se miran 10 fotogramas de cada plano, en el propio portátil y
gratis (modelos de OpenCV Zoo, licencia Apache/MIT):

  · YOLOX-S: objetos de mano (taza, vaso, botella, móvil, libro…). Si uno sale en unos fotogramas y no en otros, o una
    taza «pasa» a móvil, el plano se tira. También si aparece otra persona grande.
  · YuNet + SFace: su cara en cada fotograma comparada con sus fotos de referencia (parecido coseno; SFace considera
    misma persona a partir de 0,363).

    revisar(video, refs) -> {"ok": bool, "motivos": [...], "parecido": 0.xx, "fotogramas": n}
"""
from __future__ import annotations

import subprocess
from pathlib import Path

import numpy as np

MODELOS = Path.home() / "jarvis/modelos"
COCO_MANO = {39: "botella", 40: "copa", 41: "taza", 45: "cuenco", 63: "portátil", 65: "mando", 67: "móvil",
             73: "libro", 76: "tijeras", 26: "bolso", 25: "paraguas"}
UMBRAL_CARA = 0.363                     # SFace, coseno: misma persona
_cache: dict = {}


def _yolox():
    import cv2
    if "yolox" not in _cache:
        net = cv2.dnn.readNet(str(MODELOS / "yolox.onnx"))
        grids, strides = [], []
        for s in (8, 16, 32):
            n = 640 // s
            xv, yv = np.meshgrid(np.arange(n), np.arange(n))
            g = np.stack((xv, yv), 2).reshape(1, -1, 2)
            grids.append(g)
            strides.append(np.full((*g.shape[:2], 1), s))
        _cache["yolox"] = (net, np.concatenate(grids, 1), np.concatenate(strides, 1))
    return _cache["yolox"]


def objetos(img_bgr: np.ndarray, umbral: float = 0.45) -> list[tuple[int, float, float]]:
    """[(clase COCO, confianza, área relativa)] en una imagen BGR."""
    import cv2
    net, grids, strides = _yolox()
    h, w = img_bgr.shape[:2]
    r = min(640 / h, 640 / w)
    caja = np.full((640, 640, 3), 114, dtype=np.uint8)
    caja[: int(h * r), : int(w * r)] = cv2.resize(img_bgr, (int(w * r), int(h * r)))
    net.setInput(np.transpose(caja.astype(np.float32), (2, 0, 1))[np.newaxis])
    d = net.forward(net.getUnconnectedOutLayersNames())[0][0]
    d[:, :2] = (d[:, :2] + grids) * strides
    d[:, 2:4] = np.exp(d[:, 2:4]) * strides
    pts = d[:, 4:5] * d[:, 5:]
    clase, conf = np.argmax(pts, 1), np.max(pts, 1)
    xywh = np.stack([d[:, 0] - d[:, 2] / 2, d[:, 1] - d[:, 3] / 2, d[:, 2], d[:, 3]], 1)
    keep = cv2.dnn.NMSBoxesBatched(xywh.tolist(), conf.tolist(), clase.tolist(), umbral, 0.5)
    out = []
    for i in np.array(keep).flatten():
        out.append((int(clase[i]), float(conf[i]), float(xywh[i, 2] * xywh[i, 3] / (r * r) / (w * h))))
    return out


def _caras():
    import cv2
    if "caras" not in _cache:
        _cache["caras"] = (cv2.FaceDetectorYN.create(str(MODELOS / "yunet.onnx"), "", (320, 320), 0.7, 0.3, 20),
                           cv2.FaceRecognizerSF.create(str(MODELOS / "sface.onnx"), ""))
    return _cache["caras"]


def huella_cara(img_bgr: np.ndarray):
    """La huella (SFace) de la cara más grande, o None."""
    det, rec = _caras()
    h, w = img_bgr.shape[:2]
    det.setInputSize((w, h))
    _, caras = det.detect(img_bgr)
    if caras is None or not len(caras):
        return None
    c = max(caras, key=lambda f: f[2] * f[3])
    if c[2] < 0.05 * w:
        return None
    return rec.feature(rec.alignCrop(img_bgr, c))


def huellas_refs(refs: list[Path]) -> list:
    import cv2
    out = []
    for r in refs:
        img = cv2.imread(str(r))
        if img is not None:
            f = huella_cara(img)
            if f is not None:
                out.append(f)
    return out


def fotogramas(video: Path, n: int = 10, hasta: float | None = None) -> list[np.ndarray]:
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(video)], capture_output=True, text=True).stdout or 0) or 5.0
    fin = min(dur, hasta or dur)
    out = []
    for i in range(n):
        t = 0.15 + i * (fin - 0.3) / max(1, n - 1)
        raw = subprocess.run(["ffmpeg", "-v", "error", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                              "-vf", "scale=640:-2", "-f", "image2pipe", "-vcodec", "png", "-"],
                             capture_output=True).stdout
        if raw:
            import cv2
            img = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_COLOR)
            if img is not None:
                out.append(img)
    return out


def revisar(video: Path, refs: list[Path] | None = None, hasta: float | None = None) -> dict:
    """Mira el plano (hasta `hasta` segundos) y dice si vale."""
    import cv2
    fr = fotogramas(video, 10, hasta)
    if len(fr) < 4:
        return {"ok": False, "motivos": ["no se puede leer el vídeo"], "parecido": 0.0, "fotogramas": len(fr)}
    motivos = []
    cuentas: dict[int, list[int]] = {c: [] for c in COCO_MANO}
    fuertes: dict[int, int] = {c: 0 for c in COCO_MANO}
    personas_grandes = 0
    for img in fr:
        ob = objetos(img, 0.35)
        for c in COCO_MANO:
            cuentas[c].append(sum(1 for k, conf, area in ob if k == c and area > 0.002))
            fuertes[c] += any(k == c and conf >= 0.6 and area > 0.002 for k, conf, area in ob)
        if sum(1 for c, conf, area in ob if c == 0 and conf >= 0.5 and area > 0.08) > 1:
            personas_grandes += 1
    for c, v in cuentas.items():
        moda = max(set(v), key=v.count)
        distintos = sum(1 for x in v if x != moda)
        if distintos >= 3 or (fuertes[c] and sum(1 for x in v if x == 0) >= 3):
            motivos.append(f"{COCO_MANO[c]} que aparece, desaparece o cambia")
    if fuertes.get(41) and fuertes.get(67):
        motivos.append("una taza y un móvil que se confunden")
    if personas_grandes >= 2:
        motivos.append("sale otra persona")
    parecido = 0.0
    hs = huellas_refs(refs or [])
    if hs:
        _, rec = _caras()
        sims, sin_cara = [], 0
        for img in fr:
            f = huella_cara(img)
            if f is None:
                sin_cara += 1
                continue
            sims.append(max(rec.match(f, h, cv2.FaceRecognizerSF_FR_COSINE) for h in hs))
        if sin_cara > len(fr) // 2:
            motivos.append("no se le ve la cara en la mayor parte del plano")
        if sims:
            parecido = float(np.median(sims))
            if parecido < UMBRAL_CARA:
                motivos.append(f"no se parece lo bastante a ella ({parecido:.2f})")
            elif min(sims) < 0.2:
                motivos.append("la cara cambia a mitad del plano")
    return {"ok": not motivos, "motivos": motivos, "parecido": round(parecido, 3), "fotogramas": len(fr)}


BEBIDAS = {39: "botella", 40: "copa", 41: "taza"}


def revisar_foto(ruta: Path) -> list[str]:
    """Fallos que se ven sin IA de visión (Dani, 16/11/2026): dos bebidas o más en la foto (taza en la mano y otra en
    la mesa, la IA las duplica), una taza y un móvil a la vez, u otra persona en primer plano."""
    import cv2
    img = cv2.imread(str(ruta))
    if img is None:
        return []
    ob = objetos(img, 0.4)
    motivos = []
    bebidas = [c for c, conf, area in ob if c in BEBIDAS and area > 0.0015]
    if len(bebidas) >= 2:
        motivos.append(f"hay {len(bebidas)} bebidas en la foto ({', '.join(BEBIDAS[c] for c in bebidas)})")
    if any(c == 0 and area > 0.08 for c, conf, area in ob) and sum(1 for c, conf, area in ob
                                                                if c == 0 and conf >= 0.5 and area > 0.08) > 1:
        motivos.append("sale otra persona en primer plano")
    # 29/11/2026: Krea a veces devuelve un collage de 2-3 recortes de ella, o la foto con un bloque blanco al lado.
    try:
        det, _ = _caras()
        h, w = img.shape[:2]
        det.setInputSize((w, h))
        _, caras = det.detect(img)
        grandes = [c for c in (caras if caras is not None else []) if c[2] > 0.07 * w and c[-1] > 0.8]
        if len(grandes) >= 2:
            motivos.append(f"collage o dos caras grandes ({len(grandes)}): no es una sola foto")
    except Exception:
        pass
    gris = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    h, w = gris.shape
    for banda in (gris[:, : w // 10], gris[:, -w // 10:], gris[: h // 12, :], gris[-h // 12:, :]):
        if banda.std() < 3.0 and (banda.mean() > 235 or banda.mean() < 12):
            motivos.append("tiene un bloque o un borde vacío (montaje)")
            break
    return motivos


def parecido_foto(ruta: Path, refs: list[Path]) -> float | None:
    """Parecido (coseno SFace) de la cara de la foto con la más parecida de sus fotos de referencia; None si no se le
    ve la cara. Sustituye a la comparación con la IA de visión: gratis, sin cupo y siempre igual de exigente."""
    import cv2
    img = cv2.imread(str(ruta))
    if img is None:
        return None
    f = huella_cara(img)
    hs = huellas_refs(refs)
    if f is None or not hs:
        return None
    _, rec = _caras()
    return float(max(rec.match(f, h, cv2.FaceRecognizerSF_FR_COSINE) for h in hs))


# ---------------------------------------------------------------- sonido y ritmo (2/12/2026, idea de CapCero)
# Medidas de CapCero (github.com/charliebusbus/capcero, herramientas/revisar.mjs) para vídeos cortos de redes:
#   volumen integrado -14 LUFS ±1,5 y pico ≤ -1 dB; el primer sonido entre 0,15 y 0,35 s (si tarda más, en el móvil
#   se pierde el arranque); un 12-13 % de silencio y casi ningún hueco > 0,4 s; voz a 2,7-3,8 palabras por segundo.
LUFS_OBJ, PICO_MAX = -14.0, -1.0


def medir_audio(video: Path) -> dict:
    """Volumen (LUFS integrado y pico real), silencio al empezar, % de silencio y huecos largos."""
    import json as _json
    import re as _re
    r = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vn", "-af",
                        "loudnorm=I=-14:TP=-1:LRA=11:print_format=json", "-f", "null", "-"],
                       capture_output=True, text=True, timeout=300).stderr
    m = _re.search(r"\{[^{}]*\"input_i\"[^{}]*\}", r, _re.S)
    if not m:
        return {"sin_audio": True}
    d = _json.loads(m.group(0))
    out = {"lufs": float(d["input_i"]), "pico": float(d["input_tp"]), "lra": float(d["input_lra"]),
           "umbral": float(d["input_thresh"]), "offset": float(d["target_offset"])}
    sd = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(video), "-vn", "-af",
                         f"silencedetect=noise={min(-38.0, out['lufs'] - 22):.0f}dB:d=0.18", "-f", "null", "-"],
                        capture_output=True, text=True, timeout=300).stderr
    dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                str(video)], capture_output=True, text=True).stdout or 0) or 1.0
    huecos = []
    for s_, e_ in _re.findall(r"silence_start: (-?[\d.]+)[\s\S]*?silence_end: ([\d.]+)", sd):
        huecos.append((max(0.0, float(s_)), float(e_)))
    fin_util = dur - 1.2                                   # el silencio del final no cuenta
    out["inicio_sonido"] = round(huecos[0][1], 2) if huecos and huecos[0][0] <= 0.05 else 0.0
    dentro = [(s_, min(e_, fin_util)) for s_, e_ in huecos if s_ < fin_util]
    out["pct_silencio"] = round(100 * sum(max(0.0, e_ - s_) for s_, e_ in dentro) / max(1.0, fin_util), 1)
    out["huecos_largos"] = sum(1 for s_, e_ in dentro if e_ - s_ > 0.4 and s_ > 0.05)
    out["dur"] = round(dur, 2)
    return out


def revisar_audio(video: Path, con_voz: bool = False) -> dict:
    """{"ok", "motivos", "medidas"}: lo que haría saltar la revisión de CapCero."""
    m = medir_audio(video)
    motivos = []
    if m.get("sin_audio"):
        return {"ok": True, "motivos": [], "medidas": m}
    if abs(m["lufs"] - LUFS_OBJ) > 1.5:
        motivos.append(f"volumen {m['lufs']:.1f} LUFS (las redes piden -14)")
    if m["pico"] > PICO_MAX:
        motivos.append(f"pico {m['pico']:.1f} dB (máx. -1: se satura al subirlo)")
    if m["inicio_sonido"] > 0.5:
        motivos.append(f"tarda {m['inicio_sonido']:.2f} s en sonar (el móvil se come el arranque)")
    if con_voz and m["huecos_largos"] > 2:
        motivos.append(f"{m['huecos_largos']} silencios de más de 0,4 s (se hace lento)")
    if con_voz and m["pct_silencio"] > 20:
        motivos.append(f"{m['pct_silencio']:.0f} % de silencio (lo bueno es 12-13 %)")
    return {"ok": not motivos, "motivos": motivos, "medidas": m}


def pulir_audio(video: Path, salida: Path | None = None) -> Path:
    """Deja el vídeo a -14 LUFS con pico ≤ -1,5 dB (loudnorm de 2 pasadas) y, si tarda más de 0,5 s en sonar, le
    recorta el principio. La imagen no se recodifica salvo que haya que recortar."""
    m = medir_audio(video)
    if m.get("sin_audio"):
        return video
    salida = salida or video.with_name(video.stem + "_ok" + video.suffix)
    corte = min(1.5, max(0.0, m["inicio_sonido"] - 0.2)) if m["inicio_sonido"] > 0.5 else 0.0  # nunca más de 1,5 s
    filtro = (f"loudnorm=I=-14:TP=-1.5:LRA=11:measured_I={m['lufs']}:measured_TP={m['pico']}:"
              f"measured_LRA={m['lra']}:measured_thresh={m['umbral']}:offset={m['offset']}:linear=true,"
              "aresample=48000")
    cmd = ["ffmpeg", "-v", "error", "-y"] + (["-ss", f"{corte:.2f}"] if corte else []) + ["-i", str(video)]
    cmd += ["-af", filtro, "-c:a", "aac", "-b:a", "192k"]
    cmd += (["-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p"] if corte
            else ["-c:v", "copy"])
    cmd += ["-movflags", "+faststart", str(salida)]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if r.returncode or not salida.exists() or salida.stat().st_size < 0.3 * video.stat().st_size:
        return video
    return salida


def ritmo_voz(video: Path) -> float | None:
    """Palabras por segundo de la voz (faster-whisper «base» en la CPU). Solo para vídeos narrados."""
    try:
        from faster_whisper import WhisperModel
    except Exception:
        return None
    if "whisper" not in _cache:
        _cache["whisper"] = WhisperModel("base", device="cpu", compute_type="int8", cpu_threads=2)
    segs, _ = _cache["whisper"].transcribe(str(video), language="es", word_timestamps=True)
    palabras = [w for s in segs for w in (s.words or [])]
    if len(palabras) < 4:
        return None
    habla = palabras[-1].end - palabras[0].start
    return round(len(palabras) / max(0.5, habla), 2)
