"""Gate: every adopted 機能ID function is reachable from a product front door, and the dispatcher exposes nothing
beyond the mapped whitelist. A function that only its own tests can call is not a working function of the system.

Run: python3 -m unittest tools/test_reachability.py   (from the repo root)
"""
import contextlib, io, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import reachability  # noqa: E402


class Reachability(unittest.TestCase):
    def run_check(self, spec):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            rc = reachability.main(["--spec", spec, "--check"])
        return rc, out.getvalue()

    def test_every_adopted_function_reaches_a_front_door_v20(self):
        rc, out = self.run_check("v2.0")
        self.assertEqual(rc, 0, out[-3000:])
        self.assertIn("dispatcher: jidou_kit/app.py", out)

    def test_dispatcher_whitelist_equals_adopted_mapping(self):
        sys.path.insert(0, str(ROOT / "jidou-kit"))
        from jidou_kit import app
        refs = reachability.adopted_refs("v2.0")
        self.assertEqual(set(app.OPERATIONS.values()), set(refs))


if __name__ == "__main__":
    unittest.main()
