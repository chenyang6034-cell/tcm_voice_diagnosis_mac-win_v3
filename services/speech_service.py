"""
语音服务 - 处理ASR和TTS相关操作
"""
import os
import time
from pathlib import Path
from typing import Dict
import torch
import whisper
import pyttsx3

from utils.logger import setup_logger
from utils.audio_converter import AudioConverter

logger = setup_logger(__name__)


class SpeechService:
    """语音服务类"""

    def __init__(self, config: dict):
        """
        初始化语音服务

        Args:
            config: 语音配置字典
        """
        self.config = config
        self.asr_model = None
        self.audio_converter = AudioConverter()
        self.device = "cuda" if torch.cuda.is_available() else "cpu"

        self._initialize_asr()

    def _initialize_asr(self):
        """初始化ASR模型"""
        try:
            model_name = self.config["whisper_model"]
            logger.info(f"🧠 加载Whisper模型: {model_name}...")

            self.asr_model = whisper.load_model(model_name, device=self.device)

            logger.info(f"✅ ASR模型加载完成 (设备: {self.device})")

        except Exception as e:
            logger.error(f"❌ ASR模型加载失败: {e}")
            self.asr_model = None

    def transcribe(self, audio_path: str, language: str = "zh") -> Dict:
        """
        语音转文字

        Args:
            audio_path: 音频文件路径
            language: 语言代码

        Returns:
            识别结果字典
        """
        audio_path = str(Path(audio_path))  # 确保路径格式正确

        if not os.path.exists(audio_path):
            return {
                "success": False,
                "error": f"音频文件不存在: {audio_path}"
            }

        if not self.asr_model:
            return {
                "success": False,
                "error": "ASR模型未初始化"
            }

        try:
            logger.info(f"🔍 开始语音识别: {Path(audio_path).name}")

            result = self.asr_model.transcribe(
                audio_path,
                language=language,
                task="transcribe",
                initial_prompt="以下是普通话的句子。",
                verbose=False
            )

            text = result.get("text", "").strip()

            # 计算置信度
            segments = result.get("segments", [])
            confidence = 0.0
            if segments:
                total_logprob = sum(
                    seg.get("avg_logprob", -1.0) * len(seg.get("text", ""))
                    for seg in segments
                )
                total_length = sum(len(seg.get("text", "")) for seg in segments)
                if total_length > 0:
                    avg_logprob = total_logprob / total_length
                    confidence = max(0.0, min(1.0, avg_logprob + 1.0))

            logger.info(f"✅ 识别完成: {text[:50]}... (置信度: {confidence:.2f})")

            return {
                "success": True,
                "text": text,
                "confidence": confidence,
                "language": result.get("language", language)
            }

        except Exception as e:
            logger.error(f"❌ 语音识别失败: {e}")
            return {
                "success": False,
                "error": f"语音识别失败: {e}"
            }

    def synthesize(self, text: str, output_path: str = None) -> Dict:
        """
        文字转语音

        Args:
            text: 要合成的文本
            output_path: 输出路径(可选)

        Returns:
            合成结果字典
        """
        if not text or not text.strip():
            return {
                "success": False,
                "error": "文本为空"
            }

        # 生成临时文件路径（使用pathlib确保跨平台）
        temp_dir = Path(self.config["temp_dir"])
        temp_dir.mkdir(parents=True, exist_ok=True)

        timestamp = int(time.time() * 1000)
        pid = os.getpid()
        temp_path = str(temp_dir / f"tts_raw_{timestamp}_{pid}.wav")

        if output_path is None:
            output_path = str(temp_dir / f"tts_{timestamp}_{pid}.wav")
        else:
            output_path = str(Path(output_path))

        engine = None

        try:
            logger.info(f"🔊 开始TTS合成: {text[:50]}...")

            # 创建TTS引擎
            engine = pyttsx3.init()

            # 配置中文语音
            voices = engine.getProperty("voices")
            for voice in voices:
                voice_name = voice.name.lower()
                voice_id = voice.id.lower()
                if any(kw in voice_name or kw in voice_id for kw in
                       ["ting-ting", "huihui", "yaoyao", "chinese", "mandarin", "zh"]):
                    engine.setProperty("voice", voice.id)
                    break

            # 设置语速和音量
            engine.setProperty("rate", self.config["tts_rate"])
            engine.setProperty("volume", self.config["tts_volume"])

            # 合成到临时文件
            engine.save_to_file(text, temp_path)
            engine.runAndWait()

            # 等待文件写入完成
            self._wait_for_file(temp_path, max_wait=15)

            # 释放引擎
            engine.stop()
            del engine
            engine = None
            time.sleep(0.5)

            # 验证临时文件
            if not os.path.exists(temp_path):
                return {
                    "success": False,
                    "error": "TTS音频文件未生成"
                }

            file_size = os.path.getsize(temp_path)
            if file_size < 1024:
                return {
                    "success": False,
                    "error": f"TTS文件过小: {file_size} bytes"
                }

            # 转换为浏览器兼容格式
            convert_result = self.audio_converter.to_wav(temp_path, output_path)

            if not convert_result["success"]:
                logger.warning(f"格式转换失败,使用原始文件: {convert_result.get('error')}")
                final_path = temp_path
            else:
                final_path = convert_result["audio_path"]
                # 删除临时文件
                try:
                    if temp_path != final_path:
                        os.remove(temp_path)
                except:
                    pass

            # 获取音频信息
            duration = self._get_audio_duration(final_path)
            file_size = os.path.getsize(final_path)

            logger.info(f"✅ TTS合成完成 (时长: {duration:.1f}秒, 大小: {file_size / 1024:.2f}KB)")

            return {
                "success": True,
                "audio_path": final_path,
                "duration": duration,
                "file_size": file_size
            }

        except Exception as e:
            logger.error(f"❌ TTS合成失败: {e}")

            # 确保引擎被释放
            if engine:
                try:
                    engine.stop()
                    del engine
                except:
                    pass

            return {
                "success": False,
                "error": f"TTS合成失败: {e}"
            }

    def _wait_for_file(self, file_path: str, max_wait: int = 15):
        """等待文件写入完成"""
        wait_time = 0
        last_size = 0
        stable_count = 0

        while wait_time < max_wait:
            if os.path.exists(file_path):
                current_size = os.path.getsize(file_path)

                if current_size == last_size:
                    if current_size > 1024:
                        stable_count += 1
                        if stable_count >= 5:
                            logger.info(f"文件大小稳定: {current_size} bytes")
                            break
                else:
                    stable_count = 0
                    last_size = current_size

            time.sleep(0.2)
            wait_time += 0.2

    def _get_audio_duration(self, file_path: str) -> float:
        """获取音频时长"""
        try:
            import wave
            with wave.open(file_path, "rb") as wf:
                frames = wf.getnframes()
                rate = wf.getframerate()
                return frames / float(rate)
        except:
            return 0.0

    def cleanup_file(self, file_path: str):
        """清理临时文件"""
        try:
            file_path = str(Path(file_path))
            if os.path.exists(file_path):
                os.remove(file_path)
                logger.info(f"🗑️  清理临时文件: {Path(file_path).name}")
        except Exception as e:
            logger.warning(f"清理文件失败: {e}")