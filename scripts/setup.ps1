param([string]$BootstrapPython = "$env:USERPROFILE\.cache\codex-runtimes\codex-primary-runtime\dependencies\python\python.exe")
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
function Invoke-Checked {
    param([string]$Exe, [string[]]$Arguments)
    & $Exe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Command failed ($LASTEXITCODE): $Exe" }
}
foreach ($Dir in @('repos','runtime','logs')) { New-Item -ItemType Directory -Path "$Root\$Dir" -Force | Out-Null }
$Uv = "$Root\runtime\bootstrap\Scripts\uv.exe"
if (!(Test-Path -LiteralPath $Uv)) {
    if (!(Test-Path -LiteralPath $BootstrapPython)) { throw 'Pass -BootstrapPython with a working Python 3.11+ executable.' }
    Invoke-Checked $BootstrapPython @('-m','venv',"$Root\runtime\bootstrap")
    Invoke-Checked "$Root\runtime\bootstrap\Scripts\python.exe" @('-m','pip','install','uv==0.13.5')
}
$env:UV_CACHE_DIR = "$Root\runtime\uv-cache"
$env:UV_PYTHON_INSTALL_DIR = "$Root\runtime\python"
$env:npm_config_cache = "$Root\runtime\npm-cache"
if (Test-Path -LiteralPath "$Root\runtime\services.json") { & "$PSScriptRoot\stop.ps1" }
Invoke-Checked $Uv @('python','install','3.12.15','3.11.17','3.13.17','--no-bin')
$Lock = Get-Content -LiteralPath "$Root\repos.lock.json" -Raw | ConvertFrom-Json
foreach ($Repo in $Lock.repositories) {
    $RepoPath = "$Root\repos\$($Repo.name)"
    # A GitHub checkout carries readable source without the nested repository metadata.
    if ($Repo.role -eq 'main' -and
        (Test-Path -LiteralPath "$Root\source\aggentic_RAG\travel_agent\tripmind\workflow.py") -and
        !(Test-Path -LiteralPath "$RepoPath\.git")) {
        $BundledDestination = "$RepoPath\aggentic_RAG"
        if (!(Test-Path -LiteralPath "$BundledDestination\travel_agent\tripmind\workflow.py")) {
            New-Item -ItemType Directory -Path $BundledDestination -Force | Out-Null
            Get-ChildItem -LiteralPath "$Root\source\aggentic_RAG" -Force | ForEach-Object {
                Copy-Item -LiteralPath $_.FullName -Destination $BundledDestination -Recurse -Force
            }
        }
        Write-Host 'Using the main source bundle; its history is tracked by the outer repository.'
        continue
    }
    if (!(Test-Path -LiteralPath $RepoPath)) {
        Invoke-Checked 'git' @('-c','http.sslBackend=openssl','clone',$Repo.url,$RepoPath)
        Invoke-Checked 'git' @('-c',"safe.directory=$($RepoPath.Replace('\','/'))",'-C',$RepoPath,'checkout','--detach',$Repo.commit)
    } else {
        $Actual = & git -c "safe.directory=$($RepoPath.Replace('\','/'))" -C $RepoPath rev-parse HEAD
        if ($LASTEXITCODE -ne 0 -or $Actual -ne $Repo.commit) { throw "Unexpected revision in $RepoPath. Existing checkout was preserved." }
    }
}
$Main = "$Root\repos\travel-planning-agent"
if (Test-Path -LiteralPath "$Main\.git") {
& git -c "safe.directory=$($Main.Replace('\','/'))" -C $Main apply --check "$Root\patches\main-baseline.patch" 2>$null
if ($LASTEXITCODE -eq 0) {
    Invoke-Checked 'git' @('-c',"safe.directory=$($Main.Replace('\','/'))",'-C',$Main,'apply',"$Root\patches\main-baseline.patch")
} else {
    & git -c "safe.directory=$($Main.Replace('\','/'))" -C $Main apply --reverse --check "$Root\patches\main-baseline.patch" 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Main patch conflicts with local modifications; no source was overwritten.' }
}
} elseif (!(Test-Path -LiteralPath "$Main\aggentic_RAG\travel_agent\tripmind\workflow.py")) {
    throw 'Main source is missing. Restore source/aggentic_RAG before running setup.'
}
$Reference = "$Root\repos\tripbreeze-ai"
& git -c "safe.directory=$($Reference.Replace('\','/'))" -C $Reference apply --check "$Root\patches\tripbreeze-windows-test.patch" 2>$null
if ($LASTEXITCODE -eq 0) {
    Invoke-Checked 'git' @('-c',"safe.directory=$($Reference.Replace('\','/'))",'-C',$Reference,'apply',"$Root\patches\tripbreeze-windows-test.patch")
} else {
    & git -c "safe.directory=$($Reference.Replace('\','/'))" -C $Reference apply --reverse --check "$Root\patches\tripbreeze-windows-test.patch" 2>$null
    if ($LASTEXITCODE -ne 0) { throw 'Reference test patch conflicts with local modifications.' }
}
foreach ($EnvSpec in @(@{Name='main312';Python='3.12.15';Lock='main-py312.lock'},@{Name='travel-agent';Python='3.11.17';Lock='travel-agent-py311.lock'})) {
    $EnvPath = "$Root\runtime\$($EnvSpec.Name)"
    if (!(Test-Path -LiteralPath "$EnvPath\Scripts\python.exe")) { Invoke-Checked $Uv @('venv',$EnvPath,'--python',$EnvSpec.Python) }
    Invoke-Checked $Uv @('pip','sync','--python',"$EnvPath\Scripts\python.exe","$Root\requirements\$($EnvSpec.Lock)")
}
$env:UV_PROJECT_ENVIRONMENT = "$Root\runtime\tripbreeze"
Push-Location "$Root\repos\tripbreeze-ai"
try { Invoke-Checked $Uv @('sync','--locked','--python','3.13.17') } finally { Pop-Location }
Invoke-Checked "$Root\runtime\bootstrap\Scripts\python.exe" @("$PSScriptRoot\init_config.py")
$Mcp = "$Main\aggentic_RAG\travel_agent\config\servers_config.json"
if (!(Test-Path -LiteralPath $Mcp)) { Copy-Item -LiteralPath "$Root\config\mcp.local.json" -Destination $Mcp }
$Exclude = "$Root\repos\Travel-Agent\.git\info\exclude"
if (!(Select-String -LiteralPath $Exclude -Pattern '^backend/\.env$' -Quiet)) {
    Add-Content -LiteralPath $Exclude -Value "`nbackend/.env`nbackend/logs/`nbackend/results/`nresults/`n__pycache__/`n"
}
foreach ($Frontend in @("$Main\aggentic_RAG\frontend","$Root\repos\tripbreeze-ai\frontend")) {
    Push-Location $Frontend
    try {
        Invoke-Checked 'npm.cmd' @('ci','--no-audit','--no-fund')
        if ($Frontend -eq "$Main\aggentic_RAG\frontend") {
            Invoke-Checked "$Root\runtime\main312\Scripts\python.exe" @("$PSScriptRoot\build_main_frontend.py")
        } else {
            Invoke-Checked 'npm.cmd' @('run','build')
        }
    } finally { Pop-Location }
}
Write-Host 'Setup complete. Run scripts\start.ps1, then scripts\status.ps1.'
