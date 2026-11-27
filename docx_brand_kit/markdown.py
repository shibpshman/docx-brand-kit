"""Turns a Markdown file into a Doc. The input is plain text with a small, predictable syntax:

    ---                      front matter. Lowercase keys set the layout: title, subtitle,
    title: Closing up        contents (yes: a contents page before the first part), landscape (yes).
    Document: SOP-02         Any other key, with its value, goes in the spec strip under the title.
    ---
    # Part name {Tab}        a new part: new page, thumb tab labelled Tab, contents entry
    ## Heading               a heading listed in the contents
    ### Heading              a minor heading
    > [!note] Label          a callout; [!warning] makes it amber. Following "> " lines are its text
    ![Caption](file.png)     a picture, path relative to the Markdown file
    | a | b |                a table (the second row is the |---| separator)
    1. / -                   numbered and bulleted lists
    ```flow                  a swimlane diagram, one step per line as "Lane: what happens".
    ```form                  write-on fields, a ruled log, tick boxes and signature lines.
    <!-- note -->            a comment, left out of the document (may span lines)
    anything else            a paragraph; **bold** and *italic* work everywhere

A flow block:

    ```flow
    records: Sign-in sheet          lanes that are records or systems rather than people (optional)
    caption: How a visit goes       caption under the figure (optional)
    Sign-in sheet: The visitor writes their name.
    Volunteer: Shows them where to start.
    ```

A form block (lines are drawn in order; a grid column may end in a width weight like "(2)"):

    ```form
    fields: Date | Shift lead | People on shift
    grid: Name (2) | Phone | Time in | Time out
    rows: 10
    tick: At closing | Lights off | Door locked
    sign: Shift lead signature | Date
    ```
"""
import re
from pathlib import Path

from . import figures

PART = re.compile(r"^# (.+?)(?:\s*\{(.+)\})?$")
LAYOUT = {"title", "subtitle", "contents", "landscape"}


def split_front_matter(md):
    """Returns (layout dict, spec list of (label, value), body text)."""
    md = md.replace("\r\n", "\n")
    layout, spec = {}, []
    if md.startswith("---\n"):
        head, _, md = md[4:].partition("\n---\n")
        for ln in head.split("\n"):
            if not ln.strip():
                continue
            key, sep, value = ln.partition(":")
            if not sep:
                raise ValueError(f"front matter line needs 'key: value': {ln!r}")
            key, value = key.strip(), value.strip()
            if key in LAYOUT:
                layout[key] = value
            else:
                spec.append((key, value))
    return layout, spec, md


def parse(md):
    """Returns the body's blocks as (kind, ...) tuples in document order."""
    lines = md.replace("\r\n", "\n").split("\n")
    blocks, i = [], 0
    starts = re.compile(r"^(#|>|\||- |\d+\. |!\[|```|<!--)")
    while i < len(lines):
        ln = lines[i]
        if not ln.strip():
            i += 1
        elif ln.strip().startswith("<!--"):   # a comment, for notes that should not print
            while i < len(lines) and "-->" not in lines[i]:
                i += 1
            i += 1
        elif ln.startswith("```"):
            lang, body = ln[3:].strip(), []
            i += 1
            while i < len(lines) and not lines[i].startswith("```"):
                body.append(lines[i])
                i += 1
            if i == len(lines):
                raise ValueError(f"```{lang} block is never closed")
            blocks.append(("fence", lang, [b for b in body if b.strip()]))
            i += 1
        elif PART.match(ln):
            m = PART.match(ln)
            blocks.append(("part", m.group(1).strip(), m.group(2)))
            i += 1
        elif ln.startswith("### "):
            blocks.append(("h3", ln[4:].strip()))
            i += 1
        elif ln.startswith("## "):
            blocks.append(("h2", ln[3:].strip()))
            i += 1
        elif ln.startswith(">"):
            chunk = []
            while i < len(lines) and lines[i].startswith(">"):
                chunk.append(lines[i][1:].strip())
                i += 1
            m = re.match(r"\[!(\w+)\]\s*(.*)", chunk[0])
            kind, label = (m.group(1).lower(), m.group(2)) if m else ("note", "")
            body = chunk[1:] if m else chunk
            blocks.append(("callout", kind, label, " ".join(c for c in body if c)))
        elif ln.startswith("!["):
            m = re.match(r"!\[(.*)\]\((.+)\)", ln)
            if not m:
                raise ValueError(f"unreadable picture line: {ln!r}")
            blocks.append(("figure", m.group(1), m.group(2)))
            i += 1
        elif ln.startswith("|"):
            rows = []
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip().strip("|").split("|")])
                i += 1
            blocks.append(("table", rows[0], rows[2:]))
        elif re.match(r"^\d+\. ", ln) or ln.startswith("- "):
            numbered = not ln.startswith("- ")
            pat = r"^\d+\. " if numbered else r"^- "
            items = []
            while i < len(lines) and re.match(pat, lines[i]):
                items.append(re.sub(pat, "", lines[i]))
                i += 1
            blocks.append(("numbered" if numbered else "bullets", items))
        else:
            para = [ln.strip()]
            i += 1
            while i < len(lines) and lines[i].strip() and not starts.match(lines[i]):
                para.append(lines[i].strip())
                i += 1
            blocks.append(("para", " ".join(para)))
    return blocks


def _pairs(lines, what):
    out = []
    for ln in lines:
        key, sep, value = ln.partition(":")
        if not sep:
            raise ValueError(f"{what} line needs 'name: text': {ln!r}")
        out.append((key.strip(), value.strip()))
    return out


def parse_flow(lines):
    """Returns (lanes [(name, kind)], steps [(lane, text)], caption). Lanes appear in order of first use."""
    kinds, steps, caption = {}, [], None
    for key, value in _pairs(lines, "flow"):
        if key in ("records", "systems"):
            for name in value.split(","):
                kinds[name.strip()] = key[:-1]
        elif key == "caption":
            caption = value
        else:
            steps.append((key, value))
    if not steps:
        raise ValueError("a flow block needs at least one 'Lane: step' line")
    lanes = list(dict.fromkeys(lane for lane, _t in steps))
    unused = set(kinds) - set(lanes)
    if unused:
        raise ValueError(f"flow names lanes with no steps: {', '.join(sorted(unused))}")
    return [(lane, kinds.get(lane, "person")) for lane in lanes], steps, caption


def parse_form(lines):
    """Returns the form's parts in order as (kind, items); grid items are (heading, weight)."""
    parts, rows = [], None
    for key, value in _pairs(lines, "form"):
        items = [v.strip() for v in value.split("|")]
        if key == "rows":
            rows = int(value)
        elif key == "grid":
            cols = []
            for item in items:
                m = re.match(r"(.+?)\s*\((\d+(?:\.\d+)?)\)$", item)
                cols.append((m.group(1), float(m.group(2))) if m else (item, 1.0))
            parts.append(("grid", cols))
        elif key in ("fields", "tick", "sign"):
            parts.append((key, items))
        else:
            raise ValueError(f"unknown form line {key!r}: use fields, grid, rows, tick or sign")
    return parts, rows or 10


def render(doc, md, base=Path("."), contents=False):
    """Adds every block of `md` to `doc`. With contents=True, the contents page goes before the first part."""
    part = 0
    for n, b in enumerate(parse(md)):
        kind = b[0]
        if kind == "part":
            if contents and part == 0:
                doc.contents()
            part += 1
            doc.new_part(part, b[1], b[2])
        elif kind == "h2":
            doc.heading(b[1], level=2)
        elif kind == "h3":
            doc.heading(b[1], level=3)
        elif kind == "callout":
            doc.callout(b[2], b[3], warning=b[1] == "warning")
        elif kind == "figure":
            path = Path(base) / b[2]
            if not path.exists():
                raise FileNotFoundError(f"picture not found: {path}")
            doc.figure(path, b[1] or None)
        elif kind == "table":
            doc.table(b[1], b[2])
        elif kind in ("numbered", "bullets"):
            doc.bullets(b[1], numbered=kind == "numbered")
        elif kind == "fence" and b[1] == "flow":
            lanes, steps, caption = parse_flow(b[2])
            w = doc.text_width
            png = figures.lane_flow(doc.t, doc.tmp / f"flow_{n}.png", lanes, steps, width=w,
                                    pt=10 if w > 8 else 9, label_w=1.15 if w > 8 else 0.95)
            doc.figure(png, caption)
        elif kind == "fence" and b[1] == "form":
            form, rows = parse_form(b[2])
            for what, items in form:
                if what == "fields":
                    doc.fields(items)
                elif what == "grid":
                    doc.grid(items, rows=rows)
                elif what == "tick":
                    doc.checkboxes(items[0], items[1:])
                else:
                    doc.signature(items)
        elif kind == "fence":
            raise ValueError(f"unknown block ```{b[1]}: use flow or form")
        else:
            doc.body(b[1])
    if contents and part == 0:
        raise ValueError("contents: yes needs at least one '# Part' heading")
