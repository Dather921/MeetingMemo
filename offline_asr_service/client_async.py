#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
离线 ASR 服务 - 异步客户端

支持异步任务提交和结果查询
"""
import requests
import time
from typing import List, Dict, Optional
from pathlib import Path


class OfflineASRAsyncClient:
    """离线 ASR 服务异步客户端"""

    def __init__(self, base_url: str = "http://localhost:8003"):
        """
        初始化客户端

        Args:
            base_url: 离线 ASR 服务的基础 URL
        """
        self.base_url = base_url.rstrip('/')
        self.timeout = 30  # API 请求超时（不会影响长时间处理）

    def health(self) -> bool:
        """健康检查"""
        try:
            response = requests.get(
                f"{self.base_url}/health",
                timeout=5
            )
            return response.status_code == 200
        except:
            return False

    def submit_task(
        self,
        audio_path: str,
        num_speakers: Optional[int] = None
    ) -> str:
        """
        提交异步转录任务

        Args:
            audio_path: 音频文件路径
            num_speakers: 说话人数量（可选）

        Returns:
            任务 ID

        Raises:
            Exception: 提交任务失败
        """
        if not Path(audio_path).exists():
            raise FileNotFoundError(f"音频文件不存在: {audio_path}")

        files = {"file": open(audio_path, "rb")}
        data = {}
        if num_speakers is not None:
            data["num_speakers"] = num_speakers

        try:
            response = requests.post(
                f"{self.base_url}/transcribe/async",
                files=files,
                data=data,
                timeout=self.timeout
            )

            if response.status_code != 200:
                raise Exception(f"提交任务失败: HTTP {response.status_code} - {response.text}")

            result = response.json()
            return result["task_id"]

        finally:
            files["file"].close()

    def get_task_status(self, task_id: str) -> Dict:
        """
        查询任务状态

        Args:
            task_id: 任务 ID

        Returns:
            任务状态信息：
            {
                "task_id": "...",
                "status": "queued|processing|completed|failed",
                "progress": "处理进度描述",
                "result": [...] (仅当 status=completed),
                "error": "..." (仅当 status=failed)
            }
        """
        response = requests.get(
            f"{self.base_url}/tasks/{task_id}",
            timeout=5
        )

        if response.status_code == 404:
            raise Exception(f"任务不存在: {task_id}")

        if response.status_code != 200:
            raise Exception(f"查询任务状态失败: HTTP {response.status_code}")

        return response.json()

    def wait_for_completion(
        self,
        task_id: str,
        check_interval: int = 5,
        timeout: int = 3600
    ) -> List[Dict]:
        """
        等待任务完成并返回结果

        Args:
            task_id: 任务 ID
            check_interval: 检查间隔（秒）
            timeout: 超时时间（秒）

        Returns:
            转录结果列表

        Raises:
            Exception: 任务失败或超时
        """
        start_time = time.time()

        while True:
            # 检查超时
            if time.time() - start_time > timeout:
                raise Exception(f"等待超时: {timeout}秒")

            # 查询任务状态
            status_info = self.get_task_status(task_id)
            status = status_info["status"]

            if status == "completed":
                # 任务完成，返回结果
                return status_info["result"]

            elif status == "failed":
                # 任务失败
                raise Exception(f"任务失败: {status_info.get('error', '未知错误')}")

            elif status in ["queued", "processing"]:
                # 任务进行中，打印进度并等待
                progress = status_info.get("progress", "")
                print(f"任务状态: {status}, {progress}")

                time.sleep(check_interval)

            else:
                raise Exception(f"未知任务状态: {status}")

    def transcribe(
        self,
        audio_path: str,
        num_speakers: Optional[int] = None,
        wait: bool = True
    ) -> List[Dict]:
        """
        转录音频文件（异步方式）

        Args:
            audio_path: 音频文件路径
            num_speakers: 说话人数量（可选）
            wait: 是否等待完成（True: 同步等待, False: 仅返回 task_id）

        Returns:
            如果 wait=True: 返回转录结果列表
            如果 wait=False: 返回任务 ID
        """
        # 提交任务
        task_id = self.submit_task(audio_path, num_speakers)
        print(f"✅ 任务已提交: {task_id}")

        if not wait:
            return task_id

        # 等待完成
        print(f"⏳ 正在处理音频...")
        results = self.wait_for_completion(task_id)

        print(f"✅ 转录完成！共 {len(results)} 个片段")

        return results

    def delete_task(self, task_id: str):
        """删除任务记录"""
        response = requests.delete(
            f"{self.base_url}/tasks/{task_id}",
            timeout=5
        )

        if response.status_code == 404:
            raise Exception(f"任务不存在: {task_id}")

        if response.status_code != 200:
            raise Exception(f"删除任务失败: HTTP {response.status_code}")

        return response.json()


# 使用示例
if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("用法: python client_async.py <audio_path> [num_speakers]")
        sys.exit(1)

    audio_path = sys.argv[1]
    num_speakers = int(sys.argv[2]) if len(sys.argv) > 2 else None

    # 创建客户端
    client = OfflineASRAsyncClient()

    # 健康检查
    print("正在检查服务状态...")
    if not client.health():
        print("❌ 服务未启动，请先启动服务：")
        print("  python -m offline_asr_service.api_async")
        sys.exit(1)

    print("✅ 服务运行正常")
    print("")

    # 提交任务并等待完成
    try:
        results = client.transcribe(audio_path, num_speakers, wait=True)

        # 打印结果
        print("")
        print("=" * 60)
        print("转录结果:")
        print("=" * 60)
        print("")

        for i, res in enumerate(results):
            print(f"{i + 1}. [{res['speaker']}] ({res['start']:.3f}s - {res['end']:.3f}s)")
            print(f"   {res['text']}")
            print("")

        print("=" * 60)
        print(f"✅ 完成！共 {len(results)} 个片段")
        print("=" * 60)

    except Exception as e:
        print(f"❌ 错误: {e}")
        sys.exit(1)
