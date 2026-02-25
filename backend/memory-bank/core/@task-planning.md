# 任务规划规则

> 版本：v3.0 - Supervisor 动态决策架构
> 更新时间：2026-02-25

## 🎯 核心架构：Supervisor + Subagents

**当前架构**：不再使用静态规划，改为 Supervisor 动态决策

```
                  用户输入
                     ↓
                intent_router
                     ↓
                 Supervisor ⭐
                (动态决策，每走一步看一步)
                     ↓
        ┌────────────┼────────────┐
        ↓            ↓            ↓
   LoreKeeper  Ghostwriter  Architect  Polisher
        ↓            ↓            ↓
        └────────────┼────────────┘
                     ↓
                 Supervisor
                (根据结果决定下一步)
                     ↓
                  output
```

## 🔄 动态决策循环

**核心方法论**：Step-by-Step Reasoning

```
    ┌─────────────────────────────────────────┐
    │         Workers 回到 Supervisor         │
    ▼                                         │
┌─────────┐    ┌─────────┐    ┌─────────┐    ┌─────────┐
│ Observe │───▶│ Decide  │───▶│  Act    │───▶│ Review  │
│  观察   │    │  决策   │    │  行动   │    │  审查   │
└─────────┘    └─────────┘    └─────────┘    └─────────┘
     │              │              │              │
     ▼              ▼              ▼              ▼
  加载上下文    调度Worker    Worker执行    检查结果
  检查状态      传递指令      回写数据      判断完成
```

| 阶段 | 执行者 | 行为 |
|------|--------|------|
| Observe | Supervisor | 加载分层上下文、检查 scratchpad、查看结果历史 |
| Decide | Supervisor | LLM 决策下一个 Worker 或 FINISH |
| Act | Worker (Subagent) | 执行具体任务，写入 scratchpad |
| Review | Supervisor | 检查 Worker 结果，决定继续或结束 |

---

## 🎯 ReAct 模式（Subagent 内部）

**LoreKeeper 使用 ReAct**：思考-行动-观察

1. **思考（Thought）**：分析查询需求
   - 需要查询什么信息？
   - 应该用哪个工具？

2. **行动（Action）**：调用工具
   - 查询章节内容
   - 搜索角色信息
   - 检索语义相关内容

3. **观察（Observation）**：分析结果
   - 是否找到信息？
   - 是否需要继续查询？

**示例**：
```
Supervisor: "查询第201章的内容"
  ↓
LoreKeeper:
  思考：需要获取章节详情
  行动：get_chapter_detail(chapter_order=201)
  观察：成功获取
  ↓
回到 Supervisor: lore_scratchpad 已填充
```

**关键规则**：
- ✅ 先查询，再操作
- ✅ 基于实际数据决策
- ❌ 不盲目猜测
- ❌ 不跳过信息收集

---

## 📦 Scratchpad 机制

**Workers 通过 scratchpad 传递数据**：

| Scratchpad | 写入者 | 读取者 | 用途 |
|-----------|--------|--------|------|
| lore_scratchpad | LoreKeeper | Ghostwriter, Architect | 查询到的设定、角色、前情 |
| architect_scratchpad | Architect | Ghostwriter | 大纲设计 |
| outline_scratchpad | Ghostwriter | LoreKeeper (校验) | 章节细纲 |
| draft_scratchpad | Ghostwriter | Polisher | 初稿 |
| polisher_scratchpad | Polisher | output | 润色稿 |

**规则**：
- ✅ Worker 只写自己的 scratchpad
- ✅ Worker 可读其他 scratchpad
- ✅ Supervisor 读所有 scratchpad 做决策
- ❌ 不直接传递大数据（用 File Index）

---

## 🎯 创作任务流程（Plan-and-Execute）

**续写/重写等创作任务的标准流程**：

1⃣ **写细纲** (Ghostwriter)
   - 产出 100-300 字事件梗概
   - 写入 `outline_scratchpad`

2⃣ **校验细纲** (LoreKeeper, scenario="consistency_check")
   - 检查人物、关系、时间线、世界观一致性
   - 通过 → `outline_approved = True`
   - 拒绝 → 返回 `consistency_feedback`

3⃣ **修改细纲** (如果被拒绝)
   - Ghostwriter 根据反馈修改
   - 重新校验（最多 2 次）

4⃣ **写正文** (Ghostwriter)
   - 按照已审核细纲扩写
   - 写入 `draft_scratchpad`

5⃣ **可选润色** (Polisher)
   - 写入 `polisher_scratchpad`

6⃣ **FINISH**
   - Supervisor 自动写入章节文件

---

## 🛠️ 上下文预填充（Context Prefiller）

**按需加载机制**：Supervisor 声明 `context_needs`，系统自动并发查询

**可用的上下文类型**：
- `current_chapter_l1`: 当前章节摘要
- `prev_chapters_l1`: 前文摘要（最近 3-5 章）
- `latest_chapter_tail`: 最新章节尾部（续写衔接）
- `character_states`: 角色状态
- `world_settings`: 世界设定
- `continuation_context`: 续写上下文（文风+伏笔+冲突）
- `plot_events`: 伏笔与冲突列表

**示例**：
```python
# Supervisor 决策
{
  "next_worker": "Ghostwriter",
  "scenario": "continuation",
  "context_needs": ["latest_chapter_tail", "continuation_context", "character_states"]
}
# 系统自动并发查询这3个上下文，注入到 lore_scratchpad
```

---

## ⚠️ 重要规则

1. **项目隔离**: 只能操作当前项目
2. **动态决策**: Supervisor 每走一步看一步，不预先生成完整计划
3. **失败处理**: 连续 3 次失败自动终止
4. **防死循环**: 同一 Worker 连续调用 3 次自动终止
5. **自动写入**: FINISH 时自动将创作内容写入章节文件
