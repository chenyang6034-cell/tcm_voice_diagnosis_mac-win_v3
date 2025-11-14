"""
数据模型 - 定义系统核心数据结构
"""
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional
from datetime import datetime


@dataclass
class PatientInfo:
    """患者信息模型"""
    # 基本信息
    chief_complaint: str = ""
    current_symptoms: List[str] = field(default_factory=list)
    duration: str = ""
    severity: str = ""

    # 中医四诊
    tongue: str = ""
    pulse: str = ""
    complexion: str = ""
    spirit: str = ""

    # 生活状况
    sleep: str = ""
    appetite: str = ""
    stool: str = ""
    urine: str = ""
    emotion: str = ""

    # 病史
    medical_history: str = ""
    current_medications: str = ""
    family_history: str = ""

    # 其他
    additional_info: str = ""

    def to_dict(self) -> dict:
        """转换为字典"""
        return asdict(self)


@dataclass
class ConversationTurn:
    """对话轮次模型"""
    timestamp: str
    speaker: str  # 'doctor' or 'patient'
    message: str
    extracted_info: Dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        """转换为字典"""
        return asdict(self)


@dataclass
class DiagnosisResult:
    """诊断结果模型"""
    syndrome_analysis: str = ""
    pathogenesis: str = ""
    treatment_principle: str = ""
    lifestyle_advice: str = ""
    further_examination: str = ""
    prognosis: str = ""
    cautions: str = ""

    def to_dict(self) -> dict:
        """转换为字典"""
        return asdict(self)


class ConversationSession:
    """对话会话"""

    def __init__(self, patient_id: str):
        self.patient_id = patient_id
        self.patient_info = PatientInfo()
        self.history: List[ConversationTurn] = []
        self.created_at = datetime.now()
        self.updated_at = datetime.now()

    def add_turn(self, speaker: str, message: str, extracted_info: Dict = None):
        """添加对话轮次"""
        turn = ConversationTurn(
            timestamp=datetime.now().isoformat(),
            speaker=speaker,
            message=message,
            extracted_info=extracted_info or {}
        )
        self.history.append(turn)
        self.updated_at = datetime.now()

    def update_patient_info(self, **kwargs):
        """更新患者信息"""
        for key, value in kwargs.items():
            if hasattr(self.patient_info, key) and value:
                if key == "current_symptoms" and isinstance(value, list):
                    # 合并症状列表
                    existing = self.patient_info.current_symptoms or []
                    self.patient_info.current_symptoms = list(set(existing + value))
                else:
                    setattr(self.patient_info, key, value)
        self.updated_at = datetime.now()

    def get_turn_count(self) -> int:
        """获取对话轮数"""
        return len([t for t in self.history if t.speaker == "patient"])

    def get_recent_context(self, n: int = 6) -> str:
        """获取最近的对话上下文"""
        recent = self.history[-n:] if len(self.history) > n else self.history
        lines = []
        for turn in recent:
            speaker = "医生" if turn.speaker == "doctor" else "患者"
            lines.append(f"{speaker}: {turn.message}")
        return "\n".join(lines)