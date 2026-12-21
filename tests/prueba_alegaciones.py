"""Comprobaciones de los instrumentos de Recursos Humanos con datos ficticios.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
"""
import csv
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ["OPENROUTER_API_KEY"] = "sk-or-prueba"

from resumidor.config import ConfigIA, cargar_config
from resumidor.exportar import guardar_csv
from resumidor.ia import ErrorIA
from resumidor.limpieza import agrupar_similares
from resumidor.procesos import analizar, Bloque, trocear

texto = "Solicito el cambio de la pregunta 12. " + " ".join(f"apartado{chr(97+i)} del contenido {chr(97+i)}argumentado" for i in range(25))
assert agrupar_similares([texto, texto]) == [[0, 1]]
assert agrupar_similares([texto, texto.replace("12", "23")]) == [[0], [1]]
otro = texto + "\n\n" + "Además se han omitido los servicios prestados en otra administración pública durante cuatro años completos. " * 3
assert agrupar_similares([texto, otro]) == [[0], [1]]
partes = trocear(texto, 45)
assert "".join(partes) == texto and max(map(len, partes)) <= 45 and all(t.endswith(" ") for t in partes[:-1])
with tempfile.TemporaryDirectory() as carpeta:
    base = Path(carpeta)
    cfg = ConfigIA(modo="nube", url_nube="http://127.0.0.1:11435/api/v1", fin_plazo="10/11/2026")
    escrito, bases = base / "escrito.txt", base / "bases.txt"
    escrito.write_text("REGISTRO GENERAL DE ENTRADA 12/11/2026\n\n" + texto, encoding="utf-8")
    bases.write_text("Plantilla de referencia. Pregunta 12, respuesta B. Correo de contacto prueba@ejemplo.es.", encoding="utf-8")
    registro = Path("/tmp/peticiones_simulador.jsonl")
    inicio = registro.stat().st_size if registro.exists() else 0
    bloques = analizar("alegaciones", [str(escrito)], cfg, "", lambda *args: None, referencia=str(bases), borrador=True)
    envios = registro.read_bytes()[inicio:].decode()
    assert "INICIO DE REFERENCIA" in envios and "prueba@ejemplo.es" not in envios
    assert any("Borrador de contestación" in b.texto for b in bloques)
    cuadro = next(b.texto for b in bloques if b.tipo == "tabla")
    assert len(cuadro.splitlines()) == 2 and "FUERA DE PLAZO" in cuadro, cuadro
    try:
        analizar("alegaciones", [str(escrito)], cfg, "", lambda *args: None, referencia=str(escrito))
    except ErrorIA:
        pass
    else:
        raise AssertionError("Se contó la referencia como escrito")
    destino = base / "resultado.csv"
    guardar_csv([Bloque("tabla", "Archivo\tPetición\n=1+1\t @suma")], destino)
    with destino.open(encoding="utf-8-sig") as f:
        assert all(c.startswith("'") for c in list(csv.reader(f, delimiter=";"))[-1])
    ajustes = base / "config.json"
    ajustes.write_text(json.dumps({"version_ajustes": "error", "modelo_nube": "modelo/elegido"}))
    assert cargar_config(ajustes).modelo_nube == "modelo/elegido"
    assert not cargar_config(ajustes).guardar_historial
print("OK: referencias, borrador, plazo, agrupación, fragmentación, CSV y ajustes")
