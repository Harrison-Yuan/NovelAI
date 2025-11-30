# 混合架构设计指南

## 📋 当前外部服务依赖分析

### ✅ 完全本地（无需外部服务）

1. **登录鉴权**
   - ✅ 使用 JWT Token，完全本地验证
   - ✅ 用户数据存储在本地 SQLite 数据库
   - ✅ 不需要外部服务器

2. **核心数据存储**
   - ✅ 作品、章节、角色等数据存储在本地
   - ✅ SQLite 数据库（`~/.novelai/novelai.db`）
   - ✅ 向量索引存储在本地（Faiss）

### 🌐 需要外部服务（API 调用）

1. **向量模型（Embedding）**
   - 🌐 OpenAI Embedding API（`text-embedding-3-large`）
   - 🌐 DeepSeek Embedding API
   - 📍 位置：`backend/app/services/search/openai_embedding_service.py`
   - 📍 位置：`backend/app/services/search/deepseek_service.py`

2. **LLM 调用**
   - 🌐 DeepSeek Chat API（`deepseek-chat`）
   - 🌐 OpenAI Chat API（可选）
   - 📍 位置：`backend/app/llm/deepseek.py`
   - 📍 位置：`backend/app/llm/openai.py`

3. **其他可选服务**
   - 🌐 LangSmith（追踪和监控，可选）
   - 🌐 邮件服务（Resend API，可选）

---

## 🏗️ 架构方案对比

### 方案 1：完全本地 + 直接 API 调用（当前方案）✅

**架构**：
```
用户电脑
├─ Electron 应用
│  ├─ 前端界面
│  └─ 后端服务（本地）
│     ├─ 核心数据（本地 SQLite）
│     ├─ 向量索引（本地 Faiss）
│     └─ 外部 API 调用（直接从客户端发起）
│        ├─ OpenAI Embedding API
│        ├─ DeepSeek Chat API
│        └─ 其他 API
```

**优点**：
- ✅ **简单直接**：不需要额外的服务器
- ✅ **低延迟**：直接调用 API，无中间层
- ✅ **成本低**：不需要维护服务器
- ✅ **用户控制**：用户自己管理 API Key
- ✅ **隐私保护**：API Key 存储在用户本地

**缺点**：
- ❌ **API Key 管理**：用户需要自己配置 API Key
- ❌ **无法统一管理**：无法集中控制 API 使用
- ❌ **无法缓存**：每个用户独立调用，无法共享缓存
- ❌ **成本分散**：每个用户独立承担 API 成本

**适用场景**：
- 个人桌面应用
- 用户愿意自己管理 API Key
- 不需要统一管理或监控

---

### 方案 2：混合架构（推荐）⭐

**架构**：
```
用户电脑                   服务器
├─ Electron 应用 ───────→ ├─ API 代理服务
│  ├─ 前端界面            │  ├─ 统一 API Key 管理
│  └─ 后端服务（本地）    │  ├─ 请求代理和转发
│     ├─ 核心数据（本地） │  ├─ 缓存和限流
│     ├─ 向量索引（本地） │  └─ 使用统计和监控
│     └─ 外部 API 调用 ──→│     ├─ OpenAI API
│        （通过服务器代理）│     ├─ DeepSeek API
│                         │     └─ 其他 API
```

**优点**：
- ✅ **统一管理**：API Key 统一管理，用户无需配置
- ✅ **成本控制**：可以统一计费和限流
- ✅ **缓存优化**：服务器可以缓存常用请求
- ✅ **监控统计**：可以监控 API 使用情况
- ✅ **安全性**：API Key 不暴露给客户端
- ✅ **灵活切换**：可以轻松切换 API 提供商

**缺点**：
- ❌ **需要服务器**：需要部署和维护服务器
- ❌ **增加延迟**：多了一层代理，略有延迟
- ❌ **服务器成本**：需要承担服务器和 API 成本

**适用场景**：
- 商业产品
- 需要统一管理 API 使用
- 需要监控和统计
- 需要控制成本

---

### 方案 3：完全远程（不推荐）

**架构**：
```
用户电脑                   服务器
├─ Electron 应用 ───────→ ├─ 完整后端服务
│  └─ 前端界面            │  ├─ 数据库（PostgreSQL）
│                         │  ├─ 向量索引（远程）
│                         │  └─ 所有业务逻辑
```

**缺点**：
- ❌ 必须联网
- ❌ 数据隐私问题
- ❌ 不适合桌面应用

---

## 🎯 推荐方案：混合架构（渐进式）

### 阶段 1：当前方案（完全本地 + 直接 API 调用）

**适合**：
- ✅ 开发阶段
- ✅ 个人使用
- ✅ MVP 验证

**实现**：
- 用户自己配置 API Key（环境变量或配置文件）
- 后端直接从客户端调用外部 API

### 阶段 2：可选服务器代理（混合架构）

**适合**：
- ✅ 商业发布
- ✅ 需要统一管理
- ✅ 需要监控和统计

**实现**：
- 保留本地后端（核心数据、向量索引）
- 外部 API 调用可以选择：
  - **模式 A**：直接调用（用户自己配置 API Key）
  - **模式 B**：通过服务器代理（统一管理 API Key）

**配置示例**：
```python
# backend/app/core/settings.py
API_PROXY_MODE = "direct"  # "direct" 或 "proxy"
API_PROXY_URL = "https://api.yourdomain.com"  # 代理服务器地址
```

---

## 🔧 实现建议

### 1. 保持当前架构（阶段 1）

**当前实现已经很好**：
- ✅ 核心数据完全本地
- ✅ 外部 API 调用直接从客户端发起
- ✅ 用户自己管理 API Key

**无需修改**，除非需要：
- 统一管理 API Key
- 监控 API 使用
- 控制成本

### 2. 添加可选代理模式（阶段 2）

如果需要添加服务器代理，建议：

#### 2.1 创建 API 代理服务

**新文件**：`backend/app/services/api_proxy.py`

```python
class APIProxyService:
    """API 代理服务"""
    
    def __init__(self, mode: str = "direct"):
        self.mode = mode  # "direct" 或 "proxy"
        self.proxy_url = os.getenv("API_PROXY_URL", "")
    
    async def call_embedding_api(self, text: str):
        """调用向量 API"""
        if self.mode == "proxy":
            # 通过服务器代理
            return await self._call_via_proxy("/api/embedding", {"text": text})
        else:
            # 直接调用
            return await self._call_direct(text)
    
    async def call_llm_api(self, messages: list):
        """调用 LLM API"""
        if self.mode == "proxy":
            return await self._call_via_proxy("/api/llm", {"messages": messages})
        else:
            return await self._call_direct(messages)
```

#### 2.2 修改现有服务

**修改**：`backend/app/services/search/openai_embedding_service.py`

```python
from app.services.api_proxy import APIProxyService

class OpenAIEmbeddingService:
    def __init__(self):
        self.proxy = APIProxyService(mode=API_PROXY_MODE)
        # ... 其他初始化
    
    async def get_embedding(self, text: str):
        if self.proxy.mode == "proxy":
            return await self.proxy.call_embedding_api(text)
        else:
            # 原有逻辑
            ...
```

#### 2.3 服务器端实现（可选）

如果需要服务器代理，创建独立的代理服务：

```python
# proxy_server/main.py
from fastapi import FastAPI
import httpx

app = FastAPI()

@app.post("/api/embedding")
async def proxy_embedding(request: dict):
    """代理 OpenAI Embedding API"""
    async with httpx.AsyncClient() as client:
        response = await client.post(
            "https://api.openai.com/v1/embeddings",
            headers={"Authorization": f"Bearer {OPENAI_API_KEY}"},
            json=request
        )
        return response.json()
```

---

## 📊 决策矩阵

| 需求 | 完全本地 | 混合架构 |
|------|---------|---------|
| 开发阶段 | ✅ 推荐 | ❌ 过度设计 |
| 个人使用 | ✅ 推荐 | ❌ 不需要 |
| 商业发布 | ⚠️ 可接受 | ✅ 推荐 |
| 统一管理 | ❌ 不支持 | ✅ 支持 |
| 成本控制 | ❌ 不支持 | ✅ 支持 |
| 监控统计 | ❌ 不支持 | ✅ 支持 |
| 用户隐私 | ✅ 最好 | ⚠️ 一般 |
| 实现复杂度 | ✅ 简单 | ⚠️ 中等 |

---

## 🚀 建议

### 对于你的项目（小说创作工具）

**当前阶段：保持完全本地架构** ✅

**理由**：
1. **开发阶段**：不需要过度设计
2. **个人使用**：用户自己管理 API Key 更灵活
3. **数据隐私**：核心数据完全本地，符合创作工具的需求
4. **简单高效**：直接调用 API，无中间层延迟

**未来扩展：可选代理模式**（如果需要）

**何时添加服务器代理**：
- 需要统一管理 API Key
- 需要监控和统计 API 使用
- 需要控制成本（限流、缓存）
- 准备商业发布

**实现方式**：
- 保留现有架构
- 添加可选的代理模式
- 用户可以选择使用代理或直接调用

---

## 📝 总结

1. **当前架构很好**：完全本地 + 直接 API 调用，适合开发和个人使用
2. **无需立即修改**：除非有明确的商业需求
3. **未来可扩展**：可以添加可选的服务器代理模式
4. **核心数据本地**：作品、章节等数据始终存储在用户本地
5. **外部服务调用**：可以根据需要选择直接调用或通过代理

**关键点**：
- ✅ 核心数据（作品、章节）→ 完全本地
- ✅ 向量索引 → 完全本地
- 🌐 外部 API（LLM、Embedding）→ 可以直接调用，也可以选择代理

