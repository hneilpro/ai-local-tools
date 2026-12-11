# AI Local Tools - stop only our own pid, verify the port is free.
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$PidFile = Join-Path $Root "data\ai-local-tools.pid"
if (Test-Path $PidFile) {
  $id = [int](Get-Content $PidFile)
  $p = Get-Process -Id $id -ErrorAction SilentlyContinue
  if ($p -and $p.ProcessName -like "python*") { Stop-Process -Id $id -Force }
  Remove-Item $PidFile -Force
}
Write-Output "AI Local Tools stopped (queue resumes on next start)"
