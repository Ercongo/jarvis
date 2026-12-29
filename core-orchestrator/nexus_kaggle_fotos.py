"""Fotos de Asuka gratis en la GPU T4 de Kaggle con Wan2GP y Krea 2 Turbo Identity Edit v2 (cuaderno «asuka-fotos»).

Probado el 10/11/2026: 4-7 minutos por foto en la T4 y la cara, el pelo y las gafas se mantienen mucho mejor que con
Flux 2 Klein. Krea 2 tiende a conservar objetos de la foto de base (una taza, por ejemplo): en el prompt se pide
cambiar el fondo y los objetos por completo. Usa la misma llave que nexus_kaggle.

    lanzar([{"nombre", "foto": Path, "prompt"}]) · estado() · recoger() → ([fotos], informe)
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from nexus_kaggle import ErrorKaggle, KAGGLE, TOPE_CUADERNO, _foto_ligera, _kaggle, usuario


def _ref_cara(ruta: Path) -> Path:
    """Recorte de la cabeza y el pelo para la referencia de Krea: así no arrastra a la foto nueva la taza, el micro o
    las manos de la foto de base (pasó el 10/11/2026: mano de más en el micro, taza cantando rock). Sin OpenCV o sin
    cara detectada, la foto entera."""
    try:
        import cv2
        img = cv2.imread(str(ruta))
        H, W = img.shape[:2]
        caras = []
        yunet = Path.home() / "jarvis/modelos/yunet.onnx"   # 27/11/2026: OpenCV 5 ya no trae los Haar (cv2.data) y
        if yunet.exists():                                   # el recorte fallaba en silencio: Krea recibía la foto
            det = cv2.FaceDetectorYN.create(str(yunet), "", (W, H), 0.7, 0.3, 20)   # entera, con sus tazas y mandos
            _, cc = det.detect(img)
            caras = [c[:4].astype(int) for c in (cc if cc is not None else []) if c[2] > 0.05 * W]
        if not caras and hasattr(cv2, "data"):
            gris = cv2.equalizeHist(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY))
            for modelo, vecinos in (("haarcascade_frontalface_alt2.xml", 4), ("haarcascade_frontalface_default.xml", 6)):
                det = cv2.CascadeClassifier(cv2.data.haarcascades + modelo)
                caras = list(det.detectMultiScale(gris, scaleFactor=1.05, minNeighbors=vecinos,
                                                  minSize=(max(60, min(gris.shape) // 10),) * 2))
                if len(caras):
                    break
        if len(caras) == 0:
            return ruta
        x, y, w, h = max(caras, key=lambda c: c[2] * c[3])
        x0, x1 = max(0, int(x - 1.3 * w)), min(W, int(x + 2.3 * w))     # ancho: que se vea su melena roja
        y0, y1 = max(0, int(y - 1.0 * h)), min(H, int(y + 2.0 * h))      # (con el recorte justo Krea la hacía castaña)
        rec = img[y0:y1, x0:x1]
        lado = min(rec.shape[:2])
        if lado < 512:                                                     # Krea pide algo de detalle en la cara
            f = 512 / lado
            rec = cv2.resize(rec, None, fx=f, fy=f, interpolation=cv2.INTER_LANCZOS4)
        TRABAJO.mkdir(parents=True, exist_ok=True)
        dest = TRABAJO / f"cara_{ruta.stem}.jpg"
        cv2.imwrite(str(dest), rec, [cv2.IMWRITE_JPEG_QUALITY, 95])
        return dest
    except Exception:
        return ruta

SLUG = "asuka-fotos"
TRABAJO = Path.home() / "jarvis/nexus/kaggle/fotos"
MODELO = "krea2_turbo_identity_edit_v2"

SCRIPT = r'''
import base64, glob, json, os, shutil, subprocess, time
TRABAJOS = __TRABAJOS__
SALIDA = "/kaggle/working/asuka_fotos"; os.makedirs(SALIDA, exist_ok=True)
BASE = "/kaggle/temp"; os.makedirs(BASE, exist_ok=True)
os.environ["HF_HOME"] = f"{BASE}/hf"; os.environ["MPLBACKEND"] = "Agg"
inf = {"inicio": time.strftime("%H:%M:%S"), "fotos": [], "errores": []}
def sh(c, timeout=None):
    print("$", c, flush=True); return subprocess.run(c, shell=True, timeout=timeout).returncode
def guarda(): json.dump(inf, open(f"{SALIDA}/informe.json", "w"), indent=1)
sh("apt-get -qq update >/dev/null 2>&1; apt-get -qq install -y ffmpeg libglib2.0-0 libgl1 >/dev/null 2>&1")
W = f"{BASE}/Wan2GP"
if not os.path.isdir(W):
    sh(f"git clone -q --depth 1 https://github.com/deepbeepmeep/Wan2GP {W}")
sh(f"pip freeze | grep -iE '^(torch|torchvision|torchaudio)==' > {BASE}/fijos.txt")
if sh(f"cd {W} && pip install -q -r requirements.txt -c {BASE}/fijos.txt"):
    sh(f"cd {W} && grep -viE '^(torch|torchvision|torchaudio)([<>=~ ]|$)' requirements.txt > {BASE}/req.txt && pip install -q -r {BASE}/req.txt")
for f in glob.glob(f"{W}/**/interact_tools.py", recursive=True):
    s = open(f).read().replace("TkAgg", "Agg"); open(f, "w").write(s)
t_ini = time.time()
for t in TRABAJOS:
    if time.time() - t_ini > 2.6 * 3600:                  # ~2,6 h de Krea + ~35 min de pulido por noche
        break
    ref = f"{BASE}/{t['nombre']}_ref.jpg"; open(ref, "wb").write(base64.b64decode(t["foto"]))
    a = {"model_type": "__MODELO__", "prompt": t["prompt"], "image_refs": [ref], "video_prompt_type": "KI",
         "image_mode": 1, "resolution": "1024x1536", "batch_size": 1, "seed": -1,
         "num_inference_steps": 8, "guidance_scale": 0, "model_mode": 0}
    conf = f"{BASE}/{t['nombre']}.json"; json.dump(a, open(conf, "w"))
    out = f"{BASE}/out_{t['nombre']}"; os.makedirs(out, exist_ok=True)
    t0 = time.time()
    try:
        cod = sh(f"cd {W} && python wgp.py --process {conf} --output-dir {out} --profile 5 > {BASE}/{t['nombre']}.log 2>&1", timeout=40*60)
    except subprocess.TimeoutExpired:
        cod = "tiempo"
    imgs = sorted([p for p in glob.glob(f"{out}/**/*", recursive=True) if p.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))], key=os.path.getmtime)
    if imgs:
        shutil.copy(imgs[-1], f"{SALIDA}/{t['nombre']}{os.path.splitext(imgs[-1])[1]}")
        inf["fotos"].append({"nombre": t["nombre"], "segundos": round(time.time() - t0)})
    else:
        inf["errores"].append({"nombre": t["nombre"], "codigo": str(cod), "log": open(f"{BASE}/{t['nombre']}.log", errors="ignore").read()[-800:]})
    guarda()
    if len(inf["errores"]) >= 2 and not inf["fotos"]:
        break
# 29/11/2026, pulido de piel: Krea 2 Turbo deja la piel «de plástico» (es lo que más rechaza el control). Una pasada
# suave de Z-Image Turbo (Tongyi, Apache-2.0) en imagen a imagen, con fuerza ~0,22, mantiene cara, pose y encuadre
# y le pone textura de foto real. Va aparte (pulidas/): si algo falla, en casa se usa la original.
fotos = [f for f in sorted(glob.glob(f"{SALIDA}/*")) if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp"))]
if fotos and time.time() - t_ini < 3.0 * 3600:
    try:
        t1 = time.time()
        # 29/12/2026: «cannot import name 'HybridCache'»: el peft/transformers de Kaggle no casaban. Se instala todo a
        # la última (peft nuevo ya no pide HybridCache) y, si aun así no importa, una combinación fija que sí la tiene.
        sh("pip install -q -U 'diffusers>=0.36' accelerate peft transformers 2>&1 | tail -2")
        import torch
        from PIL import Image
        import importlib, sys as _sys
        try:
            from diffusers import ZImageImg2ImgPipeline
        except Exception as e1:
            print("pulido: combinación fija por", repr(e1)[:200], flush=True)
            sh("pip install -q 'transformers==4.56.2' 'peft==0.17.1' 2>&1 | tail -2")
            for m in [k for k in list(_sys.modules) if k.split(".")[0] in ("diffusers", "transformers", "peft")]:
                del _sys.modules[m]
            importlib.invalidate_caches()
            from diffusers import ZImageImg2ImgPipeline
        pipe = ZImageImg2ImgPipeline.from_pretrained("Tongyi-MAI/Z-Image-Turbo", torch_dtype=torch.bfloat16,
                                                     cache_dir=f"{BASE}/hf")
        pipe.enable_model_cpu_offload()
        os.makedirs(f"{SALIDA}/pulidas", exist_ok=True)
        inf["pulido"] = {"carga_s": round(time.time() - t1), "hechas": [], "errores": []}
        por = {t["nombre"]: t for t in TRABAJOS}
        for f in fotos:
            if time.time() - t_ini > 3.4 * 3600:
                break
            nombre = os.path.splitext(os.path.basename(f))[0]
            try:
                t2 = time.time()
                im = Image.open(f).convert("RGB")
                w, h = im.size; k = 1024 / max(w, h)
                im2 = im.resize((int(w * k) // 16 * 16, int(h * k) // 16 * 16), Image.LANCZOS)
                escena = (por.get(nombre, {}).get("prompt") or "").split(".")[0][:300]
                p = ("Realistic smartphone photograph of a young woman with long red hair and thin glasses. " + escena +
                     ". Natural skin texture with visible pores and fine details, real hair strands, natural light, "
                     "true-to-life colors.")
                out = pipe(p, image=im2, strength=0.22, num_inference_steps=16, guidance_scale=0.0,
                           generator=torch.Generator("cpu").manual_seed(7)).images[0]
                import numpy as np
                a = np.asarray(out, dtype=np.float32)
                if not np.isfinite(a).all() or a.std() < 8:
                    raise ValueError("salida negra o vacía")
                out.resize(im.size, Image.LANCZOS).save(f"{SALIDA}/pulidas/{nombre}.png")
                inf["pulido"]["hechas"].append({"nombre": nombre, "s": round(time.time() - t2)})
            except Exception as ex:
                inf["pulido"]["errores"].append({"nombre": nombre, "error": repr(ex)[:300]})
                if len(inf["pulido"]["errores"]) >= 2 and not inf["pulido"]["hechas"]:
                    break
            guarda()
    except Exception as ex:
        inf["pulido_error"] = repr(ex)[:500]
inf["fin"] = time.strftime("%H:%M:%S"); guarda(); print(json.dumps(inf)[:2000])
'''


def lanzar(trabajos: list[dict]) -> str:
    u = usuario()
    if not u or not KAGGLE.exists():
        raise ErrorKaggle("falta la llave de Kaggle")
    d = TRABAJO / "cuaderno"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    caras = {t["nombre"]: _ref_cara(Path(t["foto"])) for t in trabajos}
    for alto, calidad in ((832, 3), (704, 5), (640, 7)):         # Kaggle da 400 si el cuaderno pasa de ~1 MB
        lote = [{"nombre": t["nombre"], "prompt": t["prompt"], "foto": _foto_ligera(caras[t["nombre"]], alto, calidad)}
                for t in trabajos]
        if len(json.dumps(lote)) < TOPE_CUADERNO:
            break
    while len(lote) > 1 and len(json.dumps(lote)) >= TOPE_CUADERNO:
        lote.pop()
    (d / "asuka_fotos.py").write_text(SCRIPT.replace("__TRABAJOS__", json.dumps(lote)).replace("__MODELO__", MODELO),
                                      encoding="utf-8")
    (d / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{u}/{SLUG}", "title": SLUG, "code_file": "asuka_fotos.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4", "dataset_sources": [], "competition_sources": [], "kernel_sources": []}),
        encoding="utf-8")
    return _kaggle("kernels", "push", "-p", str(d), "--accelerator", "NvidiaTeslaT4", timeout=600)


def estado() -> str:
    s = _kaggle("kernels", "status", f"{usuario()}/{SLUG}", timeout=60)
    m = re.search(r'status "?([A-Za-z_.]+)"?', s)
    return (m.group(1) if m else s).split(".")[-1].lower()


def recoger() -> tuple[list[Path], dict]:
    d = TRABAJO / f"salida-{time.strftime('%Y%m%d-%H%M')}"
    d.mkdir(parents=True, exist_ok=True)
    _kaggle("kernels", "output", f"{usuario()}/{SLUG}", "-p", str(d), timeout=1800)
    inf = {}
    for f in d.rglob("informe.json"):
        try:
            inf = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            pass
    fotos = sorted(p for p in d.rglob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp"))
    return fotos, inf
