"""Generate a 600x800 8-bit grayscale PNG weather dashboard (Design C) for Kindle 4 e-ink."""

from __future__ import annotations

import json
import math
import time
import urllib.error
import urllib.request
from datetime import datetime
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
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,snowfall_sum,precipitation_probability_max,wind_speed_10m_max,wind_gusts_10m_max"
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
        "b24": (bold_path, 24),
        "b22": (bold_path, 22),
        "b20": (bold_path, 20),
        "b18": (bold_path, 18),
        "b16": (bold_path, 16),
        "b15": (bold_path, 15),
        "b14": (bold_path, 14),
        "b13": (bold_path, 13),
        "b12": (bold_path, 12),
        "b11": (bold_path, 11),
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
    pad_x: int = 8,
    h: int = 20,
) -> float:
    """Draw sharp rectangular badge pill and return width."""
    w = draw.textlength(text, font=font) + pad_x * 2
    draw.rectangle((x, y, x + w, y + h), fill=fill)
    draw.text((x + pad_x, y + 3), text, font=font, fill=text_fill)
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
    """Draw a crisp white 6-hour pressure sparkline box on dark hero background."""
    draw.rectangle((x, y, x + w, y + h), outline=GRAY_DARK, width=1, fill=BLACK)
    mid_y = y + h / 2
    # Subtle dashed midline
    for gx in range(int(x + 4), int(x + w - 4), 6):
        draw.line((gx, mid_y, min(gx + 2, x + w - 4), mid_y), fill=GRAY_DARK, width=1)

    if len(series) < 2:
        draw.line((x + 6, mid_y, x + w - 6, mid_y), fill=WHITE, width=2)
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

    draw.line(pts, fill=WHITE, width=2)
    lx, ly = pts[-1]
    draw.ellipse((lx - 3, ly - 3, lx + 3, ly + 3), fill=WHITE)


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
    hdr_t, ftr_t = fmt_datetime_sl(curr["time"])

    # --- 1. FULL-BLEED INVERTED BLACK HERO (y: 0..218) ---
    hero_h = 218
    draw.rectangle((0, 0, WIDTH, hero_h), fill=BLACK)
    draw.text((18, 12), "ZGORNJE GAMELJNE", font=fonts["b22"], fill=WHITE)
    draw.text(
        (WIDTH - 18 - draw.textlength(hdr_t, font=fonts["r16"]), 16),
        hdr_t,
        font=fonts["r16"],
        fill=GRAY_LIGHT,
    )
    draw.line((18, 44, WIDTH - 18, 44), fill=GRAY_DARK, width=1)

    draw_weather_icon(
        draw, 18, 56, 102, curr.get("weather_code"), fg=WHITE, bg=BLACK, cloud_back=GRAY_DARK
    )
    t_now = round(float(curr["temperature_2m"]))
    draw.text((128, 54), f"{t_now}°", font=fonts["b84"], fill=WHITE)

    ix = 300
    mw = WIDTH - 18 - ix
    draw.text(
        (ix, 51),
        fit_text(draw, wmo_label(curr.get("weather_code")), fonts["b22"], mw),
        font=fonts["b22"],
        fill=WHITE,
    )
    feels = round(float(curr.get("apparent_temperature", t_now)))
    wind = round(float(curr.get("wind_speed_10m", 0)))
    gust = round(float(curr.get("wind_gusts_10m", wind)))
    tmin0 = round(float(daily["temperature_2m_min"][today_idx]))
    tmax0 = round(float(daily["temperature_2m_max"][today_idx]))

    draw.text((ix, 81), f"Občutek: {feels}°C · Veter: {wind} km/h", font=fonts["r14"], fill=GRAY_LIGHT)
    draw.text((ix, 101), f"Sunki: {gust} km/h · Danes: {tmin0}° / {tmax0}°", font=fonts["r14"], fill=GRAY_LIGHT)

    # Pressure + 6h sparkline inside hero (y: 124..156)
    draw.text((ix, 124), f"Tlak: {round(cur_p)} hPa", font=fonts["b14"], fill=WHITE)
    sign = "+" if delta_p >= 0.05 else ""
    delta_str = f"{sign}{delta_p:.1f}".replace(".", ",")
    draw.text((ix, 143), f"6h: {delta_str} hPa ({p_trend})", font=fonts["r12"], fill=GRAY_LIGHT)
    draw_pressure_sparkline(draw, 478, 124, 104, 32, p_series)

    # Hazard pills row (y: 176..198)
    px = 18
    today_tags = hazards[0]
    if today_tags:
        draw.text((px, 180), "RAZMERE:", font=fonts["b12"], fill=GRAY_LIGHT)
        px += draw.textlength("RAZMERE:", font=fonts["b12"]) + 10
        for tag in today_tags:
            pw = draw_pill(draw, px, 176, tag, fonts["b12"], fill=WHITE, text_fill=BLACK, h=22)
            px += pw + 8
    else:
        draw_pill(draw, px, 176, "Brez opozoril danes", fonts["r12"], fill=GRAY_DARK, text_fill=WHITE, h=22)

    # --- 2. NEXT 3 DAYS CARDS (y: 226..394) ---
    cy, ch, cw, gap = 226, 168, 180, 12
    for offset in range(3):
        idx = today_idx + 1 + offset
        cx = 18 + offset * (cw + gap)
        draw.rectangle((cx, cy, cx + cw, cy + ch), outline=BLACK, width=1)
        draw_centered(draw, cx + cw / 2, cy + 7, fmt_date_sl(daily["time"][idx]), fonts["b14"], BLACK)
        draw.line((cx + 10, cy + 27, cx + cw - 10, cy + 27), fill=GRAY_LIGHT, width=1)
        draw_weather_icon(draw, cx + (cw - 48) / 2, cy + 31, 48, daily["weather_code"][idx])
        tmax = round(float(daily["temperature_2m_max"][idx]))
        tmin = round(float(daily["temperature_2m_min"][idx]))
        draw_centered(draw, cx + cw / 2, cy + 82, f"{tmax}° / {tmin}°", fonts["b20"], BLACK)
        draw_centered(
            draw,
            cx + cw / 2,
            cy + 108,
            fit_text(draw, wmo_label(daily["weather_code"][idx]), fonts["r13"], cw - 12),
            fonts["r13"],
            GRAY_DARK,
        )

        d_tags = hazards[offset + 1]
        if d_tags:
            tag_txt = " · ".join(d_tags[:2])
            tw_tag = draw.textlength(tag_txt, font=fonts["b11"]) + 12
            draw_pill(
                draw,
                cx + (cw - tw_tag) / 2,
                cy + 137,
                tag_txt,
                fonts["b11"],
                fill=BLACK,
                text_fill=WHITE,
                pad_x=6,
                h=20,
            )
        else:
            draw_centered(draw, cx + cw / 2, cy + 140, day_precip_label(daily, idx), fonts["r12"], GRAY_MED)

    # --- 3. SNOW FORECAST BANNER (y: 404..478) ---
    sy, sh = 404, 74
    draw.rectangle((18, sy, WIDTH - 18, sy + sh), fill=GRAY_BG, outline=BLACK, width=2)
    draw_snowflake(draw, 50, sy + sh / 2, 19, color=BLACK, stroke=3)
    draw.text((82, sy + 9), "NAPOVED SNEŽENJA · ZGORNJE GAMELJNE (16 DNI)", font=fonts["b11"], fill=GRAY_DARK)
    draw.text((82, sy + 25), fit_text(draw, snow_info["headline"], fonts["b18"], WIDTH - 104), font=fonts["b18"], fill=BLACK)
    draw.text((82, sy + 49), fit_text(draw, snow_info["detail"], fonts["r13"], WIDTH - 104), font=fonts["r13"], fill=GRAY_DARK)

    # --- 4. SKI SLOPES 3 + 2 GRID WITH WEATHER ICONS (y: 488..768) ---
    ky = 488
    draw.text((18, ky), "SMUČIŠČA · VIŠINA SNEGA", font=fonts["b16"], fill=BLACK)
    draw.line((18, ky + 23, WIDTH - 18, ky + 23), fill=BLACK, width=2)

    max_d = max([60] + [r["depth_cm"] for r in resorts])

    def draw_resort_card(x: float, y: float, w: float, h: float, r: dict[str, Any]) -> None:
        draw.rectangle((x, y, x + w, y + h), outline=BLACK, width=2)
        draw.text((x + 11, y + 8), r["name"], font=fonts["b16"], fill=BLACK)
        elev_txt = f"{r['elev']} m"
        draw.text(
            (x + w - 11 - draw.textlength(elev_txt, font=fonts["r12"]), y + 11),
            elev_txt,
            font=fonts["r12"],
            fill=GRAY_DARK,
        )

        # Snow depth (left) + Temperature & Weather icon (right)
        draw.text((x + 11, y + 34), f"{r['depth_cm']} cm", font=fonts["b24"], fill=BLACK)

        icon_sz = 34
        icon_x = x + w - 10 - icon_sz
        icon_y = y + 31
        draw_weather_icon(draw, icon_x, icon_y, icon_sz, r["weather_code"])

        t_txt = f"{r['temp']}°"
        t_w = draw.textlength(t_txt, font=fonts["b15"])
        draw.text((icon_x - t_w - 5, y + 40), t_txt, font=fonts["b15"], fill=GRAY_DARK)

        # Horizontal snow-depth bar
        bx0, bx1 = x + 11, x + w - 11
        by = y + 74
        draw.rectangle((bx0, by, bx1, by + 8), fill=GRAY_BG, outline=GRAY_LIGHT, width=1)
        bw_fill = max(4, round((r["depth_cm"] / max_d) * (bx1 - bx0)))
        draw.rectangle((bx0, by, bx0 + bw_fill, by + 8), fill=BLACK)

        snow_font = fonts["b11"] if r["has_next_snow"] else fonts["r11"]
        snow_fill = BLACK if r["has_next_snow"] else GRAY_MED
        draw.text(
            (x + 11, y + 90),
            fit_text(draw, r["next_snow_label"], snow_font, w - 22),
            font=snow_font,
            fill=snow_fill,
        )

    r1_y, r_h = ky + 30, 118
    w3, g3 = 180, 12
    for i in range(3):
        draw_resort_card(18 + i * (w3 + g3), r1_y, w3, r_h, resorts[i])

    r2_y = r1_y + r_h + 10
    w2, g2 = 276, 12
    for i in range(2):
        draw_resort_card(18 + i * (w2 + g2), r2_y, w2, r_h, resorts[3 + i])

    # --- 5. FOOTER (y: 774..798) ---
    draw.line((18, 774, WIDTH - 18, 774), fill=GRAY_LIGHT, width=1)
    draw.text((18, 779), "Open-Meteo · Zg. Gameljne & Smučišča", font=fonts["r12"], fill=GRAY_DARK)
    rf = f"Osveženo: {ftr_t}"
    draw.text(
        (WIDTH - 18 - draw.textlength(rf, font=fonts["r12"]), 779),
        rf,
        font=fonts["r12"],
        fill=GRAY_DARK,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("L").save(out_path, format="PNG")


def main() -> None:
    gameljne = fetch_json(GAMELJNE_URL)
    resorts = fetch_resorts()
    out_path = Path(__file__).resolve().parent / "output" / "weather.png"
    render_dashboard(gameljne, resorts, out_path)

    with Image.open(out_path) as check:
        assert check.size == (WIDTH, HEIGHT), f"Unexpected size: {check.size}"
        assert check.mode == "L", f"Unexpected mode: {check.mode}"
    print(f"Generated {out_path} ({WIDTH}x{HEIGHT}, mode=L)")


if __name__ == "__main__":
    main()
