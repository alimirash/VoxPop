"""Explicit light/dark colour tokens and WCAG contrast checks for the QML UI.

The palette follows the VoxPop identity: slate surfaces, mint accent, quiet
borders and flat rounded elements. Every text and background colour is listed
here so both themes can be audited without guessing defaults. Colours with
alpha use QML's #AARRGGBB notation.
"""
from __future__ import annotations

from dataclasses import dataclass

LIGHT: dict[str, str] = {
    "name": "light",
    "isDark": "false",
    # Window shell
    "windowTop": "#F4F6F8",
    "windowBottom": "#F4F6F8",
    "glowA": "#00F4F6F8",
    "glowB": "#00F4F6F8",
    "glowC": "#00F4F6F8",
    "panel": "#F4F6F8",
    "panelBorder": "#D8DFE8",
    "topEdge": "#D8DFE8",
    "shadow": "#00000000",
    "sidebar": "#FFFFFF",
    "sidebarBorder": "#D8DFE8",
    # Cards
    "card": "#FFFFFF",
    "cardHover": "#EEF2F6",
    "cardSelected": "#E7F3EF",
    "cardBorder": "#D8DFE8",
    "cardTopEdge": "#FFFFFF",
    "cardShadow": "#00000000",
    # Text
    "textPrimary": "#171923",
    "textSecondary": "#545D70",
    "textMuted": "#626B7D",
    "textOnAccent": "#FFFFFF",
    "textOnDanger": "#FFFFFF",
    # Accent
    "accent": "#08715D",
    "accentHover": "#075F4F",
    "accentPressed": "#064E42",
    "accentSoft": "#1F08715D",
    "accentBorder": "#6608715D",
    # Inputs
    "field": "#F4F6F8",
    "fieldBorder": "#D8DFE8",
    "fieldFocus": "#08715D",
    "fieldText": "#171923",
    "placeholder": "#626B7D",
    # Status colours
    "danger": "#B42318",
    "dangerSoft": "#1FB42318",
    "dangerBorder": "#66B42318",
    "success": "#08715D",
    "successSoft": "#1F08715D",
    "successBorder": "#6608715D",
    "warning": "#8A4B08",
    "warningSoft": "#1F8A4B08",
    "badgeBg": "#1F08715D",
    "badgeText": "#08715D",
    "neutralBadgeBg": "#EEF2F6",
    "neutralBadgeText": "#495366",
    # Chrome
    "divider": "#E2E7EE",
    "track": "#DDE3EB",
    "scrollbar": "#A8B1BF",
    "trafficClose": "#FF5F57",
    "trafficMin": "#FEBC2E",
    "trafficMax": "#28C840",
    "trafficGlyph": "#4D1A0A",
    "titleBar": "#FFFFFF",
    # Recording overlay (dark slate capsule in both themes)
    "overlayBg": "#222633",
    "overlayBorder": "#343B4A",
    "overlayTopEdge": "#343B4A",
    "overlayText": "#F4F6F8",
    "overlayMuted": "#9298A8",
    "overlayAccent": "#29C9A5",
    "overlayDanger": "#FF8A80",
    "overlaySuccess": "#5BE0BF",
    "overlaySuccessSoft": "#2429C9A5",
    "overlaySuccessBorder": "#6629C9A5",
    "overlayTrack": "#343B4A",
}

DARK: dict[str, str] = {
    "name": "dark",
    "isDark": "true",
    # Window shell
    "windowTop": "#171923",
    "windowBottom": "#171923",
    "glowA": "#00171923",
    "glowB": "#00171923",
    "glowC": "#00171923",
    "panel": "#171923",
    "panelBorder": "#343B4A",
    "topEdge": "#343B4A",
    "shadow": "#00000000",
    "sidebar": "#222633",
    "sidebarBorder": "#343B4A",
    # Cards
    "card": "#222633",
    "cardHover": "#292F3D",
    "cardSelected": "#292F3D",
    "cardBorder": "#343B4A",
    "cardTopEdge": "#343B4A",
    "cardShadow": "#00000000",
    # Text
    "textPrimary": "#F4F6F8",
    "textSecondary": "#9298A8",
    "textMuted": "#8D95A6",
    "textOnAccent": "#171923",
    "textOnDanger": "#171923",
    # Accent
    "accent": "#29C9A5",
    "accentHover": "#22B891",
    "accentPressed": "#1DA783",
    "accentSoft": "#2429C9A5",
    "accentBorder": "#6629C9A5",
    # Inputs
    "field": "#171923",
    "fieldBorder": "#343B4A",
    "fieldFocus": "#29C9A5",
    "fieldText": "#F4F6F8",
    "placeholder": "#8D95A6",
    # Status colours
    "danger": "#FF8A80",
    "dangerSoft": "#26FF8A80",
    "dangerBorder": "#66FF8A80",
    "success": "#5BE0BF",
    "successSoft": "#2429C9A5",
    "successBorder": "#6629C9A5",
    "warning": "#F2B45E",
    "warningSoft": "#26F2B45E",
    "badgeBg": "#2429C9A5",
    "badgeText": "#5BE0BF",
    "neutralBadgeBg": "#292F3D",
    "neutralBadgeText": "#B5BCCB",
    # Chrome
    "divider": "#343B4A",
    "track": "#343B4A",
    "scrollbar": "#586174",
    "trafficClose": "#FF5F57",
    "trafficMin": "#FEBC2E",
    "trafficMax": "#28C840",
    "trafficGlyph": "#4D1A0A",
    "titleBar": "#222633",
    # Recording overlay
    "overlayBg": "#222633",
    "overlayBorder": "#343B4A",
    "overlayTopEdge": "#343B4A",
    "overlayText": "#F4F6F8",
    "overlayMuted": "#9298A8",
    "overlayAccent": "#29C9A5",
    "overlayDanger": "#FF8A80",
    "overlaySuccess": "#5BE0BF",
    "overlaySuccessSoft": "#2429C9A5",
    "overlaySuccessBorder": "#6629C9A5",
    "overlayTrack": "#343B4A",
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

    Translucent layers are flattened over what is actually behind them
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
        ContrastPair("overlay success badge text", theme["overlaySuccess"], theme["overlaySuccessSoft"], theme["overlayBg"]),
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
