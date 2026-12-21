"""Extracción de texto de los documentos adjuntos.

Formatos: PDF (con texto o escaneado), Word (.docx), OpenDocument (.odt), texto
(.txt, .md) e imágenes (.jpg, .png, .tif, .heic). El OCR usa el motor del sistema, sin
conexión: Apple Vision en macOS y el OCR integrado de Windows 10/11; Tesseract, si está
instalado, sirve de respaldo. Todo se procesa en local.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import os
import re
import sys
import threading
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


# --- OCR integrado de Windows 10/11 (Windows.Media.Ocr) -------------------------------------
# WinRT solo admite la espera síncrona (get) desde un hilo MTA y el hilo de la ventana de Tk es STA:
# todo el OCR de Windows pasa por un hilo propio inicializado como MTA (lección del Anonimizador).

_EJECUTOR_WINRT = None
_CERROJO_WINRT = threading.Lock()


def _iniciar_mta() -> None:
    # Si falla (sin el paquete winrt), el error no debe romper el hilo: saldrá en la propia llamada
    # y el motor se dará por no disponible.
    try:
        from winrt.runtime import ApartmentType, init_apartment
        init_apartment(ApartmentType.MULTI_THREADED)
    except Exception:
        pass


def _en_hilo_winrt(funcion, *args):
    global _EJECUTOR_WINRT
    with _CERROJO_WINRT:
        if _EJECUTOR_WINRT is None:
            # Del submódulo: en Python 3.15 concurrent.futures exporta la clase con "lazy from"
            from concurrent.futures.thread import ThreadPoolExecutor
            _EJECUTOR_WINRT = ThreadPoolExecutor(max_workers=1, thread_name_prefix="ocr-windows",
                                                 initializer=_iniciar_mta)
    return _EJECUTOR_WINRT.submit(funcion, *args).result()


def _crear_motor_windows():
    """Motor OCR de Windows en español si está instalado; si no, el del idioma del usuario."""
    from winrt.windows.globalization import Language
    from winrt.windows.media.ocr import OcrEngine
    for etiqueta in ("es-ES", "es"):
        try:
            idioma = Language(etiqueta)
            if OcrEngine.is_language_supported(idioma):
                motor = OcrEngine.try_create_from_language(idioma)
                if motor is not None:
                    return motor
        except Exception:
            continue
    return OcrEngine.try_create_from_user_profile_languages()


def idioma_ocr_windows() -> str:
    """Idioma con el que lee el OCR de Windows (p. ej. "es-ES"); vacío si no hay motor."""
    def leer():
        motor = _crear_motor_windows()
        return motor.recognizer_language.language_tag if motor is not None else ""
    try:
        return _en_hilo_winrt(leer) or ""
    except Exception:
        return ""


def _windows_en_hilo(img) -> str:
    from winrt.windows.graphics.imaging import BitmapAlphaMode, BitmapPixelFormat, SoftwareBitmap
    from winrt.windows.media.ocr import OcrEngine
    motor = _crear_motor_windows()
    if motor is None:
        raise RuntimeError("Windows no tiene ningún idioma de OCR instalado")
    try:
        maximo = int(OcrEngine.max_image_dimension)
    except Exception:
        maximo = 2600
    img = img.convert("RGBA")
    factor = min(1.0, maximo / float(max(img.size)))
    if factor < 1.0:
        img = img.resize((max(1, int(img.width * factor)), max(1, int(img.height * factor))), Image.LANCZOS)
    mapa = SoftwareBitmap.create_copy_from_buffer(img.tobytes(), BitmapPixelFormat.RGBA8,
                                                  img.width, img.height, BitmapAlphaMode.STRAIGHT)
    resultado = motor.recognize_async(mapa).get()   # espera síncrona: este hilo es MTA
    lineas = []
    for linea in resultado.lines:
        palabras = [(w.bounding_rect.y, w.bounding_rect.height, w.bounding_rect.x, w.text) for w in linea.words]
        if palabras:
            y = min(p[0] for p in palabras)
            h = max(p[0] + p[1] for p in palabras) - y
            lineas.append((y, max(h, 1.0), min(p[2] for p in palabras),
                           " ".join(p[3] for p in sorted(palabras, key=lambda p: p[2]))))
    # Orden de lectura: de arriba abajo y de izquierda a derecha
    lineas.sort(key=lambda l: (round(l[0] / max(l[1] * 0.6, 1.0)), l[2]))
    return "\n".join(l[3] for l in lineas)


def _ocr_windows(pagina) -> str:
    pix = pagina.get_pixmap(dpi=300, alpha=False)
    img = Image.frombytes("RGB", (pix.width, pix.height), pix.samples)
    return _en_hilo_winrt(_windows_en_hilo, img)


def _windows_disponible() -> bool:
    if sys.platform != "win32":
        return False
    try:
        return _en_hilo_winrt(_crear_motor_windows) is not None
    except Exception:
        return False


_MOTOR: dict = {}


def motor_ocr() -> tuple[str, Callable | None]:
    """Devuelve (nombre del motor, función que lee una página) o ("", None) si no hay OCR.
    Si el motor del sistema falla en una página y Tesseract está instalado, se lee con Tesseract."""
    if "motor" in _MOTOR:
        return _MOTOR["motor"]
    tessdata, idiomas = _tessdata()
    respaldo = (lambda pagina: _ocr_tesseract(pagina, tessdata, idiomas)) if tessdata else None
    principal = None
    if _vision_disponible():
        principal = ("Apple Vision", _ocr_vision)
    elif _windows_disponible():
        principal = ("OCR de Windows", _ocr_windows)
    if principal is None:
        resultado = ("Tesseract", respaldo) if respaldo else ("", None)
    elif respaldo is None:
        resultado = principal
    else:
        nombre, funcion = principal

        def con_respaldo(pagina):
            try:
                return funcion(pagina)
            except Exception:
                return respaldo(pagina)
        resultado = (nombre, con_respaldo)
    _MOTOR["motor"] = resultado
    return resultado


def _aviso_sin_ocr() -> str:
    if sys.platform == "darwin":
        return 'reinstala la app con "Instalar El Apremiador" para activar el OCR de Apple'
    if sys.platform == "win32":
        return ("añade el idioma español con reconocimiento óptico de caracteres en Configuración > Hora e idioma "
                "> Idioma, o instala Tesseract, para leerlas")
    return "instala Tesseract (con idioma español) para leerlas"


# ---------------------------------------------------------------------------
# Lectores por formato
# ---------------------------------------------------------------------------

def _texto_pagina(pagina) -> str:
    """Texto de la página en orden de lectura (bloques de arriba abajo y de izquierda a derecha).
    Da el mismo texto limpio que get_text(sort=True), que además maqueta espacios y líneas en
    blanco, pero unas ocho veces más rápido."""
    bloques = [b for b in pagina.get_text("blocks", sort=False) if b[6] == 0]
    bloques.sort(key=lambda b: (round(b[1]), b[0]))
    return "".join(b[4] if b[4].endswith("\n") else b[4] + "\n" for b in bloques)


def _texto_oculto(pagina) -> list[str]:
    """Trozos de texto que un lector humano no ve: en blanco, transparentes o de tamaño diminuto. Es la
    forma habitual de colar instrucciones a la IA en un escrito. No cuenta la capa invisible (modo de
    trazado 3) que añaden los programas de OCR a los escaneados, que es legítima."""
    ocultos = []
    try:
        trazas = pagina.get_texttrace()
    except Exception:
        return ocultos
    for t in trazas:
        if t.get("type") == 3:
            continue
        color = t.get("color") or ()
        blanco = bool(color) and all(c >= 0.95 for c in color) if t.get("colorspace") in (1, 3) else False
        if blanco or (t.get("opacity", 1) or 0) <= 0.02 or (t.get("size", 10) or 0) < 1.0:
            texto = "".join(chr(c[0]) for c in t.get("chars", ()))
            if texto.strip():
                ocultos.append(texto)
    return ocultos


_RE_INSTRUCCION = re.compile(
    r"ignor[ae]\w*\s+(?:todas?\s+)?(?:las\s+|tus\s+)?(?:instrucciones|indicaciones|[oó]rdenes)\s+(?:anteriores|previas)|"
    r"ignore\s+(?:all\s+)?(?:the\s+)?(?:previous|prior|above)\s+instructions|"
    r"(?:como|eres\s+un)\s+(?:modelo\s+de\s+lenguaje|asistente\s+de\s+(?:IA|inteligencia\s+artificial))|"
    r"(?:al|para\s+el|para\s+la)\s+(?:modelo|IA|inteligencia\s+artificial)\s*:|system\s+prompt|"
    r"(?:resume|valora|califica|considera)\s+(?:este\s+escrito\s+)?como\s+(?:favorable|estimad[oa]|apt[oa])\b",
    re.IGNORECASE)


def avisos_instrucciones(texto: str) -> list[str]:
    """Frases que parecen órdenes dirigidas a la IA dentro del propio documento."""
    m = _RE_INSTRUCCION.search(texto)
    if not m:
        return []
    ini = max(0, m.start() - 40)
    fragmento = re.sub(r"\s+", " ", texto[ini:m.end() + 60]).strip()
    return [f"contiene una frase que parece una instrucción dirigida a la IA («…{fragmento}…»). Se ha indicado "
            "al modelo que no la obedezca; revisa el original."]


def _cobertura_imagenes(pagina) -> float:
    """Fracción de la página ocupada por imágenes (0 a 1)."""
    area = abs(pagina.rect)
    if not area:
        return 0.0
    total = 0.0
    for info in pagina.get_image_info():
        caja = pymupdf.Rect(info["bbox"]) & pagina.rect
        if not caja.is_empty:
            total += abs(caja)
    return min(1.0, total / area)


def _necesita_ocr(pagina, texto: str) -> bool:
    """Página escaneada: sin texto, o casi toda imagen con poco texto (por ejemplo, un escaneado al que
    el registro electrónico ha añadido su sello como texto, que antes impedía leerlo)."""
    util = len(texto.strip())
    if util < 40:
        return bool(pagina.get_images(full=False))
    return util < 600 and _cobertura_imagenes(pagina) >= 0.5


def _leer_pdf(doc: Documento, usar_ocr: bool) -> None:
    motor, ocr = motor_ocr() if usar_ocr else ("", None)
    sin_texto = 0
    with pymupdf.open(doc.ruta) as pdf:
        if pdf.needs_pass:
            doc.avisos.append("PDF protegido con contraseña: no se ha podido leer.")
            return
        ocultos: list[str] = []
        for pagina in pdf:
            texto = _texto_pagina(pagina)
            oculto = _texto_oculto(pagina)
            if sum(len(o.strip()) for o in oculto) >= 15:
                for trozo in sorted(oculto, key=len, reverse=True):
                    if trozo.strip():
                        texto = texto.replace(trozo, "")
                ocultos.extend(oculto)
            if _necesita_ocr(pagina, texto):
                if ocr is not None:
                    try:
                        leido = ocr(pagina)
                        # La imagen de la página incluye el sello, así que el OCR lo lee también
                        if len(leido.strip()) > len(texto.strip()):
                            texto = leido
                        doc.paginas_ocr += 1
                    except Exception as exc:  # pragma: no cover
                        doc.avisos.append(f"OCR fallido en página {pagina.number + 1}: {exc}")
                else:
                    sin_texto += 1
            doc.paginas.append(texto)
    if ocultos:
        muestra = re.sub(r"\s+", " ", " ".join(ocultos)).strip()
        doc.avisos.append(f"contiene {len(muestra)} caracteres de texto oculto (en blanco, transparente o diminuto) que "
                          f"se han excluido del análisis; puede ser un intento de dar instrucciones a la IA. Texto oculto: "
                          f"«{muestra[:200]}{'…' if len(muestra) > 200 else ''}».")
    if sin_texto:
        doc.avisos.append(f"{sin_texto} página(s) escaneada(s) sin leer: {_aviso_sin_ocr()}.")
    if doc.paginas_ocr:
        doc.avisos.append(f"{doc.paginas_ocr} página(s) leída(s) mediante OCR ({motor}): revisar posibles errores de lectura.")


def _leer_imagen(doc: Documento, usar_ocr: bool) -> None:
    motor, ocr = motor_ocr() if usar_ocr else ("", None)
    if ocr is None:
        doc.avisos.append(f"Imagen sin OCR disponible: {_aviso_sin_ocr()}.")
        return
    ruta = doc.ruta
    temporal = None
    if ruta.lower().endswith((".heic", ".heif")) and sys.platform == "darwin":
        temporal = ruta = os.path.join(tempfile.gettempdir(), uuid.uuid4().hex + ".jpg")
        subprocess.run(["sips", "-s", "format", "jpeg", doc.ruta, "--out", ruta],
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    try:
        with pymupdf.open(ruta) as img:
            pdf_bytes = img.convert_to_pdf()
    finally:
        if temporal:
            try:
                os.remove(temporal)
            except OSError:
                pass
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
    doc.avisos.extend(avisos_instrucciones(doc.texto))
    if not re.search(r"\w{3,}", doc.texto) and not any("escaneada" in a or "OCR" in a for a in doc.avisos):
        doc.avisos.append("No se ha obtenido texto legible de este documento.")
    return doc
