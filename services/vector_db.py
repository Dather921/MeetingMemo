# services/vector_db.py
"""
ChromaDB 向量数据库封装
提供向量存储、检索、更新、删除等操作
"""
import chromadb
from chromadb.config import Settings
from typing import List, Dict, Any, Optional, Tuple
from common.config import settings
from common.logger import get_logger
from common.exceptions import VectorDBError

logger = get_logger(__name__)


class VectorDBService:
    """ChromaDB 服务"""

    # Collection 名称常量
    COLLECTION_TRANSCRIPTS = "transcripts"
    COLLECTION_SUMMARIES = "summaries"
    COLLECTION_VIDEO_SEGMENTS = "video_segments"

    def __init__(self, persist_directory: Optional[str] = None):
        """
        初始化 ChromaDB 客户端

        Args:
            persist_directory: 持久化目录，默认从配置读取
        """
        persist_directory = persist_directory or settings.CHROMA_DB_PATH

        self.client = chromadb.PersistentClient(
            path=persist_directory,
            settings=Settings(
                anonymized_telemetry=False,
                allow_reset=True
            )
        )

        # 缓存 Collection
        self._collections: Dict[str, Any] = {}

        logger.info(f"ChromaDB 初始化完成，持久化目录: {persist_directory}")

    def get_or_create_collection(self, name: str, metadata: Optional[Dict] = None) -> Any:
        """
        获取或创建 Collection

        Args:
            name: Collection 名称
            metadata: 元数据

        Returns:
            ChromaDB Collection 对象
        """
        if name in self._collections:
            return self._collections[name]

        try:
            collection = self.client.get_collection(name=name)
            logger.info(f"获取已存在的 Collection: {name}")
        except Exception:
            # 不存在则创建
            collection = self.client.create_collection(
                name=name,
                metadata=metadata or {}
            )
            logger.info(f"创建新 Collection: {name}")

        self._collections[name] = collection
        return collection

    async def add_documents(
        self,
        collection_name: str,
        documents: List[str],
        metadatas: List[Dict[str, Any]],
        ids: List[str],
        embeddings: Optional[List[List[float]]] = None
    ) -> None:
        """
        添加文档

        Args:
            collection_name: Collection 名称
            documents: 文本列表
            metadatas: 元数据列表
            ids: ID 列表
            embeddings: 向量列表（可选，不提供则自动生成）

        Raises:
            VectorDBError: 添加失败
        """
        try:
            # 验证 meeting_id 元数据（安全性检查）
            for idx, metadata in enumerate(metadatas):
                meeting_id = metadata.get("meeting_id")
                if not meeting_id or meeting_id == "unknown":
                    logger.warning(
                        f"文档 {ids[idx]} 缺少有效的 meeting_id "
                        f"(meeting_id={meeting_id})，可能导致跨会议检索风险"
                    )

            collection = self.get_or_create_collection(collection_name)

            collection.add(
                documents=documents,
                metadatas=metadatas,
                ids=ids,
                embeddings=embeddings
            )

            logger.info(f"添加 {len(ids)} 条文档到 {collection_name}")

        except Exception as e:
            logger.error(f"添加文档失败: {e}")
            raise VectorDBError(f"添加文档失败: {e}")

    async def query_documents(
        self,
        collection_name: str,
        query_texts: List[str],
        n_results: int = 10,
        where: Optional[Dict[str, Any]] = None,
        where_document: Optional[Dict[str, Any]] = None,
        embeddings: Optional[List[List[float]]] = None
    ) -> Dict[str, Any]:
        """
        查询文档

        Args:
            collection_name: Collection 名称
            query_texts: 查询文本列表
            n_results: 返回结果数量
            where: 元数据过滤条件
            where_document: 文档内容过滤条件
            embeddings: 查询向量（可选）

        Returns:
            查询结果，格式：
            {
                "ids": [[id1, id2, ...]],
                "documents": [[doc1, doc2, ...]],
                "metadatas": [[meta1, meta2, ...]],
                "distances": [[dist1, dist2, ...]]
            }
        """
        try:
            collection = self.get_or_create_collection(collection_name)

            results = collection.query(
                query_texts=query_texts,
                n_results=n_results,
                where=where,
                where_document=where_document,
                embeddings=embeddings
            )

            logger.info(f"从 {collection_name} 查询到 {len(results['ids'][0])} 条结果")
            return results

        except Exception as e:
            logger.error(f"查询文档失败: {e}")
            raise VectorDBError(f"查询文档失败: {e}")

    async def update_documents(
        self,
        collection_name: str,
        ids: List[str],
        documents: Optional[List[str]] = None,
        metadatas: Optional[List[Dict[str, Any]]] = None,
        embeddings: Optional[List[List[float]]] = None
    ) -> None:
        """
        更新文档

        Args:
            collection_name: Collection 名称
            ids: 要更新的文档 ID 列表
            documents: 新的文本（可选）
            metadatas: 新的元数据（可选）
            embeddings: 新的向量（可选）
        """
        try:
            collection = self.get_or_create_collection(collection_name)

            collection.update(
                ids=ids,
                documents=documents,
                metadatas=metadatas,
                embeddings=embeddings
            )

            logger.info(f"更新 {len(ids)} 条文档")

        except Exception as e:
            logger.error(f"更新文档失败: {e}")
            raise VectorDBError(f"更新文档失败: {e}")

    async def delete_documents(
        self,
        collection_name: str,
        ids: Optional[List[str]] = None,
        where: Optional[Dict[str, Any]] = None
    ) -> None:
        """
        删除文档

        Args:
            collection_name: Collection 名称
            ids: 要删除的文档 ID 列表
            where: 删除条件（与 ids 二选一）
        """
        try:
            collection = self.get_or_create_collection(collection_name)

            collection.delete(
                ids=ids,
                where=where
            )

            logger.info(f"从 {collection_name} 删除文档")

        except Exception as e:
            logger.error(f"删除文档失败: {e}")
            raise VectorDBError(f"删除文档失败: {e}")

    async def get_collection_stats(self, collection_name: str) -> Dict[str, int]:
        """
        获取 Collection 统计信息

        Args:
            collection_name: Collection 名称

        Returns:
            统计信息，包含 count 等
        """
        try:
            collection = self.get_or_create_collection(collection_name)
            count = collection.count()

            return {
                "name": collection_name,
                "count": count
            }

        except Exception as e:
            logger.error(f"获取统计信息失败: {e}")
            raise VectorDBError(f"获取统计信息失败: {e}")

    def list_collections(self) -> List[str]:
        """列出所有 Collection 名称"""
        return self.client.list_collections()


# 全局单例
_vector_db: Optional[VectorDBService] = None


def get_vector_db() -> VectorDBService:
    """获取 VectorDB 服务单例"""
    global _vector_db
    if _vector_db is None:
        _vector_db = VectorDBService()
    return _vector_db
