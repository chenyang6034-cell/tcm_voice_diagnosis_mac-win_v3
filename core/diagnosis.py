"""
诊断逻辑 - 生成综合诊断
"""
from typing import Dict, Optional, TYPE_CHECKING

from core.models import ConversationSession, DiagnosisResult
from utils.logger import setup_logger

# 使用TYPE_CHECKING避免循环导入
if TYPE_CHECKING:
    from services.llm_service import LLMService
    from services.knowledge_service import KnowledgeService

logger = setup_logger(__name__)


class DiagnosisEngine:
    """诊断引擎"""

    def __init__(
        self,
        llm_service: "LLMService",
        knowledge_service: Optional["KnowledgeService"] = None
    ):
        """
        初始化诊断引擎

        Args:
            llm_service: LLM服务实例
            knowledge_service: 知识图谱服务实例(可选)
        """
        self.llm_service = llm_service
        self.knowledge_service = knowledge_service

    def generate_diagnosis(self, session: ConversationSession) -> DiagnosisResult:
        """
        生成综合诊断

        Args:
            session: 对话会话

        Returns:
            诊断结果
        """
        logger.info(f"🔬 生成诊断报告 - 患者ID: {session.patient_id}")

        # 查询知识图谱
        kg_evidence = {}
        if self.knowledge_service and self.knowledge_service.is_available():
            symptoms = session.patient_info.current_symptoms
            if symptoms:
                try:
                    kg_evidence = self.knowledge_service.query_symptoms_to_diseases(symptoms)
                except Exception as e:
                    logger.warning(f"知识图谱查询失败: {e}")

        # 生成诊断
        diagnosis_dict = self.llm_service.generate_diagnosis(
            session.patient_info,
            session.history,
            kg_evidence
        )

        # 转换为DiagnosisResult对象
        diagnosis = DiagnosisResult(**diagnosis_dict)

        logger.info(f"✅ 诊断报告生成完成")

        return diagnosis

    def format_diagnosis_text(self, diagnosis: DiagnosisResult) -> str:
        """
        格式化诊断报告为TTS友好的文本

        Args:
            diagnosis: 诊断结果

        Returns:
            格式化的文本
        """
        parts = ["诊断报告如下。"]

        if diagnosis.syndrome_analysis:
            parts.append(f"证候分析：{diagnosis.syndrome_analysis}")

        if diagnosis.pathogenesis:
            parts.append(f"病机分析：{diagnosis.pathogenesis}")

        if diagnosis.treatment_principle:
            parts.append(f"治疗原则：{diagnosis.treatment_principle}")

        if diagnosis.lifestyle_advice:
            parts.append(f"生活调理：{diagnosis.lifestyle_advice}")

        if diagnosis.further_examination:
            parts.append(f"就医建议：{diagnosis.further_examination}")

        if diagnosis.cautions:
            parts.append(f"注意事项：{diagnosis.cautions}")

        parts.append("请注意，本系统仅供参考，请及时到正规中医医院就诊。")

        return " ".join(parts)