# 上下文感知的AI创作系统

## 🎯 核心问题

**小说 vs 代码的关键区别**：

```
代码：
- 每个文件相对独立
- 函数可以单独测试
- 依赖关系明确（import）

小说：
- 每个章节强依赖前文
- 故事线连续发展
- 角色、矛盾、伏笔需要承接
```

**核心挑战**：
> 如何让AI创作新章节时，理解前文已实现的内容，并创作未实现的内容？

---

## 🧠 Cursor的上下文管理机制

### **Cursor如何处理代码上下文**

#### **1. 多层次上下文收集**

```
用户请求：修改某个函数
    ↓
Cursor自动收集：
├─ 当前文件的完整代码
├─ 相关的import文件
├─ 调用该函数的地方
├─ 被该函数调用的地方
├─ 相关的类型定义
└─ 测试文件
    ↓
构建完整上下文
    ↓
发送给LLM
```

#### **2. 智能上下文排序**

Cursor使用**相关性评分**对上下文排序：

```python
# 相关性评分
def calculate_relevance(file, user_request):
    score = 0
    
    # 1. 直接引用 +100
    if file in direct_imports:
        score += 100
    
    # 2. 语义相似度 +50
    if semantic_similarity(file, user_request) > 0.8:
        score += 50
    
    # 3. 最近编辑 +30
    if file in recently_edited:
        score += 30
    
    # 4. 用户打开过 +20
    if file in user_opened:
        score += 20
    
    return score

# 按相关性排序
context_files = sorted(files, key=lambda f: calculate_relevance(f, request))
```

#### **3. Token预算管理**

```python
# Cursor的Token管理
max_tokens = 128000  # Claude 3.5 Sonnet
reserved_for_response = 4000
available_for_context = max_tokens - reserved_for_response

# 智能截断
def build_context(files, available_tokens):
    context = []
    used_tokens = 0
    
    for file in files:  # 已按相关性排序
        file_tokens = count_tokens(file)
        
        if used_tokens + file_tokens <= available_tokens:
            context.append(file)
            used_tokens += file_tokens
        else:
            # 截断文件，只保留最相关的部分
            truncated = truncate_file(file, available_tokens - used_tokens)
            context.append(truncated)
            break
    
    return context
```

---

## 📚 小说创作的上下文系统

### **架构设计**

```
AI创作第N章
    ↓
┌─────────────────────────────────────────────────────────┐
│              上下文收集引擎                             │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  ┌───────────────────────────────────────────────┐    │
│  │ 1. 故事线上下文（Story Context）              │    │
│  ├───────────────────────────────────────────────┤    │
│  │ - 前3章的完整内容                             │    │
│  │ - 前10章的摘要                                │    │
│  │ - 全书的故事线索引                            │    │
│  └───────────────────────────────────────────────┘    │
│                        ↓                                │
│  ┌───────────────────────────────────────────────┐    │
│  │ 2. 大纲上下文（Outline Context）              │    │
│  ├───────────────────────────────────────────────┤    │
│  │ - 当前章节的大纲要求                          │    │
│  │ - 前后章节的大纲（承上启下）                  │    │
│  │ - 当前卷的整体规划                            │    │
│  └───────────────────────────────────────────────┘    │
│                        ↓                                │
│  ┌───────────────────────────────────────────────┐    │
│  │ 3. 角色上下文（Character Context）            │    │
│  ├───────────────────────────────────────────────┤    │
│  │ - 本章涉及角色的完整档案                      │    │
│  │ - 角色在前文的发展轨迹                        │    │
│  │ - 角色关系的最新状态                          │    │
│  └───────────────────────────────────────────────┘    │
│                        ↓                                │
│  ┌───────────────────────────────────────────────┐    │
│  │ 4. 矛盾上下文（Conflict Context）             │    │
│  ├───────────────────────────────────────────────┤    │
│  │ - 当前活跃的矛盾                              │    │
│  │ - 矛盾的发展阶段                              │    │
│  │ - 本章需要推进的矛盾                          │    │
│  └───────────────────────────────────────────────┘    │
│                        ↓                                │
│  ┌───────────────────────────────────────────────┐    │
│  │ 5. 伏笔上下文（Foreshadowing Context）        │    │
│  ├───────────────────────────────────────────────┤    │
│  │ - 前文埋下的伏笔                              │    │
│  │ - 本章需要回收的伏笔                          │    │
│  │ - 本章需要埋下的新伏笔                        │    │
│  └───────────────────────────────────────────────┘    │
│                        ↓                                │
│  ┌───────────────────────────────────────────────┐    │
│  │ 6. 世界观上下文（World Context）              │    │
│  ├───────────────────────────────────────────────┤    │
│  │ - 已出现的地点、设定                          │    │
│  │ - 能力体系的使用情况                          │    │
│  │ - 世界观的展开进度                            │    │
│  └───────────────────────────────────────────────┘    │
│                                                         │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│              上下文整合与排序                           │
├─────────────────────────────────────────────────────────┤
│ - 按相关性评分                                          │
│ - Token预算管理                                         │
│ - 智能截断与摘要                                        │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│              生成创作提示词                             │
├─────────────────────────────────────────────────────────┤
│ 包含：                                                  │
│ - 前情回顾                                              │
│ - 当前任务                                              │
│ - 需要承接的内容                                        │
│ - 需要推进的内容                                        │
│ - 需要埋下的伏笔                                        │
└─────────────────────────────────────────────────────────┘
    ↓
AI创作
```

---

## 💻 实现设计

### **1. 上下文收集引擎**

```python
class CreationContextCollector:
    """
    创作上下文收集引擎
    
    参考Cursor的上下文管理，为小说创作收集完整上下文
    """
    
    async def collect_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> CreationContext:
        """
        收集创作上下文
        
        Returns:
            完整的创作上下文
        """
        logger.info(f"📚 收集第 {chapter_number} 章的创作上下文")
        
        # 并行收集所有上下文
        story_context, outline_context, character_context, \
        conflict_context, foreshadowing_context, world_context = \
            await asyncio.gather(
                self._collect_story_context(work_id, chapter_number, user_id, db),
                self._collect_outline_context(work_id, chapter_number, user_id, db),
                self._collect_character_context(work_id, chapter_number, user_id, db),
                self._collect_conflict_context(work_id, chapter_number, user_id, db),
                self._collect_foreshadowing_context(work_id, chapter_number, user_id, db),
                self._collect_world_context(work_id, chapter_number, user_id, db)
            )
        
        return CreationContext(
            work_id=work_id,
            chapter_number=chapter_number,
            story=story_context,
            outline=outline_context,
            characters=character_context,
            conflicts=conflict_context,
            foreshadowing=foreshadowing_context,
            world=world_context
        )
    
    async def _collect_story_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> StoryContext:
        """
        收集故事线上下文
        
        策略：
        - 前3章：完整内容（最重要）
        - 前4-10章：详细摘要
        - 前11+章：简要摘要
        """
        # 获取前面的章节
        previous_chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.order < chapter_number,
            Chapter.user_id == user_id
        ).order_by(Chapter.order.desc()).all()
        
        # 分层处理
        recent_chapters = []  # 前3章完整内容
        mid_chapters = []     # 前4-10章详细摘要
        early_chapters = []   # 前11+章简要摘要
        
        for i, chapter in enumerate(previous_chapters):
            if i < 3:
                # 前3章：完整内容
                recent_chapters.append({
                    "chapter_number": chapter.order,
                    "title": chapter.title,
                    "content": chapter.content,
                    "summary": await self._generate_summary(chapter.content, detail="high")
                })
            elif i < 10:
                # 前4-10章：详细摘要
                mid_chapters.append({
                    "chapter_number": chapter.order,
                    "title": chapter.title,
                    "summary": await self._generate_summary(chapter.content, detail="medium")
                })
            else:
                # 前11+章：简要摘要
                early_chapters.append({
                    "chapter_number": chapter.order,
                    "title": chapter.title,
                    "summary": await self._generate_summary(chapter.content, detail="low")
                })
        
        # 使用向量搜索找到最相关的章节
        if chapter_number > 10:
            # 获取当前章节的大纲
            current_outline = await self._get_chapter_outline(work_id, chapter_number)
            
            # 语义搜索相关章节
            relevant_chapters = await self._search_relevant_chapters(
                work_id, user_id, current_outline, limit=5
            )
        else:
            relevant_chapters = []
        
        return StoryContext(
            recent_chapters=recent_chapters,
            mid_chapters=mid_chapters,
            early_chapters=early_chapters,
            relevant_chapters=relevant_chapters
        )
    
    async def _collect_outline_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> OutlineContext:
        """
        收集大纲上下文
        
        策略：
        - 当前章节：完整大纲
        - 前后各2章：完整大纲（承上启下）
        - 当前卷：整体规划
        """
        # 获取大纲
        outline = await self._get_outline(work_id, user_id, db)
        
        if not outline:
            return OutlineContext(
                current_chapter=None,
                previous_chapters=[],
                next_chapters=[],
                current_volume=None
            )
        
        # 当前章节大纲
        current = self._find_chapter_outline(outline, chapter_number)
        
        # 前2章大纲
        previous = [
            self._find_chapter_outline(outline, chapter_number - i)
            for i in range(1, 3)
            if chapter_number - i > 0
        ]
        
        # 后2章大纲
        next_chapters = [
            self._find_chapter_outline(outline, chapter_number + i)
            for i in range(1, 3)
        ]
        
        # 当前卷的整体规划
        current_volume = self._find_volume_outline(outline, chapter_number)
        
        return OutlineContext(
            current_chapter=current,
            previous_chapters=previous,
            next_chapters=next_chapters,
            current_volume=current_volume
        )
    
    async def _collect_character_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> CharacterContext:
        """
        收集角色上下文
        
        策略：
        - 本章涉及角色：完整档案 + 发展轨迹
        - 其他重要角色：基本信息
        """
        # 从大纲获取本章涉及的角色
        outline = await self._get_outline(work_id, user_id, db)
        chapter_outline = self._find_chapter_outline(outline, chapter_number)
        
        involved_characters = []
        if chapter_outline and 'characters_involved' in chapter_outline:
            involved_characters = chapter_outline['characters_involved']
        
        # 获取角色完整信息
        characters = db.query(Character).filter(
            Character.work_id == work_id,
            Character.user_id == user_id
        ).all()
        
        main_characters = []
        other_characters = []
        
        for character in characters:
            char_info = {
                "name": character.name,
                "personality": character.personality,
                "background": character.background,
                "appearance": character.appearance
            }
            
            if character.name in involved_characters:
                # 本章涉及的角色：添加发展轨迹
                char_info["development"] = await self._get_character_development(
                    character, chapter_number, db
                )
                char_info["relationships"] = await self._get_character_relationships(
                    character, user_id, db
                )
                main_characters.append(char_info)
            else:
                # 其他角色：只保留基本信息
                other_characters.append(char_info)
        
        return CharacterContext(
            main_characters=main_characters,
            other_characters=other_characters
        )
    
    async def _collect_conflict_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> ConflictContext:
        """
        收集矛盾上下文
        
        策略：
        - 当前活跃的矛盾
        - 本章需要推进的矛盾
        - 矛盾的发展阶段
        """
        # 获取所有矛盾
        conflicts = db.query(Conflict).filter(
            Conflict.work_id == work_id,
            Conflict.user_id == user_id
        ).all()
        
        active_conflicts = []
        
        for conflict in conflicts:
            # 判断矛盾是否在本章活跃
            if self._is_conflict_active(conflict, chapter_number):
                conflict_info = {
                    "name": conflict.name,
                    "type": conflict.conflict_type,
                    "description": conflict.description,
                    "stage": self._get_conflict_stage(conflict, chapter_number),
                    "development": await self._get_conflict_development(
                        conflict, chapter_number, db
                    )
                }
                active_conflicts.append(conflict_info)
        
        return ConflictContext(
            active_conflicts=active_conflicts
        )
    
    async def _collect_foreshadowing_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> ForeshadowingContext:
        """
        收集伏笔上下文
        
        策略：
        - 前文埋下的伏笔
        - 本章需要回收的伏笔
        - 本章需要埋下的新伏笔
        """
        # 从大纲获取伏笔信息
        outline = await self._get_outline(work_id, user_id, db)
        
        # 前文的伏笔
        previous_foreshadowing = []
        for i in range(1, chapter_number):
            chapter_outline = self._find_chapter_outline(outline, i)
            if chapter_outline and 'foreshadowing' in chapter_outline:
                previous_foreshadowing.extend(chapter_outline['foreshadowing'])
        
        # 本章需要回收的伏笔
        current_chapter_outline = self._find_chapter_outline(outline, chapter_number)
        to_resolve = []
        if current_chapter_outline and 'foreshadowing_to_resolve' in current_chapter_outline:
            to_resolve = current_chapter_outline['foreshadowing_to_resolve']
        
        # 本章需要埋下的新伏笔
        to_plant = []
        if current_chapter_outline and 'foreshadowing_to_plant' in current_chapter_outline:
            to_plant = current_chapter_outline['foreshadowing_to_plant']
        
        return ForeshadowingContext(
            previous_foreshadowing=previous_foreshadowing,
            to_resolve=to_resolve,
            to_plant=to_plant
        )
    
    async def _collect_world_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> WorldContext:
        """
        收集世界观上下文
        
        策略：
        - 已出现的地点、设定
        - 能力体系的使用情况
        - 世界观的展开进度
        """
        # 获取世界观设定
        worldbuilding = db.query(WorldBuilding).filter(
            WorldBuilding.work_id == work_id,
            WorldBuilding.user_id == user_id
        ).first()
        
        if not worldbuilding:
            return WorldContext(
                settings={},
                locations=[],
                ability_system={}
            )
        
        # 分析前文中已出现的设定
        previous_chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.order < chapter_number,
            Chapter.user_id == user_id
        ).all()
        
        appeared_settings = await self._extract_appeared_settings(
            previous_chapters, worldbuilding
        )
        
        return WorldContext(
            settings=worldbuilding.settings,
            locations=appeared_settings.get('locations', []),
            ability_system=worldbuilding.ability_system,
            appeared_settings=appeared_settings
        )
```

### **2. 上下文整合与排序**

```python
class ContextIntegrator:
    """
    上下文整合器
    
    参考Cursor的Token管理，智能整合和截断上下文
    """
    
    def __init__(self, max_context_tokens: int = 100000):
        self.max_context_tokens = max_context_tokens
    
    async def integrate_context(
        self,
        context: CreationContext
    ) -> IntegratedContext:
        """
        整合上下文
        
        策略：
        1. 计算每部分的相关性评分
        2. 按评分排序
        3. 在Token预算内尽可能包含更多上下文
        4. 超出部分进行摘要或截断
        """
        # 1. 计算相关性评分
        scored_contexts = []
        
        # 故事线上下文
        scored_contexts.append({
            "type": "story",
            "content": context.story,
            "score": 100,  # 最高优先级
            "tokens": self._count_tokens(context.story)
        })
        
        # 大纲上下文
        scored_contexts.append({
            "type": "outline",
            "content": context.outline,
            "score": 95,  # 第二优先级
            "tokens": self._count_tokens(context.outline)
        })
        
        # 角色上下文
        scored_contexts.append({
            "type": "characters",
            "content": context.characters,
            "score": 90,
            "tokens": self._count_tokens(context.characters)
        })
        
        # 矛盾上下文
        scored_contexts.append({
            "type": "conflicts",
            "content": context.conflicts,
            "score": 85,
            "tokens": self._count_tokens(context.conflicts)
        })
        
        # 伏笔上下文
        scored_contexts.append({
            "type": "foreshadowing",
            "content": context.foreshadowing,
            "score": 80,
            "tokens": self._count_tokens(context.foreshadowing)
        })
        
        # 世界观上下文
        scored_contexts.append({
            "type": "world",
            "content": context.world,
            "score": 75,
            "tokens": self._count_tokens(context.world)
        })
        
        # 2. 按评分排序
        scored_contexts.sort(key=lambda x: x['score'], reverse=True)
        
        # 3. 在Token预算内整合
        integrated = {}
        used_tokens = 0
        
        for ctx in scored_contexts:
            if used_tokens + ctx['tokens'] <= self.max_context_tokens:
                # 完整包含
                integrated[ctx['type']] = ctx['content']
                used_tokens += ctx['tokens']
            else:
                # 摘要或截断
                remaining_tokens = self.max_context_tokens - used_tokens
                if remaining_tokens > 1000:  # 至少保留1000 tokens
                    summarized = await self._summarize_context(
                        ctx['content'],
                        max_tokens=remaining_tokens
                    )
                    integrated[ctx['type']] = summarized
                    used_tokens += remaining_tokens
                break
        
        logger.info(f"📊 上下文整合完成: 使用 {used_tokens}/{self.max_context_tokens} tokens")
        
        return IntegratedContext(
            contexts=integrated,
            total_tokens=used_tokens
        )
```

### **3. 创作提示词生成**

```python
class CreationPromptGenerator:
    """
    创作提示词生成器
    
    基于整合的上下文，生成结构化的创作提示词
    """
    
    async def generate_prompt(
        self,
        integrated_context: IntegratedContext,
        chapter_number: int
    ) -> str:
        """
        生成创作提示词
        """
        prompt_parts = [
            f"# 第 {chapter_number} 章创作任务",
            "",
            "---",
            ""
        ]
        
        # 1. 前情回顾
        if 'story' in integrated_context.contexts:
            prompt_parts.extend(self._build_story_recap(
                integrated_context.contexts['story']
            ))
        
        # 2. 大纲要求
        if 'outline' in integrated_context.contexts:
            prompt_parts.extend(self._build_outline_requirements(
                integrated_context.contexts['outline']
            ))
        
        # 3. 角色信息
        if 'characters' in integrated_context.contexts:
            prompt_parts.extend(self._build_character_info(
                integrated_context.contexts['characters']
            ))
        
        # 4. 矛盾推进
        if 'conflicts' in integrated_context.contexts:
            prompt_parts.extend(self._build_conflict_progression(
                integrated_context.contexts['conflicts']
            ))
        
        # 5. 伏笔处理
        if 'foreshadowing' in integrated_context.contexts:
            prompt_parts.extend(self._build_foreshadowing_guide(
                integrated_context.contexts['foreshadowing']
            ))
        
        # 6. 世界观设定
        if 'world' in integrated_context.contexts:
            prompt_parts.extend(self._build_world_settings(
                integrated_context.contexts['world']
            ))
        
        # 7. 创作指令
        prompt_parts.extend([
            "---",
            "",
            "## 📝 创作要求",
            "",
            "请基于以上信息创作本章内容，确保：",
            "",
            "1. **承接前文**：自然承接前面章节的故事线",
            "2. **符合大纲**：严格按照大纲要求展开情节",
            "3. **角色一致**：角色行为、对话符合设定和发展轨迹",
            "4. **推进矛盾**：按要求推进矛盾发展",
            "5. **处理伏笔**：回收需要回收的伏笔，埋下新的伏笔",
            "6. **遵守设定**：严格遵守世界观设定",
            "",
            "请开始创作："
        ])
        
        return '\n'.join(prompt_parts)
    
    def _build_story_recap(self, story_context: StoryContext) -> List[str]:
        """构建前情回顾"""
        parts = [
            "## 📖 前情回顾",
            ""
        ]
        
        # 最近3章的详细回顾
        if story_context.recent_chapters:
            parts.append("### 最近章节")
            parts.append("")
            
            for chapter in story_context.recent_chapters:
                parts.append(f"#### 第{chapter['chapter_number']}章：{chapter['title']}")
                parts.append("")
                parts.append(f"**摘要**：{chapter['summary']}")
                parts.append("")
        
        # 前面章节的简要回顾
        if story_context.mid_chapters:
            parts.append("### 前面章节")
            parts.append("")
            
            for chapter in story_context.mid_chapters:
                parts.append(f"- 第{chapter['chapter_number']}章《{chapter['title']}》：{chapter['summary']}")
            
            parts.append("")
        
        # 相关章节
        if story_context.relevant_chapters:
            parts.append("### 相关章节")
            parts.append("")
            parts.append("以下章节与本章内容相关：")
            parts.append("")
            
            for chapter in story_context.relevant_chapters:
                parts.append(f"- 第{chapter['chapter_number']}章：{chapter['summary']}")
            
            parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
    
    def _build_outline_requirements(self, outline_context: OutlineContext) -> List[str]:
        """构建大纲要求"""
        parts = [
            "## 📋 大纲要求",
            ""
        ]
        
        # 当前章节大纲
        if outline_context.current_chapter:
            current = outline_context.current_chapter
            
            parts.append("### 本章要求")
            parts.append("")
            parts.append(f"**章节标题**：{current.get('title', '')}")
            parts.append(f"**章节概要**：{current.get('summary', '')}")
            parts.append("")
            
            if 'key_events' in current:
                parts.append("**关键事件**（必须包含）：")
                for event in current['key_events']:
                    parts.append(f"- {event}")
                parts.append("")
            
            if 'characters_involved' in current:
                parts.append("**涉及角色**（必须出场）：")
                for char in current['characters_involved']:
                    parts.append(f"- {char}")
                parts.append("")
            
            if 'word_count_target' in current:
                parts.append(f"**目标字数**：{current['word_count_target']} 字")
                parts.append("")
        
        # 承上启下
        if outline_context.previous_chapters or outline_context.next_chapters:
            parts.append("### 承上启下")
            parts.append("")
            
            if outline_context.previous_chapters:
                parts.append("**前文铺垫**：")
                for prev in outline_context.previous_chapters:
                    if prev:
                        parts.append(f"- 第{prev.get('chapter_number')}章：{prev.get('summary', '')}")
                parts.append("")
            
            if outline_context.next_chapters:
                parts.append("**后续预告**：")
                for next_ch in outline_context.next_chapters:
                    if next_ch:
                        parts.append(f"- 第{next_ch.get('chapter_number')}章：{next_ch.get('summary', '')}")
                parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
    
    def _build_character_info(self, character_context: CharacterContext) -> List[str]:
        """构建角色信息"""
        parts = [
            "## 👥 角色信息",
            ""
        ]
        
        # 本章主要角色
        if character_context.main_characters:
            parts.append("### 本章主要角色")
            parts.append("")
            
            for char in character_context.main_characters:
                parts.append(f"#### {char['name']}")
                parts.append("")
                parts.append(f"**性格**：{char.get('personality', '')}")
                parts.append(f"**背景**：{char.get('background', '')}")
                parts.append("")
                
                if 'development' in char:
                    parts.append("**发展轨迹**：")
                    parts.append(char['development'])
                    parts.append("")
                
                if 'relationships' in char:
                    parts.append("**关系网络**：")
                    for rel in char['relationships']:
                        parts.append(f"- 与{rel['target']}：{rel['type']}（{rel['description']}）")
                    parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
    
    def _build_conflict_progression(self, conflict_context: ConflictContext) -> List[str]:
        """构建矛盾推进"""
        parts = [
            "## ⚔️ 矛盾推进",
            ""
        ]
        
        if conflict_context.active_conflicts:
            parts.append("### 本章活跃的矛盾")
            parts.append("")
            
            for conflict in conflict_context.active_conflicts:
                parts.append(f"#### {conflict['name']}")
                parts.append("")
                parts.append(f"**类型**：{conflict['type']}")
                parts.append(f"**描述**：{conflict['description']}")
                parts.append(f"**当前阶段**：{conflict['stage']}")
                parts.append("")
                
                if 'development' in conflict:
                    parts.append("**发展要求**：")
                    parts.append(conflict['development'])
                    parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
    
    def _build_foreshadowing_guide(self, foreshadowing_context: ForeshadowingContext) -> List[str]:
        """构建伏笔指引"""
        parts = [
            "## 🎯 伏笔处理",
            ""
        ]
        
        # 需要回收的伏笔
        if foreshadowing_context.to_resolve:
            parts.append("### 需要回收的伏笔")
            parts.append("")
            
            for foreshadow in foreshadowing_context.to_resolve:
                parts.append(f"- {foreshadow}")
            
            parts.append("")
        
        # 需要埋下的伏笔
        if foreshadowing_context.to_plant:
            parts.append("### 需要埋下的伏笔")
            parts.append("")
            
            for foreshadow in foreshadowing_context.to_plant:
                parts.append(f"- {foreshadow}")
            
            parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
    
    def _build_world_settings(self, world_context: WorldContext) -> List[str]:
        """构建世界观设定"""
        parts = [
            "## 🌍 世界观设定",
            ""
        ]
        
        if world_context.settings:
            parts.append("### 基本设定")
            parts.append("")
            
            for key, value in world_context.settings.items():
                parts.append(f"**{key}**：{value}")
            
            parts.append("")
        
        if world_context.appeared_settings:
            parts.append("### 已出现的设定")
            parts.append("")
            parts.append("前文中已经出现的设定，请保持一致：")
            parts.append("")
            
            for key, items in world_context.appeared_settings.items():
                if items:
                    parts.append(f"**{key}**：{', '.join(items)}")
            
            parts.append("")
        
        parts.append("---")
        parts.append("")
        
        return parts
```

---

## 🔄 完整创作流程

```python
async def context_aware_creation(
    work_id: str,
    chapter_number: int,
    user_id: int,
    db: Session,
    llm_service: Any
) -> Dict[str, Any]:
    """
    上下文感知的AI创作
    
    完整流程：
    1. 收集上下文
    2. 整合上下文
    3. 生成提示词
    4. AI创作
    5. 质量检查
    6. 迭代修复
    """
    
    # 1. 收集上下文
    logger.info(f"📚 收集创作上下文...")
    
    collector = CreationContextCollector()
    context = await collector.collect_context(work_id, chapter_number, user_id, db)
    
    # 2. 整合上下文
    logger.info(f"🔗 整合上下文...")
    
    integrator = ContextIntegrator(max_context_tokens=100000)
    integrated_context = await integrator.integrate_context(context)
    
    # 3. 生成提示词
    logger.info(f"✍️ 生成创作提示词...")
    
    prompt_generator = CreationPromptGenerator()
    creation_prompt = await prompt_generator.generate_prompt(
        integrated_context, chapter_number
    )
    
    logger.info(f"📊 提示词统计: {integrated_context.total_tokens} tokens")
    
    # 4. AI创作
    logger.info(f"🤖 AI开始创作...")
    
    content = await llm_service.generate(creation_prompt)
    
    # 5. 保存章节
    chapter = Chapter(
        id=generate_unique_hash_id(),
        work_id=work_id,
        order=chapter_number,
        title=f"第{chapter_number}章",  # 可以从大纲获取
        content=content,
        word_count=len(content),
        user_id=user_id
    )
    
    db.add(chapter)
    db.commit()
    db.refresh(chapter)
    
    # 6. 质量检查与迭代修复
    logger.info(f"🔍 质量检查...")
    
    from app.services.quality.iterative_fix_engine import get_iterative_fix_engine
    from app.services.quality.content_quality_checker import get_content_quality_checker
    
    quality_checker = get_content_quality_checker(llm_service)
    fix_engine = get_iterative_fix_engine(quality_checker, llm_service)
    
    fix_result = await fix_engine.fix_with_iteration(
        chapter=chapter,
        context=context,
        max_iterations=3
    )
    
    # 7. 更新最终内容
    if fix_result.iterations > 0:
        chapter.content = fix_result.final_content
        chapter.word_count = len(fix_result.final_content)
        db.commit()
    
    return {
        "success": True,
        "chapter_id": chapter.id,
        "quality_score": fix_result.final_quality_report.overall_score,
        "iterations": fix_result.iterations,
        "context_tokens": integrated_context.total_tokens
    }
```

---

## 📊 Token使用优化

### **分层上下文策略**

```
总Token预算：128K (Claude 3.5 Sonnet)
保留响应：8K
可用上下文：120K

分配策略：
├─ 故事线上下文：40K (33%)
│  ├─ 前3章完整：30K
│  └─ 其他章节摘要：10K
├─ 大纲上下文：20K (17%)
├─ 角色上下文：20K (17%)
├─ 矛盾上下文：15K (12%)
├─ 伏笔上下文：15K (12%)
└─ 世界观上下文：10K (8%)
```

---

## 🎯 与Cursor的对比

| 特性 | Cursor代码 | 我们的小说 | 状态 |
|------|-----------|-----------|------|
| **多层次上下文** | 文件/导入/调用 | 故事/大纲/角色/矛盾 | ✅ 完全对应 |
| **相关性排序** | 语义相似度 | 故事线相关性 | ✅ 完全一致 |
| **Token管理** | 智能截断 | 分层摘要 | ✅ 完全一致 |
| **上下文整合** | 自动收集 | 自动收集 | ✅ 完全一致 |
| **依赖追踪** | import追踪 | 故事线追踪 | ✅ 完全对应 |

---

## 🎊 总结

**上下文感知的AI创作系统**：

```
收集上下文
├─ 故事线（前3章完整 + 摘要）
├─ 大纲（当前 + 前后2章）
├─ 角色（完整档案 + 发展轨迹）
├─ 矛盾（活跃矛盾 + 发展阶段）
├─ 伏笔（前文伏笔 + 回收/埋下）
└─ 世界观（已出现设定）
    ↓
整合上下文
├─ 相关性评分
├─ Token预算管理
└─ 智能截断/摘要
    ↓
生成提示词
├─ 前情回顾
├─ 大纲要求
├─ 角色信息
├─ 矛盾推进
├─ 伏笔处理
└─ 世界观设定
    ↓
AI创作
    ↓
质量检查
    ↓
迭代修复
    ↓
完成 ✅
```

**核心优势**：
1. ✅ 完整的上下文感知
2. ✅ 故事线连续性保证
3. ✅ 参考Cursor的Token管理
4. ✅ 智能相关性排序
5. ✅ 承上启下的创作

**这是真正理解前文、创作后文的AI创作系统！** 🎉
