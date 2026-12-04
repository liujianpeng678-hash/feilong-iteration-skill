"""在交付状态生效前核查检查回执、产物和前后指标。"""

import argparse
import json
from pathlib import Path

from batch_records import json_text, number


VERIFIED_CLAIMS = {"verified_improved", "completed"}


def _has_comparison(data):
    metrics = data.get("metrics")
    if not isinstance(metrics, dict):
        return False
    before, after = metrics.get("before"), metrics.get("after")
    if not isinstance(before, dict) or not isinstance(after, dict) or not before or before.keys() != after.keys():
        return False
    try:
        for metric in before:
            if not metric.strip():
                return False
            number(before[metric], metric, minimum=None)
            number(after[metric], metric, minimum=None)
    except ValueError:
        return False
    return True


def verify(data, directory, strict=False):
    if not isinstance(data, dict):
        raise ValueError("证据须为 JSON 对象")
    status = data.get("claimed_status")
    if not isinstance(status, str) or not status.strip():
        raise ValueError("claimed_status 必须为非空文本")
    issues = []
    failed_check = False
    checks = data.get("checks")
    if not isinstance(checks, list) or not checks:
        issues.append("缺少有效的 checks")
    else:
        for index, check in enumerate(checks, 1):
            if not isinstance(check, dict) or not isinstance(check.get("name"), str) or not check["name"].strip():
                issues.append(f"第 {index} 项检查缺少有效名称")
                continue
            name = check["name"]
            if check.get("executed") is not True:
                issues.append(f"{name}：检查未执行")
            code = check.get("exit_code")
            if type(code) is not int or code != 0:
                issues.append(f"{name}：缺少成功退出码（记录为 {code!r}）")
                failed_check |= check.get("executed") is True and type(code) is int and code != 0
            artifact = check.get("artifact_path")
            if not isinstance(artifact, str) or not artifact.strip() or not (directory / artifact).exists():
                issues.append(f"{name}：缺少实际存在的产物")
    if not _has_comparison(data):
        issues.append("缺少同名且有效的前后对照指标（metrics.before / metrics.after）")
    blocked = bool(issues) and (strict or status in VERIFIED_CLAIMS)
    suggestion = ("blocked" if failed_check else "pending_real_verification") if issues else None
    return {"event": "BLOCKED" if blocked else "OK", "claimed_status": status, "issues": issues,
            "suggested_status": suggestion}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--evidence", required=True, type=Path)
    parser.add_argument("--strict", action="store_true")
    args = parser.parse_args()
    try:
        data = json.loads(args.evidence.read_text(encoding="utf-8-sig"))
        report = verify(data, args.evidence.resolve().parent, args.strict)
    except (OSError, ValueError) as exc:
        report = {"event": "BLOCKED", "claimed_status": None, "issues": [str(exc)],
                  "suggested_status": "pending_real_verification"}
    print(json_text(report), end="")
    return 2 if report["event"] == "BLOCKED" else 0


if __name__ == "__main__":
    raise SystemExit(main())
