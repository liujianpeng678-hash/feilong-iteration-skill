"""按首次开工时间生成固定自然批窗口及相邻窗口趋势。"""

import argparse
import math
import statistics
from collections import Counter
from pathlib import Path

from batch_records import add_input_arguments, atomic_write_text, is_failure, is_success, json_text, read_args, timestamp


def group_batches(records):
    batches = {}
    for record in records:
        batches.setdefault(record["batch_id"], []).append(record)
    grouped = []
    for batch_id, attempts in batches.items():
        first = min(attempts, key=lambda record: timestamp(record["started_at"]))
        final = max(attempts, key=lambda record: record["attempt"])
        grouped.append({
            **final, "batch_id": batch_id, "started_at": first["started_at"],
            "attempt_count": len(attempts),
            "duration_sec": sum(item["duration_sec"] for item in attempts),
            "command_count": sum(item["command_count"] for item in attempts),
            "first_command_failed": any(item["first_command_failed"] for item in attempts),
            "rework_sec": sum(item["rework_sec"] for item in attempts),
        })
    return sorted(grouped, key=lambda batch: (timestamp(batch["started_at"]), batch["batch_id"]))


def _window(batches, index, size):
    durations = sorted(batch["duration_sec"] for batch in batches)
    count = len(batches)
    return {
        "window": index, "batch_ids": [batch["batch_id"] for batch in batches],
        "batch_count": count, "complete": count == size,
        "completion_rate": sum(is_success(batch) for batch in batches) / count,
        "failure_rate": sum(is_failure(batch) for batch in batches) / count,
        "mean_duration_sec": statistics.mean(durations),
        "median_duration_sec": statistics.median(durations),
        "p90_duration_sec": durations[math.ceil(0.9 * count) - 1],
        "median_command_count": statistics.median(batch["command_count"] for batch in batches),
        "first_command_failure_rate": sum(batch["first_command_failed"] for batch in batches) / count,
        "total_rework_sec": sum(batch["rework_sec"] for batch in batches),
        "version_distribution": dict(sorted(Counter(batch["version"] for batch in batches).items())),
        "no_change_batches": sum(batch["iteration_action"].strip().casefold() in {
            "no_change", "no-change", "本批免改"
        } for batch in batches),
    }


def _compare(previous, current):
    quality = (current["completion_rate"] - previous["completion_rate"],
               previous["failure_rate"] - current["failure_rate"],
               previous["first_command_failure_rate"] - current["first_command_failure_rate"])
    efficiency = []
    for key in ("median_duration_sec", "p90_duration_sec", "median_command_count", "total_rework_sec"):
        delta = previous[key] - current[key]
        # 至少跨过 5%，避免耗时或执行成本的轻微波动触发裁定。
        threshold = max(previous[key] * 0.05, 0.000001)
        efficiency.append(1 if delta >= threshold else -1 if delta <= -threshold else 0)
    if any(value < 0 for value in quality):
        verdict = "regressed"
    elif any(value > 0 for value in quality):
        verdict = "improved"
    else:
        vote = sum(efficiency)
        verdict = "improved" if vote > 0 else "regressed" if vote < 0 else "stable"
    baseline = previous["median_duration_sec"]
    speedup = (baseline - current["median_duration_sec"]) / baseline if baseline else None
    return {"from_window": previous["window"], "to_window": current["window"],
            "verdict": verdict, "median_speedup": speedup}


def build_scorecard(records, window_size=5):
    if window_size < 1:
        raise ValueError("window-size 必须为正整数")
    batches = group_batches(records)
    windows = [_window(batches[start:start + window_size], index, window_size)
               for index, start in enumerate(range(0, len(batches), window_size), 1)]
    complete = [window for window in windows if window["complete"]]
    comparisons = [_compare(previous, current) for previous, current in zip(complete, complete[1:])]
    return {"window_size": window_size, "total_batches": len(batches), "batches": batches,
            "windows": windows, "comparisons": comparisons,
            "verdict": comparisons[-1]["verdict"] if comparisons else "baseline_only"}


def as_markdown(report):
    lines = ["# 批次趋势计分卡", "", f"总批数 {report['total_batches']} · 裁定 `{report['verdict']}`", "",
             "|窗口|批次|完成率|失败／阻断率|平均秒|中位秒|P90 秒|命令数中位|首命令失败率|返工秒|版本分布|免改批数|",
             "|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|---:|" ]
    for window in report["windows"]:
        label = f"Window {window['window']}" + ("（未满）" if not window["complete"] else "")
        versions = ", ".join(f"{version} × {count}" for version, count in window["version_distribution"].items())
        versions = versions.replace("|", "\\|").replace("\n", " ").replace("\r", " ")
        lines.append(f"|{label}|{window['batch_count']}|{window['completion_rate']:.1%}|{window['failure_rate']:.1%}|"
                     f"{window['mean_duration_sec']:.1f}|{window['median_duration_sec']:.1f}|{window['p90_duration_sec']:.1f}|"
                     f"{window['median_command_count']:g}|{window['first_command_failure_rate']:.1%}|"
                     f"{window['total_rework_sec']:g}|{versions}|{window['no_change_batches']}|")
    for comparison in report["comparisons"]:
        speed = comparison["median_speedup"]
        label = "—" if speed is None else f"{speed:.1%}"
        lines.append(f"\n- Window {comparison['from_window']} → Window {comparison['to_window']} · "
                     f"`{comparison['verdict']}` · 中位耗时改善 {label}")
    return "\n".join(lines) + "\n"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_input_arguments(parser)
    parser.add_argument("--window-size", type=int, default=5)
    parser.add_argument("--format", choices=("markdown", "json"), default="markdown")
    parser.add_argument("--out", type=Path)
    args = parser.parse_args()
    try:
        report = build_scorecard(read_args(args), args.window_size)
        output = json_text(report) if args.format == "json" else as_markdown(report)
        if args.out:
            atomic_write_text(args.out, output)
        print(output, end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
