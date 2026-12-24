param(
    [switch]$SkipInstaller
)

$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
$BuildDir = Join-Path $PSScriptRoot "build"
$WorkDir = Join-Path $PSScriptRoot "work"
$OutputDir = Join-Path $PSScriptRoot "output"
$PyInstallerVersion = "6.14.2"

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    throw "uv is required. Install uv, then run this script again."
}
if (-not (Get-Command npm -ErrorAction SilentlyContinue)) {
    throw "Node.js and npm are required. Install Node.js 22.12 or later."
}

Remove-Item $BuildDir, $WorkDir -Recurse -Force -ErrorAction SilentlyContinue
New-Item $BuildDir, $WorkDir, $OutputDir -ItemType Directory -Force | Out-Null

Push-Location (Join-Path $Root "frontend")
try {
    npm ci
    if ($LASTEXITCODE -ne 0) { throw "npm ci failed" }
    npm run build
    if ($LASTEXITCODE -ne 0) { throw "Frontend build failed" }
} finally {
    Pop-Location
}

Push-Location (Join-Path $Root "backend")
try {
    uv sync --frozen
    if ($LASTEXITCODE -ne 0) { throw "Backend dependency sync failed" }
    uv run --frozen --with "pyinstaller==$PyInstallerVersion" pyinstaller `
        --clean --noconfirm --onedir --console `
        --name MedistoreBackend `
        --distpath (Join-Path $BuildDir "backend") `
        --workpath (Join-Path $WorkDir "backend") `
        --paths . `
        --add-data "alembic.ini;." `
        --add-data "migrations;migrations" `
        --collect-all sqlcipher3 `
        --collect-submodules app `
        --collect-submodules uvicorn `
        --collect-submodules alembic `
        --collect-submodules sqlalchemy.dialects `
        --hidden-import win32print `
        --hidden-import win32api `
        --hidden-import win32con `
        --collect-all pywin32_system32 `
        package_backend.py
    if ($LASTEXITCODE -ne 0) { throw "Backend packaging failed" }
} finally {
    Pop-Location
}

Push-Location (Join-Path $Root "desktop")
try {
    uv sync --frozen
    if ($LASTEXITCODE -ne 0) { throw "Desktop dependency sync failed" }
    uv run --frozen --with "pyinstaller==$PyInstallerVersion" pyinstaller `
        --clean --noconfirm --onedir --windowed `
        --name Medistore `
        --distpath (Join-Path $BuildDir "desktop") `
        --workpath (Join-Path $WorkDir "desktop") `
        --collect-all webview `
        --collect-submodules clr_loader `
        --collect-submodules pythonnet `
        main.py
    if ($LASTEXITCODE -ne 0) { throw "Desktop packaging failed" }
} finally {
    Pop-Location
}

if (-not $SkipInstaller) {
    $Compiler = $env:INNO_SETUP_COMPILER
    if (-not $Compiler) {
        $Candidates = @(
            (Join-Path ${env:ProgramFiles(x86)} "Inno Setup 6\ISCC.exe"),
            (Join-Path $env:ProgramFiles "Inno Setup 6\ISCC.exe")
        )
        $Compiler = $Candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
    }
    if (-not $Compiler -or -not (Test-Path $Compiler)) {
        throw "Inno Setup 6 was not found. Install it or set INNO_SETUP_COMPILER."
    }
    & $Compiler (Join-Path $PSScriptRoot "medistore.iss")
    if ($LASTEXITCODE -ne 0) { throw "Inno Setup compilation failed" }
}

Write-Host "Build complete. Installer output: $OutputDir"