"""Generate a 1200x1600 (2x Retina) full-color PNG weather dashboard for phone & desktop."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

from PIL import Image, ImageDraw, ImageFont

WIDTH = 1200
HEIGHT = 1600

# Modern Alpine daylight palette
BG_CANVAS = (238, 243, 249)     # #EEF3F9
CARD_BG = (255, 255, 255)       # #FFFFFF
CARD_BORDER = (203, 213, 225)   # #CBD5E1
CARD_HEADER_BG = (239, 246, 255)  # #EFF6FF

INK_NAVY = (15, 41, 66)         # #0F2942
INK_DARK = (15, 23, 42)         # #0F172A
INK_MUTED = (71, 85, 105)       # #475569
INK_LIGHT = (148, 163, 184)     # #94A3B8

ACCENT_BLUE = (37, 99, 235)     # #2563EB
ACCENT_BLUE_DARK = (29, 78, 216)  # #1D4ED8
ACCENT_BLUE_SOFT = (219, 234, 254)  # #DBEAFE
GLACIER = (2, 132, 199)         # #0284C7
GLACIER_DARK = (3, 105, 161)    # #0369A1
GLACIER_DEEP = (12, 74, 110)    # #0C4A6E
GLACIER_BG = (224, 242, 254)    # #E0F2FE
BAR_TRACK = (226, 232, 240)     # #E2E8F0

SUN_FILL = (251, 191, 36)       # #FBBF24
SUN_STROKE = (245, 158, 11)     # #F59E0B
CLOUD_OUTLINE = (71, 85, 105)   # #475569
CLOUD_BACK = (203, 213, 225)    # #CBD5E1
RAIN_BLUE = (37, 99, 235)       # #2563EB
SNOW_BLUE = (14, 165, 233)      # #0EA5E9
BOLT_GOLD = (234, 179, 8)       # #EAB308
FOG_SLATE = (100, 116, 139)     # #64748B

TREND_UP = (4, 120, 87)         # #047857
TREND_DOWN = (180, 83, 9)       # #B45309
TREND_FLAT = (51, 65, 85)       # #334155

PILL_OK_BG = (220, 252, 231)    # #DCFCE7
PILL_OK_BORDER = (134, 239, 172)  # #86EFAC
PILL_OK_TEXT = (22, 101, 52)    # #166534

HAZARD_STYLES = {
    "POLEDICA": ((220, 38, 38), (255, 255, 255)),   # Red
    "MEGLA": ((217, 119, 6), (255, 255, 255)),      # Amber
    "VETROVNO": ((124, 58, 237), (255, 255, 255)),  # Violet
}

WHITE = (255, 255, 255)
MOON_LIT = (254, 240, 138)     # #FEF08A
MOON_DARK = (30, 41, 59)       # #1E293B


def temp_color(t: float) -> tuple[int, int, int]:
    """Color temperature by thermal band."""
    if t <= 0:
        return ACCENT_BLUE_DARK
    if t <= 14:
        return INK_DARK
    if t <= 24:
        return (217, 119, 6)
    return (220, 38, 38)


def load_color_fonts() -> dict[str, ImageFont.FreeTypeFont]:
    """Load 2x scaled TrueType fonts."""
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
        "b168": (bold_path, 168),
        "b144": (bold_path, 144),
        "b64": (bold_path, 64),
        "b56": (bold_path, 56),
        "b52": (bold_path, 52),
        "b48": (bold_path, 48),
        "b44": (bold_path, 44),
        "b38": (bold_path, 38),
        "b36": (bold_path, 36),
        "b34": (bold_path, 34),
        "b32": (bold_path, 32),
        "b30": (bold_path, 30),
        "b28": (bold_path, 28),
        "b26": (bold_path, 26),
        "b24": (bold_path, 24),
        "r32": (reg_path, 32),
        "r30": (reg_path, 30),
        "r28": (reg_path, 28),
        "r26": (reg_path, 26),
        "r24": (reg_path, 24),
    }
    return {k: ImageFont.truetype(str(p), sz) for k, (p, sz) in specs.items()}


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
    fill: tuple[int, int, int],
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
    fill: tuple[int, int, int],
    text_fill: tuple[int, int, int],
    outline: tuple[int, int, int] | None = None,
    pad_x: int = 18,
    h: int = 44,
    radius: int = 20,
) -> float:
    """Draw rounded pill badge with vertically centered text and return width."""
    w = draw.textlength(text, font=font) + pad_x * 2
    draw.rounded_rectangle((x, y, x + w, y + h), radius=radius, fill=fill, outline=outline, width=2 if outline else 0)
    bbox = draw.textbbox((0, 0), text, font=font)
    text_h = bbox[3] - bbox[1]
    ty = y + (h - text_h) / 2 - bbox[1]
    draw.text((x + pad_x, ty), text, font=font, fill=text_fill)
    return w


def draw_sun_color(
    draw: ImageDraw.ImageDraw, cx: float, cy: float, r: float, stroke: int
) -> None:
    """Draw golden sun icon."""
    draw.ellipse((cx - r, cy - r, cx + r, cy + r), fill=SUN_FILL, outline=SUN_STROKE, width=stroke)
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
            fill=SUN_STROKE,
            width=stroke,
        )


def draw_cloud_color(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    s: float,
    stroke: int,
    fill: tuple[int, int, int] = WHITE,
    outline: tuple[int, int, int] = CLOUD_OUTLINE,
) -> None:
    """Draw shaded cloud icon."""
    puffs = [
        (cx - 24 * s, cy - 6 * s, cx - 2 * s, cy + 16 * s),
        (cx - 14 * s, cy - 20 * s, cx + 14 * s, cy + 8 * s),
        (cx + 2 * s, cy - 12 * s, cx + 26 * s, cy + 14 * s),
    ]
    for box in puffs:
        draw.ellipse(box, fill=fill)
    draw.rectangle((cx - 15 * s, cy - 1 * s, cx + 16 * s, cy + 16 * s), fill=fill)
    draw.arc((cx - 24 * s, cy - 6 * s, cx - 2 * s, cy + 16 * s), 90, 270, fill=outline, width=stroke)
    draw.arc((cx - 14 * s, cy - 20 * s, cx + 14 * s, cy + 8 * s), 185, 355, fill=outline, width=stroke)
    draw.arc((cx + 2 * s, cy - 12 * s, cx + 26 * s, cy + 14 * s), 275, 90, fill=outline, width=stroke)
    draw.line((cx - 13 * s, cy + 16 * s, cx + 14 * s, cy + 16 * s), fill=outline, width=stroke)


def draw_snowflake_color(
    draw: ImageDraw.ImageDraw,
    cx: float,
    cy: float,
    r: float,
    color: tuple[int, int, int] = SNOW_BLUE,
    stroke: int = 4,
) -> None:
    """Draw 6-branch snowflake."""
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
                width=max(2, stroke - 2),
            )


def draw_weather_icon_color(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    size: float,
    code: int | None,
    snow_codes: set[int],
    fog_codes: set[int],
) -> None:
    """Draw colorful vector weather icon inside box (x, y, x+size, y+size)."""
    c = 0 if code is None else int(code)
    cx, cy = x + size / 2, y + size / 2
    s = size / 64.0
    stroke = max(3, round(2.5 * s))

    if c == 0:
        draw_sun_color(draw, cx, cy, 13 * s, stroke)
    elif c in (1, 2):
        draw_sun_color(draw, cx - 10 * s, cy - 10 * s, 9.5 * s, stroke)
        draw_cloud_color(draw, cx + 4 * s, cy + 6 * s, s * 0.92, stroke)
    elif c == 3:
        draw_cloud_color(draw, cx - 5 * s, cy - 6 * s, s * 0.8, max(2, stroke - 1), fill=CLOUD_BACK, outline=INK_LIGHT)
        draw_cloud_color(draw, cx + 3 * s, cy + 4 * s, s * 1.0, stroke, fill=WHITE, outline=CLOUD_OUTLINE)
    elif c in fog_codes:
        draw_cloud_color(draw, cx, cy - 9 * s, s * 0.85, stroke)
        for row in range(3):
            yy = cy + (10 + row * 7) * s
            draw.line((cx - 20 * s, yy, cx + 20 * s, yy), fill=FOG_SLATE, width=stroke)
    elif c in (51, 53, 55, 56, 57, 61, 63, 65, 66, 67, 80, 81, 82):
        draw_cloud_color(draw, cx, cy - 9 * s, s * 0.95, stroke)
        drops = [-12, 0, 12] if c in (53, 55, 63, 65, 81, 82) else [-7, 7]
        for dx in drops:
            x0 = cx + dx * s
            draw.line((x0, cy + 10 * s, x0 - 4 * s, cy + 21 * s), fill=RAIN_BLUE, width=stroke)
    elif c in snow_codes:
        draw_cloud_color(draw, cx, cy - 10 * s, s * 0.92, stroke)
        for dx in (-10, 10):
            draw_snowflake_color(draw, cx + dx * s, cy + 17 * s, 5.5 * s, color=SNOW_BLUE, stroke=max(2, stroke - 1))
    elif c >= 95:
        draw_cloud_color(draw, cx, cy - 10 * s, s * 0.95, stroke)
        bolt = [
            (cx + 2 * s, cy + 6 * s),
            (cx - 6 * s, cy + 17 * s),
            (cx + 1 * s, cy + 17 * s),
            (cx - 4 * s, cy + 28 * s),
        ]
        draw.line(bolt, fill=BOLT_GOLD, width=stroke + 2)
    else:
        draw_cloud_color(draw, cx, cy, s, stroke)


def draw_sun_horizon_color(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    w: float,
    h: float,
    rising: bool = True,
) -> None:
    """Draw golden sunrise/sunset horizon icon inside box (x, y, x+w, y+h)."""
    stroke = max(2, round(w / 10))
    cx = x + w / 2
    hy = y + h * 0.88
    r = w * 0.27

    ay = y + h * 0.08
    ah = h * 0.20
    aw = w * 0.16
    chev_col = SUN_STROKE if rising else TREND_DOWN
    if rising:
        chev = [(cx - aw, ay + ah), (cx, ay), (cx + aw, ay + ah)]
    else:
        chev = [(cx - aw, ay), (cx, ay + ah), (cx + aw, ay)]
    draw.line(chev, fill=chev_col, width=stroke)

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
            fill=SUN_STROKE,
            width=max(2, stroke - 1),
        )

    draw.pieslice((cx - r, hy - r, cx + r, hy + r), 180, 360, fill=SUN_FILL, outline=SUN_STROKE, width=stroke)
    draw.line((x + 2, hy, x + w - 2, hy), fill=SUN_STROKE, width=stroke)


def draw_pressure_sparkline_color(
    draw: ImageDraw.ImageDraw,
    x: float,
    y: float,
    w: float,
    h: float,
    series: list[float],
) -> None:
    """Draw shaded blue 6-hour pressure sparkline."""
    draw.rounded_rectangle((x, y, x + w, y + h), radius=10, fill=(248, 250, 252), outline=CARD_BORDER, width=2)
    mid_y = y + h / 2
    for gx in range(int(x + 8), int(x + w - 8), 12):
        draw.line((gx, mid_y, min(gx + 5, x + w - 8), mid_y), fill=CARD_BORDER, width=2)

    if len(series) < 2:
        draw.line((x + 12, mid_y, x + w - 12, mid_y), fill=ACCENT_BLUE, width=4)
        return

    p_min, p_max = min(series), max(series)
    span = max(3.0, p_max - p_min)
    mid_v = (p_min + p_max) / 2.0
    v_low = mid_v - span / 2.0

    pad_x, pad_y = 12.0, 12.0
    usable_w = w - 2 * pad_x
    usable_h = h - 2 * pad_y
    pts: list[tuple[float, float]] = []
    for i, val in enumerate(series):
        px = x + pad_x + (i / (len(series) - 1)) * usable_w
        norm = (val - v_low) / span
        py = y + h - pad_y - norm * usable_h
        pts.append((px, py))

    # Shaded area under curve
    bottom_y = y + h - 4
    poly = [(pts[0][0], bottom_y)] + pts + [(pts[-1][0], bottom_y)]
    draw.polygon(poly, fill=ACCENT_BLUE_SOFT)
    # Re-draw midline subtly over fill
    for gx in range(int(x + 8), int(x + w - 8), 12):
        draw.line((gx, mid_y, min(gx + 5, x + w - 8), mid_y), fill=(191, 219, 254), width=2)
    draw.rounded_rectangle((x, y, x + w, y + h), radius=10, outline=CARD_BORDER, width=2)

    draw.line(pts, fill=ACCENT_BLUE, width=4)
    lx, ly = pts[-1]
    draw.ellipse((lx - 6, ly - 6, lx + 6, ly + 6), fill=ACCENT_BLUE_DARK, outline=WHITE, width=2)


def render_color_dashboard(
    gameljne: dict[str, Any],
    resorts: list[dict[str, Any]],
    out_path: Path,
) -> None:
    """Render 1200x1600 color weather dashboard."""
    import generate_weather as gw

    fonts = load_color_fonts()
    img = Image.new("RGB", (WIDTH, HEIGHT), BG_CANVAS)
    draw = ImageDraw.Draw(img)

    curr = gameljne["current"]
    daily = gameljne["daily"]
    today_idx = gw.find_today_index(gameljne)
    hazards = gw.detect_hazards(gameljne, today_idx)
    snow_info = gw.find_next_snow(gameljne, today_idx)
    cur_p, delta_p, p_series, p_trend = gw.extract_pressure_6h(gameljne)
    sun_info = gw.extract_sun_info(gameljne, today_idx)
    moon_info = gw.compute_moon_phase(gameljne)
    hdr_t, ftr_t = gw.fmt_datetime_sl(curr["time"])

    # --- 1. TOP LOCAL WEATHER HERO CARD (y: 16..416) ---
    draw.rounded_rectangle((24, 16, WIDTH - 24, 416), radius=18, fill=CARD_BG, outline=CARD_BORDER, width=2)

    draw.text((48, 30), "ZGORNJE GAMELJNE", font=fonts["b44"], fill=INK_NAVY)
    draw.text(
        (WIDTH - 48 - draw.textlength(hdr_t, font=fonts["r32"]), 36),
        hdr_t,
        font=fonts["r32"],
        fill=INK_MUTED,
    )
    draw.line((48, 86, WIDTH - 48, 86), fill=ACCENT_BLUE, width=4)

    draw_weather_icon_color(
        draw, 44, 102, 180, curr.get("weather_code"), gw.SNOW_CODES, gw.FOG_CODES
    )
    t_now = round(float(curr["temperature_2m"]))
    temp_str = f"{t_now}°"
    temp_font = fonts["b168"] if len(temp_str) <= 3 else fonts["b144"]
    temp_y = 96 if len(temp_str) <= 3 else 110
    draw.text((230, temp_y), temp_str, font=temp_font, fill=temp_color(t_now))

    ix = 528
    mw = WIDTH - 48 - ix
    draw.text(
        (ix, 98),
        fit_text(draw, gw.wmo_label(curr.get("weather_code")), fonts["b56"], mw),
        font=fonts["b56"],
        fill=INK_DARK,
    )
    feels = round(float(curr.get("apparent_temperature", t_now)))
    wind = round(float(curr.get("wind_speed_10m", 0)))
    gust = round(float(curr.get("wind_gusts_10m", wind)))
    tmin0 = round(float(daily["temperature_2m_min"][today_idx]))
    tmax0 = round(float(daily["temperature_2m_max"][today_idx]))

    draw.text(
        (ix, 174),
        fit_text(draw, f"Občutek: {feels}°C · Danes: {tmin0}° / {tmax0}°", fonts["b34"], mw),
        font=fonts["b34"],
        fill=INK_DARK,
    )
    draw.text(
        (ix, 224),
        fit_text(draw, f"Veter: {wind} km/h · Sunki: {gust} km/h", fonts["b34"], mw),
        font=fonts["b34"],
        fill=INK_DARK,
    )

    # Bottom-right pressure + shaded sparkline (y: 298..398)
    draw.text((ix, 302), f"Tlak: {round(cur_p)} hPa", font=fonts["b38"], fill=INK_DARK)
    sign = "+" if delta_p >= 0.05 else ""
    delta_str = f"{sign}{delta_p:.1f}".replace(".", ",")
    trend_col = TREND_UP if p_trend == "raste" else (TREND_DOWN if p_trend == "pada" else TREND_FLAT)
    draw.text(
        (ix, 354),
        fit_text(draw, f"6h: {delta_str} hPa ({p_trend})", fonts["b30"], 390),
        font=fonts["b30"],
        fill=trend_col,
    )
    draw_pressure_sparkline_color(draw, 932, 298, 220, 100, p_series)

    # Bottom-left hazard pills (x: 48..516, y: 336..396)
    px = 48.0
    today_tags = hazards[0]
    if today_tags:
        for tag in today_tags:
            bg_c, fg_c = HAZARD_STYLES.get(tag, (INK_DARK, WHITE))
            pw = draw_pill(
                draw, px, 336, tag, fonts["b30"], fill=bg_c, text_fill=fg_c, pad_x=20, h=60, radius=14
            )
            px += pw + 14
    else:
        draw_pill(
            draw,
            px,
            336,
            "Brez opozoril danes",
            fonts["b30"],
            fill=PILL_OK_BG,
            text_fill=PILL_OK_TEXT,
            outline=PILL_OK_BORDER,
            pad_x=22,
            h=60,
            radius=14,
        )

    # --- 1b. SUN & MOON CARD (y: 428..504) ---
    ay, ah_bar = 428, 76
    ay_mid = ay + ah_bar / 2
    draw.rounded_rectangle((24, ay, WIDTH - 24, ay + ah_bar), radius=14, fill=CARD_BG, outline=CARD_BORDER, width=2)

    def _vcenter_y(txt: str, font: ImageFont.FreeTypeFont, cy_pos: float) -> float:
        bbox = draw.textbbox((0, 0), txt, font=font)
        return cy_pos - (bbox[3] - bbox[1]) / 2 - bbox[1]

    sx = 44.0
    draw_sun_horizon_color(draw, sx, ay_mid - 16, 40, 32, rising=True)
    sx += 48
    draw.text((sx, _vcenter_y(sun_info["sunrise"], fonts["b28"], ay_mid)), sun_info["sunrise"], font=fonts["b28"], fill=INK_DARK)
    sx += draw.textlength(sun_info["sunrise"], font=fonts["b28"]) + 20

    draw_sun_horizon_color(draw, sx, ay_mid - 16, 40, 32, rising=False)
    sx += 48
    draw.text((sx, _vcenter_y(sun_info["sunset"], fonts["b28"], ay_mid)), sun_info["sunset"], font=fonts["b28"], fill=INK_DARK)
    sx += draw.textlength(sun_info["sunset"], font=fonts["b28"])

    day_lbl = f" · Dan {sun_info['duration']} "
    delta_lbl = f"({sun_info['delta_str']})"
    max_left_x = 728.0
    if sx + draw.textlength(day_lbl, font=fonts["r26"]) + draw.textlength(delta_lbl, font=fonts["b26"]) > max_left_x:
        day_lbl = f" · {sun_info['duration']} "
    draw.text((sx, _vcenter_y(day_lbl, fonts["r26"], ay_mid)), day_lbl, font=fonts["r26"], fill=INK_MUTED)
    sx += draw.textlength(day_lbl, font=fonts["r26"])
    delta_col = TREND_UP if sun_info["delta_sec"] > 0 else (TREND_DOWN if sun_info["delta_sec"] < 0 else TREND_FLAT)
    draw.text(
        (sx, _vcenter_y(delta_lbl, fonts["b26"], ay_mid)),
        fit_text(draw, delta_lbl, fonts["b26"], max(40.0, max_left_x - sx)),
        font=fonts["b26"],
        fill=delta_col,
    )

    draw.line((740, ay + 12, 740, ay + ah_bar - 12), fill=CARD_BORDER, width=2)
    gw.draw_moon_icon(img, 784, ay_mid, 23, moon_info["phase"], lit_fill=MOON_LIT, dark_fill=MOON_DARK, outline=CLOUD_OUTLINE)
    moon_txt = fit_text(draw, moon_info["short_label"], fonts["b26"], 336)
    draw.text((820, _vcenter_y(moon_txt, fonts["b26"], ay_mid)), moon_txt, font=fonts["b26"], fill=INK_NAVY)

    # --- 2. NEXT 3 DAYS CARDS (y: 518..854) ---
    cy, ch, cw, gap = 518, 336, 372, 18
    for offset in range(3):
        idx = today_idx + 1 + offset
        cx = 24 + offset * (cw + gap)
        draw.rounded_rectangle((cx, cy, cx + cw, cy + ch), radius=16, fill=CARD_BG, outline=CARD_BORDER, width=2)
        draw.rounded_rectangle((cx + 2, cy + 2, cx + cw - 2, cy + 56), radius=14, fill=CARD_HEADER_BG)
        draw.rectangle((cx + 2, cy + 40, cx + cw - 2, cy + 56), fill=CARD_HEADER_BG)
        draw.line((cx + 2, cy + 56, cx + cw - 2, cy + 56), fill=CARD_BORDER, width=2)

        draw_centered(draw, cx + cw / 2, cy + 12, gw.fmt_date_sl(daily["time"][idx]), fonts["b32"], INK_NAVY)
        draw_weather_icon_color(
            draw, cx + (cw - 104) / 2, cy + 60, 104, daily["weather_code"][idx], gw.SNOW_CODES, gw.FOG_CODES
        )

        tmax = round(float(daily["temperature_2m_max"][idx]))
        tmin = round(float(daily["temperature_2m_min"][idx]))
        t1 = f"{tmin}°"
        sep = " / "
        t2 = f"{tmax}°"
        total_w = (
            draw.textlength(t1, font=fonts["b48"])
            + draw.textlength(sep, font=fonts["b48"])
            + draw.textlength(t2, font=fonts["b48"])
        )
        tx = cx + (cw - total_w) / 2
        draw.text((tx, cy + 166), t1, font=fonts["b48"], fill=temp_color(tmin))
        tx += draw.textlength(t1, font=fonts["b48"])
        draw.text((tx, cy + 166), sep, font=fonts["b48"], fill=INK_LIGHT)
        tx += draw.textlength(sep, font=fonts["b48"])
        draw.text((tx, cy + 166), t2, font=fonts["b48"], fill=temp_color(tmax))

        draw_centered(
            draw,
            cx + cw / 2,
            cy + 224,
            fit_text(draw, gw.wmo_label(daily["weather_code"][idx]), fonts["r30"], cw - 24),
            fonts["r30"],
            INK_MUTED,
        )

        d_tags = hazards[offset + 1]
        if d_tags:
            tags_show = d_tags[:2]
            tag_font = fonts["b24"] if len(tags_show) == 1 else fonts["b22"] if "b22" in fonts else fonts["b24"]
            pad_x = 16 if len(tags_show) == 1 else 12
            gap_t = 10
            widths = [draw.textlength(t, font=tag_font) + pad_x * 2 for t in tags_show]
            tot = sum(widths) + gap_t * (len(tags_show) - 1)
            px = cx + (cw - tot) / 2
            for t in tags_show:
                bg_c, fg_c = HAZARD_STYLES.get(t, (INK_DARK, WHITE))
                pw = draw_pill(draw, px, cy + 274, t, tag_font, fill=bg_c, text_fill=fg_c, pad_x=pad_x, h=46, radius=12)
                px += pw + gap_t
        else:
            draw_centered(draw, cx + cw / 2, cy + 282, gw.day_precip_label(daily, idx), fonts["r28"], ACCENT_BLUE)

    # --- 3. SNOW FORECAST BANNER (y: 868..992) ---
    sy, sh = 868, 124
    if snow_info["has_snow"]:
        banner_bg, banner_border, flake_c, head_c, det_c = GLACIER_DARK, GLACIER_DEEP, WHITE, WHITE, GLACIER_BG
    else:
        banner_bg, banner_border, flake_c, head_c, det_c = GLACIER_BG, GLACIER, GLACIER, GLACIER_DEEP, INK_NAVY

    draw.rounded_rectangle((24, sy, WIDTH - 24, sy + sh), radius=16, fill=banner_bg, outline=banner_border, width=4)
    draw_snowflake_color(draw, 88, sy + sh / 2, 38, color=flake_c, stroke=6)
    draw.text(
        (152, sy + 12),
        fit_text(draw, snow_info["headline"], fonts["b48"], WIDTH - 182),
        font=fonts["b48"],
        fill=head_c,
    )
    draw.text(
        (152, sy + 70),
        fit_text(draw, snow_info["detail"], fonts["b34"], WIDTH - 182),
        font=fonts["b34"],
        fill=det_c,
    )

    # --- 4. SKI SLOPES 3 + 2 CARDS (y: 1010..1526) ---
    max_d = max([60] + [r["depth_cm"] for r in resorts])

    def draw_resort_card_color(x: float, y: float, w: float, h: float, r: dict[str, Any], is_wide: bool) -> None:
        draw.rounded_rectangle((x, y, x + w, y + h), radius=16, fill=CARD_BG, outline=CARD_BORDER, width=2)
        # Subtle glacier accent strip inside top edge
        draw.rounded_rectangle((x + 2, y + 2, x + w - 2, y + 10), radius=6, fill=GLACIER)

        draw.text((x + 20, y + 18), r["name"], font=fonts["b36"], fill=INK_NAVY)
        elev_txt = f"{r['elev']} m"
        draw.text(
            (x + w - 20 - draw.textlength(elev_txt, font=fonts["r26"]), y + 24),
            elev_txt,
            font=fonts["r26"],
            fill=INK_MUTED,
        )

        depth_font = fonts["b56"] if is_wide else fonts["b52"]
        draw.text((x + 20, y + 70), f"{r['depth_cm']} cm", font=depth_font, fill=INK_DARK)

        icon_sz = 76
        icon_x = x + w - 16 - icon_sz
        icon_y = y + 64
        draw_weather_icon_color(
            draw, icon_x, icon_y, icon_sz, r["weather_code"], gw.SNOW_CODES, gw.FOG_CODES
        )

        t_txt = f"{r['temp']}°"
        t_w = draw.textlength(t_txt, font=fonts["b34"])
        draw.text((icon_x - t_w - 10, y + 82), t_txt, font=fonts["b34"], fill=temp_color(r["temp"]))

        # Rounded glacier-blue snow-depth bar
        bx0, bx1 = x + 20, x + w - 20
        by = y + 158
        draw.rounded_rectangle((bx0, by, bx1, by + 20), radius=10, fill=BAR_TRACK)
        bw_fill = max(20, round((r["depth_cm"] / max_d) * (bx1 - bx0)))
        bar_col = GLACIER_DARK if r["depth_cm"] >= 50 else GLACIER
        draw.rounded_rectangle((bx0, by, bx0 + bw_fill, by + 20), radius=10, fill=bar_col)

        snow_font = (
            (fonts["b28"] if is_wide else fonts["b26"])
            if r["has_next_snow"]
            else (fonts["r28"] if is_wide else fonts["r26"])
        )
        snow_fill = GLACIER_DARK if r["has_next_snow"] else INK_LIGHT
        draw.text(
            (x + 20, y + 192),
            fit_text(draw, r["next_snow_label"], snow_font, w - 40),
            font=snow_font,
            fill=snow_fill,
        )

    r1_y, r_h = 1010, 250
    w3, g3 = 372, 18
    for i in range(3):
        draw_resort_card_color(24 + i * (w3 + g3), r1_y, w3, r_h, resorts[i], is_wide=False)

    r2_y = r1_y + r_h + 16
    w2, g2 = 566, 20
    for i in range(2):
        draw_resort_card_color(24 + i * (w2 + g2), r2_y, w2, r_h, resorts[3 + i], is_wide=True)

    # --- 5. FOOTER (y: 1550..1596) ---
    updated_hm, next_hm = gw.compute_refresh_times(gameljne)
    draw.line((24, 1550, WIDTH - 24, 1550), fill=CARD_BORDER, width=2)
    model_label = gameljne.get("_model_label", "ICON-D2 / ICON-EU")
    draw.text((24, 1560), f"Open-Meteo · {model_label}", font=fonts["r24"], fill=INK_MUTED)
    rf = f"Osveženo: {updated_hm} · Naslednje: {next_hm}"
    draw.text(
        (WIDTH - 24 - draw.textlength(rf, font=fonts["r24"]), 1560),
        rf,
        font=fonts["r24"],
        fill=INK_MUTED,
    )

    out_path.parent.mkdir(parents=True, exist_ok=True)
    img.convert("RGB").save(out_path, format="PNG", optimize=True)
