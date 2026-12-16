#!/bin/bash
# =============================================================================
#  El Apremiador (resumidor jurídico) · compilación e instalación para macOS
#
#  Autor: Fernando Jesús Hernández Ruiz
#         Técnico de Administración General
#         Ayuntamiento de Benalmádena
#
#  Lo normal es abrir "Instalar El Apremiador.app" (sin Terminal), que ejecuta este
#  script en segundo plano y muestra el progreso. También se puede usar desde Terminal:
#     ./instalar.sh                  instalación completa (pregunta por MTPLX)
#     ./instalar.sh --solo-compilar  genera la app en dist/ sin instalarla
#     ./instalar.sh --desinstalar    elimina la app (conserva ajustes y clave)
#  Opciones del asistente: --no-interactivo --progreso ARCHIVO --registro ARCHIVO
#                          --mtplx | --sin-mtplx
#
#  Todo lo que descarga (uv, Python 3.15 y librerías) queda dentro de esta carpeta, en
#  .herramientas y .venv: no usa ni modifica el Python de macOS ni Homebrew.
#  Si algo falla, la versión instalada no se toca y el registro queda en
#  ~/Library/Logs/El Apremiador/.
# =============================================================================

set -Eeuo pipefail
cd "$(dirname "$0")"
PROYECTO="$PWD"
case "${LC_ALL:-${LC_CTYPE:-${LANG:-}}}" in
  *UTF-8*|*utf-8*|*UTF8*|*utf8*) ;;
  *) export LC_CTYPE="es_ES.UTF-8" ;;
esac
export PATH="$PROYECTO/.herramientas:/usr/bin:/bin:/usr/sbin:/sbin:$PATH"

# -- Datos de la app y créditos ------------------------------------------------
APP_NOMBRE="El Apremiador"
BINARIO="El Apremiador"
NOMBRE_ANTERIOR="Resumidor Juridico"            # nombre de versiones antiguas, que se sustituyen
AUTOR="Fernando Jesús Hernández Ruiz"
CARGO="Técnico de Administración General"
ORGANISMO="Ayuntamiento de Benalmádena"
COPYRIGHT="© $(date +%Y) ${AUTOR}, ${CARGO}, ${ORGANISMO}"
BUNDLE_ID="es.benalmadena.rrhh.resumidor"        # se mantiene: macOS la reconoce como la misma app
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' resumidor/__init__.py)"
PY_VERSION="$(tr -d '[:space:]' < .python-version)"
LOGS="$HOME/Library/Logs/El Apremiador"

INTERACTIVO=1; PROGRESO=""; REGISTRO=""; MTPLX="preguntar"; SOLO_COMPILAR=0; DESINSTALAR=0
while [ $# -gt 0 ]; do
  case "$1" in
    --no-interactivo) INTERACTIVO=0 ;;
    --progreso) PROGRESO="$2"; shift ;;
    --registro) REGISTRO="$2"; shift ;;
    --mtplx) MTPLX="si" ;;
    --sin-mtplx) MTPLX="no" ;;
    --solo-compilar) SOLO_COMPILAR=1 ;;
    --desinstalar) DESINSTALAR=1 ;;
    -h|--help) sed -n '2,23p' "$0"; exit 0 ;;
    *) echo "Opción desconocida: $1 (usa --help)"; exit 2 ;;
  esac
  shift
done
[ "$INTERACTIVO" = 0 ] && [ "$MTPLX" = "preguntar" ] && MTPLX="no"

mkdir -p "$LOGS"
[ -n "$REGISTRO" ] || REGISTRO="$LOGS/instalacion-$(date +%Y%m%d-%H%M%S).log"
ln -sf "$REGISTRO" "$LOGS/ultima-instalacion.log" 2>/dev/null || true
[ -n "$PROGRESO" ] || PROGRESO="/dev/null"

if [ -t 1 ]; then
  AZUL=$'\033[1;34m'; VERDE=$'\033[1;32m'; AMBAR=$'\033[1;33m'; ROJO=$'\033[1;31m'; GRIS=$'\033[0;90m'; FIN=$'\033[0m'
else
  AZUL=""; VERDE=""; AMBAR=""; ROJO=""; GRIS=""; FIN=""
fi
exec > >(tee -a "$REGISTRO") 2>&1

# -- Utilidades -------------------------------------------------------------------
PASO=0
TOTAL=10
AVISOS=""
paso()  { PASO=$((PASO + 1)); echo; echo "${AZUL}==> [$PASO/$TOTAL]${FIN} $*"; echo "PASO|$PASO|$TOTAL|$*" >> "$PROGRESO"; }
ok()    { echo "    ${VERDE}✓${FIN} $*"; }
aviso() { echo "    ${AMBAR}!${FIN} $*"; AVISOS="${AVISOS:+$AVISOS / }$*"; }
linea_caja() {
  local texto="$1" relleno
  relleno=$(( 60 - ${#texto} )); [ "$relleno" -lt 0 ] && relleno=0
  printf "%s│%s  %s%*s%s│%s\n" "$AZUL" "$FIN" "$texto" "$relleno" "" "$AZUL" "$FIN"
}
creditos() {
  echo
  echo "${AZUL}┌──────────────────────────────────────────────────────────────┐${FIN}"
  linea_caja "${APP_NOMBRE} · versión ${VERSION}"
  linea_caja ""
  linea_caja "Autor: ${AUTOR}"
  linea_caja "       ${CARGO}"
  linea_caja "       ${ORGANISMO}"
  echo "${AZUL}└──────────────────────────────────────────────────────────────┘${FIN}"
}
preguntar() {  # preguntar "Texto" -> 0 si la respuesta es sí (solo en Terminal)
  local r
  read -r -p "    $1 [S/n] " r; r="${r:-s}"
  [[ "$r" =~ ^[sSyY] ]]
}

# Instalación atómica: estado para poder deshacer si algo falla a mitad
DESTINO=""; NUEVA_TEMP=""; ANTERIOR_TEMP=""; EN_CAMBIO=0
restaurar() {
  if [ "$EN_CAMBIO" = 1 ] && [ -n "$ANTERIOR_TEMP" ] && [ -d "$ANTERIOR_TEMP" ] \
     && [ ! -d "${DESTINO}/${APP_NOMBRE}.app" ]; then
    mv "$ANTERIOR_TEMP" "${DESTINO}/${APP_NOMBRE}.app" && echo "    (se ha restaurado la versión anterior)"
  fi
  if [ -n "$NUEVA_TEMP" ] && [ -d "$NUEVA_TEMP" ]; then rm -rf "$NUEVA_TEMP"; fi
  EN_CAMBIO=0
}
fallo() {
  trap - ERR
  restaurar
  echo; echo "${ROJO}✗ $*${FIN}"
  echo "${GRIS}  Registro completo: ${REGISTRO}${FIN}"
  echo "FIN|ERROR|$*" >> "$PROGRESO"
  exit 1
}
cancelado() {
  trap - ERR TERM INT
  trap '' PIPE
  exec >>"$REGISTRO" 2>&1   # se suelta el "tee" antes de detener los procesos hijos
  pkill -TERM -P $$ 2>/dev/null || true
  restaurar
  echo; echo "Instalación cancelada. La versión instalada no se ha modificado."
  echo "FIN|CANCELADO" >> "$PROGRESO"
  exit 130
}
trap 'fallo "Error inesperado en la línea $LINENO ($BASH_COMMAND)."' ERR
trap cancelado TERM INT

cerrar_app() {  # cierra la app si está abierta, para poder sustituirla
  osascript -e "if application id \"${BUNDLE_ID}\" is running then tell application id \"${BUNDLE_ID}\" to quit" \
    >/dev/null 2>&1 || true
  local nombre
  for nombre in "$APP_NOMBRE" "$NOMBRE_ANTERIOR"; do
    for _ in 1 2 3 4 5 6 7 8 9 10; do
      pgrep -f "${nombre}.app/Contents/MacOS/" >/dev/null 2>&1 || break
      sleep 1
    done
    pkill -f "${nombre}.app/Contents/MacOS/" >/dev/null 2>&1 || true
  done
}
instante() { "$PROYECTO/.venv/bin/python" -c 'import time; print(f"{time.time():.4f}")'; }

# -- Desinstalar -------------------------------------------------------------------
if [ "$DESINSTALAR" = 1 ]; then
  creditos
  cerrar_app
  for d in "/Applications" "$HOME/Applications"; do
    for n in "$APP_NOMBRE" "$NOMBRE_ANTERIOR"; do
      if [ -d "$d/$n.app" ]; then rm -rf "${d:?}/$n.app" && ok "Eliminada $d/$n.app"; fi
    done
  done
  ok "Se conservan tus ajustes (~/Library/Application Support/Resumidor Juridico) y la clave del Llavero."
  echo "FIN|OK|" >> "$PROGRESO"
  exit 0
fi

creditos
echo "${GRIS}  $(date '+%d/%m/%Y %H:%M') · Python ${PY_VERSION} · registro: ${REGISTRO}${FIN}"
[ "$SOLO_COMPILAR" = 1 ] && TOTAL=7
[ "$MTPLX" = "si" ] && TOTAL=$((TOTAL + 1))

# -- 1. Equipo ------------------------------------------------------------------------
paso "Comprobando el equipo"
[ "$(uname -s)" = "Darwin" ] || fallo "Este instalador es para macOS. En Windows usa el proyecto de Windows."
ARQ="$(uname -m)"
MACOS="$(sw_vers -productVersion)"
MEMORIA_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
ok "macOS ${MACOS} · $(sysctl -n machdep.cpu.brand_string 2>/dev/null || echo "$ARQ") · ${MEMORIA_GB} GB"
[ "${MACOS%%.*}" -ge 13 ] || fallo "Hace falta macOS 13 o posterior (este Mac tiene ${MACOS})."
LIBRE_GB=$(( $(df -k "$PROYECTO" | awk 'NR==2 {print $4}') / 1048576 ))
[ "$LIBRE_GB" -ge 3 ] || fallo "Hace falta al menos 3 GB libres en el disco (hay ${LIBRE_GB} GB)."
if [ "$MTPLX" = "preguntar" ]; then
  MTPLX="no"
  if [ "$ARQ" = "arm64" ] && ! command -v mtplx >/dev/null 2>&1 && [ ! -x "$HOME/.local/bin/mtplx" ] \
     && preguntar "¿Instalar también MTPLX, el motor de IA local recomendado?"; then
    MTPLX="si"; TOTAL=$((TOTAL + 1))
  fi
fi

# -- 2 y 3. uv y Python aislados dentro de la carpeta ------------------------------------
export UV_PYTHON_INSTALL_DIR="$PROYECTO/.herramientas/python"
export UV_CACHE_DIR="$PROYECTO/.herramientas/cache"
export UV_PYTHON_PREFERENCE="only-managed"
export UV_NO_PROGRESS=1
paso "Descargando uv (gestor de Python)"
if [ ! -x "$PROYECTO/.herramientas/uv" ]; then
  mkdir -p "$PROYECTO/.herramientas"
  curl -LsSf --retry 3 https://astral.sh/uv/install.sh \
    | env UV_INSTALL_DIR="$PROYECTO/.herramientas" UV_NO_MODIFY_PATH=1 sh >/dev/null \
    || fallo "No se ha podido descargar uv. Comprueba la conexión a Internet."
fi
UV="$PROYECTO/.herramientas/uv"
ok "$("$UV" --version)"

paso "Descargando Python ${PY_VERSION}"
"$UV" python install --no-bin "$PY_VERSION" >/dev/null \
  || fallo "No se ha podido descargar Python ${PY_VERSION}. Comprueba la conexión a Internet."
rm -rf .venv
"$UV" venv --python "$PY_VERSION" .venv >/dev/null || fallo "No se ha podido preparar el entorno de Python."
.venv/bin/python -c "import tkinter; tkinter.Tcl().eval('info patchlevel')" \
  || fallo "El Python descargado no incluye la interfaz gráfica (Tk)."
ok "$(.venv/bin/python --version) · Tk $(.venv/bin/python -c 'import tkinter; print(tkinter.Tcl().eval("info patchlevel"))')"

# -- 4. Dependencias ---------------------------------------------------------------------------
paso "Instalando librerías"
"$UV" pip install --quiet --python .venv/bin/python -r requirements.txt -r requirements-compilacion.txt \
  || fallo "No se han podido instalar las librerías (revisa la conexión a Internet)."
ok "Librerías instaladas"

# -- 5. Compilación ----------------------------------------------------------------------------
APP="dist/${APP_NOMBRE}.app"
paso "Compilando ${APP_NOMBRE} ${VERSION} (unos minutos)"
rm -rf build dist
mkdir -p build
.venv/bin/python herramientas/icono.py build/icono.png --icns build/icono.icns >/dev/null
EXCLUIR=()
for m in unittest pydoc pydoc_data doctest idlelib turtle turtledemo test setuptools pkg_resources pip \
         sqlite3 curses dbm xmlrpc multiprocessing asyncio numpy onnxruntime yaml ensurepip venv \
         distutils http.server socketserver ftplib imaplib smtplib poplib mailbox wsgiref tkinter.tix; do
  EXCLUIR+=(--exclude-module "$m")
done
# OCR de Apple: ocrmac y los puentes de PyObjC que usa (Vision, Quartz, CoreML, AppKit...)
OCR_MAC=(--collect-submodules ocrmac --collect-submodules Vision --collect-submodules CoreML
         --hidden-import Quartz --hidden-import Foundation --hidden-import CoreFoundation
         --hidden-import AppKit --hidden-import objc)
# --windowed en macOS genera el .app con la app en modo carpeta (onedir): arranca más rápido
# que un único archivo porque no tiene que descomprimirse en cada apertura. Sin UPX.
.venv/bin/pyinstaller --noconfirm --clean --log-level WARN --windowed --noupx \
  --name "$APP_NOMBRE" \
  --osx-bundle-identifier "$BUNDLE_ID" \
  --icon build/icono.icns \
  "${OCR_MAC[@]}" "${EXCLUIR[@]}" \
  app.py || fallo "Falló la compilación."
[ -d "$APP" ] || fallo "No se ha generado ${APP}."
PLIST="${APP}/Contents/Info.plist"
plutil -replace CFBundleDisplayName -string "$APP_NOMBRE" "$PLIST"
plutil -replace CFBundleShortVersionString -string "$VERSION" "$PLIST"
plutil -replace CFBundleVersion -string "$VERSION" "$PLIST"
plutil -replace NSHumanReadableCopyright -string "$COPYRIGHT" "$PLIST"
plutil -replace CFBundleGetInfoString -string "${APP_NOMBRE} ${VERSION}. ${COPYRIGHT}" "$PLIST"
plutil -replace CFBundleDevelopmentRegion -string "es" "$PLIST"
plutil -replace LSApplicationCategoryType -string "public.app-category.productivity" "$PLIST"
plutil -replace LSMinimumSystemVersion -string "13.0" "$PLIST"
plutil -replace NSHighResolutionCapable -bool YES "$PLIST"
ok "App generada ($(du -sh "$APP" | cut -f1))"

# -- 6. Firma local ------------------------------------------------------------------------------
paso "Firmando la app en este Mac"
codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || fallo "No se ha podido firmar la app."
xattr -cr "$APP" 2>/dev/null || true
ok "Firma local (ad hoc) aplicada"

# -- 7. Autoprueba y tiempo de arranque -------------------------------------------------------------
paso "Autoprueba de la app compilada"
RESULTADO="build/autoprueba.txt"
"${APP}/Contents/MacOS/${BINARIO}" --selftest "$RESULTADO" >/dev/null 2>&1 || true
sed 's/^/    /' "$RESULTADO" 2>/dev/null || true
grep -q "AUTOPRUEBA SUPERADA" "$RESULTADO" 2>/dev/null \
  || fallo "La autoprueba de la app ha fallado: $(grep -m1 'FALLIDA' "$RESULTADO" 2>/dev/null || echo 'sin respuesta')."
grep -q "OCR de Apple: correcto" "$RESULTADO" || aviso "El OCR de Apple no ha respondido en la autoprueba."
grep -q "Arrastrar y soltar: disponible" "$RESULTADO" || aviso "Arrastrar y soltar no disponible (queda el botón Añadir)."
ARRANQUE="$(APREMIADOR_T0="$(instante)" "${APP}/Contents/MacOS/${BINARIO}" --medir-arranque 2>/dev/null \
            | sed -n 's/^ARRANQUE //p' | tail -1 || true)"
[ -n "$ARRANQUE" ] && ok "Tiempo hasta ver la ventana: ${ARRANQUE} s"
ok "Autoprueba superada"

if [ "$SOLO_COMPILAR" = 1 ]; then
  echo; echo "${VERDE}Listo:${FIN} ${APP}"; creditos
  echo "FIN|OK|${PROYECTO}/${APP}|${AVISOS}" >> "$PROGRESO"
  exit 0
fi

# -- 8. Instalación en Aplicaciones (atómica) -----------------------------------------------------
paso "Instalando en Aplicaciones"
DESTINO="/Applications"
if [ ! -w "$DESTINO" ]; then
  aviso "Sin permiso en /Applications: se instala en ~/Applications."
  DESTINO="$HOME/Applications"; mkdir -p "$DESTINO"
fi
NUEVA_TEMP="${DESTINO}/.${APP_NOMBRE}.instalando.app"
ANTERIOR_TEMP="${DESTINO}/.${APP_NOMBRE}.anterior.app"
rm -rf "$NUEVA_TEMP" "$ANTERIOR_TEMP"
ditto "$APP" "$NUEVA_TEMP" || fallo "No se ha podido copiar la app a ${DESTINO}."
cerrar_app
EN_CAMBIO=1
if [ -d "${DESTINO}/${APP_NOMBRE}.app" ]; then mv "${DESTINO}/${APP_NOMBRE}.app" "$ANTERIOR_TEMP"; fi
mv "$NUEVA_TEMP" "${DESTINO}/${APP_NOMBRE}.app"
EN_CAMBIO=0
NUEVA_TEMP=""
rm -rf "$ANTERIOR_TEMP"
for antigua in "/Applications/${NOMBRE_ANTERIOR}.app" "$HOME/Applications/${NOMBRE_ANTERIOR}.app" \
               "$HOME/Applications/${APP_NOMBRE}.app"; do
  if [ -d "$antigua" ] && [ "$antigua" != "${DESTINO}/${APP_NOMBRE}.app" ]; then
    rm -rf "$antigua" && ok "Eliminada una versión antigua: $antigua"
  fi
done
INSTALADA="${DESTINO}/${APP_NOMBRE}.app"
ok "$INSTALADA (tus ajustes y la clave de OpenRouter se conservan)"

# -- 9. Launchpad, Spotlight e instalador .dmg ---------------------------------------------------------
paso "Registrando en Launchpad y Spotlight y creando el .dmg"
LSREG=/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister
if [ -x "$LSREG" ]; then "$LSREG" -f "$INSTALADA" >/dev/null 2>&1 || true; fi
mdimport "$INSTALADA" >/dev/null 2>&1 || true
touch "$INSTALADA"
DMG="$PROYECTO/${APP_NOMBRE} ${VERSION}.dmg"
ESCENARIO="$(mktemp -d)/${APP_NOMBRE}"
mkdir -p "$ESCENARIO"
ditto "$APP" "$ESCENARIO/${APP_NOMBRE}.app"
ln -s /Applications "$ESCENARIO/Aplicaciones"
rm -f "$DMG"
if hdiutil create -quiet -volname "${APP_NOMBRE} ${VERSION}" -srcfolder "$ESCENARIO" -ov -format UDZO "$DMG"; then
  ok "$(basename "$DMG")"
else
  aviso "No se ha podido crear el .dmg (la app sí está instalada)."
fi
rm -rf "$(dirname "$ESCENARIO")"

# -- 10. MTPLX (opcional) -------------------------------------------------------------------------------
if [ "$MTPLX" = "si" ]; then
  paso "Instalando MTPLX (motor de IA local)"
  # Fuera de la carpeta del proyecto, para que siga funcionando si la borras
  if (unset UV_PYTHON_INSTALL_DIR UV_CACHE_DIR; "$UV" tool install --python 3.12 mtplx >/dev/null 2>&1); then
    ok "MTPLX instalado en ~/.local/bin (arráncalo con: mtplx start)"
  else
    aviso "No se ha podido instalar MTPLX; podrás instalarlo más tarde."
  fi
fi

paso "Instalación terminada"
[ -n "$AVISOS" ] && echo "    Avisos: $AVISOS"
creditos
echo "FIN|OK|${INSTALADA}|${AVISOS}" >> "$PROGRESO"
if [ "$INTERACTIVO" = 1 ]; then
  osascript -e "display notification \"Versión ${VERSION} instalada en Aplicaciones\" with title \"${APP_NOMBRE}\"" \
    >/dev/null 2>&1 || true
  open "$INSTALADA"
fi
