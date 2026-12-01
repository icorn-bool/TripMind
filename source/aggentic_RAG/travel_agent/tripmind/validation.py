"""Deterministic money, date, time, provenance and version invariants."""
from decimal import Decimal
from datetime import timedelta
import math
from .models import BudgetBreakdown, CostItem, ValidationIssue, ValidationReport


def estimate_budget(request, activity_count):
    people, days = request.travelers, request.day_count
    rooms = math.ceil(people / 2)
    entries = [
        ("food", 35*people*days, 60*people*days, "按每人每天35–60元预留餐饮，未查询真实餐价"),
        ("lodging", 100*rooms*(days-1) if request.needs_lodging else 0, 180*rooms*(days-1) if request.needs_lodging else 0, "按每间每晚100–180元估算，2人一间；真实房价未查询" if request.needs_lodging else "用户选择不计住宿"),
        ("local_transport", 15*people*days, (60 if request.transport == "driving" else 30)*people*days, "市内交通预留，非实时报价；驾车按每人每天最高60元预留"),
        ("tickets", 0, 80*people*activity_count, "每人每个景点预留0–80元；并非确认免费或真实票价，购票前需核实"),
    ]
    items = [CostItem(category=cat, estimated_min=Decimal(low), estimated_max=Decimal(high), assumptions=note) for cat, low, high, note in entries]
    return BudgetBreakdown(items=items, estimated_min=sum((x.estimated_min for x in items), Decimal(0)),
                           estimated_max=sum((x.estimated_max for x in items), Decimal(0)))


def minutes(value):
    return value.hour * 60 + value.minute


def validate_plan(plan):
    issues = []
    def fail(code, message, day=None):
        issues.append(ValidationIssue(code=code, message=message, day=str(day) if day else None))
    request = plan.request
    expected = [request.start_date + timedelta(days=i) for i in range(request.day_count)]
    if [day.date for day in plan.days] != expected:
        fail("dates", "每日日期与请求范围不一致")
    if sum((x.estimated_min for x in plan.costs.items), Decimal(0)) != plan.costs.estimated_min or sum((x.estimated_max for x in plan.costs.items), Decimal(0)) != plan.costs.estimated_max:
        fail("budget_sum", "费用明细与汇总不一致")
    if plan.costs.estimated_max > request.budget:
        fail("budget_limit", "费用估算上界超过预算；请增加预算或降低每日景点数/住宿要求")
    references = {ref.source_id: ref for ref in plan.references}
    if len(references) != len(plan.references):
        fail("source_duplicates", "来源标识重复")
    seen_activities, seen_pois = set(), set()
    for day in plan.days:
        if len(day.activities) != request.activities_per_day:
            fail("activity_count", "每日活动数量不符合请求", day.date)
        if len(day.transfers) != max(0, len(day.activities)-1):
            fail("route_count", "相邻活动的交通记录不完整", day.date)
        for index, activity in enumerate(day.activities):
            if activity.activity_id in seen_activities or activity.poi_id in seen_pois:
                fail("duplicate_activity", "活动标识或景点重复", day.date)
            seen_activities.add(activity.activity_id); seen_pois.add(activity.poi_id)
            if minutes(activity.start_time) < minutes(request.daily_start) or minutes(activity.end_time) > minutes(request.daily_end) or minutes(activity.end_time) <= minutes(activity.start_time):
                fail("time_bounds", "活动时间超出可用时段或起止时间非法", day.date)
            if activity.start_time.second or activity.end_time.second or activity.start_time.tzinfo or activity.end_time.tzinfo:
                fail("time_precision", "活动时间只能使用本地HH:MM", day.date)
            poi_refs = [references[source] for source in activity.references if source in references and references[source].source_type == "poi"]
            if any(source not in references for source in activity.references) or not poi_refs:
                fail("source_missing", "活动缺少可追溯来源", day.date)
            if not any(ref.fields.get("poi_id") == activity.poi_id and ref.fields.get("name") == activity.name and ref.fields.get("longitude") == activity.longitude and ref.fields.get("latitude") == activity.latitude and ref.fields.get("indoor") == activity.indoor for ref in poi_refs):
                fail("poi_mismatch", "活动地点与地图证据不一致", day.date)
            if any(ref.fields.get("city") and request.destination.removesuffix("市") not in ref.fields["city"] for ref in poi_refs):
                fail("city_source", "景点来源不属于请求城市", day.date)
            if request.indoor_only and not activity.indoor:
                fail("indoor", "室内约束未满足", day.date)
            if index and index-1 < len(day.transfers):
                transfer = day.transfers[index-1]
                previous = day.activities[index-1]
                if (transfer.from_poi_id, transfer.to_poi_id) != (previous.poi_id, activity.poi_id) or transfer.source_id not in references:
                    fail("route_source", "交通与相邻景点或来源不匹配", day.date)
                else:
                    route = references[transfer.source_id]
                    if route.source_type != "route" or route.fields.get("duration_minutes") != transfer.duration_minutes or route.fields.get("distance_meters") != transfer.distance_meters or route.fields.get("mode") != transfer.mode or route.fields.get("from_poi_id") != transfer.from_poi_id or route.fields.get("to_poi_id") != transfer.to_poi_id:
                        fail("route_mismatch", "交通时长或方式与地图证据不一致", day.date)
                if minutes(activity.start_time) < minutes(previous.end_time) + transfer.duration_minutes + 15:
                    fail("time_overlap", "活动间交通时间或15分钟缓冲不足", day.date)
        if day.weather.get("status") == "forecast":
            source = references.get(day.weather.get("source_id"))
            actual = source.fields.get("forecasts", {}).get(str(day.date)) if source else None
            if not actual or day.weather.get("data") != actual:
                fail("weather_source", "天气不属于对应日期的真实预报", day.date)
    warnings = ["所有费用为规划估算，不是报价或实际支出承诺；开放时间、预约规则和门票需出行前核实", "预算范围不含往返目的地的大交通和购物"]
    return ValidationReport(passed=not issues, issues=issues, warnings=warnings)
