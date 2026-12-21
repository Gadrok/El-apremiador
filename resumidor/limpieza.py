"""Limpieza de "morralla" y análisis determinista (sin IA).

Incluye:
* Eliminación de cabeceras y pies repetidos, bloques de firma electrónica (CSV),
  numeración de páginas y párrafos duplicados.
* Recomposición de párrafos partidos por los saltos de línea del PDF.
* Detección de escritos sustancialmente idénticos (plantillas copiadas).
* Detección de citas jurisprudenciales para su verificación.
* Localización del fallo y de los fundamentos de una sentencia.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import re
from dataclasses import dataclass, field

lazy import hashlib
lazy import unicodedata
lazy from collections import Counter

# ---------------------------------------------------------------------------
# Utilidades
# ---------------------------------------------------------------------------

def sin_acentos(texto: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", texto) if unicodedata.category(c) != "Mn")


def _clave_linea(linea: str) -> str:
    """Normaliza una línea para detectar repeticiones (cabeceras, pies)."""
    l = sin_acentos(linea.lower())
    l = re.sub(r"\d+", "#", l)
    return re.sub(r"\s+", " ", l).strip()


_PATRONES_RUIDO = [
    r"c[oó]digo seguro de verificaci[oó]n",
    r"\bcsv\b\s*[:\-]?",
    r"firmad[oa] (electr[oó]nicamente )?por",
    r"documento firmado electr[oó]nicamente",
    r"puede (verificar|comprobar|consultar)(se)? (la )?(autenticidad|integridad|este documento)",
    r"url de (verificaci[oó]n|validaci[oó]n)",
    r"verificable en",
    r"fecha (y hora )?de firma",
    r"sello (electr[oó]nico|de [oó]rgano)",
    r"\bhash\b",
    r"^\s*p[aá]g(ina)?\.?\s*\d+(\s*(de|/)\s*\d+)?\s*$",
    r"^\s*\d+\s*(de|/)\s*\d+\s*$",
    r"^\s*-?\s*\d{1,3}\s*-?\s*$",
    r"^\s*n[uú]m(ero)? de registro",
    r"^\s*registro (general|electr[oó]nico) de entrada",
    r"^\s*id\.? ?documento",
]
_RE_RUIDO = re.compile("|".join(_PATRONES_RUIDO), re.IGNORECASE)


@dataclass
class Limpieza:
    texto: str
    lineas_eliminadas: int = 0
    parrafos_repetidos: int = 0


def limpiar(paginas: list[str]) -> Limpieza:
    """Limpia el texto de un documento dividido en páginas."""
    eliminadas = 0
    # 1. Cabeceras y pies repetidos en al menos la mitad de las páginas
    repetidas: set[str] = set()
    if len(paginas) >= 2:
        conteo: Counter[str] = Counter()
        for p in paginas:
            lineas = [l for l in p.splitlines() if l.strip()]
            candidatas = lineas[:4] + lineas[-4:]
            conteo.update({_clave_linea(l) for l in candidatas})
        umbral = len(paginas) if len(paginas) <= 3 else max(3, len(paginas) // 2)
        repetidas = {k for k, n in conteo.items() if n >= umbral and len(k) > 2}

    lineas_utiles: list[str] = []
    for p in paginas:
        for linea in p.splitlines():
            l = linea.strip()
            if not l:
                lineas_utiles.append("")
                continue
            if _clave_linea(l) in repetidas:
                eliminadas += 1
                continue
            if len(l) < 220 and _RE_RUIDO.search(l):
                eliminadas += 1
                continue
            if re.fullmatch(r"[\W_]{3,}", l):  # líneas de guiones, puntos, etc.
                eliminadas += 1
                continue
            lineas_utiles.append(l)
        lineas_utiles.append("")

    # 2. Recompone párrafos partidos por el maquetado del PDF. Una línea se une a
    # la anterior si esta llega casi al margen (línea "llena") y no termina en
    # punto, o si la nueva empieza en minúscula. Los encabezados cortos se respetan.
    largos = sorted(len(l) for l in lineas_utiles if len(l) > 20)
    tipica = largos[int(len(largos) * 0.75)] if largos else 80
    parrafos: list[str] = []
    actual = ""
    ultima = ""
    for l in lineas_utiles:
        if not l:
            if actual:
                parrafos.append(actual)
                actual = ""
            continue
        llena = len(ultima) >= 0.75 * tipica
        if not actual:
            actual = l
        elif actual.endswith("-") and l[:1].islower():
            actual = actual[:-1] + l
        elif (l[:1].islower() or (llena and not re.search(r"[.:;!?]$", actual))
              or re.search(r"\b(de|del|la|el|los|las|y|e|o|u|a|al|en|por|con|para|que|su|sus)$", actual, re.IGNORECASE)):
            actual += " " + l
        else:
            parrafos.append(actual)
            actual = l
        ultima = l
    if actual:
        parrafos.append(actual)

    # 3. Elimina párrafos repetidos dentro del mismo documento
    vistos: set[str] = set()
    finales: list[str] = []
    repetidos = 0
    for p in parrafos:
        p = re.sub(r"[ \t]+", " ", p).strip()
        clave = hashlib.md5(re.sub(r"\s+", " ", sin_acentos(p.lower())).encode()).hexdigest()
        if len(p) > 60 and clave in vistos:
            repetidos += 1
            continue
        vistos.add(clave)
        finales.append(p)

    return Limpieza(texto="\n\n".join(finales), lineas_eliminadas=eliminadas, parrafos_repetidos=repetidos)


# ---------------------------------------------------------------------------
# Escritos sustancialmente idénticos
# ---------------------------------------------------------------------------

def _tejas(texto: str, n: int = 5) -> set[int]:
    palabras = re.findall(r"[a-zñ]{3,}", sin_acentos(texto.lower()))
    return {hash(" ".join(palabras[i:i + n])) for i in range(max(0, len(palabras) - n + 1))}


_RE_REFERENCIA = re.compile(
    r"\b(preguntas?|art[ií]culos?|arts?\.|bases?|apartados?|ejercicios?|cuesti[oó]n(?:es)?|epígrafes?|temas?)"
    r"\s+(?:n[º°o.]*\s*)?(\d+(?:\.\d+)*(?:\s*(?:,|y|e)\s*\d+(?:\.\d+)*)*)",
    re.IGNORECASE,
)


def _referencias(texto: str) -> set[tuple[str, str]]:
    """Preguntas, artículos, bases y apartados citados con su número ("preguntas 23 y 41")."""
    refs = set()
    for m in _RE_REFERENCIA.finditer(texto):
        clase = sin_acentos(m.group(1).lower())[:4]
        for numero in re.findall(r"\d+(?:\.\d+)*", m.group(2)):
            refs.add((clase, numero))
    return refs


def _tejas_contenido(texto: str, n: int = 3) -> set[int]:
    """3-gramas de las palabras en minúscula: deja fuera nombres propios, correos y números, que son
    justo lo que cambia entre copias de una misma plantilla."""
    texto = re.sub(r"\S+@\S+", " ", texto)
    palabras = [sin_acentos(p.lower()) for p in re.findall(r"\b[a-záéíóúñü]{3,}\b", texto)]
    return {hash(" ".join(palabras[i:i + n])) for i in range(max(0, len(palabras) - n + 1))}


def _contenido_propio(texto: str, tejas_otro: set[int]) -> int:
    """Caracteres de los párrafos de `texto` que no están en el otro escrito (menos de la mitad de sus
    3-gramas de contenido compartidos). La comparecencia, que solo cambia nombre y datos, no cuenta."""
    propio = 0
    for parrafo in texto.split("\n\n"):
        t = _tejas_contenido(parrafo)
        if len(t) >= 4 and len(t & tejas_otro) / len(t) < 0.5:
            propio += len(parrafo)
    return propio


def agrupar_similares(textos: list[str], umbral: float = 0.7, maximo_propio: int = 120) -> list[list[int]]:
    """Agrupa los índices de textos sustancialmente idénticos: Jaccard de 5-gramas de palabras, las
    mismas referencias numeradas (no es el mismo escrito si uno impugna la pregunta 12 y otro la 23) y
    que ninguno de los dos añada más de `maximo_propio` caracteres de párrafos propios."""
    conjuntos = [_tejas(t) for t in textos]
    referencias = [_referencias(t) for t in textos]
    contenidos = [_tejas_contenido(t) for t in textos]
    padre = list(range(len(textos)))

    def raiz(i: int) -> int:
        while padre[i] != i:
            padre[i] = padre[padre[i]]
            i = padre[i]
        return i

    for i in range(len(textos)):
        if len(conjuntos[i]) < 30:
            continue
        for j in range(i + 1, len(textos)):
            a, b = conjuntos[i], conjuntos[j]
            if len(b) < 30:
                continue
            menor, mayor = sorted((len(a), len(b)))
            if menor / mayor < umbral:  # cota superior del índice de Jaccard
                continue
            inter = len(a & b)
            if (inter / (len(a) + len(b) - inter) >= umbral
                    and referencias[i] == referencias[j]
                    and _contenido_propio(textos[i], contenidos[j]) <= maximo_propio
                    and _contenido_propio(textos[j], contenidos[i]) <= maximo_propio):
                padre[raiz(j)] = raiz(i)

    grupos: dict[int, list[int]] = {}
    for i in range(len(textos)):
        grupos.setdefault(raiz(i), []).append(i)
    return list(grupos.values())


# ---------------------------------------------------------------------------
# Citas jurisprudenciales
# ---------------------------------------------------------------------------

_MESES = r"(?:enero|febrero|marzo|abril|mayo|junio|julio|agosto|se[pt]tiembre|octubre|noviembre|diciembre)"
_RE_CITAS = re.compile(
    r"\bECLI:ES:[A-Z]+:\d{4}:\d+[A-Z]?\b"
    r"|\b(?:SS?TS|SS?TC|SS?TSJ|SS?AN|ATS|STJUE|SJCA|SAP)\b(?:\s+(?:de\s+)?[A-ZÁÉÍÓÚ][a-záéíóúñ]+)?"
    r"(?:\s*(?:n[ºo°.]*\s*)?\d{1,5}\s*/\s*\d{2,4}|\s+de\s+\d{1,2}\s+de\s+" + _MESES + r"\s+de\s+\d{4})"
    r"|\b[Ss]entencia\s+(?:del?\s+)?(?:Tribunal\s+(?:Supremo|Constitucional|Superior\s+de\s+Justicia(?:\s+de\s+[A-ZÁÉÍÓÚ][\wáéíóúñ]+)?)"
    r"|Audiencia\s+Nacional)[^.;\n]{0,40}?\bde\s+\d{1,2}\s+de\s+" + _MESES + r"\s+de\s+\d{4}"
    r"|\b(?:recurso|rec\.)\s+(?:de\s+casaci[oó]n\s+)?(?:n[ºo°.]*\s*)?\d{1,6}\s*/\s*\d{4}",
    re.IGNORECASE,
)


_TRIBUNALES = (
    ("Tribunal Constitucional", "STC"),
    ("Tribunal Supremo", "STS"),
    ("Tribunal Superior de Justicia", "STSJ"),
    ("Audiencia Nacional", "SAN"),
    ("Tribunal de Justicia de la Unión Europea", "STJUE"),
)
_FECHA = r"\d{1,2}\s+de\s+" + _MESES + r"(?:\s+de\s+\d{4})?"
_RE_SENTENCIAS = re.compile(r"\b[Ss]entencias?\b|\bSS?T(?:S|C|SJ)\b")
_RE_TRIBUNAL_INICIO = re.compile(
    r"\s*(?:de\s+la\s+Sala\s+[^,;()]{0,60}?\s+)?(?:del?\s+|de\s+la\s+)?(" + "|".join(t for t, _ in _TRIBUNALES) + r")",
    re.IGNORECASE,
)
_RE_SEPARADOR = re.compile(r"[\s,;:]*(?:\b(?:y|e)\s+)?(?:\bde\s+fecha\s+|\bde\s+)?")
_RE_ELEMENTO = re.compile(
    r"(?:n[ºo°.]*\s*)?(?P<num>\d{1,5}/\d{4})(?:,?\s*de\s+(?P<f1>" + _FECHA + r"))?"
    r"|(?P<f2>\d{1,2}\s+de\s+" + _MESES + r"\s+de\s+\d{4})"
    r"(?:\s*[,(]\s*(?:rec\.|recurso|RC|rec)\s*(?:de\s+casaci[oó]n\s+)?(?:n[ºo°.]*\s*)?(?P<rec>\d{1,6}/\d{4})\)?)?",
    re.IGNORECASE,
)


def _sigla_tribunal(nombre: str) -> str:
    for completo, sigla in _TRIBUNALES:
        if nombre.lower().startswith(completo.lower()):
            return sigla
    return "S"


def _citas_en_listas(texto: str) -> list[str]:
    """Citas del tipo "Sentencias 193/1987, de 9 de diciembre; 67/1989..." o
    "Sentencias del Tribunal Supremo de 14 de mayo de 2012, rec. 2149/2011; de 25 de...".
    El tribunal se toma de la propia cita o, si no consta, del último mencionado antes."""
    citas: list[str] = []
    for m in _RE_SENTENCIAS.finditer(texto):
        resto_pos = m.end()
        sigla = ""
        abreviatura = m.group(0).upper().lstrip("S") if m.group(0)[0] == "S" and m.group(0).isupper() else ""
        if abreviatura:
            sigla = "S" + abreviatura
        cab = _RE_TRIBUNAL_INICIO.match(texto, resto_pos)
        if cab:
            sigla = _sigla_tribunal(cab.group(1))
            resto_pos = cab.end()
        if not sigla:
            previo = texto[max(0, m.start() - 400):m.start()].lower()
            posiciones = [(previo.rfind(t.lower()), s) for t, s in _TRIBUNALES]
            pos, s_prev = max(posiciones)
            if pos < 0:
                continue
            sigla = s_prev
        pos = resto_pos
        for _ in range(40):
            sep = _RE_SEPARADOR.match(texto, pos)
            inicio = sep.end() if sep else pos
            el = _RE_ELEMENTO.match(texto, inicio)
            if not el or el.end() == inicio:
                break
            if el.group("num"):
                cita = f"{sigla} {el.group('num')}"
                if el.group("f1"):
                    cita += f", de {el.group('f1')}"
            else:
                cita = f"{sigla} de {el.group('f2')}"
                if el.group("rec"):
                    cita += f" (rec. {el.group('rec')})"
            citas.append(re.sub(r"\s+", " ", cita))
            pos = el.end()
    return citas


def detectar_citas(texto: str) -> list[str]:
    texto = re.sub(r"\s+", " ", texto)
    citas = _citas_en_listas(texto)
    cubiertas = " ".join(citas)
    for m in _RE_CITAS.finditer(texto):
        c = re.sub(r"\s+", " ", m.group(0)).strip(" ,.;")
        numeros = re.findall(r"\d{1,6}/\d{4}", c)
        if numeros and all(n in cubiertas for n in numeros):
            continue  # ya recogida dentro de una lista
        if re.match(r"(?i)sentencia", c) and any(f in cubiertas for f in re.findall(_FECHA, c)):
            continue
        citas.append(c)
    vistas, unicas = set(), []
    for c in citas:
        if c not in vistas:
            vistas.add(c)
            unicas.append(c)
    return unicas


# ---------------------------------------------------------------------------
# Sentencias
# ---------------------------------------------------------------------------

def _espaciado(palabra: str) -> str:
    return r"\s*".join(re.escape(c) for c in palabra)


_RE_FALLO = re.compile(
    r"^\s*(?:" + "|".join(_espaciado(p) for p in (
        "FALLO", "FALLAMOS", "PARTE DISPOSITIVA", "DECIDIMOS", "DISPONGO", "ACORDAMOS", "DECISIÓN", "DECISION",
    )) + r")(?![A-Za-zÁÉÍÓÚáéíóúÑñ])\s*[:.]?",
    re.MULTILINE,
)
_RE_FUNDAMENTOS = re.compile(
    r"^\s*(?:" + _espaciado("FUNDAMENTOS") + r"\s*(?:DE\s*DERECHO|JUR[ÍI]DICOS)|" + _espaciado("RAZONAMIENTOS JURÍDICOS") + r")",
    re.MULTILINE | re.IGNORECASE,
)
_RE_ANTECEDENTES = re.compile(
    r"^\s*(?:" + _espaciado("ANTECEDENTES") + r"\s*(?:DE\s*HECHO)?|" + _espaciado("HECHOS PROBADOS") + r")",
    re.MULTILINE | re.IGNORECASE,
)
_RE_FIN_FALLO = re.compile(
    r"^\s*(?:Notif[íi]quese|As[íi] por esta|PUBLICACI[ÓO]N|Publicaci[óo]n\.|Llévese|L[ée]ase|DILIGENCIA|E/)",
    re.MULTILINE,
)


@dataclass
class DatosSentencia:
    organo: str = ""
    numero: str = ""
    fecha: str = ""
    procedimiento: str = ""
    antecedentes: str = ""
    fundamentos: str = ""
    fallo: str = ""
    sentido: str = ""
    costas: str = ""
    recursos: str = ""
    avisos: list[str] = field(default_factory=list)


def analizar_sentencia(texto: str) -> DatosSentencia:
    d = DatosSentencia()
    cabecera = texto[:3000]

    for linea in [l.strip() for l in cabecera.splitlines() if l.strip()][:40]:
        if re.search(r"\b(JUZGADO|TRIBUNAL|AUDIENCIA|SALA DE LO)\b", linea) and len(linea) < 200:
            d.organo = linea
            break
    m = re.search(r"SENTENCIA\s*(?:N[ºo°.]*|N[ÚU]M(?:ERO)?\.?)\s*:?\s*(\d{1,5}\s*/\s*\d{2,4})", cabecera, re.IGNORECASE)
    if m:
        d.numero = re.sub(r"\s+", "", m.group(1))
    m = re.search(r"\b(\d{1,2}\s+de\s+" + _MESES + r"\s+de\s+\d{4})", texto[:6000], re.IGNORECASE)
    if m:
        d.fecha = m.group(1)
    m = re.search(
        r"(Procedimiento\s+(?:abreviado|ordinario)|Recurso\s+(?:de\s+apelaci[oó]n|de\s+casaci[oó]n|contencioso[- ]administrativo)"
        r"|Derechos\s+fundamentales|Despidos?|Procedimiento\s+ordinario)[^\n]{0,60}",
        cabecera, re.IGNORECASE,
    )
    if m:
        d.procedimiento = re.sub(r"\s+", " ", m.group(0)).strip()

    # Fallo: última cabecera reconocible
    inicios = list(_RE_FALLO.finditer(texto))
    if inicios:
        ini = inicios[-1].start()
    else:
        m = re.search(r"en nombre del rey|por la autoridad que (le|nos) confiere", texto, re.IGNORECASE)
        ini = m.start() if m else -1
        d.avisos.append("No se ha encontrado un encabezado de fallo claro: localización aproximada.")
    if ini >= 0:
        resto = texto[ini:]
        fin = _RE_FIN_FALLO.search(resto, 10)
        d.fallo = resto[: fin.start() if fin and fin.start() > 50 else 6000].strip()[:6000]
        # Recursos: pueden figurar dentro o después del fallo
        m = re.search(r"[^.\n]*(?:[Cc]ontra\s+(?:esta|la\s+presente)\s+(?:sentencia|resoluci[oó]n)|[Ee]sta\s+sentencia\s+es\s+firme|es\s+firme\s+y\s+contra)[^.]*\.(?:[^.]*\.){0,2}", resto[:8000])
        if m:
            d.recursos = re.sub(r"\s+", " ", m.group(0)).strip()
            d.recursos = re.split(r"\s(?:Notif[íi]quese|As[íi] por esta|Publicaci[óo]n)", d.recursos)[0].strip()
        pre_fallo = texto[:ini]
    else:
        d.avisos.append("No se ha localizado el fallo.")
        pre_fallo = texto

    mf = list(_RE_FUNDAMENTOS.finditer(pre_fallo))
    ma = list(_RE_ANTECEDENTES.finditer(pre_fallo))
    if mf:
        d.fundamentos = pre_fallo[mf[0].start():].strip()
        if ma and ma[0].start() < mf[0].start():
            d.antecedentes = pre_fallo[ma[0].start():mf[0].start()].strip()
        else:
            d.antecedentes = pre_fallo[: mf[0].start()].strip()
    else:
        d.fundamentos = pre_fallo.strip()
        d.avisos.append("No se han localizado los fundamentos de derecho por su encabezado.")

    d.sentido = sentido_fallo(d.fallo)
    d.costas = costas_fallo(d.fallo)
    return d


def sentido_fallo(fallo: str) -> str:
    """Clasificación orientativa del sentido del fallo."""
    f = sin_acentos(fallo.lower())
    # Se ignoran las menciones a causas de inadmisibilidad desestimadas
    f = re.sub(r"desestim\w*\s+(la|las)\s+causas?\s+de\s+inadmisi\w*", "", f)
    if re.search(r"estim\w*\s+(en\s+)?parte|estim\w*\s+parcial|parcialmente\s+estim|estimacion\s+parcial", f):
        return "Estimación parcial"
    if re.search(r"\binadmit\w*|\binadmisib\w*\s+(el|del|al)\s+recurso|declar\w*\s+(la\s+)?inadmisibilidad", f):
        return "Inadmisión"
    if re.search(r"\bdesestim\w*|\bno\s+ha\s+lugar\b", f):
        return "Desestimación"
    if re.search(r"\bestim\w*|\bha\s+lugar\b|\banul\w*|\bcondena\w*", f):
        return "Estimación"
    if re.search(r"\babsuel\w*|\babsolv\w*", f):
        return "Absolución"
    return "No determinado"


def costas_fallo(fallo: str) -> str:
    f = sin_acentos(fallo.lower())
    if re.search(r"sin\s+(hacer\s+)?(expresa\s+)?(imposicion|condena|pronunciamiento|especial\s+(pronunciamiento|imposicion))\s+(en|de|sobre|respecto\s+a)\s+(las\s+)?costas"
                 r"|no\s+(se\s+)?(hace|procede|ha\s+lugar\s+a)\s+(la\s+)?(expresa\s+)?(imposicion|condena)\s+(en|de)\s+(las\s+)?costas"
                 r"|cada\s+parte\s+(abonara|pagara|satisfara)", f):
        return "Sin imposición de costas"
    m = re.search(r"(?:con\s+(?:expresa\s+)?imposicion\s+de\s+(?:las\s+)?costas|imponiendo\s+las\s+costas|condena\w*\s+en\s+costas"
                  r"|se\s+imponen\s+las\s+costas|costas\s+(?:procesales\s+)?(?:a|se\s+imponen\s+a))([^.;\n]{0,90})", f)
    if m:
        destino = fallo[m.start(1):m.end(1)] if len(f) == len(fallo) else m.group(1)
        destino = re.sub(r"\s+", " ", destino).strip(" ,")
        return "Con imposición de costas" + (f" ({destino})" if destino else "")
    return "No consta en el fallo"


# ---------------------------------------------------------------------------
# Fecha de registro de un escrito (control de plazo)
# ---------------------------------------------------------------------------

_NUM_MES = {m: i for i, m in enumerate(("enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
                                        "septiembre", "octubre", "noviembre", "diciembre"), 1)}
_NUM_MES["setiembre"] = 9
_RE_FECHA_NUM = re.compile(r"\b(\d{1,2})[/.-](\d{1,2})[/.-](\d{4}|\d{2})\b")
_RE_FECHA_TXT = re.compile(r"\b(\d{1,2})\s+de\s+" + "(" + _MESES + r")\s+de(?:l)?\s+(\d{4})\b", re.IGNORECASE)
_RE_LINEA_REGISTRO = re.compile(
    r"registr|n[ºo°.]\s*(?:de\s+)?entrada|fecha\s+(?:y\s+hora\s+)?de\s+(?:presentaci|entrada)|presentad[oa]\s+(?:el|en\s+fecha)|"
    r"justificante\s+de\s+presentaci|recibo\s+de\s+presentaci", re.IGNORECASE)
_RE_LINEA_FIRMA = re.compile(r"firmad[oa]|fecha\s+(?:y\s+hora\s+)?de\s+firma|firma\s+electr", re.IGNORECASE)
_RE_FECHA_ESCRITO = re.compile(r"\ben\s+[A-ZÁÉÍÓÚÑ][\wáéíóúñü ]{1,40},?\s+a\s+(\d{1,2}\s+de\s+" + _MESES + r"\s+de(?:l)?\s+\d{4})",
                               re.IGNORECASE)


def _a_fecha(texto: str):
    import datetime
    m = _RE_FECHA_NUM.search(texto)
    try:
        if m:
            dia, mes, anio = int(m.group(1)), int(m.group(2)), int(m.group(3))
            anio += 2000 if anio < 100 else 0
            return datetime.date(anio, mes, dia)
        m = _RE_FECHA_TXT.search(texto)
        if m:
            return datetime.date(int(m.group(3)), _NUM_MES[sin_acentos(m.group(2).lower())], int(m.group(1)))
    except (ValueError, KeyError):
        return None
    return None


def fecha_registro(texto_bruto: str):
    """Busca la fecha de registro de entrada en el texto sin limpiar (los sellos y pies de registro se
    descartan al limpiar). Devuelve (fecha o None, origen): origen "registro" si procede del sello o
    justificante de registro, "escrito" si solo consta la fecha que pone el propio escrito ("En
    Benalmádena, a 10 de noviembre de 2026"), que no sirve para el plazo pero orienta."""
    lineas = texto_bruto.splitlines()
    for i, linea in enumerate(lineas):
        if _RE_LINEA_REGISTRO.search(linea) and not _RE_LINEA_FIRMA.search(linea):
            for candidata in (linea, lineas[i + 1] if i + 1 < len(lineas) else ""):
                fecha = _a_fecha(candidata)
                if fecha is not None:
                    return fecha, "registro"
    m = None
    for m in _RE_FECHA_ESCRITO.finditer(texto_bruto):
        pass
    if m is not None:
        fecha = _a_fecha(m.group(1))
        if fecha is not None:
            return fecha, "escrito"
    return None, ""


def leer_fecha_usuario(texto: str):
    """Fecha escrita por el usuario (dd/mm/aaaa, dd-mm-aaaa o "15 de noviembre de 2026")."""
    texto = (texto or "").strip()
    return _a_fecha(texto) if texto else None
