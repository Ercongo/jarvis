"""Videoclips de las canciones de Asuka, gratis en la T4 de Kaggle, todo en una sola instalación de Wan2GP:

  1. Fotos con el look del género (Krea 2 Turbo Identity Edit v2: su misma cara; vikinga, rapera, roquera…).
  2. Un plano cantando el estribillo con los labios al ritmo (InfiniteTalk 14B + FusionX, ~35 min por 4,5 s).
  3. Planos en movimiento de esas fotos (Wan 2.2 TI2V 5B FastWan, ~3 min cada uno).

El montaje (cortes al ritmo, letra en pantalla) se hace luego en el portátil. Probado por partes el 10-13/11/2026.

    lanzar(fotos_ref, prompts_look, audio_canta, prompt_canta, prompts_mov) · estado() · recoger()
"""
from __future__ import annotations

import base64
import json
import re
import shutil
import time
from pathlib import Path

from nexus_kaggle import ErrorKaggle, KAGGLE, _foto_ligera, _kaggle, usuario

SLUG = "asuka-videoclip"
TRABAJO = Path.home() / "jarvis/nexus/kaggle/videoclip"

FT_CANTA = {"model": {"name": "InfiniteTalk FusionX rapido", "architecture": "infinitetalk",
                      "description": "InfiniteTalk 14B con FusionX: Asuka cantando",
                      "modules": [["https://huggingface.co/DeepBeepMeep/Wan2.1/resolve/main/wan2.1_infinitetalk_single_14B_mbf16.safetensors",
                                   "https://huggingface.co/DeepBeepMeep/Wan2.1/resolve/main/wan2.1_infinitetalk_single_14B_quanto_mbf16_int8.safetensors",
                                   "https://huggingface.co/DeepBeepMeep/Wan2.1/resolve/main/wan2.1_infinitetalk_single_14B_quanto_mfp16_int8.safetensors"]],
                      "one_speaker_only": True, "URLs": "i2v",
                      "loras": ["https://huggingface.co/DeepBeepMeep/Wan2.1/resolve/main/loras_accelerators/Wan2.1_I2V_14B_FusionX_LoRA.safetensors"],
                      "loras_multipliers": [1]},
            "guidance_scale": 1, "audio_guidance_scale": 1, "flow_shift": 2, "num_inference_steps": 8}

SCRIPT = r'''
import base64, glob, json, os, shutil, subprocess, time
T = json.loads(__T__); FT = json.loads(__FT__)
SALIDA = "/kaggle/working/asuka_videoclip"; os.makedirs(SALIDA, exist_ok=True)
BASE = "/kaggle/temp"; os.makedirs(BASE, exist_ok=True)
os.environ["HF_HOME"] = f"{BASE}/hf"; os.environ["MPLBACKEND"] = "Agg"
inf = {"inicio": time.strftime("%H:%M:%S"), "fotos": [], "canta": None, "clips": [], "errores": []}
def sh(c, timeout=None):
    print("$", c, flush=True); return subprocess.run(c, shell=True, timeout=timeout).returncode
def guarda(): json.dump(inf, open(f"{SALIDA}/informe.json", "w"), indent=1)
def wgp(nombre, a, minutos):
    conf = f"{BASE}/{nombre}.json"; json.dump(a, open(conf, "w"))
    out = f"{BASE}/out_{nombre}"; os.makedirs(out, exist_ok=True)
    try:
        cod = sh(f"cd {W} && python wgp.py --process {conf} --output-dir {out} --profile 5 > {BASE}/{nombre}.log 2>&1", timeout=minutos*60)
    except subprocess.TimeoutExpired:
        cod = "tiempo"
    hechos = sorted([p for p in glob.glob(f"{out}/**/*", recursive=True) if p.lower().endswith((".mp4", ".png", ".jpg", ".webp"))], key=os.path.getmtime)
    if not hechos:
        inf["errores"].append({"nombre": nombre, "codigo": str(cod), "log": open(f"{BASE}/{nombre}.log", errors="ignore").read()[-700:]})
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
json.dump(FT, open(f"{W}/finetunes/infinitetalk_rapido.json", "w"))
# 1) fotos con el look del género (misma cara)
fotos = []
for i, (ref64, pr) in enumerate(zip(T["refs"], T["looks"])):
    ref = f"{BASE}/ref{i}.jpg"; open(ref, "wb").write(base64.b64decode(ref64))
    r = wgp(f"look{i}", {"model_type": "krea2_turbo_identity_edit_v2", "prompt": pr, "image_refs": [ref],
                         "video_prompt_type": "KI", "image_mode": 1, "resolution": "1024x1536", "batch_size": 1,
                         "seed": -1, "num_inference_steps": 8, "guidance_scale": 0, "model_mode": 0}, 30)
    if r:
        dest = f"{SALIDA}/look{i}{os.path.splitext(r)[1]}"; shutil.copy(r, dest); fotos.append(dest)
        inf["fotos"].append(os.path.basename(dest))
    guarda()
if not fotos:
    inf["fin"] = time.strftime("%H:%M:%S"); guarda(); raise SystemExit(0)
# 2) el plano cantando (labios al ritmo del estribillo)
aud = f"{BASE}/estribillo.wav"; open(aud, "wb").write(base64.b64decode(T["audio"]))
r = wgp("canta", {"model_type": "infinitetalk_rapido", "prompt": T["prompt_canta"], "image_start": [fotos[0]],
                  "image_prompt_type": "S", "video_prompt_type": "", "audio_guide": aud, "audio_prompt_type": "A",
                  "resolution": "480x832", "video_length": int(T.get("frames_canta", 113)), "num_inference_steps": 8,
                  "guidance_scale": 1, "audio_guidance_scale": 1, "flow_shift": 2, "sliding_window_size": 81,
                  "sliding_window_overlap": 9, "seed": -1}, 75)
if r:
    shutil.copy(r, f"{SALIDA}/canta.mp4"); inf["canta"] = "canta.mp4"
guarda()
# 3) planos en movimiento de cada foto
NEG = "blurry, distorted face, deformed hands, extra fingers, extra limbs, extra people, text, watermark, low quality, flicker"
for i, f in enumerate(fotos):
    for j, pr in enumerate(T["movs"][i % len(T["movs"])][:2]):
        r = wgp(f"mov{i}_{j}", {"model_type": "ti2v_2_2_fastwan", "prompt": pr, "negative_prompt": NEG,
                                "resolution": "480x832", "video_length": 121, "num_inference_steps": 3,
                                "guidance_scale": 1, "flow_shift": 3, "seed": -1, "image_prompt_type": "S",
                                "image_start": f}, 25)
        if r:
            shutil.copy(r, f"{SALIDA}/mov{i}_{j}.mp4"); inf["clips"].append(f"mov{i}_{j}.mp4")
        guarda()
inf["fin"] = time.strftime("%H:%M:%S"); guarda(); print(json.dumps(inf)[:1500])
'''


def lanzar(refs: list[Path], looks: list[str], audio: Path, prompt_canta: str, movs: list[list[str]],
           frames_canta: int = 113) -> str:
    u = usuario()
    if not u or not KAGGLE.exists():
        raise ErrorKaggle("falta la llave de Kaggle")
    d = TRABAJO / "cuaderno"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    t = {"refs": [_foto_ligera(Path(r)) for r in refs], "looks": looks, "prompt_canta": prompt_canta,
         "audio": base64.b64encode(Path(audio).read_bytes()).decode(), "movs": movs, "frames_canta": frames_canta}
    (d / "asuka_videoclip.py").write_text(SCRIPT.replace("__T__", repr(json.dumps(t)))
                                          .replace("__FT__", repr(json.dumps(FT_CANTA))), encoding="utf-8")
    (d / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{u}/{SLUG}", "title": SLUG, "code_file": "asuka_videoclip.py", "language": "python",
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
