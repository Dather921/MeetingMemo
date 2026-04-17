# media_engine/video_sync.py
"""
多视角视频同步处理
处理多个摄像头视频的时间对齐和同步播放
"""
from typing import List, Dict, Any, Optional, Tuple
from pathlib import Path
import subprocess
import json
from common.logger import get_logger

logger = get_logger(__name__)


class VideoSyncManager:
    """多视角视频同步管理器"""

    def __init__(self):
        pass

    # -------------------------------------------------------------------------
    # 1. 生成 HLS 流（用于多视角同步播放）
    # -------------------------------------------------------------------------

    def generate_hls_for_segment(
        self,
        video_path: str,
        output_dir: str,
        segment_name: str,
        segment_duration: int = 10
    ) -> Dict[str, Any]:
        """
        为视频片段生成 HLS 流

        Args:
            video_path: 视频文件路径
            output_dir: 输出目录
            segment_name: 片段名称
            segment_duration: HLS 片段时长（秒）

        Returns:
            HLS 流信息
        """
        try:
            output_path = Path(output_dir)
            output_path.mkdir(parents=True, exist_ok=True)

            m3u8_file = output_path / f"{segment_name}.m3u8"

            # 使用 FFmpeg 生成 HLS 流
            cmd = [
                "ffmpeg",
                "-i", video_path,
                "-c", "copy",  # 直接复制，不重新编码
                "-f", "hls",
                "-hls_time", str(segment_duration),
                "-hls_list_size", "0",  # 保留所有片段
                "-hls_segment_filename", f"{output_path}/{segment_name}_%03d.ts",
                str(m3u8_file)
            ]

            logger.info(f"生成 HLS 流: {video_path} -> {m3u8_file}")

            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=300  # 5 分钟超时
            )

            if result.returncode != 0:
                logger.error(f"FFmpeg 错误: {result.stderr}")
                raise RuntimeError(f"HLS 生成失败: {result.stderr}")

            # 获取视频信息
            video_info = self._get_video_info(video_path)

            return {
                "hls_url": f"/videos/hls/{segment_name}.m3u8",
                "m3u8_path": str(m3u8_file),
                "segment_dir": str(output_path),
                "duration": video_info["duration"],
                "width": video_info["width"],
                "height": video_info["height"]
            }

        except subprocess.TimeoutExpired:
            logger.error(f"HLS 生成超时: {video_path}")
            raise RuntimeError(f"HLS 生成超时")

        except Exception as e:
            logger.error(f"HLS 生成失败: {e}")
            raise

    # -------------------------------------------------------------------------
    # 2. 批量生成多视角 HLS 流
    # -------------------------------------------------------------------------

    def generate_multi_view_hls(
        self,
        camera_segments: Dict[str, List[Dict[str, Any]]],
        output_base_dir: str,
        meeting_id: str
    ) -> Dict[str, List[Dict[str, Any]]]:
        """
        为所有摄像头生成 HLS 流

        Args:
            camera_segments: 按摄像头分组的视频片段
            output_base_dir: 输出基础目录
            meeting_id: 会议ID

        Returns:
            每个摄像头的 HLS 流信息
        """
        results = {}

        for camera_id, segments in camera_segments.items():
            camera_hls_list = []

            for segment in segments:
                segment_name = f"{meeting_id}_{camera_id}_{segment['segment_id']}"

                try:
                    hls_info = self.generate_hls_for_segment(
                        video_path=segment["file_path"],
                        output_dir=f"{output_base_dir}/{meeting_id}/{camera_id}",
                        segment_name=segment_name
                    )

                    hls_info["start_time"] = segment["start_time"]
                    hls_info["duration"] = segment["duration"]
                    hls_info["segment_id"] = segment["segment_id"]

                    camera_hls_list.append(hls_info)

                except Exception as e:
                    logger.warning(f"片段 {segment_name} HLS 生成失败: {e}")
                    # 即使失败也保留原视频路径作为降级方案
                    camera_hls_list.append({
                        "hls_url": None,
                        "original_url": f"/videos/recordings/{segment['file_path']}",
                        "start_time": segment["start_time"],
                        "duration": segment["duration"],
                        "error": str(e)
                    })

            results[camera_id] = camera_hls_list

        return results

    # -------------------------------------------------------------------------
    # 3. 时间戳对齐检查
    # -------------------------------------------------------------------------

    def check_sync_quality(
        self,
        camera_segments: Dict[str, List[Dict[str, Any]]]
    ) -> Dict[str, Any]:
        """
        检查多视角视频的时间同步质量

        Args:
            camera_segments: 按摄像头分组的视频片段

        Returns:
            同步质量报告
        """
        if not camera_segments:
            return {"status": "error", "message": "没有视频片段"}

        # 收集所有时间戳
        all_timestamps = []
        for camera_id, segments in camera_segments.items():
            for segment in segments:
                all_timestamps.append({
                    "camera_id": camera_id,
                    "start": segment["start_time"],
                    "end": segment["start_time"] + segment["duration"]
                })

        if not all_timestamps:
            return {"status": "error", "message": "没有有效的时间戳"}

        # 找出最早和最晚的时间
        min_start = min(ts["start"] for ts in all_timestamps)
        max_end = max(ts["end"] for ts in all_timestamps)
        total_duration = max_end - min_start

        # 检查每个摄像头是否有覆盖
        camera_coverage = {}
        for camera_id in camera_segments.keys():
            segments = camera_segments[camera_id]
            covered_duration = sum(s["duration"] for s in segments)
            camera_coverage[camera_id] = {
                "covered_duration": covered_duration,
                "coverage_ratio": covered_duration / total_duration if total_duration > 0 else 0
            }

        # 检查时间重叠情况
        overlap_score = self._calculate_overlap_score(all_timestamps)

        return {
            "status": "success",
            "total_duration": total_duration,
            "camera_count": len(camera_segments),
            "camera_coverage": camera_coverage,
            "overlap_score": overlap_score,
            "min_start": min_start,
            "max_end": max_end
        }

    def _calculate_overlap_score(self, timestamps: List[Dict[str, Any]]) -> float:
        """
        计算时间重叠分数

        Args:
            timestamps: 时间戳列表

        Returns:
            重叠分数（0-1，1 表示完全重叠）
        """
        if len(timestamps) < 2:
            return 1.0

        # 简化计算：计算平均重叠时间比例
        # 实际实现可能需要更复杂的算法
        total_duration = max(ts["end"] for ts in timestamps) - min(ts["start"] for ts in timestamps)

        if total_duration == 0:
            return 0.0

        # 计算每个时间点有多少个摄像头在录制
        time_resolution = 1.0  # 1 秒精度
        time_points = {}

        for ts in timestamps:
            start = int(ts["start"] / time_resolution)
            end = int(ts["end"] / time_resolution)

            for t in range(start, end):
                time_points[t] = time_points.get(t, 0) + 1

        if not time_points:
            return 0.0

        # 计算平均重叠度
        avg_overlap = sum(time_points.values()) / len(time_points)
        max_possible = len(timestamps)

        return min(avg_overlap / max_possible, 1.0) if max_possible > 0 else 0.0

    # -------------------------------------------------------------------------
    # 4. 生成同步播放配置
    # -------------------------------------------------------------------------

    def generate_sync_config(
        self,
        camera_segments: Dict[str, List[Dict[str, Any]]],
        meeting_id: str
    ) -> Dict[str, Any]:
        """
        生成前端播放器所需的同步配置

        Args:
            camera_segments: 按摄像头分组的视频片段
            meeting_id: 会议ID

        Returns:
            同步配置
        """
        # 检查同步质量
        sync_quality = self.check_sync_quality(camera_segments)

        # 生成时间轴标记
        timeline_markers = []
        for segments in camera_segments.values():
            for segment in segments:
                timeline_markers.append({
                    "camera_id": segment.get("camera_id", ""),
                    "start_time": segment["start_time"],
                    "duration": segment["duration"]
                })

        timeline_markers.sort(key=lambda x: x["start_time"])

        return {
            "meeting_id": meeting_id,
            "camera_count": len(camera_segments),
            "camera_ids": list(camera_segments.keys()),
            "total_duration": sync_quality["total_duration"],
            "sync_quality": sync_quality,
            "timeline_markers": timeline_markers,
            "segments": camera_segments
        }

    # -------------------------------------------------------------------------
    # 5. 视频信息提取
    # -------------------------------------------------------------------------

    def _get_video_info(self, video_path: str) -> Dict[str, Any]:
        """
        获取视频信息

        Args:
            video_path: 视频文件路径

        Returns:
            视频信息
        """
        cmd = [
            "ffprobe",
            "-v", "error",
            "-select_streams", "v:0",
            "-show_entries", "stream=width,height,duration",
            "-of", "json",
            video_path
        ]

        result = subprocess.run(cmd, capture_output=True, text=True)

        if result.returncode != 0:
            logger.error(f"FFprobe 错误: {result.stderr}")
            return {"width": 1920, "height": 1080, "duration": 0}

        try:
            data = json.loads(result.stdout)
            stream = data.get("streams", [{}])[0]

            return {
                "width": stream.get("width", 1920),
                "height": stream.get("height", 1080),
                "duration": float(stream.get("duration", 0))
            }

        except (json.JSONDecodeError, IndexError) as e:
            logger.error(f"解析视频信息失败: {e}")
            return {"width": 1920, "height": 1080, "duration": 0}

    # -------------------------------------------------------------------------
    # 6. 生成视频缩略图
    # -------------------------------------------------------------------------

    def generate_thumbnail(
        self,
        video_path: str,
        output_path: str,
        timestamp: float = 5.0,
        width: int = 320
    ) -> str:
        """
        生成视频缩略图

        Args:
            video_path: 视频文件路径
            output_path: 输出图片路径
            timestamp: 截取时间戳
            width: 缩略图宽度

        Returns:
            输出文件路径
        """
        try:
            cmd = [
                "ffmpeg",
                "-i", video_path,
                "-ss", str(timestamp),
                "-vframes", "1",
                "-vf", f"scale={width}:-1",
                "-y",  # 覆盖已存在的文件
                output_path
            ]

            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)

            if result.returncode != 0:
                logger.error(f"缩略图生成失败: {result.stderr}")
                raise RuntimeError(f"缩略图生成失败")

            return output_path

        except subprocess.TimeoutExpired:
            logger.error(f"缩略图生成超时: {video_path}")
            raise

        except Exception as e:
            logger.error(f"缩略图生成失败: {e}")
            raise


# 全局实例
video_sync_manager = VideoSyncManager()
