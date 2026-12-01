"""Authenticated V2 jobs, structured plans and immutable version snapshots."""
import asyncio
from dataclasses import dataclass, field
import json
import os
import time
from uuid import uuid4
from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import StreamingResponse
from pydantic import Field
from app.routers.auth import require_user
from app.schemas.auth import UserInfo
from travel_agent.tripmind.models import Model, TravelRequest, ModifyRequest, AdjustRequest, RestoreRequest
from travel_agent.tripmind.workflow import generate, LLM
from travel_agent.tripmind.editing import modify, parse_edit
from travel_agent.tripmind.adjustments import adjust
from travel_agent.tripmind.storage import Store, Conflict

router = APIRouter()
store = Store()


@dataclass
class Job:
    owner: int
    created: float = field(default_factory=time.monotonic)
    events: list = field(default_factory=list)
    condition: asyncio.Condition = field(default_factory=asyncio.Condition)
    task: asyncio.Task | None = None
    done: bool = False

    async def emit(self, event):
        async with self.condition:
            self.events.append(event)
            self.condition.notify_all()


class Jobs:
    def __init__(self):
        self.items = {}
        self.limit = asyncio.Semaphore(4)

    def get(self, owner, job_id):
        job = self.items.get(job_id)
        if job is None or job.owner != owner:
            raise HTTPException(404, "任务不存在或已过期")
        return job

    async def start(self, owner, request):
        self.items = {key: job for key,job in self.items.items() if not job.done or time.monotonic()-job.created < 1800}
        if sum(job.owner == owner and not job.done for job in self.items.values()) >= 2:
            raise HTTPException(429, "已有规划任务运行，请稍后再试")
        if sum(job.owner == owner and time.monotonic()-job.created < 300 for job in self.items.values()) >= 10:
            raise HTTPException(429, "5分钟内最多提交10次规划，请稍后再试")
        if sum(not job.done for job in self.items.values()) >= 12:
            raise HTTPException(429, "当前任务较多，请稍后再试")
        job_id, job = str(uuid4()), Job(owner)
        self.items[job_id] = job
        async def run():
            from app.services.cost_tracker import set_session_context
            set_session_context(user_id=owner)
            try:
                async with self.limit:
                    plan = await generate(request, emit=job.emit)
                    plan = store.create(owner, plan)
                await job.emit({"type": "complete", "plan": plan.model_dump(mode="json")})
            except asyncio.CancelledError:
                await job.emit({"type": "error", "message": "服务已重启，请重新提交规划"})
            except ValueError as exc:
                await job.emit({"type": "error", "message": str(exc)})
            except Exception:
                await job.emit({"type": "error", "message": "规划服务暂不可用，请稍后重试；原有方案不受影响"})
            finally:
                job.done = True
                set_session_context()
        job.task = asyncio.create_task(run())
        return job_id

    async def shutdown(self):
        tasks = [job.task for job in self.items.values() if job.task and not job.task.done()]
        for task in tasks: task.cancel()
        if tasks: await asyncio.gather(*tasks, return_exceptions=True)


jobs = Jobs()


def load(user, plan_id, version=None):
    try: return store.get(user.user_id, plan_id, version)
    except LookupError: raise HTTPException(404, "行程或版本不存在") from None


def operation_error(exc):
    if isinstance(exc, Conflict): raise HTTPException(409, str(exc)) from None
    if isinstance(exc, LookupError): raise HTTPException(404, "行程或版本不存在") from None
    if isinstance(exc, ValueError): raise HTTPException(422, str(exc)) from None
    raise HTTPException(503, "请求暂未完成，请稍后重试；原有方案不受影响") from None


@router.get("/settings")
async def settings():
    return {"default_workflow": os.getenv("WORKFLOW_VERSION", "v2"), "supported_workflows": ["v1", "v2"], "scope": "国内单城市2–7天；预算仅为估算，不含大交通和购物"}


@router.post("/jobs", status_code=202)
async def start(request: TravelRequest, user: UserInfo = Depends(require_user)):
    job_id = await jobs.start(user.user_id, request)
    return {"job_id": job_id}


@router.get("/jobs/{job_id}/events")
async def events(job_id: str, after: int = Query(default=0, ge=0), user: UserInfo = Depends(require_user)):
    job = jobs.get(user.user_id, job_id)
    async def stream():
        cursor = after
        while True:
            if cursor < len(job.events):
                event = job.events[cursor]
                cursor += 1
                yield f"id: {cursor}\ndata: {json.dumps(event, ensure_ascii=False)}\n\n"
                if event["type"] in {"complete", "error"}: break
            elif job.done:
                break
            else:
                async with job.condition:
                    if cursor >= len(job.events) and not job.done:
                        try: await asyncio.wait_for(job.condition.wait(), 15)
                        except asyncio.TimeoutError: pass
                if cursor >= len(job.events) and not job.done: yield ": heartbeat\n\n"
    return StreamingResponse(stream(), media_type="text/event-stream", headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})


@router.get("/plans")
async def list_plans(user: UserInfo = Depends(require_user)):
    return store.list(user.user_id)


@router.get("/plans/{plan_id}")
async def get_plan(plan_id: str, user: UserInfo = Depends(require_user)):
    return load(user, plan_id)


@router.get("/plans/{plan_id}/versions")
async def versions(plan_id: str, user: UserInfo = Depends(require_user)):
    try: return store.versions(user.user_id, plan_id)
    except Exception as exc: operation_error(exc)


@router.get("/plans/{plan_id}/versions/{version}")
async def get_version(plan_id: str, version: int, user: UserInfo = Depends(require_user)):
    return load(user, plan_id, version)


@router.post("/plans/{plan_id}/modify")
async def edit(plan_id: str, command: ModifyRequest, user: UserInfo = Depends(require_user)):
    current = load(user, plan_id)
    if current.version != command.expected_version: raise HTTPException(409, "行程已有更新，请刷新后再修改")
    try:
        updated = await (adjust(current, command) if isinstance(command, AdjustRequest) else modify(current, command))
        return store.revise(user.user_id, updated, command.expected_version)
    except Exception as exc: operation_error(exc)


class NaturalEdit(Model):
    expected_version: int = Field(ge=1)
    message: str = Field(min_length=2, max_length=1000)


@router.post("/plans/{plan_id}/revise")
async def natural_edit(plan_id: str, body: NaturalEdit, user: UserInfo = Depends(require_user)):
    current = load(user, plan_id)
    if current.version != body.expected_version: raise HTTPException(409, "行程已有更新，请刷新后再修改")
    try:
        command = await parse_edit(current, body.message, LLM())
        updated = await (adjust(current, command) if isinstance(command, AdjustRequest) else modify(current, command))
        return store.revise(user.user_id, updated, body.expected_version)
    except Exception as exc: operation_error(exc)


@router.post("/plans/{plan_id}/restore")
async def restore(plan_id: str, body: RestoreRequest, user: UserInfo = Depends(require_user)):
    try: return store.restore(user.user_id, plan_id, body.expected_version, body.target_version)
    except Exception as exc: operation_error(exc)


@router.delete("/plans/{plan_id}", status_code=204)
async def delete(plan_id: str, user: UserInfo = Depends(require_user)):
    try: store.delete(user.user_id, plan_id)
    except Exception as exc: operation_error(exc)
    return Response(status_code=204)


@router.post("/plans/{plan_id}/adjust")
async def adjust_plan(plan_id: str, command: AdjustRequest, user: UserInfo = Depends(require_user)):
    current = load(user, plan_id)
    if current.version != command.expected_version:
        raise HTTPException(409, "行程已有更新，请刷新后再修改")
    try:
        updated = await adjust(current, command)
        return store.revise(user.user_id, updated, command.expected_version)
    except Exception as exc:
        operation_error(exc)
