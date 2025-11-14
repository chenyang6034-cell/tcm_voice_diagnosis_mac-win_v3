#!/usr/bin/env python3
"""
中医语音问诊系统 - 主程序入口
Version: 3.0
"""
import sys
from pathlib import Path

# 添加项目根目录到Python路径
sys.path.insert(0, str(Path(__file__).parent))

from config.settings import Settings
from api.app import create_app
from utils.logger import setup_logger

logger = setup_logger(__name__)


def main():
    """主程序入口"""
    try:
        # 加载配置
        settings = Settings()

        logger.info("=" * 60)
        logger.info("🏥 中医语音问诊系统 v3.0")
        logger.info("=" * 60)

        # 验证配置
        if not settings.validate():
            logger.error("❌ 配置验证失败")
            return 1

        # 创建应用
        app = create_app(settings)

        # 显示启动信息
        logger.info(f"🚀 服务器启动中...")
        logger.info(f"   地址: http://{settings.host}:{settings.port}")
        logger.info(f"   LLM: {settings.llm_model}")
        logger.info(f"   ASR: Whisper ({settings.whisper_model})")
        logger.info(f"   TTS: pyttsx3 (按需初始化)")
        logger.info(f"   知识图谱: {'启用' if settings.neo4j_enabled else '禁用'}")
        logger.info("-" * 60)
        logger.info("📝 API端点:")
        logger.info(f"   健康检查: GET  http://localhost:{settings.port}/api/health")
        logger.info(f"   文字对话: POST http://localhost:{settings.port}/api/conversation/start")
        logger.info(f"   音频对话: POST http://localhost:{settings.port}/api/v2/conversation/start")
        logger.info("-" * 60)
        logger.info("按 Ctrl+C 停止服务\n")

        # 运行服务器
        app.run(
            host=settings.host,
            port=settings.port,
            debug=settings.debug,
            threaded=True
        )

        return 0

    except KeyboardInterrupt:
        logger.info("\n⚠️  用户中断，服务器关闭")
        return 0

    except Exception as e:
        logger.error(f"❌ 启动失败: {e}", exc_info=True)
        return 1


if __name__ == "__main__":
    sys.exit(main())