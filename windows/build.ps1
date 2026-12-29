param(
    [switch]$Install
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Resolve-Path (Join-Path $ScriptDir "..")

Write-Host "Instalando dependencias..."
python -m pip install --upgrade pip
python -m pip install -r (Join-Path $ScriptDir "requirements.txt") pyinstaller
if ($LASTEXITCODE -ne 0) {
    throw "Falha ao instalar dependencias de build (pip retornou codigo $LASTEXITCODE)."
}

Write-Host "Gerando sky-panel.exe..."
Push-Location $RepoRoot
try {
    python -m PyInstaller `
        --noconfirm `
        --onefile `
        --windowed `
        --name "sky-panel" `
        --paths "bin" `
        --hidden-import "pystray._win32" `
        --hidden-import "webview.platforms.edgechromium" `
        --hidden-import "clr" `
        --add-data "assets/icons;assets/icons" `
        --add-data "windows/panel.html;windows" `
        "windows/sky_panel_win.py"
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao gerar sky-panel.exe (PyInstaller retornou codigo $LASTEXITCODE)."
    }
} finally {
    Pop-Location
}

Write-Host "Concluido! Executavel em: $RepoRoot\dist\sky-panel.exe"

if ($Install) {
    & (Join-Path $ScriptDir "install.ps1")
} else {
    Write-Host "Para instalar com inicio automatico no Windows, rode: powershell -ExecutionPolicy Bypass -File windows\install.ps1"
}
