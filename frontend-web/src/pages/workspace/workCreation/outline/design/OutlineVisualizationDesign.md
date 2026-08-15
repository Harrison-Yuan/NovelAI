# 大纲可视化设计方案

## 1. 技术架构分析

### 1.1 数据关联关系

#### 核心关联模型
```
作品 (Work)
├── 大纲 (ProfessionalOutline)
│   ├── 核心元素 (Elements)
│   │   ├── 角色弧光 (CharacterArc)
│   │   ├── 情节节奏 (PlotPacing)
│   │   ├── 伏笔照应 (Foreshadowing)
│   │   ├── 副线支线 (Subplot)
│   │   ├── 矛盾冲突 (Conflict)
│   │   └── 世界观构建 (WorldBuilding)
│   ├── 章节结构 (Chapters)
│   │   └── 场景 (Scenes)
│   ├── 关联关系 (Relations)
│   └── 索引映射 (Indexes)
└── 章节列表 (ChapterList) - 独立管理
```

#### 关联机制设计

1. **时间线关联 (Timeline Association)**
   ```typescript
   interface TimelineNode {
     chapterId: string;     // 关联到具体章节
     sceneId?: string;      // 关联到具体场景
     order: number;         // 在章节中的顺序
     timestamp?: number;    // 故事内时间
     duration?: number;     // 持续时间
   }
   ```

2. **元素章节映射 (Element-Chapter Mapping)**
   ```typescript
   // 在大纲索引中维护
   indexes: {
     elementsByChapter: Record<string, string[]>; // chapterId -> elementIds
     elementsByType: Record<string, string[]>;    // elementType -> elementIds
     relationsByElement: Record<string, string[]>; // elementId -> relationIds
   }
   ```

3. **章节元素汇总 (Chapter Elements Summary)**
   ```typescript
   interface Chapter {
     elementsSummary: {
       characterArcs: string[];    // 本章涉及的角色弧光
       plotPacing: string[];       // 本章的情节节奏
       foreshadowing: string[];    // 本章的伏笔照应
       subplots: string[];         // 本章的副线情节
       conflicts: string[];        // 本章的矛盾冲突
       worldBuilding: string[];    // 本章的世界观展现
     };
   }
   ```

### 1.2 数据同步策略

#### 双向同步机制
```typescript
class OutlineChapterSyncService {
  // 当大纲元素更新时，同步更新相关章节
  syncElementToChapters(element: OutlineElement): void {
    element.timeline.forEach(node => {
      this.updateChapterElementSummary(node.chapterId, element);
    });
  }
  
  // 当章节更新时，同步更新相关大纲元素
  syncChapterToElements(chapter: Chapter): void {
    Object.values(chapter.elementsSummary).flat().forEach(elementId => {
      this.updateElementTimeline(elementId, chapter.id);
    });
  }
  
  // 维护索引一致性
  rebuildIndexes(): void {
    // 重建所有关联索引
  }
}
```

## 2. 可视化设计方案

### 2.1 整体布局架构

```
┌─────────────────────────────────────────────────────────────┐
│                    大纲可视化主界面                          │
├─────────────────┬───────────────────────────────────────────┤
│   导航面板       │              主视图区域                    │
│                │                                           │
│ ┌─────────────┐ │ ┌─────────────────────────────────────────┐ │
│ │ 元素类型    │ │ │            时间线视图                    │ │
│ │ - 角色弧光  │ │ │  ┌─────┬─────┬─────┬─────┬─────┬─────┐  │ │
│ │ - 情节节奏  │ │ │  │ Ch1 │ Ch2 │ Ch3 │ Ch4 │ Ch5 │ Ch6 │  │ │
│ │ - 伏笔照应  │ │ │  ├─────┼─────┼─────┼─────┼─────┼─────┤  │ │
│ │ - 副线支线  │ │ │  │ 元素│ 元素│ 元素│ 元素│ 元素│ 元素│  │ │
│ │ - 矛盾冲突  │ │ │  │ 分布│ 分布│ 分布│ 分布│ 分布│ 分布│  │ │
│ │ - 世界构建  │ │ │  └─────┴─────┴─────┴─────┴─────┴─────┘  │ │
│ └─────────────┘ │ └─────────────────────────────────────────┘ │
│                │                                           │
│ ┌─────────────┐ │ ┌─────────────────────────────────────────┐ │
│ │ 视图模式    │ │ │            关系图视图                    │ │
│ │ - 时间线    │ │ │     ○ ─── ○ ─── ○ ─── ○ ─── ○        │ │
│ │ - 关系图    │ │ │    ╱│╲   ╱│╲   ╱│╲   ╱│╲   ╱│╲       │ │
│ │ - 矩阵图    │ │ │   ○ │ ○ ○ │ ○ ○ │ ○ ○ │ ○ ○ │ ○      │ │
│ │ - 甘特图    │ │ │     │     │     │     │     │        │ │
│ └─────────────┘ │ │     ○     ○     ○     ○     ○        │ │
│                │ └─────────────────────────────────────────┘ │
├─────────────────┼───────────────────────────────────────────┤
│   属性面板       │              详情面板                      │
│                │                                           │
│ ┌─────────────┐ │ ┌─────────────────────────────────────────┐ │
│ │ 选中元素    │ │ │            元素详细信息                  │ │
│ │ 属性编辑    │ │ │  - 基本信息                             │ │
│ │             │ │ │  - 时间线分布                           │ │
│ │ 快速操作    │ │ │  - 关联关系                             │ │
│ │ - 添加关联  │ │ │  - 编辑操作                             │ │
│ │ - 复制元素  │ │ │                                         │ │
│ │ - 删除元素  │ │ │                                         │ │
│ └─────────────┘ │ └─────────────────────────────────────────┘ │
└─────────────────┴───────────────────────────────────────────┘
```

### 2.2 核心视图组件

#### 2.2.1 时间线视图 (Timeline View)
```typescript
interface TimelineViewProps {
  outline: ProfessionalOutline;
  chapters: Chapter[];
  selectedElements: string[];
  onElementSelect: (elementId: string) => void;
  onElementEdit: (elementId: string) => void;
}

// 时间线视图特点：
// 1. 横轴：章节序列
// 2. 纵轴：元素类型分层
// 3. 元素块：显示元素在章节中的分布
// 4. 连接线：显示元素跨章节的连续性
```

#### 2.2.2 关系图视图 (Relationship Graph)
```typescript
interface RelationshipGraphProps {
  elements: OutlineElement[];
  relations: ElementRelation[];
  layout: 'force' | 'hierarchical' | 'circular';
  onNodeClick: (elementId: string) => void;
  onEdgeClick: (relationId: string) => void;
}

// 关系图特点：
// 1. 节点：大纲元素
// 2. 边：元素间关联关系
// 3. 颜色编码：元素类型
// 4. 大小编码：重要性/影响力
```

#### 2.2.3 矩阵图视图 (Matrix View)
```typescript
interface MatrixViewProps {
  chapters: Chapter[];
  elements: OutlineElement[];
  showIntensity: boolean;
  onCellClick: (chapterId: string, elementId: string) => void;
}

// 矩阵图特点：
// 1. 行：章节
// 2. 列：大纲元素
// 3. 单元格：元素在章节中的强度/重要性
// 4. 热力图：直观显示分布密度
```

#### 2.2.4 甘特图视图 (Gantt Chart)
```typescript
interface GanttChartProps {
  elements: OutlineElement[];
  chapters: Chapter[];
  timeScale: 'chapter' | 'scene' | 'custom';
  onBarClick: (elementId: string, timeRange: TimeRange) => void;
}

// 甘特图特点：
// 1. 横轴：时间/章节进度
// 2. 纵轴：大纲元素
// 3. 条形：元素的时间跨度
// 4. 依赖线：元素间的时序依赖
```

### 2.3 交互设计

#### 2.3.1 多选操作
```typescript
interface MultiSelectState {
  selectedElements: Set<string>;
  selectedChapters: Set<string>;
  selectionMode: 'single' | 'multiple' | 'range';
}

// 支持的批量操作：
// 1. 批量编辑属性
// 2. 批量建立关联
// 3. 批量移动到章节
// 4. 批量复制/删除
```

#### 2.3.2 拖拽操作
```typescript
interface DragDropHandlers {
  onElementDragStart: (elementId: string) => void;
  onElementDrop: (elementId: string, targetChapterId: string) => void;
  onChapterReorder: (chapterIds: string[]) => void;
  onRelationCreate: (sourceId: string, targetId: string) => void;
}

// 拖拽功能：
// 1. 元素拖拽到章节：建立时间线关联
// 2. 章节重排序：调整章节顺序
// 3. 元素间拖拽：建立关联关系
// 4. 批量拖拽：同时移动多个元素
```

#### 2.3.3 上下文菜单
```typescript
interface ContextMenuOptions {
  element?: {
    edit: () => void;
    duplicate: () => void;
    delete: () => void;
    addRelation: () => void;
    moveToChapter: () => void;
  };
  chapter?: {
    addElement: () => void;
    editChapter: () => void;
    splitChapter: () => void;
    mergeChapter: () => void;
  };
  canvas?: {
    addElement: () => void;
    addChapter: () => void;
    selectAll: () => void;
    clearSelection: () => void;
  };
}
```

## 3. 技术实现方案

### 3.1 前端技术栈

#### 3.1.1 可视化库选择
```typescript
// 推荐技术栈：
// 1. D3.js - 自定义图表和复杂交互
// 2. React Flow - 节点关系图
// 3. Vis.js - 时间线和网络图
// 4. Recharts - 标准图表组件
// 5. Konva.js - 高性能2D画布

// 核心可视化组件架构
interface VisualizationEngine {
  renderer: 'd3' | 'canvas' | 'svg' | 'webgl';
  layout: LayoutAlgorithm;
  interaction: InteractionManager;
  animation: AnimationController;
}
```

#### 3.1.2 状态管理
```typescript
// 使用 Zustand 进行状态管理
interface OutlineVisualizationStore {
  // 数据状态
  outline: ProfessionalOutline | null;
  chapters: Chapter[];
  
  // 视图状态
  currentView: 'timeline' | 'graph' | 'matrix' | 'gantt';
  selectedElements: Set<string>;
  selectedChapters: Set<string>;
  
  // 交互状态
  isDragging: boolean;
  isEditing: boolean;
  contextMenu: ContextMenuState | null;
  
  // 过滤和搜索
  filters: ElementFilter;
  searchQuery: string;
  
  // 操作方法
  actions: {
    selectElement: (id: string, multi?: boolean) => void;
    updateElement: (id: string, updates: Partial<OutlineElement>) => void;
    createRelation: (source: string, target: string, type: RelationType) => void;
    // ... 其他操作
  };
}
```

### 3.2 性能优化策略

#### 3.2.1 虚拟化渲染
```typescript
// 对于大量元素的场景，使用虚拟化技术
interface VirtualizationConfig {
  itemHeight: number;
  overscan: number;
  threshold: number; // 超过此数量启用虚拟化
}

// 实现虚拟滚动的时间线视图
class VirtualizedTimeline {
  private visibleRange: [number, number];
  private itemCache: Map<string, RenderedItem>;
  
  render() {
    // 只渲染可见区域的元素
    const visibleItems = this.getVisibleItems();
    return visibleItems.map(item => this.renderItem(item));
  }
}
```

#### 3.2.2 增量更新
```typescript
// 使用 React.memo 和 useMemo 优化重渲染
const TimelineElement = React.memo(({ element, chapter }: {
  element: OutlineElement;
  chapter: Chapter;
}) => {
  const position = useMemo(() => 
    calculateElementPosition(element, chapter), 
    [element.id, element.timeline, chapter.order]
  );
  
  return <ElementBlock position={position} element={element} />;
});

// 使用 Immer 进行不可变状态更新
const updateElement = useCallback((id: string, updates: Partial<OutlineElement>) => {
  setOutline(produce(draft => {
    const element = findElement(draft, id);
    if (element) {
      Object.assign(element, updates);
      // 更新相关索引
      updateIndexes(draft, element);
    }
  }));
}, []);
```

#### 3.2.3 数据预处理
```typescript
// 预计算布局和位置信息
class LayoutCalculator {
  private layoutCache = new Map<string, LayoutResult>();
  
  calculateLayout(outline: ProfessionalOutline): LayoutResult {
    const cacheKey = this.getCacheKey(outline);
    
    if (this.layoutCache.has(cacheKey)) {
      return this.layoutCache.get(cacheKey)!;
    }
    
    const layout = this.computeLayout(outline);
    this.layoutCache.set(cacheKey, layout);
    return layout;
  }
  
  private computeLayout(outline: ProfessionalOutline): LayoutResult {
    // 复杂的布局计算逻辑
    return {
      elementPositions: new Map(),
      chapterPositions: new Map(),
      connectionPaths: [],
      bounds: { width: 0, height: 0 }
    };
  }
}
```

### 3.3 数据持久化

#### 3.3.1 本地缓存策略
```typescript
// 使用 IndexedDB 进行本地缓存
class OutlineCache {
  private db: IDBDatabase;
  
  async saveOutline(outline: ProfessionalOutline): Promise<void> {
    const transaction = this.db.transaction(['outlines'], 'readwrite');
    const store = transaction.objectStore('outlines');
    
    await store.put({
      id: outline.id,
      data: outline,
      timestamp: Date.now(),
      version: outline.version
    });
  }
  
  async loadOutline(id: string): Promise<ProfessionalOutline | null> {
    const transaction = this.db.transaction(['outlines'], 'readonly');
    const store = transaction.objectStore('outlines');
    const result = await store.get(id);
    
    return result?.data || null;
  }
}
```

#### 3.3.2 实时同步
```typescript
// 使用 WebSocket 进行实时同步
class OutlineSyncService {
  private ws: WebSocket;
  private pendingChanges: Change[] = [];
  
  connect(outlineId: string) {
    this.ws = new WebSocket(`ws://localhost:8000/outline/${outlineId}/sync`);
    
    this.ws.onmessage = (event) => {
      const change = JSON.parse(event.data) as Change;
      this.applyRemoteChange(change);
    };
  }
  
  sendChange(change: Change) {
    if (this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(JSON.stringify(change));
    } else {
      this.pendingChanges.push(change);
    }
  }
}
```

## 4. 用户体验设计

### 4.1 响应式设计

```typescript
// 适配不同屏幕尺寸
interface ResponsiveConfig {
  breakpoints: {
    mobile: number;    // < 768px
    tablet: number;    // 768px - 1024px
    desktop: number;   // > 1024px
  };
  
  layouts: {
    mobile: {
      showSidebar: false;
      stackViews: true;
      simplifiedControls: true;
    };
    tablet: {
      showSidebar: true;
      stackViews: false;
      simplifiedControls: false;
    };
    desktop: {
      showSidebar: true;
      stackViews: false;
      simplifiedControls: false;
    };
  };
}
```

### 4.2 无障碍设计

```typescript
// 键盘导航支持
interface KeyboardNavigation {
  shortcuts: {
    'Ctrl+A': 'selectAll';
    'Delete': 'deleteSelected';
    'Ctrl+C': 'copySelected';
    'Ctrl+V': 'pasteElements';
    'Ctrl+Z': 'undo';
    'Ctrl+Y': 'redo';
    'Tab': 'navigateNext';
    'Shift+Tab': 'navigatePrevious';
  };
}

// ARIA 标签和语义化
const TimelineElement = ({ element }: { element: OutlineElement }) => {
  return (
    <div
      role="button"
      tabIndex={0}
      aria-label={`${element.type}: ${element.title}`}
      aria-describedby={`element-${element.id}-description`}
      onKeyDown={handleKeyDown}
    >
      {/* 元素内容 */}
    </div>
  );
};
```

### 4.3 引导和帮助

```typescript
// 新手引导系统
interface TutorialStep {
  target: string;
  title: string;
  content: string;
  position: 'top' | 'bottom' | 'left' | 'right';
  action?: () => void;
}

const tutorialSteps: TutorialStep[] = [
  {
    target: '.element-panel',
    title: '大纲元素面板',
    content: '这里显示所有的大纲元素，包括角色弧光、情节节奏等',
    position: 'right'
  },
  {
    target: '.timeline-view',
    title: '时间线视图',
    content: '在这里可以看到元素在各章节中的分布情况',
    position: 'top'
  }
  // ... 更多步骤
];
```

## 5. 实施计划

### 5.1 开发阶段

#### 第一阶段：基础架构 (2周)
- [ ] 数据结构设计和类型定义
- [ ] 基础组件架构搭建
- [ ] 状态管理系统实现
- [ ] 基础的CRUD操作

#### 第二阶段：核心视图 (3周)
- [ ] 时间线视图实现
- [ ] 关系图视图实现
- [ ] 基础交互功能
- [ ] 元素编辑功能

#### 第三阶段：高级功能 (2周)
- [ ] 矩阵图和甘特图视图
- [ ] 拖拽和多选操作
- [ ] 搜索和过滤功能
- [ ] 导入导出功能

#### 第四阶段：优化和完善 (1周)
- [ ] 性能优化
- [ ] 响应式适配
- [ ] 无障碍支持
- [ ] 用户体验优化

### 5.2 技术风险评估

#### 高风险项
1. **复杂关系图的性能问题**
   - 风险：大量节点和边的渲染性能
   - 缓解：虚拟化、LOD技术、WebGL渲染

2. **实时同步的数据一致性**
   - 风险：多用户编辑冲突
   - 缓解：操作转换算法、冲突检测机制

#### 中风险项
1. **复杂交互的用户体验**
   - 风险：学习成本高、操作复杂
   - 缓解：渐进式引导、智能默认值

2. **跨浏览器兼容性**
   - 风险：不同浏览器的渲染差异
   - 缓解：充分测试、Polyfill支持

### 5.3 成功指标

#### 功能指标
- [ ] 支持6种核心元素类型的完整管理
- [ ] 支持4种不同的可视化视图
- [ ] 支持实时协作编辑
- [ ] 响应时间 < 200ms (常规操作)

#### 用户体验指标
- [ ] 新用户完成首次大纲创建时间 < 10分钟
- [ ] 用户满意度评分 > 4.5/5
- [ ] 功能发现率 > 80%
- [ ] 错误率 < 2%

## 6. 总结

这个可视化大纲设计方案提供了：

1. **完整的技术架构**：从数据模型到前端实现的全栈方案
2. **灵活的可视化方式**：多种视图满足不同的使用场景
3. **强大的交互能力**：支持复杂的编辑和管理操作
4. **优秀的用户体验**：响应式设计和无障碍支持
5. **可扩展的架构**：支持未来功能的持续迭代

通过这个方案，用户可以直观地管理复杂的小说大纲，清晰地看到各种元素在章节中的分布和关联关系，大大提升创作效率和质量。