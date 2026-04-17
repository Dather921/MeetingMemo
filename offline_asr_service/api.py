#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
离线 ASR 服务 - HTTP API

提供 REST API 接口供其他服务调用。
"""
import os
import sys
import tempfile
from typing import Optional

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, UploadFile, File, Form, HTTPException
from fastapi.responses import JSONResponse

from offline_asr_service.service import get_offline_asr_service
from common.logger import get_logger

logger = get_logger(__name__)

# 创建 FastAPI 应用
app = FastAPI(
    title="离线 ASR 服务",
    description="带说话人识别的离线语音识别服务",
    version="1.0.0"
)

# 配置 GPU
os.environ["CUDA_VISIBLE_DEVICES"] = "1"


@app.on_event("startup")
async def startup_event():
    """服务启动时初始化模型"""
    logger.info("=" * 60)
    logger.info("离线 ASR 服务启动中...")
    logger.info("=" * 60)
    logger.info("")

    try:
        service = get_offline_asr_service()
        logger.info("✅ 服务初始化成功")
        logger.info("")
    except Exception as e:
        logger.error(f"❌ 服务初始化失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        raise


@app.get("/")
async def root():
    """根路径"""
    return {
        "service": "离线 ASR 服务",
        "version": "1.0.0",
        "status": "running",
        "endpoints": {
            "/transcribe": "POST - 上传音频文件进行转录",
            "/health": "GET - 健康检查"
        }
    }


@app.get("/health")
async def health():
    """健康检查"""
    return {
        "status": "healthy",
        "service": "offline-asr"
    }


@app.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(..., description="音频文件（支持 wav, mp3, m4a 等）"),
    num_speakers: Optional[int] = Form(None, description="说话人数量（可选）")
):
    """
    转录音频并识别说话人

    Args:
        file: 上传的音频文件
        num_speakers: 说话人数量（可选）

    Returns:
        {
            "status": "success",
            "data": [
                {
                    "speaker": "SPEAKER_00",
                    "start": 0.0,
                    "end": 3.5,
                    "text": "这是第一句话"
                },
                ...
            ]
        }
    """
    # 检查文件扩展名
    if not file.filename:
        raise HTTPException(status_code=400, detail="文件名不能为空")

    # 保存上传的文件
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_file:
        tmp_path = tmp_file.name
        content = await file.read()
        tmp_file.write(content)

    logger.info(f"收到上传文件: {file.filename} -> {tmp_path}")
    logger.info(f"文件大小: {len(content) / 1024 / 1024:.2f} MB")

    try:
        # 如果不是 WAV 格式，使用 ffmpeg 转换
        if not file.filename.lower().endswith('.wav'):
            logger.info("音频格式转换中...")

            wav_path = tmp_path + ".wav"
            cmd = [
                'ffmpeg', '-y', '-i', tmp_path,
                '-vn', '-acodec', 'pcm_s16le',
                '-ar', '16000', '-ac', '1',
                wav_path
            ]
            import subprocess
            subprocess.run(cmd, capture_output=True, check=True)

            # 删除原文件
            os.remove(tmp_path)
            tmp_path = wav_path

            logger.info(f"✅ 转换完成: {tmp_path}")

        # 调用 ASR 服务
        service = get_offline_asr_service()
        results = service.transcribe_with_speakers(tmp_path, num_speakers)

        # 清理临时文件
        try:
            os.remove(tmp_path)
        except:
            pass

        return {
            "status": "success",
            "data": results
        }

    except Exception as e:
        logger.error(f"❌ 转录失败: {e}")
        import traceback
        logger.error(traceback.format_exc())

        # 清理临时文件
        try:
            os.remove(tmp_path)
        except:
            pass

        raise HTTPException(status_code=500, detail=f"转录失败: {str(e)}")


if __name__ == "__main__":
    import uvicorn

    # 启动服务
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8003,
        log_level="info"
    )
