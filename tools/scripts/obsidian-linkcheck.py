#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Read-only integrity verification for an Obsidian vault.

Checks:
  1. Strict UTF-8 decode of every .md file; U+FFFD presence.
  2. Wiki-link extraction ([[...]]) and resolution against vault files.
  3. Canvas node file references resolution.
  4. Manifest of required files/folders.
  5. Stray .md/.canvas files outside expected folders.

Usage: python obsidian-linkcheck.py <vault-root>
"""

import json
import os
import re
import sys
import unicodedata

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".pdf", ".canvas", ".svg"}
LINK_RE = re.compile(r"\[\[([^\[\]]+?)\]\]")

LR_FOLDERS = {
    1: "ЛР1 Знакомство с Obsidian",
    2: "ЛР2 Markdown",
    3: "ЛР3 Kaiten",
    4: "ЛР4 Сайт и LLM",
    5: "ЛР5 Git и GitHub Pages",
    6: "ЛР6 GitHub Actions",
    7: "ЛР7 Docker",
    8: "ЛР8 Postman",
    9: "ЛР9 База знаний",
}

GIT_FOLDERS_MD = [
    "Оглавление.md",
    "Что такое Git и зачем он нужен_.md",
    "Установка и настройка.md",
    "Основные команды.md",
    "Стандартный рабочий процесс.md",
    "Частые проблемы их решения.md",
]

# Top-level folders that are expected to contain .md/.canvas content.
EXPECTED_TOP = {"Главная.md", "attachments", "Журнал", "Проекты", "Теория"}


def nfc(s):
    return unicodedata.normalize("NFC", s)


def rel_paths(root):
    """Return list of (relpath_forward_slash, abspath) for all files, skipping .obsidian."""
    out = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d != ".obsidian"]
        for fn in filenames:
            ap = os.path.join(dirpath, fn)
            rp = os.path.relpath(ap, root).replace(os.sep, "/")
            out.append((rp, ap))
    return out


def main():
    if len(sys.argv) < 2:
        print("usage: obsidian-linkcheck.py <vault-root>")
        return 2
    root = sys.argv[1]
    if not os.path.isdir(root):
        print("ERROR: vault root not found: %s" % root)
        return 2

    report = []
    out = report.append

    all_files = rel_paths(root)
    rel_set = {nfc(rp) for rp, _ in all_files}
    file_by_rel = {nfc(rp): ap for rp, ap in all_files}

    md_files = sorted(
        [rp for rp, _ in all_files if rp.lower().endswith(".md")],
        key=lambda s: s.lower(),
    )
    canvas_files = [rp for rp, _ in all_files if rp.lower().endswith(".canvas")]

    out("=== VAULT: %s ===" % root)
    out("total files (excl .obsidian): %d" % len(all_files))
    out("total .md files: %d" % len(md_files))
    out("total .canvas files: %d" % len(canvas_files))

    # ---------- 1. Encoding ----------
    decode_fail = []
    has_fffd = []
    md_text = {}   # rel -> decoded text
    for rp in md_files:
        ap = file_by_rel[nfc(rp)]
        with open(ap, "rb") as fh:
            raw = fh.read()
        try:
            txt = raw.decode("utf-8", errors="strict")
        except UnicodeDecodeError as exc:
            decode_fail.append((rp, str(exc)))
            txt = raw.decode("utf-8", errors="replace")
        if "\ufffd" in txt:
            has_fffd.append((rp, txt.count("\ufffd")))
        md_text[nfc(rp)] = txt

    out("")
    out("=== 1. ENCODING ===")
    out("strict UTF-8 decode failures: %d" % len(decode_fail))
    for rp, err in decode_fail:
        out("  FAIL %s -> %s" % (rp, err))
    out("files containing U+FFFD: %d" % len(has_fffd))
    for rp, cnt in has_fffd:
        out("  FFFD %s (%d occurrence(s))" % (rp, cnt))

    # ---------- 2. Wiki links ----------
    stems_md = {}
    stems_other = {}
    for rp in rel_set:
        base = os.path.basename(rp)
        stem, ext = os.path.splitext(base)
        ext = ext.lower()
        if ext == ".md":
            stems_md.setdefault(stem, []).append(rp)
        else:
            stems_other.setdefault(stem, []).append(rp)

    # exact filename (with extension) index for media
    exact_names = {}
    for rp in rel_set:
        base = os.path.basename(rp)
        exact_names.setdefault(base, []).append(rp)

    def resolve(target):
        """Return list of matching rel paths, or [] if unresolved."""
        t = target.strip()
        if not t:
            return []
        # strip alias
        if "|" in t:
            t = t.split("|", 1)[0]
        # strip heading / block
        t = t.split("#", 1)[0]
        t = t.split("^", 1)[0]
        t = t.strip()
        if not t:
            return []
        t = t.replace("\\", "/")
        # Obsidian may use a path within the vault; try direct relative-to-root
        cand = nfc(t)
        if cand in rel_set:
            return [cand]
        # try relative to the folder of the linking file (handled by caller)
        base = os.path.basename(cand)
        ext = os.path.splitext(base)[1].lower()
        if ext in IMAGE_EXTS:
            hits = exact_names.get(base, [])
            if hits:
                return hits
            # also accept a path suffix match
            suff = [rp for rp in rel_set if rp.lower().endswith("/" + cand.lower())]
            if suff:
                return suff
            return []
        # no extension -> note link: match .md stem, or .canvas stem
        stem = os.path.splitext(base)[0]
        hits = list(stems_md.get(stem, []))
        if not hits:
            hits = list(stems_other.get(stem, []))
        if hits:
            return hits
        # path-form without extension: "папка/Заметка"
        suff = [rp for rp in rel_set
                if rp.lower().endswith("/" + cand.lower() + ".md")
                or rp.lower().endswith("/" + cand.lower() + ".canvas")]
        if suff:
            return suff
        return []

    total_links = 0
    broken = []
    for rp in md_files:
        txt = md_text[nfc(rp)]
        folder = os.path.dirname(rp)
        for lineno, line in enumerate(txt.splitlines(), start=1):
            for m in LINK_RE.finditer(line):
                raw_target = m.group(1)
                total_links += 1
                tgt = raw_target.split("|", 1)[0].split("#", 1)[0].split("^", 1)[0].strip()
                if not tgt:
                    continue
                hits = resolve(tgt)
                if not hits:
                    # try relative-to-folder resolution
                    cand = nfc(tgt.replace("\\", "/"))
                    rel_try = nfc((folder + "/" + cand).lstrip("/")) if folder else cand
                    if rel_try in rel_set:
                        hits = [rel_try]
                if not hits:
                    broken.append((rp, lineno, raw_target))

    out("")
    out("=== 2. WIKI LINKS ===")
    out("total links extracted: %d" % total_links)
    out("broken links: %d" % len(broken))
    for rp, lineno, tgt in broken:
        out("  BROKEN %s:%d -> %s" % (rp, lineno, tgt))

    # ---------- 3. Canvas ----------
    out("")
    out("=== 3. CANVAS ===")
    canvas_refs_total = 0
    canvas_missing = []
    canvas_errors = []
    for rp in canvas_files:
        ap = file_by_rel[nfc(rp)]
        try:
            with open(ap, "rb") as fh:
                data = json.loads(fh.read().decode("utf-8", errors="strict"))
        except Exception as exc:  # noqa: BLE001
            canvas_errors.append((rp, str(exc)))
            out("  PARSE-FAIL %s -> %s" % (rp, exc))
            continue
        nodes = data.get("nodes", []) or []
        for node in nodes:
            if not isinstance(node, dict):
                continue
            if node.get("type") != "file":
                continue
            f = node.get("file")
            if not f:
                continue
            canvas_refs_total += 1
            cand = nfc(str(f).replace("\\", "/"))
            if cand not in rel_set:
                # try basename match
                base = os.path.basename(cand)
                hits = exact_names.get(base, [])
                if not hits:
                    canvas_missing.append((rp, str(f)))
    out("canvas file-nodes checked: %d" % canvas_refs_total)
    out("canvas missing file refs: %d" % len(canvas_missing))
    for rp, f in canvas_missing:
        out("  MISSING-REF %s -> %s" % (rp, f))
    out("canvas parse errors: %d" % len(canvas_errors))
    for rp, err in canvas_errors:
        out("  PARSE-FAIL %s -> %s" % (rp, err))

    # ---------- 4. Manifest ----------
    out("")
    out("=== 4. MANIFEST ===")
    missing = []

    def need(relpath):
        if nfc(relpath) not in rel_set:
            missing.append(relpath)

    need("Главная.md")
    need("Проекты/Доска задач.md")
    for n, folder in LR_FOLDERS.items():
        need("Проекты/%s/Конспект ЛР%d.md" % (folder, n))
        need("Проекты/%s/Задачи ЛР%d.md" % (folder, n))
    need("Проекты/ЛР1 Знакомство с Obsidian/Первое упражнение.md")
    need("Проекты/ЛР1 Знакомство с Obsidian/холст.canvas")
    need("Проекты/ЛР2 Markdown/Математические формулы.md")
    need("Проекты/ЛР5 Git и GitHub Pages/Задачи Git.md")
    need("Проекты/ЛР7 Docker/Задачи Docker.md")
    for lec in [
        "Лекция 1 — Менеджеры заметок и Obsidian.md",
        "Лекция 2 — Методологии разработки.md",
        "Лекция 3 — Методологии и обзор следующих ЛР.md",
        "Лекция 4 — DevOps.md",
        "Лекция 5 — Основы тестирования.md",
    ]:
        need("Теория/Лекции/" + lec)

    # Теория/Git/ exactly 6 md files
    git_md = sorted(
        [rp for rp, _ in all_files
         if rp.startswith("Теория/Git/") and rp.lower().endswith(".md")],
        key=lambda s: s.lower(),
    )
    out("Теория/Git/ .md count: %d (expected 6)" % len(git_md))
    got = {os.path.basename(p) for p in git_md}
    for want in GIT_FOLDERS_MD:
        if nfc(want) not in {nfc(g) for g in got}:
            missing.append("Теория/Git/" + want)
    extra_git = [g for g in sorted(got) if nfc(g) not in {nfc(w) for w in GIT_FOLDERS_MD}]
    if extra_git:
        out("  UNEXPECTED in Теория/Git/: %s" % ", ".join(extra_git))

    # Журнал
    need("Журнал/2026-09-16.md")
    need("Журнал/2026-09-24.md")
    need("Журнал/Лекция по матану.md")

    out("missing manifest entries: %d" % len(missing))
    for m in missing:
        out("  MISSING %s" % m)

    # attachments count
    att_files = [rp for rp, _ in all_files if rp.startswith("attachments/")]
    att_imgs = [rp for rp in att_files
                if os.path.splitext(rp)[1].lower() in
                {".png", ".jpg", ".jpeg", ".webp", ".gif", ".svg", ".pdf", ".bmp", ".tiff"}]
    out("attachments/ total files: %d" % len(att_files))
    out("attachments/ image files: %d" % len(att_imgs))

    # ---------- 5. Stray files ----------
    out("")
    out("=== 5. STRAY .md/.canvas OUTSIDE EXPECTED FOLDERS ===")
    unexpected = []
    for rp in md_files + canvas_files:
        top = rp.split("/", 1)[0]
        if top not in EXPECTED_TOP:
            unexpected.append(rp)
    out("unexpected .md/.canvas files: %d" % len(unexpected))
    for u in unexpected:
        out("  UNEXPECTED %s" % u)

    # ---------- Summary ----------
    out("")
    out("=== SUMMARY ===")
    ok = (not decode_fail and not has_fffd and not broken
          and not canvas_missing and not canvas_errors and not missing
          and not unexpected)
    out("md_checked=%d links=%d broken=%d utf8_fail=%d fffd=%d "
        "canvas_missing=%d manifest_missing=%d attachments_imgs=%d unexpected=%d"
        % (len(md_files), total_links, len(broken), len(decode_fail),
           len(has_fffd), len(canvas_missing), len(missing),
           len(att_imgs), len(unexpected)))
    out("RESULT: %s" % ("PASS" if ok else "ISSUES FOUND"))

    sys.stdout.write("\n".join(report) + "\n")
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
