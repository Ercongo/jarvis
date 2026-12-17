"""Prueba de voz de Asuka con Chatterbox Multilingual en Kaggle (17/12/2026).
Uso (en el portátil):  ~/jarvis/venv/bin/python prueba_chatterbox.py lanzar | estado | recoger
Clona SU voz de referencia (nexus/voz_ref.wav, diseñada con Qwen: no es de ninguna persona real) y dice
4 frases en español con varios ajustes. También hace las mismas frases con Ximena (Edge) para comparar."""
import base64, json, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, str(Path.home() / "jarvis/core-orchestrator"))
import nexus_kaggle as K

SLUG = "asuka-voz-chatterbox"
D = Path.home() / "jarvis/nexus/kaggle/chatterbox"
REF = Path.home() / "jarvis/nexus/voz_ref.wav"
FRASES = [
    "¡Hola, mi gente! Hoy toca pierna en el gimnasio y ya me estoy arrepintiendo, ¿eh?",
    "Esta tarde me voy de paseo por Triana, que hace un solecito que da gusto.",
    "Os juro que el jefe final me ha matado tres veces seguidas. ¡Qué rabia más grande!",
    "Venga, contadme en comentarios qué estáis jugando vosotros esta semana.",
]
AJUSTES = [("normal", 0.5, 0.5), ("expresiva", 0.7, 0.3), ("tranquila", 0.35, 0.6)]

SCRIPT = r'''
import base64, json, os, subprocess, sys
OUT = "/kaggle/working/voz"; os.makedirs(OUT, exist_ok=True)
log = open(f"{OUT}/registro.log", "w")
def p(*a):
    print(*a, flush=True); print(*a, file=log, flush=True)
open("/kaggle/working/ref.mp3", "wb").write(base64.b64decode("__REF__"))
subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", "/kaggle/working/ref.mp3", "-ar", "24000", "-ac", "1", "/kaggle/working/ref.wav"], check=True)
# 17/12: el torch de Kaggle choca con el que fija chatterbox-tts (torchvision::nms): entorno aparte con uv y Python 3.11
def sh(c):
    r = subprocess.run(c, shell=True, capture_output=True, text=True); p("$", c[:120], "->", r.returncode, (r.stdout + r.stderr)[-600:]); return r.returncode
sh("pip install -q uv")
sh("uv venv -q -p 3.11 /tmp/cb")   # fuera de /kaggle/working: si no, se descarga entero
sh("uv pip install -q --python /tmp/cb/bin/python chatterbox-tts \"setuptools<81\"")   # perth necesita pkg_resources
GEN = r"""
import json, os, subprocess, traceback
OUT = "/kaggle/working/voz"
FRASES = __FRASES__
AJUSTES = __AJUSTES__
informe = {"ok": False, "archivos": []}
try:
    import torchaudio as ta
    import perth
    if getattr(perth, "PerthImplicitWatermarker", None) is None:   # marca de agua de audio IA; si no carga, la vacía
        print("perth sin marca de agua real; uso la vacía", flush=True)
        perth.PerthImplicitWatermarker = perth.DummyWatermarker
        informe["marca_agua"] = "vacía"
    try:
        from chatterbox.mtl_tts import ChatterboxMultilingualTTS as M
        modelo = M.from_pretrained(device="cuda"); multi = True
    except Exception as e:
        print("sin multilingue:", repr(e))
        from chatterbox.tts import ChatterboxTTS as M
        modelo = M.from_pretrained(device="cuda"); multi = False
    informe["multilingue"] = multi
    for nombre, ex, cfg in AJUSTES:
        for i, f in enumerate(FRASES):
            kw = dict(audio_prompt_path="/kaggle/working/ref.wav", exaggeration=ex, cfg_weight=cfg)
            if multi:
                kw["language_id"] = "es"
            wav = modelo.generate(f, **kw)
            w = f"{OUT}/cb_{nombre}_{i+1}.wav"
            ta.save(w, wav.cpu(), modelo.sr)
            subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", w, "-b:a", "128k", w[:-4] + ".mp3"], check=True)
            os.remove(w); informe["archivos"].append(os.path.basename(w[:-4] + ".mp3")); print("hecho", nombre, i + 1, flush=True)
    informe["ok"] = True
except Exception:
    informe["error"] = traceback.format_exc()[-1500:]
json.dump(informe, open(f"{OUT}/informe.json", "w"), ensure_ascii=False, indent=1)
"""
open("/kaggle/working/gen.py", "w").write(GEN)
sh("/tmp/cb/bin/python /kaggle/working/gen.py")
'''


def lanzar():
    D.mkdir(parents=True, exist_ok=True)
    mp3 = D / "ref.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(REF), "-t", "12", "-ac", "1", "-ar", "24000",
                    "-b:a", "96k", str(mp3)], check=True)
    c = D / "cuaderno"
    c.mkdir(exist_ok=True)
    s = (SCRIPT.replace("__FRASES__", json.dumps(FRASES, ensure_ascii=False))
         .replace("__AJUSTES__", json.dumps(AJUSTES)).replace("__REF__", base64.b64encode(mp3.read_bytes()).decode()))
    (c / "voz.py").write_text(s, encoding="utf-8")
    (c / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{K.usuario()}/{SLUG}", "title": SLUG, "code_file": "voz.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4", "dataset_sources": [], "competition_sources": [], "kernel_sources": []}))
    print(K._kaggle("kernels", "push", "-p", str(c), "--accelerator", "NvidiaTeslaT4", timeout=600))


def estado():
    print(K._kaggle("kernels", "status", f"{K.usuario()}/{SLUG}", timeout=60))


def recoger():
    o = D / "salida"
    o.mkdir(parents=True, exist_ok=True)
    print(K._kaggle("kernels", "output", f"{K.usuario()}/{SLUG}", "-p", str(o), "--file-pattern", r"(voz/|\.log$)",
                    timeout=900)[-500:])
    for f in o.rglob("informe.json"):
        print(f.read_text())
    # las mismas frases con la voz actual (Ximena, Edge) para comparar
    from nexus_video import voz_natural
    for i, f in enumerate(FRASES):
        destino = o / f"ximena_{i+1}.mp3"
        if not destino.exists():
            voz_natural(f, destino, voz="es-ES-XimenaNeural")
    print(sorted(x.name for x in o.rglob("*.mp3")))


if __name__ == "__main__":
    {"lanzar": lanzar, "estado": estado, "recoger": recoger}[sys.argv[1]]()
