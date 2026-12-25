$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'

if (-not (Test-Path -LiteralPath $python)) {
    throw 'Create the virtual environment first: py -3 -m venv .venv'
}

& $python -m pip install -r (Join-Path $PSScriptRoot 'requirements-build.txt')
if ($LASTEXITCODE -ne 0) { throw 'Installing build requirements failed.' }

& $python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name VoiceVPNAssistant `
    --icon (Join-Path $PSScriptRoot 'voicevpn\assets\app_icon.ico') `
    --add-data 'voicevpn\assets;voicevpn/assets' `
    --collect-all vosk --collect-all sounddevice --collect-all pystray --collect-all winotify `
    --distpath (Join-Path $PSScriptRoot 'dist') `
    --workpath (Join-Path $PSScriptRoot 'build') `
    (Join-Path $PSScriptRoot 'main.py')
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller build failed.' }

Write-Host "Built: $(Join-Path $PSScriptRoot 'dist\VoiceVPNAssistant.exe')"
