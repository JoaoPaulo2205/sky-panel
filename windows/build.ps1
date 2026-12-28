$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Resolve-Path (Join-Path $ScriptDir "..")

Write-Host "Instalando dependências..."
python -m pip install --upgrade pip
python -m pip install -r (Join-Path $ScriptDir "requirements.txt") pyinstaller

Write-Host "Gerando sky-panel.exe..."
Push-Location $RepoRoot
try {
    python -m PyInstaller `
        --noconfirm `
        --onefile `
        --windowed `
        --name "sky-panel" `
        --paths "bin" `
        --add-data "assets/icons;assets/icons" `
        --add-data "windows/panel.html;windows" `
        "windows/sky_panel_win.py"
} finally {
    Pop-Location
}

Write-Host "Concluído! Executável em: $RepoRoot\dist\sky-panel.exe"
