"""Contract pins. Run: python3 -m unittest discover -s app/tests -t .   (repo root, no network, empty HOME ok)"""
import copy
import io
import json
import socket
import subprocess
import sys
import unittest
from pathlib import Path

from app import contracts as C

DATA = Path(__file__).resolve().parent / "data"
ROOT = C.ROOT


def fixture(name):
    return json.loads((DATA / name).read_text(encoding="utf-8"))


class Frozen(unittest.TestCase):
    def test_schema_version_is_1(self):
        self.assertEqual(C.SCHEMA_VERSION, 1)

    def test_eight_verdict_states_frozen_in_order(self):
        self.assertEqual(C.STATES, ("PROVEN", "LOCATED", "OPTIONAL_DECLARED", "OPTIONAL_ABSENT",
                                    "MISSING", "FORBIDDEN_PRESENT", "STALE", "UNVERIFIED"))

    def test_only_four_states_are_conformant(self):
        self.assertEqual(C.CONFORMANT_STATES, {"PROVEN", "LOCATED", "OPTIONAL_DECLARED", "OPTIONAL_ABSENT"})
        for s in ("MISSING", "FORBIDDEN_PRESENT", "STALE", "UNVERIFIED"):
            self.assertNotIn(s, C.CONFORMANT_STATES)


class CommittedData(unittest.TestCase):
    def test_every_committed_versioned_spec_validates(self):
        specs = sorted((ROOT / "data" / "spec").glob("v*.json"))
        self.assertGreaterEqual(len(specs), 4)
        for p in specs:
            with self.subTest(p.name):
                C.validate_spec(C.load(p))

    def test_committed_slice_and_diffs_validate_with_their_own_validators(self):
        spec_dir = ROOT / "data" / "spec"
        self.assertEqual(C.classify_spec_file(spec_dir / "slice.json"), "Slice")
        C.validate_slice(C.load(spec_dir / "slice.json"))
        for p in sorted(spec_dir.glob("diff_*.json")):
            with self.subTest(p.name):
                self.assertEqual(C.classify_spec_file(p), "SpecDiff")
                C.validate_spec_diff(C.load(p))

    def test_selftest_passes_and_prints_pass(self):
        buf = io.StringIO()
        self.assertEqual(C.selftest(out=buf), 0, buf.getvalue())
        self.assertIn("PASS", buf.getvalue().splitlines()[-1])


class Fixtures(unittest.TestCase):
    def test_each_valid_fixture_is_accepted_and_each_invalid_rejected_for_its_reason(self):
        for kind, validate in C.VALIDATORS.items():
            with self.subTest(kind):
                validate(fixture(f"{kind.lower()}.valid.json"))
                with self.assertRaisesRegex(C.ContractError, C.INVALID_EXPECT[kind]):
                    validate(fixture(f"{kind.lower()}.invalid.json"))

    def test_schema_version_mismatch_rejected(self):
        for kind in ("Verdict", "LawParams", "Mapping"):
            for bad in (0, 2, "1", True):
                with self.subTest(kind=kind, bad=bad):
                    doc = fixture(f"{kind.lower()}.valid.json")
                    doc["schema_version"] = bad
                    with self.assertRaisesRegex(C.ContractError, "schema_version mismatch"):
                        C.VALIDATORS[kind](doc)

    def test_verdict_requires_schema_version(self):
        doc = fixture("verdict.valid.json")
        del doc["schema_version"]
        with self.assertRaises(C.ContractError):
            C.validate_verdict(doc)


class LawParams(unittest.TestCase):
    def test_list_and_null_values_accepted(self):
        doc = fixture("lawparams.valid.json")
        self.assertIsInstance(doc["required_documents"][0]["value"], list)
        self.assertIsNone(doc["income_limit"][-1]["value"])
        C.validate_law_params(doc)

    def test_law_param_at_picks_entry_in_force(self):
        doc = fixture("lawparams.valid.json")
        self.assertIn("15", C.law_param_at(doc, "eligible_child_age_cap", "2024-09-30")["value"])
        self.assertIn("18", C.law_param_at(doc, "eligible_child_age_cap", "2024-10-01")["value"])
        with self.assertRaises(C.ContractError):
            C.law_param_at(doc, "required_documents", "2024-09-30")

    def test_source_must_be_url_or_unverified(self):
        doc = fixture("lawparams.valid.json")
        doc["income_limit"][0]["source_url"] = "cfa.go.jp"
        with self.assertRaisesRegex(C.ContractError, "source_url"):
            C.validate_law_params(doc)


class MappingRules(unittest.TestCase):
    def test_not_adopted_carries_no_tests(self):
        doc = fixture("mapping.valid.json")
        doc["0270902"]["tests"] = ["t"]
        with self.assertRaisesRegex(C.ContractError, "not_adopted"):
            C.validate_mapping(doc)

    def test_mapping_keys_are_7_digit_ids(self):
        doc = fixture("mapping.valid.json")
        doc["270901"] = doc.pop("0270901")
        with self.assertRaisesRegex(C.ContractError, "7-digit"):
            C.validate_mapping(doc)


class VerdictRules(unittest.TestCase):
    def test_summary_must_match_items(self):
        doc = fixture("verdict.valid.json")
        doc["items"][3]["state"] = "PROVEN"  # MISSING -> PROVEN without fixing summary (and without evidence)
        with self.assertRaises(C.ContractError):
            C.validate_verdict(doc)
        doc = fixture("verdict.valid.json")
        doc["summary"]["conformant"] = True
        with self.assertRaisesRegex(C.ContractError, "summary"):
            C.validate_verdict(doc)

    def test_one_nonconformant_item_makes_verdict_nonconformant(self):
        doc = fixture("verdict.valid.json")
        ok = [it for it in doc["items"] if it["state"] in C.CONFORMANT_STATES]
        self.assertTrue(C.summarize(ok)["conformant"])
        self.assertFalse(C.summarize(doc["items"])["conformant"])
        self.assertFalse(C.summarize([])["conformant"], "an empty verdict is not a pass")

    def test_stale_needs_reason_and_others_must_not_have_one(self):
        doc = fixture("verdict.valid.json")
        stale = next(it for it in doc["items"] if it["state"] == "STALE")
        stale["stale_reason"] = ""
        with self.assertRaisesRegex(C.ContractError, "stale_reason"):
            C.validate_verdict(doc)
        doc = fixture("verdict.valid.json")
        doc["items"][0]["stale_reason"] = "x"
        with self.assertRaisesRegex(C.ContractError, "only STALE"):
            C.validate_verdict(doc)

    def test_proven_needs_citations_and_tests(self):
        doc = fixture("verdict.valid.json")
        doc["items"][0]["evidence"]["tests"] = []
        with self.assertRaisesRegex(C.ContractError, "PROVEN needs citations and tests"):
            C.validate_verdict(doc)

    def test_unknown_state_method_and_municipality_rejected(self):
        for path, bad in ((("items", 0, "state"), "PASSED"), (("method",), "replay"),
                          (("municipality_type",), "city")):
            with self.subTest(path):
                doc = fixture("verdict.valid.json")
                tgt = doc
                for k in path[:-1]:
                    tgt = tgt[k]
                tgt[path[-1]] = bad
                with self.assertRaises(C.ContractError):
                    C.validate_verdict(doc)

    def test_duplicate_ids_rejected(self):
        doc = fixture("verdict.valid.json")
        doc["items"].append(copy.deepcopy(doc["items"][0]))
        doc["summary"] = C.summarize(doc["items"])
        with self.assertRaisesRegex(C.ContractError, "duplicate"):
            C.validate_verdict(doc)


class SelftestBehaviour(unittest.TestCase):
    def test_aux_shape_problems_warn_but_never_fail(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "v9.json").write_text(json.dumps(fixture("spec.valid.json")), encoding="utf-8")
            (Path(d) / "slice.json").write_text("{}", encoding="utf-8")
            (Path(d) / "diff_x.json").write_text("{}", encoding="utf-8")
            (Path(d) / "notes.json").write_text("{}", encoding="utf-8")
            buf = io.StringIO()
            self.assertEqual(C.selftest(spec_dir=d, out=buf), 0, buf.getvalue())
            out = buf.getvalue()
            self.assertIn("WARN  slice.json", out)
            self.assertIn("WARN  diff_x.json", out)
            self.assertIn("SKIP  notes.json", out)

    def test_broken_spec_fails_selftest(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "v9.json").write_text(json.dumps(fixture("spec.invalid.json")), encoding="utf-8")
            self.assertEqual(C.selftest(spec_dir=d, out=io.StringIO()), 1)

    def test_cli_selftest_exit_code(self):
        r = subprocess.run([sys.executable, "-m", "app.contracts", "--selftest"], cwd=ROOT,
                           capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_network_guard_active(self):
        with self.assertRaises(OSError):
            socket.create_connection(("example.com", 80), timeout=1)


if __name__ == "__main__":
    unittest.main()
