"""Renders the README's page images: python docs/make_screenshots.py

Builds the bike shop example into samples/, then the wizard's starter procedure for two made-up
organizations (one theme.toml each, same Markdown) for the side-by-side. Needs LibreOffice and poppler-utils.
"""
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageOps

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from docx_brand_kit import build_dir, init  # noqa: E402

IMG, SAMPLES = ROOT / "docs" / "img", ROOT / "samples"


def shot(pdf, page, name):
    stem = IMG / name
    subprocess.run(["pdftoppm", "-r", "150", "-png", "-singlefile", "-f", str(page), "-l", str(page),
                    str(pdf), str(stem)], check=True)
    im = Image.open(f"{stem}.png").convert("RGB")
    ImageOps.expand(im, border=2, fill="#d0d7de").save(f"{stem}.png", optimize=True)   # a page edge on white
    print(name, im.size)


build_dir(ROOT / "examples" / "bike_kitchen", SAMPLES)
shot(SAMPLES / "volunteer-handbook.pdf", 2, "handbook-contents")
shot(SAMPLES / "volunteer-handbook.pdf", 4, "handbook-page")
shot(SAMPLES / "if-something-goes-wrong.pdf", 1, "sop")
shot(SAMPLES / "a-visit-to-the-repair-stand.pdf", 1, "stand-visit")
shot(SAMPLES / "stand-sign-in-log.pdf", 1, "stand-log")

tmp = Path(tempfile.mkdtemp())
for name, org, accent, extra in (("theme-a", "Anytown Bike Kitchen", "#1E5E4E", ""),
                                 ("theme-b", "Anytown Food Pantry", "#2B4C7E",
                                  'signal = "#F28C28"\nsignal_tint = "#FDE8D4"\n')):
    init(tmp / name, org=org, accent=accent, docs="procedure")
    with open(tmp / name / "theme.toml", "a") as f:
        f.write(extra)
    shot(build_dir(tmp / name, tmp / name / "out")[0], 1, name)
shutil.rmtree(tmp)
