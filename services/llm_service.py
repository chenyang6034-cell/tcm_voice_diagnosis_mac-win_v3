"""
LLM服务 - 处理所有与大语言模型相关的操作
"""
import json
from typing import Dict, List, TYPE_CHECKING
from openai import OpenAI

from utils.logger import setup_logger

# 延迟导入避免循环依赖
if TYPE_CHECKING:
    from core.models import PatientInfo, ConversationTurn

logger = setup_logger(__name__)


class LLMService:
    """LLM服务类"""

    def __init__(self, config: dict):
        """
        初始化LLM服务

        Args:
            config: LLM配置字典
        """
        self.config = config
        self.client = None
        self._initialize_client()

    def _initialize_client(self):
        """初始化OpenAI客户端"""
        try:
            self.client = OpenAI(
                api_key=self.config["api_key"],
                base_url=self.config["base_url"],
                timeout=self.config["timeout"]
            )

            # 测试连接
            self.client.chat.completions.create(
                model=self.config["model"],
                messages=[{"role": "user", "content": "test"}],
                max_tokens=1
            )

            logger.info(f"✅ LLM服务初始化成功 (模型: {self.config['model']})")

        except Exception as e:
            logger.error(f"❌ LLM服务初始化失败: {e}")
            self.client = None

    def extract_patient_info(self, patient_input: str, context: str = "") -> Dict:
        """
        从患者输入中提取结构化信息

        Args:
            patient_input: 患者描述
            context: 对话上下文

        Returns:
            提取的信息字典
        """
        if not self.client:
            return {}

        prompt = f"""你是经验丰富的中医医生,请从患者的话中提取关键医疗信息。

{f"对话上下文：{context}" if context else ""}

患者当前描述：{patient_input}

请以JSON格式提取信息(只提取明确提到的内容):
{{
    "chief_complaint": "主诉",
    "current_symptoms": ["症状1", "症状2"],
    "duration": "病程时间",
    "severity": "严重程度",
    "tongue": "舌象",
    "pulse": "脉象",
    "complexion": "面色",
    "spirit": "神态",
    "sleep": "睡眠",
    "appetite": "食欲",
    "stool": "大便",
    "urine": "小便",
    "emotion": "情志",
    "medical_history": "既往史",
    "current_medications": "用药",
    "family_history": "家族史",
    "additional_info": "其他信息"
}}

只返回JSON,不要其他内容。"""

        try:
            response = self.client.chat.completions.create(
                model=self.config["model"],
                messages=[
                    {"role": "system", "content": "你是专业的中医医生,擅长从对话中提取医疗信息。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.1,
                max_tokens=600
            )

            content = response.choices[0].message.content.strip()

            # 清理代码块标记
            if content.startswith("```json"):
                content = content[7:-3].strip()
            elif content.startswith("```"):
                content = content[3:-3].strip()

            return json.loads(content)

        except Exception as e:
            logger.warning(f"信息提取失败: {e}")
            return {}

    def generate_doctor_response(
        self,
        patient_info: "PatientInfo",
        context: str,
        completeness_score: float,
        skip_tongue_questions: bool = False,
        skip_pulse_questions: bool = False,
        should_recommend_tongue_upload: bool = False,
        should_recommend_pulse_recording: bool = False,
        asked_topics: List[str] = None
    ) -> Dict:
        """
        生成医生回复

        Args:
            patient_info: 患者信息
            context: 对话上下文
            completeness_score: 信息完整性评分
            skip_tongue_questions: 是否跳过舌诊相关问题
            skip_pulse_questions: 是否跳过脉象相关问题
            should_recommend_tongue_upload: 是否应该推荐上传舌诊照片
            should_recommend_pulse_recording: 是否应该推荐脉诊
            asked_topics: 已询问过的话题列表，避免重复询问

        Returns:
            包含回复和完成判断的字典
        """
        if not self.client:
            return {
                "response": "请继续描述您的症状。",
                "is_complete": False,
                "recommend_tongue_upload": False,
                "recommend_pulse_recording": False,
                "reason": "LLM服务不可用"
            }

        # 如果需要推荐上传舌诊照片
        if should_recommend_tongue_upload:
            return {
                "response": (
                    "感谢您提供的信息。为了更准确地了解您的身体状况，"
                    "建议您拍摄一张舌头照片上传给我。"
                    "拍摄时请注意：在自然光线下，伸出舌头，尽量平展，"
                    "保证舌面清晰可见。上传照片后，我会继续为您问诊。"
                ),
                "is_complete": False,
                "recommend_tongue_upload": True,
                "recommend_pulse_recording": False,
                "waiting_for_image": True,
                "reason": "推荐上传舌诊照片"
            }

        # 如果需要推荐脉诊
        if should_recommend_pulse_recording:
            return {
                "response": (
                    "感谢您提供的信息。为了更准确地了解您的身体状况，"
                    "建议您进行脉诊检测。"
                    "请将手指放在脉诊设备上，保持放松，我会记录您的脉象。"
                    "准备好后，点击开始按钮即可。"
                ),
                "is_complete": False,
                "recommend_tongue_upload": False,
                "recommend_pulse_recording": True,
                "waiting_for_pulse": True,
                "reason": "推荐进行脉诊"
            }

        info_summary = self._build_patient_summary(patient_info, skip_tongue_questions, skip_pulse_questions)

        # 构建特殊指令
        special_instructions = ""
        if skip_tongue_questions:
            special_instructions += """
⚠️ 重要提示：患者已完成AI舌诊分析，舌象信息已自动采集，不要询问舌象相关问题（如舌色、舌苔等）。
可以参考舌诊结果但重点询问其他信息如脉象、生活起居等。
"""

        if skip_pulse_questions:
            special_instructions += """
⚠️ 重要提示：患者已完成AI脉诊分析，脉象信息已自动采集，不要询问脉象相关问题（如脉位、脉率、脉力等）。
可以参考脉诊结果但重点询问其他信息如生活起居、情志等。
"""

        # 构建已询问话题的提示
        asked_topics_instruction = ""
        if asked_topics and len(asked_topics) > 0:
            asked_topics_instruction = f"""
⚠️ 重要：以下话题已经询问过，请不要重复询问：
{', '.join(asked_topics)}
请询问尚未涉及的新话题，或者直接结束问诊。
"""

        prompt = f"""你是经验丰富的中医医生,正在进行问诊。

已收集患者信息:
{info_summary}

最近对话:
{context}

当前信息完整性: {completeness_score:.2f}/1.0

{special_instructions}

{asked_topics_instruction}

请以JSON格式回复:
{{
    "response": "医生的自然回复(温和、专业、符合中医问诊习惯)",
    "is_complete": true/false,
    "asked_topic": "本次询问的话题分类(如:睡眠、食欲、大便、小便、情志、病史等)，如果是结束语则为空",
    "reason": "判断完成或继续的原因"
}}

判断标准:
1. 评分≥0.7且基本四诊信息收集完整可考虑完成
2. 优先收集: 主诉详情→主要症状→病程→舌脉象→生活起居
3. 一次询问1-2个相关问题,保持对话自然
4. 体现中医特色,注重整体观念
5. 舌象已通过AI分析获得（如果有），重点询问脉象和其他信息
6. 脉象已通过AI分析获得（如果有），重点询问生活起居等信息
7. 不要询问患者舌象，因为系统已推荐患者上传照片
8. 不要询问患者脉象，因为系统已推荐患者使用脉诊设备
9. **绝对不要重复询问已经询问过的话题**
10. **当is_complete为true时，response必须是感谢患者配合的结束语，表示问诊结束即将生成报告，不要再提问任何问题**

结束语示例（仅当is_complete为true时使用）:
"感谢您的详细描述和配合，问诊信息收集完毕。我现在为您综合分析并生成诊断报告，请稍候。"

只返回JSON,不要其他内容。"""

        try:
            response = self.client.chat.completions.create(
                model=self.config["model"],
                messages=[
                    {"role": "system", "content": "你是经验丰富的中医医生,擅长问诊和辨证。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=self.config["temperature"],
                max_tokens=self.config["max_tokens"]
            )

            content = response.choices[0].message.content.strip()

            # 清理代码块标记
            if content.startswith("```json"):
                content = content[7:-3].strip()
            elif content.startswith("```"):
                content = content[3:-3].strip()

            result = json.loads(content)
            result["recommend_tongue_upload"] = False
            result["recommend_pulse_recording"] = False
            result["waiting_for_image"] = False
            result["waiting_for_pulse"] = False

            # 如果LLM判断完成但回复中仍包含问号，强制使用结束语
            if result.get("is_complete", False):
                response_text = result.get("response", "")
                if "?" in response_text or "？" in response_text:
                    result["response"] = (
                        "感谢您的详细描述和耐心配合，问诊信息收集已完成。"
                        "我现在为您综合分析并生成中医诊断报告，请稍候。"
                    )
                    result["asked_topic"] = ""
                    logger.info("📝 问诊完成，强制使用结束语替换含问号的回复")

            return result

        except Exception as e:
            logger.warning(f"生成回复失败: {e}")
            return self._fallback_response(completeness_score)

    def _build_patient_summary(self, info: "PatientInfo",
                              skip_tongue: bool = False,
                              skip_pulse: bool = False) -> str:
        """构建患者信息摘要"""
        lines = []
        if info.chief_complaint:
            lines.append(f"主诉: {info.chief_complaint}")
        if info.current_symptoms:
            lines.append(f"症状: {', '.join(info.current_symptoms)}")
        if info.duration:
            lines.append(f"病程: {info.duration}")

        # 舌象信息处理
        if info.tongue:
            if skip_tongue and info.has_tongue_analysis():
                lines.append(f"舌象: {info.tongue} (AI分析已完成)")
            else:
                lines.append(f"舌象: {info.tongue}")
        elif skip_tongue and info.has_tongue_analysis():
            lines.append(f"舌象: {info.tongue_analysis.get('tcm_description', '已采集')} (AI分析)")

        # 脉象信息处理
        if info.pulse:
            if skip_pulse and info.has_pulse_analysis():
                lines.append(f"脉象: {info.pulse} (AI分析已完成)")
            else:
                lines.append(f"脉象: {info.pulse}")
        elif skip_pulse and info.has_pulse_analysis():
            lines.append(f"脉象: {info.pulse_analysis.get('tcm_description', '已采集')} (AI分析)")

        return "\n".join(lines) if lines else "信息收集中..."

    def _fallback_response(self, completeness_score: float) -> Dict:
        """降级响应"""
        is_complete = completeness_score >= 0.7

        if is_complete:
            return {
                "response": "感谢您的详细描述,我已经收集到足够的信息。现在为您生成诊断分析。",
                "is_complete": True,
                "recommend_tongue_upload": False,
                "recommend_pulse_recording": False,
                "waiting_for_image": False,
                "waiting_for_pulse": False,
                "reason": "信息收集完成(降级模式)"
            }
        else:
            return {
                "response": "请继续详细描述您的症状,包括什么时候开始的,有什么特点?",
                "is_complete": False,
                "recommend_tongue_upload": False,
                "recommend_pulse_recording": False,
                "waiting_for_image": False,
                "waiting_for_pulse": False,
                "reason": "需要更多信息(降级模式)"
            }

    def generate_diagnosis(
            self,
            patient_info: "PatientInfo",
            conversation_history: List["ConversationTurn"],
            kg_evidence: Dict = None
    ) -> Dict:
        """
        生成综合诊断

        Args:
            patient_info: 患者信息
            conversation_history: 对话历史
            kg_evidence: 知识图谱证据

        Returns:
            诊断结果字典
        """
        if not self.client:
            return {"error": "LLM服务不可用"}

        # 构建知识图谱上下文
        kg_context = ""
        if kg_evidence:
            lines = []
            for symptom, diseases in kg_evidence.items():
                if diseases:
                    lines.append(f"症状[{symptom}] -> 相关疾病: {', '.join(diseases[:5])}")
            if lines:
                kg_context = f"知识图谱分析:\n{chr(10).join(lines)}\n\n"

        # 构建舌诊AI分析上下文
        tongue_ai_context = ""
        if patient_info.has_tongue_analysis():
            tongue_analysis = patient_info.tongue_analysis
            clinical = tongue_analysis.get("clinical_analysis", {})

            tongue_features = []
            for feat in tongue_analysis.get("detections", [])[:5]:
                tongue_features.append(
                    f"{feat['class_name_zh']}(置信度:{feat['confidence']:.2f})"
                )

            syndromes = clinical.get("possible_syndromes", [])
            syndrome_text = ", ".join([s["syndrome"] for s in syndromes[:3]])

            tongue_ai_context = f"""
    AI舌诊分析结果:
    - 检测特征: {', '.join(tongue_features)}
    - 中医描述: {tongue_analysis.get('tcm_description', '未知')}
    - 推测证型: {syndrome_text if syndrome_text else '待综合判断'}
    - 严重程度: {clinical.get('overall_severity', '未评估')}

    """

        # 构建脉诊AI分析上下文
        pulse_ai_context = ""
        if patient_info.has_pulse_analysis():
            pulse_analysis = patient_info.pulse_analysis
            clinical = pulse_analysis.get("clinical_analysis", {})

            pulse_features = {
                "位": pulse_analysis.get("pulse_position", ""),
                "率": pulse_analysis.get("pulse_rate", ""),
                "律": pulse_analysis.get("pulse_rhythm", ""),
                "力": pulse_analysis.get("pulse_strength", ""),
                "形": pulse_analysis.get("pulse_shape", "")
            }

            syndromes = clinical.get("possible_syndromes", [])
            syndrome_text = ", ".join(syndromes[:3])

            pulse_ai_context = f"""
    AI脉诊分析结果:
    - 脉象类型: {pulse_analysis.get('pulse_type', '未知')}
    - 脉象特征: 位{pulse_features['位']}、率{pulse_features['率']}、力{pulse_features['力']}、形{pulse_features['形']}
    - 中医描述: {pulse_analysis.get('tcm_description', '未知')}
    - 推测证型: {syndrome_text if syndrome_text else '待综合判断'}
    - 严重程度: {clinical.get('severity', '未评估')}
    - 心率: {pulse_analysis.get('metrics', {}).get('heart_rate', 0):.1f} bpm

    """

        patient_summary = self._build_detailed_summary(patient_info)
        conversation_text = self._format_conversation(conversation_history)

        prompt = f"""你是资深中医专家,请基于完整问诊信息提供专业的中医诊断分析。

    {kg_context}{tongue_ai_context}{pulse_ai_context}=== 患者信息 ===
    {patient_summary}

    === 问诊对话 ===
    {conversation_text}

    请以JSON格式提供诊断:
    {{
        "syndrome_analysis": "中医证候分析(主要证型及辨证依据，结合AI舌诊和脉诊结果)",
        "pathogenesis": "病机分析(发病原因和病理机制)",
        "treatment_principle": "治疗原则建议",
        "lifestyle_advice": "生活调理指导(饮食起居、情志调节)",
        "further_examination": "建议进一步检查或就医指导",
        "prognosis": "预后评估",
        "cautions": "注意事项"
    }}

    要求:
    1. 严格基于中医理论进行分析，充分参考AI舌诊和脉诊分析结果
    2. 体现整体观念和辨证论治
    3. 保持专业谨慎,强调面诊重要性
    4. 不开具具体药方,只提供治疗原则
    5. 建议患者到正规中医医院就诊

    只返回JSON,不要其他内容。"""

        try:
            response = self.client.chat.completions.create(
                model=self.config["model"],
                messages=[
                    {"role": "system", "content": "你是资深中医专家,擅长辨证论治和综合诊断。"},
                    {"role": "user", "content": prompt}
                ],
                temperature=0.2,
                max_tokens=self.config["max_tokens"]
            )

            content = response.choices[0].message.content.strip()

            # 清理代码块标记
            if content.startswith("```json"):
                content = content[7:-3].strip()
            elif content.startswith("```"):
                content = content[3:-3].strip()

            return json.loads(content)

        except Exception as e:
            logger.error(f"生成诊断失败: {e}")
            return {"error": f"诊断生成失败: {e}"}

    def _build_detailed_summary(self, info: "PatientInfo") -> str:
        """构建详细患者信息"""
        parts = []

        # 基本症状
        if info.chief_complaint or info.current_symptoms:
            basic = []
            if info.chief_complaint:
                basic.append(f"主诉: {info.chief_complaint}")
            if info.current_symptoms:
                basic.append(f"症状: {', '.join(info.current_symptoms)}")
            if info.duration:
                basic.append(f"病程: {info.duration}")
            if info.severity:
                basic.append(f"严重程度: {info.severity}")
            parts.append("【基本症状】\n" + "\n".join(basic))

        # 中医四诊
        tcm = []
        if info.tongue:
            tcm.append(f"舌象: {info.tongue}")
            if info.has_tongue_analysis():
                tcm.append("  (备注: 基于AI舌诊图像分析)")
        if info.pulse:
            tcm.append(f"脉象: {info.pulse}")
            if info.has_pulse_analysis():
                tcm.append("  (备注: 基于AI脉诊设备分析)")
        if info.complexion:
            tcm.append(f"面色: {info.complexion}")
        if info.spirit:
            tcm.append(f"神态: {info.spirit}")
        if tcm:
            parts.append("【中医四诊】\n" + "\n".join(tcm))

        # 生活状况
        lifestyle = []
        if info.sleep:
            lifestyle.append(f"睡眠: {info.sleep}")
        if info.appetite:
            lifestyle.append(f"食欲: {info.appetite}")
        if info.stool:
            lifestyle.append(f"大便: {info.stool}")
        if info.urine:
            lifestyle.append(f"小便: {info.urine}")
        if info.emotion:
            lifestyle.append(f"情志: {info.emotion}")
        if lifestyle:
            parts.append("【生活状况】\n" + "\n".join(lifestyle))

        # 病史
        history = []
        if info.medical_history:
            history.append(f"既往史: {info.medical_history}")
        if info.current_medications:
            history.append(f"用药史: {info.current_medications}")
        if info.family_history:
            history.append(f"家族史: {info.family_history}")
        if history:
            parts.append("【病史信息】\n" + "\n".join(history))

        return "\n\n".join(parts) if parts else "信息收集不完整"

    def _format_conversation(self, history: List["ConversationTurn"]) -> str:
        """格式化对话历史"""
        lines = []
        for i, turn in enumerate(history[-10:], 1):
            if turn.speaker == "system":
                continue
            speaker = "医生" if turn.speaker == "doctor" else "患者"
            lines.append(f"{i}. {speaker}: {turn.message}")
        return "\n".join(lines)