# NovelAI 统一设计标准（DESIGN STANDARD）

> 本文件是官网（frontend-web）与桌面端（frontend-electron）**唯一的视觉设计标准**。
> 所有 UI（页面 / 面板 / 组件 / 弹窗）必须按本标准的 tokens 与规范设计。
> 标准追求：**高级感、层次感、舒适度、可信赖**——让用户第一眼就有"产品认真、靠谱"的信服感。

---

## 1. 设计原则

| 原则 | 含义 | 落地 |
|---|---|---|
| **克制 (Restraint)** | 视觉元素少而精，留白是高级感的核心 | 卡片 ≤2 层边框/阴影，装饰不抢内容 |
| **层次 (Hierarchy)** | 通过字号、色阶、间距制造清晰的信息层级 | 主文字/次文字/弱化文字三级（ink tokens） |
| **细腻 (Refinement)** | 细线边框、柔和阴影、克制的动效 | 边框 1px、阴影多层低透明度、动画 200-300ms |
| **统一 (Consistency)** | 同一语义永远用同一 token | 禁止硬编码色值/字号，一律取 tokens |

---

## 2. 色系（明暗双 Tokens）

品牌主色：**Indigo**（靛蓝），渐变 `#818cf8 → #60a5fa → #c084fc`（靛蓝→蓝→紫）。

### 2.1 品牌色（明暗一致）

| Token | 值 | 用途 |
|---|---|---|
| `brand-300` | `#a5b4fc` | 品牌浅色背景 / 选中态底色 |
| `brand-400` | `#818cf8` | 品牌渐变起点 / 主强调 |
| `brand-500` | `#6366f1` | **主品牌色**（按钮/链接/激活态） |
| `brand-600` | `#4f46e5` | 主品牌 hover |
| `brand-blue` | `#60a5fa` | 渐变中间色 |
| `brand-purple` | `#c084fc` | 渐变终点 |

### 2.2 文字层级 `ink`（明暗双值）

| Token | Light | Dark | 用途 |
|---|---|---|---|
| `ink-primary` | `#1d1d1f` | `#f5f5f7` | 标题 / 正文主文字 |
| `ink-secondary` | `#6e6e73` | `#86868b` | 次级说明文字 |
| `ink-tertiary` | `#86868b` | `#6e6e73` | 时间戳 / 弱化辅助文字 |

### 2.3 表面层级 `surface`（明暗双值，玻璃卡片）

| Token | Light | Dark | 用途 |
|---|---|---|---|
| `surface-1` | `rgba(0,0,0,0.02)` | `rgba(255,255,255,0.02)` | 页面底色微差 / 输入框 |
| `surface-2` | `rgba(0,0,0,0.045)` | `rgba(255,255,255,0.05)` | hover 态 / 次级面板 |
| `surface-3` | `rgba(0,0,0,0.07)` | `rgba(255,255,255,0.08)` | 浮层 / 选中态 |

### 2.4 边框层级 `line`（明暗双值，细腻细线）

| Token | Light | Dark | 用途 |
|---|---|---|---|
| `line-1` | `rgba(0,0,0,0.06)` | `rgba(255,255,255,0.05)` | 卡片默认边框 |
| `line-2` | `rgba(0,0,0,0.1)` | `rgba(255,255,255,0.1)` | 分割线 / 输入框 |
| `line-3` | `rgba(0,0,0,0.16)` | `rgba(255,255,255,0.16)` | 强调边框 |

### 2.5 语义色（明暗一致，Apple 语义）

| Token | 值 | 用途 |
|---|---|---|
| success | `#34c759` | 成功 / 已修复 |
| warning | `#ff9500` | 警告 / 待处理 |
| error | `#ff3b30` | 错误 / 危险 |
| info | `#5ac8fa` | 信息 / 已采纳 |

### 2.6 页面背景

| 模式 | 页面底 | 卡片底 |
|---|---|---|
| Light | `#fafafa` | `#ffffff` |
| Dark | `#0d0d0f` | `#1c1c1e` |

---

## 3. 字体与字号

字体栈：`Inter, -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", sans-serif`

| Token | 字号/行高 | 用途 |
|---|---|---|
| `text-display` | 84px / 1.05，字距 -0.02em | 首页大标题（官网） |
| `text-hero` | 56px / 1.1，字距 -0.02em | 页面主标题 |
| `text-section` | 60px / 1.1 | 板块标题 |
| `text-cardTitle` | 28px / 1.25，字距 -0.01em | 卡片标题 |
| 常规层级 | 14px 正文 / 13px 面板标题 / 12px 次级 / 11px 弱化 / 10px 徽章 | 桌面面板字号规范 |

**桌面面板字号规范（右侧工具栏面板）**：标题 13px 半粗，正文 12px，辅助 11px，徽章 10px。紧凑但不拥挤，行高 1.5-1.7。

---

## 4. 间距

基于 **4px 网格**：`4 / 8 / 12 / 16 / 20 / 24 / 32 / 48`
- 卡片内边距：12-16px（桌面紧凑面板 10-12px）
- 列表项间距：8-12px
- 区块间距：24-48px

---

## 5. 圆角

| Token | 值 | 用途 |
|---|---|---|
| `rounded-sm` | 6px | 徽章 / 小控件 |
| `rounded-md` | 8px | 按钮 / 输入框 |
| `rounded-lg` | 12px | 常规卡片 |
| `rounded-apple` | 16px | 大卡片 / 浮层 |
| `rounded-appleLg` | 20px | 弹窗 / 大容器 |

---

## 6. 阴影（柔和多层，避免生硬）

| Token | 值 | 用途 |
|---|---|---|
| `shadow-sm` | 默认 | 常规卡片 |
| `shadow-apple` | `0 1px 2px rgba(0,0,0,0.04), 0 4px 12px rgba(0,0,0,0.06)` | hover / 浮层（浅色） |
| `shadow-appleLg` | `0 8px 24px rgba(0,0,0,0.08), 0 2px 8px rgba(0,0,0,0.06)` | 弹窗 |

深色模式阴影加深一档透明度（+50%）。

---

## 7. 动效

| 名称 | 参数 | 用途 |
|---|---|---|
| `fade-in` | 0.25s，上移 8px→0 | 列表项 / 卡片入场 |
| `float` | 6s 缓动 | 装饰元素漂浮 |
| `pulse-slow` | 4s | 状态提示 |
| 缓动 | `cubic-bezier(0.22, 1, 0.36, 1)` | Apple 标准出缓动 |
| hover 过渡 | 150-200ms | 按钮 / 卡片 |

动效原则：**克制**——只用于入场与反馈，不用持续动画干扰内容。

---

## 8. 图标规范（lucide-react 统一）

- **唯一图标库**：`lucide-react`（官网与桌面端一致）。MUI Icons 已废弃，禁止使用。
- 尺寸：图标按语境取 `14 / 16 / 18 / 20 / 24`，与相邻文字同高或略小。
- 描边：保持 lucide 默认（`strokeWidth=2`），不自行改粗。
- 语义：按钮/操作用线性图标；状态强调（点赞激活）用 `fill-current`。
- **禁止**用 emoji 替代功能图标（内容内 emoji 除外）。
- 图标命名：取 lucide 语义化名称，如 `Sparkles`（妙笔）、`MessagesSquare`（圈子）。

---

## 9. 组件规范速览

| 组件 | 规范 |
|---|---|
| 主按钮 | `bg-brand-gradient` 渐变 / 白字 / `rounded-md` / hover 透明度 90% |
| 次按钮 | 透明底 / `line-2` 细边框 / `ink-secondary` 文字 |
| 卡片 | 白底（浅色）`line-1` 细边框 + `shadow-sm`，hover `shadow-apple` + 边框加深 |
| Tab/筛选 | 选中 `ink-primary` 黑底白字（浅色）/ `brand-300/20` 品牌底（面板内） |
| 徽章 | 10-11px，`rounded-md`，语义淡色底（`*-50` 级） |
| 输入框 | `h-8`，`line-1` 边框，focus `ring-brand-400/30` |
| 头像 | 渐变圆（`bg-brand-gradient`），首字母，`w-6 h-6` 起 |
| 滚动条 | **极细统一标准**：WebKit 6px（侧边栏特例 4px）、圆角 9999px、thumb 半透明（`--scrollbar-thumb`，hover 加深），Firefox `scrollbar-width: thin`；track 透明 |

---

## 10. 布局标准（桌面端面板体系）

> 参考对象（业界极高标准）：**Notion / Linear**（右侧面板与属性面板布局）、
> **Cursor / Claude Code**（AI 对话面板：消息流 + 底部输入）、**Apple HIG**（工具栏/侧边栏规范）、
> **Raycast / Arc**（紧凑高密度信息布局）。
> 我们的桌面端右侧工具栏面板，综合以上标准定义统一布局体系。

### 10.1 面板骨架（所有工具栏面板强制使用 PanelShell）

```
┌─ PanelHeader ──────────────┐  h-12 · px-4 · 标题 13px semibold + 右侧操作(紧凑)
├─ PanelTabs（可选）─────────┤  h-9 · 分段筛选/视图切换
├─ PanelContent（滚动）──────┤  弹性填充 · px-4 · 列表项间距 8-12px
├─ PanelFooter（可选）───────┤  h-12 · px-4 · 顶部 line-1 分隔 · 底部操作/输入
└────────────────────────────┘
```

### 10.2 布局规则

| 规则 | 标准 |
|---|---|
| 面板宽度 | 320-400px（可拖拽调整，默认 400） |
| Header | 高 48px，标题 13px semibold，右侧操作按钮 h-7 紧凑 |
| Tabs | 高 36px，分段胶囊/文字切换，选中 `ink-primary` 黑底白字 或 `brand-300/20` 品牌底 |
| 内容区 | 滚动（细滚动条），横向 padding 16px，列表间距 8-12px |
| Footer | 高 48px，顶部 1px 分隔线（`line-1`），底部输入/主操作 |
| 底色 | 浅色 `#fafafa` / 深色 `#0d0d0f`；卡片白/深色 `surface-2` |

### 10.3 组件布局速览

- **列表面板**（角色/矛盾/伏笔/设定/大纲）：Header(标题+新建) → 搜索/筛选行 → 列表 → （编辑态内联或弹窗）
- **对话面板**（妙笔 AI）：Header(模型选择) → 消息流（滚动，倒序） → Footer(输入框+发送)
- **社区面板**（圈子）：Header(标题+发帖) → Tab(分类) → 排序行 → 帖子列表

---

## 11. 落地位置

| 端 | 文件 | 说明 |
|---|---|---|
| 官网 | `frontend-web/tailwind.config.js` | 深色 tokens（`brand/ink/surface/line/圆角/阴影/动画/渐变`） |
| 桌面端 | `frontend-electron/tailwind.config.js` | 浅色 tokens + CSS 变量（`index.css` 定义 light/dark 双值） |
| 桌面端布局 | `frontend-electron/src/components/panel/PanelShell.tsx` | 面板统一骨架组件 |

> 新增 UI 一律从上述 tokens 取色取样式；出现本文件未定义的色值/字号，视为偏离标准，需先补充本文件。
