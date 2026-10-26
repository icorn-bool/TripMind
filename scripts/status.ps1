param([switch]$Json)
$ErrorActionPreference = 'Stop'
. "$PSScriptRoot\services.ps1"
$Results = foreach ($Service in $TripMindServices) {
    try {
        $Response = Invoke-WebRequest -Uri $Service.Url -TimeoutSec 30 -UseBasicParsing
        $Body = if ($Service.Name -like '*-api') { $Response.Content | ConvertFrom-Json } else { $null }
        [PSCustomObject]@{ Service=$Service.Name; Reachable=$true; Http=$Response.StatusCode; Url=$Service.Url; Details=$Body }
    } catch {
        [PSCustomObject]@{ Service=$Service.Name; Reachable=$false; Http=$null; Url=$Service.Url; Details=$_.Exception.Message }
    }
}
if ($Json) { $Results | ConvertTo-Json -Depth 8 } else { $Results | Format-Table Service,Reachable,Http,Url -AutoSize }
if ($Results.Where({!$_.Reachable}).Count) { exit 1 }
