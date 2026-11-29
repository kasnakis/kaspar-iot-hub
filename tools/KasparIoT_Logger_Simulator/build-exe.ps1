# Φτιάχνει το kaspar-logger-sim.exe (ένα αρχείο, τρέχει χωρίς Python) με το PyInstaller.
# Σε αυτόν τον φάκελο, στο Windows PowerShell:  powershell -NoProfile -ExecutionPolicy Bypass -File .\build-exe.ps1
# Το ίδιο κάνει και το GitHub Actions του kaspar-iot-hub (.github/workflows/logger-sim.yml) σε κάθε αλλαγή.
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

Write-Host 'Περιβάλλον Python .venv-build ...'
if (Get-Command py -ErrorAction SilentlyContinue) { & py -3 -m venv .venv-build } else { & python -m venv .venv-build }
if ($LASTEXITCODE -ne 0) { throw 'python -m venv απέτυχε (υπάρχει Python 3.10 ή νεότερη;)' }
$venvPy = Join-Path $PSScriptRoot '.venv-build\Scripts\python.exe'
& $venvPy -m pip install --upgrade pip | Out-Null
& $venvPy -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { throw 'pip install απέτυχε' }

Write-Host 'PyInstaller ...'
& $venvPy -m PyInstaller --onefile --name kaspar-logger-sim --collect-data tzdata --clean --noconfirm kaspar_logger_sim.py
if ($LASTEXITCODE -ne 0) { throw 'PyInstaller απέτυχε' }

Copy-Item -LiteralPath .\logger-sim.example.json -Destination .\dist\logger-sim.example.json -Force
Write-Host ''
Write-Host "Έτοιμο: $(Join-Path $PSScriptRoot 'dist\kaspar-logger-sim.exe')"
Write-Host 'Διπλό κλικ στο .exe ανοίγει το μενού· το logger-sim.json δημιουργείται δίπλα του.'
