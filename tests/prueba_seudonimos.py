"""Batería de seudonimización (modo nube), 1.4.0.

Comprueba tres cosas: que no se escapan datos personales en los casos habituales de los escritos
de un Ayuntamiento (fugas), que no se tapan palabras que el modelo necesita para entender el
texto (falsos positivos) y que todo se restaura idéntico en local.

Uso: python tests/prueba_seudonimos.py
Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from resumidor.seudonimos import Seudonimizador  # noqa: E402

# (texto, datos que NO deben llegar a la nube)
FUGAS = [
    ("D. Juan Pérez Gómez, con DNI 12345678Z, interpone recurso.", ["Juan Pérez Gómez", "12345678Z"]),
    ("Dña. María del Carmen López de la Fuente formula alegaciones.", ["María del Carmen", "López de la Fuente"]),
    ("El Sr. Rodríguez Martín presentó la solicitud.", ["Rodríguez Martín"]),
    ("La Sra. GARCÍA LÓPEZ impugna la pregunta 12.", ["GARCÍA LÓPEZ"]),
    ("Fdo.: Antonio Jiménez Ruiz", ["Antonio Jiménez Ruiz"]),
    ("Pablo Rubio Garrido, Silvia Vargas Ponce y Andrés Cabrera Luna presentan escrito conjunto.",
     ["Pablo Rubio Garrido", "Silvia Vargas Ponce", "Andrés Cabrera Luna"]),
    ("1. RUBIO GARRIDO, PABLO    ***4567**", ["RUBIO GARRIDO", "PABLO"]),
    ("Lucía Moreno Díaz, mayor de edad, con domicilio en Calle Las Flores 3, 29630 Benalmádena.",
     ["Lucía Moreno Díaz", "Calle Las Flores 3"]),
    ("NIE X1234567L y pasaporte en trámite.", ["X1234567L"]),
    ("Teléfono 612 345 678 y correo lucia.moreno@correo.es.", ["612 345 678", "lucia.moreno@correo.es"]),
    ("Cuenta ES91 2100 0418 4502 0005 1332 para el reintegro.", ["ES91 2100 0418 4502 0005 1332"]),
    ("Número de afiliación a la Seguridad Social 28/12345678/40.", ["28/12345678/40"]),
    ("Nacido el 14/03/1985 en Málaga.", ["14/03/1985"]),
    ("Vehículo con matrícula 1234 BCD.", ["1234 BCD"]),
    ("Accedió desde la IP 192.168.10.25.", ["192.168.10.25"]),
    ("Doña Rocío Fernández Vega, aspirante con DNI 87654321X.", ["Rocío Fernández Vega", "87654321X"]),
    ("Comparece Francisco Javier Ortega Molina en su condición de aspirante.", ["Francisco Javier Ortega Molina"]),
    ("El aspirante Sergio Navarro Castillo solicita revisión.", ["Sergio Navarro Castillo"]),
    ("Interesada: Elena Romero Serrano", ["Elena Romero Serrano"]),
    ("Atentamente,\nMiguel Ángel Torres Delgado", ["Miguel Ángel Torres Delgado"]),
    ("D. José Luis Muñoz Iglesias, vecino de Benalmádena, expone:", ["José Luis Muñoz Iglesias"]),
    ("Dirigido a la atención de D.ª Inmaculada Herrera Campos.", ["Inmaculada Herrera Campos"]),
    ("Con DNI 1234567-L y DNI 23456789 D.", ["1234567-L", "23456789 D"]),
]

# Textos que deben llegar intactos: instituciones, normas, órganos y referencias del examen
INTACTOS = [
    "El Tribunal Calificador del Ayuntamiento de Benalmádena revisará la plantilla.",
    "La Ley 39/2015, de 1 de octubre, del Procedimiento Administrativo Común.",
    "La Constitución Española, en sus artículos 23.2 y 103.3.",
    "Junta de Gobierno Local de la Junta de Andalucía.",
    "como mejor proceda en Derecho, DICE:",
    "La pregunta 23 del primer ejercicio y la respuesta B.",
    "STS 1234/2019, de 15 de marzo, del Tribunal Supremo.",
    "El Juzgado de lo Contencioso-Administrativo n.º 3 de Málaga.",
    "Recurso de alzada ante la Alcaldía-Presidencia.",
    "Bases de la convocatoria publicadas en el BOP de Málaga.",
    "Real Decreto Legislativo 5/2015, Texto Refundido del Estatuto Básico del Empleado Público.",
    "El Secretario General y la Técnico de Recursos Humanos.",
]

fallos: list[str] = []


def comprobar(nombre: str, condicion: bool, detalle: str = "") -> None:
    print(("  OK   " if condicion else "  FALLO ") + nombre + (f"  ({detalle})" if detalle else ""))
    if not condicion:
        fallos.append(nombre)


def main() -> int:
    print("Fugas (datos que no deben salir del equipo)")
    for texto, datos in FUGAS:
        s = Seudonimizador()
        protegido = s.proteger(texto)
        escapados = [d for d in datos if d in protegido]
        comprobar(texto[:70].replace("\n", " "), not escapados and s.restaurar(protegido) == texto,
                  f"escapa: {escapados} -> {protegido!r}" if escapados else "")

    print("Falsos positivos (texto que debe llegar intacto)")
    for texto in INTACTOS:
        s = Seudonimizador()
        protegido = s.proteger(texto)
        comprobar(texto[:70], protegido == texto, protegido)

    print("Coherencia entre documentos y restauración")
    s = Seudonimizador()
    uno = s.proteger("D. Juan Pérez Gómez, con DNI 12345678Z, interpone recurso.")
    dos = s.proteger("Como dice JUAN PÉREZ GÓMEZ, y reitera el Sr. Pérez Gómez, la pregunta es errónea.")
    comprobar("El mismo nombre en mayúsculas recibe el mismo marcador", "[PERSONA_1]" in dos and "JUAN" not in dos, dos)
    comprobar("  y los apellidos sueltos también se protegen", "Pérez Gómez" not in dos, dos)
    respuesta = "Lo plantea [PERSONA_1] (persona_1 en minúsculas, PERSONA 1 sin guion bajo) con [DNI_1]."
    restaurada = s.restaurar(respuesta)
    comprobar("Restaura marcadores aunque el modelo los escriba de otra forma",
              restaurada.count("Juan Pérez Gómez") == 3 and "12345678Z" in restaurada, restaurada)
    s.registrar_archivos(["alegacion_perez_gomez.pdf"])
    comprobar("Protege los nombres de archivo", "alegacion_perez_gomez" not in s.proteger("Ver alegacion_perez_gomez.pdf."))
    comprobar("No toca un marcador desconocido", s.restaurar("[PERSONA_99]") == "[PERSONA_99]")

    total = len(FUGAS) + len(INTACTOS)
    print(f"\n{len(FUGAS)} casos de fuga y {len(INTACTOS)} de falsos positivos ({total})")
    print("OK: seudonimización correcta" if not fallos else f"FALLOS ({len(fallos)}): {', '.join(fallos)}")
    return 1 if fallos else 0


if __name__ == "__main__":
    sys.exit(main())
