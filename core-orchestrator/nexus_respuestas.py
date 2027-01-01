"""Respuestas de Asuka a comentarios y mensajes (01/01/2027).

Dani: «las respuestas son malas, no tienen relación; que responda de forma más lógica, que tenga relación y con un toque
pícaro, gracioso e hiperrealista». Lo que fallaba: la IA no sabía qué había en la publicación (en YouTube solo le
llegaba el número del vídeo), no miraba el idioma, contestaba «¡De nada!» a un corazón, terminaba siempre con una
pregunta de manual, seguía el juego a tiendas que mandaban spam y una vez habló de «arrancar el 2024».

Cómo va ahora:
  1. Contexto de verdad: el texto de la publicación y qué se ve en ella (de la cola de Athena y del índice de fotos),
     lo que ya habló con esa persona y, en privados, la conversación.
  2. La IA escribe 3 respuestas distintas con la voz de Asuka y ejemplos buenos y malos delante.
  3. Otra pasada hace de jueza: elige la que más tiene que ver con el comentario y suena más a persona, o ninguna.
  4. Un filtro final quita lo que delata a un bot (años equivocados, «de nada» sin que den las gracias, preguntas de
     relleno, emojis de más).

  proponer(nx, c) → {"responder": bool, "clase": "simple|pregunta|otro", "respuesta": str, "motivo": str}
"""
from __future__ import annotations

import json
import re
import time
from pathlib import Path

NX = Path.home() / "jarvis/nexus"

# tiendas, estafas y bots: ni se contestan
SPAM = re.compile(r"(?i)\b(collection|colecci[oó]n(es)? nuev|our (store|shop|products?)|nuestr[oa]s? (tienda|productos|"
                  r"colecci)|promot(e|ion)|promoci[oó]n|collab(oration)?|brand ambassador|embajador|dm (us|me)|"
                  r"check (my|our) (page|profile|bio)|mira mi perfil|crypto|bitcoin|forex|invest|inversi[oó]n|"
                  r"giveaway|sorteo|discount|descuento|link in bio|luxury|lujo|designer bags?|bolsos de dise)")

# quedar, verse, citas: ni sola ni con gracia; eso lo ve Dani
QUEDAR = re.compile(r"(?i)\b(juntos|juntas|quedar|quedamos|vernos|nos vemos|cita|salir conmigo|tu n[uú]mero|"
                    r"whats\w*|telegram|te invito|vente|ven a)\b")

IDIOMAS = {  # palabras que delatan el idioma y cómo empieza ella la respuesta
    "pt": (r"\b(voc[eê]|linda|lind[ií]ssima|obrigad|muito|beijos?|beijinhos|deus|perfei[cç][aã]o|adoro|parab[eé]ns)\b",
           "obrigada!", r"(?i)obrigad|beij|muito|voc[eê]"),
    "fr": (r"\b(magnifique|beaut[eé]|tr[eè]s|belle|jolie|bonjour|tu es|c'est|merci)\b", "merci!", r"(?i)merci|tr[eè]s|belle"),
    "en": (r"\b(the|you|your|beautiful|gorgeous|love|what|which|is|are|so|pretty|nice|game|happy)\b", "thank you!",
           r"(?i)\b(thank|you|the|so|haha|lol|it's|i'm)\b"),
    "it": (r"\b(bellissima|sei|ciao|grazie|bella|molto|auguri)\b", "grazie!", r"(?i)grazie|bell|ciao"),
    "de": (r"\b(sch[oö]n|wundersch[oö]n|hallo|danke|du bist|sehr)\b", "danke!", r"(?i)danke|sch[oö]n"),
    "tr": (r"\b([cç]ok|g[uü]zel|te[sş]ekk|merhaba|sen|ne)\b", "teşekkürler!", r"(?i)te[sş]ekk|[cç]ok|g[uü]zel"),
}
ESPANOL = re.compile(r"(?i)\b(que|qué|eres|muy|guapa|hola|cómo|como|pero|para|los|las|una|estás|preciosa|jaja)\b")


def idioma(texto: str) -> str:
    t = texto.lower()
    if ESPANOL.search(t):
        return "es"
    mejor, n = "es", 0
    for k, (rx, _, _) in IDIOMAS.items():
        c = len(re.findall(rx, t))
        if c > n:
            mejor, n = k, c
    return mejor


def _en_su_idioma(cands: list[str], elegida: str, lang: str) -> str:
    """Si escribe en otro idioma y la elegida no lo usa: otra candidata que sí, o se le pone su «gracias» delante."""
    if lang == "es" or lang not in IDIOMAS:
        return elegida
    _, saludo, rx = IDIOMAS[lang]
    if re.search(rx, elegida):
        return elegida
    otra = next((x for x in cands if re.search(rx, x)), None)
    return otra or f"{saludo} {elegida[:1].lower()}{elegida[1:]}"


EJEMPLOS = """EJEMPLOS (comentario → buena respuesta de Asuka · por qué):
- [foto: ella en la moto de noche] «Qué guapa 😍» → «la moto sale más guapa, pero te lo acepto 😌» · pícara, habla de la foto
- [foto: jugando a la consola con manta] «❤️❤️» → «eso es que tú también pierdes al final del nivel, no?» · corazón = reacción a la foto, no «gracias»
- [vídeo: gimnasio, peso muerto] «Cuánto levantas?» → «lo justo para no quedar mal delante del espejo jajaja 60 en peso muerto» · contesta de verdad
- [foto: café en Triana] «Dónde es eso?» → «en triana, el sitio de siempre. el café regular, las vistas un 10» · concreta, con humor
- [cualquiera] «Eres real?» → «soy una IA, pero las ojeras de los lunes me salen igual de reales 🙃» · nunca niega ser IA
- [foto: look oscuro] «Pareces una villana de anime» → «es la idea. la villana que al final tenía razón» · sigue la broma
- [vídeo de baile] «jajajaja no sabes bailar» → «lo sé, y aun así aquí estoy, sin vergüenza ninguna» · se ríe de sí misma, sin ofenderse
- [felicitación] «Feliz año guapa!» → «feliz año! que este venga con menos lunes y más viernes» · natural, del día que es
- [en portugués] «você é linda demais» → «obrigada!! me has alegrado la tarde 🫶» · saluda en su idioma y sigue cercana
- [en inglés] «Which game is that?» → «it's elden ring, and yes, i died like 40 times on that boss» · contesta en inglés
- [piropo subido de tono] → responder=false · nada sexual
- [tienda o marca ofreciendo productos] → responder=false · spam
MAL (no hagas esto): «¡De nada!» a un emoji · «¡Gracias por tu comentario!» · «¿Qué te ha parecido lo que he compartido?» ·
«¿Qué plan tienes para hoy?» metido porque sí · responder en español a quien escribe en otro idioma sin saludarle en el
suyo · hablar de un año que no es el actual · respuestas que valdrían para cualquier foto."""


def _corto(url: str) -> str:
    m = re.search(r"instagram\.com/(?:reel|p|tv)/([A-Za-z0-9_-]+)|(?:shorts/|v=|youtu\.be/)([A-Za-z0-9_-]{6,})",
                  url or "")
    return (m.group(1) or m.group(2)) if m else ""


def contexto_publicacion(nx, c: dict) -> str:
    """Qué hay en la publicación donde comentan: texto, tipo y qué se ve (escena de la foto)."""
    clave = c.get("video", "") if c.get("red") == "youtube" else _corto(c.get("url", ""))
    pub = None
    if clave:
        for x in reversed(nx.e.get("cola", [])):
            if clave in str(x.get("url", "")):
                pub = x
                break
    partes = []
    if pub:
        partes.append(f"tipo: {pub.get('tipo')} ({pub.get('origen') or 'publicación'}), del {pub.get('dia')}")
        if pub.get("titulo"):
            partes.append(f"título: {pub['titulo'][:120]}")
        if pub.get("texto") and "sin texto" not in pub["texto"]:
            partes.append(f"texto que puso ella: «{pub['texto'][:300]}»")
        st = Path(pub.get("archivo", "")).name.split(".")[0]
        try:
            f = next((r for r in nx._indice(NX / "referencias") if Path(r.get("archivo", "")).stem == st), None)
        except Exception:
            f = None
        if f:
            que = f.get("momento") or f.get("escena") or f.get("descripcion") or ""
            if que:
                partes.append(f"qué se ve: {str(que)[:220]}")
    elif c.get("video") and c.get("red") != "youtube":
        partes.append(f"texto de la publicación: «{c['video'][:300]}»")
    return "; ".join(partes) or "no consta (no inventes qué sale)"


def historial(nx, c: dict) -> str:
    previos = [x for x in nx.e.get("comentarios", []) if x.get("autor") == c.get("autor") and x.get("id") != c.get("id")
               and x.get("respondido")][-3:]
    return " | ".join(f"dijo «{x['texto'][:90]}» y ella contestó «{x['respondido'][:90]}»" for x in previos) or "ninguna"


def _limpiar(r: str, comentario: str, privado: bool) -> str:
    r = (r or "").strip().strip('"«»').strip()
    r = re.sub(r"\s*\n+\s*", " ", r)
    año = time.strftime("%Y")
    r = re.sub(r"(?i)\b(feliz|arrancar el|empezar el|este|el nuevo|el|del) (año )?20[12]\d\b",
               lambda m: m.group(0)[:-4] + año, r)             # «¿plan para arrancar el 2024?» salió una vez
    if not re.search(r"(?i)gracias|thank|obrigad|grazie|merci|danke", comentario):
        r = re.sub(r"(?i)^¡?de nada[!.,]*\s*", "", r)
    r = re.sub(r"(?i)^¡?gracias por (tu|el) (comentario|mensaje)[!.,]*\s*", "", r)
    # preguntas de relleno al final («¿qué te ha parecido?», «¿qué plan tienes?») fuera, salvo en privado
    relleno = r"\s*¿(qu[eé] (te ha|te han|opinas|tal|plan|has hecho|me dices)|c[oó]mo (va|te va|est[aá]s)|y t[uú]\??)[^?]*\?\s*$"
    if not privado or re.search(relleno, r, re.I):
        r2 = re.sub(relleno, "", r, flags=re.I).strip()
        r = r2 or r
    emojis = re.findall(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", r)
    for e in emojis[1:]:
        r = r.replace(e, "", 1)
    return re.sub(r"\s{2,}", " ", r).strip()


def proponer(nx, c: dict) -> dict:
    texto = (c.get("texto") or "").strip()
    privado = c.get("tipo") == "privado"
    spam = nx.e.setdefault("spam_autores", [])
    if not texto or c.get("autor") in spam:
        return {"responder": False, "clase": "otro", "respuesta": "", "motivo": "vacío o autor de spam"}
    if QUEDAR.search(texto):
        return {"responder": False, "clase": "otro", "respuesta": "", "motivo": "propone quedar o verse: lo ve Dani"}
    if SPAM.search(texto):                              # una tienda que escribe una vez, escribe veinte: fuera del todo
        spam.append(c.get("autor"))
        del spam[:-300]
        return {"responder": False, "clase": "otro", "respuesta": "", "motivo": "spam"}
    b = nx.e["id"].get("biblia", {})
    nombre = nx.e["id"].get("nombre", "Asuka")
    try:
        edad = nx.edad_asuka()
    except Exception:
        edad = ""
    hoy = time.strftime("%A %d de %B de %Y")
    try:
        temporada = nx.temporada()["es"][:160]
    except Exception:
        temporada = ""
    persona = (f"Eres {nombre}, {edad} años, de Sevilla. {b.get('resumen', '')} Tono de siempre: {b.get('tono', '')}. "
               "Eres una creadora hecha con IA y lo dices sin problema si preguntan; nunca lo niegas.")
    estilo = ("CÓMO RESPONDES: como una chica real contestando desde el móvil, con un toque pícaro y gracioso: ironía, "
              "algo de vacile cariñoso, reírte de ti misma. Hiperrealista: detalles concretos de tu vida (el gimnasio, la "
              "moto, el juego que tienes a medias, el frío de Sevilla, el café…) solo si pegan con lo que te dicen. "
              "La respuesta contesta a LO QUE DICE esa persona (un piropo se contesta como piropo, una pregunta se contesta); "
              "la publicación es el contexto para darle gracia, no para hablar de otra cosa. Corta: 4-16 palabras (privados "
              "hasta 25). Minúsculas a menudo, como mucho un emoji, sin «¡» en cada frase. Pregunta solo si sale natural "
              "(casi nunca). IDIOMA: si la persona no escribe en español, la respuesta EMPIEZA en su idioma (merci!, thank you!, "
              "obrigada!, grazie!, danke!…) y puede seguir en ese idioma o en español sencillo. A un piropo: acéptalo con "
              "gracia o ironía y, si puedes, engánchalo a lo que sale en la publicación. A un saludo o felicitación: "
              "devuélvelo con un giro. Si te preguntan qué tal estás o qué haces, contesta con algo concreto y creíble de tu día "
              "de hoy (hiperrealista), nunca un «bien, ¿y tú?» a secas. Sin necesitar nada de nadie (nada de «no me olvides», «ponme en favoritos»). "
              "No copies los detalles de los ejemplos (ni café, ni Triana, ni el peso muerto) si no vienen a cuento: "
              "los detalles salen de la publicación o de lo que te dicen. "
              "Pícara NO es sexual: nada de insinuaciones, ni de coquetear con quien se pone intenso. Nunca prometas "
              "nada, ni des datos, ni enlaces, ni quedes con nadie.")
    situacion = (f"Hoy es {hoy}. {temporada}\n"
                 + (f"MENSAJE PRIVADO de {c.get('autor')}. Conversación hasta ahora: {c.get('hilo') or 'ninguna'}.\n"
                    if privado else
                    f"Comentario en {c.get('red', '')}. Publicación: {contexto_publicacion(nx, c)}.\n")
                 + f"Lo que ya habéis hablado otras veces: {historial(nx, c)}.\n"
                 f"Escribe {c.get('autor')}: «{texto[:500]}»")
    r = nx._ia(persona + " Devuelve SOLO JSON.",
               f"{estilo}\n\n{EJEMPLOS}\n\n{situacion}\n\n"
               "No contestes (responder=false) a insultos, spam, tiendas, nada sexual o romántico insistente, a quien "
               "pide quedar o datos, ni si parece un menor, ni a TIENDAS o MARCAS que te quieren vender algo aunque lo "
               "disfracen de charla (responder=false y spam=true). clase: \"simple\" (emojis, piropo, saludo, ánimo), "
               "\"pregunta\" (pregunta algo) u \"otro\". Si contestas, escribe 3 respuestas MUY distintas entre sí. "
               'JSON: {"responder": true/false, "spam": true/false, "clase": "simple|pregunta|otro", '
               '"idioma": "es|en|pt|fr|…", "candidatas": ["…", "…", "…"]}', max_tokens=500)
    if r.get("spam"):
        spam.append(c.get("autor"))
        del spam[:-300]
    if not r.get("responder") or not r.get("candidatas"):
        return {"responder": False, "clase": str(r.get("clase", "otro")), "respuesta": "", "motivo": "la IA no contesta"}
    cands = [str(x) for x in r["candidatas"] if str(x).strip()][:3]
    elegida, motivo = cands[0], "primera"
    try:
        j = nx._ia("Eres una editora exigente de redes sociales. Devuelve SOLO JSON.",
                   f"{situacion}\n\nRespuestas posibles de {nombre}:\n"
                   + "\n".join(f"{i + 1}. {x}" for i, x in enumerate(cands))
                   + "\n\nElige la que (1) contesta a lo que dice esa persona (no a la publicación) y con la publicación, (2) suena "
                     "más a persona real y nada a bot o a marca, (3) tiene gracia o picardía sin ser sexual, (4) está en "
                     "el idioma correcto (si la persona no escribe en español, tiene que empezar en su idioma: «" + str(r.get("idioma", "")) + "» es su idioma) y no dice nada falso (años, datos). Si ninguna vale, 0. "
                     'JSON: {"mejor": 0-3, "por_que": "corto"}', max_tokens=200)
        k = int(j.get("mejor", 1))
        if k == 0:
            return {"responder": False, "clase": str(r.get("clase", "otro")), "respuesta": "",
                    "motivo": "ninguna valía: " + str(j.get("por_que", ""))[:100], "candidatas": cands}
        if 1 <= k <= len(cands):
            elegida, motivo = cands[k - 1], str(j.get("por_que", ""))[:120]
    except Exception:
        pass
    elegida = _en_su_idioma(cands, elegida, idioma(texto))
    resp = _limpiar(elegida, texto, privado)
    return {"responder": bool(resp), "clase": str(r.get("clase", "otro")), "respuesta": resp, "motivo": motivo,
            "candidatas": cands}
