"""反馈数据模型"""
from pydantic import BaseModel, Field
from typing import Optional


class FeedbackRequest(BaseModel):
    """提交反馈"""
    session_id: int
    rating: int = Field(..., ge=-1, le=1, description="1 = 点赞, -1 = 踩")
    comment: Optional[str] = Field(default="", max_length=500)


class FeedbackResponse(BaseModel):
    """反馈结果"""
    id: int
    session_id: int
    rating: int
    comment: str
