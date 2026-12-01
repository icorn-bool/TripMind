param()
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Utf8 = [Text.UTF8Encoding]::new($false)
$RootEnv = Join-Path $Root '.env'
$MainDirectory = Join-Path $Root 'repos\travel-planning-agent\aggentic_RAG'
$MainEnv = Join-Path $MainDirectory '.env'
if (!(Test-Path -LiteralPath $RootEnv)) {
    Copy-Item -LiteralPath (Join-Path $Root '.env.example') -Destination $RootEnv
    Write-Host 'Created .env. Fill DEEPSEEK_API_KEY and AMAP_WEB_SERVICE_KEY locally.'
} else { Write-Host 'Kept existing .env.' }
if (!(Test-Path -LiteralPath $MainEnv)) {
    New-Item -ItemType Directory -Path $MainDirectory -Force | Out-Null
    $Bytes = New-Object byte[] 48
    $Generator = [Security.Cryptography.RandomNumberGenerator]::Create()
    try { $Generator.GetBytes($Bytes) } finally { $Generator.Dispose() }
    $Secret = [Convert]::ToBase64String($Bytes)
    $Content = "JWT_SECRET=$Secret`nADMIN_USERS=`nCORS_ORIGINS=http://127.0.0.1:8088,http://localhost:8088`nLANGCHAIN_TRACING_V2=false`n"
    [IO.File]::WriteAllText($MainEnv,$Content,$Utf8)
    Write-Host 'Created private configuration with a persistent random JWT secret.'
} else { Write-Host 'Kept existing main runtime configuration.' }
Write-Host 'Next: download_embeddings.ps1, docker.ps1 build, docker.ps1 start.'
