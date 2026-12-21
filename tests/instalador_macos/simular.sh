#!/bin/bash
# Prueba del instalador de macOS (instalar.sh) en Linux o en un Mac sin tocar el sistema.
#
# Se ejecuta el instalar.sh REAL dentro de una carpeta temporal (con su propio HOME y su propia
# carpeta Aplicaciones), sustituyendo solo las herramientas exclusivas de macOS (sw_vers, codesign,
# ditto, hdiutil, osascript, plutil…), la descarga de uv y PyInstaller por simulaciones que dejan
# constancia de lo que reciben. La autoprueba de la app es REAL: la "app" simulada ejecuta app.py
# con el Python del proyecto, así que necesita pantalla (en Linux, Xvfb y DISPLAY).
#
# Uso:  tests/instalador_macos/simular.sh [PYTHON]       (por defecto .venv/bin/python)
# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
set -u
AQUI="$(cd "$(dirname "$0")" && pwd)"
PROYECTO="$(cd "$AQUI/../.." && pwd)"
PYREAL="$(cd "$PROYECTO" && "${1:-.venv/bin/python}" -c 'import sys; print(sys.executable)')"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$PROYECTO/resumidor/__init__.py")"
FALLOS=0

preparar() {  # preparar ESCENARIO -> deja RAIZ, BASE, STUB, REG, HOME listos
  RAIZ="$(mktemp -d "${TMPDIR:-/tmp}/apremiador_sim_XXXX")"
  STUB="$RAIZ/stubs"; REG="$RAIZ/llamadas.log"
  mkdir -p "$STUB" "$RAIZ/home/Applications" "$RAIZ/tmp" "$RAIZ/Applications"
  : > "$REG"
  BASE="$RAIZ/Descargas/El Apremiador ${VERSION} (macOS)"
  mkdir -p "$BASE"
  for f in app.py resumidor herramientas recursos requirements.txt requirements-compilacion.txt \
           requirements-macos.lock pyproject.toml .python-version instalar.sh; do
    cp -R "$PROYECTO/$f" "$BASE/"
  done
  # El simulador solo puede instalar o desinstalar en el HOME temporal.
  sed -i.bak -e 's|"/Applications|"$HOME/sistema/Applications|g' -e 's|^LSREG=.*|LSREG=/inexistente|' \
    -e 's|^UV_SHA256_ARM64=.*|UV_SHA256_ARM64="simulada"|' "$BASE/instalar.sh" || exit 1
  find "$BASE" -name __pycache__ -prune -exec rm -rf {} +
  # Versión anterior instalada: solo debe sustituirse si todo va bien
  mkdir -p "$RAIZ/home/Applications/El Apremiador.app/Contents"
  echo "1.3.0" > "$RAIZ/home/Applications/El Apremiador.app/VERSION_ANTERIOR"

  mk() { printf '#!/bin/bash\n%s\n' "$2" > "$STUB/$1"; chmod +x "$STUB/$1"; }
  mk uname 'case "${1:-}" in -m) echo "${SIM_ARQ:-arm64}";; -s) echo Darwin;; *) /bin/uname "$@";; esac'
  mk sw_vers 'echo 27.1'
  mk sysctl 'case "$2" in hw.memsize) echo 34359738368;; *) echo "Apple M5 (simulado)";; esac'
  mk codesign "echo \"codesign \$*\" >> '$REG'"
  mk xattr "echo \"xattr \$*\" >> '$REG'"
  mk mdimport "echo \"mdimport \$*\" >> '$REG'"
  mk open "echo \"open \$*\" >> '$REG'"
  mk osascript "echo \"osascript \$*\" >> '$REG'"
  mk pgrep 'exit 1'
  mk pkill 'exit 1'
  mk shasum 'if [[ "$3" = */uv.tar.gz ]]; then echo simulada; else /usr/bin/shasum "$@"; fi'
  mk hdiutil "echo \"hdiutil \$*\" >> '$REG'; for a in \"\$@\"; do u=\"\$a\"; done; echo DMG > \"\$u\""
  mk plutil "'$PYREAL' -c 'import plistlib,sys; print(plistlib.load(open(sys.argv[1],\"rb\"))[sys.argv[2]])' \"\${@: -1}\" \"\$2\""
  # ditto: copia, o extrae un ZIP (con --noqtn obligatorio para la app incluida)
  cat > "$STUB/ditto" <<EOF
#!/bin/bash
echo "ditto \$*" >> '$REG'
if [ "\$1" = "-x" ]; then
  [ "\$3" = "--noqtn" ] || { echo "falta --noqtn" >&2; exit 1; }
  '$PYREAL' -m zipfile -e "\$4" "\$5" || exit 1
  find "\$5" -path '*/Contents/MacOS/*' -type f -exec chmod +x {} +
else
  mkdir -p "\$(dirname "\$2")"; cp -R "\$1" "\$2"
fi
EOF
  # curl: comprobación de red y descarga de uv (un uv simulado empaquetado como el real)
  cat > "$STUB/curl" <<EOF
#!/bin/bash
echo "curl \$*" >> '$REG'
[ -n "\${SIM_SIN_RED:-}" ] && exit 6
out=""; prev=""; for a in "\$@"; do [ "\$prev" = "-o" ] && out="\$a"; prev="\$a"; done
if [ -n "\$out" ]; then
  d=\$(mktemp -d); mkdir -p "\$d/uv-aarch64-apple-darwin"
  cp '$STUB/uv_simulado' "\$d/uv-aarch64-apple-darwin/uv"
  tar -czf "\$out" -C "\$d" uv-aarch64-apple-darwin
fi
exit 0
EOF
  # uv simulado: crea un entorno cuyo python delega en el Python real del proyecto y simula
  # PyInstaller fabricando una .app cuyo ejecutable lanza app.py
  cat > "$STUB/uv_simulado" <<EOF
#!/bin/bash
echo "uv \$*" >> '$REG'
case "\$1" in
  --version) echo "uv 0.13.10 (simulado)";;
  python) sleep 1;;
  venv) d="\${@: -1}"; mkdir -p "\$d/bin"; cp '$STUB/python_simulado' "\$d/bin/python"; chmod +x "\$d/bin/python";;
  pip) [[ " \$* " == *" --require-hashes "* ]] || { echo "falta --require-hashes" >&2; exit 1; };;
esac
exit 0
EOF
  cat > "$STUB/python_simulado" <<EOF
#!/bin/bash
if [ "\${1:-}" = "herramientas/compilar.py" ]; then
  echo "compilar.py (simulado)" >> '$REG'
  [ -n "\${SIM_FALLA_COMPILAR:-}" ] && { echo "Error: compilación simulada fallida" >&2; exit 1; }
  app="dist/El Apremiador.app"; rm -rf dist; mkdir -p "\$app/Contents/MacOS"
  '$PYREAL' -c 'import plistlib,sys; plistlib.dump({"CFBundleShortVersionString": sys.argv[2]}, open(sys.argv[1],"wb"))' "\$app/Contents/Info.plist" '$VERSION'
  printf '#!/bin/bash\n[ -n "\${SIM_FALLA_APP:-}" ] && [[ "\$0" = */Applications/* ]] && exit 1\nexec "%s" "%s/app.py" "\$@"\n' '$PYREAL' "\$PWD" > "\$app/Contents/MacOS/El Apremiador"
  chmod +x "\$app/Contents/MacOS/El Apremiador"
  exit 0
fi
exec '$PYREAL' "\$@"
EOF
  chmod +x "$STUB/uv_simulado" "$STUB/python_simulado" "$STUB/ditto" "$STUB/curl"
}

# App ya compilada incluida en el paquete (como la que genera GitHub Actions)
incluir_precompilada() {  # incluir_precompilada VERSION [rota]
  local d; d="$(mktemp -d)"; local app="$d/El Apremiador.app"
  mkdir -p "$app/Contents/MacOS"
  "$PYREAL" -c 'import plistlib,sys; plistlib.dump({"CFBundleShortVersionString": sys.argv[2]}, open(sys.argv[1],"wb"))' "$app/Contents/Info.plist" "$1"
  if [ "${2:-}" = "rota" ]; then
    printf '#!/bin/bash\nexit 3\n' > "$app/Contents/MacOS/El Apremiador"
  else
    printf '#!/bin/bash\nexec "%s" "%s/app.py" "$@"\n' "$PYREAL" "$BASE" > "$app/Contents/MacOS/El Apremiador"
  fi
  chmod +x "$app/Contents/MacOS/El Apremiador"
  mkdir -p "$BASE/app"
  (cd "$d" && "$PYREAL" -m zipfile -c "$BASE/app/El Apremiador.app.zip" "El Apremiador.app")
  rm -rf "$d"
}

ejecutar() {  # ejecutar [opciones de instalar.sh...] -> deja la última línea FIN| en RESULTADO
  PROG="$RAIZ/progreso.txt"; : > "$PROG"
  (cd "$BASE" && HOME="$RAIZ/home" TMPDIR="$RAIZ/tmp" APREMIADOR_PRUEBA_PATH="$STUB" \
     /bin/bash ./instalar.sh --no-interactivo --progreso "$PROG" --registro "$RAIZ/registro.log" "$@" \
     >/dev/null 2>&1)
  CODIGO=$?
  RESULTADO="$(grep '^FIN|' "$PROG" | tail -1)"
}

comprobar() {  # comprobar "descripción" condición...
  local desc="$1"; shift
  if "$@"; then echo "  ✓ $desc"; else echo "  ✗ $desc"; tail -8 "$RAIZ/registro.log"; FALLOS=$((FALLOS + 1)); fi
}
final_ok() { [ "$CODIGO" = 0 ] && [[ "$RESULTADO" == FIN\|OK\|* ]]; }
instalada() { [ -x "$RAIZ/home/Applications/El Apremiador.app/Contents/MacOS/El Apremiador" ]; }
anterior_intacta() { [ -f "$RAIZ/home/Applications/El Apremiador.app/VERSION_ANTERIOR" ]; }
sin_restos() { ! ls -a "$RAIZ/home/Applications" | grep -q '^\.El Apremiador'; }
en_registro() { grep -q -- "$1" "$REG"; }
pasos_coherentes() {  # todos los PASO|n|total van en orden y el último n no supera el total
  "$PYREAL" - "$PROG" <<'PY'
import sys
pasos = [l.split("|") for l in open(sys.argv[1], encoding="utf-8") if l.startswith("PASO|")]
n = [int(p[1]) for p in pasos]; tot = int(pasos[-1][2])
sys.exit(0 if n == list(range(1, len(n) + 1)) and n[-1] == tot else 1)
PY
}
terminar() { rm -rf "$RAIZ"; }

echo "1. Paquete con la app ya compilada (lo normal en un Mac con Apple Silicon)"
preparar; incluir_precompilada "$VERSION"
ejecutar
comprobar "termina bien" final_ok
comprobar "instala la app y retira la anterior" eval 'instalada && ! anterior_intacta'
comprobar "extrae sin cuarentena (--noqtn) y firma ad hoc" eval 'en_registro "ditto -x -k --noqtn" && en_registro "codesign --force --deep --sign -"'
comprobar "no descarga uv ni Python" eval '! en_registro "uv " && ! en_registro "astral-sh"'
comprobar "crea el .dmg y lo anuncia" eval 'en_registro "hdiutil create" && grep -q "^DMG|" "$PROG"'
comprobar "pasos numerados de 1 al total (5)" eval 'pasos_coherentes && grep -q "^PASO|5|5|" "$PROG"'
comprobar "sin carpetas temporales en Aplicaciones" sin_restos
terminar

echo "2. App incluida de otra versión: se compila aquí"
preparar; incluir_precompilada "0.9.9"
ejecutar
comprobar "termina bien" eval '[[ "$RESULTADO" == FIN\|OK\|* ]]'
comprobar "descarga uv, sincroniza con huellas y compila" eval 'en_registro "uv pip sync" && en_registro "compilar.py (simulado)"'
comprobar "avisa de que la app incluida no vale" grep -q "no es la versión" "$PROG"
comprobar "pasos numerados de 1 al total (12)" eval 'pasos_coherentes && grep -q "^PASO|12|12|" "$PROG"'
comprobar "instala la app" instalada
terminar

echo "3. App incluida que no supera la autoprueba: se compila aquí"
preparar; incluir_precompilada "$VERSION" rota
ejecutar
comprobar "termina bien" eval '[[ "$RESULTADO" == FIN\|OK\|* ]]'
comprobar "avisa del fallo de la app incluida" grep -q "no ha superado la autoprueba" "$PROG"
comprobar "instala la compilada" instalada
terminar

echo "4. Sin app incluida, segunda instalación: reutiliza el entorno"
preparar
ejecutar
comprobar "primera instalación correcta" eval '[[ "$RESULTADO" == FIN\|OK\|* ]]'
: > "$REG"; ejecutar
comprobar "segunda instalación correcta" eval '[[ "$RESULTADO" == FIN\|OK\|* ]]'
comprobar "no vuelve a descargar uv ni a instalar librerías" eval '! en_registro "astral-sh" && ! en_registro "uv pip sync"'
terminar

echo "5. La app instalada falla la prueba final: vuelve la versión anterior"
preparar
SIM_FALLA_APP=1 ejecutar --compilar
comprobar "termina con error" eval '[[ "$RESULTADO" == FIN\|ERROR\|* ]]'
comprobar "se llegó a la prueba final" grep -q "Autoprueba: La app instalada" "$RAIZ/registro.log"
comprobar "la versión anterior sigue en su sitio" anterior_intacta
comprobar "sin carpetas temporales en Aplicaciones" sin_restos
terminar

echo "6. Falla la compilación"
preparar
SIM_FALLA_COMPILAR=1 ejecutar
comprobar "termina con error que lo explica" eval '[[ "$RESULTADO" == "FIN|ERROR|Falló la compilación"* ]]'
comprobar "la versión anterior sigue en su sitio" anterior_intacta
terminar

echo "7. Sin Internet y sin app incluida"
preparar
SIM_SIN_RED=1 ejecutar
comprobar "explica que falta la conexión" eval '[[ "$RESULTADO" == "FIN|ERROR|No hay conexión a Internet"* ]]'
comprobar "la versión anterior sigue en su sitio" anterior_intacta
terminar

echo "8. Huella de uv alterada"
preparar
sed -i.bak 's/^UV_SHA256_ARM64=.*/UV_SHA256_ARM64="0000"/' "$BASE/instalar.sh"
ejecutar
comprobar "rechaza la descarga" eval '[[ "$RESULTADO" == "FIN|ERROR|La huella de uv no coincide"* ]]'
comprobar "no deja uv en la carpeta" eval '! [ -e "$BASE/.herramientas/uv-0.13.10/uv" ]'
terminar

echo "9. Cancelación a mitad (botón Detener del asistente)"
preparar; incluir_precompilada "$VERSION"
PROG="$RAIZ/progreso.txt"; : > "$PROG"
(cd "$BASE" && HOME="$RAIZ/home" TMPDIR="$RAIZ/tmp" APREMIADOR_PRUEBA_PATH="$STUB" \
   exec /bin/bash ./instalar.sh --no-interactivo --progreso "$PROG" --registro "$RAIZ/registro.log" >/dev/null 2>&1) &
PID=$!
for _ in $(seq 1 100); do grep -q "^PASO|2|" "$PROG" && break; sleep 0.1; done
kill -TERM "$PID"; wait "$PID"
comprobar "termina como cancelada" grep -q "^FIN|CANCELADO" "$PROG"
comprobar "la versión anterior sigue en su sitio" anterior_intacta
comprobar "suelta el cerrojo" eval '! [ -d "$RAIZ/tmp/es.benalmadena.apremiador.instalando" ]'
terminar

echo "10. Dos instalaciones a la vez"
preparar
mkdir -p "$RAIZ/tmp/es.benalmadena.apremiador.instalando"; sleep 300 & OTRO=$!
echo "$OTRO" > "$RAIZ/tmp/es.benalmadena.apremiador.instalando/pid"
ejecutar
kill "$OTRO" 2>/dev/null
comprobar "la segunda se niega" eval '[[ "$RESULTADO" == "FIN|ERROR|Ya hay otra instalación"* ]]'
terminar

echo "11. Paquete incompleto (archivos sueltos)"
preparar; rm -f "$BASE/requirements-macos.lock"
ejecutar
comprobar "explica que falta un archivo" eval '[[ "$RESULTADO" == "FIN|ERROR|Falta requirements-macos.lock"* ]]'
terminar

echo "12. Desinstalar"
preparar; mkdir -p "$RAIZ/home/Applications/Resumidor Juridico.app"
ejecutar --desinstalar
comprobar "quita la app y la de nombre antiguo" eval '! [ -d "$RAIZ/home/Applications/El Apremiador.app" ] && ! [ -d "$RAIZ/home/Applications/Resumidor Juridico.app" ]'
terminar

echo
if [ "$FALLOS" = 0 ]; then echo "INSTALADOR DE macOS (simulado): todo correcto"; else echo "INSTALADOR DE macOS (simulado): $FALLOS comprobaciones fallidas"; fi
exit "$FALLOS"
