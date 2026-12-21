"""Pruebas de regresión: comparan la versión actual con los resultados de referencia.

Referencias:
  tests/referencia/resultados_v1.4.json  la vigente (1.4.0). Cambios aprobados frente a la 1.2:
      seudonimización con el detector del Anonimizador (más datos protegidos), agrupación de
      escritos idénticos que exige las mismas preguntas o artículos, regla contra instrucciones
      ocultas en las instrucciones del modelo, cuadro de escritos en alegaciones y nuevos
      modelos por defecto (GPT 6.3 en la nube y Qwen 3.8 27B en Ollama).
  tests/referencia/resultados_v1.2.json  la histórica de la versión 1.2 (se conserva).

Uso:
  python tests/regresion.py --generar      (solo para crear la referencia, con visto bueno)
  python tests/regresion.py                (compara con la 1.4; sale con código 1 si algo cambia)
  python tests/regresion.py --contra-1.2   (muestra las diferencias con la versión 1.2)

Requiere los simuladores en marcha:
  python tests/ollama_simulado.py 11435
  python tests/ollama_simulado.py 11436 --estricto
Y los documentos de prueba en /tmp/muestras (tests/generar_muestras.py).

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""

import difflib
import glob
import hashlib
import json
import os
import re
import sys
import zipfile

RAIZ = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
sys.path.insert(0, RAIZ)
os.environ["OPENROUTER_API_KEY"] = "sk-or-prueba"

from resumidor.exportar import a_texto, guardar_docx  # noqa: E402
from resumidor.extraccion import extraer  # noqa: E402
from resumidor.ia import ConfigIA, vaciar_cache  # noqa: E402
from resumidor.limpieza import agrupar_similares, analizar_sentencia, detectar_citas, limpiar  # noqa: E402
from resumidor.procesos import analizar, parrafos_salida, partir_encabezado, trocear  # noqa: E402
from resumidor.seudonimos import Seudonimizador  # noqa: E402

MUESTRAS = os.environ.get("MUESTRAS", os.path.join(os.path.dirname(os.path.abspath(__file__)), "muestras"))
REAL = os.environ.get("ESCRITO_REAL", "")
VERSION_REF = "1.2" if "--contra-1.2" in sys.argv else "1.4"
REFERENCIA = os.path.join(os.path.dirname(os.path.abspath(__file__)), "referencia", f"resultados_v{VERSION_REF}.json")
REGISTRO = "/tmp/peticiones_simulador.jsonl"


_RE_LISTA_CITAS = re.compile(r"(Citas jurisprudenciales detectadas[^:]*\):\s*)(.*?)(\.)(?=\s*$|\s*<)", re.S | re.M)


def normalizar_citas(texto: str) -> str:
    """La versión 1.2 ordenaba al azar las citas empatadas en número de escritos; para comparar,
    se ordenan alfabéticamente los elementos de esa lista."""
    return _RE_LISTA_CITAS.sub(lambda m: m.group(1) + "; ".join(sorted(m.group(2).split("; "))) + m.group(3), texto)


def documentos() -> list[str]:
    rutas = sorted(glob.glob(os.path.join(MUESTRAS, "*.pdf")))
    if REAL and os.path.exists(REAL):
        rutas.append(REAL)
    return rutas


def resultados() -> dict:
    r: dict = {"documentos": {}, "flujos": {}, "seudonimos": {}, "salida_modelo": {}}
    textos = []
    for ruta in documentos():
        nombre = os.path.basename(ruta)
        doc = extraer(ruta)
        l = limpiar(doc.paginas)
        textos.append(l.texto)
        entrada = {
            "paginas": doc.num_paginas,
            "sha_texto_bruto": hashlib.sha256(doc.texto.encode()).hexdigest(),
            "texto_limpio": l.texto,
            "lineas_eliminadas": l.lineas_eliminadas,
            "parrafos_repetidos": l.parrafos_repetidos,
            "citas": detectar_citas(l.texto),
            "fragmentos_6000": [len(f) for f in trocear(l.texto, 6000)],
        }
        if "sentencia" in nombre.lower():
            s = analizar_sentencia(l.texto)
            entrada["sentencia"] = {k: getattr(s, k) for k in ("organo", "numero", "fecha", "procedimiento", "fallo",
                                                               "sentido", "costas", "recursos", "avisos")}
        r["documentos"][nombre] = entrada
    r["grupos_similares"] = agrupar_similares(textos)

    s = Seudonimizador()
    original = ("D./Dña. María García López, con DNI 12345678Z, NIE X1234567L, correo maria.garcia@correo.es, "
                "teléfono 612 345 678 e IBAN ES91 2100 0418 4502 0005 1332. Antonio Santos Gil, mayor de edad, "
                "interpone recurso 512/2025. Firma María García López.")
    protegido = s.proteger(original)
    r["seudonimos"] = {"protegido": protegido, "restaurado": s.restaurar(protegido)}

    bruto = ("**Quién gana:** El recurrente — parcialmente.\n\n- Por qué: motivo uno.\n\n"
             "Pregunta 23 del primer ejercicio (3 escritos): texto.\n\nUn párrafo normal sin encabezado.")
    r["salida_modelo"] = {"parrafos": parrafos_salida(bruto),
                          "encabezados": [list(partir_encabezado(p)) for p in parrafos_salida(bruto)]}

    alegaciones = [p for p in sorted(glob.glob(os.path.join(MUESTRAS, "*.pdf"))) if "sentencia" not in p]
    configs = {
        "mtplx": ConfigIA(modo="local", motor_local="mtplx", url_mtplx="http://127.0.0.1:11436/v1", ctx_local=8192),
        "ollama": ConfigIA(modo="local", motor_local="ollama", url_ollama="http://127.0.0.1:11435", ctx_local=8192),
        "nube": ConfigIA(modo="nube", url_nube="http://127.0.0.1:11435/api/v1", ctx_nube=200000, paralelo_nube=4),
    }
    for motor, cfg in configs.items():
        for modo, rutas in (("alegaciones", alegaciones), ("sentencia", [os.path.join(MUESTRAS, "sentencia_JCA3.pdf")]),
                            ("general", alegaciones[:2])):
            if os.path.exists(REGISTRO):
                os.remove(REGISTRO)
            vaciar_cache()  # cada flujo debe llegar al simulador
            bloques = analizar(modo, rutas, cfg, "Auxiliar Administrativo, primer ejercicio", lambda f, m: None)
            peticiones = []
            if os.path.exists(REGISTRO):
                with open(REGISTRO, encoding="utf-8") as f:
                    peticiones = [json.loads(x) for x in f]
            cuerpos = sorted(json.dumps(p["cuerpo"], ensure_ascii=False, sort_keys=True) for p in peticiones)
            ruta_docx = f"/tmp/regresion_{motor}_{modo}.docx"
            guardar_docx(bloques, ruta_docx)
            with zipfile.ZipFile(ruta_docx) as z:
                documento = z.read("word/document.xml").decode()
                core = z.read("docProps/core.xml").decode()
            core = re.sub(r"<dcterms:(created|modified)[^>]*>[^<]*</dcterms:\1>", "", core)
            core = re.sub(r"<cp:lastPrinted>[^<]*</cp:lastPrinted>", "", core)
            r["flujos"][f"{motor}/{modo}"] = {
                "bloques": [[b.tipo, normalizar_citas(b.texto)] for b in bloques],
                "texto": normalizar_citas(a_texto(bloques)),
                "peticiones": cuerpos,
                "document_xml": normalizar_citas(documento),
                "core_xml": core,
            }
    return r


def comparar(ref, act, ruta="") -> list[str]:
    difs = []
    if isinstance(ref, dict) and isinstance(act, dict):
        for k in sorted(set(ref) | set(act)):
            if k not in act:
                difs.append(f"{ruta}/{k}: falta en la versión actual")
            elif k not in ref:
                difs.append(f"{ruta}/{k}: nuevo (no estaba en la referencia)")
            else:
                difs += comparar(ref[k], act[k], f"{ruta}/{k}")
    elif ref != act:
        if isinstance(ref, str) and isinstance(act, str):
            d = "\n".join(list(difflib.unified_diff(ref.splitlines(), act.splitlines(), lineterm="", n=1))[:30])
            difs.append(f"{ruta}: distinto\n{d}")
        else:
            difs.append(f"{ruta}: {str(ref)[:300]} != {str(act)[:300]}")
    return difs


if __name__ == "__main__":
    actuales = json.loads(json.dumps(resultados(), ensure_ascii=False))
    if "--generar" in sys.argv:
        os.makedirs(os.path.dirname(REFERENCIA), exist_ok=True)
        with open(REFERENCIA, "w", encoding="utf-8") as f:
            json.dump(actuales, f, ensure_ascii=False, indent=1)
        n = len(actuales["documentos"]), len(actuales["flujos"])
        print(f"Referencia guardada: {n[0]} documentos y {n[1]} flujos completos en {REFERENCIA}")
        sys.exit(0)
    with open(REFERENCIA, encoding="utf-8") as f:
        referencia = json.load(f)
    diferencias = comparar(referencia, actuales)
    comprobaciones = sum(1 for _ in json.dumps(referencia))  # tamaño, solo informativo
    if diferencias:
        print(f"{len(diferencias)} DIFERENCIAS con la versión {VERSION_REF}:")
        for d in diferencias:
            print(" -", d)
        sys.exit(1)
    print(f"IGUAL QUE LA VERSIÓN {VERSION_REF}: {len(referencia['documentos'])} documentos "
          f"(texto, limpieza, citas, sentencia), {len(referencia['flujos'])} análisis completos "
          "(resultado, peticiones al modelo y Word), seudonimización y formato de salida.")
