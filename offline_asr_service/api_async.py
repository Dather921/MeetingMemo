#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
离线 ASR 服务 - HTTP API (异步任务版本)

支持异步任务提交，避免长音频超时问题
"""
import os
import sys
import tempfile
import uuid
from typing import Optional, Dict, List
from datetime import datetime
import asyncio

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from fastapi import FastAPI, UploadFile, File, Form, HTTPException, BackgroundTasks
from fastapi.responses import JSONResponse
from pydantic import BaseModel

from offline_asr_service.service import get_offline_asr_service
from common.logger import get_logger

logger = get_logger(__name__)

# 创建 FastAPI 应用
app = FastAPI(
    title="离线 ASR 服务 (异步版本)",
    description="带说话人识别的离线语音识别服务 - 支持异步任务",
    version="2.0.0"
)

# 配置 GPU
os.environ["CUDA_VISIBLE_DEVICES"] = "1"

# 任务状态存储
task_status: Dict[str, Dict] = {}


# ========================================
# 数据模型
# ========================================

class TaskResponse(BaseModel):
    """任务响应"""
    task_id: str
    status: str
    message: str


class TaskStatusResponse(BaseModel):
    """任务状态响应"""
    task_id: str
    status: str
    progress: Optional[str] = None
    result: Optional[List] = None  # 改为 List，因为 transcribe_with_speakers 返回列表
    error: Optional[str] = None


# ========================================
# 后台任务函数
# ========================================

def process_audio_task(
    task_id: str,
    audio_path: str,
    num_speakers: Optional[int]
):
    """
    后台处理音频任务

    Args:
        task_id: 任务 ID
        audio_path: 音频文件路径
        num_speakers: 说话人数量
    """
    try:
        # 更新任务状态：处理中
        task_status[task_id]["status"] = "processing"
        task_status[task_id]["progress"] = "正在加载模型..."
        task_status[task_id]["updated_at"] = datetime.now().isoformat()

        # 获取服务实例
        service = get_offline_asr_service()

        # 执行转录
        task_status[task_id]["progress"] = "正在执行说话人分离..."
        results = service.transcribe_with_speakers(audio_path, num_speakers)

        # 清理临时文件
        try:
            os.remove(audio_path)
        except:
            pass

        # 更新任务状态：完成
        task_status[task_id]["status"] = "completed"
        task_status[task_id]["progress"] = "转录完成"
        task_status[task_id]["result"] = results
        task_status[task_id]["updated_at"] = datetime.now().isoformat()

        logger.info(f"✅ 任务 {task_id} 完成")

    except Exception as e:
        logger.error(f"❌ 任务 {task_id} 失败: {e}")

        # 清理临时文件
        try:
            os.remove(audio_path)
        except:
            pass

        # 更新任务状态：失败
        task_status[task_id]["status"] = "failed"
        task_status[task_id]["error"] = str(e)
        task_status[task_id]["updated_at"] = datetime.now().isoformat()


# ========================================
# 启动事件
# ========================================

@app.on_event("startup")
async def startup_event():
    """服务启动时预加载模型"""
    logger.info("=" * 60)
    logger.info("离线 ASR 服务启动中...")
    logger.info("=" * 60)
    logger.info("")

    try:
        service = get_offline_asr_service()
        logger.info("✅ 服务初始化成功")
        logger.info("模型已预加载，可以立即处理任务")
        logger.info("")
    except Exception as e:
        logger.error(f"❌ 服务初始化失败: {e}")
        import traceback
        logger.error(traceback.format_exc())
        raise


# ========================================
# API 接口
# ========================================

@app.get("/")
async def root():
    """根路径"""
    return {
        "service": "离线 ASR 服务 (异步版本)",
        "version": "2.0.0",
        "status": "running",
        "endpoints": {
            "/transcribe": "POST - 同步转录（短音频，<2分钟）",
            "/transcribe/async": "POST - 异步转录任务（长音频，推荐）",
            "/tasks/{task_id}": "GET - 查询任务状态",
            "/tasks/{task_id}/result": "GET - 获取任务结果",
            "/health": "GET - 健康检查"
        },
        "note": "推荐使用 /transcribe/async 避免超时"
    }


@app.get("/health")
async def health():
    """健康检查"""
    return {
        "status": "healthy",
        "service": "offline-asr-async",
        "active_tasks": len([t for t in task_status.values() if t["status"] == "processing"])
    }


@app.post("/transcribe")
async def transcribe_audio(
    file: UploadFile = File(..., description="音频文件"),
    num_speakers: Optional[int] = Form(None, description="说话人数量")
):
    """
    同步转录接口（仅推荐用于短音频）

    适用场景：音频时长 < 2分钟
    超时风险：长音频可能导致客户端超时
    """
    # 保存上传的文件
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_file:
        tmp_path = tmp_file.name
        content = await file.read()
        tmp_file.write(content)

    logger.info(f"收到同步转录请求: {file.filename}")

    try:
        # 音频格式转换
        if not file.filename.lower().endswith('.wav'):
            wav_path = tmp_path + ".wav"
            cmd = [
                'ffmpeg', '-y', '-i', tmp_path,
                '-vn', '-acodec', 'pcm_s16le',
                '-ar', '16000', '-ac', '1',
                wav_path
            ]
            import subprocess
            subprocess.run(cmd, capture_output=True, check=True)
            os.remove(tmp_path)
            tmp_path = wav_path

        # 执行转录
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
        try:
            os.remove(tmp_path)
        except:
            pass
        raise HTTPException(status_code=500, detail=f"转录失败: {str(e)}")


@app.post("/transcribe/async", response_model=TaskResponse)
async def transcribe_audio_async(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(..., description="音频文件"),
    num_speakers: Optional[int] = Form(None, description="说话人数量")
):
    """
    异步转录接口（推荐用于长音频）

    工作流程：
    1. 提交音频文件
    2. 立即返回任务 ID
    3. 后台异步处理
    4. 轮询查询任务状态
    5. 获取结果

    优势：不会超时，适合长音频
    """
    # 生成任务 ID
    task_id = str(uuid.uuid4())

    # 保存上传的文件
    with tempfile.NamedTemporaryFile(delete=False, suffix=".wav") as tmp_file:
        tmp_path = tmp_file.name
        content = await file.read()
        tmp_file.write(content)

    logger.info(f"收到异步转录请求: {file.filename}, task_id={task_id}")

    try:
        # 音频格式转换
        if not file.filename.lower().endswith('.wav'):
            wav_path = tmp_path + ".wav"
            cmd = [
                'ffmpeg', '-y', '-i', tmp_path,
                '-vn', '-acodec', 'pcm_s16le',
                '-ar', '16000', '-ac', '1',
                wav_path
            ]
            import subprocess
            subprocess.run(cmd, capture_output=True, check=True)
            os.remove(tmp_path)
            tmp_path = wav_path

        # 创建任务记录
        task_status[task_id] = {
            "task_id": task_id,
            "status": "queued",
            "filename": file.filename,
            "num_speakers": num_speakers,
            "audio_path": tmp_path,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat()
        }

        # 添加后台任务
        background_tasks.add_task(
            process_audio_task,
            task_id,
            tmp_path,
            num_speakers
        )

        return TaskResponse(
            task_id=task_id,
            status="queued",
            message="任务已加入队列，请使用 task_id 查询进度"
        )

    except Exception as e:
        logger.error(f"❌ 创建任务失败: {e}")
        try:
            os.remove(tmp_path)
        except:
            pass
        raise HTTPException(status_code=500, detail=f"创建任务失败: {str(e)}")


@app.get("/tasks/{task_id}", response_model=TaskStatusResponse)
async def get_task_status(task_id: str):
    """
    查询任务状态

    状态说明：
    - queued: 排队中
    - processing: 处理中
    - completed: 完成
    - failed: 失败
    """
    if task_id not in task_status:
        raise HTTPException(status_code=404, detail="任务不存在")

    task = task_status[task_id]

    return TaskStatusResponse(
        task_id=task_id,
        status=task["status"],
        progress=task.get("progress"),
        result=task.get("result") if task["status"] == "completed" else None,
        error=task.get("error") if task["status"] == "failed" else None
    )


@app.get("/tasks/{task_id}/result")
async def get_task_result(task_id: str):
    """
    获取任务结果（仅当任务完成时）

    返回完整的转录结果 JSON
    """
    if task_id not in task_status:
        raise HTTPException(status_code=404, detail="任务不存在")

    task = task_status[task_id]

    if task["status"] != "completed":
        raise HTTPException(
            status_code=400,
            detail=f"任务未完成，当前状态: {task['status']}"
        )

    return {
        "task_id": task_id,
        "status": "completed",
        "filename": task.get("filename"),
        "created_at": task.get("created_at"),
        "updated_at": task.get("updated_at"),
        "data": task["result"]
    }


@app.delete("/tasks/{task_id}")
async def delete_task(task_id: str):
    """
    删除任务记录（清理内存）

    完成或失败的任务应定期清理
    """
    if task_id not in task_status:
        raise HTTPException(status_code=404, detail="任务不存在")

    # 清理临时文件（如果还存在）
    task = task_status[task_id]
    audio_path = task.get("audio_path")
    if audio_path and os.path.exists(audio_path):
        try:
            os.remove(audio_path)
        except:
            pass

    # 删除任务记录
    del task_status[task_id]

    return {
        "message": f"任务 {task_id} 已删除"
    }


if __name__ == "__main__":
    import uvicorn

    # 启动服务
    uvicorn.run(
        app,
        host="0.0.0.0",
        port=8003,
        log_level="info"
    )
