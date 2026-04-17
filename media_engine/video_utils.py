# media_engine/video_utils.py
"""
视频处理工具 - FFmpeg/FFprobe
封装 FFmpeg 命令行操作，用于复杂处理和查询
"""
import subprocess
import os
import asyncio
import tempfile
from typing import Optional, Dict
from common.config import settings
from common.logger import get_logger
from common.exceptions import VideoProcessingError

logger = get_logger(__name__)


def get_video_duration(file_path: str) -> float:
    """
    获取视频时长（秒）

    Args:
        file_path: 视频文件路径

    Returns:
        视频时长（秒）

    Raises:
        VideoProcessingError: 文件不存在或解析失败
    """
    if not os.path.exists(file_path):
        raise VideoProcessingError(f"视频文件不存在: {file_path}")

    cmd = [
        "ffprobe",
        "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        file_path
    ]

    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
            text=True,
            timeout=10
        )
        duration = float(result.stdout.strip())
        logger.debug(f"视频 {file_path} 时长: {duration} 秒")
        return duration
    except subprocess.TimeoutExpired:
        raise VideoProcessingError(f"获取视频时长超时: {file_path}")
    except subprocess.CalledProcessError as e:
        logger.error(f"FFprobe 执行失败: {e.stderr}")
        raise VideoProcessingError(f"获取视频时长失败: {e}")
    except ValueError as e:
        logger.error(f"解析视频时长失败: {e}")
        raise VideoProcessingError(f"无效的时长值")


def get_video_info(file_path: str) -> Dict:
    """
    获取视频详细信息

    Args:
        file_path: 视频文件路径

    Returns:
        视频信息字典
    """
    if not os.path.exists(file_path):
        raise VideoProcessingError(f"视频文件不存在: {file_path}")

    cmd = [
        "ffprobe",
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height,r_frame_rate,codec_name",
        "-show_entries", "format=duration,size,bit_rate",
        "-of", "json",
        file_path
    ]

    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
            text=True,
            timeout=10
        )
        import json
        info = json.loads(result.stdout)

        stream = info.get("streams", [{}])[0]
        format_info = info.get("format", {})

        # 解析帧率
        fps_str = stream.get("r_frame_rate", "0/1")
        fps_num, fps_den = map(int, fps_str.split("/"))
        fps = fps_num / fps_den if fps_den != 0 else 0

        return {
            "duration": float(format_info.get("duration", 0)),
            "width": int(stream.get("width", 0)),
            "height": int(stream.get("height", 0)),
            "fps": fps,
            "codec": stream.get("codec_name", "unknown"),
            "size": int(format_info.get("size", 0)),
            "bit_rate": int(format_info.get("bit_rate", 0))
        }

    except subprocess.TimeoutExpired:
        raise VideoProcessingError(f"获取视频信息超时: {file_path}")
    except Exception as e:
        logger.error(f"获取视频信息失败: {e}")
        raise VideoProcessingError(f"获取视频信息失败: {e}")


def get_video_url(file_path: str) -> str:
    """
    将视频文件路径转换为 HTTP URL

    Args:
        file_path: 视频文件的绝对路径

    Returns:
        视频的 HTTP URL（相对路径）
    """
    base_dir = os.path.abspath(settings.VIDEO_STORAGE_DIR)
    rel_path = os.path.relpath(file_path, base_dir)
    url_path = rel_path.replace(os.sep, "/")
    return f"/videos/{url_path}"


async def generate_hls_stream(
    input_file: str,
    output_dir: Optional[str] = None,
    start_offset: float = 0,
    duration: float = 3600,
    segment_duration: int = 10
) -> tuple:
    """
    生成 HLS 流（使用 FFmpeg subprocess）

    Args:
        input_file: 输入视频文件路径
        output_dir: 输出目录，如果不指定则创建临时目录
        start_offset: 开始时间偏移（秒）
        duration: 持续时长（秒）
        segment_duration: 每个片段的时长（秒）

    Returns:
        (output_dir, m3u8_file_path) - 输出目录和 m3u8 文件路径

    Raises:
        VideoProcessingError: 生成失败
    """
    if not os.path.exists(input_file):
        raise VideoProcessingError(f"输入文件不存在: {input_file}")

    # 创建输出目录
    if output_dir is None:
        output_dir = tempfile.mkdtemp(prefix="hls_")
    else:
        os.makedirs(output_dir, exist_ok=True)

    # 输出文件路径
    m3u8_file = os.path.join(output_dir, "stream.m3u8")
    segment_pattern = os.path.join(output_dir, "segment%03d.ts")

    # FFmpeg 命令
    cmd = [
        "ffmpeg",
        "-ss", str(start_offset),
        "-i", input_file,
        "-t", str(duration),
        "-c", "copy",  # 直接复制流，不转码
        "-f", "hls",
        "-hls_time", str(segment_duration),
        "-hls_list_size", "0",
        "-hls_segment_filename", segment_pattern,
        m3u8_file
    ]

    logger.info(f"生成 HLS 流: {input_file} -> {m3u8_file}")

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )

        stdout, stderr = await process.communicate()

        if process.returncode != 0:
            error_msg = stderr.decode()
            logger.error(f"FFmpeg 执行失败: {error_msg}")
            raise VideoProcessingError(f"HLS 生成失败: {error_msg}")

        logger.info(f"HLS 流生成成功: {m3u8_file}")
        return output_dir, m3u8_file

    except Exception as e:
        logger.error(f"生成 HLS 流异常: {e}")
        raise VideoProcessingError(f"生成 HLS 流失败: {e}")


async def convert_video(
    input_file: str,
    output_file: str,
    start_time: Optional[float] = None,
    duration: Optional[float] = None,
    video_codec: str = "libx264",
    audio_codec: str = "aac"
) -> str:
    """
    转换视频格式

    Args:
        input_file: 输入文件
        output_file: 输出文件
        start_time: 开始时间（秒）
        duration: 持续时长（秒）
        video_codec: 视频编码器
        audio_codec: 音频编码器

    Returns:
        输出文件路径
    """
    if not os.path.exists(input_file):
        raise VideoProcessingError(f"输入文件不存在: {input_file}")

    cmd = ["ffmpeg", "-i", input_file]

    if start_time is not None:
        cmd.extend(["-ss", str(start_time)])

    if duration is not None:
        cmd.extend(["-t", str(duration)])

    cmd.extend([
        "-c:v", video_codec,
        "-c:a", audio_codec,
        "-y",  # 覆盖输出文件
        output_file
    ])

    logger.info(f"转换视频: {' '.join(cmd)}")

    try:
        process = await asyncio.create_subprocess_exec(
            *cmd,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE
        )

        stdout, stderr = await process.communicate()

        if process.returncode != 0:
            error_msg = stderr.decode()
            logger.error(f"视频转换失败: {error_msg}")
            raise VideoProcessingError(f"视频转换失败: {error_msg}")

        logger.info(f"视频转换成功: {output_file}")
        return output_file

    except Exception as e:
        logger.error(f"视频转换异常: {e}")
        raise VideoProcessingError(f"视频转换失败: {e}")


def capture_frame_from_video(
    video_path: str,
    output_path: str,
    timestamp: float,
    width: int = 1280,
    height: int = 720
) -> str:
    """
    从视频中截取单帧图像

    Args:
        video_path: 视频文件路径
        output_path: 输出图像路径（jpg/png）
        timestamp: 截取时间戳（秒）
        width: 输出宽度（像素）
        height: 输出高度（像素）

    Returns:
        输出图像路径

    Raises:
        VideoProcessingError: 截图失败
    """
    if not os.path.exists(video_path):
        raise VideoProcessingError(f"视频文件不存在: {video_path}")

    # 确保输出目录存在
    output_dir = os.path.dirname(output_path)
    if output_dir and not os.path.exists(output_dir):
        os.makedirs(output_dir, exist_ok=True)

    # FFmpeg 截图命令
    cmd = [
        "ffmpeg",
        "-i", video_path,
        "-ss", str(timestamp),  # 时间戳
        "-vframes", "1",  # 只截取一帧
        "-vf", f"scale={width}:{height}",  # 缩放
        "-y",  # 覆盖输出
        output_path
    ]

    logger.info(f"截取视频帧: {' '.join(cmd)}")

    try:
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True,
            timeout=10
        )

        logger.info(f"视频帧已保存: {output_path}")
        return output_path

    except subprocess.TimeoutExpired:
        raise VideoProcessingError(f"截取视频帧超时: {video_path}")
    except subprocess.CalledProcessError as e:
        error_msg = e.stderr.decode() if e.stderr else str(e)
        logger.error(f"截取视频帧失败: {error_msg}")
        raise VideoProcessingError(f"截取视频帧失败: {error_msg}")
    except Exception as e:
        logger.error(f"截取视频帧异常: {e}")
        raise VideoProcessingError(f"截取视频帧异常: {e}")


def capture_key_frames_for_summary(
    meeting_id: str,
    video_segments: list,
    timeline_phases: list,
    output_dir: Optional[str] = None
) -> list:
    """
    为会议总结截取关键帧图像

    Args:
        meeting_id: 会议 ID
        video_segments: VideoSegment 对象列表
        timeline_phases: 时间轴阶段列表（来自总结）
        output_dir: 输出目录（默认：VIDEO_STORAGE_DIR/{meeting_id}/screenshots/）

    Returns:
        截图路径列表（按 timeline_phases 顺序）

    Raises:
        VideoProcessingError: 截图失败
    """
    if output_dir is None:
        output_dir = os.path.join(
            settings.VIDEO_STORAGE_DIR,
            meeting_id,
            "screenshots"
        )

    # 确保输出目录存在
    os.makedirs(output_dir, exist_ok=True)

    screenshots = []

    for i, phase in enumerate(timeline_phases):
        try:
            # 解析时间范围（如 "14:05 - 14:25"）
            time_range = phase.get("time_range", "")
            if not time_range or " - " not in time_range:
                logger.warning(f"阶段 {i} 时间范围格式错误: {time_range}")
                continue

            start_str, end_str = time_range.split(" - ")
            # 计算中间时间点
            # 这里简化处理，实际需要根据会议开始时间计算相对时间
            # 暂时使用阶段索引作为时间戳
            timestamp = i * 300  # 假设每个阶段 5 分钟

            # 选择视频片段（优先选择第一个摄像头）
            if video_segments:
                video_segment = video_segments[0]  # 使用第一个视频片段
                video_path = video_segment.file_path

                # 生成截图文件名
                screenshot_path = os.path.join(
                    output_dir,
                    f"phase_{i+1}_{timestamp}s.jpg"
                )

                # 截图
                captured_path = capture_frame_from_video(
                    video_path=video_path,
                    output_path=screenshot_path,
                    timestamp=timestamp,
                    width=1280,
                    height=720
                )

                # 返回相对路径
                rel_path = os.path.relpath(captured_path, settings.VIDEO_STORAGE_DIR)
                screenshots.append(f"/videos/{rel_path.replace(os.sep, '/')}")

                logger.info(f"已捕获关键帧: phase_{i+1}")

            else:
                logger.warning(f"会议 {meeting_id} 没有视频片段")

        except Exception as e:
            logger.error(f"捕获阶段 {i+1} 的关键帧失败: {e}")
            # 继续处理其他阶段
            continue

    logger.info(f"关键帧捕获完成，共 {len(screenshots)} 个")
    return screenshots
