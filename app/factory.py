"""Tekigō factory driver (TK-6): spec slice -> work items + Paperclip issue payloads, and the offline replay builder.

    python3 -m app.factory plan   --spec v1.1 --slice data/spec/slice.json --municipality general   [--out F] [--check]
    python3 -m app.factory revise --from v1.1 --to v2.0 [--slice S] [--municipality general]        [--out F] [--check]
    python3 -m app.factory replay --from factory/recorded/ [--from LAYER2 ...] [--out SUT_DIR] [--plan factory/plan.json]

`plan`   one work item per 中項目 of the slice's `role: build` IDs that are ◎/○ for the municipality type in that
         spec version. Each item carries its IDs, class, law params (+ the oracle functions and mutants that check
         them), the citation rule, the "must NOT implement" list (every `role: forbidden` ID), and the Paperclip issue
         payload (`title`, `description`) it would create. `role: audit` IDs are never planned.
`revise` the same, for the IDs affected between two spec versions only: added, removed/renumbered (retire),
         text changed, class changed for the municipality type, or law params changed between the two spec dates
         (the case a text diff misses). Everything else is listed as carried forward.
`replay` applies recorded builder outputs (factory/README.md) into a fresh SUT dir: files + merged `mapping.json`
         (validated with app.contracts) + `replay.json` provenance. The offline path for rehearsals.

Stdlib only, deterministic (no timestamps, sorted everywhere), offline. This module NEVER calls the Paperclip API
or a model: the board posts the `issue` payloads.
"""
import argparse
import hashlib
import json
import os
import re
import sys
import tempfile
from pathlib import Path

if __package__ in (None, ""):                                   # `python3 app/factory.py ...`
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.contracts import (CLASSES, ID_RE, MUNICIPALITY_TYPES, RESERVED_KEYS, SCHEMA_VERSION, ContractError,  # noqa: E402
                           validate_law_params, validate_mapping, validate_slice, validate_spec, validate_spec_diff)

ROOT = Path(__file__).resolve().parents[1]
SPEC_DIR = ROOT / "data" / "spec"
FACTORY_DIR = ROOT / "factory"
DEFAULT_SLICE = SPEC_DIR / "slice.json"
DEFAULT_PARAMS = ROOT / "params" / "jidouteate_law.json"
DEFAULT_PLAN = FACTORY_DIR / "plan.json"
DEFAULT_RECORDED = FACTORY_DIR / "recorded"

PLAN_VERSION = 1
RECORD_VERSION = 1
SUT_DIR = "jidou-kit"

# Spec dates from the 改定履歴シート (data/SOURCES.md). `revise` compares the law params in force on these two dates.
SPEC_DATES = {"v1.0": "2022-08-31", "v1.1": "2023-03-31", "v2.0": "2024-10-31"}

# CLAIMS.md / TK-3: struck-through (0270023, 0270074) or struck-through blank (0270321) v1.1 rows. They are not real
# removals and never get a work item, whatever the slice says.
DEAD_ROWS = frozenset({"0270023", "0270074", "0270321"})

CLASS_MARK = {"required": "◎", "optional": "○", "forbidden": "×", "na": "ー"}
MUNICIPALITY_JA = {"prefecture": "都道府県", "designated_city": "指定都市", "core_city": "中核市", "general": "一般市区町村"}

# Reference oracle per business: law param -> the oracle/jidouteate.py functions whose answer depends on it.
# Read off the Oracle methods that call self.param(<name>); test_factory pins that every cited param is covered.
ORACLE_CHECKS = {
    "027": {
        "module": "oracle.jidouteate",
        "generator": "oracle.jidouteate.generate_households(n, seed=20241001)",
        "params": {
            "age_reckoning": ("monthly_amount", "explain", "required_documents"),
            "amount_by_age_and_order": ("monthly_amount", "explain"),
            "eligible_child_age_cap": ("monthly_amount", "explain", "required_documents"),
            "third_child_sibling_rule": ("monthly_amount", "explain", "required_documents"),
            "third_child_sibling_age_cap": ("monthly_amount", "explain", "required_documents"),
            "income_limit": ("monthly_amount", "explain"),
            "income_upper_limit": ("monthly_amount", "explain"),
            "tokurei_kyufu": ("monthly_amount", "explain"),
            "payment_months": ("payment_months",),
            "required_documents": ("required_documents", "check_application"),
        },
    },
}

CITATION_RULE = (
    "Put a line comment `# 機能ID: <id>` (one ID per line) on the function, class or route handler that implements "
    "each ID, and on every test that proves it. Register each ID in `mapping.json` at the SUT root as "
    "`{kind: code|route|screen, ref: \"path.py:symbol\" or route or screen id, tests: [\"tests/test_x.py::Case::test_y\"]}`; "
    "a ○ ID you do not adopt is `{kind: not_adopted, ref: \"<reason>\", tests: []}`. Validate it with "
    "`python3 -m app.contracts Mapping mapping.json`. A citation on code no test exercises proves nothing. Every "
    "route and handler must map to a ◎/○ ID of this work item; anything else, and any ID on the must-NOT list, is "
    "FORBIDDEN_PRESENT (whitelist rule, 基本方針 §5.1.4).")

# TK-2c: the work item that receives the 申請管理 hand-off points at the envelope contract. The citation rule is unchanged.
CONTRACT_NOTES = {
    "027-1.1": {"doc": "docs/contracts/SHINSEI-ENVELOPE.md", "schema": "data/spec/shinsei_envelope.schema.json",
                "samples": "data/fixtures/applications/",
                "note": "Input is the 申請管理 envelope `{shinsei, application}` (official item names, synthetic values); "
                        "output is the `check_application` result plus `shinsei_status` (完了 | 要再申請) and "
                        "`jichitai_comment`. On 要再申請, register the 返戻・保留 (0270203) with the missing document "
                        "types and print this work item's 返戻・保留 notice."},
}


class FactoryError(ValueError):
    """Bad input to the factory driver (not a contract violation of a frozen type)."""


def _need(cond, msg):
    if not cond:
        raise FactoryError(msg)


# ------------------------------------------------------------------------------------------------ helpers
def load_json(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        raise FactoryError(f"no such file: {path}") from None
    except json.JSONDecodeError as e:
        raise FactoryError(f"{path}: not JSON ({e})") from None


def sha256_file(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sha256_json(doc):
    return hashlib.sha256(json.dumps(doc, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def rel(path):
    """Repo-relative posix path when inside the repo (keeps outputs identical across worktrees)."""
    p = Path(path).resolve()
    try:
        return p.relative_to(ROOT).as_posix()
    except ValueError:
        return str(path)


def spec_path(v):
    p = Path(v)
    return p if p.suffix == ".json" else SPEC_DIR / f"{v}.json"


def render(doc):
    return json.dumps(doc, ensure_ascii=False, indent=1) + "\n"


def section_key(path_part):
    """'1.1認定請求受付' -> ('1.1', '認定請求受付'); '1.2.認定審査' -> ('1.2', '認定審査')."""
    m = re.match(r"^(\d+(?:\.\d+)*)\.?\s*(.*)$", path_part or "")
    _need(m, f"cannot read a section number from {path_part!r}")
    return m.group(1), m.group(2)


def _section_sort(key):
    return tuple(int(x) for x in key.split("-", 1)[1].split("."))


def oracle_info(business_id):
    return ORACLE_CHECKS.get(business_id)


def mutants_by_id(business_id):
    """機能ID -> sorted mutant names from oracle/mutants.py (児童手当 only)."""
    if business_id != "027":
        return {}
    from oracle.mutants import MUTANTS
    out = {}
    for name in sorted(MUTANTS):
        for i in MUTANTS[name][1]:
            out.setdefault(i, []).append(name)
    return out


def short_value(v, limit=160):
    s = json.dumps(v, ensure_ascii=False, sort_keys=True)
    return s if len(s) <= limit else s[:limit] + " … (full value in the params file)"


# ------------------------------------------------------------------------------------------------ inputs
class Inputs:
    """Validated spec(s), slice and law params, plus the lookups both `plan` and `revise` need."""

    def __init__(self, spec_paths, slice_path, params_path, municipality):
        _need(municipality in MUNICIPALITY_TYPES, f"municipality must be one of {MUNICIPALITY_TYPES}, got {municipality!r}")
        self.municipality = municipality
        self.specs = {}
        self.provenance = {}
        for p in spec_paths:
            doc = validate_spec(load_json(p))
            self.specs[doc["version"]] = doc
            self.provenance[f"spec {doc['version']}"] = {"path": rel(p), "sha256": sha256_file(p)}
        bids = {d["business_id"] for d in self.specs.values()}
        _need(len(bids) == 1, f"specs are for different businesses: {sorted(bids)}")
        self.business_id = bids.pop()
        self.business = next(iter(self.specs.values()))["business"]
        self.slice = validate_slice(load_json(slice_path))
        self.provenance["slice"] = {"path": rel(slice_path), "sha256": sha256_file(slice_path)}
        self.params_path = params_path
        self.params = validate_law_params(load_json(params_path))
        self.provenance["law_params"] = {"path": rel(params_path), "sha256": sha256_file(params_path)}
        self.reqs = {v: {r["id"]: r for r in d["requirements"]} for v, d in self.specs.items()}
        self.roles = {}
        for it in self.slice["items"]:
            _need(it["id"] not in self.roles, f"slice lists {it['id']} twice")
            self.roles[it["id"]] = it
            for p in it["law_params"]:
                _need(p in self.params, f"slice {it['id']} names law param {p!r}, absent from {rel(params_path)}")
        self.oracle = oracle_info(self.business_id)
        if self.oracle:
            missing = sorted({p for it in self.slice["items"] for p in it["law_params"]} - set(self.oracle["params"]))
            _need(not missing, f"law params with no oracle function mapped in ORACLE_CHECKS: {missing}")
        self.mutants = mutants_by_id(self.business_id)

    def ids_with_role(self, role):
        return sorted(i for i, it in self.roles.items() if it["role"] == role and i not in DEAD_ROWS)

    def audit_count(self):
        return sum(1 for it in self.roles.values() if it["role"] == "audit")

    def klass(self, version, fid):
        r = self.reqs[version].get(fid)
        return r and r["class"][self.municipality]

    def scope(self, version):
        """(planned ids, excluded [{id, reason}]) of the slice's build IDs for one spec version."""
        planned, excluded = [], []
        for fid in self.ids_with_role("build"):
            c = self.klass(version, fid)
            if c is None:
                excluded.append({"id": fid, "reason": f"not in {version}"})
            elif c in ("required", "optional"):
                planned.append(fid)
            elif c == "forbidden":
                pass                                             # goes to must_not_implement
            elif c == "na":
                excluded.append({"id": fid, "reason": f"ー (na) for {self.municipality} in {version}: do not implement"})
            else:
                excluded.append({"id": fid, "reason": f"class {c!r} in {version} is an extractor escape: needs a "
                                                       f"human decision, never guessed"})
        return planned, excluded

    def must_not(self, version):
        out = []
        for fid in sorted(set(self.ids_with_role("forbidden")) |
                          {i for i in self.ids_with_role("build") if self.klass(version, i) == "forbidden"}):
            r = self.reqs[version].get(fid)
            c = r and r["class"][self.municipality]
            out.append({"id": fid, "class": c, "text": r and r["text"],
                        "reason": f"{CLASS_MARK.get(c, c)} ({c}) for {self.municipality} in {version}: implementing it "
                                  f"is FORBIDDEN_PRESENT" if c else f"slice role forbidden (not in {version})"})
        return out

    def law_block(self, names):
        """{param: {oracle: [...], entries: [{effective_from, value, source_url}]}} for the given params."""
        out = {}
        for n in sorted(names):
            out[n] = {"oracle": list(self.oracle["params"][n]) if self.oracle else [],
                      "entries": [{"effective_from": e["effective_from"], "value": e["value"],
                                   "source_url": e["source_url"]} for e in self.params[n]]}
        return out

    def id_entry(self, version, fid):
        r = self.reqs[version][fid]
        lp = self.roles[fid]["law_params"]
        fns = sorted({f for p in lp for f in self.oracle["params"][p]}) if self.oracle else []
        return {"id": fid, "class": r["class"][self.municipality], "name": r["name"], "text": r["text"],
                "conformance_date": r.get("conformance_date"), "law_params": list(lp), "oracle": fns,
                "mutants": self.mutants.get(fid, []) if lp else []}

    def ctx(self, version):
        return {"business": self.business, "business_id": self.business_id, "spec_version": version,
                "municipality": self.municipality, "must_not": self.must_not(version), "oracle": self.oracle,
                "params_path": rel(self.params_path)}


def _group(entries, path_of, business_id):
    groups = {}
    for e in entries:
        path = path_of(e["id"])
        num, label = section_key(path[1])
        key = f"{business_id}-{num}"
        g = groups.setdefault(key, {"key": key, "section": [path[0], path[1]], "label": label, "ids": []})
        _need(g["section"] == [path[0], path[1]], f"{key}: two section titles {g['section']} / {path[:2]}")
        g["ids"].append(e)
    return [groups[k] for k in sorted(groups, key=_section_sort)]


def _finish(item, inp, ctx, mode, extra=None):
    names = sorted({p for e in item["ids"] for p in e["law_params"]})
    item["law_params"] = inp.law_block(names)
    if extra:
        item.update(extra)
    if item["key"] in CONTRACT_NOTES:
        item["contract"] = dict(CONTRACT_NOTES[item["key"]])
    item["sha256"] = sha256_json(item)
    item["issue"] = {"title": issue_title(item, ctx, mode), "description": issue_description(item, ctx, mode)}
    return item


# ------------------------------------------------------------------------------------------------ plan
def build_plan(spec="v1.1", slice_path=DEFAULT_SLICE, params_path=DEFAULT_PARAMS, municipality="general"):
    sp = spec_path(spec)
    inp = Inputs([sp], slice_path, params_path, municipality)
    version = next(iter(inp.specs))
    planned, excluded = inp.scope(version)
    ctx = inp.ctx(version)
    entries = [inp.id_entry(version, i) for i in planned]
    items = [_finish(g, inp, ctx, "plan") for g in _group(entries, lambda i: inp.reqs[version][i]["path"], inp.business_id)]
    plan = {
        "kind": "tekigo.factory.plan", "plan_version": PLAN_VERSION, "generator": "app/factory.py plan",
        "business": inp.business, "business_id": inp.business_id, "spec_version": version,
        "municipality_type": municipality, "inputs": inp.provenance, "citation_rule": CITATION_RULE,
        "must_not_implement": ctx["must_not"], "excluded": excluded,
        "counts": {"work_items": len(items), "ids": len(entries),
                   "by_class": {c: sum(1 for e in entries if e["class"] == c) for c in ("required", "optional")},
                   "excluded": len(excluded), "must_not_implement": len(ctx["must_not"]),
                   "audit_not_planned": inp.audit_count()},
        "work_items": items,
    }
    return validate_plan(plan)


# ------------------------------------------------------------------------------------------------ revise
def _in_force(entries, d):
    live = [e for e in entries if e["effective_from"] <= d]
    return live[-1] if live else None


def law_changes(params, d_from, d_to):
    """{param: {from, to, effective_in_window}} for params whose in-force value differs between the two dates."""
    out = {}
    for name in sorted(k for k in params if k not in RESERVED_KEYS):
        entries = params[name]
        a, b = _in_force(entries, d_from), _in_force(entries, d_to)
        if (a is None) != (b is None) or (a is not None and a["value"] != b["value"]):
            out[name] = {"from": a and {"effective_from": a["effective_from"], "value": a["value"]},
                         "to": b and {"effective_from": b["effective_from"], "value": b["value"]},
                         "effective_in_window": [e["effective_from"] for e in entries
                                                 if d_from < e["effective_from"] <= d_to]}
    return out


def build_revise(v_from="v1.1", v_to="v2.0", slice_path=DEFAULT_SLICE, params_path=DEFAULT_PARAMS,
                 municipality="general", diff_path=None, date_from=None, date_to=None):
    inp = Inputs([spec_path(v_from), spec_path(v_to)], slice_path, params_path, municipality)
    _need(v_from in inp.specs and v_to in inp.specs and v_from != v_to, f"need two spec versions, got {v_from} {v_to}")
    diff_path = Path(diff_path) if diff_path else SPEC_DIR / f"diff_{v_from}_{v_to}.json"
    diff = validate_spec_diff(load_json(diff_path))
    _need((diff["from"], diff["to"]) == (v_from, v_to), f"{rel(diff_path)} is {diff['from']}→{diff['to']}")
    for side, v in (("from_sha256", v_from), ("to_sha256", v_to)):
        _need(diff[side] == inp.specs[v]["source"]["sha256"], f"{rel(diff_path)} {side} does not match spec {v}")
    inp.provenance["diff"] = {"path": rel(diff_path), "sha256": sha256_file(diff_path)}
    date_from = date_from or SPEC_DATES.get(v_from)
    date_to = date_to or SPEC_DATES.get(v_to)
    _need(date_from and date_to, f"no spec date for {v_from}/{v_to}: pass --from-date/--to-date")
    changed_params = law_changes(inp.params, date_from, date_to)

    text_changed = set(diff["text_changed"])
    renum_to = {r["from"]: r["to"] for r in diff["renumbered"]}
    renum_from = {r["to"]: r["from"] for r in diff["renumbered"]}
    in_from, _ = inp.scope(v_from)
    in_to, excluded_to = inp.scope(v_to)
    in_from, in_to = set(in_from), set(in_to)
    ctx = inp.ctx(v_to)
    entries, carried = [], []
    for fid in sorted(in_from | in_to):
        _need(fid not in DEAD_ROWS, f"{fid} is a dead v1.1 row (CLAIMS.md) and must never be planned")
        c_from, c_to = inp.klass(v_from, fid), inp.klass(v_to, fid)
        changes, lp_changed = [], sorted(p for p in inp.roles[fid]["law_params"] if p in changed_params)
        if fid in in_to:
            e = inp.id_entry(v_to, fid)
            if fid not in inp.reqs[v_from]:
                action = "implement"
                changes.append(f"new in {v_to}" + (f" (renumbered from {renum_from[fid]})" if fid in renum_from else ""))
            elif fid not in in_from:
                action = "implement"
                changes.append(f"class {c_from} → {c_to} for {municipality}: now in scope")
            else:
                if fid in text_changed:
                    changes.append("requirement text changed")
                    e["text_from"] = inp.reqs[v_from][fid]["text"]
                if c_from != c_to:
                    changes.append(f"class {c_from} → {c_to} for {municipality}" +
                                   (": now ◎, a not_adopted declaration no longer conforms" if c_to == "required" else ""))
                if lp_changed:
                    changes.append("law params changed: " + ", ".join(lp_changed))
                if not changes:
                    carried.append(fid)
                    continue
                action = "re-prove"
            if fid in renum_from:
                e["renumbered_from"] = renum_from[fid]
        else:                                                    # in the v_from plan, out of the v_to plan
            r = inp.reqs[v_from][fid]
            e = {"id": fid, "class": c_to, "name": r["name"], "text": r["text"], "conformance_date": None,
                 "law_params": [], "oracle": [], "mutants": []}
            action = "retire"
            if c_to is None:
                to = renum_to.get(fid)
                if to:
                    e["renumbered_to"] = to
                    note = "" if to in in_to else f"; {to} is {inp.klass(v_to, to)} for {municipality}: do not re-implement"
                    changes.append(f"removed in {v_to}, renumbered to {to}{note}")
                else:
                    changes.append(f"removed in {v_to}")
            else:
                changes.append(f"class {c_from} → {c_to} for {municipality}: out of scope")
        e.update({"action": action, "changes": changes, "class_from": c_from, "law_params_changed": lp_changed})
        entries.append(e)

    def path_of(fid):
        return (inp.reqs[v_to].get(fid) or inp.reqs[v_from][fid])["path"]

    items = [_finish(g, inp, ctx, "revise", {"revision": {"from": v_from, "to": v_to}})
             for g in _group(entries, path_of, inp.business_id)]
    actions = ("implement", "re-prove", "retire")
    doc = {
        "kind": "tekigo.factory.revise", "plan_version": PLAN_VERSION, "generator": "app/factory.py revise",
        "business": inp.business, "business_id": inp.business_id, "spec_version": v_to, "from_spec_version": v_from,
        "municipality_type": municipality, "inputs": inp.provenance,
        "law_dates": {"from": date_from, "to": date_to, "source": "改定履歴シート dates, data/SOURCES.md"},
        "law_params_changed": changed_params, "citation_rule": CITATION_RULE,
        "must_not_implement": ctx["must_not"],
        "excluded": [x for x in excluded_to if x["id"] in inp.reqs[v_to]],   # removed IDs are retire items or out of scope
        "counts": {"work_items": len(items), "affected_ids": len(entries),
                   "by_action": {a: sum(1 for e in entries if e["action"] == a) for a in actions},
                   "carried_forward": len(carried), "must_not_implement": len(ctx["must_not"]),
                   "audit_not_planned": inp.audit_count()},
        "carried_forward": carried,
        "work_items": items,
    }
    return validate_plan(doc)


# ------------------------------------------------------------------------------------------------ issue payloads
def _quote(text):
    if not text:
        return "> (blank in the official workbook)"
    return "\n".join("> " + ln if ln else ">" for ln in text.splitlines())


def _class_label(c):
    return f"{CLASS_MARK.get(c, '?')} {c}" if c else "— (absent)"


def issue_title(item, ctx, mode):
    n = len(item["ids"])
    head = (f"Tekigō build {item['key']} {item['label']}" if mode == "plan" else
            f"Tekigō revise {item['revision']['from']}→{item['revision']['to']} {item['key']} {item['label']}")
    return f"{head} ({ctx['business']} {ctx['spec_version']}, {ctx['municipality']}): {n} 機能ID{'s' if n != 1 else ''}"


def issue_description(item, ctx, mode):
    muni = f"{ctx['municipality']} ({MUNICIPALITY_JA[ctx['municipality']]})"
    L = []
    if mode == "plan":
        L.append(f"**Build {item['key']}: {' / '.join(item['section'])}** — {ctx['business']} spec "
                 f"{ctx['spec_version']}, municipality type {muni}.")
    else:
        rv = item["revision"]
        L.append(f"**Revise {item['key']}: {' / '.join(item['section'])}** — {ctx['business']} {rv['from']} → "
                 f"{rv['to']}, municipality type {muni}. Only the affected 機能IDs below; every other ID carries "
                 f"forward with its evidence.")
    L += ["", "The product is the **intake checker** (`docs/TEAMMATE-IDEA.md`): synthetic application in, required "
          "documents per household, 返戻・保留 with the missing document types, no approval while a defect remains. "
          f"Generated by `app/factory.py {mode}` (work item sha256 `{item['sha256'][:12]}`); do not edit by hand.",
          "", "### 機能IDs in this work item", "",
          "| 機能ID | class | " + ("action | " if mode == "revise" else "") + "law params | oracle |",
          "|---|---|" + ("---|" if mode == "revise" else "") + "---|---|"]
    for e in item["ids"]:
        row = f"| `{e['id']}` | {_class_label(e['class'])} | "
        if mode == "revise":
            row += f"{e['action']} | "
        row += (", ".join(f"`{p}`" for p in e["law_params"]) or "—") + " | "
        row += (", ".join(f"`{f}`" for f in e["oracle"]) or "—") + " |"
        L.append(row)
    cite = [e["id"] for e in item["ids"] if e.get("action") != "retire"]
    gone = [e["id"] for e in item["ids"] if e.get("action") == "retire"]
    L.append("")
    if cite:
        L.append(f"Cite exactly these: {', '.join(f'`機能ID: {i}`' for i in cite)} — in code **and** in tests.")
    if gone:
        L.append(f"Stop citing these (retired): {', '.join(f'`{i}`' for i in gone)}.")
    L.append("")
    for e in item["ids"]:
        L.append(f"#### `{e['id']}` {_class_label(e['class'])}" + (f" — {e['action']}" if mode == "revise" else ""))
        if mode == "revise":
            L.append("Changes: " + "; ".join(e["changes"]) + ".")
        if e.get("renumbered_from"):
            L.append(f"Renumbered from `{e['renumbered_from']}`: re-cite as `{e['id']}`; the old ID must no longer "
                     f"be cited or mapped.")
        if e.get("action") == "retire":
            L.append(f"Remove `機能ID: {e['id']}` citations and its `mapping.json` entry. A cited ID outside "
                     f"{ctx['spec_version']} is FORBIDDEN_PRESENT.")
        if e["class"] == "optional":
            L.append("○ optional: implement it, or declare it `not_adopted` in `mapping.json` with the reason.")
        if e.get("conformance_date"):
            L.append(f"適合基準日: {e['conformance_date']}.")
        if e.get("text_from") is not None:
            L += ["Before:", _quote(e["text_from"]), "Now:"]
        L += [_quote(e["text"]), ""]
    if item["law_params"]:
        L += ["### Law parameters (cited in `" + ctx["params_path"] + "`; never hard-code a number not in it)", ""]
        for name, p in item["law_params"].items():
            users = [e["id"] for e in item["ids"] if name in e["law_params"]]
            L.append(f"- `{name}` (IDs {', '.join(users)}; oracle: {', '.join(p['oracle']) or 'none'})")
            for en in p["entries"]:
                L.append(f"  - from {en['effective_from']}: `{short_value(en['value'])}` — {en['source_url']}")
        L.append("")
        if ctx["oracle"]:
            law_ids = [e for e in item["ids"] if e["law_params"]]
            L += ["**Law-linked IDs must agree with the reference oracle.** For "
                  + ", ".join(f"`{e['id']}`" for e in law_ids)
                  + f": your tests must compare your code with `{ctx['oracle']['module']}` on generated households "
                  f"(`{ctx['oracle']['generator']}`) for dates on both sides of each effective date above, within the "
                  "oracle's domain (`oracle/README.md`; earlier dates raise `OutOfDomain`), and pass. The prover "
                  "re-runs that comparison. Its sabotage step breaks these rules for the ID (names from "
                  "`oracle/mutants.py`); a suite that would not notice the rule broken does not prove the ID:", ""]
            for e in law_ids:
                L.append(f"- `{e['id']}`: " + (", ".join(f"`{m}`" for m in e["mutants"]) or "no named mutant yet"))
            L.append("")
    if item.get("contract"):
        c = item["contract"]
        L += ["### Input/output contract", "", f"{c['note']} Contract: `{c['doc']}`; schema: `{c['schema']}`; "
              f"samples: `{c['samples']}`.", ""]
    L += ["### Must NOT implement", ""]
    for m in ctx["must_not"]:
        txt = (m["text"] or "").splitlines()[0] if m["text"] else ""
        L.append(f"- `{m['id']}` — {m['reason']}." + (f" 「{txt}」" if txt else ""))
    L += ["- Any feature, route or handler that does not map to a ◎/○ 機能ID of this work item.", "",
          "### Citation rule", "", CITATION_RULE, "",
          "### Acceptance", "",
          "- Keep Chinese out of all generated files and filenames. Write in English and use Japanese where the product requires it.",
          f"- Code under the SUT dir `{SUT_DIR}/`; Python 3.9+ stdlib only; tests pass offline with "
          "`HOME=$(mktemp -d) python3 -m unittest`. Never call a model API from code or tests.",
          "- Inputs are synthetic structured JSON only (shape in the `oracle/jidouteate.py` docstring): no real PII, "
          "no images, no OCR.",
          "- Every ID above is cited in code and tests and present in `mapping.json`, and `mapping.json` validates.",
          "- Done = ONE comment with branch, full head sha, the test command and its pass count, and the IDs covered.",
          ""]
    return "\n".join(L)


# ------------------------------------------------------------------------------------------------ plan shape
def validate_plan(doc):
    """Shape + invariants of a plan/revise document (not a frozen app.contracts type: only this module reads it)."""
    _need(doc.get("kind") in ("tekigo.factory.plan", "tekigo.factory.revise"), "plan.kind")
    _need(doc.get("plan_version") == PLAN_VERSION, f"plan_version must be {PLAN_VERSION}")
    _need(doc.get("municipality_type") in MUNICIPALITY_TYPES, "plan.municipality_type")
    items = doc.get("work_items")
    _need(isinstance(items, list), "plan.work_items must be a list")
    must_not = {m["id"] for m in doc["must_not_implement"]}
    seen_keys, seen_ids = set(), set()
    for it in items:
        k = it.get("key")
        _need(isinstance(k, str) and k not in seen_keys, f"work item key {k!r} missing or duplicate")
        seen_keys.add(k)
        _need(it["ids"], f"{k}: no IDs")
        title, desc = it["issue"]["title"], it["issue"]["description"]
        _need(isinstance(title, str) and 0 < len(title) <= 200, f"{k}: issue title empty or > 200 chars")
        _need(isinstance(desc, str) and desc, f"{k}: empty issue description")
        for e in it["ids"]:
            i = e["id"]
            _need(ID_RE.match(i), f"{k}: bad 機能ID {i!r}")
            _need(i not in seen_ids, f"{i} planned twice")
            _need(i not in DEAD_ROWS, f"{i} is a dead v1.1 row and must never be planned")
            _need(i not in must_not or e.get("action") == "retire", f"{i} is planned and on the must-NOT list")
            _need(e["class"] in CLASSES or e["class"] is None, f"{i}: class {e['class']!r}")
            _need(f"機能ID: {i}" in desc, f"{k}: description does not tell the builder to cite {i}")
            seen_ids.add(i)
        for m in must_not:
            _need(f"`{m}`" in desc, f"{k}: description lacks the must-NOT entry {m}")
    return doc


# ------------------------------------------------------------------------------------------------ replay
RESERVED_SUT_FILES = ("mapping.json", "replay.json")
RECORD_KEYS = ("kind", "record_version", "key", "mapping")


def _load_record(d):
    rec = load_json(d / "record.json")
    _need(isinstance(rec, dict) and all(k in rec for k in RECORD_KEYS),
          f"{rel(d)}/record.json needs keys {RECORD_KEYS}")
    _need(rec["kind"] == "tekigo.factory.record" and rec["record_version"] == RECORD_VERSION,
          f"{rel(d)}/record.json: kind/record_version")
    _need(rec["key"] == d.name, f"{rel(d)}: record key {rec['key']!r} != directory name")
    try:
        validate_mapping(rec["mapping"])
    except ContractError as e:
        raise FactoryError(f"{rel(d)}/record.json mapping: {e}") from None
    retire = rec.get("retire", [])
    _need(isinstance(retire, list) and all(isinstance(i, str) and ID_RE.match(i) for i in retire),
          f"{rel(d)}: retire must be a list of 機能IDs")
    clash = sorted(set(retire) & set(rec["mapping"]))
    _need(not clash, f"{rel(d)}: retires and maps {clash}")
    return rec


def _record_files(d):
    out = {}
    root = d / "files"
    if not root.exists():
        return out
    _need(root.is_dir() and not root.is_symlink(), f"{rel(root)} must be a directory")
    for base, dirs, files in os.walk(root):
        for x in dirs:
            _need(not (Path(base) / x).is_symlink(), f"symlink in a recording: {rel(Path(base) / x)}")
        dirs.sort()
        for f in sorted(files):
            p = Path(base) / f
            _need(not p.is_symlink(), f"symlink in a recording: {rel(p)}")
            r = p.relative_to(root).as_posix()
            _need(r not in RESERVED_SUT_FILES, f"{rel(p)}: {r} is written by replay, not recorded")
            out[r] = p
    return out


def _out_dir(out):
    """The real directory replay writes into. `--out` itself is never a symlink (dangling or not) and never
    spelled with `..` (which would step back out through a link); its existing ancestors are resolved once here,
    so e.g. /tmp -> /private/tmp is fine, and every write below stays inside the resolved path."""
    p = Path(out)
    _need(".." not in p.parts, f"{out}: --out must not contain '..'")
    _need(not p.is_symlink(), f"{out} is a symlink; replay writes only into a real, fresh directory")
    real = p.resolve()
    _need(not real.exists() or (real.is_dir() and not any(real.iterdir())), f"{out} is not a fresh (empty) directory")
    return real


def _write_inside(root, r, data):
    """Write bytes to root/r, creating directories one by one; refuse any symlink met on the way (a link that
    appeared inside --out after the checks above). O_EXCL|O_NOFOLLOW: never follow or overwrite an existing path."""
    parts = r.split("/")
    d = root
    for part in parts[:-1]:
        d = d / part
        d.mkdir(exist_ok=True)
        _need(not d.is_symlink() and d.is_dir(), f"refusing to write through {d}: not a real directory in --out")
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL | getattr(os, "O_NOFOLLOW", 0) | getattr(os, "O_BINARY", 0)
    try:
        fd = os.open(str(d / parts[-1]), flags, 0o666)
    except FileExistsError:
        raise FactoryError(f"refusing to overwrite {d / parts[-1]} in --out") from None
    with os.fdopen(fd, "wb") as f:
        f.write(data)


def replay(layers, out=None, plan_path=None):
    """Apply recorded layers in order into a fresh SUT dir. Returns the replay.json document.

    Within one layer two records may not map the same ID or write the same path with different bytes.
    A later layer overrides earlier files and mapping entries; its records' `retire` lists drop mapping entries.
    """
    _need(layers, "replay needs at least one --from layer")
    real = _out_dir(out) if out else None
    files, mapping, records, layer_names = {}, {}, [], []
    for layer in map(Path, layers):
        _need(layer.is_dir(), f"no such recording dir: {layer}")
        dirs = sorted(d for d in layer.iterdir() if d.is_dir() and not d.name.startswith("."))
        _need(dirs, f"no recordings in {layer} (see factory/README.md)")
        layer_names.append(rel(layer))
        l_files, l_map, l_retire = {}, {}, set()
        for d in dirs:
            rec = _load_record(d)
            for fid, m in rec["mapping"].items():
                if fid in RESERVED_KEYS:
                    continue
                _need(fid not in l_map, f"{fid} mapped by both {l_map.get(fid, ('?',))[0]} and {rec['key']}")
                l_map[fid] = (rec["key"], m)
            l_retire |= set(rec.get("retire", []))
            rfiles = _record_files(d)
            for r, p in rfiles.items():
                if r in l_files:
                    _need(sha256_file(l_files[r][1]) == sha256_file(p),
                          f"{r} written differently by {l_files[r][0]} and {rec['key']}")
                else:
                    l_files[r] = (rec["key"], p)
            records.append({"layer": rel(layer), "key": rec["key"], "builder": rec.get("builder"),
                            "plan_item_sha256": rec.get("plan_item_sha256"),
                            "mapped": sorted(i for i in rec["mapping"] if i not in RESERVED_KEYS),
                            "retired": sorted(rec.get("retire", [])),
                            "files": [{"path": r, "sha256": sha256_file(p)} for r, p in sorted(rfiles.items())]})
        clash = sorted(l_retire & set(l_map))
        _need(not clash, f"layer {rel(layer)} both retires and maps {clash}")
        for fid in l_retire:
            mapping.pop(fid, None)
        mapping.update({fid: km for fid, km in l_map.items()})
        files.update(l_files)
    merged = {"schema_version": SCHEMA_VERSION}
    merged.update({fid: mapping[fid][1] for fid in sorted(mapping)})
    validate_mapping(merged)
    doc = {"kind": "tekigo.factory.replay", "method": "recorded", "layers": layer_names, "records": records,
           "files": len(files), "mapped_ids": sorted(mapping), "warnings": []}
    if plan_path:
        doc["plan"] = {"path": rel(plan_path), "sha256": sha256_file(plan_path)}
        doc["warnings"] = replay_warnings(validate_plan(load_json(plan_path)), records, mapping)
    if real is None:
        out = real = Path(tempfile.mkdtemp(prefix="tekigo-sut-")).resolve()
    real.mkdir(parents=True, exist_ok=True)
    _need(not Path(out).is_symlink() and real.resolve() == real and not any(real.iterdir()),
          f"{out} changed under replay (now a symlink or not empty)")
    for r, (_, p) in sorted(files.items()):
        _write_inside(real, r, p.read_bytes())
    _write_inside(real, "mapping.json", render(merged).encode("utf-8"))
    _write_inside(real, "replay.json", render(doc).encode("utf-8"))
    doc["out"] = str(out)
    return doc


def replay_warnings(plan, records, mapping):
    """What the prover will flag, said up front. Replay applies faithfully; it never filters a recording."""
    w = []
    items = {it["key"]: it for it in plan["work_items"]}
    must_not = {m["id"] for m in plan["must_not_implement"]}
    for r in records:
        it = items.get(r["key"])
        if it is None:
            w.append(f"{r['key']}: not a work item of the plan")
            continue
        if r["plan_item_sha256"] and r["plan_item_sha256"] != it["sha256"]:
            w.append(f"{r['key']}: recorded against a different version of this work item")
        own = {e["id"] for e in it["ids"]}
        for fid in r["mapped"]:
            if fid in must_not:
                w.append(f"{r['key']}: maps must-NOT-implement {fid} (expect FORBIDDEN_PRESENT)")
            elif fid not in own:
                w.append(f"{r['key']}: maps {fid}, outside its work item")
    retired = {e["id"] for it in plan["work_items"] for e in it["ids"] if e.get("action") == "retire"}
    for it in plan["work_items"]:
        for e in it["ids"]:
            if e["id"] not in mapping and e["id"] not in retired:
                w.append(f"{it['key']}: {e['id']} not mapped by any recording")
            if e["id"] in mapping and e["id"] in retired:
                w.append(f"{it['key']}: {e['id']} should be retired but is still mapped")
    return w


# ------------------------------------------------------------------------------------------------ CLI
def _emit(doc, out, check):
    text = render(doc)
    if check:
        same = Path(out).exists() and Path(out).read_text(encoding="utf-8") == text
        print(f"{rel(out)}: {'up to date' if same else 'STALE: regenerate it'}")
        return 0 if same else 1
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    Path(out).write_text(text, encoding="utf-8")
    c = doc["counts"]
    print(f"wrote {rel(out)}: {c['work_items']} work items, "
          + (f"{c['ids']} IDs {c['by_class']}" if doc["kind"].endswith("plan") else
             f"{c['affected_ids']} affected IDs {c['by_action']}, {c['carried_forward']} carried forward")
          + f", must-NOT {c['must_not_implement']}")
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(prog="app/factory.py", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("plan", help="spec slice -> work items + Paperclip issue payloads")
    p.add_argument("--spec", default="v1.1")
    p.add_argument("--slice", default=str(DEFAULT_SLICE))
    p.add_argument("--params", default=str(DEFAULT_PARAMS))
    p.add_argument("--municipality", default="general", choices=MUNICIPALITY_TYPES)
    p.add_argument("--out", default=None, help="default factory/plan.json (v1.1, general) else factory/plan_<v>_<m>.json")
    p.add_argument("--check", action="store_true", help="exit 1 if --out differs from a fresh plan")
    r = sub.add_parser("revise", help="affected-ID work items between two spec versions")
    r.add_argument("--from", dest="v_from", default="v1.1")
    r.add_argument("--to", dest="v_to", default="v2.0")
    r.add_argument("--slice", default=str(DEFAULT_SLICE))
    r.add_argument("--params", default=str(DEFAULT_PARAMS))
    r.add_argument("--diff", default=None, help="default data/spec/diff_<from>_<to>.json")
    r.add_argument("--from-date", default=None)
    r.add_argument("--to-date", default=None)
    r.add_argument("--municipality", default="general", choices=MUNICIPALITY_TYPES)
    r.add_argument("--out", default=None, help="default factory/revise_<from>_<to>.json (general)")
    r.add_argument("--check", action="store_true")
    y = sub.add_parser("replay", help="apply recorded builder outputs into a fresh SUT dir")
    y.add_argument("--from", dest="layers", action="append", default=None,
                   help="recording dir (repeatable; later layers override). Default factory/recorded/")
    y.add_argument("--out", default=None, help="fresh SUT dir (default: a new temp dir)")
    y.add_argument("--plan", default=None, help="plan/revise JSON to warn against (uncovered / forbidden IDs)")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "plan":
            doc = build_plan(a.spec, a.slice, a.params, a.municipality)
            v = doc["spec_version"]
            out = a.out or (DEFAULT_PLAN if (v, a.municipality) == ("v1.1", "general")
                            else FACTORY_DIR / f"plan_{v}_{a.municipality}.json")
            return _emit(doc, out, a.check)
        if a.cmd == "revise":
            doc = build_revise(a.v_from, a.v_to, a.slice, a.params, a.municipality, a.diff, a.from_date, a.to_date)
            suffix = "" if a.municipality == "general" else f"_{a.municipality}"
            out = a.out or FACTORY_DIR / f"revise_{doc['from_spec_version']}_{doc['spec_version']}{suffix}.json"
            return _emit(doc, out, a.check)
        doc = replay(a.layers or [str(DEFAULT_RECORDED)], a.out, a.plan)
        for x in doc["warnings"]:
            print(f"warning: {x}", file=sys.stderr)
        print(f"replayed {len(doc['records'])} recordings ({doc['files']} files, {len(doc['mapped_ids'])} mapped IDs) "
              f"into {doc['out']} (method: recorded)")
        return 0
    except (FactoryError, ContractError) as e:
        print(f"factory: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
