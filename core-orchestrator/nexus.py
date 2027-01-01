"""
Proyecto NEXUS: un personaje de IA declarado (influencer virtual) en TikTok, Instagram, YouTube, X, Twitch,
Pinterest y correo, llevado por el asistente paso a paso y preguntando lo que necesita.

  «proyecto nexus», «sigue con nexus», «en qué paso va nexus»   → dice el paso y hace la pregunta que toque
  (la respuesta se dice normal: «la tercera», «Vexara», «sí», «cámbiale el pelo a más corto»…)
  «nexus: vuelve al paso de las bios», «nexus: haz otro vídeo», «nexus: ideas de vídeos», «abre el panel de nexus»
  «nexus: prepara un clip en deevid / opengen / viggle», «nexus: ya tengo el clip», «nexus: material»,
  «nexus: aprueba la foto 12», «nexus: quita la foto 12»

Material propio del personaje (lo usa antes que generar nada):
  ~/jarvis/nexus/referencias/  fotos del personaje + indice.json (escena y si es «publica», «revisar» o «no»)
  ~/jarvis/nexus/clips/        clips hechos en DeeVid, OpenGen, Viggle… + indice.json
En los vídeos, cada escena sale de una categoría al azar según la mezcla elegida por la persona (por defecto 60 %
verdes «publica», 35 % ámbar «revisar», 5 % rojas «no»): «nexus: mezcla 60 35 5». La foto de perfil, solo verdes.
Diario: todo lo que pasa con el personaje (preguntas, respuestas, vídeos, material, publicaciones y comentarios)
se apunta en ~/jarvis/nexus/diario.jsonl y se ve en el panel, que se abre solo al arrancar.

Lo que hace el asistente: nombre, biblia del personaje, retratos (FLUX), biografías por red con el aviso de IA,
guiones, voz, vídeos verticales y el calendario. Lo que hace la persona (las redes lo exigen): crear cuentas,
verificarlas con su móvil y dar permiso a las conexiones oficiales de publicación.

Todo se guarda en ~/jarvis/nexus/ y se ve en http://127.0.0.1:8765/nexus.
"""

from __future__ import annotations

import json
import random
import re
import threading
import sys
import time
from pathlib import Path
from typing import Callable

from shutil import copy as shutil_copy

from herramientas import abrir_web, normalizar
from perfil import DATOS
from sistema import Respuesta
import fiestas as _fiestas                      # 24/12/2026: calendario de fiestas de Asuka

NX = DATOS / "nexus"
ESTADO = NX / "estado.json"
REF, CLIPS = NX / "referencias", NX / "clips"
ENTORNO = NX / "entorno"   # su mundo sin ella: su cuarto, su colección, sus perras (fotos de la persona)
SUBIR = {   # dónde se publica a mano en cada red (mientras no haya conexión oficial)
    "tiktok": {"subir": "https://www.tiktok.com/tiktokstudio/upload"},
    "instagram": {"subir": "https://www.instagram.com/"},
    "youtube": {"subir": "https://studio.youtube.com/"},
    "x": {"subir": "https://x.com/compose/post"},
    "twitch": {"subir": "https://dashboard.twitch.tv/"},
    "pinterest": {"subir": "https://www.pinterest.es/pin-creation-tool/"},
    "facebook": {"subir": "https://www.facebook.com/"},
}
DESCARGAS = [Path.home() / "Descargas", Path.home() / "Downloads"]
# Webs de vídeo con crédito gratis que usa la persona con SU cuenta (Athena prepara la foto y la instrucción, ella pulsa
# «generar» y se lo manda). (nombre, dirección, cuándo vuelve el crédito: dia | mes | nunca). En orden de preferencia.
WEBS_CLIP = {
    "kling": ("Kling", "https://app.klingai.com/global/image-to-video", "mes"),
    "dreamina": ("Dreamina", "https://dreamina.capcut.com/ai-tool/video/generate", "dia"),
    "capcut": ("CapCut", "https://www.capcut.com/es-es/tools/ai-video-generator", "dia"),
    "vidu": ("Vidu", "https://www.vidu.com/create/img2video", "mes"),
    "firefly": ("Adobe Firefly", "https://firefly.adobe.com/generate/video", "dia"),   # sin marca de agua, según Adobe
    "pixverse": ("PixVerse", "https://app.pixverse.ai/", "dia"),                       # 30 créditos al día, 540p
    "krea": ("Krea", "https://www.krea.ai/video", "dia"),
    "vheer": ("Vheer", "https://vheer.com/image-to-video", "dia"),                     # sin registro
    "pippit": ("Pippit", "https://www.pippit.ai/", "dia"),
    "apob": ("Apob", "https://www.apob.ai/", "dia"),
    "invideo": ("InVideo AI", "https://invideo.io/", "semana"),
    "deevid": ("DeeVid", "https://deevid.ai/es/model/h3", "dia"),
    "opengen": ("OpenGen", "https://opengen.ai/video", "dia"),
    "viggle": ("Viggle", "https://viggle.ai", "dia"),
    "hailuo": ("Hailuo (MiniMax)", "https://hailuoai.video/", "nunca"),               # solo créditos de bienvenida
    "sjinn": ("SJinn", "https://sjinn.ai/", "nunca"),
    "pika": ("Pika", "https://pika.art/", "nunca"),                                    # ya sin créditos gratis al mes
    "metaai": ("Meta AI", "https://www.meta.ai/", "dia"),                      # «Imagine» y «animar», con su cuenta de Meta
    "wanweb": ("Wan (web oficial)", "https://create.wan.video/", "dia"),       # Wan 2.5+ con créditos diarios
    "hedra": ("Hedra", "https://www.hedra.com/app/video", "mes"),             # ella hablando con SU voz (300 créditos/mes)
    "heygen": ("HeyGen", "https://app.heygen.com/", "mes"),                   # foto que habla con su audio (pocos al mes)
    "vidnoz": ("Vidnoz", "https://www.vidnoz.com/talking-photo.html", "dia"), # foto que habla, crédito diario
    "nanobanana": ("Nano Banana (Gemini)", "https://gemini.google.com/app", "dia"),   # fotos nuevas con su misma cara
}
# Webs quitadas por Dani: lo que hacían no se parecía a Asuka. No se vuelven a ofrecer.
WEBS_QUITADAS = {r"google flow|\bflow\b": "Google Flow (Veo): sus vídeos no se parecían a Asuka (10/11/2026)"}
TIPO_WEB = {"hedra": "habla", "heygen": "habla", "vidnoz": "habla", "nanobanana": "foto"}                       # las demás: clip con movimiento
ALIAS_WEB = {"cap cut": "capcut", "capcut": "capcut", "dreamina": "dreamina", "pixverse": "pixverse", "pix verse": "pixverse",
             "krea": "krea", "pika": "pika", "kling": "kling", "clin": "kling", "hailuo": "hailuo",
             "minimax": "hailuo", "deevid": "deevid", "opengen": "opengen", "open gen": "opengen", "viggle": "viggle",
             "sjinn": "sjinn", "hedra": "hedra", "nano banana": "nanobanana", "nanobanana": "nanobanana",
             "gemini": "nanobanana", "vidu": "vidu",
             "firefly": "firefly", "adobe": "firefly", "vheer": "vheer", "pippit": "pippit", "apob": "apob",
             "invideo": "invideo", "in video": "invideo", "heygen": "heygen", "hey gen": "heygen", "vidnoz": "vidnoz",
             "gidnoz": "vidnoz", "vidnos": "vidnoz", "dreamina": "dreamina", "meta ai": "metaai", "meta": "metaai",
             "wan video": "wanweb", "wan web": "wanweb", "vigier": "viggle", "vigle": "viggle"}
VOZ_DESC = ["Young adult woman from Spain, about 24, warm slightly husky mid-low voice, confident and playful, dry "
            "sarcastic humor, natural Castilian Spanish accent, relaxed pace, like a gamer streamer talking to her chat",
            "Young adult woman from Madrid, clear bright voice with a teasing tone, energetic but not shouting, quick "
            "witty delivery, Castilian Spanish accent, sounds like a popular tech and gaming creator",
            "Young adult woman from Spain, low smooth calm voice, deadpan and ironic, slightly raspy, confident, "
            "Castilian Spanish accent, unhurried like a late-night streamer"]
MEZCLA = {"publica": 60, "revisar": 35, "no": 5}
VOZ_TEXTO = "Hola, soy {n}. Gamer, friki del anime y del gimnasio. Y no, no vengo a caerte bien."
def _apaisado(video: Path) -> bool:
    import subprocess
    try:
        r = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=width,height",
                            "-of", "csv=p=0", str(video)], capture_output=True, text=True, timeout=30)
        w, h = (int(x) for x in r.stdout.strip().split(",")[:2])
        return w > h
    except Exception:
        return False


HORA_MOV = {"tiktok": "20:00", "instagram": "20:30", "facebook": "21:00", "youtube": "21:15"}   # las 20 es su mejor hora
REDES = {
    "tiktok": {"nombre": "TikTok", "alta": "https://www.tiktok.com/signup", "bio": 80,
               "perfil": "https://www.tiktok.com/@{u}"},
    "instagram": {"nombre": "Instagram", "alta": "https://www.instagram.com/accounts/emailsignup/", "bio": 150,
                  "perfil": "https://www.instagram.com/{u}/"},
    "youtube": {"nombre": "YouTube", "alta": "https://www.youtube.com/create_channel", "bio": 1000,
                "perfil": "https://www.youtube.com/@{u}"},
    "x": {"nombre": "X", "alta": "https://x.com/i/flow/signup", "bio": 160, "perfil": "https://x.com/{u}"},
    "twitch": {"nombre": "Twitch", "alta": "https://www.twitch.tv/signup", "bio": 300, "perfil": "https://www.twitch.tv/{u}"},
    "pinterest": {"nombre": "Pinterest", "alta": "https://www.pinterest.es/business/create/", "bio": 500,
                  "perfil": "https://www.pinterest.es/{u}/"},
    "facebook": {"nombre": "Facebook (página)", "alta": "https://www.facebook.com/pages/create", "bio": 255,
                 "perfil": "https://www.facebook.com/{u}"},
}
GUIA_ALTA = {
    "tiktok": "Regístrate con el correo del personaje y el usuario. Luego: Perfil → menú → Herramientas para creadores → "
              "cambia a cuenta de empresa o creador. Pon la foto y la bio del panel.",
    "instagram": "Regístrate con el correo del personaje. Luego: Configuración → Tipo de cuenta → Cuenta profesional → Creador. "
                 "Pon foto y bio. (Para publicar sola necesitaré una página de Facebook enlazada: lo vemos en las conexiones.)",
    "youtube": "Entra con el Gmail del personaje y crea el canal con el nombre del personaje. Pon foto, banner y descripción "
               "del panel. En Configuración del canal → Opciones avanzadas, marca que el contenido está alterado o es sintético cuando toque.",
    "x": "Regístrate con el correo del personaje y el usuario. Pon foto, banner y bio. En Configuración → Privacidad → "
         "Contenido, marca la cuenta como automatizada/IA si te lo pide.",
    "twitch": "Regístrate con el usuario del personaje. Pon foto y bio. (Twitch es en directo: lo usaremos más adelante.)",
    "pinterest": "Crea una cuenta de empresa con el correo del personaje. Categoría: Entretenimiento. Pon foto y bio.",
    "facebook": "En Facebook el personaje va como PÁGINA, no como perfil de persona (Meta cierra los perfiles que no son "
                "de una persona real). Entra con tu propio Facebook → Páginas → Crear página: nombre del personaje, "
                "categoría «Creador digital», foto y bio del panel. Luego, en la página: Configuración → Cuentas "
                "vinculadas → Instagram, y enlaza su Instagram (hace falta para que yo publique en Instagram). Como "
                "usuario, apúntame el nombre de la página que sale en su dirección (facebook.com/…).",
}
ORDEN = ["nombre", "biblia", "retrato", "bios", "correo", "cuentas", "voz", "primer_video", "conexiones", "rutina"]
PANEL = ("id", "hechos", "orden", "titulos", "pregunta", "ocupado", "refrescado", "cola", "videos", "portadas",
         "perfil", "cuentas", "redes", "enlaces", "subida", "conectadas", "youtube", "comentarios", "referencias",
         "clips", "mezcla", "estadisticas", "mejores", "diario", "archivos", "prompts_lista", "prompts_pendientes",
         "todo_hecho", "aprobacion", "aprobacion_horas", "auto_publicar", "ui_v", "web_admin")   # claves que usa ui/nexus.html
TITULOS = {"nombre": "Nombre y usuario", "biblia": "Biblia del personaje", "retrato": "Retrato y foto de perfil",
           "bios": "Biografías por red", "correo": "Correo del personaje", "cuentas": "Cuentas en las redes",
           "voz": "Voz del personaje", "primer_video": "Primer vídeo", "conexiones": "Publicación automática",
           "rutina": "Calendario y rutina"}
# Transparencia mínima (lo que exigen las redes y la ley europea, nada más): una marca corta en la bio y la etiqueta
# oficial «contenido generado con IA» de cada red al publicar. No lo repite en vídeos, textos ni comentarios; pero si
# alguien pregunta en serio si es real o una IA, NUNCA lo niega: lo reconoce en una frase, en su tono, y sigue.
TRANSPARENCIA = ("No menciona que es una IA ni que la gestiona una IA en vídeos, textos ni comentarios. Si alguien le "
                 "pregunta en serio si es real, una persona o una IA, no lo niega nunca: lo reconoce en una frase corta, "
                 "con humor y en su tono, y vuelve al tema.")
BASE = ("Influencer virtual (personaje digital). Mujer joven pelirroja, gamer y friki: anime "
        "(Solo Leveling), videojuegos, gimnasio y tecnología. Aspecto fijo (el de sus fotos de referencia): pelo rojo intenso, "
        "largo y ondulado, gafas finas de montura metálica, piel clara, gargantilla negra; setup gamer con neones morados. "
        "Estética oscura y cinematográfica. Personalidad directa, "
        "ruda pero inteligente, con humor seco y coqueta; nunca ofensiva. Habla español de España.")

# ------------------------------------------------------------------ ritmo diario (desde el 9 nov 2026)
# Cada día: 4 fotos (mañana, mediodía, tarde y noche) y 2 vídeos (el del día y un reel de fotos). Las fotos se crean ese mismo día a partir de las
# suyas (referencias), con prompts que escribe la IA: peinado, ropa, postura y sitio distintos cada vez.
FRANJAS = {
    "mañana": {"desde": 6, "limite": "09:15", "publicar": ("09:00", "10:15"),
               "momentos": "paseo temprano por Sevilla con la luz del amanecer; rutina de mañana junto a la ventana; "
                           "estirando o yoga al sol; gimnasio a primera hora; recién levantada, despeinada en la cama; "
                           "eligiendo ropa frente al espejo; saliendo de casa con la mochila; en bici por el parque",
               "luz_en": "soft warm sunrise light or bright morning daylight"},
    "mediodía": {"desde": 8, "limite": "13:15", "publicar": ("13:30", "14:30"),
                 "momentos": "de compras por el centro; paseando junto al río; en la universidad con los libros; "
                             "mercado de abastos mirando los puestos; selfie al sol en un mirador; sentada en un banco del "
                             "parque; en la Plaza de España; esperando el metro o el tranvía",
                 "luz_en": "bright natural midday daylight, soft shade, her face well lit"},
    "tarde": {"desde": 12, "limite": "19:00", "publicar": ("19:30", "21:00"),
              "momentos": "jugando en su setup gamer con neones; gimnasio por la tarde; trabajando con el portátil; "
                          "apoyada en una barandilla al atardecer; paseo con la ciudad iluminada; junto a su moto al "
                          "atardecer; sofá con manta y mando; tienda de cómics o de videojuegos; puente de Triana",
              "luz_en": "golden hour sunset light or warm evening lights, her face well lit"},
    "noche": {"desde": 14, "limite": "21:30", "publicar": ("22:00", "23:00"),
              "momentos": "partida de noche en su setup gamer con neones; noche de pelis en el sofá con manta; salida de "
                          "noche por Sevilla con las luces de la ciudad; concierto o bar con música; skincare antes de "
                          "dormir con luz cálida; leyendo manga en la cama; azotea con la ciudad iluminada",
              "luz_en": "warm night lights, neon or city lights, her face well lit, no harsh flash"},
}
# Lo pidió Dani el 14/11/2026: el máximo de fotos al día que se pueda sostener (4 franjas = 4 fotos diarias en
# Instagram, Facebook y Pinterest). Más de 4 en el feed le quitaría alcance a cada una (el algoritmo reparte peor).
PEINADOS_EN = ["high ponytail with loose waves", "long loose voluminous curly hair", "two long braids",
               "a messy high bun with loose strands", "half-up half-down hairstyle", "a side fishtail braid",
               "boxer braids", "a low ponytail over one shoulder", "space buns", "wet-look hair after the gym",
               "hair tucked behind one ear, the rest loose", "a claw-clip twist updo"]
# «picante» dentro de las normas: como sus fotos de referencia. Instagram y TikTok cierran cuentas por desnudos o
# contenido sexual, y los editores de imagen gratis lo rechazan: el límite es firme.
ESTILO = ("Estilo sensual, coqueto y seguro de sí mismo, como en sus fotos: escotes, tops cortos, vestidos ajustados, "
          "ropa deportiva ceñida, minifaldas, chaquetas de cuero; bikini solo en playa o piscina. Mirada pícara, poses "
          "con actitud. Límite firme: nada de desnudos, transparencias, lencería sola, poses sexuales ni nada que "
          "incumpla las normas de Instagram y TikTok.")
TENDENCIAS = ["foto espontánea que parece hecha por una amiga (candid), no de estudio",
              "retrato de calle con el fondo desenfocado de forma natural (objetivo de 50 mm)",
              "mirada por encima del hombro", "foto natural con algo de grano y luz real",
              "outfit check de cuerpo entero", "momento cotidiano con un detalle gracioso",
              "estética acogedora de la época (manta, jersey gordo, luz cálida)",
              # patrones de Awesome-Nano-Banana-images (casos virales de edición conservando la identidad)
              "POV desde el móvil de quien está con ella, como si te mirara a ti",
              "foto de cámara analógica con flash directo, de noche, algo quemada y con grano",
              "plano medio con objetivo de 35 mm y luz de ventana suave, como de revista",
              "retrato con luz de ventana lateral y sombras suaves en la cara"]
HABLA = ("Escríbelo como se HABLA, no como se escribe: frases cortas, alguna larga que se enrede un poco, muletillas "
         "naturales con moderación (bueno, mira, a ver, en plan, tía, vamos), alguna pregunta a quien la ve, una "
         "autocorrección o un comentario de pasada; puntuación que marque las pausas (comas, puntos suspensivos). "
         "Nada de frases de anuncio (descubre, no te lo pierdas, increíble), ni listas, ni palabras que no diría una "
         "chica de Sevilla de 25 años.")
# Lo que hace crecer una cuenta en 2026 (investigado para Dani el 14/11/2026; resumen en saber/notas/crecimiento-asuka.md).
# Instagram reparte a gente nueva sobre todo por ENVÍOS (compartir por privado), luego tiempo de visionado y «me gusta»
# por alcance; funciona como buscador (palabras clave en el texto > montones de hashtags) y premia lo original.
CRECIMIENTO = ("Para que crezca: 1) escribe pensando en que alguien lo MANDE a un amigo (lo que más reparte Instagram a "
               "gente nueva): una frase que invite a enviarlo o etiquetar («mándaselo a tu dúo de partidas», «etiqueta "
               "a quien…»), sin pedir «me gusta» ni «sígueme»; 2) la primera frase es el gancho: una pregunta o algo que "
               "dé ganas de contestar; 3) mete en la primera frase 1-2 palabras que la gente busca (gamer, anime, "
               "outfit, setup, el juego o la serie que toque, a veces Sevilla), sin repetir la fórmula de los últimos "
               "días (nada de empezar siempre por «Sevilla en otoño…»): Instagram ya funciona como buscador; 4) pocos hashtags, de nicho y "
               "concretos, nunca genéricos (#love, #instagood) ni de sorteos; 5) si es útil (outfit, setup, sitio), "
               "invita a guardarlo; 6) si encaja, sigue una pequeña historia de días anteriores (series que enganchan).")
# Medidas buenas de cada red para las FOTOS (ancho, alto): Instagram, Facebook y X a 4:5; Pinterest a 2:3.
MEDIDA_FOTO = {"instagram": (1080, 1350), "facebook": (1080, 1350), "x": (1080, 1350), "pinterest": (1000, 1500)}
# A qué redes va cada tipo de vídeo (lo pidió Dani el 10/11/2026)
REDES_VIDEO = {"musical": ("tiktok", "youtube"),                                       # videoclips de sus canciones
               "asmr": ("tiktok", "youtube"),                                          # ASMR sin hablar (12/11/2026)
               "normal": ("tiktok", "instagram", "facebook", "youtube")}              # edits (X fuera desde el 14/11/2026)
REALISMO = ("A single photograph (one frame: not a collage, grid, triptych or split screen, no borders). "
            "Photorealistic real photo taken with a smartphone or DSLR, natural skin texture with pores, realistic "
            "light and shadows, correct anatomy and hands, sharp focus, no plastic or AI look.")
# Lo que delató a las fotos del 10/11/2026: una mano de más en el micro, una taza mientras canta rock y el café
# dentro del plato. Krea 2 arrastra objetos y manos de la foto de base: se pide coherencia y se revisa después.
COHERENCIA = ("Exactly two arms and two hands, both hers, with natural fingers. Her hands are empty or do one simple thing "
              "(in her pockets, on a railing, on a bag strap). No game controllers or phones in her hands; a game controller "
              "only ever appears at home next to her gaming setup, NEVER outdoors, in the street, in a park or in a "
              "shop. No cups, mugs, glasses or bottles "
              "anywhere in the picture unless the scene is about drinking, and then exactly ONE in the whole image. No "
              "microphone unless she is on a stage. Dry leaves only outdoors, never inside a room or on a bed. No "
              "cartoon or anime characters, logos, prints or text on her clothes, mugs or posters: plain clothes. No "
              "umbrella indoors. Clothes that fit the season and the weather. Preferably framed from the chest up "
              "with her hands out of the frame (hands are where AI fails). Nothing from the "
              "reference photo that does not belong in the new scene.")
REALISMO_BASE = REALISMO                                     # sin COHERENCIA: para retoques que Dani pide a propósito
REALISMO = REALISMO + " " + COHERENCIA
# 13/12/2026: identidad reconocible (pilares y secciones semanales). Nada de personajes con derechos en las imágenes:
# las sagas solo se comentan en el texto.
PILARES = {"su personalidad y su día a día en Sevilla": 40, "gaming y cultura geek (en su casa, con su setup)": 30,
           "moda con su estética dark, atractiva y con estilo pero nunca sexual": 20, "gimnasio o su moto": 10}
SECCIONES = {0: "#LunesGamer: recomienda un juego que está jugando y por qué en una frase",
             2: "#MiércolesGeek: su opinión rápida sobre una saga (Star Wars, Tolkien, Dragon Ball o Juego de Tronos)",
             4: "#ViernesDePlan: qué va a hacer el finde en Sevilla",
             6: "#DomingoDeManta: la serie, peli o anime que se está viendo"}
# 16/12/2026: estilos de foto que pidió Dani (adaptados a Sevilla, a la época y a las normas de las redes: atractiva y
# con estilo, nunca sexual ni en ropa interior, que IG y TikTok dejan de recomendar). Sin «8k», «masterpiece»,
# «ArtStation» ni «Unreal Engine»: hacen la piel de plástico, que es justo lo que el control de realismo rechaza.
ESTILOS_DANI = {
    "glamour urbano nocturno": {
        "franjas": ("tarde", "noche"),
        "es": "glamour urbano de noche, audaz y elegante: actitud segura e intensa, chaqueta de cuero abierta o vestido "
              "ajustado rojo o negro; callejón o calle de Sevilla de noche con luces de neón desenfocadas (bokeh) "
              "magenta y cian; contraluz cinematográfico que marca su silueta; estilo editorial de revista",
        "en": "Urban night glamour editorial: confident, intense, magnetic attitude; Seville side street at night with "
              "out-of-focus magenta and cyan neon bokeh; cinematic backlight rim light outlining her silhouette; shot "
              "on an 85mm lens at f/1.4, tack-sharp focus on the eyes, shallow depth of field."},
    "fitness empoderado": {
        "franjas": ("mañana", "mediodía", "tarde"),
        "es": "fitness empoderado: ropa deportiva, pose fuerte y segura mirando a cámara con intensidad, gimnasio o "
              "estudio oscuro con luz de borde dorada y ámbar, brillo ligero de sudor real, alto contraste",
        "en": "Empowered fitness editorial: athletic sportswear, strong confident pose, intense eye contact with the "
              "camera; dark gym or studio with dramatic golden amber rim light, a light natural sheen of sweat on the "
              "skin, high contrast, volumetric light; shot on a 35mm lens at f/2.8."},
    "lujo relajado": {
        "franjas": ("tarde", "noche"),
        "es": "lujo relajado y sofisticado en su casa: recostada en un sofá de terciopelo con ropa de casa de diseño o "
              "una bata de seda sobre un pijama elegante (nunca lencería), luz cálida de atardecer entrando por la "
              "ventana con sombras suaves, colores cálidos y ricos, estilo editorial de moda",
        "en": "Relaxed luxury fashion editorial at home: she reclines on a velvet sofa in designer loungewear or a silk "
              "robe over elegant pyjamas, fully covered; soft warm sunset light through a window casting gentle "
              "shadows; rich warm colours, natural sheen on the skin, voluminous textured hair; shot on an 85mm lens."},
}
# 24/12/2026, Dani: lo aprovechable de su lista «sensual» para los días normales (sin lencería ni transparencias)
ESTILOS_DANI["glamour con carácter"] = {
    "franjas": ("tarde", "noche"),
    "es": "glamour con carácter: mirada directa e intensa a cámara, retrato de tres cuartos, luz de cine con contraste y "
          "fondo oscuro o desenfocado; looks elegantes: vestido largo de satén negro por un pasillo con luz tenue, blazer "
          "oversize negro en un balcón con luces de ciudad, look de cuero negro, vestido burdeos frente al espejo o, en "
          "Nochevieja, minivestido de lentejuelas plateadas",
    "en": "Glamour editorial with attitude: direct intense eye contact with the camera, three-quarter portrait, "
          "cinematic high-contrast lighting, dark or blurred background so she is the only focus; elegant looks such as "
          "a long black satin dress in a dimly lit hallway, an oversized black blazer on a balcony with city lights, an "
          "all-black leather look, or a burgundy dress in front of a mirror; fully covered, no lingerie, no sheer fabric; "
          "shot on an 85mm lens at f/1.8."}
# 24/12/2026, Dani: un día a la semana, fotos sensuales (lencería de moda, satén, boudoir elegante) SOLO para Instagram y
# Facebook. Dentro de las normas de Meta: nada de desnudos ni pezones o zonas íntimas visibles; se revisa cada foto.
SENSUAL = NX / "sensual"
SENSUAL_PROMPTS = [
    "standing on a city street at night, wearing a black lace bodysuit with strategic cutouts at the ribs worn as a top, "
    "low-rise black tailored trousers, thin straps slipping off one shoulder, intense confident gaze at the camera, "
    "cinematic light and shadow from the city lights",
    "three-quarter portrait in a black structured lace bustier worn as a top under an open oversized black blazer, one "
    "shoulder slightly bare, seductive mysterious look, soft warm studio light with delicate shadows on the neck",
    "lying on her side on white silk sheets in a luxurious bed, wearing a glossy black satin slip dress with thin straps, "
    "one leg bent, hair spread on the pillow, dreamy soft expression, soft morning window light, elegant boudoir mood",
    "standing in front of a mirror in an intimate room, wearing a bias-cut burgundy silk slip dress with thin straps and "
    "a deep neckline, looking at the camera through the mirror, warm soft boudoir light",
    "seen from behind looking over her shoulder with a subtle dangerous smile, black satin dress with a very deep open "
    "back showing her spine, long hair down her back, dramatic side light",
    "standing at a window at sunset, back to the camera, black satin dress with a deep open back, one hand on her hip, "
    "warm golden side light highlighting her curves",
    "reclining on a dark velvet sofa in a lace corset and stockings, one leg bent, warm lamp light, classic elegant "
    "boudoir photo, rich textures of lace and velvet",
    "close-up of her face and neckline, black lace bodysuit, big intense eyes looking straight into the camera, glossy "
    "lips slightly parted, soft studio light with gentle side light on the neck",
    "standing on a night balcony with city lights behind her, black lace bodysuit under an open oversized black blazer "
    "moving in the wind, powerful direct gaze",
    "power pose, one hand on her hip, body slightly arched, black lace bodysuit with asymmetric cutouts and a low-rise "
    "black skirt, high-contrast studio light, defiant attractive look",
    "three-quarter portrait in a black leather bustier with a front zipper and low-rise black leather trousers, dark "
    "feminine style, dramatic lighting, direct seductive gaze",
    "close-up in a champagne tulle and organza dress with sheer panels only at the waist and lower back, opaque lining "
    "at the chest, warm sunset light glowing on her skin",
]
SENSUAL_LIMITE = ("Tasteful sensual fashion editorial for Instagram, adult woman, confident and elegant. No nudity: "
                  "nipples, breasts and intimate areas fully covered by opaque fabric, nothing see-through over them, "
                  "no topless, no sexual act.")

PALABRAS_REALISMO = ("realistic skin texture with visible pores, subsurface scattering, fabric texture, shallow depth "
                     "of field, natural bokeh, cinematic lighting")
HORAS_VIDEO = ["12:15", "18:15", "18:45"]       # sin pisar las 4 fotos (9-10, 13:30-14:30, 19:30-21, 22-23)
HORAS_REEL = ["17:30", "22:45"]                  # 2 reels al día (2/12/2026: los reels llegan a 4 veces más gente;
                                                 # su mejor hora medida son las 23:00)
# ASMR sin hablar (TikTok y YouTube Shorts): sonido de Stable Audio Open + planos de Wan (ella desde sus fotos y objetos
# en primer plano sin manos, que es donde la IA falla). «fotos»: palabras de la escena de la foto base que pegan.
ASMR_TEMAS = {
    "teclado": {"titulo": "teclado mecánico y setup gamer", "fotos": r"gam|desk|setup|neon|room|pc|monitor|night",
                "sonido": "close-up ASMR of a mechanical keyboard typed slowly, crisp tactile clicky switches, soft mouse "
                          "clicks, quiet room tone, intimate binaural recording",
                "ella": ["the woman sits at her gaming desk lit by purple neon light, calmly looking at the monitor, soft "
                         "smile, slow subtle movement, cinematic, shallow depth of field",
                         "the woman relaxes in her gaming chair with purple neon behind her, slowly turns her head toward "
                         "the camera and smiles softly, cozy night mood"],
                "objetos": ["extreme close-up macro shot of mechanical keyboard keycaps with purple RGB backlight, keys "
                            "slowly pressing down by themselves, shallow depth of field, cinematic, slow motion",
                            "macro shot of a glowing RGB gaming mouse on a desk mat, slow camera push-in, dark room, "
                            "purple neon reflections",
                            "slow pan across a dark gaming setup at night, glowing purple neon strips, bokeh lights, cozy"]},
    "lluvia": {"titulo": "lluvia y gaming de noche", "fotos": r"night|window|room|gam|sofa|cozy|bed|hoodie",
               "sonido": "heavy rain on a window at night, gentle distant thunder, cozy indoor ambience, occasional soft "
                         "keyboard taps, relaxing",
               "ella": ["the woman sits by a rainy window at night in a cozy hoodie, calmly looking outside, soft blue "
                        "and purple light, slow subtle movement",
                        "the woman wrapped in a blanket in a dark cozy room, rain light patterns on her face, she closes "
                        "her eyes and smiles softly"],
               "objetos": ["raindrops running down a window glass at night with blurred city lights bokeh, macro, slow",
                           "a glowing gaming monitor reflected on a rainy window in a dark cozy room, slow push-in",
                           "close-up of rain falling on a wet street at night under neon light, slow motion"]},
    "cafe": {"titulo": "café por la mañana", "fotos": r"coffee|cafe|morning|breakfast|kitchen|brunch|terrace",
             "sonido": "ASMR coffee preparation: coffee beans grinding, hot coffee pouring into a ceramic cup, a spoon "
                       "stirring gently, a cup set down on its saucer, quiet morning kitchen",
             "ella": ["the woman in a cozy kitchen with soft morning sunlight, smiling sleepily, slow calm movement, "
                      "warm tones",
                      "the woman at a sunny table in the morning, looks at the camera with a calm soft smile, steam in "
                      "the light, cinematic"],
             "objetos": ["macro shot of hot coffee being poured into a white ceramic cup standing on its saucer, steam "
                         "rising, morning sunlight, slow motion",
                         "close-up of steam rising from a coffee cup standing on its saucer on a wooden table, soft "
                         "morning light, slow push-in",
                         "macro shot of roasted coffee beans falling slowly into a grinder, warm light"]},
    "manga": {"titulo": "pasar páginas de manga", "fotos": r"read|book|manga|sofa|bed|room|cozy|library",
              "sonido": "ASMR turning pages of a paper manga book slowly, soft paper rustling, quiet cozy room tone",
              "ella": ["the woman reading in a cozy room with warm fairy lights, calm focused expression, slow subtle "
                       "movement",
                       "the woman on a sofa with a book on her lap, looks up at the camera and smiles softly, warm lamp"],
              "objetos": ["macro shot of manga pages turning slowly by themselves, paper texture, warm lamp light, "
                          "shallow depth of field",
                          "close-up of a stack of manga books on a wooden shelf with warm fairy lights, slow pan"]},
    "moto": {"titulo": "moto en el garaje", "fotos": r"moto|bike|motorcycle|leather|garage|road|helmet",
             "sonido": "motorcycle engine idling softly in a garage, leather jacket creaking, a helmet visor clicking, "
                       "quiet garage ambience",
             "ella": ["the woman in a black leather jacket stands next to a red sport motorcycle in a garage at dusk, "
                      "calm confident look at the camera, slow subtle movement",
                      "the woman leans on a red motorcycle in warm garage light, the wind gently moves her red hair"],
             "objetos": ["macro shot of a red sport motorcycle fuel tank and chrome details, slow camera slide, warm "
                         "garage light",
                         "close-up of a black motorcycle helmet resting on a seat, visor reflections, slow push-in"]},
    "maquillaje": {"titulo": "maquillaje y cosplay", "fotos": r"makeup|mirror|cosplay|bedroom|vanity|ring",
                   "sonido": "ASMR makeup: soft brushes tapping and sweeping, a compact case clicking open and shut, "
                             "gentle quiet room tone",
                   "ella": ["the woman sits in front of a ring light mirror, calm soft smile, slow subtle movement, "
                            "soft pink and purple light",
                            "close portrait of the woman under ring light, she slowly looks at the camera and smiles"],
                   "objetos": ["macro shot of makeup brushes and an eyeshadow palette under soft ring light, slow pan",
                               "close-up of a red cosplay wig on a stand under soft light, slow push-in"]},
}          # un vídeo al día, a una de estas horas
# Canciones de Asuka (ACE-Step en Kaggle): una canción = un estilo + un tema; su look en el vídeo va con el estilo.
VOZ_CANTANTE = "clear confident warm female vocals in Spanish, young woman singer"
GENEROS = {
    "vikinga": {"prompt": "epic cinematic viking music, deep war drums, male choir chants, nyckelharpa and horns, slow "
                          "intimate start building to a huge chorus", "bpm": 90,
                "look": "guerrera vikinga: capa de piel, trenzas en su pelo rojo, pintura de guerra; nieve, fiordos, brasas"},
    "rap": {"prompt": "hard hitting spanish rap, boom bap trap beat, heavy 808 bass, fast confident female rap flow on "
                      "the verses, catchy sung hook", "bpm": 92,
            "look": "rapera: sudadera ancha, gorra, cadenas, zapatillas; calle de noche, neones, grafitis"},
    "rock": {"prompt": "hard rock anthem, distorted electric guitars, powerful live drums, shouted gang vocals on the "
                       "chorus, guitar solo, arena rock energy", "bpm": 140,
             "look": "roquera: chupa de cuero, vaqueros rotos, botas, guitarra; escenario con focos y humo"},
    "himno": {"prompt": "anthemic pop rock, stomp clap rhythm, big drums, huge arena chorus, uplifting and epic",
              "bpm": 110, "look": "moderna y épica: ropa oscura, abrigo largo; azotea, tormenta, fuego"},
    "anime": {"prompt": "anime opening style j-rock, fast energetic guitars and drums, dramatic tempo changes, soaring "
                        "chorus", "bpm": 170,
              "look": "estética anime original (sin copiar personajes): viento, poses de combate, luces de colores"},

    # 27/11/2026, Dani: más variedad de ritmos
    "pop": {"prompt": "catchy modern spanish pop, bright synths, punchy drums, clean bass, big hook chorus, radio "
                      "friendly", "bpm": 118,
            "look": "estrella pop: chaqueta brillante, top, botas; escenario con luces de colores o azotea de noche"},
    "salsa": {"prompt": "salsa, latin dance music, brass section with trumpets and trombones, congas, timbales, bongos, "
                        "piano montuno, clave rhythm, call and response chorus", "bpm": 180,
              "look": "salsera: vestido ajustado con vuelo, tacones; sala de baile con luces cálidas"},
    "bachata": {"prompt": "romantic bachata, requinto lead guitar arpeggios, bongos, guira, warm bass, sensual and "
                          "melodic", "bpm": 128,
                "look": "bachatera: vestido de satén, pelo suelto; terraza de noche con guirnaldas de luces"},
    "cumbia": {"prompt": "cumbia, latin rhythm, accordion, guacharaca and gira, tumbadoras, festive bass line, happy "
                         "danceable groove", "bpm": 96,
               "look": "fiestera: falda con vuelo y blusa, flores en el pelo; verbena de barrio con farolillos"},
    "lofi": {"prompt": "chill-out lo-fi hip hop, mellow jazzy piano chords, vinyl crackle, soft dusty drums, warm bass, "
                       "relaxed and dreamy, soft intimate female vocals", "bpm": 80,
             "look": "chill: sudadera ancha, cascos; cuarto con luz cálida y lluvia en la ventana"},
    "metal": {"prompt": "heavy metal, fast palm-muted distorted guitars, double kick drums, galloping riffs, epic "
                        "powerful female metal vocals, shredding guitar solo", "bpm": 160,
              "look": "metalera: cuero negro, tachuelas, botas; escenario con fuego y humo"},
    "punk": {"prompt": "punk rock, fast raw power chords, loud aggressive drums, shouted gang vocals, rebellious and "
                       "energetic, short and direct", "bpm": 175,
             "look": "punk: chupa con imperdibles, camiseta lisa rota, botas; garaje o calle con grafitis"},
    # 30/11/2026: el estilo de las «canciones de personaje» que funcionan en TikTok (p. ej. Zero MX, 60-110 mil vistas)
    "poptrap": {"prompt": "melodic pop trap, emotional anime piano and strings, deep 808 bass, crisp hi-hats, big "
                          "catchy sung chorus, cinematic build-ups", "bpm": 140,
                "look": "épica urbana: chaqueta oscura, pelo al viento; azotea de noche con luces de la ciudad"},
}

from nexus_letrista import GENEROS_NUEVOS as _GENEROS_NUEVOS   # 01/01/2027: cantautor, rumba indie, synth-pop nocturno
GENEROS.update(_GENEROS_NUEVOS)
GENEROS_NORMALES = tuple(GENEROS)                      # los de siempre (rotan todo el año)
GENEROS.update(_fiestas.GENEROS_FIESTA)                 # 24/12/2026: villancicos, sevillanas, marchas… solo en su época

# 27/11/2026, Dani: los temas, de videojuegos y anime. La canción habla del mundo del juego o del anime con sus propias
# palabras (nada de copiar letras ni openings), y el título es propio, sin la marca.
TEMAS = ["el videojuego Elden Ring (morir mil veces y volver a levantarse)",
         "el videojuego The Legend of Zelda: Breath of the Wild (explorar Hyrule a tu aire)",
         "el videojuego Minecraft (construir tu mundo bloque a bloque)",
         "el videojuego GTA (la ciudad de noche, persecuciones y caos)",
         "el videojuego The Last of Us (sobrevivir y proteger a quien quieres)",
         "el videojuego God of War (la rabia, la paternidad y los dioses nórdicos)",
         "el videojuego Hollow Knight (un caballero pequeño en un reino en ruinas)",
         "el videojuego Pokémon (el viaje, los combates y ser la mejor entrenadora)",
         "el videojuego Final Fantasy VII (Midgar, la rebelión y los recuerdos)",
         "el videojuego Cyberpunk 2077 (Night City, neones e implantes)",
         "el videojuego Mario Kart (piques entre amigos y conchas azules)",
         "el videojuego Street Fighter (el combate uno contra uno)",
         "el videojuego Dark Souls (la paciencia y la hoguera)",
         "el videojuego Fortnite (caer en la isla y ser la última en pie)",
         "el anime Solo Leveling (subir de nivel desde lo más bajo)",
         "el anime Attack on Titan (la libertad tras las murallas)",
         "el anime One Piece (piratas, amistad y sueños imposibles)",
         "el anime Naruto (no rendirse nunca y que te reconozcan)",
         "el anime Dragon Ball (entrenar y superar tus límites)",
         "el anime Demon Slayer (la familia y la respiración del agua)",
         "el anime Jujutsu Kaisen (maldiciones y hechiceros)",
         "el anime Death Note (el poder y la justicia)",
         "el anime Frieren (el tiempo, los recuerdos y los viajes)",
         "el anime Cowboy Bebop (cazarrecompensas, jazz y el espacio)",
         "la vida gamer: partidas online hasta tarde con su escuadra"]
# 30/11/2026, Dani: «canciones de personaje» al estilo de Zero MX en TikTok: la canción la canta EL PERSONAJE en
# primera persona, sobre su propia historia. Funciona porque el fan se reconoce a la primera línea. Personajes femeninos
# primero (los canta Asuka), y los de su propio nombre: Kamado (Nezuko), Ackerman (Mikasa) y Asuka (Langley).
PERSONAJES = ["Mikasa Ackerman (Attack on Titan): lealtad, la bufanda, proteger a Eren, soltar",
              "Nezuko Kamado (Demon Slayer): la caja, el bambú, su hermano Tanjiro, vencer al sol",
              "Asuka Langley (Evangelion): orgullo, la Unidad 02, no querer lástima",
              "Frieren (Frieren): el tiempo, Himmel, darse cuenta tarde, las cosas pequeñas",
              "Makima (Chainsaw Man): control, dominar, que te obedezcan, la soledad del poder",
              "Power (Chainsaw Man): caos, gritar, ser la mejor, el gato Meowy",
              "Marin Kitagawa (My Dress-Up Darling): cosplay, amar lo que te gusta sin vergüenza",
              "Anya Forger (Spy x Family): leer mentes, querer una familia, cacahuetes",
              "Yor Forger (Spy x Family): asesina de día, madre de noche, la doble vida",
              "Shinobu Kocho (Demon Slayer): sonrisa y veneno, vengar a su hermana",
              "Zero Two (Darling in the Franxx): cuernos, ser humana, el pájaro sin alas",
              "Violet Evergarden (Violet Evergarden): aprender qué significa «te quiero»",
              "Nami (One Piece): el tatuaje, Arlong, pedir ayuda por primera vez",
              "Hinata Hyuga (Naruto): timidez, valor, mirar a alguien desde lejos",
              "Sakura Haruno (Naruto): dejar de ser la débil, el puño",
              "Lucy (Cyberpunk: Edgerunners): la luna, huir de Night City",
              "Tifa Lockhart (Final Fantasy VII): el bar, los recuerdos, sostener a Cloud",
              "Aloy (Horizon): la marginada que se vuelve heroína",
              "Ellie (The Last of Us): la inmunidad, la culpa, la guitarra",
              "2B (NieR: Automata): «no se permiten emociones», sentir igual",
              "Eren Jaeger (Attack on Titan): libertad, convertirse en el monstruo",
              "Itachi Uchiha (Naruto): sacrificio, ser el villano por amor",
              "Gojo Satoru (Jujutsu Kaisen): ser el más fuerte, la soledad de serlo",
              "Sung Jinwoo (Solo Leveling): el más débil que se vuelve el rey de las sombras"]
LETRAS_PERSONAJE = Path.home() / "jarvis/saber/canciones/letras_personaje.json"


def ejemplo_personaje() -> str:
    """Una letra de ejemplo del estilo (escrita para Asuka): para que la IA copie la FORMA, no las frases."""
    try:
        ej = random.choice(json.loads(LETRAS_PERSONAJE.read_text(encoding="utf-8")))
        return f"«{ej['titulo']}» ({ej['personaje']}):\n{ej['letra']}"
    except Exception:
        return ""


NUMEROS = {"uno": 1, "una": 1, "primero": 1, "primera": 1, "dos": 2, "segundo": 2, "segunda": 2, "tres": 3,
           "tercero": 3, "tercera": 3, "cuatro": 4, "cuarto": 4, "cuarta": 4, "cinco": 5, "quinto": 5, "quinta": 5,
           "seis": 6, "sexto": 6, "sexta": 6, "siete": 7, "septimo": 7, "septima": 7, "ocho": 8, "octavo": 8, "octava": 8}


def _json_de(texto: str) -> dict:
    m = re.search(r"\{.*\}", texto or "", re.S)
    if not m:
        raise ValueError("la IA no ha devuelto JSON")
    return json.loads(m.group(0))


def numero(texto: str) -> int | None:
    t = normalizar(texto)
    m = re.search(r"\b(\d{1,2})\b", t)
    if m:
        return int(m.group(1))
    for w in t.split():
        if w in NUMEROS:
            return NUMEROS[w]
    return None


def si_no(texto: str) -> str | None:
    t = normalizar(texto).strip(" .!¡?¿")
    if re.fullmatch(r"(si|vale|venga|ok|perfecto|me vale|me gusta|esta bien|adelante|dale|genial|correcto|"
                    r"si,? (me vale|esta bien|perfecto|adelante|hazlo|sigue)|sigue|siguiente)( por favor)?", t):
        return "si"
    if re.fullmatch(r"(no|no me gusta|otra vez|otros?|otras?|repite|cambialo|cambiala|no me vale)( por favor)?", t):
        return "no"
    return None


def es_entrada_directa(t: str) -> bool:
    """Lo que Nexus coge sin decir «nexus» (para que no pase antes por el cerebro y se desvíe): prompts de fotos de
    Asuka, Hedra («Edra»), «mándame las fotos rojas», «esa no es Asuka». `t` ya normalizado."""
    t = re.sub(r"\b(azuka|azucar|azuca|asuca|azzuka|askua|asuk|azuk|asucka|asuko)\b", "asuka", t)
    return bool(re.match(r"^(nexus,? )?(fotos?|imagen(es)?|prompts?) (de|para) asuka\b", t)
                or (len(t) > 90 and Nexus.RE_PROMPT_FOTO.search(t) and Nexus.RE_ESCENA_FOTO.search(t))
                or re.search(r"\b(esa|esta|eso) no es asuka\b", t)
                or (re.search(r"\b(edra|hedra|hedda)\b", t) and re.search(r"\b(video|crea\w*|haz|abre|usa|utiliza\w*)\b", t))
                or (re.search(r"\b(rojas?|rojo|verdes?|ambar)\b", t) and re.search(r"\bfotos?\b", t)
                    and re.search(r"\b(manda|envia|pasa)\w*\b", t) and "asuka" in t))


class Nexus:
    def __init__(self, cerebro, decir: Callable[[str], None], log: Callable[[str], None], ui=None, estudio=None,
                 voz=None, avisar: Callable[[str], None] | None = None,
                 enviar_foto: Callable[[str, str], None] | None = None,
                 enviar_documento: Callable[[str, str], bool] | None = None,
                 es_telegram: Callable[[], bool] = lambda: False):
        self.cerebro, self.decir, self.log, self.ui = cerebro, decir, log, ui
        self._cerrojo_pub = threading.Lock()
        self.estudio, self.voz = estudio, voz
        self.avisar = avisar or (lambda t: None)
        self.enviar_foto = enviar_foto or (lambda r, p="": None)
        self.enviar_documento = enviar_documento or (lambda r, p="": False)
        self.es_telegram = es_telegram
        self.ocupado = ""
        NX.mkdir(parents=True, exist_ok=True)
        self.e = self._leer()
        try:
            from nexus_youtube import YouTube
            self.youtube = YouTube(log)
        except Exception as ex:                            # sin módulo o sin Google: Nexus sigue igual
            self.youtube = None
            log(f"nexus: YouTube no disponible ({ex})")
        threading.Thread(target=self._rutina_diaria, daemon=True, name="nexus-dia").start()
        threading.Thread(target=self._vigilar_buzon, daemon=True, name="nexus-buzon").start()
        threading.Thread(target=self._vigilante, daemon=True, name="nexus-vigilante").start()

    # ---------------------------------------------------------------- estado
    def _leer(self) -> dict:
        try:
            return json.loads(ESTADO.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {"paso": "nombre", "hechos": [], "id": {}, "cuentas": {}, "videos": [], "pregunta": None}

    def _diario(self, tipo: str, texto: str, **extra) -> None:
        """Todo lo que pasa con el personaje, en orden: se ve en la página de Nexus."""
        try:
            with open(NX / "diario.jsonl", "a", encoding="utf-8") as f:
                f.write(json.dumps({"t": time.strftime("%Y-%m-%d %H:%M:%S"), "tipo": tipo, "texto": texto[:2000],
                                    **extra}, ensure_ascii=False) + "\n")
        except OSError:
            pass

    def _leer_diario(self, n: int = 400) -> list[dict]:
        try:
            lineas = (NX / "diario.jsonl").read_text(encoding="utf-8").splitlines()[-n:]
        except OSError:
            return []
        out = []
        for l in lineas:
            try:
                out.append(json.loads(l))
            except ValueError:
                pass
        return out

    def _guardar(self) -> None:
        tmp = ESTADO.with_suffix(".tmp")
        tmp.write_text(json.dumps(self.e, ensure_ascii=False, indent=1), encoding="utf-8")
        tmp.replace(ESTADO)
        if self.ui:
            self.ui.enviar(tipo="nexus", paso=TITULOS.get(self.e["paso"], ""), hechos=len(self.e["hechos"]),
                           total=len(ORDEN))

    def _preguntar(self, clave: str, texto: str, **datos) -> Respuesta:
        self.e["pregunta"] = {"clave": clave, "t": time.time(), "texto": texto, **datos}
        self._guardar()
        self._diario("athena", texto)
        if not self.es_telegram():                      # que llegue también al móvil, aunque no esté delante
            try:
                self.avisar("Nexus pregunta: " + texto)
            except Exception:
                pass
        return Respuesta(texto)

    def recordar(self) -> None:
        """Al arrancar el asistente: si hay una pregunta sin contestar (de menos de un día), la repite en voz alta."""
        q = self.e.get("pregunta") or {}
        if q.get("texto") and time.time() - q.get("t", 0) < 86400 and not q.get("recordada"):
            q["t"], q["recordada"] = time.time(), True   # una vez: si no contestas, no se repite en cada arranque
            self._guardar()
            self.decir("Del proyecto Nexus tengo una pregunta para ti. " + q["texto"])

    def preguntar_ahora(self) -> None:
        """Lanza (en voz y por Telegram) la pregunta del paso en que va el proyecto."""
        r = self.continuar()
        if r and r.texto:
            self.decir(r.texto)

    def espera_respuesta(self) -> bool:
        p = self.e.get("pregunta")
        return bool(p) and time.time() - p["t"] < 30 * 60 and not self.ocupado

    def _hecho(self, paso: str) -> None:
        if paso not in self.e["hechos"]:
            self.e["hechos"].append(paso)
        siguiente = next((p for p in ORDEN if p not in self.e["hechos"]), "rutina")
        self.e["paso"] = siguiente
        self.e["pregunta"] = None
        self._guardar()

    def _ia(self, sistema: str, usuario: str, json_: bool = True, max_tokens: int = 1500):
        """13/12/2026: 4 noches sin fotos por «la IA no ha devuelto JSON» (el modelo razonador gastaba los tokens
        pensando y cortaba la respuesta). Si no llega JSON, se repite con más margen y menos temperatura."""
        if not json_:
            t = self.cerebro.chat([{"role": "system", "content": sistema}, {"role": "user", "content": usuario}],
                                  formato_json=False, max_tokens=max_tokens, temperatura=0.8, timeout=90)
            return t.strip()
        fallo: Exception = ValueError("la IA no ha devuelto JSON")
        for intento, (mult, temp) in enumerate(((1, 0.8), (2.5, 0.6), (3, 0.4))):
            extra = "" if not intento else ("\n\nIMPORTANTE: responde SOLO con el objeto JSON completo y cerrado, "
                                            "sin explicaciones ni texto alrededor.")
            t = self.cerebro.chat([{"role": "system", "content": sistema}, {"role": "user", "content": usuario + extra}],
                                  formato_json=True, max_tokens=int(max_tokens * mult), temperatura=temp, timeout=120)
            try:
                return _json_de(t)
            except ValueError as ex:                       # (json.JSONDecodeError también es ValueError)
                fallo = ex
        raise fallo

    def _en_hilo(self, nombre: str, trabajo: Callable[[], str]) -> None:
        def h():
            self.ocupado = nombre
            try:
                txt = trabajo()
            except Exception as ex:
                self.log(f"nexus: {nombre}: {ex!r}")
                txt = f"No he podido terminar ({nombre}): {ex}. Dime «sigue con nexus» para reintentarlo."
            finally:
                self.ocupado = ""
            if txt:
                self._diario("athena", txt)
                (self.avisar if self.es_telegram() else self.decir)(txt)
        threading.Thread(target=h, daemon=True, name=f"nexus-{nombre}").start()

    # ---------------------------------------------------------------- atajos sobre Asuka (sin decir «nexus»)
    def sobre_asuka(self, t: str) -> Respuesta | None:
        """«abre el instagram de asuka», «cuál es su usuario de twitch», «abre nexus», «pon el último vídeo»."""
        web = next((v for k, v in ALIAS_WEB.items() if re.search(rf"\b{k}\b", t)), None)
        if web and re.search(r"\bcredit\w*", t) and re.search(r"\b(sin|no|acab|agot|gast|queda)\w*", t):
            return Respuesta(self.sin_credito(web))        # «sin crédito en capcut», también sin decir «nexus»
        alias_red = {"tiktok": "tiktok", "tik tok": "tiktok", "instagram": "instagram", "insta": "instagram",
                     "youtube": "youtube", "x": "x", "twitter": "x", "twitch": "twitch", "pinterest": "pinterest",
                     "facebook": "facebook", "face": "facebook"}
        red = next((v for k, v in alias_red.items() if re.search(rf"\b{k}\b", t)), None)
        cuentas = self.e.get("cuentas", {})
        abrir = re.search(r"\b(abre\w*|abrir|ensena\w*|muestra\w*|pon\w*|ve a|entra\w*|llevame)\b", t)
        if "asuka" in t and red and (abrir or re.match(r"(?:el |la )?(?:pagina|perfil|cuenta|web)\b", t)):
            c = cuentas.get(red) or {}
            if not c.get("usuario"):
                return Respuesta(f"Aún no tengo apuntado el usuario de {REDES[red]['nombre']} de Asuka.")
            abrir_web(REDES[red]["perfil"].format(u=c["usuario"]))
            return Respuesta(f"Te abro el {REDES[red]['nombre']} de Asuka.")
        if ("asuka" in t or "nexus" in t) and re.search(r"\b(cual|dime|como se llama|que)\b.*\b(usuario|cuenta|perfil|nombre|arroba|correo|"
                                      r"gmail|email|enlace|link)\b", t):
            if re.search(r"\b(correo|gmail|email)\b", t):
                correo = self.e["id"].get("correo") or "(sin apuntar)"
                return Respuesta(f"Su correo es {correo}.")
            if red:
                c = cuentas.get(red) or {}
                if not c.get("usuario"):
                    return Respuesta(f"Aún no tengo apuntado su usuario de {REDES[red]['nombre']}.")
                return Respuesta(f"En {REDES[red]['nombre']} es {c['usuario']}: "
                                 f"{REDES[red]['perfil'].format(u=c['usuario'])}")
            lista = [f"{REDES[k]['nombre']}: {v['usuario']}" for k, v in cuentas.items() if v.get("usuario") and k in REDES]
            return Respuesta("Sus cuentas: " + "; ".join(lista) + "." if lista else "Aún no tengo sus cuentas apuntadas.")
        if abrir and re.search(r"\b(nexus|panel de asuka|pagina de asuka|asuka)\b", t) and not red and \
                re.fullmatch(r"(?:\w+ ){0,3}(?:el |la )?(?:panel|pagina|web)?\s*(?:de |del )?(?:proyecto )?(?:nexus|asuka)"
                             r"(?: de asuka)?", t):
            abrir_web("http://127.0.0.1:8765/nexus")
            return Respuesta("Te abro la página de Asuka.")
        if "asuka" in t and abrir and re.search(r"\b(todas|todos)\b.*\b(redes|perfiles|cuentas)\b", t):
            urls = self.urls_perfiles()
            for u in urls:
                abrir_web(u)
            return Respuesta(f"Te abro sus {len(urls)} perfiles." if urls else "Aún no tengo sus cuentas apuntadas.")
        if "asuka" in t and abrir and re.search(r"\b(gmail|correo|email)\b", t):
            abrir_web("https://mail.google.com/mail/u/?authuser=" + (self.e["id"].get("correo") or ""))
            return Respuesta("Te abro el Gmail de Asuka.")
        # sus vídeos: reproducirlos en la pantalla o mandarlos por Telegram
        mandar = re.search(r"\b(manda\w*|envia\w*|pasa\w*)\b", t)
        poner = re.search(r"\b(reproduce\w*|pon\w*|ensena\w*|muestra\w*|abre\w*|ver|veamos)\b", t)
        if (mandar or poner) and re.search(r"\bvideos?\b", t) and self.e.get("videos") and \
                re.search(r"\b(ultimo|ultimos|creado|creados|hecho|has hecho|de asuka|que has)\b|\bvideo (de|del|sobre) ", t):
            vids = [v for v in self.e["videos"] if Path(v.get("ruta", "")).exists()]
            m = re.search(r"\bvideo (?:de|del|sobre) (?:la |el |los |las )?(.+)$", t)
            if m and not re.match(r"(asuka|ultimo|hoy)\b", m.group(1)):
                palabras = [w for w in m.group(1).split() if len(w) > 2 and w not in ("asuka", "telegram", "pantalla")]
                vids = [v for v in vids if all(w in normalizar(v["titulo"]) for w in palabras)] or []
                if not vids:
                    return Respuesta(f"No encuentro ningún vídeo suyo de «{m.group(1)}».")
            if not vids:
                return Respuesta("No tengo vídeos hechos todavía.")
            n = 3 if re.search(r"\bultimos\b", t) else 1
            elegidos = vids[-n:]
            if mandar:
                enviados = [v["titulo"] for v in elegidos if self.enviar_documento(v["ruta"], v["titulo"]) is not False]
                return Respuesta(("Te mando por Telegram: " + ", ".join(f"«{x}»" for x in enviados) + ".") if enviados
                                 else "No he podido mandártelo por Telegram (¿pesa más de 50 MB?).")
            from herramientas import lanzar
            lanzar(["xdg-open", elegidos[-1]["ruta"]])
            return Respuesta(f"Te pongo «{elegidos[-1]['titulo']}» en la pantalla.")
        return None

    # ---------------------------------------------------------------- órdenes
    def manejar(self, texto: str) -> Respuesta | None:
        t = normalizar(texto).strip(" .?¿!¡")
        t = re.sub(r"\b(azuka|azucar|azuca|asuca|azzuka|askua|asuk|asuka|azuk|asucka|asuko)\b", "asuka", t)   # cómo lo oye el reconocedor
        t = re.sub(r"\b(nexo|next|nexos|necsus|nexuz)\b", "nexus", t)
        t = re.sub(r"\b(edra|hedra|hedda|edra video|hedra video)\b", "hedra", t)
        if re.search(r"\britmo,? diario\b", t):
            t = t.replace(",", "")
            on = not re.search(r"\b(quita|desactiva|apaga|off|no)r?\b", t)
            if re.search(r"\b(activa|desactiva|quita|apaga|on|off|enciende|pon)r?\b", t):
                self.e["ritmo_diario"] = on
                self._guardar()
                return Respuesta("Ritmo diario " + ("activado: cada día una foto de mañana, otra de tarde-noche y un "
                                                     "vídeo." if on else "desactivado: vuelvo al plan de antes."))
            return Respuesta("El ritmo diario está " + ("activado" if self._ritmo() else "desactivado") + ".")
        for patron, motivo in WEBS_QUITADAS.items():
            if re.search(patron, t) and re.search(r"\b(clip|video|haz|hazme|abre|usa|crea)\b", t):
                return Respuesta(f"Esa web está quitada: {motivo}. Uso las demás (Wan, LTX, Kaggle…).")
        if re.search(r"\btik ?tok\b", t) and re.search(r"\b(conecta\w*|enlaza\w*|vincula\w*|codigo|estado|modo|"
                                                    r"directo|borrador)\b", t):
            return self._tiktok_orden(texto, t)
        r = self._entrada_directa(texto, t)
        if r:
            self._diario("tu", texto[:500])
            return r
        r = self.sobre_asuka(t)
        if r:
            self._diario("tu", texto)
            return r
        # 1/12/2026: órdenes nuevas (con o sin «nexus»)
        if re.search(r"\b(clips?|videos?)\b.*\btik ?tok\b|\btik ?tok\b.*\bcancion", t) and re.search(
                r"\b(haz|hazme|prepara|crea|monta|saca|manda)\w*", t):
            self._diario("tu", texto)
            self._en_hilo("clips de TikTok", lambda: "Asuka: " + self.tiktok_cancion())
            return Respuesta("Preparo 3 clips de 15 s con el estribillo de su última canción de personaje, la letra en "
                             "pantalla y sus fotos en 3D. Te los mando por Telegram con el texto para TikTok.")
        if re.search(r"\binforme\b", t) and re.search(r"\b(semanal|semana|asuka|redes|seguidores)\b", t):
            self._diario("tu", texto)
            self._en_hilo("informe", self.informe_semanal)
            return Respuesta("Preparo el informe de la semana de Asuka y te lo mando.")
        if re.search(r"\b(cupo|horas)\b.*\bkaggle\b|\bkaggle\b.*\b(cupo|horas)\b", t):
            k = self.cupo_kaggle()
            return Respuesta(f"Kaggle esta semana (desde el {k['desde']}): {k['usadas']:.1f} h usadas de "
                             f"{k['limite']:.0f}; quedan {k['libres']:.1f} h. Prioridad: fotos, canciones y luego vídeos.")
        if re.search(r"\bltx\b", t) and not re.search(r"\b(publica|aprueba|valen|me gustan)\w*", t):
            self._diario("tu", texto)
            return Respuesta(self.clips_lora_prueba(3, modelo="ltx"))
        if re.search(r"\bsky ?reels?\b", t) and not re.search(r"\b(publica|aprueba|valen|me gustan)\w*", t):
            self._diario("tu", texto)
            return Respuesta(self.clips_sky_prueba())
        if re.search(r"\bvideos? del lora\b|\bprueba de video\b|\bvideos? de sky ?reels?\b", t):
            self._diario("tu", texto)
            if re.search(r"\b(publica|aprueba|valen|me gustan|usalos)\w*", t):
                ind = self._indice(CLIPS)
                n = 0
                for x in ind:
                    if x.get("apta") == "revisar" and (x.get("control") or {}).get("ok"):
                        x["apta"] = "publica"
                        n += 1
                self._guardar_indice(CLIPS, ind)
                self.e["video_desde_foto"] = bool(n) or self.e.get("video_desde_foto", False)
                self._guardar()
                return Respuesta(f"Hecho: {n} clips del LoRA pasan a publicables y vuelvo a animar fotos del LoRA "
                                 "para los vídeos (siempre con el control de cara y objetos).")
            return Respuesta(self.clips_lora_prueba())
        # 30/11/2026: las quejas de Dani sobre lo que crea («el videoclip es pésimo, no es realista») quedan
        # apuntadas para revisarlas y apagan ese tipo de contenido hasta que se arregle, en vez de una respuesta vacía.
        if (re.search(r"\b(pesim\w*|malisim\w*|horrible|fatal|cutre|no es realista|no son realistas|no se parece|"
                      r"no parece ella|da pena|muy mal)\b", t)
                and re.search(r"\b(video ?clip|videos?|fotos?|imagen(es)?|clips?|cancion(es)?|reel|momento)\b", t)):
            self._diario("tu", texto)
            self.e.setdefault("quejas", []).append({"t": time.strftime("%Y-%m-%d %H:%M"), "texto": texto[:300]})
            apagado = ""
            if re.search(r"\bvideo ?clip\b", t):
                self.e["videoclip_auto"], apagado = False, "los videoclips"
            elif re.search(r"\b(momento|su cara)\b", t):
                self.e["momento_auto"], apagado = False, "el vídeo con su cara (Lynx)"
            elif re.search(r"\b(videos?|clips?)\b", t):
                self.e["video_desde_foto"], apagado = False, "los vídeos hechos desde fotos"
            self._guardar()
            return Respuesta("Apuntado, mi señor: no lo doy por bueno. "
                             + (f"Dejo de hacer {apagado} solos hasta que lo mejoremos. " if apagado else "")
                             + "Si me dices qué falla exactamente (cara, manos, movimiento, fondo), lo corrijo antes.")
        # 30/11/2026: «revisa las imágenes que no se parezcan a Asuka o tengan fallos y elimínalas» llegaba al cerebro
        # general («¿dónde están guardadas?», «eso no lo sé hacer»). Ahora va directo, con o sin «nexus».
        if (re.search(r"\b(revisa|elimina|borra|limpia|limpie|quita|aparta|repasa|descarta)\w*", t)
                and re.search(r"\b(fotos?|imagen(es)?|imagenes|videos?|clips?|material)\b", t)
                and re.search(r"\b(asuka|parezca\w*|fallos?|errores|malas?|raras?)\b", t)):
            self._diario("tu", texto)
            self._en_hilo("limpiar material", lambda: "Asuka: " + self.limpiar_material())
            return Respuesta("Reviso todas sus fotos y clips guardados: cara (que sea ella), objetos raros, collages y "
                             "realismo. Lo que falle va a la papelera de Asuka (se puede recuperar). Te aviso al acabar.")
        if not re.search(r"\bnexus\b", t):
            return None
        self._diario("tu", texto)
        if re.search(r"\b(movil|telefono|celular|fuera de casa)\b", t) and not re.search(r"\b(video|foto)\b", t):
            import pasarela_movil
            if re.search(r"\b(cambia|nueva|rota|renueva)\w*\b.*\bllave\b", t):
                pasarela_movil.rotar()
            en = pasarela_movil.enlaces()
            msg = ("Panel de Asuka en el móvil. Ábrelo con este enlace (es tu llave: no lo compartas; luego "
                   "«Añadir a pantalla de inicio» y queda como una app):\n" + en["casa"]
                   + (f"\n\nFuera de casa (Tailscale): {en['fuera']}" if en.get("fuera") else
                      "\n\nFunciona con el móvil en el wifi de casa. Para usarlo fuera, instala Tailscale "
                      "(te digo cómo con «nexus, tailscale»)."))
            if self.es_telegram():
                return Respuesta(msg)
            self.avisar(msg)
            return Respuesta("Te he mandado por Telegram el enlace del panel para el móvil.")
        if re.search(r"\btailscale\b", t):
            return Respuesta("Para ver el panel fuera de casa: 1) en el portátil, en una terminal: "
                             "curl -fsSL https://tailscale.com/install.sh | sh  y luego  sudo tailscale up  (te da un "
                             "enlace para entrar con tu cuenta de Google); 2) en el móvil, la app Tailscale con la misma "
                             "cuenta; 3) dime «nexus en el móvil» y te mando también el enlace de fuera.")
        if re.search(r"\b(abre\w*|abrir|ensena\w*|muestra\w*|pon\w*)\b.*\b(panel|pagina|web)\b", t) \
                and not re.search(r"\b(redes|enlaces?|bio|perfil(es)?)\b", t):
            abrir_web("http://127.0.0.1:8765/nexus")
            return Respuesta("Te abro la página de Asuka.")
        r = self._ordenes_material(t)
        if r:
            return r
        if re.search(r"\b(crea\w*|haz|hacer|abre)\b.*\b(cuentas|perfiles)\b", t):
            for k, c in list(self.e["cuentas"].items()):    # las «pendiente» se vuelven a ofrecer
                if c.get("estado") != "creada":
                    del self.e["cuentas"][k]
            return self._paso_cuentas()
        if re.search(r"\b(ideas?|otro video|nuevo video|haz (un|otro) video)\b", t):
            if "primer_video" not in self.e["hechos"] and self.e["paso"] != "primer_video":
                return Respuesta("Antes de los vídeos tenemos que terminar el personaje. " + self.continuar().texto)
            self.e["paso"] = "primer_video"
            self.e["pregunta"] = None
            return self._paso_video()
        m = re.search(r"\bya tengo (?:la )?(?:cuenta )?(?:de |del |en )?(tiktok|instagram|youtube|x|twitter|twitch|pinterest)"
                      r"(?:.*?@?([a-z0-9_.]{3,30}))?$", t)
        if m:
            k = "x" if m.group(1) == "twitter" else m.group(1)
            u = m.group(2) if m.group(2) and m.group(2) not in ("usuario", "es", "con") else self.e["id"].get("usuario", "")
            self.e["cuentas"][k] = {"estado": "creada", "usuario": u, "fecha": time.strftime("%Y-%m-%d")}
            self._guardar()
            return Respuesta(f"Apuntada la cuenta de {REDES[k]['nombre']} (@{u}).")
        m = re.search(r"\b(vuelve|volver|ir|ve)\b.*\bpaso (?:de |del |de la |de las )?(\w+)", t)
        if m:
            destino = next((p for p in ORDEN if m.group(2)[:4] in normalizar(TITULOS[p]) or m.group(2)[:4] in p), None)
            if destino:
                self.e["hechos"] = [h for h in self.e["hechos"] if h != destino]
                self.e["paso"], self.e["pregunta"] = destino, None
                self._guardar()
                return self.continuar()
        if re.search(r"\b(como va|en que paso|estado|progreso|que falta)\b", t):
            return Respuesta(self._resumen())
        return self.continuar()

    # ---------------------------------------------------------------- lo que entra sin decir «nexus»
    RE_PROMPT_FOTO = re.compile(r"\b(llevo|estoy (sentada|de pie|tumbada|apoyada|caminando|paseando|en)|mi (cabello|pelo)|"
                                r"mis gafas|voy vestida|posando|aparezco)\b")
    RE_ESCENA_FOTO = re.compile(r"\b(foto\w*|luz|escena|fondo|plano|hiperrealista|realista|iluminacion|camara|atardecer|"
                                r"amanecer|calidad|estilo|retrato|colores?)\b")

    @staticmethod
    def _partir_prompts(texto: str) -> list[str]:
        """Una lista numerada («1. … 2. …») o separada por líneas en blanco → un prompt por foto."""
        cuerpo = re.sub(r"(?is)^\s*(nexus[,:]?\s*)?(fotos?|imagen(es)?|prompts?)\s+(de|para)\s+(asuka|azuka)\w*\s*[:,.-]?\s*", "", texto)
        partes = re.split(r"(?m)^\s*(?:\d{1,2}\s*[.)\-:]?\s*(?=[A-ZÁÉÍÓÚÑ¿¡])|[-•*]\s+)", cuerpo)   # «2 Crea…», «3Foto…»
        partes = [x.strip() for x in partes if len(x.strip()) > 25]
        if len(partes) <= 1 and re.search(r"(^|\s)2[.)]\s", cuerpo):           # «1. … 2. …» en la misma línea
            partes = [x.strip() for x in re.split(r"(?:^|\s)\d{1,2}[.)]\s+", cuerpo) if len(x.strip()) > 25]
        if len(partes) <= 1:
            bloques = [x.strip() for x in re.split(r"\n\s*\n", cuerpo) if len(x.strip()) > 25]
            # varias escenas separadas solo si cada bloque es una escena entera (lleva ropa o lugar)
            if len(bloques) > 2 and all(re.search(r"(?i)\b(llevo|estoy|vestid|en (la|el|una|un))\b", b) for b in bloques):
                partes = bloques
            else:
                partes = [cuerpo.strip()]
        return [x[:1500] for x in partes][:20]

    def _limpiar_prompts(self) -> int:
        """Fuera los repetidos y los trozos de otro (Telegram parte los mensajes largos en varios)."""
        cola = self.e.get("prompts_fotos", [])
        norm = [re.sub(r"\W+", " ", normalizar(p["es"])).strip() for p in cola]
        quedan = [p for i, p in enumerate(cola)
                  if not any(j != i and norm[i] in norm[j] and (len(norm[i]) < len(norm[j]) or j < i) for j in range(len(cola)))]
        quitados = len(cola) - len(quedan)
        self.e["prompts_fotos"] = quedan
        return quitados

    def _entrada_directa(self, texto: str, t: str) -> Respuesta | None:
        # prompts de fotos de Asuka: «fotos de asuka: 1. … 2. …» o una escena descrita en primera persona
        explicito = re.match(r"^(nexus,? )?(fotos?|imagen(es)?|prompts?) (de|para) asuka\b", t)
        if explicito or (len(t) > 90 and self.RE_PROMPT_FOTO.search(t) and self.RE_ESCENA_FOTO.search(t)
                         and not re.search(r"\b(correo|email|whatsapp|mensaje para)\b", t)):
            prompts = self._partir_prompts(texto)
            cola = self.e.setdefault("prompts_fotos", [])
            for x in prompts:
                cola.append({"es": x, "t": time.strftime("%Y-%m-%d %H:%M")})
            self._limpiar_prompts()
            self._guardar()
            self._en_hilo("fotos", lambda: self.crear_fotos(min(3, len(prompts))))
            return Respuesta(f"Apuntada{'s' if len(prompts) > 1 else ''} {len(prompts)} foto{'s' if len(prompts) > 1 else ''} "
                             f"de Asuka (con su cara, a partir de sus fotos). Empiezo ya; con el cupo gratis salen unas 3-4 "
                             f"al día, así que {'van saliendo en los próximos días' if len(prompts) > 3 else 'en un rato las tienes'}"
                             ". Te las mando por Telegram y entran en las publicaciones.")
        if re.search(r"\b(gemini|nano ?banana)\b", t) and re.search(r"\b(pedidas|cola|prompts?|las fotos)\b", t):
            return Respuesta(self.pedidas_a_gemini(3))
        if re.search(r"\b(esa|esta|eso) no es asuka\b", t):
            return Respuesta("Tienes razón: esa la pintó el estudio genérico, sin su cara. Para fotos de Asuka mándame la "
                             "descripción así: «fotos de asuka:» y los prompts numerados (1., 2., …), o descríbela en "
                             "primera persona («llevo…, estoy en…»): la hago a partir de sus fotos y compruebo que es ella.")
        # Hedra (el reconocedor oye «Edra»): el vídeo hablando con su voz, flujo asistido
        if re.search(r"\bhedra\b", t) and re.search(r"\b(video|crea\w*|haz|hacer|abre|usa|utiliza\w*|empieza|comienza)\b", t):
            self._en_hilo("hedra", lambda: self.pedir_habla_web("hedra"))
            return Respuesta("Preparo el vídeo de Asuka hablando en Hedra: te mando por Telegram su foto y el audio con su "
                             "voz y te abro Hedra. Allí: sube la foto, sube el audio, pulsa Generar y me reenvías el vídeo "
                             "con la palabra «clip».")
        # «mándame las fotos rojas / verdes / ámbar de asuka»
        m = re.search(r"\b(rojas?|rojo|verdes?|ambar|amarillas?|naranjas?)\b", t)
        if m and re.search(r"\b(manda|envia|pasa|ensena)\w*\b", t) and re.search(r"\b(fotos?|imagenes?)\b", t) \
                and ("asuka" in t or "nexus" in t):
            apta = {"r": "no", "v": "publica"}.get(m.group(1)[0], "revisar")
            fotos = [r for r in self._indice(REF) if r.get("apta") == apta and (REF / r["archivo"]).exists()]
            if not fotos:
                return Respuesta("No hay fotos de ese color.")
            def _mandar():
                for r in fotos[-12:]:
                    self.enviar_foto(str(REF / r["archivo"]), f"{r['archivo']} · {r.get('escena', '')}")
            threading.Thread(target=_mandar, daemon=True, name="nexus-fotos-tg").start()
            nombre = {"no": "rojas", "publica": "verdes", "revisar": "ámbar"}[apta]
            return Respuesta(f"Te mando por Telegram las {min(12, len(fotos))} fotos {nombre}"
                             + (f" más recientes (hay {len(fotos)})" if len(fotos) > 12 else "") + ".")
        return None

    # ---------------------------------------------------------------- material propio (fotos y clips)
    @staticmethod
    def _indice(carpeta: Path) -> list[dict]:
        try:
            return json.loads((carpeta / "indice.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    @staticmethod
    def _guardar_indice(carpeta: Path, ind: list[dict]) -> None:
        carpeta.mkdir(parents=True, exist_ok=True)
        (carpeta / "indice.json").write_text(json.dumps(ind, ensure_ascii=False, indent=1), encoding="utf-8")

    def _material(self, apta: tuple[str, ...] = ("publica",)) -> tuple[list[dict], list[dict]]:
        fotos = [dict(x, ruta=REF / x["archivo"]) for x in self._indice(REF) if x.get("apta") in apta
                 and (REF / x["archivo"]).exists()]
        clips = [dict(x, ruta=CLIPS / x["archivo"]) for x in self._indice(CLIPS) if x.get("apta") in apta
                 and (CLIPS / x["archivo"]).exists()]
        return fotos, clips

    # ---------------------------------------------------------------- webs con crédito (CapCut, PixVerse, Kling…)
    def _web_con_credito(self, preferida: str | None = None, tipo: str = "video") -> str | None:
        import datetime
        hoy = datetime.date.today().isoformat()
        estado = self.e.get("creditos_webs", {})
        preferida = preferida if preferida in WEBS_CLIP else None
        orden = ([preferida] if preferida else []) + [w for w in WEBS_CLIP if w != preferida
                                                       and TIPO_WEB.get(w, "video") == tipo]
        return next((w for w in orden if estado.get(w, {}).get("hasta", "") <= hoy
                     and not estado.get(w, {}).get("nunca")), None)

    def sin_credito(self, web: str) -> str:
        """«nexus, sin crédito en capcut»: no se vuelve a pedir hasta que se recargue (mañana, el mes que viene o nunca)."""
        import datetime
        nombre, _, recarga = WEBS_CLIP[web]
        d = datetime.date.today()
        hasta = (d + datetime.timedelta(days=1) if recarga == "dia" else
                 d + datetime.timedelta(days=7 - d.weekday()) if recarga == "semana" else
                 (d.replace(day=1) + datetime.timedelta(days=32)).replace(day=1) if recarga == "mes" else d)
        self.e.setdefault("creditos_webs", {})[web] = {"hasta": hasta.isoformat(), "nunca": recarga == "nunca"}
        if (self.e.get("clip_pedido") or {}).get("web") == nombre:
            self.e["clip_pedido"] = None
        self._guardar()
        cuando = {"dia": "mañana", "semana": "el lunes", "mes": "el mes que viene",
                  "nunca": "no vuelve (eran créditos de bienvenida)"}[recarga]
        otra = self._web_con_credito(tipo=TIPO_WEB.get(web, "video"))
        if TIPO_WEB.get(web) == "habla":
            return f"Apuntado: {nombre} sin crédito; vuelvo a usarla {cuando}."
        return (f"Apuntado: {nombre} sin crédito; {('vuelvo a usarla ' + cuando) if recarga != 'nunca' else cuando}. "
                + (f"Seguimos con {WEBS_CLIP[otra][0]}: " + self.pedir_clip_web(otra) if otra else
                   "No queda ninguna web con crédito hoy; mañana se recargan las diarias."))

    def resumen_creditos(self) -> str:
        import datetime
        hoy = datetime.date.today().isoformat()
        est = self.e.get("creditos_webs", {})
        con = [WEBS_CLIP[w][0] for w in WEBS_CLIP if est.get(w, {}).get("hasta", "") <= hoy and not est.get(w, {}).get("nunca")]
        sin = [f"{WEBS_CLIP[w][0]} (hasta {est[w]['hasta'][8:]}/{est[w]['hasta'][5:7]})" if not est[w].get("nunca")
               else f"{WEBS_CLIP[w][0]} (gastada)" for w in WEBS_CLIP if w in est and w not in
               [k for k in WEBS_CLIP if WEBS_CLIP[k][0] in con]]
        return ("Con crédito: " + (", ".join(con) or "ninguna") + ". " + ("Sin crédito: " + ", ".join(sin) + "." if sin else "")
                + " Cuando una se gaste, dime «nexus, sin crédito en <web>» y paso a la siguiente.")

    def pedir_clip_web(self, web: str | None = None) -> str:
        """Prepara un clip para una web con crédito: elige una foto suya buena, escribe la instrucción en inglés, abre la
        web y le manda a la persona por Telegram la foto y el texto para pegar. Lo que descargue lo recoge Athena."""
        if web and TIPO_WEB.get(web) == "habla":
            return self.pedir_habla_web(web)
        if web and TIPO_WEB.get(web) == "foto":
            return self.pedir_foto_web(web)
        web = self._web_con_credito(web)
        if not web:
            return "Hoy no queda crédito en ninguna web de vídeo; mañana se recargan las diarias."
        nombre, url, _ = WEBS_CLIP[web]
        fotos, _ = self._material()
        if not fotos:
            return "No tengo fotos aprobadas del personaje para animar."
        usadas = {c.get("foto") for c in self._indice(CLIPS)} | set(self.e.get("fotos_animadas", []))
        buenas = [x for x in fotos if x["archivo"] not in usadas and self._luz(x["ruta"]) >= 90] or fotos
        f = random.choice(buenas)
        b = self.e["id"].get("biblia", {})
        estilo = random.choice(self.ESTILOS_CLIP)
        idea = self._ia("Eres director de vídeos cortos con IA. Devuelve SOLO JSON.",
                        f"Escribe la instrucción (en inglés, máx. 60 palabras) para animar 5 segundos esta foto del "
                        f"personaje {self.e['id'].get('nombre', '')} ({b.get('resumen', BASE)}). La foto: {f['escena']}. "
                        f"Movimiento natural en esta línea: «{estilo}»; cámara cinematográfica, misma cara, nada sexual. "
                        "JSON: {\"prompt\": \"…\"}")
        self.e["clip_pedido"] = {"t": time.time(), "web": nombre, "clave": web, "escena": f["escena"], "foto": f["archivo"]}
        self._guardar()
        self.enviar_foto(str(f["ruta"]), f"Para {nombre} ({url}):\n1. Sube esta foto (imagen a vídeo).\n2. Pega esto:\n\n"
                         f"{idea.get('prompt', estilo)}\n\n3. Genera y descarga. Mándamelo por aquí con la palabra «clip», "
                         "o déjalo en Descargas del portátil.\nSi no te queda crédito: «nexus, sin crédito en " + web + "».")
        if not self.es_telegram():
            abrir_web(url)
        return (f"Te abro {nombre} y te mando por Telegram la foto y la instrucción para pegar. Cuando lo tengas, "
                "mándamelo con la palabra «clip» (o déjalo en Descargas y dime «nexus, ya tengo el clip»).")

    def _foto_de_cara(self) -> dict | None:
        fotos, _ = self._material()
        caras = [f for f in fotos if re.search(r"face|portrait|selfie|closeup|smil", f.get("escena", ""))
                 and self._luz(f["ruta"]) >= 90]
        return random.choice(caras or fotos) if fotos else None

    @staticmethod
    def _sin_peques(texto: str) -> str:
        """Quita las frases que hablan de sus perras (para vídeos en los que no salen)."""
        frases = re.split(r"(?<=[.!?…])\s+", texto)
        quedan = [f for f in frases if not re.search(r"(?i)\b(peques|perr[ao]s?|jazm[ií]n|leia)\b", f)]
        return " ".join(quedan) or texto

    def pedir_habla_web(self, web: str = "hedra") -> str:
        """Hedra / HeyGen / Vidnoz: ella hablando a cámara con SU voz. Athena manda la foto y su voz (mp3) por Telegram."""
        web = self._web_con_credito(web, "habla")
        if not web:
            return "Ninguna web de «foto que habla» tiene crédito ahora; en cuanto se recarguen te lo vuelvo a preparar."
        voz, f = self._voz_asuka(), self._foto_de_cara()
        if not (voz and f):
            return "Me falta su voz o una foto suya de cara."
        b = self.e["id"].get("biblia", {})
        d = self._ia("Devuelve SOLO JSON.", f"{self.e['id'].get('nombre')} ({b.get('resumen', BASE)}) habla a cámara 6-8 "
                     "segundos a sus seguidores (un saludo, una pregunta, algo de su día). No hables de sus perras ni de juegos o "
                     "cosas concretas que no se ven. JSON: {\"frase\": \"15-22 palabras, español de España coloquial, sin "
                     "mencionar la IA\"}", max_tokens=200)
        frase = self._humano(d.get("frase", ""), "guion") or "¡Hola, peña! ¿Qué tal vuestro día? El mío, entre partidas y café. Contadme algo."
        frase = self._sin_peques(frase)                    # en la foto no salen sus perras: no se nombran
        corta = ""                                         # 6-8 s: como mucho ~24 palabras, sin cortar frases
        for trozo in re.split(r"(?<=[.!?…])\s+", frase):
            if corta and len((corta + " " + trozo).split()) > 24:
                break
            corta = (corta + " " + trozo).strip()
        frase = corta or " ".join(frase.split()[:22])
        carpeta = NX / "videos" / f"{time.strftime('%Y%m%d-%H%M%S')}-hedra"
        carpeta.mkdir(parents=True, exist_ok=True)
        voz(frase, carpeta / "voz.wav")
        import subprocess
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(carpeta / "voz.wav"), "-b:a", "160k",
                        str(carpeta / "voz_asuka.mp3")], check=True)
        nombre, url, _ = WEBS_CLIP[web]
        self.e["clip_pedido"] = {"t": time.time(), "web": nombre, "clave": web, "escena": f"ella hablando a cámara: «{frase}»",
                                 "foto": f["archivo"], "frase": frase}
        self._guardar()
        paso1 = {"hedra": "Crea un vídeo (Character-3) y sube esta foto como personaje.",
                 "heygen": "Crea un «Photo Avatar» con esta foto (o «Avatar IV»).",
                 "vidnoz": "Abre «Talking Photo» y sube esta foto."}.get(web, "Sube esta foto como personaje.")
        self.enviar_foto(str(f["ruta"]), f"Para {nombre} ({url}) · vídeo de ella HABLANDO con su voz:\n1. {paso1}\n"
                         "2. En audio, elige «subir audio» y sube el mp3 que te mando ahora (no uses sus voces).\n"
                         "3. Formato vertical 9:16. Genera y descarga.\n4. Mándamelo por aquí con la palabra «clip».\n"
                         f"Si no te queda crédito: «sin crédito en {web}».")
        self.enviar_documento(str(carpeta / "voz_asuka.mp3"), f"Su voz: «{frase}»")
        if not self.es_telegram():
            abrir_web(url)
        return f"Te mando por Telegram su foto y su voz («{frase}») para hacerla hablar en Hedra."

    def pedir_foto_web(self, web: str = "nanobanana") -> str:
        """Nano Banana (Gemini): una foto nueva suya con la misma cara. Athena manda la foto base y el texto."""
        f = self._foto_de_cara()
        if not f:
            return "No tengo fotos suyas de las que partir."
        b = self.e["id"].get("biblia", {})
        d = self._ia("Devuelve SOLO JSON.", f"Idea de foto nueva para {self.e['id'].get('nombre')} ({b.get('resumen', BASE)}), "
                     "en Sevilla o en su vida de gamer/otaku/gym, con buena luz de día. Escribe la instrucción para un editor "
                     "de fotos con IA, en español, empezando por «Mantén exactamente a la misma mujer de la foto (misma cara, "
                     "gafas y pelo rojo rizado)». JSON: {\"instruccion\": \"…\", \"escena\": \"5-8 palabras en inglés\"}",
                     max_tokens=300)
        nombre, url, _ = WEBS_CLIP[web]
        self.e["foto_pedida"] = {"t": time.time(), "web": nombre, "base": f["archivo"], "escena": d.get("escena", "new photo")}
        self._guardar()
        self.enviar_foto(str(f["ruta"]), f"Para {nombre} ({url}): sube esta foto y escribe:\n\n{d.get('instruccion', '')}"
                         "\n\nDescarga la foto y mándamela por aquí con la palabra «foto nueva».")
        if not self.es_telegram():
            abrir_web(url)
        return f"Te mando por Telegram la foto y el texto para {nombre}."

    def pedidas_a_gemini(self, n: int = 3) -> str:
        """Cuando el cupo gratis no da para más: las fotos que pediste, listas para hacerlas en el móvil con Gemini
        (Nano Banana), con su foto de cara y el texto. Me las reenvías con «foto nueva» y entran como las demás."""
        cola = self.e.get("prompts_fotos", [])
        if not cola:
            return "No hay fotos pedidas en cola."
        f = self._foto_de_cara()
        if not f:
            return "No tengo fotos suyas de las que partir."
        enviadas = cola[:n]
        self.e["prompts_fotos"] = cola[n:]
        self.e["foto_pedida"] = {"t": time.time(), "web": "Gemini", "base": f["archivo"], "escena": "requested photo"}
        self._guardar()
        self.enviar_foto(str(f["ruta"]), "Foto de referencia de Asuka para Gemini (Nano Banana). Ábrela en la app "
                         "Gemini, adjunta esta foto y pega cada texto de los siguientes mensajes; luego me reenvías aquí "
                         "cada resultado con «foto nueva».")
        for i, p in enumerate(enviadas, 1):
            self.avisar(f"Foto {i}/{len(enviadas)} para Gemini:\n\nMantén exactamente a la misma mujer de la foto adjunta "
                        f"(misma cara, gafas y pelo rojo largo). {p['es'][:3200]}")
        return (f"Te he mandado a Telegram {len(enviadas)} de las fotos pedidas, con su foto de referencia, para hacerlas "
                f"en Gemini desde el móvil. Quedan {len(self.e['prompts_fotos'])} en cola para el cupo gratis.")

    def guardar_foto_recibida(self, ruta: Path, pie: str) -> str:
        """«foto nueva» por Telegram: si se la reconoce y tiene luz, a sus fotos (verde)."""
        from nexus_telegram import guardar_foto
        p = self.e.get("foto_pedida") or {}
        ind = self._indice(REF)
        n = max([int(m.group(1)) for x in ind for m in [re.match(r"ref(\d+)", x["archivo"])] if m] + [0]) + 1
        destino = REF / f"ref{n}.jpg"
        guardar_foto(ruta, destino)
        base = REF / p["base"] if p.get("base") and (REF / p["base"]).exists() else None
        motivo = self._foto_mala(base, destino) if base else ""
        if motivo:
            destino.unlink(missing_ok=True)
            return f"Esa foto no la guardo: {motivo}."
        ind.append({"archivo": destino.name, "escena": p.get("escena", "new photo"), "apta": "publica",
                    "origen": f"foto {p.get('web', 'IA')}", "fecha": time.strftime("%Y-%m-%d")})
        self._guardar_indice(REF, ind)
        self.e["foto_pedida"] = None
        self._guardar()
        self._diario("material", f"Foto nueva de {p.get('web', 'IA')}", ruta=str(destino))
        return f"Foto nueva guardada en sus fotos ({destino.name}); la usaré en las publicaciones y los clips."

    # ---------------------------------------------------------------- fotos con ChatGPT, a medias con Dani (15/11/2026)
    # La cuenta de ChatGPT de Asuka no tiene API (y manejar la web con su sesión va contra las normas de OpenAI): Athena
    # escribe los prompts y manda la foto de su cara por Telegram; Dani los pega en ChatGPT y reenvía las fotos al bot
    # con «gpt» en el texto; Athena las revisa y las usa en su franja (antes que las de Kaggle).
    def _chatgpt_rutina(self) -> None:
        try:
            hoy = time.strftime("%Y-%m-%d")
            if (not self.e.get("chatgpt_auto", True) or self.e.get("chatgpt_dia") == hoy or self.ocupado
                    or not 9 <= int(time.strftime("%H")) < 12 or not getattr(self, "tg", None)
                    or not self.e.get("id", {}).get("biblia")):
                return
            self.e["chatgpt_dia"] = hoy
            self._guardar()
            self.pedir_chatgpt(2)
        except Exception as ex:
            self.log(f"nexus: chatgpt: {ex!r}"[:200])

    def pedir_chatgpt(self, n: int = 2) -> str:
        bases = [REF / f for f in self.e.get("refs_lynx", self.REFS_LYNX) if (REF / f).exists()]
        if not bases:
            return "No tengo fotos de su cara para mandarte."
        pedidas = [p for p in self.e.get("chatgpt_pedidas", []) if time.time() - p.get("t", 0) < 2 * 86400]
        clase = self.temporada().get("clase", "")
        for franja in ["tarde", "noche", "mediodía", "mañana"][:n]:
            d = self._idea_franja(franja)
            if not d.get("instruccion_en"):
                continue
            base = random.choice(bases)
            prompt = ("Crea una foto vertical (formato 2:3), hiperrealista, de la mujer de la foto adjunta: exactamente "
                      "la misma cara, las mismas gafas finas y el mismo pelo rojo. " + d["instruccion_en"] +
                      " Que parezca una foto hecha con el móvil: piel real con poros, luz natural, manos normales con "
                      "cinco dedos, nada flotando ni objetos imposibles, sin texto ni marcas de agua.")
            pedidas.append({"franja": franja, "escena": d.get("escena", ""), "momento": d.get("momento_es", ""),
                            "base": base.name, "clima": clase, "t": time.time()})
            self.tg.enviar_foto(str(base), f"📸 Foto para ChatGPT ({franja}). Pega esto con esta foto adjunta y "
                                           f"reenvíame la imagen con «gpt»:\n\n{prompt}"[:1024])
        self.e["chatgpt_pedidas"] = pedidas[-6:]
        self._guardar()
        return f"Te he mandado {n} prompts para ChatGPT por Telegram."

    def guardar_foto_chatgpt(self, ruta: Path) -> str:
        from nexus_telegram import guardar_foto
        pedidas = self.e.get("chatgpt_pedidas", [])
        p = pedidas.pop(0) if pedidas else {"franja": "tarde", "escena": "ChatGPT photo", "clima": ""}
        ind = self._indice(REF)
        n = max([int(m.group(1)) for x in ind for m in [re.match(r"ref(\d+)", x["archivo"])] if m] + [0]) + 1
        destino = REF / f"ref{n}.jpg"
        guardar_foto(ruta, destino)
        base = REF / p["base"] if p.get("base") and (REF / p["base"]).exists() else None
        motivo = self._foto_mala(base, destino, p.get("escena", "")) if base else ""
        if motivo:
            destino.unlink(missing_ok=True)
            self.e["chatgpt_pedidas"] = [p] + pedidas          # la idea sigue pendiente
            self._guardar()
            return f"Esa foto de ChatGPT no la uso: {motivo}. Si quieres, pídele que lo corrija y reenvíamela."
        ind.append({"archivo": destino.name, "escena": p.get("escena", ""), "momento": p.get("momento", ""),
                    "apta": "publica", "origen": "ChatGPT (Dani)", "kaggle": True,   # «kaggle»: foto fresca de franja
                    "franja": p.get("franja", "tarde"), "clima": p.get("clima", ""),
                    "nueva": time.strftime("%Y-%m-%d"), "fecha": time.strftime("%Y-%m-%d")})
        self._guardar_indice(REF, ind)
        self.e["chatgpt_pedidas"] = pedidas
        self._guardar()
        self._diario("material", f"Foto de ChatGPT para la {p.get('franja')}", ruta=str(destino))
        return f"Foto de ChatGPT guardada ✅ Sale en la franja de la {p.get('franja')} (si no hay otra ya publicada)."

    def guardar_clip_recibido(self, ruta: Path, pie: str) -> str:
        """Un vídeo que llega por Telegram o el buzón con «clip»: a sus clips (no se publica tal cual)."""
        import shutil
        p = self.e.get("clip_pedido") or {}
        t = normalizar(pie or "")
        web = next((v for k, v in ALIAS_WEB.items() if re.search(rf"\b{k}\b", t)), p.get("clave"))
        nombre = WEBS_CLIP.get(web, (p.get("web") or "web",))[0]
        CLIPS.mkdir(parents=True, exist_ok=True)
        ind = self._indice(CLIPS)
        destino = CLIPS / f"web-{web or 'clip'}-{time.strftime('%Y%m%d-%H%M%S')}{ruta.suffix.lower()}"
        shutil.copy(ruta, destino)
        sin_marca = bool(re.search(r"\bsin marca\b", t))
        ind.insert(0, dict({"archivo": destino.name, "escena": p.get("escena") or "clip de ella con movimiento",
                            "apta": "publica", "origen": f"movimiento {nombre}" + (" (sin marca)" if sin_marca else ""),
                            "foto": p.get("foto", ""), "fecha": time.strftime("%Y-%m-%d")},
                           **({"frase": p["frase"]} if p.get("frase") else {})))
        self._guardar_indice(CLIPS, ind)
        self.e["clip_pedido"] = None
        self._guardar()
        self._diario("material", f"Clip de {nombre} recibido", ruta=str(destino))
        threading.Thread(target=lambda: self.avisar(self.videos_movimiento(maximo=1) or "Clip guardado."),
                         daemon=True, name="nexus-clip-web").start()
        return (f"Clip de {nombre} guardado. Le pongo su frase y su voz y lo meto en la cola de la próxima noche libre"
                + ("" if sin_marca else " (si trae marca de agua, va entero sobre fondo difuminado)") + ".")

    def _recoger_descargas(self) -> list[str]:
        """Los clips que la persona ha bajado de DeeVid, OpenGen o Viggle desde que se los pedí pasan a clips/."""
        p = self.e.get("clip_pedido") or {}
        if not p:
            return []
        nuevos, ind = [], self._indice(CLIPS)
        for d in DESCARGAS:
            for f in sorted(d.glob("*.mp4")) if d.exists() else []:
                from nexus_xbox import PATRON as XBOX
                if f.stat().st_mtime < p.get("t", 0) - 60 or f.stat().st_size < 50_000 or XBOX.search(f.name):
                    continue                                   # (los de Xbox son tuyos, no de DeeVid)
                CLIPS.mkdir(parents=True, exist_ok=True)
                nombre = f"clip{len(ind) + 1:02d}.mp4"
                import shutil
                shutil.move(str(f), CLIPS / nombre)
                ind.insert(0, {"archivo": nombre, "escena": p.get("escena", ""), "apta": "publica",
                               "origen": f"movimiento {p.get('web', '')}", "foto": p.get("foto", ""),
                               "fecha": time.strftime("%Y-%m-%d")})
                nuevos.append(nombre)
                self._diario("material", f"Clip nuevo de {p.get('web', '')}", ruta=str(CLIPS / nombre))
        if nuevos:
            self._guardar_indice(CLIPS, ind)
            self.e["clip_pedido"] = None
            self._guardar()
        return nuevos

    def _fuente(self, usadas: set, animar: bool = True):
        """Para cada escena del guion: el clip o la foto propia que mejor encaje con lo que se ve. La categoría de la
        foto (verde, ámbar, roja) se sortea con la mezcla elegida; si en esa no hay nada libre, se prueba en las otras."""
        _, clips = self._material()
        todas, _ = self._material(("publica", "revisar", "no"))
        mezcla = self.e.get("mezcla") or MEZCLA

        def puntos(x: dict, visual: str) -> int:
            v = set(re.findall(r"[a-z]+", normalizar(visual)))
            return len(v & set(normalizar(x.get("escena", "")).split()))

        PERRAS = {"dog", "dogs", "jazmin", "leia", "perras", "perra", "pets", "pet"}

        entorno = [dict(x, ruta=ENTORNO / x["archivo"]) for x in self._indice(ENTORNO)
                   if x.get("apta") in ("publica", "revisar") and (ENTORNO / x["archivo"]).exists()]

        def elegir(visual_en: str, i: int):
            if i > 0 and entorno:                             # «sus perras», «su cuarto»: la foto de verdad
                libres_e = [x for x in entorno if x["archivo"] not in usadas]
                mejor_e = max(libres_e, key=lambda x: puntos(x, visual_en), default=None)
                pide_perras = bool(PERRAS & set(re.findall(r"[a-z]+", normalizar(visual_en))))
                if pide_perras:                               # si salen las perras, la foto de verdad de ellas
                    con = [x for x in libres_e if PERRAS & set(normalizar(x["escena"]).split())]
                    mejor_e = max(con, key=lambda x: puntos(x, visual_en), default=mejor_e)
                if mejor_e and (puntos(mejor_e, visual_en) >= 2 or (pide_perras and PERRAS & set(
                        normalizar(mejor_e["escena"]).split()))):
                    usadas.add(mejor_e["archivo"])
                    return "imagen", mejor_e["ruta"]       # foto de verdad: quieta (Wan deforma a las perras)
            pide_perras = bool(PERRAS & set(re.findall(r"[a-z]+", normalizar(visual_en))))
            libres_c = [c for c in clips if c["archivo"] not in usadas and not re.search(
                r"\b(dogs?|jazmin|leia|pets?)\b", normalizar(c.get("escena", "")))]   # clips de perras animadas: nunca
            ya_c = set(self.e.get("clips_en_video", []))
            libres_c = [c for c in libres_c if c["archivo"] not in ya_c] or libres_c   # primero los que no han salido
            cats = [k for k in mezcla if mezcla.get(k, 0) > 0 and k != "no"]
            primera = random.choices(cats, weights=[mezcla[k] for k in cats])[0] if cats else "publica"
            libres_f = []
            ya_vistas = set(self.e.get("fotos_en_video", []))
            for cat in [primera] + [k for k in cats if k != primera]:
                libres_f = [f for f in todas if f.get("apta") == cat and f["archivo"] not in usadas]
                nuevas = [f for f in libres_f if f["archivo"] not in ya_vistas]
                if nuevas or libres_f:
                    libres_f = nuevas or libres_f             # las que aún no han salido en ningún vídeo, primero
                    break
            mejor_c = max(libres_c, key=lambda c: puntos(c, visual_en), default=None)
            mejor_f = max(libres_f, key=lambda f: puntos(f, visual_en), default=None)
            if mejor_c and (i == 0 or puntos(mejor_c, visual_en) >= max(1, puntos(mejor_f, visual_en) if mejor_f else 0)):
                usadas.add(mejor_c["archivo"])
                vistos = self.e.setdefault("clips_en_video", [])
                if mejor_c["archivo"] not in vistos:
                    vistos.append(mejor_c["archivo"])
                origen = normalizar(mejor_c.get("origen", ""))
                marca = "sin marca" not in origen and any(w in origen for w in ("deevid", "opengen", "viggle", "kling", "marca"))
                return "clip", mejor_c["ruta"], marca
            if not mejor_f and pide_perras:                   # las perras nunca se inventan con IA: mejor una foto suya
                mejor_f = next((f for f in todas if f["archivo"] not in usadas), None) or (todas[0] if todas else None)
            if not mejor_f:
                return None                                   # sin material: imagen nueva con FLUX
            usadas.add(mejor_f["archivo"])
            vistas = self.e.setdefault("fotos_en_video", [])
            if mejor_f["archivo"] not in vistas:
                vistas.append(mejor_f["archivo"])
            if animar and i == 0 and self.estudio:            # el gancho con movimiento: Wan en Hugging Face, gratis
                try:
                    destino = NX / "clips" / f"wan-{mejor_f['archivo'].rsplit('.', 1)[0]}.mp4"
                    if not destino.exists():
                        destino.parent.mkdir(parents=True, exist_ok=True)
                        self.estudio.clip(f"the woman in the photo, {visual_en}, subtle natural movement, smiles at "
                                          "camera", mejor_f["ruta"], destino, forzar="wan")
                    return "clip", destino
                except Exception as ex:
                    self.log(f"nexus: Wan no ha animado la foto ({ex}); va quieta")
            return "imagen", mejor_f["ruta"]
        return elegir

    def _ordenes_material(self, t: str) -> Respuesta | None:
        m = re.search(r"\b(tengo|ya tengo|he cogido|activad\w*|quita\w*|ya no tengo|cancelad\w*)\b.*\b(hugging ?face )?pro\b", t)
        if m and re.search(r"\bhugging|\bhf\b|\bpro\b", t):
            si = not re.search(r"\b(quita\w*|ya no|cancelad\w*)\b", t)
            self.e["hf_pro"] = si
            self._guardar()
            return Respuesta("Apuntado: con Hugging Face PRO hago más clips al día, vídeos hablando y sonido real en los "
                             "clips mudos." if si else "Apuntado: sin PRO, gasto lo justo del cupo gratis.")
        for w in ("hedra", "heygen", "hey gen", "vidnoz", "gidnoz"):   # webs de «foto que habla»: por su web, no por LTX
            if re.search(rf"\b{w}\b", t):
                return Respuesta(self.pedir_habla_web(ALIAS_WEB.get(w, w)))
        if re.search(r"\b(video|clip)\w* (de ella |de asuka )?(hablando|que hable|hablandome|hablando a camara)\b|\bque hable a camara\b", t):
            self._en_hilo("vídeo hablando", self.hablar_a_camara)
            return Respuesta("Hago un vídeo de Asuka hablando a cámara con su voz. Tarda unos minutos; te aviso.")
        if re.search(r"\b(video|clip)\w* (de |en )?(alta calidad|calidad alta|hd)\b", t):
            self._en_hilo("clip alta calidad", lambda: self.clip_wan(1) or "Hoy no queda cupo de vídeo; mañana más.")
            return Respuesta("Hago un clip de Asuka en alta calidad (LTX 2.3) con su voz. Tarda unos minutos; te aviso.")
        m = re.search(r"\bborra\w* (?:de|en) instagram (?:la (?:publicacion |foto |del? |que )?|el (?:reel |video )?(?:de |del )?)?(.+)", t)
        if m:
            return Respuesta(self.borrar_de_instagram(m.group(1)))
        if re.search(r"\b(que|cual\w*|como) (?:me |le )?(funciona|va) mejor\b|\bestadisticas de (?:las )?publicaciones\b", t):
            return Respuesta(self.actualizar_rendimiento())
        web_dicha = next((v for k, v in ALIAS_WEB.items() if re.search(rf"\b{k}\b", t)), None)
        if web_dicha and re.search(r"\b(sin|no (me )?queda\w*|se (me )?ha acabado|agotad\w*|gastad\w*)\b.*\bcredit\w*|"
                                   r"\bcredit\w*\b.*\b(acabad|agotad|gastad)\w*", t):
            return Respuesta(self.sin_credito(web_dicha))
        if re.search(r"\b(que|cuales?) webs?\b.*\bcredit\w*|\bcreditos\b.*\b(quedan|tengo|hay)\b", t):
            return Respuesta(self.resumen_creditos())
        if re.search(r"\b(haz|prepara|pide|crea)\w* (?:una |otra )?foto\b", t) and (web_dicha == "nanobanana" or
                                                                                re.search(r"\bnueva\b", t)):
            return Respuesta(self.pedir_foto_web("nanobanana"))
        if web_dicha in ("hedra", "heygen", "vidnoz") or re.search(r"\b(que hable|hablando)\b.*\bweb\b", t):
            return Respuesta(self.pedir_habla_web(web_dicha or "hedra"))
        m = re.search(r"\b(prepara|haz|pide|crea)\w* (?:un |otro )?(?:clip|video)\b(?! con movimiento)", t)
        if m and (web_dicha or re.search(r"\b(web|credito)\w*\b", t) or re.search(r"\bclip\b", t)):
            return Respuesta(self.pedir_clip_web(web_dicha))
        if re.search(r"\bya tengo (el |los )?clips?\b", t):
            n = self._recoger_descargas()
            return Respuesta(f"Guardado{'s' if len(n) > 1 else ''} {len(n)} clip{'s' if len(n) > 1 else ''} del "
                             "personaje; los usaré en los próximos vídeos." if n else
                             "No veo ningún vídeo nuevo en Descargas desde que lo pedí. ¿Lo has descargado ya?")
        m = re.search(r"\b(aprueba|vale|quita|retira|bloquea)\w* (?:la )?(?:foto|referencia|imagen) (\d{1,3})\b", t)
        if m:
            ind = self._indice(REF)
            nombre = f"ref{int(m.group(2)):02d}.jpg"
            x = next((r for r in ind if r["archivo"] == nombre), None)
            if not x:
                return Respuesta(f"No tengo la foto {m.group(2)}.")
            x["apta"] = "publica" if m.group(1).startswith(("aprueba", "vale")) else "no"
            self._guardar_indice(REF, ind)
            return Respuesta(f"Foto {m.group(2)}: " + ("la puedo usar en los vídeos." if x["apta"] == "publica"
                                                      else "no la usaré en las redes."))
        m = re.search(r"\bmezcla\D*(\d{1,3})\D+(\d{1,3})\D+(\d{1,3})", t)
        if m:
            v = [int(x) for x in m.groups()]
            if sum(v) == 0:
                return Respuesta("La mezcla no puede ser todo cero.")
            self.e["mezcla"] = dict(zip(("publica", "revisar", "no"), v))
            self._guardar()
            self._diario("ajuste", f"Mezcla de fotos: {v[0]} % verdes, {v[1]} % ámbar, {v[2]} % rojas")
            return Respuesta(f"Hecho: en los vídeos, {v[0]} % fotos verdes, {v[1]} % ámbar y {v[2]} % rojas.")
        m = re.search(r"\busa (?:la )?voz (\d)\b", t)
        if m:
            import shutil
            ref, txt = NX / "voces" / f"voz{m.group(1)}_ref.wav", NX / "voces" / f"voz{m.group(1)}_ref.txt"
            if not (ref.exists() and txt.exists()):
                return Respuesta(f"No tengo la voz {m.group(1)}.")
            shutil.copy(ref, NX / "voz_ref.wav")
            self.e["id"]["voz_ref_texto"] = txt.read_text(encoding="utf-8").strip()
            self._guardar()
            self._diario("ajuste", f"Voz del personaje: la {m.group(1)}", ruta=str(NX / "voces" / f"voz{m.group(1)}_muestra.wav"))
            return Respuesta(f"Hecho: desde ahora {self.e['id'].get('nombre', 'el personaje')} habla con la voz "
                             f"{m.group(1)} en los vídeos.")
        m = re.search(r"\b(?:crea|haz|hazle|genera)\w* (\w+ )?fotos? nuevas?\b", t)
        if m:
            n = numero(m.group(1) or "") or 3
            self._en_hilo("fotos nuevas", lambda: self.crear_fotos(min(n, 6)))
            return Respuesta(f"Hago {min(n, 6)} fotos nuevas de Asuka a partir de las suyas; tardo unos minutos.")
        if re.search(r"\banima\w* (una |sus )?fotos?\b", t):
            self._en_hilo("animar foto", lambda: self.clip_wan() or "Hoy no queda cupo gratis para animar fotos; "
                                                                     "lo intento más tarde.")
            return Respuesta("Animo una de sus fotos con movimiento real (unos 2 minutos) y la preparo con su voz.")
        m = re.search(r"\b(?:video|clip) con sjinn(?: sobre| de)? (.+)$", t)
        if m:
            self._en_hilo("vídeo con SJinn", lambda: self.video_sjinn(m.group(1)))
            return Respuesta("Encargo el vídeo a SJinn (gasta créditos de tu cuenta); te aviso cuando esté.")
        if re.search(r"\b(publica|sube)\w* (ya|ahora|lo de hoy|las de hoy)\b", t):
            hechas = self.publicar_pendientes() if self.redes_conectadas() else []
            return Respuesta(("Publicado: " + "; ".join(hechas)) if hechas else
                             ("No hay nada pendiente cuya hora haya llegado en las redes conectadas." if
                              self.redes_conectadas() else "Aún no hay redes conectadas para publicar sola: "
                              "bash ~/jarvis/configurar_redes_nexus.sh y «nexus, conecta YouTube»."))
        if re.search(r"\b(no publiques sola|para de publicar|publicacion manual)\b", t):
            self.e["auto_publicar"] = False
            self._guardar()
            return Respuesta("Vale: preparo las publicaciones pero no las subo yo; las subes tú o me dices «publica ya».")
        if re.search(r"\b(publica sola|publicacion automatica)\b", t):
            self.e["auto_publicar"] = True
            self._guardar()
            return Respuesta("Hecho: publico sola a su hora en las redes conectadas.")
        if re.search(r"\bconecta\w* (el |su )?youtube\b", t):
            if not self.youtube:
                return Respuesta("No tengo el módulo de YouTube.")
            abrir_web("http://127.0.0.1:8765/nexus/youtube/conectar")
            return Respuesta("Te abro Google: entra con la cuenta de Asuka y pulsa «Permitir». Si sale «acceso "
                             "bloqueado», antes hay que añadir su Gmail como usuario de prueba en Google Cloud.")
        if re.search(r"\bpersonaliza\w*\b|\bactualiza\w* (los |sus )?perfiles\b", t):
            return Respuesta(self.personalizar())
        if re.search(r"\b(que publico|plan (de|del) (hoy|dia)|que toca hoy|publicaciones de hoy)\b", t):
            return Respuesta(self.plan_del_dia(forzar="otra vez" in t or "nuevo" in t))
        if re.search(r"\b(video narrado|videos narrados|money ?printer|asuka cuenta|cuenta (algo|una historia))\b", t):
            m = re.search(r"\bsobre\s+(.{4,80})$", t) or re.search(r"\bde\s+(?!prueba\b)(.{4,80})$", t)
            tema = m.group(1).strip() if m and "narrado" not in m.group(1) else ""
            tema = re.sub(r"\bde prueba\b|\bprueba\b", "", tema).strip(" ,")
            self._en_hilo("narrado", lambda: self.video_narrado(tema, publicar="prueba" not in t))
            return Respuesta("Preparo un vídeo narrado con su voz" + (f" sobre {tema}" if tema else "") + ": guion, su "
                             "voz, metraje con MoneyPrinterTurbo y subtítulos. En el portátil tarda unos 10-20 minutos; "
                             "te aviso.")
        if re.search(r"\b(chat ?gpt|gpt)\b", t) and re.search(r"\b(pide|prompts?|fotos?)\b", t):
            if re.search(r"\b(deja de|para de|no me mandes|no mandes)\b", t):
                self.e["chatgpt_auto"] = False
                self._guardar()
                return Respuesta("Vale, dejo de mandarte prompts para ChatGPT cada mañana.")
            self.e["chatgpt_auto"] = True
            self._en_hilo("chatgpt", lambda: self.pedir_chatgpt(2))
            return Respuesta("Te mando ahora 2 prompts para ChatGPT con la foto de su cara. Reenvíame las imágenes con "
                             "«gpt» en el texto.")
        if re.search(r"\blora\b", t):                 # LoRA de Asuka (29/11/2026)
            lo = self.e.setdefault("lora", {})
            if re.search(r"\b(entrena|reentrena|vuelve a entrenar|haz)\b", t):
                self._en_hilo("lora", lambda: self.avisar("Asuka: " + self.entrenar_lora()))
                return Respuesta("Preparo sus mejores fotos y lanzo el entrenamiento de su LoRA en Kaggle. Tarda unas "
                                 "horas; te aviso con muestras.")
            if re.search(r"\b(usa krea|sin lora|quita el lora|apaga el lora)\b", t):
                lo["listo"] = False
                self._guardar()
                return Respuesta("Vale: las fotos vuelven a hacerse con Krea a partir de una foto suya.")
            if re.search(r"\b(usa|enciende|activa|pon)\b", t):
                import nexus_lora
                if not nexus_lora.MODELO.exists():
                    return Respuesta("Aún no hay LoRA entrenado. Dime «entrena el lora».")
                lo["listo"] = True
                self._guardar()
                return Respuesta("Hecho: las fotos de cada noche se harán con su LoRA.")
            lotes = lo.get("lotes", [])[-3:]
            return Respuesta(f"LoRA de Asuka: {lo.get('estado', 'sin entrenar')}"
                             + (", en uso" if lo.get("listo") else "")
                             + (f". Últimos lotes: {', '.join(str(x['buenas']) + ' buenas de ' + str(x['buenas'] + x['malas']) for x in lotes)}" if lotes else "") + ".")
        if re.search(r"\b(tema|temas) viral(es)?\b|\btendencias? de (hoy|google)\b", t) and not re.search(r"\b(ranking|top)\b", t):
            self._tema_viral()                                  # usa el de hoy o lo rehace si no vale
            v = self.e.get("tema_viral") or {}
            return Respuesta(f"Tema viral de hoy para Asuka: «{v['tema']}» (sale de «{v.get('tendencia', '')}»). Lo uso "
                             "en el próximo ranking; o dime «haz un ranking viral»." if v.get("tema") else
                             "Hoy lo más buscado en España no encaja con Asuka (sucesos, política, tiempo…); sigo con sus temas.")
        if re.search(r"\b(ranking|top ?\d)\b", t):
            prueba = "prueba" in t
            if re.search(r"\bviral(es)?\b|\btendencia", t):             # fuerza el tema viral de hoy
                n = len(self.e.get("rankings_hechos", []))
                if n % 2:
                    self.e["rankings_hechos"] = self.e.get("rankings_hechos", []) + ["(turno viral)"]
            self._en_hilo("ranking", lambda: self.avisar("Asuka: " + self.reel_fotos(publicar=not prueba, ranking=True)))
            return Respuesta("Monto un ranking «Top 5» con sus fotos en 3D, texto en pantalla y una de sus canciones. "
                             "Te aviso.")
        m = re.search(r"\b(aprueba|publica|borra|rechaza|quita)\w*\s+(?:el\s+)?comentario\s+#?(\d+)", t)
        if m:                                                                   # 29/12: moderar desde Telegram
            accion = "publicar" if m.group(1).startswith(("aprueb", "public")) else "borrar"
            r = self.accion_web({"que": "comentario", "id": m.group(2), "accion": accion})
            return Respuesta((f"Comentario #{m.group(2)} " + ("publicado." if accion == "publicar" else "borrado."))
                             if r.get("ok") else f"No he podido: {r.get('error')}")
        m = re.search(r"\b(oculta|quita|muestra|vuelve a poner)\b\s+(?:la\s+)?cancion\s+[«\"]?(.+?)[»\"]?\s+(?:de|en)\s+la\s+web\b", t)
        if m:
            ocultar = m.group(1) in ("oculta", "quita")
            ind = self._indice(NX / "canciones")
            tit = next((c["titulo"] for c in ind if normalizar(c.get("titulo", "")) == m.group(2).strip()), None)
            if not tit:
                return Respuesta("No encuentro esa canción. Mira los títulos en la pestaña «Web» de Nexus.")
            self.accion_web({"que": "cancion", "titulo": tit, "ocultar": ocultar})
            return Respuesta(f"«{tit}» {'oculta' if ocultar else 'visible otra vez'} en la web (se actualiza en unos minutos).")
        if re.search(r"\b(pon|agrega|anade|mete)\w* (la )?web\b.*\bredes\b|\benlace\w* (a|de) la web\b", t):
            self.e["enlaces_t"] = 0
            self._en_hilo("enlaces", lambda: (self._enlaces_rutina(), "Enlaces a la web puestos donde hay API (YouTube, "
                                               "y Facebook si tiene el permiso). Pinterest enlaza cada pin a la web, y "
                                               "Facebook, YouTube y Threads lo llevan en las publicaciones.")[1])
            return Respuesta("Pongo el enlace a su web en sus redes. Te aviso.")
        if re.search(r"\bportada (de la web )?automatica\b", t):
            self.accion_web({"que": "portada", "archivo": ""})
            return Respuesta("La portada de la web vuelve a ser automática: la foto con más «me gusta».")
        if re.search(r"\b(web|pagina|app)\b.*\basuka\b|\bweb\b|\bgithub de asuka\b", t) and re.search(
                r"\b(actualiza|sube|rehaz|publica|github|usuario|clave|estado|como va)\b", t):   # 29/12: web de Asuka
            import web_asuka
            m = re.search(r"\b(?:github|usuario)\b[^a-z0-9]*(?:de asuka )?(?:es )?([a-z0-9][a-z0-9-]{2,38})\s*$", t)
            if m and m.group(1) not in ("asuka", "es", "de"):
                self.e.setdefault("web", {})["usuario"] = m.group(1)
                self._guardar()
                return Respuesta(f"Apuntado: la web irá en https://{m.group(1)}.github.io. Dime «nexus, actualiza la "
                                 "web» cuando hayas añadido la clave en GitHub.")
            if re.search(r"\bclave\b", t):
                return Respuesta("Clave pública de despliegue (se pega en GitHub → el repositorio → Settings → Deploy "
                                 "keys → Add deploy key, marcando «Allow write access»):\n" + web_asuka.clave_publica())
            self._en_hilo("web", self.actualizar_web)
            return Respuesta("Actualizo la web de Asuka (la primera vez tarda: convierte todas las canciones). Te aviso.")
        if re.search(r"\b(dia|fotos?) sensual(es)?\b", t):                      # 24/12: día sensual
            dias = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
            if re.search(r"\b(quita|sin|apaga|desactiva|no)\b", t):
                self.e["sensual_activo"] = False
                self._guardar()
                return Respuesta("Quitado el día sensual: ninguna foto de lencería ni boudoir.")
            m = re.search(r"\b(" + "|".join(dias) + r")\b", t)
            if m:
                self.e["dia_sensual"], self.e["sensual_activo"] = dias.index(m.group(1)), True
                self._guardar()
            dia = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábados", "domingos"][int(self.e.get("dia_sensual", 5))]
            return Respuesta((f"Día sensual: los {dia} (3 fotos esa noche; la de la tarde va solo a Instagram y "
                              "Facebook)." if self.e.get("sensual_activo", True) else "El día sensual está quitado."))
        if re.search(r"\bcumplea[nñ]os de asuka\b|\basuka (cumple|naci[oó])\b", t):   # 24/12: fiestas
            meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
                     "noviembre", "diciembre"]
            m = re.search(r"\b(\d{1,2})\s+de\s+(" + "|".join(meses) + r")\b", t)
            if m:
                self.e["id"]["cumple"] = f"{meses.index(m.group(2)) + 1:02d}-{int(m.group(1)):02d}"
                self._guardar()
                return Respuesta(f"Apuntado: el cumpleaños de Asuka es el {int(m.group(1))} de {m.group(2)}. Ese día "
                                 "lo celebrará con sus seguidores.")
            c = self.e["id"].get("cumple")
            return Respuesta(f"El cumpleaños de Asuka es el {c[3:]}/{c[:2]}." if c else
                             "Aún no tiene cumpleaños. Dime «nexus, el cumpleaños de Asuka es el 3 de marzo».")
        if re.search(r"\bfelicita\w*\b.*\b(fiestas?|navidad|nochebuena|nochevieja|a[nñ]o|reyes|feria|seguidores)\b"
                     r"|\bfelicitaci[oó]n\b", t):
            return Respuesta(self.felicitar_ahora())
        if re.search(r"\bqu[eé] fiesta (toca|es hoy|hay)\b|\bpr[oó]ximas? fiestas?\b|\bcalendario de fiestas\b", t):
            import datetime as _dt
            lineas, d0 = [], _dt.date.today()
            for i in range(0, 120):
                f = self.fiesta(d0 + _dt.timedelta(days=i))
                if f and f["grande"] and (not lineas or not lineas[-1].endswith(f["nombre"])):
                    lineas.append(f"{(d0 + _dt.timedelta(days=i)).strftime('%d/%m')}: {f['nombre']}")
            hoy_f = self.fiesta()
            return Respuesta(("Hoy: " + (hoy_f["nombre"] + (" (día grande)" if hoy_f["grande"] else "") if hoy_f
                                         else "nada especial")) + ". Próximas: " + "; ".join(lineas[:10]) + ".")
        if re.search(r"\b(sonidos?|efectos de sonido|freesound|whoosh)\b", t):     # 17/12
            import nexus_sonidos
            if re.search(r"\b(quita|sin|apaga|desactiva)\b", t):
                self.e["sfx"] = False
                self._guardar()
                return Respuesta("Quito los efectos de sonido de los reels.")
            if re.search(r"\b(pon|activa|enciende)\b", t):
                self.e["sfx"] = True
                self._guardar()
                return Respuesta("Vuelvo a poner los efectos de sonido en los reels.")
            if re.search(r"\bprueba\b", t):
                self._en_hilo("reel", lambda: "Asuka: " + self.reel_fotos(publicar=False)
                              + " Sonidos: " + str(self.e.get("ultimo_sfx", "?")))
                return Respuesta("Monto un reel de prueba con los efectos de sonido de Freesound y te lo mando.")
            if re.search(r"\b(descarga|rellena|actualiza)\b", t):
                self._en_hilo("sonidos", lambda: "Freesound: " + str(nexus_sonidos.rellenar_todo()))
                return Respuesta("Descargo sonidos CC0 de Freesound para el banco de Asuka. Te aviso.")
            return Respuesta(nexus_sonidos.estado_texto() + (" Activados." if self.e.get("sfx", True) else " Desactivados."))
        if re.search(r"\breels?\b.*\bfotos?\b|\bfotos?\b.*\breels?\b|\bfotovideo\b", t):
            prueba = "prueba" in t
            self._en_hilo("reel", lambda: self.avisar("Asuka: " + self.reel_fotos(publicar=not prueba)))
            return Respuesta("Monto un reel con sus mejores fotos recientes y una de sus canciones de fondo. Te aviso.")
        if re.search(r"\b(lynx|momentos?)\b|\bvideo\b.*\bsu cara\b", t):
            self._en_hilo("momento", lambda: self.avisar("Asuka: " + self.lanzar_momento()))
            return Respuesta("Lanzo en Kaggle un vídeo de ella con su cara (3 planos de 5 s con Lynx, de la época y el "
                             "tiempo de hoy). Tarda hora y media; Athena lo monta y te lo manda para aprobar.")
        if re.search(r"\bvideo ?clips?\b.*\b(dibuj\w*|ilustrad\w*|letra|karaoke|enter[oa])\b", t):
            import nexus_videoclip_dibujado as vdib            # 01/01/2027: la canción entera con dibujos y karaoke
            if re.search(r"\b(quita|para|deja|apaga|sin)\w*\b", t):
                self.e["videoclip_dibujo_auto"] = False
                self._guardar()
                return Respuesta("Vale: sin videoclips dibujados semanales (dime «nexus, pon los videoclips dibujados»).")
            if re.search(r"\b(pon|activa|vuelve)\w*\b.*\bvideo ?clips\b", t):
                self.e["videoclip_dibujo_auto"] = True
                self._guardar()
                return Respuesta("Videoclips dibujados activados: uno cada martes con su mejor canción nueva.")
            estado = (self.e.get("videoclip_dibujo") or {}).get("estado")
            if estado in ("preparando", "lanzado", "montando"):
                return Respuesta("Ya hay un videoclip dibujado en marcha; te aviso al terminar.")
            m = re.search(r"\bde (?:la cancion )?[«\"]?(.+?)[»\"]?\s*$", re.sub(r"\s*\bde prueba\b|\bprueba\b", "", t))
            titulo = m.group(1) if m and not re.search(r"\b(dibuj|letra|karaoke)", m.group(1)) else ""
            vdib.en_hilo(self, titulo, avisar=True, prueba="prueba" in t)
            return Respuesta("Preparo el videoclip dibujado" + (f" de «{titulo}»" if titulo else " de su mejor canción nueva")
                             + ": sincronizo la letra, escribo las escenas y mando los dibujos a Kaggle. Te aviso.")
        if re.search(r"\bvideo ?clips?\b", t) and not re.search(r"\b(para|deja|quita)\w*\b", t):
            self.e["videoclip_auto"] = True
            self._en_hilo("videoclip", lambda: self.avisar("Asuka: " + self.lanzar_videoclip()))
            return Respuesta("Preparo el videoclip de su última canción en Kaggle (fotos con el look del estilo, ella "
                             "cantando el estribillo y planos en movimiento). Te aviso cuando esté montado.")
        if re.search(r"\basmr\b", t):
            tema = next((k for k in ASMR_TEMAS if k in t or (k == "cafe" and "cafe" in t)), None)
            if re.search(r"\b(para|deja|quita)\w*\b.*\basmr\b", t):
                self.e["asmr_auto"] = False
                self._guardar()
                return Respuesta("Hecho: dejo de hacer ASMR automáticos. «nexus, haz un asmr» para volver a pedir uno.")
            self.e["asmr_auto"] = True
            self._en_hilo("asmr", lambda: self.avisar("Asuka: " + self.lanzar_asmr(tema)))
            return Respuesta("Preparo un vídeo ASMR de Asuka" + (f" de {ASMR_TEMAS[tema]['titulo']}" if tema else "")
                             + " en Kaggle (sonido y planos). Te aviso cuando esté montado.")
        if re.search(r"\b(publica\w*|sube\w*)\b.*\bsin (preguntar\w*|aprobacion|permiso)\b", t):
            self.e["aprobacion"] = False
            self._guardar()
            return Respuesta("Hecho: Asuka publica sola, sin mandarte nada a aprobar. Para volver, dime «nexus, pídeme "
                             "aprobación».")
        if re.search(r"\b(pideme|pide|quiero)\b.*\baprobacion|\bpreguntame antes de publicar", t):
            m = re.search(r"\b(\d+)\s*(?:h|horas?)\b", t)
            self.e["aprobacion"] = True
            if m:
                self.e["aprobacion_horas"] = max(0.5, min(24, int(m.group(1))))
            self._guardar()
            return Respuesta(f"Hecho: antes de publicar te mando cada cosa a Telegram con «Aprobar» y «Corregir». Si no "
                             f"contestas en {self.e.get('aprobacion_horas', 2):g} h, sale sola.")
        if re.search(r"\bfotos?\b.*\bkaggle\b|\bkaggle\b.*\bfotos?\b", t):
            self._en_hilo("fotos kaggle", lambda: self.lanzar_fotos_kaggle(4))
            return Respuesta("Escribo 4 ideas de fotos y las mando a hacer gratis en Kaggle (Krea 2). Tardan una hora "
                             "más o menos; te aviso cuando estén.")
        if re.search(r"\b(revisa|comprueba|repasa)\w* (las |sus )?(fotos|imagenes)\b(?!.*referencia)", t):
            self._en_hilo("realismo", lambda: self.avisar("Asuka: " + self.revisar_fotos_hechas()))
            return Respuesta("Reviso con lupa las fotos recientes de Asuka (manos, objetos, coherencia) y aparto las "
                             "que no sean realistas. Te aviso al terminar.")
        if re.search(r"\b(revisa|actualiza|sincroniza|lee|mira)\w* (las |la carpeta de )?referencias?\b", t):
            self._en_hilo("referencias", self.sincronizar_referencias)
            return Respuesta("Reviso la carpeta de referencias de Asuka: describo las fotos nuevas y quito las que has "
                             "borrado. Te aviso al terminar.")
        if re.search(r"\b(video|videos)\b.*\b(edit|estetico|sin hablar|con musica)\b|\bedit\b", t) and \
                re.search(r"\b(haz|hazme|crea|monta|otro)\b", t):
            self._en_hilo("edit", lambda: self.video_edit() or "No tengo clips nuevos suficientes (hacen falta 2); "
                                                                "en cuanto haya, lo monto.")
            return Respuesta("Monto un vídeo «edit» de Asuka con sus clips más nuevos, sin hablar y con música; te lo "
                             "mando por Telegram.")
        if re.search(r"\b(haz|hazme|crea|compon|componme|nueva)\b.*\bcancion", t) or re.search(r"\bcanciones de asuka\b", t):
            gen = next((g for g in GENEROS if g in t), "")
            tema = next((x for x in TEMAS if x.split(",")[0].split()[0][:5] in t), "")
            per = next((x for x in PERSONAJES if normalizar(x.split("(")[0].split()[0]) in t), "")
            if per or "personaje" in t:
                tema = "personaje: " + (per or random.choice(PERSONAJES))
            self._en_hilo("canción", lambda: self.lanzar_canciones(1, gen, tema))
            return Respuesta("Escribo la canción de Asuka y la mando a generar gratis en Kaggle; en unos 15-20 minutos "
                             "te llegan dos versiones por Telegram.")
        if re.search(r"\bkaggle\b", t):
            ka = self.e.get("kaggle") or {}
            if re.search(r"\b(como va|estado|que tal|ha terminado|que ha fallado)\b", t):
                if not ka:
                    return Respuesta("Todavía no he lanzado nada en Kaggle.")
                txt = {"lanzado": "Está en marcha", "running": "Está generando los clips",
                       "queued": "Está en cola esperando GPU", "hecho": f"Terminó: {ka.get('clips', 0)} clips",
                       "fallido": "El último lote falló"}.get(ka.get("estado"), ka.get("estado", "?"))
                if ka.get("estado") == "fallido" and ka.get("registro"):
                    txt += ". Lo último del registro: " + ka["registro"][-300:]
                return Respuesta(txt + ".")
            if re.search(r"\bno\b.*\b(solo|sola|automatic)", t):
                self.e["kaggle_auto"] = False
                self._guardar()
                return Respuesta("Vale, no lanzo lotes en Kaggle yo sola; solo cuando me lo pidas.")
            self._en_hilo("kaggle", self.clips_kaggle)
            return Respuesta("Preparo el lote de clips para la GPU de Kaggle; te aviso.")
        if re.search(r"\b(contest|respond)\w* (tu |ella )?sola\b|\b(contestar|responder) sola\b", t):
            self.e["auto_respuestas"] = not re.search(r"\bno (contest|respond)", t)
            self._guardar()
            return Respuesta("Vale, los comentarios sencillos (emojis, piropos, saludos) los contesto yo sola, máximo 12 "
                             "al día; las preguntas y lo delicado te las paso a ti." if self.e["auto_respuestas"] else
                             "Vale, no contesto nada sola: todas las respuestas te las propongo y las envías tú.")
        if re.search(r"\bcomentarios\b", t):
            n = self.leer_comentarios()
            pend = [c for c in self.e.get("comentarios", []) if c.get("propuesta") and not c.get("respondido")
                    and not c.get("ignorado")]
            return Respuesta((f"{n} comentarios nuevos. " if n else "") + (f"Hay {len(pend)} con respuesta propuesta en "
                             "la página de Asuka." if pend else "No hay comentarios por contestar.")
                             + ("" if self.youtube and self.youtube.conectado else " (Solo leo YouTube cuando esté "
                                                                                   "conectado.)"))
        if re.search(r"\b(anima|animame|dale movimiento)\b.*\bfoto\b|\bclip (con|de) movimiento\b", t):
            self._en_hilo("movimiento", lambda: self.clip_wan() or "Hoy no queda cupo gratis para animar fotos; "
                                                                   "lo intento más tarde.")
            return Respuesta("Animo una de tus fotos con movimiento real (tardo unos 2 minutos) y la preparo con tu "
                             "voz para esta noche.")
        if re.search(r"\bvideos? (con|de) movimiento\b", t):
            self._en_hilo("movimiento", lambda: self.videos_movimiento() or "No hay clips con movimiento nuevos.")
            return Respuesta("Preparo tus clips con movimiento con tu voz para esta noche; te aviso.")
        if re.search(r"\b(entregas?|publicaciones|plan)\b.*\b(hoy|del dia)\b", t) and re.search(r"\b(prepara|haz|rehaz)", t):
            self._en_hilo("entregas", self.entregas_hoy)
            return Respuesta("Preparo lo de hoy en todas las redes: fotos en las que sales tú, sola o con tus peques, y "
                             "tus clips con movimiento con tu voz. Te aviso en unos minutos.")
        m = re.search(r"\bmonta(?:r|me)? (?:el )?(?:video )?(?:de )?(.+)$", t)
        if m and not re.search(r"\bxbox\b", t):
            clave = next((k for k in self.MONTAJES if normalizar(k) in m.group(1)), m.group(1).strip())
            self._en_hilo("montaje", lambda: self.montar_historia(clave))
            return Respuesta(f"Monto «{clave}» con las tomas que tengo y mi voz; te aviso.")
        if re.search(r"\bimporta\w* (?:las |mis )?(?:fotos )?(?:de )?referencias?\b", t):
            carpeta = NX / "buzon" / "referencias"
            if not carpeta.exists():
                return Respuesta(f"Deja las fotos en {carpeta} y vuelve a pedírmelo.")
            self._en_hilo("referencias", lambda: self.importar_referencias(carpeta))
            return Respuesta("Añado tus fotos de referencia y las describo; te aviso al terminar.")
        m = re.search(r"\britmo,? diario\b.*\b(activa|on|si|quita|desactiva|off|no)r?\b|\b(activa|quita|desactiva)\w* "
                      r"(?:el )?ritmo,? diario\b", t)
        if m:
            on = not re.search(r"\b(quita|desactiva|off|no)r?\b", t)
            self.e["ritmo_diario"] = on
            self._guardar()
            return Respuesta("Ritmo diario " + ("activado: cada día una foto de mañana, otra de tarde-noche y un vídeo."
                                                 if on else "desactivado: vuelvo al plan de antes (una foto por red)."))
        m = re.search(r"\bfoto (?:de |para )?(?:la )?(manana|mañana|tarde|noche)\b", t)
        if m and re.search(r"\b(haz|hazme|crea|ya|ahora)\b", t):
            franja = "mañana" if m.group(1) in ("manana", "mañana") else "tarde"

            def hacer() -> str:
                arch = self.foto_franja(franja)
                if not arch:
                    return f"No he podido crear la foto de la {franja} (sin cupo o no salía bien); lo intento luego."
                f = next((x for x in self._indice(REF) if x["archivo"] == arch), None)
                n = self._plan_franja(franja, f) if f else 0
                return f"Foto de la {franja} hecha y programada en {n} redes."
            self._en_hilo("franja", hacer)
            return Respuesta(f"Creo la foto de la {franja} y la programo; te aviso.")
        m = re.search(r"\bvoz (?:de |del |de los )?videos? (?:con |de |a )?(?:la de )?(ximena|elvira|natural)\b", t)
        if m:
            nombre = {"ximena": "es-ES-XimenaNeural", "elvira": "es-ES-ElviraNeural"}.get(m.group(1), "es-ES-XimenaNeural")
            self.e["id"].update(voz_video="natural", voz_edge=nombre)
            self._guardar()
            return Respuesta(f"Hecho: los vídeos de Asuka llevan ahora la voz natural de {nombre.split('-')[2][:-6]}.")
        m = re.search(r"\bvoz (?:de |del |de los )?videos? (?:con |de )?(asuka|qwen|la de asuka|la de qwen)\b", t)
        if m:
            self.e["id"]["voz_video"] = "qwen" if "qwen" in m.group(1) else "asuka"
            self._guardar()
            return Respuesta("Hecho: en los vídeos de Asuka uso " + ("la voz de Qwen3 (copia de la voz 2, con cupo diario)."
                             if "qwen" in m.group(1) else "su voz entrenada, la misma que tengo yo."))
        if re.search(r"\b(clips?|capturas?|videos?|partidas?)\b.*\bxbox\b|\bxbox\b.*\b(clips?|capturas?|sube\w*)\b", t):
            if self.ocupado == "xbox":
                return Respuesta("Ya estoy preparando clips de Xbox; te aviso al terminar.")
            self._en_hilo("xbox", lambda: self.clips_xbox(avisar_vacio=True))
            return Respuesta("Busco tus clips de Xbox nuevos y los preparo para YouTube, TikTok y Twitch; tardo unos "
                             "minutos por clip y te aviso.")
        m = re.search(r"\bfoto (?:de perfil )?(?:de |para |en )(?:la cuenta de |el canal de )?(twitch|youtube|tiktok|"
                      r"instagram|x|twitter|pinterest|facebook)\b.*?\b(?:la |es la |pon la |numero )?(\d)\b", t)
        if m:
            red = "x" if m.group(1) == "twitter" else m.group(1)
            arch = f"candidata{m.group(2)}.jpg"
            if not (NX / "retratos" / arch).exists():
                return Respuesta(f"No tengo la foto {m.group(2)} entre las candidatas de perfil.")
            self.e.setdefault("perfil_red", {})[red] = arch
            self._guardar()
            self.hacer_portadas()
            return Respuesta(f"Hecho: en {REDES[red]['nombre']} su foto de perfil será la {m.group(2)}. La tienes en la "
                             "página de Asuka, con las portadas.")
        if re.search(r"\b(portadas?|banners?|cabeceras?|fotos? de perfil)\b", t):
            return Respuesta(self.hacer_portadas())
        if re.search(r"\bmaterial\b", t):
            self._recoger_descargas()
            ind = self._indice(REF)
            cuenta = {a: sum(1 for r in ind if r.get("apta") == a) for a in ("publica", "revisar", "no")}
            return Respuesta(f"Material de {self.e['id'].get('nombre', 'Nexus')}: {len(ind)} fotos ({cuenta['publica']} "
                             f"para usar sola, {cuenta['revisar']} solo si me las apruebas, {cuenta['no']} que no subo) "
                             f"y {len(self._indice(CLIPS))} clips. Están en el panel de Nexus.")
        return None

    # ================================================================ usar los perfiles
    def _guion_humano(self, g: dict, tono: str) -> None:
        """El guion se humaniza entero, de una vez, para que fluya de una escena a otra; y las perras solo se nombran
        en las escenas en las que salen."""
        escenas = g.get("escenas", [])
        perro = re.compile(r"\b(dogs?|jazmin|leia|pets?|perr[oa]s?)\b")
        for e in escenas:
            e["_perras"] = bool(perro.search(normalizar(e.get("visual_en", ""))))
        marcado = "\n".join(f"[{i + 1}] {e.get('texto', '')}" + ("" if e["_perras"] else " (aquí no salen las perras)")
                             for i, e in enumerate(escenas))
        nuevo = self._humano(marcado + "\n\nDevuelve las mismas escenas numeradas [1], [2]… una por línea. En las "
                             "marcadas «aquí no salen las perras» no las nombres. Que se lea como una sola charla "
                             "seguida, fluida.", "guion", tono)
        trozos = re.findall(r"\[(\d+)\]\s*(.+?)(?=\s*\[\d+\]|\Z)", nuevo, re.S)
        if len(trozos) == len(escenas):
            for (_, t), e in zip(trozos, escenas):
                e["texto"] = re.sub(r"\s*\(aquí no salen las perras\)", "", t.strip())
        else:                                                 # si no ha respetado el formato, escena a escena
            for e in escenas:
                e["texto"] = self._humano(e.get("texto", ""), "guion", tono)
        nombra = re.compile(r"(?i)\b(jazm[ií]n|leia|mis peques|mis perras|las perras)\b")
        for e in escenas:                                     # red de seguridad: sin perras en pantalla, sin nombrarlas
            if not e.pop("_perras") and nombra.search(e["texto"]):
                frases = [f for f in re.split(r"(?<=[.!?…])\s+", e["texto"]) if not nombra.search(f)]
                e["texto"] = " ".join(frases) or e["texto"]
        if not any(perro.search(normalizar(e.get("visual_en", ""))) for e in escenas):
            g["caption"] = " ".join(f for f in re.split(r"(?<=[.!?…])\s+", g.get("caption", ""))
                                    if not nombra.search(f)) or g.get("caption", "")

    def _humano(self, texto: str, tipo: str, tono: str = "", limite: int | None = None) -> str:
        from nexus_humano import humanizar
        return self._mes_correcto(humanizar(texto, self.cerebro, tono or self.e["id"].get("biblia", {}).get("tono", ""),
                                            tipo, limite))

    @staticmethod
    def _mes_correcto(texto: str) -> str:
        """3/12/2026: un pie decía «bajo el sol de enero» en diciembre. Las expresiones de ambiente con otro mes
        («tarde de enero», «frío de marzo») pasan al mes de hoy; las fechas («6 de enero», «en enero») no se tocan."""
        meses = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
                 "noviembre", "diciembre"]
        hoy = meses[int(time.strftime("%m")) - 1]
        otros = "|".join(m for m in meses if m != hoy)
        return re.sub(rf"(?i)\b(sol|tarde|tardes|noche|noches|mañana|mañanas|día|días|domingo|sábado|frío|fresco|"
                      rf"calor|luz|cielo|lluvia|vibe|vibes|mood|aire|paseo|look) de ({otros})\b",
                      lambda m: f"{m.group(1)} de {hoy}", texto or "")

    def _de_temporada(self, f: dict) -> bool:
        """13/12/2026: salían fotos de tirantes o de playa en diciembre. ¿Encaja la foto con la época y el tiempo
        de hoy en Sevilla?"""
        import datetime as _dt
        hoy = _dt.date.today()
        m = hoy.month
        if f.get("cosplay"):                                # 14/12: regla de Dani, nada de personajes de anime
            return False
        txt = " ".join(str(f.get(k) or "") for k in ("escena", "descripcion", "momento", "prompt", "archivo")).lower()
        verano = r"piscina|playa|bikini|ba[ñn]ador|verano|pool|beach|swim|resort|sunbath|tirantes|tank top|shorts|" \
                 r"pantal[oó]n corto|sandalia|crop top|sundress|summer|top deportivo|sports bra|sin mangas|sleeveless|" \
                 r"chanclas|flip.?flop|helado|ice cream"
        invierno = r"abrigo|bufanda|coat|scarf|jersey|sweater|gorro|guantes|beanie|gloves|nieve|snow|chimenea|fireplace"
        navidad = r"navidad|navide|christmas|xmas|belén|belen|reyes magos|papá noel|santa claus"
        if m in (10, 11, 12, 1, 2, 3) and re.search(verano, txt):
            return False
        if m in (5, 6, 7, 8, 9) and re.search(invierno, txt):
            return False
        if not (m == 12 or (m == 1 and hoy.day <= 6)) and re.search(navidad, txt):
            return False
        clase = self.temporada().get("clase", "")
        if f.get("clima") in ("lluvia", "tormenta") and clase not in ("lluvia", "tormenta"):
            return False                                    # paraguas con sol, no
        if clase in ("lluvia", "tormenta") and f.get("clima") == "sol" and re.search(
                r"street|park|bridge|plaza|outdoor|calle|parque|puente|terraza|terrace", txt):
            return False                                    # calle soleada un día de lluvia, tampoco
        return True

    def _foto_mezcla(self, usadas: set) -> dict | None:
        """Una foto según la mezcla (verde/ámbar/roja), sin repetir las de los últimos días, y de esta época."""
        mezcla = self.e.get("mezcla") or MEZCLA
        recientes = set(self.e.get("fotos_usadas", [])[-25:]) | usadas
        todas, _ = self._material(("publica", "revisar", "no"))
        # 29/12/2026: el feed perdía su foto de mediodía casi a diario («ese mismo archivo ya está publicado»): se
        # elegía una foto usada hace más de 25 publicaciones. Las ya publicadas en el feed no vuelven a salir.
        ya = self._fotos_publicadas()
        todas = [f for f in todas if Path(f["archivo"]).stem not in ya] or []
        de_ahora = [f for f in todas if self._de_temporada(f)]
        todas = de_ahora or todas
        cats = [k for k in mezcla if mezcla[k] > 0]
        if not cats or not todas:
            return None
        import datetime as _dt
        hace10 = (_dt.date.today() - _dt.timedelta(days=10)).isoformat()
        frescas = [f for f in todas if f.get("apta") == "publica" and f.get("nueva", "") >= hace10
                   and f["archivo"] not in recientes and f["archivo"] not in set(self.e.get("fotos_usadas", []))]
        if frescas:                                         # recién hechas (o pedidas por ti): primero
            f = sorted(frescas, key=lambda x: (not x.get("pedida"), x.get("nueva", "")))[0]
            usadas.add(f["archivo"])
            self.e["fotos_usadas"] = (self.e.get("fotos_usadas", []) + [f["archivo"]])[-200:]
            return f
        primera = random.choices(cats, weights=[mezcla[k] for k in cats])[0]
        hace45 = (_dt.date.today() - _dt.timedelta(days=45)).isoformat()
        for cat in [primera] + [k for k in cats if k != primera]:
            libres = [f for f in todas if f.get("apta") == cat and f["archivo"] not in recientes]
            nuevas = [f for f in libres if max(f.get("nueva", ""), f.get("fecha", "")) >= hace45]
            libres = nuevas or libres                       # mejor de este mes y medio que de agosto
            if libres:
                f = random.choice(libres)
                usadas.add(f["archivo"])
                self.e["fotos_usadas"] = (self.e.get("fotos_usadas", []) + [f["archivo"]])[-200:]
                return f
        if todas:                                           # todas usadas hace poco: la que lleve más tiempo sin salir
            orden = {a: i for i, a in enumerate(self.e.get("fotos_usadas", []))}
            f = min(todas, key=lambda x: orden.get(x["archivo"], -1))
            usadas.add(f["archivo"])
            self.e["fotos_usadas"] = (self.e.get("fotos_usadas", []) + [f["archivo"]])[-200:]
            return f
        return None

    def _fotos_publicadas(self) -> set[str]:
        """Fotos (por nombre base) que ya han salido en el feed de alguna red: no se repiten. Las historias no cuentan."""
        out = set(self.e.get("fotos_feed_publicadas", []))
        for c in self.e.get("cola", []):
            if c.get("estado") == "publicado" and c.get("tipo") == "foto" and not c.get("error"):
                out.add(Path(c.get("archivo", "")).name.split(".")[0])
        return out

    def _historias_publicadas(self) -> set[str]:
        """01/01/2027: fotos que ya salieron en historia (se perdían 1-2 historias al día por repetidas)."""
        out = set(self.e.get("historias_publicadas", []))
        for c in self.e.get("cola", []):
            if c.get("tipo") == "historia" and (c.get("estado") == "publicado" or "ya está publicado" in str(c.get("error"))):
                out.add(Path(c.get("archivo", "")).name.split(".")[0])
        return out

    HORAS_HISTORIA = ("09:40", "14:10", "19:25", "22:20")   # 13/12/2026: las horas con más gente mirando historias

    def _historias_del_dia(self, cola: list, hoy: str, desde: str, usadas: set) -> list[dict]:
        """13/12/2026 (Dani: «más historias, en las horas de más visitas»): 4 historias al día en Instagram y en la
        página de Facebook, cada una con otra foto suya de esta época (y alguna vez el vídeo con movimiento de ayer).
        Las historias duran 24 h y no le quitan alcance al feed, así que van ya aprobadas (sin preguntar)."""
        import datetime as _dt
        hechas = {(c.get("hora") or "")[:2] for c in cola if c.get("tipo") == "historia" and c.get("dia") == hoy
                  and c.get("origen") != "eco"}
        ayer = (_dt.date.today() - _dt.timedelta(days=1)).isoformat()
        mov = [c for c in self.e.get("cola", []) if c.get("origen") == "movimiento" and c.get("estado") == "publicado"
               and c.get("dia", "") >= ayer and (NX / c.get("archivo", "")).exists()]
        out, clip_usado = [], False
        fi = self.fiesta()
        felicita = bool(fi and fi["grande"] and fi["rotulo"]) and not any(
            c.get("felicitacion") for c in cola if c.get("dia") == hoy)
        for hora in self.HORAS_HISTORIA:
            if hora < desde or hora[:2] in hechas:
                continue
            h = None
            if felicita:                                    # 24/12: la primera historia del día festivo, felicitando
                h = self._foto_de_fiesta(usadas, fi)
                if h:
                    tarjeta = self._tarjeta_fiesta(REF / h["archivo"], fi["rotulo"], hoy)
                    if tarjeta:
                        h = {"archivo": "", "rel": str(tarjeta.relative_to(NX)), "felicitacion": True}
                        felicita = False
            if mov and not clip_usado and random.random() < 0.5:
                h, clip_usado = {"archivo": "", "rel": mov[-1]["archivo"]}, True
            ya_h = self._historias_publicadas()
            for _ in range(8):                              # solo fotos aptas y que no hayan salido ya en historia
                if h:
                    break
                f = self._foto_mezcla(usadas)
                if f and f.get("apta") == "publica" and Path(f["archivo"]).stem not in ya_h:
                    h = f
            if not h:
                continue
            for red_h, desfase in (("instagram", 0), ("facebook", 2)):
                m = min(int(hora[:2]) * 60 + int(hora[3:]) + desfase + random.randint(-6, 6), 1439)
                out.append({"id": f"{hoy}-historia-{red_h[:2]}-{hora[:2]}-{int(time.time()) % 100000}", "dia": hoy,
                            "red": red_h, "tipo": "historia", "plan_auto": True, "origen": "historia",
                            "archivo": h.get("rel") or f"referencias/{h['archivo']}", "texto": "(historia: sin texto)",
                            "hora": f"{m // 60:02d}:{m % 60:02d}", "estado": "pendiente",
                            "felicitacion": bool(h.get("felicitacion")),
                            "aprob": {"lote": "historia", "estado": "aprobado", "t": time.time()}})
        return out

    FIESTA_RX = {"navidad": r"christmas|xmas|navid|tree|lights|luces|sweater|jersey|gift|regalo|winter|invierno|scarf|"
                            r"bufanda|coat|abrigo|cozy|manta|blanket",
                 "feria": r"feria|flamenc|lantern|farolillo|caseta|dress|vestido",
                 "verano": r"summer|verano|beach|playa|pool|piscina|sunglass|gafas de sol"}

    def _foto_de_fiesta(self, usadas: set, fi: dict) -> dict | None:
        """Una foto suya apta y de esta época que pegue con la fiesta (luces, jersey, regalos…); si no hay, la mejor apta."""
        n = fi["nombre"].lower()
        clave = ("navidad" if re.search(r"navid|nochebuena|nochevieja|año nuevo|reyes|inocentes|inmaculada|constituc|"
                                        r"loreto", n) else "feria" if "feria" in n or "velá" in n else
                 "verano" if re.search(r"verano|vacacion|salida|vuelta", n) else "")
        cand = []
        for _ in range(10):
            f = self._foto_mezcla(usadas)
            if f and f.get("apta") == "publica":
                cand.append(f)
                usadas.add(f["archivo"])
        if not cand:
            return None
        if clave:
            rx = self.FIESTA_RX[clave]
            buenas = [f for f in cand if re.search(rx, " ".join(str(f.get(k) or "") for k in
                                                                ("escena", "descripcion", "momento", "prompt")).lower())]
            if buenas:
                return buenas[0]
        return cand[0]

    def _tarjeta_fiesta(self, foto: Path, rotulo: str, hoy: str) -> Path | None:
        """Historia de felicitación: su foto en vertical (fondo difuminado si no encaja) con el rótulo arriba en grande."""
        try:
            from PIL import Image, ImageDraw, ImageFilter, ImageFont, ImageOps
            W, H = 1080, 1920
            im = ImageOps.exif_transpose(Image.open(foto)).convert("RGB")
            fondo = ImageOps.fit(im, (W, H)).filter(ImageFilter.GaussianBlur(40))
            fondo = Image.blend(fondo, Image.new("RGB", (W, H), (0, 0, 0)), 0.35)
            esc = min(W / im.width, (H * 0.74) / im.height)      # deja arriba sitio para el rótulo y la firma
            fg = im.resize((max(1, int(im.width * esc)), max(1, int(im.height * esc))), Image.LANCZOS)
            fondo.paste(fg, ((W - fg.width) // 2, H - fg.height - int(H * 0.04)))
            # degradado oscuro arriba para que se lea el rótulo
            grad = Image.new("L", (1, 520))
            for y in range(520):
                grad.putpixel((0, y), int(200 * (1 - y / 520)))
            fondo.paste(Image.new("RGB", (W, 520), (0, 0, 0)), (0, 0), grad.resize((W, 520)))
            texto = "".join(ch for ch in rotulo if ord(ch) < 0x2000).strip()   # sin emojis (la fuente no los tiene)
            fuente = None
            for ruta in ("/usr/share/fonts/truetype/dejavu/DejaVuSerif-Bold.ttf",
                         "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                         "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"):
                if Path(ruta).exists():
                    tam = 118
                    while tam > 54:
                        fuente = ImageFont.truetype(ruta, tam)
                        if ImageDraw.Draw(fondo).textlength(texto, font=fuente) <= W * 0.88:
                            break
                        tam -= 6
                    break
            fuente = fuente or ImageFont.load_default()
            d = ImageDraw.Draw(fondo)
            ancho = d.textlength(texto, font=fuente)
            x, y = (W - ancho) / 2, 150
            for dx, dy in ((4, 4), (3, 3), (2, 2)):
                d.text((x + dx, y + dy), texto, font=fuente, fill=(0, 0, 0))
            d.text((x, y), texto, font=fuente, fill=(255, 236, 200))
            firma = ImageFont.truetype(fuente.path, 44) if hasattr(fuente, "path") else fuente
            f2 = "Asuka"
            d.text(((W - d.textlength(f2, font=firma)) / 2, y + fuente.size + 22), f2, font=firma, fill=(235, 70, 70))
            dest = NX / "fiestas" / f"{hoy}-{re.sub(r'[^a-z0-9]+', '-', normalizar(texto))[:30]}.jpg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            fondo.save(dest, quality=92)
            return dest
        except Exception as ex:
            self.log(f"nexus: tarjeta de fiesta: {ex!r}")
            return None

    def felicitar_ahora(self) -> str:
        """«nexus, felicita las fiestas»: una historia de felicitación ya (Instagram y página de Facebook)."""
        fi = self.fiesta()
        if not fi or not fi.get("rotulo"):
            return "Hoy no hay ninguna fiesta señalada que felicitar."
        h = self._foto_de_fiesta(set(), fi)
        t = self._tarjeta_fiesta(REF / h["archivo"], fi["rotulo"], time.strftime("%Y-%m-%d")) if h else None
        if not t:
            return "No he podido preparar la felicitación (sin foto apta)."
        hoy, base = time.strftime("%Y-%m-%d"), time.time() + 120
        for red_h, desfase in (("instagram", 0), ("facebook", 2)):
            self.e.setdefault("cola", []).append({
                "id": f"{hoy}-fiesta-{red_h[:2]}-{int(time.time()) % 100000}", "dia": hoy, "red": red_h,
                "tipo": "historia", "origen": "historia", "archivo": str(t.relative_to(NX)), "felicitacion": True,
                "texto": "(historia: sin texto)", "hora": time.strftime("%H:%M", time.localtime(base + desfase * 60)),
                "estado": "pendiente", "aprob": {"lote": "historia", "estado": "aprobado", "t": time.time()}})
        self._guardar()
        try:
            self.enviar_foto(str(t), f"Felicitación de {fi['nombre']} lista: sale en historias en 2 minutos.")
        except Exception:
            pass
        return f"Hecho: felicitación de {fi['nombre']} («{fi['rotulo']}») en historias de Instagram y Facebook en 2 minutos."

    def _historia_eco(self, c: dict) -> None:
        """Lo que sale en el feed de Instagram se anuncia también en historias (IG y Facebook) 10 minutos después,
        como hace cualquier creadora («post nuevo»). Ya estaba aprobado, así que no se vuelve a preguntar."""
        hoy = time.strftime("%Y-%m-%d")
        if c.get("tipo") == "video":                       # historia de vídeo: máximo 60 s
            try:
                import subprocess
                dur = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of",
                                            "csv=p=0", str(NX / c["archivo"])], capture_output=True, text=True,
                                           timeout=30).stdout.strip() or 999)
            except Exception:
                dur = 999
            if dur > 59:
                return
        if sum(1 for x in self.e.get("cola", []) if x.get("tipo") == "historia" and x.get("dia") == hoy) >= 16:
            return                                          # tope: 8 historias por red y día
        t = time.time() + 600
        for red_h, desfase in (("instagram", 0), ("facebook", 2)):
            self.e.setdefault("cola", []).append({
                "id": f"{hoy}-eco-{red_h[:2]}-{int(time.time()) % 100000}", "dia": hoy, "red": red_h,
                "tipo": "historia", "origen": "eco", "archivo": c["archivo"], "texto": "(historia: sin texto)",
                "hora": time.strftime("%H:%M", time.localtime(t + desfase * 60)), "estado": "pendiente",
                "aprob": {"lote": "eco", "estado": "aprobado", "t": time.time()}})
        self._guardar()

    def _contexto_textos(self) -> str:
        """13/12/2026: los textos salían «muy random». Cómo escribe de verdad una chica sevillana en redes hoy."""
        seccion = SECCIONES.get(time.localtime().tm_wday, "")
        seccion = (f" SECCIÓN DE HOY (una publicación del día la lleva, con su etiqueta): {seccion}." if seccion else "")
        tend = ["#" + t["tag"] for t in (self.e.get("hashtags_tendencia") or {}).get("tags", [])][:10]
        tend_txt = (" Temas que se mueven hoy en TikTok España (úsalos solo si pegan con la foto): "
                    + ", ".join(str(x) for x in tend[:10]) + ".") if tend else ""
        return (f"CÓMO ESCRIBE: como una chica de {self.edad_asuka()} años de Sevilla en sus redes, no como una marca. Habla de lo que "
                "ha hecho hoy de verdad y de lo que se ve en la foto, con un detalle concreto (el sitio, la luz, el frío, "
                "las luces de Navidad si es diciembre, el puente o el finde si toca). Frases cortas, a veces sin "
                "mayúscula inicial, como mucho un emoji, alguna expresión andaluza suave (illo, qué arte, mi arma) muy de "
                "vez en cuando. Lo que mejor le ha funcionado (sus estadísticas): preguntas CONCRETAS sobre videojuegos o "
                "algo de la foto («¿cuál es vuestro juego de mundo abierto favorito?»): úsalas en una de cada tres "
                "publicaciones, no en todas. Prohibido: frases de autoayuda o motivación, «vibes» y «mood» de relleno, "
                "preguntas genéricas (¿y vosotros qué?, ¿cuál es vuestro plan?), repetir «bajo el sol sevillano», "
                "hablar del tiempo si la foto no lo enseña, inventar planes que no salen en la foto. PERSONALIDAD: "
                "humor seco, directo e inteligente; opina (de juegos, series, sagas, del gimnasio, de Sevilla) y se "
                "moja, como alguien con gustos claros. Es una creadora IA y no lo esconde si sale el tema." + seccion
                + tend_txt + self._fiesta_txt())

    def edad_asuka(self) -> int:
        """24/12/2026: nació el 15/07/2000 (Dani); se guarda en id.nacimiento."""
        import datetime as _dt
        try:
            n = _dt.date.fromisoformat(self.e["id"].get("nacimiento") or "2000-07-15")
        except ValueError:
            return 26
        h = _dt.date.today()
        return h.year - n.year - ((h.month, h.day) < (n.month, n.day))

    def _fiesta_txt(self) -> str:
        f = self.fiesta()
        if not f or not f["grande"]:
            return ""
        return (f" HOY ES {f['nombre'].upper()}: esta publicación también va de eso; {f['deseo']}. Que suene a ella, "
                "con cariño de verdad y sin frases de tarjeta de felicitación.")

    def plan_del_dia(self, forzar: bool = False, solo_ella: bool = False) -> str:
        """Lo que se publica hoy en cada red: textos ya humanizados, foto o vídeo, y la hora buena."""
        hoy = time.strftime("%Y-%m-%d")
        if not forzar and any(c.get("dia") == hoy and c.get("estado") in ("pendiente", "publicado")
                              and c.get("tipo") in ("foto", "historia", "carrusel") for c in self.e.get("cola", [])):
            return "El plan de hoy ya está hecho; lo tienes en la página de Asuka."
        b = self.e["id"].get("biblia", {})
        usadas: set = set()
        fotos = {k: self._foto_mezcla(usadas) for k in ("x", "instagram", "facebook", "pinterest")}
        for f in fotos.values():
            if f:
                f["rel"] = f"referencias/{f['archivo']}"
        ent = [x for x in self._indice(ENTORNO) if x.get("apta") == "publica" and (ENTORNO / x["archivo"]).exists()
               and x["archivo"] not in self.e.get("entorno_usadas", [])[-6:]]
        if ent and not solo_ella and random.random() < 0.35:                 # algunos días, su mundo: las perras, el cuarto, la colección
            x = random.choice(ent)
            red = random.choice(["instagram", "facebook", "x"])
            fotos[red] = dict(x, rel=f"entorno/{x['archivo']}",
                              escena=f"{x.get('descripcion', x['escena'])} (ella no sale en la foto; habla de ello)")
            self.e.setdefault("entorno_usadas", []).append(x["archivo"])
        desc = {k: (f["escena"] if f else "") for k, f in fotos.items()}
        d = self._ia("Eres community manager de una creadora de contenido española. Devuelve SOLO JSON.",
                     f"Creadora: {self.e['id'].get('nombre')}. {b.get('resumen', BASE)} Tono: {b.get('tono', '')}. "
                     f"Regla: {TRANSPARENCIA} {self.resumen_rendimiento(para_ia=True)} "
                     f"Hoy es {time.strftime('%A %d de %B de %Y')}. Contexto real de hoy en Sevilla: "
                     f"{self.temporada()['es']} {self._contexto_textos()} Escribe las publicaciones de hoy, "
                     f"cada una sobre su foto: x (foto: {desc['x']}; post de máx 260 caracteres), instagram (foto: "
                     f"{desc['instagram']}; caption 1-3 frases + 5 hashtags), facebook (foto: {desc['facebook']}; post "
                     f"corto), pinterest (foto: {desc['pinterest']}; titulo máx 90 y descripcion máx 400 con palabras "
                     "que se buscan). Solo habla de sus perras («mis peques», Jazmín y Leia) en la publicación cuya foto es de "
                     "ellas; en las demás, ni las nombres. Habla solo de lo que se ve en cada foto: no inventes juegos, "
                     "mascotas (no tiene gato) ni cosas que no salen. Nada de anuncios ni frases hechas. Cada texto distinto en arranque y ritmo; sus muletillas, "
                     "como mucho una por texto y nunca la misma en dos publicaciones. JSON: {\"x\": \"…\", \"instagram\": \"…\", "
                     "\"facebook\": \"…\", \"pinterest_titulo\": \"…\", \"pinterest\": \"…\", "
                     "\"horas\": {\"x\": \"HH:MM\", \"instagram\": \"HH:MM\", \"facebook\": \"HH:MM\", \"pinterest\": \"HH:MM\"}}",
                     max_tokens=1200)
        tono = b.get("tono", "")
        ya = {c["red"] for c in self.e.get("cola", []) if c.get("dia") == hoy and c.get("estado") == "publicado"}
        cola = [c for c in self.e.get("cola", []) if (c.get("estado") == "pendiente"
                and (c.get("dia") != hoy or c.get("origen") in ("xbox", "telegram", "movimiento")))
                or (c.get("dia") == hoy and c.get("estado") == "publicado")][-40:]
        minimo = time.strftime("%H:%M", time.localtime(time.time() + 20 * 60))
        lim = {"x": 270, "instagram": 600, "facebook": 600, "pinterest": 450}
        for k, f in fotos.items():
            if not f or not d.get(k) or k in ya or k in set(self.e.get("redes_pausadas", ["x"])):
                continue
            hora = (d.get("horas") or {}).get(k, "") or minimo
            if forzar and hora < minimo:                  # rehecho a media tarde: nada con la hora ya pasada
                hora = minimo
                minimo = time.strftime("%H:%M", time.localtime(time.time() + (20 + 35 * (len(cola) % 4)) * 60))
            item = {"id": f"{hoy}-{k}-{int(time.time()) % 100000}", "dia": hoy, "red": k, "tipo": "foto",
                    "plan_auto": int(time.strftime("%H")) >= 10, "archivo": f.get("rel") or f"referencias/{f['archivo']}",
                    "texto": self._humano(d[k], "post" if k in ("x", "facebook") else "caption", tono, lim[k]),
                    "hora": hora, "estado": "pendiente"}
            if k == "pinterest":
                item["titulo"] = self._humano(d.get("pinterest_titulo", ""), "post", tono, 90)
            cola.append(item)
        if "instagram" not in ya:
            cola += self._historias_del_dia(cola, hoy, minimo if forzar else "00:00", usadas)
        car = self._carrusel_semanal(cola, hoy, minimo if forzar else "12:30")
        if car:
            cola.append(car)
        for i, v in enumerate(self.e.get("videos", [])):          # vídeos aprobados aún sin publicar
            if not v.get("aprobado"):
                continue
            meta = {}
            try:
                meta = json.loads((Path(v["carpeta"]) / "publicacion.json").read_text(encoding="utf-8"))
            except (OSError, ValueError, KeyError):
                pass
            texto = (meta.get("caption", "") + "\n" + " ".join(meta.get("hashtags", [])[:5])).strip()
            for red in ("tiktok", "instagram", "youtube"):
                if red in v.get("publicado", {}) or any(c["id"] == f"v{i}-{red}" for c in cola):
                    continue
                cola.append({"id": f"v{i}-{red}", "dia": hoy, "red": red, "tipo": "video",
                             "archivo": v["ruta"].split("/nexus/", 1)[-1], "texto": texto,
                             "titulo": meta.get("titulo_youtube", v["titulo"]), "video": i, "estado": "pendiente",
                             "hora": "19:00" if red != "youtube" else "17:00"})
        self.e["cola"] = cola
        self._guardar()
        n = sum(1 for c in cola if c["dia"] == hoy)
        self._diario("ajuste", f"Plan de hoy: {n} publicaciones preparadas")
        return (f"Plan de hoy listo: {n} publicaciones con su foto o vídeo, el texto y la hora. Están en la página de "
                "Asuka, en «Hoy toca»: copias el texto, abres la red y lo subes; luego pulsas «Hecho».")

    def accion(self, j: dict) -> dict:
        """Botones de la página: publicado / descartar / publicar en YouTube / responder un comentario."""
        tipo = j.get("tipo")
        if tipo == "web":                                   # 29/12: pestaña «Web» (administración de la web)
            return self.accion_web(j)
        if tipo == "publicar":
            c = next((x for x in self.e.get("cola", []) if x["id"] == j.get("id")), None)
            if not c:
                return {"ok": False, "error": "no está en la cola"}
            if j.get("texto"):
                c["texto"] = str(j["texto"])[:2200]
            try:
                self._publicar(c)
            except Exception as ex:
                return {"ok": False, "error": str(ex)[:200]}
            return {"ok": True, "url": c.get("url", "")}
        if tipo == "deshacer":
            c = next((x for x in self.e.get("cola", []) if x["id"] == j.get("id")), None)
            if c and (c.get("estado") == "descartado" or (c.get("estado") == "publicado" and c.get("marcado"))):
                c["estado"] = "pendiente"
                c.pop("url", None)
                self._guardar()
            return {"ok": True}
        if tipo == "apta":
            nombre, apta = str(j.get("archivo", "")), j.get("apta")
            if apta not in ("publica", "revisar", "no"):
                return {"ok": False, "error": "color no válido"}
            ind = self._indice(REF)
            r = next((x for x in ind if x["archivo"] == nombre), None)
            if not r:
                return {"ok": False, "error": "foto no encontrada"}
            r["apta"] = apta
            r.pop("nueva_sin_ver", None)
            self._guardar_indice(REF, ind)
            self._diario("ajuste", f"{nombre} → {apta}")
            return {"ok": True}
        if tipo == "quitar_prompt":
            cola = self.e.get("prompts_fotos", [])
            i = int(j.get("i", -1))
            if 0 <= i < len(cola):
                cola.pop(i)
                self._guardar()
                return {"ok": True}
            return {"ok": False, "error": "no está"}
        if tipo == "limpiar_prompts":
            n = self._limpiar_prompts()
            self._guardar()
            return {"ok": True, "quitados": n}
        if tipo == "contestar":
            if not self.e.get("pregunta"):
                return {"ok": False, "error": "no hay pregunta pendiente"}
            texto = str(j.get("texto", "")).strip()[:500]
            self._diario("tu", texto + " (desde el panel)")
            self._en_hilo("respuesta", lambda: self.responder(texto).texto)
            return {"ok": True}
        if tipo == "rapida":
            que = j.get("que")
            trabajos = {"fotos": ("fotos", lambda: self.crear_fotos(3)),
                        "clip": ("clip", lambda: self.clip_wan(1)),
                        "narrado": ("narrado", lambda: self.video_narrado()),
                        "plan": ("plan", lambda: self.plan_del_dia(forzar=True)),
                        "comentarios": ("comentarios", lambda: f"{self.leer_comentarios()} comentarios nuevos."),
                        "estadisticas": ("estadísticas", self.actualizar_rendimiento),
                        "hedra": ("hedra", lambda: self.pedir_habla_web("hedra")),
                        "gemini": ("gemini", lambda: self.pedidas_a_gemini(3)),
                        "refrescar": ("refrescar", self._refrescar_todo)}
            if que not in trabajos:
                return {"ok": False, "error": "acción desconocida"}
            apagado = {"clip": not self._desde_foto(), "narrado": not self.e.get("narrado_auto", False),
                       "hedra": not self.e.get("webs_manuales", False)}
            if apagado.get(que):                        # 15-16/11/2026: dan vídeos con fallos; solo si Dani los reactiva
                return {"ok": False, "error": "apagado: daba vídeos con fallos (tazas que flotan, caras que cambian)"}
            if self.ocupado and que != "refrescar":
                return {"ok": False, "error": f"estoy con {self.ocupado}; en cuanto acabe"}
            nombre, fn = trabajos[que]
            if que == "refrescar":
                threading.Thread(target=fn, daemon=True, name="nexus-refrescar").start()
            else:
                self._en_hilo(nombre, fn)
            return {"ok": True}
        if tipo in ("hecho", "descartar", "youtube"):
            c = next((x for x in self.e.get("cola", []) if x["id"] == j.get("id")), None)
            if not c:
                return {"ok": False, "error": "no está en la cola"}
            if tipo == "descartar":
                c["estado"] = "descartado"
                self._diario("ajuste", f"Descartada la publicación de {REDES[c['red']]['nombre']}: {c['texto'][:80]}")
            elif tipo == "youtube":
                if not (self.youtube and self.youtube.conectado):
                    return {"ok": False, "error": "YouTube sin conectar"}
                r = self.youtube.subir(NX / c["archivo"], c.get("titulo", "")[:100], c["texto"],
                                       [h.lstrip("#") for h in re.findall(r"#\w+", c["texto"])])
                c.update(estado="publicado", url=r["url"], privacidad=r["privacidad"])
            else:
                c.update(estado="publicado", url=str(j.get("url") or "")[:300], marcado=True)
            if c["estado"] == "publicado":
                c["publicado_t"] = time.strftime("%Y-%m-%d %H:%M")
                if c.get("tipo") == "video" and isinstance(c.get("video"), int) \
                        and 0 <= c["video"] < len(self.e.get("videos", [])):     # los de movimiento/narrados no tienen
                    self.e["videos"][c["video"]].setdefault("publicado", {})[c["red"]] = c.get("url", "") or "sí"
                self._diario("publicado", f"Publicado en {REDES[c['red']]['nombre']}: {c['texto'][:120]}",
                             ruta=str(NX / c["archivo"]), url=c.get("url", ""))
            self._guardar()
            return {"ok": True, "url": c.get("url", "")}
        if tipo in ("responder", "ignorar"):
            com = next((x for x in self.e.get("comentarios", []) if x["id"] == j.get("id")), None)
            if not com:
                return {"ok": False, "error": "comentario no encontrado"}
            if tipo == "responder":
                texto = str(j.get("texto") or com.get("propuesta") or "").strip()
                if not texto:
                    return {"ok": False, "error": "respuesta vacía"}
                self._enviar_respuesta(com, texto)
            else:
                com["ignorado"] = True
            self._guardar()
            return {"ok": True}
        return {"ok": False, "error": "acción desconocida"}

    def _enviar_respuesta(self, com: dict, texto: str, sola: bool = False) -> None:
        if com.get("tipo") == "privado":
            from nexus_publicar import responder_privado
            responder_privado(com["red"], com["usuario"], texto)
        elif com.get("red") == "instagram":
            from nexus_publicar import instagram_responder
            instagram_responder(com["id"], texto)
        elif com.get("red") == "facebook":
            from nexus_publicar import facebook_responder
            facebook_responder(com["id"], texto)
        else:
            self.youtube.responder(com["id"], texto)
        com.update(respondido=texto, **({"sola": True} if sola else {}))
        self._diario("comentario", f"Respondido{' sola' if sola else ''} a {com['autor']}: {texto}")

    def _puede_responder_sola(self, c: dict, clase: str, tope: int = 60) -> bool:
        """Solo lo que no tiene riesgo: emojis, piropos, saludos y ánimos, con un tope diario. Preguntas, críticas,
        enlaces, menciones o cualquier cosa sobre si es real/IA siguen pasando por ti."""
        if not self.e.get("auto_respuestas", True) or clase not in ("simple", "pregunta"):
            return False
        crudo = c.get("texto", "")
        t = normalizar(crudo)
        privado = c.get("tipo") == "privado"
        if len(crudo) > (400 if privado else 220) or "http" in t or "www." in t or (not privado and "@" in crudo) \
                or (clase == "simple" and "?" in crudo):
            return False
        # dinero, colaboraciones, quedar, contacto fuera o temas íntimos: siempre los ve Dani
        if re.search(r"\b(precio|cuanto cobras|cuanto cuesta|colab\w*|patrocin\w*|whats\w*|telegram|onlyfans|fansly|"
                     r"pago|paypal|bizum|numero|telefono|direccion|quedar|quedamos|cita|novia|desnud\w*|nudes?|"
                     r"fotos? (tuyas?|privadas?)|sexo|sexy|edad|anos tienes|menor)\b", t):
            return False
        if not privado and re.search(r"\b(dm|privado|md|sigue(me)?|follow)\b", t):
            return False
        if clase == "pregunta" and not re.search(r"\b(ia|ai|bot|real|fake|falsa?|artificial|robot|generad\w*)\b", t) \
                and len(crudo) > 160:
            return False
        hoy = time.strftime("%Y-%m-%d")
        cuenta = self.e.get("auto_resp_dia") or {}
        if cuenta.get("dia") != hoy:
            cuenta = {"dia": hoy, "n": 0}
        if cuenta["n"] >= tope:
            return False
        cuenta["n"] += 1
        self.e["auto_resp_dia"] = cuenta
        return True

    def leer_comentarios(self) -> int:
        """Comentarios nuevos de YouTube, Instagram y Facebook, con una respuesta propuesta en su voz. Los sencillos
        (emojis, piropos, saludos) los contesta ella sola con tope diario; el resto se envía con un clic."""
        vistos = {c["id"] for c in self.e.get("comentarios", [])}
        todos = []
        if self.youtube and self.youtube.conectado:
            try:
                todos += self.youtube.comentarios()
            except Exception as ex:
                self.log(f"nexus: comentarios de YouTube: {ex!r}"[:200])
        for red, nombre in (("instagram", "instagram_comentarios"), ("facebook", "facebook_comentarios")):
            try:
                import nexus_publicar
                todos += getattr(nexus_publicar, nombre)()
            except Exception as ex:
                self.log(f"nexus: comentarios de {red}: {ex!r}"[:200])
        import datetime
        for red in ("instagram", "facebook"):              # mensajes privados (Messenger, si hay permiso)
            try:
                import nexus_publicar
                limite = (datetime.datetime.utcnow() - datetime.timedelta(hours=23)).strftime("%Y-%m-%dT%H:%M")
                todos += [m for m in nexus_publicar.mensajes_privados(red)
                          if m["texto"].strip() and m["creado"][:16] >= limite]   # Meta solo deja contestar en 24 h
            except Exception as ex:
                if red == "instagram" or "pages_messaging" not in str(ex):
                    self.log(f"nexus: privados de {red}: {ex!r}"[:200])
        nuevos = [c for c in todos if c["id"] not in vistos and not c.get("respuestas")]
        b = self.e["id"].get("biblia", {})
        import nexus_respuestas                          # 01/01/2027: respuestas con contexto, 3 versiones y jueza
        for c in nuevos:
            privado = c.get("tipo") == "privado"
            c["red"] = c.get("red", "youtube")
            try:
                r = nexus_respuestas.proponer(self, c)
            except Exception as ex:
                self.log(f"nexus: respuesta a {c.get('autor')}: {ex!r}"[:200])
                r = {"responder": False}
            c["propuesta"] = r.get("respuesta", "") if r.get("responder") else ""
            if r.get("candidatas"):
                c["candidatas"] = r["candidatas"]
            c["red"] = c.get("red", "youtube")
            self._diario("comentario", f"{c['autor']} en {c['red'].capitalize()}{' (privado)' if privado else ''}: "
                                       f"{c['texto'][:300]}")
            if c["propuesta"] and (c["red"] != "youtube" or (self.youtube and self.youtube.conectado)) \
                    and self._puede_responder_sola(c, str(r.get("clase", "")), 40 if privado else 60):
                try:
                    self._enviar_respuesta(c, c["propuesta"], sola=True)
                except Exception as ex:
                    self.log(f"nexus: respuesta automática: {ex!r}"[:200])
        if nuevos:
            self.e["comentarios"] = (self.e.get("comentarios", []) + nuevos)[-300:]
            self._guardar()
        return len(nuevos)

    def youtube_conectado(self) -> None:
        self._diario("ajuste", "YouTube del personaje conectado")
        threading.Thread(target=lambda: self.avisar(self.personalizar()), daemon=True).start()

    def personalizar(self) -> str:
        """Deja los perfiles al día: portadas, bios y, donde hay conexión oficial, lo cambia ella misma."""
        partes = [self.hacer_portadas()]
        bios = self.e["id"].get("bios")
        if self.youtube and self.youtube.conectado:
            try:
                b = self.e["id"].get("biblia", {})
                desc = (bios or {}).get("youtube") or b.get("resumen", "")
                pil = [p.get("tema", str(p)) if isinstance(p, dict) else str(p) for p in b.get("pilares", [])]
                hecho = self.youtube.personalizar(desc, pil + ["gaming", "anime", "gym", "tecnología", "shorts"],
                                                  NX / "portadas" / "youtube_2560x1440.jpg")
                partes.append("En YouTube he cambiado yo misma: " + ", ".join(hecho) + ".")
                self._diario("ajuste", "YouTube personalizado: " + ", ".join(hecho))
            except Exception as ex:
                partes.append(f"YouTube no me ha dejado cambiarlo ahora ({str(ex)[:120]}).")
        else:
            partes.append("Para que YouTube lo cambie yo sola, dime «nexus, conecta YouTube».")
        if not bios:
            partes.append("Las bios las escribo cuando apruebes la biblia (contesta «sí» a su pregunta).")
        partes.append("Foto, portada y bio del resto de redes: en la página de Asuka, con botón de descargar y copiar.")
        return " ".join(partes)

    def redes_conectadas(self) -> list[str]:
        try:
            from nexus_publicar import conectadas
            red = conectadas()
        except Exception:
            red = []
        if self.youtube and self.youtube.conectado:
            red.append("youtube")
        pausadas = set(self.e.get("redes_pausadas", ["x"]))      # X: no la sigue nadie (Dani, 14/11/2026)
        return [r for r in red if r not in pausadas]

    def _publicar(self, c: dict) -> None:
        """Publica un elemento de la cola por la API oficial de su red y lo apunta. Nunca dos veces lo mismo: el botón
        «Publicar ya» y la publicación automática pueden cruzarse mientras Instagram procesa un vídeo (≈1 min)."""
        with self._cerrojo_pub:
            if c.get("estado") == "publicado" or c.get("publicando"):
                raise RuntimeError("ya se está publicando o ya está publicado")
            if any(x is not c and x.get("estado") == "publicado" and x.get("red") == c["red"]
                   and x.get("archivo") == c.get("archivo")
                   and (x.get("tipo") == "historia") == (c.get("tipo") == "historia")   # un Reel puede ir también a historia
                   for x in self.e.get("cola", [])):
                c["estado"], c["motivo"] = "descartado", "repetida: ya salió en esa red"
                self._guardar()
                raise RuntimeError("ese mismo archivo ya está publicado en esa red")
            c["publicando"] = time.time()
        try:
            self._publicar_de_verdad(c)
            st = Path(c.get("archivo", "")).name.split(".")[0]
            if c.get("tipo") == "foto" and c.get("estado") == "publicado":
                self.e["fotos_feed_publicadas"] = (self.e.get("fotos_feed_publicadas", []) + [st])[-600:]
            if c.get("tipo") == "historia" and c.get("estado") == "publicado":
                self.e["historias_publicadas"] = (self.e.get("historias_publicadas", []) + [st])[-600:]
            if c.get("estado") == "publicado" and c.get("url"):
                c.pop("error", None)                    # 01/01: salió al reintentar; que no quede como fallo
        finally:
            c.pop("publicando", None)
            self._guardar()

    # ---------------------------------------------------------------- redes enlazadas entre sí (Dani, 14/11/2026)
    def enlaces(self) -> dict:
        """Dónde está Asuka en cada red activa, para que quien la ve en una pueda pasar a las demás."""
        cu = self.e.get("cuentas") or {}
        u = lambda r: (cu.get(r) or {}).get("usuario")
        out = {}
        if u("instagram"):
            out["instagram"] = f"https://www.instagram.com/{u('instagram')}/"
        if u("tiktok"):
            out["tiktok"] = f"https://www.tiktok.com/@{u('tiktok')}"
        try:
            yt = (self.youtube.cfg.get("canal") or {}).get("url") if self.youtube else None
        except Exception:
            yt = None
        if yt:
            out["youtube"] = yt
        if u("facebook"):
            out["facebook"] = f"https://www.facebook.com/{u('facebook')}"
        if u("pinterest"):
            out["pinterest"] = f"https://www.pinterest.com/{u('pinterest')}/"
        pausadas = set(self.e.get("redes_pausadas", ["x"]))
        return {k: v for k, v in out.items() if k not in pausadas}

    def web_url(self) -> str:
        """01/01/2027: la web de Asuka (GitHub Pages), para enlazarla desde todas sus redes."""
        u = (self.e.get("web") or {}).get("usuario")
        return f"https://{u}.github.io" if u else ""

    def _con_enlaces(self, red: str, texto: str, tipo: str = "foto") -> str:
        """El texto con el paso a sus otras redes: enlaces donde se pueden pulsar (YouTube y Facebook) y su usuario
        donde no (Instagram, antes de los hashtags). Sin duplicar si ya están."""
        L = self.enlaces()
        web = self.web_url()
        # 01/01/2027, Dani: «agrega a todas las redes acceso a la web»
        if web and "github.io" not in texto:
            if red in ("youtube", "facebook"):              # ahí el enlace se puede pulsar
                texto = texto.rstrip() + f"\n\n🌐 Mi web (música gratis y videoclips): {web}"
            elif red == "instagram":                        # no se puede pulsar: 1 de cada 3, al enlace del perfil
                n = self.e.get("web_ig_n", 0) + 1
                self.e["web_ig_n"] = n
                if n % 3 == 0:
                    linea = "🎧 Mis canciones gratis y mis videoclips, en mi web (enlace en el perfil)"
                    m = re.search(r"(\s#\w[^\n]*)$", texto)
                    texto = (texto[:m.start()].rstrip() + "\n\n" + linea + "\n" + m.group(1).strip()) if m else \
                        (texto.rstrip() + "\n\n" + linea)
        icono = {"instagram": "📸 Instagram", "tiktok": "🎵 TikTok", "youtube": "▶️ YouTube", "facebook": "📘 Facebook",
                 "pinterest": "📌 Pinterest"}
        if red == "youtube" and "instagram.com" not in texto:
            pie = "\n".join(f"{icono[k]}: {v}" for k, v in L.items() if k != "youtube")
            return (texto.rstrip() + "\n\n" + pie).strip()[:4900] if pie else texto
        if red == "facebook" and "instagram.com" not in texto and L.get("instagram"):
            otros = [f"{icono[k]}: {L[k]}" for k in ("instagram", "tiktok") if L.get(k)]
            return texto.rstrip() + "\n\n" + " · ".join(otros)
        if red == "instagram" and tipo == "video" and "@" not in texto:
            u = ((self.e.get("cuentas") or {}).get("tiktok") or {}).get("usuario")
            if u:
                linea = f"🎵 Más vídeos en TikTok y YouTube: @{u}"
                m = re.search(r"(\s#\w[^\n]*)$", texto)
                return (texto[:m.start()].rstrip() + "\n\n" + linea + "\n" + m.group(1).strip()) if m else \
                       (texto.rstrip() + "\n\n" + linea)
        return texto

    def _enlaces_rutina(self) -> None:
        """Una vez por semana: la web de la página de Facebook apunta a su Instagram y la descripción del canal de
        YouTube lleva todas sus redes. (La bio de Instagram y TikTok no tienen API: eso lo pone Dani una vez.)"""
        if time.time() - self.e.get("enlaces_t", 0) < 7 * 86400 or self.ocupado:
            return
        self.e["enlaces_t"] = time.time()
        self._guardar()
        L, hecho = self.enlaces(), []
        try:
            from nexus_publicar import poner_web_pagina
            destino = self.web_url() or L.get("instagram")   # 01/01/2027: la web de Asuka, si ya existe
            if destino and not self.e.get("sin_permiso_web_fb"):
                r = poner_web_pagina(destino)
                hecho.append(f"web de Facebook: {r}")
                if "pages_manage_metadata" in str(r):       # 21/12: sin ese permiso no lo vuelve a intentar cada semana
                    self.e["sin_permiso_web_fb"] = True
        except Exception as ex:
            hecho.append(f"web de Facebook: {ex!r}"[:120])
            if "pages_manage_metadata" in str(ex):
                self.e["sin_permiso_web_fb"] = True
        try:
            if self.youtube and self.youtube.conectado:
                txt = ((f"🌐 Mi web (música gratis y videoclips): {self.web_url()}\n" if self.web_url() else "")
                       + "Mis redes:\n" + "\n".join(f"{k.capitalize()}: {v}" for k, v in L.items() if k != "youtube"))
                hecho.append("descripción de YouTube: " + ("puesta" if self.youtube.poner_enlaces(txt) else "ya estaba"))
        except Exception as ex:
            hecho.append(f"YouTube: {ex!r}"[:120])
        self.log("nexus: enlaces entre redes: " + "; ".join(hecho))

    def _publicar_de_verdad(self, c: dict) -> None:
        ruta = NX / c["archivo"]
        try:                                                # 01/01/2027: cada pin de Pinterest lleva a su web
            import nexus_buffer
            nexus_buffer.ENLACE_PIN = self.web_url()
        except Exception:
            pass
        c["texto"] = self._con_enlaces(c["red"], c.get("texto", ""), c.get("tipo", "foto"))
        if c["red"] == "youtube":
            r = self.youtube.subir(ruta, c.get("titulo", "")[:100], c["texto"],
                                   [h.lstrip("#") for h in re.findall(r"#\w+", c["texto"])])
            if r.get("privacidad") and r["privacidad"] != "public":   # hasta que YouTube apruebe la auditoría
                self.avisar(f"Asuka: vídeo subido a YouTube, pero YouTube lo ha dejado {r['privacidad']} (falta su "
                            f"auditoría). Ábrelo en YouTube Studio y ponlo en Público: {r.get('url', '')}")
        else:
            from nexus_publicar import publicar
            r = publicar(c["red"], c.get("tipo", "foto"), ruta, c["texto"], c.get("titulo", ""),
                         extra=[NX / x for x in c.get("extra", [])], prueba=bool(c.get("prueba")),
                         audio=c.get("audio", ""))
        c.update(estado="publicado", url=r.get("url", ""), publicado_t=time.strftime("%Y-%m-%d %H:%M"))
        if c["red"] == "tiktok":
            c["tiktok_modo"] = r.get("modo", "")
            if r.get("modo") == "borrador":                 # Dani termina en la app: 2 toques, sale público
                self.avisar("Asuka: vídeo en la bandeja de TikTok (borrador). Toca la notificación de TikTok, pega "
                            "este texto, marca «Contenido generado por IA» y publica:\n\n" + c["texto"][:2200])
            elif r.get("privacidad") and r["privacidad"] != "PUBLIC_TO_EVERYONE":
                self.avisar("Asuka: vídeo subido a TikTok, pero TikTok lo deja en «Solo yo» hasta que audite tu app. "
                            "Ábrelo en TikTok y ponlo en «Todos».")
        if c.get("tipo") == "video" and "video" in c:
            self.e["videos"][c["video"]].setdefault("publicado", {})[c["red"]] = c["url"] or "sí"
        self._guardar()
        if c["red"] == "instagram" and c.get("tipo") in ("foto", "video", "carrusel") and not c.get("prueba"):
            self._a_threads(c, ruta)
            if time.strftime("%H:%M") < "23:40":
                self._historia_eco(c)
        self._diario("publicado", f"Publicado en {REDES[c['red']]['nombre']}: {c['texto'][:120]}",
                     ruta=str(ruta), url=c.get("url", ""))

    def _a_threads(self, c: dict, ruta: Path) -> None:
        """13/12/2026: lo que sale en Instagram sale también en Threads (por Buffer), con el mismo texto."""
        if "threads" in set(self.e.get("redes_pausadas", ["x"])):
            return
        try:
            from nexus_publicar import por_buffer
            if not por_buffer("threads"):
                return
            import nexus_buffer
            texto = c.get("texto", "").replace("(enlace en el perfil)", "").rstrip()
            web = self.web_url()
            n = self.e.get("web_threads_n", 0) + 1           # 01/01/2027: en Threads el enlace sí se pulsa (1 de cada 2)
            self.e["web_threads_n"] = n
            if web and n % 2 == 0 and "github.io" not in texto:
                texto = texto[:430].rstrip() + f"\n\n🌐 {web}"
            r = nexus_buffer.publicar("threads", c.get("tipo", "foto"), ruta, texto, c.get("titulo", ""),
                                      [NX / x for x in c.get("extra", [])] if c.get("tipo") == "carrusel" else None)
            c["threads"] = r.get("id", "sí")
            self._guardar()
            self.log(f"nexus: también en Threads ({Path(ruta).name})")
        except Exception as ex:
            self.log(f"nexus: Threads: {ex}"[:200])

    # ---------------------------------------------------------------- aprobación por Telegram (Aprobar / Corregir)
    @staticmethod
    def _clave_lote(c: dict) -> str:
        """Lo que se publica junto: la misma foto (ref123.instagram.jpg, ref123.x.jpg…) o el mismo vídeo, el mismo día."""
        a = Path(c.get("archivo", "")).name
        return f"{c.get('dia')}|{c.get('tipo')}|{a.split('.')[0] if c.get('tipo') in ('foto', 'historia') else a}"

    def _aprobado(self, c: dict) -> bool:
        """Con la aprobación activa: aprobado por Dani, o sin respuesta durante las horas de espera (2 por defecto)."""
        if not self.e.get("aprobacion", True):
            return True
        a = c.get("aprob") or {}
        if a.get("estado") == "aprobado":
            return True
        if a.get("estado") == "esperando":
            return time.time() - a.get("t", 0) >= float(self.e.get("aprobacion_horas", 2)) * 3600
        return False                                        # sin pedir todavía, o Dani lo está corrigiendo

    def _items_lote(self, lote: str) -> list[dict]:
        return [c for c in self.e.get("cola", []) if (c.get("aprob") or {}).get("lote") == lote
                and c.get("estado") == "pendiente"]

    def _enviar_vista_previa(self, lote: str, items: list[dict]) -> bool:
        tg = getattr(self, "tg", None)
        if not (tg and tg.activo and items):
            return False
        c0 = next((c for c in items if c["red"] == "instagram"), items[0])
        ruta = NX / c0.get("archivo", "")
        if not ruta.exists():
            return False
        horas = float(self.e.get("aprobacion_horas", 2))
        hora = min(c.get("hora") or "00:00" for c in items)
        cuando = "hoy" if c0.get("dia") == time.strftime("%Y-%m-%d") else c0.get("dia", "")
        redes = ", ".join(REDES.get(c["red"], {}).get("nombre", c["red"]) for c in items)
        pie = (f"🗳 Asuka quiere publicar {'este vídeo' if c0.get('tipo') == 'video' else 'esta foto'} {cuando} a "
               f"las {hora} en {redes}.\n\n{c0.get('texto', '')[:600]}\n\nSi no me dices nada, sale sola a su hora "
               f"pasadas {horas:g} h.")
        botones = [("✅ Aprobar", f"nx:ok:{lote}"), ("✏️ Corregir", f"nx:fix:{lote}")]
        try:
            if c0.get("tipo") == "video" or ruta.suffix.lower() in (".mp4", ".mov"):
                if ruta.stat().st_size < 49_000_000 and tg.enviar_video(str(ruta), pie, botones):
                    return True
                tg.enviar(pie + "\n(El vídeo pesa demasiado para Telegram: míralo en su página.)")
                return False
            tg.enviar_foto(str(ruta), pie, botones)
            return True
        except Exception as ex:
            self.log(f"nexus: vista previa: {ex!r}"[:200])
            return False

    @staticmethod
    def _limpiar_texto(c: dict) -> None:
        """Quita lo que el texto promete y el contenido no enseña: sus perritas («mis peques») solo salen con fotos
        reales de ellas (los narrados), y fuera hashtags de rebajas o eventos que se cuelan de las tendencias."""
        perros = re.compile(r"(?i)\b(peques?|perrit\w*|perr[oa]s?|mascotas?|cachorr\w*|lomitos?|jazm[ií]n|leia)\b")
        if c.get("origen") != "narrado":
            for campo in ("texto", "titulo"):
                t = c.get(campo) or ""
                if not perros.search(t):
                    continue
                if campo == "texto":                        # fuera las frases que las nombran
                    t = " ".join(x for x in re.split(r"(?<=[.!?…])\s+|\n", t) if not perros.search(x))
                else:                                       # título: se corta donde empiezan a nombrarlas
                    m = re.search(r"(?i)\s*(,|\by\b|\bcon\b|\bjunto a\b)?\s*(mis|sus|los|las)?\s*" + perros.pattern[4:], t)
                    t = t[:m.start()].strip(" ,-|") if m and m.start() > 6 else perros.sub("", t)
                c[campo] = re.sub(r"\s{2,}", " ", t).strip(" ,") or c.get(campo, "")
        c["texto"] = re.sub(r"(?i)#\w*(sale|friday|fest|giveaway|sorteo|promo|descuento|rebaja)\w*", "",
                            c.get("texto") or "").strip()
        # 27/11/2026: salió en YouTube «🙃 ```» de descripción (la IA devolvió un bloque de código vacío).
        for campo in ("texto", "titulo"):
            t = c.get(campo) or ""
            t = re.sub(r"```\w*", "", t)
            t = re.sub(r"(?m)^\s*(json|JSON)\s*$", "", t)
            t = re.sub(r"[ \t]{2,}", " ", t).strip()
            c[campo] = t
        cuerpo = re.sub(r"#\w+|https?://\S+|@\w+|[^\w\s]", " ", (c.get("texto") or "").split("\n\n📸")[0])
        if len(cuerpo.split()) < 3 and len((c.get("titulo") or "").split()) >= 3:
            c["texto"] = (c["titulo"] + "\n" + (c.get("texto") or "")).strip()

    def pedir_aprobaciones(self) -> None:
        """Cada publicación nueva de la cola (redes con conexión) va a Telegram con «Aprobar» y «Corregir»."""
        if not self.e.get("aprobacion", True):
            return
        import hashlib
        redes = set(self.redes_conectadas())
        grupos: dict[str, list[dict]] = {}
        for c in self.e.get("cola", []):
            if c.get("estado") == "pendiente" and c.get("red") in redes and not c.get("aprob") \
                    and c.get("dia", "") >= time.strftime("%Y-%m-%d"):
                grupos.setdefault(self._clave_lote(c), []).append(c)
        if not grupos:
            return
        for clave, items in grupos.items():
            lote = hashlib.md5(clave.encode()).hexdigest()[:8]
            for c in items:
                self._limpiar_texto(c)
                c["aprob"] = {"lote": lote, "estado": "esperando", "t": time.time()}
            self._enviar_vista_previa(lote, items)
        self._guardar()

    def boton(self, dato: str) -> str:
        """Telegram: «nx:ok:<lote>» o «nx:fix:<lote>»."""
        partes = dato.split(":")
        if len(partes) != 3 or partes[0] != "nx":
            return ""
        _, accion, lote = partes
        items = self._items_lote(lote)
        if not items:
            return "Esa publicación ya no está pendiente (publicada, descartada o caducada)."
        if accion == "ok":
            for c in items:
                c["aprob"]["estado"] = "aprobado"
            self._guardar()
            self._diario("ajuste", f"Dani aprueba la publicación {lote}")
            return f"✅ Aprobado: sale a las {min(c.get('hora') or '00:00' for c in items)}."
        if accion == "fix":
            for c in items:
                c["aprob"].update(estado="corrigiendo", t=time.time())
            self._guardar()
            return f"corregir:{lote}"
        return ""

    def corregir_lote(self, lote: str, texto: str) -> str:
        """La corrección de Dani: descartar, cambiar el texto (de todas las redes) o retocar la foto. Después vuelve
        a pedir aprobación con la versión nueva."""
        items = self._items_lote(lote)
        if not items:
            return "Esa publicación ya no está pendiente."
        t = normalizar(texto)
        if re.search(r"\b(no (la |lo )?publiques|descarta\w*|borra\w*|cancela\w*|no (me )?gusta nada|olvida\w*)\b", t):
            for c in items:
                c.update(estado="descartado", motivo="descartado por Dani en Telegram")
            self._guardar()
            self._diario("ajuste", f"Dani descarta la publicación {lote}: {texto[:120]}")
            return "🗑 Descartada; no se publica."
        es_foto = items[0].get("tipo") in ("foto", "historia")
        d = self._ia("Decides qué corregir de una publicación. Devuelve SOLO JSON.",
                     f"Corrección de Dani: «{texto}». ¿Pide cambiar la IMAGEN (algo que se ve: ropa, objetos, fondo, "
                     "cara, luz) o el TEXTO (pie, hashtags, tono, longitud)? Puede ser ambas. JSON: {\"imagen\": "
                     "true/false, \"texto\": true/false}", max_tokens=80) or {}
        cambios = []
        if d.get("imagen") and es_foto:
            base = REF / (Path(items[0]["archivo"]).name.split(".")[0] + ".jpg")
            if not base.exists():
                return "No encuentro la foto original para retocarla; dime si cambio solo el texto o la descarto."
            self._ultimo_retoque, self._retoque_callado = None, True
            try:
                r = self.retocar(base, items[0].get("texto", "")[:200], texto)
            finally:
                self._retoque_callado = False
            if not self._ultimo_retoque:
                for c in items:
                    c["aprob"].update(estado="corrigiendo", t=time.time())
                self._guardar()
                return "No he podido retocarla: " + r + " Pulsa otra vez «Corregir» o dime «no la publiques»."
            nueva = REF / self._ultimo_retoque
            for c in items:
                c["archivo"] = str(self.foto_para_red(nueva, c["red"]).relative_to(NX))
            self.e["fotos_usadas"] = (self.e.get("fotos_usadas", []) + [nueva.name])[-200:]
            cambios.append("la foto")
        elif d.get("imagen") and not d.get("texto"):
            for c in items:
                c["aprob"].update(estado="corrigiendo", t=time.time())
            self._guardar()
            return ("Los vídeos ya montados no los puedo retocar por dentro. Pulsa otra vez «Corregir» y dime si cambio "
                    "el texto o si lo descarto («no lo publiques»).")
        if d.get("texto") or not d.get("imagen"):
            tono = self.e["id"].get("biblia", {}).get("tono", "")
            lim = {"x": 270, "instagram": 2000, "facebook": 2000, "pinterest": 450, "tiktok": 2000, "youtube": 4500}
            for c in items:
                r = self._ia("Corriges textos de redes sociales de una creadora. Devuelve SOLO JSON.",
                             f"Red: {c['red']}. Texto actual: «{c.get('texto', '')}». Corrección de Dani: «{texto}». "
                             f"Aplica solo lo que pide, en su tono ({tono}), adaptado a {c['red']} (encabezado y "
                             f"hashtags propios de esa red). Máximo {lim.get(c['red'], 2000)} caracteres. "
                             "JSON: {\"texto\": \"…\"}", max_tokens=700) or {}
                if r.get("texto"):
                    c["texto"] = r["texto"][:lim.get(c["red"], 2000)]
            cambios.append("el texto")
        for c in items:
            c["aprob"] = {"lote": lote, "estado": "esperando", "t": time.time()}
        self._guardar()
        self._diario("ajuste", f"Dani corrige la publicación {lote}: {texto[:120]}")
        self._enviar_vista_previa(lote, items)
        return f"Cambiado {' y '.join(cambios)}. Te mando la versión nueva para aprobar."

    def publicar_pendientes(self) -> list[str]:
        """Lo de hoy cuya hora ya ha llegado, en las redes conectadas (si la publicación automática está activa)."""
        if not self.e.get("auto_publicar", True):
            return []
        hechas, ahora = [], time.strftime("%H:%M")
        redes = self.redes_conectadas()
        import datetime as _dt                           # lo de subir a mano que lleva 3 días sin hacerse, caduca
        limite = (_dt.date.today() - _dt.timedelta(days=2)).isoformat()
        for c in self.e.get("cola", []):
            if c.get("estado") == "pendiente" and c.get("red") not in redes and c.get("dia", "9999") < limite:
                c["estado"], c["motivo"] = "descartado", "caducado (no se subió a mano)"
            # 21/12: lo automático cuyo día ya pasó sin salir (fallos repetidos, aprobado tarde) se quedaba en el panel
            # para siempre como «por publicar»; ahora caduca y queda en el diario con su motivo
            elif (c.get("estado") == "pendiente" and c.get("red") in redes and not c.get("publicando")
                  and c.get("dia", "9999") < _dt.date.today().isoformat()):
                c["estado"] = "descartado"
                c["motivo"] = "caducado: " + (f"falló ({c['error'][:80]})" if c.get("error") else "su día pasó sin salir")
                self.log(f"nexus: caduca {c['red']} {c.get('tipo')} del {c.get('dia')}: {c['motivo']}")
        for c in self.e.get("cola", []):
            if c.get("publicando") and time.time() - c["publicando"] > 900:
                c.pop("publicando", None)
            if (c.get("estado") == "pendiente" and c["red"] in redes and c.get("dia") == time.strftime("%Y-%m-%d")
                    and not c.get("publicando") and self._aprobado(c) and (self._limpiar_texto(c) or True)
                    and (c.get("hora") or "00:00") <= ahora
                    and (not c.get("error_t") or (c.get("intentos", 1) < 4 and time.time() - c["error_t"] > 3600))):
                try:
                    self._publicar(c)
                    hechas.append(f"{REDES[c['red']]['nombre']}: {c.get('url', '')}")
                except Exception as ex:                     # (se reintenta cada hora, hasta 4 veces: p. ej. sin internet)
                    c["error"], c["error_t"] = str(ex)[:200], time.time()
                    if c["red"] == "tiktok" and "photo posts" in str(ex):   # 21/12: fallo de TikTok, no nuestro
                        self.e["tiktok_fotos_pausa"] = time.time()
                    c["intentos"] = c.get("intentos", 0) + 1
                    self._guardar()
                    self.log(f"nexus: no se ha podido publicar en {c['red']}: {ex}")
        return hechas

    # ---------------------------------------------------------------- ritmo diario: 2 fotos + 1 vídeo
    def _ritmo(self) -> bool:
        return bool(self.e.get("ritmo_diario", True))

    def importar_referencias(self, carpeta: Path) -> str:
        """Fotos suyas nuevas que manda la persona (ya recortadas): a referencias, descritas por la visión, marcadas
        como base preferida para las fotos y vídeos nuevos. Las repetidas (mismo contenido) se saltan."""
        from nexus_telegram import foto_dataurl
        from PIL import Image
        import hashlib
        ind = self._indice(REF)
        huellas = {r.get("huella") for r in ind if r.get("huella")}
        numeros = [int(re.sub(r"\D", "", r["archivo"]) or 0) for r in ind]
        n = max(numeros + [0])
        nuevas = 0
        for f in sorted(Path(carpeta).glob("*.jp*g")):
            with Image.open(f) as im:
                im = im.convert("RGB")
                h = hashlib.md5(im.resize((16, 16)).convert("L").tobytes()).hexdigest()
                if h in huellas:
                    continue
                n += 1
                nombre = f"ref{n:03d}.jpg"
                if max(im.size) > 1600:
                    im.thumbnail((1600, 1600))
                im.save(REF / nombre, quality=94)
            d = {}
            try:
                r = self.cerebro.ver(foto_dataurl(REF / nombre), "Clasificas fotos de una creadora. Devuelve SOLO JSON.",
                                     "JSON: {\"escena\": \"3-5 palabras EN INGLÉS de lugar y momento (ej. 'cafe "
                                     "breakfast morning', 'gym mirror selfie', 'gaming setup night')\", \"franja\": "
                                     "\"mañana\" o \"tarde\" (cuándo pega publicarla), \"peinado_en\": \"su peinado en "
                                     "inglés\", \"cosplay\": true/false}", max_tokens=160)
                d = json.loads(re.search(r"\{.*\}", r or "", re.S).group(0))
            except Exception:
                pass
            ind.append({"archivo": nombre, "escena": str(d.get("escena") or "selfie portrait"), "apta": "publica",
                        "origen": "suya (referencia)", "base": True, "huella": h, "franja": d.get("franja", ""),
                        "peinado": d.get("peinado_en", ""), "cosplay": bool(d.get("cosplay"))})
            huellas.add(h)
            nuevas += 1
            self._guardar_indice(REF, ind)
        if nuevas:
            self._diario("material", f"{nuevas} fotos suyas nuevas de referencia para crear las fotos y vídeos")
        return f"He añadido {nuevas} fotos de referencia de Asuka; las nuevas fotos y vídeos saldrán de ellas."

    def sincronizar_referencias(self) -> str:
        """La carpeta de referencias manda (Dani la ordena a mano: ~/jarvis/nexus/referencias, también accesible como
        ~/nexus/referencia): las fotos que añade se describen y pasan a ser base para fotos y vídeos nuevos; las que
        borra salen del índice. Las repetidas (mismo contenido) se saltan."""
        from nexus_telegram import foto_dataurl
        from PIL import Image
        import hashlib
        ind = self._indice(REF)
        antes = len(ind)
        ind = [r for r in ind if (REF / r["archivo"]).exists()]
        quitadas = antes - len(ind)
        conocidas = {r["archivo"] for r in ind}
        huellas = {r.get("huella") for r in ind if r.get("huella")}
        nuevas = repetidas = 0

        def describir(f: Path) -> dict:
            try:
                r = self.cerebro.ver(foto_dataurl(f), "Clasificas fotos de una creadora. Devuelve SOLO JSON.",
                                     "JSON: {\"escena\": \"3-5 palabras EN INGLÉS de lugar, ropa y momento\", \"franja\": "
                                     "\"mañana\" o \"tarde\", \"peinado_en\": \"su peinado en inglés\", \"cosplay\": "
                                     "true/false, \"ella\": true si sale la chica pelirroja con gafas}", max_tokens=160)
                return json.loads(re.search(r"\{.*\}", r or "", re.S).group(0))
            except Exception:
                return {}
        for r in [x for x in ind if x.get("sin_describir")][:15]:   # las que la visión no pudo (cupo): poco a poco
            d = describir(REF / r["archivo"])
            if d:
                r.update({"escena": str(d.get("escena") or r["escena"]), "franja": d.get("franja", ""),
                          "peinado": d.get("peinado_en", ""), "cosplay": bool(d.get("cosplay")),
                          "base": d.get("ella", True) is not False, "sin_describir": False})
                quitadas += 0
                self._guardar_indice(REF, ind)
        for f in sorted(p for p in REF.iterdir() if p.suffix.lower() in (".jpg", ".jpeg", ".png", ".webp")):
            if f.name in conocidas:
                continue
            try:
                with Image.open(f) as im:
                    h = hashlib.md5(im.convert("RGB").resize((16, 16)).convert("L").tobytes()).hexdigest()
            except Exception:
                continue
            if h in huellas:
                repetidas += 1
                continue
            d = describir(f)
            try:
                with Image.open(f) as im2:
                    pequena = min(im2.size) < 700          # recortes de collage: valen de ejemplo, no de base
            except Exception:
                pequena = False
            if pequena:
                d["ella"] = False
            ind.append({"archivo": f.name, "escena": str(d.get("escena") or "selfie portrait"), "apta": "publica",
                        "origen": "referencia de Dani (carpeta)", "base": d.get("ella", True) is not False,
                        "huella": h, "franja": d.get("franja", ""), "peinado": d.get("peinado_en", ""),
                        "cosplay": bool(d.get("cosplay")), "nueva": time.strftime("%Y-%m-%d"),
                        "sin_describir": not d})
            huellas.add(h)
            nuevas += 1
            if nuevas % 10 == 0:
                self._guardar_indice(REF, ind)
        if nuevas or quitadas:
            self._guardar_indice(REF, ind)
            self._diario("material", f"Referencias de Asuka: {nuevas} nuevas, {quitadas} quitadas, {repetidas} repetidas")
        self.e["referencias_t"] = time.time()
        self._guardar()
        try:                                            # control de realismo, poco a poco (cupo de visión)
            self.revisar_fotos_hechas(maximo=6, avisar=True)
        except Exception as ex:
            self.log(f"nexus: control de realismo: {ex!r}"[:200])
        bases = sum(1 for r in ind if r.get("base"))
        return (f"Referencias de Asuka al día: {len(ind)} fotos ({bases} de base para crear), {nuevas} nuevas, "
                f"{quitadas} quitadas" + (f" y {repetidas} repetidas que no uso" if repetidas else "") + ".")

    # ---------------------------------------------------------------- fotos en Kaggle (Krea 2 Identity, gratis)
    # ---------------------------------------------------------------- época del año y tiempo de hoy en Sevilla
    @staticmethod
    def _pascua(anio: int):
        import datetime
        a, b, c = anio % 19, anio // 100, anio % 100
        d, e = b // 4, b % 4
        g = (8 * b + 13) // 25
        h = (19 * a + b - d - g + 15) % 30
        i, k = c // 4, c % 4
        l_ = (32 + 2 * e + 2 * i - h - k) % 7
        m = (a + 11 * h + 19 * l_) // 433
        mes = (h + l_ - 7 * m + 90) // 25
        return datetime.date(anio, mes, (h + l_ - 7 * m + 33 * mes + 19) % 32)

    def dia_sensual(self) -> bool:
        """24/12/2026: el día de la semana de las fotos sensuales (sábado por defecto), salvo días grandes de fiesta."""
        if not self.e.get("sensual_activo", True):
            return False
        if time.localtime().tm_wday != int(self.e.get("dia_sensual", 5)):
            return False
        f = self.fiesta()
        return not (f and f["grande"])

    def _sin_desnudo(self, ruta: Path) -> str:
        """Control extra de las fotos sensuales: «» si vale; el motivo si se ve desnudo o no se ha podido revisar."""
        try:
            from nexus_telegram import foto_dataurl
            ver = getattr(self.cerebro, "ver_rotando", None) or self.cerebro.ver
            r = ver(foto_dataurl(ruta), "Revisas fotos para Instagram. Devuelve SOLO JSON.",
                    "¿Se ven pezones, genitales, pecho desnudo, nalgas desnudas o tela transparente sobre esas zonas? "
                    "¿Parece menor de edad? JSON: {\"desnudo\": true/false, \"menor\": true/false}", max_tokens=80)
            m = re.search(r"\{.*\}", str(r), re.S)
            d = json.loads(m.group(0)) if m else {}
        except Exception as ex:
            return f"sin revisar ({str(ex)[:60]})"
        if not d or "desnudo" not in d:
            return "sin revisar"
        if d.get("desnudo") or d.get("menor"):
            return "desnudo o transparente en zona íntima" if d.get("desnudo") else "aspecto de menor"
        return ""

    def _foto_sensual_hoy(self) -> dict | None:
        hoy = time.strftime("%Y-%m-%d")
        usadas = set(self.e.get("fotos_usadas", []))
        for x in self._indice(SENSUAL):
            if (x.get("nueva") == hoy and x.get("apta") == "publica" and (SENSUAL / x["archivo"]).exists()
                    and f"../sensual/{x['archivo']}" not in usadas):
                return dict(x, archivo=f"../sensual/{x['archivo']}", sensual=True)
        return None

    def fiesta(self, dia=None) -> dict | None:
        """24/12/2026: la fiesta o temporada festiva de ese día (fiestas.py), con el cumpleaños de Asuka si está puesto."""
        try:
            nac = self.e["id"].get("nacimiento", "")
            edad = ((dia or __import__("datetime").date.today()).year - int(nac[:4])) if nac[:4].isdigit() else 0
            return _fiestas.fiesta(dia, cumple=self.e["id"].get("cumple", ""), edad=edad)
        except Exception as ex:
            self.log(f"nexus: calendario de fiestas: {ex!r}")
            return None

    def temporada(self, dia=None) -> dict:
        """La época de siempre (_temporada_base) más la fiesta del día: en el día grande, TODO lo de hoy va de ella."""
        res = dict(self._temporada_base(dia))
        f = self.fiesta(dia)
        if not f:
            return res
        res["fiesta"] = f
        if f["grande"]:
            res["es"] += (f" HOY ES {f['nombre'].upper()}: todo lo que suba hoy (fotos, historias, vídeos y textos) va de "
                          f"eso. En el texto, {f['deseo']}. Ambiente: {f['escena_es']}."
                          + (" Con respeto, sin bromas ni imágenes religiosas." if f["respeto"] else ""))
            res["en"] += (f" Today is {f['nombre']} in Seville, Spain: {f['escena_en']}.")
        else:
            res["es"] += f" Temporada de {f['nombre']}: {f['deseo']} ({f['escena_es']})."
            res["en"] += f" {f['escena_en']}."
        return res

    def _temporada_base(self, dia=None) -> dict:
        """Estación, fiestas y el tiempo previsto en Sevilla (Open-Meteo, gratis, sin clave) para ese día:
        {"clase": "lluvia"|"sol"|…, "es": texto para la IA en español, "en": lo mismo en inglés para los prompts}.
        Se guarda por día: se consulta una vez."""
        import datetime
        import urllib.request
        dia = dia or datetime.date.today()
        cache = self.e.setdefault("temporada", {})
        if dia.isoformat() in cache:
            return cache[dia.isoformat()]
        m, d = dia.month, dia.day
        estacion = ("invierno (abrigos, bufandas, días cortos, luz fría)", "winter: coats, scarves, short cold days") \
            if m in (12, 1, 2) else ("primavera (azahar, flores, luz suave)", "spring: orange blossom, flowers, soft light") \
            if m in (3, 4, 5) else ("verano (calor, terrazas, playa, ropa fresca)", "summer: heat, terraces, light clothes") \
            if m in (6, 7, 8) else ("otoño (hojas secas en el suelo de la calle, nunca dentro de casa; tonos tierra y mostaza, chaquetas)",
                                    "autumn: earthy and mustard tones, jackets; fallen leaves only on the ground outdoors, "
                                    "never indoors")
        pascua = self._pascua(dia.year)
        feria = pascua + datetime.timedelta(days=15)            # Feria de Abril: de domingo a sábado, 2 semanas tras Pascua
        fiestas = []
        if (m == 12 and d >= 1) or (m == 1 and d <= 6):
            fiestas.append(("Navidad: luces, árbol, adornos navideños, jerséis de punto, mantas; "
                            "si es 31, Nochevieja (uvas, brillo); 5-6 de enero, Reyes",
                            "Christmas season in Spain: Christmas lights, tree and decorations, cozy knit sweaters"))
        if (m == 10 and d >= 24) or (m == 11 and d == 1):
            fiestas.append(("Halloween / Todos los Santos: calabazas, ambiente otoñal y algo de terror suave",
                            "Halloween mood: pumpkins, autumn leaves, subtle spooky decor"))
        if m == 2 and 10 <= d <= 14:
            fiestas.append(("San Valentín: detalles rojos y rosas, plan romántico sin pareja a la vista",
                            "Valentine's Day touches: red and pink details"))
        if pascua - datetime.timedelta(days=50) <= dia <= pascua - datetime.timedelta(days=46):
            fiestas.append(("Carnaval: purpurina, máscara, ambiente de fiesta", "Carnival mood: glitter and masks"))
        if pascua - datetime.timedelta(days=7) <= dia <= pascua:
            fiestas.append(("Semana Santa en Sevilla: calles con pasos, azahar, incienso (con respeto)",
                            "Holy Week in Seville: orange blossom streets, respectful festive atmosphere"))
        if feria <= dia <= feria + datetime.timedelta(days=6):
            fiestas.append(("Feria de Abril de Sevilla: farolillos, casetas, traje de flamenca o ropa de feria",
                            "Seville April Fair: paper lanterns, casetas, flamenco dress"))
        if (m == 7) or (m == 8):
            fiestas.append(("pleno verano: calor, playa, piscina, ropa fresca", "midsummer: heat, beach, light clothes"))
        clase, tiempo_es, tiempo_en = "", "", ""
        try:
            url = ("https://api.open-meteo.com/v1/forecast?latitude=37.39&longitude=-5.98&timezone=Europe%2FMadrid"
                   "&daily=weathercode,temperature_2m_max,temperature_2m_min,precipitation_probability_max"
                   f"&start_date={dia.isoformat()}&end_date={dia.isoformat()}")
            with urllib.request.urlopen(urllib.request.Request(url, headers={"User-Agent": "Jarvis/1.0"}), timeout=20) as r:
                dd = json.load(r)["daily"]
            cod, tmax, tmin = dd["weathercode"][0], dd["temperature_2m_max"][0], dd["temperature_2m_min"][0]
            lluvia = dd.get("precipitation_probability_max", [0])[0] or 0
            if cod >= 95:
                clase, t_es, t_en = "tormenta", "tormenta", "stormy, heavy rain"
            elif cod in (71, 73, 75, 77, 85, 86):
                clase, t_es, t_en = "nieve", "nieve (rarísimo en Sevilla)", "snowy"
            elif cod >= 51 or lluvia >= 60:
                clase, t_es, t_en = "lluvia", "lluvia", ("rainy day: outdoors wet streets and an umbrella; indoors the rain "
                                                          "is seen through the window and there is NO umbrella")
            elif cod in (45, 48):
                clase, t_es, t_en = "niebla", "niebla", "foggy"
            elif cod == 3:
                clase, t_es, t_en = "nublado", "nublado", "overcast sky"
            else:
                clase, t_es, t_en = "sol", "sol" + (" y calor" if tmax >= 30 else ""), "sunny" + (", hot" if tmax >= 30 else "")
            ropa_es = ("ropa de mucho calor (tirantes, tela ligera)" if tmax >= 32 else "ropa ligera de verano" if tmax >= 26
                       else "entretiempo (vaqueros, camiseta, chaqueta fina)" if tmax >= 19
                       else "abrigo de invierno, bufanda, jersey de punto, botas" if tmax < 13 else "chaqueta o cazadora, jersey")
            ropa_en = ("very light summer clothes" if tmax >= 32 else "light summer clothes" if tmax >= 26
                       else "mid-season clothes, light jacket" if tmax >= 19
                       else "winter coat, scarf, knit sweater, boots" if tmax < 13 else "jacket, sweater")
            tiempo_es = (f"Tiempo previsto en Sevilla: {t_es}, {tmin:.0f}-{tmax:.0f} °C, {lluvia:.0f}% de lluvia. Ropa: "
                         f"{ropa_es}" + ("; si sale a la calle, con paraguas o chubasquero y suelo mojado; dentro de casa, la lluvia se ve por "
                                          "la ventana y NUNCA hay paraguas" if clase in
                                         ("lluvia", "tormenta") else ""))
            tiempo_en = f"Weather: {t_en}, {tmin:.0f}-{tmax:.0f} °C; outfit: {ropa_en}"
        except Exception as ex:
            self.log(f"nexus: tiempo de Sevilla no disponible ({str(ex)[:80]})")
        es = (f"Día {dia.strftime('%d/%m/%Y')}, {estacion[0]}. " + " ".join(f[0] + "." for f in fiestas) + " " + tiempo_es
              ).strip()
        en = (f"Season: {estacion[1]} in Seville, Spain. " + " ".join(f[1] + "." for f in fiestas) + " " + tiempo_en).strip()
        res = {"clase": clase, "es": es, "en": en}
        cache[dia.isoformat()] = res
        for k in sorted(cache)[:-10]:
            cache.pop(k, None)
        return res

    def _foto_kaggle_lista(self, franja: str) -> dict | None:
        """Una foto de esa franja hecha en Kaggle en los 2 últimos días y aún sin usar."""
        import datetime
        desde = (datetime.date.today() - datetime.timedelta(days=2)).isoformat()
        usadas = set(self.e.get("fotos_usadas", []))
        for r in reversed(self._indice(REF)):
            if (r.get("kaggle") and r.get("apta") == "publica" and r.get("franja") == franja and r.get("nueva", "") >= desde
                    and self._revisada(r)
                    and r["archivo"] not in usadas and (REF / r["archivo"]).exists()
                    and (not r.get("clima") or r["clima"] == self.temporada().get("clase"))):   # lluvia con lluvia
                return r
        return None

    def lanzar_fotos_kaggle(self, n: int = 10) -> str:
        """Lote nocturno: las 2 fotos de mañana (mañana y tarde) y el resto para la reserva, con Krea 2 Identity en
        Kaggle. Cada una con su propio prompt y una foto base distinta (de las grandes y buenas de referencias)."""
        import nexus_kaggle
        import nexus_kaggle_fotos
        if not nexus_kaggle.disponible():
            return "Sin llave de Kaggle."
        if self._lora_listo():
            return self._lanzar_fotos_lora(max(n, 18))   # 3/12: ~45 % no pasa el control de realismo
        fotos, _ = self._material()
        bases = [f for f in fotos if f.get("base") and not f.get("cosplay") and self._luz(f["ruta"]) >= 80]
        grandes = [f for f in bases if self._lado_menor(f["ruta"]) >= 700]   # recortes de collage: no valen de base
        bases = grandes or bases
        limpias = [f for f in bases if not re.search(r"(?i)coffee|cup|mug|drink|glass|phone|micro|mic\b|holding|guitar",
                                                    f.get("escena", "") + " " + f.get("momento", ""))]
        bases = limpias if len(limpias) >= 3 else bases        # mejor bases con las manos libres (Krea copia objetos)
        if not bases:
            return "No tengo fotos base buenas (grandes y con ella) en referencias."
        random.shuffle(bases)
        trabajos = []
        for i in range(n):
            franja = list(FRANJAS)[i % len(FRANJAS)]
            d = self._idea_franja(franja)
            if not d:
                continue
            ins = re.sub(r"(?i)^keep exactly the same woman:[^.]*\.\s*", "", d["instruccion_en"]).strip()
            prompt = ("Show the woman from the reference image with exactly the same face, the same deep red long curly "
                      "hair and the same thin metal glasses. Replace the background and every object from the "
                      "reference image completely (no cups or items from the original photo unless asked). " + ins
                      + ("" if "Exactly two arms" in ins else " " + COHERENCIA))
            base = bases[i % len(bases)]
            nombre = f"k{time.strftime('%m%d')}_{i}"
            trabajos.append({"nombre": nombre, "foto": base["ruta"], "prompt": prompt, "franja": franja,
                             "base": base["archivo"], "escena": d.get("escena", ""), "peinado": d.get("peinado", ""),
                             "momento": d.get("momento_es", ""), "clima": self.temporada().get("clase", "")})
            self.e.setdefault("franjas_hist", []).append({"escena": d.get("escena", ""), "peinado": d.get("peinado", ""),
                                                          "dia": time.strftime("%Y-%m-%d")})
        if not trabajos:
            return "La IA no ha escrito ninguna idea de foto (¿sin cupo de Groq?)."
        try:
            nexus_kaggle_fotos.lanzar(trabajos)
        except Exception as ex:
            self.log(f"nexus: fotos Kaggle: {ex!r}"[:300])
            return f"Kaggle no ha aceptado las fotos: {str(ex)[:160]}"
        self.e["fotos_kaggle"] = {"estado": "lanzado", "t": time.time(),
                                  "trabajos": [{k: v for k, v in t.items() if k != "foto"} for t in trabajos]}
        self._guardar()
        return f"{len(trabajos)} fotos de Asuka en marcha en Kaggle (Krea 2)."

    def _fotos_kaggle_recoger(self, st: str) -> str:
        import nexus_kaggle_fotos
        fk = self.e.get("fotos_kaggle") or {}
        self.anotar_kaggle("fotos", fk.get("t", time.time()))
        try:
            if fk.get("motor") == "lora":
                import nexus_lora
                fotos, inf = nexus_lora.recoger_fotos()
            else:
                fotos, inf = nexus_kaggle_fotos.recoger()
        except Exception as ex:
            fotos, inf = [], {"error": str(ex)}
        por_nombre = {t["nombre"]: t for t in fk.get("trabajos", [])}
        ind = self._indice(REF)
        buenas = malas = pulidas = 0
        # 29/11/2026: de cada foto puede venir la original y la «pulida» (pasada de piel real con Z-Image Turbo). Se
        # prueba primero la pulida; si no pasa el control (cara, objetos, realismo), la original.
        grupos: dict[str, list[Path]] = {}
        for f in fotos:
            grupos.setdefault(f.stem, []).append(f)
        for stem, fs in grupos.items():
            t = por_nombre.get(stem)
            if not t:
                continue
            fs.sort(key=lambda x: 0 if x.parent.name == "pulidas" else 1)
            from PIL import Image
            motivo, nombre = "sin foto", ""
            for f in fs:
                numeros = [int(m.group(1)) for x in REF.glob("ref*.jpg") if (m := re.match(r"ref(\d+)$", x.stem))]
                nombre = f"ref{max(numeros + [0]) + 1:03d}.jpg"
                with Image.open(f) as im:
                    im.convert("RGB").save(REF / nombre, quality=95)
                motivo = (self._foto_mala(REF / t["base"], REF / nombre, t.get("momento") or t.get("escena", ""))
                          if (REF / t["base"]).exists() else (self._foto_incoherente(REF / nombre, t.get("momento", "")) or ""))
                if not motivo:
                    pulidas += f.parent.name == "pulidas"
                    break
                (REF / nombre).unlink(missing_ok=True)
            if not motivo and t.get("sensual"):             # 24/12: aparte (nada más las coge) y con control extra
                motivo = self._sin_desnudo(REF / nombre)
                if motivo:
                    (REF / nombre).unlink(missing_ok=True)
                else:
                    SENSUAL.mkdir(parents=True, exist_ok=True)
                    destino_s = SENSUAL / f"s{time.strftime('%Y%m%d')}_{stem}.jpg"
                    (REF / nombre).rename(destino_s)
                    ind_s = self._indice(SENSUAL)
                    ind_s.append({"archivo": destino_s.name, "escena": "sensual editorial", "apta": "publica",
                                  "momento": t.get("momento", ""), "peinado": t.get("peinado", ""),
                                  "nueva": time.strftime("%Y-%m-%d"), "franja": "tarde", "sensual": True})
                    self._guardar_indice(SENSUAL, ind_s)
                    buenas += 1
                    continue
            if motivo:
                malas += 1
                continue
            ind.append({"archivo": nombre, "escena": t.get("escena", ""), "apta": "publica", "kaggle": True,
                        "sesion": t.get("sesion", ""),
                        "origen": ("LoRA de Asuka · Z-Image (Kaggle, gratis)" if fk.get("motor") == "lora"
                                   else "Krea 2 Identity (Kaggle, gratis)"), "de": t["base"], "franja": t["franja"],
                        "momento": t.get("momento", ""), "peinado": t.get("peinado", ""),
                        "nueva": time.strftime("%Y-%m-%d"), "clima": t.get("clima", "")})
            buenas += 1
        self._guardar_indice(REF, ind)
        fk["estado"] = "hecho" if buenas else "fallido"
        fk["buenas"], fk["malas"] = buenas, malas
        self.e["fotos_kaggle"] = fk
        if fk.get("motor") == "lora":                  # cómo rinde el LoRA frente a Krea (se guarda para comparar)
            lo = self.e.setdefault("lora", {})
            lo.setdefault("lotes", []).append({"dia": time.strftime("%Y-%m-%d"), "buenas": buenas, "malas": malas,
                                               "realismo": inf.get("realismo", 0),
                                               "estocastico": inf.get("estocastico", False)})
            if inf.get("realismo_error"):
                self.log(f"nexus: LoRA de realismo no cargado: {inf['realismo_error']}"[:300])
            ult = lo["lotes"][-2:]
            if len(ult) == 2 and all(x["buenas"] <= max(1, (x["buenas"] + x["malas"]) // 5) for x in ult):
                lo["listo"] = False                    # dos lotes seguidos con ≤20 % buenas: vuelve a Krea y avisa
                self.avisar("Asuka: el LoRA ha dado dos lotes flojos seguidos; vuelvo a Krea mientras lo reviso.")
        self._guardar()
        if buenas:
            self._diario("material", f"{buenas} fotos nuevas de Asuka hechas en Kaggle (Krea 2; {pulidas} con pulido de "
                                     f"piel); {malas} descartadas")
            if inf.get("pulido") or inf.get("pulido_error"):
                self.log("nexus: pulido de piel: " + json.dumps(inf.get("pulido") or inf.get("pulido_error"))[:300])
            return f"{buenas} fotos nuevas de Asuka hechas en Kaggle" + (f" ({malas} descartadas por la cara)" if malas else "") + "."
        self.log(f"nexus: fotos Kaggle sin resultado ({st}): {json.dumps(inf)[:300]}")
        return f"Las fotos de Kaggle han fallado ({st}); lo reintento mañana."

    # ------------------------------------------------------------------ LoRA propio de Asuka (29/11/2026)
    def _lora_listo(self) -> bool:
        import nexus_lora
        return bool(self.e.get("lora", {}).get("listo")) and nexus_lora.MODELO.exists()

    def _lanzar_fotos_lora(self, n: int = 18) -> str:
        """Fotos del día con el LoRA: texto → imagen, sin foto de base (nada que arrastrar: ni tazas ni mandos)."""
        import nexus_lora
        trabajos = []
        # 1/12/2026: carruseles. Para 2 franjas del día se hace una «sesión»: la misma escena, ropa y peinado en 3
        # fotos con otra pose o encuadre (con el LoRA es la misma Asuka en todas). Se publican juntas como carrusel.
        franjas = list(FRANJAS)
        con_sesion = set(random.sample(franjas, 2)) if len(franjas) >= 2 else set()
        POSES = ["", " Different moment of the same photo session: she looks away from the camera, candid, natural smile.",
                 " Different moment of the same photo session: a closer portrait, she laughs softly, slight head tilt."]
        i = 0
        hechas_franja: dict[str, int] = {}
        while len(trabajos) < n and i < n * 2:
            franja = franjas[i % len(franjas)]
            i += 1
            d = self._idea_franja(franja)
            if not d:
                continue
            ins = re.sub(r"(?i)^keep exactly the same woman:[^.]*\.\s*", "", d["instruccion_en"]).strip()
            ins = re.sub(r"(?i)\b(the woman from the reference( image)?|the reference)\b", "she", ins)
            prompt = (f"photo of {nexus_lora.PALABRA}, a young woman with long deep red wavy hair and thin metal "
                      "glasses. Candid photo taken with a phone camera, 26mm lens, f/1.8, ISO 640, available light, "
                      "unretouched: visible skin pores, fine vellus hair, a few small blemishes and freckles, natural "
                      "uneven skin tone, slight sensor noise. " + ins + ("" if "Exactly two arms" in ins else " " + COHERENCIA))
            sesion = ""
            variantes = [""]
            if franja in con_sesion and not hechas_franja.get(franja):
                sesion = f"s{time.strftime('%m%d')}_{franja[:3]}"
                variantes = POSES
            hechas_franja[franja] = hechas_franja.get(franja, 0) + 1
            semilla = random.randint(1, 10 ** 6)
            for j, extra in enumerate(variantes):
                nombre = f"l{time.strftime('%m%d')}_{len(trabajos)}"
                trabajos.append({"nombre": nombre, "prompt": (prompt + extra)[:1900], "n": 1, "semilla": semilla + j * 101,
                                 "franja": franja, "base": nexus_lora.REFS_CARA[0], "escena": d.get("escena", ""),
                                 "peinado": d.get("peinado", ""), "momento": d.get("momento_es", ""),
                                 "clima": self.temporada().get("clase", ""), "sesion": sesion})
            self.e.setdefault("franjas_hist", []).append({"escena": d.get("escena", ""), "peinado": d.get("peinado", ""),
                                                          "dia": time.strftime("%Y-%m-%d")})
        if self.dia_sensual():                              # 24/12/2026: 3 fotos sensuales para IG y FB
            for j, idea in enumerate(random.sample(SENSUAL_PROMPTS, 3)):
                peinado = random.choice(PEINADOS_EN)
                prompt = (f"photo of {nexus_lora.PALABRA}, a young woman with long deep red wavy hair and thin metal "
                          f"glasses, {peinado}. {idea}. {SENSUAL_LIMITE} " + PALABRAS_REALISMO + ", natural skin texture "
                          "with visible pores. " + COHERENCIA)
                trabajos.append({"nombre": f"l{time.strftime('%m%d')}_s{j}", "prompt": prompt[:1900], "n": 1,
                                 "semilla": random.randint(1, 10 ** 6), "franja": "tarde",
                                 "base": nexus_lora.REFS_CARA[0], "escena": "sensual editorial", "peinado": peinado,
                                 "momento": idea[:120], "clima": "", "sesion": "", "sensual": True})
        if not trabajos:
            return "La IA no ha escrito ninguna idea de foto (¿sin cupo de Groq?)."
        try:
            lo = self.e.get("lora", {})
            nexus_lora.lanzar_fotos(trabajos, fuerza=float(lo.get("fuerza", 1.0)),
                                    realismo=float(lo.get("realismo", 0.0)), grano=float(lo.get("grano", 2.2)))
        except Exception as ex:
            self.log(f"nexus: fotos LoRA: {ex!r}"[:300])
            return f"Kaggle no ha aceptado las fotos del LoRA: {str(ex)[:160]}"
        self.e["fotos_kaggle"] = {"estado": "lanzado", "t": time.time(), "motor": "lora", "trabajos": trabajos}
        self._guardar()
        return f"{len(trabajos)} fotos de Asuka en marcha en Kaggle con su LoRA."

    def entrenar_lora(self) -> str:
        import nexus_lora
        try:
            _, elegidas = nexus_lora.preparar_fotos()
            nexus_lora.subir_dataset()
            nexus_lora.entrenar()
        except Exception as ex:
            return f"No he podido lanzar el entrenamiento del LoRA: {str(ex)[:200]}"
        self.e["lora"] = {**self.e.get("lora", {}), "estado": "entrenando", "t": time.time(), "fotos": len(elegidas)}
        self._guardar()
        return f"Entrenamiento del LoRA de Asuka en marcha en Kaggle con {len(elegidas)} fotos suyas (unas horas)."

    def _lora_rutina(self) -> None:
        """Vigila el entrenamiento; al acabar, baja el LoRA, lo sube como dataset para las fotos y avisa con muestras."""
        lo = self.e.get("lora") or {}
        if lo.get("estado") != "entrenando" or time.time() - lo.get("mirado", 0) < 20 * 60:
            return
        lo["mirado"] = time.time()
        self.e["lora"] = lo
        self._guardar()
        try:
            import nexus_lora
            st = nexus_lora.estado()
            if st in ("running", "queued") and time.time() - lo.get("t", 0) < 13 * 3600:
                return
            ruta, inf = nexus_lora.recoger()
            if not ruta:
                lo["estado"] = "fallido"
                lo["error"] = (inf.get("log_final") or str(inf))[-600:]
                self._guardar()
                self.avisar("Asuka: el entrenamiento del LoRA no ha salido (" + st + "). Lo reviso.")
                return
            self.anotar_kaggle("lora", lo.get("t", time.time()))
            nexus_lora.subir_modelo()
            lo.update({"estado": "hecho", "listo": True, "hecho_t": time.time(), "paso": inf.get("ultimo_paso"),
                       "min": inf.get("min")})
            self._guardar()
            muestras = sorted(nexus_lora.TRABAJO.glob("entreno-*/**/muestras/*.jpg"), key=lambda p: p.stat().st_mtime)
            for m in muestras[-2:]:
                if getattr(self, "tg", None):
                    self.tg.enviar_foto(str(m), "🧪 Muestra del LoRA de Asuka (foto inventada desde cero)")
            self.avisar("Asuka: ¡su LoRA está listo! Desde esta noche las fotos se hacen con él (sin foto de base).")
        except Exception as ex:
            self.log(f"nexus: LoRA: {ex!r}"[:300])

    def _fotos_kaggle_rutina(self) -> None:
        """De madrugada (0-3 h), si Kaggle está libre: lanza el lote de fotos; cuando acaba, las recoge."""
        try:
            import nexus_kaggle
            import nexus_kaggle_fotos
            if not nexus_kaggle.disponible() or not self.e.get("id", {}).get("biblia"):
                return
            fk = self.e.get("fotos_kaggle") or {}
            if fk.get("estado") in ("lanzado", "running", "queued"):
                if time.time() - fk.get("t", 0) < 10 * 60:
                    return
                if fk.get("motor") == "lora":
                    import nexus_lora
                    st = nexus_lora.estado(nexus_lora.SLUG_FOTOS)
                else:
                    st = nexus_kaggle_fotos.estado()
                if st in ("running", "queued") and time.time() - fk.get("t", 0) < 4 * 3600:
                    return
                self.avisar("Asuka: " + self._fotos_kaggle_recoger(st))
                return
            hora = int(time.strftime("%H"))
            ocupado = any((self.e.get(k) or {}).get("estado") in ("lanzado", "running", "queued")
                          for k in ("kaggle", "canciones_kaggle"))
            if (self.e.get("exprimir", True) and hora < 3 and not ocupado and time.time() - fk.get("t", 0) > 18 * 3600
                    and time.time() - self.e.get("fotos_kaggle_intento", 0) > 3 * 3600):
                self.e["fotos_kaggle_intento"] = time.time()
                self._guardar()
                self.log("nexus: " + self.lanzar_fotos_kaggle())
        except Exception as ex:
            self.log(f"nexus: fotos Kaggle: {ex!r}"[:300])

    def _idea_franja(self, franja: str) -> dict:
        """Envoltura: una idea que falla (sin JSON, sin cupo) no tumba el lote de fotos entero: devuelve {}."""
        try:
            return self._idea_franja_ia(franja)
        except Exception as ex:
            self.log(f"nexus: idea de foto ({franja}): {ex!r}"[:200])
            return {}

    def _idea_franja_ia(self, franja: str) -> dict:
        """La IA escribe su propio prompt para una foto de esa franja: momento, peinado, ropa, postura y sitio distintos
        de los últimos días, hiperrealista. {instruccion_en, escena, peinado, momento_es} o {}."""
        fr = FRANJAS[franja]
        hist = self.e.setdefault("franjas_hist", [])
        tend = self.e.get("tendencias") or TENDENCIAS
        # 27/11/2026: el encuadre lo decide el código (antes lo decidía la IA y casi siempre ponía un mando o un móvil en
        # la mano, que es donde fallan las fotos): 3 de cada 4, del pecho hacia arriba y sin manos ni objetos.
        cerca = random.random() < 0.65                      # 13/12: algo más de variedad de planos (antes 0.75)
        # 13/12/2026: pilares de contenido (40 % personalidad y día a día, 30 % gaming y cultura geek, 20 % moda con
        # su estética dark, 10 % gimnasio y moto) para que el perfil tenga una identidad reconocible
        pilar = random.choices(list(PILARES), weights=list(PILARES.values()))[0]
        # 16/12/2026: 4 de cada 10 fotos con uno de los estilos de Dani que encaje con la franja (fitness si toca gym)
        estilos = [k for k, v in ESTILOS_DANI.items() if franja in v["franjas"]]
        estilo = None
        if "gimnasio" in pilar and franja in ESTILOS_DANI["fitness empoderado"]["franjas"] and random.random() < 0.7:
            estilo = "fitness empoderado"
        elif estilos and random.random() < 0.4:
            estilo = random.choice([k for k in estilos if k != "fitness empoderado"] or estilos)
        estilo_txt = (f"ESTILO VISUAL DE ESTA FOTO (lo pidió Dani; adáptalo a Sevilla, a la época y al encuadre): "
                      f"{ESTILOS_DANI[estilo]['es']}. " if estilo else "")
        encuadre = ("ENCUADRE OBLIGATORIO: primer plano medio (del pecho hacia arriba), las manos FUERA de cuadro y nada "
                    "en las manos (ni mando, ni móvil, ni taza): la foto va de su cara, su pelo, su ropa, el sitio y la "
                    "luz. El «momento_es» no menciona objetos en las manos. " if cerca else
                    "ENCUADRE: plano medio o de cuerpo entero con las manos en los bolsillos, en una barandilla o en el "
                    "asa de la mochila; como mucho UN objeto sencillo. Di qué hace con cada mano. ")
        d = self._ia("Eres directora de fotografía de una influencer española en Instagram. Devuelve SOLO JSON.",
                     f"Creadora: {BASE} {ESTILO} {self.resumen_rendimiento(para_ia=True)} Formatos que funcionan ahora: {'; '.join(random.sample(tend, min(8, len(tend))))}. Foto de "
                     f"{franja} para publicar hoy, {time.strftime('%A')}. TEMA DE ESTA FOTO: {pilar}. {estilo_txt}Su paleta "
                     "de marca es negro, rojo, plata y violeta: que aparezca en la ropa, un detalle o las luces, sin "
                     "forzarlo. ÉPOCA Y TIEMPO (obligatorio que se note en "
                     f"la ropa, el sitio, la luz y los detalles; si llueve: ropa de lluvia, paraguas, suelo mojado o "
                     f"plan de interior junto a una ventana con lluvia): {self.temporada()['es']} Elige UN momento de "
                     "estos (o uno parecido) que encaje con esa época y ese tiempo: "
                     f"{fr['momentos']}. Que NO se parezca a las últimas: {[h['escena'] for h in hist[-8:]]}. Peinado "
                     f"distinto de los últimos ({[h['peinado'] for h in hist[-4:]]}): elige uno de {PEINADOS_EN}. Ropa "
                     "acorde al sitio y al momento, con su estilo. Luz: " + fr["luz_en"] + ". Aspecto de foto real "
                     "hecha con el móvil o una réflex, piel natural con poros y pequeñas imperfecciones, luz real. " + encuadre +
                     "SITIOS: solo sitios reales de Sevilla (Triana, puente de Triana, Alameda de Hércules, Plaza de "
                     "España, Parque de María Luisa, Setas de la Encarnación, barrio de Santa Cruz, calle Sierpes, orilla "
                     "del Guadalquivir, Torre del Oro) o su casa; nunca sitios de otras ciudades (nada de Madrid, "
                     "Castellana, Gran Vía, Retiro). El mando de consola SOLO en su casa junto a su setup: en la calle, en un parque, "
                     "en un puente o en una tienda, NUNCA hay mando. Ropa lisa, sin estampados, dibujos ni letras. NADA de café, "
                     "tazas, vasos ni copas" + (" (ya ha habido bebida en las últimas "
                     "fotos)" if any(re.search(r"(?i)coffee|cafe|café|cup|mug|tea|drink|beer|wine|juice",
                                               str(h.get("escena", ""))) for h in hist[-6:]) else
                     " salvo que el plan sea tomar algo, y entonces UNA sola bebida en toda la foto") + "; ni micrófono "
                     "fuera de un escenario; hojas secas solo en la calle, nunca dentro de casa; nada de personajes de "
                     "anime o dibujos en ropa, tazas o pósters. JSON: {\"instruccion_en\": \"en "
                     "INGLÉS, empezando por 'Keep exactly the same woman: same face, same deep red curly hair colour, "
                     "same thin metal glasses, same body.' y luego qué cambiar: sitio, ropa, peinado, postura, acción, "
                     "luz y encuadre, con el tiempo y la época bien visibles (máx. 90 palabras), y terminando con: '"
                     + REALISMO + "'\", \"escena\": \"3-5 palabras en inglés\", \"peinado\": "
                     "\"el elegido\", \"momento_es\": \"qué hace, en español, 1 frase\"}", max_tokens=600)
        if not d.get("instruccion_en"):
            return {}
        fuera = re.compile(r"(?i)\b(castellana|gran v[ií]a|retiro|madrid|barcelona|valencia|sol de madrid)\b")
        for k in ("instruccion_en", "escena", "momento_es"):
            if d.get(k):
                d[k] = fuera.sub("Seville", d[k]) if k != "momento_es" else fuera.sub("Sevilla", d[k])
        exterior = re.search(r"(?i)\b(street|park|bridge|river|plaza|square|outdoors?|city|rooftop|balcony|market|"
                             r"shop|store|metro|tram|bench|railing|alley|calle|parque|puente|r[ií]o|mercado|azotea)\b",
                             d.get("instruccion_en", "") + " " + d.get("escena", ""))
        if exterior:                     # 27/11/2026: seguía poniendo mandos de consola en la calle
            d["instruccion_en"] = re.sub(r"(?i)[^.]*\b(controller|gamepad|joystick|mando)\b[^.]*\.?", "",
                                         d["instruccion_en"]).strip() + " No game controller anywhere."
            d["momento_es"] = re.sub(r"(?i),?\s*[^,.]*\b(mando|control(ador)?( de (gaming|videojuegos|consola))?|"
                                     r"joystick)\b[^,.]*", "", d.get("momento_es", "")).strip(" ,")
        if cerca:
            d["instruccion_en"] = (d["instruccion_en"].rstrip() + " Framing: close-up from the chest up, both hands out "
                                   "of the frame, nothing in her hands, no controller, no phone, no cup.")
            d["encuadre"] = "cerca"
        if estilo:
            d["instruccion_en"] = d["instruccion_en"].rstrip() + " " + ESTILOS_DANI[estilo]["en"]
            d["estilo"] = estilo
        d["instruccion_en"] = d["instruccion_en"].rstrip() + " " + PALABRAS_REALISMO + "."
        if "Photorealistic" not in d["instruccion_en"]:
            d["instruccion_en"] = d["instruccion_en"].rstrip() + " " + REALISMO
        d["instruccion_en"] = d["instruccion_en"].rstrip() + " " + self.temporada()["en"]   # época y tiempo, siempre
        return d

    def foto_franja(self, franja: str) -> str | None:
        """La foto del día para esa franja (mañana o tarde-noche): la IA escribe su propio prompt (momento, peinado,
        ropa, postura y sitio distintos de los últimos días) y se edita una foto suya. Devuelve el archivo o None."""
        from nexus_crear import SinCupo, editar_foto
        fr = FRANJAS[franja]
        fotos, _ = self._material()
        bases = [f for f in fotos if f.get("base") and not f.get("cosplay") and self._luz(f["ruta"]) >= 80] or \
                [f for f in fotos if self._luz(f["ruta"]) >= 90] or fotos
        if not bases:
            return None
        hecha = self._foto_kaggle_lista(franja)            # ¿ya la hizo Kaggle esta noche? (Krea 2, sin cupo)
        if hecha:
            self._diario("material", f"Foto de la {franja} hecha en Kaggle (Krea 2): {hecha.get('momento', '')}",
                         ruta=str(REF / hecha["archivo"]))
            self.enviar_foto(str(REF / hecha["archivo"]), f"Foto de la {franja} de Asuka: {hecha.get('momento', '')}")
            return hecha["archivo"]
        if not self.e.get("fotos_hf", False):          # 21/11/2026: FLUX Kontext/Qwen (HF) parecen menos ella y
            return None                                 # fallan más; sin foto de Kaggle, sale una de reserva revisada
        hist = self.e.setdefault("franjas_hist", [])
        d = self._idea_franja(franja)
        if not d:
            return None
        random.shuffle(bases)
        ind = self._indice(REF)
        for base in bases[:2]:                              # si no se la reconoce, otra foto de base
            numeros = [int(re.sub(r"\D", "", r["archivo"]) or 0) for r in ind]
            nombre = f"ref{max(numeros + [0]) + 1:03d}.jpg"
            try:
                motor = editar_foto(base["ruta"], d["instruccion_en"], REF / nombre, self.log,
                                    orden=self._orden_motores())
            except SinCupo:
                return None
            except Exception as ex:
                self.log(f"nexus: foto de la {franja}: {str(ex)[:150]}")
                continue
            motivo = self._foto_mala(base["ruta"], REF / nombre, d.get("momento_es") or d.get("escena", ""))
            cuenta = self.e.setdefault("motores_foto", {}).setdefault(motor, {"ok": 0, "mal": 0})
            cuenta["mal" if motivo else "ok"] += 1
            if motivo:
                self.log(f"nexus: foto de la {franja} descartada ({motivo})")
                (REF / nombre).unlink(missing_ok=True)
                continue
            ind.append({"archivo": nombre, "escena": d.get("escena", ""), "apta": "publica", "origen": motor,
                        "de": base["archivo"], "nueva": time.strftime("%Y-%m-%d"), "franja": franja,
                        "momento": d.get("momento_es", ""), "peinado": d.get("peinado", "")})
            self._guardar_indice(REF, ind)
            hist.append({"escena": d.get("escena", ""), "peinado": d.get("peinado", ""), "dia": time.strftime("%Y-%m-%d")})
            self.e["franjas_hist"] = hist[-30:]
            self._guardar()
            self._diario("material", f"Foto de la {franja} ({motor}): {d.get('momento_es', '')}", ruta=str(REF / nombre))
            self.enviar_foto(str(REF / nombre), f"Foto de la {franja} de Asuka: {d.get('momento_es', '')}")
            return nombre
        return None

    def retocar(self, ruta: Path, pie_original: str, instruccion: str) -> str:
        """Dani contesta en Telegram a una foto de Asuka («quítale el móvil del café», «que sea más de noche»):
        se edita ESA foto con su instrucción, sin perder a Asuka, y la nueva va a su biblioteca y a Telegram."""
        d = self._ia("Traduce peticiones de retoque de fotos. Devuelve SOLO JSON.",
                     f"Petición de retoque (español): «{instruccion}». Foto: {pie_original[:200]}. Escribe la "
                     "instrucción en inglés para un editor de imágenes por instrucciones: empieza por «Keep exactly the "
                     "same woman: same face, same deep red curly hair colour, same thin metal glasses, same body.» y "
                     "luego SOLO el cambio pedido, concreto (si pide hiperrealista: «photorealistic, natural skin "
                     "texture, real camera photo»). " + ESTILO + ' JSON: {"instruccion_en": "…", "resumen_es": "…"}',
                     max_tokens=400)
        ins = (d.get("instruccion_en") or "").strip()
        if not ins:
            return "No he entendido bien el retoque; dímelo con otras palabras."
        ins += " " + REALISMO_BASE + " Exactly two arms and two hands, both hers."   # lo pedido manda (un móvil en el café, si lo pide)
        from nexus_crear import SinCupo, editar_foto
        REF.mkdir(parents=True, exist_ok=True)
        numeros = [int(m.group(1)) for f in REF.glob("ref*.jpg") if (m := re.match(r"ref(\d+)", f.stem))]
        nombre = f"ref{max(numeros + [0]) + 1:03d}.jpg"
        try:
            motor = editar_foto(Path(ruta), ins, REF / nombre, self.log, orden=self._orden_motores())
        except SinCupo:
            self.e.setdefault("retoques_pendientes", []).append({"ruta": str(ruta), "pie": pie_original[:200],
                                                                 "instruccion": instruccion})
            self._guardar()
            return "Hoy ya no queda cupo gratis en los editores de imagen; lo retoco en cuanto vuelva y te la mando."
        except Exception as ex:
            return f"No he podido retocarla: {str(ex)[:150]}"
        motivo = self._foto_mala(Path(ruta), REF / nombre, instruccion)
        if motivo:
            (REF / nombre).unlink(missing_ok=True)
            return f"La he retocado, pero ha salido otra cara o peor ({motivo}); la descarto. Pídemelo otra vez."
        ind = self._indice(REF)
        ind.append({"archivo": nombre, "escena": d.get("resumen_es", instruccion)[:200], "apta": "publica",
                    "origen": f"{motor} (retoque de Dani)", "nueva": time.strftime("%Y-%m-%d")})
        self._guardar_indice(REF, ind)
        self._ultimo_retoque = nombre
        if not getattr(self, "_retoque_callado", False):
            self.enviar_foto(str(REF / nombre), f"Retocada: {d.get('resumen_es', instruccion)}")
        return "Hecho, te mando la foto retocada. Si te gusta, la uso en sus redes."

    def _foto_de_reserva(self, franja: str) -> dict | None:
        """Si hoy no se ha podido crear (sin cupo), una suya que pegue con la franja y no se haya publicado."""
        usadas = set(self.e.get("fotos_usadas", []))
        ya = self._fotos_publicadas()                   # 29/12: nunca una que ya salió en el feed
        fotos, _ = self._material()
        fotos = [f for f in fotos if Path(f["archivo"]).stem not in ya]
        patron = {"mañana": r"morning|sunrise|window|bed|yoga|gym|walk",
                  "mediodía": r"street|shopping|park|river|plaza|day|sun|walk|field",
                  "noche": r"night|gaming|neon|sofa|bed|city|concert|moto"}.get(
            franja, r"night|evening|sunset|gaming|gym|city|moto|street|sofa")
        libres = [f for f in fotos if f["archivo"] not in usadas and f.get("franja") in ("", franja)
                  and not f.get("cosplay") and self._revisada(f)]
        buenas = [f for f in libres if re.search(patron, normalizar(f.get("escena", "")))] or libres
        if not buenas:
            return None
        f = random.choice(buenas)
        self.e["fotos_usadas"] = (self.e.get("fotos_usadas", []) + [f["archivo"]])[-200:]
        return f

    @staticmethod
    def foto_para_red(ruta: Path, red: str) -> Path:
        """La foto recortada a la proporción de esa red (sin cortar la cabeza: el recorte va hacia arriba) y a su
        tamaño, con un poco de nitidez si hay que ampliar. Se guarda en nexus/para_redes: «ref123.instagram.jpg»."""
        from PIL import Image, ImageFilter
        w0, h0 = MEDIDA_FOTO.get(red, (1080, 1350))
        destino = NX / "para_redes" / f"{ruta.stem}.{red}.jpg"     # fuera de referencias: no son fotos base
        if destino.exists() and destino.stat().st_mtime >= ruta.stat().st_mtime:
            return destino
        with Image.open(ruta) as im:
            im = im.convert("RGB")
            w, h = im.size
            obj = w0 / h0
            if w / h > obj:                                  # sobra ancho: se recorta por los lados, centrado
                nw = round(h * obj)
                im = im.crop(((w - nw) // 2, 0, (w - nw) // 2 + nw, h))
            elif w / h < obj:                                # sobra alto: se recorta más de abajo que de arriba
                nh = round(w / obj)
                arriba = round((h - nh) * 0.3)
                im = im.crop((0, arriba, w, arriba + nh))
            ampliar = im.width < w0
            im = im.resize((w0, h0), Image.LANCZOS)
            if ampliar:
                im = im.filter(ImageFilter.UnsharpMask(radius=1.6, percent=70, threshold=2))
            destino.parent.mkdir(parents=True, exist_ok=True)
            im.save(destino, quality=95, subsampling=0)
        return destino

    def _plan_franja(self, franja: str, f: dict) -> int:
        """Una foto a todas sus redes, cada una con su texto (llamada a la acción y pocos hashtags) a una hora buena."""
        b = self.e["id"].get("biblia", {})
        escena = f.get("momento") or f.get("escena", "")
        # 1/12/2026: si la foto es de una «sesión» del LoRA y hay más fotos buenas de esa sesión, va como carrusel
        hermanas = []
        if f.get("sesion"):
            usadas = set(self.e.get("fotos_usadas", []))
            hermanas = [x for x in self._indice(REF) if x.get("sesion") == f["sesion"] and x["archivo"] != f["archivo"]
                        and x.get("apta") == "publica" and self._revisada(x) and x["archivo"] not in usadas
                        and (REF / x["archivo"]).exists()][:4]
        carrusel = (f"Es un CARRUSEL de {len(hermanas) + 1} fotos de la misma sesión: invita a pasarlas («¿con cuál te "
                    "quedas?», «la tercera es mi favorita») y a guardarlo. ") if hermanas else ""
        # 29/11/2026: casi todos los textos empezaban por «Sevilla en otoño…»: se le pasan los últimos comienzos.
        ultimos = [(c.get("texto") or "").split("\n")[0][:60] for c in self.e.get("cola", [])[-40:]
                   if c.get("red") == "instagram" and c.get("texto")][-8:]
        d = self._ia("Eres community manager de una creadora de contenido española. Devuelve SOLO JSON.",
                     f"Creadora: {self.e['id'].get('nombre')}. {b.get('resumen', BASE)} Tono: {b.get('tono', '')}, "
                     f"coqueta y con chispa. Regla: {TRANSPARENCIA} {self.resumen_rendimiento(para_ia=True)} Hoy es "
                     f"{time.strftime('%A %d de %B')}, foto de la {franja}: {escena}. {carrusel}{self._contexto_textos()} "
                     "13/12/2026, lo que NO funciona en sus estadísticas (0 me gusta): describir la ropa como un catálogo "
                     "(«top marrón, jeans y chaqueta de cuero»), «outfit gamer» en cada post, «¿te atreves a…?», «bajo "
                     "el cielo de Sevilla». Cuenta un momento o una opinión, no la ropa. Escribe su publicación en cada "
                     "red, distinta en cada una y hablando solo de lo que se ve: instagram (1-3 frases con una pregunta "
                     "o una llamada a comentar o guardar + 3 hashtags), facebook (1-2 frases con una pregunta + 1 "
                     "hashtag), x (máx. 240 caracteres, con gracia), pinterest_titulo (máx. 90) y pinterest (máx. 350, "
                     "con palabras que se buscan). " + HABLA + " " + CRECIMIENTO + " Los últimos textos empezaban así; empieza "
                     f"de otra forma y con otras palabras: {ultimos}. JSON: {{\"instagram\": \"…\", \"facebook\": \"…\", "
                     "\"x\": \"…\", \"pinterest_titulo\": \"…\", \"pinterest\": \"…\"}", max_tokens=900)
        if not d.get("instagram"):
            return 0
        hoy = time.strftime("%Y-%m-%d")
        ini, fin = FRANJAS[franja]["publicar"]
        minimo = time.strftime("%H:%M", time.localtime(time.time() + 20 * 60))
        h0, h1 = (int(x[:2]) * 60 + int(x[3:]) for x in (ini, fin))
        hora = f"{(m := random.randint(h0, h1)) // 60:02d}:{m % 60:02d}"
        mejor = self._mejor_hora()
        if mejor is not None and h0 <= mejor * 60 + 30 <= h1 + 30:   # lo que dicen sus estadísticas, si cae en la franja
            m = min(h1, max(h0, mejor * 60 + random.randint(-15, 25)))
            hora = f"{m // 60:02d}:{m % 60:02d}"
        hora = max(hora, minimo)
        lim = {"x": 270, "instagram": 600, "facebook": 600, "pinterest": 450}
        tono = b.get("tono", "")
        n = 0
        pausadas = set(self.e.get("redes_pausadas", ["x"]))
        for k, extra in (("instagram", 0), ("facebook", 4), ("x", 9), ("pinterest", 13)):
            if not d.get(k) or k in pausadas:
                continue
            if f.get("sensual") and k not in ("instagram", "facebook"):   # 24/12: ni Pinterest, ni X, ni TikTok
                continue
            # 13/12/2026: 23 de sus últimas 30 publicaciones en IG eran fotos sueltas con 0,4 me gusta de media: el feed
            # de IG/FB se queda con 2 fotos al día (mediodía y tarde) y el peso pasa a reels e historias. Las fotos de
            # la mañana y la noche siguen en Pinterest (82 impresiones de media por pin), en historias y en Threads no.
            if k in ("instagram", "facebook") and franja in ("mañana", "noche"):
                continue
            hk = time.strftime("%H:%M", time.localtime(time.mktime(time.strptime(f"{hoy} {hora}", "%Y-%m-%d %H:%M"))
                                                        + extra * 60))
            item = {"id": f"{hoy}-{franja[:3]}-{k}-{int(time.time()) % 100000}", "dia": hoy, "red": k, "tipo": "foto",
                    "plan_auto": True, "franja": franja,
                    "archivo": str(self.foto_para_red(REF / f["archivo"], k).relative_to(NX)),
                    "texto": self._humano(d[k], "post" if k in ("x", "facebook") else "caption", tono, lim[k]),
                    "hora": hk, "estado": "pendiente"}
            if hermanas and k in ("instagram", "facebook"):
                item["tipo"] = "carrusel"
                item["extra"] = [str(self.foto_para_red(REF / x["archivo"], k).relative_to(NX)) for x in hermanas]
            if k == "pinterest":
                item["titulo"] = self._humano(d.get("pinterest_titulo", ""), "post", tono, 90)
            self.e.setdefault("cola", []).append(item)
            n += 1
        try:                                                # 13/12/2026: TikTok también reparte fotos (modo foto)
            from nexus_publicar import por_buffer
            tt = (franja == "tarde" and por_buffer("tiktok") and "tiktok" not in pausadas and not f.get("sensual")
                  and time.time() - self.e.get("tiktok_fotos_pausa", 0) > 3 * 86400)   # 21/12: 3 días si TikTok falla
        except Exception:
            tt = False
        if tt:
            hk = time.strftime("%H:%M", time.localtime(time.mktime(time.strptime(f"{hoy} {hora}", "%Y-%m-%d %H:%M"))
                                                        + 25 * 60))
            item = {"id": f"{hoy}-{franja[:3]}-tiktok-{int(time.time()) % 100000}", "dia": hoy, "red": "tiktok",
                    "tipo": "carrusel" if hermanas else "foto", "plan_auto": True, "franja": franja,
                    "archivo": str(self.foto_para_red(REF / f["archivo"], "instagram").relative_to(NX)),
                    "texto": self._humano(d["instagram"], "caption", tono, 300),
                    "titulo": self._humano(d.get("pinterest_titulo", ""), "post", tono, 80), "hora": hk,
                    "estado": "pendiente"}
            if hermanas:
                item["extra"] = [str(self.foto_para_red(REF / x["archivo"], "instagram").relative_to(NX))
                                 for x in hermanas]
            self.e.setdefault("cola", []).append(item)
            n += 1
        self.e["fotos_usadas"] = (self.e.get("fotos_usadas", []) + [f["archivo"]] + [x["archivo"] for x in hermanas])[-200:]
        self._guardar()
        self._diario("ajuste", f"{'Carrusel de ' + str(len(hermanas) + 1) + ' fotos' if hermanas else 'Foto'} de la "
                               f"{franja} programado a las {hora} en {n} redes")
        return n

    def _ritmo_rutina(self) -> None:
        """Cada día: foto de mañana (se crea desde las 6, se publica entre 9 y 10:15), foto de tarde-noche (desde las
        12, entre 19:30 y 21) y un vídeo (_programar_video). Sin cupo para crearla a tiempo, una suya de reserva."""
        hoy, ahora, hora = time.strftime("%Y-%m-%d"), time.strftime("%H:%M"), int(time.strftime("%H"))
        dias = self.e.setdefault("dia_ritmo", {})
        for viejo in [k for k in dias if k < hoy]:
            dias.pop(viejo)
        dia = dias.setdefault(hoy, {})
        if not dia.get("historias") and hora >= 8:         # 14/12/2026: con el ritmo diario no corría plan_del_dia, y
            dia["historias"] = True                         # las 4 historias del día no llegaban a programarse
            try:
                nuevas = self._historias_del_dia(self.e.setdefault("cola", []), hoy, ahora, set())
                self.e["cola"].extend(nuevas)
                if nuevas:
                    self._diario("ajuste", f"{len(nuevas) // 2} historias programadas para hoy en IG y Facebook")
            except Exception as ex:
                self.log(f"nexus: historias del día: {ex!r}"[:200])
            self._guardar()
        for franja, fr in FRANJAS.items():
            st = dia.setdefault(franja, {})
            if st.get("plan") or hora < fr["desde"]:
                continue
            if ahora > fr["publicar"][1] and not st.get("foto"):
                st["plan"] = "pasada"                    # ya no es su hora (p. ej. Athena apagada): se salta hoy
                continue
            if not st.get("foto") and ahora < fr["limite"] and time.time() - st.get("intento", 0) > 75 * 60:
                st["intento"] = time.time()
                self._guardar()
                st["foto"] = self.foto_franja(franja) or ""
            f = None
            if franja == "tarde" and self.dia_sensual():    # 24/12: el día sensual, la foto de la tarde es sensual
                f = self._foto_sensual_hoy()
            if f:
                pass
            elif st.get("foto"):
                f = next((x for x in self._indice(REF) if x["archivo"] == st["foto"]), None)
            elif ahora >= fr["limite"]:
                f = self._foto_de_reserva(franja)
            if f and self._plan_franja(franja, f):
                st["plan"] = True
                self.avisar(f"Asuka: foto de la {franja} lista y programada en sus redes.")
            self._guardar()

    def _exprimir(self) -> None:
        """Lo que pidió Dani: gastar cada día todo el cupo gratis en material NUEVO. Primero lo del ritmo (las 2 fotos
        del día); después, fotos nuevas hasta agotar los editores (Qwen, Kontext…) y clips nuevos hasta agotar Wan/LTX.
        Lo que sobra va a la reserva: se publica al ritmo de siempre, sin saturar sus redes."""
        if not self.e.get("exprimir", True) or self.ocupado or not self.e.get("id", {}).get("biblia"):
            return
        hoy = time.strftime("%Y-%m-%d")
        dia = (self.e.get("dia_ritmo") or {}).get(hoy, {})
        if self._ritmo() and not all((dia.get(f) or {}).get("plan") for f in FRANJAS):
            return                                          # las fotos del día tienen prioridad sobre la reserva
        if time.time() - self.e.get("exprimir_t", 0) < 25 * 60:
            return
        self.e["exprimir_t"] = time.time()
        self._guardar()
        if self.e.get("cupo_fotos") != hoy:
            txt = self.crear_fotos(3)
            if "He hecho" not in txt:
                self.e["cupo_fotos"] = hoy                  # sin cupo (o nada sale bien): mañana más
            self.log(f"nexus: exprimir cupo, fotos: {txt[:90]}")
        elif self.e.get("cupo_clips") != hoy and self._desde_foto():
            txt = self.clip_wan(2)
            if not txt:
                self.e["cupo_clips"] = hoy
            elif txt:
                self.avisar("Asuka: " + txt)
            self.log(f"nexus: exprimir cupo, clips: {(txt or 'sin cupo')[:90]}")
        self._guardar()

    def _hora_sin_video(self, dia: str, preferida: str) -> str | None:
        """Una hora de ese día a 2 h 30 min o más de cualquier otro vídeo (reel incluido); None si no cabe."""
        def m(h):
            return int(h[:2]) * 60 + int(h[3:5])
        otros = [m(c["hora"]) for c in self.e.get("cola", []) if c.get("dia") == dia and c.get("tipo") == "video"
                 and c.get("estado") in ("pendiente", "publicado") and re.match(r"\d\d:\d\d", str(c.get("hora", "")))]
        ahora = time.strftime("%H:%M") if dia == time.strftime("%Y-%m-%d") else "00:00"
        for h in [preferida] + [x for x in HORAS_VIDEO + ["21:15", "16:10", "12:45"] if x != preferida]:
            if h > ahora and all(abs(m(h) - o) >= 150 for o in otros):
                return h
        return None

    def _dias_con_video(self) -> set[str]:
        return {c["dia"] for c in self.e.get("cola", []) if c.get("tipo") == "video"
                and c.get("origen") in ("movimiento", "narrado", "video_dia", "momento")
                and c.get("estado") in ("pendiente", "publicado")}

    def _programar_video(self, ruta: Path, texto: str, titulo: str, origen: str) -> str:
        """Ritmo diario: un vídeo al día en el primer día libre. Los videoclips de sus canciones van a TikTok y
        YouTube; el resto (edits con música o sonido de cine) a TikTok, Instagram, Facebook, X y YouTube."""
        import datetime
        ruta = self._pulir_sonido(ruta, con_voz=origen in ("narrado", "momento"))
        if origen == "reel":                             # 2 reels al día: cada uno en su hueco (17:30 y 22:45)
            import collections
            ocup = collections.defaultdict(set)
            for c in self.e.get("cola", []):
                if c.get("origen") == "reel" and c.get("estado") in ("pendiente", "publicado") and c.get("red") == "instagram":
                    ocup[c["dia"]].add(min(self.horas_reel(), key=lambda h: abs(int(h[:2]) - int(c.get("hora", "0:0")[:2]))))
            d0 = datetime.date.today()
            hora = self.horas_reel()[0]
            for k in range(14):
                dd = (d0 + datetime.timedelta(days=k)).isoformat()
                libres = [h for h in self.horas_reel() if h not in ocup[dd] and not (k == 0 and time.strftime("%H:%M") > h)]
                if libres:
                    hora = libres[0]
                    break
            ya = {d for d, hs in ocup.items() if hora in hs}
        else:
            ya = self._dias_con_video()
            hora = random.choice(HORAS_VIDEO)
        dia = datetime.date.today()
        while dia.isoformat() in ya or (dia == datetime.date.today() and time.strftime("%H:%M") > hora):
            dia += datetime.timedelta(days=1)
        if origen != "reel":                             # 29/12: el edit y el reel salían a 5 min uno del otro
            hora_ok = self._hora_sin_video(dia.isoformat(), hora)
            while hora_ok is None:
                dia += datetime.timedelta(days=1)
                hora_ok = self._hora_sin_video(dia.isoformat(), hora)
            hora = hora_ok
        for i, red in enumerate(REDES_VIDEO.get(origen) or
                                REDES_VIDEO["musical" if origen in ("videoclip", "musical") else "normal"]):
            h = time.strftime("%H:%M", time.localtime(time.mktime(time.strptime(f"{dia} {hora}", "%Y-%m-%d %H:%M"))
                                                       + 5 * i * 60))
            self.e.setdefault("cola", []).append(
                {"id": f"{origen[:3]}{int(time.time()) % 100000}-{red}", "dia": dia.isoformat(), "red": red,
                 "tipo": "video", "origen": origen, "archivo": str(ruta.relative_to(NX)),
                 "texto": self._texto_por_red(texto, red), "titulo": titulo[:90], "hora": h, "estado": "pendiente",
                 # 3/12/2026: el reel de la noche sale como «reel de prueba» de Instagram (se enseña primero a quien no
                 # la sigue; si gusta, pasa solo a sus seguidores) y los de sus canciones llevan el nombre del sonido
                 **({"prueba": True} if origen == "reel" and red == "instagram" and hora == self.horas_reel()[-1] else {}),
                 **({"audio": f"Asuka · {titulo}"[:90]} if origen in ("videoclip", "musical") and titulo else {})})
        self._guardar()
        return dia.isoformat()

    def _pulir_sonido(self, ruta: Path, con_voz: bool = False) -> Path:
        """Revisión de sonido y ritmo al estilo CapCero (2/12/2026): volumen a -14 LUFS (lo que piden TikTok, Reels y
        YouTube), picos por debajo de -1 dB y sin silencio al principio. Si con voz hay huecos largos o habla demasiado
        rápido/lento, se apunta en el registro. Si algo falla, se publica el original: nunca bloquea."""
        try:
            import nexus_calidad_video as qv
            antes = qv.revisar_audio(ruta, con_voz=con_voz)
            if antes.get("medidas", {}).get("sin_audio"):
                return ruta
            nueva = qv.pulir_audio(ruta)
            despues = qv.revisar_audio(nueva, con_voz=con_voz)
            nota = f"sonido {ruta.name}: {antes.get('motivos') or 'ok'} -> {despues.get('motivos') or 'ok'}"
            if con_voz:
                pps = qv.ritmo_voz(nueva)
                if pps and not 1.8 <= pps <= 3.6:
                    nota += f"; ritmo de voz {pps} palabras/s (fuera de 1,8-3,6)"
            self.log(f"nexus: {nota}"[:300])
            if nueva != ruta and nueva.exists():
                nueva.replace(ruta)                     # mismo nombre: la cola y el diario no cambian
            return ruta
        except Exception as ex:
            self.log(f"nexus: revisión de sonido: {ex!r}"[:200])
            return ruta

    def _videos_de_sobra(self) -> bool:
        """Con el ritmo diario, no se fabrican más vídeos si ya hay para los 2 próximos días."""
        import datetime
        hoy = datetime.date.today()
        futuros = {d for d in self._dias_con_video() if d >= hoy.isoformat()}
        return self._ritmo() and all((hoy + datetime.timedelta(days=i)).isoformat() in futuros for i in range(3))

    def crear_fotos(self, n: int = 3) -> str:
        """Fotos nuevas de Asuka a partir de las suyas (FLUX Kontext / Qwen-Image-Edit, gratis con cupo diario)."""
        from nexus_crear import SinCupo, editar_foto
        if not self.e.get("fotos_hf", False):
            return ("Las fotos con los editores de Hugging Face están apagadas (se parecían menos a ella y fallaban "
                    "más); las hace Kaggle (Krea 2) cada noche y ChatGPT contigo.")
        fotos, _ = self._material()
        if not fotos:
            return "No tengo fotos aprobadas de Asuka de las que partir."
        b = self.e["id"].get("biblia", {})
        ideas = self.e.get("ideas_fotos") or []
        pedidas = self.e.setdefault("prompts_fotos", [])
        for p in pedidas[:n]:                              # lo que ha pedido la persona va antes que las ideas propias
            if not p.get("instruccion_en"):
                d = self._ia("Traduces descripciones de fotos a instrucciones de edición de imagen. Devuelve SOLO JSON.",
                             f"Descripción (escrita por ella en primera persona): «{p['es']}». Escribe en INGLÉS una "
                             "instrucción para editar una foto suya y convertirla en esa escena: lugar, ropa, pose, luz y "
                             "encuadre, empezando por «Keep the same woman (same face, long curly red hair, thin "
                             "glasses)». " + ESTILO + " Y \"escena\": 3-5 palabras en inglés. JSON: {\"instruccion_en\": "
                             "\"…\", \"escena\": \"…\"}", max_tokens=500)
                if d.get("instruccion_en"):
                    p.update(instruccion_en=d["instruccion_en"], escena=d.get("escena", ""))
        lista = [dict(p, pedida=True) for p in pedidas[:n] if p.get("instruccion_en")]
        if len(ideas) + len(lista) < n:
            d = self._ia("Eres directora de fotografía de una creadora de contenido. Devuelve SOLO JSON.",
                         f"Creadora: {b.get('resumen', BASE)} Temas: {b.get('pilares', '')}. Propón {n + 2} fotos nuevas "
                         "para sus redes, distintas entre sí (lugar, ropa, momento del día, acción), que pegarían en "
                         "Instagram ahora. " + ESTILO + " Sin marcas. Cambia también el peinado (" + ", ".join(PEINADOS_EN[:6])
                         + "). Luz buena aunque sea de tarde (atardecer, luces cálidas) y la cara bien visible."
                         " Plano medio mirando a cámara. Para cada una: \"instruccion_en\" (en inglés, qué "
                         "cambiar de la foto: lugar, ropa, pose, luz) y \"escena\" (3-5 palabras en inglés para "
                         "clasificarla, ej. 'cafe coffee winter street'). JSON: {\"fotos\": [{\"instruccion_en\": "
                         "\"…\", \"escena\": \"…\"}]}", max_tokens=1200)
            ideas += d.get("fotos", [])
        ind = self._indice(REF)
        hechas = []
        for idea in (lista + list(ideas))[:n]:
            base = random.choice([f for f in fotos if self._luz(f["ruta"]) >= 90] or fotos)
            quitar = (lambda i=idea: pedidas.remove(next(x for x in pedidas if x.get("es") == i.get("es")))) \
                if idea.get("pedida") else (lambda i=idea: ideas.remove(i) if i in ideas else None)
            numeros = [int(re.sub(r"\D", "", r["archivo"]) or 0) for r in ind]
            nombre = f"ref{max(numeros + [0]) + 1:02d}.jpg"
            try:
                motor = editar_foto(base["ruta"], idea["instruccion_en"], REF / nombre, self.log,
                                    orden=self._orden_motores())
            except SinCupo:
                break                                       # mañana se sigue con las ideas que quedan
            except Exception as ex:
                self.log(f"nexus: foto nueva: {ex}")
                quitar()
                continue
            motivo = self._foto_mala(base["ruta"], REF / nombre, idea.get("escena", ""))
            cuenta = self.e.setdefault("motores_foto", {}).setdefault(motor, {"ok": 0, "mal": 0})
            cuenta["mal" if motivo else "ok"] += 1           # el que más fotos buenas da, se prueba primero
            if motivo:                                      # oscura o no se la reconoce: fuera, y no se manda
                self.log(f"nexus: foto nueva descartada ({motivo})")
                (REF / nombre).unlink(missing_ok=True)
                if idea.get("pedida"):                      # lo pedido se reintenta una vez más (otra foto de base)
                    p = next((x for x in pedidas if x.get("es") == idea.get("es")), None)
                    if p is not None:
                        p["fallos"] = p.get("fallos", 0) + 1
                        if p["fallos"] >= 2:
                            pedidas.remove(p)
                            self.avisar(f"Asuka: la foto «{idea['es'][:70]}…» no ha salido bien dos veces; la dejo.")
                else:
                    quitar()
                continue
            quitar()
            ind.append({"archivo": nombre, "escena": idea.get("escena", base["escena"]), "apta": "publica",
                        "origen": motor, "de": base["archivo"], "nueva": time.strftime("%Y-%m-%d"),
                        **({"pedida": idea["es"][:300]} if idea.get("pedida") else {})})
            self._guardar_indice(REF, ind)
            hechas.append(nombre)
            self._diario("material", f"Foto nueva ({motor}): {idea.get('escena', '')}", ruta=str(REF / nombre))
            self.enviar_foto(str(REF / nombre), f"Foto nueva de Asuka: {idea.get('escena', '')}")
        self.e["ideas_fotos"] = ideas
        self._guardar()
        if pedidas and not hechas:
            return (f"Hoy ya no queda cupo gratis en los editores de imagen; me quedan {len(pedidas)} fotos de Asuka por "
                    "hacer y sigo en unas horas o mañana.")
        if not hechas:
            return ("Hoy ya no queda cupo gratis en los editores de imagen de Hugging Face; me guardo las ideas y las "
                    "hago mañana.")
        return (f"He hecho {len(hechas)} fotos nuevas de Asuka a partir de las suyas (en su página y en Telegram). Si "
                "alguna no te gusta: «nexus, quita la foto N».")

    @staticmethod
    def _luz(ruta: Path) -> float:
        try:
            from PIL import Image, ImageStat
            with Image.open(ruta) as im:
                return ImageStat.Stat(im.convert("L").resize((128, 128))).mean[0]
        except Exception:
            return 128.0

    def _orden_motores(self) -> list[str]:
        """Motores de edición de mejor a peor tasa de fotos aprobadas (con suavizado: uno nuevo empieza al 50 %)."""
        from nexus_crear import ESPACIOS
        m = self.e.get("motores_foto", {})
        todos = list(dict.fromkeys([e[0].split("/")[-1] for e in ESPACIOS] + list(m)))
        tasa = lambda k: (m.get(k, {}).get("ok", 0) + 1) / (sum(m.get(k, {}).values() or [0]) + 2)
        return sorted(todos, key=lambda k: -tasa(k))

    @staticmethod
    def _aclarar(ruta: Path) -> float:
        """Rescata una foto oscura (escena de noche o interior) en vez de tirarla: estira niveles y sube medios tonos
        hasta una luz media de ~105. Devuelve la luz nueva."""
        from PIL import Image, ImageOps, ImageStat
        with Image.open(ruta) as im:
            im = ImageOps.autocontrast(im.convert("RGB"), cutoff=0.5)
            luz = ImageStat.Stat(im.convert("L").resize((128, 128))).mean[0]
            if luz < 100:
                g = max(0.45, min(1.0, __import__("math").log(105 / 255) / __import__("math").log(max(luz, 1) / 255)))
                im = im.point([round(255 * (i / 255) ** g) for i in range(256)] * 3)
            im.save(ruta, "JPEG", quality=93)
        return Nexus._luz(ruta)

    @staticmethod
    def _lado_menor(ruta: Path) -> int:
        try:
            from PIL import Image
            with Image.open(ruta) as im:
                return min(im.size)
        except Exception:
            return 0

    @staticmethod
    def _json_vista(r) -> dict | None:
        """El JSON de una respuesta de visión; si viene roto o cortado, al menos «vale» y «fallos» sueltos."""
        txt = r or ""
        m = re.search(r"\{.*\}", txt, re.S)
        if m:
            try:
                return json.loads(m.group(0))
            except ValueError:
                pass
        v = re.search(r'"?vale"?\s*:\s*(true|false)', txt, re.I)
        if not v:
            return None
        f = re.search(r'"?fallos"?\s*:\s*"([^"]*)', txt)
        n = re.search(r'"?manos"?\s*:\s*(\d+)', txt)
        return {"vale": v.group(1).lower() == "true", "fallos": f.group(1) if f else "", "manos": int(n.group(1)) if n else 0,
                "manos_de_ella": int(n.group(1)) if n else 0}

    def _foto_incoherente(self, ruta: Path, escena: str = "") -> str | None:
        """Control de realismo de una foto ya hecha: '' si vale; si no, el fallo (manos o brazos de más, objetos que no
        pintan nada en la escena o mal colocados, cosas fundidas o flotando, letras sin sentido). None si la visión no
        está disponible (entonces no se da por revisada)."""
        from nexus_telegram import foto_dataurl
        try:
            ver = getattr(self.cerebro, "ver_rotando", self.cerebro.ver)
            r = ver(
                foto_dataurl(ruta, 832),                    # 832 px: se ven las manos y gasta ~35 % menos cupo
                "Eres la retocadora jefa de una agencia de fotografía. Buscas con lupa los fallos que delatan una imagen "
                "hecha con IA. Eres estricta: ante la duda, no vale. Devuelve SOLO JSON.",
                f"Lo que se pidió: {escena or 'no consta'} (solo sirve para saber si un objeto raro se pidió a propósito; "
                "NO es un fallo que la foto no coincida con ello). Revisa la coherencia interna de la foto: 1) Cuenta las manos y los brazos que se ven y de "
                "quién son: ¿hay una mano o un brazo de más, una mano suelta que no es de nadie, dedos deformes o de más? "
                "2) Objetos: ¿sostiene algo que no pinta nada en lo que hace (una taza mientras canta en un escenario)? "
                "¿algún objeto está dentro de otro o mal colocado (la taza dentro del plato, el café derramado en el "
                "plato, un móvil dentro de la taza), salvo que la escena prevista lo pida a propósito? ¿cosas flotando "
                "o fundidas con el cuerpo? 3) Letras o logotipos sin sentido, caras deformes al fondo. 4) Cosas que no "
                "pegan: paraguas dentro de casa, hojas secas dentro de una habitación o en la cama, un mando de "
                "videoconsola fuera de casa (en la calle, un parque, un puente…), personajes de "
                "anime o dibujos estampados en la ropa, ropa de verano (top deportivo, tirantes, pantalón corto) en "
                f"pleno otoño o invierno. Época de hoy: {self.temporada()['es'][:220]} 5) ¿Parece una foto de verdad "
                "hecha con un móvil o parece claramente generada por IA (piel de plástico, brillo irreal)? JSON: "
                "{\"manos\": número de manos visibles, \"manos_de_ella\": número, \"vale\": true o false, "
                "\"fallos\": \"en español, corto; vacío si vale\"}", max_tokens=400)
            d = self._json_vista(r)
            if d is None:                               # 29/12: a veces Gemini corta la respuesta o no pone llaves
                r = ver(foto_dataurl(ruta, 640), "Devuelve SOLO un objeto JSON, sin nada más.",
                        "¿Esta foto tiene fallos de IA (manos o dedos de más, objetos fundidos o absurdos, letras sin "
                        "sentido, piel de plástico)? JSON: {\"manos\": n, \"manos_de_ella\": n, \"vale\": true/false, "
                        "\"fallos\": \"corto, en español\"}", max_tokens=250)
                d = self._json_vista(r)
            if d is None:
                raise ValueError("la vista no ha devuelto JSON")
        except Exception as ex:
            if time.time() - getattr(self, "_aviso_vista", 0) > 900:   # una línea cada 15 min, no una por foto
                self._aviso_vista = time.time()
                self.log(f"nexus: control de realismo no disponible ({str(ex)[:120]}); lo reviso en la próxima pasada")
            return None
        try:
            if int(d.get("manos") or 0) > 2 or int(d.get("manos") or 0) > int(d.get("manos_de_ella") or 0) + 1:
                return f"manos de más ({d.get('manos')} manos): {d.get('fallos', '')}"[:160]
        except (TypeError, ValueError):
            pass
        if d.get("vale") is False:
            return ("no es realista: " + str(d.get("fallos") or "fallo de coherencia"))[:160]
        return ""

    def limpiar_material(self) -> str:
        """Repaso de todo lo generado (fotos de Kaggle/LoRA y clips): sin IA de visión, con los controles locales
        (cara SFace, objetos YOLOX, collages, bordes). Las fotos reales de Dani no se tocan. Lo malo, a la papelera."""
        import shutil
        import nexus_calidad_video as qv
        ind = json.loads((REF / "indice.json").read_text(encoding="utf-8")) if (REF / "indice.json").exists() else []
        refs = [REF / x for x in self.REFS_LYNX if (REF / x).exists()]
        dest = NX / "_papelera" / time.strftime("%Y%m%d") / "fotos"
        malas = []
        for r in ind:
            p = REF / r["archivo"]
            if r.get("apta") != "publica" or not r.get("kaggle") or not p.exists():
                continue
            m = qv.revisar_foto(p)
            s_ = qv.parecido_foto(p, refs + ([REF / r["de"]] if r.get("de") and (REF / r["de"]).exists() else []))
            if s_ is None:
                m.append("no se le ve bien la cara")
            elif s_ < qv.UMBRAL_CARA:
                m.append(f"no se parece lo bastante ({s_:.2f})")
            if m:
                dest.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(dest / r["archivo"]))
                r["apta"] = "descartada"
                r["fallo_realismo"] = "; ".join(m)[:160]
                malas.append(r["archivo"])
        if malas:
            (REF / "indice.json").write_text(json.dumps(ind, ensure_ascii=False, indent=1), encoding="utf-8")
            stems = {Path(a).stem for a in malas}
            for c in self.e.get("cola", []):
                if c.get("estado") == "pendiente" and Path(c.get("archivo", "")).name.split(".")[0] in stems:
                    c["estado"], c["motivo"] = "descartado", "foto con fallos (repaso)"
            self._guardar()
        revisadas = sum(1 for r in ind if r.get("apta") == "publica" and r.get("kaggle"))
        clips_malos = self._limpiar_clips(refs)
        self.log(f"nexus: repaso local: {len(malas)} fotos y {len(clips_malos)} clips a la papelera, "
                 f"{revisadas} fotos generadas siguen publicables")
        extra = self.revisar_fotos_hechas(dias=6, maximo=20)
        lista = ""
        if malas or clips_malos:
            lista = "\nApartados: " + ", ".join((malas + clips_malos)[:15]) + ("…" if len(malas) + len(clips_malos) > 15 else "")
        return (f"Repaso hecho: {len(malas)} fotos y {len(clips_malos)} vídeos a la papelera de Asuka (se pueden "
                f"recuperar); {revisadas} fotos generadas siguen siendo publicables.{lista} {extra}")

    def _limpiar_clips(self, refs: list) -> list[str]:
        """29/12/2026 (Dani: «imágenes y vídeos que no se parezcan a Asuka o tengan fallos»): los clips con movimiento
        hechos con IA (Wan, LTX…) se miran con los controles locales: cara (que sea ella y no cambie), manos u objetos
        que aparecen y desaparecen, otra persona. Los grabados por Dani no se tocan. Lo malo, a la papelera de Asuka.
        Cada clip se revisa una vez (se apunta «revisado_local»)."""
        import shutil
        import nexus_calidad_video as qv
        ind = self._indice(CLIPS)
        dest = NX / "_papelera" / time.strftime("%Y%m%d") / "clips"
        malos, cambiado = [], False
        for c in ind:
            p = CLIPS / c.get("archivo", "")
            org = str(c.get("origen", ""))
            if (c.get("apta") != "publica" or c.get("revisado_local") or not p.exists()
                    or "usuario" in org or "Dani" in org or not re.search(r"(?i)movimiento|wan|ltx|kling|deevid|ia", org)):
                continue
            con_ella = bool(re.search(r"(?i)\b(ella|asuka|she|woman|her)\b", str(c.get("escena", ""))))
            try:
                r = qv.revisar(p, refs if con_ella else None)
            except Exception as ex:
                self.log(f"nexus: repaso de {p.name}: {ex!r}"[:200])
                continue
            c["revisado_local"] = time.strftime("%Y-%m-%d")
            cambiado = True
            if not r.get("ok"):
                if len(malos) >= 30:                        # tope por pasada: si salen tantos, que lo mire Dani
                    c.pop("revisado_local", None)
                    break
                dest.mkdir(parents=True, exist_ok=True)
                shutil.move(str(p), str(dest / p.name))
                c["apta"], c["fallo"] = "descartada", "; ".join(r.get("motivos") or [])[:160]
                malos.append(p.name)
            time.sleep(1)                                   # sin acaparar el procesador
        if cambiado:
            self._guardar_indice(CLIPS, ind)
        return malos

    def revisar_fotos_hechas(self, dias: int = 4, maximo: int = 30, avisar: bool = False) -> str:
        """Control de realismo: las fotos creadas en los últimos días y TODAS las referencias de la carpeta de Dani (que
        también traen fotos de IA con fallos: una mano de más, la taza mientras canta). Nada se borra: las creadas
        malas quedan «descartada»; las referencias malas quedan «revisar» (ni se publican ni sirven de base) para que
        Dani decida. Las publicaciones pendientes con esas fotos salen de la cola."""
        import threading
        cerrojo = self.__dict__.setdefault("_cerrojo_realismo", threading.Lock())
        if not cerrojo.acquire(blocking=False):             # una sola revisión a la vez (tope de visión por minuto)
            return "Ya estoy revisando las fotos de Asuka; te aviso al terminar."
        try:
            return self._revisar_fotos(dias, maximo, avisar)
        finally:
            cerrojo.release()

    def _revisar_fotos(self, dias: int, maximo: int, avisar: bool) -> str:
        import datetime
        desde = (datetime.date.today() - datetime.timedelta(days=dias)).isoformat()
        ind = self._indice(REF)
        revisadas = malas = 0
        fallos = []
        for r in reversed(ind):
            if revisadas >= maximo:
                break
            de_dani = "referencia de Dani" in r.get("origen", "")
            if (r.get("realismo_ok") or r.get("fallo_realismo") or r.get("apta") != "publica"
                    or not (REF / r["archivo"]).exists()
                    or (not de_dani and max(r.get("nueva", ""), r.get("fecha", "")) < desde)):
                continue
            if revisadas:
                time.sleep(40)                              # visión gratis de Groq: 8000 tokens/min y cada foto ~2700
            revisadas += 1
            motivo = self._foto_incoherente(REF / r["archivo"], r.get("momento", "") if not de_dani else "")
            if motivo is None:                              # tope del minuto: se espera y se reintenta una vez
                time.sleep(70)
                motivo = self._foto_incoherente(REF / r["archivo"], r.get("momento", "") if not de_dani else "")
            if motivo is None:                              # sigue sin visión: se revisa en otra vuelta
                revisadas -= 1
                break
            if not motivo:
                r["realismo_ok"] = True
                continue
            malas += 1
            r["fallo_realismo"] = motivo
            if de_dani:
                r.update({"apta": "revisar", "base": False})
            else:
                r["apta"] = "descartada"
            fallos.append(f"{r['archivo']}: {motivo}")
            stem = Path(r["archivo"]).stem
            for c in self.e.get("cola", []):
                if c.get("estado") == "pendiente" and c.get("tipo") == "foto" and \
                        Path(c.get("archivo", "")).name.split(".")[0] == stem:
                    c["estado"] = "descartada"
        self._guardar_indice(REF, ind)
        self._guardar()
        if malas:
            self._diario("material", f"Control de realismo: {malas} de {revisadas} fotos apartadas")
        quedan = sum(1 for r in ind if r.get("apta") == "publica" and not r.get("realismo_ok")
                     and "referencia de Dani" in r.get("origen", ""))
        if not revisadas:
            return "No hay fotos de Asuka sin revisar."
        txt = (f"He revisado {revisadas} fotos de Asuka: {malas} apartadas por fallos de realismo"
               + (":\n- " + "\n- ".join(fallos[:12]) if fallos else ".")
               + (f"\nLas de tu carpeta de referencias no las borro: quedan fuera de las publicaciones y de las bases; "
                  "si quieres, bórralas tú." if any("referencia" in f or f.startswith("c") for f in fallos) else "")
               + (f"\nQuedan {quedan} referencias por revisar; sigo poco a poco." if quedan else ""))
        if avisar and malas:
            self.avisar("Asuka: " + txt)
        return txt

    def _foto_mala(self, base: Path, nueva: Path, escena: str = "") -> str:
        """'' si vale; si no, por qué: demasiado oscura, en la nueva no se reconoce a la misma mujer, o tiene fallos de
        realismo (manos de más, objetos sin sentido o mal colocados)."""
        try:                                             # sin IA de visión y sin cupo: lo que se ve con un detector local
            from nexus_calidad_video import revisar_foto
            local = revisar_foto(nueva)
            if local:
                return "; ".join(local)
        except Exception as ex:
            self.log(f"nexus: control local de la foto: {ex!r}"[:160])
        luz = self._luz(nueva)
        if 20 <= luz < 70:                               # antes se tiraba (y se perdía el cupo): ahora se aclara
            try:
                antes, luz = luz, self._aclarar(nueva)
                self.log(f"nexus: foto oscura aclarada ({antes:.0f} → {luz:.0f}/255)")
            except Exception as ex:
                self.log(f"nexus: no he podido aclararla ({ex})")
        if luz < 70:
            return f"demasiado oscura ({luz:.0f}/255)"
        try:                                             # ¿es ella? SFace en local (16/11/2026): sin cupo ni IA
            from nexus_calidad_video import UMBRAL_CARA, parecido_foto
            refs = [base] + [REF / f for f in self.e.get("refs_lynx", self.REFS_LYNX) if (REF / f).exists()]
            p = parecido_foto(nueva, refs)
            if p is None:
                return "no se le ve bien la cara"
            if p < UMBRAL_CARA:
                return f"no se parece lo bastante a ella ({p:.2f})"
        except Exception as ex:
            self.log(f"nexus: control de cara local: {ex!r}"[:160])
        motivo = self._foto_incoherente(nueva, escena)
        if motivo == "":                                 # revisada por la IA de visión y sin fallos
            self.e["qa_ok"] = (self.e.get("qa_ok", []) + [nueva.name])[-400:]
        return motivo or ""                              # None (sin visión): se guarda, pero no sale hasta revisarla

    def _revisada(self, r: dict) -> bool:
        """Solo se publica lo que ha pasado el control de realismo de la IA de visión (16/11/2026); lo que se creó sin
        visión espera a la revisión de cada 15 min. Lo que manda Dani a mano no espera."""
        return bool(r.get("realismo_ok") or r.get("archivo") in set(self.e.get("qa_ok", []))
                    or "Dani" in str(r.get("origen", "")) and "ChatGPT" not in str(r.get("origen", "")))

    def animar_foto(self) -> str:
        """Un clip de 5 s con movimiento a partir de una de sus fotos (Wan en Hugging Face, gratis)."""
        fotos, _ = self._material()
        if not (fotos and self.estudio):
            return "No tengo fotos o el estudio de vídeo."
        f = random.choice(fotos)
        destino = CLIPS / f"wan-{int(time.time())}.mp4"
        CLIPS.mkdir(parents=True, exist_ok=True)
        self.estudio.clip(f"the woman in the photo, {f['escena']}, natural movement, smiles at camera, cinematic",
                          f["ruta"], destino, forzar="wan")
        ind = self._indice(CLIPS)
        ind.append({"archivo": destino.name, "escena": f["escena"], "apta": "publica", "origen": "Wan (sin marca)",
                    "foto": f["archivo"], "fecha": time.strftime("%Y-%m-%d")})
        self._guardar_indice(CLIPS, ind)
        self._diario("material", f"Clip nuevo con Wan a partir de {f['archivo']}", ruta=str(destino))
        return "Clip nuevo hecho a partir de una de sus fotos; entra en los próximos vídeos."

    def video_sjinn(self, tema: str) -> str:
        from nexus_crear import sjinn_video
        b = self.e["id"].get("biblia", {})
        destino = CLIPS / f"sjinn-{int(time.time())}.mp4"
        CLIPS.mkdir(parents=True, exist_ok=True)
        sjinn_video(f"Vertical 9:16 short video for TikTok/Reels, Spanish from Spain. Character: "
                    f"{self.e['id'].get('apariencia_en') or b.get('apariencia_en', '')}. Topic: {tema}. Natural, no "
                    "text overlays, no logos.", destino, log=self.log)
        ind = self._indice(CLIPS)
        ind.append({"archivo": destino.name, "escena": tema[:60], "apta": "publica", "origen": "SJinn",
                    "fecha": time.strftime("%Y-%m-%d")})
        self._guardar_indice(CLIPS, ind)
        self._diario("material", f"Vídeo de SJinn: {tema}", ruta=str(destino))
        return f"Vídeo de SJinn hecho («{tema}»); está en su página y entra en los próximos vídeos."

    # ---------------------------------------------------------------- vigilante (24/12/2026)
    def _reiniciar_athena(self, motivo: str) -> None:
        """Se reinicia sola (como mucho una vez cada 12 h) y avisa a Dani de por qué."""
        if time.time() - self.e.get("vigilante_reinicio_t", 0) < 12 * 3600:
            self.log(f"nexus: vigilante: {motivo} (ya me reinicié hace poco: solo aviso)")
            self.avisar(f"⚠️ Athena: {motivo}. Ya me reinicié hace menos de 12 h; míralo cuando puedas.")
            return
        self.e["vigilante_reinicio_t"] = time.time()
        self._guardar()
        self.log(f"nexus: vigilante: {motivo}; me reinicio")
        self.avisar(f"🔧 Athena: {motivo}. Me reinicio sola para arreglarlo (1-2 minutos).")
        import subprocess
        reiniciar = Path.home() / "jarvis" / "reiniciar.sh"
        if reiniciar.exists():
            subprocess.Popen(["setsid", "nohup", "bash", str(reiniciar)], stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)

    def _vigilante(self) -> None:
        """Cada 20 min: que la rutina siga viva y que lo que toca publicar salga. Si no, se repara (reinicio) y avisa;
        si algo falla 3 veces seguidas, avisa una vez con el motivo."""
        time.sleep(1200)
        while True:
            try:
                ahora = time.time()
                lat = getattr(self, "_latido", ahora)
                if ahora - lat > 120 * 60:                   # (hay pasos largos: vídeos, Kaggle…)
                    self._reiniciar_athena(f"la rutina de publicar lleva {int((ahora - lat) / 60)} min parada")
                hhmm, hoy = time.strftime("%H:%M"), time.strftime("%Y-%m-%d")
                if "11:00" <= hhmm <= "23:40" and self.e.get("auto_publicar", True):
                    redes = set(self.redes_conectadas())
                    limite = time.strftime("%H:%M", time.localtime(ahora - 75 * 60))
                    atascadas = [c for c in self.e.get("cola", []) if c.get("estado") == "pendiente"
                                 and c.get("dia") == hoy and c.get("red") in redes and not c.get("publicando")
                                 and (c.get("hora") or "99") <= limite and self._aprobado(c) and not c.get("error")]
                    pubs = [c.get("publicado_t", "") for c in self.e.get("cola", []) if c.get("estado") == "publicado"]
                    ultima = max(pubs) if pubs else ""
                    hace6 = time.strftime("%Y-%m-%d %H:%M", time.localtime(ahora - 6 * 3600))
                    if atascadas and ultima < hace6:
                        self._reiniciar_athena(f"{len(atascadas)} publicaciones de hoy no salen y no publico nada "
                                               "desde hace más de 6 h")
                avisados = self.e.setdefault("vigilante_avisados", [])
                for c in self.e.get("cola", []):
                    if (c.get("dia") == hoy and c.get("estado") == "pendiente" and c.get("intentos", 0) >= 3
                            and c.get("id") not in avisados):
                        avisados.append(c.get("id"))
                        self.avisar(f"⚠️ Athena: {REDES.get(c['red'], {}).get('nombre', c['red'])} falla 3 veces con "
                                    f"«{c.get('tipo')}» de las {c.get('hora')}: {str(c.get('error', ''))[:160]}")
                del avisados[:-60]
            except Exception as ex:
                self.log(f"nexus: vigilante: {ex!r}"[:200])
            time.sleep(1200)

    # ---------------------------------------------------------------- web de Asuka (29/12/2026)
    def actualizar_web(self) -> str:
        import web_asuka
        if getattr(self, "_web_ocupada", False):
            return "Ya estoy actualizando la web."
        self._web_ocupada = True
        try:
            r = web_asuka.construir(self)
            sub = web_asuka.publicar((self.e.get("web") or {}).get("usuario", ""))
            txt = (f"Web de Asuka: {r['canciones']} canciones ({r['mb']} MB), {r['fotos']} fotos, {r['videos']} vídeos "
                   f"y {r['redes']} redes. {sub[0].upper() + sub[1:]}.")
            self.log("nexus: " + txt)
            self.e["web_ultima"] = time.strftime("%d/%m %H:%M") + " · " + sub
            return txt
        except Exception as ex:
            self.log(f"nexus: web de Asuka: {ex!r}"[:200])
            return f"No he podido actualizar la web ({str(ex)[:120]})."
        finally:
            self._web_ocupada = False

    def _web_admin(self) -> dict:
        """Lo que enseña la pestaña «Web» del panel (comentarios en caché 2 min, para no llamar a Supabase sin parar)."""
        import web_asuka
        cfg = dict(self.e.get("web") or {})
        out = {"usuario": cfg.get("usuario", ""), "lema": cfg.get("lema", ""), "bio": cfg.get("bio", ""),
               "portada": cfg.get("portada", ""), "comentarios_activos": web_asuka.comentarios_activos(),
               "ultima": self.e.get("web_ultima", "")}
        try:
            out["fotos"] = web_asuka.ranking_fotos(self, 24)
        except Exception as ex:
            out["fotos"], out["error_fotos"] = [], str(ex)[:120]
        ocultas = {o.lower() for o in (cfg.get("canciones_ocultas") or [])}
        tit, vistos = [], set()
        for c in sorted(self._indice(NX / "canciones"), key=lambda x: x.get("fecha", ""), reverse=True):
            t = (c.get("titulo") or "").strip()
            if t and t.lower() not in vistos:
                vistos.add(t.lower())
                tit.append({"titulo": t, "fecha": c.get("fecha", ""), "oculta": t.lower() in ocultas})
        out["canciones"] = tit[:200]
        if out["comentarios_activos"]:
            cache = getattr(self, "_web_coms", (0, []))
            if time.time() - cache[0] > 120:
                try:
                    cache = (time.time(), web_asuka.ultimos(40))
                except Exception as ex:
                    cache = (time.time(), [])
                    out["error_coms"] = str(ex)[:120]
                self._web_coms = cache
            out["comentarios"] = cache[1]
        return out

    def accion_web(self, j: dict) -> dict:
        """Botones de la pestaña «Web» (Dani es el administrador): portada, galería, canciones, textos y comentarios."""
        import web_asuka
        cfg = self.e.setdefault("web", {})
        que = j.get("que")
        arch = str(j.get("archivo", ""))
        if que == "portada":
            cfg["portada"] = arch or ""                        # "" = automática (la de más «me gusta»)
        elif que == "fijar":
            l = cfg.setdefault("galeria_fija", [])
            (l.remove(arch) if arch in l else l.append(arch))
        elif que == "ocultar_foto":
            l = cfg.setdefault("fotos_ocultas", [])
            (l.remove(arch) if arch in l else l.append(arch))
            if cfg.get("portada") == arch:
                cfg["portada"] = ""
        elif que == "cancion":
            l = cfg.setdefault("canciones_ocultas", [])
            t = str(j.get("titulo", "")).strip()
            if j.get("ocultar") and t not in l:
                l.append(t)
            elif not j.get("ocultar") and t in l:
                l.remove(t)
        elif que == "textos":
            cfg["lema"] = str(j.get("lema", ""))[:160].strip()
            cfg["bio"] = str(j.get("bio", ""))[:900].strip()
        elif que == "comentario":
            try:
                cid, accion = int(j.get("id")), j.get("accion")
                if accion == "publicar":
                    web_asuka.marcar(cid, "publicado")
                elif accion == "rechazar":
                    web_asuka.marcar(cid, "rechazado", "rechazado por Dani")
                elif accion == "borrar":
                    web_asuka.borrar(cid)
                self._web_coms = (0, [])
                return {"ok": True}
            except Exception as ex:
                return {"ok": False, "error": str(ex)[:160]}
        elif que != "actualizar":
            return {"ok": False, "error": "acción desconocida"}
        self._guardar()
        threading.Thread(target=self.actualizar_web, daemon=True, name="web-asuka").start()
        return {"ok": True, "aviso": "Guardado. La web se actualiza en unos minutos."}

    def _comentarios_rutina(self) -> None:
        """Cada 10 min: modera los comentarios y dedicatorias de la web; lo dudoso, a Dani por Telegram."""
        import web_asuka
        if not web_asuka.comentarios_activos() or time.time() - getattr(self, "_coms_t", 0) < 600:
            return
        self._coms_t = time.time()
        try:
            for c in web_asuka.moderar(self):
                donde = f"en «{c['cancion']}»" if c.get("cancion") else "en el libro de dedicatorias"
                self.avisar(f"💬 Web de Asuka, mensaje dudoso #{c['id']} {donde}:\n«{c.get('texto', '')[:300]}» — "
                            f"{c.get('nombre', '')}{' → ' + c['para'] if c.get('para') else ''}\nMotivo: {c.get('motivo')}\n"
                            f"Responde «nexus, aprueba comentario {c['id']}» o «nexus, borra comentario {c['id']}».")
            if self.e.get("coms_limpieza") != time.strftime("%Y-%m-%d"):
                self.e["coms_limpieza"] = time.strftime("%Y-%m-%d")
                web_asuka.limpiar_rechazados()
            self._web_coms = (0, [])
        except Exception as ex:
            self.log(f"nexus: comentarios de la web: {ex!r}"[:200])

    def _web_rutina(self) -> None:
        """Cada noche (desde las 21:00) rehace y sube la web con lo nuevo: canciones, fotos y vídeos."""
        hoy = time.strftime("%Y-%m-%d")
        if int(time.strftime("%H")) < 21 or self.e.get("web_dia") == hoy:
            return
        self.e["web_dia"] = hoy
        self._guardar()
        threading.Thread(target=self.actualizar_web, daemon=True, name="web-asuka").start()

    # ---------------------------------------------------------------- horas que se ajustan solas (24/12/2026)
    def horas_reel(self) -> list[str]:
        h = self.e.get("horas_reel_auto")
        return h if isinstance(h, list) and len(h) == 2 else list(HORAS_REEL)

    def _ajustar_horas(self) -> None:
        """Una vez por semana: las 2 horas de los reels pasan a las que mejor han funcionado en Instagram (alcance de
        sus reels por hora). Hace falta un mínimo de datos; si no, se quedan las de siempre."""
        if time.time() - self.e.get("horas_ajuste_t", 0) < 7 * 86400:
            return
        self.e["horas_ajuste_t"] = time.time()
        filas = [f for f in self.e.get("rendimiento", []) if f.get("tipo") == "REELS"
                 and str(f.get("hora", "")).isdigit() and f.get("puntos") is not None]
        if len(filas) < 10:
            self._guardar()
            return
        por_hora: dict = {}
        for f in filas:
            h = int(f["hora"])
            if 12 <= h <= 23:
                por_hora.setdefault(h, []).append(float(f["puntos"]))
        orden = sorted(por_hora, key=lambda h: -sum(por_hora[h]) / len(por_hora[h]))
        elegidas = []
        for h in orden:
            if all(abs(h - x) >= 3 for x in elegidas):
                elegidas.append(h)
            if len(elegidas) == 2:
                break
        if len(elegidas) < 2:
            self._guardar()
            return
        nuevas = [f"{h:02d}:{40 if h < 23 else 15:02d}" for h in sorted(elegidas)]
        if nuevas != self.horas_reel():
            self._diario("ajuste", f"Horas de los reels ajustadas a sus datos: {' y '.join(nuevas)} "
                                   f"(antes {' y '.join(self.horas_reel())})")
            self.log(f"nexus: horas de reels ajustadas: {nuevas}")
        self.e["horas_reel_auto"] = nuevas
        self._guardar()

    def _rutina_diaria(self) -> None:
        """Cada día a partir de las 10:00 prepara el plan; cada media hora mira comentarios de YouTube."""
        time.sleep(180)
        while True:
            self._latido = time.time()                      # 24/12: el vigilante mira que esta rutina siga viva
            try:
                hoy = time.strftime("%Y-%m-%d")
                if self._ritmo() and self.e.get("id", {}).get("biblia"):
                    self._ritmo_rutina()                    # 2 fotos (mañana y tarde-noche) y 1 vídeo al día
                if (not self._ritmo() and int(time.strftime("%H")) >= 10 and self.e.get("id", {}).get("biblia")
                        and not any(c.get("dia") == hoy and c.get("plan_auto") for c in self.e.get("cola", []))
                        and not any(c.get("dia") == hoy and c.get("estado") == "pendiente" and c.get("tipo") in ("foto", "historia", "carrusel")
                                    for c in self.e.get("cola", []))):   # un vídeo pendiente de hoy no frena el plan
                    txt = self.plan_del_dia()
                    self.avisar("Asuka: " + txt)
                self.pedir_aprobaciones()
                hechas = self.publicar_pendientes()
                if hechas:
                    self.avisar("Asuka ha publicado: " + " · ".join(hechas))
                if (int(time.strftime("%H")) >= 9 and ((not self._ritmo() and self.e.get("fotos_dia") != hoy)
                                                        or self.e.get("prompts_fotos"))
                        and self.e.get("id", {}).get("biblia")
                        and time.time() - self.e.get("fotos_intento", 0) > 3 * 3600):
                    self.e["fotos_intento"] = time.time()   # 4 fotos al día (antes lo que pidas); sin cupo, en 3 h
                    self._guardar()
                    txt = self.crear_fotos(2 if self._ritmo() or self.e.get("fotos_dia") == hoy else 4)
                    if "He hecho" in txt:
                        self.e["fotos_dia"] = hoy
                        self._guardar()
                if self.ocupado != "xbox":
                    txt = self.clips_xbox()
                    if txt:
                        self.avisar(txt)
                if (self._desde_foto() and self.e.get("modelo_video") != "ltx" and int(time.strftime("%H")) >= 12
                        and self.e.get("clip_wan_dia") != hoy
                        and self.e.get("id", {}).get("biblia") and not self._videos_de_sobra()
                        and time.time() - self.e.get("clip_wan_intento", 0) > 3 * 3600):
                    self.e["clip_wan_intento"] = time.time()   # un clip con movimiento al día; sin cupo, en 3 h
                    self._guardar()
                    txt = self.clip_wan()
                    if txt:
                        self.avisar("Asuka: " + txt)
                self._lora_rutina()
                self._tiktok_rutina()
                self._informe_rutina()
                self._ajustar_horas()
                self._web_rutina()
                self._comentarios_rutina()
                self._fotos_kaggle_rutina()                     # Kaggle primero: son comprobaciones rápidas
                self._canciones_rutina()
                self._asmr_rutina()
                self._videoclip_rutina()
                try:
                    import nexus_videoclip_dibujado                  # 01/01/2027: martes, la canción entera dibujada
                    nexus_videoclip_dibujado.rutina(self)
                except Exception as ex:
                    self.log(f"nexus: videoclip dibujado: {ex!r}"[:200])
                self._reel_rutina()
                self._chatgpt_rutina()
                self._momento_rutina()
                self._enlaces_rutina()
                self._kaggle_rutina()
                if time.time() - self.e.get("referencias_t", 0) > 15 * 60 and not self.ocupado:
                    try:                                        # Dani ordena la carpeta a mano: Athena la sigue sola
                        self.sincronizar_referencias()
                    except Exception as ex:
                        self.log(f"nexus: referencias: {ex!r}"[:200])
                self._exprimir()
                self._musica_de_madrugada()
                self._narrado_rutina()
                if int(time.strftime("%H")) >= 22 and self.e.get("boveda_dia") != time.strftime("%Y-%m-%d"):
                    self.e["boveda_dia"] = time.strftime("%Y-%m-%d")      # la bóveda de Obsidian, cada noche
                    try:
                        import boveda
                        self.log("nexus: " + boveda.exportar())
                    except Exception as ex:
                        self.log(f"nexus: bóveda de Obsidian: {ex!r}"[:200])
                # webs con crédito gratis: una petición al día (de 17 a 21 h) mientras quede crédito en alguna
                hora = int(time.strftime("%H"))
                if self.e.get("webs_manuales", False) and 17 <= hora < 21 and self.e.get("clip_web_dia") != hoy \
                        and self.e.get("id", {}).get("biblia") \
                        and not ((self.e.get("clip_pedido") or {}).get("t", 0) > time.time() - 20 * 3600):
                    self.e["clip_web_dia"] = hoy
                    self._guardar()
                    if int(time.strftime("%j")) % 3 == 0 and self._web_con_credito(None, "habla"):
                        self.avisar("Asuka: " + self.pedir_habla_web("hedra"))
                    elif self._web_con_credito():
                        self.avisar("Asuka: " + self.pedir_clip_web())
                if int(time.strftime("%H")) >= 9 and self.e.get("rendimiento_dia") != hoy:
                    self.e["rendimiento_dia"] = hoy
                    self.actualizar_rendimiento()
                    import datetime as _d
                    ht = (self.e.get("hashtags_tendencia") or {}).get("dia", "")
                    if ht <= (_d.date.today() - _d.timedelta(days=7)).isoformat():
                        import nexus_tendencias
                        if nexus_tendencias.disponible():
                            self.log("nexus: " + self.actualizar_tendencias())
                n = self.leer_comentarios()
                if n:
                    ult = self.e.get("comentarios", [])[-n:]
                    lineas = [f"· {c['autor']} ({c.get('red', 'youtube')}{', privado' if c.get('tipo') == 'privado' else ''}): «{c['texto'][:120]}»"
                              + (f"\n  ✓ contestado sola: {c['respondido']}" if c.get("sola") else
                                 f"\n  → {c['propuesta']}" if c.get("propuesta") else "") for c in ult[-5:]]
                    falta = any(c.get("propuesta") and not c.get("respondido") for c in ult)
                    self.avisar(f"Asuka tiene {n} comentario{'s' if n > 1 else ''} nuevo{'s' if n > 1 else ''}"
                                + (" (los que tienen respuesta propuesta se envían desde su página, botón «Enviar»)"
                                   if falta else "") + ":\n" + "\n".join(lineas))
            except Exception as ex:
                self.log(f"nexus: rutina diaria: {ex!r}")
            for _ in range(6):                    # lo demás cada media hora; publicar, cada 5 minutos (puntual)
                time.sleep(300)
                try:
                    self.pedir_aprobaciones()
                    hechas = self.publicar_pendientes()
                    if hechas:
                        self.avisar("Asuka ha publicado: " + " · ".join(hechas))
                except Exception as ex:
                    self.log(f"nexus: publicar: {ex!r}")

    SESIONES = {"cosplay": "cosplay", "gamer room": "su cuarto gamer", "riverside": "paseo por el río",
                "terrace": "terraceo", "plaza": "Plaza de España", "night": "de noche", "dress": "vestidos"}

    def _carrusel_semanal(self, cola: list, hoy: str, hora: str) -> dict | None:
        """Una vez por semana, un carrusel de Instagram con 3-5 fotos de una misma «sesión» (cosplays, el río…)."""
        import datetime
        hace7 = (datetime.date.today() - datetime.timedelta(days=6)).isoformat()
        if any(c.get("tipo") == "carrusel" and c.get("dia", "") >= hace7 for c in cola + self.e.get("cola", [])):
            return None
        fotos, _ = self._material()
        usadas = set(self.e.get("carrusel_usadas", []))
        grupos = []
        for clave, nombre in self.SESIONES.items():
            g = [f for f in fotos if clave in f.get("escena", "") and f["archivo"] not in usadas
                 and self._luz(f["ruta"]) >= 80]
            if len(g) >= 3:
                grupos.append((nombre, g))
        if not grupos:
            return None
        nombre, g = random.choice(grupos)
        random.shuffle(g)
        g = g[:5]
        b = self.e["id"].get("biblia", {})
        d = self._ia("Devuelve SOLO JSON.", f"{self.e['id'].get('nombre')} ({b.get('resumen', BASE)}) sube a Instagram un "
                     f"carrusel de {len(g)} fotos suyas: {nombre} ({'; '.join(f.get('escena', '') for f in g)}). Caption "
                     "de 1-3 frases que invite a pasar las fotos («¿con cuál os quedáis?»…) + 6 hashtags. Habla solo de lo "
                     "que se ve. JSON: {\"caption\": \"…\"}", max_tokens=300)
        texto = self._humano(d.get("caption", ""), "caption", b.get("tono", ""), 600)
        if not texto:
            return None
        self.e.setdefault("carrusel_usadas", []).extend(f["archivo"] for f in g)
        return {"id": f"{hoy}-carrusel-{int(time.time()) % 100000}", "dia": hoy, "red": "instagram", "tipo": "carrusel",
                "plan_auto": True, "archivo": f"referencias/{g[0]['archivo']}",
                "extra": [f"referencias/{f['archivo']}" for f in g[1:]], "texto": texto, "hora": hora,
                "estado": "pendiente", "titulo": f"Carrusel: {nombre}"}

    def actualizar_rendimiento(self) -> str:
        """Alcance, vistas, guardados y compartidos de cada publicación de Instagram → qué le funciona y a qué hora."""
        import datetime
        from nexus_publicar import rendimiento
        try:
            filas = rendimiento()
        except Exception as ex:
            self.log(f"nexus: estadísticas de publicaciones: {ex!r}"[:200])
            return "No he podido leer las estadísticas de Instagram ahora."
        for f in filas:                                   # la hora de Instagram viene en UTC: a la de España
            try:
                t = datetime.datetime.strptime(f["fecha"], "%Y-%m-%d %H:%M").replace(tzinfo=datetime.timezone.utc)
                f["hora"] = t.astimezone().strftime("%H")
            except ValueError:
                pass
            f["puntos"] = (f.get("reach") or 0) + 3 * (f.get("saved") or 0) + 3 * (f.get("shares") or 0) \
                + 2 * (f.get("comentarios") or 0) + (f.get("me_gusta") or 0)
        self.e["rendimiento"] = filas
        try:                                               # 13/12/2026: también TikTok, Pinterest y Threads (Buffer)
            import nexus_buffer
            if nexus_buffer.tiene_clave():
                self.e["rendimiento_buffer"] = nexus_buffer.metricas()
        except Exception as ex:
            self.log(f"nexus: estadísticas de Buffer: {ex!r}"[:200])
        self._guardar()
        return self.resumen_rendimiento()

    # ---------------------------------------------------------------- informe semanal (1/12/2026)
    def informe_semanal(self) -> str:
        """Lunes por la mañana, a Dani por Telegram: seguidores ganados o perdidos, lo publicado, lo que mejor fue y lo
        que Athena cambia esa semana según los datos."""
        import datetime
        import nexus_publicar as npub
        self.actualizar_rendimiento()
        try:
            p = npub.perfiles()
        except Exception as ex:
            p = {}
            self.log(f"nexus: informe, perfiles: {ex!r}"[:200])
        hist = self.e.setdefault("seguidores_hist", [])
        antes = hist[-1] if hist else {}
        hoy = time.strftime("%Y-%m-%d")
        if p.get("instagram") is not None:
            hist.append({"dia": hoy, **p})
            del hist[:-30]
        def dif(k):
            if p.get(k) is None or antes.get(k) is None:
                return ""
            d_ = p[k] - antes[k]
            return f" ({'+' if d_ >= 0 else ''}{d_} en la semana)"
        hace7 = (datetime.date.today() - datetime.timedelta(days=7)).isoformat()
        cola = [c for c in self.e.get("cola", []) if c.get("dia", "") >= hace7 and c.get("estado") == "publicado"]
        por_red: dict = {}
        for c in cola:
            por_red[c["red"]] = por_red.get(c["red"], 0) + 1
        filas = [f for f in self.e.get("rendimiento", []) if f.get("fecha", "") >= hace7]
        lineas = [f"📊 Informe semanal de Asuka ({hoy})",
                  f"• Instagram: {p.get('instagram', '?')} seguidores{dif('instagram')}; Facebook: "
                  f"{p.get('facebook', '?')}{dif('facebook')}.",
                  "• Publicado en 7 días: " + (", ".join(f"{k} {v}" for k, v in sorted(por_red.items())) or "nada") + "."]
        if filas:
            alc = [f.get("reach") or 0 for f in filas]
            mejor = max(filas, key=lambda f: f.get("puntos", 0))
            lineas.append(f"• Alcance medio en Instagram: {sum(alc) / len(alc):.0f} personas por publicación "
                          f"(máximo {max(alc)}); me gusta en total: {sum(f.get('me_gusta') or 0 for f in filas)}.")
            lineas.append(f"• Lo mejor: «{mejor.get('texto', '')[:70]}» ({mejor.get('tipo', '')}, alcance "
                          f"{mejor.get('reach')}, guardados {mejor.get('saved') or 0}) {mejor.get('url', '')}")
            reels = [f.get("reach") or 0 for f in filas if f.get("tipo") == "REELS"]
            fotos_ = [f.get("reach") or 0 for f in filas if f.get("tipo") != "REELS"]
            if reels and fotos_:
                r_m, f_m = sum(reels) / len(reels), sum(fotos_) / len(fotos_)
                lineas.append(f"• Reels {r_m:.0f} de alcance medio frente a {f_m:.0f} de las fotos y carruseles.")
        mh = self._mejor_hora()
        cambios = []
        if mh is not None:
            cambios.append(f"publico más cerca de las {mh}:00, que es su mejor hora")
        if filas and len(filas) >= 8:
            r_ = [f for f in filas if f.get("tipo") == "REELS"]
            if r_ and sum((f.get("reach") or 0) for f in r_) / len(r_) > 1.5 * max(1, sum((f.get("reach") or 0)
                                                                                       for f in filas) / len(filas)):
                cambios.append("los reels van mejor: priorizo reels y carruseles sobre fotos sueltas")
        if p.get("ig_sigue") and p.get("instagram") and p["ig_sigue"] > p["instagram"] * 1.5:
            cambios.append(f"ojo: sigue a {p['ig_sigue']} y la siguen {p['instagram']}; conviene dejar de seguir "
                           "cuentas que no aportan (eso solo puedes hacerlo tú)")
        if cambios:
            lineas.append("• Esta semana: " + "; ".join(cambios) + ".")
        kg = self.cupo_kaggle()
        lineas.append(f"• GPU de Kaggle usada esta semana: {kg['usadas']:.1f} de {kg['limite']:.0f} h.")
        self.e["informe_dia"] = hoy
        self._guardar()
        return "\n".join(lineas)

    def _informe_rutina(self) -> None:
        try:
            if (time.strftime("%a") != "Mon" or not 10 <= int(time.strftime("%H")) < 14
                    or self.e.get("informe_dia") == time.strftime("%Y-%m-%d")):
                return
            self.avisar(self.informe_semanal())
        except Exception as ex:
            self.log(f"nexus: informe semanal: {ex!r}"[:200])

    # ---------------------------------------------------------------- cupo semanal de Kaggle (1/12/2026)
    LIMITE_KAGGLE_H = 30.0

    def cupo_kaggle(self) -> dict:
        """Horas de GPU de esta semana (desde el sábado 00:00 UTC, cuando Kaggle renueva el cupo), sumadas de los
        trabajos lanzados por Athena: lanzado → recogido."""
        import datetime
        ahora = datetime.datetime.now(datetime.timezone.utc)
        sab = (ahora - datetime.timedelta(days=(ahora.weekday() - 5) % 7)).replace(hour=0, minute=0, second=0,
                                                                                   microsecond=0)
        usos = [u for u in self.e.get("kaggle_usos", []) if u.get("t", 0) >= sab.timestamp()]
        horas = sum(float(u.get("h", 0)) for u in usos)
        return {"usadas": horas, "limite": self.LIMITE_KAGGLE_H, "libres": max(0.0, self.LIMITE_KAGGLE_H - horas),
                "desde": sab.strftime("%Y-%m-%d")}

    def anotar_kaggle(self, que: str, t_ini: float, t_fin: float | None = None) -> None:
        h = max(0.0, ((t_fin or time.time()) - t_ini) / 3600)
        self.e.setdefault("kaggle_usos", []).append({"que": que, "t": t_fin or time.time(), "h": round(h, 2)})
        del self.e["kaggle_usos"][:-200]

    def kaggle_permite(self, que: str, horas: float) -> bool:
        """Prioridades con poco cupo: fotos siempre que quepan; canciones si quedan más de 6 h; el vídeo con su cara
        (Lynx) y lo experimental solo si quedan más de 10 h."""
        libres = self.cupo_kaggle()["libres"]
        reserva = {"fotos": 0.0, "canciones": 6.0, "momento": 10.0, "pruebas": 6.0}.get(que, 8.0)
        return libres - horas >= reserva

    def _mejor_hora(self) -> int | None:
        """La hora (0-23) con mejores resultados en Instagram, si hay datos suficientes (6 publicaciones o más)."""
        filas = [f for f in self.e.get("rendimiento", []) if f.get("reach") is not None and str(f.get("hora", "")).isdigit()]
        if len(filas) < 6:
            return None
        horas: dict = {}
        for f in filas:
            horas.setdefault(int(f["hora"]), []).append(f["puntos"])
        horas = {h: v for h, v in horas.items() if len(v) >= 2} or horas
        return max(horas, key=lambda h: sum(horas[h]) / len(horas[h]))

    def actualizar_tendencias(self) -> str:
        """Una vez por semana: hashtags que suben en TikTok en España (Apify, crédito gratis). Se guardan los que
        encajan con Asuka (gaming, anime, tecnología, deporte, motor, ocio) para usarlos en ideas y textos."""
        import nexus_tendencias
        if not nexus_tendencias.disponible():
            return "Sin clave de Apify: mándamela por Telegram (empieza por «apify_api_»)."
        try:
            filas = nexus_tendencias.tendencias("ES")
        except Exception as ex:
            self.log(f"nexus: tendencias Apify: {ex!r}"[:200])
            return f"Apify no ha devuelto las tendencias ({str(ex)[:120]}); lo intento la semana que viene."
        afines = re.compile(r"(?i)gam|tech|electr|sport|auto|vehic|entertain|movie|music|game|education|apparel|beauty|"
                            r"life|travel|food|pet")
        vistas = {}
        for f in filas:
            clave = f["tag"].lower()
            if clave in vistas:
                continue
            if afines.search(f["industria"]) or f["industria"] in ("", "All Industries"):
                vistas[clave] = f
        mejores = sorted(vistas.values(), key=lambda f: (f["etapa"] != "rising", -int(f["vistas"] or 0)))[:30]
        self.e["hashtags_tendencia"] = {"dia": time.strftime("%Y-%m-%d"),
                                        "tags": [{"tag": f["tag"], "etapa": f["etapa"], "industria": f["industria"]}
                                                 for f in mejores]}
        self._guardar()
        self._diario("ajuste", f"Tendencias de TikTok España: {', '.join('#' + f['tag'] for f in mejores[:10])}")
        return (f"Tendencias de TikTok en España al día ({len(mejores)} hashtags). Las que más suben: "
                + ", ".join("#" + f["tag"] for f in mejores[:8]) + ".")

    def _tiktok_orden(self, texto: str, t: str) -> "Respuesta":
        """Conectar TikTok por la API oficial y elegir cómo sube (6/12/2026)."""
        import nexus_tiktok
        if re.search(r"\bcodigo\b", t):
            m = re.search(r"(https?://\S+|[A-Za-z0-9_\-*!.%]{20,})\s*$", texto.strip())
            try:
                return Respuesta(nexus_tiktok.canjear(m.group(1) if m else ""))
            except Exception as ex:
                return Respuesta(f"No he podido conectar TikTok: {ex}")
        if re.search(r"\b(modo|pon|ponlo|sube)\b.*\bdirecto\b|\bdirecto\b.*\btik ?tok\b", t):
            nexus_tiktok.poner_modo("directo")
            return Respuesta("TikTok en modo directo: publico sola. Si TikTok aún no ha auditado tu app, lo deja en "
                             "«Solo yo» o, si la cuenta es pública, lo mando al borrador de la bandeja.")
        if re.search(r"\bborrador\b", t):
            nexus_tiktok.poner_modo("borrador")
            return Respuesta("TikTok en modo borrador: subo el vídeo a la bandeja de Asuka y te mando el texto; tú "
                             "tocas la notificación y publicas.")
        if re.search(r"\bconecta\w*|enlaza\w*|vincula\w*\b", t):
            if not nexus_tiktok.tiene_app():
                return Respuesta(nexus_tiktok.estado_texto() + " Pasos: developers.tiktok.com → Manage apps → Create "
                                 "app; añade «Login Kit» y «Content Posting API» (con Direct Post); scopes "
                                 "user.info.basic, video.upload y video.publish; redirect URI "
                                 f"{nexus_tiktok.REDIRECCION} ; en Sandbox añade la cuenta de Asuka como Target "
                                 "user. Luego mándame las dos claves.")
            try:
                url = nexus_tiktok.url_permiso()
            except Exception as ex:
                return Respuesta(f"No puedo preparar el permiso de TikTok: {ex}")
            nexus_tiktok.esperar_permiso(self.avisar)
            try:
                import herramientas
                herramientas.abrir_web(url)
            except Exception:
                pass
            return Respuesta("Te he abierto en el portátil la página de permiso de TikTok: entra con la cuenta de "
                             "Asuka y acepta. Si lo haces desde otro aparato, este es el enlace: " + url +
                             " (al final la página no cargará: mándame su dirección con «código de tiktok <dirección>»).")
        return Respuesta(nexus_tiktok.estado_texto())

    def _tema_viral(self) -> str:
        """Un tema de «Top 5» sacado de lo que más se busca hoy en España (Google Trends, sin clave) y de los hashtags
        que suben en TikTok, solo si encaja con Asuka (videojuegos, anime, series, cine, música, tecnología, motor,
        planes, Navidad…). Nada de sucesos, política, desgracias ni personas privadas. «» si hoy no encaja nada."""
        hoy = time.strftime("%Y-%m-%d")
        v = self.e.get("tema_viral") or {}
        malo = re.compile(r"(?i)muert|accident|dana|tempor|elecci|pol[ií]t|juicio|apuest|setup|outfit|ropa|look|"
                          r"sitio|lugar|rincon|habitaci|escritorio")     # las fotos no enseñan eso: no vale para el top
        if v.get("dia") == hoy and not malo.search(v.get("tema", "")):
            return "" if v.get("usado") else v.get("tema", "")
        try:
            import nexus_tendencias
            google = nexus_tendencias.google_es()
        except Exception as ex:
            self.log(f"nexus: Google Trends: {ex!r}"[:200])
            google = []
        tiktok = [t["tag"] for t in (self.e.get("hashtags_tendencia") or {}).get("tags", [])[:20]]
        if not google and not tiktok:
            return ""
        lista = "; ".join(f"{g['tema']} ({g['noticia'][:90]})" for g in google[:20])
        usados = [x.get("tema", "") for x in self.e.get("temas_virales", [])[-15:]]
        d = self._ia("Eliges temas virales para una creadora de contenido. Devuelve SOLO JSON.",
                     f"Creadora: {self.e['id'].get('nombre')}: gamer, anime, Sevilla, gimnasio, tecnología. Lo más "
                     f"buscado HOY en España: {lista or 'sin datos'}. Hashtags que suben en TikTok España: "
                     f"{', '.join('#' + t for t in tiktok) or 'sin datos'}. Ya hechos: {usados}. Elige UNO que encaje "
                     "con ella y conviértelo en un tema de «Mi top 5…» de cosas muy conocidas y reales (p. ej. si es "
                     "tendencia un estreno de un juego → «juegos de esa saga»; si es Navidad → «juegos para jugar en "
                     "Navidad»; si es F1 → «juegos de carreras»). PROHIBIDO: sucesos, muertes, accidentes, catástrofes "
                     "o temporales, política, elecciones, juicios, personas que no sean famosas, apuestas, temas para "
                     "adultos y cosas que haya que ENSEÑAR en imagen (setups, ropa, outfits, sitios, habitaciones): sus "
                     "fotos no salen de eso. Mejor listas de juegos, animes, series, películas, canciones o personajes. "
                     "Si nada encaja, tema vacío. JSON: {\"tema\": \"3-7 palabras o vacío\", "
                     "\"tendencia\": \"la búsqueda o el hashtag del que sale\"}", max_tokens=200) or {}
        tema = str(d.get("tema") or "").strip().strip("«»\"'.")
        tema = re.sub(r"(?i)^mi top ?\d*\s*(de\s+)?", "", tema).strip()
        if len(tema.split()) > 9 or malo.search(tema):
            tema = ""
        self.e["tema_viral"] = {"dia": hoy, "tema": tema, "tendencia": str(d.get("tendencia") or "")[:80]}
        if tema:
            self.e.setdefault("temas_virales", []).append({"dia": hoy, "tema": tema,
                                                          "tendencia": self.e["tema_viral"]["tendencia"]})
            self.e["temas_virales"] = self.e["temas_virales"][-40:]
            self.log(f"nexus: tema viral de hoy: «{tema}» (de {self.e['tema_viral']['tendencia']})")
        self._guardar()
        return tema

    def _tags_tendencia(self) -> str:
        h = self.e.get("hashtags_tendencia") or {}
        if not h.get("tags"):
            return ""
        lista = " ".join("#" + t["tag"] + (" (subiendo)" if t.get("etapa") == "rising" else "") for t in h["tags"][:20])
        return (f" Hashtags en tendencia esta semana en TikTok España: {lista}. Usa uno o dos SOLO si encajan de verdad "
                "con lo que se ve; si no encaja ninguno, ninguno.")

    def resumen_rendimiento(self, para_ia: bool = False) -> str:
        filas = [f for f in self.e.get("rendimiento", []) if f.get("reach") is not None]
        if para_ia:                                         # todo lo que escribe la IA sabe la época y el tiempo
            return (self._resumen_rendimiento(filas, True) + self._resumen_buffer(True) + self._tags_tendencia()
                    + " Época y tiempo de hoy (que encaje lo que escribas): " + self.temporada()["es"])
        return self._resumen_rendimiento(filas, False) + self._resumen_buffer(False)

    def _resumen_buffer(self, para_ia: bool) -> str:
        """Lo mejor y lo peor de cada red que va por Buffer, cuando ya hay 3 publicaciones o más con datos."""
        nombres = {"tiktok": "TikTok", "pinterest": "Pinterest", "threads": "Threads"}
        partes = []
        for red, nom in nombres.items():
            fs = [f for f in self.e.get("rendimiento_buffer", []) if f.get("red") == red and f.get("metricas")]
            if len(fs) < 3:
                continue
            fs.sort(key=lambda f: -f["puntos"])
            vistas = lambda f: int(f["metricas"].get("views") or f["metricas"].get("impressions") or 0)
            if para_ia:
                partes.append(f" En {nom} lo que mejor va: " + " | ".join(f"«{f['texto'][:60]}»" for f in fs[:2])
                              + f"; lo que menos: «{fs[-1]['texto'][:50]}».")
            else:
                media = sum(vistas(f) for f in fs) // len(fs)
                partes.append(f" En {nom} ({len(fs)} publicaciones, {media} vistas de media) lo que mejor va: "
                              f"«{fs[0]['texto'][:50]}» ({vistas(fs[0])} vistas).")
        return "".join(partes)

    def _resumen_rendimiento(self, filas: list, para_ia: bool) -> str:
        if len(filas) < 3:
            return "" if para_ia else ("Aún hay pocas publicaciones para sacar conclusiones; en unos días te digo "
                                       "qué funciona mejor.")
        mejores = sorted(filas, key=lambda f: -f["puntos"])[:3]
        peores = sorted(filas, key=lambda f: f["puntos"])[:2]
        horas: dict = {}
        for f in filas:
            horas.setdefault(f.get("hora", "?"), []).append(f["puntos"])
        hora = max(horas, key=lambda h: sum(horas[h]) / len(horas[h]))
        if para_ia:
            return ("Lo que mejor le ha funcionado en Instagram: " + " | ".join(f"«{f['texto'][:70]}» ({f['tipo']})"
                    for f in mejores) + ". Lo que menos: " + " | ".join(f"«{f['texto'][:50]}»" for f in peores)
                    + f". Mejor hora hasta ahora: las {hora}. Tenlo en cuenta (más de lo que funciona), sin copiar.")
        return ("En Instagram lo que mejor va: " + "; ".join(
            f"«{f['texto'][:50]}» ({f.get('reach', 0)} de alcance, {f.get('saved', 0)} guardados)" for f in mejores)
            + f". La mejor hora hasta ahora, las {hora}.")

    def borrar_de_instagram(self, pista: str) -> str:
        """«nexus, borra de instagram la de akatsuki» → solo si hay una única publicación que encaje."""
        from nexus_publicar import instagram_borrar, instagram_publicaciones
        palabras = [w for w in normalizar(pista).split() if len(w) > 2 and w not in ("del", "las", "los", "que", "una")]
        if not palabras:
            return "Dime qué publicación: una palabra de su texto (por ejemplo «nexus, borra de instagram la de akatsuki»)."
        pubs = instagram_publicaciones(30)
        encajan = [p for p in pubs if all(w in normalizar(p.get("caption") or "") for w in palabras)]
        if not encajan:
            return f"No encuentro ninguna publicación de Instagram con «{pista}»."
        if len(encajan) > 1:
            return ("Hay varias que encajan, dime una palabra más: " + " · ".join(
                f"«{(p.get('caption') or '')[:40]}» ({(p.get('timestamp') or '')[:10]})" for p in encajan[:5]))
        p = encajan[0]
        instagram_borrar(p["id"])
        self._diario("ajuste", f"Borrada de Instagram: {(p.get('caption') or '')[:80]}", url=p.get("permalink", ""))
        return f"Borrada de Instagram: «{(p.get('caption') or '')[:60]}» ({(p.get('timestamp') or '')[:10]})."

    def _musica_de_madrugada(self) -> None:
        """Si a la biblioteca de música le faltan pistas, de 3 a 6 de la mañana se hacen (MusicGen, con prioridad
        mínima). Así sobrevive a un reinicio del portátil."""
        import subprocess
        from nexus_video import ESTILOS, MUSICA
        hoy = time.strftime("%Y-%m-%d")
        if not (3 <= int(time.strftime("%H")) < 6) or self.e.get("musica_intento") == hoy:
            return
        if len(list(MUSICA.glob("*.wav"))) >= 2 * len(ESTILOS):
            return
        guion = next((p for p in (Path.home() / "jarvis/scripts/musica_asuka.py",
                                  Path(__file__).resolve().parent.parent / "scripts/musica_asuka.py") if p.exists()), None)
        if not guion:
            return
        self.e["musica_intento"] = hoy
        self._guardar()
        with open(NX / "musica.log", "a") as log:
            subprocess.Popen(["nice", "-n", "19", sys.executable, str(guion), "--ya"], stdout=log, stderr=log,
                             start_new_session=True)
        self.log("nexus: haciendo la música de fondo que falta (de madrugada)")

    def clips_xbox(self, avisar_vacio: bool = False) -> str:
        """Los clips de Xbox nuevos → vertical para TikTok y Shorts, horizontal para Twitch, con sus textos, a la cola
        (un clip por día). YouTube se publica solo si está conectado; TikTok y Twitch quedan para subir con un clic."""
        import datetime
        from nexus_xbox import buscar, clave, juego, preparar
        vistos = set(self.e.get("xbox_vistos", []))
        nuevos = buscar(NX, vistos)[:6]
        if not nuevos:
            return ("No encuentro clips de Xbox nuevos. Déjalos en Descargas, en un USB enchufado al portátil o "
                    "mándamelos por Telegram con la palabra «xbox».") if avisar_vacio else ""
        b = self.e["id"].get("biblia", {})
        tono = b.get("tono", "")
        dias_ocupados = {c["dia"] for c in self.e.get("cola", []) if c.get("origen") == "xbox"
                         and c.get("estado") == "pendiente"}
        hechos = []
        for p in nuevos:
            self.e.setdefault("xbox_vistos", []).append(clave(p))
            self._guardar()
            nombre_juego = juego(p)
            d = self._ia("Eres community manager de una creadora gamer española. Devuelve SOLO JSON.",
                         f"Creadora: {self.e['id'].get('nombre')}. {b.get('resumen', BASE)} Va a subir un clip suyo "
                         f"jugando a {nombre_juego} (Xbox). Escribe: \"rotulo\" (máx 40 caracteres, lo que pasa o una "
                         "reacción, va encima del vídeo), \"titulo_youtube\" (máx 90, con el nombre del juego), "
                         "\"caption\" (1-2 frases, como lo contaría ella), \"hashtags\" (6: el juego, xbox, gaming y "
                         "otros que se buscan). JSON: {\"rotulo\": …, \"titulo_youtube\": …, \"caption\": …, "
                         "\"hashtags\": […]}", max_tokens=600)
            rotulo = self._humano(d.get("rotulo", nombre_juego), "post", tono, 40)
            caption = self._humano(d.get("caption", ""), "caption", tono, 300)
            tags = " ".join("#" + re.sub(r"\W", "", h.lstrip("#")) for h in (d.get("hashtags") or [])[:6] if h)
            carpeta = NX / "xbox" / f"{time.strftime('%Y%m%d-%H%M%S')}-{re.sub(r'[^a-z0-9]+', '-', nombre_juego.lower())[:30]}"
            try:
                info = preparar(p, carpeta, rotulo)
            except Exception as ex:
                self.log(f"nexus: clip de xbox {p.name}: {ex}")
                continue
            dia = datetime.date.today()
            while dia.isoformat() in dias_ocupados:
                dia += datetime.timedelta(days=1)
            dias_ocupados.add(dia.isoformat())
            texto = f"{caption}\n{tags}".strip()
            rel = carpeta.relative_to(NX)
            base_id = f"xb{int(time.time()) % 1000000}"
            for red, archivo, hora in (("youtube", "vertical.mp4", "18:00"), ("tiktok", "vertical.mp4", "20:00"),
                                       ("twitch", "horizontal.mp4", "21:00")):
                self.e.setdefault("cola", []).append(
                    {"id": f"{base_id}-{red}", "dia": dia.isoformat(), "red": red, "tipo": "video", "origen": "xbox",
                     "archivo": f"{rel}/{archivo}", "texto": texto, "estado": "pendiente", "hora": hora,
                     "titulo": self._humano(d.get("titulo_youtube", nombre_juego), "post", tono, 90)})
            self._guardar()
            self._diario("material", f"Clip de Xbox ({nombre_juego}, {info['duracion']} s) preparado para el "
                                     f"{dia.strftime('%d/%m')}: «{rotulo}»", ruta=str(carpeta / "vertical.mp4"))
            hechos.append(f"{nombre_juego} ({dia.strftime('%d/%m')})")
        if not hechos:
            return "He encontrado clips de Xbox pero no he podido prepararlos; mira el registro." if avisar_vacio else ""
        return (f"Clips de Xbox listos: {', '.join(hechos)}. Uno por día, en vertical para TikTok y Shorts y en "
                "horizontal para Twitch. Están en la página de Asuka, en «Hoy toca», el día que les toca.")

    # ---------------------------------------------------------------- lo que llega por Telegram
    def desde_telegram(self, ruta: Path, pie: str) -> str | None:
        """Una foto o un vídeo con «instagram», «todas», «xbox»… en el texto: se publica. Si no, None (lo de siempre)."""
        from nexus_telegram import EXT_FOTO, EXT_VIDEO, entender
        suf = ruta.suffix.lower()
        es_video = suf in EXT_VIDEO
        if es_video and re.search(r"\bmontaje\b", normalizar(pie or "")):
            return self._toma_montaje(ruta, pie)
        if es_video and re.search(r"\bclip\b", normalizar(pie or "")) and not re.search(r"\bxbox\b", normalizar(pie or "")):
            return self.guardar_clip_recibido(ruta, pie)
        if suf in EXT_FOTO and re.search(r"\b(chat ?gpt|gpt)\b", normalizar(pie or "")):
            return self.guardar_foto_chatgpt(ruta)
        if suf in EXT_FOTO and re.search(r"\bfoto nueva\b|\bnano ?banana\b", normalizar(pie or "")):
            return self.guardar_foto_recibida(ruta, pie)
        if not (es_video or suf in EXT_FOTO):
            return None
        q = entender(pie, es_video)
        if not q:
            return None
        if not q["redes"]:
            return f"Eso no se puede publicar en {', '.join(q['sobran'])}. Dime otra red o «todas»."

        def trabajo():
            try:
                txt = self._publicar_recibido(ruta, q, es_video)
            except Exception as ex:
                self.log(f"nexus: lo de Telegram: {ex!r}")
                txt = f"No he podido prepararlo: {ex}"
            self._diario("athena", txt)
            self.avisar(txt)
        threading.Thread(target=trabajo, daemon=True, name="nexus-telegram").start()
        que = "el clip de Xbox" if q["xbox"] else ("el vídeo" if es_video else "la foto")
        aviso = (f" ({', '.join(q['sobran'])} no admite{'n' if len(q['sobran']) > 1 else ''} este tipo)"
                 if q["sobran"] else "")
        return (f"Recibido {que} para {', '.join(REDES[r]['nombre'] for r in q['redes'])}{aviso}. Lo preparo con su "
                "texto y lo publico; " + ("con vídeo tardo unos minutos. " if es_video else "") + "Te aviso.")

    def _publicar_recibido(self, ruta: Path, q: dict, es_video: bool) -> str:
        from nexus_telegram import LIMITE, copiar, foto_dataurl, fotograma, guardar_foto, marca_tiempo
        b = self.e["id"].get("biblia", {})
        tono = b.get("tono", "")
        carpeta = NX / "subidas" / f"{marca_tiempo()}{'-xbox' if q['xbox'] else ''}"
        carpeta.mkdir(parents=True, exist_ok=True)
        if es_video:
            original = copiar(ruta, carpeta)
            muestra = fotograma(original, carpeta / "muestra.jpg")
        else:
            original = muestra = guardar_foto(ruta, carpeta / "foto.jpg")
        visto = ""
        try:                                          # que el texto hable de lo que se ve
            visto = (getattr(self.cerebro, "ver_rotando", None) or self.cerebro.ver)(foto_dataurl(muestra), "Describe imágenes para una community manager. En español, "
                                     "2 frases, concreto.",
                                     ((f"Es un fotograma de una partida de {q['pista']}. " if q["pista"] else
                                       "Es un fotograma de una partida de videojuego: ¿qué juego parece? ")
                                      + "¿Qué está pasando en la partida? Describe solo lo que se ve; no inventes nombres."
                                      if q["xbox"] else "¿Qué se ve: lugar, ropa, momento, ambiente? Si salen perras, di "
                                      "cuántas y de qué color (la negra y fuego es Jazmín, la blanca con manchas negras es Leia); "
                                      "no nombres a la que no salga. Al final "
                                      "escribe ASUKA:SI si sale una mujer joven pelirroja, o ASUKA:NO si no sale."),
                                     max_tokens=220)
        except Exception as ex:
            self.log(f"nexus: no he podido mirar la imagen: {ex}")
        sale = not re.search(r"ASUKA\s*:\s*NO", visto, re.I)
        visto = re.sub(r"ASUKA\s*:\s*(SI|SÍ|NO)\W*", "", visto, flags=re.I).strip()
        if not visto and not es_video and re.search(r"\b(perr[oa]s?|cuarto|habitacion|coleccion|espada)", q["pista"]):
            sale = False
        redes = q["redes"]
        d = self._ia("Eres community manager de una creadora de contenido española. Devuelve SOLO JSON.",
                     f"Creadora: {self.e['id'].get('nombre')}. {b.get('resumen', BASE)} Regla: {TRANSPARENCIA} "
                     + (("Va a subir un clip suyo jugando a la Xbox"
                         + (f" (el juego y lo que dice ella: «{q['pista']}»; ese es el juego, aunque la descripción "
                            "diga otro)" if q["pista"] else "") + ". Es solo la partida: no salen ni ella ni sus perras, "
                         "así que no las nombres; no inventes nombres de personajes ni de nada que no sepas. ")
                        if q["xbox"] else
                        f"Va a subir {'un vídeo' if es_video else 'una foto'} suya. ")
                     + (f"Se ve: {visto} " if visto else "")
                     + ("Ella NO sale en la foto: es de su mundo (sus perras, su cuarto, sus cosas); habla de eso. "
                        if not (es_video or sale) else "") + (f"Lo que ha dicho ella: {q['pista']}. " if q["pista"] else "")
                     + "Escribe el texto de cada red, distinto en cada una, como lo contaría ella (nada de anuncio ni "
                     "frases hechas, sin muletillas): "
                     + ", ".join(f"{r} (máx {LIMITE[r]} caracteres" + (", con 4-6 hashtags" if r in ("instagram", "tiktok")
                                 else "") + ")" for r in redes)
                     + (". Además \"rotulo\" (máx 38 caracteres, va encima del vídeo: lo que pasa o su reacción)"
                        if es_video else "")
                     + (". Además \"titulo\" (máx 90, título de YouTube/Twitch/Pinterest" + (", con el nombre del juego"
                                                                                           if q["xbox"] else "") + ")")
                     + ". JSON con esas claves.", max_tokens=1500)
        def _plano(v):                                # 17/12: la IA a veces anida {"texto":…, "hashtags":[…]}
            if isinstance(v, dict):
                partes = [_plano(x) for x in v.values()]
                return " ".join(p for p in partes if p).strip()
            if isinstance(v, list):
                return " ".join(("#" + str(x).lstrip("#")) if " " not in str(x) else str(x) for x in v if x)
            return v if isinstance(v, str) else ("" if v is None else str(v))
        d = {k: _plano(v) for k, v in (d or {}).items()} if isinstance(d, dict) else {}
        if es_video or sale:                          # sin perras en la imagen, sin nombrarlas
            nombra = re.compile(r"(?i)\b(jazm[ií]n|leia|mis peques|mis perras|las perras)\b")
            if not nombra.search(visto) and not nombra.search(q["pista"]):
                for k, v in list(d.items()):
                    if isinstance(v, str) and nombra.search(v):
                        d[k] = " ".join(f for f in re.split(r"(?<=[.!?…])\s+", v) if not nombra.search(f)) or v
        rotulo = self._humano(d.get("rotulo", ""), "post", tono, 38) if es_video else ""
        titulo = self._humano(d.get("titulo", "") or q["pista"] or "Nuevo", "post", tono, 90)
        archivos = {}
        if es_video:
            from nexus_xbox import preparar
            preparar(original, carpeta, rotulo, xbox=q["xbox"], maximo=59 if q["xbox"] else 90)
            archivos = {r: f"{carpeta.relative_to(NX)}/{'horizontal' if r == 'twitch' else 'vertical'}.mp4" for r in redes}
        else:
            archivos = {r: f"{carpeta.relative_to(NX)}/foto.jpg" for r in redes}
            carpeta_m = REF if sale else ENTORNO          # y queda como material: suyo o de su mundo
            carpeta_m.mkdir(parents=True, exist_ok=True)
            ind = self._indice(carpeta_m)
            nombre = f"tg{marca_tiempo()}.jpg"
            shutil_copy(original, carpeta_m / nombre)
            ind.append({"archivo": nombre, "apta": "publica", "escena": (q["pista"] or visto)[:80], "origen": "telegram",
                        "descripcion": visto[:200]})
            self._guardar_indice(carpeta_m, ind)
        hoy, ahora = time.strftime("%Y-%m-%d"), time.strftime("%H:%M")
        conectadas = self.redes_conectadas()
        hechas, a_mano, fallos = [], [], []
        for r in [r for r in redes if r not in set(self.e.get("redes_pausadas", ["x"]))]:
            texto = self._humano(d.get(r, "") or titulo, "post" if r in ("x", "facebook") else "caption", tono, LIMITE[r])
            c = {"id": f"tg{int(time.time() * 1000) % 10**9}-{r}", "dia": hoy, "red": r,
                 "tipo": "video" if es_video else "foto", "origen": "xbox" if q["xbox"] else "telegram",
                 "archivo": archivos[r], "texto": texto, "titulo": titulo, "hora": ahora, "estado": "pendiente"}
            self.e.setdefault("cola", []).append(c)
            self._guardar()
            if r in conectadas:
                try:
                    self._publicar(c)
                    hechas.append(f"{REDES[r]['nombre']}: {c.get('url', '')}")
                except Exception as ex:
                    c["error"], c["error_t"] = str(ex)[:200], time.time()
                    self._guardar()
                    fallos.append(f"{REDES[r]['nombre']} ({str(ex)[:80]})")
            else:
                a_mano.append(REDES[r]["nombre"])
        self._diario("material", f"Recibido por Telegram para {', '.join(redes)}" + (f": «{rotulo}»" if rotulo else ""),
                     ruta=str(carpeta / ("vertical.mp4" if es_video else "foto.jpg")))
        partes = []
        if hechas:
            partes.append("Publicado → " + " · ".join(hechas))
        if a_mano:
            partes.append(f"Listo para subir a mano en {', '.join(a_mano)}: en la página de Asuka, «Hoy toca», con "
                          "Descargar y Abrir red (esas redes no dejan publicar desde fuera sin conectarlas)")
        if fallos:
            partes.append("No ha podido publicar en " + ", ".join(fallos))
        return ". ".join(partes) + "."

    def _vigilar_buzon(self) -> None:
        """~/jarvis/nexus/buzon/: lo que manda el PC de Windows con «Enviar a Asuka» (sin límite de tamaño). Cada archivo
        llega con un .txt al lado (las redes y lo que quiera decir); el .txt se manda el último, así que cuando está,
        el archivo ya ha llegado entero."""
        buzon = NX / "buzon"
        hechos = buzon / "hechos"
        time.sleep(60)
        while True:
            try:
                buzon.mkdir(parents=True, exist_ok=True)
                for txt in sorted(buzon.glob("*.txt")):
                    archivo = buzon / txt.stem                 # «video.mp4.txt» → «video.mp4»
                    if not archivo.exists():
                        if time.time() - txt.stat().st_mtime > 3600:
                            txt.unlink(missing_ok=True)
                        continue
                    pie = txt.read_text(encoding="utf-8", errors="ignore").strip() or "todas"
                    hechos.mkdir(exist_ok=True)
                    destino = hechos / f"{time.strftime('%Y%m%d-%H%M%S')}-{archivo.name}"
                    archivo.rename(destino)
                    txt.unlink(missing_ok=True)
                    self.log(f"nexus: del PC llega {archivo.name} para «{pie}»")
                    r = self.desde_telegram(destino, pie if re.search(r"\w", pie) else "todas")
                    if r is None:                              # sin redes reconocibles: a todas las que admitan
                        r = self.desde_telegram(destino, "todas " + pie)
                    if r:
                        self.avisar("💻 " + r)
            except Exception as ex:
                self.log(f"nexus: buzón del PC: {ex!r}")
            time.sleep(20)

    # ---------------------------------------------------------------- vídeos de una sola historia (tomas de Kling…)
    MONTAJES = {   # guiones preparados: la voz de cada toma, en orden
        "paseando a mis peques": [
            "Tarde de parque con mis peques. Jazmín tira de la correa como si llegara tarde a algo.",
            "Leia, en cambio, tiene que oler cada brizna de hierba. Cada una, sin excepción.",
            "Las suelto un rato y desaparecen. Yo detrás, que hoy el gimnasio ya lo llevo hecho.",
            "Al final, banco, sol y dos perras agotadas. Plan perfecto. ¿Y el vuestro?"],
    }

    def _toma_montaje(self, ruta: Path, pie: str) -> str:
        t = normalizar(pie)
        titulo = re.sub(r"^.*?\bmontaje\b\s*(de|del)?\s*", "", t).strip(" .,:") or "sin titulo"
        clave = next((k for k in self.MONTAJES if normalizar(k) in t or t.endswith(normalizar(k))), titulo)
        carpeta = NX / "montajes" / re.sub(r"[^a-z0-9]+", "-", clave)[:40]
        carpeta.mkdir(parents=True, exist_ok=True)
        n = len(list(carpeta.glob("toma*.mp4"))) + 1
        shutil_copy(ruta, carpeta / f"toma{n:02d}.mp4")
        lineas = self.MONTAJES.get(clave) or self.e.get("montajes", {}).get(clave, [])
        self._diario("material", f"Toma {n} para el vídeo «{clave}»", ruta=str(carpeta / f"toma{n:02d}.mp4"))
        if lineas and n >= len(lineas):
            threading.Thread(target=lambda: self.avisar(self.montar_historia(clave)), daemon=True,
                             name="nexus-montaje").start()
            return f"Toma {n} de {len(lineas)} de «{clave}»: están todas. Monto el vídeo con mi voz y te lo mando."
        falta = f" (faltan {len(lineas) - n})" if lineas else ""
        return (f"Guardada la toma {n} de «{clave}»{falta}. Cuando estén todas lo monto sola; o dime "
                f"«nexus, monta {clave}».")

    def montar_historia(self, clave: str) -> str:
        from nexus_video import montar, voz_qwen
        carpeta = NX / "montajes" / re.sub(r"[^a-z0-9]+", "-", clave)[:40]
        tomas = sorted(carpeta.glob("toma*.mp4"))
        if not tomas:
            return f"No tengo tomas para «{clave}»."
        lineas = list(self.MONTAJES.get(clave) or self.e.get("montajes", {}).get(clave, []))
        if len(lineas) < len(tomas):                  # sin guion para alguna toma: lo escribe ella
            b = self.e["id"].get("biblia", {})
            d = self._ia("Eres guionista de vídeos cortos. Devuelve SOLO JSON.",
                         f"Vídeo «{clave}» de {self.e['id'].get('nombre')} ({b.get('tono', '')}), {len(tomas)} tomas de "
                         "5 s. Escribe lo que dice ella en cada una (1-2 frases que se enlacen, español de España, sin "
                         "mencionar la IA). JSON: {\"lineas\": [\"…\"]}", max_tokens=600)
            lineas += (d.get("lineas") or [])[len(lineas):len(tomas)]
        lineas = [self._humano(x, "guion") if i >= len(self.MONTAJES.get(clave, [])) else x
                  for i, x in enumerate(lineas[:len(tomas)])]
        salida_dir = NX / "videos" / time.strftime("%Y%m%d-%H%M%S")
        salida_dir.mkdir(parents=True, exist_ok=True)
        voz = self._voz_asuka()
        escenas = []
        for i, (toma, linea) in enumerate(zip(tomas, lineas)):
            audio = salida_dir / f"voz{i}.wav"
            if voz:
                voz(linea, audio)
            else:
                ref = NX / "voz_ref.wav"
                if not voz_qwen(linea, audio, ref, self.e["id"].get("voz_ref_texto", "")):
                    return "No tengo voz disponible para el montaje ahora mismo."
            escenas.append({"clip": toma, "audio": audio, "texto": linea, "seguido": True, "marca": True})
        nombre = re.sub(r"[^a-z0-9]+", "-", normalizar(clave)).strip("-")[:40] or "historia"
        ruta = montar(escenas, salida_dir, salida_dir / f"{nombre}.mp4", "", self.log)
        caption = self._humano(" ".join(lineas[:2]), "caption", "", 300)
        g = {"titulo": clave.capitalize(), "caption": caption, "hashtags": [], "titulo_youtube": clave.capitalize(),
             "escenas": [{"texto": x} for x in lineas]}
        (salida_dir / "publicacion.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
        v = {"titulo": g["titulo"], "ruta": str(ruta), "carpeta": str(salida_dir),
             "fecha": time.strftime("%Y-%m-%d %H:%M"), "publicado": {}}
        self.e.setdefault("videos", []).append(v)
        self.e["pregunta"] = {"clave": "video_ok", "t": time.time(), "video": len(self.e["videos"]) - 1,
                              "texto": "¿Te gusta el vídeo? Si me dices que sí, queda listo para publicar."}
        self._guardar()
        self._diario("video", f"Vídeo de una historia montado: {v['titulo']}", ruta=v["ruta"], caption=caption)
        try:
            self.enviar_documento(str(ruta), f"{v['titulo']}\n\n{caption}")
        except Exception:
            pass
        return f"Vídeo «{v['titulo']}» montado con mi voz ({len(tomas)} tomas). ¿Te gusta? Si me dices que sí, queda listo para publicar."

    def entregas_hoy(self) -> str:  # (los vídeos de clips solo si video_desde_foto está activo)
        """Lo de hoy en todas las redes: fotos en las que sale ella (sola o con sus peques) y sus clips con movimiento
        real (Kling…) convertidos en Reel/TikTok/Short con su voz, a horas repartidas de la tarde-noche."""
        txt = self.plan_del_dia(forzar=True, solo_ella=True)
        hechos = self.videos_movimiento() if self._desde_foto() else ""
        return txt + (" " + hechos if hechos else "")

    ESTILOS_CLIP = [
        "she turns her head to the camera and smiles, a playful wink",
        "she walks two steps towards the camera with confidence, hair moving, slight handheld camera",
        "she laughs naturally and tucks her hair behind her ear, the camera slowly pushes in",
        "she does a small happy dance move, swaying her hips to music",
        "she flips her long red hair and poses, slow orbit camera around her",
        "she waves hello at the camera, then looks away shyly",
        "she adjusts her glasses and gives a mischievous smile, the camera slowly pulls back",
        "she spins once on the spot, then stops facing the camera",
        "she looks over her shoulder at the camera with a teasing smile, hair swinging",
        "she takes a sip of her drink, lowers it and smiles playfully at the camera",
        "she checks her outfit in the mirror holding her phone, then poses",
        "she bites her lip slightly, pushes her glasses up and laughs",
        "she leans towards the camera on the table, chin on her hand, and winks",
        "she walks past the camera, turns back and blows a kiss",
    ]

    def clip_wan(self, cuantos: int = 3) -> str:
        """Cada día, varios clips cortos con movimiento real (Wan 2.2, gratis, sin marca), cada uno de una foto suya
        distinta y con un movimiento distinto, para que cada red tenga su propio vídeo. Para cuando se acaba el cupo."""
        from nexus_crear import SinCupo, animar_foto
        fotos, _ = self._material()
        usadas = set(self.e.get("fotos_animadas", []))
        buenas = [f for f in fotos if f["archivo"] not in usadas and self._luz(f["ruta"]) >= 90
                  and not re.search(r"\b(dogs?|jazmin|leia|pets?)\b", normalizar(f.get("escena", "")))]
        random.shuffle(buenas)                              # las perras no se animan: Wan las deforma
        buenas.sort(key=lambda f: f.get("nueva", ""), reverse=True)   # las fotos recién creadas, primero
        estilos = random.sample(self.ESTILOS_CLIP, len(self.ESTILOS_CLIP))
        hechos = 0
        # para los vídeos «edit», varios movimientos distintos de la MISMA foto (mismo look y sitio, como en TikTok)
        serie = self.e.get("estilo_video", "edit") == "edit" and bool(buenas)
        lista = [buenas[0]] * cuantos if serie else buenas[:cuantos]
        for i, f in enumerate(lista):
            d = self._ia("Eres directora de vídeo. Devuelve SOLO JSON.",
                         f"Foto de una creadora: {f.get('escena', '')}. Describe EN INGLÉS (máx. 40 palabras) un "
                         f"movimiento natural de 4 segundos para animar esa misma foto, en esta línea: «{estilos[i]}». "
                         "Adáptalo a lo que se ve (si está sentada, no camina). Nada que "
                         "cambie la escena ni añada gente. JSON: {\"movimiento_en\": \"…\"}", max_tokens=200)
            mov = d.get("movimiento_en") or estilos[i]
            CLIPS.mkdir(parents=True, exist_ok=True)
            destino = CLIPS / f"wan-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
            origen = "movimiento Wan 2.2 (sin marca)"
            try:
                if i == 0:                                 # el primero del día, en alta calidad (LTX 2.3, con sonido)
                    try:
                        from nexus_crear import video_alta_calidad
                        video_alta_calidad(f["ruta"], mov, destino, 5, self.log)
                        origen = "movimiento LTX 2.3 alta calidad (sin marca)"
                    except SinCupo:
                        raise
                    except Exception as ex:
                        self.log(f"nexus: LTX 2.3 no ha podido ({str(ex)[:120]}); con Wan")
                        animar_foto(f["ruta"], mov, destino, 4, self.log)
                else:
                    animar_foto(f["ruta"], mov, destino, 4, self.log)
            except SinCupo:
                self.e["cupo_clips"] = time.strftime("%Y-%m-%d")
                break
            except Exception as ex:
                self.log(f"nexus: Wan no ha podido animar la foto: {ex}")
                break
            ind = self._indice(CLIPS)
            ind.append({"archivo": destino.name, "escena": f.get("escena", ""), "apta": f.get("apta", "publica"),
                        "origen": origen, "foto": f["archivo"], "movimiento": mov,
                        "fecha": time.strftime("%Y-%m-%d")})
            self._guardar_indice(CLIPS, ind)
            if f["archivo"] not in self.e.setdefault("fotos_animadas", []):
                self.e["fotos_animadas"].append(f["archivo"])
            self.e["clip_wan_dia"] = time.strftime("%Y-%m-%d")
            self._guardar()
            self._diario("material", f"Clip con movimiento hecho por Athena a partir de {f['archivo']}", ruta=str(destino))
            hechos += 1
        if hechos and self._videos_de_sobra():
            return f"{hechos} clip{'s' if hechos > 1 else ''} nuevo{'s' if hechos > 1 else ''} a la reserva de Asuka."
        return self.videos_movimiento(maximo=hechos) if hechos else ""

    # ------------------------------------------------------------ vídeos narrados (MoneyPrinterTurbo)
    HORA_NARR = {"tiktok": "14:00", "youtube": "14:15", "instagram": "18:30", "facebook": "18:45"}

    def video_narrado(self, tema: str = "", publicar: bool = True) -> str:
        """Formato largo (25-40 s): ella cuenta algo suyo con su voz. Empieza con un clip suyo (el gancho) y sigue con
        metraje real que encaja con lo que dice, buscado y cortado por MoneyPrinterTurbo; subtítulos karaoke y música."""
        import datetime
        import nexus_mpt
        from nexus_video import montar, duracion
        if not nexus_mpt.disponible():
            return "MoneyPrinterTurbo no está instalado en el portátil."
        voz = self._voz_asuka()
        if voz is None:
            return "No hago el vídeo narrado: no tengo su voz entrenada a mano."
        fuente = next(iter(nexus_mpt.fuentes_con_clave()), "")
        # material local: sus vídeos del entorno y sus clips SIN marca de agua (MoneyPrinterTurbo recorta a vertical, y
        # una marca de un servicio gratis no se recorta nunca)
        locales = sorted(ENTORNO.glob("*.mp4")) + [CLIPS / c["archivo"] for c in self._indice(CLIPS)
                                                   if "sin marca" in normalizar(c.get("origen", ""))
                                                   and (CLIPS / c["archivo"]).exists()
                                                   and c.get("apta", "publica") == "publica"]
        if not fuente and len(locales) < (3 if publicar else 2):     # la prueba vale con menos (no se publica)
            return ("Para los vídeos narrados con metraje real necesito una clave gratis de Pexels (pexels.com/api → "
                    "Your API Key). Mándamela por Telegram así: «clave de pexels» y la clave.")
        clips = [c for c in self._indice(CLIPS) if (CLIPS / c["archivo"]).exists() and not c.get("frase")
                 and c.get("apta", "publica") == "publica" and "sin marca" in normalizar(c.get("origen", ""))
                 and not _apaisado(CLIPS / c["archivo"])]
        if not clips:
            return "No tengo clips suyos sin marca para empezar el vídeo."
        usados = self.e.get("ganchos_usados", [])
        clips.sort(key=lambda c: usados.count(c["archivo"]) + random.random())
        gancho_clip = clips[0]
        b = self.e["id"].get("biblia", {})
        pilares = [p.get("tema", str(p)) if isinstance(p, dict) else str(p) for p in b.get("pilares", [])]
        recientes = [x.get("tema", "") for x in self.e.get("narrados", [])[-12:]]
        d = self._ia("Eres guionista de vídeos cortos narrados. Devuelve SOLO JSON.",
                     f"Creadora: {self.e['id'].get('nombre')} ({b.get('resumen', BASE)}). Temas suyos: "
                     f"{', '.join(pilares) or 'gaming, anime, gimnasio, Sevilla'}. "
                     + (f"Tema pedido: {tema}. " if tema else f"Elige un tema suyo distinto de estos: {recientes}. ")
                     + "Escribe un vídeo de 25 a 35 segundos que cuenta ELLA en primera persona, español de España, "
                     f"coloquial y natural. {HABLA} {CRECIMIENTO} Campos: \"gancho\" (la primera frase, de 6 a 11 palabras, que enganche), \"resto\" (60 a "
                     "85 palabras: su experiencia, sus trucos, su top o su opinión; nada de cifras ni datos que puedan ser "
                     "falsos; sin mencionar la IA; no nombres a sus perras), \"terminos\" (6 búsquedas EN INGLÉS de "
                     "metraje de stock en el orden del guion: objetos, lugares, ambientes; 2-3 palabras cada una), "
                     "\"tema\" (3-5 palabras), \"caption\" (1-2 frases) y \"hashtags\" (5). JSON.",
                     max_tokens=700) or {}
        def pulir(original: str) -> str:
            # el humanizador a veces contesta («Claro, te cuento…») o alarga: entonces se queda el original
            h = self._humano(original, "guion")
            n0, n1 = len(original.split()), len(h.split())
            return h if h and 0.6 * n0 <= n1 <= 1.4 * n0 + 2 and not re.match(r"(?i)\W*(claro|vale|aqu[ií] tienes)\b", h) \
                else original
        gancho = pulir(str(d.get("gancho", "")).strip())
        if len(gancho.split()) > 14:                     # el gancho cabe en su clip (≈4 s): la primera frase, corta
            gancho = re.split(r"(?<=[.!?…])\s+", gancho)[0]
            if len(gancho.split()) > 14:
                gancho = " ".join(gancho.split()[:12]).rstrip(",;:")
        resto = self._sin_peques(pulir(str(d.get("resto", "")).strip()))
        terminos = [str(t) for t in (d.get("terminos") or []) if str(t).strip()]
        if not gancho or len(resto.split()) < 25 or (fuente and len(terminos) < 3):
            return "La IA no me ha dado un guion decente para el vídeo narrado; lo intento más tarde."
        gancho = gancho.rstrip(" ,;") + ("" if gancho[-1:] in ".!?…" else ".")
        carpeta = NX / "videos" / f"{time.strftime('%Y%m%d-%H%M%S')}-narrado"
        carpeta.mkdir(parents=True, exist_ok=True)
        voz(gancho, carpeta / "voz0.wav")
        voz(resto, carpeta / "voz1.wav")
        del voz                                          # la voz cargada ocupa memoria: fuera antes del metraje
        import gc
        gc.collect()
        broll = carpeta / "metraje.mp4"
        try:
            nexus_mpt.metraje(resto, terminos, carpeta / "voz1.wav", broll, fuente or "local",
                              [p for p in locales if p.name != gancho_clip["archivo"]], log=self.log)
        except Exception as ex:
            self.log(f"nexus: MoneyPrinterTurbo: {str(ex)[:300]}")
            return f"MoneyPrinterTurbo no ha podido montar el metraje: {str(ex)[:160]}"
        ruta = montar([{"clip": CLIPS / gancho_clip["archivo"], "audio": carpeta / "voz0.wav", "texto": gancho,
                        "seguido": True},
                       {"clip": broll, "audio": carpeta / "voz1.wav", "texto": resto, "seguido": True, "propio": True}],
                      carpeta, carpeta / "narrado.mp4", "", self.log)
        texto = (self._humano(d.get("caption", ""), "caption", "", 280) + "\n"
                 + " ".join("#" + re.sub(r"\W", "", str(h).lstrip("#")) for h in (d.get("hashtags") or [])[:5])).strip()
        (carpeta / "metraje.mp4").unlink(missing_ok=True)
        if not publicar:                                 # de prueba: a Telegram para verlo, sin ponerlo en la cola
            self.enviar_documento(str(ruta), f"Prueba de vídeo narrado: «{gancho}»\n\n{texto}")
            return (f"Vídeo narrado de prueba listo ({duracion(ruta):.0f} s, metraje de "
                    f"{fuente.capitalize() if fuente else 'sus propios clips'}); te lo he mandado por Telegram. No lo "
                    "he puesto en la cola.")
        # cada narrado a dos redes (alternando TikTok+Shorts e Instagram+Facebook), uno por red y día como mucho;
        # con el ritmo diario, el vídeo del día en las cuatro
        giro = self.e.get("narr_giro", 0)
        destinos = [("tiktok", "youtube"), ("instagram", "facebook")][giro % 2]
        if self._ritmo():
            self._programar_video(ruta, texto, gancho, "narrado")
            destinos = ("tiktok", "instagram", "facebook", "youtube")
        for red in ([] if self._ritmo() else destinos):
            hora = self.HORA_NARR[red]
            ya = {c2["dia"] for c2 in self.e.get("cola", []) if c2.get("origen") == "narrado"
                  and c2.get("red") == red and c2.get("estado") in ("pendiente", "publicado")}
            dia = datetime.date.today()
            while dia.isoformat() in ya or (dia == datetime.date.today() and time.strftime("%H:%M") > hora):
                dia += datetime.timedelta(days=1)
            self.e.setdefault("cola", []).append(
                {"id": f"nar{int(time.time()) % 100000}-{red}", "dia": dia.isoformat(), "red": red, "tipo": "video",
                 "origen": "narrado", "archivo": str(ruta.relative_to(NX)), "texto": self._texto_por_red(texto, red),
                 "titulo": gancho[:90], "hora": hora, "estado": "pendiente"})
        self.e["narr_giro"] = giro + 1
        self.e["narrado_dia"] = time.strftime("%Y-%m-%d")
        self.e["ganchos_usados"] = (usados + [gancho_clip["archivo"]])[-40:]
        self.e["narrados"] = (self.e.get("narrados", []) + [{"tema": d.get("tema", tema), "fecha": time.strftime(
            "%Y-%m-%d"), "fuente": fuente or "local", "archivo": str(ruta.relative_to(NX))}])[-60:]
        self._guardar()
        self._diario("video", f"Vídeo narrado ({fuente or 'sus clips'}): «{gancho}»", ruta=str(ruta), caption=texto)
        return (f"Vídeo narrado listo ({duracion(ruta):.0f} s, metraje de "
                f"{fuente.capitalize() if fuente else 'sus propios clips'}): «{gancho}». Va a "
                f"{' y '.join(REDES[r]['nombre'] for r in destinos)}.")

    # ------------------------------------------------------------ Kaggle (GPU gratis, 30 h a la semana)
    def clips_kaggle(self, cuantos: int = 8) -> str:
        """Lote semanal en Kaggle: varias fotos suyas, cada una con su movimiento, en Wan 2.2 5B sin marca."""
        import nexus_kaggle
        if not nexus_kaggle.disponible():
            return ("Para usar la GPU gratis de Kaggle mándame por Telegram el archivo kaggle.json (Kaggle → Settings → "
                    "API → «Legacy API Credentials» → «Create Legacy API Key»). Lo guardo yo sin enseñarlo. La cuenta tiene "
                    "que tener el móvil verificado para poder usar GPU.")
        ka = self.e.get("kaggle") or {}
        if ka.get("estado") in ("lanzado", "running", "queued"):
            return "Ya hay un lote corriendo en Kaggle; te aviso cuando termine."
        if self.e.get("modelo_video") == "ltx":
            return self.clips_ltx()
        fotos, _ = self._material()
        usadas = set(self.e.get("fotos_animadas", []))
        buenas = [f for f in fotos if f["archivo"] not in usadas and self._luz(f["ruta"]) >= 90] or \
                 [f for f in fotos if self._luz(f["ruta"]) >= 90]
        random.shuffle(buenas)
        if not buenas:
            return "No tengo fotos buenas para animar."
        estilos = random.sample(self.ESTILOS_CLIP, len(self.ESTILOS_CLIP))
        trabajos = []
        for i, f in enumerate(buenas[:cuantos]):
            d = self._ia("Eres directora de vídeo. Devuelve SOLO JSON.",
                         f"Foto de una creadora: {f.get('escena', '')}. Describe EN INGLÉS (máx. 50 palabras) un "
                         f"movimiento natural de 5 segundos para animar esa misma foto, en esta línea: "
                         f"«{estilos[i % len(estilos)]}». Adáptalo a lo que se ve. Nada que cambie la escena ni añada "
                         "gente. JSON: {\"movimiento_en\": \"…\"}", max_tokens=200)
            trabajos.append({"nombre": f"k{i + 1}", "foto": f["ruta"], "archivo": f["archivo"],
                             "escena": f.get("escena", ""), "apta": f.get("apta", "publica"),
                             "prompt": d.get("movimiento_en") or estilos[i % len(estilos)]})
        try:
            nexus_kaggle.lanzar(trabajos)
        except Exception as ex:
            self.log(f"nexus: Kaggle no ha arrancado: {str(ex)[:300]}")
            return f"Kaggle no ha arrancado: {str(ex)[:200]}"
        self.e["kaggle"] = {"estado": "lanzado", "t": time.time(), "dia": time.strftime("%Y-%m-%d"),
                            "trabajos": [{k: (str(v) if k == "foto" else v) for k, v in t.items()} for t in trabajos]}
        self._guardar()
        self._diario("material", f"Lote de {len(trabajos)} clips lanzado en la GPU de Kaggle")
        return (f"Lanzado en Kaggle un lote de {len(trabajos)} clips con movimiento (Wan 2.2, sin marca). Tarda entre "
                "media hora y un par de horas; cuando acabe me los bajo y te aviso.")

    OBJETOS_CLIP = (r"bag|bolso|handbag|backpack|mochila|phone|m[oó]vil|cup|taza|mug|coffee|caf[eé]|controller|mando|"
                    r"gamepad|book|libro|glass|copa|vaso|bottle|botella|holding|sujeta|hands?\b|manos?\b|keyboard|"
                    r"teclado|headphones|auriculares|umbrella|paraguas|food|comida|plate|plato|camera|c[aá]mara")

    def clips_ltx(self, cuantos: int = 4) -> str:
        """16/12/2026: vídeo habitual de Asuka con LTX-Video 0.9.8 destilado en Kaggle (Wan2GP): 4 clips de 5 s por noche
        desde primeros planos del LoRA SIN objetos ni manos (lo que el vídeo estropea: tazas que flotan, bolsos que
        cambian). Cada clip pasa el control de cara y objetos: los buenos se usan solos en vídeos e historias."""
        import nexus_kaggle
        if not self.kaggle_permite("clips", 0.7):
            return "Poco cupo de Kaggle esta semana: los clips de LTX esperan al sábado."
        usadas = set(self.e.get("fotos_animadas", []))
        base = [x for x in self._indice(REF) if "LoRA" in str(x.get("origen", "")) and x.get("apta") == "publica"
                and self._revisada(x) and (REF / x["archivo"]).exists() and x["archivo"] not in usadas
                and self._de_temporada(x) and not re.search(self.OBJETOS_CLIP, str(x.get("escena", "")).lower())]
        cerca = [x for x in base if x.get("encuadre") == "cerca"
                 or re.search(r"close.?up|portrait|primer plano|retrato|headshot", str(x.get("escena", "")).lower())]
        cand = cerca if len(cerca) >= 2 else base
        if len(cand) < 2:
            return "No hay fotos nuevas del LoRA en primer plano y sin objetos para animar; espero al próximo lote."
        suaves = ["she slowly blinks and gives a soft natural smile, her hair moves slightly in a light breeze, the "
                  "camera stays still", "very slow camera push-in toward her face, she breathes calmly and looks at "
                  "the camera", "she turns her head slightly toward the camera and smiles, gentle breeze in her hair",
                  "slow handheld camera drift to the side, she keeps looking at the camera with a calm smile",
                  "she laughs softly and looks away for a second, then back at the camera",
                  # 16/12/2026: los dos de Dani, adaptados a imagen-a-vídeo (la luz es la de la foto)
                  "cinematic slow motion, slow camera push-in, she looks at the camera with a confident playful smile, "
                  "her hair moves gently as if in a soft breeze, fluid natural movement, high-end music video look, "
                  "same lighting as the photo",
                  "extreme close-up feel, the camera stays steady on her eyes and lips, she gently bites her lower "
                  "lip and then looks straight into the camera with intensity, real eyelashes, natural lip shine, "
                  "visible skin pores, warm cinematic colour grading, same lighting as the photo"]
        trabajos = []
        for i, f in enumerate(random.sample(cand, min(cuantos, len(cand)))):
            trabajos.append({"nombre": f"l{i + 1}", "foto": str(REF / f["archivo"]), "archivo": f["archivo"],
                             "modelo": "ltx", "fotogramas": 121, "escena": f.get("escena", ""), "apta": "revisar",
                             "prompt": suaves[i % len(suaves)] + ". Photorealistic, no new objects, no hands in "
                                       "frame, same face, same clothes."})
        try:
            nexus_kaggle.lanzar(trabajos)
        except Exception as ex:
            return f"Kaggle no ha aceptado los clips de LTX: {str(ex)[:200]}"
        self.e["kaggle"] = {"estado": "lanzado", "t": time.time(), "dia": time.strftime("%Y-%m-%d"), "ltx": True,
                            "trabajos": trabajos}
        self._guardar()
        self._diario("material", f"{len(trabajos)} clips de LTX-Video lanzados en Kaggle")
        return (f"{len(trabajos)} clips de 5 s con LTX-Video en marcha en Kaggle (primeros planos sin objetos). Los que "
                "pasen el control de cara y objetos se usan solos en sus vídeos.")

    def clips_sky_prueba(self, cuantos: int = 3) -> str:
        """SkyReels V2 (Diffusion Forcing 1.3B, en Wan2GP): clips más largos (~10 s) desde una foto del LoRA. Prueba
        controlada igual que la de Wan: control de cara y objetos y a Dani para que decida."""
        return self.clips_lora_prueba(min(cuantos, 2), modelo="sky")        # ~45 min por clip en la T4

    def clips_lora_prueba(self, cuantos: int = 4, modelo: str = "wan") -> str:
        """1/12/2026, prueba controlada: animar fotos del LoRA (primeros planos limpios, sin manos ni objetos, que es
        lo que el vídeo estropeaba) con Wan 2.2 en Kaggle, movimientos muy suaves. Los clips pasan el control de cara y
        objetos y se le mandan a Dani para que decida; no se publican solos."""
        import nexus_kaggle
        if not nexus_kaggle.disponible():
            return "Sin llave de Kaggle."
        ka = self.e.get("kaggle") or {}
        if ka.get("estado") in ("lanzado", "running", "queued"):
            return "Ya hay un lote de clips corriendo en Kaggle."
        if not self.kaggle_permite("pruebas", 2.5 if modelo == "sky" else 1.5):
            return "No queda cupo de Kaggle suficiente esta semana para la prueba; la hago cuando se renueve (sábado)."
        cand = [x for x in self._indice(REF) if "LoRA" in str(x.get("origen", "")) and x.get("apta") == "publica"
                and self._revisada(x) and (REF / x["archivo"]).exists() and x.get("encuadre", "cerca") == "cerca"]
        if len(cand) < 2:
            return "Aún no hay suficientes fotos del LoRA revisadas para la prueba de vídeo."
        suaves = ["she slowly blinks and gives a soft natural smile, her hair moves slightly in a light breeze, the "
                  "camera stays still",
                  "very slow camera push-in toward her face, she breathes calmly and looks at the camera, subtle "
                  "natural movement only",
                  "she turns her head slightly toward the camera and smiles, gentle breeze in her hair, nothing else "
                  "moves", "slow handheld camera drift to the side, she keeps looking at the camera with a calm smile"]
        trabajos = []
        for i, f in enumerate(random.sample(cand, min(cuantos, len(cand)))):
            trabajos.append({"nombre": f"{ {'sky': 's', 'ltx': 'l'}.get(modelo, 'p') }{i + 1}", "foto": str(REF / f["archivo"]),
                             "archivo": f["archivo"], "modelo": modelo,
                             **({"fotogramas": 97} if modelo in ("sky", "ltx") else {}),
                             "escena": f.get("escena", ""), "apta": "revisar",
                             "prompt": suaves[i % len(suaves)] + ". Photorealistic, no new objects, no hands in "
                                       "frame, same face."})
        try:
            nexus_kaggle.lanzar(trabajos)
        except Exception as ex:
            return f"Kaggle no ha aceptado la prueba: {str(ex)[:200]}"
        self.e["kaggle"] = {"estado": "lanzado", "t": time.time(), "dia": time.strftime("%Y-%m-%d"),
                            "prueba_lora": True, "trabajos": trabajos}
        self._guardar()
        if modelo == "ltx":
            return (f"Prueba de LTX-Video lanzada en Kaggle: {len(trabajos)} clips de ~4 s animando primeros planos "
                    "del LoRA con movimientos suaves. Pasan el control de cara y objetos y te mando los buenos para que "
                    "decidas; no se publica nada solo.")
        if modelo == "sky":
            return (f"Prueba de SkyReels lanzada en Kaggle: {len(trabajos)} clips de ~6 s animando fotos del LoRA con "
                    "movimientos suaves. Pasan el control de cara y objetos y te mando los buenos para que decidas.")
        return (f"Prueba lanzada en Kaggle: {len(trabajos)} clips de 5 s animando fotos del LoRA con movimientos muy "
                "suaves. Pasan el control de cara y objetos y te mando los que salgan bien para que decidas.")

    def _desde_foto(self) -> bool:
        """Vídeos animando una foto (Wan/LTX: los «edit»). Apagados el 15/11/2026: Dani vio tazas que flotan y se
        convierten en móviles, y objetos que desaparecen (el modelo no entiende lo que sujeta). Los vídeos de ella
        salen ahora de Lynx (escenas sin objetos en las manos) y de los reels en 3D de sus fotos."""
        # 16/12/2026: Dani elige LTX-Video (Kaggle) como generador habitual: primeros planos sin objetos y control
        return bool(self.e.get("video_desde_foto", False)) or self.e.get("modelo_video") == "ltx"

    def _kaggle_rutina(self) -> None:
        """Una vez por semana lanza el lote; mientras corre, mira cada media hora y al acabar se baja los clips."""
        try:
            import nexus_kaggle
            if not nexus_kaggle.disponible() or not self.e.get("id", {}).get("biblia"):
                return
            ka = self.e.get("kaggle") or {}
            if ka.get("estado") in ("lanzado", "running", "queued"):
                st = nexus_kaggle.estado()
                if st in ("running", "queued"):
                    if st != ka["estado"]:
                        ka["estado"] = st
                        self._guardar()
                    if time.time() - ka.get("t", 0) < 11 * 3600:
                        return
                self.avisar("Asuka: " + self._kaggle_recoger(st))
            elif self._desde_foto() and self.e.get("kaggle_auto", True) and all((self.e.get(k) or {}).get("estado") not in (
                    "lanzado", "running", "queued") for k in ("fotos_kaggle", "momento")) and time.time() - ka.get("t", 0) > (
                    (44 if self.e.get("momento_auto", True) else 20) * 3600   # con Lynx a diario: Wan, día sí y día no
                    if self.e.get("exprimir", True) else 6.5 * 86400) \
                    and 1 <= int(time.strftime("%H")) < 7 and time.time() - self.e.get("kaggle_intento", 0) > 86400:
                self.e["kaggle_intento"] = time.time()
                self._guardar()
                self.avisar("Asuka: " + self.clips_kaggle())
        except Exception as ex:
            self.log(f"nexus: Kaggle: {ex!r}"[:300])

    def _narrado_rutina(self) -> None:
        import datetime
        try:
            import nexus_mpt
            if not nexus_mpt.disponible() or not self.e.get("id", {}).get("biblia") or self.ocupado \
                    or self._videos_de_sobra() or not self.e.get("narrado_auto", False):
                return                                  # parado el 14/11/2026: a Dani no le convence la calidad
            ultimo = self.e.get("narrado_dia", "2000-01-01")
            if (datetime.date.today() - datetime.date.fromisoformat(ultimo)).days < (1 if nexus_mpt.GRANDE else 2):
                return                                  # con 16 GB, uno cada noche; con 6,5 GB, uno cada dos
            if not (1 <= int(time.strftime("%H")) < 3) or time.time() - self.e.get("narrado_intento", 0) < 20 * 3600:
                return
            self.e["narrado_intento"] = time.time()
            self._guardar()
            txt = self.video_narrado()
            if txt.startswith("Vídeo narrado listo") or "clave gratis de Pexels" in txt:
                if "clave" not in txt or not self.e.get("aviso_pexels"):
                    self.avisar("Asuka: " + txt)
                if "clave" in txt:
                    self.e["aviso_pexels"] = True
                    self._guardar()
            else:
                self.log(f"nexus: narrado: {txt[:200]}")
        except Exception as ex:
            self.log(f"nexus: narrado: {ex!r}"[:300])

    # ------------------------------------------------------------ canciones (ACE-Step en Kaggle)
    def _escribir_cancion(self, genero: str = "", tema: str = "") -> dict:
        """Letra y estilo con la fórmula: un estilo + un tema, sin repetir los de las dos últimas canciones."""
        hist = self.e.get("canciones_hist", [])
        fi = self.fiesta()                                  # 24/12/2026: en su época, canciones de la fiesta
        if fi and fi["musica"] and not genero and not tema:
            usados_f = [h.get("genero") for h in hist[-4:]]
            genero = next((g for g in fi["musica"] if g in GENEROS and g not in usados_f),
                          fi["musica"][0] if fi["musica"][0] in GENEROS else "")
            tema = "fiesta: " + fi["tema"]
        # 27/11/2026: variedad de verdad: el estilo que lleve más tiempo sin salir (los nuevos primero) y un tema nuevo
        # 01/01/2027 (prompt de Dani): primero el MODO de la época, sin repetir el de la canción anterior; el estilo,
        # dentro de ese modo
        import nexus_letrista
        usados_g = [h.get("genero") for h in hist[-16:]]
        modo = nexus_letrista.modo_de(genero) if genero else nexus_letrista.elegir_modo(hist)
        if not genero:
            del_modo = [x for x in nexus_letrista.MODOS[modo]["generos"] if x in GENEROS_NORMALES]
            if del_modo:
                genero = min(del_modo, key=lambda x: (usados_g.count(x),
                                                      -max((i for i, y in enumerate(usados_g) if y == x), default=-1)))
        if not genero:
            nunca = [g for g in GENEROS_NORMALES if g not in usados_g]
            genero = random.choice(nunca) if nunca else min(GENEROS_NORMALES, key=lambda g: (
                usados_g.count(g), -max((i for i, x in enumerate(usados_g) if x == g), default=-1)))
        usados_t = {h.get("tema") for h in hist[-len(TEMAS) + 1:]}
        # 30/11/2026: canciones «de personaje» (cantada por un personaje de anime o videojuego). 01/01/2027: 3 de cada
        # 10; otras 3-4, de la época de hoy en España (el motor de calendario del prompt de Dani)
        azar = random.random()
        if not tema and 0.3 <= azar < 0.65:
            tema = "temporada de hoy"
        if not tema and azar < 0.3:                   # (en fiesta, el tema ya viene puesto)
            usados_p = {h.get("tema") for h in hist[-len(PERSONAJES) + 1:]}
            tema = "personaje: " + random.choice([x for x in PERSONAJES if "personaje: " + x not in usados_p]
                                                 or PERSONAJES)
        if tema.startswith("personaje:") and genero not in ("pop", "poptrap", "rock", "anime", "rap", "lofi", "metal",
                                                            "synthpop_nocturno", "cantautor"):
            genero = random.choice(["pop", "poptrap"])
        if genero not in nexus_letrista.MODOS.get(modo, {}).get("generos", []):
            modo = nexus_letrista.modo_de(genero)
        tema = tema or random.choice([x for x in TEMAS if x not in usados_t] or TEMAS)
        g = GENEROS[genero]
        titulos = ", ".join(h.get("titulo", "") for h in self.e.get("canciones_hist", [])[-12:])
        if tema.startswith("personaje:"):
            c = self._cancion_personaje(genero, tema, titulos)
            if c:
                c["modo"] = modo
                c["letra"] = nexus_letrista.revisar(self, c["letra"], genero, "canción de personaje: " + tema)
            return c
        try:                                                # 01/01/2027: el letrista nuevo (prompt de Dani adaptado)
            c = nexus_letrista.escribir(self, genero, tema, modo, fi, titulos)
        except Exception as ex:
            self.log(f"nexus: letrista: {ex!r}"[:200])
            c = {}
        if c:
            for mal, bien in ((r"\b[Aa] la (pelir)?roja\b", "a Asuka"), (r"\b[Ll]a (pelir)?roja\b", "Asuka")):
                c["letra"] = re.sub(mal, bien, c["letra"])
            return c
        d = self._ia("Eres letrista de canciones en español de España. Devuelve SOLO JSON.",
                     f"Escribe una canción ORIGINAL para Asuka (sevillana, gamer, friki del anime, programadora y "
                     f"motera; habla de sí misma en femenino). Estilo musical: {genero} ({g['prompt']}); la letra con "
                     f"el ritmo y el vocabulario de ese estilo. Tema ÚNICO de principio a fin: {tema}: "
                     + (("es una canción de esa fiesta: cómo la vive ella en Sevilla, con imágenes concretas de esos "
                         "días, felicitando a quien la escucha; puede guiñar a su lado gamer, pero el tema es la fiesta"
                         + (" (con mucho respeto: nada de bromas)" if fi and fi.get("respeto") else "") + ". ")
                        if tema.startswith("fiesta:") else
                        "habla de ese juego o anime como fan, con su mundo, sus sitios y lo que se siente jugándolo o "
                        "viéndolo, con palabras propias. ") + "Si se nombra a sí misma, dice «Asuka» o habla en primera persona; NUNCA «la roja», "
                     "«la pelirroja» ni apodos por el color del pelo. Estructura con etiquetas en inglés entre corchetes en líneas propias: "
                     "[Intro], [Verse 1], [Pre-Chorus], [Chorus], [Verse 2], [Chorus], [Bridge], [Final Chorus], [Outro]"
                     + (" (las estrofas, rapeadas: rimas internas, flow rápido; el estribillo, cantado)" if genero == "rap" else "")
                     + ". Estribillo corto, pegadizo y repetido igual las 3 veces. Versos con rima, imágenes concretas "
                     "y alguna referencia real del tema (marcas o juegos solo dentro de la letra, nunca en el título); "
                     "nada de copiar letras, openings ni frases de otros artistas o de la serie. Entre 220 y 320 "
                     f"palabras. Título corto y propio, distinto de estos: {titulos or 'ninguno'}. "
                     "JSON: {\"titulo\": \"…\", \"letra\": \"…\"}", max_tokens=1800)
        letra = (d.get("letra") or "").strip()
        if not letra or "[Chorus]" not in letra:
            return {}
        for mal, bien in ((r"\b[Aa] la (pelir)?roja\b", "a Asuka"), (r"\b[Ll]a (pelir)?roja\b", "Asuka"),
                          (r"\b[Ll]a (chica|nena|tía) (pelir)?roja\b", "Asuka"), (r"\b(pelir)?roja\b(?= de )", "Asuka")):
            letra = re.sub(mal, bien, letra)              # Dani, 27/11/2026: «que deje de decir la roja»
        return {"titulo": (d.get("titulo") or "Sin título").strip()[:60], "letra": letra, "genero": genero, "tema": tema,
                "prompt": f"{g['prompt']}, {VOZ_CANTANTE}, {g['bpm']} bpm", "bpm": g["bpm"], "duracion": 200}

    def _cancion_personaje(self, genero: str, tema: str, titulos: str) -> dict:
        """Canción en primera persona COMO un personaje (el formato de Zero MX en TikTok), con su historia contada con
        palabras propias y un estribillo que se entiende sin contexto (es el trozo que se recorta para TikTok)."""
        g = GENEROS[genero]
        quien = tema.split(":", 1)[1].strip()
        d = self._ia("Eres letrista de canciones en español de España. Devuelve SOLO JSON.",
                     f"Escribe una canción ORIGINAL de estilo {genero} ({g['prompt']}) cantada en PRIMERA PERSONA por "
                     f"{quien}, como si el personaje contara su propia historia. Así funcionan las «canciones de "
                     "personaje» que arrasan en TikTok: 1) el fan reconoce al personaje en la primera línea por un "
                     "objeto o una imagen suya (sin decir su nombre en el estribillo); 2) el TÍTULO es la frase "
                     "principal del estribillo; 3) el estribillo, 4 líneas cortas que se entienden solas y se pueden "
                     "cantar en 15 segundos, repetido igual 2 veces y con el último verso cambiado en el final; 4) los "
                     "versos recorren los momentos clave de su arco (de dónde viene, qué perdió, qué decide) con "
                     "imágenes concretas; 5) una emoción clara (lealtad, culpa, orgullo, nostalgia); 6) el puente da "
                     "el giro. Prohibido copiar frases, diálogos, openings o letras de la serie o de otros artistas: "
                     "todo con palabras propias. Estructura con etiquetas en inglés entre corchetes en líneas propias: "
                     "[Intro], [Verse 1], [Pre-Chorus], [Chorus], [Verse 2], [Chorus], [Bridge], [Final Chorus], "
                     "[Outro]. Entre 220 y 320 palabras. Título distinto de estos: " + (titulos or "ninguno") + ". "
                     "Ejemplo del estilo (copia la FORMA, no las frases):\n" + ejemplo_personaje() +
                     "\nJSON: {\"titulo\": \"…\", \"letra\": \"…\", \"hashtags\": \"5 hashtags del personaje y la serie\"}",
                     max_tokens=1900)
        letra = (d.get("letra") or "").strip()
        if not letra or "[Chorus]" not in letra:
            return {}
        return {"titulo": (d.get("titulo") or "Sin título").strip()[:60], "letra": letra, "genero": genero,
                "tema": tema, "hashtags": (d.get("hashtags") or "")[:150],
                "prompt": f"{g['prompt']}, {VOZ_CANTANTE}, {g['bpm']} bpm", "bpm": g["bpm"], "duracion": 200}

    def lanzar_canciones(self, n: int = 2, genero: str = "", tema: str = "") -> str:
        import nexus_canciones
        import nexus_kaggle
        if not nexus_kaggle.disponible():
            return "Para las canciones gratis necesito la llave de Kaggle (mándame kaggle.json por Telegram)."
        ca = self.e.get("canciones_kaggle") or {}
        if ca.get("estado") in ("lanzado", "running", "queued") and time.time() - ca.get("t", 0) < 3 * 3600:
            return "Ya hay canciones generándose en Kaggle; te aviso al terminar."
        trabajos = []
        for i in range(n):
            c = self._escribir_cancion(genero if i == 0 else "", tema if i == 0 else "")
            if c:
                c["nombre"] = f"c{time.strftime('%m%d%H%M')}_{i}"
                trabajos.append(c)
                self.e.setdefault("canciones_hist", []).append({k: c.get(k, "") for k in ("titulo", "genero", "tema",
                                                                                         "modo")})
        if not trabajos:
            return "No me ha salido una letra decente (¿sin cupo de la IA?); lo intento luego."
        try:
            nexus_canciones.lanzar(trabajos)
        except Exception as ex:
            self.log(f"nexus: canciones Kaggle: {ex!r}"[:300])
            if "session" in str(ex).lower():          # Kaggle lleno: las letras esperan y se lanzan en cuanto haya hueco
                self.e["canciones_kaggle"] = {"estado": "pendiente", "t": time.time(), "intento_t": time.time(),
                                              "trabajos": trabajos}
                self._guardar()
                return ("Kaggle está ocupado ahora (2 trabajos a la vez como mucho); las letras quedan en cola y las "
                        "lanzo en cuanto haya hueco: " + " · ".join(f"«{t['titulo']}»" for t in trabajos))
            return f"Kaggle no ha aceptado las canciones: {str(ex)[:160]}"
        self.e["canciones_kaggle"] = {"estado": "lanzado", "t": time.time(), "trabajos": trabajos}
        self._guardar()
        return "Canciones en marcha en Kaggle: " + " · ".join(f"«{t['titulo']}» ({t['genero']}, {t['tema'].split(',')[0]})"
                                                              for t in trabajos)

    # ---------------------------------------------------------------- reels de fotos (FotoVideo, en el portátil, gratis)
    @staticmethod
    def _vertical(ruta: Path) -> bool:
        try:
            from PIL import Image
            with Image.open(ruta) as im:
                w, h = im.size
            return h / max(w, 1) >= 1.3
        except Exception:
            return False

    def reel_fotos(self, publicar: bool = True, ranking: bool = False) -> str:
        """Un reel vertical con 4-6 de sus fotos buenas y recientes (las que pasaron el control de realismo), con
        zoom y desplazamientos suaves, frases cortas en pantalla y una de SUS canciones de fondo. Lo monta FotoVideo
        (API local en 127.0.0.1:8766; el 8765 es la interfaz de Athena), con movimiento 3D por profundidad, clima de la estación, final en bucle y frase final. Va a la cola con aprobación por Telegram."""
        import datetime
        import urllib.request
        def api(ruta, datos=None, timeout=2400):
            req = urllib.request.Request("http://127.0.0.1:8766" + ruta, method="POST" if datos else "GET",
                                         data=json.dumps(datos).encode() if datos else None,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as r:
                return json.load(r)
        try:
            api("/salud", timeout=5)
        except Exception:
            return "FotoVideo no está encendido (systemctl --user start fotovideo)."
        desde = (datetime.date.today() - datetime.timedelta(days=21)).isoformat()
        clase = self.temporada().get("clase", "")
        usadas = set(self.e.get("reel_usadas", [])[-60:]) if not ranking else set()   # el ranking puede repetir fotos
        cand = [r for r in self._indice(REF) if r.get("apta") == "publica" and not r.get("cosplay")
                and self._revisada(r) and max(r.get("nueva", ""), r.get("fecha", "")) >= desde
                and (REF / r["archivo"]).exists() and r["archivo"] not in usadas and self._lado_menor(REF / r["archivo"]) >= 700]
        mismas = [r for r in cand if r.get("clima") in ("", None, clase)]
        cand = mismas if len(mismas) >= 4 else cand
        if datetime.date.today().month in (10, 11, 12, 1, 2, 3):       # nada de piscina ni playa de octubre a marzo
            veraniego = re.compile(r"(?i)piscina|playa|bikini|ba[ñn]ador|verano|pool|beach|swim|resort|sunbath")
            cand = [r for r in cand if not veraniego.search(" ".join(str(r.get(k) or "") for k in
                                                                       ("momento", "escena", "prompt", "archivo")))]
        verticales = [r for r in cand if self._vertical(REF / r["archivo"])]   # a pantalla completa, sin recuadro
        cand = verticales                                  # 21/11: nunca fotos apaisadas (salían en recuadro)
        if len(cand) < 4 and not ranking:                  # 13/12/2026: 5 días sin reels por esto; se amplía la búsqueda
            desde45 = (datetime.date.today() - datetime.timedelta(days=45)).isoformat()
            poco = set(self.e.get("reel_usadas", [])[-20:])
            extra = [r for r in self._indice(REF) if r.get("apta") == "publica" and not r.get("cosplay")
                     and self._revisada(r) and max(r.get("nueva", ""), r.get("fecha", "")) >= desde45
                     and (REF / r["archivo"]).exists() and r["archivo"] not in poco
                     and self._lado_menor(REF / r["archivo"]) >= 700 and self._vertical(REF / r["archivo"])
                     and self._de_temporada(r)]
            cand = list({r["archivo"]: r for r in cand + extra}.values())
        if len(cand) < 4:
            return "No tengo 4 fotos suyas nuevas y revisadas para el reel; lo intento cuando haya más."
        elegidas = random.sample(cand, min(5, len(cand)))
        b = self.e["id"].get("biblia", {})
        descr = [str(r.get("momento") or r.get("escena") or r.get("prompt") or "una foto suya")[:220] for r in elegidas]
        perros = re.compile(r"(?i)\b(peques?|perrit\w*|perr[oa]s?|mascotas?|cachorr\w*|jazm[ií]n|leia)\b")
        lista = re.compile(r"(?i)^(pelo|cabello|top|vestido|look)\b")
        ya_temas = self.e.get("rankings_hechos", [])[-20:]
        # 27/11/2026: la IA repetía siempre «Sevilla gamer otoño». El tema lo elige el código, por turnos.
        temas_top = ["juegos para jugar en una tarde de lluvia", "juegos de miedo", "juegos cooperativos para jugar con "
                     "tu pareja o tu dúo", "bandas sonoras de videojuegos", "animes para maratonear", "jefes finales más "
                     "difíciles", "juegos de mundo abierto", "series para ver en una noche de manta", "manías gamer que "
                     "todos tenemos", "canciones para entrenar en el gimnasio", "juegos indie", "personajes de videojuego "
                     "con más carisma", "juegos que me hicieron llorar", "planes de invierno en Sevilla",
                     "juegos retro que siguen siendo buenos", "openings de anime", "juegos de carreras y motos",
                     "excusas gamer para no salir", "sagas de videojuegos", "películas basadas en videojuegos"]
        hechos_n = normalizar(" ".join(ya_temas))
        libres = [t for t in temas_top if normalizar(t) not in hechos_n] or temas_top
        tema_top = libres[len(self.e.get("rankings_hechos", [])) % len(libres)]
        # 6/12/2026: uno de cada dos rankings sale de lo que es viral HOY (Google Trends España + TikTok), si encaja
        viral = self._tema_viral() if ranking and len(self.e.get("rankings_hechos", [])) % 2 == 0 else ""
        if viral:
            tema_top = viral
        for _intento in range(3):
            if ranking:            # «Top 5» (15/11/2026): uno de los formatos que mejor van con creadoras de IA
                d = self._ia("Escribes reels de rankings para Instagram/TikTok. Devuelve SOLO JSON.",
                             f"Creadora: {self.e['id'].get('nombre')}. {b.get('resumen', '')} Tono: {b.get('tono', '')}. "
                             f"Época y tiempo: {self.temporada()['es']} Haz un TOP {len(elegidas)} de este tema: "
                             f"«{tema_top}» (las fotos son de ella en su día a día y no tienen que ver con el tema; "
                             "nunca de ropa, outfits, setups ni sitios que haya que enseñar). El título dice el tema "
                             "(p. ej. «Mi top 5 juegos de miedo»), no «del otoño» ni «Sevilla gamer». Solo cosas muy "
                             "conocidas y reales (nada inventado; el nombre exacto, sin números de temporada ni secuelas "
                             "si no estás segura: «The Witcher» es serie, «The Witcher 3» es juego), presentado como SUS "
                             "favoritos. " + CRECIMIENTO +
                             " JSON: {\"tema\": \"3-6 palabras\", \"titulo\": \"el título en pantalla, 3-6 palabras, "
                             "p. ej. «Mi top 5 juegos de miedo»\", \"lineas\": [exactamente " + str(len(elegidas)) +
                             " puestos, del último al primero, cada uno «N. nombre: 2-4 palabras suyas», máx. 8 "
                             "palabras], \"cta\": \"3-6 palabras que inviten a comentar el suyo\", \"caption\": \"1-2 "
                             "frases que pidan su top en comentarios\", \"hashtags\": [5]}", max_tokens=600) or {}
                lineas = [str(x).strip().rstrip(".") for x in (d.get("lineas") or [])][:len(elegidas)]
                if (len(lineas) == len(elegidas) and all(re.match(r"^\d\.", x) and not perros.search(x)
                                                        and len(x.split()) <= 9 for x in lineas)):
                    break
                continue
            d = self._ia("Escribes reels cortos de Instagram/TikTok para una creadora. Devuelve SOLO JSON.",
                         f"Creadora: {self.e['id'].get('nombre')}. {b.get('resumen', '')} Tono: {b.get('tono', '')}. "
                         f"Época y tiempo: {self.temporada()['es']} El reel enseña estas fotos EN ESTE ORDEN: "
                         + " | ".join(f"Foto {i + 1}: {x}" for i, x in enumerate(descr)) +
                         ". " + CRECIMIENTO + " Escribe en español de España, en primera persona. UNA frase por foto, de 4 a 6 palabras, que "
                         "cuente con naturalidad, como lo diría ella, SOLO lo que se ve en ESA foto (el sitio, lo que hace, la "
                         "hora); frase con verbo, no una lista de palabras (bien: «Mi café de media mañana»; mal: «Top "
                         "marrón, cabello rojo»); no digas noche si es de día; nada que no salga en la "
                         "foto: ni animales, ni videojuegos o series si no se ven, ni otras personas. El título sale en "
                         "pantalla el primer segundo: es el GANCHO que hace que no pasen de largo (curiosidad o algo "
                         "con lo que identificarse, p. ej. «POV: domingo de frío en Sevilla», «lo que nadie ve de mi "
                         "día»), nunca «Mi día» a secas. JSON: {\"titulo\": "
                         "\"gancho de 3-7 palabras\", \"lineas\": [exactamente " + str(len(elegidas)) + " frases, en el orden de "
                         "las fotos], \"cta\": \"frase final corta, 3-5 palabras, que invite a seguirla o comentar\", "
                         "\"caption\": \"1-2 frases\", \"hashtags\": [5]}", max_tokens=500) or {}
            lineas = [str(x).strip().rstrip(".") for x in (d.get("lineas") or [])][:len(elegidas)]
            if (len(lineas) == len(elegidas) and all(x and not perros.search(x) and len(x.split()) <= 8
                                                    and x.count(",") < 2 and not lista.search(x) for x in lineas)):
                break
        else:
            return "La IA no me ha dado una frase buena por foto para el reel; lo intento más tarde."
        if perros.search(d.get("caption") or ""):
            d["caption"] = " ".join(lineas[:2])
        canciones = sorted((NX / "canciones").glob("*.mp3"))
        musica = str(random.choice(canciones)) if canciones else "ambiente"
        carpeta = NX / "videos" / f"{time.strftime('%Y%m%d-%H%M%S')}-reel"
        carpeta.mkdir(parents=True, exist_ok=True)
        try:
            r = api("/videos", {"fotos": [str(REF / x["archivo"]) for x in elegidas], "texto": "\n".join(lineas),
                                "titulo": (d.get("titulo") or "")[:48] or None, "formatos": ["9:16"], "audio": "musica",
                                "musica": musica, "movimiento": "3d", "ambiente": "auto", "bucle": True,
                                "cta": (d.get("cta") or "")[:40] or None, "estilo_texto": "sombra",
                                "seg_por_foto": 3.6 if ranking else 2.8,   # 13/12: más ritmo = más vídeo visto entero
                                "salida": str(carpeta), "nombre": "reel"})
        except Exception as ex:
            return f"FotoVideo ha fallado: {str(ex)[:160]}"
        if not r.get("ok") or not r.get("videos"):
            return f"FotoVideo no ha hecho el reel: {r.get('error', '')[:160]}"
        ruta = Path(r["videos"][0])
        if self.e.get("sfx", True):                     # 17/12: whoosh CC0 en los cortes + ambiente bajo (Freesound)
            try:
                import nexus_sonidos
                dur = float(r.get("duracion_seg") or 0) or nexus_sonidos._duracion(ruta)
                paso = dur / max(1, len(elegidas))
                _, info = nexus_sonidos.sonorizar(ruta, [k * paso for k in range(1, len(elegidas))],
                                                  "\n".join(lineas) + " " + (d.get("caption") or ""))
                self.e["ultimo_sfx"] = f"{time.strftime('%d/%m %H:%M')} {info}"
            except Exception:
                pass
        if publicar:
            self.e["reel_usadas"] = (self.e.get("reel_usadas", []) + [x["archivo"] for x in elegidas])[-80:]
        tags = " ".join("#" + re.sub(r"\W", "", str(h).lstrip("#")) for h in (d.get("hashtags") or [])[:5])
        texto = ((d.get("caption") or " ".join(lineas[:2])) + "\n" + tags).strip()
        if not publicar:
            self.enviar_documento(str(ruta), f"Reel de prueba: {texto}")
            self._guardar()
            return f"Reel de prueba listo ({r.get('duracion_seg', 0):.0f} s); te lo he mandado por Telegram."
        if ranking:
            self.e["rankings_hechos"] = (self.e.get("rankings_hechos", []) + [tema_top])[-40:]
            if viral and tema_top == viral:
                self.e.setdefault("tema_viral", {})["usado"] = True
        dia = self._programar_video(ruta, texto, (d.get("titulo") or lineas[0])[:90], "reel")
        self._guardar()
        self._diario("material", f"Reel de fotos con FotoVideo para el {dia}", ruta=str(ruta))
        return f"Reel de fotos listo ({r.get('duracion_seg', 0):.0f} s) y programado para el {dia}, con aprobación."

    # ---------------------------------------------------------------- clips de TikTok de sus canciones (1/12/2026)
    @staticmethod
    def _estribillo_texto(letra: str) -> list[str]:
        m = re.search(r"\[Chorus\]\s*\n(.*?)(\n\s*\[|$)", letra or "", re.S)
        return [x.strip().rstrip(",.") for x in (m.group(1).splitlines() if m else []) if x.strip()][:4]

    def tiktok_cancion(self, archivo: str | None = None, n: int = 3) -> str:
        """Lo que hace Zero MX: de cada canción de personaje, varios vídeos verticales de ~15 s con el estribillo (el
        trozo con más energía de la canción), la letra del estribillo en pantalla y fotos de Asuka en 3D. Se los manda
        a Dani por Telegram con el texto listo para TikTok, para subirlos a lo largo de la semana."""
        import subprocess
        import urllib.request
        def api(ruta, datos=None, timeout=2400):
            req = urllib.request.Request("http://127.0.0.1:8766" + ruta, method="POST" if datos else "GET",
                                         data=json.dumps(datos).encode() if datos else None,
                                         headers={"Content-Type": "application/json"})
            with urllib.request.urlopen(req, timeout=timeout) as rr:
                return json.load(rr)
        try:
            api("/salud", timeout=5)
        except Exception:
            return "FotoVideo no está encendido (systemctl --user start fotovideo)."
        carpeta = NX / "canciones"
        hechos = set(self.e.get("tiktok_hechos", []))
        canc = [c for c in reversed(self._indice(carpeta)) if (carpeta / c["archivo"]).exists()
                and str(c.get("tema", "")).startswith("personaje:")
                and (c["archivo"] == archivo if archivo else c["archivo"] not in hechos)
                and c["archivo"].endswith("_1.mp3") | (archivo is not None)]
        if not canc:
            return "No hay canciones de personaje nuevas para TikTok."
        c = canc[0]
        mp3 = carpeta / c["archivo"]
        coro = self._estribillo_texto(c.get("letra", ""))
        if len(coro) < 3:
            return f"No encuentro el estribillo de «{c.get('titulo')}»."
        ini, _ = self._estribillo(mp3)
        quien = c["tema"].split(":", 1)[1].strip()
        personaje, serie = (quien.split("(")[0].strip(), (quien.split("(")[1].split(")")[0] if "(" in quien else ""))
        tags = " ".join("#" + re.sub(r"\W", "", normalizar(x)) for x in [personaje, serie, "anime", "asuka", "parati"]
                        if x)
        texto = f"«{c.get('titulo', '')}» | {personaje} | {serie} | {c.get('genero', '')} | Asuka (IA)\n{tags}"
        cand = [x for x in self._indice(REF) if x.get("apta") == "publica" and self._revisada(x) and not x.get("cosplay")
                and (REF / x["archivo"]).exists() and self._vertical(REF / x["archivo"])]
        if len(cand) < 4:
            return "No tengo 4 fotos verticales revisadas para los clips de TikTok."
        destino = NX / "para_tiktok" / re.sub(r"\W+", "_", normalizar(c.get("titulo", "cancion")))[:40]
        destino.mkdir(parents=True, exist_ok=True)
        trozo = destino / "estribillo.mp3"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{max(0.0, ini - 0.5):.2f}", "-t", "16", "-i", str(mp3),
                        "-af", "afade=t=in:d=0.3,afade=t=out:st=15.2:d=0.8", str(trozo)], check=True)
        hechos_ok = 0
        for k in range(n):
            elegidas = random.sample(cand, 4)
            try:
                rr = api("/videos", {"fotos": [str(REF / x["archivo"]) for x in elegidas], "texto": "\n".join(coro),
                                     "titulo": c.get("titulo", "")[:40] if k == 0 else None, "formatos": ["9:16"],
                                     "audio": "musica", "musica": str(trozo), "movimiento": "3d", "ambiente": "auto",
                                     "bucle": True, "cta": None, "estilo_texto": "sombra", "seg_por_foto": 3.8,
                                     "salida": str(destino), "nombre": f"tiktok_{k + 1}"})
            except Exception as ex:
                self.log(f"nexus: clip TikTok: {ex!r}"[:200])
                continue
            if rr.get("ok") and rr.get("videos"):
                hechos_ok += 1
                ruta_clip = self._pulir_sonido(Path(rr["videos"][0]))
                if self._tiktok_api():
                    # 10/12/2026: con TikTok conectado, cada clip va a la cola de TikTok (un día distinto, a las 13:15):
                    # a su hora se sube a la bandeja de Asuka y Athena manda el texto por Telegram
                    import datetime as _dt
                    dia_c = (_dt.date.today() + _dt.timedelta(days=k)).isoformat()
                    self.e.setdefault("cola", []).append(
                        {"id": f"ttc{int(time.time()) % 100000}-{k}", "dia": dia_c, "red": "tiktok", "tipo": "video",
                         "origen": "cancion_tiktok", "archivo": str(Path(ruta_clip).relative_to(NX)),
                         "texto": texto, "titulo": c.get("titulo", "")[:90], "hora": "13:15", "estado": "pendiente"})
                elif getattr(self, "tg", None):
                    self.tg.enviar_video(rr["videos"][0], f"🎵 TikTok {k + 1}/{n} — súbelo un día distinto. Texto:\n{texto}")
        if not hechos_ok:
            return f"FotoVideo no ha podido hacer los clips de «{c.get('titulo')}»."
        self.e.setdefault("tiktok_hechos", []).append(c["archivo"])
        self._guardar()
        self._diario("material", f"{hechos_ok} clips de TikTok de «{c.get('titulo')}» enviados a Dani", ruta=str(destino))
        if self._tiktok_api():
            return (f"{hechos_ok} clips de TikTok de «{c.get('titulo')}» listos: se suben a la bandeja de TikTok de Asuka "
                    "uno al día a las 13:15 y te mando el texto de cada uno.")
        return f"{hechos_ok} clips de TikTok de «{c.get('titulo')}» listos y enviados por Telegram."

    @staticmethod
    def _tiktok_api() -> bool:
        try:
            import nexus_tiktok
            return nexus_tiktok.conectado()
        except Exception:
            return False

    def _tiktok_rutina(self) -> None:
        """De 12 a 22 h, si hay una canción de personaje nueva, sus clips para TikTok (uno por canción y tanda)."""
        try:
            if (not self.e.get("tiktok_auto", True) or self.ocupado or not 12 <= int(time.strftime("%H")) < 22
                    or time.time() - self.e.get("tiktok_intento", 0) < 3 * 3600):
                return
            self.e["tiktok_intento"] = time.time()
            self._guardar()
            hechos = set(self.e.get("tiktok_hechos", []))
            if not any(str(c.get("tema", "")).startswith("personaje:") and c["archivo"].endswith("_1.mp3")
                       and c["archivo"] not in hechos and (NX / "canciones" / c["archivo"]).exists()
                       for c in self._indice(NX / "canciones")):
                return
            self._en_hilo("clips de TikTok", lambda: "Asuka: " + self.tiktok_cancion())
        except Exception as ex:
            self.log(f"nexus: tiktok: {ex!r}"[:200])

    def _reel_rutina(self) -> None:
        """Todos los días de 12 a 18 h: dos reels de fotos en 3D (desde el 2/12/2026), con 2 h entre uno y otro."""
        try:
            hoy = time.strftime("%Y-%m-%d")
            if (not self.e.get("reel_auto", True) or not self.e.get("id", {}).get("biblia") or self.ocupado
                    or not 12 <= int(time.strftime("%H")) < 18
                    or self.e.get("reel_dia_n", {}).get(hoy, 0) >= 2
                    or time.time() - self.e.get("reel_intento", 0) < 2 * 3600):
                return
            self.e["reel_intento"] = time.time()
            n_hoy = self.e.get("reel_dia_n", {}).get(hoy, 0)
            # 2/12/2026: 2 reels al día; el ranking (lun/mié/vie) es uno de los dos
            r = self.reel_fotos(ranking=time.strftime("%a") in ("Mon", "Wed", "Fri") and n_hoy == 0)
            if "listo" in r:
                self.e["reel_dia"] = hoy
                self.e["reel_dia_n"] = {hoy: n_hoy + 1}
            self._guardar()
            self.log("nexus: " + r)
        except Exception as ex:
            self.log(f"nexus: reel: {ex!r}"[:200])

    # ---------------------------------------------------------------- videoclips de sus canciones (Kaggle, 1 a la semana)
    @staticmethod
    def _estribillo(mp3: Path, ventana: float = 30.0, canto: float = 4.5) -> tuple[float, float]:
        """(inicio del tramo de 30 s con más energía a partir del segundo 20, inicio de los 4,5 s más fuertes dentro)."""
        import subprocess
        import numpy as np
        raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(mp3), "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                             capture_output=True, check=True).stdout
        x = np.frombuffer(raw, dtype=np.int16).astype(np.float32)
        seg = 8000 // 2                                     # medio segundo
        e = np.array([np.sqrt(np.mean(x[i:i + seg] ** 2) + 1) for i in range(0, len(x) - seg, seg)])
        n, c = int(ventana * 2), int(canto * 2)
        if len(e) <= n + 40:
            return 0.0, max(0.0, (len(e) / 2 - canto) / 2)
        sumas = np.convolve(e, np.ones(n), "valid")
        ini = int(np.argmax(sumas[40:]) + 40)
        sub = np.convolve(e[ini:ini + n], np.ones(c), "valid")
        return ini / 2, (ini + int(np.argmax(sub))) / 2

    def lanzar_videoclip(self, archivo: str | None = None) -> str:
        import subprocess
        import nexus_kaggle
        import nexus_kaggle_videoclip as kv
        from nexus_kaggle_fotos import _ref_cara
        if not nexus_kaggle.disponible():
            return "Sin llave de Kaggle."
        carpeta = NX / "canciones"
        ind = self._indice(carpeta)
        hechos = set(self.e.get("videoclips_hechos", []))
        canc = [r for r in reversed(ind) if (carpeta / r["archivo"]).exists() and r.get("genero")
                and (r["archivo"] == archivo if archivo else r["archivo"] not in hechos)]
        if not canc:
            return "No hay canciones nuevas sin videoclip (hace falta una con su género, de las de Kaggle)."
        c = canc[0]
        g = GENEROS.get(c["genero"], GENEROS["rock"])
        mp3 = carpeta / c["archivo"]
        ini, canta_ini = self._estribillo(mp3)
        TRABAJO = kv.TRABAJO
        TRABAJO.mkdir(parents=True, exist_ok=True)
        wav = TRABAJO / "estribillo.wav"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{canta_ini:.2f}", "-t", "4.5", "-i", str(mp3), "-ac", "1",
                        "-ar", "16000", str(wav)], check=True)
        fotos, _ = self._material()
        bases = [f for f in fotos if f.get("base") and not f.get("cosplay") and self._luz(f["ruta"]) >= 70
                 and self._lado_menor(f["ruta"]) >= 700 and f.get("apta", "publica") == "publica"]
        if not bases:
            return "No tengo fotos base buenas de Asuka para el videoclip."
        elegidas = random.sample(bases, min(3, len(bases)))
        refs = [_ref_cara(f["ruta"]) for f in elegidas]
        d = self._ia("Diriges videoclips. Devuelve SOLO JSON, todo en inglés salvo lo indicado.",
                     f"Canción «{c.get('titulo', '')}» de estilo {c['genero']} sobre {c.get('tema', '')}. Look de la "
                     f"cantante: {g['look']}. Escribe: 3 descripciones de foto (escena, ropa del look, luz, encuadre "
                     "vertical de cuerpo medio, mirando a cámara o cantando) que empiecen por «She»; para la primera, "
                     "que esté cantando al micrófono con la boca bien visible, cara de frente. Para cada foto, 2 "
                     "movimientos de cámara/cuerpo de 5 s (sin manos en primer plano, sin gente extra). JSON: "
                     "{\"fotos\": [\"She…\", \"She…\", \"She…\"], \"movs\": [[\"…\", \"…\"], [\"…\", \"…\"], "
                     "[\"…\", \"…\"]], \"canta\": \"a 25-word description of her singing passionately in that "
                     "scene, natural lip movements, realistic\"}", max_tokens=900) or {}
        cara = ("Show the woman from the reference image with exactly the same face, the same deep red long curly hair "
                "and the same thin metal glasses. Replace the background and every object from the reference image "
                "completely. ")
        looks = [cara + x + " " + REALISMO for x in (d.get("fotos") or [])[:3]]
        if len(looks) < 2:
            return "La IA no me ha dado las escenas del videoclip; lo intento luego."
        movs = [[m + ", cinematic music video shot, photorealistic" for m in par] for par in (d.get("movs") or [])][:3] \
            or [["slow cinematic push-in, hair moving in the wind", "slow orbit around her, dramatic light"]]
        try:
            kv.lanzar(refs[:len(looks)], looks, wav, d.get("canta") or "She sings passionately into a microphone, "
                      "expressive face, natural lip movements, realistic, cinematic", movs)
        except Exception as ex:
            return f"Kaggle no ha aceptado el videoclip: {str(ex)[:160]}"
        self.e["videoclip"] = {"estado": "lanzado", "t": time.time(), "cancion": c["archivo"], "titulo": c.get("titulo", ""),
                               "genero": c["genero"], "inicio": ini, "canta_ini": canta_ini, "letra": c.get("letra", ""),
                               "refs": [str(f["ruta"]) for f in elegidas]}
        self._guardar()
        return (f"Videoclip de «{c.get('titulo', c['archivo'])}» ({c['genero']}) en marcha en Kaggle: 3 fotos con su look, "
                "el plano cantando el estribillo y los planos en movimiento. Tarda ~1 h 20 min.")

    def _videoclip_rutina(self) -> None:
        """Sábados de 12 a 19 h, si Kaggle está libre y hay canción nueva: un videoclip (TikTok y YouTube)."""
        try:
            import nexus_kaggle
            import nexus_kaggle_videoclip as kv
            if not nexus_kaggle.disponible() or not self.e.get("videoclip_auto", True):
                return
            vc = self.e.get("videoclip") or {}
            if vc.get("estado") == "lanzado":
                if time.time() - vc.get("t", 0) < 20 * 60:
                    return
                st = kv.estado()
                if st in ("running", "queued") and time.time() - vc.get("t", 0) < 4 * 3600:
                    return
                self.avisar("Asuka: " + self._videoclip_recoger(st))
                return
            ocupado = any((self.e.get(k) or {}).get("estado") in ("lanzado", "running", "queued")
                          for k in ("kaggle", "canciones_kaggle", "fotos_kaggle", "asmr"))
            semana = time.strftime("%G-%V")
            if (time.strftime("%a") == "Sat" and 12 <= int(time.strftime("%H")) < 19 and not ocupado
                    and self.e.get("videoclip_semana") != semana and time.time() - self.e.get("videoclip_intento", 0) > 3 * 3600):
                self.e["videoclip_intento"] = time.time()
                r = self.lanzar_videoclip()
                if "en marcha" in r:
                    self.e["videoclip_semana"] = semana
                self._guardar()
                self.log("nexus: " + r)
        except Exception as ex:
            self.log(f"nexus: videoclip: {ex!r}"[:300])

    def _videoclip_recoger(self, st: str) -> str:
        import nexus_kaggle_videoclip as kv
        vc = self.e.get("videoclip") or {}
        vc["estado"] = "fallido"
        self.e["videoclip"] = vc
        try:
            if vc.get("rehacer_de") and Path(vc["rehacer_de"]).exists():
                d, inf = Path(vc["rehacer_de"]), {}
            else:
                d, inf = kv.recoger()
        except Exception as ex:
            self._guardar()
            return f"No he podido bajar el videoclip de Kaggle: {str(ex)[:120]}"
        vc["rehacer_de"] = str(d)
        canta = d / "canta.mp4"
        movs = sorted(d.glob("mov*.mp4"))
        refs = [Path(r) for r in vc.get("refs", []) if Path(r).exists()]
        if refs:                                           # ¿las fotos con el look siguen siendo ella? si no, fuera
            for look in sorted(d.glob("look*.*")):
                if look.suffix.lower() not in (".png", ".jpg", ".jpeg", ".webp"):
                    continue
                i = int(re.sub(r"\D", "", look.stem) or 0)
                motivo = self._foto_mala(refs[i % len(refs)], look, "videoclip")
                if motivo:
                    self.log(f"nexus: foto de videoclip {look.name} fuera ({motivo[:120]})")
                    movs = [m for m in movs if not m.stem.startswith(f"mov{i}_")]   # el plano cantando se queda:
                    # en esa foto el micro le tapa media cara y la comparación falla; lo juzga el control de realismo
        if not canta.exists() or len(movs) < 2:
            self._guardar()
            self.log(f"nexus: videoclip sin material ({st}): {json.dumps(inf)[:500]}")
            return "El videoclip ha fallado en Kaggle (faltan planos); lo reintento el sábado que viene."
        from nexus_telegram import fotograma
        buenos = []
        for m in movs:                                     # control de realismo de cada plano
            try:
                motivo = self._foto_incoherente(fotograma(m, m.with_suffix(".jpg"), 0.5), "videoclip musical")
            except Exception:
                motivo = ""
            if motivo:
                self.log(f"nexus: plano de videoclip {m.name} fuera ({motivo})")
            else:
                buenos.append(m)
        try:
            motivo = self._foto_incoherente(fotograma(canta, canta.with_suffix(".jpg"), 0.5), "cantando")
        except Exception:
            motivo = ""
        if motivo or len(buenos) < 2:
            self._guardar()
            return ("El videoclip no ha pasado el control de realismo (" + (motivo or "pocos planos buenos")[:120]
                    + "); lo repito la semana que viene.")
        carpeta = NX / "videos" / f"{time.strftime('%Y%m%d-%H%M%S')}-videoclip"
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / (re.sub(r"[^\w-]+", "-", normalizar(vc.get("titulo") or "videoclip")).strip("-") + ".mp4")
        try:
            self.montar_videoclip(NX / "canciones" / vc["cancion"], vc, canta, buenos, destino)
        except Exception as ex:
            self._guardar()
            return f"No he podido montar el videoclip: {str(ex)[:160]}"
        b = self.e["id"].get("biblia", {})
        j = self._ia("Escribes para TikTok y YouTube Shorts de una cantante. Devuelve SOLO JSON.",
                     f"Creadora: {self.e['id'].get('nombre')}. {b.get('resumen', '')} Tono: {b.get('tono', '')}. "
                     f"Videoclip de su canción «{vc.get('titulo')}» ({vc.get('genero')}), cantada por ella (voz hecha "
                     "con IA). Solo sale ella: no menciones a nadie más. JSON: {\"caption\": \"1-2 frases en español con "
                     "gancho\", \"hashtags\": [5], \"titulo\": \"título corto de YouTube\"}", max_tokens=300) or {}
        tags = " ".join("#" + re.sub(r"\W", "", str(h).lstrip("#")) for h in (j.get("hashtags") or ["musica", "ia"])[:5])
        texto = (j.get("caption") or f"«{vc.get('titulo')}» 🎶") + "\n" + tags
        dia = self._programar_video(destino, texto, (j.get("titulo") or vc.get("titulo") or "Videoclip")[:90], "videoclip")
        self.e.setdefault("videoclips_hechos", []).append(vc["cancion"])
        vc["estado"] = "hecho"
        self._guardar()
        self._diario("material", f"Videoclip de «{vc.get('titulo')}» montado y programado para el {dia}", ruta=str(destino))
        return f"Videoclip de «{vc.get('titulo')}» listo y programado en TikTok y YouTube para el {dia}."

    def montar_videoclip(self, mp3: Path, vc: dict, canta: Path, movs: list[Path], destino: Path) -> Path:
        """30 s del estribillo: planos cortados al ritmo, el plano cantando justo donde suena su voz, y la letra."""
        import subprocess
        ini, canta_ini = float(vc.get("inicio", 0)), float(vc.get("canta_ini", 0))
        dur = 30.0
        bpm = GENEROS.get(vc.get("genero"), {}).get("bpm", 100)
        corte = max(1.6, min(3.2, 60.0 / bpm * 4))           # un compás
        tmp = destino.parent / "_tmp"
        tmp.mkdir(parents=True, exist_ok=True)
        vf = ("scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,unsharp=5:5:0.7,"
              "eq=contrast=1.05:saturation=1.08,fps=30")
        trozos, t, i = [], 0.0, 0
        while t < dur:
            m = movs[i % len(movs)]
            sal = tmp / f"t{i}.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{(i // len(movs)) * 1.3 % 2.5:.2f}", "-t",
                            f"{corte:.2f}", "-i", str(m), "-vf", vf, "-an", "-c:v", "libx264", "-preset", "veryfast",
                            "-crf", "20", str(sal)], check=True)
            trozos.append(sal)
            t += corte
            i += 1
        lista = tmp / "lista.txt"
        lista.write_text("".join(f"file '{p.name}'\n" for p in trozos))
        fondo = tmp / "fondo.mp4"
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", str(lista), "-t", f"{dur}",
                        "-c", "copy", str(fondo)], check=True, cwd=tmp)
        off = max(0.0, min(dur - 4.5, canta_ini - ini))
        ass = tmp / "letra.ass"
        con_letra = self._letra_ass(mp3, ini, dur, vc.get("letra", ""), ass)
        for letra in ([True, False] if con_letra else [False]):   # si libass falla, sale sin letra antes que nada
            filtro = (f"[1:v]{vf},setpts=PTS-STARTPTS+{off:.2f}/TB[c];"
                      f"[0:v][c]overlay=0:0:enable='between(t,{off:.2f},{off + 4.4:.2f})':eof_action=pass[v0];"
                      f"[v0]fade=t=in:st=0:d=0.4,fade=t=out:st={dur - 0.8:.2f}:d=0.8"
                      + (f",ass={ass.name}" if letra else "") + ",format=yuv420p[v]")
            r = subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(fondo), "-i", str(canta), "-ss", f"{ini:.2f}",
                                "-t", f"{dur}", "-i", str(mp3), "-filter_complex",
                                filtro + f";[2:a]afade=t=out:st={dur - 1.5:.2f}:d=1.5[a]", "-map", "[v]", "-map", "[a]",
                                "-t", f"{dur}", "-c:v", "libx264", "-preset", "medium", "-crf", "20", "-c:a", "aac",
                                "-b:a", "192k", "-movflags", "+faststart", str(destino)], cwd=tmp)
            if r.returncode == 0:
                break
        else:
            raise RuntimeError("ffmpeg no ha podido montar el videoclip")
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
        return destino

    def _letra_ass(self, mp3: Path, ini: float, dur: float, letra: str, ass: Path) -> bool:
        """Subtítulos de la letra (ASS, grandes y con borde) sincronizados con Whisper en el portátil; cada frase oída
        se sustituye por la línea de la letra real que más se le parece. Sin Whisper o sin coincidencias: sin letra."""
        try:
            import difflib
            import subprocess
            from faster_whisper import WhisperModel
            wav = ass.with_suffix(".wav")
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", f"{ini:.2f}", "-t", f"{dur}", "-i", str(mp3), "-ac", "1",
                            "-ar", "16000", str(wav)], check=True)
            import numpy as np                              # se le pasa el audio ya decodificado (PyAV nuevo rompe)
            raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(wav), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                                 capture_output=True, check=True).stdout
            audio = np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0
            modelo = WhisperModel("small", device="cpu", compute_type="int8")
            segs, _ = modelo.transcribe(audio, language="es", vad_filter=False, word_timestamps=True)
            lineas = [l.strip() for l in letra.splitlines() if l.strip() and not l.strip().startswith("[")]
            trozos = []                                     # frases cortas (≤6 palabras, ≤3 s) con su tiempo real
            for sg in segs:
                pal = list(sg.words or [])
                while pal:
                    g = [pal.pop(0)]
                    while pal and len(g) < 6 and pal[0].end - g[0].start < 3.0:
                        g.append(pal.pop(0))
                    trozos.append(type("T", (), {"start": g[0].start, "end": g[-1].end,
                                                 "text": " ".join(w.word.strip() for w in g)}))
            eventos = []
            for sg in trozos:
                oido = sg.text.strip()
                if not oido:
                    continue
                mejor = max(lineas, key=lambda l: difflib.SequenceMatcher(None, normalizar(l), normalizar(oido)).ratio()) \
                    if lineas else oido
                if lineas and difflib.SequenceMatcher(None, normalizar(mejor), normalizar(oido)).ratio() < 0.35:
                    continue
                if eventos and eventos[-1][2] == mejor and sg.start - eventos[-1][1] < 0.6:
                    eventos[-1] = (eventos[-1][0], min(dur, sg.end + 0.2), mejor)   # misma línea: se alarga
                else:
                    eventos.append((max(0.0, sg.start), min(dur, sg.end + 0.2), mejor))
            if not eventos:
                return False
            def tc(x):
                return f"{int(x // 3600)}:{int(x % 3600 // 60):02d}:{x % 60:05.2f}"
            cab = ("[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n\n[V4+ Styles]\nFormat: Name, "
                   "Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, "
                   "StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, "
                   "MarginV, Encoding\nStyle: L,DejaVu Sans,80,&H00FFFFFF,&H000000FF,&H00000000,&H80000000,-1,0,0,0,100,"
                   "100,0,0,1,6,2,2,60,60,420,1\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, "
                   "MarginV, Effect, Text\n")
            ass.write_text(cab + "".join(f"Dialogue: 0,{tc(a)},{tc(b)},L,,0,0,0,,{{\\fad(150,150)}}{txt}\n"
                                         for a, b, txt in eventos), encoding="utf-8")
            return True
        except Exception as ex:
            self.log(f"nexus: letra del videoclip: {ex!r}"[:200])
            return False

    # ---------------------------------------------------------------- ASMR sin hablar (Kaggle: Stable Audio + Wan)
    def lanzar_asmr(self, tema: str | None = None) -> str:
        import nexus_kaggle
        import nexus_kaggle_asmr
        if not nexus_kaggle.disponible():
            return "Sin llave de Kaggle."
        if not nexus_kaggle_asmr.modelo_listo():
            try:
                self.avisar("Asuka: preparo el modelo de sonido ASMR en Kaggle (solo la primera vez, tarda un rato)…")
                nexus_kaggle_asmr.preparar_modelo(self.log)
            except Exception as ex:
                txt = str(ex)
                if "403" in txt or "gated" in txt.lower() or "restricted" in txt.lower():
                    return ("Para el sonido ASMR falta aceptar las condiciones de Stable Audio Open en Hugging Face "
                            "(cuenta druigar): huggingface.co/stabilityai/stable-audio-open-1.0 → «Agree and access».")
                return f"No he podido preparar el modelo de sonido: {txt[:160]}"
        hechos = [h.get("tema") for h in self.e.get("asmr_hist", [])[-4:]]
        tema = tema if tema in ASMR_TEMAS else random.choice([t for t in ASMR_TEMAS if t not in hechos] or list(ASMR_TEMAS))
        T = ASMR_TEMAS[tema]
        fotos, _ = self._material()
        bases = [f for f in fotos if f.get("base") and not f.get("cosplay") and self._luz(f["ruta"]) >= 70
                 and self._lado_menor(f["ruta"]) >= 700]
        if tema != "cafe":                                  # sin copas ni tazas en la mano (Wan las arrastra)
            limpias = [f for f in bases if not re.search(r"coffee|cup|mug|drink|glass|wine|beer|cocktail",
                                                         normalizar(f.get("escena", "")))]
            bases = limpias if len(limpias) >= 3 else bases
        afines = [f for f in bases if re.search(T["fotos"], normalizar(f.get("escena", "")))]
        elegidas = random.sample(afines, min(2, len(afines))) + random.sample(
            [f for f in bases if f not in afines], max(0, 2 - len(afines)))
        planos = []
        for i, f in enumerate(elegidas[:2]):
            planos.append({"nombre": f"ella{i}", "foto": f["ruta"], "prompt": T["ella"][i % len(T["ella"])]
                           + ", keep exactly the same woman, same face, red hair and glasses, photorealistic"})
        for i, pr in enumerate(T["objetos"][:3]):
            planos.append({"nombre": f"obj{i}", "prompt": pr + ", photorealistic, no people, no hands"})
        try:
            nexus_kaggle_asmr.lanzar(planos, T["sonido"] + ", no music, no voice, high quality")
        except Exception as ex:
            self.log(f"nexus: ASMR Kaggle: {ex!r}"[:300])
            return f"Kaggle no ha aceptado el ASMR: {str(ex)[:160]}"
        self.e["asmr"] = {"estado": "lanzado", "t": time.time(), "tema": tema,
                          "fotos": [f["archivo"] for f in elegidas[:2]]}
        self._guardar()
        return f"ASMR de «{T['titulo']}» en marcha en Kaggle (sonido + {len(planos)} planos). Tarda ~40 min."

    def _asmr_rutina(self) -> None:
        """Lunes, miércoles y viernes por la tarde (si Kaggle está libre): un ASMR nuevo. Al acabar, se monta y va a la
        cola de TikTok y YouTube (con los botones de aprobar)."""
        try:
            import nexus_kaggle
            import nexus_kaggle_asmr
            if not nexus_kaggle.disponible() or not self.e.get("id", {}).get("biblia") or not self.e.get("asmr_auto", True):
                return
            am = self.e.get("asmr") or {}
            if am.get("estado") in ("lanzado", "running", "queued"):
                if time.time() - am.get("t", 0) < 15 * 60:
                    return
                st = nexus_kaggle_asmr.estado()
                if st in ("running", "queued") and time.time() - am.get("t", 0) < 3 * 3600:
                    return
                self.avisar("Asuka: " + self._asmr_recoger(st))
                return
            hoy = time.strftime("%Y-%m-%d")
            ocupado = any((self.e.get(k) or {}).get("estado") in ("lanzado", "running", "queued")
                          for k in ("kaggle", "canciones_kaggle", "fotos_kaggle"))
            if (time.strftime("%a") in ("Mon", "Wed", "Fri") and 13 <= int(time.strftime("%H")) < 19 and not ocupado
                    and self.e.get("asmr_dia") != hoy and time.time() - self.e.get("asmr_intento", 0) > 3 * 3600):
                self.e["asmr_intento"] = time.time()
                r = self.lanzar_asmr()
                if "en marcha" in r:
                    self.e["asmr_dia"] = hoy
                self._guardar()
                self.log("nexus: " + r)
        except Exception as ex:
            self.log(f"nexus: ASMR: {ex!r}"[:300])

    def _asmr_recoger(self, st: str) -> str:
        import nexus_kaggle_asmr
        am = self.e.get("asmr") or {}
        tema = am.get("tema", "teclado")
        T = ASMR_TEMAS.get(tema, ASMR_TEMAS["teclado"])
        try:
            clips, wav, inf = nexus_kaggle_asmr.recoger()
        except Exception as ex:
            clips, wav, inf = [], None, {"error": str(ex)}
        am["estado"] = "fallido"
        self.e["asmr"] = am
        clips = clips + [Path(c) for c in am.get("clips_previos", []) if Path(c).exists()]
        if not wav and len(clips) >= 2 and not am.get("solo_sonido"):
            try:                                            # los planos valen: solo se rehace el sonido (pocos min)
                nexus_kaggle_asmr.lanzar([], T["sonido"] + ", no music, no voice, high quality")
                am.update(estado="lanzado", t=time.time(), solo_sonido=True, clips_previos=[str(c) for c in clips])
                self._guardar()
                return f"Los planos del ASMR de «{T['titulo']}» están bien, pero el sonido falló: lo rehago en Kaggle."
            except Exception as ex:
                self.log(f"nexus: ASMR, rehacer sonido: {ex!r}"[:200])
        if not wav or len(clips) < 2:
            self._guardar()
            self.log(f"nexus: ASMR sin resultado ({st}): {json.dumps(inf)[:400]}")
            return f"El ASMR de «{T['titulo']}» ha fallado en Kaggle ({st}); lo reintento otro día."
        buenos = []
        for c in clips:                                    # control de realismo en un fotograma de cada plano
            try:
                from nexus_telegram import fotograma
                f = fotograma(c, c.with_suffix(".jpg"), 0.6)
                motivo = self._foto_incoherente(f, T["titulo"]) if c.stem.startswith("ella") else ""
                if motivo:
                    self.log(f"nexus: plano ASMR {c.name} fuera ({motivo})")
                    continue
            except Exception:
                pass
            buenos.append(c)
        if len(buenos) < 2:
            self._guardar()
            return f"Los planos del ASMR de «{T['titulo']}» no han pasado el control de realismo; lo repito otro día."
        carpeta = NX / "videos" / f"{time.strftime('%Y%m%d-%H%M%S')}-asmr"
        carpeta.mkdir(parents=True, exist_ok=True)
        destino = carpeta / f"asmr-{tema}.mp4"
        try:
            self.montar_asmr(buenos, wav, destino)
        except Exception as ex:
            self._guardar()
            return f"No he podido montar el ASMR: {str(ex)[:160]}"
        b = self.e["id"].get("biblia", {})
        d = self._ia("Escribes para TikTok y YouTube Shorts de una creadora. Devuelve SOLO JSON.",
                     f"Creadora: {self.e['id'].get('nombre')}. {b.get('resumen', '')} Tono: {b.get('tono', '')}. "
                     f"Vídeo ASMR sin hablar de {T['titulo']}, para escuchar con cascos. En el vídeo solo salen ella y "
                     "objetos: NO menciones a sus perritas ni a nadie más, y describe solo lo que se ve y se oye. JSON: "
                     "{\"caption\": \"1 frase corta y cálida en español (invita a ponerse cascos o a relajarse)\", "
                     "\"hashtags\": [5, incluye #asmr y #asmrsounds], \"titulo\": \"título de YouTube corto que "
                     "empiece por ASMR\"}", max_tokens=300) or {}
        tags = " ".join("#" + re.sub(r"\W", "", str(h).lstrip("#")) for h in (d.get("hashtags") or ["asmr", "asmrsounds"])[:5])
        texto = (d.get("caption") or f"ASMR de {T['titulo']} 🎧 Ponte cascos.") + "\n" + tags
        titulo = (d.get("titulo") or f"ASMR {T['titulo']} sin hablar")[:90]
        dia = self._programar_video(destino, texto, titulo, "asmr")
        self.e.setdefault("asmr_hist", []).append({"tema": tema, "dia": time.strftime("%Y-%m-%d"), "archivo": destino.name})
        self.e["asmr_hist"] = self.e["asmr_hist"][-30:]
        am["estado"] = "hecho"
        self._guardar()
        self._diario("material", f"ASMR de {T['titulo']} montado y programado para el {dia}", ruta=str(destino))
        return f"ASMR de «{T['titulo']}» listo y programado en TikTok y YouTube para el {dia}."

    @staticmethod
    def montar_asmr(clips: list[Path], wav: Path, destino: Path) -> Path:
        """Planos lentos (×1,35) con fundidos suaves, vertical 1080×1920, el sonido limpio y normalizado (sin música)."""
        import subprocess
        tmp = destino.parent / f"_asmr_{destino.stem}"
        tmp.mkdir(parents=True, exist_ok=True)
        objs = sorted(c for c in clips if not c.stem.startswith("ella"))
        ellas = sorted(c for c in clips if c.stem.startswith("ella"))
        mezcla = []                                          # objeto, ella, objeto, ella…: ella sale desde el principio
        while objs or ellas:
            if objs:
                mezcla.append(objs.pop(0))
            if ellas:
                mezcla.append(ellas.pop(0))
        partes = []
        for i, c in enumerate(mezcla):
            sal = tmp / f"p{i}.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(c), "-vf",
                            "setpts=1.35*PTS,scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,"
                            "crop=1080:1920,unsharp=5:5:0.6,eq=saturation=1.05,noise=alls=4:allf=t,fps=30",
                            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "22", str(sal)], check=True)
            partes.append(sal)
        def dur(f):
            r = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(f)],
                               capture_output=True, text=True)
            return float(r.stdout.strip() or 0)
        fx, entradas, acum, previo = 0.8, [], 0.0, "0:v"
        filtros = []
        for i, pt in enumerate(partes):
            entradas += ["-i", str(pt)]
        acum = dur(partes[0])
        for i in range(1, len(partes)):
            etiqueta = f"v{i}"
            filtros.append(f"[{previo}][{i}:v]xfade=transition=fade:duration={fx}:offset={acum - fx:.2f}[{etiqueta}]")
            acum += dur(partes[i]) - fx
            previo = etiqueta
        total = min(acum, dur(wav))
        vf = (";".join(filtros) + ";" if filtros else "") + \
             f"[{previo}]fade=t=in:st=0:d=0.8,fade=t=out:st={total - 1.2:.2f}:d=1.2,format=yuv420p[v]"
        n = len(partes)
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", *entradas, "-i", str(wav), "-filter_complex",
                        vf + f";[{n}:a]atrim=0:{total:.2f},afade=t=in:d=1,afade=t=out:st={total - 1.5:.2f}:d=1.5,"
                        "loudnorm=I=-18:TP=-2:LRA=11[a]", "-map", "[v]", "-map", "[a]", "-t", f"{total:.2f}",
                        "-c:v", "libx264", "-preset", "medium", "-crf", "21", "-c:a", "aac", "-b:a", "192k",
                        "-ar", "48000", "-movflags", "+faststart", str(destino)], check=True)
        import shutil
        shutil.rmtree(tmp, ignore_errors=True)
        return destino

    # ------------------------------------------------------------ «momentos»: vídeo de ella con SU cara (Lynx, Kaggle)
    # Probado el 14/11/2026: Lynx 14B (control de identidad sobre Wan 2.1, base FusioniX de 8 pasos) mantiene su cara,
    # gafas, pendientes y pelo en escenas nuevas; ~20-25 min por clip de 5 s en la T4. Las fotos de referencia tienen
    # que ser de cara despejada (sin manos ni objetos junto a la cara: Lynx los copia).
    REFS_LYNX = ["c07_046.jpg", "dup-referencias-ref127.jpg", "dup-referencias-ref141.jpg", "dup-referencias-ref74.jpg"]

    def _escenas_momento(self, n: int = 3) -> list[str]:
        b = self.e["id"].get("biblia", {})
        ella = ("A young woman with long voluminous deep red wavy hair and thin metal-frame glasses, small silver "
                "earrings")
        d = self._ia("Escribes prompts en inglés para un generador de vídeo realista. Devuelve SOLO JSON.",
                     f"Personaje: {b.get('resumen', '')}. Vive en Sevilla. {self.temporada()['en']} Escribe {n} "
                     "escenas distintas de UN plano de 5 segundos de su día (calle, terraza, mirador, su cuarto gamer, "
                     "el río, un mercado…), con ropa de la época y el tiempo de hoy. En cada una ella hace UN gesto "
                     "suave y natural: gira la cabeza hacia la cámara y sonríe, se ríe, el viento le mueve el pelo, "
                     "camina despacio. Prohibido: manos cerca de la cara, objetos en las manos, otras personas, "
                     "animales, texto. Formato de cada una: «<qué lleva puesto> <dónde está y qué hace>, <luz>.» "
                     "(sin describir su cara ni su pelo). JSON: {\"escenas\": [\"…\"]}", max_tokens=700) or {}
        cola = (" Fully clothed, always a top or sweater under any jacket or coat; plain clothes without prints,"
                " characters or text. Close-up from the chest up, her hands out of the frame, nothing in her hands,"
                " no cups, no phones."
                " Medium shot, shot on a smartphone, vertical video, photorealistic, natural skin texture with pores,"
                " natural light, slight handheld camera movement.")
        return [f"{ella}, {x.strip().rstrip('.')}.{cola}" for x in (d.get("escenas") or [])[:n] if len(str(x)) > 20]

    def lanzar_momento(self) -> str:
        import nexus_kaggle_identidad as ki
        refs = [REF / f for f in self.e.get("refs_lynx", self.REFS_LYNX) if (REF / f).exists()]
        if not refs:
            return "No tengo fotos de su cara para el vídeo con Lynx."
        escenas = self._escenas_momento(4)          # 4 planos: se montan los 3 mejores que pasen el control
        if len(escenas) < 2:
            return "La IA no me ha dado escenas para el vídeo con su cara; lo intento mañana."
        random.shuffle(refs)
        refs = refs[:len(escenas)]
        trabajos = [{"modelo": "lynx", "foto": i % len(refs), "prompt": p, "nombre": f"m{i}"}
                    for i, p in enumerate(escenas)]
        ki.lanzar(refs, trabajos, minutos=40)
        self.e["momento"] = {"estado": "lanzado", "t": time.time(), "escenas": escenas}
        self._guardar()
        return f"Vídeo con su cara en marcha en Kaggle ({len(escenas)} planos con Lynx). Tarda ~2 h."

    def _momento_rutina(self) -> None:
        """De madrugada (3-7 h), si Kaggle está libre: 3 planos de ella con su cara → un vídeo de ~15 s para el día."""
        try:
            import nexus_kaggle
            import nexus_kaggle_identidad as ki
            if not nexus_kaggle.disponible() or not self.e.get("id", {}).get("biblia"):
                return
            m = self.e.get("momento") or {}
            if m.get("estado") in ("lanzado", "running", "queued"):
                if time.time() - m.get("mirado", 0) < 20 * 60:
                    return
                m["mirado"] = time.time()
                st = ki.estado()
                if st in ("running", "queued") and time.time() - m.get("t", 0) < 10 * 3600:
                    m["estado"] = st
                    self._guardar()
                    return
                m["estado"] = "recogido"
                self.anotar_kaggle("momento", m.get("t", time.time()))
                self._guardar()
                self.avisar("Asuka: " + self._momento_recoger(st))
                return
            ocupado = any((self.e.get(k) or {}).get("estado") in ("lanzado", "running", "queued")
                          for k in ("fotos_kaggle", "kaggle", "canciones_kaggle"))
            if (self.e.get("momento_auto", True) and not ocupado and 3 <= int(time.strftime("%H")) < 7
                    # 27/11/2026: de 13 tandas, casi todas con 0-2 planos buenos de 4 (manos y piel de plástico) y ~2 h
                    # de GPU cada una: cada 3 días, para dejar la GPU semanal de Kaggle a las fotos, que rinden más.
                    and time.time() - self.e.get("momento_intento", 0) > float(self.e.get("momento_cada_h", 68)) * 3600
                    and not self._videos_de_sobra() and self.kaggle_permite("momento", 2.5)):
                self.e["momento_intento"] = time.time()
                self._guardar()
                self.log("nexus: " + self.lanzar_momento())
        except Exception as ex:
            self.log(f"nexus: momento: {ex!r}"[:300])

    def _momento_recoger(self, st: str) -> str:
        import nexus_calidad_video as qv
        import nexus_kaggle_identidad as ki
        from nexus_telegram import marca_tiempo
        sub, inf = ki.recoger()
        clips = [sub / c for c in inf.get("clips", []) if (sub / c).exists()]
        if not clips:
            return f"el vídeo con su cara no ha salido en Kaggle ({st}; {str(inf.get('errores', ''))[:160]})."
        escenas = (self.e.get("momento") or {}).get("escenas", [])
        refs = [REF / f for f in self.e.get("refs_lynx", self.REFS_LYNX) if (REF / f).exists()]
        buenos, malos = [], []
        for c in clips:                                   # control de objetos y de cara (15/11/2026)
            try:
                r = qv.revisar(c, refs, hasta=self.SEG_PLANO)
            except Exception as ex:
                r = {"ok": False, "motivos": [f"no se ha podido revisar ({ex!r})"[:80]], "parecido": 0}
            if r["ok"]:                                    # y un fotograma del medio, a la IA de visión (manos)
                try:
                    import subprocess
                    fg = c.with_suffix(".jpg")
                    subprocess.run(["ffmpeg", "-v", "error", "-y", "-ss", "2.0", "-i", str(c), "-frames:v", "1",
                                    str(fg)], check=True, timeout=60)
                    vista = self._foto_incoherente(fg, "")
                    if vista:
                        r = dict(r, ok=False, motivos=[vista[:120]])
                except Exception:
                    pass
            i = int(re.sub(r"\D", "", c.stem) or 0)
            (buenos if r["ok"] else malos).append((r.get("parecido", 0), c, escenas[i] if i < len(escenas) else "", r))
        self.log(f"nexus: momento: {len(buenos)}/{len(clips)} planos pasan el control"
                 + ("; fuera: " + "; ".join(f"{c.stem}: {', '.join(r['motivos'])}" for _, c, _, r in malos) if malos else ""))
        # 16/12/2026: si falla 3 veces seguidas (0-1 planos buenos), se apaga solo y la GPU de Kaggle va a las fotos
        self.e["momento_fallos"] = 0 if len(buenos) >= 2 else self.e.get("momento_fallos", 0) + 1
        if self.e["momento_fallos"] >= 3 and self.e.get("momento_auto", True):
            self.e["momento_auto"] = False
            self.avisar("Asuka: apago el vídeo diario con su cara (Lynx): 3 tandas seguidas sin planos buenos. Esa GPU "
                        "de Kaggle va a las fotos. Para volver a probarlo: «nexus, haz un vídeo con su cara».")
        self._guardar()
        if len(buenos) < 2:
            return ("el vídeo con su cara de hoy no sale: solo " + str(len(buenos)) + " plano(s) pasan el control ("
                    + "; ".join(", ".join(r["motivos"]) for *_, r in malos)[:300] + "). Mañana otro.")
        buenos = sorted(buenos, key=lambda x: -x[0])[:3]
        b = self.e["id"].get("biblia", {})
        d = self._ia("Escribes para redes sociales en español de España. Devuelve SOLO JSON.",
                     f"Creadora: {self.e['id'].get('nombre')}. {b.get('resumen', '')} Tono: {b.get('tono', '')}. "
                     f"Vídeo corto de su día, {len(buenos)} planos en este orden: "
                     + " | ".join(f"Plano {n + 1}: {e[:200]}" for n, (_, _, e, _) in enumerate(buenos))
                     + f". {self.temporada()['es']} " + HABLA + " " + CRECIMIENTO + " JSON: {\"gancho\": \"frase en "
                     "pantalla los 2 primeros segundos, 3-6 palabras, que dé ganas de seguir mirando, sin emojis\", "
                     "\"frases\": [una por plano, 3-6 palabras, primera persona, sobre lo que siente o hace en ESE plano, "
                     "sin hablar del tiempo ni de objetos (no se sabe qué saldrá exactamente), sin emojis], \"titulo\": \"hasta 60 caracteres, con palabras que se buscan\", \"texto\": \"1-3 "
                     "frases + 3-5 hashtags de nicho\"}", max_tokens=500) or {}
        destino = NX / "videos" / f"{marca_tiempo()}-momento"
        destino.mkdir(parents=True, exist_ok=True)
        frases = [str(x) for x in (d.get("frases") or [])][:len(buenos)]
        ruta = self.montar_momento([c for _, c, _, _ in buenos], destino / "momento.mp4",
                                   gancho=str(d.get("gancho") or ""), frases=frases)
        texto = d.get("texto") or "Un ratito de mi día por Sevilla ✨ #sevilla #otoño"
        dia = self._programar_video(ruta, texto, d.get("titulo") or "Un día conmigo en Sevilla", "momento")
        return (f"vídeo de su día con su cara listo ({len(buenos)} de {len(clips)} planos pasan el control de objetos y "
                f"cara); programado para el {dia}.")

    SEG_PLANO = 4.0              # los fallos aparecen sobre todo al final de cada plano: se usan sus 4 primeros s

    @staticmethod
    def _texto_pantalla(t: str, ancho: int = 18) -> str:
        import textwrap
        t = re.sub(r"\s+", " ", t or "")                       # espacios raros (U+00A0…) salían como cuadros
        t = re.sub(r"[^A-Za-z0-9 ¿?¡!.,:;'\-áéíóúüñÁÉÍÓÚÜÑ]", "", t).strip()
        return "\n".join(textwrap.wrap(t, ancho)[:3])

    def montar_momento(self, clips: list[Path], salida: Path, gancho: str = "", frases: list[str] | None = None) -> Path:
        """Planos de 480x832 a 16 fps → 1080x1920 a 30 fps (interpolación suave y Lanczos), sus 4 primeros segundos,
        fundidos de 0,4 s, gancho en grande los 2,6 primeros segundos, una frase corta por plano y una de sus
        canciones (o sonido ambiente) de fondo."""
        import subprocess
        fuente = next((f for f in ("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
                                   "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf") if Path(f).exists()), None)
        tmp = []
        for i, c in enumerate(clips):
            t = salida.parent / f"_p{i}.mp4"
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-t", str(self.SEG_PLANO), "-i", str(c), "-vf",
                            "minterpolate=fps=30:mi_mode=mci:mc_mode=aobmc:vsbmc=1,scale=1080:1920:flags=lanczos,"
                            "unsharp=5:5:0.6:5:5:0,format=yuv420p", "-an", "-c:v", "libx264", "-crf", "18",
                            "-preset", "medium", str(t)], check=True, timeout=1800)
            tmp.append(t)
        dur = [float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0",
                                     str(t)], capture_output=True, text=True).stdout or 4) for t in tmp]
        inicios = [0.0]
        if len(tmp) == 1:
            filtro, ultimo, total = "[0:v]null[v0]", "[v0]", dur[0]
        else:
            partes, prev, off = [], "[0:v]", 0.0
            for i in range(1, len(tmp)):
                off += dur[i - 1] - 0.4
                inicios.append(off)
                partes.append(f"{prev}[{i}:v]xfade=transition=fade:duration=0.4:offset={off:.2f}[x{i}]")
                prev = f"[x{i}]"
            filtro, ultimo, total = ";".join(partes), prev, off + dur[-1]
        textos = []                                       # (texto, desde, hasta, tamaño, y)
        if gancho.strip():
            textos.append((self._texto_pantalla(gancho, 16), 0.15, 2.6, 84, "h*0.13"))
        for n, f in enumerate(frases or []):
            if n < len(inicios) and f.strip() and not (n == 0 and gancho.strip()):   # en el 1.º plano manda el gancho
                desde = inicios[n] + 0.3
                hasta = (inicios[n + 1] if n + 1 < len(inicios) else total) - 0.2
                if hasta - desde > 0.8:
                    textos.append((self._texto_pantalla(f, 20), desde, hasta, 62, "h*0.74"))
        centrar = "text_align" in subprocess.run(["ffmpeg", "-hide_banner", "-h", "filter=drawtext"],
                                                 capture_output=True, text=True).stdout
        if fuente and textos:
            dt = []
            for k, (txt, a, b, tam, y) in enumerate(textos):
                tf = salida.parent / f"_t{k}.txt"
                tf.write_text(txt, encoding="utf-8")
                dt.append(f"drawtext=fontfile={fuente}:textfile={tf}:expansion=none:fontsize={tam}:fontcolor=white:"
                          f"borderw=5:bordercolor=black@0.85:shadowx=2:shadowy=3:shadowcolor=black@0.5:"
                          f"line_spacing=10:{'text_align=C:' if centrar else ''}x=(w-text_w)/2:y={y}:"
                          f"enable='between(t,{a:.2f},{b:.2f})'")
            filtro += f";{ultimo}" + ",".join(dt) + "[vt]"
            ultimo = "[vt]"
        canciones = sorted((NX / "canciones").glob("*.mp3"))
        musica = random.choice(canciones) if canciones else None
        cmd = ["ffmpeg", "-v", "error", "-y"] + sum((["-i", str(t)] for t in tmp), [])
        if musica:
            cmd += ["-i", str(musica)]
            filtro += f";[{len(tmp)}:a]atrim=0:{total:.2f},afade=t=in:d=0.5,afade=t=out:st={max(0, total - 1.2):.2f}:d=1.2," \
                      "loudnorm=I=-14:TP=-1.5[a]"
            mapa = ["-map", ultimo, "-map", "[a]", "-c:a", "aac", "-b:a", "192k"]
        else:
            mapa = ["-map", ultimo]
        subprocess.run(cmd + ["-filter_complex", filtro] + mapa + ["-c:v", "libx264", "-crf", "19", "-preset", "medium",
                                                                   "-pix_fmt", "yuv420p", "-movflags", "+faststart",
                                                                   "-t", f"{total:.2f}", str(salida)],
                       check=True, timeout=1800)
        for t in tmp + list(salida.parent.glob("_t*.txt")):
            t.unlink(missing_ok=True)
        if self.e.get("sfx", True):                     # 17/12: whoosh CC0 en los cortes (Freesound)
            try:
                import nexus_sonidos
                paso = total / max(1, len(clips))
                nexus_sonidos.sonorizar(salida, [k * paso for k in range(1, len(clips))],
                                        " ".join([gancho] + list(frases or [])))
            except Exception:
                pass
        return salida

    def _canciones_rutina(self) -> None:
        """Cada día, de madrugada (si no corren los clips), 2 canciones nuevas; al acabar, a la biblioteca y a Telegram."""
        try:
            import nexus_canciones
            import nexus_kaggle
            if not nexus_kaggle.disponible() or not self.e.get("id", {}).get("biblia"):
                return
            ca = self.e.get("canciones_kaggle") or {}
            if ca.get("estado") == "pendiente":        # letras ya escritas esperando hueco en Kaggle (máx. 2 GPU)
                if time.time() - ca.get("intento_t", 0) < 20 * 60:
                    return
                ca["intento_t"] = time.time()
                try:
                    nexus_canciones.lanzar(ca["trabajos"])
                except Exception as ex:
                    self.e["canciones_kaggle"] = ca
                    self._guardar()
                    self.log(f"nexus: canciones pendientes, Kaggle aún ocupado: {str(ex)[:120]}")
                    return
                ca.update({"estado": "lanzado", "t": time.time()})
                self.e["canciones_kaggle"] = ca
                self._guardar()
                self.log("nexus: canciones pendientes lanzadas: " + ", ".join(t["titulo"] for t in ca["trabajos"]))
                return
            if ca.get("estado") in ("lanzado", "running", "queued"):
                if time.time() - ca.get("t", 0) < 8 * 60:
                    return
                st = nexus_canciones.estado()
                if st in ("running", "queued") and time.time() - ca.get("t", 0) < 3 * 3600:
                    return
                self.avisar("Asuka: " + self._canciones_recoger(st))
                return
            hora = int(time.strftime("%H"))
            ka = self.e.get("kaggle") or {}
            if (self.e.get("exprimir", True) and 3 <= hora < 9 and time.time() - ca.get("t", 0) > 20 * 3600
                    and ka.get("estado") not in ("lanzado", "running", "queued")
                    and (self.e.get("fotos_kaggle") or {}).get("estado") not in ("lanzado", "running", "queued")
                    and time.time() - self.e.get("canciones_intento", 0) > 6 * 3600
                    and self.kaggle_permite("canciones", 1.5)):
                self.e["canciones_intento"] = time.time()
                self._guardar()
                self.avisar("Asuka: " + self.lanzar_canciones(2))
        except Exception as ex:
            self.log(f"nexus: canciones: {ex!r}"[:300])

    def _canciones_recoger(self, st: str) -> str:
        import nexus_canciones
        ca = self.e.get("canciones_kaggle") or {}
        self.anotar_kaggle("canciones", ca.get("t", time.time()))
        try:
            mp3s, inf, registro = nexus_canciones.recoger()
        except Exception as ex:
            mp3s, inf, registro = [], {}, str(ex)
        por_nombre = {t["nombre"]: t for t in ca.get("trabajos", [])}
        dest = NX / "canciones"
        dest.mkdir(parents=True, exist_ok=True)
        ind = self._indice(dest)
        hechas = []
        for m in mp3s:
            base = re.sub(r"_\d+$", "", m.stem)
            t = por_nombre.get(base, {})
            nombre = re.sub(r"[^\w]+", "_", normalizar(t.get("titulo", base))).strip("_")[:40] or base
            final = dest / f"{nombre}_{m.stem.rsplit('_', 1)[-1]}.mp3"
            shutil_copy(m, final)
            ind.append({"archivo": final.name, "titulo": t.get("titulo", ""), "genero": t.get("genero", ""),
                        "tema": t.get("tema", ""), "letra": t.get("letra", ""), "fecha": time.strftime("%Y-%m-%d"),
                        "origen": "ACE-Step 1.5 (Kaggle, gratis)"})
            hechas.append(final)
            self.enviar_documento(str(final), f"🎵 {t.get('titulo', '')} · {t.get('genero', '')} · "
                                             f"{t.get('tema', '').split(',')[0]} (versión {m.stem.rsplit('_', 1)[-1]})")
        self._guardar_indice(dest, ind)
        ca["estado"] = "hecho" if hechas else "fallido"
        self.e["canciones_kaggle"] = ca
        self._guardar()
        if hechas:
            self._diario("material", f"{len(hechas)} canciones nuevas de Asuka (ACE-Step en Kaggle)")
            return (f"{len(hechas)} versiones de canciones nuevas en su biblioteca y en Telegram. Dime cuál te gusta "
                    "para el próximo single.")
        self.log(f"nexus: canciones fallidas ({st}): {json.dumps(inf.get('errores', []))[:300]} {registro[-300:]}")
        return f"Las canciones de Kaggle han fallado ({st}); lo reintento mañana."

    def _kaggle_recoger(self, st: str) -> str:
        import nexus_kaggle
        ka = self.e.get("kaggle") or {}
        try:
            vids, inf, registro = nexus_kaggle.recoger()
        except Exception as ex:
            vids, inf, registro = [], {}, str(ex)
        por_nombre = {t["nombre"]: t for t in ka.get("trabajos", [])}
        CLIPS.mkdir(parents=True, exist_ok=True)
        ind = self._indice(CLIPS)
        hechos = 0
        for v in vids:
            t = por_nombre.get(v.stem)
            if not t or v.stat().st_size < 50_000:
                continue
            destino = CLIPS / f"kaggle-{time.strftime('%Y%m%d')}-{v.stem}.mp4"
            shutil_copy(v, destino)
            ind.append({"archivo": destino.name, "escena": t.get("escena", ""), "apta": t.get("apta", "publica"),
                        "origen": "movimiento Wan 2.2 Kaggle (sin marca)", "foto": t.get("archivo", ""),
                        "movimiento": t.get("prompt", ""), "fecha": time.strftime("%Y-%m-%d")})
            self.e.setdefault("fotos_animadas", []).append(t.get("archivo", ""))
            hechos += 1
        if hechos:
            self._guardar_indice(CLIPS, ind)
        if ka.get("ltx") and hechos:                  # 16/12/2026: LTX habitual: control y, si pasa, al material
            import nexus_calidad_video as qv
            refs = [REF / x for x in self.REFS_LYNX if (REF / x).exists()]
            buenos, malos = 0, []
            for x in ind:
                if not re.match(rf"kaggle-{time.strftime('%Y%m%d')}-l\d", x.get("archivo", "")) or x.get("control"):
                    continue
                try:
                    rv = qv.revisar(CLIPS / x["archivo"], refs)
                except Exception as ex:
                    rv = {"ok": False, "motivos": [f"control no disponible: {ex!r}"[:120]]}
                x["control"] = rv
                x["origen"] = "movimiento LTX-Video Kaggle (sin marca)"
                x["apta"] = "publica" if rv.get("ok") else "descartada"
                if rv.get("ok"):
                    buenos += 1
                else:
                    malos += [m for m in rv.get("motivos", [])][:1]
            self._guardar_indice(CLIPS, ind)
            ka["ltx_buenos"] = buenos
            ka.update(estado="hecho", fin=time.time(), clips=hechos)
            self.anotar_kaggle("clips", ka.get("t", time.time()))
            self._guardar()
            return (f"LTX-Video: {buenos} de {hechos} clips pasan el control y van a sus vídeos"
                    + (f"; fuera: {'; '.join(malos)}." if malos else "."))
        if ka.get("prueba_lora") and hechos:          # prueba del 1/12/2026: control y a Dani, sin publicar
            import nexus_calidad_video as qv
            refs = [REF / x for x in self.REFS_LYNX if (REF / x).exists()]
            # 16/12/2026: solo miraba «-p1…» (Wan); los de SkyReels («-s») y LTX («-l») se daban por malos sin revisar
            nuevos = [x for x in ind if re.match(rf"kaggle-{time.strftime('%Y%m%d')}-[psl]\d", x.get("archivo", ""))]
            buenos = 0
            for x in nuevos:
                rv = qv.revisar(CLIPS / x["archivo"], refs)
                x["control"] = rv
                x["apta"] = "revisar" if rv.get("ok") else "descartada"
                if rv.get("ok") and getattr(self, "tg", None):
                    buenos += 1
                    self.tg.enviar_video(str(CLIPS / x["archivo"]), f"🎬 Prueba de vídeo desde foto del LoRA "
                                         f"(parecido {rv.get('parecido')}). Si te gusta, dime «nexus, publica los "
                                         "vídeos del lora».")
            self._guardar_indice(CLIPS, ind)
            ka["prueba_buenos"] = buenos
        ka.update(estado="hecho" if hechos else "fallido", fin=time.time(), clips=hechos)
        self.anotar_kaggle("pruebas" if ka.get("prueba_lora") else "clips", ka.get("t", time.time()))
        if not hechos:
            ka["registro"] = registro[-1500:]
            self.log(f"nexus: Kaggle sin clips ({st}): {registro[-600:]!r}")
        self.e["kaggle"] = ka
        self._guardar()
        if hechos:
            self._diario("material", f"{hechos} clips con movimiento bajados de Kaggle")
            return (f"Kaggle ha terminado: {hechos} clips nuevos con movimiento y sin marca. Los voy usando en los "
                    "vídeos de los próximos días.")
        return ("El lote de Kaggle no ha sacado clips (estado: " + st + "). He guardado el registro; dime «nexus, "
                "cómo va kaggle» y te cuento qué ha fallado.")

    def hablar_a_camara(self, frase: str = "") -> str:
        """Ella hablando a cámara con su voz y los labios sincronizados (LTX 2.3: un clip de movimiento + lipsync).
        Gasta ~5 min de GPU: con la cuenta gratis de Hugging Face no da; con PRO, varias al día."""
        from nexus_crear import SinCupo, video_alta_calidad, video_hablando
        if not self.e.get("hf_pro") and self._web_con_credito(None, "habla"):
            # con la cuenta gratis de Hugging Face no llega (pide ~5 min de GPU): mejor Hedra/HeyGen/Vidnoz sin gastar nada
            return self.pedir_habla_web("hedra")
        voz = self._voz_asuka()
        fotos, _ = self._material()
        caras = [f for f in fotos if re.search(r"face|portrait|selfie|closeup|smil", f.get("escena", ""))
                 and self._luz(f["ruta"]) >= 90] or fotos
        if not (voz and caras):
            return "Me falta su voz o una foto suya de cara para hacerlo."
        f = random.choice(caras)
        b = self.e["id"].get("biblia", {})
        if not frase:
            d = self._ia("Devuelve SOLO JSON.", f"{self.e['id'].get('nombre')} ({b.get('resumen', BASE)}) habla a cámara "
                         "a sus seguidores 5 segundos. JSON: {\"frase\": \"lo que dice: 10-16 palabras, español de España "
                         "coloquial, sin mencionar la IA\"}", max_tokens=150)
            frase = self._humano(d.get("frase", ""), "guion") or "¡Hola, peña! ¿Qué tal el día? Contadme algo, que me aburro."
        carpeta = NX / "videos" / f"{time.strftime('%Y%m%d-%H%M%S')}-habla"
        carpeta.mkdir(parents=True, exist_ok=True)
        voz(frase, carpeta / "voz.wav")
        try:
            video_alta_calidad(f["ruta"], "she talks to the camera, friendly, natural head movements", carpeta / "base.mp4",
                               4, self.log)
            video_hablando(f["ruta"], carpeta / "voz.wav", carpeta / "habla.mp4", log=self.log)
        except SinCupo:
            if self._web_con_credito("hedra", "habla"):
                return ("Hoy no queda cupo de GPU para hacerlo yo sola, así que lo hacemos en Hedra: "
                        + self.pedir_habla_web("hedra"))
            return ("Hoy no queda cupo de GPU para el vídeo hablando (gasta unos 5 minutos de GPU y la cuenta gratis "
                    "da unos 3,5 al día). Con Hugging Face PRO saldrían varios al día.")
        CLIPS.mkdir(parents=True, exist_ok=True)
        destino = CLIPS / f"habla-{time.strftime('%Y%m%d-%H%M%S')}.mp4"
        shutil_copy(carpeta / "habla.mp4", destino)
        ind = self._indice(CLIPS)
        ind.insert(0, {"archivo": destino.name, "escena": f"ella hablando a cámara: «{frase}»", "apta": "publica",
                       "origen": "movimiento LTX 2.3 hablando (sin marca)", "foto": f["archivo"],
                       "frase": frase, "fecha": time.strftime("%Y-%m-%d")})
        self._guardar_indice(CLIPS, ind)
        return f"Vídeo de ella hablando hecho: «{frase}». Lo tienes en la página de Asuka."

    def unir_fotos(self, inicio: Path, fin: Path, prompt_en: str = "") -> str:
        """Un clip que va de una foto suya a otra con movimiento real (Wan 2.2 con foto final)."""
        from nexus_crear import SinCupo, animar_foto
        destino = CLIPS / f"wan-{time.strftime('%Y%m%d-%H%M%S')}-union.mp4"
        try:
            animar_foto(inicio, prompt_en or "she moves naturally from the first pose to the second, smooth realistic "
                        "motion, same place, same clothes", destino, 4, self.log, final=fin)
        except SinCupo:
            return "Hoy ya no queda cupo gratis de vídeo; lo intento mañana."
        ind = self._indice(CLIPS)
        ind.append({"archivo": destino.name, "escena": "transición entre dos fotos", "apta": "publica",
                    "origen": "movimiento Wan 2.2 (sin marca)", "foto": inicio.name, "fecha": time.strftime("%Y-%m-%d")})
        self._guardar_indice(CLIPS, ind)
        return self.videos_movimiento(maximo=1) or "Clip hecho; lo tienes en la página de Asuka."

    def videos_movimiento(self, maximo: int = 2) -> str:
        if self.e.get("estilo_video", "edit") == "edit":    # lo que pidió Dani (10/11): Asuka en movimiento, sin
            return self.video_edit()                       # hablar, con música o una frase de película de fondo
        from nexus_video import montar
        usados = set(self.e.get("clips_usados", []))
        clips = [c for c in self._indice(CLIPS) if c["archivo"] not in usados and (CLIPS / c["archivo"]).exists()
                 and re.search(r"kling|movimiento|wan", normalizar(c.get("origen", "")))][:maximo]
        if not clips:
            return ""
        voz = self._voz_asuka()
        if voz is None:
            return "No hago los clips con movimiento: no tengo su voz entrenada a mano."
        b = self.e["id"].get("biblia", {})
        import datetime
        hechos = []
        for n, c in enumerate(clips):
            if c.get("frase"):                             # ya habla ella en el clip (LTX 2.3 con su voz)
                d = self._ia("Devuelve SOLO JSON.", f"Vídeo corto de una creadora española que dice a cámara: "
                             f"«{c['frase']}». JSON: {{\"caption\": \"1-2 frases para Reels/TikTok\", \"hashtags\": [5]}}",
                             max_tokens=250) or {}
                d["frase"] = c["frase"]
            else:
                d = self._ia("Eres guionista de vídeos cortos. Devuelve SOLO JSON.",
                         f"{self.e['id'].get('nombre')} ({b.get('resumen', BASE)}) sube un clip de 4 segundos en el que "
                         f"sale ella: {c.get('escena', '')}. Escribe \"frase\" (lo que dice ella en voz alta: UNA frase de "
                         "6 a 11 palabras, que quepa en 4 segundos, español de España, como lo diría de verdad a una amiga, con "
                         "chispa y algo de coqueteo, sin mencionar la IA; si "
                         "salen perros son sus peques Jazmín y Leia, y si no salen, no los nombres), \"caption\" (1-2 frases para Reels/TikTok) y \"hashtags\" (5). JSON.",
                         max_tokens=400)
            if not d.get("frase"):                          # la IA no ha contestado bien: otra vez, más corto
                d = self._ia("Devuelve SOLO JSON.", f"Clip de 5 s de una creadora española: {c.get('escena', '')}. "
                             "JSON: {\"frase\": \"lo que dice ella, 1 frase corta y natural\", \"caption\": \"…\", "
                             "\"hashtags\": [\"…\"]}", max_tokens=200) or {}
            frase = c["frase"] if c.get("frase") else self._humano(d.get("frase", ""), "guion")
            if not frase:
                self.log(f"nexus: sin frase para el clip {c['archivo']}")
                continue
            corta = frase if c.get("frase") else ""        # que quepa en el clip (4 s ≈ 80 letras dichas)
            for trozo in ([] if corta else re.split(r"(?<=[.!?…])\s+", frase)):
                if len(corta) + len(trozo) > 80:
                    break
                corta = (corta + " " + trozo).strip()
            if not corta:                                  # una sola frase larga: se corta en una coma, nunca a medias
                trozo = frase[:80]
                corta = trozo[:trozo.rfind(",")] if "," in trozo else ""
            if not corta:
                self.log(f"nexus: frase demasiado larga para el clip {c['archivo']}: {frase[:60]}…")
                continue
            frase = corta.rstrip(" ,;") + ("" if corta[-1:] in ".!?…" else ".")
            carpeta = NX / "videos" / f"{time.strftime('%Y%m%d-%H%M%S')}-mov{n}"
            carpeta.mkdir(parents=True, exist_ok=True)
            from nexus_video import duracion
            if c.get("frase"):                             # su voz ya va en el clip, con los labios sincronizados
                import subprocess
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(CLIPS / c["archivo"]), "-vn",
                                str(carpeta / "voz0.wav")], check=True)
            else:
                voz(frase, carpeta / "voz0.wav")
            if not c.get("frase") and duracion(carpeta / "voz0.wav") > 1.4 * (duracion(CLIPS / c["archivo"]) or 5):
                frase = re.split(r"(?<=[.!?…])\s+", frase)[0]
                voz(frase, carpeta / "voz0.wav")
            clip = CLIPS / c["archivo"]
            from nexus_video import tiene_audio
            # mudo (Wan, Hunyuan…): sonido real de la escena debajo. Gasta ~3 min de GPU: solo con Hugging Face PRO
            if self.e.get("hf_pro") and not c.get("frase") and not tiene_audio(clip):
                try:
                    from nexus_crear import poner_sonido
                    d_en = self._ia("Devuelve SOLO JSON.", f"Describe EN INGLÉS (máx. 20 palabras) los sonidos de ambiente "
                                    f"de esta escena, sin voces ni música: {c.get('escena', '')}. JSON: {{\"sonido\": \"…\"}}",
                                    max_tokens=80) or {}
                    sonoro = CLIPS / (clip.stem + "-sonido.mp4")
                    if not sonoro.exists():
                        poner_sonido(clip, d_en.get("sonido") or "ambient sounds of the scene, soft footsteps", sonoro, self.log)
                    clip = sonoro
                except Exception as ex:
                    self.log(f"nexus: sin sonido de ambiente para {clip.name} ({str(ex)[:80]})")
            ruta = montar([{"clip": clip, "audio": carpeta / "voz0.wav", "texto": frase, "seguido": True, "propio": bool(c.get("frase")),
                            # con marca de agua o apaisado: entero sobre fondo difuminado (no se recorta)
                            "marca": "sin marca" not in normalizar(c.get("origen", "")) or _apaisado(CLIPS / c["archivo"])}],
                          carpeta, carpeta / f"movimiento-{n}.mp4", "", self.log)
            texto = (self._humano(d.get("caption", ""), "caption", "", 280) + "\n"
                     + " ".join("#" + re.sub(r"\W", "", h.lstrip("#")) for h in (d.get("hashtags") or [])[:5])).strip()
            # cada red su propio vídeo: con 3 o más clips, uno por red; con menos, cada clip a dos redes (TikTok+Shorts o
            # Reels+Facebook, alternando). Cada red como mucho un vídeo con movimiento por noche, en el primer día libre.
            redes = ["tiktok", "instagram", "facebook", "youtube"]
            giro = self.e.get("mov_giro", 0)
            if len(clips) >= 3:
                destinos = [redes[(giro + n) % 4]] + ([redes[(giro + n + 3) % 4]] if len(clips) == 3 and n == 2 else [])
            else:
                destinos = [("tiktok", "youtube"), ("instagram", "facebook")][(giro + n) % 2]
            if self._ritmo():
                self._programar_video(ruta, texto, frase, "movimiento")
            for red in ([] if self._ritmo() else destinos):
                hora = HORA_MOV[red]
                ya = {c2["dia"] for c2 in self.e.get("cola", []) if c2.get("origen") == "movimiento"
                      and c2.get("red") == red and c2.get("estado") in ("pendiente", "publicado")}
                dia = datetime.date.today()
                while dia.isoformat() in ya or (dia == datetime.date.today() and time.strftime("%H:%M") > hora):
                    dia += datetime.timedelta(days=1)
                self.e.setdefault("cola", []).append(
                    {"id": f"mov{int(time.time()) % 100000}{n}-{red}", "dia": dia.isoformat(), "red": red, "tipo": "video",
                     "origen": "movimiento", "archivo": str(ruta.relative_to(NX)),
                     "texto": self._texto_por_red(texto, red), "titulo": frase[:90], "hora": hora, "estado": "pendiente"})
            self.e.setdefault("clips_usados", []).append(c["archivo"])
            self._guardar()
            self._diario("video", f"Clip con movimiento listo para hoy: «{frase}»", ruta=str(ruta), caption=texto)
            hechos.append(frase)
        self.e["mov_giro"] = self.e.get("mov_giro", 0) + 1
        self._guardar()
        return (f"Y {len(hechos)} vídeo{'s' if len(hechos) > 1 else ''} con movimiento real y su voz, repartidos "
                "entre TikTok, Instagram, Facebook y YouTube (cada red el suyo).") if hechos else ""

    # ---------------------------------------------------------------- vídeos «edit» (estilo TikTok de chicas)
    def video_edit(self, clips_max: int = 4) -> str:
        """Vídeo de 8-15 s: 2-4 clips de Asuka en movimiento (sin hablar), cortes secos, cámara algo lenta, color de
        cine y grano; de sonido, un trozo de una canción suya (ACE-Step) o una frase de película ORIGINAL (otra voz,
        con eco) sobre lluvia o ciudad. Una línea de texto minimalista. Nada de audio de películas reales: copyright."""
        import subprocess
        from nexus_video import duracion, voz_natural
        usados = set(self.e.get("clips_usados", []))
        todos = [c for c in self._indice(CLIPS) if c["archivo"] not in usados and (CLIPS / c["archivo"]).exists()
                 and c.get("foto") and "no sale" not in normalizar(c.get("origen", "")) and c.get("apta") != "no"
                 and not c.get("frase") and not re.search(r"\b(dogs?|jazmin|leia|pets?)\b", normalizar(c.get("escena", "")))]
        todos.sort(key=lambda c: c.get("fecha", ""), reverse=True)
        por_foto: dict = {}
        for c in todos:
            por_foto.setdefault(c["foto"], []).append(c)
        serie = max(por_foto.values(), key=len, default=[])
        clips = serie[:clips_max] if len(serie) >= 3 else todos[:clips_max]   # mejor el mismo look en todo el vídeo
        if len(clips) < 2:
            return ""
        carpeta = NX / "videos" / f"{time.strftime('%Y%m%d-%H%M%S')}-edit"
        carpeta.mkdir(parents=True, exist_ok=True)
        escenas = "; ".join(c.get("escena", "")[:120] for c in clips)
        canciones = sorted((NX / "canciones").glob("*.mp3"))
        modo = "cancion" if canciones and self.e.get("edit_giro", 0) % 3 != 2 else "pelicula"
        d = self._ia("Eres editora de vídeos virales de TikTok/Reels de chicas (estilo «edit»). Devuelve SOLO JSON.",
                     f"Vídeo sin hablar de Asuka ({BASE}). Clips: {escenas}. Escribe \"texto\" (UNA línea corta en "
                     "minúsculas para poner encima, estilo «pov: …», «ella no lo sabía, pero…», o vacía si queda mejor sin "
                     "texto), \"caption\" (1-2 frases con una pregunta), \"hashtags\" (4, uno #ia) y \"frase_pelicula\" "
                     "(una frase de película ORIGINAL, misteriosa o romántica, 6-14 palabras, como diálogo de cine "
                     "doblado al español de España; nunca citas de películas reales). " + HABLA + " JSON.", max_tokens=400) or {}
        sonido = carpeta / "sonido.wav"
        largo = 0.0
        partes = []
        for i, c in enumerate(clips):                      # 2,4-3,6 s por clip, ralentizado un 15 %
            t = min(3.6, max(2.4, (duracion(CLIPS / c["archivo"]) or 4) * 0.8))
            salida = carpeta / f"p{i}.mp4"
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(CLIPS / c["archivo"]), "-t", f"{t / 1.15:.2f}",
                            "-vf", "setpts=1.15*PTS,scale=1080:1920:force_original_aspect_ratio=increase:flags=lanczos,crop=1080:1920,"
                            "unsharp=5:5:0.5:5:5:0.0,"
                            "eq=contrast=1.08:saturation=0.9:brightness=-0.01,vignette=PI/5,noise=alls=4:allf=t,fps=30",
                            "-an", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23", str(salida)], check=True)
            partes.append(salida)
            largo += t
        if modo == "cancion":
            cancion = random.choice(canciones)
            dc = duracion(cancion) or 180
            inicio = dc * random.uniform(0.28, 0.45)        # suele caer el estribillo
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{inicio:.1f}", "-t", f"{largo:.2f}", "-i",
                            str(cancion), "-af", f"afade=t=in:d=0.4,afade=t=out:st={max(0.1, largo - 0.8):.2f}:d=0.8",
                            "-ar", "44100", "-ac", "2", str(sonido)], check=True)
        else:
            frase = (d.get("frase_pelicula") or "No te enamores de mí... yo nunca me quedo.").strip()
            voz = carpeta / "frase.wav"
            if not voz_natural(frase, voz, voz=random.choice(["es-ES-AlvaroNeural", "es-ES-ElviraNeural"]), ritmo=-8):
                return ""
            fondo = random.choice(["anoisesrc=c=brown:a=0.05,lowpass=f=900", "anoisesrc=c=pink:a=0.03,lowpass=f=500"])
            subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "lavfi", "-t", f"{largo:.2f}", "-i", fondo,
                            "-i", str(voz), "-filter_complex",
                            "[1:a]adelay=600|600,aecho=0.8:0.7:60:0.25,volume=1.4[v];[0:a][v]amix=inputs=2:duration=first,"
                            f"afade=t=out:st={max(0.1, largo - 0.8):.2f}:d=0.8", "-ar", "44100", "-ac", "2", str(sonido)],
                           check=True)
        lista = carpeta / "lista.txt"
        lista.write_text("".join(f"file '{p}'\n" for p in partes))
        crudo = carpeta / "crudo.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-f", "concat", "-safe", "0", "-i", str(lista), "-c", "copy",
                        str(crudo)], check=True)
        texto = re.sub(r"\s+", " ", (d.get("texto") or "").strip())[:70]
        vf = "null"
        if texto:
            import textwrap
            fuente = subprocess.run(["fc-match", "-f", "%{file}", "DejaVu Sans:bold"], capture_output=True,
                                    text=True).stdout.strip()
            filtros = []
            for n, linea in enumerate(textwrap.wrap(texto, 24)[:3]):     # una línea por filtro: el salto de línea
                f_txt = carpeta / f"texto{n}.txt"                       # salía como un cuadradito
                f_txt.write_text(linea, encoding="utf-8")
                filtros.append(f"drawtext=fontfile='{fuente}':textfile='{f_txt}':fontsize=54:fontcolor=white:"
                               f"shadowcolor=black@0.6:shadowx=2:shadowy=2:x=(w-text_w)/2:y=h*0.15+{n * 68}:"
                               "enable='lt(t,4.5)'")
            vf = ",".join(filtros) or "null"
        ruta = carpeta / "edit.mp4"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", str(crudo), "-i", str(sonido), "-vf", vf,
                        "-map", "0:v", "-map", "1:a", "-shortest", "-c:v", "libx264", "-preset", "veryfast", "-crf", "23",
                        "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(ruta)], check=True)
        caption = (self._humano(d.get("caption", ""), "caption", "", 220) + "\n"
                   + " ".join("#" + re.sub(r"\W", "", h.lstrip("#")) for h in (d.get("hashtags") or [])[:4])).strip()
        titulo = texto or (d.get("frase_pelicula") or "Asuka")[:80]
        self._programar_video(ruta, caption, titulo, "edit")
        for c in clips:
            self.e.setdefault("clips_usados", []).append(c["archivo"])
        self.e["edit_giro"] = self.e.get("edit_giro", 0) + 1
        self._guardar()
        self.enviar_documento(str(ruta), f"Vídeo «edit» de Asuka ({'con su canción' if modo == 'cancion' else 'frase de película'}):"
                                         f" {texto or '(sin texto)'}\n\n{caption}\n\nEn TikTok, si quieres, cámbiale el "
                                         "sonido por uno de tendencia al subirlo.")
        self._diario("video", f"Vídeo edit ({modo}) con {len(clips)} clips", ruta=str(ruta), caption=caption)
        return f"Un vídeo «edit» de Asuka ({len(clips)} clips, {'con su canción' if modo == 'cancion' else 'frase de película'})."

    def _texto_por_red(self, texto: str, red: str) -> str:
        """El mismo vídeo no lleva el mismo texto en todas partes: en YouTube y Facebook sin muchos hashtags."""
        cuerpo, _, tags = texto.partition("\n")
        if red == "youtube":
            return (cuerpo + " #Shorts " + " ".join(tags.split()[:2])).strip()
        if red == "facebook":
            return (cuerpo + " " + " ".join(tags.split()[:2])).strip()
        if red == "x":                                       # X: corto y con 2 hashtags como mucho
            return (cuerpo[:230] + " " + " ".join(tags.split()[:2])).strip()
        return texto

    def _voz_asuka(self):
        """Voz de los vídeos. Por defecto («voz_video»: natural) una voz neuronal con entonación de persona (Edge:
        Ximena o Elvira); si falla (sin internet), la entrenada en Kaggle con Piper. «asuka»: solo la de Piper."""
        modo = self.e["id"].get("voz_video", "natural")
        if modo == "qwen":
            return None
        modelo = Path.home() / "jarvis/voces/es_ES-asuka-medium.onnx"
        piper = None
        if modelo.exists() and Path(str(modelo) + ".json").exists():
            from piper import PiperVoice
            from nexus_video import voz_piper
            voz = PiperVoice.load(str(modelo))
            try:
                import perfil
                ajustes = perfil.perfil().get("voz") or {}
            except Exception:
                ajustes = {}
            piper = lambda tx, ruta: voz_piper(voz, tx, ruta, ajustes=ajustes)
        if modo == "asuka":
            return piper
        from nexus_video import voz_natural
        nombre = self.e["id"].get("voz_edge", "es-ES-XimenaNeural")

        def natural(tx: str, ruta: Path) -> None:
            if voz_natural(tx, ruta, voz=nombre):
                return
            if piper is None:
                raise RuntimeError("sin voz: no llego a la voz natural y no está la de Piper")
            self.log("nexus: la voz natural no responde (¿sin internet?); uso la de Piper")
            piper(tx, ruta)
        return natural

    def urls_perfiles(self) -> list[str]:
        """Las páginas de sus redes, para abrirlas al encender y ver lo que ha publicado."""
        out = []
        for red, c in self.e.get("cuentas", {}).items():
            if c.get("estado") == "creada" and c.get("usuario") and red in REDES:
                out.append(REDES[red]["perfil"].format(u=c["usuario"]))
        return out

    def hacer_portadas(self) -> str:
        """Foto de perfil y portadas de cada red con sus fotos verdes (gaming, gimnasio y calle, por ese orden)."""
        from nexus_portadas import generar
        fotos, _ = self._material()
        if not fotos:
            return "No tengo fotos aprobadas del personaje para las portadas."
        orden = {"gaming": 0, "gym": 1, "street": 2}
        fotos.sort(key=lambda f: orden.get(f["escena"].split()[0], 9))
        perfiles = {red: NX / "retratos" / arch for red, arch in (self.e.get("perfil_red") or {}).items()}
        hechas = generar(NX, fotos, self.e["id"].get("nombre", "Nexus"), perfiles_red=perfiles)
        self.e["portadas"] = hechas
        self._guardar()
        self._diario("material", f"Foto de perfil y {len(hechas) - 1} portadas hechas (YouTube, X, Facebook, Twitch, "
                                 "Pinterest)", ruta=str(NX / "portadas/youtube_2560x1440.jpg"))
        def mandar():                                   # a Telegram sin hacer esperar la respuesta
            for h in hechas:
                try:
                    self.enviar_foto(str(NX / h["archivo"]), f"{h['tipo']} {h['red']} ({h['medida']})")
                except Exception as ex:
                    self.log(f"nexus: portada a Telegram: {ex}")
        threading.Thread(target=mandar, daemon=True, name="nexus-portadas").start()
        return (f"Hechas la foto de perfil y las portadas de {len(hechas) - 1} redes con sus fotos. Están en la página "
                "de Asuka, con un botón para descargar cada una y dónde se cambia en cada red.")

    def apuntar_cuenta(self, red: str, usuario: str) -> dict:
        """Desde la página: la persona ha creado la cuenta y escribe el usuario que le ha quedado."""
        red = "x" if red == "twitter" else red
        m = re.search(r"profile\.php\?id=(\d+)|facebook\.com/(?:pages/[^/]+/)?(\d{8,})", usuario)
        if red == "facebook" and m:                     # páginas nuevas: la dirección es profile.php?id=…
            u = f"profile.php?id={m.group(1) or m.group(2)}"
            self.e["cuentas"][red] = {"estado": "creada", "usuario": u, "fecha": time.strftime("%Y-%m-%d")}
            self._guardar()
            self._diario("ajuste", f"Página de Facebook apuntada: {u}")
            return {"ok": True}
        u = usuario.strip().rstrip("/").split("?")[0]
        if "/" in u:                                    # han pegado la dirección entera: lo último es el usuario
            u = u.rsplit("/", 1)[-1]
        u = re.sub(r"[^a-z0-9_.]", "", u.lstrip("@").lower())[:30]
        if red not in REDES or not u:
            return {"ok": False, "error": "red o usuario no válidos"}
        self.e["cuentas"][red] = {"estado": "creada", "usuario": u, "fecha": time.strftime("%Y-%m-%d")}
        self._guardar()
        self._diario("ajuste", f"Cuenta de {REDES[red]['nombre']} creada: @{u}")
        return {"ok": True}

    def _resumen(self) -> str:
        hechos = [TITULOS[p] for p in ORDEN if p in self.e["hechos"]]
        return (f"Nexus va por «{TITULOS[self.e['paso']]}» ({len(hechos)} de {len(ORDEN)} pasos hechos"
                + (f": {', '.join(hechos)}" if hechos else "") + "). Dime «sigue con nexus» para continuar.")

    def continuar(self) -> Respuesta:
        if self.ocupado:
            return Respuesta(f"Estoy en ello ({self.ocupado}); te aviso al terminar.")
        p = self.e["paso"]
        return getattr(self, f"_paso_{p}")()

    # ---------------------------------------------------------------- respuestas
    ORDENES = re.compile(r"^(que|como|cuando|donde|quien|cuanto|cual es|pon|ponme|abre|busca|apaga|enciende|sube|baja|"
                         r"para|dime|cuentame|llama|manda|envia|recuerda|haz una foto|hazme|reproduce|cierra)\b")

    def parece_respuesta(self, texto: str) -> bool:
        """Para no tomar como respuesta lo que es otra orden («qué tiempo hace» mientras espera el nombre)."""
        q = self.e.get("pregunta") or {}
        clave, t = q.get("clave", ""), normalizar(texto).strip(" .?¿!¡")
        palabras = len(t.split())
        if si_no(texto) or (numero(texto) and palabras <= 4):
            return True
        if clave in ("voz", "video_ok", "conexiones", "retrato"):
            return bool(re.search(r"\b(otr[oa]s?|repite|cambia\w*)\b", t)) and palabras <= 5
        if clave == "correo":
            return "@" in texto or "arroba" in t or bool(re.search(r"\b(salta\w*|luego|despues)\b", t))
        if self.ORDENES.match(t) and clave not in ("biblia", "bios"):
            return False
        limite = {"nombre": 3, "cuentas": 3, "idea": 14}.get(clave, 30)
        return palabras <= limite and not re.match(r"^(que|como|cuando|donde|quien|cuanto)\b", t)

    def responder(self, texto: str) -> Respuesta:
        q = self.e.get("pregunta") or {}
        self._diario("tu", texto)
        clave = q.get("clave", "")
        f = getattr(self, f"_resp_{clave}", None)
        if not f:
            self.e["pregunta"] = None
            return self.continuar()
        return f(texto, q)

    # ================================================================ 1. nombre
    def _paso_nombre(self) -> Respuesta:
        d = self._ia("Eres experto en marcas personales para redes sociales. Devuelve SOLO JSON.",
                     f"Propón 8 nombres para este personaje: {BASE} Deben ser cortos, fáciles de decir en español e "
                     "inglés, memorables, sin marcas registradas conocidas. Para cada uno, un usuario (handle) en "
                     "minúsculas sin espacios de máximo 15 caracteres. JSON: {\"nombres\": [{\"nombre\": \"…\", "
                     "\"usuario\": \"…\", \"por_que\": \"…\"}]}")
        lista = d.get("nombres", [])[:8]
        lista_txt = "; ".join(f"{i + 1}, {n['nombre']}" for i, n in enumerate(lista))
        return self._preguntar("nombre", f"Empezamos por el nombre del personaje. Propongo: {lista_txt}. "
                                         "¿Cuál eliges? Dime el número o dime tú otro nombre.", opciones=lista)

    def _resp_nombre(self, texto: str, q: dict) -> Respuesta:
        ops = q.get("opciones") or []
        n = numero(texto)
        if n and 1 <= n <= len(ops):
            elegido = ops[n - 1]
        else:
            nombre = re.sub(r"^(se llama|llamala|ponle|el nombre es|quiero|me gusta)\s+", "", texto.strip(), flags=re.I)
            nombre = nombre.strip(" .\"'«»")[:30]
            if not nombre or si_no(texto) == "no":
                return self._paso_nombre()
            elegido = {"nombre": nombre.title() if nombre.islower() else nombre,
                       "usuario": re.sub(r"[^a-z0-9_.]", "", normalizar(nombre).replace(" ", ""))[:15]}
        u = elegido["usuario"]
        self.e["id"].update(nombre=elegido["nombre"], usuario=u,
                            alternativas=[f"{u}.ia", f"{u}_ia", f"soy{u}", f"{u}oficial"])
        self._hecho("nombre")
        return Respuesta(f"Hecho: se llamará {elegido['nombre']} y su usuario será @{u} (si alguna red lo tiene "
                         f"cogido, usaremos @{u}.ia o @{u}_ia). " + self.continuar().texto)

    # ================================================================ 2. biblia
    def _crear_biblia(self, cambios: str = "") -> dict:
        previa = self.e["id"].get("biblia")
        d = self._ia("Eres guionista y director de marca de influencers virtuales. Devuelve SOLO JSON.",
                     f"Crea la biblia del personaje «{self.e['id']['nombre']}» (@{self.e['id']['usuario']}). Base: {BASE}\n"
                     + (f"Versión anterior: {json.dumps(previa, ensure_ascii=False)}\nCambios pedidos: {cambios}\n" if cambios else "")
                     + "JSON con: \"resumen\" (2 frases en español), \"apariencia_en\" (descripción física detallada EN "
                     "INGLÉS para generar imágenes coherentes: edad aparente adulta, pelo, ojos, piel, ropa típica, estilo; "
                     "sin desnudez), \"personalidad\" (3 rasgos), \"tono\" (cómo habla, con 3 muletillas suyas), "
                     "\"pilares\" (4 temas de contenido con ejemplo cada uno), \"nunca\" (5 cosas que nunca hace: incluye "
                     f"no mentir sobre lo que es si se lo preguntan, no contenido sexual explícito, no política), \"publico\" (a quién se "
                     f"dirige), \"aviso_ia\" (marca muy corta para la bio, 2-4 palabras, p. ej. «✦ creadora digital IA»), "
                     f"\"reglas_conversacion\" (cómo contesta comentarios y mensajes; regla obligatoria: {TRANSPARENCIA})",
                     max_tokens=1800)
        self.e["id"]["biblia"] = d
        self.e["id"]["apariencia_en"] = d.get("apariencia_en", "")
        self.e["id"]["aviso_ia"] = d.get("aviso_ia", "✦ creadora digital IA")
        d.setdefault("reglas_conversacion", TRANSPARENCIA)
        self._guardar()
        return d

    def _paso_biblia(self) -> Respuesta:
        d = self._crear_biblia()
        pil = ", ".join(p.get("tema", str(p)) if isinstance(p, dict) else str(p) for p in d.get("pilares", []))
        return self._preguntar("biblia", f"He escrito la biblia de {self.e['id']['nombre']}: {d.get('resumen', '')} "
                                         f"Temas: {pil}. Está entera en el panel de Nexus. ¿Te vale, o qué le cambio?")

    def _resp_biblia(self, texto: str, q: dict) -> Respuesta:
        if si_no(texto) == "si":
            self._hecho("biblia")
            return Respuesta("Biblia aprobada. " + self.continuar().texto)
        d = self._crear_biblia(texto)
        return self._preguntar("biblia", f"Cambiada: {d.get('resumen', '')} ¿Ahora sí, o cambio algo más?")

    # ================================================================ 3. retrato
    def _paso_retrato(self) -> Respuesta:
        fotos, _ = self._material()
        orden_cara = ("portrait", "closeup", "chair", "street", "motorbike", "mall")   # mejor cuanto antes salga
        caras = sorted((f for f in fotos if any(w in f["escena"] for w in orden_cara)),
                       key=lambda f: min(i for i, w in enumerate(orden_cara) if w in f["escena"]))[:4]
        if caras:                                         # sus fotos de verdad: de ahí sale la foto de perfil
            from PIL import Image, ImageOps
            carpeta = NX / "retratos"
            carpeta.mkdir(exist_ok=True)
            for v in carpeta.glob("candidata*.jpg"):
                v.unlink()
            ops = []
            for i, f in enumerate(caras):
                ruta = carpeta / f"candidata{i + 1}.jpg"
                with Image.open(f["ruta"]) as im:
                    ImageOps.fit(im.convert("RGB"), (720, 720), Image.LANCZOS, centering=(0.5, 0.2)).save(ruta, quality=92)
                ops.append({"ruta": str(ruta), "semilla": 0, "ref": f["archivo"]})
                self.enviar_foto(str(ruta), f"Candidata {i + 1}")
            return self._preguntar("retrato", f"Para la foto de perfil he recortado {len(ops)} de sus fotos (las tienes "
                                              "en el panel y en Telegram). ¿Cuál pongo? Dime el número.", opciones=ops)
        if not self.estudio:
            return Respuesta("No tengo el estudio de imágenes disponible.")
        ap = self.e["id"].get("apariencia_en", "")

        def trabajo():
            carpeta = NX / "retratos"
            carpeta.mkdir(exist_ok=True)
            hechas = []
            for i in range(4):
                semilla = random.randint(1, 2 ** 31 - 1)
                ruta = carpeta / f"candidata{i + 1}.jpg"
                try:
                    self.estudio.imagen(f"Portrait photo of {ap}. Head and shoulders, looking at camera, dark "
                                        "cinematic background with soft red rim light, sharp focus, photorealistic, "
                                        "social media profile picture", 1024, 1024, ruta, semilla)
                    hechas.append({"ruta": str(ruta), "semilla": semilla})
                    self.enviar_foto(str(ruta), f"Candidata {i + 1}")
                except Exception as ex:
                    self.log(f"nexus: retrato {i + 1}: {ex}")
            if not hechas:
                return "No he podido generar retratos ahora (el servicio de imágenes falla o se acabó el cupo de hoy)."
            self.e["pregunta"] = {"clave": "retrato", "t": time.time(), "opciones": hechas,
                                  "texto": "¿Cuál de los retratos es el personaje? Dime el número u «otros»."}
            self._guardar()
            return (f"Tengo {len(hechas)} retratos en el panel de Nexus (y en Telegram). ¿Cuál es "
                    f"{self.e['id']['nombre']}? Dime el número, u «otros» para hacer más.")
        self._en_hilo("retratos", trabajo)
        return Respuesta(f"Hago 4 retratos de {self.e['id']['nombre']}; tardo un par de minutos y te pregunto cuál te gusta.")

    def _resp_retrato(self, texto: str, q: dict) -> Respuesta:
        ops = q.get("opciones") or []
        n = numero(texto)
        if not (n and 1 <= n <= len(ops)):
            self.e["pregunta"] = None
            return self._paso_retrato()
        o = ops[n - 1]
        import shutil
        shutil.copy(o["ruta"], NX / "perfil.jpg")
        self.e["id"]["semilla"] = o["semilla"]
        self._hecho("retrato")
        return Respuesta(f"Elegida la {n}: es la foto de perfil (en el panel, «perfil.jpg»). " + self.continuar().texto)

    # ================================================================ 4. bios
    def _paso_bios(self) -> Respuesta:
        b = self.e["id"].get("biblia", {})
        d = self._ia("Eres copywriter de redes sociales. Devuelve SOLO JSON.",
                     f"Escribe la biografía de {self.e['id']['nombre']} (@{self.e['id']['usuario']}) para cada red, en "
                     f"español de España, en su tono ({b.get('tono', '')}). Personaje: {b.get('resumen', BASE)}. "
                     + (f"Cambios pedidos por el usuario: {b.get('notas_bios')}. " if b.get("notas_bios") else "")
                     + "Escríbela como la escribiría ella, en primera persona o en frases sueltas: NO describas su "
                     "tono ni su forma de hablar (nada de «sarcástica», «frases cortas»), enséñalo. Que no empiece por "
                     "«Vale» ni repita su nombre completo si ya está en el perfil. Que no gire en torno a la IA: solo una marca corta y discreta al final de cada bio (por "
                     f"ejemplo «{self.e['id'].get('aviso_ia', '✦ creadora digital IA')}»), lo mínimo que piden las redes. "
                     "Respeta el máximo de caracteres: "
                     + ", ".join(f"{k} {v['bio']}" for k, v in REDES.items())
                     + ". Para youtube, una descripción de canal de 3-4 frases. Añade \"email_firma\" (firma de correo "
                     "profesional para marcas, 3 líneas). JSON: {\"tiktok\": \"…\", \"instagram\": \"…\", \"youtube\": "
                     "\"…\", \"x\": \"…\", \"twitch\": \"…\", \"pinterest\": \"…\", \"facebook\": \"…\", \"email_firma\": \"…\"}",
                     max_tokens=1500)
        for k, v in REDES.items():
            if k in d:
                d[k] = self._humano(d[k], "bio", b.get("tono", ""), v["bio"])
        self.e["id"]["bios"] = d
        self._guardar()
        ej = d.get("instagram", "")
        return self._preguntar("bios", f"Bios listas para las {len(REDES)} redes y la firma de correo, con la marca de IA mínima al final. "
                                       f"La de Instagram dice: «{ej}». Las tienes en el panel para copiarlas. ¿Te valen, "
                                       "o qué cambio?")

    def _resp_bios(self, texto: str, q: dict) -> Respuesta:
        if si_no(texto) == "si":
            self._hecho("bios")
            return Respuesta("Bios aprobadas. " + self.continuar().texto)
        self.e["id"].setdefault("notas_bios", []).append(texto)
        BASE_EXTRA = "; ".join(self.e["id"]["notas_bios"])
        self.e["id"]["biblia"]["notas_bios"] = BASE_EXTRA
        return self._paso_bios()

    # ================================================================ 5. correo
    def _paso_correo(self) -> Respuesta:
        if not self.es_telegram():
            abrir_web("https://accounts.google.com/signup")
        u = self.e["id"]["usuario"]
        return self._preguntar("correo", f"Ahora el correo del personaje: te abro la página para crear un Gmail. Pon "
                                         f"como nombre {self.e['id']['nombre']} y, si está libre, {u}@gmail.com o "
                                         f"{u}.ia@gmail.com. La verificación con tu móvil y la contraseña las haces tú. "
                                         "Cuando lo tengas, dime la dirección.")

    def _resp_correo(self, texto: str, q: dict) -> Respuesta:
        t = texto.strip().lower().replace(" arroba ", "@").replace(" punto ", ".").replace(" ", "")
        m = re.search(r"[\w.+-]+@[\w-]+\.[\w.]+", t)
        if not m:
            if re.search(r"\b(salta|despues|luego)\b", normalizar(texto)):
                self._hecho("correo")
                return Respuesta("Vale, lo dejamos para luego. " + self.continuar().texto)
            return self._preguntar("correo", "No he entendido la dirección. Dímela así: «vexara punto ia arroba gmail "
                                             "punto com», o escríbemela por Telegram.")
        self.e["id"]["correo"] = m.group(0)
        self._hecho("correo")
        return Respuesta(f"Apuntado: {m.group(0)}. " + self.continuar().texto)

    # ================================================================ 6. cuentas
    def _paso_cuentas(self) -> Respuesta:
        falta = [k for k in REDES if k not in self.e["cuentas"]]
        if not falta:
            pend = [REDES[k]["nombre"] for k, v in self.e["cuentas"].items() if v.get("estado") != "creada"]
            self._hecho("cuentas")
            return Respuesta(("Cuentas repasadas" + (f"; quedan pendientes {', '.join(pend)} (cuando las tengas, dime "
                              "«nexus, ya tengo la cuenta de …»)" if pend else ": están todas") + ". ")
                             + self.continuar().texto)
        k = falta[0]
        if not self.es_telegram():
            abrir_web(REDES[k]["alta"])
        return self._preguntar("cuentas", f"Cuenta de {REDES[k]['nombre']} ({len(REDES) - len(falta) + 1} de "
                                          f"{len(REDES)}): te abro la página. Usuario: @{self.e['id']['usuario']}. "
                                          f"{GUIA_ALTA[k]} Cuando esté, dime el usuario que te ha quedado, o «saltar».",
                               red=k)

    def _resp_cuentas(self, texto: str, q: dict) -> Respuesta:
        k = q.get("red")
        t = normalizar(texto)
        if re.search(r"\b(salta\w*|despues|luego|no quiero)\b", t):
            self.e["cuentas"][k] = {"estado": "pendiente"}
        else:
            u = re.sub(r"^(es|el usuario es|me ha quedado|usuario)\s+", "", texto.strip(), flags=re.I)
            u = u.strip(" .@«»\"'").replace(" ", "").lower()
            if si_no(texto) == "si" or not u:
                u = self.e["id"]["usuario"]
            self.e["cuentas"][k] = {"estado": "creada", "usuario": u, "fecha": time.strftime("%Y-%m-%d")}
        self._guardar()
        return self._paso_cuentas()

    # ================================================================ 7. voz
    def _paso_voz(self, intento: int = 0) -> Respuesta:
        from nexus_video import voz_kokoro, voz_qwen_disenar

        def trabajo():
            ruta = NX / "muestra_voz.wav"
            texto = VOZ_TEXTO.format(n=self.e["id"].get("nombre", "Asuka").split()[0])
            if voz_qwen_disenar(texto, VOZ_DESC[intento % len(VOZ_DESC)], ruta):
                origen = "Qwen3-TTS (una voz propia, diseñada para ella)"
                self.e["voz_intento"] = intento
            elif voz_kokoro(texto, ruta):
                origen = "Kokoro"
            elif self.voz is not None:
                from nexus_video import voz_piper
                voz_piper(self.voz.voz, texto, ruta)
                origen = "Piper (provisional: instala Kokoro con bash ~/jarvis/instalar_voz_nexus.sh, suena mucho mejor)"
            else:
                return "No tengo ninguna voz disponible para el personaje."
            self.enviar_documento(str(ruta), "Voz del personaje")
            import subprocess
            subprocess.Popen(["pw-play", str(ruta)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            self.e["pregunta"] = {"clave": "voz", "t": time.time(), "texto": "¿Te vale esta voz?"}
            self._guardar()
            return f"Así suena {self.e['id']['nombre']} con {origen}. ¿Te vale esta voz?"
        self._en_hilo("voz", trabajo)
        return Respuesta("Preparo una muestra de la voz del personaje.")

    def _resp_voz(self, texto: str, q: dict) -> Respuesta:
        if re.search(r"\b(otr[oa]s?|cambia\w*|repite)\b", normalizar(texto)) or si_no(texto) == "no" \
                and "voz_intento" in self.e and self.e["voz_intento"] < len(VOZ_DESC) - 1:
            self.e["pregunta"] = None
            return self._paso_voz(self.e.get("voz_intento", 0) + 1)
        if si_no(texto) == "si" and "voz_intento" in self.e and (NX / "muestra_voz.wav").exists():
            import shutil                                     # esta muestra es SU voz para siempre
            shutil.copy(NX / "muestra_voz.wav", NX / "voz_ref.wav")
            self.e["id"]["voz_ref_texto"] = VOZ_TEXTO.format(n=self.e["id"].get("nombre", "Asuka").split()[0])
        if si_no(texto) == "no":
            self.e["pregunta"] = None
            self._guardar()
            return Respuesta("De acuerdo. Hoy las voces gratis que funcionan en este portátil son Kokoro y Piper; "
                             "cuando aprenda otra mejor te la propongo. Por ahora sigo con esta. "
                             + (self._hecho("voz") or self.continuar().texto))
        self._hecho("voz")
        return Respuesta("Voz elegida. " + self.continuar().texto)

    # ================================================================ 8. vídeos
    def _paso_primer_video(self) -> Respuesta:
        return self._paso_video()

    def _paso_video(self) -> Respuesta:
        b = self.e["id"].get("biblia", {})
        hechos = [v["titulo"] for v in self.e.get("videos", [])][-15:]
        d = self._ia("Eres estratega de contenido viral en TikTok, Reels y Shorts en España. Devuelve SOLO JSON.",
                     f"Personaje: {self.e['id']['nombre']}. {b.get('resumen', BASE)} Temas: {b.get('pilares', '')}. "
                     f"Ya hechos: {hechos}. Propón 5 ideas de vídeo corto (30-45 s) con gancho fuerte en los primeros 3 "
                     "segundos, en su tono, aprovechando lo que se habla ahora en gaming/anime/gym. JSON: {\"ideas\": "
                     "[{\"titulo\": \"…\", \"gancho\": \"…\"}]}")
        ideas = d.get("ideas", [])[:5]
        txt = "; ".join(f"{i + 1}, {x['titulo']}" for i, x in enumerate(ideas))
        return self._preguntar("idea", f"Ideas para el vídeo: {txt}. ¿Cuál hago? Dime el número o tu propia idea.",
                               opciones=ideas)

    def _resp_idea(self, texto: str, q: dict) -> Respuesta:
        ops = q.get("opciones") or []
        n = numero(texto)
        idea = ops[n - 1] if n and 1 <= n <= len(ops) else {"titulo": texto.strip(), "gancho": ""}
        self.e["pregunta"] = None
        self._guardar()

        def trabajo():
            from nexus_video import crear_corto, voz_piper
            b = self.e["id"].get("biblia", {})
            fotos, clips = self._material(tuple(k for k, v in (self.e.get("mezcla") or MEZCLA).items() if v))
            lugares = ", ".join(sorted({x["escena"] for x in fotos + clips}))
            ent = self._indice(ENTORNO)
            if ent:
                lugares += ("; y fotos de su mundo sin ella (úsalas en alguna escena si encaja, con esas palabras en "
                            "visual_en): " + "; ".join(sorted({x["escena"] for x in ent})))
            perras = re.search(r"jazm|leia|perra|perro", normalizar(idea["titulo"] + " " + idea.get("gancho", "")))
            fotos_perras = [x for x in ent if re.search(r"\b(dogs?|jazmin|leia)\b", normalizar(x.get("escena", "")))]
            if perras and len(fotos_perras) < 3:              # sin fotos de verdad suficientes, no salen (nada inventado)
                perras = None
                lugares += ". En este vídeo NO salen perros ni mascotas"
            if perras:
                lugares += (". IMPORTANTE: es un vídeo con sus perras Jazmín y Leia: al menos 3 escenas son de ellas "
                            "(su visual_en debe decir «dogs Jazmin and Leia» y el sitio: river, lake, beach o car), y "
                            "el vídeo trata de la idea, no de otra cosa")
            g = self._ia("Eres guionista de vídeos cortos virales. Devuelve SOLO JSON.",
                         f"Guion de un vídeo vertical de 30-45 segundos para {self.e['id']['nombre']} ({b.get('tono', '')}). "
                         f"Idea: {idea['titulo']}. Gancho: {idea.get('gancho', '')}. 4-6 escenas; cada escena: \"texto\" "
                         "(lo que dice: 2-3 frases en español de España, como si hablara a cámara en una story, con frases que se "
                         "enlazan y siguen el hilo de la escena anterior, conectores naturales —pues, total, que, al final, "
                         "encima—, algún comentario de pasada; nada telegráfico ni de anuncio. " + HABLA + ") y \"visual_en\" (qué se ve, EN "
                         "INGLÉS, con el personaje en un lugar concreto"
                         + (f", eligiendo entre estos lugares de los que hay fotos suyas: {lugares}" if lugares else "")
                         + "). A sus perras las llama «mis peques» (o por su nombre, Jazmín y Leia), con cariño. "
                         "REGLA: solo habla de ellas en las escenas en las que salen (su visual_en es de las perras); si "
                         "en el vídeo no salen, no las nombres. Termina con una llamada a seguir dicha con naturalidad. "
                         "Además "
                         "\"titulo\", \"caption\" (español, sin hablar de IA), \"hashtags\" (8, del tema del vídeo), "
                         f"\"titulo_youtube\" (máx 90 car.). Regla del personaje: {TRANSPARENCIA} "
                         "JSON: {\"titulo\": …, \"escenas\": [{\"texto\": "
                         "…, \"visual_en\": …}], \"caption\": …, \"hashtags\": […], \"titulo_youtube\": …}", max_tokens=2000)
            tono = b.get("tono", "")
            self._guion_humano(g, tono)                       # que suene a ella hablando, no a texto de IA
            g["caption"] = self._humano(g.get("caption", ""), "caption", tono, 300)
            carpeta = NX / "videos" / time.strftime("%Y%m%d-%H%M%S")
            reserva = (lambda tx, ruta: voz_piper(self.voz.voz, tx, ruta)) if self.voz is not None else None
            self._recoger_descargas()
            ref = NX / "voz_ref.wav"
            voz_ref = (ref, self.e["id"]["voz_ref_texto"]) if ref.exists() and self.e["id"].get("voz_ref_texto") else None
            ruta = crear_corto(g, self.e["id"], carpeta, self.estudio.imagen, voz_reserva=reserva, log=self.log,
                               fuente=self._fuente(set()), voz_ref=voz_ref, voz_propia=self._voz_asuka())
            (carpeta / "publicacion.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
            v = {"titulo": g.get("titulo", idea["titulo"]), "ruta": str(ruta), "carpeta": str(carpeta),
                 "fecha": time.strftime("%Y-%m-%d %H:%M"), "publicado": {}}
            self.e.setdefault("videos", []).append(v)
            self._diario("video", f"Vídeo creado: {v['titulo']}", ruta=v["ruta"], caption=g.get("caption", ""))
            self.e["pregunta"] = {"clave": "video_ok", "t": time.time(), "video": len(self.e["videos"]) - 1,
                                  "texto": "¿Te gusta el vídeo? Si me dices que sí, queda listo para publicar."}
            self._guardar()
            g["etiqueta_ia_red"] = True      # al publicar: casilla oficial «generado con IA» de cada red
            (carpeta / "publicacion.json").write_text(json.dumps(g, ensure_ascii=False, indent=1), encoding="utf-8")
            self.enviar_documento(str(ruta), f"{v['titulo']}\n\n{g.get('caption', '')}\n{' '.join(g.get('hashtags', []))}"
                                             "\n\nAl subirlo, activa la casilla de la red «contenido generado con IA» "
                                             "(TikTok: Más opciones → Contenido generado por IA; YouTube: contenido "
                                             "alterado o sintético → Sí; Instagram: Etiqueta de IA).")
            return (f"Vídeo terminado: «{v['titulo']}». Lo tienes en el panel de Nexus y en Telegram con su texto y "
                    "etiquetas. ¿Te gusta? Si me dices que sí, queda listo para publicar.")
        self._en_hilo("vídeo", trabajo)
        return Respuesta(f"Hago el vídeo «{idea['titulo']}»: guion, voz, imágenes y montaje. En este portátil tarda unos "
                         "5-10 minutos; te aviso.")

    def _resp_video_ok(self, texto: str, q: dict) -> Respuesta:
        i = q.get("video", -1)
        if si_no(texto) == "no":
            self.e["pregunta"] = None
            self._guardar()
            return Respuesta("Vale, lo descarto. Dime «nexus: otro vídeo» y hago otro, o dime qué cambiarías.")
        try:
            self.e["videos"][int(i)]["aprobado"] = True
        except (IndexError, KeyError, TypeError, ValueError):
            self.e["pregunta"] = None                 # el vídeo de la pregunta ya no está: no se vuelve a preguntar
            self._guardar()
            return Respuesta("Ese vídeo ya no lo tengo; en el panel están los que quedan.")
        if "primer_video" not in self.e["hechos"]:
            self._hecho("primer_video")
        else:
            self.e["pregunta"] = None
            self._guardar()
        return Respuesta("Aprobado. " + self.continuar().texto)

    # ================================================================ 9. conexiones
    def _paso_conexiones(self) -> Respuesta:
        return self._preguntar("conexiones",
                               "Para que publique yo sola hacen falta las conexiones oficiales, gratis, que cada red da "
                               "a sus creadores: YouTube con tu permiso de Google; Instagram con una página de Facebook "
                               "enlazada; X con una clave de desarrollador gratuita; TikTok y Pinterest piden revisar la "
                               "aplicación (unas semanas; mientras, te dejo cada vídeo listo y lo subes tú en dos minutos). "
                               "Empezamos por YouTube, que es la más rápida. ¿Lo hacemos ahora?")

    def _resp_conexiones(self, texto: str, q: dict) -> Respuesta:
        if si_no(texto) == "si":
            self.e["conexiones_pedidas"] = True
            self._hecho("conexiones")
            return Respuesta("Apuntado: la conexión con YouTube es lo siguiente que preparo (la publicación automática "
                             "se activa red a red). " + self.continuar().texto)
        self._hecho("conexiones")
        return Respuesta("Lo dejamos para más adelante. " + self.continuar().texto)

    # ================================================================ 10. rutina
    def _paso_rutina(self) -> Respuesta:
        if self.e["id"].get("calendario"):
            return Respuesta(self._resumen() + " La rutina está en marcha: cada lunes te propongo el plan de la semana.")
        b = self.e["id"].get("biblia", {})
        d = self._ia("Eres estratega de redes sociales. Devuelve SOLO JSON.",
                     f"Plan semanal realista para {self.e['id']['nombre']} ({b.get('resumen', BASE)}) para una persona "
                     "que dedica 30 minutos al día, con vídeos hechos por IA: 4 vídeos cortos por semana (el mismo en "
                     "TikTok, Reels y Shorts), 3 posts en X, 3 pines en Pinterest, 1 correo a la lista cada 2 semanas. "
                     "Horas buenas en España. JSON: {\"semana\": [{\"dia\": \"lunes\", \"tareas\": [\"…\"]}]}")
        self.e["id"]["calendario"] = d.get("semana", [])
        self._hecho("rutina")
        return Respuesta("Plan semanal listo en el panel: 4 vídeos, 3 posts en X, 3 pines y un correo cada dos semanas. "
                         "Cuando quieras otro vídeo, dime «nexus: otro vídeo».")

    # ---------------------------------------------------------------- panel
    def _refrescar_todo(self) -> None:
        """El botón ⟳ del panel: comentarios, estadísticas, seguidores y la bóveda de Obsidian, de una vez."""
        for paso in (self.leer_comentarios, self.actualizar_rendimiento):
            try:
                paso()
            except Exception as ex:
                self.log(f"nexus: refrescar: {ex!r}"[:200])
        try:
            from nexus_publicar import estadisticas
            self._stats, self._stats_t = estadisticas(), time.time()
        except Exception:
            pass
        try:
            import boveda
            boveda.exportar()
        except Exception:
            pass
        self.e["refrescado"] = time.strftime("%H:%M")
        self._guardar()

    @staticmethod
    def miniatura(rel: str, ancho: int = 360) -> Path | None:
        """Miniatura JPEG (foto o fotograma de vídeo), en caché. Si el archivo se apartó a descartadas, la busca allí."""
        import hashlib, subprocess
        ancho = max(80, min(int(ancho), 1080))
        f = (NX / rel).resolve()
        if NX.resolve() not in f.parents:
            return None
        if not f.is_file():
            alt = NX / "descartadas" / Path(rel).name
            if not alt.is_file():
                return None
            f = alt
        cache = NX / ".mini" / (hashlib.md5(f"{f}:{f.stat().st_mtime}:{ancho}".encode()).hexdigest() + ".jpg")
        if cache.is_file():
            return cache
        cache.parent.mkdir(exist_ok=True)
        args = ["ffmpeg", "-v", "error", "-y"]
        if f.suffix.lower() in (".mp4", ".mov", ".webm", ".mkv"):
            args += ["-ss", "1"]
        args += ["-i", str(f), "-frames:v", "1", "-vf", f"scale='min({ancho},iw)':-2", "-q:v", "6", str(cache)]
        try:
            subprocess.run(args, capture_output=True, timeout=40)
        except (OSError, subprocess.SubprocessError):
            return None
        return cache if cache.is_file() else None

    def datos_panel(self) -> dict:
        e = dict(self.e)
        e["titulos"] = TITULOS
        e["orden"] = ORDEN
        e["redes"] = {k: v["nombre"] for k, v in REDES.items()}
        e["enlaces"] = {k: {"perfil": v["perfil"]} for k, v in REDES.items()}
        e["retratos"] = sorted(p.name for p in (NX / "retratos").glob("*.jpg")) if (NX / "retratos").exists() else []
        e["perfil"] = (NX / "perfil.jpg").exists()
        e["portadas"] = self.e.get("portadas", [])
        hoy = time.strftime("%Y-%m-%d")
        e["cola"] = [c for c in self.e.get("cola", []) if c.get("estado") == "pendiente"
                     or (c.get("dia") == hoy and c.get("estado") == "publicado")]
        e["prompts_pendientes"] = len(self.e.get("prompts_fotos", []))
        e["prompts_lista"] = [p["es"][:160] for p in self.e.get("prompts_fotos", [])]
        e["todo_hecho"] = all(p in self.e.get("hechos", []) for p in ORDEN)
        e["youtube"] = self.youtube.estado() if self.youtube else {"conectado": False}
        e["comentarios"] = [c for c in self.e.get("comentarios", []) if not c.get("ignorado")][-60:]
        e["subida"] = {k: v["subir"] for k, v in SUBIR.items()}
        e["conectadas"] = self.redes_conectadas()
        e["auto_publicar"] = self.e.get("auto_publicar", True)
        e["web_admin"] = self._web_admin()                                # 29/12: administración de la web de Asuka
        e["aprobacion"] = self.e.get("aprobacion", True)                 # 17/12: el panel enseña qué ya está aprobado
        e["aprobacion_horas"] = float(self.e.get("aprobacion_horas") or 2)
        try:                                                 # 21/12: si cambia ui/nexus.html, la pestaña se recarga sola
            e["ui_v"] = str(int((Path(__file__).parent / "ui" / "nexus.html").stat().st_mtime))
        except OSError:
            e["ui_v"] = ""
        pp = NX / "portadas" / "perfil_1080.jpg"
        e["portadas_v"] = str(int(pp.stat().st_mtime)) if pp.exists() else ""
        e["referencias"] = self._indice(REF)
        e["clips"] = self._indice(CLIPS)
        if time.time() - getattr(self, "_stats_t", 0) > 3600:          # seguidores: una consulta por hora
            self._stats_t = time.time()

            def _stats():
                try:
                    from nexus_publicar import estadisticas
                    self._stats = estadisticas()
                except Exception:
                    pass
            threading.Thread(target=_stats, daemon=True, name="nexus-stats").start()
        e["estadisticas"] = getattr(self, "_stats", {})
        e["mezcla"] = self.e.get("mezcla") or MEZCLA
        e["diario"] = self._leer_diario()
        if time.time() - getattr(self, "_archivos_t", 0) > 300:   # recorrer todo el material cada 10 s pesaba
            tipos = {".jpg", ".jpeg", ".png", ".webp", ".mp4", ".wav"}
            self._archivos = sorted((str(f.relative_to(NX)) for f in NX.rglob("*") if f.suffix.lower() in tipos
                                     and f.is_file() and not f.name.startswith(("esc", "junto", "voz", "img", "metraje"))
                                     and ".mini" not in f.parts and "kaggle" not in f.parts), reverse=True)[:400]
            self._archivos_t = time.time()
        e["archivos"] = self._archivos
        filas = sorted(self.e.get("rendimiento", []), key=lambda r: -(r.get("puntos") or 0))[:5]
        e["mejores"] = [{k: r.get(k) for k in ("texto", "tipo", "hora", "reach", "puntos", "url")} for r in filas]
        e["ocupado"] = self.ocupado
        ident = self.e.get("id", {})
        e["id"] = {k: ident[k] for k in ("nombre", "usuario", "biblia", "calendario") if k in ident}
        return {k: e[k] for k in PANEL if k in e}          # solo lo que pinta el panel (lo interno no viaja al móvil)
