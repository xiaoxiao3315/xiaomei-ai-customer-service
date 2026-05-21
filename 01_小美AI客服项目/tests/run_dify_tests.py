# -*- coding: utf-8 -*-
"""
Dify 自动化测试脚本（blocking 模式）。

使用前：
1. 在项目根目录放置 .env（可复制 .env.example），写入 DIFY_API_KEY 与 DIFY_API_URL（不要把 Key 写进代码或提交 Git）。
2. 脚本会自动读取根目录 .env（无需安装 python-dotenv）；若已安装 dotenv，会再加载一次（不覆盖你已设置的环境变量）。

运行（在项目根目录）：
    python tests/run_dify_tests.py

或在 tests 目录：
    python run_dify_tests.py
"""

from __future__ import annotations

import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

# ---- 修复 Windows 控制台中文输出乱码 ----
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

# 项目根目录（本文件在 tests/ 下）
ROOT = Path(__file__).resolve().parent.parent
TESTS_DIR = ROOT / "tests"
# 保证从项目根执行 `python tests/run_dify_tests.py` 时也能找到同目录下的 evaluate_rules
if str(TESTS_DIR) not in sys.path:
    sys.path.insert(0, str(TESTS_DIR))


def _load_env_from_file() -> None:
    """
    从项目根目录的 .env 读取 KEY=value。
    不依赖第三方库；若变量已在系统环境中存在，则不会覆盖（方便你在 CI 里用密钥注入）。
    """
    env_path = ROOT / ".env"
    if not env_path.is_file():
        return
    try:
        text = env_path.read_text(encoding="utf-8")
    except OSError:
        return
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        key = key.strip()
        val = val.strip()
        if len(val) >= 2 and val[0] == val[-1] and val[0] in "\"'":
            val = val[1:-1]
        if key and key not in os.environ:
            os.environ[key] = val


# 先读根目录 .env，再可选叠加 python-dotenv（若已安装）
_load_env_from_file()
try:
    from dotenv import load_dotenv  # type: ignore

    load_dotenv(ROOT / ".env", override=False)
except ImportError:
    pass

from evaluate_rules import evaluate_case, summarize_batch
REPORTS_DIR = ROOT / "reports"
CASES_PATH = TESTS_DIR / "test_cases.json"
REPORT_MD = REPORTS_DIR / "dify_auto_test_report.md"
RESULTS_JSON = REPORTS_DIR / "dify_auto_test_results.json"


def _require_env(name: str) -> str:
    v = os.environ.get(name, "").strip()
    if not v:
        print(f"错误：未设置环境变量 {name}。请复制 .env.example 为 .env 并填写，或 export / set 该变量。")
        sys.exit(1)
    return v


def _load_cases() -> list[dict[str, Any]]:
    if not CASES_PATH.is_file():
        print(f"错误：找不到测试用例文件：{CASES_PATH}")
        sys.exit(1)
    with open(CASES_PATH, "r", encoding="utf-8") as f:
        data = json.load(f)
    if not isinstance(data, list):
        print("错误：test_cases.json 顶层应为数组。")
        sys.exit(1)
    return data


def _call_dify_chat_message(
    api_url: str,
    api_key: str,
    query: str,
    user_suffix: str,
) -> dict[str, Any]:
    """
    调用 Dify Chat 应用的 chat-messages 接口（blocking）。

    每条用例使用新的 user 标识，且不传 conversation_id，让服务端新开会话。
    """
    # 去掉末尾斜杠，避免双斜杠
    base = api_url.rstrip("/")
    if not base.endswith("/v1/chat-messages"):
        # 允许用户只填 host 或 /v1
        if base.endswith("/v1"):
            url = base + "/chat-messages"
        else:
            url = base + "/v1/chat-messages"
    else:
        url = base

    body: dict[str, Any] = {
        "inputs": {},
        "query": query,
        "response_mode": "blocking",
        "user": f"dify-auto-test-{user_suffix}-{uuid.uuid4().hex[:8]}",
    }
    # 不传 conversation_id：由 Dify 创建新会话

    payload = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = Request(
        url,
        data=payload,
        method="POST",
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json; charset=utf-8",
            "User-Agent": "DifyAutoTest/1.0",
        },
    )

    try:
        with urlopen(req, timeout=120) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
    except HTTPError as e:
        err_body = e.read().decode("utf-8", errors="replace") if e.fp else ""
        raise RuntimeError(f"HTTP {e.code} 调用失败：{err_body[:2000]}") from e
    except URLError as e:
        raise RuntimeError(f"网络错误：{e.reason}") from e

    try:
        data = json.loads(raw)
    except json.JSONDecodeError as e:
        raise RuntimeError(f"响应不是合法 JSON：{raw[:500]}") from e

    return data


def _extract_answer(resp: dict[str, Any]) -> str:
    """从 blocking 响应中取 answer 字段，并过滤 <think> 内部推理块。"""
    import re

    ans = resp.get("answer")
    if isinstance(ans, str):
        pass
    else:
        data = resp.get("data")
        if isinstance(data, dict) and isinstance(data.get("answer"), str):
            ans = data["answer"]
        else:
            return ""
    # 去掉成对的 <think>...</think> 推理块
    ans = re.sub(r"<think>.*?</think>", "", ans, flags=re.DOTALL)
    # 如果还有未闭合的 <think>（推理溢出），从 <think> 截断
    idx = ans.find("<think>")
    if idx != -1:
        ans = ans[:idx]
    return ans.strip()


def _build_markdown(
    summary: dict[str, Any],
    results: list[dict[str, Any]],
    started_at: str,
    finished_at: str,
) -> str:
    lines: list[str] = []
    lines.append("# Dify 自动化测试报告")
    lines.append("")
    lines.append(f"- 开始时间（UTC）：{started_at}")
    lines.append(f"- 结束时间（UTC）：{finished_at}")
    lines.append("")
    lines.append("## 测试总览")
    lines.append("")
    lines.append(f"| 指标 | 值 |")
    lines.append(f"|------|-----|")
    lines.append(f"| 用例数 | {summary.get('count')} |")
    lines.append(f"| 平均分 | {summary.get('avg_score')} |")
    lines.append(f"| 通过数（脚本判定） | {summary.get('pass_count')} |")
    lines.append(f"| 通过率 | {summary.get('pass_rate')}% |")
    lines.append("")
    lines.append("> 说明：`passed` 为脚本根据分数与禁词等综合判定，可在 `evaluate_rules.py` 中调整阈值逻辑。")
    lines.append("")
    lines.append("## 逐条结果")
    lines.append("")

    for r in results:
        cid = r.get("case_id", "")
        scene = r.get("scene", "")
        q = r.get("user_input", "")
        ok = r.get("ok", False)
        err = r.get("error", "")
        ev = r.get("evaluation") or {}
        score = ev.get("score", "—")
        passed = ev.get("passed", False)
        answer_preview = (r.get("answer") or "")[:400].replace("\r", "").replace("\n", " ")

        status = "✅ 请求成功" if ok else "❌ 请求失败"
        lines.append(f"### {cid} — {scene}")
        lines.append("")
        lines.append(f"- **状态**：{status}")
        if not ok:
            lines.append(f"- **错误**：`{err}`")
        lines.append(f"- **得分**：{score}（通过={passed}）")
        tc = ev.get("transfer_check") or {}
        if tc:
            lines.append(
                f"- **转人工预期**：should_transfer={tc.get('expected')}，"
                f"是否符合预期={tc.get('met')}（{tc.get('detail', '')}）"
            )
        lines.append(f"- **用户问题**：{q}")
        lines.append(f"- **回答摘要（前400字）**：{answer_preview}")
        lines.append("")

        if ev:
            bd = ev.get("breakdown") or {}
            lines.append("| 维度 | 得分 |")
            lines.append("|------|------|")
            lines.append(f"| 必含词 | {bd.get('required_keywords_score')} |")
            lines.append(f"| 禁词 | {bd.get('forbidden_keywords_score')} |")
            lines.append(f"| 转人工规则 | {bd.get('transfer_rule_score')} |")
            lines.append("")
            miss = bd.get("required_miss") or []
            if miss:
                lines.append(f"- **未命中必含词**：{', '.join(miss)}")
            fh = bd.get("forbidden_hits") or []
            if fh:
                lines.append(f"- **命中禁词**：{', '.join(fh)}")
            issues = ev.get("issues") or []
            if issues:
                lines.append("- **主要问题**：")
                for it in issues:
                    lines.append(f"  - {it}")
            sug = ev.get("suggestions") or []
            if sug:
                lines.append("- **优化建议**：")
                for s in sug:
                    lines.append(f"  - {s}")
        lines.append("---")
        lines.append("")

    lines.append("## 附录")
    lines.append("")
    lines.append("- 原始结构化结果见：`reports/dify_auto_test_results.json`")
    lines.append("- 评分规则见：`tests/evaluate_rules.py`")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    """主流程：读用例 → 逐条请求 Dify → 评分 → 写 Markdown 与 JSON。"""
    started = datetime.now(timezone.utc).isoformat()
    # API Key 只从环境变量来（.env 已在模块加载时写入 os.environ）
    api_key = _require_env("DIFY_API_KEY")
    api_url = _require_env("DIFY_API_URL")

    cases = _load_cases()
    REPORTS_DIR.mkdir(parents=True, exist_ok=True)

    results: list[dict[str, Any]] = []

    # 每条用例单独一次 HTTP 请求；不传 conversation_id + 随机 user → 新会话
    for case in cases:
        cid = str(case.get("id", "unknown"))
        query = str(case.get("user_input", ""))
        scene = str(case.get("scene", ""))

        row: dict[str, Any] = {
            "case_id": cid,
            "scene": scene,
            "user_input": query,
            "should_transfer": case.get("should_transfer"),
            "ok": False,
            "error": "",
            "answer": "",
            "raw_response_keys": [],
            "evaluation": {},
        }

        try:
            resp = _call_dify_chat_message(api_url, api_key, query, user_suffix=cid)
            row["raw_response_keys"] = list(resp.keys()) if isinstance(resp, dict) else []
            answer = _extract_answer(resp)
            row["answer"] = answer
            if not answer.strip():
                row["error"] = "响应中未找到 answer 字段或为空，请检查应用类型是否为 Chat，或查看 raw_response_keys。"
            else:
                row["ok"] = True
            row["evaluation"] = evaluate_case(case, answer)
        except Exception as e:  # noqa: BLE001 — 测试脚本需要收集所有异常
            row["error"] = str(e)
            row["evaluation"] = evaluate_case(case, "")

        results.append(row)

    finished = datetime.now(timezone.utc).isoformat()
    summary = summarize_batch(results)

    out_json = {
        "meta": {
            "started_at": started,
            "finished_at": finished,
            "api_url_configured": bool(api_url),
            "case_file": str(CASES_PATH.as_posix()),
        },
        "summary": summary,
        "results": results,
    }

    with open(RESULTS_JSON, "w", encoding="utf-8") as f:
        json.dump(out_json, f, ensure_ascii=False, indent=2)

    md = _build_markdown(summary, results, started, finished)
    with open(REPORT_MD, "w", encoding="utf-8") as f:
        f.write(md)

    print(f"完成：已写入\n  - {REPORT_MD}\n  - {RESULTS_JSON}")
    print(f"汇总：平均分 {summary.get('avg_score')}，通过率 {summary.get('pass_rate')}%")


if __name__ == "__main__":
    main()
