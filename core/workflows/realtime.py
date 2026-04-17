# core/workflows/realtime.py
"""
实时分析工作流
从 stream_analysis.py 迁移而来，负责实时流分析和结果推送
"""
import os
os.environ['HF_ENDPOINT'] = 'https://hf-mirror.com'

import re
import time
import json
import base64
import queue
import threading
import logging
import numpy as np
import websocket
from typing import Dict, List, Any, Optional
from PIL import Image
from io import BytesIO
from collections import deque

import av

from dotenv import load_dotenv
from common.logger import get_logger
from common.config import settings
from services.vllm_client import get_vllm_client

# 导入 Prompt
from core.prompts import (
    PROFILING_PROMPT_BASE,
    PROFILING_PROMPT_WITH_MEMORY,
    REALTIME_VIDEO_TRANSCRIPTION_PROMPT
)

logger = get_logger(__name__)

# =============================================================================
# 全局单例模型实例
# =============================================================================

_VIDEO_MODEL_INSTANCE = None
_AUDIO_MODEL_INSTANCE = None


def init_models():
    """
    初始化模型单例

    Returns:
        (video_processor, audio_processor) 模型实例元组
    """
    global _VIDEO_MODEL_INSTANCE, _AUDIO_MODEL_INSTANCE

    # 初始化视频模型
    if _VIDEO_MODEL_INSTANCE is None:
        logger.info("开始加载视频分析模型单例...")
        _VIDEO_MODEL_INSTANCE = VideoModelProcessor()
        logger.info("视频分析模型单例加载完成")

    # 初始化音频模型（可选）
    if _AUDIO_MODEL_INSTANCE is None:
        try:
            from funasr import AutoModel
            logger.info("开始加载音频分析模型单例...")
            _AUDIO_MODEL_INSTANCE = FunASRStreamingProcessor()
            logger.info("音频分析模型单例加载完成")
        except Exception as e:
            logger.warning(f"音频模型加载失败: {e}")
            _AUDIO_MODEL_INSTANCE = None

    return _VIDEO_MODEL_INSTANCE, _AUDIO_MODEL_INSTANCE


# =============================================================================
# 视频分析模型处理器
# =============================================================================

class VideoModelProcessor:
    """视频分析模型类，使用VLLM服务"""

    def __init__(self):
        """初始化视频分析模型，配置VLLM服务"""
        self.is_initialized = False
        self.vllm_api_url = settings.VLM_API_BASE

        try:
            # 简化初始化
            self.is_initialized = True
            logger.info("视频分析模型初始化成功，使用VLLM服务")
        except Exception as e:
            logger.error(f"视频分析模型初始化失败: {str(e)}")
            self.is_initialized = False

    def generate(self, images: List[Image.Image], prompt: str) -> str:
        """
        使用VLLM服务生成图像描述

        Args:
            images: PIL.Image.Image 列表
            prompt: 提示文本

        Returns:
            生成的描述文本
        """
        if not self.is_initialized:
            return "模型未初始化，无法生成描述"

        try:
            # 将 PIL Image 转换为 base64 格式
            content_list = []
            for idx, image in enumerate(images):
                buffered = BytesIO()
                image.save(buffered, format="JPEG")
                img_base64 = base64.b64encode(buffered.getvalue()).decode('utf-8')
                content_list.append({
                    "type": "image_url",
                    "image_url": {"url": f"data:image/jpeg;base64,{img_base64}"}
                })

            # 添加文本 prompt
            content_list.append({
                "type": "text",
                "text": prompt
            })

            messages = [{
                "role": "user",
                "content": content_list
            }]

            # 构造请求 payload
            payload = {
                "messages": messages,
                "max_tokens": 256,
                "temperature": 0.8,
                "chat_template_kwargs": {"enable_thinking": False}
            }

            headers = {"Content-Type": "application/json"}

            # 发送请求到 VLLM 服务
            import requests
            response = requests.post(self.vllm_api_url, headers=headers, json=payload, timeout=30)
            response.raise_for_status()
            result = response.json()

            # 解析结果
            generated_text = result.get('choices', [{}])[0].get('message', {}).get('content')
            if not generated_text:
                logger.warning("VLLM 返回内容为空，可能 token 额度不足")
                return ""
            return generated_text

        except Exception as e:
            logger.error(f"调用VLLM服务生成描述失败: {e}")
            return f"分析失败: {str(e)}"


# =============================================================================
# 音频流式处理器（保留老代码）
# =============================================================================

class FunASRStreamingProcessor:
    """
    [重构版] 极简流式处理器
    逻辑：ASR 持续吐字 + Cam++ 独立每秒采样 + 标点触发结算
    """

    def __init__(self):
        try:
            logger.info(">>> 音频处理部分加载 (ASR + Periodic Speaker ID)...")
            self.device = "cuda:0"

            # --- 1. ASR 模型 (SenseVoice) ---
            self.asr_model = None  # 暂时禁用，需要时再加载

            # --- 2. 标点模型 (CT-Transformer) ---
            self.punc_model = None  # 暂时禁用

            # --- 3. 声纹模型 (Cam++) ---
            self.sv_model = None  # 暂时禁用

            logger.info("✅ 音频处理器初始化完成（模型延迟加载）")
        except Exception as e:
            logger.error(f"音频处理器初始化失败: {e}")
            self.asr_model = None
            self.punc_model = None
            self.sv_model = None


# =============================================================================
# 会议记忆管理（实时侧写增强）
# =============================================================================

class MeetingMemory:
    """会议记忆管理类"""

    def __init__(self, window_minutes: int = 7):
        """初始化会议记忆"""
        self.recent_history = []  # 短期记忆：最近 N 分钟
        self.window_minutes = window_minutes
        self.window_seconds = window_minutes * 60

        self.key_events = []  # 长期记忆：关键事件
        self.participant_cards = {}  # 参会人卡片

        logger.info(f"会议记忆初始化完成，窗口大小: {window_minutes} 分钟")

    def update(self, analysis_result: str, timestamp: float) -> None:
        """更新记忆"""
        # 1. 添加到短期记忆
        self.recent_history.append({
            "timestamp": timestamp,
            "summary": analysis_result
        })

        # 2. 清理过期记忆
        cutoff_time = timestamp - self.window_seconds
        self.recent_history = [m for m in self.recent_history if m["timestamp"] > cutoff_time]

        # 3. 检测关键事件
        if self._detect_key_event(analysis_result):
            self.key_events.append({
                "timestamp": timestamp,
                "description": analysis_result,
                "event_type": self._classify_event(analysis_result)
            })

        # 4. 更新参会人卡片
        self._update_participant_cards(analysis_result, timestamp)

    def _detect_key_event(self, text: str) -> bool:
        """检测是否为关键事件"""
        keywords = {
            "争议": ["质疑", "反对", "争议"],
            "决策": ["决定", "确定", "同意"],
            "阶段": ["休息", "暂停", "开始"]
        }
        return any(word in text for words in keywords.values() for word in words)

    def _classify_event(self, text: str) -> str:
        """分类关键事件"""
        if any(word in text for word in ["质疑", "反对", "争议"]):
            return "争议"
        elif any(word in text for word in ["决定", "确定", "同意"]):
            return "决策"
        else:
            return "其他"

    def _update_participant_cards(self, text: str, timestamp: float) -> None:
        """更新参会人卡片"""
        names = re.findall(r'[张李王刘陈杨赵黄周吴][一-龥]{1,2}', text)
        for name in names:
            if name not in self.participant_cards:
                self.participant_cards[name] = {
                    "name": name,
                    "speak_count": 0,
                    "first_seen": timestamp,
                    "last_seen": timestamp
                }
            self.participant_cards[name]["last_seen"] = timestamp
            if any(keyword in text for keyword in ["发言", "讲解"]):
                self.participant_cards[name]["speak_count"] += 1

    def format_for_prompt(self) -> str:
        """格式化为 Prompt 可用的文本"""
        if not self.recent_history:
            return "（暂无历史记录）"

        memory_parts = ["【最近进展】"]
        for record in self.recent_history[-3:]:
            time_str = self._format_timestamp(record["timestamp"])
            memory_parts.append(f"- {time_str}: {record['summary']}")

        return "\n".join(memory_parts)

    def _format_timestamp(self, seconds: float) -> str:
        """将秒数转换为时间字符串"""
        minutes = int(seconds // 60)
        secs = int(seconds % 60)
        return f"{minutes:02d}:{secs:02d}"


# =============================================================================
# 实时分析服务
# =============================================================================

class RealtimeAnalysisService:
    """
    实时分析服务
    从 StreamAnalysisService 重构而来，使用新架构
    """

    def __init__(self, stream_config: Dict[str, str]):
        """
        初始化实时分析服务

        Args:
            stream_config: 流配置字典，例如 {"ppt": "rtsp://...", "angle1": "rtsp://..."}
        """
        # 初始化模型
        _VIDEO_MODEL_INSTANCE, _AUDIO_MODEL_INSTANCE = init_models()
        self.video_processor = _VIDEO_MODEL_INSTANCE
        # 注意：不再使用 audio_processor，而是通过 WebSocket 调用 ASR 服务器

        # 会议记忆
        self.memory = MeetingMemory(window_minutes=7)
        self.start_time = 0
        self.analysis_count = 0

        # 流配置
        self.stream_config = stream_config
        self.running = False

        # 帧缓存
        self.latest_frames = {}
        self.frames_lock = threading.Lock()
        self.previous_frames = {}

        # 队列
        self.audio_queue = queue.Queue(maxsize=100000)
        self.result_queue = queue.Queue(maxsize=100)

        # 分析间隔
        self.video_interval = 7.0  # 视频分析间隔（秒）

        # ASR WebSocket 客户端
        self.asr_ws_url = settings.ASR_WS_URL
        self.asr_ws = None
        self.asr_connected = False
        self.asr_results = []  # 存储 ASR 结果

        logger.info(f"实时分析服务初始化完成，监控 {len(stream_config)} 个流")
        logger.info(f"ASR 服务器地址: {self.asr_ws_url}")

    def _on_ws_open(self, ws):
        """WebSocket 连接打开回调"""
        logger.info(f"ASR WebSocket 连接已打开: {self.asr_ws_url}")
        self.asr_connected = True

    def _on_ws_message(self, ws, message):
        """WebSocket 消息回调"""
        try:
            result = json.loads(message)
            logger.debug(f"收到 ASR 结果: {result}")

            # 存储 ASR 结果
            self.asr_results.append(result)

            # 如果是热路径结果，推送到结果队列
            if result.get('type') == 'hot':
                output = {
                    "type": "audio_analysis",
                    "timestamp": time.time(),
                    "data": result
                }
                if not self.result_queue.full():
                    self.result_queue.put(output)
                    logger.info(f"[ASR] [{result.get('speaker', 'Unknown')}] {result.get('text', '')}")

        except Exception as e:
            logger.error(f"处理 WebSocket 消息失败: {e}")

    def _on_ws_error(self, ws, error):
        """WebSocket 错误回调"""
        logger.error(f"ASR WebSocket 错误: {error}")
        self.asr_connected = False

    def _on_ws_close(self, ws, close_status_code, close_msg):
        """WebSocket 关闭回调"""
        logger.warning(f"ASR WebSocket 连接已关闭: {close_status_code}, {close_msg}")
        self.asr_connected = False

    def _connect_asr(self):
        """连接到 ASR WebSocket 服务器"""
        logger.info(f"正在连接 ASR 服务器: {self.asr_ws_url}")

        self.asr_ws = websocket.WebSocketApp(
            self.asr_ws_url,
            on_open=self._on_ws_open,
            on_message=self._on_ws_message,
            on_error=self._on_ws_error,
            on_close=self._on_ws_close
        )

        # 在后台线程中运行 WebSocket
        self.asr_thread = threading.Thread(target=self.asr_ws.run_forever, daemon=True)
        self.asr_thread.start()

        # 等待连接建立
        for _ in range(20):
            if self.asr_connected:
                break
            time.sleep(0.5)
        else:
            logger.warning("无法连接到 ASR 服务器，音频处理将被跳过")

    def start(self):
        """启动实时分析"""
        self.running = True
        self.start_time = time.time()

        # 连接 ASR 服务器
        try:
            self._connect_asr()
        except Exception as e:
            logger.error(f"连接 ASR 服务器失败: {e}")
            logger.warning("将继续运行，但音频处理将被禁用")

        # 启动 RTSP 流读取线程
        for name, url in self.stream_config.items():
            t = threading.Thread(target=self._demux_single_worker, args=(name, url), daemon=True)
            t.start()

        # 启动视频分析线程
        video_thread = threading.Thread(target=self._video_work, daemon=True)
        video_thread.start()

        # 启动音频处理线程
        audio_thread = threading.Thread(target=self._audio_worker, daemon=True)
        audio_thread.start()

        logger.info("实时分析服务已启动")

    def stop(self):
        """停止实时分析"""
        logger.info("正在停止实时分析服务...")
        self.running = False

        # 关闭 ASR WebSocket 连接
        if self.asr_ws:
            try:
                self.asr_ws.close()
            except Exception as e:
                logger.error(f"关闭 ASR WebSocket 失败: {e}")

            # 等待 run_forever 线程退出，避免残留线程影响下次连接
            if self.asr_thread and self.asr_thread.is_alive():
                self.asr_thread.join(timeout=3.0)
                if self.asr_thread.is_alive():
                    logger.warning("ASR WebSocket 线程未能在 3s 内退出")

        # 彻底清理状态
        self.asr_ws = None
        self.asr_connected = False
        self.asr_results.clear()
        self.asr_thread = None

        logger.info("实时分析服务已停止")

    def _demux_single_worker(self, name: str, url: str):
        """
        RTSP 流解复用工作线程

        Args:
            name: 流名称
            url: RTSP URL
        """
        logger.info(f"[{name}] 开始连接 RTSP 流: {url}")
        container = None
        CACHE_UPDATE_INTERVAL = 0.5
        last_cache_time = 0

        try:
            # 使用 PyAV 打开 RTSP 流
            container = av.open(
                url,
                options={
                    'rtsp_transport': 'tcp',
                    'stimeout': '5000000',
                    'buffer_size': '1024000'
                }
            )

            # 获取流对象
            video_stream = container.streams.video[0]
            audio_stream = None
            if 'ppt' in name and container.streams.audio:
                audio_stream = container.streams.audio[0]

            if audio_stream:
                logger.info(f"检测到音频流: {audio_stream.codec_context.name}")

            logger.info("流连接成功，开始处理包...")

            streams_to_demux = [video_stream]
            if audio_stream:
                streams_to_demux.append(audio_stream)

            # 循环读取数据包
            for packet in container.demux(*streams_to_demux):
                if not self.running:
                    break

                # 处理视频包
                if packet.stream.type == 'video':
                    for frame in packet.decode():
                        current_time = time.time()
                        if current_time - last_cache_time > CACHE_UPDATE_INTERVAL:
                            last_cache_time = current_time
                            img = frame.to_image()

                            with self.frames_lock:
                                self.latest_frames[name] = img

                            break

                # 处理音频包
                elif packet.stream.type == 'audio':
                    for frame in packet.decode():
                        self.audio_queue.put(frame, block=False)

        except Exception as e:
            logger.error(f"RTSP 拉流发生错误: {e}")
        finally:
            if container:
                container.close()
            logger.info(f"[{name}] RTSP 连接断开")

    def _video_work(self):
        """视频处理工作线程"""
        logger.info("视频处理线程启动")

        while self.running:
            try:
                start_time = time.time()

                # 确定视频流顺序：PPT流优先
                target_order = [k for k in self.stream_config.keys() if 'ppt' in k] + \
                           [k for k in self.stream_config.keys() if 'ppt' not in k]

                # 准备当前帧
                current_images = []
                with self.frames_lock:
                    for name in target_order:
                        if name in self.latest_frames:
                            current_images.append(self.latest_frames[name])

                if not current_images:
                    logger.debug("没有可用的视频帧，跳过本轮分析")
                    time.sleep(1)
                    continue

                # 选择 Prompt
                if self.analysis_count == 0 or not self.previous_frames:
                    prompt = PROFILING_PROMPT_BASE.format(num_cameras=len(current_images))
                else:
                    memory_text = self.memory.format_for_prompt()
                    prompt = PROFILING_PROMPT_WITH_MEMORY.format(
                        num_cameras=len(current_images),
                        memory=memory_text
                    )

                # 调用视频分析
                result = self.video_processor.generate(current_images, prompt)
                logger.info(f"视频分析结果: {result}")

                # 推送结果到队列
                output = {
                    "type": "video_analysis",
                    "timestamp": time.time(),
                    "data": result
                }

                if not self.result_queue.full():
                    self.result_queue.put(output)

                # 更新记忆
                current_timestamp = time.time() - self.start_time
                self.memory.update(result, current_timestamp)

                # 更新上一轮帧缓存
                with self.frames_lock:
                    self.previous_frames = self.latest_frames.copy()

                # 增加分析计数
                self.analysis_count += 1

            except Exception as e:
                logger.error(f"视频推理出错: {e}")

            # 等待下一次分析
            time_to_wait = self.video_interval - (time.time() - start_time)
            if time_to_wait > 0:
                time.sleep(time_to_wait)

    def _audio_worker(self):
        """音频工作线程 - 发送音频数据到 ASR 服务器"""
        logger.info("音频处理线程启动")

        resampler = av.AudioResampler(format='flt', layout='mono', rate=16000)

        while self.running:
            try:
                frame = self.audio_queue.get(timeout=1)

                # 重采样
                resampled_frames = resampler.resample(frame)
                if not resampled_frames:
                    continue

                for r_frame in resampled_frames:
                    audio_float = r_frame.to_ndarray().flatten()

                    # 发送音频数据到 ASR 服务器
                    if self.asr_connected and self.asr_ws:
                        try:
                            # 将 float32 (-1.0 到 1.0) 转换为 int16 (-32768 到 32767)
                            audio_int16 = (audio_float * 32767).astype(np.int16)
                            audio_bytes = audio_int16.tobytes()

                            # 发送到 WebSocket
                            self.asr_ws.send(audio_bytes, opcode=websocket.ABNF.OPCODE_BINARY)
                        except Exception as e:
                            logger.error(f"发送音频数据到 ASR 服务器失败: {e}")
                            self.asr_connected = False

            except queue.Empty:
                continue
            except Exception as e:
                logger.error(f"音频处理出错: {e}")

    def get_result(self) -> Optional[Dict[str, Any]]:
        """
        获取最新的分析结果

        Returns:
            分析结果字典，如果没有则返回 None
        """
        try:
            return self.result_queue.get_nowait()
        except queue.Empty:
            return None


# =============================================================================
# 工厂函数
# =============================================================================

def create_realtime_service(stream_config: Dict[str, str]) -> RealtimeAnalysisService:
    """
    创建实时分析服务

    Args:
        stream_config: 流配置字典

    Returns:
        RealtimeAnalysisService 实例
    """
    return RealtimeAnalysisService(stream_config)
