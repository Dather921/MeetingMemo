# api/routers/meeting.py
"""
会议管理路由
处理会议的创建、录制、查询、更新等接口
"""
from fastapi import APIRouter, HTTPException, BackgroundTasks
from pydantic import BaseModel, Field
from typing import Optional, List
from datetime import datetime
from common.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(prefix="/api/meeting", tags=["会议"])


class CreateMeetingRequest(BaseModel):
    """创建会议请求"""
    title: str = Field(..., description="会议标题")
    description: Optional[str] = Field(None, description="会议描述")
    camera_ids: List[str] = Field(..., description="参与的摄像头ID列表")


class MeetingResponse(BaseModel):
    """会议信息响应"""
    meeting_id: str
    title: str
    description: Optional[str]
    start_time: str
    end_time: Optional[str]
    camera_ids: List[str]
    status: str
    recording_paths: Optional[List[str]] = None


@router.post("/")
async def create_meeting(request: CreateMeetingRequest, background_tasks: BackgroundTasks):
    """
    创建新会议
    1. 创建 Meeting 记录
    2. 预创建 VideoSegment 记录
    3. 启动录制

    Args:
        request: 创建会议请求
        background_tasks: 后台任务

    Returns:
        会议信息
    """
    import uuid
    import os
    from common.config import settings
    from models.database import get_db
    from models.meeting import Meeting, VideoSegment

    meeting_id = f"meeting_{uuid.uuid4().hex[:8]}"
    start_time = datetime.now()

    logger.info(f"创建会议: {meeting_id} - {request.title}")

    try:
        with get_db() as db:
            # 1. 创建 Meeting 记录
            meeting = Meeting(
                id=meeting_id,
                title=request.title,
                description=request.description,
                camera_ids=request.camera_ids,
                start_time=start_time,
                end_time=None,
                status='live'
            )
            db.add(meeting)

            # 2. 预创建 VideoSegment 记录
            recording_tasks = []  # 存储 {"camera_id": xx, "output_file": xx}
            video_segments = []

            # 预创建录制输出目录
            recording_dir = os.path.join(settings.VIDEO_STORAGE_DIR, "recordings", meeting_id)
            os.makedirs(recording_dir, exist_ok=True)

            for camera_id in request.camera_ids:
                # 构造输出文件路径
                video_filename = f"{meeting_id}_{camera_id}.mkv"
                video_path = os.path.join(recording_dir, video_filename)

                # 创建 VideoSegment 记录
                segment = VideoSegment(
                    id=f"segment_{meeting_id}_{camera_id}_0",
                    meeting_id=meeting_id,
                    camera_id=camera_id,
                    file_path=video_path,
                    start_time=0.0,
                    duration=0.0,  # 会议结束前未知，默认 0
                    analysis_status='pending'
                )
                db.add(segment)
                video_segments.append(segment)

                # 记录录制任务：camera_id 就是 RTSP 路径
                recording_tasks.append({
                    "camera_id": camera_id,
                    "output_file": video_path
                })

            # 3. 在后台启动录制
            from media_engine.recording_service import get_recording_service

            async def start_recordings():
                """后台启动录制"""
                recording_service = get_recording_service()
                for task in recording_tasks:
                    # camera_id 就是 RTSP 路径（如 "meeting_ppt", "meeting_1"）
                    result = recording_service.start_recording(
                        path=task["camera_id"],
                        output_file=task["output_file"]
                    )
                    logger.info(f"录制启动结果: {task['camera_id']} -> {task['output_file']}: {result.get('status')}")

            # 添加后台任务
            background_tasks.add_task(start_recordings)

            db.commit()

            logger.info(f"会议创建成功: {meeting_id}, 摄像头: {request.camera_ids}")

            return MeetingResponse(
                meeting_id=meeting_id,
                title=request.title,
                description=request.description,
                start_time=start_time.isoformat(),
                end_time=None,
                camera_ids=request.camera_ids,
                status='live',
                recording_paths=[task["output_file"] for task in recording_tasks]
            )

    except Exception as e:
        logger.error(f"创建会议失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"创建会议失败: {str(e)}")


@router.get("/recording/status")
async def get_recording_status():
    """
    获取所有录制状态

    Returns:
        录制状态列表
    """
    try:
        from media_engine.recording_service import get_recording_service

        recording_service = get_recording_service()
        result = recording_service.list_recordings()

        return result

    except Exception as e:
        logger.error(f"获取录制状态失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取录制状态失败: {str(e)}")


@router.get("/")
async def list_meetings(
    status: Optional[str] = None,
    limit: int = 20
):
    """
    获取会议列表

    Args:
        status: 过滤状态 (live/processing/completed)
        limit: 返回数量

    Returns:
        会议列表，包含每个会议的机位数量和参与者数量
    """
    from models.database import get_db
    from models.meeting import Meeting, VideoSegment, Transcript

    try:
        with get_db() as db:
            query = db.query(Meeting)

            # 按状态过滤
            if status:
                if status not in ['live', 'processing', 'completed']:
                    raise HTTPException(status_code=400, detail=f"无效的状态: {status}")
                query = query.filter(Meeting.status == status)

            # 按时间倒序排列，限制数量
            meetings = query.order_by(Meeting.start_time.desc()).limit(limit).all()

            # 获取所有会议的 ID
            meeting_ids = [m.id for m in meetings]

            # 批量查询 VideoSegment（用于统计机位数量）
            video_segments = db.query(VideoSegment).filter(
                VideoSegment.meeting_id.in_(meeting_ids)
            ).all()

            # 批量查询 Transcript（用于统计参与者数量）
            transcripts = db.query(Transcript).filter(
                Transcript.meeting_id.in_(meeting_ids)
            ).all()

            # 预处理数据：按 meeting_id 分组
            cameras_map = {}  # {meeting_id: set of camera_ids}
            for seg in video_segments:
                if seg.meeting_id not in cameras_map:
                    cameras_map[seg.meeting_id] = set()
                cameras_map[seg.meeting_id].add(seg.camera_id)

            participants_map = {}  # {meeting_id: set of participant_ids}
            for t in transcripts:
                if t.meeting_id not in participants_map:
                    participants_map[t.meeting_id] = set()
                if t.participant_id:
                    participants_map[t.meeting_id].add(t.participant_id)

            # 构建返回数据
            meeting_list = []
            for meeting in meetings:
                # 计算持续时长（秒）
                duration_seconds = None
                if meeting.end_time:
                    duration_seconds = int((meeting.end_time - meeting.start_time).total_seconds())

                # 获取机位数量
                camera_ids = list(cameras_map.get(meeting.id, []))
                cameras_count = len(camera_ids)

                # 获取参与者数量
                participants_count = len(participants_map.get(meeting.id, set()))

                meeting_list.append({
                    "meeting_id": meeting.id,
                    "title": meeting.title,
                    "description": meeting.description,
                    "start_time": meeting.start_time.isoformat(),
                    "end_time": meeting.end_time.isoformat() if meeting.end_time else None,
                    "duration_seconds": duration_seconds,
                    "status": meeting.status,
                    "cameras_count": cameras_count,
                    "camera_ids": camera_ids,
                    "participants_count": participants_count
                })

            return {
                "meetings": meeting_list,
                "total": len(meeting_list)
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取会议列表失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取会议列表失败: {str(e)}")


@router.get("/{meeting_id}")
async def get_meeting(meeting_id: str):
    """
    获取会议详细信息

    Args:
        meeting_id: 会议 ID

    Returns:
        会议详细信息，包括：会议名、开始时间、持续时长、会议人数、机位数量、描述
    """
    from models.database import get_db
    from models.meeting import Meeting, VideoSegment, Transcript

    try:
        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            if not meeting:
                raise HTTPException(status_code=404, detail="会议不存在")

            # 计算持续时长（秒）
            duration_seconds = None
            if meeting.end_time:
                duration_seconds = int((meeting.end_time - meeting.start_time).total_seconds())

            # 获取摄像头信息
            video_segments = db.query(VideoSegment).filter(
                VideoSegment.meeting_id == meeting_id
            ).all()

            # 获取唯一的 camera_id 列表
            camera_ids = list(set(seg.camera_id for seg in video_segments))
            cameras_count = len(camera_ids)

            # 统计参会人数（从转录中获取说话人数量）
            transcripts = db.query(Transcript).filter(
                Transcript.meeting_id == meeting_id
            ).all()

            participants = set()
            for t in transcripts:
                if t.participant_id:
                    participants.add(t.participant_id)
            participants_count = len(participants)

            return {
                "meeting_id": meeting.id,
                "title": meeting.title,
                "description": meeting.description,
                "start_time": meeting.start_time.isoformat(),
                "end_time": meeting.end_time.isoformat() if meeting.end_time else None,
                "duration_seconds": duration_seconds,
                "participants_count": participants_count,
                "cameras_count": cameras_count,
                "camera_ids": camera_ids,
                "status": meeting.status
            }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取会议信息失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取会议信息失败: {str(e)}")


@router.post("/{meeting_id}/end")
async def end_meeting(meeting_id: str):
    """
    结束会议
    1. 停止录制
    2. 更新会议状态
    3. 触发离线分析任务

    Args:
        meeting_id: 会议 ID

    Returns:
        操作结果
    """
    logger.info(f"结束会议: {meeting_id}")

    try:
        from models.database import get_db
        from models.meeting import Meeting, VideoSegment
        from media_engine.recording_service import get_recording_service
        from workers.archive_tasks import process_meeting_end

        # 1. 停止录制
        recording_service = get_recording_service()

        # 获取所有 VideoSegment
        with get_db() as db:
            segments = db.query(VideoSegment).filter(
                VideoSegment.meeting_id == meeting_id
            ).all()

            # 停止所有录制：camera_id 就是 RTSP 路径
            for segment in segments:
                result = recording_service.stop_recording(
                    segment.camera_id,
                    meeting_id=meeting_id,
                    camera_id=segment.camera_id
                )
                logger.info(f"停止录制结果: {segment.camera_id} - {result.get('status')}")

        # 2. 更新会议状态为 processing
        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            if not meeting:
                raise HTTPException(status_code=404, detail="会议不存在")

            meeting.status = 'processing'
            meeting.end_time = datetime.now()
            db.commit()
            logger.info(f"会议状态已更新: {meeting_id} -> processing")

        # 3. 触发离线归档任务（异步，Celery 不可用时跳过）
        task_id = None
        try:
            task_result = process_meeting_end.delay(meeting_id)
            task_id = task_result.id
            logger.info(f"离线归档任务已启动: task_id={task_id}")
        except Exception as e:
            logger.warning(f"Celery 不可用，跳过离线归档任务（可手动触发）: {e}")

        return {
            "meeting_id": meeting_id,
            "status": "processing",
            "message": "会议已结束，录制已停止" + (", 离线分析任务已启动" if task_id else "，离线归档待手动执行"),
            "task_id": task_id,
            "video_segments_count": len(segments)
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"结束会议失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        raise HTTPException(status_code=500, detail=f"结束会议失败: {str(e)}")


@router.get("/{meeting_id}/summary")
async def get_meeting_summary(
    meeting_id: str,
    summary_type: Optional[str] = None
):
    """
    获取会议总结

    Args:
        meeting_id: 会议 ID
        summary_type: 总结类型过滤 ('realtime' | 'full' | None 全部)

    Returns:
        会议总结列表
    """
    from models.database import get_db
    from models.meeting import Summary
    import json

    try:
        with get_db() as db:
            # 基础查询
            query = db.query(Summary).filter(Summary.meeting_id == meeting_id)

            # 按类型过滤
            if summary_type:
                if summary_type not in ['realtime', 'full']:
                    raise HTTPException(status_code=400, detail=f"无效的总结类型: {summary_type}")
                query = query.filter(Summary.summary_type == summary_type)

            # 按时间倒序排列
            summaries = query.order_by(Summary.created_at.desc()).all()

            if not summaries:
                raise HTTPException(status_code=404, detail=f"会议 {meeting_id} 没有总结")

            # 区分实时总结和离线总结
            realtime_summary = None
            full_summaries = []

            for s in summaries:
                summary_dict = s.to_dict()

                # 解析 content_json
                if s.content_json:
                    try:
                        summary_dict["content"] = json.loads(s.content_json)
                    except json.JSONDecodeError:
                        summary_dict["content"] = s.content_json

                if s.summary_type == 'realtime':
                    # 只返回最新的实时总结（is_latest=True）
                    if s.is_latest:
                        realtime_summary = summary_dict
                else:
                    full_summaries.append(summary_dict)

            # 构建响应
            response = {
                "meeting_id": meeting_id,
                "realtime_summary": realtime_summary,
                "full_summaries": full_summaries
            }

            # 如果指定了类型，只返回对应的部分
            if summary_type == 'realtime':
                return {
                    "meeting_id": meeting_id,
                    "summary": realtime_summary
                }
            elif summary_type == 'full':
                return {
                    "meeting_id": meeting_id,
                    "summaries": full_summaries
                }
            else:
                return response

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"获取会议总结失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取会议总结失败: {str(e)}")


@router.post("/{meeting_id}/summary/realtime")
async def trigger_realtime_summary(meeting_id: str):
    """
    手动触发实时总结（用于测试）

    Args:
        meeting_id: 会议 ID

    Returns:
        任务启动结果
    """
    try:
        # 检查会议是否进行中
        from models.database import get_db
        from models.meeting import Meeting

        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            if not meeting:
                raise HTTPException(status_code=404, detail="会议不存在")

            if meeting.status != 'live':
                raise HTTPException(status_code=400, detail=f"会议状态为 {meeting.status}，不是进行中")

        # 触发实时总结任务
        from workers.archive_tasks import generate_realtime_summary
        task_result = generate_realtime_summary.delay(meeting_id=meeting_id)

        logger.info(f"手动触发实时总结: {meeting_id}, task_id={task_result.id}")

        return {
            "meeting_id": meeting_id,
            "task_id": task_result.id,
            "message": "实时总结任务已启动",
            "status": "success"
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"触发实时总结失败: {e}")
        raise HTTPException(status_code=500, detail=f"触发实时总结失败: {str(e)}")


@router.get("/{meeting_id}/timeline")
async def get_meeting_timeline(meeting_id: str):
    """
    获取会议时间线

    Args:
        meeting_id: 会议 ID

    Returns:
        时间线事件列表
    """
    # TODO: 从数据库获取时间线
    return {
        "meeting_id": meeting_id,
        "timeline": []
    }
