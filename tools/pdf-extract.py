#!/usr/bin/env python3
import sys
import os
import argparse
import pathlib
import re

try:
    import pymupdf  # PyMuPDF
except Exception as e:
    print("ERROR: PyMuPDF (pymupdf) is not installed.", file=sys.stderr)
    print("Install: pip install pymupdf", file=sys.stderr)
    sys.exit(1)

def clean_text(s: str) -> str:
    # Убрать множественные пробелы/переносы
    s = re.sub(r'[ \t]+', ' ', s)
    s = re.sub(r'\n{3,}', '\n\n', s)
    return s.strip()

def main():
    p = argparse.ArgumentParser(description="Extract text/markdown from PDF")
    p.add_argument("pdf", help="Path to PDF file")
    p.add_argument("-o", "--out", help="Output file (.txt or .md)")
    p.add_argument("--pages", help="Comma range e.g. 1-3,5")
    p.add_argument("--md", action="store_true", help="Emit simple markdown-ish")
    args = p.parse_args()

    pdf_path = pathlib.Path(args.pdf).resolve()
    if not pdf_path.exists():
        print(f"ERROR: not found: {pdf_path}", file=sys.stderr)
        sys.exit(1)

    doc = pymupdf.open(pdf_path)
    try:
        if args.pages:
            pages = []
            for part in args.pages.split(','):
                part = part.strip()
                if '-' in part:
                    a,b = part.split('-',1)
                    try:
                        a_i = int(a)
                        b_i = int(b)
                    except ValueError:
                        continue
                    for pg in range(a_i, b_i + 1):
                        pages.append(pg - 1)
                else:
                    try:
                        pages.append(int(part)-1)
                    except ValueError:
                        pass
        else:
            pages = range(len(doc))

        out_lines = []
        for i in pages:
            if i < 0 or i >= len(doc): continue
            page = doc[i]
            text = page.get_text("text")  # plain text
            if args.md:
                out_lines.append(f"## Page {i+1}\n\n{text}\n\n---\n")
            else:
                out_lines.append(f"===== Page {i+1} =====\n\n{text}\n\n")

        content = "".join(out_lines)
        content = clean_text(content) if not args.md else content

        if args.out:
            outp = pathlib.Path(args.out).resolve()
            outp.parent.mkdir(parents=True, exist_ok=True)
            outp.write_text(content, encoding="utf-8")
            print(f"WROTE: {outp}")
        else:
            print(content)
    finally:
        doc.close()

if __name__ == "__main__":
    main()