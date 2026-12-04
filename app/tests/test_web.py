"""TK-5 result card pins. Run: python3 -m unittest discover -s app/tests -t .   (repo root, no network, empty HOME ok)

Three layers: the fixtures (generated, contract-valid, all 8 states, an injection fixture), the server (validates
before serving, allow-list, no-store), and the page itself. The page is checked statically (stdlib) and, when `node`
is on PATH, by running its own <script> against a fake DOM (app/tests/web_harness.js) and parsing what it renders.
"""
import contextlib
import hashlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from html.parser import HTMLParser
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from app import contracts as C
from app.web import make_fixtures as MF
from app.web import serve as S

WEB = C.ROOT / "app" / "web"
FIXTURES = WEB / "fixtures"
INDEX = WEB / "index.html"
HARNESS = Path(__file__).resolve().parent / "web_harness.js"
NODE = shutil.which("node")


def fixtures():
    """The Verdict fixtures. fixtures/ also holds two non-Verdict data files (TK-5c): see data_files()."""
    return {p.name: json.loads(p.read_text(encoding="utf-8")) for p in sorted(FIXTURES.glob("verdict-*.json"))}


DATA_FILES = ("gloss_en.json", "pipeline.json")


def data_file(name):
    return json.loads((FIXTURES / name).read_text(encoding="utf-8"))


def recorded_names():
    return set(MF.RECORDED) | set(MF.RECORDED_STALE)


def page():
    return INDEX.read_text(encoding="utf-8")


def script():
    return re.search(r"<script>([\s\S]*?)</script>", page()).group(1)


def style():
    return re.search(r"<style>([\s\S]*?)</style>", page()).group(1)


def js_array(name):
    m = re.search(r"const %s = (\[[^\]]*\]);" % name, script())
    return json.loads(m.group(1))


# ------------------------------------------------------------------------------------------------ fixtures
class Fixtures(unittest.TestCase):
    def test_committed_fixtures_match_the_generator(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(MF.main(["--check"]), 0, out.getvalue())

    def test_every_fixture_is_a_valid_verdict(self):
        fx = fixtures()
        self.assertGreaterEqual(len(fx), 5)
        for name, doc in fx.items():
            with self.subTest(name):
                C.validate_verdict(doc)

    def test_fixtures_cover_all_eight_states_and_a_stale_reason(self):
        items = [it for doc in fixtures().values() for it in doc["items"]]
        self.assertEqual({it["state"] for it in items}, set(C.STATES))
        stale = [it for it in items if it["state"] == "STALE"]
        self.assertTrue(stale and all(it["stale_reason"].strip() for it in stale))

    def test_contract_fixture_is_tk1_verbatim(self):
        self.assertEqual((FIXTURES / "verdict-contract.json").read_bytes(),
                         (C.CONTRACT_FIXTURES / "verdict.valid.json").read_bytes())

    def test_injection_fixture_carries_markup_in_every_shown_field(self):
        doc = fixtures()["verdict-injection.json"]
        shown = [doc["spec_version"]] + [x for it in doc["items"] for x in
                                         [it["gloss_en"] or "", it["stale_reason"] or "", it["class"]]
                                         + it["evidence"]["citations"] + it["evidence"]["tests"]]
        blob = "\n".join(shown)
        self.assertIn("<script>", blob)
        self.assertRegex(blob, r"<img [^>]*onerror=")
        self.assertIn('"><svg onload=', blob)                    # attribute breakout attempt
        self.assertTrue(any(it["class"].startswith(("raw:", "mixed:")) for it in doc["items"]))

    def test_empty_fixture_is_not_a_pass(self):
        s = fixtures()["verdict-empty.json"]["summary"]
        self.assertEqual((s["total"], s["conformant"]), (0, False))

    def test_one_fixture_is_conformant(self):
        self.assertTrue(any(d["summary"]["conformant"] for d in fixtures().values()))

    def test_fixtures_are_honestly_mock(self):
        # A generated fixture claiming recorded/live would be a lie on the method chip.
        for name, doc in fixtures().items():
            if name in recorded_names():
                continue
            with self.subTest(name):
                self.assertEqual(doc["method"], "mock")

    def test_fixture_ids_stay_out_of_the_real_id_space(self):
        for name, doc in fixtures().items():
            if name in recorded_names():
                continue                                            # real verdicts carry real IDs
            for it in doc["items"]:
                self.assertTrue(it["id"].startswith("02709"), f"{name}: {it['id']}")

    def test_recorded_fixtures_are_their_source_relabelled_recorded(self):
        # TK-9: a recorded fixture is a committed live prover output with only the method changed. Never `live`
        # (nothing re-ran) and never edited (states, counts and evidence are the source's, byte for byte in value).
        self.assertEqual(len(MF.RECORDED), 3)
        for name, src in MF.RECORDED.items():
            with self.subTest(name):
                raw = (C.ROOT / src).read_bytes()
                source, doc = json.loads(raw), fixtures()[name]
                self.assertEqual(source["method"], "live")
                self.assertEqual(doc["method"], "recorded")
                self.assertEqual(doc["recorded_from"], src)
                self.assertEqual(doc["recorded_sha256"], hashlib.sha256(raw).hexdigest())
                rest = {k: v for k, v in doc.items() if k not in ("method", "recorded_from", "recorded_sha256")}
                self.assertEqual(rest, {k: v for k, v in source.items() if k != "method"})

    def test_recorded_builder_refuses_a_non_live_source(self):
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "v.json").write_bytes((FIXTURES / "verdict-empty.json").read_bytes())    # method: mock
            with mock.patch.object(MF, "ROOT", Path(d)):
                with self.assertRaisesRegex(C.ContractError, "live prover output"):
                    MF.recorded("v.json")

    def test_a_committed_fixture_without_a_builder_fails_the_check(self):
        # NVM-314 #4: dropping a builder left its committed file behind and --check still said ok.
        fewer = {k: v for k, v in MF.BUILDERS.items() if k != "verdict-injection.json"}
        out = io.StringIO()
        with mock.patch.object(MF, "BUILDERS", fewer), contextlib.redirect_stdout(out), \
                contextlib.redirect_stderr(out):
            self.assertEqual(MF.main(["--check"]), 1, out.getvalue())
        self.assertIn("verdict-injection.json", out.getvalue())

    def test_committed_fixtures_are_exactly_the_builders(self):
        self.assertEqual(set(fixtures()) - {MF.PUBLISHED}, set(MF.BUILDERS))

    def test_published_latest_verdict_is_not_an_orphan(self):
        # TK-4 publishes fixtures/verdict-latest.json itself; the generator neither builds nor objects to it.
        with tempfile.TemporaryDirectory() as d:
            for f in FIXTURES.glob("*.json"):
                shutil.copy(f, Path(d) / f.name)
            shutil.copy(FIXTURES / "verdict-contract.json", Path(d) / "verdict-latest.json")
            with mock.patch.object(MF, "FIXTURES", Path(d)), contextlib.redirect_stdout(io.StringIO()) as out, \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(MF.main(["--check"]), 0, out.getvalue())

    def test_generator_refuses_an_invalid_fixture(self):
        bad = dict(MF.BUILDERS, **{"verdict-bad.json": lambda: dict(MF.empty(), method="replay")})
        with mock.patch.object(MF, "BUILDERS", bad), contextlib.redirect_stderr(io.StringIO()) as err, \
                contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(MF.main(["--check"]), 1)
        self.assertIn("method", err.getvalue())


# -------------------------------------------------------------------------------------------------- server
# The test process has no sockets (app/tests/__init__.py); a child process talks to the loopback server.
_CLIENT = ("import json, sys, urllib.request, urllib.error\n"
           "o = urllib.request.build_opener(urllib.request.ProxyHandler({}))\n"
           "out = {}\n"
           "for p in sys.argv[2:]:\n"
           "    try:\n"
           "        r = o.open('http://127.0.0.1:' + sys.argv[1] + p, timeout=10)\n"
           "        b = r.read()\n"
           "        out[p] = [r.status, r.headers.get('Cache-Control'), len(b), b.decode('utf-8', 'replace')]\n"
           "    except urllib.error.HTTPError as e:\n"
           "        out[p] = [e.code, e.headers.get('Cache-Control'), 0, '']\n"
           "print(json.dumps(out))\n")


def serve_and_get(test, paths, web=None, before=None):
    """Start a loopback card server (on `web` if given), run `before()` once it is up, then GET each path."""
    quiet = mock.patch.object(S.CardHandler, "log_message")
    quiet.start()
    test.addCleanup(quiet.stop)
    httpd = S.make_server("127.0.0.1", 0) if web is None else S.make_server("127.0.0.1", 0, web=web)
    t = threading.Thread(target=httpd.serve_forever, daemon=True)
    t.start()
    try:
        if before:
            before()
        r = subprocess.run([sys.executable, "-I", "-c", _CLIENT, str(httpd.server_address[1])] + list(paths),
                           capture_output=True, text=True, timeout=60)
        test.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)
    finally:
        httpd.shutdown()
        httpd.server_close()


class Server(unittest.TestCase):
    def test_committed_fixtures_pass_the_serve_check(self):
        self.assertEqual([e for _, e in S.check() if e], [])

    def test_invalid_fixture_blocks_serving(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(C.CONTRACT_FIXTURES / "verdict.invalid.json", Path(d) / "verdict-latest.json")
            shutil.copy(FIXTURES / "verdict-empty.json", Path(d) / "verdict-empty.json")
            res = dict(S.check(d))
            self.assertIsNone(res["verdict-empty.json"])
            self.assertIn("PROVEN needs every mutant killed", res["verdict-latest.json"])
            with mock.patch.object(S, "FIXTURES", Path(d)), mock.patch.object(S, "make_server") as ms, \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(S.main([]), 2)
            ms.assert_not_called()

    def test_unparseable_and_missing_fixtures_block_serving(self):
        with tempfile.TemporaryDirectory() as d, contextlib.redirect_stdout(io.StringIO()), \
                contextlib.redirect_stderr(io.StringIO()):
            with mock.patch.object(S, "FIXTURES", Path(d)):
                self.assertEqual(S.main(["--check"]), 2)                   # no fixtures at all
                (Path(d) / "verdict-x.json").write_text("{not json", encoding="utf-8")
                self.assertEqual(S.main(["--check"]), 2)

    def test_allow_list(self):
        ok = ["/", "/index.html", "/fixtures/verdict-empty.json", "/fixtures/verdict-latest.json?x=1"]
        no = ["/serve.py", "/make_fixtures.py", "/__init__.py", "/fixtures/../serve.py", "/fixtures/a/b.json",
              "/fixtures/x.txt", "/%2e%2e/serve.py", "/fixtures/", "/index.htm", "//etc/passwd"]
        for p in ok:
            self.assertTrue(S.CardHandler._allowed(SimpleNamespace(path=p)), p)
        for p in no:
            self.assertFalse(S.CardHandler._allowed(SimpleNamespace(path=p)), p)

    def test_default_port_and_host(self):
        self.assertEqual(S.DEFAULT_PORT, 8766)
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("PORT", None)
            with mock.patch.object(S, "make_server") as ms, contextlib.redirect_stdout(io.StringIO()):
                ms.return_value.serve_forever.side_effect = KeyboardInterrupt
                ms.return_value.server_address = ("127.0.0.1", 8766)
                self.assertEqual(S.main([]), 0)
            ms.assert_called_once_with("127.0.0.1", 8766)

    def test_live_server_serves_card_and_fixtures_no_store(self):
        paths = ["/", "/fixtures/verdict-contract.json", "/serve.py", "/fixtures/verdict-latest.json"]
        got = serve_and_get(self, paths)
        self.assertEqual(got["/"][:2], [200, "no-store"])
        self.assertEqual(got["/fixtures/verdict-contract.json"][:2], [200, "no-store"])
        self.assertEqual(got["/fixtures/verdict-contract.json"][2],
                         (FIXTURES / "verdict-contract.json").stat().st_size)
        self.assertEqual(got["/serve.py"][0], 404)
        self.assertEqual(got["/fixtures/verdict-latest.json"][0], 404)    # absent until TK-4 publishes one

    def test_preflight_rejects_a_symlinked_fixture(self):
        # NVM-314 #1: a fixture that is a symlink to a file outside fixtures/ passed preflight.
        with tempfile.TemporaryDirectory() as d:
            fx = Path(d) / "fixtures"
            fx.mkdir()
            shutil.copy(FIXTURES / "verdict-empty.json", fx / "verdict-empty.json")
            outside = Path(d) / "outside.json"
            shutil.copy(FIXTURES / "verdict-contract.json", outside)
            (fx / "escape.json").symlink_to(outside)
            (fx / "inner.json").symlink_to(fx / "verdict-empty.json")      # even a link that stays inside
            res = dict(S.check(fx))
            self.assertIsNone(res["verdict-empty.json"])
            self.assertIn("regular file", res["escape.json"] or "")
            self.assertIn("regular file", res["inner.json"] or "")

    def test_symlinked_fixtures_dir_blocks_serving(self):
        with tempfile.TemporaryDirectory() as d:
            real = Path(d) / "real"
            real.mkdir()
            shutil.copy(FIXTURES / "verdict-empty.json", real / "verdict-empty.json")
            (Path(d) / "fixtures").symlink_to(real, target_is_directory=True)
            with mock.patch.object(S, "FIXTURES", Path(d) / "fixtures"), mock.patch.object(S, "make_server") as ms, \
                    contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()) as err:
                self.assertEqual(S.main([]), 2)
            ms.assert_not_called()
            self.assertIn("symlink", err.getvalue())

    def test_live_server_never_serves_through_a_symlink(self):
        # NVM-314 #1, checked at request time: links planted after preflight (and after the server started).
        with tempfile.TemporaryDirectory() as d:
            t = Path(d)
            web, fx = t / "web", t / "web" / "fixtures"
            fx.mkdir(parents=True)
            (web / "index.html").write_text("card", encoding="utf-8")
            shutil.copy(FIXTURES / "verdict-empty.json", fx / "ok.json")
            shutil.copy(FIXTURES / "verdict-empty.json", fx / "swapped.json")
            secret = t / "outside.json"
            secret.write_text("OUTSIDE_SECRET", encoding="utf-8")
            other = t / "other"                                   # a second web root whose fixtures/ is a link
            other.mkdir()
            (other / "index.html").symlink_to(secret)
            outdir = t / "outdir"
            outdir.mkdir()
            (outdir / "ok.json").write_text("OUTSIDE_SECRET", encoding="utf-8")
            (other / "fixtures").symlink_to(outdir, target_is_directory=True)
            self.assertEqual([e for _, e in S.check(fx)], [None, None])

            def plant():
                (fx / "escape.json").symlink_to(secret)
                (fx / "swapped.json").unlink()
                (fx / "swapped.json").symlink_to(secret)
                (fx / "dir.json").mkdir()

            got = serve_and_get(self, ["/", "/fixtures/ok.json", "/fixtures/escape.json", "/fixtures/swapped.json",
                                       "/fixtures/dir.json"], web=web, before=plant)
            got_other = serve_and_get(self, ["/", "/index.html", "/fixtures/ok.json"], web=other)
        self.assertEqual(got["/"][:2], [200, "no-store"])
        self.assertEqual(got["/fixtures/ok.json"][0], 200)
        for p in ("/fixtures/escape.json", "/fixtures/swapped.json", "/fixtures/dir.json"):
            self.assertEqual(got[p][0], 404, p)
        for p, r in got_other.items():
            self.assertEqual(r[0], 404, p)
        for r in list(got.values()) + list(got_other.values()):
            self.assertNotIn("OUTSIDE_SECRET", r[3])

    def test_run_sh_serve_check(self):
        env = dict(os.environ, HOME=tempfile.mkdtemp(), PYTHON=sys.executable)
        r = subprocess.run(["bash", str(C.ROOT / "run.sh"), "serve", "--check"], capture_output=True, text=True,
                           env=env, timeout=60)
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        self.assertEqual(r.stdout.count("ok "), len(fixtures()) + len(DATA_FILES))


# ------------------------------------------------------------------------------------------- page (static)
class PageStatic(unittest.TestCase):
    def test_state_and_method_lists_match_the_contract(self):
        self.assertEqual(tuple(js_array("STATES")), C.STATES)
        self.assertEqual(set(js_array("CONFORMANT")), set(C.CONFORMANT_STATES))
        self.assertEqual(tuple(js_array("METHODS")), C.METHODS)

    def test_every_chip_state_and_method_has_a_style(self):
        css = style()
        for s in C.STATES:
            self.assertIn(f".st.{s}", css)
        for m in ("mock", "live"):                                # recorded is the plain chip
            self.assertIn(f".chip.{m}", css)

    def test_picker_lists_every_committed_fixture(self):
        fx = re.search(r"const FX = window\.FIXTURES \|\| (\[[^\]]*\]);", script()).group(1)
        listed = json.loads(fx)
        committed = {f"fixtures/{n}" for n in fixtures()}
        self.assertEqual(set(listed) - committed, {"fixtures/verdict-latest.json"})
        self.assertTrue(committed <= set(listed))

    def test_fetch_is_always_no_store(self):
        calls = re.findall(r"fetch\(([^)]*)\)", script())
        self.assertTrue(calls)
        for c in calls:
            self.assertIn('cache: "no-store"', c)

    def test_escape_goes_through_the_dom(self):
        m = re.search(r"const esc = t => \{([^}]*)\};", script())
        self.assertIsNotNone(m)
        self.assertRegex(m.group(1), r"\.textContent = .*return d\.innerHTML")
        self.assertNotRegex(script(), r"&(lt|gt|amp|quot);")    # no hand-rolled entity escaping

    def test_every_template_interpolation_is_escaped_or_allow_listed(self):
        js = script()
        holes = re.findall(r"\$\{([^}]{0,40})", js)
        self.assertTrue(holes)
        for h in holes:
            self.assertRegex(h, r"^(esc|cls)\(", f"unescaped interpolation ${{{h}")
        # esc() is text-context only: a quoted attribute never takes esc() output (it does not escape quotes).
        self.assertNotRegex(js, r'="[^"<>]*\$\{esc\(')

    def test_innerhtml_writes_are_templates_not_raw_strings(self):
        for rhs in re.findall(r"\.innerHTML = ([^;]+);", script()):
            self.assertTrue(rhs.startswith(("`", "shown.map(row)")), rhs)

    def test_load_errors_are_written_as_text(self):
        body = re.search(r"function clearCard\(msg(?:, tone = \"err\")?\)\{([\s\S]*?)\n\}", script()).group(1)
        self.assertIn("e.textContent = msg", body)
        for el in ("method", "verdict", "ratio", "bar", "note", "filters", "foot", "rows", "meta"):
            self.assertIn(f'$("{el}")', body, f"clearCard leaves #{el} from the previous card")

    def test_restraint_design(self):
        css = re.sub(r"/\*[\s\S]*?\*/", "", style())
        weights = [int(w) for w in re.findall(r"font(?:-weight)?:\s*(\d{3})\b", css)]
        self.assertTrue(weights and max(weights) <= 600, weights)
        self.assertNotRegex(css, r"\bbold(er)?\b")
        for banned in ("gradient", "backdrop-filter", "box-shadow", "text-shadow", "filter:blur"):
            self.assertNotIn(banned, css)
        outside_root = re.sub(r":root\{[^}]*\}", "", css)
        self.assertEqual(re.findall(r"#[0-9a-fA-F]{3,8}\b", outside_root), [], "colours live in :root only")
        accents = set(re.findall(r"--accent:\s*([^;}]+)", css))
        self.assertEqual(len(accents), 2, accents)                # one blue accent, light + dark value
        self.assertIn("Inter", css)
        self.assertIn("--mono", css)

    def test_page_is_offline(self):
        html = page()
        self.assertNotRegex(html, r"https?://")
        self.assertNotRegex(html, r"<(link|script)[^>]+(href|src)=")
        self.assertNotIn("@import", html)


# ------------------------------------------------------------------------------------- page (rendered, node)
class _Tags(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.tags, self.attrs, self.text = [], [], []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.attrs.extend(attrs)

    def handle_data(self, data):
        self.text.append(data)


def parse(html):
    p = _Tags()
    p.feed(html or "")
    p.close()
    return p


@unittest.skipUnless(NODE, "node not on PATH: rendered-page checks skipped (static checks still run)")
class PageRendered(unittest.TestCase):
    def run_card(self, query="", *actions, fixtures_dir=FIXTURES):
        args = [NODE, str(HARNESS), str(INDEX), str(fixtures_dir)] + ([query] if query else []) + list(actions)
        r = subprocess.run(args, capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, HOME=tempfile.mkdtemp()))
        self.assertEqual(r.returncode, 0, r.stderr)
        return json.loads(r.stdout)

    @staticmethod
    def text(el):
        return el["text"]

    def assertCleared(self, els):
        self.assertEqual(parse(els["rows"]["html"]).text, ["no card"])
        self.assertEqual(els["verdict"]["text"], "—")
        self.assertEqual(els["method"]["text"], "")
        for k in ("ratio", "bar", "note", "filters", "foot"):
            self.assertEqual(els[k]["text"], "", k)
            self.assertEqual(els[k]["children"], [], k)
        self.assertEqual(els["h-class"]["text"], "Class")

    def test_injection_renders_as_text(self):
        els = self.run_card("?fixtures/verdict-injection.json")[0]["els"]
        doc = fixtures()["verdict-injection.json"]
        p = parse(els["rows"]["html"])
        self.assertLessEqual(set(p.tags), {"tr", "td", "button", "span", "br"})
        self.assertEqual(p.tags.count("tr"), 2 * len(doc["items"]))      # one row + one evidence row per ID
        self.assertTrue(all(k in ("class", "type", "aria-expanded", "colspan", "hidden") for k, _ in p.attrs),
                        p.attrs)
        allowed_classes = {"id", "st", "cl", "gl", "num", "r", "sr", "ev", "nil"} | set(C.STATES)
        for k, v in p.attrs:
            if k == "class":
                self.assertLessEqual(set(v.split()), allowed_classes, v)
        text = "".join(p.text)
        for it in doc["items"]:
            for s in (it["gloss_en"], it["stale_reason"], it["class"]):
                if s:
                    self.assertIn(s, text)                                # shown verbatim, as text
        self.assertIn(doc["spec_version"], els["meta"]["text"])          # header uses textContent
        self.assertNotIn("note", text)                                    # unknown keys are ignored

    def test_default_picker_offers_only_fixtures_that_load(self):
        snap = self.run_card()[0]
        names = [c["text"] for c in snap["els"]["picker"]["children"]]
        self.assertEqual(names, ["contract", "mock-slice", "conformant", "empty", "injection", "recorded-toy",
                                 "recorded-f8-caught", "recorded-rehearsal", "recorded-toy-stale"])  # no "latest"
        self.assertTrue(all(f["cache"] == "no-store" for f in snap["fetches"]))
        self.assertEqual(snap["els"]["picker"]["children"][0]["attrs"]["aria-pressed"], "true")
        self.assertEqual(snap["els"]["verdict"]["text"], "Not conformant")
        self.assertEqual(snap["els"]["method"]["text"], "mock")
        self.assertIn("mock", snap["els"]["method"]["className"].split())

    def test_every_switch_refetches_no_store(self):
        snaps = self.run_card("", "--click", "1", "--click", "1", "--click", "0")
        for snap, url in zip(snaps[1:], ["fixtures/verdict-mock-slice.json"] * 2 + ["fixtures/verdict-contract.json"]):
            self.assertEqual(snap["fetches"], [{"url": url, "cache": "no-store"}])
        self.assertEqual(len(parse(snaps[1]["els"]["rows"]["html"]).tags), len(parse(snaps[2]["els"]["rows"]["html"]).tags))

    def test_a_slow_earlier_load_never_overwrites_a_later_pick(self):
        snaps = self.run_card("", "--delay", "fixtures/verdict-mock-slice.json:150",
                              "--click-nowait", "1", "--click", "2", "--wait", "300")
        for snap in snaps[1:]:                       # after the conformant pick, and after the slow load lands
            self.assertEqual(snap["els"]["verdict"]["text"], "Conformant")
            self.assertIn("designated city", snap["els"]["h-class"]["text"])
            pressed = [c["text"] for c in snap["els"]["picker"]["children"] if c["attrs"]["aria-pressed"] == "true"]
            self.assertEqual(pressed, ["conformant"])

    def pressed(self, snap):
        return [c["text"] for c in snap["els"]["picker"]["children"] if c["attrs"]["aria-pressed"] == "true"]

    def test_a_pending_load_clears_the_previous_card(self):
        # NVM-314 #2: while the new pick was in flight, the old card's numbers sat under the new label.
        snaps = self.run_card("", "--click", "2", "--delay", "fixtures/verdict-mock-slice.json:250",
                              "--fail", "fixtures/verdict-mock-slice.json", "--click-nowait", "1",
                              "--wait", "40", "--wait", "300")
        self.assertEqual(snaps[1]["els"]["verdict"]["text"], "Conformant")            # the earlier card was real
        pending, failed = snaps[2], snaps[3]
        self.assertEqual(self.pressed(pending), ["mock-slice"])
        self.assertCleared(pending["els"])
        self.assertIn("loading fixtures/verdict-mock-slice.json", pending["els"]["meta"]["text"])
        self.assertNotEqual(pending["els"]["meta"]["children"][0]["className"], "err")
        self.assertCleared(failed["els"])
        self.assertIn("HTTP 500", failed["els"]["meta"]["text"])
        self.assertEqual(failed["els"]["meta"]["children"][0]["className"], "err")

    def test_a_load_that_never_settles_never_shows_the_previous_card(self):
        snaps = self.run_card("", "--click", "2", "--stall", "fixtures/verdict-mock-slice.json",
                              "--click", "1", "--wait", "100")
        for snap in snaps[2:]:
            self.assertEqual(self.pressed(snap), ["mock-slice"])
            self.assertCleared(snap["els"])
            self.assertNotIn("designated city", json.dumps(snap["els"]))
            self.assertIn("loading", snap["els"]["meta"]["text"])

    def test_load_error_clears_the_whole_card(self):
        snaps = self.run_card("", "--fail", "fixtures/verdict-mock-slice.json", "--click", "1")
        self.assertEqual(snaps[0]["els"]["ratio"]["text"].split(" IDs")[0], "4 / 8")   # a real card first
        els = snaps[1]["els"]
        self.assertCleared(els)
        self.assertIn("HTTP 500", els["meta"]["text"])
        self.assertEqual(els["meta"]["children"][0]["className"], "err")

    def test_missing_explicit_fixture_shows_the_error(self):
        els = self.run_card("?fixtures/nope.json")[0]["els"]
        self.assertCleared(els)
        self.assertIn("fixtures/nope.json → HTTP 404", els["meta"]["text"])

    def test_non_fixture_query_is_never_fetched(self):
        snap = self.run_card("?https://example.com/v.json")[0]
        self.assertEqual(snap["fetches"], [])
        self.assertCleared(snap["els"])
        self.assertIn("not a fixtures/*.json path", snap["els"]["meta"]["text"])

    def test_wrong_schema_version_is_not_offered(self):
        with tempfile.TemporaryDirectory() as d:
            doc = fixtures()["verdict-contract.json"]
            doc["schema_version"] = 2
            (Path(d) / "verdict-contract.json").write_text(json.dumps(doc), encoding="utf-8")
            els = self.run_card(fixtures_dir=d)[0]["els"]
        self.assertEqual(els["picker"]["children"], [])
        self.assertCleared(els)
        self.assertIn("no fixtures found", els["meta"]["text"])

    def test_summary_and_filters(self):
        snaps = self.run_card("?fixtures/verdict-mock-slice.json", "--click-filter", "1", "--click-filter", "8")
        doc = fixtures()["verdict-mock-slice.json"]
        first = snaps[0]["els"]
        by = doc["summary"]["by_state"]
        buttons = [c for c in first["filters"]["children"] if c["tag"] == "button"]
        self.assertEqual([b["text"] for b in buttons],
                         [f"All{len(doc['items'])}", f"Not conformant{sum(by[s] for s in C.STATES[4:])}"]
                         + [f"{s}{by[s]}" for s in C.STATES])
        ok = sum(by[s] for s in C.CONFORMANT_STATES)
        self.assertTrue(first["ratio"]["text"].startswith(f"{ok} / {len(doc['items'])}"))
        rows = lambda s: parse(s["els"]["rows"]["html"]).tags.count("tr") // 2
        self.assertEqual(rows(snaps[0]), len(doc["items"]))
        self.assertEqual(rows(snaps[1]), sum(by[s] for s in C.STATES[4:]))           # Not conformant
        self.assertEqual(rows(snaps[2]), by["STALE"])                                 # STALE (index 2 + 6)
        stale_text = "".join(parse(snaps[2]["els"]["rows"]["html"]).text)
        for it in doc["items"]:
            if it["state"] == "STALE":
                self.assertIn(it["stale_reason"], stale_text)
        self.assertEqual(buttons[2 + C.STATES.index("UNVERIFIED")]["disabled"], by["UNVERIFIED"] == 0)

    def test_empty_and_conformant_verdicts(self):
        els = self.run_card("?fixtures/verdict-empty.json")[0]["els"]
        self.assertEqual(els["verdict"]["text"], "Not conformant")
        self.assertIn("An empty verdict is not a pass", "".join(parse(els["rows"]["html"]).text))
        els = self.run_card("?fixtures/verdict-conformant.json")[0]["els"]
        self.assertEqual(els["verdict"]["text"], "Conformant")
        self.assertIn("designated city", els["h-class"]["text"])

    def test_evidence_counts(self):
        doc = fixtures()["verdict-contract.json"]
        els = self.run_card("?fixtures/verdict-contract.json")[0]["els"]
        html = els["rows"]["html"]
        proven = next(it for it in doc["items"] if it["state"] == "PROVEN")
        row = re.search(r"<tr>\s*<td class=\"id\"><button[^>]*>%s</button>[\s\S]*?</tr>" % proven["id"], html).group(0)
        nums = re.findall(r'<td class="num r">([^<]*)</td>', row)
        ev = proven["evidence"]
        self.assertEqual(nums, [str(len(ev["citations"])), str(len(ev["tests"])),
                                f"{ev['mutants_killed']}/{ev['mutants_total']}", str(ev["oracle_cases"])])
        self.assertIn(proven["gloss_en"], "".join(parse(row).text))



# --------------------------------------------------------------------------------- TK-5c: data + stale card
SLICE = json.loads((C.ROOT / "data/spec/slice.json").read_text(encoding="utf-8"))
SLICE_IDS = {it["id"] for it in SLICE["items"]}
GOLDEN_KEY = b"tekigo golden test key, not a secret"
STALE_FX = "verdict-recorded-toy-stale.json"
TOY_V11 = "docs/evidence/toy-v1.1-verdict.json"


class PipelineData(unittest.TestCase):
    def test_spec_numbers_are_the_claims_values(self):
        # CLAIMS.md: "Pitch says 383 → 406" and "+65 / −42". 386 and −45 are the raw extraction, never the headline.
        spec = data_file("pipeline.json")["spec"]
        self.assertEqual((spec["from"]["live"], spec["from"]["rows"], spec["from"]["struck"]), (383, 386, 3))
        self.assertEqual((spec["to"]["live"], spec["to"]["rows"]), (406, 406))
        self.assertEqual((spec["diff"]["added"], spec["diff"]["removed_live"]), (65, 42))
        self.assertEqual(spec["diff"]["removed_extracted"], 45)
        claims = (C.ROOT / "CLAIMS.md").read_text(encoding="utf-8")
        self.assertIn("Pitch says **383 → 406**", claims)
        self.assertIn("Pitch says **+65 / −42**", claims)
        self.assertEqual(spec["struck_ids"], ["0270023", "0270074", "0270321"])

    def test_spec_sources_are_the_hashed_workbooks(self):
        spec = data_file("pipeline.json")["spec"]
        sums = dict(reversed(l.split()) for l in (C.ROOT / "data/raw/SHA256SUMS").read_text().splitlines() if l)
        for side in ("from", "to"):
            src = spec[side]
            self.assertEqual(sums[src["file"]], src["sha256"])
            self.assertEqual(src["sha256_short"], src["sha256"][:12])

    def test_plan_revise_and_slice_come_from_the_factory_files(self):
        doc = data_file("pipeline.json")
        plan = json.loads((C.ROOT / "factory/plan.json").read_text(encoding="utf-8"))
        self.assertEqual(doc["plan"]["work_items"], [{"key": w["key"], "label": w["label"], "ids": len(w["ids"])}
                                                     for w in plan["work_items"]])
        self.assertEqual((doc["plan"]["ids"], doc["plan"]["must_not"], doc["plan"]["municipality_type"]),
                         (41, ["0270063"], "general"))
        rev = doc["revise"]
        self.assertEqual((rev["affected"], rev["carried_forward"]), (31, 23))
        self.assertEqual(len(rev["affected_ids"]), 31)
        s201, s284 = rev["showcase"]
        self.assertEqual((s201["id"], s201["text_changed"], s201["expect_state"]), ("0270201", False, "STALE"))
        self.assertIn("eligible_child_age_cap", s201["law_params_changed"])
        self.assertEqual((s284["id"], s284["class_from"], s284["class_to"]), ("0270284", "required", "optional"))
        self.assertEqual((s284["abolished"], s284["expect_state"]),
                         (["income_limit", "income_upper_limit"], "OPTIONAL_ABSENT"))
        self.assertEqual(doc["slice"]["count"], 71)
        self.assertEqual(set(doc["slice"]["roles"]), SLICE_IDS)
        self.assertEqual(doc["slice"]["counts"], {"build": 63, "forbidden": 1, "audit": 7})
        self.assertEqual(doc["citation_rule"], "# 機能ID: 0270xxx")

    def test_pipeline_check_fails_when_an_input_changes(self):
        with tempfile.TemporaryDirectory() as d:
            for f in FIXTURES.glob("*.json"):
                shutil.copy(f, Path(d) / f.name)
            doc = json.loads((Path(d) / "pipeline.json").read_text(encoding="utf-8"))
            doc["spec"]["from"]["live"] = 386
            (Path(d) / "pipeline.json").write_text(json.dumps(doc), encoding="utf-8")
            with mock.patch.object(MF, "FIXTURES", Path(d)), contextlib.redirect_stdout(io.StringIO()) as out, \
                    contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(MF.main(["--check"]), 1)
            self.assertIn("DIFF  pipeline.json", out.getvalue())

    def test_gloss_file_covers_exactly_the_slice(self):
        doc = data_file("gloss_en.json")
        self.assertIn("model-written", doc["note"])
        self.assertEqual(set(doc["glosses"]), SLICE_IDS)
        for id_, g in doc["glosses"].items():
            self.assertTrue(g.strip() and len(g) <= 160, id_)
            self.assertNotRegex(g, r"[<>&]", id_)
        bad = dict(doc, glosses=dict(doc["glosses"], **{"0270999": "not in the slice"}))
        with self.assertRaises(C.ContractError):
            MF.validate_gloss(bad)

    def test_data_files_pass_the_serve_check_and_are_not_picked(self):
        res = dict(S.check())
        for name in DATA_FILES:
            self.assertIsNone(res[name], name)
        fx = re.search(r"const FX = window\.FIXTURES \|\| (\[[^\]]*\]);", script()).group(1)
        self.assertFalse(any(n.endswith(DATA_FILES) for n in json.loads(fx)))
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / "pipeline.json").write_text('{"kind": "nope"}', encoding="utf-8")
            self.assertIsNotNone(dict(S.check(d))["pipeline.json"])


class StaleCard(unittest.TestCase):
    def test_stale_fixture_is_mark_stale_on_the_recorded_v11_toy(self):
        self.assertEqual(MF.RECORDED_STALE, {STALE_FX: TOY_V11})
        raw = (C.ROOT / TOY_V11).read_bytes()
        source, doc = json.loads(raw), fixtures()[STALE_FX]
        self.assertEqual((source["method"], source["spec_version"]), ("live", "v1.1"))
        self.assertEqual((doc["method"], doc["spec_version"]), ("recorded", "v2.0"))
        self.assertEqual(doc["recorded_from"], TOY_V11)
        self.assertEqual(doc["recorded_sha256"], hashlib.sha256(raw).hexdigest())
        self.assertIn("--mark-stale", doc["recorded_via"])
        from app import prover as P
        again = P.invalidate(source, C.load(C.ROOT / "data/spec/v2.0.json"),
                             C.load(C.ROOT / "params/jidouteate_law.json"), C.ROOT / "examples/toy-sut", GOLDEN_KEY)
        rest = {k: v for k, v in doc.items() if k not in ("method", "recorded_from", "recorded_sha256", "recorded_via")}
        self.assertEqual(rest, {k: v for k, v in again.items() if k != "method"})
        items = {it["id"]: it for it in doc["items"]}
        self.assertEqual((items["0270201"]["state"], items["0270201"]["stale_reason"]), ("STALE", "law_params changed"))

    def test_cli_mark_stale_gives_the_same_verdict(self):
        # = prove --spec v2.0 --previous <toy v1.1> --since v1.1 --mark-stale (no SUT code runs)
        with tempfile.TemporaryDirectory() as d:
            key = Path(d) / "key"
            key.write_bytes(GOLDEN_KEY)
            r = subprocess.run([sys.executable, "-m", "app.prover", "--spec", "v2.0", "--sut", "examples/toy-sut",
                                "--previous", TOY_V11, "--since", "v1.1", "--mark-stale", "--reuse-key-file",
                                str(key)], cwd=C.ROOT, capture_output=True, text=True, timeout=120,
                               env=dict(os.environ, HOME=d))
        self.assertEqual(r.returncode, 1, r.stderr)                         # not conformant
        cli = json.loads(r.stdout)
        doc = fixtures()[STALE_FX]
        self.assertEqual({k: v for k, v in cli.items() if k != "method"},
                         {k: v for k, v in doc.items()
                          if k not in ("method", "recorded_from", "recorded_sha256", "recorded_via")})


class ToyV11Golden(unittest.TestCase):
    def test_v11_source_is_the_seeded_toy_proof(self):
        from app import prover as P
        got = P.prove(C.load(C.ROOT / "data/spec/v1.1.json"), C.load(C.ROOT / "params/jidouteate_law.json"),
                      C.ROOT / "examples/toy-sut", seed=20241001, reuse_key=GOLDEN_KEY)
        self.assertEqual(P.dumps(got), (C.ROOT / TOY_V11).read_text(encoding="utf-8"))


@unittest.skipUnless(NODE, "node not on PATH: rendered-page checks skipped (static checks still run)")
class HowItWorks(unittest.TestCase):
    TOY = "?fixtures/verdict-recorded-toy.json"
    run_card = PageRendered.run_card

    def rows(self, snap):
        return re.findall(r'<td class="id"><button[^>]*>(\d{7})</button>', snap["els"]["rows"]["html"])

    def test_verdict_view_is_the_default_and_how_is_a_toggle(self):
        snaps = self.run_card(self.TOY, "--click-in", "views:1", "--click-in", "views:0")
        first, how, back = (s["els"] for s in snaps)
        self.assertEqual([c["text"] for c in first["views"]["children"]], ["Verdict", "How it works"])
        self.assertEqual((first["verdictview"]["hidden"], first["how"]["hidden"]), (False, True))
        self.assertEqual(first["views"]["children"][0]["attrs"]["aria-pressed"], "true")
        self.assertEqual((how["verdictview"]["hidden"], how["how"]["hidden"]), (True, False))
        self.assertEqual((back["verdictview"]["hidden"], back["how"]["hidden"]), (False, True))
        self.assertEqual(how["method"]["text"], "recorded")                       # chip stays visible

    def test_how_view_shows_the_pipeline_numbers(self):
        how = self.run_card(self.TOY, "--click-in", "views:1")[1]["els"]["how"]
        steps = [c for c in how["children"][0]["children"]]
        self.assertEqual([s["children"][0]["text"] for s in steps],
                         ["1Spec", "2Plan", "3Build", "4Prove", "5Revise"])
        spec, plan, build, prove, revise = (s["text"] for s in steps)
        for t in ("383 live", "386 rows, 3 struck through", "406", "+65 / −42", "jidouteate_kinou_v1.1.xlsx",
                  "73f264fa9fbb", "732271189c8b"):
            self.assertIn(t, spec)
        self.assertNotIn("−45", spec)
        for t in ("6 work items", "41 IDs", "027-1.1", "0270063", "general municipality"):
            self.assertIn(t, plan)
        doc = fixtures()["verdict-recorded-toy.json"]
        items = doc["items"]
        cited = sum(1 for it in items if it["evidence"]["citations"])
        tested = sum(1 for it in items if it["evidence"]["tests"])
        self.assertIn(f"{cited} / {len(items)}", build)
        self.assertIn(f"{tested} / {len(items)}", build)
        self.assertIn("# 機能ID: 0270xxx", build)
        killed = sum(it["evidence"]["mutants_killed"] for it in items)
        total = sum(it["evidence"]["mutants_total"] for it in items)
        oracle = sum(it["evidence"]["oracle_cases"] for it in items)
        self.assertIn(f"{killed}/{total}", prove)
        self.assertIn(f"{oracle} oracle cases", prove)
        self.assertIn("Not conformant", prove)
        for s, n in doc["summary"]["by_state"].items():
            if n:
                self.assertIn(f"{s} {n}", prove)
        for t in ("citations", "behaviour + oracle", "sabotage", "whitelist", "class rules"):
            self.assertIn(t, prove)
        for t in ("31 affected IDs", "0270201", "law_params changed", "STALE", "0270284", "◎ → ○",
                  "not_adopted", "OPTIONAL_ABSENT"):
            self.assertIn(t, revise)

    def test_prove_and_revise_jump_to_filtered_rows(self):
        snaps = self.run_card("?fixtures/verdict-recorded-toy-stale.json", "--click-in", "views:1",
                              "--click-in", "how:0", "--click-in", "views:1", "--click-in", "how:1",
                              "--click-in", "scope:1")
        doc = fixtures()[STALE_FX]
        prove, revise, revise_all = snaps[2]["els"], snaps[4]["els"], snaps[5]["els"]
        self.assertEqual((prove["verdictview"]["hidden"], prove["how"]["hidden"]), (False, True))
        pressed = [c["text"] for c in prove["filters"]["children"] if c.get("attrs", {}).get("aria-pressed") == "true"]
        self.assertTrue(pressed and pressed[0].startswith("Not conformant"), pressed)
        shown = self.rows(snaps[2])
        self.assertTrue(shown and all(i in SLICE_IDS for i in shown))
        self.assertTrue(all(next(it for it in doc["items"] if it["id"] == i)["state"] not in C.CONFORMANT_STATES
                            for i in shown))
        affected = set(data_file("pipeline.json")["revise"]["affected_ids"])
        got = self.rows(snaps[4])
        self.assertEqual(set(got), affected & {it["id"] for it in doc["items"]})
        self.assertIn("0270201", got)
        self.assertEqual(set(self.rows(snaps[5])), set(got))                 # all scope: still the same set
        self.assertIn("Revise", "".join(c["text"] for c in revise["filters"]["children"]
                                        if c.get("attrs", {}).get("aria-pressed") == "true"))

    def test_pinned_timestamp_shows_provenance_not_1970(self):
        meta = self.run_card(self.TOY)[0]["els"]["meta"]["text"]
        doc = fixtures()["verdict-recorded-toy.json"]
        self.assertNotIn("1970", meta)
        self.assertIn("generated: pinned for reproducibility", meta)
        self.assertIn("recorded_from " + doc["recorded_from"], meta)
        self.assertIn(doc["recorded_sha256"][:12], meta)
        self.assertNotIn(doc["recorded_sha256"], meta)                       # short form only
        meta = self.run_card("?fixtures/verdict-contract.json")[0]["els"]["meta"]["text"]
        self.assertIn("generated 2026-11-30T00:00:00Z", meta)                 # a real timestamp renders unchanged

    def test_scope_defaults_to_the_demo_slice_and_never_changes_the_verdict(self):
        snaps = self.run_card(self.TOY, "--click-in", "scope:1", "--click-in", "scope:0")
        doc = fixtures()["verdict-recorded-toy.json"]
        by, total = doc["summary"]["by_state"], doc["summary"]["total"]
        ok = sum(by[s] for s in C.CONFORMANT_STATES)
        in_slice = [it["id"] for it in doc["items"] if it["id"] in SLICE_IDS]
        sl, al, back = snaps
        self.assertEqual([c["text"] for c in sl["els"]["scope"]["children"] if c["tag"] == "button"],
                         ["Demo slice (71)", "All IDs"])
        self.assertEqual(self.rows(sl), in_slice)
        self.assertEqual(len(self.rows(al)), total)
        self.assertEqual(self.rows(back), in_slice)
        for snap in snaps:
            self.assertTrue(snap["els"]["ratio"]["text"].startswith(f"{ok} / {total}"))
            self.assertEqual(snap["els"]["verdict"]["text"], "Not conformant")
        note = sl["els"]["scope"]["text"]
        self.assertIn(f"{len(in_slice)} of {total}", note)
        self.assertIn("not the verdict", note)
        all_btn = [c for c in sl["els"]["filters"]["children"] if c["tag"] == "button"][0]
        self.assertEqual(all_btn["text"], f"All{len(in_slice)}")              # filter counts follow the view

    def test_scope_toggle_is_absent_for_verdicts_outside_the_slice(self):
        for q in ("?fixtures/verdict-mock-slice.json", "?fixtures/verdict-recorded-rehearsal.json"):
            els = self.run_card(q)[0]["els"]
            self.assertEqual(els["scope"]["children"], [], q)

    def test_gloss_file_fills_the_en_column_labelled_model_written(self):
        snaps = self.run_card(self.TOY, "--click-in", "scope:1")
        glosses = data_file("gloss_en.json")["glosses"]
        html = snaps[0]["els"]["rows"]["html"]
        row = re.search(r"<tr>\s*<td class=\"id\"><button[^>]*>0270201</button>[\s\S]*?</tr>", html).group(0)
        text = "".join(parse(row).text)
        self.assertIn(glosses["0270201"], text)
        self.assertIn("model-written gloss", text)
        html = snaps[1]["els"]["rows"]["html"]
        row = re.search(r"<tr>\s*<td class=\"id\"><button[^>]*>0270001</button>[\s\S]*?</tr>", html).group(0)
        self.assertNotIn("model-written gloss", row)
        self.assertRegex(row, r'<td class="gl nil">—</td>')

    def test_stale_card_shows_0270201_stale(self):
        els = self.run_card("?fixtures/verdict-recorded-toy-stale.json")[0]["els"]
        self.assertEqual(els["method"]["text"], "recorded")
        html = els["rows"]["html"]
        row = re.search(r"<tr>\s*<td class=\"id\"><button[^>]*>0270201</button>[\s\S]*?</tr>", html).group(0)
        self.assertIn('<span class="st STALE">STALE</span>', row)
        self.assertIn("law_params changed", row)

    def test_recorded_chip_on_every_recorded_fixture(self):
        for name in sorted(recorded_names()):
            els = self.run_card("?fixtures/" + name, "--click-in", "views:1")[1]["els"]
            self.assertEqual(els["method"]["text"], "recorded", name)

    def test_missing_pipeline_file_degrades_to_a_message(self):
        with tempfile.TemporaryDirectory() as d:
            shutil.copy(FIXTURES / "verdict-recorded-toy.json", Path(d) / "verdict-recorded-toy.json")
            snaps = self.run_card("", "--click-in", "views:1", fixtures_dir=d)
        els = snaps[1]["els"]
        self.assertIn("pipeline.json", els["how"]["text"])
        self.assertEqual(els["scope"]["children"], [])                       # no slice roles → no scope toggle
        self.assertEqual(len(self.rows(snaps[0])), fixtures()["verdict-recorded-toy.json"]["summary"]["total"])

    def test_how_view_is_cleared_with_the_card(self):
        snaps = self.run_card("", "--click", "5", "--click-in", "views:1", "--fail",
                              "fixtures/verdict-mock-slice.json", "--click", "1")
        doc = fixtures()["verdict-recorded-toy.json"]
        self.assertIn(f"{doc['summary']['total']}", snaps[2]["els"]["how"]["text"])
        self.assertNotIn("Not conformant", snaps[3]["els"]["how"]["text"])
        self.assertIn("no card", snaps[3]["els"]["how"]["text"])


if __name__ == "__main__":
    unittest.main()
