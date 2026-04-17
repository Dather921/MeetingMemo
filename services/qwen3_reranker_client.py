# services/qwen3_reranker_client.py
"""
Qwen3-Reranker 客户端
使用专门的 Reranker 模型（Qwen3-Reranker-4B）通过 /v1/rerank 接口进行重排序
参考：doc/howtouserereank.md
"""
import aiohttp
import asyncio
from typing import List, Dict, Any, Optional
from common.logger import get_logger
from common.config import settings

logger = get_logger(__name__)


class Qwen3RerankerClient:
    """
    Qwen3-Reranker 客户端

    使用 vLLM 的 /v1/rerank 接口，这是专门为重排序设计的接口
    比使用通用 LLM + Prompt 工程更可靠、更快
    """

    def __init__(
        self,
        base_url: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None
    ):
        """
        初始化 Qwen3-Reranker 客户端

        Args:
            base_url: Reranker 服务地址，默认从配置读取
            model: Reranker 模型名称，默认从配置读取
            timeout: 超时时间（秒），默认从配置读取
        """
        self.base_url = (base_url or settings.RERANKER_API_URL).rstrip("/")
        self.model = model or settings.RERANKER_MODEL
        self.timeout = timeout or settings.RERANKER_TIMEOUT
        self._session: Optional[aiohttp.ClientSession] = None

        logger.info(f"Qwen3-Reranker 客户端初始化完成")
        logger.info(f"  服务地址: {self.base_url}")
        logger.info(f"  模型: {self.model}")
        logger.info(f"  超时: {self.timeout}s")

    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建 aiohttp session"""
        if self._session is None or self._session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            self._session = aiohttp.ClientSession(timeout=timeout)
        return self._session

    async def close(self):
        """关闭 session"""
        if self._session and not self._session.closed:
            await self._session.close()

    async def rerank(
        self,
        query: str,
        documents: List[Dict[str, Any]],
        top_n: Optional[int] = None
    ) -> List[Dict[str, Any]]:
        """
        对检索结果进行重排序（使用 /v1/rerank 接口）

        Args:
            query: 用户查询
            documents: 检索到的文档列表，每个文档包含 content 和 metadata
            top_n: 返回前 K 个结果，默认使用配置值

        Returns:
            重排序后的文档列表，添加 rerank_score 字段
        """
        if not documents:
            return []

        if len(documents) <= 1:
            # 只有一个结果，无需重排序
            return documents

        top_n = top_n or settings.RERANKER_TOP_K

        try:
            logger.info(f"开始重排序，文档数: {len(documents)}, Top-N: {top_n}")

            # 提取文档文本（提取 content_summary 或 content）
            doc_texts = []
            for doc in documents:
                content = doc.get("content_summary", doc.get("content", ""))
                doc_texts.append(content)

            # 构建 payload（参考文档中的格式）
            payload = {
                "model": self.model,
                "query": query,
                "documents": doc_texts,
                "top_n": top_n
            }

            # 调用 /v1/rerank 接口
            logger.info(f"发送 POST 请求到 {self.base_url}/v1/rerank")
            session = await self._get_session()
            async with session.post(
                f"{self.base_url}/v1/rerank",
                json=payload,
                headers={"Content-Type": "application/json"}
            ) as response:
                logger.info(f"收到响应，状态码: {response.status}")
                response.raise_for_status()
                logger.info("开始解析 JSON...")
                result = await response.json()
                logger.info(f"JSON 解析完成，结果键: {list(result.keys())}")

            # 解析响应
            logger.info("开始解析响应...")
            reranked_docs = self._parse_rerank_response(result, documents)
            logger.info(f"响应解析完成，文档数: {len(reranked_docs)}")

            logger.info(f"重排序完成，返回 Top-{len(reranked_docs)}")
            return reranked_docs

        except aiohttp.ClientError as e:
            logger.error(f"Reranker 请求失败: {e}")
            # 降级：返回原始顺序
            logger.warning("降级：返回原始检索结果")
            return documents[:top_n]
        except Exception as e:
            logger.error(f"重排序失败: {e}")
            # 降级：返回原始顺序
            logger.warning("降级：返回原始检索结果")
            return documents[:top_n]

    def _parse_rerank_response(
        self,
        response: Dict[str, Any],
        original_docs: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        解析 /v1/rerank 接口的响应

        Args:
            response: /v1/rerank 接口返回的 JSON
            original_docs: 原始文档列表

        Returns:
            重排序后的文档列表

        响应格式（参考文档）：
        {
            "id": "...",
            "model": settings.RERANKER_MODEL,
            "usage": {"total_tokens": 56},
            "results": [
                {
                    "index": 0,  # 原始文档下标
                    "document": {"text": "..."},
                    "relevance_score": 0.99
                }
            ]
        }
        """
        try:
            results = response.get("results", [])

            # 按照 results 重新排序
            reranked = []
            for item in results:
                idx = item["index"]  # 原始文档下标
                score = item.get("relevance_score", 0.0)

                if 0 <= idx < len(original_docs):
                    doc = original_docs[idx].copy()
                    doc["rerank_score"] = score
                    reranked.append(doc)

            # 添加未被排序的文档（如果有的话）
            ranked_indices = {item["index"] for item in results}
            for idx, doc in enumerate(original_docs):
                if idx not in ranked_indices:
                    doc_copy = doc.copy()
                    doc_copy["rerank_score"] = 0.0
                    reranked.append(doc_copy)

            return reranked

        except Exception as e:
            logger.error(f"解析 Reranker 响应失败: {e}")
            # 降级：返回原始顺序
            return [
                {**doc, "rerank_score": 1.0 - (idx * 0.05)}
                for idx, doc in enumerate(original_docs)
            ]

    async def score(
        self,
        query: str,
        documents: List[str]
    ) -> List[float]:
        """
        对文档进行打分（使用 /score 接口）

        Args:
            query: 用户查询
            documents: 文档文本列表

        Returns:
            相关性分数列表

        注意：这个接口更适合离线评测和打分，不适合重排序
        """
        try:
            payload = {
                "model": self.model,
                "queries": query,
                "documents": documents
            }

            session = await self._get_session()
            async with session.post(
                f"{self.base_url}/score",
                json=payload,
                headers={"Content-Type": "application/json"}
            ) as response:
                response.raise_for_status()
                result = await response.json()

            # 解析响应
            scores = [item["score"] for item in result.get("data", [])]
            return scores

        except Exception as e:
            logger.error(f"Score 请求失败: {e}")
            # 降级：返回默认分数
            return [0.5] * len(documents)


# 全局单例
_qwen3_reranker_client: Optional[Qwen3RerankerClient] = None


def get_qwen3_reranker_client() -> Qwen3RerankerClient:
    """获取 Qwen3-Reranker 客户端单例"""
    global _qwen3_reranker_client
    if _qwen3_reranker_client is None:
        _qwen3_reranker_client = Qwen3RerankerClient()
    return _qwen3_reranker_client
