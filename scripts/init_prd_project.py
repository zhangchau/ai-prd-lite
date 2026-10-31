#!/usr/bin/env python3
"""Create a concise AI PRD from the bundled template without overwriting files."""

from __future__ import annotations

import argparse
import re
import sys
from datetime import date
from pathlib import Path

SKILL_ROOT = Path(__file__).resolve().parents[1]
TEMPLATE = SKILL_ROOT / "assets" / "prd-template.md"

TYPE_LABELS = {
    "real": "真实工作项目",
    "course": "课程项目",
    "simulation": "模拟项目",
}


def safe_name(value: str) -> str:
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f]', "_", value.strip())
    value = re.sub(r"\s+", "_", value).strip("._")
    if not value:
        raise ValueError("项目名称不能在清理后为空")
    return value[:100]


def render(template: str, name: str, project_type: str, today: str) -> str:
    text = template
    text = re.sub(r"^title:.*$", f"title: {name} AI产品PRD", text, count=1, flags=re.M)
    text = re.sub(r"^type:.*$", "type: PRD", text, count=1, flags=re.M)
    text = re.sub(r"^created:.*$", f"created: {today}", text, count=1, flags=re.M)
    text = re.sub(r"^version:.*$", "version: V0.1.0", text, count=1, flags=re.M)
    text = re.sub(r"^tags:.*$", "tags: [AI产品转行班, PRD]", text, count=1, flags=re.M)
    text = text.replace("{{项目名称}}", name, 1)
    text = text.replace(
        "{{真实工作项目 / 课程项目 / 模拟项目}}", TYPE_LABELS[project_type], 1
    )
    return text


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name", help="项目名称")
    parser.add_argument("--output-dir", default=".", help="输出目录")
    parser.add_argument("--project-type", choices=TYPE_LABELS, default="course")
    args = parser.parse_args()

    out_dir = Path(args.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    target = out_dir / f"{safe_name(args.name)}_AI产品PRD.md"
    if target.exists():
        print(f"拒绝覆盖已有文件：{target}", file=sys.stderr)
        return 1
    template = TEMPLATE.read_text(encoding="utf-8")
    target.write_text(
        render(template, args.name, args.project_type, date.today().isoformat()),
        encoding="utf-8",
    )
    print(target)
    return 0


if __name__ == "__main__":
    sys.exit(main())
