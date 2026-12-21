"""Seudonimización para el modo nube.

Antes de enviar texto a la nube sustituye por marcadores ([PERSONA_1], [DNI_2]...) los datos
identificativos: nombres y apellidos (con tratamiento, en firmas, en mayúsculas, en listados,
o reconocidos por las listas de nombres y apellidos), DNI y NIE (validando la letra), cuentas
bancarias, correos, teléfonos, domicilios y códigos postales, números de la Seguridad Social,
fechas de nacimiento, matrículas, direcciones IP y nombres de archivo. Las reglas proceden del
Anonimizador del mismo autor (resumidor/detector.py).

Un nombre ya visto se busca después en todos los textos sin distinguir mayúsculas ni tildes,
y también sus apellidos ("María García López" protege luego "García López"). Al recibir la
respuesta se restauran los valores reales en local. La tabla de equivalencias nunca sale del
equipo.

Sigue siendo una protección automática: un nombre poco común sin tratamiento ni contexto puede
escaparse. Para documentos sensibles, pasar antes el Anonimizador o usar el modo local.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import re
import threading

lazy from .detector import Detector
lazy from .nombres import NOMBRES_PILA, PALABRAS_NO_NOMBRE, PARTICULAS, normalizar

# Categoría del detector -> tipo de marcador
_TIPOS = {"nombre": "PERSONA", "dni": "DNI", "banco": "IBAN", "email": "EMAIL", "telefono": "TELEFONO",
          "direccion": "DOMICILIO", "nss": "NSS", "nacimiento": "FECHA_NACIMIENTO", "matricula": "MATRICULA",
          "ip": "IP"}
# Tipos cuyos valores, una vez vistos, se buscan en todos los textos posteriores
_PROPAGABLES = ("PERSONA", "ARCHIVO", "DOMICILIO")

_PALABRA = r"[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+(?:-[A-ZÁÉÍÓÚÑ][a-záéíóúñü]+)?"
# Nombre sin tratamiento seguido de una fórmula típica de comparecencia
_RE_NOMBRE_CONTEXTO = re.compile(
    r"(?<![\w\]])(" + _PALABRA + r"(?:\s+(?:de\s+la\s+|de\s+los\s+|del\s+|de\s+|y\s+)?" + _PALABRA + r"){1,3})"
    r"(?=,?\s+(?:con\s+(?:DNI|D\.N\.I\.|NIE|N\.I\.E\.|NIF)|mayor\s+de\s+edad|provist[oa]|vecin[oa]\s+de|aspirante|"
    r"interpone|formula|presenta|expone|solicita|comparece|en\s+su\s+condición))"
)
_RE_MARCADOR = re.compile(
    r"\[?\b(PERSONA|DNI|NIE|IBAN|EMAIL|TELEFONO|ARCHIVO|DOMICILIO|NSS|FECHA_NACIMIENTO|MATRICULA|IP)[_ ](\d+)\b\]?",
    re.IGNORECASE,
)
_ARTICULOS = {"el", "la", "los", "las", "lo", "un", "una", "este", "esta", "dicho", "dicha", "al", "del"}

AVISO_MODELO = (
    "Nota: algunos datos personales del texto se han sustituido por marcadores entre corchetes como [PERSONA_1] o "
    "[DNI_2]. Trátalos como si fueran los datos reales y reprodúcelos exactamente igual cuando necesites mencionarlos."
)


def _es_nombre_plausible(valor: str) -> bool:
    """Descarta "El Tribunal Calificador", "La Ley Orgánica" y similares en la regla de comparecencia."""
    palabras = [normalizar(p) for p in valor.split()]
    if not palabras or palabras[0] in _ARTICULOS:
        return False
    utiles = [p for p in palabras if p not in PARTICULAS]
    return len(utiles) >= 2 and not any(p in PALABRAS_NO_NOMBRE for p in utiles)


def _separar_personas(texto: str) -> list[tuple[int, int]]:
    """Separa "Pablo Rubio Garrido, Silvia Vargas Ponce y Andrés Cabrera Luna" en tres personas, para que
    el modelo no las confunda con una sola. "RUBIO GARRIDO, PABLO" (formato de listado) es una persona."""
    trozos = [(m.start(), m.end()) for m in re.finditer(r"[^,]+", texto)]
    piezas: list[tuple[int, int]] = []
    for a, b in trozos:
        sub = texto[a:b]
        pos = a
        for parte in re.split(r"(\s+y\s+)", sub):
            if parte.strip() and not re.fullmatch(r"\s+y\s+", parte):
                ini = pos + len(parte) - len(parte.lstrip())
                piezas.append((ini, pos + len(parte.rstrip())))
            pos += len(parte)
    def utiles(p):
        return [w for w in texto[p[0]:p[1]].split() if normalizar(w) not in PARTICULAS]
    if len(piezas) < 2 or any(len(utiles(p)) < 2 for p in piezas):
        return [(0, len(texto))]
    if normalizar(utiles(piezas[0])[0]) not in NOMBRES_PILA:
        return [(0, len(texto))]  # "APELLIDO APELLIDO, NOMBRE NOMBRE": una sola persona
    return piezas


class Seudonimizador:
    def __init__(self) -> None:
        self._a_marcador: dict[str, str] = {}     # valor (espacios normalizados) -> marcador
        self._a_valor: dict[str, str] = {}        # marcador -> valor
        self._por_normal: dict[str, str] = {}     # valor normalizado (minúsculas, sin tildes) -> marcador
        self._contador: dict[str, int] = {}
        self._colas: dict[str, str] = {}          # apellidos de un nombre ya visto (normalizado -> valor)
        self._cerrojo = threading.Lock()
        self._detector = None

    @property
    def total(self) -> int:
        return len(self._a_valor)

    def _marcador(self, tipo: str, valor: str) -> str:
        clave = re.sub(r"\s+", " ", valor.strip())
        normal = normalizar(clave)
        with self._cerrojo:
            if clave in self._a_marcador:
                return self._a_marcador[clave]
            if tipo in _PROPAGABLES and normal in self._por_normal:
                return self._por_normal[normal]  # misma persona escrita en mayúsculas o sin tildes
            n = self._contador.get(tipo, 0) + 1
            self._contador[tipo] = n
            m = f"[{tipo}_{n}]"
            self._a_marcador[clave] = m
            self._a_valor[m] = clave
            if tipo in _PROPAGABLES:
                self._por_normal.setdefault(normal, m)
            return m

    def registrar_archivos(self, nombres: list[str]) -> None:
        for n in nombres:
            self._marcador("ARCHIVO", n)

    def _registrar_apellidos(self, nombre: str) -> None:
        """De "María García López" también se protegen después "García López" (menciones parciales)."""
        palabras = nombre.split()
        nucleo = [p for p in palabras if normalizar(p) not in PARTICULAS]
        if len(nucleo) >= 3:
            for i in range(1, len(palabras) - 1):
                cola = palabras[i:]
                if normalizar(cola[0]) in PARTICULAS:
                    continue
                if len([p for p in cola if normalizar(p) not in PARTICULAS]) >= 2:
                    # El marcador se crea solo si los apellidos aparecen sueltos en algún texto
                    with self._cerrojo:
                        self._colas.setdefault(normalizar(" ".join(cola)), " ".join(cola))
                    break

    def proteger(self, texto: str) -> str:
        if self._detector is None:
            self._detector = Detector()
        tramos: list[tuple[int, int, str]] = []
        # 1. Datos detectados en este texto
        for h in self._detector.analizar_texto(texto):
            tipo = _TIPOS.get(h.categoria)
            if not tipo:
                continue
            if tipo == "DNI" and h.texto.strip()[:1].upper() in "XYZ":
                tipo = "NIE"
            partes = _separar_personas(h.texto) if tipo == "PERSONA" else [(0, len(h.texto))]
            for a, b in partes:
                valor = h.texto[a:b]
                tramos.append((h.inicio + a, h.inicio + b, self._marcador(tipo, valor)))
                if tipo == "PERSONA":
                    self._registrar_apellidos(re.sub(r"\s+", " ", valor.strip()))
        for m in _RE_NOMBRE_CONTEXTO.finditer(texto):
            if _es_nombre_plausible(m.group(1)):
                tramos.append((m.start(1), m.end(1), self._marcador("PERSONA", m.group(1))))
                self._registrar_apellidos(re.sub(r"\s+", " ", m.group(1)))
        # 2. Valores ya conocidos (de este o de textos anteriores), sin distinguir mayúsculas ni tildes
        with self._cerrojo:
            conocidos = [(v, m) for v, m in self._por_normal.items()]
            conocidos += [(v, None) for v, original in self._colas.items() if v not in self._por_normal]
            originales = dict(self._colas)
        conocidos.sort(key=lambda x: -len(x[0]))
        normal = normalizar(texto)
        for valor, marcador in conocidos:
            if len(valor) < 3:
                continue
            patron = r"(?<!\w)" + r"\s+".join(re.escape(p) for p in valor.split()) + r"(?!\w)"
            for m in re.finditer(patron, normal):
                tramos.append((m.start(), m.end(), marcador or self._marcador("PERSONA", originales[valor])))
        if not tramos:
            return texto
        # 3. Sustitución (en orden de aparición): ante solapamientos gana el tramo que empieza antes y, a igualdad, el más largo
        tramos.sort(key=lambda t: (t[0], -(t[1] - t[0])))
        salida: list[str] = []
        pos = 0
        for ini, fin, marcador in tramos:
            if ini < pos:
                continue
            salida.append(texto[pos:ini])
            salida.append(marcador)
            pos = fin
        salida.append(texto[pos:])
        return "".join(salida)

    def restaurar(self, texto: str) -> str:
        def sustituir(m: re.Match) -> str:
            return self._a_valor.get(f"[{m.group(1).upper()}_{m.group(2)}]", m.group(0))
        return _RE_MARCADOR.sub(sustituir, texto)
