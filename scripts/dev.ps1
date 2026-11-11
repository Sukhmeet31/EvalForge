param([ValidateRange(1024, 65535)][int]$Port = 8000)
$ErrorActionPreference = 'Stop'
$repoRoot = Split-Path -Parent $PSScriptRoot
Push-Location -LiteralPath $repoRoot
try {
    if (-not (Test-Path -LiteralPath '.venv\Scripts\python.exe')) {
        throw 'Create the virtual environment and install dependencies using README.md first.'
    }
    & npm.cmd run build
    if ($LASTEXITCODE -ne 0) { throw 'Frontend build failed.' }
    $env:EVALFORGE_PORT = [string]$Port
    & .\.venv\Scripts\python.exe -m evalforge
    if ($LASTEXITCODE -ne 0) { throw 'EvalForge stopped with an error. Check the port and server output.' }
} finally {
    Pop-Location
}
