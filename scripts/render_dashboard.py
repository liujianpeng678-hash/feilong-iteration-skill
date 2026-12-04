"""将批次、回归样本与哨兵状态写成可离线打开的 HTML。"""

import argparse
from html import escape
from pathlib import Path

from batch_records import add_input_arguments, atomic_write_text, is_success, read_args
from eval_ab import compare, load_evaluation
from scorecard_5batch import build_scorecard
from watch_batch_anomalies import load_config, scan


STYLE = """
* { box-sizing: border-box; }
body { margin: 0; background: #eef2ef; color: #172925; font: 15px/1.55 system-ui, sans-serif; }
main { max-width: 1120px; margin: auto; padding: clamp(16px, 4vw, 44px); min-width: 0; }
h1, h2, p { margin: 0; }
h1 { font-size: clamp(28px, 5vw, 44px); line-height: 1.2; margin-bottom: 18px; }
h2 { font-size: 20px; margin-bottom: 12px; }
section { min-width: 0; margin-top: 18px; padding: clamp(12px, 2.5vw, 24px); border-radius: 12px;
          border: 1px solid #dbe3dd; background: #fff; }
.metrics { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(145px, 100%), 1fr)); gap: 10px; }
.metric { min-width: 0; border: 1px solid #dbe3dd; border-radius: 10px; padding: 12px; background: #fff; }
.metric strong { display: block; font-size: 25px; }
.metric span, .empty, .chart-note { color: #465e54; }
table { width: 100%; table-layout: fixed; border-collapse: collapse; }
td, th { text-align: left; padding: 8px 5px; border-bottom: 1px solid #dbe3dd; vertical-align: top; }
td, th, .metric, li, p { overflow-wrap: anywhere; }
th { background: #f2f6f3; color: #28453c; }
svg { display: block; width: 100%; height: auto; }
.chart-note { margin-top: 8px; }
.status { font-weight: 700; }
.warn { color: #a13724; }
@media (max-width: 680px) {
  table, tbody, tr, td { display: block; width: 100%; }
  thead { position: absolute; width: 1px; height: 1px; padding: 0; overflow: hidden; clip-path: inset(50%); }
  tbody tr { margin: 8px 0; border: 1px solid #dbe3dd; border-radius: 8px; padding: 5px 9px; }
  td { display: grid; grid-template-columns: minmax(0, 2fr) minmax(0, 3fr); gap: 6px; }
  td:last-child { border: 0; }
  td::before { content: attr(data-label); font-weight: 600; }
}
"""

PALETTE = ("#147961", "#6848a1", "#ae5718", "#246896", "#a93462", "#576d23")


def _table(headers, rows, label):
    headings = "".join(f'<th scope="col">{escape(header)}</th>' for header in headers)
    body = "".join(
        "<tr>" + "".join(
            f'<td data-label="{escape(header)}"><span>{escape(str(value))}</span></td>'
            for header, value in zip(headers, row)
        ) + "</tr>"
        for row in rows
    )
    return f'<table aria-label="{escape(label)}"><thead><tr>{headings}</tr></thead><tbody>{body}</tbody></table>'


def _chart(batches):
    if not batches:
        return '<p class="empty">暂无批次回执。</p>'
    versions = list(dict.fromkeys(batch["version"] for batch in batches))
    colors = {version: PALETTE[index % len(PALETTE)] for index, version in enumerate(versions)}
    peak = max(batch["duration_sec"] for batch in batches) or 1
    step = 680 / len(batches)
    bar_width = min(24, step * 0.75)
    points, marks = [], []
    for index, batch in enumerate(batches):
        x = 42 + step * (index + 0.5)
        y = 148 - 114 * batch["duration_sec"] / peak
        points.append(f"{x:.2f},{y:.2f}")
        version = batch["version"]
        label = escape(f"{batch['batch_id']} · {batch['duration_sec']:g} 秒 · {version or '未标记版本'}")
        marks.append(f'<g><title>{label}</title><circle cx="{x:.2f}" cy="{y:.2f}" r="3.5" fill="{colors[version]}"/>'
                     f'<rect x="{x-bar_width/2:.2f}" y="159" width="{bar_width:.2f}" height="10" '
                     f'rx="2" fill="{colors[version]}"/></g>')
        if index % max(1, (len(batches) + 9) // 10) == 0:
            marks.append(f'<text x="{x:.2f}" y="187" text-anchor="middle" fill="#465e54" font-size="12">'
                         f'{escape(batch["batch_id"][:12])}</text>')
    legend = " · ".join(
        f'<span style="color:{colors[version]}">{escape(version or "未标记版本")}</span>' for version in versions
    )
    return (f'<svg viewBox="0 0 740 195" role="img" aria-label="逐批耗时与版本演进">'
            f'<path d="M42 34V148H722" fill="none" stroke="#c3d1c8"/>'
            f'<text x="36" y="38" text-anchor="end" font-size="12" fill="#465e54">{peak:g}</text>'
            f'<text x="36" y="152" text-anchor="end" font-size="12" fill="#465e54">0</text>'
            f'<polyline points="{" ".join(points)}" fill="none" stroke="#20483d" stroke-width="2"/>'
            f'{"".join(marks)}</svg><p class="chart-note">折线为耗时（秒），色块为各批生效版本。{legend}</p>')


def _window_table(windows):
    if not windows:
        return '<p class="empty">暂无自然窗口。</p>'
    headers = ("窗口", "完成率", "失败率", "平均／中位／P90 秒", "命令数中位", "首命令失败率", "返工秒", "版本分布", "免改批数")
    rows = [
        (f"Window {window['window']}" + ("" if window["complete"] else "（未满）"),
         f"{window['completion_rate']:.1%}", f"{window['failure_rate']:.1%}",
         f"{window['mean_duration_sec']:.1f} / {window['median_duration_sec']:.1f} / {window['p90_duration_sec']:.1f}",
         f"{window['median_command_count']:g}", f"{window['first_command_failure_rate']:.1%}",
         f"{window['total_rework_sec']:g}",
         "，".join(f"{version or '未标记'} × {count}" for version, count in window["version_distribution"].items()),
         window["no_change_batches"])
        for window in windows
    ]
    return _table(headers, rows, "自然窗口对比")


def _ab_table(report):
    if report is None:
        return '<p class="empty">未提供 A/B 评估样本。</p>'
    rows = []
    for item in report["cases"]:
        before, after = item["baseline"], item["candidate"]
        labels = ["通过" if result["passed"] else "失败" for result in (before, after)]
        rows.append((item["id"], item["name"], " → ".join(labels),
                     f"{before['score']:g} → {after['score']:g} ({item['score_delta']:+.2f})",
                     f"{before['duration_sec']:g} → {after['duration_sec']:g}",
                     "退步" if item["regression_reasons"] else "符合门禁", after.get("notes", "")))
    return (f'<p class="status">{escape(report["baseline_version"])} → {escape(report["candidate_version"])}'
            f' · {report["verdict"]}</p>'
            + _table(("ID", "样本", "结果", "得分", "耗时（秒）", "门禁", "备注"), rows, "A/B 样本明细"))


def _sentinel(anomalies):
    if not anomalies:
        return '<p class="status">OK · 当前未发现异常。</p>'
    labels = {"batch_failure": "批次失败", "first_command_failed": "首命令失败", "actionable_skips": "可修跳过",
              "duration_spike": "耗时尖峰", "worker_streak": "连跑超限", "command_count": "命令数超限"}
    rows = [(item["batch_id"], item["attempt"], labels[item["type"]], item["value"],
             "—" if item["limit"] is None else item["limit"]) for item in anomalies]
    return (f'<p class="status warn">ANOMALY_DETECTED · {len(anomalies)} 项异常</p>'
            + _table(("批次", "尝试", "异常", "观测值", "上限"), rows, "哨兵异常"))


def render(report, comparison, anomalies):
    batches = report["batches"]
    trend = report["comparisons"]
    latest = trend[-1]["median_speedup"] if trend else None
    passed = f"{sum(is_success(batch) for batch in batches) / len(batches):.1%}" if batches else "—"
    metrics = (("总批数", report["total_batches"]),
               ("窗口中位耗时改善", "—" if latest is None else f"{latest:+.1%}"),
               ("批次通过率", passed),
               ("A/B 样本均分变化", "—" if comparison is None else f"{comparison['delta']['mean_score']:+.2f}"))
    cards = "".join(f'<div class="metric"><span>{label}</span><strong>{value}</strong></div>' for label, value in metrics)
    decisions = "".join(
        f'<li>Window {item["from_window"]} → Window {item["to_window"]} · {item["verdict"]}</li>' for item in trend
    )
    verdict = f"<ul>{decisions}</ul>" if decisions else f'<p class="empty">{report["verdict"]}</p>'
    return f"""<!doctype html>
<html lang="zh-CN">
<head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>批次趋势看板</title><style>{STYLE}</style></head>
<body><main>
<h1>批次趋势看板</h1>
<div class="metrics">{cards}</div>
<section><h2>逐批耗时与版本演进</h2>{_chart(batches)}</section>
<section><h2>{report["window_size"]} 批窗口对比</h2>{_window_table(report["windows"])}{verdict}</section>
<section><h2>A/B 样本明细</h2>{_ab_table(comparison)}</section>
<section><h2>哨兵状态</h2>{_sentinel(anomalies)}</section>
</main></body></html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_input_arguments(parser)
    parser.add_argument("--baseline", type=Path)
    parser.add_argument("--candidate", type=Path)
    parser.add_argument("--window-size", type=int, default=5)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--output", type=Path, default=Path("dashboard.html"))
    args = parser.parse_args()
    if bool(args.baseline) != bool(args.candidate):
        parser.error("--baseline 和 --candidate 必须同时提供")
    try:
        records = read_args(args)
        report = build_scorecard(records, args.window_size)
        comparison = compare(load_evaluation(args.baseline), load_evaluation(args.candidate)) if args.baseline else None
        atomic_write_text(args.output, render(report, comparison, scan(records, load_config(args.config))))
        print(f"看板已生成：{args.output}")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
