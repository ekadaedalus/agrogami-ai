$ErrorActionPreference = 'Stop'
Set-Location (Split-Path $PSScriptRoot -Parent)
# Serve the SYNTHETIC scored demo built by scripts/build_demo.py. The demo database and model
# settings apply to this API process only; .env stays unchanged (secrets/tokens still come from it).
$demoEnv = 'private_data\demo\backend.env'
if (-not (Test-Path $demoEnv)) { throw 'Run .\.venv\Scripts\python.exe -m scripts.build_demo first' }
foreach ($line in Get-Content $demoEnv) {
    if ($line -match '^(AGROGAMI_[A-Z_]+)=(.*)$') { Set-Item -Path ("Env:" + $Matches[1]) -Value $Matches[2] }
}
$python = '.\.venv\Scripts\python.exe'
# Prism runs beside the API on 127.0.0.1:8001, with the same database. The officer chat reads records through it.
$env:AGROGAMI_MCP_ENABLED = 'true'
$prism = $null
function Start-Prism { Start-Process $python -ArgumentList '-m', 'agrogami.mcp.server' -NoNewWindow -PassThru }
function Stop-Tree($started) {
    # cmd hides the message for a process that is already gone. /T: the .venv python starts a second process.
    if ($started -and -not $started.HasExited) {
        cmd /c "taskkill /PID $($started.Id) /T /F >nul 2>&1"
        $started.WaitForExit()
    }
}
$api = '-m', 'uvicorn', 'agrogami.api.app:app', '--host', '127.0.0.1', '--port', '8000', '--no-access-log'
if ($env:UVICORN_RELOAD -ne 'true') {
    try {
        $prism = Start-Prism
        & $python @api
        $code = $LASTEXITCODE
    } finally { Stop-Tree $prism }
    exit $code
}
# UVICORN_RELOAD=true: restart the API when a .py file in src changes. Uvicorn's own reload restarts with Ctrl+C, which
# often never arrives on Windows, and old code keeps being served. So this script stops and starts the process itself.
Get-ChildItem Env:UVICORN_* | Remove-Item
function Get-SourceStamp {
    (Get-ChildItem src -Recurse -Filter *.py -File | ForEach-Object { $_.FullName + $_.LastWriteTimeUtc.Ticks }) -join '|'
}
$process = $null
try {
    while ($true) {
        $seen = Get-SourceStamp
        $process = Start-Process $python -ArgumentList $api -NoNewWindow -PassThru
        $prism = Start-Prism
        # If the API stops by itself, for example on a typing mistake, wait for the next change.
        do { Start-Sleep 1 } while ((Get-SourceStamp) -eq $seen)
        Start-Sleep 1  # let a group of edits finish
        Write-Host 'A file in src changed. Restarting the API and Prism.'
        Stop-Tree $process
        Stop-Tree $prism
    }
} finally {
    Stop-Tree $process
    Stop-Tree $prism
}
