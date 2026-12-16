"""Extracción de texto de los documentos adjuntos.

Formatos: PDF (con texto o escaneado), Word (.docx), OpenDocument (.odt), texto
(.txt, .md) e imágenes (.jpg, .png, .tif, .heic). El OCR usa el motor de Apple (Vision)
en macOS, sin conexión, y Tesseract en otros sistemas si está instalado.
Todo se procesa en local.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import os
import re
import sys
from dataclasses import dataclass, field

# Librerías pesadas con carga diferida (Python 3.15): solo se cargan al leer un documento
lazy import shutil
lazy import subprocess
lazy import tempfile
lazy import uuid
lazy import zipfile
lazy from collections.abc import Callable
lazy from xml.etree import ElementTree

lazy import pymupdf                      # PDF e imágenes
lazy import docx                         # Word
lazy from docx.table import Table
lazy from docx.text.paragraph import Paragraph
lazy from PIL import Image               # OCR
lazy from ocrmac import ocrmac           # OCR de Apple (solo macOS)

EXTENSIONES = (".pdf", ".docx", ".odt", ".txt", ".md", ".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".heif")


@dataclass
class Documento:
    ruta: str
    nombre: str
    paginas: list[str] = field(default_factory=list)
    texto: str = ""
    avisos: list[str] = field(default_factory=list)
    paginas_ocr: int = 0

    @property
    def num_paginas(self) -> int:
        return len(self.paginas)


# ---------------------------------------------------------------------------
# OCR: motor de Apple (Vision, sin conexión) en macOS; Tesseract como respaldo
# ---------------------------------------------------------------------------

def _tessdata() -> tuple[str | None, str]:
    """Devuelve (carpeta tessdata, idiomas) si Tesseract está instalado."""
    ruta = os.environ.get("TESSDATA_PREFIX")
    ejecutable = shutil.which("tesseract")
    if not ruta and ejecutable:
        # Solo se pregunta a PyMuPDF si Tesseract existe: su comprobación lanza una orden de consola
        # cuyo mensaje de error, en Windows en español, no es UTF-8 y ensucia la salida.
        if sys.platform == "win32":
            ruta = os.path.join(os.path.dirname(ejecutable), "tessdata")
        else:
            try:
                ruta = pymupdf.get_tessdata()
            except Exception:
                ruta = None
    if not ruta or not os.path.isdir(ruta):
        for candidata in (
            "/opt/homebrew/share/tessdata",
            "/usr/local/share/tessdata",
            r"C:\Program Files\Tesseract-OCR\tessdata",
            os.path.join(os.environ.get("LOCALAPPDATA", ""), "Programs", "Tesseract-OCR", "tessdata"),
            "/usr/share/tesseract-ocr/5/tessdata",
            "/usr/share/tesseract-ocr/4.00/tessdata",
        ):
            if os.path.isdir(candidata):
                ruta = candidata
                break
    if not ruta or not os.path.isdir(ruta):
        return None, ""
    disponibles = {f[:-12] for f in os.listdir(ruta) if f.endswith(".traineddata")}
    if "spa" in disponibles:
        idiomas = "spa"
    elif "eng" in disponibles:
        idiomas = "eng"
    else:
        return None, ""
    return ruta, idiomas


def _vision_disponible() -> bool:
    if sys.platform != "darwin":
        return False
    try:
        from ocrmac import ocrmac  # noqa: F401
        return True
    except Exception:
        return False


def _ordenar_vision(res) -> str:
    """Ordena las observaciones de Vision (caja normalizada, origen abajo a la izquierda) en líneas."""
    items = []
    for r in res:
        try:
            txt, _conf, caja = r[0], r[1], r[2]
            x, y, _w, h = caja
            items.append((1 - (y + h / 2), x, h, txt))
        except Exception:
            continue
    items.sort()
    lineas, actual, y_act, h_act = [], [], None, None
    for yc, x, h, txt in items:
        if y_act is None or abs(yc - y_act) <= max(h, h_act or h) * 0.6:
            actual.append((x, txt))
            y_act = yc if y_act is None else (y_act + yc) / 2
            h_act = h
        else:
            lineas.append(" ".join(t for _, t in sorted(actual)))
            actual, y_act, h_act = [(x, txt)], yc, h
    if actual:
        lineas.append(" ".join(t for _, t in sorted(actual)))
    return "\n".join(lineas)


def _ocr_vision(pagina) -> str:
    pix = pagina.get_pixmap(dpi=300, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    for idiomas in (["es-ES", "en-US"], None):
        try:
            res = ocrmac.OCR(img, language_preference=idiomas, recognition_level="accurate").recognize()
            return _ordenar_vision(res)
        except Exception:
            if idiomas is None:
                raise
    return ""


def _ocr_tesseract(pagina, tessdata: str, idiomas: str) -> str:
    tp = pagina.get_textpage_ocr(language=idiomas, dpi=300, full=True, tessdata=tessdata)
    return pagina.get_text("text", textpage=tp, sort=True)


def motor_ocr() -> tuple[str, Callable | None]:
    """Devuelve (nombre del motor, función que lee una página) o ("", None) si no hay OCR."""
    if _vision_disponible():
        return "Apple Vision", _ocr_vision
    tessdata, idiomas = _tessdata()
    if tessdata:
        return "Tesseract", lambda pagina: _ocr_tesseract(pagina, tessdata, idiomas)
    return "", None


def ocr_disponible() -> bool:
    return motor_ocr()[1] is not None


def _aviso_sin_ocr() -> str:
    if sys.platform == "darwin":
        return 'reinstala la app con "Instalar El Apremiador" para activar el OCR de Apple'
    return "instala Tesseract (con idioma español) para leerlas"


# ---------------------------------------------------------------------------
# Lectores por formato
# ---------------------------------------------------------------------------

def _leer_pdf(doc: Documento, usar_ocr: bool) -> None:
    motor, ocr = motor_ocr() if usar_ocr else ("", None)
    sin_texto = 0
    with pymupdf.open(doc.ruta) as pdf:
        if pdf.needs_pass:
            doc.avisos.append("PDF protegido con contraseña: no se ha podido leer.")
            return
        for pagina in pdf:
            texto = pagina.get_text("text", sort=True) or ""
            if len(texto.strip()) < 40 and pagina.get_images(full=False):
                if ocr is not None:
                    try:
                        texto = ocr(pagina)
                        doc.paginas_ocr += 1
                    except Exception as exc:  # pragma: no cover
                        doc.avisos.append(f"OCR fallido en página {pagina.number + 1}: {exc}")
                else:
                    sin_texto += 1
            doc.paginas.append(texto)
    if sin_texto:
        doc.avisos.append(f"{sin_texto} página(s) escaneada(s) sin texto: {_aviso_sin_ocr()}.")
    if doc.paginas_ocr:
        doc.avisos.append(f"{doc.paginas_ocr} página(s) leída(s) mediante OCR ({motor}): revisar posibles errores de lectura.")


def _leer_imagen(doc: Documento, usar_ocr: bool) -> None:
    motor, ocr = motor_ocr() if usar_ocr else ("", None)
    if ocr is None:
        doc.avisos.append(f"Imagen sin OCR disponible: {_aviso_sin_ocr()}.")
        return
    ruta = doc.ruta
    if ruta.lower().endswith((".heic", ".heif")) and sys.platform == "darwin":
        ruta = os.path.join(tempfile.gettempdir(), uuid.uuid4().hex + ".jpg")
        subprocess.run(["sips", "-s", "format", "jpeg", doc.ruta, "--out", ruta],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    with pymupdf.open(ruta) as img:
        pdf_bytes = img.convert_to_pdf()
    with pymupdf.open("pdf", pdf_bytes) as pdf:
        for pagina in pdf:
            doc.paginas.append(ocr(pagina))
            doc.paginas_ocr += 1
    doc.avisos.append(f"Documento leído mediante OCR ({motor}): revisar posibles errores de lectura.")


def _leer_docx(doc: Documento) -> None:
    d = docx.Document(doc.ruta)
    partes: list[str] = []
    # Recorre el cuerpo en orden (párrafos y tablas)
    for elemento in d.element.body.iterchildren():
        etiqueta = elemento.tag.rsplit("}", 1)[-1]
        if etiqueta == "p":
            partes.append(Paragraph(elemento, d).text)
        elif etiqueta == "tbl":
            for fila in Table(elemento, d).rows:
                celdas = []
                for celda in fila.cells:
                    t = celda.text.strip()
                    if t and (not celdas or celdas[-1] != t):
                        celdas.append(t)
                if celdas:
                    partes.append(" | ".join(celdas))
    doc.paginas.append("\n".join(partes))


def _leer_odt(doc: Documento) -> None:
    with zipfile.ZipFile(doc.ruta) as z:
        xml = z.read("content.xml")
    raiz = ElementTree.fromstring(xml)
    ns_text = "urn:oasis:names:tc:opendocument:xmlns:text:1.0"
    partes = []
    for elem in raiz.iter():
        if elem.tag in (f"{{{ns_text}}}p", f"{{{ns_text}}}h"):
            partes.append("".join(elem.itertext()))
    doc.paginas.append("\n".join(partes))


def _leer_txt(doc: Documento) -> None:
    with open(doc.ruta, "rb") as f:
        datos = f.read()
    for codificacion in ("utf-8-sig", "cp1252", "latin-1"):
        try:
            doc.paginas.append(datos.decode(codificacion))
            return
        except UnicodeDecodeError:
            continue


def extraer(ruta: str, usar_ocr: bool = True) -> Documento:
    doc = Documento(ruta=ruta, nombre=os.path.basename(ruta))
    ext = os.path.splitext(ruta)[1].lower()
    try:
        if ext == ".pdf":
            _leer_pdf(doc, usar_ocr)
        elif ext == ".docx":
            _leer_docx(doc)
        elif ext == ".odt":
            _leer_odt(doc)
        elif ext in (".txt", ".md"):
            _leer_txt(doc)
        elif ext in (".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".heif"):
            _leer_imagen(doc, usar_ocr)
        elif ext == ".doc":
            doc.avisos.append("Formato .doc antiguo no admitido: guárdalo como .docx o PDF.")
        else:
            doc.avisos.append("Formato no admitido.")
    except Exception as exc:
        doc.avisos.append(f"No se ha podido leer el archivo: {exc}")
    doc.texto = "\n\n".join(doc.paginas)
    if not re.search(r"\w{3,}", doc.texto):
        doc.avisos.append("No se ha obtenido texto legible de este documento.")
    return doc
