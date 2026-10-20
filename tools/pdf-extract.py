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
            bad_parts = []
            for part in args.pages.split(','):
                part = part.strip()
                if not part:
                    continue
                if '-' in part.lstrip('-'):
                    # Range "A-B"; a leading sign is ignored so negatives do not
                    # confuse the split. Reversed ranges are normalized.
                    m = re.fullmatch(r'(-?\d+)\s*-\s*(-?\d+)', part)
                    if not m:
                        bad_parts.append(part)
                        continue
                    a_i, b_i = int(m.group(1)), int(m.group(2))
                    if a_i > b_i:
                        # Reversed range: normalize instead of silently emitting nothing.
                        print(
                            f"WARNING: reversed page range '{part}' "
                            f"normalized to {b_i}-{a_i}",
                            file=sys.stderr,
                        )
                        a_i, b_i = b_i, a_i
                    for pg in range(a_i, b_i + 1):
                        pages.append(pg - 1)
                else:
                    try:
                        pages.append(int(part) - 1)
                    except ValueError:
                        bad_parts.append(part)
            if bad_parts:
                print(
                    f"WARNING: ignored unparsable --pages parts: {', '.join(bad_parts)}",
                    file=sys.stderr,
                )
            if not pages:
                print(
                    f"ERROR: --pages '{args.pages}' yielded no valid page numbers.",
                    file=sys.stderr,
                )
                sys.exit(1)
        else:
            pages = range(len(doc))

        out_lines = []
        skipped = []
        for i in pages:
            if i < 0 or i >= len(doc):
                skipped.append(i + 1)
                continue
            page = doc[i]
            text = page.get_text("text")  # plain text
            if args.md:
                out_lines.append(f"## Page {i+1}\n\n{text}\n\n---\n")
            else:
                out_lines.append(f"===== Page {i+1} =====\n\n{text}\n\n")

        if skipped:
            print(
                f"WARNING: {len(skipped)} requested page(s) out of range "
                f"1-{len(doc)} and skipped: {skipped}",
                file=sys.stderr,
            )

        content = "".join(out_lines)
        content = clean_text(content) if not args.md else content

        # Empty output must not look like success: it silently produced nothing.
        if not content.strip():
            print(
                f"ERROR: no text extracted (document has {len(doc)} page(s); "
                f"requested {len(pages)}).",
                file=sys.stderr,
            )
            sys.exit(1)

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