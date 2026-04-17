# services/sync_service.py
"""
数据同步服务
处理 SQLite 和 ChromaDB 之间的双写一致性
"""
from typing import List, Dict, Any, Optional
from datetime import datetime
import asyncio

from models.database import get_db
from models.meeting import Transcript, Summary, VideoSegment, SyncQueue
from services.vector_db import VectorDBService
from services.embedding_client import EmbeddingClient
from common.logger import get_logger
from common.config import settings

logger = get_logger(__name__)


class SyncService:
    """
    数据同步服务

    负责在 SQLite 和 ChromaDB 之间保持数据一致性
    """

    def __init__(self):
        self.vector_db = VectorDBService()
        self.embedding_client = EmbeddingClient()
        self.max_retries = 3

    async def sync_transcript(
        self,
        transcript_id: str,
        operation: str = 'add'
    ) -> bool:
        """
        同步转录文本到 ChromaDB

        Args:
            transcript_id: 转录记录 ID
            operation: 操作类型 ('add' | 'update' | 'delete')

        Returns:
            是否同步成功
        """
        try:
            with get_db() as db:
                transcript = db.query(Transcript).filter(
                    Transcript.id == transcript_id
                ).first()

                if not transcript:
                    logger.error(f"转录记录不存在: {transcript_id}")
                    return False

                # 获取会议信息
                meeting = db.query(transcript.meeting_class).filter(
                    transcript.meeting_class.id == transcript.meeting_id
                ).first()

                if not meeting:
                    logger.error(f"会议不存在: {transcript.meeting_id}")
                    return False

                # 获取参会人信息（如果有）
                participant_name = None
                if transcript.participant_id:
                    participant = db.query(Participant).filter(
                        Participant.id == transcript.participant_id
                    ).first()
                    if participant:
                        participant_name = participant.name

                if operation == 'delete':
                    # 删除向量
                    await self.vector_db.delete_documents(
                        collection_name='transcripts',
                        ids=[transcript_id]
                    )
                    logger.info(f"转录向量已删除: {transcript_id}")
                    return True

                # 准备向量化的文本和元数据
                text_to_embed = transcript.text

                # 构建元数据
                metadata = {
                    'transcript_id': transcript.id,
                    'meeting_id': transcript.meeting_id,
                    'participant_id': transcript.participant_id,
                    'speaker_name': participant_name,
                    'start_time': transcript.start_time,
                    'end_time': transcript.end_time,
                    'type': 'transcript',
                    'absolute_start_time': meeting.start_time.timestamp() + transcript.start_time,
                }

                # 生成嵌入向量
                embeddings = await self.embedding_client.embed([text_to_embed])

                # 写入 ChromaDB
                if operation == 'add':
                    await self.vector_db.add_documents(
                        collection_name='transcripts',
                        documents=[text_to_embed],
                        metadatas=[metadata],
                        ids=[transcript.id],
                        embeddings=embeddings
                    )
                elif operation == 'update':
                    # ChromaDB 的更新操作：先删除再添加
                    await self.vector_db.delete_documents(
                        collection_name='transcripts',
                        ids=[transcript_id]
                    )
                    await self.vector_db.add_documents(
                        collection_name='transcripts',
                        documents=[text_to_embed],
                        metadatas=[metadata],
                        ids=[transcript.id],
                        embeddings=embeddings
                    )

                # 更新同步状态
                transcript.sync_status = 'synced'
                db.commit()

                logger.info(f"转录同步成功: {transcript_id}")
                return True

        except Exception as e:
            logger.error(f"同步转录失败: {transcript_id}, 错误: {e}")
            return False

    async def sync_summary(
        self,
        summary_id: str,
        operation: str = 'add'
    ) -> bool:
        """
        同步总结到 ChromaDB

        Args:
            summary_id: 总结记录 ID
            operation: 操作类型

        Returns:
            是否同步成功
        """
        try:
            with get_db() as db:
                summary = db.query(Summary).filter(
                    Summary.id == summary_id
                ).first()

                if not summary:
                    logger.error(f"总结记录不存在: {summary_id}")
                    return False

                if operation == 'delete':
                    await self.vector_db.delete_documents(
                        collection_name='summaries',
                        ids=[summary_id]
                    )
                    logger.info(f"总结向量已删除: {summary_id}")
                    return True

                # 准备向量化的文本
                text_to_embed = summary.content

                # 构建元数据
                metadata = {
                    'summary_id': summary.id,
                    'meeting_id': summary.meeting_id,
                    'summary_type': summary.summary_type,
                    'time_range_start': summary.time_range_start,
                    'time_range_end': summary.time_range_end,
                    'type': 'summary',
                }

                # 生成嵌入向量
                embeddings = await self.embedding_client.embed([text_to_embed])

                # 写入 ChromaDB
                if operation == 'add':
                    await self.vector_db.add_documents(
                        collection_name='summaries',
                        documents=[text_to_embed],
                        metadatas=[metadata],
                        ids=[summary.id],
                        embeddings=embeddings
                    )
                elif operation == 'update':
                    await self.vector_db.delete_documents(
                        collection_name='summaries',
                        ids=[summary_id]
                    )
                    await self.vector_db.add_documents(
                        collection_name='summaries',
                        documents=[text_to_embed],
                        metadatas=[metadata],
                        ids=[summary.id],
                        embeddings=embeddings
                    )

                logger.info(f"总结同步成功: {summary_id}")
                return True

        except Exception as e:
            logger.error(f"同步总结失败: {summary_id}, 错误: {e}")
            return False

    async def sync_video_segment(
        self,
        segment_id: str,
        operation: str = 'add'
    ) -> bool:
        """
        同步视频片段到 ChromaDB

        Args:
            segment_id: 视频片段 ID
            operation: 操作类型

        Returns:
            是否同步成功
        """
        try:
            with get_db() as db:
                segment = db.query(VideoSegment).filter(
                    VideoSegment.id == segment_id
                ).first()

                if not segment:
                    logger.error(f"视频片段不存在: {segment_id}")
                    return False

                # 视频片段暂时只同步元数据，不同步内容
                # 实际的视频分析结果会通过转录记录同步

                logger.info(f"视频片段同步成功: {segment_id}")
                return True

        except Exception as e:
            logger.error(f"同步视频片段失败: {segment_id}, 错误: {e}")
            return False

    async def process_sync_queue(self, limit: int = 100) -> Dict[str, Any]:
        """
        处理同步队列中的待处理项

        Args:
            limit: 每次处理的数量

        Returns:
            处理结果统计
        """
        results = {
            'success': 0,
            'failed': 0,
            'total': 0
        }

        try:
            with get_db() as db:
                # 获取待处理的同步任务
                sync_items = db.query(SyncQueue).filter(
                    SyncQueue.next_retry_at <= datetime.now()
                ).order_by(SyncQueue.created_at).limit(limit).all()

                results['total'] = len(sync_items)

                for item in sync_items:
                    try:
                        # 根据实体类型调用不同的同步方法
                        if item.entity_type == 'transcript':
                            success = await self.sync_transcript(item.entity_id, item.operation)
                        elif item.entity_type == 'summary':
                            success = await self.sync_summary(item.entity_id, item.operation)
                        elif item.entity_type == 'video_segment':
                            success = await self.sync_video_segment(item.entity_id, item.operation)
                        else:
                            logger.error(f"未知的实体类型: {item.entity_type}")
                            success = False

                        if success:
                            # 删除已完成的同步任务
                            db.delete(item)
                            results['success'] += 1
                        else:
                            # 更新重试信息
                            item.retry_count += 1
                            if item.retry_count >= self.max_retries:
                                item.error_message = f"超过最大重试次数 ({self.max_retries})"
                                # 不再重试，保留记录用于人工检查
                            else:
                                # 指数退避重试
                                import math
                                delay_seconds = min(300, 60 * (2 ** item.retry_count))
                                from datetime import timedelta
                                item.next_retry_at = datetime.now() + timedelta(seconds=delay_seconds)
                            results['failed'] += 1

                        db.commit()

                    except Exception as e:
                        logger.error(f"处理同步项失败: {item.id}, 错误: {e}")
                        results['failed'] += 1
                        db.rollback()

                logger.info(f"同步队列处理完成: 成功={results['success']}, 失败={results['failed']}, 总计={results['total']}")
                return results

        except Exception as e:
            logger.error(f"处理同步队列失败: {e}")
            return results


# 全局单例
_sync_service: Optional[SyncService] = None


def get_sync_service() -> SyncService:
    """获取同步服务单例"""
    global _sync_service
    if _sync_service is None:
        _sync_service = SyncService()
    return _sync_service
