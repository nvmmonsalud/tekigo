"""Import source snapshots and check them against the fixed workflow reference."""
import argparse
from email import policy
from email.parser import BytesParser
import hashlib
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path, PurePosixPath
import re
import secrets
import shutil
import tempfile
from urllib.parse import unquote, urlsplit
import uuid

import record_workflow as analyzer

DOCS = analyzer.ROOT / "docs"
DEFAULT_STORE = Path(os.environ.get("TEKIGO_WORKSPACE", Path.home() / "Tekigo" / "imports"))
FILE_LIMIT = 5000
BYTE_LIMIT = 64 * 1024 * 1024
IGNORED = {"node_modules", "__pycache__", "venv", "dist", "build", "coverage"}
SUFFIXES = analyzer.SOURCE_SUFFIXES | {".json", ".toml", ".yaml", ".yml", ".txt", ".md", ".ini", ".cfg", ".csv"}
RUN_ID = re.compile(r"[0-9a-f]{32}\Z")


def clean_path(name):
    parts = name.split("/")
    if not name or any(p in {"", ".", ".."} for p in parts) or "\\" in name or any(ord(c) < 32 for c in name):
        raise ValueError("Invalid relative file path.")
    return PurePosixPath(*parts)


def include(path):
    return (not any(p.startswith(".") or p in IGNORED for p in path.parts)
            and path.suffix.lower() in SUFFIXES)


def copy_sources(source, dest):
    total = count = 0
    for root, dirs, files in os.walk(source, followlinks=False):
        dirs[:] = sorted(d for d in dirs if not d.startswith(".") and d not in IGNORED
                         and not (Path(root) / d).is_symlink())
        for name in sorted(files):
            f = Path(root) / name
            relative = f.relative_to(source)
            if f.is_symlink() or not f.is_file() or not include(relative):
                continue
            clean_path(relative.as_posix())
            total += f.stat().st_size
            count += 1
            if total > BYTE_LIMIT or count > FILE_LIMIT:
                raise ValueError("Source selection exceeds 64 MiB or 5,000 files.")
            dst = dest / relative
            dst.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(f, dst)
    if not count:
        raise ValueError("No supported source or configuration files were selected.")


def package_for(src, relative):
    if relative:
        pkg = src if relative == "." else src / clean_path(relative)
        if not pkg.is_dir() or not any(pkg.rglob("*.py")):
            raise ValueError("The specified Python package was not found in the selected source.")
        return pkg
    for candidate in (src / "jidou_kit", src / "jidou-kit/jidou_kit"):
        if (candidate / "__init__.py").is_file():
            return candidate
    matches = [f.parent for f in src.rglob("__init__.py") if f.parent.name == "jidou_kit"]
    if len(matches) == 1:
        return matches[0]
    roots = [d for d in src.iterdir() if d.is_dir() and (d / "__init__.py").is_file() and d.name != "tests"]
    if len(roots) == 1:
        return roots[0]
    if len(matches) > 1 or len(roots) > 1:
        raise ValueError("Multiple packages found. Enter the product package path relative to the selected folder.")
    return src


def fixed_catalog():
    catalog = json.loads((analyzer.DATA / "catalog.json").read_text(encoding="utf-8"))
    pdf = analyzer.ROOT / "data/raw/workflow" / catalog["source"]
    if hashlib.sha256(pdf.read_bytes()).hexdigest() != catalog["sha256"]:
        raise ValueError("Fixed reference changed. Review the bundled activity catalog.")
    return catalog


def import_source(store, source, package=None, execute=False, source_label=None, parent=None):
    """Ingestion entry point shared by the manual form, CLI and future providers."""
    source, store = source.resolve(), store.resolve()
    if not source.is_dir():
        raise ValueError("A source folder is required.")
    if source == store or source in store.parents:
        raise ValueError("Choose a workspace outside the selected source tree.")
    catalog = fixed_catalog()
    store.mkdir(parents=True, exist_ok=True)
    run_id = uuid.uuid4().hex
    with tempfile.TemporaryDirectory(prefix=".staging-", dir=store) as temp:
        run = Path(temp) / "snapshot"
        src = run / "source"
        src.mkdir(parents=True)
        copy_sources(source, src)
        files = sorted(f for f in src.rglob("*") if f.is_file())
        fingerprint = hashlib.sha256()
        for f in files:
            fingerprint.update(f.relative_to(src).as_posix().encode() + b"\0" + hashlib.sha256(f.read_bytes()).digest())
        pkg = package_for(src, package)
        meta = {"id": run_id, "document": catalog["source"], "documentHash": catalog["sha256"],
                "source": source_label or source.name, "sourceHash": fingerprint.hexdigest(),
                "fileCount": len(files), "state": "needs-python-adapter", "package": pkg.relative_to(src).as_posix()}
        if parent:
            meta["parent"] = parent
        profile = analyzer.checks.read_profile(src, catalog)
        meta["project"] = profile.get("project", meta["source"])
        has_python = any(pkg.rglob("*.py"))
        if execute and not has_python:
            raise ValueError("Python tests require a Python source package.")
        kit = pkg.parent if pkg != src else src
        if execute and not (kit / "tests").is_dir():
            raise ValueError("A tests folder beside the product package is required for --run-tests.")
        docs = run / "docs"
        target = docs / "workflow"
        target.mkdir(parents=True)
        (target / "catalog.json").write_text(json.dumps(catalog, ensure_ascii=False, indent=2), encoding="utf-8")
        inventory = [f.relative_to(run).as_posix() for f in files if f.suffix.lower() in analyzer.SOURCE_SUFFIXES]
        meta["state"] = "tested" if execute else "indexed" if has_python else "inventory"
        baseline = None
        for old in history(store):
            if (old.get("project", old["source"]), old["documentHash"], old["state"], old["package"]) == (
                    meta["project"], meta["documentHash"], meta["state"], meta["package"]):
                previous = store / old["id"] / "docs/workflow/coverage.js"
                if previous.is_file():
                    baseline = read_report(previous)
                    break
        analysis_root = run
        if execute:
            analysis_root = Path(temp) / "test-run"
            shutil.copytree(src, analysis_root / "source")
            kit = analysis_root / kit.relative_to(run)
            pkg = analysis_root / pkg.relative_to(run)
        report = analyzer.build(catalog, kit, pkg, analysis_root, inventory, "manual import", execute, meta, profile=profile, baseline=baseline)
        (target / "coverage.js").write_text(report, encoding="utf-8")
        for name in ("workflow-dashboard.html", "workflow-dashboard.md"):
            shutil.copyfile(DOCS / name, docs / name)
        (run / "import.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        run.rename(store / run_id)
    return meta


def read_report(path):
    return json.loads(path.read_text(encoding="utf-8").removeprefix("const workflowCoverage = ").removesuffix(";\n"))


def reanalyze(store, run_id):
    if not RUN_ID.fullmatch(run_id):
        raise ValueError("Unknown import ID.")
    base = store / run_id
    meta = json.loads((base / "import.json").read_text(encoding="utf-8"))
    return import_source(store, base / "source", meta["package"], True, meta["source"], run_id)


def history(store):
    if not store.exists():
        return []
    files = sorted((p / "import.json" for p in store.iterdir() if RUN_ID.fullmatch(p.name) and (p / "import.json").is_file()),
                   key=lambda p: p.stat().st_mtime_ns, reverse=True)
    return [json.loads(f.read_text(encoding="utf-8")) for f in files]


def serve(store, port):
    reference = fixed_catalog()
    example_sources = set(read_report(analyzer.DATA / "coverage.js")["files"])
    token = secrets.token_urlsafe(24)
    class Handler(BaseHTTPRequestHandler):
        def log_message(self, *args):
            pass

        def send_bytes(self, body, mime, status=200):
            self.send_response(status)
            self.send_header("Content-Type", mime)
            self.send_header("Content-Length", str(len(body)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def json_reply(self, obj, status=200):
            self.send_bytes(json.dumps(obj, ensure_ascii=False).encode(), "application/json; charset=utf-8", status)

        def do_GET(self):
            if self.headers.get("Host") not in {f"127.0.0.1:{self.server.server_port}", f"localhost:{self.server.server_port}"}:
                return self.send_error(403)
            path = unquote(urlsplit(self.path).path)
            if path == "/":
                return self.send_bytes((DOCS / "workflow-import.html").read_bytes(), "text/html; charset=utf-8")
            if path.startswith("/example/"):
                name = path.removeprefix("/example/")
                allowed = {"docs/workflow-dashboard.html": "text/html", "docs/workflow-dashboard.md": "text/plain",
                           "docs/workflow/coverage.js": "text/javascript", "docs/workflow/catalog.json": "application/json"}
                target = analyzer.ROOT / name
                mime = allowed.get(name)
                if not mime and name in example_sources:
                    mime = "text/plain"
                if not mime or not target.is_file() or not target.resolve().is_relative_to(analyzer.ROOT):
                    return self.send_error(404)
                return self.send_bytes(target.read_bytes(), mime + "; charset=utf-8")
            if path == "/api/workspace":
                info = {"token": token, "reference": {"name": reference["source"], "hash": reference["sha256"]}}
                if urlsplit(self.path).query == "view=import":
                    info["businesses"] = [{"id": "0", "ja": "共通", "en": "Common"}] + [{key: flow[key] for key in ("id", "ja", "en")} for flow in reference["flows"]]
                else:
                    info["imports"] = history(store)
                return self.json_reply(info)
            parts = path.strip("/").split("/")
            if len(parts) < 4 or parts[0] != "imports" or not RUN_ID.fullmatch(parts[1]):
                return self.send_error(404)
            try:
                relative = clean_path("/".join(parts[2:]))
            except ValueError:
                return self.send_error(404)
            mime = {"docs/workflow-dashboard.html": "text/html", "docs/workflow/coverage.js": "text/javascript",
                    "docs/workflow-dashboard.md": "text/plain", "docs/workflow/catalog.json": "application/json"}.get(str(relative))
            if relative.parts[0] == "source":
                mime = "text/plain"
            target = store / parts[1] / relative
            if not mime or not target.is_file() or not target.resolve().is_relative_to((store / parts[1]).resolve()):
                return self.send_error(404)
            if str(relative) in {"docs/workflow-dashboard.html", "docs/workflow-dashboard.md"}:
                target = DOCS / relative.name
            if str(relative) == "docs/workflow/coverage.js":
                report = read_report(target)
                refresh_features = "requirements" not in report or "features" not in report
                upgrade = refresh_features or "verification" not in report or "shared" not in report
                if refresh_features or "shared" not in report:
                    run = store / parts[1]
                    source = run / "source"
                    package = source / report["importInfo"]["package"]
                    kit = package.parent if package != source else source
                    if refresh_features:
                        report["requirements"], report["features"] = analyzer.implementation_catalog(kit, package, run, report["functions"])
                    if "shared" not in report:
                        report["shared"] = analyzer.shared.report(report, package, run)
                if "verification" not in report:
                    report["verification"] = analyzer.checks.verification(report, {}, [])
                    for flow, ref in zip(report["flows"], reference["flows"]):
                        for branch, current in zip(flow["branches"], ref["branches"]):
                            branch["acceptance"] = current["acceptance"]
                    report["legacy"] = True
                if upgrade:
                    script = "const workflowCoverage = " + json.dumps(report, ensure_ascii=False) + ";\n"
                    return self.send_bytes(script.encode(), mime + "; charset=utf-8")
            return self.send_bytes(target.read_bytes(), mime+"; charset=utf-8")

        def do_POST(self):
            if self.path != "/api/import" or not secrets.compare_digest(self.headers.get("X-Import-Token", ""), token):
                return self.send_error(403)
            try:
                size = int(self.headers.get("Content-Length", "0"))
                if not 0 < size <= BYTE_LIMIT:
                    return self.json_reply({"error":"Select at most 64 MiB per import."}, 413)
                content_type = self.headers.get("Content-Type", "")
                if not content_type.startswith("multipart/form-data;"):
                    raise ValueError("Expected file form data.")
                message = BytesParser(policy=policy.default).parsebytes(
                    b"Content-Type: "+content_type.encode("ascii")+b"\r\n\r\n"+self.rfile.read(size))
                with tempfile.TemporaryDirectory(prefix="tekigo-upload-") as temp:
                    root = Path(temp)
                    src = root / "source"
                    src.mkdir()
                    count = 0
                    fields = {}
                    for part in message.iter_parts():
                        name = part.get_param("name", header="Content-Disposition")
                        blob = part.get_payload(decode=True)
                        if name == "sourceFile":
                            rel = clean_path(part.get_filename() or "")
                            if not include(rel):
                                continue
                            count += 1
                            if count > FILE_LIMIT:
                                raise ValueError("Select at most 5,000 source files.")
                            dst = src / rel
                            dst.parent.mkdir(parents=True, exist_ok=True)
                            with dst.open("xb") as out:
                                out.write(blob)
                        elif name in ("package", "sourceName"):
                            fields[name] = blob.decode()
                        else:
                            raise ValueError("Only source files and source settings are accepted.")
                    if not count:
                        raise ValueError("Select a source directory.")
                    item = import_source(store, src, fields.get("package"), source_label=fields.get("sourceName"))
                self.json_reply(item, 201)
            except (ValueError, OSError, SyntaxError, TypeError, KeyError) as e:
                self.json_reply({"error": str(e)}, HTTPStatus.BAD_REQUEST)

    with ThreadingHTTPServer(("127.0.0.1", port), Handler) as server:
        print(f"Manual imports: http://127.0.0.1:{server.server_port}/", flush=True)
        server.serve_forever()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workspace", type=Path, default=DEFAULT_STORE)
    sub = parser.add_subparsers(dest="action", required=True)
    web = sub.add_parser("serve")
    web.add_argument("--port", type=int, default=8791)
    cmd = sub.add_parser("import")
    cmd.add_argument("--source", type=Path, required=True)
    cmd.add_argument("--package")
    cmd.add_argument("--run-tests", action="store_true", help="execute the trusted snapshot's Python unittest suite")
    saved = sub.add_parser("analyze", help="analyze a previously imported snapshot")
    saved.add_argument("id")
    saved.add_argument("--run-tests", action="store_true", required=True, help="execute this trusted snapshot's unittest suite")
    args = parser.parse_args()
    if args.action == "serve":
        return serve(args.workspace.resolve(), args.port)
    try:
        if args.action == "analyze":
            item = reanalyze(args.workspace, args.id)
        else:
            item = import_source(args.workspace, args.source, args.package, args.run_tests)
    except (ValueError, OSError, SyntaxError) as e:
        parser.exit(2, str(e) + "\n")
    print(json.dumps(item, ensure_ascii=False, indent=2))
    if item["state"] in {"indexed", "tested", "inventory"}:
        print(args.workspace.resolve() / item["id"] / "docs/workflow-dashboard.html")


if __name__ == "__main__":
    main()
