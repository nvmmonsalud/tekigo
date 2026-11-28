"""Pins the spec extraction + diff against the committed official workbooks.

Run: python3 -m unittest tools/test_tools.py   (from the repo root; needs openpyxl, no network)
"""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from extract_spec import extract  # noqa: E402
from diff_spec import diff  # noqa: E402

RAW = ROOT / "data" / "raw"


class SpecPins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v11 = extract(RAW / "jidouteate_kinou_v1.1.xlsx", "v1.1")
        cls.v20 = extract(RAW / "jidouteate_kinou_v2.0.xlsx", "v2.0")

    def test_counts(self):
        self.assertEqual(self.v11["count"], 386)
        self.assertEqual(self.v20["count"], 406)

    def test_diff_v11_v20(self):
        s = diff(self.v11, self.v20)["summary"]
        self.assertEqual((s["added"], s["removed"], s["renumbered"], s["text_changed"], s["class_changed"]),
                         (65, 45, 37, 53, 12))

    def test_unchanged_text_but_law_changed(self):
        a = {r["id"]: r for r in self.v11["requirements"]}["0270201"]
        b = {r["id"]: r for r in self.v20["requirements"]}["0270201"]
        self.assertEqual(a["text"], b["text"])  # the reason STALE must come from law params, not the text diff

    def test_classes_normalized(self):
        marks = {m for r in self.v11["requirements"] + self.v20["requirements"] for m in r["class"].values()}
        self.assertFalse([m for m in marks if m.startswith("raw:")], marks)

    def test_forbidden_id(self):
        forb = [r["id"] for r in self.v20["requirements"] if r["class"]["general"] == "forbidden"]
        self.assertEqual(forb, ["0270063"])

    def test_committed_json_matches_regeneration(self):
        for ver, f in (("v1.1", "jidouteate_kinou_v1.1.xlsx"), ("v2.0", "jidouteate_kinou_v2.0.xlsx")):
            committed = json.loads((ROOT / "data" / "spec" / f"{ver}.json").read_text())
            self.assertEqual(committed, json.loads(json.dumps(extract(RAW / f, ver), ensure_ascii=False)))

    def test_cli_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "d.json"
            subprocess.run([sys.executable, str(ROOT / "tools" / "diff_spec.py"), str(ROOT / "data/spec/v1.1.json"),
                            str(ROOT / "data/spec/v2.0.json"), "--out", str(out)], check=True, capture_output=True)
            self.assertEqual(json.loads(out.read_text())["summary"]["added"], 65)


if __name__ == "__main__":
    unittest.main()
