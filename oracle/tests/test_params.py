import _support  # noqa: F401  (sys.path + no-network guard)
import json
import re
import unittest
from datetime import date

from oracle.jidouteate import PARAMS_PATH, load_params

try:
    from app.contracts import validate_law_params  # TK-1; on main once NVM-298 merges
except ImportError:  # pragma: no cover
    validate_law_params = None

SLICE = _support.ROOT / "data" / "spec" / "slice.json"
ISSUE_PARAMS = ("amount_by_age_and_order", "eligible_child_age_cap", "third_child_sibling_rule", "income_limit",
                "payment_months", "required_documents")
CITED_HOSTS = ("https://laws.e-gov.go.jp/", "https://www.cfa.go.jp/",
               "https://web.archive.org/web/20231204125125/https://www.cfa.go.jp/")


class TestLawParams(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.p = load_params()

    def entries(self):
        for name, es in self.p.items():
            if name == "schema_version":
                continue
            for e in es:
                yield name, e

    def test_shape_matches_architecture_contract(self):
        self.assertEqual(self.p.get("schema_version"), 1)
        for name, e in self.entries():
            self.assertRegex(name, r"^[a-z][a-z0-9_]*$")
            for k in ("effective_from", "value", "source_url", "quote"):
                self.assertIn(k, e, f"{name} missing {k}")
            date.fromisoformat(e["effective_from"])
        for name, es in self.p.items():
            if name != "schema_version":
                froms = [e["effective_from"] for e in es]
                self.assertEqual(froms, sorted(set(froms)), f"{name}: not strictly ascending")

    @unittest.skipUnless(validate_law_params, "app.contracts (TK-1) not importable on this branch")
    def test_tk1_validator_accepts(self):
        validate_law_params(self.p)

    def test_every_entry_is_cited_from_a_primary_source(self):
        for name, e in self.entries():
            self.assertTrue(e["source_url"].startswith(CITED_HOSTS), f"{name}: {e['source_url']}")
            self.assertGreater(len(e["quote"]), 0)
            self.assertNotEqual(e["quote"], "UNVERIFIED", f"{name} is UNVERIFIED")
            for extra in e.get("also", []):
                self.assertTrue(extra["source_url"].startswith(CITED_HOSTS))
                self.assertTrue(extra["quote"])

    def test_issue_params_present_and_straddle_the_reform(self):
        for name in ISSUE_PARAMS:
            froms = [e["effective_from"] for e in self.p[name]]
            self.assertIn("2024-10-01", froms, name)
            self.assertTrue(any(f < "2024-10-01" for f in froms), f"{name} has no pre-reform entry")

    def test_quoted_numbers_match_values(self):
        """The yen amounts in each value appear in its own quote (kanji or arabic), so a value can't drift."""
        kanji = {15000: "一万五千円", 10000: "一万円", 30000: "三万円", 5000: "五千円",
                 6220000: "六百二十二万円", 8580000: "八百五十八万円", 380000: "三十八万円", 440000: "四十四万円"}
        def check(entry, amounts):
            text = entry["quote"] + "".join(a["quote"] for a in entry.get("also", []))
            for a in amounts:
                self.assertTrue(kanji[a] in text or f"{a:,}円" in text, f"{a} not in quote of {entry['effective_from']}")
        pre, post = self.p["amount_by_age_and_order"]
        check(pre, [15000, 10000])
        check(post, [15000, 10000, 30000])
        check(self.p["income_limit"][0], [6220000, 380000, 440000])
        check(self.p["income_upper_limit"][0], [8580000, 380000, 440000])
        check(self.p["tokurei_kyufu"][0], [5000])
        self.assertIn("二月、六月及び十月", self.p["payment_months"][0]["quote"])
        self.assertIn("二月、四月、六月、八月、十月及び十二月", self.p["payment_months"][1]["quote"])
        self.assertIn("二十二歳", self.p["third_child_sibling_age_cap"][0]["quote"])

    def test_income_limit_abolished_after_reform(self):
        for name in ("income_limit", "income_upper_limit", "tokurei_kyufu"):
            self.assertIsNotNone(self.p[name][0]["value"])
            self.assertIsNone(self.p[name][-1]["value"], name)
            self.assertEqual(self.p[name][-1]["effective_from"], "2024-10-01")

    def test_kakuninsho_only_after_reform(self):
        pre, post = self.p["required_documents"]
        self.assertNotIn("kakuninsho", [d["type"] for d in pre["value"]])
        self.assertNotIn("確認書", pre["quote"])
        k = [d for d in post["value"] if d["type"] == "kakuninsho"]
        self.assertEqual(len(k), 1)
        self.assertEqual(k[0]["label_ja"], "監護相当・生計費の負担についての確認書")
        self.assertIn(k[0]["label_ja"], post["quote"])
        for d in pre["value"] + post["value"]:
            if d["type"] != "ninteiseikyusho":
                self.assertIn(d["label_ja"], (pre if d in pre["value"] else post)["quote"])

    def test_each_param_maps_to_slice_ids(self):
        slice_ids = {it["id"] for it in json.loads(SLICE.read_text(encoding="utf-8"))["items"]}
        for name, e in self.entries():
            self.assertTrue(e.get("ids"), f"{name} has no 機能ID mapping")
            for i in e["ids"]:
                self.assertRegex(i, r"^0270\d{3}$")
                self.assertIn(i, slice_ids, f"{name} -> {i} not in slice")

    def test_slice_law_params_all_defined_here(self):
        """Every param name the slice (board mapping) attaches to an ID exists in the params file."""
        items = json.loads(SLICE.read_text(encoding="utf-8"))["items"]
        for it in items:
            for name in it["law_params"]:
                self.assertIn(name, self.p, f"slice {it['id']} needs {name}")
                ids = {i for e in self.p[name] for i in e["ids"]}
                self.assertIn(it["id"], ids, f"{name} entries don't list {it['id']}")

    def test_no_pii_shapes_in_params(self):
        raw = PARAMS_PATH.read_text(encoding="utf-8")
        self.assertIsNone(re.search(r"\b\d{4}[- ]?\d{4}[- ]?\d{4}\b", raw), "12-digit number (My Number shape)")


if __name__ == "__main__":
    unittest.main()
