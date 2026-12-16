# El Apremiador 1.3.0 para Windows

Resumidor jurídico: ideas clave de alegaciones, sentencias y expedientes.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.

## Instalación (sin consola)

1. Clic derecho en el ZIP > **Extraer todo**, en una carpeta que vayas a conservar y que no esté en OneDrive (por ejemplo, `C:\ElApremiador`).
2. Doble clic en **Instalar El Apremiador.cmd**. Si Windows muestra "Windows protegió su PC", pulsa **Más información > Ejecutar de todas formas** (el instalador no está firmado con certificado de empresa).
3. En la ventana pulsa **Instalar**. Puedes marcar si quieres un acceso en el escritorio.
4. Verás una barra de progreso con cada paso y el tiempo transcurrido; se puede cancelar con **Cancelar**. Al acabar aparece una notificación y la app se abre sola.

No hacen falta permisos de administrador ni tener Python instalado. El instalador descarga uv y Python 3.15.2 dentro de la carpeta (sin tocar el PATH ni el registro de Python de Windows), instala las librerías, compila, pasa una autoprueba, instala la app en `%LOCALAPPDATA%\Programs\El Apremiador` sustituyendo la versión anterior, crea el acceso en el menú Inicio (también aparece en la búsqueda de Windows), la registra en **Configuración > Aplicaciones** (desde ahí se desinstala) y genera **El Apremiador 1.3.0 (Windows).zip** con la app lista para copiar a otro equipo.

Si algo falla verás el motivo y el botón **Ver registro**; la versión anterior queda intacta y el detalle se guarda en `%LOCALAPPDATA%\El Apremiador\Logs\ultima-instalacion.log`. Tus ajustes y la clave de OpenRouter (`%APPDATA%\Resumidor Juridico`) se conservan siempre.

Si El Apremiador está abierto, el instalador ofrece cerrarlo antes de actualizar.

## OCR de documentos escaneados

La app ya trae el motor de lectura (va dentro de la librería de PDF); solo le faltan los diccionarios de idioma, que vienen con Tesseract:

1. Descarga el instalador de Tesseract para Windows de UB Mannheim (github.com/UB-Mannheim/tesseract/wiki).
2. En la pantalla de componentes, despliega **Additional language data** y marca **Spanish**. No hace falta añadirlo al PATH.
3. Vuelve a abrir "Instalar El Apremiador.cmd": la autoprueba leerá un texto de prueba y el registro dirá "OCR Tesseract (spa): correcto". En la app, Ajustes > General mostrará "(Tesseract)".

Sin Tesseract, los PDF con texto y los Word se leen igual; los escaneados se marcan con un aviso. Si falta el español, el OCR funciona en inglés (peor con tildes y eñes) y el instalador lo avisa.

## Novedades de la 1.3.0

- **Python 3.15.2** fijado en `.python-version` y `pyproject.toml`, aislado en la carpeta. Librerías actualizadas con límites razonables.
- **Arranque más rápido**: la ventana aparece antes y las librerías pesadas se cargan cuando hacen falta. La app ya no es un único .exe que se descomprime en cada apertura, sino una carpeta instalada (modo onedir, sin UPX), que abre bastante antes y ocupa la mitad.
- **Instalador con ventana** en lugar de la consola, con notificación, registro, vuelta atrás si algo falla y desinstalación desde Configuración.
- Menús Archivo y Ayuda con atajos Ctrl+O y Ctrl+S; al salir con un análisis en marcha se pide confirmación.
- **Corrección**: el orden de las citas jurisprudenciales del anexo ya no varía entre ejecuciones.
- Todo lo demás funciona igual: pruebas automáticas comparan los resultados con la versión 1.2 y son idénticos.

## Tiempo de arranque

| Medición | 1.2 (Python 3.12) | 1.3.0 (Python 3.15.2) | Mejora |
|---|---|---|---|
| Hasta ver la ventana, app compilada | 0,306 s | 0,173 s | 43 % |
| Hasta ver la ventana, desde el código | 0,244 s | 0,166 s | 32 % |
| Importaciones al arrancar | 89,8 ms | 24,2 ms | 73 % |
| Tamaño de la app compilada | 268 MB | 131 MB | 51 % |

Medianas de 9 aperturas en el equipo de pruebas (Linux, mismo código, app en modo carpeta). En Windows la 1.2 era un único .exe que se descomprimía a una carpeta temporal en cada apertura, así que la ganancia real ahí es mayor que la de la tabla. El instalador mide el tiempo en tu equipo y lo apunta en el registro ("Tiempo hasta ver la ventana").

## Más información

El manual completo (modos local y nube, Ollama, OpenRouter, seudonimización, uso y límites) está en **MANUAL.md**.
