"""Historial de resultados: copia automática de los últimos análisis.

Si el usuario activa la opción, cada análisis terminado se guarda en la carpeta de ajustes del usuario (subcarpeta "historial"),
para poder recuperarlo si se cierra la app sin guardar o se lanza otro análisis por error. Se
conservan los últimos 20. Las copias contienen el resultado con los datos reales (ya restaurados),
así que no salen del equipo y se pueden borrar desde Ajustes > General.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import os

lazy import json
lazy import time
lazy from datetime import datetime

lazy from .config import carpeta_config
lazy from .procesos import Bloque

MAXIMO = 20


def carpeta() -> str:
    ruta = os.path.join(carpeta_config(), "historial")
    os.makedirs(ruta, mode=0o700, exist_ok=True)
    return ruta


def guardar(bloques: list, modo: str, documentos: list[str]) -> str:
    momento = datetime.now()
    nombre = momento.strftime("%Y%m%d-%H%M%S-%f") + f"-{modo}.json"
    ruta = os.path.join(carpeta(), nombre)
    datos = {"fecha": momento.isoformat(timespec="seconds"), "modo": modo, "documentos": documentos,
             "bloques": [[b.tipo, b.texto] for b in bloques]}
    temporal = ruta + ".tmp"
    with open(temporal, "w", encoding="utf-8") as f:
        json.dump(datos, f, ensure_ascii=False)
    os.replace(temporal, ruta)
    for antiguo in listar()[MAXIMO:]:
        try:
            os.remove(antiguo["ruta"])
        except OSError:
            pass
    return ruta


def listar() -> list[dict]:
    """Del más reciente al más antiguo: [{"ruta", "fecha", "modo", "documentos"}]."""
    elementos = []
    try:
        nombres = sorted((n for n in os.listdir(carpeta()) if n.endswith(".json")), reverse=True)
    except OSError:
        return []
    for n in nombres:
        ruta = os.path.join(carpeta(), n)
        try:
            with open(ruta, encoding="utf-8") as f:
                datos = json.load(f)
            if not isinstance(datos, dict):
                continue
            elementos.append({"ruta": ruta, "fecha": datos.get("fecha", ""), "modo": datos.get("modo", ""),
                              "documentos": datos.get("documentos", [])})
        except (OSError, ValueError):
            continue
    return elementos


def cargar(ruta: str) -> list:
    with open(ruta, encoding="utf-8") as f:
        datos = json.load(f)
    return [Bloque(t, x) for t, x in datos.get("bloques", [])]


def vaciar() -> int:
    n = 0
    for e in listar():
        try:
            os.remove(e["ruta"])
            n += 1
        except OSError:
            pass
    return n
