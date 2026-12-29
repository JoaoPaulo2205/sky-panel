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
$DataDir = Join-Path $env:LOCALAPPDATA "sky-panel"
$PidPath = Join-Path $DataDir "sky-panel.pid"
$FlagPath = Join-Path $DataDir "just-updated.json"
$VerifyPath = Join-Path $DataDir "verify.json"
$StartupLog = Join-Path $DataDir "startup.log"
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

function Reset-PyInstallerEnv {
    # Garante que um sky-panel.exe reiniciado por outro EXE (--onefile) extraia um _MEIPASS novo
    $ToClear = @(Get-ChildItem Env: -ErrorAction SilentlyContinue | Where-Object { $_.Name -like "_PYI_*" -or $_.Name -eq "_MEIPASS2" } | ForEach-Object { $_.Name })
    foreach ($Name in $ToClear) {
        Remove-Item "Env:$Name" -ErrorAction SilentlyContinue
    }
    $env:PYINSTALLER_RESET_ENVIRONMENT = "1"
}

function Find-RealPython {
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
                    return $Cand
                }
            } catch {}
        }
    }
    return $null
}

function Invoke-Verify {
    param(
        [string]$RunMode,
        [string]$PythonExe = ""
    )
    Write-Host ""
    Write-Host "Atualizando cache e verificando integridade..." -ForegroundColor Cyan
    New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
    Remove-Item -Force -Path $VerifyPath -ErrorAction SilentlyContinue

    $ExitCode = 1
    if ($RunMode -eq "exe") {
        if (-not (Test-Path $InstalledExe)) {
            Write-Host "[ERRO] Executavel nao encontrado: $InstalledExe" -ForegroundColor Red
            return @{ ok = $false; report = $null }
        }
        Reset-PyInstallerEnv
        $VProc = Start-Process -FilePath $InstalledExe -ArgumentList "--verify" -WorkingDirectory $InstallDir -Wait -PassThru
        $ExitCode = $VProc.ExitCode
    } else {
        if (-not $PythonExe) { $PythonExe = Find-RealPython }
        if (-not $PythonExe) {
            Write-Host "[ERRO] Python 3.10+ real nao encontrado (WindowsApps ignorado)." -ForegroundColor Red
            return @{ ok = $false; report = $null }
        }
        & $PythonExe (Join-Path $RepoRoot "windows\sky_panel_win.py") --verify | Out-Null
        $ExitCode = $LASTEXITCODE
    }

    if (-not (Test-Path $VerifyPath)) {
        Write-Host "[ERRO] Verificacao nao gerou $VerifyPath (codigo $ExitCode)." -ForegroundColor Red
        if (Test-Path $StartupLog) {
            Write-Host "--- $StartupLog ---" -ForegroundColor Yellow
            Get-Content -Path $StartupLog -Tail 20
        }
        return @{ ok = $false; report = $null }
    }

    $Report = Get-Content -Raw -Path $VerifyPath -Encoding UTF8 | ConvertFrom-Json
    if ($Report.has_alert_icon) {
        Write-Host ("[OK] Icones SVG: {0} (alert.svg presente)" -f $Report.icons_count) -ForegroundColor Green
    } else {
        Write-Host ("[ERRO] Icones SVG: {0} (alert.svg AUSENTE)" -f $Report.icons_count) -ForegroundColor Red
    }

    if ($Report.weather_status -eq "ok" -or $Report.weather_status -eq "cached") {
        Write-Host ("[OK] Open-Meteo: {0} | {1} C | atualizado {2} | campo alerts={3}" -f $Report.city, $Report.temp, $Report.updated_at, $Report.has_alerts_key) -ForegroundColor Green
    } else {
        Write-Host ("[ERRO] Open-Meteo: {0}" -f $Report.weather_error) -ForegroundColor Red
    }

    switch ([string]$Report.inmet_status) {
        "ok" {
            Write-Host ("[OK] INMET: {0} alerta(s) ativo(s)" -f $Report.alerts_count) -ForegroundColor Green
        }
        "cached" {
            Write-Host ("[OK] INMET (cache): {0} alerta(s) ativo(s)" -f $Report.alerts_count) -ForegroundColor Green
        }
        "skipped" {
            Write-Host "[OK] INMET: nao aplicavel (coordenadas fora do Brasil)" -ForegroundColor Yellow
        }
        "error" {
            Write-Host ("[ERRO] INMET: {0}" -f $Report.inmet_error) -ForegroundColor Red
            Write-Host ("       Log: {0}" -f $Report.inmet_log_path) -ForegroundColor Yellow
        }
        default {
            Write-Host ("[AVISO] INMET: status '{0}'" -f $Report.inmet_status) -ForegroundColor Yellow
        }
    }

    if (Test-Path $StartupLog) {
        Write-Host ("[AVISO] Existe {0}; verifique se houve erros antigos." -f $StartupLog) -ForegroundColor Yellow
    }

    return @{ ok = [bool]$Report.ok; report = $Report }
}

if ($SwapOnly) {
    Start-Sleep -Milliseconds 900
    Stop-SkyPanel
    Start-Sleep -Milliseconds 400
    $BuiltExe = Join-Path $RepoRoot "dist\sky-panel.exe"
    if (Test-Path $BuiltExe) {
        New-Item -ItemType Directory -Force -Path $InstallDir | Out-Null
        Copy-Item -Force $BuiltExe $InstalledExe
        if (-not (Test-Path $InstalledExe) -or ((Get-Item $InstalledExe).Length -le 0)) {
            Write-Host "Erro: falha ao copiar $InstalledExe." -ForegroundColor Red
            Finish 1
        }
        Reset-PyInstallerEnv
        $Proc = Start-Process -FilePath $InstalledExe -WorkingDirectory $InstallDir -PassThru
        Start-Sleep -Milliseconds 1200
        if ($Proc.HasExited) {
            Write-Host "Erro: $InstalledExe encerrou logo ao iniciar (codigo $($Proc.ExitCode))." -ForegroundColor Red
            Finish 1
        }
        Finish 0
    }
    Write-Host "Erro: $BuiltExe nao encontrado." -ForegroundColor Red
    Finish 1
}

Write-Host "Atualizando Sky Panel em: $RepoRoot (modo: $Mode)"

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
    $VerifyRes = Invoke-Verify -RunMode $Mode
    if (Get-Process -Name "sky-panel" -ErrorAction SilentlyContinue) {
        Write-Host "Dica: se o painel ja estiver aberto, clique no icone de atualizar ou reinicie para recarregar o cache em memoria." -ForegroundColor Yellow
    }
    if ($VerifyRes.ok) {
        Write-Host "Verificacao concluida: tudo certo!" -ForegroundColor Green
        Finish 0
    }
    Write-Host "Verificacao detectou problemas acima." -ForegroundColor Red
    Finish 1
}

Write-Host "Nova versao detectada: $OldHead -> $NewHead"
Stop-SkyPanel
Start-Sleep -Milliseconds 400

$PythonExe = ""
if ($Mode -eq "exe" -or $Rebuild) {
    Write-Host "Recompilando e reinstalando sky-panel.exe..."
    try {
        & (Join-Path $RepoRoot "windows\build.ps1")
        & (Join-Path $RepoRoot "windows\install.ps1") -NoStart
    } catch {
        Write-Host "Erro ao compilar/instalar: $_" -ForegroundColor Red
        Finish 1
    }
    $LaunchTarget = $InstalledExe
    $LaunchArgs = ""
    $LaunchDir = $InstallDir
    $VerifyMode = "exe"
} else {
    Write-Host "Atualizando dependencias Python..."
    $PythonExe = Find-RealPython
    if (-not $PythonExe) {
        Write-Host "Erro: Python 3.10+ real nao encontrado (ignore WindowsApps)." -ForegroundColor Red
        Finish 1
    }
    Write-Host "Usando Python: $PythonExe"
    & $PythonExe -m pip install -r (Join-Path $RepoRoot "windows\requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        Write-Host "Erro ao atualizar dependencias Python (pip codigo $LASTEXITCODE)." -ForegroundColor Red
        Finish 1
    }
    $PythonW = Join-Path (Split-Path -Parent $PythonExe) "pythonw.exe"
    $LaunchTarget = if (Test-Path $PythonW) { $PythonW } else { $PythonExe }
    $LaunchArgs = "`"$RepoRoot\windows\sky_panel_win.py`""
    $LaunchDir = $RepoRoot
    $VerifyMode = "python"
}

$VerifyRes = Invoke-Verify -RunMode $VerifyMode -PythonExe $PythonExe

New-Item -ItemType Directory -Force -Path $DataDir | Out-Null
$FlagObj = @{ from = $OldHead; to = $NewHead }
if ($null -ne $VerifyRes.report) {
    $FlagObj.verify = $VerifyRes.report
}
($FlagObj | ConvertTo-Json -Depth 5) | Set-Content -Path $FlagPath -Encoding UTF8

Write-Host "Iniciando Sky Panel..."
Reset-PyInstallerEnv
if ($LaunchArgs) {
    $Proc = Start-Process -FilePath $LaunchTarget -ArgumentList $LaunchArgs -WorkingDirectory $LaunchDir -PassThru
} else {
    $Proc = Start-Process -FilePath $LaunchTarget -WorkingDirectory $LaunchDir -PassThru
}
Start-Sleep -Milliseconds 1500
if ($Proc.HasExited) {
    Write-Host "ERRO: o Sky Panel encerrou logo ao iniciar (codigo $($Proc.ExitCode))." -ForegroundColor Red
    if (Test-Path $StartupLog) {
        Write-Host "--- $StartupLog ---" -ForegroundColor Yellow
        Get-Content -Path $StartupLog -Tail 30
    }
    Finish 1
}

if ($VerifyRes.ok) {
    Write-Host "Sky Panel atualizado e verificado com sucesso!" -ForegroundColor Green
    Finish 0
}
Write-Host "Sky Panel atualizado, mas a verificacao detectou problemas acima." -ForegroundColor Yellow
Finish 1
