# One-command dev startup for Windows PowerShell: installs deps on first run, then runs API (:8000) + web (:5173).
$ErrorActionPreference = 'Stop'
Set-Location $PSScriptRoot
if (-not (Test-Path backend\.venv)) { python -m venv backend\.venv }
& backend\.venv\Scripts\python.exe -m pip install -q --disable-pip-version-check -r backend\requirements.txt
if (-not (Test-Path frontend\node_modules)) { Push-Location frontend; npm install; Pop-Location }
$api = Start-Process -FilePath "$PSScriptRoot\backend\.venv\Scripts\python.exe" -ArgumentList '-m','uvicorn','app.main:app','--port','8000' `
  -WorkingDirectory "$PSScriptRoot\backend" -NoNewWindow -PassThru
Write-Host "PulsePath -> http://localhost:5173  (API: http://localhost:8000/docs)"
try { Push-Location frontend; npm run dev -- --port 5173 } finally { Pop-Location; Stop-Process -Id $api.Id -Force -ErrorAction SilentlyContinue }
