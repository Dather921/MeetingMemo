# common/exceptions.py
"""
自定义异常类
"""


class MeetingRecordSystemError(Exception):
    """系统基础异常"""
    pass


class DatabaseError(MeetingRecordSystemError):
    """数据库错误"""
    pass


class VectorDBError(MeetingRecordSystemError):
    """向量数据库错误"""
    pass


class VideoProcessingError(MeetingRecordSystemError):
    """视频处理错误"""
    pass


class AudioProcessingError(MeetingRecordSystemError):
    """音频处理错误"""
    pass


class AIServiceError(MeetingRecordSystemError):
    """AI 服务调用错误"""
    pass


class VLLMError(AIServiceError):
    """VLLM 服务错误"""
    pass


class EmbeddingError(AIServiceError):
    """Embedding 服务错误"""
    pass


class ASRError(AIServiceError):
    """ASR 服务错误"""
    pass


class TaskQueueError(MeetingRecordSystemError):
    """任务队列错误"""
    pass


class ConfigurationError(MeetingRecordSystemError):
    """配置错误"""
    pass
