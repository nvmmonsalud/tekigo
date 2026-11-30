"""TK-6 factory driver: plan / revise / replay. Offline, stdlib only, empty-HOME safe."""
import ast
import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from app import factory as F
from app.contracts import ContractError, validate_mapping

ROOT = Path(__file__).resolve().parents[2]
SLICE = json.loads((ROOT / "data" / "spec" / "slice.json").read_text(encoding="utf-8"))
ROLE = {it["id"]: it["role"] for it in SLICE["items"]}

PLAN = F.build_plan("v1.1", F.DEFAULT_SLICE, F.DEFAULT_PARAMS, "general")
REVISE = F.build_revise("v1.1", "v2.0")


def ids_of(doc):
    return [e["id"] for it in doc["work_items"] for e in it["ids"]]


def entry(doc, fid):
    return next(e for it in doc["work_items"] for e in it["ids"] if e["id"] == fid)


def item_of(doc, fid):
    return next(it for it in doc["work_items"] if any(e["id"] == fid for e in it["ids"]))


class PlanPinned(unittest.TestCase):
    def test_committed_plan_matches_generator(self):
        self.assertEqual((ROOT / "factory" / "plan.json").read_text(encoding="utf-8"), F.render(PLAN),
                         "factory/plan.json is stale: run python3 -m app.factory plan")

    def test_deterministic(self):
        again = F.build_plan("v1.1", F.DEFAULT_SLICE, F.DEFAULT_PARAMS, "general")
        self.assertEqual(F.render(PLAN), F.render(again))

    def test_pinned_shape(self):
        self.assertEqual(PLAN["counts"], {"work_items": 6, "ids": 41, "by_class": {"required": 23, "optional": 18},
                                          "excluded": 22, "must_not_implement": 1, "audit_not_planned": 7})
        self.assertEqual([it["key"] for it in PLAN["work_items"]],
                         ["027-1.1", "027-1.2", "027-2.3", "027-5.2", "027-5.3", "027-6.2"])

    def test_no_timestamps_or_absolute_paths(self):
        text = F.render(PLAN)
        self.assertNotIn(str(ROOT), text)
        self.assertNotIn("generated_at", text)


class PlanScope(unittest.TestCase):
    def test_only_build_role(self):
        self.assertTrue(all(ROLE[i] == "build" for i in ids_of(PLAN)))

    def test_every_live_build_id_is_planned_or_excluded_with_reason(self):
        v11 = {r["id"]: r for r in json.loads((ROOT / "data/spec/v1.1.json").read_text(encoding="utf-8"))["requirements"]}
        planned, excluded = set(ids_of(PLAN)), {x["id"]: x["reason"] for x in PLAN["excluded"]}
        for i, role in ROLE.items():
            if role != "build":
                self.assertNotIn(i, planned)
                continue
            if i in v11 and v11[i]["class"]["general"] in ("required", "optional"):
                self.assertIn(i, planned)
            else:
                self.assertIn(i, excluded)

    def test_audit_and_dead_rows_never_planned(self):
        for doc in (PLAN, REVISE, F.build_plan("v2.0")):
            got = set(ids_of(doc))
            self.assertFalse(got & {i for i, r in ROLE.items() if r == "audit"})
            self.assertFalse(got & {"0270023", "0270074", "0270321"})
            self.assertNotIn("0270212", got)

    def test_one_work_item_per_chukoumoku(self):
        for it in PLAN["work_items"]:
            self.assertEqual(len({tuple(F.section_key(it["section"][1]))}), 1)
            self.assertEqual(it["key"], f"027-{F.section_key(it['section'][1])[0]}")

    def test_classes_follow_the_spec_version(self):
        self.assertEqual(entry(PLAN, "0270365")["class"], "optional")         # v1.1 ○, v2.0 ◎
        self.assertEqual(entry(F.build_plan("v2.0"), "0270365")["class"], "required")

    def test_v2_plan(self):
        p = F.build_plan("v2.0")
        got = set(ids_of(p))
        self.assertTrue({"0270410", "0270412", "0270396", "0270394"} <= got)
        self.assertFalse({"0270195", "0270204", "0270435"} & got)            # removed / ー for general
        self.assertIn("027-2.5", [it["key"] for it in p["work_items"]])

    def test_every_municipality_type(self):
        for m in F.MUNICIPALITY_TYPES:
            p = F.build_plan("v1.1", municipality=m)
            self.assertEqual(p["municipality_type"], m)
            for it in p["work_items"]:
                self.assertTrue(all(e["class"] in ("required", "optional") for e in it["ids"]))

    def test_bad_municipality(self):
        with self.assertRaises(F.FactoryError):
            F.build_plan("v1.1", municipality="village")


class PlanContent(unittest.TestCase):
    def test_must_not_list_in_every_item(self):
        self.assertEqual([m["id"] for m in PLAN["must_not_implement"]], ["0270063"])
        for doc in (PLAN, REVISE):
            for it in doc["work_items"]:
                self.assertIn("`0270063`", it["issue"]["description"])
                self.assertIn("### Must NOT implement", it["issue"]["description"])

    def test_description_names_every_citation(self):
        for it in PLAN["work_items"]:
            d = it["issue"]["description"]
            for e in it["ids"]:
                self.assertIn(f"`機能ID: {e['id']}`", d)
            self.assertIn("intake checker", d)
            self.assertIn(F.CITATION_RULE, d)

    def test_law_linked_ids_carry_params_oracle_and_mutants(self):
        e = entry(PLAN, "0270201")
        self.assertEqual(e["law_params"], ["age_reckoning", "amount_by_age_and_order", "eligible_child_age_cap",
                                           "third_child_sibling_rule"])
        self.assertIn("monthly_amount", e["oracle"])
        self.assertIn("age_cap_plus_one", e["mutants"])
        d = item_of(PLAN, "0270201")["issue"]["description"]
        self.assertIn("must agree with the reference oracle", d)
        self.assertIn("generate_households", d)
        self.assertEqual(entry(PLAN, "0270203")["oracle"], ["check_application", "required_documents"])
        self.assertIn("missing_document_accepted", entry(PLAN, "0270203")["mutants"])

    def test_non_law_items_have_no_oracle(self):
        e = entry(PLAN, "0270199")
        self.assertEqual((e["law_params"], e["oracle"], e["mutants"]), ([], [], []))
        self.assertNotIn("reference oracle", item_of(PLAN, "0270273")["issue"]["description"])

    def test_law_block_cites_sources(self):
        lp = item_of(PLAN, "0270201")["law_params"]
        self.assertEqual(sorted(lp), sorted({p for e in item_of(PLAN, "0270201")["ids"] for p in e["law_params"]}))
        self.assertIn("required_documents", lp)                     # 0270203 shares the 1.1 work item
        for p in lp.values():
            self.assertTrue(all(en["source_url"].startswith(("https://", "UNVERIFIED")) for en in p["entries"]))

    def test_oracle_map_covers_every_param_and_functions_exist(self):
        import oracle.jidouteate as J
        params = json.loads(F.DEFAULT_PARAMS.read_text(encoding="utf-8"))
        names = {k for k in params if k != "schema_version"}
        self.assertEqual(set(F.ORACLE_CHECKS["027"]["params"]), names)
        for fns in F.ORACLE_CHECKS["027"]["params"].values():
            for fn in fns:
                self.assertTrue(callable(getattr(J, fn)), fn)

    def test_titles(self):
        for it in PLAN["work_items"]:
            self.assertLessEqual(len(it["issue"]["title"]), 200)
            self.assertIn(it["key"], it["issue"]["title"])
        self.assertEqual(PLAN["work_items"][2]["issue"]["title"],
                         "Tekigō build 027-2.3 額改定要件審査 (児童手当 v1.1, general): 1 機能ID")


class ValidatePlan(unittest.TestCase):
    def test_rejects_dead_row(self):
        bad = copy.deepcopy(PLAN)
        bad["work_items"][0]["ids"].append(dict(bad["work_items"][0]["ids"][0], id="0270023"))
        with self.assertRaises(F.FactoryError):
            F.validate_plan(bad)

    def test_rejects_missing_citation_instruction(self):
        bad = copy.deepcopy(PLAN)
        it = bad["work_items"][0]
        it["issue"]["description"] = it["issue"]["description"].replace("機能ID: 0270199", "0270199")
        with self.assertRaises(F.FactoryError):
            F.validate_plan(bad)

    def test_rejects_duplicate_id_and_forbidden(self):
        bad = copy.deepcopy(PLAN)
        bad["work_items"][1]["ids"].append(bad["work_items"][0]["ids"][0])
        with self.assertRaises(F.FactoryError):
            F.validate_plan(bad)
        bad = copy.deepcopy(PLAN)
        bad["work_items"][0]["ids"].append(dict(bad["work_items"][0]["ids"][0], id="0270063"))
        with self.assertRaises(F.FactoryError):
            F.validate_plan(bad)


class Revise(unittest.TestCase):
    def test_committed_revise_matches_generator(self):
        self.assertEqual((ROOT / "factory" / "revise_v1.1_v2.0.json").read_text(encoding="utf-8"), F.render(REVISE),
                         "factory/revise_v1.1_v2.0.json is stale: run python3 -m app.factory revise")

    def test_pinned_counts(self):
        self.assertEqual(REVISE["counts"], {"work_items": 6, "affected_ids": 31,
                                            "by_action": {"implement": 13, "re-prove": 10, "retire": 8},
                                            "carried_forward": 23, "must_not_implement": 1, "audit_not_planned": 7})

    def test_affected_only(self):
        got = set(ids_of(REVISE))
        self.assertFalse(got & set(REVISE["carried_forward"]))
        self.assertEqual(len(got) + len(REVISE["carried_forward"]),
                         len(set(ids_of(PLAN)) | set(ids_of(F.build_plan("v2.0")))))
        self.assertIn("0270199", REVISE["carried_forward"])

    def test_law_change_without_text_change_is_caught(self):
        e = entry(REVISE, "0270201")                    # text identical in v1.1 and v2.0; law changed 2024-10-01
        self.assertEqual(e["action"], "re-prove")
        self.assertNotIn("requirement text changed", e["changes"])
        self.assertEqual(e["law_params_changed"], ["amount_by_age_and_order", "eligible_child_age_cap",
                                                   "third_child_sibling_rule"])
        self.assertNotIn("age_reckoning", REVISE["law_params_changed"])
        self.assertEqual(REVISE["law_params_changed"]["income_limit"]["to"]["value"], None)

    def test_renumbered_and_retired(self):
        old, new = entry(REVISE, "0270195"), entry(REVISE, "0270393")
        self.assertEqual((old["action"], old["renumbered_to"]), ("retire", "0270393"))
        self.assertEqual((new["action"], new["renumbered_from"]), ("implement", "0270195"))
        d = item_of(REVISE, "0270195")["issue"]["description"]
        self.assertIn("Stop citing these (retired): `0270195`", d)
        self.assertNotIn("`機能ID: 0270195`,", d)
        e = entry(REVISE, "0270280")                    # renumbered to 0270435, which is ー for general
        self.assertEqual(e["action"], "retire")
        self.assertIn("do not re-implement", e["changes"][0])
        self.assertNotIn("0270435", ids_of(REVISE))

    def test_class_and_text_changes(self):
        self.assertTrue(any("now ◎" in c for c in entry(REVISE, "0270365")["changes"]))
        e = entry(REVISE, "0270284")
        self.assertEqual((e["class_from"], e["class"]), ("required", "optional"))
        self.assertIn("requirement text changed", entry(REVISE, "0270202")["changes"])
        self.assertIn("text_from", entry(REVISE, "0270202"))

    def test_struck_rows_never_emitted(self):
        text = F.render(REVISE)
        for i in ("0270023", "0270074", "0270321"):
            self.assertNotIn(i, text)

    def test_diff_integrity(self):
        with tempfile.TemporaryDirectory() as t:
            d = json.loads((ROOT / "data/spec/diff_v1.1_v2.0.json").read_text(encoding="utf-8"))
            d["from_sha256"] = "0" * 64
            p = Path(t) / "diff.json"
            p.write_text(json.dumps(d), encoding="utf-8")
            with self.assertRaises(F.FactoryError):
                F.build_revise("v1.1", "v2.0", diff_path=p)

    def test_law_changes_window(self):
        params = {"x": [{"effective_from": "2022-10-01", "value": 1}, {"effective_from": "2024-10-01", "value": 2}],
                  "y": [{"effective_from": "2020-01-01", "value": 1}],
                  "z": [{"effective_from": "2024-10-01", "value": 5}]}
        got = F.law_changes(params, "2023-03-31", "2024-10-31")
        self.assertEqual(sorted(got), ["x", "z"])
        self.assertIsNone(got["z"]["from"])
        self.assertEqual(F.law_changes(params, "2023-03-31", "2024-09-30"), {})


def make_record(layer, key, mapping, files, retire=None, **extra):
    d = Path(layer) / key
    for rel, text in files.items():
        p = d / "files" / rel
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(text, encoding="utf-8")
    d.mkdir(parents=True, exist_ok=True)
    rec = {"kind": "tekigo.factory.record", "record_version": 1, "key": key, "builder": "test", "mapping": mapping}
    if retire is not None:
        rec["retire"] = retire
    rec.update(extra)
    (d / "record.json").write_text(json.dumps(rec, ensure_ascii=False), encoding="utf-8")
    return d


M = lambda ref, *tests: {"kind": "code", "ref": ref, "tests": list(tests)}  # noqa: E731


class Replay(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.t = Path(self.tmp.name)
        self.layer = self.t / "recorded"
        make_record(self.layer, "027-1.1", {"0270199": M("intake.py:fifteen_day", "tests/test_intake.py::T::test_15")},
                    {"intake.py": "# 機能ID: 0270199\ndef fifteen_day():\n    return 15\n",
                     "tests/test_intake.py": "# 機能ID: 0270199\n"},
                    plan_item_sha256=PLAN["work_items"][0]["sha256"])
        make_record(self.layer, "027-1.2", {"0270215": {"kind": "not_adopted", "ref": "manual numbering not used",
                                                        "tests": []}},
                    {"review.py": "# 機能ID: 0270214\n", "tests/test_intake.py": "# 機能ID: 0270199\n"})

    def tearDown(self):
        self.tmp.cleanup()

    def tree(self, d):
        return {p.relative_to(d).as_posix(): p.read_bytes() for p in sorted(Path(d).rglob("*")) if p.is_file()}

    def test_applies_into_fresh_dir(self):
        out = self.t / "sut"
        doc = F.replay([self.layer], out)
        self.assertEqual(doc["method"], "recorded")
        self.assertEqual(doc["mapped_ids"], ["0270199", "0270215"])
        m = json.loads((out / "mapping.json").read_text(encoding="utf-8"))
        validate_mapping(m)
        self.assertEqual(m["schema_version"], 1)
        self.assertEqual(sorted(self.tree(out)), ["intake.py", "mapping.json", "replay.json", "review.py",
                                                   "tests/test_intake.py"])

    def test_deterministic(self):
        F.replay([self.layer], self.t / "a")
        F.replay([self.layer], self.t / "b")
        self.assertEqual(self.tree(self.t / "a"), self.tree(self.t / "b"))

    def test_default_out_is_a_new_temp_dir(self):
        doc = F.replay([self.layer])
        try:
            self.assertTrue((Path(doc["out"]) / "mapping.json").exists())
        finally:
            import shutil
            shutil.rmtree(doc["out"])

    def test_refuses_non_fresh_out(self):
        out = self.t / "sut"
        out.mkdir()
        (out / "x").write_text("x")
        with self.assertRaises(F.FactoryError):
            F.replay([self.layer], out)

    def test_conflicts_within_a_layer(self):
        make_record(self.layer, "027-5.2", {"0270199": M("other.py:f")}, {})
        with self.assertRaises(F.FactoryError):
            F.replay([self.layer], self.t / "sut")

    def test_conflicting_file_bytes(self):
        make_record(self.layer, "027-5.2", {}, {"intake.py": "different\n"})
        with self.assertRaises(F.FactoryError):
            F.replay([self.layer], self.t / "sut")

    def test_refuses_a_symlinked_out(self):
        # NVM-314 #3: `--out sut` with sut -> outside/ (empty) passed the freshness gate; replay wrote outside/.
        outside = self.t / "outside"
        outside.mkdir()
        out = self.t / "sut"
        out.symlink_to(outside, target_is_directory=True)
        with self.assertRaisesRegex(F.FactoryError, "symlink"):
            F.replay([self.layer], out)
        self.assertEqual(list(outside.iterdir()), [])
        dangling = self.t / "dangling"
        dangling.symlink_to(self.t / "nowhere", target_is_directory=True)
        with self.assertRaisesRegex(F.FactoryError, "symlink"):
            F.replay([self.layer], dangling)
        self.assertFalse((self.t / "nowhere").exists())
        with self.assertRaises(F.FactoryError):                    # sut/.. resolves through the link
            F.replay([self.layer], self.t / "sut" / ".." / "x")
        self.assertEqual(list(outside.iterdir()), [])
        self.assertFalse((self.t / "x").exists())

    def test_cli_refuses_a_symlinked_out(self):
        outside = self.t / "outside"
        outside.mkdir()
        (self.t / "sut").symlink_to(outside, target_is_directory=True)
        r = subprocess.run([sys.executable, "-m", "app.factory", "replay", "--from", str(self.layer),
                            "--out", str(self.t / "sut")], cwd=ROOT, capture_output=True, text=True, timeout=60,
                           env=dict(os.environ, HOME=self.tmp.name))
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertEqual(list(outside.iterdir()), [])

    def test_never_writes_through_a_link_planted_inside_out(self):
        # Containment at write time: a link that appears inside the fresh out dir is refused, not followed.
        outside = self.t / "outside"
        outside.mkdir()
        out = self.t / "sut"
        real_mkdir = Path.mkdir

        def mkdir(p, *a, **kw):
            real_mkdir(p, *a, **kw)
            if p == out.resolve():
                (p / "tests").symlink_to(outside, target_is_directory=True)

        with mock.patch.object(Path, "mkdir", mkdir), self.assertRaises(F.FactoryError):
            F.replay([self.layer], out)
        self.assertEqual(list(outside.iterdir()), [])

    def test_rejects_symlink_reserved_and_bad_mapping(self):
        bad = self.t / "bad1"
        d = make_record(bad, "027-1.1", {}, {"a.py": "x"})
        os.symlink("/etc/hosts", d / "files" / "link.py")
        with self.assertRaises(F.FactoryError):
            F.replay([bad], self.t / "o1")
        bad = self.t / "bad2"
        make_record(bad, "027-1.1", {}, {"mapping.json": "{}"})
        with self.assertRaises(F.FactoryError):
            F.replay([bad], self.t / "o2")
        bad = self.t / "bad3"
        make_record(bad, "027-1.1", {"0270199": {"kind": "magic", "ref": "x", "tests": []}}, {})
        with self.assertRaises(F.FactoryError):
            F.replay([bad], self.t / "o3")
        self.assertFalse((self.t / "o1").exists() or (self.t / "o2").exists() or (self.t / "o3").exists())

    def test_rejects_key_mismatch_and_empty_layer(self):
        bad = self.t / "bad"
        d = make_record(bad, "027-1.1", {}, {})
        rec = json.loads((d / "record.json").read_text(encoding="utf-8"))
        rec["key"] = "027-9.9"
        (d / "record.json").write_text(json.dumps(rec), encoding="utf-8")
        with self.assertRaises(F.FactoryError):
            F.replay([bad], self.t / "o")
        (self.t / "empty").mkdir()
        with self.assertRaises(F.FactoryError):
            F.replay([self.t / "empty"], self.t / "o")

    def test_layers_override_and_retire(self):
        v2 = self.t / "recorded-v2.0"
        make_record(v2, "027-1.1", {"0270393": M("intake.py:print_form", "tests/test_intake.py::T::test_form")},
                    {"intake.py": "# 機能ID: 0270393\n"}, retire=["0270199"])
        out = self.t / "sut"
        doc = F.replay([self.layer, v2], out)
        self.assertEqual(doc["mapped_ids"], ["0270215", "0270393"])
        self.assertEqual((out / "intake.py").read_text(encoding="utf-8"), "# 機能ID: 0270393\n")

    def test_plan_warnings(self):
        make_record(self.layer, "027-5.2", {"0270063": M("export.py:koukin")}, {})
        p = self.t / "plan.json"
        p.write_text(F.render(PLAN), encoding="utf-8")
        doc = F.replay([self.layer], self.t / "sut", p)
        w = "\n".join(doc["warnings"])
        self.assertIn("must-NOT-implement 0270063", w)
        self.assertIn("0270200 not mapped", w)
        self.assertNotIn("027-1.1: recorded against a different version", w)
        self.assertEqual(json.loads((self.t / "sut" / "replay.json").read_text(encoding="utf-8"))["warnings"],
                         doc["warnings"])


class Cli(unittest.TestCase):
    def run_cli(self, *args, script=False):
        env = dict(os.environ, HOME=tempfile.mkdtemp())
        cmd = [sys.executable, str(ROOT / "app" / "factory.py")] if script else [sys.executable, "-m", "app.factory"]
        return subprocess.run(cmd + list(args), cwd=ROOT, env=env, capture_output=True, text=True)

    def test_check_committed(self):
        for args in (["plan", "--check"], ["revise", "--check"]):
            r = self.run_cli(*args)
            self.assertEqual(r.returncode, 0, r.stdout + r.stderr)

    def test_plan_as_script_and_check_detects_drift(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t) / "plan.json"
            r = self.run_cli("plan", "--spec", "v1.1", "--slice", "data/spec/slice.json", "--municipality", "general",
                             "--out", str(out), script=True)
            self.assertEqual(r.returncode, 0, r.stderr)
            self.assertEqual(out.read_text(encoding="utf-8"), F.render(PLAN))
            out.write_text("{}", encoding="utf-8")
            self.assertEqual(self.run_cli("plan", "--out", str(out), "--check").returncode, 1)

    def test_replay_missing_dir_exits_2(self):
        r = self.run_cli("replay", "--from", "/nonexistent/recorded")
        self.assertEqual(r.returncode, 2)
        self.assertIn("no such recording dir", r.stderr)


class Offline(unittest.TestCase):
    def test_no_network_or_paperclip_imports(self):
        tree = ast.parse((ROOT / "app" / "factory.py").read_text(encoding="utf-8"))
        mods = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        mods |= {n.module.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom) and n.module}
        self.assertFalse(mods & {"urllib", "http", "socket", "requests", "ssl", "subprocess"}, mods)


if __name__ == "__main__":
    unittest.main()
