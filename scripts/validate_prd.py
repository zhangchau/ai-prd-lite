#!/usr/bin/env python3
"""Validate a concise AI PRD against the 7-section V0.4.0 template contract.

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
REFERENCE_CHARS = 17000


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


def table_rows(text: str) -> list[list[str]]:
    return [
        [cell.strip() for cell in re.split(r"(?<!\\)\|", row[1:-1])]
        for line in text.splitlines()
        if (row := line.strip()).startswith("|") and row.endswith("|") and len(row) > 1
    ]


def check_features(section: str, cases: str, errors: list[str], warns: list[str]) -> int:
    cards = list(re.finditer(r"(?m)^### (F\d+)(?=\s|[:：]|$)[^\n]*$", section))
    fields = ("完成判定", "关键字段", "处理规则", "状态与用户所见", "权限与确认", "异常与恢复")
    if not cards:
        errors.append("第 4 节没有功能卡（### F1 …）")
        return 0

    registry = re.search(r"(?m)^### 4\.1[ \t]+功能清单[ \t]*$", section[:cards[0].start()])
    if not registry:
        warns.append("未找到 4.1 功能清单，按旧版检查。新版需核对主链、功能卡及用例的对应关系")
        for field in fields:
            if field != "处理规则" and field not in section:
                errors.append(f"第 4 节功能卡缺少「{field}」")
        return len(cards)

    entries = [
        row for row in table_rows(section[registry.end():cards[0].start()])
        if re.fullmatch(r"F\d+", row[0])
    ]
    listed = [row[0] for row in entries]
    described = [card[1] for card in cards]
    if not listed:
        errors.append("功能清单缺少 F 编号")
    if any(len(row) != 5 or not all(row) for row in entries):
        errors.append("功能清单需写明名称、入口或触发、输入和产物、责任角色")
    if len(set(listed)) != len(listed) or len(set(described)) != len(described):
        errors.append("功能清单或功能卡存在重复 F 编号")
    for feature in sorted(set(listed) - set(described)):
        errors.append(f"{feature} 缺少对应功能卡")
    for feature in sorted(set(described) - set(listed)):
        errors.append(f"{feature} 未列入功能清单")

    covered = set()
    for row in table_rows(cases):
        if not re.fullmatch(r"C\d+", row[0]):
            continue
        if len(row) != 6 or not all(row):
            errors.append(f"{row[0]} 缺少用例字段或执行状态")
        else:
            covered.update(re.findall(r"\bF\d+\b", row[1]))
    for line in cases.splitlines():
        if re.search(r"\[\[.+?\]\]|\[[^\]]+\]\([^)]+\)", line) and re.search(r"\bC\d+\b", line):
            covered.update(re.findall(r"\bF\d+\b", line))
    for feature in sorted(set(listed) - covered):
        errors.append(f"{feature} 缺少对应的正文用例或附件用例编号")

    for i, card in enumerate(cards):
        end = cards[i + 1].start() if i + 1 < len(cards) else len(section)
        body = section[card.end():end]
        for field in fields:
            if not re.search(rf"(?m)^\*\*{field}\*\*[ \t]*[:：][ \t]*\S", body):
                errors.append(f"{card[1]} 缺少「{field}」的规则")
    return len(cards)


def parse_tables(text: str) -> list[list[list[str]]]:
    """Split markdown text into distinct tables (header + data rows, skipping separator lines)."""
    tables: list[list[list[str]]] = []
    cur: list[list[str]] = []
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("|") and s.endswith("|") and len(s) > 1:
            if re.fullmatch(r"\|[\s:|-]+\|", s):
                continue
            cur.append([cell.strip() for cell in re.split(r"(?<!\\)\|", s[1:-1])])
        else:
            if cur:
                tables.append(cur)
                cur = []
    if cur:
        tables.append(cur)
    return tables


def check_readability(text: str, warns: list[str]) -> None:
    """Lint for AI-ese buzzwords, unexpanded backend jargon, brick walls, and cramped table cells."""
    body = re.sub(r"```.*?```", "", text, flags=re.S)

    jargon_list = [
        "异构", "幂等", "落盘", "固化不可变", "固化快照", "单卡骨骼屏",
        "出节点校验", "空值熔断", "强隔离", "Schema 校验", "终裁",
        "JSON 字段完整性", "赋能", "抓手", "闭环", "锚点", "颗粒度", "护栏", "卸载",
        "受控", "受限", "零幻觉", "100% 可审计",
    ]
    jargon_hits = [w for w in jargon_list if w in body]
    if re.search(r"不是[^，。！？\n]{1,30}而是|并非[^，。！？\n]{1,30}而是", body):
        jargon_hits.append("不是/并非……而是……")
    if jargon_hits:
        warns.append(f"可读性提醒：正文出现易显 AI 味或底层研发黑话词（{'、'.join(jargon_hits[:8])}），建议改写为自然大白话（AI 核心术语如 Agent/RAG/Skills/Ontology/Bad Case 保留）")

    process_traces = [
        "这一节", "本节先", "本节将", "下面把", "后面各功能卡", "后面功能卡",
        "不再重复", "不搞一刀切", "课程项目", "模拟项目", "陪跑", "转行班",
        "二阶段砍掉", "二阶段已经", "前两阶段", "面试官", "新手太重",
        "输入资料未", "输入未提供", "输入原文", "原稿未", "很多团队做", "不依赖先做重型原型",
    ]
    trace_hits = [w for w in process_traces if w in body]
    if trace_hits:
        warns.append(f"正式交付提醒：正文残留写文档/课程/报幕过程痕迹（{'、'.join(trace_hits[:8])}），请改为直接面向公司评审的正式 PRD 口吻")

    cramped_cells = 0
    for tbl in parse_tables(body):
        for row in tbl[1:]:
            for cell in row:
                if readable_chars(cell) > 120:
                    cramped_cells += 1
    if cramped_cells:
        warns.append(f"可读性提醒：有 {cramped_cells} 个表格单元格超过 120 可读字，建议精简单元格并将长业务 Case 移到表格外单独展示")

    long_paras = 0
    for block in re.split(r"\n\s*\n", body):
        b = block.strip()
        if not b or b.startswith("#") or b.startswith("|"):
            continue
        for line in b.splitlines():
            s = line.strip().lstrip("> ").strip()
            if s and readable_chars(s) > 220:
                long_paras += 1
    if long_paras:
        warns.append(f"可读性提醒：有 {long_paras} 行正文/案例/列表单行超过 220 字，建议拆成短句或分步列表降低阅读门槛")


def check_tech_and_eval(s1: str, s3: str, s5: str, s6: str, errors: list[str], warns: list[str]) -> None:
    # Section 3: AI vs non-AI boundary table (structural check, not bare keyword)
    s3_tables = parse_tables(s3)
    boundary_tbl = next(
        (t for t in s3_tables if len(t) >= 3 and re.search(r"业务环节|环节", t[0][0]) and any(re.search(r"不用\s*AI|为什么", c) for c in t[0])),
        None,
    )
    if not boundary_tbl:
        if not re.search(r"非\s*AI|不用\s*AI|规则|传统系统|现有系统", s3):
            errors.append("第 3 节缺少“哪些地方不用 AI / 交给规则或现有系统更稳更快”的边界说明")
        else:
            warns.append("3.3 建议用「AI vs 非 AI 环节边界表」（至少含规则/现有系统行与 AI 行）")
    else:
        data_text = "\n".join(" ".join(r) for r in boundary_tbl[1:])
        if not re.search(r"规则|代码|传统系统|现有系统|非\s*AI", data_text):
            errors.append("3.3 AI vs 非 AI 边界表缺少「规则/代码/现有系统」等不用 AI 的环节行")

    # Section 5: Model selection table (structural check)
    s5_tables = parse_tables(s5)
    model_tbl = next(
        (t for t in s5_tables if len(t) >= 2 and any(re.search(r"选定模型|模型", c) for c in t[0]) and any(re.search(r"备选|理由|权衡", c) for c in t[0])),
        None,
    )
    if not model_tbl:
        if not re.search(r"模型.{0,12}选型|选定模型", s5):
            errors.append("第 5 节缺少模型选型依据（5.2 模型与关键技术选型）")
        else:
            errors.append("5.2 缺少结构化的模型分层选型表（需含选定模型、选型理由与备选方案列）")
    else:
        missing_dims = [
            label for label, pat in (
                ("时延/速度", r"时延|耗时|延迟|速度|秒"),
                ("成本", r"成本|费用|Token|预算"),
                ("隐私/合规", r"隐私|合规|脱敏|出网|商密|保密"),
                ("备选方案", r"备选|不选|替代|对比"),
            )
            if not re.search(pat, s5)
        ]
        if missing_dims:
            warns.append(f"5.2 模型选型缺少关键权衡维度：{'、'.join(missing_dims)}")

    # Section 1 & 6: North Star metric & Core End-to-End metrics
    if not re.search(r"北极星指标", s1):
        errors.append("第 1 节缺少「产品北极星指标」（需明确 1 个直接挂钩核心业务损失的终局指标）")
    if not re.search(r"北极星指标", s6):
        warns.append("6.1 建议将第 1 节的「产品北极星指标」承接到评测指标体系顶层，形成因果对应")
    if not re.search(r"端到端", s6):
        errors.append("6.1 缺少「核心端到端指标」（需覆盖端到端任务完成率、一次采纳率、含人工复核的端到端总耗时与成本）")
    else:
        e2e_gaps = [
            label for label, pat in (
                ("端到端任务完成率", r"任务完成率|可用交付率|完成率"),
                ("一次采纳/直通率", r"采纳率|直通率"),
                ("含人工复核的端到端耗时", r"人工复核|人工核对|总耗时"),
                ("端到端单均总成本", r"总成本|单均.*成本|人力折算|人力成本"),
            )
            if not re.search(pat, s6)
        ]
        if e2e_gaps:
            warns.append(f"6.1 核心端到端指标建议补齐：{'、'.join(e2e_gaps)}")
    if re.search(r"中位数|P95", s6) and re.search(r"旧.*均值|均值.*降至.*中位数|均值.*缩短", s6):
        warns.append("6.1 请核对端到端耗时统计口径：基线与目标需使用同一统计量（同用均值或同用中位数/P95），不要拿旧均值对比新中位数")

    # Section 6: Eval metrics, sample sizing, design-stage evidence discipline, and Bad Case 4-stage loop
    if not re.search(r"样本量|评测集", s6):
        warns.append("6.1 缺少评测集与样本量推导说明（业务频次 × 风险覆盖 × 标注人力）")
    if not re.search(r"口径|分子|分母|÷|/", s6):
        warns.append("6.1 建议明确核心评测指标的分子/分母计算口径")

    is_design_stage = bool(re.search(r"当前阶段\*\*[:：]\s*(方案设计|方案评审)", s1))
    if is_design_stage:
        unverified_claims = []
        for row in table_rows(s6):
            if re.fullmatch(r"C\d+", row[0]) and len(row) == 6:
                ev = row[5]
                if "尚未执行" not in ev and not re.search(r"trace|日志|链接|\[\[|\]\(|http", ev, re.I):
                    unverified_claims.append(row[0])
        if unverified_claims:
            errors.append(f"当前阶段为「方案设计」，但 6.2 用例 {', '.join(unverified_claims)} 未标「尚未执行」且缺少运行证据引用")

    s6_tables = parse_tables(s6)
    if not re.search(r"Bad\s*Case", s6, re.I):
        errors.append("第 6 节缺少 Bad Case 方案（6.3 埋点、收集、分类与回归）")
    else:
        if not re.search(r"埋点|trace_id|Trace", s6, re.I):
            errors.append("6.3 缺少 Bad Case 埋点或 Trace 字段设计")
        if not re.search(r"收集|点踩|Diff|回流|抽检", s6, re.I):
            warns.append("6.3 缺少 Bad Case 收集渠道（显性点踩 / 隐性 Diff 回流 / 抽检）")

        dict_tbl = next(
            (t for t in s6_tables if len(t) >= 4 and any(re.search(r"错误类别|易错", c) for c in t[0]) and any(re.search(r"根因|模块", c) for c in t[0])),
            None,
        )
        if not dict_tbl:
            errors.append("6.3 缺少结构化的 AI 易错题型分类字典表（至少包含 3 类具体错题及根因/兜底列，不能仅写空话）")

        reg_tbl = next(
            (t for t in s6_tables if len(t) >= 4 and any(re.search(r"改动域|改动类型", c) for c in t[0]) and any(re.search(r"回归", c) for c in t[0])),
            None,
        )
        if not reg_tbl:
            errors.append("6.3 缺少按改动域分级触发的回归机制表（至少覆盖局部 Prompt / 换底模或全局 / 知识或规则 3 类改动）")
        else:
            reg_gaps = [
                label for label, pat in (
                    ("轻量回归集", r"轻量"),
                    ("P0 红线零复发", r"P0|零复发|0\s*复发|阻断"),
                    ("非关键项量化容差", r"容差|波动|百分点"),
                )
                if not re.search(pat, s6, re.I)
            ]
            if reg_gaps:
                warns.append(f"6.3 回归机制建议补齐：{'、'.join(reg_gaps)}")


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
    if total > REFERENCE_CHARS:
        warns.append(f"可读文字 {total} 字，高于复杂项目的 {REFERENCE_CHARS} 字参考值。检查重复及范围，保留影响开发和验收的规则")

    s3 = section_body(text, 3)
    mermaid = len(re.findall(r"(?m)^```mermaid[ \t]*$", s3))
    if not mermaid:
        errors.append("缺少 Mermaid 图，需交代产品结构和主流程")
    elif mermaid == 1:
        warns.append("只有 1 张 Mermaid 图，人工确认是否同时交代结构和主流程")

    form_line = re.search(r"\*\*结论\*\*[:：]\s*(.+)", s3)
    if not form_line:
        form_line = re.search(r"\*\*架构形态结论\*\*[:：]\s*(.+)", s3)
    if not form_line or not any(f in form_line.group(1) for f in FORMS):
        errors.append("3.3 缺少形态结论（主推 Agentic Workflow / 单 Agent）")
    else:
        chosen = form_line.group(1)
        if "Multi-Agent" in chosen and "Agentic Workflow" not in chosen:
            warns.append("3.3 形态结论选了 Multi-Agent：课程/首期项目复杂度高，核对是否应收敛为 Agentic Workflow 或单 Agent")
        elif "AI Workflow" in chosen and "Agentic Workflow" not in chosen:
            warns.append("3.3 形态结论选了纯 AI Workflow：静态流水线较难应对动态线索且面试竞争力弱，核对是否可升级为 Agentic Workflow")
    if not re.search(r"升级条件|演进条件|什么情况再演进|后续演进条件", s3):
        warns.append("3.3 未写升级/演进条件")
    tags = set(re.findall(r"\[(规则|LLM|检索|工具|Agentic|Agent|人工)\]", s3))
    if not tags:
        warns.append("第 3 节未标出实际使用的规则、LLM、检索、工具、Agentic、Agent 或人工节点")

    s4 = section_body(text, 4)
    s6 = section_body(text, 6)
    card_count = check_features(s4, s6, errors, warns)
    if re.search(r"!\[\[|!\[", s4) and "非可运行原型" not in s4:
        warns.append("核对页面配图来源。截图或线框示意应标注“非可运行原型”")

    s5 = section_body(text, 5)
    rows = table_rows(s5)
    focus = 0
    for layer in HARNESS_LAYERS:
        matches = [row for row in rows if re.match(rf"{layer}(?=\s|/|$)", row[0])]
        if len(matches) != 1:
            errors.append(f"Harness {layer} 需有一行定级说明")
            continue
        row = matches[0]
        if len(row) != 5 or row[2] not in {"重点", "适用", "不适用"}:
            errors.append(f"Harness {layer} 未正确定级")
            continue
        if not row[3].strip("—-"):
            errors.append(f"Harness {layer} 缺少做法或不适用原因")
        if row[2] == "重点":
            focus += 1
            if not row[4].strip("—-"):
                errors.append(f"Harness 重点层 {layer} 缺少验证方式")
    if "关键取舍" not in s5:
        warns.append("第 5 节缺少关键取舍")

    for kind in ("成功", "边界", "失败"):
        if not re.search(rf"\|\s*{kind}", s6):
            errors.append(f"6.2 代表用例缺少「{kind}」类")
    if not re.search(r"权限|状态|去向", s6):
        warns.append("6.2 人工确认是否需要覆盖权限、状态或交接")

    s1 = section_body(text, 1)
    check_tech_and_eval(s1, s3, s5, s6, errors, warns)
    check_readability(text, warns)

    print(f"文件：{args.path}")
    print(f"可读文字：{total} 字（含表格，代码块和图另计，篇幅随项目范围调整）")
    print(f"Mermaid：{mermaid} 张｜功能卡：{card_count} 张｜Harness 重点层：{focus}")
    for e in errors:
        print(f"ERROR  {e}")
    for w in warns:
        print(f"WARN   {w}")
    if not errors and not warns:
        print("OK")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
