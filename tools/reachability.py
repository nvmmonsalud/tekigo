"""Is each mapped 機能ID function actually called, and from where?

A function nobody can call is not a working function of the system, even if its own tests pass. Per mapped function
(`ref` and `entrypoint` in jidou-kit/mapping.json, adopted ◎/○ IDs of --spec only):
  static    - call sites in product code (jidou_kit/*.py) other than its own body (name-based AST scan)
  tests     - executed while the jidou-kit unittest suite runs
  frontdoor - executed *through a product entry point*: inside `app.Madoguchi.dispatch` while tests/test_app.py runs,
              or inside `intake.process_envelope` for the 20 official-shape sample envelopes

--check (exit 1 on failure) enforces the whitelist at the dispatcher (every `app.OPERATIONS` target is an adopted
◎/○ mapped function in --spec) and reachability (every adopted mapped function is reached through a front door).

Run: python3 tools/reachability.py [--spec v2.0] [--check] [--json out.json]   (Python 3.9+)
"""
import argparse, ast, json, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUT = ROOT / "jidou-kit"
PKG = SUT / "jidou_kit"
FRONT_DOORS = {("app", "Madoguchi.dispatch"), ("intake", "process_envelope")}


def adopted_refs(spec_version, municipality="general"):
    m = json.loads((SUT / "mapping.json").read_text(encoding="utf-8"))
    spec = json.loads((ROOT / "data" / "spec" / f"{spec_version}.json").read_text(encoding="utf-8"))
    cls = {r["id"]: r["class"][municipality] for r in spec["requirements"]}
    out = {}
    for fid, e in m.items():
        if fid == "schema_version" or e["kind"] == "not_adopted" or cls.get(fid) not in ("required", "optional"):
            continue
        for ref in {e["ref"], e.get("entrypoint", e["ref"])}:
            out.setdefault(ref, set()).add(fid)
    return out


def key(ref):
    path, qual = ref.split(":")
    return Path(path).stem, qual


def static_callers():
    """name -> list of 'module:enclosing_qualname' that call it (attribute or bare name)."""
    callers = {}
    for f in sorted(PKG.glob("*.py")):
        tree = ast.parse(f.read_text(encoding="utf-8"))

        def walk(node, scope):
            for child in ast.iter_child_nodes(node):
                if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    walk(child, scope + [child.name])
                    continue
                if isinstance(child, ast.Call):
                    fn = child.func
                    name = fn.attr if isinstance(fn, ast.Attribute) else fn.id if isinstance(fn, ast.Name) else None
                    if name:
                        callers.setdefault(name, []).append(f"{f.stem}:{'.'.join(scope) or '<module>'}")
                walk(child, scope)
        walk(tree, [])
    return callers


def qualname(frame):
    co = frame.f_code
    q = getattr(co, "co_qualname", None)  # 3.11+
    if q:
        return q
    self = frame.f_locals.get("self")
    return f"{type(self).__name__}.{co.co_name}" if self is not None else co.co_name


def profile(run):
    """Returns (functions executed, functions executed while a front door is on the stack)."""
    seen, via_door, depth = set(), set(), [0]

    def hook(frame, event, arg):
        p = Path(frame.f_code.co_filename)
        if p.parent != PKG:
            return
        k = (p.stem, qualname(frame))
        if event == "call":
            seen.add(k)
            if depth[0] > 0:
                via_door.add(k)
            if k in FRONT_DOORS:
                depth[0] += 1
                via_door.add(k)
        elif event == "return" and k in FRONT_DOORS:
            depth[0] -= 1
    sys.setprofile(hook)
    try:
        run()
    finally:
        sys.setprofile(None)
    return seen, via_door


def run_suite(pattern="test*.py"):
    suite = unittest.defaultTestLoader.discover(str(SUT / "tests"), pattern=pattern, top_level_dir=str(SUT))
    with open("/dev/null", "w") as sink:
        res = unittest.TextTestRunner(stream=sink, verbosity=0).run(suite)
    assert res.wasSuccessful(), f"jidou-kit tests failed ({pattern})"


def run_samples():
    from jidou_kit import intake
    for f in sorted((ROOT / "data" / "fixtures" / "applications").glob("*.json")):
        intake.process_envelope(json.loads(f.read_text(encoding="utf-8"))["request"])


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", default="v2.0")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    if str(SUT) not in sys.path:
        sys.path.insert(0, str(SUT))
    refs, callers = adopted_refs(a.spec), static_callers()
    in_tests, _ = profile(run_suite)
    _, door_samples = profile(run_samples)
    has_app = (PKG / "app.py").exists()
    door_app = profile(lambda: run_suite("test_app.py"))[1] if has_app else set()
    via_door = door_samples | door_app
    problems = []
    if has_app:
        from jidou_kit import app
        for op, target in sorted(app.OPERATIONS.items()):
            if target not in refs:
                problems.append(f"OPERATIONS[{op!r}] -> {target}: not an adopted ◎/○ mapped function in {a.spec}")
    rows = []
    for ref, ids in sorted(refs.items(), key=lambda kv: sorted(kv[1])[0]):
        mod, qual = key(ref)
        own = f"{mod}:{qual}"
        sites = sorted({c for c in callers.get(qual.split(".")[-1], []) if c != own and not c.startswith(own + ".")})
        row = {"ids": sorted(ids), "function": ref, "static_callers": sites,
               "called_in_tests": (mod, qual) in in_tests, "reached_from_front_door": (mod, qual) in via_door}
        rows.append(row)
        if not row["called_in_tests"]:
            problems.append(f"{','.join(row['ids'])} {ref}: never executed by the tests")
        if not row["reached_from_front_door"]:
            problems.append(f"{','.join(row['ids'])} {ref}: not reachable from a front door")
    print(f"{'機能ID':<17} {'function':<62} tests  front-door  product-callers")
    for r in rows:
        print(f"{','.join(r['ids']):<17} {r['function']:<62} {'yes' if r['called_in_tests'] else 'NO':<6} "
              f"{'yes' if r['reached_from_front_door'] else '-':<11} {len(r['static_callers'])}")
    print(f"\nspec {a.spec} | adopted mapped functions: {len(rows)} | executed by tests: "
          f"{sum(r['called_in_tests'] for r in rows)} | reached from a front door: "
          f"{sum(r['reached_from_front_door'] for r in rows)} | no caller in product code: "
          f"{sum(not r['static_callers'] for r in rows)} | dispatcher: {'jidou_kit/app.py' if has_app else 'none'}")
    if a.json:
        Path(a.json).write_text(json.dumps({"spec": a.spec, "rows": rows, "problems": problems},
                                           ensure_ascii=False, indent=2), encoding="utf-8")
    if a.check:
        for p in problems:
            print("FAIL", p)
        print("reachability check:", "OK" if not problems else f"{len(problems)} problem(s)")
        return 1 if problems else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())
