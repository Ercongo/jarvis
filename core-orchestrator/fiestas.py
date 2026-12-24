"""Calendario de fiestas de Asuka (24/12/2026, Dani): lo que sube cada día va con la fiesta que toca.

fiesta(dia, cumple="MM-DD") -> dict | None
  nombre      nombre de la fiesta o temporada
  grande      True si es el día señalado: TODO lo del día (historias, fotos, vídeo, textos) va de la fiesta
  deseo       qué les dice/desea Asuka a sus seguidores ese día (para la IA, en español)
  escena_es / escena_en   ambiente para fotos y vídeos (decoración, ropa, sitio)
  rotulo      texto corto para la historia de felicitación («¡Feliz Navidad!»); "" si no hay felicitación
  musica      estilos de canción de esa fiesta (claves de GENEROS_FIESTA)
  tema        tema para la letra de la canción
  respeto     True en fiestas religiosas: tono respetuoso, nada de bromas, nada de imágenes sagradas inventadas

Reglas comunes: Asuka sigue siendo ella (gamer, sevillana, humor seco), pero felicita de corazón; nada de
política; en fiestas religiosas no se generan imágenes de vírgenes, santos ni pasos (se ve el ambiente: azahar,
calles, flores, farolillos), y se habla con respeto.
"""
from __future__ import annotations

import datetime as dt

# estilos musicales de fiesta (se suman a GENEROS en nexus.py, pero solo salen en su época)
GENEROS_FIESTA = {
    "villancico_flamenco": {
        "prompt": "spanish flamenco christmas carol, villancico flamenco, rumba flamenca guitar, palmas hand claps, "
                  "zambomba friction drum, pandereta tambourine, festive warm female vocals, joyful andalusian "
                  "christmas", "bpm": 112,
        "look": "Navidad sevillana: jersey de punto, bufanda, luces de Navidad en la calle, zambomba"},
    "pop_navideno": {
        "prompt": "modern christmas pop song, sleigh bells, glockenspiel, warm piano, festive strings, upbeat drums, "
                  "big catchy chorus, cozy holiday radio hit", "bpm": 120,
        "look": "Navidad pop: jersey navideño, gorro de lana, árbol con luces, nieve artificial en la ventana"},
    "nochevieja": {
        "prompt": "festive new year's eve party pop, countdown energy, bright brass stabs, dance beat, confetti "
                  "celebration chorus, euphoric", "bpm": 124,
        "look": "Nochevieja: vestido elegante con brillo, uvas, confeti, luces doradas"},
    "reyes": {
        "prompt": "magical christmas ballad, celesta, harp, soft choir, warm strings, gentle bells, hopeful and "
                  "tender, wishes come true", "bpm": 84,
        "look": "noche de Reyes: abrigo, bufanda, luces cálidas, roscón y regalos envueltos"},
    "sevillanas": {
        "prompt": "sevillanas, spanish flamenco guitar strumming, palmas, castanets, festive andalusian folk, "
                  "feria de abril dance rhythm, joyful female flamenco vocals", "bpm": 120,
        "look": "Feria: traje de flamenca o ropa de feria, flor en el pelo, farolillos, casetas"},
    "fandangos": {
        "prompt": "fandangos de huelva, flamenco guitar, palmas, festive andalusian folk song, proud female "
                  "flamenco vocals", "bpm": 108,
        "look": "feria a orillas del río: vestido de feria, farolillos, el Guadalquivir de noche"},
    "rumba": {
        "prompt": "rumba flamenca pop, catalan rumba guitar strumming, cajon, palmas, sunny and danceable, catchy "
                  "chorus", "bpm": 110,
        "look": "verbena: vestido de flores, farolillos, terraza de verano"},
    "marcha_procesional": {
        "prompt": "spanish holy week processional march, marcha procesional, solemn brass band, trumpets and "
                  "trombones, snare drum roll, cornets, emotional and respectful, instrumental with soft female "
                  "humming", "bpm": 72,
        "look": "Semana Santa en Sevilla: ropa sobria y elegante, calles con azahar y cera, al atardecer"},
    "verano": {
        "prompt": "summer reggaeton pop, tropical house, bright guitar, beach vibes, danceable, catchy summer hit "
                  "chorus", "bpm": 100,
        "look": "verano: ropa fresca, gafas de sol, playa o piscina al atardecer"},
    "copla": {
        "prompt": "andalusian copla pop, spanish guitar and strings, emotional and proud, warm female vocals, "
                  "festive andalusian anthem", "bpm": 96,
        "look": "Andalucía: blanco y verde, patio con macetas, luz de tarde"},
    "halloween": {
        "prompt": "spooky halloween pop rock, eerie organ, dark synths, punchy drums, playful horror vibes, catchy "
                  "chorus", "bpm": 128,
        "look": "Halloween: maquillaje oscuro sencillo, calabazas, luces naranjas, niebla"},
    "romantica": {
        "prompt": "romantic spanish pop ballad, piano and strings, tender and emotional, warm female vocals",
        "bpm": 76,
        "look": "San Valentín: detalles rojos, luz de velas, flores"},
    "cumple": {
        "prompt": "happy birthday party pop, upbeat, claps, bright synths, celebration chorus, fun and joyful",
        "bpm": 118,
        "look": "cumpleaños: tarta con velas, globos, confeti"},
}


def pascua(anio: int) -> dt.date:
    a, b, c = anio % 19, anio // 100, anio % 100
    d, e = b // 4, b % 4
    g = (8 * b + 13) // 25
    h = (19 * a + b - d - g + 15) % 30
    i, k = c // 4, c % 4
    l_ = (32 + 2 * e + 2 * i - h - k) % 7
    m = (a + 11 * h + 19 * l_) // 433
    mes = (h + l_ - 7 * m + 90) // 25
    return dt.date(anio, mes, (h + l_ - 7 * m + 33 * mes + 19) % 32)


def _nesimo(anio: int, mes: int, dia_semana: int, n: int) -> dt.date:
    """El n-ésimo día de la semana (0 = lunes) del mes."""
    d = dt.date(anio, mes, 1)
    d += dt.timedelta(days=(dia_semana - d.weekday()) % 7)
    return d + dt.timedelta(weeks=n - 1)


def _ultimo(anio: int, mes: int, dia_semana: int) -> dt.date:
    d = dt.date(anio, mes + 1, 1) - dt.timedelta(days=1) if mes < 12 else dt.date(anio, 12, 31)
    return d - dt.timedelta(days=(d.weekday() - dia_semana) % 7)


def _f(nombre, grande, deseo, escena_es, escena_en, rotulo="", musica=(), tema="", respeto=False):
    return {"nombre": nombre, "grande": grande, "deseo": deseo, "escena_es": escena_es, "escena_en": escena_en,
            "rotulo": rotulo, "musica": list(musica), "tema": tema, "respeto": respeto}


NAVIDAD_ES = "luces de Navidad en las calles de Sevilla, árbol y adornos, jerséis de punto, mantas, ambiente acogedor"
NAVIDAD_EN = ("Christmas season in Seville, Spain: Christmas lights in the streets, decorated tree, cozy knit "
              "sweater, warm festive atmosphere")
MUSICA_NAVIDAD = ("villancico_flamenco", "pop_navideno")


def fiesta(dia: dt.date | None = None, cumple: str = "", edad: int = 0) -> dict | None:
    dia = dia or dt.date.today()
    a, m, d = dia.year, dia.month, dia.day
    p = pascua(a)
    feria = p + dt.timedelta(days=15)                   # Feria de Abril: del lunes del pescaíto al domingo
    corpus = p + dt.timedelta(days=60)
    coria_dom = _nesimo(a, 9, 6, 3)                     # Feria de Coria: de miércoles a domingo (3.er domingo de sept.)
    madre = _nesimo(a, 5, 6, 1)

    # --- días señalados (el más concreto gana)
    if cumple and dia.strftime("%m-%d") == cumple:
        return _f("el cumpleaños de Asuka", True,
                  "es SU cumpleaños: lo celebra con sus seguidores, les da las gracias por estar ahí y les pregunta cómo "
                  "lo celebrarían ellos", "tarta con velas, globos, confeti, ella sonriendo",
                  "birthday celebration: cake with candles, balloons, confetti",
                  f"¡Hoy cumplo {edad}! 🎂" if edad else "¡Hoy es mi cumple! 🎂", ("cumple",),
                  "su cumpleaños: un año más subiendo de nivel")
    if m == 12 and d == 24:
        return _f("Nochebuena", True, "felicita la Nochebuena a sus seguidores y les desea una noche bonita con los "
                  "suyos; la cena en familia, los villancicos, el frío de fuera y el calor de dentro",
                  "cena de Nochebuena, luces cálidas, árbol de Navidad, jersey navideño elegante",
                  "Christmas Eve: warm lights, Christmas tree, elegant festive sweater, cozy dinner atmosphere",
                  "¡Feliz Nochebuena! ✨", MUSICA_NAVIDAD, "la Nochebuena en Sevilla: la cena, la familia, las luces")
    if m == 12 and d == 25:
        return _f("Navidad", True, "les desea Feliz Navidad a todos sus seguidores, con cariño de verdad; los "
                  "regalos, la sobremesa, pasar el día con los suyos (y algún juego nuevo bajo el árbol)",
                  "mañana de Navidad, regalos bajo el árbol, pijama o jersey navideño, luz de mañana",
                  "Christmas morning: presents under the Christmas tree, cozy pajamas or festive sweater, soft morning light",
                  "¡Feliz Navidad! 🎄", MUSICA_NAVIDAD, "el día de Navidad: regalos, familia y Sevilla iluminada")
    if m == 12 and d == 28:
        return _f("los Santos Inocentes", True, "hace UNA broma inocente y evidente (que se note enseguida que es "
                  "broma, nada de bulos ni noticias falsas) y al final dice «¡inocentes!»",
                  "ambiente navideño, gesto pícaro", NAVIDAD_EN + ", playful mischievous smile", "¡Inocentes! 😜",
                  MUSICA_NAVIDAD, "el día de los Inocentes: bromas buenas entre amigos")
    if m == 12 and d == 31:
        return _f("Nochevieja", True, "despide el año con sus seguidores: les da las gracias por este año y les desea "
                  "una buena entrada de año; las uvas, las campanadas, el vestido, los propósitos (en plan gamer)",
                  "Nochevieja: vestido elegante con brillo, uvas, confeti dorado, copas, reloj",
                  "New Year's Eve: elegant sparkly dress, twelve grapes, golden confetti, festive lights",
                  "¡Feliz entrada de año! 🥂", ("nochevieja", "pop_navideno"), "las campanadas y despedir el año")
    if m == 1 and d == 1:
        return _f("Año Nuevo", True, "felicita el Año Nuevo a sus seguidores y les desea un año lleno de cosas buenas; "
                  "sus propósitos para el año (gimnasio, juegos, crecer en redes) con humor",
                  "primer día del año, luz suave, café, manta, ambiente tranquilo después de la fiesta",
                  "New Year's Day: soft morning light, cozy blanket, calm after the party", f"¡Feliz {a}! 🎉",
                  ("nochevieja", "pop_navideno"), "empezar el año nuevo con ganas")
    if m == 1 and d == 5:
        return _f("la noche de Reyes", True, "les desea a sus seguidores que los Reyes Magos les traigan todo lo que "
                  "han pedido, que se cumplan sus deseos y mucha felicidad para todos; la cabalgata, los caramelos, "
                  "el roscón; ella ha pedido algún juego",
                  "noche de Reyes: abrigo, bufanda, cabalgata con luces, caramelos, roscón",
                  "Three Kings' Eve in Spain: winter coat and scarf, festive parade lights, candies, roscón de reyes",
                  "¡Que se cumplan vuestros deseos! 👑", ("reyes", "villancico_flamenco"),
                  "la noche de Reyes: la ilusión, los deseos y la cabalgata")
    if m == 1 and d == 6:
        return _f("el día de Reyes", True, "felicita el día de Reyes: desea que a todos les hayan traído lo que "
                  "pidieron y que este año se cumplan sus deseos; enseña (sin marcas) su regalo",
                  "mañana de Reyes: regalos abiertos, roscón de reyes, pijama, luz de mañana",
                  "Three Kings' Day morning: opened presents, roscón de reyes, cozy pajamas, morning light",
                  "¡Feliz día de Reyes! 👑", ("reyes",), "la mañana de Reyes: abrir los regalos")
    if m == 2 and d == 14:
        return _f("San Valentín", True, "felicita San Valentín a todos, con o sin pareja, con su humor seco (amor "
                  "propio, amigos, su consola)", "detalles rojos y rosas, flores, luz cálida",
                  "Valentine's Day: red and pink details, flowers, warm light", "Feliz San Valentín ❤️", ("romantica",),
                  "San Valentín a su manera")
    if m == 2 and d == 28:
        return _f("el Día de Andalucía", True, "felicita el Día de Andalucía con orgullo de andaluza: la tierra, la "
                  "gente, el acento, el desayuno andaluz (pan con aceite)", "blanco y verde, patio andaluz, macetas, "
                  "pan con aceite", "Andalusia Day: white and green colors, Andalusian patio with flower pots, sunny",
                  "¡Feliz Día de Andalucía! 💚🤍", ("copla", "sevillanas"), "el orgullo de ser andaluza")
    if m == 3 and d == 19:
        return _f("el Día del Padre", True, "felicita a todos los padres, con cariño y algo de humor",
                  "ambiente familiar y cálido", "warm family atmosphere, spring light", "¡Feliz Día del Padre!",
                  ("pop",), "los padres que nos enseñaron a jugar")
    if p - dt.timedelta(days=7) <= dia <= p:            # Semana Santa: del Domingo de Ramos al de Resurrección
        grande = dia >= p - dt.timedelta(days=3) or dia == p - dt.timedelta(days=7)
        return _f("la Semana Santa de Sevilla", grande, "habla con RESPETO de la Semana Santa de Sevilla (sin bromas): "
                  "el azahar, el olor a incienso y cera, las calles llenas, la emoción de ver pasar una cofradía, la "
                  "música de las bandas; desea una buena Semana Santa a quien la viva",
                  "calles de Sevilla con azahar y cera, al atardecer, ropa sobria y elegante (sin pasos ni imágenes)",
                  "Holy Week in Seville: orange blossom, candle wax on the cobbled streets, crowds at dusk, elegant "
                  "sober outfit, respectful atmosphere (no religious statues)",
                  "Buena Semana Santa 🕯️" if grande else "", ("marcha_procesional",),
                  "la emoción de la Semana Santa en Sevilla (con respeto)", True)
    if feria <= dia <= feria + dt.timedelta(days=6):
        return _f("la Feria de Abril de Sevilla", True, "vive la Feria de Sevilla: el alumbrado, las casetas, las "
                  "sevillanas, el rebujito, el traje de flamenca; anima a sus seguidores a disfrutarla",
                  "Feria de Abril: traje de flamenca, flor en el pelo, farolillos, casetas, portada iluminada",
                  "Seville April Fair: flamenco dress, flower in the hair, paper lanterns, casetas, lit entrance gate",
                  "¡Feliz Feria! 💃" if dia == feria else "", ("sevillanas", "rumba"), "la Feria de Abril de Sevilla")
    if m == 5 and d == 1:
        return _f("el Día del Trabajador", True, "felicita el Día del Trabajador a todos los que se lo curran cada "
                  "día (sin política), y disfruta del festivo", "día festivo de primavera, plan tranquilo",
                  "spring holiday, relaxed day off", "¡Feliz 1 de mayo!", ("pop",), "el descanso que nos merecemos")
    if dia == madre:
        return _f("el Día de la Madre", True, "felicita a todas las madres con mucho cariño", "flores, luz cálida",
                  "Mother's Day: flowers, warm light", "¡Feliz Día de la Madre! 💐", ("romantica", "pop"),
                  "las madres")
    if m == 5 and d == 30:
        return _f("San Fernando, patrón de Sevilla", True, "felicita a Sevilla en el día de su patrón, San Fernando, "
                  "con respeto y orgullo de sevillana", "Sevilla de primavera, catedral y Giralda de fondo, día festivo",
                  "Seville in late spring, festive day, cathedral area", "¡Feliz San Fernando, Sevilla!",
                  ("sevillanas",), "el día de San Fernando en Sevilla", True)
    if dia == corpus:
        return _f("el Corpus Christi", True, "habla con RESPETO del Corpus en Sevilla: las calles con romero y juncia, "
                  "los altares, el olor; desea un buen día a quien lo viva",
                  "calles del centro de Sevilla engalanadas, romero en el suelo, mañana luminosa (sin imágenes "
                  "religiosas)", "Corpus Christi in Seville: decorated old town streets, rosemary on the ground, bright "
                  "morning, respectful atmosphere (no religious statues)", "", ("marcha_procesional",),
                  "el Corpus en Sevilla (con respeto)", True)
    if m == 7 and d in range(20, 27):
        return _f("la Velá de Santa Ana en Triana", d == 26, "disfruta de la Velá de Triana: el río, la cucaña, las "
                  "casetas junto al Guadalquivir, las noches de verano", "Triana de noche en verano, el río, "
                  "farolillos, ropa fresca", "summer night in Triana, Seville, by the river, paper lanterns, light "
                  "summer clothes", "¡Feliz Velá! 🌙" if d == 26 else "", ("rumba", "sevillanas"),
                  "las noches de la Velá de Triana")
    # verano: los días de la operación salida y de la vuelta, mensaje de cuidado en la carretera
    salida = {_nesimo(a, 7, 4, 1), _nesimo(a, 8, 4, 1)}
    v15 = dt.date(a, 8, 15)
    salida.add(v15 - dt.timedelta(days=(v15.weekday() - 4) % 7))     # viernes antes del puente de agosto
    if dia in salida:
        return _f("la operación salida del verano", True, "desea buenas vacaciones a sus seguidores y les pide que "
                  "tengan cuidado con el coche: descansar cada dos horas, nada de alcohol ni móvil al volante, el "
                  "cinturón; que disfruten de la playa, del pueblo y de su gente",
                  "verano: maleta, gafas de sol, coche cargado, ropa fresca, ilusión de vacaciones",
                  "summer holiday departure: suitcase, sunglasses, light summer clothes, excited vacation mood",
                  "¡Buen viaje y buenas vacaciones! 🚗☀️", ("verano", "rumba"),
                  "irse de vacaciones: la playa, la carretera y el verano")
    if dia == _ultimo(a, 8, 6):
        return _f("la vuelta de vacaciones", True, "les desea una buena vuelta, que tengan cuidado en la carretera y "
                  "que la vuelta a la rutina sea suave", "final de verano, maleta, atardecer",
                  "end of summer, suitcase, sunset", "¡Buena vuelta! 🚗", ("verano",), "la vuelta de las vacaciones")
    if m == 8 and d == 15:
        return _f("la Virgen de los Reyes, patrona de Sevilla", True, "felicita con RESPETO el día de la Virgen de los "
                  "Reyes, patrona de Sevilla: la madrugada del 15 de agosto, la Catedral, el calor y la devoción "
                  "sevillana", "madrugada de verano en el centro de Sevilla, Giralda de fondo, ropa elegante y fresca "
                  "(sin imágenes religiosas)", "early summer morning in central Seville, Giralda in the background, "
                  "elegant light clothes, respectful atmosphere (no religious statues)",
                  "Feliz día de la Virgen de los Reyes", ("marcha_procesional",),
                  "el 15 de agosto en Sevilla (con respeto)", True)
    if coria_dom - dt.timedelta(days=4) <= dia <= coria_dom:
        return _f("la Feria de Coria del Río", dia == coria_dom - dt.timedelta(days=4), "disfruta de la Feria de Coria "
                  "del Río, a orillas del Guadalquivir: las casetas con el río de fondo, los fandangos, la cucaña, "
                  "los drones del final", "feria junto al río Guadalquivir de noche, farolillos, vestido de feria",
                  "riverside town fair by the Guadalquivir at night, paper lanterns, festive dress",
                  "¡Feliz Feria de Coria! 💃" if dia == coria_dom - dt.timedelta(days=4) else "",
                  ("fandangos", "sevillanas"), "la Feria de Coria del Río")
    if m == 10 and d == 12:
        return _f("el Día de la Hispanidad", True, "felicita el 12 de octubre, Fiesta Nacional de España, con orgullo "
                  "y sin política", "día festivo de otoño en Sevilla", "Spanish national holiday, autumn day in Seville",
                  "¡Feliz 12 de octubre! 🇪🇸", ("himno",), "el orgullo de ser de aquí")
    if m == 10 and d == 31:
        return _f("Halloween", True, "celebra Halloween con su lado oscuro y friki: disfraz (original, sin personajes "
                  "con derechos), maratón de terror, juegos de miedo; pregunta de qué se disfrazan",
                  "Halloween: calabazas, luces naranjas, maquillaje oscuro sencillo, niebla",
                  "Halloween night: carved pumpkins, orange lights, simple dark makeup, mist", "¡Feliz Halloween! 🎃",
                  ("halloween",), "Halloween: terror, juegos y disfraces")
    if m == 11 and d == 1:
        return _f("el Día de Todos los Santos", True, "recuerda con RESPETO a los que ya no están; tono tranquilo",
                  "otoño tranquilo, flores, luz suave", "calm autumn day, flowers, soft light", "", ("lofi",),
                  "recordar a los que quieres (con respeto)", True)
    if m == 12 and d == 6:
        return _f("el Día de la Constitución", True, "felicita el puente de la Constitución (sin política) y lo "
                  "aprovecha para disfrutar de las primeras luces de Navidad", NAVIDAD_ES, NAVIDAD_EN,
                  "¡Feliz puente!", MUSICA_NAVIDAD, "el puente de diciembre y las primeras luces")
    if m == 12 and d == 8:
        return _f("la Inmaculada", True, "felicita con RESPETO el día de la Inmaculada, muy sevillano (la tuna en la "
                  "plaza del Triunfo la noche del 7), y el puente", NAVIDAD_ES, NAVIDAD_EN,
                  "Feliz día de la Inmaculada", MUSICA_NAVIDAD, "el puente de la Inmaculada en Sevilla", True)
    if m == 12 and d == 10:
        return _f("la Virgen de Loreto, patrona del Ejército del Aire", True, "felicita con RESPETO a la Virgen de "
                  "Loreto, patrona del Ejército del Aire, y a todos los que sirven en él", NAVIDAD_ES + ", cielo azul",
                  NAVIDAD_EN + ", clear blue sky", "Feliz día de Loreto ✈️", ("himno",),
                  "el Ejército del Aire y el cielo de Sevilla (con respeto)", True)

    # --- temporadas (no son el día grande: ambiente suave)
    if (m == 12 and d >= 1) or (m == 1 and d <= 6):
        return _f("la Navidad", False, "ambiente navideño en lo que cuenta, sin forzarlo", NAVIDAD_ES, NAVIDAD_EN, "",
                  MUSICA_NAVIDAD, "la Navidad en Sevilla")
    if m in (7, 8):
        return _f("el verano", False, "verano y vacaciones; si sale la carretera, que tengan cuidado",
                  "verano: calor, playa o piscina, ropa fresca", "summer: heat, beach or pool, light summer clothes", "",
                  ("verano", "rumba"), "el verano")
    return None
