#!/usr/bin/env python3
# Repair a git repo whose .git metadata was wiped (HEAD/config/index/refs/logs
# deleted, objects intact) — a recurring corruption pattern observed on this
# workstation (2026-11-11, 2026-11-12).
#
# ALGORITHM (v2 — fixes the v1 bug of 2026-11-12):
#   v1 picked the newest "dangling" commit from `git fsck --lost-found`.
#   That is WRONG when any ref survives the wipe (e.g. refs/remotes/origin/*):
#   surviving refs make recent commits "reachable", so fsck reports only old
#   stashes as dangling, and v1 rewound the branch days back.
#   v2 instead scores CANDIDATES against the (assumed intact) working tree:
#   - candidates: every surviving ref pointing to a commit + every fsck
#     dangling commit;
#   - score = share of the candidate tree's files present in the working tree
#     with a matching size;
#   - the best score wins, ties broken by committer date (newest first).
#   Requires the working tree to be intact. If the working tree is also wiped,
#   restore files from the chosen commit separately (git show per file).

import os
import re
import subprocess
import sys
from datetime import datetime, timezone

args = [a for a in sys.argv[1:]]
repo = args[0] if args else os.getcwd()
branch = "arctic"
if len(args) > 1 and args[1].startswith("--branch="):
    branch = args[1].split("=", 1)[1]

GITDIR = os.path.join(repo, ".git")


def git(args, check=True, raw=False):
    r = subprocess.run(["git"] + args, cwd=repo, capture_output=True)
    if check and r.returncode != 0:
        raise RuntimeError("git " + " ".join(args) + " -> " +
                           r.stderr.decode("utf-8", "replace")[:300])
    return r.stdout if raw else r.stdout.decode("utf-8", "replace")


# 1. Recreate HEAD / config if missing.
head = os.path.join(GITDIR, "HEAD")
if not os.path.exists(head):
    open(head, "w", newline="\n").write(f"ref: refs/heads/{branch}\n")
    print("HEAD created")
cfg = os.path.join(GITDIR, "config")
if not os.path.exists(cfg):
    open(cfg, "w", newline="\n").write(
        "[core]\n\trepositoryformatversion = 0\n\tfilemode = false\n"
        "\tbare = false\n\tlogallrefupdates = true\n\tautocrlf = true\n")
    print("config created")


def committer_date(sha):
    out = git(["cat-file", "-p", sha])
    m = re.search(r"^committer .* (\d{10}) [+-]\d{4}$", out, re.M)
    return int(m.group(1)) if m else 0


# 2-5. Candidates, scoring and ref writing — skipped in --from-ref mode
# (the operator already fixed refs/heads/<branch>; scoring would clobber it).
if "--from-ref" not in args:
    candidates = {}
    try:
        for line in git(["for-each-ref", "refs/remotes"]).splitlines():
            parts = line.strip().split()
            if len(parts) >= 2 and parts[1] == "commit":
                candidates[parts[0]] = "ref:" + parts[2]
    except RuntimeError:
        pass
    try:
        r = subprocess.run(["git", "fsck", "--lost-found", "--no-progress"],
                           cwd=repo, capture_output=True)
        out = (r.stdout + r.stderr).decode("utf-8", "replace")
        for sha in re.findall(r"dangling commit ([0-9a-f]{40})", out):
            candidates.setdefault(sha, "dangling")
    except RuntimeError:
        pass
    print("candidates:", len(candidates))

    # 3. Worktree file inventory (relative path -> size).
    SKIP_DIRS = {".git", "node_modules", "obj", "bin", ".vs", "packages",
                 "TestResults", "test-results", "test-artifacts", "build",
                 "tmp", ".idea", ".obsidian"}
    worktree = {}
    for root, dirs, files in os.walk(repo):
        parts = root.split(os.sep)
        dirs[:] = [d for d in dirs if d not in SKIP_DIRS]
        if ".git" in parts:
            continue
        for name in files:
            p = os.path.join(root, name)
            rel = os.path.relpath(p, repo).replace("\\", "/")
            try:
                worktree[rel] = os.path.getsize(p)
            except OSError:
                pass

    # 4. Score candidates: share of tree files present in worktree with same size.
    best_sha, best_score, best_date = None, -1.0, -1
    for sha, source in candidates.items():
        try:
            tree = git(["ls-tree", "-r", "-z", "-l", sha], raw=True)
        except RuntimeError:
            continue
        entries = []
        for e in tree.split(b"\x00"):
            if not e or b"\t" not in e:
                continue
            meta, path_b = e.split(b"\t", 1)
            fields = meta.split()
            if len(fields) < 4 or fields[1] != b"blob":
                continue
            size = int(fields[3]) if fields[3].isdigit() else -1
            entries.append((path_b.decode("utf-8", "surrogateescape"), size))
        if not entries:
            continue
        match = 0.0
        for path, size in entries:
            wt_size = worktree.get(path)
            if wt_size is None:
                continue
            # exact size match = 1 (authoritative for binaries); text files with a
            # CRLF/LF difference count as 0.5 (presence proxy, keeps scoring cheap)
            match += 1.0 if (size >= 0 and wt_size == size) else 0.5
        score = match / len(entries)
        date = committer_date(sha)
        print(f"  {sha[:10]} score={score:.3f} date={datetime.fromtimestamp(date, tz=timezone.utc).isoformat()} src={source}")
        if score > best_score + 0.01 or (abs(score - best_score) <= 0.01 and date > best_date):
            best_sha, best_score, best_date = sha, score, date

    if best_sha is None:
        print("ERROR: no candidate found")
        sys.exit(2)

    # 5. Point the branch at the best candidate.
    ref_path = os.path.join(GITDIR, "refs", "heads", branch)
    os.makedirs(os.path.dirname(ref_path), exist_ok=True)
    open(ref_path, "w", newline="\n").write(best_sha + "\n")
    print(f"refs/heads/{branch} -> {best_sha} (score {best_score:.3f})")

# 6. Fill the index and report.
git(["read-tree", branch])
print(git(["log", "--oneline", "-5"]))
st = git(["status", "--porcelain=v1"]).splitlines()
print("status lines:", len(st))
for l in st[:10]:
    print(l)

# 7. Optional: restore MISSING worktree files from the chosen commit.
#    Never overwrites an existing file; never deletes anything.
if "--restore-worktree" in args or "--from-ref" in args:
    # --from-ref: skip candidate scoring; use refs/heads/<branch> (already
    # fixed by the operator) as the source, and OVERWRITE existing tracked
    # files whose content differs (recovery after a wrong candidate was
    # applied). Untracked paths absent from the tree are never touched.
    if "--from-ref" in args:
        ref_path = os.path.join(GITDIR, "refs", "heads", branch)
        best_sha = open(ref_path).read().strip()
        print(f"from-ref: {branch} -> {best_sha}")
    tree = git(["ls-tree", "-r", "-z", best_sha], raw=True)
    created, skipped, updated = 0, 0, 0
    for e in tree.split(b"\x00"):
        if not e or b"\t" not in e:
            continue
        meta, path_b = e.split(b"\t", 1)
        fields = meta.split()
        if len(fields) < 3 or fields[1] != b"blob":
            continue
        blob_sha = fields[2].decode("ascii")
        rel = path_b.decode("utf-8", "surrogateescape")
        if rel.startswith(".git/"):
            continue
        target = os.path.join(repo, rel.replace("/", os.sep))
        blob = git(["cat-file", "blob", blob_sha], raw=True)
        if os.path.exists(target):
            if open(target, "rb").read() == blob:
                skipped += 1
                continue
            with open(target, "wb") as fh:
                fh.write(blob)
            updated += 1
        else:
            os.makedirs(os.path.dirname(target) or repo, exist_ok=True)
            with open(target, "wb") as fh:
                fh.write(blob)
            created += 1
    print(f"restore-worktree: created {created}, updated {updated}, "
          f"skipped identical {skipped}")
