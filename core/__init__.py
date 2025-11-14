# ========================================
# core/__init__.py
# ========================================
"""核心业务模块"""
from .models import PatientInfo, ConversationTurn, DiagnosisResult, ConversationSession

# 延迟导入避免循环依赖
def get_conversation_manager():
    from .conversation import ConversationManager
    return ConversationManager

def get_diagnosis_engine():
    from .diagnosis import DiagnosisEngine
    return DiagnosisEngine

__all__ = [
    "PatientInfo",
    "ConversationTurn",
    "DiagnosisResult",
    "ConversationSession",
    "get_conversation_manager",
    "get_diagnosis_engine"
]