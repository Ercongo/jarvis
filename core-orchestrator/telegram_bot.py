"""
Control de Jarvis desde el móvil con un bot de Telegram.

- El token se guarda en ~/jarvis/telegram.json (nunca en el código).
- Solo obedece a UNA persona: el dueño. Para vincularse, Jarvis dice en voz alta un código de 4 cifras
  y hay que mandárselo al bot. Los mensajes de cualquier otra persona se ignoran.
- Acepta texto y notas de voz (se transcriben con el mismo whisper).
- Las órdenes que piden confirmación (apagar, reiniciar…) se confirman respondiendo "sí" en el chat.
"""

from __future__ import annotations

import json
import subprocess
import queue
import re
import random
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import uuid
from pathlib import Path
from typing import Callable
from perfil import SECRETOS, con_nombre

CONFIG = SECRETOS / "telegram.json"
TMP = Path("/tmp/jarvis")


def leer_config() -> dict:
    try:
        return json.loads(CONFIG.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def guardar_config(c: dict) -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    CONFIG.write_text(json.dumps(c, indent=2), encoding="utf-8")
    CONFIG.chmod(0o600)                          # el token es como una contraseña


class Telegram:
    def __init__(self, procesar: Callable[[str], dict], decir: Callable[..., None],
                 transcribir: Callable[[str], str] | None = None, log=print):
        self.procesar = procesar           # texto -> {"texto":…, "archivo":…, "despues":…}
        self.decir = decir
        self.transcribir = transcribir
        self.log = log
        self.cfg = leer_config()
        self.token = self.cfg.get("token", "").strip()
        self.dueno = self.cfg.get("dueno")
        self.codigo = None
        self.offset = 0
        self.ordenes: queue.Queue = queue.Queue()
        self.respuestas: queue.Queue | None = None     # mientras esperamos un "sí/no"
        self.al_recibir_archivo: Callable[[Path, bool], str] | None = None   # Jarvis lo abre en el portátil
        self.para_redes: Callable[[Path, str], str | None] | None = None     # Nexus: publicarlo en las redes
        self.al_boton: Callable[[str], str] | None = None                    # Nexus: «Aprobar» / «Corregir»
        self.al_corregir: Callable[[str, str], str] | None = None            # Nexus: el texto de la corrección
        self.corrigiendo: tuple[str, float] | None = None                    # (lote, desde) esperando el texto
        # 10/12/2026: buzón de salida. Si el portátil se queda sin red (cortes de DNS por la mañana), lo que no se
        # pudo mandar se guarda y se reintenta cada minuto durante 24 h, en orden.
        self._pendientes: list[tuple[float, str, tuple]] = []
        self._cerrojo_pend = threading.Lock()

    @property
    def activo(self) -> bool:
        return bool(self.token)

    # ---------- API
    def _api(self, metodo: str, datos: dict | None = None, timeout: int = 20) -> dict:
        url = f"https://api.telegram.org/bot{self.token}/{metodo}"
        cuerpo = urllib.parse.urlencode(datos).encode() if datos else None
        with urllib.request.urlopen(urllib.request.Request(url, data=cuerpo), timeout=timeout) as r:
            return json.load(r)

    def _anotar(self, quien: str, texto: str) -> None:
        """30/11/2026: lo que Athena le manda a Dani (y los archivos que él envía) pasa al hilo de la conversación,
        para que «que salga antes», «guárdalas» o «súbelo» se entiendan por lo último que se dijo."""
        f = getattr(self, "al_anotar", None)
        if f and texto:
            try:
                f(quien, texto)
            except Exception:
                pass

    def enviar(self, texto: str, chat: int | None = None) -> None:
        texto = con_nombre(texto)
        chat = chat or self.dueno
        if not (self.activo and chat):
            return
        self._anotar("assistant", texto)
        try:
            self._api("sendMessage", {"chat_id": chat, "text": texto[:4000]})
        except Exception as e:
            self.log(f"telegram: no se pudo enviar ({type(e).__name__}); queda en el buzón para reintentar")
            self._encolar("texto", (texto, chat))

    def _encolar(self, tipo: str, args: tuple) -> None:
        with self._cerrojo_pend:
            if len(self._pendientes) < 200:
                self._pendientes.append((time.time(), tipo, args))

    def _reenviar(self) -> None:
        """Hilo del buzón de salida: reintenta lo que no salió (texto, vídeo, foto) cuando vuelve la red."""
        while True:
            time.sleep(60)
            with self._cerrojo_pend:
                lote, self._pendientes = self._pendientes, []
            fallan = []
            for i, (t, tipo, args) in enumerate(lote):
                if time.time() - t > 86400:
                    continue
                try:
                    if tipo == "texto":
                        self._api("sendMessage", {"chat_id": args[1] or self.dueno, "text": args[0][:4000]})
                    elif tipo == "video":
                        if not self._subir("sendVideo", "video", *args):
                            raise OSError("vídeo")
                    elif tipo == "foto":
                        if not self._subir("sendPhoto", "photo", *args):
                            raise OSError("foto")
                except Exception:
                    fallan = lote[i:]                      # sigue sin red: se conserva el orden
                    break
            if fallan:
                with self._cerrojo_pend:
                    self._pendientes = fallan + self._pendientes
            elif lote:
                self.log(f"telegram: buzón vaciado ({len(lote)} mensajes que no habían salido)")

    def _subir(self, metodo: str, campo: str, ruta: str, pie: str = "", botones=None) -> bool:
        if not Path(ruta).exists():
            return True                                    # el archivo ya no está: no se reintenta
        frontera = uuid.uuid4().hex
        partes = []
        campos = [("chat_id", str(self.dueno)), ("caption", pie[:1000])]
        if metodo == "sendVideo":
            campos.append(("supports_streaming", "true"))
        if botones:
            campos.append(("reply_markup", self._teclado(botones)))
        for nombre, valor in campos:
            partes.append(f'--{frontera}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'.encode())
        tipo_mime = "video/mp4" if campo == "video" else f'image/{"png" if ruta.endswith(".png") else "jpeg"}'
        partes.append(f'--{frontera}\r\nContent-Disposition: form-data; name="{campo}"; filename="{Path(ruta).name}"\r\n'
                      f'Content-Type: {tipo_mime}\r\n\r\n'.encode() + Path(ruta).read_bytes() + b"\r\n")
        partes.append(f"--{frontera}--\r\n".encode())
        req = urllib.request.Request(f"https://api.telegram.org/bot{self.token}/{metodo}", data=b"".join(partes),
                                     headers={"Content-Type": f"multipart/form-data; boundary={frontera}"})
        try:
            urllib.request.urlopen(req, timeout=180).read()
            return True
        except Exception:
            return False

    @staticmethod
    def _teclado(botones: list[tuple[str, str]] | None) -> str:
        return json.dumps({"inline_keyboard": [[{"text": t, "callback_data": d} for t, d in botones]]}) if botones else ""

    def enviar_video(self, ruta: str, pie: str = "", botones: list[tuple[str, str]] | None = None) -> bool:
        """Vídeo que se ve dentro de Telegram (hasta 50 MB), con botones opcionales debajo."""
        if not (self.activo and self.dueno):
            return False
        self._anotar("assistant", "[te he mandado un vídeo] " + (pie or ""))
        frontera = uuid.uuid4().hex
        partes = []
        campos = [("chat_id", str(self.dueno)), ("caption", pie[:1000]), ("supports_streaming", "true")]
        if botones:
            campos.append(("reply_markup", self._teclado(botones)))
        for nombre, valor in campos:
            partes.append(f'--{frontera}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'.encode())
        partes.append(f'--{frontera}\r\nContent-Disposition: form-data; name="video"; filename="{Path(ruta).name}"\r\n'
                      f'Content-Type: video/mp4\r\n\r\n'.encode() + Path(ruta).read_bytes() + b"\r\n")
        partes.append(f"--{frontera}--\r\n".encode())
        req = urllib.request.Request(f"https://api.telegram.org/bot{self.token}/sendVideo", data=b"".join(partes),
                                     headers={"Content-Type": f"multipart/form-data; boundary={frontera}"})
        try:
            urllib.request.urlopen(req, timeout=180).read()
            return True
        except Exception as e:
            self.log(f"telegram: no se pudo enviar el vídeo ({type(e).__name__}); queda en el buzón")
            if isinstance(e, (urllib.error.URLError, TimeoutError, OSError)) and not isinstance(e, urllib.error.HTTPError):
                self._encolar("video", (ruta, pie, botones))
            return False

    def enviar_foto(self, ruta: str, pie: str = "", botones: list[tuple[str, str]] | None = None) -> None:
        if not (self.activo and self.dueno):
            return
        self._anotar("assistant", "[te he mandado una foto] " + (pie or ""))
        frontera = uuid.uuid4().hex
        datos = Path(ruta).read_bytes()
        partes = []
        campos = [("chat_id", str(self.dueno)), ("caption", pie[:1024])]
        if botones:
            campos.append(("reply_markup", self._teclado(botones)))
        for nombre, valor in campos:
            partes.append(f'--{frontera}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'.encode())
        partes.append(f'--{frontera}\r\nContent-Disposition: form-data; name="photo"; filename="{Path(ruta).name}"\r\n'
                      f'Content-Type: image/{"png" if ruta.endswith(".png") else "jpeg"}\r\n\r\n'.encode() + datos + b"\r\n")
        partes.append(f"--{frontera}--\r\n".encode())
        req = urllib.request.Request(f"https://api.telegram.org/bot{self.token}/sendPhoto", data=b"".join(partes),
                                     headers={"Content-Type": f"multipart/form-data; boundary={frontera}"})
        try:
            urllib.request.urlopen(req, timeout=60).read()
        except Exception as e:
            self.log(f"telegram: no se pudo enviar la foto ({type(e).__name__}); queda en el buzón")
            if isinstance(e, (urllib.error.URLError, TimeoutError, OSError)) and not isinstance(e, urllib.error.HTTPError):
                self._encolar("foto", (ruta, pie, botones))

    def enviar_documento(self, ruta: str, pie: str = "") -> bool:
        """Manda cualquier archivo (PDF, Word, zip…) al móvil. Telegram admite hasta 50 MB."""
        if not (self.activo and self.dueno):
            return False
        frontera = uuid.uuid4().hex
        partes = []
        for nombre, valor in (("chat_id", str(self.dueno)), ("caption", pie[:1000])):
            partes.append(f'--{frontera}\r\nContent-Disposition: form-data; name="{nombre}"\r\n\r\n{valor}\r\n'.encode())
        nombre_arch = Path(ruta).name.replace('"', "")
        partes.append(f'--{frontera}\r\nContent-Disposition: form-data; name="document"; filename="{nombre_arch}"\r\n'
                      f'Content-Type: application/octet-stream\r\n\r\n'.encode() + Path(ruta).read_bytes() + b"\r\n")
        partes.append(f"--{frontera}--\r\n".encode())
        req = urllib.request.Request(f"https://api.telegram.org/bot{self.token}/sendDocument", data=b"".join(partes),
                                     headers={"Content-Type": f"multipart/form-data; boundary={frontera}"})
        try:
            urllib.request.urlopen(req, timeout=180).read()
            return True
        except Exception as e:
            self.log(f"telegram: no se pudo enviar el archivo ({type(e).__name__})")
            return False

    def _descargar(self, file_id: str, carpeta: Path | None = None, nombre: str | None = None) -> Path:
        info = self._api("getFile", {"file_id": file_id})["result"]
        carpeta = carpeta or TMP
        carpeta.mkdir(parents=True, exist_ok=True)
        sufijo = Path(info["file_path"]).suffix or ".oga"
        destino = carpeta / (nombre or f"tg_{file_id[-12:]}{sufijo}")
        if destino.exists() and nombre:                 # no machacar un archivo con el mismo nombre
            destino = carpeta / f"{destino.stem}_{int(time.time())}{destino.suffix}"
        with urllib.request.urlopen(f"https://api.telegram.org/file/bot{self.token}/{info['file_path']}", timeout=60) as r:
            destino.write_bytes(r.read())
        return destino

    # ---------- confirmaciones ("¿apago el ordenador?")
    def preguntar_si(self, accion: str, espera: float = 90, pregunta: str | None = None) -> bool:
        self.respuestas = queue.Queue()
        self.enviar((pregunta or f"Voy a {accion}. ¿Lo confirmas?") + " Responde «sí» o «no».")
        try:
            resp = self.respuestas.get(timeout=espera).strip().lower()
        except queue.Empty:
            self.enviar("Sin respuesta: no hago nada.")
            return False
        finally:
            self.respuestas = None
        return resp.strip(" .!¡") in ("sí", "si", "s", "vale", "confirmo", "adelante", "hazlo", "ok", "yes", "👍")

    # ---------- bucles
    def arrancar(self) -> None:
        if not self.activo:
            return
        threading.Thread(target=self._sondear, daemon=True).start()
        threading.Thread(target=self._trabajar, daemon=True).start()
        threading.Thread(target=self._reenviar, daemon=True).start()
        if self.dueno:
            self.enviar("🟢 Jarvis en línea.")
        else:
            self.codigo = f"{random.randint(1000, 9999)}"
            self.log(f"telegram: sin vincular. Código de vinculación: {self.codigo}")

    def anunciar_codigo(self) -> None:
        """Se llama después del saludo: dice el código en voz alta (solo hasta que se vincula)."""
        if self.activo and not self.dueno and self.codigo:
            cifras = " ".join(self.codigo)
            self.decir(f"Telegram está listo para vincularse. Envía a tu bot el código {cifras}.")

    def _sondear(self) -> None:
        espera = 5
        while True:
            try:
                r = self._api("getUpdates", {"offset": self.offset, "timeout": 50,
                                             "allowed_updates": json.dumps(["message", "callback_query"])}, timeout=65)
                espera = 5
                for upd in r.get("result", []):
                    self.offset = upd["update_id"] + 1
                    if upd.get("callback_query"):
                        self._boton(upd["callback_query"])
                    else:
                        self._recibir(upd.get("message") or {})
            except urllib.error.HTTPError as e:
                if e.code == 401:
                    self.log("telegram: el token no es válido. Revisa ~/jarvis/telegram.json")
                    return
                time.sleep(espera)
                espera = min(espera * 2, 60)     # tras un corte, como mucho 1 minuto
            except Exception:
                time.sleep(espera)                       # sin internet: reintenta con calma
                espera = min(espera * 2, 60)     # tras un corte, como mucho 1 minuto

    def _boton(self, cb: dict) -> None:
        """Un botón pulsado bajo un mensaje (Aprobar / Corregir). Solo cuenta si es del dueño."""
        msg = cb.get("message") or {}
        try:
            self._api("answerCallbackQuery", {"callback_query_id": cb["id"]})
        except Exception:
            pass
        if (msg.get("chat") or {}).get("id") != self.dueno or not self.dueno:
            return
        try:                                            # quita los botones: que no se pulse dos veces
            self._api("editMessageReplyMarkup", {"chat_id": self.dueno, "message_id": msg.get("message_id"),
                                                 "reply_markup": json.dumps({"inline_keyboard": []})})
        except Exception:
            pass
        self.ordenes.put(("boton", cb.get("data") or ""))

    def _recibir(self, msg: dict) -> None:
        chat = (msg.get("chat") or {}).get("id")
        texto = (msg.get("text") or "").strip()
        if not chat:
            return
        if not self.dueno:                            # vinculación
            if self.codigo and texto == self.codigo:
                self.dueno = chat
                self.cfg["dueno"] = chat
                guardar_config(self.cfg)
                self.log(f"telegram: vinculado con el chat {chat}")
                self.enviar("✅ Vinculado. Ya puedes darme órdenes por aquí: escribe o manda una nota de voz.\n"
                            "Ejemplos: «qué recordatorios tengo», «cómo va el ordenador», «haz una captura», "
                            "«recuérdame en 20 minutos sacar la ropa», «apaga el ordenador».")
                self.decir("Telegram vinculado.", susurro=False)
            return
        if chat != self.dueno:
            return                                    # desconocidos: ni respuesta
        if "photo" in msg:                             # Telegram manda varios tamaños: el último es el mayor
            self.ordenes.put(("foto", (msg["photo"][-1]["file_id"], msg.get("caption", ""), None)))
            return
        if "document" in msg:
            d = msg["document"]
            self.ordenes.put(("documento", (d["file_id"], msg.get("caption", ""), d.get("file_name"))))
            return
        if "video" in msg:                             # clips (p. ej. de Xbox): Telegram solo deja bajar hasta 20 MB
            v, pie = msg["video"], msg.get("caption", "")
            nombre = v.get("file_name") or f"Video_{time.strftime('%Y-%m-%d_%H-%M-%S')}.mp4"
            if v.get("file_size", 0) > 20_000_000:
                self.enviar("Ese vídeo pasa de 20 MB y Telegram no me deja bajarlo. Pásalo por USB o a Descargas.")
                return
            self.ordenes.put(("documento", (v["file_id"], pie, nombre)))
            return
        if "voice" in msg or "audio" in msg:
            self.ordenes.put(("voz", (msg.get("voice") or msg.get("audio"))["file_id"]))
            return
        if not texto:
            return
        citada = msg.get("reply_to_message") or {}
        if citada.get("photo") and getattr(self, "retocar", None):   # contesta a una foto: «quítale el móvil»
            self.ordenes.put(("retoque", (citada["photo"][-1]["file_id"], citada.get("caption", ""), texto)))
            return
        if self.corrigiendo and time.time() - self.corrigiendo[1] < 1800 and not texto.startswith("/"):
            lote, self.corrigiendo = self.corrigiendo[0], None   # el siguiente texto es la corrección pedida
            self.ordenes.put(("correccion", (lote, texto)))
            return
        if self.respuestas is not None:               # estamos esperando un "sí/no"
            self.respuestas.put(texto)
            return
        self.ordenes.put(("texto", texto))

    CUENTAS_ASUKA = ("asukakamadoackerman", "hola.kamadoackermanasuka", "ucy6ou-kv1fzhiebtfss2pcw")

    def _bajar_enlace(self, url: str) -> tuple[str, str]:
        """Baja con yt-dlp un vídeo de TikTok/YouTube/Instagram SOLO si es de una cuenta de Asuka (lo suyo se puede
        republicar; lo de otros, no). Devuelve (ruta, "") o ("", motivo)."""
        import shutil
        import subprocess
        yt = str(Path.home() / "jarvis/venv/bin/yt-dlp")
        if not Path(yt).exists():
            yt = shutil.which("yt-dlp") or ""
        if not yt:
            return "", "falta yt-dlp en el portátil."
        try:
            info = subprocess.run([yt, "--no-playlist", "--print", "%(uploader_id)s|%(channel_id)s|%(uploader)s", url],
                                  capture_output=True, text=True, timeout=90).stdout.strip().lower()
        except Exception as e:
            return "", f"no puedo leer el enlace ({type(e).__name__})."
        if not info:
            return "", "el enlace no abre (¿es privado o lo han borrado?)."
        if not any(c in info for c in self.CUENTAS_ASUKA):
            return "", (f"ese vídeo es de otra cuenta ({info.split('|')[-1] or info.split('|')[0]}). Solo republico "
                        "vídeos de Asuka: lo de otros no se puede subir como suyo.")
        dest = Path.home() / "Descargas/Telegram"
        dest.mkdir(parents=True, exist_ok=True)
        plantilla = str(dest / f"enlace_{time.strftime('%Y%m%d-%H%M%S')}.%(ext)s")
        try:
            subprocess.run([yt, "--no-playlist", "-f", "mp4/bv*+ba/b", "--merge-output-format", "mp4", "-o", plantilla,
                            url], capture_output=True, text=True, timeout=300)
        except Exception as e:
            return "", f"no he podido bajarlo ({type(e).__name__})."
        hechos = sorted(dest.glob("enlace_*.mp4"), key=lambda p: p.stat().st_mtime)
        if not hechos or time.time() - hechos[-1].stat().st_mtime > 400:
            return "", "yt-dlp no ha dejado el vídeo."
        return str(hechos[-1]), ""

    def _trabajar(self) -> None:
        while True:
            tipo, valor = self.ordenes.get()
            try:
                if tipo in ("foto", "documento"):
                    file_id, pie, nombre = valor
                    es_foto = tipo == "foto" or (nombre or "").lower().endswith((".jpg", ".jpeg", ".png", ".webp"))
                    sub = "PICTURES" if es_foto else "DOWNLOAD"
                    carpeta = Path(subprocess.run(["xdg-user-dir", sub], capture_output=True, text=True).stdout.strip()
                                   or Path.home()) / "Telegram"
                    if tipo == "foto":
                        nombre = f"Foto_{time.strftime('%Y-%m-%d_%H-%M-%S')}.jpg"
                    ruta = self._descargar(file_id, carpeta, nombre)
                    self.log(f"telegram: recibido {ruta}")
                    import re as _re                     # foto + «quítale el móvil del café», «hazla hiperrealista»…
                    if es_foto and pie.strip() and getattr(self, "retocar", None) and _re.search(
                            r"(?i)\b(qu[ií]ta\w*|cambia\w*|hazla|haz que|retoca\w*|edita\w*|pon\w*|añade\w*|"
                            r"hiperrealista|realista|mejora\w*|arregla\w*|que sea|borra\w*|elimina\w*)\b", pie):
                        self.enviar("🎨 Me pongo con el retoque; tardo un par de minutos.")
                        self.enviar(self.retocar(ruta, "", pie.strip()) or "Hecho.")
                        continue
                    if pie.strip() and self.para_redes:      # «instagram», «todas», «xbox»… → lo publica Asuka
                        r = self.para_redes(ruta, pie.strip())
                        if r:
                            self.enviar("📥 " + r)
                            continue
                    self._ultimo_archivo = (ruta, time.time())   # por si luego escribe «súbelo a Instagram»
                    self._anotar("user", f"[te he enviado {'una foto' if es_foto else 'un vídeo'}: {ruta}]")
                    aviso = self.al_recibir_archivo(ruta, es_foto) if self.al_recibir_archivo else ""
                    self.enviar(f"📥 Guardado en {carpeta.parent.name}/Telegram/{ruta.name}. {aviso}".strip())
                    if pie.strip():                   # si la foto lleva texto, se trata como una orden
                        r = self.procesar(pie.strip())
                        self.enviar(r.get("texto") or "Hecho.")
                    continue
                if tipo == "boton":
                    r = self.al_boton(valor) if self.al_boton else ""
                    if r.startswith("corregir:"):
                        self.corrigiendo = (r.split(":", 1)[1], time.time())
                        self.enviar("✏️ ¿Qué cambio? Escríbemelo o mándame una nota de voz (p. ej. «cambia el texto, "
                                    "más corto», «quítale la taza de la foto» o «no lo publiques»).")
                    elif r:
                        self.enviar(r)
                    continue
                if tipo == "correccion":
                    lote, texto = valor
                    self.enviar("✏️ Me pongo con la corrección.")
                    self.enviar((self.al_corregir(lote, texto) if self.al_corregir else "") or "Hecho.")
                    continue
                if tipo == "retoque":
                    file_id, pie, texto = valor
                    carpeta = Path(subprocess.run(["xdg-user-dir", "PICTURES"], capture_output=True, text=True)
                                   .stdout.strip() or Path.home()) / "Telegram"
                    ruta = self._descargar(file_id, carpeta, f"Retoque_{time.strftime('%Y-%m-%d_%H-%M-%S')}.jpg")
                    self.log(f"telegram: retoque pedido sobre {ruta.name}: {texto[:120]}")
                    self.enviar("🎨 Me pongo con el retoque; tardo un par de minutos.")
                    self.enviar(self.retocar(ruta, pie, texto) or "Hecho.")
                    continue
                if tipo == "voz":
                    if not self.transcribir:
                        self.enviar("No puedo escuchar notas de voz ahora mismo.")
                        continue
                    ruta = self._descargar(valor)
                    texto = self.transcribir(str(ruta)).strip()
                    self.log(f"telegram: nota de voz → {texto!r}")
                    ruta.unlink(missing_ok=True)
                    if not texto:
                        self.enviar("No he entendido la nota de voz.")
                        continue
                    self.enviar(f"🎤 «{texto}»")
                    if self.corrigiendo and time.time() - self.corrigiendo[1] < 1800 and self.al_corregir:
                        lote, self.corrigiendo = self.corrigiendo[0], None
                        self.enviar("✏️ Me pongo con la corrección.")
                        self.enviar(self.al_corregir(lote, texto) or "Hecho.")
                        continue
                else:
                    texto = valor
                # 30/11/2026: Dani pega un enlace de TikTok/YouTube/Instagram de Asuka y luego «súbelo a…»: antes se
                # abría en el navegador y «súbelo» acababa subiendo el volumen. Ahora se guarda el enlace, y al pedir
                # que se suba se baja (solo si el vídeo es de las cuentas de Asuka) y va al mismo camino que un vídeo.
                m_url = re.search(r"https?://\S*(tiktok\.com|youtube\.com/shorts|youtu\.be|instagram\.com/(reel|p))\S*",
                                  texto, re.I)
                if m_url:
                    self._ultimo_enlace = (m_url.group(0), time.time())
                    resto = texto.replace(m_url.group(0), "").strip()
                    if not re.search(r"(?i)\b(s[uú]be|publica|pon|cuelga|redes|instagram|facebook|youtube|todas)\w*",
                                     resto):
                        self.enviar("🔗 Tengo el enlace. Dime «súbelo a Instagram y Facebook» (o «a todas») y lo bajo y "
                                    "lo publico. Solo vale para vídeos de las cuentas de Asuka.")
                        continue
                    texto = resto
                enl = getattr(self, "_ultimo_enlace", None)
                if (enl and self.para_redes and time.time() - enl[1] < 1800
                        and not (getattr(self, "_ultimo_archivo", None) and self._ultimo_archivo[1] > enl[1])
                        and re.search(r"(?i)\b(s[uú]bel[oa]s?|s[uú]be|publ[ií]ca\w*|p[oó]nl[oa]s?|c[uú]elga\w*|redes|"
                                      r"instagram|facebook|youtube|todas)\b", texto)):
                    self.enviar("⬇️ Bajo el vídeo del enlace…")
                    ruta, motivo = self._bajar_enlace(enl[0])
                    self._ultimo_enlace = None
                    if not ruta:
                        self.enviar("No lo he podido subir: " + motivo)
                        continue
                    self._ultimo_archivo = (ruta, time.time())
                    if not re.search(r"(?i)\b(instagram|facebook|youtube|tiktok|twitch|pinterest|todas|xbox)\b", texto):
                        texto = texto + " a todas"
                ult = getattr(self, "_ultimo_archivo", None)    # 27/11/2026: foto sin texto y luego «súbelo a…»
                if (ult and self.para_redes and time.time() - ult[1] < 1800 and len(texto) < 160
                        and re.search(r"(?i)\b(s[uú]bel[oa]s?|publ[ií]cal[oa]s?|p[oó]nl[oa]s?|c[uú]elgal[oa]s?|"
                                      r"instagram|facebook|youtube|tiktok|todas)\b", texto)
                        and re.search(r"(?i)\b(instagram|facebook|youtube|tiktok|twitch|pinterest|todas|redes|xbox)\b",
                                      texto)):
                    r2 = self.para_redes(ult[0], texto)
                    if r2:
                        self._ultimo_archivo = None
                        self.enviar("📥 " + r2)
                        continue
                if texto in ("/start", "/ayuda", "ayuda"):
                    self.enviar("Soy Jarvis. Escríbeme lo mismo que me dirías en voz alta (sin decir «Jarvis»).")
                    continue
                r = self.procesar(texto)
                if r.get("archivo") and str(r["archivo"]).lower().endswith((".png", ".jpg", ".jpeg")):
                    self.enviar_foto(r["archivo"], r.get("texto", ""))
                elif r.get("archivo") and Path(r["archivo"]).is_file():
                    if not self.enviar_documento(r["archivo"], r.get("texto", "")):
                        self.enviar(r.get("texto") or "Hecho.")
                else:
                    self.enviar(r.get("texto") or "Hecho.")
                if r.get("despues"):
                    time.sleep(1)
                    r["despues"]()
            except Exception as e:
                self.log(f"telegram: error procesando orden: {e!r}")
                self.enviar("Ha habido un error con esa orden.")
