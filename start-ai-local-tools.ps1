# AI Local Tools - on-demand hidden launcher. No autostart, no service, no console popup.
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$Cfg = Join-Path $Root "data\config.local.json"
$Port = 8912
if (Test-Path $Cfg) { $j = Get-Content $Cfg -Raw | ConvertFrom-Json; if ($j.port) { $Port = [int]$j.port } }
try { Invoke-RestMethod "http://127.0.0.1:$Port/api/v1/health" -TimeoutSec 2 | Out-Null; Write-Output "already running on $Port"; exit 0 } catch {}
$Logs = Join-Path $Root "data\_logs"; New-Item -ItemType Directory -Force $Logs | Out-Null
$Py = Join-Path $Root ".venv\Scripts\pythonw.exe"
if (-not (Test-Path $Py)) { $Py = Join-Path $Root ".venv\Scripts\python.exe" }
# pythonw + hidden window = CREATE_NO_WINDOW behaviour; output to _logs
$p = Start-Process $Py -ArgumentList "-m","ai_local_tools.app" -WorkingDirectory $Root -WindowStyle Hidden -PassThru `
  -RedirectStandardOutput (Join-Path $Logs "ai-local-tools.log") -RedirectStandardError (Join-Path $Logs "ai-local-tools.err.log")
$p.Id | Set-Content (Join-Path $Root "data\ai-local-tools.pid")
foreach ($i in 1..30) { try { Invoke-RestMethod "http://127.0.0.1:$Port/api/v1/health" -TimeoutSec 2 | Out-Null; Write-Output "AI Local Tools on http://127.0.0.1:$Port"; exit 0 } catch { Start-Sleep -Milliseconds 500 } }
Write-Error "did not come up; see data\_logs\ai-local-tools.err.log"
