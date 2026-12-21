"""Prepara los ZIP de entrega desde el código y la app comprobada en cada sistema.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""
import argparse
import os
from pathlib import Path
import subprocess
import tempfile
import zipfile

from compilar import APP, RAIZ, version


def empaquetar(sistema, fuentes=False):
    os.chdir(RAIZ)
    mac = sistema == "macOS"
    archivos = [".python-version", "pyproject.toml", "requirements.txt", "requirements-compilacion.txt",
                "requirements-" + sistema.lower() + ".lock", "app.py", "MANUAL.md",
                "herramientas/compilar.py", "herramientas/icono.py"]
    archivos.extend(sorted(Path("resumidor").glob("*.py")))
    if mac:
        archivos += ["Instalar El Apremiador.applescript", "instalar.sh", "compilar_mac.sh",
                     "recursos/instalador.icns", "recursos/icono.icns", "LEEME.md"]
    else:
        archivos += ["Instalar El Apremiador.cmd", "instalar.ps1", "recursos/windows_version.plantilla.txt",
                     "recursos/instalador.ico", "recursos/icono.ico", "LEEME_windows.md"]
    etiqueta = f"El-Apremiador-{version()}-{sistema}" + ("-fuentes" if fuentes else "")
    destino = Path("entrega", etiqueta + ".zip")
    destino.parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        temporal = Path(tmp, "paquete.zip")
        with zipfile.ZipFile(temporal, "w", zipfile.ZIP_DEFLATED) as z:
            for archivo in archivos:
                ruta = Path(archivo)
                nombre = etiqueta + "/" + ruta.as_posix()
                if ruta.suffix in (".ps1", ".cmd"):
                    z.writestr(nombre, ruta.read_bytes().replace(b"\r\n", b"\n").replace(b"\n", b"\r\n"))
                else:
                    z.write(ruta, nombre)
            if mac:
                z.write(f"Instalar {APP}.app/Contents/Resources/instalador.applescript",
                        etiqueta + "/recursos/instalador.applescript")
            if not fuentes:
                informe = Path("build/autoprueba.txt").read_text(encoding="utf-8")
                if "AUTOPRUEBA SUPERADA" not in informe or f"{APP} {version()} " not in informe:
                    raise RuntimeError("Falta la autoprueba correcta de esta versión.")
                if mac:
                    copia = Path(tmp, APP + ".app.zip")
                    subprocess.run(["ditto", "-c", "-k", "--keepParent", f"dist/{APP}.app", copia], check=True)
                    z.write(copia, etiqueta + "/app/" + copia.name, zipfile.ZIP_STORED)
                else:
                    carpeta = Path("dist", APP)
                    if not (carpeta / (APP + ".exe")).is_file():
                        raise FileNotFoundError("Falta el ejecutable de Windows.")
                    for archivo in sorted(carpeta.rglob("*")):
                        if archivo.is_file():
                            z.write(archivo, etiqueta + "/app/" + archivo.relative_to("dist").as_posix())
        with zipfile.ZipFile(temporal) as z:
            if z.testzip() is not None:
                raise RuntimeError("ZIP dañado")
        import shutil
        shutil.move(temporal, destino)
    print(destino)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("sistema", choices=["macOS", "Windows"])
    parser.add_argument("--fuentes", action="store_true", help="Sin binarios, para compilar en destino")
    args = parser.parse_args()
    empaquetar(args.sistema, args.fuentes)
