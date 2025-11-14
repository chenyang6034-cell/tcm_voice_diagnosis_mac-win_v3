#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
中医医疗知识图谱构建脚本 - 重构版

功能说明:
- 从medical.json数据文件构建Neo4j知识图谱
- 包含疾病、症状、药品、食物等医疗实体
- 自动建立实体间的关系映射
- 支持自定义数据库连接参数

作者: AI Assistant
版本: 2.0_refactored
"""

import os
import json
import py2neo
from tqdm import tqdm
from typing import Dict, List, Tuple, Any


class MedicalKnowledgeGraphBuilder:
    """中医医疗知识图谱构建器"""

    def __init__(self, uri: str = "bolt://localhost:7687",
                 username: str = "neo4j",
                 password: str = "5201314999",
                 database: str = "neo4j",
                 data_file: str = "medicalData.json"):
        """
        初始化知识图谱构建器

        Args:
            uri: Neo4j数据库连接地址
            username: 用户名
            password: 密码
            database: 数据库名称
            data_file: 医疗数据文件路径
        """
        self.uri = uri
        self.username = username
        self.password = password
        self.database = database
        self.data_file = data_file
        self.graph = None

        # 定义实体类型
        self.entity_types = [
            "疾病", "药品", "食物", "检查项目",
            "科目", "疾病症状", "治疗方法", "药品商"
        ]

        # 存储所有实体和关系
        self.entities = {entity_type: [] for entity_type in self.entity_types}
        self.relationships = []

    def connect_database(self) -> bool:
        """连接Neo4j数据库"""
        try:
            self.graph = py2neo.Graph(
                self.uri,
                auth=(self.username, self.password),
                name=self.database
            )
            # 测试连接
            self.graph.run("RETURN 1")
            print(f"✅ 成功连接到Neo4j数据库: {self.database}")
            return True
        except Exception as e:
            print(f"❌ 数据库连接失败: {e}")
            return False

    def clear_database(self) -> bool:
        """清空数据库（谨慎操作）"""
        confirm = input("⚠️  警告：是否删除数据库中的所有数据？(y/N): ").lower()
        if confirm == 'y':
            try:
                self.graph.run("MATCH (n) DETACH DELETE n")
                print("✅ 数据库已清空")
                return True
            except Exception as e:
                print(f"❌ 清空数据库失败: {e}")
                return False
        else:
            print("📋 保留现有数据，继续构建...")
            return False

    def load_medical_data(self, data_file: str = None) -> bool:
        """
        加载医疗数据文件

        Args:
            data_file: 医疗数据文件路径，如果为None则使用初始化时的默认路径

        Returns:
            bool: 加载是否成功
        """
        # 如果没有提供data_file参数，使用类初始化时的默认路径
        if data_file is None:
            data_file = self.data_file

        if not os.path.exists(data_file):
            print(f"❌ 数据文件不存在: {data_file}")
            return False

        try:
            with open(data_file, 'r', encoding='utf-8') as f:
                raw_data = f.read().strip().split('\n')

            print(f"📂 正在加载医疗数据: {data_file}")
            print(f"📊 数据条目数量: {len(raw_data)}")

            for i, line in enumerate(tqdm(raw_data, desc="解析数据")):
                if len(line.strip()) < 3:
                    continue

                try:
                    # 处理可能的格式问题
                    if line.endswith(','):
                        line = line[:-1]

                    data = eval(line)  # 使用eval解析数据
                    self._extract_entities_and_relationships(data)

                except Exception as e:
                    print(f"⚠️  数据解析错误 (行 {i + 1}): {e}")
                    continue

            # 去重处理
            self._deduplicate_data()
            print("✅ 医疗数据加载完成")
            return True

        except Exception as e:
            print(f"❌ 加载医疗数据失败: {e}")
            return False

    def _extract_entities_and_relationships(self, disease_data: Dict[str, Any]):
        """
        从疾病数据中提取实体和关系

        Args:
            disease_data: 单个疾病的数据字典
        """
        disease_name = disease_data.get("name", "")
        if not disease_name:
            return

        # 添加疾病实体（带属性）
        self.entities["疾病"].append({
            "名称": disease_name,
            "疾病简介": disease_data.get("desc", ""),
            "疾病病因": disease_data.get("cause", ""),
            "预防措施": disease_data.get("prevent", ""),
            "治疗周期": disease_data.get("cure_lasttime", ""),
            "治愈概率": disease_data.get("cured_prob", ""),
            "疾病易感人群": disease_data.get("easy_get", ""),
        })

        # 提取药品信息
        drugs = disease_data.get("common_drug", []) + disease_data.get("recommand_drug", [])
        self.entities["药品"].extend(drugs)
        if drugs:
            self.relationships.extend([
                ("疾病", disease_name, "疾病使用药品", "药品", drug)
                for drug in drugs
            ])

        # 提取食物信息
        good_foods = disease_data.get("do_eat", []) + disease_data.get("recommand_eat", [])
        bad_foods = disease_data.get("not_eat", [])

        self.entities["食物"].extend(good_foods + bad_foods)

        if good_foods:
            self.relationships.extend([
                ("疾病", disease_name, "疾病宜吃食物", "食物", food)
                for food in good_foods
            ])
        if bad_foods:
            self.relationships.extend([
                ("疾病", disease_name, "疾病忌吃食物", "食物", food)
                for food in bad_foods
            ])

        # 提取检查项目
        checks = disease_data.get("check", [])
        self.entities["检查项目"].extend(checks)
        if checks:
            self.relationships.extend([
                ("疾病", disease_name, "疾病所需检查", "检查项目", check)
                for check in checks
            ])

        # 提取科目信息
        departments = disease_data.get("cure_department", [])
        self.entities["科目"].extend(departments)
        if departments:
            # 取最后一个科目作为主要科目
            main_department = departments[-1]
            self.relationships.append(
                ("疾病", disease_name, "疾病所属科目", "科目", main_department)
            )

        # 提取症状信息
        symptoms = disease_data.get("symptom", [])
        # 清理症状数据
        symptoms = [sym.rstrip('...') for sym in symptoms if sym]
        self.entities["疾病症状"].extend(symptoms)
        if symptoms:
            self.relationships.extend([
                ("疾病症状", symptom, "疾病的症状", "疾病", disease_name)
                for symptom in symptoms
            ])

        # 提取治疗方法
        treatments = disease_data.get("cure_way", [])
        # 处理可能的格式问题
        clean_treatments = []
        for treatment in treatments:
            if isinstance(treatment, list):
                treatment = treatment[0] if treatment else ""
            if isinstance(treatment, str) and len(treatment) >= 2:
                clean_treatments.append(treatment)

        self.entities["治疗方法"].extend(clean_treatments)
        if clean_treatments:
            self.relationships.extend([
                ("疾病", disease_name, "治疗的方法", "治疗方法", treatment)
                for treatment in clean_treatments
            ])

        # 提取并发疾病
        complications = disease_data.get("acompany", [])
        if complications:
            self.relationships.extend([
                ("疾病", disease_name, "疾病并发疾病", "疾病", comp)
                for comp in complications
            ])

        # 提取药品生产商信息
        drug_details = disease_data.get("drug_detail", [])
        for detail in drug_details:
            try:
                parts = detail.split(',')
                if len(parts) == 2:
                    drug, manufacturer = parts[0].strip(), parts[1].strip()
                    self.entities["药品"].append(drug)
                    self.entities["药品商"].append(manufacturer)
                    self.relationships.append(
                        ("药品商", manufacturer, "生产", "药品", drug)
                    )
            except:
                continue

    def _deduplicate_data(self):
        """去除重复数据"""
        print("🔄 正在去除重复数据...")

        # 对除疾病外的实体去重（疾病有详细属性，不能简单去重）
        for entity_type in self.entity_types:
            if entity_type != "疾病":
                self.entities[entity_type] = list(set(self.entities[entity_type]))

        # 关系去重
        self.relationships = list(set(self.relationships))

        print(f"✅ 数据去重完成，共有关系: {len(self.relationships)} 条")

    def create_nodes(self):
        """创建所有节点"""
        print("🔨 正在创建知识图谱节点...")

        for entity_type in self.entity_types:
            entities = self.entities[entity_type]
            if not entities:
                continue

            print(f"📝 创建 {entity_type} 节点: {len(entities)} 个")

            if entity_type == "疾病":
                # 疾病节点包含属性
                for disease in tqdm(entities, desc=f"创建{entity_type}"):
                    try:
                        node = py2neo.Node(entity_type, **disease)
                        self.graph.create(node)
                    except Exception as e:
                        print(f"⚠️  创建疾病节点失败: {disease['名称']}, {e}")
            else:
                # 其他实体只有名称属性
                for entity_name in tqdm(entities, desc=f"创建{entity_type}"):
                    try:
                        cypher = f"CREATE (n:{entity_type} {{名称: $name}})"
                        self.graph.run(cypher, name=entity_name)
                    except Exception as e:
                        print(f"⚠️  创建{entity_type}节点失败: {entity_name}, {e}")

    def create_relationships(self):
        """创建所有关系"""
        print("🔗 正在创建知识图谱关系...")

        success_count = 0
        fail_count = 0

        for rel in tqdm(self.relationships, desc="创建关系"):
            try:
                if len(rel) != 5:
                    fail_count += 1
                    continue

                type1, name1, relation, type2, name2 = rel
                cypher = f"""
                MATCH (a:{type1} {{名称: $name1}}), (b:{type2} {{名称: $name2}})
                CREATE (a)-[r:{relation}]->(b)
                """
                self.graph.run(cypher, name1=name1, name2=name2)
                success_count += 1

            except Exception as e:
                fail_count += 1
                # 只在详细模式下显示失败信息
                # print(f"⚠️  创建关系失败: {rel}, {e}")

        print(f"✅ 关系创建完成: 成功 {success_count} 条, 失败 {fail_count} 条")

    def save_data_backup(self):
        """保存数据备份文件"""
        print("💾 正在保存数据备份...")

        # 确保目录存在
        os.makedirs("data/backup", exist_ok=True)

        # 保存关系数据
        with open("data/backup/relationships.txt", 'w', encoding='utf-8') as f:
            for rel in self.relationships:
                f.write(" | ".join(map(str, rel)) + '\n')

        # 保存实体数据
        entities_dir = "data/backup/entities"
        os.makedirs(entities_dir, exist_ok=True)

        for entity_type, entities in self.entities.items():
            file_path = f"{entities_dir}/{entity_type}.txt"
            with open(file_path, 'w', encoding='utf-8') as f:
                if entity_type == "疾病":
                    for disease in entities:
                        f.write(disease['名称'] + '\n')
                else:
                    for entity in entities:
                        f.write(str(entity) + '\n')

        print("✅ 数据备份完成，保存在 data/backup/ 目录下")

    def print_statistics(self):
        """打印统计信息"""
        print("\n" + "=" * 60)
        print("📊 知识图谱构建统计")
        print("=" * 60)

        total_nodes = sum(len(entities) for entities in self.entities.values())
        print(f"总节点数量: {total_nodes}")
        print(f"总关系数量: {len(self.relationships)}")
        print()

        print("各类实体统计:")
        for entity_type, entities in self.entities.items():
            print(f"  {entity_type:8}: {len(entities):6} 个")

        print("\n🎉 知识图谱构建完成！")

    def build_knowledge_graph(self, data_file: str = None):
        """
        构建完整的知识图谱

        Args:
            data_file: 医疗数据文件路径，如果为None则使用初始化时的默认路径
        """
        print("🏥 中医医疗知识图谱构建器 v2.0")
        print("=" * 60)

        # 如果没有提供data_file参数，使用类初始化时的默认路径
        if data_file is None:
            data_file = self.data_file

        # 1. 连接数据库
        if not self.connect_database():
            return False

        # 2. 清空数据库（可选）
        self.clear_database()

        # 3. 加载医疗数据
        if not self.load_medical_data(data_file):
            return False

        # 4. 创建节点
        self.create_nodes()

        # 5. 创建关系
        self.create_relationships()

        # 6. 保存备份
        self.save_data_backup()

        # 7. 显示统计
        self.print_statistics()

        return True


def main():
    """主函数"""
    # 数据库连接配置
    config = {
        "uri": "bolt://localhost:7687",
        "username": "neo4j",
        "password": "5201314999",  # 请修改为您的密码
        "database": "test",  # 数据库名称
        "data_file": "medicalData.json"  # 医疗数据文件路径
    }

    # 创建构建器并运行
    builder = MedicalKnowledgeGraphBuilder(**config)

    try:
        success = builder.build_knowledge_graph()
        if success:
            print("\n✅ 知识图谱构建成功!")
            print(f"📂 数据文件: {builder.data_file}")
        else:
            print("\n❌ 知识图谱构建失败!")

    except KeyboardInterrupt:
        print("\n\n⚠️  用户中断，程序退出")
    except Exception as e:
        print(f"\n❌ 构建过程中出现错误: {e}")


if __name__ == "__main__":
    main()