param(
    [switch]$RemoveData
)

$ErrorActionPreference = "Stop"

$InstallDir = Join-Path $env:LOCALAPPDATA "Programs\sky-panel"
$PidPath = Join-Path $env:LOCALAPPDATA "sky-panel\sky-panel.pid"
$StartupLink = Join-Path ([Environment]::GetFolderPath("Startup")) "Sky Panel.lnk"
$MenuLink = Join-Path ([Environment]::GetFolderPath("Programs")) "Sky Panel.lnk"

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

foreach ($p in @($StartupLink, $MenuLink)) {
    if (Test-Path $p) {
        Remove-Item -Force $p
        Write-Host "Removido: $p"
    }
}

if (Test-Path $InstallDir) {
    Remove-Item -Recurse -Force $InstallDir
    Write-Host "Removido: $InstallDir"
}

if ($RemoveData) {
    foreach ($d in @((Join-Path $env:APPDATA "sky-panel"), (Join-Path $env:LOCALAPPDATA "sky-panel"))) {
        if (Test-Path $d) {
            Remove-Item -Recurse -Force $d
            Write-Host "Dados removidos: $d"
        }
    }
}

Write-Host "Desinstalacao concluida."
