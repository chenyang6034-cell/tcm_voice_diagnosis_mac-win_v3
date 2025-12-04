"""
数据模型 - 定义系统核心数据结构
"""
from dataclasses import dataclass, field, asdict
from typing import List, Dict, Optional, Any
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

    # 舌诊详细信息（AI分析结果）
    tongue_analysis: Optional[Dict[str, Any]] = None

    # 脉诊详细信息（AI分析结果）
    pulse_analysis: Optional[Dict[str, Any]] = None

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

    def has_tongue_analysis(self) -> bool:
        """检查是否有舌诊AI分析结果"""
        return self.tongue_analysis is not None and \
               self.tongue_analysis.get("success", False)

    def has_pulse_analysis(self) -> bool:
        """检查是否有脉诊AI分析结果"""
        return self.pulse_analysis is not None and \
               self.pulse_analysis.get("success", False)


@dataclass
class ConversationTurn:
    """对话轮次模型"""
    timestamp: str
    speaker: str  # 'doctor' or 'patient' or 'system'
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


@dataclass
class TongueAnalysisResult:
    """舌诊分析结果模型"""
    success: bool = False
    detections: List[Dict] = field(default_factory=list)
    features: Dict[str, List[Dict]] = field(default_factory=dict)
    summary: str = ""
    tcm_description: str = ""
    clinical_analysis: Dict = field(default_factory=dict)
    detection_count: int = 0
    confidence_threshold: float = 0.25

    def to_dict(self) -> dict:
        """转换为字典"""
        return asdict(self)


@dataclass
class PulseWaveform:
    """脉搏波形数据"""
    timestamp: float  # 时间戳(秒)
    amplitude: float  # 振幅值

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class PulseData:
    """脉诊数据模型"""
    patient_id: str
    recording_id: str
    start_time: str
    end_time: str
    duration: float  # 秒
    sampling_rate: int  # Hz
    waveform: List[PulseWaveform] = field(default_factory=list)
    device_type: str = "unknown"

    # 基本统计
    heart_rate: Optional[float] = None  # 心率(bpm)
    heart_rate_variability: Optional[float] = None  # 心率变异性

    def to_dict(self) -> dict:
        data = asdict(self)
        data["waveform"] = [w.to_dict() for w in self.waveform]
        return data

    def get_waveform_json(self) -> List[Dict]:
        """获取适合前端显示的波形数据"""
        return [{"t": w.timestamp, "v": w.amplitude} for w in self.waveform]


@dataclass
class PulseAnalysisResult:
    """脉象分析结果"""
    success: bool = False

    # 脉象特征
    pulse_type: str = ""  # 脉象类型: 浮脉、沉脉、滑脉等
    pulse_position: str = ""  # 脉位: 浮、中、沉
    pulse_rate: str = ""  # 脉率: 数、缓
    pulse_rhythm: str = ""  # 脉律: 规则、不规则
    pulse_strength: str = ""  # 脉力: 有力、无力
    pulse_shape: str = ""  # 脉形: 粗、细、滑、涩

    # 中医描述
    tcm_description: str = ""

    # 临床意义
    clinical_analysis: Dict = field(default_factory=dict)

    # 量化指标
    metrics: Dict = field(default_factory=dict)

    # 原始数据引用
    pulse_data_id: str = ""

    def to_dict(self) -> dict:
        return asdict(self)


class ConversationSession:
    """对话会话"""

    def __init__(self, patient_id: str):
        self.patient_id = patient_id
        self.patient_info = PatientInfo()
        self.history: List[ConversationTurn] = []
        self.created_at = datetime.now()
        self.updated_at = datetime.now()

        # 舌诊相关状态
        self.tongue_analysis_completed = False  # 标记舌诊是否已完成
        self.waiting_for_tongue_image = False   # 标记是否正在等待舌诊照片上传
        self.tongue_upload_recommended = False  # 标记是否已推荐上传舌诊

        # 脉诊相关状态
        self.pulse_analysis_completed = False  # 标记脉诊是否已完成
        self.waiting_for_pulse_recording = False  # 标记是否正在等待脉诊
        self.pulse_upload_recommended = False  # 标记是否已推荐脉诊

        # 待回复问题追踪
        self.pending_question: Optional[str] = None  # 当前待回复的医生问题
        self.pending_question_turn_index: Optional[int] = None  # 问题所在的轮次索引

        # 已询问话题追踪（避免重复询问）
        self.asked_topics: List[str] = []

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

        # 如果是医生提问，设置为待回复问题
        if speaker == "doctor" and not self.waiting_for_tongue_image and not self.waiting_for_pulse_recording:
            # 判断是否是问题（包含问号或疑问词）
            if "?" in message or "？" in message or any(
                word in message for word in ["什么", "如何", "怎么", "哪些", "是否", "有无", "请告诉", "请描述"]
            ):
                self.pending_question = message
                self.pending_question_turn_index = len(self.history) - 1

        # 如果是患者回复，清除待回复问题
        if speaker == "patient" and self.pending_question:
            self.pending_question = None
            self.pending_question_turn_index = None

    def update_patient_info(self, **kwargs):
        """更新患者信息"""
        for key, value in kwargs.items():
            if hasattr(self.patient_info, key) and value:
                if key == "current_symptoms" and isinstance(value, list):
                    # 合并症状列表
                    existing = self.patient_info.current_symptoms or []
                    self.patient_info.current_symptoms = list(set(existing + value))
                elif key == "tongue_analysis":
                    # 特殊处理舌诊分析结果
                    self.patient_info.tongue_analysis = value
                    self.tongue_analysis_completed = True
                    self.waiting_for_tongue_image = False  # 上传完成，不再等待
                elif key == "pulse_analysis":
                    # 特殊处理脉诊分析结果
                    self.patient_info.pulse_analysis = value
                    self.pulse_analysis_completed = True
                    self.waiting_for_pulse_recording = False  # 录制完成，不再等待
                else:
                    setattr(self.patient_info, key, value)
        self.updated_at = datetime.now()

    def set_waiting_for_tongue_image(self):
        """设置为等待舌诊照片上传状态"""
        self.waiting_for_tongue_image = True
        self.tongue_upload_recommended = True

    def set_waiting_for_pulse_recording(self):
        """设置为等待脉诊状态"""
        self.waiting_for_pulse_recording = True
        self.pulse_upload_recommended = True

    def has_pending_question(self) -> bool:
        """检查是否有待回复的问题"""
        return self.pending_question is not None

    def get_pending_question(self) -> Optional[str]:
        """获取待回复的问题"""
        return self.pending_question

    def clear_pending_question(self):
        """清除待回复问题"""
        self.pending_question = None
        self.pending_question_turn_index = None

    def add_asked_topic(self, topic: str):
        """添加已询问的话题"""
        if topic and topic not in self.asked_topics:
            self.asked_topics.append(topic)

    def get_asked_topics(self) -> List[str]:
        """获取已询问的话题列表"""
        return self.asked_topics.copy()

    def get_turn_count(self) -> int:
        """获取对话轮数"""
        return len([t for t in self.history if t.speaker == "patient"])

    def get_recent_context(self, n: int = 6) -> str:
        """获取最近的对话上下文"""
        recent = self.history[-n:] if len(self.history) > n else self.history
        lines = []
        for turn in recent:
            if turn.speaker == "system":
                continue  # 跳过系统消息
            speaker = "医生" if turn.speaker == "doctor" else "患者"
            lines.append(f"{speaker}: {turn.message}")
        return "\n".join(lines)

    def should_skip_tongue_questions(self) -> bool:
        """判断是否应该跳过舌诊相关问题"""
        return self.tongue_analysis_completed and \
               self.patient_info.has_tongue_analysis()

    def should_skip_pulse_questions(self) -> bool:
        """判断是否应该跳过脉象相关问题"""
        return self.pulse_analysis_completed and \
               self.patient_info.has_pulse_analysis()

    def should_recommend_tongue_upload(self) -> bool:
        """判断是否应该推荐上传舌诊照片"""
        # 如果已经完成舌诊或已经推荐过，则不再推荐
        if self.tongue_analysis_completed or self.tongue_upload_recommended:
            return False

        # 如果主要症状已收集，且还没有舌诊信息，则推荐上传
        has_basic_info = (
            self.patient_info.chief_complaint and
            len(self.patient_info.current_symptoms) >= 2 and
            self.patient_info.duration
        )

        return has_basic_info

    def should_recommend_pulse_recording(self) -> bool:
        """判断是否应该推荐脉诊"""
        # 如果已经完成脉诊或已经推荐过，则不再推荐
        if self.pulse_analysis_completed or self.pulse_upload_recommended:
            return False

        # 如果舌诊已完成且基本信息充足，推荐脉诊
        has_basic_info = (
            self.patient_info.chief_complaint and
            len(self.patient_info.current_symptoms) >= 2 and
            self.patient_info.duration
        )

        return has_basic_info and self.tongue_analysis_completed