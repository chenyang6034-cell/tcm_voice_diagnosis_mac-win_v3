"""
音频转换工具 - 处理音频格式转换
"""
import os
import time
from pathlib import Path
from typing import Dict

try:
    from pydub import AudioSegment
    PYDUB_AVAILABLE = True
except ImportError:
    PYDUB_AVAILABLE = False

from utils.logger import setup_logger

logger = setup_logger(__name__)


class AudioConverter:
    """音频转换器"""

    def __init__(self):
        if not PYDUB_AVAILABLE:
            logger.warning("⚠️  pydub未安装，音频转换功能不可用")

    def detect_format(self, file_path: str) -> str:
        """
        检测音频文件格式

        Args:
            file_path: 文件路径

        Returns:
            格式名称: 'wav', 'aiff', 'mp3', 'unknown'
        """
        try:
            file_path = Path(file_path)

            with open(str(file_path), "rb") as f:
                header = f.read(12)

            # WAV: RIFF....WAVE
            if header[:4] == b"RIFF" and header[8:12] == b"WAVE":
                return "wav"

            # AIFF: FORM....AIFF or AIFC
            if header[:4] == b"FORM" and (header[8:12] == b"AIFF" or header[8:12] == b"AIFC"):
                return "aiff"

            # MP3: ID3 or 0xFF 0xFB
            if header[:3] == b"ID3" or (header[0] == 0xFF and (header[1] & 0xE0) == 0xE0):
                return "mp3"

            return "unknown"
        except:
            return "unknown"

    def to_wav(self, input_path: str, output_path: str = None) -> Dict:
        """
        转换为浏览器兼容的WAV格式

        Args:
            input_path: 输入文件路径
            output_path: 输出文件路径(可选)

        Returns:
            转换结果字典
        """
        if not PYDUB_AVAILABLE:
            return {
                "success": False,
                "error": "pydub未安装"
            }

        # 使用pathlib处理路径
        input_path = Path(input_path)

        # 检测输入格式
        input_format = self.detect_format(str(input_path))

        logger.info(f"🔍 检测到音频格式: {input_format}")

        # 如果已经是标准WAV，检查是否需要转换
        if input_format == "wav":
            try:
                import wave
                with wave.open(str(input_path), "rb") as wf:
                    if wf.getcomptype() == "NONE":  # PCM格式
                        logger.info("✅ 已经是标准WAV格式，无需转换")
                        return {
                            "success": True,
                            "audio_path": str(input_path),
                            "converted": False
                        }
            except:
                pass

        # 生成输出路径
        if output_path is None:
            timestamp = int(time.time() * 1000)
            pid = os.getpid()
            output_path = input_path.parent / f"converted_{timestamp}_{pid}.wav"
        else:
            output_path = Path(output_path)

        try:
            logger.info(f"🔄 开始转换: {input_format} -> WAV(PCM)")

            # 读取音频
            if input_format == "aiff":
                audio = AudioSegment.from_file(str(input_path), format="aiff")
            elif input_format == "mp3":
                audio = AudioSegment.from_file(str(input_path), format="mp3")
            else:
                audio = AudioSegment.from_file(str(input_path))

            # 转换为标准格式: 44100Hz, 单声道, 16-bit
            audio = audio.set_frame_rate(44100)
            audio = audio.set_channels(1)
            audio = audio.set_sample_width(2)

            # 导出为WAV
            audio.export(
                str(output_path),
                format="wav",
                codec="pcm_s16le",
                parameters=["-ar", "44100", "-ac", "1"]
            )

            # 验证输出
            if not output_path.exists():
                return {
                    "success": False,
                    "error": "转换后的文件不存在"
                }

            file_size = output_path.stat().st_size
            if file_size < 1024:
                return {
                    "success": False,
                    "error": f"转换后的文件过小: {file_size} bytes"
                }

            logger.info(f"✅ 音频转换完成 (大小: {file_size / 1024:.2f}KB)")

            return {
                "success": True,
                "audio_path": str(output_path),
                "file_size": file_size,
                "converted": True
            }

        except Exception as e:
            logger.error(f"❌ 音频转换失败: {e}")
            return {
                "success": False,
                "error": f"音频转换失败: {e}"
            }