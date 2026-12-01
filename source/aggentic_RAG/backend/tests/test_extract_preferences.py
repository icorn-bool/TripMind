"""
测试：偏好提取节点 + merge_profile_preferences 合并策略
"""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock
from app.database import get_db


def _insert_user(username="testuser"):
    """插入测试用户，返回 user_id"""
    db = get_db()
    cur = db.execute("INSERT INTO users (username, password_hash) VALUES (?, ?)", (username, "h"))
    db.commit()
    uid = cur.lastrowid
    db.close()
    return uid


# ========== merge_profile_preferences 单元测试 ==========

class TestMergeProfilePreferences:

    def test_merge_new_user(self, test_db):
        from app.services.profile_service import merge_profile_preferences, get_profile
        uid = _insert_user("u1")
        merge_profile_preferences(uid, {
            "preferred_transport": "高铁",
            "preferred_hotel_level": "舒适型",
            "preferred_attraction_types": ["园林"],
            "travel_style_tags": ["文化游"],
            "budget_range": {"min": 500, "max": 2000},
        })
        p = get_profile(uid)
        assert p is not None
        assert p["preferred_transport"] == "高铁"
        assert "园林" in p["preferred_attraction_types"]

    def test_merge_scalars_overwrite(self, test_db):
        from app.services.profile_service import merge_profile_preferences, get_profile
        uid = _insert_user("u2")
        merge_profile_preferences(uid, {"preferred_transport": "自驾"})
        merge_profile_preferences(uid, {"preferred_transport": "高铁"})
        assert get_profile(uid)["preferred_transport"] == "高铁"

    def test_merge_scalars_empty_keeps_old(self, test_db):
        from app.services.profile_service import merge_profile_preferences, get_profile
        uid = _insert_user("u3")
        merge_profile_preferences(uid, {"preferred_transport": "自驾"})
        merge_profile_preferences(uid, {"preferred_transport": ""})
        assert get_profile(uid)["preferred_transport"] == "自驾"

    def test_merge_lists_union(self, test_db):
        from app.services.profile_service import merge_profile_preferences, get_profile
        uid = _insert_user("u4")
        merge_profile_preferences(uid, {"travel_style_tags": ["亲子游"]})
        merge_profile_preferences(uid, {"travel_style_tags": ["美食"]})
        tags = get_profile(uid)["travel_style_tags"]
        assert "亲子游" in tags and "美食" in tags

    def test_merge_lists_max_10(self, test_db):
        from app.services.profile_service import merge_profile_preferences, get_profile
        uid = _insert_user("u5")
        merge_profile_preferences(uid, {"travel_style_tags": [f"tag{i}" for i in range(15)]})
        assert len(get_profile(uid)["travel_style_tags"]) <= 10

    def test_merge_budget_wider_range(self, test_db):
        from app.services.profile_service import merge_profile_preferences, get_profile
        uid = _insert_user("u6")
        merge_profile_preferences(uid, {"budget_range": {"min": 1000, "max": 3000}})
        merge_profile_preferences(uid, {"budget_range": {"min": 500, "max": 5000}})
        br = get_profile(uid)["budget_range"]
        assert br["min"] == 500 and br["max"] == 5000


# ========== extract_preferences_node 单元测试 ==========

class TestExtractPreferencesNode:

    @pytest.mark.asyncio
    async def test_extract_basic(self, test_db, mock_llm):
        from app.services.profile_service import get_profile
        uid = _insert_user("ep1")

        # Mock structured output: with_structured_output 返回一个 mock，
        # 其 ainvoke 返回一个有 model_dump() 的对象
        mock_result = MagicMock()
        mock_result.model_dump.return_value = {
            "preferred_transport": "高铁",
            "preferred_hotel_level": "舒适型",
            "preferred_attraction_types": ["园林"],
            "travel_style_tags": ["文化游"],
            "budget_range": {"min": 800, "max": 2000},
        }
        structured_mock = AsyncMock()
        structured_mock.ainvoke = AsyncMock(return_value=mock_result)
        mock_llm.with_structured_output = MagicMock(return_value=structured_mock)

        from travel_agent.graph.nodes import extract_preferences_node
        result = await extract_preferences_node({"user_id": uid, "travel_plan": "## 第1天\n拙政园"})
        assert result == {}
        p = get_profile(uid)
        assert p is not None and p["preferred_transport"] == "高铁"

    @pytest.mark.asyncio
    async def test_extract_empty_plan(self, test_db, mock_llm):
        uid = _insert_user("ep2")
        from travel_agent.graph.nodes import extract_preferences_node
        assert await extract_preferences_node({"user_id": uid, "travel_plan": ""}) == {}

    @pytest.mark.asyncio
    async def test_extract_no_user(self, mock_llm):
        from travel_agent.graph.nodes import extract_preferences_node
        assert await extract_preferences_node({"user_id": None, "travel_plan": "plan"}) == {}

    @pytest.mark.asyncio
    async def test_extract_llm_failure(self, test_db, mock_llm):
        uid = _insert_user("ep3")
        mock_llm.ainvoke = AsyncMock(side_effect=Exception("timeout"))
        mock_llm.with_structured_output = MagicMock(return_value=mock_llm)
        from travel_agent.graph.nodes import extract_preferences_node
        assert await extract_preferences_node({"user_id": uid, "travel_plan": "苏州游"}) == {}
