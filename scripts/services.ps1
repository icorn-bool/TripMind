$TripMindRoot = Split-Path $PSScriptRoot -Parent
$TripMindServices = @(
    @{ Name='main-api'; Env='main'; Port=8765; Url='http://127.0.0.1:8765/api/health' },
    @{ Name='main-web'; Env='main'; Port=5173; Url='http://127.0.0.1:5173/' },
    @{ Name='travel-agent-api'; Env='travel-agent'; Port=8080; Url='http://127.0.0.1:8080/health' },
    @{ Name='travel-agent-web'; Env='travel-agent'; Port=8501; Url='http://127.0.0.1:8501/_stcore/health' },
    @{ Name='tripbreeze-api'; Env='tripbreeze'; Port=8100; Url='http://127.0.0.1:8100/healthz' },
    @{ Name='tripbreeze-web'; Env='tripbreeze'; Port=3000; Url='http://127.0.0.1:3000/' }
)

