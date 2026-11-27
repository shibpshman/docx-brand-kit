"""The brand tokens every document and figure reads: organization name, colors, fonts, logo.

Colors are hex strings without '#'. Contrast is computed (WCAG 2.1), not asserted: `Theme.check()`
lists every text-on-background pairing the kit uses and refuses one under 4.5:1.
"""
from dataclasses import dataclass, field
from pathlib import Path

FONTS = Path(__file__).parent / "fonts"


@dataclass
class Theme:
    org: str = "Example Organization"
    logo: Path | None = None          # optional image shown above the title

    ink: str = "000000"               # body text
    paper: str = "FFFFFF"
    accent: str = "1E5E4E"            # headings, table headers, thumb tabs, step circles
    signal: str = "F2A900"            # callouts and warnings, always with ink text
    signal_tint: str = "FFF3D1"       # callout fill
    muted: str = "585E63"             # small labels
    rule: str = "C5CACE"              # thin lines
    band: str = "EEF0F1"              # zebra rows, the record lane in figures

    # Word font names (the family names Word shows) for each role
    body_font: str = "Barlow"
    strong_font: str = "Barlow SemiBold"
    display_font: str = "Barlow Condensed SemiBold"
    # font files for the same roles, used by Pillow in figures
    font_files: dict = field(default_factory=lambda: {
        "body": FONTS / "Barlow-Regular.ttf",
        "italic": FONTS / "Barlow-Italic.ttf",
        "strong": FONTS / "Barlow-SemiBold.ttf",
        "display": FONTS / "BarlowCondensed-SemiBold.ttf",
    })
    fonts_dir: Path = FONTS           # handed to LibreOffice so the PDF embeds these fonts

    def pairs(self):
        """(name, text color, background color) for every combination the kit draws."""
        return [
            ("body text on paper", self.ink, self.paper),
            ("headings on paper", self.accent, self.paper),
            ("labels on paper", self.muted, self.paper),
            ("table header text", self.paper, self.accent),
            ("thumb tab text", self.paper, self.accent),
            ("callout text", self.ink, self.signal_tint),
            ("warning step text", self.ink, self.signal),
            ("zebra row text", self.ink, self.band),
        ]

    def check(self, minimum=4.5):
        """Returns [(name, ratio)]; raises ValueError if any pairing is under `minimum`."""
        out = [(name, round(contrast(fg, bg), 2)) for name, fg, bg in self.pairs()]
        bad = [f"{n} {r}:1" for n, r in out if r < minimum]
        if bad:
            raise ValueError("contrast under %.1f:1: %s" % (minimum, ", ".join(bad)))
        return out


def _lum(hex_color):
    def lin(c):
        return c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4
    r, g, b = (int(hex_color[i:i + 2], 16) / 255 for i in (0, 2, 4))
    return 0.2126 * lin(r) + 0.7152 * lin(g) + 0.0722 * lin(b)


def contrast(fg, bg):
    lo, hi = sorted((_lum(fg), _lum(bg)))
    return (hi + 0.05) / (lo + 0.05)
