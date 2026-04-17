#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
离线 ASR 服务配置
"""


class OfflineASRConfig:
    """离线 ASR 服务配置"""

    # GPU 配置
    CUDA_VISIBLE_DEVICES = "1"  # 使用 GPU 1
    DEVICE = "cuda:0"  # 逻辑设备（CUDA_VISIBLE_DEVICES 映射后）

    # 模型配置
    DIARIZATION_MODEL = "iic/speech_campplus_speaker-diarization_common"
    ASR_MODEL = "FunAudioLLM/Fun-ASR-Nano-2512"

    # 并发配置
    MAX_WORKERS = 2  # 最大并发数（推荐 1-2）
    BATCH_SIZE = 8  # ASR 批量推理大小（推荐 4-16，根据显存调整）

    # API 配置
    API_HOST = "0.0.0.0"
    API_PORT = 8003

    # 音频配置
    SAMPLE_RATE = 16000  # 采样率
    CHANNELS = 1  # 单声道
    AUDIO_FORMAT = "wav"  # 音频格式

    # 临时文件配置
    TEMP_DIR = "/tmp/offline_asr"
