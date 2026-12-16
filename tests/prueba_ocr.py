"""Comprueba qué motor de OCR elige la app en cada sistema y que la lectura funciona.

Windows: Tesseract en Archivos de programa (sin PATH), en el PATH, por TESSDATA_PREFIX, en la
carpeta de usuario, sin idioma español y sin instalar (en ese caso no debe lanzarse ninguna orden
de consola). Mac: el OCR de Apple tiene prioridad aunque haya Tesseract, y si falta se usa
Tesseract. Además lee de verdad un PDF escaneado con Tesseract usando la ruta detectada en modo
Windows, y simula el OCR de Apple para comprobar el recorrido completo hasta el texto.

Uso: python tests/prueba_ocr.py   (en Linux necesita Tesseract con español: tesseract-ocr-spa)
Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import contextlib
import os
import shutil
import subprocess
import sys
import tempfile
import types

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

import pymupdf  # noqa: E402

from resumidor import extraccion  # noqa: E402

MUESTRAS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "muestras")
ESCANEADO = os.path.join(MUESTRAS, "escaneado_santos.pdf")
TESSDATA_REAL = next((r for r in ("/usr/share/tesseract-ocr/5/tessdata", "/usr/share/tesseract-ocr/4.00/tessdata",
                                  "/opt/homebrew/share/tessdata") if os.path.isdir(r)), None)
fallos: list[str] = []


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    print(("  OK   " if condicion else "  FALLO ") + nombre + (f"  ({detalle})" if detalle else ""))
    if not condicion:
        fallos.append(nombre)


@contextlib.contextmanager
def sistema(plataforma: str, which: str | None = None, entorno: dict | None = None, ocrmac_falso=None,
            sin_consola: bool = False):
    """Simula otro sistema operativo para la detección del motor de OCR."""
    guardado = (sys.platform, shutil.which, dict(os.environ), subprocess.run, pymupdf.get_tessdata, os.path.isdir)
    modulos = {k: sys.modules.get(k) for k in ("ocrmac", "ocrmac.ocrmac")}
    llamadas: list = []
    sys.platform = plataforma
    if plataforma in ("win32", "darwin"):  # las carpetas de Tesseract de este equipo Linux no existen allí
        isdir = os.path.isdir
        os.path.isdir = lambda r: False if str(r).startswith(("/usr/", "/opt/")) else isdir(r)
    shutil.which = lambda nombre, *a, **k: which if nombre == "tesseract" else None
    for k in ("TESSDATA_PREFIX", "LOCALAPPDATA"):
        os.environ.pop(k, None)
    os.environ.update(entorno or {})
    if sin_consola:
        def prohibido(*a, **k):
            llamadas.append(a)
            raise AssertionError("se ha lanzado una orden de consola")
        subprocess.run = prohibido
        pymupdf.get_tessdata = prohibido
    if ocrmac_falso is not None:
        sys.modules["ocrmac"] = types.SimpleNamespace(ocrmac=ocrmac_falso)
        sys.modules["ocrmac.ocrmac"] = ocrmac_falso
    else:
        sys.modules["ocrmac"] = None  # import de ocrmac falla, como en Windows o en un Mac sin él
    try:
        yield llamadas
    finally:
        sys.platform, shutil.which, entorno_previo, subprocess.run, pymupdf.get_tessdata, os.path.isdir = guardado
        os.environ.clear()
        os.environ.update(entorno_previo)
        for k, v in modulos.items():
            if v is None:
                sys.modules.pop(k, None)
            else:
                sys.modules[k] = v


def tessdata(base: str, *idiomas: str) -> str:
    os.makedirs(base, exist_ok=True)
    for i in idiomas:
        destino = os.path.join(base, f"{i}.traineddata")
        origen = os.path.join(TESSDATA_REAL or "", f"{i}.traineddata")
        if os.path.exists(origen):
            os.symlink(origen, destino)
        else:
            open(destino, "wb").close()
    return base


def main() -> int:
    raiz = tempfile.mkdtemp(prefix="ocr-")
    os.chdir(raiz)  # la ruta C:\Program Files\... se crea aquí con su nombre literal

    print("Windows")
    # 1. Instalador oficial (UB Mannheim) sin añadir al PATH: se encuentra en Archivos de programa
    tessdata(r"C:\Program Files\Tesseract-OCR\tessdata", "spa", "eng", "osd")
    with sistema("win32", which=None, sin_consola=True) as llamadas:
        motor, ocr = extraccion.motor_ocr()
        datos = extraccion._tessdata()
    comprobar("Tesseract en Archivos de programa, sin PATH", motor == "Tesseract" and datos[1] == "spa", f"{datos}")
    comprobar("  sin lanzar órdenes de consola", not llamadas)
    shutil.rmtree(r"C:\Program Files\Tesseract-OCR\tessdata")  # en Linux es un único nombre de carpeta

    # 2. Tesseract en el PATH en otra carpeta: usa la carpeta tessdata junto al ejecutable
    otra = os.path.join(raiz, "D", "OCR")
    tessdata(os.path.join(otra, "tessdata"), "spa")
    with sistema("win32", which=os.path.join(otra, "tesseract.exe"), sin_consola=True) as llamadas:
        datos = extraccion._tessdata()
    comprobar("Tesseract en el PATH (otra carpeta)", datos == (os.path.join(otra, "tessdata"), "spa"), f"{datos}")
    comprobar("  sin lanzar órdenes de consola", not llamadas)

    # 3. TESSDATA_PREFIX manda sobre todo lo demás
    prefijo = tessdata(os.path.join(raiz, "prefijo"), "spa")
    with sistema("win32", which=os.path.join(otra, "tesseract.exe"), entorno={"TESSDATA_PREFIX": prefijo},
                 sin_consola=True):
        datos = extraccion._tessdata()
    comprobar("TESSDATA_PREFIX", datos == (prefijo, "spa"), f"{datos}")

    # 4. Instalación solo para el usuario (%LOCALAPPDATA%\Programs\Tesseract-OCR)
    local = os.path.join(raiz, "Local")
    tessdata(os.path.join(local, "Programs", "Tesseract-OCR", "tessdata"), "spa")
    with sistema("win32", entorno={"LOCALAPPDATA": local}, sin_consola=True):
        datos = extraccion._tessdata()
    comprobar("Tesseract instalado solo para el usuario", datos[1] == "spa" and datos[0].startswith(local), f"{datos}")

    # 5. Sin idioma español: usa inglés
    solo_eng = tessdata(os.path.join(raiz, "eng"), "eng")
    with sistema("win32", entorno={"TESSDATA_PREFIX": solo_eng}, sin_consola=True):
        datos = extraccion._tessdata()
    comprobar("Sin español: usa inglés", datos == (solo_eng, "eng"), f"{datos}")

    # 6. Sin Tesseract: no hay OCR, aviso claro y ninguna orden de consola (el fallo de la 1.3.0)
    with sistema("win32", which=None, sin_consola=True) as llamadas:
        motor, ocr = extraccion.motor_ocr()
        aviso = extraccion._aviso_sin_ocr()
    comprobar("Sin Tesseract: OCR no disponible", ocr is None and motor == "")
    comprobar("  sin lanzar órdenes de consola", not llamadas)
    comprobar("  aviso para instalar Tesseract", "Tesseract" in aviso, aviso)

    # 7. Lectura real de un PDF escaneado con la ruta detectada en modo Windows
    if TESSDATA_REAL and os.path.exists(os.path.join(TESSDATA_REAL, "spa.traineddata")):
        tessdata(r"C:\Program Files\Tesseract-OCR\tessdata", "spa", "eng")
        with sistema("win32", which=None, sin_consola=True):
            motor, ocr = extraccion.motor_ocr()
        doc = extraccion.Documento(ESCANEADO, os.path.basename(ESCANEADO))
        sys.modules["ocrmac"] = None
        _con_motor(motor, ocr, lambda: extraccion._leer_pdf(doc, True))
        texto = "\n".join(doc.paginas)
        comprobar("Lectura real de un escaneado (Tesseract, español)",
                  doc.paginas_ocr >= 1 and len(texto) > 200 and "Tesseract" in " ".join(doc.avisos),
                  f"{doc.paginas_ocr} página(s), {len(texto)} caracteres")
        comprobar("  tildes y eñes", any(c in texto for c in "áéíóúñÁÉÍÓÚÑ"))
        shutil.rmtree(r"C:\Program Files\Tesseract-OCR\tessdata")  # en Linux es un único nombre de carpeta
    else:
        comprobar("Lectura real con Tesseract", False, "falta tesseract-ocr-spa en este equipo")

    print("Mac")
    # 8. Con el OCR de Apple disponible se usa siempre, aunque también haya Tesseract (Homebrew)
    llamadas_vision: list = []

    class OCRFalso:
        def __init__(self, imagen, language_preference=None, recognition_level=None):
            llamadas_vision.append((imagen.size, language_preference, recognition_level))

        def recognize(self):  # (texto, confianza, caja normalizada con origen abajo a la izquierda)
            return [("López.", 0.9, (0.55, 0.80, 0.2, 0.03)), ("Doña María", 0.9, (0.10, 0.80, 0.4, 0.03)),
                    ("Segunda línea", 0.9, (0.10, 0.70, 0.4, 0.03))]

    falso = types.SimpleNamespace(OCR=OCRFalso)
    homebrew = tessdata(os.path.join(raiz, "homebrew"), "spa")
    with sistema("darwin", which="/opt/homebrew/bin/tesseract", entorno={"TESSDATA_PREFIX": homebrew},
                 ocrmac_falso=falso):
        motor, ocr = extraccion.motor_ocr()
        comprobar("Con OCR de Apple: se usa Apple Vision aunque haya Tesseract", motor == "Apple Vision", motor)
        doc = extraccion.Documento(ESCANEADO, os.path.basename(ESCANEADO))
        extraccion._leer_pdf(doc, True)
    texto = doc.paginas[0] if doc.paginas else ""
    comprobar("  recorrido completo: página a imagen de 300 ppp y vuelta a texto",
              bool(llamadas_vision) and llamadas_vision[0][0][0] > 2000 and doc.paginas_ocr >= 1,
              f"imagen {llamadas_vision[0][0] if llamadas_vision else '-'}")
    comprobar("  idiomas pedidos: español y luego inglés", bool(llamadas_vision) and llamadas_vision[0][1] == ["es-ES", "en-US"]
              and llamadas_vision[0][2] == "accurate")
    comprobar("  orden de lectura por líneas y de izquierda a derecha", texto == "Doña María López.\nSegunda línea", repr(texto))
    comprobar("  aviso con el motor usado", "Apple Vision" in " ".join(doc.avisos))

    # 9. Mac sin OCR de Apple (app antigua o librería ausente): usa Tesseract si existe
    with sistema("darwin", which="/opt/homebrew/bin/tesseract", entorno={"TESSDATA_PREFIX": homebrew}):
        motor, _ = extraccion.motor_ocr()
    comprobar("Mac sin OCR de Apple: usa Tesseract", motor == "Tesseract", motor)
    with sistema("darwin", which=None):
        motor, _ = extraccion.motor_ocr()
        aviso = extraccion._aviso_sin_ocr()
    comprobar("Mac sin ninguno: aviso para reinstalar con el instalador", motor == "" and "Instalar El Apremiador" in aviso, aviso)

    os.chdir("/")
    shutil.rmtree(raiz, ignore_errors=True)
    print("\n" + ("OK: OCR correcto en todos los casos" if not fallos else f"FALLOS: {', '.join(fallos)}"))
    return 1 if fallos else 0


def _con_motor(motor, ocr, accion):
    """Ejecuta la lectura con el motor ya detectado en modo Windows (la lectura en sí no depende del sistema)."""
    original = extraccion.motor_ocr
    extraccion.motor_ocr = lambda: (motor, ocr)
    try:
        accion()
    finally:
        extraccion.motor_ocr = original


if __name__ == "__main__":
    sys.exit(main())
