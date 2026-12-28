param(
    [switch]$Build,
    [switch]$NoStartup,
    [switch]$NoStart
)

$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = (Resolve-Path (Join-Path $ScriptDir "..")).Path
$BuiltExe = Join-Path $RepoRoot "dist\sky-panel.exe"
$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\sky-panel"
$InstalledExe = Join-Path $InstallDir "sky-panel.exe"
$ConfigDir = Join-Path $env:APPDATA "sky-panel"
$MetaPath = Join-Path $ConfigDir "install.json"
$PidPath = Join-Path $env:LOCALAPPDATA "sky-panel\sky-panel.pid"
$StartupDir = [Environment]::GetFolderPath("Startup")
$ProgramsDir = [Environment]::GetFolderPath("Programs")
$StartupLink = Join-Path $StartupDir "Sky Panel.lnk"
$MenuLink = Join-Path $ProgramsDir "Sky Panel.lnk"

function New-Shortcut {
    param(
        [string]$LinkPath,
        [string]$TargetPath,
        [string]$Arguments = "",
        [string]$WorkingDirectory = ""
    )
    $Shell = New-Object -ComObject WScript.Shell
    $Shortcut = $Shell.CreateShortcut($LinkPath)
    $Shortcut.TargetPath = $TargetPath
    if ($Arguments) {
        $Shortcut.Arguments = $Arguments
    }
    if ($WorkingDirectory) {
        $Shortcut.WorkingDirectory = $WorkingDirectory
    }
    $Shortcut.Description = "Sky Panel - Clima na bandeja do Windows"
    $Shortcut.Save()
}

if ($Build) {
    & (Join-Path $ScriptDir "build.ps1")
}

# Encerra instancia anterior (exe ou pythonw) se estiver aberta
Get-Process -Name "sky-panel" -ErrorAction SilentlyContinue | Stop-Process -Force -ErrorAction SilentlyContinue
if (Test-Path $PidPath) {
    try {
        $OldPid = (Get-Content -Raw -Path $PidPath).Trim()
        if ($OldPid -match '^\d+$') {
            Stop-Process -Id ([int]$OldPid) -Force -ErrorAction SilentlyContinue
        }
    } catch {}
    Remove-Item -Force -Path $PidPath -ErrorAction SilentlyContinue
}

if (Test-Path $BuiltExe) {
    Write-Host "Instalando executavel em $InstallDir..."
    New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
    Copy-Item -Force $BuiltExe $InstalledExe
    $Target = $InstalledExe
    $ArgsStr = ""
    $WorkDir = $InstallDir
    $Mode = "exe"
} else {
    Write-Host "dist\sky-panel.exe nao encontrado; instalando modo Python (sem console)..."
    $PythonCmd = Get-Command python -ErrorAction Stop
    & $PythonCmd.Source -m pip install -r (Join-Path $ScriptDir "requirements.txt")
    $PythonW = Join-Path (Split-Path -Parent $PythonCmd.Source) "pythonw.exe"
    if (Test-Path $PythonW) {
        $Target = $PythonW
    } else {
        $Target = $PythonCmd.Source
    }
    $ArgsStr = "`"$RepoRoot\windows\sky_panel_win.py`""
    $WorkDir = $RepoRoot
    $Mode = "python"
}

# Salva origem do repositorio para o script de atualizacao (menu da bandeja)
New-Item -ItemType Directory -Force -Path $ConfigDir | Out-Null
$Meta = @{
    repo_dir = $RepoRoot
    mode     = $Mode
} | ConvertTo-Json
Set-Content -Path $MetaPath -Value $Meta -Encoding UTF8

# Atalho no Menu Iniciar
New-Shortcut -LinkPath $MenuLink -TargetPath $Target -Arguments $ArgsStr -WorkingDirectory $WorkDir
Write-Host "Atalho criado no Menu Iniciar: $MenuLink"

# Inicio automatico com o Windows (pasta Startup do usuario - sem precisar de admin)
if (-not $NoStartup) {
    New-Shortcut -LinkPath $StartupLink -TargetPath $Target -Arguments $ArgsStr -WorkingDirectory $WorkDir
    Write-Host "Inicio automatico ativado: $StartupLink"
}

if (-not $NoStart) {
    Write-Host "Iniciando Sky Panel..."
    if ($ArgsStr) {
        Start-Process -FilePath $Target -ArgumentList $ArgsStr -WorkingDirectory $WorkDir
    } else {
        Start-Process -FilePath $Target -WorkingDirectory $WorkDir
    }
}

Write-Host "Instalacao concluida! Procure o icone do Sky Panel na bandeja do Windows."
