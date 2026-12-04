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
        # Auxiliary shapes (C.AUX_TYPES): a problem prints WARN, exactly like the selftest, and never fails the gate.
        spec_dir = ROOT / "data" / "spec"
        paths = [spec_dir / "slice.json"] + sorted(spec_dir.glob("diff_*.json"))
        for p in paths:
            kind = C.classify_spec_file(p)
            self.assertIn(kind, C.AUX_TYPES)
            try:
                C.VALIDATORS[kind](C.load(p))
            except Exception as e:  # noqa: BLE001  any aux problem, including unreadable JSON, is a warning
                print(f"WARN  {p.name} as {kind} (aux shape, not a test failure): {e}", file=sys.stderr)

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


def one_item_verdict(idx, **changes):
    """Verdict fixture cut down to item `idx`, with `changes` applied and the summary recomputed."""
    doc = fixture("verdict.valid.json")
    doc["items"] = [doc["items"][idx]]
    doc["items"][0].update(changes)
    doc["summary"] = C.summarize(doc["items"])
    return doc


CLASS_SAMPLES = ("required", "optional", "forbidden", "na", "raw:◎?", "mixed:required+optional")


class ReviewNVM312(unittest.TestCase):
    """TK-1b: one pin per cross-family review finding (NVM-312). Each failed on main @ 8a29158."""

    # The ARCHITECTURE §Verdict states matrix, written out by hand so the code's table can't grade itself.
    ALLOWED = {
        "PROVEN": {"required"},
        "LOCATED": {"required"},
        "OPTIONAL_DECLARED": {"optional"},
        "OPTIONAL_ABSENT": {"optional"},
        "MISSING": {"required", "optional", "raw:◎?", "mixed:required+optional"},
        "FORBIDDEN_PRESENT": {"forbidden", "na"},
        "STALE": set(CLASS_SAMPLES),
        "UNVERIFIED": set(CLASS_SAMPLES),
    }

    def test_p1_state_class_compatibility_matrix(self):
        base = {it["state"]: i for i, it in enumerate(fixture("verdict.valid.json")["items"])}
        for state in C.STATES:
            for klass in CLASS_SAMPLES:
                with self.subTest(state=state, klass=klass):
                    doc = one_item_verdict(base[state], **{"class": klass})
                    if klass in self.ALLOWED[state]:
                        C.validate_verdict(doc)
                    else:
                        with self.assertRaisesRegex(C.ContractError, "not allowed for class"):
                            C.validate_verdict(doc)

    def test_p1_review_repro_conformant_on_wrong_class(self):
        for idx, state, klass in ((1, "OPTIONAL_ABSENT", "required"), (0, "PROVEN", "forbidden")):
            with self.subTest(state=state, klass=klass):
                doc = one_item_verdict(idx, state=state, **{"class": klass})
                self.assertTrue(doc["summary"]["conformant"])
                with self.assertRaisesRegex(C.ContractError, "not allowed for class"):
                    C.validate_verdict(doc)

    def test_p1_evidence_guards_cover_located_and_optional_declared(self):
        for idx, state in ((2, "LOCATED"), (7, "OPTIONAL_DECLARED")):
            for empty in (("citations",), ("tests",), ("citations", "tests")):
                with self.subTest(state=state, empty=empty):
                    doc = one_item_verdict(idx)
                    self.assertEqual(doc["items"][0]["state"], state)
                    for k in empty:
                        doc["items"][0]["evidence"][k] = []
                    with self.assertRaisesRegex(C.ContractError, f"{state} needs citations and tests"):
                        C.validate_verdict(doc)

    def test_p2_aux_shapes_only_warn_inside_the_unittest_suite(self):
        import tempfile
        from unittest import mock
        from app.tests import test_contracts as T
        for broken in ("slice.json", "diff_v1.1_v2.0.json"):
            with self.subTest(broken), tempfile.TemporaryDirectory() as d:
                spec = Path(d) / "data" / "spec"
                spec.mkdir(parents=True)
                for p in (ROOT / "data" / "spec").glob("*.json"):
                    if p.name == "slice.json" or p.name.startswith("diff_"):
                        (spec / p.name).write_bytes(p.read_bytes())
                (spec / broken).write_text("{}", encoding="utf-8")
                err = io.StringIO()
                with mock.patch.object(T, "ROOT", Path(d)), mock.patch("sys.stderr", err):
                    result = unittest.TestResult()
                    T.CommittedData("test_committed_slice_and_diffs_validate_with_their_own_validators").run(result)
                self.assertTrue(result.wasSuccessful(), result.errors + result.failures)
                self.assertIn(f"WARN  {broken}", err.getvalue())

    def test_p2_whole_string_ids_and_patterns(self):
        cases = []
        for bad in ("0270901\n", "０２７０９０１", "٠٢٧٠٩٠١", " 0270901"):
            doc = fixture("spec.valid.json")
            doc["requirements"][0]["id"] = bad
            cases.append(("Spec", doc, "7-digit"))
            doc = fixture("mapping.valid.json")
            doc[bad] = doc.pop("0270901")
            cases.append(("Mapping", doc, "7-digit"))
            doc = fixture("verdict.valid.json")
            doc["items"][0]["id"] = bad
            cases.append(("Verdict", doc, "7-digit"))
            doc = fixture("slice.valid.json")
            doc["items"][0]["id"] = bad
            cases.append(("Slice", doc, "7-digit"))
        doc = fixture("spec.valid.json")
        doc["source"]["sha256"] += "\n"
        cases.append(("Spec", doc, "64 lowercase hex"))
        doc = fixture("lawparams.valid.json")
        doc["income_limit\n"] = doc.pop("income_limit")
        cases.append(("LawParams", doc, "snake_case"))
        for kind, doc, reason in cases:
            with self.subTest(kind=kind, reason=reason):
                with self.assertRaisesRegex(C.ContractError, reason):
                    C.VALIDATORS[kind](doc)

    def test_p3_summary_types_are_frozen(self):
        for path, bad in ((("total",), True), (("total",), 1.0), (("by_state", "PROVEN"), True),
                          (("by_state", "PROVEN"), 1.0), (("conformant",), 1)):
            with self.subTest(path=path, bad=bad):
                doc = one_item_verdict(0)
                tgt = doc["summary"]
                for k in path[:-1]:
                    tgt = tgt[k]
                self.assertEqual(tgt[path[-1]], bad)        # equal under Python ==, different JSON type
                tgt[path[-1]] = bad
                with self.assertRaisesRegex(C.ContractError, "summary"):
                    C.validate_verdict(doc)

    def test_schema_version_must_be_the_int_1(self):
        for kind in ("Verdict", "LawParams", "Mapping"):
            for bad in (1.0, True, "1"):
                with self.subTest(kind=kind, bad=bad):
                    doc = fixture(f"{kind.lower()}.valid.json")
                    doc["schema_version"] = bad
                    with self.assertRaisesRegex(C.ContractError, "schema_version mismatch"):
                        C.VALIDATORS[kind](doc)


class ReviewFix9(unittest.TestCase):
    def test_optional_proven_and_located_are_rejected(self):
        for idx in (0, 2):
            with self.subTest(state=fixture("verdict.valid.json")["items"][idx]["state"]):
                doc = one_item_verdict(idx, **{"class": "optional"})
                with self.assertRaisesRegex(C.ContractError, "not allowed for class"):
                    C.validate_verdict(doc)

    def test_optional_absent_cannot_carry_test_or_mutant_evidence(self):
        doc = one_item_verdict(1)
        doc["items"][0]["evidence"].update(tests=["test_example"], mutants_killed=0, mutants_total=5)
        self.assertTrue(doc["summary"]["conformant"])
        with self.assertRaisesRegex(C.ContractError, "OPTIONAL_ABSENT"):
            C.validate_verdict(doc)

    def test_optional_absent_each_evidence_field_must_be_empty(self):
        for key, value in (("tests", ["test_example"]), ("mutants_total", 1),
                           ("mutants_killed", 1), ("oracle_cases", 1)):
            with self.subTest(key=key):
                doc = one_item_verdict(1)
                doc["items"][0]["evidence"][key] = value
                if key == "mutants_killed":
                    doc["items"][0]["evidence"]["mutants_total"] = 1
                with self.assertRaisesRegex(C.ContractError, "OPTIONAL_ABSENT"):
                    C.validate_verdict(doc)

    def test_optional_absent_allows_citations(self):
        doc = one_item_verdict(1)
        doc["items"][0]["evidence"]["citations"] = ["reason.txt:1"]
        C.validate_verdict(doc)

    def test_generated_at_rejects_non_rfc3339_forms(self):
        for timestamp in ("2026-12-04T12:27:16+0900", "2026-11-30\n00:00:00",
                          "2026-11-30T00:00:00.1234567Z", "2026-11-30T00:00:00"):
            with self.subTest(timestamp=timestamp):
                doc = one_item_verdict(0)
                doc["generated_at"] = timestamp
                with self.assertRaisesRegex(C.ContractError, "generated_at"):
                    C.validate_verdict(doc)

    def test_generated_at_accepts_fractional_z_and_colon_offset(self):
        for timestamp in ("2026-11-30T00:00:00.5Z", "2026-12-04T12:27:16+09:00",
                          "2026-11-30T00:00:00.123456-01:30"):
            with self.subTest(timestamp=timestamp):
                doc = one_item_verdict(0)
                doc["generated_at"] = timestamp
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
