$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
if (!(Get-Command docker -ErrorAction SilentlyContinue)) { throw 'Docker Desktop with Compose is required; it is not installed on this machine.' }
& docker compose --env-file "$Root\runtime\infra.env" -f "$Root\deploy\compose.infra.yml" up -d --wait
if ($LASTEXITCODE -ne 0) { throw 'Infrastructure startup failed. Application configuration was preserved.' }
& "$Root\runtime\main312\Scripts\python.exe" "$PSScriptRoot\configure_infra.py"
if ($LASTEXITCODE -ne 0) { throw 'Failed to configure reference app connections.' }
& "$PSScriptRoot\stop.ps1" -Project travel-agent
& "$PSScriptRoot\stop.ps1" -Project tripbreeze
& "$PSScriptRoot\start.ps1" -Project travel-agent
& "$PSScriptRoot\start.ps1" -Project tripbreeze
