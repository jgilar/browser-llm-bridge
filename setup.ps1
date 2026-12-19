<#
.SYNOPSIS
    Instalador de Browser LLM Bridge: prepara dependencias, crea el acceso directo
    y lo fija en la barra de tareas.

.NOTES
    Ejecútalo desde la raíz del proyecto:
        powershell -ExecutionPolicy Bypass -File .\setup.ps1
#>

$ErrorActionPreference = "Stop"

$ProjectDir = $PSScriptRoot
$ShortcutName = "Browser LLM Bridge"
$LauncherPath = Join-Path $ProjectDir "launcher.ps1"

Write-Host "=== Instalador de Browser LLM Bridge ===" -ForegroundColor Cyan
Write-Host "Proyecto: $ProjectDir`n"

# ─────────────────────────────────────────────────────────────
# 0. Verificaciones previas
# ─────────────────────────────────────────────────────────────
if (-not (Test-Path $LauncherPath)) {
    Write-Error "No se encontró launcher.ps1 en $ProjectDir. Ejecuta este script desde la raíz del repo."
    exit 1
}

# Comprobar que Brave Beta está instalado
$BraveCandidates = @(
    "C:\Program Files\BraveSoftware\Brave-Browser-Beta\Application\brave.exe",
    "${env:LOCALAPPDATA}\BraveSoftware\Brave-Browser-Beta\Application\brave.exe"
)
$BravePath = $BraveCandidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if ($BravePath) {
    Write-Host "[OK] Brave Beta encontrado: $BravePath" -ForegroundColor Green
} else {
    Write-Warning "Brave Beta no encontrado en las rutas habituales."
}

# Icono del acceso directo (opcional): guarda un archivo icon.ico en la raíz del proyecto y se usará.
# El repositorio no incluye ninguno; sin él, el acceso directo se crea sin icono propio.
$LocalIco = Join-Path $ProjectDir "icon.ico"
if (Test-Path $LocalIco) {
    $IconLocation = $LocalIco
    Write-Host "[OK] Usando tu icono propio: $LocalIco" -ForegroundColor Green
} else {
    $IconLocation = ""
}

# ─────────────────────────────────────────────────────────────
# 1. Dependencias de Python (uv)
# ─────────────────────────────────────────────────────────────
Write-Host "`n[1/4] Instalando dependencias de Python con uv..." -ForegroundColor Cyan
if (Get-Command uv -ErrorAction SilentlyContinue) {
    & uv sync
    if ($LASTEXITCODE -ne 0) { Write-Warning "uv sync devolvió código $LASTEXITCODE. Revisa la salida." }
    else { Write-Host "[OK] Entorno de Python listo." -ForegroundColor Green }
} else {
    Write-Warning "uv no está instalado. Instálalo con:  winget install astral-sh.uv  y vuelve a ejecutar."
}

# ─────────────────────────────────────────────────────────────
# 2. Userscript (Node + esbuild)
# ─────────────────────────────────────────────────────────────
Write-Host "`n[2/4] Compilando el userscript (Capa 1)..." -ForegroundColor Cyan
if (Get-Command npm -ErrorAction SilentlyContinue) {
    & npm install
    if ($LASTEXITCODE -eq 0) {
        & npm run build
        if ($LASTEXITCODE -eq 0) {
            Write-Host "[OK] Userscript generado en dist\browser_llm_bridge.user.js" -ForegroundColor Green
            Write-Host "     -> Recuerda instalarlo en Tampermonkey (ver README)." -ForegroundColor DarkGray
        } else { Write-Warning "npm run build falló (código $LASTEXITCODE)." }
    } else { Write-Warning "npm install falló (código $LASTEXITCODE)." }
} else {
    Write-Warning "npm/Node.js no está instalado. Instálalo desde https://nodejs.org y ejecuta 'npm run build'."
}

# ─────────────────────────────────────────────────────────────
# 3. Archivo .env
# ─────────────────────────────────────────────────────────────
Write-Host "`n[3/4] Comprobando configuración (.env)..." -ForegroundColor Cyan
$EnvPath = Join-Path $ProjectDir ".env"
$EnvExample = Join-Path $ProjectDir ".env.example"
if (-not (Test-Path $EnvPath)) {
    if (Test-Path $EnvExample) {
        Copy-Item $EnvExample $EnvPath
        Write-Host "[OK] Se creó .env a partir de .env.example." -ForegroundColor Green
        Write-Warning "IMPORTANTE: edita .env y añade tu GEMINI_API_KEY antes de usar la app."
    } else {
        Write-Warning "No existe .env ni .env.example. Crea .env manualmente con tu GEMINI_API_KEY."
    }
} else {
    Write-Host "[OK] Ya existe un .env (no se sobrescribe)." -ForegroundColor Green
}

# ─────────────────────────────────────────────────────────────
# 4. Acceso directo + anclaje a la barra de tareas
# ─────────────────────────────────────────────────────────────
Write-Host "`n[4/4] Creando acceso directo y fijándolo a la barra de tareas..." -ForegroundColor Cyan

# Lo creamos en el menú Inicio (ubicación estable para anclar)
$StartMenuDir = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$ShortcutPath = Join-Path $StartMenuDir "$ShortcutName.lnk"
$DesktopPath  = Join-Path ([Environment]::GetFolderPath("Desktop")) "$ShortcutName.lnk"

$wsh = New-Object -ComObject WScript.Shell
$lnk = $wsh.CreateShortcut($ShortcutPath)
$lnk.TargetPath       = "$env:SystemRoot\System32\wscript.exe"
$lnk.Arguments        = "`"$ProjectDir\launcher.vbs`""
$lnk.WorkingDirectory = $ProjectDir
if ($IconLocation) { $lnk.IconLocation = $IconLocation }
$lnk.Description      = "Lanza Browser LLM Bridge (servidor local + Brave Beta)"
$lnk.Save()
Write-Host "[OK] Acceso directo creado: $ShortcutPath" -ForegroundColor Green

# Copia también al Escritorio para comodidad
Copy-Item $ShortcutPath $DesktopPath -Force
Write-Host "[OK] Copia en el Escritorio: $DesktopPath" -ForegroundColor Green

function Invoke-PinToTaskbar {
    param([string]$Path)

    # Devuelve: 'pinned' (recién anclado), 'already' (ya estaba), 'failed' (no se pudo).
    $folder = Split-Path $Path
    $file   = Split-Path $Path -Leaf

    $shell = New-Object -ComObject Shell.Application
    $item  = $shell.Namespace($folder).ParseName($file)
    if (-not $item) { return 'failed' }

    # Los nombres de los verbos están localizados. Si ya está anclado, en lugar del
    # verbo "Anclar..." aparece "Desanclar..." -> lo tratamos como éxito (idempotencia).
    foreach ($verb in $item.Verbs()) {
        $name = $verb.Name -replace '&', ''
        if ($name -match 'Desanclar de la barra de tareas|Unpin from taskbar') {
            return 'already'
        }
    }
    foreach ($verb in $item.Verbs()) {
        $name = $verb.Name -replace '&', ''
        if ($name -match 'Anclar a la barra de tareas|Pin to taskbar') {
            $verb.DoIt()
            return 'pinned'
        }
    }
    return 'failed'
}

$pinResult = 'failed'
try { $pinResult = Invoke-PinToTaskbar -Path $ShortcutPath } catch { $pinResult = 'failed' }

switch ($pinResult) {
    'pinned'  { Write-Host "[OK] Anclado a la barra de tareas." -ForegroundColor Green }
    'already' { Write-Host "[OK] Ya estaba anclado a la barra de tareas (sin cambios)." -ForegroundColor Green }
    default {
        Write-Warning "No se pudo anclar automáticamente (Windows 10/11 suele bloquear esta acción)."
        Write-Host "     Hazlo a mano: clic derecho sobre '$ShortcutName' en el menú Inicio o el Escritorio" -ForegroundColor Yellow
        Write-Host "     -> 'Anclar a la barra de tareas'." -ForegroundColor Yellow
    }
}

Write-Host "`n=== Instalacion completada ===" -ForegroundColor Cyan
if (-not (Test-Path $EnvPath) -or (Select-String -Path $EnvPath -Pattern '^GEMINI_API_KEY=\s*$' -Quiet)) {
    Write-Host "Pendiente: edita .env y pon tu GEMINI_API_KEY." -ForegroundColor Yellow
}
Write-Host "Ya puedes lanzar Browser LLM Bridge desde la barra de tareas / Escritorio." -ForegroundColor Green
