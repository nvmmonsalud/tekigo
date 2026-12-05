"""Agent assertions and coverage must be grounded in the selected source snapshot."""
from pathlib import Path
import json
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import workflow_agent as agent
import workflow_import as imports


def scenario(activity, amount, expected):
    return {"activity": activity, "scenario": "Check an amount", "calls": [
        {"operation": "claims.assess", "arguments_json": json.dumps({"amount": amount})}],
        "pointer": "/accepted", "expected_json": json.dumps(expected)}


class AgentImport(unittest.TestCase):
    def test_targeted_assertions_drive_only_their_own_activity(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "sut"
            source.mkdir()
            (source / "claims.py").write_text("def assess(amount):\n    return {'accepted': amount > 0}\n")
            tests = source / "tests"
            tests.mkdir()
            (tests / "test_old.py").write_text("raise AssertionError('existing tests must not be run')\n")
            (source / "workflow-profile.json").write_text(json.dumps({"mappings": {
                "2.2": ["claims.assess"], "2.3": ["claims.assess"], "2.4": ["claims.assess"]}}))
            cases = [scenario("2.2", 10, True), scenario("2.2", 0, True), scenario("2.3", -1, False)]
            def planned(binary, folder, package, catalog, adapter, mapping):
                return agent.validate({"cases": cases}, catalog, adapter, mapping)
            real_run = subprocess.run
            def local_runner(command, **kwargs):
                self.assertIn('sandbox_mode="read-only"', command)
                return real_run(command[command.index("--") + 1:], **kwargs)
            with patch.object(agent, "design", side_effect=planned) as designer, patch.object(agent.shutil, "which", return_value="codex"), patch.object(agent.subprocess, "run", side_effect=local_runner):
                meta = imports.import_source(root / "store", source)
                designer.assert_called_once()
            report = imports.read_report(root / "store" / meta["id"] / "docs/workflow/coverage.js")
            steps = agent.analyzer.checks.steps(report)
            self.assertEqual((meta["state"], report["testCount"]), ("agent-tested", 3))
            self.assertEqual([steps[i]["status"] for i in ("2.2", "2.3", "2.4")], ["partial", "covered", "untested"])
            failed = report["agentTesting"]["cases"][1]
            self.assertFalse(failed["passed"])
            self.assertIs(failed["actual"], False)
            self.assertIn("claims.assess", failed["entered"])

    def test_unsupported_and_agent_failure_do_not_claim_execution(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            source = root / "source"
            source.mkdir()
            (source / "index.js").write_text("export const ready = true;\n")
            meta = imports.import_source(root / "store", source)
            self.assertEqual(meta["state"], "agent-unsupported")
            (source / "claims.py").write_text("def assess():\n    return 1\n")
            with patch.object(agent.shutil, "which", return_value=None), self.assertRaisesRegex(ValueError, "Codex CLI"):
                imports.import_source(root / "store", source)
            self.assertEqual(len(imports.history(root / "store")), 1)
