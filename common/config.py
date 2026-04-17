# common/config.py
"""
全局配置管理
使用 Pydantic Settings 进行类型校验和环境变量管理
"""
from pydantic_settings import BaseSettings, SettingsConfigDict
from typing import Optional
import os


class Settings(BaseSettings):
    """全局配置"""

    # ========== 项目路径 ==========
    BASE_DIR: str = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

    # ========== API 服务 ==========
    API_HOST: str = "0.0.0.0"
    API_PORT: int = 8002

    # ========== VLLM 服务 ==========
    VLM_API_BASE: str
    VLM_TIMEOUT: int = 30
    VLM_MAX_RETRIES: int = 3

    # ========== Embedding 服务 ==========
    EMBEDDING_API_BASE: str
    EMBEDDING_MODEL: str = ""
    EMBEDDING_TIMEOUT: int = 10

    # ========== Reranker 服务 ==========
    RERANKER_API_URL: str = ""
    RERANKER_MODEL: str = ""
    RERANKER_TIMEOUT: int = 120
    RERANKER_MAX_RETRIES: int = 3
    RERANKER_TOP_K: int = 5
    RERANKER_USE_LLM_FALLBACK: bool = False

    # ========== 数据库 ==========
    SQLITE_DB_PATH: str = "./meeting_records.db"
    CHROMA_DB_PATH: str = "./chroma_db"

    # ========== 媒体处理 ==========
    VIDEO_STORAGE_DIR: str = "./video_storage"
    RTSP_BASE_URL: str = "rtsp://localhost:8554"
    MEDIAMTX_HOST: str = "localhost"
    MEDIAMTX_RTSP_PORT: int = 8554
    MEDIAMTX_HTTP_PORT: int = 9997

    # ========== ASR 服务 ==========
    ASR_WS_URL: str = ""
    OFFLINE_ASR_API_BASE: str = ""
    OFFLINE_ASR_TIMEOUT: int = 600

    # ========== Celery 任务队列 ==========
    CELERY_BROKER_URL: str = "redis://localhost:6379/0"
    CELERY_RESULT_BACKEND: str = "redis://localhost:6379/1"

    # ========== LangSmith（可选）==========
    LANGSMITH_TRACING: bool = False
    LANGSMITH_ENDPOINT: Optional[str] = None
    LANGSMITH_API_KEY: Optional[str] = None
    LANGSMITH_PROJECT: Optional[str] = None

    # ========== OpenAI（用于检索）==========
    OPENAI_API_KEY: Optional[str] = None
    OPENAI_API_BASE: Optional[str] = None

    # ========== 日志 ==========
    LOG_LEVEL: str = "INFO"
    LOG_DIR: str = "./logs"

    # ========== 分析配置 ==========
    ANALYSIS_SEGMENT_DURATION: int = 20  # 离线分析片段时长（秒）
    ANALYSIS_SCAN_INTERVAL: int = 5     # 扫描间隔（秒）
    REALTIME_VIDEO_INTERVAL: float = 7.0  # 实时视频分析间隔（秒）
    SUMMARY_INTERVAL: int = 120         # 总结间隔（秒）

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=True,
        extra="ignore"  # 忽略额外的环境变量
    )

    # ========== 辅助方法 ==========

    def get_media_dir(self, camera_id: str = "") -> str:
        """获取媒体存储目录"""
        if camera_id:
            return os.path.join(self.VIDEO_STORAGE_DIR, camera_id)
        return self.VIDEO_STORAGE_DIR

    def get_rtsp_url(self, path: str = "live") -> str:
        """获取 RTSP URL"""
        return f"rtsp://{self.MEDIAMTX_HOST}:{self.MEDIAMTX_RTSP_PORT}/{path}"

    def get_mediamtx_api_url(self, path: str = "") -> str:
        """获取 MediaMTX API URL"""
        base = f"http://{self.MEDIAMTX_HOST}:{self.MEDIAMTX_HTTP_PORT}"
        return f"{base}/{path}" if path else base


# 全局单例
settings = Settings()
