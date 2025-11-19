"""
舌诊结果分析工具 - 提供中医临床意义分析
"""
from typing import Dict, List


class TongueAnalyzer:
    """舌诊分析器"""

    # 舌诊特征的中医临床意义
    CLINICAL_MEANINGS = {
        "健康舌": {
            "description": "舌质淡红，苔薄白，舌体柔软灵活",
            "indication": "气血充盛，脏腑功能正常",
            "severity": "正常"
        },
        "红舌": {
            "description": "舌质红赤，较正常舌色深",
            "indication": "热证，多见于实热或阴虚火旺",
            "severity": "轻度异常"
        },
        "紫舌": {
            "description": "舌质呈紫色或青紫色",
            "indication": "血瘀证，寒凝血瘀或热毒炽盛",
            "severity": "中度异常"
        },
        "胖大舌": {
            "description": "舌体胖大，边缘可见齿痕",
            "indication": "脾虚湿盛，水湿内停",
            "severity": "轻度异常"
        },
        "瘦舌": {
            "description": "舌体瘦小，舌质纹理粗糙",
            "indication": "气血两虚或阴虚火旺",
            "severity": "中度异常"
        },
        "齿痕舌": {
            "description": "舌边缘有牙齿压迫的痕迹",
            "indication": "脾虚，脾气不足或湿困脾土",
            "severity": "轻度异常"
        },
        "红点舌": {
            "description": "舌面有红色点状突起",
            "indication": "热毒炽盛或阴虚火旺",
            "severity": "轻度异常"
        },
        "裂纹舌": {
            "description": "舌面有不规则裂纹",
            "indication": "阴虚或血虚，津液不足",
            "severity": "中度异常"
        },
        "白苔舌": {
            "description": "舌苔呈白色",
            "indication": "寒证或表证，湿邪内蕴",
            "severity": "轻度异常"
        },
        "黄苔舌": {
            "description": "舌苔呈黄色",
            "indication": "热证，实热或湿热",
            "severity": "中度异常"
        },
        "黑苔舌": {
            "description": "舌苔呈黑色或灰黑色",
            "indication": "热极或寒极，病情较重",
            "severity": "重度异常"
        },
        "滑苔舌": {
            "description": "舌苔湿润光滑",
            "indication": "湿邪内盛或痰饮",
            "severity": "轻度异常"
        },
        "剥苔舌": {
            "description": "舌苔部分或全部剥落",
            "indication": "胃气大伤或胃阴不足",
            "severity": "中度异常"
        },
        "肾区凹": {
            "description": "舌根部肾区呈凹陷状",
            "indication": "肾气不足或肾精亏虚",
            "severity": "中度异常"
        },
        "肾区凸": {
            "description": "舌根部肾区呈凸起状",
            "indication": "肾区气滞或湿热下注",
            "severity": "轻度异常"
        },
        "肝胆区凹": {
            "description": "舌边肝胆区呈凹陷状",
            "indication": "肝血不足或肝气虚弱",
            "severity": "中度异常"
        },
        "肝胆区凸": {
            "description": "舌边肝胆区呈凸起状",
            "indication": "肝胆湿热或肝气郁结",
            "severity": "轻度异常"
        },
        "脾胃区凹": {
            "description": "舌中部脾胃区呈凹陷状",
            "indication": "脾胃虚弱，运化失常",
            "severity": "中度异常"
        },
        "脾胃区凸": {
            "description": "舌中部脾胃区呈凸起状",
            "indication": "脾胃湿热或食积",
            "severity": "轻度异常"
        },
        "心肺区凹": {
            "description": "舌尖部心肺区呈凹陷状",
            "indication": "心肺气虚或心血不足",
            "severity": "中度异常"
        },
        "心肺区凸": {
            "description": "舌尖部心肺区呈凸起状",
            "indication": "心火上炎或肺热",
            "severity": "轻度异常"
        }
    }

    # 证型推断规则
    SYNDROME_PATTERNS = {
        "脾虚湿盛": ["胖大舌", "齿痕舌", "白苔舌", "滑苔舌"],
        "阴虚火旺": ["红舌", "裂纹舌", "瘦舌", "剥苔舌"],
        "血瘀证": ["紫舌"],
        "湿热证": ["黄苔舌", "红舌", "滑苔舌"],
        "气血两虚": ["瘦舌", "白苔舌"],
        "痰湿内蕴": ["胖大舌", "滑苔舌", "白苔舌"],
        "热毒炽盛": ["红点舌", "黄苔舌", "红舌"],
        "肾精亏虚": ["肾区凹", "瘦舌"],
        "肝气郁结": ["肝胆区凸"],
        "脾胃虚弱": ["脾胃区凹", "齿痕舌"]
    }

    def analyze_features(self, features: Dict[str, List[Dict]]) -> Dict:
        """
        分析舌诊特征的临床意义

        Args:
            features: 按类别分组的特征字典

        Returns:
            临床分析结果
        """
        # 提取所有特征名称
        all_features = []
        for group_features in features.values():
            all_features.extend([f["class_name_zh"] for f in group_features])

        # 获取每个特征的临床意义
        feature_meanings = []
        for feature in all_features:
            if feature in self.CLINICAL_MEANINGS:
                meaning = self.CLINICAL_MEANINGS[feature].copy()
                meaning["feature"] = feature
                feature_meanings.append(meaning)

        # 推断可能的证型
        possible_syndromes = self._infer_syndromes(all_features)

        # 评估整体严重程度
        severity = self._assess_severity(feature_meanings)

        # 生成调理建议
        advice = self._generate_advice(all_features, possible_syndromes)

        return {
            "feature_meanings": feature_meanings,
            "possible_syndromes": possible_syndromes,
            "overall_severity": severity,
            "health_advice": advice
        }

    def _infer_syndromes(self, features: List[str]) -> List[Dict]:
        """推断可能的证型"""
        syndrome_scores = {}

        for syndrome, pattern_features in self.SYNDROME_PATTERNS.items():
            # 计算匹配度
            matches = sum(1 for f in pattern_features if f in features)
            if matches > 0:
                score = matches / len(pattern_features)
                syndrome_scores[syndrome] = {
                    "syndrome": syndrome,
                    "confidence": round(score, 2),
                    "matched_features": [f for f in pattern_features if f in features]
                }

        # 按置信度排序
        syndromes = sorted(
            syndrome_scores.values(),
            key=lambda x: x["confidence"],
            reverse=True
        )

        return syndromes[:3]  # 返回前3个最可能的证型

    def _assess_severity(self, feature_meanings: List[Dict]) -> str:
        """评估整体严重程度"""
        if not feature_meanings:
            return "正常"

        severity_counts = {
            "正常": 0,
            "轻度异常": 0,
            "中度异常": 0,
            "重度异常": 0
        }

        for meaning in feature_meanings:
            severity = meaning.get("severity", "正常")
            severity_counts[severity] += 1

        # 判断整体严重程度
        if severity_counts["重度异常"] > 0:
            return "重度异常"
        elif severity_counts["中度异常"] >= 2:
            return "中度异常"
        elif severity_counts["中度异常"] >= 1 or severity_counts["轻度异常"] >= 2:
            return "轻度异常"
        elif severity_counts["轻度异常"] >= 1:
            return "轻度异常"
        else:
            return "正常"

    def _generate_advice(self, features: List[str],
                         syndromes: List[Dict]) -> List[str]:
        """生成调理建议"""
        advice = []

        # 基于证型的建议
        syndrome_advice = {
            "脾虚湿盛": "建议健脾化湿，饮食宜清淡，避免生冷油腻，适当运动促进代谢",
            "阴虚火旺": "建议滋阴降火，多食滋阴食物如百合、银耳，保持充足睡眠，避免熬夜",
            "血瘀证": "建议活血化瘀，适当运动，保持情志舒畅，可食用山楂、红枣等",
            "湿热证": "建议清热利湿，饮食清淡，多食绿豆、冬瓜等清热食物",
            "气血两虚": "建议补益气血，加强营养，适当进补，保证休息",
            "痰湿内蕴": "建议健脾化痰，控制饮食，减少甜食和油腻食物",
            "热毒炽盛": "建议清热解毒，多饮水，饮食清淡，及时就医",
            "肾精亏虚": "建议补肾填精，避免过劳，保证睡眠，可食用黑芝麻、核桃等",
            "肝气郁结": "建议疏肝理气，保持心情舒畅，适当运动，避免情绪波动",
            "脾胃虚弱": "建议健脾养胃，规律饮食，避免暴饮暴食"
        }

        for syndrome_info in syndromes:
            syndrome = syndrome_info["syndrome"]
            if syndrome in syndrome_advice:
                advice.append(syndrome_advice[syndrome])

        # 基于特定特征的建议
        if "黑苔舌" in features:
            advice.append("检测到黑苔，建议尽快就医，进行全面检查")

        if "剥苔舌" in features:
            advice.append("舌苔剥落明显，注意养护胃气，饮食宜温和易消化")

        # 通用建议
        if len(features) > 5:
            advice.append("检测到多个异常特征，建议到正规中医医院进行全面诊疗")

        if not advice:
            advice.append("舌象基本正常，继续保持健康的生活方式")

        return advice