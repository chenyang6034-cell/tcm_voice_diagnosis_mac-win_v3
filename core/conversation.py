"""
对话管理 - 管理多轮对话流程
"""
import uuid
from datetime import datetime
from typing import Dict, Tuple, TYPE_CHECKING

from core.models import ConversationSession
from utils.logger import setup_logger

# 使用TYPE_CHECKING避免循环导入
if TYPE_CHECKING:
    from services.llm_service import LLMService

logger = setup_logger(__name__)


class ConversationManager:
    """对话管理器"""

    def __init__(self, llm_service: "LLMService", completeness_threshold: float = 0.7):
        """
        初始化对话管理器

        Args:
            llm_service: LLM服务实例
            completeness_threshold: 完整性阈值
        """
        self.llm_service = llm_service
        self.completeness_threshold = completeness_threshold
        self.sessions: Dict[str, ConversationSession] = {}

    def start_conversation(self, initial_complaint: str = "") -> Tuple[str, str]:
        """
        开始新对话

        Args:
            initial_complaint: 初始主诉

        Returns:
            (患者ID, 医生开场白)
        """
        # 生成患者ID
        patient_id = f"patient_{uuid.uuid4().hex[:8]}_{datetime.now().strftime('%Y%m%d_%H%M')}"

        # 创建会话
        session = ConversationSession(patient_id)

        # 如果有初始主诉,更新患者信息
        if initial_complaint:
            session.update_patient_info(chief_complaint=initial_complaint)

        self.sessions[patient_id] = session

        # 生成开场白
        if initial_complaint:
            opening = (
                f"您好！我了解到您主要的不适是：{initial_complaint}。"
                "为了更准确地了解您的情况，我需要详细询问一些信息。"
                "请您详细描述一下这个症状是什么时候开始的？有什么特点？"
            )
        else:
            opening = (
                "您好！欢迎使用中医问诊系统。"
                "请您告诉我，今天主要有什么不舒服的地方？"
            )

        # 记录医生开场白
        session.add_turn("doctor", opening)

        logger.info(f"🩺 开始新问诊 - 患者ID: {patient_id}")

        return patient_id, opening

    def process_response(self, patient_id: str, patient_input: str) -> Tuple[str, bool]:
        """
        处理患者回复

        Args:
            patient_id: 患者ID
            patient_input: 患者输入

        Returns:
            (医生回复, 是否完成)
        """
        if patient_id not in self.sessions:
            raise ValueError(f"患者{patient_id}不存在")

        session = self.sessions[patient_id]

        # 记录患者输入
        session.add_turn("patient", patient_input)

        # 提取信息
        context = session.get_recent_context()
        extracted_info = self.llm_service.extract_patient_info(patient_input, context)

        # 更新患者信息
        session.update_patient_info(**extracted_info)

        # 计算完整性评分
        completeness_score = self.calculate_completeness(patient_id)

        # 生成医生回复
        result = self.llm_service.generate_doctor_response(
            session.patient_info,
            context,
            completeness_score
        )

        doctor_response = result["response"]
        is_complete = result["is_complete"]

        # 记录医生回复
        session.add_turn("doctor", doctor_response, extracted_info)

        logger.info(f"🔄 对话轮次: {session.get_turn_count()}, 完成: {is_complete}")

        return doctor_response, is_complete

    def calculate_completeness(self, patient_id: str) -> float:
        """
        计算信息完整性评分

        Args:
            patient_id: 患者ID

        Returns:
            完整性评分(0-1)
        """
        if patient_id not in self.sessions:
            return 0.0

        info = self.sessions[patient_id].patient_info

        # 各项权重
        weights = {
            "chief_complaint": 0.25,
            "symptoms": 0.20,
            "duration": 0.15,
            "tcm_diagnosis": 0.25,
            "lifestyle": 0.15
        }

        scores = {}

        # 主诉评分
        scores["chief_complaint"] = 1.0 if info.chief_complaint else 0.0

        # 症状评分
        scores["symptoms"] = min(len(info.current_symptoms) / 3.0, 1.0)

        # 病程评分
        scores["duration"] = 1.0 if info.duration else 0.0

        # 中医诊断评分(舌脉象)
        tcm_items = [info.tongue, info.pulse, info.complexion]
        tcm_count = sum(1 for item in tcm_items if item)
        scores["tcm_diagnosis"] = min(tcm_count / 2.0, 1.0)

        # 生活起居评分
        lifestyle_items = [info.sleep, info.appetite, info.stool, info.urine]
        lifestyle_count = sum(1 for item in lifestyle_items if item)
        scores["lifestyle"] = min(lifestyle_count / 3.0, 1.0)

        # 计算加权总分
        total_score = sum(
            scores.get(key, 0) * weight
            for key, weight in weights.items()
        )

        return total_score

    def get_session(self, patient_id: str) -> ConversationSession:
        """获取会话"""
        if patient_id not in self.sessions:
            raise ValueError(f"患者{patient_id}不存在")
        return self.sessions[patient_id]

    def delete_session(self, patient_id: str):
        """删除会话"""
        if patient_id in self.sessions:
            del self.sessions[patient_id]
            logger.info(f"🗑️  删除会话: {patient_id}")

    def list_sessions(self) -> list:
        """列出所有活跃会话"""
        return [
            {
                "patient_id": pid,
                "chief_complaint": session.patient_info.chief_complaint,
                "turn_count": session.get_turn_count(),
                "completeness": self.calculate_completeness(pid),
                "created_at": session.created_at.isoformat()
            }
            for pid, session in self.sessions.items()
        ]