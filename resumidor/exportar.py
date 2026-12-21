"""Exportación del resumen a Word (.docx) y texto plano.

Word: Book Antiqua 11, texto justificado y metadatos vacíos (sin autor, programa ni
comentarios que asocien el documento a una herramienta automática). Los cuadros (bloques
"tabla") se exportan como tablas de Word en Book Antiqua 11, y también a CSV para Excel.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import re

# Word (python-docx y lxml) se carga solo al exportar (Python 3.15, carga diferida)
lazy import csv
lazy import os
lazy import shutil
lazy import tempfile
lazy import zipfile
lazy from datetime import datetime

lazy import docx
lazy from docx.enum.text import WD_ALIGN_PARAGRAPH
lazy from docx.oxml import OxmlElement
lazy from docx.oxml.ns import qn
lazy from docx.shared import Cm, Pt, RGBColor

lazy from .procesos import Bloque, partir_encabezado

FUENTE = "Book Antiqua"


def _fuente(run, tam: float = 11, negrita: bool = False, cursiva: bool = False, color=None) -> None:

    run.font.name = FUENTE
    run.font.size = Pt(tam)
    run.font.bold = negrita
    run.font.italic = cursiva
    if color:
        run.font.color.rgb = RGBColor(*color)
    rpr = run._element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    for atributo in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(atributo), FUENTE)


def _limpiar_metadatos(documento) -> None:
    cp = documento.core_properties
    for campo in ("author", "last_modified_by", "title", "subject", "keywords", "comments", "category",
                  "content_status", "identifier", "language", "version"):
        try:
            setattr(cp, campo, "")
        except Exception:
            pass
    ahora = datetime.now().replace(microsecond=0)
    cp.created = ahora
    cp.modified = ahora
    cp.last_printed = ahora
    cp.revision = 1


def _partir_encabezado(texto: str) -> tuple[str, str]:
    """Compatibilidad: párrafos editados a mano con la forma "Encabezado: texto"."""
    cabeza, resto = partir_encabezado(texto)
    return (cabeza + ":", " " + resto) if cabeza else ("", texto)


def guardar_docx(bloques: list[Bloque], ruta: str) -> None:

    d = docx.Document()
    for seccion in d.sections:
        seccion.top_margin = seccion.bottom_margin = Cm(2.5)
        seccion.left_margin = seccion.right_margin = Cm(2.5)
    estilo = d.styles["Normal"]
    estilo.font.name = FUENTE
    estilo.font.size = Pt(11)
    rpr = estilo.element.get_or_add_rPr()
    rfonts = rpr.find(qn("w:rFonts"))
    if rfonts is None:
        rfonts = rpr.makeelement(qn("w:rFonts"), {})
        rpr.append(rfonts)
    for atributo in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rfonts.set(qn(atributo), FUENTE)

    for b in bloques:
        if b.tipo == "tabla":
            _tabla_docx(d, filas_tabla(b.texto))
            continue
        p = d.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
        fmt = p.paragraph_format
        fmt.space_after = Pt(6)
        fmt.line_spacing = 1.15
        if b.tipo == "titulo":
            fmt.space_before = Pt(12)
            fmt.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            _fuente(p.add_run(b.texto.upper()), 11, negrita=True)
        elif b.tipo == "seccion":
            fmt.space_before = Pt(12)
            _fuente(p.add_run(b.texto.upper()), 11, negrita=True)
        elif b.tipo == "subtitulo":
            fmt.space_before = Pt(10)
            fmt.space_after = Pt(2)
            fmt.keep_with_next = True
            fmt.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            _fuente(p.add_run(b.texto), 11, negrita=True)
        elif b.tipo == "nota":
            _fuente(p.add_run(b.texto), 11, cursiva=True, color=(0x55, 0x55, 0x55))
        elif b.tipo == "literal":
            fmt.left_indent = Cm(1)
            _fuente(p.add_run(b.texto), 11)
        else:
            cabeza, resto = _partir_encabezado(b.texto)
            if cabeza:
                _fuente(p.add_run(cabeza), 11, negrita=True)
            _fuente(p.add_run(resto), 11)

    _limpiar_metadatos(d)
    d.save(ruta)
    _limpiar_app_xml(ruta)


def filas_tabla(texto: str) -> list[list[str]]:
    filas = [linea.split("\t") for linea in texto.split("\n") if linea.strip()]
    ancho = max((len(f) for f in filas), default=0)
    return [f + [""] * (ancho - len(f)) for f in filas]


def _tabla_docx(d, filas: list[list[str]]) -> None:
    if not filas:
        return
    tabla = d.add_table(rows=len(filas), cols=len(filas[0]))
    tabla.style = "Table Grid"
    for i, fila in enumerate(filas):
        for j, valor in enumerate(fila):
            celda = tabla.cell(i, j)
            p = celda.paragraphs[0]
            p.paragraph_format.space_after = Pt(0)
            p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
            _fuente(p.add_run(valor), 11, negrita=(i == 0))
    # La fila de cabecera se repite en cada página
    trpr = tabla.rows[0]._tr.get_or_add_trPr()
    cabecera = OxmlElement("w:tblHeader")
    cabecera.set(qn("w:val"), "true")
    trpr.append(cabecera)
    separacion = d.add_paragraph()
    separacion.paragraph_format.space_after = Pt(6)


def guardar_csv(bloques: list[Bloque], ruta: str) -> int:
    """Guarda los cuadros del resultado en CSV (separado por punto y coma, UTF-8 con BOM: se abre
    bien en Excel en español). Devuelve el número de filas de datos guardadas."""
    filas: list[list[str]] = []
    for b in bloques:
        if b.tipo == "tabla":
            t = filas_tabla(b.texto)
            filas.extend(t if not filas else t[1:])
    with open(ruta, "w", encoding="utf-8-sig", newline="") as f:
        # Impide que Excel interprete nombres de archivo o contenido del modelo como fórmulas.
        escritor = csv.writer(f, delimiter=";")
        for fila in filas:
            escritor.writerow(["'" + c if c.lstrip().startswith(("=", "+", "-", "@")) else c for c in fila])
    return max(0, len(filas) - 1)


def _limpiar_app_xml(ruta: str) -> None:
    """Vacía docProps/app.xml (nombre de la aplicación generadora, plantilla, empresa)."""

    vacio = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties" '
        'xmlns:vt="http://schemas.openxmlformats.org/officeDocument/2006/docPropsVTypes"></Properties>'
    )
    fd, tmp = tempfile.mkstemp(suffix=".docx")
    os.close(fd)
    with zipfile.ZipFile(ruta) as origen, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as destino:
        for item in origen.infolist():
            datos = origen.read(item.filename)
            if item.filename == "docProps/app.xml":
                datos = vacio.encode()
            destino.writestr(item, datos)
    shutil.move(tmp, ruta)


def a_texto(bloques: list[Bloque]) -> str:
    salida: list[str] = []
    tras_subtitulo = False
    for b in bloques:
        if b.tipo in ("titulo", "seccion"):
            salida.append(("\n" if salida else "") + b.texto.upper())
        elif b.tipo == "tabla":
            salida.append(b.texto)  # una fila por línea y celdas separadas por tabuladores (se pega bien en Excel)
        elif tras_subtitulo and b.tipo == "parrafo":
            salida[-1] += "\n" + b.texto  # el encabezado y su párrafo, juntos
        else:
            salida.append(b.texto)
        tras_subtitulo = b.tipo == "subtitulo"
    return "\n\n".join(salida).strip() + "\n"


def guardar_txt(bloques: list[Bloque], ruta: str) -> None:
    with open(ruta, "w", encoding="utf-8") as f:
        f.write(a_texto(bloques))
