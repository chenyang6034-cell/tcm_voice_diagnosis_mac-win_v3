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

        # 确保目录存在
        self.temp_dir.mkdir(exist_ok=True)
        self.logs_dir.mkdir(exist_ok=True)

    def validate(self) -> bool:
        """验证配置"""
        errors = []

        # 验证LLM配置
        if not self.llm_api_key or self.llm_api_key == "your-api-key":
            errors.append("❌ LLM API密钥未配置")

        if not self.llm_base_url:
            errors.append("❌ LLM API地址未配置")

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
            return False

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