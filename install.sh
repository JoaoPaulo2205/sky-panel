#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
CONFIG_HOME="${XDG_CONFIG_HOME:-$HOME/.config}"
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
STATE_HOME="${XDG_STATE_HOME:-$HOME/.local/state}"
CFG_DIR="$CONFIG_HOME/sky-panel"
ICONS_DST="$DATA_HOME/sky-panel/icons"
DYNAMIC_THEME="$STATE_HOME/theme/current/bt-ui.css"

USE_SYMLINK=0
NO_THEME=0
CHECK_ONLY=0
INSTALL_DEPS=0

usage() {
    cat <<'EOF'
Uso: ./install.sh [opções]

Opções:
  --check         Apenas verifica ambiente e dependências, sem instalar arquivos.
  --install-deps  Mostra o comando da distro detectada e pede confirmação antes de instalar.
  --symlink       Cria symlinks em ~/.local/bin apontando para este repositório (facilita git pull).
  --no-theme      Não cria ~/.config/sky-panel/theme.css (preserva tema dinâmico ou padrão embutido).
  -h, --help      Mostra esta ajuda.
EOF
}

for arg in "$@"; do
    case "$arg" in
        --symlink) USE_SYMLINK=1 ;;
        --no-theme) NO_THEME=1 ;;
        --check) CHECK_ONLY=1 ;;
        --install-deps) INSTALL_DEPS=1 ;;
        -h|--help) usage; exit 0 ;;
        *)
            echo "Opção desconhecida: $arg" >&2
            usage >&2
            exit 1
            ;;
    esac
done

detect_distro_name() {
    if [ -r /etc/os-release ]; then
        # shellcheck disable=SC1091
        . /etc/os-release
        echo "${PRETTY_NAME:-${NAME:-${ID:-Linux}}}"
    else
        echo "Linux"
    fi
}

PKG_MGR=""
INSTALL_CMD=""
detect_pkg_mgr() {
    if command -v pacman >/dev/null 2>&1; then
        PKG_MGR="pacman"
        INSTALL_CMD="sudo pacman -S --needed python python-gobject python-cairo gtk4 libadwaita gtk4-layer-shell waybar ttf-jetbrains-mono-nerd"
    elif command -v dnf >/dev/null 2>&1; then
        PKG_MGR="dnf"
        INSTALL_CMD="sudo dnf install python3 python3-gobject python3-cairo gtk4 libadwaita gtk4-layer-shell waybar"
    elif command -v apt-get >/dev/null 2>&1; then
        PKG_MGR="apt"
        INSTALL_CMD="sudo apt install python3 python3-gi python3-cairo gir1.2-gtk-4.0 gir1.2-adw-1 libgtk4-layer-shell0 gir1.2-gtk4layershell-1.0 waybar"
    elif command -v zypper >/dev/null 2>&1; then
        PKG_MGR="zypper"
        INSTALL_CMD="sudo zypper install python3 python3-gobject python3-cairo gtk4 typelib-1_0-Gtk-4_0 typelib-1_0-Adw-1 typelib-1_0-Gtk4LayerShell-1_0 waybar"
    elif command -v xbps-install >/dev/null 2>&1; then
        PKG_MGR="xbps"
        INSTALL_CMD="sudo xbps-install -S python3 python3-gobject python3-cairo gtk4 libadwaita gtk4-layer-shell waybar"
    elif command -v apk >/dev/null 2>&1; then
        PKG_MGR="apk"
        INSTALL_CMD="sudo apk add python3 py3-gobject3 py3-cairo gtk4.0 libadwaita gtk4-layer-shell waybar"
    fi
}

MISSING_REQUIRED=()
WARNINGS=()

check_deps() {
    MISSING_REQUIRED=()
    WARNINGS=()

    if command -v python3 >/dev/null 2>&1; then
        if ! python3 -B -c "import sys; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)"; then
            MISSING_REQUIRED+=("python3 >= 3.10")
        fi
    else
        MISSING_REQUIRED+=("python3")
    fi

    if command -v python3 >/dev/null 2>&1; then
        local probe_out
        probe_out="$(python3 -B - <<'PY'
import ctypes, importlib

def check_mod(name):
    try:
        importlib.import_module(name)
        return True
    except Exception:
        return False

def check_gi(ns, ver):
    try:
        import gi
        gi.require_version(ns, ver)
        importlib.import_module(f"gi.repository.{ns}")
        return True
    except Exception:
        return False

print("CAIRO=" + ("1" if check_mod("cairo") else "0"))
print("GI=" + ("1" if check_mod("gi") else "0"))
print("GTK4=" + ("1" if check_gi("Gtk", "4.0") else "0"))
print("ADW1=" + ("1" if check_gi("Adw", "1") else "0"))

ls_lib = False
for lib in ("libgtk4-layer-shell.so", "libgtk4-layer-shell.so.0"):
    try:
        ctypes.CDLL(lib)
        ls_lib = True
        break
    except OSError:
        continue
print("LAYER_SHELL=" + ("1" if (ls_lib and check_gi("Gtk4LayerShell", "1.0")) else "0"))
PY
        )"
        [[ "$probe_out" == *"CAIRO=1"* ]] || MISSING_REQUIRED+=("pycairo (python-cairo / python3-cairo)")
        [[ "$probe_out" == *"GI=1"* ]] || MISSING_REQUIRED+=("PyGObject (python-gobject / python3-gi)")
        [[ "$probe_out" == *"GTK4=1"* ]] || MISSING_REQUIRED+=("GTK4 (gir1.2-gtk-4.0 / gtk4)")
        [[ "$probe_out" == *"ADW1=1"* ]] || MISSING_REQUIRED+=("Libadwaita (gir1.2-adw-1 / libadwaita)")
        if [[ "$probe_out" != *"LAYER_SHELL=1"* ]]; then
            WARNINGS+=("gtk4-layer-shell ausente: o painel funcionará em modo janela flutuante comum (ex.: X11 / GNOME / KDE).")
        fi
    fi

    if ! command -v waybar >/dev/null 2>&1; then
        WARNINGS+=("waybar não encontrada: o script waybar-weather continuará disponível, mas precisa de uma barra compatível (ou execução direta do sky-panel).")
    fi

    if command -v fc-list >/dev/null 2>&1; then
        local families
        families="$(fc-list : family 2>/dev/null || true)"
        if [[ "${families,,}" != *nerd* ]]; then
            WARNINGS+=("Nenhuma Nerd Font detectada: o painel sky-panel usa SVGs próprios, mas o texto da Waybar (waybar-weather) precisa de uma Nerd Font.")
        fi
    fi
}

DISTRO_NAME="$(detect_distro_name)"
detect_pkg_mgr
check_deps

echo "Sistema detectado: $DISTRO_NAME (${PKG_MGR:-gerenciador não identificado})"
echo "Sessão: ${XDG_SESSION_TYPE:-desconhecida}${XDG_CURRENT_DESKTOP:+ ($XDG_CURRENT_DESKTOP)}"

if [ "${#MISSING_REQUIRED[@]}" -gt 0 ]; then
    echo
    echo "Dependências obrigatórias ausentes:"
    for item in "${MISSING_REQUIRED[@]}"; do
        echo "  - $item"
    done
    if [ -n "$INSTALL_CMD" ]; then
        echo
        echo "Comando sugerido ($PKG_MGR):"
        echo "  $INSTALL_CMD"
    fi
fi

if [ "${#WARNINGS[@]}" -gt 0 ]; then
    echo
    echo "Avisos (opcionais):"
    for warn in "${WARNINGS[@]}"; do
        echo "  - $warn"
    done
fi

if [ "$INSTALL_DEPS" -eq 1 ] && [ "${#MISSING_REQUIRED[@]}" -gt 0 ]; then
    if [ -z "$INSTALL_CMD" ]; then
        echo
        echo "Erro: gerenciador de pacotes não suportado para --install-deps." >&2
        exit 1
    fi
    echo
    read -r -p "Executar '$INSTALL_CMD'? [s/N] " reply
    case "${reply:-N}" in
        s|S|sim|SIM|y|Y|yes|YES)
            # shellcheck disable=SC2086
            $INSTALL_CMD
            check_deps
            ;;
        *)
            echo "Instalação de dependências cancelada."
            ;;
    esac
fi

if [ "$CHECK_ONLY" -eq 1 ]; then
    echo
    if [ "${#MISSING_REQUIRED[@]}" -gt 0 ]; then
        echo "Verificação concluída com dependências obrigatórias pendentes."
        exit 1
    fi
    echo "Verificação OK: todas as dependências obrigatórias estão instaladas."
    exit 0
fi

mkdir -p "$BIN_DIR" "$CFG_DIR" "$(dirname "$ICONS_DST")"

if [ "$USE_SYMLINK" -eq 1 ]; then
    ln -sfn "$REPO_DIR/bin/weather_core.py" "$BIN_DIR/weather_core.py"
    ln -sfn "$REPO_DIR/bin/waybar-weather" "$BIN_DIR/waybar-weather"
    ln -sfn "$REPO_DIR/bin/sky-panel" "$BIN_DIR/sky-panel"
    ln -sfn "$REPO_DIR/bin/sky-panel-tray" "$BIN_DIR/sky-panel-tray"
    rm -rf "$ICONS_DST"
    ln -sfn "$REPO_DIR/assets/icons" "$ICONS_DST"
    MODE_LBL="symlinks apontando para $REPO_DIR"
else
    install -m 644 "$REPO_DIR/bin/weather_core.py" "$BIN_DIR/weather_core.py"
    install -m 755 "$REPO_DIR/bin/waybar-weather" "$BIN_DIR/waybar-weather"
    install -m 755 "$REPO_DIR/bin/sky-panel" "$BIN_DIR/sky-panel"
    install -m 755 "$REPO_DIR/bin/sky-panel-tray" "$BIN_DIR/sky-panel-tray"
    rm -rf "$ICONS_DST"
    mkdir -p "$ICONS_DST"
    install -m 644 "$REPO_DIR/assets/icons/"*.svg "$ICONS_DST/"
    MODE_LBL="cópias"
fi

echo
if [ ! -f "$CFG_DIR/weather.json" ] && [ ! -f "$CONFIG_HOME/weather.json" ]; then
    install -m 644 "$REPO_DIR/config/weather.example.json" "$CFG_DIR/weather.json"
    echo "Criado $CFG_DIR/weather.json (ajuste lat, lon e city para a sua região)."
fi

if [ -f "$CFG_DIR/theme.css" ]; then
    echo "Mantido tema existente em $CFG_DIR/theme.css."
elif [ "$NO_THEME" -eq 1 ]; then
    echo "Criação de $CFG_DIR/theme.css ignorada (--no-theme)."
elif [ -f "$DYNAMIC_THEME" ]; then
    echo "Tema dinâmico detectado em $DYNAMIC_THEME — não criei $CFG_DIR/theme.css para não sobrescrevê-lo."
else
    install -m 644 "$REPO_DIR/config/theme.example.css" "$CFG_DIR/theme.css"
    echo "Criado $CFG_DIR/theme.css (personalize as cores se quiser)."
fi

echo "Instalado em $BIN_DIR ($MODE_LBL):"
echo "  - $BIN_DIR/weather_core.py"
echo "  - $BIN_DIR/waybar-weather"
echo "  - $BIN_DIR/sky-panel"
echo "  - $BIN_DIR/sky-panel-tray"
echo "  - $ICONS_DST (19 SVGs)"
echo
if [ "${#MISSING_REQUIRED[@]}" -gt 0 ]; then
    echo "Atenção: instale as dependências obrigatórias listadas acima antes de abrir o sky-panel."
elif command -v waybar >/dev/null 2>&1; then
    echo "Agora adicione o bloco de config/waybar.jsonc e os estilos de config/waybar.css na sua Waybar e recarregue-a."
else
    echo "Você já pode executar $BIN_DIR/sky-panel diretamente."
fi
