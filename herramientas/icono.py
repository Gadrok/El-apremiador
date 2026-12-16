"""Genera el icono de El Apremiador: una prensa de husillo que aprieta un legajo de
escritos y deja salir una sola hoja con la idea clave resaltada.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
Uso: python herramientas/icono.py salida.png [--icns salida.icns] [--instalador salida_instalador.icns] [--ico salida.ico]
     (PNG de 1024 px; con --icns genera también el icono de macOS; con --instalador, la variante
     del instalador con una flecha de descarga)
"""

import sys

from PIL import Image, ImageDraw, ImageFilter

E = 4                      # se dibuja a 4x y se reduce, para bordes suaves
T = 1024 * E


def s(*v):
    return [int(x * E) for x in v]


def degradado(ancho, alto, arriba, abajo):
    capa = Image.new("RGBA", (ancho, alto))
    d = ImageDraw.Draw(capa)
    for y in range(alto):
        t = y / max(1, alto - 1)
        color = tuple(int(arriba[i] + (abajo[i] - arriba[i]) * t) for i in range(3)) + (255,)
        d.line([(0, y), (ancho, y)], fill=color)
    return capa


def rect_degradado(lienzo, caja, arriba, abajo, radio=0):
    x0, y0, x1, y1 = caja
    capa = degradado(x1 - x0, y1 - y0, arriba, abajo)
    mascara = Image.new("L", capa.size, 0)
    ImageDraw.Draw(mascara).rounded_rectangle([0, 0, capa.size[0] - 1, capa.size[1] - 1], radius=radio, fill=255)
    lienzo.paste(capa, (x0, y0), mascara)


def sombra(lienzo, caja, radio, desplazamiento=(0, 14), difuminado=22, opacidad=110):
    capa = Image.new("RGBA", lienzo.size, (0, 0, 0, 0))
    x0, y0, x1, y1 = caja
    dx, dy = s(*desplazamiento)
    ImageDraw.Draw(capa).rounded_rectangle([x0 + dx, y0 + dy, x1 + dx, y1 + dy], radius=radio,
                                           fill=(0, 0, 0, opacidad))
    lienzo.alpha_composite(capa.filter(ImageFilter.GaussianBlur(difuminado * E)))


lienzo = Image.new("RGBA", (T, T), (0, 0, 0, 0))

# Fondo: azul noche con brillo superior
fondo = degradado(T, T, (32, 58, 102), (12, 22, 44))
brillo = Image.new("L", (T, T), 0)
ImageDraw.Draw(brillo).ellipse(s(150, -250, 874, 520), fill=90)
fondo.paste((70, 110, 170, 255), (0, 0), brillo.filter(ImageFilter.GaussianBlur(120 * E)))
mascara = Image.new("L", (T, T), 0)
ImageDraw.Draw(mascara).rounded_rectangle(s(64, 64, 960, 960), radius=200 * E, fill=255)
lienzo.paste(fondo, (0, 0), mascara)
d = ImageDraw.Draw(lienzo)

LATON_CLARO, LATON_OSCURO = (236, 182, 92), (168, 102, 28)
ACERO_CLARO, ACERO_OSCURO = (214, 222, 232), (128, 140, 158)

# Bancada
sombra(lienzo, s(190, 770, 834, 828), 18 * E)
rect_degradado(lienzo, s(190, 770, 834, 828), LATON_CLARO, LATON_OSCURO, radio=18 * E)

# Columnas y travesaño
for x in (232, 736):
    rect_degradado(lienzo, s(x, 250, x + 56, 780), ACERO_CLARO, ACERO_OSCURO, radio=14 * E)
sombra(lienzo, s(200, 222, 824, 292), 22 * E, difuminado=14, opacidad=90)
rect_degradado(lienzo, s(200, 222, 824, 292), LATON_CLARO, LATON_OSCURO, radio=22 * E)

# Husillo con rosca y manivela
rect_degradado(lienzo, s(490, 140, 534, 470), ACERO_CLARO, ACERO_OSCURO, radio=10 * E)
d = ImageDraw.Draw(lienzo)
for y in range(300, 462, 20):
    d.line(s(492, y, 532, y + 10), fill=(96, 108, 126, 255), width=4 * E)
rect_degradado(lienzo, s(360, 128, 664, 158), ACERO_CLARO, ACERO_OSCURO, radio=15 * E)
for cx in (360, 664):
    d.ellipse(s(cx - 30, 113, cx + 30, 173), fill=(230, 84, 60, 255))
    d.ellipse(s(cx - 16, 122, cx + 4, 140), fill=(255, 170, 150, 255))

# Plato de prensado
sombra(lienzo, s(300, 462, 724, 506), 12 * E, difuminado=10, opacidad=120)
rect_degradado(lienzo, s(300, 462, 724, 506), LATON_CLARO, LATON_OSCURO, radio=12 * E)

# Legajo de escritos apretados (ligeramente abombados)
d = ImageDraw.Draw(lienzo)
for i in range(7):
    y0 = 512 + i * 36
    abombado = 10 if i in (2, 3, 4) else 4
    d.rounded_rectangle(s(318 - abombado, y0, 706 + abombado, y0 + 30), radius=7 * E,
                        fill=(246, 246, 240, 255) if i % 2 == 0 else (226, 230, 236, 255),
                        outline=(150, 160, 176, 255), width=2 * E)
    d.line(s(346, y0 + 15, 600 - (i % 3) * 40, y0 + 15), fill=(170, 180, 196, 255), width=4 * E)

# Hoja que sale: la idea clave
hoja = Image.new("RGBA", (T, T), (0, 0, 0, 0))
dh = ImageDraw.Draw(hoja)
dh.rounded_rectangle(s(548, 600, 858, 900), radius=16 * E, fill=(255, 255, 252, 255))
dh.polygon(s(800, 600, 858, 600, 858, 658), fill=(214, 224, 238, 255))
for i, (ancho, resalte) in enumerate(((200, False), (230, False), (210, True), (170, False))):
    y = 680 + i * 50
    color = (236, 160, 40, 255) if resalte else (150, 164, 184, 255)
    grosor = 22 if resalte else 12
    dh.rounded_rectangle(s(590, y, 590 + ancho, y + grosor), radius=(grosor // 2) * E, fill=color)
hoja = hoja.rotate(-8, resample=Image.BICUBIC, center=(703 * E, 750 * E))
sombra_hoja = Image.new("RGBA", (T, T), (0, 0, 0, 0))
sombra_hoja.paste((0, 0, 0, 120), (0, 0), hoja.split()[3])
sombra_hoja = sombra_hoja.transform(sombra_hoja.size, Image.AFFINE, (1, 0, -8 * E, 0, 1, -16 * E))
lienzo.alpha_composite(sombra_hoja.filter(ImageFilter.GaussianBlur(16 * E)))
lienzo.alpha_composite(hoja)

# Recorte final al cuadrado redondeado y reducción
final = Image.new("RGBA", (T, T), (0, 0, 0, 0))
final.paste(lienzo, (0, 0), mascara)
final = final.resize((1024, 1024), Image.LANCZOS)
argumentos = sys.argv[1:]
final.save(argumentos[0] if argumentos and not argumentos[0].startswith("--") else "icono.png")
if "--icns" in argumentos:
    final.save(argumentos[argumentos.index("--icns") + 1])  # Pillow escribe .icns en cualquier sistema
if "--ico" in argumentos:  # icono de Windows con todos los tamaños habituales
    final.save(argumentos[argumentos.index("--ico") + 1],
               sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
if "--instalador" in argumentos:
    # Variante para "Instalar El Apremiador.app": insignia verde con flecha hacia abajo
    variante = final.copy()
    capa = Image.new("RGBA", (1024 * E, 1024 * E), (0, 0, 0, 0))
    dc = ImageDraw.Draw(capa)
    cx, cy, r = 790 * E, 790 * E, 170 * E
    dc.ellipse([cx - r - 14 * E, cy - r - 14 * E, cx + r + 14 * E, cy + r + 14 * E], fill=(255, 255, 255, 255))
    dc.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(46, 160, 92, 255))
    dc.rectangle([cx - 30 * E, cy - 105 * E, cx + 30 * E, cy + 20 * E], fill=(255, 255, 255, 255))
    dc.polygon([(cx - 95 * E, cy + 5 * E), (cx + 95 * E, cy + 5 * E), (cx, cy + 110 * E)], fill=(255, 255, 255, 255))
    variante.alpha_composite(capa.resize((1024, 1024), Image.LANCZOS))
    variante.save(argumentos[argumentos.index("--instalador") + 1])
