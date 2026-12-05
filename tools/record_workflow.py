"""Build the offline business-flow coverage report using the complete jidou-kit test suite."""
import argparse
import ast
from collections import defaultdict
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import workflow_checks as checks
import workflow_shared as shared

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "jidou-kit"
PKG = KIT / "jidou_kit"
DATA = ROOT / "docs/workflow"
SOURCE_SUFFIXES = {".py", ".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx", ".html", ".css", ".sh", ".bash", ".sql"}


def git(*args):
    return subprocess.check_output(["git", *args], cwd=ROOT).decode().strip()


def source_files():
    paths = git("ls-files", "-z", "-c").split("\0")
    paths.extend(git("ls-files", "-z", "--others", "--exclude-standard", "--",
                     "jidou-kit/jidou_kit", "jidou-kit/tests").split("\0"))
    return sorted({p for p in paths if p != "docs/workflow/coverage.js" and Path(p).suffix in SOURCE_SUFFIXES and (ROOT / p).is_file()})


def definitions(package=PKG, root=ROOT):
    """Index every declared product function, including uncalled and unmapped functions."""
    result = {}
    for path in sorted(package.rglob("*.py")):
        if "tests" in path.relative_to(package).parts or path.name.startswith("test_"):
            continue
        module = path.relative_to(package).with_suffix("").as_posix().replace("/", ".")

        def visit(body, prefix):
            for item in body:
                if isinstance(item, ast.ClassDef):
                    visit(item.body, prefix + item.name + ".")
                elif isinstance(item, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    key = module + "." + prefix + item.name
                    result[key] = {"path": path.relative_to(root).as_posix(), "line": item.lineno}
                    if item.decorator_list:
                        result[key]["callLine"] = item.decorator_list[0].lineno
                    visit(item.body, prefix + item.name + ".<locals>.")

        visit(ast.parse(path.read_text(encoding="utf-8")).body, "")
    return result


def outcome(frame, value, key):
    if isinstance(value, dict):
        if key == "exchange.TrackedPost.send" and value.get("status") == "delivered" and value.get("tracking"):
            return {"認定": "approved", "却下": "rejected"}.get(value.get("decision"))
        if key in {"exchange.Correspondence.document", "exchange.Correspondence.deliver"}:
            if value.get("title") and value.get("fields") and value.get("destination"):
                if key.endswith(".document") or (value.get("receipt") or {}).get("digest"):
                    return value.get("kind")
        if key in {"casework.Casework.revision_filing", "casework.Casework.termination_filing",
                   "casework.Casework.change_filing"} and value.get("source_reference"):
            return value["kind"] + ":" + value["channel"]
        if key == "casework.Casework._check" and "complete" in value:
            return value["kind"]
        if key in {"casework.Casework.review_revision", "casework.Casework.unpaid_decision"}:
            return value.get("result")
        if key == "casework.Casework.change_review" and value.get("verified"):
            return "verified"
        if key == "settlement.Settlement._check_adjustment" and value.get("authority"):
            return value["category"]
    if key in ("review.ReviewLedger.decide", "review.ReviewLedger.decision_notice") and isinstance(value, dict):
        if key.endswith(".decision_notice") and not value.get("本文"):
            return None
        return {"認定": "approved", "却下": "rejected"}.get(value.get("審査結果"))
    if key == "intake.IntakeLedger.register_claim" and isinstance(value, dict) and isinstance(value.get("claim"), dict) and value["claim"].get("申請方法") == "窓口":
        return "counter"
    if key == "status.StatusLedger.import_online" and isinstance(value, dict) and value.get("state") == "imported":
        return "imported"
    if key == "status_review.StatusReviewLedger._targets" and frame.f_locals.get("todoke") == "要" and value:
        return "filers"
    return None


class Evidence(unittest.TestResult):
    def __init__(self, functions, root=ROOT, roots=None):
        super().__init__()
        self.functions = functions
        self.roots = roots or {}
        self.frames = {}
        self.calls = defaultdict(set)
        self.entries = defaultdict(set)
        self.returns = defaultdict(set)
        self.current = None
        self.code_keys = {}
        self.files = defaultdict(dict)
        for ref, info in functions.items():
            self.files[str(root / info["path"])][info.get("callLine", info["line"])] = ref

    def startTest(self, test):
        super().startTest(test)
        self.current = test.id()

    def stopTest(self, test):
        self.current = None
        super().stopTest(test)

    def profile(self, frame, event, value):
        if self.current is None or event not in ("call", "return"):
            return
        code = frame.f_code
        if code not in self.code_keys:
            self.code_keys[code] = self.files.get(code.co_filename, {}).get(code.co_firstlineno)
        key = self.code_keys[code]
        if key is None:
            return
        if event == "call":
            caller_frame = frame.f_back
            while caller_frame and caller_frame.f_code.co_name in {"<listcomp>", "<setcomp>", "<dictcomp>", "<genexpr>"}:
                caller_frame = caller_frame.f_back
            parent, business = self.frames.get(caller_frame, (None, None))
            if parent and business:
                self.calls[business, parent, key].add(self.current)
            owners = self.roots.get(key, ())
            if not business and len(owners) == 1:
                business = next(iter(owners))
            self.frames[frame] = (key, business)
            self.entries[key].add(self.current)
        else:
            self.frames.pop(frame, None)
        if event == "return" and value is not None:
            self.returns[key].add(self.current)
            tag = outcome(frame, value, key)
            if tag:
                self.returns[key + "#" + tag].add(self.current)


def run_suite(functions, kit=KIT, root=ROOT, roots=None):
    sys.path.insert(0, str(kit))
    suite = unittest.defaultTestLoader.discover(str(kit / "tests"), top_level_dir=str(kit))
    result = Evidence(functions, root, roots)
    previous = sys.getprofile()
    sys.setprofile(result.profile)
    try:
        suite.run(result)
    finally:
        sys.setprofile(previous)
    if not result.wasSuccessful() or result.testsRun == 0:
        for test, reason in result.errors + result.failures:
            print(test, reason, file=sys.stderr)
        raise SystemExit("Test run failed. Previous report preserved.")
    return result


def build_example(revision=None):
    catalog = json.loads((DATA / "catalog.json").read_text(encoding="utf-8"))
    source = ROOT / "data/raw/workflow" / catalog["source"]
    if hashlib.sha256(source.read_bytes()).hexdigest() != catalog["sha256"]:
        raise ValueError("Source changed. Review the step catalog before regenerating.")
    return build(catalog, KIT, PKG, ROOT, source_files(), revision or "bundled source", True)


def default_checklist():
    requirements = json.loads((ROOT / "data/spec/v2.0.json").read_text(encoding="utf-8"))["requirements"]
    glosses = json.loads((ROOT / "app/web/fixtures/gloss_en.json").read_text(encoding="utf-8"))["glosses"]
    return [{"id": req["id"], "section": req["path"][1], "business": req["path"][0].partition(".")[0],
             "ja": req["name"] or req["text"].splitlines()[0], "en": glosses.get(req["id"], ""),
             "applicability": req["class"]["general"]} for req in requirements]


def implementation_catalog(kit, package, root, functions, checklist=None):
    """Join the fixed feature baseline with adoption decisions and resolved source references."""
    manifest = kit / "mapping.json"
    mapping = json.loads(manifest.read_text(encoding="utf-8")) if manifest.is_file() else None
    baseline = {}
    for requirement in default_checklist() if checklist is None else checklist:
        row = requirement.copy()
        fid = row["id"]
        entry = mapping.get(fid) if isinstance(mapping, dict) else None
        if isinstance(entry, dict) and entry.get("kind") == "not_adopted":
            row["notAdopted"] = entry.get("ref", "")
        baseline[fid] = row
    if not isinstance(mapping, dict):
        return list(baseline.values()), None
    symbols = {}
    for key, info in functions.items():
        path = root / info["path"]
        relative = path.relative_to(kit).as_posix()
        module = ".".join(path.relative_to(package).with_suffix("").parts)
        qualname = key.removeprefix(module + ".")
        symbols[relative + ":" + qualname] = key
    features = []
    for fid, item in sorted(mapping.items()):
        if not isinstance(item, dict) or item.get("kind") not in {"code", "route", "screen"}:
            continue
        refs = dict.fromkeys(ref for ref in (item.get("ref"), item.get("entrypoint")) if isinstance(ref, str) and ref)
        req = baseline.get(fid, {})
        features.append({"id": fid, "kind": item["kind"], "business": req.get("business"),
                         "ja": req.get("ja", ""), "en": req.get("en", ""),
                         "refs": [{"ref": ref, "symbol": symbols.get(ref)} for ref in refs],
                         "tests": [t for t in item.get("tests", []) if isinstance(t, str)]})
    return list(baseline.values()), features


def build(catalog, kit, package, root, files, revision, execute=False, provenance=None, profile=None, baseline=None, checklist=None, agent_run=None):
    """Shared analysis boundary for the bundled example and manually imported pairs."""
    if profile is None:
        profile = checks.read_profile(kit, catalog)
    if provenance is not None:
        provenance["project"] = profile.get("project", provenance["source"])
    functions = definitions(package, root)
    for step in checks.steps(catalog).values():
        full = step.get("completeMapping")
        if full and step["id"] not in profile.get("mappings", {}) and all(ref in functions for ref in full["refs"]):
            step.pop("limit", None)
            step.update(full)
    catalog["requirements"], catalog["features"] = implementation_catalog(kit, package, root, functions, checklist)
    result = run_suite(functions, kit, root, shared.business_roots(catalog)) if execute else Evidence(functions, root)
    cases_by_step = defaultdict(list)
    if agent_run is not None:
        catalog["agentTesting"] = agent_run
        result.testsRun = len(agent_run["cases"])
        for case in agent_run["cases"]:
            cases_by_step[case["activity"]].append(case)
            for ref in case["entered"]:
                result.entries[ref].add(case["test"])
            if case["passed"] and case["pointer"] != "/error":
                for ref in case["returned"]:
                    result.returns[ref].add(case["test"])
    tests = sorted({test for names in result.entries.values() for test in names})
    indexes = {name: i for i, name in enumerate(tests)}
    seen = set()
    for flow in catalog["flows"]:
        flow_ids = {step["id"] for branch in flow["branches"] for step in branch["steps"]}
        for branch in flow["branches"]:
            for step in branch["steps"]:
                step_id = step["id"]
                if step_id in seen or not set(step["previous"]) <= flow_ids:
                    raise ValueError("Invalid or duplicate step: " + step_id)
                seen.add(step_id)
                refs = step.get("refs", [])
                tag = step.get("outcome")
                step["evidence"] = {}
                for ref in refs:
                    signature = ref + ("#" + tag if tag else "")
                    names = result.returns.get(signature, set())
                    if agent_run is not None:
                        names = names.intersection(c["test"] for c in cases_by_step[step_id])
                    step["evidence"][ref] = sorted(indexes[name] for name in names)
                if not refs or not any(ref in functions for ref in refs):
                    state = "gap"
                elif not all(step["evidence"].values()):
                    state = "partial" if any(step["evidence"].values()) else "untested"
                else:
                    incomplete = step.get("limit") or any(not c["passed"] for c in cases_by_step[step_id])
                    state = "partial" if incomplete else "covered"
                step["status"] = state
    for feature in catalog["features"] or []:
        for ref in feature["refs"]:
            if ref["symbol"]:
                functions[ref["symbol"]].setdefault("ids", []).append(feature["id"])
    for key, info in functions.items():
        info["tests"] = sorted(indexes[t] for t in result.entries.get(key, set()))
    digest = hashlib.sha256()
    for path in sorted(p for p in kit.rglob("*") if p.suffix in {".py", ".json"} and p.is_file()):
        digest.update(path.relative_to(kit).as_posix().encode() + b"\0")
        digest.update(hashlib.sha256(path.read_bytes()).digest())
    catalog.update(revision=revision, productHash=digest.hexdigest(), functions=functions,
                   tests=tests, testCount=result.testsRun, skipped=len(result.skipped), files=files)
    catalog["shared"] = shared.report(catalog, package, root, result.calls if execute else None)
    measured = checks.intake_cases(kit, package) if execute and not catalog.get("customWorkflow") else []
    catalog["verification"] = checks.verification(catalog, profile, measured)
    if baseline:
        catalog["comparison"] = checks.compare(baseline, catalog)
    if provenance:
        catalog["importInfo"] = provenance
    return "const workflowCoverage = " + json.dumps(catalog, ensure_ascii=False, separators=(",", ":")) + ";\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail if the snapshot differs")
    args = parser.parse_args()
    target = DATA / "coverage.js"
    content = build_example()
    if args.check:
        if not target.exists() or target.read_text(encoding="utf-8") != content:
            raise SystemExit("Workflow report is stale.")
    else:
        with tempfile.NamedTemporaryFile(mode="w", dir=DATA, encoding="utf-8", delete=False) as tmp:
            tmp.write(content)
        os.replace(tmp.name, target)
    print("Workflow coverage verified.")


if __name__ == "__main__":
    main()
