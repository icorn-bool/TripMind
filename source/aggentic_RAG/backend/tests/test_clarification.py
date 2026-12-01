"""
测试：澄清流程 — SSE 事件、clarify 端点、会话保持
"""
import json
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


class TestClarificationSSEEvent:
    """测试 agent_service 中澄清 SSE 事件的发送"""

    @pytest.mark.asyncio
    async def test_clarification_emits_sse_event(self, test_db, mock_llm, mock_mcp_patches, mock_langfuse):
        """当 graph 返回 needs_clarification=True 时，SSE 队列应收到 clarification 事件"""
        import asyncio
        from app.services.agent_service import get_task_manager

        # Mock graph 返回澄清状态
        async def mock_ainvoke(state, config=None):
            return {
                **state,
                "needs_clarification": True,
                "clarification_question": "请问您的目的地是哪里？",
                "destination": None,
                "origin": "上海",
            }

        mock_workflow = AsyncMock()
        mock_workflow.ainvoke = mock_ainvoke

        with patch("travel_agent.graph.workflow.travel_workflow", mock_workflow):
            mgr = get_task_manager()
            # 清理旧任务
            mgr._tasks.clear()

            task_id = await mgr.start_plan(
                "我想去旅游",
                user_id=None,
            )

            # 等待异步任务完成
            task = mgr.get_task(task_id)
            await asyncio.sleep(0.5)

            # 从队列中收集事件
            events = []
            while not task.queue.empty():
                ev = await task.queue.get()
                if ev is not None:
                    events.append(ev)

            # 验证有 clarification 事件
            clarification_events = [e for e in events if e.get("type") == "clarification"]
            assert len(clarification_events) == 1
            assert "目的地" in clarification_events[0]["question"]

    @pytest.mark.asyncio
    async def test_clarification_no_complete_event(self, test_db, mock_llm, mock_mcp_patches, mock_langfuse):
        """澄清时不应发送 complete 事件"""
        import asyncio
        from app.services.agent_service import get_task_manager

        async def mock_ainvoke(state, config=None):
            return {
                **state,
                "needs_clarification": True,
                "clarification_question": "请补充信息",
            }

        mock_workflow = AsyncMock()
        mock_workflow.ainvoke = mock_ainvoke

        with patch("travel_agent.graph.workflow.travel_workflow", mock_workflow):
            mgr = get_task_manager()
            mgr._tasks.clear()

            task_id = await mgr.start_plan("测试", user_id=None)
            task = mgr.get_task(task_id)
            await asyncio.sleep(0.5)

            events = []
            while not task.queue.empty():
                ev = await task.queue.get()
                if ev is not None:
                    events.append(ev)

            complete_events = [e for e in events if e.get("type") == "complete"]
            assert len(complete_events) == 0


class TestClarifyEndpoint:
    """测试 POST /api/plan/clarify 端点"""

    @pytest.mark.asyncio
    async def test_clarify_returns_new_task(self, test_db, client, mock_llm, mock_mcp_patches, mock_langfuse):
        """提交澄清回复后应返回新的 task_id"""
        import asyncio
        from app.services.agent_service import get_task_manager

        # 先创建一个"待澄清"的原始任务
        mgr = get_task_manager()
        mgr._tasks.clear()

        original_task_id = "test-clarify-task"
        from app.services.agent_service import AgentTask
        from datetime import datetime
        import queue as _queue

        q = asyncio.Queue()
        original = AgentTask(
            task_id=original_task_id,
            query="我想去旅游",
            raw_query="我想去旅游",
            user_id=None,
            session_id=None,
            history=[],
            queue=q,
        )
        mgr._tasks[original_task_id] = original

        # Mock start_plan 返回新 task_id
        new_task_id = "new-task-after-clarify"
        async def mock_start_plan(*args, **kwargs):
            # 创建新任务
            new_task = AgentTask(
                task_id=new_task_id,
                query=kwargs.get("query", args[0] if args else ""),
                raw_query="补充信息",
                queue=asyncio.Queue(),
            )
            mgr._tasks[new_task_id] = new_task
            return new_task_id

        mgr.start_plan = mock_start_plan

        async with await client() as ac:
            resp = await ac.post("/api/plan/clarify", json={
                "task_id": original_task_id,
                "answer": "我想去成都",
            })

        assert resp.status_code == 200
        data = resp.json()
        assert data["task_id"] == new_task_id

    @pytest.mark.asyncio
    async def test_clarify_expired_task(self, test_db, client, mock_llm, mock_mcp_patches, mock_langfuse):
        """过期任务应返回 404"""
        from app.services.agent_service import get_task_manager
        mgr = get_task_manager()
        mgr._tasks.clear()

        async with await client() as ac:
            resp = await ac.post("/api/plan/clarify", json={
                "task_id": "nonexistent-task-id",
                "answer": "我想去成都",
            })

        assert resp.status_code == 404
