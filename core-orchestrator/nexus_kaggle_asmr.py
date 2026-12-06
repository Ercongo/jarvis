"""Vídeos ASMR de Asuka (sin hablar) en la GPU gratis de Kaggle: sonido con Stable Audio Open 1.0 y planos con Wan2GP
(Wan 2.2 TI2V 5B FastWan): unos de Asuka (desde sus fotos) y otros de objetos en primer plano (solo texto, sin manos).

Stable Audio Open va con la «Stability AI Community License» (uso comercial gratis por debajo de 1 M$/año). Sus pesos
están tras una aceptación en Hugging Face: se bajan UNA vez en el portátil (con la clave de HF de Athena) y se suben a
Kaggle como dataset privado («asuka-stable-audio»), así la clave nunca va dentro del cuaderno.

    preparar_modelo() · lanzar(tema, planos, sonido) · estado() · recoger() → (clips, wav, informe)
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from nexus_kaggle import ErrorKaggle, KAGGLE, _foto_ligera, _kaggle, usuario

SLUG = "asuka-asmr"
DATASET = "asuka-stable-audio"
TRABAJO = Path.home() / "jarvis/nexus/kaggle/asmr"


def modelo_listo() -> bool:
    try:
        return DATASET in _kaggle("datasets", "list", "--mine", "-s", DATASET, timeout=120)
    except Exception:
        return False


def preparar_modelo(log=print) -> str:
    """Baja Stable Audio Open (formato diffusers, sin los checkpoints originales) y lo sube a Kaggle como privado."""
    from huggingface_hub import snapshot_download
    from estudio import leer_claves
    tok = leer_claves().get("hf", "")
    d = TRABAJO / "modelo"
    snapshot_download("stabilityai/stable-audio-open-1.0", local_dir=str(d), token=tok or None,
                      ignore_patterns=["model.safetensors", "*.ckpt", "*.md", "*.png", "*.gif"])
    (d / "dataset-metadata.json").write_text(json.dumps({"title": DATASET, "id": f"{usuario()}/{DATASET}",
                                                         "licenses": [{"name": "other"}]}), encoding="utf-8")
    shutil.rmtree(d / ".cache", ignore_errors=True)
    log("nexus: subiendo Stable Audio Open a Kaggle (dataset privado)…")
    r = _kaggle("datasets", "create", "-p", str(d), "--dir-mode", "zip", timeout=7200)
    for _ in range(90):                              # Kaggle tarda en procesarlo: el cuaderno no lo ve hasta que está
        try:
            if "ready" in _kaggle("datasets", "status", f"{usuario()}/{DATASET}", timeout=60).lower():
                break
        except Exception:
            pass
        time.sleep(20)
    shutil.rmtree(d, ignore_errors=True)             # ya está en Kaggle: fuera la copia local (~4 GB)
    return r


SCRIPT = r'''
import base64, glob, json, os, shutil, subprocess, time
T = json.loads(__T__)
SALIDA = "/kaggle/working/asuka_asmr"; os.makedirs(SALIDA, exist_ok=True)
BASE = "/kaggle/temp"; os.makedirs(BASE, exist_ok=True)
os.environ["HF_HOME"] = f"{BASE}/hf"; os.environ["MPLBACKEND"] = "Agg"
inf = {"inicio": time.strftime("%H:%M:%S"), "clips": [], "errores": []}
def sh(c, timeout=None):
    print("$", c, flush=True); return subprocess.run(c, shell=True, timeout=timeout).returncode
def guarda(): json.dump(inf, open(f"{SALIDA}/informe.json", "w"), indent=1)
sh("apt-get -qq update >/dev/null 2>&1; apt-get -qq install -y ffmpeg libglib2.0-0 libgl1 >/dev/null 2>&1")
# 1) el sonido (rápido): Stable Audio Open desde el dataset privado
try:
    sh("pip install -q -U 'diffusers>=0.32' soundfile torchsde")
    import torch, soundfile as sf
    from diffusers import StableAudioPipeline
    ruta = None
    for _ in range(20):                         # el dataset puede montarse tarde: se espera hasta ~5 min
        for raiz, _d, fs in os.walk("/kaggle/input", followlinks=True):
            if "model_index.json" in fs:
                ruta = raiz; break
        if ruta: break
        time.sleep(15)
    if not ruta:
        raise RuntimeError("no encuentro el modelo de sonido en /kaggle/input: " + str(os.listdir("/kaggle/input")))
    pipe = StableAudioPipeline.from_pretrained(ruta, torch_dtype=torch.float16).to("cuda")
    t0 = time.time()
    a = pipe(T["sonido"], negative_prompt="music, melody, singing, voice, speech, talking, low quality, distorted, noise",
             num_inference_steps=100, audio_end_in_s=float(T.get("segundos", 44)), num_waveforms_per_prompt=1,
             generator=torch.Generator("cuda").manual_seed(int(time.time()) % 100000)).audios
    sf.write(f"{SALIDA}/sonido.wav", a[0].T.float().cpu().numpy(), pipe.vae.sampling_rate)
    inf["sonido_s"] = round(time.time() - t0)
    del pipe; torch.cuda.empty_cache()
except Exception as e:
    inf["errores"].append({"nombre": "sonido", "error": repr(e)[:500]})
guarda()
# 2) los planos con Wan2GP (si solo se pedía el sonido, se acaba aquí: no se gasta GPU en instalar Wan)
if not T["planos"]:
    inf["fin"] = time.strftime("%H:%M:%S"); guarda(); raise SystemExit(0)
W = f"{BASE}/Wan2GP"
if not os.path.isdir(W):
    sh(f"git clone -q --depth 1 https://github.com/deepbeepmeep/Wan2GP {W}")
sh(f"pip freeze | grep -iE '^(torch|torchvision|torchaudio)==' > {BASE}/fijos.txt")
if sh(f"cd {W} && pip install -q -r requirements.txt -c {BASE}/fijos.txt"):
    sh(f"cd {W} && grep -viE '^(torch|torchvision|torchaudio)([<>=~ ]|$)' requirements.txt > {BASE}/req.txt && pip install -q -r {BASE}/req.txt")
for f in glob.glob(f"{W}/**/interact_tools.py", recursive=True):
    s = open(f).read().replace("TkAgg", "Agg"); open(f, "w").write(s)
NEG = "blurry, distorted face, deformed hands, extra fingers, extra limbs, extra people, text, watermark, logo, low quality, flicker, fast motion"
for p in T["planos"]:
    a = {"model_type": "ti2v_2_2_fastwan", "prompt": p["prompt"], "negative_prompt": NEG, "resolution": "480x832",
         "video_length": 121, "num_inference_steps": 3, "guidance_scale": 1, "flow_shift": 3, "seed": -1}
    if p.get("foto"):
        foto = f"{BASE}/{p['nombre']}.jpg"; open(foto, "wb").write(base64.b64decode(p["foto"]))
        a.update(image_prompt_type="S", image_start=foto)
    conf = f"{BASE}/{p['nombre']}.json"; json.dump(a, open(conf, "w"))
    out = f"{BASE}/out_{p['nombre']}"; os.makedirs(out, exist_ok=True)
    t0 = time.time()
    try:
        cod = sh(f"cd {W} && python wgp.py --process {conf} --output-dir {out} --profile 5 > {BASE}/{p['nombre']}.log 2>&1", timeout=30*60)
    except subprocess.TimeoutExpired:
        cod = "tiempo"
    vids = sorted(glob.glob(f"{out}/**/*.mp4", recursive=True), key=os.path.getmtime)
    if vids:
        shutil.copy(vids[-1], f"{SALIDA}/{p['nombre']}.mp4")
        inf["clips"].append({"nombre": p["nombre"], "segundos": round(time.time() - t0)})
    else:
        inf["errores"].append({"nombre": p["nombre"], "codigo": str(cod),
                               "log": open(f"{BASE}/{p['nombre']}.log", errors="ignore").read()[-600:]})
    guarda()
    if len([e for e in inf["errores"] if e["nombre"] != "sonido"]) >= 2 and not inf["clips"]:
        break
inf["fin"] = time.strftime("%H:%M:%S"); guarda(); print(json.dumps(inf)[:1500])
'''


def lanzar(planos: list[dict], sonido: str, segundos: int = 44) -> str:
    """planos: [{"nombre", "prompt", "foto": Path|None}] (con foto = Asuka; sin foto = objeto, solo texto)."""
    u = usuario()
    if not u or not KAGGLE.exists():
        raise ErrorKaggle("falta la llave de Kaggle")
    d = TRABAJO / "cuaderno"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    t = {"sonido": sonido, "segundos": segundos,
         "planos": [{"nombre": p["nombre"], "prompt": p["prompt"],
                     **({"foto": _foto_ligera(Path(p["foto"]))} if p.get("foto") else {})} for p in planos]}
    (d / "asuka_asmr.py").write_text(SCRIPT.replace("__T__", repr(json.dumps(t))), encoding="utf-8")
    (d / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{u}/{SLUG}", "title": SLUG, "code_file": "asuka_asmr.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4", "dataset_sources": [f"{u}/{DATASET}"], "competition_sources": [],
        "kernel_sources": []}), encoding="utf-8")
    return _kaggle("kernels", "push", "-p", str(d), "--accelerator", "NvidiaTeslaT4", timeout=600)


def estado() -> str:
    s = _kaggle("kernels", "status", f"{usuario()}/{SLUG}", timeout=60)
    m = re.search(r'status "?([A-Za-z_.]+)"?', s)
    return (m.group(1) if m else s).split(".")[-1].lower()


def recoger() -> tuple[list[Path], Path | None, dict]:
    d = TRABAJO / f"salida-{time.strftime('%Y%m%d-%H%M')}"
    d.mkdir(parents=True, exist_ok=True)
    _kaggle("kernels", "output", f"{usuario()}/{SLUG}", "-p", str(d), timeout=1800)
    inf = {}
    for f in d.rglob("informe.json"):
        try:
            inf = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            pass
    wav = next(iter(d.rglob("sonido.wav")), None)
    return sorted(d.rglob("*.mp4")), wav, inf
