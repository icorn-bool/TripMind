param([ValidateSet('all','main','travel-agent','tripbreeze')][string]$Project='all')
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\services.ps1"
$StatePath = Join-Path $TripMindRoot 'runtime\services.json'
$State = @{}
if (Test-Path -LiteralPath $StatePath) {
    $Saved = Get-Content -LiteralPath $StatePath -Raw | ConvertFrom-Json
    foreach ($Entry in $Saved.PSObject.Properties) { $State[$Entry.Name] = $Entry.Value }
}
foreach ($Service in $TripMindServices) {
    if ($Project -ne 'all' -and $Service.Env -ne $Project) { continue }
    $Name = $Service.Name
    $RuntimeName = if ($Service.Env -eq 'main') { 'main312' } else { $Service.Env }
    $Python = Join-Path $TripMindRoot "runtime\$RuntimeName\Scripts\python.exe"
    if (!(Test-Path -LiteralPath $Python)) { throw "Missing environment $Python; run setup.ps1 first." }
    if ($State.ContainsKey($Name)) {
        $Running = Get-Process -Id $State[$Name].Pid -ErrorAction SilentlyContinue
        if ($Running -and $Running.StartTime.ToUniversalTime().Ticks -eq ([datetime]$State[$Name].Started).ToUniversalTime().Ticks) {
            Write-Host "Already running: $Name ($($Running.Id))"
            continue
        }
    }
    $Listener = Get-NetTCPConnection -State Listen -LocalPort $Service.Port -ErrorAction SilentlyContinue
    if ($Listener) { throw "Port $($Service.Port) is occupied; no existing process was stopped." }
    $Runner = Join-Path $PSScriptRoot 'run_service.py'
    $Proc = Start-Process -FilePath $Python -ArgumentList @('-u', ('"' + $Runner + '"'), $Name) -WorkingDirectory $TripMindRoot -WindowStyle Hidden -RedirectStandardOutput "$TripMindRoot\logs\$Name.out.log" -RedirectStandardError "$TripMindRoot\logs\$Name.err.log" -PassThru
    $State[$Name] = @{ Pid=$Proc.Id; Started=$Proc.StartTime.ToUniversalTime().ToString('o'); Executable=$Python }
    $State | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath $StatePath -Encoding utf8
    Write-Host "Started $Name (PID $($Proc.Id)): $($Service.Url)"
    $Ready = $false
    $Deadline = (Get-Date).AddSeconds(45)
    do {
        try {
            $Response = Invoke-WebRequest -Uri $Service.Url -TimeoutSec 2 -UseBasicParsing
            if ($Response.StatusCode -eq 200) { $Ready = $true; break }
        } catch { Start-Sleep -Milliseconds 500 }
    } while ((Get-Date) -lt $Deadline)
    if (!$Ready) { throw "Service $Name did not become reachable within 45 seconds; inspect logs/$Name.err.log." }
}

