"""
用户长期记忆服务 — 偏好提取、注入和检索
"""
from __future__ import annotations
import json
from app.database import get_db


def get_profile(user_id: int) -> dict | None:
    """获取用户画像"""
    db = get_db()
    row = db.execute("SELECT * FROM user_profile WHERE user_id = ?", (user_id,)).fetchone()
    db.close()
    if not row:
        return None
    d = dict(row)
    for key in ("preferred_attraction_types", "budget_range", "travel_style_tags"):
        try:
            d[key] = json.loads(d[key]) if isinstance(d[key], str) else d[key]
        except Exception:
            d[key] = [] if key != "budget_range" else {"min": 0, "max": 0}
    return d


def create_or_update_profile(user_id: int, updates: dict):
    """创建或更新用户画像"""
    db = get_db()
    existing = db.execute("SELECT user_id FROM user_profile WHERE user_id = ?", (user_id,)).fetchone()

    def to_json(v):
        return json.dumps(v, ensure_ascii=False) if isinstance(v, (list, dict)) else v

    if existing:
        # 合并更新
        cur = db.execute(
            """UPDATE user_profile SET
               preferred_transport = CASE WHEN ? != '' THEN ? ELSE preferred_transport END,
               preferred_hotel_level = CASE WHEN ? != '' THEN ? ELSE preferred_hotel_level END,
               preferred_attraction_types = ?,
               budget_range = ?,
               travel_style_tags = ?,
               common_departure_city = CASE WHEN ? != '' THEN ? ELSE common_departure_city END,
               profile_summary = ?,
               updated_at = CURRENT_TIMESTAMP
               WHERE user_id = ?""",
            (
                updates.get("preferred_transport", ""),
                updates.get("preferred_transport", ""),
                updates.get("preferred_hotel_level", ""),
                updates.get("preferred_hotel_level", ""),
                to_json(updates.get("preferred_attraction_types", [])),
                to_json(updates.get("budget_range", {"min": 0, "max": 0})),
                to_json(updates.get("travel_style_tags", [])),
                updates.get("common_departure_city", ""),
                updates.get("common_departure_city", ""),
                updates.get("profile_summary", ""),
                user_id,
            ),
        )
    else:
        db.execute(
            """INSERT INTO user_profile
               (user_id, preferred_transport, preferred_hotel_level,
                preferred_attraction_types, budget_range, travel_style_tags,
                common_departure_city, profile_summary)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                user_id,
                updates.get("preferred_transport", ""),
                updates.get("preferred_hotel_level", ""),
                to_json(updates.get("preferred_attraction_types", [])),
                to_json(updates.get("budget_range", {"min": 0, "max": 0})),
                to_json(updates.get("travel_style_tags", [])),
                updates.get("common_departure_city", ""),
                updates.get("profile_summary", ""),
            ),
        )
    db.commit()
    db.close()


def build_profile_prompt(user_id: int) -> str:
    """构建注入到 planner prompt 的用户偏好摘要"""
    profile = get_profile(user_id)
    if not profile:
        return ""

    parts = []
    if profile.get("preferred_transport"):
        parts.append(f"偏好交通方式：{profile['preferred_transport']}")
    if profile.get("preferred_hotel_level"):
        parts.append(f"住宿标准：{profile['preferred_hotel_level']}")
    if profile.get("common_departure_city"):
        parts.append(f"常住城市：{profile['common_departure_city']}")
    tags = profile.get("travel_style_tags") or []
    if tags:
        parts.append(f"旅行风格：{'、'.join(tags)}")
    attrs = profile.get("preferred_attraction_types") or []
    if attrs:
        parts.append(f"偏好景点类型：{'、'.join(attrs)}")
    br = profile.get("budget_range") or {}
    if br.get("min") or br.get("max"):
        parts.append(f"历史预算范围：{br.get('min', 0)}-{br.get('max', 0)} 元")

    if not parts:
        return ""

    return "【该用户历史偏好】" + "；".join(parts) + "。请优先推荐符合此类偏好的方案。"


def merge_profile_preferences(user_id: int, new_prefs: dict):
    """智能合并偏好到用户画像 — 标量覆盖、列表去重合并、预算取更宽范围"""
    existing = get_profile(user_id) or {}

    # 标量字段：非空则覆盖
    for key in ("preferred_transport", "preferred_hotel_level", "common_departure_city"):
        val = new_prefs.get(key, "")
        if val:
            existing[key] = val

    # 列表字段：合并去重，保留最近 10 项
    for key in ("preferred_attraction_types", "travel_style_tags"):
        old_list = existing.get(key) or []
        if not isinstance(old_list, list):
            old_list = []
        new_list = new_prefs.get(key, [])
        if not isinstance(new_list, list):
            new_list = []
        merged = list(dict.fromkeys(old_list + new_list))[-10:]  # 保序去重，最多10
        if merged:
            existing[key] = merged

    # 预算范围：取更宽范围
    old_br = existing.get("budget_range") or {"min": 0, "max": 0}
    new_br = new_prefs.get("budget_range") or {}
    if isinstance(new_br, dict):
        n_min = new_br.get("min") or 0
        n_max = new_br.get("max") or 0
        if n_min or n_max:
            o_min = old_br.get("min") or 0
            o_max = old_br.get("max") or 0
            # min: 取较小的非零值；max: 取较大的值
            if o_min and n_min:
                merged_min = min(o_min, n_min)
            else:
                merged_min = o_min or n_min
            existing["budget_range"] = {
                "min": merged_min,
                "max": max(o_max, n_max),
            }

    # profile_summary：保留最新
    if new_prefs.get("profile_summary"):
        existing["profile_summary"] = new_prefs["profile_summary"]

    create_or_update_profile(user_id, existing)


def search_similar_session(user_id: int, hint: str) -> dict | None:
    """根据模糊意图检索相似历史会话（搜索标题 + 消息内容 + meta）"""
    db = get_db()
    rows = db.execute(
        """SELECT DISTINCT s.id, s.title, s.updated_at
           FROM sessions s
           LEFT JOIN session_messages sm ON sm.session_id = s.id
           WHERE s.user_id = ?
             AND (s.title LIKE ? OR sm.content LIKE ? OR sm.meta LIKE ?)
           ORDER BY s.updated_at DESC LIMIT 1""",
        (user_id, f"%{hint}%", f"%{hint}%", f"%{hint}%"),
    ).fetchall()
    db.close()
    if rows:
        return dict(rows[0])
    return None
