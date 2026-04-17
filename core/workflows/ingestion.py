# core/workflows/ingestion.py
"""
视频摄入工作流（重构版）
从 analysis_graph.py 迁移并优化：
1. 使用 PyAV 替代 FFmpeg
2. 集成 VLLM API 进行视频分析
3. 支持 ASR 服务器进行音频转录
4. 实现并发调用 VLM API
5. 完整的 Celery 集成
"""
import os
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

import time
import json
import datetime
import asyncio
import threading
import base64
import mimetypes
from typing import TypedDict, List, Any, Dict, Optional, Annotated, NotRequired
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import operator

import av
import requests
import numpy as np

from langgraph.graph import StateGraph, START, END
from langgraph.types import Send
from common.logger import get_logger
from common.config import settings

# 导入向量存储
from langchain_chroma import Chroma

# 导入视频处理工具
from media_engine.video_utils import get_video_duration

logger = get_logger(__name__)

# =============================================================================
# 全局模型初始化
# =============================================================================

# 向量数据库（延迟初始化）
vector_store = None

# 并发控制：限制同时进行的VLM调用数量（避免超时）
MAX_CONCURRENT_VLM_CALLS = 10  # 最多同时10个VLM调用
vlm_semaphore = None  # 延迟初始化

# VLLM API 配置（从 settings 获取）
VLLM_API_URL = settings.VLM_API_BASE

# 配置标志
USE_AUDIO_NODE = True  # ✅ 音频节点已启用
USE_PARALLEL_VLM = True  # 启用并发 VLM 调用
MAX_CONCURRENT_VLM = 10  # 最大并发数


# =============================================================================
# 辅助函数
# =============================================================================

def write_log(message: str) -> None:
    """写入日志：包含当前时间、线程号和自定义消息"""
    current_time = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    thread_id = threading.current_thread().ident
    log_line = f"[{current_time}] [Thread-{thread_id}] {message}\n"
    with open("app.log", "a", encoding="utf-8") as f:
        f.write(log_line)


def _get_empty_summary_structure() -> dict:
    """
    返回空的结构化总结结构

    用于 JSON 解析失败时的兜底方案
    """
    return {
        "meeting_topic": "",
        "summary": "",
        "key_discussions": [],
        "timeline": [],
        "discussion_results": {
            "agreed": [],
            "not_agreed": [],
            "action_items": []
        },
        "unexpected_events": []
    }


def construct_video_url(video_path: str, static_base_url: str = "") -> str:
    """
    将本地视频路径转换为 HTTP URL

    Args:
        video_path: 本地视频文件路径
        static_base_url: 静态服务器地址

    Returns:
        视频的 HTTP URL

    Examples:
        >>> construct_video_url("/data/video_storage/test.mp4")
        "http://your-server:5000/video_storage/test.mp4"
    """
    if video_path.startswith("/"):
        relative_path = video_path.lstrip("/")
        return f"{static_base_url}/{relative_path}"
    else:
        return f"{static_base_url}/{video_path.lstrip('/')}"


# =============================================================================
# LangGraph 状态定义
# =============================================================================

class VideoAnalysisState(TypedDict):
    """视频分析状态定义（支持 Send 机制和多摄像头并发）"""
    # ========== 初始输入 ==========
    meeting_id: str  # 会议 ID
    video_paths: List[str]  # 多个摄像头的完整视频路径
    task: Dict[str, Any]  # 任务信息
    max_slices: NotRequired[int]  # 最大处理时间片数量（可选，用于测试）

    # ========== 视角选择结果 ==========
    ppt_camera: str  # 最佳 PPT 视角（如 "camera_1"）
    all_camera: str  # 最佳全员视角（如 "camera_2"）
    camera_selection_done: bool  # 是否已完成视角选择

    # ========== 分段后的数据 ==========
    audio_path: str  # 完整音频路径（从第一个视频提取）
    time_slices: List[Dict[str, Any]]  # 所有时间片（每个时间片包含多摄像头视频片段）

    # ========== Send 传递的单个时间片数据 ==========
    current_slice: Dict[str, Any]  # 当前处理的时间片
    slice_result: Dict[str, Any]  # 单个时间片的处理结果
    # 重要：使用 Annotated 和 operator.add 作为 reducer，自动累积所有 Send 分支的结果
    slice_results: Annotated[List[Dict[str, Any]], operator.add]  # 所有时间片的结果列表（自动累积）

    # ========== 聚合的最终结果 ==========
    final_summaries: List[List[str]]  # [time_index][camera_index]
    final_analyses: List[List[Dict]]  # [time_index][camera_index]

    # ========== 兼容旧格式的字段 ==========
    transcription: str  # 语音识别结果（旧格式）
    transcription_segments: List[Dict[str, Any]]  # 结构化的说话人片段列表
    visual_summary: str  # 视频大模型总结（旧格式）
    visual_analysis: Dict[str, Any]  # 解析后的视觉分析 JSON
    face_info: List[Any]  # 人脸信息
    final_summary: str  # 融合后的最终总结


# =============================================================================
# PyAV 视频处理工具
# =============================================================================

def extract_video_segment_pyav(
    source_path: str,
    output_path: str,
    start_time: float,
    duration: float,
    include_audio: bool = False  # 默认不包含音频
) -> bool:
    """
    使用 FFmpeg 提取视频片段（使用 -c copy 直接复制流，不重新编码）

    性能: 30秒视频 ~0.2秒提取（FFmpeg -c copy vs PyAV 重新编码 ~20秒）

    Args:
        source_path: 源视频路径
        output_path: 输出视频路径
        start_time: 开始时间（秒）
        duration: 持续时间（秒）
        include_audio: 是否包含音频流（默认 False，因为完整音频已单独提取）

    Returns:
        是否成功
    """
    try:
        logger.info(f"使用 FFmpeg 提取视频片段: {start_time}s - {start_time + duration}s")

        import subprocess

        # FFmpeg 命令：使用 -c copy 直接复制流，不重新编码
        cmd = [
            "ffmpeg",
            "-ss", str(start_time),      # 开始时间
            "-i", source_path,            # 输入文件
            "-t", str(duration),          # 持续时间
            "-c:v", "copy",               # 视频流直接复制（不重新编码）
        ]

        # 根据参数决定是否包含音频
        if include_audio:
            cmd.extend(["-c:a", "copy"])  # 包含音频流
        else:
            cmd.append("-an")              # 禁用音频录制

        # 添加输出文件
        cmd.extend(["-y", output_path])

        # 执行命令
        result = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            check=True
        )

        logger.info(f"视频片段已保存到: {output_path}")
        return True

    except subprocess.CalledProcessError as e:
        logger.error(f"FFmpeg 提取失败: {e.stderr.decode() if e.stderr else str(e)}")
        return False
    except Exception as e:
        logger.error(f"提取视频片段失败: {e}")
        return False


def extract_audio_pyav(
    source_path: str,
    output_path: str,
    start_time: float,
    duration: float
) -> bool:
    """
    使用 PyAV 提取音频

    Args:
        source_path: 源视频路径
        output_path: 输出音频路径 (WAV)
        start_time: 开始时间（秒）
        duration: 持续时间（秒）

    Returns:
        是否成功
    """
    try:
        logger.info(f"使用 PyAV 提取音频: {start_time}s - {start_time + duration}s")

        input_container = av.open(source_path)
        output_container = av.open(output_path, 'w')

        # 获取音频流（如果有）
        if not input_container.streams.audio:
            logger.warning("视频中没有音频流")
            input_container.close()
            output_container.close()
            return False

        input_stream = input_container.streams.audio[0]

        # 配置输出音频流：16kHz, 单声道, PCM 16-bit
        output_stream = output_container.add_stream(
            'pcm_s16le',
            rate=16000,
            layout='mono'
        )

        # 计算目标时间范围
        start_pts = int(start_time * input_stream.time_base.denominator / input_stream.time_base.numerator)
        duration_pts = int(duration * input_stream.time_base.denominator / input_stream.time_base.numerator)
        end_pts = start_pts + duration_pts

        # 帧处理
        for frame in input_container.decode(input_stream):
            if frame.pts < start_pts:
                continue
            if frame.pts >= end_pts:
                break

            # 编码并写入
            for packet in output_stream.encode(frame):
                output_container.mux(packet)

        # 刷新编码器
        for packet in output_stream.encode():
            output_container.mux(packet)

        # 关闭容器
        input_container.close()
        output_container.close()

        logger.info(f"音频已提取到: {output_path}")
        return True

    except Exception as e:
        logger.error(f"PyAV 提取音频失败: {e}")
        return False


def extract_audio_from_video(video_path: str) -> str:
    """
    从视频中提取完整音频（用于会议归档）

    Args:
        video_path: 视频文件路径

    Returns:
        提取的音频文件路径 (WAV)

    Raises:
        Exception: 提取失败
    """
    try:
        logger.info(f"提取完整音频: {video_path}")

        # 生成输出文件路径
        import hashlib
        video_hash = hashlib.md5(video_path.encode()).hexdigest()[:8]
        timestamp_str = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        audio_output_path = os.path.join(settings.VIDEO_STORAGE_DIR, "tmp", f"audio_{timestamp_str}_{video_hash}.wav")

        # 确保目录存在
        os.makedirs(os.path.dirname(audio_output_path), exist_ok=True)

        # 打开视频文件
        input_container = av.open(video_path)

        # 检查是否有音频流
        if not input_container.streams.audio:
            logger.warning(f"视频 {video_path} 中没有音频流")
            input_container.close()
            return ""

        input_stream = input_container.streams.audio[0]

        # 创建输出文件
        output_container = av.open(audio_output_path, 'w')

        # 配置输出音频流：16kHz, 单声道, PCM 16-bit
        output_stream = output_container.add_stream(
            'pcm_s16le',
            rate=16000,
            layout='mono'
        )

        # 提取所有音频帧
        for frame in input_container.decode(input_stream):
            # 编码并写入
            for packet in output_stream.encode(frame):
                output_container.mux(packet)

        # 刷新编码器
        for packet in output_stream.encode():
            output_container.mux(packet)

        # 关闭容器
        input_container.close()
        output_container.close()

        logger.info(f"✅ 完整音频已提取: {audio_output_path}")
        return audio_output_path

    except Exception as e:
        logger.error(f"提取完整音频失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        raise


# =============================================================================
# VLLM 并发调用工具
# =============================================================================

async def call_vllm_api_async(
    video_path: str,
    prompt: str,
    semaphore: asyncio.Semaphore
) -> str:
    """
    异步调用 VLLM API

    Args:
        video_path: 视频文件路径
        prompt: 提示词
        semaphore: 并发控制信号量

    Returns:
        分析结果
    """
    async with semaphore:
        try:
            logger.info(f"开始分析视频: {video_path}")
            logger.debug(f"VLLM_API_URL: {VLLM_API_URL}, 类型: {type(VLLM_API_URL)}")

            # 构造视频 URL（使用 HTTP 静态服务器）
            video_url = construct_video_url(video_path)
            logger.info(f"视频 URL: {video_url}")

            # 构造消息
            messages = [
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "video_url",
                            "video_url": {"url": video_url}
                        },
                        {
                            "type": "text",
                            "text": prompt
                        },
                    ],
                }
            ]

            # 构造请求
            payload = {
                "messages": messages,
                "max_tokens": 8192,
                "temperature": 0.8
            }

            headers = {"Content-Type": "application/json"}

            # 异步发送请求
            import aiohttp
            timeout = aiohttp.ClientTimeout(total=300)
            async with aiohttp.ClientSession() as session:
                async with session.post(
                    VLLM_API_URL,
                    headers=headers,
                    json=payload,
                    timeout=timeout
                ) as response:
                    response.raise_for_status()
                    result = await response.json()
                    visual_summary = result['choices'][0]['message']['content']

            logger.info(f"视频分析完成: {video_path}, 结果长度: {len(visual_summary)}")
            return visual_summary

        except Exception as e:
            logger.error(f"VLLM API 调用失败: {video_path}, 错误: {e}")
            logger.error(f"错误类型: {type(e).__name__}")
            import traceback
            logger.error(f"完整堆栈:\n{traceback.format_exc()}")
            return f"分析失败: {str(e)}"


async def batch_analyze_videos_parallel(
    video_paths: List[str],
    prompt: str,
    max_concurrent: int = 10
) -> List[str]:
    """
    并发分析多个视频

    Args:
        video_paths: 视频路径列表
        prompt: 提示词
        max_concurrent: 最大并发数

    Returns:
        分析结果列表
    """
    logger.info(f"开始并发分析 {len(video_paths)} 个视频，并发数: {max_concurrent}")

    # 创建信号量控制并发
    semaphore = asyncio.Semaphore(max_concurrent)

    # 创建所有任务
    tasks = [
        call_vllm_api_async(video_path, prompt, semaphore)
        for video_path in video_paths
    ]

    # 并发执行
    results = await asyncio.gather(*tasks)

    logger.info(f"并发分析完成，共处理 {len(results)} 个视频")
    return results


# =============================================================================
# LangGraph 节点定义
# =============================================================================

async def separate_media(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 分离视频（使用 PyAV）
    从视频中提取音频并生成视频片段
    """
    logger.info("--- 节点: [分离视频] ---")

    # 从 state 中获取更详细的任务信息
    task_info = state.get("task", {})
    if not task_info:
        error_msg = "错误: 任务信息为空，无法处理视频分离"
        logger.error(error_msg)
        write_log(error_msg)
        return {"error": error_msg}

    source_video_path = task_info.get("video_path")
    start_time = task_info.get("start_time", 0.0)
    duration = task_info.get("duration", 10.0)

    logger.info(f"输入: 从 '{source_video_path}' 的 {start_time}s 开始，截取 {duration}s")

    # 创建临时文件
    timestamp_str = datetime.datetime.now().strftime("%Y%m%d-%H%M%S")
    temp_segment_path = os.path.join(settings.VIDEO_STORAGE_DIR, "tmp", f"{timestamp_str}.mp4")
    audio_output_path = temp_segment_path + ".wav"

    # 确保目录存在
    os.makedirs(os.path.dirname(temp_segment_path), exist_ok=True)

    # 使用 PyAV 提取视频（需要包含音频）
    video_success = extract_video_segment_pyav(
        source_video_path,
        temp_segment_path,
        start_time,
        duration,
        include_audio=True  # 需要音频，用于后续分析
    )

    if not video_success:
        error_msg = "PyAV 视频截取失败"
        logger.error(error_msg)
        return {"error": error_msg}

    # 提取音频
    audio_success = extract_audio_pyav(
        source_video_path,
        audio_output_path,
        start_time,
        duration
    )

    if not audio_success:
        logger.warning("音频提取失败，但继续处理视频")

    return {
        "audio_path": audio_output_path if audio_success else "",
        "video_segment_path": temp_segment_path
    }


async def transcribe_audio(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 转录音频（使用离线 ASR HTTP 服务）

    集成带说话人识别的离线语音识别服务
    返回结构化的 ASR 结果用于向量存储
    """
    logger.info("--- 节点: [转录音频] ---")

    if not USE_AUDIO_NODE:
        logger.info("音频节点已禁用")
        return {
            "transcription": "",
            "transcription_segments": []
        }

    audio_path = state.get("audio_path")
    if not audio_path or not os.path.exists(audio_path):
        logger.warning(f"音频文件不存在: {audio_path}")
        return {
            "transcription": "",
            "transcription_segments": []
        }

    try:
        logger.info(f"开始转录音频: {audio_path}")

        # 导入离线 ASR 客户端
        from offline_asr_service.client_async import OfflineASRAsyncClient

        # 创建客户端（从配置读取）
        client = OfflineASRAsyncClient(base_url=settings.OFFLINE_ASR_API_BASE)

        # 健康检查（同步方法，用 asyncio.to_thread 包装）
        def check_health():
            return client.health()

        is_healthy = await asyncio.to_thread(check_health)
        if not is_healthy:
            logger.error("ASR 服务未启动")
            return {
                "transcription": "",
                "transcription_segments": []
            }

        # 执行转录（同步方法，用 asyncio.to_thread 包装）
        def do_transcribe():
            return client.transcribe(audio_path, wait=True)

        logger.info("正在执行离线 ASR（说话人分离 + 语音识别）...")
        results = await asyncio.to_thread(do_transcribe)

        logger.info(f"✅ 转录完成！识别到 {len(results)} 个片段")

        # 保留旧格式：拼接的文本（用于兼容性和日志）
        lines = []
        for r in results:
            speaker = r['speaker']
            start = r['start']
            end = r['end']
            text = r['text']
            lines.append(f"[{speaker}] ({start:.1f}s-{end:.1f}s): {text}")

        transcription = "\n".join(lines)

        logger.info(f"转录文本预览（前 200 字）:")
        logger.info(f"{transcription[:200]}...")

        # 返回新旧两种格式
        return {
            "transcription": transcription,  # 旧格式：拼接的文本
            "transcription_segments": results  # 新格式：结构化数据
        }

    except Exception as e:
        error_msg = f"音频转录失败: {e}"
        logger.error(error_msg)
        import traceback
        logger.error(traceback.format_exc())
        return {
            "transcription": "",
            "transcription_segments": []
        }


async def analyze_vision(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 视觉分析（使用 VLLM API）

    返回解析后的 VLM JSON 用于向量存储
    """
    logger.info("--- 节点: [视觉分析 (VLLM)] ---")

    video_segment_path = state.get("video_segment_path")
    if not video_segment_path or not os.path.exists(video_segment_path):
        logger.warning(f"视频片段文件不存在: {video_segment_path}")
        return {
            "visual_summary": "",
            "visual_analysis": {},
            "face_info": []
        }

    try:
        logger.info(f"准备调用 VLLM 服务分析视频: {video_segment_path}")

        # 导入 video_transcription_prompt
        from core.prompts import VIDEO_TRANSCRIPTION_PROMPT

        # 构造视频 URL（使用 HTTP 静态服务器）
        video_url = construct_video_url(video_segment_path)
        logger.info(f"视频 URL: {video_url}")

        # 构造消息
        messages = [
            {
                "role": "user",
                "content": [
                    {
                        "type": "video_url",
                        "video_url": {"url": video_url}
                    },
                    {
                        "type": "text",
                        "text": VIDEO_TRANSCRIPTION_PROMPT
                    },
                ],
            }
        ]

        # 构造请求
        payload = {
            "messages": messages,
            "max_tokens": 8192,
            "temperature": 0.8
        }

        headers = {"Content-Type": "application/json"}

        # 使用 aiohttp 发送请求到 VLLM 服务
        import aiohttp
        timeout = aiohttp.ClientTimeout(total=300)
        async with aiohttp.ClientSession() as session:
            async with session.post(VLLM_API_URL, headers=headers, json=payload, timeout=timeout) as response:
                response.raise_for_status()
                result = await response.json()

        # 解析结果
        visual_summary_raw = result['choices'][0]['message']['content']
        logger.info(f"视频分析完成，结果长度: {len(visual_summary_raw)} 字符")

        # 解析 VLM 返回的 JSON（去除 Markdown 代码块标记）
        visual_analysis = {}
        try:
            # 去除可能的 Markdown 代码块标记
            json_str = visual_summary_raw.strip()
            if json_str.startswith("```json"):
                json_str = json_str[7:]  # 去掉 ```json
            elif json_str.startswith("```"):
                json_str = json_str[3:]  # 去掉 ```
            if json_str.endswith("```"):
                json_str = json_str[:-3]  # 去掉结尾的 ```

            json_str = json_str.strip()

            # 解析 JSON
            import json
            visual_analysis = json.loads(json_str)

            logger.info(f"✅ 解析 VLM JSON 成功")
            logger.info(f"   - summary: {visual_analysis.get('summary', 'N/A')[:80]}...")
            logger.info(f"   - entities: {len(visual_analysis.get('entities', []))} 个")
            logger.info(f"   - events: {len(visual_analysis.get('events', []))} 个")

        except Exception as e:
            logger.warning(f"⚠️  解析 VLM JSON 失败: {e}")
            logger.warning(f"   原始内容: {visual_summary_raw[:200]}...")
            # 解析失败时，用原始内容作为 summary
            visual_analysis = {
                "summary": visual_summary_raw,
                "entities": [],
                "events": []
            }

        # 小视觉模型占位符
        face_info = []

        # 清理临时文件
        try:
            os.remove(video_segment_path)
        except:
            pass

        # 返回新旧两种格式
        return {
            "visual_summary": visual_summary_raw,  # 旧格式：原始字符串
            "visual_analysis": visual_analysis,   # 新格式：解析后的 JSON
            "face_info": face_info
        }

    except Exception as e:
        error_msg = f"调用 VLLM 服务分析视频时出错: {str(e)}"
        logger.error(error_msg)
        import traceback
        logger.error(traceback.format_exc())
        return {
            "visual_summary": "",
            "visual_analysis": {},
            "face_info": []
        }


def real_time_vision_analysis(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 实时视觉分析（占位符）
    """
    logger.info("--- 节点: [实时视觉分析 (小模型)] ---")
    # 占位符实现
    return {"visual_summary": ""}


async def synthesize_summary(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 综合总结
    融合音频转录和视觉分析结果
    """
    logger.info("--- 节点: [综合总结] ---")

    transcription = state.get("transcription", "")
    visual_summary = state.get("visual_summary", "")

    if not transcription and not visual_summary:
        return {"final_summary": "无分析结果"}

    # 构建综合总结
    if transcription and visual_summary:
        final_summary = f"视觉分析:\n{visual_summary}\n\n音频转录:\n{transcription}"
    elif visual_summary:
        final_summary = f"视觉分析:\n{visual_summary}"
    else:
        final_summary = f"音频转录:\n{transcription}"

    logger.info(f"综合总结完成")
    return {"final_summary": final_summary}


async def encode_and_store(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 编码并存储（混合存储方案）

    存储策略:
    1. 视觉分析: 1 个视频片段 = 1 个文档
    2. 音频转录: 每个 speaker segment = 1 个文档
    """
    logger.info("--- 节点: [编码并存储] ---")

    task_info = state.get("task", {})
    transcription_segments = state.get("transcription_segments", [])
    visual_analysis = state.get("visual_analysis", {})

    total_stored = 0

    if not transcription_segments and not visual_analysis:
        logger.warning("没有可存储的内容")
        return {}

    try:
        # 延迟初始化向量数据库
        global vector_store
        if vector_store is None:
            from services.embedding_client import get_embedding_model
            embedding_model = get_embedding_model()
            vector_store = Chroma(
                collection_name="video_analysis",
                embedding_function=embedding_model,
                persist_directory="./chroma_db"
            )

        # 基础元数据（所有文档共享）
        base_metadata = {
            "video_path": task_info.get("video_path", ""),
            "camera_id": task_info.get("camera_id", "unknown"),
            "camera_group": task_info.get("camera_group", "unknown"),
            "absolute_start_time": task_info.get("absolute_start_timestamp", time.time()),
            "meeting_id": task_info.get("meeting_id", "unknown")
        }

        # ============================================================
        # 1. 存储视觉分析（1 个文档）
        # ============================================================
        if visual_analysis:
            logger.info("存储视觉分析...")

            # 提取关键信息到 metadata
            entities = visual_analysis.get("entities", [])
            events = visual_analysis.get("events", [])

            # 提取人物数量
            persons_count = sum(1 for e in entities if e.get("type", "").startswith("person"))

            # 提取关键物体
            objects = []
            for entity in entities:
                entity_type = entity.get("type", "")
                if entity_type.startswith("object"):
                    name = entity.get("description", "").split("，")[0]  # 取描述的前半部分
                    objects.append(name)

            # 提取活动类型
            activities = []
            for event in events[:10]:  # 最多取 10 个事件
                # 提取动词（简单处理：取第一个动词）
                activity = event.split("在")[0] if "在" in event else event
                if len(activity) < 20:  # 过滤过长的
                    activities.append(activity)

            # 准备视觉分析元数据
            visual_metadata = {
                **base_metadata,
                "analysis_type": "visual_analysis",
                "start_time": task_info.get("start_time", 0.0),
                "end_time": task_info.get("start_time", 0.0) + task_info.get("duration", 0.0),
                "duration": task_info.get("duration", 0.0),
                "entities_count": len(entities),
                "persons_count": persons_count,
                "objects": ", ".join(objects[:10]) if objects else "",  # 转换为字符串
                "activities": ", ".join(list(set(activities))[:10]) if activities else ""  # 转换为字符串
            }

            # 存储
            summary_text = visual_analysis.get("summary", "")
            vector_store.add_texts(
                texts=[summary_text],
                metadatas=[visual_metadata]
            )

            logger.info(f"  ✅ 已存储 1 个视觉分析文档")
            logger.info(f"     - 人数: {persons_count}")
            logger.info(f"     - 物体: {', '.join(objects[:5])}")
            logger.info(f"     - 活动: {', '.join(activities[:3])}")
            total_stored += 1

        # ============================================================
        # 2. 存储音频转录（多个文档）
        # ============================================================
        if transcription_segments:
            logger.info(f"存储音频转录 ({len(transcription_segments)} 个片段)...")

            texts_to_store = []
            metadatas_to_store = []

            for segment in transcription_segments:
                speaker = segment.get("speaker", "UNKNOWN")
                start = segment.get("start", 0.0)
                end = segment.get("end", 0.0)
                text = segment.get("text", "").strip()

                if not text:
                    continue

                # 准备转录元数据
                transcription_metadata = {
                    **base_metadata,
                    "analysis_type": "transcription",
                    "speaker": speaker,
                    "start_time": start,
                    "end_time": end,
                    "duration": end - start
                }

                texts_to_store.append(text)
                metadatas_to_store.append(transcription_metadata)

            # 批量存储
            if texts_to_store:
                vector_store.add_texts(
                    texts=texts_to_store,
                    metadatas=metadatas_to_store
                )

                logger.info(f"  ✅ 已存储 {len(texts_to_store)} 个转录文档")

                # 统计说话人
                speakers = set()
                for meta in metadatas_to_store:
                    speakers.add(meta["speaker"])
                logger.info(f"     - 说话人: {', '.join(sorted(speakers))}")

                total_stored += len(texts_to_store)

        logger.info(f"✅ 向量存储完成！共存储 {total_stored} 个文档")
        return {}

    except Exception as e:
        error_msg = f"向量存储失败: {e}"
        logger.error(error_msg)
        import traceback
        logger.error(traceback.format_exc())
        return {}


# =============================================================================
# 新节点: 视角选择
# =============================================================================

def extract_first_frame(video_path: str) -> Optional[bytes]:
    """
    提取视频的第1帧（用于视角选择）

    Args:
        video_path: 视频文件路径

    Returns:
        JPEG 格式的图片字节数据，如果失败返回 None
    """
    try:
        import av
        from io import BytesIO

        # 打开视频文件
        container = av.open(video_path)
        video_stream = container.streams.video[0]

        # 解码第1帧
        frame_count = 0
        for frame in container.decode(video_stream):
            if frame_count == 0:  # 第1帧
                # 转换为 JPEG 格式
                img_bytes = BytesIO()
                frame.to_image().save(img_bytes, format='JPEG')
                container.close()
                return img_bytes.getvalue()
            frame_count += 1

        container.close()
        return None

    except Exception as e:
        logger.error(f"提取第1帧失败: {video_path}, 错误: {e}")
        return None


async def select_cameras(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 选择最佳视角

    功能:
    1. 提取所有视频的第1帧
    2. 调用 VLM（多模态）选择 PPT 视角和全员视角
    3. 保存结果到 state

    返回:
        更新后的 state 字段
    """
    logger.info("--- 节点: [选择最佳视角] ---")

    from core.prompts import CAMERA_SELECTION_PROMPT, parse_camera_selection_response
    import base64
    import json

    video_paths = state.get("video_paths", [])
    meeting_id = state.get("meeting_id", "unknown")

    if not video_paths:
        logger.error("没有视频路径，无法选择视角")
        return {
            "ppt_camera": "camera_1",
            "all_camera": "camera_1",
            "camera_selection_done": True
        }

    logger.info(f"开始为 {len(video_paths)} 个摄像头选择最佳视角...")

    # 1. 提取所有视频的第1帧
    frames_data = []
    for i, video_path in enumerate(video_paths, 1):
        frame_bytes = extract_first_frame(video_path)
        if frame_bytes:
            frames_data.append({
                "camera_id": f"camera_{i}",
                "image": frame_bytes,
                "video_path": video_path
            })
            logger.info(f"  ✅ 提取 camera_{i} 的第1帧成功")
        else:
            logger.warning(f"  ⚠️  提取 camera_{i} 的第1帧失败")

    if not frames_data:
        logger.error("没有成功提取任何帧，使用默认视角")
        return {
            "ppt_camera": "camera_1",
            "all_camera": f"camera_{min(len(video_paths), 2)}",
            "camera_selection_done": True
        }

    # 2. 调用 VLM 选择视角
    try:
        import requests

        # 构建多模态消息
        content = [
            {
                "type": "text",
                "text": CAMERA_SELECTION_PROMPT.format(num_cameras=len(frames_data))
            }
        ]

        # 添加所有图片
        for frame_data in frames_data:
            base64_image = base64.b64encode(frame_data["image"]).decode('utf-8')
            content.append({
                "type": "image_url",
                "image_url": {"url": f"data:image/jpeg;base64,{base64_image}"}
            })

        messages = [{"role": "user", "content": content}]

        # 直接调用 VLM API
        vlm_api_url = settings.VLM_API_BASE
        payload = {
            "messages": messages,
            "max_tokens": 8192,
            "temperature": 0.3,
            # 禁用思考模式以提高响应速度
            "chat_template_kwargs": {"enable_thinking": False}
        }

        logger.info("正在调用 VLM 选择视角...")
        logger.info(f"API URL: {vlm_api_url}")

        response = requests.post(vlm_api_url, json=payload, timeout=60)
        response.raise_for_status()
        result = response.json()

        # 提取 content
        if "choices" in result and len(result["choices"]) > 0:
            content_text = result["choices"][0]["message"]["content"]

            # 如果 content 为 None，检查 reasoning 字段（Qwen 特殊行为）
            if content_text is None:
                reasoning = result["choices"][0]["message"].get("reasoning", "")
                if reasoning:
                    content_text = reasoning
                else:
                    raise ValueError("VLM 返回的 content 和 reasoning 都为空")
        else:
            raise ValueError(f"VLM 响应格式错误: {result}")

        logger.info(f"VLM 响应: {content_text[:500]}...")

        # 3. 解析结果
        selection = parse_camera_selection_response(content_text)

        # 调试：打印解析结果
        logger.info(f"解析结果: {selection}")

        ppt_camera = selection.get("ppt_camera", "camera_1")
        all_camera = selection.get("all_camera", "camera_1")

        logger.info(f"✅ 视角选择完成:")
        logger.info(f"  - PPT 视角: {ppt_camera}")
        logger.info(f"  - 全员视角: {all_camera}")

        return {
            "ppt_camera": ppt_camera,
            "all_camera": all_camera,
            "camera_selection_done": True
        }

    except Exception as e:
        logger.error(f"视角选择失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        logger.warning("使用默认视角: camera_1")

        # Fallback: 使用默认视角
        return {
            "ppt_camera": "camera_1",
            "all_camera": f"camera_{min(len(video_paths), 2)}",
            "camera_selection_done": True
        }


# =============================================================================
# 新节点: Send 机制 + 多摄像头并发
# =============================================================================

async def separate_media_with_slices(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 分离音视频 + 生成分段时间片（支持多摄像头）

    功能:
    1. 提取完整音频（从第一个视频）
    2. 对每个摄像头视频进行分段（30秒一段）
    3. 生成时间片列表，每个时间片包含多个摄像头的视频片段
    """
    logger.info("--- 节点: [分离音视频 + 生成分段时间片] ---")

    video_paths = state.get("video_paths", [])
    meeting_id = state.get("meeting_id", "unknown")

    if not video_paths:
        logger.error("没有提供视频路径")
        raise ValueError("video_paths 不能为空")

    logger.info(f"处理会议 {meeting_id}，摄像头数量: {len(video_paths)}")

    # 检查是否限制时间片数量（用于测试）
    max_slices = state.get("max_slices")
    if max_slices:
        logger.info(f"⚠️  测试模式：只处理前 {max_slices} 个时间片")

    try:
        # 1. 提取完整音频（从PPT视角视频，通常音频最清晰）
        # 使用最后一个视频（meeting_ppt.mp4）的音频进行ASR
        logger.info("提取完整音频...")
        logger.info(f"使用 {video_paths[-1]} 的音频进行ASR（PPT视角，音频质量最佳）")
        audio_path = extract_audio_from_video(video_paths[-1])
        logger.info(f"✅ 音频提取完成: {audio_path}")

        # 2. 配置分段参数
        SEGMENT_DURATION = 30  # 30 秒一段

        # 3. 获取视频时长（从PPT视角视频）
        total_duration = get_video_duration(video_paths[-1])
        logger.info(f"视频总时长: {total_duration:.1f} 秒")

        num_slices = int(total_duration // SEGMENT_DURATION)

        # 如果设置了 max_slices，则只处理前 max_slices 个时间片
        if max_slices:
            num_slices = min(num_slices, max_slices)

        logger.info(f"将分成 {num_slices} 个时间片（每片 {SEGMENT_DURATION} 秒）")

        # 4. 创建临时目录存放分段视频（放在 video_storage/tmp/ 以便静态服务器访问）
        # 使用固定的绝对路径，避免依赖 PWD 环境变量
        temp_base_dir = os.path.join(settings.VIDEO_STORAGE_DIR, "tmp")
        os.makedirs(temp_base_dir, exist_ok=True)

        import tempfile
        import uuid
        unique_id = str(uuid.uuid4())[:8]
        temp_dir = os.path.join(temp_base_dir, f"meeting_{meeting_id}_{unique_id}")
        os.makedirs(temp_dir, exist_ok=True)
        logger.info(f"创建临时目录: {temp_dir}")

        # 5. 为每个时间段生成多摄像头视频片段
        time_slices = []

        for i in range(num_slices):
            start_time = i * SEGMENT_DURATION
            end_time = start_time + SEGMENT_DURATION

            logger.info(f"生成时间片 {i+1}/{num_slices} ({start_time:.1f}s-{end_time:.1f}s)")

            # 提取该时间段的所有摄像头视频片段
            slice_paths = []
            camera_ids = []

            for video_idx, video_path in enumerate(video_paths):
                # 生成摄像头 ID
                camera_id = f"camera{video_idx + 1}"
                camera_ids.append(camera_id)

                # 生成分段视频路径
                slice_filename = f"{camera_id}_slice_{i}.mp4"
                slice_path = os.path.join(temp_dir, slice_filename)

                # 提取视频片段（不包含音频，因为完整音频已单独提取）
                logger.info(f"  提取 {camera_id} 片段...")
                success = extract_video_segment_pyav(
                    source_path=video_path,
                    output_path=slice_path,
                    start_time=start_time,
                    duration=end_time - start_time,
                    include_audio=False  # 不需要音频，完整音频已单独提取
                )

                if success and os.path.exists(slice_path):
                    slice_paths.append(slice_path)
                    logger.info(f"    ✅ {slice_path}")
                else:
                    logger.warning(f"    ❌ 提取失败: {slice_path}")

            # 创建时间片数据
            time_slice = {
                "time_index": i,
                "start_time": start_time,
                "end_time": end_time,
                "video_paths": slice_paths,
                "camera_ids": camera_ids,
                "temp_dir": temp_dir
            }

            time_slices.append(time_slice)

        logger.info(f"✅ 共生成 {len(time_slices)} 个时间片")

        return {
            "audio_path": audio_path,
            "time_slices": time_slices,
            "slice_results": [],
            "final_summaries": [],
            "final_analyses": []
        }

    except Exception as e:
        error_msg = f"分离音视频失败: {e}"
        logger.error(error_msg)
        import traceback
        logger.error(traceback.format_exc())
        raise


def route_slices(state: VideoAnalysisState) -> List[Send]:
    """
    路由函数: 为每个时间片创建 Send 对象

    这是 conditional_edges 的路由函数，返回 List[Send]
    实现 map-reduce 模式的 map 阶段
    """
    logger.info("--- 路由: [分发时间片] ---")

    time_slices = state.get("time_slices", [])
    meeting_id = state.get("meeting_id", "unknown")
    audio_path = state.get("audio_path", "")

    logger.info(f"开始分发 {len(time_slices)} 个时间片")

    # 为每个时间片创建 Send 对象
    sends = []
    # 获取选定的视角（从 state 中获取）
    ppt_camera = state.get("ppt_camera", "camera_1")
    all_camera = state.get("all_camera", "camera_1")

    logger.info(f"视角选择: PPT={ppt_camera}, 全员={all_camera}")

    for slice_data in time_slices:
        sends.append(
            Send(
                "analyze_vision_batch",  # 发送到哪个节点
                {
                    "current_slice": slice_data,
                    "meeting_id": meeting_id,
                    "audio_path": audio_path,
                    "ppt_camera": ppt_camera,  # 传递 PPT 视角
                    "all_camera": all_camera,    # 传递全员视角
                    "task": state.get("task", {})
                }
            )
        )

    logger.info(f"✅ 已创建 {len(sends)} 个 Send 对象")
    return sends


async def analyze_vision_batch(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 批处理视觉分析（新方案：只分析选定的两个视角）

    处理单个时间片的两个选定视角：
    1. PPT 视角：使用 PPT_ANALYSIS_PROMPT 分析 PPT 内容
    2. 全员视角：使用 ANOMALY_DETECTION_PROMPT 检测异常

    不再分析所有视角，只分析最必要的两个视角
    """
    logger.info("--- 节点: [视觉分析（新方案：双视角分析）] ---")

    from core.prompts import PPT_ANALYSIS_PROMPT, ANOMALY_DETECTION_PROMPT

    current_slice = state.get("current_slice", {})
    video_paths = current_slice.get("video_paths", [])

    # 获取选定的视角
    ppt_camera = state.get("ppt_camera", "camera_1")
    all_camera = state.get("all_camera", "camera_2")

    time_index = current_slice.get("time_index", 0)
    start_time = current_slice.get("start_time", 0.0)
    end_time = current_slice.get("end_time", 0.0)

    logger.info(f"处理时间片 {time_index} ({start_time:.1f}s-{end_time:.1f}s)")
    logger.info(f"选定视角: PPT={ppt_camera}, 全员={all_camera}")

    if not video_paths:
        logger.warning("没有视频路径，跳过")
        return {"slice_results": []}

    try:
        import aiohttp

        # 全局信号量初始化
        global vlm_semaphore
        if vlm_semaphore is None:
            vlm_semaphore = asyncio.Semaphore(MAX_CONCURRENT_VLM_CALLS)

        # HTTP 静态服务器配置
        static_base_url = ""

        # 辅助函数：单次调用 VLM API（带并发控制）
        async def call_vlm_single(message_content):
            """单次调用 VLM API（使用信号量限制并发）"""
            async with vlm_semaphore:  # 限制并发数
                payload = {
                    "messages": [
                        {"role": "user", "content": message_content}
                    ],
                    "max_tokens": 8192,
                    "temperature": 0.7,
                    # 禁用思考模式以提高响应速度
                    "chat_template_kwargs": {"enable_thinking": False}
                }

                timeout = aiohttp.ClientTimeout(total=600)  # 10分钟超时（支持长时间处理）
                async with aiohttp.ClientSession() as session:
                    async with session.post(VLLM_API_URL, json=payload, timeout=timeout) as response:
                        response.raise_for_status()
                        result = await response.json()
                        content = result['choices'][0]['message']['content']
                        # 处理推理模型
                        if not content:
                            content = result['choices'][0]['message'].get('reasoning', '')
                        return content

        # 辅助函数：解析 JSON
        def parse_json_response(content):
            """解析 VLM 返回的 JSON"""
            import json
            import re

            # 尝试直接解析
            try:
                return json.loads(content)
            except json.JSONDecodeError:
                pass

            # 尝试提取 JSON 部分
            json_match = re.search(r'```json\n(.*?)\n```', content, re.DOTALL)
            if json_match:
                try:
                    return json.loads(json_match.group(1))
                except json.JSONDecodeError:
                    pass

            # 提取大括号内容
            brace_match = re.search(r'\{.*\}', content, re.DOTALL)
            if brace_match:
                try:
                    return json.loads(brace_match.group(0))
                except json.JSONDecodeError:
                    pass

            logger.warning(f"无法解析 JSON，返回原始文本")
            return {"raw_content": content}

        # 存储分析结果
        ppt_result = None
        anomaly_result = None

        # 只分析选定的两个视角
        selected_cameras = [
            ("ppt", ppt_camera, PPT_ANALYSIS_PROMPT),
            ("all", all_camera, ANOMALY_DETECTION_PROMPT)
        ]

        for cam_type, camera_id, prompt_template in selected_cameras:
            # 提取 camera_id 中的数字（如 "camera_1" -> 0, "camera_2" -> 1）
            try:
                camera_index = int(camera_id.split("_")[1]) - 1
            except (IndexError, ValueError):
                logger.warning(f"无法解析 camera_id: {camera_id}，跳过")
                continue

            if camera_index >= len(video_paths):
                logger.warning(f"camera_index {camera_index} 超出范围，跳过")
                continue

            video_path = video_paths[camera_index]

            logger.info("")
            logger.info(f"--- 分析 {cam_type.upper()} 视角: {camera_id} (索引 {camera_index}) ---")

            # 检查视频文件是否存在
            if not os.path.exists(video_path):
                logger.warning(f"  视频 {camera_id}: 文件不存在 {video_path}")
                continue

            # 构造 HTTP URL
            video_url = construct_video_url(video_path)
            logger.info(f"  视频 URL: {video_url}")

            # 构建消息内容
            content = [
                {"type": "video_url", "video_url": {"url": video_url}},
                {"type": "text", "text": prompt_template}
            ]

            # 调用 VLM
            try:
                response = await call_vlm_single(content)
                logger.info(f"{camera_id} 分析完成")

                # 解析结果
                parsed_result = parse_json_response(response)

                if cam_type == "ppt":
                    ppt_result = parsed_result

                    # ========== 添加详细日志用于调试 ==========
                    logger.info(f"🔍 PPT 视角 {camera_id} 原始返回 (前 500 字符):")
                    logger.info(f"  {str(response)[:500]}")
                    logger.info(f"🔍 PPT 解析结果:")
                    logger.info(f"  {json.dumps(parsed_result, ensure_ascii=False, indent=2)}")

                    # 检查 PPT 内容是否为空
                    if not parsed_result.get("title") and not parsed_result.get("content", {}).get("title"):
                        logger.warning(f"⚠️  PPT 标题为空，content_type={parsed_result.get('content_type')}")
                        if parsed_result.get("raw_content"):
                            logger.warning(f"  raw_content (前 200 字符): {parsed_result.get('raw_content', '')[:200]}")
                    else:
                        logger.info(f"✅ PPT 标题: {parsed_result.get('content', {}).get('title', '')[:80]}")
                else:
                    anomaly_result = parsed_result

            except Exception as e:
                logger.error(f"{camera_id} 分析失败: {e}")
                continue

        # ========== 构建兼容存储格式的结果 ==========
        # 新的双视角分析结果需要转换为 encode_and_store_batch 期望的格式

        # 1. 从 ppt_analysis 生成 ppt_content
        ppt_content = {"visible": False}
        if ppt_result and ppt_result.get("is_visible"):
            # VLM 返回扁平结构，title 等字段直接在顶层
            # 旧代码期望嵌套的 content 字段，但实际 VLM 返回的是：
            # {is_visible, content_type, title, bullet_points, visual_elements, description}
            bullet_points = ppt_result.get("bullet_points", [])
            visual_elements = ppt_result.get("visual_elements", [])

            # 构建 summary 和 text 字段
            summary = ppt_result.get("description", "")
            text_parts = []
            if bullet_points:
                text_parts.append("要点: " + "; ".join(bullet_points[:3]))
            if visual_elements:
                text_parts.append("视觉元素: " + "; ".join(visual_elements[:2]))

            ppt_content = {
                "visible": True,
                "title": ppt_result.get("title", ""),  # 直接从顶层读取
                "summary": summary,  # 使用 description 作为 summary
                "text": " | ".join(text_parts),  # 合并 bullet_points 和 visual_elements
                "image_type": ppt_result.get("content_type", "presentation"),
                "page_number": ppt_result.get("page_number", 1)
            }
            logger.info(f"✅ PPT 可见: {ppt_content['title'][:50] if ppt_content['title'] else '无标题'}")
        elif ppt_result:
            logger.warning(f"⚠️  PPT 分析完成但不可见: {ppt_result.get('reason', '未知原因')}")
        else:
            logger.warning("⚠️  PPT 分析失败")

        # 2. 从 anomaly_detection 生成 persons, events, summary
        persons = []
        events = []
        summary_parts = []

        if anomaly_result:
            has_anomaly = anomaly_result.get("has_anomaly", False)
            anomalies = anomaly_result.get("anomalies", [])

            if has_anomaly and anomalies:
                # 将异常转换为 events
                for anomaly in anomalies:
                    person_id = anomaly.get("person_id", "unknown")
                    anomaly_type = anomaly.get("type", "unknown")
                    description = anomaly.get("description", "")

                    # 构造事件描述
                    event_desc = f"{person_id}: {description}"
                    events.append(event_desc)

                    # 如果有 persons 信息，添加到 persons 列表
                    if person_id != "unknown" and not any(p.get("person_id") == person_id for p in persons):
                        persons.append({
                            "person_id": person_id,
                            "description": f"{anomaly_type} - {description}",
                            "actions": [anomaly_type]
                        })

                summary_parts.append(f"发现 {len(anomalies)} 个异常行为")
                logger.info(f"✅ 异常检测完成: 发现 {len(anomalies)} 个异常")
            else:
                summary_parts.append("所有参会者状态正常")
                logger.info(f"✅ 异常检测完成: 一切正常")
        else:
            summary_parts.append("异常检测失败")
            logger.warning("⚠️  异常检测失败")

        # 3. 生成 summary（组合 PPT 和异常信息）
        if ppt_content.get("visible"):
            title = ppt_content.get("title", "无标题")
            summary_parts.insert(0, f"PPT可见: {title}")

        summary = " | ".join(summary_parts)

        # 4. 将 events 详细描述加入 summary（用于向量检索）
        if events:
            # 将 events 列表转换为详细描述
            events_description = "。".join(events)  # 例如：person_1: 趴在桌子上。person_2: 玩手机
            summary = f"{summary}。具体行为：{events_description}。"  # 拼接到 summary 后面
            logger.info(f"✅ 已将 {len(events)} 个事件描述加入 summary")

        # 5. 确定 scene_type
        scene_type = "会议场景"
        if ppt_content.get("visible"):
            scene_type = "PPT演示"
        if events:
            scene_type += " - 有异常"

        # 6. 构建最终结果（兼容旧格式）
        slice_result = {
            "time_index": time_index,
            "start_time": start_time,
            "end_time": end_time,
            "summary": summary,
            "scene_type": scene_type,
            "persons": persons,
            "ppt_content": ppt_content,
            "events": events,
            # 保留新格式的原始数据，便于调试
            "ppt_analysis": ppt_result if ppt_result else {},
            "anomaly_detection": anomaly_result if anomaly_result else {},
            "ppt_camera": ppt_camera,
            "all_camera": all_camera
        }

        logger.info(f"📊 时间片 {time_index} 分析完成: {scene_type}")

        # 返回到 slice_results 列表（LangGraph 会自动用 operator.add 累积）
        return {
            "slice_results": [slice_result]
        }

    except Exception as e:
        logger.error(f"视觉分析失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        return {"slice_results": []}  # 返回空列表，不返回 slice_result

        # 返回最终的累积分析结果
        if accumulated_result:
            try:
                scene_analysis = parse_json_response(accumulated_result)

                logger.info(f"✅ 最终分析解析成功")
                logger.info(f"  场景类型: {scene_analysis.get('scene_type', '未知')}")
                logger.info(f"  识别人数: {len(scene_analysis.get('persons', []))}")
                ppt = scene_analysis.get('ppt_content', {})
                if ppt.get('visible'):
                    logger.info(f"  PPT可见: {ppt.get('title', '无标题')}")

                # 返回到 slice_results 列表（LangGraph 会自动用 operator.add 累积）
                return {
                    "slice_results": [{
                        "time_index": time_index,
                        "scene_type": scene_analysis.get("scene_type", "未知"),
                        "summary": scene_analysis.get("summary", ""),
                        "persons": scene_analysis.get("persons", []),
                        "ppt_content": scene_analysis.get("ppt_content", {"visible": False}),
                        "events": scene_analysis.get("events", []),
                        "raw_analysis": scene_analysis
                    }]
                }

            except json.JSONDecodeError as e:
                logger.error(f"JSON 解析失败: {e}")
                logger.error(f"原始内容: {accumulated_result[:500]}...")
                # 即使解析失败也返回到 slice_results（带错误标记）
                return {
                    "slice_results": [{
                        "time_index": time_index,
                        "error": "JSON 解析失败",
                        "raw_content": accumulated_result
                    }]
                }
        else:
            return {
                "slice_results": [{
                    "time_index": time_index,
                    "error": "所有摄像头分析都失败"
                }]
            }

    except Exception as e:
        error_msg = f"视觉分析失败: {e}"
        logger.error(error_msg)
        import traceback
        logger.error(traceback.format_exc())

        return {
            "slice_results": [{
                "time_index": time_index,
                "error": str(e)
            }]
        }


async def encode_and_store_batch(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 编码并存储单个时间片的场景级分析结果

    存储策略:
    - 每个时间片的场景分析 = 1 个文档（不再是每个摄像头一个文档）

    关于 Send 机制的状态累积:
    - slice_results 使用 Annotated[List[Dict[str, Any]], operator.add]
    - LangGraph 会自动使用 operator.add 合并所有分支返回的列表
    - 此节点从 slice_results 中读取当前分支的结果（最后一个元素）
    """
    logger.info("--- 节点: [编码并存储（场景级时间片）] ---")

    slice_results = state.get("slice_results", [])
    current_slice = state.get("current_slice", {})
    meeting_id = state.get("meeting_id", "unknown")

    # 从 slice_results 中获取当前分支的结果（最后一个添加的元素）
    if not slice_results:
        logger.warning("slice_results 为空，跳过存储")
        return {}

    slice_result = slice_results[-1]  # 获取当前分支的结果

    time_index = slice_result.get("time_index", 0)
    scene_summary = slice_result.get("summary", "")
    scene_type = slice_result.get("scene_type", "未知")
    persons = slice_result.get("persons", [])
    ppt_content = slice_result.get("ppt_content", {})
    events = slice_result.get("events", [])

    # 检查是否有错误
    if "error" in slice_result:
        logger.warning(f"时间片 {time_index} 包含错误: {slice_result['error']}")
        # 即使有错误也不返回，LangGraph 会自动累积 slice_results
        return {}

    if not scene_summary:
        logger.warning(f"时间片 {time_index} 没有场景描述，尝试生成摘要")
        # 从 raw_analysis 生成摘要
        raw_analysis = slice_result.get("raw_analysis", {})
        if raw_analysis:
            # 生成摘要
            lines = []
            lines.append(f"场景类型: {scene_type}")

            if persons:
                lines.append(f"识别到 {len(persons)} 人:")
                for p in persons[:3]:  # 只显示前3个人
                    desc = p.get("description", "未知")
                    actions = p.get("actions", [])
                    lines.append(f"  - {desc} (动作: {', '.join(actions[:2])})")

            ppt = ppt_content or {}
            if ppt.get("visible"):
                lines.append(f"PPT可见: {ppt.get('title', '无标题')}")

            events = slice_result.get("events", [])
            if events:
                lines.append(f"事件: {', '.join(events[:3])}")

            scene_summary = "\n".join(lines)
            logger.info(f"生成的摘要: {scene_summary[:200]}...")
        else:
            logger.warning(f"时间片 {time_index} 无法生成摘要，跳过存储")
            return {}

    if not scene_summary:
        logger.warning(f"时间片 {time_index} 仍然没有摘要，跳过存储")
        return {}

    logger.info(f"存储时间片 {time_index} 的场景分析结果")

    try:
        # 延迟初始化向量数据库
        global vector_store
        if vector_store is None:
            from services.embedding_client import get_embedding_model
            embedding_model = get_embedding_model()

            # 使用固定的绝对路径
            import os
            persist_dir = settings.CHROMA_DB_PATH
            os.makedirs(persist_dir, exist_ok=True)

            logger.info(f"初始化向量数据库: {persist_dir}")
            vector_store = Chroma(
                collection_name="video_analysis",
                embedding_function=embedding_model,
                persist_directory=persist_dir
            )

        # 提取关键信息
        persons_count = len(persons)
        has_ppt = ppt_content.get("visible", False)
        ppt_title = ppt_content.get("title", "") if has_ppt else ""

        # 准备元数据
        metadata = {
            "meeting_id": meeting_id,
            "analysis_type": "scene_analysis",  # 改为 scene_analysis
            "scene_type": scene_type,
            "time_index": time_index,
            "start_time": current_slice.get("start_time", 0.0),
            "end_time": current_slice.get("end_time", 0.0),
            "persons_count": persons_count,
            "has_ppt": has_ppt,
            "ppt_title": ppt_title
        }

        # 存储场景级分析（单个文档）
        vector_store.add_texts(
            texts=[scene_summary],
            metadatas=[metadata]
        )

        logger.info(f"✅ 时间片 {time_index} 场景分析已存储")
        logger.info(f"  场景类型: {scene_type}")
        logger.info(f"  人数: {persons_count}")
        logger.info(f"  有 PPT: {has_ppt}")

        # LangGraph 会自动累积 slice_result 到 slice_results
        logger.info(f"✅ 时间片 {time_index} 存储完成")
        return {}

    except Exception as e:
        error_msg = f"向量存储失败: {e}"
        logger.error(error_msg)
        import traceback
        logger.error(traceback.format_exc())
        # 即使失败也不返回，LangGraph 会自动累积 slice_result
        return {}


async def aggregate_results(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 聚合所有时间片的场景级分析结果

    将所有时间片的场景分析聚合到最终结果列表
    """
    import os  # 必须在最前面导入
    logger.info("--- 节点: [聚合所有时间片场景分析结果] ---")

    slice_results = state.get("slice_results", [])

    logger.info(f"聚合 {len(slice_results)} 个时间片的结果")

    if not slice_results:
        logger.warning("没有时间片结果需要聚合")
        return {
            "final_summaries": [],
            "final_analyses": [],
            "all_scene_analyses": []
        }

    # 清理临时目录
    time_slices = state.get("time_slices", [])
    if time_slices:
        # 从第一个时间片获取 temp_dir（所有时间片共享同一个目录）
        temp_dir = time_slices[0].get("temp_dir", "")
        if temp_dir and os.path.exists(temp_dir):
            try:
                import shutil
                shutil.rmtree(temp_dir)
                logger.info(f"✅ 已清理临时目录: {temp_dir}")
            except Exception as e:
                logger.warning(f"清理临时目录失败: {e}")

    # 按 time_index 排序
    slice_results.sort(key=lambda x: x.get("time_index", 0))

    # ========== 存储到向量数据库 ==========
    try:
        from services.embedding_client import get_embedding_model

        # 初始化向量数据库
        global vector_store
        if vector_store is None:
            embedding_model = get_embedding_model()
            persist_dir = settings.CHROMA_DB_PATH
            os.makedirs(persist_dir, exist_ok=True)

            logger.info(f"初始化向量数据库: {persist_dir}")
            vector_store = Chroma(
                collection_name="video_analysis",
                embedding_function=embedding_model,
                persist_directory=persist_dir
            )

        # ========== 批量处理所有时间片 ==========
        # 收集所有需要存储的文档
        documents_to_store = []
        for result in slice_results:
            # 跳过有错误的结果
            if "error" in result:
                continue

            time_index = result.get("time_index", 0)
            scene_type = result.get("scene_type", "未知")
            persons = result.get("persons", [])
            ppt_content = result.get("ppt_content", {})
            raw_analysis = result.get("raw_analysis", {})

            # 查找对应的时间片信息（需要在后面使用）
            time_slice = None
            for ts in time_slices:
                if ts.get("time_index") == time_index:
                    time_slice = ts
                    break

            # ========== 如果有 PPT 内容，单独存储为完整文档 ==========
            if ppt_content and ppt_content.get("visible"):
                ppt_title = ppt_content.get("title", "")
                ppt_summary = ppt_content.get("summary", "")
                ppt_text = ppt_content.get("text", "")

                # 构造详细的 PPT 描述
                ppt_details = []
                if ppt_title:
                    ppt_details.append(f"标题: {ppt_title}")
                if ppt_summary:
                    ppt_details.append(f"摘要: {ppt_summary}")
                if ppt_text:
                    ppt_details.append(f"内容: {ppt_text[:500]}")  # 限制长度

                ppt_full_description = " | ".join(ppt_details) if ppt_details else f"PPT可见: {ppt_title if ppt_title else '无标题'}"

                # 将完整 PPT 数据作为 JSON 存储（用于检索）
                import json
                ppt_json = json.dumps({
                    "visible": True,
                    "title": ppt_title,
                    "summary": ppt_summary,
                    "text": ppt_text,
                    "page_number": ppt_content.get("page_number", 1),
                    "image_type": ppt_content.get("image_type", "")
                }, ensure_ascii=False)

                documents_to_store.append({
                    "text": ppt_full_description,
                    "metadata": {
                        "meeting_id": state.get("meeting_id", "unknown"),
                        "analysis_type": "ppt_analysis",  # 新类型：PPT 分析
                        "document_type": "ppt_content",
                        "scene_type": scene_type,
                        "time_index": time_index,
                        "start_time": time_slice.get("start_time", 0.0) if time_slice else 0.0,
                        "end_time": time_slice.get("end_time", 0.0) if time_slice else 0.0,
                        "persons_count": len(persons),
                        "has_ppt": True,
                        "ppt_title": ppt_title,
                        "ppt_json": ppt_json  # 存储完整的 JSON
                    },
                    "time_index": time_index
                })

                logger.info(f"✅ 时间片 {time_index} PPT 数据已准备存储: {ppt_title[:50] if ppt_title else '无标题'}")

            # 生成摘要（如果没有 summary）
            scene_summary = result.get("summary", "")
            if not scene_summary and raw_analysis:
                lines = []
                lines.append(f"场景类型: {scene_type}")

                if persons:
                    lines.append(f"识别到 {len(persons)} 人:")
                    for p in persons[:3]:
                        desc = p.get("description", "未知")
                        actions = p.get("actions", [])
                        lines.append(f"  - {desc} (动作: {', '.join(actions[:2])})")

                if ppt_content and ppt_content.get("visible"):
                    lines.append(f"PPT可见: {ppt_content.get('title', '无标题')}")

                events = result.get("events", [])
                if events:
                    lines.append(f"事件: {', '.join(events[:3])}")

                scene_summary = "\n".join(lines)

            if not scene_summary:
                continue

            # 准备元数据（time_slice 已在前面查找）
            metadata = {
                "meeting_id": state.get("meeting_id", "unknown"),
                "analysis_type": "scene_analysis",
                "document_type": "scene_analysis",  # 明确指定文档类型
                "scene_type": scene_type,
                "time_index": time_index,
                "start_time": time_slice.get("start_time", 0.0) if time_slice else 0.0,
                "end_time": time_slice.get("end_time", 0.0) if time_slice else 0.0,
                "persons_count": len(persons),
                "has_ppt": ppt_content.get("visible", False) if ppt_content else False,
                "ppt_title": ppt_content.get("title", "") if ppt_content else ""
            }

            documents_to_store.append({
                "text": scene_summary,
                "metadata": metadata,
                "time_index": time_index
            })

        # ========== 存储分段 ASR 转录文本到向量数据库 ==========
        # 完整转录文本不存（太长），只存按30秒分段的转录
        transcription_segments = state.get("transcription_segments", [])
        if transcription_segments:
            # 按时间段分组存储（每30秒一段，便于时间轴检索）
            segment_duration = 30  # 每30秒一段
            current_segment_texts = []
            current_segment_start = 0
            current_segment_index = 0

            for seg in transcription_segments:
                start_time = seg['start']
                end_time = seg['end']
                segment_index = int(start_time // segment_duration)

                if segment_index != current_segment_index:
                    # 保存当前段落
                    if current_segment_texts:
                        segment_text = "\n".join(current_segment_texts)
                        documents_to_store.append({
                            "text": segment_text,
                            "metadata": {
                                "meeting_id": state.get("meeting_id", "unknown"),
                                "analysis_type": "audio_transcription",
                                "document_type": "time_segment",
                                "segment_index": current_segment_index,
                                "start_time": current_segment_start,
                                "end_time": (current_segment_index + 1) * segment_duration,
                                "segment_duration": segment_duration
                            },
                            "time_index": f"audio_{current_segment_index}"
                        })
                    # 开始新段落
                    current_segment_texts = [f"[{seg['speaker']}] ({start_time:.1f}s-{end_time:.1f}s): {seg['text']}"]
                    current_segment_start = segment_index * segment_duration
                    current_segment_index = segment_index
                else:
                    current_segment_texts.append(f"[{seg['speaker']}] ({start_time:.1f}s-{end_time:.1f}s): {seg['text']}")

            # 保存最后一段
            if current_segment_texts:
                segment_text = "\n".join(current_segment_texts)
                documents_to_store.append({
                    "text": segment_text,
                    "metadata": {
                        "meeting_id": state.get("meeting_id", "unknown"),
                        "analysis_type": "audio_transcription",
                        "document_type": "time_segment",
                        "segment_index": current_segment_index,
                        "start_time": current_segment_start,
                        "end_time": (current_segment_index + 1) * segment_duration,
                        "segment_duration": segment_duration
                    },
                    "time_index": f"audio_{current_segment_index}"
                })

            logger.info(f"✅ 已准备 {len(transcription_segments)} 个 ASR 片段，分组为约 {current_segment_index + 1} 个30秒时间段落")

        # 批量存储（一次性调用 add_texts，避免多次关闭 event loop）
        if documents_to_store:
            texts = [doc["text"] for doc in documents_to_store]
            metadatas = [doc["metadata"] for doc in documents_to_store]

            vector_store.add_texts(
                texts=texts,
                metadatas=metadatas
            )

            logger.info(f"✅ 已批量存储 {len(documents_to_store)} 个文档到向量数据库")

            # 统计各类型文档数量
            type_count = {}
            for doc in documents_to_store:
                doc_type = doc["metadata"].get("document_type", "unknown")
                type_count[doc_type] = type_count.get(doc_type, 0) + 1

            logger.info(f"  文档类型分布: {type_count}")

            # 显示前3个视觉分析文档
            visual_docs = [d for d in documents_to_store if d["metadata"].get("analysis_type") == "scene_analysis"][:3]
            for doc in visual_docs:
                logger.info(f"  - 视觉分析 时间片 {doc['time_index']}: {doc['metadata']['scene_type']}")

    except Exception as e:
        logger.error(f"向量数据库存储失败: {e}")
        import traceback
        logger.error(traceback.format_exc())

    # ========== 存储到关系数据库 ==========
    try:
        from models.database import get_db
        from models.meeting import Transcript, Participant

        meeting_id = state.get("meeting_id", "unknown")
        transcription_segments = state.get("transcription_segments", [])

        if transcription_segments:
            with get_db() as db:
                # 先获取或创建参会人员记录
                participants_map = {}  # participant_id -> Participant object

                for seg in transcription_segments:
                    speaker = seg.get('speaker', 'UNKNOWN')
                    participant_id = f"participant_{meeting_id}_{speaker}"

                    # 如果还没有这个参会人员，创建记录
                    if participant_id not in participants_map:
                        participant = db.query(Participant).filter(
                            Participant.id == participant_id
                        ).first()

                        if not participant:
                            # 获取说话人的首次出现时间
                            first_appearance = seg.get('start', 0.0)

                            participant = Participant(
                                id=participant_id,
                                meeting_id=meeting_id,
                                name=speaker,  # 使用 SPEAKER_00, SPEAKER_01 等
                                first_appearance=first_appearance,
                                last_appearance=first_appearance,  # 稍后会更新
                                speaking_duration=0.0
                            )
                            db.add(participant)
                            db.flush()  # 获取 ID，但不提交
                            logger.info(f"创建参会人员记录: {participant_id}")
                        else:
                            logger.info(f"参会人员记录已存在: {participant_id}")

                        participants_map[participant_id] = participant

                # 批量创建或更新转录记录
                transcripts_created = 0
                transcripts_updated = 0

                for seg in transcription_segments:
                    speaker = seg.get('speaker', 'UNKNOWN')
                    participant_id = f"participant_{meeting_id}_{speaker}"

                    # 生成唯一的转录 ID
                    transcript_id = f"transcript_{meeting_id}_{int(seg['start'])}_{speaker}"

                    # 检查是否已存在
                    existing_transcript = db.query(Transcript).filter(
                        Transcript.id == transcript_id
                    ).first()

                    text = seg.get('text', '')
                    start_time = seg.get('start', 0.0)
                    end_time = seg.get('end', 0.0)

                    if existing_transcript:
                        # 更新现有记录
                        existing_transcript.text = text
                        existing_transcript.start_time = start_time
                        existing_transcript.end_time = end_time
                        existing_transcript.confidence = seg.get('confidence', 0.95)
                        transcripts_updated += 1
                    else:
                        # 创建新记录
                        transcript = Transcript(
                            id=transcript_id,
                            meeting_id=meeting_id,
                            participant_id=participant_id,
                            text=text,
                            start_time=start_time,
                            end_time=end_time,
                            confidence=seg.get('confidence', 0.95),
                            sync_status='synced'
                        )
                        db.add(transcript)
                        transcripts_created += 1

                # 更新参会人员的 last_appearance 和 speaking_duration
                for participant in participants_map.values():
                    # 获取该参会人员的所有转录，计算最后出现时间和总发言时长
                    participant_transcripts = [
                        seg for seg in transcription_segments
                        if f"participant_{meeting_id}_{seg.get('speaker', 'UNKNOWN')}" == participant.id
                    ]

                    if participant_transcripts:
                        # 更新最后出现时间
                        last_time = max(seg.get('end', 0.0) for seg in participant_transcripts)
                        participant.last_appearance = max(participant.last_appearance, last_time)

                        # 计算总发言时长
                        total_duration = sum(
                            seg.get('end', 0.0) - seg.get('start', 0.0)
                            for seg in participant_transcripts
                        )
                        participant.speaking_duration = total_duration

                        logger.info(f"更新参会人员 {participant.name}: "
                                  f"最后出现={participant.last_appearance:.1f}s, "
                                  f"发言时长={participant.speaking_duration:.1f}s")

                # 提交所有更改
                db.commit()
                logger.info(f"✅ 已将 {len(transcription_segments)} 条转录写入数据库")
                logger.info(f"  - 新增: {transcripts_created}")
                logger.info(f"  - 更新: {transcripts_updated}")
                logger.info(f"  - 参会人数: {len(participants_map)}")

    except Exception as e:
        logger.error(f"数据库写入失败: {e}")
        import traceback
        logger.error(traceback.format_exc())

    # ========== 提取结果 ==========
    # 提取场景级分析结果
    all_scene_analyses = []
    all_summaries = []

    for result in slice_results:
        # 保留完整的场景分析
        all_scene_analyses.append({
            "time_index": result.get("time_index", 0),
            "scene_type": result.get("scene_type", "未知"),
            "summary": result.get("summary", ""),
            "persons": result.get("persons", []),
            "ppt_content": result.get("ppt_content", {}),
            "events": result.get("events", []),
            "raw_analysis": result.get("raw_analysis", {})
        })

        # 兼容旧格式：提取 summary
        all_summaries.append(result.get("summary", ""))

    logger.info(f"✅ 聚合完成，共 {len(all_scene_analyses)} 个时间片")

    # 统计信息
    total_persons = 0
    total_with_ppt = 0
    for scene in all_scene_analyses:
        total_persons += len(scene.get("persons", []))
        if scene.get("ppt_content", {}).get("visible", False):
            total_with_ppt += 1

    logger.info(f"  总人次（未去重）: {total_persons}")
    logger.info(f"  包含 PPT 的时间片: {total_with_ppt}/{len(all_scene_analyses)}")

    # ========== 生成并存储结构化总结 ==========
    try:
        from models.database import get_db
        from models.meeting import Meeting, Summary, Participant
        from services.vllm_client import get_vllm_client
        from core.prompts import STRUCTURED_SUMMARY_PROMPT, format_structured_summary_inputs
        import json

        meeting_id = state.get("meeting_id", "unknown")
        transcription_segments = state.get("transcription_segments", [])

        # 只要有转录数据或视频分析数据就生成总结
        if len(transcription_segments) >= 1 or len(slice_results) > 0:
            logger.info(f"开始生成结构化会议总结...")
            logger.info(f"  - ASR 片段数: {len(transcription_segments)}")
            logger.info(f"  - 视频时间片数: {len(slice_results)}")

            # 准备三类输入数据
            try:
                # 1. ASR 数据（已有格式）
                asr_data = transcription_segments

                # 2. 视频分析数据（从 slice_results 提取）
                video_data = []
                ppt_data = []

                for result in slice_results:
                    time_idx = result.get("time_index", 0)
                    start_time = result.get("start_time", 0.0)
                    end_time = result.get("end_time", 0.0)

                    # 提取异常事件（从 events 和 persons）
                    events = result.get("events", [])
                    persons = result.get("persons", [])
                    ppt_content = result.get("ppt_content", {})

                    video_entry = {
                        "time_index": time_idx,
                        "start_time": start_time,
                        "end_time": end_time,
                        "events": events,
                        "persons": persons
                    }
                    video_data.append(video_entry)

                    # 提取 PPT 内容
                    if ppt_content.get("visible", False):
                        ppt_entry = {
                            "time_index": time_idx,
                            "start_time": start_time,
                            "end_time": end_time,
                            "ppt_content": ppt_content
                        }
                        ppt_data.append(ppt_entry)

                # 3. 格式化输入
                formatted_inputs = format_structured_summary_inputs(
                    transcription_segments=asr_data,
                    video_analyses=video_data,
                    ppt_contents=ppt_data if ppt_data else None
                )

                logger.info(f"✅ 输入数据准备完成:")
                logger.info(f"  - ASR 分段: {len(asr_data)} 条")
                logger.info(f"  - 视频异常: {len(video_data)} 个时间片")
                logger.info(f"  - PPT 内容: {len(ppt_data)} 个时间片")

                # 4. 调用 LLM 生成总结（使用 requests 直接调用）
                import requests
                from common.config import settings

                prompt = STRUCTURED_SUMMARY_PROMPT.format(
                    asr_segments=formatted_inputs["asr_segments"],
                    video_segments=formatted_inputs["video_segments"],
                    ppt_segments=formatted_inputs["ppt_segments"]
                )

                logger.info("调用 LLM 生成结构化总结...")

                # 直接调用 VLM API
                vlm_api_url = settings.VLM_API_BASE
                payload = {
                    "messages": [
                        {"role": "user", "content": prompt}
                    ],
                    "max_tokens": 128000,
                    "temperature": 0.3,
                    # 禁用思考模式以提高响应速度
                    "chat_template_kwargs": {"enable_thinking": False}
                }

                try:
                    response = requests.post(vlm_api_url, json=payload, timeout=1800)  # 30分钟超时（支持长会议总结）
                    response.raise_for_status()
                    print(response)
                    result = response.json()

                    # 提取 content
                    summary_json_str = result["choices"][0]["message"]["content"]

                    # 如果 content 为 None，尝试使用 reasoning
                    if summary_json_str is None:
                        reasoning = result["choices"][0]["message"].get("reasoning", "")
                        if reasoning:
                            summary_json_str = reasoning
                            logger.info("使用 reasoning 字段作为总结")

                except Exception as e:
                    logger.error(f"VLM API 调用失败: {e}")
                    summary_json_str = None

                # 检查 VLM 是否返回了内容
                if summary_json_str is None:
                    logger.error("VLM 返回了 None，无法生成总结")
                    content_json = _get_empty_summary_structure()
                elif not summary_json_str or not summary_json_str.strip():
                    logger.error("VLM 返回了空字符串，无法生成总结")
                    content_json = _get_empty_summary_structure()
                else:
                    # 5. 解析 JSON
                    try:
                        content_json = json.loads(summary_json_str)
                    except json.JSONDecodeError:
                        logger.warning(f"LLM 返回的不是有效 JSON，尝试提取 JSON 部分")
                        import re
                        json_match = re.search(r'```json\n(.*?)\n```', summary_json_str, re.DOTALL)
                        if json_match:
                            content_json = json.loads(json_match.group(1))
                        else:
                            # 尝试直接查找 JSON 对象
                            json_match = re.search(r'\{[^{}]*(?:\{[^{}]*\}[^{}]*)*\}', summary_json_str, re.DOTALL)
                            if json_match:
                                try:
                                    content_json = json.loads(json_match.group(0))
                                except:
                                    logger.error(f"无法解析 JSON，使用空结构")
                                    content_json = _get_empty_summary_structure()
                            else:
                                logger.error(f"无法解析 JSON，使用空结构")
                                content_json = _get_empty_summary_structure()

                # 验证 JSON 结构
                required_fields = ["meeting_topic", "summary", "key_discussions", "timeline",
                                 "discussion_results", "unexpected_events"]
                for field in required_fields:
                    if field not in content_json:
                        logger.warning(f"缺少必需字段: {field}，设置为默认值")
                        if field == "discussion_results":
                            content_json[field] = {"agreed": [], "not_agreed": [], "action_items": []}
                        else:
                            content_json[field] = [] if field in ["key_discussions", "timeline", "unexpected_events"] else ""

                # 6. 提取会议主题用于 Meeting.description
                meeting_topic = content_json.get("meeting_topic", "")
                if not meeting_topic:
                    # 从 summary 或 timeline 生成
                    summary = content_json.get("summary", "")
                    if summary:
                        meeting_topic = summary[:100]
                    else:
                        meeting_topic = f"会议录制 ({len(transcription_segments)} 条转录)"

                # 7. 存储到数据库
                with get_db() as db:
                    # 更新 Meeting 的一句话描述
                    meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
                    if meeting:
                        meeting.description = meeting_topic
                        logger.info(f"✅ 已更新会议描述: {meeting_topic}")

                    # 计算会议时长和参会人数
                    if meeting and meeting.start_time and meeting.end_time:
                        total_duration = int((meeting.end_time - meeting.start_time).total_seconds())
                    else:
                        total_duration = None

                    participant_count = db.query(Participant).filter(
                        Participant.meeting_id == meeting_id
                    ).count()

                    # 保存完整总结到 Summary 表
                    summary_record = Summary(
                        id=f"summary_{meeting_id}_structured_{int(datetime.datetime.now().timestamp())}",
                        meeting_id=meeting_id,
                        summary_type='structured',  # 新类型：结构化总结
                        time_range_start=0,
                        time_range_end=total_duration,
                        content=json.dumps(content_json, ensure_ascii=False, indent=2),
                        content_json=json.dumps(content_json, ensure_ascii=False),
                        total_duration=total_duration,
                        participant_count=participant_count,
                        is_latest=True  # 标记为最新总结
                    )

                    # 将其他总结的 is_latest 设为 False
                    db.query(Summary).filter(
                        Summary.meeting_id == meeting_id,
                        Summary.is_latest == True
                    ).update({"is_latest": False})

                    db.add(summary_record)
                    db.commit()
                    logger.info(f"✅ 已保存结构化总结到数据库: {summary_record.id}")
                    logger.info(f"  - 会议主题: {meeting_topic}")
                    logger.info(f"  - 时间线条数: {len(content_json.get('timeline', []))}")
                    logger.info(f"  - 关键讨论数: {len(content_json.get('key_discussions', []))}")
                    logger.info(f"  - 参会人数: {participant_count}")

                    # 显示详细统计
                    discussion_results = content_json.get("discussion_results", {})
                    logger.info(f"  - 已达成结论: {len(discussion_results.get('agreed', []))}")
                    logger.info(f"  - 未达成事项: {len(discussion_results.get('not_agreed', []))}")
                    logger.info(f"  - 待办事项: {len(discussion_results.get('action_items', []))}")
                    logger.info(f"  - 异常事件: {len(content_json.get('unexpected_events', []))}")

            except Exception as e:
                logger.error(f"生成总结失败: {e}")
                import traceback
                logger.error(traceback.format_exc())
        else:
            logger.info(f"无转录数据和视频数据，跳过总结生成")

    except Exception as e:
        logger.error(f"总结生成和存储失败: {e}")
        import traceback
        logger.error(traceback.format_exc())

    return {
        "final_summaries": all_summaries,  # 兼容旧格式
        "final_analyses": all_scene_analyses,  # 场景级分析
        "all_scene_analyses": all_scene_analyses  # 新增：所有场景分析
    }


async def transcribe_audio_full(state: VideoAnalysisState) -> Dict[str, Any]:
    """
    节点: 转录完整音频（使用离线 ASR HTTP 服务）

    按照 README.md 的方式，使用 HTTP 客户端调用
    参考: offline_asr_service/README.md - "Python 客户端（推荐）"

    处理整个会议的音频，返回所有说话人片段

    支持 max_slices 参数：如果设置了 max_slices，则只处理前 N 个时间片的音频
    """
    logger.info("--- 节点: [转录完整音频] ---")

    if not USE_AUDIO_NODE:
        logger.info("音频节点已禁用")
        return {
            "transcription": "",
            "transcription_segments": []
        }

    audio_path = state.get("audio_path")
    if not audio_path or not os.path.exists(audio_path):
        logger.warning(f"音频文件不存在: {audio_path}")
        return {
            "transcription": "",
            "transcription_segments": []
        }

    # 检查是否设置了 max_slices（用于测试）
    max_slices = state.get("max_slices")
    max_time = None
    if max_slices:
        max_time = max_slices * 30  # 每个时间片 30 秒
        logger.info(f"⚠️  测试模式：只转录前 {max_time} 秒的音频（max_slices={max_slices}）")

    try:
        # 如果设置了 max_time，截取音频的前 N 秒（使用 FFmpeg）
        audio_to_transcribe = audio_path
        if max_time:
            import subprocess
            import tempfile

            # 创建临时文件
            with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
                temp_audio_path = tmp.name

            # 使用 FFmpeg 截取音频前 N 秒
            logger.info(f"使用 FFmpeg 截取音频前 {max_time} 秒")
            cmd = [
                "ffmpeg", "-y",  # -y 覆盖输出文件
                "-i", audio_path,  # 输入文件
                "-t", str(max_time),  # 只取前 max_time 秒
                "-c", "copy",  # 直接复制，不重新编码（更快）
                temp_audio_path  # 输出文件
            ]

            try:
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
                if result.returncode == 0:
                    audio_to_transcribe = temp_audio_path
                    logger.info(f"✅ 音频截取成功: {temp_audio_path}")
                else:
                    logger.warning(f"FFmpeg 截取失败: {result.stderr}")
                    logger.info(f"使用完整音频文件")
                    # 删除临时文件
                    os.remove(temp_audio_path)
            except subprocess.TimeoutExpired:
                logger.warning(f"FFmpeg 截取超时，使用完整音频文件")
                # 删除临时文件
                if os.path.exists(temp_audio_path):
                    os.remove(temp_audio_path)
            except Exception as e:
                logger.warning(f"FFmpeg 截取异常: {e}，使用完整音频文件")
                # 删除临时文件
                if os.path.exists(temp_audio_path):
                    os.remove(temp_audio_path)

        logger.info(f"开始转录音频: {audio_to_transcribe}")

        # 按照 README.md 的方式导入 HTTP 客户端
        from offline_asr_service.client_async import OfflineASRAsyncClient

        # 创建客户端（从配置读取）
        client = OfflineASRAsyncClient(base_url=settings.OFFLINE_ASR_API_BASE)

        # 健康检查（同步方法，用 asyncio.to_thread 包装）
        def check_health():
            return client.health()

        is_healthy = await asyncio.to_thread(check_health)
        if not is_healthy:
            logger.error("ASR 服务未启动")
            return {
                "transcription": "",
                "transcription_segments": []
            }

        # 执行转录（同步方法，用 asyncio.to_thread 包装）
        def do_transcribe():
            return client.transcribe(audio_to_transcribe, wait=True)

        logger.info("正在执行离线 ASR（说话人分离 + 语音识别）...")
        results = await asyncio.to_thread(do_transcribe)

        logger.info(f"✅ 转录完成！识别到 {len(results)} 个片段")

        # 识别说话人数量
        speakers = set(r['speaker'] for r in results)
        logger.info(f"识别到 {len(speakers)} 个说话人: {', '.join(sorted(speakers))}")

        # 保留旧格式：拼接的文本
        lines = []
        for r in results:
            speaker = r['speaker']
            start = r['start']
            end = r['end']
            text = r['text']
            lines.append(f"[{speaker}] ({start:.1f}s-{end:.1f}s): {text}")

        transcription = "\n".join(lines)

        logger.info(f"转录文本预览（前 200 字）:")
        logger.info(f"{transcription[:200]}...")

        # 清理临时文件（如果创建了）
        if max_time and audio_to_transcribe != audio_path:
            try:
                os.remove(audio_to_transcribe)
                logger.info(f"已清理临时音频文件: {audio_to_transcribe}")
            except Exception as e:
                logger.warning(f"清理临时文件失败: {e}")

        # 返回新旧两种格式
        return {
            "transcription": transcription,
            "transcription_segments": results
        }

    except Exception as e:
        error_msg = f"音频转录失败: {e}"
        logger.error(error_msg)
        import traceback
        logger.error(traceback.format_exc())
        return {
            "transcription": "",
            "transcription_segments": []
        }


# =============================================================================
# 构建工作流图
# =============================================================================

def create_ingestion_graph():
    """
    创建视频摄入工作流图

    Returns:
        编译后的 LangGraph 应用
    """
    # 定义图
    workflow = StateGraph(VideoAnalysisState)

    # 添加节点
    workflow.add_node("separate_media", separate_media)
    workflow.add_node("transcribe_audio", transcribe_audio)
    workflow.add_node("analyze_vision", analyze_vision)
    workflow.add_node("real_time_vision_analysis", real_time_vision_analysis)
    workflow.add_node("synthesize_summary", synthesize_summary)
    workflow.add_node("encode_and_store", encode_and_store)

    # 定义边（工作流）
    workflow.set_entry_point("separate_media")
    workflow.add_edge("separate_media", "transcribe_audio")
    workflow.add_edge("separate_media", "analyze_vision")

    # 并行处理音频和视频
    workflow.add_edge("transcribe_audio", "synthesize_summary")
    workflow.add_edge("analyze_vision", "synthesize_summary")

    # 综合和存储
    workflow.add_edge("synthesize_summary", "encode_and_store")
    workflow.add_edge("encode_and_store", END)

    # 编译
    logger.info("[IngestionGraph] 编译视频摄入工作流图...")
    app = workflow.compile()

    return app


def create_ingestion_graph_with_send():
    """
    创建视频摄入工作流图（使用 Send 机制 + 多摄像头并发）

    工作流:
    1. separate_media_with_slices: 提取音频 + 生成分段时间片
    2. select_cameras: 选择最佳 PPT 视角和全员视角
    3. transcribe_audio_full: 转录完整音频（并行）
    4. prepare_slices: 准备时间片数据（占位节点）
    5. route_slices: 路由函数 -> Send 到 analyze_vision_batch
    6. analyze_vision_batch: 批处理视觉分析（每个时间片，只分析2个视角）
    7. encode_and_store_batch: 存储时间片结果
    8. aggregate_results: 聚合所有结果

    Returns:
        编译后的 LangGraph 应用
    """
    # 定义图
    workflow = StateGraph(VideoAnalysisState)

    # 添加节点
    workflow.add_node("separate_media_with_slices", separate_media_with_slices)
    workflow.add_node("select_cameras", select_cameras)
    workflow.add_node("transcribe_audio_full", transcribe_audio_full)

    # 占位节点：触发 Send 路由
    def prepare_slices(state: VideoAnalysisState) -> Dict[str, Any]:
        """准备时间片（占位节点，用于触发 Send 路由）"""
        logger.info("--- 节点: [准备时间片分发] ---")
        return {}  # 不做状态更新

    workflow.add_node("prepare_slices", prepare_slices)
    workflow.add_node("analyze_vision_batch", analyze_vision_batch)
    workflow.add_node("encode_and_store_batch", encode_and_store_batch)
    workflow.add_node("aggregate_results", aggregate_results)

    # 定义边（工作流）
    workflow.set_entry_point("separate_media_with_slices")

    # 选择视角（在提取音频之后）
    workflow.add_edge("separate_media_with_slices", "select_cameras")

    # 音频转录（独立并行）
    workflow.add_edge("select_cameras", "transcribe_audio_full")

    # 视频分析路径（Send 机制）
    workflow.add_edge("select_cameras", "prepare_slices")

    # Send 分发（map） -> analyze_vision_batch
    # 使用 route_slices 作为路由函数
    workflow.add_conditional_edges(
        "prepare_slices",    # 源节点
        route_slices,        # 路由函数（返回 List[Send]）
        "analyze_vision_batch"  # 目标节点
    )

    # 处理完单个时间片后存储
    workflow.add_edge("analyze_vision_batch", "encode_and_store_batch")

    # 所有时间片处理完后聚合
    workflow.add_edge("encode_and_store_batch", "aggregate_results")
    workflow.add_edge("aggregate_results", END)

    # 编译
    logger.info("[IngestionGraphWithSend] 编译视频摄入工作流图（Send 机制）...")
    app = workflow.compile()

    return app


# =============================================================================
# 主服务函数
# =============================================================================

async def process_video_task(task: Dict[str, Any]) -> Dict[str, Any]:
    """
    处理单个视频摄入任务（旧版接口，保留向后兼容）

    Args:
        task: 任务信息字典
        {
            "video_path": "视频文件路径",
            "start_time": 开始时间（秒）,
            "duration": 持续时间（秒）,
            "camera_id": "摄像头ID",
            "camera_group": "摄像头组",
            "absolute_start_timestamp": 绝对时间戳
        }

    Returns:
        处理结果
    """
    logger.info(f"开始处理任务（旧版）: {task.get('task_id', 'unknown')}")

    # 创建图应用
    graph_app = create_ingestion_graph()

    # 初始化状态
    initial_state: VideoAnalysisState = {
        "video_path": task.get("video_path", ""),
        "task": task,
        "audio_path": "",
        "video_segment_path": "",
        "transcription": "",
        "transcription_segments": [],
        "visual_summary": "",
        "visual_analysis": {},
        "face_info": [],
        "final_summary": ""
    }

    try:
        # 执行工作流
        result = await graph_app.ainvoke(initial_state)
        logger.info(f"任务处理完成")
        return {"status": "success", "result": result}
    except Exception as e:
        error_msg = f"任务处理失败: {e}"
        logger.error(error_msg)
        import traceback
        traceback.print_exc()
        return {"status": "error", "error": error_msg}


async def process_meeting_task(task: Dict[str, Any]) -> Dict[str, Any]:
    """
    处理整个会议（新版接口，使用 Send 机制）

    Args:
        task: 任务信息字典
        {
            "meeting_id": "会议ID",
            "video_paths": ["camera1.mp4", "camera2.mp4", "camera3.mp4"],
            "task_id": "任务ID（可选）"
        }

    Returns:
        处理结果
    """
    task_id = task.get('task_id', task.get('meeting_id', 'unknown'))
    logger.info(f"开始处理会议任务（Send 机制）: {task_id}")

    # 创建图应用（使用 Send 机制）
    graph_app = create_ingestion_graph_with_send()

    # 初始化状态
    initial_state: VideoAnalysisState = {
        "meeting_id": task.get("meeting_id", "unknown"),
        "video_paths": task.get("video_paths", []),
        "task": task,
        # 视角选择字段（新）
        "ppt_camera": "",
        "all_camera": "",
        "camera_selection_done": False,
        # 初始化空字段
        "audio_path": "",
        "time_slices": [],
        "current_slice": {},
        "slice_result": {},
        "slice_results": [],
        "final_summaries": [],
        "final_analyses": [],
        # 兼容旧格式
        "video_path": task.get("video_paths", [""])[0] if task.get("video_paths") else "",
        "video_segment_path": "",
        "transcription": "",
        "transcription_segments": [],
        "visual_summary": "",
        "visual_analysis": {},
        "face_info": [],
        "final_summary": ""
    }

    try:
        # 执行工作流
        result = await graph_app.ainvoke(initial_state)

        # 统计结果
        time_slices_count = len(result.get("time_slices", []))
        final_summaries_count = len(result.get("final_summaries", []))
        transcription_segments_count = len(result.get("transcription_segments", []))

        logger.info(f"✅ 会议处理完成！")
        logger.info(f"  - 时间片数量: {time_slices_count}")
        logger.info(f"  - 视觉分析结果: {final_summaries_count}")
        logger.info(f"  - 转录片段数量: {transcription_segments_count}")

        return {
            "status": "success",
            "result": result,
            "total_slices": time_slices_count
        }
    except Exception as e:
        error_msg = f"会议任务处理失败: {e}"
        logger.error(error_msg)
        import traceback
        logger.error(traceback.format_exc())
        return {"status": "error", "error": error_msg}


# =============================================================================
# Celery 任务包装函数
# =============================================================================

def run_ingestion_task_sync(task: Dict[str, Any]) -> Dict[str, Any]:
    """
    同步包装函数，用于 Celery 任务调用

    自动判断使用旧版（单视频）还是新版（多摄像头 Send 机制）

    Args:
        task: 任务信息
        {
            "video_paths": ["camera1.mp4", ...]  # 新版格式
            或
            "video_path": "video.mp4"  # 旧版格式
        }

    Returns:
        处理结果
    """
    # 在新的事件循环中运行异步任务
    loop = asyncio.new_event_loop()
    asyncio.set_event_loop(loop)
    try:
        # 判断使用新版还是旧版
        if "video_paths" in task and isinstance(task.get("video_paths"), list):
            # 新版：多摄像头 + Send 机制
            logger.info("使用新版 ingestion 工作流（Send 机制）")
            result = loop.run_until_complete(process_meeting_task(task))
        else:
            # 旧版：单视频
            logger.info("使用旧版 ingestion 工作流（向后兼容）")
            result = loop.run_until_complete(process_video_task(task))
        return result
    finally:
        loop.close()


