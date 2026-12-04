"""TK-2c pins: the 申請管理 envelope (docs/contracts/SHINSEI-ENVELOPE.md), its schema, the sample applications and
the factory note. Run: python3 -m unittest tools/test_envelope.py   (repo root, no network, empty HOME ok)

The oracle (`oracle.check_application`, `INTAKE_CASES`) is the reference; the envelope only wraps it. Every expected
result here is recomputed from the oracle, never read back from the fixture it is checking.
"""
import copy, hashlib, json, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tools"))

from oracle.cases import INTAKE_CASES  # noqa: E402
from oracle.jidouteate import check_application  # noqa: E402

SPEC = ROOT / "data" / "spec"
APPS = ROOT / "data" / "fixtures" / "applications"
SCHEMA_PATH = SPEC / "shinsei_envelope.schema.json"
CONTRACT = ROOT / "docs" / "contracts" / "SHINSEI-ENVELOPE.md"
CITATION_RULE_SHA256 = "3672967de1aeafa8c1a38d918c6c4badb2c313e7139ff4d156ed7e0ef286d058"  # factory/plan.json @ acf5155


def load(p):
    return json.loads(Path(p).read_text(encoding="utf-8"))


def fixtures():
    return {p.stem: load(p) for p in sorted(APPS.glob("*.json"))}


class Generator(unittest.TestCase):
    def test_check_is_green(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "make_applications.py"), "--check"], capture_output=True)
        self.assertEqual(r.returncode, 0, "schema or data/fixtures/applications/ is stale: run "
                                          "python3 tools/make_applications.py\n" + r.stdout.decode() + r.stderr.decode())

    def test_regeneration_is_byte_identical(self):
        from make_applications import write_all  # noqa: E402
        with tempfile.TemporaryDirectory() as a, tempfile.TemporaryDirectory() as b:
            write_all(Path(a)), write_all(Path(b))
            files = sorted(p.relative_to(a).as_posix() for p in Path(a).rglob("*.json"))
            self.assertEqual(files, sorted(p.relative_to(b).as_posix() for p in Path(b).rglob("*.json")))
            self.assertEqual(len(files), len(INTAKE_CASES) + 1)
            for f in files:
                self.assertEqual((Path(a) / f).read_bytes(), (Path(b) / f).read_bytes(), f)
            committed = {"schema": SCHEMA_PATH, **{f"applications/{k}.json": APPS / f"{k}.json" for k in fixtures()}}
            self.assertEqual((Path(a) / "shinsei_envelope.schema.json").read_bytes(), committed["schema"].read_bytes())
            for k in fixtures():
                self.assertEqual((Path(a) / "applications" / f"{k}.json").read_bytes(), (APPS / f"{k}.json").read_bytes())


class Schema(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from make_applications import validate  # noqa: E402
        cls.validate = staticmethod(validate)
        cls.schema = load(SCHEMA_PATH)
        cls.items = load(SPEC / "shinsei_kanri.json")["items"]
        cls.good = fixtures()["I02"]["request"]

    def errors(self, doc, ref=None):
        return self.validate(doc, self.schema, ref)

    def test_shinsei_properties_are_the_14_official_items(self):
        sh = self.schema["$defs"]["shinsei"]
        self.assertEqual(list(sh["properties"]), [x["name"] for x in self.items])
        self.assertFalse(sh["additionalProperties"])
        for x in self.items:
            p = sh["properties"][x["name"]]
            self.assertEqual(p["maxLength"], x["length"], x["name"])
            self.assertTrue(p["description"].startswith(x["id"]), x["name"])
        # 必須 items, plus 形式審査年月日: the checker judges the law in force on that date (contract §3)
        self.assertEqual(sh["required"], [x["name"] for x in self.items if x["required"] or x["name"] == "形式審査年月日"])

    def test_good_envelope_validates(self):
        self.assertEqual(self.errors(self.good), [])

    def test_real_looking_or_malformed_values_are_rejected(self):
        bad = [("市区町村コード", "131016"), ("宛名番号", "123456789123456"), ("受付番号", "170401000000010"),
               ("操作者ID", "123456"), ("手続コード", "0090000200110025b150795-b42e-431c-bbb1-13f66060cb9a001"),
               ("最新フラグ", "2"), ("削除フラグ", "1"), ("形式審査年月日", "2024/10/15"), ("操作時刻", "9:00"),
               ("手続名称", "児童扶養手当の認定請求")]
        for key, value in bad:
            doc = copy.deepcopy(self.good)
            doc["shinsei"][key] = value
            self.assertNotEqual(self.errors(doc), [], f"{key}={value!r} must be rejected")

    def test_shape_is_closed(self):
        for mutate in (lambda d: d["shinsei"].pop("受付番号"), lambda d: d["shinsei"].pop("形式審査年月日"),
                       lambda d: d["shinsei"].update({"申請者氏名": "x"}), lambda d: d.update({"as_of": "2024-10-15"}),
                       lambda d: d.pop("application"), lambda d: d["application"].pop("submitted"),
                       lambda d: d["application"].update({"submitted": "ninteiseikyusho"})):
            doc = copy.deepcopy(self.good)
            mutate(doc)
            self.assertNotEqual(self.errors(doc), [])

    def test_intake_boolean_shapes_are_checked(self):
        for mutate in (lambda d: d['application'].update({'submitted': {'ninteiseikyusho': True}}),
                       lambda d: d['application']['household']['claimant'].pop('employee'),
                       lambda d: d['application']['household']['claimant'].update({'employee': 'false'}),
                       lambda d: d['application']['household']['claimant'].pop('jan1_resident_here'),
                       lambda d: d['application']['household']['claimant'].update({'jan1_resident_here': {'2024': 'false'}}),
                       lambda d: d['application']['household']['children'][0].update({'supported': 'false'}),
                       lambda d: d['application']['household']['children'][0].update({'in_care': 'false'})):
            doc = copy.deepcopy(self.good)
            mutate(doc)
            with self.subTest(application=doc['application']):
                self.assertNotEqual(self.errors(doc), [])

    def test_response_status_pairs(self):
        ok = {"status": "hold", "missing": ["kakuninsho"], "shinsei_status": "要再申請", "jichitai_comment": "x"}
        self.assertEqual(self.errors(ok, "response"), [])
        for patch in ({"shinsei_status": "完了"}, {"status": "accept"}, {"missing": []}, {"shinsei_status": "却下"},
                      {"shinsei_status": "処理中"}, {"missing": ["passport"]}):
            self.assertNotEqual(self.errors({**ok, **patch}, "response"), [], patch)
        done = {"status": "accept", "missing": [], "shinsei_status": "完了", "jichitai_comment": ""}
        self.assertEqual(self.errors(done, "response"), [])
        self.assertNotEqual(self.errors({**done, "jichitai_comment": "x"}, "response"), [])

    def test_statuses_come_from_the_workbook(self):
        official = [s["status"] for s in load(SPEC / "shinsei_kanri.json")["statuses"]]
        used = self.schema["$defs"]["response"]["properties"]["shinsei_status"]["enum"]
        self.assertEqual(used, ["完了", "要再申請"])
        self.assertTrue(set(used) <= set(official))


class Applications(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from make_applications import shinsei_result, validate  # noqa: E402
        cls.validate, cls.shinsei_result = staticmethod(validate), staticmethod(shinsei_result)
        cls.schema, cls.fx = load(SCHEMA_PATH), fixtures()

    def test_one_file_per_intake_case(self):
        self.assertEqual(list(self.fx), [c["id"] for c in INTAKE_CASES])
        self.assertEqual(len(self.fx), 20)

    def test_each_validates_and_matches_the_oracle(self):
        for c in INTAKE_CASES:
            f = self.fx[c["id"]]
            self.assertEqual(self.validate(f["request"], self.schema), [], c["id"])
            self.assertEqual(self.validate(f["expected"], self.schema, "response"), [], c["id"])
            self.assertEqual(f["request"]["application"], c["application"], "application shape must be unchanged")
            self.assertEqual(f["request"]["shinsei"]["形式審査年月日"], c["as_of"])
            got = check_application(c["application"], c["as_of"])                # recomputed, not read back
            self.assertEqual(got, c["expected"], c["id"])
            self.assertEqual({k: f["expected"][k] for k in ("status", "missing")}, got, c["id"])
            mapped = {"完了": "accept", "要再申請": "hold"}[f["expected"]["shinsei_status"]]
            self.assertEqual(mapped, got["status"], c["id"])
            for t in got["missing"]:
                self.assertIn(t, f["expected"]["jichitai_comment"], c["id"])
            self.assertEqual(f["expected"], {**got, **self.shinsei_result(got, c["as_of"])}, c["id"])

    def test_i02_hold_case(self):
        e = self.fx["I02"]["expected"]
        self.assertEqual(e, {"status": "hold", "missing": ["health_insurance_proof"], "shinsei_status": "要再申請",
                             "jichitai_comment": "不備書類種別: health_insurance_proof（健康保険証利用登録がされたマイナンバー"
                                                 "カード、健康保険の資格証明書、年金加入証明書の写しなど）"})
        sh = self.fx["I02"]["request"]["shinsei"]
        self.assertEqual((sh["市区町村コード"], sh["操作者ID"]), ("999999", "SYN-OP-01"))
        self.assertTrue(sh["宛名番号"].startswith("SYN") and sh["受付番号"].startswith("SYN"))
        self.assertEqual(sh["手続名称"], "児童手当等の受給資格及び児童手当の額についての認定請求")

    def test_synthetic_only(self):
        """No workbook sample value except the two procedure names reaches a fixture (131016 is a real city code)."""
        items = load(SPEC / "shinsei_kanri.json")["items"]
        ids = {x["name"]: x["sample"] for x in items if x["type"] == "X" and x["name"] not in ("最新フラグ", "削除フラグ")}
        self.assertEqual(ids["市区町村コード"], "131016")
        long_ids = {v for v in ids.values() if len(v) >= 6}
        for k, f in self.fx.items():
            sh = f["request"]["shinsei"]
            for name, sample in ids.items():
                self.assertNotEqual(sh.get(name), sample, f"{k} {name}")
            blob = json.dumps(f, ensure_ascii=False)
            for v in long_ids:
                self.assertNotIn(v, blob, k)
            self.assertNotIn("指定都市_行政区等コード", sh, k)   # 999999 is not a 指定都市


class ContractDoc(unittest.TestCase):
    def test_contract_states_scope_and_choices(self):
        t = CONTRACT.read_text(encoding="utf-8")
        for needle in ("data/spec/shinsei_envelope.schema.json", "data/fixtures/applications/", "modelling choice",
                       "却下", "取下げ", "out of scope", "0270203", "0270204", "0270396", "0290008", "0290011",
                       "999999", "SYN-OP-01", "Synthetic", "tools/make_applications.py"):
            self.assertIn(needle, t)
        for x in load(SPEC / "shinsei_kanri.json")["items"]:                 # the reading-aid table cannot drift
            self.assertIn(f"| `{x['id']}` | {x['name']} | {x['type_raw']} | {x['length']} | {x['output_condition']} |", t)


class FactoryNote(unittest.TestCase):
    """Only 027-1.1 (the work item with 0270203 and the 返戻・保留 notice) gets the contract note; the rule is unchanged."""

    def check(self, doc, keys_with_note):
        self.assertEqual(hashlib.sha256(doc["citation_rule"].encode("utf-8")).hexdigest(), CITATION_RULE_SHA256)
        noted = [w["key"] for w in doc["work_items"] if "contract" in w]
        self.assertEqual(noted, keys_with_note)
        w = next(w for w in doc["work_items"] if w["key"] == "027-1.1")
        self.assertIn("0270203", [e["id"] for e in w["ids"]])
        c = w["contract"]
        self.assertEqual((c["doc"], c["schema"], c["samples"]),
                         ("docs/contracts/SHINSEI-ENVELOPE.md", "data/spec/shinsei_envelope.schema.json",
                          "data/fixtures/applications/"))
        for p in (c["doc"], c["schema"], c["samples"]):
            self.assertTrue((ROOT / p).exists(), p)
        self.assertIn("docs/contracts/SHINSEI-ENVELOPE.md", w["issue"]["description"])
        for other in doc["work_items"]:
            if other["key"] != "027-1.1":
                self.assertNotIn("SHINSEI-ENVELOPE", other["issue"]["description"])

    def test_plan(self):
        self.check(load(ROOT / "factory" / "plan.json"), ["027-1.1"])

    def test_revise(self):
        self.check(load(ROOT / "factory" / "revise_v1.1_v2.0.json"), ["027-1.1"])


if __name__ == "__main__":
    unittest.main()
