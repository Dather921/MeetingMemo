# models/schemas.py
"""
Pydantic Schemas
用于 API 请求/响应验证和序列化
"""
from pydantic import BaseModel, Field, field_validator
from typing import Optional, List, Dict, Any
from datetime import datetime


# =============================================================================
# 1. Meeting Schemas
# =============================================================================

class MeetingCreate(BaseModel):
    """创建会议请求"""
    title: str = Field(..., min_length=1, max_length=200, description="会议标题")
    description: Optional[str] = Field(None, description="会议描述")
    camera_ids: List[str] = Field(..., min_length=1, description="参与的摄像头ID列表")

    @field_validator('camera_ids')
    @classmethod
    def validate_camera_ids(cls, v):
        if not v:
            raise ValueError("至少需要一个摄像头")
        return v


class MeetingResponse(BaseModel):
    """会议信息响应"""
    meeting_id: str
    title: str
    description: Optional[str]
    start_time: str
    end_time: Optional[str]
    camera_ids: List[str]
    status: str

    class Config:
        from_attributes = True


class MeetingListResponse(BaseModel):
    """会议列表响应"""
    meetings: List[MeetingResponse]
    total: int


# =============================================================================
# 2. Transcript Schemas
# =============================================================================

class TranscriptCreate(BaseModel):
    """创建转录文本请求"""
    meeting_id: str
    participant_id: Optional[str] = None
    text: str = Field(..., min_length=1)
    start_time: float = Field(..., ge=0)
    end_time: float = Field(..., ge=0)

    @field_validator('end_time')
    @classmethod
    def validate_end_time(cls, v, info):
        if 'start_time' in info.data and v <= info.data['start_time']:
            raise ValueError("end_time 必须大于 start_time")
        return v


class TranscriptResponse(BaseModel):
    """转录文本响应"""
    id: str
    meeting_id: str
    participant_id: Optional[str]
    text: str
    start_time: float
    end_time: float
    confidence: Optional[float]
    sync_status: str

    class Config:
        from_attributes = True


# =============================================================================
# 3. Participant Schemas
# =============================================================================

class ParticipantCreate(BaseModel):
    """创建参会人员请求"""
    meeting_id: str
    name: Optional[str] = None
    description: Optional[str] = None
    first_appearance: float = Field(..., ge=0)
    last_appearance: float = Field(..., ge=0)

    @field_validator('last_appearance')
    @classmethod
    def validate_last_appearance(cls, v, info):
        if 'first_appearance' in info.data and v < info.data['first_appearance']:
            raise ValueError("last_appearance 必须大于等于 first_appearance")
        return v


class ParticipantResponse(BaseModel):
    """参会人员响应"""
    id: str
    meeting_id: str
    name: Optional[str]
    description: Optional[str]
    first_appearance: float
    last_appearance: float
    speaking_duration: float
    avatar_path: Optional[str]

    class Config:
        from_attributes = True


# =============================================================================
# 4. VideoSegment Schemas
# =============================================================================

class VideoSegmentCreate(BaseModel):
    """创建视频片段请求"""
    meeting_id: str
    camera_id: str
    file_path: str
    start_time: float = Field(..., ge=0)
    duration: float = Field(..., gt=0)


class VideoSegmentResponse(BaseModel):
    """视频片段响应"""
    id: str
    meeting_id: str
    camera_id: str
    file_path: str
    start_time: float
    duration: float
    analysis_status: str

    class Config:
        from_attributes = True


# =============================================================================
# 5. Topic Schemas
# =============================================================================

class TopicCreate(BaseModel):
    """创建讨论主题请求"""
    meeting_id: str
    name: str = Field(..., min_length=1, max_length=200)
    description: Optional[str] = None
    start_time: float = Field(..., ge=0)
    end_time: float = Field(..., ge=0)
    key_points: Optional[List[str]] = None


class TopicResponse(BaseModel):
    """讨论主题响应"""
    id: str
    meeting_id: str
    name: str
    description: Optional[str]
    start_time: float
    end_time: float
    key_points: Optional[List[str]]

    class Config:
        from_attributes = True


# =============================================================================
# 6. TimelineEvent Schemas
# =============================================================================

class TimelineEventCreate(BaseModel):
    """创建时间线事件请求"""
    meeting_id: str
    timestamp: float = Field(..., ge=0)
    event_type: str = Field(..., pattern="^(speaker_change|topic_change|participant_enter|participant_exit|highlight)$")
    description: Optional[str] = None
    segment_id: Optional[str] = None


class TimelineEventResponse(BaseModel):
    """时间线事件响应"""
    id: str
    meeting_id: str
    timestamp: float
    event_type: str
    description: Optional[str]
    segment_id: Optional[str]

    class Config:
        from_attributes = True


# =============================================================================
# 7. Summary Schemas
# =============================================================================

class SummaryCreate(BaseModel):
    """创建总结请求"""
    meeting_id: str
    summary_type: str = Field(..., pattern="^(full|periodic)$")
    time_range_start: Optional[float] = Field(None, ge=0)
    time_range_end: Optional[float] = Field(None, ge=0)
    content: str = Field(..., min_length=1)


class SummaryResponse(BaseModel):
    """总结响应"""
    id: str
    meeting_id: str
    summary_type: str
    time_range_start: Optional[float]
    time_range_end: Optional[float]
    content: str

    class Config:
        from_attributes = True


# =============================================================================
# 8. Search Schemas
# =============================================================================

class SearchQuery(BaseModel):
    """检索查询请求"""
    query: str = Field(..., min_length=1, description="自然语言查询")
    camera_ids: Optional[List[str]] = Field(None, description="过滤的摄像头ID列表")
    start_time: Optional[float] = Field(None, description="开始时间戳（Unix时间戳）")
    end_time: Optional[float] = Field(None, description="结束时间戳（Unix时间戳）")
    top_k: int = Field(5, ge=1, le=50, description="返回结果数量")


class SearchResult(BaseModel):
    """检索结果项"""
    camera_id: str
    start_time: str
    content: str
    relevance_score: float
    transcript_id: Optional[str] = None


class SearchResponse(BaseModel):
    """检索响应"""
    answer: str
    sources: List[SearchResult]
    query: str
