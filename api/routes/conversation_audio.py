"""
音频对话路由 (v2 API) - 支持智能舌诊推荐
"""
import os
import time
import json
import base64
from pathlib import Path
from flask import Blueprint, request, jsonify, Response
from datetime import datetime
from werkzeug.utils import secure_filename

from utils.logger import setup_logger

logger = setup_logger(__name__)

ALLOWED_EXTENSIONS = {"wav", "mp3", "ogg", "flac", "m4a", "webm"}


def allowed_file(filename: str) -> bool:
    """检查文件扩展名"""
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


def create_blueprint(services: dict) -> Blueprint:
    """创建音频对话路由"""

    bp = Blueprint("conversation_audio", __name__, url_prefix="/api/v2/conversation")

    conversation_manager = services["conversation_manager"]
    diagnosis_engine = services["diagnosis_engine"]
    speech_service = services["speech_service"]

    @bp.route("/start", methods=["POST"])
    def start_conversation():
        """开始新对话 - 接收音频"""
        try:
            audio_file = request.files.get("audio")
            initial_complaint = ""

            # 处理音频输入
            if audio_file and allowed_file(audio_file.filename):
                filename = secure_filename(audio_file.filename)

                # 使用pathlib处理路径
                temp_dir = Path(os.getenv("TEMP", os.getenv("TMP", "/tmp")))
                temp_path = temp_dir / f"upload_{int(time.time())}_{filename}"

                audio_file.save(str(temp_path))

                logger.info(f"📦 收到音频文件: {temp_path.stat().st_size} bytes")

                # 语音转文字
                asr_result = speech_service.transcribe(str(temp_path))
                speech_service.cleanup_file(str(temp_path))

                if not asr_result["success"]:
                    return jsonify({
                        "success": False,
                        "error": f"语音识别失败: {asr_result.get('error')}"
                    }), 500

                initial_complaint = asr_result["text"]
                logger.info(f"✅ 识别结果: {initial_complaint}")
            else:
                # 文字输入
                data = request.get_json() or {}
                initial_complaint = data.get("initial_complaint", "").strip()

            # 开始对话
            patient_id, doctor_opening = conversation_manager.start_conversation(
                initial_complaint
            )

            logger.info(f"🩺 对话开始 - 患者ID: {patient_id}")

            # TTS合成
            tts_result = speech_service.synthesize(doctor_opening)

            if not tts_result["success"]:
                return jsonify({
                    "success": False,
                    "error": f"语音合成失败: {tts_result.get('error')}"
                }), 500

            audio_path = tts_result["audio_path"]

            # 准备响应数据
            response_data = {
                "success": True,
                "patient_id": patient_id,
                "patient_input_text": initial_complaint,
                "doctor_response_text": doctor_opening,
                "audio_duration": tts_result["duration"],
                "audio_size": tts_result["file_size"],
                "waiting_for_tongue_image": False,
                "tongue_analysis_completed": False,
                "has_pending_question": False,
                "timestamp": datetime.now().isoformat()
            }

            # 读取音频数据
            with open(audio_path, "rb") as f:
                audio_data = f.read()

            # Base64编码响应数据
            response_data_json = json.dumps(response_data, ensure_ascii=False)
            response_data_base64 = base64.b64encode(
                response_data_json.encode("utf-8")
            ).decode("ascii")

            # 创建响应
            response = Response(audio_data, mimetype="audio/wav")
            response.headers["Content-Disposition"] = f"attachment; filename=response_{patient_id}.wav"
            response.headers["X-Response-Data"] = response_data_base64
            response.headers["Access-Control-Expose-Headers"] = "X-Response-Data, Content-Disposition"

            logger.info(f"📤 发送音频响应: {len(audio_data)} bytes")

            return response

        except Exception as e:
            logger.error(f"开始对话失败: {e}", exc_info=True)
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/process", methods=["POST"])
    def process_patient_response():
        """处理患者回复 - 接收音频"""
        try:
            patient_id = request.form.get("patient_id")
            if not patient_id:
                return jsonify({
                    "success": False,
                    "error": "患者ID缺失"
                }), 400

            audio_file = request.files.get("audio")
            if not audio_file or not allowed_file(audio_file.filename):
                return jsonify({
                    "success": False,
                    "error": "无效的音频文件"
                }), 400

            # 保存并处理音频
            filename = secure_filename(audio_file.filename)

            # 使用pathlib处理路径
            temp_dir = Path(os.getenv("TEMP", os.getenv("TMP", "/tmp")))
            temp_path = temp_dir / f"upload_{int(time.time())}_{filename}"

            audio_file.save(str(temp_path))

            # 语音转文字
            asr_result = speech_service.transcribe(str(temp_path))
            speech_service.cleanup_file(str(temp_path))

            if not asr_result["success"]:
                return jsonify({
                    "success": False,
                    "error": f"语音识别失败: {asr_result.get('error')}"
                }), 500

            patient_input = asr_result["text"]
            logger.info(f"✅ 患者输入: {patient_input}")

            # 处理回复
            doctor_response, is_complete = conversation_manager.process_response(
                patient_id, patient_input
            )

            completeness_score = conversation_manager.calculate_completeness(patient_id)

            # 获取会话状态
            session = conversation_manager.get_session(patient_id)

            # TTS合成
            tts_result = speech_service.synthesize(doctor_response)

            if not tts_result["success"]:
                return jsonify({
                    "success": False,
                    "error": f"语音合成失败: {tts_result.get('error')}"
                }), 500

            audio_path = tts_result["audio_path"]

            # 准备响应数据
            response_data = {
                "success": True,
                "patient_input_text": patient_input,
                "doctor_response_text": doctor_response,
                "is_complete": is_complete,
                "completeness_score": completeness_score,
                "waiting_for_tongue_image": session.waiting_for_tongue_image,
                "tongue_analysis_completed": session.tongue_analysis_completed,
                "has_pending_question": session.has_pending_question(),
                "audio_duration": tts_result["duration"],
                "audio_size": tts_result["file_size"],
                "timestamp": datetime.now().isoformat()
            }

            # 读取音频数据
            with open(audio_path, "rb") as f:
                audio_data = f.read()

            # Base64编码响应数据
            response_data_json = json.dumps(response_data, ensure_ascii=False)
            response_data_base64 = base64.b64encode(
                response_data_json.encode("utf-8")
            ).decode("ascii")

            # 创建响应
            response = Response(audio_data, mimetype="audio/wav")
            response.headers[
                "Content-Disposition"] = f"attachment; filename=response_{patient_id}_{int(time.time())}.wav"
            response.headers["X-Response-Data"] = response_data_base64
            response.headers["Access-Control-Expose-Headers"] = "X-Response-Data, Content-Disposition"

            logger.info(f"📤 发送音频响应: {len(audio_data)} bytes")

            return response

        except ValueError as e:
            return jsonify({
                "success": False,
                "error": str(e)
            }), 404

        except Exception as e:
            logger.error(f"处理失败: {e}", exc_info=True)
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/continue-after-tongue", methods=["POST"])
    def continue_after_tongue_upload():
        """
        舌诊照片上传后继续音频问诊（新接口）

        用于音频对话场景：当用户上传舌诊照片后，调用此接口获取语音形式的下一个问题

        请求:
            - patient_id: 患者ID

        响应:
            - 音频文件（医生的下一个问题）
            - X-Response-Data header 包含文字内容和状态
        """
        try:
            data = request.get_json()
            if not data:
                return jsonify({
                    "success": False,
                    "error": "请求数据为空"
                }), 400

            patient_id = data.get("patient_id")
            if not patient_id:
                return jsonify({
                    "success": False,
                    "error": "患者ID缺失"
                }), 400

            # 获取舌诊后的下一个问题
            doctor_response, is_complete = conversation_manager.continue_after_tongue_upload(
                patient_id
            )

            completeness_score = conversation_manager.calculate_completeness(patient_id)

            # 获取会话状态
            session = conversation_manager.get_session(patient_id)

            logger.info(f"📄 舌诊后继续问诊 - 患者ID: {patient_id}")

            # TTS合成
            tts_result = speech_service.synthesize(doctor_response)

            if not tts_result["success"]:
                return jsonify({
                    "success": False,
                    "error": f"语音合成失败: {tts_result.get('error')}"
                }), 500

            audio_path = tts_result["audio_path"]

            # 准备响应数据
            response_data = {
                "success": True,
                "doctor_response_text": doctor_response,
                "is_complete": is_complete,
                "completeness_score": completeness_score,
                "waiting_for_tongue_image": session.waiting_for_tongue_image,
                "tongue_analysis_completed": session.tongue_analysis_completed,
                "has_pending_question": session.has_pending_question(),
                "audio_duration": tts_result["duration"],
                "audio_size": tts_result["file_size"],
                "timestamp": datetime.now().isoformat()
            }

            # 读取音频数据
            with open(audio_path, "rb") as f:
                audio_data = f.read()

            # Base64编码响应数据
            response_data_json = json.dumps(response_data, ensure_ascii=False)
            response_data_base64 = base64.b64encode(
                response_data_json.encode("utf-8")
            ).decode("ascii")

            # 创建响应
            response = Response(audio_data, mimetype="audio/wav")
            response.headers[
                "Content-Disposition"] = f"attachment; filename=continue_{patient_id}_{int(time.time())}.wav"
            response.headers["X-Response-Data"] = response_data_base64
            response.headers["Access-Control-Expose-Headers"] = "X-Response-Data, Content-Disposition"

            logger.info(f"📤 发送音频响应: {len(audio_data)} bytes")

            return response

        except ValueError as e:
            return jsonify({
                "success": False,
                "error": str(e)
            }), 404

        except Exception as e:
            logger.error(f"继续问诊失败: {e}", exc_info=True)
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/diagnosis", methods=["GET"])
    def get_diagnosis():
        """获取诊断结果 - 返回音频"""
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

            # 格式化诊断报告
            diagnosis_text = diagnosis_engine.format_diagnosis_text(diagnosis)

            logger.info(f"🔬 生成诊断报告: {diagnosis_text[:100]}...")

            # TTS合成
            tts_result = speech_service.synthesize(diagnosis_text)

            if not tts_result["success"]:
                return jsonify({
                    "success": False,
                    "error": f"语音合成失败: {tts_result.get('error')}"
                }), 500

            audio_path = tts_result["audio_path"]

            # 准备响应数据
            response_data = {
                "success": True,
                "diagnosis": diagnosis.to_dict(),
                "diagnosis_text": diagnosis_text,
                "patient_info": session.patient_info.to_dict(),
                "completeness_score": completeness_score,
                "audio_duration": tts_result["duration"],
                "audio_size": tts_result["file_size"],
                "timestamp": datetime.now().isoformat()
            }

            # 读取音频数据
            with open(audio_path, "rb") as f:
                audio_data = f.read()

            # Base64编码响应数据
            response_data_json = json.dumps(response_data, ensure_ascii=False)
            response_data_base64 = base64.b64encode(
                response_data_json.encode("utf-8")
            ).decode("ascii")

            # 创建响应
            response = Response(audio_data, mimetype="audio/wav")
            response.headers["Content-Disposition"] = f"attachment; filename=diagnosis_{patient_id}.wav"
            response.headers["X-Response-Data"] = response_data_base64
            response.headers["Access-Control-Expose-Headers"] = "X-Response-Data, Content-Disposition"

            logger.info(f"📤 发送诊断报告音频: {len(audio_data)} bytes")

            return response

        except ValueError as e:
            return jsonify({
                "success": False,
                "error": str(e)
            }), 404

        except Exception as e:
            logger.error(f"获取诊断失败: {e}", exc_info=True)
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    return bp