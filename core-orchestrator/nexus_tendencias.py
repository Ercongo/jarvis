"""Tendencias de TikTok en España (TikTok Creative Center) con Apify, dentro del crédito gratis (5 $/mes).

Actor «khadinakbar/tiktok-trending-hashtags-scraper»: no necesita cuenta de TikTok; cobra ~0,002 $ por hashtag
guardado. Una pasada semanal con todas las industrias son ~55 hashtags ≈ 0,11 $ (tope por ejecución: 0,30 $).
La clave va en ~/.config/athena-nexus/apify.json (600) y nunca se escribe en el registro.

    guardar_clave(token) · disponible() · tendencias(pais) → [{tag, vistas, posts, etapa, industria}]
"""
from __future__ import annotations

import json
import os
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

CONF = Path.home() / ".config/athena-nexus/apify.json"
ACTOR = "khadinakbar~tiktok-trending-hashtags-scraper"


def guardar_clave(token: str) -> None:
    CONF.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(CONF, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump({"token": token.strip()}, f)


def _token() -> str:
    try:
        return json.loads(CONF.read_text(encoding="utf-8")).get("token", "")
    except (OSError, ValueError):
        return ""


def disponible() -> bool:
    return bool(_token())


def comprobar() -> str:
    """Quién es la cuenta y cuánto crédito le queda este mes (sin mostrar la clave)."""
    req = urllib.request.Request("https://api.apify.com/v2/users/me/limits",
                                 headers={"Authorization": f"Bearer {_token()}"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            d = json.load(r).get("data", {})
    except urllib.error.HTTPError as e:
        return f"Apify no acepta esa clave (HTTP {e.code})."
    usado = (d.get("current") or {}).get("monthlyUsageUsd", 0)
    tope = (d.get("limits") or {}).get("maxMonthlyUsageUsd", 5)
    return f"Clave de Apify guardada: llevas {usado:.2f} $ de {tope:.0f} $ gratis este mes."


def tendencias(pais: str = "ES") -> list[dict]:
    entrada = {"country": pais, "timePeriod": "7", "allIndustryLists": True, "maxResults": 100}
    url = (f"https://api.apify.com/v2/acts/{ACTOR}/run-sync-get-dataset-items?"
           + urllib.parse.urlencode({"maxTotalChargeUsd": "0.30", "timeout": "280"}))
    req = urllib.request.Request(url, data=json.dumps(entrada).encode(), method="POST",
                                 headers={"Authorization": f"Bearer {_token()}", "Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=320) as r:
        filas = json.load(r)
    out = []
    for f in filas if isinstance(filas, list) else []:
        tag = str(f.get("hashtag_name") or "").lstrip("#").strip()
        if tag:
            out.append({"tag": tag, "vistas": f.get("video_views") or 0, "posts": f.get("post_count") or 0,
                        "etapa": f.get("trend_stage") or "", "industria": f.get("industry_name") or ""})
    return out


def google_es(maximo: int = 25) -> list[dict]:
    """Lo que más se busca hoy en España (Google Trends, RSS público, sin clave). [{"tema", "trafico", "noticia"}].
    6/12/2026: para elegir los temas virales de los vídeos de Asuka."""
    import re
    import xml.etree.ElementTree as ET
    req = urllib.request.Request("https://trends.google.com/trending/rss?geo=ES",
                                 headers={"User-Agent": "Mozilla/5.0 (X11; Linux x86_64)"})
    with urllib.request.urlopen(req, timeout=20) as r:
        raiz = ET.fromstring(r.read())
    ns = {"ht": "https://trends.google.com/trending/rss"}
    filas = []
    for it in raiz.iter("item"):
        tema = (it.findtext("title") or "").strip()
        trafico = (it.findtext("ht:approx_traffic", default="", namespaces=ns) or "").strip()
        noticia = (it.findtext("ht:news_item/ht:news_item_title", default="", namespaces=ns) or "").strip()
        if tema:
            n = int(re.sub(r"\D", "", trafico) or 0)
            filas.append({"tema": tema, "trafico": n, "noticia": noticia[:160]})
    return sorted(filas, key=lambda f: -f["trafico"])[:maximo]
