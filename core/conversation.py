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

        # 判断是否应跳过舌诊问题
        skip_tongue = session.should_skip_tongue_questions()

        # 判断是否应跳过脉诊问题
        skip_pulse = session.should_skip_pulse_questions()

        # 判断是否应该推荐上传舌诊照片
        should_recommend_tongue_upload = session.should_recommend_tongue_upload()

        # 判断是否应该推荐脉诊
        should_recommend_pulse_recording = session.should_recommend_pulse_recording()

        # 生成医生回复
        result = self.llm_service.generate_doctor_response(
            session.patient_info,
            context,
            completeness_score,
            skip_tongue_questions=skip_tongue,
            skip_pulse_questions=skip_pulse,
            should_recommend_tongue_upload=should_recommend_tongue_upload,
            should_recommend_pulse_recording=should_recommend_pulse_recording,
            asked_topics=session.get_asked_topics()
        )

        doctor_response = result["response"]
        is_complete = result["is_complete"]

        # 记录本次询问的话题（避免重复询问）
        asked_topic = result.get("asked_topic", "")
        if asked_topic:
            session.add_asked_topic(asked_topic)

        # 如果推荐了上传舌诊，设置等待状态
        if result.get("recommend_tongue_upload", False):
            session.set_waiting_for_tongue_image()
            logger.info(f"📸 已推荐患者上传舌诊照片 - 患者ID: {patient_id}")

        # 如果推荐了脉诊，设置等待状态
        if result.get("recommend_pulse_recording", False):
            session.set_waiting_for_pulse_recording()
            logger.info(f"🫀 已推荐患者进行脉诊 - 患者ID: {patient_id}")

        # 记录医生回复
        session.add_turn("doctor", doctor_response, extracted_info)

        logger.info(
            f"🔄 对话轮次: {session.get_turn_count()}, "
            f"完成: {is_complete}, 舌诊已完成: {skip_tongue}, 脉诊已完成: {skip_pulse}, "
            f"等待舌诊: {session.waiting_for_tongue_image}, 等待脉诊: {session.waiting_for_pulse_recording}"
        )

        return doctor_response, is_complete

    def continue_after_tongue_upload(self, patient_id: str) -> Tuple[str, bool]:
        """
        舌诊照片上传后继续问诊

        逻辑：
        1. 检查是否有待回复的问题
        2. 如果有，复述该问题
        3. 如果没有，调用LLM生成新问题

        Args:
            patient_id: 患者ID

        Returns:
            (医生回复, 是否完成)
        """
        if patient_id not in self.sessions:
            raise ValueError(f"患者{patient_id}不存在")

        session = self.sessions[patient_id]

        # 确认舌诊已完成
        if not session.tongue_analysis_completed:
            logger.warning(f"舌诊尚未完成，但尝试继续问诊 - 患者ID: {patient_id}")

        # 检查是否有待回复的问题
        if session.has_pending_question():
            pending_q = session.get_pending_question()

            doctor_response = (
                f"感谢您上传舌诊照片，我已完成分析。"
                f"现在请回答之前的问题：{pending_q}"
            )

            is_complete = False

            logger.info(f"📋 舌诊后复述待回复问题 - 患者ID: {patient_id}")

        else:
            # 没有待回复问题，生成新问题
            completeness_score = self.calculate_completeness(patient_id)
            context = session.get_recent_context()

            # 生成下一个问题（舌诊已完成，应跳过舌诊问题）
            result = self.llm_service.generate_doctor_response(
                session.patient_info,
                context,
                completeness_score,
                skip_tongue_questions=True,  # 舌诊已完成
                skip_pulse_questions=session.should_skip_pulse_questions(),
                should_recommend_tongue_upload=False,
                should_recommend_pulse_recording=session.should_recommend_pulse_recording(),
                asked_topics=session.get_asked_topics()
            )

            doctor_response = result["response"]
            is_complete = result["is_complete"]

            # 记录本次询问的话题
            asked_topic = result.get("asked_topic", "")
            if asked_topic:
                session.add_asked_topic(asked_topic)

            # 如果推荐了脉诊，设置等待状态
            if result.get("recommend_pulse_recording", False):
                session.set_waiting_for_pulse_recording()
                logger.info(f"🫀 舌诊后推荐脉诊 - 患者ID: {patient_id}")

            logger.info(f"🆕 舌诊后生成新问题 - 患者ID: {patient_id}")

        # 记录医生回复
        session.add_turn("doctor", doctor_response)

        logger.info(
            f"🔄 舌诊上传后继续问诊 - 患者ID: {patient_id}, "
            f"完成: {is_complete}, 完整性: {self.calculate_completeness(patient_id):.2f}"
        )

        return doctor_response, is_complete

    def continue_after_pulse_recording(self, patient_id: str) -> Tuple[str, bool]:
        """
        脉诊完成后继续问诊

        逻辑：
        1. 检查是否有待回复的问题
        2. 如果有，复述该问题
        3. 如果没有，调用LLM生成新问题

        Args:
            patient_id: 患者ID

        Returns:
            (医生回复, 是否完成)
        """
        if patient_id not in self.sessions:
            raise ValueError(f"患者{patient_id}不存在")

        session = self.sessions[patient_id]

        # 确认脉诊已完成
        if not session.pulse_analysis_completed:
            logger.warning(f"脉诊尚未完成，但尝试继续问诊 - 患者ID: {patient_id}")

        # 检查是否有待回复的问题
        if session.has_pending_question():
            pending_q = session.get_pending_question()

            doctor_response = (
                f"感谢您完成脉诊，我已记录您的脉象信息。"
                f"现在请回答之前的问题：{pending_q}"
            )

            is_complete = False

            logger.info(f"📋 脉诊后复述待回复问题 - 患者ID: {patient_id}")

        else:
            # 没有待回复问题，生成新问题
            completeness_score = self.calculate_completeness(patient_id)
            context = session.get_recent_context()

            # 生成下一个问题（脉诊和舌诊都已完成，应跳过相关问题）
            result = self.llm_service.generate_doctor_response(
                session.patient_info,
                context,
                completeness_score,
                skip_tongue_questions=session.should_skip_tongue_questions(),
                skip_pulse_questions=True,  # 脉诊已完成
                should_recommend_tongue_upload=False,
                should_recommend_pulse_recording=False,
                asked_topics=session.get_asked_topics()
            )

            doctor_response = result["response"]
            is_complete = result["is_complete"]

            # 记录本次询问的话题
            asked_topic = result.get("asked_topic", "")
            if asked_topic:
                session.add_asked_topic(asked_topic)

            logger.info(f"🆕 脉诊后生成新问题 - 患者ID: {patient_id}")

        # 记录医生回复
        session.add_turn("doctor", doctor_response)

        logger.info(
            f"🔄 脉诊完成后继续问诊 - 患者ID: {patient_id}, "
            f"完成: {is_complete}, 完整性: {self.calculate_completeness(patient_id):.2f}"
        )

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

        session = self.sessions[patient_id]
        info = session.patient_info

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

        # 如果有舌诊AI分析，舌象自动计为完整
        if info.has_tongue_analysis() and not info.tongue:
            tcm_count += 1

        # 如果有脉诊AI分析，脉象自动计为完整
        if info.has_pulse_analysis() and not info.pulse:
            tcm_count += 1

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

    def attach_tongue_analysis(self, patient_id: str, tongue_analysis: Dict) -> bool:
        """
        将舌诊分析结果附加到会话

        Args:
            patient_id: 患者ID
            tongue_analysis: 舌诊分析结果

        Returns:
            是否成功
        """
        if patient_id not in self.sessions:
            logger.warning(f"患者{patient_id}不存在，无法附加舌诊结果")
            return False

        session = self.sessions[patient_id]

        # 提取舌诊描述
        tongue_desc = tongue_analysis.get("tcm_description", "")

        # 更新患者信息
        session.update_patient_info(
            tongue=tongue_desc,
            tongue_analysis=tongue_analysis
        )

        logger.info(f"✅ 舌诊分析已附加到患者: {patient_id}")

        # 添加系统消息到对话历史
        system_message = (
            f"[系统] 患者已上传舌诊图像，AI分析结果：{tongue_desc}。"
            f"检测到 {tongue_analysis.get('detection_count', 0)} 个特征。"
        )
        session.add_turn("system", system_message)

        return True

    def attach_pulse_analysis(self, patient_id: str, pulse_analysis: Dict) -> bool:
        """
        将脉诊分析结果附加到会话

        Args:
            patient_id: 患者ID
            pulse_analysis: 脉诊分析结果

        Returns:
            是否成功
        """
        if patient_id not in self.sessions:
            logger.warning(f"患者{patient_id}不存在，无法附加脉诊结果")
            return False

        session = self.sessions[patient_id]

        # 提取脉诊描述
        pulse_desc = pulse_analysis.get("tcm_description", "")

        # 更新患者信息
        session.update_patient_info(
            pulse=pulse_desc,
            pulse_analysis=pulse_analysis
        )

        logger.info(f"✅ 脉诊分析已附加到患者: {patient_id}")

        # 添加系统消息到对话历史
        system_message = (
            f"[系统] 患者已完成脉诊，AI分析结果：{pulse_desc}。"
            f"脉象类型: {pulse_analysis.get('pulse_type', '未知')}。"
        )
        session.add_turn("system", system_message)

        return True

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
                "tongue_analyzed": session.tongue_analysis_completed,
                "waiting_for_tongue": session.waiting_for_tongue_image,
                "pulse_analyzed": session.pulse_analysis_completed,
                "waiting_for_pulse": session.waiting_for_pulse_recording,
                "has_pending_question": session.has_pending_question(),
                "created_at": session.created_at.isoformat()
            }
            for pid, session in self.sessions.items()
        ]