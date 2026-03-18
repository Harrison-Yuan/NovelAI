# 双数据源架构设计（第二部分）

## 🐍 后端合并服务

```python
class DataMergeService:
    """
    数据合并服务
    用户数据（world_bible） > Agent 数据（extracted）
    """

    def get_character(self, project_path: str, character_id: str):
        """获取合并后的角色数据"""
        user_char = self.world_bible.get_character(character_id)
        agent_char = self.extracted.get_character(character_id)
        return self.merge(user_char, agent_char)

    def merge(self, user_data: dict, agent_data: dict) -> dict:
        """合并规则：用户数据优先"""
        result = {}
        all_keys = set(list(user_data.keys()) + list((agent_data or {}).keys()))

        for key in all_keys:
            user_val = user_data.get(key)
            agent_val = (agent_data or {}).get(key)

            if user_val is not None:
                result[key] = {'value': user_val, 'source': 'user'}
            elif agent_val is not None:
                result[key] = {
                    'value': agent_val,
                    'source': 'agent',
                    'confidence': (agent_data or {}).get(f'{key}_confidence', 0.8)
                }

        return result

    def detect_conflicts(self, user_data: dict, agent_data: dict) -> list:
        """检测用户数据和 Agent 数据的冲突"""
        conflicts = []
        for key in user_data:
            if agent_data and key in agent_data:
                user_val = user_data[key]
                agent_val = agent_data[key]
                if user_val and agent_val and user_val != agent_val:
                    conflicts.append({
                        'field': key,
                        'user_value': user_val,
                        'agent_value': agent_val,
                        'evidence': (agent_data or {}).get(f'{key}_evidence', '')
                    })
        return conflicts

    def accept_agent_suggestion(self, project_path: str, character_id: str, field: str):
        """用户接受 Agent 的建议 → 写入 world_bible"""
        agent_char = self.extracted.get_character(character_id)
        agent_val = agent_char.get(field)
        if agent_val:
            # 写入用户数据（world_bible）
            self.world_bible.update_character_field(
                character_id, field, agent_val
            )
```

---

## 🎨 前端展示设计

### 1. 字段来源标记 UI

```
┌──────────────────────────────────────────────┐
│ 角色信息                                      │
├──────────────────────────────────────────────┤
│ 年龄:  18        [✓ 用户]                    │
│ 性别:  男        [✓ 用户]                    │
│ 职业:  武者      [○ Agent 建议] [接受] [忽略]│
│ 出生地: -----    [💡 Agent: 江南基地市] [+]  │
└──────────────────────────────────────────────┘
```

### 2. Agent 建议横幅

```
┌──────────────────────────────────────────────┐
│ 💡 Agent 发现了新内容                        │
│  第25章检测到新伏笔："神秘的金属球"          │
│  [添加到伏笔] [忽略]                         │
│                                              │
│  Agent 提取了3个新情节点                      │
│  [查看建议] [全部忽略]                       │
└──────────────────────────────────────────────┘
```

### 3. 冲突警告

```
┌──────────────────────────────────────────────┐
│ ⚠️ 发现数据冲突                              │
│  角色"罗峰"的职业:                           │
│  - 世界圣经: 武者                            │
│  - 正文第15章: "他是一名战将"                │
│  [保留世界圣经] [更新世界圣经] [忽略]        │
└──────────────────────────────────────────────┘
```

### 4. 字段颜色编码

```tsx
function FieldWithSource({ field, value, source, suggestion, onAccept }) {
  return (
    <div className="field-row">
      <label>{field}</label>

      {/* 用户数据：正常显示 */}
      {source === 'user' && (
        <span className="text-black">{value}</span>
      )}

      {/* Agent 数据：蓝色 + 可确认 */}
      {source === 'agent' && (
        <span className="text-blue-500">
          {value}
          <Button size="xs" onClick={onAccept}>确认</Button>
        </span>
      )}

      {/* 未填写但有建议：灰色虚线 + 建议 */}
      {!value && suggestion && (
        <span className="text-gray-400 border-dashed">
          (未填写)
          <span className="text-blue-400 ml-2">💡 {suggestion}</span>
          <Button size="xs" onClick={() => onAccept(suggestion)}>+</Button>
        </span>
      )}
    </div>
  )
}
```

---

## 🔄 工作流程

### 1. 用户写正文 → Agent 自动提取

```
用户写正文
    ↓
Agent 自动提取（后台）
    ↓
存入 extracted/
    ↓
前端展示建议（不打扰用户）
    ↓
用户确认 → 存入 world_bible/
```

### 2. 读取数据

```
前端请求数据
    ↓
DataMergeService.get_*()
    ↓
读取 world_bible/ + extracted/
    ↓
合并（用户优先）+ 冲突检测
    ↓
返回带来源标记的数据
    ↓
前端区分展示
```

### 3. 用户编辑

```
用户编辑任何字段
    ↓
直接写入 world_bible/（覆盖 Agent 数据）
    ↓
该字段 source 变为 'user'
    ↓
Agent 数据降级为历史记录
```

---

## 🎯 总结

### 核心规则

1. **用户写了 → 永远用用户的**
2. **用户没写 → 显示 Agent 建议，用户确认后才写入**
3. **冲突时 → 保留用户数据，Agent 数据作为参考提示**
4. **Agent 提取 → 不自动修改用户数据，只做建议**

### 数据流

```
world_bible/（用户）  ←  用户编辑
      +
extracted/（Agent）  ←  Agent 自动提取
      ↓
  DataMergeService
      ↓
  合并数据（用户优先）
      ↓
  前端展示
```

### 关键优势

- ✅ **用户数据不会被 Agent 覆盖**
- ✅ **Agent 建议可以一键接受**
- ✅ **自动检测正文和设定的冲突**
- ✅ **清晰区分数据来源**
- ✅ **用户体验无感知**（Agent 在后台工作）
