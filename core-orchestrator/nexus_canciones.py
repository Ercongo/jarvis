"""Canciones de Asuka, gratis, con ACE-Step 1.5 en la GPU T4 de Kaggle (cuaderno privado «asuka-canciones»).

La T4 no tiene bfloat16 y en float16 la difusión de ACE-Step da NaN: el cuaderno parchea el código para usar float32
antes de arrancar (probado el 10/11/2026: 2 tomas de 3:20 en ~7 min). Usa la misma llave que nexus_kaggle.

    lanzar([{"nombre", "titulo", "prompt", "letra", "bpm", "duracion"}]) → sube el cuaderno y lo deja corriendo
    estado() → 'running', 'queued', 'complete', 'error'…
    recoger() → ([mp3…], informe, final del registro)
"""
from __future__ import annotations

import json
import shutil
import time
from pathlib import Path

from nexus_kaggle import ErrorKaggle, KAGGLE, _kaggle, usuario

SLUG = "asuka-canciones"
TRABAJO = Path.home() / "jarvis/nexus/kaggle/canciones"

SCRIPT = r'''
# Generado por Athena: canciones de Asuka con ACE-Step 1.5 en una T4 de Kaggle.
import json, os, subprocess, time, urllib.request
TRABAJOS = __TRABAJOS__
SALIDA = "/kaggle/working/asuka_canciones"; os.makedirs(SALIDA, exist_ok=True)
BASE = "/kaggle/temp" if os.path.isdir("/kaggle") else "/tmp/ace"; os.makedirs(BASE, exist_ok=True)
inf = {"inicio": time.strftime("%H:%M:%S"), "canciones": [], "errores": []}
def sh(c, timeout=None):
    print("$", c, flush=True); return subprocess.run(c, shell=True, timeout=timeout).returncode
def guarda(): json.dump(inf, open(f"{SALIDA}/informe.json", "w"), indent=1, ensure_ascii=False)
sh("pip install -q uv")
A = f"{BASE}/ACE-Step-1.5"
if not os.path.isdir(A):
    sh(f"git clone -q --depth 1 https://github.com/ace-step/ACE-Step-1.5 {A}")
# La T4 (pre-Ampere) no tiene bfloat16 y en float16 la difusión da NaN: se fuerza float32 en la GPU.
for _r, _a, _b in [("acestep/core/generation/handler/init_service_orchestrator.py",
                    "self.dtype = torch.float16", "self.dtype = torch.float32"),
                   ("acestep/core/generation/handler/memory_utils.py",
                    "                return torch.bfloat16\n            return torch.float16",
                    "                return torch.bfloat16\n            return torch.float32")]:
    _p = os.path.join(A, _r); _t = open(_p).read()
    inf.setdefault("parches", {})[_r] = _a in _t
    open(_p, "w").write(_t.replace(_a, _b))
t0 = time.time()
inf["uv_sync"] = sh(f"cd {A} && uv sync -q", timeout=40*60); inf["instalacion_s"] = round(time.time()-t0); guarda()
env = dict(os.environ, ACESTEP_USE_FLASH_ATTENTION="false", ACESTEP_LM_BACKEND="pt", ACESTEP_OFFLOAD_TO_CPU="true",
           ACESTEP_LM_MODEL_PATH="acestep-5Hz-lm-0.6B", ACESTEP_API_PORT="8001", HF_HOME=f"{BASE}/hf")
srv = subprocess.Popen(f"cd {A} && uv run acestep-api", shell=True, env=env,
                       stdout=open(f"{SALIDA}/servidor.log", "w"), stderr=subprocess.STDOUT)
def api(ruta, datos=None, t=30):
    req = urllib.request.Request("http://127.0.0.1:8001" + ruta, data=json.dumps(datos).encode() if datos is not None else None,
                                 headers={"Content-Type": "application/json"})
    return urllib.request.urlopen(req, timeout=t).read()
listo = False
for i in range(180):
    try:
        api("/health"); listo = True; break
    except Exception:
        if srv.poll() is not None: break
        time.sleep(10)
inf["listo"] = listo; guarda()
for t in (TRABAJOS if listo else []):
    t1 = time.time()
    try:
        r = json.loads(api("/release_task", {"prompt": t["prompt"], "lyrics": t["letra"], "vocal_language": "es",
                "thinking": True, "batch_size": 2, "audio_duration": t.get("duracion", 180), "bpm": t.get("bpm"),
                "audio_format": "mp3"}, t=120))
        tid = (r.get("data") or {}).get("task_id"); hecho = None
        for _ in range(240):
            time.sleep(10)
            d = (json.loads(api("/query_result", {"task_id_list": [tid]}, t=60)).get("data") or [{}])[0]
            if d.get("status") in (1, 2): hecho = d; break
        if not hecho or hecho.get("status") != 1:
            inf["errores"].append({"nombre": t["nombre"], "detalle": str(hecho)[-800:]}); guarda(); continue
        res = json.loads(hecho["result"]) if isinstance(hecho.get("result"), str) else hecho.get("result")
        for k, a in enumerate(res):
            url = a["file"]; destino = f"{SALIDA}/{t['nombre']}_{k+1}.mp3"
            datos = urllib.request.urlopen(url, timeout=300).read() if url.startswith("http") else \
                api(url if url.startswith("/") else "/" + url, None, t=300)
            open(destino, "wb").write(datos)
            inf["canciones"].append({"archivo": os.path.basename(destino), "nombre": t["nombre"], "s": round(time.time()-t1),
                                     "bpm": (a.get("metas") or {}).get("bpm"), "semilla": a.get("seed_value")})
    except Exception as e:
        inf["errores"].append({"nombre": t["nombre"], "detalle": repr(e)[:500]})
    guarda()
srv.terminate(); inf["fin"] = time.strftime("%H:%M:%S"); guarda(); print(json.dumps(inf, ensure_ascii=False)[:3000])
'''


def lanzar(trabajos: list[dict]) -> str:
    """trabajos: [{"nombre", "prompt", "letra", "bpm", "duracion"}]. Sube el cuaderno privado y lo deja corriendo."""
    u = usuario()
    if not u or not KAGGLE.exists():
        raise ErrorKaggle("falta la llave de Kaggle")
    d = TRABAJO / "cuaderno"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    lote = [{k: t[k] for k in ("nombre", "prompt", "letra", "bpm", "duracion") if k in t} for t in trabajos]
    (d / "asuka_canciones.py").write_text(SCRIPT.replace("__TRABAJOS__", json.dumps(lote, ensure_ascii=False)),
                                         encoding="utf-8")
    (d / "kernel-metadata.json").write_text(json.dumps({
        "id": f"{u}/{SLUG}", "title": SLUG, "code_file": "asuka_canciones.py", "language": "python",
        "kernel_type": "script", "is_private": True, "enable_gpu": True, "enable_internet": True,
        "machine_shape": "NvidiaTeslaT4", "dataset_sources": [], "competition_sources": [], "kernel_sources": []}),
        encoding="utf-8")
    return _kaggle("kernels", "push", "-p", str(d), "--accelerator", "NvidiaTeslaT4", timeout=600)


def estado() -> str:
    import re
    s = _kaggle("kernels", "status", f"{usuario()}/{SLUG}", timeout=60)
    m = re.search(r'status "?([A-Za-z_.]+)"?', s)
    return (m.group(1) if m else s).split(".")[-1].lower()


def recoger() -> tuple[list[Path], dict, str]:
    d = TRABAJO / f"salida-{time.strftime('%Y%m%d-%H%M')}"
    d.mkdir(parents=True, exist_ok=True)
    _kaggle("kernels", "output", f"{usuario()}/{SLUG}", "-p", str(d), timeout=1800)
    inf = {}
    for f in d.rglob("informe.json"):
        try:
            inf = json.loads(f.read_text(encoding="utf-8"))
        except ValueError:
            pass
    registro = ""
    for f in d.rglob("servidor.log"):
        registro = f.read_text(encoding="utf-8", errors="ignore")[-2500:]
    return sorted(d.rglob("*.mp3")), inf, registro
