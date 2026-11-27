"""Doc: a python-docx Document with the house style applied, built one block at a time.

    d = Doc(theme)
    d.title("Opening the shop", spec=[("Document", "SOP-01"), ("Revision", "3")])
    d.heading("Before you unlock")
    d.body("Check the **front door** first.")
    d.save("opening.docx")

Inline markup in any text: **bold** and *italic*. Parts (`new_part`) start a new page with a
thumb-index tab on the right edge; `contents()` lists every part and level-2 heading with page
numbers that `pdf.build_two_pass` fills in.
"""
import re
import shutil
import tempfile
from pathlib import Path

from docx import Document
from docx.enum.section import WD_ORIENT, WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING, WD_TAB_ALIGNMENT, WD_TAB_LEADER
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Emu, Inches, Pt, RGBColor

from . import figures

# Child order inside Word's property elements. Word refuses a file whose children are out of
# schema order, so every element this module adds goes through _put().
PPR = ("pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr suppressLineNumbers pBdr shd "
       "tabs suppressAutoHyphens kinsoku wordWrap overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi "
       "adjustRightInd snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc textDirection "
       "textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr sectPr pPrChange").split()
TCPR = "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection tcFitText vAlign hideMark".split()
TRPR = "cnfStyle divId gridBefore gridAfter wBefore wAfter cantSplit trHeight tblHeader tblCellSpacing jc hidden".split()
TBLPR = ("tblStyle tblpPr tblOverlap bidiVisual tblStyleRowBandSize tblStyleColBandSize tblW jc tblCellSpacing "
         "tblInd tblBorders shd tblLayout tblCellMar tblLook").split()
RPR = ("rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss imprint noProof snapToGrid "
       "vanish webHidden color spacing w kern position sz szCs highlight u effect bdr shd fitText vertAlign").split()

INLINE = re.compile(r"(\*\*[^*]+\*\*|\*[^*]+\*)")
SIDES = ("top", "left", "bottom", "right")


def _put(parent, tag, attrs=None, order=PPR):
    """Adds (or replaces) w:<tag> under parent at its schema position; returns it."""
    for old in parent.findall(qn("w:" + tag)):
        parent.remove(old)
    el = parent.makeelement(qn("w:" + tag), {qn(k): v for k, v in (attrs or {}).items()})
    later = set(order[order.index(tag) + 1:])
    for child in parent:
        if isinstance(child.tag, str) and child.tag.split("}")[-1] in later:
            child.addprevious(el)
            return el
    parent.append(el)
    return el


def _borders(parent, tag, sides, order, color, sz=4, val="single"):
    box = _put(parent, tag, order=order)
    for s in sides:
        box.append(box.makeelement(qn("w:" + s), {qn("w:val"): val, qn("w:sz"): str(sz),
                                                   qn("w:space"): "0", qn("w:color"): color}))
    return box


def shade(cell, hex_color):
    _put(cell._tc.get_or_add_tcPr(), "shd", {"w:val": "clear", "w:color": "auto", "w:fill": hex_color}, TCPR)


def cell_margins(cell, top=50, bottom=50, left=90, right=90):
    mar = _put(cell._tc.get_or_add_tcPr(), "tcMar", order=TCPR)
    for side, v in zip(SIDES, (top, left, bottom, right)):
        mar.append(mar.makeelement(qn("w:" + side), {qn("w:w"): str(v), qn("w:type"): "dxa"}))


def row_rules(row, cant_split=True, header=False, height=None):
    trPr = row._tr.get_or_add_trPr()
    if cant_split:
        _put(trPr, "cantSplit", order=TRPR)
    if height:
        _put(trPr, "trHeight", {"w:val": str(int(height * 1440)), "w:hRule": "atLeast"}, TRPR)
    if header:
        _put(trPr, "tblHeader", order=TRPR)


class Doc:
    def __init__(self, theme, landscape=False, margins=0.9, pages=None):
        self.t = theme
        self.doc = Document()
        self.pages = pages or {}          # bookmark -> page number, from the first pass
        self.toc = []                     # (bookmark, text, level, part number)
        self.parts = []                   # (number, short label)
        self.label = ""
        self._contents_anchor = None
        self._contents_section = None
        self._ids = 900
        self.tmp = Path(tempfile.mkdtemp(prefix="dbk_"))
        st = self.doc.styles["Normal"]
        st.font.name, st.font.size, st.font.color.rgb = theme.body_font, Pt(10.5), self.rgb(theme.ink)
        rf = st.element.get_or_add_rPr().get_or_add_rFonts()
        for k in ("w:eastAsia", "w:cs"):
            rf.set(qn(k), theme.body_font)
        st.paragraph_format.space_after = Pt(6)
        st.paragraph_format.line_spacing = 1.12
        sec = self.doc.sections[0]
        if landscape:
            sec.orientation = WD_ORIENT.LANDSCAPE
            sec.page_width, sec.page_height = Inches(11), Inches(8.5)
        else:
            sec.page_width, sec.page_height = Inches(8.5), Inches(11)
        sec.left_margin = sec.right_margin = sec.top_margin = Inches(margins)
        sec.bottom_margin = Inches(margins)
        cp = self.doc.core_properties
        # python-docx's template says "python-docx"; stamp the organization, never the login
        cp.author = cp.last_modified_by = theme.org
        cp.comments = cp.keywords = cp.subject = cp.category = ""
        cp.revision = 1

    # ------------------------------------------------------------------ small helpers
    @staticmethod
    def rgb(hex_color):
        return RGBColor.from_string(hex_color)

    @property
    def text_width(self):
        s = self.doc.sections[-1]
        return (s.page_width - s.left_margin - s.right_margin) / 914400

    def run(self, p, text, size=10.5, font=None, color=None, bold=False, italic=False):
        r = p.add_run(text)
        r.font.name = font or self.t.body_font
        r.font.size = Pt(size)
        r.font.bold, r.font.italic = bold, italic
        r.font.color.rgb = self.rgb(color or self.t.ink)
        return r

    def runs(self, p, text, size=10.5, color=None, italic=False):
        """Adds text with **bold** and *italic* spans."""
        for part in INLINE.split(text):
            if part.startswith("**") and part.endswith("**"):
                self.run(p, part[2:-2], size, font=self.t.strong_font, color=color, italic=italic)
            elif len(part) > 2 and part.startswith("*") and part.endswith("*"):
                self.run(p, part[1:-1], size, color=color, italic=True)
            elif part:
                self.run(p, part, size, color=color, italic=italic)

    def para(self, space_before=0, space_after=6, align=None, keep=False):
        p = self.doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before, pf.space_after = Pt(space_before), Pt(space_after)
        pf.keep_with_next = keep
        if align:
            p.alignment = align
        return p

    @staticmethod
    def picture(p, path, **size):
        """An inline picture with zero wrap distance: python-docx leaves distL/distR out, and LibreOffice
        then pads the picture 0.125 in from the margin."""
        p.add_run().add_picture(str(path), **size)
        inline = p.runs[-1]._r.find(".//" + qn("wp:inline"))
        for side in ("distT", "distB", "distL", "distR"):
            inline.set(side, "0")

    def bookmark(self, p, name):
        self._ids += 1
        p._p.insert(0, p._p.makeelement(qn("w:bookmarkStart"), {qn("w:id"): str(self._ids), qn("w:name"): name}))
        p._p.append(p._p.makeelement(qn("w:bookmarkEnd"), {qn("w:id"): str(self._ids)}))

    def field(self, p, instr, cached, size=8.5, color=None):
        """A Word field (PAGE, NUMPAGES, PAGEREF ...) showing `cached` until Word or LibreOffice updates it."""
        def fld(kind):
            r = self.run(p, "", size, color=color)
            r._r.append(r._r.makeelement(qn("w:fldChar"), {qn("w:fldCharType"): kind}))
        fld("begin")
        r = self.run(p, "", size, color=color)
        it = r._r.makeelement(qn("w:instrText"), {qn("xml:space"): "preserve"})
        it.text = f" {instr} "
        r._r.append(it)
        fld("separate")
        self.run(p, str(cached), size, color=color)
        fld("end")

    def rule(self, color=None, sz=12, space_after=8):
        p = self.para(space_after=space_after)
        _borders(p._p.get_or_add_pPr(), "pBdr", ["bottom"], PPR, color or self.t.accent, sz)
        return p

    # ------------------------------------------------------------------ page furniture
    def footer(self, section=None):
        """Organization and document on the left, Page X of Y on the right."""
        s = section or self.doc.sections[0]
        p = s.footer.paragraphs[0]
        p.text = ""
        p.style = self.doc.styles["Normal"]   # the template's Footer style brings its own tab stops
        p.paragraph_format.space_after = Pt(0)
        width = (s.page_width - s.left_margin - s.right_margin)
        p.paragraph_format.tab_stops.add_tab_stop(Emu(width), WD_TAB_ALIGNMENT.RIGHT)
        _borders(p._p.get_or_add_pPr(), "pBdr", ["top"], PPR, self.t.rule, 6)
        m = self.t.muted
        self.run(p, self.t.org, 8.5, font=self.t.strong_font, color=m)
        self.run(p, f"   {self.label}\tPage ", 8.5, color=m)
        self.field(p, "PAGE", 1, color=m)
        self.run(p, " of ", 8.5, color=m)
        self.field(p, "NUMPAGES", 1, color=m)

    def _float_picture(self, paragraph, path, w, h, x, y):
        """Adds a picture anchored to the page at (x, y) inches, in front of the text, not wrapping it."""
        run = paragraph.add_run()
        run.add_picture(str(path), width=Inches(w), height=Inches(h))
        inline = run._r.find(".//" + qn("wp:inline"))
        self._ids += 1
        anchor = parse_xml(
            f'<wp:anchor {nsdecls("wp")} distT="0" distB="0" distL="0" distR="0" simplePos="0" '
            f'relativeHeight="{self._ids}" behindDoc="0" locked="1" layoutInCell="1" allowOverlap="1">'
            f'<wp:simplePos x="0" y="0"/>'
            f'<wp:positionH relativeFrom="page"><wp:posOffset>{int(Inches(x))}</wp:posOffset></wp:positionH>'
            f'<wp:positionV relativeFrom="page"><wp:posOffset>{int(Inches(y))}</wp:posOffset></wp:positionV>'
            f'</wp:anchor>')
        anchor.append(inline.find(qn("wp:extent")))
        anchor.append(parse_xml(f'<wp:effectExtent {nsdecls("wp")} l="0" t="0" r="0" b="0"/>'))
        anchor.append(parse_xml(f'<wp:wrapNone {nsdecls("wp")}/>'))
        doc_pr = inline.find(qn("wp:docPr"))
        doc_pr.set("id", str(self._ids))
        for tag in ("wp:docPr", "wp:cNvGraphicFramePr", "a:graphic"):
            anchor.append(inline.find(qn(tag)))
        inline.getparent().replace(inline, anchor)

    TAB_W, TAB_H, TAB_GAP, TAB_TOP = 0.5, 1.35, 0.08, 1.5

    def _tabs(self, section, numbers):
        # add_section() copies the previous header reference forward; relink then unlink for a fresh header
        section.header.is_linked_to_previous = True
        section.header.is_linked_to_previous = False
        p = section.header.paragraphs[0]
        p.text = ""
        page_w = section.page_width / 914400
        for number, label in self.parts:
            if number not in numbers:
                continue
            png = figures.thumb_tab(self.t, self.tmp / f"tab_{number}.png", number, label, self.TAB_W, self.TAB_H)
            y = self.TAB_TOP + (number - 1) * (self.TAB_H + self.TAB_GAP)
            self._float_picture(p, png, self.TAB_W, self.TAB_H, page_w - self.TAB_W, y)

    # ------------------------------------------------------------------ blocks
    def title(self, title, subtitle=None, spec=None, size=28):
        """Organization line, the title, an optional subtitle and the spec strip; sets the footer."""
        self.label = title
        if self.t.logo:
            self.picture(self.para(space_after=4), self.t.logo, height=Inches(0.55))
        self.run(self.para(space_after=0), self.t.org, 11, font=self.t.display_font, color=self.t.accent)
        p = self.para(space_after=2 if subtitle else 8)
        p.paragraph_format.line_spacing = 1.0
        self.run(p, title, size, font=self.t.display_font)
        if subtitle:
            self.run(self.para(space_after=8), subtitle, 12, italic=True)
        if spec:
            self.spec_strip(spec)
        self.footer()

    def spec_strip(self, items):
        """The facts a reader checks first (document number, revision, owner, date), in one ruled strip."""
        t = self.doc.add_table(rows=2, cols=len(items))
        t.alignment = WD_TABLE_ALIGNMENT.LEFT
        tblPr = t._tbl.tblPr
        box = _put(tblPr, "tblBorders", order=TBLPR)
        for side, sz, color in (("top", 18, self.t.accent), ("bottom", 6, self.t.rule), ("insideV", 6, self.t.rule)):
            box.append(box.makeelement(qn("w:" + side), {qn("w:val"): "single", qn("w:sz"): str(sz),
                                                          qn("w:space"): "0", qn("w:color"): color}))
        for i, (label, value) in enumerate(items):
            for r, (text, size, font, color) in enumerate(((label, 8, None, self.t.muted),
                                                           (value, 10.5, self.t.strong_font, None))):
                c = t.rows[r].cells[i]
                cell_margins(c, top=60 if r == 0 else 0, bottom=0 if r == 0 else 70)
                c.paragraphs[0].paragraph_format.space_after = Pt(0)
                self.run(c.paragraphs[0], text, size, font=font, color=color)
        self.para(space_after=6)
        return t

    def heading(self, text, level=1, contents=True, page_break=False):
        sizes = {1: (18, self.t.display_font, self.t.accent, 14),
                 2: (13, self.t.strong_font, self.t.ink, 12),
                 3: (11, self.t.strong_font, self.t.ink, 8)}
        size, font, color, before = sizes[level]
        p = self.para(space_before=before, space_after=4, keep=True)
        p.paragraph_format.page_break_before = page_break
        self.run(p, text, size, font=font, color=color)
        if contents and level <= 2:
            bm = f"h{len(self.toc) + 1}"
            self.bookmark(p, bm)
            self.toc.append((bm, text, level, self.parts[-1][0] if self.parts else None))
        return p

    def body(self, text, italic=False, size=10.5):
        p = self.para()
        self.runs(p, text, size, italic=italic)
        return p

    def lead(self, label, text):
        """A paragraph that opens with a short label in the strong face."""
        p = self.para()
        self.run(p, label + " ", font=self.t.strong_font, color=self.t.accent)
        self.runs(p, text)
        return p

    def bullets(self, items, numbered=False):
        for i, item in enumerate(items, 1):
            p = self.para(space_after=3)
            pf = p.paragraph_format
            pf.left_indent, pf.first_line_indent = Inches(0.3), Inches(-0.3)
            pf.tab_stops.add_tab_stop(Inches(0.3))
            if numbered:
                self.run(p, f"{i}.\t", font=self.t.strong_font, color=self.t.accent)
            else:
                self.run(p, "•\t", color=self.t.accent)
            self.runs(p, item)

    def callout(self, label, text, warning=False):
        """A tinted box with a thick bar on the left: amber for a warning, accent for a note."""
        p = self.para(space_before=6, space_after=10)
        pPr = p._p.get_or_add_pPr()
        bar = self.t.signal if warning else self.t.accent
        fill = self.t.signal_tint if warning else self.t.band
        box = _put(pPr, "pBdr")
        for side in ("top", "left", "bottom", "right"):
            box.append(box.makeelement(qn("w:" + side), {
                qn("w:val"): "single", qn("w:sz"): "36" if side == "left" else "4",
                qn("w:space"): "6" if side == "left" else "4",
                qn("w:color"): bar if side == "left" else fill}))
        _put(pPr, "shd", {"w:val": "clear", "w:color": "auto", "w:fill": fill})
        p.paragraph_format.left_indent = Inches(0.12)
        p.paragraph_format.right_indent = Inches(0.08)
        p.paragraph_format.keep_together = True
        self.run(p, label + "  ", font=self.t.strong_font)
        self.runs(p, text)
        return p

    def table(self, headers, rows, widths=None, size=9.5):
        """A data table: accent header that repeats on each page, zebra rows, rows that never split."""
        widths = widths or self.col_widths(headers, rows)
        t = self.doc.add_table(rows=1, cols=len(headers))
        t.alignment = WD_TABLE_ALIGNMENT.LEFT
        t.autofit = False
        _borders(t._tbl.tblPr, "tblBorders", ("bottom", "insideH"), TBLPR, self.t.rule, 4)
        row_rules(t.rows[0], header=True)
        for n, row in enumerate([headers] + list(rows)):
            tr = t.rows[0] if n == 0 else t.add_row()
            if n:
                row_rules(tr)
            for i, w in enumerate(widths):
                c = tr.cells[i]
                c.width = Inches(w)
                cell_margins(c)
                if n == 0:
                    shade(c, self.t.accent)
                elif n % 2 == 0:
                    shade(c, self.t.band)
                c.paragraphs[0].paragraph_format.space_after = Pt(0)
                text = row[i] if i < len(row) else ""
                if n == 0:
                    self.run(c.paragraphs[0], text, size, font=self.t.strong_font, color=self.t.paper)
                else:
                    self.runs(c.paragraphs[0], text, size)
        for i, w in enumerate(widths):
            t.columns[i].width = Inches(w)
        self.para(space_after=4)
        return t

    def col_widths(self, headers, rows):
        """Column widths from the longest text in each column, damped so no column starves."""
        weights = []
        for i, h in enumerate(headers):
            longest = max([len(h)] + [len(re.sub(r"\*", "", r[i])) for r in rows if i < len(r)])
            weights.append(min(max(longest, 8), 70) ** 0.75)
        total = sum(weights)
        return [self.text_width * w / total for w in weights]

    def _write_lines(self, labels, widths, below):
        """One row of write-on lines. Each line is its cell paragraph's bottom border, indented on the
        right, so neighbouring lines stay apart (a cell border would run on into the next cell)."""
        t = self.doc.add_table(rows=1, cols=len(labels))
        t.autofit = False
        for i, (label, w) in enumerate(zip(labels, widths)):
            c = t.rows[0].cells[i]
            c.width = Inches(w)
            cell_margins(c, top=0, bottom=0, left=0, right=0)
            line = c.paragraphs[0]
            line.paragraph_format.right_indent = Inches(0.25)
            line.paragraph_format.space_after = Pt(0)
            if below:   # signature: room to sign, the line, then the label under it
                line.paragraph_format.space_before = Pt(26)
                self.run(line, "\u00a0", 8)
                self.run(c.add_paragraph(), label, 8, color=self.t.muted)
            else:       # field: the label, then room to write above the line
                self.run(line, label, 8, color=self.t.muted)
            _borders(line._p.get_or_add_pPr(), "pBdr", ["bottom"], PPR, self.t.ink, 6)
            if not below:
                line._p.pPr.find(qn("w:pBdr"))[0].set(qn("w:space"), "18")
        for i, w in enumerate(widths):
            t.columns[i].width = Inches(w)
        self.para(space_after=4)
        return t

    def fields(self, labels):
        """A row of fill-in fields: a small label over a line to write on."""
        return self._write_lines(labels, [self.text_width / len(labels)] * len(labels), below=False)

    def grid(self, columns, rows=10, height=0.38, size=9):
        """A blank ruled log: columns is [(heading, width in inches)]; widths scale to the text width."""
        scale = self.text_width / sum(w for _h, w in columns)
        t = self.doc.add_table(rows=1, cols=len(columns))
        t.autofit = False
        _borders(t._tbl.tblPr, "tblBorders", ("top", "left", "bottom", "right", "insideH", "insideV"),
                 TBLPR, self.t.ink, 4)
        row_rules(t.rows[0], header=True)
        for n in range(rows + 1):
            tr = t.rows[0] if n == 0 else t.add_row()
            if n:
                row_rules(tr, height=height)
            for i, (head, w) in enumerate(columns):
                c = tr.cells[i]
                c.width = Inches(w * scale)
                cell_margins(c, top=40, bottom=40, left=60, right=60)
                c.paragraphs[0].paragraph_format.space_after = Pt(0)
                if n == 0:
                    shade(c, self.t.accent)
                    self.run(c.paragraphs[0], head, size, font=self.t.strong_font, color=self.t.paper)
        for i, (_h, w) in enumerate(columns):
            t.columns[i].width = Inches(w * scale)
        self.para(space_after=4)
        return t

    def checkboxes(self, caption, options, size=10.5):
        """A line of tick boxes. The box is a bordered run of spaces, so it needs no symbol font."""
        p = self.para(space_before=4)
        self.run(p, caption + "   ", size, font=self.t.strong_font)
        for opt in options:
            r = self.run(p, "    ", size)
            _put(r._r.get_or_add_rPr(), "bdr", {"w:val": "single", "w:sz": "8", "w:space": "0",
                                                "w:color": self.t.ink}, RPR)
            self.run(p, f" {opt}      ", size)
        return p

    def signature(self, labels):
        """Signature lines with what goes there written under each; the first, for the signature, is longest."""
        rest = (self.text_width - 3.6) / max(len(labels) - 1, 1)
        return self._write_lines(labels, [3.6] + [min(rest, 2.0)] * (len(labels) - 1), below=True)

    def figure(self, path, caption=None, width=None):
        p = self.para(space_before=6, space_after=2 if caption else 10, keep=bool(caption))
        self.picture(p, path, width=Inches(width or self.text_width))
        if caption:
            self.run(self.para(space_after=10), caption, 9, italic=True, color=self.t.muted)

    def page_break(self):
        self.doc.add_page_break()

    # ------------------------------------------------------------------ parts and contents
    def new_part(self, number, name, short=None):
        """Starts part `number` on a new page, with its thumb tab and a level-1 heading."""
        self.parts.append((number, short or name))
        sec = self.doc.add_section(WD_SECTION.NEW_PAGE)
        self._tabs(sec, {number})
        return self.heading(name, level=1)

    def contents(self, heading="Contents"):
        """Starts the contents page. Entries are written at save time, once every part is known."""
        self.doc.add_section(WD_SECTION.NEW_PAGE)
        # Section objects wrap the body's last sectPr, which moves on; keep the index instead
        self._contents_section = len(self.doc.sections) - 1
        self.heading(heading, level=1, contents=False)
        self._contents_anchor = self.para(space_after=0)

    def _write_contents(self):
        self._tabs(self.doc.sections[self._contents_section], {n for n, _l in self.parts})
        width = Emu(int(Inches(self.text_width - self.TAB_W)))
        at = self._contents_anchor._p
        for bm, text, level, part in self.toc:
            p = self.para(space_before=10 if level == 1 else 0, space_after=4 if level == 1 else 2)
            pf = p.paragraph_format
            pf.tab_stops.add_tab_stop(width, WD_TAB_ALIGNMENT.RIGHT, WD_TAB_LEADER.DOTS)
            if level == 1:
                self.run(p, f"{part}   {text}\t", 12, font=self.t.display_font, color=self.t.accent)
                self.field(p, f"PAGEREF {bm} \\h", self.pages.get(bm, 0), size=12, color=self.t.accent)
            else:
                pf.left_indent = Inches(0.32)
                self.run(p, text + "\t", 10.5)
                self.field(p, f"PAGEREF {bm} \\h", self.pages.get(bm, 0), size=10.5)
            at.addnext(p._p)
            at = p._p

    def find_pages(self, page_texts, heading="Contents"):
        """Page of each contents entry in a rendering of this document: the first page after the
        contents page holding a line that is exactly the heading's text."""
        norm = lambda s: re.sub(r"\s+", " ", s).strip()
        lines = [[norm(l) for l in pg.split("\n")] for pg in page_texts]
        start = next((i for i, pg in enumerate(lines) if heading in pg), -1)
        found = {}
        for bm, text, _level, _part in self.toc:
            for i in range(start + 1, len(lines)):
                if norm(text) in lines[i]:
                    found[bm] = i + 1
                    break
        return found

    def save(self, path):
        if self._contents_anchor is not None:
            self._write_contents()
        for s in self.doc.sections[1:]:
            s.footer.is_linked_to_previous = True
        last = self.doc.paragraphs[-1]
        if not last.text and last._p.getnext() is not None and last._p.getnext().tag == qn("w:sectPr"):
            # Word needs a paragraph after a final table; shrink it so it cannot push a blank page
            pf = last.paragraph_format
            pf.space_before = pf.space_after = Pt(0)
            pf.line_spacing, pf.line_spacing_rule = Pt(1), WD_LINE_SPACING.EXACTLY
            rpr = _put(last._p.get_or_add_pPr(), "rPr")
            rpr.append(rpr.makeelement(qn("w:sz"), {qn("w:val"): "2"}))
        self.doc.core_properties.title = self.label
        self.doc.save(str(path))
        shutil.rmtree(self.tmp, ignore_errors=True)   # figures and tabs are inside the .docx now
        return Path(path)
