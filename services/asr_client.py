# services/asr_client.py
"""
ASR（语音识别）WebSocket 客户端
封装与 ASR 服务的 WebSocket 通信
"""
import websocket
import threading
import logging
import json
from typing import Callable, Optional
from common.config import settings
from common.logger import get_logger
from common.exceptions import ASRError

logger = get_logger(__name__)


class ASRClient:
    """ASR WebSocket 客户端"""

    def __init__(
        self,
        ws_url: Optional[str] = None,
        on_hot_result: Optional[Callable] = None,
        on_cold_result: Optional[Callable] = None
    ):
        """
        初始化 ASR 客户端

        Args:
            ws_url: WebSocket URL，默认从配置读取
            on_hot_result: 热结果回调函数（实时流式结果）
            on_cold_result: 冷结果回调函数（最终确定的结果）
        """
        self.ws_url = ws_url or settings.ASR_WS_URL
        self.on_hot_result = on_hot_result
        self.on_cold_result = on_cold_result
        self.connected = False
        self.websocket: Optional[websocket.WebSocketApp] = None
        self.ws_thread: Optional[threading.Thread] = None

    def connect(self) -> None:
        """连接到 ASR 服务"""
        logger.info(f"正在连接到 ASR 服务: {self.ws_url}")

        self.websocket = websocket.WebSocketApp(
            self.ws_url,
            on_open=self._on_open,
            on_message=self._on_message,
            on_error=self._on_error,
            on_close=self._on_close
        )

        # 启动 WebSocket 连接线程
        self.ws_thread = threading.Thread(target=self.websocket.run_forever, daemon=True)
        self.ws_thread.start()

    def _on_open(self, ws):
        """WebSocket 连接打开回调"""
        logger.info(f"WebSocket 连接已打开: {self.ws_url}")
        self.connected = True

    def _on_message(self, ws, message):
        """
        WebSocket 消息回调

        Args:
            ws: WebSocket 对象
            message: 收到的消息
        """
        try:
            result = json.loads(message)
            logger.debug(f"收到 ASR 结果: {result}")

            if result.get("type") == "hot":
                # 处理热结果
                if self.on_hot_result:
                    self.on_hot_result(result)

            elif result.get("type") == "cold":
                # 处理冷结果
                if self.on_cold_result:
                    self.on_cold_result(result)

        except json.JSONDecodeError as e:
            logger.error(f"解析 ASR 消息失败: {e}")
        except Exception as e:
            logger.error(f"处理 ASR 消息失败: {e}")

    def _on_error(self, ws, error):
        """WebSocket 错误回调"""
        logger.error(f"WebSocket 错误: {error}")

    def _on_close(self, ws, close_status_code, close_msg):
        """WebSocket 关闭回调"""
        logger.info(f"WebSocket 连接已关闭: {close_status_code}, {close_msg}")
        self.connected = False

    def send_audio(self, audio_bytes: bytes) -> None:
        """
        发送音频数据到 ASR 服务

        Args:
            audio_bytes: 音频数据（bytes）

        Raises:
            ASRError: 连接未建立或发送失败
        """
        if not self.connected:
            raise ASRError("WebSocket 未连接，无法发送音频数据")

        try:
            self.websocket.send(audio_bytes, opcode=websocket.ABNF.OPCODE_BINARY)
        except Exception as e:
            logger.error(f"发送音频数据失败: {e}")
            raise ASRError(f"发送音频数据失败: {e}")

    def send_audio_float32(self, audio_array) -> None:
        """
        发送 float32 格式的音频数据

        Args:
            audio_array: numpy array，float32 格式，范围 -1.0 到 1.0

        Raises:
            ASRError: 发送失败
        """
        import numpy as np

        # 将 float32（范围 -1.0 到 1.0）转换为 int16（范围 -32768 到 32767）
        audio_int16 = (audio_array * 32767).astype(np.int16)
        audio_bytes = audio_int16.tobytes()

        self.send_audio(audio_bytes)

    def close(self) -> None:
        """关闭 WebSocket 连接"""
        if self.websocket:
            self.websocket.close()
        self.connected = False
        logger.info("ASR WebSocket 连接已关闭")

    def is_connected(self) -> bool:
        """检查是否已连接"""
        return self.connected


class ASRClientManager:
    """ASR 客户端管理器（支持多实例）"""

    def __init__(self):
        self.clients: dict = {}

    def get_client(
        self,
        client_id: str = "default",
        ws_url: Optional[str] = None,
        on_hot_result: Optional[Callable] = None,
        on_cold_result: Optional[Callable] = None
    ) -> ASRClient:
        """
        获取或创建 ASR 客户端

        Args:
            client_id: 客户端 ID
            ws_url: WebSocket URL
            on_hot_result: 热结果回调
            on_cold_result: 冷结果回调

        Returns:
            ASRClient 实例
        """
        if client_id not in self.clients:
            client = ASRClient(ws_url, on_hot_result, on_cold_result)
            client.connect()
            self.clients[client_id] = client
            logger.info(f"创建 ASR 客户端: {client_id}")

        return self.clients[client_id]

    def close_client(self, client_id: str = "default") -> None:
        """关闭指定客户端"""
        if client_id in self.clients:
            self.clients[client_id].close()
            del self.clients[client_id]
            logger.info(f"关闭 ASR 客户端: {client_id}")

    def close_all(self) -> None:
        """关闭所有客户端"""
        for client_id in list(self.clients.keys()):
            self.close_client(client_id)


# 全局单例
_asr_manager: Optional[ASRClientManager] = None


def get_asr_manager() -> ASRClientManager:
    """获取 ASR 管理器单例"""
    global _asr_manager
    if _asr_manager is None:
        _asr_manager = ASRClientManager()
    return _asr_manager
