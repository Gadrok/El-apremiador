# El Apremiador 1.4.0 para macOS

Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.

## Instalar o actualizar sin Terminal

1. Guarda tu trabajo y cierra El Apremiador. En macOS 13 o posterior descomprime el ZIP completo en una carpeta nueva de tu usuario.
2. Abre **Instalar El Apremiador.applescript** con el Editor de Scripts. Revisa el archivo y pulsa **▶ Ejecutar**. Se prepara el asistente en el propio Mac.
3. En la bienvenida elige **Solo la app** o **App y MTPLX** si se ofrece. Puedes cerrar el Editor de Scripts al ver el asistente. Si ya tienes MTPLX, el instalador lo conserva.
4. Al terminar elige **Abrir** para usar la aplicación o **Mostrar .dmg** para localizar la copia de disco. Si falla la creación de la imagen, puedes abrir la aplicación instalada en Aplicaciones.

En Apple Silicon se comprueba la app incluida antes de copiarla y otra vez tras instalarla. Si no tienes permiso en Aplicaciones, se usa la carpeta Aplicaciones de tu usuario. La instalación conserva los ajustes y el Llavero. La compilación de respaldo (también en Intel) requiere Internet y unos 3 GB libres. Descarga uv y Python 3.15.2 en la propia carpeta. MTPLX es opcional, requiere Internet y se instala por separado en tu usuario.

Si aparece un error, pulsa **Ver registro**. Puedes consultar la última instalación en `~/Library/Logs/El Apremiador/ultima-instalacion.log`.

## Por qué se abre un script

[Apple explica las comprobaciones de Gatekeeper](https://support.apple.com/es-es/102445). Una aplicación instaladora descargada sin notarizar puede quedar bloqueada. El script permite preparar y ejecutar el asistente localmente. La app utiliza firma local y carece de notarización de Apple. Comprueba el origen del paquete. Si el sistema indica que un archivo se ha dañado, detente y comprueba la descarga. Para otro Mac utiliza el ZIP completo.

Para configurar el motor local, el OCR de Apple, OpenRouter y la exportación, consulta **MANUAL.md**.
