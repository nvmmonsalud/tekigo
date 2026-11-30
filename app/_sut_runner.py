"""Untrusted SUT executor. Stdlib only; no app/oracle imports or report descriptor.

Its JSON RPC replies are untrusted observations, never worker reports. The trusted
supervisor owns oracle expectations, applicability, comparisons and report output.
"""
import importlib
import importlib.abc
import io
import json
from pathlib import Path
import runpy
import sys
import unittest
from contextlib import redirect_stdout, redirect_stderr
from functools import wraps


class OracleImportDenied(ImportError):
    pass


class NoOracle(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path=None, target=None):
        if fullname.split(".")[0] in ("oracle", "app"):
            raise OracleImportDenied("SUT imports of oracle/app are denied")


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


def run_tests(root, entry, target):
    keys = ("tests_run", "failures", "errors", "skipped", "expected_failures",
            "unexpected_successes", "target_calls", "assertions")
    suite = unittest.TestSuite()
    rows, by_test = [], {}
    for ref in entry["tests"]:
        resolve(root, ref)
        file, symbol = ref.split(":", 1)
        module = importlib.import_module(".".join(Path(file).with_suffix("").parts))
        names = symbol.split(".")
        if len(names) != 2:
            raise ValueError("test reference must be file.py:TestCase.test_method")
        cls = getattr(module, names[0])
        if not isinstance(cls, type) or not issubclass(cls, unittest.TestCase):
            raise ValueError("test owner must be unittest.TestCase")
        test = cls(names[1])
        row = dict({k: 0 for k in keys}, ref=ref)
        rows.append(row)
        by_test[id(test)] = row
        suite.addTest(test)
    active = [None]
    code = getattr(target, "__code__", None)

    def counts(result):
        return {"tests_run": result.testsRun, "failures": len(result.failures), "errors": len(result.errors),
                "skipped": len(result.skipped), "expected_failures": len(result.expectedFailures),
                "unexpected_successes": len(result.unexpectedSuccesses)}

    class Observations(unittest.TextTestResult):
        def startTest(self, test):
            self.before = counts(self)
            active[0] = by_test[id(test)]
            super().startTest(test)

        def stopTest(self, test):
            for key, value in counts(self).items():
                active[0][key] = value - self.before[key]
            active[0] = None
            super().stopTest(test)

    def trace(frame, event, arg):
        if event == "call" and active[0] is not None:
            if frame.f_code is code:
                active[0]["target_calls"] += 1
            if (frame.f_code.co_name.startswith("assert") and
                    isinstance(frame.f_locals.get("self"), unittest.TestCase)):
                active[0]["assertions"] += 1
        return trace

    sys.settrace(trace)
    try:
        result = unittest.TextTestRunner(stream=io.StringIO(), resultclass=Observations).run(suite)
    finally:
        sys.settrace(None)
    # Class/module fixture errors occur outside startTest/stopTest. Attribute the
    # residual to the first citation, keeping aggregate errors and zero calls visible.
    for key, value in counts(result).items():
        if rows:
            rows[0][key] += value - sum(r[key] for r in rows)
    return dict({k: sum(r[k] for r in rows) for k in keys}, per_test=rows)


def json_result(value):
    """Reject Python-only containers rather than silently coercing tuple to list."""
    if type(value) in (str, int, float, bool, type(None)):
        return value
    if type(value) is list:
        return [json_result(v) for v in value]
    if type(value) is dict and all(type(k) is str for k in value):
        return {k: json_result(v) for k, v in value.items()}
    raise TypeError("SUT result must contain only exact JSON types")


def main():
    # The original stdout is only an RPC observation channel to the supervisor.
    # It is a different pipe from the supervisor's report channel to the prover.
    send_stream, receive_stream = sys.stdout, sys.stdin
    def send(value):
        send_stream.write(json.dumps(value, allow_nan=False) + "\n")
        send_stream.flush()
    def receive():
        line = receive_stream.readline(2_000_001)
        if not line or len(line) > 2_000_000:
            raise ValueError("invalid supervisor request")
        return json.loads(line)

    request = receive()
    root = Path(request["root"]).resolve()
    runpy.run_path(request["guard"])
    # -I -S removes cwd, script dir, PYTHONPATH and site hooks; stdlib stays first.
    sys.path.append(str(root))
    sys.meta_path.insert(0, NoOracle())
    try:
        with redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()):
            entry, mode = request["entry"], request["mode"]
            owner, attr, target = resolve(root, entry.get("entrypoint", entry["ref"]))
            if mode == "oracle":
                send({"event": "ready"})
                while True:
                    command = receive()
                    if command["event"] == "done":
                        break
                    try:
                        value = target(*command["args"])
                        send({"event": "value", "value": json_result(value)})
                    except Exception as exc:
                        send({"event": "exception", "type": type(exc).__name__})
            else:
                if mode == "mutant":
                    @wraps(target)
                    def sabotage(*args, **kwargs):
                        send({"event": "mutation_call", "args": args, "kwargs": kwargs})
                        reply = receive()
                        if reply["event"] != "value":
                            raise ValueError("mutation outside verified domain")
                        return reply["value"]
                    setattr(owner, attr, sabotage)
                    target = sabotage
                result = run_tests(root, entry, target)
                send({"event": "tests", "result": result})
    except Exception as exc:
        send({"event": "infrastructure", "reason": type(exc).__name__ + ": " + str(exc)})


if __name__ == "__main__":
    main()
