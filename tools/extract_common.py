#!/usr/bin/env python3
"""Extract 共通機能 029 申請管理 from the two official デジタル庁 workbooks into data/spec/shinsei_kanri.json (TK-2c).

Run: python3 tools/extract_common.py            (writes data/spec/shinsei_kanri.json)
     python3 tools/extract_common.py --check    (exit 1 if the committed JSON differs from a fresh extraction)

Inputs (data/raw/, checksums in data/raw/SHA256SUMS, provenance in data/SOURCES.md):
  kyoutsuu_kinou_v2.8.xlsx          共通機能 機能要件 第2.8版, sheet 共通機能 -> the 029 申請管理 機能IDs
  shinsei_kanri_koumoku_v1.3.xlsx   申請管理 項目定義書 第1.3版, sheet 項目定義書（申請管理） -> the 14 data items

Output: (a) every 029 機能ID (id, 中項目, 機能名称, text, 実装区分, 適合基準日 as ISO), (b) every 029 data item (id, name,
type, length, required), (c) the statuses quoted from 0290008's own text (never typed here).

Stdlib only (zipfile + xml.etree; no openpyxl), deterministic (no timestamps), offline, no model. A workbook is
parsed only after its SHA256 matches SHA256SUMS. A struck-through cell in an extracted row stops the run: in the
児童手当 v1.1 workbook three struck rows were once read as live requirements (CLAIMS.md).
"""
import argparse, datetime, hashlib, json, re, sys, unicodedata, zipfile
from pathlib import Path
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "data" / "spec" / "shinsei_kanri.json"
KINOU = RAW / "kyoutsuu_kinou_v2.8.xlsx"
KOUMOKU = RAW / "shinsei_kanri_koumoku_v1.3.xlsx"
AREA = "029"
STATUS_SOURCE = "0290008"

M = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


class ExtractError(ValueError):
    """The workbook does not look like the one this extractor was written for. Never guess past it."""


def _need(cond, msg):
    if not cond:
        raise ExtractError(msg)


# ------------------------------------------------------------------------------------------------ xlsx reader
def _struck(rpr):
    s = rpr.find(M + "strike") if rpr is not None else None
    return s is not None and s.attrib.get("val", "1") not in ("0", "false")


def _text(si):
    """Visible text of a shared/inline string: plain <t> and rich runs <r><t>; phonetic guides (<rPh>) are skipped."""
    out, struck = [], False
    for el in si:
        if el.tag == M + "t":
            out.append(el.text or "")
        elif el.tag == M + "r":
            t = el.find(M + "t")
            out.append((t.text or "") if t is not None else "")
            struck = struck or _struck(el.find(M + "rPr"))
    return "".join(out), struck


def read_sheet(path, sheet, refuse_struck=False, check_row=None):
    """{row number: {column letter: str}} for one sheet (empty cells dropped).

    With refuse_struck, a struck-through non-empty cell (cell font or a rich-text run) raises ExtractError, in every
    row or only in rows where check_row(row number, cells) is true."""
    with zipfile.ZipFile(path) as z:
        names = set(z.namelist())
        strings = []
        if "xl/sharedStrings.xml" in names:
            strings = [_text(si) for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(M + "si")]
        struck_xf = set()
        if "xl/styles.xml" in names:
            st = ET.fromstring(z.read("xl/styles.xml"))
            fonts, xfs = st.find(M + "fonts"), st.find(M + "cellXfs")
            struck_fonts = {i for i, f in enumerate(fonts if fonts is not None else []) if _struck(f)}
            struck_xf = {i for i, x in enumerate(xfs if xfs is not None else [])
                         if int(x.attrib.get("fontId", "0")) in struck_fonts}
        wb = ET.fromstring(z.read("xl/workbook.xml"))
        rid = [s.attrib[REL + "id"] for s in wb.iter(M + "sheet") if s.attrib.get("name") == sheet]
        _need(len(rid) == 1, f"{Path(path).name}: sheet {sheet!r} not found exactly once")
        rels = {r.attrib["Id"]: r.attrib["Target"] for r in ET.fromstring(z.read("xl/_rels/workbook.xml.rels"))}
        target = rels[rid[0]].lstrip("/")
        target = target if target.startswith("xl/") else "xl/" + target
        rows, struck_cells = {}, {}
        for row in ET.fromstring(z.read(target)).iter(M + "row"):
            n, cells = int(row.attrib["r"]), {}
            for c in row.iter(M + "c"):
                col = re.match(r"[A-Z]+", c.attrib["r"]).group()
                kind, v, struck = c.attrib.get("t"), c.find(M + "v"), int(c.attrib.get("s", "0")) in struck_xf
                if kind == "s":
                    val, run_struck = strings[int(v.text)]
                    struck = struck or run_struck
                elif kind == "inlineStr":
                    val, run_struck = _text(c.find(M + "is"))
                    struck = struck or run_struck
                else:
                    val = v.text if v is not None else None
                if val not in (None, ""):
                    cells[col] = val
                    if struck:
                        struck_cells.setdefault(n, []).append(col)
            if cells:
                rows[n] = cells
    if refuse_struck:
        bad = [f"{col}{n}" for n, cols in sorted(struck_cells.items())
               if check_row is None or check_row(n, rows[n]) for col in cols]
        _need(not bad, f"{Path(path).name} [{sheet}]: struck-through cells in extracted rows: {bad}")
    return rows


def excel_date(v, where):
    _need(isinstance(v, str) and re.fullmatch(r"\d{5}", v or ""), f"{where}: expected an Excel date serial, got {v!r}")
    return (datetime.date(1899, 12, 30) + datetime.timedelta(days=int(v))).isoformat()


def header(rows, must, where):
    """(row number, {header text without whitespace: column letter}) of the first row containing `must`."""
    for n in sorted(rows)[:12]:
        cols = {re.sub(r"\s+", "", v): c for c, v in rows[n].items()}
        if must in cols:
            return n, cols
    raise ExtractError(f"{where}: no header row with {must!r}")


def col(cols, prefix, where):
    hits = [c for h, c in cols.items() if h.startswith(prefix)]
    _need(len(hits) == 1, f"{where}: header {prefix!r} found {len(hits)} times")
    return hits[0]


def verified(path):
    """SHA256 of a raw workbook, after checking it is the one SHA256SUMS lists (parse nothing unpinned)."""
    sums = dict(reversed(l.split()) for l in (RAW / "SHA256SUMS").read_text(encoding="utf-8").splitlines() if l.strip())
    digest = hashlib.sha256(Path(path).read_bytes()).hexdigest()
    _need(sums.get(Path(path).name) == digest, f"{Path(path).name}: sha256 {digest} is not the one in SHA256SUMS")
    return digest


def version_of(title, where):
    m = re.search(r"【(第\d+\.\d+版)】", title or "")
    _need(m, f"{where}: no 【第N.N版】 in the title {title!r}")
    return m.group(1)


# ------------------------------------------------------------------------------------------------ 機能要件
def functions(path=KINOU, sheet="共通機能"):
    where = f"{Path(path).name} [{sheet}]"
    is_area = lambda n, cells: any(re.fullmatch(AREA + r"\d{4}", v) for v in cells.values())  # noqa: E731
    rows = read_sheet(path, sheet, refuse_struck=True, check_row=is_area)
    h, cols = header(rows, "機能ID", where)
    c = {k: col(cols, k, where) for k in ("大項目", "中項目", "小項目", "機能名称", "改定種別", "機能ID", "機能要件",
                                          "実装区分", "適合基準日")}
    out = []
    for n in sorted(rows):
        r = rows[n]
        fid = r.get(c["機能ID"], "").strip()
        if n <= h or not fid.startswith(AREA):
            continue
        _need(re.fullmatch(AREA + r"\d{4}", fid), f"{where} row {n}: bad 機能ID {fid!r}")
        _need(r.get(c["大項目"], "").startswith(AREA + " "), f"{where} row {n}: 大項目 is not area {AREA}")
        out.append({"id": fid, "major": r[c["大項目"]].strip(), "middle": r.get(c["中項目"], "").strip() or None,
                    "minor": r.get(c["小項目"], "").strip() or None, "name": r.get(c["機能名称"], "").strip() or None,
                    "revision_kind": r.get(c["改定種別"], "").strip() or None, "text": r[c["機能要件"]].strip(),
                    "implementation": r[c["実装区分"]].strip(),
                    "conformance_date": excel_date(r.get(c["適合基準日"]), f"{where} row {n}"), "source_row": n})
    ids = [f["id"] for f in out]
    _need(ids and len(ids) == len(set(ids)), f"{where}: no {AREA} rows, or duplicate 機能IDs")
    title = rows[min(rows)].get("A", "") + " " + rows[sorted(rows)[1]].get("A", "")
    version = version_of(title, where)
    hist = read_sheet(path, "改定履歴シート")
    revised = [excel_date(r.get("B"), f"改定履歴シート row {n}") for n, r in sorted(hist.items()) if r.get("A") == version]
    _need(len(revised) == 1, f"改定履歴シート: {version} listed {len(revised)} times")
    source = {"file": Path(path).name, "sha256": verified(path), "sheet": sheet, "title": title.strip(),
              "version": version, "revised": revised[0], "revised_from": "改定履歴シート 改定日"}
    return out, source


# ------------------------------------------------------------------------------------------------ 項目定義書
REQUIRED = {"必須": True, "任意": False}


def items(path=KOUMOKU, sheet="項目定義書（申請管理）"):
    where = f"{Path(path).name} [{sheet}]"
    is_item = lambda n, cells: any(v == AREA for v in cells.values())  # noqa: E731
    rows = read_sheet(path, sheet, refuse_struck=True, check_row=is_item)
    h, cols = header(rows, "データ項目ID", where)
    idc = col(cols, "データ項目ID", where)
    idc2 = chr(ord(idc) + 1)                                   # the ID header spans two columns: group + item number
    c = {k: col(cols, k, where) for k in ("データ型", "桁数", "データ出力条件", "項目定義", "標準仕様書関連箇所",
                                          "サンプル値", "実装類型")}
    _need("データ項目" in cols, f"{where}: no データ項目 header")
    c["データ項目"] = cols["データ項目"]                          # exact: "データ項目ID" shares the prefix
    out = []
    for n in sorted(rows):
        r = rows[n]
        if n <= h or r.get(idc) != AREA:
            continue
        num, cond = r.get(idc2, ""), r.get(c["データ出力条件"], "")
        _need(re.fullmatch(r"\d{5}", num), f"{where} row {n}: bad data item number {num!r}")
        _need(cond in REQUIRED, f"{where} row {n}: データ出力条件 {cond!r} is not 必須/任意")
        _need(re.fullmatch(r"\d+", r.get(c["桁数"], "")), f"{where} row {n}: 桁数 is not an integer")
        out.append({"id": f"{AREA}-{num}", "name": r[c["データ項目"]].strip(),
                    "type": unicodedata.normalize("NFKC", r[c["データ型"]].strip()), "type_raw": r[c["データ型"]],
                    "length": int(r[c["桁数"]]), "required": REQUIRED[cond], "output_condition": cond,
                    "definition": r.get(c["項目定義"], "").strip(),
                    "function_ids": r.get(c["標準仕様書関連箇所"], "").split("/"),
                    "sample": r.get(c["サンプル値"]), "implementation": r.get(c["実装類型"]), "source_row": n})
    _need(out and len({i["id"] for i in out}) == len(out), f"{where}: no items, or duplicate IDs")
    version = version_of(rows[min(rows)].get("B"), where)
    groups = read_sheet(path, "グループ構成表")
    g = [r for _, r in sorted(groups.items()) if r.get("B") == AREA]
    _need(len(g) == 1, f"{Path(path).name} [グループ構成表]: group {AREA} found {len(g)} times")
    group = {"id": f"{AREA} {g[0].get('C')}", "name": g[0].get("D"), "description": g[0].get("E")}
    source = {"file": Path(path).name, "sha256": verified(path), "sheet": sheet, "title": rows[min(rows)]["B"],
              "version": version, "revised": None,
              "revised_from": "not in the workbook (no 改定履歴 sheet); publication date in data/SOURCES.md"}
    return out, source, group


# ------------------------------------------------------------------------------------------------ statuses
def statuses(funcs):
    """The statuses 0290008 lists, each quoted from its text (「…」 inside ステータスの更新（…）)."""
    text = {f["id"]: f["text"] for f in funcs}.get(STATUS_SOURCE)
    _need(text, f"{STATUS_SOURCE} not extracted")
    m = re.search(r"ステータスの更新（(.*?)）", text)
    _need(m, f"{STATUS_SOURCE}: no ステータスの更新（…） in its text")
    quotes = re.findall(r"「[^」]+」", m.group(1))
    _need(quotes, f"{STATUS_SOURCE}: no 「status」 quotes")
    for q in quotes:
        _need(q in text, q)
    return [{"status": q[1:-1], "quote": q, "source_id": STATUS_SOURCE} for q in quotes]


def extract(kinou=KINOU, koumoku=KOUMOKU):
    funcs, s1 = functions(kinou)
    its, s2, group = items(koumoku)
    st = statuses(funcs)
    return {"kind": "tekigo.spec.common", "schema_version": 1, "generator": "tools/extract_common.py",
            "area": AREA, "area_name": funcs[0]["major"].split(" ", 1)[1], "group": group, "sources": [s1, s2],
            "counts": {"functions": len(funcs), "items": len(its), "statuses": len(st)},
            "functions": funcs, "items": its, "statuses": st}


def render(doc):
    return json.dumps(doc, ensure_ascii=False, indent=1) + "\n"


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--out", default=str(OUT))
    ap.add_argument("--check", action="store_true", help="exit 1 if --out differs from a fresh extraction")
    a = ap.parse_args(argv)
    try:
        text = render(extract())
    except ExtractError as e:
        sys.exit(f"extract_common: {e}")
    out = Path(a.out)
    shown = out.resolve().relative_to(ROOT) if out.resolve().is_relative_to(ROOT) else out
    if a.check:
        if not out.exists() or out.read_text(encoding="utf-8") != text:
            print(f"{shown}: stale, run python3 tools/extract_common.py", file=sys.stderr)
            return 1
        print(f"{shown}: up to date")
        return 0
    out.write_text(text, encoding="utf-8")
    d = json.loads(text)["counts"]
    print(f"{d['functions']} functions, {d['items']} items, {d['statuses']} statuses -> {shown}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
