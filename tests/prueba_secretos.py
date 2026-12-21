"""Custodia de la clave de OpenRouter en Windows (1.4.0): Administrador de credenciales y traslado
de la clave que las versiones anteriores guardaban en un archivo.

En Windows usa el Administrador de credenciales real con un destino de prueba (no toca la clave del
usuario). En otros sistemas simula el Administrador de credenciales en memoria.

Uso: python tests/prueba_secretos.py
Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import os
import sys
import tempfile

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))
os.environ.pop("OPENROUTER_API_KEY", None)

from resumidor import secretos  # noqa: E402

fallos: list[str] = []


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    print(("  OK   " if condicion else "  FALLO ") + nombre + (f"  ({detalle})" if detalle else ""))
    if not condicion:
        fallos.append(nombre)


def main() -> int:
    carpeta = tempfile.mkdtemp(prefix="secretos-")
    os.environ["APPDATA"] = carpeta
    os.environ["XDG_CONFIG_HOME"] = carpeta
    real = sys.platform == "win32"
    almacen: dict = {}
    if real:
        print("Administrador de credenciales real (destino de prueba)")
        destino = "El Apremiador - prueba automatica"
        orig = (secretos._cred_leer, secretos._cred_escribir, secretos._cred_borrar)
        secretos._cred_leer = lambda d=destino: orig[0](destino)
        secretos._cred_escribir = lambda c, d=destino: orig[1](c, destino)
        secretos._cred_borrar = lambda d=destino: orig[2](destino)
        secretos._cred_borrar()
    else:
        print("Administrador de credenciales simulado")
        secretos.sys = type("S", (), {"platform": "win32"})()
        secretos._cred_leer = lambda d=None: almacen.get("clave")
        secretos._cred_escribir = lambda c, d=None: almacen.__setitem__("clave", c)
        secretos._cred_borrar = lambda d=None: almacen.pop("clave", None)

    archivo = secretos._archivo()
    comprobar("Carpeta de ajustes con el nombre interno de siempre", os.path.basename(os.path.dirname(archivo))
              == "Resumidor Juridico" and secretos.SERVICIO == "Resumidor Juridico - OpenRouter")
    comprobar("Sin clave: cadena vacía", secretos.leer_clave() == "")

    # Traslado de la clave de la versión anterior
    with open(archivo, "w", encoding="utf-8") as f:
        f.write("sk-or-antigua\n")
    comprobar("Lee la clave antigua del archivo", secretos.leer_clave() == "sk-or-antigua")
    comprobar("  la traslada al Administrador de credenciales", secretos._cred_leer() == "sk-or-antigua")
    comprobar("  y borra el archivo solo después de comprobarlo", not os.path.exists(archivo))
    comprobar("  la siguiente lectura sale del Administrador", secretos.leer_clave() == "sk-or-antigua")

    # Clave nueva, con caracteres no ASCII por si acaso
    secretos.guardar_clave("  sk-or-nueva-ñ  ")
    comprobar("Guardar una clave nueva", secretos.leer_clave() == "sk-or-nueva-ñ" and not os.path.exists(archivo))

    # Si el Administrador falla al escribir, el archivo antiguo no se borra
    with open(archivo, "w", encoding="utf-8") as f:
        f.write("sk-or-archivo")
    escribir = secretos._cred_escribir
    secretos._cred_escribir = lambda c, d=None: (_ for _ in ()).throw(OSError("fallo simulado"))
    secretos.guardar_clave("sk-or-sin-administrador")
    comprobar("Administrador no disponible: se guarda en el archivo", secretos._leer_archivo() == "sk-or-sin-administrador")
    comprobar("  y esa es la clave que se lee", secretos.leer_clave() == "sk-or-sin-administrador")
    secretos._cred_escribir = escribir

    # Borrar la clave
    secretos.guardar_clave("")
    comprobar("Borrar la clave", secretos.leer_clave() == "" and not os.path.exists(archivo))

    os.environ["OPENROUTER_API_KEY"] = "sk-or-entorno"
    comprobar("La variable de entorno tiene preferencia", secretos.leer_clave() == "sk-or-entorno")
    os.environ.pop("OPENROUTER_API_KEY")
    if real:
        secretos._cred_borrar()

    print("\n" + ("OK: custodia de la clave correcta" if not fallos else f"FALLOS: {', '.join(fallos)}"))
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
