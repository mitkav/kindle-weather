"""Generate a 600x800 8-bit grayscale PNG weather dashboard (Design C) for Kindle 4 e-ink."""

from __future__ import annotations

import copy
import json
import math
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

WIDTH = 600
HEIGHT = 800

WHITE = 255
BLACK = 0
GRAY_DARK = 64
GRAY_MED = 120
GRAY_LIGHT = 195
GRAY_BG = 236

GAMELJNE_COORDS = (46.1225, 14.4875)
LJUBLJANA_COORDS = (46.0569, 14.5058)


def local_forecast_url(lat: float, lon: float) -> str:
    """Build Open-Meteo local forecast URL with hourly and 16-day daily fields."""
    return (
        f"https://api.open-meteo.com/v1/forecast"
        f"?latitude={lat}&longitude={lon}"
        f"&current=temperature_2m,apparent_temperature,relative_humidity_2m,pressure_msl,weather_code,wind_speed_10m,wind_gusts_10m,snowfall"
        f"&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,snowfall_sum,precipitation_probability_max,wind_speed_10m_max,wind_gusts_10m_max,sunrise,sunset,daylight_duration"
        f"&hourly=snowfall,weather_code,temperature_2m,relative_humidity_2m,precipitation,precipitation_probability,wind_speed_10m,wind_gusts_10m,pressure_msl"
        f"&past_days=1&forecast_days=16&timezone=Europe%2FLjubljana"
    )


GAMELJNE_URL = local_forecast_url(*GAMELJNE_COORDS)

PAGE_NAMES = ["Pregled", "Ljubljana", "Vogel", "Krvavec", "Nassfeld", "Obertauern", "Tignes"]

RESORTS = [
    ("Vogel", 46.2625, 13.8125, 1650),
    ("Krvavec", 46.2983, 14.5333, 1750),
    ("Nassfeld", 46.5608, 13.2756, 1800),
    ("Obertauern", 47.2489, 13.5586, 1900),
    ("Tignes", 45.4683, 6.9056, 2500),
]

DAYS_SL = ["Pon", "Tor", "Sre", "Čet", "Pet", "Sob", "Ned"]
MONTHS_SL = ["", "jan", "feb", "mar", "apr", "maj", "jun", "jul", "avg", "sep", "okt", "nov", "dec"]

SNOW_CODES = {71, 73, 75, 77, 85, 86}
FOG_CODES = {45, 48}
FREEZING_CODES = {56, 57, 66, 67}

WMO_LABELS_SL = {
    0: "Jasno",
    1: "Pretežno jasno",
    2: "Delno oblačno",
    3: "Oblačno",
    45: "Megla",
    48: "Ivje / megla",
    51: "Rahel ros",
    53: "Rosi",
    55: "Močan ros",
    56: "Žled (ros)",
    57: "Močan žled",
    61: "Rahel dež",
    63: "Dež",
    65: "Močan dež",
    66: "Žled",
    67: "Močan žled",
    71: "Rahel sneg",
    73: "Sneg",
    75: "Močan sneg",
    77: "Snežna zrna",
    80: "Rahle plohe",
    81: "Plohe",
    82: "Močne plohe",
    85: "Rahle sn. plohe",
    86: "Snežne plohe",
    95: "Nevihta",
    96: "Nevihta s točo",
    99: "Močna nevihta",
}


def fetch_json(url: str, retries: int = 3, timeout: int = 15) -> dict[str, Any]:
    """Fetch JSON from URL with retries."""
    last_err: Exception | None = None
    for attempt in range(retries):
        try:
            req = urllib.request.Request(url, headers={"User-Agent": "kindle-weather/2.0"})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8-sig"))
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_err = exc
            if attempt < retries - 1:
                time.sleep(2 * (attempt + 1))
    raise RuntimeError(f"Failed to fetch {url}: {last_err}")


def fetch_local_weather(lat: float, lon: float, label: str = "Local") -> dict[str, Any]:
    """Fetch local forecast prioritizing DWD ICON-D2 -> ICON-EU, with best_match backfill beyond day 5."""
    base_url = local_forecast_url(lat, lon)

    def _try_fetch(name: str, url: str) -> dict[str, Any] | None:
        try:
            return fetch_json(url)
        except RuntimeError as exc:
            print(f"WARN: failed to fetch {label} {name}: {exc}")
            return None

    d2 = _try_fetch("icon_d2", f"{base_url}&models=icon_d2")
    eu = _try_fetch("icon_eu", f"{base_url}&models=icon_eu")
    bm = _try_fetch("best_match", base_url)

    base = bm or eu or d2
    if base is None:
        raise RuntimeError(f"Failed to fetch {label} weather from icon_d2, icon_eu, and best_match")

    merged = copy.deepcopy(base)
    sources_low_to_high = [src for src in (bm, eu, d2) if src is not None]

    merged_current: dict[str, Any] = {}
    for src in sources_low_to_high:
        for k, v in src.get("current", {}).items():
            if v is not None:
                merged_current[k] = v
    merged["current"] = merged_current

    for section in ("daily", "hourly"):
        base_sec = merged.get(section, {})
        times = list(base_sec.get("time", []))
        keys = [k for k in base_sec.keys() if k != "time"]
        for k in keys:
            val_by_time: dict[str, Any] = {}
            for src in sources_low_to_high:
                sec = src.get(section, {})
                for t, v in zip(sec.get("time", []), sec.get(k, [])):
                    if v is not None:
                        val_by_time[t] = v
            base_sec[k] = [val_by_time.get(t) for t in times]

    has_d2 = d2 is not None and d2.get("current", {}).get("temperature_2m") is not None
    has_eu = eu is not None and eu.get("current", {}).get("temperature_2m") is not None
    if has_d2 and has_eu:
        model_label = "ICON-D2 / ICON-EU"
    elif has_d2:
        model_label = "ICON-D2"
    elif has_eu:
        model_label = "ICON-EU"
    else:
        model_label = "ECMWF / GFS"

    merged["_model_label"] = model_label
    print(f"{label} weather model: {model_label}")
    return merged


def fetch_gameljne() -> dict[str, Any]:
    """Fetch local Zgornje Gameljne forecast."""
    return fetch_local_weather(*GAMELJNE_COORDS, label="Zgornje Gameljne")


def fetch_ljubljana() -> dict[str, Any]:
    """Fetch local Ljubljana forecast."""
    return fetch_local_weather(*LJUBLJANA_COORDS, label="Ljubljana")


def load_fonts() -> dict[str, ImageFont.FreeTypeFont]:
    """Load bundled DejaVu fonts with OS fallbacks."""
    base = Path(__file__).resolve().parent
    reg_candidates = [
        base / "fonts" / "DejaVuSans.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"),
        Path(r"C:\Windows\Fonts\arial.ttf"),
    ]
    bold_candidates = [
        base / "fonts" / "DejaVuSans-Bold.ttf",
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path(r"C:\Windows\Fonts\arialbd.ttf"),
    ]
    reg_path = next((p for p in reg_candidates if p.exists()), None)
    bold_path = next((p for p in bold_candidates if p.exists()), None)
    if reg_path is None or bold_path is None:
        raise FileNotFoundError("No usable TrueType font found")

    specs = {
        "b84": (bold_path, 84),
        "b72": (bold_path, 72),
        "b48": (bold_path, 48),
        "b46": (bold_path, 46),
        "b44": (bold_path, 44),
        "b42": (bold_path, 42),
        "b38": (bold_path, 38),
        "b32": (bold_path, 32),
        "b28": (bold_path, 28),
        "b26": (bold_path, 26),
        "b24": (bold_path, 24),
        "b22": (bold_path, 22),
        "b20": (bold_path, 20),
        "b19": (bold_path, 19),
        "b18": (bold_path, 18),
        "b17": (bold_path, 17),
        "b16": (bold_path, 16),
        "b15": (bold_path, 15),
        "b14": (bold_path, 14),
        "b13": (bold_path, 13),
        "b12": (bold_path, 12),
        "b11": (bold_path, 11),
        "b10": (bold_path, 10),
        "r17": (reg_path, 17),
        "r16": (reg_path, 16),
        "r15": (reg_path, 15),
        "r14": (reg_path, 14),
        "r13": (reg_path, 13),
        "r12": (reg_path, 12),
        "r11": (reg_path, 11),
    }
    return {k: ImageFont.truetype(str(p), sz) for k, (p, sz) in specs.items()}


def fmt_date_sl(date_str: str) -> str:
    """Format YYYY-MM-DD as 'Pon, 7. dec'."""
    dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
    return f"{DAYS_SL[dt.weekday()]}, {dt.day}. {MONTHS_SL[dt.month]}"


def compute_refresh_times(gameljne: dict[str, Any]) -> tuple[str, str]:
    """Return (current_HH:MM, next_refresh_HH:MM) in local Europe/Ljubljana time (hourly at :17)."""
    utc_offset = int(gameljne.get("utc_offset_seconds", 3600))
    now_local = datetime.now(timezone.utc) + timedelta(seconds=utc_offset)
    if now_local.minute < 17:
        next_dt = now_local.replace(minute=17, second=0, microsecond=0)
    else:
        next_dt = (now_local + timedelta(hours=1)).replace(minute=17, second=0, microsecond=0)
    return f"{now_local:%H:%M}", f"{next_dt:%H:%M}"


def fmt_datetime_sl(dt_str: str) -> tuple[str, str]:
    """Format YYYY-MM-DDTHH:MM as ('Ned, 6. dec · 19:30', '06.12.2026 19:30')."""
    dt = datetime.strptime(dt_str[:16], "%Y-%m-%dT%H:%M")
    return (
        f"{DAYS_SL[dt.weekday()]}, {dt.day}. {MONTHS_SL[dt.month]} · {dt:%H:%M}",
        f"{dt:%d.%m.%Y %H:%M}",
    )


def sl_days_countdown(days: int) -> str:
    """Return Slovenian countdown phrase for N days ahead."""
    if days <= 0:
        return "Danes!"
    if days == 1:
        return "Jutri!"
    return f"Čez {days} {'dan' if days % 100 == 1 else 'dni'}"


def wmo_label(code: int | None) -> str:
    """Map WMO code to concise Slovenian weather string."""
    if code is None:
        return "Neznano"
    return WMO_LABELS_SL.get(int(code), "Spremenljivo")


def fit_text(draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: float) -> str:
    """Truncate text with ellipsis if wider than max_w."""
    if draw.textlength(text, font=font) <= max_w:
        return text
    t = text
    while len(t) > 1 and draw.textlength(t + "…", font=font) > max_w:
        t = t[:-1]
    return t + "…"


def draw_centered(
    draw: ImageDraw.ImageDraw,
    cx: float,
    y: float,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: int = BLACK,
) -> None:
    """Draw horizontally centered text."""
    w = draw.textlength(text, font=font)
    draw.text((cx - w / 2, y), text, font=font, fill=fill)


def draw_pill(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: int = BLACK,
    text_fill: int = WHITE,
    outline: int | None = None,
    pad_x: int = 8,
    h: int = 22,
) -> float:
    """Draw sharp rectangular badge pill with centered text and return width."""
    w = draw.textlength(text, font=font) + pad_x * 2
    draw.rectangle((x, y, x + w, y + h), fill=fill, outline=outline)
    bbox = draw.textbbox((0, 0), text, font=font)
    text_h = bbox[3] - bbox[1]
    ty = y + (h - text_h) / 2 - bbox[1]
    draw.text((x + pad_x, ty), text, font=font, fill=text_fill)
    return w


def draw_sun(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    stroke: int,
    fg: int = BLACK,
    bg: int = WHITE,
) -> None:
    """Draw sun icon centered at (cx, cy)."""
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=fg, width=stroke, fill=bg)
    inner, outer = r * 1.35, r * 1.85
    for k in range(8):
        ang = k * math.pi / 4
        draw.line(
            (
                cx + inner * math.cos(ang),
                cy + inner * math.sin(ang),
                cx + outer * math.cos(ang),
                cy + outer * math.sin(ang),
            ),
            fill=fg,
            width=stroke,
        )


def draw_cloud(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    s: float,
    stroke: int,
    fg: int = BLACK,
    bg: int = WHITE,
) -> None:
    """Draw crisp cloud centered around (cx, cy)."""
    puffs = [
        (cx - 24 * s, cy - 6 * s, cx - 2 * s, cy + 16 * s),
        (cx - 14 * s, cy - 20 * s, cx + 14 * s, cy + 8 * s),
        (cx + 2 * s, cy - 12 * s, cx + 26 * s, cy + 14 * s),
    ]
    for box in puffs:
        draw.ellipse(box, fill=bg)
    draw.rectangle((cx - 15 * s, cy - 1 * s, cx + 16 * s, cy + 16 * s), fill=bg)
    draw.arc((cx - 24 * s, cy - 6 * s, cx - 2 * s, cy + 16 * s), 90, 270, fill=fg, width=stroke)
    draw.arc((cx - 14 * s, cy - 20 * s, cx + 14 * s, cy + 8 * s), 185, 355, fill=fg, width=stroke)
    draw.arc((cx + 2 * s, cy - 12 * s, cx + 26 * s, cy + 14 * s), 275, 90, fill=fg, width=stroke)
    draw.line((cx - 13 * s, cy + 16 * s, cx + 14 * s, cy + 16 * s), fill=fg, width=stroke)


def draw_snowflake(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    color: int = BLACK,
    stroke: int = 2,
) -> None:
    """Draw crisp 6-branch vector snowflake."""
    for k in range(3):
        ang = k * math.pi / 3
        dx, dy = r * math.cos(ang), r * math.sin(ang)
        draw.line((cx - dx, cy - dy, cx + dx, cy + dy), fill=color, width=stroke)
    for k in range(6):
        ang = k * math.pi / 3
        bx, by = cx + r * 0.62 * math.cos(ang), cy + r * 0.62 * math.sin(ang)
        for sign in (-1, 1):
            ba = ang + sign * 0.75
            draw.line(
                (bx, by, bx + r * 0.28 * math.cos(ba), by + r * 0.28 * math.sin(ba)),
                fill=color,
                width=max(1, stroke - 1),
            )


def draw_weather_icon(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    size: float,
    code: int | None,
    fg: int = BLACK,
    bg: int = WHITE,
    cloud_back: int = GRAY_BG,
) -> None:
    """Draw a high-contrast e-ink weather icon in box (x, y, x+size, y+size)."""
    c = 0 if code is None else int(code)
    cx, cy = x + size / 2, y + size / 2
    s = size / 64.0
    stroke = max(1, round(2.5 * s))
    if size >= 30:
        stroke = max(2, stroke)

    if c == 0:
        draw_sun(draw, cx, cy, 13 * s, stroke, fg=fg, bg=bg)
    elif c in (1, 2):
        draw_sun(draw, cx - 10 * s, cy - 10 * s, 9.5 * s, stroke, fg=fg, bg=bg)
        draw_cloud(draw, cx + 4 * s, cy + 6 * s, s * 0.92, stroke, fg=fg, bg=bg)
    elif c == 3:
        draw_cloud(draw, cx - 5 * s, cy - 6 * s, s * 0.8, max(1, stroke - 1), fg=fg, bg=cloud_back)
        draw_cloud(draw, cx + 3 * s, cy + 4 * s, s * 1.0, stroke, fg=fg, bg=bg)
    elif c in FOG_CODES:
        draw_cloud(draw, cx, cy - 9 * s, s * 0.85, stroke, fg=fg, bg=bg)
        for row in range(3):
            yy = cy + (10 + row * 7) * s
            draw.line((cx - 20 * s, yy, cx + 20 * s, yy), fill=fg, width=stroke)
    elif c in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        draw_cloud(draw, cx, cy - 9 * s, s * 0.95, stroke, fg=fg, bg=bg)
        drops = [-12, 0, 12] if c in (53, 55, 63, 65, 81, 82) else [-7, 7]
        for dx in drops:
            x0 = cx + dx * s
            draw.line((x0, cy + 10 * s, x0 - 4 * s, cy + 21 * s), fill=fg, width=stroke)
    elif c in SNOW_CODES:
        draw_cloud(draw, cx, cy - 10 * s, s * 0.92, stroke, fg=fg, bg=bg)
        for dx in (-10, 10):
            draw_snowflake(draw, cx + dx * s, cy + 17 * s, 5.5 * s, color=fg, stroke=max(1, stroke - 1))
    elif c >= 95:
        draw_cloud(draw, cx, cy - 10 * s, s * 0.95, stroke, fg=fg, bg=bg)
        bolt = [
            (cx + 2 * s, cy + 6 * s),
            (cx - 6 * s, cy + 17 * s),
            (cx + 1 * s, cy + 17 * s),
            (cx - 4 * s, cy + 28 * s),
        ]
        draw.line(bolt, fill=fg, width=stroke + 1)
    else:
        draw_cloud(draw, cx, cy, s, stroke, fg=fg, bg=bg)


def draw_sun_horizon(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    w: float,
    h: float,
    rising: bool = True,
    fg: int | tuple[int, int, int] = BLACK,
    bg: int | tuple[int, int, int] = WHITE,
    stroke_col: int | tuple[int, int, int] | None = None,
) -> None:
    """Draw crisp sunrise/sunset horizon icon inside box (x, y, x+w, y+h)."""
    sc = fg if stroke_col is None else stroke_col
    stroke = max(1, round(w / 10))
    cx = x + w / 2
    hy = y + h * 0.88
    r = w * 0.27

    # Top chevron (^ for sunrise, v for sunset)
    ay = y + h * 0.08
    ah = h * 0.20
    aw = w * 0.16
    if rising:
        chev = [(cx - aw, ay + ah), (cx, ay), (cx + aw, ay + ah)]
    else:
        chev = [(cx - aw, ay), (cx, ay + ah), (cx + aw, ay)]
    draw.line(chev, fill=sc, width=stroke)

    # Diagonal sun rays framing the chevron
    r_in, r_out = r * 1.25, r * 1.65
    for deg in (200, 232, 308, 340):
        ang = math.radians(deg)
        draw.line(
            (
                cx + r_in * math.cos(ang),
                hy + r_in * math.sin(ang),
                cx + r_out * math.cos(ang),
                hy + r_out * math.sin(ang),
            ),
            fill=sc,
            width=max(1, stroke - (1 if stroke >= 3 else 0)),
        )

    # Half-sun dome + horizon baseline
    draw.pieslice((cx - r, hy - r, cx + r, hy + r), 180, 360, fill=bg, outline=sc, width=stroke)
    draw.line((x + 1, hy, x + w - 1, hy), fill=sc, width=stroke)


def draw_moon_icon(
    img: Image.Image,
    cx: float,
    cy: float,
    r: float,
    phase: float,
    lit_fill: int | tuple[int, int, int] = WHITE,
    dark_fill: int | tuple[int, int, int] = BLACK,
    outline: int | tuple[int, int, int] = BLACK,
) -> None:
    """Draw anti-aliased Northern Hemisphere moon phase disc onto L or RGB image."""
    def _rgba(col: int | tuple[int, ...]) -> tuple[int, int, int, int]:
        if isinstance(col, tuple):
            return (int(col[0]), int(col[1]), int(col[2]), 255)
        v = int(col)
        return (v, v, v, 255)

    scale = 4
    pad = 2
    tile_d = int(math.ceil((r + pad) * 2))
    hi_d = tile_d * scale
    c = hi_d / 2.0
    hr = r * scale

    tile = Image.new("RGBA", (hi_d, hi_d), (0, 0, 0, 0))
    td = ImageDraw.Draw(tile)
    lit_rgba = _rgba(lit_fill)
    dark_rgba = _rgba(dark_fill)
    out_rgba = _rgba(outline)

    td.ellipse((c - hr, c - hr, c + hr, c + hr), fill=dark_rgba)

    p = phase % 1.0
    is_new = p < 0.03 or p >= 0.97
    if not is_new:
        cos_a = math.cos(2.0 * math.pi * p)
        # Keep thin crescents (e.g. 2%-6%) visibly distinguishable from New Moon inside the border
        if cos_a > 0.76:
            cos_a = 0.76
        y_min = max(0, int(math.floor(c - hr)))
        y_max = min(hi_d - 1, int(math.ceil(c + hr)))
        for yy in range(y_min, y_max + 1):
            dy = yy + 0.5 - c
            if abs(dy) >= hr:
                continue
            half_w = math.sqrt(hr * hr - dy * dy)
            if p < 0.5:
                x0 = c + half_w * cos_a
                x1 = c + half_w
            else:
                x0 = c - half_w
                x1 = c - half_w * cos_a
            if x1 - x0 >= 0.5:
                td.line((x0, yy, x1, yy), fill=lit_rgba, width=1)

    td.ellipse((c - hr, c - hr, c + hr, c + hr), outline=out_rgba, width=max(3, round(1.1 * scale)))
    small = tile.resize((tile_d, tile_d), Image.Resampling.LANCZOS)

    paste_x = round(cx - tile_d / 2.0)
    paste_y = round(cy - tile_d / 2.0)
    paste_src = small.convert("L") if img.mode == "L" else small.convert("RGB")
    img.paste(paste_src, (paste_x, paste_y), small.getchannel("A"))


def extract_sun_info(gameljne: dict[str, Any], today_idx: int) -> dict[str, Any]:
    """Return sunrise, sunset, daylight duration, and change vs previous day."""
    daily = gameljne.get("daily", {})
    sunrises = daily.get("sunrise", [])
    sunsets = daily.get("sunset", [])
    durations = daily.get("daylight_duration", [])

    def _hhmm(arr: list[Any], idx: int) -> str:
        if 0 <= idx < len(arr) and arr[idx]:
            s = str(arr[idx])
            return s[11:16] if len(s) >= 16 else s[:5]
        return "--"

    sunrise = _hhmm(sunrises, today_idx)
    sunset = _hhmm(sunsets, today_idx)

    dur_today = durations[today_idx] if 0 <= today_idx < len(durations) else None
    if dur_today is not None:
        tot_min = round(float(dur_today) / 60.0)
        duration = f"{tot_min // 60}h {tot_min % 60:02d}m"
    else:
        duration = "--"

    delta_sec = 0
    if dur_today is not None:
        if today_idx > 0 and durations[today_idx - 1] is not None:
            delta_sec = round(float(dur_today) - float(durations[today_idx - 1]))
        elif today_idx + 1 < len(durations) and durations[today_idx + 1] is not None:
            delta_sec = round(float(durations[today_idx + 1]) - float(dur_today))

    if delta_sec == 0:
        delta_str = "0s"
    elif abs(delta_sec) < 60:
        delta_str = f"{delta_sec:+d}s"
    else:
        sign = "+" if delta_sec > 0 else "-"
        mins, secs = divmod(abs(delta_sec), 60)
        delta_str = f"{sign}{mins}m {secs:02d}s"

    return {
        "sunrise": sunrise,
        "sunset": sunset,
        "duration": duration,
        "delta_sec": delta_sec,
        "delta_str": delta_str,
    }


def compute_moon_phase(gameljne: dict[str, Any]) -> dict[str, Any]:
    """Compute moon phase & illumination via Jean Meeus Ch. 48 formula."""
    curr_time = gameljne.get("current", {}).get("time")
    utc_offset = int(gameljne.get("utc_offset_seconds", 3600))
    if curr_time:
        dt_local = datetime.strptime(str(curr_time)[:16], "%Y-%m-%dT%H:%M")
        dt_utc = (dt_local - timedelta(seconds=utc_offset)).replace(tzinfo=timezone.utc)
    else:
        dt_utc = datetime.now(timezone.utc)

    y, m = dt_utc.year, dt_utc.month
    d = dt_utc.day + (dt_utc.hour + dt_utc.minute / 60.0 + dt_utc.second / 3600.0) / 24.0
    if m <= 2:
        y -= 1
        m += 12
    a = y // 100
    b = 2 - a + a // 4
    jd = int(365.25 * (y + 4716)) + int(30.6001 * (m + 1)) + d + b - 1524.5
    t = (jd - 2451545.0) / 36525.0
    d_deg = (297.8501921 + 445267.1114034 * t - 0.0018819 * t**2 + t**3 / 545868.0 - t**4 / 113065000.0) % 360.0
    m_rad = math.radians((357.5291092 + 35999.0502909 * t - 0.0001536 * t**2) % 360.0)
    mp_rad = math.radians((134.9633964 + 477198.8675055 * t + 0.0087414 * t**2) % 360.0)
    d_rad = math.radians(d_deg)
    corr = (
        6.289 * math.sin(mp_rad)
        - 2.100 * math.sin(m_rad)
        + 1.274 * math.sin(2 * d_rad - mp_rad)
        + 0.658 * math.sin(2 * d_rad)
        + 0.214 * math.sin(2 * mp_rad)
        + 0.110 * math.sin(d_rad)
    )
    i_deg = 180.0 - d_deg - corr
    illum = max(0.0, min(1.0, (1.0 + math.cos(math.radians(i_deg))) / 2.0))
    phase = ((d_deg + corr) % 360.0) / 360.0

    if phase < 0.03 or phase >= 0.97:
        label = "Mlaj"
    elif phase < 0.22:
        label = "Rastoči srp"
    elif phase < 0.28:
        label = "Prvi krajec"
    elif phase < 0.47:
        label = "Rastoča luna"
    elif phase < 0.53:
        label = "Polna luna"
    elif phase < 0.72:
        label = "Padajoča luna"
    elif phase < 0.78:
        label = "Zadnji krajec"
    else:
        label = "Padajoči srp"

    illum_pct = round(illum * 100)
    return {
        "phase": phase,
        "illum_pct": illum_pct,
        "label": label,
        "short_label": f"{label} {illum_pct}%",
    }


def find_today_index(gameljne: dict[str, Any]) -> int:
    """Locate today's index in daily['time'] (important because past_days=1 shifts index 0 to yesterday)."""
    today_date = gameljne["current"]["time"][:10]
    dates: list[str] = gameljne["daily"]["time"]
    if today_date in dates:
        return dates.index(today_date)
    return 0


def detect_hazards(gameljne: dict[str, Any], today_idx: int, num_days: int = 4) -> list[list[str]]:
    """Return active hazard tags ['POLEDICA', 'MEGLA', 'VETROVNO'] for today + upcoming days."""
    daily = gameljne["daily"]
    hourly = gameljne["hourly"]
    by_date: dict[str, list[tuple[int, float, float]]] = {}
    for t, code, temp, hum in zip(
        hourly["time"],
        hourly["weather_code"],
        hourly["temperature_2m"],
        hourly["relative_humidity_2m"],
    ):
        by_date.setdefault(t[:10], []).append(
            (int(code or 0), float(temp or 0.0), float(hum or 0.0))
        )

    out: list[list[str]] = []
    max_days = len(daily["time"])
    for offset in range(num_days):
        idx = today_idx + offset
        if idx >= max_days:
            out.append([])
            continue
        d_str = daily["time"][idx]
        d_code = int(daily["weather_code"][idx] or 0)
        d_tmin = float(daily["temperature_2m_min"][idx] or 0.0)
        d_prec = float(daily["precipitation_sum"][idx] or 0.0)
        d_wmax = float(daily["wind_speed_10m_max"][idx] or 0.0)
        d_gmax = float(daily["wind_gusts_10m_max"][idx] or 0.0)
        h_rows = by_date.get(d_str, [])

        tags: list[str] = []
        has_freeze_code = d_code in FREEZING_CODES or any(c in FREEZING_CODES for c, _, _ in h_rows)
        has_frost_moist = d_tmin <= 1.0 and (
            d_prec >= 0.3
            or any(temp <= 0.5 and (hum >= 92 or c in FOG_CODES) for c, temp, hum in h_rows)
        )
        if has_freeze_code or has_frost_moist:
            tags.append("POLEDICA")

        fog_hours = sum(1 for c, _, _ in h_rows if c in FOG_CODES)
        if d_code in FOG_CODES or fog_hours >= 2:
            tags.append("MEGLA")

        if d_wmax >= 28.0 or d_gmax >= 45.0:
            tags.append("VETROVNO")

        out.append(tags)
    return out


def extract_pressure_6h(gameljne: dict[str, Any]) -> tuple[float, float, list[float], str]:
    """Return (current_hpa, delta_6h, series_7pts, trend_label)."""
    curr_t_hour = gameljne["current"]["time"][:13] + ":00"
    times: list[str] = gameljne["hourly"]["time"]
    pressures: list[float | None] = gameljne["hourly"]["pressure_msl"]

    if curr_t_hour in times:
        p_idx = times.index(curr_t_hour)
    else:
        p_idx = len(times) - 1

    raw_slice = pressures[max(0, p_idx - 6) : p_idx + 1]
    series = [float(p) for p in raw_slice if p is not None]
    cur_p = float(gameljne["current"].get("pressure_msl") or (series[-1] if series else 1013.0))
    if not series:
        series = [cur_p]
    delta = series[-1] - series[0]
    if delta >= 1.0:
        trend = "raste"
    elif delta <= -1.0:
        trend = "pada"
    else:
        trend = "stabilen"
    return cur_p, delta, series, trend


def find_next_snow(gameljne: dict[str, Any], today_idx: int) -> dict[str, Any]:
    """Scan upcoming 16 days (from today_idx) for next snow in Zgornje Gameljne."""
    daily = gameljne["daily"]
    hourly = gameljne["hourly"]
    dates = daily["time"]
    snow_sums = daily["snowfall_sum"]
    codes = daily["weather_code"]
    probs = daily["precipitation_probability_max"]
    t_mins = daily["temperature_2m_min"]

    hourly_snow: dict[str, float] = {}
    for t_str, s_val in zip(hourly["time"], hourly["snowfall"]):
        hourly_snow[t_str[:10]] = hourly_snow.get(t_str[:10], 0.0) + float(s_val or 0.0)

    snow_days: list[dict[str, Any]] = []
    for idx in range(today_idx, len(dates)):
        d_str = dates[idx]
        s_sum = float(snow_sums[idx] or 0.0)
        h_sum = hourly_snow.get(d_str, 0.0)
        code = codes[idx]
        if s_sum >= 0.1 or h_sum >= 0.05 or (code is not None and int(code) in SNOW_CODES):
            snow_days.append(
                {
                    "days_ahead": idx - today_idx,
                    "date": d_str,
                    "cm": max(s_sum, h_sum),
                    "prob": probs[idx],
                }
            )

    if snow_days:
        first = snow_days[0]
        cm = first["cm"]
        cm_txt = f"~{cm:.1f} cm".replace(".", ",") if cm >= 0.5 else "Rahel sneg"
        prob_txt = f" · Verjetnost {first['prob']}%" if first["prob"] is not None else ""
        extra = f" · Nato {fmt_date_sl(snow_days[1]['date'])}" if len(snow_days) > 1 else ""
        return {
            "has_snow": True,
            "headline": f"{sl_days_countdown(first['days_ahead'])} — {fmt_date_sl(first['date'])}",
            "detail": f"{cm_txt}{prob_txt}{extra}",
        }

    valid_mins = [
        (float(t_mins[i]), dates[i])
        for i in range(today_idx, len(dates))
        if t_mins[i] is not None
    ]
    cold_str = (
        f"Najnižja temp.: {round(min(valid_mins)[0])}°C ({fmt_date_sl(min(valid_mins)[1])})"
        if valid_mins
        else "V 16-dnevni napovedi ni sneženja."
    )
    return {
        "has_snow": False,
        "headline": "Brez snega v naslednjih 16 dneh",
        "detail": cold_str,
    }


def fetch_resorts() -> list[dict[str, Any]]:
    """Fetch snow depth, live weather, 7-day forecast, and next snow event for 5 resorts."""
    results: list[dict[str, Any]] = []
    for name, lat, lon, elev in RESORTS:
        url = (
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            f"&elevation={elev}"
            f"&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,wind_gusts_10m"
            f"&hourly=snow_depth,freezing_level_height,snowfall"
            f"&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,snowfall_sum,precipitation_probability_max,wind_speed_10m_max,wind_gusts_10m_max"
            f"&forecast_days=16&timezone=Europe%2FLjubljana"
        )
        d = fetch_json(url)
        curr = d.get("current", {})
        curr_time = str(curr.get("time", ""))

        daily = d["daily"]
        daily_dates: list[str] = daily["time"]
        today_date = curr_time[:10]
        today_idx = daily_dates.index(today_date) if today_date in daily_dates else 0

        hourly = d.get("hourly", {})
        h_times: list[str] = hourly.get("time", [])
        h_depths: list[float | None] = hourly.get("snow_depth", [])
        h_freeze: list[float | None] = hourly.get("freezing_level_height", [])

        cur_h_str = curr_time[:13] + ":00" if len(curr_time) >= 13 else ""
        cur_h_idx = h_times.index(cur_h_str) if cur_h_str in h_times else 0

        if cur_h_idx < len(h_depths) and h_depths[cur_h_idx] is not None:
            depth_cm = round(float(h_depths[cur_h_idx]) * 100)
        else:
            depths = [x for x in h_depths[:24] if x is not None]
            depth_cm = round(float(depths[0]) * 100) if depths else 0

        freezing_level_m: int | None = None
        if cur_h_idx < len(h_freeze) and h_freeze[cur_h_idx] is not None:
            freezing_level_m = round(float(h_freeze[cur_h_idx]) / 10.0) * 10
        else:
            valid_fl = [x for x in h_freeze[:24] if x is not None]
            if valid_fl:
                freezing_level_m = round(float(valid_fl[0]) / 10.0) * 10

        temp_now = round(float(curr["temperature_2m"])) if curr.get("temperature_2m") is not None else 0
        feels = round(float(curr.get("apparent_temperature") if curr.get("apparent_temperature") is not None else temp_now))
        wind = round(float(curr.get("wind_speed_10m") or 0))
        gust = round(float(curr.get("wind_gusts_10m") or wind))
        w_code = curr.get("weather_code")

        daily_snow: list[float | None] = daily["snowfall_sum"]
        daily_codes: list[int | None] = daily["weather_code"]

        first_i = next(
            (i for i in range(today_idx, len(daily_snow)) if float(daily_snow[i] or 0.0) >= 0.2),
            None,
        )
        if first_i is None:
            first_i = next(
                (
                    i
                    for i in range(today_idx, len(daily_snow))
                    if float(daily_snow[i] or 0.0) >= 0.1
                    or (daily_codes[i] is not None and int(daily_codes[i]) in SNOW_CODES)
                ),
                None,
            )

        if first_i is not None:
            total_cm = float(daily_snow[first_i] or 0.0)
            if total_cm >= 0.2:
                j = first_i + 1
                while j < len(daily_snow) and float(daily_snow[j] or 0.0) >= 0.2:
                    total_cm += float(daily_snow[j] or 0.0)
                    j += 1
            days_ahead = first_i - today_idx
            if days_ahead <= 0:
                date_part = "Danes"
            elif days_ahead == 1:
                date_part = "Jutri"
            else:
                dt = datetime.strptime(daily_dates[first_i][:10], "%Y-%m-%d")
                date_part = f"{dt.day}. {MONTHS_SL[dt.month]}"
            amt_part = f"~{round(total_cm)} cm" if total_cm >= 1.0 else "<1 cm"
            next_snow_label = f"Sneg: {date_part} ({amt_part})"
            has_next_snow = True
        else:
            next_snow_label = "Brez snega (16 dni)"
            has_next_snow = False

        # Index hourly snow_depth & freezing_level_height by date for 7-day breakdown
        depth_by_date: dict[str, list[tuple[str, float]]] = {}
        freeze_by_date: dict[str, list[tuple[str, float]]] = {}
        for idx_h, t_str in enumerate(h_times):
            d_key = t_str[:10]
            if idx_h < len(h_depths) and h_depths[idx_h] is not None:
                depth_by_date.setdefault(d_key, []).append((t_str, float(h_depths[idx_h])))
            if idx_h < len(h_freeze) and h_freeze[idx_h] is not None:
                freeze_by_date.setdefault(d_key, []).append((t_str, float(h_freeze[idx_h])))

        days: list[dict[str, Any]] = []
        prev_depth = depth_cm
        for offset in range(1, 8):
            idx = today_idx + offset
            if idx >= len(daily_dates):
                break
            d_str = daily_dates[idx]
            d_depths = depth_by_date.get(d_str, [])
            evening_depth = next((v for t_s, v in d_depths if t_s[11:16] == "18:00"), None)
            if evening_depth is not None:
                day_depth_cm = round(evening_depth * 100)
            elif d_depths:
                day_depth_cm = round(d_depths[-1][1] * 100)
            else:
                day_depth_cm = prev_depth
            prev_depth = day_depth_cm

            d_freezes = freeze_by_date.get(d_str, [])
            noon_fl = next((v for t_s, v in d_freezes if t_s[11:16] == "12:00"), None)
            if noon_fl is not None:
                day_fl = round(noon_fl / 10.0) * 10
            elif d_freezes:
                day_fl = round((sum(v for _, v in d_freezes) / len(d_freezes)) / 10.0) * 10
            else:
                day_fl = None

            days.append(
                {
                    "date": d_str,
                    "weather_code": daily_codes[idx],
                    "tmin": round(float(daily["temperature_2m_min"][idx] or 0.0)),
                    "tmax": round(float(daily["temperature_2m_max"][idx] or 0.0)),
                    "snow_cm": float(daily_snow[idx] or 0.0),
                    "rain_mm": float(daily["precipitation_sum"][idx] or 0.0),
                    "precip_prob": daily["precipitation_probability_max"][idx],
                    "wind_max": round(float(daily["wind_speed_10m_max"][idx] or 0.0)),
                    "gust_max": round(float(daily["wind_gusts_10m_max"][idx] or 0.0)),
                    "snow_depth_cm": day_depth_cm,
                    "freezing_m": day_fl,
                }
            )

        today_tmin = round(float(daily["temperature_2m_min"][today_idx] or temp_now))
        today_tmax = round(float(daily["temperature_2m_max"][today_idx] or temp_now))
        today_snow_cm = float(daily_snow[today_idx] or 0.0)
        next_7d_snow_cm = sum(day["snow_cm"] for day in days)

        results.append(
            {
                "name": name,
                "elev": elev,
                "depth_cm": depth_cm,
                "temp": temp_now,
                "feels": feels,
                "wind": wind,
                "gust": gust,
                "weather_code": w_code,
                "curr_time": curr_time,
                "today_tmin": today_tmin,
                "today_tmax": today_tmax,
                "today_snow_cm": today_snow_cm,
                "freezing_level_m": freezing_level_m,
                "next_snow_label": next_snow_label,
                "has_next_snow": has_next_snow,
                "days": days,
                "next_7d_snow_cm": next_7d_snow_cm,
            }
        )
    return results


def fmt_snow_cm(cm: float, signed: bool = True) -> str:
    """Format snowfall prediction in cm cleanly for e-ink labels."""
    if cm < 0.1:
        return "0 cm"
    prefix = "+" if signed else ""
    if cm < 0.5:
        return f"{prefix}<1 cm"
    if cm < 10.0:
        if abs(cm - round(cm)) < 0.15:
            return f"{prefix}{round(cm)} cm"
        return f"{prefix}{cm:.1f}".replace(".", ",") + " cm"
    return f"{prefix}{round(cm)} cm"


def draw_temp_range_bar(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    w: float,
    h: float,
    tmin: int,
    tmax: int,
    week_min: int,
    week_max: int,
) -> None:
    """Draw a high-contrast temperature range bar scaled across the 7-day min/max span."""
    draw.rectangle((x, y, x + w, y + h), fill=GRAY_BG, outline=GRAY_MED, width=1)
    span = max(1, week_max - week_min)
    bx0 = x + round(((tmin - week_min) / span) * w)
    bx1 = x + round(((tmax - week_min) / span) * w)
    if bx1 - bx0 < 6:
        mid = (bx0 + bx1) / 2.0
        bx0 = max(x, round(mid - 3))
        bx1 = min(x + w, bx0 + 6)
        if bx1 - bx0 < 6:
            bx0 = max(x, x + w - 6)
    draw.rectangle((bx0, y, bx1, y + h), fill=BLACK)


def draw_page_footer(
    draw: ImageDraw.ImageDraw,
    fonts: dict[str, ImageFont.FreeTypeFont],
    page_num: int,
    total_pages: int,
    prev_label: str,
    next_label: str,
    updated_hm: str,
) -> None:
    """Draw consistent bold navigation footer for Pages 2-7."""
    draw.line((12, 773, WIDTH - 12, 773), fill=BLACK, width=1)
    draw.text((12, 779), f"◀ {prev_label} · ▶ {next_label}", font=fonts["b12"], fill=BLACK)
    draw_centered(draw, WIDTH / 2, 779, f"Stran {page_num} / {total_pages}", fonts["b12"], BLACK)
    rf = f"Osveženo: {updated_hm}"
    draw.text((WIDTH - 12 - draw.textlength(rf, font=fonts["b12"]), 779), rf, font=fonts["b12"], fill=BLACK)


def day_precip_label(daily: dict[str, Any], idx: int) -> str:
    """Short Slovenian precipitation summary for a day card."""
    snow_cm = float(daily["snowfall_sum"][idx] or 0.0)
    rain_mm = float(daily["precipitation_sum"][idx] or 0.0)
    prob = daily["precipitation_probability_max"][idx]
    if snow_cm >= 0.1:
        return f"Sneg {snow_cm:.1f} cm".replace(".", ",")
    if rain_mm >= 0.1:
        return f"Dež {rain_mm:.1f} mm".replace(".", ",")
    if prob is not None and prob >= 20:
        return f"Padavine {prob}%"
    return "Brez padavin"


def draw_pressure_sparkline(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    w: float,
    h: float,
    series: list[float],
) -> None:
    """Draw a crisp 6-hour pressure sparkline box on white background."""
    draw.rectangle((x, y, x + w, y + h), outline=GRAY_LIGHT, width=1, fill=WHITE)
    mid_y = y + h / 2
    # Subtle dashed midline
    for gx in range(int(x + 4), int(x + w - 4), 6):
        draw.line((gx, mid_y, min(gx + 2, x + w - 4), mid_y), fill=GRAY_LIGHT, width=1)

    if len(series) < 2:
        draw.line((x + 6, mid_y, x + w - 6, mid_y), fill=BLACK, width=2)
        return

    p_min, p_max = min(series), max(series)
    span = max(3.0, p_max - p_min)
    mid_v = (p_min + p_max) / 2.0
    v_low = mid_v - span / 2.0

    pad_x, pad_y = 6.0, 5.0
    usable_w = w - 2 * pad_x
    usable_h = h - 2 * pad_y
    pts: list[tuple[float, float]] = []
    for i, val in enumerate(series):
        px = x + pad_x + (i / (len(series) - 1)) * usable_w
        norm = (val - v_low) / span
        py = y + h - pad_y - norm * usable_h
        pts.append((px, py))

    draw.line(pts, fill=BLACK, width=2)
    lx, ly = pts[-1]
    draw.ellipse((lx - 3, ly - 3, lx + 3, ly + 3), fill=BLACK)


def render_dashboard(
    gameljne: dict[str, Any],
    resorts: list[dict[str, Any]],
    out_path: Path,
) -> None:
    """Render 600x800 8-bit grayscale Design C dashboard."""
    fonts = load_fonts()
    img = Image.new("L", (WIDTH, HEIGHT), WHITE)
    draw = ImageDraw.Draw(img)

    curr = gameljne["current"]
    daily = gameljne["daily"]
    today_idx = find_today_index(gameljne)
    hazards = detect_hazards(gameljne, today_idx)
    snow_info = find_next_snow(gameljne, today_idx)
    cur_p, delta_p, p_series, p_trend = extract_pressure_6h(gameljne)
    sun_info = extract_sun_info(gameljne, today_idx)
    moon_info = compute_moon_phase(gameljne)
    hdr_t, ftr_t = fmt_datetime_sl(curr["time"])

    # --- 1. TOP LOCAL WEATHER HERO (WHITE BACKGROUND) (y: 4..206) ---
    draw.text((12, 6), "ZGORNJE GAMELJNE", font=fonts["b22"], fill=BLACK)
    draw.text(
        (WIDTH - 12 - draw.textlength(hdr_t, font=fonts["b15"]), 10),
        hdr_t,
        font=fonts["b15"],
        fill=BLACK,
    )
    draw.line((12, 35, WIDTH - 12, 35), fill=BLACK, width=2)

    draw_weather_icon(
        draw, 12, 46, 92, curr.get("weather_code"), fg=BLACK, bg=WHITE, cloud_back=GRAY_BG
    )
    t_now = round(float(curr["temperature_2m"]))
    temp_str = f"{t_now}°"
    temp_font = fonts["b84"] if len(temp_str) <= 3 else fonts["b72"]
    temp_y = 42 if len(temp_str) <= 3 else 50
    draw.text((108, temp_y), temp_str, font=temp_font, fill=BLACK)

    ix = 260
    mw = WIDTH - 12 - ix
    draw.text(
        (ix, 39),
        fit_text(draw, wmo_label(curr.get("weather_code")), fonts["b32"], mw),
        font=fonts["b32"],
        fill=BLACK,
    )
    feels = round(float(curr.get("apparent_temperature", t_now)))
    wind = round(float(curr.get("wind_speed_10m", 0)))
    gust = round(float(curr.get("wind_gusts_10m", wind)))
    tmin0 = round(float(daily["temperature_2m_min"][today_idx]))
    tmax0 = round(float(daily["temperature_2m_max"][today_idx]))

    draw.text(
        (ix, 80),
        fit_text(draw, f"Občutek: {feels}°C · Danes: {tmin0}° / {tmax0}°", fonts["b18"], mw),
        font=fonts["b18"],
        fill=BLACK,
    )
    draw.text(
        (ix, 110),
        fit_text(draw, f"Veter: {wind} km/h · Sunki: {gust} km/h", fonts["b18"], mw),
        font=fonts["b18"],
        fill=BLACK,
    )

    # Pressure + 6h sparkline pushed to bottom-right of hero (y: 152..206)
    draw.text((ix, 155), f"Tlak: {round(cur_p)} hPa", font=fonts["b19"], fill=BLACK)
    sign = "+" if delta_p >= 0.05 else ""
    delta_str = f"{sign}{delta_p:.1f}".replace(".", ",")
    draw.text(
        (ix, 183),
        fit_text(draw, f"6h: {delta_str} hPa ({p_trend})", fonts["b15"], 212),
        font=fonts["b15"],
        fill=BLACK,
    )
    draw_pressure_sparkline(draw, 476, 154, 112, 50, p_series)

    # Hazard pill row on bottom-left (x: 12..252, y: 172..204)
    today_tags = hazards[0]
    if today_tags:
        tag_str = " · ".join(today_tags)
        tag_font = fonts["b15"] if draw.textlength(tag_str, font=fonts["b15"]) + 20 <= 240 else fonts["b13"]
        draw_pill(
            draw,
            12,
            172,
            fit_text(draw, tag_str, tag_font, 220),
            tag_font,
            fill=BLACK,
            text_fill=WHITE,
            pad_x=10,
            h=32,
        )
    else:
        draw_pill(
            draw,
            12,
            172,
            "Brez opozoril danes",
            fonts["b16"],
            fill=GRAY_BG,
            text_fill=BLACK,
            outline=GRAY_LIGHT,
            pad_x=12,
            h=32,
        )

    # --- 1b. SUN & MOON STRIP (y: 212..250) ---
    ay, ah_bar = 212, 38
    ay_mid = ay + ah_bar / 2
    draw.rectangle((12, ay, WIDTH - 12, ay + ah_bar), fill=WHITE, outline=BLACK, width=1)

    def _vcenter_y(txt: str, font: ImageFont.FreeTypeFont, cy_pos: float) -> float:
        bbox = draw.textbbox((0, 0), txt, font=font)
        return cy_pos - (bbox[3] - bbox[1]) / 2 - bbox[1]

    sx = 20.0
    draw_sun_horizon(draw, sx, ay_mid - 8, 20, 16, rising=True, fg=BLACK, bg=WHITE)
    sx += 24
    draw.text((sx, _vcenter_y(sun_info["sunrise"], fonts["b14"], ay_mid)), sun_info["sunrise"], font=fonts["b14"], fill=BLACK)
    sx += draw.textlength(sun_info["sunrise"], font=fonts["b14"]) + 10

    draw_sun_horizon(draw, sx, ay_mid - 8, 20, 16, rising=False, fg=BLACK, bg=WHITE)
    sx += 24
    draw.text((sx, _vcenter_y(sun_info["sunset"], fonts["b14"], ay_mid)), sun_info["sunset"], font=fonts["b14"], fill=BLACK)
    sx += draw.textlength(sun_info["sunset"], font=fonts["b14"])

    day_lbl = f" · Dan {sun_info['duration']} "
    delta_lbl = f"({sun_info['delta_str']})"
    max_left_x = 368.0
    astro_font = fonts["b14"]
    if sx + draw.textlength(day_lbl, font=astro_font) + draw.textlength(delta_lbl, font=astro_font) > max_left_x:
        astro_font = fonts["b13"]
    if sx + draw.textlength(day_lbl, font=astro_font) + draw.textlength(delta_lbl, font=astro_font) > max_left_x:
        day_lbl = f" · {sun_info['duration']} "
    draw.text((sx, _vcenter_y(day_lbl, astro_font, ay_mid)), day_lbl, font=astro_font, fill=BLACK)
    sx += draw.textlength(day_lbl, font=astro_font)
    draw.text(
        (sx, _vcenter_y(delta_lbl, astro_font, ay_mid)),
        fit_text(draw, delta_lbl, astro_font, max(20.0, max_left_x - sx)),
        font=astro_font,
        fill=BLACK,
    )

    draw.line((372, ay + 6, 372, ay + ah_bar - 6), fill=GRAY_DARK, width=1)
    draw_moon_icon(img, 392, ay_mid, 12.0, moon_info["phase"], lit_fill=WHITE, dark_fill=BLACK, outline=BLACK)
    moon_font = fonts["b15"]
    if draw.textlength(moon_info["short_label"], font=moon_font) > 174:
        moon_font = fonts["b14"]
    if draw.textlength(moon_info["short_label"], font=moon_font) > 174:
        moon_font = fonts["b13"]
    moon_txt = fit_text(draw, moon_info["short_label"], moon_font, 174)
    draw.text((410, _vcenter_y(moon_txt, moon_font, ay_mid)), moon_txt, font=moon_font, fill=BLACK)

    # --- 2. NEXT 3 DAYS CARDS (y: 257..425) ---
    cy, ch, cw, gap = 257, 168, 186, 9
    for offset in range(3):
        idx = today_idx + 1 + offset
        cx = 12 + offset * (cw + gap)
        draw.rectangle((cx, cy, cx + cw, cy + ch), outline=BLACK, width=1)
        draw_centered(draw, cx + cw / 2, cy + 5, fmt_date_sl(daily["time"][idx]), fonts["b16"], BLACK)
        draw.line((cx + 8, cy + 27, cx + cw - 8, cy + 27), fill=GRAY_LIGHT, width=1)
        draw_weather_icon(draw, cx + (cw - 52) / 2, cy + 29, 52, daily["weather_code"][idx])
        tmax = round(float(daily["temperature_2m_max"][idx]))
        tmin = round(float(daily["temperature_2m_min"][idx]))
        draw_centered(draw, cx + cw / 2, cy + 82, f"{tmin}° / {tmax}°", fonts["b24"], BLACK)
        cond_txt = wmo_label(daily["weather_code"][idx])
        cond_font = fonts["b15"] if draw.textlength(cond_txt, font=fonts["b15"]) <= cw - 12 else fonts["b14"]
        draw_centered(
            draw,
            cx + cw / 2,
            cy + 111,
            fit_text(draw, cond_txt, cond_font, cw - 12),
            cond_font,
            BLACK,
        )

        d_tags = hazards[offset + 1]
        if d_tags:
            tag_txt = " · ".join(d_tags[:2])
            tw_tag = draw.textlength(tag_txt, font=fonts["b13"]) + 16
            draw_pill(
                draw,
                cx + (cw - tw_tag) / 2,
                cy + 137,
                tag_txt,
                fonts["b13"],
                fill=BLACK,
                text_fill=WHITE,
                pad_x=8,
                h=24,
            )
        else:
            draw_centered(draw, cx + cw / 2, cy + 141, day_precip_label(daily, idx), fonts["b14"], BLACK)

    # --- 3. SNOW FORECAST BANNER (y: 433..495) ---
    sy, sh = 433, 62
    draw.rectangle((12, sy, WIDTH - 12, sy + sh), fill=GRAY_BG, outline=BLACK, width=2)
    draw_snowflake(draw, 44, sy + sh / 2, 19, color=BLACK, stroke=3)
    draw.text((76, sy + 6), fit_text(draw, snow_info["headline"], fonts["b24"], WIDTH - 88), font=fonts["b24"], fill=BLACK)
    draw.text((76, sy + 35), fit_text(draw, snow_info["detail"], fonts["b17"], WIDTH - 88), font=fonts["b17"], fill=BLACK)

    # --- 4. SKI SLOPES 3 + 2 GRID WITH WEATHER ICONS (y: 505..765) ---
    max_d = max([60] + [r["depth_cm"] for r in resorts])

    def draw_resort_card(x: float, y: float, w: float, h: float, r: dict[str, Any], is_wide: bool) -> None:
        draw.rectangle((x, y, x + w, y + h), outline=BLACK, width=2)
        draw.text((x + 10, y + 7), r["name"], font=fonts["b18"], fill=BLACK)
        elev_txt = f"{r['elev']} m"
        draw.text(
            (x + w - 10 - draw.textlength(elev_txt, font=fonts["b13"]), y + 10),
            elev_txt,
            font=fonts["b13"],
            fill=BLACK,
        )

        # Snow depth (left) + Temperature & Weather icon (right)
        depth_font = fonts["b28"] if is_wide else fonts["b26"]
        draw.text((x + 10, y + 33), f"{r['depth_cm']} cm", font=depth_font, fill=BLACK)

        icon_sz = 38
        icon_x = x + w - 8 - icon_sz
        icon_y = y + 30
        draw_weather_icon(draw, icon_x, icon_y, icon_sz, r["weather_code"])

        t_txt = f"{r['temp']}°"
        t_w = draw.textlength(t_txt, font=fonts["b17"])
        draw.text((icon_x - t_w - 5, y + 39), t_txt, font=fonts["b17"], fill=BLACK)

        # Horizontal snow-depth bar
        bx0, bx1 = x + 10, x + w - 10
        by = y + 78
        draw.rectangle((bx0, by, bx1, by + 10), fill=GRAY_BG, outline=GRAY_LIGHT, width=1)
        bw_fill = max(4, round((r["depth_cm"] / max_d) * (bx1 - bx0)))
        draw.rectangle((bx0, by, bx0 + bw_fill, by + 10), fill=BLACK)

        snow_font = fonts["b14"] if is_wide else fonts["b13"]
        draw.text(
            (x + 10, y + 96),
            fit_text(draw, r["next_snow_label"], snow_font, w - 20),
            font=snow_font,
            fill=BLACK,
        )

    r1_y, r_h = 505, 126
    w3, g3 = 186, 9
    for i in range(3):
        draw_resort_card(12 + i * (w3 + g3), r1_y, w3, r_h, resorts[i], is_wide=False)

    r2_y = r1_y + r_h + 8
    w2, g2 = 283, 10
    for i in range(2):
        draw_resort_card(12 + i * (w2 + g2), r2_y, w2, r_h, resorts[3 + i], is_wide=True)

    # --- 5. FOOTER (y: 775..798) ---
    updated_hm, next_hm = compute_refresh_times(gameljne)
    draw.line((12, 775, WIDTH - 12, 775), fill=BLACK, width=1)
    model_label = gameljne.get("_model_label", "ICON-D2 / ICON-EU")
    draw.text((12, 780), model_label, font=fonts["b12"], fill=BLACK)
    draw_centered(draw, WIDTH / 2, 780, "1/7 · ▶ Ljubljana", fonts["b12"], BLACK)
    rf = f"Osveženo: {updated_hm} · Nasl.: {next_hm}"
    draw.text(
        (WIDTH - 12 - draw.textlength(rf, font=fonts["b12"]), 780),
        rf,
        font=fonts["b12"],
        fill=BLACK,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("L").save(out_path, format="PNG")


def render_ljubljana_page(
    ljubljana: dict[str, Any],
    gameljne: dict[str, Any],
    out_path: Path,
) -> None:
    """Render Page 2 (600x800 grayscale): Ljubljana current, 24h chart, and 7-day forecast."""
    fonts = load_fonts()
    img = Image.new("L", (WIDTH, HEIGHT), WHITE)
    draw = ImageDraw.Draw(img)

    curr = ljubljana["current"]
    daily = ljubljana["daily"]
    hourly = ljubljana["hourly"]
    today_idx = find_today_index(ljubljana)
    hazards = detect_hazards(ljubljana, today_idx, num_days=8)
    cur_p, _, _, _ = extract_pressure_6h(ljubljana)
    hdr_t, _ = fmt_datetime_sl(curr["time"])
    updated_hm, _ = compute_refresh_times(gameljne)

    # --- 1. HEADER (y: 6..38) ---
    draw.text((12, 6), "LJUBLJANA · 7 DNI", font=fonts["b22"], fill=BLACK)
    badge = "2 / 7"
    bw = draw.textlength(badge, font=fonts["b14"]) + 16
    draw_pill(draw, WIDTH - 12 - bw, 6, badge, fonts["b14"], fill=BLACK, text_fill=WHITE, pad_x=8, h=24)
    draw.text(
        (WIDTH - 12 - bw - 10 - draw.textlength(hdr_t, font=fonts["b14"]), 10),
        hdr_t,
        font=fonts["b14"],
        fill=BLACK,
    )
    draw.line((12, 38, WIDTH - 12, 38), fill=BLACK, width=2)

    # --- 2. COMPACT CURRENT LJUBLJANA BOX (y: 44..122) ---
    draw.rectangle((12, 44, WIDTH - 12, 122), outline=BLACK, width=2, fill=WHITE)
    draw_weather_icon(draw, 20, 55, 56, curr.get("weather_code"), fg=BLACK, bg=WHITE, cloud_back=GRAY_BG)

    t_now = round(float(curr["temperature_2m"]))
    t_str = f"{t_now}°"
    t_font = fonts["b44"] if len(t_str) <= 3 else fonts["b38"]
    draw.text((82, 58 if len(t_str) <= 3 else 62), t_str, font=t_font, fill=BLACK)

    feels = round(float(curr.get("apparent_temperature") if curr.get("apparent_temperature") is not None else t_now))
    hum = round(float(curr.get("relative_humidity_2m") or 0))
    wind = round(float(curr.get("wind_speed_10m") or 0))
    gust = round(float(curr.get("wind_gusts_10m") or wind))
    tmin0 = round(float(daily["temperature_2m_min"][today_idx] or t_now))
    tmax0 = round(float(daily["temperature_2m_max"][today_idx] or t_now))
    today_snow = float(daily["snowfall_sum"][today_idx] or 0.0)
    today_rain = float(daily["precipitation_sum"][today_idx] or 0.0)
    if today_snow >= 0.1:
        today_prec_str = f"Sneg {today_snow:.1f} cm".replace(".", ",")
    elif today_rain >= 0.1:
        today_prec_str = f"{today_rain:.1f} mm".replace(".", ",")
    else:
        today_prec_str = "0 mm"

    rx = 184
    day_range = f"Danes: {tmin0}° / {tmax0}°"
    day_w = draw.textlength(day_range, font=fonts["b15"])
    draw.text(
        (rx, 50),
        fit_text(draw, wmo_label(curr.get("weather_code")), fonts["b19"], WIDTH - 20 - rx - day_w - 8),
        font=fonts["b19"],
        fill=BLACK,
    )
    draw.text((WIDTH - 20 - day_w, 52), day_range, font=fonts["b15"], fill=BLACK)
    draw.text(
        (rx, 76),
        fit_text(draw, f"Občutek: {feels}°C · Vlaga: {hum}% · Tlak: {round(cur_p)} hPa", fonts["b13"], WIDTH - 20 - rx),
        font=fonts["b13"],
        fill=BLACK,
    )
    draw.text(
        (rx, 98),
        fit_text(draw, f"Veter: {wind} km/h (sunki {gust}) · Padavine: {today_prec_str}", fonts["b13"], WIDTH - 20 - rx),
        font=fonts["b13"],
        fill=BLACK,
    )

    # --- 3. 24-HOUR TEMPERATURE & PRECIPITATION CHART (y: 130..272) ---
    draw.text((12, 130), "NASLEDNJIH 24 UR", font=fonts["b14"], fill=BLACK)
    sub_24 = "Temp (°C) · Padavine (mm)"
    draw.text((WIDTH - 12 - draw.textlength(sub_24, font=fonts["b12"]), 132), sub_24, font=fonts["b12"], fill=BLACK)

    cx0, cy0, cx1, cy1 = 12, 150, WIDTH - 12, 272
    draw.rectangle((cx0, cy0, cx1, cy1), outline=BLACK, width=1, fill=WHITE)

    h_times: list[str] = hourly.get("time", [])
    h_temps: list[float | None] = hourly.get("temperature_2m", [])
    h_precs: list[float | None] = hourly.get("precipitation", [])
    cur_h_str = str(curr["time"])[:13] + ":00"
    start_h = h_times.index(cur_h_str) if cur_h_str in h_times else 0
    end_h = min(len(h_times), start_h + 25)
    slots_t = [h_times[i] for i in range(start_h, end_h)]
    slots_temp = [float(h_temps[i]) if h_temps[i] is not None else float(t_now) for i in range(start_h, end_h)]
    slots_prec = [float(h_precs[i] or 0.0) for i in range(start_h, end_h)]

    px0, px1 = 34.0, 566.0
    py0, py1 = 172.0, 248.0

    if len(slots_temp) >= 2:
        t_min_c = min(slots_temp)
        t_max_c = max(slots_temp)
        if t_max_c - t_min_c < 3.0:
            mid_t = (t_max_c + t_min_c) / 2.0
            t_min_c = mid_t - 1.5
            t_max_c = mid_t + 1.5

        n_pts = len(slots_temp)
        # Vertical 3h grid lines & hour labels
        for i in range(0, n_pts, 3):
            gx = px0 + (i / (n_pts - 1)) * (px1 - px0)
            for gy in range(int(cy0 + 4), int(py1), 6):
                draw.line((gx, gy, gx, min(gy + 2, py1)), fill=GRAY_LIGHT, width=1)
            hh = slots_t[i][11:16]
            draw_centered(draw, gx, 253, hh, fonts["b11"], BLACK)

        # Horizontal baseline & 0°C line
        draw.line((cx0 + 2, py1, cx1 - 2, py1), fill=GRAY_LIGHT, width=1)
        if t_min_c <= 0.0 <= t_max_c:
            y_zero = py1 - ((0.0 - t_min_c) / (t_max_c - t_min_c)) * (py1 - py0)
            for gx in range(int(px0), int(px1), 8):
                draw.line((gx, y_zero, min(gx + 4, px1), y_zero), fill=GRAY_DARK, width=1)
            draw.text((15, max(cy0 + 2, min(py1 - 12, y_zero - 6))), "0°", font=fonts["b11"], fill=BLACK)

        # Precipitation bars
        max_prec = max(slots_prec) if slots_prec else 0.0
        if max_prec >= 0.1:
            scale_p = max(2.0, max_prec)
            bar_w = max(8.0, ((px1 - px0) / max(1, n_pts - 1)) * 0.65)
            peak_i = slots_prec.index(max_prec)
            for i, p_val in enumerate(slots_prec):
                if p_val >= 0.1:
                    bx = px0 + (i / (n_pts - 1)) * (px1 - px0)
                    bh = max(3.0, (p_val / scale_p) * 34.0)
                    draw.rectangle((bx - bar_w / 2, py1 - bh, bx + bar_w / 2, py1), fill=GRAY_MED, outline=BLACK, width=1)
            if max_prec >= 0.5:
                pk_x = px0 + (peak_i / (n_pts - 1)) * (px1 - px0)
                pk_bh = max(3.0, (max_prec / scale_p) * 34.0)
                pk_lbl = f"{max_prec:.1f}".replace(".", ",")
                draw_centered(draw, pk_x, max(cy0 + 2, py1 - pk_bh - 13), pk_lbl, fonts["b10"], BLACK)

        # Temperature polyline
        pts: list[tuple[float, float]] = []
        for i, val in enumerate(slots_temp):
            px = px0 + (i / (n_pts - 1)) * (px1 - px0)
            py = py1 - ((val - t_min_c) / (t_max_c - t_min_c)) * (py1 - py0)
            pts.append((px, py))
        draw.line(pts, fill=BLACK, width=3)

        # Exact temperature labels every 4h
        label_indices = [i for i in range(0, n_pts, 4)]
        if (n_pts - 1) not in label_indices and (n_pts - 1 - label_indices[-1]) >= 3:
            label_indices.append(n_pts - 1)
        for i in label_indices:
            px, py = pts[i]
            draw.ellipse((px - 3.5, py - 3.5, px + 3.5, py + 3.5), fill=BLACK)
            t_lbl = f"{round(slots_temp[i])}°"
            tw = draw.textlength(t_lbl, font=fonts["b12"])
            ly = py - 20 if py - 20 >= cy0 + 2 else py + 7
            ly = max(cy0 + 2, min(py1 - 14, ly))
            draw.rectangle((px - tw / 2 - 2, ly, px + tw / 2 + 2, ly + 12), fill=WHITE)
            draw_centered(draw, px, ly, t_lbl, fonts["b12"], BLACK)

    # --- 4. 7-DAY FORECAST TABLE (y: 282..759) ---
    draw.text((12, 282), "NASLEDNJIH 7 DNI · LJUBLJANA", font=fonts["b14"], fill=BLACK)
    sub_7d = "Min / Max · Padavine"
    draw.text((WIDTH - 12 - draw.textlength(sub_7d, font=fonts["b12"]), 284), sub_7d, font=fonts["b12"], fill=BLACK)

    ty0, row_h = 304, 65
    n_rows = min(7, len(daily["time"]) - (today_idx + 1))
    draw.rectangle((12, ty0, WIDTH - 12, ty0 + 7 * row_h), outline=BLACK, width=2, fill=WHITE)

    week_mins = [round(float(daily["temperature_2m_min"][today_idx + 1 + i] or 0.0)) for i in range(n_rows)]
    week_maxs = [round(float(daily["temperature_2m_max"][today_idx + 1 + i] or 0.0)) for i in range(n_rows)]
    w_min = min(week_mins) if week_mins else 0
    w_max = max(week_maxs) if week_maxs else 10

    for i in range(n_rows):
        idx = today_idx + 1 + i
        ry = ty0 + i * row_h
        row_bg = GRAY_BG if i == 0 else WHITE
        if i == 0:
            draw.rectangle((14, ry + 2, WIDTH - 14, ry + row_h), fill=GRAY_BG)
        else:
            draw.line((12, ry, WIDTH - 12, ry), fill=GRAY_DARK, width=1)

        d_str = daily["time"][idx]
        draw.text((20, ry + 10), fmt_date_sl(d_str), font=fonts["b16"], fill=BLACK)
        d_tags = hazards[i + 1] if (i + 1) < len(hazards) else []
        d_gust = round(float(daily["wind_gusts_10m_max"][idx] or 0.0))
        if i == 0:
            draw_pill(draw, 20, ry + 35, "JUTRI", fonts["b11"], fill=BLACK, text_fill=WHITE, pad_x=6, h=20)
        elif d_tags:
            draw_pill(draw, 20, ry + 35, d_tags[0], fonts["b10"], fill=BLACK, text_fill=WHITE, pad_x=6, h=20)
        elif d_gust >= 35:
            draw.text((20, ry + 37), f"Sunki {d_gust} km/h", font=fonts["b12"], fill=BLACK)

        code = daily["weather_code"][idx]
        draw_weather_icon(
            draw,
            128,
            ry + 11,
            42,
            code,
            fg=BLACK,
            bg=row_bg,
            cloud_back=GRAY_LIGHT if i == 0 else GRAY_BG,
        )

        d_wind = round(float(daily["wind_speed_10m_max"][idx] or 0.0))
        draw.text((178, ry + 11), fit_text(draw, wmo_label(code), fonts["b14"], 124), font=fonts["b14"], fill=BLACK)
        draw.text((178, ry + 36), f"Veter: {d_wind} km/h", font=fonts["b12"], fill=BLACK)

        tmin = week_mins[i]
        tmax = week_maxs[i]
        tmin_s = f"{tmin}°"
        draw.text((352 - draw.textlength(tmin_s, font=fonts["b15"]), ry + 23), tmin_s, font=fonts["b15"], fill=BLACK)
        draw_temp_range_bar(draw, 358, ry + 28, 60, 10, tmin, tmax, w_min, w_max)
        draw.text((424, ry + 23), f"{tmax}°", font=fonts["b15"], fill=BLACK)

        snow_cm = float(daily["snowfall_sum"][idx] or 0.0)
        rain_mm = float(daily["precipitation_sum"][idx] or 0.0)
        prob = daily["precipitation_probability_max"][idx]
        if snow_cm >= 0.5:
            s_lbl = fmt_snow_cm(snow_cm, signed=True)
            sw_p = draw.textlength(s_lbl, font=fonts["b13"]) + 12
            draw_pill(draw, 580 - sw_p, ry + 10, s_lbl, fonts["b13"], fill=BLACK, text_fill=WHITE, pad_x=6, h=22)
        elif snow_cm >= 0.1:
            p_lbl = "Sneg <1 cm"
            draw.text((580 - draw.textlength(p_lbl, font=fonts["b13"]), ry + 11), p_lbl, font=fonts["b13"], fill=BLACK)
        elif rain_mm >= 0.1:
            p_lbl = f"{rain_mm:.1f} mm".replace(".", ",")
            draw.text((580 - draw.textlength(p_lbl, font=fonts["b14"]), ry + 11), p_lbl, font=fonts["b14"], fill=BLACK)
        else:
            p_lbl = "Suho"
            draw.text((580 - draw.textlength(p_lbl, font=fonts["b13"]), ry + 11), p_lbl, font=fonts["b13"], fill=BLACK)

        if prob is not None:
            pr_lbl = f"Verj.: {prob}%"
            draw.text((580 - draw.textlength(pr_lbl, font=fonts["b12"]), ry + 38), pr_lbl, font=fonts["b12"], fill=BLACK)

    # --- 5. FOOTER (y: 773..798) ---
    draw_page_footer(draw, fonts, 2, len(PAGE_NAMES), PAGE_NAMES[0], PAGE_NAMES[2], updated_hm)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("L").save(out_path, format="PNG")


def render_resort_page(
    resort: dict[str, Any],
    all_resorts: list[dict[str, Any]],
    gameljne: dict[str, Any],
    page_num: int,
    out_path: Path,
) -> None:
    """Render Pages 3-7 (600x800 grayscale): 7-day ski resort forecast, current snow depth & snow cm."""
    fonts = load_fonts()
    img = Image.new("L", (WIDTH, HEIGHT), WHITE)
    draw = ImageDraw.Draw(img)

    total_pages = len(PAGE_NAMES)
    prev_label = PAGE_NAMES[page_num - 2]
    next_label = PAGE_NAMES[page_num % total_pages]
    updated_hm, _ = compute_refresh_times(gameljne)
    hdr_t, _ = fmt_datetime_sl(resort["curr_time"]) if resort.get("curr_time") else fmt_datetime_sl(gameljne["current"]["time"])

    # --- 1. HEADER (y: 6..38) ---
    draw.text((12, 6), f"{resort['name'].upper()} · {resort['elev']} m", font=fonts["b22"], fill=BLACK)
    badge = f"{page_num} / {total_pages}"
    bw = draw.textlength(badge, font=fonts["b14"]) + 16
    draw_pill(draw, WIDTH - 12 - bw, 6, badge, fonts["b14"], fill=BLACK, text_fill=WHITE, pad_x=8, h=24)
    draw.text(
        (WIDTH - 12 - bw - 10 - draw.textlength(hdr_t, font=fonts["b14"]), 10),
        hdr_t,
        font=fonts["b14"],
        fill=BLACK,
    )
    draw.line((12, 38, WIDTH - 12, 38), fill=BLACK, width=2)

    # --- 2. HERO SNOW DEPTH & LIVE CONDITIONS CARD (y: 44..174) ---
    draw.rectangle((12, 44, WIDTH - 12, 174), outline=BLACK, width=2, fill=WHITE)
    draw.line((294, 44, 294, 174), fill=BLACK, width=2)

    # Left half: Snow depth
    draw.text((22, 52), "TRENUTNA VIŠINA SNEGA", font=fonts["b12"], fill=BLACK)
    depth_str = f"{resort['depth_cm']} cm"
    depth_font = fonts["b46"] if len(depth_str) <= 6 else fonts["b38"]
    draw.text((22, 68 if len(depth_str) <= 6 else 72), depth_str, font=depth_font, fill=BLACK)
    draw_snowflake(draw, 262, 92, 17, color=BLACK, stroke=3)

    max_d = max([120] + [r["depth_cm"] for r in all_resorts])
    draw.rectangle((22, 124, 282, 136), fill=GRAY_BG, outline=BLACK, width=1)
    bw_fill = max(6, round((resort["depth_cm"] / max_d) * 260))
    draw.rectangle((22, 124, 22 + bw_fill, 136), fill=BLACK)

    snow_sum_str = f"Danes: {fmt_snow_cm(resort['today_snow_cm'])} · 7 dni: {fmt_snow_cm(resort['next_7d_snow_cm'])}"
    draw.text((22, 145), fit_text(draw, snow_sum_str, fonts["b14"], 262), font=fonts["b14"], fill=BLACK)

    # Right half: Live mountain conditions
    draw_weather_icon(draw, 304, 50, 52, resort["weather_code"], fg=BLACK, bg=WHITE, cloud_back=GRAY_BG)
    t_str = f"{resort['temp']}°"
    t_font = fonts["b42"] if len(t_str) <= 3 else fonts["b38"]
    draw.text((362, 52 if len(t_str) <= 3 else 55), t_str, font=t_font, fill=BLACK)
    draw.text(
        (456, 54),
        fit_text(draw, f"Danes: {resort['today_tmin']}°/{resort['today_tmax']}°", fonts["b13"], 124),
        font=fonts["b13"],
        fill=BLACK,
    )
    draw.text(
        (456, 76),
        fit_text(draw, f"Občutek: {resort['feels']}°C", fonts["b13"], 124),
        font=fonts["b13"],
        fill=BLACK,
    )
    draw.text(
        (304, 108),
        fit_text(draw, wmo_label(resort["weather_code"]), fonts["b17"], 274),
        font=fonts["b17"],
        fill=BLACK,
    )
    draw.text(
        (304, 131),
        fit_text(draw, f"Veter: {resort['wind']} km/h (sunki {resort['gust']})", fonts["b13"], 274),
        font=fonts["b13"],
        fill=BLACK,
    )
    fl_str = (
        f"Meja 0°C: {resort['freezing_level_m']} m"
        if resort["freezing_level_m"] is not None
        else resort["next_snow_label"]
    )
    draw.text((304, 151), fit_text(draw, fl_str, fonts["b13"], 274), font=fonts["b13"], fill=BLACK)

    # --- 3. 7-DAY NEW SNOW PREDICTION BAR CHART (y: 182..280) ---
    draw.text((12, 182), "NAPOVED NOVEGA SNEGA (cm / dan)", font=fonts["b13"], fill=BLACK)
    total_7d = resort["next_7d_snow_cm"]
    chart_right = f"7 dni skupaj: {fmt_snow_cm(total_7d)}" if total_7d >= 0.1 else resort["next_snow_label"]
    draw.text(
        (WIDTH - 12 - draw.textlength(chart_right, font=fonts["b13"]), 182),
        chart_right,
        font=fonts["b13"],
        fill=BLACK,
    )

    draw.rectangle((12, 202, WIDTH - 12, 280), outline=BLACK, width=1, fill=WHITE)
    days = resort["days"]
    y_base = 258
    draw.line((18, y_base, WIDTH - 18, y_base), fill=GRAY_MED, width=1)
    if days:
        col_w = (WIDTH - 24) / len(days)
        max_bar_snow = max([10.0] + [d["snow_cm"] for d in days])
        for i, day in enumerate(days):
            cx = 12 + (i + 0.5) * col_w
            sc = day["snow_cm"]
            if sc >= 0.1:
                bh = max(4, round((sc / max_bar_snow) * 34))
                draw.rectangle((cx - 18, y_base - bh, cx + 18, y_base), fill=BLACK)
                s_lbl = fmt_snow_cm(sc, signed=False)
                draw_centered(draw, cx, max(205, y_base - bh - 15), s_lbl, fonts["b12"], BLACK)
            else:
                draw.rectangle((cx - 16, y_base - 2, cx + 16, y_base), fill=GRAY_MED)
                draw_centered(draw, cx, y_base - 17, "0 cm", fonts["b12"], BLACK)
            dt = datetime.strptime(day["date"][:10], "%Y-%m-%d")
            draw_centered(draw, cx, 262, DAYS_SL[dt.weekday()], fonts["b12"], BLACK)

    # --- 4. 7-DAY DETAILED SKI FORECAST TABLE (y: 290..758) ---
    draw.text((12, 290), f"7-DNEVNA NAPOVED · {resort['name'].upper()}", font=fonts["b14"], fill=BLACK)
    sub_tbl = "Temp · Nov sneg · Višina"
    draw.text((WIDTH - 12 - draw.textlength(sub_tbl, font=fonts["b12"]), 292), sub_tbl, font=fonts["b12"], fill=BLACK)

    ty0, row_h = 310, 64
    n_rows = len(days)
    draw.rectangle((12, ty0, WIDTH - 12, ty0 + 7 * row_h), outline=BLACK, width=2, fill=WHITE)

    w_min = min((d["tmin"] for d in days), default=0)
    w_max = max((d["tmax"] for d in days), default=10)

    for i, day in enumerate(days):
        ry = ty0 + i * row_h
        row_bg = GRAY_BG if i == 0 else WHITE
        if i == 0:
            draw.rectangle((14, ry + 2, WIDTH - 14, ry + row_h), fill=GRAY_BG)
        else:
            draw.line((12, ry, WIDTH - 12, ry), fill=GRAY_DARK, width=1)

        draw.text((20, ry + 9), fmt_date_sl(day["date"]), font=fonts["b16"], fill=BLACK)
        if i == 0:
            draw_pill(draw, 20, ry + 34, "JUTRI", fonts["b11"], fill=BLACK, text_fill=WHITE, pad_x=6, h=20)
        elif day["freezing_m"] is not None:
            draw.text((20, ry + 36), f"0°C: {day['freezing_m']}m", font=fonts["b12"], fill=BLACK)

        draw_weather_icon(
            draw,
            126,
            ry + 12,
            40,
            day["weather_code"],
            fg=BLACK,
            bg=row_bg,
            cloud_back=GRAY_LIGHT if i == 0 else GRAY_BG,
        )

        draw.text((170, ry + 10), fit_text(draw, wmo_label(day["weather_code"]), fonts["b14"], 130), font=fonts["b14"], fill=BLACK)
        draw.text((170, ry + 35), f"Veter: {day['wind_max']} km/h", font=fonts["b12"], fill=BLACK)

        tmin_s = f"{day['tmin']}°"
        draw.text((342 - draw.textlength(tmin_s, font=fonts["b15"]), ry + 22), tmin_s, font=fonts["b15"], fill=BLACK)
        draw_temp_range_bar(draw, 348, ry + 27, 50, 10, day["tmin"], day["tmax"], w_min, w_max)
        draw.text((404, ry + 22), f"{day['tmax']}°", font=fonts["b15"], fill=BLACK)

        sc = day["snow_cm"]
        if sc >= 0.5:
            s_lbl = fmt_snow_cm(sc, signed=True)
            sw_p = draw.textlength(s_lbl, font=fonts["b14"]) + 14
            draw_pill(draw, 580 - sw_p, ry + 9, s_lbl, fonts["b14"], fill=BLACK, text_fill=WHITE, pad_x=7, h=23)
        elif sc >= 0.1:
            p_lbl = "+<1 cm"
            draw.text((580 - draw.textlength(p_lbl, font=fonts["b14"]), ry + 11), p_lbl, font=fonts["b14"], fill=BLACK)
        elif day["rain_mm"] >= 0.2:
            p_lbl = f"Dež {day['rain_mm']:.1f} mm".replace(".", ",")
            draw.text((580 - draw.textlength(p_lbl, font=fonts["b13"]), ry + 11), p_lbl, font=fonts["b13"], fill=BLACK)
        else:
            p_lbl = "0 cm"
            draw.text((580 - draw.textlength(p_lbl, font=fonts["b14"]), ry + 11), p_lbl, font=fonts["b14"], fill=BLACK)

        d_lbl = f"Višina: {day['snow_depth_cm']} cm"
        draw.text((580 - draw.textlength(d_lbl, font=fonts["b12"]), ry + 38), d_lbl, font=fonts["b12"], fill=BLACK)

    # --- 5. FOOTER (y: 773..798) ---
    draw_page_footer(draw, fonts, page_num, total_pages, prev_label, next_label, updated_hm)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("L").save(out_path, format="PNG")


def main() -> None:
    from generate_color import HEIGHT as COLOR_H
    from generate_color import WIDTH as COLOR_W
    from generate_color import render_color_dashboard

    gameljne = fetch_gameljne()
    ljubljana = fetch_ljubljana()
    resorts = fetch_resorts()
    out_dir = Path(__file__).resolve().parent / "output"

    pages: list[tuple[Path, str]] = []
    out_path = out_dir / "weather.png"
    render_dashboard(gameljne, resorts, out_path)
    pages.append((out_path, "Page 1: Overview"))

    p2_path = out_dir / "page-2.png"
    render_ljubljana_page(ljubljana, gameljne, p2_path)
    pages.append((p2_path, "Page 2: Ljubljana 7d"))

    for i, resort in enumerate(resorts):
        p_num = i + 3
        p_path = out_dir / f"page-{p_num}.png"
        render_resort_page(resort, resorts, gameljne, p_num, p_path)
        pages.append((p_path, f"Page {p_num}: {resort['name']} 7d"))

    for path, desc in pages:
        with Image.open(path) as check:
            assert check.size == (WIDTH, HEIGHT), f"Unexpected size for {path}: {check.size}"
            assert check.mode == "L", f"Unexpected mode for {path}: {check.mode}"
        print(f"Generated {path} ({WIDTH}x{HEIGHT}, mode=L) - {desc}")

    color_path = out_dir / "weather-color.png"
    render_color_dashboard(gameljne, resorts, color_path)
    with Image.open(color_path) as check_c:
        assert check_c.size == (COLOR_W, COLOR_H), f"Unexpected color size: {check_c.size}"
        assert check_c.mode == "RGB", f"Unexpected color mode: {check_c.mode}"
    print(f"Generated {color_path} ({COLOR_W}x{COLOR_H}, mode=RGB)")


if __name__ == "__main__":
    main()
