#!/bin/bash
# Batería en Linux con pantalla, Python 3.15 y Tesseract en español.
# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
set -eu
cd "$(dirname "$0")/.."
py=.venv/bin/python
"$py" tests/ollama_simulado.py 11435 &
normal=$!
"$py" tests/ollama_simulado.py 11436 --estricto &
estricto=$!
trap 'kill "$normal" "$estricto" 2>/dev/null || true' EXIT
sleep 1
kill -0 "$normal" "$estricto"
for prueba in regresion prueba_completa prueba_alegaciones prueba_ocr prueba_seudonimos prueba_robustez prueba_secretos prueba_ventana; do
    echo "== $prueba"
    "$py" "tests/$prueba.py"
done
"$py" app.py --selftest
bash tests/instalador_macos/simular.sh
