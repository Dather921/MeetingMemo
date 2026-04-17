# services/playback_service.py
"""
会议回看服务
处理多视角同步播放、转录显示、时间轴导航等业务逻辑
"""
from typing import List, Dict, Any, Optional, Tuple
from datetime import datetime
from models.database import get_db
from models.meeting import Meeting, VideoSegment, Transcript, TimelineEvent, Topic, Participant
from common.logger import get_logger

logger = get_logger(__name__)


class PlaybackService:
    """会议回看服务"""

    def __init__(self):
        pass

    # -------------------------------------------------------------------------
    # 1. 获取回看元数据
    # -------------------------------------------------------------------------

    def get_playback_metadata(self, meeting_id: str) -> Dict[str, Any]:
        """
        获取会议回看的元数据

        Args:
            meeting_id: 会议ID

        Returns:
            回看元数据字典
        """
        with get_db() as db:
            # 查询会议信息
            meeting = db.query(Meeting).filter(
                Meeting.id == meeting_id,
                Meeting.deleted_at == None
            ).first()

            if not meeting:
                raise ValueError(f"会议不存在: {meeting_id}")

            # 检查会议状态
            if meeting.status not in ['completed', 'processing']:
                raise ValueError(f"会议状态不支持回看: {meeting.status}")

            # 计算会议时长
            duration_seconds = 0
            if meeting.end_time:
                duration_seconds = int((meeting.end_time - meeting.start_time).total_seconds())

            # 查询视频片段
            video_segments = db.query(VideoSegment).filter(
                VideoSegment.meeting_id == meeting_id
            ).order_by(VideoSegment.camera_id, VideoSegment.start_time).all()

            # 按摄像头分组
            camera_videos: Dict[str, List[Dict[str, Any]]] = {}
            for segment in video_segments:
                if segment.camera_id not in camera_videos:
                    camera_videos[segment.camera_id] = []

                camera_videos[segment.camera_id].append({
                    "segment_id": segment.id,
                    "file_path": segment.file_path,
                    "start_time": segment.start_time,
                    "duration": segment.duration,
                    "analysis_status": segment.analysis_status
                })

            # 查询参会人员
            participants = db.query(Participant).filter(
                Participant.meeting_id == meeting_id
            ).all()

            return {
                "meeting_id": meeting_id,
                "title": meeting.title,
                "description": meeting.description,
                "camera_ids": meeting.camera_ids,
                "start_time": meeting.start_time.isoformat(),
                "end_time": meeting.end_time.isoformat() if meeting.end_time else None,
                "duration_seconds": duration_seconds,
                "camera_videos": camera_videos,
                "participants": [
                    {
                        "id": p.id,
                        "name": p.name,
                        "description": p.description,
                        "avatar_path": p.avatar_path
                    }
                    for p in participants
                ]
            }

    # -------------------------------------------------------------------------
    # 2. 获取视频流信息
    # -------------------------------------------------------------------------

    def get_video_streams(self, meeting_id: str) -> List[Dict[str, Any]]:
        """
        获取多视角视频流信息

        Args:
            meeting_id: 会议ID

        Returns:
            视频流列表，按 camera_id 分组
        """
        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            if not meeting:
                raise ValueError(f"会议不存在: {meeting_id}")

            # 查询所有视频片段
            video_segments = db.query(VideoSegment).filter(
                VideoSegment.meeting_id == meeting_id,
                VideoSegment.analysis_status == 'completed'
            ).order_by(VideoSegment.camera_id, VideoSegment.start_time).all()

            # 按摄像头分组
            streams: Dict[str, Dict[str, Any]] = {}

            for segment in video_segments:
                camera_id = segment.camera_id

                if camera_id not in streams:
                    streams[camera_id] = {
                        "camera_id": camera_id,
                        "segments": [],
                        "total_duration": 0.0,
                        "hls_url": None
                    }

                # 添加片段信息
                segment_info = {
                    "segment_id": segment.id,
                    "file_path": segment.file_path,
                    "start_time": segment.start_time,
                    "duration": segment.duration
                }

                # 如果有 HLS 路径，添加 HLS URL
                if segment.hls_path:
                    from common.config import settings
                    import os
                    hls_relative = os.path.relpath(segment.hls_path, settings.VIDEO_STORAGE_DIR)
                    segment_info["hls_url"] = f"/videos/{hls_relative.replace(os.sep, '/')}"
                    # 设置摄像头的 HLS URL（使用第一个片段的 HLS）
                    if not streams[camera_id]["hls_url"]:
                        streams[camera_id]["hls_url"] = segment_info["hls_url"]

                streams[camera_id]["segments"].append(segment_info)
                streams[camera_id]["total_duration"] += segment.duration

            # 转换为列表
            return list(streams.values())

    # -------------------------------------------------------------------------
    # 3. 获取转录文本（支持时间范围过滤）
    # -------------------------------------------------------------------------

    def get_transcripts(
        self,
        meeting_id: str,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        获取转录文本，支持时间范围过滤

        Args:
            meeting_id: 会议ID
            start_time: 开始时间（相对会议开始的秒数）
            end_time: 结束时间
            limit: 返回数量限制（None表示不限制）

        Returns:
            转录文本列表
        """
        with get_db() as db:
            query = db.query(Transcript).filter(
                Transcript.meeting_id == meeting_id
            )

            # 时间范围过滤
            if start_time is not None:
                query = query.filter(Transcript.end_time >= start_time)
            if end_time is not None:
                query = query.filter(Transcript.start_time <= end_time)

            # 关联查询参会人信息
            query = query.join(Participant, Transcript.participant_id == Participant.id, isouter=True)

            # 应用限制（如果指定）
            if limit is not None:
                transcripts = query.order_by(Transcript.start_time).limit(limit).all()
            else:
                transcripts = query.order_by(Transcript.start_time).all()

            return [
                {
                    "id": t.id,
                    "text": t.text,
                    "start_time": t.start_time,
                    "end_time": t.end_time,
                    "participant": {
                        "id": t.participant.id,
                        "name": t.participant.name
                    } if t.participant else None,
                    "confidence": t.confidence
                }
                for t in transcripts
            ]

    # -------------------------------------------------------------------------
    # 4. 获取当前播放位置的转录
    # -------------------------------------------------------------------------

    def get_current_transcript(self, meeting_id: str, current_time: float) -> Dict[str, Any]:
        """
        获取指定播放时间的转录文本

        Args:
            meeting_id: 会议ID
            current_time: 当前播放时间（相对会议开始的秒数）

        Returns:
            当前转录文本及前后各一条（用于平滑过渡）
        """
        with get_db() as db:
            # 查找包含当前时间的转录
            transcript = db.query(Transcript).filter(
                Transcript.meeting_id == meeting_id,
                Transcript.start_time <= current_time,
                Transcript.end_time > current_time
            ).first()

            # 前一条
            prev_transcript = db.query(Transcript).filter(
                Transcript.meeting_id == meeting_id,
                Transcript.end_time <= current_time
            ).order_by(Transcript.end_time.desc()).first()

            # 后一条
            next_transcript = db.query(Transcript).filter(
                Transcript.meeting_id == meeting_id,
                Transcript.start_time > current_time
            ).order_by(Transcript.start_time).first()

            return {
                "current": {
                    "id": transcript.id,
                    "text": transcript.text,
                    "start_time": transcript.start_time,
                    "end_time": transcript.end_time,
                    "participant": {
                        "id": transcript.participant.id,
                        "name": transcript.participant.name
                    } if transcript.participant else None
                } if transcript else None,
                "previous": {
                    "id": prev_transcript.id,
                    "text": prev_transcript.text,
                    "start_time": prev_transcript.start_time,
                    "end_time": prev_transcript.end_time
                } if prev_transcript else None,
                "next": {
                    "id": next_transcript.id,
                    "text": next_transcript.text,
                    "start_time": next_transcript.start_time,
                    "end_time": next_transcript.end_time
                } if next_transcript else None
            }

    # -------------------------------------------------------------------------
    # 5. 获取时间轴事件
    # -------------------------------------------------------------------------

    def get_timeline_events(
        self,
        meeting_id: str,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None
    ) -> List[Dict[str, Any]]:
        """
        获取时间轴事件

        Args:
            meeting_id: 会议ID
            start_time: 开始时间
            end_time: 结束时间

        Returns:
            时间轴事件列表
        """
        with get_db() as db:
            query = db.query(TimelineEvent).filter(
                TimelineEvent.meeting_id == meeting_id
            )

            if start_time is not None:
                query = query.filter(TimelineEvent.timestamp >= start_time)
            if end_time is not None:
                query = query.filter(TimelineEvent.timestamp <= end_time)

            events = query.order_by(TimelineEvent.timestamp).all()

            return [
                {
                    "id": e.id,
                    "timestamp": e.timestamp,
                    "event_type": e.event_type,
                    "description": e.description,
                    "segment_id": e.segment_id
                }
                for e in events
            ]

    # -------------------------------------------------------------------------
    # 6. 获取讨论主题
    # -------------------------------------------------------------------------

    def get_topics(self, meeting_id: str) -> List[Dict[str, Any]]:
        """
        获取会议讨论主题

        Args:
            meeting_id: 会议ID

        Returns:
            讨论主题列表
        """
        with get_db() as db:
            topics = db.query(Topic).filter(
                Topic.meeting_id == meeting_id
            ).order_by(Topic.start_time).all()

            return [
                {
                    "id": t.id,
                    "name": t.name,
                    "description": t.description,
                    "start_time": t.start_time,
                    "end_time": t.end_time,
                    "key_points": t.key_points
                }
                for t in topics
            ]

    # -------------------------------------------------------------------------
    # 7. 生成时间轴数据（用于前端可视化）
    # -------------------------------------------------------------------------

    def generate_timeline_data(self, meeting_id: str) -> Dict[str, Any]:
        """
        生成时间轴数据，用于前端可视化

        Args:
            meeting_id: 会议ID

        Returns:
            时间轴数据
        """
        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            if not meeting:
                raise ValueError(f"会议不存在: {meeting_id}")

            # 计算总时长
            duration_seconds = 0
            if meeting.end_time:
                duration_seconds = int((meeting.end_time - meeting.start_time).total_seconds())

            # 获取所有事件
            timeline_events = self.get_timeline_events(meeting_id)
            topics = self.get_topics(meeting_id)

            # 获取转录点（用于显示活动密度）
            transcripts = db.query(Transcript).filter(
                Transcript.meeting_id == meeting_id
            ).all()

            # 按 5 分钟分段统计活动密度
            segment_duration = 300  # 5 分钟
            activity_density: Dict[int, int] = {}

            for t in transcripts:
                segment_idx = int(t.start_time // segment_duration)
                activity_density[segment_idx] = activity_density.get(segment_idx, 0) + 1

            return {
                "duration_seconds": duration_seconds,
                "events": timeline_events,
                "topics": topics,
                "activity_density": activity_density,
                "segment_duration": segment_duration
            }


# 全局实例
playback_service = PlaybackService()
