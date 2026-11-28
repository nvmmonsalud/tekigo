#!/usr/bin/env python3
"""Diff two extracted spec versions by 機能ID.

Usage: python3 tools/diff_spec.py data/spec/v1.1.json data/spec/v2.0.json --out data/spec/diff_v1.1_v2.0.json

Buckets: added, removed, renumbered (v2.0 note says "機能IDXXXから変更"), text_changed,
class_changed (per municipality type), unchanged. Whitespace-only text edits count as unchanged.
"""
import argparse, json, re
from pathlib import Path


def key_text(s):
    return re.sub(r"\s+", "", s or "")


def diff(a, b):
    A = {r["id"]: r for r in a["requirements"]}
    B = {r["id"]: r for r in b["requirements"]}
    renum = {old: new for new, r in B.items() for old in r["renumbered_from"]}
    added = sorted(set(B) - set(A))
    removed = sorted(set(A) - set(B))
    text_changed, class_changed, unchanged = [], [], []
    for k in sorted(set(A) & set(B)):
        t = key_text(A[k]["text"]) != key_text(B[k]["text"])
        c = {m: [A[k]["class"][m], B[k]["class"][m]] for m in B[k]["class"] if A[k]["class"].get(m) != B[k]["class"][m]}
        if t:
            text_changed.append(k)
        if c:
            class_changed.append({"id": k, "changes": c})
        if not t and not c:
            unchanged.append(k)
    return {
        "from": a["version"], "to": b["version"],
        "from_sha256": a["source"]["sha256"], "to_sha256": b["source"]["sha256"],
        "summary": {
            "from_count": len(A), "to_count": len(B), "added": len(added), "removed": len(removed),
            "renumbered": sum(1 for o in removed if o in renum), "text_changed": len(text_changed),
            "class_changed": len(class_changed), "unchanged": len(unchanged),
        },
        "added": added, "removed": removed,
        "renumbered": [{"from": o, "to": renum[o]} for o in removed if o in renum],
        "text_changed": text_changed, "class_changed": class_changed, "unchanged": unchanged,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("a"); ap.add_argument("b"); ap.add_argument("--out", required=True)
    x = ap.parse_args()
    d = diff(json.loads(Path(x.a).read_text()), json.loads(Path(x.b).read_text()))
    Path(x.out).write_text(json.dumps(d, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(d["summary"], ensure_ascii=False))
