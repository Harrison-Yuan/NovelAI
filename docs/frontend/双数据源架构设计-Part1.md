# 双数据源架构设计（第一部分）

## 🎯 核心思路

**两套数据源，各司其职**：

| 数据源 | 维护者 | 内容 | 优先级 |
|------|------|------|------|
| **世界圣经（World Bible）** | 用户 | 故事设定、角色、矛盾、伏笔 | **最高** |
| **L1 提取（L1 Extracted）** | Agent | 从正文自动提取的结构化数据 | 次要 |

**核心原则**：用户数据 > Agent 数据

---

## 📊 数据结构设计

### 1. 统一的字段来源标记

```typescript
interface SourcedField<T> {
  value: T
  source: 'user' | 'agent'
  confidence?: number        // Agent 数据的置信度 0-1
  user_confirmed?: boolean   // 用户是否确认了 Agent 的数据
  updated_at: string
}
```

### 2. 角色数据结构

```typescript
interface Character {
  id: string

  // 用户维护的字段
  name: SourcedField<string>

  basic_info: {
    age: SourcedField<number>
    // 用户没填 → Agent 填: { value: 18, source: "agent", confidence: 0.9 }
    // 用户填了 → { value: 18, source: "user" }
    gender: SourcedField<string>
    occupation: SourcedField<string>
  }

  personality: {
    traits: SourcedField<string[]>
    description: SourcedField<string>
  }

  // Agent 专用字段（只从正文提取）
  extracted_mentions: {
    chapters: number[]         // 在哪些章节出现过
    key_events: string[]       // Agent 识别的关键事件
    relationships: Array<{
      character: string
      type: string
      evidence: string         // 正文中的证据
    }>
  }
}
```

### 3. 故事线数据结构

```typescript
interface StoryArc {
  id: string

  // 用户维护（高优先级）
  user_data: {
    name: string
    type: 'main' | 'sub' | 'hidden'
    structure: { plot_points: PlotPoint[] }
    conflict: Conflict
    foreshadowing: Foreshadowing[]
  }

  // Agent 提取（次要）
  agent_data: {
    extracted_plot_points: Array<{
      chapter: number
      event: string
      importance: number
      confidence: number
    }>
    detected_conflicts: Array<{
      description: string
      chapters: number[]
      confidence: number
    }>
    detected_foreshadowing: Array<{
      hint: string
      chapter: number
      possible_resolution: string
      confidence: number
    }>
    extracted_at: string
  }
}
```

---

## 🔀 数据合并策略

```typescript
function mergeCharacterData(
  userChar: UserCharacter,
  agentChar: AgentCharacter
): DisplayCharacter {
  return {
    id: userChar.id,

    // 用户数据优先，没有则用 Agent 的
    name: {
      value: userChar.name ?? agentChar.name,
      source: userChar.name ? 'user' : 'agent'
    },

    basic_info: {
      age: {
        value: userChar.basic_info.age ?? agentChar.basic_info.age,
        source: userChar.basic_info.age ? 'user' : 'agent',
        confidence: userChar.basic_info.age
          ? 1.0
          : agentChar.basic_info.age_confidence
      },
      gender: {
        value: userChar.basic_info.gender ?? agentChar.basic_info.gender,
        source: userChar.basic_info.gender ? 'user' : 'agent'
      }
    },

    // Agent 专有数据
    extracted_mentions: agentChar.mentions,

    // 冲突检测
    conflicts: detectConflicts(userChar, agentChar)
  }
}

function detectConflicts(
  userChar: UserCharacter,
  agentChar: AgentCharacter
): Conflict[] {
  const conflicts = []

  // 例：用户说"男"，Agent 从正文提取发现有"她"的描述
  if (
    userChar.basic_info.gender &&
    agentChar.basic_info.gender &&
    userChar.basic_info.gender !== agentChar.basic_info.gender
  ) {
    conflicts.push({
      field: 'gender',
      user_value: userChar.basic_info.gender,
      agent_value: agentChar.basic_info.gender,
      message: '性别设定与正文描述不一致',
      evidence: agentChar.basic_info.gender_evidence
    })
  }

  return conflicts
}
```

---

## 🗄️ 后端存储结构

```
project/
├── world_bible/          # 用户维护（高优先级）
│   ├── characters.json
│   ├── story_arcs.json
│   ├── conflicts.json
│   └── foreshadowing.json
│
└── extracted/            # Agent 维护（次要）
    ├── l1_characters.json
    ├── l1_story_arcs.json
    ├── l1_events.json
    └── l1_foreshadowing.json
```
