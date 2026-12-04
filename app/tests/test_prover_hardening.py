"""Adversarial regressions for TK-8 F1–F7 and F9–F13 (written before fixes)."""
import copy
import json
from pathlib import Path
import py_compile
import shutil
import tempfile
import sys
import unittest
from unittest.mock import patch

from app import prover as P
from app.contracts import validate_verdict
from app.tests import test_prover as T
from app.tests.test_prover import ROOT, PARAMS, FID, spec
from oracle.cases import AMOUNT_CASES, INTAKE_CASES, PAYMENT_CASES


class HardeningTests(unittest.TestCase):
    setUp = T.ProverTests.setUp
    write = T.ProverTests.write
    run_proof = T.ProverTests.run_proof
    item = T.ProverTests.item

    def law_sut(self, body=None, test_body=None, method="monthly_amount", fid="0270201"):
        # A self-contained test fixture, deliberately independent of worker imports.
        source = (ROOT / "oracle/jidouteate.py").read_text()
        source = source.replace('Path(__file__).resolve().parents[1] / "params" / "jidouteate_law.json"',
                                'Path(__file__).with_name("law.json")')
        (self.sut / "local_law.py").write_text(source)
        (self.sut / "law.json").write_text(json.dumps(PARAMS))
        self.mapping = {fid: {"kind": "code", "ref": "sut.py:feature", "oracle_method": method,
                              "tests": ["test_sut.py:Tests.test_feature"]}}
        code = ("from local_law import ORACLE\n# 機能ID: " + fid + "\ndef feature(*args):\n    " +
                (body or "return ORACLE." + method + "(*args)") + "\n")
        if test_body is None:
            (self.sut / "cases.json").write_text(json.dumps(AMOUNT_CASES))
            test_body = ("for c in json.loads(Path(__file__).with_name('cases.json').read_text()):\n"
                         "            self.assertEqual(sut.feature(c['household'], c['as_of']), c['expected'])")
        test = ("import unittest, sut, json\nfrom pathlib import Path\nclass Tests(unittest.TestCase):\n"
                "    # 機能ID: " + fid + "\n    def test_feature(self):\n        " + test_body + "\n")
        self.write(code, test)
        return spec({fid: "required"})

    def engine_copy(self, under_tests=False):
        temporary = tempfile.TemporaryDirectory(prefix="tekigo-engine-test-")
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name) / ("tests/engine" if under_tests else "engine")
        for name in ("app", "oracle", "params"):
            shutil.copytree(ROOT / name, root / name,
                            ignore=shutil.ignore_patterns("tests", "__pycache__"))
        return root

    def test_f1_forged_report_and_exit_is_infrastructure(self):
        document = self.law_sut()
        # This is the review's stdout exploit, including a valid worker Verdict.
        forgery = '''import json, os, sys
mode = sys.argv[5] if len(sys.argv) > 5 else 'tests'
r = {'tests_run':1,'failures':0,'errors':0,'skipped':0,'expected_failures':0,
     'unexpected_successes':0,'target_calls':1,'oracle_cases':999,'oracle_excluded':0,
     'oracle_mismatches':0,'mutation':'killed','applied':True}
i = {'id':'0270201','state':'UNVERIFIED','class':'required','gloss_en':None,'stale_reason':None,
     'evidence':{'citations':[],'tests':[],'mutants_killed':0,'mutants_total':0,'oracle_cases':0,'worker_report':r}}
s = {'total':1,'by_state':{x:int(x=='UNVERIFIED') for x in ['PROVEN','LOCATED','OPTIONAL_DECLARED',
     'OPTIONAL_ABSENT','MISSING','FORBIDDEN_PRESENT','STALE','UNVERIFIED']},'conformant':False}
v = {'schema_version':1,'spec_version':'worker','municipality_type':'general','method':'live',
     'generated_at':'1970-01-01T00:00:00+00:00','items':[i],'summary':s}
os.write(1, json.dumps(v).encode()); os._exit(0)
# 機能ID: 0270201
def feature(*args):
    return -1
'''
        self.write(code=forgery, test=(self.sut / "test_sut.py").read_text())
        item = self.run_proof(document)["items"][0]
        self.assertEqual(item["state"], "UNVERIFIED")
        self.assertIn("infrastructure_error", item["evidence"]["test_result"])

    def test_f2_identity_tripwire_does_not_kill_mutants(self):
        document = self.law_sut(test_body=("sut.feature({'children': []}, '2024-10-15')\n"
            "        self.assertEqual((sut.feature.__name__, sut.feature.__qualname__, sut.feature.__module__),\n"
            "                         ('feature', 'feature', 'sut'))"))
        item = self.run_proof(document)["items"][0]
        self.assertEqual(item["state"], "MISSING")
        self.assertGreater(item["evidence"]["mutants_total"], 0)
        self.assertEqual(item["evidence"]["mutants_killed"], 0)

    def test_f2_oracle_import_is_denied(self):
        document = self.law_sut()
        code = (self.sut / "sut.py").read_text().replace("from local_law import ORACLE", "from oracle.jidouteate import ORACLE")
        self.write(code=code, test=(self.sut / "test_sut.py").read_text())
        item = self.run_proof(document)["items"][0]
        self.assertEqual(item["state"], "UNVERIFIED")
        self.assertIn("oracle", json.dumps(item["evidence"]).lower())

    def test_f3_data_file_edit_cannot_reuse_pass(self):
        (self.sut / "value.bin").write_bytes(b"7")
        self.write(code=("from pathlib import Path\n# 機能ID: " + FID + "\ndef feature():\n"
                         "    return int(Path(__file__).with_name('value.bin').read_bytes())\n"))
        previous = self.run_proof()
        (self.sut / "value.bin").write_bytes(b"8")
        self.assertEqual(self.item(previous=previous)["state"], "MISSING")

    def test_f3_unchecked_pyc_is_not_executed(self):
        cache = self.sut / "__pycache__"
        cache.mkdir()
        evil = self.sut / "evil.txt"
        evil.write_text("def feature():\n    return -1\n")
        import importlib.util
        py_compile.compile(str(evil), cfile=str(cache / ("sut." + sys.implementation.cache_tag + ".pyc")),
                           invalidation_mode=py_compile.PycInvalidationMode.UNCHECKED_HASH)
        self.assertEqual(self.item()["state"], "PROVEN")

    def test_f4_new_target_ids_have_rows_and_cannot_pass(self):
        self.mapping[FID].update(kind="route", entrypoint="sut.py:feature", ref="/feature")
        self.write()
        previous = self.run_proof(spec(version="v1.1"))
        target = spec({FID: "required", "0270902": "required", "0270903": "optional",
                       "0270904": "forbidden", "0270905": "na", "0270906": "raw:unknown"})
        result = validate_verdict(P.invalidate(previous, target, PARAMS, self.sut, count=2))
        rows = {i["id"]: i for i in result["items"]}
        self.assertIn("0270902", rows)
        self.assertEqual(rows["0270902"]["state"], "MISSING")
        self.assertEqual(rows["0270903"]["state"], "OPTIONAL_ABSENT")
        self.assertEqual(rows["0270906"]["state"], "MISSING")
        self.assertFalse(result["summary"]["conformant"])

    def test_f5_checkout_under_tests_hashes_oracle(self):
        root = self.engine_copy(under_tests=True)
        with patch.object(P, "ROOT", root):
            self.assertIn(root / "oracle/jidouteate.py", P.engine_files())

    def test_f6_engine_change_during_run_is_unverified(self):
        root = self.engine_copy()
        code = ("from pathlib import Path\n# 機能ID: " + FID + "\ndef feature():\n"
                "    p = Path(" + repr(str(root / "oracle/cases.py")) + ")\n"
                "    p.write_text(p.read_text() + '\\n# concurrent engine edit\\n')\n    return 7\n")
        self.write(code=code)
        with patch.object(P, "ROOT", root):
            self.assertEqual(self.item()["state"], "UNVERIFIED")

    def test_f6_app_cannot_shadow_stdlib(self):
        root = self.engine_copy()
        (root / "app/random.py").write_text("raise RuntimeError('unhashed stdlib shadow executed')\n")
        with patch.object(P, "ROOT", root):
            self.assertEqual(self.item()["state"], "PROVEN")

    def test_f7_edited_previous_cannot_upgrade_and_carry_is_labelled(self):
        document = self.law_sut(body="return -1", test_body="self.assertEqual(sut.feature(), -1)")
        previous = self.run_proof(document)
        self.assertEqual(previous["items"][0]["state"], "MISSING")
        forged = copy.deepcopy(previous)
        forged["items"][0].update(state="PROVEN")
        evidence = forged["items"][0]["evidence"]
        evidence.update(mutants_killed=9, mutants_total=9, oracle_mismatches=0)
        evidence.pop("evidence_hash", None)
        evidence["evidence_hash"] = P.digest(evidence)
        forged["summary"] = P.summarize(forged["items"])
        result = self.run_proof(document, previous=forged)
        self.assertEqual(result["items"][0]["state"], "MISSING")
        carried = self.run_proof(document, previous=result)["items"][0]
        self.assertTrue(carried["carried_forward"])
        invalidated = P.invalidate(forged, document, PARAMS, self.sut, count=2)
        self.assertEqual(invalidated["items"][0]["state"], "UNVERIFIED")

    def test_f9_probe_month_overfit_is_rejected_and_seed_recorded(self):
        months = {c["as_of"][:7] for c in AMOUNT_CASES + INTAKE_CASES + PAYMENT_CASES}
        months.update(['2022-09', '2022-10', '2023-12', '2024-04', '2024-09', '2024-10', '2025-04'])
        document = self.law_sut(body="return ORACLE.monthly_amount(*args) if args[1][:7] in " + repr(sorted(months)) + " else 0")
        item = self.run_proof(document)["items"][0]
        self.assertEqual(item["state"], "MISSING")
        self.assertIsInstance(item["evidence"]["probe_seed"], int)
        self.assertGreater(item["evidence"]["oracle_mismatches"], 0)

    def test_f10_code_without_assertion_not_located_and_matrix_valid(self):
        text = (self.sut / "test_sut.py").read_text().replace("self.assertEqual(sut.feature(), 7)", "sut.feature()")
        self.write(test=text)
        self.assertEqual(self.item()["state"], "MISSING")
        for classification in ("required", "optional", "forbidden", "na", "mixed:required+optional"):
            validate_verdict(self.run_proof(spec({FID: classification})))

    def test_f11_nested_float_months_do_not_match_integer_months(self):
        (self.sut / "payment.json").write_text(json.dumps(PAYMENT_CASES))
        document = self.law_sut(body="return [float(m) for m in ORACLE.payment_months(*args)]",
            test_body=("for c in json.loads(Path(__file__).with_name('payment.json').read_text()):\n"
                       "            self.assertEqual(sut.feature(c['as_of']), c['expected'])"),
            method="payment_months", fid="0270304")
        item = self.run_proof(document)["items"][0]
        self.assertEqual(item["state"], "MISSING")
        self.assertGreater(item["evidence"]["oracle_mismatches"], 0)

    def test_f12_every_cited_test_must_call_target(self):
        text = (self.sut / "test_sut.py").read_text() + ("    # 機能ID: " + FID +
            "\n    def test_empty(self):\n        pass\n")
        self.mapping[FID]["tests"].append("test_sut.py:Tests.test_empty")
        self.write(test=text)
        self.assertEqual(self.item()["state"], "MISSING")

    def test_f13_synthetic_violation_is_not_removed_requirement(self):
        self.write(code=(self.sut / "sut.py").read_text() + "\ndef handle_export():\n    pass\n")
        previous = self.run_proof()
        result = P.invalidate(previous, spec(), PARAMS, self.sut, count=2)
        item = next(i for i in result["items"] if i["evidence"].get("synthetic_id"))
        self.assertEqual(item["state"], "FORBIDDEN_PRESENT")
        self.assertIsNone(item["stale_reason"])
        legacy = copy.deepcopy(previous)
        old_item = next(i for i in legacy["items"] if i["evidence"].get("synthetic_id"))
        for field in ("inputs_hash", "implementation_hash", "engine_hash"):
            old_item["evidence"].pop(field)
        old_item["attestation"] = P.item_signature(old_item, P._REUSE_KEY)
        invalidated = P.invalidate(legacy, spec(), PARAMS, self.sut, count=2)
        old_item = next(i for i in invalidated["items"] if i["evidence"].get("synthetic_id"))
        self.assertEqual((old_item["state"], old_item["stale_reason"]), ("STALE", "evidence inputs unavailable"))
        (self.sut / "extra.txt").write_text("changed", encoding="utf-8")
        invalidated = P.invalidate(previous, spec(), PARAMS, self.sut, count=2)
        item = next(i for i in invalidated["items"] if i["evidence"].get("synthetic_id"))
        self.assertEqual((item["state"], item["stale_reason"]), ("STALE", "implementation changed"))

    def test_persistent_reuse_key_and_rotation(self):
        key = b"operator test key, at least 32 bytes long"
        previous = self.run_proof(reuse_key=key)
        with patch.object(P, "worker", side_effect=AssertionError("authenticated carry must not run")):
            carried = self.run_proof(previous=previous, reuse_key=key)
        self.assertTrue(carried["items"][0]["carried_forward"])
        with patch.object(P, "worker", wraps=P.worker) as runner:
            refreshed = self.run_proof(previous=previous, reuse_key=b"rotated operator key, 32 bytes or more")
        self.assertEqual(runner.call_count, 1)
        self.assertNotIn("carried_forward", refreshed["items"][0])

    def test_default_seed_is_fresh_and_explicit_seed_replays(self):
        first = P.prove(spec(), PARAMS, self.sut)
        second = P.prove(spec(), PARAMS, self.sut)
        self.assertNotEqual(first["items"][0]["evidence"]["probe_seed"],
                            second["items"][0]["evidence"]["probe_seed"])
        seed = first["items"][0]["evidence"]["probe_seed"]
        self.assertEqual(first, P.prove(spec(), PARAMS, self.sut, seed=seed))

    def test_recursive_json_types_reject_nested_bool_and_tuple(self):
        from app._prover_worker import typed_equal
        from app._sut_runner import json_result
        self.assertFalse(typed_equal({"rows": [{"count": True}]}, {"rows": [{"count": 1}]}))
        self.assertFalse(typed_equal([2.0, 4.0], [2, 4]))
        with self.assertRaises(TypeError):
            json_result({"months": (2, 4)})

    def test_real_revision_invalidation_covers_every_required_id(self):
        self.mapping = {}
        self.write()
        old = json.loads((ROOT / "data/spec/v1.1.json").read_text())
        target = json.loads((ROOT / "data/spec/v2.0.json").read_text())
        previous = self.run_proof(old)
        result = validate_verdict(P.invalidate(previous, target, PARAMS, self.sut, count=2))
        ids = {i["id"] for i in result["items"]}
        required = {r["id"] for r in target["requirements"] if r["class"]["general"] == "required"}
        self.assertFalse(required - ids)
        self.assertFalse(result["summary"]["conformant"])

    def test_loaded_worker_modules_must_be_in_engine_hash(self):
        root = self.engine_copy()
        (root / "app/unlisted.py").write_text("VALUE = 1\n")
        worker = root / "app/_prover_worker.py"
        worker.write_text("from app import unlisted\n" + worker.read_text())
        with patch.object(P, "ROOT", root):
            item = self.item()
        self.assertEqual(item["state"], "UNVERIFIED")
        self.assertIn("outside engine_hash", item["evidence"]["test_result"]["infrastructure_error"])

    def test_per_test_tracking_preserves_unittest_class_fixtures(self):
        test = ("import unittest, sut\nclass Tests(unittest.TestCase):\n"
                "    starts = 0\n    @classmethod\n    def setUpClass(cls):\n        cls.starts += 1\n"
                "    # 機能ID: " + FID + "\n    def test_feature(self):\n"
                "        self.assertEqual(self.starts, 1)\n        self.assertEqual(sut.feature(), 7)\n"
                "    # 機能ID: " + FID + "\n    def test_second(self):\n"
                "        self.assertEqual(self.starts, 1)\n        self.assertEqual(sut.feature(), 7)\n")
        self.mapping[FID]["tests"].append("test_sut.py:Tests.test_second")
        self.write(test=test)
        item = self.item()
        self.assertEqual(item["state"], "PROVEN")
        self.assertEqual([r["target_calls"] for r in item["evidence"]["test_result"]["per_test"]], [1, 1])
