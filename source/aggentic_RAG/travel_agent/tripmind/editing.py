"""Change a single verified POI, preserve unrelated days and validate globally."""
from datetime import datetime, timezone, date
from decimal import Decimal
from typing import Literal
from pydantic import Field
from .models import Model, ModifyRequest, AdjustRequest, Poi, Evidence
from .providers import Providers
from .validation import estimate_budget, validate_plan, minutes


class EditIntent(Model):
    action: Literal["replace_activity", "adjust_constraints"] = "replace_activity"
    start_date: date | None = None
    budget: Decimal | None = Field(default=None, gt=0, decimal_places=2)
    needs_lodging: bool | None = None
    day_index: int | None = Field(default=None, ge=0, le=6)
    activity_index: int | None = Field(default=None, ge=0, le=2)
    keyword: str = Field(default="", max_length=50)
    indoor_only: bool = False
    clarification: str = ""


async def parse_edit(plan, message, llm):
    intent = await llm.ask("editor", EditIntent, {"message": message, "request": plan.request.model_dump(mode="json"), "days": [{"day_index": i, "date": str(day.date), "activities": [{"activity_index": j, "name": a.name, "time": str(a.start_time)} for j,a in enumerate(day.activities)]} for i,day in enumerate(plan.days)]})
    if intent.clarification:
        raise ValueError(intent.clarification)
    if intent.action == "adjust_constraints":
        if intent.day_index is not None or intent.activity_index is not None or intent.keyword:
            raise ValueError("请分开提交整体日期/费用调整和单个景点替换")
        return AdjustRequest(expected_version=plan.version, start_date=intent.start_date,
                             budget=intent.budget, needs_lodging=intent.needs_lodging)
    if any(value is not None for value in (intent.start_date, intent.budget, intent.needs_lodging)):
        raise ValueError("修改类型不明确，请明确整体改期/预算调整或替换活动")
    if intent.clarification or intent.day_index is None or intent.activity_index is None or not intent.keyword:
        raise ValueError(intent.clarification or "请说明修改第几天、哪项活动以及新的偏好")
    if intent.day_index >= len(plan.days) or intent.activity_index >= len(plan.days[intent.day_index].activities):
        raise ValueError("修改目标不在现有行程中")
    target = plan.days[intent.day_index].activities[intent.activity_index]
    return ModifyRequest(expected_version=plan.version, day_index=intent.day_index, activity_id=target.activity_id,
                         keyword=intent.keyword, indoor_only=intent.indoor_only, keep_budget=True)


async def modify(plan, command, providers=None):
    providers = providers or Providers()
    if command.day_index >= len(plan.days): raise ValueError("修改日期不存在")
    old_day = plan.days[command.day_index]
    index = next((i for i,a in enumerate(old_day.activities) if a.activity_id == command.activity_id), None)
    if index is None: raise ValueError("修改活动不存在")
    target = old_day.activities[index]
    pois, refs = await providers.search(plan.request.destination, command.keyword, command.indoor_only or plan.request.indoor_only)
    existing = {a.poi_id for day in plan.days for a in day.activities}
    candidates = sorted((p for p in pois if p.poi_id not in existing and (not (command.indoor_only or plan.request.indoor_only) or p.indoor)), key=lambda p: (p.longitude-target.longitude)**2 + (p.latitude-target.latitude)**2)
    if not candidates: raise ValueError("没有找到不重复且满足约束的真实替代景点，请换一个关键词")
    for replacement in candidates[:3]:
        updated = plan.model_copy(deep=True)
        day = updated.days[command.day_index]
        item = day.activities[index]
        item.poi_id, item.name = replacement.poi_id, replacement.name
        item.longitude, item.latitude, item.indoor = replacement.longitude, replacement.latitude, replacement.indoor
        item.references = [replacement.source_id]
        item.reason = f"根据修改要求替换为{replacement.name}；开放时间与预约需核实"
        references = {ref.source_id: ref for ref in updated.references}
        references.update({ref.source_id: ref for ref in refs if ref.source_id == replacement.source_id})
        try:
            for edge in {index-1, index}:
                if not 0 <= edge < len(day.activities)-1: continue
                a,b = day.activities[edge:edge+2]
                def poi(activity):
                    return Poi(poi_id=activity.poi_id, name=activity.name, longitude=activity.longitude, latitude=activity.latitude,
                               indoor=activity.indoor, source_id=activity.references[0])
                transfer, ref = await providers.route(poi(a), poi(b), updated.request)
                day.transfers[edge] = transfer
                references[ref.source_id] = ref
        except ValueError:
            continue
        if index:
            # Only the replaced activity may shift; other activities retain their times.
            from .workflow import clock
            duration = minutes(item.end_time)-minutes(item.start_time)
            start = max(minutes(item.start_time), minutes(day.activities[index-1].end_time)+day.transfers[index-1].duration_minutes+15)
            if start+duration >= 24*60: continue
            item.start_time, item.end_time = clock(start), clock(start+duration)
        updated.references = list(references.values())
        updated.costs = estimate_budget(updated.request, sum(len(d.activities) for d in updated.days))
        updated.costs.recommendations = plan.costs.recommendations
        if command.keep_budget and updated.costs.estimated_max > plan.costs.estimated_max: continue
        updated.validation = validate_plan(updated)
        if updated.validation.passed:
            for i, untouched in enumerate(plan.days):
                if i != command.day_index and updated.days[i].model_dump() != untouched.model_dump():
                    raise ValueError("局部编辑改变了未要求修改的日期，已拒绝保存")
            updated.change_summary = f"第{command.day_index+1}天将{target.name}替换为{replacement.name}，其他日期保持不变；费用仍是估算"
            updated.trace.append({"operation": "local_edit", "tool_calls": providers.calls, "unchanged_days_verified": True})
            return updated
    raise ValueError("替代景点无法同时满足原时间、交通和预算约束，未修改原方案；请换关键词或放宽时段")
