"""Detección de datos personales en texto (documentos administrativos españoles).

Procede del Anonimizador del mismo autor (reglas y listas de nombres, sin el modelo
estadístico spaCy para no hacer la app más pesada). Lo usa la seudonimización del modo
nube: todo el procesado es local y devuelve intervalos de caracteres.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import re
from dataclasses import dataclass
from typing import Iterable, List, Optional, Sequence, Set, Tuple

from .nombres import (APELLIDOS, NOMBRES_PILA, PALABRAS_NO_NOMBRE, PARTICULAS,
                      PREFIJOS_NO_PERSONA, TOPONIMOS, normalizar)

# Prioridad al resolver solapamientos (mayor gana).
# Categorías activas por defecto (todas salvo "fecha": las fechas importan para el análisis)
CATEGORIAS = ("nombre", "dni", "telefono", "email", "direccion", "banco", "nss", "nacimiento", "matricula", "ip",
              "personalizado")

_PRIORIDAD = {"personalizado": 9, "banco": 8, "nss": 7, "dni": 7, "email": 7, "telefono": 6,
              "nacimiento": 6, "ip": 5, "matricula": 5, "direccion": 4, "nombre": 3, "fecha": 2}


@dataclass
class Hallazgo:
    inicio: int
    fin: int
    categoria: str
    texto: str

    @property
    def clave(self) -> Tuple[str, str]:
        return (self.categoria, " ".join(normalizar(self.texto).split()))


# ---------------------------------------------------------------- utilidades

L = "A-Za-zÀ-ÖØ-öø-ÿ"
MAY = "A-ZÀ-ÖØ-Þ"
_TOKEN = re.compile(rf"(?:M\.?ª|M\.ª|[{L}]+(?:['’\-][{L}]+)*)")
_DIGITOS = re.compile(r"\d")


def _solo_digitos(s: str) -> str:
    return "".join(_DIGITOS.findall(s))


def _validar_dni(numero: str, letra: str) -> bool:
    try:
        return "TRWAGMYFPDXBNJZSQVHLCKE"[int(numero) % 23] == letra.upper()
    except ValueError:
        return False


def _validar_iban(iban: str) -> bool:
    iban = re.sub(r"[\s\-]", "", iban).upper()
    if len(iban) < 15 or len(iban) > 34 or not re.fullmatch(r"[A-Z]{2}\d{2}[A-Z0-9]+", iban):
        return False
    reordenado = iban[4:] + iban[:4]
    numerico = "".join(str(int(c, 36)) for c in reordenado)
    return int(numerico) % 97 == 1


def _luhn(numero: str) -> bool:
    d = [int(c) for c in numero][::-1]
    total = 0
    for i, x in enumerate(d):
        if i % 2:
            x *= 2
            if x > 9:
                x -= 9
        total += x
    return total % 10 == 0


def _validar_ccc(d: str) -> bool:
    if len(d) != 20:
        return False
    pesos = [1, 2, 4, 8, 5, 10, 9, 7, 3, 6]

    def dc(cifras):
        r = 11 - sum(int(c) * p for c, p in zip(cifras, pesos)) % 11
        return {10: 1, 11: 0}.get(r, r)
    return dc("00" + d[:8]) == int(d[8]) and dc(d[10:]) == int(d[9])


def _validar_nss(d: str) -> bool:
    if len(d) not in (11, 12):
        return False
    prov, num, ctrl = d[:2], d[2:-2], d[-2:]
    candidatos = {int(prov + num) % 97}
    try:
        candidatos.add((int(prov) * 10 ** len(num.lstrip("0") or "0") + int(num)) % 97)
        if int(num) < 10_000_000:
            candidatos.add((int(prov) * 10_000_000 + int(num)) % 97)
    except ValueError:
        return False
    return int(ctrl) in candidatos


# ---------------------------------------------------------------- expresiones

_FECHA = (r"(?:\d{1,2}\s*[/\-.]\s*\d{1,2}\s*[/\-.]\s*(?:19|20)?\d{2}"
          r"|\d{1,2}\s+de\s+(?i:enero|febrero|marzo|abril|mayo|junio|julio|agosto|sept?iembre|octubre|noviembre|diciembre)"
          r"\s+(?:de\s+|del\s+)?\d{4})")

RE_DNI = re.compile(r"(?<![\w*])(\d{1,2}[.\s]?\d{3}[.\s]?\d{3})\s?-?\s?([A-Za-z])(?![\w])")
RE_NIE = re.compile(r"(?<![\w])([XYZxyz])\s?-?\s?(\d{7})\s?-?\s?([A-Za-z])(?![\w])")
RE_DNI_ENMASCARADO = re.compile(r"(?:\*{3}\d{4}\*{2}|\*{4}\d{4}[A-Z]?|\d{4}\*{4}[A-Z]?|\*{2,}\d{3,5}\*{1,4}[A-Z]?)")
RE_DNI_ETIQUETA = re.compile(
    r"(?i:\b(?:D\.?\s?N\.?\s?I\.?|N\.?\s?I\.?\s?F\.?|N\.?\s?I\.?\s?E\.?|documento\s+(?:nacional\s+)?de\s+identidad|"
    r"pasaporte|n[º°]\s*de\s*identificaci[oó]n|tarjeta\s+de\s+residencia)"
    r"(?:\s*(?:n[º°o]\.?|n[uú]m(?:ero)?\.?))?\s*[:.\-]?\s*)"
    r"([XYZxyz]?\s?\d[\d.\s\-]{5,11}\d\s?-?\s?[A-Za-z]?|[A-Z]{1,3}\d{5,8}[A-Z]?)(?![\w])")
RE_EMAIL = re.compile(r"(?<![\w.])[\w.+\-]+\s?@\s?[\w\-]+(?:\.[\w\-]+)*\.[A-Za-z]{2,}(?![\w])")
RE_IBAN = re.compile(r"(?<![\w])[A-Z]{2}\s?\d{2}(?:[\s\-]?[A-Z0-9]{4}){3,7}(?:[\s\-]?[A-Z0-9]{1,4})?(?![A-Z0-9])")
RE_IBAN_ES_OCR = re.compile(r"(?<![A-Za-z])E\s?S\s?-?\s?\d{2}(?:[\s\-.]{0,2}\d){18,22}(?!\d)")
RE_CCC = re.compile(r"(?<![\w])\d{4}[\s\-]?\d{4}[\s\-]?\d{2}[\s\-]?\d{10}(?![\w])")
RE_TARJETA = re.compile(r"(?<![\w])(?:\d{4}[\s\-]?){3}\d{4}(?![\w])|(?<![\w])\d{4}[\s\-]?\d{6}[\s\-]?\d{5}(?![\w])")
RE_CUENTA_ETIQUETA = re.compile(
    r"(?i:\b(?:IBAN|c[oó]digo\s+de\s+cuenta|n[º°]\s*de\s*cuenta|cuenta\s+(?:bancaria|corriente)?|c/c|cta\.?)\s*[:.\-]?\s*)"
    r"((?:[A-Z]{2}\s?\d{2}[\s\-]?)?(?:[\dA-Z]{4}[\s\-]?){4,6}[\dA-Z]{0,4})")
RE_NSS = re.compile(r"(?<![\w/])\d{2}\s?[/\-]?\s?\d{7,8}\s?[/\-]?\s?\d{2}(?![\w/])")
RE_NSS_ETIQUETA = re.compile(
    r"(?i:\b(?:n[º°]?\s*(?:de\s+)?(?:la\s+)?seguridad\s+social|n\.?\s?u\.?\s?s\.?\s?s\.?|n\.?\s?a\.?\s?f\.?|"
    r"afiliaci[oó]n(?:\s+a\s+la\s+seguridad\s+social)?|nss)\s*[:.\-]?\s*)"
    r"(\d{2}\s?[/\-]?\s?\d{7,8}\s?[/\-]?\s?\d{2})")
RE_TELEFONO = re.compile(
    r"(?<![\w+/.,])((?:\+|00)\s?\d{2,3}[\s.\-]?)?(?:\(?\d{2,4}\)?[\s.\-]?){1,4}\d{2,4}(?![\w/]|[.,]\d)")
RE_TELEFONO_ETIQUETA = re.compile(
    r"(?i:\b(?:tel[eé]fono|tel[eé]f\.?|tlf\.?|tfno\.?|tf\.?|tel\.?|m[oó]vil|fax|whatsapp)(?:\s*(?:de\s+)?contacto)?"
    r"(?:\s*(?:n[º°o]\.?|fijo|m[oó]vil))?\s*[:.\-]?\s*)((?:\+|00)?[\d\s.\-()]{9,18}\d)")
RE_IP = re.compile(r"(?<![\w.])(?:(?:25[0-5]|2[0-4]\d|1?\d?\d)\.){3}(?:25[0-5]|2[0-4]\d|1?\d?\d)(?!\w|\.\d)")
RE_MATRICULA = re.compile(r"(?<![\w])\d{4}[\s\-]?[BCDFGHJKLMNPRSTVWXYZ]{3}(?![\w])")
RE_MATRICULA_ANTIGUA = re.compile(
    r"(?<![\w])(?:A|AB|AL|AV|B|BA|BI|BU|C|CA|CC|CE|CO|CR|CS|CU|GC|GI|GR|GU|H|HU|IB|J|L|LE|LO|LU|M|MA|ML|MU|NA|O|OR|"
    r"P|PM|PO|S|SA|SE|SG|SO|SS|T|TE|TF|TO|V|VA|VI|Z|ZA)-\d{4}-[A-Z]{1,2}(?![\w])")
RE_NACIMIENTO = re.compile(
    r"(?i:(?:fecha\s+(?:de\s+)?nacimiento|f\.?\s?(?:de\s+)?nac(?:imiento)?\.?|nacid[oa]\s+(?:el(?:\s+d[ií]a)?|en\s+\S+\s+el)|"
    r"naci[oó]\s+el|nacimiento)\s*[:.\-]?\s*)(" + _FECHA + ")")
RE_FECHA = re.compile(r"(?<![\w/])" + _FECHA + r"(?![\w/])")

_TIPOS_VIA_CLAROS = (r"C/|C\s?/|Calle|Avda\.?|Avd\.?|Av\.|Avenida|Urbanizaci[oó]n|Urb\.|Ctra\.?|Carretera|"
                     r"Pasaje|Psje\.?|Traves[ií]a|Glorieta|Callej[oó]n|Barriada|Bda\.|Pol[ií]gono|Diseminado|Pza\.")
_TIPOS_VIA_DUDOSOS = r"Plaza|Paseo|P[º°]\.?|Camino|Ronda|Edificio|Edif\.|Residencial|Cortijo|Conjunto|Partida|Lugar"
_PAL_VIA = rf"(?:[{MAY}0-9][{L}0-9ºª'’.\-]*)"
_CONECTOR_VIA = r"(?:de|del|la|las|los|el|y|DE|DEL|LA|LAS|LOS|EL|Y)"
_DETALLE = (r"(?i:portal|port\.|bloque|blq\.?|bl\.|escalera|esc\.|piso|planta|pl\.|puerta|pta\.|bajo|bj\.|[aá]tico|"
            r"letra|local|casa|parcela|edif\.?|edificio|apartamento|apto\.?|n[º°]|nº)")
RE_VIA = re.compile(
    r"(?<![\w])(?P<tipo>(?i:" + _TIPOS_VIA_CLAROS + r")|(?i:" + _TIPOS_VIA_DUDOSOS + r"))\s*"
    rf"(?P<nombre>{_PAL_VIA}(?:[ \t]+(?:{_CONECTOR_VIA}[ \t]+)*{_PAL_VIA}){{0,6}})"
    r"(?P<numero>[ \t]*,?[ \t]*(?:(?i:n[º°o*?]\.?|n[uú]m(?:ero)?\.?|s/n)[ \t]*)?(?:\d{1,4}[ \t]?[A-Za-z]?\b)?)"
    rf"(?P<detalle>(?:[ \t]*[,\-]?[ \t]*{_DETALLE}[ \t]*[0-9A-Za-zºª]{{0,4}}\.?|[ \t]*,?[ \t]*\d{{1,2}}[ \t]?[º°ªoa]\.?(?:[ \t]?[A-Z]\b)?|[ \t]*,[ \t]*\d{{1,3}}[ \t]?[A-Z]\b){{0,5}})"
    r"(?P<cp>[ \t]*[,.\-]?[ \t]*(?:(?i:C\.?[ \t]?P\.?|c[oó]digo[ \t]+postal):?[ \t]*)?(?:0[1-9]|[1-4]\d|5[0-2])\d{3}\b"
    rf"(?:[ \t]*[,\-]?[ \t]*\n?[ \t]*[{MAY}][{L}\-]+(?:[ \t]+(?:{_CONECTOR_VIA}[ \t]+)?[{MAY}][{L}\-]+){{0,3}})?"
    rf"(?:[ \t]*\([ \t]*[{MAY}][{L}]+[ \t]*\))?)?")
RE_CP = re.compile(
    r"(?<![\w])(?:(?i:C\.?\s?P\.?|c[oó]digo\s+postal)\s*[:.]?\s*)((?:0[1-9]|[1-4]\d|5[0-2])\d{3})(?![\w])")
RE_CP_LOCALIDAD = re.compile(
    rf"(?<![\w.,/])((?:0[1-9]|[1-4]\d|5[0-2])\d{{3}})[ \t]*[,\-]?[ \t]*([{MAY}][{L}\-]+(?:[ \t]+(?:{_CONECTOR_VIA}[ \t]+)?[{MAY}][{L}\-]+){{0,3}})")
RE_DOMICILIO_ETIQUETA = re.compile(
    r"(?i:\b(?:domicilio(?:\s+(?:a\s+efectos\s+de\s+notificaci[oó]n(?:es)?|fiscal|social|habitual))?|"
    r"direcci[oó]n(?:\s+postal)?|domiciliad[oa]\s+en|con\s+domicilio\s+en|residente\s+en|vecin[oa]\s+de|"
    r"localidad|municipio|poblaci[oó]n|provincia)\s*(?:en\s+)?[:]\s*|"
    r"\b(?:domiciliad[oa]|con\s+domicilio|residente|vecin[oa])\s+(?:a\s+efectos\s+de\s+notificaci[oó]n(?:es)?\s+)?(?:en|de)\s+)"
    r"([^\n;]{3,110})")
_CORTE_DOMICILIO = re.compile(
    r"(?i)(?:,\s*(?:con|y|provist|titular|tel|correo|email|e-mail|d\.?n\.?i|dni|nif|nie|que|a\s+efectos|en\s+calidad|"
    r"mayor\s+de\s+edad|de\s+profesi[oó]n)\b|\s+(?:con\s+(?:dni|d\.n\.i|nif|nie|tel)|y\s+(?:tel|correo|dni)|"
    r"comparece|expone|solicita|manifiesta|presenta)\b|\.\s+[A-ZÁÉÍÓÚ][a-záéíóú])")

_DISPARADOR_NOMBRE = re.compile(
    r"(?:(?<![\w.])(?:D\.?/D(?:ª|\.ª|ña\.?)|D(?:ª|\.ª|ña\.?)|D\.|Dn\.|Sr\.?/a\.?|Sr\(a\)\.?|Sra?\.|Srta\.|Excm[oa]\.\s*Sr[a]?\.|Ilm[oa]\.\s*Sr[a]?\.)"
    r"|(?<![\w])(?i:don|doña|señor(?:a)?|fdo\.?\s*:?|firmado\s*:?|firma\s*:|"
    r"nombre\s+y\s+apellidos\s*:?|apellidos\s+y\s+nombre\s*:?|nombre\s*:|apellidos\s*:|primer\s+apellido\s*:?|"
    r"segundo\s+apellido\s*:?|interesad[oa]\s*:|solicitante\s*:|representante\s*:|titular\s*:|"
    r"trabajador(?:/a|a)?\s*:|emplead[oa](?:/a)?\s*:|aspirante\s*:|alumn[oa](?:/a)?\s*:|paciente\s*:|"
    r"denunciante\s*:|denunciad[oa]\s*:|contribuyente\s*:|reclamante\s*:|recurrente\s*:|beneficiari[oa]\s*:|"
    r"funcionari[oa](?:/a)?\s*:|persona\s+de\s+contacto\s*:|a\s+la\s+atenci[oó]n\s+de\s*:?|att?\.?\s*:))[ \t]*")


# ---------------------------------------------------------------- detector

class Detector:
    def __init__(self, categorias: Optional[Iterable[str]] = None,
                 ocultar: Sequence[str] = (), conservar: Sequence[str] = (),
                 ) -> None:
        self.categorias: Set[str] = set(categorias) if categorias is not None else set(CATEGORIAS)
        self.ocultar = [t.strip() for t in ocultar if t and t.strip()]
        self.conservar = [t.strip() for t in conservar if t and t.strip()]

    # -- interfaz pública ------------------------------------------------
    def analizar(self, textos: Sequence[str]) -> List[List[Hallazgo]]:
        """Analiza varias páginas de un mismo documento.

        Los nombres hallados en cualquier página se buscan después en todas
        (propagación), de modo que una mención aislada también se oculte."""
        resultados = [self._detectar_pagina(t) for t in textos]
        if "nombre" in self.categorias:
            variantes = self._variantes_nombres(h for pag in resultados for h in pag if h.categoria == "nombre")
            if variantes:
                for i, texto in enumerate(textos):
                    resultados[i].extend(self._buscar_terminos(texto, variantes, "nombre"))
        return [self._filtrar_y_fusionar(t, r) for t, r in zip(textos, resultados)]

    def analizar_texto(self, texto: str) -> List[Hallazgo]:
        return self.analizar([texto])[0]

    # -- detección por página ---------------------------------------------
    def _detectar_pagina(self, texto: str) -> List[Hallazgo]:
        h: List[Hallazgo] = []
        c = self.categorias

        def add(ini, fin, cat):
            if fin > ini and cat in c:
                frag = texto[ini:fin]
                # recorta espacios y signos sueltos en los extremos
                izq = len(frag) - len(frag.lstrip(" \t\n,;:.-"))
                der = len(frag) - len(frag.rstrip(" \t\n,;:-"))
                ini2, fin2 = ini + izq, fin - der
                if fin2 > ini2:
                    h.append(Hallazgo(ini2, fin2, cat, texto[ini2:fin2]))

        # Identificadores
        for m in RE_DNI.finditer(texto):
            if _validar_dni(_solo_digitos(m.group(1)), m.group(2)):
                add(m.start(), m.end(), "dni")
        for m in RE_NIE.finditer(texto):
            num = "XYZ".index(m.group(1).upper())
            if _validar_dni(f"{num}{m.group(2)}", m.group(3)):
                add(m.start(), m.end(), "dni")
        for m in RE_DNI_ENMASCARADO.finditer(texto):
            add(m.start(), m.end(), "dni")
        for m in RE_DNI_ETIQUETA.finditer(texto):
            valor = m.group(1)
            if re.match(r"[ABCDEFGHJNPQRSUVW]\d{7}[0-9A-J]$", valor.replace(" ", "")):
                continue  # NIF de persona jurídica: no es dato personal
            add(m.start(1), m.end(1), "dni")

        for m in RE_EMAIL.finditer(texto):
            add(m.start(), m.end(), "email")

        for m in RE_IBAN.finditer(texto):
            if _validar_iban(m.group()):
                add(m.start(), m.end(), "banco")
        for m in RE_IBAN_ES_OCR.finditer(texto):  # sin validar: "ES" + 20 o más cifras
            add(m.start(), m.end(), "banco")
        for m in RE_CCC.finditer(texto):
            if _validar_ccc(_solo_digitos(m.group())):
                add(m.start(), m.end(), "banco")
        for m in RE_TARJETA.finditer(texto):
            if _luhn(_solo_digitos(m.group())):
                add(m.start(), m.end(), "banco")
        for m in RE_CUENTA_ETIQUETA.finditer(texto):
            if len(_solo_digitos(m.group(1))) >= 16:
                add(m.start(1), m.end(1), "banco")

        for m in RE_NSS_ETIQUETA.finditer(texto):
            add(m.start(1), m.end(1), "nss")
        for m in RE_NSS.finditer(texto):
            if _validar_nss(_solo_digitos(m.group())):
                add(m.start(), m.end(), "nss")

        for m in RE_TELEFONO_ETIQUETA.finditer(texto):
            d = _solo_digitos(m.group(1))
            if 9 <= len(d) <= 14:
                add(m.start(1), m.end(1), "telefono")
        for m in RE_TELEFONO.finditer(texto):
            if self._es_telefono(m):
                add(m.start(), m.end(), "telefono")

        for m in RE_IP.finditer(texto):
            add(m.start(), m.end(), "ip")
        for m in RE_MATRICULA.finditer(texto):
            add(m.start(), m.end(), "matricula")
        for m in RE_MATRICULA_ANTIGUA.finditer(texto):
            add(m.start(), m.end(), "matricula")

        for m in RE_NACIMIENTO.finditer(texto):
            add(m.start(1), m.end(1), "nacimiento")
        if "fecha" in c:
            for m in RE_FECHA.finditer(texto):
                add(m.start(), m.end(), "fecha")

        # Direcciones
        if "direccion" in c:
            for ini, fin in self._direcciones(texto):
                add(ini, fin, "direccion")

        # Nombres
        if "nombre" in c:
            for ini, fin in self._nombres(texto):
                add(ini, fin, "nombre")

        # Términos personalizados
        if self.ocultar and "personalizado" in c:
            h.extend(self._buscar_terminos(texto, self.ocultar, "personalizado", sin_limite=True))
        return h

    @staticmethod
    def _es_telefono(m: "re.Match") -> bool:
        bruto = m.group()
        d = _solo_digitos(bruto)
        prefijo = m.group(1)
        if prefijo:
            pd = _solo_digitos(prefijo)
            resto = d[len(pd):]
            if pd in ("34", "0034"):
                return len(resto) == 9 and resto[0] in "6789"
            return 7 <= len(resto) <= 12
        if len(d) != 9 or d[0] not in "6789":
            return False
        # Evita importes (1.234.567) y números con separadores irregulares
        grupos = re.split(r"[\s.\-()]+", bruto.strip())
        if len(grupos) > 1 and all(len(g) == 3 for g in grupos) and "." in bruto and d[0] == "9":
            return True
        if "." in bruto and not re.fullmatch(r"\d{3}\.\d{3}\.\d{3}|\d{3}\.\d{2}\.\d{2}\.\d{2}", bruto.strip()):
            return False
        return True

    # -- direcciones ------------------------------------------------------
    def _direcciones(self, texto: str) -> List[Tuple[int, int]]:
        res = []
        for m in RE_VIA.finditer(texto):
            tipo = m.group("tipo")
            nombre = m.group("nombre")
            tiene_num = bool(re.search(r"\d|s/n", (m.group("numero") or "") + (m.group("detalle") or "")))
            tiene_cp = bool((m.group("cp") or "").strip())
            dudoso = re.fullmatch(r"(?i:" + _TIPOS_VIA_DUDOSOS + r")", tipo) is not None
            palabras = [normalizar(p) for p in _TOKEN.findall(nombre)]
            # descarta "Plaza de Técnico de Administración General" y similares
            ruido = sum(1 for p in palabras if p in PALABRAS_NO_NOMBRE and p not in APELLIDOS)
            if dudoso and not (tiene_num or tiene_cp):
                continue
            if dudoso and palabras and ruido >= max(1, len(palabras) // 2) and not tiene_cp:
                continue
            fin = m.end()
            if not (tiene_num or tiene_cp):
                fin = m.end("nombre")
            res.append((m.start(), fin))
        for m in RE_CP.finditer(texto):
            res.append((m.start(), m.end()))
        for m in RE_CP_LOCALIDAD.finditer(texto):
            primera = normalizar(m.group(2).split()[0])
            if primera in PALABRAS_NO_NOMBRE and primera not in ("benalmadena", "malaga"):
                continue
            res.append((m.start(), m.end()))
        for m in RE_DOMICILIO_ETIQUETA.finditer(texto):
            valor = m.group(1)
            corte = _CORTE_DOMICILIO.search(valor)
            if corte:
                valor = valor[:corte.start()]
            valor = valor.rstrip(" .,")
            if len(valor) >= 3:
                res.append((m.start(1), m.start(1) + len(valor)))
        return res

    # -- nombres ----------------------------------------------------------
    @staticmethod
    def _tokens(texto: str, desde: int = 0, hasta: Optional[int] = None):
        hasta = len(texto) if hasta is None else hasta
        for m in _TOKEN.finditer(texto, desde, hasta):
            yield m

    @staticmethod
    def _clase(tok: str) -> str:
        n = normalizar(tok)
        if tok in ("Mª", "M.ª", "Mª.", "M.ª.") or re.fullmatch(r"M\.?ª", tok):
            return "pila"
        if n in PARTICULAS:
            return "part"
        if not tok[0].isupper():
            return "min"
        partes = n.split("-")
        if any(p in PALABRAS_NO_NOMBRE and p not in APELLIDOS and p not in NOMBRES_PILA for p in partes):
            return "stop"
        if n in NOMBRES_PILA or any(p in NOMBRES_PILA for p in partes):
            return "pila"
        if n in APELLIDOS:
            return "apellido"
        if len(tok) < 2:
            return "min"
        return "cap"

    def _secuencias(self, texto: str):
        """Agrupa tokens capitalizados contiguos (con partículas internas)."""
        secuencia = []
        ultimo_fin = None
        for m in self._tokens(texto):
            tok = m.group()
            clase = self._clase(tok)
            hueco = texto[ultimo_fin:m.start()] if ultimo_fin is not None else ""
            contiguo = ultimo_fin is not None and re.fullmatch(r"[ \t]+|[ \t]*\n[ \t]*", hueco) is not None
            if not contiguo and secuencia:
                yield secuencia
                secuencia = []
            if clase in ("min", "stop"):
                if secuencia:
                    yield secuencia
                secuencia = []
            else:
                secuencia.append((m, clase))
            ultimo_fin = m.end()
        if secuencia:
            yield secuencia

    @staticmethod
    def _recortar(sec):
        while sec and sec[0][1] == "part":
            sec = sec[1:]
        while sec and sec[-1][1] == "part":
            sec = sec[:-1]
        return sec

    def _nombres(self, texto: str) -> List[Tuple[int, int]]:
        res: List[Tuple[int, int]] = []
        norm = normalizar(texto)
        topos = [(m.start(), m.end()) for t in TOPONIMOS for m in re.finditer(r"\b" + re.escape(t) + r"\b", norm)]

        def es_topo(ini, fin):
            return any(a <= ini and fin <= b for a, b in topos)

        # 1) Disparadores (D., Dña., Sr., Fdo., Nombre:, ...)
        for d in _DISPARADOR_NOMBRE.finditer(texto):
            pos = d.end()
            toks = []
            for m in self._tokens(texto, pos, min(len(texto), pos + 120)):
                hueco = texto[(toks[-1][0].end() if toks else pos):m.start()]
                if toks and not re.fullmatch(r"[ \t]+|[ \t]*\n[ \t]*", hueco):
                    break
                if not toks and not re.fullmatch(r"[ \t]*\n?[ \t]*", hueco):
                    break
                clase = self._clase(m.group())
                if clase in ("min", "stop"):
                    break
                toks.append((m, clase))
                if len(toks) >= 7:
                    break
            toks = self._recortar(toks)
            if toks and any(c != "part" for _, c in toks):
                ini, fin = toks[0][0].start(), toks[-1][0].end()
                if not es_topo(ini, fin):
                    res.append((ini, fin))

        # 2) Diccionario de nombres de pila y apellidos
        for sec in self._secuencias(texto):
            if not sec or sec[0][1] == "stop":
                continue
            if normalizar(sec[0][0].group()) in PREFIJOS_NO_PERSONA:
                continue
            # busca el primer token que sea nombre de pila o apellido conocido
            k = next((i for i, (_, c) in enumerate(sec) if c in ("pila", "apellido")), None)
            if k is None:
                continue
            sub = self._recortar(sec[k:])
            utiles = [c for _, c in sub if c != "part"]
            if len(utiles) < 2:
                continue
            if "pila" not in utiles and utiles.count("apellido") < 2:
                continue
            ini, fin = sub[0][0].start(), sub[-1][0].end()
            if es_topo(ini, fin):
                continue
            res.append((ini, fin))

        # 3) Formato listado "APELLIDO APELLIDO, NOMBRE"
        patron = re.compile(
            rf"((?:[{MAY}][{L}'’\-]+)(?:[ \t]+(?:{_CONECTOR_VIA}[ \t]+)*[{MAY}][{L}'’\-]+){{0,4}}),[ \t]*"
            rf"((?:M\.?ª|[{MAY}][{L}'’\-]+)(?:[ \t]+(?:{_CONECTOR_VIA}[ \t]+)*(?:M\.?ª|[{MAY}][{L}'’\-]+)){{0,2}})")
        for m in patron.finditer(texto):
            ape = [self._clase(t) for t in _TOKEN.findall(m.group(1))]
            nom = [self._clase(t) for t in _TOKEN.findall(m.group(2))]
            if not nom or "stop" in ape or "stop" in nom or "min" in ape or "min" in nom:
                continue
            if nom[0] != "pila":
                # en listados (fila numerada o con DNI) se acepta aunque el nombre no esté en el diccionario
                ini_l = texto.rfind("\n", 0, m.start()) + 1
                fin_l = texto.find("\n", m.end())
                linea = texto[ini_l:fin_l if fin_l != -1 else len(texto)]
                if not (re.match(r"\s*\d{1,4}[.)º-]?\s", linea) or RE_DNI_ENMASCARADO.search(linea)
                        or RE_DNI.search(linea) or RE_NIE.search(linea)):
                    continue
                # una fila de listado es corta; en un párrafo ("proceda en Derecho, DICE:") no se acepta
                if len(linea.split()) > 25:
                    continue
            if normalizar(_TOKEN.findall(m.group(1))[0]) in PREFIJOS_NO_PERSONA:
                continue
            res.append((m.start(), m.end()))

        return res

    def _variantes_nombres(self, hallazgos: Iterable[Hallazgo]) -> List[str]:
        variantes: Set[str] = set()
        for h in hallazgos:
            toks = [t for t in _TOKEN.findall(h.texto)]
            nucleo = [t for t in toks if normalizar(t) not in PARTICULAS]
            if len(nucleo) >= 2:
                variantes.add(" ".join(toks))
            # apellidos finales (p. ej. "García López") si son al menos dos
            clases = [self._clase(t) for t in toks]
            if len(toks) >= 3:
                cola = toks[1:] if clases[0] == "pila" else []
                if clases[:2] == ["pila", "pila"] or (clases[0] == "pila" and len(toks) > 1 and clases[1] == "part"):
                    cola = toks[2:]
                cola_n = [t for t in cola if normalizar(t) not in PARTICULAS]
                if len(cola_n) >= 2:
                    variantes.add(" ".join(cola))
        conservar = {normalizar(c) for c in self.conservar}
        return sorted((v for v in variantes if normalizar(v) not in conservar), key=len, reverse=True)

    # -- utilidades de búsqueda --------------------------------------------
    def _buscar_terminos(self, texto: str, terminos: Iterable[str], categoria: str,
                         sin_limite: bool = False) -> List[Hallazgo]:
        norm = normalizar(texto)
        res = []
        for t in terminos:
            tn = normalizar(t.strip())
            if len(tn) < 2:
                continue
            # tolera saltos de línea o espacios múltiples entre palabras
            partes = [re.escape(p) for p in tn.split()]
            patron = r"[\s]+".join(partes)
            if not sin_limite or re.match(r"\w", tn):
                patron = r"(?<!\w)" + patron
            if not sin_limite or re.search(r"\w$", tn):
                patron = patron + r"(?!\w)"
            for m in re.finditer(patron, norm):
                res.append(Hallazgo(m.start(), m.end(), categoria, texto[m.start():m.end()]))
        return res

    def _filtrar_y_fusionar(self, texto: str, hallazgos: List[Hallazgo]) -> List[Hallazgo]:
        if self.conservar:
            protegidos = self._buscar_terminos(texto, self.conservar, "x")
            hallazgos = [h for h in hallazgos
                         if not any(p.inicio < h.fin and h.inicio < p.fin for p in protegidos)
                         or h.categoria == "personalizado"]
        hallazgos.sort(key=lambda h: (h.inicio, -(h.fin - h.inicio)))
        fusion: List[Hallazgo] = []
        for h in hallazgos:
            if fusion and h.inicio < fusion[-1].fin:
                prev = fusion[-1]
                fin = max(prev.fin, h.fin)
                # se queda con la categoría de mayor prioridad (o la del tramo más largo)
                cat = prev.categoria
                if _PRIORIDAD.get(h.categoria, 0) > _PRIORIDAD.get(prev.categoria, 0) and \
                        (h.fin - h.inicio) >= (prev.fin - prev.inicio) * 0.5:
                    cat = h.categoria
                fusion[-1] = Hallazgo(prev.inicio, fin, cat, texto[prev.inicio:fin])
            else:
                fusion.append(h)
        return fusion
