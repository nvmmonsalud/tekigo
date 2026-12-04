#!/usr/bin/env python3
"""Build the 申請管理 envelope schema and one synthetic sample application per oracle intake case (TK-2c).

Run: python3 tools/make_applications.py            (writes the schema + data/fixtures/applications/I01…I20.json)
     python3 tools/make_applications.py --check    (exit 1 if either differs from a fresh build, or a stray file exists)

Contract: docs/contracts/SHINSEI-ENVELOPE.md. Request = {"shinsei": <申請管理 項目定義書 items>, "application":
<oracle application, unchanged>}. Response = oracle.check_application(...) + {"shinsei_status", "jichitai_comment"}.

* The schema's 14 item names, lengths, 必須/任意 and the two procedure names come from data/spec/shinsei_kanri.json
  (tools/extract_common.py); the document types and their labels from params/jidouteate_law.json. Nothing is retyped.
* Every expected result is computed by oracle.check_application and must equal the case's own hand-derived
  expectation in oracle/cases.py; the builder stops if they ever disagree.
* Synthetic values only: 市区町村コード 999999, SYN-prefixed numbers, operator SYN-OP-01. The schema enforces it.

Stdlib only, deterministic, offline. `validate()` is a small JSON Schema (2020-12 subset) checker: it supports exactly
the keywords this schema uses and refuses any other keyword instead of ignoring it.
"""
import argparse, hashlib, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from oracle.cases import INTAKE_CASES  # noqa: E402
from oracle.jidouteate import ORACLE, PARAMS_PATH, check_application  # noqa: E402

COMMON = ROOT / "data" / "spec" / "shinsei_kanri.json"
SCHEMA_OUT = ROOT / "data" / "spec" / "shinsei_envelope.schema.json"
APPS_OUT = ROOT / "data" / "fixtures" / "applications"
CONTRACT = "docs/contracts/SHINSEI-ENVELOPE.md"

# Synthetic constants (contract §4). Visibly fake by construction: no municipality has code 999999.
MUNICIPALITY = "999999"
PROCEDURE_CODE = "SYN-027-NINTEISEIKYU"
OPERATOR = "SYN-OP-01"
REVIEW_TIME = "09:00:00"
SYN_NUMBER = "^SYN[0-9]{12}$"
ASCII = "^[!-~]+$"                                       # 項目定義書 type X: printable half-width characters
DATE = "^[0-9]{4}-[0-9]{2}-[0-9]{2}$"                    # type DATE, as in the workbook's サンプル値 (2021-11-01)
TIME = "^[0-9]{2}:[0-9]{2}:[0-9]{2}$"                    # type TIME (09:00:00)
AS_OF_ITEM = "形式審査年月日"                             # the checker judges the law in force on this date (§3)
SHINSEI_STATUS = {"accept": "完了", "hold": "要再申請"}    # the mapping a reviewer can disagree with (§3)


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def sha256(p):
    return hashlib.sha256(Path(p).read_bytes()).hexdigest()


def render(doc):
    return json.dumps(doc, ensure_ascii=False, indent=1) + "\n"


def document_types():
    """Every document type any required_documents entry knows, sorted (the response's `missing` vocabulary)."""
    return sorted({r["type"] for e in load(PARAMS_PATH)["required_documents"] for r in e["value"]})


# ------------------------------------------------------------------------------------------------ schema
def shinsei_schema(items):
    by = {x["name"]: x for x in items}
    # The two flags are fixed for anything the checker may receive; tie each constant to the workbook's own words.
    for name, code, words in (("最新フラグ", "1", "1：最新である"), ("削除フラグ", "0", "0：未削除")):
        if words not in by[name]["definition"]:
            raise SystemExit(f"{name}: definition no longer says {words!r}; re-read the 項目定義書")
    fixed = {"市区町村コード": {"const": MUNICIPALITY},
             "受付番号": {"pattern": SYN_NUMBER},
             "最新フラグ": {"const": "1"},
             "手続コード": {"const": PROCEDURE_CODE},
             "手続名称": {"const": by["手続名称"]["sample"]},
             "手続名称通称": {"const": by["手続名称通称"]["sample"]},
             "宛名番号": {"pattern": SYN_NUMBER},
             "指定都市_行政区等コード": {"pattern": "^SYN[!-~]*$"},
             "削除フラグ": {"const": "0"},
             "操作者ID": {"const": OPERATOR}}
    props = {}
    for x in items:
        cond = "必須" if x["required"] else "任意"
        if x["name"] == AS_OF_ITEM:
            cond += " in the 項目定義書; required here (the checker's as_of)"
        p = {"description": f"{x['id']} {x['name']}: {x['definition']} (type {x['type_raw']}, 桁数 {x['length']}, {cond})",
             "type": "string", "maxLength": x["length"]}
        p.update({"X": {"pattern": ASCII}, "DATE": {"pattern": DATE}, "TIME": {"pattern": TIME}}.get(x["type"], {}))
        p.update(fixed.get(x["name"], {}))
        props[x["name"]] = p
    return {"type": "object", "additionalProperties": False,
            "required": [x["name"] for x in items if x["required"] or x["name"] == AS_OF_ITEM], "properties": props}


def build_schema(common):
    child = {"type": "object", "required": ["id", "birth_date"],
             "properties": {"id": {"type": "string"}, "birth_date": {"type": "string", "pattern": DATE},
                            "supported": {"type": "boolean"}, "in_care": {"type": "boolean"}}}
    household = {"type": "object", "required": ["id", "children", "claimant"],
                 "description": "oracle/jidouteate.py household shape, unchanged; synthetic ids only",
                 "properties": {"id": {"type": "string"}, "children": {"type": "array", "items": child},
                                "claimant": {"type": "object", "required": ["employee", "jan1_resident_here"],
                                             "properties": {"employee": {"type": "boolean"},
                                                            "jan1_resident_here": {"type": "object",
                                                                                   "additionalProperties": {"type": "boolean"}}}}}}
    application = {"type": "object", "additionalProperties": False, "required": ["household", "submitted"],
                   "description": "oracle.check_application input, unchanged (no names, addresses, My Number, images)",
                   "properties": {"household": household,
                                  "submitted": {"type": "array", "uniqueItems": True, "items": {"type": "string"}}}}
    response = {
        "type": "object", "additionalProperties": False,
        "required": ["status", "missing", "shinsei_status", "jichitai_comment"],
        "properties": {"status": {"enum": ["accept", "hold"]},
                       "missing": {"type": "array", "uniqueItems": True, "items": {"enum": document_types()}},
                       "shinsei_status": {"enum": [SHINSEI_STATUS["accept"], SHINSEI_STATUS["hold"]]},
                       "jichitai_comment": {"type": "string"}},
        "oneOf": [
            {"properties": {"status": {"const": "accept"}, "missing": {"maxItems": 0},
                            "shinsei_status": {"const": SHINSEI_STATUS["accept"]}, "jichitai_comment": {"const": ""}}},
            {"properties": {"status": {"const": "hold"}, "missing": {"minItems": 1},
                            "shinsei_status": {"const": SHINSEI_STATUS["hold"]},
                            "jichitai_comment": {"minLength": 1}}}]}
    official = [s["status"] for s in common["statuses"]]
    if not set(SHINSEI_STATUS.values()) <= set(official):
        raise SystemExit(f"{sorted(SHINSEI_STATUS.values())} not among the 0290008 statuses {official}")
    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "data/spec/shinsei_envelope.schema.json",
        "title": "Tekigō intake checker: 申請管理 envelope (児童手当 認定請求, synthetic)",
        "description": f"Request = this schema's root; response = $defs/response. Contract: {CONTRACT}. Generated by "
                       "tools/make_applications.py; do not edit by hand.",
        "x-tekigo": {"generator": "tools/make_applications.py", "contract": CONTRACT,
                     "inputs": {"items": {"path": "data/spec/shinsei_kanri.json", "sha256": sha256(COMMON)},
                                "law_params": {"path": "params/jidouteate_law.json", "sha256": sha256(PARAMS_PATH)}}},
        "type": "object", "additionalProperties": False, "required": ["shinsei", "application"],
        "properties": {"shinsei": {"$ref": "#/$defs/shinsei"}, "application": {"$ref": "#/$defs/application"}},
        "$defs": {"shinsei": shinsei_schema(common["items"]), "application": application, "response": response},
    }


# ------------------------------------------------------------------------------------------------ validator
ANNOTATIONS = {"$schema", "$id", "title", "description", "x-tekigo", "$defs"}
TYPES = {"object": dict, "array": list, "string": str, "boolean": bool}


def _pattern(p):
    # JSON Schema patterns are ECMA-262; Python's `$` also matches before a final newline, ECMA's does not.
    return p[:-1] + r"\Z" if p.endswith("$") and not p.endswith(r"\$") else p


def validate(instance, schema, ref=None):
    """Errors (list of str; empty = valid) of `instance` against `schema` (or its $defs/<ref>)."""
    errors = []

    def walk(x, s, path):
        unknown = set(s) - ANNOTATIONS - {"$ref", "type", "properties", "required", "additionalProperties", "enum",
                                          "const", "pattern", "minLength", "maxLength", "items", "minItems",
                                          "maxItems", "uniqueItems", "oneOf"}
        if unknown:
            raise ValueError(f"{path}: unsupported schema keyword(s) {sorted(unknown)}")
        if "$ref" in s:
            name = s["$ref"]
            if not name.startswith("#/$defs/"):
                raise ValueError(f"{path}: only local #/$defs refs are supported, got {name!r}")
            walk(x, schema["$defs"][name[len("#/$defs/"):]], path)
        if "type" in s and not (isinstance(x, TYPES[s["type"]]) and not (s["type"] != "boolean" and isinstance(x, bool))):
            errors.append(f"{path}: expected {s['type']}")
            return
        if "const" in s and x != s["const"]:
            errors.append(f"{path}: must be {s['const']!r}")
        if "enum" in s and x not in s["enum"]:
            errors.append(f"{path}: {x!r} not in {s['enum']}")
        if isinstance(x, str):
            if "maxLength" in s and len(x) > s["maxLength"]:
                errors.append(f"{path}: longer than {s['maxLength']}")
            if "minLength" in s and len(x) < s["minLength"]:
                errors.append(f"{path}: shorter than {s['minLength']}")
            if "pattern" in s and not re.search(_pattern(s["pattern"]), x):
                errors.append(f"{path}: {x!r} does not match {s['pattern']}")
        if isinstance(x, dict):
            for k in s.get("required", []):
                if k not in x:
                    errors.append(f"{path}: missing {k!r}")
            props = s.get("properties", {})
            for k, v in x.items():
                if k in props:
                    walk(v, props[k], f"{path}/{k}")
                elif s.get("additionalProperties") is False:
                    errors.append(f"{path}: unexpected key {k!r}")
                elif isinstance(s.get("additionalProperties"), dict):
                    walk(v, s["additionalProperties"], f"{path}/{k}")
        if isinstance(x, list):
            if "minItems" in s and len(x) < s["minItems"]:
                errors.append(f"{path}: fewer than {s['minItems']} items")
            if "maxItems" in s and len(x) > s["maxItems"]:
                errors.append(f"{path}: more than {s['maxItems']} items")
            if s.get("uniqueItems") and len({json.dumps(v, sort_keys=True) for v in x}) != len(x):
                errors.append(f"{path}: items not unique")
            if "items" in s:
                for i, v in enumerate(x):
                    walk(v, s["items"], f"{path}/{i}")
        if "oneOf" in s:
            ok = sum(1 for branch in s["oneOf"] if not validate_branch(x, branch, path))
            if ok != 1:
                errors.append(f"{path}: matches {ok} of the oneOf branches, need exactly 1")

    def validate_branch(x, branch, path):
        saved = len(errors)
        walk(x, branch, path)
        failed = len(errors) > saved
        del errors[saved:]
        return failed

    walk(instance, schema["$defs"][ref] if ref else schema, "#" if not ref else f"#/$defs/{ref}")
    return errors


# ------------------------------------------------------------------------------------------------ samples
def shinsei_result(result, as_of):
    """The 申請管理 half of the response, from the oracle's result (contract §3)."""
    if result["status"] == "accept":
        return {"shinsei_status": SHINSEI_STATUS["accept"], "jichitai_comment": ""}
    labels = {r["type"]: r["label_ja"] for r in ORACLE.param("required_documents", as_of)}
    return {"shinsei_status": SHINSEI_STATUS["hold"],
            "jichitai_comment": "不備書類種別: " + " / ".join(f"{t}（{labels[t]}）" for t in result["missing"])}


def shinsei_items(case, common):
    n, as_of = int(case["id"][1:]), case["as_of"]
    s = {x["name"]: x["sample"] for x in common["items"]}
    values = {"市区町村コード": MUNICIPALITY, "受付番号": "SYN" + as_of.replace("-", "") + f"{n:04d}", "最新フラグ": "1",
              "手続コード": PROCEDURE_CODE, "手続名称": s["手続名称"], "手続名称通称": s["手続名称通称"],
              "宛名番号": f"SYN{n:012d}", AS_OF_ITEM: as_of, "形式審査時刻": REVIEW_TIME, "削除フラグ": "0",
              "操作者ID": OPERATOR, "操作年月日": as_of, "操作時刻": REVIEW_TIME}
    # 指定都市_行政区等コード (任意) is omitted: 999999 is not a 指定都市.
    return {x["name"]: values[x["name"]] for x in common["items"] if x["name"] in values}


def build_application(case, common, schema):
    result = check_application(case["application"], case["as_of"])
    if result != case["expected"]:
        raise SystemExit(f"{case['id']}: oracle {result} != the case's expectation {case['expected']}")
    doc = {"kind": "tekigo.intake.application", "version": 1, "generator": "tools/make_applications.py",
           "contract": CONTRACT, "case": case["id"], "why": case["why"],
           "request": {"shinsei": shinsei_items(case, common), "application": case["application"]},
           "expected": {**result, **shinsei_result(result, case["as_of"])}}
    errs = validate(doc["request"], schema) + validate(doc["expected"], schema, "response")
    if errs:
        raise SystemExit(f"{case['id']}: generated sample breaks the schema: {errs}")
    return doc


def render_all():
    common = load(COMMON)
    schema = build_schema(common)
    apps = {f"{c['id']}.json": render(build_application(c, common, schema)) for c in INTAKE_CASES}
    return render(schema), apps


def write_all(root=None):
    """Write the schema and samples to the repo (root=None) or to root/ and root/applications/ (tests)."""
    schema_text, apps = render_all()
    schema_path = SCHEMA_OUT if root is None else Path(root) / SCHEMA_OUT.name
    apps_dir = APPS_OUT if root is None else Path(root) / "applications"
    apps_dir.mkdir(parents=True, exist_ok=True)
    schema_path.write_text(schema_text, encoding="utf-8")
    for name, text in apps.items():
        (apps_dir / name).write_text(text, encoding="utf-8")
    return schema_path, apps_dir, len(apps)


def check():
    schema_text, apps = render_all()
    stale = [] if SCHEMA_OUT.exists() and SCHEMA_OUT.read_text(encoding="utf-8") == schema_text else [SCHEMA_OUT]
    for name, text in apps.items():
        p = APPS_OUT / name
        if not p.exists() or p.read_text(encoding="utf-8") != text:
            stale.append(p)
    stray = sorted(p for p in APPS_OUT.glob("*") if p.name not in apps) if APPS_OUT.exists() else []
    for p in stale:
        print(f"stale: {p.relative_to(ROOT)}", file=sys.stderr)
    for p in stray:
        print(f"stray (not built from INTAKE_CASES): {p.relative_to(ROOT)}", file=sys.stderr)
    if stale or stray:
        print("run python3 tools/make_applications.py", file=sys.stderr)
        return 1
    print(f"{SCHEMA_OUT.relative_to(ROOT)} + {len(apps)} applications: up to date")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args(argv)
    if a.check:
        return check()
    schema_path, apps_dir, n = write_all()
    print(f"{schema_path.relative_to(ROOT)} + {n} applications in {apps_dir.relative_to(ROOT)}/")
    return 0


if __name__ == "__main__":
    sys.exit(main())
