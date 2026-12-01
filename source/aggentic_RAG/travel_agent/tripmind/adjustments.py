"""Explicit date/budget changes; preserve activities and validate before versioning."""
from datetime import timedelta
from .models import TravelRequest
from .providers import Providers
from .validation import estimate_budget, validate_plan


async def adjust(plan, command, providers=None):
    updated = plan.model_copy(deep=True)
    values = plan.request.model_dump(mode="json")
    delta = timedelta(0)
    if command.start_date is not None:
        delta = command.start_date - plan.request.start_date
        values.update(start_date=str(command.start_date), end_date=str(plan.request.end_date + delta))
    if command.budget is not None:
        values["budget"] = str(command.budget)
    if command.needs_lodging is not None:
        values["needs_lodging"] = command.needs_lodging
    updated.request = TravelRequest.model_validate(values)
    updated.costs = estimate_budget(updated.request, sum(len(day.activities) for day in updated.days))
    if updated.costs.estimated_max > updated.request.budget:
        raise ValueError(f"费用估算上界{updated.costs.estimated_max}元超过调整后的预算，原方案未修改；可明确取消住宿、减少活动或提高预算")
    updated.costs.recommendations = ["已按调整后的预算与住宿要求重新计算；费用仍为估算，活动与路线安排未改变。"]
    if delta:
        providers = providers or Providers()
        forecasts, refs, warnings = await providers.weather(updated.request)
        updated.references = [ref for ref in updated.references if ref.source_type != "weather"] + refs
        for old, day in zip(plan.days, updated.days):
            day.date = old.date + delta
            forecast = forecasts.get(str(day.date))
            day.weather = ({"status": "forecast", "data": forecast, "source_id": refs[0].source_id}
                           if forecast and refs else {"status": "unavailable", "note": "改期后该日期没有有效预报，请出行前重新查询"})
            day.notes = warnings + ["行程日期已调整，天气已重新查询；活动与路线保持原安排。开放时间、预约和费用仍需核实。"]
    updated.validation = validate_plan(updated)
    if not updated.validation.passed:
        raise ValueError("调整后规则校验未通过，原方案未修改：" + "；".join(issue.message for issue in updated.validation.issues))
    if not delta and updated.days != plan.days:
        raise ValueError("费用调整意外改变活动，拒绝保存")
    updated.change_summary = (f"行程日期{updated.request.start_date}至{updated.request.end_date}；预算{updated.request.budget}元，"
                              f"{'包含' if updated.request.needs_lodging else '不含'}住宿估算；景点与时间安排保持不变")
    updated.trace.append({"operation": "adjust_constraints", "date_shift_days": delta.days,
                          "activities_preserved": True, "weather_refreshed": bool(delta)})
    return updated
