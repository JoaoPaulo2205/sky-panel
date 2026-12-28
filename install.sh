#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="$(cd "$(dirname "$0")" && pwd)"
BIN_DIR="${XDG_BIN_HOME:-$HOME/.local/bin}"
CFG_DIR="${XDG_CONFIG_HOME:-$HOME/.config}/sky-panel"

mkdir -p "$BIN_DIR" "$CFG_DIR"

install -m 644 "$REPO_DIR/bin/weather_core.py" "$BIN_DIR/weather_core.py"
install -m 755 "$REPO_DIR/bin/waybar-weather" "$BIN_DIR/waybar-weather"
install -m 755 "$REPO_DIR/bin/sky-panel" "$BIN_DIR/sky-panel"

if [ ! -f "$CFG_DIR/weather.json" ] && [ ! -f "${XDG_CONFIG_HOME:-$HOME/.config}/weather.json" ]; then
    install -m 644 "$REPO_DIR/config/weather.example.json" "$CFG_DIR/weather.json"
    echo "Criado $CFG_DIR/weather.json (ajuste lat, lon e city para a sua região)."
fi

if [ ! -f "$CFG_DIR/theme.css" ]; then
    install -m 644 "$REPO_DIR/config/theme.example.css" "$CFG_DIR/theme.css"
    echo "Criado $CFG_DIR/theme.css (personalize as cores se quiser)."
fi

echo "Instalado em $BIN_DIR:"
echo "  - $BIN_DIR/weather_core.py"
echo "  - $BIN_DIR/waybar-weather"
echo "  - $BIN_DIR/sky-panel"
echo
echo "Agora adicione o bloco de config/waybar.jsonc e os estilos de config/waybar.css na sua Waybar e recarregue-a."
