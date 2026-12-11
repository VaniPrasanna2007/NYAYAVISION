<#
.SYNOPSIS
    Starts NYAYA VISION (MongoDB check, DB init/seed, FastAPI backend on :8000, React frontend on :5173).
.PARAMETER SmokeTest
    Starts servers, verifies health/UI endpoints, then cleanly shuts down (for CI/deployment verification).
#>
param(
    [switch]$SmokeTest
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$VenvPython = Join-Path $BackendDir ".venv\Scripts\python.exe"

Write-Host "============================================================" -ForegroundColor DarkBlue
Write-Host "  NYAYA VISION - Local Deployment & Demonstration Launcher  " -ForegroundColor Yellow
Write-Host "============================================================" -ForegroundColor DarkBlue

# 1. Check prerequisites (Python & Node)
if (-not (Get-Command python -ErrorAction SilentlyContinue) -and -not (Test-Path $VenvPython)) {
    Write-Error "Python 3.11+ is required on PATH."
}
if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
    Write-Error "Node.js 20+ (and npm) is required on PATH."
}

# 2. Fresh-clone backend .venv + requirements setup
if (-not (Test-Path $VenvPython)) {
    Write-Host "[1/5] Creating Python virtual environment and installing backend requirements..." -ForegroundColor Cyan
    python -m venv (Join-Path $BackendDir ".venv")
    & $VenvPython -m pip install --upgrade pip
    & $VenvPython -m pip install -r (Join-Path $BackendDir "requirements.txt")
} else {
    Write-Host "[1/5] Python virtual environment found at backend\.venv" -ForegroundColor Green
}

# 3. Ensure backend\.env exists (never commit real secrets)
$BackendEnv = Join-Path $BackendDir ".env"
$BackendEnvExample = Join-Path $BackendDir ".env.example"
if (-not (Test-Path $BackendEnv) -and (Test-Path $BackendEnvExample)) {
    Copy-Item $BackendEnvExample $BackendEnv
    Write-Host "[2/5] Created backend\.env from backend\.env.example" -ForegroundColor Cyan
} else {
    Write-Host "[2/5] Using existing backend\.env configuration" -ForegroundColor Green
}

# 4. Ensure frontend dependencies installed
if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "[3/5] Installing frontend npm dependencies..." -ForegroundColor Cyan
    Push-Location $FrontendDir
    npm install
    Pop-Location
} else {
    Write-Host "[3/5] Frontend node_modules found" -ForegroundColor Green
}

# 5. Check / start MongoDB Community Edition on localhost:27017
Write-Host "[4/5] Checking local MongoDB Community Edition (127.0.0.1:27017)..." -ForegroundColor Cyan
$mongoListening = $false
try {
    $tcp = New-Object System.Net.Sockets.TcpClient
    $tcp.Connect("127.0.0.1", 27017)
    $tcp.Close()
    $mongoListening = $true
} catch {
    $mongoSvc = Get-Service -Name "MongoDB" -ErrorAction SilentlyContinue
    if ($mongoSvc -and $mongoSvc.Status -ne "Running") {
        Write-Host "      Attempting to start Windows 'MongoDB' service..." -ForegroundColor Yellow
        try {
            Start-Service -Name "MongoDB"
            Start-Sleep -Seconds 2
            $mongoListening = $true
        } catch {
            Write-Warning "Could not start 'MongoDB' service automatically (may require Administrator terminal)."
        }
    }
}
if (-not $mongoListening) {
    Write-Error "MongoDB is not reachable on 127.0.0.1:27017. Install/start MongoDB Community Edition first (see SETUP.md)."
}

# 6. Run DB initialization, index creation & Legal Metrology rule seeding
Write-Host "[5/5] Initializing MongoDB indexes, local storage, and Legal Metrology rules..." -ForegroundColor Cyan
& $VenvPython (Join-Path $BackendDir "scripts\init_db.py")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $VenvPython (Join-Path $BackendDir "scripts\seed_rules.py")
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$backendProc = $null
$frontendProc = $null

function Stop-NyayaProcesses {
    if ($frontendProc -and -not $frontendProc.HasExited) {
        Stop-Process -Id $frontendProc.Id -Force -ErrorAction SilentlyContinue
        Get-CimInstance Win32_Process -Filter "ParentProcessId=$($frontendProc.Id)" -ErrorAction SilentlyContinue |
            ForEach-Object { Stop-Process -Id $_.ProcessId -Force -ErrorAction SilentlyContinue }
    }
    if ($backendProc -and -not $backendProc.HasExited) {
        Stop-Process -Id $backendProc.Id -Force -ErrorAction SilentlyContinue
    }
}

try {
    Write-Host ""
    Write-Host "Starting FastAPI backend (http://127.0.0.1:8000)..." -ForegroundColor Cyan
    $backendProc = Start-Process -FilePath $VenvPython `
        -ArgumentList "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000" `
        -WorkingDirectory $BackendDir -PassThru -NoNewWindow

    Write-Host "Starting React Vite frontend (http://localhost:5173)..." -ForegroundColor Cyan
    $frontendProc = Start-Process -FilePath "cmd.exe" `
        -ArgumentList "/c", "npm run dev -- --host 127.0.0.1 --port 5173" `
        -WorkingDirectory $FrontendDir -PassThru -NoNewWindow

    $ready = $false
    for ($i = 0; $i -lt 60; $i++) {
        Start-Sleep -Milliseconds 750
        try {
            $h = Invoke-RestMethod -Uri "http://127.0.0.1:8000/api/v1/health" -TimeoutSec 2
            $fe = Invoke-WebRequest -Uri "http://127.0.0.1:5173" -UseBasicParsing -TimeoutSec 2
            if ($h.status -eq "ok" -and $fe.StatusCode -eq 200) {
                $ready = $true
                break
            }
        } catch {
            # still booting
        }
    }

    if (-not $ready) {
        throw "Timed out waiting for NYAYA VISION backend (:8000) or frontend (:5173)."
    }

    Write-Host ""
    Write-Host "============================================================" -ForegroundColor Green
    Write-Host "  NYAYA VISION IS LIVE AND READY                            " -ForegroundColor Green
    Write-Host "============================================================" -ForegroundColor Green
    Write-Host "  Frontend UI : http://localhost:5173"
    Write-Host "  Backend API : http://127.0.0.1:8000/docs"
    Write-Host "  Health URL  : http://127.0.0.1:8000/api/v1/health"
    Write-Host "============================================================" -ForegroundColor Green

    if ($SmokeTest) {
        Write-Host "[SMOKE TEST] Verified backend health & frontend serving; shutting down cleanly." -ForegroundColor Yellow
    } else {
        Write-Host "Press Ctrl+C to stop both Backend and Frontend servers." -ForegroundColor Gray
        while ($true) {
            Start-Sleep -Seconds 2
            if ($backendProc.HasExited -or $frontendProc.HasExited) {
                throw "A server process exited unexpectedly."
            }
        }
    }
} finally {
    Stop-NyayaProcesses
}
