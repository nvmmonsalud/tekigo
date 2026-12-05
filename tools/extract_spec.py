#!/usr/bin/env python3
"""Extract a 児童手当 標準仕様書 機能要件 workbook into normalized JSON.

Usage: python3 tools/extract_spec.py data/raw/<file>.xlsx --version v2.0 --out data/spec/v2.0.json

Deterministic, no network, no model. Requires openpyxl (read-only, data_only; macros are never executed).
Every row keeps a pointer back to its source cell row so a verdict can cite the spreadsheet.
"""
import argparse, datetime, hashlib, json, re, sys
from pathlib import Path

from openpyxl import load_workbook

# v1.1 writes optional as U+3007 (〇), v2.0 as U+25CB (○); both mean 標準オプション.
CLASS = {"◎": "required", "○": "optional", "〇": "optional", "×": "forbidden", "✕": "forbidden"}
NA = {"", "ー", "―", "-", "－", "—", "None"}
MUNI_KEYS = [("都道", "prefecture"), ("政令", "designated_city"), ("中核", "core_city"), ("一般", "general")]


def norm_mark(v):
    s = re.sub(r"\s+", "", str(v if v is not None else ""))
    if s in NA:
        return "na"
    if s in CLASS:
        return CLASS[s]
    marks = [CLASS[c] for c in s if c in CLASS]
    return "mixed:" + "+".join(marks) if marks else "raw:" + s


def excel_date(v):
    if isinstance(v, (int, float)) and v > 30000:
        return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(v))).isoformat()
    if isinstance(v, datetime.datetime):
        return v.date().isoformat()
    return None


def clean(v):
    return re.sub(r"\s+", "", str(v)) if v is not None else None


def extract(path, version):
    wb = load_workbook(path, data_only=True, read_only=True)
    ws = next(w for w in wb.worksheets if w.title in ("機能要件", "児童手当"))
    rows = list(ws.iter_rows(values_only=True))
    h = next(i for i, r in enumerate(rows[:8]) if r and "機能ID" in r)
    H = [clean(c) or "" for c in rows[h]]
    col = lambda name: next((i for i, c in enumerate(H) if c.startswith(name)), None)
    ci, ti = col("機能ID"), col("機能要件")
    # v1.0 layout: no per-municipality columns; the text sits in the column of its class
    # (実装必須機能 / 標準オプション機能 / 実装不可機能) and applies to every municipality type.
    by_class = None
    if ti is None:
        by_class = {"required": col("実装必須"), "optional": col("標準オプション"), "forbidden": col("実装不可")}
    muni = {} if by_class else {key: next(i for i, c in enumerate(H) if c.startswith(pfx)) for pfx, key in MUNI_KEYS}
    big, mid, small, name = col("大項目"), col("中項目"), col("小項目"), col("機能名称")
    rev, why, note, conf, old = col("改定種別"), col("要件の考え方"), col("備考"), col("適合基準日"), col("旧機能ID")
    out, carry = [], {}
    for n, r in enumerate(rows[h + 1:], start=h + 2):
        r = list(r) + [None] * (len(H) - len(r))
        if not r[ci]:
            continue
        for k, i in (("major", big), ("middle", mid), ("minor", small)):
            if i is not None and r[i]:
                carry[k] = clean(r[i])
        lineage = re.findall(r"機能ID\s*(0\d{6})\s*から変更", str(r[note] or "") if note is not None else "")
        if by_class:
            hits = [(k, r[i]) for k, i in by_class.items() if i is not None and norm_mark(r[i]) == "raw:" + re.sub(r"\s+", "", str(r[i]))]
            k, text = hits[0] if len(hits) == 1 else ("raw:ambiguous", " / ".join(str(t) for _, t in hits))
            classes = {m: k for _, m in MUNI_KEYS}
            classes_raw = {m: f"(v1.0 column {k})" for _, m in MUNI_KEYS}
        else:
            text = r[ti]
            classes = {k: norm_mark(r[i]) for k, i in muni.items()}
            classes_raw = {k: (str(r[i]).strip() if r[i] is not None else None) for k, i in muni.items()}
        out.append({
            "id": str(r[ci]).strip(),
            "old_id": clean(r[old]) if old is not None and r[old] not in (None, "ー", "―") else None,
            "renumbered_from": lineage,
            "path": [carry.get("major"), carry.get("middle"), carry.get("minor")],
            "name": clean(r[name]) if name is not None else None,
            "text": str(text or "").strip(),
            "class": classes,
            "class_raw": classes_raw,
            "rationale": (str(r[why]).strip() if why is not None and r[why] else None),
            "revision_note": (str(r[note]).strip() if note is not None and r[note] else None),
            "revision_kind": (clean(r[rev]) if rev is not None and r[rev] else None),
            "conformance_date": excel_date(r[conf]) if conf is not None else None,
            "source_row": n,
        })
    wb.close()
    return {
        "business": "児童手当", "business_id": "027", "version": version,
        "title": next((x for x in (rows[0] or []) if x), None),
        "source": {"file": Path(path).name, "sha256": hashlib.sha256(Path(path).read_bytes()).hexdigest(), "sheet": ws.title},
        "count": len(out), "requirements": out,
    }


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("xlsx"); ap.add_argument("--version", required=True); ap.add_argument("--out", required=True)
    a = ap.parse_args()
    spec = extract(a.xlsx, a.version)
    ids = [x["id"] for x in spec["requirements"]]
    if len(ids) != len(set(ids)):
        sys.exit(f"duplicate 機能ID in {a.xlsx}")
    Path(a.out).write_text(json.dumps(spec, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
    print(f"{a.version}: {spec['count']} requirements -> {a.out}")
