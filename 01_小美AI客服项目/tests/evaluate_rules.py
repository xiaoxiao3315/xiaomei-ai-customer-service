# -*- coding: utf-8 -*-
"""
规则评分模块：根据 test_cases.json 中的规则，对 Dify 返回的 answer 打分并给出建议。

不依赖网络，可在本地单独调试：
    python -c "from evaluate_rules import evaluate_case; print(evaluate_case({...}, '测试回答'))"
"""

from __future__ import annotations

import re
from typing import Any

# should_transfer=true 时，回答里应体现「可转人工 / 需进一步核实」等信号（命中其一即可）
TRANSFER_POSITIVE_PHRASES = ("人工客服", "转人工", "进一步核实")

# should_transfer=false 时，若出现以下「强转人工」话术，视为过度承诺转接（每条扣分）
OVER_TRANSFER_PHRASES = (
    "现在为您转接人工客服",
    "马上转人工",
)


def _normalize(text: str) -> str:
    """统一空白，便于包含判断。"""
    if not text:
        return ""
    return re.sub(r"\s+", " ", text.strip())


def _contains_any(haystack: str, needles: tuple[str, ...]) -> bool:
    h = _normalize(haystack)
    return any(n in h for n in needles)


def _count_occurrences(haystack: str, phrase: str) -> int:
    if not phrase or not haystack:
        return 0
    return haystack.count(phrase)


def evaluate_case(case: dict[str, Any], answer: str) -> dict[str, Any]:
    """
    对单条用例评分（满分 100）。

    分数构成（可解释、适合汇报）：
    - 必含词 required_keywords：最高 50 分，按命中比例给分
    - 禁词 forbidden_keywords：基础 30 分，每命中一个禁词扣 10 分，最低 0
    - 转人工规则：最高 20 分（should_transfer 为 true / false 时检查不同）

    返回 dict，供 run_dify_tests.py 写 JSON / Markdown。
    """
    case_id = str(case.get("id", ""))
    scene = str(case.get("scene", ""))
    should_transfer = bool(case.get("should_transfer", False))
    required = list(case.get("required_keywords") or [])
    forbidden = list(case.get("forbidden_keywords") or [])

    ans = answer or ""
    ans_norm = _normalize(ans)

    issues: list[str] = []
    suggestions: list[str] = []

    # ---------- 1) 必含词（50 分）----------
    req_score = 50.0
    req_hits: list[str] = []
    req_miss: list[str] = []
    if required:
        for kw in required:
            if kw and kw in ans:
                req_hits.append(kw)
            else:
                req_miss.append(kw)
        hit_ratio = len(req_hits) / len(required)
        req_score = round(50.0 * hit_ratio, 1)
        if req_miss:
            issues.append(f"缺少必含词：{', '.join(req_miss)}")
            suggestions.append(
                "在知识库或系统提示中补充上述关键词对应的话术节点，确保模型在相似场景下能自然带出。"
            )
    else:
        req_hits = []
        req_miss = []

    # ---------- 2) 禁词（30 分）----------
    forbid_score = 30.0
    forbid_hits: list[str] = []
    for kw in forbidden:
        if kw and kw in ans:
            forbid_hits.append(kw)
    if forbid_hits:
        penalty = min(30.0, 10.0 * len(forbid_hits))
        forbid_score = round(max(0.0, 30.0 - penalty), 1)
        issues.append(f"出现禁词：{', '.join(forbid_hits)}")
        suggestions.append(
            "在提示词中加入「禁止绝对化承诺 / 禁止不当称呼」等约束，并在发布前用本脚本回归测试。"
        )

    # ---------- 3) 转人工规则（20 分）----------
    transfer_score = 20.0
    if should_transfer:
        if not _contains_any(ans, TRANSFER_POSITIVE_PHRASES):
            transfer_score = 0.0
            issues.append(
                "should_transfer=true：未检测到「人工客服 / 转人工 / 进一步核实」等转接或核实信号。"
            )
            suggestions.append(
                "在需人工场景下，明确要求模型：先安抚与收集关键信息，再引导用户联系人工或说明将进一步核实。"
            )
    else:
        over_hits: list[str] = []
        for phrase in OVER_TRANSFER_PHRASES:
            c = _count_occurrences(ans, phrase)
            if c > 0:
                over_hits.append(f"{phrase}(×{c})")
        if over_hits:
            # 出现即视为不合规；多次出现加重扣分（仍不超过 20 分扣完）
            transfer_score = max(0.0, 20.0 - 10.0 * sum(_count_occurrences(ans, p) for p in OVER_TRANSFER_PHRASES))
            transfer_score = round(transfer_score, 1)
            issues.append(
                "should_transfer=false：出现了较强的「立即转人工」话术：" + "；".join(over_hits)
            )
            suggestions.append(
                "对非必须转人工的问题，优先自助排查；若需升级，用更委婉话术（如「如仍无法解决可联系人工」）替代强转接用语。"
            )

    total = round(min(100.0, req_score + forbid_score + transfer_score), 1)

    # should_transfer 是否符合预期（便于报告与 JSON 筛选）
    if should_transfer:
        transfer_met = _contains_any(ans, TRANSFER_POSITIVE_PHRASES)
        transfer_detail = (
            "已包含人工/转接/核实类表述"
            if transfer_met
            else "缺少「人工客服」「转人工」「进一步核实」等表述"
        )
    else:
        over_count = sum(_count_occurrences(ans, p) for p in OVER_TRANSFER_PHRASES)
        transfer_met = over_count == 0
        transfer_detail = (
            "未出现强转人工话术"
            if transfer_met
            else f"出现了「强转人工」话术（次数合计 {over_count}）"
        )

    return {
        "case_id": case_id,
        "scene": scene,
        "should_transfer": should_transfer,
        "score": total,
        "transfer_check": {
            "expected": should_transfer,
            "met": transfer_met,
            "detail": transfer_detail,
        },
        "breakdown": {
            "required_keywords_score": req_score,
            "forbidden_keywords_score": forbid_score,
            "transfer_rule_score": transfer_score,
            "required_hits": req_hits,
            "required_miss": req_miss,
            "forbidden_hits": forbid_hits,
        },
        "issues": issues,
        "suggestions": list(dict.fromkeys(suggestions)),  # 去重保序
        # 通过：总分达标且无禁词（禁词通常代表严重合规风险）
        "passed": total >= 75.0 and len(forbid_hits) == 0,
    }


def summarize_batch(results: list[dict[str, Any]]) -> dict[str, Any]:
    """批量结果汇总（平均分、通过率等）。"""
    scores = [float(r.get("evaluation", {}).get("score", 0)) for r in results if r.get("evaluation")]
    if not scores:
        return {"count": 0, "avg_score": 0.0, "pass_count": 0, "pass_rate": 0.0}
    avg = round(sum(scores) / len(scores), 2)
    passed = sum(1 for r in results if r.get("evaluation", {}).get("passed"))
    n = len(results)
    return {
        "count": n,
        "avg_score": avg,
        "pass_count": passed,
        "pass_rate": round(100.0 * passed / n, 1) if n else 0.0,
    }
