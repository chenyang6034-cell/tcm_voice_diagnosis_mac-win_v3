"""
文字对话路由 (v1 API)
"""
from flask import Blueprint, request, jsonify
from datetime import datetime

from utils.logger import setup_logger

logger = setup_logger(__name__)


def create_blueprint(services: dict) -> Blueprint:
    """创建文字对话路由"""

    bp = Blueprint("conversation_text", __name__, url_prefix="/api/conversation")

    conversation_manager = services["conversation_manager"]
    diagnosis_engine = services["diagnosis_engine"]

    @bp.route("/start", methods=["POST"])
    def start_conversation():
        """开始新对话"""
        try:
            data = request.get_json() or {}
            initial_complaint = data.get("initial_complaint", "").strip()

            patient_id, doctor_opening = conversation_manager.start_conversation(
                initial_complaint
            )

            return jsonify({
                "success": True,
                "patient_id": patient_id,
                "doctor_response": doctor_opening,
                "waiting_for_tongue_image": False,
                "tongue_analysis_completed": False,
                "has_pending_question": False,
                "timestamp": datetime.now().isoformat()
            })

        except Exception as e:
            logger.error(f"开始对话失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/process", methods=["POST"])
    def process_patient_response():
        """处理患者回复"""
        try:
            data = request.get_json()
            if not data:
                return jsonify({
                    "success": False,
                    "error": "请求数据为空"
                }), 400

            patient_id = data.get("patient_id")
            patient_input = data.get("patient_input", "").strip()

            if not patient_id or not patient_input:
                return jsonify({
                    "success": False,
                    "error": "患者ID或输入为空"
                }), 400

            doctor_response, is_complete = conversation_manager.process_response(
                patient_id, patient_input
            )

            completeness_score = conversation_manager.calculate_completeness(patient_id)

            # 获取会话状态
            session = conversation_manager.get_session(patient_id)

            return jsonify({
                "success": True,
                "doctor_response": doctor_response,
                "is_complete": is_complete,
                "completeness_score": completeness_score,
                "waiting_for_tongue_image": session.waiting_for_tongue_image,
                "tongue_analysis_completed": session.tongue_analysis_completed,
                "has_pending_question": session.has_pending_question(),
                "timestamp": datetime.now().isoformat()
            })

        except ValueError as e:
            return jsonify({
                "success": False,
                "error": str(e)
            }), 404

        except Exception as e:
            logger.error(f"处理失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/diagnosis", methods=["GET"])
    def get_diagnosis():
        """获取诊断结果"""
        try:
            patient_id = request.args.get("patient_id")

            if not patient_id:
                return jsonify({
                    "success": False,
                    "error": "患者ID缺失"
                }), 400

            session = conversation_manager.get_session(patient_id)
            diagnosis = diagnosis_engine.generate_diagnosis(session)
            completeness_score = conversation_manager.calculate_completeness(patient_id)

            return jsonify({
                "success": True,
                "diagnosis": diagnosis.to_dict(),
                "patient_info": session.patient_info.to_dict(),
                "completeness_score": completeness_score,
                "timestamp": datetime.now().isoformat()
            })

        except ValueError as e:
            return jsonify({
                "success": False,
                "error": str(e)
            }), 404

        except Exception as e:
            logger.error(f"获取诊断失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/sessions", methods=["GET"])
    def list_sessions():
        """列出活跃会话"""
        try:
            sessions = conversation_manager.list_sessions()

            return jsonify({
                "success": True,
                "session_count": len(sessions),
                "sessions": sessions,
                "timestamp": datetime.now().isoformat()
            })

        except Exception as e:
            logger.error(f"获取会话列表失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/delete/<patient_id>", methods=["DELETE"])
    def delete_session(patient_id: str):
        """删除会话"""
        try:
            conversation_manager.delete_session(patient_id)

            return jsonify({
                "success": True,
                "message": f"会话 {patient_id} 已删除"
            })

        except Exception as e:
            logger.error(f"删除会话失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    return bp