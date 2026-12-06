"""LoRA propio de Asuka (Dani, 29/11/2026): el modelo aprende QUIÉN es ella y la dibuja desde cero en cualquier escena,
en vez de copiar su cara de una foto de base (de ahí venían las tazas y mandos arrastrados y la cara que cambiaba).

  · Base: Z-Image Turbo (Tongyi, Apache-2.0), el modelo libre más fotorrealista que cabe en la T4 gratuita de Kaggle.
  · Entrenamiento: ostris/ai-toolkit con su adaptador para Turbo, en modo poca memoria (cuantizado a 8 bits).
  · Fotos: las mejores suyas ya revisadas (parecido SFace alto), recortadas y descritas con la palabra clave «asukaka».

    preparar_fotos() -> carpeta · subir_dataset() · entrenar() · estado() · recoger() -> ruta del LoRA
    lanzar_fotos(trabajos) · estado_fotos() · recoger_fotos()    (generación diaria con el LoRA)
"""
from __future__ import annotations

import json
import re
import shutil
import time
from pathlib import Path

from nexus_kaggle import ErrorKaggle, KAGGLE, _kaggle, usuario

PALABRA = "asukaka"                                     # palabra clave que el LoRA asocia a ella
TRABAJO = Path.home() / "jarvis/nexus/kaggle/lora"
SLUG_DATOS = "asuka-lora-fotos"
SLUG_ENTRENO = "asuka-lora-entreno"
SLUG_FOTOS = "asuka-lora-fotos-dia"
MODELO = Path.home() / "jarvis/modelos/asuka_lora.safetensors"
REF = Path.home() / "jarvis/nexus/referencias"
REFS_CARA = ["c07_046.jpg", "dup-referencias-ref127.jpg", "dup-referencias-ref141.jpg", "dup-referencias-ref74.jpg"]


def _limpia_escena(t: str) -> str:
    t = re.sub(r"\s+", " ", t or "").strip(" .,")
    t = re.sub(r"(?i)\b(dup|ref|referencias)\S*", "", t)
    return t[:160]


def preparar_fotos(n: int = 32, minimo: float = 0.42) -> tuple[Path, list[dict]]:
    """Elige las `n` mejores fotos suyas (revisadas, que se parezcan mucho a sus caras de referencia y variadas),
    las deja a 1024 px y escribe al lado su descripción (.txt) con la palabra clave."""
    import cv2
    import nexus_calidad_video as qv
    from PIL import Image, ImageOps
    estado = json.loads((Path.home() / "jarvis/nexus/estado.json").read_text())
    qa_ok = set(estado.get("qa_ok", []))
    ind = json.loads((REF / "indice.json").read_text())
    refs = [REF / r for r in REFS_CARA if (REF / r).exists()]
    hs = qv.huellas_refs(refs)
    _, rec = qv._caras()
    cand = []
    vistos = set()
    for r in ind:
        p = REF / r["archivo"]
        if r.get("apta") != "publica" or not p.exists():
            continue
        revisada = r.get("realismo_ok") or r["archivo"] in qa_ok or not r.get("kaggle")
        if not revisada:
            continue
        img = cv2.imread(str(p))
        if img is None or min(img.shape[:2]) < 700:
            continue
        f = qv.huella_cara(img)
        if f is None:
            continue
        sim = max(rec.match(f, h, cv2.FaceRecognizerSF_FR_COSINE) for h in hs)
        if sim < minimo or qv.revisar_foto(p):
            continue
        if re.search(r"(?i)cosplay|disfraz|costume|anime", " ".join(str(r.get(k) or "") for k in ("escena", "momento"))):
            continue                                       # no aprender ropa de personajes
        clave = (img.shape[0] // 40, img.shape[1] // 40, int(img.mean()))      # fuera duplicados casi iguales
        if clave in vistos:
            continue
        vistos.add(clave)
        cand.append({"archivo": r["archivo"], "sim": round(float(sim), 3),
                     "escena": _limpia_escena(r.get("escena") or r.get("momento") or ""),
                     "kaggle": bool(r.get("kaggle"))})
    # Primero las fotos reales de Dani (definen su cara de verdad), luego las generadas que más se parecen
    cand.sort(key=lambda c: (c["kaggle"], -c["sim"]))
    reales = [c for c in cand if not c["kaggle"]]
    elegidas = (reales[: int(n * 0.7)] + [c for c in cand if c["kaggle"]])[:n]
    if len(elegidas) < 15:
        elegidas = cand[:n]
    d = TRABAJO / "datos"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    for i, c in enumerate(elegidas):
        im = ImageOps.exif_transpose(Image.open(REF / c["archivo"])).convert("RGB")
        im.thumbnail((1024, 1024), Image.LANCZOS)
        nombre = f"a{i:02d}"
        im.save(d / f"{nombre}.jpg", quality=95)
        escena = c["escena"] if len(c["escena"].split()) >= 2 else "a casual photo"
        (d / f"{nombre}.txt").write_text(f"photo of {PALABRA}, a young woman, {escena}", encoding="utf-8")
    (d / "dataset-metadata.json").write_text(json.dumps({
        "title": SLUG_DATOS, "id": f"{usuario()}/{SLUG_DATOS}", "licenses": [{"name": "CC0-1.0"}]}))
    (TRABAJO / "elegidas.json").write_text(json.dumps(elegidas, ensure_ascii=False, indent=1))
    return d, elegidas


def subir_dataset() -> str:
    """Sube (o actualiza) las fotos como dataset PRIVADO de Kaggle."""
    d = TRABAJO / "datos"
    try:
        return _kaggle("datasets", "create", "-p", str(d), "-q", timeout=900)
    except ErrorKaggle as ex:
        if "already" not in str(ex).lower() and "exist" not in str(ex).lower():
            raise
        return _kaggle("datasets", "version", "-p", str(d), "-m", time.strftime("fotos %Y-%m-%d %H:%M"), "-q",
                       timeout=900)


ENTRENO = r'''
import glob, json, os, shutil, subprocess, time, yaml
T0 = time.time()
SAL = "/kaggle/working/lora"; os.makedirs(SAL, exist_ok=True)
BASE = "/kaggle/temp"; os.makedirs(BASE, exist_ok=True)
os.environ["HF_HOME"] = f"{BASE}/hf"; os.environ["HF_HUB_ENABLE_HF_TRANSFER"] = "1"
inf = {"inicio": time.strftime("%H:%M:%S"), "pasos": [], "errores": []}
def sh(c, timeout=None):
    print("$", c, flush=True); return subprocess.run(c, shell=True, timeout=timeout).returncode
def guarda(): json.dump(inf, open(f"{SAL}/informe.json", "w"), indent=1)
DATOS = [p for p in glob.glob("/kaggle/input/**/*.jpg", recursive=True)]
inf["fotos"] = len(DATOS); guarda()
os.makedirs(f"{BASE}/datos", exist_ok=True)
for p in DATOS:
    shutil.copy(p, f"{BASE}/datos/"); t = p[:-4] + ".txt"
    if os.path.exists(t): shutil.copy(t, f"{BASE}/datos/")
A = f"{BASE}/ai-toolkit"
sh(f"git clone -q --depth 1 https://github.com/ostris/ai-toolkit {A}")
sh(f"pip freeze | grep -iE '^(torch|torchvision|torchaudio)==' > {BASE}/fijos.txt; cat {BASE}/fijos.txt")
sh(f"cd {A} && grep -viE '^(torch|torchvision|torchaudio|torchcodec|torchao)([<>=~ ]|$)' requirements_base.txt > {BASE}/req.txt"
   f" && pip install -q -r {BASE}/req.txt -c {BASE}/fijos.txt 2>&1 | tail -5")
sh("pip install -q torchao 2>&1 | tail -2")
sh(f"sed -i 's/^TEXT_EMBED_CACHE_BATCH = 16/TEXT_EMBED_CACHE_BATCH = 1/' {A}/toolkit/dataloader_mixins.py")
os.environ["PYTORCH_CUDA_ALLOC_CONF"] = "expandable_segments:True"
inf["instalado_min"] = round((time.time() - T0) / 60, 1); guarda()
C = __CONF__
C["config"]["process"][0]["datasets"][0]["folder_path"] = f"{BASE}/datos"
C["config"]["process"][0]["training_folder"] = f"{BASE}/salida"
yaml.safe_dump(C, open(f"{BASE}/conf.yaml", "w"), allow_unicode=True)
limite = int(__MINUTOS__) * 60 - (time.time() - T0) - 15 * 60
try:
    cod = sh(f"cd {A} && python run.py {BASE}/conf.yaml > {BASE}/entreno.log 2>&1", timeout=max(600, limite))
except subprocess.TimeoutExpired:
    cod = "tiempo"
inf["codigo"] = str(cod)
log = open(f"{BASE}/entreno.log", errors="ignore").read()
inf["log_final"] = log[-3000:]
shutil.copy(f"{BASE}/entreno.log", f"{SAL}/entreno.log")
import re
pasos = re.findall(r"(\d+)/(\d+) \[", log)
inf["ultimo_paso"] = pasos[-1] if pasos else None
for f in sorted(glob.glob(f"{BASE}/salida/**/*.safetensors", recursive=True), key=os.path.getmtime)[-3:]:
    shutil.copy(f, SAL); inf["pasos"].append(os.path.basename(f))
os.makedirs(f"{SAL}/muestras", exist_ok=True)
for f in sorted(glob.glob(f"{BASE}/salida/**/samples/*.jpg", recursive=True), key=os.path.getmtime)[-8:]:
    shutil.copy(f, f"{SAL}/muestras/")
inf["fin"] = time.strftime("%H:%M:%S"); inf["min"] = round((time.time() - T0) / 60, 1); guarda()
print(json.dumps({k: v for k, v in inf.items() if k != "log_final"}))
'''


def _conf(pasos: int = 1800) -> dict:
    return {"job": "extension", "config": {"name": "asuka_lora", "process": [{
        "type": "sd_trainer", "training_folder": "output", "device": "cuda:0", "trigger_word": PALABRA,
        "network": {"type": "lora", "linear": 16, "linear_alpha": 16},
        "save": {"dtype": "bf16", "save_every": 300, "max_step_saves_to_keep": 3, "save_format": "diffusers"},
        "datasets": [{"folder_path": "", "caption_ext": "txt", "caption_dropout_rate": 0.05, "shuffle_tokens": False,
                      "cache_latents_to_disk": True, "cache_text_embeddings": True, "resolution": [512]}],
        "train": {"batch_size": 1, "steps": pasos, "gradient_accumulation": 1, "train_unet": True,
                  "train_text_encoder": False, "gradient_checkpointing": True, "noise_scheduler": "flowmatch",
                  "timestep_type": "weighted", "optimizer": "adamw8bit", "lr": 1e-4, "dtype": "bf16",
                  "unload_text_encoder": False, "ema_config": {"use_ema": False},
                  # la muestra inicial sube texto+modelo+VAE a la vez y no cabe en la T4: sin muestras aquí, las fotos
                  # de prueba se hacen después con el LoRA ya guardado
                  "skip_first_sample": True, "disable_sampling": True},
        "model": {"arch": "zimage:turbo", "name_or_path": "Tongyi-MAI/Z-Image-Turbo", "quantize": True,
                  "quantize_te": True, "qtype": "qfloat8", "low_vram": True,
                  # 29/11/2026: la T4 (14,5 GB) se quedó sin memoria al cachear los textos: los pesos se van a la RAM
                  # y suben a la GPU capa a capa
                  "layer_offloading": True, "layer_offloading_transformer_percent": 0.6,
                  "layer_offloading_text_encoder_percent": 1.0,
                  "assistant_lora_path": "ostris/zimage_turbo_training_adapter/zimage_turbo_training_adapter_v2.safetensors"},
        "sample": {"sampler": "flowmatch", "sample_every": 600, "width": 768, "height": 1024, "guidance_scale": 1,
                   "sample_steps": 9, "seed": 42, "neg": "",
                   "prompts": [f"photo of {PALABRA}, a young woman, close-up portrait on the Triana bridge in Seville "
                               "at sunset, wearing a mustard jacket, natural skin texture",
                               f"photo of {PALABRA}, a young woman, sitting at her gaming desk with neon lights at "
                               "night, wearing a plain black hoodie"]}}]}}


def _empujar(slug: str, codigo: str, datos: list[str], minutos: int = 0) -> str:
    d = TRABAJO / f"cuaderno-{slug}"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    (d / f"{slug}.py").write_text(codigo, encoding="utf-8")
    (d / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{usuario()}/{slug}", "title": slug, "code_file": f"{slug}.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4", "dataset_sources": datos, "competition_sources": [],
        "kernel_sources": []}), encoding="utf-8")
    return _kaggle("kernels", "push", "-p", str(d), "--accelerator", "NvidiaTeslaT4", timeout=600)


def entrenar(pasos: int = 1800, minutos: int = 690) -> str:
    if not usuario() or not KAGGLE.exists():
        raise ErrorKaggle("falta la llave de Kaggle")
    codigo = ENTRENO.replace("__CONF__", repr(_conf(pasos))).replace("__MINUTOS__", str(minutos))
    return _empujar(SLUG_ENTRENO, codigo, [f"{usuario()}/{SLUG_DATOS}"])


def estado(slug: str = SLUG_ENTRENO) -> str:
    s = _kaggle("kernels", "status", f"{usuario()}/{slug}", timeout=60)
    m = re.search(r'status "?([A-Za-z_.]+)"?', s)
    return (m.group(1) if m else s).split(".")[-1].lower()


def recoger() -> tuple[Path | None, dict]:
    """Baja el LoRA (el último guardado) y sus muestras. Lo deja en ~/jarvis/modelos/asuka_lora.safetensors."""
    d = TRABAJO / f"entreno-{time.strftime('%Y%m%d-%H%M')}"
    d.mkdir(parents=True, exist_ok=True)
    _kaggle("kernels", "output", f"{usuario()}/{SLUG_ENTRENO}", "-p", str(d), timeout=1800)
    inf = {}
    for f in d.rglob("informe.json"):
        try:
            inf = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            pass
    pesos = sorted(d.rglob("*.safetensors"), key=lambda p: p.stat().st_mtime)
    if not pesos:
        return None, inf
    MODELO.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy(pesos[-1], MODELO)
    return MODELO, inf


# ---------------------------------------------------------------- fotos del día con el LoRA (texto → imagen)
FOTOS = r'''
import glob, json, os, time, subprocess
T0 = time.time()
SAL = "/kaggle/working/fotos"; os.makedirs(SAL, exist_ok=True)
BASE = "/kaggle/temp"; os.makedirs(BASE, exist_ok=True)
os.environ["HF_HOME"] = f"{BASE}/hf"
T = json.loads(__T__)
inf = {"inicio": time.strftime("%H:%M:%S"), "hechas": [], "errores": []}
def guarda(): json.dump(inf, open(f"{SAL}/informe.json", "w"), indent=1)
subprocess.run("pip install -q -U 'diffusers>=0.36' accelerate peft 'transformers>=4.51,<5' 2>&1 | tail -2", shell=True)
import torch
from diffusers import ZImagePipeline
lora = (glob.glob("/kaggle/input/**/*.safetensors", recursive=True) or [None])[0]
inf["lora"] = os.path.basename(lora) if lora else None
pipe = ZImagePipeline.from_pretrained("Tongyi-MAI/Z-Image-Turbo", torch_dtype=torch.bfloat16)
if lora:
    pipe.load_lora_weights(lora, adapter_name="asuka")
    # 30/11/2026: con el LoRA «suelto» no cabía en la T4 (sin memoria a 832x1216): se funde en el modelo y se quita
    pipe.fuse_lora(lora_scale=float(T.get("fuerza", 1.0)))
    pipe.unload_lora_weights()
# 3/12/2026: la mitad de las fotos se descartaban por «piel de plástico». Se funde también un LoRA de realismo
# (Realistic Snapshot para Z-Image Turbo, Apache-2.0): poros, vello y textura de foto de móvil.
if float(T.get("realismo", 0) or 0) > 0:
    try:
        from huggingface_hub import hf_hub_download
        rl = hf_hub_download("Yuuuna/RealisticSnapshotZImageTurbo", "RealisticSnapshot-Zimage-Turbov5.safetensors")
        pipe.load_lora_weights(rl, adapter_name="realismo")
        pipe.fuse_lora(lora_scale=float(T["realismo"]))
        pipe.unload_lora_weights()
        inf["realismo"] = float(T["realismo"])
    except Exception as ex:
        inf["realismo_error"] = repr(ex)[:300]
import numpy as np
from PIL import Image
def grano(im, s):
    """Ruido de sensor de móvil, suave y en la luminancia (la piel lisa y perfecta delata la IA)."""
    if not s:
        return im
    a = np.asarray(im).astype(np.float32)
    rng = np.random.default_rng()
    n = rng.normal(0, s, a.shape[:2])[..., None]
    return Image.fromarray(np.clip(a + n, 0, 255).astype(np.uint8))
try:
    pipe.vae.enable_tiling()
except Exception:
    pass
modo = T.get("offload", "modelo")
if modo == "secuencial":
    pipe.enable_sequential_cpu_offload()
else:
    pipe.enable_model_cpu_offload()
inf["offload"] = modo
# 6/12/2026: muestreo estocástico (mete un poco de ruido en cada paso): textura de piel más orgánica, menos «cera»
if T.get("estocastico", True):
    try:
        from diffusers import FlowMatchEulerDiscreteScheduler
        pipe.scheduler = FlowMatchEulerDiscreteScheduler.from_config(pipe.scheduler.config, stochastic_sampling=True)
        inf["estocastico"] = bool(pipe.scheduler.config.get("stochastic_sampling"))
    except Exception as ex:
        inf["estocastico_error"] = repr(ex)[:200]
guarda()
for t in T["trabajos"]:
    if time.time() - T0 > float(T.get("minutos", 150)) * 60:
        break
    for k in range(int(t.get("n", 2))):
        try:
            t1 = time.time()
            def hacer(ancho, alto):
                return pipe(t["prompt"], width=ancho, height=alto, num_inference_steps=9, guidance_scale=0.0,
                            generator=torch.Generator("cpu").manual_seed(int(t.get("semilla", 1)) + k)).images[0]
            try:
                im = hacer(int(t.get("ancho", 832)), int(t.get("alto", 1216)))
            except torch.OutOfMemoryError:
                torch.cuda.empty_cache()
                if modo != "secuencial":        # sin memoria: el modelo pasa a subir a la GPU capa a capa
                    pipe.remove_all_hooks(); pipe.enable_sequential_cpu_offload(); modo = "secuencial"
                    inf["offload"] = "secuencial"
                im = hacer(768, 1152)
            nombre = t["nombre"] if int(t.get("n", 2)) == 1 else f"{t['nombre']}_{k}"
            im = grano(im, float(T.get("grano", 0) or 0))
            im.save(f"{SAL}/{nombre}.png")
            inf["hechas"].append({"nombre": nombre, "s": round(time.time() - t1)})
        except Exception as ex:
            inf["errores"].append({"nombre": t["nombre"], "error": repr(ex)[:300]})
        torch.cuda.empty_cache()
        guarda()
inf["fin"] = time.strftime("%H:%M:%S"); guarda(); print(json.dumps(inf)[:1500])
'''


def subir_modelo() -> str:
    """Sube el LoRA ya entrenado como dataset privado (para usarlo en las fotos de cada noche)."""
    d = TRABAJO / "modelo"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    shutil.copy(MODELO, d / "asuka_lora.safetensors")
    (d / "dataset-metadata.json").write_text(json.dumps({
        "title": "asuka-lora-modelo", "id": f"{usuario()}/asuka-lora-modelo", "licenses": [{"name": "CC0-1.0"}]}))
    try:
        return _kaggle("datasets", "create", "-p", str(d), "-q", timeout=1800)
    except ErrorKaggle as ex:
        if "exist" not in str(ex).lower():
            raise
        return _kaggle("datasets", "version", "-p", str(d), "-m", time.strftime("lora %Y-%m-%d"), "-q", timeout=1800)


def lanzar_fotos(trabajos: list[dict], minutos: int = 150, fuerza: float = 1.0, realismo: float = 0.55,
                 grano: float = 2.2) -> str:
    """trabajos = [{"nombre", "prompt" (con «photo of asukaka, …»), "n", "semilla"}]. realismo: fuerza del LoRA de
    piel realista (0 = sin él); grano: ruido de sensor (desviación en niveles de 0-255; 0 = sin él)."""
    t = {"trabajos": trabajos, "minutos": minutos, "fuerza": fuerza, "realismo": realismo, "grano": grano}
    codigo = FOTOS.replace("__T__", repr(json.dumps(t)))
    return _empujar(SLUG_FOTOS, codigo, [f"{usuario()}/asuka-lora-modelo"])


def recoger_fotos() -> tuple[list[Path], dict]:
    d = TRABAJO / f"fotos-{time.strftime('%Y%m%d-%H%M')}"
    d.mkdir(parents=True, exist_ok=True)
    _kaggle("kernels", "output", f"{usuario()}/{SLUG_FOTOS}", "-p", str(d), timeout=1800)
    inf = {}
    for f in d.rglob("informe.json"):
        try:
            inf = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            pass
    return sorted(d.rglob("*.png")), inf
