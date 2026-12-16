# El Apremiador 1.3.0 para macOS

Resumidor jurídico: ideas clave de alegaciones, sentencias y expedientes.

Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.

## Instalación (sin Terminal)

1. Descomprime el ZIP en una carpeta que vayas a conservar (por ejemplo, Documentos/ElApremiador).
2. Haz doble clic en **Instalar El Apremiador**.
3. La primera vez macOS lo bloqueará porque el instalador no está firmado con un certificado de Apple: ve a **Ajustes del Sistema > Privacidad y seguridad**, baja hasta el aviso sobre "Instalar El Apremiador" y pulsa **Abrir igualmente**. Solo hay que hacerlo una vez.
4. En la ventana de bienvenida pulsa **Instalar** (si el Mac tiene chip Apple y no tienes MTPLX, elige **Solo la app** o **App y MTPLX**).
5. Verás una barra de progreso con cada paso. Se puede cancelar en cualquier momento con **Detener**. Al acabar aparece una notificación y la app se abre sola.

El instalador lo hace todo en segundo plano: descarga uv y Python 3.15.2 dentro de esta carpeta (no usa ni modifica el Python de macOS ni Homebrew), instala las librerías, compila, firma la app para este Mac, pasa una autoprueba, la instala en Aplicaciones sustituyendo la versión anterior, la registra en Launchpad y Spotlight y genera **El Apremiador 1.3.0.dmg** para guardarla o pasarla a otro Mac sin compilar.

Si algo falla verás un mensaje claro con el botón **Ver registro**, la versión que tuvieras instalada queda intacta y el detalle se guarda en `~/Library/Logs/El Apremiador/ultima-instalacion.log` (también visible en la app Consola). Tus ajustes y la clave de OpenRouter del Llavero se conservan siempre.

Para actualizar en el futuro basta con sustituir la carpeta por la nueva versión y volver a abrir el instalador: reutiliza lo ya descargado y tarda menos.

## Novedades de la 1.3.0

- **Python 3.15.2** fijado en `.python-version` y en `pyproject.toml`, aislado en la carpeta del proyecto. Librerías actualizadas con límites razonables.
- **Arranque más rápido**: la ventana aparece antes y las librerías pesadas (PDF, Word, OCR, red) se cargan cuando hacen falta, con las importaciones diferidas de Python 3.15. La app compilada va en modo carpeta y sin UPX, y ocupa la mitad.
- **Instalador sin Terminal** con barra de progreso, notificación, registro y vuelta atrás automática si algo falla.
- **Menús preparados para macOS 27**: "Acerca de", "Ajustes", "Salir" y todos los diálogos se abren de forma diferida, como recomienda Apple para Tk. Atajos Cmd+O (añadir) y Cmd+S (guardar en Word). Al salir con un análisis en marcha se pide confirmación.
- **Corrección**: el orden de las citas jurisprudenciales del anexo era variable entre ejecuciones con el mismo documento; ahora es estable.
- Todo lo demás funciona igual: pruebas automáticas comparan los resultados con la versión 1.2 sobre los mismos documentos (textos, limpieza, citas, sentencias, Word y peticiones al modelo) y son idénticos.

## Tiempo de arranque

| Medición | 1.2 (Python 3.12) | 1.3.0 (Python 3.15.2) | Mejora |
|---|---|---|---|
| Hasta ver la ventana, app compilada | 0,306 s | 0,173 s | 43 % |
| Hasta ver la ventana, desde el código | 0,244 s | 0,166 s | 32 % |
| Importaciones al arrancar | 89,8 ms | 24,2 ms | 73 % |
| Tamaño de la app compilada | 268 MB (614 archivos) | 131 MB (269 archivos) | 51 % |

Medianas de 9 aperturas en el equipo de pruebas (Linux, mismo código). Lo que más pesaba en la 1.2 era la exportación a Word (python-docx y lxml, 45 ms) cargada al abrir; ahora solo se carga al guardar. El instalador mide el tiempo real en tu Mac y lo apunta en el registro ("Tiempo hasta ver la ventana").

## Firma y notarización con tu cuenta de desarrollador de Apple

No se ha hecho: la app se firma solo para este Mac ("ad hoc"), que es suficiente para usarla tú. Firmar y notarizar sirve para que **otros Mac** abran el .dmg o el instalador sin el paso de "Abrir igualmente".

**Si tu certificado lo permite.** Hace falta un certificado **Developer ID Application**, que solo da el Apple Developer Program de pago y solo puede crear el titular de la cuenta. Los certificados "Apple Development" o "Apple Distribution" no sirven para distribuir fuera de la App Store. En Acceso a Llaveros > Mis certificados debe aparecer "Developer ID Application: tu nombre (código de equipo)".

**Cómo se haría** (cuando me lo pidas lo integro en el instalador como opción):

1. Crear una contraseña de app en appleid.apple.com y guardarla una vez: `xcrun notarytool store-credentials apremiador --apple-id tu@correo --team-id CODIGO`.
2. Firmar la app con firma de desarrollador, entorno de ejecución reforzado y sello de tiempo: `codesign --force --deep --options runtime --timestamp --sign "Developer ID Application: …" "El Apremiador.app"`.
3. Enviarla a Apple y esperar el visto bueno: comprimirla con `ditto -c -k --keepParent`, luego `xcrun notarytool submit app.zip --keychain-profile apremiador --wait`.
4. Grapar el resultado a la app (`xcrun stapler staple "El Apremiador.app"`), crear el .dmg, firmarlo, notarizarlo y graparlo igual.
5. Repetir 2 a 4 con el instalador si vas a pasarlo a compañeros.

Con el entorno reforzado, si la app no abriera habría que añadir una lista de permisos (entitlements) para Python; se comprobaría en tu Mac antes de distribuirla.

## Más información

El manual completo (modos local y nube, MTPLX, OpenRouter, seudonimización, uso y límites) está en **MANUAL.md**.
