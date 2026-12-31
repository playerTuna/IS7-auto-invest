# Build a standalone Windows --onedir portable bundle (IS7-Auto-Invest.exe + zip)
# Run on Windows PowerShell from the repository root:
#   powershell -ExecutionPolicy Bypass -File scripts/build_exe.ps1

$ErrorActionPreference = "Stop"

$RepoRoot = Resolve-Path (Join-Path $PSScriptRoot "..")
Set-Location $RepoRoot

$VenvPy = Join-Path $RepoRoot ".venv-win\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    Write-Host "[*] Creating .venv-win for build..."
    if (Get-Command py -ErrorAction SilentlyContinue) {
        py -3 -m venv ".venv-win"
    } else {
        python -m venv ".venv-win"
    }
}

Write-Host "[*] Installing runtime + PyInstaller dependencies..."
& $VenvPy -m pip install --upgrade pip
& $VenvPy -m pip install -r requirements.txt pyinstaller

$DistDir = Join-Path $RepoRoot "dist\IS7-Auto-Invest"
$ZipPath = Join-Path $RepoRoot "dist\IS7-Auto-Invest-win64.zip"

if (Test-Path $DistDir) { Remove-Item -Recurse -Force $DistDir }
if (Test-Path $ZipPath) { Remove-Item -Force $ZipPath }

Write-Host "[*] Building IS7-Auto-Invest.exe (--onedir)..."
& $VenvPy -m PyInstaller `
    --noconfirm `
    --clean `
    --onedir `
    --console `
    --name IS7-Auto-Invest `
    --collect-all maa `
    main.py

Write-Host "[*] Copying external resource/, config.json, and README.md..."
Copy-Item -Recurse -Force (Join-Path $RepoRoot "resource") (Join-Path $DistDir "resource")
Copy-Item -Force (Join-Path $RepoRoot "config.json") (Join-Path $DistDir "config.json")
Copy-Item -Force (Join-Path $RepoRoot "README.md") (Join-Path $DistDir "README.md")

Write-Host "[*] Creating portable archive $ZipPath ..."
Compress-Archive -Path $DistDir -DestinationPath $ZipPath -Force

Write-Host "[OK] Build complete: $ZipPath"
