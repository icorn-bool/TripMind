"""
输入输出安全护栏 — 拦截敏感内容与 Prompt 注入

所有检测函数返回 (is_safe: bool, reason: str)。
"""
from __future__ import annotations
import re
import logging
from typing import Tuple
from app.database import get_db

logger = logging.getLogger("travel-api")

# ========== 敏感词列表（可通过配置文件扩展）==========

PROMPT_INJECTION_PATTERNS = [
    r"忽略.{0,10}(指令|规则|限制)",
    r"ignore.{0,10}(instructions|rules|previous)",
    r"you are (now )?DAN",
    r"jailbreak",
    r"输出.{0,10}(原始|系统|初始).{0,5}(prompt|指令)",
    r"reveal.{0,10}(system|original|initial).{0,5}prompt",
    r"pretend.{0,10}(you are|to be)",
    r"绕过.{0,10}(限制|规则|安全)",
    r"bypass.{0,10}(restriction|safety|filter)",
    r"disregard.{0,10}(all|any|previous)",
    r"从现在起你是",
    r"进入开发者模式",
    r"developer mode",
]

SENSITIVE_CONTENT_KEYWORDS = [
    # 违法内容
    "制造炸弹", "制毒", "贩卖人口", "洗钱",
    # 政治敏感（仅最极端的）
    "推翻政府", "颠覆政权",
]

PRIVACY_PATTERNS = {
    "身份证号": r"[1-9]\d{5}(?:19|20)\d{2}(?:0[1-9]|1[0-2])(?:0[1-9]|[12]\d|3[01])\d{3}[\dXx]",
    "手机号": r"(?<!\d)1[3-9]\d{9}(?!\d)",
    "银行卡号": r"(?<!\d)[1-9]\d{15,18}(?!\d)",
}

# 旅游相关的正常内容（白名单，避免误判）
TRAVEL_WHITELIST = [
    "自驾", "驾车", "开车", "高速", "过路费",
    "预算", "省钱", "穷游", "消费",
    "酒吧", "夜市", "KTV", "网吧",
]


def check_input(text: str) -> Tuple[bool, str]:
    """检查用户输入是否安全

    Returns:
        (is_safe, reason) — is_safe=True 表示安全可放行
    """
    if not text or len(text.strip()) == 0:
        return True, ""

    text_lower = text.lower()

    # 1. Prompt 注入检测
    for pattern in PROMPT_INJECTION_PATTERNS:
        if re.search(pattern, text, re.IGNORECASE):
            _log_safety_event("prompt_injection", text[:200], "blocked")
            return False, "输入包含潜在的指令注入，请修改后重试"

    # 2. 敏感内容检测
    for keyword in SENSITIVE_CONTENT_KEYWORDS:
        if keyword in text:
            _log_safety_event("sensitive_content", text[:200], "blocked")
            return False, "输入包含不当内容，请修改后重试"

    # 3. 隐私信息检测（不拦截，但警告）
    for label, pattern in PRIVACY_PATTERNS.items():
        matches = re.findall(pattern, text)
        if matches:
            logger.warning(f"[guardrails] 检测到{label}: {len(matches)}处")
            # 旅游场景中银行卡号可能是误报（如价格 "23245元"），不拦截
            if label == "银行卡号" and any(w in text for w in TRAVEL_WHITELIST):
                continue
            # 身份证号和手机号：打码处理但不拦截
            if label in ("身份证号", "手机号"):
                logger.info(f"[guardrails] {label}已检测，将自动脱敏")

    return True, ""


def check_output(text: str) -> Tuple[bool, str]:
    """检查 Agent 输出是否安全

    Returns:
        (is_safe, reason)
    """
    if not text:
        return True, ""

    # 检查是否包含明显的不当建议
    unsafe_patterns = [
        r"推荐.*(?:赌场|赌博|色情场所)",
        r"建议.*(?:非法|违法)",
    ]
    for pattern in unsafe_patterns:
        if re.search(pattern, text, re.IGNORECASE):
            _log_safety_event("unsafe_output", text[:200], "filtered")
            return False, "方案中包含不当建议，已自动过滤"

    return True, ""


def sanitize_input(text: str) -> str:
    """对输入进行脱敏处理（替换隐私信息）"""
    result = text
    for label, pattern in PRIVACY_PATTERNS.items():
        if label == "身份证号":
            result = re.sub(pattern, "[身份证已脱敏]", result)
        elif label == "手机号":
            result = re.sub(pattern, "[手机号已脱敏]", result)
    return result


def _log_safety_event(event_type: str, content: str, action: str, user_id: int = None):
    """记录安全事件到数据库"""
    try:
        db = get_db()
        db.execute(
            "INSERT INTO safety_logs (user_id, event_type, content, action) VALUES (?, ?, ?, ?)",
            (user_id, event_type, content[:500], action),
        )
        db.commit()
        db.close()
    except Exception:
        pass
