#!/usr/bin/env python3
"""Generate compact award cards, OGP-style post/talk cards, and tech logos.

Harmonized with the 4-color Grok Bot palette (blue, teal, green, purple) in both
dark and light modes. Cards are intentionally compact vertically so more content
fits at a glance on the GitHub profile README.
"""

from __future__ import annotations

import html
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from email.utils import parsedate_to_datetime
from io import BytesIO
from pathlib import Path

import cairosvg
from PIL import Image, ImageChops, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
PACK = Path("/cursor/stores/self/internal/award-assets")
AWARDS = ROOT / "public" / "images" / "awards"
POSTS = ROOT / "public" / "images" / "posts"
TALKS = ROOT / "public" / "images" / "talks"
TECH = ROOT / "public" / "images" / "tech"
README = ROOT / "README.md"
SPEAKERDECK_FEED = "https://speakerdeck.com/aoto.rss"
TALKS_TAG = "TALKS-LIST"
TALKS_COUNT = 3
AOTOLOG_WORKS_PAGE = "https://www.aotolog.com/works/"
AOTOLOG_WORKS_TAG = "AOTOLOG-WORKS-LIST"
AOTOLOG_WORKS_COUNT = 3
AOTOLOG_TOP_IMAGE = "https://www.aotolog.com/images/ogp/home.png"

FONT = "'Segoe UI', Verdana, DejaVu Sans, sans-serif"
BOLD_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
REG_FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
CJK_BOLD = "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"
CJK_REGULAR = "/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc"
_CJK_FALLBACKS = (
    "/usr/share/fonts/truetype/wqy/wqy-microhei.ttc",
    "/usr/share/fonts/truetype/droid/DroidSansFallbackFull.ttf",
)
CJK_FONT = CJK_BOLD if Path(CJK_BOLD).exists() else next(
    path for path in (*_CJK_FALLBACKS, BOLD_FONT) if Path(path).exists()
)
CJK_REG_FONT = CJK_REGULAR if Path(CJK_REGULAR).exists() else next(
    path for path in (*_CJK_FALLBACKS, REG_FONT) if Path(path).exists()
)
CJK_INDEX = 0
CJK_REG_INDEX = 0

# 2x PNG. README displays all 6 awards in one compact row at width="134".
PLAQUE_W, PLAQUE_H = 276, 224
PLAQUE_DISPLAY_W = 134
# Compact link cards: 268 x 74 CSS px (rendered at 2x = 536 x 148).
CARD_W, CARD_H = 268, 74
# Four of these (top page image + subpages) span the same row width as three link cards.
SITE_CARD_W, SITE_CARD_H = 200, 105
LOGO_MAX_W = 186
LOGO_MAX_H_WIDE = 62
LOGO_MAX_H_SQUARE = 68
LOGO_TOP = 26
PTE_LOGO_BOTTOM = 156
PTE_LOGO_MAX_W = 216
NAME_Y_ONE = 136
NAME_Y_TWO = (122, 148)
YEAR_Y = 184
NAME_SIZE = 20
YEAR_SIZE = 19
FRAME_BOX = (4, 4, PLAQUE_W - 5, PLAQUE_H - 5)
FRAME_RX = 16
FRAME_STROKE = 3
CB_YEARS = "2024\uFF5E現在"
AWS_LOCKUP = TECH / "aws-lockup.svg"
GCP_2026 = TECH / "google-cloud-2026.png"


@dataclass(frozen=True)
class Accent:
    accent_hex: str
    accent_rgb: tuple[int, int, int]
    ink_hex: str
    ink_rgb: tuple[int, int, int]
    bg_hex: str
    bg_rgba: tuple[int, int, int, int]
    border_hex: str
    border_rgba: tuple[int, int, int, int]


@dataclass(frozen=True)
class Theme:
    suffix: str
    fill: tuple[int, int, int, int]
    fill_hex: str
    border: tuple[int, int, int, int]
    border_hex: str
    name_text: tuple[int, int, int, int]
    site_text: tuple[int, int, int, int]
    title_text: tuple[int, int, int, int]
    muted_hex: str
    title_hex: str
    aws_wordmark: str
    cb_logo_rgb: tuple[int, int, int]
    blue: Accent
    teal: Accent
    green: Accent
    purple: Accent


DARK = Theme(
    suffix="",
    fill=(13, 20, 36, 255),
    fill_hex="#0D1424",
    border=(30, 43, 69, 255),
    border_hex="#1E2B45",
    name_text=(230, 237, 247, 255),
    site_text=(139, 148, 158, 255),
    title_text=(230, 237, 243, 255),
    muted_hex="#8B949E",
    title_hex="#E6EDF3",
    aws_wordmark="#FFFFFF",
    cb_logo_rgb=(230, 237, 243),
    blue=Accent(
        "#2A92FE", (42, 146, 254), "#80BEFE", (128, 190, 254),
        "#0D1A30", (13, 26, 48, 255), "#1E4B85", (30, 75, 133, 255),
    ),
    teal=Accent(
        "#1CC3B0", (28, 195, 176), "#78DBD0", (120, 219, 208),
        "#0B2026", (11, 32, 38, 255), "#165C56", (22, 92, 86, 255),
    ),
    green=Accent(
        "#00C972", (0, 201, 114), "#78E2B4", (120, 226, 180),
        "#0B211A", (11, 33, 26, 255), "#155C3E", (21, 92, 62, 255),
    ),
    purple=Accent(
        "#A97EFE", (169, 126, 254), "#C5A7FE", (197, 167, 254),
        "#17132E", (23, 19, 46, 255), "#4A3487", (74, 52, 135, 255),
    ),
)
LIGHT = Theme(
    suffix="-light",
    fill=(246, 248, 250, 255),
    fill_hex="#F6F8FA",
    border=(208, 215, 222, 255),
    border_hex="#D0D7DE",
    name_text=(15, 23, 42, 255),
    site_text=(87, 96, 106, 255),
    title_text=(15, 23, 42, 255),
    muted_hex="#57606A",
    title_hex="#0F172A",
    aws_wordmark="#252F3E",
    cb_logo_rgb=(15, 23, 42),
    blue=Accent(
        "#1084FE", (16, 132, 254), "#0B62C2", (11, 98, 194),
        "#EFF6FF", (239, 246, 255, 255), "#9AC5FA", (154, 197, 250, 255),
    ),
    teal=Accent(
        "#009886", (0, 152, 134), "#00796B", (0, 121, 107),
        "#EEFAF8", (238, 250, 248, 255), "#8ADBD0", (138, 219, 208, 255),
    ),
    green=Accent(
        "#009B58", (0, 155, 88), "#007A45", (0, 122, 69),
        "#EEFAF3", (238, 250, 243, 255), "#8ADBAE", (138, 219, 174, 255),
    ),
    purple=Accent(
        "#9159FE", (145, 89, 254), "#6B38D4", (107, 56, 212),
        "#F5F1FF", (245, 241, 255, 255), "#C3ABFD", (195, 171, 253, 255),
    ),
)


def themed(path: Path, theme: Theme) -> Path:
    if not theme.suffix:
        return path
    return path.with_name(f"{path.stem}{theme.suffix}{path.suffix}")


def accent_of(theme: Theme, key: str) -> Accent:
    return getattr(theme, key)


def trim_alpha(image: Image.Image) -> Image.Image:
    image = image.convert("RGBA")
    bbox = image.getchannel("A").getbbox()
    return image.crop(bbox) if bbox else image


def fit_contain(image: Image.Image, max_w: int, max_h: int) -> Image.Image:
    image = trim_alpha(image)
    image.thumbnail((max_w, max_h), Image.Resampling.LANCZOS)
    return image


def paste_centered(base: Image.Image, overlay: Image.Image, cx: int, y: int) -> None:
    x = int(cx - overlay.width / 2)
    base.alpha_composite(overlay, (x, y))


def raster_aws(wordmark: str, smile: str = "#FF9900", width: int = 640) -> Image.Image:
    svg = AWS_LOCKUP.read_text().replace("#252F3E", wordmark).replace("#FF9900", smile)
    png = cairosvg.svg2png(
        bytestring=svg.encode("utf-8"),
        output_width=width,
        background_color="transparent",
    )
    return Image.open(BytesIO(png)).convert("RGBA")


def square_icon(image: Image.Image, size: int = 96) -> Image.Image:
    fitted = fit_contain(image, size, size)
    canvas = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    canvas.alpha_composite(
        fitted, ((size - fitted.width) // 2, (size - fitted.height) // 2)
    )
    return canvas


def cb_logo_mono(path: Path, rgb: tuple[int, int, int]) -> Image.Image:
    image = Image.open(path).convert("RGBA")
    width, height = image.size
    image = image.crop((0, int(height * 0.52), int(width * 0.92), height))
    pixels = image.load()
    width, height = image.size
    for y in range(height):
        for x in range(width):
            red, green, blue, alpha = pixels[x, y]
            luma = 0.2126 * red + 0.7152 * green + 0.0722 * blue
            if alpha < 24 or luma < 70:
                pixels[x, y] = (0, 0, 0, 0)
                continue
            pixels[x, y] = (*rgb, 255)
    return trim_alpha(image)


def pte_source(theme: Theme) -> Path:
    name = "pte-20251104-rgb-1.png" if theme.suffix else "pte-20251104-rgb-nega-1.png"
    for folder in (AWARDS, PACK):
        path = folder / name
        if path.exists():
            return path
    return AWARDS / "pte-20251104-rgb-nega-1.png"


def pte_art(theme: Theme) -> Image.Image:
    return Image.open(pte_source(theme)).convert("RGBA")


def rounded_rect(
    draw: ImageDraw.ImageDraw,
    box: tuple[int, int, int, int],
    radius: int,
    fill=None,
    outline=None,
    width: int = 1,
) -> None:
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def draw_frame_shell(draw: ImageDraw.ImageDraw, theme: Theme, accent: Accent) -> None:
    rounded_rect(
        draw,
        FRAME_BOX,
        FRAME_RX,
        fill=accent.bg_rgba,
        outline=accent.border_rgba,
        width=FRAME_STROKE,
    )


def draw_centered_text(
    draw: ImageDraw.ImageDraw,
    text: str,
    y: int,
    font: ImageFont.FreeTypeFont,
    fill: tuple[int, int, int, int],
) -> int:
    bbox = font.getbbox(text)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    draw.text(
        ((PLAQUE_W - tw) / 2 - bbox[0], y - bbox[1]),
        text,
        fill=fill,
        font=font,
    )
    return th


def write_plaque_png(
    path: Path,
    logo: Image.Image,
    name_lines: list[str] | None,
    years: str,
    theme: Theme,
    accent: Accent,
    *,
    logo_max_h: int,
    logo_max_w: int = LOGO_MAX_W,
    logo_top: int = LOGO_TOP,
    logo_bottom: int | None = None,
) -> None:
    img = Image.new("RGBA", (PLAQUE_W, PLAQUE_H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    draw_frame_shell(draw, theme, accent)
    names = name_lines or []
    if logo_bottom is None:
        if not names:
            logo_bottom = PTE_LOGO_BOTTOM
        elif len(names) == 1:
            logo_bottom = NAME_Y_ONE - 20
        else:
            logo_bottom = NAME_Y_TWO[0] - 20
    max_h = min(logo_max_h, max(1, logo_bottom - logo_top))
    fitted = fit_contain(logo, logo_max_w, max_h)
    band_y = logo_top + (logo_bottom - logo_top - fitted.height) // 2
    paste_centered(img, fitted, PLAQUE_W // 2, band_y)
    name_font = ImageFont.truetype(CJK_FONT, NAME_SIZE, index=CJK_INDEX)
    year_font = ImageFont.truetype(CJK_FONT, YEAR_SIZE, index=CJK_INDEX)
    if len(names) == 1:
        draw_centered_text(draw, names[0], NAME_Y_ONE, name_font, theme.name_text)
    else:
        for line, y in zip(names, NAME_Y_TWO):
            draw_centered_text(draw, line, y, name_font, theme.name_text)
    draw_centered_text(draw, years, YEAR_Y, year_font, (*accent.ink_rgb, 255))
    img.save(path, "PNG", optimize=True)


def write_tech_logos() -> None:
    aws_light = square_icon(raster_aws("#252F3E"), 96)
    aws_dark = square_icon(raster_aws("#FFFFFF"), 96)
    aws_light.save(TECH / "aws.png", "PNG", optimize=True)
    aws_dark.save(TECH / "aws-dark.png", "PNG", optimize=True)
    gcp = square_icon(Image.open(GCP_2026), 96)
    gcp.save(TECH / "google-cloud.png", "PNG", optimize=True)
    dog = (TECH / "datadog.svg").read_text()
    if 'fill="#FFFFFF"' in dog:
        (TECH / "datadog-dark.svg").write_text(dog)
        (TECH / "datadog.svg").write_text(dog.replace('fill="#FFFFFF"', 'fill="#0b1026"'))
    elif 'fill="#0b1026"' in dog:
        (TECH / "datadog-dark.svg").write_text(dog.replace('fill="#0b1026"', 'fill="#FFFFFF"'))


def write_cb_card(theme: Theme) -> None:
    write_plaque_png(
        themed(AWARDS / "aws-community-builder.png", theme),
        cb_logo_mono(AWARDS / "aws-community-builders-badge.png", theme.cb_logo_rgb),
        ["Community Builder"],
        CB_YEARS,
        theme,
        theme.blue,
        logo_max_h=LOGO_MAX_H_WIDE,
    )


def write_aws_allcerts(theme: Theme) -> None:
    write_plaque_png(
        themed(AWARDS / "aws-allcerts.png", theme),
        raster_aws(theme.aws_wordmark),
        ["All Certifications", "Engineer"],
        "2022–2026",
        theme,
        theme.teal,
        logo_max_h=LOGO_MAX_H_WIDE,
    )


def write_jr_champion(theme: Theme) -> None:
    write_plaque_png(
        themed(AWARDS / "aws-jr-champion-2023.png", theme),
        raster_aws(theme.aws_wordmark),
        ["Japan AWS", "Jr. Champion"],
        "2023",
        theme,
        theme.blue,
        logo_max_h=LOGO_MAX_H_WIDE,
    )


def write_pte(theme: Theme) -> None:
    write_plaque_png(
        themed(AWARDS / "gcp-pte.png", theme),
        pte_art(theme),
        None,
        "2023–2026",
        theme,
        theme.green,
        logo_max_h=116,
        logo_max_w=PTE_LOGO_MAX_W,
        logo_top=LOGO_TOP,
        logo_bottom=PTE_LOGO_BOTTOM,
    )


def write_all_cert_holders(theme: Theme) -> None:
    write_plaque_png(
        themed(AWARDS / "gcp-all-cert-holders-2025.png", theme),
        Image.open(GCP_2026),
        ["All Certification", "Holders"],
        "2025",
        theme,
        theme.teal,
        logo_max_h=LOGO_MAX_H_SQUARE,
    )


def write_jaguer(theme: Theme) -> None:
    # Official Jagu'e'r Award mark from Kento's Drive slide『Jagu'e'r Award 2025』p.14
    write_plaque_png(
        themed(AWARDS / "jaguer.png", theme),
        Image.open(AWARDS / "jaguer-award-logo.png"),
        ["Jagu'e'r Award"],
        "2023–2025",
        theme,
        theme.purple,
        logo_max_h=LOGO_MAX_H_SQUARE,
    )


def icon_svg_doc(label: str, inner: str, size: int = 32) -> str:
    return (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{size}" height="{size}" '
        f'viewBox="0 0 {size} {size}" role="img">'
        f"<title>{html.escape(label)}</title>{inner}</svg>\n"
    )


def zenn_glyph(color: str) -> str:
    return (
        '<g transform="translate(4,4) scale(1.0)">'
        f'<path fill="{color}" d="M.264 23.771h4.984c.264 0 .498-.147.645-.352L19.614.874c.176-.293-.029-.645-.381-.645h-4.72c-.235 0-.44.117-.557.323L.03 23.361c-.088.176.029.41.234.41zM17.445 23.419l6.479-10.408c.205-.323-.029-.733-.41-.733h-4.691c-.176 0-.352.088-.44.235l-6.655 10.643c.176.264.029.616.352.616h4.779c.234-.001.468-.118.586-.353z"/>'
        "</g>"
    )


def qiita_glyph(color: str) -> str:
    return (
        '<g transform="translate(4,4) scale(1.0)">'
        f'<path fill="{color}" d="M12 0C5.3726 0 0 5.3726 0 12s5.3726 12 12 12c3.3984 0 6.4665-1.413 8.6498-3.6832-.383-.0574-.7746-.2062-1.1466-.4542-.7145-.4763-1.3486-.9263-1.6817-1.674-1.2945 1.3807-3.0532 1.835-5.1822 2.0503-4.311.4359-8.0456-1.4893-8.4979-6.2996-.1922-2.045.2628-3.989 1.1804-5.582l-.5342-2.1009c-.0862-.3652.2498-.7126.6057-.6262l1.8456.448c1.0974-.9012 2.4249-1.49 3.8892-1.638 1.2526-.1267 2.467.0834 3.571.5624l1.7348-1.0494c.3265-.1974.7399.0257.7711.4164l.1 2.4747v.0002c1.334 1.4084 2.2424 3.3319 2.4478 5.516.116 1.2339-.012 2.1776-.339 3.078-.1531.4215-.1992.7778.0776 1.1305.2674.3408.6915 1.0026 1.1644.8917.7107-.1666 1.4718-.1223 1.9422.1715C23.4925 15.9525 24 14.0358 24 12c0-6.6274-5.3726-12-12-12Z"/>'
        "</g>"
    )


def works_glyph(color: str) -> str:
    return (
        f'<g transform="translate(5,3)" fill="none" stroke="{color}" stroke-width="2.4" stroke-linecap="round">'
        '<rect x="2" y="1" width="18" height="24" rx="3"/>'
        '<path d="M6.5 8h9M6.5 13h9M6.5 18h5.5"/>'
        "</g>"
    )


def person_glyph(color: str) -> str:
    return (
        f'<g fill="none" stroke="{color}" stroke-width="2.4" stroke-linecap="round">'
        '<circle cx="16" cy="10" r="6"/>'
        '<path d="M5 28c0-6 4.9-9.5 11-9.5S27 22 27 28"/>'
        "</g>"
    )


def timeline_glyph(color: str) -> str:
    return (
        f'<g fill="none" stroke="{color}" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="16" cy="16" r="12"/>'
        '<path d="M16 9v7l5 3"/>'
        "</g>"
    )


def talk_glyph(color: str) -> str:
    return (
        f'<g transform="translate(2,3)" fill="none" stroke="{color}" stroke-width="2.1" stroke-linecap="round" stroke-linejoin="round">'
        '<rect x="3" y="4" width="22" height="15" rx="2.5"/>'
        '<path d="M9 23h10M14 19v4"/>'
        '<circle cx="14" cy="11.5" r="3"/>'
        "</g>"
    )


def speakerdeck_glyph(color: str) -> str:
    return (
        '<g transform="translate(4,4) scale(1.0)">'
        f'<path fill="{color}" d="M10.025 13.875H4.687a4.688 4.688 0 0 1 0-9.375h6.227a1.875 1.875 0 0 1 0 3.75H4.592a.937.937 0 1 0 0 1.875h5.337a4.687 4.687 0 1 1 0 9.375H1.875a1.875 1.875 0 0 1 0-3.75h8.15a.938.938 0 0 0 0-1.875zM13.97 19.5a5.635 5.635 0 0 0 2.396-3.75h3.026a.93.93 0 0 0 .921-.938V9.189a.93.93 0 0 0-.921-.938h-5.497c.438-.498.704-1.155.704-1.875s-.266-1.377-.704-1.875h6.418C22.35 4.5 24 6.179 24 8.25v7.5c0 2.071-1.65 3.75-3.687 3.75H13.97z"/>'
        "</g>"
    )


def write_post_icon(filename: str, label: str, glyph_fn, accent_key: str, theme: Theme) -> None:
    color = accent_of(theme, accent_key).accent_hex
    themed(POSTS / filename, theme).write_text(icon_svg_doc(label, glyph_fn(color), 32))


def write_talk_icon(theme: Theme) -> None:
    color = theme.purple.accent_hex
    themed(TALKS / "mic.svg", theme).write_text(icon_svg_doc("Speaker Deck", talk_glyph(color), 32))
    # The README Talks heading links this logo to the Speaker Deck profile.
    themed(TALKS / "icon-speakerdeck.svg", theme).write_text(
        icon_svg_doc("Speaker Deck", speakerdeck_glyph(color), 32)
    )


def write_generic_ogp(path: Path, site: str, glyph_fn, accent_key: str, theme: Theme) -> None:
    accent = accent_of(theme, accent_key)
    inner = (
        f'<rect x="0.75" y="0.75" width="{CARD_W - 1.5}" height="{CARD_H - 1.5}" rx="8" '
        f'fill="{accent.bg_hex}" stroke="{accent.border_hex}" stroke-width="1.25"/>'
        f'<g transform="translate(11,8) scale(0.5)">{glyph_fn(accent.accent_hex)}</g>'
        f'<text x="31" y="20" fill="{accent.ink_hex}" font-size="11" font-weight="700" '
        f'font-family="{FONT}">{html.escape(site)}</text>'
        f'<text x="14" y="49" fill="{theme.title_hex}" font-size="12.5" font-weight="600" '
        f'font-family="{FONT}">Latest post</text>'
    )
    svg = (
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{CARD_W}" height="{CARD_H}" '
        f'viewBox="0 0 {CARD_W} {CARD_H}" role="img">'
        f"<title>{html.escape(site)}</title>{inner}</svg>\n"
    )
    path.write_text(svg)


def wrap_title(text: str, font: ImageFont.FreeTypeFont, max_width: float, max_lines: int = 2) -> list[str]:
    remaining = " ".join(text.split())
    lines: list[str] = []
    while remaining and len(lines) < max_lines:
        if font.getlength(remaining) <= max_width:
            lines.append(remaining)
            break
        lo, hi = 1, len(remaining)
        cut = 1
        ellipsis = len(lines) == max_lines - 1
        while lo <= hi:
            mid = (lo + hi) // 2
            chunk = remaining[:mid] + ("…" if ellipsis else "")
            if font.getlength(chunk) <= max_width:
                cut = mid
                lo = mid + 1
            else:
                hi = mid - 1
        if ellipsis:
            lines.append(remaining[:cut].rstrip() + "…")
            remaining = ""
            break
        space = remaining.rfind(" ", 0, cut)
        if space >= max(1, cut // 3):
            cut = space
        lines.append(remaining[:cut].strip())
        remaining = remaining[cut:].strip()
    return lines


def render_ogp_png(
    out: Path,
    site: str,
    title: str,
    icon_svg: Path,
    accent: Accent,
    theme: Theme,
) -> None:
    scale = 2
    width, height = CARD_W * scale, CARD_H * scale
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img, "RGBA")
    draw.rounded_rectangle(
        [2, 2, width - 3, height - 3],
        radius=16,
        fill=accent.bg_rgba,
        outline=accent.border_rgba,
        width=3,
    )
    icon_png = cairosvg.svg2png(url=str(icon_svg), output_width=30, output_height=30)
    icon = Image.open(BytesIO(icon_png)).convert("RGBA")
    img.alpha_composite(icon, (22, 16))
    site_font = ImageFont.truetype(CJK_FONT, 20, index=CJK_INDEX)
    title_font = ImageFont.truetype(CJK_REG_FONT, 24, index=CJK_REG_INDEX)
    draw.text((60, 31), site, fill=(*accent.ink_rgb, 255), font=site_font, anchor="lm")
    draw.text((width - 22, 31), "↗", fill=theme.site_text, font=site_font, anchor="rm")
    lines = wrap_title(title, title_font, width - 48, max_lines=2)
    y = 74 if len(lines) == 1 else 58
    for line in lines:
        draw.text((24, y), line, fill=theme.title_text, font=title_font)
        y += 35
    img.save(out, "PNG", optimize=True)


POST_SEED = {
    "ZENN-POST-LIST": (
        "Zenn",
        POSTS / "icon-zenn.svg",
        POSTS / "card-zenn.svg",
        [
            (
                "https://zenn.dev/datadog/articles/datadog-cr-tf",
                "大規模 Cloud Run 環境を支える Datadog の Terraform 実装",
            ),
            (
                "https://zenn.dev/datadog/articles/bits-ai-sre-intro",
                "あなたの SRE チームを促進させる、Bits AI SRE 偉いところ",
            ),
            (
                "https://zenn.dev/datadog/articles/datadog-gc-logs-dataflow",
                "Datadog に Google Cloud のログをセキュアに送信する",
            ),
        ],
        "zenn",
        zenn_glyph,
        "teal",
    ),
    "QIITA-POST-LIST": (
        "Qiita",
        POSTS / "icon-qiita.svg",
        POSTS / "card-qiita.svg",
        [
            (
                "https://qiita.com/AoTo0330/items/0ce1505b5a1b2d080ad8",
                "Datadog Japan 有志ブログのご紹介",
            ),
            (
                "https://qiita.com/AoTo0330/items/8eb5beef716a3b1eca49",
                "Google Cloud おすすめ学習方法5選【初学者~中級者向け】",
            ),
            (
                "https://qiita.com/AoTo0330/items/36727475de42eab1fa7e",
                "Cloud Run を GKE の代替として利用する",
            ),
        ],
        "qiita",
        qiita_glyph,
        "green",
    ),
}


def talk_title(raw: str) -> str:
    """Drop the English half of "日本語 / English" deck titles."""
    title = " ".join(raw.split())
    head, separator, tail = title.partition(" / ")
    if separator and re.search(r"[ぁ-んァ-ヶ一-龠]", head) and not re.search(r"[ぁ-んァ-ヶ一-龠]", tail):
        return head
    return title


def fetch(url: str) -> bytes:
    request = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


def fetch_latest_talks() -> list[tuple[str, str]]:
    channel = ET.fromstring(fetch(SPEAKERDECK_FEED))
    talks = [
        (
            parsedate_to_datetime(item.findtext("pubDate", "")),
            item.findtext("link", "").strip(),
            talk_title(item.findtext("title", "")),
        )
        for item in channel.iter("item")
    ]
    if len(talks) < TALKS_COUNT:
        raise ValueError(f"expected at least {TALKS_COUNT} decks, got {len(talks)}")
    talks.sort(key=lambda talk: talk[0], reverse=True)
    return [(url, title) for _, url, title in talks[:TALKS_COUNT]]


def fetch_latest_works(shown_urls: set[str]) -> list[tuple[str, str, str]]:
    """Return (url, source, title) for the newest AoToLog Works entries.

    The site feed also carries awards and has no Works-only variant, so this reads
    the Works page itself, which lists entries newest first. Entries that already
    have a card in another row are skipped.
    """
    page = fetch(AOTOLOG_WORKS_PAGE).decode("utf-8")
    works = []
    for entry in re.findall(r'<article class="[^"]*\bworks-item\b[^"]*">(.*?)</article>', page, re.S):
        link = re.search(
            r'<a class="?entry-link"? aria-label="post link to ([^"]*)" href=("[^"]*"|[^\s>]+)', entry
        )
        source = re.search(r'<span class="?domain-name"?>(.*?)</span></div>', entry, re.S)
        if not link or not source:
            continue
        url = html.unescape(link[2].strip('"'))
        if url in shown_urls:
            continue
        japanese = re.sub(r'<span data-i18n-lang="?en"?>.*?</span>', "", source[1], flags=re.S)
        works.append((url, html.unescape(re.sub(r"<[^>]+>", "", japanese)).strip(), html.unescape(link[1])))
        if len(works) == AOTOLOG_WORKS_COUNT:
            return works
    raise ValueError(f"expected {AOTOLOG_WORKS_COUNT} Works entries, got {len(works)}")


def parse_marker_items(readme: str, tag: str) -> list[tuple[str, str]]:
    match = re.search(
        rf"<!-- {re.escape(tag)}:START -->(.*?)<!-- {re.escape(tag)}:END -->",
        readme,
        re.S,
    )
    if not match:
        return []
    items = []
    for href, alt in re.findall(
        r'<a href="([^"]+)"[^>]*>.*?alt="([^"]*)"',
        match.group(1),
        re.S,
    ):
        items.append((html.unescape(href), html.unescape(alt)))
    return items[:3]


def picture_img(dark_src: str, light_src: str, alt: str, width: int | None = None) -> str:
    width_attr = f' width="{width}"' if width is not None else ""
    return (
        "<picture>"
        f'<source media="(prefers-color-scheme: dark)" srcset="{dark_src}" />'
        f'<source media="(prefers-color-scheme: light)" srcset="{light_src}" />'
        f'<img src="{light_src}"{width_attr} alt="{alt}" />'
        "</picture>"
    )


def marker_html(folder: str, prefix: str, items: list[tuple[str, str]]) -> str:
    parts = []
    for index, (url, title) in enumerate(items, start=1):
        dark = f"./public/images/{folder}/{prefix}-{index}.png"
        light = f"./public/images/{folder}/{prefix}-{index}-light.png"
        alt = html.escape(title, quote=True)
        parts.append(
            f'<a href="{html.escape(url, quote=True)}">'
            f"{picture_img(dark, light, alt, CARD_W)}</a>"
        )
    return "\n".join(parts)


def replace_marker(readme: str, tag: str, inner: str) -> str:
    pattern = rf"(<!-- {re.escape(tag)}:START -->)(.*?)(<!-- {re.escape(tag)}:END -->)"
    return re.sub(pattern, lambda m: f"{m[1]}\n{inner}\n{m[3]}", readme, count=1, flags=re.S)


def write_post_and_talk_cards() -> None:
    readme = README.read_text() if README.exists() else ""
    shown_urls: set[str] = set()
    for tag, (site, icon, generic, seed, prefix, glyph_fn, accent_key) in POST_SEED.items():
        items = parse_marker_items(readme, tag) or seed
        if items and items[0][1] in {"", "Zenn post", "Qiita post"}:
            by_url = {url: title for url, title in seed}
            items = [(url, by_url.get(url, title or site)) for url, title in items]
        shown_urls.update(url for url, _ in items)
        for theme in (DARK, LIGHT):
            write_generic_ogp(themed(generic, theme), site, glyph_fn, accent_key, theme)
            icon_path = themed(icon, theme)
            accent = accent_of(theme, accent_key)
            for index, (url, title) in enumerate(items, start=1):
                render_ogp_png(
                    themed(POSTS / f"{prefix}-{index}.png", theme),
                    site,
                    title,
                    icon_path,
                    accent,
                    theme,
                )
        if README.exists() and f"<!-- {tag}:START -->" in readme:
            readme = replace_marker(readme, tag, marker_html("posts", prefix, items))

    try:
        talks = fetch_latest_talks()
    except (OSError, ET.ParseError, TypeError, ValueError) as error:
        # A Speaker Deck outage must not block the post cards; keep the current decks.
        print(f"::warning::Speaker Deck feed unavailable, keeping current talks: {error}", file=sys.stderr)
        talks = parse_marker_items(readme, TALKS_TAG)
    for theme in (DARK, LIGHT):
        write_generic_ogp(themed(TALKS / "card-talk.svg", theme), "Speaker Deck", talk_glyph, "purple", theme)
        for index, (_, title) in enumerate(talks, start=1):
            render_ogp_png(
                themed(TALKS / f"talk-{index}.png", theme),
                "Speaker Deck",
                title,
                themed(TALKS / "mic.svg", theme),
                theme.purple,
                theme,
            )
    if talks:
        readme = replace_marker(readme, TALKS_TAG, marker_html("talks", "talk", talks))
        shown_urls.update(url for url, _ in talks)

    try:
        works = fetch_latest_works(shown_urls)
    except (OSError, ValueError) as error:
        print(f"::warning::AoToLog Works unavailable, keeping current cards: {error}", file=sys.stderr)
    else:
        for theme in (DARK, LIGHT):
            for index, (_, source, title) in enumerate(works, start=1):
                render_ogp_png(
                    themed(POSTS / f"aotolog-works-{index}.png", theme),
                    source or "AoToLog",
                    title,
                    themed(POSTS / "icon-aotolog.svg", theme),
                    theme.blue,
                    theme,
                )
        items = [(url, title) for url, _, title in works]
        readme = replace_marker(readme, AOTOLOG_WORKS_TAG, marker_html("posts", "aotolog-works", items))

    if README.exists():
        README.write_text(readme)


# Pages in the AoToLog navigation. README.md links each card to its page.
AOTOLOG_PAGES = [
    ("works", "Works", "Writings · Talks · Notes", works_glyph),
    ("person", "Person", "Bio · Community · Awards", person_glyph),
    ("timeline", "Timeline", "Posts · Talks · Awards", timeline_glyph),
]


def write_aotolog_top_image() -> None:
    try:
        source = Image.open(BytesIO(fetch(AOTOLOG_TOP_IMAGE))).convert("RGBA")
    except (OSError, ValueError) as error:
        print(f"::warning::AoToLog image unavailable, keeping current image: {error}", file=sys.stderr)
        return
    scale = 3
    size = (SITE_CARD_W * scale, SITE_CARD_H * scale)
    source = source.resize(size, Image.Resampling.LANCZOS)
    mask = Image.new("L", size, 0)
    box = (2, 2, size[0] - 3, size[1] - 3)
    ImageDraw.Draw(mask).rounded_rectangle(box, radius=8 * scale, fill=255)
    source.putalpha(ImageChops.multiply(source.getchannel("A"), mask))
    for theme in (DARK, LIGHT):
        image = source.copy()
        ImageDraw.Draw(image).rounded_rectangle(
            box, radius=8 * scale, outline=theme.blue.border_rgba, width=4
        )
        image.save(themed(POSTS / "aotolog-top.png", theme), "PNG", optimize=True)


def write_aotolog_page_cards() -> None:
    scale = 2
    width, height = SITE_CARD_W * scale, SITE_CARD_H * scale
    site_font = ImageFont.truetype(CJK_FONT, 20, index=CJK_INDEX)
    name_font = ImageFont.truetype(CJK_FONT, 36, index=CJK_INDEX)
    note_font = ImageFont.truetype(CJK_REG_FONT, 23, index=CJK_REG_INDEX)
    for theme in (DARK, LIGHT):
        accent = theme.blue
        for slug, name, note, glyph_fn in AOTOLOG_PAGES:
            image = Image.new("RGBA", (width, height), (0, 0, 0, 0))
            draw = ImageDraw.Draw(image, "RGBA")
            draw.rounded_rectangle(
                [2, 2, width - 3, height - 3],
                radius=16,
                fill=accent.bg_rgba,
                outline=accent.border_rgba,
                width=3,
            )
            icon_png = cairosvg.svg2png(
                bytestring=icon_svg_doc(name, glyph_fn(accent.accent_hex)).encode("utf-8"),
                output_width=30,
                output_height=30,
            )
            image.alpha_composite(Image.open(BytesIO(icon_png)).convert("RGBA"), (22, 22))
            draw.text((60, 37), "AoToLog", fill=(*accent.ink_rgb, 255), font=site_font, anchor="lm")
            draw.text((width - 22, 37), "↗", fill=theme.site_text, font=site_font, anchor="rm")
            draw.text((24, 104), name, fill=theme.title_text, font=name_font, anchor="lm")
            draw.text((24, 160), note, fill=theme.site_text, font=note_font, anchor="lm")
            image.save(themed(POSTS / f"aotolog-page-{slug}.png", theme), "PNG", optimize=True)


def write_award_cards() -> None:
    for theme in (DARK, LIGHT):
        write_cb_card(theme)
        write_aws_allcerts(theme)
        write_jr_champion(theme)
        write_pte(theme)
        write_all_cert_holders(theme)
        write_jaguer(theme)


def main() -> None:
    for folder in (AWARDS, POSTS, TALKS, TECH):
        folder.mkdir(parents=True, exist_ok=True)

    for name in (
        "pte-20251104-rgb-1.png",
        "pte-20251104-rgb-nega-1.png",
        "pte-20251104-rgb-nega-2.png",
        "jaguer-award-logo.png",
    ):
        src = PACK / name
        if src.exists():
            (AWARDS / name).write_bytes(src.read_bytes())

    write_tech_logos()
    write_award_cards()
    for theme in (DARK, LIGHT):
        write_post_icon("icon-aotolog.svg", "AoToLog", works_glyph, "blue", theme)
        write_post_icon("icon-zenn.svg", "Zenn", zenn_glyph, "teal", theme)
        write_post_icon("icon-qiita.svg", "Qiita", qiita_glyph, "green", theme)
        write_talk_icon(theme)
    write_aotolog_top_image()
    write_aotolog_page_cards()
    write_post_and_talk_cards()
    print("wrote award cards, tech logos, and compact post/talk cards")


if __name__ == "__main__":
    main()
