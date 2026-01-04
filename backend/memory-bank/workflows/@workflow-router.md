# 工作流路由规则

> 版本：v1.0
> 更新时间：2026-01-04

## 📋 概述

Agent 根据用户意图自动选择对应的工作流执行。

## 🔍 意图识别

### 识别流程

```
用户输入 → 关键词匹配 + LLM分析 → 确定工作流类型 → 加载对应工作流
```

### 工作流类型

| 类型 | 代码 | 触发关键词 | 对应文件 |
|------|------|-----------|---------|
| 内容生成 | `generation` | 续写、生成、写一段、帮我写 | @generation.md |
| 文本润色 | `polishing` | 润色、优化、改写、美化 | @polishing.md |
| 新建项目 | `creation` | 新建小说、开始创作、新故事 | @creation.md |
| 一致性检测 | `consistency` | 检测、分析矛盾、逻辑问题 | @consistency.md |
| 信息查询 | `query` | 查询、有哪些、是什么、第X章 | @query.md |
| 编辑修改 | `editing` | 修改、删除、移动、重命名 | @editing.md |

---

## 🎯 路由规则

### 规则优先级

1. **精确匹配**：关键词完全匹配
2. **模糊匹配**：包含关键词
3. **LLM 分析**：无法通过关键词判断时

### 路由决策树

```
用户输入包含...
│
├─ "续写/生成/写一段" → generation
├─ "润色/优化/改写" → polishing
├─ "新建/开始创作" → creation
├─ "检测/分析矛盾/逻辑" → consistency
├─ "查询/有哪些/是什么" → query
├─ "修改/删除/移动" → editing
└─ 无法判断 → 询问用户 或 默认 query
```

### 复合任务处理

如果用户请求包含多种类型：

```
用户："帮我续写第三章，并润色语言"

识别结果：
- 主任务：generation（续写）
- 子任务：polishing（润色）

执行顺序：
1. 先执行 generation 工作流
2. 完成后执行 polishing 工作流
```

---

## 📝 工作流加载

### 代码实现

```python
def route_to_workflow(user_input: str, context: dict) -> str:
    """根据用户输入路由到对应工作流"""
    
    # 关键词映射
    keyword_map = {
        "generation": ["续写", "生成", "写一段", "帮我写", "继续写"],
        "polishing": ["润色", "优化", "改写", "美化", "修饰"],
        "creation": ["新建小说", "新建作品", "开始创作", "新故事"],
        "consistency": ["检测", "分析矛盾", "逻辑问题", "一致性"],
        "query": ["查询", "有哪些", "是什么", "第几章", "告诉我"],
        "editing": ["修改", "删除", "移动", "重命名", "更新"],
    }
    
    # 优先级匹配
    for workflow, keywords in keyword_map.items():
        for kw in keywords:
            if kw in user_input:
                return workflow
    
    # 默认返回查询
    return "query"


def load_workflow(workflow_type: str) -> str:
    """加载工作流文档"""
    workflow_path = f"memory-bank/workflows/@{workflow_type}.md"
    return read_file(workflow_path)
```

### 在规划阶段使用

```python
# analyze_and_plan.py 中
async def unified_analyze_and_plan(...):
    # 1. 识别工作流类型
    workflow_type = route_to_workflow(user_input, context)
    
    # 2. 加载对应工作流
    workflow_content = load_workflow(workflow_type)
    
    # 3. 将工作流添加到 system prompt
    system_prompt = f"""
    {memory_bank_context}
    
    ## 当前工作流
    
    {workflow_content}
    """
```

---

## ⚠️ 注意事项

1. **优先使用关键词匹配**：速度快，准确率高
2. **LLM 分析作为备选**：只在无法判断时使用
3. **允许用户覆盖**：用户可以明确指定工作流
4. **记录路由日志**：便于调试和优化

---

## 📚 相关文档

- [@generation.md](/@generation.md) - 内容生成工作流
- [@polishing.md](/@polishing.md) - 文本润色工作流
- [@creation.md](/@creation.md) - 新建项目工作流
- [@consistency.md](/@consistency.md) - 一致性检测工作流
- [@query.md](/@query.md) - 信息查询工作流
- [@editing.md](/@editing.md) - 编辑修改工作流
