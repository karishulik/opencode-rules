# -*- coding: utf-8 -*-
"""Probe every pool's model and update pools.json status automatically.

Why this exists: the account-level weekly limit of the Go pool is invisible to
the local cost estimate (tools/go-meter.py) and to the user's console, and a
stale `status` makes the router call dead subagents (or refuse to use a pool
that has recovered). A model that answers a one-word message is the only proof
that a pool is usable, so this script asks every pool directly.

Usage (always through the UTF-8 helper on Windows):
  powershell -NoProfile -File C:\\Users\\kchip\\.config\\opencode\\tools\\py.ps1 \\
      C:\\Users\\kchip\\.config\\opencode\\tools\\pool-probe.py [options]

Options:
  --apply              write results into pools.json
  --only go,strong     probe only these pools
  --ttl SECONDS        skip a pool probed less than SECONDS ago (default 1200)
  --force              ignore the TTL
  --timeout SECONDS    per-model probe timeout (default 90)

Probe results:
  alive       model answered            -> status "alive"
  exhausted   limit / quota marker      -> status "exhausted"  (rotate now)
  auth        token/authorization error -> status "blocked"    (needs the user)
  config      "Model not found"         -> status "blocked"    (fix the config)
  error       anything else             -> status AND checked_at left unchanged,
              detail saved in probe_detail (inconclusive: re-probe next run)

CLI choice: the probe uses the newest opencode-cli.exe bundled with the
OpenCode Desktop app when present (its auth matches the in-app subscription);
override with --cli PATH or the OPENCODE_PROBE_CLI env var. The system
`opencode` on PATH may be an older build with a stale workspace API key that
answers 'subscription has ended' for the whole go pool — do not trust it for
go probes.
"""

import argparse
import datetime
import glob
import json
import os
import re
import subprocess
import sys

BASE = os.path.dirname(os.path.abspath(__file__))
POOLS_PATH = os.path.join(BASE, "..", "pools.json")
PING = "ping"

ANSI = re.compile(r"\x1b\[[0-9;]*m")

LIMIT_MARKERS = (
    "usage limit", "usagelimit", "rate limit", "ratelimit", "quota",
    "free usage exceeded", "limit exceeded", "too many requests", "429",
    # Provider-side billing exhaustion, e.g.
    # "Error: Insufficient balance. Top up at https://opencode.ai/console/...?credits=1."
    "insufficient balance", "top up", "insufficient credits",
)
AUTH_MARKERS = ("token refresh failed", "unauthorized", "forbidden", "401", "403")
NOT_FOUND_MARKERS = ("model not found", "did you mean")

STATUS_FOR = {
    "alive": "alive",
    "exhausted": "exhausted",
    "auth": "blocked",
    "config": "blocked",
}


def classify(returncode, text):
    """Map a probe run to (result, detail)."""
    low = text.lower()
    for marker in NOT_FOUND_MARKERS:
        if marker in low:
            return "config", first_error_line(text)
    for marker in LIMIT_MARKERS:
        if marker in low:
            return "exhausted", first_error_line(text)
    for marker in AUTH_MARKERS:
        if marker in low:
            return "auth", first_error_line(text)
    if returncode == 0 and text.strip() and "error:" not in low:
        return "alive", ""
    return "error", first_error_line(text)


def first_error_line(text):
    for line in text.splitlines():
        line = ANSI.sub("", line).strip()
        if line and ("error" in line.lower() or "limit" in line.lower()
                     or "forbidden" in line.lower()):
            return line[:120]
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return (lines[0][:120] if lines else "no output")


def find_cli(explicit=None):
    """Resolve the opencode CLI used for probes.

    Priority: --cli argument > OPENCODE_PROBE_CLI env var > the newest CLI
    bundled with the OpenCode Desktop app (its auth matches the in-app
    subscription) > `opencode` on PATH (may carry a stale workspace key and
    give false negatives for the go pool).
    """
    if explicit:
        return explicit
    env_cli = os.environ.get("OPENCODE_PROBE_CLI")
    if env_cli:
        return env_cli
    bundled = glob.glob(os.path.join(
        os.environ.get("APPDATA", ""), "ai.opencode.desktop", "cli", "*", "opencode-cli.exe"))
    if bundled:
        def ver_key(path):
            m = re.search(r"(\d+(?:\.\d+)+)", os.path.basename(os.path.dirname(path)))
            return tuple(int(p) for p in m.group(1).split(".")) if m else (0,)
        return max(bundled, key=ver_key)
    return "opencode"


def probe(model, timeout, cli):
    """Run one model with a one-word message; return (result, detail)."""
    cmd = [cli, "run", "-m", model, PING]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=timeout,
        )
    except FileNotFoundError:
        return "error", "opencode executable not found: %s" % cli
    except subprocess.TimeoutExpired:
        return "error", "probe timed out after %ss" % timeout
    text = ANSI.sub("", (proc.stdout or "") + "\n" + (proc.stderr or ""))
    return classify(proc.returncode, text)


def now_iso():
    return datetime.datetime.now().replace(microsecond=0).isoformat()


def parse_args():
    ap = argparse.ArgumentParser(add_help=True)
    ap.add_argument("--apply", action="store_true")
    ap.add_argument("--only", default="")
    ap.add_argument("--ttl", type=int, default=1200)
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--timeout", type=int, default=90)
    ap.add_argument("--cli", default="",
                    help="opencode CLI executable; default: auto-detect (bundled desktop CLI first)")
    return ap.parse_args()


def main():
    args = parse_args()
    with open(POOLS_PATH, encoding="utf-8") as fh:
        data = json.load(fh)

    only = {p.strip() for p in args.only.split(",") if p.strip()}
    pools = data.get("pools", {})
    now = datetime.datetime.now()
    changed = []
    rows = []

    for name, pool in pools.items():
        if only and name not in only:
            continue
        model = pool.get("model")
        if not model:
            continue

        if not args.force and pool.get("checked_at"):
            try:
                age = (now - datetime.datetime.fromisoformat(pool["checked_at"])).total_seconds()
            except ValueError:
                age = None
            if age is not None and age < args.ttl:
                rows.append((name, model, pool.get("status"), "cached", "%.0fs ago" % age))
                continue

        result, detail = probe(model, args.timeout, find_cli(args.cli))
        new_status = STATUS_FOR.get(result)
        before = pool.get("status")
        pool["probe_result"] = result
        pool["probe_detail"] = detail
        if new_status:
            # Only a conclusive result may refresh checked_at and change status.
            # An "error" must not cache a stale status for the whole TTL window.
            pool["checked_at"] = now.replace(microsecond=0).isoformat()
            if new_status != before:
                pool["status"] = new_status
                changed.append((name, before, new_status, detail))
        rows.append((name, model, before, result, detail))

    print("%-10s %-42s %-10s %-10s %s" % ("POOL", "MODEL", "BEFORE", "PROBE", "DETAIL"))
    for name, model, before, result, detail in rows:
        print("%-10s %-42s %-10s %-10s %s" % (name, model, before, result, detail))

    if args.apply:
        with open(POOLS_PATH, "w", encoding="utf-8", newline="\n") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        print("\napplied: pools.json updated")
        for name, before, after, detail in changed:
            print("  %-10s %s -> %s  (%s)" % (name, before, after, detail))
        if not changed:
            print("  no status changes")
    else:
        print("\ndry run (no --apply): pools.json untouched")

    return 0


if __name__ == "__main__":
    sys.exit(main())
