param([switch]$WithInfrastructure)
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Failed = $false
$Cases = @(
    @{ Name='main'; Dir="$Root\repos\travel-planning-agent\aggentic_RAG"; Exe="$Root\runtime\main312\Scripts\python.exe"; Args=@('-m','pytest','backend/tests','-q','--tb=short') },
    @{ Name='tripbreeze'; Dir="$Root\repos\tripbreeze-ai"; Exe="$Root\runtime\tripbreeze\Scripts\python.exe"; Args=@('-m','pytest','-q','--tb=short') },
    @{ Name='tripbreeze-frontend'; Dir="$Root\repos\tripbreeze-ai\frontend"; Exe='npm.cmd'; Args=@('test') }
)
if ($WithInfrastructure) { $Cases += @{ Name='travel-agent'; Dir="$Root\repos\Travel-Agent"; Exe="$Root\runtime\travel-agent\Scripts\python.exe"; Args=@('-m','pytest','backend/tests','-q','--tb=short') } }
foreach ($Case in $Cases) {
    Push-Location $Case.Dir
    try {
        $CaseArgs = $Case.Args
        & $Case.Exe @CaseArgs *> "$Root\logs\$($Case.Name)-tests.log"
        $Code = $LASTEXITCODE
        Get-Content -LiteralPath "$Root\logs\$($Case.Name)-tests.log" -Tail 8 | Out-Host
        if ($Code -ne 0) { $Failed = $true }
    } finally { Pop-Location }
}
if ($Failed) { exit 1 }
