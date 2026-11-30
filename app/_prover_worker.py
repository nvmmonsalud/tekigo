"""Private subprocess entry point; never import the SUT in the prover process."""
import copy
import importlib
import io
import json
from pathlib import Path
import sys
import unittest
from contextlib import redirect_stdout, redirect_stderr

from app.contracts import validate_law_params, validate_mapping, validate_verdict, summarize
from oracle.jidouteate import Oracle, OutOfDomain, generate_households
from oracle.cases import AMOUNT_CASES, INTAKE_CASES, PAYMENT_CASES
from oracle.mutants import build


def resolve(root, ref):
    file, symbol = ref.split(":", 1)
    path = (root / file).resolve()
    if root not in path.parents or path.suffix != ".py":
        raise ValueError("reference must be a Python file inside the SUT")
    module = importlib.import_module(".".join(Path(file).with_suffix("").parts))
    if Path(module.__file__).resolve() != path:
        raise ValueError("reference resolved outside SUT")
    owner = module
    parts = symbol.split(".")
    for part in parts[:-1]:
        owner = getattr(owner, part)
    return owner, parts[-1], getattr(owner, parts[-1])


def probes(method, oracle, n):
    """Generated inputs plus TK-2's boundary tables, across both legal regimes."""
    dates = ("2022-09-30", "2022-10-01", "2023-12-03", "2023-12-04",
             "2024-04-01", "2024-09-30", "2024-10-01", "2025-04-01")
    if method == "payment_months":
        return [(d,) for d in dates] + [(c["as_of"],) for c in PAYMENT_CASES]
    inputs = []
    for h in generate_households(n):
        for d in dates:
            if method == "check_application":
                try:
                    docs = oracle.required_documents(h, d)
                except OutOfDomain:
                    docs = []
                # Full, empty, and each missing document, independently.
                for submitted in [docs, []] + [[x for x in docs if x != missing] for missing in docs]:
                    inputs.append(({"household": h, "submitted": submitted}, d))
            else:
                inputs.append((h, d))
    if method in ("monthly_amount", "explain"):
        inputs += [(c["household"], c["as_of"]) for c in AMOUNT_CASES]
    if method in ("check_application", "required_documents"):
        inputs += [(c["application"] if method == "check_application" else c["application"]["household"],
                    c["as_of"]) for c in INTAKE_CASES]
    return inputs


def run_tests(root, entry, target):
    suite = unittest.TestSuite()
    for ref in entry["tests"]:
        resolve(root, ref)
        # Resolve the owning TestCase, not a loader error disguised as a test.
        file, symbol = ref.split(":", 1)
        module = importlib.import_module(".".join(Path(file).with_suffix("").parts))
        names = symbol.split(".")
        if len(names) != 2:
            raise ValueError("test reference must be file.py:TestCase.test_method")
        cls = getattr(module, names[0])
        if not isinstance(cls, type) or not issubclass(cls, unittest.TestCase):
            raise ValueError("test owner must be unittest.TestCase")
        suite.addTest(cls(names[1]))
    hits = [0]
    code = getattr(target, "__code__", None)

    def trace(frame, event, arg):
        if event == "call" and frame.f_code is code:
            hits[0] += 1
        return trace

    sys.settrace(trace)
    try:
        result = unittest.TextTestRunner(stream=io.StringIO()).run(suite)
    finally:
        sys.settrace(None)
    return {"tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
            "skipped": len(result.skipped), "expected_failures": len(result.expectedFailures),
            "unexpected_successes": len(result.unexpectedSuccesses), "target_calls": hits[0]}


def execute(root, entry, params, mode, mutant, count):
    oracle = Oracle(params)
    owner, attr, target = resolve(root, entry.get("entrypoint", entry["ref"]))
    method = entry.get("oracle_method")
    if mode == "tests":
        return run_tests(root, entry, target)
    allowed = ("monthly_amount", "explain", "payment_months", "required_documents", "check_application")
    if method not in allowed:
        raise ValueError("law-linked mapping needs a supported oracle_method")
    reference = getattr(oracle, method)
    inputs = probes(method, oracle, count)
    cases = excluded = mismatches = 0
    changed = False
    mutated = getattr(build(mutant, params), method) if mode == "mutant" else None
    for args in inputs:
        try:
            expected = reference(*copy.deepcopy(args))
        except OutOfDomain:
            excluded += 1
            continue
        cases += 1
        if mode == "oracle":
            try:
                actual = target(*copy.deepcopy(args))
                # bool == int must not turn a false answer into an oracle match.
                mismatches += type(actual) is not type(expected) or actual != expected
            except Exception:
                mismatches += 1
        else:
            try:
                changed |= mutated(*copy.deepcopy(args)) != expected
            except OutOfDomain:
                continue
    if mode == "oracle":
        return {"oracle_cases": cases, "oracle_excluded": excluded, "oracle_mismatches": mismatches}
    if not changed:
        return {"mutation": "not_applicable", "applied": False}

    def sabotage(*args, **kwargs):
        return mutated(*args, **kwargs)

    # Tests import the SUT after the patch, including `from intake import f` aliases.
    setattr(owner, attr, sabotage)
    result = run_tests(root, entry, sabotage)
    result["applied"] = result["target_calls"] > 0
    result["mutation"] = ("killed" if result["applied"] and result["failures"] > 0
                          and result["errors"] == 0 and result["skipped"] == 0
                          and result["expected_failures"] == 0 else "survived")
    return result


def main():
    root, fid, mapping_file, params_file, mode, mutant, count = sys.argv[1:]
    root = Path(root).resolve()
    params = validate_law_params(json.loads(Path(params_file).read_text(encoding="utf-8")))
    entry = validate_mapping(json.loads(Path(mapping_file).read_text(encoding="utf-8")))[fid]
    sys.path.insert(0, str(root))
    # Reserve trusted app/oracle imports before the SUT gets an import path.
    report = {}
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            report = execute(root, entry, params, mode, mutant, int(count))
    except Exception as exc:
        report = {"infrastructure_error": type(exc).__name__}
    item = {"id": fid, "state": "UNVERIFIED", "class": "required", "gloss_en": None,
            "stale_reason": None, "evidence": {"citations": [], "tests": [], "mutants_killed": 0,
            "mutants_total": 0, "oracle_cases": 0, "worker_report": report}}
    doc = {"schema_version": 1, "spec_version": "worker", "municipality_type": "general", "method": "live",
           "generated_at": "1970-01-01T00:00:00+00:00", "items": [item], "summary": summarize([item])}
    print(json.dumps(validate_verdict(doc), ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
