"""Serve the result card (TK-5): validate every fixture with app.contracts, then serve on 127.0.0.1:8766.

    ./run.sh serve                          # = python3 -m app.web.serve
    python3 -m app.web.serve --check        # validate the fixtures only
    PORT=9000 ./run.sh serve                # or --port 9000; --host to bind elsewhere

Only `/`, `/index.html` and `/fixtures/<name>.json` are served, always with `Cache-Control: no-store`. Everything
else is 404, so the card can read nothing but Verdict fixtures. An invalid fixture stops the server before it
starts: a card must never show a document the contract rejects.
"""
import argparse
import json
import os
import re
import sys
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

from app.contracts import ContractError, validate_verdict

WEB = Path(__file__).resolve().parent
FIXTURES = WEB / "fixtures"
DEFAULT_PORT = 8766
_ALLOWED = re.compile(r"^/(?:index\.html)?$|^/fixtures/[A-Za-z0-9_.-]+\.json$")


def check(fixtures=FIXTURES):
    """[(name, error or None)] for every fixtures/*.json. Valid means validate_verdict accepts it."""
    out = []
    for f in sorted(Path(fixtures).glob("*.json")):
        try:
            validate_verdict(json.loads(f.read_text(encoding="utf-8")))
            out.append((f.name, None))
        except (ContractError, OSError, ValueError) as e:
            out.append((f.name, str(e) or type(e).__name__))
    return out


class CardHandler(SimpleHTTPRequestHandler):
    def _allowed(self):
        path = urlsplit(self.path).path
        return bool(_ALLOWED.match(path)) and ".." not in path

    def do_GET(self):
        if not self._allowed():
            self.send_error(404, "the card serves index.html and fixtures/*.json only")
            return
        super().do_GET()

    def do_HEAD(self):
        if not self._allowed():
            self.send_error(404)
            return
        super().do_HEAD()

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()


def make_server(host="127.0.0.1", port=DEFAULT_PORT, web=WEB):
    return ThreadingHTTPServer((host, port), partial(CardHandler, directory=str(web)))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Serve the Tekigō result card.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", DEFAULT_PORT)))
    ap.add_argument("--check", action="store_true", help="validate the fixtures and exit")
    a = ap.parse_args(argv)
    results = check(FIXTURES)
    for name, err in results:
        print(f"{'ok' if err is None else 'FAIL':5} fixtures/{name}" + ("" if err is None else f": {err}"))
    bad = [n for n, e in results if e is not None]
    if not results:
        print(f"FAIL no fixtures in {FIXTURES}; run: python3 -m app.web.make_fixtures", file=sys.stderr)
        return 2
    if bad:
        print(f"FAIL {len(bad)} invalid fixture(s); not serving a card the contract rejects", file=sys.stderr)
        return 2
    if a.check:
        return 0
    httpd = make_server(a.host, a.port)
    print(f"result card → http://{a.host}:{httpd.server_address[1]}/  ({len(results)} fixtures, Ctrl-C to stop)",
          flush=True)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
