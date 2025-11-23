# 通用工具设计方案

## 🎯 设计理念（参考 Cursor）

### Cursor 的工具设计特点
1. **资源无关**：工具不绑定特定资源类型
2. **参数驱动**：通过参数指定操作对象
3. **组合优于专用**：一个通用工具 > 多个专用工具
4. **最小化原则**：核心工具数量极少（3-5个）

### 我们的改进

**从 12 个专用工具 → 3 个通用工具**

```
旧设计（12个专用工具）:
├── get_chapter_tree          # 只能查章节
├── get_chapter_content       # 只能查章节内容
├── get_all_outlines          # 只能查大纲
├── get_outline_detail        # 只能查大纲详情
├── search_content            # 只能搜索章节
├── create_volumes_and_chapters  # 只能创建章节
├── modify_chapter            # 只能修改章节
├── generate_content          # 只能生成章节内容
├── analyze_consistency       # 只能分析一致性
├── analyze_pacing            # 只能分析节奏
├── analyze_content           # 只能分析内容
└── code_interpreter          # 兜底工具

新设计（3个通用工具）:
├── query_resource      # 查询任何资源
├── modify_resource     # 修改任何资源
└── generate_resource   # 生成任何内容
```

## 📋 工具详细设计

### 1. query_resource - 通用查询工具

**功能**：查询任何类型的资源

**支持的资源类型**：
- `chapters`: 章节和卷的树形结构
- `chapter_content`: 具体章节的内容
- `outlines`: 大纲模板列表
- `outline_detail`: 大纲详细内容
- `characters`: 角色列表
- `character_detail`: 角色详细信息
- `materials`: 素材列表
- `material_detail`: 素材详细内容
- `worldbuilding`: 世界观设定
- `search`: 全文搜索（跨所有资源）

**使用示例**：

```python
# 查询章节树
query_resource(resource_type="chapters", work_id="abc123")

# 查询角色列表
query_resource(resource_type="characters", work_id="abc123")

# 查询角色详情
query_resource(resource_type="character_detail", resource_id="char456")

# 搜索内容（跨所有资源）
query_resource(resource_type="search", query="龙族", work_id="abc123")

# 查询大纲
query_resource(resource_type="outlines")

# 查询世界观
query_resource(resource_type="worldbuilding", work_id="abc123")
```

### 2. modify_resource - 通用修改工具

**功能**：修改任何类型的资源

**支持的操作**：
- `create`: 创建新资源
- `update`: 更新现有资源
- `delete`: 删除资源
- `move`: 移动资源（调整顺序）

**支持的资源类型**：
- `chapter`: 章节
- `volume`: 卷
- `character`: 角色
- `outline`: 大纲
- `material`: 素材
- `worldbuilding`: 世界观设定

**使用示例**：

```python
# 创建角色
modify_resource(
    action="create",
    resource_type="character",
    work_id="abc123",
    data={"name": "张三", "role": "主角", "description": "..."}
)

# 删除章节
modify_resource(
    action="delete",
    resource_type="chapter",
    resource_id="ch123"
)

# 更新大纲
modify_resource(
    action="update",
    resource_type="outline",
    resource_id="ol456",
    data={"title": "新标题", "content": "..."}
)

# 创建素材
modify_resource(
    action="create",
    resource_type="material",
    work_id="abc123",
    data={"name": "武器设定", "type": "设定", "content": "..."}
)
```

### 3. generate_resource - 通用生成工具

**功能**：生成任何类型的内容

**支持的内容类型**：
- `chapter`: 章节正文
- `dialogue`: 对话片段
- `description`: 场景描述
- `character`: 角色设定
- `outline`: 大纲内容
- `worldbuilding`: 世界观设定
- `plot`: 情节构思

**使用示例**：

```python
# 生成章节内容
generate_resource(
    content_type="chapter",
    resource_id="ch123",
    target_length=1500,
    requirements="悬疑氛围，快节奏"
)

# 生成角色设定
generate_resource(
    content_type="character",
    work_id="abc123",
    requirements="男主角，25岁，侦探"
)

# 生成大纲
generate_resource(
    content_type="outline",
    requirements="悬疑推理小说，10万字"
)

# 生成世界观
generate_resource(
    content_type="worldbuilding",
    work_id="abc123",
    requirements="赛博朋克风格，2077年"
)

# 生成情节
generate_resource(
    content_type="plot",
    work_id="abc123",
    requirements="第三章的冲突情节"
)
```

## 🎨 优势对比

### 旧设计的问题

1. **工具爆炸**：每种资源都需要专门的工具
   - 查章节：`get_chapter_tree`
   - 查角色：需要新建 `get_characters`
   - 查素材：需要新建 `get_materials`
   - ...（无限增长）

2. **不灵活**：无法跨资源操作
   - 搜索只能搜章节，不能搜角色
   - 生成只能生成章节，不能生成角色

3. **难维护**：每个工具都是独立的
   - 12 个工具 = 12 份代码
   - 修改逻辑需要改 12 处

### 新设计的优势

1. **工具最小化**：只需 3 个核心工具
   - ✅ 符合 Cursor 的设计理念
   - ✅ 易于理解和使用

2. **高度灵活**：通过参数控制
   - ✅ 查任何资源：`query_resource(resource_type="xxx")`
   - ✅ 改任何资源：`modify_resource(resource_type="xxx")`
   - ✅ 生成任何内容：`generate_resource(content_type="xxx")`

3. **易于扩展**：添加新资源类型
   - ✅ 只需在 3 个工具中添加新的 `resource_type`
   - ✅ 不需要创建新工具

4. **统一接口**：所有操作都遵循相同模式
   - ✅ 降低学习成本
   - ✅ 提高 LLM 的使用准确率

## 📊 使用场景示例

### 场景 1：用户想查看角色信息

**旧方式**（需要新建工具）：
```
❌ 没有 get_characters 工具
❌ 需要开发新工具
❌ 需要注册新工具
❌ 需要更新提示词
```

**新方式**（直接使用）：
```
✅ query_resource(resource_type="characters", work_id="abc123")
✅ 立即可用，无需开发
```

### 场景 2：用户想创建角色

**旧方式**（需要新建工具）：
```
❌ 没有 create_character 工具
❌ 需要开发新工具
```

**新方式**（直接使用）：
```
✅ modify_resource(action="create", resource_type="character", data={...})
✅ 立即可用
```

### 场景 3：用户想生成角色设定

**旧方式**（需要新建工具）：
```
❌ generate_content 只能生成章节
❌ 需要新建 generate_character 工具
```

**新方式**（直接使用）：
```
✅ generate_resource(content_type="character", requirements="...")
✅ 立即可用
```

### 场景 4：跨资源搜索

**旧方式**（不支持）：
```
❌ search_content 只能搜章节
❌ 无法搜索角色、素材、大纲
```

**新方式**（完全支持）：
```
✅ query_resource(resource_type="search", query="龙族")
✅ 自动搜索所有资源类型
```

## 🚀 迁移计划

### 阶段 1：并行运行（推荐）

1. 保留旧工具（12个）
2. 添加新工具（3个）
3. 在任务规划器中优先使用新工具
4. 旧工具作为兜底

### 阶段 2：逐步替换

1. 更新任务规划器提示词
2. 引导 LLM 使用新工具
3. 监控使用情况

### 阶段 3：完全切换

1. 移除旧工具
2. 只保留 3 个通用工具
3. 简化工具注册

## 📝 实现状态

### ✅ 已完成

1. **query_resource**
   - ✅ 章节查询
   - ✅ 大纲查询
   - ✅ 角色查询
   - ✅ 素材查询
   - ✅ 世界观查询
   - ✅ 全文搜索

2. **modify_resource**
   - ✅ 章节修改（复用现有逻辑）
   - ✅ 角色修改（完整实现）
   - ⏳ 卷修改（待实现）
   - ⏳ 大纲修改（待实现）
   - ⏳ 素材修改（待实现）
   - ⏳ 世界观修改（待实现）

3. **generate_resource**
   - ✅ 章节生成（复用现有逻辑）
   - ✅ 对话生成（复用现有逻辑）
   - ✅ 描述生成（复用现有逻辑）
   - ⏳ 角色生成（待实现）
   - ⏳ 大纲生成（待实现）
   - ⏳ 世界观生成（待实现）
   - ⏳ 情节生成（待实现）

### 🎯 下一步

1. 完善所有资源类型的实现
2. 更新工具注册
3. 更新任务规划器提示词
4. 测试和验证

## 🎉 总结

通过参考 Cursor 的设计理念，我们将：

- **12 个专用工具** → **3 个通用工具**
- **工具爆炸** → **工具最小化**
- **难以扩展** → **高度灵活**
- **维护困难** → **统一接口**

这是真正的 **Cursor 最佳实践**！🚀
