"""用户画像数据模型"""
from pydantic import BaseModel, Field
from typing import Optional, List


class ProfileUpdateRequest(BaseModel):
    """更新用户画像"""
    preferred_transport: Optional[str] = Field(default="", max_length=20, description="偏好交通方式")
    preferred_hotel_level: Optional[str] = Field(default="", max_length=20, description="住宿标准")
    preferred_attraction_types: Optional[List[str]] = Field(default=[], max_length=20, description="偏好景点类型")
    budget_range: Optional[dict] = Field(default=None, description="预算范围 {min, max}")
    travel_style_tags: Optional[List[str]] = Field(default=[], max_length=20, description="旅行风格标签")
    common_departure_city: Optional[str] = Field(default="", max_length=30, description="常住城市")
    profile_summary: Optional[str] = Field(default="", max_length=500, description="画像摘要")
