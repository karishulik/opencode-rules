# -*- coding: utf-8 -*-
"""JSONC validator using a comment-aware state machine.

Does not naively strip `//` (which would break strings like "https://...").
Prints the JSON parse error with line/column, or the value at an optional
dot-path.

Usage:
  py.ps1 jsonc-check.py <path-to-file.jsonc/json> [dotted.path.to.value]
"""
import json
import sys


def strip_jsonc(text):
    out = []
    in_str = False
    esc = False
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if in_str:
            out.append(c)
            if esc:
                esc = False
            elif c == "\\":
                esc = True
            elif c == '"':
                in_str = False
            i += 1
            continue
        if c == '"':
            in_str = True
            out.append(c)
            i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "/":
            while i < n and text[i] != "\n":
                i += 1
            continue
        if c == "/" and i + 1 < n and text[i + 1] == "*":
            i += 2
            while i + 1 < n and not (text[i] == "*" and text[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(c)
        i += 1
    return "".join(out)


def get_path(obj, dotted):
    cur = obj
    for part in dotted.split("."):
        if isinstance(cur, dict):
            if part in cur:
                cur = cur[part]
            else:
                matches = [k for k in cur if k.lower() == part.lower()]
                if not matches:
                    return f"<no key '{part}' in {list(cur)[:10]}...>"
                cur = cur[matches[0]]
        elif isinstance(cur, list):
            try:
                cur = cur[int(part)]
            except (ValueError, IndexError):
                return f"<bad index '{part}'>"
        else:
            return f"<cannot descend into {type(cur).__name__} at '{part}'>"
    return cur


path = sys.argv[1]
txt = open(path, encoding="utf-8-sig").read()
try:
    data = json.loads(strip_jsonc(txt))
except json.JSONDecodeError as e:
    print(f"INVALID JSONC: {path}: line {e.lineno}, col {e.colno}: {e.msg}")
    sys.exit(2)
print("valid JSONC:", path)
print("top-level keys:", list(data.keys()) if isinstance(data, dict) else type(data).__name__)
if len(sys.argv) > 2:
    print(f"{sys.argv[2]} =", get_path(data, sys.argv[2]))
