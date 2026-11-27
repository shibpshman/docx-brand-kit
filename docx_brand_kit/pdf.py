"""The docx-to-PDF step (LibreOffice, headless) and the two-pass build that fills in contents pages.

LibreOffice runs with a private profile and a fontconfig file that adds the theme's font folder, so the
PDF embeds the house fonts without installing them and without touching a running LibreOffice.
"""
import os
import shutil
import subprocess
import tempfile
from pathlib import Path


def soffice():
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe:
        raise RuntimeError("LibreOffice (soffice) is not on PATH; install it to make PDFs")
    return exe


def to_pdf(docx_path, fonts_dir=None, outdir=None):
    docx_path = Path(docx_path)
    outdir = Path(outdir or docx_path.parent)
    with tempfile.TemporaryDirectory(prefix="dbk_lo_") as tmp:
        env = dict(os.environ)
        if fonts_dir:
            conf = Path(tmp) / "fonts.conf"
            conf.write_text('<?xml version="1.0"?><fontconfig>'
                            '<include ignore_missing="yes">/etc/fonts/fonts.conf</include>'
                            f'<dir>{Path(fonts_dir).resolve()}</dir></fontconfig>')
            env["FONTCONFIG_FILE"] = str(conf)
        subprocess.run([soffice(), f"-env:UserInstallation=file://{tmp}/profile", "--headless",
                        "--convert-to", "pdf", "--outdir", str(outdir), str(docx_path)],
                       env=env, check=True, capture_output=True, timeout=300)
    pdf = outdir / (docx_path.stem + ".pdf")
    if not pdf.exists():
        raise RuntimeError(f"LibreOffice wrote no PDF for {docx_path.name}")
    return pdf


def page_texts(pdf):
    """The text of each page (pdftotext from poppler-utils)."""
    out = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], capture_output=True, text=True, check=True)
    return out.stdout.split("\f")[:-1] if out.stdout.endswith("\f") else out.stdout.split("\f")


def build_two_pass(make, docx_path):
    """make(pages) returns a Doc. The first pass is rendered to read the page of every contents entry;
    the second writes those pages into the contents. Returns (pdf path, pages)."""
    doc = make({})
    doc.save(docx_path)
    pages = doc.find_pages(page_texts(to_pdf(docx_path, doc.t.fonts_dir)))
    doc = make(pages)
    doc.save(docx_path)
    return to_pdf(docx_path, doc.t.fonts_dir), pages
