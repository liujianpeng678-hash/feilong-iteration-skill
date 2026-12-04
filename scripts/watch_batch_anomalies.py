"""扫描批次回执，检测失败、耗时、执行成本及换班异常。"""

import argparse
import json
import time
from pathlib import Path

from batch_records import add_input_arguments, atomic_write_text, is_failure, json_text, number, read_args


DEFAULTS = {"ignore_terms": [], "max_duration_sec": 180, "max_skips": 1,
            "max_commands": None, "max_streak": 5}


def load_config(path=None, **overrides):
    config = DEFAULTS.copy()
    if path is not None:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        if not isinstance(data, dict) or data.keys() - config.keys():
            raise ValueError("哨兵配置包含未知选项或格式无效")
        config.update(data)
    config.update({key: value for key, value in overrides.items() if value is not None})
    terms = config["ignore_terms"]
    if not isinstance(terms, list) or any(not isinstance(term, str) or not term.strip() for term in terms):
        raise ValueError("ignore_terms 必须是非空字符串组成的数组")
    for key in ("max_duration_sec", "max_skips", "max_commands", "max_streak"):
        if key != "max_commands" or config[key] is not None:
            number(config[key], key, integer=key != "max_duration_sec")
    return config


def scan(records, config):
    anomalies = []
    ignore_terms = [term.casefold() for term in config["ignore_terms"]]
    for record in records:
        searchable = f"{record['title']}\n{record['error']}".casefold()
        if any(term in searchable for term in ignore_terms):
            continue
        checks = []
        if is_failure(record):
            checks.append(("batch_failure", record["exit_code"], None))
        if record["first_command_failed"]:
            checks.append(("first_command_failed", True, None))
        for field, threshold, kind in (
            ("actionable_skips", "max_skips", "actionable_skips"),
            ("duration_sec", "max_duration_sec", "duration_spike"),
            ("worker_streak", "max_streak", "worker_streak"),
            ("command_count", "max_commands", "command_count"),
        ):
            limit = config[threshold]
            if limit is not None and record[field] > limit:
                checks.append((kind, record[field], limit))
        for kind, value, limit in checks:
            anomalies.append({"type": kind, "batch_id": record["batch_id"], "attempt": record["attempt"],
                              "worker_id": record["worker_id"], "title": record["title"],
                              "status": record["status"], "value": value, "limit": limit})
    return anomalies


def scan_report(anomalies):
    return {"event": "ANOMALY_DETECTED" if anomalies else "OK", "anomalies": anomalies}


def _fingerprint(anomaly):
    return json.dumps(anomaly, sort_keys=True, ensure_ascii=False, separators=(",", ":"))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_input_arguments(parser)
    parser.add_argument("--config", type=Path)
    parser.add_argument("--state-file", type=Path)
    parser.add_argument("--once", action="store_true")
    parser.add_argument("--interval", type=float, default=5)
    parser.add_argument("--max-duration-sec", type=float)
    parser.add_argument("--max-skips", type=int)
    parser.add_argument("--fail-on-anomaly", action="store_true")
    args = parser.parse_args()
    try:
        number(args.interval, "interval", minimum=0.001)
        config = load_config(args.config, max_duration_sec=args.max_duration_sec, max_skips=args.max_skips)
        previous = None
        if args.state_file and args.state_file.exists() and not args.once:
            state = json.loads(args.state_file.read_text(encoding="utf-8-sig"))
            if not isinstance(state, dict) or not isinstance(state.get("active"), list) or any(
                not isinstance(item, str) for item in state["active"]
            ):
                raise ValueError("哨兵状态文件无效")
            previous = set(state["active"])
        while True:
            anomalies = scan(read_args(args), config)
            current = {_fingerprint(item) for item in anomalies}
            if args.state_file and (args.once or current != previous or not args.state_file.exists()):
                atomic_write_text(args.state_file, json_text({"active": sorted(current)}))
            # 单次模式总是报告当前全量，持续模式仅在状态变化时输出。
            if args.once or current != previous or (args.fail_on_anomaly and anomalies):
                print(json.dumps(scan_report(anomalies), ensure_ascii=False), flush=True)
            if args.fail_on_anomaly and anomalies:
                return 2
            if args.once:
                return 0
            previous = current
            time.sleep(args.interval)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
