"""
Flask应用工厂 - 创建和配置Flask应用
"""
from flask import Flask, jsonify
from flask_cors import CORS

from config.settings import Settings
from services.llm_service import LLMService
from services.speech_service import SpeechService
from services.knowledge_service import KnowledgeService
from services.tongue_service import TongueService
from services.pulse_service import PulseService
from api.routes import health, conversation_text, conversation_audio, tongue_diagnosis, pulse_diagnosis
from utils.logger import setup_logger

logger = setup_logger(__name__)


def create_app(settings: Settings) -> Flask:
    """
    创建Flask应用

    Args:
        settings: 配置对象

    Returns:
        Flask应用实例
    """
    # 创建Flask实例
    app = Flask(__name__)

    # 配置
    app.config["MAX_CONTENT_LENGTH"] = 100 * 1024 * 1024  # 100MB
    app.config["JSON_AS_ASCII"] = False
    app.config["JSON_SORT_KEYS"] = False

    # CORS
    if settings.cors_enabled:
        CORS(app, origins=settings.cors_origins)
        logger.info("✅ CORS已启用")

    # 初始化服务
    logger.info("🔧 初始化服务组件...")

    # LLM服务
    llm_service = LLMService(settings.get_llm_config())
    if not llm_service.client:
        logger.error("❌ LLM服务初始化失败")
        raise RuntimeError("LLM服务不可用")

    # 语音服务
    speech_service = SpeechService(settings.get_speech_config())

    # 舌诊服务（可选）
    tongue_service = None
    tongue_config = settings.get_tongue_config()
    if tongue_config:
        tongue_service = TongueService(tongue_config)
        if tongue_service.is_available():
            logger.info("✅ 舌诊服务已启用")
        else:
            logger.warning("⚠️  舌诊服务不可用")
    else:
        logger.info("ℹ️  舌诊服务未启用")

    # 脉诊服务（可选）
    pulse_service = None
    pulse_config = settings.get_pulse_config()
    if pulse_config:
        pulse_service = PulseService(pulse_config)
        if pulse_service.is_available():
            logger.info("✅ 脉诊服务已启用")
        else:
            logger.warning("⚠️  脉诊服务不可用")
    else:
        logger.info("ℹ️  脉诊服务未启用")

    # 知识图谱服务（可选）
    knowledge_service = None
    neo4j_config = settings.get_neo4j_config()
    if neo4j_config:
        knowledge_service = KnowledgeService(neo4j_config)

    # 延迟导入避免循环依赖
    from core.conversation import ConversationManager
    from core.diagnosis import DiagnosisEngine

    # 对话管理器
    conversation_manager = ConversationManager(
        llm_service,
        settings.completeness_threshold
    )

    # 诊断引擎
    diagnosis_engine = DiagnosisEngine(llm_service, knowledge_service)

    # 将服务注入到app.config
    app.config["SERVICES"] = {
        "settings": settings,
        "llm_service": llm_service,
        "speech_service": speech_service,
        "tongue_service": tongue_service,
        "pulse_service": pulse_service,
        "knowledge_service": knowledge_service,
        "conversation_manager": conversation_manager,
        "diagnosis_engine": diagnosis_engine
    }

    # 注册路由
    _register_routes(app)

    # 错误处理
    _register_error_handlers(app)

    logger.info("✅ Flask应用创建完成")

    return app


def _register_routes(app: Flask):
    """注册路由"""
    logger.info("📝 注册API路由...")

    services = app.config["SERVICES"]

    # 健康检查
    health_bp = health.create_blueprint(services)
    app.register_blueprint(health_bp)

    # 文字对话API (v1)
    text_bp = conversation_text.create_blueprint(services)
    app.register_blueprint(text_bp)

    # 音频对话API (v2)
    audio_bp = conversation_audio.create_blueprint(services)
    app.register_blueprint(audio_bp)

    # 舌诊API（如果可用）
    if services["tongue_service"] and services["tongue_service"].is_available():
        tongue_bp = tongue_diagnosis.create_blueprint(services)
        app.register_blueprint(tongue_bp)
        logger.info("✅ 舌诊API已注册")

    # 脉诊API（如果可用）
    if services["pulse_service"] and services["pulse_service"].is_available():
        pulse_bp = pulse_diagnosis.create_blueprint(services)
        app.register_blueprint(pulse_bp)
        logger.info("✅ 脉诊API已注册")

    # 根路径
    @app.route("/")
    def index():
        endpoints = {
            "health": "/api/health",
            "status": "/api/status",
            "text_api": {
                "start": "/api/conversation/start",
                "process": "/api/conversation/process",
                "diagnosis": "/api/conversation/diagnosis"
            },
            "audio_api": {
                "start": "/api/v2/conversation/start",
                "process": "/api/v2/conversation/process",
                "diagnosis": "/api/v2/conversation/diagnosis"
            }
        }

        # 如果舌诊服务可用，添加舌诊端点
        if services["tongue_service"] and services["tongue_service"].is_available():
            endpoints["tongue_api"] = {
                "analyze": "/api/tongue/analyze",
                "quick_analyze": "/api/tongue/quick-analyze",
                "status": "/api/tongue/status"
            }

        # 如果脉诊服务可用，添加脉诊端点
        if services["pulse_service"] and services["pulse_service"].is_available():
            endpoints["pulse_api"] = {
                "device_connect": "/api/pulse/device/connect",
                "device_disconnect": "/api/pulse/device/disconnect",
                "recording_start": "/api/pulse/recording/start",
                "recording_stop": "/api/pulse/recording/stop",
                "recording_status": "/api/pulse/recording/status",
                "analyze": "/api/pulse/analyze",
                "quick_analyze": "/api/pulse/quick-analyze",
                "waveform": "/api/pulse/waveform/<recording_id>",
                "status": "/api/pulse/status"
            }

        return {
            "name": "TCM Voice Diagnosis Server",
            "version": "3.2",
            "status": "running",
            "features": {
                "llm": True,
                "speech": True,
                "tongue_diagnosis": services["tongue_service"] is not None and
                                   services["tongue_service"].is_available(),
                "pulse_diagnosis": services["pulse_service"] is not None and
                                  services["pulse_service"].is_available(),
                "knowledge_graph": services["knowledge_service"] is not None and
                                  services["knowledge_service"].is_available()
            },
            "endpoints": endpoints
        }

    logger.info("✅ 路由注册完成")


def _register_error_handlers(app: Flask):
    """注册错误处理器"""

    @app.errorhandler(404)
    def not_found(error):
        return jsonify({
            "success": False,
            "error": "API接口不存在"
        }), 404

    @app.errorhandler(500)
    def internal_error(error):
        logger.error(f"服务器内部错误: {error}")
        return jsonify({
            "success": False,
            "error": "服务器内部错误"
        }), 500

    @app.errorhandler(413)
    def request_too_large(error):
        return jsonify({
            "success": False,
            "error": "请求数据过大，超过100MB限制"
        }), 413