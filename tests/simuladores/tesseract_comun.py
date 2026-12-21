"""Lectura real con Tesseract (el que lleva PyMuPDF) para el simulador del OCR de Windows.

Devuelve líneas de palabras con caja en píxeles: [(texto, x, y, ancho, alto), ...].
Necesita los diccionarios de Tesseract (TESSDATA_PREFIX o la carpeta habitual de Linux).
Adaptado del Anonimizador. Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General,
Ayuntamiento de Benalmádena.
"""
import io
import os
import threading

import pymupdf

CONTADOR = {"llamadas": 0, "max_lado": 0, "hilos": set()}


def _tessdata() -> str:
    for r in (os.environ.get("TESSDATA_PREFIX", ""), "/usr/share/tesseract-ocr/5/tessdata",
              "/usr/share/tesseract-ocr/4.00/tessdata"):
        if r and os.path.isfile(os.path.join(r, "spa.traineddata")):
            return r
    raise RuntimeError("faltan los diccionarios de Tesseract en español para el simulador")


def leer(img):
    CONTADOR["llamadas"] += 1
    CONTADOR["max_lado"] = max(CONTADOR["max_lado"], max(img.size))
    CONTADOR["hilos"].add(threading.current_thread().name)
    buf = io.BytesIO()
    img.convert("RGB").save(buf, format="PNG")
    with pymupdf.open("png", buf.getvalue()) as im:
        pdf = pymupdf.open("pdf", im.convert_to_pdf())
    pagina = pdf[0]
    escala = img.width / pagina.rect.width
    tp = pagina.get_textpage_ocr(language="spa", dpi=int(72 * escala), full=True, tessdata=_tessdata())
    lineas: dict = {}
    orden = []
    for x0, y0, x1, y1, t, bloque, linea, _n in pagina.get_text("words", textpage=tp):
        k = (bloque, linea)
        if k not in lineas:
            lineas[k] = []
            orden.append(k)
        lineas[k].append((t, x0 * escala, y0 * escala, (x1 - x0) * escala, (y1 - y0) * escala))
    return [lineas[k] for k in orden]
