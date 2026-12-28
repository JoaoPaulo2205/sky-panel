# Sky Panel

Plugin leve de clima com módulo para barra de status e painel flutuante, alimentado pela API gratuita da [Open-Meteo](https://open-meteo.com/) (`best_match`: ECMWF / ICON / GFS) — sem precisar de API key.

![Plataforma](https://img.shields.io/badge/Linux-Wayland%20%2F%20Waybar-blue)
![Windows](https://img.shields.io/badge/Windows-Planejado-yellow)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Licença](https://img.shields.io/badge/Licen%C3%A7a-MIT-green)

---

## Status de suporte

| Plataforma | Status | Detalhes |
| --- | --- | --- |
| **Linux (Wayland + Waybar)** | Pronto | `waybar-weather` + `sky-panel` em GTK4 + `gtk4-layer-shell` |
| **Linux (outros compositores / X11)** | Parcial | Sem `libgtk4-layer-shell`, o `sky-panel` abre como janela flutuante comum |
| **Windows 10 / 11** | Planejado | Ver seção [Compatibilidade com Windows (Roadmap)](#compatibilidade-com-windows-roadmap) |

---

## Recursos

- **Dados precisos sem API key:** consulta `api.open-meteo.com` usando `models=best_match` (combina ECMWF, ICON e GFS conforme a região).
- **Cache local inteligente:** salva em `~/.cache/weather-data.json` com TTL de 10 minutos e fallback para o último cache válido caso esteja offline.
- **Módulo compacto na barra (`waybar-weather`):**
  - Ícones dinâmicos por código WMO (dia e noite).
  - Temperatura atual e selo automático de chance de chuva quando há precipitação ou probabilidade >= 40%.
  - Classes CSS por condição (`clear-day`, `clear-night`, `cloudy`, `rain`, `storm`).
  - Tooltip detalhado (cidade, sensação térmica, mín/máx, chuva nas próximas 3h, umidade e vento).
- **Painel flutuante (`sky-panel`):**
  - Overlay sem bordas logo abaixo da Waybar (fecha com `Esc` ou clicando fora).
  - Cabeçalho com cidade, condição, mín/máx, altitude e botão de atualização com ícone giratório.
  - 4 cards principais: Temperatura, Sensação térmica, Situação e Chance de chuva.
  - Chips compactos: Umidade, Vento, Índice UV máximo e Nascer/Pôr do sol.
  - Previsão das **próximas 6 horas** com ícone, temperatura e chance de chuva.
  - Previsão dos **próximos 7 dias** expansível/recolhível dentro de área rolável (mantém a altura do painel compacto).
  - Suporte a tema dinâmico via variáveis CSS `@bt_*` (com paleta escura embutida caso nenhum arquivo de tema seja encontrado).

---

## Estrutura do repositório

```text
sky-panel/
├── bin/
│   ├── waybar-weather        # Coletor Open-Meteo + saída JSON para Waybar
│   └── sky-panel             # Painel flutuante GTK4 + gtk4-layer-shell
├── config/
│   ├── weather.example.json  # Exemplo de coordenadas fixas
│   ├── theme.example.css     # Exemplo de paleta CSS (@define-color bt_*)
│   ├── waybar.jsonc          # Snippet do módulo custom/weather
│   └── waybar.css            # Snippet de estilos para a Waybar
├── install.sh                # Instalador rápido para Linux
├── LICENSE                   # MIT
└── README.md
```

---

## Instalação (Linux / Waybar)

### Dependências

- Python 3.10+ (apenas biblioteca padrão no `waybar-weather`)
- GTK4 + Libadwaita + PyGObject (`python-gobject`)
- `gtk4-layer-shell` (para posicionar o painel como overlay no Wayland)
- `waybar`
- Fonte Nerd Font (ex.: `JetBrainsMono Nerd Font`) para renderizar os ícones WMO

**Arch Linux:**
```bash
sudo pacman -S python python-gobject gtk4 libadwaita gtk4-layer-shell waybar ttf-jetbrains-mono-nerd
```

**Fedora:**
```bash
sudo dnf install python3 python3-gobject gtk4 libadwaita gtk4-layer-shell waybar
```

**Debian / Ubuntu:**
```bash
sudo apt install python3 python3-gi gir1.2-gtk-4.0 gir1.2-adw-1 libgtk4-layer-shell0 gir1.2-gtk4layershell-1.0 waybar
```

*(No Fedora/Debian/Ubuntu, instale também uma Nerd Font como `JetBrainsMono Nerd Font`.)*

### Instalando

```bash
git clone https://github.com/JoaoPaulo2205/sky-panel.git
cd sky-panel
./install.sh
```

O script copia `waybar-weather` e `sky-panel` para `~/.local/bin/` e cria `~/.config/sky-panel/weather.json` e `~/.config/sky-panel/theme.css` (caso ainda não existam).

### Configuração da Waybar

1. Adicione `"custom/weather"` em `modules-right` (ou onde preferir) no `~/.config/waybar/config.jsonc` e cole o bloco de [`config/waybar.jsonc`](config/waybar.jsonc):

```jsonc
"custom/weather": {
    "exec": "~/.local/bin/waybar-weather",
    "return-type": "json",
    "interval": 600,
    "signal": 8,
    "on-click": "~/.local/bin/sky-panel",
    "on-click-right": "REFRESH=1 ~/.local/bin/waybar-weather && pkill -SIGRTMIN+8 waybar"
}
```

2. Cole os estilos de [`config/waybar.css`](config/waybar.css) no seu `~/.config/waybar/style.css` (ajuste as variáveis `@hover_bg`, `@accent_soft`, `@fg`, `@yellow`, `@blue` e `@red` caso sua Waybar não use esses nomes).

3. Recarregue a Waybar:
```bash
pkill -SIGUSR2 waybar
```

---

## Configuração

### Localização (`weather.json`)

O `waybar-weather` procura a configuração nesta ordem:
1. `$XDG_CONFIG_HOME/sky-panel/weather.json` (padrão: `~/.config/sky-panel/weather.json`)
2. `$XDG_CONFIG_HOME/weather.json` (compatibilidade)
3. Geolocalização automática por IP via `https://ipapi.co/json/` (se nenhum arquivo existir)

Exemplo:
```json
{
  "lat": -23.5505,
  "lon": -46.6333,
  "city": "São Paulo - SP"
}
```

### Variáveis de ambiente e flags

- `REFRESH=1` ou `--refresh` no `waybar-weather`: ignora o cache de 10 minutos e busca dados novos.
- `XDG_CONFIG_HOME`: diretório base de configuração.
- `XDG_CACHE_HOME`: diretório do cache (`weather-data.json`).
- `XDG_STATE_HOME`: usado como fallback para tema dinâmico em `theme/current/bt-ui.css`.
- `XDG_BIN_HOME`: diretório de instalação usado pelo `install.sh` (padrão: `~/.local/bin`).

### Temas

O `sky-panel` carrega a paleta nesta ordem:
1. `~/.config/sky-panel/theme.css`
2. `~/.local/state/theme/current/bt-ui.css`
3. Paleta escura padrão embutida

Variáveis suportadas (`@define-color`): `bt_bg`, `bt_bg_dark`, `bt_surface`, `bt_fg`, `bt_fg_muted`, `bt_accent`, `bt_border`, `bt_yellow`, `bt_blue`, `bt_red`. Veja [`config/theme.example.css`](config/theme.example.css).

---

## Compatibilidade com Windows (Roadmap)

A coleta de dados (`waybar-weather`) já é **Python puro** e quase toda multiplataforma, mas a interface (`sky-panel`) e a integração com a barra ainda dependem de tecnologias exclusivas do Linux/Wayland.

### O que precisa ser feito

1. **Separar núcleo e frontends**
   - Extrair a lógica de Open-Meteo, decodificação WMO, cache e configuração para um módulo reutilizável (`weather_core.py`).
   - Manter saídas específicas em adaptadores separados (Waybar JSON no Linux, tray/widget no Windows).

2. **Caminhos e arquivos multiplataforma**
   - No Windows, usar `%APPDATA%\sky-panel\weather.json` e `%LOCALAPPDATA%\sky-panel\weather-data.json` (via `platformdirs` ou detecção por `sys.platform`).
   - Tratar eventuais `PermissionError` temporários no `os.replace()` do cache.

3. **Substituir a camada de UI exclusiva do Wayland**
   - `libgtk4-layer-shell` (`Gtk4LayerShell`), `pkill -SIGRTMIN+8 waybar` e `~/.local/state/theme/current/bt-ui.css` não existem no Windows.
   - `PyGObject` + `GTK4` + `Libadwaita` é possível via MSYS2, mas pesado e difícil de empacotar para usuários finais.
   - Caminhos recomendados no Windows:
     - **Python leve:** `pystray` (bandeja do sistema com temperatura/ícone) + janela flutuante em **PySide6 (Qt6)**, **CustomTkinter** ou **PyWebView** (HTML/CSS/JS).
     - **Binário único moderno:** **Tauri** (Rust + frontend web) ou **WinUI 3 / WPF** (visual nativo Windows 11 com Mica/Acrylic).
     - **Barra de status no Windows:** integração direta com **YASB** (que consome JSON/Python de forma parecida com a Waybar) ou **Rainmeter**.

4. **Trocar ícones Nerd Font por SVG**
   - Os glifos PUA da Nerd Font (`󰖙`, `󰖗`, `󰖐`) aparecem como quadrados se o usuário não tiver a fonte instalada no Windows.
   - Embutir ícones **SVG** (ex.: Meteocons/Lucide) garante visual consistente sem exigir fontes extras.

5. **Tema automático do Windows**
   - Ler `AppsUseLightTheme` em `HKCU\Software\Microsoft\Windows\CurrentVersion\Themes\Personalize` para alternar entre claro e escuro automaticamente.

6. **Empacotamento e inicialização**
   - Gerar executável `.exe` com **PyInstaller / Nuitka** (ou build Tauri) via GitHub Actions.
   - Criar instalador (**Inno Setup** / `winget`) e opção de iniciar com o sistema (`shell:startup` ou chave `Run` no Registro).

7. **Melhorias gerais para ambos os sistemas**
   - Busca de cidade por nome usando a **Open-Meteo Geocoding API** (dispensando preencher `lat`/`lon` na mão).
   - Suporte a `°C` / `°F` e internacionalização (`pt-BR` / `en`).

---

## Créditos e dados

- Dados meteorológicos: [Open-Meteo](https://open-meteo.com/) (modelos ECMWF, ICON e GFS).
- Geolocalização de fallback: [ipapi.co](https://ipapi.co/).

## Licença

Distribuído sob a licença [MIT](LICENSE).
