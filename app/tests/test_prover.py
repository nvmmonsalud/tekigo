"""Offline end-to-end prover tests. All temporary legal IDs use committed TK-2 inputs."""
import copy
import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from app import prover as P
from app.contracts import load, validate_mapping, validate_spec, validate_verdict

ROOT = Path(__file__).resolve().parents[2]
PARAMS = load(ROOT / "params/jidouteate_law.json")
REAL_SPEC = load(ROOT / "data/spec/v2.0.json")
FID = "0270901"


def spec(classes=None, version="v2.0"):
    doc = copy.deepcopy(REAL_SPEC)
    doc["version"] = version
    doc["requirements"] = []
    for fid, classification in (classes or {FID: "required"}).items():
        row = copy.deepcopy(REAL_SPEC["requirements"][0])
        row.update(id=fid, text="Synthetic test capability", name="test fixture")
        row["class"] = {m: classification for m in P.MUNICIPALITY_TYPES}
        doc["requirements"].append(row)
    doc["count"] = len(doc["requirements"])
    return validate_spec(doc)


class ProverTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix="tekigo-test-")
        self.addCleanup(self.temp.cleanup)
        self.sut = Path(self.temp.name)
        self.mapping = {FID: {"kind": "code", "ref": "sut.py:feature",
                              "tests": ["test_sut.py:Tests.test_feature"]}}
        self.write()

    def write(self, code=None, test=None):
        if code is None:
            code = "# 機能ID: " + FID + "\ndef feature():\n    return 7\n"
        if test is None:
            test = ("import unittest\nimport sut\nclass Tests(unittest.TestCase):\n"
                    "    # 機能ID: " + FID + "\n    def test_feature(self):\n"
                    "        self.assertEqual(sut.feature(), 7)\n")
        (self.sut / "sut.py").write_text(code, encoding="utf-8")
        (self.sut / "test_sut.py").write_text(test, encoding="utf-8")
        (self.sut / "mapping.json").write_text(json.dumps(validate_mapping(self.mapping)), encoding="utf-8")

    def run_proof(self, document=None, **kwargs):
        kwargs.setdefault("seed", 20241001)
        return P.prove(document or spec(), PARAMS, self.sut, count=2, **kwargs)

    def item(self, document=None, **kwargs):
        return next(i for i in self.run_proof(document, **kwargs)["items"] if i["id"] == FID)

    def test_code_with_assertion_is_proven(self):
        item = self.item()
        self.assertEqual(item["state"], "PROVEN")
        self.assertEqual(item["evidence"]["test_result"]["target_calls"], 1)

    def test_missing_required(self):
        self.mapping = {}
        self.write()
        self.assertEqual(self.item()["state"], "MISSING")

    def test_absent_optional(self):
        self.mapping = {}
        self.write()
        self.assertEqual(self.item(spec({FID: "optional"}))["state"], "OPTIONAL_ABSENT")

    def test_declared_optional(self):
        self.assertEqual(self.item(spec({FID: "optional"}))["state"], "OPTIONAL_DECLARED")

    def test_not_adopted_optional(self):
        self.mapping[FID] = {"kind": "not_adopted", "ref": "Not adopted", "tests": []}
        self.write()
        self.assertEqual(self.item(spec({FID: "optional"}))["state"], "OPTIONAL_ABSENT")

    def test_required_cannot_be_not_adopted(self):
        self.mapping[FID] = {"kind": "not_adopted", "ref": "Not adopted", "tests": []}
        self.write()
        self.assertEqual(self.item()["state"], "MISSING")

    def test_forbidden_mapped(self):
        self.assertEqual(self.item(spec({FID: "forbidden"}))["state"], "FORBIDDEN_PRESENT")

    def test_ambiguous_class_fails_without_claiming_infrastructure_failure(self):
        item = self.item(spec({FID: "mixed:required+optional"}))
        self.assertEqual(item["state"], "MISSING")
        self.assertEqual(item["class"], "mixed:required+optional")

    def test_forbidden_absent_has_no_row(self):
        self.mapping = {}
        self.write()
        result = self.run_proof(spec({FID: "forbidden"}))
        self.assertEqual(result["items"], [])
        self.assertFalse(result["summary"]["conformant"])

    def test_unknown_mapped_id_forbidden(self):
        result = self.run_proof(spec({"0270902": "required"}))
        self.assertEqual(next(i for i in result["items"] if i["id"] == FID)["state"], "FORBIDDEN_PRESENT")

    def test_failing_tests_are_missing(self):
        text = (self.sut / "test_sut.py").read_text().replace("sut.feature(), 7", "sut.feature(), 8")
        self.write(test=text)
        self.assertEqual(self.item()["state"], "MISSING")

    def test_test_errors_are_not_infrastructure_pass(self):
        text = (self.sut / "test_sut.py").read_text().replace("self.assertEqual(sut.feature(), 7)",
                                                             "sut.feature(); raise RuntimeError('bug')")
        self.write(test=text)
        self.assertEqual(self.item()["state"], "MISSING")

    def test_skipped_test_is_missing(self):
        text = (self.sut / "test_sut.py").read_text().replace("self.assertEqual(sut.feature(), 7)",
                                                             "self.skipTest('not implemented')")
        self.write(test=text)
        self.assertEqual(self.item()["state"], "MISSING")

    def test_test_must_call_function(self):
        text = (self.sut / "test_sut.py").read_text().replace("self.assertEqual(sut.feature(), 7)", "pass")
        self.write(test=text)
        self.assertEqual(self.item()["state"], "MISSING")

    def test_comment_only_citation_cannot_prove(self):
        self.write(code="# 機能ID: " + FID + "\nVALUE = 1\ndef feature():\n    return 7\n")
        self.assertEqual(self.item()["state"], "MISSING")

    def test_test_citation_is_required(self):
        text = (self.sut / "test_sut.py").read_text().replace("機能ID: " + FID, "not a citation")
        self.write(test=text)
        self.assertEqual(self.item()["state"], "MISSING")

    def test_timeout_is_unverified(self):
        self.write(code="# 機能ID: " + FID + "\ndef feature():\n    while True: pass\n")
        self.assertEqual(self.item(timeout=0.3)["state"], "UNVERIFIED")

    def test_runner_crash_is_unverified(self):
        self.write(code="import os\nos._exit(5)\n# 機能ID: " + FID + "\ndef feature():\n    return 7\n")
        self.assertEqual(self.item()["state"], "UNVERIFIED")

    def test_syntax_error_is_unverified(self):
        self.write(code="def broken(\n")
        self.assertEqual(self.item()["state"], "UNVERIFIED")

    def test_network_blocked_and_ssl_import_works(self):
        self.write(code=("import ssl, socket\n# 機能ID: " + FID + "\ndef feature():\n"
                         "    try:\n        socket.socket().connect(('127.0.0.1', 9))\n"
                         "    except OSError:\n        return 7\n    return 0\n"))
        self.assertEqual(self.item()["state"], "PROVEN")

    def test_empty_home_and_no_credentials(self):
        self.write(code=("import os\nfrom pathlib import Path\n# 機能ID: " + FID + "\ndef feature():\n"
                         "    return 7 if not list(Path.home().iterdir()) and 'SECRET_TEST' not in os.environ else 0\n"))
        with patch.dict(os.environ, {"SECRET_TEST": "test-only"}):
            self.assertEqual(self.item()["state"], "PROVEN")

    def test_unmapped_handler_detected(self):
        code = (self.sut / "sut.py").read_text() + "\ndef hidden_handler():\n    return 1\n"
        self.write(code=code)
        violations = [i for i in self.run_proof()["items"] if i["state"] == "FORBIDDEN_PRESENT"]
        self.assertEqual(len(violations), 1)
        self.assertEqual(violations[0]["evidence"]["whitelist_ref"], "sut.py:hidden_handler")

    def test_decorated_and_registered_routes_detected_statically(self):
        code = "@app.get('/secret')\ndef secret():\n    pass\napp.add_url_rule('/x', view_func=other)\n"
        self.write(code=code)
        _, handlers, _, _ = P.scan(self.sut)
        self.assertEqual(handlers, {"sut.py:secret", "sut.py:other"})

    def test_dynamic_registry_fails_closed(self):
        code = (self.sut / "sut.py").read_text() + "\nROUTES = make_routes()\n"
        self.write(code=code)
        self.assertIn("sut.py:<dynamic handler registry>", P.scan(self.sut)[1])

    def test_route_entrypoint_and_mapped_handler(self):
        code = (self.sut / "sut.py").read_text().replace("feature", "feature_handler")
        test = (self.sut / "test_sut.py").read_text().replace("sut.feature()", "sut.feature_handler()")
        self.mapping[FID].update(kind="route", ref="/feature", entrypoint="sut.py:feature_handler")
        self.write(code=code, test=test)
        result = self.run_proof()
        self.assertEqual(len(result["items"]), 1)
        self.assertEqual(result["items"][0]["state"], "LOCATED")

    def test_path_escape_rejected(self):
        self.mapping[FID]["ref"] = "../elsewhere.py:feature"
        self.write()
        self.assertEqual(self.item()["state"], "MISSING")

    def test_deterministic_full_json(self):
        self.assertEqual(P.dumps(self.run_proof()), P.dumps(self.run_proof()))

    def test_unchanged_carries_hash_without_running(self):
        previous = self.run_proof(spec(version="v1.1"))
        with patch.object(P, "worker", side_effect=AssertionError("must carry")):
            result = self.run_proof(previous=previous)
        self.assertEqual(result["items"][0]["evidence"], previous["items"][0]["evidence"])
        self.assertEqual(result["spec_version"], "v2.0")

    def test_changed_text_reproved(self):
        previous = self.run_proof()
        target = spec()
        target["requirements"][0]["text"] += " changed"
        result = self.item(target, previous=previous)
        self.assertNotEqual(result["evidence"]["evidence_hash"], previous["items"][0]["evidence"]["evidence_hash"])
        self.assertEqual(result["state"], "PROVEN")

    def test_only_affected_id_runs_on_revision(self):
        other = "0270902"
        self.mapping[other] = copy.deepcopy(self.mapping[FID])
        code = (self.sut / "sut.py").read_text().replace("# 機能ID: " + FID,
                 "# 機能ID: " + other + "\n# 機能ID: " + FID)
        test = (self.sut / "test_sut.py").read_text().replace("    # 機能ID: " + FID,
                 "    # 機能ID: " + other + "\n    # 機能ID: " + FID)
        self.write(code=code, test=test)
        document = spec({FID: "required", other: "required"}, version="v1.1")
        previous = self.run_proof(document)
        document["version"] = "v2.0"
        document["requirements"][0]["text"] += " revised"
        with patch.object(P, "worker", wraps=P.worker) as runner:
            result = self.run_proof(document, previous=previous)
        self.assertEqual([call.args[3] for call in runner.call_args_list], [FID])
        self.assertEqual(result["items"][1]["evidence"], previous["items"][1]["evidence"])

    def test_implementation_change_invalidates_evidence(self):
        previous = self.run_proof()
        code = (self.sut / "sut.py").read_text().replace("return 7", "return 8")
        self.write(code=code)
        self.assertEqual(self.item(previous=previous)["state"], "MISSING")

    def test_mark_stale_detects_changed_implementation_without_running_tests(self):
        previous = self.run_proof()
        self.write(code=(self.sut / "sut.py").read_text().replace("return 7", "return 8"))
        with patch.object(P, "worker", side_effect=AssertionError("must not execute")):
            item = P.invalidate(previous, spec(), PARAMS, self.sut, count=2)["items"][0]
        self.assertEqual((item["state"], item["stale_reason"]), ("STALE", "implementation changed"))

    def test_mark_stale_detects_changed_engine(self):
        previous = self.run_proof()
        with patch.object(P, "engine_digest", return_value="changed"):
            item = P.invalidate(previous, spec(), PARAMS, self.sut, count=2)["items"][0]
        self.assertEqual((item["state"], item["stale_reason"]), ("STALE", "engine changed"))

    def test_mark_stale_detects_household_count_and_clears_carry_metadata(self):
        previous = self.run_proof()
        carried = P.invalidate(previous, spec(), PARAMS, self.sut, count=2)
        self.assertTrue(carried["items"][0]["carried_forward"])
        item = P.invalidate(carried, spec(), PARAMS, self.sut, count=3)["items"][0]
        self.assertEqual(item["state"], "STALE")
        self.assertEqual(item["stale_reason"], "household count changed")
        self.assertNotIn("carried_forward", item)
        self.assertNotIn("carried_from_spec_version", item)

    def test_mark_stale_detects_full_law_inputs_change(self):
        document = spec({"0270201": "required"})
        previous = self.run_proof(document)
        changed = copy.deepcopy(PARAMS)
        name = next(name for name, entries in changed.items() if isinstance(entries, list)
                    and entries and "ids" in entries[0])
        changed[name][0]["unrelated_test_metadata"] = "changed"
        item = P.invalidate(previous, document, changed, self.sut, count=2)["items"][0]
        self.assertEqual(item["state"], "STALE")
        self.assertEqual(item["stale_reason"], "law inputs changed")
        item = P.invalidate(previous, document, PARAMS, self.sut, count=3)["items"][0]
        self.assertEqual(item["stale_reason"], "household count changed")

    def test_mark_stale_cli_rejects_missing_sut_without_writing(self):
        key = b"operator test key, at least 32 bytes long"
        previous = self.run_proof(reuse_key=key)
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "key").write_bytes(key)
            (directory / "previous.json").write_text(json.dumps(previous), encoding="utf-8")
            (directory / "spec.json").write_text(json.dumps(spec()), encoding="utf-8")
            output = directory / "output.json"
            result = subprocess.run([sys.executable, "-m", "app.prover", "--spec", str(directory / "spec.json"),
                                     "--sut", str(directory / "missing"), "--previous", str(directory / "previous.json"),
                                     "--reuse-key-file", str(directory / "key"), "--mark-stale", "--out", str(output)],
                                    capture_output=True, text=True)
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertFalse(output.exists())
            self.assertIn("SUT", result.stderr)

    def test_mark_stale_since_without_previous_proves_baseline_then_invalidates(self):
        previous = self.run_proof(spec(version="v1.1"))
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "output.json"
            with patch.object(P, "prove", return_value=previous) as prove, \
                 patch.object(P, "invalidate", wraps=P.invalidate) as invalidate:
                rc = P.main(["--spec", "v2.0", "--since", "v1.1", "--sut", str(self.sut),
                             "--households", "2", "--mark-stale", "--out", str(output)])
            self.assertIn(rc, (0, 1))
            self.assertEqual(prove.call_count, 1)
            self.assertEqual(prove.call_args.args[0]["version"], "v1.1")
            self.assertEqual(prove.call_args.args[3], "general")
            self.assertEqual(invalidate.call_count, 1)
            self.assertEqual(invalidate.call_args.args[0], previous)
            self.assertTrue(output.exists())

    def test_mark_stale_cli_does_not_retarget_municipality(self):
        key = b"operator test key, at least 32 bytes long"
        previous = self.run_proof(reuse_key=key)
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "key").write_bytes(key)
            (directory / "previous.json").write_text(json.dumps(previous), encoding="utf-8")
            (directory / "spec.json").write_text(json.dumps(spec()), encoding="utf-8")
            output = directory / "output.json"
            result = subprocess.run([sys.executable, "-m", "app.prover", "--spec", str(directory / "spec.json"),
                                     "--sut", str(self.sut), "--previous", str(directory / "previous.json"),
                                     "--reuse-key-file", str(directory / "key"), "--mark-stale", "--households", "2",
                                     "--municipality", "core_city", "--out", str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            verdict = json.loads(output.read_text())
            self.assertEqual(verdict["municipality_type"], "general")
            self.assertEqual(verdict["items"][0]["state"], "PROVEN")

    def test_generated_at_invalid_rejected_before_proof(self):
        for value in ("2026-12-05T10:00:00", "2026-02-30T00:00:00Z", "", "garbage"):
            with self.subTest(value=value), tempfile.TemporaryDirectory() as temporary:
                output = Path(temporary) / "output.json"
                errors = io.StringIO()
                with patch.object(P, "prove", side_effect=AssertionError("proof must not run")), \
                     contextlib.redirect_stderr(errors):
                    rc = P.main(["--spec", "v2.0", "--sut", str(self.sut),
                                 "--generated-at", value, "--out", str(output)])
                self.assertEqual(rc, 2)
                self.assertIn("--generated-at", errors.getvalue())
                self.assertFalse(output.exists())

    def test_cli_proof_defaults_to_general(self):
        verdict = self.run_proof()
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "output.json"
            with patch.object(P, "prove", return_value=verdict) as prove:
                P.main(["--spec", "v2.0", "--sut", str(self.sut), "--out", str(output)])
            self.assertEqual(prove.call_args.args[3], "general")

    def test_ignored_artifacts_do_not_change_digest_or_stale_count(self):
        key = b"operator test key, at least 32 bytes long"
        previous = self.run_proof(reuse_key=key)
        baseline_digest = P.implementation_digest(P.implementation_files(self.sut))
        baseline = P.invalidate(previous, spec(), PARAMS, self.sut, reuse_key=key, count=2)
        stale_count = sum(item["state"] == "STALE" for item in baseline["items"])
        for relative in (".DS_Store", ".pytest_cache/x", ".git/HEAD"):
            with self.subTest(path=relative):
                path = self.sut / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text("artifact", encoding="utf-8")
                try:
                    self.assertEqual(P.implementation_digest(P.implementation_files(self.sut)), baseline_digest)
                    result = P.invalidate(previous, spec(), PARAMS, self.sut, reuse_key=key, count=2)
                    self.assertEqual(sum(item["state"] == "STALE" for item in result["items"]), stale_count)
                finally:
                    path.unlink()
        with (self.sut / "sut.py").open("a", encoding="utf-8") as f:
            f.write("# one-line edit\n")
        result = P.invalidate(previous, spec(), PARAMS, self.sut, reuse_key=key, count=2)
        self.assertTrue(all((item["state"], item["stale_reason"]) ==
                            ("STALE", "implementation changed") for item in result["items"]))

    def test_mark_stale_cli_defaults_to_previous_municipality(self):
        key = b"operator test key, at least 32 bytes long"
        previous = self.run_proof(municipality="core_city", reuse_key=key)
        with tempfile.TemporaryDirectory() as temporary:
            directory = Path(temporary)
            (directory / "key").write_bytes(key)
            (directory / "previous.json").write_text(json.dumps(previous), encoding="utf-8")
            (directory / "spec.json").write_text(json.dumps(spec()), encoding="utf-8")
            output = directory / "output.json"
            result = subprocess.run([sys.executable, "-m", "app.prover", "--spec", str(directory / "spec.json"),
                                     "--sut", str(self.sut), "--previous", str(directory / "previous.json"),
                                     "--reuse-key-file", str(directory / "key"), "--mark-stale", "--households", "2",
                                     "--out", str(output)], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            verdict = json.loads(output.read_text())
            self.assertEqual(verdict["municipality_type"], "core_city")
            self.assertTrue(verdict["items"][0]["carried_forward"])

    def test_mark_stale_detects_changed_top_level_municipality_including_legacy(self):
        previous = self.run_proof()
        previous["municipality_type"] = "core_city"
        item = P.invalidate(previous, spec(), PARAMS, self.sut, count=2)["items"][0]
        self.assertEqual((item["state"], item["stale_reason"]), ("STALE", "municipality changed"))
        legacy = copy.deepcopy(previous)
        old_item = legacy["items"][0]
        old_item["evidence"].pop("municipality_hash")
        old_item["attestation"] = P.item_signature(old_item, P._REUSE_KEY)
        item = P.invalidate(legacy, spec(), PARAMS, self.sut, count=2)["items"][0]
        self.assertEqual((item["state"], item["stale_reason"]), ("STALE", "municipality changed"))

    def test_unverified_evidence_retried(self):
        previous = self.run_proof(timeout=0.001)
        self.assertEqual(previous["items"][0]["state"], "UNVERIFIED")
        self.assertEqual(self.item(previous=previous)["state"], "PROVEN")

    def test_text_and_class_stale(self):
        previous = self.run_proof()
        target = spec({FID: "optional"})
        target["requirements"][0]["text"] = "Changed"
        item = P.invalidate(previous, target, PARAMS, self.sut, count=2)["items"][0]
        self.assertEqual(item["state"], "STALE")
        self.assertIn("text changed", item["stale_reason"])
        self.assertIn("class changed", item["stale_reason"])

    def test_law_only_change_stales_identical_text(self):
        target = spec({"0270201": "required"})
        old = spec({"0270201": "required"}, version="v1.1")
        self.mapping = {}
        self.write()
        previous = self.run_proof(old)
        result = P.invalidate(previous, target, PARAMS, self.sut, count=2)["items"][0]
        self.assertEqual(result["state"], "STALE")
        self.assertEqual(result["stale_reason"], "law_params changed")

    def test_removed_requirement_stale(self):
        previous = self.run_proof()
        target = spec({"0270902": "required"})
        self.assertEqual(P.invalidate(previous, target, PARAMS, self.sut, count=2)["items"][0]["state"], "STALE")

    def test_previous_wrong_municipality_rejected(self):
        previous = self.run_proof()
        previous["municipality_type"] = "core_city"
        with self.assertRaisesRegex(ValueError, "municipality"):
            self.run_proof(previous=previous)

    def test_law_no_adapter_is_missing(self):
        self.mapping["0270201"] = self.mapping.pop(FID)
        code = (self.sut / "sut.py").read_text().replace(FID, "0270201")
        test = (self.sut / "test_sut.py").read_text().replace(FID, "0270201")
        self.write(code=code, test=test)
        self.assertEqual(self.run_proof(spec({"0270201": "required"}))["items"][0]["state"], "MISSING")

    def test_weak_law_tests_do_not_kill_mutants(self):
        self.mapping = {"0270201": {"kind": "code", "ref": "sut.py:feature", "oracle_method": "monthly_amount",
                                    "tests": ["test_sut.py:Tests.test_feature"]}}
        from app.tests.test_prover_hardening import HardeningTests
        fixture = HardeningTests()
        fixture.sut = self.sut
        fixture.law_sut(test_body="sut.feature({'children': []}, '2024-10-15')")
        # A real assertion on unrelated metadata must not kill identity-preserving mutants.
        text = (self.sut / "test_sut.py").read_text() + "        self.assertEqual(sut.feature.__name__, 'feature')\n"
        (self.sut / "test_sut.py").write_text(text)
        item = self.run_proof(spec({"0270201": "required"}))["items"][0]
        self.assertEqual(item["state"], "MISSING")
        self.assertGreater(item["evidence"]["mutants_total"], 0)
        self.assertEqual(item["evidence"]["mutants_killed"], 0)

    def test_oracle_mismatch_is_missing(self):
        self.mapping = {"0270201": {"kind": "code", "ref": "sut.py:feature", "oracle_method": "monthly_amount",
                                    "tests": ["test_sut.py:Tests.test_feature"]}}
        self.write(code="# 機能ID: 0270201\ndef feature(*args):\n    return 7\n",
                   test=("import unittest, sut\nclass Tests(unittest.TestCase):\n    # 機能ID: 0270201\n"
                         "    def test_feature(self):\n        self.assertEqual(sut.feature(), 7)\n"))
        item = self.run_proof(spec({"0270201": "required"}))["items"][0]
        self.assertEqual(item["state"], "MISSING")
        self.assertGreater(item["evidence"]["oracle_mismatches"], 0)

    def test_cli_exit_and_json(self):
        path = self.sut / "target.json"
        path.write_text(json.dumps(validate_spec(spec())), encoding="utf-8")
        result = subprocess.run([sys.executable, "-m", "app.prover", "--spec", str(path), "--sut", str(self.sut)],
                                cwd=ROOT, capture_output=True, text=True, timeout=20)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(validate_verdict(json.loads(result.stdout))["summary"]["conformant"])


class ToyGoldenTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.verdict = P.prove(REAL_SPEC, PARAMS, ROOT / "examples/toy-sut",
                              seed=20241001, reuse_key=b"tekigo golden test key, not a secret")

    def test_golden(self):
        self.assertEqual(self.verdict, validate_verdict(load(ROOT / "app/tests/golden/toy-verdict.json")))

    def test_toy_deliberately_fails(self):
        items = {i["id"]: i for i in self.verdict["items"]}
        self.assertFalse(self.verdict["summary"]["conformant"])
        self.assertEqual(items["0270063"]["state"], "FORBIDDEN_PRESENT")
        self.assertEqual(items["0270396"]["state"], "MISSING")
        self.assertEqual(items["0270201"]["state"], "PROVEN")

    def test_nonapplicable_mutants_never_count_as_killed(self):
        # Invariant over every item: a not-applicable mutant is never applied, never killed, never in the totals.
        # (Board, 2026-11-30: TK-2b's added intake cases made age_cap_minus_one genuinely apply to 0270217, so the
        # toy no longer has a live not_applicable example; the aggregation rule is checked here on all items.)
        for item in self.verdict["items"]:
            muts = item["evidence"].get("mutations", {})
            if not muts:
                continue
            applicable = [m for m in muts.values() if m["mutation"] != "not_applicable"]
            for name, m in muts.items():
                if m["mutation"] == "not_applicable":
                    self.assertFalse(m["applied"], (item["id"], name))
            self.assertEqual(item["evidence"]["mutants_total"], len(applicable), item["id"])
            self.assertEqual(item["evidence"]["mutants_killed"], sum(m["mutation"] == "killed" for m in applicable))
        item = next(i for i in self.verdict["items"] if i["id"] == "0270217")
        self.assertEqual(item["evidence"]["mutations"]["age_cap_minus_one"]["mutation"], "killed")
        self.assertEqual((item["evidence"]["mutants_killed"], item["evidence"]["mutants_total"]), (4, 4))

    def test_oracle_excludes_out_of_domain(self):
        for item in self.verdict["items"]:
            if item["state"] == "PROVEN" and item["evidence"].get("basis", {}).get("law_params"):
                self.assertGreater(item["evidence"]["oracle_excluded"], 0)
                self.assertGreater(item["evidence"]["oracle_cases"], 0)


if __name__ == "__main__":
    unittest.main()


class EngineFingerprintScope(unittest.TestCase):
    """Unrelated app/ modules (card, factory) must not change the evidence fingerprint."""

    def test_engine_files_are_only_what_the_prover_executes(self):
        from app import prover
        rel = {p.relative_to(prover.ROOT).as_posix() for p in prover.engine_files()}
        self.assertTrue(all(p.exists() for p in prover.engine_files()))
        self.assertIn("app/prover.py", rel)
        self.assertIn("oracle/jidouteate.py", rel)
        for unrelated in ("app/factory.py", "app/web/serve.py", "app/web/make_fixtures.py"):
            self.assertNotIn(unrelated, rel)
        self.assertFalse(any("/tests/" in r for r in rel))
