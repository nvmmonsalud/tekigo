"""Build the result card's mock fixtures (TK-5). Deterministic; every file is validated with app.contracts.

    python3 -m app.web.make_fixtures            # (re)write app/web/fixtures/verdict-*.json
    python3 -m app.web.make_fixtures --check    # exit 1 if a committed fixture differs from what this builds,
                                                # or is committed with no builder (an orphan)

The `mock` fixtures are not runs, and the card says so. Their IDs stay in the unused 02709xx range (as in
app/tests/data/), so no mock can be mistaken for a real 児童手当 verdict. TK-4's prover publishes real verdicts as
`fixtures/verdict-latest.json`; this script never writes or deletes that file.

The `recorded-*` fixtures (TK-9, the pitch fallback) are earlier real prover outputs, copied from committed files
with only `method` changed from `live` to `recorded` plus provenance keys (`recorded_from`, `recorded_sha256`). They
carry real IDs because they are real verdicts; nothing in them is re-run, so the chip must not say `live`.

`verdict-recorded-toy-stale.json` (TK-5c) is the recorded v1.1 toy proof (`docs/evidence/toy-v1.1-verdict.json`)
put through the prover's `--mark-stale` step onto v2.0 (`app.prover.invalidate`: no SUT code runs), then relabelled
`recorded` the same way, with `recorded_via` naming the step.

Two non-Verdict data files sit next to the fixtures (TK-5c, the card's "How it works" view):
- `pipeline.json` is BUILT here, from committed files only (`data/spec/*.json`, `data/raw/SHA256SUMS`,
  `factory/*.json`); `--check` fails if it drifts from them.
- `gloss_en.json` is hand-written (model-written English glosses for the 71 demo-slice IDs). It is not built, but
  both modes validate it: exactly the slice's IDs, one short plain-text gloss each.
"""
import hashlib
import json
import sys
from pathlib import Path

from app.contracts import (CONTRACT_FIXTURES, ContractError, SCHEMA_VERSION, STATES, load, summarize,
                           validate_verdict)

FIXTURES = Path(__file__).resolve().parent / "fixtures"
ROOT = Path(__file__).resolve().parent.parent.parent
PUBLISHED = "verdict-latest.json"            # written by TK-4's prover, not by this generator
GENERATED_AT = "2026-11-30T00:00:00Z"
SPEC = "v0.0-fixture"


def ev(citations=(), tests=(), killed=0, total=0, oracle=0):
    return {"citations": list(citations), "tests": list(tests), "mutants_killed": killed,
            "mutants_total": total, "oracle_cases": oracle}


def item(id_, state, cls, evidence, gloss=None, stale=None, **extra):
    it = {"id": id_, "state": state, "class": cls, "evidence": evidence, "gloss_en": gloss, "stale_reason": stale}
    it.update(extra)
    return it


def verdict(items, *, municipality="general", spec=SPEC, method="mock", **extra):
    doc = {"schema_version": SCHEMA_VERSION, "spec_version": spec, "municipality_type": municipality,
           "method": method, "generated_at": GENERATED_AT, "items": items, "summary": summarize(items)}
    doc.update(extra)
    return doc


# A 40-row mock shaped like the intake-checker slice: mostly conformant, a few failures of every kind.
_SLICE = [
    ("PROVEN", "required", "Register a new 認定請求 (claim for certification)", 4, 6, 6, 0),
    ("PROVEN", "required", "Hold an application with missing documents and record the missing type", 6, 9, 9, 40),
    ("PROVEN", "required", "Block approval while any defect remains on the review data", 3, 5, 5, 12),
    ("LOCATED", "required", "Search, correct and delete registered claims", 1, 0, 0, 0),
    ("LOCATED", "required", "Show the claim history for a recipient", 1, 0, 0, 0),
    ("PROVEN", "required", "Judge the 15-day rule from the event date and the submission date", 5, 7, 7, 24),
    ("OPTIONAL_DECLARED", "optional", "Print a reminder letter for held applications", 2, 0, 0, 0),
    ("OPTIONAL_ABSENT", "optional", "Count reminder letters sent per application", 0, 0, 0, 0),
    ("STALE", "required", "Compute the monthly amount by child age and birth order", 7, 8, 8, 40),
    ("PROVEN", "required", "Print the 返戻・保留 notice with the missing document type", 3, 4, 4, 0),
    ("MISSING", "required", "Register the 監護相当・生計費の負担についての確認書", 0, 0, 0, 0),
    ("PROVEN", "required", "Accept a 現況届 (annual status report)", 4, 5, 5, 16),
    ("LOCATED", "required", "List 現況届 not yet returned", 1, 0, 0, 0),
    ("PROVEN", "required", "Flag a household whose income data is missing", 2, 3, 3, 8),
    ("FORBIDDEN_PRESENT", "forbidden", "Edit the national eligibility master by hand", 0, 0, 0, 0),
    ("UNVERIFIED", "required", "Recalculate arrears after a correction", 2, 4, 0, 0),
    ("OPTIONAL_DECLARED", "optional", "Export the hold list as CSV", 1, 0, 0, 0),
    ("PROVEN", "required", "Count siblings aged 18-22 toward the third child", 5, 6, 6, 40),
    ("STALE", "required", "Apply the eligible-child age cap", 3, 4, 4, 40),
    ("PROVEN", "required", "Stop payment when the child leaves the household", 3, 4, 4, 12),
    ("LOCATED", "required", "Register the bank account for payment", 1, 0, 0, 0),
    ("PROVEN", "required", "Reject an application filed for a child not in the household", 3, 3, 3, 10),
    ("OPTIONAL_ABSENT", "optional", "Send an SMS when a document is missing", 0, 0, 0, 0),
    ("PROVEN", "required", "Record the date the application was received", 2, 2, 2, 0),
    ("MISSING", "required", "Print the certification notice", 0, 0, 0, 0),
    ("PROVEN", "required", "Determine the payment months", 3, 5, 5, 20),
    ("LOCATED", "required", "Attach scanned documents to a claim", 1, 0, 0, 0),
    ("PROVEN", "required", "Move a recipient who changes address within the city", 4, 4, 4, 6),
    ("OPTIONAL_DECLARED", "optional", "Show a dashboard of open holds", 1, 0, 0, 0),
    ("PROVEN", "required", "Close a claim when the recipient withdraws it", 2, 3, 3, 0),
    ("STALE", "required", "Stop applying the income limit after the reform", 4, 5, 5, 40),
    ("PROVEN", "required", "Recompute the amount when a child is born", 4, 6, 6, 30),
    ("LOCATED", "required", "Search recipients by name or number", 1, 0, 0, 0),
    ("OPTIONAL_ABSENT", "optional", None, 0, 0, 0, 0),
    ("PROVEN", "required", "Keep an audit log of every review decision", 2, 2, 2, 0),
    ("OPTIONAL_ABSENT", "optional", "Offer a bulk-approval screen", 0, 0, 0, 0),
    ("PROVEN", "required", "Carry the reviewer's name on each decision", 2, 2, 2, 0),
    ("LOCATED", "required", "Print the recipient ledger", 1, 0, 0, 0),
    ("PROVEN", "required", "Validate the submitted 個人番号 digit check", 3, 4, 4, 18),
    ("MISSING", "required", "Notify the recipient of a change in amount", 0, 0, 0, 0),
]
_STALE_REASONS = {
    8: "law params changed 2024-10-01: amount_by_age_and_order, third_child_sibling_rule",
    18: "law params changed 2024-10-01: eligible_child_age_cap",
    30: "law params changed 2024-10-01: income_limit (abolished)",
}


def mock_slice():
    items = []
    for n, (state, cls, gloss, files, total, killed, oracle) in enumerate(_SLICE):
        id_ = f"02709{10 + n:02d}"
        tests = [f"test_slice.T{10 + n:02d}.test_{k}" for k in range(1 if state == "LOCATED" else files)]
        cites = [f"jidou_kit/mod{n % 5}.py:{10 * (n + 1) + k}" for k in range(files)]
        if state in ("MISSING", "OPTIONAL_ABSENT"):
            tests, cites = [], []
        if state == "FORBIDDEN_PRESENT":
            cites, tests = ["jidou_kit/admin.py:3"], []
        items.append(item(id_, state, cls, ev(cites, tests, killed, total, oracle),
                          gloss=None if gloss is None else gloss + " (mock gloss)",
                          stale=_STALE_REASONS.get(n)))
    return verdict(items)


def conformant():
    items = [
        item("0270960", "PROVEN", "required", ev(["jidou_kit/intake.py:12"], ["test_intake.Hold"], 3, 3, 40),
             gloss="Hold an application with missing documents (mock gloss)"),
        item("0270961", "PROVEN", "required", ev(["jidou_kit/amount.py:7"], ["test_amount.Table"], 8, 8, 40),
             gloss="Compute the monthly amount (mock gloss)"),
        item("0270962", "LOCATED", "required", ev(["jidou_kit/routes.py:5"], ["test_routes.smoke"])),
        item("0270963", "OPTIONAL_DECLARED", "optional", ev(["jidou_kit/remind.py:1"], ["test_remind"])),
        item("0270964", "OPTIONAL_ABSENT", "optional", ev(), gloss="Count reminder letters (mock gloss)"),
        item("0270965", "LOCATED", "required", ev(["jidou_kit/routes.py:9"], ["test_routes.search"])),
    ]
    return verdict(items, municipality="designated_city")


def empty():
    return verdict([])                          # summarize([]) is not conformant: an empty verdict is not a pass


# Every free-text field the card shows (or might show) carries markup. The card must print all of it as text.
# Each payload sets document.body.dataset.pwned if it ever executes; the browser test checks it never does.
PWN_IMG = "<img src=x onerror=\"document.body.dataset.pwned='img'\">"
PWN_SCRIPT = "<script>document.body.dataset.pwned='script'</script>"
PWN_ATTR = "\"><svg onload=\"document.body.dataset.pwned='attr'\"></svg>"
PWN_ROW = "</td></tr><tr><td>injected row</td></tr>"


def injection():
    items = [
        item("0270990", "PROVEN", "required",
             ev(["jidou_kit/" + PWN_SCRIPT + ".py:1"], ["test_" + PWN_IMG], 2, 2, 1), gloss=PWN_IMG,
             note=PWN_SCRIPT),
        item("0270991", "STALE", "raw:" + PWN_IMG, ev(["jidou_kit/a.py:1"], ["test_a"], 1, 1, 0),
             gloss=PWN_ATTR, stale=PWN_SCRIPT),
        item("0270992", "MISSING", "required", ev(), gloss=PWN_ROW),
        # An unresolved raw:/mixed: class can only be MISSING (or STALE/UNVERIFIED): TK-1b state/class matrix.
        item("0270993", "MISSING", "mixed:" + PWN_ATTR, ev(),
             gloss="&lt;already-escaped&gt; &amp; entities stay literal"),
        item("0270994", "LOCATED", "required", ev([PWN_ATTR], [PWN_ROW]), gloss="javascript:alert(1)"),
    ]
    for it in items:
        it["evidence"]["note"] = PWN_IMG        # unknown keys are allowed and must be ignored by the card
    return verdict(items, spec="v0" + PWN_SCRIPT, title=PWN_IMG)


def contract_copy():
    """The TK-1 contract fixture, verbatim, so the card is always built against the frozen example."""
    return json.loads((CONTRACT_FIXTURES / "verdict.valid.json").read_text(encoding="utf-8"))


# Recorded fixtures: fixture name -> committed prover output (repo-relative). Every source is a `live` Verdict that
# a prover run wrote; the fixture is that file with `method: "recorded"`, so the card never calls a replay live.
RECORDED = {
    # TK-4b golden: P.prove(REAL_SPEC, PARAMS, examples/toy-sut, seed=20241001, reuse_key=<public test key>)
    "verdict-recorded-toy.json": "app/tests/golden/toy-verdict.json",
    # F8 catch: the same toy re-proved against the corrected oracle, before the toy was fixed (CLAIMS.md)
    "verdict-recorded-f8-caught.json": "docs/evidence/f8-toy-caught-verdict.json",
    # TK-7 dress rehearsal on 児童扶養手当 (10 IDs, not conformant; docs/REHEARSAL.md)
    "verdict-recorded-rehearsal.json": "docs/rehearsal/verdict.json",
}


def recorded(source):
    """A committed live Verdict, relabelled `recorded`. Fails if the source is not a valid live prover output."""
    raw = (ROOT / source).read_bytes()
    doc = validate_verdict(json.loads(raw.decode("utf-8")))
    if doc["method"] != "live":
        raise ContractError(f"{source}: method is {doc['method']!r}, a recorded fixture needs a live prover output")
    doc["method"] = "recorded"
    doc["recorded_from"] = source
    doc["recorded_sha256"] = hashlib.sha256(raw).hexdigest()
    return doc


# TK-5c: the toy proved on v1.1 (seed=20241001, public golden key; app/tests/test_web.py ToyV11Golden re-proves it),
# then `prove --spec v2.0 --previous <that> --since v1.1 --mark-stale`. invalidate() runs no SUT code.
RECORDED_STALE = {"verdict-recorded-toy-stale.json": "docs/evidence/toy-v1.1-verdict.json"}
GOLDEN_KEY = b"tekigo golden test key, not a secret"          # public test key (app/tests/test_prover.py), not a secret
STALE_VIA = ("python3 -m app.prover --spec v2.0 --previous {src} --since v1.1 --mark-stale "
             "--sut examples/toy-sut --reuse-key-file <public golden test key>")


def recorded_stale(source):
    from app import prover                                     # lazy: only this builder needs the prover
    doc = recorded(source)
    previous = dict(doc, method="live")
    for k in ("recorded_from", "recorded_sha256"):
        previous.pop(k)
    stale = prover.invalidate(previous, load(ROOT / "data/spec/v2.0.json"),
                              load(ROOT / "params/jidouteate_law.json"), ROOT / "examples/toy-sut", GOLDEN_KEY)
    stale.update(method="recorded", recorded_from=doc["recorded_from"], recorded_sha256=doc["recorded_sha256"],
                 recorded_via=STALE_VIA.format(src=source))
    return stale


BUILDERS = {
    "verdict-contract.json": contract_copy,
    "verdict-mock-slice.json": mock_slice,
    "verdict-conformant.json": conformant,
    "verdict-empty.json": empty,
    "verdict-injection.json": injection,
    **{name: (lambda src=src: recorded(src)) for name, src in RECORDED.items()},
    **{name: (lambda src=src: recorded_stale(src)) for name, src in RECORDED_STALE.items()},
}


# ------------------------------------------------------------------------------- TK-5c: pipeline.json
PIPELINE_KIND = "tekigo.web.pipeline"
GLOSS_KIND = "tekigo.web.gloss_en"
CITATION_RULE = "# 機能ID: 0270xxx"


def _need(ok, where, msg):
    if not ok:
        raise ContractError(f"{where}: {msg}")


def _json(rel):
    return json.loads((ROOT / rel).read_text(encoding="utf-8"))


def _sha(rel):
    return hashlib.sha256((ROOT / rel).read_bytes()).hexdigest()


def pipeline():
    """The "How it works" numbers, computed from committed files only. Every value is checked against a second
    committed source where one exists (SHA256SUMS, the diff's own sha256s, the factory's inputs)."""
    from app.factory import DEAD_ROWS                         # CLAIMS.md: the 3 struck-through v1.1 rows
    paths = {"v1.1": "data/spec/v1.1.json", "v2.0": "data/spec/v2.0.json", "diff": "data/spec/diff_v1.1_v2.0.json",
             "slice": "data/spec/slice.json", "sums": "data/raw/SHA256SUMS", "plan": "factory/plan.json",
             "revise": "factory/revise_v1.1_v2.0.json"}
    v11, v20, diff, slice_, plan, rev = (_json(paths[k]) for k in ("v1.1", "v2.0", "diff", "slice", "plan", "revise"))
    sums = {}
    for line in (ROOT / paths["sums"]).read_text(encoding="utf-8").splitlines():
        if line.strip():
            digest, name = line.split()
            sums[name] = digest

    def side(spec):
        src, ids = spec["source"], {r["id"] for r in spec["requirements"]}
        _need(sums.get(src["file"]) == src["sha256"], paths["sums"], f"{src['file']} sha256 != {spec['version']}.json")
        _need(spec["count"] == len(ids), spec["version"], "count != number of requirements")
        struck = sorted(DEAD_ROWS & ids)
        return {"version": spec["version"], "title": spec["title"], "file": src["file"], "sha256": src["sha256"],
                "sha256_short": src["sha256"][:12], "rows": spec["count"], "struck": len(struck),
                "live": spec["count"] - len(struck)}, struck, ids

    frm, struck, ids11 = side(v11)
    to, struck_to, ids20 = side(v20)
    _need(not struck_to, "v2.0", f"dead v1.1 rows present in v2.0: {struck_to}")
    _need(diff["from_sha256"] == frm["sha256"] and diff["to_sha256"] == to["sha256"], paths["diff"],
          "sha256s do not match the specs")
    ds = diff["summary"]
    _need(set(struck) <= set(diff["removed"]), paths["diff"], "a dead v1.1 row is not in removed")
    spec = {"from": frm, "to": to, "struck_ids": struck,
            "diff": {"added": ds["added"], "removed_live": ds["removed"] - len(struck),
                     "removed_extracted": ds["removed"], "renumbered": ds["renumbered"],
                     "text_changed": ds["text_changed"], "class_changed": ds["class_changed"],
                     "unchanged": ds["unchanged"]}}

    _need(plan["inputs"]["slice"]["sha256"] == _sha(paths["slice"]), paths["plan"], "planned from a different slice")
    _need(plan["citation_rule"].startswith("Put a line comment `# 機能ID: <id>`"), paths["plan"], "citation rule moved")
    by_class = plan["counts"]["by_class"]
    plan_out = {"spec_version": plan["spec_version"], "municipality_type": plan["municipality_type"],
                "work_items": [{"key": w["key"], "label": w["label"], "ids": len(w["ids"])}
                               for w in plan["work_items"]],
                "ids": sum(len(w["ids"]) for w in plan["work_items"]),
                "required": by_class.get("required", 0), "optional": by_class.get("optional", 0),
                "must_not": [m["id"] for m in plan["must_not_implement"]],
                "excluded": len(plan["excluded"]), "audit_not_planned": plan["counts"]["audit_not_planned"]}
    _need(plan_out["ids"] == plan["counts"]["ids"] and len(plan_out["work_items"]) == plan["counts"]["work_items"],
          paths["plan"], "counts do not match the work items")

    affected = {i["id"]: i for w in rev["work_items"] for i in w["ids"]}
    _need(len(affected) == rev["counts"]["affected_ids"], paths["revise"], "affected_ids != work item IDs")
    _need(rev["inputs"]["spec v2.0"]["sha256"] == _sha(paths["v2.0"]), paths["revise"], "revised from a different v2.0")
    a201, a284 = affected["0270201"], affected["0270284"]
    _need("0270201" in diff["unchanged"] and "0270201" not in diff["text_changed"], paths["diff"],
          "0270201's text is no longer identical")
    abolished = sorted(p for p in a284["law_params_changed"] if rev["law_params_changed"][p]["to"]["value"] is None)
    showcase = [
        {"id": "0270201", "action": a201["action"], "text_changed": False,
         "law_params_changed": a201["law_params_changed"], "expect_state": "STALE",
         "expect_reason": "law_params changed"},
        {"id": "0270284", "action": a284["action"], "class_from": a284["class_from"], "class_to": a284["class"],
         "law_params_changed": a284["law_params_changed"], "abolished": abolished,
         "abolished_from": sorted({rev["law_params_changed"][p]["to"]["effective_from"] for p in abolished}),
         "mapping_kind": "not_adopted", "expect_state": "OPTIONAL_ABSENT"},
    ]
    _need(abolished and a284["class_from"] == "required" and a284["class"] == "optional", paths["revise"],
          "0270284 is no longer ◎→○ with an abolished law param")
    revise = {"from": rev["from_spec_version"], "to": rev["spec_version"], "affected": len(affected),
              "by_action": rev["counts"]["by_action"], "carried_forward": len(rev["carried_forward"]),
              "affected_ids": sorted(affected), "showcase": showcase}

    roles = {it["id"]: it["role"] for it in slice_["items"]}
    _need(len(roles) == slice_["count"], paths["slice"], "count != items")
    counts = {r: sum(1 for v in roles.values() if v == r) for r in ("build", "forbidden", "audit")}
    _need(counts == slice_["counts"], paths["slice"], "role counts do not match")
    doc = {"kind": PIPELINE_KIND, "version": 1, "generator": "app/web/make_fixtures.py",
           "inputs": {k: {"path": v, "sha256": _sha(v)} for k, v in sorted(paths.items())},
           "spec": spec, "plan": plan_out, "citation_rule": CITATION_RULE, "revise": revise,
           "slice": {"count": len(roles), "counts": counts, "roles": dict(sorted(roles.items()))}}
    _need(bool(ids11 and ids20), "spec", "empty")
    return validate_pipeline(doc)


def validate_pipeline(doc):
    """Shape gate for pipeline.json (served to the card; ./run.sh serve refuses a file that fails this)."""
    try:
        return _validate_pipeline(doc)
    except (KeyError, TypeError, AttributeError) as e:
        raise ContractError(f"pipeline: malformed ({type(e).__name__}: {e})") from None


def _validate_pipeline(doc):
    _need(isinstance(doc, dict) and doc.get("kind") == PIPELINE_KIND and doc.get("version") == 1, "pipeline",
          f"kind must be {PIPELINE_KIND!r}, version 1")
    for k in ("spec", "plan", "citation_rule", "revise", "slice", "inputs"):
        _need(k in doc, "pipeline", f"missing {k}")
    for k in ("live", "rows", "struck"):
        for s in ("from", "to"):
            _need(type(doc["spec"][s][k]) is int, f"pipeline.spec.{s}.{k}", "not an int")
    roles = doc["slice"]["roles"]
    _need(isinstance(roles, dict) and all(v in ("build", "forbidden", "audit") for v in roles.values()),
          "pipeline.slice.roles", "unknown role")
    _need(isinstance(doc["revise"]["affected_ids"], list), "pipeline.revise.affected_ids", "not a list")
    return doc


def validate_gloss(doc):
    """gloss_en.json: exactly the demo slice's IDs, one short plain-text English gloss each."""
    _need(isinstance(doc, dict) and doc.get("kind") == GLOSS_KIND, "gloss_en", f"kind must be {GLOSS_KIND!r}")
    _need("model-written" in str(doc.get("note", "")), "gloss_en.note", "must say the glosses are model-written")
    gl = doc.get("glosses")
    want = {it["id"] for it in _json("data/spec/slice.json")["items"]}
    _need(isinstance(gl, dict) and set(gl) == want, "gloss_en.glosses",
          f"keys must be exactly the {len(want)} slice IDs (extra {sorted(set(gl or ()) - want)[:3]}, "
          f"missing {sorted(want - set(gl or ()))[:3]})")
    for k, v in gl.items():
        _need(isinstance(v, str) and v.strip() and len(v) <= 160, f"gloss_en.glosses.{k}", "1-160 chars of text")
        _need(not any(c in v for c in "<>&"), f"gloss_en.glosses.{k}", "plain text only")
    return doc


DATA = {"pipeline.json": pipeline}                            # built non-Verdict data files
HANDWRITTEN = {"gloss_en.json": validate_gloss}               # validated, never written


def render(doc):
    return json.dumps(validate_verdict(doc), ensure_ascii=False, indent=1) + "\n"


def render_data(doc):
    return json.dumps(doc, ensure_ascii=False, indent=1, sort_keys=False) + "\n"


def build():
    out = {name: render(fn()) for name, fn in BUILDERS.items()}
    out.update({name: render_data(fn()) for name, fn in DATA.items()})
    return out


def check_handwritten(fixtures=None):
    """[(name, error or None)] for the hand-written data files."""
    fixtures = FIXTURES if fixtures is None else fixtures
    res = []
    for name, fn in HANDWRITTEN.items():
        try:
            fn(json.loads((Path(fixtures) / name).read_text(encoding="utf-8")))
            res.append((name, None))
        except (ContractError, OSError, ValueError) as e:
            res.append((name, str(e)))
    return res


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    check = argv == ["--check"]
    if argv and not check:
        print("usage: python3 -m app.web.make_fixtures [--check]", file=sys.stderr)
        return 2
    try:
        out = build()
    except ContractError as e:
        print(f"FAIL a generated fixture violates the Verdict contract: {e}", file=sys.stderr)
        return 1
    states = set()
    for name in BUILDERS:
        states |= {it["state"] for it in json.loads(out[name])["items"]}
    if states != set(STATES):
        print(f"FAIL fixtures miss states {sorted(set(STATES) - states)}", file=sys.stderr)
        return 1
    bad = 0
    for name, text in out.items():
        path = FIXTURES / name
        if check:
            same = path.is_file() and path.read_text(encoding="utf-8") == text
            print(f"{'ok' if same else 'DIFF':5} {name}")
            bad += not same
        else:
            FIXTURES.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8")
            print(f"wrote {path.relative_to(FIXTURES.parent.parent.parent)}")
    # The committed set must be exactly the built set: a fixture whose builder was removed is never left behind
    # looking pinned. This script never deletes a file, so an orphan fails in both modes until someone does.
    hand = check_handwritten()
    for name, err in hand:
        print(f"{'ok' if err is None else 'FAIL':5} {name} (hand-written)" + ("" if err is None else f": {err}"))
        bad += err is not None
    orphans = sorted({p.name for p in FIXTURES.glob("*.json")} - set(out) - {PUBLISHED} - set(HANDWRITTEN))
    for name in orphans:
        print(f"{'ORPHAN':5} {name}: committed but no builder makes it")
    if bad:
        print(f"{bad} fixture(s) differ; run: python3 -m app.web.make_fixtures", file=sys.stderr)
    if orphans:
        print(f"{len(orphans)} orphan fixture(s) {orphans}: restore the builder or delete the file", file=sys.stderr)
    return 1 if bad or orphans else 0


if __name__ == "__main__":
    sys.exit(main())
