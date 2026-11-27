# docx-brand-kit

Write your organization's documents in Markdown and get branded Word and PDF files: handbooks,
procedures, paper forms and process diagrams in one house style. The brand lives in one small file, so a
color or name change is one edit and a rebuild, and a self-check verifies the PDFs (contents page numbers,
embedded fonts, contrast, text that fits).

```bash
pip install git+https://github.com/shibpshman/docx-brand-kit
docx-brand-kit init my-docs        # asks for your name, color and document types
docx-brand-kit build my-docs       # every .md becomes a .docx and a .pdf in my-docs/out
```

`init` asks three questions, checks the color's contrast on the spot (and says why it refuses one), and
writes a starter folder: `theme.toml` plus a handbook, a procedure, a form and a diagram to edit.

## Same Markdown, two themes

The starter procedure built twice. The only difference is `theme.toml`.

<img src="docs/img/theme-a.png" alt="An opening and closing procedure in green for a bike shop" width="420"> <img src="docs/img/theme-b.png" alt="The same procedure in navy and orange for a food pantry" width="420">

```toml
org = "Anytown Food Pantry"
accent = "#2B4C7E"         # headings, tabs, table headers
signal = "#F28C28"         # warning callouts
signal_tint = "#FDE8D4"
```

## What you write, what you get

A diagram is a fenced block with one step per line, `Lane: what happens`. Lanes appear in the order they
are first used, steps are numbered in order, and `records:` marks lanes that are a record rather than a person.

````markdown
```flow
records: Stand log
Stand log: The member signs in and writes what needs fixing.
Volunteer mechanic: Gives out a free stand and checks the bike is safe to clamp.
Member: Does the repair, and asks for help when stuck.
Volunteer mechanic: Checks the brakes and wheels before the bike leaves the stand.
Member: Pays for any parts at the front table.
Stand log: The sale and the time out are written down; the member signs out.
```
````

<img src="docs/img/stand-visit.png" alt="A landscape desk page: a three-lane diagram of a repair stand visit and a list of unusual cases" width="845">

A paper form is a `form` block; each line draws one thing, in order:

````markdown
```form
fields: Date | Shift lead | Volunteer mechanics | Stands open
grid: Name (2) | Member no. (1) | Bike, make and color (1.7) | What you are fixing (2.4) | Stand (0.6) | ...
rows: 8
tick: At closing | Stands wiped down | Tools back on the board | Parts bin locked | ...
sign: Shift lead signature | Cash counted | Parts sales
```
````

<img src="docs/img/stand-log.png" alt="A landscape paper log with write-on fields, a ruled grid, tick boxes and signature lines" width="845">

The rest is ordinary Markdown. Front matter sets the layout (`title`, `subtitle`, `contents: yes`,
`landscape: yes`), and every other key goes in the strip of facts under the title:

```markdown
---
title: Volunteer handbook
contents: yes
Document: HB-01
Revision: 4
Owner: Shift leads
---
# At the repair stand {At the stand}
## Before you start
1. Sign in on the stand log with your name and what you want to fix.

> [!warning] Carbon parts
> Do not clamp a carbon frame in the stand.
```

`# Part {Tab}` starts a new page with a **thumb-index tab** on the right edge, labelled with the word in
braces. Each part's tab sits one step lower, as in a printed manual, so a closed binder shows where every
part starts; the contents page shows all of them. Tables, lists, callouts, pictures and `<!-- comments -->`
work as you would expect. The full syntax is at the top of `docx_brand_kit/markdown.py`.

<img src="docs/img/handbook-page.png" alt="A handbook page with a numbered list, a swimlane figure and a thumb-index tab on the right edge" width="420"> <img src="docs/img/handbook-contents.png" alt="A contents page with dot leaders and all three thumb tabs down the right edge" width="420">

## The example

`examples/bike_kitchen/` is a full set for **Anytown Bike Kitchen**, a made-up volunteer bike repair shop:
a six-page handbook, a one-page procedure, the sign-in log and the stand-visit diagram. Its built PDFs and
.docx files are in [`samples/`](samples).

```bash
docx-brand-kit build examples/bike_kitchen --out samples
```

## How it works

- `theme.py`: `Theme` holds the organization name, eight colors and the fonts. `check()` computes the WCAG
  contrast of every text and background pairing the kit draws and refuses one under 4.5:1.
- `markdown.py`: front matter, the block syntax, and the `flow` and `form` blocks.
- `document.py`: `Doc` wraps a python-docx `Document` and adds one block at a time. It can be used from
  Python directly (`d.title(...)`, `d.table(...)`, `d.callout(...)`). Every XML element it adds goes in at
  its schema position, because Word rejects a file whose properties are out of order.
- `figures.py`: swimlane diagrams and thumb tabs, drawn with Pillow. All text is measured before it is
  drawn; text that would not fit raises `FitError` instead of spilling out of its box.
- `pdf.py`: converts with LibreOffice in a private profile, with a fontconfig file that adds the bundled
  fonts, so PDFs embed them without installing anything. A document with a contents page is built twice:
  the first PDF is read for the page of every heading, and the second build writes those pages in.
- `project.py` and `__main__.py`: `theme.toml`, building a folder, and the `init` wizard.

## The self-check

```bash
python -m unittest discover -s tests -v
```

It builds the bike shop example and every starter the wizard writes, then checks that each one-page
document fits one page, every contents entry points to the page its heading is on, every font in every PDF
is Barlow and embedded, no document contains an em dash, and no file carries the build machine's login or
home folder (python-docx's own "python-docx" author stamp is replaced by the organization's name). It also
checks the parsers, that the wizard refuses a low-contrast color, an unknown document type or a folder that
is not empty, and that an overlong label stops a figure. CI runs it on Ubuntu 24.04 with LibreOffice.

Needs Python 3.11 or newer, LibreOffice (for PDFs) and poppler-utils (for contents pages and the checks). To
see the right type when opening the .docx files in Word, install the fonts in `docx_brand_kit/fonts/`; the
PDFs embed them. The documents are checked in LibreOffice and its PDFs; they have not been opened in
Microsoft Word.

## License

Copyright (C) 2026 Stephen Hibpshman. This program is free software: you can redistribute it and/or modify
it under the terms of the GNU General Public License as published by the Free Software Foundation, either
version 3 of the License, or (at your option) any later version (GPL-3.0-or-later). See `LICENSE`.

The bundled Barlow fonts are under the SIL Open Font License 1.1 (`docx_brand_kit/fonts/OFL.txt`).
