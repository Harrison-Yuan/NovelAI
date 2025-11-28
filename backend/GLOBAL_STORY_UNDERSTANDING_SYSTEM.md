# 全局故事理解系统

## 🎯 核心问题

**之前设计的局限性**：
```
只看前3章完整内容
    ↓
只知道局部上下文
    ↓
❌ 不知道全局故事进展
❌ 不知道整体故事阶段
❌ 不知道全局矛盾状态
❌ 不知道角色完整发展
```

**正确的做法**：
```
理解全文
    ↓
知道全局故事进展
    ↓
知道当前处于哪个阶段
    ↓
基于全局理解创作
```

---

## 🧠 Cursor的全局理解机制

### **Cursor如何理解整个项目**

#### **1. 项目级索引**

```
打开项目
    ↓
Cursor自动：
├─ 扫描所有文件
├─ 构建项目结构图
├─ 识别关键模块
├─ 建立依赖关系图
└─ 生成项目摘要
    ↓
存储到向量数据库
    ↓
随时可以检索
```

#### **2. 分层理解**

```
L1: 项目级理解
├─ 项目整体架构
├─ 主要模块功能
└─ 技术栈和依赖

L2: 模块级理解
├─ 每个模块的功能
├─ 模块间的关系
└─ 关键接口

L3: 文件级理解
├─ 每个文件的作用
├─ 主要函数和类
└─ 与其他文件的关系

L4: 代码块级理解
├─ 具体实现细节
├─ 算法逻辑
└─ 边界情况
```

#### **3. 动态上下文构建**

```python
# Cursor的动态上下文策略
def build_context(user_request, project):
    context = []
    
    # 1. 项目级摘要（始终包含）
    context.append(project.summary)
    
    # 2. 相关模块（语义搜索）
    relevant_modules = semantic_search(user_request, project.modules)
    context.extend(relevant_modules)
    
    # 3. 具体文件（按相关性）
    relevant_files = semantic_search(user_request, project.files)
    context.extend(relevant_files)
    
    # 4. Token预算管理
    context = truncate_to_budget(context, max_tokens=100000)
    
    return context
```

---

## 📚 小说的全局理解系统

### **架构设计**

```
小说全文
    ↓
┌─────────────────────────────────────────────────────────┐
│              全局故事分析引擎                           │
├─────────────────────────────────────────────────────────┤
│                                                         │
│  ┌───────────────────────────────────────────────┐    │
│  │ L1: 作品级理解                                │    │
│  ├───────────────────────────────────────────────┤    │
│  │ - 整体故事概要                                │    │
│  │ - 叙事结构（三幕式/起承转合）                 │    │
│  │ - 主要故事线                                  │    │
│  │ - 当前故事阶段（开端/发展/高潮/结局）        │    │
│  │ - 整体进度（已写30章/共100章）               │    │
│  └───────────────────────────────────────────────┘    │
│                        ↓                                │
│  ┌───────────────────────────────────────────────┐    │
│  │ L2: 卷级理解                                  │    │
│  ├───────────────────────────────────────────────┤    │
│  │ - 每卷的主题和目标                            │    │
│  │ - 卷内故事线发展                              │    │
│  │ - 卷的完成状态                                │    │
│  └───────────────────────────────────────────────┘    │
│                        ↓                                │
│  ┌───────────────────────────────────────────────┐    │
│  │ L3: 章节级理解                                │    │
│  ├───────────────────────────────────────────────┤    │
│  │ - 每章的核心事件                              │    │
│  │ - 章节间的因果关系                            │    │
│  │ - 章节在整体中的作用                          │    │
│  └───────────────────────────────────────────────┘    │
│                        ↓                                │
│  ┌───────────────────────────────────────────────┐    │
│  │ L4: 元素级理解                                │    │
│  ├───────────────────────────────────────────────┤    │
│  │ - 角色完整发展弧光                            │    │
│  │ - 矛盾完整发展轨迹                            │    │
│  │ - 伏笔的埋设和回收                            │    │
│  │ - 世界观的展开进度                            │    │
│  └───────────────────────────────────────────────┘    │
│                                                         │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│              全局故事状态                               │
├─────────────────────────────────────────────────────────┤
│ - 当前故事阶段：发展期（第30章/共100章）               │
│ - 主线进度：60%                                         │
│ - 活跃矛盾：3个                                         │
│ - 未回收伏笔：5个                                       │
│ - 角色发展状态：主角成长期                             │
└─────────────────────────────────────────────────────────┘
    ↓
┌─────────────────────────────────────────────────────────┐
│              动态上下文构建                             │
├─────────────────────────────────────────────────────────┤
│ 创作第N章时：                                           │
│ 1. 全局摘要（始终包含）                                │
│ 2. 当前阶段的关键信息                                  │
│ 3. 相关章节（语义搜索）                                │
│ 4. 局部上下文（前3章完整）                             │
└─────────────────────────────────────────────────────────┘
```

---

## 💻 实现设计

### **1. 全局故事分析引擎**

```python
class GlobalStoryAnalyzer:
    """
    全局故事分析引擎
    
    参考Cursor的项目级理解，分析整部小说的全局状态
    """
    
    async def analyze_full_story(
        self,
        work_id: str,
        user_id: int,
        db: Session
    ) -> GlobalStoryState:
        """
        分析整部小说
        
        Returns:
            全局故事状态
        """
        logger.info(f"🌍 开始全局故事分析: {work_id}")
        
        # 获取所有章节
        all_chapters = db.query(Chapter).filter(
            Chapter.work_id == work_id,
            Chapter.user_id == user_id
        ).order_by(Chapter.order).all()
        
        if not all_chapters:
            return GlobalStoryState(
                work_id=work_id,
                total_chapters=0,
                current_stage="未开始",
                summary="尚未开始创作"
            )
        
        # 并行分析
        work_level, volume_level, chapter_level, element_level = \
            await asyncio.gather(
                self._analyze_work_level(all_chapters, work_id, user_id, db),
                self._analyze_volume_level(all_chapters, work_id, user_id, db),
                self._analyze_chapter_level(all_chapters),
                self._analyze_element_level(all_chapters, work_id, user_id, db)
            )
        
        # 确定当前故事阶段
        current_stage = self._determine_story_stage(
            len(all_chapters),
            work_level,
            element_level
        )
        
        logger.info(f"✅ 全局分析完成: 当前阶段 {current_stage}")
        
        return GlobalStoryState(
            work_id=work_id,
            total_chapters=len(all_chapters),
            current_stage=current_stage,
            work_level=work_level,
            volume_level=volume_level,
            chapter_level=chapter_level,
            element_level=element_level
        )
    
    async def _analyze_work_level(
        self,
        all_chapters: List[Chapter],
        work_id: str,
        user_id: int,
        db: Session
    ) -> WorkLevelAnalysis:
        """
        作品级分析
        
        分析整体故事概要、叙事结构、主要故事线
        """
        # 获取作品信息
        work = db.query(Work).filter(
            Work.id == work_id,
            Work.user_id == user_id
        ).first()
        
        # 获取大纲
        outline = None
        if work and work.outline_template_id:
            outline = db.query(Outline).filter(
                Outline.id == work.outline_template_id
            ).first()
        
        # 使用LLM生成整体故事概要
        full_content = "\n\n".join([
            f"第{ch.order}章 {ch.title}\n{ch.content}"
            for ch in all_chapters
        ])
        
        # 如果内容太长，使用章节摘要
        if len(full_content) > 200000:  # 约100K tokens
            chapter_summaries = []
            for ch in all_chapters:
                summary = await self._generate_chapter_summary(ch)
                chapter_summaries.append(
                    f"第{ch.order}章 {ch.title}: {summary}"
                )
            full_content = "\n".join(chapter_summaries)
        
        prompt = f"""
请分析以下小说的整体情况：

{full_content}

请以JSON格式返回：
{{
    "overall_summary": "整体故事概要（500字以内）",
    "narrative_structure": "叙事结构（三幕式/起承转合/英雄之旅等）",
    "main_storylines": [
        {{
            "name": "故事线名称",
            "description": "故事线描述",
            "progress": "进度百分比（0-100）"
        }}
    ],
    "themes": ["主题1", "主题2"],
    "tone": "整体基调（轻松/严肃/悲伤/热血等）"
}}
"""
        
        try:
            result = await self.llm_service.analyze(prompt)
            
            return WorkLevelAnalysis(
                overall_summary=result.get('overall_summary', ''),
                narrative_structure=result.get('narrative_structure', ''),
                main_storylines=result.get('main_storylines', []),
                themes=result.get('themes', []),
                tone=result.get('tone', ''),
                total_word_count=sum(ch.word_count for ch in all_chapters),
                outline=outline.structure if outline else None
            )
        
        except Exception as e:
            logger.error(f"作品级分析失败: {str(e)}")
            
            # 降级方案：简单统计
            return WorkLevelAnalysis(
                overall_summary=f"已创作{len(all_chapters)}章",
                narrative_structure="未知",
                main_storylines=[],
                themes=[],
                tone="",
                total_word_count=sum(ch.word_count for ch in all_chapters),
                outline=outline.structure if outline else None
            )
    
    async def _analyze_volume_level(
        self,
        all_chapters: List[Chapter],
        work_id: str,
        user_id: int,
        db: Session
    ) -> List[VolumeLevelAnalysis]:
        """
        卷级分析
        
        分析每卷的主题、目标、完成状态
        """
        # 获取卷信息
        volumes = db.query(Volume).filter(
            Volume.work_id == work_id,
            Volume.user_id == user_id
        ).order_by(Volume.order).all()
        
        if not volumes:
            # 如果没有卷，将所有章节视为一卷
            return [VolumeLevelAnalysis(
                volume_number=1,
                volume_title="全书",
                chapter_range=(1, len(all_chapters)),
                theme="",
                progress=100.0,
                status="进行中"
            )]
        
        volume_analyses = []
        
        for volume in volumes:
            # 获取该卷的章节
            volume_chapters = [
                ch for ch in all_chapters
                if ch.volume_id == volume.id
            ]
            
            if not volume_chapters:
                continue
            
            # 分析卷的完成状态
            chapter_range = (
                min(ch.order for ch in volume_chapters),
                max(ch.order for ch in volume_chapters)
            )
            
            # TODO: 使用LLM分析卷的主题和进度
            
            volume_analyses.append(VolumeLevelAnalysis(
                volume_number=volume.order,
                volume_title=volume.title,
                chapter_range=chapter_range,
                theme="",
                progress=100.0,  # 简化：已写章节视为100%
                status="进行中"
            ))
        
        return volume_analyses
    
    async def _analyze_chapter_level(
        self,
        all_chapters: List[Chapter]
    ) -> List[ChapterLevelAnalysis]:
        """
        章节级分析
        
        分析每章的核心事件、因果关系、作用
        """
        chapter_analyses = []
        
        for chapter in all_chapters:
            # 生成章节摘要
            summary = await self._generate_chapter_summary(chapter)
            
            # TODO: 使用LLM分析章节的核心事件和作用
            
            chapter_analyses.append(ChapterLevelAnalysis(
                chapter_number=chapter.order,
                chapter_title=chapter.title,
                summary=summary,
                key_events=[],
                role_in_story="",
                word_count=chapter.word_count
            ))
        
        return chapter_analyses
    
    async def _analyze_element_level(
        self,
        all_chapters: List[Chapter],
        work_id: str,
        user_id: int,
        db: Session
    ) -> ElementLevelAnalysis:
        """
        元素级分析
        
        分析角色发展、矛盾轨迹、伏笔、世界观展开
        """
        # 获取角色
        characters = db.query(Character).filter(
            Character.work_id == work_id,
            Character.user_id == user_id
        ).all()
        
        # 分析每个角色的发展轨迹
        character_arcs = []
        for character in characters:
            arc = await self._analyze_character_arc(character, all_chapters)
            character_arcs.append(arc)
        
        # TODO: 分析矛盾轨迹、伏笔、世界观
        
        return ElementLevelAnalysis(
            character_arcs=character_arcs,
            conflict_trajectories=[],
            foreshadowing_status=[],
            worldbuilding_progress={}
        )
    
    def _determine_story_stage(
        self,
        chapter_count: int,
        work_level: WorkLevelAnalysis,
        element_level: ElementLevelAnalysis
    ) -> str:
        """
        确定当前故事阶段
        
        基于章节数、故事线进度、矛盾状态等判断
        """
        if not work_level.outline:
            # 没有大纲，基于章节数简单判断
            if chapter_count < 10:
                return "开端期"
            elif chapter_count < 50:
                return "发展期"
            elif chapter_count < 80:
                return "高潮期"
            else:
                return "结局期"
        
        # 有大纲，基于大纲进度判断
        total_chapters = work_level.outline.get('total_chapters', 100)
        progress = chapter_count / total_chapters * 100
        
        if progress < 20:
            return "开端期"
        elif progress < 60:
            return "发展期"
        elif progress < 90:
            return "高潮期"
        else:
            return "结局期"
    
    async def _generate_chapter_summary(self, chapter: Chapter) -> str:
        """生成章节摘要"""
        if len(chapter.content) <= 500:
            return chapter.content
        
        # TODO: 使用LLM生成更好的摘要
        return chapter.content[:500] + "..."
    
    async def _analyze_character_arc(
        self,
        character: Character,
        all_chapters: List[Chapter]
    ) -> CharacterArc:
        """分析角色发展弧光"""
        # 找出角色出现的章节
        appearances = []
        for chapter in all_chapters:
            if character.name in chapter.content:
                appearances.append(chapter.order)
        
        return CharacterArc(
            character_name=character.name,
            appearances=appearances,
            development_stage="",  # TODO: 使用LLM分析
            key_moments=[]
        )


@dataclass
class GlobalStoryState:
    """全局故事状态"""
    work_id: str
    total_chapters: int
    current_stage: str  # 开端期/发展期/高潮期/结局期
    work_level: WorkLevelAnalysis = None
    volume_level: List[VolumeLevelAnalysis] = None
    chapter_level: List[ChapterLevelAnalysis] = None
    element_level: ElementLevelAnalysis = None


@dataclass
class WorkLevelAnalysis:
    """作品级分析"""
    overall_summary: str  # 整体故事概要
    narrative_structure: str  # 叙事结构
    main_storylines: List[Dict]  # 主要故事线
    themes: List[str]  # 主题
    tone: str  # 基调
    total_word_count: int  # 总字数
    outline: Optional[Dict]  # 大纲


@dataclass
class VolumeLevelAnalysis:
    """卷级分析"""
    volume_number: int
    volume_title: str
    chapter_range: tuple  # (起始章节, 结束章节)
    theme: str  # 卷主题
    progress: float  # 完成进度
    status: str  # 状态


@dataclass
class ChapterLevelAnalysis:
    """章节级分析"""
    chapter_number: int
    chapter_title: str
    summary: str
    key_events: List[str]
    role_in_story: str  # 在整体故事中的作用
    word_count: int


@dataclass
class ElementLevelAnalysis:
    """元素级分析"""
    character_arcs: List['CharacterArc']
    conflict_trajectories: List[Dict]
    foreshadowing_status: List[Dict]
    worldbuilding_progress: Dict


@dataclass
class CharacterArc:
    """角色发展弧光"""
    character_name: str
    appearances: List[int]  # 出现的章节
    development_stage: str  # 发展阶段
    key_moments: List[Dict]  # 关键时刻
```

### **2. 全局状态缓存**

```python
class GlobalStoryStateCache:
    """
    全局故事状态缓存
    
    避免每次都重新分析全文
    """
    
    def __init__(self):
        self.cache: Dict[str, GlobalStoryState] = {}
        self.last_update: Dict[str, datetime] = {}
    
    async def get_or_analyze(
        self,
        work_id: str,
        user_id: int,
        db: Session,
        analyzer: GlobalStoryAnalyzer,
        force_refresh: bool = False
    ) -> GlobalStoryState:
        """
        获取或分析全局状态
        
        策略：
        - 如果缓存存在且新鲜（< 10分钟），直接返回
        - 否则重新分析
        """
        cache_key = f"{work_id}_{user_id}"
        
        # 检查缓存
        if not force_refresh and cache_key in self.cache:
            last_update = self.last_update.get(cache_key)
            if last_update and (datetime.now() - last_update).seconds < 600:
                logger.info(f"📦 使用缓存的全局状态")
                return self.cache[cache_key]
        
        # 重新分析
        logger.info(f"🔄 重新分析全局状态")
        state = await analyzer.analyze_full_story(work_id, user_id, db)
        
        # 更新缓存
        self.cache[cache_key] = state
        self.last_update[cache_key] = datetime.now()
        
        return state
    
    def invalidate(self, work_id: str, user_id: int):
        """使缓存失效"""
        cache_key = f"{work_id}_{user_id}"
        if cache_key in self.cache:
            del self.cache[cache_key]
        if cache_key in self.last_update:
            del self.last_update[cache_key]
```

### **3. 增强的上下文收集器**

```python
class EnhancedContextCollector:
    """
    增强的上下文收集器
    
    结合全局理解和局部上下文
    """
    
    def __init__(self, llm_service=None):
        self.llm_service = llm_service
        self.global_analyzer = GlobalStoryAnalyzer(llm_service)
        self.global_cache = GlobalStoryStateCache()
    
    async def collect_context(
        self,
        work_id: str,
        chapter_number: int,
        user_id: int,
        db: Session
    ) -> EnhancedCreationContext:
        """
        收集增强的创作上下文
        
        包含：
        1. 全局故事状态
        2. 局部上下文（前3章完整）
        3. 相关章节（语义搜索）
        """
        logger.info(f"🌍 收集增强上下文: 第{chapter_number}章")
        
        # 1. 获取全局故事状态
        global_state = await self.global_cache.get_or_analyze(
            work_id, user_id, db, self.global_analyzer
        )
        
        # 2. 收集局部上下文（使用原有的收集器）
        from app.services.creation.context_collector import get_context_collector
        
        local_collector = get_context_collector(self.llm_service)
        local_context = await local_collector.collect_context(
            work_id, chapter_number, user_id, db
        )
        
        # 3. 语义搜索相关章节
        relevant_chapters = await self._search_relevant_chapters(
            work_id, user_id, chapter_number, global_state, db
        )
        
        return EnhancedCreationContext(
            global_state=global_state,
            local_context=local_context,
            relevant_chapters=relevant_chapters
        )
    
    async def _search_relevant_chapters(
        self,
        work_id: str,
        user_id: int,
        current_chapter: int,
        global_state: GlobalStoryState,
        db: Session
    ) -> List[Dict]:
        """
        语义搜索相关章节
        
        基于当前章节的大纲要求，找到最相关的历史章节
        """
        # TODO: 使用Faiss向量搜索
        return []


@dataclass
class EnhancedCreationContext:
    """增强的创作上下文"""
    global_state: GlobalStoryState  # 全局故事状态
    local_context: CreationContext  # 局部上下文
    relevant_chapters: List[Dict]  # 相关章节
```

---

## 🔄 增强的创作流程

```python
async def enhanced_context_aware_creation(
    work_id: str,
    chapter_number: int,
    user_id: int,
    db: Session,
    llm_service: Any
) -> Dict[str, Any]:
    """
    基于全局理解的AI创作
    """
    
    # 1. 收集增强上下文（包含全局理解）
    collector = EnhancedContextCollector(llm_service)
    context = await collector.collect_context(
        work_id, chapter_number, user_id, db
    )
    
    # 2. 生成增强提示词
    prompt = f"""
# 第 {chapter_number} 章创作任务

## 🌍 全局故事状态

**整体进度**：第{chapter_number}章 / 共{context.global_state.total_chapters}章

**当前阶段**：{context.global_state.current_stage}

**整体故事概要**：
{context.global_state.work_level.overall_summary}

**主要故事线进度**：
{self._format_storylines(context.global_state.work_level.main_storylines)}

**叙事结构**：{context.global_state.work_level.narrative_structure}

---

## 📖 局部上下文

[前3章完整内容...]

---

## 📋 本章要求

[大纲要求...]

---

## 📝 创作指令

请基于以上**全局理解**和**局部上下文**创作本章内容，确保：

1. **符合全局进度**：本章处于{context.global_state.current_stage}，请把握好节奏
2. **推进主线**：注意推进主要故事线的发展
3. **承接前文**：自然承接前面章节
4. **符合大纲**：严格按照大纲要求
5. **保持一致**：角色、设定、基调与全局保持一致

请开始创作：
"""
    
    # 3. AI创作
    content = await llm_service.generate(prompt)
    
    # 4. 保存并质量检查
    # ...
    
    return {
        "success": True,
        "global_stage": context.global_state.current_stage,
        "total_chapters": context.global_state.total_chapters
    }
```

---

## 📊 Token使用优化

### **分层Token分配**

```
总预算：128K (Claude 3.5 Sonnet)
保留响应：8K
可用上下文：120K

新的分配策略：
├─ 全局摘要：10K (8%)
│  ├─ 整体故事概要：3K
│  ├─ 主要故事线：3K
│  ├─ 当前阶段分析：2K
│  └─ 角色/矛盾状态：2K
│
├─ 局部上下文：80K (67%)
│  ├─ 前3章完整：50K
│  ├─ 前10章摘要：20K
│  └─ 相关章节：10K
│
├─ 大纲要求：15K (12%)
├─ 角色信息：10K (8%)
└─ 其他：5K (4%)
```

---

## 🎯 核心优势

### **1. 全局理解**
```
分析全文
    ↓
知道整体进度
    ↓
知道当前阶段
    ↓
基于全局创作
```

### **2. 分层理解**
```
L1: 作品级（整体概要）
L2: 卷级（卷主题）
L3: 章节级（核心事件）
L4: 元素级（角色/矛盾）
```

### **3. 动态上下文**
```
全局摘要（始终包含）
    +
局部上下文（前3章完整）
    +
相关章节（语义搜索）
    =
完整的创作上下文
```

---

## 🎊 总结

**全局故事理解系统**：

```
分析全文
    ↓
L1: 作品级理解（整体概要、故事阶段）
L2: 卷级理解（卷主题、进度）
L3: 章节级理解（核心事件、作用）
L4: 元素级理解（角色弧光、矛盾轨迹）
    ↓
全局故事状态
    ↓
结合局部上下文
    ↓
AI创作（基于全局理解）
    ↓
完成 ✅
```

**核心价值**：
1. ✅ 理解全文（不只是前几章）
2. ✅ 知道整体进度
3. ✅ 知道当前阶段
4. ✅ 基于全局理解创作
5. ✅ 参考Cursor的分层理解

**这是真正理解全文的AI创作系统！** 🎉
