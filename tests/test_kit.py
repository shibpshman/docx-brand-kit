"""Self-check: python -m unittest discover -v tests

The quick tests need only python-docx and Pillow. The sample-build test also needs LibreOffice and
poppler-utils (pdftotext, pdffonts, pdfinfo) and is skipped without them.
"""
import getpass
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from docx import Document  # noqa: E402
from PIL import Image  # noqa: E402

from docx_brand_kit import (Doc, FitError, Theme, build_dir, init, lane_flow, load_theme, page_texts, parse,  # noqa: E402
                            parse_flow, parse_form, split_front_matter, thumb_tab)

DASHES = (chr(0x2014), "--")   # house style: no em dashes, typed or approximated


class Quick(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def test_contrast_is_computed_and_enforced(self):
        ratios = dict(Theme().check())
        self.assertGreater(ratios["headings on paper"], 7)
        with self.assertRaises(ValueError):
            Theme(accent="9FC9BC").check()   # a pale green fails as a heading color

    def test_text_that_cannot_fit_stops_the_build(self):
        with self.assertRaises(FitError):
            lane_flow(Theme(), self.tmp / "f.png", [("A", "person")],
                      [("A", "Unbreakablewordthatisfartoowideforanycolumn")] * 6, width=3)
        with self.assertRaises(FitError):
            thumb_tab(Theme(), self.tmp / "t.png", 1, "A label far too long to stand on one tab")

    def test_steps_must_name_a_lane(self):
        with self.assertRaises(ValueError):
            lane_flow(Theme(), self.tmp / "f.png", [("A", "person")], [("B", "step")])

    def test_markdown_blocks(self):
        md = ("# First part {Short}\n\n## Heading\n\nOne\nparagraph.\n\n- a\n- b\n\n1. x\n2. y\n\n"
              "> [!warning] Careful\n> Text here.\n\n| h1 | h2 |\n|---|---|\n| a | b |\n\n![Cap](fig)\n")
        blocks = parse(md)
        self.assertEqual([b[0] for b in blocks],
                         ["part", "h2", "para", "bullets", "numbered", "callout", "table", "figure"])
        self.assertEqual(blocks[0], ("part", "First part", "Short"))
        self.assertEqual(blocks[2], ("para", "One paragraph."))
        self.assertEqual(blocks[5], ("callout", "warning", "Careful", "Text here."))
        self.assertEqual(blocks[6], ("table", ["h1", "h2"], [["a", "b"]]))

    def test_front_matter_comments_and_fences(self):
        md = ("---\ntitle: Closing\nlandscape: yes\nDocument: SOP-2\nIn effect from: May 1\n---\n"
              "<!-- a note\nover two lines -->\nText.\n\n```flow\nrecords: Log\nLog: Signed in.\nHelper: Helps.\n```\n")
        layout, spec, body = split_front_matter(md)
        self.assertEqual(layout, {"title": "Closing", "landscape": "yes"})
        self.assertEqual(spec, [("Document", "SOP-2"), ("In effect from", "May 1")])
        blocks = parse(body)
        self.assertEqual([b[0] for b in blocks], ["para", "fence"])
        lanes, steps, caption = parse_flow(blocks[1][2])
        self.assertEqual(lanes, [("Log", "record"), ("Helper", "person")])
        self.assertEqual(len(steps), 2)
        self.assertIsNone(caption)
        with self.assertRaises(ValueError):
            parse_flow(["records: Ghost", "A: step"])   # a declared lane with no steps is a typo
        with self.assertRaises(ValueError):
            parse("```flow\nA: never closed\n")

    def test_form_block(self):
        form, rows = parse_form(["fields: Date | Lead", "grid: Name (2) | Phone", "rows: 7",
                                 "tick: At closing | Lights off", "sign: Signature | Date"])
        self.assertEqual(rows, 7)
        self.assertEqual(form[1], ("grid", [("Name", 2.0), ("Phone", 1.0)]))
        self.assertEqual([k for k, _ in form], ["fields", "grid", "tick", "sign"])
        with self.assertRaises(ValueError):
            parse_form(["colour: blue"])

    def test_init_and_theme_file(self):
        folder = self.tmp / "docs"
        written = init(folder, org="Example Club", accent="#2B4C7E", docs="procedure,form")
        self.assertEqual([p.name for p in written], ["theme.toml", "procedure.md", "form.md"])
        self.assertEqual(load_theme(folder / "theme.toml").org, "Example Club")
        self.assertNotIn("{org}", (folder / "procedure.md").read_text())
        with self.assertRaises(FileExistsError):
            init(folder, org="Again", accent="#2B4C7E", docs="all")   # never writes over a folder
        with self.assertRaises(ValueError):
            init(self.tmp / "pale", org="X", accent="#9FC9BC", docs="all")
        with self.assertRaises(ValueError):
            init(self.tmp / "odd", org="X", accent="#2B4C7E", docs="pamphlet")
        Image.new("RGB", (200, 80), "#2B4C7E").save(folder / "logo.png")
        with open(folder / "theme.toml", "a") as f:
            f.write('logo = "logo.png"\n')
        d = Doc(load_theme(folder / "theme.toml"))
        d.title("With a logo")
        with zipfile.ZipFile(d.save(self.tmp / "logo.docx")) as z:
            self.assertEqual(len([n for n in z.namelist() if n.startswith("word/media/")]), 1)
        bad = self.tmp / "bad.toml"
        bad.write_text('org = "X"\ncolour = "#000000"\n')
        with self.assertRaises(ValueError):
            load_theme(bad)


TOOLS = all(shutil.which(t) for t in ("soffice", "pdftotext", "pdffonts", "pdfinfo"))


@unittest.skipUnless(TOOLS, "needs LibreOffice and poppler-utils")
class Samples(unittest.TestCase):
    """Builds the bike shop example and every starter the wizard writes, from Markdown, and checks the PDFs."""
    @classmethod
    def setUpClass(cls):
        cls.tmp = Path(tempfile.mkdtemp())
        example = ROOT / "examples" / "bike_kitchen"
        cls.org = load_theme(example / "theme.toml").org
        pdfs = build_dir(example, cls.tmp)
        init(cls.tmp / "starter", org="Example Club", accent="#2B4C7E", docs="all")
        pdfs += build_dir(cls.tmp / "starter", cls.tmp)   # same output folder, so every check sees both
        cls.out = {p.stem: p for p in pdfs}

    @classmethod
    def tearDownClass(cls):
        shutil.rmtree(cls.tmp)

    def pages(self, key):
        return page_texts(self.out[key])

    def test_page_counts(self):
        for key in ("volunteer-handbook", "handbook"):
            self.assertGreaterEqual(len(self.pages(key)), 4)
        for key in ("if-something-goes-wrong", "stand-sign-in-log", "a-visit-to-the-repair-stand",
                    "procedure", "form", "diagram"):
            self.assertEqual(len(self.pages(key)), 1, f"{key} should fit one page")

    def test_contents_pages_are_right(self):
        for key, least in (("volunteer-handbook", 10), ("handbook", 4)):
            self.check_contents(self.pages(key), least)

    def check_contents(self, pages, least):
        contents = next(i for i, p in enumerate(pages) if "Contents" in p)
        entries = re.findall(r"^\s*(?:\d\s+)?(\S.*?)\s*\.{3,}\s*(\d+)\s*$", pages[contents], re.M)
        self.assertGreaterEqual(len(entries), least)
        for text, page in entries:
            lines = [re.sub(r"\s+", " ", ln).strip() for ln in pages[int(page) - 1].split("\n")]
            self.assertIn(text, lines, f"contents says {text!r} is on page {page}")

    def test_fonts_are_embedded(self):
        for key in self.out:
            out = subprocess.run(["pdffonts", str(self.out[key])], capture_output=True, text=True).stdout
            rows = out.splitlines()[2:]
            self.assertTrue(rows and all("Barlow" in r for r in rows), f"{key}: {out}")
            self.assertTrue(all(" yes " in r for r in rows), f"{key}: a font is not embedded")

    def test_house_style_and_metadata(self):
        login, home = getpass.getuser(), str(Path.home())
        for docx in self.tmp.glob("*.docx"):
            doc = Document(docx)
            text = "\n".join([p.text for p in doc.paragraphs] +
                             [c.text for t in doc.tables for row in t.rows for c in row.cells])
            with zipfile.ZipFile(docx) as z:
                xml = "".join(z.read(n).decode("utf8", "ignore") for n in z.namelist() if n.endswith(".xml"))
            for d in DASHES:
                self.assertNotIn(d, text, f"{docx.name} has {d!r}")
            for leak in (login, home, "python-docx"):
                self.assertNotIn(leak, xml, f"{docx.name} carries {leak!r}")
            self.assertRegex(xml, f"<dc:creator>({self.org}|Example Club)</dc:creator>")
        for pdf in self.tmp.glob("*.pdf"):
            info = subprocess.run(["pdfinfo", str(pdf)], capture_output=True, text=True).stdout
            self.assertNotIn(login, info)
            self.assertNotIn(home, info)


if __name__ == "__main__":
    unittest.main()
