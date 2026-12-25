<#
.SYNOPSIS
  One launcher for every way of running Agrogami locally.

.EXAMPLE
  .\scripts\run.ps1                      # local: the full local system (see below), opens nothing
  .\scripts\run.ps1 -Open                # same, then opens the UI in the browser
  .\scripts\run.ps1 -Mode demo           # synthetic demo only (Rahim + abstention), API 8000 / UI 8501
  .\scripts\run.ps1 -Mode public -WithTunnel   # public synthetic site (deployment mode) + Cloudflare tunnel
  .\scripts\run.ps1 -Mode recording      # fresh synthetic copy for video recording, API 8100 / UI 8601
  .\scripts\run.ps1 -Stop                # stop the API and UI of the chosen mode (default: local)
  .\scripts\run.ps1 -Stop -Mode all      # stop every Agrogami API/UI port (the tunnel is left alone)
  .\scripts\run.ps1 -DryRun              # print what would run, change nothing

.DESCRIPTION
  local      If the git-ignored private launcher private_data\real_owner\run_owner.ps1 exists, runs it with
             -Serve: it rebuilds the combined local ledger and serves API 8010 / UI 8511. Otherwise falls back
             to the synthetic demo. Private names, identifiers and paths stay in that private file only.
  demo       Synthetic demo database and model (private_data\demo\backend.env) in local demo mode on
             8000/8501. Refuses while a Cloudflare tunnel is running, because the tunnel publishes 8000/8501.
  public     Delegates to scripts\run_public.ps1 (deployment mode, refuses local demo mode). Refuses while
             8000/8501 are already in use, so stale local processes can never end up behind the tunnel.
  recording  Delegates to scripts\run_recording.ps1.
  Every mode builds nothing it does not need: run scripts.build_demo first if private_data\demo is missing.
#>
param(
    [ValidateSet('local', 'demo', 'public', 'recording', 'all')]
    [string]$Mode = 'local',
    [switch]$Stop,
    [switch]$Open,
    [switch]$WithTunnel,
    [switch]$DryRun
)
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot -Parent
Set-Location $root
$python = Join-Path $root '.venv\Scripts\python.exe'
$ownerLauncher = Join-Path $root 'private_data\real_owner\run_owner.ps1'
$demoEnv = Join-Path $root 'private_data\demo\backend.env'
$ports = @{ local = @(8010, 8511); demo = @(8000, 8501); public = @(8000, 8501); recording = @(8100, 8601) }

function Get-Listeners([int[]]$list) {
    @(Get-NetTCPConnection -State Listen -LocalPort $list -ErrorAction SilentlyContinue)
}

function Stop-Ports([int[]]$list) {
    $found = Get-Listeners $list
    if (-not $found) { Write-Host "Nothing listening on $($list -join ', ')."; return }
    foreach ($listener in $found) {
        $process = Get-Process -Id $listener.OwningProcess -ErrorAction SilentlyContinue
        $name = if ($process) { $process.ProcessName } else { '?' }
        if ($DryRun) { Write-Host "[dry run] would stop $name (pid $($listener.OwningProcess)) on port $($listener.LocalPort)"; continue }
        Stop-Process -Id $listener.OwningProcess -Force -Confirm:$false -ErrorAction SilentlyContinue
        Write-Host "Stopped $name (pid $($listener.OwningProcess)) on port $($listener.LocalPort)."
    }
}

function Test-Tunnel {
    [bool](Get-Process -Name cloudflared -ErrorAction SilentlyContinue)
}

function Wait-Ready([int]$apiPort, [int]$uiPort) {
    $checks = @(@("http://127.0.0.1:$apiPort/health", 'API'), @("http://127.0.0.1:$uiPort/_stcore/health", 'UI'))
    foreach ($check in $checks) {
        $ok = $false
        for ($i = 0; $i -lt 60 -and -not $ok; $i++) {
            try { $ok = (Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 $check[0]).StatusCode -eq 200 } catch { Start-Sleep -Seconds 1 }
        }
        if (-not $ok) { throw "$($check[1]) did not become ready on $($check[0]); see its window for the error" }
    }
}

function Start-Servers([int]$apiPort, [int]$uiPort) {
    $api = @('-m', 'uvicorn', 'agrogami.api.app:app', '--host', '127.0.0.1', '--port', "$apiPort", '--no-access-log')
    $ui = @('-m', 'streamlit', 'run', 'src/agrogami/ui/app.py', '--server.address=127.0.0.1', "--server.port=$uiPort",
            '--server.headless=true', '--browser.gatherUsageStats=false')
    if ($DryRun) {
        Write-Host "[dry run] python $($api -join ' ')"
        Write-Host "[dry run] python $($ui -join ' ')"
        return
    }
    Start-Process -FilePath $python -ArgumentList $api
    Start-Process -FilePath $python -ArgumentList $ui
}

function Show-Result([int]$apiPort, [int]$uiPort, [string]$what) {
    if ($DryRun) { return }
    Wait-Ready $apiPort $uiPort
    Write-Host ''
    Write-Host "$what"
    Write-Host "  UI   http://127.0.0.1:$uiPort    (Fairness & Evaluation shows data\evaluation\report.json)"
    Write-Host "  API  http://127.0.0.1:$apiPort   (Swagger /api/docs, project docs /docs)"
    Write-Host "  Stop: .\scripts\run.ps1 -Stop -Mode $Mode"
    if ($Open) { Start-Process "http://127.0.0.1:$uiPort" }
}

if (-not (Test-Path $python)) { throw 'Missing .venv; create it and install the project first (see README)' }

if ($Stop) {
    if ($Mode -eq 'all') { Stop-Ports ($ports.Values | ForEach-Object { $_ } | Sort-Object -Unique) }
    else { Stop-Ports $ports[$Mode] }
    if (($Mode -in 'public', 'all') -and (Test-Tunnel)) {
        Write-Host 'The Cloudflare tunnel is still running; close its window to take the public site offline.'
    }
    exit 0
}
if ($Mode -eq 'all') { throw '-Mode all is only for -Stop' }

if ($Mode -eq 'local') {
    if (Test-Path $ownerLauncher) {
        Write-Host 'Local system: synthetic demo applicants plus the private local applicant (private_data\real_owner).'
        if ($DryRun) { Write-Host "[dry run] & $ownerLauncher -Serve  (rebuilds the combined ledger, serves 8010/8511)"; exit 0 }
        & $ownerLauncher -Serve
        if ($LASTEXITCODE -and $LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
        Show-Result 8010 8511 'Local system is running (localhost only; never tunnel these ports).'
        exit 0
    }
    Write-Host 'No private local launcher found; starting the synthetic demo instead.'
    $Mode = 'demo'
}

if ($Mode -eq 'demo') {
    if (-not (Test-Path $demoEnv)) { throw 'Run .\.venv\Scripts\python.exe -m scripts.build_demo first' }
    if (Test-Tunnel) { throw 'A Cloudflare tunnel is running and publishes 8000/8501; refusing to start the local demo there. Close the tunnel or use -Mode local.' }
    if (Get-Listeners $ports.demo) { throw 'Ports 8000/8501 are in use. Stop them first: .\scripts\run.ps1 -Stop -Mode demo' }
    foreach ($line in Get-Content $demoEnv) {
        if ($line -match '^(AGROGAMI_[A-Z_]+)=(.*)$') { Set-Item -Path ("Env:" + $Matches[1]) -Value $Matches[2] }
    }
    $env:AGROGAMI_LOCAL_DEMO_MODE = 'true'
    $env:AGROGAMI_API_URL = 'http://127.0.0.1:8000'
    $env:AGROGAMI_PUBLIC_API_URL = 'http://127.0.0.1:8000'
    Start-Servers 8000 8501
    Show-Result 8000 8501 'Synthetic demo is running (localhost only).'
    exit 0
}

if ($Mode -eq 'public') {
    if (Get-Listeners $ports.public) {
        throw 'Ports 8000/8501 are already in use; the tunnel would publish whatever holds them. Stop them first: .\scripts\run.ps1 -Stop -Mode public'
    }
    if ($DryRun) { Write-Host "[dry run] & scripts\run_public.ps1 $(if ($WithTunnel) { '-WithTunnel' })"; exit 0 }
    if ($WithTunnel) { & (Join-Path $PSScriptRoot 'run_public.ps1') -WithTunnel } else { & (Join-Path $PSScriptRoot 'run_public.ps1') }
    Show-Result 8000 8501 'Public synthetic site processes are running (deployment mode).'
    exit 0
}

if ($Mode -eq 'recording') {
    if ($DryRun) { Write-Host '[dry run] & scripts\run_recording.ps1'; exit 0 }
    & (Join-Path $PSScriptRoot 'run_recording.ps1')
    Show-Result 8100 8601 'Recording copy is running.'
    exit 0
}
