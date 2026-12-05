"""Is each mapped 機能ID function actually called, and from where?

Three views per mapped function (`ref` and `entrypoint` in jidou-kit/mapping.json):
  static   - call sites in product code (jidou_kit/*.py) other than its own body (name-based AST scan)
  tests    - executed while the jidou-kit unittest suite runs (runtime profile hook)
  product  - executed when the 20 official-shape sample envelopes go through the front door
             (`intake.process_envelope`), i.e. reachable in the real intake flow

Run (Python 3.11+, for code.co_qualname):  python3.14 tools/reachability.py [--json out.json]
"""
import argparse, ast, json, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SUT = ROOT / "jidou-kit"
PKG = SUT / "jidou_kit"


def mapped_functions():
    m = json.loads((SUT / "mapping.json").read_text(encoding="utf-8"))
    out = {}
    for fid, e in m.items():
        if fid == "schema_version" or e["kind"] == "not_adopted":
            continue
        for ref in {e["ref"], e.get("entrypoint", e["ref"])}:
            path, qual = ref.split(":")
            out.setdefault((Path(path).stem, qual), set()).add(fid)
    return out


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


def profile(run):
    seen = set()

    def hook(frame, event, arg):
        if event == "call":
            co = frame.f_code
            p = Path(co.co_filename)
            if p.parent == PKG:
                seen.add((p.stem, co.co_qualname))
    sys.setprofile(hook)
    try:
        run()
    finally:
        sys.setprofile(None)
    return seen


def run_tests():
    suite = unittest.defaultTestLoader.discover(str(SUT / "tests"), top_level_dir=str(SUT))
    res = unittest.TextTestRunner(stream=open("/dev/null", "w"), verbosity=0).run(suite)
    assert res.wasSuccessful(), "jidou-kit tests failed"


def run_product():
    from jidou_kit import intake
    for f in sorted((ROOT / "data" / "fixtures" / "applications").glob("*.json")):
        intake.process_envelope(json.loads(f.read_text(encoding="utf-8"))["request"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--json")
    a = ap.parse_args()
    sys.path.insert(0, str(SUT))
    funcs, callers = mapped_functions(), static_callers()
    in_tests, in_product = profile(run_tests), profile(run_product)
    rows = []
    for (mod, qual), ids in sorted(funcs.items(), key=lambda kv: sorted(kv[1])[0]):
        name = qual.split(".")[-1]
        own = f"{mod}:{qual}"
        sites = sorted({c for c in callers.get(name, []) if c != own and not c.startswith(own + ".")})
        rows.append({"ids": sorted(ids), "function": own, "static_callers": sites,
                     "called_in_tests": (mod, qual) in in_tests, "called_in_product_flow": (mod, qual) in in_product})
    print(f"{'機能ID':<17} {'function':<55} tests  product-flow  product callers")
    for r in rows:
        print(f"{','.join(r['ids']):<17} {r['function']:<55} {'yes' if r['called_in_tests'] else 'NO ':<6} "
              f"{'yes' if r['called_in_product_flow'] else '-':<13} {len(r['static_callers'])}")
    n = len(rows)
    print(f"\nmapped functions: {n} | executed by tests: {sum(r['called_in_tests'] for r in rows)} | "
          f"reached from process_envelope: {sum(r['called_in_product_flow'] for r in rows)} | "
          f"no caller in product code: {sum(not r['static_callers'] for r in rows)}")
    if a.json:
        Path(a.json).write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    main()
