# services/__init__.py
"""
外部服务交互层
"""
from .vllm_client import VLLMClient, get_vllm_client
from .embedding_client import EmbeddingClient, get_embedding_client
from .vector_db import VectorDBService, get_vector_db
from .asr_client import ASRClient, ASRClientManager, get_asr_manager
from .sync_service import SyncService, get_sync_service

__all__ = [
    "VLLMClient",
    "get_vllm_client",
    "EmbeddingClient",
    "get_embedding_client",
    "VectorDBService",
    "get_vector_db",
    "ASRClient",
    "ASRClientManager",
    "get_asr_manager",
    "SyncService",
    "get_sync_service",
]
