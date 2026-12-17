"""Secretaria: la lista de tareas de Dani y el repaso de cada domingo (17/12/2026).

Por voz o Telegram:
  «añade la tarea llamar al seguro [para el viernes]», «apunta tarea comprar pienso», «tarea: renovar el DNI»
  «qué tareas tengo» / «mis tareas» / «lista de tareas»
  «hecha la tarea 2» / «tarea 2 hecha» / «he terminado lo del seguro» / «completa la tarea comprar pienso»
  «borra la tarea 3» / «quita la tarea del DNI»
  «repaso semanal» / «resumen de la semana»
Sola:
  - cada mañana a las 9:00, si hay tareas para hoy o atrasadas, un aviso por Telegram;
  - cada domingo a las 20:00, el repaso: lo hecho en la semana, lo pendiente y la agenda de los próximos 7 días.
Se guarda en DATOS/tareas.json. Las tareas son de Dani (no de Asuka).
"""
from __future__ import annotations

import datetime as dt
import json
import re
import threading
import time
from pathlib import Path
from typing import Callable

from herramientas import normalizar
from perfil import DATOS
from sistema import Respuesta

ARCHIVO = DATOS / "tareas.json"
DIAS = ["lunes", "martes", "miercoles", "jueves", "viernes", "sabado", "domingo"]
DIAS_BONITOS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]

RX_LISTA = re.compile(r"^(?:que|cuales son|dime|ensename|muestrame|lee(?:me)?)?\s*(?:mis\s+)?(?:tareas|pendientes)"
                      r"(?:\s+(?:tengo|hay|pendientes|de hoy|de la semana))*$|^(?:que|cuantas)\s+tareas\s+(?:tengo|hay|me quedan)"
                      r"|^lista de (?:tareas|pendientes)$|^(?:mis|las) tareas$")
RX_NUEVA = re.compile(r"^(?:anade|apunta|anota|agrega|pon|mete|crea|nueva)\w*\s+(?:una\s+|la\s+)?(?:nueva\s+)?tarea"
                      r"(?:\s+nueva)?\s*:?\s*(?:de\s+|que\s+)?(.+)$|^tarea\s*:\s*(.+)$")
RX_HECHA = re.compile(r"^(?:hecha|hecho|terminada|completada|lista|tacha|completa|termina|marca)\w*\s+(?:como hecha\s+)?"
                      r"(?:la\s+)?tarea\s+(.+?)(?:\s+como hecha)?$|^(?:la\s+)?tarea\s+(\d+)\s+(?:hecha|terminada|completada|lista)$"
                      r"|^(?:he|ya he)\s+(?:terminado|hecho|acabado)\s+(?:lo de\s+|la tarea\s+)?(.+)$")
RX_BORRA = re.compile(r"^(?:borra|quita|elimina|olvida)\w*\s+(?:la\s+)?tarea\s+(?:de\s+|del\s+|de la\s+)?(.+)$")
RX_REPASO = re.compile(r"\b(repaso|resumen|balance)\s+(semanal|de la semana)\b|\brepasa (la|mi) semana\b")


def _leer() -> dict:
    try:
        return json.loads(ARCHIVO.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {"tareas": [], "ultimo_repaso": "", "ultimo_aviso": ""}


def _guardar(d: dict) -> None:
    ARCHIVO.parent.mkdir(parents=True, exist_ok=True)
    tmp = ARCHIVO.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, ensure_ascii=False, indent=1), encoding="utf-8")
    tmp.replace(ARCHIVO)


def _fecha_de(texto: str, hoy: dt.date) -> tuple[str, str]:
    """Saca «para hoy/mañana/pasado/el viernes/el 20» del final del texto. Devuelve (texto limpio, fecha ISO o '')."""
    t = texto.strip()
    n = normalizar(t)
    m = re.search(r"\s+(?:para|antes del?|el|este|esta)\s+(hoy|manana|pasado manana|(?:el\s+)?(?:proximo\s+)?"
                  r"(lunes|martes|miercoles|jueves|viernes|sabado|domingo)|(?:el\s+)?dia\s+(\d{1,2})|(\d{1,2}))\s*$", n)
    if not m:
        return t, ""
    clave = m.group(1)
    if clave == "hoy":
        f = hoy
    elif clave == "manana":
        f = hoy + dt.timedelta(days=1)
    elif clave == "pasado manana":
        f = hoy + dt.timedelta(days=2)
    elif m.group(2):
        objetivo = DIAS.index(m.group(2))
        f = hoy + dt.timedelta(days=(objetivo - hoy.weekday()) % 7 or 7)
    else:
        dia = int(m.group(3) or m.group(4))
        if not 1 <= dia <= 31:
            return t, ""
        mes, anio = hoy.month, hoy.year
        if dia < hoy.day:
            mes, anio = (1, anio + 1) if mes == 12 else (mes + 1, anio)
        try:
            f = dt.date(anio, mes, dia)
        except ValueError:
            return t, ""
    # recorta del texto original el mismo número de palabras que ocupó la fecha
    palabras = t.split()
    quitar = len(n[m.start():].split())
    return " ".join(palabras[:-quitar]).strip(" ,.") or t, f.isoformat()


def _cuando(iso: str, hoy: dt.date) -> str:
    if not iso:
        return ""
    f = dt.date.fromisoformat(iso)
    dias = (f - hoy).days
    if dias < 0:
        return f" (atrasada, era el {f.day}/{f.month})"
    if dias == 0:
        return " (hoy)"
    if dias == 1:
        return " (mañana)"
    if dias < 7:
        return f" (el {DIAS_BONITOS[f.weekday()]})"
    return f" (el {f.day}/{f.month})"


class Tareas:
    def __init__(self, log: Callable[[str], None], avisar: Callable[[str], None] | None = None):
        self.log = log
        self.avisar = avisar or (lambda t: None)
        self._lock = threading.Lock()
        threading.Thread(target=self._vigilar, daemon=True, name="tareas").start()

    # ---------------------------------------------------------------- órdenes
    def manejar(self, entrada: str) -> Respuesta | None:
        t = normalizar(entrada).strip(" .?¿!¡")
        if not t or "tarea" not in t and "pendientes" not in t and not RX_REPASO.search(t) \
                and not re.match(r"^(?:he|ya he)\s+(?:terminado|hecho|acabado)\b", t):
            return None
        if RX_REPASO.search(t):
            return Respuesta(self.repaso())
        if RX_LISTA.search(t):
            return Respuesta(self.lista())
        m = RX_NUEVA.match(t)
        if m:
            # el texto con mayúsculas y tildes tal como lo dijo
            crudo = re.split(r"(?i)\btarea\b\s*:?\s*", entrada.strip(), maxsplit=1)[-1].strip(" .")
            crudo = re.sub(r"(?i)^(?:nueva\s+|de\s+|que\s+)", "", crudo)
            return Respuesta(self.nueva(crudo))
        m = RX_BORRA.match(t)
        if m:
            return Respuesta(self.quitar(m.group(1), borrar=True))
        m = RX_HECHA.match(t)
        if m:
            que = next(g for g in m.groups() if g)
            if re.match(r"^(?:he|ya he)\b", t) and not self._buscar(que):
                return None                            # «he terminado de cenar»: no es una tarea, que siga otro módulo
            return Respuesta(self.quitar(que, borrar=False))
        return None

    def _buscar(self, que: str) -> dict | None:
        d = _leer()
        pend = [x for x in d["tareas"] if not x.get("hecha")]
        q = normalizar(que).strip(" .")
        q = re.sub(r"^(?:numero|la|el|de|del|lo de)\s+", "", q)
        if q.isdigit():
            i = int(q) - 1
            return pend[i] if 0 <= i < len(pend) else None
        palabras = [p for p in q.split() if len(p) > 2]
        mejor, puntos = None, 0
        for x in pend:
            nx = normalizar(x["texto"])
            p = sum(1 for w in palabras if w in nx)
            if p > puntos:
                mejor, puntos = x, p
        return mejor if puntos and puntos >= max(1, len(palabras) // 2) else None

    def nueva(self, texto: str) -> str:
        hoy = dt.date.today()
        limpio, fecha = _fecha_de(texto, hoy)
        if len(limpio) < 2:
            return "¿Qué tarea apunto?"
        with self._lock:
            d = _leer()
            d["tareas"].append({"id": int(time.time() * 1000), "texto": limpio[:200], "fecha": fecha,
                                "creada": hoy.isoformat(), "hecha": ""})
            _guardar(d)
            n = sum(1 for x in d["tareas"] if not x.get("hecha"))
        return f"Apuntada: «{limpio}»{_cuando(fecha, hoy)}. Tienes {n} pendiente{'s' if n != 1 else ''}."

    def quitar(self, que: str, borrar: bool) -> str:
        with self._lock:
            x = self._buscar(que)
            if not x:
                return "No encuentro esa tarea. Dime «qué tareas tengo» y usa el número."
            d = _leer()
            for y in d["tareas"]:
                if y["id"] == x["id"]:
                    if borrar:
                        d["tareas"].remove(y)
                    else:
                        y["hecha"] = dt.date.today().isoformat()
                    break
            _guardar(d)
            n = sum(1 for y in d["tareas"] if not y.get("hecha"))
        return (f"{'Borrada' if borrar else 'Hecha'}: «{x['texto']}». "
                + (f"Te quedan {n}." if n else "¡No te queda ninguna pendiente!"))

    def lista(self) -> str:
        hoy = dt.date.today()
        pend = [x for x in _leer()["tareas"] if not x.get("hecha")]
        if not pend:
            return "No tienes tareas pendientes. Para apuntar una: «añade la tarea …»."
        lineas = [f"{i}. {x['texto']}{_cuando(x.get('fecha', ''), hoy)}" for i, x in enumerate(pend, 1)]
        return f"Tienes {len(pend)} tarea{'s' if len(pend) != 1 else ''}:\n" + "\n".join(lineas)

    # ---------------------------------------------------------------- repaso del domingo
    def repaso(self) -> str:
        hoy = dt.date.today()
        hace7 = (hoy - dt.timedelta(days=7)).isoformat()
        d = _leer()
        hechas = [x for x in d["tareas"] if x.get("hecha") and x["hecha"] > hace7]
        pend = [x for x in d["tareas"] if not x.get("hecha")]
        atrasadas = [x for x in pend if x.get("fecha") and x["fecha"] < hoy.isoformat()]
        viejas = [x for x in pend if not x.get("fecha") and x.get("creada", hoy.isoformat()) <= hace7]
        partes = ["📋 Repaso de la semana"]
        partes.append(f"✅ Hechas: {len(hechas)}" + (": " + "; ".join(x["texto"] for x in hechas[:8]) if hechas else ""))
        if pend:
            partes.append(f"⏳ Pendientes: {len(pend)}\n" + "\n".join(
                f"  {i}. {x['texto']}{_cuando(x.get('fecha', ''), hoy)}" for i, x in enumerate(pend[:12], 1)))
        else:
            partes.append("⏳ Pendientes: ninguna.")
        if atrasadas:
            partes.append(f"⚠️ {len(atrasadas)} atrasada{'s' if len(atrasadas) != 1 else ''}: ¿las paso a esta semana o las borro?")
        if viejas:
            partes.append(f"💤 {len(viejas)} llevan más de una semana sin fecha: ¿siguen haciendo falta?")
        try:
            import calendario
            fin = (hoy + dt.timedelta(days=7)).isoformat()
            ev = [e for e in calendario.proximos(40) if e.get("fecha", "") <= fin]
            if ev:
                partes.append("📅 Próximos 7 días:\n" + "\n".join(
                    f"  {DIAS_BONITOS[dt.date.fromisoformat(e['fecha']).weekday()]} {e['fecha'][8:]}/{e['fecha'][5:7]}"
                    f"{' ' + e['hora'] if e.get('hora') else ''}: {e.get('texto', '')}" for e in ev[:12]))
            else:
                partes.append("📅 Próximos 7 días: nada en el calendario.")
        except Exception as ex:
            self.log(f"tareas: calendario: {ex!r}")
        return "\n\n".join(partes)

    def _vigilar(self) -> None:
        time.sleep(60)
        while True:
            try:
                ahora = dt.datetime.now()
                d = _leer()
                hoy = ahora.date().isoformat()
                semana = f"{ahora.isocalendar()[0]}-{ahora.isocalendar()[1]}"
                if ahora.weekday() == 6 and ahora.hour >= 20 and d.get("ultimo_repaso") != semana:
                    d["ultimo_repaso"] = semana
                    _guardar(d)
                    self.avisar(self.repaso())
                    self.log("tareas: repaso semanal enviado")
                elif ahora.hour >= 9 and d.get("ultimo_aviso") != hoy:
                    urgentes = [x for x in d["tareas"] if not x.get("hecha") and x.get("fecha") and x["fecha"] <= hoy]
                    d["ultimo_aviso"] = hoy
                    _guardar(d)
                    if urgentes and ahora.hour < 13:
                        self.avisar("📌 Tareas para hoy:\n" + "\n".join(
                            f"• {x['texto']}{_cuando(x['fecha'], ahora.date())}" for x in urgentes[:10])
                            + "\n(«hecha la tarea …» para tacharla)")
            except Exception as ex:
                self.log(f"tareas: {ex!r}")
            time.sleep(300)
