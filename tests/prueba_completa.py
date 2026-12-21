# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""Prueba extremo a extremo de los tres motores contra el servidor simulado.

Requiere dos simuladores en marcha:
  python tests/ollama_simulado.py 11435            (Ollama y OpenRouter)
  python tests/ollama_simulado.py 11436 --estricto (MTPLX que rechaza parámetros opcionales)
"""

import glob
import json
import os
import sys
import time
import zipfile

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))
os.environ["OPENROUTER_API_KEY"] = "sk-or-prueba"

from resumidor.exportar import a_texto, guardar_docx  # noqa: E402
from resumidor.ia import ConfigIA, crear_cliente, vaciar_cache  # noqa: E402
from resumidor.procesos import analizar  # noqa: E402
from resumidor.seudonimos import Seudonimizador  # noqa: E402

MUESTRAS = sys.argv[1] if len(sys.argv) > 1 else os.path.join(os.path.dirname(os.path.abspath(__file__)), "muestras")
REGISTRO = "/tmp/peticiones_simulador.jsonl"
alegaciones = [r for r in sorted(glob.glob(f"{MUESTRAS}/*.pdf")) if "sentencia" not in r]
sentencia = [f"{MUESTRAS}/sentencia_JCA3.pdf"]

CONFIGS = {
    "mtplx": ConfigIA(modo="local", motor_local="mtplx", url_mtplx="http://127.0.0.1:11436/v1", ctx_local=8192),
    "ollama": ConfigIA(modo="local", motor_local="ollama", url_ollama="http://127.0.0.1:11435", ctx_local=8192),
    "nube": ConfigIA(modo="nube", url_nube="http://127.0.0.1:11435/api/v1", ctx_nube=200000, paralelo_nube=4),
}


def peticiones():
    if not os.path.exists(REGISTRO):
        return []
    return [json.loads(l) for l in open(REGISTRO, encoding="utf-8")]


# 1. Seudonimizador
s = Seudonimizador()
original = ("D./Dña. María García López, con DNI 12345678Z, NIE X1234567L, correo maria.garcia@correo.es, "
            "teléfono 612 345 678 e IBAN ES91 2100 0418 4502 0005 1332. Firma María García López. Recurso 512/2025.")
protegido = s.proteger(original)
print(protegido)
for dato in ("María García López", "12345678Z", "X1234567L", "maria.garcia@correo.es", "612 345 678", "ES91 2100"):
    assert dato not in protegido, dato
assert "512/2025" in protegido
assert s.restaurar(protegido) == original
assert s.restaurar("Lo plantea PERSONA_1 sin corchetes") == "Lo plantea María García López sin corchetes"
print("OK seudonimización\n")

for nombre, cfg in CONFIGS.items():
    ok, msg = crear_cliente(cfg).comprobar()
    print(f"[{nombre}] comprobar: {ok} {msg}")
    assert ok, msg
    for modo, rutas in (("alegaciones", alegaciones), ("sentencia", sentencia), ("general", alegaciones[:2])):
        if os.path.exists(REGISTRO):
            os.remove(REGISTRO)
        vaciar_cache()  # cada análisis debe llegar al simulador
        t0 = time.time()
        bloques = analizar(modo, rutas, cfg, "Auxiliar Administrativo, primer ejercicio", lambda f, m: None)
        duracion = time.time() - t0
        texto = a_texto(bloques)
        reqs = peticiones()
        print(f"  {modo}: {len(reqs)} peticiones en {duracion:.1f} s")
        assert "—" not in texto and "<think>" not in texto and "pensamiento interno" not in texto
        assert "Análisis realizado con" in texto
        if nombre == "nube":
            enviado = json.dumps([r["cuerpo"] for r in reqs], ensure_ascii=False)
            for dato in ("María García López", "Juan Ruiz Pérez", "Lucía Moreno Díaz", "Antonio Santos Gil", "Pedro Lima Torres",
                         "alegacion_garcia.pdf", "87654321X", "jruiz@correo.es",
                         "12345678Z", "maria.garcia@correo.es"):
                assert dato not in enviado, f"dato real enviado a la nube: {dato}"
            assert all(r["cuerpo"]["provider"] == {"data_collection": "deny", "zdr": True} for r in reqs)
            assert reqs and all(r["cuerpo"]["model"] == "openai/gpt-6.3-astra" and "temperature" not in r["cuerpo"]
                                for r in reqs)
            assert all(r["auth"] == "Bearer sk-or-prueba" for r in reqs)
            if modo == "alegaciones":
                assert "María García López" in texto, "no se han restaurado los nombres en local"
                assert "coste aproximado" in texto
                print("    nube: ningún dato identificativo enviado; nombres restaurados en el resultado")
        if nombre == "mtplx":
            ultimos = [r["cuerpo"] for r in reqs][-1]
            assert "chat_template_kwargs" not in ultimos and "response_format" not in ultimos
            assert ultimos["model"] == "Youssofal/Qwen3.8-27B-MTPLX-Optimized-Speed"
        if modo == "alegaciones" and nombre == "nube":
            print(texto)
        salida = f"/tmp/resumen_{nombre}_{modo}.docx"
        guardar_docx(bloques, salida)
        with zipfile.ZipFile(salida) as z:
            core = z.read("docProps/core.xml").decode()
            doc = z.read("word/document.xml").decode()
        assert "python-docx" not in core and "<dc:creator></dc:creator>" in core
        assert "Book Antiqua" in doc and 'w:jc w:val="both"' in doc

print("\nOK: todas las comprobaciones superadas")
