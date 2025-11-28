# 大纲驱动创作系统 - 快速集成指南

## 🎯 核心目标

**AI创作前获取大纲指引，创作后检测冲突并自动调整，确保内容符合大纲规划。**

---

## 📦 已实现的组件

### **1. 大纲索引服务**
- 文件：`/app/services/analysis/outline_index_service.py`
- 功能：向量化大纲、检索指引、冲突检测、生成调整提示

### **2. 创作工具**
- 文件：`/app/novel_tools/outline_guided_creation.py`
- 功能：获取指引、检测冲突、自动调整

### **3. 文档**
- `/OUTLINE_DRIVEN_CREATION.md` - 完整设计文档
- `/OUTLINE_DRIVEN_INTEGRATION.md` - 本集成指南

---

## 🔧 集成步骤

### **步骤1：在统一索引协调器中集成**

编辑 `/app/services/search/unified_index_coordinator.py`：

```python
# 在文件顶部导入
from app.services.analysis.outline_index_service import get_outline_index_service

class UnifiedIndexCoordinator:
    def __init__(self):
        # ... 现有初始化 ...
        
        # 新增：大纲索引服务
        self.outline_index_service = get_outline_index_service(self.faiss_search)
    
    async def on_outline_created(
        self,
        db: Session,
        outline_id: str,
        work_id: str,
        user_id: int
    ):
        """
        场景：用户创建大纲
        
        触发时机：POST /api/outlines
        """
        try:
            logger.info(f"📋 [场景] 用户创建大纲: {outline_id}")
            
            # 1. 现有逻辑：索引大纲到Faiss（如果有）
            # ...
            
            # 2. 新增：索引大纲章节计划
            from app.models import Outline
            outline = db.query(Outline).filter(
                Outline.id == outline_id
            ).first()
            
            if outline:
                await self.outline_index_service.index_outline(
                    outline=outline,
                    work_id=work_id,
                    user_id=user_id
                )
                logger.info(f"✅ 大纲章节计划索引完成")
            
        except Exception as e:
            logger.error(f"大纲创建索引失败: {str(e)}")
    
    async def on_outline_updated(
        self,
        db: Session,
        outline_id: str,
        work_id: str,
        user_id: int
    ):
        """
        场景：用户更新大纲
        
        触发时机：PUT /api/outlines/{id}
        """
        try:
            logger.info(f"📝 [场景] 用户更新大纲: {outline_id}")
            
            # 重新索引大纲
            from app.models import Outline
            outline = db.query(Outline).filter(
                Outline.id == outline_id
            ).first()
            
            if outline:
                await self.outline_index_service.index_outline(
                    outline=outline,
                    work_id=work_id,
                    user_id=user_id
                )
                logger.info(f"✅ 大纲重新索引完成")
            
        except Exception as e:
            logger.error(f"大纲更新索引失败: {str(e)}")
```

### **步骤2：在大纲API中触发索引**

编辑 `/app/api/endpoints/outlines.py`：

```python
from app.services.search.unified_index_coordinator import get_unified_index_coordinator

@router.post("/outlines", response_model=OutlineApiResponse)
async def create_outline(
    outline_data: OutlineCreate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """创建大纲"""
    try:
        # 1. 创建大纲（现有逻辑）
        outline = Outline(
            id=generate_unique_hash_id(),
            title=outline_data.title,
            structure=outline_data.structure.dict(),
            generation_prompt=outline_data.generation_prompt,
            generation_context=outline_data.generation_context,
            user_id=current_user.id
        )
        
        db.add(outline)
        db.commit()
        db.refresh(outline)
        
        # 2. 新增：触发索引
        coordinator = get_unified_index_coordinator()
        await coordinator.on_outline_created(
            db=db,
            outline_id=outline.id,
            work_id=outline_data.work_id,
            user_id=current_user.id
        )
        
        return OutlineApiResponse(
            success=True,
            message="大纲创建成功",
            data=OutlineResponse.from_orm(outline)
        )
        
    except Exception as e:
        logger.error(f"创建大纲失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))


@router.put("/outlines/{outline_id}", response_model=OutlineApiResponse)
async def update_outline(
    outline_id: str,
    outline_data: OutlineUpdate,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user)
):
    """更新大纲"""
    try:
        # 1. 更新大纲（现有逻辑）
        outline = db.query(Outline).filter(
            Outline.id == outline_id,
            Outline.user_id == current_user.id
        ).first()
        
        if not outline:
            raise HTTPException(status_code=404, detail="大纲不存在")
        
        # 更新字段
        if outline_data.title:
            outline.title = outline_data.title
        if outline_data.structure:
            outline.structure = outline_data.structure.dict()
        # ...
        
        db.commit()
        db.refresh(outline)
        
        # 2. 新增：触发重新索引
        coordinator = get_unified_index_coordinator()
        await coordinator.on_outline_updated(
            db=db,
            outline_id=outline.id,
            work_id=outline.work_id or '',
            user_id=current_user.id
        )
        
        return OutlineApiResponse(
            success=True,
            message="大纲更新成功",
            data=OutlineResponse.from_orm(outline)
        )
        
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"更新大纲失败: {str(e)}")
        raise HTTPException(status_code=500, detail=str(e))
```

### **步骤3：注册Agent工具**

编辑 `/app/novel_tools/register_tools.py`：

```python
from app.novel_tools.outline_guided_creation import register_outline_guided_tools

def register_all_tools():
    """注册所有工具"""
    tools = []
    
    # ... 现有工具 ...
    
    # 新增：大纲驱动创作工具
    outline_tools = register_outline_guided_tools()
    tools.extend(outline_tools)
    
    return tools
```

### **步骤4：在AI Agent中使用**

在你的AI Agent实现中：

```python
async def ai_create_chapter(
    work_id: str,
    chapter_number: int,
    user_id: int,
    db: Session,
    llm_service: Any
):
    """AI创作章节（带大纲驱动）"""
    
    # 1. 获取大纲指引
    from app.novel_tools.outline_guided_creation import get_outline_guidance_for_creation
    
    guidance = await get_outline_guidance_for_creation(
        db=db,
        work_id=work_id,
        chapter_number=chapter_number,
        user_id=user_id
    )
    
    # 2. 构建AI提示词
    if guidance['has_outline']:
        ai_prompt = f"""
{guidance['creation_prompt']}

---

请基于以上大纲要求，创作第{chapter_number}章的完整内容。
确保包含所有关键事件，让所有要求的角色出场。
"""
    else:
        ai_prompt = f"请创作第{chapter_number}章的内容。"
    
    # 3. AI创作
    content = await llm_service.generate(ai_prompt)
    
    # 4. 保存章节
    from app.models import Chapter
    chapter = Chapter(
        id=generate_unique_hash_id(),
        work_id=work_id,
        title=guidance['guidance']['chapter_title'] if guidance['has_outline'] else f"第{chapter_number}章",
        content=content,
        order=chapter_number,
        word_count=len(content),
        user_id=user_id
    )
    
    db.add(chapter)
    db.commit()
    db.refresh(chapter)
    
    # 5. 冲突检测
    from app.novel_tools.outline_guided_creation import check_outline_conflicts_after_creation
    
    conflict_result = await check_outline_conflicts_after_creation(
        db=db,
        chapter_id=chapter.id,
        user_id=user_id
    )
    
    # 6. 如果有冲突，自动调整
    if conflict_result.get('needs_adjustment'):
        logger.info(f"⚠️ 发现 {conflict_result['conflict_count']} 个冲突，开始调整...")
        
        from app.novel_tools.outline_guided_creation import adjust_chapter_with_outline
        
        adjustment_result = await adjust_chapter_with_outline(
            db=db,
            chapter_id=chapter.id,
            user_id=user_id,
            llm_service=llm_service
        )
        
        if adjustment_result['adjusted']:
            logger.info(f"✅ 调整完成，解决了 {adjustment_result['conflicts_resolved']} 个冲突")
            
            # 刷新章节数据
            db.refresh(chapter)
    
    return {
        "chapter": chapter,
        "had_conflicts": conflict_result.get('has_conflicts', False),
        "conflicts_resolved": conflict_result.get('conflict_count', 0) if conflict_result.get('needs_adjustment') else 0
    }
```

---

## 🚀 使用示例

### **示例1：创建大纲并索引**

```python
# 1. 用户创建大纲
POST /api/outlines
{
    "work_id": "work_123",
    "title": "我的小说大纲",
    "structure": {
        "total_chapters": 10,
        "target_word_count": 30000,
        "narrative_structure": "三幕式",
        "chapters": [
            {
                "chapter_number": 1,
                "title": "第一章 开端",
                "summary": "主角登场，介绍背景...",
                "word_count_target": 3000,
                "notes": "关键事件: 主角登场, 背景介绍 | 涉及角色: 李墨"
            },
            ...
        ]
    }
}

# 2. 系统自动索引大纲
✅ 大纲章节计划已向量化
✅ 支持语义检索
```

### **示例2：AI创作章节（带大纲指引）**

```python
# 1. AI准备创作第1章
guidance = await get_outline_guidance_for_creation(
    work_id="work_123",
    chapter_number=1,
    user_id=1
)

# 2. 获得详细指引
{
    "has_outline": true,
    "guidance": {
        "chapter_title": "第一章 开端",
        "chapter_summary": "主角登场，介绍背景...",
        "key_events": ["主角登场", "背景介绍"],
        "character_requirements": ["李墨"],
        "word_count_target": 3000
    },
    "creation_prompt": "# 第1章 创作指引\n\n..."
}

# 3. AI基于指引创作
content = await llm_service.generate(guidance['creation_prompt'])

# 4. 保存章节
chapter = Chapter(...)
db.add(chapter)
db.commit()
```

### **示例3：冲突检测和自动调整**

```python
# 1. 检测冲突
conflict_result = await check_outline_conflicts_after_creation(
    chapter_id="ch_789",
    user_id=1
)

# 2. 发现冲突
{
    "has_conflicts": true,
    "conflict_count": 2,
    "conflicts": [
        {
            "type": "plot",
            "severity": "high",
            "description": "大纲要求的关键事件未出现",
            "outline_requirement": "本章应包含事件：背景介绍",
            "suggestion": "建议在章节中添加关于 '背景介绍' 的情节"
        },
        {
            "type": "word_count",
            "severity": "low",
            "description": "章节字数不足",
            "outline_requirement": "目标字数：3000",
            "actual_content": "实际字数：2500"
        }
    ],
    "needs_adjustment": true
}

# 3. 自动调整
adjustment_result = await adjust_chapter_with_outline(
    chapter_id="ch_789",
    user_id=1,
    llm_service=llm_service
)

# 4. 调整完成
{
    "adjusted": true,
    "conflicts_resolved": 2,
    "original_word_count": 2500,
    "adjusted_word_count": 3100,
    "message": "已根据大纲调整章节，解决了 2 个冲突"
}
```

---

## 📊 API端点总结

### **大纲管理**
- `POST /api/outlines` - 创建大纲（自动索引）
- `PUT /api/outlines/{id}` - 更新大纲（重新索引）
- `DELETE /api/outlines/{id}` - 删除大纲（删除索引）

### **大纲提取**
- `POST /api/outline-extraction/works/{work_id}/extract-outline` - 从章节提取大纲

### **创作指引**（内部使用）
- `get_outline_guidance_for_creation()` - 获取创作指引
- `check_outline_conflicts_after_creation()` - 检测冲突
- `adjust_chapter_with_outline()` - 自动调整

---

## ⚙️ 配置说明

### **环境变量**

无需额外配置，使用现有的：
- `OPENAI_API_KEY` - LLM服务
- Faiss索引路径（已配置）

### **数据库**

使用现有的 `outlines` 表，无需额外迁移。

### **依赖**

无需额外依赖，使用现有的：
- `FaissSearchService` - 向量索引
- `UnifiedIndexCoordinator` - 索引协调

---

## 🧪 测试

### **测试1：大纲索引**

```python
# 创建测试大纲
outline = Outline(
    id="test_outline",
    title="测试大纲",
    structure={
        "total_chapters": 2,
        "chapters": [
            {
                "chapter_number": 1,
                "title": "第一章",
                "summary": "测试概要",
                "word_count_target": 3000
            }
        ]
    },
    user_id=1
)

# 索引
await outline_index_service.index_outline(outline, "work_123", 1)

# 验证
guidance = await outline_index_service.get_chapter_guidance("work_123", 1, 1)
assert guidance is not None
assert guidance.chapter_title == "第一章"
```

### **测试2：冲突检测**

```python
# 创建测试章节（缺少关键事件）
chapter = Chapter(
    id="test_ch",
    work_id="work_123",
    title="第一章",
    content="这是测试内容，但缺少关键事件",
    order=1,
    word_count=100,
    user_id=1
)

# 检测冲突
conflicts = await outline_index_service.detect_conflicts(chapter, 1)

# 验证
assert len(conflicts) > 0
assert any(c.conflict_type == "plot" for c in conflicts)
```

---

## 📝 注意事项

### **1. 大纲必须先索引**

在AI创作前，确保大纲已经索引：

```python
# 创建大纲后自动索引
POST /api/outlines → 自动触发索引

# 或手动索引
await outline_index_service.index_outline(outline, work_id, user_id)
```

### **2. 冲突检测是异步的**

冲突检测不会阻塞章节保存：

```python
# 保存章节
chapter = Chapter(...)
db.add(chapter)
db.commit()

# 异步检测冲突
asyncio.create_task(check_outline_conflicts(...))
```

### **3. 调整是可选的**

系统会建议调整，但不强制：

```python
if conflict_result['needs_adjustment']:
    # 用户可以选择：
    # 1. 自动调整
    await adjust_chapter_with_outline(...)
    
    # 2. 手动调整
    # 用户自己修改
    
    # 3. 忽略冲突
    # 继续创作
```

---

## 🎯 核心优势

### **1. 无缝集成**
- ✅ 不影响现有功能
- ✅ 自动触发索引
- ✅ 可选启用

### **2. 智能指引**
- ✅ 创作前获取详细要求
- ✅ 包含上下文信息
- ✅ 明确关键事件

### **3. 自动检测**
- ✅ 创作后自动检测冲突
- ✅ 多维度检测（情节/角色/字数）
- ✅ 分优先级

### **4. 智能调整**
- ✅ AI反思并调整
- ✅ 以大纲为准
- ✅ 保留优点

---

## 📚 相关文档

- `/OUTLINE_DRIVEN_CREATION.md` - 完整设计文档
- `/OUTLINE_EXTRACTION_GUIDE.md` - 大纲提取指南
- `/CHAPTER_SAVE_INDEX_FLOW.md` - 章节保存索引流程

---

## ✅ 集成检查清单

- [ ] 在 `unified_index_coordinator.py` 中添加 `on_outline_created` 和 `on_outline_updated`
- [ ] 在 `outlines.py` API中触发索引
- [ ] 在 `register_tools.py` 中注册工具
- [ ] 在AI Agent中集成创作流程
- [ ] 测试大纲索引功能
- [ ] 测试冲突检测功能
- [ ] 测试自动调整功能

---

**集成完成后，你的AI创作系统将真正实现大纲驱动！** 🚀
