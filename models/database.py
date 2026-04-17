# models/database.py
"""
数据库配置和连接管理
使用 SQLAlchemy ORM 和 SQLite
"""
from sqlalchemy import create_engine
from sqlalchemy.ext.declarative import declarative_base
from sqlalchemy.orm import sessionmaker, Session
from contextlib import contextmanager
from typing import Generator
from common.config import settings
from common.logger import get_logger

logger = get_logger(__name__)

# 创建数据库引擎
engine = create_engine(
    f"sqlite:///{settings.SQLITE_DB_PATH}",
    connect_args={"check_same_thread": False},  # SQLite 特有配置
    echo=False,  # 生产环境设为 False，开发时可设为 True 查看 SQL
)

# 创建会话工厂
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)

# 声明基类
Base = declarative_base()


def init_db():
    """
    初始化数据库，创建所有表
    """
    try:
        # 导入所有模型，确保它们被注册到 Base.metadata
        from models import meeting  # noqa: F401

        # 创建所有表
        Base.metadata.create_all(bind=engine)
        logger.info(f"数据库初始化成功: {settings.SQLITE_DB_PATH}")

    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
        raise


@contextmanager
def get_db() -> Generator[Session, None, None]:
    """
    获取数据库会话的上下文管理器

    用法:
        with get_db() as db:
            db.query(Meeting).all()

    Yields:
        Session: SQLAlchemy 会话
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_db_session() -> Session:
    """
    获取数据库会话（非上下文管理器版本）
    注意：使用此方法需要手动关闭会话

    Returns:
        Session: SQLAlchemy 会话
    """
    return SessionLocal()
