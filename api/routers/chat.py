# api/routers/chat.py
"""
检索相关路由
处理 RAG 检索、视频片段描述等接口
"""
from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field
from typing import Optional, List, Dict, Any
from common.logger import get_logger
from common.config import settings
import hashlib
import time
import uuid
import langsmith as ls
from langchain_core.tracers.langchain import wait_for_all_tracers

logger = get_logger(__name__)

router = APIRouter(prefix="/api/chat", tags=["检索"])

# 全局变量（临时，后续用依赖注入替代）
retrieval_app = None
llm_model = None
vector_store = None


def _generate_temp_thread_id(query: str) -> str:
    """
    为临时会话生成唯一的 thread_id

    使用哈希值 + 时间戳 + UUID 确保唯一性，避免不同请求共享相同的 thread_id

    Args:
        query: 查询字符串

    Returns:
        唯一的 thread_id
    """
    # 使用查询内容的哈希（确保相同查询在不同时间有不同的 thread_id）
    query_hash = hashlib.md5(query.encode('utf-8')).hexdigest()[:8]

    # 添加时间戳（秒级精度）
    timestamp = int(time.time())

    # 添加随机后缀（防止同一秒内的并发请求冲突）
    random_suffix = uuid.uuid4().hex[:4]

    return f"temp_{timestamp}_{query_hash}_{random_suffix}"


async def _init_dependencies():
    """初始化依赖（延迟加载）"""
    global retrieval_app, llm_model, vector_store

    if retrieval_app is None:
        try:
            # 导入模型加载器
            from load_model import load_emd_model, load_llm_model
            from core.workflows import create_chatbox_agent  # 使用 Chatbox Agent（完整版）
            from langchain_chroma import Chroma  # 使用新版 langchain-chroma
            from models.database import get_db_session
            from services.embedding_client import get_embedding_model  # 使用与写入时相同的 embedding

            logger.info("初始化检索依赖...")

            # 加载模型
            if llm_model is None:
                llm_model = load_llm_model()

            # 加载向量数据库（使用与写入时相同的 embedding 模型）
            if vector_store is None:
                embedding_model = get_embedding_model()  # 使用 VLLM embedding
                vector_store = Chroma(
                    collection_name="video_analysis",  # 指定正确的 collection 名称
                    persist_directory=settings.CHROMA_DB_PATH,
                    embedding_function=embedding_model,
                    collection_metadata={"hnsw:space": "cosine"}  # 使用余弦相似度
                )

            # 获取数据库会话（用于关键词检索和视频查询）
            db_session = get_db_session()

            # 获取 embedding 客户端（用于异步向量检索）
            from services.embedding_client import get_embedding_client
            embedding_client = get_embedding_client()

            # 创建 Chatbox 检索应用（完整 ReAct + Reranker + 多工具）
            retrieval_app = await create_chatbox_agent(
                vector_store=vector_store,
                llm=llm_model,
                db_session=db_session,
                embedding_client=embedding_client,  # 传入 embedding 客户端
                enable_reranker=True  # 启用 Reranker
            )

            logger.info("检索依赖初始化完成")

        except Exception as e:
            logger.error(f"初始化检索依赖失败: {e}")
            raise


class SearchQuery(BaseModel):
    """检索查询请求"""
    query: str = Field(..., description="自然语言查询")
    meeting_id: Optional[str] = Field(None, description="会议ID（用于限定检索范围）")
    session_id: Optional[str] = Field(None, description="会话ID（用于多轮对话，保持上下文）")
    camera_ids: Optional[List[str]] = Field(None, description="过滤的摄像头ID列表")
    start_time: Optional[float] = Field(None, description="开始时间戳")
    end_time: Optional[float] = Field(None, description="结束时间戳")
    top_k: int = Field(5, description="返回结果数量")


class VideoSegmentDescriptionRequest(BaseModel):
    """视频片段描述请求"""
    camera_id: str = Field(..., description="摄像头ID")
    video_path: str = Field(..., description="视频文件路径")
    timestamp: Optional[float] = Field(None, description="时间戳（秒）")


@router.post("/search")
async def search_rag(request: SearchQuery):
    """
    RAG 检索接口

    使用 LangGraph RAG 链执行自然语言查询和综合

    Args:
        request: 检索查询请求

    Returns:
        {
            "answer": "回答内容",
            "sources": [
                {
                    "camera_id": "camera_001",
                    "start_time": "2026-03-09T12:00:00",
                    "content": "片段内容",
                    "relevance_score": 0.95
                }
            ]
        }
    """
    # 初始化依赖
    await _init_dependencies()

    if retrieval_app is None:
        raise HTTPException(status_code=503, detail="检索服务未初始化")

    logger.info(f"收到检索查询: {request.query}")

    try:
        # 构建查询消息
        from langchain_core.messages import HumanMessage

        # 构造查询（包含过滤条件）
        query_with_filters = request.query

        if request.camera_ids:
            query_with_filters += f"\n摄像头: {', '.join(request.camera_ids)}"

        if request.start_time or request.end_time:
            time_range = []
            if request.start_time:
                time_range.append(f"从 {request.start_time}")
            if request.end_time:
                time_range.append(f"到 {request.end_time}")
            if time_range:
                query_with_filters += f"\n时间: {' '.join(time_range)}"

        # 调用检索 Agent（注入 meeting_id 以限定检索范围）
        state_input = {
            "messages": [HumanMessage(content=query_with_filters)],
            "max_iterations": 3,  # 设置最大 ReAct 迭代次数
            "iteration_count": 0  # 每次新请求重置迭代计数（避免从checkpoint恢复旧值）
        }

        # 如果提供了 meeting_id，注入到状态中
        if request.meeting_id:
            state_input["meeting_id"] = request.meeting_id

        # 配置 checkpointer（用于多轮对话）
        config = {}
        if request.session_id:
            config["configurable"] = {"thread_id": request.session_id}
            logger.info(f"使用会话ID: {request.session_id}")
        else:
            # 如果没有 session_id，生成唯一的临时 thread_id（不保存历史）
            # 使用哈希+时间戳+UUID确保唯一性，避免不同请求共享thread_id
            temp_thread_id = _generate_temp_thread_id(query_with_filters)
            config["configurable"] = {"thread_id": temp_thread_id}
            logger.info(f"未提供 session_id，使用临时会话（不保存历史），thread_id: {temp_thread_id}")

        result = await retrieval_app.ainvoke(state_input, config=config)

        wait_for_all_tracers()

        # 提取答案和来源
        answer = result["messages"][-1].content
        sources = result.get("final_sources", [])

        logger.info(f"[API] 检索完成")
        logger.info(f"[API]   答案长度: {len(answer)} 字符")
        logger.info(f"[API]   LLM 返回的 Sources 数量: {len(sources)}")
        logger.info(f"[API]   答案预览: {answer[:200]}...")
        logger.info(f"[API]   Sources 详情: {sources}")

        # 格式化来源（现在只包含 start_time）
        # 重要：不再使用 request.top_k 截取，而是使用 LLM 决定的 sources
        # 最多返回 6 条，防止 LLM 返回过多
        MAX_SOURCES = 6
        formatted_sources = []
        for source in sources[:MAX_SOURCES]:
            # Sources 现在只包含 start_time 字段
            if "start_time" in source and source["start_time"]:
                formatted_sources.append({
                    "start_time": source["start_time"]
                })

        # 记录实际返回的 sources 数量
        actual_sources_count = len(formatted_sources)
        if len(sources) > MAX_SOURCES:
            logger.info(f"[API]   LLM 返回了 {len(sources)} 条 sources，限制为前 {MAX_SOURCES} 条")
        else:
            logger.info(f"[API]   返回 LLM 决定的 {actual_sources_count} 条 sources")

        logger.info(f"[API] 返回给前端:")
        logger.info(f"[API]   query: {query_with_filters}")
        logger.info(f"[API]   answer: {answer[:100]}...")
        logger.info(f"[API]   sources: {formatted_sources}")

        return {
            "answer": answer,
            "sources": formatted_sources,
            "query": request.query
        }

    except Exception as e:
        logger.error(f"检索失败: {e}")
        raise HTTPException(status_code=500, detail=f"检索失败: {str(e)}")


@router.post("/video_segment_description")
async def get_video_segment_description(request: VideoSegmentDescriptionRequest):
    """
    通过元数据过滤获取视频片段的描述

    Args:
        request: 视频片段描述请求

    Returns:
        {
            "camera_id": "camera_001",
            "video_path": "xxx.mkv",
            "timestamp": 120.5,
            "description": "视频片段内容描述"
        }
    """
    from services import get_vllm_client
    from media_engine.extractor import extract_frame_at_time
    from PIL import Image
    import io

    logger.info(f"获取视频片段描述: {request.camera_id}/{request.video_path}")

    try:
        # 构建视频文件路径
        video_path = f"{settings.VIDEO_STORAGE_DIR}/{request.camera_id}/{request.video_path}"

        # 提取帧
        timestamp = request.timestamp or 0
        frame = extract_frame_at_time(video_path, timestamp)

        # 转换为 base64
        buffered = io.BytesIO()
        frame.save(buffered, format="JPEG")
        img_bytes = buffered.getvalue()
        import base64
        img_base64 = base64.b64encode(img_bytes).decode('utf-8')

        # 调用 VLLM 生成描述
        vllm_client = get_vllm_client()

        prompt = "请详细描述这个视频画面中的人物、动作和环境。"

        messages = [{
            "role": "user",
            "content": [
                {"type": "text", "text": prompt},
                {"type": "image_url", "image_url": {"url": f"data:image/jpeg;base64,{img_base64}"}}
            ]
        }]

        description = await vllm_client.generate(messages)

        logger.info(f"视频描述生成成功: {description[:100]}...")

        return {
            "camera_id": request.camera_id,
            "video_path": request.video_path,
            "timestamp": timestamp,
            "description": description
        }

    except Exception as e:
        logger.error(f"获取视频描述失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取描述失败: {str(e)}")


@router.get("/history")
async def get_chat_history(
    session_id: str,
    limit: int = 20
):
    """
    获取聊天历史

    Args:
        session_id: 会话ID
        limit: 返回最近几条历史

    Returns:
        {
            "session_id": "user_123",
            "history": [
                {
                    "role": "user",
                    "content": "查询内容",
                    "timestamp": "2026-03-09T12:00:00"
                },
                {
                    "role": "assistant",
                    "content": "回答内容",
                    "timestamp": "2026-03-09T12:00:05"
                }
            ]
        }
    """
    try:
        # 获取检索应用
        await _init_dependencies()

        if retrieval_app is None:
            raise HTTPException(status_code=503, detail="检索服务未初始化")

        logger.info(f"获取会话历史: session_id={session_id}, limit={limit}")

        # 从 checkpointer 获取状态历史
        config = {"configurable": {"thread_id": session_id}}

        try:
            # 直接使用 checkpointer 获取历史（异步方法）
            checkpointer = retrieval_app.checkpointer

            if checkpointer is None:
                logger.warning("Checkpointer 未初始化")
                return {
                    "session_id": session_id,
                    "history": [],
                    "total": 0
                }

            config = {"configurable": {"thread_id": session_id}}

            # 使用 alist 获取所有 checkpoint（异步迭代）
            checkpoint_tuples = []
            async for cpt in checkpointer.alist(config):
                checkpoint_tuples.append(cpt)

            logger.info(f"获取到 {len(checkpoint_tuples)} 个历史 checkpoint")

            # 提取历史消息
            history_messages = []

            for cpt in checkpoint_tuples[:-1]:  # 排除最后一个（当前状态）
                # CheckpointTuple.checkpoint['channel_values']['__start__']['messages']
                try:
                    checkpoint_data = cpt.checkpoint
                    if 'channel_values' in checkpoint_data:
                        channel_values = checkpoint_data['channel_values']
                        if '__start__' in channel_values:
                            state_data = channel_values['__start__']
                            if isinstance(state_data, dict) and 'messages' in state_data:
                                messages = state_data['messages']
                                # 取最后一条消息（通常是对话中的新消息）
                                if messages:
                                    msg = messages[-1]
                                    if msg.type == "human":
                                        history_messages.append({
                                            "role": "user",
                                            "content": msg.content,
                                        })
                                    elif msg.type == "ai":
                                        history_messages.append({
                                            "role": "assistant",
                                            "content": msg.content,
                                        })
                except Exception as e:
                    logger.warning(f"解析 checkpoint 失败: {e}")
                    continue

            # 反转顺序（最早的在前面）
            history_messages.reverse()

            # 限制数量
            history_messages = history_messages[-limit:]

            logger.info(f"返回 {len(history_messages)} 条历史消息")

            return {
                "session_id": session_id,
                "history": history_messages,
                "total": len(history_messages)
            }

        except Exception as e:
            logger.warning(f"无法获取会话历史: {e}")
            # 如果没有历史，返回空列表
            return {
                "session_id": session_id,
                "history": [],
                "total": 0
            }

    except Exception as e:
        logger.error(f"获取聊天历史失败: {e}")
        raise HTTPException(status_code=500, detail=f"获取历史失败: {str(e)}")
