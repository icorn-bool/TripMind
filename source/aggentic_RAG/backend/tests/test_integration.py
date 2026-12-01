"""
集成测试：完整规划流程 + 工具降级路径 + 会话续接

设计思路：
- 使用 FastAPI TestClient 模拟真实 HTTP 请求
- Mock 所有外部 MCP 调用（不依赖真实网络）
- 测试 Agent 的端到端行为，包括降级路径
"""
import json
import pytest
from unittest.mock import AsyncMock, patch, MagicMock


class TestPlanFlow:
    """完整规划流程集成测试"""

    @pytest.mark.asyncio
    async def test_health_endpoint(self, client):
        """健康检查端点应返回 ok"""
        async with await client() as c:
            resp = await c.get("/api/health")
        assert resp.status_code == 200
        data = resp.json()
        assert data["status"] in ("ok", "degraded")
        assert "checks" in data
        assert "version" in data

    @pytest.mark.asyncio
    async def test_health_trace_endpoint(self, client, mock_langfuse):
        """追踪健康检查端点"""
        async with await client() as c:
            resp = await c.get("/api/health/trace")
        assert resp.status_code == 200
        data = resp.json()
        assert "status" in data

    @pytest.mark.asyncio
    async def test_plan_stream_creates_task(self, client, register_user, mock_mcp_patches, mock_llm, mock_rag):
        """POST /plan/stream 应创建任务并返回 task_id"""
        _, token = register_user("planner", "pass123")
        async with await client() as c:
            resp = await c.post(
                "/api/plan/stream",
                json={
                    "query": "去苏州玩2天",
                    "origin": "上海",
                    "destination": "苏州",
                    "start_date": "2026-06-01",
                    "budget": 1000,
                },
                headers={"Authorization": f"Bearer {token}"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert "task_id" in data
        assert "session_id" in data
        assert data["status"] == "started"

    @pytest.mark.asyncio
    async def test_feedback_submit_and_get(self, client, register_user, test_db):
        """反馈提交和查询"""
        uid, token = register_user("fb_user", "pass123")

        async with await client() as c:
            # 先创建一个会话
            resp = await c.post(
                "/api/sessions",
                json={"title": "反馈测试"},
                headers={"Authorization": f"Bearer {token}"},
            )
            sid = resp.json()["id"]

            # 提交正面反馈
            resp = await c.post(
                "/api/feedback",
                json={"session_id": sid, "rating": 1, "comment": "方案很好"},
                headers={"Authorization": f"Bearer {token}"},
            )
            assert resp.status_code == 200
            data = resp.json()
            assert data["rating"] == 1
            assert data["comment"] == "方案很好"

            # 查询反馈
            resp = await c.get(
                f"/api/feedback/{sid}",
                headers={"Authorization": f"Bearer {token}"},
            )
            assert resp.status_code == 200
            assert resp.json()["rating"] == 1

    @pytest.mark.asyncio
    async def test_feedback_upsert(self, client, register_user):
        """同一会话重复提交反馈应更新而非新建"""
        uid, token = register_user("upsert_user", "pass123")

        async with await client() as c:
            resp = await c.post(
                "/api/sessions",
                json={"title": "upsert测试"},
                headers={"Authorization": f"Bearer {token}"},
            )
            sid = resp.json()["id"]

            # 第一次提交
            resp1 = await c.post(
                "/api/feedback",
                json={"session_id": sid, "rating": 1},
                headers={"Authorization": f"Bearer {token}"},
            )
            fb_id_1 = resp1.json()["id"]

            # 第二次提交（应更新）
            resp2 = await c.post(
                "/api/feedback",
                json={"session_id": sid, "rating": -1, "comment": "改主意了"},
                headers={"Authorization": f"Bearer {token}"},
            )
            fb_id_2 = resp2.json()["id"]

            assert fb_id_1 == fb_id_2  # 同一条记录
            assert resp2.json()["rating"] == -1


class TestSessionContinuity:
    """会话续接：修改请求应追加到同一会话"""

    @pytest.mark.asyncio
    async def test_modify_requires_session(self, client, register_user):
        """没有 session_id 时修改应失败"""
        _, token = register_user("modify_user", "pass123")

        async with await client() as c:
            resp = await c.post(
                "/api/plan/modify",
                params={"session_id": 99999},
                json={"message": "把预算改大"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert resp.status_code == 404

    @pytest.mark.asyncio
    async def test_sessions_are_user_scoped(self, client, register_user):
        """会话列表只显示当前用户的会话"""
        _, token_a = register_user("scope_a", "pass_a")
        _, token_b = register_user("scope_b", "pass_b")

        async with await client() as c:
            # user_a 创建 2 个会话
            await c.post(
                "/api/sessions", json={"title": "A1"},
                headers={"Authorization": f"Bearer {token_a}"},
            )
            await c.post(
                "/api/sessions", json={"title": "A2"},
                headers={"Authorization": f"Bearer {token_a}"},
            )
            # user_b 创建 1 个会话
            await c.post(
                "/api/sessions", json={"title": "B1"},
                headers={"Authorization": f"Bearer {token_b}"},
            )

            # user_a 只看到自己的
            resp_a = await c.get("/api/sessions", headers={"Authorization": f"Bearer {token_a}"})
            assert len(resp_a.json()) == 2

            # user_b 只看到自己的
            resp_b = await c.get("/api/sessions", headers={"Authorization": f"Bearer {token_b}"})
            assert len(resp_b.json()) == 1


class TestUserProfile:
    """用户画像 API"""

    @pytest.mark.asyncio
    async def test_get_empty_profile(self, client, register_user):
        """新用户应返回空画像"""
        _, token = register_user("profile_user", "pass123")

        async with await client() as c:
            resp = await c.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        data = resp.json()
        assert data["preferred_transport"] == ""
        assert data["common_departure_city"] == ""

    @pytest.mark.asyncio
    async def test_update_and_get_profile(self, client, register_user):
        """更新画像后应能正确读取"""
        _, token = register_user("update_user", "pass123")

        async with await client() as c:
            resp = await c.put(
                "/api/profile",
                json={
                    "preferred_transport": "高铁",
                    "common_departure_city": "上海",
                    "travel_style_tags": ["亲子游", "美食"],
                },
                headers={"Authorization": f"Bearer {token}"},
            )
            assert resp.status_code == 200

            resp = await c.get("/api/profile", headers={"Authorization": f"Bearer {token}"})
            data = resp.json()
            assert data["preferred_transport"] == "高铁"
            assert data["common_departure_city"] == "上海"
            assert "亲子游" in data["travel_style_tags"]


class TestInputValidation:
    """输入校验测试"""

    @pytest.mark.asyncio
    async def test_query_max_length(self, client, register_user):
        """超长 query 应被拒绝"""
        _, token = register_user("valid_user", "pass123")

        async with await client() as c:
            resp = await c.post(
                "/api/plan/stream",
                json={"query": "x" * 3000},  # max_length=2000
                headers={"Authorization": f"Bearer {token}"},
            )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_destination_max_length(self, client, register_user):
        """超长目的地应被拒绝"""
        _, token = register_user("valid_user2", "pass123")

        async with await client() as c:
            resp = await c.post(
                "/api/plan/stream",
                json={"destination": "x" * 100},  # max_length=50
                headers={"Authorization": f"Bearer {token}"},
            )
        assert resp.status_code == 422

    @pytest.mark.asyncio
    async def test_budget_negative_rejected(self, client, register_user):
        """负数预算应被拒绝"""
        _, token = register_user("valid_user3", "pass123")

        async with await client() as c:
            resp = await c.post(
                "/api/plan/stream",
                json={"budget": -100},  # ge=0
                headers={"Authorization": f"Bearer {token}"},
            )
        assert resp.status_code == 422
