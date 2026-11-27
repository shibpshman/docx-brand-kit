"""Command line: docx-brand-kit init FOLDER | docx-brand-kit build FOLDER [--out DIR]"""
import argparse
import sys

from .project import DOC_TYPES, build_dir, init


def main(argv=None):
    ap = argparse.ArgumentParser(prog="docx-brand-kit", description="Branded Word and PDF documents from Markdown.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("init", help="start a new document folder; asks for anything not given")
    i.add_argument("folder")
    i.add_argument("--org", help="organization name")
    i.add_argument("--accent", help="main color as hex, e.g. #1E5E4E")
    i.add_argument("--docs", help=f"comma list of {', '.join(DOC_TYPES)}, or all")
    b = sub.add_parser("build", help="build every .md in a folder into .docx and .pdf")
    b.add_argument("folder")
    b.add_argument("--out", help="output folder (default: FOLDER/out)")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "init":
            interactive = sys.stdin.isatty()
            written = init(a.folder, a.org, a.accent, a.docs, ask=input if interactive else None)
            print("Wrote " + ", ".join(p.name for p in written))
            print(f"Edit the .md files, then run: docx-brand-kit build {a.folder}")
        else:
            for pdf in build_dir(a.folder, a.out):
                print(pdf)
    except (ValueError, FileExistsError, FileNotFoundError) as e:
        sys.exit(f"docx-brand-kit: {e}")


if __name__ == "__main__":
    main()
