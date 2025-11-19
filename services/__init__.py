# ========================================
# services/__init__.py (更新)
# ========================================
"""服务层模块"""
from .llm_service import LLMService
from .speech_service import SpeechService
from .knowledge_service import KnowledgeService
from .tongue_service import TongueService

__all__ = [
    "LLMService",
    "SpeechService",
    "KnowledgeService",
    "TongueService"
]