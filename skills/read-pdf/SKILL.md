---
name: read-pdf
description: Extract text/markdown from a PDF file (.pdf) without writing an ad-hoc script. Use when you need to read, grep, quote, or answer questions about the contents of a PDF and no text layer is otherwise available.
---

# Skill: read-pdf

Read PDF files reliably through one shared helper instead of inventing a new
extraction script every time.

## Usage

Run via the UTF-8 Python helper (required for correct Cyrillic output):

```powershell
powershell -NoProfile -File C:\Users\kchip\.config\opencode\tools\py.ps1 C:\Users\kchip\.config\opencode\tools\pdf-extract.py "<absolute-path-to>.pdf"
```

Options:

- `-o <path>`      save output to a file (`.txt` or `.md`)
- `--md`           markdown-ish output with page breaks
- `--pages 1-5,10` extract only the given pages (inclusive ranges)

Examples:

```powershell
powershell -NoProfile -File C:\Users\kchip\.config\opencode\tools\py.ps1 C:\Users\kchip\.config\opencode\tools\pdf-extract.py "K:\ГУАП\docs\report.pdf" --pages 1-3
powershell -NoProfile -File C:\Users\kchip\.config\opencode\tools\py.ps1 C:\Users\kchip\.config\opencode\tools\pdf-extract.py "K:\ГУАП\docs\report.pdf" --md -o "C:\Users\kchip\AppData\Local\Temp\opencode\report.md"
```

## When to use

- Need the full text of a PDF, or a specific page range.
- Need to search / quote / answer questions about PDF contents.
- Any time you would otherwise be tempted to write a one-off extraction script.

## Notes

- Always pass an absolute path to the PDF.
- Output is UTF-8 (no BOM). On the PowerShell console Cyrillic may look garbled;
  read the written file with the Read tool to confirm content.
- Requires PyMuPDF (`pymupdf`). If missing, install once:
  `powershell -NoProfile -File C:\Users\kchip\.config\opencode\tools\py.ps1 -m pip install --user pymupdf`
- For scanned / image-only PDFs (no embedded text layer) extraction returns
  little or nothing. State explicitly that OCR is not configured here and do
  not fabricate content.
