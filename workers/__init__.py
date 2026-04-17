# workers/__init__.py
"""
异步任务层
使用 Celery + Redis 实现任务队列
"""
from workers.task_queue import celery_app, app as celery_instance

__all__ = [
    "celery_app",
    "celery_instance",
]
