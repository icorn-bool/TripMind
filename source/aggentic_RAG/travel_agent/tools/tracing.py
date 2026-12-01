"""
LangFuse 全链路追踪模块

追踪层级结构：
  Trace（一次完整的规划流程）
  ├── Generation: planner_node (LLM 提取用户意图)
  ├── Generation: synthesizer_node (LLM 生成最终方案)
  ├── Span: tool:train_query (MCP 12306 调用)
  ├── Span: tool:gaode_weather (MCP 天气查询)
  ├── Span: tool:rag_search (RAG 检索)
  └── ...
"""
from __future__ import annotations
import logging
import time
import threading
from typing import Optional, Any, Dict

logger = logging.getLogger("travel-api")

# ========== 全局状态：当前 trace ==========

_current_trace = threading.local()  # 线程安全的当前 trace 引用


def get_langfuse():
    """获取 LangFuse 客户端单例（延迟初始化）"""
    global _langfuse
    if _langfuse is not None:
        return _langfuse

    import os
    public_key = os.getenv("LANGFUSE_PUBLIC_KEY", "")
    secret_key = os.getenv("LANGFUSE_SECRET_KEY", "")
    host = os.getenv("LANGFUSE_HOST", "https://cloud.langfuse.com")

    if not public_key or not secret_key:
        logger.info("LangFuse 未配置（LANGFUSE_PUBLIC_KEY / LANGFUSE_SECRET_KEY 为空），跳过追踪")
        return None

    try:
        from langfuse import Langfuse
        _langfuse = Langfuse(
            public_key=public_key,
            secret_key=secret_key,
            host=host,
        )
        logger.info(f"LangFuse 初始化成功: {host}")
        return _langfuse
    except Exception as e:
        logger.warning(f"LangFuse 初始化失败: {e}")
        return None


_langfuse = None


# ========== Trace 生命周期管理 ==========

def start_trace(
    name: str,
    session_id: str = None,
    user_id: str = None,
    metadata: dict = None,
):
    """
    创建一条新的 LangFuse Trace，作为本次 Agent 执行的根节点。
    返回 trace 对象，同时设为当前线程的活动 trace。
    """
    lf = get_langfuse()
    if lf is None:
        _current_trace.obj = None
        return None

    try:
        trace = lf.trace(
            name=name,
            session_id=session_id,
            user_id=user_id,
            metadata=metadata or {},
            tags=["travel-agent"],
        )
        _current_trace.obj = trace
        logger.info(f"[LangFuse] trace 创建: {trace.id} (name={name}, session={session_id})")
        return trace
    except Exception as e:
        logger.warning(f"[LangFuse] trace 创建失败: {e}")
        _current_trace.obj = None
        return None


def get_current_trace():
    """获取当前线程的活动 trace"""
    return getattr(_current_trace, "obj", None)


def end_trace():
    """结束当前 trace（清除引用）"""
    _current_trace.obj = None


def flush_langfuse():
    """刷新 LangFuse 缓冲区（在 Agent 执行完成后调用）"""
    lf = get_langfuse()
    if lf is not None:
        try:
            lf.flush()
            logger.info("[LangFuse] 缓冲区已刷新")
        except Exception as e:
            logger.debug(f"[LangFuse] flush 失败: {e}")


# ========== LLM Generation 追踪 ==========

def trace_llm_generation(
    name: str,
    input_data: Any = None,
    model: str = None,
    session_id: str = None,
    user_id: str = None,
):
    """
    在当前 trace 下创建一个 Generation span。
    返回 generation 对象，调用方需在结束时调用 generation.end()。

    用法:
        gen = trace_llm_generation("planner", input_data=messages, model="glm-5.1")
        response = await llm.ainvoke(messages, config={"callbacks": [langfuse_cb]})
        if gen:
            gen.end(output=response.content, usage={"totalTokens": 100})
    """
    trace = get_current_trace()
    lf = get_langfuse()
    if lf is None:
        return None

    try:
        if trace:
            # 挂到当前 trace 下
            generation = trace.generation(
                name=name,
                input=input_data,
                model=model or "unknown",
                metadata={
                    "session_id": session_id,
                    "user_id": user_id,
                },
            )
        else:
            # 无 trace 时直接创建（会作为顶层记录）
            generation = lf.generation(
                name=name,
                input=input_data,
                model=model or "unknown",
                metadata={
                    "session_id": session_id,
                    "user_id": user_id,
                },
            )
        return generation
    except Exception as e:
        logger.debug(f"[LangFuse] generation 创建失败: {e}")
        return None


# ========== 工具调用 Span 追踪 ==========

class ToolSpan:
    """工具调用的上下文管理器，自动记录输入/输出/耗时"""

    def __init__(self, tool_name: str, params: dict, session_id: str = None, user_id: str = None):
        self.tool_name = tool_name
        self.params = _sanitize_params(params)
        self.session_id = session_id
        self.user_id = user_id
        self.start_time = time.time()
        self.output = None
        self.error = None
        self.success = False

    def __setitem__(self, key, value):
        """支持 span["output"] = ... 赋值语法"""
        setattr(self, key, value)

    def __getitem__(self, key):
        """支持 span["output"] 读取语法"""
        return getattr(self, key)

    def __enter__(self):
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        return self.__exit__(exc_type, exc_val, exc_tb)

    def __exit__(self, exc_type, exc_val, exc_tb):
        elapsed = time.time() - self.start_time
        self.success = exc_type is None
        if exc_val:
            self.error = str(exc_val)[:500]

        # 结构化日志
        log_event = {
            "event": "tool_call",
            "tool": self.tool_name,
            "duration_ms": round(elapsed * 1000),
            "success": self.success,
        }
        if self.error:
            log_event["error"] = self.error
        logger.info(str(log_event))

        # 发送到 LangFuse（挂到当前 trace 下）
        lf = get_langfuse()
        if lf is None:
            return False

        try:
            trace = get_current_trace()
            output_str = str(self.output)[:2000] if self.output else None
            input_data = self.params

            if trace:
                span = trace.span(
                    name=f"tool:{self.tool_name}",
                    input=input_data,
                    output=output_str,
                    metadata={
                        "session_id": self.session_id,
                        "user_id": self.user_id,
                        "duration_ms": round(elapsed * 1000),
                        "success": self.success,
                        "error": self.error,
                        "tool_type": "mcp",
                    },
                )
                span.end()
            else:
                lf.generation(
                    name=f"tool:{self.tool_name}",
                    input=input_data,
                    output=output_str,
                    model="mcp-tool",
                    metadata={
                        "duration_ms": round(elapsed * 1000),
                        "success": self.success,
                        "error": self.error,
                    },
                ).end()
        except Exception as e:
            logger.debug(f"[LangFuse] tool span 发送失败: {e}")

        return False  # 不吞掉异常


def trace_tool_call(tool_name: str, params: dict, session_id: str = None, user_id: str = None):
    """创建工具调用追踪的上下文管理器"""
    return ToolSpan(tool_name, params, session_id, user_id)


# ========== LangChain CallbackHandler ==========

def get_langfuse_callbacks(session_id: str = None, user_id: str = None) -> list:
    """
    获取 LangChain CallbackHandler 列表，传入 LLM 的 config={"callbacks": [...]}。
    自动将回调挂到当前 trace 下。
    """
    lf = get_langfuse()
    if lf is None:
        return []

    try:
        from langfuse.langchain import CallbackHandler
        trace = get_current_trace()
        cb = CallbackHandler(
            session_id=session_id,
            user_id=user_id,
            trace_id=trace.id if trace else None,
            metadata={"source": "travel-agent"},
        )
        return [cb]
    except Exception as e:
        logger.debug(f"[LangFuse] CallbackHandler 创建失败: {e}")
        return []


# ========== 工具函数 ==========

def _sanitize_params(params: Dict[str, Any]) -> Dict[str, Any]:
    """脱敏工具参数（截断过长值）"""
    sanitized = {}
    for k, v in params.items():
        if isinstance(v, str) and len(v) > 500:
            sanitized[k] = v[:500] + "..."
        else:
            sanitized[k] = v
    return sanitized
