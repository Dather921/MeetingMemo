# models/meeting.py
"""
会议相关的数据库模型
定义所有数据库表结构
"""
from sqlalchemy import (
    Column, String, Text, Float, Integer, DateTime,
    ForeignKey, JSON, Index, Boolean
)
from sqlalchemy.orm import relationship
from sqlalchemy.sql import func
from models.database import Base
from typing import Optional


# =============================================================================
# 1. Meeting（会议）
# =============================================================================

class Meeting(Base):
    """会议表"""
    __tablename__ = "meetings"

    id = Column(String(50), primary_key=True)
    title = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    start_time = Column(DateTime, nullable=False)
    end_time = Column(DateTime, nullable=True)
    camera_ids = Column(JSON, nullable=False)  # ["camera_001", "camera_002"]
    status = Column(String(20), nullable=False, default="live")  # 'live' | 'processing' | 'completed'
    created_at = Column(DateTime, server_default=func.now())
    deleted_at = Column(DateTime, nullable=True)  # 软删除

    # 关系
    participants = relationship("Participant", back_populates="meeting", cascade="all, delete-orphan")
    transcripts = relationship("Transcript", back_populates="meeting", cascade="all, delete-orphan")
    video_segments = relationship("VideoSegment", back_populates="meeting", cascade="all, delete-orphan")
    topics = relationship("Topic", back_populates="meeting", cascade="all, delete-orphan")
    timeline_events = relationship("TimelineEvent", back_populates="meeting", cascade="all, delete-orphan")
    summaries = relationship("Summary", back_populates="meeting", cascade="all, delete-orphan")

    # 索引
    __table_args__ = (
        Index('idx_meeting_status', 'status'),
        Index('idx_meeting_start_time', 'start_time'),
        Index('idx_meeting_deleted_at', 'deleted_at'),
    )

    def __repr__(self):
        return f"<Meeting(id={self.id}, title={self.title}, status={self.status})>"


# =============================================================================
# 2. Participant（参会人员）
# =============================================================================

class Participant(Base):
    """参会人员表"""
    __tablename__ = "participants"

    id = Column(String(50), primary_key=True)
    meeting_id = Column(String(50), ForeignKey("meetings.id"), nullable=False)
    name = Column(String(100), nullable=True)  # "Speaker_1", "张三"
    description = Column(Text, nullable=True)  # AI 生成的描述
    first_appearance = Column(Float, nullable=False)  # 相对会议开始的秒数
    last_appearance = Column(Float, nullable=False)
    speaking_duration = Column(Float, default=0)  # 发言时长（秒）
    avatar_path = Column(String(255), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    # 关系
    meeting = relationship("Meeting", back_populates="participants")
    transcripts = relationship("Transcript", back_populates="participant")

    # 索引
    __table_args__ = (
        Index('idx_participant_meeting', 'meeting_id'),
    )

    def __repr__(self):
        return f"<Participant(id={self.id}, name={self.name}, meeting_id={self.meeting_id})>"


# =============================================================================
# 3. Transcript（转录文本）
# =============================================================================

class Transcript(Base):
    """转录文本表"""
    __tablename__ = "transcripts"

    id = Column(String(50), primary_key=True)
    meeting_id = Column(String(50), ForeignKey("meetings.id"), nullable=False)
    participant_id = Column(String(50), ForeignKey("participants.id"), nullable=True)
    text = Column(Text, nullable=False)
    start_time = Column(Float, nullable=False)  # 相对会议开始的秒数
    end_time = Column(Float, nullable=False)
    confidence = Column(Float, nullable=True)
    sync_status = Column(String(20), default="synced")  # 'synced' | 'partial'
    created_at = Column(DateTime, server_default=func.now())

    # 关系
    meeting = relationship("Meeting", back_populates="transcripts")
    participant = relationship("Participant", back_populates="transcripts")

    # 索引
    __table_args__ = (
        Index('idx_transcript_meeting_time', 'meeting_id', 'start_time'),
        Index('idx_transcript_participant', 'participant_id'),
    )

    def __repr__(self):
        return f"<Transcript(id={self.id}, meeting_id={self.meeting_id}, start_time={self.start_time})>"


# =============================================================================
# 4. VideoSegment（视频片段）
# =============================================================================

class VideoSegment(Base):
    """视频片段表"""
    __tablename__ = "video_segments"

    id = Column(String(50), primary_key=True)
    meeting_id = Column(String(50), ForeignKey("meetings.id"), nullable=False)
    camera_id = Column(String(50), nullable=False)
    file_path = Column(String(255), nullable=False)
    hls_path = Column(String(255), nullable=True)  # HLS 流路径（.m3u8 文件）
    start_time = Column(Float, nullable=False)  # 相对会议开始的秒数
    duration = Column(Float, nullable=False)
    analysis_status = Column(String(20), default="pending")  # 'pending' | 'processing' | 'completed'
    created_at = Column(DateTime, server_default=func.now())

    # 关系
    meeting = relationship("Meeting", back_populates="video_segments")

    # 索引
    __table_args__ = (
        Index('idx_video_segment_meeting', 'meeting_id'),
        Index('idx_video_segment_status', 'analysis_status'),
    )

    def __repr__(self):
        return f"<VideoSegment(id={self.id}, meeting_id={self.meeting_id}, camera_id={self.camera_id})>"


# =============================================================================
# 5. Topic（讨论主题）
# =============================================================================

class Topic(Base):
    """讨论主题表"""
    __tablename__ = "topics"

    id = Column(String(50), primary_key=True)
    meeting_id = Column(String(50), ForeignKey("meetings.id"), nullable=False)
    name = Column(String(200), nullable=False)
    description = Column(Text, nullable=True)
    start_time = Column(Float, nullable=False)  # 相对会议开始的秒数
    end_time = Column(Float, nullable=False)
    key_points = Column(JSON, nullable=True)  # ["要点1", "要点2"]
    created_at = Column(DateTime, server_default=func.now())

    # 关系
    meeting = relationship("Meeting", back_populates="topics")

    # 索引
    __table_args__ = (
        Index('idx_topic_meeting_time', 'meeting_id', 'start_time'),
    )

    def __repr__(self):
        return f"<Topic(id={self.id}, name={self.name}, meeting_id={self.meeting_id})>"


# =============================================================================
# 6. TimelineEvent（时间线事件）
# =============================================================================

class TimelineEvent(Base):
    """时间线事件表"""
    __tablename__ = "timeline_events"

    id = Column(String(50), primary_key=True)
    meeting_id = Column(String(50), ForeignKey("meetings.id"), nullable=False)
    timestamp = Column(Float, nullable=False)  # 相对会议开始的秒数
    event_type = Column(String(50), nullable=False)  # 'speaker_change' | 'topic_change' | 'participant_enter' | 'participant_exit' | 'highlight'
    description = Column(Text, nullable=True)
    segment_id = Column(String(50), nullable=True)
    created_at = Column(DateTime, server_default=func.now())

    # 关系
    meeting = relationship("Meeting", back_populates="timeline_events")

    # 索引
    __table_args__ = (
        Index('idx_timeline_event_meeting_time', 'meeting_id', 'timestamp'),
    )

    def __repr__(self):
        return f"<TimelineEvent(id={self.id}, type={self.event_type}, timestamp={self.timestamp})>"


# =============================================================================
# 7. Summary（总结）
# =============================================================================

class Summary(Base):
    """总结表"""
    __tablename__ = "summaries"

    id = Column(String(50), primary_key=True)
    meeting_id = Column(String(50), ForeignKey("meetings.id"), nullable=False)
    summary_type = Column(String(20), nullable=False)  # 'realtime' | 'full'
    time_range_start = Column(Float, nullable=True)  # 相对会议开始的秒数
    time_range_end = Column(Float, nullable=True)
    content = Column(Text, nullable=False)  # 保留兼容性
    content_json = Column(Text, nullable=True)  # JSON 格式的结构化内容

    # 实时总结特有字段
    is_latest = Column(Boolean, default=False)  # 是否为最新实时总结

    # 离线总结特有字段
    screenshot_paths = Column(Text, nullable=True)  # JSON 数组：截图路径
    total_duration = Column(Integer, nullable=True)  # 会议总时长（秒）
    participant_count = Column(Integer, nullable=True)  # 参会人数

    created_at = Column(DateTime, server_default=func.now())

    # 关系
    meeting = relationship("Meeting", back_populates="summaries")

    # 索引
    __table_args__ = (
        Index('idx_summary_meeting_type', 'meeting_id', 'summary_type'),
        Index('idx_summary_meeting_latest', 'meeting_id', 'is_latest'),
    )

    def to_dict(self):
        """转换为字典"""
        return {
            "id": self.id,
            "meeting_id": self.meeting_id,
            "summary_type": self.summary_type,
            "time_range_start": self.time_range_start,
            "time_range_end": self.time_range_end,
            "content": self.content,
            "content_json": self.content_json,
            "screenshot_paths": self.screenshot_paths,
            "total_duration": self.total_duration,
            "participant_count": self.participant_count,
            "created_at": self.created_at.isoformat() if self.created_at else None
        }

    def __repr__(self):
        return f"<Summary(id={self.id}, type={self.summary_type}, meeting_id={self.meeting_id})>"


# =============================================================================
# 8. SyncQueue（同步队列）
# =============================================================================

class SyncQueue(Base):
    """同步队列表"""
    __tablename__ = "sync_queue"

    id = Column(Integer, primary_key=True, autoincrement=True)
    entity_type = Column(String(50), nullable=False)  # 'transcript' | 'video_segment' | 'summary'
    entity_id = Column(String(50), nullable=False)
    operation = Column(String(20), nullable=False)  # 'add' | 'update' | 'delete'
    retry_count = Column(Integer, default=0)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime, server_default=func.now())
    next_retry_at = Column(DateTime, nullable=True)

    # 索引
    __table_args__ = (
        Index('idx_sync_queue_next_retry', 'next_retry_at'),
    )

    def __repr__(self):
        return f"<SyncQueue(id={self.id}, entity_type={self.entity_type}, entity_id={self.entity_id})>"
