from __future__ import annotations
from datetime import date, datetime, time, timezone
from decimal import Decimal
from typing import Literal
from uuid import uuid4
from pydantic import BaseModel, ConfigDict, Field, model_validator, field_validator


class Model(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class TravelRequest(Model):
    destination: str = Field(min_length=2, max_length=30)
    origin: str = Field(default="", max_length=30)
    start_date: date
    end_date: date
    travelers: int = Field(default=1, ge=1, le=20, strict=True)
    budget: Decimal = Field(gt=0, le=1000000, decimal_places=2)
    currency: Literal["CNY"] = "CNY"
    preferences: list[str] = Field(default_factory=list, max_length=10)
    transport: Literal["walking", "driving", "transit"] = "walking"
    needs_lodging: bool = True
    indoor_only: bool = False
    daily_start: time = time(9, 0)
    daily_end: time = time(18, 0)
    activities_per_day: int = Field(default=2, ge=1, le=3, strict=True)

    @field_validator("destination", "origin")
    @classmethod
    def one_city(cls, value):
        value = value.strip()
        if any(marker in value for marker in [",", "，", "、", "→", "/", ";", "；", "\n"]):
            raise ValueError("首版只支持一个国内城市")
        return value

    @field_validator("preferences")
    @classmethod
    def valid_preferences(cls, value):
        if any(not item.strip() or len(item) > 50 for item in value):
            raise ValueError("偏好不能为空且每项不超过50字")
        return list(dict.fromkeys(item.strip() for item in value))

    @model_validator(mode="after")
    def valid_dates(self):
        if not 2 <= self.day_count <= 7:
            raise ValueError("行程应为同一城市的2至7天")
        if self.daily_end <= self.daily_start:
            raise ValueError("每日结束时间必须晚于开始时间")
        if self.daily_start.second or self.daily_end.second or self.daily_start.tzinfo or self.daily_end.tzinfo:
            raise ValueError("每日时间使用本地 HH:MM 格式")
        return self

    @property
    def day_count(self):
        return (self.end_date - self.start_date).days + 1


class ToolResult(Model):
    status: Literal["ok", "partial", "unavailable", "error"]
    provider: str
    data: dict = Field(default_factory=dict)
    retrieved_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    source_url: str = ""
    error: str | None = None


class Evidence(Model):
    source_id: str
    source_type: Literal["poi", "weather", "route", "local_guide"]
    provider: str
    source_url: str
    retrieved_at: datetime
    valid_until: datetime | None = None
    fields: dict


class Poi(Model):
    poi_id: str
    name: str
    longitude: float = Field(ge=-180, le=180)
    latitude: float = Field(ge=-90, le=90)
    address: str = ""
    indoor: bool = False
    source_id: str


class CostItem(Model):
    category: Literal["food", "lodging", "local_transport", "tickets"]
    estimated_min: Decimal = Field(ge=0, decimal_places=2)
    estimated_max: Decimal = Field(ge=0, decimal_places=2)
    currency: Literal["CNY"] = "CNY"
    basis: Literal["planning_assumption"] = "planning_assumption"
    assumptions: str = Field(min_length=1)

    @model_validator(mode="after")
    def ordered(self):
        if self.estimated_min > self.estimated_max:
            raise ValueError("费用下界不能大于上界")
        return self


class BudgetBreakdown(Model):
    items: list[CostItem]
    estimated_min: Decimal = Field(ge=0, decimal_places=2)
    estimated_max: Decimal = Field(ge=0, decimal_places=2)
    currency: Literal["CNY"] = "CNY"
    scope: str = "仅含行程内餐饮、住宿、市内交通和门票估算；不含往返目的地的大交通和购物"
    recommendations: list[str] = Field(default_factory=list)


class Transfer(Model):
    from_poi_id: str
    to_poi_id: str
    mode: Literal["walking", "driving", "transit"]
    duration_minutes: int = Field(ge=0)
    distance_meters: int = Field(ge=0)
    source_id: str
    note: str = "地图服务时长为查询时估计，实际出行请预留缓冲"


class Activity(Model):
    activity_id: str
    poi_id: str
    name: str
    longitude: float
    latitude: float
    start_time: time
    end_time: time
    indoor: bool
    reason: str
    references: list[str]
    opening_hours_status: Literal["unverified"] = "unverified"


class DayPlan(Model):
    date: date
    activities: list[Activity] = Field(min_length=1, max_length=3)
    transfers: list[Transfer] = Field(default_factory=list)
    weather: dict = Field(default_factory=dict)
    notes: list[str] = Field(default_factory=list)


class ValidationIssue(Model):
    code: str
    message: str
    day: str | None = None


class ValidationReport(Model):
    passed: bool
    issues: list[ValidationIssue] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class ItineraryPlan(Model):
    plan_id: str = Field(default_factory=lambda: str(uuid4()))
    version: int = Field(default=1, ge=1)
    workflow_version: Literal["v2"] = "v2"
    request: TravelRequest
    days: list[DayPlan]
    costs: BudgetBreakdown
    references: list[Evidence]
    validation: ValidationReport
    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    change_summary: str = "首次生成"
    trace: list[dict] = Field(default_factory=list)


class ModifyRequest(Model):
    expected_version: int = Field(ge=1)
    day_index: int = Field(ge=0, le=6)
    activity_id: str
    keyword: str = Field(min_length=1, max_length=50)
    indoor_only: bool = False
    keep_budget: bool = True


class RestoreRequest(Model):
    expected_version: int = Field(ge=1)
    target_version: int = Field(ge=1)

 
class AdjustRequest(Model):
    expected_version: int = Field(ge=1)
    start_date: date | None = None
    budget: Decimal | None = Field(default=None, gt=0, le=1000000, decimal_places=2)
    needs_lodging: bool | None = None

    @model_validator(mode="after")
    def has_change(self):
        if self.start_date is None and self.budget is None and self.needs_lodging is None:
            raise ValueError("请提供新开始日期、预算或住宿要求")
        return self
