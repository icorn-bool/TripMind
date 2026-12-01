param(
    [Parameter(Position=0)]
    [ValidateSet('start','stop','restart','status','logs','build')]
    [string]$Action = 'status'
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$DockerCommand = Get-Command docker -ErrorAction SilentlyContinue
$DockerCandidates = @(
    "$env:LOCALAPPDATA\Programs\DockerDesktop\resources\bin\docker.exe",
    "$env:ProgramFiles\Docker\Docker\resources\bin\docker.exe"
)
$DockerExe = if ($DockerCommand) { $DockerCommand.Source } else {
    $DockerCandidates | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
}
if (-not $DockerExe) { throw 'Docker Desktop CLI not found. Install and start Docker Desktop first.' }
$SavedEnvironment = @{}
foreach ($Name in @('PATH','HTTP_PROXY','HTTPS_PROXY','NO_PROXY','BUILDX_GIT_INFO')) {
    $SavedEnvironment[$Name] = [Environment]::GetEnvironmentVariable($Name,'Process')
}
function Invoke-ProjectDocker {
    param([string[]]$Arguments)
    & $DockerExe @Arguments
    if ($LASTEXITCODE -ne 0) { throw "Docker operation failed (exit $LASTEXITCODE)." }
}
Push-Location $Root
try {
    $env:PATH = "$(Split-Path $DockerExe -Parent);$env:PATH"
    $ComposeArgs = @('compose','--env-file',"$Root\.env",'-f',"$Root\deploy\compose.yml")
    Invoke-ProjectDocker -Arguments ($ComposeArgs + @('config','-q'))
    if ($Action -eq 'build') {
        $NativeSource = Join-Path $Root 'repos\travel-planning-agent\.git'
        $NativePython = Join-Path $Root 'runtime\main312\Scripts\python.exe'
        if ((Test-Path -LiteralPath $NativeSource) -and (Test-Path -LiteralPath $NativePython)) {
            & $NativePython (Join-Path $Root 'scripts\export_main_source.py')
            if ($LASTEXITCODE -ne 0) { throw 'Source export failed; image was not rebuilt.' }
        }
        # Reuse an already-enabled local system proxy; never change global settings.
        $BuildArgs = @()
        $Settings = Get-ItemProperty -LiteralPath 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Internet Settings' -ErrorAction SilentlyContinue
        if ($Settings.ProxyEnable -eq 1 -and $Settings.ProxyServer) {
            $Server = [string]$Settings.ProxyServer
            if ($Server -match '=') {
                $ProxyMap = @{}
                foreach ($Entry in $Server.Split(';')) {
                    $Parts = $Entry.Split('=',2)
                    if ($Parts.Length -eq 2) { $ProxyMap[$Parts[0]]=$Parts[1] }
                }
                $Server = if ($ProxyMap.ContainsKey('https')) { $ProxyMap['https'] } else { $ProxyMap['http'] }
            }
            if ($Server -and $Server -notmatch '://') { $Server = "http://$Server" }
            $ProxyUri = $null
            if ([Uri]::TryCreate($Server,[UriKind]::Absolute,[ref]$ProxyUri) -and
                $ProxyUri.Host -in @('127.0.0.1','localhost') -and -not $ProxyUri.UserInfo -and $ProxyUri.Port -gt 0) {
                $env:HTTP_PROXY = $ProxyUri.AbsoluteUri
                $env:HTTPS_PROXY = $ProxyUri.AbsoluteUri
                $env:NO_PROXY = 'localhost,127.0.0.1'
                $BuildProxy = "http://host.docker.internal:$($ProxyUri.Port)"
                foreach ($Name in @('HTTP_PROXY','HTTPS_PROXY','http_proxy','https_proxy')) {
                    $BuildArgs += @('--build-arg',"$Name=$BuildProxy")
                }
            }
        }
        $env:BUILDX_GIT_INFO = 'false'
        Invoke-ProjectDocker -Arguments ($ComposeArgs + @('build') + $BuildArgs)
    } elseif ($Action -eq 'start') {
        Invoke-ProjectDocker -Arguments ($ComposeArgs + @('up','-d','--no-build','--wait','--wait-timeout','180'))
    } elseif ($Action -eq 'restart') {
        Invoke-ProjectDocker -Arguments ($ComposeArgs + @('restart'))
        Invoke-ProjectDocker -Arguments ($ComposeArgs + @('up','-d','--no-build','--wait','--wait-timeout','180'))
    } elseif ($Action -eq 'stop') {
        Invoke-ProjectDocker -Arguments ($ComposeArgs + @('stop'))
    } elseif ($Action -eq 'logs') {
        Invoke-ProjectDocker -Arguments ($ComposeArgs + @('logs','--tail','80'))
    } else {
        Invoke-ProjectDocker -Arguments ($ComposeArgs + @('ps'))
    }
} finally {
    Pop-Location
    foreach ($Name in $SavedEnvironment.Keys) {
        [Environment]::SetEnvironmentVariable($Name,$SavedEnvironment[$Name],'Process')
    }
}
