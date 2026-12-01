"""
自我反思节点 — 方案生成后自动质检（Self-Refine 范式）

位于 synthesizer 之后、extract_preferences 之前。
使用轻量 LLM 审查方案的合理性，输出 PASS/WARN/FAIL。
"""
from __future__ import annotations
import json
import logging
from typing import Dict, Any
from langchain_core.messages import HumanMessage

logger = logging.getLogger("travel-api")

REFLECT_PROMPT = """你是一个严格的旅行规划审核专家。请审查以下旅行方案的合理性。

用户需求：{user_query}
旅行方案：
{travel_plan}

请从以下维度审查：
1. 时间合理性：景点停留时间是否过短/过长，路途时间是否足够
2. 空间连贯性：相邻景点的地理顺序是否合理，有无不必要的回头路
3. 预算一致性：总花费与用户预算（{budget}元）偏差是否超过 20%
4. 物理可行性：是否安排了闭园日、夜间活动等不合理项目

请严格按以下 JSON 格式输出（不要有其他文字）：
{{
  "grade": "PASS" 或 "WARN" 或 "FAIL",
  "issues": ["问题1", "问题2"],
  "suggestions": ["修正建议1", "修正建议2"]
}}

判断标准：
- PASS：方案合理，无明显问题
- WARN：有小问题但不影响整体可行性
- FAIL：存在严重不可行的安排（如预算严重超支、物理上不可能完成的行程）
"""


async def reflect_node(state: Dict[str, Any]) -> Dict[str, Any]:
    """自我反思节点 — 审查方案合理性

    Returns:
        包含 reflect_result 的 dict（PASS/WARN/FAIL + issues + suggestions）
    """
    from travel_agent.graph.nodes import get_lightweight_llm

    travel_plan = state.get("travel_plan", "")
    user_query = state.get("user_query", "")
    budget = state.get("budget", 0) or 0

    if not travel_plan or len(travel_plan) < 50:
        return {"reflect_result": {"grade": "PASS", "issues": [], "suggestions": []}}

    try:
        prompt = REFLECT_PROMPT.format(
            user_query=user_query[:500],
            travel_plan=travel_plan[:3000],
            budget=budget,
        )

        llm = get_lightweight_llm()
        response = await llm.ainvoke([HumanMessage(content=prompt)])
        content = response.content.strip()

        # 解析 JSON
        if "```json" in content:
            content = content.split("```json")[1].split("```")[0].strip()
        elif "```" in content:
            content = content.split("```")[1].split("```")[0].strip()

        result = json.loads(content)
        grade = result.get("grade", "PASS").upper()

        if grade not in ("PASS", "WARN", "FAIL"):
            grade = "PASS"

        print(f"  [REFLECT] 方案质检结果: {grade}")
        if result.get("issues"):
            for issue in result["issues"]:
                print(f"    [ISSUE] {issue}")

        return {"reflect_result": result}

    except Exception as e:
        logger.warning(f"[reflect] 反思节点异常（不影响主流程）: {e}")
        return {"reflect_result": {"grade": "PASS", "issues": [], "suggestions": []}}
