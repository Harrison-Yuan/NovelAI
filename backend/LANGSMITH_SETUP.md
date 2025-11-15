# LangSmith 接入指南

LangSmith 是 LangChain 官方提供的追踪、调试和监控工具，可以帮助你更好地理解和优化 LangGraph/LangChain 应用。

## 1. 获取 LangSmith API Key

1. 访问 [https://smith.langchain.com](https://smith.langchain.com)
2. 使用 GitHub 或 Google 账号登录
3. 进入 **Settings** → **API Keys**
4. 点击 **Create API Key**
5. 复制生成的 API Key

## 2. 配置环境变量

在 `.env` 文件中添加以下配置：

```bash
# LangSmith API Key
LANGCHAIN_API_KEY=your-langsmith-api-key-here

# 启用追踪
LANGCHAIN_TRACING_V2=true

# 项目名称（可自定义）
LANGCHAIN_PROJECT=ainovel-backend

# API 端点（可选，默认为官方端点）
LANGCHAIN_ENDPOINT=https://api.smith.langchain.com
```

## 3. 安装依赖

```bash
cd backend
uv sync
```

这会自动安装 `langsmith>=0.1.0` 包。

## 4. 启动应用

```bash
./start-dev.sh
```

启动时会看到以下提示：

```
✅ LangSmith 追踪已启用
   - 项目名称: ainovel-backend
   - 追踪状态: true
```

## 5. 查看追踪数据

1. 访问 [https://smith.langchain.com](https://smith.langchain.com)
2. 选择你的项目（如 `ainovel-backend`）
3. 查看所有 LangGraph/LangChain 调用的详细追踪信息

## 6. 功能特性

### 自动追踪

所有使用 LangChain/LangGraph 的代码都会自动被追踪，包括：

- **Agent 执行流程**：查看每个节点的输入输出
- **LLM 调用**：查看所有 LLM 请求和响应
- **工具调用**：追踪工具的使用情况
- **错误信息**：捕获和分析错误

### 性能监控

- **延迟分析**：查看每个步骤的耗时
- **Token 使用**：统计 Token 消耗
- **成本分析**：计算 API 调用成本

### 调试功能

- **输入输出查看**：查看每个节点的详细数据
- **错误追踪**：快速定位问题
- **版本对比**：比较不同版本的性能

## 7. 编程式控制

### 临时禁用追踪

```python
from app.core.langsmith_config import disable_langsmith, enable_langsmith

# 禁用追踪
disable_langsmith()

# 执行不需要追踪的代码
# ...

# 重新启用追踪
enable_langsmith()
```

### 获取配置信息

```python
from app.core.langsmith_config import get_langsmith_config

config = get_langsmith_config()
print(config)
# {
#     'enabled': True,
#     'project': 'ainovel-backend',
#     'endpoint': 'https://api.smith.langchain.com',
#     'api_key_configured': True
# }
```

### 为特定功能使用不同项目

```python
import os

# 临时切换项目
original_project = os.environ.get('LANGCHAIN_PROJECT')
os.environ['LANGCHAIN_PROJECT'] = 'ainovel-chat-feature'

# 执行代码...

# 恢复原项目
os.environ['LANGCHAIN_PROJECT'] = original_project
```

## 8. 最佳实践

### 1. 使用有意义的项目名称

```bash
# 开发环境
LANGCHAIN_PROJECT=ainovel-dev

# 生产环境
LANGCHAIN_PROJECT=ainovel-prod

# 特定功能
LANGCHAIN_PROJECT=ainovel-chat-agent
```

### 2. 添加自定义标签

```python
from langsmith import traceable

@traceable(
    run_type="chain",
    name="generate_novel_outline",
    tags=["outline", "generation"]
)
def generate_outline(prompt: str):
    # 你的代码
    pass
```

### 3. 记录用户反馈

```python
from langsmith import Client

client = Client()

# 记录用户反馈
client.create_feedback(
    run_id="run-id-here",
    key="user_rating",
    score=5,
    comment="生成的内容很好"
)
```

### 4. 生产环境配置

在生产环境中，建议：

```bash
# 只在需要调试时启用
LANGCHAIN_TRACING_V2=false

# 或使用采样（只追踪部分请求）
# 需要在代码中实现采样逻辑
```

## 9. 故障排查

### 追踪未生效

1. 检查 API Key 是否正确
2. 确认 `LANGCHAIN_TRACING_V2=true`
3. 查看启动日志是否有错误信息

### 网络问题

如果无法连接到 LangSmith：

```bash
# 检查网络连接
curl https://api.smith.langchain.com/info

# 使用代理（如需要）
export HTTP_PROXY=http://your-proxy:port
export HTTPS_PROXY=http://your-proxy:port
```

### 数据未显示

- 等待几秒钟，数据可能有延迟
- 刷新 LangSmith 页面
- 检查项目名称是否正确

## 10. 更多资源

- [LangSmith 官方文档](https://docs.smith.langchain.com/)
- [LangSmith Python SDK](https://github.com/langchain-ai/langsmith-sdk)
- [LangChain 追踪指南](https://python.langchain.com/docs/langsmith/walkthrough)

## 11. 安全注意事项

⚠️ **重要提示**：

1. **不要提交 API Key**：确保 `.env` 文件在 `.gitignore` 中
2. **生产环境**：使用环境变量或密钥管理服务
3. **数据隐私**：LangSmith 会记录所有输入输出，注意敏感数据
4. **访问控制**：在 LangSmith 中设置团队权限

## 12. 示例：追踪 Agent 执行

```python
from langgraph.graph import StateGraph
from langsmith import traceable

# Agent 会自动被追踪
@traceable(name="novel_generation_agent")
async def run_agent(state):
    # 你的 agent 代码
    pass

# 在 LangSmith 中你会看到：
# - Agent 的完整执行流程
# - 每个节点的输入输出
# - LLM 调用详情
# - 执行时间和成本
```

现在你已经成功接入 LangSmith！🎉
