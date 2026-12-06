"""Vídeos de Asuka que conservan SU cara, gratis en la T4 de Kaggle (Wan2GP):

  · Lynx 14B (control de identidad sobre Wan 2.1) y Stand-In 14B, los dos sobre la base FusioniX
    (8 pasos, sin CFG) para que cada clip de 5 s tarde minutos y no horas.
  · Son texto→vídeo con su cara: la escena la describe el prompt (época, sitio, ropa), la cara sale
    de un primer plano suyo recortado aquí mismo.

    lanzar(fotos, trabajos) · estado() · recoger()
    trabajos = [{"modelo": "lynx"|"standin", "foto": índice, "prompt": "…", "nombre": "…"}]
"""
from __future__ import annotations

import base64
import json
import re
import shutil
import time
from pathlib import Path

from nexus_kaggle import ErrorKaggle, KAGGLE, _kaggle, usuario

SLUG = "asuka-identidad"
TRABAJO = Path.home() / "jarvis/nexus/kaggle/identidad"

COMUNES = {"resolution": "480x832", "video_length": 81, "num_inference_steps": 8, "guidance_scale": 1,
           "flow_shift": 5, "seed": 42}
FT = {
    "lynx": {"model": {"name": "Lynx FusioniX 14B", "architecture": "lynx", "modules": ["lynx"],
                       "preload_URLs": "lynx", "URLs": "t2v_fusionix", "auto_quantize": True,
                       "description": "Lynx (identidad) sobre Wan 2.1 T2V FusioniX, 8 pasos"},
             "video_prompt_type": "I", "denoising_strength": 0.8, "remove_background_images_ref": 0, **COMUNES},
    "standin": {"model": {"name": "Standin FusioniX 14B", "architecture": "standin", "modules": ["standin"],
                          "URLs": "t2v_fusionix", "auto_quantize": True,
                          "description": "Stand-In (identidad) sobre Wan 2.1 T2V FusioniX, 8 pasos"},
                "video_prompt_type": "I", "remove_background_images_ref": 1, **COMUNES},
}

NEG = ("blurry, distorted face, deformed face, different person, asymmetric eyes, deformed hands, extra fingers, "
       "extra limbs, extra people, text, watermark, logo, low quality, flicker, cartoon, anime, 3d render")

SCRIPT = r'''
import base64, glob, json, os, shutil, subprocess, time
T = json.loads(__T__); FT = json.loads(__FT__)
SALIDA = "/kaggle/working/asuka_identidad"; os.makedirs(SALIDA, exist_ok=True)
BASE = "/kaggle/temp"; os.makedirs(BASE, exist_ok=True)
os.environ["HF_HOME"] = f"{BASE}/hf"; os.environ["MPLBACKEND"] = "Agg"
inf = {"inicio": time.strftime("%H:%M:%S"), "caras": [], "clips": [], "errores": [], "tiempos": {}}
def sh(c, timeout=None):
    print("$", c, flush=True); return subprocess.run(c, shell=True, timeout=timeout).returncode
def guarda(): json.dump(inf, open(f"{SALIDA}/informe.json", "w"), indent=1)
def wgp(nombre, a, minutos):
    conf = f"{BASE}/{nombre}.json"; json.dump(a, open(conf, "w"))
    out = f"{BASE}/out_{nombre}"; os.makedirs(out, exist_ok=True)
    t0 = time.time()
    try:
        cod = sh(f"cd {W} && python wgp.py --process {conf} --output-dir {out} --profile 5 > {BASE}/{nombre}.log 2>&1", timeout=minutos*60)
    except subprocess.TimeoutExpired:
        cod = "tiempo"
    inf["tiempos"][nombre] = round((time.time() - t0) / 60, 1)
    hechos = sorted([p for p in glob.glob(f"{out}/**/*.mp4", recursive=True)], key=os.path.getmtime)
    if not hechos:
        inf["errores"].append({"nombre": nombre, "codigo": str(cod), "log": open(f"{BASE}/{nombre}.log", errors="ignore").read()[-900:]})
    return hechos[-1] if hechos else None
sh("apt-get -qq update >/dev/null 2>&1; apt-get -qq install -y ffmpeg libglib2.0-0 libgl1 >/dev/null 2>&1")
W = f"{BASE}/Wan2GP"
sh(f"git clone -q --depth 1 https://github.com/deepbeepmeep/Wan2GP {W}")
sh(f"pip freeze | grep -iE '^(torch|torchvision|torchaudio)==' > {BASE}/fijos.txt")
if sh(f"cd {W} && pip install -q -r requirements.txt -c {BASE}/fijos.txt"):
    sh(f"cd {W} && grep -viE '^(torch|torchvision|torchaudio)([<>=~ ]|$)' requirements.txt > {BASE}/req.txt && pip install -q -r {BASE}/req.txt")
for f in glob.glob(f"{W}/**/interact_tools.py", recursive=True):
    s = open(f).read().replace("TkAgg", "Agg"); open(f, "w").write(s)
os.makedirs(f"{W}/finetunes", exist_ok=True)
for k, v in FT.items():
    json.dump(v, open(f"{W}/finetunes/{k}_fusionix.json", "w"), indent=1)
inf["modelos_wgp"] = sorted(os.path.basename(p)[:-5] for p in glob.glob(f"{W}/defaults/*.json")
                            if any(x in p for x in ("lynx", "standin", "phantom")))
caras = []
for i, b64 in enumerate(T["caras"]):
    c = f"{SALIDA}/cara{i}.jpg"; open(c, "wb").write(base64.b64decode(b64)); caras.append(c)
    inf["caras"].append(os.path.basename(c))
guarda()
for t in T["trabajos"]:
    a = dict(FT[t["modelo"]]); a.pop("model", None)
    a.update({"model_type": f"{t['modelo']}_fusionix", "prompt": t["prompt"], "negative_prompt": T["neg"],
              "image_refs": [caras[t["foto"]]]})
    r = wgp(t["nombre"], a, int(T.get("minutos", 50)))
    if r:
        shutil.copy(r, f"{SALIDA}/{t['nombre']}.mp4"); inf["clips"].append(t["nombre"] + ".mp4")
    guarda()
inf["fin"] = time.strftime("%H:%M:%S"); guarda(); print(json.dumps(inf)[:2500])
'''


def cara(ruta: Path, lado: int = 640) -> str:
    """Primer plano de su cara (lo que piden Lynx y Stand-In), justo con pelo y gafas y sin manos ni objetos (Lynx copia
    lo que sale en el recorte: con la mano en la barbilla, el vídeo sale con la mano en la barbilla), en base64."""
    import io
    import cv2
    import numpy as np
    from PIL import Image, ImageOps
    im = ImageOps.exif_transpose(Image.open(ruta)).convert("RGB")
    a = np.array(im)
    W, H = im.size
    det = []
    yunet = Path.home() / "jarvis/modelos/yunet.onnx"      # detector de caras de OpenCV Zoo (YuNet, 230 KB)
    if yunet.exists():
        try:
            d = cv2.FaceDetectorYN.create(str(yunet), "", (W, H), 0.7, 0.3, 20)
            _, caras = d.detect(np.ascontiguousarray(a[:, :, ::-1]))
            det = sorted([c[:4].astype(int) for c in (caras if caras is not None else []) if c[2] > 0.06 * W],
                         key=lambda r: -r[2] * r[3])
        except Exception:
            det = []
    if len(det):
        x, y, w, h = det[0]
        caja = (max(0, int(x - 0.6 * w)), max(0, int(y - 0.6 * h)), min(W, int(x + 1.6 * w)), min(H, int(y + 1.5 * h)))
    else:                                     # sin detector fiable: la parte de arriba (Lynx busca la cara él mismo)
        caja = (W // 8, 0, 7 * W // 8, int(H * 0.55))
    c = im.crop(caja)
    # Lynx busca la cara con insightface y falla si la cara llena el recorte (pasó el 14/11 con un primer plano):
    # se deja margen alrededor con el borde de la propia foto difuminado, para que la cara ocupe ~42 % del ancho.
    from PIL import ImageFilter
    if len(det):
        f = (det[0][2] / max(1, c.width)) / 0.42
        if f > 1.05:
            nw, nh = int(c.width * f), int(c.height * f)
            fondo = c.resize((nw, nh), Image.BICUBIC).filter(ImageFilter.GaussianBlur(18))
            fondo.paste(c, ((nw - c.width) // 2, (nh - c.height) // 2))
            c = fondo
    c.thumbnail((lado, lado), Image.LANCZOS)
    b = io.BytesIO()
    c.save(b, "JPEG", quality=94)
    return base64.b64encode(b.getvalue()).decode()


def lanzar(fotos: list[Path], trabajos: list[dict], minutos: int = 50) -> str:
    u = usuario()
    if not u or not KAGGLE.exists():
        raise ErrorKaggle("falta la llave de Kaggle")
    d = TRABAJO / "cuaderno"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    t = {"caras": [cara(Path(f)) for f in fotos], "trabajos": trabajos, "neg": NEG, "minutos": minutos}
    (d / "asuka_identidad.py").write_text(SCRIPT.replace("__T__", repr(json.dumps(t)))
                                          .replace("__FT__", repr(json.dumps(FT))), encoding="utf-8")
    (d / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{u}/{SLUG}", "title": SLUG, "code_file": "asuka_identidad.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4", "dataset_sources": [], "competition_sources": [], "kernel_sources": []}),
        encoding="utf-8")
    return _kaggle("kernels", "push", "-p", str(d), "--accelerator", "NvidiaTeslaT4", timeout=600)


def estado() -> str:
    s = _kaggle("kernels", "status", f"{usuario()}/{SLUG}", timeout=60)
    m = re.search(r'status "?([A-Za-z_.]+)"?', s)
    return (m.group(1) if m else s).split(".")[-1].lower()


def recoger() -> tuple[Path, dict]:
    d = TRABAJO / f"salida-{time.strftime('%Y%m%d-%H%M')}"
    d.mkdir(parents=True, exist_ok=True)
    _kaggle("kernels", "output", f"{usuario()}/{SLUG}", "-p", str(d), timeout=1800)
    inf = {}
    for f in d.rglob("informe.json"):
        try:
            inf = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            pass
    sub = next((f.parent for f in d.rglob("informe.json")), d)
    return sub, inf
