"""记录跨会话事件，按最近一次复盘后的追加顺序检查触发条件。"""

import argparse
import json
from datetime import datetime, timezone
from pathlib import Path


DEFAULT_LEDGER = Path(".feilong/ledger.jsonl")
KEY_FIELDS = {"delivery": "task_key", "correction": "cause_key"}


def _json_line(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def append_event(path, event):
    path.parent.mkdir(parents=True, exist_ok=True)
    line = (_json_line(event) + "\n").encode("utf-8")
    with path.open("ab", buffering=0) as ledger:
        ledger.write(line)


def check_events(path, skill, delivery_threshold, correction_threshold):
    groups = {"delivery": {}, "correction": {}}
    try:
        ledger = path.open(encoding="utf-8-sig")
    except FileNotFoundError:
        ledger = None
    if ledger is not None:
        with ledger:
            for line_number, line in enumerate(ledger, 1):
                if not line.strip():
                    continue
                try:
                    record = json.loads(line)
                    if not isinstance(record, dict):
                        raise ValueError("记录必须是 JSON 对象")
                    if record.get("skill") != skill:
                        continue
                    event = record.get("event")
                    if event == "review":
                        for group in groups.values():
                            group.clear()
                    elif event in KEY_FIELDS:
                        key = record.get(KEY_FIELDS[event])
                        if not isinstance(key, str) or not key.strip():
                            raise ValueError(f"缺少有效的 {KEY_FIELDS[event]}")
                        count, _ = groups[event].get(key, (0, ""))
                        groups[event][key] = (count + 1, record.get("summary", ""))
                except (TypeError, ValueError) as exc:
                    raise ValueError(f"账本第 {line_number} 行无效：{exc}") from exc

    triggers = []
    for event, threshold in (("delivery", delivery_threshold), ("correction", correction_threshold)):
        for key, (count, latest_summary) in sorted(groups[event].items()):
            if count >= threshold:
                triggers.append({"type": f"{event}_threshold", "key": key, "count": count,
                                 "threshold": threshold, "latest_summary": latest_summary})
    return {"skill": skill, "triggered": bool(triggers), "triggers": triggers}


def _nonempty(value):
    if not value.strip():
        raise argparse.ArgumentTypeError("参数不能为空")
    return value


def _positive_int(value):
    number = int(value)
    if number < 1:
        raise argparse.ArgumentTypeError("阈值至少为 1")
    return number


def _timestamp(value):
    try:
        datetime.fromisoformat(value[:-1] + "+00:00" if value.endswith("Z") else value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("时间须为 ISO 8601 格式") from exc
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    record = commands.add_parser("record", help="记录交付或纠正")
    check = commands.add_parser("check", help="检查复盘触发条件")
    review = commands.add_parser("mark-reviewed", help="登记复盘水位线")
    for command in (record, check, review):
        command.add_argument("--ledger", type=Path, default=DEFAULT_LEDGER)
        command.add_argument("--skill", type=_nonempty, required=True)
    record.add_argument("--event", choices=tuple(KEY_FIELDS), required=True)
    record.add_argument("--task-key", type=_nonempty)
    record.add_argument("--cause-key", type=_nonempty)
    record.add_argument("--summary", type=_nonempty, required=True)
    record.add_argument("--evidence", type=_nonempty, required=True)
    record.add_argument("--timestamp", type=_timestamp)
    check.add_argument("--delivery-threshold", type=_positive_int, default=3)
    check.add_argument("--correction-threshold", type=_positive_int, default=2)
    check.add_argument("--json", action="store_true")
    check.add_argument("--exit-on-trigger", action="store_true")
    review.add_argument("--summary", type=_nonempty, required=True)
    review.add_argument("--outcome", choices=("improved", "no_change", "pending_verification"), required=True)
    args = parser.parse_args()

    try:
        if args.command == "check":
            report = check_events(args.ledger, args.skill, args.delivery_threshold, args.correction_threshold)
            if args.json:
                print(_json_line(report))
            elif report["triggered"]:
                print(f"{args.skill} 达到复盘条件")
                labels = {"delivery_threshold": "同类交付", "correction_threshold": "同因纠正"}
                for trigger in report["triggers"]:
                    print(f"- {labels[trigger['type']]} {trigger['key']} "
                          f"{trigger['count']}/{trigger['threshold']} · {trigger['latest_summary']}")
            else:
                print(f"{args.skill} 尚未达到复盘条件")
            return 2 if args.exit_on_trigger and report["triggered"] else 0

        now = datetime.now(timezone.utc).isoformat()
        event = {"skill": args.skill, "summary": args.summary, "timestamp": now}
        if args.command == "record":
            key_field = KEY_FIELDS[args.event]
            key = getattr(args, key_field)
            if args.event == "correction" and key is None:
                record.error("记录纠正须提供 --cause-key")
            event.update(event=args.event, evidence=args.evidence, timestamp=args.timestamp or now)
            event[key_field] = key or args.skill
        else:
            event.update(event="review", outcome=args.outcome)
        append_event(args.ledger, event)
        print(_json_line(event))
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
