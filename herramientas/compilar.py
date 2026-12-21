"""Compila El Apremiador con PyInstaller (modo carpeta, sin UPX) en macOS y Windows.

Es la única receta de compilación: la usan instalar.sh (Mac), instalar.ps1 (Windows) y el flujo
de GitHub Actions, para que la app sea la misma se compile donde se compile. La versión sale de
resumidor/__init__.py (única fuente) y se escribe en el Info.plist del Mac y en la ficha de
versión del .exe de Windows, junto con los créditos.

Uso (con el Python del entorno .venv):  python herramientas/compilar.py
Deja la app en dist/El Apremiador.app (Mac) o dist/El Apremiador/El Apremiador.exe (Windows).

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import datetime
import os
import plistlib
import re
import shutil
import subprocess
import sys

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
APP = "El Apremiador"
BUNDLE_ID = "es.benalmadena.rrhh.resumidor"   # se mantiene: macOS la reconoce como la misma app
AUTOR = "Fernando Jesús Hernández Ruiz"
CARGO = "Técnico de Administración General"
ORGANISMO = "Ayuntamiento de Benalmádena"

# Módulos de la biblioteca estándar y paquetes que la app no usa (reducen tamaño y arranque)
EXCLUIR = ["unittest", "pydoc", "pydoc_data", "doctest", "idlelib", "turtle", "turtledemo", "test", "setuptools",
           "pkg_resources", "pip", "sqlite3", "curses", "dbm", "xmlrpc", "multiprocessing", "numpy",
           "onnxruntime", "yaml", "ensurepip", "venv", "distutils", "http.server", "socketserver", "ftplib",
           "imaplib", "smtplib", "poplib", "mailbox", "wsgiref", "tkinter.tix"]


def version() -> str:
    with open(os.path.join(RAIZ, "resumidor", "__init__.py"), encoding="utf-8") as f:
        return re.search(r'^__version__ = "([^"]+)"', f.read(), re.M).group(1)


def copyright_() -> str:
    return f"© {datetime.date.today().year} {AUTOR}, {CARGO}, {ORGANISMO}"


def ficha_windows(destino: str) -> str:
    v = version()
    numeros = [int(x) for x in re.findall(r"\d+", v)[:4]]
    tupla = "(" + ", ".join(str(n) for n in (numeros + [0, 0, 0, 0])[:4]) + ")"
    with open(os.path.join(RAIZ, "recursos", "windows_version.plantilla.txt"), encoding="utf-8") as f:
        texto = f.read()
    texto = (texto.replace("{TUPLA}", tupla).replace("{VERSION}", v)
             .replace("{ANIO}", str(datetime.date.today().year)))
    with open(destino, "w", encoding="utf-8") as f:
        f.write(texto)
    return destino


def info_plist(app: str) -> None:
    ruta = os.path.join(app, "Contents", "Info.plist")
    with open(ruta, "rb") as f:
        datos = plistlib.load(f)
    v = version()
    datos.update({
        "CFBundleDisplayName": APP, "CFBundleName": APP, "CFBundleShortVersionString": v, "CFBundleVersion": v,
        "NSHumanReadableCopyright": copyright_(), "CFBundleGetInfoString": f"{APP} {v}. {copyright_()}",
        "CFBundleDevelopmentRegion": "es", "LSApplicationCategoryType": "public.app-category.productivity",
        "LSMinimumSystemVersion": "13.0", "NSHighResolutionCapable": True,
    })
    with open(ruta, "wb") as f:
        plistlib.dump(datos, f)


def main() -> int:
    os.chdir(RAIZ)
    for d in ("build", "dist"):
        shutil.rmtree(d, ignore_errors=True)
    os.makedirs("build", exist_ok=True)
    argumentos = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--log-level", "WARN", "--windowed",
                  "--onedir", "--noupx", "--name", APP]
    excluir = list(EXCLUIR)
    if sys.platform == "darwin":
        subprocess.run([sys.executable, "herramientas/icono.py", "build/icono.png", "--icns", "build/icono.icns"],
                       check=True, stdout=subprocess.DEVNULL)
        argumentos += ["--osx-bundle-identifier", BUNDLE_ID, "--icon", "build/icono.icns"]
        # OCR de Apple: ocrmac y los puentes de PyObjC que usa (Vision, Quartz, CoreML, AppKit...)
        argumentos += ["--collect-submodules", "ocrmac", "--collect-submodules", "Vision", "--collect-submodules",
                       "CoreML"]
        for m in ("Quartz", "Foundation", "CoreFoundation", "AppKit", "objc"):
            argumentos += ["--hidden-import", m]
        excluir.append("winrt")
    elif sys.platform == "win32":
        argumentos += ["--icon", os.path.join(RAIZ, "recursos", "icono.ico"),
                       "--version-file", ficha_windows(os.path.join(RAIZ, "build", "windows_version.txt"))]
        # OCR integrado de Windows (Windows.Media.Ocr) mediante los paquetes winrt
        argumentos += ["--collect-submodules", "winrt"]
        excluir += ["ocrmac", "objc", "Vision", "Quartz", "AppKit", "Foundation", "CoreML"]
    for m in excluir:
        argumentos += ["--exclude-module", m]
    argumentos.append("app.py")
    print(f"Compilando {APP} {version()} para {sys.platform}…", flush=True)
    subprocess.run(argumentos, check=True)
    if sys.platform == "darwin":
        app = os.path.join("dist", f"{APP}.app")
        info_plist(app)
    else:
        app = os.path.join("dist", APP, f"{APP}.exe")
    if not os.path.exists(app):
        print(f"No se ha generado {app}", file=sys.stderr)
        return 1
    print(f"App generada: {app}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
