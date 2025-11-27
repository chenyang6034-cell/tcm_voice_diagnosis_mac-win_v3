# ========================================
# 文件7: api/routes/__init__.py - 完整代码
# ========================================
"""API路由模块"""
from . import health, conversation_text, conversation_audio, tongue_diagnosis, pulse_diagnosis

__all__ = [
    "health",
    "conversation_text",
    "conversation_audio",
    "tongue_diagnosis",
    "pulse_diagnosis"
]