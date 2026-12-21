# Prueba completa sobre una máquina desechable de GitHub Actions.
# Autor: Fernando Jesús Hernández Ruiz, Técnico de Administración General, Ayuntamiento de Benalmádena.
$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted') {
    throw 'Prueba reservada al equipo temporal de GitHub Actions.'
}
$app = 'El Apremiador'
$destino = Join-Path $env:LOCALAPPDATA "Programs\$app"
$registro = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\ElApremiador'
$menu = Join-Path ([Environment]::GetFolderPath('Programs')) "$app.lnk"
$escritorio = Join-Path ([Environment]::GetFolderPath('Desktop')) "$app.lnk"
function Comprobar-Ausencia {
    foreach ($ruta in @($destino, $registro, $menu, $escritorio)) {
        if (Test-Path -LiteralPath $ruta) { throw "Ya existe $ruta" }
    }
}
Comprobar-Ausencia
$zip = Get-Item 'entrega\*.zip'
Expand-Archive -LiteralPath $zip.FullName -DestinationPath 'prueba de instalación'
$base = Join-Path 'prueba de instalación' $zip.BaseName
$scriptInstalar = Join-Path $base 'instalar.ps1'
$exe = Join-Path $destino "$app.exe"
$version = [Diagnostics.FileVersionInfo]::GetVersionInfo((Resolve-Path "$base\app\$app\$app.exe").Path).ProductVersion
foreach ($fase in @('Instalar','Actualizar')) {
    Write-Host "$fase desde el ZIP"
    & powershell.exe -NoProfile -ExecutionPolicy Bypass -File $scriptInstalar -SinVentana -Escritorio
    if ($LASTEXITCODE) { throw "Error al instalar ($LASTEXITCODE)" }
    foreach ($ruta in @($exe, $menu, $escritorio, "$destino\desinstalar.ps1")) {
        if (-not (Test-Path -LiteralPath $ruta)) { throw "Falta $ruta" }
    }
    $datos = Get-ItemProperty $registro
    if ($datos.DisplayVersion -ne $version -or $datos.UninstallString -notlike '*desinstalar.ps1*') {
        throw 'Registro de desinstalación incorrecto'
    }
    $log = Get-Content -LiteralPath "$env:LOCALAPPDATA\$app\Logs\ultima-instalacion.log" -Encoding UTF8 -Raw
    if ($log -notmatch '\[5/5\]' -or $log -notmatch 'AUTOPRUEBA SUPERADA') { throw 'No se completó el recorrido con la app incluida' }
}
& powershell.exe -NoProfile -ExecutionPolicy Bypass -File $scriptInstalar -Desinstalar
if ($LASTEXITCODE) { throw 'Fallo en la desinstalación' }
Comprobar-Ausencia
