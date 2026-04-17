#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
离线 ASR 服务（说话人分离 + 语音识别）

这是一个独立的 HTTP 服务，用于离线音频转录。
使用 Cam++ 进行说话人分离，FunASR-Nano 进行语音识别。
"""

from .service import OfflineASRService, get_offline_asr_service
from .config import OfflineASRConfig

__all__ = [
    "OfflineASRService",
    "get_offline_asr_service",
    "OfflineASRConfig"
]

__version__ = "1.0.0"
