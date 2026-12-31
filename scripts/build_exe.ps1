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
    if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
}

Write-Host "[*] Installing runtime + PyInstaller dependencies..."
& $VenvPy -m pip install --upgrade pip
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
& $VenvPy -m pip install -r requirements.txt pyinstaller
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$AgentBin = (& $VenvPy -c "import os; from maa.controller import AdbController; print(os.path.abspath(AdbController.AGENT_BINARY_PATH))").Trim()
if ($LASTEXITCODE -ne 0 -or -not (Test-Path $AgentBin)) {
    throw "Could not resolve MaaAgentBinary path via AdbController.AGENT_BINARY_PATH (got: '$AgentBin')"
}
Write-Host "[*] Found MaaAgentBinary at: $AgentBin"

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
    --add-data "$AgentBin;MaaAgentBinary" `
    main.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

$BundledAgent = Join-Path $DistDir "_internal\MaaAgentBinary"
if (-not (Test-Path $BundledAgent)) {
    throw "Expected MaaAgentBinary inside PyInstaller bundle at $BundledAgent, but it is missing!"
}

Write-Host "[*] Copying external resource/, config.json, and README.md..."
Copy-Item -Recurse -Force (Join-Path $RepoRoot "resource") (Join-Path $DistDir "resource")
Copy-Item -Force (Join-Path $RepoRoot "config.json") (Join-Path $DistDir "config.json")
Copy-Item -Force (Join-Path $RepoRoot "README.md") (Join-Path $DistDir "README.md")

Write-Host "[*] Creating portable archive $ZipPath ..."
Compress-Archive -Path $DistDir -DestinationPath $ZipPath -Force

Write-Host "[OK] Build complete: $ZipPath"
