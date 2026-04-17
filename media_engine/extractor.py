# media_engine/extractor.py
"""
音视频提取器 - 使用 PyAV
提供音视频分离、抽帧等功能
"""
import av
import os
import asyncio
from typing import Optional, List, Union
from PIL import Image
import io
from common.config import settings
from common.logger import get_logger
from common.exceptions import VideoProcessingError

logger = get_logger(__name__)


def separate_audio_video(
    input_path: str,
    output_video_path: Optional[str] = None,
    output_audio_path: Optional[str] = None,
    audio_format: str = "wav"
) -> tuple:
    """
    分离音视频（使用 PyAV）

    Args:
        input_path: 输入视频文件路径
        output_video_path: 输出视频文件路径（不含音频），如果为 None 则不输出
        output_audio_path: 输出音频文件路径，如果为 None 则不输出
        audio_format: 音频格式（wav, mp3, aac 等）

    Returns:
        (video_path, audio_path) - 实际输出的文件路径

    Raises:
        VideoProcessingError: 分离失败
    """
    if not os.path.exists(input_path):
        raise VideoProcessingError(f"输入文件不存在: {input_path}")

    logger.info(f"开始分离音视频: {input_path}")

    try:
        input_container = av.open(input_path)
        video_path = None
        audio_path = None

        # 分离视频
        if output_video_path and input_container.streams.video:
            logger.info(f"提取视频流到: {output_video_path}")
            video_output = av.open(output_video_path, 'w')

            for stream in input_container.streams.video:
                video_output.add_stream(template=stream)

            for packet in input_container.demux(video_output.streams):
                video_output.mux(packet)

            video_output.close()
            video_path = output_video_path

        # 分离音频
        if output_audio_path and input_container.streams.audio:
            logger.info(f"提取音频流到: {output_audio_path}")
            audio_output = av.open(output_audio_path, 'w')

            for stream in input_container.streams.audio:
                audio_output.add_stream(template=stream)

            for packet in input_container.demux(audio_output.streams):
                audio_output.mux(packet)

            audio_output.close()
            audio_path = output_audio_path

        input_container.close()

        logger.info(f"音视频分离完成: video={video_path}, audio={audio_path}")
        return video_path, audio_path

    except Exception as e:
        logger.error(f"分离音视频失败: {e}")
        raise VideoProcessingError(f"分离音视频失败: {e}")


async def separate_audio_video_async(
    input_path: str,
    output_video_path: Optional[str] = None,
    output_audio_path: Optional[str] = None,
    start_time: Optional[float] = None,
    duration: Optional[float] = None,
    audio_format: str = "wav"
) -> tuple:
    """
    异步分离音视频（支持时间范围）

    Args:
        input_path: 输入视频文件路径
        output_video_path: 输出视频文件路径
        output_audio_path: 输出音频文件路径
        start_time: 开始时间（秒）
        duration: 持续时长（秒）
        audio_format: 音频格式

    Returns:
        (video_path, audio_path)
    """
    # 在线程池中执行同步操作
    loop = asyncio.get_event_loop()

    def _separate():
        return separate_audio_video(
            input_path,
            output_video_path,
            output_audio_path,
            audio_format
        )

    try:
        return await loop.run_in_executor(None, _separate)
    except Exception as e:
        raise VideoProcessingError(f"异步分离音视频失败: {e}")


def extract_frame_at_time(
    input_path: str,
    time_sec: float,
    output_path: Optional[str] = None
) -> Image.Image:
    """
    提取指定时间的帧（使用 PyAV）

    Args:
        input_path: 输入视频文件路径
        time_sec: 时间点（秒）
        output_path: 输出图片路径，如果为 None 则不保存

    Returns:
        PIL Image 对象

    Raises:
        VideoProcessingError: 提取失败
    """
    if not os.path.exists(input_path):
        raise VideoProcessingError(f"输入文件不存在: {input_path}")

    logger.debug(f"提取帧: {input_path} @ {time_sec}s")

    try:
        container = av.open(input_path)
        container.seek(int(time_sec * 1000000))  # 转换为微秒

        video_stream = container.streams.video[0]

        for frame in container.decode(video_stream):
            img = frame.to_image()

            if output_path:
                img.save(output_path)
                logger.debug(f"帧已保存: {output_path}")

            container.close()
            return img

        container.close()
        raise VideoProcessingError(f"未找到时间点 {time_sec}s 的帧")

    except Exception as e:
        logger.error(f"提取帧失败: {e}")
        raise VideoProcessingError(f"提取帧失败: {e}")


def extract_frames_at_interval(
    input_path: str,
    interval_sec: float = 5.0,
    max_frames: int = 100,
    output_dir: Optional[str] = None
) -> List[Image.Image]:
    """
    按时间间隔抽取帧

    Args:
        input_path: 输入视频文件路径
        interval_sec: 抽帧间隔（秒）
        max_frames: 最大抽取帧数
        output_dir: 输出目录，如果指定则保存到文件

    Returns:
        PIL Image 列表
    """
    if not os.path.exists(input_path):
        raise VideoProcessingError(f"输入文件不存在: {input_path}")

    logger.info(f"按间隔抽帧: {input_path}, 间隔={interval_sec}s")

    frames = []
    last_extracted_time = -1.0

    try:
        container = av.open(input_path)
        video_stream = container.streams.video[0]

        for packet in container.demux(video_stream):
            for frame in packet.decode():
                current_time = frame.time

                # 检查是否到达抽帧时间
                if current_time - last_extracted_time >= interval_sec:
                    img = frame.to_image()
                    frames.append(img)
                    last_extracted_time = current_time

                    logger.debug(f"提取帧 @ {current_time:.2f}s")

                    # 保存到文件
                    if output_dir:
                        os.makedirs(output_dir, exist_ok=True)
                        output_path = os.path.join(
                            output_dir,
                            f"frame_{int(current_time):06d}.jpg"
                        )
                        img.save(output_path)

                    # 达到最大帧数则停止
                    if len(frames) >= max_frames:
                        break

            if len(frames) >= max_frames:
                break

        container.close()
        logger.info(f"抽帧完成，共 {len(frames)} 帧")
        return frames

    except Exception as e:
        logger.error(f"抽帧失败: {e}")
        raise VideoProcessingError(f"抽帧失败: {e}")


async def extract_keyframes(
    input_path: str,
    output_dir: str,
    max_frames: int = 50
) -> List[str]:
    """
    提取关键帧（I-frame）

    Args:
        input_path: 输入视频文件路径
        output_dir: 输出目录
        max_frames: 最大提取帧数

    Returns:
        输出文件路径列表
    """
    if not os.path.exists(input_path):
        raise VideoProcessingError(f"输入文件不存在: {input_path}")

    os.makedirs(output_dir, exist_ok=True)
    output_paths = []

    logger.info(f"提取关键帧: {input_path}")

    try:
        container = av.open(input_path)
        video_stream = container.streams.video[0]

        frame_count = 0

        for packet in container.demux(video_stream):
            # 只处理关键帧
            if packet.is_keyframe:
                for frame in packet.decode():
                    if frame.key_frame:
                        output_path = os.path.join(
                            output_dir,
                            f"keyframe_{frame_count:04d}.jpg"
                        )

                        img = frame.to_image()
                        img.save(output_path)
                        output_paths.append(output_path)
                        frame_count += 1

                        logger.debug(f"关键帧已保存: {output_path}")

                        if frame_count >= max_frames:
                            break

            if frame_count >= max_frames:
                break

        container.close()
        logger.info(f"关键帧提取完成，共 {frame_count} 帧")
        return output_paths

    except Exception as e:
        logger.error(f"提取关键帧失败: {e}")
        raise VideoProcessingError(f"提取关键帧失败: {e}")


def frame_to_base64(frame: Image.Image, format: str = "JPEG", quality: int = 85) -> str:
    """
    将 PIL Image 转换为 base64 编码

    Args:
        frame: PIL Image 对象
        format: 图片格式
        quality: 图片质量（1-100）

    Returns:
        base64 编码字符串
    """
    import base64

    buffer = io.BytesIO()
    frame.save(buffer, format=format, quality=quality)
    img_bytes = buffer.getvalue()
    img_base64 = base64.b64encode(img_bytes).decode('utf-8')

    return img_base64


def video_to_base64(
    input_path: str,
    max_size_mb: Optional[int] = None
) -> str:
    """
    将视频文件转换为 base64 编码字符串

    Args:
        input_path: 视频文件路径
        max_size_mb: 最大文件大小（MB），如果视频超过此大小则抛出异常。
                     如果为 None，则不检查文件大小。

    Returns:
        base64 编码字符串（data URL 格式: data:video/mp4;base64,{base64_string}）

    Raises:
        VideoProcessingError: 文件不存在或文件过大
    """
    import base64

    if not os.path.exists(input_path):
        raise VideoProcessingError(f"输入文件不存在: {input_path}")

    logger.debug(f"读取视频文件: {input_path}")

    # 检查文件大小
    file_size_mb = os.path.getsize(input_path) / (1024 * 1024)

    if max_size_mb is not None and file_size_mb > max_size_mb:
        raise VideoProcessingError(
            f"视频文件过大: {file_size_mb:.2f}MB > {max_size_mb}MB。"
            f"建议先压缩视频或减小时长。"
        )

    logger.info(f"视频文件大小: {file_size_mb:.2f} MB")

    try:
        with open(input_path, "rb") as f:
            video_bytes = f.read()

        # 编码为 base64
        video_base64 = base64.b64encode(video_bytes).decode('utf-8')

        logger.info(f"Base64 编码长度: {len(video_base64)} 字符")
        logger.debug(f"Base64 编码预览: {video_base64[:100]}...")

        # 返回 data URL 格式
        data_url = f"data:video/mp4;base64,{video_base64}"
        return data_url

    except Exception as e:
        logger.error(f"视频 base64 编码失败: {e}")
        raise VideoProcessingError(f"视频 base64 编码失败: {e}")


def video_to_base64_simple(
    input_path: str,
    max_size_mb: Optional[int] = None
) -> str:
    """
    将视频文件转换为 base64 编码字符串（仅返回 base64，不含 data: 前缀）

    Args:
        input_path: 视频文件路径
        max_size_mb: 最大文件大小（MB）

    Returns:
        base64 编码字符串（纯 base64，不含前缀）

    Raises:
        VideoProcessingError: 文件不存在或文件过大
    """
    import base64

    if not os.path.exists(input_path):
        raise VideoProcessingError(f"输入文件不存在: {input_path}")

    logger.debug(f"读取视频文件: {input_path}")

    # 检查文件大小
    file_size_mb = os.path.getsize(input_path) / (1024 * 1024)

    if max_size_mb is not None and file_size_mb > max_size_mb:
        raise VideoProcessingError(
            f"视频文件过大: {file_size_mb:.2f}MB > {max_size_mb}MB。"
        )

    try:
        with open(input_path, "rb") as f:
            video_bytes = f.read()

        # 编码为 base64
        video_base64 = base64.b64encode(video_bytes).decode('utf-8')

        logger.info(f"Base64 编码长度: {len(video_base64)} 字符")

        return video_base64

    except Exception as e:
        logger.error(f"视频 base64 编码失败: {e}")
        raise VideoProcessingError(f"视频 base64 编码失败: {e}")
