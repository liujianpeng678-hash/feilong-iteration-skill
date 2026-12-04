"""按样本 ID 对齐 A/B 结果，汇总多轮采样并检查退步。"""

import argparse
import json
import statistics
from pathlib import Path

from batch_records import atomic_write_text, json_text, number


def _validate_run(run, label):
    if not isinstance(run, dict) or not isinstance(run.get("passed"), bool):
        raise ValueError(f"{label}.passed 必须是布尔值")
    number(run.get("score"), f"{label}.score", minimum=None)
    number(run.get("duration_sec"), f"{label}.duration_sec")


def load_evaluation(path):
    data = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or any(
        not isinstance(data.get(key), str) or not data[key].strip() for key in ("skill", "version")
    ):
        raise ValueError("评估须声明 skill 和 version")
    if not isinstance(data.get("cases"), list) or not data["cases"]:
        raise ValueError("cases 必须是非空数组")
    cases = {}
    for case in data["cases"]:
        if not isinstance(case, dict) or any(
            not isinstance(case.get(key), str) or not case[key].strip() for key in ("id", "name")
        ):
            raise ValueError("样本须声明非空 id 和 name")
        case_id = case["id"]
        if case_id in cases:
            raise ValueError(f"样本 ID 重复：{case_id}")
        if not isinstance(case.get("notes", ""), str):
            raise ValueError(f"样本 notes 必须是文本：{case_id}")
        if "runs" in case:
            runs = case["runs"]
            if not isinstance(runs, list) or not runs:
                raise ValueError(f"{case_id}.runs 必须是非空数组")
            for index, run in enumerate(runs):
                _validate_run(run, f"{case_id}.runs[{index}]")
        else:
            _validate_run(case, case_id)
        cases[case_id] = case
    return {"skill": data["skill"], "version": data["version"], "cases": cases}


def _summarize_case(case, min_case_pass_rate):
    if "runs" not in case:
        return dict(case, trials=1, case_pass_rate=float(case["passed"]), score_spread=0)
    runs = case["runs"]
    scores = [run["score"] for run in runs]
    pass_rate = sum(run["passed"] for run in runs) / len(runs)
    return dict(case, trials=len(runs), case_pass_rate=pass_rate, passed=pass_rate >= min_case_pass_rate,
                score=statistics.median(scores), score_spread=max(scores) - min(scores),
                duration_sec=statistics.median(run["duration_sec"] for run in runs))


def _metrics(cases):
    return {"pass_rate": sum(case["passed"] for case in cases) / len(cases),
            "mean_score": statistics.mean(case["score"] for case in cases),
            "median_duration_sec": statistics.median(case["duration_sec"] for case in cases)}


def compare(baseline, candidate, min_pass_rate=1.0, max_regression=2.0, *,
            min_trials=1, min_case_pass_rate=1.0, min_score_gain=0.0):
    if number(min_pass_rate, "min-pass-rate") > 1:
        raise ValueError("min-pass-rate 须在 0 到 1 之间")
    number(max_regression, "max-regression")
    number(min_score_gain, "min-score-gain")
    if number(min_case_pass_rate, "min-case-pass-rate") > 1:
        raise ValueError("min-case-pass-rate 须在 0 到 1 之间")
    if type(min_trials) is not int or min_trials < 1:
        raise ValueError("min-trials 须为正整数")
    if baseline["skill"] != candidate["skill"]:
        raise ValueError("基线与候选必须评估同一 Skill")
    old_cases, new_cases = baseline["cases"], candidate["cases"]
    if old_cases.keys() != new_cases.keys():
        missing = ", ".join(sorted(old_cases.keys() - new_cases.keys())) or "无"
        extra = ", ".join(sorted(new_cases.keys() - old_cases.keys())) or "无"
        raise ValueError(f"样本 ID 集合不一致。候选缺失 {missing}，候选新增 {extra}")

    results, regressed, improved, noise_warnings = [], [], [], []
    for case_id in old_cases:
        old = _summarize_case(old_cases[case_id], min_case_pass_rate)
        new = _summarize_case(new_cases[case_id], min_case_pass_rate)
        score_delta = new["score"] - old["score"]
        reasons = []
        if old["passed"] and not new["passed"]:
            reasons.append("pass_to_fail")
        if ("runs" in old or "runs" in new) and new["case_pass_rate"] < old["case_pass_rate"]:
            reasons.append("case_pass_rate_drop")
        if min(old["trials"], new["trials"]) < min_trials:
            reasons.append("insufficient_trials")
        if score_delta < 0 and -score_delta > max_regression and (
            max_regression == 0 or -score_delta - max_regression > 1e-9
        ):
            reasons.append("score_drop")
        result = {"id": case_id, "name": new["name"], "baseline": old, "candidate": new,
                  "score_delta": score_delta, "duration_delta_sec": new["duration_sec"] - old["duration_sec"],
                  "regression_reasons": reasons}
        results.append(result)
        if reasons:
            regressed.append(result)
        elif score_delta < 0:
            noise_warnings.append({"id": case_id, "name": new["name"], "type": "score_drop_within_tolerance",
                                   "score_delta": score_delta, "max_regression": max_regression})
        if not old["passed"] and new["passed"]:
            improved.append(result)
    before = _metrics([case["baseline"] for case in results])
    after = _metrics([case["candidate"] for case in results])
    delta = {key: after[key] - before[key] for key in before}
    rejection_reasons = []
    if regressed:
        rejection_reasons.append("case_regression")
    if after["pass_rate"] < min_pass_rate:
        rejection_reasons.append("min_pass_rate")
    if rejection_reasons:
        verdict = "REJECT_REGRESSION"
    elif delta["pass_rate"] > 0 or (
        delta["mean_score"] > 1e-9 and delta["mean_score"] >= min_score_gain
    ) or (
        min_score_gain == 0 and delta["median_duration_sec"] < -1e-9
    ):
        verdict = "APPROVE_HOTSWAP"
    else:
        verdict = "NO_SIGNIFICANT_GAIN"
    return {"skill": baseline["skill"], "baseline_version": baseline["version"],
            "candidate_version": candidate["version"], "verdict": verdict, "case_count": len(results),
            "baseline": before, "candidate": after, "delta": delta, "cases": results,
            "regressed_cases": regressed, "improved_cases": improved, "rejection_reasons": rejection_reasons,
            "noise_warnings": noise_warnings}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--baseline", required=True, type=Path)
    parser.add_argument("--candidate", required=True, type=Path)
    parser.add_argument("--min-pass-rate", type=float, default=1.0)
    parser.add_argument("--max-regression", type=float, default=2.0)
    parser.add_argument("--min-trials", type=int, default=1)
    parser.add_argument("--min-case-pass-rate", type=float, default=1.0)
    parser.add_argument("--min-score-gain", type=float, default=0.0)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    try:
        report = compare(load_evaluation(args.baseline), load_evaluation(args.candidate),
                         args.min_pass_rate, args.max_regression, min_trials=args.min_trials,
                         min_case_pass_rate=args.min_case_pass_rate, min_score_gain=args.min_score_gain)
        if args.json or args.out and args.out.suffix.lower() == ".json":
            output = json_text(report)
        else:
            output = (f"{report['verdict']} · {report['case_count']} 个样本\n"
                      f"通过率 {report['baseline']['pass_rate']:.1%} → {report['candidate']['pass_rate']:.1%}\n"
                      f"均分变化 {report['delta']['mean_score']:+.2f}，"
                      f"耗时中位数变化 {report['delta']['median_duration_sec']:+.2f} 秒\n"
                      f"退步 {len(report['regressed_cases'])} 项，新增通过 {len(report['improved_cases'])} 项\n")
            for case in report["regressed_cases"]:
                output += f"- {case['id']} {case['name']}（{', '.join(case['regression_reasons'])}）\n"
            for case in report["improved_cases"]:
                output += f"+ {case['id']} {case['name']}（新增通过）\n"
            for case in report["noise_warnings"]:
                output += f"~ {case['id']} {case['name']}（容差内分数变化 {case['score_delta']:+.2f}）\n"
        if args.out:
            atomic_write_text(args.out, output)
        print(output, end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 2 if report["verdict"] == "REJECT_REGRESSION" else 0


if __name__ == "__main__":
    raise SystemExit(main())
