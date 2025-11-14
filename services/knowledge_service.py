"""
知识图谱服务 - 处理Neo4j知识图谱查询
"""
from typing import Dict, List, Optional
from py2neo import Graph

from utils.logger import setup_logger

logger = setup_logger(__name__)


class KnowledgeService:
    """知识图谱服务类"""

    def __init__(self, config: Optional[dict] = None):
        """
        初始化知识图谱服务

        Args:
            config: Neo4j配置字典(可选)
        """
        self.graph = None

        if config:
            self._initialize_graph(config)

    def _initialize_graph(self, config: dict):
        """初始化Neo4j连接"""
        try:
            self.graph = Graph(
                config["uri"],
                auth=(config["user"], config["password"])
            )

            # 测试连接
            self.graph.run("RETURN 1")

            logger.info("✅ Neo4j知识图谱连接成功")

        except Exception as e:
            logger.warning(f"⚠️  Neo4j连接失败: {e}")
            self.graph = None

    def query_symptoms_to_diseases(self, symptoms: List[str]) -> Dict[str, List[str]]:
        """
        根据症状查询相关疾病

        Args:
            symptoms: 症状列表

        Returns:
            症状到疾病的映射
        """
        if not self.graph or not symptoms:
            return {}

        results = {}

        for symptom in symptoms:
            try:
                cypher = """
                MATCH (s:疾病症状{名称:$symptom})<-[:疾病的症状]-(d:疾病)
                RETURN d.名称 AS disease_name
                LIMIT 10
                """

                data = self.graph.run(cypher, symptom=symptom)
                diseases = [record["disease_name"] for record in data]

                if diseases:
                    results[symptom] = diseases
                    logger.info(f"症状[{symptom}] -> 疾病: {diseases[:3]}...")

            except Exception as e:
                logger.warning(f"查询症状[{symptom}]失败: {e}")

        return results

    def get_disease_details(self, disease_name: str) -> Optional[Dict]:
        """
        获取疾病详细信息

        Args:
            disease_name: 疾病名称

        Returns:
            疾病详情字典
        """
        if not self.graph:
            return None

        try:
            cypher = """
            MATCH (d:疾病{名称:$disease_name})
            RETURN d.疾病简介 AS desc, d.疾病病因 AS cause,
                   d.预防措施 AS prevent, d.治疗周期 AS cure_time,
                   d.治愈概率 AS cure_prob, d.疾病易感人群 AS easy_get
            """

            result = self.graph.run(cypher, disease_name=disease_name).data()
            return result[0] if result else None

        except Exception as e:
            logger.warning(f"查询疾病[{disease_name}]详情失败: {e}")
            return None

    def is_available(self) -> bool:
        """检查服务是否可用"""
        return self.graph is not None