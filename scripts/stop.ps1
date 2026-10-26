param([ValidateSet('all','main','travel-agent','tripbreeze')][string]$Project='all')
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\services.ps1"
$StatePath = Join-Path $TripMindRoot 'runtime\services.json'
if (!(Test-Path -LiteralPath $StatePath)) { Write-Host 'No managed services.'; return }
$State = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
foreach ($Service in $TripMindServices) {
    if ($Project -ne 'all' -and $Service.Env -ne $Project) { continue }
    $Entry = $State.PSObject.Properties[$Service.Name]
    if (!$Entry) { continue }
    $Proc = Get-Process -Id $Entry.Value.Pid -ErrorAction SilentlyContinue
    if ($Proc) {
        if ($Proc.StartTime.ToUniversalTime().Ticks -ne ([datetime]$Entry.Value.Started).ToUniversalTime().Ticks -or $Proc.Path -ne $Entry.Value.Executable) {
            throw "Process identity changed for $($Service.Name); refusing to stop PID $($Proc.Id)."
        }
        & taskkill.exe /PID $Proc.Id /T /F | Out-Host
        if ($LASTEXITCODE -ne 0) { throw "Failed to stop $($Service.Name)" }
    }
    $State.PSObject.Properties.Remove($Service.Name)
}
$State | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $StatePath -Encoding utf8

