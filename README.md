# El Apremiador

Aplicación de escritorio local para resumir documentación jurídica administrativa: alegaciones y reclamaciones de procesos selectivos (qué impugna cada aspirante y por qué, agrupando escritos idénticos), sentencias (quién gana, en qué medida y por qué) y documentación general. Funciona con IA local (MTPLX u Ollama) o en la nube (OpenRouter, con seudonimización y proveedores sin retención de datos), lee PDF con texto o escaneados (OCR de Apple en Mac, Tesseract en Windows), Word e imágenes, y exporta a Word en Book Antiqua 11 justificado y sin metadatos.

Autor: **Fernando Jesús Hernández Ruiz**, Técnico de Administración General, Ayuntamiento de Benalmádena.

Versión **1.3.0** · Python 3.15 · macOS (Apple Silicon) y Windows 10/11.

## Instalación

- **macOS:** doble clic en "Instalar El Apremiador" (instrucciones en [LEEME.md](LEEME.md)).
- **Windows:** doble clic en "Instalar El Apremiador.cmd" (instrucciones en [LEEME_windows.md](LEEME_windows.md)).

Los instaladores descargan uv y Python 3.15 dentro de la carpeta del proyecto, compilan, pasan una autoprueba e instalan la app sin usar Terminal ni consola.

## Documentación

- [MANUAL.md](MANUAL.md): uso, motores de IA, OCR y estructura del código.
- [docs/CONTEXTO_DEL_PROYECTO.md](docs/CONTEXTO_DEL_PROYECTO.md): presentación técnica completa, reglas del proyecto, historial de cambios y pendientes.

## Pruebas

```
python tests/ollama_simulado.py 11435 &
python tests/ollama_simulado.py 11436 --estricto &
python tests/regresion.py
python tests/prueba_completa.py
python tests/prueba_ocr.py
python app.py --selftest
```

## Compilación en GitHub

El flujo "Compilar" (pestaña Actions > Compilar > Run workflow) genera las versiones de macOS y Windows con los mismos scripts de instalación. Solo se ejecuta a mano o al publicar una etiqueta `v*`.

Uso interno. © 2026 Fernando Jesús Hernández Ruiz.
