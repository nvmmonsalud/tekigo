"""Deterministic, offline per-ID evidence collector. See app/README.md for the SUT ABI."""
import argparse
import ast
import copy
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import signal
import subprocess
import sys
import tempfile

from app.contracts import (ContractError, MUNICIPALITY_TYPES, SCHEMA_VERSION, load, summarize,
                           validate_spec, validate_law_params, validate_mapping, validate_verdict)
from oracle.mutants import MUTANTS

ROOT = Path(__file__).resolve().parents[1]
CITATION = re.compile(r"機能ID\s*[:：]\s*(\d{7})(?!\d)")
SPEC_DATES = {"v1.0": "2022-08-31", "v1.1": "2023-03-31", "v2.0": "2024-10-31",
              "v2.0-errata-2026-02": "2026-02-05"}
ROUTE_METHODS = {"route", "get", "post", "put", "patch", "delete", "websocket"}
REGISTRATIONS = {"add_route", "add_url_rule", "register_handler"}


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True,
                                     separators=(",", ":")).encode("utf-8")).hexdigest()


def dumps(doc):
    return json.dumps(validate_verdict(doc), ensure_ascii=False, sort_keys=True, indent=2) + "\n"


def spec_date(spec):
    value = spec.get("as_of") or SPEC_DATES.get(spec["version"])
    if value is None:
        raise ValueError("unknown spec release date; supply Spec.as_of (YYYY-MM-DD)")
    datetime.strptime(value, "%Y-%m-%d")
    return value


def law_basis(params, fid, on):
    result = {}
    for name, entries in params.items():
        if not isinstance(entries, list):
            continue
        if not any(fid in e.get("ids", []) for e in entries):
            continue
        live = [e for e in entries if e["effective_from"] <= on]
        result[name] = ({k: live[-1][k] for k in ("effective_from", "value", "source_url", "quote")}
                        if live else {"excluded": "OutOfDomain"})
    return result


def basis(req, params, on):
    return {"text": req["text"], "class": req["class"], "law_params": law_basis(params, req["id"], on)}


def stale_reasons(old, new):
    return [name + " changed" for name in ("text", "class", "law_params") if old.get(name) != new.get(name)]


def invalidate(previous, spec, params):
    """Mark existing evidence STALE without executing it. A later prove refreshes affected IDs."""
    validate_verdict(previous)
    validate_spec(spec)
    validate_law_params(params)
    result = copy.deepcopy(previous)
    reqs = {r["id"]: r for r in spec["requirements"]}
    for item in result["items"]:
        req = reqs.get(item["id"])
        reasons = (["removed from target spec"] if req is None else
                   stale_reasons(item["evidence"].get("basis", {}), basis(req, params, spec_date(spec))))
        if reasons:
            item.update(state="STALE", stale_reason="; ".join(reasons))
        if req:
            item["class"] = req["class"][previous["municipality_type"]]
    result["spec_version"] = spec["version"]
    result["summary"] = summarize(result["items"])
    return validate_verdict(result)


def reference_parts(ref):
    if not isinstance(ref, str) or ref.count(":") != 1:
        raise ValueError("expected relative/file.py:symbol")
    file, symbol = ref.split(":")
    p = Path(file)
    if p.is_absolute() or ".." in p.parts or p.suffix != ".py" or not symbol:
        raise ValueError("expected relative/file.py:symbol")
    if not all(part.isidentifier() for part in p.with_suffix("").parts + tuple(symbol.split("."))):
        raise ValueError("reference components must be Python identifiers")
    return file, symbol


def scan(sut):
    """AST-bound citations and a static handler inventory; no SUT imports."""
    sut = Path(sut).resolve()
    functions, handlers, files, errors = {}, set(), {}, []
    for path in sorted(sut.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        relative = path.relative_to(sut).as_posix()
        if sut not in path.resolve().parents:
            errors.append(relative + ": symlink outside SUT")
            continue
        try:
            source = path.read_text(encoding="utf-8")
            files[relative] = source
            tree = ast.parse(source, filename=relative)
        except (OSError, UnicodeError, SyntaxError):
            errors.append(relative + ": cannot parse Python")
            continue
        lines = source.splitlines()

        def walk(nodes, prefix=""):
            for node in nodes:
                if isinstance(node, ast.ClassDef):
                    walk(node.body, prefix + node.name + ".")
                elif isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    ref = relative + ":" + prefix + node.name
                    start = min([node.lineno] + [d.lineno for d in node.decorator_list]) - 1
                    while start > 0 and lines[start - 1].lstrip().startswith("#"):
                        start -= 1
                    # Only a concrete function can own a citation, never a free-floating comment.
                    text = "\n".join(lines[start:node.end_lineno])
                    functions[ref] = {"ids": set(CITATION.findall(text)), "node": node}
                    is_handler = (node.name.startswith(("handle_", "handler_", "do_"))
                                  or node.name.endswith("_handler"))
                    for decorator in node.decorator_list:
                        call = decorator.func if isinstance(decorator, ast.Call) else decorator
                        if isinstance(call, ast.Attribute) and call.attr in ROUTE_METHODS:
                            is_handler = True
                    if is_handler:
                        handlers.add(ref)
        walk(tree.body)
        for node in ast.walk(tree):
            # Common registration calls, including views whose names do not say "handler".
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute) and node.func.attr in REGISTRATIONS:
                targets = [k.value for k in node.keywords if k.arg in ("view_func", "handler", "endpoint")]
                targets += node.args[1:2] if node.func.attr == "add_route" else []
                names = [v.id for v in targets if isinstance(v, ast.Name)]
                if names:
                    handlers.update(relative + ":" + n for n in names)
                else:
                    handlers.add(relative + ":<dynamic registration line " + str(node.lineno) + ">")
            if isinstance(node, (ast.Assign, ast.AnnAssign)):
                names = node.targets if isinstance(node, ast.Assign) else [node.target]
                if any(isinstance(n, ast.Name) and n.id in ("ROUTES", "HANDLERS") for n in names):
                    value = node.value
                    values = value.values if isinstance(value, ast.Dict) else []
                    targets = [v.id for v in values if isinstance(v, ast.Name)]
                    handlers.update(relative + ":" + n for n in targets)
                    if not values or len(targets) != len(values):
                        handlers.add(relative + ":<dynamic handler registry>")
    return functions, handlers, files, errors


def citation_refs(fid, entry, functions):
    ref = entry.get("entrypoint", entry["ref"])
    refs = [ref] + entry["tests"]
    for value in refs:
        reference_parts(value)
        if value not in functions or fid not in functions[value]["ids"]:
            raise ValueError("missing function-scoped citation: " + value)
    if not entry["tests"]:
        raise ValueError("no cited tests")
    for value in entry["tests"]:
        node = functions[value]["node"]
        if not node.name.startswith("test_") or len(value.split(":")[1].split(".")) != 2:
            raise ValueError("expected unittest TestCase.test_method citation")
    return sorted(set(refs))


def worker(sut, mapping_file, params_file, fid, mode, mutant="-", timeout=10, count=24):
    with tempfile.TemporaryDirectory(prefix="tekigo-worker-") as temporary:
        # An explicit environment keeps developer credentials, USER site packages and startup hooks out.
        env = {"HOME": temporary, "TMPDIR": temporary, "PATH": os.defpath, "PYTHONHASHSEED": "0",
               "PYTHONNOUSERSITE": "1", "PYTHONDONTWRITEBYTECODE": "1", "LC_ALL": "C",
               "PYTHONPATH": os.pathsep.join((str(ROOT / "app/guard"), str(ROOT)))}
        args = [sys.executable, "-B", str(ROOT / "app/_prover_worker.py"), str(sut), fid,
                str(mapping_file), str(params_file), mode, mutant, str(count)]
        # Bound output on disk instead of retaining unbounded SUT output in memory.
        with tempfile.TemporaryFile() as stdout, tempfile.TemporaryFile() as stderr:
            process = subprocess.Popen(args, cwd=temporary, env=env, stdout=stdout, stderr=stderr,
                                       start_new_session=True)
            try:
                process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                os.killpg(process.pid, signal.SIGKILL)
                process.wait()
                return {"infrastructure_error": "timeout"}
            finally:
                # A test must not leave a child running after its runner exits.
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
            if process.returncode:
                return {"infrastructure_error": "runner exit " + str(process.returncode)}
            stdout.seek(0)
            try:
                doc = validate_verdict(json.loads(stdout.read(2_000_000).decode("utf-8")))
                if len(doc["items"]) != 1 or doc["items"][0]["id"] != fid:
                    raise ValueError("wrong worker ID")
                return doc["items"][0]["evidence"]["worker_report"]
            except (ValueError, KeyError, UnicodeError, ContractError):
                return {"infrastructure_error": "invalid worker report"}


# The engine fingerprint covers ONLY what the prover executes (itself, its worker and guard, the contracts, the
# oracle). Hashing every app/ module made unrelated code (the result card, the factory driver) invalidate every
# verdict's evidence and the golden. Board fix at integration, 2026-11-30.
ENGINE_APP_FILES = ("app/__init__.py", "app/contracts.py", "app/prover.py", "app/_prover_worker.py",
                    "app/guard/sitecustomize.py")


def engine_files():
    files = [ROOT / f for f in ENGINE_APP_FILES]
    files += [p for p in sorted((ROOT / "oracle").rglob("*.py")) if "tests" not in p.parts]
    return sorted(files)


def new_item(fid, classification):
    return {"id": fid, "state": "MISSING", "class": classification, "gloss_en": None, "stale_reason": None,
            "evidence": {"citations": [], "tests": [], "mutants_killed": 0, "mutants_total": 0, "oracle_cases": 0}}


def prove(spec, params, sut, municipality="general", previous=None, timeout=10, count=24, generated_at=None):
    validate_spec(spec)
    validate_law_params(params)
    if municipality not in MUNICIPALITY_TYPES:
        raise ValueError("unknown municipality type")
    if timeout <= 0 or count < 1:
        raise ValueError("timeout and household count must be positive")
    sut = Path(sut).resolve()
    mapping = validate_mapping(load(sut / "mapping.json"))
    functions, handlers, files, errors = scan(sut)
    implementation_hash = digest({"files": files, "mapping": mapping})
    engine_hash = digest({p.relative_to(ROOT).as_posix(): p.read_text(encoding="utf-8") for p in engine_files()})
    on = spec_date(spec)
    reqs = {r["id"]: r for r in spec["requirements"]}
    old = {}
    if previous is not None:
        validate_verdict(previous)
        if previous["municipality_type"] != municipality or previous["method"] != "live":
            raise ValueError("previous evidence must be live and for the same municipality")
        old = {i["id"]: i for i in previous["items"]}
    items = []
    # Snapshot contract inputs for every subprocess; SUT edits cannot change the request mid-run.
    with tempfile.TemporaryDirectory(prefix="tekigo-inputs-") as directory:
        mapping_file, params_file = Path(directory) / "mapping.json", Path(directory) / "law.json"
        mapping_file.write_text(json.dumps(validate_mapping(mapping)), encoding="utf-8")
        params_file.write_text(json.dumps(validate_law_params(params)), encoding="utf-8")
        for fid in sorted(set(reqs) | (set(mapping) - {"schema_version"})):
            req, entry = reqs.get(fid), mapping.get(fid)
            classification = req["class"][municipality] if req else "forbidden"
            # No assertion is made about an absent forbidden or inapplicable requirement.
            if entry is None and classification in ("forbidden", "na"):
                continue
            item = new_item(fid, classification)
            ev = item["evidence"]
            current_basis = basis(req, params, on) if req else {}
            inputs_hash = digest({"basis": current_basis, "implementation": implementation_hash,
                                  "engine": engine_hash, "municipality": municipality, "households": count,
                                  "law_inputs": params if current_basis.get("law_params") else None})
            prior = old.get(fid)
            if (prior and prior["evidence"].get("inputs_hash") == inputs_hash
                    and prior["state"] not in ("STALE", "UNVERIFIED") and not errors):
                items.append(copy.deepcopy(prior))
                continue
            ev.update(basis=current_basis, inputs_hash=inputs_hash, implementation_hash=implementation_hash,
                      evidence_spec_version=spec["version"])
            if classification not in ("required", "optional", "forbidden", "na"):
                ev["reason"] = "unresolved municipality classification; needs spec adjudication"
            elif entry is not None and classification in ("forbidden", "na"):
                item["state"] = "FORBIDDEN_PRESENT"
                ev["reason"] = "mapped ID is not permitted for municipality"
            elif classification == "optional" and (entry is None or entry["kind"] == "not_adopted"):
                item["state"] = "OPTIONAL_ABSENT"
            elif entry is None or entry["kind"] == "not_adopted":
                ev["reason"] = "required implementation absent"
            elif errors:
                item["state"] = "UNVERIFIED"
                ev["reason"] = "; ".join(errors)
            else:
                try:
                    ev["citations"] = citation_refs(fid, entry, functions)
                except ValueError as exc:
                    ev["reason"] = str(exc)
                else:
                    reports = []

                    def run(mode, mutant="-"):
                        report = worker(sut, mapping_file, params_file, fid, mode, mutant, timeout, count)
                        reports.append(report)
                        return report

                    baseline = run("tests")
                    ev["test_result"] = baseline
                    if "infrastructure_error" in baseline:
                        item["state"] = "UNVERIFIED"
                    elif (baseline["tests_run"] < 1 or baseline["failures"] or baseline["errors"]
                          or baseline["skipped"] or baseline["expected_failures"]
                          or baseline["unexpected_successes"] or baseline["target_calls"] < 1):
                        ev["reason"] = "cited tests failed, skipped, or never called the cited function"
                    else:
                        ev["tests"] = list(entry["tests"])
                        if not current_basis.get("law_params"):
                            item["state"] = "OPTIONAL_DECLARED" if classification == "optional" else "LOCATED"
                        elif not entry.get("oracle_method"):
                            ev["reason"] = "law-linked mapping needs oracle_method"
                        else:
                            comparison = run("oracle")
                            ev.update(comparison)
                            mutations = {}
                            if comparison.get("oracle_cases", 0) and not comparison.get("oracle_mismatches", 1):
                                for name, (_, ids) in sorted(MUTANTS.items()):
                                    if fid in ids:
                                        mutations[name] = run("mutant", name)
                                applicable = [r for r in mutations.values() if r.get("mutation") != "not_applicable"]
                                ev["mutants_total"] = len(applicable)
                                ev["mutants_killed"] = sum(r.get("mutation") == "killed" for r in applicable)
                                if applicable and ev["mutants_killed"] == len(applicable):
                                    item["state"] = "OPTIONAL_DECLARED" if classification == "optional" else "PROVEN"
                                else:
                                    ev["reason"] = "mutants survived or no applicable mutant was exercised"
                            else:
                                ev["reason"] = "oracle mismatch or no in-domain oracle cases"
                            ev["mutations"] = mutations
                            if any("infrastructure_error" in r for r in reports):
                                item["state"] = "UNVERIFIED"
            ev["evidence_hash"] = digest(ev)
            items.append(item)

    # A registry entry must map to an allowed ID's concrete implementation.
    permitted = {entry.get("entrypoint", entry["ref"]) for fid, entry in mapping.items()
                 if fid != "schema_version" and entry["kind"] != "not_adopted" and fid in reqs
                 and reqs[fid]["class"][municipality] in ("required", "optional")}
    already_forbidden = {entry.get("entrypoint", entry["ref"]) for fid, entry in mapping.items()
                         if fid != "schema_version" and (fid not in reqs or
                         reqs[fid]["class"][municipality] in ("forbidden", "na"))}
    violations = sorted(handlers - permitted - already_forbidden)
    used = {i["id"] for i in items} | set(reqs) | set(mapping)
    candidate = 9999999
    for ref in violations:
        while str(candidate) in used:
            candidate -= 1
        fid = str(candidate)
        used.add(fid)
        candidate -= 1
        item = new_item(fid, "forbidden")
        item["state"] = "FORBIDDEN_PRESENT"
        item["evidence"].update(whitelist_ref=ref, reason="handler has no allowed mapped ID",
                               synthetic_id=True)
        item["evidence"]["evidence_hash"] = digest(item["evidence"])
        items.append(item)
    # Detect writes to the implementation during execution; never attest a moving target.
    _, _, final_files, final_errors = scan(sut)
    if final_files != files or final_errors != errors or validate_mapping(load(sut / "mapping.json")) != mapping:
        for item in items:
            if item["state"] != "FORBIDDEN_PRESENT":
                item.update(state="UNVERIFIED", stale_reason=None)
                item["evidence"]["reason"] = "SUT changed during proof"
                item["evidence"].pop("evidence_hash", None)
                item["evidence"]["evidence_hash"] = digest(item["evidence"])
    items.sort(key=lambda i: i["id"])
    generated_at = generated_at or datetime.fromtimestamp(int(os.environ.get("SOURCE_DATE_EPOCH", "0")),
                                                         timezone.utc).isoformat()
    doc = {"schema_version": SCHEMA_VERSION, "spec_version": spec["version"], "municipality_type": municipality,
           "method": "live", "generated_at": generated_at, "items": items, "summary": summarize(items)}
    return validate_verdict(doc)


def spec_path(value):
    return Path(value) if Path(value).is_file() else ROOT / "data/spec" / (value + ".json")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--spec", required=True)
    parser.add_argument("--sut", required=True)
    parser.add_argument("--law-params", default=str(ROOT / "params/jidouteate_law.json"))
    parser.add_argument("--municipality", choices=MUNICIPALITY_TYPES, default="general")
    parser.add_argument("--since", help="previous spec; unaffected evidence is carried forward")
    parser.add_argument("--previous", help="saved live Verdict to reuse (must match --since when given)")
    parser.add_argument("--out", help="atomic output file; default stdout")
    parser.add_argument("--timeout", type=float, default=10)
    parser.add_argument("--households", type=int, default=24)
    parser.add_argument("--generated-at", help="explicit ISO timestamp; default SOURCE_DATE_EPOCH or Unix epoch")
    parser.add_argument("--mark-stale", action="store_true", help="invalidate --previous without running tests")
    args = parser.parse_args(argv)
    try:
        spec = validate_spec(load(spec_path(args.spec)))
        params = validate_law_params(load(args.law_params))
        previous = validate_verdict(load(args.previous)) if args.previous else None
        if args.since:
            since_spec = validate_spec(load(spec_path(args.since)))
            if previous and previous["spec_version"] != since_spec["version"]:
                raise ValueError("--previous spec_version does not match --since")
            if previous is None:
                previous = prove(since_spec, params, args.sut, args.municipality,
                                 timeout=args.timeout, count=args.households, generated_at=args.generated_at)
        if args.mark_stale:
            if previous is None:
                raise ValueError("--mark-stale needs --previous or --since")
            result = invalidate(previous, spec, params)
        else:
            result = prove(spec, params, args.sut, args.municipality, previous,
                           args.timeout, args.households, args.generated_at)
        content = dumps(result)
        if args.out:
            destination = Path(args.out).resolve()
            destination.parent.mkdir(parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=destination.parent,
                                             delete=False) as output:
                output.write(content)
            os.replace(output.name, destination)
        else:
            print(content, end="")
        return 0 if result["summary"]["conformant"] else 1
    except (ContractError, OSError, ValueError) as exc:
        print("prove: " + str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
