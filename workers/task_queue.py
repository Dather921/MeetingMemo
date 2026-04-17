# workers/task_queue.py
"""
Celery 任务队列配置
用于异步处理视频分析、会议归档等耗时任务
"""
from celery import Celery
from common.config import settings
from common.logger import get_logger

logger = get_logger(__name__)

# 创建 Celery 应用
celery_app = Celery(
    "meeting_records",
    broker=settings.CELERY_BROKER_URL,
    backend=settings.CELERY_RESULT_BACKEND,
    include=[
        "workers.archive_tasks",  # 离线归档任务
        "workers.sync_worker",    # 同步队列 worker
    ]
)

# Celery 配置
celery_app.conf.update(
    # 任务结果过期时间（秒）
    result_expires=3600,

    # 任务执行时间限制（秒）
    task_time_limit=3600,
    task_soft_time_limit=3300,

    # 任务重试配置
    task_acks_late=True,  # 任务执行完成后才确认
    worker_prefetch_multiplier=1,  # 每次只预取一个任务

    # 任务序列化
    task_serializer='json',
    result_serializer='json',
    accept_content=['json'],

    # 时区设置
    timezone='Asia/Shanghai',
    enable_utc=True,

    # Celery Beat 定时任务配置
    beat_schedule={
        # 每 15 分钟为进行中的会议生成实时总结
        'generate-realtime-summaries': {
            'task': 'workers.archive_tasks.periodic_realtime_summary',
            'schedule': 900.0,  # 15 分钟（900 秒）
        },
    },

    # 任务路由（可选）
    task_routes={
        'workers.archive_tasks.process_meeting': {
            'queue': 'archive',
            'routing_key': 'archive.meeting',
        },
        'workers.archive_tasks.process_meeting_video': {
            'queue': 'archive',
            'routing_key': 'archive.video',
        },
        'workers.archive_tasks.process_meeting_end': {
            'queue': 'archive',
            'routing_key': 'archive.end',
        },
        'workers.sync_worker.*': {'queue': 'sync'},
    },

    # Worker 配置
    worker_max_tasks_per_child=50,  # Worker 执行 50 个任务后重启
    worker_concurrency=2,  # 并发任务数（根据 CPU 核心数调整）
)

# 任务结果跟踪
celery_app.conf.task_track_started = True
celery_app.conf.task_send_sent_event = True


# 优化配置
class CeleryConfig:
    """Celery 配置类"""

    # 任务路由
    task_routes = {
        'workers.archive_tasks.process_meeting_video': {
            'queue': 'archive',
            'routing_key': 'archive.process',
        },
        'workers.archive_tasks.generate_meeting_summary': {
            'queue': 'archive',
            'routing_key': 'archive.summary',
        },
        'workers.sync_worker.process_sync_queue': {
            'queue': 'sync',
            'routing_key': 'sync.process',
        },
    }

    # 任务限流
    task_annotations = {
        'workers.archive_tasks.process_meeting_video': {
            'rate_limit': '10/m',  # 每分钟最多 10 个任务
        },
    }


# 应用配置
celery_app.config_from_object(CeleryConfig)

logger.info(f"Celery 配置完成: Broker={settings.CELERY_BROKER_URL}, Backend={settings.CELERY_RESULT_BACKEND}")


# 导入 Celery 单例（用于在其他模块中使用）
app = celery_app
