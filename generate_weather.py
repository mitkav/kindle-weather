"""Generate a 600x800 8-bit grayscale PNG weather dashboard for Kindle 4 e-ink."""

from __future__ import annotations

import json
import math
import os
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
GRAY_LIGHT = 190
GRAY_BG = 235

GAMELJNE_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude=46.1225&longitude=14.4875"
    "&current=temperature_2m,apparent_temperature,weather_code,wind_speed_10m,snowfall"
    "&daily=weather_code,temperature_2m_max,temperature_2m_min,precipitation_sum,snowfall_sum,precipitation_probability_max"
    "&hourly=snowfall,weather_code,temperature_2m"
    "&forecast_days=16&timezone=Europe%2FLjubljana"
)

PIRAN_URL = (
    "https://api.open-meteo.com/v1/forecast"
    "?latitude=45.5283&longitude=13.5683"
    "&current=temperature_2m,weather_code,wind_speed_10m,wind_gusts_10m,wind_direction_10m"
    "&hourly=temperature_2m,wind_speed_10m,wind_gusts_10m,wind_direction_10m,weather_code"
    "&wind_speed_unit=kn&forecast_days=3&timezone=Europe%2FLjubljana"
)

DAYS_SL = ["Pon", "Tor", "Sre", "Čet", "Pet", "Sob", "Ned"]
MONTHS_SL = [
    "",
    "jan",
    "feb",
    "mar",
    "apr",
    "maj",
    "jun",
    "jul",
    "avg",
    "sep",
    "okt",
    "nov",
    "dec",
]

COMPASS_16 = [
    "S",
    "SSV",
    "SV",
    "VSV",
    "V",
    "VJV",
    "JV",
    "JJV",
    "J",
    "JJZ",
    "JZ",
    "ZJZ",
    "Z",
    "ZSZ",
    "SZ",
    "SSZ",
]

ADRIATIC_WINDS = [
    "Tramontana",
    "Burja",
    "Levant",
    "Jugo",
    "Oštro",
    "Lebič",
    "Ponent",
    "Maestral",
]

SNOW_CODES = {71, 73, 75, 77, 85, 86}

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
            req = urllib.request.Request(
                url, headers={"User-Agent": "kindle-weather/1.0"}
            )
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

    sizes = {
        "b22": (bold_path, 22),
        "b64": (bold_path, 64),
        "b34": (bold_path, 34),
        "b30": (bold_path, 30),
        "b20": (bold_path, 20),
        "b18": (bold_path, 18),
        "b16": (bold_path, 16),
        "b15": (bold_path, 15),
        "b14": (bold_path, 14),
        "b13": (bold_path, 13),
        "b12": (bold_path, 12),
        "r16": (reg_path, 16),
        "r15": (reg_path, 15),
        "r14": (reg_path, 14),
        "r13": (reg_path, 13),
        "r12": (reg_path, 12),
    }
    return {k: ImageFont.truetype(str(path), sz) for k, (path, sz) in sizes.items()}


def fmt_date_sl(date_str: str) -> str:
    """Format YYYY-MM-DD as 'Pon, 7. dec'."""
    dt = datetime.strptime(date_str[:10], "%Y-%m-%d")
    return f"{DAYS_SL[dt.weekday()]}, {dt.day}. {MONTHS_SL[dt.month]}"


def fmt_datetime_sl(dt_str: str) -> tuple[str, str]:
    """Format YYYY-MM-DDTHH:MM as ('Ned, 6. dec · 18:30', '06.12.2026 18:30')."""
    dt = datetime.strptime(dt_str[:16], "%Y-%m-%dT%H:%M")
    header = f"{DAYS_SL[dt.weekday()]}, {dt.day}. {MONTHS_SL[dt.month]} · {dt:%H:%M}"
    footer = f"{dt:%d.%m.%Y %H:%M}"
    return header, footer


def sl_days_countdown(days: int) -> str:
    """Return Slovenian countdown phrase for N days ahead."""
    if days <= 0:
        return "Danes!"
    if days == 1:
        return "Jutri!"
    rem100 = days % 100
    if rem100 == 1:
        unit = "dan"
    elif rem100 == 2:
        unit = "dni"
    elif rem100 in (3, 4):
        unit = "dni"
    else:
        unit = "dni"
    return f"Čez {days} {unit}"


def wmo_label(code: int | None) -> str:
    """Map WMO code to concise Slovenian weather string."""
    if code is None:
        return "Neznano"
    return WMO_LABELS_SL.get(int(code), "Spremenljivo")


def compass_sl(deg: float | None) -> str:
    """Convert meteorological wind direction degrees to Slovenian 16-point compass."""
    if deg is None:
        return "?"
    idx = int((deg + 11.25) // 22.5) % 16
    return COMPASS_16[idx]


def adriatic_wind_name(deg: float | None, speed_kn: float | None) -> str:
    """Return local Adriatic wind name + compass direction when wind >= 4 kt."""
    comp = compass_sl(deg)
    if deg is None or speed_kn is None or speed_kn < 4.0:
        return f"BREZVETRJE ({comp})"
    idx8 = int((deg + 22.5) // 45.0) % 8
    return f"{ADRIATIC_WINDS[idx8].upper()} ({comp})"


def fit_text(
    draw: ImageDraw.ImageDraw, text: str, font: ImageFont.FreeTypeFont, max_w: int
) -> str:
    """Truncate text with ellipsis if wider than max_w."""
    if draw.textlength(text, font=font) <= max_w:
        return text
    trimmed = text
    while len(trimmed) > 1 and draw.textlength(trimmed + "…", font=font) > max_w:
        trimmed = trimmed[:-1]
    return trimmed + "…"


def draw_centered(
    draw: ImageDraw.ImageDraw,
    cx: float,
    y: float,
    text: str,
    font: ImageFont.FreeTypeFont,
    fill: int = BLACK,
) -> None:
    """Draw text horizontally centered at cx."""
    w = draw.textlength(text, font=font)
    draw.text((cx - w / 2, y), text, font=font, fill=fill)


def draw_sun(draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, stroke: int) -> None:
    """Draw sun icon centered at (cx, cy)."""
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=BLACK, width=stroke, fill=WHITE)
    inner = r * 1.35
    outer = r * 1.85
    for k in range(8):
        ang = k * math.pi / 4
        x1 = cx + inner * math.cos(ang)
        y1 = cy + inner * math.sin(ang)
        x2 = cx + outer * math.cos(ang)
        y2 = cy + outer * math.sin(ang)
        draw.line((x1, y1, x2, y2), fill=BLACK, width=stroke)


def draw_cloud(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    scale: float,
    stroke: int,
    fill: int = WHITE,
) -> None:
    """Draw crisp cloud centered around (cx, cy)."""
    s = scale
    # Overlapping puffs filled white first, then outline
    puffs = [
        (cx - 24 * s, cy - 6 * s, cx - 2 * s, cy + 16 * s),
        (cx - 14 * s, cy - 20 * s, cx + 14 * s, cy + 8 * s),
        (cx + 2 * s, cy - 12 * s, cx + 26 * s, cy + 14 * s),
    ]
    for box in puffs:
        draw.ellipse(box, fill=fill)
    draw.rectangle((cx - 15 * s, cy - 1 * s, cx + 16 * s, cy + 16 * s), fill=fill)

    # Outer arcs/circles
    draw.arc((cx - 24 * s, cy - 6 * s, cx - 2 * s, cy + 16 * s), 90, 270, fill=BLACK, width=stroke)
    draw.arc((cx - 14 * s, cy - 20 * s, cx + 14 * s, cy + 8 * s), 185, 355, fill=BLACK, width=stroke)
    draw.arc((cx + 2 * s, cy - 12 * s, cx + 26 * s, cy + 14 * s), 275, 90, fill=BLACK, width=stroke)
    draw.line((cx - 13 * s, cy + 16 * s, cx + 14 * s, cy + 16 * s), fill=BLACK, width=stroke)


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
        dx = r * math.cos(ang)
        dy = r * math.sin(ang)
        draw.line((cx - dx, cy - dy, cx + dx, cy + dy), fill=color, width=stroke)
    for k in range(6):
        ang = k * math.pi / 3
        bx = cx + r * 0.62 * math.cos(ang)
        by = cy + r * 0.62 * math.sin(ang)
        for sign in (-1, 1):
            b_ang = ang + sign * 0.75
            tx = bx + r * 0.28 * math.cos(b_ang)
            ty = by + r * 0.28 * math.sin(b_ang)
            draw.line((bx, by, tx, ty), fill=color, width=max(1, stroke - 1))


def draw_weather_icon(
    draw: ImageDraw.ImageDraw, x: float, y: float, size: float, code: int | None
) -> None:
    """Draw a high-contrast e-ink weather icon in box (x, y, x+size, y+size)."""
    c = 0 if code is None else int(code)
    cx = x + size / 2
    cy = y + size / 2
    s = size / 64.0
    stroke = max(2, round(2.4 * s))

    if c == 0:
        draw_sun(draw, cx, cy, 13 * s, stroke)
    elif c in (1, 2):
        draw_sun(draw, cx - 10 * s, cy - 10 * s, 9.5 * s, stroke)
        draw_cloud(draw, cx + 4 * s, cy + 6 * s, s * 0.92, stroke, fill=WHITE)
    elif c == 3:
        draw_cloud(draw, cx - 5 * s, cy - 6 * s, s * 0.8, max(2, stroke - 1), fill=GRAY_BG)
        draw_cloud(draw, cx + 3 * s, cy + 4 * s, s * 1.0, stroke, fill=WHITE)
    elif c in (45, 48):
        draw_cloud(draw, cx, cy - 9 * s, s * 0.85, stroke, fill=WHITE)
        for row in range(3):
            yy = cy + (10 + row * 7) * s
            draw.line((cx - 20 * s, yy, cx + 20 * s, yy), fill=BLACK, width=stroke)
    elif c in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        draw_cloud(draw, cx, cy - 9 * s, s * 0.95, stroke, fill=WHITE)
        drops = [-12, 0, 12] if c in (53, 55, 63, 65, 81, 82) else [-7, 7]
        for dx in drops:
            x0 = cx + dx * s
            draw.line((x0, cy + 10 * s, x0 - 4 * s, cy + 21 * s), fill=BLACK, width=stroke)
    elif c in SNOW_CODES:
        draw_cloud(draw, cx, cy - 10 * s, s * 0.92, stroke, fill=WHITE)
        for dx in (-10, 10):
            draw_snowflake(draw, cx + dx * s, cy + 17 * s, 5.5 * s, color=BLACK, stroke=max(1, stroke - 1))
    elif c >= 95:
        draw_cloud(draw, cx, cy - 10 * s, s * 0.95, stroke, fill=WHITE)
        bolt = [
            (cx + 2 * s, cy + 6 * s),
            (cx - 6 * s, cy + 17 * s),
            (cx + 1 * s, cy + 17 * s),
            (cx - 4 * s, cy + 28 * s),
        ]
        draw.line(bolt, fill=BLACK, width=stroke + 1)
    else:
        draw_cloud(draw, cx, cy, s, stroke, fill=WHITE)


def draw_wind_arrow(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    deg_from: float | None,
    stroke: int = 2,
) -> None:
    """Draw compass circle with arrow pointing where wind is blowing TO."""
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), outline=BLACK, width=max(1, stroke - 1), fill=WHITE)
    if deg_from is None:
        return
    # Meteorological wind direction is where wind comes FROM; arrow points TO (+180 deg)
    # Screen coordinates: 0 deg (North/Up) = -pi/2, 90 deg (East/Right) = 0
    to_deg = (deg_from + 180.0) % 360.0
    ang = math.radians(to_deg - 90.0)
    tip_r = r * 0.70
    tail_r = r * 0.60
    x_tip = cx + tip_r * math.cos(ang)
    y_tip = cy + tip_r * math.sin(ang)
    x_tail = cx - tail_r * math.cos(ang)
    y_tail = cy - tail_r * math.sin(ang)
    draw.line((x_tail, y_tail, x_tip, y_tip), fill=BLACK, width=stroke)

    head_len = r * 0.42
    p1 = (
        x_tip - head_len * math.cos(ang - 0.52),
        y_tip - head_len * math.sin(ang - 0.52),
    )
    p2 = (
        x_tip - head_len * math.cos(ang + 0.52),
        y_tip - head_len * math.sin(ang + 0.52),
    )
    draw.polygon([(x_tip, y_tip), p1, p2], fill=BLACK)


def find_next_snow(gameljne: dict[str, Any]) -> dict[str, Any]:
    """Scan 16-day forecast for Zgornje Gameljne and summarize next snow."""
    daily = gameljne["daily"]
    hourly = gameljne["hourly"]
    dates: list[str] = daily["time"]
    snow_sums: list[float | None] = daily["snowfall_sum"]
    codes: list[int | None] = daily["weather_code"]
    probs: list[int | None] = daily["precipitation_probability_max"]
    t_mins: list[float | None] = daily["temperature_2m_min"]

    hourly_snow_by_date: dict[str, float] = {}
    for t_str, s_val in zip(hourly["time"], hourly["snowfall"]):
        d_str = t_str[:10]
        hourly_snow_by_date[d_str] = hourly_snow_by_date.get(d_str, 0.0) + float(s_val or 0.0)

    snow_days: list[dict[str, Any]] = []
    for idx, d_str in enumerate(dates):
        s_sum = float(snow_sums[idx] or 0.0)
        h_sum = hourly_snow_by_date.get(d_str, 0.0)
        code = codes[idx]
        if s_sum >= 0.1 or h_sum >= 0.05 or (code is not None and int(code) in SNOW_CODES):
            snow_days.append(
                {
                    "idx": idx,
                    "date": d_str,
                    "cm": max(s_sum, h_sum),
                    "prob": probs[idx],
                    "code": code,
                }
            )

    if snow_days:
        first = snow_days[0]
        countdown = sl_days_countdown(first["idx"])
        date_lbl = fmt_date_sl(first["date"])
        cm = first["cm"]
        cm_txt = f"~{cm:.1f} cm snega" if cm >= 0.5 else "Rahel sneg (<0,5 cm)"
        cm_txt = cm_txt.replace(".", ",")
        prob = first["prob"]
        prob_txt = f"Verjetnost: {prob}%" if prob is not None else ""
        extra = ""
        if len(snow_days) > 1:
            nxt = snow_days[1]
            extra = f" · Nato še {fmt_date_sl(nxt['date'])}"
        detail = f"{cm_txt}" + (f" · {prob_txt}" if prob_txt else "") + extra
        return {
            "has_snow": True,
            "headline": f"{countdown} — {date_lbl}",
            "detail": detail,
        }

    # Find coldest upcoming day when no snow is forecast
    valid_mins = [(float(t), dates[i]) for i, t in enumerate(t_mins) if t is not None]
    if valid_mins:
        coldest_t, coldest_d = min(valid_mins, key=lambda x: x[0])
        cold_str = f"Najnižja napovedana temp.: {round(coldest_t)}°C ({fmt_date_sl(coldest_d)})"
    else:
        cold_str = "V 16-dnevni napovedi ni sneženja."
    return {
        "has_snow": False,
        "headline": "Brez snega v naslednjih 16 dneh",
        "detail": cold_str,
    }


def select_piran_slots(piran: dict[str, Any]) -> list[dict[str, Any]]:
    """Pick 6 upcoming 6-hour slots from Piran hourly forecast."""
    hourly = piran["hourly"]
    curr_time = datetime.strptime(piran["current"]["time"][:16], "%Y-%m-%dT%H:%M")

    candidates: list[dict[str, Any]] = []
    for i, t_str in enumerate(hourly["time"]):
        dt = datetime.strptime(t_str[:16], "%Y-%m-%dT%H:%M")
        diff_h = (dt - curr_time).total_seconds() / 3600.0
        if diff_h >= 1.5 and dt.hour % 6 == 0:
            candidates.append(
                {
                    "dt": dt,
                    "label": f"{DAYS_SL[dt.weekday()]} {dt.hour:02d}h",
                    "temp": hourly["temperature_2m"][i],
                    "wind": hourly["wind_speed_10m"][i],
                    "gust": hourly["wind_gusts_10m"][i],
                    "dir": hourly["wind_direction_10m"][i],
                }
            )
        if len(candidates) == 6:
            break

    # Fallback every 6 hours from +3h if exact 6h alignment yielded < 6
    if len(candidates) < 6:
        candidates = []
        for i, t_str in enumerate(hourly["time"]):
            dt = datetime.strptime(t_str[:16], "%Y-%m-%dT%H:%M")
            diff_h = (dt - curr_time).total_seconds() / 3600.0
            if diff_h >= 2.0 and (round(diff_h) % 6 == 3 or len(candidates) == 0):
                if not candidates or (dt - candidates[-1]["dt"]).total_seconds() >= 5.5 * 3600:
                    candidates.append(
                        {
                            "dt": dt,
                            "label": f"{DAYS_SL[dt.weekday()]} {dt.hour:02d}h",
                            "temp": hourly["temperature_2m"][i],
                            "wind": hourly["wind_speed_10m"][i],
                            "gust": hourly["wind_gusts_10m"][i],
                            "dir": hourly["wind_direction_10m"][i],
                        }
                    )
            if len(candidates) == 6:
                break
    return candidates[:6]


def render_dashboard(gameljne: dict[str, Any], piran: dict[str, Any], out_path: Path) -> None:
    """Render 600x800 8-bit grayscale weather PNG."""
    fonts = load_fonts()
    img = Image.new("L", (WIDTH, HEIGHT), WHITE)
    draw = ImageDraw.Draw(img)

    curr_g = gameljne["current"]
    daily_g = gameljne["daily"]
    header_time, footer_time = fmt_datetime_sl(curr_g["time"])

    # --- TOP HEADER (y: 0..52) ---
    draw.text((18, 13), "ZGORNJE GAMELJNE", font=fonts["b22"], fill=BLACK)
    tw = draw.textlength(header_time, font=fonts["r16"])
    draw.text((WIDTH - 18 - tw, 17), header_time, font=fonts["r16"], fill=GRAY_DARK)
    draw.line((18, 49, WIDTH - 18, 49), fill=BLACK, width=2)

    # --- SECTION 1A: CURRENT GAMELJNE (y: 54..166) ---
    draw_weather_icon(draw, 22, 62, 92, curr_g.get("weather_code"))

    temp_now = round(float(curr_g["temperature_2m"]))
    temp_str = f"{temp_now}°"
    draw.text((126, 68), temp_str, font=fonts["b64"], fill=BLACK)

    info_x = 278
    max_info_w = WIDTH - 18 - info_x
    cond_str = fit_text(draw, wmo_label(curr_g.get("weather_code")), fonts["b22"], max_info_w)
    draw.text((info_x, 66), cond_str, font=fonts["b22"], fill=BLACK)

    feels = round(float(curr_g.get("apparent_temperature", temp_now)))
    wind_kmh = round(float(curr_g.get("wind_speed_10m", 0.0)))
    line1 = fit_text(
        draw, f"Občutek: {feels}°C · Veter: {wind_kmh} km/h", fonts["r15"], max_info_w
    )
    draw.text((info_x, 99), line1, font=fonts["r15"], fill=GRAY_DARK)

    t_min_0 = round(float(daily_g["temperature_2m_min"][0]))
    t_max_0 = round(float(daily_g["temperature_2m_max"][0]))
    precip_0 = float(daily_g["precipitation_sum"][0] or 0.0)
    precip_0_str = f"{precip_0:.1f}".replace(".", ",") if precip_0 > 0 else "0"
    line2 = fit_text(
        draw,
        f"Danes: {t_min_0}° / {t_max_0}° · Padavine: {precip_0_str} mm",
        fonts["r15"],
        max_info_w,
    )
    draw.text((info_x, 124), line2, font=fonts["r15"], fill=GRAY_DARK)

    # --- SECTION 1B: NEXT 3 DAYS CARDS (y: 170..356) ---
    card_y = 170
    card_h = 186
    card_w = 180
    gap = 12
    for offset in range(3):
        idx = offset + 1
        cx = 18 + offset * (card_w + gap)
        draw.rectangle((cx, card_y, cx + card_w, card_y + card_h), outline=BLACK, width=2)
        draw.rectangle((cx + 1, card_y + 1, cx + card_w - 1, card_y + 30), fill=GRAY_BG)
        draw.line((cx, card_y + 30, cx + card_w, card_y + 30), fill=BLACK, width=1)

        day_lbl = fmt_date_sl(daily_g["time"][idx])
        draw_centered(draw, cx + card_w / 2, card_y + 6, day_lbl, fonts["b15"], BLACK)

        d_code = daily_g["weather_code"][idx]
        draw_weather_icon(draw, cx + (card_w - 54) / 2, card_y + 35, 54, d_code)

        tmax = round(float(daily_g["temperature_2m_max"][idx]))
        tmin = round(float(daily_g["temperature_2m_min"][idx]))
        t_pair = f"{tmax}° / {tmin}°"
        draw_centered(draw, cx + card_w / 2, card_y + 93, t_pair, fonts["b22"], BLACK)

        d_cond = fit_text(draw, wmo_label(d_code), fonts["r14"], card_w - 14)
        draw_centered(draw, cx + card_w / 2, card_y + 123, d_cond, fonts["r14"], GRAY_DARK)

        snow_cm = float(daily_g["snowfall_sum"][idx] or 0.0)
        rain_mm = float(daily_g["precipitation_sum"][idx] or 0.0)
        prob_p = daily_g["precipitation_probability_max"][idx]
        if snow_cm >= 0.1:
            bot_txt = f"Sneg: {snow_cm:.1f} cm".replace(".", ",")
            if prob_p is not None:
                bot_txt += f" ({prob_p}%)"
        elif rain_mm >= 0.1:
            bot_txt = f"Dež: {rain_mm:.1f} mm".replace(".", ",")
            if prob_p is not None:
                bot_txt += f" ({prob_p}%)"
        elif prob_p is not None and prob_p >= 15:
            bot_txt = f"Verj. padavin: {prob_p}%"
        else:
            bot_txt = "Brez padavin"
        bot_txt = fit_text(draw, bot_txt, fonts["b13"], card_w - 12)
        draw_centered(draw, cx + card_w / 2, card_y + 153, bot_txt, fonts["b13"], BLACK)

    # --- SECTION 2: NEXT SNOW BANNER (y: 368..474) ---
    snow_info = find_next_snow(gameljne)
    sy = 368
    sh = 104
    draw.rectangle((18, sy, WIDTH - 18, sy + sh), outline=BLACK, width=2)
    badge_w = 82
    draw.rectangle((18, sy, 18 + badge_w, sy + sh), fill=BLACK)
    draw_snowflake(draw, 18 + badge_w / 2, sy + sh / 2, 26, color=WHITE, stroke=3)

    sx = 18 + badge_w + 16
    s_max_w = WIDTH - 30 - sx
    draw.text(
        (sx, sy + 12),
        "NASLEDNJI SNEG · ZGORNJE GAMELJNE (16 DNI)",
        font=fonts["b12"],
        fill=GRAY_DARK,
    )
    headline = fit_text(draw, snow_info["headline"], fonts["b22"], s_max_w)
    draw.text((sx, sy + 35), headline, font=fonts["b22"], fill=BLACK)
    detail = fit_text(draw, snow_info["detail"], fonts["r15"], s_max_w)
    draw.text((sx, sy + 68), detail, font=fonts["r15"], fill=GRAY_DARK)

    # --- SECTION 3: PIRAN WIND (kt) & TEMP (y: 486..766) ---
    py = 486
    draw.text((18, py + 2), "PIRAN · VETER IN TEMPERATURA", font=fonts["b18"], fill=BLACK)

    curr_p = piran["current"]
    p_wind = float(curr_p.get("wind_speed_10m") or 0.0)
    p_gust = float(curr_p.get("wind_gusts_10m") or p_wind)
    p_dir = curr_p.get("wind_direction_10m")
    wind_badge = adriatic_wind_name(p_dir, p_wind)

    bw = draw.textlength(wind_badge, font=fonts["b13"]) + 20
    draw.rectangle((WIDTH - 18 - bw, py, WIDTH - 18, py + 24), fill=BLACK)
    draw.text((WIDTH - 18 - bw + 10, py + 4), wind_badge, font=fonts["b13"], fill=WHITE)
    draw.line((18, py + 31, WIDTH - 18, py + 31), fill=BLACK, width=2)

    # Current Piran row (y: 524..586)
    p_temp = round(float(curr_p["temperature_2m"]))
    draw_weather_icon(draw, 18, py + 38, 46, curr_p.get("weather_code"))
    draw.text((72, py + 41), f"{p_temp}°C", font=fonts["b34"], fill=BLACK)
    p_cond = fit_text(draw, wmo_label(curr_p.get("weather_code")), fonts["r14"], 140)
    draw.text((74, py + 80), p_cond, font=fonts["r14"], fill=GRAY_DARK)

    # Current wind direction arrow + knots
    draw_wind_arrow(draw, 286, py + 66, 22, p_dir, stroke=2)
    kn_str = f"{round(p_wind)} kt"
    draw.text((322, py + 41), kn_str, font=fonts["b34"], fill=BLACK)
    gust_str = f"Sunki: {round(p_gust)} kt · {compass_sl(p_dir)}"
    draw.text((322, py + 80), gust_str, font=fonts["r15"], fill=GRAY_DARK)

    # 6-slot upcoming Piran forecast table (y: 594..766)
    slots = select_piran_slots(piran)
    ty = 594
    th = 172
    draw.rectangle((18, ty, WIDTH - 18, ty + th), outline=BLACK, width=1)
    draw.rectangle((19, ty + 1, WIDTH - 19, ty + 25), fill=GRAY_BG)
    draw.line((18, ty + 25, WIDTH - 18, ty + 25), fill=BLACK, width=1)

    max_scale = max(
        [24.0]
        + [float(s["gust"] or s["wind"] or 0.0) for s in slots]
    )

    col_w = (WIDTH - 36) / 6.0
    for i, slot in enumerate(slots):
        x0 = 18 + i * col_w
        cx = x0 + col_w / 2
        if i > 0:
            draw.line((x0, ty, x0, ty + th), fill=GRAY_LIGHT, width=1)

        draw_centered(draw, cx, ty + 5, slot["label"], fonts["b13"], BLACK)
        draw_wind_arrow(draw, cx, ty + 46, 13, slot["dir"], stroke=2)
        draw_centered(draw, cx, ty + 62, compass_sl(slot["dir"]), fonts["b12"], GRAY_DARK)

        # Wind bar (y: 80..116 -> max height 34px)
        bar_bottom = ty + 114
        bar_max_h = 34
        w_val = float(slot["wind"] or 0.0)
        g_val = float(slot["gust"] or w_val)
        w_h = max(2, round((w_val / max_scale) * bar_max_h))
        g_h = max(w_h, round((g_val / max_scale) * bar_max_h))

        bar_w = 18
        if g_h > w_h:
            draw.rectangle(
                (cx - bar_w / 2, bar_bottom - g_h, cx + bar_w / 2, bar_bottom),
                fill=GRAY_LIGHT,
                outline=GRAY_DARK,
                width=1,
            )
        draw.rectangle(
            (cx - bar_w / 2, bar_bottom - w_h, cx + bar_w / 2, bar_bottom),
            fill=BLACK,
        )

        draw_centered(draw, cx, ty + 118, f"{round(w_val)} kt", fonts["b14"], BLACK)
        draw_centered(draw, cx, ty + 135, f"s.{round(g_val)}", fonts["r12"], GRAY_DARK)
        draw_centered(draw, cx, ty + 151, f"{round(float(slot['temp']))}°", fonts["b15"], BLACK)

    # --- FOOTER (y: 774..798) ---
    draw.line((18, 774, WIDTH - 18, 774), fill=GRAY_LIGHT, width=1)
    draw.text((18, 779), "Open-Meteo · Zg. Gameljne & Piran", font=fonts["r12"], fill=GRAY_DARK)
    rf = f"Osveženo: {footer_time}"
    rfw = draw.textlength(rf, font=fonts["r12"])
    draw.text((WIDTH - 18 - rfw, 779), rf, font=fonts["r12"], fill=GRAY_DARK)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    final = img.convert("L")
    final.save(out_path, format="PNG")


def main() -> None:
    gameljne = fetch_json(GAMELJNE_URL)
    piran = fetch_json(PIRAN_URL)
    out_path = Path(__file__).resolve().parent / "output" / "weather.png"
    render_dashboard(gameljne, piran, out_path)

    with Image.open(out_path) as check:
        assert check.size == (WIDTH, HEIGHT), f"Unexpected size: {check.size}"
        assert check.mode == "L", f"Unexpected mode: {check.mode}"
    print(f"Generated {out_path} ({WIDTH}x{HEIGHT}, mode=L)")


if __name__ == "__main__":
    main()
