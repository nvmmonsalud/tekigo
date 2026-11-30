"""Trusted report supervisor. Never imports or executes SUT Python code."""
import copy
from datetime import date, timedelta
import json
from pathlib import Path
import random
import subprocess
import sys

from app.contracts import validate_law_params, validate_mapping, validate_verdict, summarize
from oracle.jidouteate import Oracle, OutOfDomain, generate_households
from oracle.cases import AMOUNT_CASES, INTAKE_CASES, PAYMENT_CASES
from oracle.mutants import build

ROOT = Path(__file__).resolve().parents[1]


def typed_equal(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(typed_equal(actual[k], v) for k, v in expected.items())
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(typed_equal(a, e) for a, e in zip(actual, expected))
    return actual == expected


def probes(method, oracle, n, seed):
    """Fixed boundary cases plus per-run households and dates throughout the verified span."""
    dates = ["2022-09-30", "2022-10-01", "2023-12-03", "2023-12-04",
             "2024-04-01", "2024-09-30", "2024-10-01", "2025-04-01"]
    rng = random.Random(seed)
    start, end = date(2022, 10, 1), date(2026, 12, 31)
    dates += [(start + timedelta(days=rng.randrange((end - start).days + 1))).isoformat()
              for _ in range(max(24, n))]
    if method == "payment_months":
        return [(d,) for d in dates] + [(c["as_of"],) for c in PAYMENT_CASES]
    inputs = []
    for h in generate_households(n, seed=seed):
        for d in dates:
            if method == "check_application":
                try:
                    docs = oracle.required_documents(h, d)
                except OutOfDomain:
                    docs = []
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


class Execution:
    def __init__(self, root, entry, mode):
        # close_fds=True: the executor inherits only its RPC stdin/stdout/stderr.
        # In particular, it cannot write the supervisor's report stdout pipe.
        self.child = subprocess.Popen([sys.executable, "-I", "-S", "-B", str(ROOT / "app/_sut_runner.py")],
                                      stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                      stderr=subprocess.DEVNULL, text=True, close_fds=True)
        self.send({"root": str(root), "guard": str(ROOT / "app/guard/sitecustomize.py"),
                   "entry": entry, "mode": mode})

    def send(self, value):
        self.child.stdin.write(json.dumps(value, allow_nan=False) + "\n")
        self.child.stdin.flush()

    def receive(self):
        line = self.child.stdout.readline(2_000_001)
        if not line or len(line) > 2_000_000:
            raise ValueError("SUT runner exited or exceeded RPC limit")
        result = json.loads(line)
        if not isinstance(result, dict) or "event" not in result:
            raise ValueError("invalid SUT RPC (worker reports are not accepted)")
        if result["event"] == "infrastructure":
            raise ValueError(result.get("reason", "SUT infrastructure failure"))
        return result

    def finish(self):
        self.child.stdin.close()
        if self.child.wait() != 0:
            raise ValueError("SUT runner nonzero exit")
        if self.child.stdout.read(1):
            raise ValueError("unexpected trailing SUT output")
        self.child.stdout.close()

    def close(self):
        if self.child.poll() is None:
            self.child.kill()
        self.child.wait()
        self.child.stdin.close()
        self.child.stdout.close()


def test_report(report, entry):
    if report.get("event") != "tests" or set(report) != {"event", "result"}:
        raise ValueError("expected SUT test observations")
    result = report["result"]
    keys = {"tests_run", "failures", "errors", "skipped", "expected_failures",
            "unexpected_successes", "target_calls", "assertions"}
    if not isinstance(result, dict) or set(result) != keys | {"per_test"}:
        raise ValueError("invalid test observations")
    rows = result["per_test"]
    if not isinstance(rows, list) or len(rows) != len(entry["tests"]):
        raise ValueError("missing per-test observations")
    for row, ref in zip(rows, entry["tests"]):
        if not isinstance(row, dict) or set(row) != keys | {"ref"} or row["ref"] != ref:
            raise ValueError("invalid cited test observation")
        if any(type(row[k]) is not int or row[k] < 0 for k in keys) or row["tests_run"] not in (0, 1):
            raise ValueError("invalid test counts")
    if any(type(result[k]) is not int or result[k] != sum(r[k] for r in rows) for k in keys):
        raise ValueError("inconsistent test counts")
    return result


def execute(root, entry, params, mode, mutant, count, seed):
    oracle = Oracle(params)
    method = entry.get("oracle_method")
    observations = []
    excluded = 0
    mutated = None
    if mode != "tests":
        allowed = ("monthly_amount", "explain", "payment_months", "required_documents", "check_application")
        if method not in allowed:
            raise ValueError("law-linked mapping needs a supported oracle_method")
        reference = getattr(oracle, method)
        inputs = probes(method, oracle, count, seed)
        changed = False
        mutated = getattr(build(mutant, params), method) if mode == "mutant" else None
        for args in inputs:
            try:
                expected = reference(*copy.deepcopy(args))
            except OutOfDomain:
                excluded += 1
                continue
            observations.append((args, expected))
            if mutated:
                try:
                    changed |= not typed_equal(mutated(*copy.deepcopy(args)), expected)
                except OutOfDomain:
                    continue
        if mode == "mutant" and not changed:
            return {"mutation": "not_applicable", "applied": False}
    execution = Execution(root, entry, mode)
    try:
        if mode == "oracle":
            if execution.receive() != {"event": "ready"}:
                raise ValueError("expected SUT readiness")
            mismatches = 0
            for args, expected in observations:
                execution.send({"event": "call", "args": args})
                response = execution.receive()
                if response.get("event") == "value" and set(response) == {"event", "value"}:
                    mismatches += not typed_equal(response["value"], expected)
                elif response.get("event") == "exception" and set(response) == {"event", "type"}:
                    mismatches += 1
                else:
                    raise ValueError("expected SUT value")
            execution.send({"event": "done"})
            execution.finish()
            return {"oracle_cases": len(observations), "oracle_excluded": excluded,
                    "oracle_mismatches": mismatches}
        while True:
            response = execution.receive()
            if mode == "mutant" and response.get("event") == "mutation_call":
                if set(response) != {"event", "args", "kwargs"}:
                    raise ValueError("invalid mutation call")
                try:
                    value = mutated(*response["args"], **response["kwargs"])
                    execution.send({"event": "value", "value": value})
                except Exception:
                    execution.send({"event": "exception"})
            else:
                result = test_report(response, entry)
                break
        execution.finish()
        if mode == "mutant":
            result["applied"] = result["target_calls"] > 0
            result["mutation"] = ("killed" if result["applied"] and result["failures"] > 0
                                  and result["errors"] == 0 and result["skipped"] == 0
                                  and result["expected_failures"] == 0
                                  and result["unexpected_successes"] == 0 else "survived")
        return result
    finally:
        execution.close()


def main():
    root, fid, mapping_file, params_file, mode, mutant, count, seed = sys.argv[1:]
    params = validate_law_params(json.loads(Path(params_file).read_text(encoding="utf-8")))
    entry = validate_mapping(json.loads(Path(mapping_file).read_text(encoding="utf-8")))[fid]
    try:
        report = execute(Path(root).resolve(), entry, params, mode, mutant, int(count), int(seed))
    except Exception as exc:
        report = {"infrastructure_error": type(exc).__name__ + ": " + str(exc)}
    loaded = set()
    for module in list(sys.modules.values()):
        filename = getattr(module, "__file__", None)
        if filename:
            path = Path(filename).resolve()
            if ROOT in path.parents:
                loaded.add(path.relative_to(ROOT).as_posix())
    report["_engine_modules"] = sorted(loaded)
    item = {"id": fid, "state": "UNVERIFIED", "class": "required", "gloss_en": None,
            "stale_reason": None, "evidence": {"citations": [], "tests": [], "mutants_killed": 0,
            "mutants_total": 0, "oracle_cases": 0, "worker_report": report}}
    doc = {"schema_version": 1, "spec_version": "worker", "municipality_type": "general", "method": "live",
           "generated_at": "1970-01-01T00:00:00+00:00", "items": [item], "summary": summarize([item])}
    print(json.dumps(validate_verdict(doc), ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
