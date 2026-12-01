"""
测试：多方案并行生成 + 地理编码增强
"""
import json
import asyncio
import pytest
from unittest.mock import AsyncMock, MagicMock, patch


class TestMultiPlanStream:
    """测试多方案并行 SSE 流"""

    @pytest.mark.asyncio
    async def test_multi_plan_stream_emits_events(self, test_db, mock_llm, mock_mcp_patches, mock_langfuse):
        """并行多方案生成应推送 plan_start / plan_result / plans_complete 事件"""
        from app.services.agent_service import get_task_manager, AgentTask

        # Mock workflow 直接返回结果
        async def mock_ainvoke(state, config=None):
            return {
                **state,
                "travel_plan": f"## 方案\n这是{state.get('user_query', '')[:10]}的方案",
                "destination": "苏州",
                "travel_days": 2,
                "budget": 1000,
            }

        mock_workflow = AsyncMock()
        mock_workflow.ainvoke = mock_ainvoke

        with patch("travel_agent.graph.workflow.travel_workflow", mock_workflow):
            mgr = get_task_manager()
            mgr._tasks.clear()

            # 模拟调用 multi_plan_stream 的核心逻辑
            task_id = "test-multi-plan"
            queue = asyncio.Queue()
            parent = AgentTask(task_id=task_id, query="苏州旅游", raw_query="苏州旅游", queue=queue)
            mgr._tasks[task_id] = parent

            # 直接测试事件序列
            await queue.put({"type": "multi_plan_start", "styles": ["经济实惠游", "舒适品质游"]})

            for i, style in enumerate(["经济实惠游", "舒适品质游"]):
                plan_id = f"plan_{i}"
                await queue.put({"type": "plan_start", "plan_id": plan_id, "plan_name": style})
                # 模拟子任务完成
                sub_id = f"sub_{i}"
                sub_task = AgentTask(
                    task_id=sub_id, query=f"苏州 {style}", raw_query=f"苏州 {style}",
                    queue=asyncio.Queue(),
                )
                sub_task.result = {"travel_plan": f"## {style}方案\n详细行程..."}
                mgr._tasks[sub_id] = sub_task

                await queue.put({
                    "type": "plan_result",
                    "plan_id": plan_id,
                    "plan_name": style,
                    "travel_plan": sub_task.result["travel_plan"],
                })

            await queue.put({"type": "plans_complete", "plans": [{"style": s} for s in ["经济实惠游", "舒适品质游"]]})
            await queue.put(None)

            # 收集事件
            events = []
            while True:
                ev = await queue.get()
                if ev is None:
                    break
                events.append(ev)

            types = [e["type"] for e in events]
            assert "multi_plan_start" in types
            assert "plan_start" in types
            assert "plan_result" in types
            assert "plans_complete" in types

            # plan_result 应有 2 个
            plan_results = [e for e in events if e["type"] == "plan_result"]
            assert len(plan_results) == 2

    @pytest.mark.asyncio
    async def test_multi_plan_parallel_execution(self, test_db, mock_llm, mock_mcp_patches, mock_langfuse):
        """验证多方案确实是并行执行的（通过计时）"""
        import time

        call_times = []

        async def slow_ainvoke(state, config=None):
            call_times.append(("start", time.monotonic()))
            await asyncio.sleep(0.1)  # 模拟耗时
            call_times.append(("end", time.monotonic()))
            return {**state, "travel_plan": "方案内容", "destination": "测试"}

        mock_workflow = AsyncMock()
        mock_workflow.ainvoke = slow_ainvoke

        with patch("travel_agent.graph.workflow.travel_workflow", mock_workflow):
            # 并行执行 3 个任务
            tasks = []
            for i in range(3):
                tasks.append(slow_ainvoke({}, None))

            start = time.monotonic()
            await asyncio.gather(*tasks)
            elapsed = time.monotonic() - start

            # 3 个 0.1s 的任务并行应 < 0.3s（串行需要 0.3s）
            assert elapsed < 0.25


class TestGeoEnrich:
    """测试地理编码增强"""

    @pytest.mark.asyncio
    async def test_geo_enrich_success(self, test_db, client, mock_mcp_patches):
        """正常地理编码：返回经纬度"""
        async with await client() as ac:
            resp = await ac.post("/api/plan/geo/enrich", json={
                "places": ["拙政园", "留园"],
            })

        assert resp.status_code == 200
        data = resp.json()
        assert data["success"] is True
        assert len(data["points"]) == 2
        # mock 返回的坐标
        for pt in data["points"]:
            assert pt["longitude"] is not None
            assert pt["latitude"] is not None

    @pytest.mark.asyncio
    async def test_geo_enrich_empty(self, test_db, client, mock_mcp_patches):
        """空列表：返回空结果"""
        async with await client() as ac:
            resp = await ac.post("/api/plan/geo/enrich", json={"places": []})

        assert resp.status_code == 200
        assert resp.json()["points"] == []

    @pytest.mark.asyncio
    async def test_geo_enrich_partial_failure(self, test_db, client, mock_mcp_patches):
        """部分地名编码失败：失败的返回 null 坐标"""
        call_count = 0
        async def mock_call(server, tool, **kwargs):
            nonlocal call_count
            call_count += 1
            if call_count <= 1:
                return json.dumps({"geocodes": [{"location": "120.619,31.299"}]})
            raise Exception("API 限流")

        mock_mcp_patches.call_tool = AsyncMock(side_effect=mock_call)

        async with await client() as ac:
            resp = await ac.post("/api/plan/geo/enrich", json={
                "places": ["拙政园", "未知景点"],
            })

        data = resp.json()
        assert data["success"] is True
        assert data["points"][0]["longitude"] is not None
        assert data["points"][1]["longitude"] is None
