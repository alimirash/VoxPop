"""Explicit light/dark colour tokens and WCAG contrast checks for the QML UI.

The glass effect is simulated with translucent layers; every text and background
colour is listed here so both themes can be audited without guessing defaults.
Colours with alpha use QML's #AARRGGBB notation.
"""
from __future__ import annotations

from dataclasses import dataclass

LIGHT: dict[str, str] = {
    "name": "light",
    "isDark": "false",
    # Window and ambient glass layers
    "windowTop": "#F7F2EB",
    "windowBottom": "#E7DDD0",
    "glowA": "#33F2A65A",
    "glowB": "#2E5B8DEF",
    "glowC": "#22D97757",
    # Main glass shell
    "panel": "#F2FBF8F4",
    "panelBorder": "#D9FFFFFF",
    "topEdge": "#FFFFFFFF",
    "shadow": "#40150F0A",
    "sidebar": "#B8FFFFFF",
    "sidebarBorder": "#66FFFFFF",
    # Cards
    "card": "#E6FFFFFF",
    "cardHover": "#F2FFFFFF",
    "cardSelected": "#F2EAF3FF",
    "cardBorder": "#D6D8CFC4",
    "cardTopEdge": "#FFFFFFFF",
    "cardShadow": "#1F3B2E1E",
    # Text
    "textPrimary": "#211C17",
    "textSecondary": "#4D453C",
    "textMuted": "#6A6156",
    "textOnAccent": "#FFFFFF",
    "textOnDanger": "#FFFFFF",
    # Accent
    "accent": "#0B63CE",
    "accentHover": "#0A57B5",
    "accentPressed": "#084896",
    "accentSoft": "#1F0B63CE",
    "accentBorder": "#660B63CE",
    # Inputs
    "field": "#F7FFFFFF",
    "fieldBorder": "#CFD2C9BF",
    "fieldFocus": "#990B63CE",
    "fieldText": "#211C17",
    "placeholder": "#736A5F",
    # Status colours
    "danger": "#A61B12",
    "dangerSoft": "#1FA61B12",
    "dangerBorder": "#55A61B12",
    "success": "#146C43",
    "successSoft": "#1F146C43",
    "successBorder": "#55146C43",
    "warning": "#8A4B08",
    "warningSoft": "#1F8A4B08",
    "badgeBg": "#1F146C43",
    "badgeText": "#0F5C38",
    "neutralBadgeBg": "#1F4D453C",
    "neutralBadgeText": "#4D453C",
    # Chrome
    "divider": "#1F3B2E1E",
    "track": "#261F1A14",
    "scrollbar": "#554D453C",
    "trafficClose": "#FF5F57",
    "trafficMin": "#FEBC2E",
    "trafficMax": "#28C840",
    "trafficGlyph": "#4D1A0A",
    "titleBar": "#99FFFFFF",
    "overlayBg": "#F21B1D24",
    "overlayBorder": "#D9FFFFFF",
    "overlayTopEdge": "#FFFFFFFF",
    "overlayText": "#F7F4EE",
    "overlayMuted": "#C9C5BD",
    "overlayAccent": "#6AA9FF",
    "overlayDanger": "#FF8A80",
    "overlaySuccess": "#66D99B",
    "overlayTrack": "#33FFFFFF",
}

DARK: dict[str, str] = {
    "name": "dark",
    "isDark": "true",
    # Window and ambient glass layers
    "windowTop": "#191B22",
    "windowBottom": "#0A0B0F",
    "glowA": "#334A7DFF",
    "glowB": "#337B4DFF",
    "glowC": "#2EFF8A5B",
    # Main glass shell
    "panel": "#F21A1C23",
    "panelBorder": "#26FFFFFF",
    "topEdge": "#66FFFFFF",
    "shadow": "#80000000",
    "sidebar": "#9914161C",
    "sidebarBorder": "#1FFFFFFF",
    # Cards
    "card": "#E6242731",
    "cardHover": "#F22B2F3A",
    "cardSelected": "#F2202D46",
    "cardBorder": "#26FFFFFF",
    "cardTopEdge": "#40FFFFFF",
    "cardShadow": "#66000000",
    # Text
    "textPrimary": "#F6F3ED",
    "textSecondary": "#C9C5BD",
    "textMuted": "#9E9A92",
    "textOnAccent": "#07111F",
    "textOnDanger": "#FFFFFF",
    # Accent
    "accent": "#63A9FF",
    "accentHover": "#7DB8FF",
    "accentPressed": "#4F98F2",
    "accentSoft": "#3363A9FF",
    "accentBorder": "#8063A9FF",
    # Inputs
    "field": "#CC0F1116",
    "fieldBorder": "#33FFFFFF",
    "fieldFocus": "#B363A9FF",
    "fieldText": "#F6F3ED",
    "placeholder": "#8F8B84",
    # Status colours
    "danger": "#FF8A80",
    "dangerSoft": "#26FF8A80",
    "dangerBorder": "#66FF8A80",
    "success": "#66D99B",
    "successSoft": "#2666D99B",
    "successBorder": "#6666D99B",
    "warning": "#F2B45E",
    "warningSoft": "#26F2B45E",
    "badgeBg": "#2666D99B",
    "badgeText": "#8CE6B4",
    "neutralBadgeBg": "#33FFFFFF",
    "neutralBadgeText": "#D6D2CA",
    # Chrome
    "divider": "#1FFFFFFF",
    "track": "#33FFFFFF",
    "scrollbar": "#66FFFFFF",
    "trafficClose": "#FF5F57",
    "trafficMin": "#FEBC2E",
    "trafficMax": "#28C840",
    "trafficGlyph": "#4D1A0A",
    "titleBar": "#6614161C",
    "overlayBg": "#F21B1D24",
    "overlayBorder": "#40FFFFFF",
    "overlayTopEdge": "#66FFFFFF",
    "overlayText": "#F7F4EE",
    "overlayMuted": "#C9C5BD",
    "overlayAccent": "#6AA9FF",
    "overlayDanger": "#FF8A80",
    "overlaySuccess": "#66D99B",
    "overlayTrack": "#33FFFFFF",
}


def theme_for(dark: bool) -> dict[str, str]:
    """Return a copy of the explicit token table for the requested theme."""
    return dict(DARK if dark else LIGHT)


def parse_color(value: str) -> tuple[int, int, int, float]:
    """Parse #RRGGBB or #AARRGGBB into (r, g, b, alpha 0..1)."""
    raw = value.strip().lstrip("#")
    if len(raw) == 6:
        raw = "FF" + raw
    if len(raw) != 8:
        raise ValueError(f"invalid colour: {value!r}")
    a = int(raw[0:2], 16) / 255.0
    return int(raw[2:4], 16), int(raw[4:6], 16), int(raw[6:8], 16), a


def composite(fg: str, bg: str) -> tuple[int, int, int]:
    """Composite `fg` over an opaque or translucent `bg` (assumed on black)."""
    fr, fg_, fb, fa = parse_color(fg)
    br, bg_, bb, ba = parse_color(bg)
    # First flatten bg over black so translucent tokens still resolve.
    br, bg_, bb = (round(br * ba), round(bg_ * ba), round(bb * ba))
    return (
        round(fr * fa + br * (1 - fa)),
        round(fg_ * fa + bg_ * (1 - fa)),
        round(fb * fa + bb * (1 - fa)),
    )


def _luminance(rgb: tuple[int, int, int]) -> float:
    def channel(v: int) -> float:
        c = v / 255.0
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4

    r, g, b = (channel(x) for x in rgb)
    return 0.2126 * r + 0.7152 * g + 0.0722 * b


def flatten(color: str, under: str = "#000000") -> tuple[int, int, int]:
    """Flatten a possibly translucent colour over an opaque `under` colour."""
    ur, ug, ub = composite(under, "#000000")
    under_hex = f"#{ur:02X}{ug:02X}{ub:02X}"
    return composite(color, under_hex)


def contrast_ratio(fg: str, bg: str, under: str = "#000000") -> float:
    """WCAG 2.1 contrast ratio for `fg` over `bg` (itself over `under`)."""
    bg_rgb = flatten(bg, under)
    bg_hex = f"#{bg_rgb[0]:02X}{bg_rgb[1]:02X}{bg_rgb[2]:02X}"
    fg_rgb = composite(fg, bg_hex)
    l1, l2 = _luminance(fg_rgb), _luminance(bg_rgb)
    if l1 < l2:
        l1, l2 = l2, l1
    return (l1 + 0.05) / (l2 + 0.05)


@dataclass(frozen=True)
class ContrastPair:
    label: str
    fg: str
    bg: str
    under: str = "#000000"
    minimum: float = 4.5


def contrast_pairs(theme: dict[str, str]) -> list[ContrastPair]:
    """All foreground/background combinations used by the QML windows.

    Translucent glass layers are flattened over what is actually behind them
    (window -> panel -> card -> badge) before the ratio is computed.
    """
    win, panel, card = theme["windowTop"], theme["panel"], theme["card"]
    pairs = [
        ContrastPair("primary text on panel", theme["textPrimary"], panel, win),
        ContrastPair("primary text on card", theme["textPrimary"], card, panel),
        ContrastPair("primary text on hovered card", theme["textPrimary"], theme["cardHover"], panel),
        ContrastPair("primary text on selected card", theme["textPrimary"], theme["cardSelected"], panel),
        ContrastPair("primary text on sidebar", theme["textPrimary"], theme["sidebar"], win),
        ContrastPair("secondary text on panel", theme["textSecondary"], panel, win),
        ContrastPair("secondary text on card", theme["textSecondary"], card, panel),
        ContrastPair("muted text on panel", theme["textMuted"], panel, win),
        ContrastPair("muted text on card", theme["textMuted"], card, panel),
        ContrastPair("muted text on sidebar", theme["textMuted"], theme["sidebar"], win),
        ContrastPair("accent text on panel", theme["accent"], panel, win),
        ContrastPair("accent text on card", theme["accent"], card, panel),
        ContrastPair("accent button text", theme["textOnAccent"], theme["accent"], panel),
        ContrastPair("accent hover button text", theme["textOnAccent"], theme["accentHover"], panel),
        ContrastPair("accent pressed button text", theme["textOnAccent"], theme["accentPressed"], panel),
        ContrastPair("danger text on panel", theme["danger"], panel, win),
        ContrastPair("danger text on card", theme["danger"], card, panel),
        ContrastPair("success text on panel", theme["success"], panel, win),
        ContrastPair("warning text on panel", theme["warning"], panel, win),
        ContrastPair("input text on field", theme["fieldText"], theme["field"], card),
        ContrastPair("placeholder on field", theme["placeholder"], theme["field"], card),
        ContrastPair("badge text on badge", theme["badgeText"], theme["badgeBg"], card),
        ContrastPair("neutral badge text", theme["neutralBadgeText"], theme["neutralBadgeBg"], card),
        ContrastPair("overlay primary text", theme["overlayText"], theme["overlayBg"], theme["windowBottom"]),
        ContrastPair("overlay muted text", theme["overlayMuted"], theme["overlayBg"], theme["windowBottom"]),
        ContrastPair("overlay accent text", theme["overlayAccent"], theme["overlayBg"], theme["windowBottom"]),
        ContrastPair("overlay danger text", theme["overlayDanger"], theme["overlayBg"], theme["windowBottom"]),
        ContrastPair("overlay success text", theme["overlaySuccess"], theme["overlayBg"], theme["windowBottom"]),
        ContrastPair("overlay accent badge text", theme["overlayAccent"], theme["accentSoft"], theme["overlayBg"]),
        ContrastPair("overlay danger badge text", theme["overlayDanger"], theme["dangerSoft"], theme["overlayBg"]),
        ContrastPair("overlay success badge text", theme["overlaySuccess"], theme["successSoft"], theme["overlayBg"]),
        ContrastPair("danger status on soft panel", theme["danger"], theme["dangerSoft"], theme["panel"]),
        ContrastPair("success status on soft panel", theme["success"], theme["successSoft"], theme["panel"]),
        ContrastPair("neutral status on panel", theme["neutralBadgeText"], theme["neutralBadgeBg"], theme["panel"]),
        ContrastPair("sidebar nav hover", theme["textPrimary"], theme["cardHover"], theme["sidebar"]),
    ]
    return pairs


def contrast_report(theme: dict[str, str], minimum: float = 4.5) -> list[dict[str, object]]:
    """Return one audit row per pair, including pass/fail and ratio."""
    rows = []
    for pair in contrast_pairs(theme):
        ratio = contrast_ratio(pair.fg, pair.bg, pair.under)
        rows.append(
            {
                "label": pair.label,
                "fg": pair.fg,
                "bg": pair.bg,
                "ratio": round(ratio, 2),
                "minimum": max(minimum, pair.minimum),
                "pass": ratio >= max(minimum, pair.minimum),
            }
        )
    return rows


def contrast_failures(theme: dict[str, str], minimum: float = 4.5) -> list[dict[str, object]]:
    return [row for row in contrast_report(theme, minimum) if not row["pass"]]
