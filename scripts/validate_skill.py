"""校验 Skill 入口的 frontmatter、控熵门禁与本地链接。"""

import argparse
import json
import re
from pathlib import Path
from urllib.parse import unquote, urlsplit

from batch_records import json_text


KEYS = {"name", "description", "license", "allowed-tools", "metadata"}
FIELD = re.compile(r"(?P<key>[\w.-]+)\s*:\s*(?P<value>.*)")
SCALAR_PART = re.compile(r""" "(?:\\.|[^"\\])*" | '(?:''|[^'])*' | [^"',\#]+ """, re.X)
LINK = re.compile(r"""!?\[[^\]\n]*\]\(\s*(<[^>\n]+>|(?:\\.|[^\s()\\]|\([^()\n]*\))+)(?:\s+["'][^"'\n]*["'])?\s*\)""")


def _without_comment(value):
    for match in SCALAR_PART.finditer(value):
        end = match.end()
        if end < len(value) and value[end] == "#" and value[end - 1].isspace():
            return value[:end].rstrip()
    return "" if value.startswith("#") else value


def _scalar(value):
    value = _without_comment(value.strip())
    if value.startswith('"'):
        value = json.loads(value)
    elif value.startswith("'"):
        if not re.fullmatch(r"'(?:[^']|'')*'", value):
            raise ValueError("单引号标量格式无效")
        value = value[1:-1].replace("''", "'")
    elif value.casefold() in {"null", "~", "true", "false"} or value[:1] in ("[", "{", "&", "*", "!"):
        raise ValueError("需要非空文本标量")
    elif re.search(r":(?:\s|$)", value):
        raise ValueError("含冒号的文本需要加引号")
    if not value or not value.strip() or "<" in value or ">" in value or "[TODO:" in value.upper():
        raise ValueError("值为空或含尖括号、占位符")
    return value


def _flow_items(value, opening, closing):
    value = _without_comment(value)
    if not value.startswith(opening) or not value.endswith(closing):
        raise ValueError("行内集合边界无效")
    body = value[1:-1].strip()
    if not body:
        raise ValueError("集合不能为空")
    parts = re.split(r''',(?=(?:[^"'\\]|\\.|"(?:\\.|[^"\\])*"|'(?:''|[^'])*')*$)''', body)
    if not parts[-1].strip():
        parts.pop()
    return parts


def _metadata(lines):
    values = {}
    for line in lines:
        field = FIELD.fullmatch(line.strip())
        if not field or field["key"] in values:
            raise ValueError("metadata 字段非法或重复")
        values[field["key"]] = _scalar(field["value"])
    if not values:
        raise ValueError("metadata 不能为空")
    return values


def _field_value(key, value, children):
    value = _without_comment(value)
    content = [line for line in children if line.strip() and not line.lstrip().startswith("#")]
    if re.fullmatch(r"[|>][+-]?", value):
        if key not in {"description", "license"} or not any(line.strip() for line in children):
            raise ValueError("多行文本无效")
        for line in children:
            if any(marker in line.upper() for marker in ("<", ">", "[TODO:")):
                raise ValueError("多行文本含尖括号或占位符")
        delimiter = " " if value.startswith(">") else "\n"
        return delimiter.join(line.strip() for line in children).strip()
    if content and value:
        raise ValueError("行内值后存在意外的缩进内容")
    if key == "metadata" and (content or value.startswith("{")):
        if content and len({len(line) - len(line.lstrip()) for line in content}) != 1:
            raise ValueError("metadata 须使用同一缩进层级")
        return _metadata(content or _flow_items(value, "{", "}"))
    if key == "metadata":
        raise ValueError("metadata 须为非空映射")
    if key == "allowed-tools" and value.startswith("["):
        return [_scalar(item) for item in _flow_items(value, "[", "]")]
    if key == "allowed-tools" and content:
        if len({len(line) - len(line.lstrip()) for line in content}) != 1 or any(
            not line.strip().startswith("- ") for line in content
        ):
            raise ValueError("allowed-tools 须使用同一缩进层级的列表")
        return [_scalar(line.strip()[2:]) for line in content]
    if content:
        raise ValueError("标量字段不能含缩进子项")
    return _scalar(value)


def _frontmatter(lines):
    if not lines or lines[0].rstrip() != "---":
        raise ValueError("首行必须为 frontmatter 分隔符")
    try:
        end = next(index for index in range(1, len(lines)) if lines[index].rstrip() == "---")
    except StopIteration as exc:
        raise ValueError("frontmatter 缺少结束分隔符") from exc
    fields = {}
    key = None
    for line in lines[1:end]:
        if re.match(r" *\t", line):
            raise ValueError("frontmatter 缩进须使用空格")
        if not line.strip() or line.startswith(" "):
            if key is not None:
                fields[key][1].append(line)
            elif line.strip() and not line.lstrip().startswith("#"):
                raise ValueError("frontmatter 出现无主的缩进内容")
            continue
        if line.startswith("#"):
            continue
        field = FIELD.fullmatch(line)
        if not field or field["key"] not in KEYS or field["key"] in fields:
            raise ValueError(f"frontmatter 字段非法或重复：{line.partition(':')[0]}")
        key = field["key"]
        fields[key] = (field["value"], [])
    if not {"name", "description"} <= fields.keys():
        raise ValueError("frontmatter 必须包含 name 和 description")
    for key, (value, children) in fields.items():
        try:
            parsed = _field_value(key, value, children)
        except ValueError as exc:
            raise ValueError(f"{key}：{exc}") from exc
        if key == "name" and not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", parsed):
            raise ValueError("name 必须使用小写 kebab-case")
    return end


def _broken_links(lines, path, first_line):
    fence = None
    for lineno, line in enumerate(lines, first_line):
        marker = re.match(r"^ {0,3}(\x60{3,}|~{3,})(.*)$", line)
        if marker:
            token = marker[1]
            if fence is None:
                fence = token
            elif token[0] == fence[0] and len(token) >= len(fence) and not marker[2].strip():
                fence = None
            continue
        if fence is not None:
            continue
        for match in LINK.finditer(line):
            raw = match[1].removeprefix("<").removesuffix(">")
            # 仅解析相对目标，保留 Markdown 中转义的括号。
            raw = re.sub(r"\\([()])", r"\1", raw)
            target = urlsplit(raw)
            if target.scheme or target.netloc or not target.path or target.path.startswith("/"):
                continue
            if not (path.parent / unquote(target.path)).exists():
                yield f"第 {lineno} 行相对链接不存在：{raw}"


def validate(skill_dir, max_lines, max_bytes):
    path = skill_dir / "SKILL.md"
    report = {"passed": False, "lines": None, "bytes": None, "max_lines": max_lines,
              "max_bytes": max_bytes, "errors": []}
    errors = report["errors"]
    try:
        raw = path.read_bytes()
        report["bytes"] = len(raw)
        lines = raw.decode("utf-8-sig").splitlines()
        report["lines"] = len(lines)
        if len(lines) > max_lines:
            errors.append(f"行数 {len(lines)} 超出上限 {max_lines}")
        if len(raw) > max_bytes:
            errors.append(f"字节数 {len(raw)} 超出上限 {max_bytes}")
        body_start = 0
        try:
            body_start = _frontmatter(lines) + 1
        except ValueError as exc:
            errors.append(str(exc))
        errors.extend(_broken_links(lines[body_start:], path, body_start + 1))
    except (OSError, ValueError) as exc:
        errors.append(f"无法完成 SKILL.md 检查：{exc}")
    report["passed"] = not errors
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("skill_dir", type=Path)
    parser.add_argument("--max-lines", type=int, default=100)
    parser.add_argument("--max-bytes", type=int, default=8192)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = validate(args.skill_dir, args.max_lines, args.max_bytes)
    if args.json:
        print(json_text(report), end="")
    else:
        print("Skill 校验通过" if report["passed"] else "Skill 校验失败")
        if report["lines"] is not None:
            print(f"{report['lines']}/{report['max_lines']} 行，{report['bytes']}/{report['max_bytes']} 字节")
        for error in report["errors"]:
            print(f"- {error}")
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
