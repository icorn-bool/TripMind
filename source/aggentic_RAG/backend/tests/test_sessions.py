"""
单元测试：会话管理 + 用户隔离

设计思路：
- 测试会话 CRUD 的完整流程
- 验证用户隔离：user A 不能访问 user B 的会话
- 测试会话消息的存储和检索
"""
import pytest


class TestSessionCRUD:
    """会话 CRUD 操作"""

    @pytest.mark.asyncio
    async def test_create_session(self, client, register_user):
        _, token = register_user("session_user", "pass123")
        async with await client() as c:
            resp = await c.post(
                "/api/sessions",
                json={"title": "苏州规划"},
                headers={"Authorization": f"Bearer {token}"},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["title"] == "苏州规划"
        assert "id" in data

    @pytest.mark.asyncio
    async def test_list_sessions(self, client, register_user):
        _, token = register_user("list_user", "pass123")
        async with await client() as c:
            # 创建两个会话
            await c.post(
                "/api/sessions",
                json={"title": "会话1"},
                headers={"Authorization": f"Bearer {token}"},
            )
            await c.post(
                "/api/sessions",
                json={"title": "会话2"},
                headers={"Authorization": f"Bearer {token}"},
            )
            # 列出
            resp = await c.get("/api/sessions", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        sessions = resp.json()
        assert len(sessions) == 2

    @pytest.mark.asyncio
    async def test_get_session_with_messages(self, client, register_user, test_db):
        uid, token = register_user("msg_user", "pass123")
        async with await client() as c:
            # 创建会话
            resp = await c.post(
                "/api/sessions",
                json={"title": "测试会话"},
                headers={"Authorization": f"Bearer {token}"},
            )
            sid = resp.json()["id"]

            # 手动插入消息
            test_db.execute(
                "INSERT INTO session_messages (session_id, role, content, meta) VALUES (?, 'user', ?, ?)",
                (sid, "去苏州旅游", '{"destination":"苏州"}'),
            )
            test_db.execute(
                "INSERT INTO session_messages (session_id, role, content, meta) VALUES (?, 'assistant', ?, ?)",
                (sid, "# 苏州旅行方案\n## 第1天\n拙政园", '{"destination":"苏州"}'),
            )
            test_db.commit()

            # 获取会话详情
            resp = await c.get(f"/api/sessions/{sid}", headers={"Authorization": f"Bearer {token}"})
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["messages"]) == 2
        assert data["messages"][0]["role"] == "user"
        assert data["messages"][1]["role"] == "assistant"

    @pytest.mark.asyncio
    async def test_delete_session(self, client, register_user):
        _, token = register_user("del_user", "pass123")
        async with await client() as c:
            resp = await c.post(
                "/api/sessions",
                json={"title": "待删除"},
                headers={"Authorization": f"Bearer {token}"},
            )
            sid = resp.json()["id"]

            resp = await c.delete(f"/api/sessions/{sid}", headers={"Authorization": f"Bearer {token}"})
            assert resp.status_code == 200

            # 确认已删除
            resp = await c.get(f"/api/sessions/{sid}", headers={"Authorization": f"Bearer {token}"})
            assert resp.status_code == 404


class TestSessionIsolation:
    """用户隔离：不同用户的会话互不可见"""

    @pytest.mark.asyncio
    async def test_user_cannot_access_other_users_session(self, client, register_user):
        _, token_a = register_user("user_a", "pass_a")
        _, token_b = register_user("user_b", "pass_b")

        async with await client() as c:
            # user_a 创建会话
            resp = await c.post(
                "/api/sessions",
                json={"title": "A的私有会话"},
                headers={"Authorization": f"Bearer {token_a}"},
            )
            sid_a = resp.json()["id"]

            # user_b 尝试访问 user_a 的会话
            resp = await c.get(f"/api/sessions/{sid_a}", headers={"Authorization": f"Bearer {token_b}"})
            assert resp.status_code == 404  # 找不到（不属于 user_b）

    @pytest.mark.asyncio
    async def test_user_cannot_delete_other_users_session(self, client, register_user):
        _, token_a = register_user("owner", "pass_a")
        _, token_b = register_user("attacker", "pass_b")

        async with await client() as c:
            resp = await c.post(
                "/api/sessions",
                json={"title": "私有会话"},
                headers={"Authorization": f"Bearer {token_a}"},
            )
            sid = resp.json()["id"]

            # user_b 尝试删除
            resp = await c.delete(f"/api/sessions/{sid}", headers={"Authorization": f"Bearer {token_b}"})
            assert resp.status_code == 404

            # 确认仍然存在
            resp = await c.get(f"/api/sessions/{sid}", headers={"Authorization": f"Bearer {token_a}"})
            assert resp.status_code == 200

    @pytest.mark.asyncio
    async def test_unauthenticated_cannot_list_sessions(self, client):
        async with await client() as c:
            resp = await c.get("/api/sessions")
        assert resp.status_code == 401
