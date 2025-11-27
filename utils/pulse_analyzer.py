"""
脉象分析工具 - 分析PPG信号并提取中医脉象特征
"""
import numpy as np
from typing import List, Dict, Tuple
from scipy import signal as scipy_signal
from scipy.stats import entropy

from utils.logger import setup_logger

logger = setup_logger(__name__)


class PulseAnalyzer:
    """脉象分析器"""

    # 脉象类型的中医临床意义
    PULSE_TYPES = {
        "浮脉": {
            "description": "轻取即得，重按稍减",
            "indication": "表证，邪在肌表",
            "severity": "轻度"
        },
        "沉脉": {
            "description": "轻取不应，重按始得",
            "indication": "里证，邪在内脏",
            "severity": "中度"
        },
        "迟脉": {
            "description": "脉来缓慢，一息不足四至",
            "indication": "寒证，阳气不足",
            "severity": "中度"
        },
        "数脉": {
            "description": "脉来急促，一息五至以上",
            "indication": "热证，阳盛阴虚",
            "severity": "中度"
        },
        "滑脉": {
            "description": "脉来流利圆滑，如珠走盘",
            "indication": "痰湿、食积或妊娠",
            "severity": "轻度"
        },
        "涩脉": {
            "description": "脉来艰涩不畅，如刀刮竹",
            "indication": "血瘀、血虚、精伤",
            "severity": "中度"
        },
        "虚脉": {
            "description": "脉来无力，轻重按均无力",
            "indication": "气血两虚",
            "severity": "中度"
        },
        "实脉": {
            "description": "脉来有力，轻重按均有力",
            "indication": "邪盛正不虚",
            "severity": "轻度"
        },
        "弦脉": {
            "description": "脉来如琴弦，端直而长",
            "indication": "肝胆病、痛证、痰饮",
            "severity": "中度"
        },
        "细脉": {
            "description": "脉来细小如线",
            "indication": "气血两虚、阳虚",
            "severity": "中度"
        },
        "平脉": {
            "description": "不浮不沉，不迟不数，和缓有力",
            "indication": "正常脉象",
            "severity": "正常"
        }
    }

    def analyze_pulse(self, waveform_data: List[Tuple[float, float]],
                      sampling_rate: int = 100) -> Dict:
        """
        分析脉象数据

        Args:
            waveform_data: [(timestamp, amplitude), ...]
            sampling_rate: 采样率(Hz)

        Returns:
            分析结果字典
        """
        if not waveform_data or len(waveform_data) < sampling_rate * 10:
            return {
                "success": False,
                "error": "数据不足(需要至少10秒数据)"
            }

        try:
            # 提取振幅数据
            amplitudes = np.array([a for _, a in waveform_data])
            times = np.array([t for t, _ in waveform_data])

            # 1. 预处理
            filtered_signal = self._preprocess_signal(amplitudes, sampling_rate)

            # 2. 检测脉搏峰值
            peaks, peak_properties = self._detect_peaks(filtered_signal, sampling_rate)

            if len(peaks) < 5:
                return {
                    "success": False,
                    "error": "检测到的脉搏数量不足"
                }

            # 3. 计算基本指标
            metrics = self._calculate_metrics(
                filtered_signal, peaks, sampling_rate, times
            )

            # 4. 提取脉象特征
            pulse_features = self._extract_pulse_features(
                filtered_signal, peaks, peak_properties, sampling_rate
            )

            # 5. 识别脉象类型
            pulse_type = self._identify_pulse_type(pulse_features, metrics)

            # 6. 生成中医描述
            tcm_description = self._generate_tcm_description(
                pulse_type, pulse_features
            )

            # 7. 临床意义分析
            clinical_analysis = self._clinical_analysis(pulse_type, pulse_features)

            logger.info(f"✅ 脉象分析完成: {pulse_type}")

            return {
                "success": True,
                "pulse_type": pulse_type,
                "pulse_position": pulse_features["position"],
                "pulse_rate": pulse_features["rate_category"],
                "pulse_rhythm": pulse_features["rhythm"],
                "pulse_strength": pulse_features["strength"],
                "pulse_shape": pulse_features["shape"],
                "tcm_description": tcm_description,
                "clinical_analysis": clinical_analysis,
                "metrics": metrics,
                "peak_count": len(peaks)
            }

        except Exception as e:
            logger.error(f"❌ 脉象分析失败: {e}")
            return {
                "success": False,
                "error": f"分析失败: {str(e)}"
            }

    def _preprocess_signal(self, signal_data: np.ndarray,
                           sampling_rate: int) -> np.ndarray:
        """信号预处理: 滤波和去噪"""
        # 带通滤波 (0.5-10 Hz)
        nyquist = sampling_rate / 2
        low = 0.5 / nyquist
        high = 10.0 / nyquist

        b, a = scipy_signal.butter(4, [low, high], btype='band')
        filtered = scipy_signal.filtfilt(b, a, signal_data)

        return filtered

    def _detect_peaks(self, signal_data: np.ndarray,
                      sampling_rate: int) -> Tuple[np.ndarray, Dict]:
        """检测脉搏峰值"""
        # 使用scipy的find_peaks
        min_distance = int(sampling_rate * 0.4)  # 最小间隔0.4秒(150bpm)

        peaks, properties = scipy_signal.find_peaks(
            signal_data,
            distance=min_distance,
            prominence=np.std(signal_data) * 0.5
        )

        return peaks, properties

    def _calculate_metrics(self, signal_data: np.ndarray,
                           peaks: np.ndarray,
                           sampling_rate: int,
                           times: np.ndarray) -> Dict:
        """计算量化指标"""
        # 心率计算
        if len(peaks) >= 2:
            rr_intervals = np.diff(peaks) / sampling_rate  # R-R间期(秒)
            heart_rate = 60.0 / np.mean(rr_intervals)  # bpm

            # 心率变异性(SDNN)
            hrv = np.std(rr_intervals) * 1000  # ms
        else:
            heart_rate = 0
            hrv = 0

        # 振幅特征
        peak_amplitudes = signal_data[peaks]
        mean_amplitude = np.mean(peak_amplitudes)
        amplitude_std = np.std(peak_amplitudes)

        return {
            "heart_rate": float(heart_rate),
            "heart_rate_variability": float(hrv),
            "mean_amplitude": float(mean_amplitude),
            "amplitude_std": float(amplitude_std),
            "signal_quality": float(np.mean(peak_amplitudes) / np.std(signal_data))
        }

    def _extract_pulse_features(self, signal_data: np.ndarray,
                                peaks: np.ndarray,
                                peak_properties: Dict,
                                sampling_rate: int) -> Dict:
        """提取脉象特征"""
        features = {}

        # 1. 脉位 (基于振幅)
        peak_amplitudes = signal_data[peaks]
        mean_amp = np.mean(peak_amplitudes)
        if mean_amp > np.percentile(signal_data, 75):
            features["position"] = "浮"
        elif mean_amp < np.percentile(signal_data, 25):
            features["position"] = "沉"
        else:
            features["position"] = "中"

        # 2. 脉率
        rr_intervals = np.diff(peaks) / sampling_rate
        heart_rate = 60.0 / np.mean(rr_intervals)

        if heart_rate < 60:
            features["rate_category"] = "迟"
        elif heart_rate > 90:
            features["rate_category"] = "数"
        else:
            features["rate_category"] = "平"

        # 3. 脉律 (基于RR间期变异性)
        rr_std = np.std(rr_intervals)
        if rr_std < 0.05:
            features["rhythm"] = "规则"
        else:
            features["rhythm"] = "不规则"

        # 4. 脉力 (基于振幅和陡峭度)
        prominences = peak_properties.get("prominences", [])
        if len(prominences) > 0:
            mean_prominence = np.mean(prominences)
            if mean_prominence > np.mean(signal_data):
                features["strength"] = "有力"
            else:
                features["strength"] = "无力"
        else:
            features["strength"] = "中等"

        # 5. 脉形 (基于波形形态)
        # 计算波形的平滑度
        smoothness = self._calculate_smoothness(signal_data, peaks)

        if smoothness > 0.8:
            features["shape"] = "滑"
        elif smoothness < 0.4:
            features["shape"] = "涩"
        elif np.std(peak_amplitudes) / mean_amp < 0.1:
            features["shape"] = "弦"
        else:
            features["shape"] = "平"

        return features

    def _calculate_smoothness(self, signal_data: np.ndarray,
                              peaks: np.ndarray) -> float:
        """计算波形平滑度"""
        if len(peaks) < 2:
            return 0.5

        # 提取单个脉搏周期
        cycles = []
        for i in range(len(peaks) - 1):
            cycle = signal_data[peaks[i]:peaks[i + 1]]
            if len(cycle) > 10:
                cycles.append(cycle)

        if not cycles:
            return 0.5

        # 计算波形的二阶导数变化(平滑性指标)
        smoothness_scores = []
        for cycle in cycles:
            if len(cycle) > 3:
                second_deriv = np.diff(cycle, n=2)
                smoothness = 1.0 / (1.0 + np.std(second_deriv))
                smoothness_scores.append(smoothness)

        return np.mean(smoothness_scores) if smoothness_scores else 0.5

    def _identify_pulse_type(self, features: Dict, metrics: Dict) -> str:
        """识别脉象类型"""
        # 规则库识别
        position = features.get("position", "中")
        rate = features.get("rate_category", "平")
        strength = features.get("strength", "中等")
        shape = features.get("shape", "平")

        # 优先级规则
        if rate == "数":
            return "数脉"
        elif rate == "迟":
            return "迟脉"
        elif position == "浮" and strength == "有力":
            return "浮脉"
        elif position == "沉":
            return "沉脉"
        elif shape == "滑":
            return "滑脉"
        elif shape == "涩":
            return "涩脉"
        elif shape == "弦":
            return "弦脉"
        elif strength == "无力":
            return "虚脉"
        elif strength == "有力":
            return "实脉"
        else:
            return "平脉"

    def _generate_tcm_description(self, pulse_type: str,
                                  features: Dict) -> str:
        """生成中医脉象描述"""
        parts = []

        # 脉位
        position = features.get("position", "中")
        parts.append(f"脉位{position}")

        # 脉率
        rate = features.get("rate_category", "平")
        if rate != "平":
            parts.append(f"脉率{rate}")

        # 脉力
        strength = features.get("strength", "中等")
        if strength != "中等":
            parts.append(f"脉力{strength}")

        # 脉象类型
        if pulse_type in self.PULSE_TYPES:
            type_desc = self.PULSE_TYPES[pulse_type]["description"]
            parts.append(f"{pulse_type}({type_desc})")

        return "；".join(parts)

    def _clinical_analysis(self, pulse_type: str, features: Dict) -> Dict:
        """临床意义分析"""
        analysis = {
            "pulse_type_meaning": {},
            "severity": "正常",
            "possible_syndromes": [],
            "health_advice": []
        }

        # 获取脉象类型的临床意义
        if pulse_type in self.PULSE_TYPES:
            type_info = self.PULSE_TYPES[pulse_type]
            analysis["pulse_type_meaning"] = {
                "description": type_info["description"],
                "indication": type_info["indication"]
            }
            analysis["severity"] = type_info["severity"]

        # 综合分析
        position = features.get("position", "中")
        rate = features.get("rate_category", "平")
        strength = features.get("strength", "中等")

        # 推断证型
        if pulse_type == "数脉":
            analysis["possible_syndromes"].append("热证")
            analysis["health_advice"].append("建议清热，多饮水，避免辛辣")
        elif pulse_type == "迟脉":
            analysis["possible_syndromes"].append("寒证")
            analysis["health_advice"].append("建议温阳散寒，注意保暖")
        elif pulse_type == "虚脉":
            analysis["possible_syndromes"].append("气血两虚")
            analysis["health_advice"].append("建议补益气血，加强营养，保证休息")
        elif pulse_type == "滑脉":
            analysis["possible_syndromes"].append("痰湿")
            analysis["health_advice"].append("建议健脾化湿，饮食清淡")
        elif pulse_type == "弦脉":
            analysis["possible_syndromes"].append("肝气郁结")
            analysis["health_advice"].append("建议疏肝理气，保持心情舒畅")
        elif pulse_type == "沉脉":
            analysis["possible_syndromes"].append("里证")
            analysis["health_advice"].append("建议关注内脏功能，及时就医")

        if not analysis["health_advice"]:
            analysis["health_advice"].append("脉象基本正常，继续保持健康生活方式")

        return analysis