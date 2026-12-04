"""从批次事件或运行摘要读取统一回执。"""

import argparse
import json
import math
import os
import re
import tempfile
from datetime import datetime, timezone
from pathlib import Path


SUCCESS = frozenset({"completed", "success", "succeeded", "passed", "ok"})
FAILURE = frozenset({"failed", "failure", "error", "blocked", "timed_out", "timeout", "aborted"})
MODES = ("auto", "jsonl-events", "run-summaries")


def atomic_write_text(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temp, path)
    finally:
        Path(temp).unlink(missing_ok=True)


def json_text(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def add_input_arguments(parser):
    parser.add_argument("--runs-dir", type=Path, required=True)
    parser.add_argument("--mode", choices=MODES, default="auto")
    parser.add_argument("--include-title-regex")
    parser.add_argument("--exclude-title-regex")


def read_args(args):
    return read_records(args.runs_dir, args.mode, args.include_title_regex, args.exclude_title_regex)


def timestamp(value):
    result = datetime.fromisoformat(value.removesuffix("Z") + ("+00:00" if value.endswith("Z") else ""))
    return result.replace(tzinfo=timezone.utc) if result.tzinfo is None else result.astimezone(timezone.utc)


def number(value, field, *, integer=False, minimum=0):
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
        raise ValueError(f"{field} 必须是有限数值")
    if (minimum is not None and value < minimum) or (integer and not isinstance(value, int)):
        raise ValueError(f"{field} 数值超出允许范围或类型错误")
    return value


def _normalize(raw):
    if not isinstance(raw, dict):
        raise ValueError("批次回执必须是对象")
    record = {}
    for field in ("batch_id", "title", "worker_id", "version", "started_at", "ended_at",
                  "status", "iteration_action", "error"):
        value = raw.get(field, "")
        if value is None:
            value = ""
        if not isinstance(value, str) or (field in {"batch_id", "started_at", "status"} and not value.strip()):
            raise ValueError(f"{field} 必须是有效文本")
        record[field] = value
    record["status"] = record["status"].strip().lower().replace("-", "_")
    started = timestamp(record["started_at"])
    ended = timestamp(record["ended_at"]) if record["ended_at"] else started
    if ended < started:
        raise ValueError("ended_at 早于 started_at")
    for field, default, minimum in (("attempt", 1, 1), ("worker_streak", 0, 0),
                                    ("exit_code", 0, None), ("command_count", 0, 0),
                                    ("actionable_skips", 0, 0)):
        record[field] = number(raw.get(field, default), field, integer=True, minimum=minimum)
    record["duration_sec"] = number(raw.get("duration_sec", (ended - started).total_seconds()), "duration_sec")
    record["rework_sec"] = number(raw.get("rework_sec", 0), "rework_sec")
    record["first_command_failed"] = raw.get("first_command_failed", False)
    if not isinstance(record["first_command_failed"], bool):
        raise ValueError("first_command_failed 必须是布尔值")
    return record


def is_failure(record):
    return record["exit_code"] != 0 or record["status"] in FAILURE


def is_success(record):
    return record["status"] in SUCCESS and not is_failure(record)


def _summaries(data):
    if isinstance(data, list):
        return data
    if isinstance(data, dict):
        if "batch_id" in data:
            return [data]
        for key in ("records", "runs", "batches", "events", "summary"):
            if key in data and (isinstance(data[key], list) or
                                isinstance(data[key], dict) and "batch_id" in data[key]):
                return _summaries(data[key])
    return []


def _read_jsonl(path):
    with path.open(encoding="utf-8-sig") as stream:
        for lineno, line in enumerate(stream, 1):
            if line.strip():
                yield f"{path}:{lineno}", line


def read_records(runs_dir, mode="auto", include_title_regex=None, exclude_title_regex=None):
    runs_dir = Path(runs_dir)
    if not runs_dir.is_dir():
        raise ValueError(f"运行目录不存在：{runs_dir}")
    if mode not in MODES:
        raise ValueError(f"未知读取模式：{mode}")
    try:
        include = re.compile(include_title_regex) if include_title_regex is not None else None
        exclude = re.compile(exclude_title_regex) if exclude_title_regex is not None else None
    except re.error as exc:
        raise ValueError(f"标题正则表达式无效：{exc}") from exc
    event_paths = sorted(
        path for path in runs_dir.rglob("*.jsonl") if path.name.lower() != "ledger.jsonl"
    ) if mode != "run-summaries" else []
    records = {}
    if mode == "run-summaries" or (mode == "auto" and not event_paths):
        sources = ((str(path), path.read_text(encoding="utf-8-sig")) for path in sorted(runs_dir.rglob("*.json")))
    else:
        sources = (item for path in event_paths for item in _read_jsonl(path))
    for source, content in sources:
        try:
            data = json.loads(content)
            for raw in ([data] if event_paths else _summaries(data)):
                record = _normalize(raw)
                key = (record["batch_id"], record["attempt"])
                previous = records.get(key)
                if previous is None or timestamp(record["ended_at"] or record["started_at"]) >= timestamp(
                    previous["ended_at"] or previous["started_at"]
                ):
                    records[key] = record
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{source}：{exc}") from exc
    return sorted(
        (record for record in records.values()
         if (include is None or include.search(record["title"])) and
         (exclude is None or not exclude.search(record["title"]))),
        key=lambda record: (timestamp(record["started_at"]), record["batch_id"], record["attempt"]),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    add_input_arguments(parser)
    args = parser.parse_args()
    try:
        print(json_text(read_args(args)), end="")
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
