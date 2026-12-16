"""Seudonimización básica para el modo nube.

Antes de enviar texto a la nube sustituye por marcadores ([PERSONA_1], [DNI_2]...)
los identificadores directos: DNI, NIE, IBAN, correos, teléfonos, nombres precedidos de
tratamiento (D., Dña., Sr., Sra., D./Dña....) y nombres de archivo. Al recibir la
respuesta, restaura los valores reales en local. La tabla de equivalencias nunca sale
del equipo.

Es una protección básica: un nombre que aparezca sin tratamiento y sin haber aparecido
antes con él no se detecta. Para documentos sensibles, pasar antes el Anonimizador.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import re
import threading

_LETRA = r"[A-HJ-NP-TV-Z]"
_PATRONES = [
    ("NIE", re.compile(r"\b[XYZ][\s.-]?\d{7}[\s.-]?" + _LETRA + r"\b")),
    ("DNI", re.compile(r"\b\d{2}\.?\d{3}\.?\d{3}[\s-]?" + _LETRA + r"\b")),
    ("IBAN", re.compile(r"\bES\d{2}(?:[\s-]?\d{4}){5}\b")),
    ("EMAIL", re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")),
    ("TELEFONO", re.compile(
        r"(?<![\d/.,])(?:\+34[\s.]?)?[6789]\d{2}(?:[\s.]?\d{3}[\s.]?\d{3}|[\s.]?\d{2}[\s.]?\d{2}[\s.]?\d{2})(?![\d/])")),
]
_PALABRA = r"[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?:-[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+)?"
_RE_NOMBRE = re.compile(
    r"(?:\bD\./Dña\.|\bD\./D\.ª|\bD\.ª|\bDª|\bDña\.?|\bDoña|\bDon|\bD\.|\bSra\.|\bSr\.|\bSeñora|\bSeñor)\s+"
    r"(" + _PALABRA + r"(?:\s+(?:de\s+la\s+|de\s+los\s+|del\s+|de\s+|y\s+)?" + _PALABRA + r"){1,3})"
)
# Nombre sin tratamiento seguido de una fórmula típica de comparecencia
_RE_NOMBRE_CONTEXTO = re.compile(
    r"(?<![\w\]])(" + _PALABRA + r"(?:\s+(?:de\s+la\s+|de\s+los\s+|del\s+|de\s+|y\s+)?" + _PALABRA + r"){1,3})"
    r"(?=,?\s+(?:con\s+(?:DNI|D\.N\.I\.|NIE|N\.I\.E\.|NIF)|mayor\s+de\s+edad|provist[oa]|vecin[oa]\s+de|aspirante|"
    r"interpone|formula|presenta|expone|solicita|comparece|en\s+su\s+condición))"
)
_RE_MARCADOR = re.compile(r"\[?\b(PERSONA|DNI|NIE|IBAN|EMAIL|TELEFONO|ARCHIVO)_(\d+)\b\]?")

AVISO_MODELO = (
    "Nota: algunos datos personales del texto se han sustituido por marcadores entre corchetes como [PERSONA_1] o "
    "[DNI_2]. Trátalos como si fueran los datos reales y reprodúcelos exactamente igual cuando necesites mencionarlos."
)


class Seudonimizador:
    def __init__(self) -> None:
        self._a_marcador: dict[str, str] = {}
        self._a_valor: dict[str, str] = {}
        self._contador: dict[str, int] = {}
        self._cerrojo = threading.Lock()

    @property
    def total(self) -> int:
        return len(self._a_valor)

    def _marcador(self, tipo: str, valor: str) -> str:
        clave = re.sub(r"\s+", " ", valor.strip())
        with self._cerrojo:
            if clave in self._a_marcador:
                return self._a_marcador[clave]
            n = self._contador.get(tipo, 0) + 1
            self._contador[tipo] = n
            m = f"[{tipo}_{n}]"
            self._a_marcador[clave] = m
            self._a_valor[m] = clave
            return m

    def registrar_archivos(self, nombres: list[str]) -> None:
        for n in nombres:
            self._marcador("ARCHIVO", n)

    def proteger(self, texto: str) -> str:
        # 1. Nuevos nombres detectados por su tratamiento
        for patron in (_RE_NOMBRE, _RE_NOMBRE_CONTEXTO):
            for m in patron.finditer(texto):
                self._marcador("PERSONA", m.group(1))
        # 2. Identificadores con formato fijo
        for tipo, patron in _PATRONES:
            texto = patron.sub(lambda m, t=tipo: self._marcador(t, m.group(0)), texto)
        # 3. Todos los valores ya conocidos (nombres y archivos), del más largo al más corto
        conocidos = sorted(
            ((v, m) for v, m in self._a_marcador.items() if m.startswith(("[PERSONA_", "[ARCHIVO_"))),
            key=lambda x: -len(x[0]),
        )
        for valor, marcador in conocidos:
            patron = r"(?<!\w)" + r"\s+".join(re.escape(p) for p in valor.split()) + r"(?!\w)"
            texto = re.sub(patron, marcador, texto)
        return texto

    def restaurar(self, texto: str) -> str:
        def sustituir(m: re.Match) -> str:
            return self._a_valor.get(f"[{m.group(1)}_{m.group(2)}]", m.group(0))
        return _RE_MARCADOR.sub(sustituir, texto)
