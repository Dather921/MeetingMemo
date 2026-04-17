# media_engine/__init__.py
"""
媒体基建层
封装音视频处理的底层操作
"""
from .video_utils import (
    get_video_duration,
    get_video_info,
    get_video_url,
    generate_hls_stream,
    convert_video
)
from .extractor import (
    separate_audio_video,
    separate_audio_video_async,
    extract_frame_at_time,
    extract_frames_at_interval,
    extract_keyframes,
    frame_to_base64,
    video_to_base64,
    video_to_base64_simple
)
from .stream_client import (
    RTSPClient,
    StreamSnapshot,
    MultiStreamClient
)

__all__ = [
    # video_utils
    "get_video_duration",
    "get_video_info",
    "get_video_url",
    "generate_hls_stream",
    "convert_video",
    # extractor
    "separate_audio_video",
    "separate_audio_video_async",
    "extract_frame_at_time",
    "extract_frames_at_interval",
    "extract_keyframes",
    "frame_to_base64",
    "video_to_base64",
    "video_to_base64_simple",
    # stream_client
    "RTSPClient",
    "StreamSnapshot",
    "MultiStreamClient",
]
