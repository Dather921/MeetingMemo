#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
离线 ASR 服务 - HTTP 客户端

用于从其他服务调用离线 ASR 服务
"""
import requests
from typing import List, Dict, Optional
from pathlib import Path


class OfflineASRClient:
    """离线 ASR 服务 HTTP 客户端"""

    def __init__(self, base_url: str = "http://localhost:8003"):
        """
        初始化客户端

        Args:
            base_url: 离线 ASR 服务的基础 URL
        """
        self.base_url = base_url.rstrip('/')
        self.timeout = 600  # 10 分钟超时

    def health(self) -> bool:
        """
        健康检查

        Returns:
            服务是否健康
        """
        try:
            response = requests.get(
                f"{self.base_url}/health",
                timeout=5
            )
            return response.status_code == 200
        except:
            return False

    def transcribe(
        self,
        audio_path: str,
        num_speakers: Optional[int] = None
    ) -> List[Dict]:
        """
        转录音频文件

        Args:
            audio_path: 音频文件路径
            num_speakers: 说话人数量（可选）

        Returns:
            转录结果列表：
            [
                {
                    "speaker": "SPEAKER_00",
                    "start": 0.0,
                    "end": 3.5,
                    "text": "这是第一句话"
                },
                ...
            ]

        Raises:
            Exception: 转录失败
        """
        # 检查文件存在
        if not Path(audio_path).exists():
            raise FileNotFoundError(f"音频文件不存在: {audio_path}")

        # 准备请求
        files = {"file": open(audio_path, "rb")}
        data = {}
        if num_speakers is not None:
            data["num_speakers"] = num_speakers

        try:
            # 发送请求
            response = requests.post(
                f"{self.base_url}/transcribe",
                files=files,
                data=data,
                timeout=self.timeout
            )

            # 检查响应
            if response.status_code != 200:
                raise Exception(f"转录失败: HTTP {response.status_code} - {response.text}")

            result = response.json()

            if result.get("status") != "success":
                raise Exception(f"转录失败: {result}")

            return result.get("data", [])

        except requests.exceptions.Timeout:
            raise Exception("请求超时，请检查服务是否正常运行")
        except requests.exceptions.ConnectionError:
            raise Exception("无法连接到离线 ASR 服务，请确认服务已启动")
        finally:
            files["file"].close()


# 使用示例
if __name__ == "__main__":
    import sys

    if len(sys.argv) < 2:
        print("用法: python client.py <audio_path> [num_speakers]")
        sys.exit(1)

    audio_path = sys.argv[1]
    num_speakers = int(sys.argv[2]) if len(sys.argv) > 2 else None

    # 创建客户端
    client = OfflineASRClient()

    # 健康检查
    print("正在检查服务状态...")
    if not client.health():
        print("❌ 服务未启动，请先启动服务：")
        print("  请先启动离线 ASR 服务")
        sys.exit(1)

    print("✅ 服务运行正常")
    print("")

    # 执行转录
    print(f"正在转录: {audio_path}")
    print("")

    try:
        results = client.transcribe(audio_path, num_speakers)

        # 打印结果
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
