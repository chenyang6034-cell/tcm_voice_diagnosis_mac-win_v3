"""
脉诊设备接口 - 支持模拟和真实蓝牙设备
"""
import time
import threading
import numpy as np
from abc import ABC, abstractmethod
from typing import Optional, Callable, List
from datetime import datetime

from utils.logger import setup_logger

logger = setup_logger(__name__)


class PulseDeviceInterface(ABC):
    """脉诊设备抽象接口"""

    @abstractmethod
    def connect(self) -> bool:
        """连接设备"""
        pass

    @abstractmethod
    def disconnect(self) -> bool:
        """断开设备"""
        pass

    @abstractmethod
    def is_connected(self) -> bool:
        """检查是否连接"""
        pass

    @abstractmethod
    def start_recording(self, callback: Callable[[float, float], None]) -> bool:
        """
        开始采集数据

        Args:
            callback: 数据回调函数 callback(timestamp, amplitude)
        """
        pass

    @abstractmethod
    def stop_recording(self) -> bool:
        """停止采集"""
        pass

    @abstractmethod
    def get_device_info(self) -> dict:
        """获取设备信息"""
        pass


class MockPulseDevice(PulseDeviceInterface):
    """模拟脉诊设备 - 用于测试"""

    def __init__(self, sampling_rate: int = 100):
        self.sampling_rate = sampling_rate
        self.connected = False
        self.recording = False
        self.recording_thread = None
        self.callback = None

        # 模拟参数
        self.heart_rate = 72  # bpm
        self.amplitude_base = 100
        self.noise_level = 5

    def connect(self) -> bool:
        """模拟连接"""
        logger.info("🔌 模拟设备连接中...")
        time.sleep(0.5)  # 模拟连接延迟
        self.connected = True
        logger.info("✅ 模拟设备已连接")
        return True

    def disconnect(self) -> bool:
        """模拟断开"""
        if self.recording:
            self.stop_recording()
        self.connected = False
        logger.info("🔌 模拟设备已断开")
        return True

    def is_connected(self) -> bool:
        return self.connected

    def start_recording(self, callback: Callable[[float, float], None]) -> bool:
        """开始模拟数据采集"""
        if not self.connected:
            logger.error("设备未连接")
            return False

        if self.recording:
            logger.warning("已在录制中")
            return False

        self.callback = callback
        self.recording = True
        self.recording_thread = threading.Thread(target=self._recording_loop)
        self.recording_thread.daemon = True
        self.recording_thread.start()

        logger.info("🎙️ 开始模拟脉搏采集")
        return True

    def stop_recording(self) -> bool:
        """停止采集"""
        if not self.recording:
            return False

        self.recording = False
        if self.recording_thread:
            self.recording_thread.join(timeout=2)

        logger.info("⏹️ 停止模拟脉搏采集")
        return True

    def _recording_loop(self):
        """数据采集循环"""
        start_time = time.time()
        sample_index = 0

        while self.recording:
            current_time = time.time()
            elapsed = current_time - start_time

            # 生成模拟PPG波形
            # PPG波形特点: 快速上升 + 缓慢下降 + 重搏波
            heart_rate_hz = self.heart_rate / 60.0
            phase = (elapsed * heart_rate_hz) % 1.0

            # 主波(快速上升段)
            if phase < 0.2:
                amplitude = self.amplitude_base * (phase / 0.2)
            # 下降段
            elif phase < 0.5:
                amplitude = self.amplitude_base * (1 - (phase - 0.2) / 0.3 * 0.6)
            # 重搏波(降中峡)
            elif phase < 0.6:
                amplitude = self.amplitude_base * (0.4 + (phase - 0.5) * 0.4)
            # 继续下降
            else:
                amplitude = self.amplitude_base * (0.44 - (phase - 0.6) * 0.4)

            # 添加噪声
            noise = np.random.normal(0, self.noise_level)
            amplitude += noise

            # 回调数据
            if self.callback:
                self.callback(elapsed, amplitude)

            # 控制采样率
            sample_index += 1
            next_time = start_time + sample_index / self.sampling_rate
            sleep_time = next_time - time.time()
            if sleep_time > 0:
                time.sleep(sleep_time)

    def get_device_info(self) -> dict:
        """获取设备信息"""
        return {
            "device_type": "mock",
            "device_name": "Mock PPG Sensor",
            "sampling_rate": self.sampling_rate,
            "manufacturer": "Test",
            "firmware_version": "1.0.0"
        }


class BluetoothPulseDevice(PulseDeviceInterface):
    """真实蓝牙脉诊设备"""

    def __init__(self, bluetooth_address: str, sampling_rate: int = 100):
        self.bluetooth_address = bluetooth_address
        self.sampling_rate = sampling_rate
        self.connected = False
        self.recording = False
        self.callback = None

        # 蓝牙相关
        self.bt_socket = None
        self.recording_thread = None

        try:
            import bluetooth
            self.bluetooth_available = True
        except ImportError:
            self.bluetooth_available = False
            logger.warning("⚠️ pybluez未安装，蓝牙功能不可用")

    def connect(self) -> bool:
        """连接蓝牙设备"""
        if not self.bluetooth_available:
            logger.error("蓝牙库不可用")
            return False

        if not self.bluetooth_address:
            logger.error("未配置蓝牙地址")
            return False

        try:
            import bluetooth

            logger.info(f"🔌 连接蓝牙设备: {self.bluetooth_address}")

            # 创建蓝牙socket
            self.bt_socket = bluetooth.BluetoothSocket(bluetooth.RFCOMM)
            self.bt_socket.connect((self.bluetooth_address, 1))

            self.connected = True
            logger.info("✅ 蓝牙设备已连接")
            return True

        except Exception as e:
            logger.error(f"❌ 蓝牙连接失败: {e}")
            self.bt_socket = None
            return False

    def disconnect(self) -> bool:
        """断开蓝牙连接"""
        if self.recording:
            self.stop_recording()

        if self.bt_socket:
            try:
                self.bt_socket.close()
            except:
                pass
            self.bt_socket = None

        self.connected = False
        logger.info("🔌 蓝牙设备已断开")
        return True

    def is_connected(self) -> bool:
        return self.connected and self.bt_socket is not None

    def start_recording(self, callback: Callable[[float, float], None]) -> bool:
        """开始采集真实数据"""
        if not self.is_connected():
            logger.error("设备未连接")
            return False

        if self.recording:
            logger.warning("已在录制中")
            return False

        self.callback = callback
        self.recording = True
        self.recording_thread = threading.Thread(target=self._recording_loop)
        self.recording_thread.daemon = True
        self.recording_thread.start()

        logger.info("🎙️ 开始脉搏数据采集")
        return True

    def stop_recording(self) -> bool:
        """停止采集"""
        if not self.recording:
            return False

        self.recording = False
        if self.recording_thread:
            self.recording_thread.join(timeout=2)

        logger.info("⏹️ 停止脉搏数据采集")
        return True

    def _recording_loop(self):
        """数据采集循环 - 从蓝牙接收数据"""
        start_time = time.time()
        buffer = b""

        while self.recording and self.bt_socket:
            try:
                # 从蓝牙接收数据
                # 假设设备发送格式: 每个样本4字节(float32)
                data = self.bt_socket.recv(1024)
                buffer += data

                # 解析数据包
                while len(buffer) >= 4:
                    # 提取一个float值
                    amplitude_bytes = buffer[:4]
                    buffer = buffer[4:]

                    amplitude = np.frombuffer(amplitude_bytes, dtype=np.float32)[0]
                    elapsed = time.time() - start_time

                    # 回调数据
                    if self.callback:
                        self.callback(elapsed, float(amplitude))

            except Exception as e:
                logger.error(f"数据接收错误: {e}")
                break

    def get_device_info(self) -> dict:
        """获取设备信息"""
        return {
            "device_type": "bluetooth",
            "device_name": "Bluetooth PPG Sensor",
            "bluetooth_address": self.bluetooth_address,
            "sampling_rate": self.sampling_rate,
            "manufacturer": "Unknown",
            "firmware_version": "Unknown"
        }