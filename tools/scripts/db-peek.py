# -*- coding: utf-8 -*-
"""Read-only SQLite inspector.

Usage:
  py.ps1 db-peek.py <db-path>                      # tables + row counts
  py.ps1 db-peek.py <db-path> <TableName>          # schema + first rows
  py.ps1 db-peek.py <db-path> "SELECT ..."         # arbitrary SQL (ro mode)

The database is opened with `mode=ro`, so nothing can be modified by accident.
"""
import os
import sqlite3
import sys

if len(sys.argv) < 2:
    print(__doc__)
    sys.exit(2)

db = sys.argv[1]
arg = sys.argv[2] if len(sys.argv) > 2 else None

print("DB exists:", os.path.exists(db), "|", os.path.abspath(db))
con = sqlite3.connect("file:" + db + "?mode=ro", uri=True)
cur = con.cursor()


def q(sql, params=()):
    try:
        cur.execute(sql, params)
        rows = cur.fetchall()
        cols = [d[0] for d in cur.description] if cur.description else []
        return cols, rows
    except Exception as e:
        return ["ERR"], [[str(e)]]


def peek_table(name):
    cols, rows = q(f'PRAGMA table_info("{name}")')
    print(f"=== {name} columns ===")
    for r in rows:
        print(f"  {r[1]} {r[2]}{' (pk)' if r[5] else ''}")
    _, rows = q(f'SELECT COUNT(*) FROM "{name}"')
    print(f"{name} count:", rows[0][0] if rows else "n/a")
    _, rows = q(f'SELECT * FROM "{name}" LIMIT 20')
    print(f"=== {name} first rows (up to 20) ===")
    for r in rows:
        print(" ", r)


if arg is None:
    _, rows = q("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
    print("=== TABLES ===")
    for (t,) in rows:
        _, n = q(f'SELECT COUNT(*) FROM "{t}"')
        print(f"  {t}: {n[0][0] if n else '?'} rows")
elif arg.strip().lower().startswith(("select", "pragma", "with", "explain")):
    cols, rows = q(arg)
    if cols == ["ERR"]:
        print("ERROR:", rows[0][0])
        sys.exit(1)
    print("cols:", cols)
    for r in rows[:100]:
        print(" ", r)
    if len(rows) > 100:
        print(f"... ({len(rows)} rows total, showing first 100)")
else:
    peek_table(arg)

con.close()
