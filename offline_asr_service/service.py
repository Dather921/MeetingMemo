#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
离线 ASR 服务（说话人分离 + 语音识别）

这是一个独立的 HTTP 服务，用于离线音频转录。
使用 Cam++ 进行说话人分离，FunASR-Nano + vLLM 进行语音识别。

启动方式：
    CUDA_VISIBLE_DEVICES=1 python -m offline_asr_service.service

或使用启动脚本：
    bash scripts/startOfflineASR.sh
"""
import os
import sys
import time
import threading
import tempfile
import subprocess
from typing import List, Dict, Optional
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

# 添加项目路径
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from common.logger import get_logger

logger = get_logger(__name__)


class OfflineASRService:
    """离线 ASR 服务（说话人分离 + 语音识别 + vLLM 加速）"""

    def __init__(
        self,
        max_workers: int = 2,
        device: str = "cuda:0",
        batch_size: int = 8,
        use_vllm: bool = True,
        vllm_model_dir: Optional[str] = None
    ):
        """
        初始化离线 ASR 服务

        Args:
            max_workers: 最大并发数（推荐 1-2）
            device: 使用的设备（cuda:0 表示逻辑 GPU 0）
            batch_size: ASR 批量推理大小（推荐 4-16，根据显存调整）
            use_vllm: 是否使用 vLLM 加速（推荐 True）
            vllm_model_dir: vLLM 模型路径（默认使用缓存路径）
        """
        self.max_workers = max_workers
        self.device = device
        self.batch_size = batch_size
        self.use_vllm = use_vllm
        # 默认 vLLM 模型路径（使用 HuggingFace cache 中的转换后模型）
        default_vllm_path = Path.home() / ".cache/huggingface/hub/models--yuekai--Fun-ASR-Nano-2512-vllm/snapshots/9fd1001855b85c360916d74fa1e115028150e160"
        self.vllm_model_dir = vllm_model_dir or str(default_vllm_path)

        self.diarization_pipeline = None
        self.asr_model = None
        self.asr_kwargs = None  # 保存 ASR 模型的 kwargs
        self.vllm = None  # vLLM 引擎
        self.vllm_sampling_params = None  # vLLM 采样参数

        self.lock = threading.Lock()  # 并发保护
        self.executor = ThreadPoolExecutor(max_workers=max_workers)
        self._initialized = False

    def initialize(self):
        """延迟加载模型"""
        if self._initialized:
            return

        logger.info("正在初始化离线 ASR 服务...")
        logger.info("")

        # 导入依赖
        from modelscope.pipelines import pipeline
        from modelscope.utils.constant import Tasks

        # ========================================
        # 加载说话人分离模型
        # ========================================
        logger.info("正在加载说话人分离模型...")
        logger.info("模型: iic/speech_campplus_speaker-diarization_common")
        logger.info("")

        start_time = time.time()

        self.diarization_pipeline = pipeline(
            task=Tasks.speaker_diarization,
            model='iic/speech_campplus_speaker-diarization_common',
            device='cuda:0'  # 修复：使用逻辑设备 cuda:0
        )

        sd_load_time = time.time() - start_time
        logger.info(f"✅ 说话人分离模型加载成功 (耗时: {sd_load_time:.2f}s)")
        logger.info("")

        # ========================================
        # 加载 ASR 模型（FunASR-Nano）
        # ========================================
        logger.info("正在加载 ASR 模型...")
        logger.info("模型: FunAudioLLM/Fun-ASR-Nano-2512")
        logger.info("")

        start_time = time.time()

        # 添加 Fun-ASR-vllm 路径
        vllm_path = Path(__file__).parent / "Fun-ASR-vllm"
        sys.path.insert(0, str(vllm_path))

        # 使用 FunASRNano.from_pretrained() 加载模型
        from model import FunASRNano

        self.asr_model, self.asr_kwargs = FunASRNano.from_pretrained(
            model="FunAudioLLM/Fun-ASR-Nano-2512",
            device=self.device
        )
        self.asr_model.eval()

        # 保存 tokenizer 和 frontend 用于推理
        self.tokenizer = self.asr_kwargs.get("tokenizer")
        self.frontend = self.asr_kwargs.get("frontend")

        asr_load_time = time.time() - start_time
        logger.info(f"✅ ASR 模型加载成功 (耗时: {asr_load_time:.2f}s)")
        logger.info("")

        # ========================================
        # 初始化 vLLM 引擎（可选）
        # ========================================
        if self.use_vllm:
            logger.info("正在初始化 vLLM 加速引擎...")
            logger.info(f"模型路径: {self.vllm_model_dir}")
            logger.info("")

            start_time = time.time()

            from vllm import LLM, SamplingParams

            self.vllm = LLM(
                model=self.vllm_model_dir,
                enable_prompt_embeds=True,
                gpu_memory_utilization=0.3,  # GPU 显存利用率
                dtype="bfloat16",             # 数据类型
            )

            self.vllm_sampling_params = SamplingParams(
                top_p=0.001,      # 采样参数
                max_tokens=500,   # 最大 token 数
            )

            # 将 vLLM 引擎附加到 ASR 模型
            self.asr_model.vllm = self.vllm
            self.asr_model.vllm_sampling_params = self.vllm_sampling_params

            vllm_load_time = time.time() - start_time
            logger.info(f"✅ vLLM 引擎初始化成功 (耗时: {vllm_load_time:.2f}s)")
            logger.info("")
        else:
            logger.info("⚠️  未启用 vLLM 加速（使用标准推理模式）")
            logger.info("")

        # ========================================
        # 初始化完成
        # ========================================
        logger.info("=" * 60)
        logger.info(f"✅ 离线 ASR 服务初始化完成！")
        logger.info(f"总加载时间: {sd_load_time + asr_load_time:.2f}s")
        logger.info(f"最大并发数: {self.max_workers}")
        logger.info(f"ASR Batch Size: {self.batch_size}")
        logger.info(f"vLLM 加速: {'✅ 启用' if self.use_vllm else '❌ 未启用'}")
        logger.info("=" * 60)
        logger.info("")

        self._initialized = True

    def _speaker_diarization(
        self,
        audio_path: str,
        num_speakers: Optional[int] = None
    ) -> List[Dict]:
        """
        执行说话人分离

        Args:
            audio_path: 音频文件路径
            num_speakers: 说话人数量（可选）

        Returns:
            片段列表：[{"speaker": "SPEAKER_00", "start": 0.0, "end": 3.5}, ...]
        """
        logger.info(f"正在执行说话人分离: {audio_path}")

        start_time = time.time()

        # 调用说话人分离模型
        if num_speakers:
            result = self.diarization_pipeline(audio_path, oracle_num=num_speakers)
        else:
            result = self.diarization_pipeline(audio_path)

        inference_time = time.time() - start_time
        logger.info(f"✅ 说话人分离完成 (耗时: {inference_time:.2f}s)")

        # 解析结果：[[start, end, speaker_id], ...]
        if not isinstance(result, dict) or 'text' not in result:
            raise ValueError(f"说话人分离结果格式错误: {result}")

        text_data = result['text']
        if not isinstance(text_data, list):
            raise ValueError(f"说话人分离结果格式错误，text 字段应该是列表: {text_data}")

        segments = [
            {
                'speaker': f"SPEAKER_{seg[2]:02d}",
                'start': seg[0],
                'end': seg[1]
            }
            for seg in text_data
        ]

        logger.info(f"识别到 {len(segments)} 个说话人片段")
        logger.info("")

        return segments

    def _transcribe_segment(self, audio_path: str) -> str:
        """
        转录单个音频片段

        Args:
            audio_path: 音频文件路径

        Returns:
            转录文本
        """
        if self.use_vllm:
            # 使用 vLLM 加速推理
            # inference 返回 (results, meta_data)
            # results 是列表，results[0] 是字典，包含 "text" 字段
            # 注意：tokenizer 和 frontend 已在 asr_kwargs 中
            result, _ = self.asr_model.inference(data_in=[audio_path], **self.asr_kwargs)
            text = result[0]["text"]
        else:
            # 使用标准推理
            result = self.asr_model.generate(input=audio_path)
            # 解析结果
            text = ""
            if isinstance(result, list) and len(result) > 0:
                if isinstance(result[0], dict):
                    text = result[0].get('text', '')
                else:
                    text = str(result[0])
            elif isinstance(result, dict):
                text = result.get('text', '')
            else:
                text = str(result)

        return text

    def _transcribe_batch(self, audio_paths: List[str]) -> List[str]:
        """
        批量转录音频片段

        Args:
            audio_paths: 音频文件路径列表

        Returns:
            转录文本列表
        """
        all_texts = []

        if self.use_vllm:
            # vLLM 模式：逐个处理（因为 batch 需要手动构建 embedding）
            for i, audio_path in enumerate(audio_paths):
                logger.debug(f"ASR: 处理片段 {i+1}/{len(audio_paths)}")
                text = self._transcribe_segment(audio_path)
                all_texts.append(text)
        else:
            # 标准模式：使用 FunASR 的 batch 推理
            for i in range(0, len(audio_paths), self.batch_size):
                batch = audio_paths[i:i + self.batch_size]
                logger.debug(f"批量 ASR: 处理 {len(batch)} 个片段 (批次 {i // self.batch_size + 1})")

                # 批量推理
                results = self.asr_model.generate(
                    input=batch,
                    batch_size=len(batch)
                )

                # 解析结果
                for res in results:
                    text = ""
                    if isinstance(res, list) and len(res) > 0:
                        if isinstance(res[0], dict):
                            text = res[0].get('text', '')
                        else:
                            text = str(res[0])
                    elif isinstance(res, dict):
                        text = res.get('text', '')
                    else:
                        text = str(res)
                    all_texts.append(text)

        return all_texts

    def transcribe_with_speakers(
        self,
        audio_path: str,
        num_speakers: Optional[int] = None
    ) -> List[Dict]:
        """
        转录音频并识别说话人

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
        """
        with self.lock:  # 并发保护
            # ========================================
            # 步骤 1: 说话人分离
            # ========================================
            segments = self._speaker_diarization(audio_path, num_speakers)

            # ========================================
            # 步骤 2: 对每个 segment 做 ASR（批量推理）
            # ========================================
            logger.info(f"正在对 {len(segments)} 个片段执行 ASR...")
            logger.info(f"vLLM 加速: {'✅' if self.use_vllm else '❌'}")
            if not self.use_vllm:
                logger.info(f"使用批量推理，batch_size={self.batch_size}")
            logger.info("")

            # 第一步：使用 ffmpeg 切分所有片段，保存路径
            logger.info("步骤 1: 切分音频片段...")
            segment_paths = []
            for i, seg in enumerate(segments):
                start_time = seg['start']
                end_time = seg['end']
                duration = end_time - start_time

                # 使用 ffmpeg 切分音频片段
                with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp_file:
                    tmp_path = tmp_file.name

                # ffmpeg 命令：从 start_time 开始，提取 duration 秒
                cmd = [
                    'ffmpeg', '-y', '-ss', str(start_time),
                    '-i', audio_path,
                    '-t', str(duration),
                    '-vn', '-acodec', 'pcm_s16le',
                    '-ar', '16000', '-ac', '1',
                    tmp_path
                ]

                # 运行 ffmpeg（静默模式）
                subprocess.run(cmd, capture_output=True, check=True)

                segment_paths.append((tmp_path, seg))

            logger.info(f"✅ 已切分 {len(segment_paths)} 个音频片段")
            logger.info("")

            # 第二步：批量 ASR 推理
            logger.info("步骤 2: 批量 ASR 推理...")
            batch_paths = [p[0] for p in segment_paths]

            start_asr_total = time.time()
            batch_texts = self._transcribe_batch(batch_paths)
            total_asr_time = time.time() - start_asr_total

            logger.info(f"✅ 批量 ASR 完成 (总耗时: {total_asr_time:.2f}s)")
            logger.info("")

            # 第三步：组装结果
            logger.info("步骤 3: 组装结果...")
            results = []
            for j, (tmp_path, seg) in enumerate(segment_paths):
                results.append({
                    "speaker": seg['speaker'],
                    "start": seg['start'],
                    "end": seg['end'],
                    "text": batch_texts[j]
                })

                # 清理临时文件
                try:
                    os.remove(tmp_path)
                except:
                    pass

            logger.info("=" * 60)
            logger.info(f"✅ 转录完成！")
            logger.info(f"总 ASR 耗时: {total_asr_time:.2f}s")
            logger.info(f"处理片段数: {len(results)}")
            logger.info("=" * 60)
            logger.info("")

            return results


# 全局单例
_service_instance: Optional[OfflineASRService] = None
_instance_lock = threading.Lock()


def get_offline_asr_service() -> OfflineASRService:
    """获取离线 ASR 服务单例"""
    global _service_instance

    if _service_instance is None:
        with _instance_lock:
            if _service_instance is None:
                _service_instance = OfflineASRService()
                _service_instance.initialize()

    return _service_instance


if __name__ == "__main__":
    # 测试代码
    import sys

    if len(sys.argv) < 2:
        print("用法: python service.py <audio_path> [num_speakers]")
        sys.exit(1)

    audio_path = sys.argv[1]
    num_speakers = int(sys.argv[2]) if len(sys.argv) > 2 else None

    # 设置 GPU
    os.environ["CUDA_VISIBLE_DEVICES"] = "1"

    # 创建服务
    service = OfflineASRService()
    service.initialize()

    # 执行转录
    results = service.transcribe_with_speakers(audio_path, num_speakers)

    # 打印结果
    print("\n" + "=" * 60)
    print("最终结果:")
    print("=" * 60)
    print()

    for i, res in enumerate(results):
        print(f"{i + 1}. [{res['speaker']}] ({res['start']:.3f}s - {res['end']:.3f}s)")
        print(f"   {res['text']}")
        print()
