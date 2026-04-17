# workers/sync_worker.py
"""
同步队列 Worker
定期处理同步队列，确保 SQLite 和 ChromaDB 数据一致
"""
from celery import shared_task
from typing import Dict, Any
import asyncio

from workers.task_queue import celery_app
from services.sync_service import get_sync_service
from common.logger import get_logger

logger = get_logger(__name__)


@shared_task(name='workers.sync_worker.process_sync_queue')
def process_sync_queue(limit: int = 100) -> Dict[str, Any]:
    """
    处理同步队列（Celery 任务）

    Args:
        limit: 每次处理的数量

    Returns:
        处理结果统计
    """
    logger.info(f"开始处理同步队列，限制: {limit}")

    try:
        # 获取同步服务
        sync_service = get_sync_service()

        # 异步处理同步队列
        loop = asyncio.get_event_loop()
        results = loop.run_until_complete(
            sync_service.process_sync_queue(limit=limit)
        )

        logger.info(f"同步队列处理完成: {results}")
        return results

    except Exception as e:
        logger.error(f"处理同步队列失败: {e}")
        return {
            'success': 0,
            'failed': 0,
            'total': 0,
            'error': str(e)
        }


@shared_task(name='workers.sync_worker.sync_single_transcript')
def sync_single_transcript(transcript_id: str, operation: str = 'add') -> bool:
    """
    同步单个转录记录（Celery 任务）

    Args:
        transcript_id: 转录记录 ID
        operation: 操作类型 ('add' | 'update' | 'delete')

    Returns:
        是否同步成功
    """
    logger.info(f"同步转录记录: {transcript_id}, 操作: {operation}")

    try:
        sync_service = get_sync_service()
        loop = asyncio.get_event_loop()
        success = loop.run_until_complete(
            sync_service.sync_transcript(transcript_id, operation)
        )

        if success:
            logger.info(f"转录同步成功: {transcript_id}")
        else:
            logger.error(f"转录同步失败: {transcript_id}")

        return success

    except Exception as e:
        logger.error(f"同步转录失败: {transcript_id}, 错误: {e}")
        return False


@shared_task(name='workers.sync_worker.sync_single_summary')
def sync_single_summary(summary_id: str, operation: str = 'add') -> bool:
    """
    同步单个总结记录（Celery 任务）

    Args:
        summary_id: 总结记录 ID
        operation: 操作类型

    Returns:
        是否同步成功
    """
    logger.info(f"同步总结记录: {summary_id}, 操作: {operation}")

    try:
        sync_service = get_sync_service()
        loop = asyncio.get_event_loop()
        success = loop.run_until_complete(
            sync_service.sync_summary(summary_id, operation)
        )

        if success:
            logger.info(f"总结同步成功: {summary_id}")
        else:
            logger.error(f"总结同步失败: {summary_id}")

        return success

    except Exception as e:
        logger.error(f"同步总结失败: {summary_id}, 错误: {e}")
        return False


# 定时任务配置
@shared_task(name='workers.sync_worker.periodic_sync')
def periodic_sync():
    """
    定期同步任务（由 Celery Beat 调用）

    每分钟执行一次，处理同步队列中的待处理项
    """
    logger.info("执行定期同步任务")
    return process_sync_queue(limit=50)
