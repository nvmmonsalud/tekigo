"""Measure the product test suite or explain one saved workflow activity verdict."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import tempfile

import record_workflow as analyzer
from workflow_import import DEFAULT_STORE, RUN_ID, read_report

LABEL = {
    "covered": "対応確認 / Covered",
    "partial": "一部対応 / Partial",
    "untested": "実行未確認 / Unverified",
    "gap": "実装未対応付け / No code mapped",
}


def measure(output):
    revision = analyzer.git("rev-parse", "HEAD")
    script = analyzer.build_example(revision=revision)
    report = json.loads(script.removeprefix("const workflowCoverage = ").removesuffix(";\n"))
    report["baseline"] = {
        "id": "bundled", "pdf": report["source"], "pdfSHA256": report["sha256"],
        "catalogSHA256": hashlib.sha256((analyzer.DATA / "catalog.json").read_bytes()).hexdigest(),
        "checklistSHA256": hashlib.sha256((analyzer.ROOT / "data/spec/v2.0.json").read_bytes()).hexdigest(),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=output.parent, delete=False) as out:
        temporary = Path(out.name)
        try:
            json.dump(report, out, ensure_ascii=False)
            out.write("\n")
            out.close()
            temporary.replace(output)
        finally:
            temporary.unlink(missing_ok=True)
    counts = Counter(s["status"] for s in analyzer.checks.steps(report).values())
    return (f"Commit `{revision}` · {report['testCount']} tests ({report['skipped']} skipped)\n\n"
            + " · ".join(f"{label}: {counts[key]}" for key, label in LABEL.items()))


def explain(report, activity):
    steps = analyzer.checks.steps(report)
    if activity not in steps:
        raise ValueError(f"Unknown activity ID: {activity}")
    step = steps[activity]
    info = report.get("importInfo", {})
    lines = [f"{activity} · {step['ja']} / {step['en']} · {LABEL[step['status']]}",
             f"Report: {info.get('id', report.get('revision', 'unknown'))} · "
             f"{report['testCount']} tests ({report.get('skipped', 0)} skipped)"]
    if not report["testCount"]:
        lines.append("テスト未計測 / No test execution was measured in this report.")
    if step.get("outcome"):
        lines.append("必要な結果 / Required outcome: " + step["outcome"])
    if not step.get("refs"):
        lines.append("対応関数なし / No function is mapped to this activity.")
    for ref in step.get("refs", []):
        function = report["functions"].get(ref)
        if function is None:
            lines.append(f"- {ref}: 参照先未検出 / Function missing from source index.")
            continue
        lines.append(f"- {ref} ({function['path']}:{function['line']})")
        witnesses = step.get("evidence", {}).get(ref, [])
        if witnesses:
            for i in witnesses:
                lines.append(f"  確認テスト / Witness: {report['tests'][i]}")
        elif report["testCount"] and function.get("tests"):
            lines.append("  呼出あり・必要な戻り値は未観測 / Called, but the required return was not observed.")
        elif report["testCount"]:
            lines.append("  呼出未観測 / No test call was observed.")
    agent = report.get("agentTesting")
    if agent:
        cases = [c for c in agent["cases"] if c["activity"] == activity]
        if not cases:
            lines.append("AI 未検証 / No AI scenario executed for this activity.")
        for case in cases:
            origin = "回帰 / Regression" if case.get("origin") == "saved" else "AI"
            lines.append(f"{origin} {'PASS' if case['passed'] else 'FAIL'} · {case['scenario']}")
            for call in case["calls"]:
                lines.append(f"  {call['operation']}({call['arguments_json']})")
            lines.append(f"  {case['pointer'] or '/'} expected {case['expected_json']}")
            if "actual" in case:
                lines.append("  actual " + json.dumps(case["actual"], ensure_ascii=False))
            if case.get("error"):
                lines.append("  " + case["error"])
    if step.get("limit"):
        lines.append("確認範囲 / Evidence limit: " + step["limit"])
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    record = commands.add_parser("measure", help="run the bundled product suite and write a JSON report")
    record.add_argument("--output", type=Path, required=True)
    query = commands.add_parser("explain", help="look up an activity in an existing report")
    query.add_argument("activity", help="workflow activity ID, e.g. 2.1")
    source = query.add_mutually_exclusive_group()
    source.add_argument("--report", type=Path, help="PR JSON artifact or dashboard coverage.js")
    source.add_argument("--import-id", help="saved source import ID in the local workspace")
    query.add_argument("--workspace", type=Path, default=DEFAULT_STORE)
    args = parser.parse_args()
    try:
        if args.command == "measure":
            print(measure(args.output))
        else:
            path = args.report or analyzer.DATA / "coverage.js"
            if args.import_id is not None:
                if not RUN_ID.fullmatch(args.import_id):
                    raise ValueError("Invalid import ID.")
                path = args.workspace / args.import_id / "docs/workflow/coverage.js"
            print(explain(read_report(path), args.activity))
    except (OSError, ValueError, KeyError, IndexError, TypeError) as exc:
        parser.exit(2, f"{parser.prog}: {exc}\n")


if __name__ == "__main__":
    main()
