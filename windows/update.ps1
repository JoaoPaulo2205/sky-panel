param(
    [switch]$Rebuild,
    [switch]$Force,
    [switch]$Pause,
    [switch]$SwapOnly
)

$ErrorActionPreference = "Continue"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = (Resolve-Path (Join-Path $ScriptDir "..")).Path
$MetaPath = Join-Path $env:APPDATA "sky-panel\install.json"
$PidPath = Join-Path $env:LOCALAPPDATA "sky-panel\sky-panel.pid"
$FlagPath = Join-Path $env:LOCALAPPDATA "sky-panel\just-updated.json"
$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\sky-panel"
$InstalledExe = Join-Path $InstallDir "sky-panel.exe"
$Mode = "python"

if (Test-Path $MetaPath) {
    try {
        $Meta = Get-Content -Raw -Path $MetaPath | ConvertFrom-Json
        if ($Meta.repo_dir -and (Test-Path $Meta.repo_dir)) {
            $RepoRoot = $Meta.repo_dir
        }
        if ($Meta.mode) {
            $Mode = [string]$Meta.mode
        }
    } catch {
        Write-Host "Aviso: nao foi possivel ler $MetaPath; usando $RepoRoot."
    }
}

function Stop-SkyPanel {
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
}

function Finish {
    param([int]$Code = 0)
    if ($Pause) {
        Write-Host ""
        Read-Host "Pressione Enter para fechar"
    }
    exit $Code
}

if ($SwapOnly) {
    Start-Sleep -Milliseconds 900
    Stop-SkyPanel
    Start-Sleep -Milliseconds 400
    $BuiltExe = Join-Path $RepoRoot "dist\sky-panel.exe"
    if (Test-Path $BuiltExe) {
        New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
        Copy-Item -Force $BuiltExe $InstalledExe
        Start-Process -FilePath $InstalledExe -WorkingDirectory $InstallDir
        Finish 0
    }
    Write-Host "Erro: $BuiltExe nao encontrado." -ForegroundColor Red
    Finish 1
}

Write-Host "Atualizando Sky Panel em: $RepoRoot"

if (-not (Get-Command git -ErrorAction SilentlyContinue)) {
    Write-Host "Erro: git nao encontrado no PATH." -ForegroundColor Red
    Finish 1
}

Push-Location $RepoRoot
try {
    $OldHead = (git rev-parse --short HEAD 2>$null | Out-String).Trim()
    git pull --ff-only
    $PullRc = $LASTEXITCODE
    if ($PullRc -ne 0) {
        Write-Host "Erro ao executar git pull --ff-only." -ForegroundColor Red
        Finish 1
    }
    $NewHead = (git rev-parse --short HEAD 2>$null | Out-String).Trim()
} finally {
    Pop-Location
}

$Changed = ($OldHead -ne $NewHead)
if (-not $Changed -and -not $Force -and -not $Rebuild) {
    Write-Host "Voce ja esta na ultima versao ($NewHead)." -ForegroundColor Green
    Finish 0
}

Write-Host "Nova versao detectada: $OldHead -> $NewHead"
New-Item -ItemType Directory -Force -Path (Split-Path -Parent $FlagPath) | Out-Null
(@{ from = $OldHead; to = $NewHead } | ConvertTo-Json) | Set-Content -Path $FlagPath -Encoding UTF8

Stop-SkyPanel
Start-Sleep -Milliseconds 400

if ($Mode -eq "exe" -or $Rebuild) {
    Write-Host "Recompilando e reinstalando sky-panel.exe..."
    & (Join-Path $RepoRoot "windows\build.ps1")
    & (Join-Path $RepoRoot "windows\install.ps1") -NoStart
    Write-Host "Iniciando nova versao..."
    Start-Process -FilePath $InstalledExe -WorkingDirectory $InstallDir
} else {
    Write-Host "Atualizando dependencias Python..."
    $PythonCmd = Get-Command python -ErrorAction Stop
    & $PythonCmd.Source -m pip install -r (Join-Path $RepoRoot "windows\requirements.txt")
    $PythonW = Join-Path (Split-Path -Parent $PythonCmd.Source) "pythonw.exe"
    $Target = if (Test-Path $PythonW) { $PythonW } else { $PythonCmd.Source }
    $ArgsStr = "`"$RepoRoot\windows\sky_panel_win.py`""
    Write-Host "Reiniciando Sky Panel..."
    Start-Process -FilePath $Target -ArgumentList $ArgsStr -WorkingDirectory $RepoRoot
}

Write-Host "Sky Panel atualizado com sucesso!" -ForegroundColor Green
Finish 0
