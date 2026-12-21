# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""Genera documentos de prueba (alegaciones, sentencia y un escaneado)."""

import os
import sys

from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

SALIDA = sys.argv[1] if len(sys.argv) > 1 else "muestras"
os.makedirs(SALIDA, exist_ok=True)

RELLENO = (
    "Como es sabido, el principio de igualdad, mérito y capacidad consagrado en los artículos 23.2 y 103.3 de la "
    "Constitución Española constituye la piedra angular del acceso al empleo público, tal y como ha reiterado de forma "
    "constante y pacífica la jurisprudencia del Tribunal Supremo y del Tribunal Constitucional, que exige a las "
    "Administraciones públicas actuar con plena objetividad, transparencia y sometimiento pleno a la ley y al Derecho."
)


def pdf(nombre, parrafos, paginas=2):
    c = canvas.Canvas(os.path.join(SALIDA, nombre), pagesize=A4)
    ancho, alto = A4
    porpagina = max(1, len(parrafos) // paginas + 1)
    for p in range(paginas):
        c.setFont("Helvetica", 8)
        c.drawString(40, alto - 30, "AYUNTAMIENTO DE BENALMÁDENA - REGISTRO GENERAL DE ENTRADA")
        y = alto - 70
        c.setFont("Helvetica", 10)
        for texto in parrafos[p * porpagina:(p + 1) * porpagina]:
            palabras, linea = texto.split(), ""
            for w in palabras:
                if c.stringWidth(linea + " " + w, "Helvetica", 10) > ancho - 100:
                    c.drawString(50, y, linea.strip())
                    y -= 13
                    linea = ""
                linea += " " + w
            c.drawString(50, y, linea.strip())
            y -= 22
        c.setFont("Helvetica", 7)
        c.drawString(40, 40, "Código Seguro de Verificación: 7HJK2-99XXA-QQ12. Puede verificar la autenticidad en https://sede.ejemplo.es")
        c.drawString(ancho - 90, 25, f"Página {p + 1} de {paginas}")
        c.showPage()
    c.save()


def plantilla(nombre, dni="12345678Z", correo="aspirante@correo.es"):
    return [
        "AL TRIBUNAL CALIFICADOR DEL PROCESO SELECTIVO PARA LA PROVISIÓN DE PLAZAS DE AUXILIAR ADMINISTRATIVO",
        f"D./Dña. {nombre}, con DNI {dni} y correo electrónico {correo}, aspirante en el proceso selectivo, ante el "
        "Tribunal comparece y, como mejor proceda en Derecho, DICE:",
        RELLENO,
        RELLENO,
        "PRIMERA. Que la pregunta 23 del primer ejercicio, relativa al plazo para interponer recurso de alzada, da como "
        "correcta la respuesta B (un mes), cuando el enunciado se refiere a un acto presunto, por lo que conforme al "
        "artículo 122.1 de la Ley 39/2015 el recurso puede interponerse en cualquier momento, siendo correcta la respuesta D.",
        "SEGUNDA. Que la pregunta 41 tiene dos respuestas correctas, ya que tanto la A como la C reproducen el artículo 21 "
        "de la Ley 7/1985 en su redacción vigente, lo que vulnera la base sexta de la convocatoria.",
        "Todo ello conforme a la STS 1234/2019, de 15 de marzo, y a la Sentencia del Tribunal Supremo de 3 de octubre de 2018.",
        RELLENO,
        "SOLICITA: que se anulen las preguntas 23 y 41 o, subsidiariamente, se corrija la plantilla en la pregunta 23.",
        "En Benalmádena, a 10 de noviembre de 2026.",
    ]


pdf("alegacion_garcia.pdf", plantilla("María García López", "12345678Z", "maria.garcia@correo.es"))
pdf("alegacion_ruiz.pdf", plantilla("Juan Ruiz Pérez", "87654321X", "jruiz@correo.es"))
pdf("alegacion_moreno.pdf", plantilla("Lucía Moreno Díaz", "11223344B", "lmoreno@correo.es"))
pdf("reclamacion_santos.pdf", [
    "Antonio Santos Gil, con DNI, formula RECLAMACIÓN contra la plantilla provisional de respuestas del primer ejercicio.",
    RELLENO,
    "Única. La pregunta 12 pregunta por el órgano competente para aprobar la oferta de empleo público y la plantilla "
    "señala al Pleno, cuando el artículo 21.1.g) de la Ley 7/1985 atribuye al Alcalde la aprobación de la oferta de empleo "
    "público de acuerdo con el presupuesto y la plantilla aprobados por el Pleno. Se cita la STSJ Andalucía 456/2021.",
    "Solicita que se modifique la respuesta correcta de la pregunta 12 a la opción A.",
], paginas=1)
pdf("recurso_lima.pdf", [
    "Pedro Lima Torres interpone recurso de alzada contra la calificación del segundo ejercicio.",
    "Alega falta de motivación de la calificación, porque el tribunal no publicó los criterios de corrección antes del "
    "ejercicio práctico, infringiendo el artículo 35.1 de la Ley 39/2015 y la base octava.",
    RELLENO,
    "Solicita que se le facilite la plantilla de corrección y se revise su calificación.",
], paginas=1)

# Sentencia
sentencia = [
    "JUZGADO DE LO CONTENCIOSO-ADMINISTRATIVO Nº 3 DE MÁLAGA",
    "Procedimiento abreviado 512/2025",
    "SENTENCIA Nº 245/2026",
    "En Málaga, a 14 de octubre de 2026.",
    "ANTECEDENTES DE HECHO",
    "PRIMERO. Por la representación de D. Carlos Vega Ruiz se interpuso recurso contencioso-administrativo contra la "
    "resolución del Ayuntamiento de Benalmádena que le excluyó de la bolsa de trabajo de Auxiliar Administrativo por no "
    "acreditar la titulación en plazo, solicitando su anulación, la inclusión en la bolsa y una indemnización de 6.000 euros.",
    "SEGUNDO. La Administración demandada se opuso alegando que las bases eran claras y no fueron impugnadas.",
    "FUNDAMENTOS DE DERECHO",
    "PRIMERO. El objeto del recurso es la exclusión del recurrente por no aportar el título en el plazo de subsanación.",
    "SEGUNDO. Consta que el recurrente aportó el resguardo de solicitud del título dentro del plazo. El artículo 68 de la "
    "Ley 39/2015 permite la subsanación, y la jurisprudencia admite el resguardo como acreditación de la titulación cuando "
    "los requisitos se poseían en la fecha de finalización del plazo de presentación de solicitudes. La exclusión es, por "
    "tanto, contraria a Derecho.",
    "TERCERO. No procede la indemnización solicitada, porque el recurrente no ha acreditado daño efectivo alguno ni ha "
    "sido llamado ningún integrante posterior de la bolsa.",
    "CUARTO. Al ser la estimación parcial, no procede hacer imposición de costas conforme al artículo 139.1 LJCA.",
    "FALLO",
    "Que debo estimar y estimo parcialmente el recurso contencioso-administrativo interpuesto por D. Carlos Vega Ruiz "
    "contra la resolución citada, que se anula por no ser conforme a Derecho, reconociendo el derecho del recurrente a "
    "ser incluido en la bolsa de trabajo en el lugar que le corresponda, desestimando la pretensión indemnizatoria. "
    "Sin imposición de costas.",
    "Contra esta sentencia no cabe recurso ordinario alguno, por razón de la cuantía.",
    "Notifíquese a las partes.",
]
c = canvas.Canvas(os.path.join(SALIDA, "sentencia_JCA3.pdf"), pagesize=A4)
c.setFont("Helvetica", 10)
y = 800
for t in sentencia:
    palabras, linea = t.split(), ""
    for w in palabras:
        if c.stringWidth(linea + " " + w, "Helvetica", 10) > 480:
            c.drawString(50, y, linea.strip()); y -= 13; linea = ""
            if y < 60:
                c.showPage(); c.setFont("Helvetica", 10); y = 800
        linea += " " + w
    c.drawString(50, y, linea.strip()); y -= 22
    if y < 60:
        c.showPage(); c.setFont("Helvetica", 10); y = 800
c.save()

# Escaneado: imagen de la reclamación
import pymupdf
src = pymupdf.open(os.path.join(SALIDA, "reclamacion_santos.pdf"))
pix = src[0].get_pixmap(dpi=200)
img = pymupdf.open()
p = img.new_page(width=pix.width * 72 / 200, height=pix.height * 72 / 200)
p.insert_image(p.rect, pixmap=pix)
img.save(os.path.join(SALIDA, "escaneado_santos.pdf"))
print("ok")
