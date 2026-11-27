"""A project is a folder: theme.toml plus one Markdown file per document.

    load_theme("my-docs/theme.toml")       -> Theme, contrast-checked
    build_file("my-docs/closing.md", theme, "my-docs/out")
    build_dir("my-docs")                   -> every .md in the folder, as .docx and .pdf in my-docs/out
    init("my-docs", org=..., accent=...)   -> a starter folder (the wizard asks for whatever is missing)
"""
import re
import tomllib
from dataclasses import fields
from pathlib import Path

from .document import Doc
from .markdown import render, split_front_matter
from .pdf import build_two_pass, to_pdf
from .theme import Theme

STARTERS = Path(__file__).parent / "starters"
DOC_TYPES = {"handbook": "handbook.md", "procedure": "procedure.md", "form": "form.md", "diagram": "diagram.md"}
COLORS = ("ink", "paper", "accent", "signal", "signal_tint", "muted", "rule", "band")
HEX = re.compile(r"^#?[0-9A-Fa-f]{6}$")


def load_theme(path):
    """Reads theme.toml. Colors may be written with or without '#'. Fails on an unknown key or a pairing
    under 4.5:1 contrast, naming it."""
    path = Path(path)
    data = tomllib.loads(path.read_text())
    allowed = {f.name for f in fields(Theme)} - {"font_files", "fonts_dir"}
    unknown = set(data) - allowed
    if unknown:
        raise ValueError(f"{path.name}: unknown key(s) {', '.join(sorted(unknown))}; allowed: {', '.join(sorted(allowed))}")
    for key in COLORS:
        if key in data:
            if not HEX.match(str(data[key])):
                raise ValueError(f"{path.name}: {key} should be a hex color like \"#1E5E4E\", not {data[key]!r}")
            data[key] = data[key].lstrip("#").upper()
    if "logo" in data:
        data["logo"] = (path.parent / data["logo"]).resolve()
    theme = Theme(**data)
    theme.check()
    return theme


def build_file(md_path, theme, out_dir):
    """Builds one Markdown file into out_dir as .docx and .pdf; returns the PDF path."""
    md_path, out_dir = Path(md_path), Path(out_dir)
    layout, spec, body = split_front_matter(md_path.read_text())
    landscape = layout.get("landscape", "").lower() in ("yes", "true")
    contents = layout.get("contents", "").lower() in ("yes", "true")

    def make(pages):
        d = Doc(theme, landscape=landscape, margins=0.6 if landscape else 0.9, pages=pages)
        d.title(layout.get("title", md_path.stem), layout.get("subtitle"), spec or None, size=24 if landscape else 28)
        render(d, body, base=md_path.parent, contents=contents)
        return d

    docx = out_dir / (md_path.stem + ".docx")
    if contents:
        return build_two_pass(make, docx)[0]
    return to_pdf(make({}).save(docx), theme.fonts_dir)


def build_dir(src, out=None):
    src = Path(src)
    out = Path(out or src / "out")
    out.mkdir(parents=True, exist_ok=True)
    theme = load_theme(src / "theme.toml")
    mds = sorted(src.glob("*.md"))
    if not mds:
        raise FileNotFoundError(f"no .md files in {src}")
    return [build_file(md, theme, out) for md in mds]


def check_accent(color):
    """Returns the accent without '#', or raises ValueError saying why it will not work."""
    if not HEX.match(color):
        raise ValueError(f"{color!r} is not a hex color like #1E5E4E")
    color = color.lstrip("#").upper()
    Theme(accent=color).check()
    return color


def init(folder, org=None, accent=None, docs=None, ask=None):
    """Writes theme.toml and starter documents into a new or empty folder. Anything not given is asked
    for with `ask` (input() from the command line); with ask=None, missing values are an error."""
    folder = Path(folder)
    if folder.exists() and any(folder.iterdir()):
        raise FileExistsError(f"{folder} is not empty; pick a new folder so nothing is overwritten")

    def need(value, prompt, check, default=None):
        while True:
            if value is None and ask is None:
                if default is None:
                    raise ValueError(f"missing: {prompt}")
                value = default
            if value is None:
                value = ask(f"{prompt}{f' [{default}]' if default else ''}: ").strip() or default
            try:
                return check(value)
            except ValueError as e:
                if ask is None:
                    raise
                print(f"  {e}")
                value = None

    def check_org(v):
        if not v or not v.strip():
            raise ValueError("the organization needs a name")
        if '"' in v:
            raise ValueError("leave double quotes out of the name")
        return v.strip()

    def check_docs(v):
        chosen = list(DOC_TYPES) if v.strip().lower() == "all" else [d.strip().lower() for d in v.split(",") if d.strip()]
        bad = [d for d in chosen if d not in DOC_TYPES]
        if bad or not chosen:
            raise ValueError(f"choose from {', '.join(DOC_TYPES)} (or all), not {', '.join(bad) or 'nothing'}")
        return chosen

    org = need(org, "Organization name", check_org)
    accent = need(accent, "Main color, as hex (headings, tabs, table headers)", check_accent, "#1E5E4E")
    docs = need(docs, f"Starter documents: {', '.join(DOC_TYPES)} or all", check_docs, "all")
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "theme.toml").write_text(
        f'# Brand settings for every document in this folder. Colors are hex.\n'
        f'org = "{org}"\naccent = "#{accent}"\n'
        f'# Optional: logo = "logo.png", signal = "#F2A900" (callouts), ink, paper, muted, rule, band\n')
    written = [folder / "theme.toml"]
    for d in docs:
        target = folder / DOC_TYPES[d]
        target.write_text((STARTERS / DOC_TYPES[d]).read_text().replace("{org}", org))
        written.append(target)
    return written
