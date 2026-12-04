"""Tekigō frozen contracts (schema_version 1). Owner: Head of Engineering. Rules for lanes: app/README.md.

Plain dicts + runtime validators, stdlib only. Every validator returns its input unchanged on success and raises
ContractError (never `assert`, which `python -O` strips) naming the failing location.

  Spec       data/spec/v*.json as written by tools/extract_spec.py (read-only; versioned by its `version` field)
  LawParams  params/jidouteate_law.json  {param: [{effective_from, value, source_url, quote}, ...]}
  Mapping    mapping.json in a system under test  {機能ID: {kind, ref, tests}}
  Verdict    prover output; the only thing the result card reads
  Slice      data/spec/slice.json (v2, tools/make_slice.py)   } auxiliary shapes: the selftest checks them but
  SpecDiff   data/spec/diff_*.json (tools/diff_spec.py)        } reports problems as warnings, never a failure

Run: python3 -m app.contracts --selftest      (from the repo root; no network)
"""
import json
import re
import sys
from datetime import date, datetime
from pathlib import Path

SCHEMA_VERSION = 1

ROOT = Path(__file__).resolve().parents[1]
SPEC_DIR = ROOT / "data" / "spec"
CONTRACT_FIXTURES = Path(__file__).resolve().parent / "tests" / "data"

# Always used with fullmatch(): `$` also matches before a trailing "\n", and `\d` matches non-ASCII digits (TK-1b).
ID_RE = re.compile(r"[0-9]{7}")                      # 機能ID, e.g. 0270201
PARAM_RE = re.compile(r"[a-z][a-z0-9_]*")            # law parameter name, e.g. eligible_child_age_cap
DATE_RE = re.compile(r"[0-9]{4}-[0-9]{2}-[0-9]{2}")
TIMESTAMP_RE = re.compile(
    r"(?P<stamp>[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2})"
    r"(?:\.(?P<fraction>[0-9]{1,6}))?(?P<offset>Z|[+-](?:[01][0-9]|2[0-3]):[0-5][0-9])"
)
SHA256_RE = re.compile(r"[0-9a-f]{64}")
UNVERIFIED = "UNVERIFIED"                            # allowed for source_url / quote when the source wasn't read

MUNICIPALITY_TYPES = ("prefecture", "designated_city", "core_city", "general")
CLASSES = ("required", "optional", "forbidden", "na")    # ◎ ○ × ー
# The extractor keeps cells it could not map as "raw:<cell>" or "mixed:<a>+<b>"; they are valid, never guessed.
CLASS_ESCAPES = ("raw:", "mixed:")

# Verdict states: 8 values (ARCHITECTURE's table shares one row between the two OPTIONAL_* states).
STATES = ("PROVEN", "LOCATED", "OPTIONAL_DECLARED", "OPTIONAL_ABSENT",
          "MISSING", "FORBIDDEN_PRESENT", "STALE", "UNVERIFIED")
CONFORMANT_STATES = frozenset({"PROVEN", "LOCATED", "OPTIONAL_DECLARED", "OPTIONAL_ABSENT"})
# Which item `class` each state may carry (ARCHITECTURE §Verdict states; matrix in app/README.md). "escape" stands for
# the extractor's unresolved raw:/mixed: classes, which the prover fails closed as MISSING. TK-1b, NVM-313.
ANY_CLASS = frozenset(CLASSES) | {"escape"}
STATE_CLASSES = {
    "PROVEN": frozenset({"required"}),
    "LOCATED": frozenset({"required"}),
    "OPTIONAL_DECLARED": frozenset({"optional"}),
    "OPTIONAL_ABSENT": frozenset({"optional"}),
    "MISSING": frozenset({"required", "optional", "escape"}),   # optional: adopted, but its evidence failed
    "FORBIDDEN_PRESENT": frozenset({"forbidden", "na"}),        # na: mapped but not permitted (whitelist rule)
    "STALE": ANY_CLASS,
    "UNVERIFIED": ANY_CLASS,
}
# Conformant states that claim an implementation: >=1 citation, >=1 test and every applicable mutant killed.
EVIDENCED_STATES = ("PROVEN", "LOCATED", "OPTIONAL_DECLARED")
METHODS = ("recorded", "mock", "live")
MAPPING_KINDS = ("code", "route", "screen", "not_adopted")  # not_adopted: ○ ID declared not adopted (ref = reason)
SLICE_ROLES = ("build", "forbidden", "audit")
DIFF_BUCKETS = ("added", "removed", "renumbered", "text_changed", "class_changed", "unchanged")
RESERVED_KEYS = ("schema_version",)                  # top-level keys in LawParams / Mapping that are not entries


class ContractError(ValueError):
    pass


# ----------------------------------------------------------------------------------------------- helpers
def _fail(where, msg):
    raise ContractError(f"{where}: {msg}")


def _need(cond, where, msg):
    if not cond:
        _fail(where, msg)


def _obj(x, where):
    _need(isinstance(x, dict), where, f"expected object, got {type(x).__name__}")
    return x


def _list(x, where):
    _need(isinstance(x, list), where, f"expected list, got {type(x).__name__}")
    return x


def _keys(x, required, where):
    _obj(x, where)
    missing = [k for k in required if k not in x]
    _need(not missing, where, f"missing keys {missing}")


def _str(x, where, *, nullable=False, nonempty=False):
    if x is None and nullable:
        return
    _need(isinstance(x, str), where, f"expected string{' or null' if nullable else ''}, got {type(x).__name__}")
    _need(not nonempty or x.strip(), where, "must not be empty")


def _int(x, where, *, minimum=0):
    _need(isinstance(x, int) and not isinstance(x, bool), where, f"expected int, got {type(x).__name__}")
    _need(x >= minimum, where, f"must be >= {minimum}, got {x}")


def _iso_date(x, where):
    _need(isinstance(x, str) and DATE_RE.fullmatch(x), where, f"expected YYYY-MM-DD, got {x!r}")
    try:
        date.fromisoformat(x)
    except ValueError:
        _fail(where, f"not a real date: {x!r}")


def _class_value(x, where):
    _need(isinstance(x, str) and (x in CLASSES or x.startswith(CLASS_ESCAPES)), where,
          f"class must be one of {CLASSES} or raw:/mixed:, got {x!r}")


def _id(x, where):
    _need(isinstance(x, str) and ID_RE.fullmatch(x), where, f"expected 7-digit 機能ID, got {x!r}")


def _schema_version(doc, where, *, required):
    if "schema_version" not in doc:
        _need(not required, where, "missing schema_version")
        return
    v = doc["schema_version"]
    _need(type(v) is int and v == SCHEMA_VERSION, where,     # not True, not 1.0, not "1"
          f"schema_version mismatch: got {v!r}, this code speaks {SCHEMA_VERSION}")


# -------------------------------------------------------------------------------------------------- Spec
SPEC_KEYS = ("business", "business_id", "version", "title", "source", "count", "requirements")
REQ_KEYS = ("id", "old_id", "renumbered_from", "path", "name", "text", "class", "class_raw",
            "rationale", "revision_note", "revision_kind", "conformance_date", "source_row")


def validate_spec(doc):
    """data/spec/v*.json. No schema_version field: the file is extract_spec.py's output, versioned by `version`."""
    _keys(doc, SPEC_KEYS, "spec")
    for k in ("business", "business_id", "version", "title"):
        _str(doc[k], f"spec.{k}", nonempty=True)
    _keys(doc["source"], ("file", "sha256", "sheet"), "spec.source")
    _need(isinstance(doc["source"]["sha256"], str) and SHA256_RE.fullmatch(doc["source"]["sha256"]),
          "spec.source.sha256", "expected 64 lowercase hex chars")
    reqs = _list(doc["requirements"], "spec.requirements")
    _int(doc["count"], "spec.count")
    _need(doc["count"] == len(reqs), "spec.count", f"{doc['count']} != {len(reqs)} requirements")
    seen = set()
    for i, r in enumerate(reqs):
        w = f"spec.requirements[{i}]"
        _keys(r, REQ_KEYS, w)
        _id(r["id"], f"{w}.id")
        w = f"spec.requirements[{r['id']}]"
        _need(r["id"] not in seen, w, "duplicate id")
        seen.add(r["id"])
        _need(r["id"].startswith(doc["business_id"]), w, f"id does not start with business_id {doc['business_id']}")
        _str(r["text"], f"{w}.text")  # may be "": the official v1.0/v1.1 workbooks have blank rows (e.g. 0270321)
        for prev in _list(r["renumbered_from"], f"{w}.renumbered_from"):
            _id(prev, f"{w}.renumbered_from")
        path = _list(r["path"], f"{w}.path")
        _need(len(path) == 3, f"{w}.path", f"expected 3 levels (大/中/小項目), got {len(path)}")
        for p in path:
            _str(p, f"{w}.path", nullable=True)
        _keys(r["class"], MUNICIPALITY_TYPES, f"{w}.class")
        for m in MUNICIPALITY_TYPES:
            _class_value(r["class"][m], f"{w}.class.{m}")
        _obj(r["class_raw"], f"{w}.class_raw")
        for k in ("old_id", "name", "rationale", "revision_note", "revision_kind"):
            _str(r[k], f"{w}.{k}", nullable=True)
        if r["conformance_date"] is not None:
            _iso_date(r["conformance_date"], f"{w}.conformance_date")
        _int(r["source_row"], f"{w}.source_row", minimum=1)
    return doc


# --------------------------------------------------------------------------------------------- LawParams
LAW_ENTRY_KEYS = ("effective_from", "value", "source_url", "quote")


def validate_law_params(doc):
    """{param: [{effective_from, value, source_url, quote}, ...]}, entries strictly ascending by effective_from.

    `value` is any JSON value (number, string, list, object, or null for "abolished"). Extra entry keys (e.g.
    `note`, `ids`) are allowed. `source_url`/`quote` may be the literal "UNVERIFIED"; never invent them.
    """
    _obj(doc, "law_params")
    _schema_version(doc, "law_params", required=False)
    params = [k for k in doc if k not in RESERVED_KEYS]
    _need(params, "law_params", "no parameters")
    for name in params:
        w = f"law_params.{name}"
        _need(isinstance(name, str) and PARAM_RE.fullmatch(name), w, "param name must be snake_case ascii")
        entries = _list(doc[name], w)
        _need(entries, w, "needs at least one effective-dated entry")
        prev = None
        for i, e in enumerate(entries):
            we = f"{w}[{i}]"
            _keys(e, LAW_ENTRY_KEYS, we)
            _iso_date(e["effective_from"], f"{we}.effective_from")
            _need(prev is None or e["effective_from"] > prev, f"{we}.effective_from",
                  f"must be strictly after the previous entry ({prev})")
            prev = e["effective_from"]
            url = e["source_url"]
            _need(url == UNVERIFIED or (isinstance(url, str) and url.startswith(("https://", "http://"))),
                  f"{we}.source_url", f"expected http(s) URL or {UNVERIFIED!r}, got {url!r}")
            _str(e["quote"], f"{we}.quote", nonempty=True)
    return doc


def law_param_at(doc, name, as_of):
    """The entry of `name` in force on `as_of` (date or YYYY-MM-DD). ContractError if none is in force yet."""
    as_of = as_of.isoformat() if isinstance(as_of, date) else as_of
    _iso_date(as_of, "as_of")
    live = [e for e in doc.get(name, []) if e["effective_from"] <= as_of]
    _need(live, f"law_params.{name}", f"no entry in force on {as_of}")
    return live[-1]


# ----------------------------------------------------------------------------------------------- Mapping
MAPPING_KEYS = ("kind", "ref", "tests")


def validate_mapping(doc):
    """{機能ID: {kind: code|route|screen|not_adopted, ref, tests: [str]}}.

    `ref` is a file:symbol, route or screen id; for `not_adopted` (a ○ ID the city declares it does not adopt)
    `ref` is the stated reason and `tests` must be empty.
    """
    _obj(doc, "mapping")
    _schema_version(doc, "mapping", required=False)
    ids = [k for k in doc if k not in RESERVED_KEYS]
    for fid in ids:
        w = f"mapping.{fid}"
        _id(fid, w)
        e = doc[fid]
        _keys(e, MAPPING_KEYS, w)
        _need(e["kind"] in MAPPING_KINDS, f"{w}.kind", f"expected one of {MAPPING_KINDS}, got {e['kind']!r}")
        _str(e["ref"], f"{w}.ref", nonempty=True)
        for t in _list(e["tests"], f"{w}.tests"):
            _str(t, f"{w}.tests", nonempty=True)
        if e["kind"] == "not_adopted":
            _need(not e["tests"], f"{w}.tests", "not_adopted carries no tests")
    return doc


# ----------------------------------------------------------------------------------------------- Verdict
VERDICT_KEYS = ("schema_version", "spec_version", "municipality_type", "method", "generated_at", "items", "summary")
ITEM_KEYS = ("id", "state", "class", "evidence", "gloss_en", "stale_reason")
EVIDENCE_KEYS = ("citations", "tests", "mutants_killed", "mutants_total", "oracle_cases")


def summarize(items):
    """The only valid `summary` for a list of Verdict items. Producers call this; validators compare against it."""
    by_state = {s: 0 for s in STATES}
    for it in items:
        by_state[it["state"]] += 1
    return {"total": len(items), "by_state": by_state,
            "conformant": bool(items) and all(it["state"] in CONFORMANT_STATES for it in items)}


def class_kind(klass):
    """`klass` itself for the four resolved classes, "escape" for the extractor's raw:/mixed: classes."""
    return klass if klass in CLASSES else "escape"


def _same_json(a, b):
    """== that also requires the same JSON type at every level (True is not 1, 1.0 is not 1)."""
    if type(a) is not type(b):
        return False
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same_json(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(_same_json(x, y) for x, y in zip(a, b))
    return a == b


def validate_generated_at(value, where):
    _str(value, where, nonempty=True)
    match = TIMESTAMP_RE.fullmatch(value)
    _need(match is not None, where, f"not RFC 3339: {value!r}")
    fraction = match.group("fraction")
    timestamp = match.group("stamp")
    if fraction:
        timestamp += "." + fraction.ljust(6, "0")
    timestamp += "+00:00" if match.group("offset") == "Z" else match.group("offset")
    try:
        datetime.fromisoformat(timestamp)
    except ValueError:
        _fail(where, f"not ISO 8601: {value!r}")


def validate_verdict(doc):
    _keys(doc, VERDICT_KEYS, "verdict")
    _schema_version(doc, "verdict", required=True)
    _str(doc["spec_version"], "verdict.spec_version", nonempty=True)
    _need(doc["municipality_type"] in MUNICIPALITY_TYPES, "verdict.municipality_type",
          f"expected one of {MUNICIPALITY_TYPES}, got {doc['municipality_type']!r}")
    _need(doc["method"] in METHODS, "verdict.method", f"expected one of {METHODS}, got {doc['method']!r}")
    validate_generated_at(doc["generated_at"], "verdict.generated_at")
    items = _list(doc["items"], "verdict.items")
    seen = set()
    for i, it in enumerate(items):
        w = f"verdict.items[{i}]"
        _keys(it, ITEM_KEYS, w)
        _id(it["id"], f"{w}.id")
        w = f"verdict.items[{it['id']}]"
        _need(it["id"] not in seen, w, "duplicate id")
        seen.add(it["id"])
        _need(it["state"] in STATES, f"{w}.state", f"expected one of {STATES}, got {it['state']!r}")
        _class_value(it["class"], f"{w}.class")
        _need(class_kind(it["class"]) in STATE_CLASSES[it["state"]], f"{w}.class",
              f"{it['state']} is not allowed for class {it['class']!r}; allowed: "
              f"{sorted(STATE_CLASSES[it['state']])} (app/README.md state/class matrix)")
        ev = it["evidence"]
        _keys(ev, EVIDENCE_KEYS, f"{w}.evidence")
        for k in ("citations", "tests"):
            for x in _list(ev[k], f"{w}.evidence.{k}"):
                _str(x, f"{w}.evidence.{k}", nonempty=True)
        for k in ("mutants_killed", "mutants_total", "oracle_cases"):
            _int(ev[k], f"{w}.evidence.{k}")
        _need(ev["mutants_killed"] <= ev["mutants_total"], f"{w}.evidence", "mutants_killed > mutants_total")
        _str(it["gloss_en"], f"{w}.gloss_en", nullable=True)
        if it["state"] == "STALE":
            _str(it["stale_reason"], f"{w}.stale_reason", nonempty=True)
        else:
            _need(it["stale_reason"] is None, f"{w}.stale_reason", "only STALE items carry a stale_reason")
        if it["state"] in EVIDENCED_STATES:
            _need(ev["citations"] and ev["tests"], f"{w}.evidence", f"{it['state']} needs citations and tests")
            _need(ev["mutants_killed"] == ev["mutants_total"], f"{w}.evidence",
                  f"{it['state']} needs every mutant killed")
        if it["state"] == "OPTIONAL_ABSENT":
            _need(not ev["tests"] and ev["mutants_killed"] == 0 and ev["mutants_total"] == 0
                  and ev["oracle_cases"] == 0, f"{w}.evidence",
                  "OPTIONAL_ABSENT needs no tests, mutants, or oracle cases")
    _need(_same_json(doc["summary"], summarize(items)), "verdict.summary",
          "does not match items (values and JSON types); build it with summarize()")
    return doc


# ---------------------------------------------------------------------------------- Slice / SpecDiff (aux)
def validate_slice(doc):
    _keys(doc, ("count", "counts", "build_sections", "items"), "slice")
    items = _list(doc["items"], "slice.items")
    _need(doc["count"] == len(items), "slice.count", f"{doc['count']} != {len(items)} items")
    counts = {r: 0 for r in SLICE_ROLES}
    for i, it in enumerate(items):
        w = f"slice.items[{i}]"
        _keys(it, ("id", "role", "law_params", "path"), w)
        _id(it["id"], f"{w}.id")
        _need(it["role"] in SLICE_ROLES, f"{w}.role", f"expected one of {SLICE_ROLES}, got {it['role']!r}")
        counts[it["role"]] += 1
        for p in _list(it["law_params"], f"{w}.law_params"):
            _need(isinstance(p, str) and PARAM_RE.fullmatch(p), f"{w}.law_params", f"bad param name {p!r}")
    _need(doc["counts"] == counts, "slice.counts", f"{doc['counts']} != recount {counts}")
    return doc


def validate_spec_diff(doc):
    _keys(doc, ("from", "to", "from_sha256", "to_sha256", "summary") + DIFF_BUCKETS, "diff")
    for k in ("from_sha256", "to_sha256"):
        _need(isinstance(doc[k], str) and SHA256_RE.fullmatch(doc[k]), f"diff.{k}", "expected 64 lowercase hex chars")
    _obj(doc["summary"], "diff.summary")
    for b in DIFF_BUCKETS:
        _list(doc[b], f"diff.{b}")
        _need(doc["summary"].get(b) == len(doc[b]), f"diff.summary.{b}", f"!= len({b}) = {len(doc[b])}")
    return doc


VALIDATORS = {"Spec": validate_spec, "LawParams": validate_law_params, "Mapping": validate_mapping,
              "Verdict": validate_verdict, "Slice": validate_slice, "SpecDiff": validate_spec_diff}
AUX_TYPES = ("Slice", "SpecDiff")   # never fail the selftest


def classify_spec_file(path):
    """Which contract a file in data/spec/ is, or None (skipped with a reason)."""
    name = Path(path).name
    if re.match(r"^v[^/]*\.json$", name):
        return "Spec"
    if name == "slice.json":
        return "Slice"
    if name.startswith("diff_") and name.endswith(".json"):
        return "SpecDiff"
    return None


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------------------------- selftest
# Each invalid fixture must fail for the stated reason (substring of the ContractError), not by accident.
INVALID_EXPECT = {
    "Spec": "count",
    "LawParams": "strictly after",
    "Mapping": "kind",
    "Verdict": "PROVEN needs every mutant killed",
    "Slice": "role",
    "SpecDiff": "summary.added",
}


def selftest(spec_dir=SPEC_DIR, fixtures=CONTRACT_FIXTURES, out=sys.stdout):
    """Returns the number of hard failures (0 = pass). Aux-shape problems print WARN and do not count."""
    fails = 0

    def report(tag, msg):
        print(f"{tag:5} {msg}", file=out)

    files = sorted(Path(spec_dir).glob("*.json"))
    if not any(classify_spec_file(f) == "Spec" for f in files):
        report("FAIL", f"no data/spec/v*.json found in {spec_dir}")
        fails += 1
    for f in files:
        kind = classify_spec_file(f)
        if kind is None:
            report("SKIP", f"{f.name}: not a known data/spec shape")
            continue
        try:
            VALIDATORS[kind](load(f))
            report("ok", f"{f.name} as {kind}")
        except Exception as e:  # noqa: BLE001  any shape problem is reported, never a crash
            if kind in AUX_TYPES:
                report("WARN", f"{f.name} as {kind} (aux shape, not a selftest failure): {e}")
            else:
                report("FAIL", f"{f.name} as {kind}: {e}")
                fails += 1

    for kind, validate in VALIDATORS.items():
        stem = kind.lower()
        try:
            validate(load(Path(fixtures) / f"{stem}.valid.json"))
            report("ok", f"fixture {stem}.valid.json accepted")
        except (ContractError, OSError, ValueError) as e:
            report("FAIL", f"fixture {stem}.valid.json: {e}")
            fails += 1
        try:
            validate(load(Path(fixtures) / f"{stem}.invalid.json"))
            report("FAIL", f"fixture {stem}.invalid.json was accepted")
            fails += 1
        except ContractError as e:
            if INVALID_EXPECT[kind] in str(e):
                report("ok", f"fixture {stem}.invalid.json rejected: {e}")
            else:
                report("FAIL", f"fixture {stem}.invalid.json rejected for the wrong reason: {e}")
                fails += 1
        except (OSError, ValueError) as e:
            report("FAIL", f"fixture {stem}.invalid.json unreadable: {e}")
            fails += 1

    for kind in ("Verdict", "LawParams", "Mapping"):
        try:
            doc = load(Path(fixtures) / f"{kind.lower()}.valid.json")
            doc["schema_version"] = SCHEMA_VERSION + 1
            VALIDATORS[kind](doc)
            report("FAIL", f"{kind} with schema_version {SCHEMA_VERSION + 1} was accepted")
            fails += 1
        except ContractError as e:
            report("ok" if "schema_version mismatch" in str(e) else "FAIL", f"{kind} schema_version bump: {e}")
            fails += "schema_version mismatch" not in str(e)
        except (OSError, ValueError, TypeError) as e:
            report("FAIL", f"{kind} schema_version bump: fixture unusable: {e}")
            fails += 1

    report("PASS" if not fails else "FAIL", f"contracts selftest, schema_version {SCHEMA_VERSION}, {fails} failure(s)")
    return fails


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    if argv[:1] == ["--selftest"]:
        return 1 if selftest() else 0
    if len(argv) == 2 and argv[0] in VALIDATORS:
        VALIDATORS[argv[0]](load(argv[1]))
        print(f"ok {argv[1]} as {argv[0]}")
        return 0
    print("usage: python3 -m app.contracts --selftest | <" + "|".join(VALIDATORS) + "> FILE", file=sys.stderr)
    return 2


if __name__ == "__main__":
    try:
        sys.exit(main())
    except ContractError as e:
        print(f"invalid: {e}", file=sys.stderr)
        sys.exit(1)
