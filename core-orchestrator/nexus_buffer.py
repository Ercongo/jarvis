"""
Buffer (13/12/2026): publicar en TikTok, Pinterest y Threads a través de Buffer, que ya tiene sus apps auditadas.

Por qué: TikTok no audita apps de uso propio («A utility tool to help upload contents to the account(s) you or your
team manages» no es aceptable), así que con nuestra app solo hay borradores. Buffer (plan gratis: 3 canales) publica
de verdad, con la marca de IA de TikTok (isAiGenerated). Pinterest seguía esperando su acceso estándar.

La clave la guarda Dani con  bash /tmp/guardar_clave_buffer.sh  en ~/.config/athena-buffer/clave (600). Nunca va
al registro ni a la IA.

API: GraphQL en https://api.buffer.com (Bearer). Los archivos se suben a https://uploads.buffer.com/uploads
(protocolo tus, una sola petición hasta 100 MB) y el post se crea con el id del archivo, en modo shareNow.
"""

from __future__ import annotations

import base64
import json
import time
import urllib.error
import urllib.request
from pathlib import Path

CLAVE = Path.home() / ".config/athena-buffer/clave"
CACHE = Path.home() / ".cache/athena_buffer_canales.json"
API = "https://api.buffer.com"
SUBIDAS = "https://uploads.buffer.com/uploads"
ENLACE_PIN = ""                                          # 01/01/2027: a dónde lleva cada pin (la web de Asuka)
SERVICIOS = ("tiktok", "pinterest", "threads")          # lo que Athena manda por Buffer (el resto va directo)


class ErrorBuffer(Exception):
    pass


def _clave() -> str:
    try:
        return CLAVE.read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def tiene_clave() -> bool:
    return bool(_clave())


def gql(consulta: str, variables: dict | None = None, timeout: float = 60) -> dict:
    datos = json.dumps({"query": consulta, "variables": variables or {}}).encode()
    req = urllib.request.Request(API, data=datos, method="POST", headers={
        "Authorization": f"Bearer {_clave()}", "Content-Type": "application/json", "User-Agent": "Athena/1.0"})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=timeout).read() or b"{}")
    except urllib.error.HTTPError as ex:
        cuerpo = ex.read().decode("utf-8", "replace")[:400]
        raise ErrorBuffer(f"HTTP {ex.code}: {cuerpo}") from None
    if r.get("errors"):
        raise ErrorBuffer("; ".join(e.get("message", "?") for e in r["errors"])[:400])
    return r.get("data") or {}


def _leer_cache() -> dict:
    try:
        return json.loads(CACHE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def canales(refrescar: bool = False) -> dict:
    """{"org": id, "canales": {servicio: {"id", "nombre", "desconectado"}}, "t": cuándo}. Se guarda 6 h."""
    c = _leer_cache()
    if not tiene_clave():
        return {}
    if c and not refrescar and time.time() - c.get("t", 0) < 6 * 3600:
        return c
    try:
        orgs = gql("{ account { organizations { id } } }")["account"]["organizations"]
        out = {"org": "", "canales": {}, "t": time.time()}
        for o in orgs:
            lista = gql("query($o: OrganizationId!) { channels(input: {organizationId: $o}) "
                        "{ id name displayName service isDisconnected isQueuePaused } }", {"o": o["id"]})["channels"]
            for ch in lista:
                s = str(ch.get("service", "")).lower()
                if s in SERVICIOS and s not in out["canales"]:
                    out["org"] = out["org"] or o["id"]
                    out["canales"][s] = {"id": ch["id"], "nombre": ch.get("displayName") or ch.get("name", ""),
                                         "desconectado": bool(ch.get("isDisconnected")), "org": o["id"]}
        pin = out["canales"].get("pinterest")
        if pin:                                            # tablero de los pines: el primero de la cuenta («Social»)
            try:
                b = gql("query($i: ChannelId!) { channel(input: {id: $i}) { metadata { ... on PinterestMetadata "
                        "{ boards { serviceId name } } } } }", {"i": pin["id"]})["channel"]["metadata"]["boards"]
                out["tablero"] = c.get("tablero") if c.get("tablero") in [x["serviceId"] for x in b] else \
                    (b[0]["serviceId"] if b else "")
            except Exception:
                out["tablero"] = c.get("tablero", "")
        CACHE.parent.mkdir(parents=True, exist_ok=True)
        CACHE.write_text(json.dumps(out), encoding="utf-8")
        return out
    except Exception:
        return c                                           # sin red: lo último que se supo


def conectadas() -> list[str]:
    return [s for s, v in (canales().get("canales") or {}).items() if not v.get("desconectado")]


def _subir(ruta: Path, org: str) -> str:
    """Sube el archivo a Buffer y devuelve el id del recurso, esperando a que esté listo."""
    datos = ruta.read_bytes()
    if len(datos) > 100 * 1024 ** 2:
        raise ErrorBuffer("archivo de más de 100 MB")
    b64 = lambda s: base64.b64encode(s.encode()).decode()
    req = urllib.request.Request(SUBIDAS, data=datos, method="POST", headers={
        "Authorization": f"Bearer {_clave()}", "Tus-Resumable": "1.0.0",
        "Content-Type": "application/offset+octet-stream", "Upload-Length": str(len(datos)),
        "Upload-Metadata": f"filename {b64(ruta.name)},organizationId {b64(org)}", "User-Agent": "Athena/1.0"})
    try:
        r = json.loads(urllib.request.urlopen(req, timeout=600).read() or b"{}")
    except urllib.error.HTTPError as ex:
        raise ErrorBuffer(f"subida HTTP {ex.code}: {ex.read().decode('utf-8', 'replace')[:300]}") from None
    aid, estado = r.get("id"), r.get("status", "ready")
    if not aid:
        raise ErrorBuffer(f"subida sin id: {str(r)[:200]}")
    espera = 5
    for _ in range(12):
        if estado == "ready":
            return aid
        if estado == "failed":
            raise ErrorBuffer("Buffer no pudo procesar el archivo")
        time.sleep(espera)
        espera = min(espera * 2, 60)
        d = gql("query($o: OrganizationId!, $i: [AssetId!]!) { assets(input: {organizationId: $o, ids: $i}) "
                "{ edges { node { id status } } } }", {"o": org, "i": [aid]})
        nodos = [e["node"] for e in d["assets"]["edges"]]
        estado = nodos[0]["status"] if nodos else estado
    raise ErrorBuffer("Buffer tarda demasiado en procesar el archivo")


def _tablero_pinterest() -> str:
    """El tablero de Pinterest donde van los pines: el que se ponga en la caché ('tablero') o el primero que dé Buffer."""
    c = _leer_cache()
    return c.get("tablero", "")


def publicar(servicio: str, tipo: str, ruta: Path, texto: str, titulo: str = "", extra: list[Path] | None = None) -> dict:
    """Publica ya (shareNow) en el canal de Buffer del servicio. Devuelve {"id", "url", "modo": "buffer"}."""
    info = canales()
    ch = (info.get("canales") or {}).get(servicio)
    if not ch:
        raise ErrorBuffer(f"{servicio} no está conectado en Buffer")
    org = ch.get("org") or info.get("org")
    rutas = [Path(ruta)] + [Path(x) for x in (extra or [])]
    es_video = tipo == "video" or Path(ruta).suffix.lower() in (".mp4", ".mov")
    if servicio == "tiktok" and not es_video:              # el modo foto de TikTok es vertical 9:16
        try:
            from nexus_publicar import _vertical
            rutas = [_vertical(r) for r in rutas]
        except Exception:
            pass
    activos = []
    for r in (rutas[:1] if es_video else rutas[:10]):
        aid = _subir(r, org)
        activos.append({"video": {"id": aid}} if es_video else {"image": {"id": aid}})
    meta: dict = {}
    if servicio == "tiktok":
        meta = {"tiktok": {"isAiGenerated": True, **({"title": titulo[:90]} if titulo and not es_video else {})}}
        texto = texto[:2200]
    elif servicio == "pinterest":
        p = {"title": (titulo or texto.split("\n")[0])[:100]}
        if _tablero_pinterest():
            p["boardServiceId"] = _tablero_pinterest()
        if ENLACE_PIN:
            p["url"] = ENLACE_PIN
        meta = {"pinterest": p}
        texto = texto[:500]
    elif servicio == "threads":
        texto = texto[:500]
    entrada = {"channelId": ch["id"], "text": texto, "schedulingType": "automatic", "mode": "shareNow",
               "assets": activos, "aiAssisted": True}
    if meta:
        entrada["metadata"] = meta
    d = gql("mutation($i: CreatePostInput!) { createPost(input: $i) { "
            "... on PostActionSuccess { post { id } } ... on MutationError { message } } }", {"i": entrada}, timeout=120)
    r = d.get("createPost") or {}
    if r.get("message"):
        raise ErrorBuffer(r["message"][:300])
    pid = (r.get("post") or {}).get("id", "")
    if not pid:
        raise ErrorBuffer(f"Buffer no devolvió el post: {str(r)[:200]}")
    return _esperar(pid)


def _esperar(pid: str, minutos: float = 5) -> dict:
    """Espera a que Buffer lo mande a la red: «sent» con su enlace, o «error» con el motivo."""
    fin, url, estado = time.time() + minutos * 60, "", "sending"
    while time.time() < fin:
        time.sleep(20)
        try:
            p = gql("query($i: PostId!) { post(input: {id: $i}) { status externalLink error { message } } }",
                    {"i": pid})["post"]
        except Exception:
            continue
        estado, url = str(p.get("status") or ""), p.get("externalLink") or ""
        if estado == "error":
            raise ErrorBuffer(((p.get("error") or {}).get("message") or "error al publicar")[:300])
        if estado == "sent":
            break
    return {"id": pid, "url": url, "modo": "buffer", "estado": estado}


def estado_texto() -> str:
    if not tiene_clave():
        return "Buffer: sin clave (bash /tmp/guardar_clave_buffer.sh)."
    c = canales(refrescar=True)
    if not c.get("canales"):
        return "Buffer: la clave no responde o no hay canales de TikTok, Pinterest o Threads."
    return "Buffer: " + ", ".join(f"{s} ({v['nombre']}{', DESCONECTADO' if v['desconectado'] else ''})"
                                  for s, v in c["canales"].items())


def metricas(dias: int = 30) -> list[dict]:
    """13/12/2026: estadísticas de lo publicado por Buffer (TikTok, Pinterest, Threads), para que Athena aprenda qué
    funciona en cada red igual que en Instagram. Cada fila: red, fecha, hora, texto, url y las métricas que dé la red."""
    import datetime as _dt
    info = canales()
    if not info.get("canales"):
        return []
    ids = {v["id"]: s for s, v in info["canales"].items()}
    desde = (_dt.datetime.utcnow() - _dt.timedelta(days=dias)).strftime("%Y-%m-%dT%H:%M:%SZ")
    out, despues = [], None
    for _ in range(6):                                     # hasta 300 posts
        d = gql("query($o: OrganizationId!, $c: [ChannelId!], $d: DateTime, $a: String) { posts(first: 50, after: $a, "
                "input: {organizationId: $o, filter: {channelIds: $c, status: [sent], dueAt: {start: $d}}}) "
                "{ edges { node { id channelId text sentAt externalLink metrics { type value } } } "
                "pageInfo { hasNextPage endCursor } } }",
                {"o": info["org"], "c": list(ids), "d": desde, "a": despues})["posts"]
        for e in d.get("edges", []):
            n = e["node"]
            m = {x["type"]: x["value"] for x in (n.get("metrics") or []) if x.get("value") is not None}
            fecha = (n.get("sentAt") or "")[:16].replace("T", " ")
            hora = ""
            try:
                hora = _dt.datetime.strptime(fecha, "%Y-%m-%d %H:%M").replace(
                    tzinfo=_dt.timezone.utc).astimezone().strftime("%H")
            except ValueError:
                pass
            vistas = m.get("views") or m.get("impressions") or m.get("reach") or 0
            out.append({"red": ids.get(n["channelId"], "?"), "id": n["id"], "fecha": fecha, "hora": hora,
                        "texto": (n.get("text") or "")[:200], "url": n.get("externalLink") or "", "metricas": m,
                        "puntos": vistas + 3 * (m.get("shares") or 0) + 3 * (m.get("saves") or 0)
                        + 2 * (m.get("comments") or 0) + (m.get("likes") or m.get("reactions") or 0)})
        pi = d.get("pageInfo") or {}
        if not pi.get("hasNextPage"):
            break
        despues = pi.get("endCursor")
    return out
