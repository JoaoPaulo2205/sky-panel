#!/usr/bin/env python3
"""sky_panel_win — Cliente leve para Windows (bandeja pystray + painel WebView2 via pywebview)."""

from __future__ import annotations

import datetime as dt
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
WIN_H = 426
MARGIN_PX = 12


def get_install_meta_path() -> Path:
    return wcore.get_config_dir() / "install.json"


def get_pid_path() -> Path:
    return wcore.get_cache_path().parent / "sky-panel.pid"


def get_just_updated_path() -> Path:
    return wcore.get_cache_path().parent / "just-updated.json"


def get_update_log_path() -> Path:
    return wcore.get_cache_path().parent / "update.log"


def get_startup_log_path() -> Path:
    return wcore.get_cache_path().parent / "startup.log"


def get_verify_report_path() -> Path:
    return wcore.get_cache_path().parent / "verify.json"


def _shorten(text: str, limit: int = 120) -> str:
    clean = " ".join(str(text or "").split())
    return clean if len(clean) <= limit else clean[: limit - 1] + "…"


def build_health_report(data: dict[str, Any] | None, icons: dict[str, str]) -> dict[str, Any]:
    st = wcore.get_last_status()
    wst = st["weather"]
    ist = st["inmet"]
    has_alert_icon = "alert" in icons
    weather_ok = wst.get("state") in ("ok", "cached") and isinstance(data, dict) and "alerts" in data
    inmet_state = str(ist.get("state") or "unknown")
    inmet_ok = inmet_state in ("ok", "cached", "skipped")
    if isinstance(data, dict) and "alerts" in data and weather_ok:
        alerts_count = len(data.get("alerts") or [])
    else:
        alerts_count = int(ist.get("count") or 0)
    issues: list[str] = []
    if not has_alert_icon:
        issues.append("Ícone alert.svg ausente no bundle.")
    if not weather_ok:
        err = _shorten(wst.get("error") or "Cache de clima desatualizado ou indisponível.")
        issues.append(f"Clima: {err}")
    if inmet_state == "error":
        err = _shorten(ist.get("error") or "Falha ao consultar API do INMET.")
        issues.append(f"INMET: {err}")
    elif inmet_state == "unknown" and weather_ok:
        issues.append("INMET: verificação não executada.")
    ok = has_alert_icon and weather_ok and inmet_ok
    return {
        "ok": ok,
        "timestamp": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "icons_count": len(icons),
        "has_alert_icon": has_alert_icon,
        "base_dir": str(BASE_DIR),
        "config_dir": str(wcore.get_config_dir()),
        "cache_path": str(wcore.get_cache_path()),
        "inmet_cache_path": str(wcore.get_inmet_cache_path()),
        "inmet_log_path": str(wcore.get_inmet_log_path()),
        "weather_log_path": str(wcore.get_weather_log_path()),
        "city": str(data.get("city", "")) if isinstance(data, dict) else "",
        "temp": data.get("temp") if isinstance(data, dict) else None,
        "updated_at": str(data.get("updated_at", "")) if isinstance(data, dict) else "",
        "has_alerts_key": isinstance(data, dict) and "alerts" in data,
        "alerts_count": alerts_count,
        "weather_status": wst.get("state", "unknown"),
        "weather_error": str(wst.get("error") or ""),
        "inmet_status": inmet_state,
        "inmet_error": str(ist.get("error") or ""),
        "in_brazil": ist.get("in_brazil"),
        "issues": issues,
    }


def format_health_overlay(report: dict[str, Any], header: str) -> tuple[str, str, str]:
    """Retorna (status, title, message) para o overlay de atualização."""
    city = report.get("city") or "Local"
    temp = report.get("temp")
    temp_txt = f"{temp}°C" if temp is not None else "--"
    inmet_st = report.get("inmet_status")
    alerts_n = int(report.get("alerts_count") or 0)
    if report.get("ok"):
        if inmet_st == "skipped":
            inmet_txt = "INMET não aplicável fora do Brasil"
        else:
            lbl = "alerta INMET" if alerts_n == 1 else "alertas INMET"
            inmet_txt = f"{alerts_n} {lbl}"
        return "done", header, f"Cache verificado: {city} • {temp_txt} • {inmet_txt}."
    detail = " | ".join(report.get("issues") or ["Falha na verificação pós-atualização."])
    return "error", f"{header} (com aviso)", detail


def run_verify(refresh: bool = True) -> dict[str, Any]:
    icons = load_svgs()
    data = wcore.fetch_weather(force=True) if refresh else wcore.load_cache(ignore_ttl=True)
    # Se o Open-Meteo falhou mas temos coordenadas fixas no Brasil, testa o INMET mesmo assim
    if wcore.get_last_status()["weather"].get("state") == "error":
        coords = wcore.get_coords()
        if coords is not None:
            wcore.fetch_inmet_alerts(coords[0], coords[1], force=True)
    report = build_health_report(data, icons)
    try:
        vp = get_verify_report_path()
        vp.parent.mkdir(parents=True, exist_ok=True)
        vp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except OSError:
        pass
    return report


def log_startup_error(msg: str, show_dialog: bool = False) -> None:
    try:
        lp = get_startup_log_path()
        lp.parent.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with lp.open("a", encoding="utf-8") as f:
            f.write(f"[{stamp}] {msg}\n")
    except OSError:
        pass
    if show_dialog and sys.platform == "win32":
        try:
            import ctypes

            short = msg[-700:] if len(msg) > 700 else msg
            ctypes.windll.user32.MessageBoxW(
                0,
                f"Falha ao iniciar o Sky Panel.\nDetalhes em: {get_startup_log_path()}\n\n{short}",
                "Sky Panel — Erro",
                0x10,
            )
        except Exception:
            pass


def clean_pyinstaller_env() -> dict[str, str]:
    """Remove variáveis internas do PyInstaller para subprocessos/reinícios abrirem um _MEIPASS novo."""
    env = os.environ.copy()
    for key in list(env):
        if key.startswith("_PYI_") or key == "_MEIPASS2":
            env.pop(key, None)
    if getattr(sys, "frozen", False) and hasattr(sys, "_MEIPASS"):
        mei = os.path.normcase(os.path.normpath(str(sys._MEIPASS)))  # type: ignore[attr-defined]
        parts = [p for p in env.get("PATH", "").split(os.pathsep) if p and os.path.normcase(os.path.normpath(p)) != mei]
        env["PATH"] = os.pathsep.join(parts)
    env["PYINSTALLER_RESET_ENVIRONMENT"] = "1"
    return env


def get_hidden_popen_kwargs(cwd: str | Path) -> dict[str, Any]:
    kwargs: dict[str, Any] = {
        "cwd": str(cwd),
        "env": clean_pyinstaller_env(),
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.PIPE,
        "stderr": subprocess.STDOUT,
        "text": True,
        "encoding": "utf-8",
        "errors": "replace",
    }
    if sys.platform == "win32":
        si = subprocess.STARTUPINFO()
        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        si.wShowWindow = 0  # SW_HIDE
        kwargs["startupinfo"] = si
        kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
    return kwargs


def find_python_executables() -> tuple[str, str]:
    cur = Path(sys.executable)
    if cur.name.lower() == "pythonw.exe":
        py_cli = cur.with_name("python.exe")
        return (str(py_cli) if py_cli.is_file() else "python"), str(cur)
    py_w = cur.with_name("pythonw.exe")
    return str(cur), (str(py_w) if py_w.is_file() else str(cur))


def load_install_meta() -> dict[str, Any]:
    meta_path = get_install_meta_path()
    if meta_path.is_file():
        try:
            d = json.loads(meta_path.read_text(encoding="utf-8-sig"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {}


def resolve_update_script() -> Path | None:
    meta = load_install_meta()
    repo_dir = meta.get("repo_dir")
    if isinstance(repo_dir, str) and repo_dir:
        cand = Path(repo_dir) / "windows" / "update.ps1"
        if cand.is_file():
            return cand
    local_cand = BASE_DIR / "windows" / "update.ps1"
    if local_cand.is_file():
        return local_cand
    return None


def write_pid_file() -> None:
    try:
        pid_path = get_pid_path()
        pid_path.parent.mkdir(parents=True, exist_ok=True)
        pid_path.write_text(f"{os.getpid()}\n", encoding="utf-8")
    except OSError:
        pass


def remove_pid_file() -> None:
    try:
        pid_path = get_pid_path()
        if pid_path.is_file():
            pid_path.unlink()
    except OSError:
        pass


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


def build_initial_html(state: dict[str, Any]) -> str:
    raw_html = PANEL_HTML.read_text(encoding="utf-8")
    payload = json.dumps(state, ensure_ascii=False).replace("</", "<\\/")
    boot = f"<script>window.__SKY_INITIAL_STATE__ = {payload};</script>"
    if "</head>" in raw_html:
        return raw_html.replace("</head>", boot + "\n</head>", 1)
    return boot + raw_html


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


def get_cache_age_sec() -> float:
    cp = wcore.get_cache_path()
    if not cp.is_file():
        return float(wcore.TTL_SEC)
    try:
        return max(0.0, time.time() - cp.stat().st_mtime)
    except OSError:
        return float(wcore.TTL_SEC)


def format_next_refresh(next_ts: float) -> str:
    return dt.datetime.fromtimestamp(next_ts).strftime("%H:%M")


def get_bottom_right_pos_fallback(w: int, h: int) -> tuple[int, int]:
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            user32 = ctypes.windll.user32
            rect = wintypes.RECT()
            SPI_GETWORKAREA = 0x0030
            user32.SystemParametersInfoW(SPI_GETWORKAREA, 0, ctypes.byref(rect), 0)
            dpi = 96
            try:
                dpi = int(user32.GetDpiForSystem()) or 96
            except Exception:
                dpi = 96
            scale = dpi / 96.0
            win_w = int(round(w * scale))
            win_h = int(round(h * scale))
            margin = int(round(MARGIN_PX * scale))
            return max(0, rect.right - win_w - margin), max(0, rect.bottom - win_h - margin)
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
    draw.rounded_rectangle([0, 0, size - 1, size - 1], radius=12, fill=bg)

    # Sem o símbolo "°" no badge 16x16/24x24 para maximizar a leitura da temperatura
    label = f"{temp}" if temp is not None else "--"
    chosen = None
    for candidate in ("segoeuib.ttf", "arialbd.ttf", "segoeui.ttf", "DejaVuSans-Bold.ttf"):
        try:
            ImageFont.truetype(candidate, 40)
            chosen = candidate
            break
        except OSError:
            continue

    font = None
    if chosen is not None:
        max_w = size * 0.86
        max_h = size * 0.72
        font = ImageFont.truetype(chosen, 20)
        for fs in range(56, 18, -2):
            cand = ImageFont.truetype(chosen, fs)
            bbox = draw.textbbox((0, 0), label, font=cand)
            if (bbox[2] - bbox[0]) <= max_w and (bbox[3] - bbox[1]) <= max_h:
                font = cand
                break
    else:
        try:
            font = ImageFont.load_default(size=44)
        except TypeError:
            font = ImageFont.load_default()

    bbox = draw.textbbox((0, 0), label, font=font)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    tx = (size - tw) / 2 - bbox[0]
    ty = (size - th) / 2 - bbox[1]
    draw.text((tx, ty), label, fill=(255, 255, 255, 255), font=font)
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

    def locate_device(self, lat: float | None = None, lon: float | None = None) -> dict[str, Any]:
        if lat is not None and lon is not None:
            try:
                f_lat, f_lon = float(lat), float(lon)
            except (TypeError, ValueError):
                return {"error": "Coordenadas inválidas.", **self._ctl.build_state()}
            city = wcore.reverse_geocode(f_lat, f_lon)
            wcore.save_config(f_lat, f_lon, city)
            return self._ctl.do_refresh(force=True)
        coords = wcore.geolocate_ip()
        if coords is None:
            return {"error": "Não foi possível obter a localização do dispositivo.", **self._ctl.build_state()}
        f_lat, f_lon, city = coords
        wcore.save_config(f_lat, f_lon, city)
        return self._ctl.do_refresh(force=True)

    def hide(self) -> None:
        self._ctl.hide_window()

    def dismiss_update(self) -> dict[str, Any]:
        return self._ctl.dismiss_update()


class SkyPanelController:
    def __init__(self, start_hidden: bool = False) -> None:
        self.icons = load_svgs()
        self.data: dict[str, Any] | None = wcore.load_cache(ignore_ttl=True)
        self.refreshing = self.data is None
        self.window = None
        self.tray = None
        self._visible = False
        self._quitting = False
        self._hooked = False
        self._chrome_adjusted = False
        self._js_ready = False
        self._last_hide_ts = 0.0
        self._next_refresh_ts = time.time() + max(0.0, wcore.TTL_SEC - get_cache_age_sec())
        self._stop_event = threading.Event()
        self.update_state: dict[str, Any] | None = None
        self._show_on_ready = not start_hidden
        self._force_refresh_on_start = False
        self._verify_header_on_start = ""
        self._consume_just_updated()

    def _consume_just_updated(self) -> None:
        flag = get_just_updated_path()
        if not flag.is_file():
            return
        try:
            info = json.loads(flag.read_text(encoding="utf-8-sig"))
        except Exception:
            info = {}
        try:
            flag.unlink()
        except OSError:
            pass
        old_v = str(info.get("from", "")).strip()
        new_v = str(info.get("to", "")).strip()
        detail = f" ({old_v} → {new_v})" if (old_v and new_v and old_v != new_v) else ""
        header = f"Atualização concluída{detail}"
        verify = info.get("verify")
        if isinstance(verify, dict):
            st, title, msg = format_health_overlay(verify, header)
            self.update_state = {
                "active": True,
                "done": True,
                "status": st,
                "pct": 100,
                "title": title,
                "message": msg,
            }
        else:
            self.update_state = {
                "active": True,
                "done": False,
                "status": "running",
                "pct": 96,
                "title": header,
                "message": "Atualizando cache de clima e verificando alertas INMET...",
            }
            self._force_refresh_on_start = True
            self._verify_header_on_start = header
        self._show_on_ready = True

    def _is_updating(self) -> bool:
        return bool(self.update_state and self.update_state.get("active") and not self.update_state.get("done"))

    def dismiss_update(self) -> dict[str, Any]:
        self.update_state = None
        return self.build_state()

    def _set_update_state(
        self,
        *,
        active: bool,
        done: bool,
        status: str,
        pct: int,
        title: str,
        message: str,
    ) -> None:
        self.update_state = {
            "active": active,
            "done": done,
            "status": status,
            "pct": pct,
            "title": title,
            "message": message,
        }
        if self.tray is not None:
            if not done:
                self.tray.title = f"Sky Panel — {title} ({pct}%)"[:127]
            else:
                self.update_tray()
        self.push_state()

    def build_state(self) -> dict[str, Any]:
        return {
            "icons": self.icons,
            "theme": detect_windows_theme(),
            "refreshing": self.refreshing,
            "data": self.data,
            "next_refresh": format_next_refresh(self._next_refresh_ts),
            "ttl_min": max(1, wcore.TTL_SEC // 60),
            "update_state": self.update_state,
        }

    def push_state(self) -> None:
        if self.window is None or not self._js_ready:
            return
        try:
            payload = json.dumps(self.build_state(), ensure_ascii=False)
            self.window.evaluate_js(f"if (window.skySetState) window.skySetState({payload});")
        except Exception:
            pass

    def _tray_tooltip(self) -> str:
        d = self.data
        if not d:
            return f"Sky Panel — Sem dados\nPróx. atual.: {format_next_refresh(self._next_refresh_ts)}"
        city = str(d.get("city", "Local"))
        temp = d.get("temp", "--")
        upd = str(d.get("updated_at", "--:--"))
        nxt = format_next_refresh(self._next_refresh_ts)
        alerts = d.get("alerts") or []
        if alerts:
            top = alerts[0]
            txt = f"{city} • {temp}°C\n⚠ {top.get('title', 'Alerta')} • Próx. {nxt}"
        else:
            txt = f"{city} • {temp}°C\nAtualizado {upd} • Próx. {nxt}"
        return txt[:127]

    def update_tray(self) -> None:
        if self.tray is None:
            return
        d = self.data
        temp = int(d["temp"]) if d and "temp" in d else None
        cls = str(d.get("css_class", "cloudy")) if d else "cloudy"
        self.tray.icon = make_tray_image(temp, cls)
        self.tray.title = self._tray_tooltip()

    def do_refresh(self, force: bool = True) -> dict[str, Any]:
        self.refreshing = True
        self.push_state()
        fresh = wcore.fetch_weather(force=force)
        if fresh:
            self.data = fresh
        self._next_refresh_ts = time.time() + wcore.TTL_SEC
        self.refreshing = False
        self.update_tray()
        self.push_state()
        return self.build_state()

    def _run_on_form(self, fn) -> bool:
        if self.window is None or sys.platform != "win32":
            return False
        form = getattr(self.window, "native", None)
        if form is None:
            return False
        try:
            if getattr(form, "InvokeRequired", False):
                from System import Action  # type: ignore[import-not-found]

                form.BeginInvoke(Action(fn))
            else:
                fn()
            return True
        except Exception:
            return False

    def _adjust_client_size_winforms(self, form) -> None:
        """Compensa a moldura invisível do WinForms (Size vs ClientSize, ~16x39px em 100% DPI)."""
        if self._chrome_adjusted:
            return
        try:
            cs = form.ClientSize
            dw = max(0, int(form.Width) - int(cs.Width))
            dh = max(0, int(form.Height) - int(cs.Height))
            if (0 < dw <= 40) or (0 < dh <= 80):
                from System.Drawing import Size  # type: ignore[import-not-found]

                form.Size = Size(int(form.Width) + dw, int(form.Height) + dh)
            self._chrome_adjusted = True
        except Exception:
            pass

    def _position_bottom_right_winforms(self, form) -> None:
        """Usa WorkingArea e Width/Height do próprio WinForms — imune a divergência de DPI."""
        try:
            import ctypes
            from System.Drawing import Point  # type: ignore[import-not-found]
            from System.Windows.Forms import Screen  # type: ignore[import-not-found]

            self._adjust_client_size_winforms(form)
            wa = Screen.FromControl(form).WorkingArea
            scale = 1.0
            try:
                hwnd = int(form.Handle.ToInt64())
                dpi = int(ctypes.windll.user32.GetDpiForWindow(hwnd))
                if dpi > 0:
                    scale = dpi / 96.0
            except Exception:
                pass
            margin = int(round(MARGIN_PX * scale))
            x = max(int(wa.Left), int(wa.Right) - int(form.Width) - margin)
            y = max(int(wa.Top), int(wa.Bottom) - int(form.Height) - margin)
            form.Location = Point(x, y)
        except Exception:
            x, y = get_bottom_right_pos_fallback(WIN_W, WIN_H)
            try:
                self.window.move(x, y)  # type: ignore[union-attr]
            except Exception:
                pass

    def _hook_winforms_events(self) -> None:
        if self._hooked or self.window is None or sys.platform != "win32":
            return
        form = getattr(self.window, "native", None)
        if form is None:
            return

        def attach() -> None:
            if self._hooked:
                return
            self._hooked = True
            # Nao alterar ShowInTaskbar/FormBorderStyle aqui: no WinForms isso chama
            # RecreateHandle() e desacopla o WebView2 (deixando o painel em branco).
            try:
                form.TopMost = True
                form.KeyPreview = True
            except Exception:
                pass

            def on_deactivate(_sender, _args) -> None:
                if self._visible and not self._quitting and not self._is_updating():
                    self.hide_window()

            def on_key_down(_sender, args) -> None:
                try:
                    if str(args.KeyCode) == "Escape":
                        self.hide_window()
                except Exception:
                    pass

            try:
                form.Deactivate += on_deactivate
            except Exception:
                pass
            try:
                form.KeyDown += on_key_down
            except Exception:
                pass

        self._run_on_form(attach)

    def show_window(self) -> None:
        if self.window is None:
            return
        try:
            self.window.show()
        except Exception:
            pass
        self._visible = True

        def after_show() -> None:
            form = getattr(self.window, "native", None)
            if form is None:
                return
            self._hook_winforms_events()
            try:
                form.TopMost = True
                self._position_bottom_right_winforms(form)
                form.BringToFront()
                form.Activate()
                if form.ActiveControl is not None:
                    form.ActiveControl.Focus()
                else:
                    form.Focus()
            except Exception:
                pass

        self._run_on_form(after_show)
        threading.Thread(target=self.push_state, daemon=True).start()

    def hide_window(self) -> None:
        if self.window is None:
            return
        self._last_hide_ts = time.monotonic()
        self._visible = False
        try:
            self.window.hide()
        except Exception:
            pass

    def toggle_window(self) -> None:
        if self._visible:
            self.hide_window()
            return
        # Evita reabrir imediatamente se Deactivate acabou de ocultar ao clicar no ícone da bandeja
        if (time.monotonic() - self._last_hide_ts) < 0.35:
            return
        self.show_window()

    def open_config_dir(self) -> None:
        cfg_dir = wcore.get_config_dir()
        cfg_dir.mkdir(parents=True, exist_ok=True)
        if sys.platform == "win32":
            os.startfile(str(cfg_dir))  # type: ignore[attr-defined]
        else:
            subprocess.Popen(["xdg-open", str(cfg_dir)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)

    def _quit_app(self) -> None:
        self._quitting = True
        self._stop_event.set()
        remove_pid_file()
        if self.tray is not None:
            try:
                self.tray.stop()
            except Exception:
                pass
        if self.window is not None:
            try:
                self.window.destroy()
            except Exception:
                pass

    def run_self_update(self) -> None:
        if self._is_updating():
            self.show_window()
            return

        self._set_update_state(
            active=True,
            done=False,
            status="running",
            pct=12,
            title="Atualizando Sky Panel",
            message="Verificando atualizações...",
        )
        self.show_window()

        def worker() -> None:
            log_path = get_update_log_path()
            log_lines: list[str] = []

            def log(msg: str) -> None:
                log_lines.append(msg)
                try:
                    log_path.parent.mkdir(parents=True, exist_ok=True)
                    log_path.write_text("\n".join(log_lines) + "\n", encoding="utf-8")
                except OSError:
                    pass

            def run_step(cmd: list[str], cwd: Path, timeout: float = 180.0) -> tuple[int, str]:
                log(f"$ {' '.join(cmd)}")
                p = subprocess.run(cmd, timeout=timeout, **get_hidden_popen_kwargs(cwd))
                out = (p.stdout or "").strip()
                if out:
                    log(out)
                log(f"[rc={p.returncode}]")
                return p.returncode, out

            try:
                meta = load_install_meta()
                raw_repo = meta.get("repo_dir")
                repo_dir = Path(raw_repo) if (isinstance(raw_repo, str) and raw_repo and Path(raw_repo).is_dir()) else BASE_DIR
                mode = str(meta.get("mode") or ("exe" if getattr(sys, "frozen", False) else "python"))

                if not (repo_dir / ".git").exists():
                    self._set_update_state(
                        active=True,
                        done=True,
                        status="error",
                        pct=100,
                        title="Erro ao atualizar",
                        message="Repositório git não encontrado. Rode windows\\install.ps1 a partir do clone.",
                    )
                    return

                rc_old, old_head = run_step(["git", "rev-parse", "--short", "HEAD"], repo_dir, timeout=15.0)
                if rc_old != 0:
                    old_head = ""

                self._set_update_state(
                    active=True,
                    done=False,
                    status="running",
                    pct=35,
                    title="Atualizando Sky Panel",
                    message="Baixando atualizações do GitHub...",
                )
                rc_pull, pull_out = run_step(["git", "pull", "--ff-only"], repo_dir, timeout=60.0)
                if rc_pull != 0:
                    short_err = (pull_out.splitlines()[-1] if pull_out else "verifique sua conexão")[:120]
                    self._set_update_state(
                        active=True,
                        done=True,
                        status="error",
                        pct=100,
                        title="Erro ao atualizar",
                        message=f"Falha no git pull: {short_err}",
                    )
                    return

                _rc_new, new_head = run_step(["git", "rev-parse", "--short", "HEAD"], repo_dir, timeout=15.0)
                if old_head and new_head and old_head == new_head:
                    self._set_update_state(
                        active=True,
                        done=False,
                        status="running",
                        pct=75,
                        title=f"Tudo atualizado ({new_head})",
                        message="Atualizando cache e verificando alertas INMET...",
                    )
                    self.do_refresh(force=True)
                    report = build_health_report(self.data, self.icons)
                    st, title, msg = format_health_overlay(report, f"Tudo atualizado ({new_head})")
                    self._set_update_state(
                        active=True,
                        done=True,
                        status=st,
                        pct=100,
                        title=title,
                        message=msg,
                    )
                    return

                flag_path = get_just_updated_path()
                flag_path.parent.mkdir(parents=True, exist_ok=True)
                flag_path.write_text(
                    json.dumps({"from": old_head, "to": new_head}, ensure_ascii=False),
                    encoding="utf-8",
                )

                if mode == "exe":
                    self._set_update_state(
                        active=True,
                        done=False,
                        status="running",
                        pct=60,
                        title="Atualizando Sky Panel",
                        message="Recompilando executável (pode levar ~1 min)...",
                    )
                    rc_build, _ = run_step(
                        [
                            "powershell.exe",
                            "-NoProfile",
                            "-WindowStyle",
                            "Hidden",
                            "-ExecutionPolicy",
                            "Bypass",
                            "-File",
                            str(repo_dir / "windows" / "build.ps1"),
                        ],
                        repo_dir,
                        timeout=300.0,
                    )
                    if rc_build != 0:
                        try:
                            flag_path.unlink()
                        except OSError:
                            pass
                        self._set_update_state(
                            active=True,
                            done=True,
                            status="error",
                            pct=100,
                            title="Erro ao atualizar",
                            message="Falha ao recompilar sky-panel.exe. Veja detalhes em update.log.",
                        )
                        return

                    self._set_update_state(
                        active=True,
                        done=False,
                        status="running",
                        pct=92,
                        title="Atualizando Sky Panel",
                        message="Instalando nova versão e reiniciando...",
                    )
                    time.sleep(0.25)
                    swap_kwargs: dict[str, Any] = {
                        "cwd": str(repo_dir),
                        "env": clean_pyinstaller_env(),
                        "stdin": subprocess.DEVNULL,
                        "stdout": subprocess.DEVNULL,
                        "stderr": subprocess.DEVNULL,
                    }
                    if sys.platform == "win32":
                        si = subprocess.STARTUPINFO()
                        si.dwFlags |= subprocess.STARTF_USESHOWWINDOW
                        si.wShowWindow = 0
                        swap_kwargs["startupinfo"] = si
                        swap_kwargs["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                    subprocess.Popen(
                        [
                            "powershell.exe",
                            "-NoProfile",
                            "-WindowStyle",
                            "Hidden",
                            "-ExecutionPolicy",
                            "Bypass",
                            "-File",
                            str(repo_dir / "windows" / "update.ps1"),
                            "-SwapOnly",
                        ],
                        **swap_kwargs,
                    )
                    self._quit_app()
                    return

                py_cli, py_w = find_python_executables()
                self._set_update_state(
                    active=True,
                    done=False,
                    status="running",
                    pct=68,
                    title="Atualizando Sky Panel",
                    message="Atualizando dependências Python...",
                )
                rc_pip, _ = run_step(
                    [py_cli, "-m", "pip", "install", "-r", str(repo_dir / "windows" / "requirements.txt")],
                    repo_dir,
                    timeout=180.0,
                )
                if rc_pip != 0:
                    try:
                        flag_path.unlink()
                    except OSError:
                        pass
                    self._set_update_state(
                        active=True,
                        done=True,
                        status="error",
                        pct=100,
                        title="Erro ao atualizar",
                        message="Falha ao instalar dependências. Veja detalhes em update.log.",
                    )
                    return

                self._set_update_state(
                    active=True,
                    done=False,
                    status="running",
                    pct=92,
                    title="Atualizando Sky Panel",
                    message="Reiniciando Sky Panel...",
                )
                time.sleep(0.35)
                launch_kwargs: dict[str, Any] = {
                    "cwd": str(repo_dir),
                    "env": clean_pyinstaller_env(),
                    "stdin": subprocess.DEVNULL,
                    "stdout": subprocess.DEVNULL,
                    "stderr": subprocess.DEVNULL,
                }
                if sys.platform == "win32":
                    launch_kwargs["creationflags"] = (
                        getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
                        | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                    )
                subprocess.Popen([py_w, str(repo_dir / "windows" / "sky_panel_win.py"), "--hidden"], **launch_kwargs)
                self._quit_app()
            except Exception as exc:
                log(f"EXC: {exc!r}")
                self._set_update_state(
                    active=True,
                    done=True,
                    status="error",
                    pct=100,
                    title="Erro ao atualizar",
                    message=f"Erro inesperado: {exc}",
                )

        threading.Thread(target=worker, daemon=True).start()

    def _needs_initial_refresh(self) -> bool:
        if self._force_refresh_on_start or self.data is None:
            return True
        if get_cache_age_sec() >= wcore.TTL_SEC:
            return True
        daily_cache = self.data.get("daily")
        if not (isinstance(daily_cache, list) and daily_cache and daily_cache[0].get("status_short")):
            return True
        if "alerts" not in self.data:
            return True
        return False

    def _auto_loop(self) -> None:
        verify_header = self._verify_header_on_start
        if self._needs_initial_refresh():
            self._force_refresh_on_start = False
            self._verify_header_on_start = ""
            self.do_refresh(force=True)
            if verify_header and self._is_updating():
                report = build_health_report(self.data, self.icons)
                try:
                    vp = get_verify_report_path()
                    vp.parent.mkdir(parents=True, exist_ok=True)
                    vp.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
                except OSError:
                    pass
                st, title, msg = format_health_overlay(report, verify_header)
                self._set_update_state(
                    active=True,
                    done=True,
                    status=st,
                    pct=100,
                    title=title,
                    message=msg,
                )
        else:
            self._next_refresh_ts = time.time() + max(5.0, wcore.TTL_SEC - get_cache_age_sec())
            self.update_tray()
            self.push_state()
        while not self._stop_event.wait(30):
            if get_cache_age_sec() >= wcore.TTL_SEC:
                self.do_refresh(force=True)

    def run(self) -> int:
        import pystray
        import webview

        write_pid_file()
        api = SkyPanelAPI(self)
        x, y = get_bottom_right_pos_fallback(WIN_W, WIN_H)
        initial_html = build_initial_html(self.build_state())
        self.window = webview.create_window(
            "Sky Panel",
            html=initial_html,
            js_api=api,
            width=WIN_W,
            height=WIN_H,
            x=x,
            y=y,
            frameless=True,
            on_top=True,
            hidden=True,
            easy_drag=False,
            background_color="#1E1E2E" if detect_windows_theme() != "light" else "#F6F7FB",
        )

        def on_closing():
            if self._quitting:
                return True
            self.hide_window()
            return False

        def on_shown() -> None:
            self._hook_winforms_events()

        def on_loaded() -> None:
            self._js_ready = True
            self.push_state()
            if self._show_on_ready:
                self._show_on_ready = False
                self.show_window()

        self.window.events.closing += on_closing
        self.window.events.shown += on_shown
        self.window.events.loaded += on_loaded

        def on_tray_open(_icon, _item=None) -> None:
            self.toggle_window()

        def on_tray_refresh(_icon, _item=None) -> None:
            threading.Thread(target=self.do_refresh, kwargs={"force": True}, daemon=True).start()

        def on_tray_cfg(_icon, _item=None) -> None:
            self.open_config_dir()

        def on_tray_update(_icon, _item=None) -> None:
            self.run_self_update()

        def on_tray_quit(_icon, _item=None) -> None:
            self._quit_app()

        d = self.data
        init_img = make_tray_image(
            int(d["temp"]) if d and "temp" in d else None,
            str(d.get("css_class", "cloudy")) if d else "cloudy",
        )
        menu = pystray.Menu(
            pystray.MenuItem("Abrir painel", on_tray_open, default=True),
            pystray.MenuItem("Atualizar agora", on_tray_refresh),
            pystray.MenuItem("Abrir pasta de configuração", on_tray_cfg),
            pystray.MenuItem("Atualizar sky-panel", on_tray_update),
            pystray.Menu.SEPARATOR,
            pystray.MenuItem("Sair", on_tray_quit),
        )
        self.tray = pystray.Icon("sky-panel", init_img, self._tray_tooltip(), menu)

        def start_tray() -> None:
            try:
                self.tray.run()
            except Exception:
                import traceback

                log_startup_error(f"Tray error:\n{traceback.format_exc()}", show_dialog=False)

        webview_storage = wcore.get_cache_path().parent / "webview"
        webview_storage.mkdir(parents=True, exist_ok=True)
        threading.Thread(target=start_tray, daemon=True).start()
        threading.Thread(target=self._auto_loop, daemon=True).start()
        try:
            webview.start(debug=False, private_mode=False, storage_path=str(webview_storage))
        finally:
            remove_pid_file()
        return 0


def main() -> int:
    if "--verify" in sys.argv[1:]:
        report = run_verify(refresh=True)
        if sys.stdout is not None:
            try:
                print(json.dumps(report, ensure_ascii=False, indent=2))
            except Exception:
                pass
        return 0 if report.get("ok") else 2
    if "--print-status" in sys.argv[1:]:
        ctl = SkyPanelController(start_hidden=True)
        print(
            json.dumps(
                {
                    "icons": len(ctl.icons),
                    "has_alert_icon": "alert" in ctl.icons,
                    "theme": detect_windows_theme(),
                    "config_dir": str(wcore.get_config_dir()),
                    "cache_path": str(wcore.get_cache_path()),
                    "inmet_cache_path": str(wcore.get_inmet_cache_path()),
                    "has_data": ctl.data is not None,
                    "has_alerts_key": isinstance(ctl.data, dict) and "alerts" in ctl.data,
                    "alerts_count": len(ctl.data.get("alerts") or []) if isinstance(ctl.data, dict) else 0,
                    "next_refresh": format_next_refresh(ctl._next_refresh_ts),
                    "update_script": str(resolve_update_script() or ""),
                },
                ensure_ascii=False,
            )
        )
        return 0
    start_hidden = "--hidden" in sys.argv[1:] and "--show" not in sys.argv[1:]
    try:
        return SkyPanelController(start_hidden=start_hidden).run()
    except Exception:
        import traceback

        log_startup_error(f"Fatal startup error:\n{traceback.format_exc()}", show_dialog=True)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
