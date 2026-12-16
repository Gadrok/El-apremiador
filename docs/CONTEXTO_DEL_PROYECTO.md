# El Apremiador: contexto completo del proyecto para continuar el desarrollo

Este documento acompaña al código fuente (carpeta `ElApremiador/` del ZIP) y resume todo lo necesario para seguir trabajando en la aplicación sin perder nada de lo hecho: qué es, cómo está construida, qué se ha cambiado, qué reglas hay que respetar y qué queda pendiente.

Autor y propietario: **Fernando Jesús Hernández Ruiz**, Técnico de Administración General, Sección de Recursos Humanos, Ayuntamiento de Benalmádena (Málaga).

Versión actual: **1.3.0** (noviembre de 2026).

---

## 1. Presentación

**El Apremiador** (nombre anterior: "Resumidor Jurídico") es una aplicación de escritorio local, con interfaz gráfica sencilla, para resumir documentación jurídica administrativa. Nació para un problema concreto del trabajo diario en Recursos Humanos: en los procesos selectivos llegan muchas alegaciones y reclamaciones, cada vez más redactadas con IA y cargadas de relleno, y hay que extraer rápido qué impugna cada aspirante y por qué. También sirve para sentencias (quién gana, en qué medida y por qué) y para resumir cualquier documentación.

Tres tipos de análisis:

1. **Alegaciones y reclamaciones (procesos selectivos).** Se adjuntan todos los escritos a la vez. La app limpia la "morralla" mecánica (firmas electrónicas, CSV, sellos de registro, cabeceras y pies repetidos, numeración), detecta escritos sustancialmente idénticos (plantillas copiadas entre aspirantes aunque cambie el nombre) y los analiza una sola vez contándolos todos, extrae de cada uno las cuestiones impugnadas, el argumento, el fundamento y la petición, y redacta un resumen en párrafos: visión general, un párrafo por cuestión (de más a menos escritos, indicando quién la plantea) y un párrafo final sobre lo descartado. Añade un anexo de control con escritos idénticos, avisos de OCR y citas jurisprudenciales detectadas para verificar en CENDOJ.
2. **Sentencia o resolución judicial.** Localiza fallo y fundamentos y redacta: quién gana y en qué medida, identificación, qué se pedía, por qué (un párrafo por motivo), costas, recursos y firmeza, y consecuencias prácticas para la Administración. Incluye el texto literal del fallo.
3. **Resumen general.** Ideas clave de cualquier documentación en párrafos temáticos.

Cada resultado termina con una nota de trazabilidad (motor y modelo, si los datos salieron del equipo, cuántos datos se seudonimizaron, consumo y coste en nube). El resultado se edita, se copia o se guarda en **Word (Book Antiqua 11, justificado, sin metadatos)** o en texto.

Formatos admitidos: PDF con texto o escaneado, Word .docx, .odt, .txt, .md e imágenes. Se pueden arrastrar archivos y carpetas.

### Motores de IA (conmutador Local / Nube en la ventana)

- **Local, MTPLX** (recomendado; pensado para un MacBook Pro M5 Pro de 64 GB). API compatible con OpenAI en `http://127.0.0.1:8000/v1`. El simulador de pruebas imita su modo estricto: rechaza `chat_template_kwargs` y `response_format`.
- **Local, Ollama** (alternativa, y la opción local en Windows). `http://localhost:11434`, modelo por defecto `qwen3.6:35b`.
- **Nube, OpenRouter** (opcional). `https://openrouter.ai/api/v1`, modelo por defecto `anthropic/claude-sonnet-5.5`. Por defecto: solo proveedores sin retención de datos (`provider.zdr = true`, `data_collection = deny`), **seudonimización** previa de nombres, DNI y datos personales con restauración en la respuesta, y hasta 4 peticiones en paralelo. Al pasar a Nube se pide confirmación. La clave se guarda en el Llavero de macOS (servicio "Resumidor Juridico - OpenRouter") o, en Windows, en un archivo de la carpeta de ajustes.

### OCR

- **Mac:** motor de Apple (Vision) mediante `ocrmac`, sin conexión. Tiene prioridad aunque haya Tesseract. Si faltara, usa Tesseract.
- **Windows:** el motor Tesseract ya va dentro de PyMuPDF (`mupdfcpp64.dll`); solo hacen falta los diccionarios de idioma, que se obtienen instalando Tesseract de UB Mannheim y marcando "Spanish". La app busca `tessdata` en `TESSDATA_PREFIX`, junto al `tesseract.exe` del PATH, en `C:\Program Files\Tesseract-OCR\tessdata` y en `%LOCALAPPDATA%\Programs\Tesseract-OCR\tessdata`. Usa español si está; si no, inglés.

---

## 2. Reglas que no se deben romper

1. **Créditos** "Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena" en: pie de la ventana, "Acerca de" (botón y menú), ficha de la app (Info.plist en Mac; `windows_version.txt` en Windows), instaladores y cabecera de cada archivo de código.
2. **Documentos generados sin metadatos que los asocien a una IA** (autor, creador, productor, XMP vacíos). La autoprueba lo comprueba en el Word.
3. **Word en Book Antiqua 11, texto justificado.**
4. **Misma funcionalidad**: cualquier cambio debe pasar `tests/regresion.py` (resultados idénticos a la versión 1.2) y `tests/prueba_completa.py`.
5. **Nombres internos heredados que NO se cambian**, porque conservan los ajustes y la clave del usuario: carpeta de ajustes "Resumidor Juridico" (Mac: `~/Library/Application Support/Resumidor Juridico/config.json`; Windows: `%APPDATA%\Resumidor Juridico`) y servicio del Llavero "Resumidor Juridico - OpenRouter".
6. **Python 3.15** (`requires-python = ">=3.15,<3.16"`, `.python-version` = 3.15.2), aislado con uv dentro de la carpeta del proyecto. No depender del Python de macOS ni de Homebrew.
7. **Arranque rápido**: no añadir importaciones pesadas al arranque; usar `lazy import` (ver apartado 5).
8. **Menús y diálogos diferidos** con `after_idle` (compatibilidad con macOS 27).
9. **Dos plataformas**: si se cambia algo, entregar siempre los dos paquetes actualizados (macOS y Windows).
10. **Estilo de textos**: todo en español (también rótulos, mensajes y documentación); no usar rayas ni guiones como signo de puntuación o para incisos (usar paréntesis); comillas rectas " ".

---

## 3. Estructura del código

```
ElApremiador/
├── app.py                      Interfaz (Tkinter/ttk), menús, conmutador Local/Nube, ajustes, --selftest y --medir-arranque
├── resumidor/
│   ├── __init__.py             Versión (1.3.0), nombre, lema, créditos
│   ├── config.py               Modos, motores y ConfigIA (módulo ligero, se carga al abrir)
│   ├── ia.py                   Clientes MTPLX/OpenRouter (API OpenAI con streaming) y Ollama
│   ├── procesos.py             Flujos de análisis, troceado, ejecución en paralelo, anexo de control, trazabilidad
│   ├── extraccion.py           Lectura de PDF, Word, ODT, texto e imágenes; OCR (Apple Vision o Tesseract)
│   ├── limpieza.py             Eliminación de morralla y detección de escritos idénticos
│   ├── seudonimos.py           Seudonimización y restauración para el modo nube
│   ├── secretos.py             Custodia de la clave de OpenRouter
│   ├── exportar.py             Word y texto (Book Antiqua 11, justificado, sin metadatos)
│   └── autoprueba.py           Autoprueba de la app compilada (incluye OCR real)
├── tests/
│   ├── regresion.py            Compara con los resultados de la 1.2 (tests/referencia/)
│   ├── prueba_completa.py      Recorre los tres flujos contra el simulador
│   ├── prueba_ocr.py           Elección de motor OCR en Mac y Windows y lectura real de un escaneado
│   ├── ollama_simulado.py      Simulador de Ollama, OpenRouter y MTPLX (modo --estricto)
│   ├── generar_muestras.py     Genera los PDF de prueba (inventados, sin datos reales)
│   ├── captura_gui.py          Captura de la ventana para revisión visual
│   ├── muestras/               PDF de prueba fijos
│   └── referencia/             resultados_v1.2.json
├── herramientas/icono.py       Genera los iconos (.icns de Mac, .ico de Windows, variante del instalador)
├── recursos/                   icono.icns, instalador.icns (Mac) / icono.ico, instalador.ico (Windows)
├── pyproject.toml, .python-version, requirements.txt, requirements-compilacion.txt
├── MANUAL.md                   Manual completo de uso y configuración
│
├── (macOS) Instalar El Apremiador.app   Instalador gráfico sin Terminal
├── (macOS) instalar.sh                   Motor del instalador (también usable en Terminal)
├── (macOS) compilar_mac.sh, LEEME.md
│
├── (Windows) Instalar El Apremiador.cmd  Lanzador sin consola
├── (Windows) instalar.ps1                Instalador con ventana WinForms (PowerShell 5.1)
└── (Windows) windows_version.txt, LEEME_windows.md
```

### Dependencias (requirements.txt)

```
pymupdf>=1.28,<2          (la 2.x exige onnxruntime, que no tiene versión para Python 3.15)
python-docx>=1.2,<2
lxml>=6.0,<7
tkinterdnd2>=0.7,<0.8     (arrastrar y soltar; compatible con Tk 9)
pillow>=13.0,<14
ocrmac>=1.0.1,<2 ; sys_platform == "darwin"
pyobjc-framework-Vision>=13.1,<14 ; sys_platform == "darwin"
```
Compilación: `pyinstaller>=6.22,<7`, `pyinstaller-hooks-contrib>=2026.10`.

---

## 4. Historial de cambios

### Antes de la 1.2 (creación y primeras mejoras)
- Creación de la app local con interfaz minimalista: adjuntar documentos y obtener resumen en párrafos con ideas clave; flujos de alegaciones, sentencias y resumen general.
- Adaptación para MTPLX en Apple Silicon y conmutador Local / Nube con OpenRouter (ZDR, seudonimización, paralelismo, trazabilidad y coste).
- Script de compilación e instalación automática y créditos del autor en toda la app.

### 1.2
- Renombrada a **El Apremiador**, con icono propio (una prensa que aprieta un legajo y deja salir una sola hoja con la idea clave resaltada).
- Corregidos fallos de interfaz: nombres de archivo que se veían en blanco hasta hacer clic, dificultad para seleccionar el texto del resultado y párrafos demasiado apretados.
- Instalación mediante "Compilar e instalar.command" (Terminal), ya retirada en la 1.3.

### 1.3.0 (modernización)
**Python 3.15**
- Python 3.15.2 fijado con uv dentro de la carpeta (`.herramientas/`), con `--no-bin` (y `--no-registry` en Windows) para no dejar nada fuera.
- Nuevo `pyproject.toml`; dependencias actualizadas con límites.
- Revisión de cambios de 3.15: UTF-8 por defecto (PEP 686), importaciones diferidas `lazy import` (PEP 810), anotaciones diferidas (se retiró `from __future__ import annotations`), alias `type`.

**Arranque**
- Configuración separada en `resumidor/config.py` (ligero); todo lo pesado (PyMuPDF, python-docx, lxml, OCR, red) con `lazy import`.
- La ventana se muestra primero; el arrastrar y soltar, la comprobación del motor y una precarga en segundo plano se hacen justo después.
- PyInstaller en modo carpeta (onedir) dentro del .app, sin UPX y excluyendo módulos que no se usan.

| Medición | 1.2 (Python 3.12) | 1.3.0 (Python 3.15.2) |
|---|---|---|
| Hasta ver la ventana, app compilada | 0,306 s | 0,173 s (43 % menos) |
| Hasta ver la ventana, desde el código | 0,244 s | 0,166 s |
| Importaciones al arrancar | 89,8 ms | 24,2 ms (73 % menos) |
| Tamaño de la app compilada | 268 MB, 614 archivos | 131 MB, 269 archivos |

Medianas de 9 aperturas en el entorno de pruebas (Linux). En Windows 11 real, el instalador midió **0,166 s** hasta ver la ventana y una app de 88 MB. Lo que más pesaba en la 1.2 era la exportación a Word (45 ms) cargada al abrir.

**Instaladores sin Terminal**
- Mac: "Instalar El Apremiador.app" (ventana de progreso con botón Detener, notificación, apertura de la app, registro en `~/Library/Logs/El Apremiador/`, sustitución atómica en Aplicaciones con vuelta atrás, firma local "ad hoc", registro en Launchpad y Spotlight, .dmg versionado, MTPLX opcional).
- Windows: "Instalar El Apremiador.cmd" + `instalar.ps1` (ventana con barra de progreso, cancelación, notificación, instalación en `%LOCALAPPDATA%\Programs\El Apremiador` sin administrador, acceso en menú Inicio y escritorio, alta en Configuración > Aplicaciones con desinstalador, .zip versionado, registro en `%LOCALAPPDATA%\El Apremiador\Logs\`).

**macOS 27 y menús**
- Menú de la app con "Acerca de", "Ajustes" (`tk::mac::ShowPreferences`) y "Salir" (`tk::mac::Quit`), todos diferidos con `after_idle`; también los botones que abren diálogos y el menú contextual. Atajos Cmd/Ctrl+O y Cmd/Ctrl+S. Confirmación al salir con un análisis en marcha.

**Correcciones**
- El orden de las citas jurisprudenciales del anexo variaba entre ejecuciones (empates de `Counter.most_common` sobre un `set`); ahora es estable.
- Cierre de respuestas HTTP de error (avisos `ResourceWarning`).

**Correcciones tras la primera prueba en Windows 11 (29/11/2026)**
- Error en el paso 7 del instalador: en PowerShell `$APP?` se interpreta como una variable llamada `APP?`; corregido a `${APP}?`.
- Aviso `UnicodeDecodeError` en la autoprueba: PyMuPDF lanzaba una orden de consola para buscar Tesseract y el mensaje de error de Windows en español no viene en UTF-8 (que es lo que Python 3.15 espera por defecto). Ahora solo se consulta a PyMuPDF si Tesseract existe, y en Windows la ruta se calcula directamente.
- Vuelta atrás reforzada: una primera instalación que falle después de colocar la app se retira entera.

**OCR revisado (29/11/2026)**
- Nueva `tests/prueba_ocr.py` (19 comprobaciones). La autoprueba ya lee de verdad un texto de prueba con el motor que usará la app. La casilla de Ajustes muestra el motor real. Inclusión reforzada de los puentes de PyObjC en la compilación de Mac. LEEME de Windows con instrucciones de Tesseract.

---

## 5. Decisiones técnicas que conviene conocer

- **`lazy import` (Python 3.15)**: solo en el nivel de módulo y nunca dentro de `try`. La comprobación de disponibilidad del OCR de Apple (`_vision_disponible`) es la única importación dentro de una función, a propósito.
- **Tk 9.0.4**: es el que trae el Python de uv en Mac y Windows. `tkinterdnd2` 0.7 funciona con él. La raíz es `tk.Tk()` y el arrastrar y soltar se activa después de mostrar la ventana (`TkinterDnD._require`).
- **UTF-8 por defecto**: cuidado con `subprocess(..., text=True)` en Windows, porque las órdenes de consola responden en la página de códigos del sistema. Usar `encoding` explícito o `errors="replace"`.
- **PyMuPDF < 2**: la 2.x no se puede instalar en 3.15. Aviso conocido y ajeno: PyMuPDF usa `typing.ByteString`, que se retirará en Python 3.17.
- **Modo carpeta (onedir)**: abre antes que un único ejecutable; en Windows la 1.2 era un .exe único que se descomprimía en cada apertura.
- **Protocolo de progreso de los instaladores** (igual en Mac y Windows): el trabajo va en segundo plano y escribe líneas `PASO|n|total|texto`, `FIN|OK|ruta|avisos`, `FIN|ERROR|mensaje` o `FIN|CANCELADO` en un archivo que la ventana lee cada pocos décimos de segundo.
- **Instalador de Mac**: el .app es un pequeño script que compila con `osacompile` un applet de AppleScript en `~/Library/Caches` y lo abre; el applet muestra la barra de progreso y lanza `instalar.sh --no-interactivo --progreso F --registro F`. Si macOS ejecuta el instalador "trasladado" (App Translocation), localiza el proyecto con Spotlight o lo pide con un diálogo.
- **Medición de arranque**: `app.py --medir-arranque` con la variable `APREMIADOR_T0` (marca de tiempo de inicio) imprime "ARRANQUE x.xxx"; en Windows, sin consola, se escribe en el archivo indicado en `APREMIADOR_ARRANQUE_ARCHIVO`.

---

## 6. Cómo probar

Con uv y Python 3.15.2:

```
uv venv --python 3.15.2 .venv
uv pip install -r requirements.txt
python tests/ollama_simulado.py 11435 &              # simula Ollama y OpenRouter
python tests/ollama_simulado.py 11436 --estricto &   # simula MTPLX
python tests/regresion.py        # debe decir: IGUAL QUE LA VERSIÓN 1.2
python tests/prueba_completa.py  # debe decir: OK
python tests/prueba_ocr.py       # debe decir: OK (necesita Tesseract con español)
python app.py --selftest         # debe terminar en AUTOPRUEBA SUPERADA
```

Compilar sin instalar: Mac `./instalar.sh --solo-compilar`; Windows `instalar.ps1 -SoloCompilar -SinVentana`.

Estado de las pruebas en la 1.3.0: regresión idéntica a la 1.2 (7 documentos y 9 análisis completos, incluidos Word y peticiones al modelo), prueba completa correcta, prueba de OCR correcta, autoprueba correcta en la app compilada. El instalador de Mac se probó de principio a fin en una simulación (incluidos fallo, cancelación y fallo en mitad de la sustitución).

---

## 7. Pendiente y no comprobado en equipo real

- **En un Mac real** (aún no probado): la ventana del instalador (`osacompile`), la firma local, el OCR de Apple en la app compilada (la autoprueba lo verifica y avisa si no responde), los menús en macOS 27, el paso de Gatekeeper "Abrir igualmente" (Ajustes del Sistema > Privacidad y seguridad), el .dmg y el registro en Launchpad y Spotlight.
- **En Windows 11**: el instalador llegó hasta el paso 7 con todo correcto (Python 3.15.2, Tk 9.0.4, autoprueba superada, arrastrar y soltar disponible, 0,166 s). Tras las correcciones del 29/11 falta confirmar la instalación completa y, si se instala Tesseract con español, que el registro diga "OCR Tesseract (spa): correcto".
- **Firma y notarización** con la cuenta de desarrollador de Apple: no hecha, solo explicada en el LEEME de Mac. Requiere certificado "Developer ID Application" (programa de pago; "Apple Development" no sirve): `codesign --options runtime --timestamp`, `xcrun notarytool submit --wait`, `xcrun stapler staple` en app y .dmg. Hacerlo solo si el autor lo pide.

---

## 8. Cómo trabajar con este proyecto (para el asistente)

- Responder siempre en español, con enfoque técnico y práctico.
- Antes de cambiar algo, leer el archivo afectado completo; mantener el estilo existente (comentarios en español, cabecera con créditos).
- Tras cualquier cambio: ejecutar las pruebas del apartado 6 si el entorno lo permite y decir con claridad qué se ha probado y qué no.
- El entorno de un asistente en la nube no puede compilar ni probar la app para macOS o Windows: esas pruebas las hace el autor con los instaladores, que dejan registro detallado.
- Entregar al final **dos paquetes ZIP separados** (macOS y Windows), cada uno con su LEEME, y subir la versión (`resumidor/__init__.py`, `pyproject.toml`, `windows_version.txt`).
