"""
舌诊API路由 - 处理舌诊图像上传和分析（仅支持问诊中上传）
"""
import os
import time
import json
import base64
from pathlib import Path
from flask import Blueprint, request, jsonify, send_file, Response
from werkzeug.utils import secure_filename
from datetime import datetime

from utils.logger import setup_logger

logger = setup_logger(__name__)

ALLOWED_IMAGE_EXTENSIONS = {"jpg", "jpeg", "png", "bmp"}


def allowed_image_file(filename: str) -> bool:
    """检查图像文件扩展名"""
    return "." in filename and \
        filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXTENSIONS


def create_blueprint(services: dict) -> Blueprint:
    """创建舌诊路由"""

    bp = Blueprint("tongue_diagnosis", __name__, url_prefix="/api/tongue")

    tongue_service = services["tongue_service"]
    conversation_manager = services.get("conversation_manager")
    speech_service = services.get("speech_service")

    @bp.route("/analyze", methods=["POST"])
    def analyze_tongue():
        """
        分析舌诊图像（问诊过程中上传）

        请求:
            - 文件上传: image (multipart/form-data)
            - 必需: patient_id (关联到对话会话)
            - 可选: draw_detections (是否返回标注图像)
            - 可选: response_format (json/audio, 默认audio如果语音服务可用)

        响应:
            - response_format=json: JSON格式
            - response_format=audio: 音频文件 + X-Response-Data header
        """
        try:
            logger.info("=" * 60)
            logger.info("📸 收到舌诊分析请求")

            # 检查服务可用性
            if not tongue_service.is_available():
                logger.error("❌ 舌诊服务不可用")
                return jsonify({
                    "success": False,
                    "error": "舌诊服务不可用"
                }), 503

            # 获取patient_id（必需）
            patient_id = request.form.get("patient_id")
            logger.info(f"📋 患者ID: {patient_id}")

            if not patient_id:
                logger.error("❌ 缺少patient_id参数")
                return jsonify({
                    "success": False,
                    "error": "缺少patient_id参数，无法关联到对话会话"
                }), 400

            # 验证会话存在
            if not conversation_manager:
                logger.error("❌ 对话管理器不可用")
                return jsonify({
                    "success": False,
                    "error": "对话管理器不可用"
                }), 503

            try:
                session = conversation_manager.get_session(patient_id)
                logger.info(f"✅ 找到患者会话: {patient_id}")
            except ValueError:
                logger.error(f"❌ 患者会话不存在: {patient_id}")
                return jsonify({
                    "success": False,
                    "error": f"患者会话不存在: {patient_id}"
                }), 404

            # 获取上传的图像
            if "image" not in request.files:
                logger.error("❌ 未上传图像文件")
                return jsonify({
                    "success": False,
                    "error": "未上传图像文件"
                }), 400

            image_file = request.files["image"]

            if image_file.filename == "":
                logger.error("❌ 文件名为空")
                return jsonify({
                    "success": False,
                    "error": "文件名为空"
                }), 400

            if not allowed_image_file(image_file.filename):
                logger.error(f"❌ 不支持的图像格式: {image_file.filename}")
                return jsonify({
                    "success": False,
                    "error": f"不支持的图像格式，请上传: {', '.join(ALLOWED_IMAGE_EXTENSIONS)}"
                }), 400

            # 保存上传的图像
            filename = secure_filename(image_file.filename)
            timestamp = int(time.time() * 1000)

            # 使用pathlib处理路径
            temp_dir = Path(os.getenv("TEMP", os.getenv("TMP", "/tmp")))
            temp_path = temp_dir / f"tongue_{timestamp}_{filename}"

            image_file.save(str(temp_path))
            logger.info(f"💾 图像已保存: {temp_path.stat().st_size} bytes")

            # 执行舌诊分析
            logger.info("🔍 开始舌诊分析...")
            analysis_result = tongue_service.analyze_tongue(str(temp_path))

            if not analysis_result["success"]:
                logger.error(f"❌ 舌诊分析失败: {analysis_result.get('error')}")
                # 清理临时文件
                try:
                    temp_path.unlink()
                except:
                    pass

                return jsonify({
                    "success": False,
                    "error": analysis_result.get("error", "分析失败")
                }), 500

            logger.info(f"✅ 舌诊分析完成: {analysis_result['detection_count']} 个特征")

            # 将舌诊结果附加到会话
            attach_success = conversation_manager.attach_tongue_analysis(
                patient_id,
                analysis_result
            )

            if not attach_success:
                logger.warning(f"⚠️  舌诊结果关联到会话失败: {patient_id}")

            # 关键改进：舌诊完成后自动继续问诊
            logger.info("💬 生成舌诊后的下一个问题...")
            doctor_next_question = ""
            is_complete = False

            try:
                doctor_next_question, is_complete = conversation_manager.continue_after_tongue_upload(
                    patient_id
                )

                if session.has_pending_question():
                    logger.info(f"📋 复述待回复问题")
                else:
                    logger.info(f"🆕 生成新问题")

            except Exception as e:
                logger.error(f"❌ 生成下一个问题失败: {e}")
                doctor_next_question = (
                    "感谢您上传舌诊照片，我已完成分析。"
                    "接下来，请告诉我您的脉象如何？是浮、沉、滑、涩，还是其他类型？"
                )

            logger.info(f"🔍 医生回复: {doctor_next_question[:50]}...")

            # 获取请求参数
            draw_detections = request.form.get("draw_detections", "false").lower() == "true"

            # 🔍 关键：检查response_format参数
            response_format = request.form.get("response_format", "").lower()
            logger.info(f"🔍 前端请求的response_format: '{response_format}'")

            # 智能判断响应格式
            if not response_format:
                # 未指定格式，检查语音服务是否可用
                if speech_service:
                    logger.info("🎵 语音服务可用，默认使用音频格式")
                    response_format = "audio"
                else:
                    logger.info("🔍 语音服务不可用，使用JSON格式")
                    response_format = "json"
            else:
                logger.info(f"🔍 使用前端指定的格式: {response_format}")

            # 准备响应数据
            response_data = {
                "success": True,
                "analysis": {
                    "detections": analysis_result["detections"],
                    "features": analysis_result["features"],
                    "summary": analysis_result["summary"],
                    "tcm_description": analysis_result["tcm_description"],
                    "clinical_analysis": analysis_result["clinical_analysis"],
                    "detection_count": analysis_result["detection_count"],
                    "confidence_threshold": analysis_result["confidence_threshold"]
                },
                "patient_id": patient_id,
                "doctor_next_question": doctor_next_question,
                "is_complete": is_complete,
                "has_pending_question": session.has_pending_question(),
                "completeness_score": conversation_manager.calculate_completeness(patient_id),
                "timestamp": datetime.now().isoformat()
            }

            # 如果需要返回标注图像
            if draw_detections and analysis_result["detections"]:
                annotated_path = temp_dir / f"annotated_{timestamp}.jpg"

                draw_result = tongue_service.draw_detections(
                    str(temp_path),
                    analysis_result["detections"],
                    str(annotated_path)
                )

                if draw_result["success"]:
                    response_data["annotated_image_available"] = True
                    response_data["annotated_image_id"] = f"annotated_{timestamp}"

            # 清理原始临时文件
            try:
                temp_path.unlink()
            except:
                pass

            # 🔥 根据响应格式返回不同类型的数据
            if response_format == "audio" and speech_service:
                logger.info("🎤 开始生成音频响应...")
                # 返回音频响应（和其他音频接口保持一致）
                try:
                    # TTS合成
                    logger.info(f"🔊 TTS合成文本: {doctor_next_question[:100]}...")
                    tts_result = speech_service.synthesize(doctor_next_question)

                    if not tts_result["success"]:
                        # TTS失败，降级为JSON响应
                        logger.warning(f"⚠️  TTS合成失败，降级为JSON响应: {tts_result.get('error')}")
                        return jsonify(response_data)

                    audio_path = tts_result["audio_path"]
                    logger.info(f"✅ TTS合成成功: {audio_path}, 时长: {tts_result['duration']}s")

                    # 添加音频信息到响应数据
                    response_data["audio_duration"] = tts_result["duration"]
                    response_data["audio_size"] = tts_result["file_size"]

                    # 读取音频数据
                    with open(audio_path, "rb") as f:
                        audio_data = f.read()

                    logger.info(f"📦 音频数据大小: {len(audio_data)} bytes")

                    # Base64编码响应数据
                    response_data_json = json.dumps(response_data, ensure_ascii=False)
                    response_data_base64 = base64.b64encode(
                        response_data_json.encode("utf-8")
                    ).decode("ascii")

                    # 创建音频响应
                    response = Response(audio_data, mimetype="audio/wav")
                    response.headers[
                        "Content-Disposition"
                    ] = f"attachment; filename=tongue_response_{patient_id}_{timestamp}.wav"
                    response.headers["X-Response-Data"] = response_data_base64
                    response.headers["Access-Control-Expose-Headers"] = "X-Response-Data, Content-Disposition"

                    logger.info(f"✅ 发送音频响应: {len(audio_data)} bytes")
                    logger.info("=" * 60)

                    return response

                except Exception as e:
                    logger.error(f"❌ 生成音频响应失败: {e}", exc_info=True)
                    # 降级为JSON响应
                    logger.info("⚠️  降级为JSON响应")
                    return jsonify(response_data)
            else:
                # 返回JSON响应
                logger.info("🔍 返回JSON响应")
                logger.info("=" * 60)
                return jsonify(response_data)

        except Exception as e:
            logger.error(f"❌ 舌诊分析失败: {e}", exc_info=True)
            logger.info("=" * 60)
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/annotated/<image_id>", methods=["GET"])
    def get_annotated_image(image_id: str):
        """获取标注后的舌诊图像"""
        try:
            # 使用pathlib处理路径
            temp_dir = Path(os.getenv("TEMP", os.getenv("TMP", "/tmp")))
            image_path = temp_dir / f"{image_id}.jpg"

            if not image_path.exists():
                return jsonify({
                    "success": False,
                    "error": "图像不存在或已过期"
                }), 404

            return send_file(
                str(image_path),
                mimetype="image/jpeg",
                as_attachment=False
            )

        except Exception as e:
            logger.error(f"获取标注图像失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/quick-analyze", methods=["POST"])
    def quick_analyze():
        """快速分析（不关联会话，仅返回分析结果）"""
        try:
            if not tongue_service.is_available():
                return jsonify({
                    "success": False,
                    "error": "舌诊服务不可用"
                }), 503

            if "image" not in request.files:
                return jsonify({
                    "success": False,
                    "error": "未上传图像文件"
                }), 400

            image_file = request.files["image"]

            if not allowed_image_file(image_file.filename):
                return jsonify({
                    "success": False,
                    "error": "不支持的图像格式"
                }), 400

            # 保存临时文件
            filename = secure_filename(image_file.filename)
            timestamp = int(time.time() * 1000)

            # 使用pathlib处理路径
            temp_dir = Path(os.getenv("TEMP", os.getenv("TMP", "/tmp")))
            temp_path = temp_dir / f"quick_{timestamp}_{filename}"

            image_file.save(str(temp_path))

            # 分析
            result = tongue_service.analyze_tongue(str(temp_path))

            # 清理
            try:
                temp_path.unlink()
            except:
                pass

            if not result["success"]:
                return jsonify({
                    "success": False,
                    "error": result.get("error", "分析失败")
                }), 500

            # 提取关键信息
            clinical = result.get("clinical_analysis", {})

            return jsonify({
                "success": True,
                "summary": result["summary"],
                "tcm_description": result["tcm_description"],
                "features": [
                    f["class_name_zh"]
                    for f in result["detections"]
                ],
                "syndromes": clinical.get("possible_syndromes", []),
                "severity": clinical.get("overall_severity", "未知"),
                "advice": clinical.get("health_advice", []),
                "detection_count": result["detection_count"],
                "timestamp": datetime.now().isoformat()
            })

        except Exception as e:
            logger.error(f"快速分析失败: {e}", exc_info=True)
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/status", methods=["GET"])
    def service_status():
        """检查舌诊服务状态"""
        is_available = tongue_service.is_available()

        return jsonify({
            "available": is_available,
            "model_loaded": tongue_service.model is not None,
            "service": "Tongue Diagnosis (YOLO11)"
        })

    return bp