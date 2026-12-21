#!/bin/bash
# =============================================================================
#  El Apremiador (resumidor jurídico) · instalación para macOS
#
#  Autor: Fernando Jesús Hernández Ruiz
#         Técnico de Administración General
#         Ayuntamiento de Benalmádena
#
#  Lo normal es abrir "Instalar El Apremiador.applescript" y pulsar ▶ (sin Terminal): ese
#  script prepara en este Mac el asistente con barra de progreso, que ejecuta este archivo en
#  segundo plano. También se puede usar desde Terminal:
#     ./instalar.sh                  instalación completa (pregunta por MTPLX)
#     ./instalar.sh --solo-compilar  genera la app en dist/ sin instalarla
#     ./instalar.sh --compilar       compila aquí aunque el paquete traiga la app ya compilada
#     ./instalar.sh --desinstalar    elimina la app (conserva ajustes y clave)
#  Opciones del asistente: --no-interactivo --progreso ARCHIVO --registro ARCHIVO
#                          --mtplx | --sin-mtplx
#
#  Si el paquete trae la app ya compilada y probada en GitHub (app/El Apremiador.app.zip, para
#  Mac con Apple Silicon), la usa: la extrae sin la marca de "descargado de Internet", la firma
#  en este Mac, la prueba y la instala (menos de un minuto, sin descargar nada). Si no la trae,
#  el Mac es Intel o la prueba falla, la compila aquí con lo que descarga dentro de esta carpeta
#  (.herramientas y .venv): uv con versión y huella fijas, Python 3.15 y las librerías exactas de
#  requirements-macos.lock, comprobadas por huella. No usa ni modifica el Python de macOS ni
#  Homebrew. Si algo falla, la versión instalada no se toca y el registro queda en
#  ~/Library/Logs/El Apremiador/.
# =============================================================================

set -Eeuo pipefail
cd "$(dirname "$0")"
PROYECTO="$PWD"
case "${LC_ALL:-${LC_CTYPE:-${LANG:-}}}" in
  *UTF-8*|*utf-8*|*UTF8*|*utf8*) ;;
  *) export LC_CTYPE="es_ES.UTF-8" ;;
esac
# APREMIADOR_PRUEBA_PATH solo lo usa la simulación de tests/instalador_macos (herramientas de macOS simuladas)
export PATH="${APREMIADOR_PRUEBA_PATH:+$APREMIADOR_PRUEBA_PATH:}/usr/bin:/bin:/usr/sbin:/sbin:$PATH"

# -- Datos de la app y créditos ------------------------------------------------
APP_NOMBRE="El Apremiador"
BINARIO="El Apremiador"
NOMBRE_ANTERIOR="Resumidor Juridico"            # nombre de versiones antiguas, que se sustituyen
AUTOR="Fernando Jesús Hernández Ruiz"
CARGO="Técnico de Administración General"
ORGANISMO="Ayuntamiento de Benalmádena"
BUNDLE_ID="es.benalmadena.rrhh.resumidor"        # se mantiene: macOS la reconoce como la misma app
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' resumidor/__init__.py)"
PY_VERSION="$(tr -d '[:space:]' < .python-version)"
LOGS="$HOME/Library/Logs/El Apremiador"
PRECOMPILADA="$PROYECTO/app/${APP_NOMBRE}.app.zip"
# uv fijado a una versión y comprobado con la huella SHA-256 publicada por sus autores
UV_VERSION="0.13.10"
UV_SHA256_ARM64="e419bf07533bdbf48795fc793601c834dd79db57a8c49ce8e25cfe3a8639958d"
UV_SHA256_X86_64="153e03197588204c04fc4c81cc4bafbfa4280222a385e4ee36a87aeec0ae63b4"

INTERACTIVO=1; PROGRESO=""; REGISTRO=""; MTPLX="preguntar"; SOLO_COMPILAR=0; DESINSTALAR=0; FORZAR_COMPILAR=0
while [ $# -gt 0 ]; do
  case "$1" in
    --no-interactivo) INTERACTIVO=0 ;;
    --progreso) PROGRESO="$2"; shift ;;
    --registro) REGISTRO="$2"; shift ;;
    --mtplx) MTPLX="si" ;;
    --sin-mtplx) MTPLX="no" ;;
    --solo-compilar) SOLO_COMPILAR=1 ;;
    --compilar) FORZAR_COMPILAR=1 ;;
    --desinstalar) DESINSTALAR=1 ;;
    -h|--help) sed -n '2,28p' "$0"; exit 0 ;;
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
TOTAL=5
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
DESTINO=""; NUEVA_TEMP=""; ANTERIOR_TEMP=""; COLOCADA=0; TERMINADA=0
CERROJO="${TMPDIR:-/tmp}/es.benalmadena.apremiador.instalando"
restaurar() {
  local instalada="${DESTINO}/${APP_NOMBRE}.app"
  if [ -n "$DESTINO" ] && [ "$TERMINADA" = 0 ]; then
    if [ -n "$ANTERIOR_TEMP" ] && [ -d "$ANTERIOR_TEMP" ]; then
      # Había una versión anterior apartada: se devuelve a su sitio
      if [ "$COLOCADA" = 1 ] || [ ! -d "$instalada" ]; then
        rm -rf "$instalada"
        mv "$ANTERIOR_TEMP" "$instalada" && echo "    (se ha restaurado la versión anterior)"
      fi
    elif [ "$COLOCADA" = 1 ] && [ -d "$instalada" ]; then
      rm -rf "$instalada" && echo "    (se ha retirado la instalación incompleta)"
    fi
  fi
  if [ -n "$NUEVA_TEMP" ] && [ -d "$NUEVA_TEMP" ]; then rm -rf "$NUEVA_TEMP"; fi
}
soltar_cerrojo() { [ -d "$CERROJO" ] && [ "$(cat "$CERROJO/pid" 2>/dev/null)" = "$$" ] && rm -rf "$CERROJO"; return 0; }
fallo() {
  trap - ERR
  restaurar
  soltar_cerrojo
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
  soltar_cerrojo
  echo; echo "Instalación cancelada. La versión instalada no se ha modificado."
  echo "FIN|CANCELADO" >> "$PROGRESO"
  exit 130
}
trap 'fallo "Error inesperado en la línea $LINENO ($BASH_COMMAND)."' ERR
trap cancelado TERM INT
trap soltar_cerrojo EXIT

cerrar_app() {  # no fuerza el cierre si hay trabajo sin guardar
  local nombre patron
  for nombre in "$APP_NOMBRE" "$NOMBRE_ANTERIOR"; do
    # Patrón anclado con "/" delante: no confunde la app con "Instalar El Apremiador.app"
    patron="/${nombre}\.app/Contents/MacOS/"
    for _ in 1 2 3 4 5 6 7 8 9 10; do
      pgrep -f "$patron" >/dev/null 2>&1 || break
      sleep 1
    done
    if pgrep -f "$patron" >/dev/null 2>&1; then fallo "Guarda el trabajo y cierra $nombre antes de continuar."; fi
  done
}
instante() { .venv/bin/python -c 'import time; print(f"{time.time():.4f}")' 2>/dev/null || date +%s; }

# autoprobar BINARIO INFORME "Qué" [argumentos previos...]: falla si no supera la autoprueba
autoprobar() {
  local binario="$1" informe="$2" que="$3"; shift 3
  echo "    Autoprueba: ${que}"
  rm -f "$informe"
  "$binario" "$@" --selftest "$informe" >/dev/null 2>&1 || true
  sed 's/^/    /' "$informe" 2>/dev/null || true
  grep -q "AUTOPRUEBA SUPERADA" "$informe" 2>/dev/null && return 0
  AUTOPRUEBA_MOTIVO="$(grep -m1 'FALLIDA' "$informe" 2>/dev/null || echo 'sin respuesta')"
  return 1
}
avisos_autoprueba() {
  grep -q "OCR de Apple: correcto" "$1" || aviso "El OCR de Apple no ha respondido en la autoprueba (los PDF escaneados podrían no leerse)."
  grep -q "Arrastrar y soltar: disponible" "$1" || aviso "Arrastrar y soltar no disponible (queda el botón Añadir)."
}
version_app() { plutil -extract CFBundleShortVersionString raw -o - "$1/Contents/Info.plist" 2>/dev/null || true; }

descargar_uv() {  # deja uv en .herramientas/uv-VERSION/uv comprobando su huella; si falla, UV_ERROR
  local triple esperado tmp obtenido
  case "$ARQ" in
    arm64) triple="aarch64-apple-darwin"; esperado="$UV_SHA256_ARM64" ;;
    *) triple="x86_64-apple-darwin"; esperado="$UV_SHA256_X86_64" ;;
  esac
  tmp="$(mktemp -d)"
  if ! curl -LsSf --retry 3 -o "$tmp/uv.tar.gz" \
       "https://github.com/astral-sh/uv/releases/download/${UV_VERSION}/uv-${triple}.tar.gz"; then
    rm -rf "$tmp"; UV_ERROR="No se ha podido descargar uv. Comprueba la conexión a Internet."; return 1
  fi
  obtenido="$(shasum -a 256 "$tmp/uv.tar.gz" | cut -d' ' -f1)"
  if [ "$obtenido" != "$esperado" ]; then
    rm -rf "$tmp"; UV_ERROR="La huella de uv no coincide (${obtenido}): la descarga está incompleta o alterada."; return 1
  fi
  mkdir -p "$(dirname "$UV")"
  if ! { tar -xzf "$tmp/uv.tar.gz" -C "$tmp" && mv "$tmp/uv-${triple}/uv" "$UV" && chmod +x "$UV"; }; then
    rm -rf "$tmp"; UV_ERROR="No se ha podido preparar uv."; return 1
  fi
  rm -rf "$tmp"
}
comprobar_internet() {
  curl -sSI --max-time 15 https://github.com >/dev/null 2>&1 \
    || fallo "No hay conexión a Internet (o un proxy la bloquea). Hace falta para $1."
}

# Una sola instalación a la vez (dos asistentes abiertos por error se pisarían)
if ! mkdir "$CERROJO" 2>/dev/null; then
  otro="$(cat "$CERROJO/pid" 2>/dev/null || true)"
  if [ -n "$otro" ] && kill -0 "$otro" 2>/dev/null; then
    echo "FIN|ERROR|Ya hay otra instalación de El Apremiador en marcha. Espera a que termine." >> "$PROGRESO"
    echo "Ya hay otra instalación en marcha (proceso $otro)."; exit 1
  fi
  rm -rf "$CERROJO"; mkdir "$CERROJO"
fi
echo "$$" > "$CERROJO/pid"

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

# -- Equipo ------------------------------------------------------------------------
ARQ="$(uname -m)"
MODO="compilar"
if [ "$SOLO_COMPILAR" = 0 ] && [ "$FORZAR_COMPILAR" = 0 ] && [ -f "$PRECOMPILADA" ] && [ "$ARQ" = "arm64" ]; then
  MODO="precompilada"
fi
calcular_total() {
  if [ "$SOLO_COMPILAR" = 1 ]; then TOTAL=8
  elif [ "$MODO" = "precompilada" ]; then TOTAL=5
  else TOTAL=$(( 11 + ${INTENTO_PRECOMPILADA:-0} )); fi
  [ "$MTPLX" = "si" ] && TOTAL=$((TOTAL + 1))
  return 0
}
calcular_total
paso "Comprobando el equipo"
[ "$(uname -s)" = "Darwin" ] || fallo "Este instalador es para macOS. En Windows usa \"Instalar El Apremiador.cmd\"."
for necesario in app.py resumidor/__init__.py requirements-macos.lock herramientas/compilar.py; do
  [ -f "$necesario" ] || fallo "Falta ${necesario}. Descomprime de nuevo el ZIP completo y abre el instalador desde la carpeta descomprimida."
done
MACOS="$(sw_vers -productVersion)"
MEMORIA_GB=$(( $(sysctl -n hw.memsize) / 1073741824 ))
ok "macOS ${MACOS} · $(sysctl -n machdep.cpu.brand_string 2>/dev/null || echo "$ARQ") · ${MEMORIA_GB} GB"
[ "${MACOS%%.*}" -ge 13 ] || fallo "Hace falta macOS 13 o posterior (este Mac tiene ${MACOS})."
LIBRE_GB=$(( $(df -k "$PROYECTO" | awk 'NR==2 {print $4}') / 1048576 ))
MINIMO_GB=3; [ "$MODO" = "precompilada" ] && MINIMO_GB=1
[ "$LIBRE_GB" -ge "$MINIMO_GB" ] || fallo "Hace falta al menos ${MINIMO_GB} GB libres en el disco (hay ${LIBRE_GB} GB)."


if [ "$MTPLX" = "preguntar" ]; then
  MTPLX="no"
  if [ "$ARQ" = "arm64" ] && ! command -v mtplx >/dev/null 2>&1 && [ ! -x "$HOME/.local/bin/mtplx" ] \
     && preguntar "¿Instalar también MTPLX, el motor de IA local recomendado?"; then
    MTPLX="si"
  fi
  calcular_total
fi
[ "$MODO" = "precompilada" ] && ok "El paquete trae la app ya compilada y probada: no hace falta descargar nada"

export UV_PYTHON_INSTALL_DIR="$PROYECTO/.herramientas/python"
export UV_CACHE_DIR="$PROYECTO/.herramientas/cache"
# Solo el Python que descarga uv (no se combina con UV_PYTHON_PREFERENCE: uv rechaza las dos)
export UV_MANAGED_PYTHON=1
export UV_NO_CONFIG=1          # sin ajustes de uv del usuario que cambien lo que se instala
export UV_NO_PROGRESS=1
export PYTHONUTF8=1 PYTHONIOENCODING=utf-8
unset UV_PYTHON_PREFERENCE
UV="$PROYECTO/.herramientas/uv-${UV_VERSION}/uv"

APP=""
# -- App incluida en el paquete -------------------------------------------------------------
if [ "$MODO" = "precompilada" ]; then
  paso "Preparando la app incluida en el paquete"
  rm -rf build/precompilada && mkdir -p build/precompilada
  # --noqtn: la app extraída no hereda la cuarentena del ZIP descargado; se firma aquí (ad hoc)
  if ditto -x -k --noqtn "$PRECOMPILADA" build/precompilada \
     && [ -d "build/precompilada/${APP_NOMBRE}.app" ]; then
    APP="build/precompilada/${APP_NOMBRE}.app"
    xattr -cr "$APP" 2>/dev/null || true
    codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || true
    if [ "$(version_app "$APP")" != "$VERSION" ]; then
      aviso "La app incluida no es la versión ${VERSION}: se compila de nuevo."; APP=""
    elif ! codesign --verify --deep --strict "$APP" >/dev/null 2>&1; then
      aviso "La firma de la app incluida no es válida: se compila de nuevo."; APP=""
    elif autoprobar "${APP}/Contents/MacOS/${BINARIO}" build/autoprueba.txt "La app incluida"; then
      avisos_autoprueba build/autoprueba.txt
      ok "App ${VERSION} comprobada en este Mac"
    else
      aviso "La app incluida no ha superado la autoprueba (${AUTOPRUEBA_MOTIVO}): se compila de nuevo."; APP=""
    fi
  else
    aviso "No se ha podido extraer la app incluida: se compila de nuevo."; APP=""
  fi
  if [ -z "$APP" ]; then MODO="compilar"; INTENTO_PRECOMPILADA=1; calcular_total; fi
fi

if [ "$MODO" = "compilar" ]; then
  comprobar_internet "descargar Python y las librerías la primera vez (unos 300 MB)"
  # -- uv y Python aislados dentro de la carpeta --------------------------------------------
  paso "Descargando uv ${UV_VERSION} (gestor de Python)"
  [ -x "$UV" ] || descargar_uv || fallo "$UV_ERROR"
  ok "$("$UV" --version)"

  paso "Preparando Python ${PY_VERSION}"
  HUELLA="${PY_VERSION} $(shasum -a 256 requirements-macos.lock | cut -d' ' -f1)"
  MARCA=".venv/apremiador-huella.txt"
  REUTILIZAR=0
  if [ -x .venv/bin/python ] && [ "$(cat "$MARCA" 2>/dev/null)" = "$HUELLA" ]; then
    REUTILIZAR=1
    ok "Se reutiliza el entorno de la instalación anterior (mismo Python y mismas librerías)"
  else
    "$UV" python install --no-bin "$PY_VERSION" >/dev/null \
      || fallo "No se ha podido descargar Python ${PY_VERSION}. Comprueba la conexión a Internet."
    rm -rf .venv
    "$UV" venv --python "$PY_VERSION" .venv >/dev/null || fallo "No se ha podido preparar el entorno de Python."
  fi
  .venv/bin/python -c "import tkinter; tkinter.Tcl().eval('info patchlevel')" \
    || fallo "El Python descargado no incluye la interfaz gráfica (Tk)."
  ok "$(.venv/bin/python --version) · Tk $(.venv/bin/python -c 'import tkinter; print(tkinter.Tcl().eval("info patchlevel"))')"

  # -- Librerías exactas, con huellas -----------------------------------------------------------
  paso "Instalando librerías (versiones exactas y comprobadas)"
  if [ "$REUTILIZAR" = 0 ]; then
    "$UV" pip sync --quiet --python .venv/bin/python --require-hashes requirements-macos.lock \
      || fallo "No se han podido instalar las librerías (detalle en el registro)."
    echo "$HUELLA" > "$MARCA"
  fi
  ok "Librerías instaladas"

  # -- Autoprueba del código antes de compilar ----------------------------------------------------
  paso "Probando el código"
  mkdir -p build
  autoprobar .venv/bin/python build/autoprueba-codigo.txt "El código" app.py \
    || fallo "El código no ha superado la autoprueba: ${AUTOPRUEBA_MOTIVO}."
  ok "Código comprobado"

  # -- Compilación (la misma receta que en Windows y en GitHub) ---------------------------------
  paso "Compilando ${APP_NOMBRE} ${VERSION} (unos minutos)"
  .venv/bin/python herramientas/compilar.py || fallo "Falló la compilación (detalle en el registro)."
  APP="dist/${APP_NOMBRE}.app"
  [ -d "$APP" ] || fallo "No se ha generado ${APP}."
  ok "App generada ($(du -sh "$APP" | cut -f1))"

  # -- Firma local -----------------------------------------------------------------------------
  paso "Firmando la app en este Mac"
  xattr -cr "$APP" 2>/dev/null || true
  codesign --force --deep --sign - "$APP" >/dev/null 2>&1 || fallo "No se ha podido firmar la app."
  codesign --verify --deep --strict "$APP" >/dev/null 2>&1 || fallo "La firma de la app no es válida."
  ok "Firma local (ad hoc) aplicada y verificada"

  # -- Autoprueba y tiempo de arranque -------------------------------------------------------------
  paso "Autoprueba de la app compilada"
  autoprobar "${APP}/Contents/MacOS/${BINARIO}" build/autoprueba.txt "La app compilada" \
    || fallo "La autoprueba de la app ha fallado: ${AUTOPRUEBA_MOTIVO}."
  avisos_autoprueba build/autoprueba.txt
  ARRANQUE="$(APREMIADOR_T0="$(instante)" "${APP}/Contents/MacOS/${BINARIO}" --medir-arranque 2>/dev/null \
              | sed -n 's/^ARRANQUE //p' | tail -1 || true)"
  [ -n "$ARRANQUE" ] && ok "Tiempo hasta ver la ventana: ${ARRANQUE} s"
  ok "Autoprueba superada"
fi

if [ "$SOLO_COMPILAR" = 1 ]; then
  echo; echo "${VERDE}Listo:${FIN} ${APP}"; creditos
  echo "FIN|OK|${PROYECTO}/${APP}|${AVISOS}" >> "$PROGRESO"
  exit 0
fi

# -- Instalación en Aplicaciones (atómica, con prueba final) -------------------------------------------
paso "Instalando en Aplicaciones"
DESTINO="/Applications"
if [ ! -w "$DESTINO" ]; then
  aviso "Sin permiso en /Applications: se instala en ~/Applications."
  DESTINO="$HOME/Applications"; mkdir -p "$DESTINO"
fi
INSTALADA="${DESTINO}/${APP_NOMBRE}.app"
NUEVA_TEMP="${DESTINO}/.${APP_NOMBRE}.instalando.app"
ANTERIOR_TEMP="${DESTINO}/.${APP_NOMBRE}.anterior.app"
if [ -d "$ANTERIOR_TEMP" ] && [ ! -d "$INSTALADA" ]; then mv "$ANTERIOR_TEMP" "$INSTALADA"; fi
rm -rf "$NUEVA_TEMP" "$ANTERIOR_TEMP"
ditto "$APP" "$NUEVA_TEMP" || fallo "No se ha podido copiar la app a ${DESTINO}."
cerrar_app
if [ -d "$INSTALADA" ]; then mv "$INSTALADA" "$ANTERIOR_TEMP"; fi
mv "$NUEVA_TEMP" "$INSTALADA"
COLOCADA=1
NUEVA_TEMP=""
autoprobar "${INSTALADA}/Contents/MacOS/${BINARIO}" build/autoprueba-instalada.txt "La app instalada" \
  || fallo "La app instalada no ha superado la comprobación final (${AUTOPRUEBA_MOTIVO})."
TERMINADA=1
rm -rf "$ANTERIOR_TEMP"
for antigua in "/Applications/${NOMBRE_ANTERIOR}.app" "$HOME/Applications/${NOMBRE_ANTERIOR}.app" \
               "$HOME/Applications/${APP_NOMBRE}.app"; do
  if [ -d "$antigua" ] && [ "$antigua" != "$INSTALADA" ]; then
    rm -rf "$antigua" && ok "Eliminada una versión antigua: $antigua"
  fi
done
ok "$INSTALADA (comprobada; tus ajustes y la clave de OpenRouter se conservan)"

# -- Launchpad, Spotlight e instalador .dmg ---------------------------------------------------------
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
cat > "$ESCENARIO/LEEME.txt" <<EOF
${APP_NOMBRE} ${VERSION}

Para instalarla en este Mac, arrastra "${APP_NOMBRE}" a la carpeta Aplicaciones.

Esta copia está firmada en el Mac donde se generó (firma local, sin notarizar por Apple).
Si la envías a otro equipo, macOS puede bloquear la apertura. En ese caso,
en el otro Mac usa el instalador del paquete ("Instalar El Apremiador.applescript").

Tus ajustes y la clave de OpenRouter no están en esta copia: se guardan en cada Mac.

Autor: ${AUTOR}, ${CARGO}, ${ORGANISMO}.
EOF
rm -f "$DMG"
if hdiutil create -quiet -volname "${APP_NOMBRE} ${VERSION}" -srcfolder "$ESCENARIO" -ov -format UDZO "$DMG"; then
  ok "$(basename "$DMG")"
  echo "DMG|$DMG" >> "$PROGRESO"
else
  aviso "No se ha podido crear el .dmg (la app sí está instalada)."
fi
rm -rf "$(dirname "$ESCENARIO")"

# -- MTPLX (opcional) -------------------------------------------------------------------------------
if [ "$MTPLX" = "si" ]; then
  paso "Instalando MTPLX (motor de IA local)"
  if curl -sSI --max-time 15 https://github.com >/dev/null 2>&1 && { [ -x "$UV" ] || descargar_uv; }; then
    # Fuera de la carpeta del proyecto, para que siga funcionando si la borras
    if (unset UV_PYTHON_INSTALL_DIR UV_CACHE_DIR UV_MANAGED_PYTHON; "$UV" tool install --python 3.12 mtplx >/dev/null 2>&1); then
      ok "MTPLX instalado en ~/.local/bin (arráncalo con: mtplx start)"
    else
      aviso "No se ha podido instalar MTPLX; podrás instalarlo más tarde."
    fi
  else
    aviso "Sin conexión a Internet: MTPLX no se ha instalado; podrás instalarlo más tarde."
  fi
fi

paso "Instalación terminada"
[ -n "$AVISOS" ] && echo "    Avisos: $AVISOS"
creditos
echo "FIN|OK|${INSTALADA}|${AVISOS}" >> "$PROGRESO"
if [ "$INTERACTIVO" = 1 ] && [ "$PROGRESO" = "/dev/null" ]; then
  osascript -e "display notification \"Versión ${VERSION} instalada en Aplicaciones\" with title \"${APP_NOMBRE}\"" \
    >/dev/null 2>&1 || true
  open "$INSTALADA"
fi
