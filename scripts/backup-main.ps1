$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$StatePath = Join-Path $Root 'runtime/services.json'
$WasRunning = $false
if (Test-Path -LiteralPath $StatePath) {
    $State = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
    $WasRunning = [bool]($State.PSObject.Properties['main-api'] -or $State.PSObject.Properties['main-web'])
}
try {
    & "$PSScriptRoot\stop.ps1" -Project main
    & "$Root\runtime\main312\Scripts\python.exe" "$PSScriptRoot\backup_main.py"
    if ($LASTEXITCODE -ne 0) { throw 'Main backup failed; inspect local logs.' }
} finally {
    if ($WasRunning) { & "$PSScriptRoot\start.ps1" -Project main }
}
