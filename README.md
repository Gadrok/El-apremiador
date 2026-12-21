# El Apremiador

Resúmenes de alegaciones, sentencias y expedientes en macOS y Windows. La versión 1.4.0 conserva Tkinter y permite trabajar en local con MTPLX u Ollama o en la nube con OpenRouter. Exporta a Word en Book Antiqua 11 justificado y permite guardar el cuadro de alegaciones como CSV.

Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.

## Instalación

Descarga el ZIP de tu plataforma desde [Versiones](https://github.com/Gadrok/El-apremiador/releases). Descomprímelo entero.

* En [macOS](LEEME.md), abre "Instalar El Apremiador.applescript" en Editor de Scripts y pulsa ▶.
* En [Windows](LEEME_windows.md), abre "Instalar El Apremiador.cmd".

Los paquetes de entrega incluyen la aplicación y una opción de compilación local automática con Python 3.15.2 aislado. La descarga del código fuente requiere compilar. Consulta el [manual](MANUAL.md), las [novedades](docs/NOTAS_VERSION.md) y el [contexto técnico](docs/CONTEXTO_DEL_PROYECTO.md).

## Pruebas y compilación

En Linux con pantalla, Python 3.15.2 en .venv y los diccionarios de Tesseract en español e inglés, ejecuta `bash tests/comprobar.sh`. El script inicia y detiene los simuladores de Ollama, MTPLX y OpenRouter.

El flujo Compilar de GitHub Actions comprueba los cambios de las solicitudes de incorporación y admite ejecución manual. Compila en Apple Silicon y Windows x64, instala desde los ZIP y conserva ambos artefactos. Las etiquetas de versión publican los dos paquetes y sus huellas SHA-256 cuando pasan todas las comprobaciones.

Uso interno. © 2026 Fernando Jesús Hernández Ruiz.
