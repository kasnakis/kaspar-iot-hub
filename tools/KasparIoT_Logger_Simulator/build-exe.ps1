# Builds kaspar-logger-sim.exe (one file, no Python needed to run it) with PyInstaller.
# Run in this folder, in Windows PowerShell:  powershell -NoProfile -ExecutionPolicy Bypass -File .\build-exe.ps1
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

Write-Host 'Virtual environment .venv-build ...'
if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -m venv .venv-build } else { & python -m venv .venv-build }
if ($LASTEXITCODE -ne 0) { throw 'python -m venv failed (is Python 3.10+ installed?)' }
$venvPy = Join-Path $PSScriptRoot '.venv-build\Scripts\python.exe'
& $venvPy -m pip install --upgrade pip | Out-Null
& $venvPy -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw 'pip install failed' }

Write-Host 'PyInstaller ...'
& $venvPy -m PyInstaller --onefile --name kaspar-logger-sim --collect-data tzdata --clean --noconfirm kaspar_logger_sim.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller failed' }

Copy-Item -LiteralPath .\logger-sim.example.json -Destination .\dist\logger-sim.example.json -Force
Write-Host ''
Write-Host "Ready: $(Join-Path $PSScriptRoot 'dist\kaspar-logger-sim.exe')"
Write-Host 'Put logger-sim.json next to the .exe (copy logger-sim.example.json and edit it, or start the .exe for the menu).'
