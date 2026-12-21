"""Registro de errores de la app (app.log), para poder diagnosticar un fallo sin consola.

macOS:   ~/Library/Logs/El Apremiador/app.log  (visible en la app Consola)
Windows: %LOCALAPPDATA%\\El Apremiador\\Logs\\app.log
Linux:   ~/.local/state/El Apremiador/app.log

Solo se anotan errores y avisos técnicos, nunca el contenido de los documentos ni la clave.
El archivo rota al llegar a 1 MB (se conservan dos copias).

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import os
import sys

lazy import logging
lazy import logging.handlers

_CONFIGURADO: dict = {}


def carpeta_registro() -> str:
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Logs/El Apremiador")
    if os.name == "nt":
        return os.path.join(os.environ.get("LOCALAPPDATA", os.path.expanduser("~")), "El Apremiador", "Logs")
    return os.path.join(os.environ.get("XDG_STATE_HOME", os.path.expanduser("~/.local/state")), "El Apremiador")


def configurar():
    """Prepara el registro (una sola vez) y devuelve el registrador de la app."""
    if "registro" in _CONFIGURADO:
        return _CONFIGURADO["registro"]
    registro = logging.getLogger("apremiador")
    registro.setLevel(logging.INFO)
    registro.propagate = False
    try:
        os.makedirs(carpeta_registro(), exist_ok=True)
        manejador = logging.handlers.RotatingFileHandler(os.path.join(carpeta_registro(), "app.log"),
                                                         maxBytes=1_000_000, backupCount=2, encoding="utf-8")
        manejador.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(message)s"))
        registro.addHandler(manejador)
    except OSError:
        registro.addHandler(logging.NullHandler())
    _CONFIGURADO["registro"] = registro
    return registro


def ruta_registro() -> str:
    return os.path.join(carpeta_registro(), "app.log")
