# LLM 模型统一配置指南

## 概述

系统支持通过环境变量统一配置所有 LLM 调用的默认模型，同时保留前端动态切换的能力。

## 配置方式

### 1. 环境变量配置（推荐）

在 `backend/.env` 文件中配置：

```bash
# ==================== LLM 模型配置 ====================
# 默认使用的模型 (deepseek, gpt-4o, gpt-4, gpt-3.5-turbo)
DEFAULT_LLM_MODEL=deepseek

# DeepSeek 配置
DEEPSEEK_API_KEY=your-deepseek-api-key
DEEPSEEK_BASE_URL=https://api.deepseek.com
DEEPSEEK_MODEL=deepseek-chat

# OpenAI 配置
OPENAI_API_KEY=your-openai-api-key
OPENAI_BASE_URL=https://api.openai.com/v1
OPENAI_MODEL=gpt-4o
```

### 2. 支持的模型

| 模型名称 | 提供商 | 说明 |
|---------|--------|------|
| `deepseek` | DeepSeek | DeepSeek Chat 模型（默认） |
| `gpt-4o` | OpenAI | GPT-4o 模型 |
| `gpt-4` | OpenAI | GPT-4 模型 |
| `gpt-3.5-turbo` | OpenAI | GPT-3.5 Turbo 模型 |

## 使用场景

### 场景 1：全局切换到 GPT-4o

**需求**：所有 Agent 调用默认使用 GPT-4o

**配置**：
```bash
DEFAULT_LLM_MODEL=gpt-4o
OPENAI_API_KEY=your-openai-api-key
```

**效果**：
- ✅ 所有 Agent 节点默认使用 GPT-4o
- ✅ 前端不选择模型时，使用 GPT-4o
- ✅ 前端仍可手动切换到其他模型

### 场景 2：全局使用 DeepSeek

**需求**：所有 Agent 调用默认使用 DeepSeek（默认配置）

**配置**：
```bash
DEFAULT_LLM_MODEL=deepseek
DEEPSEEK_API_KEY=your-deepseek-api-key
```

**效果**：
- ✅ 所有 Agent 节点默认使用 DeepSeek
- ✅ 前端不选择模型时，使用 DeepSeek
- ✅ 前端仍可手动切换到 GPT-4o

### 场景 3：前端动态切换

**需求**：用户根据需要在前端切换模型

**配置**：
```bash
# 配置两个模型的 API Key
DEFAULT_LLM_MODEL=deepseek
DEEPSEEK_API_KEY=your-deepseek-api-key
OPENAI_API_KEY=your-openai-api-key
```

**使用**：
1. 在前端输入框下方选择模型
2. 选择 "DeepSeek" 或 "GPT-4o"
3. 发送消息，Agent 使用选中的模型

## 配置优先级

```
前端选择 > 环境变量 DEFAULT_LLM_MODEL > 默认值 (deepseek)
```

**示例**：
1. 环境变量：`DEFAULT_LLM_MODEL=gpt-4o`
2. 前端不选择：使用 GPT-4o ✅
3. 前端选择 DeepSeek：使用 DeepSeek ✅

## 配置文件

### 核心配置类

`backend/app/core/llm_config.py`

```python
class LLMConfig:
    # 默认模型
    DEFAULT_MODEL = os.getenv("DEFAULT_LLM_MODEL", "deepseek")
    
    # 模型映射
    MODEL_MAPPING = {
        "deepseek": {...},
        "gpt-4o": {...},
        "gpt-4": {...},
        "gpt-3.5-turbo": {...},
    }
```

### LLM 工厂

`backend/app/llm/factory.py`

```python
def get_llm_provider(model: Optional[str] = None) -> LLMProvider:
    """
    获取 LLM 提供商实例
    
    Args:
        model: 模型名称，如果为 None，使用默认模型
    """
    if model is None:
        model = llm_config.get_default_model()
    
    # 返回对应的 LLM 实例
    ...
```

## Agent 节点集成

所有 Agent 节点都已集成统一配置：

```python
# 从上下文获取模型选择，如果没有则使用默认模型
model = context.get('model')  # None 会使用默认模型
llm = get_llm_provider(model)
```

**集成的节点**：
- ✅ `task_planner.py` - 任务规划
- ✅ `intent_analyzer.py` - 意图分析
- ✅ `output_streamer.py` - 输出生成
- ✅ `dynamic_planner.py` - 动态规划
- ✅ `tool_executor.py` - 工具执行

## 常见问题

### Q1: 如何快速切换所有调用到 GPT-4o？

**A**: 修改 `.env` 文件：
```bash
DEFAULT_LLM_MODEL=gpt-4o
```
重启后端即可。

### Q2: 前端切换模型后，是否需要刷新？

**A**: 不需要。模型切换立即生效，下一条消息就会使用新模型。

### Q3: 如何查看当前使用的模型？

**A**: 查看后端日志：
```
✅ 初始化 DeepSeek provider: deepseek-chat
✅ 初始化 OpenAI provider: gpt-4o
```

### Q4: 如何添加新模型？

**A**: 在 `llm_config.py` 的 `MODEL_MAPPING` 中添加配置：
```python
"gpt-4-turbo": {
    "provider": "openai",
    "model": "gpt-4-turbo",
    "api_key": OPENAI_API_KEY,
    "base_url": OPENAI_BASE_URL,
}
```

### Q5: 模型实例会重复创建吗？

**A**: 不会。系统使用缓存机制，每个模型只创建一次实例。

## 性能优化

### 实例缓存

```python
_llm_providers: dict[str, LLMProvider] = {}

# 第一次调用：创建实例并缓存
llm = get_llm_provider("gpt-4o")  # 创建

# 后续调用：直接返回缓存
llm = get_llm_provider("gpt-4o")  # 缓存
```

### 日志输出

```
使用默认模型: deepseek
✅ 初始化 DeepSeek provider: deepseek-chat
```

## 最佳实践

### 1. 开发环境

```bash
# 使用 DeepSeek（成本低）
DEFAULT_LLM_MODEL=deepseek
```

### 2. 生产环境

```bash
# 使用 GPT-4o（效果好）
DEFAULT_LLM_MODEL=gpt-4o
```

### 3. 混合使用

```bash
# 默认 DeepSeek，用户可切换到 GPT-4o
DEFAULT_LLM_MODEL=deepseek
DEEPSEEK_API_KEY=xxx
OPENAI_API_KEY=xxx
```

## 总结

- ✅ **统一配置**：通过 `DEFAULT_LLM_MODEL` 环境变量统一切换
- ✅ **灵活切换**：前端可动态选择模型
- ✅ **性能优化**：实例缓存，避免重复创建
- ✅ **完全集成**：所有 Agent 节点都支持
- ✅ **易于扩展**：添加新模型只需修改配置

现在你可以通过修改 `.env` 文件中的 `DEFAULT_LLM_MODEL` 来统一切换所有调用的模型！
