"""Serve the result card (TK-5): validate every fixture with app.contracts, then serve on 127.0.0.1:8766.

    ./run.sh serve                          # = python3 -m app.web.serve
    python3 -m app.web.serve --check        # validate the fixtures only
    PORT=9000 ./run.sh serve                # or --port 9000; --host to bind elsewhere

Only `/`, `/index.html` and `/fixtures/<name>.json` are served, always with `Cache-Control: no-store`. Everything
else is 404, so the card can read nothing but Verdict fixtures. An invalid fixture stops the server before it
starts: a card must never show a document the contract rejects. `pipeline.json` and `gloss_en.json` (TK-5c) are
not Verdicts and pass their own gates in app/web/make_fixtures.py instead.

A served file must be a regular file reached from the resolved web root with no symlink at any step (the file,
`fixtures/`, or `index.html`). That is checked at preflight and again, race-free, when each request opens the file.
"""
import argparse
import json
import os
import re
import stat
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


_NOFOLLOW = getattr(os, "O_NOFOLLOW", 0)
_DIR_FD = os.open in os.supports_dir_fd and bool(_NOFOLLOW)


def open_regular(root, *parts):
    """(binary file, stat) for root/parts, or OSError unless it is a regular file with no symlink below root.

    Walks one component at a time with O_NOFOLLOW relative to the parent's fd, so a link swapped in after any
    earlier check is refused rather than followed. `root` itself is resolved first (it may sit under /var etc.).
    """
    root = Path(root).resolve()
    if _DIR_FD:
        fd = os.open(str(root), os.O_RDONLY | getattr(os, "O_DIRECTORY", 0))
        try:
            for part in parts[:-1]:
                nxt = os.open(part, os.O_RDONLY | _NOFOLLOW | getattr(os, "O_DIRECTORY", 0), dir_fd=fd)
                os.close(fd)
                fd = nxt
            ffd = os.open(parts[-1], os.O_RDONLY | _NOFOLLOW | getattr(os, "O_NONBLOCK", 0), dir_fd=fd)
        finally:
            os.close(fd)
    else:                                                  # no dir_fd (e.g. Windows): resolve, then compare
        p = root.joinpath(*parts)
        if p.resolve() != p or os.path.islink(p):
            raise OSError(f"{p} goes through a symlink")
        ffd = os.open(str(p), os.O_RDONLY | getattr(os, "O_BINARY", 0))
    st = os.fstat(ffd)
    if not stat.S_ISREG(st.st_mode):
        os.close(ffd)
        raise OSError("not a regular file")
    return os.fdopen(ffd, "rb"), st


def _validator(name):
    """Every fixtures/*.json is a Verdict, except the card's two data files (TK-5c), which have their own gate."""
    from app.web import make_fixtures as MF
    data = {"pipeline.json": MF.validate_pipeline, **MF.HANDWRITTEN}
    return data.get(name, validate_verdict)


def check(fixtures=FIXTURES):
    """[(name, error or None)] for every fixtures/*.json. Valid means a regular file (no symlink) that
    validate_verdict accepts (or, for pipeline.json / gloss_en.json, their own validator)."""
    out = []
    for f in sorted(Path(fixtures).glob("*.json")):
        try:
            fh, _ = open_regular(fixtures, f.name)
        except OSError:
            out.append((f.name, "not a regular file inside fixtures/ (symlinks are never served)"))
            continue
        try:
            with fh:
                _validator(f.name)(json.loads(fh.read().decode("utf-8")))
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

    def send_head(self):
        # Replaces SimpleHTTPRequestHandler's translate_path + open(): only the allow-listed file, opened safely.
        path = urlsplit(self.path).path
        parts = ("index.html",) if path in ("/", "/index.html") else tuple(path.lstrip("/").split("/"))
        try:
            f, st = open_regular(self.directory, *parts)
        except OSError:
            self.send_error(404, "the card serves regular files only, never through a symlink")
            return None
        self.send_response(200)
        self.send_header("Content-Type", self.guess_type(parts[-1]))
        self.send_header("Content-Length", str(st.st_size))
        self.end_headers()
        return f

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()


def make_server(host="127.0.0.1", port=DEFAULT_PORT, web=WEB):
    return ThreadingHTTPServer((host, port), partial(CardHandler, directory=str(Path(web).resolve())))


def main(argv=None):
    ap = argparse.ArgumentParser(description="Serve the Tekigō result card.")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=int(os.environ.get("PORT", DEFAULT_PORT)))
    ap.add_argument("--check", action="store_true", help="validate the fixtures and exit")
    a = ap.parse_args(argv)
    if Path(FIXTURES).is_symlink():
        print(f"FAIL {FIXTURES} is a symlink; the card serves only a real fixtures/ directory", file=sys.stderr)
        return 2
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
