#!/usr/bin/env python3
"""weather_core — Núcleo multiplataforma de clima via Open-Meteo (apenas stdlib)."""

from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

APP_DIR_NAME = "sky-panel"
TTL_SEC = 600  # 10 min
INMET_TTL_SEC = 900  # 15 min
INMET_TIMEOUT_SEC = 12.0
INMET_ALERTS_URL = "https://apiprevmet3.inmet.gov.br/avisos/ativos"
_BRT_TZ = dt.timezone(dt.timedelta(hours=-3))
_LAST_WEATHER_STATUS: dict[str, Any] = {"state": "unknown", "error": ""}
_LAST_INMET_STATUS: dict[str, Any] = {"state": "unknown", "error": "", "count": 0, "in_brazil": None}

# WMO code -> (label_pt, nerd_day, nerd_night, svg_day, svg_night, css_class)
WMO_MAP: dict[int, tuple[str, str, str, str, str, str]] = {
    0: ("Ensolarado", "󰖙", "󰖔", "clear-day", "clear-night", "clear"),
    1: ("Poucas nuvens", "󰖕", "󰼱", "partly-cloudy-day", "partly-cloudy-night", "clear"),
    2: ("Parcialmente nublado", "󰖕", "󰼱", "partly-cloudy-day", "partly-cloudy-night", "cloudy"),
    3: ("Nublado", "󰖐", "󰖐", "cloudy", "cloudy", "cloudy"),
    45: ("Neblina", "󰖑", "󰖑", "fog", "fog", "cloudy"),
    48: ("Neblina densa", "󰖑", "󰖑", "fog", "fog", "cloudy"),
    51: ("Garoa leve", "󰖗", "󰖗", "drizzle", "drizzle", "rain"),
    53: ("Garoa", "󰖗", "󰖗", "drizzle", "drizzle", "rain"),
    55: ("Garoa forte", "󰖗", "󰖗", "drizzle", "drizzle", "rain"),
    56: ("Garoa gelada", "󰖗", "󰖗", "drizzle", "drizzle", "rain"),
    57: ("Garoa gelada forte", "󰖗", "󰖗", "drizzle", "drizzle", "rain"),
    61: ("Chuva leve", "󰖗", "󰖗", "rain", "rain", "rain"),
    63: ("Chuva", "󰖖", "󰖖", "heavy-rain", "heavy-rain", "rain"),
    65: ("Chuva forte", "󰖖", "󰖖", "heavy-rain", "heavy-rain", "rain"),
    66: ("Chuva congelante", "󰖖", "󰖖", "heavy-rain", "heavy-rain", "rain"),
    67: ("Chuva forte congelante", "󰖖", "󰖖", "heavy-rain", "heavy-rain", "rain"),
    71: ("Neve leve", "󰖘", "󰖘", "snow", "snow", "cloudy"),
    73: ("Neve", "󰖘", "󰖘", "snow", "snow", "cloudy"),
    75: ("Neve forte", "󰖘", "󰖘", "snow", "snow", "cloudy"),
    77: ("Granizo fino", "󰖘", "󰖘", "snow", "snow", "cloudy"),
    80: ("Pancadas leves", "󰖗", "󰖗", "rain", "rain", "rain"),
    81: ("Pancadas de chuva", "󰖖", "󰖖", "heavy-rain", "heavy-rain", "rain"),
    82: ("Pancadas fortes", "󰖖", "󰖖", "heavy-rain", "heavy-rain", "rain"),
    85: ("Pancadas de neve", "󰖘", "󰖘", "snow", "snow", "cloudy"),
    86: ("Neve forte", "󰖘", "󰖘", "snow", "snow", "cloudy"),
    95: ("Tempestade", "󰙾", "󰙾", "storm", "storm", "storm"),
    96: ("Tempestade com granizo", "󰙾", "󰙾", "storm", "storm", "storm"),
    99: ("Tempestade severa", "󰙾", "󰙾", "storm", "storm", "storm"),
}

SHORT_LABELS: dict[int, str] = {
    0: "Limpo",
    1: "Poucas nuvens",
    2: "Parc. nublado",
    3: "Nublado",
    45: "Neblina",
    48: "Neblina",
    51: "Garoa",
    53: "Garoa",
    55: "Garoa forte",
    61: "Chuva leve",
    63: "Chuva",
    65: "Chuva forte",
    80: "Pancadas",
    81: "Pancadas",
    82: "Chuva forte",
    95: "Tempestade",
    96: "Tempestade",
    99: "Tempestade",
}

WEEKDAYS_PT = ["Seg", "Ter", "Qua", "Qui", "Sex", "Sáb", "Dom"]


def get_config_dir() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
        return base / APP_DIR_NAME
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / APP_DIR_NAME


def get_config_candidates() -> tuple[Path, ...]:
    primary = get_config_dir() / "weather.json"
    if sys.platform == "win32":
        return (primary,)
    legacy = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "weather.json"
    return (primary, legacy)


def get_cache_path() -> Path:
    if sys.platform == "win32":
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
        return base / APP_DIR_NAME / "weather-data.json"
    return Path(os.environ.get("XDG_CACHE_HOME", Path.home() / ".cache")) / "weather-data.json"


def get_inmet_cache_path() -> Path:
    return get_cache_path().with_name("inmet-alerts.json")


def get_inmet_log_path() -> Path:
    return get_cache_path().with_name("inmet.log")


def get_weather_log_path() -> Path:
    return get_cache_path().with_name("weather.log")


def _write_status_log(path: Path, msg: str, max_lines: int = 20) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        line = f"[{stamp}] {msg}"
        lines: list[str] = []
        if path.is_file():
            try:
                lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
            except OSError:
                lines = []
        lines.append(line)
        lines = lines[-max_lines:]
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    except OSError:
        pass


def _clear_status_log(path: Path) -> None:
    try:
        if path.is_file():
            path.unlink()
    except OSError:
        pass


def get_last_status() -> dict[str, dict[str, Any]]:
    return {
        "weather": dict(_LAST_WEATHER_STATUS),
        "inmet": dict(_LAST_INMET_STATUS),
    }


def decode_wmo(code: int, is_day: bool) -> tuple[str, str, str, str, str]:
    """Retorna (label, short_label, nerd_icon, svg_key, css_class)."""
    label, day_ic, night_ic, svg_day, svg_night, cls = WMO_MAP.get(
        int(code), ("Nublado", "󰖐", "󰖐", "cloudy", "cloudy", "cloudy")
    )
    if int(code) == 0 and not is_day:
        label = "Céu limpo"
    if cls == "clear":
        cls = "clear-day" if is_day else "clear-night"
    icon = day_ic if is_day else night_ic
    svg_key = svg_day if is_day else svg_night
    short = SHORT_LABELS.get(int(code), label)
    if int(code) == 0 and not is_day:
        short = "Céu limpo"
    return label, short, icon, svg_key, cls


def fetch_json(url: str, timeout: float = 7.0) -> dict[str, Any]:
    req = urllib.request.Request(url, headers={"User-Agent": "sky-panel/1.1"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def save_config(lat: float, lon: float, city: str) -> Path:
    cfg_path = get_config_dir() / "weather.json"
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    payload = {"lat": round(float(lat), 5), "lon": round(float(lon), 5), "city": str(city).strip() or "Local"}
    tmp = cfg_path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    _atomic_replace(tmp, cfg_path)
    return cfg_path


def geolocate_ip() -> tuple[float, float, str] | None:
    try:
        geo = fetch_json("https://ipapi.co/json/", timeout=4.0)
        lat = geo.get("latitude")
        lon = geo.get("longitude")
        if lat is not None and lon is not None:
            region = geo.get("region_code") or geo.get("region") or ""
            city = str(geo.get("city") or "Local")
            label = f"{city} - {region}" if region else city
            return float(lat), float(lon), label
    except Exception:
        pass
    try:
        geo = fetch_json("https://ipwho.is/", timeout=4.0)
        if geo.get("success") and geo.get("latitude") is not None and geo.get("longitude") is not None:
            region = geo.get("region_code") or geo.get("region") or ""
            city = str(geo.get("city") or "Local")
            label = f"{city} - {region}" if region else city
            return float(geo["latitude"]), float(geo["longitude"]), label
    except Exception:
        pass
    try:
        geo = fetch_json("http://ip-api.com/json/?fields=status,city,region,lat,lon", timeout=4.0)
        if geo.get("status") == "success":
            region = geo.get("region") or ""
            city = str(geo.get("city") or "Local")
            label = f"{city} - {region}" if region else city
            return float(geo["lat"]), float(geo["lon"]), label
    except Exception:
        pass
    return None


def reverse_geocode(lat: float, lon: float) -> str:
    try:
        url = (
            "https://api.bigdatacloud.net/data/reverse-geocode-client?"
            + urllib.parse.urlencode({"latitude": lat, "longitude": lon, "localityLanguage": "pt"})
        )
        geo = fetch_json(url, timeout=5.0)
        city = str(geo.get("city") or geo.get("locality") or "").strip()
        sub = str(geo.get("principalSubdivisionCode") or geo.get("principalSubdivision") or "").strip()
        if "-" in sub:
            sub = sub.split("-")[-1].strip()
        if city:
            return f"{city} - {sub}" if sub and sub.lower() != city.lower() else city
    except Exception:
        pass
    return "Minha localização"


def get_coords() -> tuple[float, float, str] | None:
    for cfg_path in get_config_candidates():
        if cfg_path.is_file():
            try:
                c = json.loads(cfg_path.read_text(encoding="utf-8"))
                return float(c["lat"]), float(c["lon"]), str(c.get("city", "Local"))
            except Exception:
                continue
    return geolocate_ip()


def geocode_city(query: str, count: int = 5) -> list[dict[str, Any]]:
    q = query.strip()
    if len(q) < 2:
        return []
    url = (
        "https://geocoding-api.open-meteo.com/v1/search?"
        + urllib.parse.urlencode({"name": q, "count": count, "language": "pt", "format": "json"})
    )
    raw = fetch_json(url, timeout=6.0)
    results: list[dict[str, Any]] = []
    for item in raw.get("results") or []:
        name = str(item.get("name", "")).strip()
        admin = str(item.get("admin1", "")).strip()
        country = str(item.get("country_code", "")).strip()
        parts = [name]
        if admin and admin.lower() != name.lower():
            parts.append(admin)
        elif country:
            parts.append(country)
        results.append({
            "city": " - ".join(parts),
            "lat": float(item["latitude"]),
            "lon": float(item["longitude"]),
            "country": country,
        })
    return results


def _atomic_replace(src: Path, dst: Path, retries: int = 4) -> None:
    for attempt in range(retries):
        try:
            os.replace(src, dst)
            return
        except PermissionError:
            if attempt == retries - 1:
                raise
            time.sleep(0.08 * (attempt + 1))


def load_cache(ignore_ttl: bool = False) -> dict[str, Any] | None:
    cache_path = get_cache_path()
    if not cache_path.is_file():
        return None
    try:
        if not ignore_ttl and (time.time() - cache_path.stat().st_mtime) >= TTL_SEC:
            return None
        data = json.loads(cache_path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def save_cache(data: dict[str, Any]) -> None:
    cache_path = get_cache_path()
    try:
        cache_path.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache_path.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        _atomic_replace(tmp, cache_path)
    except Exception:
        pass


def _in_brazil_bbox(lat: float, lon: float) -> bool:
    return (-34.5 <= lat <= 5.5) and (-74.5 <= lon <= -32.0)


def _point_in_ring(lon: float, lat: float, ring: list[Any]) -> bool:
    n = len(ring)
    if n < 3:
        return False
    inside = False
    j = n - 1
    for i in range(n):
        xi, yi = float(ring[i][0]), float(ring[i][1])
        xj, yj = float(ring[j][0]), float(ring[j][1])
        if ((yi > lat) != (yj > lat)) and (lon < (xj - xi) * (lat - yi) / (yj - yi) + xi):
            inside = not inside
        j = i
    return inside


def _point_in_geojson(lat: float, lon: float, geom: dict[str, Any]) -> bool:
    gtype = geom.get("type")
    coords = geom.get("coordinates")
    if not isinstance(coords, list):
        return False
    if gtype == "Polygon" and coords:
        if not _point_in_ring(lon, lat, coords[0]):
            return False
        return not any(_point_in_ring(lon, lat, hole) for hole in coords[1:])
    if gtype == "MultiPolygon":
        for poly in coords:
            if isinstance(poly, list) and poly and _point_in_ring(lon, lat, poly[0]):
                if not any(_point_in_ring(lon, lat, hole) for hole in poly[1:]):
                    return True
    return False


def _parse_inmet_dt(raw: str) -> dt.datetime | None:
    s = str(raw or "").strip()
    if not s:
        return None
    for fmt in ("%Y-%m-%d %H:%M", "%Y-%m-%d %H:%M:%S"):
        try:
            return dt.datetime.strptime(s, fmt).replace(tzinfo=_BRT_TZ)
        except ValueError:
            continue
    return None


def _inmet_severity_level(id_sev: Any, label: str) -> int:
    try:
        num = int(id_sev)
        if num >= 8:
            return 3
        if num == 7:
            return 2
        if num == 6:
            return 1
    except (TypeError, ValueError):
        pass
    low = label.lower()
    if "grande perigo" in low:
        return 3
    if "perigo" in low and "potencial" not in low:
        return 2
    return 1


def _compact_inmet_items(raw_payload: dict[str, Any]) -> list[dict[str, Any]]:
    by_aviso: dict[str, dict[str, Any]] = {}
    for bucket in ("hoje", "futuro"):
        for item in raw_payload.get(bucket) or []:
            if not isinstance(item, dict) or item.get("encerrado"):
                continue
            pol = item.get("poligono")
            if isinstance(pol, str):
                try:
                    pol = json.loads(pol)
                except Exception:
                    continue
            if not isinstance(pol, dict) or pol.get("type") not in ("Polygon", "MultiPolygon"):
                continue
            aviso_id = str(item.get("id_aviso") or item.get("id") or "")
            seq = int(item.get("id_sequencia") or 0)
            prev = by_aviso.get(aviso_id)
            if prev is not None and prev.get("seq", -1) >= seq:
                continue
            title = str(item.get("descricao") or "Alerta meteorológico").strip()
            sev_label = str(item.get("severidade") or "Perigo Potencial").strip()
            by_aviso[aviso_id] = {
                "id": aviso_id or str(item.get("id") or ""),
                "seq": seq,
                "title": title,
                "severity": sev_label,
                "severity_level": _inmet_severity_level(item.get("id_severidade"), sev_label),
                "color": str(item.get("aviso_cor") or "").strip(),
                "start": str(item.get("inicio") or "").strip(),
                "end": str(item.get("fim") or "").strip(),
                "risks": [str(x).strip() for x in (item.get("riscos") or []) if str(x).strip()][:3],
                "instructions": [str(x).strip() for x in (item.get("instrucoes") or []) if str(x).strip()][:3],
                "poligono": pol,
            }
    return list(by_aviso.values())


def _load_inmet_cache(ignore_ttl: bool = False) -> list[dict[str, Any]] | None:
    cp = get_inmet_cache_path()
    if not cp.is_file():
        return None
    try:
        if not ignore_ttl and (time.time() - cp.stat().st_mtime) >= INMET_TTL_SEC:
            return None
        data = json.loads(cp.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else None
    except Exception:
        return None


def _save_inmet_cache(items: list[dict[str, Any]]) -> None:
    cp = get_inmet_cache_path()
    try:
        cp.parent.mkdir(parents=True, exist_ok=True)
        tmp = cp.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(items, ensure_ascii=False), encoding="utf-8")
        _atomic_replace(tmp, cp)
    except Exception:
        pass


def fetch_inmet_alerts(lat: float, lon: float, force: bool = False) -> list[dict[str, Any]]:
    """Retorna até 3 avisos oficiais ativos (ou próximas 24h) do INMET para (lat, lon) no Brasil."""
    in_br = _in_brazil_bbox(lat, lon)
    if not in_br:
        _LAST_INMET_STATUS.update({"state": "skipped", "error": "", "count": 0, "in_brazil": False})
        _clear_status_log(get_inmet_log_path())
        return []

    items = None if force else _load_inmet_cache(ignore_ttl=False)
    fetch_err = ""
    from_cache = items is not None
    if items is None:
        try:
            req = urllib.request.Request(
                INMET_ALERTS_URL,
                headers={"User-Agent": "Mozilla/5.0 (compatible; sky-panel/1.1)"},
            )
            with urllib.request.urlopen(req, timeout=INMET_TIMEOUT_SEC) as r:
                raw = json.loads(r.read().decode("utf-8"))
            if isinstance(raw, dict):
                items = _compact_inmet_items(raw)
                _save_inmet_cache(items)
                _clear_status_log(get_inmet_log_path())
            else:
                fetch_err = "Resposta inesperada da API INMET (JSON não é objeto)."
                _write_status_log(get_inmet_log_path(), fetch_err)
                items = _load_inmet_cache(ignore_ttl=True)
        except Exception as exc:
            fetch_err = f"{type(exc).__name__}: {exc}"
            _write_status_log(get_inmet_log_path(), fetch_err)
            items = _load_inmet_cache(ignore_ttl=True)
    if not items:
        if fetch_err:
            _LAST_INMET_STATUS.update({"state": "error", "error": fetch_err, "count": 0, "in_brazil": True})
        else:
            _LAST_INMET_STATUS.update(
                {"state": "cached" if from_cache else "ok", "error": "", "count": 0, "in_brazil": True}
            )
        return []

    now_utc = dt.datetime.now(dt.timezone.utc)
    horizon = now_utc + dt.timedelta(hours=24)
    matched: list[dict[str, Any]] = []
    for it in items:
        try:
            pol = it.get("poligono")
            if not isinstance(pol, dict) or not _point_in_geojson(lat, lon, pol):
                continue
            start_dt = _parse_inmet_dt(it.get("start", ""))
            end_dt = _parse_inmet_dt(it.get("end", ""))
            if end_dt is not None and now_utc > end_dt:
                continue
            if start_dt is not None and start_dt > horizon:
                continue
            upcoming = bool(start_dt is not None and start_dt > now_utc)
            end_lbl = end_dt.strftime("%d/%m %H:%M") if end_dt else ""
            start_lbl = start_dt.strftime("%d/%m %H:%M") if start_dt else ""
            matched.append({
                "id": str(it.get("id") or ""),
                "title": str(it.get("title") or "Alerta meteorológico"),
                "severity": str(it.get("severity") or "Perigo Potencial"),
                "severity_level": int(it.get("severity_level") or 1),
                "color": str(it.get("color") or ""),
                "start": start_lbl,
                "end": end_lbl,
                "upcoming": upcoming,
                "risks": list(it.get("risks") or []),
                "instructions": list(it.get("instructions") or []),
                "source": "INMET",
            })
        except Exception:
            continue

    matched.sort(key=lambda a: (a["severity_level"], not a["upcoming"], a["end"]), reverse=True)
    result = matched[:3]
    if fetch_err:
        _LAST_INMET_STATUS.update({"state": "error", "error": fetch_err, "count": len(result), "in_brazil": True})
    else:
        _LAST_INMET_STATUS.update(
            {"state": "cached" if from_cache else "ok", "error": "", "count": len(result), "in_brazil": True}
        )
    return result


def fetch_weather(force: bool = False) -> dict[str, Any] | None:
    if not force:
        cached = load_cache(ignore_ttl=False)
        if cached:
            _LAST_WEATHER_STATUS.update({"state": "cached", "error": ""})
            return cached
    try:
        coords = get_coords()
        if coords is None:
            err_msg = "Não foi possível determinar as coordenadas."
            _LAST_WEATHER_STATUS.update({"state": "error", "error": err_msg})
            _write_status_log(get_weather_log_path(), err_msg)
            return load_cache(ignore_ttl=True)
        lat, lon, city = coords
        url = (
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            "&current=temperature_2m,relative_humidity_2m,apparent_temperature,is_day,precipitation,weather_code,wind_speed_10m,cloud_cover"
            "&hourly=temperature_2m,precipitation_probability,weather_code,is_day"
            "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_probability_max,sunrise,sunset,uv_index_max"
            "&forecast_hours=8&forecast_days=8&timezone=auto&models=best_match"
        )
        raw = fetch_json(url, timeout=8.0)
        cur = raw["current"]
        hourly = raw.get("hourly", {})
        daily = raw.get("daily", {})

        is_day = bool(cur.get("is_day", 1))
        wcode = int(cur.get("weather_code", 3))
        status_label, status_short, icon, svg_key, css_cls = decode_wmo(wcode, is_day)
        temp = round(float(cur.get("temperature_2m", 0)))
        feels = round(float(cur.get("apparent_temperature", temp)))
        humidity = round(float(cur.get("relative_humidity_2m", 0)))
        wind = round(float(cur.get("wind_speed_10m", 0)))
        cloud = round(float(cur.get("cloud_cover", 0)))
        precip_now = float(cur.get("precipitation", 0.0))

        probs = [int(p or 0) for p in (hourly.get("precipitation_probability") or [0])[:4]]
        rain_prob = max(probs) if probs else 0

        hours_out = []
        h_times = hourly.get("time") or []
        h_temps = hourly.get("temperature_2m") or []
        h_probs = hourly.get("precipitation_probability") or []
        h_codes = hourly.get("weather_code") or []
        h_days = hourly.get("is_day") or []
        for i in range(min(6, len(h_times))):
            t_str = str(h_times[i])
            hhmm = t_str.split("T", 1)[1][:5] if "T" in t_str else t_str
            hc = int(h_codes[i]) if i < len(h_codes) else wcode
            hd = bool(h_days[i]) if i < len(h_days) else is_day
            _hl, _hs, h_icon, h_svg, _hcls = decode_wmo(hc, hd)
            hours_out.append({
                "time": hhmm,
                "temp": round(float(h_temps[i])) if i < len(h_temps) else temp,
                "rain_prob": int(h_probs[i] or 0) if i < len(h_probs) else 0,
                "icon": h_icon,
                "icon_key": h_svg,
            })

        def first(arr: list[Any], fallback: Any = None) -> Any:
            return arr[0] if isinstance(arr, list) and arr else fallback

        sr = str(first(daily.get("sunrise"), ""))
        ss = str(first(daily.get("sunset"), ""))
        sunrise = sr.split("T", 1)[1][:5] if "T" in sr else "—"
        sunset = ss.split("T", 1)[1][:5] if "T" in ss else "—"
        t_max = round(float(first(daily.get("temperature_2m_max"), temp)))
        t_min = round(float(first(daily.get("temperature_2m_min"), temp)))
        uv_max = round(float(first(daily.get("uv_index_max"), 0)))
        daily_rain = int(first(daily.get("precipitation_probability_max"), rain_prob) or 0)

        daily_out = []
        d_times = daily.get("time") or []
        d_codes = daily.get("weather_code") or []
        d_max = daily.get("temperature_2m_max") or []
        d_min = daily.get("temperature_2m_min") or []
        d_rain = daily.get("precipitation_probability_max") or []
        for i in range(1, min(8, len(d_times))):
            try:
                d_obj = dt.date.fromisoformat(str(d_times[i]))
                weekday = WEEKDAYS_PT[d_obj.weekday()]
                date_lbl = d_obj.strftime("%d/%m")
            except ValueError:
                weekday = str(d_times[i])
                date_lbl = ""
            dc = int(d_codes[i]) if i < len(d_codes) else wcode
            _dl, _ds, d_icon, d_svg, _dcls = decode_wmo(dc, True)
            daily_out.append({
                "weekday": weekday,
                "date": date_lbl,
                "icon": d_icon,
                "icon_key": d_svg,
                "status": _dl,
                "status_short": _ds,
                "temp_min": round(float(d_min[i])) if i < len(d_min) else t_min,
                "temp_max": round(float(d_max[i])) if i < len(d_max) else t_max,
                "rain_prob": int(d_rain[i] or 0) if i < len(d_rain) else 0,
            })

        try:
            alerts = fetch_inmet_alerts(lat, lon, force=force)
        except Exception as exc:
            err_msg = f"{type(exc).__name__}: {exc}"
            _LAST_INMET_STATUS.update(
                {"state": "error", "error": err_msg, "count": 0, "in_brazil": _in_brazil_bbox(lat, lon)}
            )
            _write_status_log(get_inmet_log_path(), err_msg)
            alerts = []

        data = {
            "city": city,
            "temp": temp,
            "feels_like": feels,
            "humidity": humidity,
            "wind_kmh": wind,
            "cloud_cover": cloud,
            "precip_mm": precip_now,
            "rain_prob": rain_prob,
            "daily_rain_prob": daily_rain,
            "temp_min": t_min,
            "temp_max": t_max,
            "uv_max": uv_max,
            "sunrise": sunrise,
            "sunset": sunset,
            "weather_code": wcode,
            "is_day": is_day,
            "status": status_label,
            "status_short": status_short,
            "icon": icon,
            "icon_key": svg_key,
            "css_class": css_cls,
            "hourly": hours_out,
            "daily": daily_out,
            "alerts": alerts,
            "source": "Open-Meteo (ECMWF / ICON / GFS)",
            "updated_at": dt.datetime.now().strftime("%H:%M"),
            "elevation_m": round(float(raw.get("elevation", 0))),
        }
        save_cache(data)
        _clear_status_log(get_weather_log_path())
        _LAST_WEATHER_STATUS.update({"state": "ok", "error": ""})
        return data
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {exc}"
        _LAST_WEATHER_STATUS.update({"state": "error", "error": err_msg})
        _write_status_log(get_weather_log_path(), err_msg)
        return load_cache(ignore_ttl=True)
