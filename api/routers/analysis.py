# api/routers/analysis.py
"""
实时分析路由
处理实时分析服务的启动、停止、SSE 推送等接口
"""
import asyncio
import json
import queue
from fastapi import APIRouter, HTTPException, BackgroundTasks
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from typing import Dict, Any, Optional, List
from common.logger import get_logger
from common.config import settings

logger = get_logger(__name__)

router = APIRouter(prefix="/api/analysis", tags=["实时分析"])


class StartAnalysisRequest(BaseModel):
    """启动分析请求"""
    stream_config: Dict[str, str] = Field(..., description="流配置 {camera_id: rtsp_url}")


# 全局分析器实例（临时，后续用任务队列替代）
current_analyzer = None


@router.post("/start")
async def start_analysis(request: StartAnalysisRequest, background_tasks: BackgroundTasks):
    """
    启动实时分析服务

    Args:
        request: 启动分析请求
        background_tasks: 后台任务

    Returns:
        启动结果
    """
    global current_analyzer

    # 如果已有实例在运行，先停止
    if current_analyzer:
        try:
            current_analyzer.stop()
        except Exception as e:
            logger.warning(f"停止旧分析器失败: {e}")

    try:
        # 导入新架构的分析服务
        from core.workflows.realtime import create_realtime_service

        logger.info(f"启动实时分析，流配置: {request.stream_config}")

        # 创建分析器实例
        current_analyzer = create_realtime_service(request.stream_config)
        current_analyzer.start()

        logger.info("实时分析服务启动成功")

        return {
            "status": "started",
            "streams": list(request.stream_config.keys()),
            "message": "实时分析服务已启动"
        }

    except Exception as e:
        logger.error(f"启动分析服务失败: {e}")
        raise HTTPException(status_code=500, detail=f"启动失败: {str(e)}")


@router.post("/stop")
async def stop_analysis():
    """
    停止实时分析服务

    Returns:
        停止结果
    """
    global current_analyzer

    if not current_analyzer:
        raise HTTPException(status_code=400, detail="分析服务未运行")

    try:
        current_analyzer.stop()
        current_analyzer = None

        logger.info("实时分析服务已停止")

        return {
            "status": "stopped",
            "message": "实时分析服务已停止"
        }

    except Exception as e:
        logger.error(f"停止分析服务失败: {e}")
        raise HTTPException(status_code=500, detail=f"停止失败: {str(e)}")


@router.get("/status")
async def get_analysis_status():
    """
    获取分析服务状态

    Returns:
        服务状态信息
    """
    global current_analyzer

    is_running = current_analyzer is not None

    status_info = {
        "running": is_running,
        "streams": [] if not is_running or not current_analyzer else list(current_analyzer.stream_config.keys())
    }

    return status_info


@router.get("/stream")
async def analysis_stream():
    """
    SSE 接口：实时推送分析结果给前端

    Returns:
        SSE 流
    """
    global current_analyzer

    if not current_analyzer:
        raise HTTPException(status_code=400, detail="分析服务未运行")

    async def event_generator():
        """SSE 事件生成器"""
        try:
            while True:
                # 检查分析服务是否已被销毁或停止
                if current_analyzer is None or not current_analyzer.running:
                    yield f"event: stopped\n"
                    yield f"data: {json.dumps({'message': '分析服务已停止'})}\n\n"
                    logger.info("分析服务已停止，关闭 SSE 流")
                    break

                # 从分析器的结果队列获取数据
                try:
                    result = await asyncio.wait_for(
                        asyncio.to_thread(current_analyzer.result_queue.get, timeout=1.0),
                        timeout=2.0
                    )

                    # 发送 SSE 事件
                    yield f"event: message\n"
                    yield f"data: {json.dumps(result)}\n\n"

                except asyncio.TimeoutError:
                    # 发送心跳
                    yield ": heartbeat\n\n"
                except queue.Empty:
                    # result_queue 为空，非真实错误 - 发送心跳保持连接
                    yield ": heartbeat\n\n"

        except Exception as e:
            error_msg = str(e)
            # 客户端断开连接是正常行为，不记录为错误
            if "CancelledError" in type(e).__name__ or error_msg == "":
                logger.info(f"SSE 连接已关闭")
            else:
                logger.error(f"SSE 流异常: {e}")
            yield f"event: error\n"
            yield f"data: {json.dumps({'error': error_msg or 'SSE 连接已关闭'})}\n\n"

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
        }
    )
