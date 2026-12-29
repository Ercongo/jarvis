#!/usr/bin/env python3
"""
Jarvis v2 — siempre escuchando, con interfaz holográfica y saludo al arrancar.

Cómo se usa: di "Jarvis, ¿qué hora es?" o solo "Jarvis" y espera el "¿Sí?".
Después de responder, durante unos segundos puedes seguir hablando sin repetir el nombre.

    python jarvis.py              # modo normal: escucha continua + voz + interfaz
    python jarvis.py --texto      # escribir por teclado (para probar sin micrófono)
    python jarvis.py --calibrar   # muestra el nivel del micrófono para ajustar la sensibilidad

La interfaz se ve en http://127.0.0.1:8765 (arrancar_jarvis.sh la abre a pantalla completa).

Variables de entorno opcionales:
    JARVIS_LLM           modelo de Ollama           (qwen2.5:1.5b)
    JARVIS_WHISPER       modelo de whisper          (base)
    JARVIS_BEAM          precisión de whisper       (1 = rápido)
    JARVIS_VOZ           ruta a una voz .onnx de Piper
    JARVIS_USUARIO       tu nombre, para el saludo  (vacío)
    JARVIS_SENSIBILIDAD  1.0 normal; más alto = hace falta hablar más fuerte
    JARVIS_SEGUIMIENTO   segundos para seguir hablando sin decir "Jarvis" (6; 0 = desactivado)
"""

from __future__ import annotations

import argparse
import collections
import datetime as dt
import difflib
import json
import os
import queue
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import numpy as np

# 29/12/2026: PyAV 15+ ya no acepta «metadata_errors» y faster-whisper 1.2.1 se lo sigue pasando al abrir un audio:
# la letra de los videoclips y los subtítulos fallaban («open() got an unexpected keyword argument»). Se quita aquí.
try:
    import av as _av
    _av_open = _av.open
    if not getattr(_av_open, "_athena", False):
        def _av_open_compat(*a, **k):
            k.pop("metadata_errors", None)
            return _av_open(*a, **k)
        _av_open_compat._athena = True
        _av.open = _av_open_compat
except Exception:
    pass

import perfil
from perfil import DATOS, INSTALACION, con_nombre
from sistema import Sistema, VOLUMEN_SUSURRO
from extras import Extras, memoria_para_ia, leer_memoria, guardar_memoria
from telegram_bot import Telegram
from camara import Camara
from frases import frase, variar
from mantenimiento import Mantenimiento
from archivos import Archivos
from calendario import Calendario, registrar_recordatorio
from cerebro import Cerebro, SinConexion
from saber import Saber
from nex import Nex
from ultimos import Ultimos, apuntar
from instalar import Instalar
from medios import Medios
from movil import Movil
from molestar import NoMolestar
from estudio import Estudio, guardar_clave as guardar_clave_estudio, comprobar_clave
from google_cuenta import CuentaGoogle, extraer_cliente
from google_calendario import SincronizadorCalendario
from correo import Correo
from vision import Vision
from oficina import Oficina
from tareas import Tareas
from creativo import Creativo
from aprendizaje import Aprendizaje, limpiar as limpiar_orden
from herramientas import Herramientas, guardar_config, leer_config, normalizar

BASE = DATOS
LOGS = BASE / "logs"
NOTAS = BASE / "notas" / "notas.md"
TMP = Path(tempfile.gettempdir()) / "jarvis"
UI_DIR = Path(__file__).resolve().parent / "ui"
PUERTO_UI = 8765

OLLAMA_URL = os.environ.get("OLLAMA_URL", "http://127.0.0.1:11434")
MODELO_LLM = os.environ.get("JARVIS_LLM", "qwen2.5:1.5b")
MODELO_WHISPER = os.environ.get("JARVIS_WHISPER", "base")
RESERVA_OLLAMA = "24h" if os.sysconf("SC_PAGE_SIZE") * os.sysconf("SC_PHYS_PAGES") >= 12 * 2**30 else "30m"
BEAM_WHISPER = int(os.environ.get("JARVIS_BEAM", "1"))
USUARIO = os.environ.get("JARVIS_USUARIO", "").strip()
SENSIBILIDAD = float(os.environ.get("JARVIS_SENSIBILIDAD", "1.0"))
SEGUIMIENTO = float(os.environ.get("JARVIS_SEGUIMIENTO", "6"))
INTERRUMPIR = os.environ.get("JARVIS_INTERRUMPIR", "1") != "0"   # «Athena, calla» mientras habla

RATE = 16000
FRAME = 480                 # 30 ms de audio por bloque
MAX_TURNOS = 4
OLVIDAR_CHARLA = 300        # tras 5 minutos sin charlar, empieza conversación nueva (no arrastra temas)

DIAS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]
MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio",
         "agosto", "septiembre", "octubre", "noviembre", "diciembre"]

NO_SE = "Eso todavía no lo sé hacer."
TIPOS_CEREBRO = {"evento", "recordatorio", "temporizador", "consultar", "borrar_evento", "dato", "ver", "orden"}

ORDENES_CONOCIDAS = (
    "PC: abre/cierra <programa, web o ventana>; abre la carpeta <x>; busca el archivo <x>; sube/baja el volumen; "
    "pon el volumen al <n>; habla en voz baja; hazme una foto; haz una captura; qué tiempo hace; dime las noticias; "
    "busca en internet <tema>; cómo va el ordenador; limpia el ordenador; vacía la papelera; actualiza el sistema; "
    "haz un chequeo; qué ocupa más espacio; toma nota <texto>; activa/desactiva la vigilancia; apaga/reinicia el ordenador. "
    "VÍDEO Y MÚSICA: busca en youtube <x>; pon en youtube <x> [en vlc]; pon el vídeo de <x>; abre tiktok; busca en "
    "tiktok <x>; pon tiktoks de <x>; abre el tiktok de <usuario>; pon música [de <artista o estilo>]; pon la canción "
    "<x>; pausa; sigue; para la música; siguiente; anterior. "
    "ARCHIVOS: crea una carpeta <x>; crea un word/pdf sobre <tema>; mándame el archivo <x>; borra el archivo <x>; "
    "mueve el archivo <x> a <carpeta>; renombra el archivo <x> a <y>; convierte <archivo> a pdf/word/csv; "
    "abre el excel/word/pdf/plano/presentación <x>; abre el último archivo descargado; cuáles son mis últimos documentos. "
    "OFICINA: crea un excel de <tema> con <columnas o datos>; añade al excel <x>: <datos>; <pregunta> del excel <x>; "
    "haz un gráfico del excel <x>; crea una presentación sobre <tema>; describe el plano <x>; dibuja un plano de "
    "<descripción con medidas>; une los pdf <a> y <b>; escanea este documento; extrae el texto del pdf <x>; "
    "añade al word <x>: <texto>; resume este excel. "
    "CALENDARIO Y CORREO: abre el calendario; mándame el calendario; sincroniza el calendario; conecta mi cuenta de "
    "Google; avísame/no me avises de los correos; marca los correos como leídos; pon el resumen de la mañana a las "
    "<hora>; activa/desactiva el resumen de la mañana; dame el resumen de la mañana. "
    "CREAR: crea una imagen de <x>; hazme un logo/fondo de pantalla de <x>; hazla <cambio>; ponla de fondo de "
    "pantalla; crea un vídeo sobre <tema> [sin voz] [con Kling/Pika/Luma/Runway o en CapCut/Clipchamp si lo nombra]; "
    "compón una canción <estilo> sobre <tema> [con voz de mujer/hombre] [con Suno/Udio/AI Make Song/Musicful/Treblo "
    "si lo nombra]; diseña <x> en Canva/Photopea; qué herramientas de creación tienes; con esa foto crea un vídeo; "
    "reproduce/abre/enséñame/mándame la canción/el vídeo/la foto/la imagen/el documento que has creado; "
    "cuando tengas la canción, reprodúcela. "
    "PROGRAMAS: instala <programa> (o el AppImage/deb que está en Descargas); qué programas me has instalado; "
    "desinstala <programa>. MÓVIL: dónde está mi móvil; cuánta batería tiene el móvil; manda la foto/el archivo al móvil; manda un sms a <persona>: <texto>; qué avisos tengo en el móvil; léeme los whatsapps; contesta a <persona>: <texto>; escribe a <persona> por whatsapp: <texto>. CONFIGURACIÓN: abre la configuración (cambiar nombre, voz, color, pantallas, cuentas). MODO: no me molestes [hasta las <hora>]; ya puedes hablar. "
    "SABER: investiga [a fondo] sobre <tema>; qué has investigado; olvida lo que investigaste de <tema>; aprende mis "
    "documentos; qué dicen mis documentos sobre <tema>; mantenme informado sobre <tema>; deja de seguir <tema>; "
    "qué hay de nuevo de mis temas; qué sabes de mí; olvida que <dato>; aprende sobre <tema> (internet + YouTube + "
    "GitHub); investiga en github/youtube/internet <tema>; busca en github <x>; háblame del primero; investiga el "
    "repositorio <propietario/nombre>; aprende de youtube <tema>; resume el vídeo <enlace>; ponlo en práctica; aplica lo "
    "que has aprendido sobre <tema>; instala el primero (de GitHub); aprende por tu cuenta; qué has aprendido por tu cuenta. "
    "NEX: encarga a Nex <tarea de varios pasos>; cuánto llevo gastado en Nex. "
    "OMNIROUTE (otras IA gratis cuando Groq se agota): estado de OmniRoute; prueba OmniRoute; usa OmniRoute para "
    "pensar; arranca OmniRoute; para OmniRoute; conecta <Gemini, Cerebras, Mistral, NVIDIA…> a OmniRoute. "
    "ACTUALIZACIONES: busca actualizaciones (del sistema); actualiza el sistema; busca actualizaciones del "
    "asistente; actualiza el asistente; qué versiones tienes. "
    "SONIDO: pon el sonido por el monitor / por los auriculares o altavoces auxiliares / por los altavoces del "
    "portátil; por dónde sale el sonido; revisa el audio (o «no se oye»). "
    "DATOS AL MOMENTO: cuándo es el próximo festivo; qué festivos hay en <mes>; es festivo mañana; a cuánto está el "
    "dólar; cuántos dólares son <n> euros; a cuánto está el bitcoin; cuánto cuesta la luz hoy; a qué hora es más barata "
    "la luz [mañana]; dónde está la gasolina/el diésel más barato [en <ciudad>]; qué tal está el aire; cuánto polen hay; "
    "a qué hora amanece/anochece; busca en la wikipedia <x>; dónde está la estación espacial; qué datos puedes consultar. "
    "IA LOCAL: abre/cierra el chat web (Open WebUI); crea una imagen en local de <x> (ComfyUI, sin internet); abre la "
    "caja de herramientas de linux (Linutil); qué herramientas de ia locales tienes. "
    "CASA (ALEXA): enciende/apaga la luz del <sitio>, el enchufe de <x>, el ventilador…; apaga todas las luces; pon la "
    "luz del <sitio> al <n> por ciento; qué dispositivos tiene alexa; dile a alexa que <x>; di por el echo que <x>; "
    "conecta/desconecta alexa. "
    "RADIO Y PÓDCAST: pon la radio / pon Cadena SER / pon los 40 [en el echo]; pon el pódcast <x>; pon el último "
    "episodio de <x>; busca pódcast de <tema>; para la radio. "
    "COPIAS: haz una copia de seguridad [en el disco usb]; cuándo fue la última copia. "
    "VENTANA: minimízate; vuelve; modo ventana. "
    "DISCO PORTÁTIL: prepara el disco portátil; actualiza el disco portátil; estado del disco portátil. "
    "RED: cómo va internet / test de velocidad. "
    "TAREAS (lista de Dani): añade la tarea <x> [para el <día>]; qué tareas tengo; hecha la tarea <número o nombre>; "
    "borra la tarea <número o nombre>; repaso semanal. "
    "DIAGRAMAS Y VÍDEOS ANIMADOS: haz un esquema/diagrama/mapa mental de <tema o proceso>; haz un vídeo animado sobre "
    "<tema> [sin voz]."
)

def _ordenes_fijas() -> list[str]:
    """Las órdenes de la lista que no llevan nada variable («dónde está mi móvil», «haz una captura»…)."""
    fijas = []
    for trozo in re.split(r"[;.]\s*", ORDENES_CONOCIDAS):
        trozo = re.sub(r"^[A-ZÁÉÍÓÚÑÜ][A-ZÁÉÍÓÚÑÜ ]{1,24}:\s*", "", trozo.strip())
        if trozo and not re.search(r"[<\[/(]", trozo) and len(trozo.split()) >= 2:
            fijas.append(normalizar(trozo))
    fijas = [f for f in fijas if f != "que sabes de mi"]     # esa la cuenta mejor el cerebro, que resume la memoria
    return fijas + ["abre la terminal", "abre terminal", "cierra la terminal", "abre la configuracion",
                    "que hora es", "que dia es hoy", "no me molestes", "sube el volumen", "baja el volumen"]


def corregir_oido(texto: str) -> str:
    """Lo que el oído suele entender mal y lía al resto: «Nessus» por Nexus, «Ponyotube» por pon en YouTube…"""
    t = re.sub(r"(?i)^\s*(nessus|nesus|nexo|nexos|next us|neksus|nexxus|lexus)\b[,.]?", "nexus,", texto)
    t = re.sub(r"(?i)\bpon(?:y|i|e)?o? ?tube\b|\bcon youtube\b", "pon en youtube", t)
    t = re.sub(r"(?i)^\s*(atenea|atenas|atena)\b[,.]?\s*", "", t)
    return t


def _nexus_directo(t: str) -> bool:
    try:
        from nexus import es_entrada_directa
        return es_entrada_directa(t)
    except Exception:
        return False


def es_orden_fija(texto: str) -> bool:
    t = normalizar(texto).strip(" .?¿!¡")
    if not t:
        return False
    if re.search(r"\bvoz (de asuka|de antes|anterior|normal|de siempre|original|de athena)\b", t):
        return True
    if re.search(r"\btareas?\b|\brepaso semanal\b|\bresumen de la semana\b", t):   # 17/12: secretaria
        return True
    # 30/11/2026: quejas sobre lo que crea Asuka, «revisa/elimina las fotos que no se parezcan» y «lora»: van directas
    # a Nexus (el cerebro las contestaba con frases vacías o lo confundía con la limpieza del ordenador)
    if (re.search(r"\b(pesim\w*|malisim\w*|horrible|fatal|cutre|no es realista|no son realistas|no se parece)\b", t)
            and re.search(r"\b(video ?clip|videos?|fotos?|imagen(es)?|clips?|cancion(es)?|reel|momento)\b", t)) \
            or (re.search(r"\b(revisa|elimina|borra|limpia|limpie|quita|aparta|repasa|descarta)\w*", t)
                and re.search(r"\b(fotos?|imagen(es)?|videos?|clips?|material)\b", t)
                and re.search(r"\b(asuka|parezca\w*|fallos?|errores)\b", t)) \
            or re.search(r"\btik ?tok\b.*\b(conecta\w*|codigo|modo|borrador|directo|estado)\b|\blora\b|\bsky ?reels?\b|\b(clips?|videos?)\b.*\btik ?tok\b|\binforme semanal\b|\bcupo\b.*\bkaggle\b", t):
        return True
    if re.search(r"\b(que|cuantos) analisis\b|\banalisis (tienes|guardados|hechos)\b|\brepositorios (analizados|que has analizado)\b"
                 r"|\bvoz (de|para|en) (los )?videos\b|\britmo diario\b|\b(foto|fotos) de (la )?(manana|tarde)\b"
                 r"|\bcancion(es)?\b.*\b(asuka|rap|rock|vikinga|himno|anime)\b", t):
        return True
    # lo que trabaja con sus archivos de oficina: las reglas de oficina son exactas (abren, suman y añaden de
    # verdad); el cerebro de reserva contestaba «no tengo el contenido» o se inventaba la suma
    if re.search(r"\b(excel|hoja de calculo|word|pdf|plano|presentacion|powerpoint|omni ?rout\w*|omniru\w*)\b", t) \
            or re.search(r"\b(usa|piensa con) (a )?groq\b", t) \
            or re.search(r"\b(apag|reinic)\w* (el |la )?(pc|ordenador|portatil|equipo)\b"
                         r"|\b(videos?|repositorios|tiktoks?)\b.*\b(aprend\w*|investig\w*)\b"
                         r"|\b(aprend\w*|investig\w*)\b.*\b(videos?|repositorios|tiktoks?)\b", t) \
            or re.search(r"\b(diagrama|esquema|mapa mental|mapa conceptual|organigrama|infografia|herramientas visuales)\b"
                         r"|\b(video|animacion)\b.*\b(animad\w*|explicativo|con texto|con animaciones)\b", t) \
            or re.search(r"\b(chat web|open ?web ?ui|comfy ?ui|linutil|winutil|caja de herramientas de linux)\b"
                         r"|\b(en local|sin internet)\b.*\b(imagen|foto|dibujo)\b|\b(imagen|foto|dibujo)\b.*\b(en local|sin internet)\b", t) \
            or re.search(r"\b(festivos?|bitcoin|ethereum|polen|wikipedia|estacion espacial|gasolineras?)\b"
                         r"|\b(precio|cuesta|barata|cara)\b.*\b(luz|diesel|gasoil|gasolina)\b|\ba cuanto esta el\b"
                         r"|\bcuant[oa]s \w+ son\b|\b(amanece|anochece|se pone el sol)\b|\bcalidad del aire\b", t) \
            or re.search(r"^(hablame|cuentame|explicame|instala|instalame|prueba|resume|resumeme)\w* (del?|el) "
                         r"(primero|primer|segundo|tercero|tercer|cuarto|quinto|ultimo)( video| repositorio)?$", t) \
            or re.search(r"\b(github|repositorio)\b|\b(ponlo|ponla|pon) en practica\b|\blo que (sabes|has aprendido)\b"
                         r"|\byoutube\b.*\b(resum\w*|aprend\w*|explica\w*)\b|\b(resum\w*|aprend\w*)\b.*\byoutube\b"
                         r"|\bresume\w* (el|los|este) videos?\b|\b(aprend\w*|investiga\w*) (tu solo|por tu cuenta|sola)\b", t) \
            or re.search(r"\bnexus\b", t) \
            or re.search(r"\b(obsidian|boveda)\b", t) \
            or re.search(r"github[. ]?com|\banalisis (de|del) |\banaliza\w* (el |este |ese )?repositorio\b", t) \
            or _nexus_directo(t) \
            or re.search(r"\b(asuka|azuka|azucar|azuca|asuca|askua)\b", t) \
            or re.search(r"\bultimos? videos?\b|\bvideos? (que has|creados?|hechos?)\b|\bvideo\b.*\b(pantalla|estoy viendo|"
                         r"se (esta )?reproduc\w*|reproduzco)\b", t) \
            or re.search(r"\b(captura|pantallazo)\b", t) \
            or re.search(r"\b(radio|emisora|podcast|pódcast|episodio)\b|^(pon|ponme|sintoniza)\w* (la )?(cadena ser|los ?40|"
                         r"la cope|cope|onda cero|rne|cadena dial|cadena 100|europa fm|kiss fm|rock fm|esradio)$|\bcopias? de seguridad\b|\b(ultima|cuantas) copias?\b"
                         r"|\b(velocidad|test)\b.*\b(internet|conexion|wifi|fibra)\b|\bcomo (va|anda) (el |la )?(internet|wifi|fibra)\b", t) \
            or re.search(r"\balexa\b|\b(por|en|del?) (el |los |las )?echos?\b|\bcamaras? (del?|de la) (salon|oficina|despertador)\b|^(quita|cierra)\w* (la )?camara$"
                         r"|^(enciende|prende|apaga|desconecta|pon|sube|baja)\w* (el |la |los |las |todas las )?"
                         r"(luz|luces|lampara|bombilla|enchufe|regleta|ventilador|calefactor|estufa|radiador|tira)\b"
                         r"|^(enciende|enciendeme|prende|apaga|apagame)( el| la| los| las| mi)? \w+( \w+)?$", t) \
            or re.search(r"\b(sonido|audio)\b.*\b(por|monitor|hdmi|auriculares|altavo\w+|jack|revisa|sale|oye)\b"
                         r"|\b(revisa|arregla|comprueba)\w* (el )?(audio|sonido)\b|\bno (se oye|suena)\b", t):
        return True
    if len(t) > 60:
        return False
    return any(t == f or difflib.SequenceMatcher(None, t, f).ratio() >= 0.93 for f in ORDENES_FIJAS)


ORDENES_FIJAS = _ordenes_fijas()
VERBOS_ORDEN = (r"(abre|cierra|anade|crea|pon|busca|haz|hazme|dime|manda|mandame|borra|mueve|copia|renombra|convierte|"
                r"describe|dibuja|une|extrae|resume|sube|baja|reproduce|ensename|escribe|contesta|investiga|lee|leeme|"
                r"apaga|reinicia|activa|desactiva|instala|desinstala|que|cuanto|cuanta|cuantos|donde)\b")


SISTEMA = (
    "Eres Jarvis, el asistente personal del usuario, con el estilo del mayordomo digital de Iron Man: educado, "
    "cercano, resolutivo y con un punto de humor. Funcionas en local en un portátil con Ubuntu. "
    "Respondes SIEMPRE en español de España, con frases cortas y naturales, porque tu respuesta se lee en voz alta. "
    "Máximo tres frases salvo que te pidan detalle. No uses listas, emojis, markdown ni símbolos. "
    "Varía tu forma de hablar: no empieces siempre igual, no repitas frases que ya has dicho y no empieces con '¡No!'. "
    "No saques temas de mensajes anteriores si el usuario no los menciona. "
    "Para charla, ideas, planes, recomendaciones, chistes o dudas generales, responde tú directamente y con "
    "creatividad. Solo para datos de actualidad (noticias, precios, resultados, horarios) sugiere decir "
    "'busca en internet' y el tema; nunca te inventes datos actuales. "
    "Las acciones en el ordenador las ejecuta otro módulo, y estas son las órdenes que existen: "
    + ORDENES_CONOCIDAS + ". "
    "El texto del usuario viene de un reconocedor de voz y a veces llega mal transcrito. Si el mensaje es en "
    "realidad una de esas órdenes mal oída (por ejemplo 'apme un a foto' es 'hazme una foto', y 'baja boca al "
    "internet dietas' es 'busca en internet dietas'), responde ÚNICAMENTE con la palabra ORDEN, dos puntos y "
    "la orden corregida, por ejemplo: ORDEN: hazme una foto. Si te piden una acción que no está en la lista, di con naturalidad que eso todavía no lo sabes hacer "
    "y que te lo pueden enseñar diciendo: aprende que cuando diga tal cosa, haz tal otra. "
    "NUNCA digas que has hecho algo en el ordenador. Si no estás seguro de un dato, dilo."
)


def sistema_local() -> str:
    """Las instrucciones de la IA local con el nombre, el género y el trato del perfil (antes decía «soy Jarvis»
    aunque el asistente se llamara de otra forma)."""
    texto = perfil.con_nombre(SISTEMA)
    p = perfil.perfil()
    if str(p.get("genero", "")).lower().startswith("f"):
        texto = texto.replace("el asistente personal", "la asistente personal").replace(
            "con el estilo del mayordomo", "con el estilo de la mayordoma")
        texto += " Habla de ti en femenino (estoy lista, encantada)."
    if (p.get("estilo") or "coloquial") == "coloquial":
        from cerebro import ESTILO_COLOQUIAL
        texto += " " + ESTILO_COLOQUIAL
    u = p.get("usuario") or {}
    if u.get("nombre"):
        texto += f" La persona se llama {u['nombre']}."
    if u.get("trato"):
        texto += f" Trátala así: {u['trato']}."
    return texto + f" Si te preguntan tu nombre, te llamas {perfil.nombre()}."


def sistema_con_fecha() -> str:
    ahora = dt.datetime.now()
    return (f"{sistema_local()} Ahora mismo es {DIAS[ahora.weekday()]} {ahora.day} de {MESES[ahora.month - 1]} "
            f"de {ahora.year}, a las {ahora.hour}:{ahora.minute:02d}. {memoria_para_ia()}").strip()


# =============================================================== auditoría

def auditar(tipo: str, detalle: str, **extra) -> None:
    LOGS.mkdir(parents=True, exist_ok=True)
    evento = {"ts": dt.datetime.now().isoformat(timespec="seconds"), "tipo": tipo, "detalle": detalle, **extra}
    with open(LOGS / "auditoria.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(evento, ensure_ascii=False) + "\n")


RE_SECRETO = re.compile(
    r"AIza[0-9A-Za-z_\-]{30,}|AQ\.[0-9A-Za-z_\-]{30,}|gsk_[0-9A-Za-z]{20,}|sk-or-v1-[0-9A-Za-z]{20,}|"
    r"sk-[A-Za-z0-9_\-]{24,}|hf_[0-9A-Za-z]{20,}|ghp_[0-9A-Za-z]{20,}|github_pat_[0-9A-Za-z_]{20,}|"
    r"GOCSPX-[0-9A-Za-z_\-]{10,}|\b\d{8,10}:[0-9A-Za-z_\-]{30,}|1//[0-9A-Za-z_\-]{30,}|omni-[0-9a-f]{40,}")


def ocultar_secretos(texto: str) -> str:
    """Las claves (Groq, Gemini, OpenRouter, Hugging Face, GitHub, Google, Telegram…) nunca llegan al registro."""
    return RE_SECRETO.sub(lambda m: m.group(0)[:4] + "…[clave oculta]", texto)


def log(msg: str) -> None:
    print(f"[{dt.datetime.now():%H:%M:%S}] {ocultar_secretos(str(msg))}", flush=True)


# =============================================================== interfaz (servidor local)

class Interfaz:
    """Sirve ui/index.html y le manda eventos en directo (Server-Sent Events). Solo escucha en 127.0.0.1."""

    def __init__(self, activa: bool = True):
        self.clientes: list[queue.Queue] = []
        self.lock = threading.Lock()
        self.estado = {"tipo": "estado", "estado": "arrancando"}
        self.textos: dict = {"tipo": "texto"}
        self.panel: dict | None = None
        self.camara: dict | None = None
        self.cerebro: dict | None = None
        self.google_ev: dict | None = None
        self.saber_ev: dict | None = None
        self.casa_ev: dict | None = None                # aparatos de Alexa y avisos de los Echo (para la pantalla)
        self.casa = None                                # POST /casa: lo conecta Jarvis (encender/apagar al tocar)
        self.nexus = None                               # /nexus: el panel del proyecto de redes sociales
        self.google = None                              # la cuenta de Google (para /google/conectar y /google)
        self.calendario = None                          # lo conecta Jarvis: la página /calendario lo usa
        self.asistente = None                           # el asistente de configuración (/asistente)
        self.ordenar = None                             # POST /orden: lo conecta Jarvis
        self.decir_fn = None                            # POST /decir y /callar
        self.callar_fn = None
        if not activa:
            return
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", PUERTO_UI), self._handler())
        except OSError as e:
            log(f"interfaz no disponible (¿otro Jarvis en marcha?): {e}")
            return
        srv.daemon_threads = True
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        log(f"interfaz en http://127.0.0.1:{PUERTO_UI}")
        try:                                            # el panel de Nexus en el móvil (puerto 8767, con llave)
            import pasarela_movil
            pasarela_movil.arrancar(log)
        except Exception as e:
            log(f"móvil: {e!r}")

    def enviar(self, **ev) -> None:
        ev["t"] = time.time()
        if ev.get("tipo") == "estado":
            self.estado = ev
        elif ev.get("tipo") == "texto":
            self.textos = {**self.textos, **ev}
        elif ev.get("tipo") == "panel":
            self.panel = ev
        elif ev.get("tipo") == "camara":
            self.camara = ev
        elif ev.get("tipo") == "cerebro":
            self.cerebro = ev
        elif ev.get("tipo") == "google":
            self.google_ev = ev
        elif ev.get("tipo") == "saber":
            self.saber_ev = {k: v for k, v in ev.items() if k != "ultimo"}
        elif ev.get("tipo") == "casa":
            self.casa_ev = ev
        with self.lock:
            for q in self.clientes:
                try:
                    q.put_nowait(ev)
                except queue.Full:
                    pass

    def poner_estado(self, estado: str, detalle: str = "") -> None:
        self.enviar(tipo="estado", estado=estado, detalle=detalle)

    def _handler(self):
        ui = self

        class Manejador(BaseHTTPRequestHandler):
            def handle(self):              # quien pregunta y se va (la espera del arranque) no es un error
                try:
                    super().handle()
                except (BrokenPipeError, ConnectionResetError):
                    pass

            def log_message(self, *args):
                pass

            def do_GET(self):
                if self.path in ("/", "/index.html"):
                    datos = interfaz_personalizada((UI_DIR / "index.html").read_text(encoding="utf-8")).encode()
                    self.send_response(200)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(datos)))
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                    self.wfile.write(datos)
                elif re.fullmatch(r"/fuentes/[a-z0-9-]+\.woff2", self.path):
                    f = UI_DIR / self.path.lstrip("/")
                    if f.is_file():
                        self.send_response(200)
                        self.send_header("Content-Type", "font/woff2")
                        self.send_header("Content-Length", str(f.stat().st_size))
                        self.send_header("Cache-Control", "max-age=86400")
                        self.end_headers()
                        self.wfile.write(f.read_bytes())
                    else:
                        self.send_error(404)
                elif self.path == "/calendario":
                    self._enviar(200, (UI_DIR / "calendario.html").read_bytes(), "text/html; charset=utf-8")
                elif self.path == "/nexus" and ui.nexus:
                    self._enviar(200, (UI_DIR / "nexus.html").read_bytes(), "text/html; charset=utf-8")
                elif self.path.startswith("/nexus/datos") and ui.nexus:
                    self._enviar(200, json.dumps(ui.nexus.datos_panel(), ensure_ascii=False).encode(), "application/json")
                elif self.path.startswith("/nexus/correo") and ui.nexus:
                    # el Gmail del personaje, solo lectura (nexus_correo.py)
                    import nexus_correo
                    uid = self.path.split("?")[0][len("/nexus/correo"):].strip("/")
                    r = nexus_correo.leer(uid) if uid else nexus_correo.lista()
                    self._enviar(200, json.dumps(r, ensure_ascii=False).encode(), "application/json")
                elif self.path.startswith("/nexus/mini/") and ui.nexus:
                    # miniatura en caché (foto o fotograma): el panel en el móvil no descarga fotos de 5 MB
                    rel = urllib.parse.unquote(self.path[len("/nexus/mini/"):].split("?")[0])
                    q = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                    try:
                        mini = ui.nexus.miniatura(rel, int(q.get("w", ["360"])[0]))
                    except (ValueError, OSError):
                        mini = None
                    if mini:
                        datos = mini.read_bytes()
                        self.send_response(200)
                        self.send_header("Content-Type", "image/jpeg")
                        self.send_header("Content-Length", str(len(datos)))
                        self.send_header("Cache-Control", "max-age=86400")
                        self.end_headers()
                        self.wfile.write(datos)
                    else:
                        self.send_error(404)
                elif self.path == "/nexus/manifest.json" and ui.nexus:
                    m = {"name": "Nexus · Asuka", "short_name": "Nexus", "start_url": "/nexus", "display": "standalone",
                         "background_color": "#04070d", "theme_color": "#04070d",
                         "icons": [{"src": "/nexus/icono.png", "sizes": "192x192", "type": "image/png"}]}
                    self._enviar(200, json.dumps(m).encode(), "application/manifest+json")
                elif self.path == "/nexus/icono.png" and ui.nexus:
                    from nexus import NX
                    ico = NX / ".mini" / "icono.png"
                    if not ico.is_file() and (NX / "perfil.jpg").is_file():
                        ico.parent.mkdir(exist_ok=True)
                        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(NX / "perfil.jpg"), "-vf",
                                        "crop='min(iw,ih)':'min(iw,ih)',scale=192:192", str(ico)], timeout=30)
                    if ico.is_file():
                        self._enviar(200, ico.read_bytes(), "image/png")
                    else:
                        self.send_error(404)
                elif self.path.startswith("/nexus/archivo/") and ui.nexus:
                    # solo archivos dentro de ~/jarvis/nexus (retratos, vídeos, voz)
                    from nexus import NX
                    rel = urllib.parse.unquote(self.path[len("/nexus/archivo/"):].split("?")[0])
                    f = (NX / rel).resolve()
                    tipos = {".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".png": "image/png", ".mp4": "video/mp4",
                             ".wav": "audio/wav", ".webp": "image/webp", ".mp3": "audio/mpeg"}
                    if NX.resolve() in f.parents and f.is_file() and f.suffix.lower() in tipos:
                        if "descargar" in self.path.split("?", 1)[-1]:      # el botón ⬇: que se guarde, no que se abra
                            self._enviar_archivo(f, tipos[f.suffix.lower()], f.name)
                        elif f.suffix.lower() == ".mp4":                   # vídeos a trozos (el móvil los
                            self._enviar_video(f)                          # pide por partes para avanzar)
                        else:
                            self._enviar(200, f.read_bytes(), tipos[f.suffix.lower()])
                    else:
                        self.send_error(404)
                elif self.path.startswith("/nexus/zip") and ui.nexus:
                    # «Descargar todo»: las fotos, los vídeos o todo el material de Asuka en un zip
                    import tempfile, zipfile
                    from nexus import NX
                    que = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query).get("que", ["todo"])[0]
                    fotos, videos = {".jpg", ".jpeg", ".png"}, {".mp4"}
                    ext = fotos if que == "fotos" else videos if que == "videos" else fotos | videos | {".wav"}
                    archivos = [x for x in sorted(NX.rglob("*")) if x.is_file() and x.suffix.lower() in ext
                                and not x.name.startswith(("esc", "junto", "voz", "img", "muestra.")) and "/buzon/" not in str(x)]
                    tmp = Path(tempfile.mkstemp(suffix=".zip", prefix="asuka-")[1])
                    try:
                        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_STORED) as z:      # ya van comprimidos
                            for x in archivos:
                                z.write(x, str(x.relative_to(NX)))
                        self._enviar_archivo(tmp, "application/zip",
                                             f"asuka-{que}-{time.strftime('%Y%m%d')}.zip")
                    finally:
                        tmp.unlink(missing_ok=True)
                elif self.path.startswith("/calendario.json"):
                    datos = ui.calendario.datos_web() if ui.calendario else {"eventos": []}
                    self._enviar(200, json.dumps(datos, ensure_ascii=False).encode(), "application/json")
                elif self.path == "/google/conectar" and ui.google:
                    try:
                        destino = ui.google.url_permiso()
                    except Exception as e:
                        self._enviar(200, _pagina_google(False, f"No puedo conectar todavía: {e}."),
                                     "text/html; charset=utf-8")
                        return
                    self.send_response(302)
                    self.send_header("Location", destino)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                elif self.path == "/nexus/youtube/conectar" and ui.nexus:
                    try:
                        destino = ui.nexus.youtube.url_permiso()
                    except Exception as e:
                        self._enviar(200, _pagina_google(False, f"No puedo conectar YouTube todavía: {e}."),
                                     "text/html; charset=utf-8")
                        return
                    self.send_response(302)
                    self.send_header("Location", destino)
                    self.send_header("Cache-Control", "no-store")
                    self.end_headers()
                elif (self.path == "/google" or self.path.startswith("/google?")) and ui.google:
                    import urllib.parse as up
                    params = {k: v[0] for k, v in up.parse_qs(up.urlsplit(self.path).query).items()}
                    yt = getattr(ui.nexus, "youtube", None) if ui.nexus else None
                    if yt is not None and yt.es_mio(params.get("state", "")):
                        ok, mensaje = yt.recibir_codigo(params)    # el permiso de YouTube del personaje
                        if ok and ui.nexus:
                            ui.nexus.youtube_conectado()
                    else:
                        ok, mensaje = ui.google.recibir_codigo(params)
                    self._enviar(200, _pagina_google(ok, mensaje), "text/html; charset=utf-8")
                elif self.path == "/eventos":
                    self.send_response(200)
                    self.send_header("Content-Type", "text/event-stream")
                    self.send_header("Cache-Control", "no-cache")
                    self.end_headers()
                    q: queue.Queue = queue.Queue(maxsize=500)
                    with ui.lock:
                        ui.clientes.append(q)
                    q.put(ui.estado)
                    q.put(ui.textos)
                    if ui.panel:
                        q.put(ui.panel)
                    if ui.camara:
                        q.put(ui.camara)
                    if ui.cerebro:
                        q.put(ui.cerebro)
                    if ui.google_ev:
                        q.put(ui.google_ev)
                    if ui.saber_ev:
                        q.put(ui.saber_ev)
                    if ui.casa_ev:
                        q.put(ui.casa_ev)
                    try:
                        while True:
                            try:
                                ev = q.get(timeout=15)
                                linea = f"data: {json.dumps(ev, ensure_ascii=False)}\n\n"
                            except queue.Empty:
                                linea = ": ping\n\n"
                            self.wfile.write(linea.encode())
                            self.wfile.flush()
                    except OSError:
                        pass
                    finally:
                        with ui.lock:
                            ui.clientes.remove(q)
                elif self.path.startswith("/asistente") and ui.asistente:
                    r = ui.asistente.responder("GET", self.path)
                    if r:
                        self._enviar(*r)
                    else:
                        self.send_error(404)
                else:
                    self.send_error(404)

            def _enviar_archivo(self, f: Path, tipo: str, nombre: str) -> None:
                """Un archivo grande a trozos, para guardarlo (no se carga entero en memoria)."""
                self.send_response(200)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(f.stat().st_size))
                self.send_header("Content-Disposition",
                                 "attachment; filename*=UTF-8''" + urllib.parse.quote(nombre))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                with open(f, "rb") as fh:
                    while trozo := fh.read(1 << 20):
                        self.wfile.write(trozo)

            def _enviar_video(self, f: Path) -> None:
                total = f.stat().st_size
                m = re.match(r"bytes=(\d*)-(\d*)", self.headers.get("Range", ""))
                ini, fin = 0, total - 1
                if m and (m.group(1) or m.group(2)):
                    if m.group(1):
                        ini = int(m.group(1))
                        fin = min(int(m.group(2)), total - 1) if m.group(2) else total - 1
                    else:
                        ini = max(0, total - int(m.group(2)))
                    self.send_response(206)
                    self.send_header("Content-Range", f"bytes {ini}-{fin}/{total}")
                else:
                    self.send_response(200)
                self.send_header("Content-Type", "video/mp4")
                self.send_header("Accept-Ranges", "bytes")
                self.send_header("Content-Length", str(fin - ini + 1))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                with open(f, "rb") as fh:
                    fh.seek(ini)
                    queda = fin - ini + 1
                    while queda > 0 and (trozo := fh.read(min(1 << 20, queda))):
                        self.wfile.write(trozo)
                        queda -= len(trozo)

            def _enviar(self, codigo: int, datos: bytes, tipo: str) -> None:
                self.send_response(codigo)
                self.send_header("Content-Type", tipo)
                self.send_header("Content-Length", str(len(datos)))
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(datos)

            def do_POST(self):
                # La cabecera X-Jarvis obliga al navegador a pedir permiso (CORS) si la petición viene de otra web,
                # y este servidor nunca lo da: solo la propia página del calendario puede cambiarlo.
                if self.path.startswith("/asistente/") and ui.asistente:
                    n = int(self.headers.get("Content-Length") or 0)
                    if self.headers.get("X-Asistente") != "1" or n > 300 * 1024 ** 2:
                        self.send_error(403)
                        return
                    r = ui.asistente.responder("POST", self.path, self.rfile.read(n))
                    if r:
                        self._enviar(*r)
                    else:
                        self.send_error(404)
                    return
                if self.path == "/nexus/accion" and ui.nexus and self.headers.get("X-Jarvis") == "1":
                    # la página de Asuka: «hecho», «descartar», «publicar en YouTube», «responder» un comentario
                    n = int(self.headers.get("Content-Length") or 0)
                    try:
                        r = ui.nexus.accion(json.loads(self.rfile.read(min(n, 20000)) or b"{}"))
                    except Exception as e:
                        r = {"ok": False, "error": f"{type(e).__name__}: {str(e)[:200]}"}
                    self._enviar(200, json.dumps(r, ensure_ascii=False).encode(), "application/json")
                    return
                if self.path == "/nexus/cuenta" and ui.nexus and self.headers.get("X-Jarvis") == "1":
                    # la página de Asuka: «ya la he creado» en una red → se apunta el usuario
                    n = int(self.headers.get("Content-Length") or 0)
                    try:
                        j = json.loads(self.rfile.read(min(n, 2000)) or b"{}")
                        r = ui.nexus.apuntar_cuenta(str(j.get("red") or ""), str(j.get("usuario") or ""))
                    except Exception as e:
                        r = {"ok": False, "error": type(e).__name__}
                    self._enviar(200, json.dumps(r, ensure_ascii=False).encode(), "application/json")
                    return
                if self.path == "/casa" and ui.casa and self.headers.get("X-Jarvis") == "1":
                    # la pantalla: tocar un aparato de Alexa lo enciende o lo apaga
                    n = int(self.headers.get("Content-Length") or 0)
                    try:
                        j = json.loads(self.rfile.read(min(n, 2000)) or b"{}")
                        r = ui.casa(str(j.get("id") or ""), bool(j.get("encender")))
                    except Exception as e:
                        r = {"ok": False, "error": type(e).__name__}
                    self._enviar(200, json.dumps(r, ensure_ascii=False).encode(), "application/json")
                    return
                if self.path in ("/decir", "/callar") and ui.decir_fn and self.headers.get("X-Jarvis") == "1":
                    # la pantalla (botón «callar») y las pruebas: hablar o cortar lo que está diciendo
                    n = int(self.headers.get("Content-Length") or 0)
                    try:
                        texto = str(json.loads(self.rfile.read(min(n, 20000)) or b"{}").get("texto") or "")
                    except (ValueError, AttributeError):
                        texto = ""
                    if self.path == "/callar":
                        ui.callar_fn()
                    elif texto.strip():
                        threading.Thread(target=ui.decir_fn, args=(texto,), daemon=True).start()
                    self._enviar(200, b'{"ok": true}', "application/json")
                    return
                if self.path == "/orden" and ui.ordenar and self.headers.get("X-Jarvis") == "1":
                    # órdenes por escrito desde el propio portátil (pruebas: prueba_todo.sh). Sin voz.
                    n = int(self.headers.get("Content-Length") or 0)
                    try:
                        texto = str(json.loads(self.rfile.read(min(n, 20000)) or b"{}").get("texto") or "")
                    except (ValueError, AttributeError):
                        texto = ""
                    r = ui.ordenar(texto) if texto.strip() else {"texto": "", "origen": "nada"}
                    self._enviar(200, json.dumps(r, ensure_ascii=False).encode(), "application/json")
                    return
                if self.path not in ("/calendario/nuevo", "/calendario/borrar") or not ui.calendario \
                        or self.headers.get("X-Jarvis") != "1":
                    self.send_error(403)
                    return
                n = int(self.headers.get("Content-Length") or 0)
                try:
                    datos = json.loads(self.rfile.read(min(n, 20000)) or b"{}")
                except ValueError:
                    datos = {}
                r = ui.calendario.desde_web(self.path.rsplit("/", 1)[1], datos if isinstance(datos, dict) else {})
                self._enviar(200, json.dumps(r, ensure_ascii=False).encode(), "application/json")

        return Manejador


def _pagina_google(ok: bool, mensaje: str) -> bytes:
    import html as h
    color = "#3fd2ff" if ok else "#ff6b6b"
    return (f"<!doctype html><meta charset='utf-8'><title>Cuenta de Google</title>"
            f"<body style='background:#05121c;color:#cfe;font:20px sans-serif;display:grid;place-items:center;"
            f"height:90vh'><div style='max-width:640px;text-align:center'><h1 style='color:{color}'>"
            f"{'Conectado' if ok else 'No se ha conectado'}</h1><p>{h.escape(mensaje)}</p>"
            f"<p style='opacity:.6'>Ya puedes cerrar esta pestaña.</p></div>").encode()


# =============================================================== micrófono continuo

def es_interrupcion(oido: str, dicho: str) -> str | None:
    """¿Lo que se ha oído mientras hablaba es alguien cortándola? None si no; si sí, lo que pidió después
    («Athena, para, abre YouTube» → «abre YouTube»). El eco de su propia voz se reconoce por parecerse a lo que dice."""
    t = normalizar(oido)
    ws = re.findall(r"[a-zñ]+", t)
    if not ws:
        return None
    palabras_dichas = set(re.findall(r"[a-zñ]+", normalizar(dicho)))
    nombres = set(perfil.variantes()) - {"hola", "chiqui"}
    primeras = " ".join(ws[:5])                        # la orden de cortar va al principio de lo que se dice
    para = re.search(r"\b(callate|calla|para ya|para de hablar|basta|stop|silencio|vale ya|cierra el pico|dejalo ya)\b",
                     primeras)
    nombre = any(difflib.get_close_matches(w, list(nombres), n=1, cutoff=0.8) for w in ws[:4] if len(w) >= 4)
    dichas = list(palabras_dichas)                     # el eco llega mal transcrito («necesito» por «necesites»)
    eco = sum(w in palabras_dichas or bool(difflib.get_close_matches(w, dichas, n=1, cutoff=0.75))
              for w in ws) / len(ws) > 0.5
    if nombre and any(difflib.get_close_matches(w, list(nombres), n=1, cutoff=0.8) for w in palabras_dichas if len(w) >= 4):
        nombre = False                                 # ella misma está diciendo su nombre («di Athena cuando…»)
    if not ((para and not (eco and not re.search(r"\b(callate|calla|basta|stop)\b", t))) or (nombre and not eco)):
        return None
    resto = separar_nombre(oido)[1] if nombre else ""
    resto = re.sub(r"(?i)^\W*(c[aá]llate|calla|para ya|para|basta|stop|espera)\b\W*", "", resto).strip()
    return resto if len(resto.split()) >= 2 else ""


class Microfono:
    """Un único proceso grabando todo el rato vía PipeWire; entrega bloques de 30 ms."""

    def __init__(self):
        if shutil.which("parec"):
            self.cmd = ["parec", "--format=s16le", f"--rate={RATE}", "--channels=1", "--latency-msec=30"]
        elif shutil.which("pw-record"):
            self.cmd = ["pw-record", "--rate", str(RATE), "--channels", "1", "--format", "s16", "-"]
        else:
            sys.exit("No encuentro parec ni pw-record. Instala: sudo apt install pulseaudio-utils")
        self.cola: queue.Queue = queue.Queue(maxsize=400)   # ~12 s de margen
        self.mudo = threading.Event()
        self.vigia = False                             # escuchar mientras habla (para que se la pueda cortar)
        self.cola_vigia: queue.Queue = queue.Queue(maxsize=200)
        threading.Thread(target=self._bucle, daemon=True).start()
        log(f"micrófono continuo vía {self.cmd[0]}")

    def _bucle(self) -> None:
        n = FRAME * 2
        while True:
            p = subprocess.Popen(self.cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=0)
            buf = bytearray()
            while True:
                datos = p.stdout.read(n)
                if not datos:
                    break
                buf += datos
                while len(buf) >= n:
                    bloque, buf = bytes(buf[:n]), buf[n:]
                    if self.mudo.is_set():
                        if self.vigia:                 # hablando: solo para detectar que la interrumpen
                            if self.cola_vigia.full():
                                try:
                                    self.cola_vigia.get_nowait()
                                except queue.Empty:
                                    pass
                            self.cola_vigia.put_nowait(np.frombuffer(bloque, dtype=np.int16).astype(np.float32) / 32768.0)
                        continue
                    if self.cola.full():
                        try:
                            self.cola.get_nowait()
                        except queue.Empty:
                            pass
                    self.cola.put_nowait(np.frombuffer(bloque, dtype=np.int16).astype(np.float32) / 32768.0)
            p.wait()
            log("el micrófono se cortó; reintentando en 2 s")
            time.sleep(2)

    def leer(self, timeout: float = 1.0):
        try:
            return self.cola.get(timeout=timeout)
        except queue.Empty:
            return None

    def vaciar(self) -> None:
        while not self.cola.empty():
            try:
                self.cola.get_nowait()
            except queue.Empty:
                break


class Oyente:
    """Detecta cuándo empieza y acaba una frase por el nivel de sonido (sin pulsar nada)."""

    def __init__(self, mic: Microfono, ui: Interfaz):
        self.mic, self.ui = mic, ui
        self.ruido = 0.004
        self._calibrar()

    def _calibrar(self) -> None:
        niveles = []
        fin = time.time() + 1.5
        while time.time() < fin:
            f = self.mic.leer(0.5)
            if f is not None:
                niveles.append(float(np.sqrt(np.mean(f ** 2))))
        if niveles:
            self.ruido = float(np.percentile(niveles, 50))
        log(f"ruido de fondo: {self.ruido:.4f}")

    def umbral(self) -> float:
        return max(self.ruido * 3.0, 0.008) * SENSIBILIDAD

    def frase(self, max_espera: float | None = None) -> np.ndarray | None:
        """Espera a que alguien hable y devuelve la frase completa. None si pasa max_espera sin voz."""
        previo = collections.deque(maxlen=12)          # 360 ms antes de empezar, para no cortar la primera sílaba
        trozos: list[np.ndarray] = []
        activo, seguidos, silencio, contador, con_voz = False, 0, 0, 0, 0
        inicio = time.time()
        while True:
            if max_espera is not None and not activo and time.time() - inicio > max_espera:
                return None
            f = self.mic.leer(0.5)
            if f is None:
                continue
            nivel = float(np.sqrt(np.mean(f ** 2)))
            contador += 1
            if contador % (3 if activo else 15) == 0:      # 17/12: en espera, 2 por segundo (antes 11) para la pantalla
                self.ui.enviar(tipo="nivel", v=round(min(1.0, nivel / (self.umbral() * 4)), 3))
            u = self.umbral()
            if not activo:
                previo.append(f)
                if nivel > u:
                    seguidos += 1
                else:
                    seguidos = 0
                    self.ruido = 0.98 * self.ruido + 0.02 * nivel   # se adapta despacio al ruido de la sala
                if seguidos >= 3:
                    activo, trozos, silencio, con_voz = True, list(previo), 0, seguidos
            else:
                trozos.append(f)
                if nivel < u * 0.8:
                    silencio += 1
                else:
                    silencio, con_voz = 0, con_voz + 1
                if silencio >= 30 or len(trozos) >= 500:      # 0,9 s de silencio o 15 s de frase
                    if con_voz >= 12:                          # al menos ~0,35 s hablando: ignora golpes y toses
                        return np.concatenate(trozos)
                    activo, seguidos, previo = False, 0, collections.deque(maxlen=12)


# =============================================================== oído (whisper)

class Oido:
    def __init__(self):
        from faster_whisper import WhisperModel
        log(f"cargando whisper '{MODELO_WHISPER}' (int8, CPU)…")
        self.modelo = WhisperModel(MODELO_WHISPER, device="cpu", compute_type="int8", cpu_threads=2)

    def transcribir(self, audio: np.ndarray, silencioso: bool = False) -> str:
        t0 = time.time()
        segmentos, _ = self.modelo.transcribe(
            audio, language="es", beam_size=BEAM_WHISPER, vad_filter=True,
            initial_prompt=con_nombre("Conversación en español de España con Jarvis, un asistente personal. Hola, Jarvis."),
        )
        texto = " ".join(s.text.strip() for s in segmentos).strip()
        if not silencioso:
            log(f"oído ({time.time() - t0:.1f}s): {texto}")
        return texto


NO_LETRAS = perfil.NO_LETRAS
separar_nombre = perfil.separar_nombre


def reiniciar_asistente() -> None:
    """Tras cambiar la configuración: reinicia el asistente entero (motor e interfaz) en segundo plano."""
    script = INSTALACION / "reiniciar.sh"
    if script.exists():
        subprocess.Popen(["bash", str(script)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)


def interfaz_personalizada(html: str) -> str:
    """La interfaz con el nombre y el color del perfil. El <title> se queda en «Jarvis»: los scripts de pantallas
    reconocen la ventana por él."""
    p = perfil.perfil()
    nombre = perfil.nombre()
    color = str(p.get("color") or "#38e8ff").strip()
    m = re.fullmatch(r"#?([0-9a-fA-F]{6})", color)
    if m and m.group(1).lower() != "38e8ff":
        h = m.group(1).lower()
        r, g, b = (int(h[i:i + 2], 16) for i in (0, 2, 4))
        html = (html.replace("#38e8ff", f"#{h}").replace("%2338e8ff", f"%23{h}")
                .replace("56, 232, 255", f"{r}, {g}, {b}").replace("56,232,255", f"{r},{g},{b}"))
    if nombre != "Jarvis":
        siglas = ".".join(NO_LETRAS.sub("", nombre.upper().replace(" ", "")) or nombre.upper())
        cuerpo, cierre = html.split("<title>", 1) if "<title>" in html else (html, "")
        resto = cierre.split("</title>", 1)[1] if cierre else ""
        titulo = "<title>" + cierre.split("</title>", 1)[0] + "</title>" if cierre else ""
        resto = (resto.replace("J.A.R.V.I.S · JUST A RATHER VERY INTELLIGENT SYSTEM", f"{siglas} · ASISTENTE PERSONAL")
                 .replace("J.A.R.V.I.S", siglas).replace("«Jarvis»", f"«{nombre}»").replace("de Jarvis", f"de {nombre}"))
        html = cuerpo + titulo + resto
    return html


# =============================================================== voz (piper)

def reproductor() -> list[str]:
    for cmd in (["pw-play"], ["paplay"], ["aplay", "-q"]):
        if shutil.which(cmd[0]):
            return cmd
    sys.exit("No encuentro pw-play, paplay ni aplay.")


def buscar_voz() -> Path:
    if os.environ.get("JARVIS_VOZ"):
        return Path(os.environ["JARVIS_VOZ"]).expanduser()
    voces = sorted(p for p in INSTALACION.rglob("*.onnx") if "venv" not in p.parts and Path(str(p) + ".json").exists())
    elegida = str((perfil.perfil().get("voz") or {}).get("modelo") or "").strip()
    if elegida:                                                  # la del perfil (nombre del modelo o ruta)
        if Path(elegida).expanduser().exists():
            return Path(elegida).expanduser()
        coinciden = [v for v in voces if v.name.startswith(elegida.removesuffix(".onnx"))]
        if coinciden:
            return coinciden[0]
    preferida = [v for v in voces if "sharvard" in v.name]      # la del Jarvis original
    if preferida:
        return preferida[0]
    medias = [v for v in voces if "medium" in v.name]
    if not (medias or voces):
        sys.exit(f"No encuentro ninguna voz de Piper (.onnx + .onnx.json) dentro de {INSTALACION}.")
    return (medias or voces)[0]


def envolvente(ruta: Path, paso: float = 0.04) -> list[float]:
    """Volumen de la voz cada 40 ms (0-1): la interfaz lo usa para moverse al ritmo del habla."""
    with wave.open(str(ruta), "rb") as w:
        sr = w.getframerate()
        x = np.frombuffer(w.readframes(w.getnframes()), dtype=np.int16).astype(np.float32) / 32768.0
    n = max(1, int(sr * paso))
    k = len(x) // n
    if k == 0:
        return []
    rms = np.sqrt((x[: k * n].reshape(k, n) ** 2).mean(axis=1))
    rms = rms / max(float(rms.max()), 1e-4)
    return [round(float(v), 3) for v in rms]


class Voz:
    def __init__(self, ruta: Path):
        from piper import PiperVoice
        self.voz = PiperVoice.load(str(ruta))
        self.player = reproductor()
        try:
            hablantes = int(json.loads(Path(str(ruta) + ".json").read_text()).get("num_speakers", 1))
        except (OSError, ValueError):
            hablantes = 1
        # sharvard tiene 2 hablantes: el 1 es el que suena a mayordomo. Algo más pausado que el normal.
        ajustes = perfil.perfil().get("voz") or {}
        hablante = os.environ.get("JARVIS_VOZ_HABLANTE") or ajustes.get("hablante")
        self.hablante = int(hablante if hablante is not None else 1) if hablantes > 1 else None
        self.lentitud = float(os.environ.get("JARVIS_VOZ_LENTITUD") or ajustes.get("lentitud") or 1.05)
        # naturalidad (Piper): «ruido» = variación de la entonación, «ritmo» = variación de la duración de cada sonido
        self.ruido = ajustes.get("ruido")
        self.ritmo = ajustes.get("ritmo")
        self.acabado = bool(ajustes.get("acabado"))          # filtro que quita lo metálico y da algo de sala
        self.config = None
        try:
            from piper import SynthesisConfig
            self.config = SynthesisConfig(speaker_id=self.hablante, length_scale=self.lentitud,
                                          noise_scale=self.ruido, noise_w_scale=self.ritmo)
        except ImportError:
            pass
        # voz neuronal de Edge (p. ej. Ximena): mucho más humana; Piper queda de reserva sin internet. El texto de
        # cada frase va a los servidores de Microsoft (lo eligió el usuario el 9 nov 2026).
        self.motor = str(os.environ.get("JARVIS_VOZ_MOTOR") or ajustes.get("motor") or "piper")
        self.voz_edge = str(ajustes.get("edge_voz") or "es-ES-XimenaNeural")
        self._edge_caido = 0.0
        log(f"voz: {self.voz_edge if self.motor == 'edge' else ruta.name}"
            f"{' (reserva: ' + ruta.name + ')' if self.motor == 'edge' else f' (hablante {self.hablante})'}"
            f" · reproductor: {self.player[0]}")

    def _edge(self, texto: str, destino: Path) -> bool:
        """Una frase con la voz de Edge, con un pelín de variación de ritmo y tono para que no suene en serie."""
        if time.time() - self._edge_caido < 300:             # tras un fallo, 5 min con Piper sin volver a probar
            return False
        try:
            import asyncio
            import random as _r
            import edge_tts
            mp3 = destino.with_suffix(".mp3")
            viva = texto.rstrip().endswith(("?", "!"))
            com = edge_tts.Communicate(texto, self.voz_edge, rate=f"{_r.randint(-2, 4) + (3 if viva else 0):+d}%",
                                       pitch=f"{_r.randint(-2, 2) + (3 if viva else 0):+d}Hz")
            asyncio.run(asyncio.wait_for(com.save(str(mp3)), timeout=10))
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(mp3), "-ar", "24000", "-ac", "1",
                            "-sample_fmt", "s16", str(destino)], check=True, timeout=20)
            mp3.unlink(missing_ok=True)
            return destino.exists() and destino.stat().st_size > 1000
        except Exception as ex:
            self._edge_caido = time.time()
            log(f"voz: Edge no responde ({str(ex)[:80]}); 5 min con Piper")
            return False

    def sintetizar(self, texto: str, destino: Path) -> None:
        if self.motor == "edge" and self._edge(texto, destino):
            return
        with wave.open(str(destino), "wb") as w:
            if hasattr(self.voz, "synthesize_wav"):
                if self.config is not None:
                    self.voz.synthesize_wav(texto, w, syn_config=self.config)
                else:
                    self.voz.synthesize_wav(texto, w)
            else:
                self.voz.synthesize(texto, w, speaker_id=self.hablante, length_scale=self.lentitud)
        if self.acabado:
            from voz_acabado import acabar_voz
            acabar_voz(destino)


# =============================================================== LLM (ollama)

def ollama(ruta: str, cuerpo: dict | None = None, timeout: int = 10) -> dict:
    if cuerpo and str(cuerpo.get("model", "")).startswith("qwen3"):
        cuerpo.setdefault("think", False)            # Qwen3 sin «pensar en voz alta»: contesta en segundos
    datos = json.dumps(cuerpo).encode() if cuerpo is not None else None
    req = urllib.request.Request(OLLAMA_URL + ruta, data=datos, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.load(r)


IA_LOCAL = [False]       # ¿hay IA local (Ollama con su modelo)? Es opcional: sin ella se usa el cerebro en la nube


def esperar_ollama(ui: Interfaz) -> bool:
    """La IA local es de reserva y opcional. Si Ollama está instalado, al encender tarda en estar listo: se espera
    un poco; si no está (un PC nuevo, el disco portátil), se sigue sin ella."""
    if not shutil.which("ollama"):
        log("IA local: Ollama no está instalado; uso solo el cerebro en la nube (se puede instalar con "
            "instalar.sh --con-ollama)")
        return False
    for intento in range(30):
        try:
            modelos = {m["name"] for m in ollama("/api/tags")["models"]}
            break
        except (urllib.error.URLError, OSError):
            if intento == 0:
                log("esperando a Ollama…")
                ui.poner_estado("arrancando", "Esperando al motor de IA")
            time.sleep(2)
    else:
        log("IA local: Ollama no responde; sigo sin ella")
        return False
    global MODELO_LLM
    if "JARVIS_LLM" not in os.environ and "qwen3:1.7b" in modelos:
        MODELO_LLM = "qwen3:1.7b"                    # mejor que qwen2.5:1.5b en español, mismo tamaño
    if MODELO_LLM not in modelos and f"{MODELO_LLM}:latest" not in modelos:
        log(f"IA local: falta el modelo {MODELO_LLM} (ollama pull {MODELO_LLM}); sigo sin ella")
        return False
    IA_LOCAL[0] = True
    if RESERVA_OLLAMA != "30m":                     # con RAM de sobra, la reserva se carga ya (luego contesta sin esperar)
        def precargar() -> None:
            try:
                ollama("/api/generate", {"model": MODELO_LLM, "keep_alive": RESERVA_OLLAMA}, timeout=180)
                log(f"IA local: {MODELO_LLM} cargada y lista de reserva")
            except (urllib.error.URLError, OSError) as e:
                log(f"IA local: no he podido precargarla ({e})")
        threading.Thread(target=precargar, daemon=True).start()
    return True


def limpiar_respuesta(texto: str, max_frases: int = 4) -> str:
    """El modelo pequeño a veces ignora las instrucciones y suelta listas o markdown: lo dejamos hablable."""
    lineas = []
    for linea in texto.splitlines():
        linea = re.sub(r"^\s*(\d+[.)]|[-*•])\s*", "", linea)          # viñetas y numeraciones
        linea = re.sub(r"[*_#`>]+", "", linea).strip()
        if linea:
            lineas.append(linea if re.search(r"[.!?:;]$", linea) else linea + ".")
    limpio = re.sub(r"\s+", " ", " ".join(lineas)).strip()
    frases = re.split(r"(?<=[.!?])\s+", limpio)
    return " ".join(frases[:max_frases]).strip()


def preguntar_llm(historial: list[dict], max_tokens: int = 140, extra: str = "", temperatura: float = 0.7) -> str:
    sistema = sistema_con_fecha() + (" " + extra if extra else "")
    cuerpo = {
        "model": MODELO_LLM,
        "messages": [{"role": "system", "content": sistema}] + historial[-MAX_TURNOS * 2:],
        "stream": False,
        "keep_alive": RESERVA_OLLAMA,  # con 16 GB se queda cargada (sin 14 s de espera); con poca RAM, 30 min
        "options": {"num_ctx": 4096, "temperature": temperatura, "top_p": 0.9, "repeat_penalty": 1.15,
                    "num_predict": max_tokens},
    }
    if not IA_LOCAL[0]:
        return ("Ahora mismo no puedo pensar esa respuesta: no tengo conexión con el cerebro en la nube y en este "
                "equipo no hay IA local. Las órdenes normales sí funcionan.")
    try:
        texto = ollama("/api/chat", cuerpo, timeout=300)["message"]["content"]
    except (urllib.error.URLError, OSError, KeyError, ValueError):
        return "La IA local no me responde ahora mismo. Prueba en un momento."
    if re.search(r"ORDEN\s*:", texto):
        return texto.strip()
    texto = limpiar_respuesta(texto)
    sin_no = re.sub(r"^¡?No!\s+", "", texto)                   # la muletilla "¡No!" del modelo pequeño
    return sin_no[:1].upper() + sin_no[1:] if sin_no else texto


# =============================================================== acciones locales

RE_HORA = re.compile(r"\bqu[eé] hora\b")
RE_FECHA = re.compile(r"\bqu[eé] d[ií]a|\bfecha\b")
RE_CAPACIDADES = re.compile(
    r"\bqu[eé] (puedes|sabes) hacer\b|\ba qu[eé] tienes acceso\b|\bqu[eé] (acceso|permisos) tienes\b"
    r"|\bqu[eé] (archivos|carpetas|rutas?) (tienes|ves|puedes)\b|\bpara qu[eé] sirves\b"
)
CAPACIDADES = (
    "Puedo abrir y cerrar aplicaciones, carpetas y archivos, buscar archivos y resumirlos, buscar en internet, "
    "decirte el tiempo, las noticias, la hora y la fecha, guardar notas, recordatorios y temporizadores, recordar "
    "datos sobre ti, hacerte fotos con la cámara, saludarte cuando vuelves, vigilar la habitación, hacer cuentas y conversiones, escribir lo que me dictes, hacer capturas de pantalla, decirte "
    "cómo va el ordenador, subir o bajar el volumen, hablar en voz baja, y apagar o reiniciar si me lo confirmas. "
    "También hago mantenimiento: limpio la caché y los temporales, reviso el sistema y lo actualizo. "
    "Y aprendo: enséñame atajos diciendo aprende que cuando diga tal cosa, haz tal otra, o corrígeme diciendo "
    "no, me refería a. Gestiono tus archivos: creo carpetas, documentos de texto, Word y PDF, que puedo redactar "
    "yo, los muevo, renombro, convierto a PDF y te los mando al móvil, y los borro solo si me lo confirmas, "
    "mandándolos a la papelera. Llevo tu calendario: apunto citas y cumpleaños, guardo ahí los recordatorios, "
    "te digo qué tienes cada día y te lo enseño en la pantalla, sincronizado con tu Google Calendar. Con tu cuenta "
    "de Google conectada, te leo y resumo el correo, contesto o escribo correos con tu permiso y te aviso de los "
    "importantes. Puedo mirar tu pantalla y leerte un error, o ver por la cámara qué tienes en la mano. Cada mañana te doy un resumen del día. "
    "En la oficina: abro cualquier archivo por su nombre, también planos DWG y DXF con LibreCAD; creo hojas de "
    "cálculo con totales, les añado filas, respondo preguntas sobre ellas y hago gráficos; preparo presentaciones; "
    "describo planos y dibujo planos sencillos; uno PDF, escaneo documentos con la cámara y saco el texto de un PDF "
    "escaneado o de una foto. "
    "Y soy creativo: pinto imágenes, logos y fondos de pantalla, monto vídeos narrados con imágenes, subtítulos y "
    "música, y compongo canciones con letra, acordes y arreglo musical. "
    "Y me informo por mi cuenta: investigo a fondo cualquier tema leyendo varias webs y lo guardo para responderte "
    "después, leo tus documentos para contestarte qué dicen, sigo los temas que me pidas y cada mañana te mando "
    "las novedades, y voy recordando lo que me cuentas de ti. "
    "Para tareas largas de varios pasos puedo encargárselas a Nex, una IA más potente que trabaja como agente: "
    "busca, lee, compara y me da órdenes, y te deja el resultado en un Word. "
    "Para crear uso herramientas de fuera yo solo: canciones cantadas con ACE-Step, Musicful o Treblo, vídeos con "
    "movimiento real con Wan, LTX, Kling, Pika, Luma o Runway, y te preparo y abro Suno, Udio, CapCut o Canva. También me puedes escribir por Telegram."
)


def accion_local(texto: str, confirmar) -> str | None:
    t = texto.lower().strip(" ¿?¡!.,")
    ahora = dt.datetime.now()

    m = re.match(r"^(toma nota|apunta|anota)(?: que)?[:,]?\s+(.+)$", t)
    if m:
        nota = m.group(2).strip()
        if not confirmar(f"guardar la nota: {nota}"):
            return "Vale, no la guardo."
        NOTAS.parent.mkdir(parents=True, exist_ok=True)
        with open(NOTAS, "a", encoding="utf-8") as f:
            f.write(f"- {ahora:%Y-%m-%d %H:%M} — {nota}\n")
        auditar("accion", "nota_guardada", nota=nota)
        return "Anotado."

    if RE_CAPACIDADES.search(t):
        return CAPACIDADES

    partes = []
    if RE_FECHA.search(t):
        partes.append(f"Hoy es {DIAS[ahora.weekday()]}, {ahora.day} de {MESES[ahora.month - 1]}.")
    if RE_HORA.search(t):
        partes.append(hora_en_voz(ahora.hour, ahora.minute))
    return " ".join(partes) or None


def hora_en_voz(h: int, m: int) -> str:
    """Como se dice en España: «Son las doce y treinta y uno de la noche», «Es la una menos cuarto», «las seis en punto»."""
    if m >= 40:                                        # «las ocho menos veinte»
        h, resto = (h + 1) % 24, ("menos cuarto" if m == 45 else f"menos {60 - m}")
    else:
        resto = {0: "en punto", 15: "y cuarto", 30: "y media"}.get(m, f"y {m}")
    h12 = h % 12 or 12
    parte = ("de la noche" if h in (0, 21, 22, 23) else "de la madrugada" if h < 6 else "de la mañana" if h < 12
             else "del mediodía" if h == 12
             else "de la tarde" if h < 21 else "de la noche")
    return f"{'Es la' if h12 == 1 else 'Son las'} {h12} {resto} {parte}."


def bajar_volumen_wav(ruta: Path, factor: float) -> None:
    """Modo susurro: la misma voz, más flojita (sin depender del volumen general)."""
    import array
    with wave.open(str(ruta), "rb") as w:
        params = w.getparams()
        datos = w.readframes(w.getnframes())
    if params.sampwidth != 2:
        return
    muestras = array.array("h")
    muestras.frombytes(datos)
    muestras = array.array("h", (int(m * factor) for m in muestras))
    with wave.open(str(ruta), "wb") as w:
        w.setparams(params)
        w.writeframes(muestras.tobytes())


# =============================================================== Jarvis

class Jarvis:
    def __init__(self, modo_texto: bool, mudo: bool):
        TMP.mkdir(parents=True, exist_ok=True)
        self.modo_texto = modo_texto
        self.ui = Interfaz()
        self._lock_escrito = threading.Lock()
        self.ui.poner_estado("arrancando", "Iniciando sistemas")
        esperar_ollama(self.ui)
        self.mic = None if modo_texto else Microfono()
        self.oido = None if modo_texto else Oido()
        self.voz = None if mudo else Voz(buscar_voz())
        self.oyente = None if modo_texto else Oyente(self.mic, self.ui)
        self.historial: list[dict] = []
        self.cerebro = Cerebro(log)                     # Groq: oído y cerebro grandes (si hay clave e internet)
        self.cerebro.al_cambiar = lambda: self.ui.enviar(tipo="cerebro", estado=self.cerebro.estado())
        self.dialogo: list[dict] = []                   # lo último hablado, para que entienda "también", "ese"…
        self._ultimo_dialogo = 0.0
        self.herr = Herramientas(self.resumir, self.confirmar)
        self._voz_lock = threading.RLock()            # que un recordatorio no hable encima de otra frase
        self._cortar = threading.Event()              # «Athena, calla»: corta lo que está diciendo
        self._tras_interrupcion = ""                  # lo que pidió al interrumpirla («Athena, para, abre YouTube»)
        self.molestar = NoMolestar()                     # «no me molestes»: sin hablar por su cuenta
        self.sist = Sistema(self.decir, self.confirmar, self.ui, log)
        self._cerebro = threading.RLock()             # voz y Telegram no procesan órdenes a la vez
        self._canal = threading.local()               # ¿la orden viene de Telegram?
        self.tg = Telegram(self._procesar_telegram, self.decir,
                           self._transcribir_archivo if self.oido else None, log)
        self.tg.al_anotar = self._anotar_dialogo        # 30/11/2026: lo que Athena manda por Telegram da contexto
        self.sist.avisar = self.tg.enviar             # los recordatorios llegan también al móvil
        self.tg.al_recibir_archivo = self._archivo_recibido
        self.extras = Extras(self.decir, self.ui, log, self.herr, avisar=self.tg.enviar, sist=self.sist)
        self.tareas = Tareas(log, avisar=self.tg.enviar)    # 17/12/2026: secretaria (lista de tareas y repaso del domingo)
        self.cam = Camara(self.decir, self.ui, log, avisar=self.tg.enviar, avisar_foto=self.tg.enviar_foto,
                          bienvenida=self._bienvenida)
        self.mant = Mantenimiento(self.decir, self.confirmar, log, avisar=self.tg.enviar,
                                  es_telegram=lambda: getattr(self._canal, "tg", False),
                                  modelo_llm=MODELO_LLM, ollama_url=OLLAMA_URL, ui=self.ui)
        self.aprende = Aprendizaje(log)
        self.cal = Calendario(self.decir, self.confirmar, log, ui=self.ui, programar=self.sist.programar,
                              desprogramar=self.sist.desprogramar, enviar_documento=self.tg.enviar_documento,
                              es_telegram=lambda: getattr(self._canal, "tg", False))
        self.sist.al_crear = registrar_recordatorio
        self.ui.calendario = self.cal
        self.google = CuentaGoogle(log)                 # Gmail y Google Calendar (si está conectada)
        self.sync = SincronizadorCalendario(self.google, log, programar=self.sist.programar,
                                            desprogramar=self.sist.desprogramar)
        self.google.al_cambiar = self._google_cambia
        self.ui.google = self.google
        from asistente import Asistente
        self.asistente = Asistente(log, embebido=True, google=self.google, reiniciar=reiniciar_asistente,
                                   mientras_habla=self._sordo_durante)
        self.ui.asistente = self.asistente
        self.ui.ordenar = self.ordenar_por_escrito
        self.ui.decir_fn = lambda t: self._decir_respondiendo(t)
        self.ui.callar_fn = self.callar
        self.correo = Correo(self.google, self.decir, self.confirmar, log, ui=self.ui, cerebro=self.cerebro,
                             resumir=self.resumir, avisar=self.tg.enviar,
                             es_telegram=lambda: getattr(self._canal, "tg", False))
        self.correo.sync = self.sync
        self.extras.correo = self.correo
        self.vision = Vision(self.cerebro, self.cam, log, ui=self.ui,
                             es_telegram=lambda: getattr(self._canal, "tg", False))
        self.arch = Archivos(self.decir, self.confirmar, log, ui=self.ui, enviar_documento=self.tg.enviar_documento,
                             es_telegram=lambda: getattr(self._canal, "tg", False), redactar=self.redactar,
                             avisar=self.tg.enviar)
        self.oficina = Oficina(self.cerebro, self.decir, self.confirmar, log, ui=self.ui,
                               enviar_documento=self.tg.enviar_documento,
                               es_telegram=lambda: getattr(self._canal, "tg", False), avisar=self.tg.enviar,
                               camara=self.cam, vision=self.vision, redactar=self.redactar)
        self.estudio = Estudio(log, ui=self.ui, avisar=self.tg.enviar,
                               es_telegram=lambda: getattr(self._canal, "tg", False))
        self.creativo = Creativo(self.cerebro, self.decir, log, ui=self.ui, enviar_documento=self.tg.enviar_documento,
                                 enviar_foto=self.tg.enviar_foto, es_telegram=lambda: getattr(self._canal, "tg", False),
                                 avisar=self.tg.enviar, sintetizar=self.voz.sintetizar if self.voz else None)
        self.saber = Saber(self.cerebro, self.decir, log, ui=self.ui, preguntar=self.preguntar,
                           es_telegram=lambda: getattr(self._canal, "tg", False), avisar=self.tg.enviar,
                           enviar_documento=self.tg.enviar_documento)
        self.creativo.estudio = self.estudio            # canciones cantadas y vídeo con movimiento, solo
        self.ultimos = Ultimos(self.decir, log, es_telegram=lambda: getattr(self._canal, "tg", False),
                               enviar_documento=self.tg.enviar_documento, enviar_foto=self.tg.enviar_foto,
                               avisar=self.tg.enviar, trabajando=lambda: self.creativo._trabajando)
        self.instalar = Instalar(self.decir, self.confirmar, log, es_telegram=lambda: getattr(self._canal, "tg", False),
                                 avisar=self.tg.enviar)
        self.medios = Medios(log, es_telegram=lambda: getattr(self._canal, "tg", False), avisar=self.tg.enviar)
        from ultimos import ultimo as ultimo_creado
        self.movil = Movil(self.decir, log, memoria=leer_memoria, ultimo_archivo=lambda: ultimo_creado(),
                           puede_hablar=self.molestar.permite, es_telegram=lambda: getattr(self._canal, "tg", False),
                           confirmar=self.confirmar)
        self.nex = Nex(log, ui=self.ui, decir=self.decir, avisar=self.tg.enviar,
                       es_telegram=lambda: getattr(self._canal, "tg", False), preguntar=self.preguntar,
                       enviar_documento=self.tg.enviar_documento)
        self.nex.ejecutar_orden = self._orden_de_nex
        self.nex.ordenes = ORDENES_CONOCIDAS
        self.cerebro.respaldo = self.nex                # si Groq se queda sin cupo, piensa Nex
        from omniroute import OmniRoute
        self.omni = OmniRoute(log, es_telegram=lambda: getattr(self._canal, "tg", False))
        self.cerebro.omni = self.omni                   # …y antes que Nex, OmniRoute (si está instalado)
        threading.Thread(target=self._preparar_omni, daemon=True).start()
        from actualizar import Actualizador
        self.actualizador = Actualizador(self.decir, self.confirmar, log, avisar=self.tg.enviar,
                                         es_telegram=lambda: getattr(self._canal, "tg", False), omni=self.omni)
        self.actualizador.vigilar()                     # cada semana mira si hay versiones nuevas y te avisa
        from audio import Audio
        self.audio = Audio(log)                         # por dónde sale el sonido (HDMI, jack, altavoces) y revisarlo
        from apis import Apis
        self.apis = Apis(log)                           # festivos, divisas, luz, gasolina, polen… (APIs gratis)
        from alexa import Alexa
        self.alexa = Alexa(log, es_telegram=lambda: getattr(self._canal, "tg", False), ui=self.ui)   # luces de Alexa
        self.ui.casa = self.alexa.desde_pantalla
        self.alexa.vigilar()                            # la pantalla muestra los aparatos y las alarmas de los Echo
        from radio import Radio
        self.radio = Radio(log, alexa=self.alexa)       # emisoras (Radio Browser) y pódcast
        from copias import Copias
        self.copias = Copias(log, decir=self.decir)     # copias de seguridad cifradas (restic)
        from ventana import Ventana
        self.ventana = Ventana(log)                      # minimizarse / ventana pequeña con una sola pantalla
        from disco_portable import DiscoPortable
        self.disco = DiscoPortable(log, avisar=self.tg.enviar)    # el disco USB: copia, instalador y herramientas
        from nexus import Nexus                         # proyecto de redes: personaje IA, contenido y publicación
        self.nexus = Nexus(self.cerebro, self.decir, log, ui=self.ui, estudio=self.estudio, voz=self.voz,
                           avisar=self.tg.enviar, enviar_foto=self.tg.enviar_foto,
                           enviar_documento=self.tg.enviar_documento,
                           es_telegram=lambda: getattr(self._canal, "tg", False))
        self.ui.nexus = self.nexus
        self.tg.retocar = self.nexus.retocar                # contestar a una foto en Telegram = retocarla
        self.tg.para_redes = self.nexus.desde_telegram      # foto/vídeo + «instagram», «todas», «xbox» → lo publica
        self.nexus.tg = self.tg                             # vistas previas con botones Aprobar / Corregir
        self.tg.al_boton = self.nexus.boton
        self.tg.al_corregir = self.nexus.corregir_lote
        from voz_personaje import VozPersonaje             # «pon la voz de Asuka» / «pon tu voz de antes»
        self.voz_personaje = VozPersonaje(self, Voz, log)
        threading.Timer(90, self.nexus.recordar).start()   # una pregunta de Nexus sin contestar se repite al arrancar
        from herramientas import abrir_web as _abrir
        try:                                            # la página de Asuka, solo al encender el portátil
            recien_encendido = float(Path("/proc/uptime").read_text().split()[0]) < 900
        except (OSError, ValueError):
            recien_encendido = True
        if recien_encendido:                            # (no una pestaña nueva en cada reinicio del asistente)
            threading.Timer(45, lambda: _abrir("http://127.0.0.1:8765/nexus")).start()   # solo el panel, sin sus redes
        from visual import Visual                       # diagramas (Archify) y vídeos animados (HyperFrames)
        self.visual = Visual(self.cerebro, self.decir, log, avisar=self.tg.enviar,
                             enviar_documento=self.tg.enviar_documento,
                             es_telegram=lambda: getattr(self._canal, "tg", False),
                             sintetizar=getattr(self.creativo, "sintetizar", None))
        from servicios_ia import ServiciosIA            # Open WebUI, ComfyUI y Linutil, encendidos solo al usarlos
        self.servicios = ServiciosIA(log, decir=self.decir, traducir=self._prompt_ingles,
                                     es_telegram=lambda: getattr(self._canal, "tg", False),
                                     enviar_foto=self.tg.enviar_foto)
        self.saber.nex = self.nex                       # las investigaciones a fondo las redacta Nex
        from practica import Practica                   # poner en práctica lo aprendido, siempre con permiso
        self.saber.practica = Practica(self.saber._ia, self.preguntar, self.decir, self.tg.enviar, log,
                                       ejecutar_orden=self._orden_de_plan, ordenes=ORDENES_CONOCIDAS,
                                       es_telegram=lambda: getattr(self._canal, "tg", False), ui=self.ui)
        self._ultima_entrada: str | None = None
        self._ultima_charla = 0.0
        self._recientes: collections.deque = collections.deque(maxlen=5)   # para no repetirse
        self.sist.arrancar_vigilante()
        self.extras.arrancar_vigilante()
        self.mant.arrancar_vigilante()
        self.cam.arrancar()
        self.sync.arrancar()
        self.correo.arrancar_vigilante()
        threading.Thread(target=self._agente_manana, daemon=True).start()
        self.saber.arrancar()

    def _google_cambia(self) -> None:
        self.ui.enviar(tipo="google", estado=self.google.estado())
        self.sync.pedir()
        if self.google.tiene_cliente and not self.google.conectada and self.google.cfg.get("permisos"):
            self.tg.enviar("⚠️ Google ha retirado el permiso de Jarvis. Di «conecta mi cuenta de Google» delante "
                           "del portátil para volver a conectarlo.")

    # ---------- resumen de la mañana (agente programado)
    @staticmethod
    def _es_hora_resumen() -> bool:
        cfg = leer_config()
        ahora = dt.datetime.now()
        return bool(cfg.get("resumen_activo", True)) and f"{ahora:%H:%M}" >= cfg.get("resumen_hora", "08:00") \
            and ahora.hour < 13

    def _resumen_pendiente(self) -> bool:
        """¿Falta dar hoy el resumen en voz?"""
        return self._es_hora_resumen() and leer_config().get("ultimo_resumen") != dt.date.today().isoformat()

    def _resumen_telegram(self) -> None:
        hoy = dt.date.today().isoformat()
        if leer_config().get("ultimo_resumen_tg") == hoy or not self.tg.activo:
            return
        guardar_config(ultimo_resumen_tg=hoy)
        try:
            self.tg.enviar(self.extras.resumen_dia(para_telegram=True))
        except Exception as e:
            log(f"resumen de la mañana (Telegram): {e!r}")

    def _dar_resumen_manana(self, saludo: bool = True) -> None:
        guardar_config(ultimo_resumen=dt.date.today().isoformat())
        try:
            self.decir(("Buenos días. " if saludo else "") + self.extras.resumen_dia())
        except Exception as e:
            log(f"resumen de la mañana: {e!r}")

    def _agente_manana(self) -> None:
        """A la hora del resumen: por Telegram siempre; en voz cuando la cámara te ve (o a la hora, sin cámara)."""
        time.sleep(90)
        while True:
            try:
                if self._es_hora_resumen():
                    self._resumen_telegram()
                    camara_mira = self.cam.activa and self.cam.disponible
                    if self._resumen_pendiente() and (not camara_mira or self.cam._presente):
                        with self._cerebro:
                            self._dar_resumen_manana()
            except Exception as e:
                log(f"resumen de la mañana: {e!r}")
            time.sleep(30)

    def _bienvenida(self, minutos: float) -> str:
        """Al volver delante de la cámara tras un rato fuera."""
        from sistema import leer_recordatorios
        if self._resumen_pendiente():
            guardar_config(ultimo_resumen=dt.date.today().isoformat())
            try:
                return "Buenos días. " + self.extras.resumen_dia()
            except Exception as e:
                log(f"resumen de la mañana: {e!r}")
        ahora = dt.datetime.now()
        # de madrugada la cámara confunde sombras con caras («has vuelto» cada 20 minutos toda la noche) y tampoco
        # tiene gracia que salude cada vez que te levantas: sin saludos de 0 a 8 ni más de uno por hora
        if ahora.hour < 8 or time.time() - getattr(self, "_ultimo_saludo", 0) < 3600:
            return ""
        self._ultimo_saludo = time.time()
        texto = frase("hola_de_nuevo") if minutos < 90 else \
            f"{frase('hola_de_nuevo')} Has estado fuera unas {round(minutos / 60)} horas."
        proximos = [r for r in leer_recordatorios()
                    if dt.datetime.fromisoformat(r["cuando"]) - ahora < dt.timedelta(hours=3)]
        if proximos:
            r = proximos[0]
            texto += f" Te recuerdo que a las {dt.datetime.fromisoformat(r['cuando']):%H:%M} tienes: {r['texto'] or 'un recordatorio'}."
        return texto

    def _archivo_recibido(self, ruta: Path, es_foto: bool) -> str:
        """Lo que llega por Telegram se abre en la pantalla del portátil (salvo las credenciales de Google)."""
        from herramientas import lanzar
        if ruta.suffix.lower() == ".json" and ruta.stat().st_size < 20000:
            try:
                datos = json.loads(ruta.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                datos = None
            if isinstance(datos, dict) and extraer_cliente(datos):
                ok, mensaje = self.google.guardar_cliente(datos)
                try:
                    ruta.unlink()                       # que no quede una copia suelta en Descargas
                except OSError:
                    pass
                log("telegram: recibidas las credenciales de Google (no se guardan en el registro)")
                return mensaje
            from nexus_kaggle import es_llave, guardar_llave
            if es_llave(datos):
                usuario_k = guardar_llave(datos)
                try:
                    ruta.unlink()
                except OSError:
                    pass
                log("telegram: recibida la llave de Kaggle (guardada en ~/.kaggle, no se escribe aquí)")
                return (f"Llave de Kaggle guardada (cuenta {usuario_k}); he borrado la copia que llegó. Cada semana "
                        "lanzo yo sola un lote de clips en su GPU gratis. Para probar ya: «nexus, lanza kaggle».")
        if es_foto:
            self.vision.recibida_por_telegram(ruta)
        self.ui.enviar(tipo="resultados", titulo="Recibido por Telegram", items=[ruta.name])
        if es_foto:
            self.oficina.ultimo = ruta
            apuntar(ruta, "foto", abierto=True)          # "con esta foto crea un vídeo", "anímala"
            lanzar(["xdg-open", str(ruta)])
            if self.vision.disponible:
                return ("Abierto en el portátil. Si quieres que la mire, pregúntame, por ejemplo: «¿qué es esto?», "
                        "o dime «escanéala» para guardarla como PDF con su texto.")
            return "Abierto en el portátil."
        return self.oficina.recibido(ruta)

    def _transcribir_archivo(self, ruta: str) -> str:
        """Notas de voz de Telegram: ffmpeg las pasa a 16 kHz mono y se transcriben como el micrófono."""
        r = subprocess.run(["ffmpeg", "-nostdin", "-loglevel", "error", "-i", ruta, "-f", "s16le",
                            "-ac", "1", "-ar", str(RATE), "-"], capture_output=True, timeout=120)
        if r.returncode != 0 or not r.stdout:
            log(f"telegram: ffmpeg no pudo leer la nota de voz: {r.stderr[-200:]!r}")
            return ""
        audio = np.frombuffer(r.stdout, dtype=np.int16).astype(np.float32) / 32768.0
        with self._cerebro:
            return self.escuchar(audio)

    def _vocabulario(self) -> str:
        """Nombres propios que el usuario usa (de su memoria y su calendario): así whisper escribe «Serveo» y no
        «Cerveo», o el nombre de su pueblo bien escrito. Se recalcula cada 5 minutos."""
        cache = getattr(self, "_vocab", None)
        if cache and time.time() - cache[0] < 300:
            return cache[1]
        textos = [d.get("dato", "") for d in leer_memoria()]
        try:
            import calendario
            textos += [e.get("texto", "") for e in calendario.proximos(15)]
        except Exception:
            pass
        vistos: dict[str, None] = {}
        for tx in textos:
            for i, w in enumerate(re.findall(r"[A-ZÁÉÍÓÚÑ][\wáéíóúñü]{2,}", tx)):
                if (i > 0 or not tx.startswith(w)) and w.lower() not in (perfil.nombre().lower(), "seat", "mi", "el", "la"):
                    vistos.setdefault(w, None)
        pista = ("Nombres que pueden salir: " + ", ".join(list(vistos)[:30]) + ".") if vistos else ""
        self._vocab = (time.time(), pista)
        return pista

    def escuchar(self, audio: np.ndarray, silencioso: bool = False) -> str:
        """Transcribe una frase: con whisper-large-v3 en Groq si se puede; si no, con el whisper local."""
        if self.cerebro.oido_activo:
            t0 = time.time()
            try:
                texto = self.cerebro.transcribir(audio, pista=self._vocabulario())
                if not silencioso:
                    log(f"oído nube ({time.time() - t0:.1f}s): {texto}")
                return texto
            except Exception as e:
                log(f"oído nube no disponible ({e}); uso el local")
        return self.oido.transcribir(audio, silencioso=silencioso)

    def _preparar_omni(self) -> None:
        """Al arrancar: las claves que ya tiene el asistente también en OmniRoute, y su combinación al día."""
        time.sleep(45)                                  # que OmniRoute termine de arrancar con la sesión
        try:
            if self.omni.activo:
                self.omni.sincronizar_claves()
                log("omniroute: listo como segundo cerebro")
        except Exception as e:
            log(f"omniroute: no he podido prepararlo: {e!r}")

    def _procesar_telegram(self, texto: str) -> dict:
        if re.fullmatch(r"(?i)\W*(c[aá]llate|calla|para|para ya|silencio|basta|stop|shh+)\W*", texto or ""):
            self.callar()                              # «calla» por Telegram: corta lo que esté diciendo
            return {"texto": "Vale, me callo.", "susurro": None, "despues": None, "archivo": None, "origen": "voz"}
        try:
            aviso = self.omni.recibir_clave(texto)       # «clave de gemini AIza…»: a OmniRoute, nunca al registro
        except Exception as e:
            aviso = f"No he podido conectarla: {type(e).__name__}"
        if aviso:
            return {"texto": aviso, "susurro": None, "despues": None, "archivo": None}
        if re.search(r"GOCSPX-[A-Za-z0-9_\-]{10,}", texto):      # secreto de Google: ni al registro ni a la IA
            log("telegram: recibido un secreto de Google como texto; no se procesa")
            return {"texto": ("Eso es el secreto de tu cuenta de Google: no hace falta mandarlo como texto, ya lo "
                              "tengo del archivo. Borra ese mensaje del chat, por seguridad."),
                    "susurro": None, "despues": None, "archivo": None}
        m = re.search(r"(?i)\bpollinations\b\W*(?:token|clave|key)?\W*([A-Za-z0-9_\-\.]{12,})\s*$", texto.strip())
        if m:                                           # clave de Pollinations (imágenes): ni al registro ni a la IA
            guardar_config(pollinations_token=m.group(1))
            log("telegram: recibida una clave de Pollinations (no se guarda en el registro)")
            return {"texto": "Guardada la clave de Pollinations: las imágenes saldrán sin marca de agua y más deprisa. "
                             "Borra ese mensaje del chat, por seguridad.", "susurro": None, "despues": None,
                    "archivo": None}
        m = re.search(r"(?i)\b(?:clave|key|token|api)\s+(?:de\s+)?(pexels|pixabay|coverr)\b\W*([A-Za-z0-9_\-]{16,})\s*$",
                      texto.strip())
        if m:                                           # metraje de stock para MoneyPrinterTurbo: ni al registro ni a la IA
            from nexus_mpt import guardar_clave
            servicio = m.group(1).lower()
            guardar_clave(servicio, m.group(2))
            log(f"telegram: recibida una clave de {servicio} (no se guarda en el registro)")
            return {"texto": f"Guardada la clave de {servicio.capitalize()}: Asuka ya puede hacer vídeos narrados con "
                             "metraje real. Borra tu mensaje con la clave, por seguridad.",
                    "susurro": None, "despues": None, "archivo": None}
        m = re.search(r"(?i)\b(?:voz|voice)\s+(?:de\s+)?eleven\s*labs\W*([A-Za-z0-9]{18,24})\b", texto)
        if m:                                           # qué voz de ElevenLabs usa el personaje de Nexus
            guardar_clave_estudio("elevenlabs_voz", m.group(1))
            return {"texto": "Apuntada la voz de ElevenLabs para el personaje de Nexus.", "susurro": None,
                    "despues": None, "archivo": None}
        m = re.search(r"(?i)\b(?:clave|key|token|api)\s+(?:de\s+)?(musicful|fal(?:\.ai)?|runway|hugging\s*face|hf|eleven\s*labs|sjinn)\b"
                      r"\W*([A-Za-z0-9_\-:.]{16,})", texto) or re.search(r"\b()(hf_[A-Za-z0-9]{30,})\b", texto)
        if m:                                           # claves del estudio: ni al registro ni a la IA
            servicio = normalizar(m.group(1) or "hf").replace(" ", "").replace(".ai", "")
            servicio = "hf" if servicio in ("huggingface", "hf") else servicio
            servicio = "elevenlabs" if servicio.startswith("eleven") else servicio
            guardar_clave_estudio(servicio, m.group(2))
            log(f"telegram: recibida una clave de {servicio} (no se guarda en el registro)")
            return {"texto": comprobar_clave(servicio, m.group(2)) + " Borra tu mensaje con la clave, por seguridad.",
                    "susurro": None, "despues": None, "archivo": None}
        m = re.search(r"(?i)\bclaves?\s+de\s+tik\s?tok\W+([A-Za-z0-9]{10,40})\W+([A-Za-z0-9]{20,64})\b", texto)
        if m:                                           # app de TikTok (Content Posting API): ni al registro ni a la IA
            import nexus_tiktok
            nexus_tiktok.guardar_app(m.group(1), m.group(2))
            log("telegram: recibidas las claves de la app de TikTok (no se guardan en el registro)")
            return {"texto": "Claves de tu app de TikTok guardadas. Ahora dime «nexus, conecta tiktok» y da permiso "
                             "con la cuenta de Asuka. Borra tu mensaje con las claves, por seguridad.",
                    "susurro": None, "despues": None, "archivo": None}
        m = re.search(r"\b(apify_api_[A-Za-z0-9]{20,})\b", texto)
        if m:                                           # clave de Apify (tendencias de TikTok): ni al registro ni a la IA
            import nexus_tendencias
            nexus_tendencias.guardar_clave(m.group(1))
            log("telegram: recibida una clave de Apify (no se guarda en el registro)")
            try:
                aviso = nexus_tendencias.comprobar()
            except Exception as e:
                aviso = f"Clave de Apify guardada (no he podido comprobarla: {type(e).__name__})."
            threading.Thread(target=lambda: self.tg.enviar("Asuka: " + self.nexus.actualizar_tendencias()),
                             daemon=True).start()
            return {"texto": aviso + " Ahora miro las tendencias de TikTok en España. Borra tu mensaje con la clave, "
                             "por seguridad.", "susurro": None, "despues": None, "archivo": None}
        m = re.search(r"\b(sk-or-v1-[A-Za-z0-9]{20,})\b", texto)
        if m:                                           # la clave de OpenRouter (Nex): ni al registro ni a la IA
            log("telegram: recibida una clave de OpenRouter (no se guarda en el registro)")
            ok, mensaje = self.nex.guardar_clave(m.group(1))
            self.cerebro.al_cambiar()
            return {"texto": mensaje, "susurro": None, "despues": None, "archivo": None}
        m = re.search(r"\b(gsk_[A-Za-z0-9]{20,})\b", texto)
        if m:                                           # la clave de Groq: ni al registro ni a la pantalla
            log("telegram: recibida una clave de Groq (no se guarda en el registro)")
            ok, mensaje = self.cerebro.guardar_clave(m.group(1))
            self.cerebro.al_cambiar()
            return {"texto": mensaje, "susurro": None, "despues": None, "archivo": None}
        if RE_SECRETO.search(texto):                       # cualquier otra clave (las de arriba ya tienen su camino): ni a la IA ni al registro
            log("telegram: recibido un mensaje con una clave; no se manda a la IA")
            return {"texto": ("Ese mensaje lleva una clave. No la mando a la IA ni la apunto. Si es para conectar un "
                              "proveedor a OmniRoute, mándamela así: clave de gemini y la clave. Después borra el "
                              "mensaje del chat, por seguridad."),
                    "susurro": None, "despues": None, "archivo": None}
        with self._cerebro:
            self._canal.tg = True
            try:
                auditar("entrada", texto, canal="telegram")
                self.ui.enviar(tipo="texto", usuario="📱 " + texto, jarvis="")
                r = self.procesar(texto)
                self.ui.enviar(tipo="texto", jarvis=r["texto"])
                log(f"Telegram › {texto}  ⇒  {r['texto']}")
                return r
            finally:
                self._canal.tg = False

    def _orden_de_nex(self, orden: str, tg: bool) -> str:
        """Nex (modo agente) le da una orden a Jarvis: pasa solo por las reglas, como las del cerebro."""
        previo = getattr(self._canal, "tg", False)
        self._canal.tg = tg
        try:
            with self._cerebro:
                auditar("entrada", orden, canal="nex")
                r = self.procesar(orden, profundidad=2)
            if r.get("archivo") and tg:
                self.tg.enviar_documento(str(r["archivo"]), Path(str(r["archivo"])).name)
            return r["texto"]
        finally:
            self._canal.tg = previo

    def resumir(self, instruccion: str, texto: str) -> str:
        """La IA solo se usa para resumir lo que las herramientas encuentran."""
        if self.cerebro.activo:
            try:
                return limpiar_respuesta(self.cerebro.chat([
                    {"role": "system", "content": "Eres Jarvis. Respondes en español de España, breve y exacto, "
                                                  "sin listas ni símbolos, para leerse en voz alta."},
                    {"role": "user", "content": f"{instruccion}\n\n---\n{texto[:7000]}"}], max_tokens=500,
                    ligero=True), 4)
            except SinConexion:
                pass
        cuerpo = {
            "model": MODELO_LLM, "stream": False, "keep_alive": RESERVA_OLLAMA,
            "messages": [{"role": "system", "content": "Eres Jarvis. Respondes en español de España, breve, "
                                                       "sin listas ni símbolos, para leerse en voz alta."},
                         {"role": "user", "content": f"{instruccion}\n\n---\n{texto[:5000]}"}],
            "options": {"num_ctx": 2048, "temperature": 0.3, "num_predict": 160},
        }
        try:
            return limpiar_respuesta(ollama("/api/chat", cuerpo, timeout=300)["message"]["content"], 3)
        except (urllib.error.URLError, OSError, KeyError):
            return "no he podido resumirlo"

    def redactar(self, encargo: str) -> str:
        """Redacta un documento completo (para los Word y PDF que se piden por voz)."""
        instrucciones = ("Eres Jarvis y redactas documentos en español de España, bien escritos y útiles. "
                         "Devuelve SOLO el documento: en la primera línea un título corto (sin almohadillas); "
                         "después párrafos separados por una línea en blanco. Para los apartados usa una línea que "
                         "empiece por «## ». Para enumeraciones, líneas que empiecen por guion. Si hace falta una "
                         "tabla, una fila por línea con las columnas separadas por « | » (la primera, la cabecera). "
                         "Puedes resaltar alguna palabra clave con **negrita**. Sin comentarios tuyos antes o después.")
        if re.search(r"(?i)im[aá]gen|foto|ilustr|dibujo|gr[aá]fic", encargo):
            instrucciones += (" El usuario quiere imágenes: añade entre 2 y 3 líneas sueltas, cada una en su sitio, con "
                              "el formato [IMAGEN: descripción visual EN INGLÉS, fotográfica y concreta]. Jarvis las "
                              "pintará y las pondrá en el documento.")
        if self.cerebro.activo:
            try:
                texto = self.cerebro.chat([{"role": "system", "content": instrucciones},
                                           {"role": "user", "content": f"Redacta: {encargo}"}],
                                          max_tokens=3000, temperatura=0.6, timeout=90)
                if texto:
                    texto = re.sub(r"`+", "", texto).strip()
                    lineas = texto.splitlines()
                    if lineas:
                        lineas[0] = lineas[0].strip(" #*")         # el título, limpio
                    return "\n".join(lineas).strip()
            except SinConexion:
                pass
        cuerpo = {
            "model": MODELO_LLM, "stream": False, "keep_alive": RESERVA_OLLAMA,
            "messages": [{"role": "system", "content":
                          "Eres Jarvis y redactas documentos en español de España, bien escritos y útiles. "
                          "Devuelve SOLO el documento: en la primera línea un título corto; después párrafos "
                          "separados por una línea en blanco. Para enumeraciones usa líneas que empiecen por guion. "
                          "Sin markdown, sin asteriscos, sin almohadillas y sin comentarios tuyos antes o después."},
                         {"role": "user", "content": f"Redacta: {encargo}"}],
            "options": {"num_ctx": 4096, "temperature": 0.6, "repeat_penalty": 1.1, "num_predict": 900},
        }
        texto = ollama("/api/chat", cuerpo, timeout=900)["message"]["content"]
        return re.sub(r"[*#`]+", "", texto).strip()

    # ---------- salida
    def _sordo_durante(self, segundos: float) -> None:
        """Otra parte (la configuración) va a hablar por los altavoces: que el micrófono no lo tome por el usuario."""
        if not self.mic:
            return
        self.mic.mudo.set()

        def volver():
            self.mic.vaciar()
            self.mic.mudo.clear()
        threading.Timer(segundos + 0.6, volver).start()

    def decir(self, texto: str, susurro: bool | None = None) -> None:
        texto = con_nombre(texto)                         # el asistente puede llamarse de otra forma
        if not getattr(self._canal, "respondiendo", False) and not self.molestar.permite(texto):
            log(f"Jarvis (no molestar) › {texto}")       # por su cuenta y en silencio: a la pantalla y al móvil
            self.ui.enviar(tipo="texto", jarvis=texto)
            try:
                if self.tg.activo:
                    self.tg.enviar("🔕 " + texto)
            except Exception:
                pass
            return
        with self._voz_lock:
            self._decir(texto, self.sist.susurro if susurro is None else susurro)

    def _decir(self, texto: str, susurro: bool) -> None:
        log(f"Jarvis › {texto}" + (" (susurro)" if susurro else ""))
        self.ui.enviar(tipo="texto", jarvis=texto)
        self.ui.poner_estado("hablando")
        if not self.voz:
            return
        if self.mic:
            self.mic.mudo.set()                       # que no se escuche a sí mismo…
            self._cortar.clear()                      # …pero que se la pueda interrumpir («Athena», «calla», «para ya»)
            if INTERRUMPIR and self.oyente:
                while not self.mic.cola_vigia.empty():
                    self.mic.cola_vigia.get_nowait()
                self.mic.vigia = True
                threading.Thread(target=self._vigilar_interrupcion, args=(texto,), daemon=True,
                                 name="interrupcion").start()
        sonando = None

        def esperar(p) -> None:
            while p.poll() is None:
                if self._cortar.is_set():
                    p.terminate()
                    return
                time.sleep(0.05)
        try:
            frases = [f for f in re.split(r"(?<=[.!?;:])\s+", texto) if f.strip()]
            for i, trozo in enumerate(frases):
                if self._cortar.is_set():
                    break
                wav = TMP / f"frase_{i % 2}.wav"
                self.voz.sintetizar(trozo, wav)
                if susurro:
                    bajar_volumen_wav(wav, VOLUMEN_SUSURRO)
                env = envolvente(wav)
                if sonando:
                    esperar(sonando)
                if self._cortar.is_set():
                    break
                self.ui.enviar(tipo="voz", env=env, paso=0.04)
                sonando = subprocess.Popen(self.voz.player + [str(wav)],
                                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            if sonando:
                esperar(sonando)
        finally:
            if self.mic:
                self.mic.vigia = False
                if self._cortar.is_set():
                    log("interrumpida: me callo")
                    self.ui.poner_estado("escuchando")
                time.sleep(0.25)                      # el eco de la sala
                self.mic.vaciar()
                self.mic.mudo.clear()

    def _decir_respondiendo(self, texto: str) -> None:
        self._canal.respondiendo = True               # (hilo nuevo: que suene aunque esté en «no molestar»)
        self.decir(texto)

    def callar(self) -> None:
        """Corta lo que esté diciendo (por voz, por la pantalla o por Telegram)."""
        self._cortar.set()

    def _vigilar_interrupcion(self, dicho: str) -> None:
        """Mientras habla, escucha a ratos: si oye su nombre o «calla / para ya / basta / stop / espera», se calla.
        Lo que oye de su propia voz (el eco del altavoz) se reconoce por parecerse a lo que está diciendo."""
        palabras_dichas = set(re.findall(r"[a-zñ]+", normalizar(dicho)))
        nombres = set(perfil.variantes())
        trozos: list = []
        con_voz = 0
        ultimo = 0.0
        while self.mic.vigia and not self._cortar.is_set():
            try:
                f = self.mic.cola_vigia.get(timeout=0.3)
            except queue.Empty:
                continue
            nivel = float(np.sqrt(np.mean(f ** 2)))
            trozos.append(f)
            if nivel > self.oyente.umbral() * 1.5:
                con_voz += 1
            if len(trozos) < 80:                       # ventanas de ~2,4 s
                continue
            audio, voz_en_ventana = np.concatenate(trozos), con_voz
            trozos, con_voz = trozos[-10:], 0           # (un poco de solape, para no partir «Athe-na»)
            depurar = (Path.home() / ".cache/jarvis_vigia_debug").exists()
            if depurar:
                log(f"vigía: ventana con voz {voz_en_ventana}/80 (umbral {self.oyente.umbral() * 1.5:.4f})")
            if voz_en_ventana < 12 or time.time() - ultimo < 1.0:
                continue
            ultimo = time.time()
            try:
                if self.cerebro.oido_activo:
                    oido = self.cerebro.transcribir(audio, prompt="", modelo="whisper-large-v3-turbo")   # sin pista
                else:
                    oido = self.oido.transcribir(audio, silencioso=True)
            except Exception:
                continue
            if depurar:
                log(f"vigía oye: «{oido}»")
            resto = es_interrupcion(oido or "", dicho)
            if resto is not None:
                log(f"interrupción: «{oido}»")
                self._tras_interrupcion = resto
                self._cortar.set()
                return

    # ---------- permisos
    def confirmar(self, accion: str) -> bool:
        return self._si_o_no(accion, f"Voy a {accion}. ¿Lo confirmas?")

    def _prompt_ingles(self, texto: str) -> str:
        """Descripción de imagen en inglés para ComfyUI (SD-Turbo entiende mal el español)."""
        if not self.cerebro.activo:
            return texto
        r = self.cerebro.chat([{"role": "system", "content": "Translate the image description into a short, vivid "
                                "English prompt for Stable Diffusion (max 40 words). Reply with the prompt only."},
                               {"role": "user", "content": texto}], max_tokens=120, temperatura=0.4, timeout=20,
                              ligero=True)
        return (r or texto).strip().strip('"')

    def _orden_de_plan(self, texto: str) -> str:
        """Un paso «orden» de un plan de practica.py: se hace como si lo hubiera pedido el usuario."""
        log(f"plan: orden «{texto}»")
        r = self.procesar(texto, 1)
        if r.get("despues"):
            r["despues"]()
        return r.get("texto", "")

    def preguntar(self, pregunta: str) -> bool:
        """Una pregunta de sí o no (por voz o por Telegram)."""
        return self._si_o_no(pregunta, pregunta)

    def _si_o_no(self, accion: str, pregunta: str) -> bool:
        if getattr(self._canal, "tg", False):
            ok = self.tg.preguntar_si(accion, pregunta=pregunta)
            auditar("permiso", accion, aprobado=ok, canal="telegram")
            return ok
        if self.modo_texto:
            resp = input(f"   ⚠ {pregunta} (s/N): ").strip().lower()
            ok = resp in {"s", "si", "sí", "y", "yes"}
        else:
            self.decir(pregunta)
            self.ui.poner_estado("escuchando", "Esperando confirmación")
            audio = self.oyente.frase(max_espera=8)
            resp = self.escuchar(audio).lower() if audio is not None else ""
            ok = bool(re.search(r"\b(s[ií]|confirmo|adelante|vale|hazlo|correcto)\b", resp)) \
                and not re.search(r"\bno\b", resp)
        auditar("permiso", accion, aprobado=ok, respuesta=resp)
        return ok

    # ---------- cerebro
    def procesar(self, entrada: str, profundidad: int = 0) -> dict:
        """Decide la respuesta a una orden (de voz o de Telegram) sin hablar. Devuelve un diccionario."""
        llamado, resto = separar_nombre(entrada)
        if llamado and resto:                          # por Telegram también se escribe "Jarvis, …"
            entrada = resto
        entrada = corregir_oido(entrada)
        pr = getattr(self.saber, "practica", None)     # ¿contesta «sí, hazlo» a un plan de los que propone?
        if profundidad == 0 and pr is not None and pr.pendiente_vigente() and pr.es_respuesta(entrada):
            log(f"plan: respuesta «{entrada}»")
            return {"texto": pr.responder(entrada), "susurro": None, "despues": None, "archivo": None,
                    "origen": "practica"}
        nx = getattr(self, "nexus", None)              # ¿contesta a una pregunta del proyecto Nexus?
        if profundidad == 0 and nx is not None and nx.espera_respuesta() and not es_orden_fija(entrada) \
                and nx.parece_respuesta(entrada):
            try:
                r = nx.responder(entrada)
                return {"texto": r.texto, "susurro": None, "despues": None, "archivo": None, "origen": "nexus"}
            except Exception as e:
                import traceback
                donde = traceback.extract_tb(e.__traceback__)[-1]
                log(f"error en nexus: {e!r} ({Path(donde.filename).name}:{donde.lineno} {donde.name})")
        if profundidad < 2:
            try:
                reescrito = self.aprende.reescribir(entrada, self._ultima_entrada)
            except Exception as e:
                log(f"error en aprendizaje: {e!r}")
                reescrito = None
            if reescrito:
                ordenes, motivo = reescrito
                log(f"aprendizaje: {motivo} → {ordenes}")
                auditar("aprendizaje", motivo, entrada=entrada, ordenes=ordenes)
                if not motivo.startswith("corrección") and profundidad == 0:
                    self._ultima_entrada = entrada
                return self._varias(ordenes, profundidad + 1)
        if profundidad == 0:
            self._ultima_entrada = entrada
            try:
                self.saber.observar(entrada)            # ¿cuenta algo de sí mismo que convenga recordar?
            except Exception as e:
                log(f"error en saber: {e!r}")
        if profundidad < 2 and self.cerebro.activo and es_orden_fija(entrada):
            # una orden fija de la lista («dónde está mi móvil», «qué herramientas de creación tienes»): directa al
            # módulo que la sabe hacer. Más fiable que el cerebro (un modelo de reserva la contestaba inventando)
            # y no gasta cupo. Si ningún módulo la reconoce, decide el cerebro.
            r = self._procesar_una(entrada, 2)
            if r.get("origen") != "llm":
                log(f"orden fija, sin cerebro: {entrada}")
                r["texto"] = variar(r["texto"])
                return r
        if profundidad < 2 and self.cerebro.activo:
            r = self._con_cerebro(entrada)
            if r is not None:
                r["texto"] = variar(r["texto"])
                return r
        r = self._procesar_una(entrada, profundidad)
        r["texto"] = variar(r["texto"])
        return r

    def ordenar_por_escrito(self, texto: str) -> dict:
        """Una orden escrita (POST /orden desde el propio portátil): pasa por el cerebro y las reglas igual que
        hablada, pero no se dice en voz alta. Lo que haya que hacer después (abrir, reproducir…) sí se hace."""
        with self._lock_escrito:
            t0 = time.time()
            texto = separar_nombre(texto)[1] or texto
            log(f"orden escrita: {texto}")
            try:
                r = self.procesar(texto)
            except Exception as e:
                log(f"orden escrita: error {e!r}")
                return {"texto": f"error: {e!r}", "origen": "error", "segundos": round(time.time() - t0, 1)}
            if r.get("despues"):
                threading.Thread(target=r["despues"], daemon=True).start()
            log(f"respuesta escrita ({r.get('origen')}): {r.get('texto', '')[:300]}")
            return {"texto": r.get("texto", ""), "origen": r.get("origen", ""), "archivo": str(r.get("archivo") or ""),
                    "segundos": round(time.time() - t0, 1)}

    def _anotar_dialogo(self, quien: str, texto: str) -> None:
        """Avisos de Athena por Telegram («foto programada a las 20:23», «Publicado → …») y archivos que manda Dani:
        entran en el hilo para que la respuesta siguiente («que salga antes», «guárdalas») tenga contexto."""
        if time.time() - self._ultimo_dialogo > 600:
            self.dialogo = []
        if not isinstance(texto, str):                 # 17/12: un aviso con dict colaba un «content» no válido
            texto = json.dumps(texto, ensure_ascii=False) if isinstance(texto, (dict, list)) else str(texto)
        self.dialogo = (self.dialogo + [{"role": quien, "content": texto[:500]}])[-10:]
        self._ultimo_dialogo = time.time()

    # ---------- cerebro en la nube
    def _con_cerebro(self, entrada: str) -> dict | None:
        t0 = time.time()
        if time.time() - self._ultimo_dialogo > 600:
            self.dialogo = []                             # conversación nueva tras 10 minutos
        tg = getattr(self._canal, "tg", False)
        contexto = {"ordenes": ORDENES_CONOCIDAS, "memoria": memoria_para_ia(), "calendario": self.cal.contexto_ia(),
                    "telegram": tg}
        try:
            from ultimos import contexto_ia as creados_ia
            contexto["creados"] = creados_ia()
        except Exception as e:
            log(f"error en ultimos: {e!r}")
        try:
            contexto["saber"] = self.saber.contexto(entrada)
        except Exception as e:
            log(f"error en saber: {e!r}")
        reciente = entrada + " " + " ".join(d["content"] for d in self.dialogo[-2:])
        if re.search(r"(?i)correo|e-?mail|\bmail|gmail|bandeja|contest|respond|escrib|l[eé]eme|mensaje", reciente):
            contexto["correo"] = self.correo.contexto_ia()
        try:
            plan = self.cerebro.interpretar(entrada, contexto, self.dialogo)
        except (SinConexion, ValueError, KeyError, TypeError) as e:
            log(f"cerebro nube: {e}; sigo en local")
            self.cerebro.al_cambiar()
            return None
        log(f"cerebro ({time.time() - t0:.1f}s): {json.dumps(plan, ensure_ascii=False)[:400]}")
        auditar("cerebro", entrada, plan=plan)
        textos, eventos, despues, archivo, susurro = [], [], [], None, None
        fallos = 0
        for a in plan.get("acciones", [])[:10]:
            if not isinstance(a, dict):
                continue
            tipo = a.get("tipo")
            if tipo not in TIPOS_CEREBRO and not str(tipo).startswith("correo_"):
                # el modelo a veces inventa tipos ("buscar en internet"): se convierte en una orden normal
                extra = a.get("texto") or a.get("consulta") or a.get("tema") or ""
                a = {"tipo": "orden", "texto": f"{str(tipo or '').replace('_', ' ')} {extra}".strip()}
                tipo = "orden"
                log(f"cerebro: tipo desconocido convertido en orden: {a['texto']}")
            try:
                if tipo == "evento":
                    eventos.append(self.cal.anadir_evento(a["fecha"], a.get("hora"), a.get("texto", "")))
                elif tipo == "recordatorio":
                    cuando = dt.datetime.fromisoformat(f"{a['fecha']}T{a.get('hora') or '09:00'}")
                    que = (a.get("texto") or "lo que me pediste").strip()
                    if cuando <= dt.datetime.now():
                        textos.append(f"La hora para «{que}» ya ha pasado. Dime otra.")
                        continue
                    self.sist.programar(cuando, que)
                    self.sist.al_crear(cuando, que)
                    textos.append(f"Te lo recuerdo {self._cuando_hablado(cuando)}: {que}.")
                elif tipo == "temporizador":
                    seg = int(a.get("segundos") or 0)
                    if seg > 0:
                        self.sist.programar(dt.datetime.now() + dt.timedelta(seconds=seg), "temporizador terminado")
                        textos.append(f"Temporizador de {self._duracion(seg)} en marcha.")
                elif tipo == "consultar":
                    textos.append(self.cal.consultar(a["desde"], a.get("hasta") or a["desde"]).texto)
                elif tipo == "borrar_evento":
                    textos.append(self.cal.borrar_id(str(a.get("id", ""))))
                elif tipo == "ver":
                    rv = self.vision.ver(str(a.get("fuente") or "pantalla"), entrada)   # la pregunta tal cual la dijiste
                    textos.append(rv.texto)
                    archivo = archivo or rv.archivo
                elif isinstance(tipo, str) and tipo.startswith("correo_"):
                    textos.append(self.correo.accion(a))
                elif tipo == "dato":
                    textos.append(self._guardar_dato(str(a.get("texto", ""))))
                elif tipo == "orden" and a.get("texto"):
                    # el modelo a veces copia la etiqueta de la lista de órdenes («PC: abre terminal»)
                    orden = re.sub(r"^\s*[A-ZÁÉÍÓÚÑÜ][A-ZÁÉÍÓÚÑÜ ]{1,24}:\s*", "", str(a["texto"])).strip()
                    partes = [x.strip() for x in orden.split(";") if x.strip()]
                    if len(partes) > 1 and all(re.match(VERBOS_ORDEN, normalizar(x)) for x in partes):
                        # varias órdenes juntas («abre el excel X; añade al excel X: …»), pero no si el «;» separa
                        # los datos de una sola («añade al excel X: pan, 2; leche, 6»)
                        r = self._varias(partes, 2)
                    else:
                        r = self.procesar(orden, profundidad=2)
                    no_sabe = lambda x: x.get("origen") == "llm"    # a profundidad 2 = «no lo sé hacer»
                    if no_sabe(r) and normalizar(orden) != normalizar(entrada):
                        r2 = self.procesar(entrada, profundidad=2)       # con tus palabras tal cual
                        if not no_sabe(r2):
                            r = r2
                    if no_sabe(r) and re.match(r"(investiga|aprende|estudia|averigua|informate|documentate)\w*\s+\S",
                                                normalizar(orden)):
                        # «investiga repositorios de github sobre IA», «aprende cómo…»: que lo investigue saber
                        tema = re.sub(r"^\S+\s+(?:sobre |acerca de |de |del |de la )?", "", orden).strip(" .")
                        rs = self.saber.investigar(tema, orden, True)
                        r = {"texto": rs.texto, "susurro": None, "despues": None, "archivo": None, "origen": "saber"}
                    if no_sabe(r):
                        fallos += 1
                        log(f"cerebro: orden que no sé hacer: {orden!r}")
                    textos.append(r["texto"])
                    if r.get("despues"):
                        despues.append(r["despues"])
                    archivo = archivo or r.get("archivo")
                    if r.get("susurro") is not None:
                        susurro = r["susurro"]
            except (KeyError, ValueError, TypeError) as e:
                log(f"cerebro: acción mal formada {a}: {e!r}")
        if eventos:
            textos.insert(0, ("Apuntado en el calendario: " if len(eventos) == 1 else
                              f"Apuntadas {len(eventos)} cosas en el calendario: ") + "; ".join(eventos) + ".")
        respuesta = (plan.get("respuesta") or "").strip()
        if respuesta and any(textos) and "?" not in respuesta and len(respuesta) < 140 and re.match(
                r"(?i)^(voy a|ahora mismo|enseguida|en seguida|vale|perfecto|de acuerdo|hecho|listo|claro|entendido|"
                r"datos? guardados?|he guardado|informaci[oó]n (actualizada|guardada)|apuntado|anotado|buscando|"
                r"me pongo|ahora te|ya est[aá]|te (abro|pongo|busco|ense[nñ]o|muestro|leo|mando|digo)|"
                r"(abrir|pondr|buscar|har|mostrar|ense[nñ]ar|leer|mandar|enviar|reproducir|crear|apagar|"
                r"reiniciar)[eé]\b|\w+r[eé]\b)", respuesta) or (
                respuesta and any(textos) and "?" not in respuesta and len(respuesta) < 140 and
                difflib.SequenceMatcher(None, normalizar(respuesta), normalizar(" ".join(t for t in textos if t))).ratio()
                > 0.45):
            respuesta = ""                                  # el módulo ya lo ha dicho: no repetirlo
        hubo_orden = any(isinstance(a, dict) and a.get("tipo") not in ("dato",) for a in plan.get("acciones", []))
        if (fallos or (hubo_orden and any(textos))) and "?" not in respuesta:
            # con acciones, quien sabe lo que se ha hecho es el módulo: el cerebro se inventaba nombres de archivo
            # y resultados («He creado prueba.xlsx», «Listo, he creado el plano») antes de que existieran
            respuesta = ""
        if respuesta:
            textos.append(respuesta if tg else limpiar_respuesta(respuesta, 5))
        texto = " ".join(dict.fromkeys(t for t in textos if t)).strip() or frase("no_entiendo")
        self.dialogo = (self.dialogo + [{"role": "user", "content": entrada},
                                        {"role": "assistant", "content": texto}])[-12:]
        self._ultimo_dialogo = time.time()
        auditar("respuesta", texto, origen="cerebro", segundos=round(time.time() - t0, 1))

        def todo():
            for d in despues:
                d()
        return {"texto": texto, "susurro": susurro, "despues": todo if despues else None, "archivo": archivo,
                "origen": "cerebro"}

    @staticmethod
    def _cuando_hablado(cuando: dt.datetime) -> str:
        from calendario import fecha_hablada, hora_hablada
        falta = cuando - dt.datetime.now()
        if falta < dt.timedelta(hours=1):
            minutos = max(1, round(falta.total_seconds() / 60))
            return f"dentro de {minutos} minuto{'s' if minutos != 1 else ''}"
        return f"{fecha_hablada(cuando.date())}{hora_hablada(f'{cuando:%H:%M}')}"

    @staticmethod
    def _duracion(seg: int) -> str:
        if seg < 60:
            return f"{seg} segundos"
        m, s = divmod(seg, 60)
        if m < 60:
            return f"{m} minuto{'s' if m != 1 else ''}" + (f" y {s} segundos" if s else "")
        h, m = divmod(m, 60)
        return f"{h} hora{'s' if h != 1 else ''}" + (f" y {m} minutos" if m else "")

    def _guardar_dato(self, dato: str) -> str:
        dato = dato.strip(" .")
        if not dato:
            return ""
        clave = normalizar(dato)
        previos = leer_memoria()
        igual = next((d for d in previos if normalizar(d["dato"]) == clave or
                      difflib.SequenceMatcher(None, normalizar(d["dato"]), clave).ratio() > 0.9), None)
        if igual:
            if time.time() - getattr(self, "_ultimo_dato_dicho", 0) < 120 or igual.get("fecha") == dt.date.today().isoformat() \
                    and igual.get("origen") == "observado":
                self._ultimo_dato_dicho = time.time()
                return f"Lo recordaré: {dato}."            # recién apuntado por el aprendizaje automático
            return "Eso ya lo tenía apuntado."
        previos.append({"dato": dato, "fecha": dt.date.today().isoformat()})
        guardar_memoria(previos)
        self.saber.consolidar_pronto()               # junta duplicados y actualiza lo que haya cambiado
        self.saber.avisar_panel(dato)
        self._ultimo_dato_dicho = time.time()
        return f"Lo recordaré: {dato}."

    def _varias(self, ordenes: list[str], profundidad: int) -> dict:
        textos, despues, archivo, susurro, origen = [], [], None, None, "aprendizaje"
        for o in ordenes:
            r = self.procesar(o, profundidad)
            textos.append(r["texto"])
            if r.get("despues"):
                despues.append(r["despues"])
            archivo = archivo or r.get("archivo")
            susurro = r["susurro"] if r.get("susurro") is not None else susurro
            if len(ordenes) == 1:
                origen = r.get("origen", origen)

        def todo():
            for d in despues:
                d()
        return {"texto": " ".join(t for t in textos if t), "susurro": susurro,
                "despues": todo if despues else None, "archivo": archivo, "origen": origen}

    def _procesar_una(self, entrada: str, profundidad: int) -> dict:
        t0 = time.time()
        for modulo, nombre in ((self.ventana, "ventana"), (self.tareas, "tareas"), (self.disco, "disco_portable"), (self.aprende, "aprendizaje"), (self.molestar, "molestar"), (self.alexa, "alexa"), (self.radio, "radio"), (self.copias, "copias"), (self.voz_personaje, "voz"), (self.nexus, "nexus"), (self.ultimos, "ultimos"), (self.instalar, "instalar"), (self.medios, "medios"), (self.movil, "movil"), (self.asistente, "asistente"), (self.omni, "omniroute"), (self.actualizador, "actualizar"), (self.audio, "audio"), (self.apis, "apis"), (self.servicios, "servicios_ia"), (self.visual, "visual"), (self.nex, "nex"), (self.saber, "saber"), (self.estudio, "estudio"), (self.oficina, "oficina"),
                               (self.creativo, "creativo"), (self.vision, "vision"),
                               (self.correo, "correo"),
                               (self.cal, "calendario"),
                               (self.sist, "sistema"),
                               (self.arch, "archivos"),
                               (self.cam, "camara"),
                               (self.mant, "mantenimiento"), (self.extras, "extras")):
            try:
                rs = modulo.manejar(entrada)
            except Exception as e:                   # un módulo nunca debe tumbar a Jarvis
                log(f"error en {nombre}: {e!r}")
                rs = None
            if rs is not None:
                auditar("respuesta", rs.texto, origen=nombre, segundos=round(time.time() - t0, 1))
                return {"texto": rs.texto, "susurro": rs.susurro, "despues": rs.despues, "archivo": rs.archivo,
                        "origen": nombre}
        respuesta, origen = None, "herramienta"
        try:
            r = self.herr.manejar(entrada)
        except Exception as e:
            log(f"error en herramienta: {e!r}")
            auditar("error", f"herramienta: {e!r}")
            r = None
        if r is not None:
            respuesta = r.texto
            if r.lista:
                self.ui.enviar(tipo="resultados", titulo=r.titulo, items=r.lista)
                if getattr(self._canal, "tg", False):          # en el móvil, la lista también
                    respuesta += "\n" + "\n".join(f"{i + 1}. {x}" for i, x in enumerate(r.lista[:8]))
            auditar("accion", r.titulo or "herramienta", entrada=entrada, lista=r.lista)
        if respuesta is None:
            respuesta = accion_local(entrada, self.confirmar)
            origen = "local"
        if respuesta is None and profundidad >= 2 and self.cerebro.activo:
            return {"texto": NO_SE, "susurro": None, "despues": None, "archivo": None,
                    "origen": "llm"}
        if respuesta is None:
            origen = "llm"
            try:
                respuesta = self._charlar(entrada)
            except (urllib.error.URLError, OSError, KeyError) as e:
                respuesta = "No he podido hablar con el modelo."
                auditar("error", str(e))
            m = re.search(r"ORDEN\s*:\s*(.+)", respuesta)
            if m:
                canon = re.split(r"[.!?]\s", m.group(1).splitlines()[0] + " ")[0].strip(" .\"'«»<>")
                if re.match(r"^(y )?la orden", canon.lower()):
                    canon = ""
                if canon and profundidad < 2 and limpiar_orden(canon) != limpiar_orden(entrada):
                    log(f"IA: «{entrada}» parece la orden «{canon}»")
                    parecido = difflib.SequenceMatcher(None, limpiar_orden(canon), limpiar_orden(entrada)).ratio()
                    # la IA local adivina: si no se parece mucho a lo dicho, se pregunta antes de hacer nada
                    if parecido >= 0.75 or self.preguntar(f"No estoy seguro de haberte entendido. "
                                                         f"¿Quieres que haga esto: {canon}?"):
                        r2 = self.procesar(canon, profundidad + 1)
                        if r2.get("origen") != "llm":
                            return r2
                    else:
                        log(f"IA: no confirmado «{canon}» (parecido {parecido:.2f})")
                        auditar("respuesta", "no confirmado", origen="local")
                        return {"texto": "Vale, no hago nada. Dímelo con otras palabras.", "susurro": None,
                                "despues": None, "archivo": None, "origen": "local"}
                respuesta = frase("no_entiendo")
            else:
                self.historial += [{"role": "user", "content": entrada}, {"role": "assistant", "content": respuesta}]
        auditar("respuesta", respuesta, origen=origen, segundos=round(time.time() - t0, 1))
        return {"texto": respuesta, "susurro": None, "despues": None, "archivo": None, "origen": origen}

    def _charlar(self, entrada: str) -> str:
        ahora = time.time()
        if ahora - self._ultima_charla > OLVIDAR_CHARLA:
            self.historial = []                       # conversación nueva: no arrastra la anterior
        self._ultima_charla = ahora
        mensajes = self.historial + [{"role": "user", "content": entrada}]
        respuesta = preguntar_llm(mensajes)
        if "ORDEN" not in respuesta and any(
                difflib.SequenceMatcher(None, respuesta.lower(), r.lower()).ratio() > 0.72 for r in self._recientes):
            log("IA: respuesta repetida, pido otra")
            respuesta = preguntar_llm(mensajes, temperatura=1.0,
                                      extra=f"Hace poco ya dijiste: «{self._recientes[-1]}». Responde de forma "
                                            "distinta, con otras palabras y otro enfoque.")
        if "ORDEN" not in respuesta:
            self._recientes.append(respuesta)
        return respuesta

    def responder(self, entrada: str) -> None:
        auditar("entrada", entrada)
        self.ui.enviar(tipo="texto", usuario=entrada, jarvis="")
        self.ui.poner_estado("pensando")
        previo = getattr(self._canal, "respondiendo", False)
        self._canal.respondiendo = True                  # lo que se diga ahora es la respuesta: siempre suena
        try:
            with self._cerebro:
                r = self.procesar(entrada)
                if r.get("archivo") and str(r["archivo"]).endswith(".jpg"):   # la foto de la cámara se ve en el portátil
                    from herramientas import lanzar
                    lanzar(["xdg-open", r["archivo"]])
                if r.get("archivo") and Path(str(r["archivo"])).is_file() and re.search(
                        r"(?i)\b(m[aá]nd|env[ií]|p[aá]s)\w*|\b(telegram|m[oó]vil)\b", entrada):
                    a = str(r["archivo"])                 # «haz una captura y mándamela a Telegram» dicho en voz alta
                    if a.lower().endswith((".png", ".jpg", ".jpeg")):
                        self.tg.enviar_foto(a, Path(a).name)
                    else:
                        self.tg.enviar_documento(a, Path(a).name)
                    r["texto"] = (r["texto"] or "").rstrip(". ") + ". Te la he mandado por Telegram."
                self.decir(r["texto"], susurro=r["susurro"])
                if r["despues"]:
                    r["despues"]()
        finally:
            self._canal.respondiendo = previo

    # ---------- arranque
    def saludar(self) -> None:
        h = dt.datetime.now().hour
        saludo = "Buenos días" if 6 <= h < 14 else "Buenas tardes" if 14 <= h < 21 else "Buenas noches"
        quien = (perfil.perfil().get("usuario") or {}).get("nombre") or USUARIO
        nombre = f", {quien}" if quien else ""
        aviso = frase("aviso_voz") if not self.modo_texto else "Escríbeme cuando quieras."
        # Sin cerebro en la nube, se carga ya la IA local para que la primera respuesta sea rápida. Con él, la local
        # es solo de reserva: no se precarga (ocupa 1,3 GB y la gráfica nada más encender).
        if not self.cerebro.activo and IA_LOCAL[0]:
            threading.Thread(target=lambda: preguntar_llm([{"role": "user", "content": "hola"}], 1), daemon=True).start()
        self.tg.arrancar()
        self.cerebro.al_cambiar()
        self.ui.enviar(tipo="google", estado=self.google.estado())
        self.extras.actualizar_panel()
        self.sist.esperar_musica()                    # si suena la música de arranque, saluda al terminar
        self.decir(f"{saludo}{nombre}. {frase('en_linea')} {aviso}")
        # Primer saludo de la mañana: el resumen del día (si ya es la hora y no se ha dado)
        if self._resumen_pendiente():
            self._dar_resumen_manana(saludo=False)
        self.tg.anunciar_codigo()
        if not perfil.perfil().get("instalado"):         # PC o disco nuevos: la configuración se abre sola
            try:
                from herramientas import abrir_web
                abrir_web("http://127.0.0.1:8765/asistente")
                self.decir("Soy tu asistente nuevo. Te he abierto la configuración para dejarme a tu gusto.")
            except Exception as e:
                log(f"no he podido abrir la configuración: {e}")
        auditar("inicio", "sesion", llm=MODELO_LLM, modo="texto" if self.modo_texto else "voz")

    # ---------- bucles
    def bucle_voz(self) -> None:
        self._canal.respondiendo = True      # todo lo que se dice desde este hilo es contestar al usuario
        en_conversacion_hasta = 0.0
        while True:
            conversando = time.time() < en_conversacion_hasta
            self.ui.poner_estado("escuchando" if conversando else "reposo")
            espera = max(0.5, en_conversacion_hasta - time.time()) if conversando else None
            audio = self.oyente.frase(max_espera=espera)
            if audio is None:
                en_conversacion_hasta = 0.0
                continue
            if not conversando:
                # Filtro barato: solo miramos los 2,5 primeros segundos buscando "Jarvis".
                # La tele o una conversación larga se descartan en ~1 s en vez de transcribirse enteras.
                cabeza = self.oido.transcribir(audio[: int(RATE * 2.5)], silencioso=True)
                if not separar_nombre(cabeza)[0]:
                    continue
            self.ui.poner_estado("analizando")
            texto = self.escuchar(audio)
            if not texto:
                continue
            llamado, resto = separar_nombre(texto)
            if not llamado and not conversando:
                continue                              # no iba con Jarvis: ni se responde ni se guarda
            if llamado and not resto:
                self.decir(frase("si"))
                self.ui.poner_estado("escuchando")
                audio = self.oyente.frase(max_espera=8)
                if audio is None:
                    continue
                self.ui.poner_estado("analizando")
                resto = self.escuchar(audio)
                otra_vez, sin_nombre = separar_nombre(resto or "")
                if otra_vez:                          # "Jarvis, abre la terminal" después del "¿Sí?"
                    resto = sin_nombre
                if not resto:
                    continue
            peticion = resto if llamado else texto
            if re.fullmatch(r"(gracias|nada|eso es todo|ya est[aá]|olv[ií]dalo)[.!]*", peticion.lower().strip()):
                self.decir(frase("de_nada"))
                en_conversacion_hasta = 0.0
                continue
            self.responder(peticion)
            if self._cortar.is_set():                 # la han cortado: lo que dijo al cortarla, o se queda escuchando
                self._cortar.clear()
                siguiente, self._tras_interrupcion = self._tras_interrupcion, ""
                if siguiente:
                    self.responder(siguiente)
                    self._cortar.clear()
            en_conversacion_hasta = time.time() + SEGUIMIENTO if SEGUIMIENTO > 0 else 0.0

    def bucle_texto(self) -> None:
        self._canal.respondiendo = True
        while True:
            self.ui.poner_estado("reposo")
            try:
                entrada = input("Tú › ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if entrada.lower() in {"salir", "exit", "quit"}:
                break
            if entrada:
                self.responder(entrada)


def calibrar() -> None:
    mic = Microfono()
    print("Habla y calla para ver los niveles. Ctrl+C para salir.\n")
    try:
        while True:
            f = mic.leer(1)
            if f is not None:
                n = float(np.sqrt(np.mean(f ** 2)))
                print(f"{n:.4f} " + "█" * int(min(60, n * 600)), flush=True)
    except KeyboardInterrupt:
        pass


def main() -> None:
    ap = argparse.ArgumentParser(description="Jarvis v2")
    ap.add_argument("--texto", action="store_true", help="escribir por teclado en vez de escuchar")
    ap.add_argument("--mudo", action="store_true", help="sin voz")
    ap.add_argument("--calibrar", action="store_true", help="ver el nivel del micrófono")
    args = ap.parse_args()
    try:                                                  # las claves, solo legibles por la persona
        from secretos import asegurar_permisos
        corregidas = asegurar_permisos()
        if corregidas:
            log("claves protegidas (600): " + ", ".join(corregidas))
    except Exception as e:
        log(f"no he podido revisar los permisos de las claves: {e}")
    if args.calibrar:
        return calibrar()
    j = Jarvis(modo_texto=args.texto, mudo=args.mudo)
    j.saludar()
    try:
        j.bucle_texto() if args.texto else j.bucle_voz()
    except KeyboardInterrupt:
        pass
    auditar("fin", "sesion")


if __name__ == "__main__":
    main()
