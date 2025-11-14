"""
健康检查路由
"""
from flask import Blueprint, jsonify
from datetime import datetime
import platform
import psutil


def create_blueprint(services: dict) -> Blueprint:
    """创建健康检查路由"""

    bp = Blueprint("health", __name__, url_prefix="/api")

    settings = services["settings"]
    llm_service = services["llm_service"]
    knowledge_service = services["knowledge_service"]

    @bp.route("/health", methods=["GET"])
    def health_check():
        """基础健康检查"""
        return jsonify({
            "status": "healthy",
            "message": "TCM Voice Diagnosis Server is running",
            "timestamp": datetime.now().isoformat(),
            "version": "3.0"
        })

    @bp.route("/status", methods=["GET"])
    def system_status():
        """系统详细状态"""
        try:
            # LLM状态
            llm_status = {
                "available": llm_service.client is not None,
                "type": "DeepSeek API",
                "model": settings.llm_model,
                "base_url": settings.llm_base_url
            }

            # 知识图谱状态
            kg_status = {
                "enabled": settings.neo4j_enabled,
                "available": knowledge_service.is_available() if knowledge_service else False
            }

            # 系统信息
            system_info = {
                "platform": platform.system(),
                "python_version": platform.python_version(),
                "cpu_count": psutil.cpu_count(),
                "cpu_percent": psutil.cpu_percent(interval=1),
                "memory_percent": psutil.virtual_memory().percent
            }

            return jsonify({
                "success": True,
                "llm_status": llm_status,
                "knowledge_graph_status": kg_status,
                "system_info": system_info,
                "timestamp": datetime.now().isoformat()
            })

        except Exception as e:
            return jsonify({
                "success": False,
                "error": str(e)
            }), 500

    @bp.route("/ping", methods=["GET"])
    def ping():
        """简单ping测试"""
        return jsonify({
            "message": "pong",
            "timestamp": datetime.now().isoformat()
        })

    return bp