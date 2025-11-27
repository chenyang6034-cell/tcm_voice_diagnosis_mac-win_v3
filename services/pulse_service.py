"""
脉诊服务 - 管理脉诊设备和数据分析
"""
import uuid
import json
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime

from services.pulse_devices import (
    PulseDeviceInterface, MockPulseDevice, BluetoothPulseDevice
)
from core.models import PulseData, PulseWaveform, PulseAnalysisResult
from utils.pulse_analyzer import PulseAnalyzer
from utils.logger import setup_logger

logger = setup_logger(__name__)


class PulseService:
    """脉诊服务类"""

    def __init__(self, config: dict):
        """
        初始化脉诊服务

        Args:
            config: 配置字典
        """
        self.config = config
        self.device: Optional[PulseDeviceInterface] = None
        self.analyzer = PulseAnalyzer()

        # 当前录制状态
        self.current_recording_id: Optional[str] = None
        self.current_patient_id: Optional[str] = None
        self.recording_data: List[Tuple[float, float]] = []
        self.recording_start_time: Optional[datetime] = None

        # 已完成的录制记录
        self.pulse_records: Dict[str, PulseData] = {}

        self._initialize_device()

    def _initialize_device(self):
        """初始化设备"""
        device_type = self.config.get("device_type", "mock")
        sampling_rate = self.config.get("sampling_rate", 100)

        try:
            if device_type == "mock":
                self.device = MockPulseDevice(sampling_rate)
                logger.info("✅ 脉诊服务初始化: 模拟设备")
            elif device_type == "bluetooth":
                bt_address = self.config.get("bluetooth_address")
                if not bt_address:
                    logger.warning("⚠️ 未配置蓝牙地址，使用模拟设备")
                    self.device = MockPulseDevice(sampling_rate)
                else:
                    self.device = BluetoothPulseDevice(bt_address, sampling_rate)
                    logger.info(f"✅ 脉诊服务初始化: 蓝牙设备 {bt_address}")
            else:
                logger.error(f"未知设备类型: {device_type}")
                self.device = None
        except Exception as e:
            logger.error(f"❌ 设备初始化失败: {e}")
            self.device = None

    def connect_device(self) -> Dict:
        """连接设备"""
        if not self.device:
            return {
                "success": False,
                "error": "设备未初始化"
            }

        try:
            success = self.device.connect()

            if success:
                device_info = self.device.get_device_info()
                return {
                    "success": True,
                    "message": "设备连接成功",
                    "device_info": device_info
                }
            else:
                return {
                    "success": False,
                    "error": "设备连接失败"
                }
        except Exception as e:
            logger.error(f"连接设备异常: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def disconnect_device(self) -> Dict:
        """断开设备"""
        if not self.device:
            return {
                "success": False,
                "error": "设备未初始化"
            }

        try:
            success = self.device.disconnect()

            if success:
                return {
                    "success": True,
                    "message": "设备已断开"
                }
            else:
                return {
                    "success": False,
                    "error": "设备断开失败"
                }
        except Exception as e:
            logger.error(f"断开设备异常: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def start_recording(self, patient_id: str, duration: int = None) -> Dict:
        """
        开始脉诊录制

        Args:
            patient_id: 患者ID
            duration: 录制时长(秒)，None表示手动停止

        Returns:
            结果字典
        """
        if not self.device or not self.device.is_connected():
            return {
                "success": False,
                "error": "设备未连接"
            }

        if self.current_recording_id:
            return {
                "success": False,
                "error": "已有录制任务进行中"
            }

        try:
            # 生成录制ID
            recording_id = f"pulse_{uuid.uuid4().hex[:8]}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"

            # 重置录制数据
            self.current_recording_id = recording_id
            self.current_patient_id = patient_id
            self.recording_data = []
            self.recording_start_time = datetime.now()

            # 开始采集
            success = self.device.start_recording(self._on_data_received)

            if not success:
                self.current_recording_id = None
                self.current_patient_id = None
                return {
                    "success": False,
                    "error": "启动录制失败"
                }

            # 如果指定了时长，启动定时器
            if duration:
                import threading
                timer = threading.Timer(duration, self._auto_stop_recording)
                timer.daemon = True
                timer.start()

            logger.info(f"🎙️ 开始脉诊录制 - 患者: {patient_id}, ID: {recording_id}")

            return {
                "success": True,
                "recording_id": recording_id,
                "patient_id": patient_id,
                "start_time": self.recording_start_time.isoformat(),
                "duration": duration
            }

        except Exception as e:
            logger.error(f"开始录制异常: {e}")
            self.current_recording_id = None
            self.current_patient_id = None
            return {
                "success": False,
                "error": str(e)
            }

    def _on_data_received(self, timestamp: float, amplitude: float):
        """数据接收回调"""
        if self.current_recording_id:
            self.recording_data.append((timestamp, amplitude))

    def _auto_stop_recording(self):
        """自动停止录制"""
        if self.current_recording_id:
            logger.info("⏱️ 录制时长到达，自动停止")
            self.stop_recording()

    def stop_recording(self) -> Dict:
        """停止脉诊录制"""
        if not self.current_recording_id:
            return {
                "success": False,
                "error": "没有进行中的录制任务"
            }

        try:
            # 停止设备采集
            self.device.stop_recording()

            end_time = datetime.now()
            duration = (end_time - self.recording_start_time).total_seconds()

            # 创建 PulseData 对象
            waveforms = [
                PulseWaveform(timestamp=t, amplitude=a)
                for t, a in self.recording_data
            ]

            pulse_data = PulseData(
                patient_id=self.current_patient_id,
                recording_id=self.current_recording_id,
                start_time=self.recording_start_time.isoformat(),
                end_time=end_time.isoformat(),
                duration=duration,
                sampling_rate=self.config.get("sampling_rate", 100),
                waveform=waveforms,
                device_type=self.device.get_device_info()["device_type"]
            )

            # 计算基本指标
            if len(self.recording_data) >= 100:
                analyzer = PulseAnalyzer()
                analysis = analyzer.analyze_pulse(
                    self.recording_data,
                    self.config.get("sampling_rate", 100)
                )

                if analysis.get("success"):
                    metrics = analysis.get("metrics", {})
                    pulse_data.heart_rate = metrics.get("heart_rate")
                    pulse_data.heart_rate_variability = metrics.get("heart_rate_variability")

            # 保存记录
            self.pulse_records[self.current_recording_id] = pulse_data

            logger.info(
                f"⏹️ 录制完成 - ID: {self.current_recording_id}, 时长: {duration:.1f}秒, 数据点: {len(self.recording_data)}")

            result = {
                "success": True,
                "recording_id": self.current_recording_id,
                "patient_id": self.current_patient_id,
                "duration": duration,
                "data_points": len(self.recording_data),
                "heart_rate": pulse_data.heart_rate,
                "heart_rate_variability": pulse_data.heart_rate_variability
            }

            # 重置当前状态
            self.current_recording_id = None
            self.current_patient_id = None
            self.recording_data = []

            return result

        except Exception as e:
            logger.error(f"停止录制异常: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def get_recording_status(self) -> Dict:
        """获取当前录制状态"""
        if not self.current_recording_id:
            return {
                "is_recording": False
            }

        elapsed = (datetime.now() - self.recording_start_time).total_seconds()

        return {
            "is_recording": True,
            "recording_id": self.current_recording_id,
            "patient_id": self.current_patient_id,
            "elapsed_time": elapsed,
            "data_points": len(self.recording_data)
        }

    def analyze_pulse_data(self, recording_id: str) -> Dict:
        """
        分析脉诊数据

        Args:
            recording_id: 录制ID

        Returns:
            分析结果
        """
        if recording_id not in self.pulse_records:
            return {
                "success": False,
                "error": "录制记录不存在"
            }

        try:
            pulse_data = self.pulse_records[recording_id]

            # 提取波形数据
            waveform_tuples = [
                (w.timestamp, w.amplitude) for w in pulse_data.waveform
            ]

            if not waveform_tuples:
                return {
                    "success": False,
                    "error": "波形数据为空"
                }

            # 分析脉象
            analysis_result = self.analyzer.analyze_pulse(
                waveform_tuples,
                pulse_data.sampling_rate
            )

            if not analysis_result.get("success"):
                return analysis_result

            # 创建 PulseAnalysisResult
            result = PulseAnalysisResult(
                success=True,
                pulse_type=analysis_result["pulse_type"],
                pulse_position=analysis_result["pulse_position"],
                pulse_rate=analysis_result["pulse_rate"],
                pulse_rhythm=analysis_result["pulse_rhythm"],
                pulse_strength=analysis_result["pulse_strength"],
                pulse_shape=analysis_result["pulse_shape"],
                tcm_description=analysis_result["tcm_description"],
                clinical_analysis=analysis_result["clinical_analysis"],
                metrics=analysis_result["metrics"],
                pulse_data_id=recording_id
            )

            logger.info(f"✅ 脉象分析完成 - {recording_id}: {result.pulse_type}")

            return result.to_dict()

        except Exception as e:
            logger.error(f"分析脉诊数据异常: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def get_pulse_data(self, recording_id: str) -> Optional[Dict]:
        """获取脉诊数据"""
        if recording_id not in self.pulse_records:
            return None

        return self.pulse_records[recording_id].to_dict()

    def get_waveform_data(self, recording_id: str,
                          start_time: float = None,
                          end_time: float = None) -> Dict:
        """
        获取波形数据（用于前端绘图）

        Args:
            recording_id: 录制ID
            start_time: 开始时间(秒)
            end_time: 结束时间(秒)

        Returns:
            波形数据
        """
        if recording_id not in self.pulse_records:
            return {
                "success": False,
                "error": "录制记录不存在"
            }

        try:
            pulse_data = self.pulse_records[recording_id]
            waveform = pulse_data.waveform

            # 时间范围过滤
            if start_time is not None or end_time is not None:
                filtered = []
                for w in waveform:
                    if start_time and w.timestamp < start_time:
                        continue
                    if end_time and w.timestamp > end_time:
                        continue
                    filtered.append(w)
                waveform = filtered

            # 转换为前端友好格式
            data_points = [
                {"t": w.timestamp, "v": w.amplitude}
                for w in waveform
            ]

            return {
                "success": True,
                "recording_id": recording_id,
                "patient_id": pulse_data.patient_id,
                "sampling_rate": pulse_data.sampling_rate,
                "data_points": data_points,
                "total_points": len(data_points)
            }

        except Exception as e:
            logger.error(f"获取波形数据异常: {e}")
            return {
                "success": False,
                "error": str(e)
            }

    def delete_recording(self, recording_id: str) -> Dict:
        """删除录制记录"""
        if recording_id not in self.pulse_records:
            return {
                "success": False,
                "error": "录制记录不存在"
            }

        del self.pulse_records[recording_id]
        logger.info(f"🗑️ 删除脉诊记录: {recording_id}")

        return {
            "success": True,
            "message": "记录已删除"
        }

    def list_recordings(self, patient_id: str = None) -> List[Dict]:
        """列出录制记录"""
        recordings = []

        for recording_id, pulse_data in self.pulse_records.items():
            if patient_id and pulse_data.patient_id != patient_id:
                continue

            recordings.append({
                "recording_id": recording_id,
                "patient_id": pulse_data.patient_id,
                "start_time": pulse_data.start_time,
                "duration": pulse_data.duration,
                "data_points": len(pulse_data.waveform),
                "heart_rate": pulse_data.heart_rate,
                "device_type": pulse_data.device_type
            })

        return recordings

    def is_available(self) -> bool:
        """检查服务是否可用"""
        return self.device is not None

    def get_device_status(self) -> Dict:
        """获取设备状态"""
        if not self.device:
            return {
                "available": False,
                "error": "设备未初始化"
            }

        return {
            "available": True,
            "connected": self.device.is_connected(),
            "device_info": self.device.get_device_info() if self.device else {},
            "is_recording": self.current_recording_id is not None
        }