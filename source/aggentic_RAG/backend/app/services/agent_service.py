"""
异步 Agent 任务管理器
负责在后台运行旅行规划 Agent，通过 asyncio.Queue 向 SSE 推送实时进度。
"""
from __future__ import annotations
import asyncio
import uuid
import traceback
from datetime import datetime
from typing import Dict, Optional, Any
from dataclasses import dataclass, field


@dataclass
class AgentTask:
    """单个 Agent 执行任务"""
    task_id: str
    query: str
    raw_query: str = ""
    prefill: dict | None = None
    user_id: int | None = None
    session_id: int | None = None
    history: list | None = None
    task: asyncio.Task | None = None
    queue: asyncio.Queue = field(default_factory=asyncio.Queue)
    result: Optional[Dict[str, Any]] = None
    error: Optional[str] = None
    created_at: str = field(default_factory=lambda: datetime.now().isoformat())


class AgentTaskManager:
    """管理多个 Agent 后台任务，每个任务有独立的 SSE 进度队列"""

    def __init__(self):
        self._tasks: Dict[str, AgentTask] = {}

    async def start_plan(
        self,
        query: str,
        prefill: dict | None = None,
        user_id: int | None = None,
        session_id: int | None = None,
        history: list | None = None,
        raw_query: str | None = None,
        skip_profile: bool = False,
        skip_rag: bool = False,
    ) -> str:
        """启动后台 Agent，立即返回 task_id"""
        from app.services.session_history import resolve_history

        task_id = str(uuid.uuid4())
        queue: asyncio.Queue = asyncio.Queue()

        history = resolve_history(session_id, user_id, history)
        display_query = raw_query or query

        # 注入用户画像到 Agent 查询（不写入会话展示文案）
        enhanced_query = query
        if user_id and not skip_profile:
            try:
                from app.services.profile_service import build_profile_prompt
                profile_prompt = build_profile_prompt(user_id)
                if profile_prompt:
                    enhanced_query = query + "\n\n" + profile_prompt
                    await queue.put({
                        "type": "progress",
                        "step": "profile",
                        "status": "已加载您的历史偏好",
                        "timestamp": datetime.now().isoformat(),
                    })
            except Exception:
                pass

        if history:
            await queue.put({
                "type": "progress",
                "step": "history",
                "status": f"已加载 {len(history)} 条历史对话",
                "timestamp": datetime.now().isoformat(),
            })

        # 模糊意图匹配：检测"和上次去XX一样"等引用历史的表述
        if user_id and query:
            try:
                import re as _re
                intent_patterns = [
                    r'和上次(去|到)(\S+?)(一样|相同|类似|差不多)',
                    r'和之前(去|到)(\S+?)(一样|相同|类似|差不多)',
                    r'像上次(去|到)?(\S+?)(一样|那样)',
                    r'参考上次(去|到)?(\S+)',
                ]
                for pattern in intent_patterns:
                    m = _re.search(pattern, query)
                    if m:
                        city_hint = m.group(2)
                        from app.services.profile_service import search_similar_session
                        matched = search_similar_session(user_id, city_hint)
                        if matched:
                            from app.database import get_db
                            import json as _json
                            db = get_db()
                            msg_row = db.execute(
                                """SELECT meta FROM session_messages
                                   WHERE session_id = ? AND role = 'user'
                                   ORDER BY created_at DESC LIMIT 1""",
                                (matched["id"],)
                            ).fetchone()
                            db.close()
                            if msg_row and msg_row["meta"]:
                                prev_meta = _json.loads(msg_row["meta"])
                                if not prefill:
                                    prefill = {}
                                for k in ("destination", "origin", "travel_days", "budget"):
                                    if not prefill.get(k) and prev_meta.get(k):
                                        prefill[k] = prev_meta[k]
                                await queue.put({
                                    "type": "progress",
                                    "step": "memory",
                                    "status": f"已匹配到上次「{city_hint}」行程，自动填充偏好",
                                    "timestamp": datetime.now().isoformat(),
                                })
                        break
            except Exception:
                pass

        atask = AgentTask(
            task_id=task_id,
            query=enhanced_query,
            raw_query=display_query,
            prefill=prefill,
            user_id=user_id,
            session_id=session_id,
            history=history,
            queue=queue,
        )
        self._tasks[task_id] = atask

        async def _run():
            # 设置会话上下文（供费用追踪回调使用）
            from app.services.cost_tracker import set_session_context
            set_session_context(session_id=session_id, user_id=user_id)

            # 创建 LangFuse trace（追踪本次完整规划流程）
            from travel_agent.tools.tracing import start_trace, end_trace, flush_langfuse
            lf_trace = start_trace(
                name=f"plan:{display_query[:50]}",
                session_id=str(session_id or ""),
                user_id=str(user_id or ""),
                metadata={"query": display_query[:200]},
            )

            try:
                # 主路径：LangGraph 工作流编排
                try:
                    from travel_agent.graph.workflow import travel_workflow
                    from travel_agent.tools.mcp_tools import shutdown_mcp_manager

                    async def _cb(step_name: str, status: str, result: Any):
                        event = {
                            "type": "progress",
                            "step": step_name,
                            "status": status,
                            "timestamp": datetime.now().isoformat(),
                        }
                        if isinstance(result, dict):
                            if result.get("degraded"):
                                event["degraded"] = True
                                event["fallback"] = result.get("fallback", "")
                            if "parallel" in result:
                                event["parallel"] = result["parallel"]
                                event["parallel_id"] = result.get("parallel_id", "")
                        elif isinstance(result, str) and "⚠️" in result:
                            event["degraded"] = True
                        await queue.put(event)

                    await queue.put({
                        "type": "progress",
                        "step": "agent",
                        "status": "LangGraph 工作流启动...",
                        "timestamp": datetime.now().isoformat(),
                    })

                    # 构建 LangGraph 初始状态
                    from langchain_core.messages import HumanMessage, AIMessage
                    msgs = []
                    if atask.history:
                        for h in atask.history[-8:]:
                            role = h.get("role", "user")
                            content = h.get("content", "") or ""
                            if role in ("user", "human"):
                                msgs.append(HumanMessage(content=content))
                            elif role in ("assistant", "ai"):
                                msgs.append(AIMessage(content=content))
                    msgs.append(HumanMessage(content=enhanced_query))

                    pf = prefill or {}
                    initial_state = {
                        "user_query": enhanced_query,
                        "user_id": atask.user_id,
                        "messages": msgs,
                        "destination": pf.get("destination") or None,
                        "origin": pf.get("origin") or None,
                        "travel_days": pf.get("travel_days") or None,
                        "budget": pf.get("budget") or None,
                        "travel_date": pf.get("travel_date") or None,
                        "preferences": pf.get("preferences") or None,
                        "rag_results": None,
                        "train_info": None,
                        "weather_info": None,
                        "hotel_info": None,
                        "driving_info": None,
                        "lucky_day_info": None,
                        "flight_info": None,
                        "reasoning_chain": None,
                        "optimization_suggestions": None,
                        "needs_deep_analysis": False,
                        "tools_needed": None,
                        "iteration_count": 0,
                        "max_iterations": 5,
                        "current_thought": None,
                        "current_action": None,
                        "current_observation": None,
                        "should_continue": True,
                        "is_complete": False,
                        "thought_history": [],
                        "action_history": [],
                        "observation_history": [],
                        "rag_results_history": [],
                        "tool_results_history": [],
                        "available_tools": None,
                        "tool_call_count": {},
                        "information_gaps": [],
                        "travel_plan": None,
                        "skip_rag": skip_rag,
                        # 流式输出：将 SSE 队列注入 state，synthesizer 边生成边推送
                        "stream_chunk_queue": queue,
                        "stream_enabled": True,
                    }

                    final = await travel_workflow.ainvoke(
                        initial_state,
                        config={"recursion_limit": 100},
                    )

                    # 检查是否需要澄清 — 不保存会话，不发 complete
                    _state_check = final if isinstance(final, dict) else {}
                    if _state_check.get("needs_clarification"):
                        clarification_q = _state_check.get("clarification_question", "请提供更多信息")
                        extracted = {
                            "destination": _state_check.get("destination", ""),
                            "origin": _state_check.get("origin", ""),
                            "travel_days": _state_check.get("travel_days", 0),
                            "budget": _state_check.get("budget", 0),
                            "travel_date": _state_check.get("travel_date", ""),
                        }
                        await queue.put({
                            "type": "clarification",
                            "question": clarification_q,
                            "extracted_state": extracted,
                            "session_id": atask.session_id,
                            "timestamp": datetime.now().isoformat(),
                        })
                        await queue.put(None)  # 关闭 SSE 流
                        return  # 不发 complete，task 保留在 _tasks 中

                except Exception as graph_err:
                    # 回退：直接调用 run_travel_agent
                    print(f"[agent_service] LangGraph 执行异常，回退到 run_travel_agent: {graph_err}")
                    await queue.put({
                        "type": "progress",
                        "step": "agent",
                        "status": "Agent 正在运行...",
                        "timestamp": datetime.now().isoformat(),
                    })
                    from travel_agent.app import run_travel_agent
                    final = await run_travel_agent(
                        enhanced_query,
                        prefill=prefill,
                        history=atask.history,
                        user_id=atask.user_id,
                    )

            except Exception as exc:
                traceback.print_exc()
                atask.error = str(exc)
                await queue.put({"type": "error", "error": "规划执行失败，请稍后重试", "step": "error"})
                return

            try:
                from travel_agent.tools.tool_cache import get_tool_cache
                get_tool_cache().clear()
            except Exception:
                pass

            # 结束 LangFuse trace 并刷新缓冲区
            try:
                end_trace()
                flush_langfuse()
            except Exception:
                pass

            # 轻量摘要更新（详细偏好由 extract_preferences_node 在图内完成）
            if atask.user_id:
                try:
                    from app.services.profile_service import merge_profile_preferences
                    _st = final.get("state", final) if isinstance(final, dict) else {}
                    _dest = _st.get("destination") or (atask.prefill or {}).get("destination") or ""
                    _origin = _st.get("origin") or (atask.prefill or {}).get("origin") or ""
                    if _dest:
                        _summary = f"最近规划: {_origin}→{_dest}" if _origin else f"最近规划: {_dest}"
                        merge_profile_preferences(atask.user_id, {"profile_summary": _summary})
                except Exception:
                    pass

            atask.result = final

            if atask.user_id:
                try:
                    from app.database import get_db
                    import json as _json
                    db = get_db()
                    if not atask.session_id:
                        dest = (atask.prefill or {}).get("destination") or "新规划"
                        cur = db.execute(
                            "INSERT INTO sessions (user_id, title) VALUES (?, ?)",
                            (atask.user_id, dest + " 规划"),
                        )
                        atask.session_id = cur.lastrowid
                    else:
                        db.execute(
                            "UPDATE sessions SET updated_at = CURRENT_TIMESTAMP WHERE id = ? AND user_id = ?",
                            (atask.session_id, atask.user_id),
                        )
                    travel_plan = final.get("travel_plan") or ""
                    state = final.get("state", final)
                    meta = {
                        "destination": state.get("destination") or "",
                        "origin": state.get("origin") or "",
                        "travel_days": state.get("travel_days") or 0,
                        "budget": state.get("budget") or 0,
                        "travel_date": state.get("travel_date") or "",
                    }
                    db.execute(
                        "INSERT INTO session_messages (session_id, role, content, meta) VALUES (?, 'user', ?, ?)",
                        (atask.session_id, atask.raw_query or atask.query, _json.dumps(meta, ensure_ascii=False)),
                    )
                    db.execute(
                        "INSERT INTO session_messages (session_id, role, content, meta) VALUES (?, 'assistant', ?, ?)",
                        (atask.session_id, travel_plan, _json.dumps(meta, ensure_ascii=False)),
                    )
                    db.commit()
                    db.close()
                except Exception as save_exc:
                    traceback.print_exc()
                    print(f"[agent_service] 会话消息保存失败: {save_exc}")

            payload = {
                **final,
                "session_id": atask.session_id,
                "meta": {
                    "destination": (final.get("state") or final).get("destination"),
                    "origin": (final.get("state") or final).get("origin"),
                    "travel_days": (final.get("state") or final).get("travel_days"),
                    "budget": (final.get("state") or final).get("budget"),
                    "travel_date": (final.get("state") or final).get("travel_date"),
                },
            }
            await queue.put({"type": "complete", "result": payload, "session_id": atask.session_id})

        atask.task = asyncio.create_task(_run())
        return task_id

    def get_task(self, task_id: str) -> Optional[AgentTask]:
        return self._tasks.get(task_id)

    def get_queue(self, task_id: str) -> Optional[asyncio.Queue]:
        task = self._tasks.get(task_id)
        return task.queue if task else None

    def cleanup_old_tasks(self, max_age_minutes: int = 30):
        """清理超过指定时间的已完成任务"""
        now = datetime.now()
        to_delete = []
        for tid, task in self._tasks.items():
            if task.result is not None or task.error is not None:
                try:
                    created = datetime.fromisoformat(task.created_at)
                    if (now - created).total_seconds() > max_age_minutes * 60:
                        to_delete.append(tid)
                except ValueError:
                    to_delete.append(tid)
        for tid in to_delete:
            del self._tasks[tid]


def build_prefill(origin: str | None, destination: str | None,
                  start_date: str | None, end_date: str | None,
                  budget: float | None, notes: str | None) -> dict:
    """从结构化输入构建 prefill dict，用于跳过 planner LLM 提取"""
    prefill: dict = {}

    if destination and destination.strip():
        prefill["destination"] = destination.strip()
    if origin and origin.strip():
        prefill["origin"] = origin.strip()

    if start_date:
        prefill["travel_date"] = start_date.strip()

    if budget is not None and budget > 0:
        prefill["budget"] = float(budget)

    if start_date and end_date:
        try:
            s = datetime.strptime(start_date.strip(), "%Y-%m-%d")
            e = datetime.strptime(end_date.strip(), "%Y-%m-%d")
            days = (e - s).days + 1
            if days > 0:
                prefill["travel_days"] = days
        except ValueError:
            pass

    prefs = []
    if notes and notes.strip():
        prefs.append(notes.strip())
    if prefs:
        prefill["preferences"] = prefs

    return prefill


_manager: Optional[AgentTaskManager] = None


def get_task_manager() -> AgentTaskManager:
    global _manager
    if _manager is None:
        _manager = AgentTaskManager()
    return _manager
