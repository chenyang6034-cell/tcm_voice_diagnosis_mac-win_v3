"""
舌诊检测服务 - 使用YOLO11进行舌诊图像分析
"""
import os
import time
from pathlib import Path
from typing import Dict, List, Optional
import cv2
import numpy as np

try:
    from ultralytics import YOLO
    YOLO_AVAILABLE = True
except ImportError:
    YOLO_AVAILABLE = False

from utils.logger import setup_logger
from utils.tongue_analyzer import TongueAnalyzer

logger = setup_logger(__name__)


class TongueService:
    """舌诊检测服务类"""

    # 类别名称映射 (英文 -> 中文)
    CLASS_NAMES = {
        "jiankangshe": "健康舌",
        "botaishe": "剥苔舌",
        "hongshe": "红舌",
        "zishe": "紫舌",
        "pangdashe": "胖大舌",
        "shoushe": "瘦舌",
        "hongdianshe": "红点舌",
        "liewenshe": "裂纹舌",
        "chihenshe": "齿痕舌",
        "baitaishe": "白苔舌",
        "huangtaishe": "黄苔舌",
        "heitaishe": "黑苔舌",
        "huataishe": "滑苔舌",
        "shenquao": "肾区凹",
        "shenqutu": "肾区凸",
        "gandanao": "肝胆区凹",
        "gandantu": "肝胆区凸",
        "piweiao": "脾胃区凹",
        "piweitu": "脾胃区凸",
        "xinfeiao": "心肺区凹",
        "xinfeitu": "心肺区凸"
    }

    # 特征类别分组
    FEATURE_GROUPS = {
        "舌色": ["健康舌", "红舌", "紫舌"],
        "舌形": ["胖大舌", "瘦舌", "齿痕舌"],
        "舌质": ["红点舌", "裂纹舌"],
        "舌苔": ["白苔舌", "黄苔舌", "黑苔舌", "滑苔舌", "剥苔舌"],
        "脏腑反射区": [
            "肾区凹", "肾区凸",
            "肝胆区凹", "肝胆区凸",
            "脾胃区凹", "脾胃区凸",
            "心肺区凹", "心肺区凸"
        ]
    }

    def __init__(self, config: dict):
        """
        初始化舌诊服务

        Args:
            config: 配置字典，包含model_path, confidence等
        """
        self.config = config
        self.model = None
        self.analyzer = TongueAnalyzer()

        if not YOLO_AVAILABLE:
            logger.error("❌ Ultralytics YOLO未安装")
            return

        self._initialize_model()

    def _initialize_model(self):
        """初始化YOLO模型"""
        try:
            model_path = self.config.get("model_path")

            if not model_path:
                logger.error("❌ 未配置模型路径")
                return

            # 使用pathlib处理路径
            model_path = Path(model_path)

            if not model_path.exists():
                logger.error(f"❌ 模型文件不存在: {model_path}")
                return

            logger.info(f"🧠 加载YOLO11舌诊模型: {model_path}")

            self.model = YOLO(str(model_path))

            logger.info("✅ 舌诊模型加载成功")

        except Exception as e:
            logger.error(f"❌ 舌诊模型加载失败: {e}")
            self.model = None

    def analyze_tongue(self, image_path: str) -> Dict:
        """
        分析舌诊图像

        Args:
            image_path: 图像文件路径

        Returns:
            分析结果字典
        """
        if not self.model:
            return {
                "success": False,
                "error": "舌诊模型未初始化"
            }

        # 使用pathlib处理路径
        image_path = Path(image_path)

        if not image_path.exists():
            return {
                "success": False,
                "error": f"图像文件不存在: {image_path}"
            }

        try:
            logger.info(f"🔍 开始舌诊分析: {image_path.name}")

            # 读取图像信息
            image = cv2.imread(str(image_path))
            if image is None:
                return {
                    "success": False,
                    "error": "无法读取图像文件"
                }

            height, width = image.shape[:2]

            # YOLO推理
            confidence = self.config.get("confidence", 0.25)
            results = self.model.predict(
                source=str(image_path),
                conf=confidence,
                verbose=False
            )

            # 解析检测结果
            detections = self._parse_results(results[0])

            if not detections:
                return {
                    "success": True,
                    "detections": [],
                    "features": {},
                    "summary": "未检测到明显舌诊特征",
                    "tcm_description": "舌象正常",
                    "image_info": {
                        "width": width,
                        "height": height,
                        "path": str(image_path)
                    }
                }

            # 按类别分组特征
            features_by_group = self._group_features(detections)

            # 生成中医描述
            tcm_description = self._generate_tcm_description(features_by_group)

            # 生成临床意义分析
            clinical_analysis = self.analyzer.analyze_features(features_by_group)

            # 生成简短摘要
            summary = self._generate_summary(features_by_group)

            logger.info(f"✅ 检测到 {len(detections)} 个舌诊特征")

            return {
                "success": True,
                "detections": detections,
                "features": features_by_group,
                "summary": summary,
                "tcm_description": tcm_description,
                "clinical_analysis": clinical_analysis,
                "image_info": {
                    "width": width,
                    "height": height,
                    "path": str(image_path)
                },
                "detection_count": len(detections),
                "confidence_threshold": confidence
            }

        except Exception as e:
            logger.error(f"❌ 舌诊分析失败: {e}")
            return {
                "success": False,
                "error": f"舌诊分析失败: {str(e)}"
            }

    def _parse_results(self, result) -> List[Dict]:
        """解析YOLO检测结果"""
        detections = []

        if result.boxes is None or len(result.boxes) == 0:
            return detections

        boxes = result.boxes.cpu().numpy()

        for i, box in enumerate(boxes):
            class_id = int(box.cls[0])
            confidence = float(box.conf[0])
            xyxy = box.xyxy[0].tolist()

            # 获取类别名称
            class_name_en = result.names[class_id]
            class_name_zh = self.CLASS_NAMES.get(class_name_en, class_name_en)

            detection = {
                "id": i,
                "class_id": class_id,
                "class_name_en": class_name_en,
                "class_name_zh": class_name_zh,
                "confidence": round(confidence, 3),
                "bbox": {
                    "x1": round(xyxy[0], 2),
                    "y1": round(xyxy[1], 2),
                    "x2": round(xyxy[2], 2),
                    "y2": round(xyxy[3], 2)
                }
            }

            detections.append(detection)

        # 按置信度排序
        detections.sort(key=lambda x: x["confidence"], reverse=True)

        return detections

    def _group_features(self, detections: List[Dict]) -> Dict[str, List[Dict]]:
        """按特征类别分组"""
        grouped = {group: [] for group in self.FEATURE_GROUPS.keys()}

        for det in detections:
            class_name = det["class_name_zh"]

            for group, features in self.FEATURE_GROUPS.items():
                if class_name in features:
                    grouped[group].append(det)
                    break

        # 移除空组
        return {k: v for k, v in grouped.items() if v}

    def _generate_summary(self, features: Dict[str, List[Dict]]) -> str:
        """生成简短摘要"""
        parts = []

        for group, items in features.items():
            if items:
                feature_names = [item["class_name_zh"] for item in items]
                parts.append(f"{group}: {', '.join(feature_names)}")

        return "; ".join(parts) if parts else "未检测到特征"

    def _generate_tcm_description(self, features: Dict[str, List[Dict]]) -> str:
        """生成标准中医舌诊描述"""
        parts = []

        # 舌色
        if "舌色" in features and features["舌色"]:
            colors = [f["class_name_zh"] for f in features["舌色"]]
            parts.append(f"舌色：{colors[0].replace('舌', '')}")

        # 舌形
        if "舌形" in features and features["舌形"]:
            shapes = [f["class_name_zh"] for f in features["舌形"]]
            parts.append(f"舌形：{', '.join([s.replace('舌', '') for s in shapes])}")

        # 舌质
        if "舌质" in features and features["舌质"]:
            qualities = [f["class_name_zh"] for f in features["舌质"]]
            parts.append(f"舌质：{', '.join([q.replace('舌', '') for q in qualities])}")

        # 舌苔
        if "舌苔" in features and features["舌苔"]:
            coatings = [f["class_name_zh"] for f in features["舌苔"]]
            parts.append(f"舌苔：{', '.join([c.replace('舌', '').replace('苔', '') for c in coatings])}")

        # 脏腑反射区
        if "脏腑反射区" in features and features["脏腑反射区"]:
            organs = [f["class_name_zh"] for f in features["脏腑反射区"]]
            parts.append(f"脏腑反射：{', '.join(organs)}")

        return "；".join(parts) if parts else "舌象正常"

    def draw_detections(self, image_path: str, detections: List[Dict],
                        output_path: str = None) -> Dict:
        """
        在图像上绘制检测结果

        Args:
            image_path: 原始图像路径
            detections: 检测结果列表
            output_path: 输出路径（可选）

        Returns:
            结果字典
        """
        try:
            # 使用pathlib处理路径
            image_path = Path(image_path)

            # 读取图像
            image = cv2.imread(str(image_path))
            if image is None:
                return {
                    "success": False,
                    "error": "无法读取图像"
                }

            # 生成输出路径
            if output_path is None:
                timestamp = int(time.time() * 1000)
                output_path = image_path.parent / f"annotated_{timestamp}.jpg"
            else:
                output_path = Path(output_path)

            # 绘制每个检测框
            for det in detections:
                bbox = det["bbox"]
                x1, y1 = int(bbox["x1"]), int(bbox["y1"])
                x2, y2 = int(bbox["x2"]), int(bbox["y2"])

                # 绘制边界框
                color = (0, 255, 0)  # 绿色
                cv2.rectangle(image, (x1, y1), (x2, y2), color, 2)

                # 绘制标签
                label = f"{det['class_name_zh']} {det['confidence']:.2f}"

                # 计算文本背景大小
                (text_width, text_height), baseline = cv2.getTextSize(
                    label, cv2.FONT_HERSHEY_SIMPLEX, 0.5, 1
                )

                # 绘制文本背景
                cv2.rectangle(
                    image,
                    (x1, y1 - text_height - 10),
                    (x1 + text_width, y1),
                    color,
                    -1
                )

                # 绘制文本
                cv2.putText(
                    image,
                    label,
                    (x1, y1 - 5),
                    cv2.FONT_HERSHEY_SIMPLEX,
                    0.5,
                    (255, 255, 255),
                    1
                )

            # 保存图像
            cv2.imwrite(str(output_path), image)

            return {
                "success": True,
                "output_path": str(output_path),
                "detection_count": len(detections)
            }

        except Exception as e:
            logger.error(f"绘制检测结果失败: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def is_available(self) -> bool:
        """检查服务是否可用"""
        return YOLO_AVAILABLE and self.model is not None