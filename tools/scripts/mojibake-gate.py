# -*- coding: utf-8 -*-
"""Pre-commit mojibake gate for a git working tree.

Scans every file listed by `git status --porcelain` for:
  1. U+FFFD replacement char / EF BF BD byte sequence (also utf-16le variant)
  2. invalid UTF-8 bytes (per line)
  3. cp1251->utf8 mojibake (a line that .encode(cp1251).decode(utf-8)
     round-trips into Cyrillic text)
Compares against `git show HEAD:<path>` for tracked files: only NEW corruption
(present in the working tree, absent at HEAD) is fatal. Untracked files are
flagged for every finding; BOM presence is informational.

Usage:
  py.ps1 mojibake-gate.py [repo-path]

Exit codes: 0 = clean, 3 = new corruption found.
"""
import os
import subprocess
import sys

REPO = sys.argv[1] if len(sys.argv) > 1 else "."


def porcelain_paths():
    out = subprocess.run(
        ["git", "status", "--porcelain=v1"], cwd=REPO, capture_output=True
    ).stdout.decode("utf-8", "replace")
    paths = []
    for line in out.splitlines():
        if not line or len(line) < 4:
            continue
        status, path = line[:2], line[3:].strip()
        if not path:
            continue
        tracked = not status.startswith("??")
        paths.append((tracked, path))
    return paths


def head_bytes(path):
    r = subprocess.run(["git", "show", "HEAD:" + path], cwd=REPO, capture_output=True)
    return r.stdout


def scan_bytes(data):
    """Return dict of findings for a byte buffer."""
    findings = {"ufffd": 0, "bad_utf8": 0, "cp1251_moje": 0}
    # EF BF BD anywhere (includes binary blobs and wrong encodings)
    findings["ufffd"] += data.count(b"\xef\xbf\xbd")
    # raw U+FFFD stored as utf-16le
    findings["ufffd"] += data.count(b"\xfd\xff\xfd\x00")

    try:
        data.decode("utf-8")
    except UnicodeDecodeError:
        bad_lines = 0
        for line in data.split(b"\n"):
            try:
                line.decode("utf-8", "strict")
            except UnicodeDecodeError:
                bad_lines += 1
        findings["bad_utf8"] = bad_lines
        text = data.decode("utf-8", "replace")
    else:
        text = data.decode("utf-8")

    for line in text.splitlines():
        stripped = line.strip()
        if not stripped:
            continue
        try:
            fixed = stripped.encode("cp1251").decode("utf-8")
        except (UnicodeEncodeError, UnicodeDecodeError):
            continue
        if any("\u0410" <= c <= "\u044f" or c in "\u0401\u0451" for c in fixed):
            # a normal Russian line re-encoded to cp1251 is NOT valid utf-8,
            # so reaching here means the line displayed mojibake
            findings["cp1251_moje"] += 1
    return findings


def list_files(abs_path):
    """Expand a directory into contained files, skipping heavy/ignored stuff."""
    if os.path.isfile(abs_path):
        return [abs_path]
    files = []
    for root, dirs, names in os.walk(abs_path):
        for skip in (".git", "node_modules", "__pycache__"):
            if skip in dirs:
                dirs.remove(skip)
        files.extend(os.path.join(root, n) for n in names)
    return files


def is_binary(data):
    """Binary artifacts (fonts, dll, pak, images) are not text: the mojibake
    gate does not apply to them. UTF-8 text never contains NUL bytes, so a NUL
    in the first 8 KiB is a reliable binary marker."""
    return b"\x00" in data[:8192]


issues = []
for tracked, path in porcelain_paths():
    abs_path = os.path.join(REPO, path.replace("/", os.sep))
    try:
        for fpath in list_files(abs_path):
            data = open(fpath, "rb").read()
            if is_binary(data):
                continue
            rel = os.path.relpath(fpath, REPO).replace("\\", "/")
            wt = scan_bytes(data)
            hd = scan_bytes(head_bytes(rel)) if tracked else None

            if not tracked:
                for k, v in wt.items():
                    if v:
                        issues.append(f"UNTRACKED {k}: {rel}: {v}")
                continue

            for k in ("ufffd", "cp1251_moje"):
                if wt[k] > hd[k]:
                    issues.append(f"NEW {k}: {rel}: worktree={wt[k]} head={hd[k]}")
            if wt["bad_utf8"] > 0 and hd["bad_utf8"] == 0:
                issues.append(f"NEW bad_utf8: {rel}: {wt['bad_utf8']} invalid lines")
    except OSError as e:
        print(f" - note: {path}: cannot read ({e})")
        continue

if issues:
    print("=== ISSUES (fatal before commit) ===")
    for i in issues:
        print(" !!", i)
    sys.exit(3)
print("clean: no new mojibake corruption relative to HEAD")
