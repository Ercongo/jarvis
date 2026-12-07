"""
TikTok por la API oficial (Content Posting API), sin cookies ni automatizar la web (6/12/2026).

Dos maneras de subir, según lo que permita la app de desarrollador de Dani:
  «borrador» (por defecto, scope video.upload): el vídeo llega a la BANDEJA de TikTok de Asuka como borrador; Dani
             toca la notificación, pega el texto que Athena le manda por Telegram y publica. Sale PÚBLICO aunque la
             app no esté auditada.
  «directo»  (scope video.publish): se publica solo. Mientras TikTok no audite la app, TikTok lo deja en «Solo yo»
             (privado); tras la auditoría, público. Lleva la etiqueta oficial de «contenido generado por IA».

Puesta en marcha (una vez, la hace Dani: cuenta y condiciones son suyas):
  1. developers.tiktok.com → Manage apps → Connect an app (tipo «Other»). Plataforma: Desktop. Productos: «Login Kit»
     y «Content Posting API» (con Direct Post activado). Scopes: user.info.basic, video.upload, video.publish. Redirect
     URI (Login Kit → Desktop): http://localhost:8768/tiktok/  En «Sandbox», la cuenta de Asuka como «Target user».
  2. Mandar a Athena por Telegram:  clave de tiktok <Client key> <Client secret>
  3. Decir «nexus, conecta tiktok»: se abre la página de TikTok en el portátil, Dani da permiso y listo.
     (Si la autoriza en otro aparato, la página final no carga: copiar su dirección y mandarla por Telegram:
      «código de tiktok <dirección>».)
Las claves y el permiso se guardan en ~/jarvis/tiktok.json (solo lectura para el usuario).
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

try:
    from perfil import SECRETOS
except Exception:                                          # pruebas fuera de Athena
    SECRETOS = Path.home() / "jarvis"

CONF = Path(SECRETOS) / "tiktok.json"
API = "https://open.tiktokapis.com/v2"
AUTORIZAR = "https://www.tiktok.com/v2/auth/authorize/"
PUERTO = 8768
REDIRECCION = f"http://localhost:{PUERTO}/tiktok/"
SCOPES = "user.info.basic,video.upload,video.publish"


class ErrorTikTok(RuntimeError):
    pass


def leer() -> dict:
    try:
        return json.loads(CONF.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _guardar(d: dict) -> None:
    CONF.parent.mkdir(parents=True, exist_ok=True)
    CONF.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    CONF.chmod(0o600)


def guardar_app(client_key: str, client_secret: str) -> None:
    d = leer()
    d.update(client_key=client_key.strip(), client_secret=client_secret.strip())
    _guardar(d)


def tiene_app() -> bool:
    d = leer()
    return bool(d.get("client_key") and d.get("client_secret"))


def conectado() -> bool:
    d = leer()
    return bool(d.get("refresh_token") and d.get("refresh_expira", 0) > time.time())


def modo() -> str:
    return leer().get("modo", "borrador")


def poner_modo(m: str) -> None:
    d = leer()
    d["modo"] = "directo" if m == "directo" else "borrador"
    _guardar(d)


def _post(url: str, datos: dict | bytes, cab: dict | None = None, form: bool = False, timeout: float = 60) -> dict:
    if form:
        cuerpo = urllib.parse.urlencode(datos).encode()
        cabeceras = {"Content-Type": "application/x-www-form-urlencoded"}
    else:
        cuerpo = json.dumps(datos).encode()
        cabeceras = {"Content-Type": "application/json; charset=UTF-8"}
    cabeceras.update(cab or {})
    req = urllib.request.Request(url, data=cuerpo, method="POST", headers=cabeceras)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        texto = e.read()[:600].decode("utf-8", "ignore")
        try:
            j = json.loads(texto)
            err = j.get("error") or {}
            texto = (err.get("code", "") + ": " + err.get("message", "")) if isinstance(err, dict) else str(j)
        except ValueError:
            pass
        raise ErrorTikTok(f"HTTP {e.code}: {texto}") from None


# ------------------------------------------------------------------------------------------------ permiso (OAuth)
def url_permiso() -> str:
    d = leer()
    if not tiene_app():
        raise ErrorTikTok("faltan las claves de la app: «clave de tiktok <Client key> <Client secret>»")
    d["estado_oauth"] = secrets.token_urlsafe(16)
    # 7/12/2026: la app es de tipo Escritorio (lo único que admite localhost) y eso exige PKCE. TikTok documenta el
    # «code_challenge» como SHA-256 en hexadecimal; si lo rechazara, se pasa al estándar (base64url) y se reintenta.
    d["pkce"] = secrets.token_urlsafe(48)[:64]
    huella = hashlib.sha256(d["pkce"].encode()).digest()
    reto = (base64.urlsafe_b64encode(huella).rstrip(b"=").decode() if d.get("pkce_modo") == "b64"
            else huella.hex())
    _guardar(d)
    return AUTORIZAR + "?" + urllib.parse.urlencode({
        "client_key": d["client_key"], "scope": SCOPES, "response_type": "code",
        "redirect_uri": REDIRECCION, "state": d["estado_oauth"],
        "code_challenge": reto, "code_challenge_method": "S256"})


def _apuntar_token(r: dict) -> None:
    if "access_token" not in r:
        raise ErrorTikTok(f"TikTok no ha dado el permiso: {str(r)[:200]}")
    d = leer()
    d.update(access_token=r["access_token"], refresh_token=r.get("refresh_token", d.get("refresh_token", "")),
             open_id=r.get("open_id", d.get("open_id", "")), scope=r.get("scope", ""),
             expira=time.time() + int(r.get("expires_in", 86400)) - 120,
             refresh_expira=time.time() + int(r.get("refresh_expires_in", 31536000)) - 3600)
    _guardar(d)


def canjear(codigo_o_url: str) -> str:
    """El código que TikTok pone en la dirección de vuelta (o la dirección entera) → permiso guardado."""
    d = leer()
    texto = codigo_o_url.strip()
    if "code=" in texto:
        q = urllib.parse.parse_qs(urllib.parse.urlparse(texto).query)
        if q.get("state", [""])[0] and q["state"][0] != d.get("estado_oauth"):
            raise ErrorTikTok("esa dirección no es de esta conexión (el «state» no coincide); vuelve a «conecta tiktok»")
        texto = q.get("code", [""])[0]
    if not texto:
        raise ErrorTikTok("no veo el código de TikTok")
    try:
        r = _post(f"{API}/oauth/token/", {"client_key": d["client_key"], "client_secret": d["client_secret"],
                                           "code": urllib.parse.unquote(texto), "grant_type": "authorization_code",
                                           "redirect_uri": REDIRECCION, "code_verifier": d.get("pkce", "")}, form=True)
        if "access_token" not in r and "verifier" in json.dumps(r).lower():
            raise ErrorTikTok(json.dumps(r)[:200])
    except ErrorTikTok as ex:
        if "verifier" in str(ex).lower() or "challenge" in str(ex).lower():
            d = leer()
            d["pkce_modo"] = "b64" if d.get("pkce_modo") != "b64" else "hex"
            _guardar(d)
            raise ErrorTikTok("TikTok no aceptó la comprobación PKCE; ya lo he ajustado: vuelve a decir "
                              "«nexus, conecta tiktok» y da permiso otra vez") from None
        raise
    _apuntar_token(r)
    return f"TikTok conectado (permisos: {leer().get('scope', '')})."


def esperar_permiso(avisar, segundos: int = 900) -> None:
    """Escucha en localhost:8768 la vuelta de TikTok (solo una vez, hasta 15 min) y canjea el código."""
    hecho = {"ok": False}

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def do_GET(self):
            if not self.path.startswith("/tiktok/"):
                self.send_error(404)
                return
            try:
                txt = canjear("http://localhost" + self.path)
                hecho["ok"] = True
            except Exception as ex:
                txt = f"No ha funcionado: {ex}"
            cuerpo = f"<html><meta charset='utf-8'><body style='font-family:sans-serif'><h2>{txt}</h2>" \
                     "<p>Ya puedes cerrar esta pestaña.</p></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(cuerpo.encode())
            if avisar:
                avisar("Asuka: " + txt)

    def servir():
        try:
            srv = HTTPServer(("127.0.0.1", PUERTO), H)
        except OSError as ex:
            if avisar:
                avisar(f"Asuka: no puedo escuchar la vuelta de TikTok ({ex}). Cuando des permiso, mándame la "
                       "dirección de la página final: «código de tiktok <dirección>».")
            return
        srv.timeout = 5
        fin = time.time() + segundos
        while time.time() < fin and not hecho["ok"]:
            srv.handle_request()
        srv.server_close()

    threading.Thread(target=servir, daemon=True).start()


def _token() -> str:
    d = leer()
    if not d.get("refresh_token"):
        raise ErrorTikTok("TikTok sin conectar: «nexus, conecta tiktok»")
    if d.get("expira", 0) > time.time() + 60:
        return d["access_token"]
    r = _post(f"{API}/oauth/token/", {"client_key": d["client_key"], "client_secret": d["client_secret"],
                                       "grant_type": "refresh_token", "refresh_token": d["refresh_token"]}, form=True)
    _apuntar_token(r)
    return leer()["access_token"]


# ------------------------------------------------------------------------------------------------ subir
def _creador(tok: str) -> dict:
    r = _post(f"{API}/post/publish/creator_info/query/", {}, {"Authorization": f"Bearer {tok}"})
    return r.get("data") or {}


def _subir_archivo(url_subida: str, ruta: Path) -> None:
    datos = ruta.read_bytes()
    n = len(datos)
    req = urllib.request.Request(url_subida, data=datos, method="PUT", headers={
        "Content-Type": "video/mp4", "Content-Length": str(n), "Content-Range": f"bytes 0-{n - 1}/{n}"})
    try:
        with urllib.request.urlopen(req, timeout=600) as r:
            r.read()
    except urllib.error.HTTPError as e:
        raise ErrorTikTok(f"subida del vídeo: HTTP {e.code} {e.read()[:200]!r}") from None


def _esperar(tok: str, publish_id: str, minutos: float = 6) -> dict:
    fin = time.time() + minutos * 60
    ultimo = {}
    while time.time() < fin:
        time.sleep(8)
        ultimo = _post(f"{API}/post/publish/status/fetch/", {"publish_id": publish_id},
                       {"Authorization": f"Bearer {tok}"}).get("data") or {}
        st = ultimo.get("status", "")
        if st in ("PUBLISH_COMPLETE", "SEND_TO_USER_INBOX"):
            return ultimo
        if st == "FAILED":
            raise ErrorTikTok(f"TikTok rechazó el vídeo: {ultimo.get('fail_reason', 'sin motivo')}")
    return ultimo


def publicar(ruta: Path, texto: str, forzar_modo: str = "") -> dict:
    """Sube el vídeo. Devuelve {"modo", "estado", "publish_id", "privacidad", "url"}."""
    ruta = Path(ruta)
    if not ruta.exists():
        raise ErrorTikTok(f"no existe {ruta.name}")
    n = ruta.stat().st_size
    if n > 60 * 1024 ** 2:
        raise ErrorTikTok("vídeo de más de 60 MB: TikTok pide trocearlo; acórtalo o comprímelo")
    tok = _token()
    m = forzar_modo or modo()
    fuente = {"source": "FILE_UPLOAD", "video_size": n, "chunk_size": n, "total_chunk_count": 1}
    cab = {"Authorization": f"Bearer {tok}"}
    if m == "directo":
        info = _creador(tok)
        opciones = info.get("privacy_level_options") or ["SELF_ONLY"]
        privacidad = "PUBLIC_TO_EVERYONE" if "PUBLIC_TO_EVERYONE" in opciones else opciones[-1]
        try:
            r = _post(f"{API}/post/publish/video/init/", {
                "post_info": {"title": texto[:2200], "privacy_level": privacidad, "disable_comment": False,
                              "disable_duet": False, "disable_stitch": False, "is_aigc": True},
                "source_info": fuente}, cab)
        except ErrorTikTok as ex:
            if "unaudited_client_can_only_post_to_private_accounts" in str(ex):
                m = "borrador"                              # cuenta pública + app sin auditar: al borrador
            else:
                raise
        else:
            datos = r.get("data") or {}
            _subir_archivo(datos["upload_url"], ruta)
            st = _esperar(tok, datos["publish_id"])
            return {"modo": "directo", "estado": st.get("status", "PROCESANDO"), "publish_id": datos["publish_id"],
                    "privacidad": privacidad, "url": ""}
    r = _post(f"{API}/post/publish/inbox/video/init/", {"source_info": fuente}, cab)
    datos = r.get("data") or {}
    _subir_archivo(datos["upload_url"], ruta)
    st = _esperar(tok, datos["publish_id"])
    return {"modo": "borrador", "estado": st.get("status", "PROCESANDO"), "publish_id": datos["publish_id"],
            "privacidad": "", "url": ""}


def estado_texto() -> str:
    if not tiene_app():
        return ("TikTok aún sin conectar. Falta tu app gratuita de desarrollador (developers.tiktok.com) y mandarme "
                "«clave de tiktok <Client key> <Client secret>».")
    if not conectado():
        return "Tengo las claves de tu app de TikTok; falta el permiso: dime «nexus, conecta tiktok»."
    return f"TikTok conectado por la API oficial, en modo «{modo()}»."
