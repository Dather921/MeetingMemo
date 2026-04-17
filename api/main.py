# api/main.py
"""
FastAPI 主入口
系统启动、CORS 配置、静态文件、路由注册
"""
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from contextlib import asynccontextmanager
from common.config import settings
from common.logger import get_logger

logger = get_logger(__name__)

# 创建 FastAPI 应用
app = FastAPI(
    title="多视角会议记录系统 API",
    description="基于多视角监控的专业会议记录系统",
    version="2.0.0",
    docs_url="/docs",
    redoc_url="/redoc"
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """
    应用生命周期管理

    启动时初始化资源，关闭时清理资源
    """
    # 启动时执行
    logger.info("=" * 50)
    logger.info("多视角会议记录系统 API 启动中...")
    logger.info(f"API 地址: http://{settings.API_HOST}:{settings.API_PORT}")
    logger.info(f"文档地址: http://{settings.API_HOST}:{settings.API_PORT}/docs")
    logger.info("=" * 50)

    # 初始化数据库
    try:
        from models.database import init_db
        init_db()
        logger.info("数据库初始化成功")
    except Exception as e:
        logger.error(f"数据库初始化失败: {e}")
        # 不阻止启动，允许系统继续运行

    # TODO: 初始化向量数据库等其他资源
    # from services import vector_db
    # await vector_db.get_vector_db()

    yield

    # 关闭时执行
    logger.info("API 服务关闭中...")
    # TODO: 清理资源
    # await vllm_client.get_vllm_client().close()


# 设置生命周期
app.router.lifespan_context = lifespan

# 配置 CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # 生产环境应该限制具体域名
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# 挂载静态文件服务
try:
    app.mount("/videos", StaticFiles(directory=settings.VIDEO_STORAGE_DIR), name="videos")
    logger.info(f"静态文件服务已挂载: /videos -> {settings.VIDEO_STORAGE_DIR}")
except Exception as e:
    logger.warning(f"静态文件服务挂载失败: {e}")


# 注册路由
from api.routers import video, chat, meeting, analysis, playback

app.include_router(video.router, tags=["视频"])
app.include_router(chat.router, tags=["检索"])
app.include_router(meeting.router, tags=["会议"])
app.include_router(analysis.router, tags=["实时分析"])
app.include_router(playback.router, tags=["会议回看"])


# 根路径
@app.get("/")
async def root():
    """根路径"""
    return {
        "name": "多视角会议记录系统 API",
        "version": "2.0.0",
        "status": "running",
        "docs": "/docs",
        "refactoring": "阶段四完成，准备进入阶段五"
    }


# 健康检查
@app.get("/health")
async def health_check():
    """健康检查"""
    return {
        "status": "healthy",
        "service": "api",
        "version": "2.0.0"
    }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(
        "api.main:app",
        host=settings.API_HOST,
        port=settings.API_PORT,
        reload=True,  # 开发模式，生产环境应该设为 False
        log_level=settings.LOG_LEVEL.lower()
    )
