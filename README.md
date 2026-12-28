# Sky Panel

Plugin leve de clima com módulo para barra de status (Linux/Waybar), ícone na bandeja do sistema (Windows) e painel flutuante, alimentado pela API gratuita da [Open-Meteo](https://open-meteo.com/) (`best_match`: ECMWF / ICON / GFS) — sem precisar de API key.

![Linux](https://img.shields.io/badge/Linux-Wayland%20%2F%20Waybar-blue)
![Windows](https://img.shields.io/badge/Windows-pystray%20%2B%20WebView2-0078D6)
![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB)
![Licença](https://img.shields.io/badge/Licen%C3%A7a-MIT-green)

---

## Capturas de tela

> Exemplos com dados fictícios (`São Paulo - SP`). No Linux, o painel herda as cores do tema CSS configurado; no Windows, segue automaticamente o tema claro/escuro do sistema.

### Linux (GTK4 + Waybar)

| Painel principal | Busca de cidade (pinpoint + teclado) |
| --- | --- |
| ![Sky Panel Linux](assets/screenshots/linux-dark.png) | ![Busca no Linux](assets/screenshots/linux-search.png) |

### Windows (WebView2 — referência `520×426`)

| Tema escuro | Tema claro |
| --- | --- |
| ![Sky Panel Windows escuro](assets/screenshots/windows-dark.png) | ![Sky Panel Windows claro](assets/screenshots/windows-light.png) |

| Busca de cidade | Tela de atualização |
| --- | --- |
| ![Busca no Windows](assets/screenshots/windows-search.png) | ![Atualização no Windows](assets/screenshots/windows-update.png) |

---

## Status de suporte

| Plataforma | Status | Detalhes |
| --- | --- | --- |
| **Linux (Wayland + Waybar)** | Pronto | `waybar-weather` + `sky-panel` (GTK4 + `gtk4-layer-shell`) |
| **Linux (outros compositores / X11 / DEs)** | Pronto (tray universal) | `sky-panel-tray` (`StatusNotifierItem`/D-Bus) + `sky-panel` com os 19 SVGs próprios (sem exigir Waybar nem Nerd Font) |
| **Windows 10 / 11** | Pronto | `pystray` na bandeja + painel WebView2 (`pywebview`), SVGs próprios, tema claro/escuro automático e auto-atualização integrada |

---

## Recursos

- **Dados precisos sem API key:** consulta `api.open-meteo.com` usando `models=best_match` (combina ECMWF, ICON e GFS conforme a região).
- **Núcleo compartilhado (`bin/weather_core.py`):** 100% biblioteca padrão do Python — usado tanto no Linux quanto no Windows.
- **Cache local inteligente:** TTL de 10 minutos com fallback para o último cache válido caso esteja offline e retry automático em `PermissionError` no Windows.
- **Painel flutuante completo:**
  - Cabeçalho com cidade, condição, mín/máx, altitude e atualização manual com ícone giratório.
  - 4 cards principais: Temperatura, Sensação térmica, Situação e Chance de chuva.
  - Chips compactos: Umidade, Vento, Índice UV máximo e Nascer/Pôr do sol.
  - Previsão das **próximas 6 horas** e **próximos 7 dias** expansível/recolhível dentro de área rolável.
- **Alertas oficiais INMET (Brasil, opcional):** consulta `apiprevmet3.inmet.gov.br/avisos/ativos` (sem API key, cache de 15 min) via ponto-em-polígono GeoJSON puro em Python — zero chamadas fora do Brasil. Exibe banner expansível colorido (amarelo / laranja / vermelho) com riscos e instruções no Linux e no Windows, além de aviso na Waybar e na bandeja.
- **Linux (Waybar):** ícones WMO Nerd Font dinâmicos dia/noite na barra (`waybar-weather`) e tooltip detalhado.
- **Linux (painel + bandeja universal):** **20 ícones SVG próprios** no painel GTK4 (sem exigir Nerd Font), tema CSS dinâmico (`@bt_*`), busca de cidade com debounce (`500ms`), botão pinpoint (IP), navegação por teclado (`↑`/`↓`/`Tab`/`Enter`), skeleton loading, previsão de próxima atualização no rodapé e **`sky-panel-tray`** (D-Bus `StatusNotifierItem` com badge de temperatura) para KDE Plasma, XFCE, Cinnamon, Polybar e GNOME (extensão AppIndicator).
- **Windows:** **20 ícones SVG próprios** em `assets/icons/` (sem exigir Nerd Font), badge de temperatura na bandeja do sistema, tema claro/escuro automático do Windows (`AppsUseLightTheme`), busca de cidade com debounce (`500ms`), botão pinpoint, navegação por teclado, skeleton loading e auto-atualização com tela animada.

---

## Estrutura do repositório

```text
sky-panel/
├── assets/
│   ├── icons/                # 20 ícones SVG minimalistas (compartilhados entre Linux e Windows)
│   └── screenshots/          # Capturas de tela exibidas no README
├── bin/
│   ├── weather_core.py       # Núcleo multiplataforma (Open-Meteo, WMO, cache, geocoding)
│   ├── waybar-weather        # Adaptador JSON para Waybar (Linux)
│   ├── sky-panel             # Painel flutuante GTK4 + SVGs + gtk4-layer-shell opcional (Linux)
│   └── sky-panel-tray        # Ícone de bandeja universal StatusNotifierItem/D-Bus (Linux)
├── windows/
│   ├── sky_panel_win.py      # Bandeja pystray + painel WebView2 (Windows 10/11)
│   ├── panel.html            # Interface HTML/CSS/JS sem dependências externas
│   ├── requirements.txt      # pystray, Pillow, pywebview
│   ├── build.ps1             # Script PyInstaller para gerar dist\sky-panel.exe
│   ├── install.ps1           # Instala (EXE ou Python/pythonw) + ativa início automático
│   ├── update.ps1            # Script de atualização manual e swap de sky-panel.exe (-SwapOnly)
│   └── uninstall.ps1         # Remove atalhos e executável instalado
├── config/
│   ├── weather.example.json  # Exemplo de coordenadas fixas
│   ├── theme.example.css     # Exemplo de paleta CSS (@define-color bt_*)
│   ├── waybar.jsonc          # Snippet do módulo custom/weather
│   ├── waybar.css            # Snippet de estilos para a Waybar
│   ├── polybar.ini           # Snippet de módulo para Polybar (X11 / i3 / bspwm)
│   └── sky-panel-tray.desktop # Atalho XDG / autostart para GNOME, KDE, XFCE, Cinnamon
├── packaging/
│   └── aur/PKGBUILD          # Receita Arch Linux / AUR (sky-panel-git)
├── install.sh                # Instalador rápido para Linux
├── LICENSE                   # MIT
└── README.md
```

---

## Instalação no Linux (Wayland / Waybar)

### Dependências

- Python 3.10+
- GTK4 + Libadwaita + PyGObject (`python-gobject`) + PyCairo (`python-cairo` / `python3-cairo`)
- `gtk4-layer-shell` (para posicionar o painel como overlay no Wayland)
- `waybar`
- Fonte Nerd Font (ex.: `JetBrainsMono Nerd Font`)

**Arch Linux:**
```bash
sudo pacman -S python python-gobject python-cairo gtk4 libadwaita gtk4-layer-shell waybar ttf-jetbrains-mono-nerd
```

**Fedora:**
```bash
sudo dnf install python3 python3-gobject python3-cairo gtk4 libadwaita gtk4-layer-shell waybar
```

**Debian / Ubuntu:**
```bash
sudo apt install python3 python3-gi python3-cairo gir1.2-gtk-4.0 gir1.2-adw-1 libgtk4-layer-shell0 gir1.2-gtk4layershell-1.0 waybar
```

### Instalando

```bash
git clone https://github.com/JoaoPaulo2205/sky-panel.git
cd sky-panel
./install.sh
```

O `install.sh` detecta a distro/gerenciador de pacotes (`pacman`, `dnf`, `apt`, `zypper`, `xbps-install`, `apk`), valida as dependências obrigatórias (`python3 >= 3.10`, `pycairo`, `PyGObject`, `GTK4`, `Libadwaita`) e opcionais (`gtk4-layer-shell`, `waybar`, Nerd Font), e instala `weather_core.py`, `waybar-weather` e `sky-panel` em `~/.local/bin/`.

Opções úteis:
- `./install.sh --check` — apenas verifica o ambiente e dependências (sem copiar arquivos).
- `./install.sh --install-deps` — mostra o comando sugerido da sua distro e pede confirmação antes de instalar.
- `./install.sh --symlink` — cria symlinks para `bin/` (aí basta `git pull` para atualizar).
- `./install.sh --no-theme` — não cria `~/.config/sky-panel/theme.css`.

> **Tema dinâmico:** se `~/.local/state/theme/current/bt-ui.css` existir, o `install.sh` **não** cria `~/.config/sky-panel/theme.css` automaticamente para preservar seu tema dinâmico.

Depois adicione o módulo de [`config/waybar.jsonc`](config/waybar.jsonc) e os estilos de [`config/waybar.css`](config/waybar.css) na sua Waybar e recarregue:

```bash
pkill -SIGUSR2 waybar
```

### Usando fora da Waybar (KDE, XFCE, Cinnamon, GNOME, Polybar...)

O `sky-panel-tray` cria um ícone com a temperatura na bandeja via D-Bus (`StatusNotifierItem`, sem precisar de `AppIndicator3`/`GTK3` ou `Pillow`). Basta iniciar em segundo plano (ou copiar [`config/sky-panel-tray.desktop`](config/sky-panel-tray.desktop) para `~/.config/autostart/` — se instalou via `install.sh` e `~/.local/bin` não estiver no `PATH` da sessão, ajuste `Exec=` para o caminho completo):

```bash
~/.local/bin/sky-panel-tray &
```

- **Clique** no ícone abre o painel `sky-panel` (com SVGs próprios, sem precisar de Nerd Font).
- **Botão direito:** `Abrir painel`, `Atualizar agora`, `Abrir pasta de configuração` e `Sair`.
- Atualiza automaticamente a cada 10 minutos. *(No GNOME, ative a extensão **AppIndicator and KStatusNotifierItem Support**.)*

Para **Polybar** (X11 / i3 / bspwm) ou scripts de barra simples, use [`config/polybar.ini`](config/polybar.ini) e a flag `--plain` do `waybar-weather`:

```bash
~/.local/bin/waybar-weather --plain
```

### Empacotamento Arch Linux (AUR `PKGBUILD`)

Há uma receita pronta em [`packaging/aur/PKGBUILD`](packaging/aur/PKGBUILD) (`sky-panel-git`) que instala os scripts em `/usr/lib/sky-panel/`, symlinks em `/usr/bin/`, os 19 SVGs em `/usr/share/sky-panel/icons/` e o `.desktop` em `/usr/share/applications/`:

```bash
cd packaging/aur
makepkg -si
```

*(Empacotamento Flatpak fica para quando houver uma release versionada/tag.)*

### Atualizando (Linux)

Ainda não há auto-atualizador na interface Linux. Se instalou com `--symlink`, basta `git pull --ff-only && pkill -SIGRTMIN+8 -x waybar`. Caso contrário, atualize preservando seu `weather.json` e seu tema atual:

```bash
cd sky-panel && git pull --ff-only
install -m 644 bin/weather_core.py ~/.local/bin/weather_core.py
install -m 755 bin/waybar-weather ~/.local/bin/waybar-weather
install -m 755 bin/sky-panel ~/.local/bin/sky-panel
install -m 755 bin/sky-panel-tray ~/.local/bin/sky-panel-tray
install -m 644 assets/icons/*.svg ~/.local/share/sky-panel/icons/
pkill -SIGRTMIN+8 -x waybar
```

---

## Uso e build no Windows 10 / 11

> **Nota:** o cliente Windows usa **WebView2** (já incluído no Windows 10/11 atualizado), `pystray` e `Pillow` — leve, sem instalar runtimes pesados e sem privilégios de administrador.

### Instalação rápida (dependências + início automático)

```powershell
git clone https://github.com/JoaoPaulo2205/sky-panel.git
cd sky-panel
powershell -ExecutionPolicy Bypass -File windows\install.ps1
```

O `install.ps1`:
- Instala `windows\requirements.txt` (ou copia `dist\sky-panel.exe` para `%LOCALAPPDATA%\Programs\sky-panel\` se já tiver compilado).
- Cria atalho no **Menu Iniciar** e na pasta **Startup** (`shell:startup`) para iniciar sozinho ao ligar o Windows (usando `pythonw.exe` sem janela de console no modo Python).
- Inicia o Sky Panel imediatamente (use `-NoStart` ou `-NoStartup` se quiser pular).

- Um ícone com a temperatura atual aparece na **bandeja do sistema** (canto inferior direito).
- **Clique** no ícone para abrir/ocultar o painel.
- **Perder foco** (clicar fora) ou pressionar **`Esc`** oculta o painel de volta para a bandeja (se a tela de atualização finalizada estiver aberta, `Esc` fecha ela primeiro; caso contrário, também limpa/recolhe a busca).
- Clique no **nome da cidade** no cabeçalho para buscar (debounce de `500ms`), navegar com `↑`/`↓`/`Tab`/`Shift+Tab` + `Enter`, ou clicar no **botão pinpoint** para usar a localização do dispositivo (`navigator.geolocation` com fallback por IP). Ao selecionar, a busca é limpa e recolhida automaticamente.
- O rodapé e o tooltip da bandeja mostram o horário da **última atualização** e da **próxima atualização automática** (a cada 10 min).
- **Botão direito** no ícone da bandeja: `Abrir painel`, `Atualizar agora`, `Abrir pasta de configuração`, **`Atualizar sky-panel`** (atualiza em segundo plano sem abrir `cmd`, exibe barra de progresso com ícones animados e confirmação final com botão `OK`; no modo EXE usa `windows\update.ps1 -SwapOnly` para trocar o executável), `Sair` (encerra o app).

### Gerando executável único (`sky-panel.exe`) e já instalando

```powershell
powershell -ExecutionPolicy Bypass -File windows\build.ps1 -Install
```

Ou apenas compilar sem instalar:

```powershell
powershell -ExecutionPolicy Bypass -File windows\build.ps1
```

### Desinstalando

```powershell
powershell -ExecutionPolicy Bypass -File windows\uninstall.ps1
```

*(Adicione `-RemoveData` para apagar também `%APPDATA%\sky-panel` e `%LOCALAPPDATA%\sky-panel`.)*

### Caminhos no Windows

- Configuração: `%APPDATA%\sky-panel\weather.json`
- Metadados de instalação (`repo_dir` e `mode`): `%APPDATA%\sky-panel\install.json`
- Cache: `%LOCALAPPDATA%\sky-panel\weather-data.json`
- Log da última atualização: `%LOCALAPPDATA%\sky-panel\update.log`

---

## Configuração

### Localização (`weather.json`)

Ordem de leitura:
- **Linux:** `$XDG_CONFIG_HOME/sky-panel/weather.json` → `$XDG_CONFIG_HOME/weather.json` → geolocalização por IP (`ipapi.co` → `ipwho.is` → `ip-api.com`)
- **Windows:** `%APPDATA%\sky-panel\weather.json` → geolocalização por IP (`ipapi.co` → `ipwho.is` → `ip-api.com`) ou escolha pela busca/pinpoint no painel

Exemplo:
```json
{
  "lat": -23.5505,
  "lon": -46.6333,
  "city": "São Paulo - SP"
}
```

### Variáveis de ambiente e flags (Linux)

- `REFRESH=1` ou `--refresh` no `waybar-weather`: ignora o cache de 10 minutos e busca dados novos.
- `--plain` (ou `--text`) no `waybar-weather`: imprime apenas o texto puro (ex.: `󰖗  24°C  󰖗 35%`) para Polybar, tmux, i3blocks e similares.
- `XDG_CONFIG_HOME`, `XDG_CACHE_HOME`, `XDG_STATE_HOME`, `XDG_DATA_HOME`, `XDG_BIN_HOME`.

### Temas (Linux)

O `sky-panel` carrega a paleta nesta ordem:
1. `~/.config/sky-panel/theme.css`
2. `~/.local/state/theme/current/bt-ui.css`
3. Paleta escura padrão embutida

Variáveis suportadas (`@define-color`): `bt_bg`, `bt_bg_dark`, `bt_surface`, `bt_fg`, `bt_fg_muted`, `bt_accent`, `bt_border`, `bt_yellow`, `bt_blue`, `bt_red`. Veja [`config/theme.example.css`](config/theme.example.css).

---

## Feedback e contribuições

Críticas, sugestões, relatos de bug e correções são muito bem-vindos! Abra uma issue (ou envie um PR) pela aba [Issues do GitHub](https://github.com/JoaoPaulo2205/sky-panel/issues).

## Créditos e dados

- Dados meteorológicos: [Open-Meteo](https://open-meteo.com/) (ECMWF, ICON e GFS) e Open-Meteo Geocoding API.
- Alertas meteorológicos severos (Brasil): [INMET — Alert-AS](https://portal.inmet.gov.br/) (`apiprevmet3.inmet.gov.br/avisos/ativos`).
- Geolocalização de fallback (IP): [ipapi.co](https://ipapi.co/), [ipwho.is](https://ipwho.is/) e [ip-api.com](https://ip-api.com/).
- Geocodificação reversa (coordenadas → cidade): [BigDataCloud](https://www.bigdatacloud.com/).

## Licença

Distribuído sob a licença [MIT](LICENSE).
