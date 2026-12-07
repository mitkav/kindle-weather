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

GAMELJNE_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude=46.1225&longitude=14.4875"
    "&current=temperature_2m,apparent_temperature,relative_humidity_2m,pressure_msl,weather_code,wind_speed_10m,wind_gusts_10m,snowfall"
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,snowfall_sum,precipitation_probability_max,wind_speed_10m_max,wind_gusts_10m_max,sunrise,sunset,daylight_duration"
    "&hourly=snowfall,weather_code,temperature_2m,relative_humidity_2m,precipitation,wind_speed_10m,wind_gusts_10m,pressure_msl"
    "&past_days=1&forecast_days=16&timezone=Europe%2FLjubljana"
)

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


def fetch_gameljne() -> dict[str, Any]:
    """Fetch local Zgornje Gameljne forecast prioritizing DWD ICON-D2 -> ICON-EU, with best_match backfill beyond day 5."""
    def _try_fetch(name: str, url: str) -> dict[str, Any] | None:
        try:
            return fetch_json(url)
        except RuntimeError as exc:
            print(f"WARN: failed to fetch {name}: {exc}")
            return None

    d2 = _try_fetch("icon_d2", f"{GAMELJNE_URL}&models=icon_d2")
    eu = _try_fetch("icon_eu", f"{GAMELJNE_URL}&models=icon_eu")
    bm = _try_fetch("best_match", GAMELJNE_URL)

    base = bm or eu or d2
    if base is None:
        raise RuntimeError("Failed to fetch local weather from icon_d2, icon_eu, and best_match")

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
    print(f"Local weather model: {model_label}")
    return merged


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


def detect_hazards(gameljne: dict[str, Any], today_idx: int) -> list[list[str]]:
    """Return active hazard tags ['POLEDICA', 'MEGLA', 'VETROVNO'] for today + next 3 days."""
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
    for offset in range(4):
        idx = today_idx + offset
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
    """Fetch snow depth, live weather code, temperature, and next snow event for 5 resorts."""
    results: list[dict[str, Any]] = []
    for name, lat, lon, elev in RESORTS:
        url = (
            f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
            f"&elevation={elev}&current=temperature_2m,weather_code"
            f"&hourly=snow_depth&daily=snowfall_sum,weather_code"
            f"&forecast_days=16&timezone=Europe%2FLjubljana"
        )
        d = fetch_json(url)
        depths = [x for x in d["hourly"]["snow_depth"][:24] if x is not None]
        depth_cm = round(depths[0] * 100) if depths else 0
        curr = d.get("current", {})
        temp_now = round(float(curr["temperature_2m"])) if curr.get("temperature_2m") is not None else 0
        w_code = curr.get("weather_code")

        daily_dates: list[str] = d["daily"]["time"]
        daily_snow: list[float | None] = d["daily"]["snowfall_sum"]
        daily_codes: list[int | None] = d["daily"]["weather_code"]

        first_i = next(
            (i for i, s in enumerate(daily_snow) if float(s or 0.0) >= 0.2),
            None,
        )
        if first_i is None:
            first_i = next(
                (
                    i
                    for i, (s, c) in enumerate(zip(daily_snow, daily_codes))
                    if float(s or 0.0) >= 0.1 or (c is not None and int(c) in SNOW_CODES)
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
            if first_i == 0:
                date_part = "Danes"
            elif first_i == 1:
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

        results.append(
            {
                "name": name,
                "elev": elev,
                "depth_cm": depth_cm,
                "temp": temp_now,
                "weather_code": w_code,
                "next_snow_label": next_snow_label,
                "has_next_snow": has_next_snow,
            }
        )
    return results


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
        (WIDTH - 12 - draw.textlength(hdr_t, font=fonts["r16"]), 10),
        hdr_t,
        font=fonts["r16"],
        fill=GRAY_DARK,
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
    max_left_x = 366.0
    if sx + draw.textlength(day_lbl, font=fonts["r13"]) + draw.textlength(delta_lbl, font=fonts["b13"]) > max_left_x:
        day_lbl = f" · {sun_info['duration']} "
    draw.text((sx, _vcenter_y(day_lbl, fonts["r13"], ay_mid)), day_lbl, font=fonts["r13"], fill=GRAY_DARK)
    sx += draw.textlength(day_lbl, font=fonts["r13"])
    draw.text(
        (sx, _vcenter_y(delta_lbl, fonts["b13"], ay_mid)),
        fit_text(draw, delta_lbl, fonts["b13"], max(20.0, max_left_x - sx)),
        font=fonts["b13"],
        fill=BLACK,
    )

    draw.line((370, ay + 6, 370, ay + ah_bar - 6), fill=GRAY_LIGHT, width=1)
    draw_moon_icon(img, 392, ay_mid, 11.5, moon_info["phase"], lit_fill=WHITE, dark_fill=BLACK, outline=BLACK)
    moon_txt = fit_text(draw, moon_info["short_label"], fonts["b13"], 170)
    draw.text((410, _vcenter_y(moon_txt, fonts["b13"], ay_mid)), moon_txt, font=fonts["b13"], fill=BLACK)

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
        draw_centered(
            draw,
            cx + cw / 2,
            cy + 111,
            fit_text(draw, wmo_label(daily["weather_code"][idx]), fonts["r15"], cw - 12),
            fonts["r15"],
            GRAY_DARK,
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
            draw_centered(draw, cx + cw / 2, cy + 141, day_precip_label(daily, idx), fonts["r14"], GRAY_MED)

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
            (x + w - 10 - draw.textlength(elev_txt, font=fonts["r13"]), y + 10),
            elev_txt,
            font=fonts["r13"],
            fill=GRAY_DARK,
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
        draw.text((icon_x - t_w - 5, y + 39), t_txt, font=fonts["b17"], fill=GRAY_DARK)

        # Horizontal snow-depth bar
        bx0, bx1 = x + 10, x + w - 10
        by = y + 78
        draw.rectangle((bx0, by, bx1, by + 10), fill=GRAY_BG, outline=GRAY_LIGHT, width=1)
        bw_fill = max(4, round((r["depth_cm"] / max_d) * (bx1 - bx0)))
        draw.rectangle((bx0, by, bx0 + bw_fill, by + 10), fill=BLACK)

        snow_font = (
            (fonts["b14"] if is_wide else fonts["b13"])
            if r["has_next_snow"]
            else (fonts["r14"] if is_wide else fonts["r13"])
        )
        snow_fill = BLACK if r["has_next_snow"] else GRAY_MED
        draw.text(
            (x + 10, y + 96),
            fit_text(draw, r["next_snow_label"], snow_font, w - 20),
            font=snow_font,
            fill=snow_fill,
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
    draw.line((12, 775, WIDTH - 12, 775), fill=GRAY_LIGHT, width=1)
    model_label = gameljne.get("_model_label", "ICON-D2 / ICON-EU")
    draw.text((12, 780), f"Open-Meteo · {model_label}", font=fonts["r12"], fill=GRAY_DARK)
    rf = f"Osveženo: {updated_hm} · Naslednje: {next_hm}"
    draw.text(
        (WIDTH - 12 - draw.textlength(rf, font=fonts["r12"]), 780),
        rf,
        font=fonts["r12"],
        fill=GRAY_DARK,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("L").save(out_path, format="PNG")


def main() -> None:
    from generate_color import HEIGHT as COLOR_H
    from generate_color import WIDTH as COLOR_W
    from generate_color import render_color_dashboard

    gameljne = fetch_gameljne()
    resorts = fetch_resorts()
    out_dir = Path(__file__).resolve().parent / "output"
    out_path = out_dir / "weather.png"
    render_dashboard(gameljne, resorts, out_path)

    with Image.open(out_path) as check:
        assert check.size == (WIDTH, HEIGHT), f"Unexpected size: {check.size}"
        assert check.mode == "L", f"Unexpected mode: {check.mode}"
    print(f"Generated {out_path} ({WIDTH}x{HEIGHT}, mode=L)")

    color_path = out_dir / "weather-color.png"
    render_color_dashboard(gameljne, resorts, color_path)
    with Image.open(color_path) as check_c:
        assert check_c.size == (COLOR_W, COLOR_H), f"Unexpected color size: {check_c.size}"
        assert check_c.mode == "RGB", f"Unexpected color mode: {check_c.mode}"
    print(f"Generated {color_path} ({COLOR_W}x{COLOR_H}, mode=RGB)")


if __name__ == "__main__":
    main()
