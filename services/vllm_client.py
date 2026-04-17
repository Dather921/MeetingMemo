# services/vllm_client.py
"""
VLLM API 客户端
封装 VLLM 推理服务的调用，包含重试、超时、并发控制
"""
import aiohttp
import asyncio
import logging
from typing import List, Dict, Any, Optional
from common.config import settings
from common.logger import get_logger
from common.exceptions import VLLMError

logger = get_logger(__name__)


class VLLMClient:
    """VLLM API 客户端"""

    def __init__(
        self,
        base_url: Optional[str] = None,
        timeout: Optional[int] = None,
        max_retries: Optional[int] = None
    ):
        """
        初始化 VLLM 客户端

        Args:
            base_url: VLLM API 地址，默认从配置读取
            timeout: 超时时间（秒），默认从配置读取
            max_retries: 最大重试次数，默认从配置读取
        """
        self.base_url = base_url or settings.VLM_API_BASE
        self.timeout = timeout or settings.VLM_TIMEOUT
        self.max_retries = max_retries or settings.VLM_MAX_RETRIES
        self._session: Optional[aiohttp.ClientSession] = None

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

    async def generate(
        self,
        messages: List[Dict[str, Any]],
        max_tokens: int = 512,
        temperature: float = 0.7,
        top_p: float = 0.9,
        stop: Optional[List[str]] = None,
        stream: bool = False
    ) -> str:
        """
        生成文本

        Args:
            messages: 消息列表，格式 [{"role": "user", "content": "..."}]
            max_tokens: 最大生成 token 数
            temperature: 温度参数
            top_p: top_p 采样
            stop: 停止词列表
            stream: 是否流式输出

        Returns:
            生成的文本

        Raises:
            VLLMError: 调用失败
        """
        payload = {
            "messages": messages,
            "max_tokens": max_tokens,
            "temperature": temperature,
            "top_p": top_p
        }

        if stop:
            payload["stop"] = stop

        if stream:
            payload["stream"] = True

        for attempt in range(self.max_retries):
            try:
                session = await self._get_session()
                async with session.post(self.base_url, json=payload) as response:
                    response.raise_for_status()
                    result = await response.json()

                    if stream:
                        # 流式返回需要特殊处理
                        return self._handle_stream_response(result)
                    else:
                        return result["choices"][0]["message"]["content"]

            except asyncio.TimeoutError:
                logger.warning(f"VLLM 超时，重试 {attempt + 1}/{self.max_retries}")
                if attempt == self.max_retries - 1:
                    raise VLLMError(f"VLLM 超时：已重试 {self.max_retries} 次")
                await asyncio.sleep(1 * (attempt + 1))  # 指数退避

            except aiohttp.ClientResponseError as e:
                logger.error(f"VLLM HTTP 错误: {e}")
                raise VLLMError(f"VLLM 调用失败: {e}")

            except Exception as e:
                logger.error(f"VLLM 调用异常: {e}")
                if attempt == self.max_retries - 1:
                    raise VLLMError(f"VLLM 调用失败: {e}")
                await asyncio.sleep(1 * (attempt + 1))

    async def generate_with_images(
        self,
        messages: List[Dict[str, Any]],
        max_tokens: int = 512,
        temperature: float = 0.7
    ) -> str:
        """
        生成文本（支持多模态）

        Args:
            messages: 消息列表，支持 image_url
            max_tokens: 最大生成 token 数
            temperature: 温度参数

        Returns:
            生成的文本
        """
        # VLLM 的多模态调用格式和标准 API 一致
        # messages 中的 content 可以包含 image_url
        return await self.generate(messages, max_tokens, temperature)

    async def batch_generate(
        self,
        prompt_list: List[str],
        max_tokens: int = 512,
        temperature: float = 0.7
    ) -> List[str]:
        """
        批量生成（并发）

        Args:
            prompt_list: 提示词列表
            max_tokens: 最大生成 token 数
            temperature: 温度参数

        Returns:
            生成结果列表
        """
        messages_list = [
            [{"role": "user", "content": prompt}]
            for prompt in prompt_list
        ]

        tasks = [
            self.generate(messages, max_tokens, temperature)
            for messages in messages_list
        ]

        return await asyncio.gather(*tasks)

    def _handle_stream_response(self, result: Dict) -> str:
        """处理流式响应"""
        # 简化版本，直接拼接
        if "choices" in result and len(result["choices"]) > 0:
            return result["choices"][0]["message"]["content"]
        return ""


# 全局单例
_vllm_client: Optional[VLLMClient] = None


def get_vllm_client() -> VLLMClient:
    """获取 VLLM 客户端单例"""
    global _vllm_client
    if _vllm_client is None:
        _vllm_client = VLLMClient()
    return _vllm_client
