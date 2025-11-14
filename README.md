# 中医语音问诊系统 v3.0

基于DeepSeek API和Whisper的中医智能问诊系统，支持文字和语音双模式交互。

## ✨ 特性

- 🎤 **语音识别**: 使用Whisper模型实现高精度中文ASR
- 🔊 **语音合成**: 基于pyttsx3的TTS引擎
- 🤖 **智能对话**: DeepSeek API驱动的多轮问诊
- 🧠 **知识图谱**: 可选的Neo4j中医知识库支持
- 📊 **完整性评估**: 自动评估问诊信息收集完整度
- 🎯 **双模式API**: 支持文字(v1)和音频(v2)两种交互方式

## 📁 项目结构

```
tcm_voice_diagnosis/
├── main.py                      # 应用入口
├── requirements.txt             # 依赖清单
├── README.md                    # 项目文档
│
├── config/                      # 配置模块
│   └── settings.py             # 统一配置
│
├── core/                        # 核心业务
│   ├── models.py               # 数据模型
│   ├── conversation.py         # 对话管理
│   └── diagnosis.py            # 诊断逻辑
│
├── services/                    # 服务层
│   ├── llm_service.py          # LLM服务
│   ├── speech_service.py       # 语音服务
│   └── knowledge_service.py    # 知识图谱
│
├── api/                         # API层
│   ├── app.py                  # Flask应用
│   └── routes/                 # 路由
│       ├── health.py           # 健康检查
│       ├── conversation_text.py # 文字API
│       └── conversation_audio.py # 音频API
│
└── utils/                       # 工具模块
    ├── logger.py               # 日志工具
    └── audio_converter.py      # 音频转换
```

## 🚀 快速开始

### 1. 环境准备

```bash
# 克隆项目
git clone <repository-url>
cd tcm_voice_diagnosis

# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
source venv/bin/activate  # Linux/Mac
venv\Scripts\activate     # Windows

# 安装依赖
pip install -r requirements.txt
```

### 2. 配置

在启动前，可以通过环境变量配置系统：

```bash
# 必需配置
export LLM_API_KEY="your-deepseek-api-key"
export LLM_BASE_URL="https://api.deepseek.com"
export LLM_MODEL="deepseek-chat"

# 可选配置
export HOST="0.0.0.0"
export PORT="8888"
export WHISPER_MODEL="base"  # tiny/base/small/medium/large
export NEO4J_ENABLED="false"  # 禁用知识图谱
```

### 3. 运行

```bash
python main.py
```

服务器将在 `http://localhost:8888` 启动。

## 📡 API接口

### 健康检查

```bash
GET /api/health
GET /api/status
GET /api/ping
```

### 文字对话API (v1)

```bash
# 开始对话
POST /api/conversation/start
Content-Type: application/json
{
  "initial_complaint": "我最近头痛"
}

# 处理回复
POST /api/conversation/process
{
  "patient_id": "patient_xxx",
  "patient_input": "晚上睡不好"
}

# 获取诊断
GET /api/conversation/diagnosis?patient_id=patient_xxx

# 会话管理
GET /api/conversation/sessions
DELETE /api/conversation/delete/<patient_id>
```

### 音频对话API (v2)

```bash
# 开始对话 (上传音频)
POST /api/v2/conversation/start
Content-Type: multipart/form-data
audio: <audio file>

# 处理回复 (上传音频)
POST /api/v2/conversation/process
Content-Type: multipart/form-data
patient_id: patient_xxx
audio: <audio file>

# 获取诊断 (返回音频)
GET /api/v2/conversation/diagnosis?patient_id=patient_xxx
```

**注意**: v2 API返回的音频文件在HTTP响应头`X-Response-Data`中包含Base64编码的JSON数据。

## 🔧 配置说明

### LLM配置

- `LLM_API_KEY`: DeepSeek API密钥
- `LLM_BASE_URL`: API地址
- `LLM_MODEL`: 模型名称
- `LLM_TEMPERATURE`: 生成温度 (默认0.3)
- `LLM_MAX_TOKENS`: 最大token数 (默认2000)

### 语音配置

- `WHISPER_MODEL`: Whisper模型大小
  - `tiny`: 最快，精度较低
  - `base`: 推荐，平衡速度和精度
  - `small`: 更高精度
  - `medium`: 生产环境推荐
  - `large`: 最高精度
- `TTS_RATE`: 语速 (默认200)
- `TTS_VOLUME`: 音量 (默认0.9)

### 知识图谱配置

- `NEO4J_ENABLED`: 是否启用知识图谱
- `NEO4J_URI`: Neo4j连接地址
- `NEO4J_USER`: 用户名
- `NEO4J_PASSWORD`: 密码

## 🏗️ 架构设计

### 分层架构

```
API层 (Flask路由)
    ↓
核心业务层 (对话管理/诊断引擎)
    ↓
服务层 (LLM/语音/知识图谱)
    ↓
工具层 (日志/音频转换)
```

### 设计原则

- **高内聚**: 每个模块职责单一，内部逻辑紧密相关
- **低耦合**: 模块间通过接口交互，依赖注入
- **可扩展**: 易于添加新功能和替换实现
- **可测试**: 每个组件可独立测试

## 🔍 故障排除

### Whisper模型下载慢

```bash
# 手动指定镜像
export HF_ENDPOINT=https://hf-mirror.com
```

### TTS无声音

```bash
# Linux
sudo apt-get install espeak espeak-data

# macOS
# 系统偏好设置 > 辅助功能 > 朗读内容 > 安装中文语音
```

### 内存不足

使用更小的Whisper模型:
```bash
export WHISPER_MODEL=tiny
```

### GPU支持

安装CUDA版本的PyTorch:
```bash
pip install torch torchvision torchaudio --index-url https://download.pytorch.org/whl/cu118
```

## 📝 开发指南

### 添加新的API端点

1. 在`api/routes/`创建新的Blueprint
2. 在`api/app.py`的`_register_routes`中注册
3. 使用依赖注入获取所需服务

### 添加新的服务

1. 在`services/`创建新的服务类
2. 在`api/app.py`的`create_app`中初始化
3. 通过`app.config["SERVICES"]`注入到路由

### 修改数据模型

1. 在`core/models.py`更新数据类
2. 更新相关的服务和业务逻辑
3. 确保向后兼容

## 📄 许可证

MIT License

## 👥 贡献

欢迎提交Issue和Pull Request！

## 📧 联系方式

如有问题，请提交Issue或联系维护者。