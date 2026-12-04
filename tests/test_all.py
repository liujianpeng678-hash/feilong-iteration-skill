"""通过公开命令行入口验证迭代工具链。"""

import ast
import json
import os
import subprocess
import sys
import tempfile
import unittest
from html.parser import HTMLParser
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "scripts"
EXAMPLES = ROOT / "examples"
SAMPLES = EXAMPLES / "sample-runs"
EVENTS = SAMPLES / "batch_events.jsonl"
BASELINE = SAMPLES / "eval_baseline.json"
CANDIDATE = SAMPLES / "eval_candidate.json"
EVIDENCE = SAMPLES / "verify_receipt.json"
LEDGER = SAMPLES / "ledger.jsonl"
CONFIG = EXAMPLES / "sentinel_config.example.json"


class DashboardParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.tags = []
        self.resource_refs = []

    def handle_starttag(self, tag, attrs):
        self.tags.append(tag)
        self.resource_refs.extend(value for key, value in attrs if key in {"src", "href", "srcset"})


class WorkflowCliTests(unittest.TestCase):
    def setUp(self):
        scratch = tempfile.TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.scratch = Path(scratch.name)

    def cli(self, script, *args, code=0):
        process = subprocess.run(
            [sys.executable, str(SCRIPTS / script), *map(str, args)],
            cwd=self.scratch, text=True, encoding="utf-8", capture_output=True,
            env={**os.environ, "PYTHONUTF8": "1", "PYTHONDONTWRITEBYTECODE": "1"},
            timeout=15, check=False,
        )
        self.assertEqual(process.returncode, code, f"{process.stdout}\n{process.stderr}")
        return process.stdout

    @staticmethod
    def read_json(path):
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def write_json(path, value):
        path.write_text(json.dumps(value, ensure_ascii=False), encoding="utf-8")
        return path

    @staticmethod
    def events():
        return [json.loads(line) for line in EVENTS.read_text(encoding="utf-8").splitlines()]

    def write_events(self, records):
        path = self.scratch / "batch_events.jsonl"
        path.write_text("".join(json.dumps(record, ensure_ascii=False) + "\n" for record in records), encoding="utf-8")

    def test_batch_input_modes_and_title_filters(self):
        records = json.loads(self.cli("batch_records.py", "--runs-dir", SAMPLES, "--mode", "jsonl-events",
                                      "--include-title-regex", "文档整理", "--exclude-title-regex", "索引"))
        self.assertEqual([record["batch_id"] for record in records], ["B01", "B05", "B07", "B09"])
        self.write_json(self.scratch / "run.json", {"runs": self.events()[:2]})
        for mode in ("auto", "run-summaries"):
            output = self.cli("batch_records.py", "--runs-dir", self.scratch, "--mode", mode)
            self.assertEqual([row["batch_id"] for row in json.loads(output)], ["B01", "B02"])

    def test_skill_validation_accepts_valid_metadata_and_links(self):
        reference = self.scratch / "操作 指南.md"
        reference.write_text("# 操作指南", encoding="utf-8")
        (self.scratch / "SKILL.md").write_text(
            "---\nname: workflow-demo\n"
            "description: >-\n  验证流程与本地引用。\n"
            "license: MIT\nallowed-tools: [Read, 'Write']\n"
            "metadata:\n  version: '1.0'\n---\n\n"
            "[指南](<操作 指南.md#入口>)\n[网页](https://example.org/missing)\n[内部段落](#入口)\n",
            encoding="utf-8",
        )
        report = json.loads(self.cli("validate_skill.py", self.scratch, "--json"))
        self.assertTrue(report["passed"])
        self.assertEqual(report["errors"], [])

    def test_skill_validation_rejects_oversize_and_dead_link(self):
        skill = self.scratch / "SKILL.md"
        skill.write_text("---\nname: workflow-demo\ndescription: 校验流程。\n---\n"
                         + "内容\n" * 101 + "[缺失](missing.md)\n", encoding="utf-8")
        report = json.loads(self.cli("validate_skill.py", self.scratch, "--max-bytes", 128, "--json", code=1))
        for word in ("行数", "字节数", "相对链接"):
            self.assertTrue(any(word in error for error in report["errors"]), report)

    def test_skill_validation_rejects_invalid_frontmatter(self):
        for fields in ("name: Bad_Name\ndescription: 合法",
                       "name: valid\ndescription: 合法\nunknown: value",
                       "name: valid\ndescription: ''",
                       "name: valid\ndescription: '<替换说明>'",
                       "name: valid\ndescription: '[TODO: 添加说明]'"):
            with self.subTest(fields=fields):
                (self.scratch / "SKILL.md").write_text(f"---\n{fields}\n---\n", encoding="utf-8")
                report = json.loads(self.cli("validate_skill.py", self.scratch, "--json", code=1))
                self.assertFalse(report["passed"])

    def test_sentinel_reports_clean_examples_and_remembers_state(self):
        state = self.scratch / "state.json"
        report = json.loads(self.cli("watch_batch_anomalies.py", "--runs-dir", SAMPLES, "--config", CONFIG,
                                     "--state-file", state, "--once"))
        self.assertEqual(report, {"event": "OK", "anomalies": []})
        self.assertEqual(self.read_json(state), {"active": []})

    def test_sentinel_reports_anomalies_and_optional_failure_exit(self):
        record = self.events()[0]
        record.update(status="blocked", exit_code=7, first_command_failed=True, actionable_skips=2,
                      duration_sec=181, worker_streak=6, command_count=9)
        ignored = dict(record, batch_id="ignored", title="计划内演练")
        self.write_events([record, ignored])
        command = ("--runs-dir", self.scratch, "--config", CONFIG, "--once")
        for flags, code in (((), 0), (("--fail-on-anomaly",), 2)):
            report = json.loads(self.cli("watch_batch_anomalies.py", *command, *flags, code=code))
            self.assertEqual(report["event"], "ANOMALY_DETECTED")
            self.assertEqual({item["batch_id"] for item in report["anomalies"]}, {"B01"})
            self.assertEqual({item["type"] for item in report["anomalies"]},
                             {"batch_failure", "first_command_failed", "actionable_skips",
                              "duration_spike", "worker_streak", "command_count"})

    def test_fixed_windows_keep_retries_in_first_window(self):
        records = self.events()
        records[0].update(status="failed", exit_code=1, first_command_failed=True)
        retry = dict(records[0], attempt=2, status="completed", exit_code=0, first_command_failed=False,
                     started_at="2026-01-05T11:00:00Z", ended_at="2026-01-05T11:00:20Z",
                     duration_sec=20, rework_sec=10)
        self.write_events([retry, *reversed(records)])
        target = self.scratch / "output" / "scorecard.json"
        report = json.loads(self.cli("scorecard_5batch.py", "--runs-dir", self.scratch,
                                     "--format", "json", "--out", target))
        self.assertEqual(report, self.read_json(target))
        self.assertEqual(report["total_batches"], 10)
        first, second = report["windows"]
        self.assertEqual(first["batch_ids"], ["B01", "B02", "B03", "B04", "B05"])
        self.assertEqual(second["batch_ids"], ["B06", "B07", "B08", "B09", "B10"])
        self.assertEqual(first["completion_rate"], 1)
        self.assertEqual(first["first_command_failure_rate"], 0.2)
        self.assertEqual(first["p90_duration_sec"], 170)
        self.assertEqual(first["no_change_batches"], 1)
        self.assertAlmostEqual(report["comparisons"][0]["median_speedup"], 1 - 80 / 130)
        self.assertEqual(report["verdict"], "improved")

    def test_partial_window_does_not_trigger_trend(self):
        self.write_events(self.events()[:6])
        report = json.loads(self.cli("scorecard_5batch.py", "--runs-dir", self.scratch, "--format", "json"))
        self.assertFalse(report["windows"][1]["complete"])
        self.assertEqual(report["verdict"], "baseline_only")
        self.assertEqual(report["comparisons"], [])

    def test_ab_approves_examples_and_writes_report(self):
        target = self.scratch / "ab.json"
        report = json.loads(self.cli("eval_ab.py", "--baseline", BASELINE, "--candidate", CANDIDATE,
                                     "--min-trials", 3, "--out", target, "--json"))
        self.assertEqual(report, self.read_json(target))
        self.assertEqual(report["verdict"], "APPROVE_HOTSWAP")
        self.assertEqual(report["case_count"], 6)
        self.assertEqual(report["regressed_cases"], [])
        self.assertEqual(report["delta"]["mean_score"], 5)
        self.assertEqual(report["delta"]["median_duration_sec"], -4.5)
        self.assertEqual(json.loads(self.cli("eval_ab.py", "--baseline", BASELINE, "--candidate", BASELINE,
                                            "--json"))["verdict"], "NO_SIGNIFICANT_GAIN")

    def test_ab_rejects_pass_and_score_regressions_by_id(self):
        baseline = self.read_json(BASELINE)
        candidate = self.read_json(CANDIDATE)
        for sample in baseline["cases"] + candidate["cases"]:
            sample.pop("runs")
        candidate["cases"][0]["passed"] = False
        candidate["cases"][1]["score"] = 80
        candidate["cases"].reverse()
        before = self.write_json(self.scratch / "baseline.json", baseline)
        after = self.write_json(self.scratch / "candidate.json", candidate)
        report = json.loads(self.cli("eval_ab.py", "--baseline", before, "--candidate", after,
                                     "--min-pass-rate", 0.8, "--max-regression", 0.0, "--json", code=2))
        self.assertEqual(report["verdict"], "REJECT_REGRESSION")
        self.assertEqual([(case["id"], case["regression_reasons"]) for case in report["regressed_cases"]],
                         [("c1", ["pass_to_fail"]), ("c2", ["score_drop"])])

    def test_ab_uses_run_medians_and_rejects_insufficient_trials(self):
        baseline = {"skill": "doc-migrator", "version": "1", "cases": [
            {"id": "c1", "name": "段落跳转", "passed": False, "score": 1, "duration_sec": 1, "runs": [
                {"passed": True, "score": 90, "duration_sec": 12},
                {"passed": True, "score": 85, "duration_sec": 14},
                {"passed": True, "score": 91, "duration_sec": 9},
            ]},
        ]}
        before = self.write_json(self.scratch / "baseline.json", baseline)
        candidate = {"skill": "doc-migrator", "version": "2", "cases": [
            {"id": "c1", "name": "段落跳转", "runs": baseline["cases"][0]["runs"][:2]},
        ]}
        after = self.write_json(self.scratch / "candidate.json", candidate)
        report = json.loads(self.cli("eval_ab.py", "--baseline", before, "--candidate", after,
                                     "--min-trials", 3, "--max-regression", 3, "--json", code=2))
        sample = report["cases"][0]
        self.assertEqual(sample["regression_reasons"], ["insufficient_trials"])
        self.assertEqual((sample["baseline"]["trials"], sample["baseline"]["case_pass_rate"]), (3, 1))
        self.assertTrue(sample["baseline"]["passed"])
        self.assertEqual((sample["baseline"]["score"], sample["baseline"]["score_spread"],
                          sample["baseline"]["duration_sec"]), (90, 6, 12))
        self.assertEqual((sample["candidate"]["trials"], sample["candidate"]["score"],
                          sample["candidate"]["duration_sec"]), (2, 87.5, 13))
        self.assertEqual(report["noise_warnings"], [])

    def test_ab_noise_tolerance_and_minimum_score_gain(self):
        candidate = self.read_json(CANDIDATE)
        for run in candidate["cases"][0]["runs"]:
            run["score"] -= 6
        after = self.write_json(self.scratch / "candidate.json", candidate)
        args = ("--baseline", BASELINE, "--candidate", after, "--min-trials", 3, "--json")
        report = json.loads(self.cli("eval_ab.py", *args, "--max-regression", 2.0))
        self.assertEqual(report["verdict"], "APPROVE_HOTSWAP")
        self.assertEqual(report["noise_warnings"][0]["id"], "c1")
        self.assertEqual(report["noise_warnings"][0]["score_delta"], -2)
        self.assertEqual(json.loads(self.cli("eval_ab.py", *args, "--max-regression", 2.0,
                                            "--min-score-gain", 4.1))["verdict"], "NO_SIGNIFICANT_GAIN")
        strict = json.loads(self.cli("eval_ab.py", *args, "--max-regression", 0.0, code=2))
        self.assertEqual(strict["regressed_cases"][0]["regression_reasons"], ["score_drop"])

    def test_ab_rejects_score_and_case_pass_rate_drops(self):
        candidate = self.read_json(CANDIDATE)
        for run in candidate["cases"][0]["runs"]:
            run["score"] -= 7
        candidate["cases"][1]["runs"][0]["passed"] = False
        after = self.write_json(self.scratch / "candidate.json", candidate)
        report = json.loads(self.cli("eval_ab.py", "--baseline", BASELINE, "--candidate", after,
                                     "--min-trials", 3, "--min-case-pass-rate", 0.66,
                                     "--max-regression", 2.0, "--json", code=2))
        self.assertEqual(report["verdict"], "REJECT_REGRESSION")
        self.assertEqual(report["candidate"]["pass_rate"], 1)
        self.assertEqual([(case["id"], case["regression_reasons"]) for case in report["regressed_cases"]],
                         [("c1", ["score_drop"]), ("c2", ["case_pass_rate_drop"])])
        self.assertAlmostEqual(report["cases"][1]["candidate"]["case_pass_rate"], 2 / 3)

    def test_ledger_records_and_resets_only_the_reviewed_skill(self):
        path = self.scratch / "logs" / "ledger.jsonl"
        args = ("--ledger", path, "--skill", "doc-migrator")
        timestamp = "2026-01-05T09:00:00Z"
        records = []
        for event, key_arg, key, count in (
            ("delivery", "--task-key", "markdown-link-migration", 3),
            ("correction", "--cause-key", "broken-relative-anchor", 2),
        ):
            for index in range(count):
                records.append(json.loads(self.cli("ledger.py", "record", *args, "--event", event,
                                                   key_arg, key, "--summary", f"{event} {index}",
                                                   "--evidence", f"run-{index}", "--timestamp", timestamp)))
        self.assertEqual([json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()], records)
        self.assertEqual(records[0]["timestamp"], timestamp)
        self.assertEqual(records[0]["evidence"], "run-0")
        self.assertEqual(records[0]["task_key"], "markdown-link-migration")
        self.assertEqual(records[-1]["cause_key"], "broken-relative-anchor")

        self.cli("ledger.py", "mark-reviewed", "--ledger", path, "--skill", "link-checker",
                 "--summary", "完成复盘", "--outcome", "no_change")
        report = json.loads(self.cli("ledger.py", "check", *args, "--json"))
        self.assertTrue(report["triggered"])
        self.assertEqual([(item["type"], item["key"], item["count"], item["threshold"], item["latest_summary"])
                          for item in report["triggers"]],
                         [("delivery_threshold", "markdown-link-migration", 3, 3, "delivery 2"),
                          ("correction_threshold", "broken-relative-anchor", 2, 2, "correction 1")])
        self.assertEqual(json.loads(self.cli("ledger.py", "check", *args, "--json",
                                            "--exit-on-trigger", code=2)), report)
        review = json.loads(self.cli("ledger.py", "mark-reviewed", *args, "--summary", "完成复盘",
                                     "--outcome", "improved"))
        self.assertEqual((review["event"], review["outcome"]), ("review", "improved"))
        self.assertIn("+00:00", review["timestamp"])
        event = json.loads(self.cli("ledger.py", "record", *args, "--event", "delivery",
                                    "--summary", "复盘后迁移", "--evidence", "run-next",
                                    "--timestamp", timestamp))
        self.assertEqual(event["task_key"], "doc-migrator")
        self.assertFalse(json.loads(self.cli("ledger.py", "check", *args, "--json",
                                             "--exit-on-trigger"))["triggered"])
        report = json.loads(self.cli("ledger.py", "check", *args, "--json", "--delivery-threshold", 1))
        self.assertEqual([item["key"] for item in report["triggers"]], ["doc-migrator"])

    def test_ledger_examples_trigger_both_thresholds(self):
        args = ("--ledger", LEDGER, "--skill", "doc-migrator")
        report = json.loads(self.cli("ledger.py", "check", *args, "--json"))
        self.assertEqual({item["type"] for item in report["triggers"]},
                         {"delivery_threshold", "correction_threshold"})
        human = self.cli("ledger.py", "check", *args)
        self.assertIn("同类交付", human)
        self.assertIn("同因纠正", human)

    def test_preflight_accepts_examples_and_blocks_unsupported_claims(self):
        report = json.loads(self.cli("preflight_verify.py", "--evidence", EVIDENCE, "--strict"))
        self.assertEqual(report["event"], "OK")
        evidence = self.read_json(EVIDENCE)
        local = self.write_json(self.scratch / "actual.json", {})
        for check in evidence["checks"]:
            check["artifact_path"] = local.name
        for issue in ("missing_artifact", "unexecuted", "no_metrics", "failed"):
            with self.subTest(issue=issue):
                invalid = json.loads(json.dumps(evidence))
                if issue == "missing_artifact":
                    invalid["checks"][0]["artifact_path"] = "missing.json"
                elif issue == "unexecuted":
                    invalid["checks"][0]["executed"] = False
                elif issue == "no_metrics":
                    invalid.pop("metrics")
                else:
                    invalid["checks"][0]["exit_code"] = 3
                path = self.write_json(self.scratch / "receipt.json", invalid)
                result = json.loads(self.cli("preflight_verify.py", "--evidence", path, code=2))
                self.assertEqual(result["event"], "BLOCKED")
                self.assertEqual(result["suggested_status"],
                                 "blocked" if issue == "failed" else "pending_real_verification")

    def test_dashboard_generates_html_with_inline_charts_and_no_resources(self):
        html = self.scratch / "output" / "dashboard.html"
        self.cli("render_dashboard.py", "--runs-dir", SAMPLES, "--baseline", BASELINE,
                 "--candidate", CANDIDATE, "--config", CONFIG, "--output", html)
        raw = html.read_text(encoding="utf-8")
        self.assertTrue(raw.startswith("<!doctype html>"))
        self.assertTrue(raw.rstrip().endswith("</body></html>"))
        parser = DashboardParser()
        parser.feed(raw)
        parser.close()
        self.assertIn("svg", parser.tags)
        self.assertIn("polyline", parser.tags)
        self.assertIn("table", parser.tags)
        self.assertIn("Window 2", raw)
        self.assertIn("APPROVE_HOTSWAP", raw)
        self.assertIn("OK ·", raw)
        self.assertNotIn("script", parser.tags)
        self.assertEqual(parser.resource_refs, [])

    def test_deliverables_contain_no_private_terms_or_third_party_imports(self):
        forbidden = (
            "\u9898\u5e93", "\u62c6\u9898", "\u6570\u5b66\u539f\u9898", "\u4e07\u8c61\u4e4b\u5883",
            "atom" + "_id", "C:" + chr(92) + "Users" + chr(92) + "Administrator",
        )
        modules = {path.stem for path in SCRIPTS.glob("*.py")}
        stdlib = {"argparse", "ast", "collections", "datetime", "html", "json", "math", "os", "pathlib",
                  "re", "statistics", "subprocess", "sys", "tempfile", "time", "unittest", "urllib"}
        files = [*SCRIPTS.glob("*.py"), *EXAMPLES.rglob("*.json"), *EXAMPLES.rglob("*.jsonl"), Path(__file__)]
        for path in files:
            with self.subTest(file=path.name):
                source = path.read_text(encoding="utf-8")
                for term in forbidden:
                    self.assertNotIn(term.casefold(), source.casefold().replace("/", chr(92)))
                if path.suffix == ".py":
                    for node in ast.walk(ast.parse(source, feature_version=(3, 9))):
                        if isinstance(node, ast.Import):
                            for alias in node.names:
                                self.assertIn(alias.name.split(".")[0], stdlib | modules)
                        elif isinstance(node, ast.ImportFrom):
                            self.assertIn(node.module.split(".")[0], stdlib | modules)


if __name__ == "__main__":
    unittest.main()
