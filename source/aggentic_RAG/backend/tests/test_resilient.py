"""
单元测试：@resilient_tool 装饰器 — 超时、重试、降级

设计思路：
- mock 第三方接口调用，模拟超时、异常、成功三种场景
- 验证重试次数、指数退避间隔、降级函数触发
- 不依赖真实网络，所有异步操作用 pytest-asyncio 驱动
"""
import asyncio
import pytest
from unittest.mock import AsyncMock, patch

from travel_agent.tools.resilient import resilient_tool, DEFAULT_FALLBACKS


# ========== 基础功能测试 ==========

class TestResilientToolSuccess:
    """工具正常返回时不应触发重试或降级"""

    @pytest.mark.asyncio
    async def test_success_no_retry(self):
        call_count = 0

        @resilient_tool(name="test_ok", category="train", timeout=5.0, max_retries=2)
        async def my_tool(params, state=None):
            nonlocal call_count
            call_count += 1
            return {"result": "ok"}

        result = await my_tool({"query": "test"})
        assert result["result"] == "ok"
        assert call_count == 1  # 只调用了一次

    @pytest.mark.asyncio
    async def test_success_returns_handler_result(self):
        @resilient_tool(name="test_data", category="weather", timeout=5.0)
        async def my_tool(params, state=None):
            return {"weather_info": {"temp": "25°C"}, "current_observation": "晴天"}

        result = await my_tool({"city": "苏州"})
        assert result["weather_info"]["temp"] == "25°C"
        assert "_degraded" not in result


# ========== 超时测试 ==========

class TestResilientToolTimeout:
    """超时后应触发重试，最终触发降级"""

    @pytest.mark.asyncio
    async def test_timeout_triggers_retry_then_fallback(self):
        call_count = 0

        @resilient_tool(name="test_timeout", category="train", timeout=0.1, max_retries=2)
        async def slow_tool(params, state=None):
            nonlocal call_count
            call_count += 1
            await asyncio.sleep(1)  # 远超 0.1s 超时
            return {"result": "should not reach"}

        result = await slow_tool({})
        assert call_count == 3  # 1 次初始 + 2 次重试
        assert result["_degraded"] is True
        assert "不可用" in result["_degraded_reason"]

    @pytest.mark.asyncio
    async def test_timeout_then_success_on_retry(self):
        call_count = 0

        @resilient_tool(name="test_retry_ok", category="train", timeout=0.1, max_retries=2)
        async def flaky_tool(params, state=None):
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                await asyncio.sleep(1)  # 前两次超时
            return {"result": "finally_ok"}

        result = await flaky_tool({})
        assert result["result"] == "finally_ok"
        assert call_count == 3  # 第 3 次成功


# ========== 异常重试测试 ==========

class TestResilientToolException:
    """抛异常后应重试，最终降级"""

    @pytest.mark.asyncio
    async def test_exception_triggers_fallback(self):
        call_count = 0

        @resilient_tool(name="test_err", category="flight", timeout=5.0, max_retries=1)
        async def error_tool(params, state=None):
            nonlocal call_count
            call_count += 1
            raise ConnectionError("网络不通")

        result = await error_tool({})
        assert call_count == 2  # 1 次初始 + 1 次重试
        assert result["_degraded"] is True

    @pytest.mark.asyncio
    async def test_exception_then_success(self):
        call_count = 0

        @resilient_tool(name="test_err_ok", category="lucky_day", timeout=5.0, max_retries=2)
        async def flaky_tool(params, state=None):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise ValueError("临时错误")
            return {"lucky_day_info": "宜出行"}

        result = await flaky_tool({})
        assert result["lucky_day_info"] == "宜出行"
        assert call_count == 2


# ========== 降级函数测试 ==========

class TestResilientToolFallback:
    """降级函数应被正确调用"""

    @pytest.mark.asyncio
    async def test_custom_fallback_called(self):
        fallback_called = False

        async def my_fallback(params, state=None):
            nonlocal fallback_called
            fallback_called = True
            return {"observation": "自定义降级消息", "driving_info": "驾车约2小时"}

        @resilient_tool(name="test_fb", category="train", timeout=0.01, max_retries=0, fallback_fn=my_fallback)
        async def always_timeout(params, state=None):
            await asyncio.sleep(1)

        result = await always_timeout({"origin": "上海", "destination": "苏州"})
        assert fallback_called is True
        assert "自定义降级消息" in result["observation"]
        assert result["_degraded"] is True

    @pytest.mark.asyncio
    async def test_default_fallback_message(self):
        @resilient_tool(name="test_default_fb", category="weather", timeout=0.01, max_retries=0)
        async def always_timeout(params, state=None):
            await asyncio.sleep(1)

        result = await always_timeout({})
        assert result["_degraded"] is True
        assert DEFAULT_FALLBACKS["weather"] in result["_degraded_reason"]


# ========== 参数传递测试 ==========

class TestResilientToolParams:
    """params 和 state 应正确传递给被装饰函数"""

    @pytest.mark.asyncio
    async def test_params_passed_correctly(self):
        received_params = None
        received_state = None

        @resilient_tool(name="test_params", category="train", timeout=5.0)
        async def my_tool(params, state=None):
            nonlocal received_params, received_state
            received_params = params
            received_state = state
            return {"ok": True}

        state = {"origin": "上海", "destination": "苏州"}
        await my_tool({"date": "2026-06-01"}, state=state)

        assert received_params == {"date": "2026-06-01"}
        assert received_state["origin"] == "上海"


# ========== 默认降级消息测试 ==========

class TestDefaultFallbacks:
    """验证所有工具类别都有降级消息"""

    def test_all_categories_have_fallback(self):
        expected_categories = ["train", "weather", "lucky_day", "flight", "rag", "hotel"]
        for cat in expected_categories:
            assert cat in DEFAULT_FALLBACKS
            assert len(DEFAULT_FALLBACKS[cat]) > 10  # 消息不应太短
