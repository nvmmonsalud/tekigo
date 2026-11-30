"""Pins the spec extraction + diff against the committed official workbooks.

Run: python3 -m unittest tools/test_tools.py   (from the repo root, no network)

The committed `data/spec/*.json` is the contract every lane reads, so the diff pins run from it with stdlib only.
Re-extraction from the xlsx needs openpyxl, which lives in the user site (~/Library/Python/…); under the lanes'
empty-HOME rule it is absent, so those tests skip instead of failing.
"""
import json, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
from diff_spec import diff  # noqa: E402

try:
    from extract_spec import extract  # noqa: E402
    HAVE_OPENPYXL = True
except ImportError:
    HAVE_OPENPYXL = False

RAW, SPEC = ROOT / "data" / "raw", ROOT / "data" / "spec"


def load(ver):
    return json.loads((SPEC / f"{ver}.json").read_text(encoding="utf-8"))


class CommittedSpecPins(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.v11, cls.v20 = load("v1.1"), load("v2.0")

    def test_counts(self):
        self.assertEqual((self.v11["count"], self.v20["count"]), (386, 406))

    def test_diff_v11_v20(self):
        s = diff(self.v11, self.v20)["summary"]
        self.assertEqual((s["added"], s["removed"], s["renumbered"], s["text_changed"], s["class_changed"]),
                         (65, 45, 37, 53, 12))

    def test_unchanged_text_but_law_changed(self):
        a = {r["id"]: r for r in self.v11["requirements"]}["0270201"]
        b = {r["id"]: r for r in self.v20["requirements"]}["0270201"]
        self.assertEqual(a["text"], b["text"])  # STALE must come from law params, not from the text diff

    def test_classes_normalized(self):
        marks = {m for r in self.v11["requirements"] + self.v20["requirements"] for m in r["class"].values()}
        self.assertFalse([m for m in marks if m.startswith("raw:")], marks)

    def test_forbidden_id(self):
        self.assertEqual([r["id"] for r in self.v20["requirements"] if r["class"]["general"] == "forbidden"], ["0270063"])

    def test_source_hashes_match_raw(self):
        sums = dict(reversed(l.split()) for l in (RAW / "SHA256SUMS").read_text().splitlines())
        for ver, f in (("v1.1", "jidouteate_kinou_v1.1.xlsx"), ("v2.0", "jidouteate_kinou_v2.0.xlsx")):
            self.assertEqual(load(ver)["source"]["sha256"], sums[f])

    def test_cli_roundtrip(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "d.json"
            subprocess.run([sys.executable, str(ROOT / "tools" / "diff_spec.py"), str(SPEC / "v1.1.json"),
                            str(SPEC / "v2.0.json"), "--out", str(out)], check=True, capture_output=True)
            self.assertEqual(json.loads(out.read_text())["summary"]["added"], 65)


class SlicePins(unittest.TestCase):
    """The Dec 5 demo slice (intake checker) is regenerated, never hand-edited."""

    def test_committed_slice_matches_generator(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "make_slice.py"), "--check"], capture_output=True)
        self.assertEqual(r.returncode, 0, "data/spec/slice.json is stale: run python3 tools/make_slice.py")

    def test_slice_shape(self):
        s = json.loads((SPEC / "slice.json").read_text(encoding="utf-8"))
        self.assertEqual((s["count"], s["counts"]), (71, {"build": 63, "forbidden": 1, "audit": 7}))
        by = {x["id"]: x for x in s["items"]}
        for i in ("0270199", "0270201", "0270203", "0270217", "0270396", "0270410"):
            self.assertEqual(by[i]["role"], "build", i)
        self.assertEqual(by["0270063"]["role"], "forbidden")
        self.assertEqual(by["0270410"]["law_params"], ["required_documents", "third_child_sibling_rule"])
        self.assertEqual(by["0270284"]["law_params"], ["income_limit", "income_upper_limit"])  # TK-2: 上限 is its own param
        self.assertEqual(by["0270396"]["diff"], "added")  # the 返戻・保留 notice is new in v2.0


@unittest.skipUnless(HAVE_OPENPYXL, "openpyxl not importable (expected under an empty HOME)")
class ReExtractionPins(unittest.TestCase):
    def test_committed_json_matches_regeneration(self):
        for ver, f in (("v1.0", "jidouteate_kinou_v1.0.xlsx"), ("v1.1", "jidouteate_kinou_v1.1.xlsx"),
                       ("v2.0", "jidouteate_kinou_v2.0.xlsx")):
            self.assertEqual(load(ver), json.loads(json.dumps(extract(RAW / f, ver), ensure_ascii=False)))


if __name__ == "__main__":
    unittest.main()
