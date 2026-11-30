"""Pins the spec extraction + diff against the committed official workbooks.

Run: python3 -m unittest tools/test_tools.py   (from the repo root, no network)

The committed `data/spec/*.json` is the contract every lane reads, so the diff pins run from it with stdlib only.
Re-extraction from the xlsx needs openpyxl, which lives in the user site (~/Library/Python/…); under the lanes'
empty-HOME rule it is absent, so those tests skip instead of failing.
"""
import hashlib, json, subprocess, sys, tempfile, unittest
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


class CommonSpecPins(unittest.TestCase):
    """TK-2c: 共通機能 029 申請管理 (機能要件 第2.8版 + 項目定義書 第1.3版), extracted stdlib-only by tools/extract_common.py."""

    WORKBOOKS = ("kyoutsuu_kinou_v2.8.xlsx", "shinsei_kanri_koumoku_v1.3.xlsx")

    @classmethod
    def setUpClass(cls):
        cls.doc = json.loads((SPEC / "shinsei_kanri.json").read_text(encoding="utf-8"))

    def test_committed_json_matches_generator(self):
        r = subprocess.run([sys.executable, str(ROOT / "tools" / "extract_common.py"), "--check"], capture_output=True)
        self.assertEqual(r.returncode, 0, "data/spec/shinsei_kanri.json is stale: run python3 tools/extract_common.py")

    def test_in_process_regeneration(self):
        from extract_common import extract  # noqa: E402  (stdlib only: never skips)
        self.assertEqual(self.doc, json.loads(json.dumps(extract(), ensure_ascii=False)))

    def test_counts(self):
        d = self.doc
        self.assertEqual((len(d["functions"]), len(d["items"]), len(d["statuses"])), (30, 14, 5))
        self.assertEqual(d["counts"], {"functions": 30, "items": 14, "statuses": 5})

    def test_function_ids_class_and_date(self):
        f = self.doc["functions"]
        self.assertEqual([x["id"] for x in f], [f"02900{n:02d}" for n in range(1, 31)])
        self.assertEqual({x["implementation"] for x in f}, {"実装必須機能"})
        self.assertEqual({x["conformance_date"] for x in f}, {"2026-04-01"})  # Excel serial 46113
        self.assertEqual({x["id"]: x["middle"] for x in f}["0290008"], "1.3 審査結果登録")
        self.assertEqual({x["id"]: x["name"] for x in f}["0290011"], "審査結果連携")

    def test_item_definitions(self):
        it = self.doc["items"]
        self.assertEqual([x["id"] for x in it], [f"029-{n:05d}" for n in range(1, 15)])
        self.assertEqual([x["name"] for x in it], [
            "市区町村コード", "受付番号", "最新フラグ", "手続コード", "手続名称", "手続名称通称", "宛名番号",
            "指定都市_行政区等コード", "形式審査年月日", "形式審査時刻", "削除フラグ", "操作者ID", "操作年月日", "操作時刻"])
        by = {x["name"]: x for x in it}
        self.assertEqual((by["受付番号"]["type"], by["受付番号"]["length"], by["受付番号"]["required"]), ("X", 15, True))
        self.assertEqual((by["手続名称"]["type"], by["手続名称"]["type_raw"], by["手続名称"]["length"]), ("N", "Ｎ", 80))
        self.assertEqual((by["形式審査年月日"]["type"], by["形式審査年月日"]["required"]), ("DATE", False))
        self.assertEqual(sorted(x["name"] for x in it if x["required"]), sorted([
            "市区町村コード", "受付番号", "最新フラグ", "手続コード", "手続名称", "削除フラグ", "操作者ID", "操作年月日",
            "操作時刻"]))

    def test_statuses_quoted_from_0290008(self):
        st = self.doc["statuses"]
        self.assertEqual([s["status"] for s in st], ["処理中", "要再申請", "完了", "却下", "取下げ"])
        text = {x["id"]: x["text"] for x in self.doc["functions"]}["0290008"]
        for s in st:
            self.assertEqual(s["source_id"], "0290008")
            self.assertEqual(s["quote"], f"「{s['status']}」")
            self.assertIn(s["quote"], text)

    def test_three_verbatim_texts(self):
        t = {x["id"]: x["text"] for x in self.doc["functions"]}
        self.assertEqual(t["0290001"], "・マイナポータルから申請ZIPファイルをダウンロードできること。")
        self.assertEqual(t["0290008"], "・個別申請データを表示し、ステータスの更新（「処理中」、「要再申請」、「完了」、「却下」、"
                                       "「取下げ」）、形式審査結果（形式審査年月日、形式審査時刻）の登録、申請者への連絡事項を"
                                       "自治体コメントとして入力できること。")
        self.assertEqual(t["0290011"], "・申請者に通知が必要な申請ステータスが変更された際、マイナポータルに申請処理状況データとして、"
                                       "申請ステータスおよび自治体コメントを連携できること。")

    def test_sources_match_raw_and_ledger(self):
        sums = dict(reversed(l.split()) for l in (RAW / "SHA256SUMS").read_text().splitlines() if l.strip())
        src = self.doc["sources"]
        self.assertEqual([s["file"] for s in src], list(self.WORKBOOKS))
        for s in src:
            self.assertEqual(s["sha256"], sums[s["file"]])
            self.assertEqual(hashlib.sha256((RAW / s["file"]).read_bytes()).hexdigest(), s["sha256"])
        self.assertEqual((src[0]["version"], src[0]["revised"]), ("第2.8版", "2026-09-30"))   # 改定履歴シート
        self.assertEqual(src[1]["version"], "第1.3版")
        ledger = (ROOT / "data" / "SOURCES.md").read_text(encoding="utf-8")
        for needle in ("https://www.digital.go.jp/policies/local_governments/common-feature-specification",
                       "20260930_policies_local_governments_common_05.xlsx",
                       "20260930_policies_local_governments_common_06.xlsx", *self.WORKBOOKS):
            self.assertIn(needle, ledger)

    def test_struck_cells_are_refused(self):
        """The v1.1 lesson (CLAIMS.md: 3 dead rows): a struck-through cell must stop extraction, not be read as live."""
        from extract_common import ExtractError, read_sheet  # noqa: E402
        with tempfile.TemporaryDirectory() as t:
            p = Path(t) / "struck.xlsx"
            tiny_xlsx(p, strike=True)
            with self.assertRaises(ExtractError):
                read_sheet(p, "S", refuse_struck=True)
            tiny_xlsx(p, strike=False)
            self.assertEqual(read_sheet(p, "S", refuse_struck=True)[1], {"A": "0290001", "B": "live"})


def tiny_xlsx(path, strike):
    """A two-cell workbook (sheet "S"): A1 plain, B1 a rich-text run, struck through or not."""
    import zipfile
    m = 'xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"'
    r = 'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"'
    rpr = "<rPr><strike/></rPr>" if strike else "<rPr><b/></rPr>"
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("xl/workbook.xml", f'<workbook {m} {r}><sheets><sheet name="S" sheetId="1" r:id="rId1"/></sheets></workbook>')
        z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/'
                   'relationships"><Relationship Id="rId1" Target="worksheets/sheet1.xml" Type="x"/></Relationships>')
        z.writestr("xl/sharedStrings.xml", f'<sst {m}><si><t>0290001</t></si><si><r>{rpr}<t>live</t></r></si></sst>')
        z.writestr("xl/styles.xml", f'<styleSheet {m}><fonts><font/></fonts><cellXfs><xf fontId="0"/></cellXfs></styleSheet>')
        z.writestr("xl/worksheets/sheet1.xml", f'<worksheet {m}><sheetData><row r="1"><c r="A1" t="s"><v>0</v></c>'
                   '<c r="B1" t="s"><v>1</v></c></row></sheetData></worksheet>')


@unittest.skipUnless(HAVE_OPENPYXL, "openpyxl not importable (expected under an empty HOME)")
class ReExtractionPins(unittest.TestCase):
    def test_committed_json_matches_regeneration(self):
        for ver, f in (("v1.0", "jidouteate_kinou_v1.0.xlsx"), ("v1.1", "jidouteate_kinou_v1.1.xlsx"),
                       ("v2.0", "jidouteate_kinou_v2.0.xlsx")):
            self.assertEqual(load(ver), json.loads(json.dumps(extract(RAW / f, ver), ensure_ascii=False)))


if __name__ == "__main__":
    unittest.main()
