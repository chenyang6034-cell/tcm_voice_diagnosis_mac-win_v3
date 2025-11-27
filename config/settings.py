"""
配置管理模块 - 统一的配置中心
"""
import os
from pathlib import Path
from typing import Optional


class Settings:
    """应用配置类"""

    def __init__(self):
        # 服务器配置
        self.host = os.getenv("HOST", "0.0.0.0")
        self.port = int(os.getenv("PORT", "8888"))
        self.debug = os.getenv("DEBUG", "false").lower() == "true"

        # LLM配置
        self.llm_api_key = os.getenv("LLM_API_KEY", "sk-d1c1835d828441d4a38d65b1addb476b")
        self.llm_base_url = os.getenv("LLM_BASE_URL", "https://api.deepseek.com")
        self.llm_model = os.getenv("LLM_MODEL", "deepseek-chat")
        self.llm_temperature = float(os.getenv("LLM_TEMPERATURE", "0.3"))
        self.llm_max_tokens = int(os.getenv("LLM_MAX_TOKENS", "2000"))
        self.llm_timeout = int(os.getenv("LLM_TIMEOUT", "60"))

        # 语音配置
        self.whisper_model = os.getenv("WHISPER_MODEL", "base")
        self.tts_rate = int(os.getenv("TTS_RATE", "200"))
        self.tts_volume = float(os.getenv("TTS_VOLUME", "0.9"))

        # 舌诊配置
        self.tongue_enabled = os.getenv("TONGUE_ENABLED", "true").lower() == "true"
        self.tongue_model_path = os.getenv(
            "TONGUE_MODEL_PATH",
            str(Path(__file__).parent.parent / "models" / "best.pt")
        )
        self.tongue_confidence = float(os.getenv("TONGUE_CONFIDENCE", "0.25"))

        # 🟢 脉诊配置（新增）
        self.pulse_enabled = os.getenv("PULSE_ENABLED", "true").lower() == "true"
        self.pulse_device_type = os.getenv("PULSE_DEVICE_TYPE", "mock")  # mock 或 bluetooth
        self.pulse_bluetooth_address = os.getenv("PULSE_BLUETOOTH_ADDRESS", "")
        self.pulse_sampling_rate = int(os.getenv("PULSE_SAMPLING_RATE", "100"))  # Hz
        self.pulse_recording_duration = int(os.getenv("PULSE_RECORDING_DURATION", "60"))  # 秒

        # 知识图谱配置
        self.neo4j_enabled = os.getenv("NEO4J_ENABLED", "true").lower() == "true"
        self.neo4j_uri = os.getenv("NEO4J_URI", "bolt://localhost:7687")
        self.neo4j_user = os.getenv("NEO4J_USER", "neo4j")
        self.neo4j_password = os.getenv("NEO4J_PASSWORD", "5201314999")

        # 对话配置
        self.max_turns = int(os.getenv("MAX_TURNS", "10"))
        self.completeness_threshold = float(os.getenv("COMPLETENESS_THRESHOLD", "0.7"))

        # CORS配置
        self.cors_enabled = True
        self.cors_origins = os.getenv("CORS_ORIGINS", "*").split(",")

        # 日志配置
        self.log_level = os.getenv("LOG_LEVEL", "INFO")

        # 目录配置
        self.base_dir = Path(__file__).parent.parent
        self.temp_dir = self.base_dir / "temp"
        self.logs_dir = self.base_dir / "logs"
        self.models_dir = self.base_dir / "models"

        # 确保目录存在
        self.temp_dir.mkdir(exist_ok=True)
        self.logs_dir.mkdir(exist_ok=True)
        self.models_dir.mkdir(exist_ok=True)

    def validate(self) -> bool:
        """验证配置"""
        errors = []

        # 验证LLM配置
        if not self.llm_api_key or self.llm_api_key == "your-api-key":
            errors.append("❌ LLM API密钥未配置")

        if not self.llm_base_url:
            errors.append("❌ LLM API地址未配置")

        # 验证舌诊配置
        if self.tongue_enabled:
            if not os.path.exists(self.tongue_model_path):
                errors.append(f"⚠️  舌诊模型文件不存在: {self.tongue_model_path}")
                self.tongue_enabled = False

        # 🟢 验证脉诊配置（新增）
        if self.pulse_enabled:
            if self.pulse_device_type not in ["mock", "bluetooth"]:
                errors.append(f"⚠️  脉诊设备类型无效: {self.pulse_device_type}")
                self.pulse_device_type = "mock"

            if self.pulse_device_type == "bluetooth" and not self.pulse_bluetooth_address:
                errors.append("⚠️  蓝牙设备已启用但未配置地址，将使用模拟设备")
                self.pulse_device_type = "mock"

        # 验证Neo4j配置
        if self.neo4j_enabled:
            if not self.neo4j_uri:
                errors.append("⚠️  Neo4j已启用但URI未配置")
            if self.neo4j_password == "your-password":
                errors.append("⚠️  Neo4j使用默认密码")

        if errors:
            print("\n配置验证失败:")
            for error in errors:
                print(f"  {error}")
            print()
            # 不再直接返回False，允许部分功能运行
            return len([e for e in errors if e.startswith("❌")]) == 0

        return True

    def get_llm_config(self) -> dict:
        """获取LLM配置字典"""
        return {
            "api_key": self.llm_api_key,
            "base_url": self.llm_base_url,
            "model": self.llm_model,
            "temperature": self.llm_temperature,
            "max_tokens": self.llm_max_tokens,
            "timeout": self.llm_timeout
        }

    def get_neo4j_config(self) -> Optional[dict]:
        """获取Neo4j配置字典"""
        if not self.neo4j_enabled:
            return None

        return {
            "uri": self.neo4j_uri,
            "user": self.neo4j_user,
            "password": self.neo4j_password
        }

    def get_speech_config(self) -> dict:
        """获取语音配置字典"""
        return {
            "whisper_model": self.whisper_model,
            "tts_rate": self.tts_rate,
            "tts_volume": self.tts_volume,
            "temp_dir": str(self.temp_dir)
        }

    def get_tongue_config(self) -> Optional[dict]:
        """获取舌诊配置字典"""
        if not self.tongue_enabled:
            return None

        return {
            "model_path": self.tongue_model_path,
            "confidence": self.tongue_confidence,
            "temp_dir": str(self.temp_dir)
        }

    def get_pulse_config(self) -> Optional[dict]:
        """🟢 获取脉诊配置字典（新增）"""
        if not self.pulse_enabled:
            return None

        return {
            "device_type": self.pulse_device_type,
            "bluetooth_address": self.pulse_bluetooth_address,
            "sampling_rate": self.pulse_sampling_rate,
            "recording_duration": self.pulse_recording_duration,
            "temp_dir": str(self.temp_dir)
        }