# media_engine/stream_client.py
"""
流媒体客户端 - 使用 PyAV
封装 RTSP/WebRTC 流的拉取和处理
"""
import av
import asyncio
import threading
import queue
import logging
from typing import Optional, Dict, Callable, Any
from pathlib import Path
from common.config import settings
from common.logger import get_logger
from common.exceptions import VideoProcessingError

logger = get_logger(__name__)


class RTSPClient:
    """
    RTSP 流客户端

    使用 PyAV 从 RTSP 流中拉取视频和音频数据
    """

    def __init__(
        self,
        rtsp_url: Optional[str] = None,
        transport: str = "tcp",
        stimeout: int = 5000000,
        buffer_size: int = 1024000
    ):
        """
        初始化 RTSP 客户端

        Args:
            rtsp_url: RTSP URL，如果不指定则使用默认配置
            transport: 传输协议 (tcp/udp)
            stimeout: 超时时间（微秒）
            buffer_size: 缓冲区大小
        """
        self.rtsp_url = rtsp_url or settings.get_rtsp_url()
        self.transport = transport
        self.stimeout = stimeout
        self.buffer_size = buffer_size

        self.container: Optional[av.container.InputContainer] = None
        self.running = False
        self.video_queue: queue.Queue = queue.Queue(maxsize=100)
        self.audio_queue: queue.Queue = queue.Queue(maxsize=1000)

    def connect(self) -> bool:
        """
        连接到 RTSP 流

        Returns:
            连接是否成功
        """
        try:
            logger.info(f"连接到 RTSP 流: {self.rtsp_url}")

            options = {
                'rtsp_transport': self.transport,
                'stimeout': str(self.stimeout),
                'buffer_size': str(self.buffer_size)
            }

            self.container = av.open(
                self.rtsp_url,
                options=options
            )

            logger.info("RTSP 连接成功")
            return True

        except Exception as e:
            logger.error(f"RTSP 连接失败: {e}")
            return False

    def get_stream_info(self) -> Dict[str, Any]:
        """
        获取流信息

        Returns:
            流信息字典
        """
        if not self.container:
            raise VideoProcessingError("未连接到流")

        info = {
            "has_video": len(self.container.streams.video) > 0,
            "has_audio": len(self.container.streams.audio) > 0,
            "video_streams": [],
            "audio_streams": []
        }

        # 视频流信息
        for stream in self.container.streams.video:
            info["video_streams"].append({
                "index": stream.index,
                "codec": stream.codec_context.name,
                "width": stream.codec_context.width,
                "height": stream.codec_context.height,
                "fps": stream.average_rate
            })

        # 音频流信息
        for stream in self.container.streams.audio:
            info["audio_streams"].append({
                "index": stream.index,
                "codec": stream.codec_context.name,
                "sample_rate": stream.codec_context.sample_rate,
                "channels": stream.codec_context.channels
            })

        return info

    def start_streams(self, video_enabled: bool = True, audio_enabled: bool = True):
        """
        启动流读取

        Args:
            video_enabled: 是否启用视频流
            audio_enabled: 是否启用音频流
        """
        if not self.container:
            raise VideoProcessingError("未连接到流")

        self.running = True

        # 启动视频读取线程
        if video_enabled and self.container.streams.video:
            video_thread = threading.Thread(
                target=self._read_video_stream,
                daemon=True
            )
            video_thread.start()
            logger.info("视频读取线程已启动")

        # 启动音频读取线程
        if audio_enabled and self.container.streams.audio:
            audio_thread = threading.Thread(
                target=self._read_audio_stream,
                daemon=True
            )
            audio_thread.start()
            logger.info("音频读取线程已启动")

    def _read_video_stream(self):
        """读取视频流（在独立线程中运行）"""
        try:
            video_stream = self.container.streams.video[0]
            logger.info("开始读取视频流")

            for packet in self.container.demux(video_stream):
                if not self.running:
                    logger.info("停止读取视频流")
                    break

                for frame in packet.decode():
                    if not self.running:
                        break

                    try:
                        # 非阻塞放入队列
                        self.video_queue.put_nowait(frame)
                    except queue.Full:
                        # 队列满，丢弃最旧的帧
                        try:
                            self.video_queue.get_nowait()
                            self.video_queue.put_nowait(frame)
                        except queue.Empty:
                            pass

        except Exception as e:
            logger.error(f"读取视频流异常: {e}")

    def _read_audio_stream(self):
        """读取音频流（在独立线程中运行）"""
        try:
            audio_stream = self.container.streams.audio[0]
            logger.info("开始读取音频流")

            for packet in self.container.demux(audio_stream):
                if not self.running:
                    logger.info("停止读取音频流")
                    break

                try:
                    # 音频不能丢，阻塞放入
                    self.audio_queue.put(packet, block=True, timeout=1)
                except queue.Full:
                    logger.warning("音频队列满，丢弃音频包")

        except Exception as e:
            logger.error(f"读取音频流异常: {e}")

    def get_video_frame(self, timeout: float = 1.0) -> Optional[av.VideoFrame]:
        """
        获取一帧视频

        Args:
            timeout: 超时时间（秒）

        Returns:
            VideoFrame 或 None
        """
        try:
            return self.video_queue.get(block=True, timeout=timeout)
        except queue.Empty:
            return None

    def get_audio_packet(self, timeout: float = 1.0) -> Optional[av.Packet]:
        """
        获取一个音频包

        Args:
            timeout: 超时时间（秒）

        Returns:
            Packet 或 None
        """
        try:
            return self.audio_queue.get(block=True, timeout=timeout)
        except queue.Empty:
            return None

    def stop(self):
        """停止读取并关闭连接"""
        logger.info("停止 RTSP 客户端")
        self.running = False

        if self.container:
            self.container.close()
            self.container = None

        # 清空队列
        while not self.video_queue.empty():
            try:
                self.video_queue.get_nowait()
            except queue.Empty:
                break

        while not self.audio_queue.empty():
            try:
                self.audio_queue.get_nowait()
            except queue.Empty:
                break


class StreamSnapshot:
    """流快照管理器"""

    def __init__(self):
        self.latest_frames: Dict[str, av.VideoFrame] = {}
        self.lock = threading.Lock()

    def update(self, camera_id: str, frame: av.VideoFrame):
        """更新指定摄像头的最新帧"""
        with self.lock:
            self.latest_frames[camera_id] = frame

    def get(self, camera_id: str) -> Optional[av.VideoFrame]:
        """获取指定摄像头的最新帧"""
        with self.lock:
            return self.latest_frames.get(camera_id)

    def get_all(self) -> Dict[str, av.VideoFrame]:
        """获取所有摄像头的最新帧"""
        with self.lock:
            return self.latest_frames.copy()

    def to_pil_images(self) -> Dict[str, Any]:
        """转换为 PIL Image"""
        from PIL import Image

        with self.lock:
            return {
                camera_id: frame.to_image()
                for camera_id, frame in self.latest_frames.items()
            }


class MultiStreamClient:
    """
    多流客户端管理器

    管理多个 RTSP 流的连接和数据读取
    """

    def __init__(self):
        self.clients: Dict[str, RTSPClient] = {}
        self.snapshot = StreamSnapshot()
        self.running = False

    def add_stream(
        self,
        camera_id: str,
        rtsp_url: str,
        auto_start: bool = True
    ) -> bool:
        """
        添加一个流

        Args:
            camera_id: 摄像头 ID
            rtsp_url: RTSP URL
            auto_start: 是否自动启动

        Returns:
            是否添加成功
        """
        if camera_id in self.clients:
            logger.warning(f"摄像头 {camera_id} 已存在")
            return False

        client = RTSPClient(rtsp_url=rtsp_url)

        if not client.connect():
            logger.error(f"连接摄像头 {camera_id} 失败")
            return False

        self.clients[camera_id] = client
        logger.info(f"添加摄像头 {camera_id}: {rtsp_url}")

        if auto_start:
            client.start_streams()

        return True

    def remove_stream(self, camera_id: str):
        """移除一个流"""
        if camera_id in self.clients:
            self.clients[camera_id].stop()
            del self.clients[camera_id]
            logger.info(f"移除摄像头 {camera_id}")

    def get_stream_info(self, camera_id: str) -> Optional[Dict]:
        """获取流信息"""
        client = self.clients.get(camera_id)
        if client:
            return client.get_stream_info()
        return None

    def get_all_stream_info(self) -> Dict[str, Dict]:
        """获取所有流信息"""
        return {
            camera_id: client.get_stream_info()
            for camera_id, client in self.clients.items()
        }

    def stop_all(self):
        """停止所有流"""
        logger.info("停止所有流")
        for client in self.clients.values():
            client.stop()
        self.clients.clear()
