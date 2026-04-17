# workers/archive_tasks.py
"""
离线归档任务
处理会议结束后的视频分析、转录、总结等任务
"""
from celery import shared_task
from typing import Dict, Any, List
from datetime import datetime
import json
import time

from workers.task_queue import celery_app
from models.database import get_db
from models.meeting import Meeting, VideoSegment, Transcript, Summary, Participant
from common.logger import get_logger
from common.config import settings

logger = get_logger(__name__)


@shared_task(name='workers.archive_tasks.process_meeting')
def process_meeting(meeting_id: str, video_paths: List[str]) -> Dict[str, Any]:
    """
    处理整个会议（多个摄像头完整视频）
    使用 Send 机制实现并发处理

    Args:
        meeting_id: 会议 ID
        video_paths: 多个摄像头的完整视频路径列表
                    [camera1_full.mp4, camera2_full.mp4, camera3_full.mp4]

    Returns:
        处理结果字典
    """
    logger.info(f"开始处理会议: {meeting_id}, 摄像头数量: {len(video_paths)}")

    try:
        # 1. 创建会议记录（如果不存在）
        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            if not meeting:
                meeting = Meeting(
                    id=meeting_id,
                    title=f"会议 {meeting_id}",
                    status='processing',
                    start_time=datetime.now()
                )
                db.add(meeting)
                db.commit()
            else:
                # 更新状态为处理中
                meeting.status = 'processing'
                db.commit()

        # 2. 准备 task_info
        task_info = {
            "task_id": f"task_{meeting_id}",
            "meeting_id": meeting_id,
            "video_paths": video_paths,  # 传递所有摄像头视频
        }

        # 3. 调用 ingestion workflow（使用 Send 机制）
        from core.workflows.ingestion import run_ingestion_task_sync

        analysis_result = run_ingestion_task_sync(task_info)

        logger.info(f"会议处理完成: {meeting_id}")

        # 4. 更新会议状态
        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            if meeting:
                if analysis_result.get('status') == 'success':
                    meeting.status = 'completed'
                else:
                    meeting.status = 'failed'
                db.commit()

        return {
            'status': analysis_result.get('status', 'unknown'),
            'meeting_id': meeting_id,
            'total_slices': analysis_result.get('total_slices', 0),
            'message': '会议处理完成'
        }

    except Exception as e:
        logger.error(f"处理会议失败: {meeting_id}, 错误: {e}")
        import traceback
        logger.error(traceback.format_exc())

        # 更新失败状态
        try:
            with get_db() as db:
                meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
                if meeting:
                    meeting.status = 'failed'
                    db.commit()
        except:
            pass

        return {
            'status': 'error',
            'meeting_id': meeting_id,
            'error': str(e)
        }


@shared_task(name='workers.archive_tasks.process_meeting_video')
def process_meeting_video(
    meeting_id: str,
    camera_id: str,
    video_path: str,
    start_time: float,
    duration: float
) -> Dict[str, Any]:
    """
    @deprecated 请使用 process_meeting 代替
    处理会议视频片段（异步任务）- 旧版接口，保留向后兼容

    Args:
        meeting_id: 会议 ID
        camera_id: 摄像头 ID
        video_path: 视频文件路径
        start_time: 相对会议开始的秒数
        duration: 片段时长（秒）

    Returns:
        处理结果字典
    """
    logger.warning(f"process_meeting_video 已废弃，请使用 process_meeting")
    logger.info(f"开始处理视频片段: meeting={meeting_id}, camera={camera_id}")

    try:
        # 1. 创建视频片段记录
        with get_db() as db:
            segment = VideoSegment(
                id=f"segment_{meeting_id}_{camera_id}_{int(start_time)}",
                meeting_id=meeting_id,
                camera_id=camera_id,
                file_path=video_path,
                start_time=start_time,
                duration=duration,
                analysis_status='processing'
            )
            db.add(segment)
            db.commit()
            logger.info(f"视频片段记录已创建: {segment.id}")

        # 2. 调用视频分析工作流
        from core.workflows.ingestion import run_ingestion_task_sync

        # 准备任务信息
        task_info = {
            "task_id": f"task_{meeting_id}_{camera_id}_{int(start_time)}",
            "video_path": video_path,
            "start_time": start_time,
            "duration": duration,
            "camera_id": camera_id,
            "camera_group": "default",
            "absolute_start_timestamp": time.time(),
            "duration_sec": duration
        }

        # 调用 ingestion workflow（同步包装）
        analysis_result = run_ingestion_task_sync(task_info)

        logger.info(f"视频分析结果: {analysis_result.get('status', 'unknown')}")

        # 3. 更新分析状态
        with get_db() as db:
            segment = db.query(VideoSegment).filter(
                VideoSegment.id == f"segment_{meeting_id}_{camera_id}_{int(start_time)}"
            ).first()

            if segment:
                if analysis_result.get('status') == 'success':
                    segment.analysis_status = 'completed'
                    # 可以存储分析结果到 segment
                    result_data = analysis_result.get('result', {})
                    segment.metadata = result_data
                else:
                    segment.analysis_status = 'failed'
                    segment.error_message = analysis_result.get('error', 'Unknown error')

                db.commit()
                logger.info(f"视频片段分析完成: {segment.id}, 状态: {segment.analysis_status}")

        return {
            'status': analysis_result.get('status', 'unknown'),
            'segment_id': f"segment_{meeting_id}_{camera_id}_{int(start_time)}",
            'meeting_id': meeting_id,
            'camera_id': camera_id,
            'message': '视频片段处理完成'
        }

    except Exception as e:
        logger.error(f"处理视频片段失败: {e}")
        import traceback
        logger.error(traceback.format_exc())

        # 更新失败状态
        try:
            with get_db() as db:
                segment = db.query(VideoSegment).filter(
                    VideoSegment.id == f"segment_{meeting_id}_{camera_id}_{int(start_time)}"
                ).first()
                if segment:
                    segment.analysis_status = 'failed'
                    segment.error_message = str(e)
                    db.commit()
        except:
            pass

        return {
            'status': 'error',
            'meeting_id': meeting_id,
            'camera_id': camera_id,
            'error': str(e)
        }


@shared_task(name='workers.archive_tasks.transcribe_audio')
def transcribe_audio(
    meeting_id: str,
    audio_path: str,
    start_time: float,
    end_time: float
) -> Dict[str, Any]:
    """
    转录音频（异步任务）

    Args:
        meeting_id: 会议 ID
        audio_path: 音频文件路径
        start_time: 相对会议开始的秒数
        end_time: 结束秒数

    Returns:
        转录结果字典
    """
    logger.info(f"开始转录音频: meeting={meeting_id}, audio={audio_path}")

    try:
        # 1. 调用 ASR 服务
        # from services.asr_client import ASRClient
        # asr_client = ASRClient()
        # transcription = await asr_client.transcribe(audio_path)

        # 临时：模拟转录结果
        transcription = "这是模拟的转录文本"
        speaker_changes = []

        # 2. 保存转录结果到数据库
        with get_db() as db:
            transcript = Transcript(
                id=f"transcript_{meeting_id}_{int(start_time)}",
                meeting_id=meeting_id,
                text=transcription,
                start_time=start_time,
                end_time=end_time,
                sync_status='partial'  # 标记为部分同步，需要写入向量库
            )
            db.add(transcript)
            db.commit()
            logger.info(f"转录记录已创建: {transcript.id}")

            # 3. 添加到同步队列（用于写入 ChromaDB）
            from models.meeting import SyncQueue
            sync_item = SyncQueue(
                entity_type='transcript',
                entity_id=transcript.id,
                operation='add',
                retry_count=0
            )
            db.add(sync_item)
            db.commit()
            logger.info(f"转录已添加到同步队列: {transcript.id}")

        return {
            'status': 'success',
            'transcript_id': transcript.id,
            'meeting_id': meeting_id,
            'text': transcription[:100] + '...' if len(transcription) > 100 else transcription
        }

    except Exception as e:
        logger.error(f"转录音频失败: {e}")
        return {
            'status': 'error',
            'meeting_id': meeting_id,
            'error': str(e)
        }


@shared_task(name='workers.archive_tasks.generate_realtime_summary')
def generate_realtime_summary(meeting_id: str, time_window: int = 900) -> Dict[str, Any]:
    """
    生成实时总结（异步任务）
    用于会议进行中，每 15 分钟生成一次阶段性总结

    Args:
        meeting_id: 会议 ID
        time_window: 时间窗口（秒），默认 900 秒（15 分钟）

    Returns:
        总结结果字典
    """
    logger.info(f"开始生成实时总结: meeting={meeting_id}, window={time_window}s")

    try:
        from services.vllm_client import get_vllm_client
        from core.prompts import REALTIME_SUMMARY_PROMPT, format_realtime_transcript
        import asyncio

        # 1. 获取会议信息
        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            if not meeting:
                logger.warning(f"会议 {meeting_id} 不存在")
                return {'status': 'error', 'meeting_id': meeting_id, 'error': '会议不存在'}

            if meeting.status != 'live':
                logger.warning(f"会议 {meeting_id} 不是进行中状态")
                return {'status': 'warning', 'meeting_id': meeting_id, 'message': '会议未进行中'}

        # 2. 获取最近的转录记录
        with get_db() as db:
            transcripts = db.query(Transcript).filter(
                Transcript.meeting_id == meeting_id
            ).order_by(Transcript.start_time.desc()).limit(100).all()

            if not transcripts:
                logger.warning(f"会议 {meeting_id} 没有转录文本")
                return {'status': 'warning', 'meeting_id': meeting_id, 'message': '没有转录文本'}

        # 3. 格式化转录文本
        transcript_text = format_realtime_transcript(transcripts, time_window)

        # 4. 调用 LLM 生成总结（同步方式）
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            vllm_client = get_vllm_client()
            prompt = REALTIME_SUMMARY_PROMPT.format(transcript_text=transcript_text)

            summary_json = loop.run_until_complete(
                vllm_client.generate(
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=1024,
                    temperature=0.7
                )
            )

            loop.close()

            # 解析 JSON
            try:
                content_json = json.loads(summary_json)
            except json.JSONDecodeError:
                logger.warning(f"LLM 返回的不是有效 JSON，使用原始文本")
                content_json = {"raw_content": summary_json}

        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            # 降级：使用简单模板
            content_json = {
                "current_topic": "（LLM 调用失败，无法生成议题）",
                "discussion_points": [],
                "preliminary_results": [],
                "participant_stats": {"total_speakers": 0, "most_active": None}
            }

        # 5. 计算时间范围
        transcripts_sorted = sorted(transcripts, key=lambda t: t.start_time)
        time_range_end = transcripts_sorted[0].start_time
        time_range_start = max(0, time_range_end - time_window)

        # 6. 将旧的实时总结标记为非最新
        with get_db() as db:
            db.query(Summary).filter(
                Summary.meeting_id == meeting_id,
                Summary.summary_type == 'realtime',
                Summary.is_latest == True
            ).update({'is_latest': False})
            db.commit()

        # 7. 保存新的实时总结
        with get_db() as db:
            summary_record = Summary(
                id=f"summary_{meeting_id}_realtime_{int(datetime.now().timestamp())}",
                meeting_id=meeting_id,
                summary_type='realtime',
                time_range_start=time_range_start,
                time_range_end=time_range_end,
                content=json.dumps(content_json, ensure_ascii=False),
                content_json=json.dumps(content_json, ensure_ascii=False),
                is_latest=True
            )
            db.add(summary_record)
            db.commit()
            logger.info(f"实时总结已创建: {summary_record.id}")

            # 8. 添加到同步队列
            from models.meeting import SyncQueue
            sync_item = SyncQueue(
                entity_type='summary',
                entity_id=summary_record.id,
                operation='add',
                retry_count=0
            )
            db.add(sync_item)
            db.commit()

        return {
            'status': 'success',
            'summary_id': summary_record.id,
            'meeting_id': meeting_id,
            'summary_type': 'realtime',
            'time_range': f"{int(time_range_start)}s - {int(time_range_end)}s",
            'content': content_json
        }

    except Exception as e:
        logger.error(f"生成实时总结失败: {e}")
        return {
            'status': 'error',
            'meeting_id': meeting_id,
            'error': str(e)
        }


@shared_task(name='workers.archive_tasks.generate_full_summary')
def generate_full_summary(meeting_id: str) -> Dict[str, Any]:
    """
    生成离线完整总结（异步任务）
    用于会议结束后，生成包含议题、参会人员、时间线、结论、行动项的完整总结

    Args:
        meeting_id: 会议 ID

    Returns:
        总结结果字典
    """
    logger.info(f"开始生成离线总结: meeting={meeting_id}")

    try:
        from services.vllm_client import get_vllm_client
        from core.prompts import FULL_SUMMARY_PROMPT, format_transcript_segments
        import asyncio

        # 1. 获取会议信息
        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            if not meeting:
                logger.warning(f"会议 {meeting_id} 不存在")
                return {'status': 'error', 'meeting_id': meeting_id, 'error': '会议不存在'}

        # 2. 获取所有转录记录
        with get_db() as db:
            transcripts = db.query(Transcript).filter(
                Transcript.meeting_id == meeting_id
            ).order_by(Transcript.start_time).all()

            if not transcripts:
                logger.warning(f"会议 {meeting_id} 没有转录文本")
                return {'status': 'warning', 'meeting_id': meeting_id, 'message': '没有转录文本'}

        # 3. 格式化转录文本和分段
        transcript_text = "\n".join([t.text for t in transcripts])
        transcript_segments = format_transcript_segments(transcripts)

        # 4. 调用 LLM 生成总结
        try:
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)

            vllm_client = get_vllm_client()
            prompt = FULL_SUMMARY_PROMPT.format(
                transcript_text=transcript_text,
                transcript_segments=transcript_segments
            )

            summary_json = loop.run_until_complete(
                vllm_client.generate(
                    messages=[{"role": "user", "content": prompt}],
                    max_tokens=4096,  # 离线总结较长
                    temperature=0.5  # 更低的温度，更确定性的输出
                )
            )

            loop.close()

            # 解析 JSON
            try:
                content_json = json.loads(summary_json)
            except json.JSONDecodeError:
                logger.warning(f"LLM 返回的不是有效 JSON，尝试提取 JSON 部分")
                # 尝试提取 JSON 部分
                import re
                json_match = re.search(r'```json\n(.*?)\n```', summary_json, re.DOTALL)
                if json_match:
                    content_json = json.loads(json_match.group(1))
                else:
                    raise ValueError("无法从 LLM 输出中提取有效 JSON")
                    content_json = {"raw_content": summary_json}

        except Exception as e:
            logger.error(f"LLM 调用失败: {e}")
            # 降级：使用简单模板
            content_json = {
                "topics": ["（LLM 调用失败，无法生成议题）"],
                "participants": [],
                "timeline": [],
                "conclusions": [],
                "action_items": [],
                "pending_issues": []
            }

        # 5. 计算会议时长和参会人数
        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            participant_count = db.query(Participant).filter(
                Participant.meeting_id == meeting_id
            ).count()

            if meeting.start_time and meeting.end_time:
                total_duration = int((meeting.end_time - meeting.start_time).total_seconds())
            else:
                total_duration = None

        # 6. 保存离线总结
        with get_db() as db:
            summary_record = Summary(
                id=f"summary_{meeting_id}_full_{int(datetime.now().timestamp())}",
                meeting_id=meeting_id,
                summary_type='full',
                time_range_start=0,
                time_range_end=total_duration,
                content=json.dumps(content_json, ensure_ascii=False, indent=2),
                content_json=json.dumps(content_json, ensure_ascii=False),
                total_duration=total_duration,
                participant_count=participant_count,
                is_latest=False
            )
            db.add(summary_record)
            db.commit()
            logger.info(f"离线总结已创建: {summary_record.id}")

            # 7. 添加到同步队列
            from models.meeting import SyncQueue
            sync_item = SyncQueue(
                entity_type='summary',
                entity_id=summary_record.id,
                operation='add',
                retry_count=0
            )
            db.add(sync_item)
            db.commit()

        return {
            'status': 'success',
            'summary_id': summary_record.id,
            'meeting_id': meeting_id,
            'summary_type': 'full',
            'total_duration': total_duration,
            'participant_count': participant_count,
            'content': content_json
        }

    except Exception as e:
        logger.error(f"生成离线总结失败: {e}")
        return {
            'status': 'error',
            'meeting_id': meeting_id,
            'error': str(e)
        }


@shared_task(name='workers.archive_tasks.process_meeting_end')
def process_meeting_end(meeting_id: str, video_paths: List[str] = None) -> Dict[str, Any]:
    """
    处理会议结束事件（异步任务）
    获取所有摄像头的完整视频，启动处理任务

    Args:
        meeting_id: 会议 ID
        video_paths: 多个摄像头的完整视频路径列表（可选，如果不提供则从数据库查询）

    Returns:
        处理结果字典
    """
    logger.info(f"开始处理会议结束: meeting={meeting_id}")

    try:
        # 1. 更新会议状态
        with get_db() as db:
            meeting = db.query(Meeting).filter(Meeting.id == meeting_id).first()
            if not meeting:
                raise ValueError(f"会议 {meeting_id} 不存在")

            meeting.status = 'processing'
            meeting.end_time = datetime.now()
            db.commit()
            logger.info(f"会议状态已更新: {meeting_id} -> processing")

        # 2. 获取所有摄像头的完整视频路径
        if video_paths is None:
            # 从数据库查询视频片段，聚合出完整视频路径
            with get_db() as db:
                segments = db.query(VideoSegment).filter(
                    VideoSegment.meeting_id == meeting_id
                ).all()

                if not segments:
                    logger.warning(f"会议 {meeting_id} 没有视频片段")
                    return {
                        'status': 'warning',
                        'meeting_id': meeting_id,
                        'message': '没有视频片段'
                    }

                # 按 camera_id 分组，获取每个摄像头的第一个片段路径
                # 实际场景中，完整视频路径应该在录制时记录到数据库
                # 这里作为示例，我们使用第一个片段的路径
                camera_videos = {}
                for segment in segments:
                    if segment.camera_id not in camera_videos:
                        # TODO: 这里应该使用完整视频路径，而不是片段路径
                        # 实际部署时需要根据实际存储结构调整
                        camera_videos[segment.camera_id] = segment.file_path

                video_paths = list(camera_videos.values())

        logger.info(f"会议 {meeting_id} 有 {len(video_paths)} 个摄像头的视频")

        # 3. 启动会议处理任务（使用 Send 机制）
        process_meeting.delay(
            meeting_id=meeting_id,
            video_paths=video_paths
        )
        logger.info(f"已启动会议处理任务: {meeting_id}")

        # 4. 启动离线总结任务
        generate_full_summary.delay(meeting_id=meeting_id)
        logger.info(f"已启动离线总结任务: {meeting_id}")

        return {
            'status': 'success',
            'meeting_id': meeting_id,
            'message': '会议结束处理已启动',
            'camera_count': len(video_paths)
        }

    except Exception as e:
        logger.error(f"处理会议结束失败: {e}")
        return {
            'status': 'error',
            'meeting_id': meeting_id,
            'error': str(e)
        }


# Celery Beat 定时任务（可选）
@shared_task(name='workers.archive_tasks.cleanup_old_records')
def cleanup_old_records(days: int = 30):
    """
    清理旧记录（定时任务）

    Args:
        days: 保留天数，超过此天数的记录将被删除
    """
    logger.info(f"开始清理 {days} 天前的旧记录")
    # TODO: 实现清理逻辑
    return {'status': 'success', 'message': f'清理任务已执行'}


@shared_task(name='workers.archive_tasks.periodic_realtime_summary')
def periodic_realtime_summary():
    """
    定时任务：为所有进行中的会议生成实时总结
    由 Celery Beat 每 15 分钟调用一次

    Returns:
        执行结果统计
    """
    logger.info("开始执行周期性实时总结任务")

    try:
        # 1. 查询所有进行中的会议
        with get_db() as db:
            live_meetings = db.query(Meeting).filter(
                Meeting.status == 'live'
            ).all()

        if not live_meetings:
            logger.info("当前没有进行中的会议")
            return {
                'status': 'success',
                'message': '没有进行中的会议',
                'count': 0
            }

        # 2. 为每个会议触发实时总结任务
        triggered_count = 0
        for meeting in live_meetings:
            try:
                generate_realtime_summary.delay(meeting_id=meeting.id)
                logger.info(f"已为会议 {meeting.id} 触发实时总结")
                triggered_count += 1
            except Exception as e:
                logger.error(f"为会议 {meeting.id} 触发实时总结失败: {e}")
                continue

        logger.info(f"周期性实时总结任务完成，共触发 {triggered_count} 个会议")

        return {
            'status': 'success',
            'total_meetings': len(live_meetings),
            'triggered_count': triggered_count
        }

    except Exception as e:
        logger.error(f"周期性实时总结任务失败: {e}")
        return {
            'status': 'error',
            'error': str(e)
        }
