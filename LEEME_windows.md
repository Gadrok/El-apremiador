# El Apremiador 1.4.0 para Windows

Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.

## Instalar o actualizar

1. Cierra la aplicación después de guardar tu trabajo. En Windows 10 (1809 o posterior) o Windows 11 de 64 bits, pulsa con el botón derecho en el ZIP y elige **Extraer todo**. Usa una carpeta nueva de tu usuario, preferiblemente fuera de OneDrive.
2. En la carpeta extraída haz doble clic en **Instalar El Apremiador.cmd**. Mantén marcada la casilla del escritorio si quieres ese acceso y pulsa **Instalar**.
3. Espera al aviso final. La aplicación se abre y queda en el menú Inicio y en `%LOCALAPPDATA%\Programs\El Apremiador`. Para quitarla, usa **Configuración > Aplicaciones**. Se conservan tus ajustes y tu clave.

El instalador usa tu cuenta sin solicitar permisos de administrador. Primero prueba la aplicación incluida y vuelve a comprobarla una vez instalada. Si falta o no supera la prueba, intentará compilar en la carpeta extraída. Esto requiere Internet y unos 3 GB de espacio libre. El instalador comprueba las descargas de uv y de las dependencias. No necesitas instalar Python.

Si hay un error, pulsa **Ver registro**. La última instalación queda en `%LOCALAPPDATA%\El Apremiador\Logs\ultima-instalacion.log`. Si la política del equipo impide ejecutar scripts o programas sin firma empresarial, consulta con Informática.

## Escaneados y ajustes

En **Ajustes > General** comprueba el motor OCR. La app prefiere Windows.Media.Ocr en español y, en su defecto, el idioma disponible del perfil. Si falta el reconocimiento de texto en español, revisa **Configuración > Hora e idioma > Idioma y región**. Los diccionarios de Tesseract, si ya están instalados, sirven de respaldo. Comprueba siempre los avisos en los PDF escaneados.

La clave anterior se migra al Administrador de credenciales y solo se retira el archivo antiguo si se puede recuperar la credencial. Si no está disponible el administrador, se usa el archivo de la carpeta de ajustes. Consulta en **MANUAL.md** cómo configurar Ollama o GPT 6.3 en OpenRouter.
