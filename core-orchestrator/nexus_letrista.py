"""Letrista de Asuka (01/01/2027): el prompt de «director creativo musical» que pasó Dani, adaptado a Athena.

Qué se ha tomado del prompt de Dani y cómo se ha adaptado:
  · Motor de calendario: cada mes tiene sus emociones y escenas de España (y de Sevilla, que es la de Asuka). La fiesta
    del día manda (fiestas.py); si no hay, manda la época. Nunca la fiesta «como pegatina»: escenas, sonidos y olores.
  · Rotación de modos (íntimo / pista / costumbrista / nocturno): no se repite el modo de la canción anterior, y cada
    modo tiene sus estilos (con tres nuevos: cantautor, rumba indie y synth-pop nocturno).
  · Reglas de viralidad: gancho en las 2 primeras líneas, un conflicto humano claro, un detalle hiper-concreto que lo
    sostiene, contraste verso íntimo / estribillo coreable, y el estribillo final con un giro.
  · Español de España natural y cantable (sinalefas, acentos, respiraciones), sin clichés.
  · Paquete: concepto, modo y por qué, BPM, producción, gancho para TikTok (texto en pantalla + fragmento exacto) y un
    estribillo alternativo. Se guarda con la canción para los reels.
Lo que NO se copia tal cual (y por qué):
  · Las notas de interpretación entre paréntesis dentro de la letra: ACE-Step las CANTA. La interpretación va en la
    descripción de producción (en inglés), que es lo que entiende el generador.
  · Las etiquetas en español ([Verso 1]…): ACE-Step entiende las inglesas ([Verse 1]…). La web las enseña en español.
  · El prompt para Suno/Udio: Athena genera con ACE-Step 1.5 en Kaggle (gratis).
Y se añade una segunda pasada de «productora exigente» que revisa la letra contra esas reglas y la corrige.
"""
from __future__ import annotations

import datetime
import re

ESTACIONES = {
    1: "Año Nuevo, Reyes, la cuesta de enero, frío seco y niebla por la mañana en el Guadalquivir: propósitos que ya "
       "se rompen, reencuentros a medias, el silencio después del ruido, ahorrar y sobrevivir por dentro",
    2: "Carnaval (chirigotas de Cádiz), San Valentín, Día de Andalucía, final del invierno, naranjos en flor: el "
       "disfraz como refugio, amor sin épica, deseo contenido, ganas de calle",
    3: "equinoccio, olor a azahar, primeros días de terraza, Cuaresma y ensayos de costaleros de madrugada: renacer, "
       "promesas frágiles, nervios de lo que viene",
    4: "Semana Santa (con respeto: incienso, tambores, silencio de madrugada), lluvias de abril, Feria de Abril "
       "(farolillos, rebujito, sevillanas hasta el amanecer): devoción, culpa y catarsis, o euforia de caseta",
    5: "Cruces de mayo, Rocío, flores en los balcones, exámenes, primer calor de verdad: euforia corta, primeros "
       "desvelos, piel al descubierto, el curso que se acaba",
    6: "noche de San Juan (hogueras, la playa), Corpus, fin de curso, el calor que aprieta en Sevilla: deseos "
       "escritos en papel que se queman, amores que empiezan con fecha de caducidad",
    7: "verano, Velá de Triana, chiringuitos, piscina, siesta con persiana bajada, operación salida: carretera, "
       "amores de agosto, nostalgia anticipada",
    8: "agosto a 45 grados, ciudad vacía, fiestas de pueblo, la vuelta en el coche: amores que se acaban, fotos que "
       "no se suben, nostalgia",
    9: "vuelta a la rutina, Feria de Coria, primeras lluvias, el olor a tierra mojada: reinicio, despedida del "
       "verano, melancolía elegante",
    10: "otoño, cambio de hora, Pilar y Hispanidad, Halloween, anochece antes: rutina que aprieta, desamores de "
        "ciudad, madrugadas largas",
    11: "Todos los Santos, velas, castañas asadas, niebla, manta y serie: memoria, los que faltan, refugio en casa, "
        "cuentas pendientes",
    12: "puentes, luces de Navidad en la calle Tetuán, zambomba, Nochebuena, Nochevieja y las uvas: euforia "
        "obligatoria contra soledad de verdad, sillas vacías, brindis a medias, balance del año",
}

MODOS = {
    "intimo": {"nombre": "Íntimo / acústico", "generos": ["cantautor", "lofi", "bachata"],
               "como": "voz en primer plano, confesión en primera persona, dinámica contenida",
               "meses": (1, 9, 10, 11)},
    "pista": {"nombre": "Pista / radio", "generos": ["pop", "himno", "poptrap", "anime", "rock"],
              "como": "estribillo para gritarlo, subida de tensión antes del estribillo",
              "meses": (5, 6, 7, 12)},
    "costumbrista": {"nombre": "Costumbrista / raíz moderna", "generos": ["rumba_indie", "cumbia", "salsa"],
                     "como": "palmas, guitarras mediterráneas, ironía tierna de barrio",
                     "meses": (2, 4, 5, 8)},
    "nocturno": {"nombre": "Nocturno / alternativo", "generos": ["synthpop_nocturno", "rap", "metal", "punk", "vikinga"],
                 "como": "bajos densos, reverbs largas, tensión contenida, ciudad de madrugada",
                 "meses": (1, 3, 10, 11)},
}

GENEROS_NUEVOS = {
    "cantautor": {"prompt": "intimate spanish singer-songwriter ballad, fingerpicked acoustic guitar and soft piano, "
                            "close-miked breathy female vocals, minimal arrangement, emotional build in the last chorus",
                  "bpm": 76, "look": "íntima: jersey grande, luz de lámpara, habitación con guitarra, ventana con lluvia"},
    "rumba_indie": {"prompt": "modern spanish rumba indie pop, rumba flamenca guitar, palmas hand claps, cajón, warm "
                              "bass, soft brass, mediterranean sunny groove, sing-along chorus", "bpm": 104,
                    "look": "de barrio: vestido de flores y chaqueta vaquera, plaza con naranjos, tarde dorada"},
    "synthpop_nocturno": {"prompt": "dark synth-pop in spanish, deep analog bass, gated drums, long reverbs, moody "
                                    "night city atmosphere, tense verses and a cathartic chorus", "bpm": 112,
                          "look": "noche de ciudad: abrigo negro, neones reflejados en el asfalto mojado"},
}

CLICHES = ("corazón roto", "alma gemela", "mil pedazos", "cielo azul", "volar alto", "brillar como una estrella",
           "fuego en el alma", "contra viento y marea", "sin ti no soy nada", "latir a mil", "magia", "destino",
           "para siempre jamás", "luna llena de", "besos de miel")


def modo_de(genero: str) -> str:
    for k, m in MODOS.items():
        if genero in m["generos"]:
            return k
    return "costumbrista" if genero in ("villancico_flamenco", "sevillanas", "rumba", "fandangos", "copla") else (
        "intimo" if genero in ("marcha_procesional", "romantica", "reyes") else "pista")


def elegir_modo(hist: list, mes: int | None = None) -> str:
    """El modo de la época que no sea el de la última canción (regla de Dani: nunca dos seguidas con el mismo)."""
    mes = mes or datetime.date.today().month
    ultimo = hist[-1].get("modo") if hist else ""
    usados = [h.get("modo") for h in hist[-8:]]
    candidatos = [k for k in MODOS if k != ultimo]
    return min(candidatos, key=lambda k: (0 if mes in MODOS[k]["meses"] else 1, usados.count(k)))


def _limpia_produccion(p: str) -> str:
    p = re.sub(r"(?i)\b(in the style of|style of|like|by|inspired by)\s+[A-Z][\w'&.]*(\s+[A-Z][\w'&.]*)*", "", p or "")
    p = re.sub(r"[^\w\s,\-/']", " ", p)
    return re.sub(r"\s+", " ", p).strip().lower()[:200]


def escribir(nx, genero: str, tema: str, modo: str, fi: dict | None, titulos: str) -> dict:
    """La canción completa con el paquete de lanzamiento. {} si la IA no da una letra decente."""
    g = nx_generos(nx)[genero]
    m = MODOS.get(modo) or MODOS[modo_de(genero)]
    hoy = datetime.date.today()
    epoca = ESTACIONES[hoy.month]
    try:
        tiempo = nx.temporada().get("es", "")[:200]
    except Exception:
        tiempo = ""
    if tema.startswith("fiesta:"):
        eje = (f"EJE: la fiesta de hoy ({fi['nombre'] if fi else tema}). Cómo la vive ella en Sevilla, felicitando a "
               "quien la escucha" + (" (con mucho respeto: nada de bromas)" if fi and fi.get("respeto") else "") + ".")
    elif tema.startswith("temporada"):
        eje = (f"EJE: la época de hoy en España ({epoca}). Elige el ángulo emocional con más tirón real ahora mismo "
               "y cuéntalo desde la vida de Asuka.")
    else:
        eje = (f"EJE: {tema}. Habla de ese juego o anime como fan, con su mundo y lo que se siente, con palabras "
               f"propias, y ánclalo a la época de hoy ({epoca}) con un detalle concreto.")
    sistema = ("Eres directora creativa musical, letrista y productora de éxitos virales en español de España. "
               "Devuelve SOLO JSON.")
    pedido = f"""Canción ORIGINAL cantada por Asuka (26 años, sevillana, gamer, friki del anime, programadora, motera y
de gimnasio; habla de sí misma en femenino y en primera persona; si se nombra, dice «Asuka», nunca «la roja» ni apodos
por el pelo).
Hoy: {hoy.strftime('%d/%m/%Y')}. {tiempo}
{eje}
MODO: {m['nombre']} ({m['como']}). ESTILO MUSICAL: {genero} ({g['prompt']}); letra con el ritmo y el vocabulario de ese estilo.
REGLAS:
1. Verdad emocional: un conflicto humano claro y concreto (no «ser feliz» ni «la vida es bella»).
2. Ancla: lo universal sostenido por UN detalle hiper-concreto que INVENTAS tú para esta canción (un objeto, un
   sonido, un sitio exacto de Sevilla, un mensaje en el móvil…). Prohibidos los ya usados: {{anclas}}. Nada de fiestas o
   estaciones como pegatina: escenas, sonidos, olores y tensiones.
3. Gancho: las 2 primeras líneas de la letra enganchan en 3 segundos.
4. Contraste: versos íntimos y narrativos; estribillo abierto, corto (4 líneas), coreable, repetido igual 2 veces; en
   el estribillo final cambia SOLO la última línea (el giro: otra palabra, otra perspectiva o una revelación).
5. Español de España natural y contemporáneo, 100 % cantable: versos de 6 a 12 sílabas{" (los rapeados pueden ser más largos)" if genero == "rap" else ""}, cuida sinalefas, acentos y respiraciones. Nada de
   clichés ({', '.join(CLICHES[:8])}…) ni rimas gastadas (amor/dolor, corazón/canción).
6. Todo original: nada de letras, openings ni frases de otros artistas o series; marcas y juegos solo dentro de la letra.
7. Sin notas entre paréntesis dentro de la letra (el generador las canta). Etiquetas en inglés, cada una en su línea:
   [Intro], [Verse 1], [Pre-Chorus], [Chorus], [Verse 2], [Pre-Chorus], [Chorus], [Bridge], [Final Chorus], [Outro]
   {"(estrofas rapeadas con rimas internas; estribillo cantado)" if genero == "rap" else ""}
8. Entre 220 y 320 palabras. Título corto y propio (idealmente la frase del estribillo), distinto de: {titulos or 'ninguno'}.
Además: el concepto en una frase (tensión + por qué se comparte o se guarda), la producción en inglés para el
generador de audio (instrumentos, textura, dirección vocal, dinámica; sin nombres de artistas), el BPM, un gancho
para TikTok (texto en pantalla y el fragmento EXACTO de la letra que se recorta) y un estribillo alternativo.
La canción tiene que ser de las que alguien guarda a las 2:17 de la madrugada o comparte con un «esto eres tú».
JSON: {{"titulo": "…", "concepto": "…", "ancla": "el detalle concreto, en 2-5 palabras", "por_que_modo": "…", "bpm": n, "produccion_en": "…", "letra": "…",
"gancho": {{"texto_pantalla": "…", "fragmento": "…", "accion_visual": "…"}}, "estribillo_alt": "…"}}"""
    usadas = nx.e.setdefault("anclas_usadas", [])
    pedido = pedido.replace("{anclas}", ", ".join(usadas[-15:] + ["radiador", "mando con la batería", "último autobús",
                                                                  "copa a medias"]))
    d = nx._ia(sistema, pedido, max_tokens=2600)
    if d.get("ancla"):
        usadas.append(str(d["ancla"])[:40])
        del usadas[:-40]
    letra = (d.get("letra") or "").strip()
    if not letra or "[Chorus]" not in letra:
        return {}
    letra = revisar(nx, letra, genero, eje)
    bpm = d.get("bpm") if isinstance(d.get("bpm"), (int, float)) and abs(d["bpm"] - g["bpm"]) <= 25 else g["bpm"]
    prod = _limpia_produccion(str(d.get("produccion_en", "")))
    from nexus import VOZ_CANTANTE
    prompt = ", ".join(x for x in (g["prompt"], prod, VOZ_CANTANTE, f"{int(bpm)} bpm") if x)
    return {"titulo": (d.get("titulo") or "Sin título").strip()[:60], "letra": letra, "genero": genero, "tema": tema,
            "modo": modo, "concepto": str(d.get("concepto", ""))[:200], "gancho": d.get("gancho") or {},
            "estribillo_alt": str(d.get("estribillo_alt", ""))[:400], "prompt": prompt[:600], "bpm": int(bpm),
            "duracion": 200}


def revisar(nx, letra: str, genero: str, eje: str) -> str:
    """Segunda pasada: una productora exigente corrige lo que falle (gancho flojo, clichés, sin ancla concreta, versos
    que no se pueden cantar, estribillo que cambia). Si no mejora o rompe el formato, se queda la original."""
    try:
        r = nx._ia("Eres productora musical exigente y editora de letras en español de España. Devuelve SOLO JSON.",
                   f"Revisa esta letra de estilo {genero}. {eje}\nComprueba: (1) las 2 primeras líneas enganchan; "
                   "(2) hay un detalle hiper-concreto que sostiene la emoción; (3) cero clichés y rimas gastadas; "
                   "(4) cada verso se puede cantar de un tirón (sílabas y acentos); (5) el estribillo se repite igual "
                   "y solo el final cambia la última línea; (6) no hay notas entre paréntesis; (7) suena a español de "
                   "España de ahora. Corrige SOLO los versos que fallen, sin cambiar las etiquetas ni la estructura.\n\n"
                   f"{letra}\n\nJSON: {{\"cambios\": \"qué has tocado, corto\", \"letra\": \"la letra entera\"}}",
                   max_tokens=2400)
        nueva = (r.get("letra") or "").strip()
        if "[Chorus]" in nueva and "[Verse 1]" in nueva and 0.7 < len(nueva) / max(1, len(letra)) < 1.4:
            letra = nueva
    except Exception:
        pass
    letra = re.sub(r"(?m)^\s*\((?![^)]*\b(oh|uh|eh|ah|la|na|hey|yeah)\b)[^)]{3,}\)\s*$\n?", "", letra)   # notas fuera
    # etiquetas limpias para ACE-Step (la IA a veces mete guiones raros: «Pre‑Chorus» con guion no separable)
    letra = re.sub(r"\[\s*pre[\s\u2010-\u2015-]*chorus\s*\]", "[Pre-Chorus]", letra, flags=re.I)
    letra = re.sub(r"\[\s*final[\s\u2010-\u2015-]*chorus\s*\]", "[Final Chorus]", letra, flags=re.I)
    return letra


def nx_generos(nx) -> dict:
    import nexus
    return nexus.GENEROS
