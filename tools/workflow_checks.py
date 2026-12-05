"""Case-scoped checks against the fixed workflow and source-specific evidence."""
from collections import Counter
from contextlib import nullcontext
import json
import sys
from unittest.mock import patch


# Each activity requires an observable business result. Grouping by result keeps
# the same contract available to the bundled adapter and external projects.
PROOFS = {
    "receipt": "2.1 4.2 5.3 7.2 8.5 12.3",
    "import": "2.2 4.3 5.4 7.3 8.4",
    "decision": "2.3 2.7 4.4 4.6 5.5 7.4 7.5 7.6 8.8 9.1 11.2 11.6",
    "record": "2.4 2.5 2.12 2.10 4.5 4.7 4.8 5.6 5.10 6.1 6.2 7.7 10.1 10.2 11.3 11.7 12.4 13.1",
    "artifact": "2.6 2.8 2.14 2.16 2.11 4.10 4.9 5.7 5.9 5.11 6.4 6.3 8.2 8.6 9.2 9.4 10.3 10.4 11.4 11.8 12.1 12.5 13.2 14.1 14.2",
    "ack": "2.9 2.15 2.13 4.12 4.11 5.8 5.12 6.6 6.7 6.5 8.3 8.7 9.3 9.5 10.5 10.6 11.5 11.9 12.2 12.6 13.3 14.3",
    "selection": "4.1 5.1 5.2 7.1 8.1 11.1",
}
PROOF = {step: kind for kind, steps in PROOFS.items() for step in steps.split()}


def steps(catalog):
    return {s["id"]: s for f in catalog["flows"] for b in f["branches"] for s in b["steps"]}


def read_profile(folder, catalog):
    path = folder / "workflow-profile.json"
    profile = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    if not isinstance(profile, dict) or profile.keys() - {"project", "mappings", "cases"}:
        raise ValueError("Invalid workflow-profile.json fields.")
    if "project" in profile and not valid_name(profile["project"]):
        raise ValueError("A workflow project needs a stable name.")
    index = steps(catalog)
    if any(s.get("proof", PROOF.get(key)) not in PROOFS for key, s in index.items()):
        raise ValueError("Each reference activity needs a completion rule.")
    mappings = profile.get("mappings", {})
    if not isinstance(mappings, dict):
        raise ValueError("Expected an activity-to-functions mapping.")
    for key, refs in mappings.items():
        if key not in index or not isinstance(refs, list) or not all(valid_name(r) for r in refs):
            raise ValueError("Invalid source mapping for " + key)
        index[key]["refs"] = list(dict.fromkeys(refs))
    return profile


def valid_name(value):
    return isinstance(value, str) and 0 < len(value.strip()) <= 160


def evaluate(case, index, origin):
    if not isinstance(case, dict) or not valid_name(case.get("id")):
        raise ValueError("Each case needs an ID.")
    def activity_list(key):
        values = case.get(key, [])
        if not isinstance(values, list) or not all(isinstance(v, str) and v in index for v in values):
            raise ValueError("Unknown activity in " + key)
        if len(set(values)) != len(values):
            raise ValueError("Duplicate activity in " + key)
        return values
    required, forbidden, monitored = (activity_list(k) for k in ("required", "forbidden", "monitored"))
    optional = activity_list("optional")
    if not required or set(required) & set(forbidden) or set(optional) & (set(required) | set(forbidden)):
        raise ValueError("Each case needs distinct required and forbidden activities.")
    events = case.get("events", [])
    if not isinstance(events, list):
        raise ValueError("Expected an ordered list of evidence events.")
    positions = {}
    for i, event in enumerate(events):
        if not isinstance(event, dict) or not isinstance(event.get("step"), str) or event["step"] not in index or event.get("proof") != index[event["step"]].get("proof", PROOF.get(event["step"])):
            raise ValueError("The event must name a reference activity and its required proof type.")
        positions.setdefault(event["step"], i)
    checks = {}
    for key in required:
        checks[key] = "pass" if key in positions else "missing" if key in monitored else "unknown"
    for key in forbidden:
        checks[key] = "unexpected" if key in positions else "excluded" if key in monitored else "unknown"
    for key in optional:
        if key in positions:
            checks[key] = "pass"
    active = required + optional
    order = [[prev, key] for key in active if key in positions for prev in index[key]["previous"]
             if prev in active and prev in positions and positions[prev] > positions[key]]
    return {"id": case["id"], "origin": origin, "checks": checks, "order": order,
            "required": required, "forbidden": forbidden, "observed": [e["step"] for e in events]}


def intake_cases(kit, package):
    directory = kit / "tests/applications"
    if package.name != "jidou_kit" or not all((directory / (key + ".json")).is_file() for key in ("I01", "I03")):
        return []
    if not all((package / file).is_file() for file in ("app.py", "intake.py", "core.py")):
        return []
    from jidou_kit import app, intake, core
    ledger = getattr(intake, "IntakeLedger", None)
    hooks = [(core, "parse_envelope"), (intake, "import_online_application"),
             (intake, "check_application"), (ledger, "register_claim"), (ledger, "register_hold"),
             (intake, "render_hold_notice"), (intake, "render_hold_info")]
    if (not all(hasattr(getattr(owner, name, None), "__code__") for owner, name in hooks)
            or not hasattr(intake, "issue_hold_notice") or not hasattr(intake, "HOLD_NOTICE_TITLE")
            or not hasattr(app, "Madoguchi")):
        return []
    cases = []
    for name, fixture, fault in (("I01", "I01", False), ("I03", "I03", False), ("I03-skip-hold", "I03", True)):
        request = json.loads((directory / (fixture + ".json")).read_text())["request"]
        receipt = request["shinsei"]["受付番号"]
        win = app.Madoguchi()
        events = []
        imported = False

        def emit(key):
            events.append({"step": key, "proof": PROOF[key]})
        # Capture the point the imported envelope and business results become available.
        def watch(frame, event, result):
            nonlocal imported
            if event != "return" or result is None:
                return
            code = frame.f_code
            if code is core.parse_envelope.__code__ and result[0]["受付番号"] == receipt:
                emit("2.2")
            elif code is intake.import_online_application.__code__ and result[0] == receipt:
                imported = True
            elif code is intake.IntakeLedger.register_claim.__code__ and receipt in win.intake.claims:
                emit("2.4")
            elif code is intake.check_application.__code__ and result.get("status") == ("accept" if fixture == "I01" else "hold"):
                emit("2.3")
            elif code is intake.IntakeLedger.register_hold.__code__ and (win.intake.claims[receipt].get("hold") or {}).get("不備書類種別"):
                emit("2.5")
            elif code is intake.render_hold_notice.__code__ and result.startswith(intake.HOLD_NOTICE_TITLE) and receipt in result:
                emit("2.6")
            elif code is intake.render_hold_info.__code__ and isinstance(result, str) and receipt in result:
                emit("2.8")
        previous = sys.getprofile()
        with patch.object(intake, "issue_hold_notice", return_value="injected-skip") if fault else nullcontext():
            sys.setprofile(watch)
            try:
                reply = win.dispatch({"op": "intake", "args": {"envelope": request}})
            finally:
                sys.setprofile(previous)
        record = win.intake.claims.get(receipt, {})
        if not imported:
            events = [e for e in events if e["step"] != "2.2"]
        if not record.get("claim"):
            events = [e for e in events if e["step"] != "2.4"]
        if not record.get("hold"):
            events = [e for e in events if e["step"] != "2.5"]
        notices = reply.get("result", {}).get("notices", [])
        if not any(isinstance(n, str) and n.startswith(intake.HOLD_NOTICE_TITLE) and receipt in n for n in notices):
            events = [e for e in events if e["step"] != "2.6"]
        if not any(isinstance(n, str) and n.startswith("関係書類返戻・保留情報") and receipt in n for n in notices):
            events = [e for e in events if e["step"] != "2.8"]
        complete = fixture == "I01"
        cases.append(({"id": name, "required": ["2.2", "2.3", "2.4"] + ([] if complete else ["2.5", "2.6", "2.9"]),
                       "optional": [] if complete else ["2.8"],
                       "forbidden": ["2.5", "2.6"] if complete else [], "monitored": ["2.2", "2.3", "2.4", "2.5", "2.6"],
                       "events": events}, "fault" if fault else "measured",
                      {"reviewHandoff": record.get("status") == "審査中", "expectedHandoff": complete,
                       "dispatchOK": reply.get("ok") is True}))
    return cases


def verification(catalog, profile, measured):
    index = steps(catalog)
    supplied = profile.get("cases", [])
    if not isinstance(supplied, list):
        raise ValueError("Expected a list of case evidence.")
    cases = [evaluate(c, index, "supplied") for c in supplied]
    for case, origin, outcome in measured:
        checked = evaluate(case, index, origin)
        cases.append(dict(checked, **outcome))
    if any(n > 1 for n in Counter(c["id"] for c in cases).values()):
        raise ValueError("Case IDs must be unique within an import.")
    proofs = {key: step.get("proof", PROOF.get(key)) for key, step in index.items()}
    return {"proofs": PROOF if proofs == PROOF else proofs, "cases": cases}


def compare(before, after):
    previous, current = steps(before), steps(after)
    changes = []
    same_suite = (before["testCount"], before["tests"], before.get("skipped", 0)) == (after["testCount"], after["tests"], after.get("skipped", 0))
    for key, step in current.items():
        old = previous[key]
        if set(old.get("refs", [])) != set(step.get("refs", [])) or old["status"] != step["status"]:
            changes.append({"step": key, "before": old["status"], "after": step["status"],
                            "oldRefs": old.get("refs", []), "newRefs": step.get("refs", [])})
    old_cases = {c["id"]: c for c in before.get("verification", {}).get("cases", [])}
    new_cases = {c["id"]: c for c in after["verification"]["cases"]}
    return {"id": before["importInfo"]["id"], "sameSuite": same_suite, "steps": changes,
            "cases": [{"id": k, "before": old_cases.get(k), "after": new_cases.get(k)}
                      for k in sorted(old_cases.keys() | new_cases.keys()) if old_cases.get(k) != new_cases.get(k)]}
