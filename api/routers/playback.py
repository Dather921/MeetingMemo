# api/routers/playback.py
"""
会议回看 API 路由
提供多视角同步播放、转录显示、时间轴导航等接口
"""
from fastapi import APIRouter, HTTPException, Query
from typing import Optional, List
from pydantic import BaseModel, Field
from common.logger import get_logger
from services.playback_service import playback_service
from media_engine.video_sync import video_sync_manager

logger = get_logger(__name__)

router = APIRouter(prefix="/api/meeting", tags=["会议回看"])


# =============================================================================
# Pydantic Models
# =============================================================================

class PlaybackMetadataResponse(BaseModel):
    """回看元数据响应"""
    meeting_id: str
    title: str
    description: Optional[str]
    camera_ids: List[str]
    start_time: str
    end_time: Optional[str]
    duration_seconds: int
    camera_videos: dict
    participants: List[dict]


class VideoStreamInfo(BaseModel):
    """视频流信息"""
    camera_id: str
    segments: List[dict]
    total_duration: float
    hls_url: Optional[str] = None  # HLS 流 URL（如果可用）


class TranscriptInfo(BaseModel):
    """转录文本信息"""
    id: str
    text: str
    start_time: float
    end_time: float
    participant: Optional[dict]
    confidence: Optional[float]


class TimelineEvent(BaseModel):
    """时间轴事件"""
    id: str
    timestamp: float
    event_type: str
    description: Optional[str]
    segment_id: Optional[str]


class TopicInfo(BaseModel):
    """讨论主题"""
    id: str
    name: str
    description: Optional[str]
    start_time: float
    end_time: float
    key_points: Optional[List[str]]


class TimelineData(BaseModel):
    """时间轴数据"""
    duration_seconds: int
    events: List[TimelineEvent]
    topics: List[TopicInfo]
    activity_density: dict
    segment_duration: int


class CurrentTranscriptResponse(BaseModel):
    """当前转录响应"""
    current: Optional[TranscriptInfo]
    previous: Optional[TranscriptInfo]
    next: Optional[TranscriptInfo]


# =============================================================================
# API 端点
# =============================================================================

@router.get("/{meeting_id}/playback", response_model=PlaybackMetadataResponse)
async def get_playback_metadata(meeting_id: str):
    """
    获取会议回看的元数据

    包含：
    - 会议基本信息
    - 多视角视频片段
    - 参会人员
    - 时长信息
    """
    try:
        metadata = playback_service.get_playback_metadata(meeting_id)
        return metadata

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"获取回看元数据失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@router.get("/{meeting_id}/videos", response_model=List[VideoStreamInfo])
async def get_video_streams(meeting_id: str):
    """
    获取多视角视频流信息

    返回每个摄像头的视频片段列表，用于同步播放
    """
    try:
        streams = playback_service.get_video_streams(meeting_id)
        return streams

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"获取视频流失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@router.get("/{meeting_id}/transcripts", response_model=List[TranscriptInfo])
async def get_transcripts(
    meeting_id: str,
    start_time: Optional[float] = Query(None, description="开始时间（秒）"),
    end_time: Optional[float] = Query(None, description="结束时间（秒）"),
    limit: Optional[int] = Query(None, description="返回数量限制（默认不限制）", ge=1)
):
    """
    获取转录文本

    支持时间范围过滤，用于转录同步显示
    """
    try:
        transcripts = playback_service.get_transcripts(
            meeting_id=meeting_id,
            start_time=start_time,
            end_time=end_time,
            limit=limit
        )
        return transcripts

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"获取转录失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@router.get("/{meeting_id}/transcripts/current", response_model=CurrentTranscriptResponse)
async def get_current_transcript(
    meeting_id: str,
    current_time: float = Query(..., description="当前播放时间（秒）", ge=0)
):
    """
    获取当前播放位置的转录文本

    返回当前转录及前后各一条，用于平滑过渡
    """
    try:
        result = playback_service.get_current_transcript(meeting_id, current_time)
        return result

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"获取当前转录失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@router.get("/{meeting_id}/timeline", response_model=TimelineData)
async def get_timeline_events(
    meeting_id: str,
    start_time: Optional[float] = Query(None, description="开始时间（秒）"),
    end_time: Optional[float] = Query(None, description="结束时间（秒）")
):
    """
    获取时间轴数据

    包含：
    - 时间轴事件
    - 讨论主题
    - 活动密度
    - 总时长
    """
    try:
        timeline_data = playback_service.generate_timeline_data(meeting_id)
        return timeline_data

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"获取时间轴失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@router.get("/{meeting_id}/topics", response_model=List[TopicInfo])
async def get_topics(meeting_id: str):
    """
    获取会议讨论主题

    返回会议的所有讨论主题及时间范围
    """
    try:
        topics = playback_service.get_topics(meeting_id)
        return topics

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"获取讨论主题失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@router.get("/{meeting_id}/sync-config")
async def get_sync_config(meeting_id: str):
    """
    获取多视角同步配置

    返回前端播放器所需的同步配置信息：
    - 摄像头列表
    - 时间轴标记
    - 同步质量报告
    """
    try:
        # 先获取视频流信息
        streams = playback_service.get_video_streams(meeting_id)

        # 转换为 camera_segments 格式
        camera_segments = {}
        for stream in streams:
            camera_id = stream["camera_id"]
            camera_segments[camera_id] = stream["segments"]

        # 生成同步配置
        sync_config = video_sync_manager.generate_sync_config(
            camera_segments=camera_segments,
            meeting_id=meeting_id
        )

        return sync_config

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"获取同步配置失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务器错误")


@router.get("/{meeting_id}/sync-quality")
async def get_sync_quality(meeting_id: str):
    """
    获取多视角同步质量报告

    分析多个摄像头视频的时间同步质量
    """
    try:
        # 获取视频流信息
        streams = playback_service.get_video_streams(meeting_id)

        # 转换为 camera_segments 格式
        camera_segments = {}
        for stream in streams:
            camera_id = stream["camera_id"]
            camera_segments[camera_id] = stream["segments"]

        # 检查同步质量
        quality_report = video_sync_manager.check_sync_quality(camera_segments)

        return quality_report

    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))
    except Exception as e:
        logger.error(f"获取同步质量失败: {e}")
        raise HTTPException(status_code=500, detail="内部服务器错误")
