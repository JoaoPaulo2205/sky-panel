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
    $BaseArgs = ""
    $WorkDir = $InstallDir
    $Mode = "exe"
} else {
    Write-Host "dist\sky-panel.exe nao encontrado; instalando modo Python (sem console)..."
    $PythonExe = $null
    $PyCandidates = @()
    $PyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($PyCmd) { $PyCandidates += $PyCmd.Source }
    $PyLauncher = Get-Command py -ErrorAction SilentlyContinue
    if ($PyLauncher) {
        try {
            $Resolved = (& $PyLauncher.Source -3 -c "import sys; print(sys.executable)" 2>$null | Out-String).Trim()
            if ($Resolved) { $PyCandidates = @($Resolved) + $PyCandidates }
        } catch {}
    }
    foreach ($Cand in $PyCandidates) {
        if (-not $Cand -or $Cand -like "*\WindowsApps\python*.exe") { continue }
        if (Test-Path $Cand) {
            try {
                & $Cand -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" 2>$null | Out-Null
                if ($LASTEXITCODE -eq 0) {
                    $PythonExe = $Cand
                    break
                }
            } catch {}
        }
    }
    if (-not $PythonExe) {
        throw "Python 3.10+ real nao encontrado (ignore o atalho da Microsoft Store em WindowsApps). Instale via python.org ou winget."
    }
    Write-Host "Usando Python: $PythonExe"
    & $PythonExe -m pip install -r (Join-Path $ScriptDir "requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        throw "Falha ao instalar dependencias Python (pip retornou codigo $LASTEXITCODE)."
    }
    $PythonW = Join-Path (Split-Path -Parent $PythonExe) "pythonw.exe"
    if (Test-Path $PythonW) {
        $Target = $PythonW
    } else {
        $Target = $PythonExe
    }
    $BaseArgs = "`"$RepoRoot\windows\sky_panel_win.py`""
    $WorkDir = $RepoRoot
    $Mode = "python"
}

$MenuArgs = ($BaseArgs + " --show").Trim()
$StartupArgs = ($BaseArgs + " --hidden").Trim()

# Salva origem do repositorio para o script de atualizacao (menu da bandeja)
New-Item -ItemType Directory -Force -Path $ConfigDir | Out-Null
$Meta = @{
    repo_dir = $RepoRoot
    mode     = $Mode
} | ConvertTo-Json
Set-Content -Path $MetaPath -Value $Meta -Encoding UTF8

# Atalho no Menu Iniciar (abre o painel diretamente)
New-Shortcut -LinkPath $MenuLink -TargetPath $Target -Arguments $MenuArgs -WorkingDirectory $WorkDir
Write-Host "Atalho criado no Menu Iniciar: $MenuLink"

# Inicio automatico com o Windows (pasta Startup do usuario - inicia oculto na bandeja)
if (-not $NoStartup) {
    New-Shortcut -LinkPath $StartupLink -TargetPath $Target -Arguments $StartupArgs -WorkingDirectory $WorkDir
    Write-Host "Inicio automatico ativado: $StartupLink"
}

if (-not $NoStart) {
    Write-Host "Iniciando Sky Panel..."
    $Proc = Start-Process -FilePath $Target -ArgumentList $MenuArgs -WorkingDirectory $WorkDir -PassThru
    Start-Sleep -Milliseconds 1800
    if ($Proc.HasExited) {
        Write-Host "ERRO: o Sky Panel encerrou logo ao iniciar (codigo $($Proc.ExitCode))." -ForegroundColor Red
        $StartupLog = Join-Path $env:LOCALAPPDATA "sky-panel\startup.log"
        if (Test-Path $StartupLog) {
            Write-Host "--- $StartupLog ---" -ForegroundColor Yellow
            Get-Content -Path $StartupLog -Tail 30
        } else {
            Write-Host "Rode para ver o erro no terminal:" -ForegroundColor Yellow
            Write-Host "  python `"$RepoRoot\windows\sky_panel_win.py`" --show"
        }
        exit 1
    }
}

Write-Host "Instalacao concluida! Dica: no Windows 11 o icone novo pode ficar escondido na seta '^' ao lado do relogio."
