"""Custodia de la clave de OpenRouter.

macOS: Llavero del sistema (comando `security`). Otros sistemas: archivo en la carpeta
de configuración del usuario con permisos restringidos. La variable de entorno
OPENROUTER_API_KEY, si existe, tiene preferencia.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import os
import sys

lazy import subprocess

SERVICIO = "Resumidor Juridico - OpenRouter"  # nombre interno anterior: conserva la clave ya guardada
CUENTA = "openrouter"


def _archivo() -> str:
    if os.name == "nt":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.environ.get("XDG_CONFIG_HOME", os.path.expanduser("~/.config"))
    carpeta = os.path.join(base, "Resumidor Juridico")
    os.makedirs(carpeta, exist_ok=True)
    return os.path.join(carpeta, "clave_openrouter")


def leer_clave() -> str:
    if os.environ.get("OPENROUTER_API_KEY"):
        return os.environ["OPENROUTER_API_KEY"].strip()
    if sys.platform == "darwin":
        try:
            r = subprocess.run(["security", "find-generic-password", "-s", SERVICIO, "-a", CUENTA, "-w"],
                               capture_output=True, text=True, timeout=10)
            return r.stdout.strip() if r.returncode == 0 else ""
        except Exception:
            return ""
    try:
        with open(_archivo(), encoding="utf-8") as f:
            return f.read().strip()
    except OSError:
        return ""


def guardar_clave(clave: str) -> None:
    clave = clave.strip()
    if sys.platform == "darwin":
        subprocess.run(["security", "delete-generic-password", "-s", SERVICIO, "-a", CUENTA],
                       capture_output=True, timeout=10)
        if clave:
            subprocess.run(["security", "add-generic-password", "-s", SERVICIO, "-a", CUENTA, "-w", clave, "-U"],
                           capture_output=True, timeout=10, check=True)
        return
    ruta = _archivo()
    if not clave:
        try:
            os.remove(ruta)
        except OSError:
            pass
        return
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(clave)
    try:
        os.chmod(ruta, 0o600)
    except OSError:
        pass
