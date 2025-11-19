# ========================================
# api/routes/__init__.py (更新)
# ========================================
"""API路由模块"""
from . import health, conversation_text, conversation_audio, tongue_diagnosis

__all__ = ["health", "conversation_text", "conversation_audio", "tongue_diagnosis"]
