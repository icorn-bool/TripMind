from datetime import date, datetime, time, timezone
from decimal import Decimal
import pytest
from pydantic import ValidationError
from travel_agent.tripmind.models import TravelRequest, ItineraryPlan, DayPlan, Activity, Evidence, Transfer, ValidationReport
from travel_agent.tripmind.validation import estimate_budget, validate_plan
from travel_agent.tripmind.providers import useful_poi


def request(**overrides):
    return TravelRequest.model_validate({"destination": "杭州", "start_date": "2030-05-01", "end_date": "2030-05-02", "budget": "1000.00", **overrides})


def valid_plan():
    req = request()
    refs, days = [], []
    now = datetime.now(timezone.utc)
    for d in range(2):
        activities = []
        for n in range(2):
            pid = f"poi-{d}-{n}"
            fields = {"poi_id": pid, "name": pid, "longitude": 120.1+n/100, "latitude": 30.1, "indoor": True}
            refs.append(Evidence(source_id=pid, source_type="poi", provider="amap", source_url="https://restapi.amap.com/v3/place/text", retrieved_at=now, fields=fields))
            activities.append(Activity(activity_id=pid, poi_id=pid, name=pid, longitude=fields["longitude"], latitude=30.1,
                                       start_time=time(9 if n == 0 else 13, 0), end_time=time(11 if n == 0 else 15, 0), indoor=True,
                                       reason="历史文化", references=[pid]))
        transfer = Transfer(from_poi_id=activities[0].poi_id, to_poi_id=activities[1].poi_id, mode="walking", duration_minutes=30, distance_meters=2000, source_id=f"route-{d}")
        refs.append(Evidence(source_id=transfer.source_id, source_type="route", provider="amap", source_url="https://restapi.amap.com/v3/direction/walking", retrieved_at=now, fields=transfer.model_dump()))
        days.append(DayPlan(date=date(2030,5,1+d), activities=activities, transfers=[transfer], weather={"status": "unavailable"}))
    return ItineraryPlan(request=req, days=days, costs=estimate_budget(req,4), references=refs, validation=ValidationReport(passed=False))


@pytest.mark.parametrize("overrides", [
    {"end_date": "2030-05-01"}, {"end_date": "2030-05-08"}, {"budget": "-1"}, {"budget": "1.001"},
    {"travelers": True}, {"travelers": "2"}, {"currency": "USD"}, {"daily_start": "18:00", "daily_end": "09:00"},
    {"destination": "杭州、苏州"}, {"unknown": "field"}, {"preferences": [" "]},
])
def test_invalid_requests_are_rejected(overrides):
    with pytest.raises(ValidationError): request(**overrides)


def test_valid_plan_and_decimal_budget():
    plan = valid_plan()
    assert validate_plan(plan).passed
    assert plan.costs.estimated_max == Decimal("680")
    assert ItineraryPlan.model_validate_json(plan.model_dump_json()).costs == plan.costs


@pytest.mark.parametrize("mutation,code", [
    (lambda p: setattr(p.costs, "estimated_max", Decimal("1")), "budget_sum"),
    (lambda p: setattr(p.request, "budget", Decimal("100")), "budget_limit"),
    (lambda p: setattr(p.days[0].activities[1], "start_time", time(11, 5)), "time_overlap"),
    (lambda p: setattr(p.days[0].activities[0], "name", "编造景点"), "poi_mismatch"),
    (lambda p: p.references.pop(0), "source_missing"),
    (lambda p: setattr(p.days[0].transfers[0], "duration_minutes", 1), "route_mismatch"),
    (lambda p: setattr(p.days[1], "date", date(2030,5,3)), "dates"),
    (lambda p: setattr(p.days[1].activities[0], "activity_id", p.days[0].activities[0].activity_id), "duplicate_activity"),
    (lambda p: setattr(p.days[0], "weather", {"status": "forecast", "source_id": "missing", "data": {"date": "2030-05-01", "dayweather": "晴"}}), "weather_source"),
])
def test_hard_rules_catch_real_conflicts(mutation, code):
    plan = valid_plan(); mutation(plan)
    report = validate_plan(plan)
    assert not report.passed
    assert code in {issue.code for issue in report.issues}


@pytest.mark.parametrize("name", ["西湖停车场", "西湖售票处", "博物馆出入口", "断桥公交站", "景区厕所"])
def test_ancillary_pois_are_not_attractions(name):
    assert not useful_poi({"name": name, "typecode": "110000"})


@pytest.mark.parametrize("people,days,activities", [(1,2,1), (2,3,2), (5,7,3), (20,7,3)])
def test_group_budget_sums_and_nights(people, days, activities):
    req = request(travelers=people, end_date=f"2030-05-{days:02d}", activities_per_day=activities, budget="100000.00")
    costs = estimate_budget(req, days*activities)
    assert costs.estimated_max == sum(item.estimated_max for item in costs.items)
    assert all(item.basis == "planning_assumption" for item in costs.items)
