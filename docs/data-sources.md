# 数据来源规范

> 版本：v5.3
> 更新时间：2026-11-04
> ⚠️ 这两格本身订过一次：头部长期停在 v3.2 / 2026-08-29，而正文早已写进 v4.0 的撤除记录与
> §E5 的 metadata 口径 —— **一份"数据来源规范"的头部与自己的正文对不上账**，属本文反复清理的
> 那一类（派生值不与事实源对账）。以后改正文必须同时改这两格，改不动就在正文里说明为什么不改。
> ⚠️ v4.7 落笔时**同一个病又犯了一次**：头部停在 v4.4 / 2026-10-27，而正文里 v4.5、v4.6 两条
> 各自写着"只做一件事"（N32 镜子读数、N33 删零读者的料）—— 加正文的人没回头改头部，
> 于是这份规范又开始对自己不认账。这次一并抬到 v4.7 / 2026-11-03。
> **v4.2 只做一件事**：§十·补 那一节加上「谁统计它」那一格（`services/analytics/craft_loading.py`
> + `scripts/report_craft_loading.py`，现算不落盘），并把 §E6 第二刀那三格**分叉副本虚高**
> 订正过来（`read_file` 348→274、`rules/` 13→9、`refs/` 5→3；成因与口径见 `ARCHITECTURE.md` N28）。
> **v4.3 只做一件事**：§E6 第三刀·第二口（登记为 `ARCHITECTURE.md` N30）把工艺料的口径改成**「产地自足」**，
> §十·补 那一节 `rules`/`refs` 两侧字数都变了（`content` 2072→**2288**、`refs` 12037→**12748**），
> 常驻那侧**一字未涨**（主 5677 / 子 4573）。
> **v4.4 只做一件事**：§E6 **E 条·第一小口**（登记 `ARCHITECTURE.md` N31）—— 能力正文那句
> 「`refs/` 按需 read_file」改口成「**refs 系统不数**、盘上没有凭据」（只改措辞，机制未动），
> 并给那条「上线后 < 50% 再谈由代码替它读」的阈值安上分母产地。§十·补 加两格说明这两件事，
> 并订正一处会被读错的地方：**读数两族都数，运行期的提醒只认 `rules/`**。
> ⚠️ 常驻那侧这次**涨了**（两支各 +138，现量 **5815 / 4711**）—— v4.3 那句"一字未涨"是当时的账。
> **v4.5 只做一件事**：§E6 **镜子读数**（登记 `ARCHITECTURE.md` N32）在 §十·补 那节加第四格
> （自我评估工具在动笔轮里的调用率；名单现拉自 `ToolCategory.INSPECT`），并订正一处旧账：
> `deslop_chapter` 入档的 **36 次**是没剔分叉副本的数，去重后 **22**。常驻那侧**一字未涨**。
> **v4.6 只做一件事**：§E6 **第三刀·第三口·第一小口**（登记 `ARCHITECTURE.md` N33）删掉了第一份
> 零读者的料 ⇒ §十·补 那节的三份数字变了：`refs` **12 份 / 11846 字**（原 13 / 12748）、
> 内置知识库 **15 份**（原 16）、从未被读 **9/15**（原 10/16）；而常驻那侧**头一回往下走**
> （两支各 −51，现量 **5764 / 4660**）—— 因为删料顺带摘掉了常驻正文里指着它的那一行。
> 同批补一条封条：模型可见面点到的料路径必须在盘上存在（T48，带反向自核）。
> **v4.7 只做一件事**：**大纲那一格的读路换产地**（登记 `ARCHITECTURE.md` N47）—— §十三 加一条
> 「投影」的读法（`world_bible/outline_view.py`，"读不懂"与"没有"从此分两态），
> 并把本文里那两句已经过期的大纲/路径说法就地订正（`get_world_bible_dir` 不再"无人调用"、
> 目录段也不再"被拼四遍"；`builtin.py` 不再自己取 L0 大纲）。
> ⚠️ 顺带自曝一次本文自己的病：头部那两格停在 v4.4，而正文早就有 v4.5 / v4.6 —— 见上面那条注。
> **v4.8 只做一件事**：**同一格的本体换掉了**（登记 `ARCHITECTURE.md` N48）—— §十三 那条
> 大纲读路里的形状从三层树（`Volume → Arc → PlotPoint`）换成**两条平列**（事件队列 + 卷的平表），
> 读法从"任意形状尽力读出"换成**按 schema 读 + 逐条指名缺哪一格**，并新增**两副面孔**这一层
> （作者面全交 / agent 面只念已采纳）。同时 `outline` 进 agent 写射程（作者撤禁令），
> 那六条 `arcs`/`plot-points` 子路由从本文与真服务的路由表里一起消失。⚠️ 本文 §一 那张
> 文件清单里 `outline.json` 那一行**不用改**：落点与格名都没变，变的只是里面装什么 ——
> 这也是那一刀刻意沿用 `"outline"` 这个模块名的全部理由（十只锚拿它当坐标）。
> **v4.9 只做一件事**：**大纲那一格的"谁权威"由作者裁结**（登记 `ARCHITECTURE.md` N49）——
> 原话「**当然是json权威啊，md只是伴生产物。md不是代码逻辑需要而是给人看的**」⇒
> `world_bible/*.md` 那些手稿**不是任何一格的权威**，也不是代码逻辑的输入（只 `stat` 不读内容那三条
> 自律一条不减，判据 `test_enumerating_manuscripts_never_reads_their_contents` 就是这句话的代码化）。
> ⚠️ 同时记一笔现场话：`story_outline.md:3` 那句「两份冲突时以这份为准」**仍在盘上、且从来不是作者说的**
> （§十三 考古：两份 md 全部 agent 写就），而 JSON 那句反向的说法住在 `readme` 里、清盘时一起没了 ⇒
> 本口**不改那份 md**（作者定形"这份留着"），账见 N49 与 `docs/impact-surface.md` §二十七 ⑧。
> **v5.0 只做一件事**：**大纲那一格多一条作者面条目级写路，并第一次有展示层投影住在本仓**（登记
> `ARCHITECTURE.md` v2.37 / N50，回执 `docs/impact-surface.md` §二十八）——两条都与"数据住哪"直接有关：
> ① 作者面新增 `POST /api/outline/entry`（`create`/`update`/`delete`/`move` 四动作，判据产地
> `world_bible/outline_edit.py`），与 agent 面 `edit_world_bible` 是**相反的两套覆盖规则 + 相同的
> 一条自律**（发明键两边都当场拒）；整份 `PUT /api/outline` 仍在但画布不许用。
> ② **新增一格数据的家不在 `.novelai/`**：画布的坐标、折叠、缩放视角住 `localStorage`
> （按作品分键），**一个字节都不进 `outline.json`** —— 那是展示层投影，写进本体就是 N46 那一族
> "把投影当事实存"，而它会当众暴露（`unknown_keys` + 常驻段那句"另有 N 处内容系统里没有格子放"）。
> ⚠️ 因此本文 §十三 那份世界圣经落点清单**一行都没加**：大纲在盘上仍然只有
> `.novelai/world_bible/outline.json` 那一份，变的只是"谁替作者写这一格"
> （从前只有 agent 与整份 PUT，现在多一条条目级通路）。
> 第 29 格同日结（`BibleGrid` 四格→五格，大纲也有打标按钮）。
> **v5.1 只做一件事**：**大纲画布的版面从"主区视图"改口成"弹窗"**（登记 `ARCHITECTURE.md` v2.38 / N51，
> 回执 `docs/impact-surface.md` §二十九）—— 作者原话「**画布使用弹窗形式，这样方便用户操作**」。
> ⚠️ 这一件与"数据住哪"**无关**，本文只有一句关于版面的说法要改：`currentView` 里那一档
> `'outline-canvas'` 整条撤掉（不留第二个入口），画布改由大纲面板那枚「画布」按钮开成一扇
> 盖在正文上的窗（容器 `components/outline/OutlineCanvasDialog.tsx`，旧文件 `pages/OutlineCanvasPage.tsx` 已删）。
> **盘上落点、写路、视图态存储三件事一个字节都没变**：大纲仍只有 `.novelai/world_bible/outline.json`
> 那一份，作者面仍走 `POST /api/outline/entry`，画布坐标/折叠/视角仍只住 `localStorage`
> —— 变的只有"收窗那一下必须把视图态追写一次"（防抖 400ms 等不到那么久）。
> ⚠️ 这一条里那句"容器 `components/outline/OutlineCanvasDialog.tsx`"**同日即过期**（v5.2 那一口把
> 弹窗整条撤掉、该文件**删除**）—— 历史读数不改写，只在这儿标一句，免得下一个读码人去找一只不存在的文件。
> **v5.2 做两件事**（`ARCHITECTURE.md` v2.39 / v2.40，账见 **N52 / N53**，回执 §三十 / §三十一）：
> ① **画布组件化** —— `canvas/` 那目录从今天起**不认识本项目**（现跑 `@/` import 0 条、本体字面量 0 处），
> 于是**视图态那条落点搬了家**：产地由组件里的 `canvas/viewStorage.ts`（**已删**）换成项目侧的
> `components/outline/canvasViewStorage.ts`，形状守卫 `normalizeViewState` 留在组件（`canvas/store/viewState.ts`）
> ⇒ **形状归组件、落点归调用方**。第 29 格那枚打标按钮也搬进项目侧的插槽实现
> （`OutlineCanvasAdoption.tsx`），判据与措辞的产地没动（仍 `lib/entryAdoption.ts` 一处）。
> ② **版面第三次改口：弹窗 → 独立窗口** —— 作者原话「**我预期应该是以一个新窗口来展示大纲画布。
> 这样才有更大更灵活的空间编辑大纲画布**」；容器换成 `src/OutlineCanvasWindow.tsx`（`App.tsx` 平级），
> 由 `main.js` 的 `canvasWindows`（与 `editorWindows` **分开的第二张表**）开成一只有红绿灯的
> `BrowserWindow`，一书一画布窗。**关于盘上数据的三件事仍一字未变**：大纲仍只有那一份
> `outline.json`、作者面仍走 `POST /api/outline/entry`、视图态仍只住 `localStorage`（同一 origin ⇒
> 主窗口与画布窗口共用那一份键）。新记一条**归属上的自律**：画布那扇窗**不认领作品归属、不调
> `/api/project/open`**，只取路径 ⇒ 后端的"当前作品"仍由正文那一侧决定（它顺手"打开"一次，
> 正文窗口下一次报归属就会收到 `ownedElsewhere`，而它明明一直开着那本书）。
> **v5.3 只补一句**（2026-11-04，`ARCHITECTURE.md` v2.41 / N54，回执 §三十二）：那扇窗**还必须能被拖走** ——
> 上一版做成的是"顶层窗口对象"，而本应用所有窗口用 `titleBarStyle: 'hiddenInset'`（系统标题栏被藏掉），
> 按 Electron 的说法这类应用必须自己用 `app-region: drag` 声明可拖区域，画布窗口因为不挂 `App`
> 拿不到编辑台那条带子（`components/layout/TabBar.tsx`），于是开出来推不走。现在头部那条 `TitleBar`
> 自己声明 drag（动作组 `no-drag`、给红绿灯让位 70px）。⚠️ **本文关于盘上数据的一句都没改**：
> 大纲仍只有那一份 `outline.json`、作者面仍走 `POST /api/outline/entry`、视图态仍只住 `localStorage`
> —— 这一口动的只有"这扇窗怎么拿在手里"。
> 路径权威定义分两处，不要混用：
> 项目级（`{project_path}/.novelai/**`，含 Agent 事件流）→ `app/services/summary/storage_config.py::StorageConfig`；
> 全局用户级（`{USER_DATA_DIR}/**`）→ `app/core/paths.py` + `app/core/settings.py::USER_DATA_DIR`。

## 核心原则

**作品数据 = 本地文件系统；账号与交易数据 = SQLite；Agent 行为 = 事件流**

不存在"向量库是唯一事实源"的设定：所有索引都是**可丢弃、可重建的派生数据**。
删除 `.novelai/indexes/` 后系统必须仍然能工作（退化为直接读原文）。

### 作品住在哪里（唯一根）

```
{PROJECTS_ROOT}/<work_id>/          # app/core/paths.py::PROJECTS_ROOT，默认 ~/.novelai/projects
{PROJECTS_ROOT}/<work_id>/chapters/
{PROJECTS_ROOT}/<work_id>/.novelai/
```

一部作品在系统里只有**一个位置**。三个入口落盘时目录名一律用 `work_id`；
存量作品若目录名还是作品名（早期 `/create`、`/import-txt` 把作品名当目录名），
只要位置在根内就照常可用——**位置是唯一性的判据，目录名不是**，因此不做改名迁移。
下文所有 `{project_path}` 都指这里。

进系统只有三个入口，且三者同规则落盘：

| 入口 | 端点 | 是否搬进根 |
|---|---|---|
| 新建 | `POST /api/project/create` | 直接建在根下 |
| 导入 txt | `POST /api/project/import-txt` | 建在根下 |
| **入库** | `POST /api/project/ingest` | 校验是作品 → `shutil.move` 进根并改名 `work_id` → 改掉 `user_local_projects` 里的旧路径 |

- `POST /api/project/open` **不注册库外目录**：路径合法但不在根下 → 400 并指向 `/ingest`。
  它只做"打开一部已在库内的作品"这一件事。
- `GET /api/project/root` 存在的唯一理由：让目录选择框开在根里（前端 `projectApi.getProjectsRoot()`）。
  以前列表读绑定表、选择框读系统默认位置，同一个用户"下拉里 3 部、框里 2 部"。
- 判定"是不是作品"用 `ProjectManager.is_novelai_project()`（看 `.novelai/config/project.json` 在不在），
  别再拼第二份路径判据；该函数**无副作用**（链路上的 `StorageConfig.get_*_dir(..., create=False)`）。
- `user_local_projects.project_path` 是**绑定关系**（哪部作品属于哪个用户），不是位置的第二权威：
  路径改了要同步改它（`_relocate_bindings`），留着指老路径的行会被 `/list` 静默过滤。
- **前端不许持久化作品路径**。清单的唯一来源是 `/list`：`localStorage['novel.workPaths']`
  只是"/list 打不通时的离线快照"，`/list 成功一次就整表覆盖它，结果里绝不并回它`；
  `lastOpenedProjectPath` 只活在本窗口内存里（localStorage 在同一应用的所有窗口间共享，
  落盘等于让 A 窗口替 B 窗口决定后端当前作品）。
  反面教材就是那次"项目目录不存在: …/迷踪谍影txt下载"：绑定表里早就没有这部书，
  是客户端那份永不过期的副本去打的 `/open`。
- **目录树只 eager 建两个根**：`chapters/` 与 `.novelai/`（`ProjectManager.STANDARD_DIRS`）。
  其余目录由各自的 owner（`StorageConfig.get_xxx_dir`）现取现建。
  这张表曾有 15 项、其中 10 项全仓无写入方，等于每建一部作品就凭空 mkdir 十个空壳；
  空壳的真正代价是**让 `.novelai/` 看起来像一套数据源**，于是有人进去翻，翻到的却是死文件。
  守卫：`tests/test_project_structure.py`（新加目录必须有一个"确实被人调用"的 getter）。

---

## 一、章节原文与身份（唯一事实源）

```
{project_path}/chapters/chapter_00001_开局.md     # chapter_<不可变编号>[_<标题投影>]
{project_path}/.novelai/chapters.json             # 顺序的唯一权威（数组位置即顺序）
```

一个事实只存一处：

| 事实 | 唯一权威 | 说明 |
|---|---|---|
| 身份 | `chapter_no`（正整数） | 创建即固定、删除永不复用，不随标题/顺序变化 |
| 顺序 | `chapters.json` 的数组位置 | 插章、挪章只改这里，不碰文件与编号 |
| 标题 | 该文件首行 `# 标题` | 不在任何索引里复制一份 |
| 文件名 | `f(chapter_no, 标题)` 派生投影 | 只为在访达里可读，永不当键，坏了用 `repair_chapter_projections` 重命名修复 |
| 规范标识 | `chapter_identity.format_id(chapter_no)` → `chapter_00035` | **所有下游工件都用它命名/当键** |

- 读写一律通过 `project_context.get_project_path()` 拼路径，禁止硬编码
- 访问门面：`app/novel_services/chapter_utils`（读）；底层 `app/services/chapter/`
  的 `chapter_identity` / `chapter_manifest` / `chapter_index`
- 门面不提供"登记/更新章节"的函数：派生数据读时现算，写一次就多一份会漂移的真相
- **新建章节只有一个入口**：`ChapterStore.create()`（HTTP `POST /projects/chapters/create`、
  agent 工具 `create_chapter` 都是它的薄封装）。发号、按标题投影文件名、进顺序表，三件事一起做
- **`write_file` / `edit_file` 有闸门**（`file_tools._chapter_write_gate`）：`chapters/` 下
  `chapter_*.md` 若①解析不出合法编号，或②要凭空写一章未登记的编号 → 拒写并报错。
  曾经它静默接受 `chapter_00000.md`（编号从 1 起）并回报成功，那篇 3299 字的正文因此对
  列表/检索/L1/图谱永久隐身。这类文件由 `ChapterIndex.problems()["unresolved"]` 报出，
  打开作品时在日志里给一次（不静默，也不按请求刷屏）

## 二、L1 章节索引（派生，可选）

```
{project_path}/.novelai/indexes/l1_index/chapter_NNNNN.json
```

- 由 `extract_chapter_l1` 工具按需提取（一次 LLM 调用 + 5 个并行后处理步骤）
- 读取门面：`app/novel_services/data/l1_reader.py`
- 存储门面：`app/services/summary/l1_index_store.py`
- 下游消费：故事状态账本（§四）、圣经候选聚合（§十三）、结构分析 `analyze_structure`
- **顶层键的权威是 `services/summary/extraction_models.py::L1ExtractionResult`**，
  落盘还过两道白名单（`_extract_l1_raw` 返回 + `atomic_unit`）。⚠️ 2026-10-26 起顶层多一个
  `emotional_engine`（`core_emotion` / `intensity` / `trigger_pattern` / `emotion_curve` /
  `reader_hook`，全 `Optional`、无默认值）。**它是这一族事实第一次有产地**：此前提示词要它、
  读侧用它做统计，而 schema 与两道白名单都没接 —— Pydantic v2 静默丢多余键，所以整条链不报错，
  真实作品 11 份 L1 里这一格**一份都没有**，`analyze_structure` 于是把"从没测到"印成"0 章"。
  对账判据 `tests/test_l1_extraction_contract.py`，规格 `docs/harness-alignment.md` §E6。
- ⚠️ **存量文件不会自动补上这一格**：提取有 `text_hash` 缓存，正文没变就命中返回旧 L1。
  所以旧作品里 `emotional_engine` 的覆盖率是 0，读侧（`analyze_structure`）会当场报覆盖率并免责
  （"提取时没落盘，不代表这本书没有情绪设计"）。**不许把覆盖率 0 读成"这本书没有情绪设计"**，
  更不许为此伪造默认值 —— 见 §E6 不变量 2。
- **不存在时直接读原文**；禁止因为 L1 缺失就编造摘要

## 三、Ln 递归聚合索引（派生，可选）

```
{project_path}/.novelai/indexes/ln_index/L2/*.json      # 剧情弧
{project_path}/.novelai/indexes/ln_index/L3/*.json      # 篇章
{project_path}/.novelai/indexes/ln_index/layers_summary.json
{project_path}/.novelai/indexes/ln_intermediate/        # 逐层聚合中间产物
```

构建器：`app/services/summary/ln_recursive_builder.py`

## 四、故事状态账本（长篇一致性）—— L1 的投影，**盘上没有这份文件**

```
（无落盘路径）—— 由 {project_path}/.novelai/indexes/l1_index/*.json 现算
```

- 定义：`app/novel_services/data/story_state.py`
- **L1 一次提取、多处消费**：`updates_from_l1()` 把 L1 单元折算为单章增量，
  `fold_updates()` 按章号升序折叠成整本账；`get_state()` 带 `(name,size,mtime_ns)` 指纹缓存
- ⚠️ 账本的时间线**只来自 `graph_data` 的 Event 节点**：`StoryStateExtraction` 区块
  只有 entities + foreshadowing，**没有 events 字段**。造 L1 假数据时把事件塞进
  `story_state` 区块会得到一份空时间线（本项目踩过）。
- 读取工具只有 `read_story_state`。**没有写入工具**：派生数据不许被直接写
  （曾经的 `update_story_state` 已删除，封条见
  `tests/test_module_imports.py::test_story_state_stays_a_projection_with_no_write_path`）
- 章节保存后经 `schedule_auto_update()` 异步排队 —— 它刷的是 **L1**，
  账本/图谱/圣经候选都是投影，索引跟上它们就跟上，没有"记账"这一步
- 覆盖缺口看得见：`state["computed_from_chapters"]` 是"算了哪些章"，
  与在册章节求差即得缺口（`read_story_state` 会主动播报）

> **为什么从清单里划掉一条路径**：这里曾登记 `.novelai/state/story_state.json`，
> 由 `merge_updates` 就地增量合并。那份存储不幂等、顺序相关、还有第二个写入方，
> 于是"回退一章 / 删一章 / 重跑导入"各需要一次手工对账，漏一件账本就永久与正文不符 ——
> 而 AI 下一章是读账本写的。改成投影之后这类对账动作整个不存在。
> 决策与证据见 `docs/creation-scenarios.md` §5.1（律一）与 §6.3。

## 五、章节版本与差分（R3）

```
{project_path}/.novelai/chapter_versions/{chapter_id}/
    manifest.json     # 版本元数据（版本号 / 时间 / 来源 / 快照文件名 / 归属）
    vNNN_时间戳.md     # 全量快照 —— 这里落盘的**只有快照**
```

- **每条快照装的是"这一次写入要覆盖掉的那一版"**，不是写完之后那一版。
  磁盘当前正文永远不在版本列表里，直到下一次写入才被存进去。
  任何撤回算法都得先认这条，否则差一格（`docs/creation-scenarios.md` §6.2 有反例表）。
  唯一的例外是 `source=created`：它装的是"新建出来的那一版"，撤回动作 = 删掉整章，
  **绝不能当回退落点**（分支判据只在 `services/chapter/change_task.py:_analyze` 一处）。
- **归属（律二）**：`session_id` + `turn_seq` 两个键，"这一版是哪条会话的第几轮 AI 任务要覆盖掉的"。
  **只在有值时写键**，缺键 = 无法归属（作者手改、定稿、改名，或打标上线前的历史）——
  撤回时把它如实报成"无法归属的改动"，绝不折成 `turn_seq: 0`（那是把不知道伪装成知道）。
  归属一律由**调用方**传入，写入侧不现读：采纳提案是作者的 HTTP 动作，那一刻不在任何轮次里。
- **来源清单**（档位由 `_tier_of` 判：不在 `_EDITOR_SOURCES` 里的一律算里程碑档、不随时间衰减）：
  `user_edit` `manual_save`（手改档）/ `created` `rename` `pre_write_backup` `pre_edit_backup`
  `pre_accept` `pre_rollback` `finalized`（里程碑档）。留空 = 未知来源，按里程碑处理。
  其中 `created` / `pre_rollback` 两个字面量定义在本模块（`SOURCE_CREATED` / `SOURCE_PRE_ROLLBACK`），
  这里就是 source 的注册表，别处抄一份就是第二处会撒谎的地方。
- **`manifest.json` 只是索引，快照文件才是事实**：账本读不懂（坏 JSON 或形状不对）时按盘上的
  `vNNN_*.md` **文件名**重建（`snapshot_versions_from_names`：不读快照内容、同号留时间戳最早那份 = 留初稿、
  来源留空 ⇒ 落进不衰减的里程碑档、`word_count` 算不出就**缺着**不填 0）。
  **重建不落盘**——读函数不许有写副作用，下一次真保存自然把重建出来的账本写回去。
  绝不许"读不懂就当没历史"：那会让下一次保存把版本号算回 1、撞上 `v001_<同一秒>` 的名字，
  **把作者的第一版初稿原样覆盖**（实测读数在 `docs/launch-checklist.md` 文首 v3.9）。
  配套两条防线：写快照前目标文件已存在 ⇒ 抛 `VersionSnapshotCollision` 当场拒这次保存（绝不覆盖已有快照，
  接口按真因回一句人话）；`manifest.json` 与快照一律**原子落盘**（半截 JSON 的产地正是我们自己）。
- **差异不落盘**：diff 是两份快照的派生值，`read_diff()` 读时现算。
  存第二份事实就迟早和真相打架（历史上的 `.patch` 截断 4000 字符、生成失败静默吞掉、
  FIFO 淘汰基准后失真——三处都是这么坏的）
- `read_diff(chapter_id, version)` → `{diff, version, from_version, reason, stats}`；
  `reason ∈ initial | baseline_missing | unchanged`（`None` 才表示确有差异）
- `diff_against(chapter_id, version, content)` → 某一版 vs 手上这份正文（未成版的改动）
- 门面：`app/novel_services/data/chapter_version_manager.py`
- HTTP：`GET /api/project/chapter/version-diff`、`POST /api/project/chapter/diff-vs-content`；
  按任务查询/整体撤回读的就是这份归属：`GET /chapters/changes/by-task`、
  `POST /chapter/rollback-task`、`POST /chapters/proposals/discard-task`
  （算法与唯一分支判据在 `app/services/chapter/change_task.py`，纯读投影、不新增存储）
- 工具：`read_chapter_version_diff`（Agent 侧审计自己改了什么；系统提示词点名引导）
- 前端：`components/editor/DiffViewer.tsx` ← `VersionHistoryBar.tsx`（状态栏常驻入口）
- 读路径无写副作用：查询不存在的章节不会在版本库里留下目录

## 六、会话事件流（Agent 行为的唯一事实源，R1）

```
{project_path}/.novelai/agent/events/{session_id}.jsonl
```

append-only JSONL，实现见 `app/langgraph_agent/event_log.py::SessionEventLog`：

| 事件类型（`event_log.EventType`） | 写入方 |
|---------|--------|
| `session/created`、`session/end-seed`、`session/title` | ws_agent（`session/title`）、委派子运行 `open_delegated_child_log`（`session/created`）；`session/end-seed` 只剩 2026-11 之前的存量分叉文件在写 |
| `turn/start`、`turn/end` | agent_node |
| `turn/voided` | `change_task.void_turns`（作者点「整体撤回」时连带作废那几轮的对话）。**只追加，不删除**：事实源一字不改，改的是"哪些内容还该进入模型的上下文"。详见 §六末「同一份流的两个读者」 |
| `user/message` | ws_agent（"这句话到达过"只有传输层知道）。**可选 `metadata.land_pending_approval`**：作者发消息时勾了那枚「同时保留本章 N 处待审改动」，传输层在**会话锁内**快照当时那一章悬着的 proposal_id 清单写进来（`{chapter_id, chapter_no, proposal_ids, hunks}`）。这是"作者批准了"这个事实在系统里的**唯一产地**（`docs/harness-alignment.md` §E5 不变量 1）——写侧只有传输层（模型没有任何写事件流的工具），读侧只有 `services/chapter/pending_approval.py`。勾了却没章可锚 ⇒ **不写这个键**并 warning 说清楚 |
| `assistant/message` | agent_node 收尾时（答案的产生者写自己的答案） |
| `assistant/attempt` | agent_node（一轮里模型说的与想的，**不进**跨轮上下文） |
| `llm/request`、`llm/response` | LLM 客户端层 |
| `tool/call`、`tool/result` | 工具注册表（`call` 记在**派发时刻**） |
| `subagent/spawn` | `run_subagent_once`（派发那一刻就有，不等子跑完） |
| `goal/change` | goal 工具 |
| `notice` | `push_notice` / `push_error`（给作者看的系统话术） |
| `nonchapter/write` | `write_file` / `edit_file` 两条写盘流程各在 `os.replace` **成功之后**调 `_note_nonchapter_change`（判据："非章节 + 内容真的变了"），`json_edit` 同在其 `_save_json` 之后；三者都只经由唯一入口 `event_log.note_nonchapter_write()`。存的是原始事实（相对路径 + 工具 + 操作 + 自持盖章的 turn/step），**不存分类**。⚠️ 刻意的**沉默事件**：投影不画节点，作者界面上看不见，今天唯一读者是 `services/analytics/decisions.py`（先记不拦，护栏等这份流量，见 creation-scenarios §6.13） |

（`step/start` / `step/end` 与写入方 `record_step` 已整条删除：新写入方早已不存在，
而唯一读它们的历史会话也已清空 ⇒ 零读者。见 `transcript-projection.md` §10.6 改判 / §10.17。）

体积控制：`llm/request` 单条消息、`tool/result`、`turn/end` 最终输出均截断
（阈值见 `event_log._LLM_REQUEST_MSG_MAX` 等），**对话消息不裁剪**。

派生视图只有四个：`conversation`（展示侧）、`context_messages`（喂模型的那一份，
见下面「同一份流的两个读者」）、`session_meta`（会话清单）、`trajectory`
（`scripts/analyze_trajectory.py` 的分析入口）。
**不存在第二份消息表**。曾有 `conversation_history` / `token_stats` / `tool_calls`
三个视图，各自与一份现役实现重复而无人读，随本轮清理删除（理由见
`event_log.py` 的"派生视图"注释与 `tests/test_event_log.py`）。

### 同一份流的两个读者：`conversation()` 与 `context_messages()`

"作者撤回过的那几轮，模型还该不该看见"——这件事有两个答案，而且**必须**是两个：

| 视图 | 读者 | 对 `turn/voided` 的处置 |
|---|---|---|
| `conversation()` | 前端展示（`/chat/history`、`/transcript`） | **不剔**。被撤的那一轮对作者仍然是发生过的事实 |
| `context_messages()` | `runtime` 每轮重建消息链 | **按 seq 区间剔掉** |

判据住在 `turn_spans()`：轮号 N 的消息 = `(上一轮的 turn/end, 本轮的 turn/end]`。
左界取**上一轮的收尾**而不是本轮的 `turn/start`，因为 `user/message` 由传输层写在
`turn/start` **之前** —— 写它的那一刻轮号还不存在，所以消息事件天生带不了轮号坐标，
只有事件流的位置能表达归属。从 `turn/start` 起算会把作者自己那句话留在上下文里、
只剩答案被删，那比不删更糟：模型会看见一句没人回答过的需求并以为它还没处理。

三条不许：
- **不许做成一个带 `exclude_voided=False` 形参的通道**。布尔形参会让"忘了传"
  变成一个静默的错；而"谁该看见"是**读者**的属性，不是事实的属性。
- **不许再去折一遍投影状态机**求轮次归属。轮号 → seq 只有事件流自己会算，
  能复用的翻译就是 `turn_boundary` / `turn_spans` 这一个。
- 那一轮没有 `turn/end` ⇒ **什么都不剔**。少剔一轮可以补救，多剔是静默丢别人的对话。
  （实践里这只发生在**还活着的流**上：崩溃留下的孤儿流在 `open_session_event_log`
  就补过 `turn/end` 了，被中断的那一轮反而是能作废的。）

"什么算一条对话"（只认 `user/message` + `assistant/message`、剪掉空正文）收在
`_chat_events()` 一处，两个视图共用 —— 两侧各写一遍必然长出差异。

访问方式：

```python
history = project_context.get_chat_history(session_id)
project_context.save_chat_message(session_id, message)
```

- 旧格式 `sessions/{session_id}.json` **连回退读取都没有**：`get_chat_history()` 只读事件流，
  读不到就是空对话。盘上那批残留（17 个文件）已随历史会话清空，
  `scripts/clean_old_sessions.py`（它的整个前提是"统一成那个格式"）同时删除，
  `scripts/migrate_storage.py` 里"把 `chat_history/` 搬进 `agent/sessions/`"那一步也去掉 ——
  搬进一个没人读的目录只会让下一轮以为它还有用
- `save_chat_history_full` 已废弃（事件流不支持覆盖）
- SqliteCheckpointer 已退役，不再有 `checkpoints.db`（那张 `agent_checkpoints` 表里的
  4 行孤儿已删）

HTTP 出口都在 `app/api/endpoints/ws_agent_sessions.py`（前缀 `/api/ws-agent`）：
`GET /sessions/{id}/history`（派生对话）、`GET /sessions/{id}/events`（原始事件流）、
`POST /sessions/{id}/cancel`、
`DELETE /sessions/{id}`（真删 `.jsonl`，会话执行中返回 409）。
**会话不可预先创建**：`.jsonl` 由首条事件产生，空会话不会出现在会话列表里。
因此**会话 id 也只由后端发**（`event_log.new_session_id`，`/chat` 收到不带号的请求时调用）：
前端那句"新对话"表达成 `currentSessionId = null`，真号随第一帧带回再采纳。
前端自己造号会坏两次 —— 造完立刻读投影必然 404（文件还不存在），
而毫秒粒度的号在同毫秒开两个窗口时会让两条对话写进同一个 `.jsonl`。

## 七、环境变化通知（R2）

```
{project_path}/.novelai/agent/notices.jsonl        # append-only 变更通知
{project_path}/.novelai/agent/notices_cursor.json  # 已消费游标
```

- 生产者有三个：
  - `app/langgraph_agent/watch_service.py`（2s 轮询快照 diff）—— 记的是**文件变化**，
    `op ∈ added / modified / deleted`
  - `chapter_proposal.note_rejection`（审阅相关的三个端点调用）—— `op = rejected`，
    记的**不是文件变化**而是"作者刚刚表了一个态"。它需要这条通道恰恰因为那件事
    **不落在任何文件上**：作者的点击不落盘，除了这条通知没有第二条路能送进模型的上下文。
    `path` 一律给**盘上真存在的那个文件名**（章已删时明写"文件已不在盘上"）——
    那个路径是模型会拿去 `read_file` 的字符串，编一个就是把整条通道变成噪声。
    **逐处拒绝按章发**（作者点的就是"这一章的这一处"）。
  - `change_task.note_rollback`（`POST /chapter/rollback-task`）—— `op = rolled_back`，
    `path` 给 `chapters/` 这个**目录**而不是编一个文件名：这条通知讲的是跨章的一件事。
    ⚠️ 整次撤回只发**一条**，被顺手拒掉的待审处数并进这一句，**不逐章再发 `rejected`**。
    撤回是一次动作，撤五章灌六条几乎一样的通知是纯噪声（这是"把一次动作实现成
    每对象一次动作"的第二次出现）。**被拒台账照旧逐章写** —— 那是盘上的事实，不是通知。
    这一条还必须同时讲完三层：正文退回了哪几章、哪几处待审被拒、哪几轮的对话已作废。
    缺一句就是一种错位 —— 模型读着退回的正文会以为自己写失败了，于是重提同一批改动。
- 消费：`app/langgraph_agent/notices.py`，在下一轮由 `agent_node._build_dynamic_context` 注入
- **游标按消费者分份**：共用一份时，谁先读谁就替所有人"看过"了

## 八、后台任务

```
{project_path}/.novelai/agent/jobs/{job_id}.json
```

- 管理器：`app/services/background_tasks.py::BackgroundTaskManager`（重启后可恢复查询）
- HTTP：`app/api/endpoints/jobs.py`
- 工具：`submit_job` / `query_job`
- handler：`app/services/job_handlers.py`

## 九、Agent 产出物

```
{project_path}/.novelai/tool_outputs/       # 超长工具输出的全文缓存（模型侧，非用户数据）
{project_path}/.novelai/agent/tasks/        # 任务目录
```

> `agent/results/`（"查询结果、草稿等卡片化产物" + `index.json`）与它的两个只读端点
> `app/api/endpoints/agent_results.py` 已整体删除：唯一写入方
> `app/langgraph_agent/result_materializer.py::materialize()` 全仓零调用，
> 于是端点永远返回 404 / 空列表（GET 本身还会把空目录建出来），前端也从没调过。
> 这与 §八里那条"索引永远是空的"的检索链是同一个病灶。
> **老会话盘上可能还留着 `.novelai/agent/results/` 目录**：现在没有任何代码读它，可直接删。

### `tool_outputs/` —— 超长工具输出的落盘缓存

写入方：`app/langgraph_agent/message_compactor.py::bound_tool_result`（在 `agent_node`
把 tool 消息追加进链之前调用）。一条工具结果超过 `TOOL_RESULT_INLINE_CHARS = 20000` 字符时，
进历史的是头尾 + 一句"本次输出全文已存到 …"，全文写在这里，模型可以用
`read_file(".novelai/tool_outputs/xxx.txt", offset, limit)` 续读中间那段。

- 文件名 `YYYYmmdd-HHMMSS_<工具名>_<8位随机>.txt`。时间戳打头 ⇒ 字典序即时间序，清理不必逐个 stat。
- **只留最近 40 份**（`_SPILL_KEEP_FILES`），每次写入后就地 GC；超过 2MB 的结果不写盘（`_SPILL_MAX_BYTES`）。
- 落盘失败**不会**把成功的工具调用变成 error，只退回普通头尾截断。
- `read_file` 自己的结果一律不落盘（它本来就能分页，落盘会造 read → spill → read 循环）。
- 它在 `.novelai/` 下 ⇒ `glob` / `grep` 检索不到（判据 `file_tools._is_visible`）。这是有意的：
  这份文本是**作品内容的副本**，被当成内容检索到就等于同一份东西喂两遍，还会污染"正文里有几处"的计数。
- 这里只放**模型下一轮要读回**的东西。"给人看的成果卡片"是另一件事，那条链已删除（见本节开头）。
- 删掉整个目录不影响任何功能：里面只有模型下一轮就要忘掉的东西。

> 这个条目在本文件里躺了很久，但**从来没有一个写入方** —— 实测 `~/.novelai/projects/宇宙文明/.novelai/`
> 下没有 `tool_outputs/`。一个只在文档里存在的落盘位置比没有这个位置更糟：它让人以为
> "超长工具结果已经处理过了"。现在它真的有写入方了，2026-09-04 在真实作品上端到端验过：
> 60057 字符 → 收口后 19630，落盘 106761 字节与原文逐字相等，`read_file` 从第 21 行读回被截掉的记号，
> `glob **/*` 7 个可见文件里不含它，`grep` 拿它独有的句子搜是 0 命中而拿正文里的句子搜是 2 命中。

### `.novelai/proposals/` —— 已落盘待处置的改动、退回台账与失效留痕

```
{project_path}/.novelai/proposals/{chapter_id}/
    prop_<提案id>.json   # 待处置：AI 改了哪里、退回会变回什么（改动已落盘，作者还没逐处处置）
    rej_<提案id>_<处>.json # 被拒：作者已经说过不要的那几处，只用于回告
    inv_<提案id>_<处id>.json # 已失效：AI 那一版已不在现文里，这一处再也退不回去了
```

**三类记录同住一个章目录，靠文件名前缀分家**（不是三个子目录）：
"某一章的全部提案记录"因此仍然是一个目录一件事 —— 删章清理、按章统计都不用两处跑。
所有列举与计数都按前缀过滤，所以任何一侧漏了过滤就是把拒掉的当成还等人点头，
或者把再也退不回去的当成还挂着角标
（守卫：`tests/test_rejection_ledger.py::test_pending_and_rejected_do_not_bleed_into_each_other`
—— 2026-12-01 起这条盖满三类）。

⚠️ 本节原先写的是「未生效的改动」与「作者点头前磁盘一字不动」—— 那是 2026-11-10
语义翻面**之前**的形状，一直没跟着改口（同一句谎在 `storage_config.get_proposals_dir`
里也留着，两处都已订正）。今天：改动**照常落盘**，这份账记的是"已生效但尚未处置"。

`inv_` 那一族是 2026-12-01 补的，补的正是"证据在读路径上被销毁"那个洞：
`prune_unapplicable` 摘掉一处退不回去的改动时，原先只 `logger.info` 一句就把它抹了，
而那恰恰是"作者自己动手改了 AI 那段"在盘上唯一的表征。现在摘之前先留一条记录，
**且不存正文**（身份用 `Hunk.id` 这个内容哈希），存的是那一刻之后再也算不回来的量
（`ai_chars` / `base_chars`）与三档归因：

| `invalidated_by` | 含义 | 读数怎么用它 |
|---|---|---|
| `before_this_write` | 这次写入之前它就不在盘上了 | 作者（或另一个任务）动过那一段 —— 扣掉同键已有 `rej_` 的那些才是"直接编辑" |
| `this_write` | 是**这次 AI 写入**把它盖掉的 | 一条作者表态都不算；混进去就是拿系统自己的动作冒充作者的否决 |
| `""`（无对照） | 调用方没给 `previous_body` | 只申报，不许归进上面任何一档 |

- 门面：`app/services/chapter/chapter_proposal.py::ChapterProposalStore`
- HTTP（四个"拒绝"入口，**全部**走 `store.reject*` + `note_rejection`，不各写一份收尾）：
  `POST /chapter/proposals/drop-hunk`（一处）· `/reject`（一份）· `/reject-all`（整章）·
  `POST /chapters/proposals/discard-task`（按任务；界面暂无入口，见 `creation-scenarios.md` §附 c4）
- **退回原文只有 `land_proposal` 一处实现**（`app/services/chapter/proposal_landing.py`，
  `docs/harness-alignment.md` §E5 契约 1），三个**会写盘**的处置入口共享它：
  · `POST /chapter/proposals/apply` —— 作者点逐处「撤销」，请求体带
    `proposal_id` / 可选 `hunk_ids`；端点只做"六态 `Landing.status` → HTTP 码"的翻译。
  · `POST /chapter/proposals/reject`（一份）· `/reject-all`（整章「全部撤销」）。
  ⚠️ **名字与含义在 2026-11-10 翻过一次面**（`chapter_proposal.py` 模块头）：
  存的 hunk 是**退回方向**，所以 `land_proposal` 里那行 `apply_hunks` 写的就是原文。
  `apply` 读作"退回"、`drop-hunk` 读作"收下"、`Landing.applied` 读作"退回了几处"，
  URL 与键名本轮一律未改（登记为命名债务）。
- 「**收下**」走 `POST /chapter/proposals/drop-hunk`：作者认可 AI 改成的那几个字，
  **只销账、不写盘、也不记被拒台账**。最后那半句是翻面时才补上的：旧实现里 drop 顺手
  `record_rejection`，而收下是作者**反面**的表态，记成被拒会让模型下一轮读到
  "这处作者不要"，于是它主动去把作者刚收下的文字再改一遍。
  ⚠️ 代价要说清：也正因为这一次表态**零留痕**，"作者明确收下了"这一档今天没有产地 ——
  "收下了"与"还没看到"在盘上完全同形。所以 `services/analytics/decisions.py` 那一格
  念的是"算不出来"，不是一个 0%。它上一版拿 `pre_accept` 快照当采纳数，而那个来源名
  今天装的是"**退回之前**那一版"（`proposal_landing.py` 自己登记了这笔命名债），
  同一次退回又**另外**留下一条 `rej_` ⇒ 那个"拒绝率"的分子与分母数的是同一族动作的
  两个面。2026-12-01 删（`decisions.py` 文件头记着全过程）。
- `inv_` 那一族**不设条数上限**（与 `rej_` 相反）：它唯一的用途就是被数成一个数，
  一裁剪分母就永久偏小，而"分母偏小"正是这条读数要去修的病。一条只有两百来字节，
  量级是"被盖掉的处数"而不是"落盘次数"。
- ~~`land_pending_proposals` 工具 + `approve_land_pending` 请求字段 + `pending_approval.py`
  那枚一次性授权凭据~~ **整块删除**（v1.25）：改动既已落盘，就没有"未落地的改动"需要授权去
  落地；而"勾一下就把 N 处写进正文"反而是一条作者没看过逐处 diff 的静默改写入口。
  ⚠️ 更要紧的是它在新语义下**会反向生效** —— `land_proposal` 现在写的是原文。
- 形状是同一个 `Proposal`；被退回记录多一个 `rejected_at`，**只在有值时写键**。
  谁在哪一档由**文件名**决定，不由字段决定 —— 待处置侧的读取器根本不认这个键。
- 它不是派生数据，**删不得也重算不出**：hunks 里是"AI 改成了什么"与"退回去会变回什么"，
  两份内容只有这里存着（磁盘上只有前者，版本库里只有后者的整章形态）。
- **不设条数上限**（v1.25 拆掉的旧硬限 20）：一条账 = 作者一次否决权，超限丢弃等于
  造出"AI 改了正文而作者无从否决"的洞。条数量级是"AI 落盘次数 × 章"，折叠归界面管。
- `reject()` 与 `delete()` 是两件不同的事：前者"作者看过并说了不要"（必须留痕），
  后者"这条账不存在了"（收下、或回收用）。少了留痕，退回与从未发生过在盘上完全同形。
- **退回台账是提示，不是审计日志**：每章只留最近 `MAX_REJECTED_PER_CHAPTER` 条，
  且**自动过期**、不设 TTL。⚠️ 过期判据随翻面对调过：旧的那条是"被拒改动的原话还在正文里
  才算账"，而新语义下作者刚退回那一刻正文已经换回原文，沿用旧判据恰好会在最该提醒的时候
  闭嘴 ⇒ 现在的产地是 `reverted_change_is_live`（AI 那一版已不在正文里、且原文回来了，才算账）。
- **删章时由 `ChapterStore.delete` 连带清掉整个章目录**（`purge_chapter`）。
  幽灵计数的正解在写入侧，不在读侧：给计数加"这一章还在不在"的过滤，
  会让临时读不到的章的未处置计数凭空消失（作者的改动看不见 = 更坏的故障）。
- **读侧共四类消费者**（`docs/creation-scenarios.md` §6.4 的三条通路 + R3 第二口）：
  当场打断（`task_change_detail`）· 逐章读侧注解（`rejected_review_note`，挂在 `read_file`
  与 `deslop_chapter` 回执尾部）· notice（`note_rejection`）· **跨章台账段**
  （`providers/builtin.py::rejection_ledger_section`，每一轮都在）。
  台账段自 2026-12-01 起读**两类**原料：`iter_rejected()`（作者点了退回）与
  `iter_invalidated()` 里 **`invalidated_by == before_this_write` 那一档**
  （AI 稿在下次写入之前就已不在盘上）。另两档刻意不进：`this_write` 是这次 AI 写入自己盖的、
  空串是没对照 —— 都不是作者的表态（N65）。且即使落在作者档，段也只报"后来被改走了"，
  **不替作者编一句他没表过的态**（对照物是调用方手里那一版正文，不是重读磁盘）。
  `iter_rejected` 与 `list_all_pending` 同一条律：**遍历盘上的章目录，不遍历章节清单**，
  所以从外部编辑器删掉的章（没走 `ChapterStore.delete`）那笔账仍数得出 —— 台账段不列它，
  但会念一句"那之外还有 N 章退回记录 / N 章 AI 稿被改走的记录"（只念非零那一类），不悄悄归零。
- **第五类消费者是它自己的疗效读数**（2026-12-01，N66）：`services/analytics/ledger_followthrough.py`
  拿同一批作者档（同一条 `INVALIDATED_BEFORE` 判据）× 事件流的动笔与读章 × `llm/request` 的
  prompt 指纹，算"段在场时动有账的章之前读没读现文"；入口 `backend/scripts/report_ledger_followthrough.py`
  （现算不落盘 ⇒ 这里没有它的存储格）。**它不改任何行为**，只是那把尺子。
- 它在 `.novelai/` 下 ⇒ `glob` / `grep` 检索不到（有意：那是账本不是内容）。
  ~~旧 `unmerged_review_note` 会在检索零命中时补一句"待审队列覆盖不到"~~ —— 那句话随翻面
  **删除**：改动已经在正文里，检索天然覆盖得到，留着只会让模型凭空怀疑一次干净的否定结论。

## 十、能力包配置（E3）

```
{project_path}/.novelai/agent/skills.json
```

- 读写与注册：`app/tools/skills.py::SkillManager`
- 三个能力包：`core` / `knowledge` / `web`
- 决定哪些工具进入本轮 tool schema，消费方在
  `app/langgraph_agent/tool_schemas.py` 与 `tool_runner.py`

## 十·补 后端内置知识库（refs / rules）—— 住在**安装目录**，不在作品目录

```
backend/app/langgraph_agent/data/writing_references/*.md    # 12 份写作参考（refs/）合计 11846 字
backend/app/data/writing_rules/*.json                       #  3 份写作规则（rules/）整份 3379 字
                                                          #   其中模型会看到的 content 合计 2288 字
```

- **这一跳是「第三刀·第二口『产地自足』的代价」**（2026-10-27，`ARCHITECTURE.md` N30）：A/B/C 三档定义与
  「每章至少 1 个 B 档」那条底线，从一份实测**零读者**的 `refs/hooks-chapter.md` 收进 `rules` 的产地；
  `refs/short-writing-workflow.md` 的情绪标尺改成对齐 `emotional_engine.intensity` 的 1-10（自造的数字整条去掉）。
  ⇒ `content` 2072→**2288**、`refs` 12037→**12748**、整份 3154→**3379**，而**常驻两支一字未涨**（主 5677 / 子 4573）：
  收口径花的字全落在按需那一侧，只在动笔那几轮付（契约 21–23 见 `docs/harness-alignment.md` §E6「第三刀·第二口」）。
- 通道：`read_file("refs/xxx.md")` / `read_file("rules/xxx.json")`，白名单唯一产地
  `app/tools/atomic/file_tools.py::REFS_DIRS`（`_resolve_refs_path` 解析并挡越界）。
  ⚠️ 每份 `refs/*.md` 第 5 行自述的加载路径**必须**是这个形状；2026-10-26 之前那 13 行写的
  `read_file("data/writing_references/xxx.md")` 走不通通道（照它读必得"文件不存在"）。
  判据不比对字符串，而是把那句里的路径交给 `_resolve_refs_path` **要求解析到它自己**
  （`tests/test_craft_loading_reminder.py` T18）。
- **只读**：2026-10-26 起三个写盘点（`write_file` / `edit_file` / `json_edit`）共用一句
  `REFS_READONLY_REASON` 拦住。以前只有 `json_edit` 拦得住，而注释早已写"只读"——
  变异验证那一轮当场把 `rules/rhythm_control.json` 覆盖成 `{}`（`ARCHITECTURE.md` N27）。
  **这批文件不由运行时任何工具写**；要改它们是发版动作，不是作者资产。
- `rules/*.json` 顶层只有 7 个键，其中**只有 `content` 会被模型看到**（`read_file` 特判取它，
  `file_tools.py:814-822`）。`activation.chapter_range` 从 2026-10-26 起有唯一读取方
  `services/craft/loading.py`（决定"写这一章时点名哪几份规则"，只认 `"a-b"` 与单个整数）；
  `activation.phases` / `genres` / `min_tension` 与整个 `injection` **仍是零读取方的惰性元数据**（N6）。
- 「这一轮读没读过料」这个事实**没有独立存储**：`services/craft/loading.py` 每次从会话事件流
  （§六）现折，不新建清单。
- **谁统计它（2026-10-27 起的下家）**：`services/analytics/craft_loading.py` 把同一批原料折成
  可重算的投影（动笔的那些轮读没读 `rules/`、每份料被读几次、动笔之后落在哪），
  读数入口是 `backend/scripts/report_craft_loading.py`（现算不落盘 ⇒ 这里没有它的存储格）。
  实测基线（真实作品 1 部 / 7 条会话 / 22 个动笔轮次）：读过 `rules/` **5 = 22.7%**、
  读过任何料 **6 = 27.3%**、从未被读的料 ~~10/16 份~~ → **9/15 份**（2026-10-28 实测；
  分母与分子同时减一，因为被删掉的那份 `refs/show-dont-tell.md` 本来就在零读名单里 ——
  见下面那条"料的去留开工"）。
  ⚠️ **分叉（fork）会把父本历史逐字复制一份**（保留原 `seq`）。分叉入口已于 2026-11 下线，
  但盘上已有的那种文件仍在，所以任何"扫全部 jsonl 数一遍"
  的读数都必须按血缘头 `boundary_seq` 剔掉复制前缀 —— 这条口径是 §E6 第二刀那晚三格虚高
  （`read_file` 348 → 真值 274、`rules/` 13 → 9、`refs/` 5 → 3）的唯一原因，登记在
  `ARCHITECTURE.md` N28。跨会话读事件流的唯一入口是 `services/analytics/decisions.py::session_events`
  （`.novelai/agent/events` 这个目录不许再拼第二遍）。
- **一条决策阈值也有了下家**（契约 25，E 条·第一小口）：「上线后读规则率 < 50% 再谈'由代码替它读'」
  这句以前只写在文档里，**分母没有产地** —— 基线 22.7% 看着已低于 50%，可那全是提醒出现**之前**的行为。
  现在读数报告多打一行「重新评估门槛」，分母按 `first_reminder_ts` 切段，**没样本时输出
  "不具备评估资格"**；`--json` 里 `reassess_triggered` 无样本时是 `None` 而不是 `False`
  （**"不满足"与"没法判"是两件事**）。判据 T43。
- ⚠️ **两族的统计口径不对称**（E 条的形状，2026-10-27 订正）：**读数两族都数**
  （`TurnRecord.craft_reads` 收 `refs/` 也收 `rules/`，所以"读过任何料 27.3%" ≥ "读过 `rules/` 22.7%"），
  但**运行期那句提醒只认 `rules/`**（`load_reminder` 的触发条件与文案都只看 `rules/` 三份）
  ⇒ 「`refs/` 十三份没有任何凭据」这件事里，"没被统计"是假的、**"没人提醒"是真的**。
  E 条·第一小口的处置是把能力正文那句「按需 read_file」改口成
  「**refs 系统不数**、盘上没有凭据，真读了某份就报出文件名让作者去核」——
  **注意这条账的形状**：那三行进的是每轮都付的常驻前缀（两支各 +138，主 5815 / 子 4711），
  而换来的只是一句诚实话；机制那一半仍未做（`ARCHITECTURE.md` N31、契约 24）。
- **同一张读数上的第四格：镜子（自我评估工具）**（2026-10-28，`ARCHITECTURE.md` N32、契约 26–27）。
  `TurnRecord.mirror_events` 存 `(工具名, 下落)`，原料还是**那条事件流**（不新增存储）。
  名单**现拉自注册表**：`inspect_tools()` 取 `ToolCategory.INSPECT`（实测 6 个），`MIRROR_TIERS`
  四档的并集必须等于那个全集 —— 判据 T44 核对一次、读盘时 `unclassified_tools` 再核一次。
  两条口径容易写错：**只有回执 `ok` 算照过**（报错的 `analyze_structure` 什么也没评估），
  名单拉不到时那一格**拒绝读数**（不许输出整齐的 0；脚本那条路径必须 `auto_load_tools()`）。
  实测（同一部作品 / 同 22 个动笔轮次）：稿级 `deslop_chapter` **11/22 = 50.0%**、
  书级 `analyze_structure` **0/22**（全量也 0 次，而它**已挂在能力白名单上**）、
  索引基建 `extract_chapter_l1` 35 + `index_status` 12 = **47 次**
  ⇒ **造料 ≠ 回看**：L1 被生产 35 次、被聚合读回 0 次。
  ⚠️ 那 0 次的原因不在"肯不肯用"，在**指路住在哪一侧**：`deslop` 那句在常驻工作流，
  `analyze_structure` 那两处在按需侧（`rules/rhythm_control.json` 被读 2 次 + 从未装载的
  `cross-chapter-audit` 正文），而 `use_capability` 61 轮**只被调用 1 次** ——
  **写在按需侧的指路，被走概率的上界就是那一页被展开的次数**（这一条作废了 N29 记的一笔"已交付"）。
  `use_capability` 那张账目前是手工探针，**没做成读数**。
  ⚠️ 与上一条形状相反：这一格**常驻前缀一字未涨**（5815 / 4711 不变）—— 同样是补一双眼睛，
  装在读数层比装在提示词层便宜得多。顺带订正一处旧账：`deslop_chapter` 入档的 **36 次**
  是没剔分叉副本的数，去重后全量 **22**、动笔轮内 20（N28 同族病）。
- **料的去留开工：第一份零读者的料已从安装目录删除**（2026-10-28，§E6 第三刀·第三口·第一小口，
  登记 `ARCHITECTURE.md` N33）。`refs/show-dont-tell.md`（63 行 / 1038 字，实测**从未被读过**）整份删除，
  作者定形**不与 `rules/show_dont_tell.json` 合并** —— 那三块 rules 里没有的内容（6 行 Tell→Show 替换表、
  5 种告知式分类、6 情绪身体反应速查）随文件消失，只能从 git 历史取回。⚠️ 这一族的账要记清：
  **内置知识库住在安装目录**（本节开头那句），所以删它**不是删作者的资产**，而是发版动作。
  同时摘掉 `chapter-dialogue.json` 里指着它的那一行 —— 那是**常驻正文**，故两支各 **−51**
  （5815 → **5764**、4711 → **4660**，本仓这笔账头一回往下走）；`refs` 侧 12748 → **11846**（12 份）。
  删料牵出的封条：`test_craft_knowledge_single_source.py` T48 —— **模型可见面**（能力正文 + refs +
  rules `content`）里出现的每个 `refs/x.md` / `rules/x.json` 都必须在盘上存在，
  并配一条**反向自核**（人造的悬空引用必须被抓到，否则这把尺退化成立刻全绿）。
  为什么边界划在"模型可见面"而不是整棵 `app/`：源码注释里满是 `refs/xxx.md` 这种占位符，
  扫进去就是把判据写成必红，而下一步一定是放宽它。

## 十一、检索（无索引，逐章扫正文）

**当前系统里没有任何检索索引**，唯一的检索是关键词全文匹配：

```
GET/工具 search_chapters(query, limit)
  → app/novel_services/query/chapter_search.py
  → 逐章 ChapterIndex 定位 + 读正文 + 子串匹配（命中处 ±60 字作为 snippet）
```

- 无常驻产物、无预热、无缓存：删不掉什么，也不会与正文不同步
- 结果带 `chapter_id` / `chapter_no` / `order` / `title`，模型可直接回传给
  `read_file` / `extract_chapter_l1`
- 没有相关度分数：子串匹配不排序，就不摆一个像排过序的 `score`
- 查询规范化只有一处：`app/services/search/search_common.py::normalize_query`
- **`limit` 是"凑够就停手"，不是"只扫前 limit 章"**：服务层因此回一个 `truncated`，
  含义是**还有章节没被打开过**（不是"还有章节命中"）。它只能由扫描者给出 —— 调用方拿
  `len(results) == limit` 猜不出来：全书 12 章只命中 1 章时 `limit=3` 也满足这个式子，
  而那一趟其实翻完了整本书。`truncated=True` 时结果头部会写
  "后面的章节没有翻开过……不是全书的完整命中数"。
- `limit < 1` 直接拒绝。旧行为是 `limit=0` 让循环在第一章节上 break、返回空列表，
  然后原样走进那条"没有任何一章的正文包含「q」"——对着明明都写着那个词的书说一句
  斩钉截铁的假话。`grep` 的 `max_matches` 同理由（0 会让它在第一条命中上就停手，
  却返回 1 条 + `success=True`）。

> 曾经有三条检索索引，全部静默失效，现已摘除（教训写进
> `docs/backend-guardrails.md` §已退役组件）：
>
> 1. **整章正文 FAISS 向量索引**（`faiss_local_search.py` + `vector_reader.py`）：
>    唯一写入方法 `add_or_update_content` 全仓零调用方 —— 索引永远是空的，读通道却注册成
>    agent 工具 `search_chapters_semantic`，每次搜索都静默降级。
> 2. **BM25 关键词检索**（`bm25_search.py`）：零 importer，且默认落盘目录写成进程相对路径
>    `./data/bm25`，跟着启动位置漂移。`rank-bm25` / `jieba` 依赖随之去掉。
> 3. **L1 实体/事件向量库**（`l1_entity_vector_store.py` + `embedding_service.py` +
>    `openai_embedding_service.py` + 工具 `search_entities_events`）：**有**写入方
>    （提取器每章都调），但喂进去的是 `atomic_unit`，而索引函数读的是顶层
>    `events/entities/relations` —— 键根本不存在，`added` 恒为 0、`_save_all()` 永不触发。
>    实测旁证：`{USER_DATA_DIR}/index/faiss/` 下只有旧命名的 `l1_entities.db`，
>    从未出现过按作品分片的 `l1_entities_<work>.db`。
>    `faiss-cpu` 依赖、`OPENAI_EMBEDDING_*` / `EMBEDDING_PROVIDER` 配置一并删除。
>
> 三条的共性问题不是"没接线"，而是**没人验证过它写进去的数据能被读出来**。
> 重新引入任何索引的前提：先有一条"写入 → 读回 → 命中"的测试。

> `paths.py` 现在只有 `LOG_DIR` / `PROJECTS_ROOT` / `MIGRATION_BACKUP_ROOT` 三个常量，
> 且每个都有真实消费者
> （守卫见 `tests/test_global_paths.py`）。原先并列的 `FAISS_INDEX_DIR` /
> `CHARACTER_INDEX_DIR` / `WORLDBUILDING_INDEX_DIR` / `RELATIONSHIP_INDEX_DIR` /
> `OUTLINE_INDEX_DIR` / `CACHE_DIR` / `EMBEDDING_CACHE_DIR` / `ANALYSIS_CACHE_DIR`
> 全仓零消费者或随所属模块一起消失，只在启动时凭空 mkdir 空目录。
> 角色、设定、大纲、索引一律落在作品自己的 `.novelai/` 下（见 §十四），
> 全局用户目录里不另建一套。
> 若 `{USER_DATA_DIR}/index/` 还留着（`faiss/`、`bm25/` 等），是这些删除留下的孤儿，可直接删。
>
> 作品内部同样有这类孤儿。实测 `~/.novelai/projects/宇宙文明/.novelai/` 下：
>
> | 目录 | 状态 | 为什么还在 |
> |---|---|---|
> | `registry/chapter_registry.json` | 唯一有内容的一个 | `ChapterRegistry` 已退役，运行时**零读取方**（只有一次性迁移工具 `chapter_migrate.py` 认它，用来还原作者手排的顺序）。它里面照样写着 title / word_count / file_path，**长得极像权威注册表**——一本已经迁完的作品留着它，只会让人以为"界面和注册表对不上"（实测就误来过一次） |
> | `characters/`、`worldbuilding/`、`outline/`、`assets/`、`exports/`、`backups/`、`cache/`、`chat_history/`、`indexes/l1_atomic_units/`、`indexes/l2_arcs/` | 全空 | 所属模块已删或从未存在；它们是 `STANDARD_DIRS` 当年凭空 mkdir 的壳，现在已从那张表里删掉（新作品不再长出） |
>
> `indexes/ln_index/` **不在此列**：Ln 聚合（§三）还活着，`get_ln_index_dir` 有多处真调用。
> ⚠️ 这一句 v4.0 改过：原文把 `indexes/l2_errors/` 一起算成"活着"，实测它**没有任何写入方**
> （`get_l2_errors_dir` 零调用、`app/` 里再无人拼这个路径），属于同一族死定位器，已随 v4.0 撤掉。
> 已有的存量壳没人清：`chapter_migrate --apply` 会顺手删掉 `registry/`、`cache/`、
> `indexes/l1_atomic_units/`、`indexes/l2_arcs/` 这几个，其余空壳直接 `rm -rf` 即可，不用对账。

## 十二、关系与势力（L1 的只读投影，无独立存储）

图谱**没有自己的存储**：每次查询从 `l1_index/*.json` 的 `graph_data` 现算
（`app/services/graph/projection.py`，带 `(name, size, mtime_ns)` 指纹缓存），
再并上世界圣经角色条目里手填的关系（`origin=user`）。

| 事实 | 唯一来源 |
|---|---|
| 事件、参与者、事件间因果/动机、状态变更 | `l1_index/*.json` 的 `graph_data`（`ESMGraphBuilder` 的产物） |
| 手填的角色关系 | `world_bible/characters.json` 的 `Character.relationships`（API：`characters_new.py`） |
| 返回里的人/物/地点标签 | `graph_data` 里的实体 label，认不出的兜底成 person |

- 读入口：agent 工具 `read_relationships`（`app/tools/atomic/relationship_tools.py`）；
  可视化界面与 HTTP 端点 `/graph-relationships` 已删（2026-11）
- 没有"重建图谱"这一步：删了 L1 就是删了图，`_purge_chapter_derived` 只管删 L1
- 以前这里另存一份 KuzuDB 图库（`services/knowledge_graph/`，已删）。同一份事实存两处、
  两处之间没有对账，结果一句写错的 `CREATE TABLE` 让整条写入链停摆了很久，
  盘上只剩一个 7MB 的旧 schema 库，而读端照常返回"成功 + 空图"
- 也以前角色关系另存一张 SQL 表（`character_relationships`，端点与 schema 已删）：
  图谱读不到它，角色面板写不进圣经，两条线各自空转

## 十三、世界圣经（用户资产）与 L1 候选

```
{project_path}/.novelai/world_bible/characters.json        # 角色
{project_path}/.novelai/world_bible/worldbuilding.json     # 设定（含地点/组织/概念）
{project_path}/.novelai/world_bible/conflicts.json         # 矛盾
{project_path}/.novelai/world_bible/foreshadowing.json     # 伏笔
{project_path}/.novelai/world_bible/outline.json           # 大纲
{project_path}/.novelai/world_bible/candidates_ignored.json # 用户"不要这条"的名单
{project_path}/.novelai/world_bible/.history/               # 每次保存前的一份备份
```

- 存储：`app/services/world_bible/storage.py`；门面：`manager.py::WorldBible`
- **圣经是用户资产**：条目只有两个来源——用户手填，或用户点"采纳"把 L1 候选写进来
- L1 是派生缓存，永远不覆盖圣经（`app/services/world_bible/candidates.py`）
- **这五份 JSON 的读法有三条下落**（`_read_partition`，六个分区共用）：文件不存在 → 空模型；
  文件在但读不出来 / 非法 JSON / 顶层不是对象 / 字段对不上 → 抛 `AuthorAssetUnreadable`；
  读成功 → **不等于无损**（模型没有的键被 pydantic 静默丢掉，实测《吞噬星空》
  `worldbuilding.concepts` 的 27 条各丢 `properties` 与 `synced_from_l1`）。
  第二条不许演成第三条那种"看着是空的"：`save_module` 在落盘前问一次盘（`read_error`），
  读不懂就不许覆盖——与 §五 那条"账本读不懂绝不许当没历史"是同一条立场的两个消费者。
   **同一句回答还有第三个读者**：`world_bible/readiness.py`（作者地基的四态读数，喂提示词
   「## 作者地基」那段）。它问的也是 `read_error`，不自己 catch 那个异常 ——
   同一个事实三处各判一遍，迟早一边拦保存、一边对模型说"作者还没写"。
   详见 `docs/launch-checklist.md` 的 v5.7 / v5.9 与 `tests/test_asset_unreadable.py`、
   `tests/test_readiness.py`。
 - **大纲这一格多一个读侧消费者，而且只有它读的是「投影」**（2026-11-03，同日换过一次本体）：
   `world_bible/outline_view.py::read_outline_view`。上面那条读路在"这一份对不上模型"时抛
   `AuthorAssetUnreadable`，`manager._load` 接住它并交回**一份空模型** —— 这条降级**留着**
   （写侧那道"没读进来别整份覆盖"的 409 靠的是它没登记来源），但它**不许顺着读端点漏到作者眼前**：
   `GET /api/outline` 问投影，常驻段 `outline_context_section` 也问投影。
   ⚠️ 投影**交两副面孔**（这是本仓唯一一处"同一份盘、两个读者、两种射程"）：
   `to_api()` 是**作者面**，两条列表**全部**交出、每条带采纳态（他正是照着这一份去批 agent 的建议）；
   `render_for_prompt()` 是 **agent 面**，只念 `models.is_adopted` 为真那些，待打标的整条不念
   **并申报有几条没念**。判据只有一个产地，两面共用它，没有第二处再判一遍。
   此前这一格是"大纲内容进上下文**不过** `is_adopted`" —— 于是工具说"agent 读不到自己刚建的那条"、
   常驻段却把它原样念给模型看，两句相反的话同时在场（N39 记的就是这条不对称，2026-11-03 收平）。
   ⇒ 这一格从此把**"读不懂"与"没有"分成两态**，两态各有一句真话可说；此前它们是同一句谎。
   ⚠️ **本体同日换过**（作者定形「旧大纲清理丢弃，不做兼容直接使用新版本」）：
   `Outline` 现在是**两条平列** —— `events`（事件队列，一行 = 一次不可逆价值变化，
   五格 `hook` 接 / `cause` 因 / `happen` 写 / `new_fact` 果 / `reader_debt` 递，**只有「写」必填**）
   与 `volumes`（卷的平表，两格 `he_believes` / `end_bet`）。旧那三层
   `Volume → Arc → PlotPoint` 连同 `Act` / `PlotThread` **整条撤除，不留兼容壳**；
   归属改成事件身上的 `in_volumes` **标签**（0 个 / 1 个 / 多个都行，不设上限、不做校验），
   卷表**不装着事件也不存切点**（该卷最后一条事件就是切点，由标签现算）。
   投影读法跟着从"任意形状尽力读出"改成**按 schema 读**：对不上就**逐条指名是哪一条缺哪一格**
   （`missing_cells`），模型外的键一律进 `unknown_keys`（顶层与行内各一遍）——
   兼容层撤了，"读不懂 ≠ 没有"那一半原样留着。
   写侧从此也有大纲这一格，而且**两面各有各的闸**（2026-11-03 同日两次落地）：
   · **agent 面** `edit_world_bible(module="outline", collection="events"|"volumes")` —— 条目级、
     只补空格、新建一律 `pending`、编的键当场拒、系统字段**静默忽略**；
   · **作者面** `POST /api/outline/entry`（画布走这一条）—— 四种动作
     `create`/`update`/`delete`/`move`，**可以覆盖**作者填过的格、新建**不带** `adoption`
     （`None` = 已采纳 ⇒ 他不必自己批自己写的）、任何一条都删得掉；
     但**发明键同样当场拒**，而系统字段改成**报错并指路**。判据只有一个产地
     `world_bible/outline_edit.py`，端点只做 HTTP 那一层。
     ⚠️ 两道"相反的规则"共用**同一条自律**不是巧合：那一族坏文件（作者自创 15 个键那本）
     证明"收下列外的键"比"拒作者改自己的格"危险得多，而两侧**都不许**开这个口子。
   · `adoption` **只有一个交付通道**：`POST /api/bible/entry/adoption`（作者点那枚按钮）。
     内容编辑那条通路收到这一格就报错，不许"顺手转正"。
   · 整份 `PUT /api/outline` 仍在（唯一能一次替换两条列表的口），但**画布不许用它** ——
     那要求前端把作者面投影倒推回模型形状，等于在浏览器里再养一份大纲的形状（判据钉住）。
   旧那六条 `arcs` / `plot-points` 子路由**已从真服务的路由表里消失**（不是只在源码里）。
   判据 `tests/test_outline_view.py`（30 条函数 / 40 个用例，含"三种形状各跑一遍"那一族）、
   `tests/test_outline_entry_edit.py`（作者面那套判据 22 条）、
   `tests/test_outline_canvas.py`（跨仓那两条边：动作名两边一张、画布不许拼整份、视图态一个落点）；
   账见 **N47**（第一口读侧）、**N48**（第二口本体与 agent 写口）、**N50**（第三口画布与作者写口）、
   **N52**（组件化）、**N53**（独立窗口），施工回执 §二十六 / §二十七 / §二十八 / §三十 / §三十一。
   ⚠️ **展示层投影不住这份文件**（这是那一刀唯一一处"新数据形状"，其余全是读法与写法）：
   画布上的**坐标、折叠状态、缩放视角**落 `localStorage`，**一个字节都不进 `outline.json`** ——
   写进去就是"把投影当事实存"（N46 同族），而且它不会静默：`extra='allow'` 照收，
   下一次 `GET /api/outline` 把它进 `unknown_keys`、`render_for_prompt` 当场对模型念
   「另有 N 处内容系统里没有格子放」。写侧那道 `_reject_invented` 是同一件事的第二道闸。
   ⚠️ **落点的产地换过一次**（2026-11-03 §三十 组件化那一口）：产地**不在组件里**，是项目侧那一只
   `components/outline/canvasViewStorage.ts`（按作品分键）；组件只经 `onViewStateChange` 把这份东西
   报出去，`canvas/` 目录里出现任何存储 API 都判违规。⚠️ 上一版这里写的
   `components/outline/canvas/viewStorage.ts` **已不存在**（那份文件在组件化那一口删掉，
   形状守卫留在 `canvas/store/viewState.ts`、落点搬到项目侧）—— 文档指向不存在的产地
   与指向过期的产地是同一件事故（§二十一 那一族）。
  - ⚠️ **界面上现在能改了**（2026-11-03，作者把展示层要成画布；**同一天里版面改口三次**：
   主区视图 → 弹窗 → **独立窗口**）：上面那句"面板只能看不能改"只对**只读面板**成立 ——
   画布是**一扇自己的窗口**（`src/OutlineCanvasWindow.tsx`，与 `App.tsx` 平级；
   由大纲面板那枚「画布」按钮经 `lib/outlineCanvasWindow.ts` → `ipcRenderer` → `main.js`
   的 `canvasWindows` 开出来，一书只许一只、再点把已有的调到前台），
   里面可以逐条新建/改格/拖顺序/改归属/删除/撤销重做。
   ⚠️ 两条旧通路**整条撤掉了**：`currentView` 里那一档 `'outline-canvas'` 与
   `components/outline/OutlineCanvasDialog.tsx`（弹窗那一版）—— 同一屏留两份实现，
   改尺寸与改快捷键的人只会改自己那一条。
   ⚠️ 这扇窗**不认领作品归属、不调 `/api/project/open`**：它只取那本书的**路径**
   （大纲两条端点都收显式 `project_path`），所以后端的"当前作品"仍由正文那一侧决定。
   **第 29 格同日结**：
   大纲那格的打标按钮做了（`BibleGrid` 四格→五格，与另四格共用同一枚 `AdoptionFlipButton`
   与同一族三态判据），agent 建的待批条目在画布上**点得动**了。
   ⚠️ §三十 之后那一枚**长在画布的一个插槽里**（项目侧 `OutlineCanvasAdoption.tsx` 实现），
   `canvas/` 目录从此不认识"采纳态"这件事 —— 判据与措辞的家没变（仍只有 `lib/entryAdoption.ts` 一处）。
 - **这三份的内容进常驻上下文时，"哪一栏算作者的设计"只有一个产地**：`readiness::DESIGN_SPECS`。
   一条实测换来的例外：`characters[].description` **不进上下文**（v6.0）。实测《吞噬星空》
   5 个角色的这一栏与故事状态账本（§四）的 `current_status` **字面完全相同、章号也一致** ——
   它是采纳圣经候选时由 `candidates.py::_to_character` 从账本搬过来的**一句话状态快照**，
   而角色面板（`CharacterEditPanel.tsx`）没有任何控件写它。那句话的家是
   `character_state_section`（按最近出场章筛过、每章刷新），资产里这份是冻结在采纳那天的副本；
   两处都念，长跑的书里就会出现两条互相矛盾的"某人现在的状态"，模型不知道信哪个。
   ⚠️ 由此暴露的两个家没在本轮收拾：`characters_new.py` 的 PATCH 能改 `description`
   却不更新 `source`，所以 `source` 不能当"这句话是谁写的"的坐标（已登记）。

### 候选（candidate）的三个不变量

| 编号 | 内容 | 谁钉住它 |
|---|---|---|
| N1 | 派生永不覆盖手填：命中同名条目只补 `origin_chapters` | `test_adopt_never_overwrites_hand_filled_fields` |
| N2 | 候选不落盘：每次从 `l1_index` 现算，目录里只存已采纳条目 + 忽略名单 | `test_candidates_are_never_persisted` |
| N3 | 每条候选带 `origin_chapters`（不可变 chapter_no），面板"提及章节"就是它 | `test_adopted_character_mentions_come_from_origin_chapters` |

### L1 字段 → 候选 kind → 圣经条目

| kind | L1 来源 | 采纳写入 |
|---|---|---|
| `characters` | `story_state.characters[{name,status,aliases}]` | `Character(description=最新 status, origin_chapters)` |
| `concepts` | `tree_data.concepts[{name,category,description,importance}]` | `Concept(...)` → 设定面板 |
| `conflicts` | `tree_data.conflicts[{type,desc,participants,status}]` | `Conflict(...)`，type/status 走枚举映射表 |
| `foreshadowing` | `story_state.foreshadowing[{description,status}]` | `Foreshadowing(planted_at=首现章)` |

`story_state` 的 locations / items / organizations 与 `tree_data.open_loops` **不进候选**：
它们是状态跟踪与章内悬念，不是世界观设定，塞进设定面板只会与 concepts 撞车。

HTTP：`GET /api/bible/candidates?kind=`、`POST /api/bible/candidates/{adopt,ignore,restore}`

> 曾经有第二条写入线：L1 提取完起后台线程跑 `rebuild_worldbuilding()`，
> 把聚合出的 concepts 直接 append 进设定库（前端"从素材刷新设定"按钮）。
> 它与"候选 → 采纳"语义冲突（绕过用户写用户资产），
> 连同 `ConceptAggregator` / `llm_integrator.py` / `POST /worldbuilding/rebuild` 一起删除。
> 顺带修掉的是：那条线上 `aggregator.deduplicate()` 读的是 `source_chapter`
> 而写入方给的是 `source_chapters`，出处章节从来没合并成功过。

## 十四、创作规划与配置（用户维护）

```
{project_path}/.novelai/config/project.json       # 项目元数据（work_id 等）
```

> 这里曾列着第二行 `.novelai/config/settings.json`（"项目设置"）：**全仓零读者**。
> 建作品时写它的那一步、以及唯一的入口 `StorageConfig.get_settings_path` 已整条删掉（v3.8）——
> 那份文件里的 `theme: dark` / `model: deepseek` / `export.include_metadata` 看着都像
> "改了这里就生效"，而主题、模型、导出各有各的真实去处（`~/.novelai/model_config.json` 与前端 store）。
> ⚠️ 老作品盘上那份文件**不会被动**（不做兼容：它从来没有读者，删不删它行为都一样）。
> 同一轮还撤掉了 `project.json` 里 `settings`（四个开关，含明写"自动备份开着"的 `auto_backup`）
> 与 `structure`（五个目录名，代码用的是常量 `chapter_identity.CHAPTERS_DIR_NAME`）两段，同样零读者。
>
> 这里曾列着 `.novelai/creation/outline.json`：**从来没被写过**，盘上也没有这个目录。
> 大纲的真实位置是 §十三 的 `world_bible/outline.json`。
> ⚠️ **这一段下面那句"`get_world_bible_dir` 无人调用、路径被拼了四遍"已在 2026-11-03 之前失效**，
> 就地订正（原句留着会指着四行早就不存在的代码）：目录段 `world_bible` 的字符串常量现在**只有一个产地**
> （`storage_config.py:97`），判据 `test_project_structure.py::test_the_outline_lives_in_exactly_one_place`
> 现跑有 **5 只文件在调**（产地 `storage_config.py:94` 只是定义处，不算调用方）：
> `world_bible/storage.py`、`world_bible/assets.py`、`world_bible/outline_view.py`、
> `tools/atomic/bible_edit_tool.py`、`services/analytics/decisions.py`。
> 仍在盘上看得见这个字面的两处**不是第二处算路**：`watch_service.py:38` 是监听清单里的一项，
> `decisions.py:49` 是 `WriteRoots` 的默认值（同文件 74 行由 getter 现算覆盖它）。
> 同一刀还撤掉了 `builtin.py` 里那句"取 L0 大纲走那里"——它现在不碰路径，只问 `outline_view`。
> 对应的 `StorageConfig.get_creation_dir` 同样零调用方。
>
> 这里也曾列着 `.novelai/outline/`：它没有任何写入方（`get_outline_dir` 零调用，该定位器已在
> 上线清单 v4.0 连同另六个同族一起撤掉），
> 唯一碰它的是 `tracking_state` 的一句"有没有大纲"检查——而它靠 `exists()` 判断，
> 目录在不在都给出同一个答案。以前还列过 `.novelai/characters/` 与
> `worldbuilding.md`（§十二 说明它零读者），三者都已删除。
> `config/project.json` 的 `structure` 段仍写着这些目录名，
> 那只是新建作品时写下的模板字符串，没有任何读者。

## 十五、SQLite（系统级）

```
{USER_DATA_DIR}/novelai.db
```

- 用途：用户账号、社区、支付订单等**应用级**数据
- 定义：`app/core/settings.py::DATABASE_URL` + SQLAlchemy 模型
- ⚠️ **2026-11-02 第 3 刀之后，模型层只声明 20 张表**（原先 35 张里有 15 张零读者：SQL 版角色关系 /
  矛盾体系 / 情节 / 素材 / 设定 / DeepSeek 会话与调用 / 提示词模板 / 任务清单 / 作品矛盾体系 ——
  取证与判据见 [impact-surface.md](./impact-surface.md) §十九）。本机那份库里**那 15 张表没有 DROP**
  （作者定形：只删声明不动库），所以活库今天仍是 36 张：20 张代码认的 + 15 张代码不再认的 + `alembic_version`。
  新建库靠的是服务启动时的 `app.main.setup_db()`（`create_all`）—— 同日的续口把那条**独立的**桌面初始化入口
  `init_desktop_db.py` 也删了（它零调用方、与 `setup_db()` 完全重复，见 [impact-surface.md](./impact-surface.md) §二十）。
- ⚠️ **这张库的形状由 metadata 决定，不由迁移决定** —— `alembic` 那条链在本机**一次都没跑成过**
  （2026-11-02 在**副本**上实测，没碰活库）：`backend/start-dev.sh:113` 当时每次启动仍跑 `alembic upgrade head`，
  而 `alembic_version` 是**空表** ⇒ 它认为一个迁移都没执行过、要从 `<base>` 全量重放，第一步
  `afae0169b433_initial_schema.py:26` 就 `rc=1`（`SQLiteDDLCompiler` 渲染不了 `ColumnComment`），
  且 `history` 里这条链有**三个 base 只有一个 head**。那段 shell 写的是 `if … else ⚠️「可能已是最新」`
  ⇒ **当时每次启动静默失败而看不出来**。⚠️ 那一步已于 2026-11-02 **撤掉**（撤之前它是全仓唯一的 alembic
  调用点：`docker/Dockerfile` 的 CMD 只跑 uvicorn，`docker/` 里 alembic 零命中），
  并由 [tests/test_bootstrap_paths.py](../backend/tests/test_bootstrap_paths.py) 钉住"启动通路里不许再出现它"
  + "`alembic` 依赖与 `backend/alembic/` 必须同进同退"，见 [impact-surface.md](./impact-surface.md) §二十二。
  ⇒ 谁要改这张库的结构，改 `app/models` 那份 metadata 才是通路（新增列走 `setup_db()` 里那段幂等 ALTER 补列），
  照 `alembic/versions/` 加迁移不会生效（那批迁移里还有 5 张表连 metadata 都没有，属待决的旧账）。

### 不用于

- ❌ 章节内容存储
- ❌ 索引数据存储
- ❌ Agent 会话状态（已由事件流承载）

## 十六、运行日志（诊断产物）

```
{USER_DATA_DIR}/logs/app_{date}.log       # INFO，每天轮转、留 30 天、旧的压成 zip
{USER_DATA_DIR}/logs/error_{date}.log     # ERROR，100MB 轮转、留 90 天
{USER_DATA_DIR}/logs/import_{date}.log    # 导入链路 DEBUG，10MB 轮转、留 7 天
{USER_DATA_DIR}/logs/app_json_{date}.log  # 仅 production，serialize=True
```

- 目录常量：`app/core/paths.py::LOG_DIR`；唯一写入方 `app/core/logging_config.py::setup_logging`
- **不是事实源**：删掉不影响任何数据，Agent 行为的事实源是 §六 的会话事件流
- 以前 `logging_config` 自己写 `Path("logs")`（进程相对）：从哪儿启动就落在哪儿。
  实测后果是 `backend/logs/` 攒了 237 个文件 49MB——大头是每次跑测试都往里追加一份。
  该目录连同同样进程相对的 `backend/data/`（68MB，bm25 / faiss / cursor_index /
  kuzu_novel_graph 等已删模块的落盘残留）一并清掉了。
- 容器部署要显式设 `USER_DATA_DIR`（`docker/docker-compose.prod.yml` 里设成 `/app`，
  日志才落在挂载的 `/app/logs`）

---

## 重要规则

### ✅ 必须遵守

1. 读取任何作品数据前先确认项目已打开（`project_context.is_project_open()`）
2. 文件/索引不存在时返回明确错误（`not_found()` / `fail(..., ErrorCode.NOT_FOUND)`）
3. 派生数据缺失时降级，或提示重建，**绝不返回凭印象生成的内容**
4. 返回结果时如实填写 `grade`（`FRESH` / `CACHED` / `ESTIMATED` / `STALE` / `EMPTY`）
   标识数据新鲜度——`ToolResult` **没有** `source` / `metadata` 字段，
   来源与可信度就靠 `grade` 与 `message` 表达，不要为一次性需求新增扩展口袋

### ❌ 绝对禁止

1. 编造数据
2. 硬编码项目路径或用户目录路径
3. 跨项目访问
4. 把索引当事实源（索引永远可删可重建）
5. 给一个派生事实另建第二处存储。图谱曾经同时存在于 `l1_index` 与 KuzuDB，
   中间没有对账：写端报错被吞、读端返回空图，停摆很久无人察觉。
   需要"另一种形状看同一份数据"时，写一个**现算的投影**，不要写一份副本
