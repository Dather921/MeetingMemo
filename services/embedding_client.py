# services/embedding_client.py
"""
Embedding 客户端
封装 Qwen3-Embedding 或其他 Embedding 模型的调用
"""
import aiohttp
import asyncio
import logging
from typing import List, Optional
from common.config import settings
from common.logger import get_logger
from common.exceptions import EmbeddingError

logger = get_logger(__name__)


class LangChainEmbeddingAdapter:
    """
    LangChain ChromaDB 兼容的 Embedding 适配器

    将 EmbeddingClient 适配为 LangChain 需要的接口：
    - embed_documents(texts: List[str]) -> List[List[float]]
    - embed_query(text: str) -> List[float]
    """

    def __init__(self, client: 'EmbeddingClient'):
        """
        初始化适配器

        Args:
            client: EmbeddingClient 实例
        """
        self.client = client

    def embed_documents(self, texts: List[str]) -> List[List[float]]:
        """
        嵌入文档列表（同步版本）

        Args:
            texts: 文本列表

        Returns:
            向量列表
        """
        import threading

        try:
            # 检查是否已经在事件循环中运行
            asyncio.get_running_loop()
            # 如果在事件循环中，在新线程中运行
            result = [None]
            exception = [None]

            def run_in_new_loop():
                try:
                    new_loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(new_loop)
                    result[0] = new_loop.run_until_complete(self.client.embed(texts))
                except Exception as e:
                    exception[0] = e
                finally:
                    new_loop.close()

            thread = threading.Thread(target=run_in_new_loop)
            thread.start()
            thread.join()

            if exception[0]:
                raise exception[0]

            return result[0]

        except RuntimeError:
            # 没有运行的事件循环，创建新的
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                embeddings = loop.run_until_complete(self.client.embed(texts))
                return embeddings
            finally:
                loop.close()

    def embed_query(self, text: str) -> List[float]:
        """
        嵌入查询文本（同步版本）

        Args:
            text: 查询文本

        Returns:
            向量
        """
        import threading

        try:
            # 检查是否已经在事件循环中运行
            asyncio.get_running_loop()
            # 在新线程中运行
            result = [None]
            exception = [None]

            def run_in_new_loop():
                try:
                    new_loop = asyncio.new_event_loop()
                    asyncio.set_event_loop(new_loop)
                    result[0] = new_loop.run_until_complete(self.client.embed_single(text))
                except Exception as e:
                    exception[0] = e
                finally:
                    new_loop.close()

            thread = threading.Thread(target=run_in_new_loop)
            thread.start()
            thread.join()

            if exception[0]:
                raise exception[0]

            return result[0]

        except RuntimeError:
            # 没有运行的事件循环，创建新的
            loop = asyncio.new_event_loop()
            asyncio.set_event_loop(loop)
            try:
                embedding = loop.run_until_complete(self.client.embed_single(text))
                return embedding
            finally:
                loop.close()


class EmbeddingClient:
    """Embedding 客户端"""

    def __init__(
        self,
        api_base: Optional[str] = None,
        model: Optional[str] = None,
        timeout: Optional[int] = None,
        max_retries: int = 3
    ):
        """
        初始化 Embedding 客户端

        Args:
            api_base: API 地址，默认从配置读取
            model: 模型名称，默认从配置读取
            timeout: 超时时间（秒），默认从配置读取
            max_retries: 最大重试次数
        """
        self.api_base = api_base or settings.EMBEDDING_API_BASE
        self.model = model or settings.EMBEDDING_MODEL
        self.timeout = timeout or settings.EMBEDDING_TIMEOUT
        self.max_retries = max_retries
        self._session: Optional[aiohttp.ClientSession] = None

    async def _get_session(self) -> aiohttp.ClientSession:
        """获取或创建 aiohttp session（每个 event loop 独立）"""
        # 使用 thread local 存储，确保每个线程使用自己的 session
        if not hasattr(self, '_thread_local'):
            import threading
            self._thread_local = threading.local()

        # 获取当前线程的 session
        session = getattr(self._thread_local, 'session', None)
        if session is None or session.closed:
            timeout = aiohttp.ClientTimeout(total=self.timeout)
            session = aiohttp.ClientSession(timeout=timeout)
            self._thread_local.session = session

        return session

    async def close(self):
        """关闭 session"""
        if self._session and not self._session.closed:
            await self._session.close()

    async def embed(self, texts: List[str]) -> List[List[float]]:
        """
        生成向量

        Args:
            texts: 文本列表

        Returns:
            向量列表，每个向量是 List[float]

        Raises:
            EmbeddingError: 调用失败
        """
        payload = {
            "model": self.model,
            "input": texts
        }

        for attempt in range(self.max_retries):
            try:
                session = await self._get_session()
                async with session.post(self.api_base, json=payload) as response:
                    response.raise_for_status()
                    result = await response.json()

                    # 标准格式: {"data": [{"embedding": [...]}]}
                    if "data" not in result:
                        raise EmbeddingError(f"响应格式错误: {result}")

                    embeddings = [item["embedding"] for item in result["data"]]
                    return embeddings

            except asyncio.TimeoutError:
                logger.warning(f"Embedding 超时，重试 {attempt + 1}/{self.max_retries}")
                if attempt == self.max_retries - 1:
                    raise EmbeddingError(f"Embedding 超时：已重试 {self.max_retries} 次")
                await asyncio.sleep(0.5 * (attempt + 1))

            except aiohttp.ClientResponseError as e:
                logger.error(f"Embedding HTTP 错误: {e}")
                raise EmbeddingError(f"Embedding 调用失败: {e}")

            except Exception as e:
                logger.error(f"Embedding 调用异常: {e}")
                if attempt == self.max_retries - 1:
                    raise EmbeddingError(f"Embedding 调用失败: {e}")
                await asyncio.sleep(0.5 * (attempt + 1))

    async def embed_single(self, text: str) -> List[float]:
        """
        生成单个文本的向量

        Args:
            text: 文本

        Returns:
            向量
        """
        embeddings = await self.embed([text])
        return embeddings[0]

    async def batch_embed(
        self,
        texts: List[str],
        batch_size: int = 32
    ) -> List[List[float]]:
        """
        批量生成向量（自动分批）

        Args:
            texts: 文本列表
            batch_size: 每批数量

        Returns:
            向量列表
        """
        all_embeddings = []

        for i in range(0, len(texts), batch_size):
            batch = texts[i:i + batch_size]
            embeddings = await self.embed(batch)
            all_embeddings.extend(embeddings)

            # 避免请求过快
            if i + batch_size < len(texts):
                await asyncio.sleep(0.1)

        return all_embeddings


# 全局单例
_embedding_client: Optional[EmbeddingClient] = None
_embedding_model: Optional[LangChainEmbeddingAdapter] = None


def get_embedding_client() -> EmbeddingClient:
    """获取 Embedding 客户端单例"""
    global _embedding_client
    if _embedding_client is None:
        _embedding_client = EmbeddingClient()
    return _embedding_client


def get_embedding_model() -> LangChainEmbeddingAdapter:
    """
    获取 LangChain 兼容的 Embedding 模型

    用于 ChromaDB 向量数据库

    Returns:
        LangChainEmbeddingAdapter 实例
    """
    global _embedding_model
    if _embedding_model is None:
        client = get_embedding_client()
        _embedding_model = LangChainEmbeddingAdapter(client)
    return _embedding_model
