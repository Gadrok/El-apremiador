<#
  El Apremiador · instalador para Windows (sin consola)

  Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General,
         Ayuntamiento de Benalmádena.

  Se abre con doble clic en "Instalar El Apremiador.cmd". Muestra una ventana con barra de
  progreso y hace todo solo, en tu usuario y sin permisos de administrador:

  Si el paquete trae la app ya compilada y comprobada en GitHub (carpeta app\El Apremiador),
  la usa: la desbloquea, la prueba en este equipo y la instala (menos de un minuto, sin
  descargar nada). Si no la trae o no supera la prueba, la compila aquí:
    1. descarga uv (versión fijada y comprobada con su huella SHA-256) y Python 3.15 DENTRO
       de esta carpeta (no toca el Python del sistema);
    2. instala las librerías exactas de requirements-windows.lock, comprobando sus huellas;
    3. prueba el código, compila la app (PyInstaller en modo carpeta, sin UPX) y la prueba.
  En los dos casos:
    - la instala en %LOCALAPPDATA%\Programs\El Apremiador sustituyendo la versión anterior de
      forma atómica, y la vuelve a probar ya instalada (si falla, vuelve la anterior);
    - crea el acceso en el menú Inicio (y en el escritorio, si se pide) y la registra en
      Configuración > Aplicaciones para poder desinstalarla.

  Ajustes y clave de OpenRouter (%APPDATA%\Resumidor Juridico y el Administrador de
  credenciales) no se tocan.
  Registro: %LOCALAPPDATA%\El Apremiador\Logs\ultima-instalacion.log

  Uso avanzado:  instalar.ps1 [-SoloCompilar] [-Compilar] [-SinVentana] [-Escritorio] [-Desinstalar]
     -SoloCompilar  genera la app en dist\ sin instalarla (lo usa GitHub Actions)
     -Compilar      compila aunque el paquete traiga la app ya compilada
#>
[CmdletBinding()]
param(
    [switch]$Trabajador,
    [string]$Progreso,
    [string]$Registro,
    [string]$Cancelar,
    [switch]$SoloCompilar,
    [switch]$Compilar,
    [switch]$SinVentana,
    [switch]$Escritorio,
    [switch]$Desinstalar
)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'   # sin esto Invoke-WebRequest va lentísimo en PowerShell 5.1
Set-StrictMode -Version 2

$PROYECTO = $PSScriptRoot
$YO = $PSCommandPath
$APP = 'El Apremiador'
$AUTOR = 'Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena'
$CLAVE_DESINSTALAR = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ElApremiador'
$DESTINO_BASE = Join-Path $env:LOCALAPPDATA 'Programs'
$DESTINO = Join-Path $DESTINO_BASE $APP
$LOGS = Join-Path $env:LOCALAPPDATA "$APP\Logs"
$ACCESO_MENU = Join-Path ([Environment]::GetFolderPath('Programs')) "$APP.lnk"
$ACCESO_ESCRITORIO = Join-Path ([Environment]::GetFolderPath('Desktop')) "$APP.lnk"
$PRECOMPILADA = Join-Path $PROYECTO "app\$APP"
$INVARIANTE = [Globalization.CultureInfo]::InvariantCulture
# uv fijado a una versión y comprobado con la huella SHA-256 publicada por sus autores
$UV_VERSION = '0.13.10'
$UV_SHA256 = '297b3881fe1adfb922becc2c1613202abb41dc83ea5ff43d472aa087ca1f8683'

function Leer-Version {
    $init = Join-Path $PROYECTO 'resumidor\__init__.py'
    if (-not (Test-Path -LiteralPath $init)) { return '' }
    $m = Select-String -LiteralPath $init -Pattern '__version__\s*=\s*"([^"]+)"' | Select-Object -First 1
    if ($m) { return $m.Matches[0].Groups[1].Value } else { return '' }
}
$VERSION = Leer-Version

# =====================================================================================
#  Desinstalación (también la usa Configuración > Aplicaciones mediante desinstalar.ps1)
# =====================================================================================
function Quitar-Instalacion {
    foreach ($ruta in @($ACCESO_MENU, $ACCESO_ESCRITORIO)) {
        if (Test-Path -LiteralPath $ruta) { Remove-Item -LiteralPath $ruta -Force }
    }
    if (Test-Path $CLAVE_DESINSTALAR) { Remove-Item $CLAVE_DESINSTALAR -Recurse -Force }
    if (Test-Path -LiteralPath $DESTINO) { Remove-Item -LiteralPath $DESTINO -Recurse -Force }
}

# =====================================================================================
#  TRABAJADOR: hace el trabajo en segundo plano y escribe el progreso en un archivo
#  Protocolo (el mismo que en macOS):  PASO|n|total|texto   FIN|OK|ruta|avisos
#                                      FIN|ERROR|mensaje    FIN|CANCELADO
# =====================================================================================
$script:paso = 0
$script:total = 5
$script:avisos = New-Object System.Collections.Generic.List[string]
$script:retirada = $false      # la versión anterior se ha apartado a .anterior
$script:terminada = $false     # la nueva versión ya está completa en su sitio
$script:colocada = $false      # la nueva versión ya se ha movido a su carpeta definitiva

function Limpiar([string]$t) { return (($t -replace '[\r\n|]+', ' ').Trim()) }
function Progreso([string]$linea) {
    if ($Progreso) { [IO.File]::AppendAllText($Progreso, $linea + "`r`n", [Text.Encoding]::UTF8) }
}
function Log([string]$t) {
    if ($Registro) { [IO.File]::AppendAllText($Registro, $t + "`r`n", [Text.Encoding]::UTF8) }
    if ($SinVentana) { Write-Host $t }
}
function Paso([string]$t) {
    $script:paso++
    Progreso "PASO|$($script:paso)|$($script:total)|$t"
    Log ''
    Log ("[{0}/{1}] {2}   ({3:HH:mm:ss})" -f $script:paso, $script:total, $t, (Get-Date))
}
function Ok([string]$t) { Log "    OK  $t" }
function Aviso([string]$t) { Log "    !   $t"; $script:avisos.Add($t) }
function Fallar([string]$t) { throw (New-Object System.ApplicationException $t) }
function Comprobar-Cancelacion {
    if ($Cancelar -and (Test-Path -LiteralPath $Cancelar)) { throw (New-Object System.OperationCanceledException 'cancelado') }
}
function Citar([string]$a) {
    if ($a -eq '') { return '""' }
    if ($a -notmatch '[\s"]') { return $a }
    return '"' + ($a -replace '(\\*)"', '$1$1\"' -replace '(\\+)$', '$1$1') + '"'
}

# Ejecuta un programa sin ventana, guarda su salida en el registro, permite cancelar a mitad
# y devuelve lo que haya escrito en la salida estándar.
function Ejecutar {
    param([string]$Programa, [string[]]$Argumentos, [string]$SiFalla, [switch]$SinComprobar)
    Comprobar-Cancelacion
    $linea = ($Argumentos | ForEach-Object { Citar $_ }) -join ' '
    Log "    > $(Split-Path $Programa -Leaf) $linea"
    $tmp = Join-Path $env:TEMP ('apremiador-' + [guid]::NewGuid().ToString('N'))
    $p = Start-Process -FilePath $Programa -ArgumentList $linea -WorkingDirectory $PROYECTO -NoNewWindow `
        -PassThru -RedirectStandardOutput "$tmp.out" -RedirectStandardError "$tmp.err"
    $null = $p.Handle   # necesario en PowerShell 5.1 para poder leer ExitCode al terminar
    $cancelado = $false
    while (-not $p.WaitForExit(400)) {
        if ($Cancelar -and (Test-Path -LiteralPath $Cancelar)) {
            & taskkill.exe /T /F /PID $p.Id 2>&1 | Out-Null
            $p.WaitForExit()
            $cancelado = $true
            break
        }
    }
    $salida = ''
    $errores = ''
    foreach ($f in @("$tmp.out", "$tmp.err")) {
        if (Test-Path -LiteralPath $f) {
            $texto = [IO.File]::ReadAllText($f)
            if ($f -like '*.out') { $salida = $texto } else { $errores = $texto }
            if ($texto.Trim()) { Log (($texto.TrimEnd() -split "`r?`n" | ForEach-Object { "      $_" }) -join "`r`n") }
            Remove-Item -LiteralPath $f -Force -ErrorAction SilentlyContinue
        }
    }
    if ($cancelado) { throw (New-Object System.OperationCanceledException 'cancelado') }
    if (-not $SinComprobar -and $p.ExitCode -ne 0) {
        Log "    (código de salida $($p.ExitCode))"
        # Se añade el motivo real que da el programa, para no culpar a Internet si no es eso
        $motivo = (($errores + "`n" + $salida) -split "`r?`n" | Where-Object { $_ -match '^\s*(error|.*Error:)' } | Select-Object -Last 1)
        if ($motivo) { Fallar ("$SiFalla (" + (Limpiar $motivo) + ')') } else { Fallar $SiFalla }
    }
    return $salida
}

# Mover o borrar carpetas puede fallar unos segundos si el antivirus está revisando los
# archivos recién copiados: se reintenta antes de rendirse, con el motivo real.
function Reintentar([scriptblock]$accion, [string]$queHace) {
    for ($i = 1; $i -le 15; $i++) {
        try { & $accion; return } catch {
            if ($i -eq 15) { Fallar "No se ha podido $queHace ($($_.Exception.Message)). Cierra El Apremiador y las ventanas del Explorador abiertas en esa carpeta y vuelve a intentarlo." }
            Log "    (intento $i de $queHace fallido: $($_.Exception.Message); reintento)"
            Start-Sleep -Seconds 2
            Comprobar-Cancelacion
        }
    }
}

function Restaurar {
    # Deja el equipo como estaba antes de empezar: nunca una instalación a medias.
    $nueva = "$DESTINO.instalando"
    $anterior = "$DESTINO.anterior"
    try {
        if ($script:retirada -and -not $script:terminada -and (Test-Path -LiteralPath $anterior)) {
            if (Test-Path -LiteralPath $DESTINO) { Remove-Item -LiteralPath $DESTINO -Recurse -Force }
            Move-Item -LiteralPath $anterior -Destination $DESTINO
            Log '    Versión anterior restaurada.'
        } elseif ($script:colocada -and -not $script:terminada -and -not $script:retirada) {
            Quitar-Instalacion   # primera instalación a medias: se retira entera
            Log '    Instalación incompleta retirada.'
        }
        if (Test-Path -LiteralPath $nueva) { Remove-Item -LiteralPath $nueva -Recurse -Force }
    } catch {
        Log "    No se ha podido restaurar del todo: $($_.Exception.Message)"
    }
}

function Crear-Acceso([string]$ruta, [string]$exe) {
    $shell = New-Object -ComObject WScript.Shell
    $acceso = $shell.CreateShortcut($ruta)
    $acceso.TargetPath = $exe
    $acceso.WorkingDirectory = Split-Path $exe
    $acceso.IconLocation = "$exe,0"
    $acceso.Description = "$APP $VERSION. $AUTOR"
    $acceso.Save()
}

function Comprobar-Internet {
    try {
        $r = [Net.WebRequest]::Create('https://github.com')
        $r.Method = 'HEAD'; $r.Timeout = 15000
        $r.GetResponse().Close()
    } catch [Net.WebException] {
        if ($_.Exception.Response) { return }   # el servidor ha respondido: hay conexión
        Fallar 'No hay conexión a Internet (o un proxy la bloquea). La primera compilación necesita descargar Python y las librerías (unos 300 MB).'
    }
}

function Descargar-Uv([string]$carpeta) {
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12
    $url = "https://github.com/astral-sh/uv/releases/download/$UV_VERSION/uv-x86_64-pc-windows-msvc.zip"
    New-Item -ItemType Directory -Force -Path $carpeta | Out-Null
    $zip = Join-Path $carpeta 'uv.zip'
    try { Invoke-WebRequest -UseBasicParsing -Uri $url -OutFile $zip }
    catch { Fallar "No se ha podido descargar uv ($($_.Exception.Message)). Comprueba la conexión a Internet." }
    $obtenido = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
    if ($obtenido -ne $UV_SHA256) {
        Remove-Item -LiteralPath $zip -Force
        Fallar "La huella de uv no coincide ($obtenido): la descarga está incompleta o alterada."
    }
    Expand-Archive -LiteralPath $zip -DestinationPath $carpeta -Force
    Remove-Item -LiteralPath $zip -Force
}

# Ejecuta la autoprueba de una app (o del código) y devuelve el informe; falla si no la supera.
function Autoprobar([string]$Programa, [string[]]$Argumentos, [string]$Informe, [string]$Que) {
    if (Test-Path -LiteralPath $Informe) { Remove-Item -LiteralPath $Informe -Force }
    $null = Ejecutar $Programa ($Argumentos + @('--selftest', $Informe)) '' -SinComprobar
    $texto = if (Test-Path -LiteralPath $Informe) { [IO.File]::ReadAllText($Informe, [Text.Encoding]::UTF8) } else { '' }
    if ($texto) { Log (($texto.TrimEnd() -split "`r?`n" | ForEach-Object { "    $_" }) -join "`r`n") }
    if ($texto -notmatch 'AUTOPRUEBA SUPERADA') {
        $motivo = ($texto -split "`r?`n" | Where-Object { $_ -match 'FALLIDA|Error' } | Select-Object -First 1)
        if (-not $motivo) { $motivo = 'sin respuesta (puede que el antivirus la haya bloqueado)' }
        Fallar "$Que no ha superado la autoprueba: $(Limpiar $motivo)"
    }
    return $texto
}

function Avisos-Autoprueba([string]$texto) {
    if ($texto -notmatch 'Arrastrar y soltar: disponible') { Aviso 'Arrastrar y soltar no está disponible; se pueden añadir documentos con el botón.' }
    if ($texto -match 'OCR: no disponible') {
        Aviso 'Sin OCR: Windows no tiene ningún idioma de reconocimiento de texto ni Tesseract. Los PDF con texto y los Word se leen igual; para escaneados, añade el idioma Español en Configuración > Hora e idioma.'
    } elseif ($texto -match 'OCR de Windows \(([^)]*)\): (.*)') {
        $idioma = $Matches[1]; $veredicto = $Matches[2]
        if ($veredicto -notmatch '^correcto') { Aviso "El OCR de Windows ha devuelto una lectura dudosa en la autoprueba; revisa los escaneados." }
        if ($idioma -notmatch '^es') { Aviso "El OCR de Windows lee en ${idioma}: para leer bien tildes y eñes, añade el idioma Español en Configuración > Hora e idioma > Idioma y región." }
    } elseif ($texto -match 'OCR Tesseract \(eng\)') {
        Aviso 'Tesseract no tiene el idioma español: el OCR funciona, pero leerá peor tildes y eñes.'
    } elseif ($texto -match 'OCR Tesseract.*dudosa') {
        Aviso 'El OCR de Tesseract ha devuelto una lectura dudosa en la autoprueba; revisa los escaneados.'
    }
}

function Medir-Arranque([string]$exe) {
    # Dos aperturas (la primera suele ir más lenta por el antivirus); vale la segunda.
    $archivo = Join-Path $env:TEMP "apremiador-arranque-$PID.txt"
    $segundos = ''
    foreach ($i in 1..2) {
        if (Test-Path -LiteralPath $archivo) { Remove-Item -LiteralPath $archivo -Force }
        $env:APREMIADOR_ARRANQUE_ARCHIVO = $archivo
        $env:APREMIADOR_T0 = ([DateTimeOffset]::UtcNow.ToUnixTimeMilliseconds() / 1000.0).ToString('F3', $INVARIANTE)
        $null = Ejecutar $exe @('--medir-arranque') '' -SinComprobar
        if (Test-Path -LiteralPath $archivo) { $segundos = ([IO.File]::ReadAllText($archivo) -replace 'ARRANQUE', '').Trim() }
    }
    Remove-Item Env:\APREMIADOR_T0, Env:\APREMIADOR_ARRANQUE_ARCHIVO -ErrorAction SilentlyContinue
    Remove-Item -LiteralPath $archivo -Force -ErrorAction SilentlyContinue
    if ($segundos) { Ok "Tiempo hasta ver la ventana: $segundos s" }
}

function Version-Exe([string]$exe) {
    try { return [Diagnostics.FileVersionInfo]::GetVersionInfo($exe).ProductVersion } catch { return '' }
}

# Compila la app en esta carpeta y devuelve la carpeta generada (dist\El Apremiador)
function Compilar-Aqui {
    Comprobar-Internet
    # -- uv dentro de la carpeta ----------------------------------------------------------
    $herramientas = Join-Path $PROYECTO '.herramientas'
    New-Item -ItemType Directory -Force -Path $herramientas | Out-Null
    $env:UV_PYTHON_INSTALL_DIR = Join-Path $herramientas 'python'
    $env:UV_CACHE_DIR = Join-Path $herramientas 'cache'
    # Solo el Python que descarga uv (no se combina con UV_PYTHON_PREFERENCE: uv rechaza las dos)
    $env:UV_MANAGED_PYTHON = '1'
    $env:UV_NO_CONFIG = '1'          # sin ajustes de uv del usuario que cambien lo que se instala
    $env:UV_NO_PROGRESS = '1'
    $env:PYTHONUTF8 = '1'            # salida en UTF-8: las tildes no rompen la autoprueba
    $env:PYTHONIOENCODING = 'utf-8'
    Remove-Item Env:\UV_PYTHON_PREFERENCE -ErrorAction SilentlyContinue
    $carpetaUv = Join-Path $herramientas "uv-$UV_VERSION"
    $UV = Join-Path $carpetaUv 'uv.exe'
    Paso "Descargando uv $UV_VERSION (gestor de Python)"
    if (-not (Test-Path -LiteralPath $UV)) { Descargar-Uv $carpetaUv }
    if (-not (Test-Path -LiteralPath $UV)) { Fallar 'uv no se ha instalado correctamente.' }
    Ok ((Ejecutar $UV @('--version') 'uv no funciona.').Trim())

    # -- Python 3.15 dentro de la carpeta (se reutiliza si no ha cambiado nada) -------------
    $PY_VERSION = ([IO.File]::ReadAllText((Join-Path $PROYECTO '.python-version'))).Trim()
    Paso "Preparando Python $PY_VERSION"
    $venv = Join-Path $PROYECTO '.venv'
    $PY = Join-Path $venv 'Scripts\python.exe'
    $lock = Join-Path $PROYECTO 'requirements-windows.lock'
    $huella = "$PY_VERSION " + (Get-FileHash -LiteralPath $lock -Algorithm SHA256).Hash
    $marca = Join-Path $venv 'apremiador-huella.txt'
    $reutilizar = (Test-Path -LiteralPath $PY) -and (Test-Path -LiteralPath $marca) -and (([IO.File]::ReadAllText($marca)).Trim() -eq $huella)
    if ($reutilizar) {
        Ok 'Se reutiliza el entorno de la instalación anterior (mismo Python y mismas librerías)'
    } else {
        # --no-bin y --no-registry: no deja nada fuera de esta carpeta (ni PATH ni registro de Windows)
        $null = Ejecutar $UV @('python', 'install', '--no-bin', '--no-registry', $PY_VERSION) "No se ha podido descargar Python $PY_VERSION."
        if (Test-Path -LiteralPath $venv) { Reintentar { Remove-Item -LiteralPath $venv -Recurse -Force } 'borrar el entorno anterior' }
        $null = Ejecutar $UV @('venv', '--python', $PY_VERSION, '.venv') 'No se ha podido preparar el entorno de Python.'
    }
    $tk = (Ejecutar $PY @('-c', 'import tkinter; print(tkinter.Tcl().eval(''info patchlevel''))') 'El Python descargado no incluye la interfaz gráfica (Tk).').Trim()
    Ok ("{0} · Tk {1}" -f (Ejecutar $PY @('--version') 'Python no funciona.').Trim(), $tk)

    # -- Librerías exactas, con huellas ---------------------------------------------------
    Paso 'Instalando librerías (versiones exactas y comprobadas)'
    if (-not $reutilizar) {
        $null = Ejecutar $UV @('pip', 'sync', '--python', $PY, '--require-hashes', 'requirements-windows.lock') 'No se han podido instalar las librerías.'
        [IO.File]::WriteAllText($marca, $huella)
    }
    Ok 'Librerías instaladas'

    # -- Autoprueba del código antes de compilar ---------------------------------------------
    Paso 'Probando el código'
    New-Item -ItemType Directory -Force -Path (Join-Path $PROYECTO 'build') | Out-Null
    $null = Autoprobar $PY @('app.py') (Join-Path $env:TEMP "apremiador-autoprueba-codigo-$PID.txt") 'El código'
    Ok 'Código comprobado'

    # -- Compilación (la misma receta que en Mac y en GitHub) --------------------------------
    Paso "Compilando $APP $VERSION (unos minutos)"
    $null = Ejecutar $PY @('herramientas\compilar.py') 'Falló la compilación.'
    $carpeta = Join-Path $PROYECTO "dist\$APP"
    if (-not (Test-Path -LiteralPath (Join-Path $carpeta "$APP.exe"))) { Fallar "No se ha generado $APP.exe." }
    return $carpeta
}

function Instalar {
    Set-Location -LiteralPath $PROYECTO
    $hayPrecompilada = (-not $SoloCompilar) -and (-not $Compilar) -and (Test-Path -LiteralPath (Join-Path $PRECOMPILADA "$APP.exe"))
    $script:total = if ($SoloCompilar) { 7 } elseif ($hayPrecompilada) { 5 } else { 11 }

    # -- Equipo -------------------------------------------------------------------------
    Paso 'Comprobando el equipo'
    if ($PROYECTO -match '\\(Temp|INetCache)\\' -and $PROYECTO -match '\.zip') {
        Fallar 'Estás abriendo el instalador desde dentro del ZIP. Descomprímelo primero (clic derecho > Extraer todo) y abre el instalador desde la carpeta extraída.'
    }
    foreach ($necesario in @('pyproject.toml', 'app.py', 'resumidor\__init__.py', 'requirements-windows.lock', 'herramientas\compilar.py')) {
        if (-not (Test-Path -LiteralPath (Join-Path $PROYECTO $necesario))) {
            Fallar "Falta $necesario. Descomprime el ZIP completo (clic derecho > Extraer todo) y abre el instalador desde la carpeta extraída, sin mover archivos sueltos al Escritorio o a Descargas."
        }
    }
    $so = [Environment]::OSVersion.Version
    if ($so.Major -lt 10 -or $so.Build -lt 17763) { Fallar 'Hace falta Windows 10 (versión 1809) o posterior.' }
    if (-not [Environment]::Is64BitOperatingSystem) { Fallar 'Hace falta Windows de 64 bits.' }
    $arq = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    $libre = try { (New-Object IO.DriveInfo ([IO.Path]::GetPathRoot($PROYECTO))).AvailableFreeSpace } catch { 10GB }
    $minimo = if ($hayPrecompilada) { 1GB } else { 3GB }
    if ($libre -lt $minimo) { Fallar ('Hace falta al menos {0:N0} GB libres en el disco (hay {1:N1} GB).' -f ($minimo / 1GB), ($libre / 1GB)) }
    $nombreSo = try { (Get-CimInstance Win32_OperatingSystem).Caption } catch { 'Windows' }
    Ok ("{0} (compilación {1}) · {2} · {3:N0} GB libres" -f $nombreSo, $so.Build, $arq, ($libre / 1GB))
    Ok "Proyecto en $PROYECTO"
    if ($PROYECTO -match 'OneDrive' -and -not $hayPrecompilada) { Aviso 'La carpeta está dentro de OneDrive: conviene moverla fuera para no sincronizar cerca de 1 GB de herramientas.' }

    $CARPETA = $null
    $informe = Join-Path $env:TEMP "apremiador-autoprueba-$PID.txt"
    if ($hayPrecompilada) {
        # -- App ya compilada y probada en GitHub ---------------------------------------------
        Paso 'Comprobando la app incluida en el paquete'
        # Quita la marca "descargado de Internet" para que SmartScreen no bloquee la app ni sus DLL
        Get-ChildItem -LiteralPath $PRECOMPILADA -Recurse -File | Unblock-File -ErrorAction SilentlyContinue
        $versionApp = Version-Exe (Join-Path $PRECOMPILADA "$APP.exe")
        if (-not $VERSION -or $versionApp -ne $VERSION) {
            Aviso "La app incluida es la versión $versionApp y el código la ${VERSION}: se compila de nuevo."
            $hayPrecompilada = $false
        } else {
            try {
                $texto = Autoprobar (Join-Path $PRECOMPILADA "$APP.exe") @() $informe 'La app incluida'
                Avisos-Autoprueba $texto
                $CARPETA = $PRECOMPILADA
                Ok "App $VERSION comprobada en este equipo"
            } catch [System.ApplicationException] {
                Aviso "$($_.Exception.Message). Se compila en este equipo."
                $hayPrecompilada = $false
            }
        }
        if (-not $hayPrecompilada) { $script:total = 12 }
    }
    if (-not $CARPETA) {
        $CARPETA = @(Compilar-Aqui)[-1]
        Paso 'Autoprueba de la app compilada'
        $texto = Autoprobar (Join-Path $CARPETA "$APP.exe") @() (Join-Path $PROYECTO 'build\autoprueba.txt') 'La app compilada'
        Avisos-Autoprueba $texto
        Medir-Arranque (Join-Path $CARPETA "$APP.exe")
        Ok 'Autoprueba superada'
    }
    $tam = (Get-ChildItem -LiteralPath $CARPETA -Recurse -File | Measure-Object -Property Length -Sum).Sum
    Ok ("Tamaño de la app: {0:N0} MB" -f ($tam / 1MB))

    if ($SoloCompilar) {
        Progreso "FIN|OK|$(Join-Path $CARPETA "$APP.exe")|$(Limpiar ($script:avisos -join ' / '))"
        return
    }

    # -- Instalación atómica ------------------------------------------------------------------
    Paso 'Instalando en Programas'
    Comprobar-Cancelacion
    $abierta = Get-Process -Name $APP -ErrorAction SilentlyContinue |
        Where-Object { try { $_.Path -like "$DESTINO*" } catch { $false } }
    if ($abierta) { Fallar 'El Apremiador está abierto. Ciérralo y vuelve a abrir el instalador.' }
    $nueva = "$DESTINO.instalando"
    $anterior = "$DESTINO.anterior"
    New-Item -ItemType Directory -Force -Path $DESTINO_BASE | Out-Null
    if ((Test-Path -LiteralPath $anterior) -and -not (Test-Path -LiteralPath $DESTINO)) { Move-Item -LiteralPath $anterior -Destination $DESTINO }
    foreach ($d in @($nueva, $anterior)) {
        if (Test-Path -LiteralPath $d) { Reintentar { Remove-Item -LiteralPath $d -Recurse -Force } "borrar $d" }
    }
    Log "    Copiando la app a $nueva"
    Copy-Item -LiteralPath $CARPETA -Destination $nueva -Recurse
    Get-ChildItem -LiteralPath $nueva -Recurse -File | Unblock-File -ErrorAction SilentlyContinue
    # Desinstalador propio dentro de la app (lo usa Configuración > Aplicaciones)
    $qMenu = $ACCESO_MENU -replace "'", "''"; $qEscritorio = $ACCESO_ESCRITORIO -replace "'", "''"; $qDestino = $DESTINO -replace "'", "''"
    $desinstalador = @"
# Desinstalador de $APP. Autor: $AUTOR.
# Tus ajustes y la clave de OpenRouter (%APPDATA%\Resumidor Juridico y el Administrador de credenciales) se conservan.
Add-Type -AssemblyName System.Windows.Forms
`$r = [System.Windows.Forms.MessageBox]::Show('¿Desinstalar ${APP}? Tus ajustes y tu clave de OpenRouter se conservan.', '$APP', 'YesNo', 'Question')
if (`$r -ne 'Yes') { exit 1 }
Set-Location `$env:TEMP
if (Get-Process -Name '$APP' -ErrorAction SilentlyContinue) {
    [System.Windows.Forms.MessageBox]::Show('Guarda el trabajo y cierra $APP antes de desinstalar.', '$APP') | Out-Null
    exit 1
}
foreach (`$ruta in @('$qMenu', '$qEscritorio')) { if (Test-Path -LiteralPath `$ruta) { Remove-Item -LiteralPath `$ruta -Force } }
if (Test-Path '$CLAVE_DESINSTALAR') { Remove-Item '$CLAVE_DESINSTALAR' -Recurse -Force }
Remove-Item -LiteralPath '$qDestino' -Recurse -Force
[System.Windows.Forms.MessageBox]::Show('$APP se ha desinstalado.', '$APP') | Out-Null
"@
    [IO.File]::WriteAllText((Join-Path $nueva 'desinstalar.ps1'), $desinstalador, (New-Object Text.UTF8Encoding $true))
    if (Test-Path -LiteralPath $DESTINO) {
        Log '    Apartando la versión anterior'
        Reintentar { Move-Item -LiteralPath $DESTINO -Destination $anterior } 'apartar la versión anterior'
        $script:retirada = $true
    }
    Log '    Colocando la versión nueva'
    Reintentar { Move-Item -LiteralPath $nueva -Destination $DESTINO } 'colocar la versión nueva'
    $script:colocada = $true
    $EXE_INSTALADO = Join-Path $DESTINO "$APP.exe"
    # Prueba de la app ya instalada: si falla, se vuelve a la versión anterior
    $null = Autoprobar $EXE_INSTALADO @() $informe 'La app instalada'
    Remove-Item -LiteralPath $informe -Force -ErrorAction SilentlyContinue
    Ok "$DESTINO (comprobada; tus ajustes y la clave de OpenRouter se conservan)"

    # -- Menú Inicio, escritorio y Configuración > Aplicaciones ---------------------------------------
    Paso 'Creando accesos y registrando la app'
    Crear-Acceso $ACCESO_MENU $EXE_INSTALADO
    Ok 'Acceso en el menú Inicio (aparece también en la búsqueda de Windows)'
    if ($Escritorio -or (Test-Path -LiteralPath $ACCESO_ESCRITORIO)) { Crear-Acceso $ACCESO_ESCRITORIO $EXE_INSTALADO; Ok 'Acceso en el escritorio' }
    New-Item -Path $CLAVE_DESINSTALAR -Force | Out-Null
    $valores = @{
        DisplayName = $APP; DisplayVersion = $VERSION; DisplayIcon = "$EXE_INSTALADO,0"
        Publisher = $AUTOR; Comments = "Autor: $AUTOR"; InstallLocation = $DESTINO
        InstallDate = (Get-Date -Format 'yyyyMMdd')
        UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$DESTINO\desinstalar.ps1`""
    }
    foreach ($k in $valores.Keys) { New-ItemProperty -Path $CLAVE_DESINSTALAR -Name $k -Value $valores[$k] -PropertyType String -Force | Out-Null }
    foreach ($k in @('NoModify', 'NoRepair')) { New-ItemProperty -Path $CLAVE_DESINSTALAR -Name $k -Value 1 -PropertyType DWord -Force | Out-Null }
    New-ItemProperty -Path $CLAVE_DESINSTALAR -Name 'EstimatedSize' -Value ([int]($tam / 1KB)) -PropertyType DWord -Force | Out-Null
    $script:terminada = $true
    if (Test-Path -LiteralPath $anterior) { Remove-Item -LiteralPath $anterior -Recurse -Force -ErrorAction SilentlyContinue }
    Ok 'Registrada en Configuración > Aplicaciones (desde ahí se desinstala)'

    # -- Paquete con la app compilada aquí (para copiarla a otro equipo) ------------------------------
    if ($CARPETA -ne $PRECOMPILADA) {
        Paso 'Creando el paquete .zip versionado'
        Add-Type -AssemblyName System.IO.Compression.FileSystem
        $zip = Join-Path $PROYECTO "$APP $VERSION (Windows, app).zip"
        if (Test-Path -LiteralPath $zip) { Remove-Item -LiteralPath $zip -Force }
        try { [IO.Compression.ZipFile]::CreateFromDirectory($CARPETA, $zip, [IO.Compression.CompressionLevel]::Optimal, $true) ; Ok (Split-Path $zip -Leaf) }
        catch { Aviso "No se ha podido crear el .zip: $($_.Exception.Message)" }
    }

    Paso 'Instalación terminada'
    if ($script:avisos.Count) { Log ("    Avisos: " + ($script:avisos -join ' / ')) }
    Progreso "FIN|OK|$EXE_INSTALADO|$(Limpiar ($script:avisos -join ' / '))"
}

function Iniciar-Trabajador {
    if (-not $Registro) {
        New-Item -ItemType Directory -Force -Path $LOGS | Out-Null
        $script:Registro = Join-Path $LOGS ('instalacion-{0:yyyyMMdd-HHmmss}.log' -f (Get-Date))
    }
    Log "$APP $VERSION · instalación para Windows · $(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')"
    Log "Autor: $AUTOR"
    Log "PowerShell $($PSVersionTable.PSVersion) · $PROYECTO"
    $codigo = 0
    # Una sola instalación a la vez (dos ventanas abiertas por error se pisarían)
    $mutex = New-Object Threading.Mutex($false, 'Local\ElApremiadorInstalador')
    $tengo = $false
    try {
        try { $tengo = $mutex.WaitOne(0) } catch [Threading.AbandonedMutexException] { $tengo = $true }
        if (-not $tengo) { Fallar 'Ya hay otra instalación de El Apremiador en marcha. Espera a que termine.' }
        $null = Instalar
    } catch [System.OperationCanceledException] {
        $null = Restaurar
        Log ''
        Log 'Instalación cancelada. La versión instalada no se ha modificado.'
        Progreso 'FIN|CANCELADO'
        $codigo = 2
    } catch {
        $e = $_
        $mensaje = if ($e.Exception -is [System.ApplicationException]) { $e.Exception.Message }
                   else { "Error inesperado en la línea $($e.InvocationInfo.ScriptLineNumber): $($e.Exception.Message)" }
        Log ''
        Log "ERROR: $mensaje"
        Log ($e | Out-String)
        Log $e.ScriptStackTrace
        if ($tengo) { $null = Restaurar }
        Progreso "FIN|ERROR|$(Limpiar $mensaje)"
        $codigo = 1
    } finally {
        if ($tengo) { $mutex.ReleaseMutex() }
        $mutex.Dispose()
        try { Copy-Item -LiteralPath $Registro -Destination (Join-Path (Split-Path $Registro) 'ultima-instalacion.log') -Force } catch { }
    }
    return $codigo
}

# =====================================================================================
#  VENTANA: bienvenida, barra de progreso, cancelación, notificación y apertura de la app
# =====================================================================================
function Mostrar-Ventana {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    try {
        Add-Type -Namespace Apremiador -Name Ppp -MemberDefinition '[DllImport("user32.dll")] public static extern bool SetProcessDPIAware();'
        [Apremiador.Ppp]::SetProcessDPIAware() | Out-Null
    } catch { }
    [System.Windows.Forms.Application]::EnableVisualStyles()

    New-Item -ItemType Directory -Force -Path $LOGS | Out-Null
    $marca = ('{0:yyyyMMdd-HHmmss}' -f (Get-Date)) + "-$PID"
    Get-ChildItem -LiteralPath $LOGS -Filter 'instalacion-*.log' -File | Sort-Object LastWriteTime -Descending |
        Select-Object -Skip 9 | Remove-Item -Force -ErrorAction SilentlyContinue
    $estado = @{
        Registro = Join-Path $LOGS "instalacion-$marca.log"
        Progreso = Join-Path $env:TEMP "apremiador-progreso-$marca.txt"
        Cancelar = Join-Path $env:TEMP "apremiador-cancelar-$marca"
        Proceso = $null; Inicio = $null; Fin = $false; Leidas = 0; Exe = ''
    }
    $precompilada = (-not $SoloCompilar) -and (-not $Compilar) -and (Test-Path -LiteralPath (Join-Path $PRECOMPILADA "$APP.exe"))

    $fuente = New-Object System.Drawing.Font('Segoe UI', 9.5)
    $form = New-Object System.Windows.Forms.Form
    $form.Text = "Instalar $APP $VERSION"
    $form.Font = $fuente
    $form.AutoScaleMode = 'Dpi'
    $form.ClientSize = New-Object System.Drawing.Size(560, 330)
    $form.FormBorderStyle = 'FixedDialog'
    $form.MaximizeBox = $false
    $form.StartPosition = 'CenterScreen'
    $icono = Join-Path $PROYECTO 'recursos\instalador.ico'
    if (Test-Path -LiteralPath $icono) { $form.Icon = New-Object System.Drawing.Icon $icono }

    $titulo = New-Object System.Windows.Forms.Label
    $titulo.Text = $APP
    $titulo.Font = New-Object System.Drawing.Font('Segoe UI Semibold', 16)
    $titulo.SetBounds(24, 18, 510, 34)
    $creditos = New-Object System.Windows.Forms.Label
    $creditos.Text = "Versión $VERSION`r`nAutor: Fernando Jesús Hernández Ruiz`r`nTécnico de Administración General, Ayuntamiento de Benalmádena"
    $creditos.ForeColor = [System.Drawing.Color]::DimGray
    $creditos.SetBounds(26, 54, 510, 54)
    $texto = New-Object System.Windows.Forms.Label
    if ($precompilada) {
        $texto.Text = "Se comprobará la app en este equipo y se instalará en tu usuario (sin permisos de administrador). Tarda menos de un minuto y no descarga nada.`r`n`r`nTus ajustes y la clave de OpenRouter se conservan."
    } else {
        $texto.Text = "Se descargará Python 3.15 dentro de esta carpeta, se compilará la app, se comprobará y se instalará en tu usuario (sin permisos de administrador). La primera vez tarda unos minutos; las siguientes, menos.`r`n`r`nTus ajustes y la clave de OpenRouter se conservan."
    }
    $texto.SetBounds(26, 116, 510, 90)
    $casilla = New-Object System.Windows.Forms.CheckBox
    $casilla.Text = 'Crear también un acceso en el escritorio'
    $casilla.Checked = $true
    $casilla.SetBounds(26, 210, 400, 24)
    $barra = New-Object System.Windows.Forms.ProgressBar
    $barra.SetBounds(26, 212, 508, 22)
    $barra.Visible = $false
    $detalle = New-Object System.Windows.Forms.Label
    $detalle.ForeColor = [System.Drawing.Color]::DimGray
    $detalle.SetBounds(26, 240, 508, 22)
    $boton = New-Object System.Windows.Forms.Button
    $boton.Text = 'Instalar'
    $boton.SetBounds(424, 280, 110, 32)
    $secundario = New-Object System.Windows.Forms.Button
    $secundario.Text = 'Cancelar'
    $secundario.SetBounds(304, 280, 110, 32)
    $form.Controls.AddRange(@($titulo, $creditos, $texto, $casilla, $barra, $detalle, $boton, $secundario))
    $form.AcceptButton = $boton

    if ($PROYECTO -match 'OneDrive' -and -not $precompilada) {
        $texto.Text += "`r`nAviso: esta carpeta está en OneDrive; mejor muévela fuera (por ejemplo a C:\ElApremiador)."
    }

    $temporizador = New-Object System.Windows.Forms.Timer
    $temporizador.Interval = 400

    $notificar = {
        param([string]$titular, [string]$mensaje, [string]$tipo)
        try {
            $aviso = New-Object System.Windows.Forms.NotifyIcon
            $aviso.Icon = if ($form.Icon) { $form.Icon } else { [System.Drawing.SystemIcons]::Information }
            $aviso.Visible = $true
            $aviso.ShowBalloonTip(8000, $titular, $mensaje, $tipo)
            $estado.Aviso = $aviso
        } catch { }
    }

    $terminar = {
        param([string]$linea)
        $estado.Fin = $true
        $temporizador.Stop()
        $barra.Style = 'Continuous'
        $secundario.Visible = $false
        $boton.Enabled = $true
        $partes = $linea -split '\|'
        switch ($partes[1]) {
            'OK' {
                $barra.Value = $barra.Maximum
                $estado.Exe = $partes[2]
                $avisos = if ($partes.Count -gt 3) { $partes[3] } else { '' }
                $donde = if ($casilla.Checked) { 'en el menú Inicio y en el escritorio' } else { 'en el menú Inicio' }
                $texto.Text = "Instalación terminada.`r`n`r`n$APP $VERSION está $donde." + $(if ($avisos) { "`r`n`r`nAvisos: $avisos" } else { '' })
                $detalle.Text = ''
                $boton.Text = 'Cerrar'
                & $notificar "$APP $VERSION instalado" 'Ya puedes usarlo desde el menú Inicio.' 'Info'
                if (-not $SoloCompilar -and (Test-Path -LiteralPath $estado.Exe)) { Start-Process -FilePath $estado.Exe }
            }
            'CANCELADO' {
                $texto.Text = 'Instalación cancelada. La versión instalada no se ha modificado.'
                $detalle.Text = ''
                $boton.Text = 'Cerrar'
            }
            default {
                $mensaje = if ($partes.Count -gt 2) { $partes[2] } else { 'El instalador se ha detenido de forma inesperada.' }
                $texto.ForeColor = [System.Drawing.Color]::Firebrick
                $texto.Text = "No se ha podido instalar.`r`n`r`n$mensaje`r`n`r`nLa versión que tenías instalada no se ha modificado."
                $detalle.Text = "Registro: $($estado.Registro)"
                $boton.Text = 'Cerrar'
                $secundario.Text = 'Ver registro'
                $secundario.Visible = $true
                & $notificar "No se ha podido instalar $APP" $mensaje 'Error'
            }
        }
    }

    $temporizador.Add_Tick({
        $lineas = @()
        try {
            if (Test-Path -LiteralPath $estado.Progreso) {
                $fs = [IO.File]::Open($estado.Progreso, 'Open', 'Read', 'ReadWrite')
                $lector = New-Object IO.StreamReader($fs, [Text.Encoding]::UTF8)
                $lineas = @($lector.ReadToEnd() -split "`r?`n" | Where-Object { $_ })
                $lector.Close()
            }
        } catch { return }
        for ($i = $estado.Leidas; $i -lt $lineas.Count; $i++) {
            $l = $lineas[$i]
            if ($l.StartsWith('PASO|')) {
                $p = $l -split '\|', 4
                $barra.Maximum = [int]$p[2] * 10
                $barra.Value = [Math]::Min($barra.Maximum, ([int]$p[1] - 1) * 10)
                $texto.Text = "Paso $($p[1]) de $($p[2]): $($p[3])"
            } elseif ($l.StartsWith('FIN|')) {
                $estado.Leidas = $lineas.Count
                & $terminar $l
                return
            }
        }
        $estado.Leidas = $lineas.Count
        $transcurrido = (Get-Date) - $estado.Inicio
        $detalle.Text = ('Tiempo transcurrido: {0:m\:ss}' -f $transcurrido)
        if ($estado.Proceso.HasExited -and -not $estado.Fin) {
            if (-not $estado.ContainsKey('Salida')) { $estado.Salida = $true; return }
            if (-not $estado.Fin) { & $terminar 'FIN|ERROR|El instalador se ha detenido de forma inesperada.' }
        }
    })

    $empezar = {
        $casilla.Visible = $false
        $barra.Visible = $true
        $boton.Enabled = $false
        $texto.Text = 'Preparando…'
        $estado.Inicio = Get-Date
        $argumentos = "-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File `"$YO`" -Trabajador " +
            "-Progreso `"$($estado.Progreso)`" -Registro `"$($estado.Registro)`" -Cancelar `"$($estado.Cancelar)`""
        if ($casilla.Checked) { $argumentos += ' -Escritorio' }
        if ($SoloCompilar) { $argumentos += ' -SoloCompilar' }
        if ($Compilar) { $argumentos += ' -Compilar' }
        $estado.Proceso = Start-Process -FilePath 'powershell.exe' -ArgumentList $argumentos -WindowStyle Hidden -PassThru
        $temporizador.Start()
    }

    $pedirCancelar = {
        $r = [System.Windows.Forms.MessageBox]::Show($form, '¿Cancelar la instalación? La versión instalada no se modificará.', $APP, 'YesNo', 'Question')
        if ($r -eq 'Yes') {
            New-Item -ItemType File -Force -Path $estado.Cancelar | Out-Null
            $secundario.Enabled = $false
            $texto.Text = 'Cancelando…'
        }
    }

    $boton.Add_Click({
        if ($estado.Proceso -eq $null) {
            $abierta = Get-Process -Name $APP -ErrorAction SilentlyContinue
            if ($abierta -and -not $SoloCompilar) {
                $r = [System.Windows.Forms.MessageBox]::Show($form, "$APP está abierto. ¿Lo cierro para poder actualizarlo?", $APP, 'YesNo', 'Question')
                if ($r -ne 'Yes') { return }
                $abierta | ForEach-Object { $null = $_.CloseMainWindow() }
                Start-Sleep -Seconds 2
                if (Get-Process -Name $APP -ErrorAction SilentlyContinue) { return }
            }
            & $empezar
        } else {
            $form.Close()
        }
    })
    $secundario.Add_Click({
        if ($estado.Proceso -eq $null) { $form.Close() }
        elseif ($estado.Fin) { Start-Process -FilePath 'notepad.exe' -ArgumentList "`"$($estado.Registro)`"" }
        else { & $pedirCancelar }
    })
    $form.Add_FormClosing({
        param($s, $e)
        if ($estado.Proceso -ne $null -and -not $estado.Fin) {
            $e.Cancel = $true
            if (-not (Test-Path -LiteralPath $estado.Cancelar)) { & $pedirCancelar }
        }
    })
    $form.Add_FormClosed({
        if ($estado.ContainsKey('Aviso') -and $estado.Aviso) { $estado.Aviso.Dispose() }
        Remove-Item -LiteralPath $estado.Progreso, $estado.Cancelar -Force -ErrorAction SilentlyContinue
    })

    [void]$form.ShowDialog()
}

# =====================================================================================
if ($Desinstalar) {
    Quitar-Instalacion
    Write-Host "$APP desinstalado. Los ajustes se conservan en %APPDATA%\Resumidor Juridico."
    exit 0
}
if ($Trabajador -or $SinVentana) {
    exit (Iniciar-Trabajador)
}
Mostrar-Ventana
