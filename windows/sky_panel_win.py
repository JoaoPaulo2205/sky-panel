#!/usr/bin/env python3
"""sky_panel_win — Cliente leve para Windows (bandeja pystray + painel WebView2 via pywebview)."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import threading
import time
from pathlib import Path
from typing import Any

# Resolve recursos tanto no repositório quanto dentro de um bundle PyInstaller (_MEIPASS)
if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
    BASE_DIR = Path(sys._MEIPASS)  # type: ignore[attr-defined]
else:
    BASE_DIR = Path(__file__).resolve().parent.parent

BIN_DIR = BASE_DIR / "bin"
if str(BIN_DIR) not in sys.path:
    sys.path.insert(0, str(BIN_DIR))

import weather_core as wcore  # noqa: E402

ICONS_DIR = BASE_DIR / "assets" / "icons"
PANEL_HTML = BASE_DIR / "windows" / "panel.html"
WIN_W = 520
WIN_H = 415


def load_svgs() -> dict[str, str]:
    icons: dict[str, str] = {}
    if not ICONS_DIR.is_dir():
        return icons
    for svg_file in ICONS_DIR.glob("*.svg"):
        try:
            icons[svg_file.stem] = svg_file.read_text(encoding="utf-8").strip()
        except OSError:
            continue
    return icons


def detect_windows_theme() -> str:
    if sys.platform != "win32":
        return "auto"
    try:
        import winreg

        with winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        ) as key:
            val, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
            return "light" if int(val) == 1 else "dark"
    except Exception:
        return "dark"


def get_bottom_right_pos(w: int, h: int) -> tuple[int, int]:
    margin = 12
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            rect = wintypes.RECT()
            SPI_GETWORKAREA = 0x0030
            ctypes.windll.user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
            return max(0, rect.right - w - margin), max(0, rect.bottom - h - margin)
        except Exception:
            pass
    return 100, 100


def make_tray_image(temp: int | None, css_class: str):
    from PIL import Image, ImageDraw, ImageFont

    size = 64
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    bg_map = {
        "clear-day": (217, 150, 47, 255),
        "clear-night": (76, 110, 185, 255),
        "rain": (59, 130, 246, 255),
        "storm": (220, 68, 70, 255),
    }
    bg = bg_map.get(css_class, (71, 85, 105, 255))
    draw.rounded_rectangle([2, 2, size - 2, size - 2], radius=16, fill=bg)

    label = f"{temp}°" if temp is not None else "--"
    font = None
    for candidate in ("segoeui.ttf", "segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf"):
        try:
            font = ImageFont.truetype(candidate, 28)
            break
        except OSError:
            continue
    if font is None:
        font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(((size - tw) / 2, (size - th) / 2 - 2), label, fill=(255, 255, 255, 255), font=font)
    return img


class SkyPanelAPI:
    def __init__(self, controller: "SkyPanelController") -> None:
        self._ctl = controller

    def get_state(self) -> dict[str, Any]:
        return self._ctl.build_state()

    def refresh(self) -> dict[str, Any]:
        return self._ctl.do_refresh(force=True)

    def search_city(self, query: str) -> list[dict[str, Any]]:
        try:
            return wcore.geocode_city(query)
        except Exception:
            return []

    def set_city(self, lat: float, lon: float, city: str) -> dict[str, Any]:
        wcore.save_config(lat, lon, city)
        return self._ctl.do_refresh(force=True)

    def hide(self) -> None:
        self._ctl.hide_window()


class SkyPanelController:
    def __init__(self) -> None:
        self.icons = load_svgs()
        self.data: dict[str, Any] | None = wcore.load_cache(ignore_ttl=True)
        self.refreshing = False
        self.window = None
        self.tray = None
        self._visible = False
        self._stop_event = threading.Event()

    def build_state(self) -> dict[str, Any]:
        return {
            "icons": self.icons,
            "theme": detect_windows_theme(),
            "refreshing": self.refreshing,
            "data": self.data,
        }

    def push_state(self) -> None:
        if self.window is None:
            return
        try:
            payload = json.dumps(self.build_state(), ensure_ascii=False)
            self.window.evaluate_js(f"window.skySetState({payload})")
        except Exception:
            pass

    def update_tray(self) -> None:
        if self.tray is None:
            return
        d = self.data
        temp = int(d["temp"]) if d and "temp" in d else None
        cls = str(d.get("css_class", "cloudy")) if d else "cloudy"
        self.tray.icon = make_tray_image(temp, cls)
        if d:
            self.tray.title = f"{d.get('city', 'Local')} • {d.get('temp', '--')}°C • {d.get('status', '')}"
        else:
            self.tray.title = "Sky Panel — Sem dados"

    def do_refresh(self, force: bool = True) -> dict[str, Any]:
        self.refreshing = True
        self.push_state()
        fresh = wcore.fetch_weather(force=force)
        if fresh:
            self.data = fresh
        self.refreshing = False
        self.update_tray()
        self.push_state()
        return self.build_state()

    def show_window(self) -> None:
        if self.window is None:
            return
        x, y = get_bottom_right_pos(WIN_W, WIN_H)
        try:
            self.window.move(x, y)
            self.window.show()
            self._visible = True
            self.push_state()
        except Exception:
            pass

    def hide_window(self) -> None:
        if self.window is None:
            return
        try:
            self.window.hide()
            self._visible = False
        except Exception:
            pass

    def toggle_window(self) -> None:
        if self._visible:
            self.hide_window()
        else:
            self.show_window()

    def open_config_dir(self) -> None:
        cfg_dir = wcore.get_config_dir()
        cfg_dir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(cfg_dir))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(cfg_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _auto_loop(self) -> None:
        if wcore.load_cache(ignore_ttl=False) is None:
            self.do_refresh(force=True)
        while not self._stop_event.wait(wcore.TTL_SEC):
            self.do_refresh(force=True)

    def run(self) -> int:
        import pystray
        import webview

        api = SkyPanelAPI(self)
        x, y = get_bottom_right_pos(WIN_W, WIN_H)
        self.window = webview.create_window(
            "Sky Panel",
            url=PANEL_HTML.as_uri(),
            js_api=api,
            width=WIN_W,
            height=WIN_H,
            x=x,
            y=y,
            frameless=True,
            on_top=True,
            hidden=True,
            easy_drag=True,
            background_color="#1E1E2E" if detect_windows_theme() != "light" else "#F6F7FB",
        )

        def on_tray_open(_icon, _item=None) -> None:
            self.toggle_window()

        def on_tray_refresh(_icon, _item=None) -> None:
            threading.Thread(target=self.do_refresh, kwargs={"force": True}, daemon=True).start()

        def on_tray_cfg(_icon, _item=None) -> None:
            self.open_config_dir()

        def on_tray_quit(_icon, _item=None) -> None:
            self._stop_event.set()
            if self.tray is not None:
                self.tray.stop()
            if self.window is not None:
                try:
                    self.window.destroy()
                except Exception:
                    pass

        d = self.data
        init_img = make_tray_image(
            int(d["temp"]) if d and "temp" in d else None,
            str(d.get("css_class", "cloudy")) if d else "cloudy",
        )
        menu = pystray.Menu(
            pystray.MenuItem("Abrir painel", on_tray_open, default=True),
            pystray.MenuItem("Atualizar agora", on_tray_refresh),
            pystray.MenuItem("Abrir pasta de configuração", on_tray_cfg),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sair", on_tray_quit),
        )
        self.tray = pystray.Icon("sky-panel", init_img, "Sky Panel", menu)

        def start_tray() -> None:
            self.tray.run()

        threading.Thread(target=start_tray, daemon=True).start()
        threading.Thread(target=self._auto_loop, daemon=True).start()
        webview.start(debug=False)
        return 0


def main() -> int:
    if "--print-status" in sys.argv[1:]:
        ctl = SkyPanelController()
        print(json.dumps({"icons": len(ctl.icons), "theme": detect_windows_theme(), "config_dir": str(wcore.get_config_dir()), "cache_path": str(wcore.get_cache_path()), "has_data": ctl.data is not None}, ensure_ascii=False))
        return 0
    return SkyPanelController().run()


if __name__ == "__main__":
    raise SystemExit(main())
