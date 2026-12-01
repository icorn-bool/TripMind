"""
单元测试：LangGraph 状态机简版

设计思路：
- 测试 LangGraph StateGraph 的状态传递和条件边
- 使用 MemorySaver 作为 checkpoint
- 验证 planner → action → observation 的基本流转
- Mock 外部 LLM 和工具调用
"""
import pytest
from typing import TypedDict, Annotated, List, Dict, Any
from unittest.mock import AsyncMock, MagicMock

# 使用 LangGraph 测试一个简化的两节点图
# 验证状态传递和条件路由的基本机制


class SimpleState(TypedDict):
    """简化的状态定义"""
    input: str
    step1_result: str
    step2_result: str
    should_continue: bool
    final_output: str


class TestLangGraphBasics:
    """LangGraph 基本机制测试"""

    @pytest.mark.asyncio
    async def test_state_graph_compilation(self):
        """StateGraph 应能正确编译"""
        from langgraph.graph import StateGraph, END

        def node_a(state: SimpleState) -> dict:
            return {"step1_result": f"processed: {state['input']}"}

        def node_b(state: SimpleState) -> dict:
            return {"step2_result": f"final: {state['step1_result']}", "final_output": "done"}

        def should_continue(state: SimpleState) -> str:
            return "continue" if state.get("should_continue", True) else "end"

        graph = StateGraph(SimpleState)
        graph.add_node("step1", node_a)
        graph.add_node("step2", node_b)
        graph.set_entry_point("step1")
        graph.add_conditional_edges("step1", should_continue, {"continue": "step2", "end": END})
        graph.add_edge("step2", END)

        compiled = graph.compile()
        assert compiled is not None

    @pytest.mark.asyncio
    async def test_state_graph_execution_flow(self):
        """StateGraph 应按预期顺序执行节点"""
        from langgraph.graph import StateGraph, END

        execution_log = []

        def node_a(state: SimpleState) -> dict:
            execution_log.append("node_a")
            return {"step1_result": f"step1: {state['input']}"}

        def node_b(state: SimpleState) -> dict:
            execution_log.append("node_b")
            return {"final_output": f"step2: {state['step1_result']}"}

        graph = StateGraph(SimpleState)
        graph.add_node("step1", node_a)
        graph.add_node("step2", node_b)
        graph.set_entry_point("step1")
        graph.add_edge("step1", "step2")
        graph.add_edge("step2", END)

        compiled = graph.compile()
        result = await compiled.ainvoke({"input": "test_query", "should_continue": True})

        assert execution_log == ["node_a", "node_b"]
        assert result["step1_result"] == "step1: test_query"
        assert result["final_output"] == "step2: step1: test_query"

    @pytest.mark.asyncio
    async def test_conditional_edge_routing(self):
        """条件边应根据状态正确路由"""
        from langgraph.graph import StateGraph, END

        def planner(state: SimpleState) -> dict:
            return {"step1_result": "planned", "should_continue": state["input"] == "continue"}

        def worker(state: SimpleState) -> dict:
            return {"final_output": "worked"}

        def router(state: SimpleState) -> str:
            return "continue" if state.get("should_continue") else "skip"

        graph = StateGraph(SimpleState)
        graph.add_node("planner", planner)
        graph.add_node("worker", worker)
        graph.set_entry_point("planner")
        graph.add_conditional_edges("planner", router, {"continue": "worker", "skip": END})
        graph.add_edge("worker", END)

        compiled = graph.compile()

        # should_continue=True → 执行 worker
        result = await compiled.ainvoke({"input": "continue", "should_continue": True})
        assert result["final_output"] == "worked"

        # should_continue=False → 跳过 worker
        result = await compiled.ainvoke({"input": "stop", "should_continue": False})
        assert result.get("final_output") is None  # worker 未执行

    @pytest.mark.asyncio
    async def test_state_accumulation(self):
        """测试 Annotated[List, operator.add] 累积字段"""
        from langgraph.graph import StateGraph, END
        import operator

        class AccumState(TypedDict):
            items: Annotated[List[str], operator.add]
            count: int

        def add_item(state: AccumState) -> dict:
            return {"items": [f"item_{state['count']}"], "count": state["count"] + 1}

        graph = StateGraph(AccumState)
        graph.add_node("add", add_item)
        graph.set_entry_point("add")
        graph.add_edge("add", END)

        compiled = graph.compile()
        result = await compiled.ainvoke({"items": [], "count": 0})
        assert result["items"] == ["item_0"]
        assert result["count"] == 1

    @pytest.mark.asyncio
    async def test_state_graph_with_memory_saver(self):
        """MemorySaver 应能保存检查点"""
        from langgraph.graph import StateGraph, END
        from langgraph.checkpoint.memory import MemorySaver

        def step(state: SimpleState) -> dict:
            return {"final_output": f"done: {state['input']}"}

        graph = StateGraph(SimpleState)
        graph.add_node("step", step)
        graph.set_entry_point("step")
        graph.add_edge("step", END)

        memory = MemorySaver()
        compiled = graph.compile(checkpointer=memory)

        result = await compiled.ainvoke(
            {"input": "checkpoint_test"},
            config={"configurable": {"thread_id": "test-thread-1"}},
        )
        assert result["final_output"] == "done: checkpoint_test"

        # 获取 checkpoint 历史
        history = [c async for c in compiled.aget_state_history(
            config={"configurable": {"thread_id": "test-thread-1"}}
        )]
        assert len(history) > 0
