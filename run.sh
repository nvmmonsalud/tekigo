#!/usr/bin/env bash
# Tekigō — one command for every lane. Run from anywhere; it cds to the repo root.
#
#   ./run.sh selftest          contract selftest (app/contracts.py) + the app/ unit tests
#   ./run.sh diff A B [--out F] diff two spec versions (v1.1, v2.0, … or paths); prints the summary
#   ./run.sh factory plan|revise|replay ...   factory driver (TK-6, app/factory.py)
#   ./run.sh prove ...         prover (TK-4)
#   ./run.sh serve             result card (TK-5) on http://127.0.0.1:8766 (PORT=… to change); validates fixtures first
set -euo pipefail
cd "$(dirname "$0")"
PY="${PYTHON:-python3}"
CMD="${1:-selftest}"; shift || true

spec_path() { if [ -f "$1" ]; then echo "$1"; else echo "data/spec/$1.json"; fi; }

selftest() {
  "$PY" -m app.contracts --selftest
  "$PY" -m unittest discover -s app/tests -t . -q
}

diff_cmd() {
  [ $# -ge 2 ] || { echo "usage: ./run.sh diff A B [--out FILE]" >&2; exit 2; }
  local a b; a="$(spec_path "$1")"; b="$(spec_path "$2")"; shift 2
  for f in "$a" "$b"; do [ -f "$f" ] || { echo "no such spec: $f" >&2; exit 2; }; done
  "$PY" -m app.contracts Spec "$a" >/dev/null
  "$PY" -m app.contracts Spec "$b" >/dev/null
  if [ $# -eq 0 ]; then set -- --out "$(mktemp -t tekigo-diff.XXXXXX)"; fi
  "$PY" tools/diff_spec.py "$a" "$b" "$@"
}

stub() { echo "$1: not implemented yet ($2). A stub is never a pass." >&2; exit 3; }

case "$CMD" in
  selftest) selftest ;;
  diff)     diff_cmd "$@" ;;
  factory)  "$PY" -m app.factory "$@" ;;
  prove)    "$PY" -m app.prover "$@" ;;
  serve)    exec "$PY" -m app.web.serve "$@" ;;
  *)        echo "unknown command: $CMD (selftest|diff|factory|prove|serve)" >&2; exit 2 ;;
esac
