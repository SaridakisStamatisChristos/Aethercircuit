$ErrorActionPreference = 'Stop'
Set-Location (Join-Path $PSScriptRoot '..')
python -c "import sys; assert sys.version_info >= (3,11), 'Python 3.11+ required'"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
python -m venv .venv
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& .\.venv\Scripts\python.exe -m pip install . -c constraints.txt
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& .\.venv\Scripts\aethercircuit.exe doctor
if (!(Get-Command ffmpeg -ErrorAction SilentlyContinue) -or !(Get-Command ffprobe -ErrorAction SilentlyContinue)) {
    Write-Host 'Video export requires FFmpeg and ffprobe on PATH. Install explicitly, e.g. winget install Gyan.FFmpeg'
}
Write-Host 'Launch: .\.venv\Scripts\aethercircuit.exe studio --workspace workspace'
