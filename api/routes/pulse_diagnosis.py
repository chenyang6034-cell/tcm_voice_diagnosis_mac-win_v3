"""
脉诊API路由 - 处理脉诊设备连接、数据采集和分析（已修复音频响应）
"""
import json
import base64
from flask import Blueprint, request, jsonify, Response
from datetime import datetime

from utils.logger import setup_logger

logger = setup_logger(__name__)


def create_blueprint(services: dict) -> Blueprint:
    """创建脉诊路由"""

    bp = Blueprint("pulse_diagnosis", __name__, url_prefix="/api/pulse")

    pulse_service = services["pulse_service"]
    conversation_manager = services.get("conversation_manager")
    speech_service = services.get("speech_service")  # ✅ 添加语音服务

    @bp.route("/status", methods=["GET"])
    def service_status():
        """检查脉诊服务状态"""
        try:
            status = pulse_service.get_device_status()

            return jsonify({
                "success": True,
                **status
            })
        except Exception as e:
            logger.error(f"获取服务状态失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/device/connect", methods=["POST"])
    def connect_device():
        """连接脉诊设备"""
        try:
            result = pulse_service.connect_device()

            if result["success"]:
                return jsonify(result)
            else:
                return jsonify(result), 500

        except Exception as e:
            logger.error(f"连接设备失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/device/disconnect", methods=["POST"])
    def disconnect_device():
        """断开脉诊设备"""
        try:
            result = pulse_service.disconnect_device()

            if result["success"]:
                return jsonify(result)
            else:
                return jsonify(result), 500

        except Exception as e:
            logger.error(f"断开设备失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/recording/start", methods=["POST"])
    def start_recording():
        """
        开始脉诊录制

        请求体:
            - patient_id: 患者ID (必需)
            - duration: 录制时长(秒)，默认60秒
        """
        try:
            data = request.get_json() or {}
            patient_id = data.get("patient_id")

            if not patient_id:
                return jsonify({
                    "success": False,
                    "error": "缺少patient_id参数"
                }), 400

            duration = data.get("duration", 60)

            # 验证患者会话存在
            if conversation_manager:
                try:
                    conversation_manager.get_session(patient_id)
                except ValueError:
                    return jsonify({
                        "success": False,
                        "error": f"患者会话不存在: {patient_id}"
                    }), 404

            result = pulse_service.start_recording(patient_id, duration)

            if result["success"]:
                logger.info(f"🎙️ 开始脉诊录制 - 患者: {patient_id}")
                return jsonify(result)
            else:
                return jsonify(result), 500

        except Exception as e:
            logger.error(f"开始录制失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/recording/stop", methods=["POST"])
    def stop_recording():
        """停止脉诊录制"""
        try:
            result = pulse_service.stop_recording()

            if result["success"]:
                logger.info(f"⏹️ 停止脉诊录制 - ID: {result.get('recording_id')}")
                return jsonify(result)
            else:
                return jsonify(result), 500

        except Exception as e:
            logger.error(f"停止录制失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/recording/status", methods=["GET"])
    def recording_status():
        """获取当前录制状态"""
        try:
            status = pulse_service.get_recording_status()

            return jsonify({
                "success": True,
                **status,
                "timestamp": datetime.now().isoformat()
            })
        except Exception as e:
            logger.error(f"获取录制状态失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/analyze", methods=["POST"])
    def analyze_pulse():
        """
        分析脉诊数据（问诊过程中使用）- ✅ 修复版：支持音频响应

        请求体:
            - patient_id: 患者ID (必需)
            - recording_id: 录制ID (必需)
            - response_format: 响应格式 (可选: json/audio，默认audio)
        """
        try:
            logger.info("=" * 60)
            logger.info("📊 收到脉诊分析请求")

            data = request.get_json() or {}
            patient_id = data.get("patient_id")
            recording_id = data.get("recording_id")

            if not patient_id:
                return jsonify({
                    "success": False,
                    "error": "缺少patient_id参数"
                }), 400

            if not recording_id:
                return jsonify({
                    "success": False,
                    "error": "缺少recording_id参数"
                }), 400

            # 验证患者会话
            if not conversation_manager:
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

            # 分析脉诊数据
            logger.info(f"🔍 开始脉象分析: {recording_id}")
            analysis_result = pulse_service.analyze_pulse_data(recording_id)

            if not analysis_result.get("success"):
                logger.error(f"❌ 脉象分析失败: {analysis_result.get('error')}")
                return jsonify(analysis_result), 500

            logger.info(f"✅ 脉象分析完成: {analysis_result.get('pulse_type')}")

            # 将脉诊结果附加到会话
            attach_success = conversation_manager.attach_pulse_analysis(
                patient_id,
                analysis_result
            )

            if not attach_success:
                logger.warning(f"⚠️ 脉诊结果关联到会话失败: {patient_id}")

            # 生成脉诊后的下一个问题
            logger.info("💬 生成脉诊后的下一个问题...")
            doctor_next_question = ""
            is_complete = False

            try:
                doctor_next_question, is_complete = conversation_manager.continue_after_pulse_recording(
                    patient_id
                )

                if session.has_pending_question():
                    logger.info(f"📋 复述待回复问题")
                else:
                    logger.info(f"🆕 生成新问题")

            except Exception as e:
                logger.error(f"❌ 生成下一个问题失败: {e}")
                doctor_next_question = (
                    "感谢您完成脉诊，我已记录您的脉象信息。"
                    "接下来，请告诉我您最近的睡眠情况如何？"
                )

            logger.info(f"👨‍⚕️ 医生回复: {doctor_next_question[:50]}...")

            # ✅ 关键修复：检查response_format参数
            response_format = data.get("response_format", "").lower()
            logger.info(f"📝 前端请求的response_format: '{response_format}'")

            # 智能判断响应格式
            if not response_format:
                # 未指定格式，检查语音服务是否可用
                if speech_service:
                    logger.info("🎵 语音服务可用，默认使用音频格式")
                    response_format = "audio"
                else:
                    logger.info("📄 语音服务不可用，使用JSON格式")
                    response_format = "json"
            else:
                logger.info(f"📝 使用前端指定的格式: {response_format}")

            # 准备响应数据
            response_data = {
                "success": True,
                "analysis": analysis_result,
                "patient_id": patient_id,
                "recording_id": recording_id,
                "doctor_next_question": doctor_next_question,
                "is_complete": is_complete,
                "has_pending_question": session.has_pending_question(),
                "completeness_score": conversation_manager.calculate_completeness(patient_id),
                "timestamp": datetime.now().isoformat()
            }

            # ✅ 根据响应格式返回不同类型的数据
            if response_format == "audio" and speech_service:
                logger.info("🎤 开始生成音频响应...")
                # 返回音频响应（和其他音频接口保持一致）
                try:
                    # TTS合成
                    logger.info(f"📊 TTS合成文本: {doctor_next_question[:100]}...")
                    tts_result = speech_service.synthesize(doctor_next_question)

                    if not tts_result["success"]:
                        # TTS失败，降级为JSON响应
                        logger.warning(f"⚠️ TTS合成失败，降级为JSON响应: {tts_result.get('error')}")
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
                    ] = f"attachment; filename=pulse_response_{patient_id}_{recording_id}.wav"
                    response.headers["X-Response-Data"] = response_data_base64
                    response.headers["Access-Control-Expose-Headers"] = "X-Response-Data, Content-Disposition"

                    logger.info(f"✅ 发送音频响应: {len(audio_data)} bytes")
                    logger.info("=" * 60)

                    return response

                except Exception as e:
                    logger.error(f"❌ 生成音频响应失败: {e}", exc_info=True)
                    # 降级为JSON响应
                    logger.info("⚠️ 降级为JSON响应")
                    return jsonify(response_data)
            else:
                # 返回JSON响应
                logger.info("📄 返回JSON响应")
                logger.info("=" * 60)
                return jsonify(response_data)

        except Exception as e:
            logger.error(f"❌ 脉诊分析失败: {e}", exc_info=True)
            logger.info("=" * 60)
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/quick-analyze", methods=["POST"])
    def quick_analyze():
        """
        快速分析（不关联会话，仅返回分析结果）

        请求体:
            - recording_id: 录制ID
        """
        try:
            data = request.get_json() or {}
            recording_id = data.get("recording_id")

            if not recording_id:
                return jsonify({
                    "success": False,
                    "error": "缺少recording_id参数"
                }), 400

            analysis_result = pulse_service.analyze_pulse_data(recording_id)

            if not analysis_result.get("success"):
                return jsonify(analysis_result), 500

            # 提取关键信息
            clinical = analysis_result.get("clinical_analysis", {})

            return jsonify({
                "success": True,
                "pulse_type": analysis_result.get("pulse_type"),
                "tcm_description": analysis_result.get("tcm_description"),
                "syndromes": clinical.get("possible_syndromes", []),
                "severity": clinical.get("severity", "未知"),
                "advice": clinical.get("health_advice", []),
                "metrics": analysis_result.get("metrics", {}),
                "timestamp": datetime.now().isoformat()
            })

        except Exception as e:
            logger.error(f"快速分析失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/waveform/<recording_id>", methods=["GET"])
    def get_waveform(recording_id: str):
        """
        获取波形数据（用于前端绘图）

        查询参数:
            - start_time: 开始时间(秒)
            - end_time: 结束时间(秒)
        """
        try:
            start_time = request.args.get("start_time", type=float)
            end_time = request.args.get("end_time", type=float)

            result = pulse_service.get_waveform_data(
                recording_id,
                start_time,
                end_time
            )

            if result["success"]:
                return jsonify(result)
            else:
                return jsonify(result), 404

        except Exception as e:
            logger.error(f"获取波形数据失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/data/<recording_id>", methods=["GET"])
    def get_pulse_data(recording_id: str):
        """获取完整脉诊数据"""
        try:
            data = pulse_service.get_pulse_data(recording_id)

            if data:
                return jsonify({
                    "success": True,
                    "data": data
                })
            else:
                return jsonify({
                    "success": False,
                    "error": "录制记录不存在"
                }), 404

        except Exception as e:
            logger.error(f"获取脉诊数据失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/recordings", methods=["GET"])
    def list_recordings():
        """
        列出录制记录

        查询参数:
            - patient_id: 患者ID（可选，过滤特定患者）
        """
        try:
            patient_id = request.args.get("patient_id")
            recordings = pulse_service.list_recordings(patient_id)

            return jsonify({
                "success": True,
                "recordings": recordings,
                "count": len(recordings),
                "timestamp": datetime.now().isoformat()
            })
        except Exception as e:
            logger.error(f"获取录制列表失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/recordings/<recording_id>", methods=["DELETE"])
    def delete_recording(recording_id: str):
        """删除录制记录"""
        try:
            result = pulse_service.delete_recording(recording_id)

            if result["success"]:
                return jsonify(result)
            else:
                return jsonify(result), 404

        except Exception as e:
            logger.error(f"删除录制记录失败: {e}")
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    return bp