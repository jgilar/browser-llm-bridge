# 1. Definición de Parámetros y Rutas
param(
    [string]$Url = "" # Captura la URL enviada desde WSL
)

$ProjectDir = $PSScriptRoot
$BravePath = "C:\Program Files\BraveSoftware\Brave-Browser-Beta\Application\brave.exe"

# 2. Levantar el servidor FastAPI en segundo plano
Set-Location $ProjectDir
$ServerProcess = Start-Process -FilePath "uv" -ArgumentList "run", "uvicorn", "src.server:app", "--port", "8000" -PassThru -WindowStyle Hidden

# 3. Ensamblado de Argumentos para Contención Extrema
$braveArgs = @(
    "--disable-background-networking",
    "--disable-logging",
    "--disable-breakpad",
    "--disable-component-update",
    "--disable-features=IsolateOrigins,site-per-process",
    "--disable-background-timer-throttling",
    "--disable-ipc-flooding-protection",
    "--dns-prefetch-disable",
    "--disable-features=NetworkPrediction",
    "--process-per-site",
    "--enable-quic",
    "--renderer-process-limit=4",
    "--enable-low-end-device-mode",
    "--js-flags=`"--max_old_space_size=512`""
)

# INYECCIÓN CRÍTICA: Si se pasa una URL, se añade al final de los argumentos
if ($Url) {
    $braveArgs += $Url
}

# 4. Lanzamiento Asíncrono del Navegador
$BraveProcess = Start-Process -FilePath $BravePath -ArgumentList $braveArgs -PassThru

# 5. Intervención en el Planificador (Scheduler)
# Tu afinidad 61440 mapea los núcleos 12, 13, 14 y 15 ($1111000000000000_2$)
Start-Sleep -Milliseconds 500 
try {
    $BraveProcess.PriorityClass = [System.Diagnostics.ProcessPriorityClass]::BelowNormal
    $BraveProcess.ProcessorAffinity = [intptr]61440 
}
catch {
    Write-Warning "Fallo en inyección de prioridad/afinidad."
}

# 6. Bloqueo de Ejecución
Write-Host "Navegador iniciado con URL: $Url. Esperando cierre..."
$BraveProcess.WaitForExit()

# 7. Cleanup: Destruir el servidor FastAPI y cualquier proceso que haya secuestrado el puerto 8000
Write-Host "Cerrando el servidor FastAPI..."
Stop-Process -Id $ServerProcess.Id -Force -ErrorAction SilentlyContinue

# Buscar de forma agresiva a uvicorn o cualquier proceso ocupando el puerto
$portProc = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue
if ($portProc) {
    Stop-Process -Id $portProc.OwningProcess -Force -ErrorAction SilentlyContinue
}

Write-Host "Entorno limpio. Saliendo."
