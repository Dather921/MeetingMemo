# media_engine/hls_service.py
"""
HLS 生成服务
在录制完成后自动生成 HLS 流
"""
import os
import asyncio
from typing import Optional, Dict, Any
from common.logger import get_logger
from common.config import settings
from common.exceptions import VideoProcessingError
from media_engine.video_utils import generate_hls_stream, get_video_url

logger = get_logger(__name__)


class HLSService:
    """HLS 生成服务"""

    def __init__(self):
        """初始化 HLS 服务"""
        self.base_dir = settings.VIDEO_STORAGE_DIR
        self.logger = logger

    def get_hls_dir(self, meeting_id: str, camera_id: str) -> str:
        """
        获取 HLS 输出目录

        Args:
            meeting_id: 会议 ID
            camera_id: 摄像头 ID

        Returns:
            HLS 目录路径
        """
        hls_dir = os.path.join(
            self.base_dir,
            "recordings",
            meeting_id,
            "hls",
            camera_id
        )
        os.makedirs(hls_dir, exist_ok=True)
        return hls_dir

    def get_hls_url(self, meeting_id: str, camera_id: str) -> str:
        """
        获取 HLS 流的 HTTP URL

        Args:
            meeting_id: 会议 ID
            camera_id: 摄像头 ID

        Returns:
            HLS 流 URL
        """
        return f"/videos/recordings/{meeting_id}/hls/{camera_id}/stream.m3u8"

    async def generate_hls_for_segment(
        self,
        video_file_path: str,
        meeting_id: str,
        camera_id: str,
        segment_duration: int = 10
    ) -> Dict[str, Any]:
        """
        为视频片段生成 HLS 流

        Args:
            video_file_path: 视频文件路径
            meeting_id: 会议 ID
            camera_id: 摄像头 ID
            segment_duration: HLS 分片时长（秒）

        Returns:
            包含 hls_path 和 hls_url 的字典

        Raises:
            VideoProcessingError: 生成失败
        """
        if not os.path.exists(video_file_path):
            raise VideoProcessingError(f"视频文件不存在: {video_file_path}")

        # 获取 HLS 输出目录
        hls_dir = self.get_hls_dir(meeting_id, camera_id)

        # 生成 HLS 流
        try:
            output_dir, m3u8_file = await generate_hls_stream(
                input_file=video_file_path,
                output_dir=hls_dir,
                start_offset=0,
                segment_duration=segment_duration
            )

            # 计算 HLS 流的相对路径和 URL
            hls_relative_path = os.path.relpath(m3u8_file, self.base_dir)
            hls_url = f"/videos/{hls_relative_path.replace(os.sep, '/')}"

            self.logger.info(f"HLS 生成成功: {m3u8_file}")
            self.logger.info(f"HLS URL: {hls_url}")

            return {
                "hls_path": m3u8_file,
                "hls_url": hls_url,
                "hls_dir": output_dir
            }

        except Exception as e:
            self.logger.error(f"生成 HLS 失败: {e}")
            raise VideoProcessingError(f"生成 HLS 失败: {e}")

    def cleanup_hls_files(self, meeting_id: str, camera_id: str):
        """
        清理 HLS 文件（删除旧的 HLS 流）

        Args:
            meeting_id: 会议 ID
            camera_id: 摄像头 ID
        """
        hls_dir = self.get_hls_dir(meeting_id, camera_id)

        try:
            if os.path.exists(hls_dir):
                # 删除目录下的所有文件
                for filename in os.listdir(hls_dir):
                    file_path = os.path.join(hls_dir, filename)
                    try:
                        if os.path.isfile(file_path):
                            os.remove(file_path)
                            self.logger.debug(f"已删除 HLS 文件: {file_path}")
                    except Exception as e:
                        self.logger.warning(f"删除文件失败: {file_path}, 错误: {e}")

                # 删除空目录
                try:
                    os.rmdir(hls_dir)
                    self.logger.debug(f"已删除 HLS 目录: {hls_dir}")
                except:
                    pass

        except Exception as e:
            self.logger.warning(f"清理 HLS 文件失败: {e}")


# 全局单例
_hls_service = None


def get_hls_service() -> HLSService:
    """获取 HLS 服务单例"""
    global _hls_service
    if _hls_service is None:
        _hls_service = HLSService()
    return _hls_service
