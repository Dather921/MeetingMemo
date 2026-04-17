# services/reranker_client.py
"""
Reranker 服务客户端
支持两种模式：
1. Qwen3-Reranker（推荐）：使用专门的 Reranker 模型 + /v1/rerank 接口
2. LLM Fallback（降级）：使用通用 LLM + Prompt 工程
"""
import json
import asyncio
from typing import List, Dict, Any, Optional
from common.logger import get_logger
from common.config import settings
from services.vllm_client import VLLMClient

logger = get_logger(__name__)


class RerankerClient:
    """
    Reranker 客户端（支持两种模式）

    优先使用 Qwen3-Reranker，失败时降级到 LLM
    """

    def __init__(
        self,
        vllm_client: Optional[VLLMClient] = None,
        use_llm_fallback: Optional[bool] = None
    ):
        """
        初始化 Reranker 客户端

        Args:
            vllm_client: VLLM 客户端实例（用于 LLM 降级模式）
            use_llm_fallback: 是否强制使用 LLM 模式，默认从配置读取
        """
        self.use_llm_fallback = use_llm_fallback if use_llm_fallback is not None else settings.RERANKER_USE_LLM_FALLBACK
        self.top_k = settings.RERANKER_TOP_K

        # Qwen3-Reranker 客户端（延迟加载）
        self._qwen3_client = None

        # LLM 客户端（降级模式）
        self.vllm_client = vllm_client or VLLMClient(
            base_url=settings.VLM_API_BASE,
            timeout=settings.RERANKER_TIMEOUT,
            max_retries=settings.RERANKER_MAX_RETRIES
        )

        if self.use_llm_fallback:
            logger.info(f"Reranker 客户端初始化完成（LLM 模式），Top-K: {self.top_k}")
        else:
            logger.info(f"Reranker 客户端初始化完成（Qwen3-Reranker 模式），Top-K: {self.top_k}")

    @property
    def qwen3_client(self):
        """延迟加载 Qwen3-Reranker 客户端"""
        if self._qwen3_client is None and not self.use_llm_fallback:
            try:
                from services.qwen3_reranker_client import Qwen3RerankerClient
                self._qwen3_client = Qwen3RerankerClient()
                logger.info("Qwen3-Reranker 客户端加载成功")
            except Exception as e:
                logger.warning(f"Qwen3-Reranker 客户端加载失败: {e}，将使用 LLM 降级模式")
                self._qwen3_client = False  # 标记为加载失败
        return self._qwen3_client

    async def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        对检索结果进行重排序

        优先使用 Qwen3-Reranker，失败时降级到 LLM

        Args:
            query: 用户查询
            documents: 检索到的文档列表，每个文档包含 content 和 metadata
            top_k: 返回前 K 个结果，默认使用配置值

        Returns:
            重排序后的文档列表，添加 rerank_score 字段
        """
        if not documents:
            return []

        if len(documents) <= 1:
            # 只有一个结果，无需重排序
            return documents

        top_k = top_k or self.top_k

        # 模式 1：使用 Qwen3-Reranker（推荐）
        if not self.use_llm_fallback:
            try:
                qwen3_client = self.qwen3_client
                if qwen3_client and qwen3_client is not False:
                    logger.info("使用 Qwen3-Reranker 进行重排序")
                    result = await qwen3_client.rerank(query, documents, top_k)
                    return result
                else:
                    logger.info("Qwen3-Reranker 不可用，降级到 LLM 模式")
            except Exception as e:
                logger.warning(f"Qwen3-Reranker 调用失败: {e}，降级到 LLM 模式")

        # 模式 2：使用 LLM（降级方案）
        return await self._rerank_with_llm(query, documents, top_k)

    async def _rerank_with_llm(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_k: int
    ) -> List[Dict[str, Any]]:
        """
        使用 LLM 进行重排序（降级方案）

        Args:
            query: 用户查询
            documents: 文档列表
            top_k: 返回前 K 个结果

        Returns:
            重排序后的文档列表
        """
        try:
            logger.info(f"使用 LLM 进行重排序，文档数: {len(documents)}, Top-K: {top_k}")

            # 构建 Prompt
            rerank_prompt = self._build_rerank_prompt(query, documents)

            # 调用 LLM
            messages = [{"role": "user", "content": rerank_prompt}]
            response = await self.vllm_client.generate(
                messages=messages,
                max_tokens=1024,
                temperature=0.1  # 低温度以获得稳定的排序
            )

            # 解析响应
            reranked_docs = self._parse_rerank_response(response, documents)

            # 返回 Top-K
            result = reranked_docs[:top_k]
            logger.info(f"LLM 重排序完成，返回 Top-{len(result)}")

            return result

        except Exception as e:
            logger.error(f"LLM 重排序失败: {e}")
            # 降级：返回原始顺序
            logger.warning("降级：返回原始检索结果")
            return documents[:top_k]

    def _build_rerank_prompt(
        self,
        query: str,
        documents: List[Dict[str, Any]]
    ) -> str:
        """
        构建重排序 Prompt

        Args:
            query: 用户查询
            documents: 文档列表

        Returns:
            Prompt 字符串
        """
        # 从 core/prompts 导入
        from core.prompts import RERANKER_PROMPT

        # 构建文档列表
        docs_text = ""
        for idx, doc in enumerate(documents, 1):
            content = doc.get("content_summary", doc.get("content", ""))
            metadata = doc.get("metadata", {})

            # 提取关键元数据
            camera_id = metadata.get("camera_id", "unknown")
            start_time = metadata.get("start_time_iso", metadata.get("absolute_start_time", ""))
            speaker = metadata.get("speaker", "unknown")

            docs_text += f"\n【文档 {idx}】\n"
            docs_text += f"内容: {content}\n"
            docs_text += f"来源: 摄像头 {camera_id}, 时间 {start_time}, 说话人 {speaker}\n"

        return RERANKER_PROMPT.format(
            query=query,
            documents=docs_text,
            num_docs=len(documents)
        )

    def _parse_rerank_response(
        self,
        response: str,
        original_docs: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        解析 LLM 的重排序响应

        Args:
            response: LLM 响应文本
            original_docs: 原始文档列表

        Returns:
            重排序后的文档列表
        """
        try:
            # 尝试解析 JSON 格式
            # 查找 JSON 数组
            start_idx = response.find("[")
            end_idx = response.rfind("]") + 1

            if start_idx != -1 and end_idx > start_idx:
                json_str = response[start_idx:end_idx]
                rankings = json.loads(json_str)

                # 验证格式
                if isinstance(rankings, list) and all(
                    isinstance(item, dict) and "index" in item
                    for item in rankings
                ):
                    # 重新排序
                    reranked = []
                    for item in rankings:
                        idx = item["index"] - 1  # LLM 返回的是 1-based
                        score = item.get("relevance_score", 0.0)

                        if 0 <= idx < len(original_docs):
                            doc = original_docs[idx].copy()
                            doc["rerank_score"] = score
                            reranked.append(doc)

                    # 添加未被排序的文档（末尾）
                    ranked_indices = {item["index"] - 1 for item in rankings}
                    for idx, doc in enumerate(original_docs):
                        if idx not in ranked_indices:
                            doc_copy = doc.copy()
                            doc_copy["rerank_score"] = 0.0
                            reranked.append(doc_copy)

                    return reranked

            # 解析失败，尝试简单排序
            logger.warning("无法解析标准格式，尝试简单排序")
            return self._simple_parse(response, original_docs)

        except json.JSONDecodeError as e:
            logger.warning(f"JSON 解析失败: {e}")
            return self._simple_parse(response, original_docs)

    def _simple_parse(
        self,
        response: str,
        original_docs: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        简单解析：从文本中提取序号

        Args:
            response: LLM 响应文本
            original_docs: 原始文档列表

        Returns:
            重排序后的文档列表
        """
        import re

        # 查找所有序号模式
        pattern = r'(\d+)[\.\)、]\s*'
        matches = re.findall(pattern, response)

        if matches:
            # 转换为整数
            indices = [int(m) - 1 for m in matches if 1 <= int(m) <= len(original_docs)]

            # 去重并保持顺序
            seen = set()
            unique_indices = [x for x in indices if not (x in seen or seen.add(x))]

            # 重新排序
            reranked = []
            for idx in unique_indices:
                doc = original_docs[idx].copy()
                doc["rerank_score"] = 1.0 - (len(reranked) * 0.1)  # 简单的递减分数
                reranked.append(doc)

            # 添加未排序的
            ranked_indices = set(unique_indices)
            for idx, doc in enumerate(original_docs):
                if idx not in ranked_indices:
                    doc_copy = doc.copy()
                    doc_copy["rerank_score"] = 0.0
                    reranked.append(doc_copy)

            return reranked

        # 完全解析失败，返回原始顺序
        logger.warning("简单解析失败，返回原始顺序")
        return [
            {**doc, "rerank_score": 1.0 - (idx * 0.05)}
            for idx, doc in enumerate(original_docs)
        ]

    async def rerank_with_scores(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        initial_scores: Optional[List[float]] = None
    ) -> List[Dict[str, Any]]:
        """
        带初始分数的重排序（融合检索分数和 Reranker 分数）

        Args:
            query: 用户查询
            documents: 文档列表
            initial_scores: 初始检索分数列表（如向量相似度）

        Returns:
            重排序后的文档列表
        """
        # 先进行重排序
        reranked = await self.rerank(query, documents)

        # 如果有初始分数，进行分数融合
        if initial_scores and len(initial_scores) == len(documents):
            # 创建原始分数映射
            score_map = {
                id(doc): initial_scores[idx]
                for idx, doc in enumerate(documents)
            }

            # 融合分数：加权平均
            alpha = 0.7  # Reranker 分数权重
            beta = 0.3   # 初始分数权重

            for doc in reranked:
                rerank_score = doc.get("rerank_score", 0.5)
                initial_score = score_map.get(id(doc), 0.5)

                # 归一化到 0-1
                normalized_initial = max(0.0, min(1.0, initial_score))

                # 融合
                doc["final_score"] = alpha * rerank_score + beta * normalized_initial

            # 按融合分数重新排序
            reranked.sort(key=lambda x: x.get("final_score", 0), reverse=True)

        return reranked


# 全局单例
_reranker_client: Optional[RerankerClient] = None


def get_reranker_client() -> RerankerClient:
    """获取 Reranker 客户端单例"""
    global _reranker_client
    if _reranker_client is None:
        _reranker_client = RerankerClient()
    return _reranker_client
