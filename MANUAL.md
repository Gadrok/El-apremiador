# El Apremiador 1.4.0: manual

Resumidor jurídico: ideas clave de alegaciones, sentencias y expedientes.

Aplicación de escritorio para resumir documentación con IA: alegaciones de procesos selectivos, sentencias y documentación general. Funciona en dos modos que se cambian con un botón:

- **Local:** el modelo corre en el propio Mac (MTPLX, recomendado, u Ollama). Ningún documento sale del equipo.
- **Nube:** el análisis lo hace un modelo de OpenRouter (GPT 6.3 Astra por defecto), seudonimizando antes los datos identificativos.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.

## Qué hace

**Alegaciones y reclamaciones (procesos selectivos).** Se adjuntan todos los escritos a la vez. La aplicación:

1. Elimina automáticamente la morralla mecánica: bloques de firma electrónica y CSV, sellos de registro, cabeceras y pies repetidos, numeración de páginas y párrafos repetidos dentro del mismo escrito.
2. Detecta los escritos sustancialmente idénticos (plantillas copiadas entre aspirantes, aunque cambien el nombre) y los analiza una sola vez, contándolos todos.
3. Extrae de cada escrito las cuestiones concretas que impugna, el argumento sustantivo, el fundamento invocado y la petición, descartando las invocaciones genéricas y el relleno retórico.
4. Redacta un resumen en párrafos: visión general, un párrafo por cuestión impugnada (de más a menos escritos, con quién la plantea) y un párrafo final sobre el contenido descartado.
5. Añade un anexo de control con los escritos idénticos, avisos de OCR y las citas jurisprudenciales detectadas para verificarlas en CENDOJ.

**Sentencia.** Localiza el fallo y los fundamentos de derecho y redacta: quién gana y en qué medida, identificación, qué se pedía, por qué (un párrafo por motivo), costas, recursos y firmeza, y consecuencias prácticas para la Administración. Incluye el texto literal del fallo para contrastarlo.

**Resumen general.** Ideas clave de cualquier documentación en párrafos temáticos.

Cada resultado termina con una nota de trazabilidad: qué motor y modelo se usó, si los datos salieron del equipo, cuántos datos se seudonimizaron y el consumo (y coste en modo nube). El resultado se puede editar, copiar o guardar en Word (Book Antiqua 11, justificado, sin metadatos) o en texto.

Formatos admitidos: PDF (con texto o escaneado), Word .docx, .odt, .txt, .md e imágenes. Se pueden arrastrar archivos o carpetas.

## Instalación

La instalación normal, sin Terminal, se explica en **LEEME.md** para Mac y **LEEME_windows.md** para Windows. Esta sección recoge la configuración de los motores de IA.

## Configuración de los motores

### 1. Motor local: MTPLX (recomendado en Mac con Apple Silicon)

MTPLX ejecuta los modelos con predicción multitoken sobre MLX, aproximadamente el doble de rápido que la ejecución normal. Requiere macOS 14 o posterior.

```
brew install youssofal/mtplx/mtplx
mtplx start
```

Al arrancar, MTPLX recomienda modelos según la memoria del equipo. Para un MacBook Pro M5 Pro de 64 GB:

| Uso | Modelo en MTPLX | Contexto en Ajustes |
|---|---|---|
| Recomendado (equilibrio) | Qwen 3.8 27B "Optimized Speed" | 32768 |
| Máxima calidad | Qwen 3.8 27B "Optimized Quality" | 32768 |
| Alternativa | Gemma 4 "Optimized Speed" | 32768 |

En Ajustes > Local deja el campo Modelo vacío y la app usará el que tengas cargado en MTPLX. Con 64 GB puedes subir el contexto a 65536 para expedientes muy largos (menos fragmentos, pero cada llamada tarda más en leer).

La app desactiva el modo "pensamiento" de los modelos que lo tienen, porque para resumir no aporta y ralentiza. Si el servidor no admite algún parámetro opcional (JSON estructurado, desactivar el pensamiento), la app lo detecta y sigue sin él.

### 1 bis. Motor local alternativo: Ollama

Instala Ollama desde https://ollama.com, descarga un modelo (por ejemplo `ollama pull qwen3.8:27b`) y elige Ollama en Ajustes > Local.

### 2. Modo nube: OpenRouter (opcional)

1. Crea una cuenta en https://openrouter.ai, añade saldo y genera una clave.
2. En la app: Ajustes > Nube (OpenRouter) > pega la clave. En Mac se guarda en el Llavero. En Windows se usa el Administrador de credenciales o, si falla, el archivo de ajustes de la versión anterior.
3. Elige el modelo. El modelo por defecto es GPT 6.3 Astra (`openai/gpt-6.3-astra`). Consulta sus tarifas antes de trabajar en la nube. "Cargar todos los modelos" muestra el catálogo completo.

Protecciones del modo nube:

- **Proveedores:** cada petición exige a OpenRouter que solo use proveedores que no entrenen con los datos y, por defecto, que no los retengan (opción ZDR). Si ningún proveedor del modelo cumple, la app da error en lugar de enviar los datos a otro sitio.
- **Seudonimización (activada por defecto):** antes de enviar, sustituye por marcadores ([PERSONA_1], [DNI_1]...) los DNI, NIE, IBAN, correos, teléfonos, domicilios, fechas de nacimiento, números de Seguridad Social, nombres de archivo y los nombres que aparecen con tratamiento (D., Dña., Sr., Sra.) o con fórmulas de comparecencia ("con DNI", "mayor de edad", "interpone", "formula"...). La tabla de equivalencias se queda en el equipo y el resultado se muestra con los datos reales.
- **Aviso:** la seudonimización no detecta todos los nombres. Para expedientes con datos sensibles, pásalos antes por el Anonimizador o usa el modo local.
- **Rapidez:** en la nube se lanzan varias peticiones a la vez (4 por defecto), con tiempos y costes variables según el modelo y la longitud de los escritos.

### 3. OCR para escaneados

En Mac no hace falta nada: usa el motor de Apple (Vision), sin conexión, y tiene prioridad aunque también tengas Tesseract. En Windows se prefiere el OCR del sistema con idioma español o el del perfil. Tesseract con diccionarios de idioma sirve como respaldo en ambos sistemas. Ajustes > General indica qué motor se está usando.

### 4. Compilar a mano (opcional)

**Mac:** `./instalar.sh` hace lo mismo que el instalador gráfico mostrando el detalle en Terminal (opciones: `--solo-compilar`, `--mtplx`, `--sin-mtplx`, `--desinstalar`). `./compilar_mac.sh` solo compila y autoprueba, y deja `dist/El Apremiador.app`.

**Windows:** `instalar.ps1 -SoloCompilar -SinVentana` compila y autoprueba sin instalar; `instalar.ps1 -Desinstalar` quita la app (los ajustes se conservan). En Windows el modo local funciona con Ollama; MTPLX es solo para Mac.

**Probar sin compilar:** con uv, `uv venv --python 3.15.2 .venv`, `uv pip install -r requirements.txt` y `.venv/bin/python app.py`. La autoprueba se lanza con `app.py --selftest` y la medición de arranque con `app.py --medir-arranque`.

**Pruebas automáticas:** `tests/regresion.py` compara los resultados con los de la versión 1.4 guardados en `tests/referencia/`, `tests/prueba_ocr.py` comprueba qué motor de OCR se elige en Mac y en Windows y lee un escaneado real, y `tests/prueba_completa.py` recorre los tres flujos contra el simulador de MTPLX, Ollama y OpenRouter (`tests/ollama_simulado.py`).

## Uso

1. Elige Local o Nube con el botón de arriba a la derecha. El indicador de debajo debe estar en verde (local) o naranja (nube). Al pasar a Nube se pide confirmación.
2. Arrastra los documentos a la lista.
3. Elige el tipo de análisis e indica, si quieres, el contexto en una línea.
4. Pulsa Resumir.

## Trabajar con alegaciones

* Añade los escritos como documentos. En **Alegaciones > Adjuntar bases o plantilla** puedes elegir un archivo aparte que se usa como referencia y se excluye del recuento. Si supera el espacio reservado, el programa pide un extracto. Para otro expediente, usa **Vaciar**, que también retira la referencia y desmarca el borrador.
* El fin de plazo es opcional y se recuerda entre sesiones. Revísalo o déjalo vacío. El cuadro compara fechas de registro con el día indicado. Una fecha del propio escrito no acredita su presentación. Si falta el sello, comprueba el expediente. El aviso no calcula días hábiles, ampliaciones ni hora límite.
* Revisa los avisos, las páginas leídas y los escritos agrupados. El cuadro incluye una fila por archivo. **Cuadro CSV** guarda solo la tabla para Excel. **Word** incluye todo el resultado.
* **Alegaciones > Añadir borrador de contestación por cuestión** añade una propuesta para revisar. Puede requerir más llamadas. En modo nube también se envía la referencia con las protecciones elegidas. Comprueba hechos y citas antes de usar el texto.

## Recuperar trabajo

Si se interrumpe el análisis, pulsa **Resumir** con los mismos documentos y ajustes sin cerrar la aplicación. La sesión conserva hasta 400 respuestas completas en memoria. Una petición que se interrumpe puede generar coste aunque se repita.

En **Ajustes > General** puedes activar la conservación local de los 20 últimos resultados. Se guardan con los nombres y demás datos reales en la subcarpeta `historial` de los ajustes. El historial está desactivado de inicio. **Archivo > Resultados anteriores** recupera los análisis terminados. Guarda los cambios manuales en Word o texto. Desactivar el historial conserva las copias existentes hasta que pulses **Borrar resultados anteriores**.

## Límites

El resumen es una herramienta de trabajo, no un informe: antes de incorporarlo a un acta, informe o propuesta de resolución hay que contrastarlo con los escritos, sobre todo los recuentos por cuestión y el sentido del fallo. La lectura automática del fallo y la lista de citas son orientativas.

## Créditos

El icono representa una prensa que aprieta un legajo de escritos y deja salir una sola hoja con la idea clave resaltada.

Autor: **Fernando Jesús Hernández Ruiz**, Técnico de Administración General, Ayuntamiento de Benalmádena.

La autoría figura en el pie de la ventana, en el botón y el menú "Acerca de", en la ficha de la app (Finder > Obtener información), en las propiedades del ejecutable de Windows, en el instalador y en la cabecera de cada archivo del código.

## Estructura del código

- `Instalar El Apremiador.applescript` e `instalar.sh`: instalación en Mac sin Terminal (ventana de progreso y trabajo en segundo plano).
- `Instalar El Apremiador.cmd` e `instalar.ps1`: instalación en Windows con ventana de progreso.
- `pyproject.toml`, `.python-version`, `requirements*.txt`: versión de Python (3.15) y librerías.
- `herramientas/icono.py`: genera los iconos de la app y del instalador.
- `app.py`: interfaz gráfica, menús y conmutador Local/Nube.
- `resumidor/config.py`: modos de análisis y configuración (carga ligera para arrancar rápido).
- `resumidor/ia.py`: clientes de MTPLX y OpenRouter (API compatible con OpenAI, con streaming) y de Ollama.
- `resumidor/seudonimos.py`: seudonimización y restauración para el modo nube.
- `resumidor/secretos.py`: custodia de la clave de OpenRouter (Llavero de macOS).
- `resumidor/procesos.py`: flujos de análisis, instrucciones al modelo y ejecución en paralelo en la nube.
- `resumidor/extraccion.py`, `limpieza.py`, `exportar.py`: lectura, limpieza y exportación.
- `resumidor/autoprueba.py`: autoprueba de la app compilada.
- `tests/`: documentos de prueba, simulador de los motores y pruebas de regresión.
