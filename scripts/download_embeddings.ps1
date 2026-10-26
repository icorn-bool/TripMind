$ErrorActionPreference = 'Stop'
$Root = Split-Path $PSScriptRoot -Parent
$Revision = '46fbe35fd4374a00fee7de77dfddaeb6dd6a2c59'
$RepoCache = Join-Path $Root 'runtime\embedding-models\models--Qdrant--bge-small-zh-v1.5'
$Snapshot = Join-Path $RepoCache "snapshots\$Revision"
New-Item -ItemType Directory -Path $Snapshot,(Join-Path $RepoCache 'refs') -Force | Out-Null
$ExpectedHash = '1294ea4b6331115a353d81f96b85e8c8d7fdcc284453d5b2fab5b016230aad38'
foreach ($File in @('README.md','config.json','ort_config.json','special_tokens_map.json','tokenizer.json','tokenizer_config.json','vocab.txt','model_optimized.onnx')) {
    $Target = Join-Path $Snapshot $File
    $Valid = Test-Path -LiteralPath $Target
    if ($Valid -and $File -eq 'model_optimized.onnx') { $Valid = ((Get-FileHash -LiteralPath $Target -Algorithm SHA256).Hash -eq $ExpectedHash) }
    if (!$Valid) {
        Write-Host "Downloading $File from the pinned upstream revision"
        Invoke-WebRequest -Uri "https://huggingface.co/Qdrant/bge-small-zh-v1.5/resolve/$Revision/$File" -OutFile $Target -TimeoutSec 180
    }
}
if ((Get-FileHash -LiteralPath (Join-Path $Snapshot 'model_optimized.onnx') -Algorithm SHA256).Hash -ne $ExpectedHash) { throw 'ONNX model SHA256 does not match upstream. Model will not be used.' }
# This is the documented HuggingFace snapshot cache layout; no model code is executed.
[IO.File]::WriteAllText((Join-Path $RepoCache 'refs\main'), $Revision, [Text.UTF8Encoding]::new($false))
Write-Host 'Pinned Chinese embedding model downloaded and verified.'
