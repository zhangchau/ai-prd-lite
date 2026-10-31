#!/usr/bin/env python3
"""Validate a concise AI PRD against the 7-section template contract.

Exit code 1 when any ERROR is found. WARN items need human review.
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

SECTIONS = [
    (1, "产品定位与问题"),
    (2, "用户故事与本期范围"),
    (3, "产品组成与主流程"),
    (4, "核心功能与交互"),
    (5, "AI 机制与可靠性"),
    (6, "验收与评测"),
    (7, "风险与待确认事项"),
]
HARNESS_LAYERS = [
    "Interaction", "Context", "Tool", "State", "Orchestration",
    "Execution", "Verification", "Monitoring", "Governance",
]
FORMS = ["Agentic Workflow", "Multi-Agent", "AI Workflow", "Agent"]
MIN_CHARS, MAX_CHARS = 3000, 4000


def strip_frontmatter(text: str) -> str:
    return re.sub(r"\A---\n.*?\n---\n", "", text, count=1, flags=re.S)


def readable_chars(text: str) -> int:
    """Count readable characters: CJK chars + latin words, excluding code/diagrams."""
    body = re.sub(r"```.*?```", "", text, flags=re.S)
    body = re.sub(r"!\[\[.*?\]\]|!\[.*?\]\(.*?\)", "", body)
    body = re.sub(r"^\|?[\s:|-]+\|?$", "", body, flags=re.M)  # table separators
    cjk = len(re.findall(r"[一-鿿]", body))
    words = len(re.findall(r"[A-Za-z0-9]+(?:[.\-/][A-Za-z0-9]+)*", body))
    return cjk + words


def section_body(text: str, num: int) -> str:
    m = re.search(rf"^## {num}\..*?$(.*?)(?=^## \d+\.|\Z)", text, flags=re.M | re.S)
    return m.group(1) if m else ""


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("path")
    args = parser.parse_args()
    raw = Path(args.path).read_text(encoding="utf-8")
    text = strip_frontmatter(raw)
    errors: list[str] = []
    warns: list[str] = []

    for num, title in SECTIONS:
        if not re.search(rf"^## {num}\.\s*{re.escape(title)}", text, flags=re.M):
            errors.append(f"缺少第 {num} 节「{title}」")

    if "{{" in text:
        errors.append(f"残留占位符 {{{{}}}} 共 {text.count('{{')} 处")
    if "〔" in text:
        errors.append(f"残留填写说明〔〕共 {text.count('〔')} 处")
    if "填写规则" in text:
        errors.append("未删除开头“填写规则”框")

    total = readable_chars(text)
    if total > MAX_CHARS:
        errors.append(f"可读文字 {total} 字，超过 {MAX_CHARS}")
    elif total < MIN_CHARS:
        warns.append(f"可读文字 {total} 字，少于 {MIN_CHARS}，检查是否写得过浅")

    mermaid = len(re.findall(r"```mermaid", text))
    if mermaid < 2:
        errors.append(f"Mermaid 图 {mermaid} 张，需架构图 + 主流程图")
    elif mermaid > 2:
        warns.append(f"Mermaid 图 {mermaid} 张，模板建议只放 2 张")

    s3 = section_body(text, 3)
    form_line = re.search(r"\*\*结论\*\*[:：]\s*(.+)", s3)
    if not form_line or not any(f in form_line.group(1) for f in FORMS):
        errors.append("3.3 缺少形态结论（AI Workflow / Agentic Workflow / Agent / Multi-Agent）")
    if "升级条件" not in s3:
        warns.append("3.3 未写升级条件")
    tags = set(re.findall(r"\[(规则|LLM|检索|工具|人工)\]", s3))
    if not {"LLM", "人工"} <= tags:
        warns.append(f"主流程节点标注仅有 {sorted(tags)}，至少应含 [LLM] 与 [人工]")

    s4 = section_body(text, 4)
    cards = re.findall(r"^### F\d", s4, flags=re.M)
    if not cards:
        errors.append("第 4 节没有功能卡（### F1 …）")
    for key in ["完成判定", "关键字段", "状态与用户所见", "权限与确认", "异常与恢复"]:
        if key not in s4:
            errors.append(f"第 4 节功能卡缺少「{key}」")
    if "非可运行原型" not in s4 and "暂不提供" not in s4:
        warns.append("第 4 节页面示意未标注“非可运行原型”，或未说明暂不提供")

    s5 = section_body(text, 5)
    for layer in HARNESS_LAYERS:
        row = re.search(rf"^\|\s*{layer}[^\n]*$", s5, flags=re.M)
        if not row:
            errors.append(f"Harness 九层缺少 {layer}")
        elif not re.search(r"重点|适用|不适用", row.group(0)):
            errors.append(f"Harness {layer} 未定级")
    focus = len(re.findall(r"^\|[^\n]*\|\s*重点\s*\|", s5, flags=re.M))
    if focus < 3:
        warns.append(f"Harness 重点层 {focus} 个，通常应有 3–5 个")
    if "关键取舍" not in s5:
        warns.append("第 5 节缺少关键取舍")

    s6 = section_body(text, 6)
    for kind in ["成功", "边界", "失败"]:
        if not re.search(rf"\|\s*{kind}", s6):
            errors.append(f"6.2 代表用例缺少「{kind}」类")
    if not re.search(r"权限|状态|去向", s6):
        warns.append("6.2 没有检查权限、状态或结果去向的用例")

    print(f"文件：{args.path}")
    print(f"可读文字：{total} 字（目标 {MIN_CHARS}–{MAX_CHARS}，含表格，不含代码块与图）")
    print(f"Mermaid：{mermaid} 张｜功能卡：{len(cards)} 张｜Harness 重点层：{focus}")
    for e in errors:
        print(f"ERROR  {e}")
    for w in warns:
        print(f"WARN   {w}")
    if not errors and not warns:
        print("OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
