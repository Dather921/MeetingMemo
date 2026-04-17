# api/routers/video.py
"""
视频相关路由
处理摄像头、视频片段、HLS回放等视频相关接口
"""
import os
import glob
import requests
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, HTTPException, Query, BackgroundTasks
from fastapi.responses import FileResponse
from common.config import settings
from common.logger import get_logger
from media_engine.video_utils import get_video_duration, get_video_url
from media_engine.extractor import extract_frame_at_time

logger = get_logger(__name__)

router = APIRouter(prefix="/api/video", tags=["视频"])

# MediaMTX API 配置
MEDIAMTX_API_URL = f"http://{settings.MEDIAMTX_HOST}:{settings.MEDIAMTX_HTTP_PORT}"


@router.get("/cameras")
async def get_all_cameras():
    """
    获取所有摄像头信息

    Returns:
        {
            "cameras": [
                {
                    "camera_id": "camera_001",
                    "name": "摄像头1",
                    "status": "online" | "offline",
                    "last_active_time": "2026-03-09T12:00:00",
                    "connected": true,
                    "source": "mediamtx" | "file_system"
                }
            ]
        }
    """
    cameras = []
    camera_info_map = {}

    # 1. 从 MediaMTX API 获取在线摄像头
    try:
        mtx_response = requests.get(f"{MEDIAMTX_API_URL}/v3/paths/list", timeout=2)

        if mtx_response.status_code == 200:
            mtx_data = mtx_response.json()

            for item in mtx_data.get("items", []):
                camera_id = item.get("name")
                is_ready = item.get("ready", False)

                if camera_id and is_ready:
                    camera_info_map[camera_id] = {
                        "camera_id": camera_id,
                        "name": f"实时流 ({camera_id})",
                        "description": "MediaMTX RTSP Stream",
                        "status": "online",
                        "last_active_time": datetime.now().isoformat(),
                        "connected": True,
                        "source": "mediamtx"
                    }
    except Exception as e:
        logger.error(f"获取 MediaMTX 信息失败: {e}")

    # 2. 从文件系统获取历史摄像头信息
    if os.path.exists(settings.VIDEO_STORAGE_DIR):
        for camera_id in os.listdir(settings.VIDEO_STORAGE_DIR):
            camera_dir = os.path.join(settings.VIDEO_STORAGE_DIR, camera_id)

            # 跳过在线的
            if os.path.isdir(camera_dir) and camera_id not in camera_info_map:
                video_files = glob.glob(os.path.join(camera_dir, "*.mkv"))
                if video_files:
                    latest_file = max(video_files, key=os.path.getmtime)
                    last_active_time = datetime.fromtimestamp(
                        os.path.getmtime(latest_file)
                    ).isoformat()
                else:
                    last_active_time = datetime.now().isoformat()

                camera_info_map[camera_id] = {
                    "camera_id": camera_id,
                    "name": f"Camera {camera_id}",
                    "description": "History Record",
                    "status": "offline",
                    "last_active_time": last_active_time,
                    "connected": False,
                    "source": "file_system"
                }

    # 合并结果
    cameras = list(camera_info_map.values())

    # 排序：在线优先，其次按时间倒序
    cameras.sort(
        key=lambda x: (x["status"] != "online", x["last_active_time"]),
        reverse=True
    )

    return {"cameras": cameras}


@router.get("/cameras/{camera_id}/sessions")
async def get_camera_sessions(camera_id: str):
    """
    获取指定摄像头的录制会话列表

    Args:
        camera_id: 摄像头 ID

    Returns:
        {
            "sessions": [
                {
                    "date": "2026-03-09",
                    "segments": [
                        {
                            "file_name": "20260309-120000.mkv",
                            "start_time": "2026-03-09T12:00:00",
                            "duration": 120.5
                        }
                    ]
                }
            ]
        }
    """
    camera_dir = os.path.join(settings.VIDEO_STORAGE_DIR, camera_id)

    if not os.path.isdir(camera_dir):
        raise HTTPException(status_code=404, detail="摄像头不存在")

    # 获取所有视频文件
    video_files = glob.glob(os.path.join(camera_dir, "*.mkv"))

    if not video_files:
        return {"sessions": []}

    # 按日期分组
    sessions = {}
    for video_file in sorted(video_files, reverse=True):
        file_name = os.path.basename(video_file)

        # 解析文件名：YYYYMMDD-HHMMSS.mkv
        try:
            date_str = file_name[:8]
            time_str = file_name[9:15]
            date_obj = datetime.strptime(f"{date_str}{time_str}", "%Y%m%d%H%M%S")

            # 获取时长
            try:
                duration = get_video_duration(video_file)
            except:
                duration = 0.0

            if date_str not in sessions:
                sessions[date_str] = []

            sessions[date_str].append({
                "file_name": file_name,
                "start_time": date_obj.isoformat(),
                "duration": duration,
                "file_path": get_video_url(video_file)
            })

        except ValueError:
            logger.warning(f"无法解析文件名: {file_name}")
            continue

    # 转换为列表格式
    result = []
    for date_str in sorted(sessions.keys(), reverse=True):
        result.append({
            "date": date_str,
            "segments": sessions[date_str]
        })

    return {"sessions": result}


@router.get("/cameras/{camera_id}/segments")
async def get_camera_segments(
    camera_id: str,
    start_time: Optional[str] = Query(None),
    end_time: Optional[str] = Query(None)
):
    """
    获取指定摄像头的视频片段列表

    Args:
        camera_id: 摄像头 ID
        start_time: 开始时间 (ISO 8601)
        end_time: 结束时间 (ISO 8601)

    Returns:
        {
            "segments": [
                {
                    "file_name": "20260309-120000.mkv",
                    "start_time": "2026-03-09T12:00:00",
                    "duration": 120.5,
                    "file_path": "/videos/camera_001/20260309-120000.mkv"
                }
            ]
        }
    """
    camera_dir = os.path.join(settings.VIDEO_STORAGE_DIR, camera_id)

    if not os.path.isdir(camera_dir):
        raise HTTPException(status_code=404, detail="摄像头不存在")

    # 解析时间过滤
    start_dt = None
    end_dt = None

    if start_time:
        try:
            start_dt = datetime.fromisoformat(start_time)
        except ValueError:
            raise HTTPException(status_code=400, detail="开始时间格式无效")

    if end_time:
        try:
            end_dt = datetime.fromisoformat(end_time)
        except ValueError:
            raise HTTPException(status_code=400, detail="结束时间格式无效")

    # 获取视频文件
    video_files = glob.glob(os.path.join(camera_dir, "*.mkv"))
    segments = []

    for video_file in sorted(video_files):
        file_name = os.path.basename(video_file)

        # 解析文件名时间
        try:
            time_str = file_name[:15]  # YYYYMMDD-HHMMSS
            file_time = datetime.strptime(time_str, "%Y%m%d-%H%M%S")

            # 时间过滤
            if start_dt and file_time < start_dt:
                continue
            if end_dt and file_time > end_dt:
                continue

            # 获取时长
            try:
                duration = get_video_duration(video_file)
            except:
                duration = 0.0

            segments.append({
                "file_name": file_name,
                "start_time": file_time.isoformat(),
                "duration": duration,
                "file_path": get_video_url(video_file)
            })

        except ValueError:
            continue

    return {"segments": segments}


@router.get("/playback/{camera_id}")
async def get_playback_stream(
    camera_id: str,
    start_time: str,
    end_time: str,
    background_tasks: BackgroundTasks
):
    """
    根据时间范围生成 HLS 流并提供播放服务

    Args:
        camera_id: 摄像头 ID
        start_time: 开始时间 (ISO 8601)
        end_time: 结束时间 (ISO 8601)

    Returns:
        HLS 播放地址
    """
    # TODO: 从 query_server.py 迁移 HLS 生成逻辑
    # 这是复杂的逻辑，需要处理 FFmpeg 转换
    raise HTTPException(status_code=501, detail="功能待迁移")


@router.get("/video/{file_path:path}")
async def get_video_file(file_path: str):
    """
    获取视频文件（直接下载/播放）

    Args:
        file_path: 视频文件相对路径

    Returns:
        视频文件
    """
    # 安全检查，防止路径遍历攻击
    safe_path = os.path.abspath(os.path.join(settings.VIDEO_STORAGE_DIR, file_path))
    base_dir = os.path.abspath(settings.VIDEO_STORAGE_DIR)

    if not safe_path.startswith(base_dir):
        raise HTTPException(status_code=403, detail="禁止访问")

    if not os.path.exists(safe_path):
        raise HTTPException(status_code=404, detail="文件不存在")

    return FileResponse(
        safe_path,
        media_type="video/x-matroska",
        filename=os.path.basename(safe_path)
    )


@router.get("/status")
async def get_status():
    """
    获取服务状态信息

    Returns:
        {
            "status": "running",
            "camera_count": 5,
            "total_files": 120,
            "storage_used": "10.5GB"
        }
    """
    camera_count = 0
    total_files = 0

    if os.path.exists(settings.VIDEO_STORAGE_DIR):
        camera_count = len([
            d for d in os.listdir(settings.VIDEO_STORAGE_DIR)
            if os.path.isdir(os.path.join(settings.VIDEO_STORAGE_DIR, d))
        ])

        for camera_id in os.listdir(settings.VIDEO_STORAGE_DIR):
            camera_dir = os.path.join(settings.VIDEO_STORAGE_DIR, camera_id)
            if os.path.isdir(camera_dir):
                total_files += len(glob.glob(os.path.join(camera_dir, "*.mkv")))

    return {
        "status": "running",
        "camera_count": camera_count,
        "total_files": total_files,
        "storage_dir": settings.VIDEO_STORAGE_DIR
    }
