"""Figures drawn with Pillow in the theme's colors and fonts: lane-flow diagrams and thumb-index tabs.

Everything is drawn at twice the output resolution and reduced, for smooth edges. Every block of text
is measured before it is drawn, and text that would not fit raises FitError instead of overflowing.
"""
import math
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

DPI, S = 300, 2   # output dpi, and the drawing scale before the reduction


class FitError(Exception):
    """Text did not fit the space it was given."""


def P(inches):
    return int(round(inches * DPI * S))


def _c(hex_color):
    return "#" + hex_color


class Canvas:
    def __init__(self, theme, w_in, h_in):
        self.t, self.w, self.h = theme, w_in, h_in
        self.im = Image.new("RGB", (P(w_in), P(h_in)), _c(theme.paper))
        self.d = ImageDraw.Draw(self.im)

    def font(self, role, pt):
        return ImageFont.truetype(str(self.t.font_files[role]), int(round(pt * DPI / 72 * S)))

    def save(self, path, bottom_px=None):
        """Saves at 300 dpi, cropped just below `bottom_px` (drawing scale) when given."""
        im, h = self.im, self.h
        if bottom_px is not None:
            h = min(self.h, bottom_px / (DPI * S) + 0.08)
            im = im.crop((0, 0, im.width, P(h)))
        im.resize((int(self.w * DPI), int(h * DPI)), Image.LANCZOS).save(path, dpi=(DPI, DPI))
        return Path(path)


def wrap(draw, text, fnt, max_px):
    lines, cur = [], ""
    for word in text.split(" "):   # plain spaces only, so a no-break space keeps a phrase together
        trial = (cur + " " + word).strip()
        if draw.textlength(trial, font=fnt) <= max_px or not cur:
            cur = trial
        else:
            lines.append(cur)
            cur = word
    lines.append(cur)
    if any(draw.textlength(ln, font=fnt) > max_px for ln in lines):
        raise FitError(f"a word is wider than {max_px / (DPI * S):.2f} in: {text[:40]!r}")
    return lines


def wrap_balanced(draw, text, fnt, max_px):
    """Same line count as wrap(), with the lines as even in length as possible."""
    n = len(wrap(draw, text, fnt, max_px))
    lo, hi = max_px * 0.4, max_px
    while hi - lo > 2:
        mid = (lo + hi) / 2
        try:
            ok = len(wrap(draw, text, fnt, mid)) <= n
        except FitError:
            ok = False
        lo, hi = (lo, mid) if ok else (mid, hi)
    return wrap(draw, text, fnt, hi)


def fit(y_px, limit_px, what):
    if y_px > limit_px:
        raise FitError(f"{what}: text ends at {y_px / (DPI * S):.2f} in, limit {limit_px / (DPI * S):.2f} in")


def glyph(kind, color, size):
    """Role glyphs: a person (head and shoulders), a record (a ruled sheet) or a system (a gear)."""
    n = size * 4
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    if kind == "person":
        d.ellipse([n * .32, n * .06, n * .68, n * .42], fill=color)
        d.pieslice([n * .1, n * .5, n * .9, n * 1.3], 180, 360, fill=color)
    elif kind == "record":
        d.rectangle([n * .18, n * .06, n * .82, n * .94], outline=color, width=n // 12)
        for i in range(4):
            y = n * (.3 + i * .16)
            d.line([n * .32, y, n * .68, y], fill=color, width=n // 16)
    else:
        c, pts = n / 2, []
        for i in range(32):
            a = math.pi * 2 * i / 32
            r = n * (0.5 if i % 4 in (0, 1) else 0.36)
            pts.append((c + r * math.cos(a), c + r * math.sin(a)))
        d.polygon(pts, fill=color)
        d.ellipse([c - n * .16, c - n * .16, c + n * .16, c + n * .16], fill=(0, 0, 0, 0))
    return im.resize((size, size), Image.LANCZOS)


def _arrow_head(d, tip, size, color):
    x, y = tip
    d.polygon([(x, y), (x - size, y - size * .6), (x - size, y + size * .6)], fill=color)


def lane_flow(theme, path, lanes, steps, width=9.5, pt=10, label_w=1.15, circle=0.17):
    """A swimlane diagram: one row per lane, one numbered step per column, one route from step to step.

    lanes: [(name, kind)], kind is "person", "record" or "system".
    steps: [(lane name, text)], in order. Writes a PNG to `path` and returns it.
    """
    names = [n for n, _k in lanes]
    for lane, _t in steps:
        if lane not in names:
            raise ValueError(f"step names an unknown lane: {lane!r}")
    f = Canvas(theme, width, 8)
    d = f.d
    n = len(steps)
    cells_l, cells_r = label_w + 0.1, width - 0.05
    cell_w = (cells_r - cells_l) / n
    tf = f.font("body", pt)
    lh = int(P(pt / 72 * 1.25))
    text_w = P(cell_w - 0.16)
    most = max(len(wrap_balanced(d, t, tf, text_w)) for _l, t in steps)
    content = 2 * circle + 0.08 + most * lh / (DPI * S)
    lane_h = content + 0.24
    kinds = dict(lanes)
    ink, accent, band, signal = _c(theme.ink), _c(theme.accent), _c(theme.band), _c(theme.signal)
    ys = {}
    for i, (name, kind) in enumerate(lanes):
        y0 = 0.05 + i * lane_h
        ys[name] = y0
        d.rectangle([P(0), P(y0), P(width) - 1, P(y0 + lane_h)], fill=band if kind != "person" else _c(theme.paper),
                    outline=ink, width=int(2.4 * S))
        g = glyph(kind, accent, P(0.26))
        lf = f.font("strong", 8.5)
        label = wrap_balanced(d, name, lf, P(label_w - 0.14))
        block_h = g.height + P(0.06) + len(label) * P(0.14)
        gy = int(P(y0) + (P(lane_h) - block_h) / 2)
        f.im.paste(g, (int(P(label_w / 2) - g.width / 2), gy), g)
        ty = gy + g.height + P(0.06)
        for ln in label:
            d.text((P(label_w / 2), ty), ln, font=lf, fill=ink, anchor="ma")
            ty += P(0.14)
        fit(ty, P(y0 + lane_h), f"lane label {name!r}")
    d.line([P(label_w), P(0.05), P(label_w), P(0.05 + len(lanes) * lane_h)], fill=ink, width=int(1.2 * S))
    pad = (lane_h - content) / 2
    centers = [(cells_l + cell_w * (i + 0.5), ys[lane] + pad + circle) for i, (lane, _t) in enumerate(steps)]
    for (x1, y1), (x2, y2) in zip(centers, centers[1:]):
        a, b = (P(x1 + circle), P(y1)), (P(x2 - circle), P(y2))
        gx = P((x1 + x2) / 2)
        pts = [a, b] if abs(y1 - y2) < 0.01 else [a, (gx, P(y1)), (gx, P(y2)), b]
        d.line(pts, fill=ink, width=int(2.2 * S), joint="curve")
        _arrow_head(d, b, P(0.075), ink)
    for i, (lane, text) in enumerate(steps):
        cx, cy = centers[i]
        person = kinds[lane] == "person"
        r = P(circle)
        d.ellipse([P(cx) - r, P(cy) - r, P(cx) + r, P(cy) + r], fill=accent if person else signal)
        d.text((P(cx), P(cy)), str(i + 1), font=f.font("display", 12), fill=_c(theme.paper) if person else ink, anchor="mm")
        ty = P(cy + circle + 0.08)
        for ln in wrap_balanced(d, text, tf, text_w):
            d.text((P(cx), ty), ln, font=tf, fill=ink, anchor="ma")
            ty += lh
        fit(ty, P(ys[lane] + lane_h), f"step {i + 1}")
    return f.save(path, P(0.05 + len(lanes) * lane_h))


def thumb_tab(theme, path, number, label, w=0.5, h=1.35):
    """One thumb-index tab: the part number and its short name, set sideways, on the accent color."""
    f = Canvas(theme, w, h)
    d = f.d
    d.rectangle([0, 0, P(w), P(h)], fill=_c(theme.accent))
    white = _c(theme.paper)
    inner = 0.06 + 0.15   # keep the text toward the page, clear of the printer's unprintable edge
    d.text((P(inner), P(0.1)), str(number), font=f.font("display", 20), fill=white, anchor="mt")
    lf = f.font("display", 10.5)
    room = P(h - 0.5)
    if d.textlength(label, font=lf) > room:
        raise FitError(f"thumb tab label too long: {label!r}")
    side = Image.new("RGBA", (int(d.textlength(label, font=lf)) + 4, P(0.2)), (0, 0, 0, 0))
    ImageDraw.Draw(side).text((0, P(0.1)), label, font=lf, fill=white, anchor="lm")
    side = side.rotate(270, expand=True)
    f.im.paste(side, (int(P(inner) - side.width / 2), P(0.48)), side)
    return f.save(path)
