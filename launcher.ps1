# 1. Definicion de Parametros y Rutas
param(
    [string]$Url = "" # Captura la URL enviada desde WSL
)

$ProjectDir = $PSScriptRoot
$BravePath = "C:\Program Files\BraveSoftware\Brave-Browser-Beta\Application\brave.exe"

# 2. Levantar el servidor FastAPI en segundo plano
Set-Location $ProjectDir
$ServerProcess = Start-Process -FilePath "uv" -ArgumentList "run", "uvicorn", "src.server:app", "--port", "8000" -PassThru -WindowStyle Hidden

# 3. Ensamblado de Argumentos para Contencion Extrema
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

# INYECCION CRITICA: Si se pasa una URL, se anade al final de los argumentos
if ($Url) {
    $braveArgs += $Url
}

# 4. Lanzamiento Asincrono del Navegador
$BraveProcess = Start-Process -FilePath $BravePath -ArgumentList $braveArgs -PassThru

# 5. Intervencion en el Planificador (Scheduler)
# Afinidad: los 4 ultimos nucleos logicos disponibles (equivale a 61440 = nucleos 12-15 en CPUs de 16 hilos)
Start-Sleep -Milliseconds 500

if ($BraveProcess.HasExited) {
    Write-Warning "El proceso inicial de Brave se cerro al instante (Brave ya estaba abierto: handoff a la instancia existente). No se aplica prioridad/afinidad."
} else {
    try {
        $n    = [Environment]::ProcessorCount
        $take = [Math]::Min(4, $n)
        $mask = [long]0
        for ($i = $n - $take; $i -lt $n; $i++) { $mask = $mask -bor ([long]1 -shl $i) }

        $BraveProcess.PriorityClass     = [System.Diagnostics.ProcessPriorityClass]::BelowNormal
        $BraveProcess.ProcessorAffinity = [intptr]$mask
        Write-Host "Prioridad BelowNormal y afinidad aplicadas (mascara $mask, $n nucleos logicos detectados)."
    }
    catch {
        Write-Warning "Fallo en inyeccion de prioridad/afinidad: $($_.Exception.Message)"
    }
}

# 6. Bloqueo de Ejecucion
if ($Url) { Write-Host "Navegador iniciado con URL: $Url. Esperando cierre..." }
else      { Write-Host "Navegador iniciado. Esperando cierre..." }

if (-not $BraveProcess.HasExited) { $BraveProcess.WaitForExit() }

# Si hubo handoff (Brave ya estaba abierto), el proceso lanzado muere al instante:
# esperamos a que se cierren TODAS las instancias de Brave Beta antes de apagar el servidor.
while (Get-Process -Name "brave" -ErrorAction SilentlyContinue | Where-Object { $_.Path -eq $BravePath }) {
    Start-Sleep -Seconds 2
}

# 7. Cleanup: Destruir el servidor FastAPI y cualquier proceso que haya secuestrado el puerto 8000
Write-Host "Cerrando el servidor FastAPI..."
Stop-Process -Id $ServerProcess.Id -Force -ErrorAction SilentlyContinue

# Buscar de forma agresiva a uvicorn o cualquier proceso ocupando el puerto
$portProc = Get-NetTCPConnection -LocalPort 8000 -ErrorAction SilentlyContinue
if ($portProc) {
    Stop-Process -Id $portProc.OwningProcess -Force -ErrorAction SilentlyContinue
}

Write-Host "Entorno limpio. Saliendo."
