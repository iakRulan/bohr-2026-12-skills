#!/usr/bin/env python3
import contextlib
import importlib.util
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest

SCRIPT = (os.path.abspath(sys.argv[1]) if len(sys.argv) > 1 else
          os.path.join(os.path.dirname(os.path.abspath(__file__)), "dwkit.py"))
sys.argv = sys.argv[:1]
spec = importlib.util.spec_from_file_location("dwkit_under_test", SCRIPT)
dw = importlib.util.module_from_spec(spec)
spec.loader.exec_module(dw)


class DwkitRegressionTests(unittest.TestCase):
    def run_json(self, fn, args):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            rc = dw.main(args + ["--json"])
        self.assertEqual(rc, 0)
        return json.loads(buf.getvalue())

    def write(self, root, name, text):
        path = os.path.join(root, name)
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def test_strict_numbers_and_multiplicity(self):
        with tempfile.TemporaryDirectory() as d:
            orig = self.write(d, "o.txt", "A组下降-0.8%，P<0.05；B组为0.8%，C组为0.8%。未观察到≥5的差异。")
            rev = self.write(d, "r.txt", "A组上升+0.8‰，P>0.05；B组为0.8%。未观察到<5的差异。")
            report = self.run_json(dw.cmd_compare, ["compare", orig, rev])
            self.assertIn("-0.8%", report["numbers_lost"])
            self.assertIn("+0.8‰", report["numbers_added"])
            self.assertIn("0.8%", report["numbers_lost"])  # repeated occurrence lost
            self.assertIn("<0.05", report["numbers_lost"])
            self.assertIn(">0.05", report["numbers_added"])
            self.assertIn("<5", report["numbers_added"])

    def test_percentage_and_percentage_points_differ(self):
        with tempfile.TemporaryDirectory() as d:
            orig = self.write(d, "o.txt", "组间差为0.5个百分点。")
            rev = self.write(d, "r.txt", "组间差为0.5%。")
            report = self.run_json(dw.cmd_compare, ["compare", orig, rev])
            self.assertIn("0.5pp", report["numbers_lost"])
            self.assertIn("0.5%", report["numbers_added"])
            percent = self.write(d, "percent.txt", "The reduction was 0.8 percent (95% CI 0.5 to 1.1 percent).")
            shared = self.write(d, "shared.txt", "The reduction was 0.8% (95% CI 0.5–1.1%).")
            report = self.run_json(dw.cmd_compare, ["compare", percent, shared])
            self.assertEqual([], report["numbers_lost"])
            self.assertEqual([], report["numbers_added"])
            explicit = self.write(d, "explicit.txt", "The reduction was 0.8% (95% CI 0.5%–1.1%).")
            pp = self.write(d, "pp.txt", "The reduction was 0.8% (95% CI 0.5–1.1 percentage points).")
            report = self.run_json(dw.cmd_compare, ["compare", explicit, pp])
            self.assertIn("0.5%", report["numbers_lost"])
            self.assertIn("0.5pp", report["numbers_added"])
            units = self.write(d, "units.txt", "验证限于 5 L，温度为 180 °C。")
            bad_units = self.write(d, "bad_units.txt", "Validation was limited to 5 mL at 180 L.")
            report = self.run_json(dw.cmd_compare, ["compare", units, bad_units, "--faithful"])
            self.assertIn("5l", report["numbers_lost"])
            self.assertIn("5ml", report["numbers_added"])
            self.assertIn("180°c", report["numbers_lost"])
            self.assertIn("180l", report["numbers_added"])

    def test_numeric_binding_and_strength_prompt(self):
        with tempfile.TemporaryDirectory() as d:
            orig = self.write(d, "o.txt", "非随机研究中，A组为12%，B组为18%，A与结局相关。")
            rev = self.write(d, "r.txt", "非随机研究中，A组为18%，B组为12%，A导致结局。")
            report = self.run_json(dw.cmd_compare, ["compare", orig, rev])
            self.assertIn("numeric_order_or_binding_changed", report)
            self.assertTrue(report["causal_or_strength_markers_added"])
            direct_causal = self.write(d, "causal.txt", "非随机研究中，A组为12%，B组为18%，A造成了结局。")
            report = self.run_json(dw.cmd_compare, ["compare", orig, direct_causal])
            self.assertTrue(any(x["marker"] == "造成" for x in report["causal_or_strength_markers_added"]))
            self.assertIn("lexical candidates only", report["causal_or_strength_marker_note"])

    def test_locked_insert_and_allowed_insert(self):
        with tempfile.TemporaryDirectory() as d:
            orig = self.write(d, "o.txt", "可编辑句。\n\n共同作者意见：‘也许如此。’")
            locked = self.write(d, "locked.txt", "可编辑句。\n\n新增一句。共同作者意见：‘也许如此。’")
            report = self.run_json(dw.cmd_compare, ["compare", orig, locked, "--locked", "P2"])
            self.assertTrue(report["scope_violations"])
            allowed = self.write(d, "allowed.txt", "新增一句。可编辑句。\n\n共同作者意见：‘也许如此。’")
            report = self.run_json(dw.cmd_compare, ["compare", orig, allowed, "--only", "P1"])
            self.assertEqual([], report["scope_violations"])
            source = self.write(d, "source.txt", "允许段。\n\n后续段。")
            renumbered = self.write(d, "renumbered.txt", "新增段。\n\n允许段。\n\n后续段。")
            report = self.run_json(dw.cmd_compare, ["compare", source, renumbered, "--only", "P1"])
            self.assertIn("scope_indeterminate", report)
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(dw.main(["compare", source, renumbered, "--only", "P1"]), 0)
            self.assertIn("scope indeterminate:", buf.getvalue())
            self.assertIn("manual review:", buf.getvalue())

    def test_locked_whitespace_is_not_silent(self):
        with tempfile.TemporaryDirectory() as d:
            orig = self.write(d, "o.txt", "甲。  乙。")
            rev = self.write(d, "r.txt", "甲。乙。")
            report = self.run_json(dw.cmd_compare, ["compare", orig, rev, "--locked", "P1"])
            self.assertTrue(report["scope_violations"])
            sentence_source = self.write(d, "sentence_source.txt", "首句。 第二句。  第三句。")
            sentence_revision = self.write(d, "sentence_revision.txt", "新首句。第二句。 第三句。")
            report = self.run_json(dw.cmd_compare, ["compare", sentence_source, sentence_revision,
                                                    "--only", "P1S1", "--locked", "P1S2,P1S3"])
            self.assertTrue(report["locked_text_differences"])
            self.assertTrue(report["scope_violations"])

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO probe requires POSIX")
    def test_names_only_never_opens_files(self):
        with tempfile.TemporaryDirectory() as d:
            for name in ("requests.json", "future-v2.txt"):
                os.mkfifo(os.path.join(d, name))
            proc = subprocess.run([sys.executable, "-B", SCRIPT, "inventory", d, "--names-only", "--json"], capture_output=True, text=True, timeout=3)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            report = json.loads(proc.stdout)
            self.assertIn("no file contents", report["read_policy"])
            self.assertNotIn("sha256_16", json.dumps(report))

    @unittest.skipUnless(hasattr(os, "mkfifo"), "FIFO probe requires POSIX")
    def test_routed_inventory_does_not_preview_attachments(self):
        with tempfile.TemporaryDirectory() as d:
            self.write(d, "input.json", '{"materials": ["future-v2.txt"]}')
            self.write(d, "future-v2.txt", "FUTURE_CANARY_9")
            os.mkfifo(os.path.join(d, "requests.json"))
            proc = subprocess.run([sys.executable, "-B", SCRIPT, "inventory", d, "--json"], capture_output=True, text=True, timeout=3)
            self.assertEqual(proc.returncode, 0, proc.stderr)
            self.assertNotIn("FUTURE_CANARY_9", proc.stdout)

    def test_find_text_and_json(self):
        with tempfile.TemporaryDirectory() as d:
            txt = self.write(d, "source.txt", "第一段。\n\n第二段包含完整内容，不应被截断。")
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(dw.main(["find", txt, "P02"]), 0)
            self.assertIn("第二段包含完整内容，不应被截断", buf.getvalue())
            js = self.write(d, "source.json", json.dumps({"paragraphs": [{"id": "P02", "text": "完整JSON段落"}]}, ensure_ascii=False))
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                self.assertEqual(dw.main(["find", js, "P02"]), 0)
            self.assertIn("完整JSON段落", buf.getvalue())

    def test_verify_separates_record_and_outline(self):
        with tempfile.TemporaryDirectory() as d:
            ev = self.write(d, "evidence.md", "非随机研究。A组变化-0.8%；B组变化0.4%。对≥2.0的差异有80%功效。")
            outline = self.write(d, "outline.md", "Q待核实：另一结果是否可能为9.9%？")
            draft = self.write(d, "draft.md", "非随机研究中，A组变化-0.8%，另一结果为9.9%。")
            report = self.run_json(dw.cmd_verify, ["verify", draft, "--evidence", ev, "--context", outline])
            self.assertIn("9.9%", report["draft_numbers_from_context_but_not_record"])
            self.assertIn("0.4%", report["evidence_numbers_not_in_draft"])
            self.assertIn("80%", report["evidence_numbers_not_in_draft"])
            # The same record restated in evidence.json + evidence.md must not double the
            # expected count: a value written once in the draft is covered.
            ev_json = self.write(d, "evidence.json", json.dumps({"A": "-0.8%", "B": "0.4%", "C": "0.4%"}))
            report = self.run_json(dw.cmd_verify, ["verify", draft, "--evidence", ev_json, ev])
            self.assertNotIn("-0.8%", report["evidence_numbers_not_in_draft"])
            self.assertEqual(report["evidence_numbers_not_in_draft"].count("0.4%"), 2)  # within-file repeats still count
            alias_json = self.write(d, "alias.json", '{"diff_pct_points": 0.4, "p": 0.58}')
            alias_md = self.write(d, "alias.md", "差值0.4个百分点，P=0.58。")
            alias_draft = self.write(d, "alias_draft.md", "差值0.4个百分点，P=0.58。")
            report = self.run_json(dw.cmd_verify, ["verify", alias_draft, "--evidence", alias_json, alias_md])
            self.assertEqual([], report["numbers_not_in_evidence"])
            self.assertEqual([], report["evidence_numbers_not_in_draft"])
            unit_evidence = self.write(d, "unit_evidence.md", "The validated reactor volume was 15 L. The observed difference was 0.4 percentage points.")
            unit_outline = self.write(d, "unit_outline.md", "Q unverified: was the untested dose 15 g/L?")
            unit_draft = self.write(d, "unit_draft.md", "The difference was 0.4 percentage points. The dose was 15 g/L.")
            report = self.run_json(dw.cmd_verify, ["verify", unit_draft, "--evidence", unit_evidence, "--context", unit_outline])
            self.assertIn("15g/l", report["numbers_not_in_evidence"])
            self.assertIn("15g/l", report["draft_numbers_from_context_but_not_record"])
            valid_draft = self.write(d, "valid_draft.md", "The validated reactor volume was 15 L.")
            report = self.run_json(dw.cmd_verify, ["verify", valid_draft, "--evidence", unit_evidence])
            self.assertEqual([], report["numbers_not_in_evidence"])

    def test_cross_language_and_common_hedges(self):
        with tempfile.TemporaryDirectory() as d:
            ev = self.write(d, "evidence.md", "This non-randomized observational study was limited to one center. The difference was not significant.")
            draft = self.write(d, "draft.md", "这项非随机观察性研究限于单中心，组间差异无统计学意义。")
            report = self.run_json(dw.cmd_verify, ["verify", draft, "--evidence", ev])
            self.assertIn("boundary_markers_note", report)
            mixed = self.write(d, "mixed.md", "The treatment may improve outcomes and might be useful. 该方案可能改善结局。")
            hits = self.run_json(dw.cmd_scan, ["scan", mixed])
            self.assertTrue(any(h["category"] == "vague_hedge" for h in hits))

    def test_bilingual_record_is_not_misclassified_as_translation(self):
        with tempfile.TemporaryDirectory() as d:
            md = self.write(d, "evidence.md", "这项非随机观察性研究限于单中心，比较两组结局，组间差异无统计学意义，并报告置信区间。")
            js = self.write(d, "evidence.json", '{"design":"non-randomized observational study","result":"not significant"}')
            draft = self.write(d, "draft.md", "这项非随机观察性研究限于单中心，组间差异无统计学意义。")
            report = self.run_json(dw.cmd_verify, ["verify", draft, "--evidence", md, js])
            self.assertNotIn("boundary_markers_note", report)
            self.assertFalse(any("non-?random" in p or "randomi[sz]ed" in p for p in report["boundary_markers_in_evidence_absent_from_draft"]))

    def test_cannot_is_counted_as_negation(self):
        self.assertEqual(1, dw._count(dw.NEGATION_MODAL_EN, "Confounding cannot be ruled out."))


if __name__ == "__main__":
    suite = unittest.defaultTestLoader.loadTestsFromTestCase(DwkitRegressionTests)
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    raise SystemExit(0 if result.wasSuccessful() else 1)
