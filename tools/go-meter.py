#!/usr/bin/env python3
"""Go pool meter: per-model consumption vs OpenCode Go limits.

Reads opencode's local SQLite DB and prints, for every model used on the
opencode-go provider, the rolling 5-hour / weekly / 30-day consumption as a
share of that model's Go limit (5h = 20% of monthly, weekly = 50%, monthly =
100%). Local numbers matched the Go console to within ~2% ($7.15 vs $7.32),
so this is good enough to decide when to rotate to another model.

Usage:  python go-meter.py            (table + verdict)
        python go-meter.py --agent    (only rows for agents in opencode.jsonc)
"""
import datetime
import json
import os
import sqlite3
import sys
import time

DB_CANDIDATES = [
    os.path.expanduser("~/.local/share/opencode/opencode.db"),
    os.path.join(os.environ.get("LOCALAPPDATA", ""), "share", "opencode", "opencode.db"),
]
DB = next((p for p in DB_CANDIDATES if os.path.exists(p)), DB_CANDIDATES[0])

# Monthly Go limits, USD, from https://opencode.ai/docs/go (per model).
LIMITS = {
    "glm-5.3-flash": 60, "glm-5.2": 60, "glm-5.1": 60, "kimi-k2.7-code": 60,
    "kimi-k2.6": 60, "qwen3.7-plus": 60, "qwen3.6-plus": 60, "minimax-m3": 60,
    "minimax-m2.7": 60, "deepseek-v4-flash": 60, "hy3": 60, "mimo-v2.5": 60,
    "longcat-2.0": 60, "muse-spark-1.2-contributor": 60,
    "muse-spark-1.3-contributor": 60, "deepseek-v4.1-flash": 60,
    "glm-5.3": 15, "kimi-k3": 15, "qwen3.8-max": 15, "qwen3.7-max": 30,
    "qwen3.8-flash": 30, "gpt-6-luna": 15, "gpt-5.6-luna": 15,
    "grok-4.6": 15, "grok-4.7": 15, "deepseek-v4-pro": 15, "hy4-preview": 30,
    "mimo-v2.5-pro": 15, "mimo-v2.6-pro": 15, "mimo-v2.6-flash": 15,
    "deepseek-v4-flash-vision-exp": 15,
}
CAP_5H, CAP_WEEK, CAP_MONTH = 0.2, 0.5, 1.0

COST = "SUM(CAST(json_extract(data,'$.cost') AS REAL))"
BASE = ("FROM message WHERE json_extract(data,'$.role')='assistant' "
        "AND json_extract(data,'$.providerID')='opencode-go' AND time_created >= {}")


def used(con, since_ms, model=None):
    sql = f"SELECT json_extract(data,'$.modelID') AS m, {COST} {BASE.format(since_ms)}"
    args = []
    if model:
        sql += " AND json_extract(data,'$.modelID')=?"
        args.append(model)
    row = con.execute(sql + " GROUP BY m", args).fetchall()
    return {m: c or 0.0 for m, c in row}


def main():
    if not os.path.exists(DB):
        print(f"DB not found: {DB}")
        return 1
    con = sqlite3.connect(f"file:{DB}?mode=ro", uri=True)
    now = int(time.time() * 1000)
    h5, d7, d30 = now - 5 * 3600 * 1000, now - 7 * 86400 * 1000, now - 30 * 86400 * 1000
    w5, w7, w30 = used(con, h5), used(con, d7), used(con, d30)

    print(f"Go meter @ {time.strftime('%Y-%m-%d %H:%M')}  (local estimate; console may differ ~2%)")
    print(f"{'model':<30}{'5h':>16}{'week':>16}{'30d':>16}  verdict")
    for m in sorted(w30, key=lambda k: -w5.get(k, 0)):
        lim = LIMITS.get(m, 60)
        c5, c7, c30 = w5.get(m, 0), w7.get(m, 0), w30.get(m, 0)
        p5, p7, p30 = c5 / (lim * CAP_5H), c7 / (lim * CAP_WEEK), c30 / (lim * CAP_MONTH)
        if p5 >= 1.0 or p7 >= 1.0 or p30 >= 1.0:
            verdict = "BLOCKED -> rotate agent now"
        elif p5 >= 0.5 or p7 >= 0.8 or p30 >= 0.8:
            verdict = "hot -> prefer the rotation alternative for long tasks"
        else:
            verdict = "ok"
        print(f"{m:<30}{f'${c5:.2f} {p5*100:3.0f}%':>16}{f'${c7:.2f} {p7*100:3.0f}%':>16}"
              f"{f'${c30:.2f} {p30*100:3.0f}%':>16}  {verdict}")
    total30 = sum(w30.values())
    print(f"\nTotal 30d metered usage: ${total30:.2f} (subscription is $10/mo; panels show the meter, not a bill)")
    con.close()
    print_pools()
    return 0


def print_pools():
    """Print the authoritative pool statuses from pools.json (see router.md)."""
    path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "pools.json")
    print("\n-- pools.json status (AUTHORITATIVE, checked before any delegation) --")
    stale = []
    now = datetime.datetime.now()
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
        for name, pool in data.get("pools", {}).items():
            note = (pool.get("note") or "").split(".")[0][:80]
            checked = pool.get("checked_at")
            age = None
            if checked:
                try:
                    age = (now - datetime.datetime.fromisoformat(checked)).total_seconds()
                except ValueError:
                    age = None
            if age is None or age > 3600:
                stale.append(name)
            stamp = "never" if age is None else "%.0fm ago" % (age / 60)
            print(f"  {name:<8} {pool.get('status', '?'):<10} {stamp:<9} {note}")
    except Exception as exc:  # noqa: BLE001 - diagnostic helper
        print(f"  pools.json unreadable: {exc}")
    if stale:
        print(f"  STALE probes (never / >60m): {', '.join(stale)}")
        print("  -> run tools/pool-probe.py --apply before delegating.")
    print("  WARNING: the account-level WEEKLY limit is invisible locally.")
    print("  If a delegation aborts at launch, trust the abort: set status=exhausted.")


if __name__ == "__main__":
    sys.exit(main())
