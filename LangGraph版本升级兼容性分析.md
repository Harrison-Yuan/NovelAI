# LangGraph 版本升级兼容性分析

## 问题诊断

### 当前状态
```
langchain                   1.0.5
langchain-core              1.0.4
langchain-community         0.4.1
langchain-openai            1.0.2
langgraph                   1.0.3
```

### 升级目标
```
langgraph >= 1.1.0
```

### 冲突原因

根据 uv 的错误信息：
```
langchain>=1.0.5 depends on langgraph>=1.0.2,<1.1.0
```

**核心问题**：
- `langchain 1.0.5` 要求 `langgraph>=1.0.2,<1.1.0`（不包括 1.1.0）
- 我们想要 `langgraph>=1.1.0`
- 这两个要求互相冲突

## 解决方案

### 方案 A：同时升级 LangChain 和 LangGraph ⭐ 推荐

**原理**：新版本的 LangChain 应该支持新版本的 LangGraph

**实施步骤**：

1. **查找兼容的版本组合**
   - LangChain 1.2.7+ 支持 `langgraph>=1.0.7,<1.1.0`
   - LangChain 1.3.0+ 可能支持 `langgraph>=1.1.0`

2. **更新 pyproject.toml**
   ```toml
   dependencies = [
       "langchain>=1.3.0",
       "langchain-core>=1.3.0",
       "langchain-community>=1.0.0",
       "langchain-openai>=1.0.2",
       "langgraph>=1.1.0",
       "langgraph-checkpoint-sqlite>=3.0.0",
   ]
   ```

3. **测试兼容性**
   ```bash
   uv sync
   ```

### 方案 B：使用 LangGraph 1.0.x 的最新版本

**原理**：在当前 LangChain 版本约束下，使用最新的兼容版本

**实施步骤**：

1. **更新到 1.0.x 系列的最新版本**
   ```toml
   dependencies = [
       "langgraph>=1.0.7,<1.1.0",  # 使用 1.0.x 最新版
   ]
   ```

2. **优点**：
   - 不需要大规模升级
   - 风险较小
   - 仍然可以获得 1.0.x 的 bug 修复

3. **缺点**：
   - 无法使用 1.1.0 的新特性
   - 不是长期解决方案

### 方案 C：解除 LangChain 版本约束

**原理**：允许 uv 自动解析最新的兼容版本

**实施步骤**：

1. **移除具体版本约束**
   ```toml
   dependencies = [
       "langchain",  # 不指定版本，让 uv 自动解析
       "langchain-core",
       "langchain-community",
       "langchain-openai",
       "langgraph>=1.1.0",
   ]
   ```

2. **让 uv 自动选择兼容版本**
   ```bash
   uv sync
   ```

3. **风险**：
   - 可能引入破坏性变更
   - 需要全面测试

## 推荐实施方案：方案 A（同步升级）

### 详细步骤

#### 1. 检查 LangChain 最新版本

访问 PyPI 或使用命令查看：
- https://pypi.org/project/langchain/
- https://pypi.org/project/langgraph/

#### 2. 更新依赖版本

根据官方兼容性矩阵更新：

```toml
dependencies = [
    # LangChain 生态系统 - 同步升级到最新稳定版
    "langchain>=1.3.0",
    "langchain-core>=1.3.0",
    "langchain-community>=1.0.0",
    "langchain-openai>=1.0.2",
    "langsmith>=0.2.0",
    
    # LangGraph - 升级到 1.1.0+
    "langgraph>=1.1.0",
    "langgraph-checkpoint-sqlite>=3.0.0",
]
```

#### 3. 测试升级

```bash
# 清理现有环境
rm -rf .venv

# 重新创建环境
uv sync

# 验证版本
uv pip list | grep -E "^lang"
```

#### 4. 代码兼容性检查

升级后需要检查的潜在破坏性变更：

**LangChain 1.x → 1.3.x 可能的变更**：
- API 签名变化
- 废弃的方法
- 新的必需参数

**LangGraph 1.0.x → 1.1.x 可能的变更**：
- Checkpointer API 变化
- StateGraph 编译选项
- 中断点（interrupt）行为

#### 5. 运行测试套件

```bash
# 运行单元测试
pytest tests/

# 运行集成测试
python test_sqlite_simple.py

# 手动测试关键功能
# - 创建 plan
# - 批准 plan
# - 状态持久化
# - 进程重启后恢复
```

## 为什么不应该"不升级"

### 问题 1：技术债务累积
- 停留在旧版本会导致技术债务增加
- 未来升级会更困难（跨多个大版本）
- 安全补丁和 bug 修复无法获得

### 问题 2：功能缺失
- LangGraph 1.1.0 可能包含重要的新特性
- 性能改进
- Bug 修复（包括我们当前遇到的问题）

### 问题 3：社区支持
- 旧版本的社区支持会逐渐减少
- 文档和示例会基于新版本
- 第三方集成可能不再支持旧版本

### 问题 4：AsyncSqliteSaver 的改进
- 新版本可能修复了 context manager 的问题
- 更好的异步支持
- 性能优化

## 实施时间表

### 阶段 1：调研（30分钟）
- [ ] 查看 LangChain 1.3.x 的 changelog
- [ ] 查看 LangGraph 1.1.x 的 changelog
- [ ] 确认兼容的版本组合

### 阶段 2：升级（1小时）
- [ ] 更新 pyproject.toml
- [ ] 运行 uv sync
- [ ] 解决依赖冲突
- [ ] 验证安装成功

### 阶段 3：代码适配（2-3小时）
- [ ] 修复 API 变更导致的错误
- [ ] 更新废弃的方法调用
- [ ] 适配新的 Checkpointer API

### 阶段 4：测试（1-2小时）
- [ ] 运行自动化测试
- [ ] 手动测试核心功能
- [ ] 验证状态持久化
- [ ] 测试进程重启恢复

### 阶段 5：文档更新（30分钟）
- [ ] 更新依赖版本文档
- [ ] 记录破坏性变更
- [ ] 更新部署指南

**总计时间**：5-7 小时

## 立即行动项

1. **查看官方文档**
   - https://python.langchain.com/docs/versions/
   - https://langchain-ai.github.io/langgraph/

2. **确认版本兼容性**
   ```bash
   # 尝试安装看是否有兼容版本
   uv pip install --dry-run "langchain>=1.3.0" "langgraph>=1.1.0"
   ```

3. **创建升级分支**
   ```bash
   git checkout -b upgrade/langgraph-1.1.0
   ```

4. **执行升级**
   按照方案 A 的步骤执行

## 预期收益

### 短期收益
- ✅ 解决当前的 AsyncSqliteSaver context manager 问题
- ✅ 获得最新的 bug 修复
- ✅ 更好的性能

### 长期收益
- ✅ 保持技术栈现代化
- ✅ 更容易招募熟悉新版本的开发者
- ✅ 更好的社区支持
- ✅ 为未来的功能开发打好基础

## 风险评估

### 高风险项
- ❌ API 破坏性变更导致大量代码需要修改
- **缓解措施**：仔细阅读 changelog，逐步测试

### 中风险项
- ⚠️ 性能回退
- **缓解措施**：进行性能基准测试

### 低风险项
- ℹ️ 配置参数变化
- **缓解措施**：查看迁移指南

## 结论

**推荐方案**：方案 A（同步升级 LangChain 和 LangGraph）

**理由**：
1. 这是唯一的长期可持续解决方案
2. 可以解决当前的技术问题
3. 保持技术栈的现代化
4. 投资回报率高

**下一步**：
1. 查看官方文档确认兼容版本
2. 更新 pyproject.toml
3. 执行升级并测试
4. 记录遇到的问题和解决方案

