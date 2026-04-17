# core/tools/retrieval_tools.py
"""
检索工具
统一管理所有检索相关的工具定义和执行逻辑

包括：
- 向量搜索（RAG 语义检索）
- 关键词检索
- 视频查看
"""
from typing import List, Dict, Any, Optional, Union
from pydantic import BaseModel, Field
from common.logger import get_logger

logger = get_logger(__name__)


# =============================================================================
# 工具定义（Pydantic BaseModel - 用于原生工具调用）
# =============================================================================

class GetMeetingSummaryInput(BaseModel):
    """
    获取会议总结（完整内容）

    当用户询问以下类型的问题时，优先使用此工具：
    1. 会议讨论了哪些主题/话题
    2. 会议中提到哪些公司/厂商/人名/组织
    3. 会议的结论、决议或共识
    4. 会议的时间安排和议程
    5. 人员离席、异常事件等特殊情况
    6. 待办事项和行动计划
    7. 会议的整体概要
    8. 达成的一致意见和争议点

    此工具直接从数据库读取结构化的会议总结，返回完整内容，
    包含：会议主题、概要、关键讨论、时间轴、异常事件、达成的共识、
    争议点、待办事项等所有部分。比向量搜索更精确、更全面。

    参数：
        meeting_id: 会议ID
    """
    meeting_id: str = Field(
        ...,
        description="会议ID，例如 'test_38min_meeting'"
    )
    query_keywords: str = Field(
        default="",
        description="[已废弃] 此参数不再使用，工具会返回完整内容"
    )


class VectorSearchInput(BaseModel):
    """
    向量语义搜索工具

    当用户询问以下类型的问题时，优先使用此工具：
    1. 描述性查询：如"有人在趴桌子吗？"、"有人离席吗？"
    2. 语义理解：如"讨论了什么技术方案"、"有没有提到PIM"
    3. 视觉内容查询：如"PPT展示了什么"、"有什么异常行为"
    4. 综合性查询：不明确具体关键词，但知道语义概念

    此工具使用向量嵌入进行语义检索，能理解同义词和相似表达。

    参数：
        query: 语义查询的关键词或句子
        top_k: 返回最相关的结果数量（默认5）
        camera_ids: [可选] 限制搜索的摄像头ID列表
        start_time/end_time: [可选] 时间范围过滤（相对会议开始的秒数）
    """
    query: str = Field(description="语义查询的关键词，例如 '趴桌子'、'人员离席'、'讨论存储技术'")
    camera_ids: Optional[List[str]] = Field(
        default=None,
        description="[可选] 要筛选的摄像头ID列表，例如 ['camera_001', 'camera_002']"
    )
    start_time: Optional[Union[str, int, float]] = Field(
        default=None,
        description="[可选] 筛选的开始时间（相对会议开始的秒数，如 100.0）"
    )
    end_time: Optional[Union[str, int, float]] = Field(
        default=None,
        description="[可选] 筛选的结束时间（相对会议开始的秒数）"
    )
    top_k: int = Field(default=5, description="返回最相关的结果数量")
    page: int = Field(default=1, description="[可选] 分页页码")


class KeywordSearchInput(BaseModel):
    """
    关键词精确检索工具

    当用户询问以下类型的问题时，使用此工具：
    1. 精确查找：如提到"海力士"的具体内容、包含"PIM"的对话
    2. 实体查找：如人名、公司名、产品名等专有名词
    3. 关键词组合：如同时包含"DDR"和"时序"的内容
    4. 向量搜索结果不理想时的补充检索

    此工具基于精确文本匹配，适合查找具体的词、短语或实体。

    参数：
        keywords: 搜索关键词（空格分隔多个关键词）
        match_type: 匹配模式，'OR'匹配任一关键词，'AND'匹配所有关键词
        top_k: 返回结果数量（默认5）
        camera_ids: [可选] 限制搜索的摄像头ID列表
        start_time/end_time: [可选] 时间范围过滤（相对会议开始的秒数）
    """
    keywords: str = Field(
        ...,
        description="搜索关键词，空格分隔多个关键词，例如 '海力士 三星' 或 'PIM 技术'"
    )
    match_type: str = Field(
        default="OR",
        description="匹配模式：'OR'（匹配任一关键词）或 'AND'（匹配所有关键词）"
    )
    camera_ids: Optional[List[str]] = Field(
        default=None,
        description="[可选] 限制搜索的摄像头ID列表"
    )
    start_time: Optional[float] = Field(
        default=None,
        description="[可选] 搜索的开始时间（相对会议开始的秒数）"
    )
    end_time: Optional[float] = Field(
        default=None,
        description="[可选] 搜索的结束时间（相对会议开始的秒数）"
    )
    top_k: int = Field(
        default=5,
        description="返回结果数量（默认5）"
    )


class ViewVideoInput(BaseModel):
    """
    查看视频工具（已禁用）

    注意：此工具暂时不可用
    """
    action: str = Field(
        ...,
        description="操作类型：'segment'（查看片段信息）或 'frame'（提取视频帧）"
    )
    segment_id: Optional[str] = Field(
        default=None,
        description="[可选] 视频片段ID（查看片段时需要）"
    )
    time_range: Optional[Dict[str, float]] = Field(
        default=None,
        description="[可选] 时间范围，例如 {'start': 100.0, 'end': 120.0}（单位：秒）"
    )
    camera_id: Optional[str] = Field(
        default=None,
        description="[可选] 摄像头ID（指定摄像头）"
    )


class GetTranscriptsInput(BaseModel):
    """
    获取会议转写文本（按时间范围）

    当用户询问以下类型的问题时，使用此工具：
    1. 查看某个时间段的详细讨论内容
    2. 了解特定时间点谁说了什么
    3. 查看某个时间段的所有对话
    4. 当向量搜索结果不够详细时，获取完整的转写文本

    此工具直接返回 ASR 转写的完整文本，包括：
    - 发言者（SPEAKER_XX）
    - 转写内容
    - 时间戳

    参数：
        meeting_id: 会议ID
        start_time: 开始时间（秒，相对会议开始）
        end_time: 结束时间（秒，相对会议开始）
        limit: 返回条数限制（默认不限制）
    """
    meeting_id: str = Field(
        ...,
        description="会议ID，例如 'test_38min_meeting'"
    )
    start_time: Optional[float] = Field(
        default=None,
        description="[可选] 开始时间（秒，相对会议开始），例如 100.0 表示会议开始后100秒"
    )
    end_time: Optional[float] = Field(
        default=None,
        description="[可选] 结束时间（秒，相对会议开始）"
    )
    limit: Optional[int] = Field(
        default=None,
        description="[可选] 返回条数限制（默认不限制，返回所有匹配的转写）"
    )


class GetSceneAnalysisInput(BaseModel):
    """
    获取场景分析内容（按时间范围）

    当用户询问以下类型的问题时，使用此工具：
    1. 查看某个时间段的场景描述
    2. 了解会议室的状态（多少人、是否有异常行为）
    3. 查看人员状态（趴桌子、离席等）
    4. 查看某个时间点的视觉信息

    此工具直接从向量数据库读取场景分析结果，包括：
    - 人员数量
    - 人员状态（趴桌子、睡觉、离席等异常行为）
    - PPT 可见性
    - 场景类型描述
    - 时间戳

    参数：
        meeting_id: 会议ID
        start_time: 开始时间（秒，相对会议开始）
        end_time: 结束时间（秒，相对会议开始）
        limit: 返回条数限制（默认不限制）
    """
    meeting_id: str = Field(
        ...,
        description="会议ID，例如 'test_38min_meeting'"
    )
    start_time: Optional[float] = Field(
        default=None,
        description="[可选] 开始时间（秒，相对会议开始），例如 100.0 表示会议开始后100秒"
    )
    end_time: Optional[float] = Field(
        default=None,
        description="[可选] 结束时间（秒，相对会议开始）"
    )
    limit: Optional[int] = Field(
        default=None,
        description="[可选] 返回条数限制（默认不限制，返回所有匹配的场景分析）"
    )


class GetPPTContentInput(BaseModel):
    """
    获取 PPT 内容（按时间范围）

    当用户询问以下类型的问题时，使用此工具：
    1. 查看某个时间段展示的 PPT 内容
    2. 了解 PPT 的标题和文字内容
    3. 查找特定 PPT 页面的展示时间
    4. 获取会议中所有 PPT 的文字信息

    此工具直接从向量数据库读取 PPT 识别结果，包括：
    - PPT 标题
    - PPT 文字内容
    - 展示时间
    - 当前人数（识别 PPT 时会议室的人数）

    参数：
        meeting_id: 会议ID
        start_time: 开始时间（秒，相对会议开始）
        end_time: 结束时间（秒，相对会议开始）
        limit: 返回条数限制（默认不限制）
    """
    meeting_id: str = Field(
        ...,
        description="会议ID，例如 'test_38min_meeting'"
    )
    start_time: Optional[float] = Field(
        default=None,
        description="[可选] 开始时间（秒，相对会议开始），例如 100.0 表示会议开始后100秒"
    )
    end_time: Optional[float] = Field(
        default=None,
        description="[可选] 结束时间（秒，相对会议开始）"
    )
    limit: Optional[int] = Field(
        default=None,
        description="[可选] 返回条数限制（默认不限制，返回所有匹配的 PPT 内容）"
    )


# =============================================================================
# 工具执行器
# =============================================================================

class RetrievalTools:
    """
    检索工具集
    封装所有检索相关的工具执行逻辑
    """

    def __init__(self, vector_store, db_session=None, embedding_client=None):
        """
        初始化检索工具

        Args:
            vector_store: 向量数据库实例（ChromaDB，可以是 LangChain 或原生 API）
            db_session: 数据库会话（可选，用于关键词检索和视频查询）
            embedding_client: Embedding 客户端（可选，用于原生 API 查询）
        """
        self.vector_store = vector_store
        self.db_session = db_session
        self.embedding_client = embedding_client
        logger.info("[RetrievalTools] 工具集已初始化")

    async def vector_search(
        self,
        query: str,
        top_k: int = 5,
        page: int = 1,
        camera_ids: Optional[List[str]] = None,
        start_time: Optional[Union[str, int, float]] = None,
        end_time: Optional[Union[str, int, float]] = None,
        meeting_id: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        """
        执行向量搜索（支持元数据过滤）

        Args:
            query: 搜索查询
            top_k: 返回结果数量
            page: 分页页码（向量检索场景中意义不大，保留以兼容接口）
            camera_ids: 摄像头ID过滤
            start_time: 开始时间过滤（Unix时间戳）
            end_time: 结束时间过滤（Unix时间戳）
            meeting_id: 会议ID（用于限定检索范围）

        Returns:
            检索结果列表，每个结果包含：
            - relevance_score: 相关性分数 (0-1)
            - camera_id: 摄像头ID
            - start_time_iso: 开始时间（ISO格式）
            - content_summary: 内容摘要
        """
        logger.info(f"[工具执行] vector_search (带过滤)")

        # 1. 构建元数据过滤器（ChromaDB 的 where 语法）
        filter_dict = {}

        # 会议ID过滤（安全性：防止跨会议检索）
        if meeting_id:
            filter_dict["meeting_id"] = meeting_id
            logger.info(f"  ✓ 应用会议ID过滤: {meeting_id}")
        else:
            logger.warning(f"  ⚠️  未提供 meeting_id，可能跨会议检索！")

        # 注意：向量数据库元数据中没有 camera_id 字段
        # 如需按摄像头过滤，需要通过 VideoSegment 表关联查询
        # if camera_ids:
        #     filter_dict["camera_id"] = {"$in": camera_ids}

        if start_time:
            filter_dict["absolute_start_time"] = {"$gte": float(start_time)}

        if end_time:
            # 注意：ChromaDB 的过滤语法，需要合并时间条件
            if "absolute_start_time" in filter_dict:
                # 已有 start_time，需要添加 $lte
                filter_dict["absolute_start_time"]["$lte"] = float(end_time)
            else:
                filter_dict["absolute_start_time"] = {"$lte": float(end_time)}

        logger.info(f"  搜索查询: '{query}'")
        logger.info(f"  K值: {top_k}, Page: {page} (page 在向量检索中意义不大)")
        logger.info(f"  Where 过滤器: {filter_dict}")

        # 2. 执行搜索
        results = []

        # 优先使用原生 chromadb API（支持异步 embedding）
        if self.embedding_client:
            try:
                # 获取 chromadb collection
                import chromadb
                if hasattr(self.vector_store, '_collection'):
                    collection = self.vector_store._collection
                else:
                    # 如果是 LangChain ChromaDB，尝试获取内部 collection
                    collection = self.vector_store._collection

                # 生成查询向量
                query_embeddings = await self.embedding_client.embed([query])

                # 执行查询
                query_result = collection.query(
                    query_embeddings=query_embeddings,
                    n_results=top_k,
                    where=filter_dict if filter_dict else None
                )

                # 格式化结果
                if query_result['ids'] and query_result['ids'][0]:
                    for i, doc_id in enumerate(query_result['ids'][0]):
                        # 计算相关性分数（chromadb 返回的是距离）
                        distance = query_result['distances'][0][i] if 'distances' in query_result else 0
                        relevance_score = max(0.0, 1.0 - distance / 2.0)

                        metadata = query_result['metadatas'][0][i]
                        document_type = metadata.get('document_type', metadata.get('analysis_type', 'transcript'))

                        # 根据文档类型设置不同的字段
                        result_item = {
                            'type': document_type,  # 使用正确的文档类型
                            'content': query_result['documents'][0][i] if 'documents' in query_result else '',
                            'start_time': metadata.get('start_time'),  # 可能是 None
                            'end_time': metadata.get('end_time'),  # 新增：结束时间
                            'relevance_score': relevance_score,
                        }

                        # 根据类型添加特定字段
                        if document_type == 'time_segment' or document_type == 'audio_transcription':
                            result_item['speaker'] = metadata.get('speaker', 'unknown')
                            result_item['transcript_id'] = metadata.get('transcript_id')
                            result_item['segment_duration'] = metadata.get('segment_duration')
                        elif document_type == 'scene_analysis':
                            result_item['persons_count'] = metadata.get('persons_count', 0)
                            result_item['has_ppt'] = metadata.get('has_ppt', False)
                            result_item['ppt_title'] = metadata.get('ppt_title', '')
                            result_item['scene_type'] = metadata.get('scene_type', '')
                        elif document_type == 'ppt_content':
                            result_item['ppt_title'] = metadata.get('ppt_title', '')
                            result_item['persons_count'] = metadata.get('persons_count', 0)
                            result_item['ppt_json'] = metadata.get('ppt_json', '')

                        results.append(result_item)

                logger.info(f"  检索到 {len(results)} 条结果（原生 API）")
                return results

            except Exception as e:
                logger.warning(f"原生 API 查询失败: {e}，降级到 LangChain API")

        # 降级：使用 LangChain 的 similarity_search_with_score（需要同步 embedding）
        import asyncio
        loop = asyncio.get_event_loop()

        if filter_dict:
            search_kwargs = {
                "k": top_k,
                "filter": filter_dict
            }
        else:
            search_kwargs = {
                "k": top_k
            }

        # 在线程池中执行同步的向量搜索
        langchain_results = await loop.run_in_executor(
            None,
            lambda: self.vector_store.similarity_search_with_score(
                query,
                **search_kwargs
            )
        )

        # 3. 格式化结果以便 LLM 阅读
        formatted_results = []
        for doc, score in langchain_results:
            metadata = doc.metadata
            # Chroma 使用 L2 距离，分数越小越好
            # 转换为 (0-1) 的相关性分数
            relevance_score = max(0.0, 1.0 - score / 2.0)

            document_type = metadata.get('document_type', metadata.get('analysis_type', 'transcript'))

            # 根据文档类型设置不同的字段
            result_item = {
                'type': document_type,  # 使用正确的文档类型
                'content': doc.page_content,
                'start_time': metadata.get('start_time'),
                'end_time': metadata.get('end_time'),  # 新增：结束时间
                'relevance_score': relevance_score,
            }

            # 根据类型添加特定字段
            if document_type == 'time_segment' or document_type == 'audio_transcription':
                result_item['speaker'] = metadata.get('speaker', 'unknown')
                result_item['transcript_id'] = metadata.get('transcript_id')
                result_item['segment_duration'] = metadata.get('segment_duration')
            elif document_type == 'scene_analysis':
                result_item['persons_count'] = metadata.get('persons_count', 0)
                result_item['has_ppt'] = metadata.get('has_ppt', False)
                result_item['ppt_title'] = metadata.get('ppt_title', '')
                result_item['scene_type'] = metadata.get('scene_type', '')
            elif document_type == 'ppt_content':
                result_item['ppt_title'] = metadata.get('ppt_title', '')
                result_item['persons_count'] = metadata.get('persons_count', 0)
                result_item['ppt_json'] = metadata.get('ppt_json', '')

            formatted_results.append(result_item)

        logger.info(f"  检索到 {len(formatted_results)} 条结果（LangChain API）")
        return formatted_results

    async def rag_search(
        self,
        query: str,
        meeting_id: Optional[str] = None,
        camera_ids: Optional[List[str]] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        执行 RAG 语义检索（alias for vector_search）

        Args:
            query: 搜索查询
            meeting_id: 会议ID（用于限定检索范围）
            camera_ids: 摄像头ID过滤
            start_time: 开始时间过滤
            end_time: 结束时间过滤
            top_k: 返回结果数量

        Returns:
            检索结果列表
        """
        # 直接调用 vector_search（忽略 page 参数）
        return await self.vector_search(
            query=query,
            top_k=top_k,
            camera_ids=camera_ids,
            start_time=start_time,
            end_time=end_time,
            meeting_id=meeting_id
        )

    async def keyword_search(
        self,
        keywords: str,
        match_type: str = "OR",
        meeting_id: Optional[str] = None,
        camera_ids: Optional[List[str]] = None,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        top_k: int = 5
    ) -> List[Dict[str, Any]]:
        """
        执行关键词检索

        Args:
            keywords: 搜索关键词（空格分隔）
            match_type: 匹配模式（'OR' 或 'AND'）
            meeting_id: 会议ID（用于限定检索范围）
            camera_ids: 摄像头ID过滤
            start_time: 开始时间过滤
            end_time: 结束时间过滤
            top_k: 返回结果数量

        Returns:
            检索结果列表
        """
        logger.info(f"[工具执行] keyword_search")
        logger.info(f"  关键词: '{keywords}' (模式: {match_type})")
        if meeting_id:
            logger.info(f"  ✓ 应用会议ID过滤: {meeting_id}")
        else:
            logger.warning(f"  ⚠️  未提供 meeting_id，可能跨会议检索！")

        # 如果有数据库会话，使用数据库进行关键词搜索
        if self.db_session:
            from models.meeting import Transcript
            from sqlalchemy import or_, and_

            # 构建查询
            keyword_list = keywords.split()
            query = self.db_session.query(Transcript)

            # 关键词过滤
            if match_type == "OR":
                keyword_filter = or_(
                    *[Transcript.text.ilike(f"%{kw}%") for kw in keyword_list]
                )
            else:  # AND
                keyword_filter = and_(
                    *[Transcript.text.ilike(f"%{kw}%") for kw in keyword_list]
                )

            query = query.filter(keyword_filter)

            # 会议ID过滤（安全性：防止跨会议检索）
            if meeting_id:
                query = query.filter(Transcript.meeting_id == meeting_id)

            # 注意：Transcript 表没有 camera_id 字段（转录是会议级别的）
            # 如需按摄像头过滤，需要先通过 VideoSegment 表获取相关的 segment_id
            # if camera_ids:
            #     query = query.filter(Transcript.camera_id.in_(camera_ids))

            # 时间过滤
            if start_time:
                query = query.filter(Transcript.start_time >= start_time)
            if end_time:
                query = query.filter(Transcript.end_time <= end_time)

            # 执行查询
            results = query.limit(top_k).all()

            # 格式化结果
            formatted_results = []
            for transcript in results:
                # 获取演讲者名称
                speaker = "unknown"
                if transcript.participant:
                    speaker = transcript.participant.name or f"SPEAKER_{transcript.participant_id}"

                formatted_results.append({
                    "type": "transcript",  # 明确类型
                    "content": transcript.text,  # 实际内容
                    "start_time": float(transcript.start_time),  # 秒数
                    "end_time": float(transcript.end_time) if transcript.end_time else None,
                    "speaker": speaker,  # 演讲者
                    "relevance_score": 1.0,  # 关键词匹配暂时给固定分数
                    "transcript_id": transcript.id
                })

            logger.info(f"  从数据库检索到 {len(formatted_results)} 条结果")
            return formatted_results

        else:
            # 降级：使用向量存储的 where 子句进行简单匹配
            # 注意：这不是真正的关键词搜索，只是过滤
            logger.warning("  无数据库会话，使用向量存储进行过滤（非真正关键词搜索）")

            # 将关键词作为查询进行语义搜索
            import asyncio
            loop = asyncio.get_event_loop()

            filter_dict = {}

            # 会议ID过滤（安全性：防止跨会议检索）
            if meeting_id:
                filter_dict["meeting_id"] = meeting_id

            if camera_ids:
                filter_dict["camera_id"] = {"$in": camera_ids}
            if start_time:
                filter_dict["absolute_start_time"] = {"$gte": float(start_time)}
            if end_time:
                if "absolute_start_time" in filter_dict:
                    filter_dict["absolute_start_time"]["$lte"] = float(end_time)
                else:
                    filter_dict["absolute_start_time"] = {"$lte": float(end_time)}

            search_kwargs = {"k": top_k}
            if filter_dict:
                search_kwargs["filter"] = filter_dict

            results = await loop.run_in_executor(
                None,
                lambda: self.vector_store.similarity_search_with_score(keywords, **search_kwargs)
            )

            # 过滤结果，检查是否包含关键词
            keyword_list = keywords.split()
            formatted_results = []

            for doc, score in results:
                content = doc.page_content.lower()

                # 检查关键词匹配
                if match_type == "OR":
                    has_match = any(kw.lower() in content for kw in keyword_list)
                else:  # AND
                    has_match = all(kw.lower() in content for kw in keyword_list)

                if has_match:
                    metadata = doc.metadata
                    relevance_score = max(0.0, 1.0 - score / 2.0)
                    formatted_results.append({
                        'type': 'transcript',
                        'content': doc.page_content,
                        'start_time': metadata.get('start_time'),
                        'speaker': metadata.get('speaker', 'unknown'),
                        'camera_id': metadata.get('camera_id'),  # 可能为 None
                        'relevance_score': relevance_score,
                        'transcript_id': metadata.get('transcript_id')
                    })

            logger.info(f"  从向量存储检索到 {len(formatted_results)} 条匹配结果")
            return formatted_results

    async def get_meeting_summary(
        self,
        meeting_id: str,
        query_keywords: str = ""
    ) -> Dict[str, Any]:
        """
        获取会议总结（完整内容）

        从数据库读取会议总结，返回完整的结构化内容
        注意：不再根据关键词过滤，而是返回全部内容，让 LLM 自行提取相关信息

        Args:
            meeting_id: 会议ID
            query_keywords: 查询关键词（已废弃，保留参数兼容性）

        Returns:
            完整的会议总结信息（包含所有部分）
        """
        logger.info(f"[工具执行] get_meeting_summary")
        logger.info(f"  会议ID: {meeting_id}")
        logger.info(f"  查询关键词: {query_keywords if query_keywords else '（无）'}")

        if not self.db_session:
            logger.warning("  无数据库会话")
            return {
                "error": "无数据库会话，无法查询会议总结"
            }

        try:
            from models.meeting import Summary
            import json

            # 查询会议总结（优先查找 structured 类型，否则查找最新的）
            summary = self.db_session.query(Summary).filter(
                Summary.meeting_id == meeting_id,
                Summary.summary_type == "structured"
            ).first()

            if not summary:
                # 如果没有 structured，查找最新的
                summary = self.db_session.query(Summary).filter(
                    Summary.meeting_id == meeting_id
                ).order_by(Summary.created_at.desc()).first()

            if not summary:
                logger.warning(f"  未找到会议 {meeting_id} 的总结")
                return {
                    "error": f"未找到会议 {meeting_id} 的总结",
                    "meeting_id": meeting_id
                }

            logger.info(f"  找到会议总结: {summary.summary_type}")

            # 解析 content_json
            if not summary.content_json:
                # 如果没有 content_json，返回原始 content
                return {
                    "type": "meeting_summary",
                    "meeting_id": meeting_id,
                    "summary_type": summary.summary_type,
                    "content": summary.content,
                    "created_at": summary.created_at.isoformat() if summary.created_at else None
                }

            try:
                content_data = json.loads(summary.content_json)
            except json.JSONDecodeError:
                logger.warning("  content_json 解析失败，使用 content 字段")
                return {
                    "type": "meeting_summary",
                    "meeting_id": meeting_id,
                    "summary_type": summary.summary_type,
                    "content": summary.content,
                    "created_at": summary.created_at.isoformat() if summary.created_at else None
                }

            # 根据查询关键词提取相关内容
            # 注意：现在直接返回全部内容，不做关键词过滤
            relevant_parts = []

            # 1. 会议主题
            if content_data.get("meeting_topic"):
                relevant_parts.append(f"【会议主题】\n{content_data['meeting_topic']}")

            # 2. 会议概要
            if content_data.get("summary"):
                relevant_parts.append(f"\n【会议概要】\n{content_data['summary']}")

            # 3. 关键讨论
            if content_data.get("key_discussions"):
                relevant_parts.append("\n【关键讨论】")
                for discussion in content_data["key_discussions"]:
                    topic = discussion.get("topic", "")
                    discussion_summary = discussion.get("summary", "")
                    time_refs = discussion.get("time_refs", [])
                    relevant_parts.append(f"\n主题: {topic}")
                    relevant_parts.append(f"时间: {', '.join(time_refs)}")
                    relevant_parts.append(f"内容: {discussion_summary}")

            # 4. 时间轴事件
            if content_data.get("timeline"):
                relevant_parts.append("\n【时间轴事件】")
                for event in content_data["timeline"][:20]:  # 限制显示20条
                    time_str = event.get("start_time", "")
                    headline = event.get("headline", "")
                    detail = event.get("detail", "")
                    category = event.get("category", "")
                    relevant_parts.append(f"\n{time_str} - {headline}")
                    if category != "discussion":
                        relevant_parts.append(f"  类别: {category}")
                    if detail:
                        relevant_parts.append(f"  详情: {detail}")

            # 5. 异常事件
            if content_data.get("unexpected_events"):
                relevant_parts.append("\n【异常事件】")
                for event in content_data["unexpected_events"]:
                    time_str = event.get("time", "")
                    event_desc = event.get("event", "")
                    detail = event.get("detail", "")
                    relevant_parts.append(f"\n{time_str} - {event_desc}")
                    if detail:
                        relevant_parts.append(f"  详情: {detail}")

            # 6. 讨论结果
            if content_data.get("discussion_results"):
                results = content_data["discussion_results"]

                # 达成一致的内容
                if results.get("agreed"):
                    relevant_parts.append("\n【达成的共识】")
                    for item in results["agreed"]:
                        content = item.get("content", "")
                        time = item.get("time", "")
                        certainty = item.get("certainty", "")
                        relevant_parts.append(f"\n{time} (置信度: {certainty})")
                        relevant_parts.append(f"  {content}")

                # 未达成一致的内容
                if results.get("not_agreed"):
                    relevant_parts.append("\n【争议点/未达成一致】")
                    for item in results["not_agreed"]:
                        content = item.get("content", "")
                        time = item.get("time", "")
                        relevant_parts.append(f"\n{time}: {content}")

                # 待办事项
                if results.get("action_items"):
                    relevant_parts.append("\n【待办事项】")
                    for item in results["action_items"]:
                        content = item.get("content", "")
                        owner = item.get("owner", "")
                        deadline = item.get("deadline", "")
                        relevant_parts.append(f"\n负责人: {owner} | 截止: {deadline}")
                        relevant_parts.append(f"  内容: {content}")

            # 组合结果
            summary_content = "\n".join(relevant_parts)

            logger.info(f"  提取了 {len(relevant_parts)} 个相关部分")

            return {
                "type": "meeting_summary",
                "meeting_id": meeting_id,
                "summary_type": summary.summary_type,
                "content": summary_content,
                "created_at": summary.created_at.isoformat() if summary.created_at else None,
                "time_range_start": summary.time_range_start,
                "time_range_end": summary.time_range_end,
                "participant_count": summary.participant_count,
                "total_duration": summary.total_duration
            }

        except Exception as e:
            logger.error(f"  查询会议总结失败: {e}")
            import traceback
            traceback.print_exc()
            return {
                "error": f"查询会议总结失败: {str(e)}",
                "meeting_id": meeting_id
            }

    async def view_video(
        self,
        action: str,
        segment_id: Optional[str] = None,
        time_range: Optional[Dict[str, float]] = None,
        camera_id: Optional[str] = None,
        meeting_id: Optional[str] = None
    ) -> Dict[str, Any]:
        """
        查看视频

        Args:
            action: 操作类型（'segment' 或 'frame'）
            segment_id: 片段ID
            time_range: 时间范围
            camera_id: 摄像头ID
            meeting_id: 会议ID（用于限定检索范围）

        Returns:
            视频信息或帧信息
        """
        logger.info(f"[工具执行] view_video")
        logger.info(f"  操作: {action}")
        if meeting_id:
            logger.info(f"  会议ID: {meeting_id}")

        if action == "segment":
            # 查询视频片段信息
            if self.db_session:
                from models.meeting import VideoSegment

                query = self.db_session.query(VideoSegment)

                # 会议ID过滤（安全性：防止跨会议检索）
                if meeting_id:
                    query = query.filter(VideoSegment.meeting_id == meeting_id)

                if segment_id:
                    segment = query.filter(VideoSegment.id == segment_id).first()
                    if segment:
                        return {
                            "type": "video_segment",
                            "segment_id": segment.id,
                            "camera_id": segment.camera_id,
                            "file_path": segment.file_path,
                            "start_time": segment.start_time,
                            "duration": segment.duration,
                            "description": f"视频片段 {segment_id}，时长 {segment.duration} 秒"
                        }
                    else:
                        return {"error": f"未找到片段 {segment_id}"}

                elif time_range and camera_id:
                    # 查找指定时间范围的片段
                    start = time_range.get("start", 0)
                    end = time_range.get("end", start + 10)

                    segments = query.filter(
                        VideoSegment.camera_id == camera_id,
                        VideoSegment.start_time <= end,
                        VideoSegment.start_time + VideoSegment.duration >= start
                    ).all()

                    if segments:
                        segment_list = []
                        for seg in segments:
                            segment_list.append({
                                "segment_id": seg.id,
                                "camera_id": seg.camera_id,
                                "file_path": seg.file_path,
                                "start_time": seg.start_time,
                                "duration": seg.duration
                            })
                        return {
                            "type": "video_segment_list",
                            "segments": segment_list,
                            "description": f"找到 {len(segments)} 个相关视频片段"
                        }
                    else:
                        return {"error": f"未找到 {camera_id} 在 {start}-{end} 秒的片段"}
                else:
                    return {"error": "查看片段需要提供 segment_id 或 (time_range + camera_id)"}
            else:
                return {"error": "无数据库会话，无法查询视频片段"}

        elif action == "frame":
            # 提取视频帧（这里只返回信息，实际提取由前端处理）
            return {
                "type": "video_frame",
                "description": "提取视频帧功能需要前端实现",
                "action": action,
                "time_range": time_range,
                "camera_id": camera_id
            }

        else:
            return {"error": f"未知的操作类型: {action}"}

    async def get_transcripts(
        self,
        meeting_id: str,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        获取会议转写文本（按时间范围）

        Args:
            meeting_id: 会议ID
            start_time: 开始时间（秒，相对会议开始）
            end_time: 结束时间（秒，相对会议开始）
            limit: 返回条数限制

        Returns:
            转写文本列表
        """
        logger.info(f"[工具执行] get_transcripts")
        logger.info(f"  会议ID: {meeting_id}")
        logger.info(f"  时间范围: {start_time}s - {end_time}s")
        logger.info(f"  限制: {limit if limit else '无限制'}")

        if not self.db_session:
            logger.warning("  无数据库会话")
            return {
                "error": "无数据库会话，无法查询转写文本"
            }

        try:
            from models.meeting import Transcript
            from sqlalchemy.orm import selectinload

            # 构建查询（使用 selectinload 预加载 participant）
            query = self.db_session.query(Transcript).options(
                selectinload(Transcript.participant)
            ).filter(
                Transcript.meeting_id == meeting_id
            )

            # 应用时间过滤
            if start_time is not None:
                query = query.filter(Transcript.start_time >= start_time)
            if end_time is not None:
                query = query.filter(Transcript.end_time <= end_time)

            # 排序
            query = query.order_by(Transcript.start_time)

            # 应用数量限制
            if limit:
                query = query.limit(limit)

            # 执行查询
            transcripts = query.all()

            if not transcripts:
                logger.warning(f"  未找到符合条件的转写文本")
                return {
                    "type": "transcripts",
                    "meeting_id": meeting_id,
                    "count": 0,
                    "transcripts": [],
                    "message": "未找到符合条件的转写文本"
                }

            # 格式化结果
            transcript_list = []
            for t in transcripts:
                # 获取 speaker 信息（从 participant 关系）
                speaker = "未知"
                if t.participant:
                    speaker = t.participant.name or t.participant_id or "未知"

                transcript_list.append({
                    "id": t.id,
                    "speaker": speaker,
                    "text": t.text,
                    "start_time": t.start_time,
                    "end_time": t.end_time,
                    "confidence": t.confidence
                })

            logger.info(f"  找到 {len(transcript_list)} 条转写记录")

            # 生成文本摘要
            summary_parts = []
            for t in transcript_list[:10]:  # 只显示前10条作为摘要
                speaker = t.get("speaker", "未知")
                text = t.get("text", "")[:80]
                time_str = f"{t.get('start_time', 0):.1f}-{t.get('end_time', 0):.1f}s"
                summary_parts.append(f"[{speaker}] ({time_str}): {text}...")

            if len(transcript_list) > 10:
                summary_parts.append(f"... (还有 {len(transcript_list) - 10} 条)")

            return {
                "type": "transcripts",
                "meeting_id": meeting_id,
                "count": len(transcript_list),
                "transcripts": transcript_list,
                "summary": "\n".join(summary_parts),
                "time_range": {
                    "start": start_time,
                    "end": end_time
                }
            }

        except Exception as e:
            logger.error(f"  查询转写文本失败: {e}")
            import traceback
            traceback.print_exc()
            return {
                "error": f"查询转写文本失败: {str(e)}",
                "meeting_id": meeting_id
            }

    async def get_scene_analysis(
        self,
        meeting_id: str,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        获取场景分析内容

        从向量数据库中查询指定时间范围内的场景分析记录。

        Args:
            meeting_id: 会议ID
            start_time: 开始时间（秒，相对会议开始）
            end_time: 结束时间（秒，相对会议开始）
            limit: 返回条数限制

        Returns:
            场景分析结果列表
        """
        logger.info(f"[工具执行] get_scene_analysis")
        logger.info(f"  会议ID: {meeting_id}")
        logger.info(f"  时间范围: {start_time}s - {end_time}s")
        logger.info(f"  限制: {limit}")

        try:
            import chromadb

            # 获取 chromadb collection
            if hasattr(self.vector_store, '_collection'):
                collection = self.vector_store._collection
            else:
                collection = self.vector_store._collection

            # 构建查询条件
            # ChromaDB 不支持复杂的时间范围查询，只使用基础过滤
            filter_dict = {
                "$and": [
                    {"meeting_id": meeting_id},
                    {"document_type": "scene_analysis"}
                ]
            }

            # 计算 limit（默认取 100 条，然后在 Python 中过滤）
            fetch_limit = 100 if limit is None or limit > 100 else limit * 2

            # 使用 query() 方法获取文档
            if not self.embedding_client:
                logger.error("  缺少 embedding_client，无法执行查询")
                return {
                    "error": "缺少 embedding_client",
                    "meeting_id": meeting_id
                }

            # 使用通用的查询文本
            query_embeddings = await self.embedding_client.embed(["场景分析"])

            # 执行查询
            query_result = collection.query(
                query_embeddings=query_embeddings,
                where=filter_dict,
                n_results=fetch_limit
            )

            # 如果没有结果，返回空
            if not query_result or not query_result['ids'] or not query_result['ids'][0]:
                logger.info(f"  找到 0 条场景分析记录")
                return {
                    "type": "scene_analysis",
                    "meeting_id": meeting_id,
                    "count": 0,
                    "scenes": [],
                    "summary": "未找到场景分析记录"
                }

            # 格式化结果并在 Python 中过滤时间范围
            scene_list = []
            for i, doc_id in enumerate(query_result['ids'][0]):
                metadata = query_result['metadatas'][0][i]
                content = query_result['documents'][0][i] if query_result['documents'] and query_result['documents'][0] else ""

                scene_start_time = metadata.get('start_time', 0)

                # 在 Python 中应用时间范围过滤
                if start_time is not None and scene_start_time < start_time:
                    continue
                if end_time is not None and scene_start_time > end_time:
                    continue

                # 按 start_time 排序
                scene_start_time = metadata.get('start_time', 0)

                scene_list.append({
                    "id": doc_id,
                    "content": content,
                    "start_time": scene_start_time,
                    "end_time": metadata.get('end_time'),
                    "camera_id": metadata.get('camera_id', 'unknown'),
                    "persons_count": metadata.get('persons_count', 0),
                    "has_ppt": metadata.get('has_ppt', False),
                    "ppt_title": metadata.get('ppt_title', ''),
                    "scene_type": metadata.get('scene_type', '')
                })

            # 按 start_time 排序
            scene_list.sort(key=lambda x: x['start_time'])

            # 应用 limit 限制
            if limit is not None and len(scene_list) > limit:
                scene_list = scene_list[:limit]

            logger.info(f"  找到 {len(scene_list)} 条场景分析记录")

            # 生成摘要
            summary_parts = []
            for scene in scene_list[:10]:
                time_str = f"{scene['start_time']:.1f}s"
                content_preview = scene['content'][:60] if scene['content'] else ""
                summary_parts.append(f"[{time_str}] {content_preview}...")

            if len(scene_list) > 10:
                summary_parts.append(f"... (还有 {len(scene_list) - 10} 条)")

            return {
                "type": "scene_analysis",
                "meeting_id": meeting_id,
                "count": len(scene_list),
                "scenes": scene_list,
                "summary": "\n".join(summary_parts),
                "time_range": {
                    "start": start_time,
                    "end": end_time
                }
            }

        except Exception as e:
            logger.error(f"  查询场景分析失败: {e}")
            import traceback
            traceback.print_exc()
            return {
                "error": f"查询场景分析失败: {str(e)}",
                "meeting_id": meeting_id
            }

    async def get_ppt_content(
        self,
        meeting_id: str,
        start_time: Optional[float] = None,
        end_time: Optional[float] = None,
        limit: Optional[int] = None
    ) -> Dict[str, Any]:
        """
        获取 PPT 内容

        从向量数据库中查询指定时间范围内的 PPT 内容记录。

        Args:
            meeting_id: 会议ID
            start_time: 开始时间（秒，相对会议开始）
            end_time: 结束时间（秒，相对会议开始）
            limit: 返回条数限制

        Returns:
            PPT 内容结果列表
        """
        logger.info(f"[工具执行] get_ppt_content")
        logger.info(f"  会议ID: {meeting_id}")
        logger.info(f"  时间范围: {start_time}s - {end_time}s")
        logger.info(f"  限制: {limit}")

        try:
            import chromadb

            # 获取 chromadb collection
            if hasattr(self.vector_store, '_collection'):
                collection = self.vector_store._collection
            else:
                collection = self.vector_store._collection

            # 构建查询条件
            # ChromaDB 不支持复杂的时间范围查询，只使用基础过滤
            filter_dict = {
                "$and": [
                    {"meeting_id": meeting_id},
                    {"document_type": "ppt_content"}
                ]
            }

            # 计算 limit（默认取 100 条，然后在 Python 中过滤）
            fetch_limit = 100 if limit is None or limit > 100 else limit * 2

            # 使用 query() 方法获取文档
            if not self.embedding_client:
                logger.error("  缺少 embedding_client，无法执行查询")
                return {
                    "error": "缺少 embedding_client",
                    "meeting_id": meeting_id
                }

            # 使用通用的查询文本
            query_embeddings = await self.embedding_client.embed(["PPT内容"])

            # 执行查询
            query_result = collection.query(
                query_embeddings=query_embeddings,
                where=filter_dict,
                n_results=fetch_limit
            )

            # 如果没有结果，返回空
            if not query_result or not query_result['ids'] or not query_result['ids'][0]:
                logger.info(f"  找到 0 条 PPT 内容记录")
                return {
                    "type": "ppt_content",
                    "meeting_id": meeting_id,
                    "count": 0,
                    "ppts": [],
                    "summary": "未找到 PPT 内容记录"
                }

            # 格式化结果并在 Python 中过滤时间范围
            ppt_list = []
            for i, doc_id in enumerate(query_result['ids'][0]):
                metadata = query_result['metadatas'][0][i]
                content = query_result['documents'][0][i] if query_result['documents'] and query_result['documents'][0] else ""

                ppt_start_time = metadata.get('start_time', 0)

                # 在 Python 中应用时间范围过滤
                if start_time is not None and ppt_start_time < start_time:
                    continue
                if end_time is not None and ppt_start_time > end_time:
                    continue

                ppt_start_time = metadata.get('start_time', 0)

                ppt_list.append({
                    "id": doc_id,
                    "content": content,
                    "start_time": ppt_start_time,
                    "end_time": metadata.get('end_time'),
                    "camera_id": metadata.get('camera_id', 'unknown'),
                    "ppt_title": metadata.get('ppt_title', ''),
                    "persons_count": metadata.get('persons_count', 0),
                    "ppt_json": metadata.get('ppt_json', '')
                })

            # 按 start_time 排序
            ppt_list.sort(key=lambda x: x['start_time'])

            # 应用 limit 限制
            if limit is not None and len(ppt_list) > limit:
                ppt_list = ppt_list[:limit]

            logger.info(f"  找到 {len(ppt_list)} 条 PPT 内容记录")

            # 生成摘要
            summary_parts = []
            for ppt in ppt_list[:10]:
                time_str = f"{ppt['start_time']:.1f}s"
                title = ppt['ppt_title'] if ppt['ppt_title'] else "无标题"
                content_preview = ppt['content'][:50] if ppt['content'] else ""
                summary_parts.append(f"[{time_str}] {title}: {content_preview}...")

            if len(ppt_list) > 10:
                summary_parts.append(f"... (还有 {len(ppt_list) - 10} 条)")

            return {
                "type": "ppt_content",
                "meeting_id": meeting_id,
                "count": len(ppt_list),
                "ppts": ppt_list,
                "summary": "\n".join(summary_parts),
                "time_range": {
                    "start": start_time,
                    "end": end_time
                }
            }

        except Exception as e:
            logger.error(f"  查询 PPT 内容失败: {e}")
            import traceback
            traceback.print_exc()
            return {
                "error": f"查询 PPT 内容失败: {str(e)}",
                "meeting_id": meeting_id
            }


# =============================================================================
# 导出
# =============================================================================

__all__ = [
    "VectorSearchInput",
    "KeywordSearchInput",
    "GetMeetingSummaryInput",
    "GetTranscriptsInput",
    "GetSceneAnalysisInput",
    "GetPPTContentInput",
    "ViewVideoInput",
    "RetrievalTools",
]
