# media_engine/recording_service.py
"""
录制服务
使用 FFmpeg 从 RTSP 流直接录制到文件
"""
import subprocess
import os
import signal
import asyncio
from typing import Dict, Any, Optional, List
from common.logger import get_logger

logger = get_logger(__name__)


class RecordingService:
    """
    录制服务类
    使用 FFmpeg 进程从 RTSP 流录制
    """

    def __init__(self):
        """初始化录制服务"""
        self.recordings = {}  # {path: {"process": subprocess_obj, "output_file": path}}
        from common.config import settings
        self.rtsp_base = settings.RTSP_BASE_URL
        self.video_storage_dir = settings.VIDEO_STORAGE_DIR
        self.logger = logger

    def start_recording(
        self,
        path: str,
        output_file: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        开始录制指定路径的 RTSP 流

        Args:
            path: RTSP 流路径（例如 "meeting_ppt", "camera_001"）
            output_file: 输出文件路径（可选）

        Returns:
            操作结果
        """
        try:
            # 如果已经存在，先停止
            if path in self.recordings:
                self.logger.warning(f"路径 {path} 已在录制，先停止旧录制")
                self.stop_recording(path)

            # 构造 RTSP URL
            rtsp_url = f"{self.rtsp_base}/{path}"

            # 构造输出文件路径
            if output_file is None:
                # 使用会议ID作为目录名
                if path.startswith("meeting_"):
                    meeting_id = path.split("_")[1]  # meeting_{meeting_id}
                    output_dir = os.path.join(self.video_storage_dir, "recordings", meeting_id)
                    os.makedirs(output_dir, exist_ok=True)
                    output_file = f"{output_dir}/{path}.mkv"
                else:
                    output_dir = os.path.join(self.video_storage_dir, "recordings")
                    os.makedirs(output_dir, exist_ok=True)
                    output_file = f"{output_dir}/{path}.mkv"

            # FFmpeg 命令
            # -rtsp_transport tcp: 使用 TCP 传输（更稳定）
            # -i: 输入 RTSP 流
            # -c:v libx264: 视频编码
            # -c:a aac: 音频编码
            # -f segment: 分段录制
            # -segment_time 3600: 每小时一个文件
            # -segment_format mkv: 分段格式
            cmd = [
                "ffmpeg",
                "-rtsp_transport", "tcp",
                "-i", rtsp_url,
                "-c:v", "libx264",
                "-preset", "fast",
                "-crf", "23",
                "-c:a", "aac",
                "-f", "matroska",  # MKV 格式
                output_file
            ]

            self.logger.info(f"启动 FFmpeg 录制: {rtsp_url} -> {output_file}")

            # 启动 FFmpeg 进程
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                preexec_fn=os.setsid  # 创建新的进程组，便于终止
            )

            # 保存录制信息
            self.recordings[path] = {
                "process": process,
                "output_file": output_file,
                "rtsp_url": rtsp_url
            }

            self.logger.info(f"录制已启动: {path} (PID: {process.pid})")
            return {
                "status": "success",
                "path": path,
                "output_file": output_file,
                "pid": process.pid,
                "message": f"已开始录制 {path}"
            }

        except Exception as e:
            self.logger.error(f"开始录制失败: {path}, 错误: {e}")
            import traceback
            self.logger.error(traceback.format_exc())
            return {
                "status": "error",
                "path": path,
                "error": str(e)
            }

    def stop_recording(self, path: str, meeting_id: str = None, camera_id: str = None, generate_hls: bool = True) -> Dict[str, Any]:
        """
        停止录制指定路径的流

        Args:
            path: 流路径
            meeting_id: 会议ID（用于 HLS 生成和 VideoSegment 更新）
            camera_id: 摄像头ID（用于 HLS 生成和 VideoSegment 更新）
            generate_hls: 是否自动生成 HLS 流（默认 True）

        Returns:
            操作结果
        """
        try:
            if path not in self.recordings:
                return {
                    "status": "warning",
                    "path": path,
                    "message": f"路径 {path} 未在录制"
                }

            recording_info = self.recordings[path]
            process = recording_info["process"]
            output_file = recording_info["output_file"]

            self.logger.info(f"停止录制: {path} (PID: {process.pid})")

            # 发送 SIGTERM 信号到进程组
            try:
                os.killpg(os.getpgid(process.pid), signal.SIGTERM)
            except ProcessLookupError:
                self.logger.warning(f"进程 {process.pid} 已不存在")

            # 等待进程结束
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                self.logger.warning(f"进程 {process.pid} 未正常结束，强制终止")
                try:
                    os.killpg(os.getpgid(process.pid), signal.SIGKILL)
                except ProcessLookupError:
                    pass

            # 检查输出文件
            file_exists = os.path.exists(output_file)
            if file_exists:
                file_size = os.path.getsize(output_file)
                self.logger.info(f"录制文件: {output_file}, 大小: {file_size / 1024 / 1024:.2f} MB")

                # 异步生成 HLS 流
                if generate_hls:
                    self._schedule_hls_generation(path, output_file, meeting_id, camera_id)
            else:
                self.logger.warning(f"录制文件不存在: {output_file}")

            # 清理记录
            del self.recordings[path]

            return {
                "status": "success",
                "path": path,
                "output_file": output_file,
                "file_exists": file_exists,
                "message": f"已停止录制 {path}"
            }

        except Exception as e:
            self.logger.error(f"停止录制失败: {path}, 错误: {e}")
            return {
                "status": "error",
                "path": path,
                "error": str(e)
            }

    def _schedule_hls_generation(self, path: str, output_file: str, meeting_id: str = None, camera_id: str = None):
        """
        调度 HLS 生成任务（后台异步执行）

        Args:
            path: 流路径
            output_file: 输出视频文件路径
            meeting_id: 会议ID
            camera_id: 摄像头ID
        """
        try:
            # 兜底：如果未传入 meeting_id / camera_id，从 output_file 路径反推
            if not meeting_id or not camera_id:
                parts = output_file.split("/recordings/")
                if len(parts) >= 2:
                    meeting_id = meeting_id or parts[1].split("/")[0]
                if not meeting_id or not camera_id:
                    self.logger.warning(f"无法确定 meeting_id 或 camera_id，跳过 HLS 生成: path={path}, output_file={output_file}")
                    return

            # 在后台线程中运行异步任务
            def run_hls_generation():
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                try:
                    from media_engine.hls_service import get_hls_service
                    from media_engine.video_utils import get_video_duration
                    from models.database import get_db
                    from models.meeting import VideoSegment

                    hls_service = get_hls_service()
                    result = loop.run_until_complete(
                        hls_service.generate_hls_for_segment(
                            video_file_path=output_file,
                            meeting_id=meeting_id,
                            camera_id=camera_id
                        )
                    )

                    self.logger.info(f"HLS 生成完成: {result['hls_url']}")

                    # ========== 获取视频时长 ==========
                    try:
                        video_duration = get_video_duration(output_file)
                        self.logger.info(f"视频时长: {video_duration:.2f} 秒")
                    except Exception as duration_error:
                        self.logger.warning(f"获取视频时长失败: {duration_error}，使用默认值 0")
                        video_duration = 0

                    # ========== 创建或更新 VideoSegment 记录 ==========
                    try:
                        with get_db() as db:
                            # 检查是否已存在该时间片的记录
                            segment_id = f"segment_{meeting_id}_{camera_id}_0"
                            segment = db.query(VideoSegment).filter(
                                VideoSegment.id == segment_id
                            ).first()

                            if segment:
                                # 更新现有记录
                                segment.hls_path = result.get('hls_path')
                                segment.duration = video_duration
                                segment.analysis_status = 'completed'
                                self.logger.info(f"✅ 已更新 VideoSegment: {segment_id}, 时长: {video_duration:.2f}s")
                            else:
                                # 创建新记录
                                segment = VideoSegment(
                                    id=segment_id,
                                    meeting_id=meeting_id,
                                    camera_id=camera_id,
                                    file_path=output_file,
                                    hls_path=result.get('hls_path'),
                                    start_time=0,
                                    duration=video_duration,
                                    analysis_status='completed'
                                )
                                db.add(segment)
                                self.logger.info(f"✅ 已创建 VideoSegment: {segment_id}, 时长: {video_duration:.2f}s")

                            db.commit()

                    except Exception as db_error:
                        self.logger.error(f"数据库操作失败: {db_error}")

                except Exception as e:
                    self.logger.error(f"HLS 生成失败: {e}")
                finally:
                    loop.close()

            # 启动后台线程
            import threading
            thread = threading.Thread(target=run_hls_generation, daemon=True)
            thread.start()
            self.logger.info(f"已调度 HLS 生成任务: {path}")

        except Exception as e:
            self.logger.error(f"调度 HLS 生成失败: {e}")

    def list_recordings(self) -> Dict[str, Any]:
        """
        列出所有正在录制的流

        Returns:
            录制列表
        """
        try:
            recordings_list = []

            for path, info in self.recordings.items():
                process = info["process"]
                recordings_list.append({
                    "path": path,
                    "pid": process.pid,
                    "output_file": info["output_file"],
                    "rtsp_url": info["rtsp_url"],
                    "is_alive": process.poll() is None
                })

            return {
                "status": "success",
                "recordings": recordings_list,
                "total": len(recordings_list)
            }

        except Exception as e:
            self.logger.error(f"列出录制失败: {e}")
            return {
                "status": "error",
                "error": str(e),
                "recordings": [],
                "total": 0
            }

    def get_recording_status(self, path: str) -> Dict[str, Any]:
        """
        获取指定路径的录制状态

        Args:
            path: 流路径

        Returns:
            录制状态
        """
        try:
            if path not in self.recordings:
                return {
                    "status": "success",
                    "path": path,
                    "recording": False,
                    "message": "当前路径未在录制"
                }

            recording_info = self.recordings[path]
            process = recording_info["process"]

            # 检查进程是否还在运行
            is_alive = process.poll() is None

            return {
                "status": "success",
                "path": path,
                "recording": is_alive,
                "pid": process.pid,
                "output_file": recording_info["output_file"],
                "rtsp_url": recording_info["rtsp_url"]
            }

        except Exception as e:
            self.logger.error(f"获取录制状态失败: {path}, 错误: {e}")
            return {
                "status": "error",
                "path": path,
                "recording": False,
                "error": str(e)
            }


# 全局单例
_recording_service = None

def get_recording_service() -> RecordingService:
    """获取录制服务单例"""
    global _recording_service
    if _recording_service is None:
        _recording_service = RecordingService()
    return _recording_service
