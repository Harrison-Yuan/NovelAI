# NovelAI — AI 网文创作引擎：深度架构解析

**一句话定义**：面向商业化网文写作的单核 Agent 系统，用一个 LLM + 30 个工具（分属 3 个能力包），解决「AI 辅助写小说」这个场景中上下文记忆、Token 成本、写作质量、模型不可靠性四个核心工程难题。

> **文档状态**：v2.16 / 2026-10-28（v2.3 落在 2026-09-07，v2.4–v2.6 落在 2026-10，
> v2.7–v2.8 落在 2026-10-23/24，v2.9–v2.10 落在 2026-10-26，v2.11–v2.14 落在 2026-10-27，
> v2.15–v2.16 落在 2026-10-28）。
> 工具清单、执行模型、Prompt 装配与写作规则四处已按当前代码重写；
> v2.1 增补 §8.2 N20（并发与委派的地基，已解决）与 N21（过程折叠三份不权威）并收口 N8 口径；
> v2.2 记录 N21 **已落地**（四车道投影 + 委派三段演化，规格与实现进度见
> [docs/transcript-projection.md](./docs/transcript-projection.md) §9.1）与 N22（零读者代码清理）；
> v2.3 增补 N23（历史会话兼容层整条删除 + 会话 id 收成单一产地）。
> **v2.6（2026-10-23）：能力面重构 P1–P3** —— "垂直能力"从 `agent_system.json` 的散文里
> 搬出来做成可独立配置、可按需装载的单元（一条能力一个 JSON 文件，frontmatter 是 L1、
> body 是 L2），system 里那四处手抄的工具清单/流程副本全部归一为编译产物；
> `use_capability` 走三级渐进披露，激活态折自 `capability/change` 事件流并跨轮续期；
> 上下文段的挂载地从 `agent_node` 那份手写清单搬进能力声明，`plot_phase` 连同其
> 7 个无生产者的状态字段一并删除。定义、取舍与契约测试见
> [docs/harness-alignment.md](./docs/harness-alignment.md) §E4；§3.2 已按此重写。
> **v2.7（2026-10-23）：本机时钟立为唯一产地（N25）** —— 起因是作者问「几点啦」，agent 答
> "拿不到真实时钟，因此时间我不猜"。查下来那句**回答是对的、诊断是错的**：进程就在作者机器上，
> 是 `providers/builtin.py` 全文零处时间（模型拿不到任何"现在"），而它能看到四个口径不一、
> 一个都不说自己是谁的钟，外加一个自称统一上海时区、全仓零处 import 的孤儿模块。
> 新增 `current_time` 常驻段（注册表首位、只进动态上下文）、`app/core/clock.py` 收掉所有
> 给人读的时刻、孤儿模块删除；历史行不改写但必须说出来，说明只在真有旧行时说。
> 判据见 `backend/tests/test_clock_authority.py`（十四条，含两把从字符串匹配升到 AST 的尺子）。
> **v2.8（2026-10-24）：§E5 落地通道两半全落地（N24 收口）** —— **第一半只改文案**：resident 能力
> `chapter-dialogue` 正文新增 `[改动怎么落地]`、闸门回执、`_PENDING_ONLY_NOTE`，
> 都把"作者那次同意长在**那一章编辑器顶部**（「全保留」/ 逐处 ✓）"说出来；
> 顺带说出可达性事实（那根操作条只在打开那一章且有待审项时才渲染 ⇒ 没打开就没有按钮）。
> **第二半把那条通道本身补上**：采纳逻辑从端点抽成唯一落地实现
> `services/chapter/proposal_landing.py`（契约 1 —— 按钮与工具走同一段代码，不许有第二种落法）；
> 作者发消息时勾「同时保留本章 N 处待审改动」，由**传输层在会话锁内**把当时悬着的那一批快照成
> `user/message` 上的一次性凭据；零参数工具 `land_pending_proposals` 只落那份快照 ——
> 模型既传不进范围，也替作者点不了头。前端开关默认关闭、一次一投。
> 判据 `tests/test_pending_channel_disclosure.py` 9 条 + `tests/test_pending_landing.py` 14 条（T1–T8）——
> 断的是**渲染后的 system** 而不是源文件里那行字（与「注册 ≠ 挂载」同族），
> 且新增两条本轮自己咬出来的教训：① **文案里念的把手名必须对得上盘上真有的控件**
> （我第一版写"点「保留这一处」"，那是从前端注释抄的，界面上逐处只有图标、没有这四个字）；
> ② **第二半让第一半那句话当场变成谎** —— 它写"点头都在对话框**之外**"，而新增那枚勾选
> 就长在对话框里（`ChatInputBar.tsx`）。文案不会编译报错，判据也只钉"这句话在场"钉不出"还真"，
> ⇒ 三处文案全改写，并补第 9 条反向判据（"都在对话框之外"这句不许回来 + 认前端真的在渲染那枚开关）。
> 代价记一笔：静态 system **+724 字**（4224 → 4948，第一半 516 / 第二半 208），
> 字节每轮稳定所以不碰缓存命中。
> **v2.9（2026-10-26）：§E6 创作认知层第一刀（N26）** —— 起因是一个更根本的问题：agent 自己知不知道
> 怎么写网文。实读结论是常驻上下文里管创作的只有三行工序，而**观测那一格整条链断在中间两道手上**：
> 提取提示词要 `emotional_engine`，schema 没这一格（Pydantic v2 **静默丢多余键**）、两道落盘白名单
> 都没点它，真实作品 11 份 L1 **零覆盖**，而 `analyze_structure` 照读不误，把「从没测到」印成
> 「**高强度章节: 0 章**」。本轮补 schema + 两道白名单 + 读侧**覆盖率申报**，并把作者给的口径
> 「**情绪优先级绝对高于文笔**」落进常驻能力正文新增 `[情绪优先]` 一节（**期待感 / 爽感 / 危机感 /
> 代入感**，四项一项都不推动 = **无效内容**）。落地时当场撞见第二处病灶：创作判据用的词与观测落盘用的
> 词是**两套互不相交的枚举** ⇒ 合为一套，且这条认知**刻意放在 `{% if not delegated %}` 之前**（子 Agent
> 同样在写正文）。代价：静态 system 两支各 **+640 字**（主 4948 → **5588**、子 3843 → **4484**）；
> 判据 **17 条**（`tests/test_l1_extraction_contract.py` + `tests/test_emotion_priority_doctrine.py`），
> 其中封条自己写宽过两次，两次都**升尺子层级**（AST 认接收者 / 认调用形状）而没有放宽判据。
> 规格与未完成项见 [docs/harness-alignment.md](./docs/harness-alignment.md) §E6。
> **v2.10（2026-10-26）：§E6 第二刀——让「强制」与「只读」两句话各自成真（N27）** —— 先扫
> 7 份会话事件流（当晚记成 9 份；`read_file` 348 次，血缘去重后真值 274 —— 订正见 N28。
> 三个 `*_fork` 会话按动作序列去重）：正文级轮次里只有
> **27.3%** 在本轮读过工艺料，而读过的 **6/6 全是先读后写** ⇒ 病不在时机在触发；`rules/`
> （措辞「**强制**规则文件」）被读 13 次 vs `refs/`（「**按需**」）5 次 ⇒ 那个词真在改变行为，
> 而全仓没有一处代码知道这一轮读没读过 ⇒ 那句措辞零背书。落地：`services/craft/loading.py`
> 把"本轮读过哪些料"收成**事件流的纯投影**（不新建第五份清单），四条写正文出口**尾部**挂提醒
> （含 `_review_gate`——实测 90% 的章节写入走那条 pending 路），"这一章适用哪几份"**读盘上
> `activation.chapter_range`** 而不是在代码里另抄一份。顺带修两处潜伏的谎：13 份 `refs/*.md`
> 自述的加载路径走不通白名单（改真通道 + 判据要求**真解析器**解析到它自己）；那句「内置知识库
> （只读）」以前只有 `json_edit` 拦得住 ⇒ **变异验证时当场把 `rules/rhythm_control.json`
> 覆盖成了 `{}`**（已恢复），这条不是推论。判据 22 条（T11–T21）；两支各 +87 字（现量 5675 / 4571）。
> ⚠️ 一条**被证伪的假说**登记在 N27 里：那行错的自述路径**不是**漏读的成因。
> 同批订正 §5.3 那段过期两代的引用（`writing_rules_text = ""` 已不存在、`REFS_DIRS` 与那份索引
> 的归属都写错了地方），并把 N6 从"零读取方"改成"接了 1/4 个维度"。
> **v2.11（2026-10-27）：§E6 第二刀·补——把 27.3% 变成可重算的读数，顺手抓出三格虚高（N28）**
> —— 第二刀交付时登记的那条"没做的事"（"装载率本身没有读数下家"）补上了：
> `services/analytics/craft_loading.py` 把同一批原料折成投影，下家是
> `scripts/report_craft_loading.py`（现算不落盘、读者是造系统的人，与 §6.13 那一族同形），
> 判据 18 条 T22–T33。三条设计：**存原料不存数**（率全是现算属性，分母为 0 时 `None` 不是 `0%`）、
> **配对与目录不重做**（`call_id` 配对只许走 `transcript.fold()`；跨会话读事件流复用
> `decisions.session_events`，那个目录在仓里已被四处各拼一遍，统计层再拼就是第五处）、
> **射程不同的动笔分开数**（`create_chapter` 不过审阅闸门，实测 9 次建章 0 次停在待审）。
> 用血缘头 `boundary_seq` 去重之后，**精确复现**了第二刀那晚按动作序列手工去重的 22 轮 / 6 轮
> （两条独立路子对上同一个分母），并因此抓出当年登记的三格虚高：`read_file` 348 → **274**、
> `rules/` 13 → **9**、`refs/` 5 → **3**，闸门射程内的待审率 90% → **87%**。
> **结论一条没变**，但绝对数错着写进了设计依据 —— 探针没有判据替它兜底，登记 N28。
> ⚠️ 这条提醒的**疗效仍是零样本**：`REMINDER_MARK` 在事件流里出现 0 次（昨天才提交，之后没有
> 真实会话跑过），读数目前只有基线价值。本刀不动常驻上下文（当时两支 5675 / 4571；v2.12–v2.13 起 5677 / 4573；v2.14 起 5815 / 4711）。
> 会话过程的呈现重构规格见 [docs/transcript-projection.md](./docs/transcript-projection.md)。
> **v2.12（2026-10-27）：§E6 第三刀·第一口——内容层不是"重复"，是互相打脸（N29）** ——
> 有了读数之后才敢实读 16 份料，读出来的不是登记过的"双产地"，是**同四组数互相矛盾**：
> 钩子密度四个产地（rules 每 **500** 字 / refs 爽文 **3000** / 情感文 5000 / 起点 3000 / 番茄 1000，
> 最大差 6 倍，作者定形 500 是拍的）；章尾禁止清单三个产地且**条目互不重合**（`deslop_chapter`
> 在真实流里被调 36 次，它检的 5 类以前是自己起的口径 ⇒ 模型自检说没问题、工具报出问题，
> 两份都说自己在判同一件事）。另两处更硬：**料指示模型去读不存在的东西** ——
> `golden_three_chapters` 要给的六个「评分维度（1-10）」全仓零命中，
> `rhythm_control` 的「情绪张力值指南」指的 `tension_level` 生产者早已整块删除（§5.3 自己就记着）。
> 收法：题材分档落进**被读的那一族**（`rules/` 9 次 vs `refs/` 3 次，零读者的料不配当产地）、
> 章尾清单唯一产地 = `golden_three_chapters` 且 deslop 的 label 必须是它的**子集**、
> 六维删除、四档策略保留但明说"这个数系统不给你"并指向 `analyze_structure` 那条真路。
> 代价说清楚：**单一产地会让产地变长**（`rules` 的 content 1603 → **2072** 字），
> 副本看着省字，代价是两处数字各说一套。常驻只涨 2 字（5677 / 4573，一行措辞也进账）。
> 判据 9 条 T34–T37，四组变异各撤一次、五条当场红。**没做**：10 份零读者料的去留、
> show-dont-tell 两份的合并（两边各有对方没有的内容）、deslop 其余五组词表的对应关系，
> 以及一条更严重的债 —— 第二刀那条提醒只数 `rules/`、对 `refs/` 不提，
> 它治好了"强制"的谎，同时把 `refs/` 的零读者状态**制度化了**（N29 后半，属下一口）。
> **v2.13（2026-10-27）：§E6 第三刀·第二口——产地必须自足，词表与标尺的射程扩到整棵 `app/`（N30）** ——
> 这一口一半在收**上一口自己造的倒退**：把「每 500 字一个钩子」换成「每 3000 字至少 1 个 **B 档**钩子」
> 数是对的，可 B 档的定义留在 `refs/hooks-chapter.md` 里，而那份实测被读 **0 次**（"平台线为准"押的三份
> `rubric-*.md` 也全 0 次）⇒ 那三条密度线**没法执行**，**比原句更严却更不可用**，而当时判据全绿。
> 顺着标尺又查出两把尺并存：`refs/short-writing-workflow.md` 要「情绪强度（-9 ~ +9，虐为负）」，
> 观测侧 `intensity` 是 **1-10 不带方向**；再往下是一支**活代码** —— `write_short_story` 的四个
> `emotion_target` 存的正是第一刀换掉的旧观测枚举，**工具每被调一次就送一套系统已不用的词回模型眼前**，
> 而第一刀的 `STALE` 封条只在三处**已知产地**的局部扫，看不见它（**换了词表 ≠ 清了词表**，
> 与「注册了 ≠ 挂载了」同一条教训换了对象）。作者定形三处：档位定义与每章底线**收进产地**、
> 平台线改成"你读它之前它对你不存在，要用先 `read_file`"、旧枚举**全换成四感**且**数字整条去掉**。
> 契约 21–23，判据新增 7 条 T38–T41（五组变异各撤一次七条当场红），另有**两把尺子升了层级而不是放宽**
> （`STALE` 扩到整棵 `app/`；`D3` 的锚从"字样出现在哪些文件"升到"谁抄了判据本体"，因为契约 18 要求的
> **指路**必然让字样多出来）。**这口的代价全在按需那一侧**（`rules` content 2072 → **2288**、
> `refs` 12037 → **12748**），**常驻两支 ±0**（5677 / 4573）—— 见 §3.2 第五笔与 §5.3 第二段定价。
> **没做**：料的去留、`opening-design` 那处 500/300 的去留、`hooks-suspense` 的「悬念五级 + 章型」
> （同族更弱，登记不修），以及最贵的 **E 条装载机制**（提醒只点名 `rules/`）。
> **v2.14（2026-10-27）：§E6 E 条·第一小口——把「按需」那句也改口，并给那条门槛安上分母（N31）** ——
> E 条是这三刀最贵的欠账，作者选定这一口**只改措辞不碰机制**（机制改完同样无法验证 —— 疗效仍 0 样本；
> 而"那句是不是真话"当场能验）。两件事：① `[写作参考]` 那句「按需 read_file」一直是零背书
> （第二刀只给隔壁那句「强制」装了产地），而它比"强制"更容易被信以为真因为它听起来无害 ——
> 盘上没有任何一处统计 refs 的装载，于是模型说「已按写作参考检查过」时没有一处能否证。
> 改口成：**refs 系统不数**、盘上没有凭据，真读了某份就**报出文件名**让作者去核。
> ② 那条「上线后读规则率 < 50% 再谈'由代码替它读'」的门槛**缺的不是阈值而是分母的产地**：
> 基线 22.7% 看着已低于 50%，可那全是提醒出现**之前**的行为（上线后 0 轮）⇒ 拿基线触发它 =
> **拿基线当疗效**（「拿愿望当结论」的镜像面）。现在读数那行按 `first_reminder_ts` 切段，
> **没样本时输出"不具备评估资格"**、`--json` 里 `reassess_triggered` 给 `None` 不是 `False`。
> 契约 24–25，判据 T42 + T43 两条，五组变异各撤一次各红一条。⚠️ 这笔账形状特殊：
> 那三行进的是**每轮都付的前缀**，两支各 **+138 字**（**5815 / 4711**）——
> **给"没人统计"说句真话，比补上那个统计更贵**（与 v2.13 那口正好相反，见 §3.2 第五、六笔）。
> **机制那一半仍未做。**
> **v2.15（2026-10-28）：§E6 镜子读数——自我评估到底有没有发生（N32）** —— 动「料的去留」之前先插
> 一口**零副作用**的读数：`craft_loading.py` 加第四格，把「动笔的那些轮里同轮有没有调过分析类工具」
> 折出来。名单**现拉自注册表** `ToolCategory.INSPECT`（我上一轮凭记忆列的镜子里那个
> `consistency_check` **根本不在 30 个工具里**），四档并集必须==全集（判据 + 读盘各核一次）、
> **只有回执 `ok` 算照过**、名单拉不到时那一格**拒绝读数**。实测（61 轮 / 动笔 22）：稿级
> `deslop_chapter` **50.0%**、书级 `analyze_structure` **0.0%**（全量也 0 次）、索引基建 **47 次**。
> 两条硬收获：① **造料≠回看** —— L1 被生产 35 次、被聚合读回 0 次；② 0 次的成因当场翻出来 ——
> `analyze_structure` **已挂在能力白名单上**（不是"注册了≠挂载了"那一族），差别在**指路住在哪一侧**：
> `deslop` 那句在**常驻**工作流，`analyze_structure` 那两处在按需侧（`rules/rhythm_control.json`
> 被读 2 次 + `cross-chapter-audit` 正文），而 `use_capability` 61 轮**只被调用 1 次**。
> ⇒ **写在按需侧的指路，被走概率的上界就是那一页被展开的次数**（契约 27）—— 这作废了 N29 记的
> 一笔"已交付"。判据 T44–T47 共 8 条，九组变异全被杀；**常驻前缀一字未涨**（与 v2.14 那笔方向相反）。
> **v2.16（2026-10-28）：§E6 第三刀·第三口·第一小口——料的去留开工，删掉第一份零读者的料（N33）** ——
> 作者三处定形：`refs/show-dont-tell.md` **整份删除**（不与 `rules/show_dont_tell.json` 合并，
> 那三块独有内容随文件消失、只能从 git 取回）、句长阈值 3-8/8-15 **整条去掉**（"当初拍的"，
> 我给的"收进产地"被否）、短篇那族他没选我给的任何一个形状而是反问**要不要分层认知库**
> （通用/长篇/短篇/类型）⇒ 这一口只做最小后悔动作（钉等值封条），分层另立决策。
> 两件现场病：① 删料那一刻撞上**自己的悬空引用** —— 常驻正文那行「电影级微观视角:
> `refs/show-dont-tell.md`」当场指向不存在的文件，而全仓只有**工具名**有存在性封条、
> **料路径没人核对** ⇒ 契约 29 + 判据 T48（扫模型可见面，且带**反向自核**：尺子必须抓得到人造的
> 悬空引用，否则它退化成立刻全绿）；② 契约 28 是本仓**第一次给"一个口径一个产地"开例外**
> （三消费者互不可见时允许副本，条件 = 等值封条 + 每侧当场承认自己是副本并指出执行者）。
> 代价**头一回是负的**：两支各 **−51**（**5764 / 4660**，§3.2 第八笔），`refs` 12748 → 11846（12 份），
> 内置知识库 16 → **15 份**、零读者 10/16 → **9/15**。⚠️ 方法论一条要记：第一版变异脚本
> **没在每组之间还原文件**，于是"九组全被杀"里有六组是**假归因**；另有两条变异第一版本来存活
> （封条无正例、副本声明锚太松）—— 补完才是真的零存活。判据 T48/T49 各 2 条。
> 工程基座（EventBus / R1 事件溯源 / R2 实时感知 / R3 差分 / E3 能力包）的编号定义与完成度见
> [docs/harness-alignment.md](./docs/harness-alignment.md)。
> v2.5：**决策①改判（平台出 key → BYOK，用户自带 key 直连厂商）**——它只动"模型调用怎么走"这一层，
> 本文的 Agent 架构、工具面、事件溯源那几章**不受影响**；受影响的是"推理网关"相关的表述，
> 顶部那条 ⚠️ 已就地标注。改判账目与新施工次序见 launch-checklist v3.0，本文不另写一遍。
> v2.4：关键代码索引补 `services/analytics/decisions.py`，并改掉过期两代的"`BUILTIN_SECTIONS` 7 段"
> （当时 10 个注册项 / 8 项挂载；v2.6 起挂载地改由能力声明，注册项与挂载项等集）；
> **新增一份与本文并列的执行清单**——
> [docs/launch-checklist.md](./docs/launch-checklist.md)（上线运营待办，含 2026-10-13 钉住的
> 三个前提：~~平台出 key~~、~~本地作品 + 云端推理网关~~、桌面单机形态）。
> ⚠️ **前两个前提已于 2026-10-14 改判**（清单 v3.0）：换成 **BYOK——用户自带 key、桌面直连厂商**，
> 平台代付降级为以后的一档。**代码目前还是网关形态**（第 1/2/3a/3b/3c 格已落地），
> 所以本文里凡提到"模型调用经网关"的地方描述的是**当前实现**，不是目标上线形态；
> 改判的账与新的施工次序（b1/b2 两格）只在 launch-checklist 那份文档里维护，别在本文另写一遍。
> ⚠️ 本文 §8.2 的 N 系列是**架构自检**，不覆盖账号、计费、鉴权、部署这四层——
> 那四层的缺口清点在 launch-checklist 里。**这里不写"几条已解决"**：处置计数每轮都在漂
> （v2.4 写 23 条、v2.6 起就 24 条），要现状就读那张表的处置列，别信一个副本数字。

---

## 第一章：核心架构 — 为什么是「单核 Agent + 原子工具」？

### 1.1 从 v2 到 v3：一次架构上的减法

v2 架构（已废弃）采用了当时主流的 Supervisor + Subagents 星形拓扑：

```
START → intent_router → Supervisor → LoreKeeper / Ghostwriter / Architect / Polisher / IDE Editor → END
（11 个节点，~40 个工具）
```

这带来了三个无法解决的问题：
1. **每个 Subagent 需要独立的 System Prompt + State Schema** — 修改一条写作规则要改 5 个地方的 Prompt，且任意 Agent 的 Prompt 更新都会破坏 DeepSeek 的**前缀缓存**（Prompt Caching），导致后续请求全部缓存 miss，成本翻 10 倍。
2. **意图路由是硬编码的假智能** — Router 根据关键词决定调用哪个 Subagent，但在"润色第三章"和"重写第三章"之间，真实语义差异不足以让 Router 做正确判断，经常路由错。
3. **上下文在多 Agent 间割裂** — 每个 Subagent 只能看到 Supervisor 过滤后的上下文摘要，Ghostwriter 看不到 LoreKeeper 刚查到的角色设定，除非显式通过 State 传递。

v3 架构的解法——**不给 LLM 预设路径，给它工具让它自己走**：

```
用户输入 → AgentRuntime.run()
             └─ 后台任务: agent_node()  ← LLM + 26 工具循环（最多 20 轮）
             └─ 前台透传: SSE 队列（token 级流式）
```

**连图都没有了**：v3 早期仍是 LangGraph 的 `START → agent_node → END` 两节点图。当图退化成一条直线后，图执行引擎只剩下负担，于是被 `runtime.py` 的 `AgentRuntime` 取代——`agent_node` 是一个纯 async 函数，Runtime 只做三件事：创建每轮状态、后台跑 `agent_node`、把 SSE 队列的产出透传给前端。原文档为 LangGraph 辩护的三条理由（`interrupt()` / Checkpoint / SSE）现在全部由更轻的机制承担，见 §7.1。

**为什么一个循环就够了**？因为工具调用循环的本质就是选择 → 执行 → 观察 → 再选择的自然循环。LLM 在一个循环里自己决定用什么工具、按什么顺序——不需要 Supervisor 帮它决定。这就像 Cursor/Claude Code 的架构：不给 LLM 预设 Agent 分工，只给文件读写搜索执行四个能力，LLM 自己会编排。

### 1.2 工具的选取原则

对标 Cursor 的原子化工具设计，每个工具只做一件事，做到极致。当前 **30 个工具**（实跑值，
2026-10-24：`auto_load_tools()` 返回 30 = `core 20 + knowledge 8 + web 2`；第 30 个是
§E5 第二半的 `land_pending_proposals`；复跑命令见
`docs/backend-guardrails.md` §实跑校验命令）按**能力包（skill）**与**类别（category）**两个维度分布：

| skill | 数量 | 位置 | 职责 |
|-------|------|------|------|
| `core` | 20 | `app/tools/atomic/` | 文件读写、建章、检索、目标、任务、读故事状态、委派、装载能力（`use_capability`）、JSON 编辑、落地待审改动（`land_pending_proposals`） |
| `knowledge` | 8 | `app/tools/knowledge/` | L1 提取、索引状态、正文检索、结构分析、反向导入、扫榜、去 AI 味、短篇规格 |
| `web` | 2 | `app/tools/web/` | 外部信息获取 |

> 注意 `knowledge` 里**没有图谱工具**：图谱是 HTTP 端点现算的 L1 投影（§6.5），
> Agent 读图谱数据的路径是读 `l1_index/*.json`，不是调一个图谱工具。
>
> 同理**没有"写账本"的工具**：`update_story_state` 已随账本改成 L1 投影而删除
> （派生数据不许有第二个写入方）。模型要改剧情就写正文，索引跟上账本就是新的；
> 要改设定就走世界圣经。见 `docs/creation-scenarios.md` §5.1 律一。

category 维度（`tools/base.py:32-39` 声明了 7 类，实际用到 6 类，含义照抄源码注释）：

| category | 数量 | 源码注释 |
|----------|------|---------|
| `read` | 12 | 只读查询，可随意并行 |
| `mutate` | 8 | 修改数据，需审批 |
| `inspect` | 6 | 检查/预览，安全但耗时 |
| `search` | 2 | 搜索（`search_chapters` 正文关键词 + `web_search` 联网） |
| `interact` | 1 | 人机交互（需用户确认的请求）→ 只有 `task_done` |
| `run` | 1 | 启动流程，高风险 → `spawn_subagent`（此前一直是 0，它是第一个） |

> ⚠️ 这两张表与下面那份清单在 2026-10-24 一起按实跑重排过，因为**它们都已经漂了**：
> category 表合计 27 而当时实跑 29（`inspect` 多算了一个 `write_short_story`，
> 它在源码里标的是 `READ`；`read` 少算了两个）；那份"完整清单"更糟 ——
> **`use_capability` 与 `read_asset_version_diff` 两个工具压根没列进去**。
> 而 §3.2 记着 P1 之前实测到的正是同一种病："注册表 28 个工具…那份手抄清单里没有
> `read_asset_version_diff`——它注册了、有 374 字定义，清单里一个字没有"。
> **同一条教训在同一个文件里被记下、又被犯了一次**：那次删掉了手抄清单本身，
> 但这一节还留着一份"完整清单"，它同样是副本，同样会漂。
> 所以本节的数字现在全部来自一次 `auto_load_tools()` + 按 `skill`/`category` 分组，
> 复跑命令见 `docs/backend-guardrails.md` §实跑校验命令。

值得注意的是 category 与审批是**解耦**的：`mutate` 的注释写着"需审批"，但 8 个 mutate 工具的
`approval_required` 全是默认值 `False`，唯一置 `True` 的是 `web/read` 的 `web_fetch`。
`approval_required` 现在**有读取方**（`registry.install_builtin_policies()` 装的审计策略），
但**仍然不产生拦截**——audit-only 只记一笔 WARNING 后放行，所以它今天既不是开关也不护栏；
见 §8.2 N8。

> 新加的 `land_pending_proposals` 也标 `approval_required=False`，这不是疏漏：
> 它的"审批"由**作者那条消息上的凭据**在代码里核对（§E5 不变量 1），
> 而不是由这个今天只记不拦的旗标（N8）。凭据不在 ⇒ 工具直接拒绝并说明原因，
> 走不到"要不要拦"那一步。

完整清单（实跑可得，校验命令见 `docs/backend-guardrails.md`）：

```
core/read      read_file  glob  grep  read_goal  query_job
               read_story_state  read_chapter_version_diff  read_asset_version_diff
               sequential_thinking  use_capability
core/mutate    write_file  edit_file  create_chapter  json_edit  create_goal
               update_goal  submit_job  land_pending_proposals
core/interact  task_done
core/run       spawn_subagent（委派一个独立上下文的子 Agent，one-shot）
knowledge/read      write_short_story
knowledge/search    search_chapters
knowledge/inspect   index_status  extract_chapter_l1  analyze_structure  deslop_chapter
                    reverse_import  scan_market
web/read       web_fetch（唯一 approval_required=True 的工具）
web/search     web_search
```

> `sequential_thinking` 是 LLM 的结构化思考草稿（把推理拆成编号步骤、可分支可修订），本身不调模型，
> 在 `sequential_thinking_tool.py` 中显式声明为 `category=ToolCategory.READ`。

一次典型创作任务的工具使用路径：

```
轮 1: read_file(L1_202) + read_file(chapter_00202.md, tail) + read_story_state()
         ↓ 并行发出（asyncio.gather），3 个操作一轮完成
轮 2: create_chapter(标题, 正文) → 回传 chapter_id 与路径
         ↓ 新章必须发号（编号、文件名投影、顺序位置都在 chapters.json 那一侧）；
           改已有章才用 write_file / edit_file，写正文同时自动调度 L1 提取
轮 3: deslop_chapter(chapter_00203) → task_done()   ← 主出口；若需用户拍板，直接把问题写进本轮回答文本
```

这就是最短路径原则的落地。工具数从 8 涨到 27 的增量（goal、job、story_state、版本差分、结构分析、索引状态、建章）都是**新增能力面**，不是在旧工具上加参数——判断标准见 §7.3。

---

## 第二章：上下文记忆的工程解法（核心难点）

AI 写网文和 AI 写代码的最大区别：**代码每行是独立的，网文的每一章依赖前 50 章的角色关系和伏笔**。这意味着上下文管理的难度不在工具循环内部（每轮几 K tokens），而在**跨会话、跨章节的长期记忆**。

### 2.1 三阶流水线（L1 工作台 → L2 压缩 → 交接）

这是我们对标 Cursor/Claude Code 2026 标准的上下文预算管理方案。

**第零阶：工具结果入链前的收口（spill）**

不属于"压缩"，因为它在任何压缩发生之前就决定了一条结果能占多少字。详见 §3.3：
装得下原样进，装不下留头尾 + 把本次输出全文落到 `.novelai/tool_outputs/` 并回一个可续读的路径。
这一层是**字节**判据（字符数），后面几层才按 token / 码点判。

**第一阶：L1 工作台**

逐字保留最近一段完整的 tool_call + tool_result 消息对，额度是窗口的 16%。装不下的最旧轮次被"滑出"——不是丢弃，而是进入 L2 压缩缓冲池。

配置在 `message_compactor.py` 的常量区：
```python
L1_TOKEN_RATIO = 0.8          # 消息量达窗口 80% 才开始滑出（对齐 harness thresholdRatio）
L1_RETAIN_TOKEN_RATIO = 0.16  # 逐字保留额度 = 窗口 16%（对齐 harness retainRatio）
L2_EVICT_BUFFER_MIN = 2       # 累积 N 个被驱逐轮次后触发 L2 压缩
```

**保留额度按 token，不按轮数。** 以前是 `L1_KEEP_ROUNDS = 4`，而一轮可以是 20 字的确认、
也可以是 4000 字的整章正文，两者相差两百倍——"保留 4 轮"名义上是预算，实际和真实占用
无关：连着几轮长正文就爆窗，短问答又白留一堆空位。切点只落在轮次边界上（绝不劈开
assistant 的 tool_calls 与它对应的 tool 结果），且**至少保留最新一轮**——一轮内部没法
再安全劈开，硬切只会造出孤儿 tool 消息。

**第二阶：L2 压缩池**

当被驱逐的轮次累积到 2 轮时，调用一次 Flash LLM 将它们蒸馏为短摘要。这是**成本控制的精髓**——Flash 模型每 token 的价格是 Pro 模型的 1/10，而摘要任务恰好不需要 Pro 的推理能力。

```
输入：round_3 的 "grep('张三')→找到 5 处→read_file(L1_203)→摘要..."
输出：≈ 为了确认张三上一章的结局，查阅了第 203 章 L1，发现他已经离开宗门
压缩比 ≈ 20:1（~800 tokens → ~40 tokens）
```

压缩比如此大的原因是工具调用过程的**元信息**（工具名、参数、调用顺序）对后续推理几乎无用，唯一有价值的是**最终获取到的信息**。

**第三阶：交接（Handoff）**

当总 tokens 超过上下文窗口的 85% 时，触发交接协议：

1. Flash LLM 将当前消息列表蒸馏为「交接协议」（包含任务目标、已完成进度、关键发现、下一步）
2. 清空消息列表，只保留 System Prompt + 交接协议
3. 新实例从交接协议恢复执行

```python
HANDOFF_TOKEN_RATIO = 0.85    # 触发交接的压力比例（唯一判据）
```

**判据只有压力一项。** 以前还要求"轮数 ≥ 15"，可它挂在当时的 `MAX_TOOL_ROUNDS = 20` 帽下——
能冲到 85% 压力的对话几乎不可能已经跑了 15 轮（一两个超大工具结果就够了），所以那道闸看着
存在、实际从不落下。轮数不属于压力，两件事不该乘在一起。

**关键细节**：DeepSeek V4 的 `context_length` 配置为 1,000,000，全部阈值都按这个窗口取比例。
 早期版本曾有 `context_length = min(配置值, 128_000)` 的硬上限（理由是"超过 128K 后质量显著
 衰减"），已随 V4 官方 1M 配置移除，**且不再恢复**。三条依据：

 1. DeepSeek 自己的 harness 给 `deepseek-v4-flash` 配的就是 `DEFAULT_CONTEXT_WINDOW =
    1_000_000`，出厂 bundle 里没有任何 `modelPolicies` / `thresholdRatio` 覆盖——官方用法
    就是 0.8 × 1M。
 2. 当年那条上限的书面理由是**可达性**论证（"0.85×1M=850K 才触发交接，实际交接永远不会
    触达"），不是质量测量；那个问题已经由"删交接的轮数条件 + 抬轮次帽"从别处解掉了。
 3. 估算器不低估中文：真实正文实测 cl100k ≈ **1.47 token/汉字**，tiktoken 缺失时的降级
    路径也按 1.5 计。两条路径的偏差**恒为正**（中文 +2%、英文 +12%）——最坏是早压一点，
    不会反过来撞穿窗口。

 但"没有长上下文的质量实测"这一点仍然成立，所以对策不是在前面猜一个信任长度（猜小了白白
 丢上下文），而是**信错了能自愈**：

```python
MAX_OVERFLOW_RECOVERIES = 1   # agent_node.py，对齐 harness maxOverflowRetries 默认值
```

provider 回 400 且响应体是"超出窗口"时，`compact_after_overflow()` 不看阈值、逐字保留
额度按 0 给，只留「头部 + 最新一轮」，重发本轮一次；压不动就返回 `False`，把原始错误
如实交回，绝不原地撞第二次。前提是"超长"能和"参数非法/内容审查"分得开——为此把
`ContextOverflowError` 做成了类型化异常（判据 `looks_like_context_overflow`，锁死在 400）。

### 2.2 抗注意力漂移：最近回复锚点

"续写第 202 章"——5 轮后 LLM 在读第 206 章的 L1；用户回一句"改掉吧"，模型去 30 轮之前找指代对象。这是 Lost in the Middle / context rot 的表现。

v3 的解法不是周期性重注入任务文本（早期设计过"每 4 轮注入 🎯 你的当前任务"，已废弃——它会把动态内容塞进本应字节稳定的前缀里，反而破坏缓存），而是在 `build_messages_for_deepseek` 中做一次**零语义解析的原文回显**：

```
从 history 反向找到第一条有实质内容的 assistant 回复（跳过 ⚙️ 工具执行摘要）
→ 截断到 1200 字符
→ 作为独立 user 消息，紧邻当前指令之前注入：
  "## 你最近一次回复（用户用指代词如"第二项/你说的那个/要改"回复时，
    默认指的就是这条回复中的内容，直接据此执行，不要回看更早的对话）"
```

两个关键细节：
- **跳过 `⚙️` 前缀的工具摘要**——否则用户的"需要/第二项"会误绑到工具执行记录上。
- **放在窗口尾部**——不侵入 history 段，前缀缓存仍然命中。

### 2.3 消息优先级与缓存前缀的同构

解决「LLM 分不清历史记录和当前指令」的问题，同时让 DeepSeek 前缀缓存尽可能长。两个目标靠同一个排序达成：**稳定的往前，变化的往后**。

```
① system      静态 System Prompt（角色 + 工具描述 + 规则，零动态变量）
② history     "--- 以下是对话历史（供参考上下文，不需要重复执行其中的工具）---" + 逐条消息
③ user        "## 当前上下文" + 动态上下文（仅 current_context 最小锚点）
④ user        最近回复锚点（见 2.2）
⑤ user        🔴 当前指令：{user_input}      ← 永远是数组最后一条
```

实现约束（`app/llm/prompt_cache_utils.py`）：
- `reasoning_content` 在工具轮次的后续所有请求中**必须回传**，历史重建时不得剥离，否则 DeepSeek 400。
- 只丢弃 content 为空的 `user` 消息；空的 `assistant`（可能带 `tool_calls`）与空的 `tool`（靠 `tool_call_id` 配对）必须保留，否则工具消息链断裂。
- 消息链合法性由 `tool_runner.sanitize_messages_for_api()` 兜底清理（孤儿 tool 消息、空 `tool_call_id`、未配对 `tool_calls`）。

---

## 第三章：Token 成本控制的工程细节

### 3.1 DeepSeek 前缀缓存是核心经济基础

DeepSeek V4 的**自动前缀缓存**是整个系统 token 成本控制的基石。原理：LLM API 会缓存请求的前缀，下一次相同前缀的请求只需要计算增量部分的成本。

**命中前的缓存命中后成本 = 首次的 10%**。

我们以此设计了消息结构：

```
请求 N:   System Prompt (静态) + Dynamic Context + User Input + History
          ↑ 命中缓存区域           ↑ 未命中区域（小）
请求 N+1: System Prompt (静态) + Dynamic Context + User Input + History + Tool Results
          ↑ 命中缓存区域                        ↑ 未命中区域（新增部分）
```

关键约束：**System Prompt 必须是纯静态的**。任何动态内容（如当前章节号）都不能放在 System Prompt 里，否则会破坏前缀匹配。

我们把 Dynamic Context 放在 User Turn 中（每个请求都会变化），System Prompt 保持完全不变。

### 3.2 System Prompt 的存放与压缩

**存放**：System Prompt 不写在代码字符串里，由 `app/prompt_registry/` 统一管理。资产文件
`prompts/agent/agent_system.json` 是**双段格式**——前 9 行是 JSON 头部（`id` / `version` /
`assembles_capabilities` / `metadata`），其后原样拼接 Jinja2 模板正文：

```
{"id": "agent.system", "version": "v3", "task_type": "agent_general",
 "assembles_capabilities": true, ...}

{% if delegated %}…子 Agent 身份…{% else %}…主 Agent 身份…{% endif %}
[核心准则] …[思考/输出协议] …
{{ capability_catalog }}      ← 能力目录（L1），由 prompts/capabilities/*.json 编译
{{ capability_bodies }}       ← resident 能力的正文（L2 常驻的那一份）
```

渲染链：`get_prompt_registry().render()` → 先 `_assemble_capabilities()` 编出
（L1 目录文本, 能力表）→ 填进 `TemplateContext` → `render_jinja_template()`。
v3 起模板里**不再有 `{{ tool_descriptions }}`**：工具的名称/参数/用法只在
`Tool.description` 里写一次、由 `tools` 数组递达模型，system 里那份手抄 `[工具]` 清单
是它的第二份副本且已经在漂（P1 前实测：注册表 28 个工具的定义合计 5218 字，那份约 3K 字的
手抄清单里没有 `read_asset_version_diff`——它注册了、有 374 字定义，清单里一个字没有。
今天 30 个工具的定义合计 **5966 字**，序列化后的 `tools` 数组 **17070 字符**，均实跑）。
详见 `docs/harness-alignment.md` §E4。

上下文段由 `providers.BUILTIN_SECTIONS` 提供 **11 个注册项**（`current_time` /
`chapter_context` / `story_so_far` / `character_state` / `recent_summaries` /
`outline_context` / `current_context` / `quality_debt` / `style_baseline` /
`index_coverage` / `foundation`），
而真正进不进上下文由能力 frontmatter 的 `context_sections` 声明、经
`PromptRegistry.mounted_context_sections(active)` 取出：**resident 能力 ∪ 本轮已激活能力**
的并集，顺序取注册顺序（激活顺序不改变请求字节）。今天 resident 那条
（`chapter-dialogue`，长篇创作与修订）认领了全部 11 段，所以**注册项与挂载项等集**——
这不是巧合，而是判据：`tests/test_capability_registry.py::test_no_section_is_registered_without_being_claimed`
断"注册了却没被任何能力认领"的集合必须为空。挂载判据本体是纯函数
`capabilities.select_context_sections()`，用合成能力覆盖"激活新增一段"这条现实里
选不到样本的分支。

> `current_time` 排第一是有理由的，也是**有红线**的：它是其余各段的公共坐标系
> （"刚才那一章""最近三章的摘要"都要有个"现在"才能对上号）。但它是每轮都变的值，
> 所以只能待在动态上下文里——一旦有人为了"每轮都在、更可靠"把它挪进 system，
> DeepSeek 那条按请求前缀字节匹配的缓存就整段作废（0.02 → 1.0 元/M）。
> 这条红线钉在 `tests/test_clock_authority.py::test_the_time_never_enters_the_static_system_prefix`。

骨架类必须喂到嘴边（写续写的模型不知道自己没读过第 7 章，它不会去查，只会编），
其余（原文、完整账本、伏笔清单、写作规则）改为 LLM 用工具按需读取。
`index_coverage` / `quality_debt` / `style_baseline` 属"能力缺口 / 现稿重算的投影"类，
无缺口、无债、样本不足时是空串 ⇒ 零 token。`recent_summaries` 有帽
（`RECENT_SUMMARY_CHAPTERS=3` × `RECENT_SUMMARY_MAX_CHARS=600`），截断必须在段里说出来，
否则模型会以为作者只写了这些。

> **一处踩过两代的坑**（`docs/creation-scenarios.md` §八.8、㊖）：本节曾写"agent.system 只声明
> `current_context` 为 optional"，而 `quality_debt` **注册了却没挂进那份清单**——每章的审计照跑、
> 债照记，模型一个字都没收到。**注册 ≠ 挂载**。判据钉在
> `tests/test_quality_debt.py::test_the_debt_section_is_mounted_where_the_model_will_see_it`
> （直接断 `mounted_context_sections()` 里有这个名字）。同族的另一个处置是**删除**：
> `plot_phase` 读的 7 个字段（`plot_phase` / `tension_level` / `user_affinity` /
> `current_conflict` / `new_foreshadowing` / `unresolved_conflict` / `character_hidden_state`）
> 全仓唯一的写入点是 `create_initial_state` 里的一组常量 —— 挂载它等于每轮对每本书宣称
> "当前铺垫期、角色好感度 50/100"。判据是同一个：**一段注入必须有一个真的生产者**。
> `tests/test_capability_registry.py::test_plot_phase_is_not_coming_back` 把这 7 个名字钉在源码外。

**压缩**：System Prompt 是每个请求的开销，压缩它等于压缩所有请求。历史上做过一次 69% 的压缩
（2961 → 933 字符，当时的测量），手法是：

```
[最短路径] 核心指标是轮次数,不是工具调用数。
- 同一层数据一轮读完
- 不确定文件直接读,不先 glob 确认
- extract 后禁止 read_file
- write_file + extract_chapter_l1 同一轮
```

- 把 4 个说同一件事的冗余节（「最短路径原则」/「硬性约束」/「反例」/「重要规则」）合并为 1 节
- 工具表从「表格 + 选择指南」压成 inline 参数的精简列表
- 移除无信息量的装饰（emoji、表格格式、反例示例）
- **保留全部关键约束**：5 位零填充、edit 唯一匹配、extract 后禁止 read_file、标题格式

> 933 字符是压缩动作发生时的快照，长度数字不可再引用——需要时用真实请求测量。
> 两个可复核的现量（2026-10-27 复跑，`render("agent.system", {"core": {}})` 取 `.content`）：
> 主 Agent **5815 字**、子 Agent（`delegated=True`）**4711 字**。
> ⚠️ 下面那六笔账里，①②③④⑥ 都涨在这一格里，⑤（§E6 第三刀·第二口）涨的是**按需那一侧**；
> 各笔后面写的"现量"数字是**那一笔发生时**的快照，别拿它们当今天的数 ——
> 本文件已经在"副本数字 vs 现量"上翻过两次车（§1.2、§3.2 各自记过）。
> v3 反而变长不是因为又写了散文，
> 而是把 resident 能力的正文纳入了计量（`[写作流程]` 等四节从模板搬进能力 body，字数没变、
> 换了产地）；同一次改动把四条非 resident 能力的正文（合计约 1326 字）从常驻变成了命中才进。
> ⚠️ 涨的钱分两笔账，**别再并成一格**：
> ① **§E5 落地通道**只付主 Agent 那一支 **+724 字**（4224 → 4948）。第一半 `+[改动怎么落地]`
> 一节 +516 字（把"作者那次同意长在编辑器顶部"说进常驻上下文——此前"闸门/提案"只写在
> `delegated` 那一支，作者支四条准则一条没提通道在哪）；第二半 +208 字（落地通道真多了一个入口，
> 正文得重写：同意分两次、两个入口、话不是点头、`land_pending_proposals` 只覆盖按下发送那一刻
> 已悬着的那一批 —— 顺带把第一半那句"都在对话框之外"改掉，因为新入口就长在对话框里）。
> ② **§E6 创作认知层**两支各 **+640 字**（主 4948 → 5588、子 3843 → 4484）：新增 `[情绪优先]`
> 一节。这一节**刻意放在 `{% if not delegated %}` 之前，两支共享** —— 它管的是"怎么写正文"，
> 而被派出去写正文的那支同样要按这个口径落笔；只写进作者支 = 同一本书两种口径（主 Agent 按情绪判、
> 子 Agent 按文笔写）。判据 `tests/test_emotion_priority_doctrine.py` 认的就是这个形状，
> 反向对照拿 `[改动怎么落地]`（那条真只属于作者支）。
> ③ **§E6 第二刀**两支各 **+87 字**（主 5588 → 5675、子 4484 → 4571）：`[写作规则]` 那句
> 「**强制规则文件**，创作/修改对应场景时 read_file 加载」改成了有背书的说法。
> 实测（`read_file` 去重后 274 次，原记 348 次含分叉副本）：正文级轮次里只有 **27.3%** 读过工艺料，
> 而「强制」与「按需」两个词的产物是 `rules/` **9** 次比 `refs/` **3** 次（原记 13 比 5，
> 也是没去重的数 —— 订正见 N28）⇒ 措辞真的在改变行为，而那句措辞**零背书**（全仓没有一处代码知道
> 这一轮读没读过）。现在有了：`services/craft/loading.py` 折事件流，四条写正文出口尾部挂提醒。
> 这一节也在 `{% if not delegated %}` **之前**（子 Agent 同样在写正文）。
> ④ **§E6 第三刀·第一口**两支各 **+2 字**（主 5675 → **5677**、子 4571 → **4573**）：
> 这一口的正工在料里（`rules/` 与 `refs/` 都不进 system，见不变量 8），常驻只动了一行 ——
> 能力正文那行 `情绪节奏(波浪式推进+张力指南)` 改成 `+钩子密度分档`，
> 因为「张力指南」承诺的是一个**读数早已被删除**的东西（`tension_level` 那族字段的生产者
> 整块删除，见 §5.3 与 `state.py:91-101`）。**一行措辞也计费，所以它也进账**。
> ⑤ **§E6 第三刀·第二口**两支 **±0 字**（仍 5677 / 4573）：这一口的钱全落在**按需那一侧**
> （`rules` 的 content 2072 → **2288**、13 份 `refs` 12037 → **12748**，见 §5.3）——
> 它没动能力正文一个字。**这是"按需拉取"该长成的样子**：收口径收得再贵，也不该让常驻前缀跟着涨。
> ⑥ **§E6 E 条·第一小口**两支各 **+138 字**（主 5677 → **5815**、子 4573 → **4711**）：给
> `[写作参考]` 那句「按需 read_file」补一句"**refs 系统不数**，盘上没有凭据，真读了就报文件名"。
> ⚠️ 这笔账的形状值得单独记：**它涨在每轮都付的前缀，换来的只是一句诚实话** —— 与第五笔正好相反
> （那口花的 927 字全在按需侧、前缀一字未涨）。**给"没人统计"说句真话，比补上那个统计更贵**；
> 下次想"顺手加一句免责"前先想到这条。
> ⑦ **§E6 镜子读数**两支 **±0 字**（仍 5815 / 4711）：这一口既不加前缀也不加按需料 —— 它是
> `services/analytics/` 里的一张**离线投影**（脚本一跑才算，作者界面与模型眼前都没有它）。
> ⚠️ 这条是"补一双眼睛"的**定价下限**：同样是让"读没读/查没查"变得可核对，装在读数层比装在
> 提示词层便宜得多 —— 第六笔那句真话每轮都付，这一笔只在有人跑脚本时付。
> ⑧ **§E6 第三刀·第三口·第一小口**两支各 **−51 字**（主 **5764** / 子 **4660**）：删掉一份
> 零读者的料（`refs/show-dont-tell.md`）顺带摘掉了常驻正文里指着它的那一行 —— **这笔账头一回往下走**。
> 前面七笔里只有第五、第七笔不动前缀，而这一笔是**第一次靠删东西省字**：
> 常驻前缀的膨胀不是必然的，它只是"往里写而从不往外删"的结果。
> 八笔的净效果：五笔涨在**静态前缀**上（每轮都付）、两笔不动（第五、第七）、一笔往回（第八）；
> 现量 **5764 / 4660** —— 字节每轮稳定 ⇒ 不碰缓存命中，只是未命中那一次多付这些字。
> 压缩原则不变：**能由编译产物表达的事实，不许用散文再抄一遍**。

### 3.3 工具结果透传：兜底截断 + 溢出落盘

早期策略是对超过 3000 字符的工具结果保留头尾各 1500 字符。实践中发现这**制造了重复读取**：
历史里的原文被截断，LLM 下一轮无法复用，只好再 `read_file` 一次，反而多烧一轮完整请求。

现行策略是完整透传 + 两道兜底：

**第一道**（`langgraph_agent/tool_runner.py`）——渲染期，针对 `data["content"]`：

```python
if clen > 8000:
    half = 4000
    lines.append(f"{head}\n\n... [中间省略 {clen - 8000} 字符] ...\n\n{tail}")
else:
    lines.append(content)   # 正常章节（≤8000 字符）完整进入对话历史
```

配合 System Prompt 的 `[历史复用]` 规则：历史中的原文信息完整，LLM 可直接引用，减少重复读取。

> 第一道**以前还管列表**：`matches[:20]` / `results[:10]`。那比工具自己声明的边界
> （grep 的 `max_matches` 默认 50、search_chapters 的 `limit` 默认 5）收得还早，
> 于是后面那些条目**连落盘的机会都没有** —— 第二道拿到的已经是砍过的文本，
> 它能救"送进模型这段"的中段，救不了"上游根本没渲染"的部分。已删除：列表整条渲染，
> 体积统一交第二道收口。**判据是可恢复性，不是体积**：能续读的那一刀留，不能续读的那一刀删。

> 配一条同源纪律：**一份数据一条通道**。明细只走 `data`、由渲染器整条打印，
> `message` 只报数。`glob` 曾在 message 里另列前 20 条路径，与渲染器那份是同一批东西 ——
> 前 20 条在同一段文本里出现两次、第 21 条之后出现一次，模型得自己去重。已改（`grep` 一直是对的）。

**第二道**（`message_compactor.bound_tool_result`，`agent_node` 在 tool 消息入链前调用）——
针对**整段渲染结果**，阈值 `TOOL_RESULT_INLINE_CHARS = 20000`：装得下原样进；装不下留头尾，
并把本次输出的全文写到 `{project}/.novelai/tool_outputs/`，把可续读的相对路径回给模型。

第二道存在的理由是纯截断救不回来：旧行为下中间那段**永久消失**，而 grep /
`search_chapters` / `analyze_structure` 都没有分页参数，模型再调一次只会拿到同一刀截断，
于是只能凭头尾脑补，或者反复重试烧轮次。三条纪律：

| 纪律 | 为什么 |
|---|---|
| 替换后整体不超过预算 | 通知文案自己也算进预算。`truncate_tool_result` 以前按 `half = max_chars // 2` 拼，标记那二十几个字符全在账外，恒定超预算（实测 20026 > 20000） |
| 落盘失败保留原结果，退回头尾截断 | 一次缓存写不进去，不该把成功的工具调用变成 error |
| `read_file` 豁免 | 它本来就能 `offset/limit` 续读，溢出去只会造 read → spill → read 循环 |

缓存 GC：每次写入后按文件名（时间戳打头）排序，只留最近 `_SPILL_KEEP_FILES = 40` 份；
超过 `_SPILL_MAX_BYTES = 2MB` 的结果不写盘（那多半是异常堆栈）。它在 `.novelai/` 下，
所以 glob / grep 检索不到（判据 `file_tools._is_visible`），能读回它的只有 `read_file`。

措辞是"本次输出全文"而不是"结果完整全文"：落盘的是**渲染结果**的全文，而渲染器有权
不渲染某些东西（`data["content"]` 超 8000 字符就是它自己的头尾兜底），收口层感知不到上游。

另有一处裁剪与上面不是一回事：`event_log._clip()` 服务于事件落盘（`_TOOL_RESULT_MAX = 4000`），
只影响日志，不影响发给模型的内容。

测试：`tests/test_tool_result_spill.py`

### 3.4 write_file vs edit_file 的选择

这是对 Token 开销影响最直接的设计决策之一。

- `write_file`：全量覆盖，一次写入 3000 字的章节，每次花费 3000 tokens
- `edit_file`：精准替换，只改写一段对话或润色一个段落，花费 50-200 tokens

两种场景的选择原则写入 System Prompt：
- 全文创建/全量替换 → `write_file`
- 局部修改/润色 → `edit_file`

一个实际案例：润色第 203 章第三段的对话，用 `write_file` 要重写整章（3000 tokens），用 `edit_file` 只需替换 3 行文本（~80 tokens），节省 97% 的输出 tokens。

---

## 第四章：模型不可靠性的工程补偿

### 4.1 虚构 Tool Call XML 恢复

DeepSeek V4 有一个让人头疼的**非标准行为**——它有时不通过标准 SSE `tool_calls` delta 字段返回工具调用，而是把工具调用以 XML 格式**直接写入文本 content 流**：

```
模型收到的：
  messages = [system, user("续写第203章")]

模型返回的标准格式（期望）：
  delta: { tool_calls: [{function: {name: "read_file", arguments: '{"path":"..."}'}}] }

模型实际返回的（偶尔）：
  content: "好的，让我查看第203章的原文。\n<tool_calls><invoke name=\"read_file\"><parameter name=\"file_path\" string=\"true\">chapters/chapter_00203.md</parameter></invoke></tool_calls>"
```

这是 DeepSeek 的一个 known issue——和 OpenAI/Claude 不同，DeepSeek 在 function calling 模式下有时会退化为在 content 中写 XML 来"假扮"工具调用。

**我们的恢复方案**：在 `deepseek.py` 的 `stream_chat_with_tools` 中，在将响应返回给业务层之前：

```python
# step 1: 检查是否从 structured tool_calls 收到了调用
if not parsed_tool_calls and accumulated_content:
    # step 2: 如果没有，从 content 中提取虚构 XML 调用
    fake_calls = extract_fake_tool_calls(accumulated_content)
    if fake_calls:
        # step 3: 转为标准的 ToolCall 对象
        parsed_tool_calls = [ToolCall(...) for fc in fake_calls]

# step 4: 从 content 中移除 XML 标签（净化输出）
accumulated_content = clean_response(accumulated_content)
```

`extract_fake_tool_calls` 使用两个正则表达式：
- `_FAKE_TC_PATTERN` — 匹配 `<invoke name="xxx">...<parameter ...>...</invoke>` 结构
- `_PARAM_PATTERN` — 提取每个 parameter 的 name 和 value

**代码位置**：这两个函数都定义在 `app/llm/response_cleaner.py`（`extract_fake_tool_calls` 在 L67），由 `deepseek.py:363` 就近导入后在流式解析收尾处调用；`clean` 则在 `app/llm/base.py:158` 以 `clean_response` 别名导入，在 provider 层构建响应时统一执行。

**为什么不在 agent_node 层处理**？因为 agent_node 收到的已经是 `response.tool_calls`，如果不在 provider 层拦截，虚构调用会丢失，agent_node 以为 LLM 只是说了"好的，让我查看……"而没有做任何操作。

### 4.2 响应净化层

除了虚构 XML，DeepSeek 有时还会输出：
- 推理思考标签 `<thinking>...</thinking>`（即使是 V4 非 R1 版本）
- 无意义开头词 "好的，"、"收到，"

`response_cleaner.py` 中的 `clean()` 函数在 provider 层（`app/llm/base.py`）统一移除这些污染：

```python
_CLEANUP_PATTERNS = [
    # 1. 虚构的 tool_call 块
    (re.compile(r'<tool_calls>.*?</tool_calls>', re.DOTALL), ''),
    (re.compile(r'<\s*invoke\s+name\s*=\s*"[^"]*"\s*>.*?<\s*/\s*invoke\s*>', re.DOTALL), ''),
    # 2. 推理思考标签
    (re.compile(r'<\|begin_of_thought\|>.*?<\|end_of_thought\|>', re.DOTALL), ''),
    (re.compile(r'<thinking>.*?</thinking>', re.DOTALL), ''),
    # 3. 无意义开头
    (re.compile(r'^(ok|好的|收到|明白了)[,.]?\s*', re.IGNORECASE | re.MULTILINE), ''),
]
```

### 4.3 分层退出与优雅降级

让 LLM 知道「你只有 20 轮」比在 20 轮时强行截断要有效得多。但轮次上限只是**最后一道安全网**，
真正的退出条件是分层的（常量集中在 `nodes/agent_node.py` L32-53）：

| 优先级 | 条件 | 常量 | 性质 |
|--------|------|------|------|
| 主出口 | LLM 主动调用 `task_done` | — | 正常完成 |
| 1 | 会话花费 ≥ ¥3.0（≥80% 先软提醒一次） | `COST_BUDGET_RMB` | 成本熔断；**按人民币不按累计 token**，两档都只注入提示不中断 |
| 2a | 本次任务内累计第 3 次 `finish_reason=length` 的空输出（前 2 次注入续写引导） | `TRUNCATION_RETRY_LIMIT` | 输出预算耗尽；**不计入空转** |
| 2b | 本次任务内累计第 3 次无工具调用且无内容输出（前 2 次注入引导语） | `NO_PROGRESS_LIMIT` | 空转检测；工具成功即归零 |
| 3 | 轮次 ≥ 80 | `MAX_TOOL_ROUNDS` | 纯安全网（harness 无此上限，桌面端才留） |
| 并行 | 重复调用同一工具同一参数 ≥ 3 次（只读工具豁免） | `tools/loop_guard.py` | 循环卡死防护 |
| 并行 | provider 回 400「超出窗口」 | `MAX_OVERFLOW_RECOVERIES` | **可自愈**：强制压缩后重发一轮，最多 1 次 |
| 并行 | 用户点击停止 | `cancellation_manager` | 人工中断 |

**「截断」与「空转」必须分账**：`thinking=enabled` 下思考过程与正文共享 `max_tokens`，
模型可能思考了很久却一个字正文都没来得及写。把它当空转处理会促使它想得更细 → 更容易撞顶，
并向用户输出「请重新描述需求」这类把系统缺陷转嫁给用户的文案。两者计数都在**任一工具成功**时归零。

**输出预算不按轮分档**：`max_tokens` 由 `token_budget.get_agent_max_output_tokens()` 一次给宽
（`min(64_000, 模型上限)`），`reasoning_effort` 固定 `high`。依据是 DeepSeek 按**实际生成**的
token 计费——`max_tokens` 只是上限声明，不预扣、不排队、不影响并发配额，压小它不省一分钱，
只会把共享同一份额度的思考与正文一起截断。预算不再稀缺后，截断唯一需要的是**如实上报**：
任一轮撞顶即置粘性 `turn_truncated`，`turn/end.status` 记 `truncated`（优先于 `failed` / `completed`），
后续轮次正常完成也不得降级回「完整」——对齐 harness `agent-loop` 的 max-tokens sticky 规则。

**节奏告知**（System Prompt）——刻意**不再**告知轮次，也不再把轮数当考核指标：
```
[节奏] 轮次不是考核指标。互相独立的查询在同一轮并行发出；
但不要为了少用几轮把多个问题合并成一次模糊查询——返工比多花一轮贵。
```

> 这一条换过方向。旧提示词写着「核心原则：用最少轮次完成任务」「[预算] 共 20 轮，
> 简单查询 1-3 轮，创作 8-15 轮」「[最短路径] 核心指标是轮次数」——那是在**主动训练模型
> 尽早收手**，帽抬到多少都没用，只要模型被教导"少几轮 = 好"，它就会在信息没齐时收尾、
> 或者把三个独立问题合并成一次模糊查询。harness 的循环里没有任何轮次压力，因为它没有
> 轮次概念。

**轮次倒计时提醒**：剩余 ≤3 轮时推送（80 轮帽下这是真正的紧急状态，而非常态）：

```python
remaining = MAX_TOOL_ROUNDS - round_num
if remaining <= 3:
    await push_content(f"\n*⏳ 剩余 {remaining} 轮工具调用。请停止收集信息，直接产出结果。*\n")
```

**成本熔断**（按**人民币**而非累计 token；两档都只注入提示、不中断循环）：

```python
spent = get_token_tracker().get_stats(session_id).cost_rmb(model)
if spent >= COST_BUDGET_RMB:                       # ¥3.0：停止工具调用
    budget_exhausted = True
    store.append({"role": "user", "content": "…达到成本上限…如实说明哪些部分还没做完"})
    continue
if not cost_warned and spent >= COST_BUDGET_RMB * COST_WARN_RATIO:   # ¥2.4：软提醒一次
    cost_warned = True
    store.append({"role": "user", "content": "…不必现在就停，但请把手头这一步做完就交付…"})
```

> 旧口径是 `prompt_tokens + completion_tokens >= 500_000`，而 `prompt_tokens` 里绝大部分是
> **缓存命中**：DeepSeek 命中 0.02 元/M、未命中 1.0 元/M，差 50 倍。旧口径等于按最贵那档给
> 最便宜的部分记账，一次 20 轮、每轮 150K 上下文（80% 命中）的重活实际只花约 ¥0.77，
> 却会在第 4 轮就撞帽。换算全部走 `llm_config.estimate_cost_rmb`（三档真实单价）。
> **已知边界**：未配置定价的模型换算为 0，成本闸形同不存在，此时只剩轮次安全网兜底。

**轮次耗尽时的优雅降级**（`for...else` 分支，替代粗暴截断）：

==旧行为==
```
tools=[] → LLM 看到没有工具可选，困惑 → 强制总结 → "处理超时，请重新描述您的需求"
```

==现行为==
```
仍保留 tool_schemas，追加一条 user 消息引导输出两部分：
1. **已完成的内容**：已成功完成哪些工作（有产出则给出文件路径）
2. **未完成/需要继续的内容**：还需做什么，用户如何继续（如需决策，直接以文本提问）
+ "不要恐慌，部分完成是正常的。如实告诉用户当前进展即可。"
```

**为什么保留工具不关**：LLM 在最后一条消息中可能已经发出了多次工具调用，全部拒绝会让它无法完成"已完成内容"的总结。

**为什么不再用 `ask_user`**：该工具已随 LangGraph `interrupt()` 一起移除。需要用户拍板时，LLM
直接把问题写进本轮最终回答文本；这条回答会被 append 进 `conversation_history`，用户下一轮的
回复于是能正确指代它（例如"继续" / "只要第 1 项"）。

---

## 第五章：网文 Know-How 的注入 — 从规则引擎到按需拉取

### 5.1 为什么需要外部知识库

通用 AI 在写作网文时有几个共性问题：
- 第 1-3 章用写回忆录的方式开篇，不会用"触点→压抑→爽点"的三段式
- 用大量抽象词描述情绪（"他感到悲伤"），违反 Show Don't Tell
- 每章张力值恒定，没有波浪式推进
- 先抑后扬原则不成立——压抑期太短或太长

这些问题不是模型能力不够，是模型不知道网文有这个要求。通用训练的 LLM 知道"好文章应该怎么写"，但不知道"好网文应该怎么写"。所以 Know-How 必须以文本形式外挂进来。

### 5.2 现状：两个只读目录 + 一条白名单通道

后端内置两套知识库目录，都在 `app/` 下、都不进入作品目录，因此是单一事实源、改文件即生效：

```
backend/app/langgraph_agent/data/writing_references/   # 12 个 .md — 写作方法论（refs/）
backend/app/data/writing_rules/                        #  3 个 .json — 强制规则（rules/）
├── golden_three_chapters.json
├── rhythm_control.json
└── show_dont_tell.json
```

访问方式不是专用工具，而是复用 `read_file`：`file_tools.py:44-47` 的 `REFS_DIRS` 把
`refs/<file>` 和 `rules/<file>` 两个前缀映射到上述目录，前缀不匹配或路径越界一律拒绝
（`_resolve_refs_path()`）。注释里点明设计对标 Claude Code 的 skills 机制——正文不常驻
Prompt，只放一份"什么时候该读什么"的索引。

System Prompt 里确实只放索引（`prompts/agent/agent_system.json` L78-99）：

```
[写作规则] 强制规则文件，创作/修改对应场景时 read_file 加载。
- 黄金三章(第1-3章铁律): rules/golden_three_chapters.json
- 情绪节奏(波浪式推进+张力指南): rules/rhythm_control.json
- 描写规范(禁抽象情绪词/感官映射): rules/show_dont_tell.json

[写作流程]
新书: read_file(refs/writing-workflow.md) → Phase1→5
续写: read_file(tracking/context.md)+角色状态 → 正文 → deslop_chapter → edit修复
```

> ⚠️ **上面那段是 v2.0 那次实读的快照，已经过期两代**：`[写作规则]` 那句「**强制**规则文件」
> 在 §E6 第二刀改成了有背书的说法（"写正文时系统会数**这一轮**读没读过 `rules/`"，N27），
> 而那句「张力指南」在第三刀·第一口改成了"这个数系统不给你"（N29）；`[写作参考]` 那节的
> `refs/` 清单也从 13 条降到 **12 条**（`show-dont-tell.md` 已删，N33）。**当前措辞以
> `prompts/capabilities/chapter-dialogue.json` 为准**，这里留旧文只为说明"索引不常驻正文"这个形状。

规则文件本身的 schema（以 `rhythm_control.json` 为例）：

```json
{
  "id": "rhythm_control",
  "name": "情绪节奏控制",
  "version": "1.0",
  "priority": 80,
  "activation": { "phases": ["execution_loop"], "chapter_range": "", "genres": [], "min_tension": 0 },
  "injection": { "target": "system_prompt", "section": "writing_rules" },
  "content": "## 情绪节奏控制：波浪式推进\n\n### 节奏铁律\n..."
}
```

### 5.3 已发生的变化：条件激活机制停用

本章早期版本描述的是一个"多维过滤矩阵"：按 phase / chapter_range / genre / tension_level
四个维度匹配后才把规则文本注入 System Prompt。该机制**已经不存在了**——`writing_rule_engine.py`
这个文件早已删除，也没有任何地方按这套矩阵往 system 里注文本。

⚠️ 这里原先写的是「`grep -rn "activation" app --include='*.py'` 零命中」，**2026-10-26 起不再成立**：
`services/craft/loading.py` 现在会读 `activation.chapter_range` 来决定"这一章该被点名哪几份规则"
（见 §E6 第二刀 / N27）。零命中那条读数连同它的下游结论（"不必为 `activation` 的取值费心"）
在本节末尾一并订正。

现在的实际行为是**没有任何注入变量**：`read_file` 走 refs/rules 白名单把规则正文递给模型，
prompt 装配侧一行都不碰它。产地在 `prompt_registry/registry.py:354-355` 那条注释
（「写作规则从来不是变量注入……此前挂着的 `writing_rules` 恒为空串」），那个变量与模板里的
`{% if writing_rules %}` 分支都已删除；规则从"框架替 LLM 决定它该看什么"变成
"LLM 自己按索引去取"。

⚠️ **本段以前写的是"实际行为是一行赋值 `registry.py:217-219` 的 `writing_rules_text = ""`"，
那是过期两代的说法** —— 现在全仓 grep `writing_rules_text` 零命中，`:217-219` 是
`mounted_context_sections` 的函数体。同一段里另外两处引用也一并订正过：`REFS_DIRS` 在
`file_tools.py:388-391`（不是 44-47），那份"什么时候该读什么"的索引在
`prompts/capabilities/chapter-dialogue.json`（不是 `agent_system.json` L78-99——垂直能力
早在 §E4 搬出 system 资产了）。这是「副本必漂」在同一段落里第三次被抓到（§3.2 记过一次）。

换成按需拉取带来的实际差别可以量出来：三条规则全文合计 **2288** 字符
（`golden_three_chapters` 570 + `rhythm_control` 1179 + `show_dont_tell` 539，用
`json.load(...)["content"]` 逐个统计；1603 → **2072** → **2288** 这两跳分别是 §E6 第三刀·第一口
「口径合一」与第二口「产地自足」的代价 —— 见下面两段说明）。常驻注入意味着每个请求、每一轮工具调用都为这 2288
字符付费，而多数轮次（查状态、改大纲、修 bug）用不到它们；改为 `read_file` 后，规则文本只在
真正要写正文的那几轮出现在工具结果里，且落在对话尾部而不是前缀，不影响缓存前缀的稳定性。

> ⚠️ **单一产地会让产地变长，这是它的定价而不是缺陷**。密度阈值与章尾禁项以前在 `refs/` 里各有一份副本
> （看着"省字"），代价是两处数字各说一套：`rules` 说每 500 字一个钩子、`refs` 说爽文每 3000 字，
> 章尾禁项三处互不重合。收成一个产地之后，产地必须把话说全（`rhythm_control` 551 → 963 字），
> 副本那边改成引用。**下次再有人想"精简"这两份文件，先问它是不是又把某个口径抄回副本里了。**

> ⚠️ **第二条定价：指路不是免费的，产地必须自带它所用单位的定义**（§E6 第三刀·第二口，
> 而这一格是上一口自己造的）。第一口把「每 500 字一个钩子」换成「每 3000 字至少 1 个 **B 档**钩子」，
> 数对了，却把 B 档的定义留在 `refs/hooks-chapter.md` 里 —— 那份料实测被读 **0 次**，
> 于是那三条密度线**没法执行**：**比原句更严，但比原句更不可用**。同一节那句
> 「以平台线为准（见 `refs/rubric-*.md`）」押的三份也是 0 次 ⇒ 它是一次**模型无从执行的让渡**，
> 比不写更坏，因为模型会以为自己有那条线。收法：档位定义与每章底线**收进产地**（`rules` 又涨 216 字），
> 平台线改成"你读它之前它对你不存在，要用先 `read_file`"。
> **⇒ 契约 18 的完整形状是"一个产地 + 产地自足"：只钉前半，就会用不可执行换掉不一致。**

> ⚠️ **两族的装载不对称，别再混着说**（§E6 E 条·第一小口 / N31）：`rules/` 那三份有人数 ——
> 写正文时 `services/craft/loading.py` 折事件流，一份都没读就在回执尾部点名；
> `refs/` 那十三份**没有人提醒**（读数两族都数，所以"没被统计"是假的、"没人提醒"是真的）。
> 能力正文那句原写「内置知识库，按需 read_file」，与那句「强制」一样属于**零背书的装载措辞**，
> 现已改成明说「refs 系统不数、盘上没有凭据；真读了某份就报文件名让作者去核」。
> ⚠️ 这笔账与前两条定价方向相反：它涨的是**每轮都付的常驻前缀**（两支各 +138，见 §3.2 第六笔），
> 换回来的只是一句诚实话 —— **机制那一半（给 refs 装产地）仍未做，且刻意没做**：
> "该读哪份"这个判断正是希望模型自己做的动作（§E6 第二刀否决 `injection` 时同一条理由）。

> ⚠️ **一句指路的被走概率，上界是它所在那一页被展开的次数**（§E6 镜子读数 / N32，契约 27）：
> 实测同一个作品、同 22 个动笔轮 —— 稿级镜子 `deslop_chapter` **50.0%**、书级镜子
> `analyze_structure` **0.0%**，而后者**已挂在能力白名单上**（`chapter-dialogue.json` 的 `tools`），
> 所以这不是"注册了≠挂载了"那一族。差别只在指路住哪：`deslop` 那句住在**常驻**工作流
> （"续写: … → deslop_chapter → edit修复"），`analyze_structure` 那两处一份在
> `rules/rhythm_control.json`（实测被读 **2** 次）、一份在 `cross-chapter-audit` 能力正文，
> 而 `use_capability` 61 轮**只被调用 1 次**（且不是那条能力）。
> ⇒ **写进按需侧的料，不许当成"这条动作已交付"** —— 这一条是本仓自己踩的（v2.12 第三刀·第一口
> 把"回看走势就调 `analyze_structure`"写进 `rules` 就记成了交付，`git log -S` 可查）。
> 顺尺还查出对称的一条病：
> L1 被生产 **35** 次、被聚合读回 **0** 次 —— **造料 ≠ 回看**，第一刀那层字段的消费端至今没人走。
> 读数侧这一格是**纯离线投影**，常驻前缀一字未涨（与上面那笔 +138 的方向正好相反）。

`injection.target/section` 与 `activation` 的 `phases` / `genres` / `min_tension` **仍是无消费方的
惰性元数据**（N6 的口径从"零读取方"改成"接了 1/4 个维度"）。这刀只接 `chapter_range` 一个维度，
理由与边界都写在 §E6 第二刀：`min_tension` 的生产者（`tension_level` 一族状态字段）早已整块删除，
接它就是复活一个没有源头的数据（`langgraph_agent/state.py:91-101` 记过"一段注入必须有一个真的
生产者"这条教训）；`injection` 整块刻意不接 —— 把规则注进 system 前缀 = 每轮多付那两千余字符
（现量 **2288**，见上面那两段定价，而且**它还在涨**：每收一次口径，产地就自足一分），
而"该读哪份"这个判断正是希望模型自己做的动作。**改规则文件时现在要注意两件事**：`content` 正确，
以及 `activation.chapter_range` 的形状必须写得懂（只认 `"a-b"` 与单个整数；写 `"第一章"` 或倒写的
`"9-3"` 会被退回"适用于所有章"并当场 warning，不会静默失效）。

---

## 第六章：数据飞轮 — L1 结构化提取

### 6.1 问题

原始章节是纯文本（`chapters/chapter_00203.md`），LLM 要读完整章才能理解剧情。但小说有几百章，每章 3000 字，全量读不可行。

### 6.2 L1 的结构

`UnifiedIndexExtractor.extract_chapter_l1()`（`services/summary/unified_index_extractor.py:216`）
一次 LLM 调用，产出一个原子单元：

```
atomic_unit = {
  "unit_id": "chapter_00003",
  "metadata": { "chapter_num", "chapter_id", "chapter_title",
                "word_count", "text_hash", "extracted_at" },
  "tree_data": {           # 索引树层（适合 LLM 快速阅读）
    "detailed_summary": "...",       # 剧情流程摘要（来自 summary.plot_flow）
    "event_count": 7, "climax_count": 1,
    "conflicts": [...], "open_loops": [...], "concepts": [...]
  },
  "graph_data": {          # 知识图谱层（ESMGraphBuilder 生成）
    "nodes": [{"id", "label": "Event", "properties": {...}}],
    "edges": [{"from", "to", "label": "ENABLES|REQUIRES|...", "properties": {...}}]
  },
  "style_features": {...}, # 文风特征，供续写对齐
  "story_state": {...}     # 故事状态账本（一次提取两处消费）
}
```

两点与本章早期版本不同，别再看错：

- **事件列表不在 `tree_data` 里**。`events` 只在构造阶段进入 `temp_tree_data` 供
  `ESMGraphBuilder` 生成节点与因果边，落盘的 `tree_data` 只留统计与冲突/伏笔/概念。
- **没有 `chunk_map`**。早期版本的 docstring 曾写"chunk_map: 原文层"，那是过期注释（组装
  `atomic_unit` 时从来不含该字段），本轮已随文档核查一并改正（§8.2 N4）。原文始终从章节文件
  按需读取，L1 里没有原文层。

**核心优势**不变：LLM 读一次 L1 JSON 就能获得对整章的语义理解，不需要读 3000 字原文。

### 6.3 缓存与 Write-last

L1 提取会写文件系统，所以有两道防护。

**缓存（text_hash）**：进函数先对正文取 md5，与既有 L1 的 `metadata.text_hash` 比对，
相同则直接返回旧数据、完全不调用 LLM（L241-257）。这意味着重复读同一章的成本是一次文件读。

**Write-last**：所有解析与校验成功后，才把 L1 文件落盘：

```python
self.l1_store.save_l1(atomic_unit)     # 唯一的写盘动作
```

以前这一行之前还并排跑着两路副作用，现在都不存在了：

- `_safe_write_kuzu()` —— 把图谱骨架写进 KuzuDB。它与 `graph_data` 是同一份事实的两处存储，
  中间没有对账：那句写错的 `CREATE TABLE` 让整条链停摆很久，写端异常被 `except` 吞成
  一条 `warning`，读端照常返回"成功 + 空图"。图谱现在是 **L1 的只读投影**
  （`app/services/graph/projection.py`，见 §6.5），提取写完 L1 就算写完了图。
- `_safe_index_entity()` —— L1 实体向量索引。喂进去的是 `atomic_unit`，
  而索引器读的是顶层 `events/entities/relations`（这三个键在 L1 里根本不存在），
  于是 `added` 恒为 0、索引文件从不落盘，而 `search_entities_events` 这个工具名一直挂着。
  整条向量通道（含两级 embedding 服务与 faiss 依赖）已摘除，见 §8.2 N13。

后处理步骤**只剩 0 个**（早期是 5 个）：账本自身已改成 L1 的投影、图谱是 L1 的投影、
圣经候选每次现算——**提取写完 L1 就算写完了这三样**，没有后处理可言。
唯一留下的收尾是把账本渲染成 `tracking/*.md` 给作者直接看，见
`story_state.refresh_chapter_index`（曾用名 `auto_update_from_chapter`；
改名是因为"update"曾误导读者以为有一本账要被维护）。

删章时也不再"清图"：`_purge_chapter_derived` 只删 L1 文件，图随 L1 一起消失。

L1 文件路径：`.novelai/indexes/l1_index/{chapter_id}.json`，定位只有一处
`StorageConfig.get_l1_index_file()`。`chapter_id` 是规范身份 `chapter_00035`
（`chapter_identity.format_id(chapter_no)`），**不含标题**：标题改了身份不变，
所以摘要不会因为一次改名而变成"从未提取"。

### 6.4 触发路径

注意同名：service 方法 `UnifiedIndexExtractor.extract_chapter_l1()` 与 Agent 工具
`extract_chapter_l1`（`tools/knowledge/l1_tools.py` 注册，`category=INSPECT`）共用一个名字，
后者是前者的薄封装。

1. **保存即提取（主路径）**：章节正文一落盘就调度一次索引刷新，
   `story_state.schedule_auto_update()` → `refresh_chapter_index()` → `_ensure_l1()`，
   发现 L1 缺失或 `text_hash` 过期时触发一次提取。**这一次提取就是全部**：
   账本、图谱、圣经候选都是 L1 的投影，没有"提取之后还要回写谁"这一步。
   写入方有六处，全都走这条：`api/endpoints/project.py` 的写章 / 采纳提案 / 回退（单章与
   整任务两种）端点、`tools/atomic/file_tools.py` 的写正文与建章（Agent 写）、
   `langgraph_agent/watch_service.py`
   （用户在外部编辑器里改文件）。
2. **Agent 主动按需提取**：`read_file` 读到 `.novelai/indexes/l1_index/chapter_NNNNN.json`
   不存在时，LLM 按 System Prompt 的指引调用 `extract_chapter_l1(chapter_id="chapter_00042")`。
   工具会先查已有 L1 并做新鲜度校验，命中就直接返回、不调模型，
   返回体带 `newly_extracted: false`。跨章分析前先用 `index_status` 问缺口，再按缺口补齐。
3. **批处理**：`api/endpoints/global_index.py` 实例化 `GlobalIndexBuilder`，
   由它在重建全局索引时逐章调用。
4. **导入已有小说**：`tools/knowledge/reverse_import_tool.py` 对缺 L1 的章节批量补提。

`submit_job` 目前帮不上这条链路：`services/background_tasks.py` 用的是
`register_job_handler(job_type, handler)` 注册制，而全库只注册了一个类型
——`services/job_handlers.py:132` 的 `chapter_audit`。

工具返回的 `detailed_summary` 就是章节摘要，另外还回 `event_count` / `entity_count` /
`conflict_count` / `open_loop_count` 四个计数——**不需要再 `read_file` 那个 L1 JSON 确认结果**。

### 6.5 关系图谱：L1 的只读投影

图谱不是一个存储，是一段现算的代码：`app/services/graph/projection.py`。

```
l1_index/*.json 的 graph_data ──┐
                                ├─→ build_projection() ─→ Projection（不可变）─→ /graph-relationships
world_bible/characters.json ────┘        ↑ 指纹 (name, size, mtime_ns) 命中则复用
  的 Character.relationships
```

`Projection` 里六样东西，各自只有一个来源：事件 / 实体 / 参与 / 因果 / 关系 / 状态变更。
前五个从 `graph_data` 的 nodes+edges 现算（`ESMGraphBuilder` 是 `graph_data` 的唯一生产者），
第六个（手填关系）从圣经角色条目读，并进 `relationships` 时标 `origin="user"` 并优先于
提取出的同向边 —— 用户说过"他们是师徒"，比提取器猜的"敌对"更该出现在图上。

**为什么不做成存储**（这一段是本轮改造的结论，别再走回头路）：

1. **两处事实必然漂移**。以前这里是 L1 + KuzuDB 两份，中间没有任何对账机制。
2. **规模不需要图库**。一本 400 章的书约 3-4 千事件、1-2 万条边，这里的查询全是
   "某一章的邻域"和"按重要性取前 N"，字典遍历毫秒级；图库的图遍历能力一次也没用上。
3. **嵌入式图库带文件写锁**。后端在跑的时候，重建脚本、诊断脚本、测试全都打不开它。

**维护方案**——将来要动图谱时按这几条走：

| 想加的东西 | 加在哪 | 说明 |
|---|---|---|
| 新的事件/实体字段 | `ESMGraphBuilder` 的 `graph_data`（生产者）+ `projection._build` 的对应 dataclass | 两端各一处，不新增落盘文件 |
| 新的边类型 | `projection.py` 的 `_PHYSICAL_CAUSALITY` / `_PSYCHOLOGICAL_CAUSALITY` 词表 + 端点的 `_CAUSALITY_LABELS` | 词表与中文标注必须同时改，图上才有字 |
| 新的视图（时间轴、泳道、按人物筛选） | 只加 `_Assembler` 的方法，**不加存储、不加端点** | 投影已经是全量数据，视图是切片 |
| 用户可编辑的新事实 | 世界圣经的条目字段 + 一条覆盖式 API | 派生数据永远不许写进圣经（不变量 N1） |

三条硬约束：

- **图上不许出现盘上没有的边**。前端曾经按章节顺序自造 `sequence` "因果"边，
  那是把叙述顺序当因果，读者看到的推理链是编出来的 —— 已删。
- **展示用的章节标题一律现算**（`chapter_utils.get_chapter().display_label`），
  且挂在每次请求的 `_Assembler` 实例上。挂到模块级字典上会把 A 书第 1 章的标题
  贴到 B 书第 1 章上，`test_chapter_labels_are_not_shared_across_works` 钉住这条。
- **章节一律用 `chapter_no` 整数寻址**，`chapter_id` 只在 HTTP 边界出现，
  进来就 `parse_id`。字典序比较章节标识是旧图谱区间查询静默查空的根因
  （不变量 I1，见 `chapter_identity.py` 文件头）。

---

## 第七章：选型决策与设计思考

### 7.1 为什么不再用 LangGraph

本章早期版本的这一节标题是"为什么是 LangGraph"，列了三条理由：`interrupt()` 人机确认、
Checkpoint 持久化、SSE 流式协议。**三条都已被证伪并删除**，`grep -rn "from langgraph" app`
零命中，`pyproject.toml` 里既没有 `langgraph` 也没有 `langchain`。

逐条回看当初的假设错在哪：

- **`interrupt()`**：暂停/恢复靠的是把问题写进本轮回答文本、然后正常结束这一轮。用户下一轮的
  回复天然接在 `conversation_history` 后面，不需要状态机，也不需要 checkpoint。所谓"必须手动
  维护暂停状态机"的前提是"一轮对话不能结束"，而它可以。
- **Checkpoint 持久化**：跨轮上下文的唯一事实源是会话事件流
  （`.novelai/agent/events/{session_id}.jsonl`，`user/message` 由 `ws_agent` 写、
  `assistant/message` 由 `agent_node` 写，读取方是 `SessionEventLog.conversation()`）。
  要恢复的是聊天历史，不是全量 `AgentState` 快照——`SqliteCheckpointer` 是 supervisor
  多子图时代的遗产，子图没了，快照也就没有存在的理由。
  （此处原文写的是 `.novelai/agent/sessions/{session_id}.json`：那是事件流之前的老格式，
  如今无读写方，盘上残留已随历史会话一并清掉。）
- **SSE 流式协议**：`agent_node` 内部自己往队列 `push_content`，`AgentRuntime.run()` 后台跑节点、
  前台把队列透传出去。这套比 `astream_events` 的事件名映射直观得多，代码量也更小。

至于图本身：只剩 `START → agent_node → END` 的直线，`StateGraph` 提供不了任何分支价值，
最后连图对象都不构建了——`AgentRuntime` 直接调用 `agent_node()`。

保留 `app/langgraph_agent/` 这个包名是历史包袱（改名会牵动全部 import 与 git 历史），
不代表还在用 LangGraph。

### 7.2 为什么不是 LangChain Agent

LangChain 的 AgentExecutor 是一个过度的封装——它悄悄处理了太多事情（记忆、回溯、工具选择策略），这些行为的细节不透明，出了问题很难调试。

我们选择了**手动实现工具循环**——`for round in range(20): stream = llm.stream_chat_with_tools(...)` ——每一行代码都是可控的。

### 7.3 工具数从 8 到 27：判据变了吗

没变，变的是要覆盖的能力面。旧文档说"8 个已经是完整的语义基元"，这句话在当时只做了文件读写
和检索的 Agent 上成立；一旦要接知识库、图谱、市场扫榜、后台任务，8 个就不再是完备基元。

现在新增工具的判据（与 §1.2 呼应）：

1. **必须是新的能力面，不是旧工具加参数**。`read_chapter_version_diff` 与 `read_file` 都能
   "看到内容"，但前者要访问版本库、要算 diff、结果要给 UI 的 DiffViewer 消费——塞进 `read_file`
   会让一个 read 工具长出两种截然不同的失败模式。
   `create_chapter` 同理：给 `write_file` 加一个 `is_new_chapter` 参数，等于把"发号"这件事
   留在调用方手里——它照样能写出 `chapter_00000.md` 这种索引认不出的孤儿文件。
2. **副作用与审批边界要单独可声明**。`Tool` 上有 `risk_level` / `approval_required`，把
   `web_fetch` 拆成独立工具，才能只对这一个工具声明审批（目前只有它置 `True`），而不是给所有
   read 类工具加开关。注意：这条判据是"可声明"，声明现在**有人读**（audit-only 记账），
   但审批**仍不生效**——只放行不拦截（§8.2 N8）。
3. **参数越少越好，靠默认值兜底**。`extract_chapter_l1` 只有 `chapter_order` / `chapter_id`
   两个可选参数，二选一且优先前者；`read_story_state` 只有 `limit`。工具规模上涨时，
   Schema 的 token 成本主要来自参数而非工具名。

代价也确实涨上去了：tool schemas 每轮都要随请求发送，30 个工具的 Schema 比 8 个时大得多
（2026-10-24 实跑：序列化后 17070 字符）。
缓解手段是前缀缓存（§2.3 的消息顺序与 §3.1 的静态前缀）+ skill 开关（`tool_schemas.py:29-30`
用 `skill_mgr.is_tool_enabled(tool.name)` 过滤，只暴露启用能力包内的工具），而不是回头砍工具。

---

## 第八章：遗留问题和改善方向

### 8.1 既有已知限制

| 问题 | 原因 | 改善方向 |
|------|------|---------|
| 工具 Schema 每次请求都发送 | DeepSeek 要求 tools 参数重复发送 | 依赖前缀缓存消解成本，但第一个请求的 Schema token 无法避免 |
| L1 提取是 LLM 调用 | 章节结构化提取需要 NLU 能力 | 随着 VLM 发展，可能可以用专门的摘要模型替代通用 LLM |
| 交接后上下文信息可能丢失 | Flash LLM 的蒸馏压缩比 ~20:1 | 可考虑在交接时保留完整的 L1 索引引用路径（而非摘要文本） |
| 15 轮 + 85% token 才触发交接 | 80-120K token 范围内的对话质量未测试底线 | 可动态调整交接阈值 |

### 8.2 遗留问题清单（2026-08-29 起逐条核查，含后续各轮处置结果）

以下是重写本文档时逐条 Grep/实跑验证出来的缺口，编号沿用审计记录：

| 编号 | 问题 | 事实依据 | 处置 |
|------|------|---------|------|
| N1 | 三条会话端点是空实现/假实现：`POST /sessions`、`GET /sessions/{id}/history`、`DELETE /sessions/{id}` | `ws_agent_sessions.py`，前端零调用 | **已修复**：`POST /sessions` 删除（会话由事件流派生，创建空会话只会造出幽灵条目）；`history` 真读 `project_context.get_chat_history()`；`DELETE` 真删 `events/{id}.jsonl`——先做 `^[\w.\-]{1,128}$` 校验、未打开项目 404、执行中 409，再在会话锁内 unlink 并 `cleanup_lock` |
| N2 | 大面积死端点：13 个端点文件全部路由零消费者，另有 9 个文件部分死 | 路由 × 前端调用面交叉审计 | **已清理**：13 个文件整体删除 + 9 个文件修剪死路由 + `router.py` 同步注册；前端侧 `novel.api.ts` 中四条零后端/零调用的封装与 `OutlineTemplates.tsx` 的模板删除死链一并移除。路由数不写死在这里，实跑命令见 `docs/backend-guardrails.md` §实跑校验命令 |
| N3 | `events/{session_id}.jsonl` 只追加、无归档无删除入口 | `event_log.py` 无清理 API | **部分解决**：单会话真删已由 N1 的 `DELETE` 提供；跨会话归档/批量清理仍缺 |
| N4 | 过期注释：`unified_index_extractor.py` 曾写 `chunk_map`；`agent_node.py` 曾写 `agent_system.yaml`（实为 `.json`） | 全库 Grep 仅此一处 | **已修正** |
| N5 | Supervisor / 多子图架构的零调用方残留 | `tools/permissions.py` 整文件、`token_budget.py` 各子图 max_tokens（14 函数 + 6 常量）、`llm_config.SUPERVISOR_MODEL`、`CoreState.subagent_results` / `max_iterations`、`state.py` 的 `StateEvent` / `ScratchpadVersion`、`log_utils.summarize_subagent_result`、`ws_agent.get_phase_from_node` / `get_phase_display` | **已清理**：全名复核（含 `tests/`）确认零调用方后删除；`token_budget.py` 由 156 行收敛到 40 行。是否引入 subagent 的决策记录见 `docs/harness-alignment.md` §「决策：不引入 subagent」 |
| N6 | `writing_rules/*.json` 的 `activation` / `injection` 字段无消费方 | 原读数：`grep -rn activation app --include='*.py'` 零命中 | **部分闭合（2026-10-26，§E6 第二刀）**：`activation.chapter_range` 现在有唯一读取方 `services/craft/loading.py`（写正文时决定"这一章该点名哪几份规则"，判据 `tests/test_craft_loading_reminder.py` T12）；`phases` / `genres` / `min_tension` 与整个 `injection` 仍零读者 —— `min_tension` 的生产者已整块删除（不可复活），`injection` 被**否决**（见 §5.3 末尾）。N27 记全貌 |
| N7 | `E2B 沙箱前检` 只存在于 `registry.py:13` 的注释设想 | 无对应实现 | 属未开工项，不算缺陷 |
| N8 | 工具审批未生效：`approval_required` 无读取方，`tools/pre-execute` 接缝生产环境零监听器 | `add_pre_execute_hook` 仅 `tests/test_tool_hooks.py` 调用 | **已收口（audit-only）**：钩子签名扩为携带 `ToolCallContext`（`session_id` + `Tool`），`loader.py` 经 `registry.install_builtin_policies()` 装 `audit_approval_declarations()` —— 声明了 `approval_required` 的工具记一笔 WARNING 后放行。**刻意只记不拦**：把一个从未在真实流量上跑过的判定路径直接放进用户的写作会话，风险大于收益。原来"`web_fetch` 需审批"的文案（工具描述 + System Prompt + `docs/agent-rules.md`）已改成如实描述。要升级成真护栏，缺的是配置面与 UI 确认，不是再一个钩子 |
| N9 | `deepseek_service.py`（约 1520 行）HTTP 入口已摘除，成为零引用服务 | 唯一入口 `POST /api/deepseek/call` 前端零调用，`endpoints/deepseek.py` 已删除 | **已整体下线**（见 N22）：service + `app/schemas/deepseek.py` + `init_deepseek_templates.py` + `start-dev.sh` 里那步"启动时灌模板"一起删除 —— 那张 `prompt_templates` 表只有这个 service 会读，而这个 service 零 importer。实际 LLM 调用一直走 `get_llm_provider()`。**表本身留着**：删表要 migration，属跨端竖切，不当清理项顺手做 |
| N10 | 越风模板导入链路未闭合 | `POST /outline/import-yuewen-template` 已注册并写入 DB `outlines` 表；但模板列表页 `OutlineTemplates.tsx` 读的是 `LocalTemplateService`（静态 `app/data/outline_templates.json`），导入结果不出现在任何列表 | 待产品决策（列表是否合并 DB 来源），本轮只登记不实现 |
| N11 | `story_state_tools.py` 三处以 `fail(..., error_code=...)` 调用，而 `base.fail` 的形参名是 `code` —— 命中即抛 `TypeError` 而非返回 `ToolResult` | 实跑：`fail('x', error_code='PROJECT_CLOSED')` → `TypeError: fail() got an unexpected keyword argument 'error_code'`；修复后两个工具在未打开项目/缺参时正确返回 `PROJECT_CLOSED`、`INVALID_INPUT` | **已修复**：三处改为 `fail(msg, ErrorCode.X)` 并导入 `ErrorCode`。同类风险见 `docs/backend-guardrails.md` §三条最容易犯的文档错误 |
| N12 | `file_tools.py` 的项目守卫仍返回裸 `ToolResult(success=False, error=...)`，未带 `error_code`（5 处） | `file_tools.py:112/160/227/390/789` | 待修复：应统一为 `fail(msg, ErrorCode.PROJECT_CLOSED)`，否则 LLM 拿不到可判错的 `error_code` |
| N13 | 全局检索索引路径来源不统一 + 三条静默失效的检索通道 | `paths.py` vs 各服务自拼 | **已收口**：三条通道全部摘除 —— 整章 faiss 向量索引（`faiss_local_search` + `vector_reader`，唯一写入方法零调用方）、BM25（`bm25_search`，零 importer 且写到 `./data/bm25`）、L1 实体向量库（`l1_entity_vector_store` + 两级 embedding 服务：有写入方，但喂的形态与索引器读的键不匹配，`added` 恒为 0，磁盘上从没出现过一份按作品分片的库）。`paths.py` 随之收敛到 `LOG_DIR` / `PROJECTS_ROOT` 两个常量，日志也不再写进程相对路径。唯一的检索现在是 `search_chapters`（逐章扫正文的关键词匹配）。详见 `docs/data-sources.md` §十一 与 `app/services/search/__init__.py` |
| N14 | 图谱另存一份 KuzuDB，与 L1 之间没有对账，整条写入链已停摆 | `_ensure_schema_version` 写 `CREATE TABLE`（kuzu 只认 `CREATE NODE TABLE`）→ 每次 init 抛错，半成品还进了缓存（日志里"❌失败"后紧跟"✅成功"）；实测盘上 14 张表里 Interact/CAUSED/HasState/Location/Item/Concept/Conflict/EntityAlias **全为 0**，而 `caused_by` 早已从 `extraction_models.py` 删除、读端还在读，`PersonState`/`HasState` 只读不写 | **已根治**：图库整条删除（`services/knowledge_graph/` 1787 行 + 两处写入链 + `kuzu` 依赖），图谱改成 **L1 的只读投影** `app/services/graph/projection.py`（详见 §6.5）。真作品实测：25 事件 / 14 人物 / 47 参与 / **35 条因果边** / 20 关系 / 29 状态变更 —— 因果与状态这两类是 Kuzu 一次也没写成功过的 |
| N15 | `worldbuilding.md` 是设定的第二处存储，且零读者 | 唯一读端点 `get_worldbuilding_markdown` 全仓零调用；`md_generator.category_order` 白名单与 L1 实际分类对不上，多数设定会被静默丢掉 | **已删除**：`app/services/worldbuilding/` 整包、`settings.py` 里 `_regenerate_md` 的 4 处调用、`WorldbuildingReader`。设定面板读的是 `/api/worldbuilding/*` → 圣经 JSON，一条线 |
| N16 | 手填角色关系另存一张 SQL 表，图谱读不到它 | `character_relationships.py` 读写 `character_relationships` 表，而投影只认圣经的 `Character.relationships`；且它的 `create` 要求 `characters` 表里有该角色 —— 那张表在文件系统版圣经上线后再没有写入方，实测盘上只剩 2025-11 的测试残渣；文件里还有一处 `F821`（`new_relationship` 未定义）被 `except` 吞掉 | **已并源**：端点/schema/ORM 模型删除，改为 `GET /characters/relationships/list` + `PUT /characters/{id}/relationships`，数据存在角色条目上；关系词只留一个中文词（原来"英文类型 + 中文标签"两栏会互相矛盾）。闭环测试 `test_saved_relationship_shows_up_on_the_graph` |
| N17 | 前端把位置参数传错，图谱时间轴换章完全无效；泳道图还会自造因果边 | `getGraphRelationships(workId, selectedChapter, 50, 100)` 的第 3 位是 `chapter_range`，于是实际发出 `chapter_range=50` 且后端 `chapter_range` 优先级更高；`PlotSwimlaneView.inferCausalityFromOrder()` 在没有因果边时按数组顺序连"sequence"边，把叙述顺序当因果；节点 tooltip 读的 `data.state.{level,personality,abilities,changes}` 来自从没写过的 `PersonState`，整块永不渲染 | **已修复**：API 改具名参数对象并删掉 `chapter_range`/`combos`/`location_text`/`gender` 等恒空字段；泳道图删掉自造边与 `properties.conflict_*` 这些后端从不返回的字段，只画真 `causality` 边；tooltip 改读 `states[]` + `chapter_label`。同时修掉 G6 v5 下从未生效的 `comboId` 写法（v5 要 `combo`） |
| N18 | `.gitignore` 的 `models/` 规则未锚定，会静默忽略任何新增的 `app/models/*.py` | 规则匹配任意层级目录名；`git ls-files backend/app/models` 显示已有 2 个文件被跟踪（所以现有代码没炸），但新加一个 model 文件会不进版本库 | **已修正**：改成 `/models/` 只锚定 backend 根目录那一个 |
| N19 | 矛盾面板有 5 个"暂未实现"却伪装成接口的函数，外加 3 个"开发中"占位页 | `conflict.api.ts` 里 `return []` / `return null`；`ConflictRelationshipGraph` / `ConflictTimeline` / `AddConflictDialog` 全是占位壳 | **已删除**（含"新建矛盾"入口，因为那个入口只会弹出"开发中"）。要恢复手填矛盾，应该照 `POST /api/conflicts`（真路由）做一个真表单，而不是把占位页接回来 |
| N20 | 五处进程级/实例级可变状态挂错粒度，使"同进程并发两个 Agent 运行"从原理上不可能成立 | 流式结果挂在**按模型名缓存复用**的 Provider 实例上（`llm._stream_result`）；压缩池是模块级单变量；`AgentRunContext.__aexit__` 把 contextvar 置 `None` 而非恢复外层；作品路径在工具/提示词层现读全局单例；取消注册表一会话一个 task 且不认识父子 | **已解决**（`refactor/agent-concurrency-foundation`）：`StreamResult` 槽位由调用方持有；压缩池进 `AgentRunContext`；`__aenter__` 捕获外层、`__aexit__` 逐条恢复；`current_project_path()` 成为读与写两侧的唯一路径权威（含 `save_chat_message` 的事件流落点）；取消注册表成树 + 一会话多 task。另补 POST /chat 的会话临界区与 notices 的分消费者游标。**这一条不影响单会话单运行的今天，因此当时不构成缺陷——它是"并行/委派"的前置地基**，见 `docs/harness-alignment.md` §「决策：不引入 subagent」的 2026-09-06 复述 |
| N21 | 会话「过程」有三份互不相等的折叠，UI 显示不全与刷新前后不一致是必然结果 | ① Python 保存期 `ws_agent.py` 的 `collected_events` ② TS 实时期 `useChatStream.handleSSEEvent` ③ Python 分析期 `event_log.trajectory()`。同一份工具调用既在 `tool/call`+`tool/result` 事件里、又在 `assistant/message.reasoning_steps` 副块里（劣化副本）。另：`trajectory()` 的 `next()+sorted()+<seq` 配对**实跑已复现错配**（因该字段零消费者而无声） | **已诊断，方案已审定（v1.1）**：见 [`docs/transcript-projection.md`](./docs/transcript-projection.md)。主干是**四车道**（done 后端合成 / now 派生 / next 走既有 `update_goal` / answer 模型正文），支撑原则是「**凡后端已知的绝不让模型转述**」—— 实测原【阶段结论】在 62 个工具轮里只命中 **33.9%**，且它要求模型复述后端已知事实，冲突时面板可信度归零。方向 = 采纳 harness「UI 是事件流的可重放投影」这条纪律，但把折叠权威放后端 `transcript.py`（唯一主动偏离）。同时**否决**在 transcript 层支持多候选答复：它会污染跨轮上下文，而提案层已全额提供该能力。N20 是它的前置：并发地基没清之前做这件事，会把错配同时放大到 N 个运行上 |
| N22 | 投影重构收尾后，仓里还留着**整片整片的零读者代码**：前端自己那份"消息存储"、写不进也读不出的结果卡片链、四份互相矛盾的 `window.electronAPI` 声明、只有测试在读的派生视图 | 逐个符号复核 importer（按 import 形态而非同名文本命中；`rg --fixed-strings` 那种数法会把同名局部函数与文档算成引用）：整仓 **48 个文件删除（后端 29 / 前端 19）**，代码侧合计 `+496 / −10395` 行（不含文档） | **已清理**：后端删 `artifacts` / `streaming/` / `services/{preview,verification,email,minio,conflict_system,deepseek}_service` + 那条模板孤岛 / `services/{outline,task}` / `utils/{api,paragraph_formatter,word_counter,recaptcha}` / `core/log_utils` / `middlewares/response_formatter` / `novel_services/schemas` / `result_materializer` + `endpoints/agent_results` + `StorageConfig.get_agent_results_dir` / `sse/{README.md,frontend-example.ts}` / 两个 migrate 脚本 / `events_of_type`+`conversation_history`+`token_stats`+`tool_calls` / `SessionTokenStats.{reset,reasoning_ratio,content_tokens}` / `initialize_sse_queue`+`reset_sse_queue`（队列绑定唯一入口收成 `set_sse_queue`，`RunContext` 不再伸手进别人的私有变量）；前端删 16 个零 importer 文件 + `chat.types.ts` + 两个孤儿 css，`chat.store.ts` 从 448 行收到 55 行（只剩"在看哪条会话 + 输入框 + 模型选择"），`api/sse.client.ts` 删掉那条不可达的 EventSource 分支并让 `disconnect()` 真的中止 fetch 流。**顺手修掉四处真 bug**：① `TokenTracker.end_session` 生产零调用 → 每轮往进程级单例 dict 里留一条永不回收的记录；② `record_llm_request` 没传 model → `llm/request.model` 恒为空串；③ `runtime` 那帧 `push_done` 落进已无读者的队列（前端真正收到的 DONE 一直是传输层发的）；④ `record_notice` 超阈值静默裁断 → 现在裁了就当场 warning，且不为此铺一条零读者的 `truncated` 上线通道。**刻意留着三样**：~~`record_step` 与 `step/*` 常量~~（N23 里随历史会话一起删了）、`DELEGATION_POINTER_FIELDS`（跨语言对账锚点）、`transcript.py` 的双路等值参考实现。复发防护：`tests/test_module_imports.py::test_no_dangling_reference_to_zero_reader_modules` |
| N23 | 为"改造前的历史会话"留的兼容层是**一条会主动猜错的路径**，而会话 id 同时有两个产地 | ① 投影里"没有 `call_id` 就按到达顺序 + 同名配一对"的旁路：猜对猜错在界面上长得一模一样（§2.4 的机理），而 `record_tool_call(call_id=None)` 是可选形参，所以"忘了传"不报错、只让投影退回猜；`record_step` 与 `step/*` 常量同理只为老 jsonl 存在。② 前端 `createSession()` 自己 `session-${Date.now()}` 造号，后端 `/chat` 另有一条 `session_{uid}_{timestamp()}` 兜底 —— 两个产地两种格式；毫秒粒度下两个窗口同毫秒开会话会让两条对话写进同一个 `events/{id}.jsonl`；而刚造出来的号后端还没有文件，UI 立刻去读它的投影 ⇒ 用户看见 `会话不存在: session-…`。③ `session_id` 直接拼成文件名，但白名单校验只写在 `ws_agent_sessions.py`，`/chat` 这条同样拿客户端字符串拼路径的入口没调用它 | **已解决**（步 9）：盘上 4 条改造前的会话按作者要求清空 ⇒ `legacy_format` 诊断、`ToolNode.legacy_pairing`（含前端镜像与那枚"旧格式"chip）、猜配旁路、`record_step`/`step/*`、崩溃修复里"按名字配最早那条"的旁路**整条删除**；`call_id` 改成必填（忘传即 `TypeError`），缺凭据的事件折进投影时记 `missing_call_id` 且那一格永远配不上结果 —— **宁缺勿猜**。号收成唯一产地 `event_log.new_session_id`（µs 时间戳），"新对话"在前端表达成 `currentSessionId = null`、真号随第一帧带回由 `adoptSession` 采纳；`GET /transcript` 对不存在的会话仍报 404（"没有过程"与"没有这条会话"是两件事，不许把后者折成前者）。校验搬到拼路径的那个模块（`is_valid_session_id`，且必须以字母数字或下划线开头 —— 光 `[\w.\-]{1,128}` 时 `..` 能过），端点翻译成 400。复发防护：`test_module_imports.py::test_session_back_compat_layer_stays_gone` + `::test_session_id_has_exactly_one_minter_in_the_frontend`，变异 8 条全杀，详见 `docs/transcript-projection.md` §10.17 |
| N24 | **审阅闸门与对话通道之间没有桥**：作者说「确认」，agent 手上没有任何能把待审提案落地的工具 | 实测（7 条会话流 / 84 轮 / 220 次请求，四份只读探针）：**闸门射程内 90 次成功写入章节正文，81 次（90%）停在待审**（分母只数写进 `chapters/chapter_*.md` 且成功的调用；非章节文件 30 次、新建章 11 次都在射程外）；29 个工具里零采纳入口（立项时的读数；本条收口后是 30 个，第 30 个正是补上的那一个。`apply_hunks` 在工具层零调用），唯一写盘路径是 `POST /chapter/proposals/apply`（作者点按钮）；服务层**有批拒无批采**（`discard_task_proposals` 存在、无对应 accept）；前端却**已有**批量把手（`proposal.store.ts:235 acceptAll` + 「全保留」）。真实第 15–16 轮：作者「确认」→ 15 次工具 → 答"7 处改动一处未落盘"；「我批了」→ 27 次工具 → 答"全部 13 处已落盘"。根子在回执那句 `作者逐处同意后才会写入`（`file_tools.py:330`）**没说同意走哪条通道** | **已根治（两半均 2026-10-24 落地）**：规格与判据见 `docs/harness-alignment.md` §E5。**第一半只改文案**（三处：resident 能力 `chapter-dialogue` 的正文、闸门回执、`_PENDING_ONLY_NOTE`，把"同意走编辑器顶部「全保留」"这条通道说出来；实测 `agent_system.json` 里"闸门/提案"只写在 `delegated` 那一支，作者那一支四条准则一条没提，`chapter-dialogue` 正文四个关键词零命中 ⇒ "确认即执行"这条准则被写在了一份没有确认通道的系统里）。判据 `tests/test_pending_channel_disclosure.py`（落地时 7 条，现 **9 条**；断的是**渲染后的 system** 而不是源文件文本；另有一条钉"文案念的把手名必须对得上盘上真有的控件"——逐处只有 ✓/✗ 图标，没有文字按钮，那是我第一版从前端注释里抄出来的一个不存在的按钮）；零风险、不动能力面。**第二半把通道本身补上**：① 契约 1 —— 采纳逻辑从端点抽成唯一实现 `services/chapter/proposal_landing.py::land_proposal`（六态 `Landing`，端点只剩"状态→HTTP 码"的翻译层，服务层那条"有批拒无批采"的不对称随之收平）；② 一次性授权凭据 `services/chapter/pending_approval.py` —— 由**传输层在会话锁内**把"作者按下发送那一刻这一章悬着的 proposal_id 清单"快照进 `user/message` 的 metadata（模型没有任何写事件流的工具 ⇒ 它造不出这份凭据）；③ 零参数工具 `land_pending_proposals`（连章节号都不收，章节从凭据读；AST 封条钉参数面为空）。判据 `tests/test_pending_landing.py` 14 条（T1–T8）；前端那枚「同时保留本章 N 处待审改动」开关**默认关闭、一次一投**。代价：静态 system 共 **+724 字**（4224 → **4948**，见 §3.2）—— 第二半那 +208 里有相当一块是**返工**：多了一个入口之后，第一半"点头都在对话框之外"那句话变成谎（新那枚勾选框就长在对话框里），三处文案全改写，并补一条反向判据钉它不许回来。**刻意不与 §6.7"批量保留不做"翻案**：那条的判据是"作者当时对着什么"，而审阅操作条就长在正文之上 ⇒ 射程收到当前章之后，"对着那一段"从风险项变成前提；同批**否决**了一个按章整批落的便利入口（语义比凭据快照宽一档，会落掉作者没看过 diff 的新提改动）。同批**否决**原 P4「对话行为分类器」：锚点实测 33/33 全在场、确认词几乎每轮都触发了动作，病不在听懂没听懂，在没有可执行的动作 |
| N25 | 模型**拿不到任何"现在"**，却能看到四个口径不一的钟 —— 于是它答「几点啦」只能猜或只能拒 | 作者实录的一轮里 agent 答"拿不到真实时钟……联网搜到两条互相矛盾的缓存页，这与搜不到同样是不可信的信息，**因此时间我不猜**"。**"拿不到时钟"是假的**（后端就跑在作者机器上），真病灶三条全部实测：① `providers/builtin.py` 全文**零处** `datetime`/`now()`/`strftime` ⇒ 常驻上下文没有一段是时间，这一轮递给模型的字节里不含"现在"；② 它**能**看到的时刻全是裸的 —— `notices` 落 naive 本地不标口径、`tracking/context.md` 落 UTC 带标、`tracking/timeline.md` 落 **UTC 却不标**（比本机钟早 8 小时，最坏的一个）、`scan_market` 那句"抓取时间"naive 不标而它的用途恰恰是让作者判断这榜新不新；③ `app/core/timezone.py` 自称"统一使用上海时区"、带 5 个函数、**全仓零处 import** ⇒ **一个没人读的产地不是产地，是个更贵的注释**，它还给了后来人"这事已经有人管了"的假象。同批修掉一个**先前就存在的谎**：`timeline.md` 只在建文件时渲染模板，「最后更新」永远停在第一条，而 `chapter-dialogue` 正文明写让模型读它 ⇒ 模型读到"这本书三周前更新"，下面一行写着刚才 | **已根治**：立 `app/core/clock.py` 为**唯一产地**（`now()` 返 aware 不返 naive —— naive 串一落盘就再没人知道它是哪个钟读的；`stamp()` 给人读、`file_stamp()` 给落盘，偏移跟在**每一行**后面而不只写在页眉），注入 `current_time` 段（resident 认领、排注册表首位 = 其余各段的公共坐标系；**只进动态上下文** —— 漏进 system 就整段作废前缀缓存）；四处消费者全改接；孤儿模块**删除**。时区取**本机**而非写死上海（桌面单机形态下作者坐在自己机器前，替他决定他的钟在哪不该我们做）。历史行**不改写**（作者认得自己当时看见过什么），但真有过旧行时必须在页眉说出来，且**只在真有说的时候说**。复发防护：`tests/test_clock_authority.py` 十四条判据；两把"唯一产地"尺子都从**字符串匹配升到 AST**（按字符串扫会抓到 `notices.py`／`clock.py` 里"这里原先是什么口径"的注释与 docstring，为了变绿就得删证据；按 IANA 名**形状**扫则抓回 `状态：Active/Resolved` 这类文学枚举 —— 本仓提示词里到处是斜杠枚举，**按形状判就是按误报判，而误报的下一步一定是放宽判据**）。同批**否决** `get_time` 工具：按需的前提是模型知道有这东西可取，它没想起来时不会说"我没查"、会直接猜 |
| N26 | **创作认知层整条断链**：`emotional_engine` 被提示词要着、被读侧当着数据用，但**中间两道手根本没接**；而创作判据用的词与观测落盘用的词是**两套互不相交的枚举** | 只读探针实测真实作品 2 部 / 11 份 L1：含 `style_features` **11 份**、含 `emotional_engine` **0 份**。断在三处，全都**不报错**：① 提取提示词第 7 节要五个字段，`L1ExtractionResult` 却没这一格 ⇒ Pydantic v2 默认**静默丢弃多余键**，`model_validate_json()` + `model_dump()` 一路绿灯；② 就算 schema 认了，`_extract_l1_raw` 的返回 dict 与 `atomic_unit` 的落盘 dict 各有一道**白名单**，两道都没点它；③ `analyze_structure` 三处 `.get("emotional_engine")` 照读不误，把「从没测到」印成「**高强度章节: 0 章**」—— 读者是 agent，它会当成事实转述给作者。同批实测另三处：「黄金三章」有**两个产地**（`rules/golden_three_chapters.json` 与工具那格同名函数），工具侧 docstring 宣称三条检查**从未实现**，`description` 谎称"会自动触发提取"（该函数里连一次 `extract_chapter_l1` 调用都没有）。⇒ **同族第三次失效**（前两次：`entities/relations` 被落盘白名单吞、faiss 实体库 `added` 恒 0），所以这轮修的不是三个 bug，是**给四道手立一条对账判据** | **已修第一刀**（规格 [docs/harness-alignment.md](./docs/harness-alignment.md) §E6）：补 `EmotionalEngine`（五字段全 `Optional` 且 `intensity` **无默认** —— 写入侧不许有 plausible default，照 `StyleFeatures` 纪律）+ 两道白名单补键 + 读侧**覆盖率申报**（`_emotion_coverage` / `_coverage_phrase`，零覆盖时明说"提取时没落盘，不代表这本书没有情绪设计"，且**不给空表空曲线**）；`_analyze_golden_three` → `_analyze_opening_density`（一个名字一个产地，铁律只住 `rules/`）；description 重写为"①不会替你提取 ②不判黄金三章铁律 ③没落盘会直说没有数据"。**认知侧**：作者给的口径「情绪优先级绝对高于文笔」落进 resident 能力正文新增 `[情绪优先]` 一节，**位置在 `{% if not delegated %}` 之前 = 两支共享**，代价两支各 +640 字（见 §3.2）。这条落地时当场发现**判断词表 ≠ 观测词表**（旧枚举"爽感释放/紧张好奇/意难平/治愈满足/愤怒复仇"与四感一字不同）⇒ 换观测侧词表，且**换词表只有旧数据零覆盖时免费**（旧 11 份不回填，读侧用覆盖率当场免责）。**这一刀刻意没做**：不批量重提取（真花钱 + 改写作者已看过的索引）、不动 `rules/*.json` 的 `activation`/`injection`（仍零读者，见 N6）。复发防护 17 条判据：`tests/test_l1_extraction_contract.py` 8 条（T1–T7，AST 认 dict 字面量与 `.get` **接收者名**）+ `tests/test_emotion_priority_doctrine.py` 9 条（T8–T10：两支在场 / 词表三处逐字相等 / 产地集合恰好三处）。**封条自己写宽过两次**，处置都是**升尺子层级**而不是放宽判据：① 把 `meta.get("title")`、`tree.get("conflicts")` 这些嵌套层读取算成了对顶层原子单元的读取 ⇒ 改认 AST 接收者 + `assert read` 防空转；② 墓碑判据按文本扫，抓到了**我们自己在源码注释里写的事故证词** ⇒ 注释改成不点字面，那条判据改**认调用形状**（这一格里没有该调用）而不认文本 |
| N27 | **工艺知识的装载只有一句话在管，而那句话零背书**：能力正文写「强制规则文件，创作/修改对应场景时 read_file 加载」，可全仓没有一处代码知道这一轮读没读过 | 先扫 9 份会话事件流（**348 次 `read_file`**，三个 `*_fork` 会话把同一段历史各抄了一遍 ⇒ 按动作序列去重，不去重分母会虚高）。实测：**做了正文级写入的轮次里只有 6/22 = 27.3% 在本轮读过工艺料**；而读过的那些轮 **6/6 全是先读后写** ⇒ 病灶不在"读得太晚"，在"根本没想起来读"。措辞的产物是 `rules/`（「**强制**规则文件」）被读 **13 次** vs `refs/`（「**按需** read_file」）**5 次** ⇒ 这个词真的在改变行为，也因此它不成真时伤害最大：模型可以（也确实会）回答"已按写作规则检查过"。同批实测另两处谎：13 份 `refs/*.md` 第 5 行自述的加载路径全是 `read_file("data/writing_references/xxx.md")`，**那不是白名单通道**，照它读必得"文件不存在"；`file_tools.py:382` 写着「两个目录为后端内置知识库（**只读**）」，而只有 `json_edit` 拦得住，`write_file`/`edit_file` 走同一个 `_resolve_safe_path`、**写侧零拦截**。⚠️ 一条**被证伪的假说**也记在这里：我以为那行错的自述路径是漏读的成因 —— 实测模型**从没照它读过一次**，它是潜伏的谎，不是这 27.3% 的病因 | **已修第二刀**（规格 [docs/harness-alignment.md](./docs/harness-alignment.md) §E6 第二刀）：① 新开 `services/craft/loading.py`，把「本轮读过哪些料」收成**事件流的纯投影** —— 不挂 RunContext、不加模块级 dict，因为 `agent_node.py` 明写着"那份清单是 tool/call + tool/result 的第五种表示，已随投影切换删除，删掉不要补回来"；与 `capability_tools._active_capability_ids()` 同形；折不出 `turn/start` 边界时**闭嘴**（不把"读不出"静默补成"没读过"，照 `decisions.py` 的 `unreadable` 纪律）。② 四条写正文出口**尾部**挂提醒：`_write_file_fn` / `_apply_edit` / `_create_chapter_fn` / **`_review_gate`** —— 最后这条最要紧，闸门命中时是整体 `return gated`、成功回执那句根本不构造，而实测 90% 的章节写入走的就是这条 pending 路 ⇒ 漏挂它等于在最常动笔的路上不说话；同时 `agent_node.py` 用 `startswith(PROPOSAL_MARKER)` 认闸门 ⇒ **只许尾追不许前插**，判据认的是那个表达式形状。③ 「这一章适用哪几份」**读盘上文件自己的 `activation.chapter_range`**（`"1-3"`），不在代码里另抄一份 —— 那是那个字段在本仓的**第一个**读取方，N6 由此从"零读取方"改成"接了 1/4 个维度"；形状读不懂就退回"适用于所有章"并 warning，**不猜范围**。④ 13 份料的自述路径改成真通道，判据不比对字符串而是**要求真解析器 `_resolve_refs_path` 解析到它自己**。⑤ 「只读」收成唯一产地 `REFS_READONLY_REASON`，三个写盘点共用一句 + 都真拦。**刻意否决两件**：硬拦（未读不许写）—— 它会把"作者同不同意"（§E5 闸门）与"你读没读书"混成一种东西，且作者说「开始吧」时 agent 要多花一轮才能动笔；`injection.target="system_prompt"` 自动注入 —— 每轮多付两千余字，而"该读哪份"这个判断正是希望模型自己做的动作，替它决定就把白金降级成模板（**重新评估的触发条件**：若这刀上线后读规则率仍 < 50% 再谈"由代码替它读"）。**变异验真留下了物证**：撤掉 `write_file` 的只读守卫那一轮，测试当场把 `app/data/writing_rules/rhythm_control.json` **整份覆盖成 `{}`**（已从 git 恢复，content 551 字与 §5.3 的账一致）—— 这是"注释声称的约束没有代码背书"在本仓最硬的一份证据。判据 22 条 `tests/test_craft_loading_reminder.py`（T11–T21，编号续 §E6 第一刀的 T1–T10）；代价两支各 +87 字（见 §3.2）。**没做**：料的重组（`refs/show-dont-tell.md` 与 `rules/show_dont_tell.json` 双产地、`opening-design.md` 里那份同名铁律、10 份零读者料、`deslop_tool.py` 硬编码的第三份"工艺要求"）全在第三刀（实读后发现病灶不是"重复"而是"互相打脸"，口径冲突那一半已由 **N29** 收口，去留属下一口）；**27.3% 这个率本身没有读数下家**（这刀让"读没读"可折，但没人统计它 —— 别拿"上线了就有效"当结论）。⚠️ **本条那批读数的口径见 N28 的订正**：9 份会话 / 348 / 13 / 5 四个数含分叉副本与子运行，去重后是 **7 份 / 274 / 9 / 3**（结论不变） |
| N28 | **探针读数没有产地，而登记在册的三格数字被分叉副本虚高**：同一份会话历史被 `fork()` 逐字复制进三条 `*_fork.jsonl`，任何"扫全部 jsonl 数一遍"的读数都会把它数两三遍 —— 而当时没有任何判据替它兜底 | 起因是给 §E6 第二刀那条"装载率没有读数下家"补下家：`services/analytics/craft_loading.py` 用**血缘头** `boundary_seq` 剔掉复制前缀（`event_log.fork` 把复制边界落成**具体 seq**，正是为了这一刻能被读出来；比"按动作序列猜签名"可复核），复算了那批读数。两条独立去重法给出**同一个分母**（22 个动笔轮次 / 6 轮读过料 = 27.3% ✅），同时抓出四格虚高：**9 份会话 → 7 份**（数文件时把 `*_fork.jsonl` 与 `*_sub_*.jsonl` 当成了新会话，而另一部作品的 `agent/events/` 目录是空的 ⇒ 作者直接发起的会话只有 3 条，样本是 **1 部作品**）、`read_file` **348 → 274**、`rules/` 被读 **13 → 9**、`refs/` **5 → 3**（`10 份从未被读`这类"从未"判据不受副本影响 ✅）。另两处口径病一并现形：① **射程不同的动笔不能混算** —— `create_chapter` 建新章不过审阅闸门（实测 9 次建章 0 次停在待审），把它混进分母，"闸门射程内 90%" 会算成 78%；去重后射程内是 **60/69 = 87%**，而 §E5 那晚的 81 待审 / 20 落盘（含建章 11）在**未去重**口径下被逐格复现 ⇒ 两边说的本来就是同一件事，只是都没去重。② `tool/call` 的入参判据**看不见 `create_chapter`**（它没有 `file_path` 参数，路径是发号之后回传的）—— 今天这批数据恰好没踩到（12 次建章都落在已有正文写入的轮次里），但那是运气不是口径 | **已修（2026-10-27，§E6 第二刀·补）**：读数落成 `services/analytics/craft_loading.py`（**存一轮一行的 `TurnRecord`、所有计数与率现算**；分母为 0 时返回 `None` 而不是 `0.0%`；四种下落键恒在，缺格与零分开）+ 下家 `scripts/report_craft_loading.py`（现算不落盘，读者是造系统的人，与 §6.13 那一族同形）。三条"只有一个家"由 AST 封条钉住：`call_id` 配对只许走 `transcript.fold()`（`trajectory()` 记过自己写一份配对的教训）、跨会话读事件流只许走 `decisions.session_events`（本次由私有 `_events_by_session` 提公开名；那个目录在仓里已被四处各拼一遍，统计层再拼就是第五处）、动笔名单只许引用 `agent_node.CHAPTER_WRITE_TOOLS`。待审的判据引用 `chapter_proposal.PROPOSAL_MARKER`，与运行层认闸门用的是同一个字符串契约。判据 18 条 `tests/test_craft_loading_stats.py`（T22–T33，编号续 §E6），四组变异各撤一次全部当场红。**没做**：这条提醒的**疗效仍是零样本**（`REMINDER_MARK` 在事件流里出现 **0** 次 —— 第二刀昨天才提交，之后没有真实会话跑过 ⇒ 读数目前只有基线价值，"抬起来了没有"要等新会话）；作者界面那一格仍属"独立面板"欠账；投影把 `result` 裁到 600 字（事件流存 4000）而那句话挂在尾部 ⇒ 提醒次数只能报**下界**，修它要动 §E5 契约 11 那条"只许尾追" |
| N29 | **工艺料里同一件要求有多个产地，而它们不是"重复"、是互相打脸；两处还指示模型去读一个盘上不存在的读数**：§E6 第三刀原登记为"料的重组"，实读 16 份料之后病灶换了形状 | 四组口径冲突（A–D）＋一条装载读数（E），全部实读加只读 `grep` 得出：**A** 钩子/情绪密度四个产地四组数 —— `rules/rhythm_control` 写每 **500** 字一个钩、`refs/hooks-chapter` 写爽文 **3000** / 情感文 **5000**、`rubric-qidian` 3000、`rubric-fanqie` 1000，最大差 **6 倍**；**B** 「章尾不许这么收」三个产地且**条目互不重合** —— `golden_three_chapters` 禁"他睡着了/天亮了/纯环境收尾"，`hooks-chapter` 禁"总结感悟/升华感叹/哲理收尾/伏笔预告"，`deslop_tool.py` 的 `CHAPTER_END_PATTERNS` 检 5 条正则且 label 是自己起的；而 `deslop_chapter` 在真实事件流里被调 **22** 次（⚠️ 初稿记的 36 未剔分叉复制，与 N28 那四处虚高同族；写正文工具之外最高频的创作类工具，结论不变）⇒ 模型按一份自检说"没问题"、工具按另一份报出五类，两份结论并存时系统里没有任何一处说哪份准；**C** `refs/opening-design.md` 里那一节标题就叫「黄金三章铁律」，内容却与 `rules` 那份不同源（开头触点 **500** 字 vs **300** 字）；**D** 两处**悬空引用** —— `golden_three_chapters` 要模型给六个「评分维度（1-10）」打分，而这六个名字**全仓只命中那份 json 自己**；`rhythm_control` 的「情绪张力值指南」要"根据当前情绪张力值"分档，而 `tension_level` 那族字段的**生产者早已整块删除**（§5.3 与 `state.py` 都记着，`min_tension` 因此一直没接，见 N6）。⚠️ 同一批读数里更严重的一条（登记在 harness §E6，作为 E）：`rules/` 三份**全被读过**（9 次）、`refs/` 十三份**十份从没被读过**（3 次）⇒ 第二刀那条只读提醒治好了"强制"的谎，同时把 `refs` 的零读者状态**制度化了** | **已修第一口（2026-10-27，A+B+D 收口、C 只改名；内容去留留给下一口）**：口径合一**由作者定形**（内容判断不许我们替作者做）—— 密度：**3000/5000 是对的、500 是当初拍的** ⇒ 题材三档落进**被读的那一族** `rules/rhythm_control.json`（数字留在没人读的料里等于没有产地），`hooks-chapter` 改成引用，平台线与题材线的关系写成**覆盖**（"以平台线为准"）而不是并列；章尾禁项：合并成 7 条唯一产地，`deslop` 的 label 必须是它的**子集**（判据从 AST 取 label 比对，不比对文案），清单里那两条叙事判断**故意没有正则**（宁可少检也不假装检到）；`opening-design` 改名「前三章的任务清单」+ 写明冲突时以 rules 为准（**只改名不写覆盖关系 = 把矛盾藏进标题**）；六个假维度**整条删**（不许留没人接的评分框架），张力四档**保留但改口** —— "这个数系统不给你，你自己判断"，并指出真能回看走势的那条路是 `analyze_structure`（读 `emotional_engine.intensity`，没落盘时它会直说没有数据）：**有用的指导不许因为一处错账被顺手删掉**，这与六维"除了让人编数之外没有任何用途"是两种东西。规格与契约 18–20 见 [docs/harness-alignment.md](./docs/harness-alignment.md) §E6 第三刀·第一口；判据 9 条 `tests/test_craft_knowledge_single_source.py`（T34–T37，全认文本形状而不是整句相似度），四组变异各撤一次**五条当场红**（撤"哲理式收尾"那一次同时抓到"产地缺格"与"检测器检了清单里没有的东西"两条 —— 那正是要防的分叉现场）。代价：`rules` 三份 `content` 1603 → **2072** 字（涨的 469 字全是"把副本收进产地时必须有说全"那部分 —— **给"单一产地"定了价：副本看着省字，代价是两处数字各说一套**，见 §5.3），常驻 system 两支各 **+2**（现量 **5677 / 4573**，见 §3.2）。**没做（下一口）**：10 份零读者料的去留（得先谈装载机制，就是那条 E）；`refs/show-dont-tell.md` 与 `rules/show_dont_tell.json` 的**合并**（两边各有对方没有的内容，删任一份都会丢东西 —— 那是内容创作不是口径收口）；`deslop_tool.py` 其余五组词表（L1/L2 禁用词、弱化副词阈值、叠加式描写、论文体、三连排比）检的东西**清单里根本没有**，属同一族待收。⚠️ 另登记一条：**这一口自己造了两处新的不可执行**（把「B 档」与「平台线」写进产地时，定义与权威都押在实测零读者的料上），连同顺尺查出的旧词表活口一起收在 **N30** |
| N30 | **产地把「这说的是什么」押在装载不到的料上；而词表与标尺的封条只扫「已知产地」，真漏口恰好在它外面**（§E6 第三刀·第二口 —— 一半是本仓上一口自己造的） | 三条全部实测：① **F（倒退，我们造成）** 第一口把「每 500 字一个钩子」换成「每 3000 字至少 1 个 **B 档**钩子」，数对了，可 A/B/C 的定义留在 `refs/hooks-chapter.md`（`scripts/report_craft_loading.py` 现跑：**被读 0 次**），同节「以平台线为准（见 `refs/rubric-*.md`）」押的三份**也全 0 次** ⇒ 那三条密度线**没法执行**，而 T34 当时全绿 —— 它只钉「别处不许抄数字」，没钉「引用方要能被装载到」。② **G（既存）** `refs/short-writing-workflow.md` 要「每个情节点标注情绪强度（**-9 ~ +9**，虐为负）」另写「虐≥8，爽≥7」，而观测侧 `emotional_engine.intensity` 是 **1-10 且不带方向** ⇒ 同一个「8」两种读法，`analyze_structure` 只认 ≥7。③ **G′（既存，最硬的一条）** 顺着标尺查到 `tools/knowledge/short_story_tool.py` 的四个 `emotion_target` 存的正是**第一刀换掉的旧观测枚举**（工具每被调一次，就把一套系统已经不用的词送回模型眼前），`refs/writing-workflow.md` 还另写了一套五词「核心情绪」清单 —— 而**那份是被读过的（1 次）**。⇒ 为什么判据一直绿：`STALE` 只在**三处已知产地的局部**扫（那一句、那一段、那一节）。**换了词表 ≠ 清了词表**，这与「注册了 ≠ 挂载了」是同一条教训换了对象 | **已修第二口（2026-10-27，规格 [docs/harness-alignment.md](./docs/harness-alignment.md) §E6 第三刀·第二口，契约 21–23）**：作者三处定形 —— ① 档位定义（三行）与「每章至少 1 个 B 档」这条**底线**一起收进 `rules/rhythm_control.json`，`hooks-chapter.md` 改成只讲「钩子长什么样、往哪埋」；② 平台线从「以它为准」改成 **「你读它之前它对你不存在」+ 要用先 `read_file`**（把装载动作写进让渡关系里，而不是假设它已经发生）；③ 情绪标尺只剩一把：料里的双极刻度与工具的「虐≥8 / 爽≥7 / 甜≥6」**数字整条去掉**、标尺对齐 1-10、方向交回四感，四个 `emotion_target` **全换成四感**（abuse→危机感 / revenge→爽感 / suspense→期待感 / romance→代入感）。判据新增 7 条 T38–T41，**五组变异各撤一次七条当场红**（把 `emotion_target` 改回旧词 → T38 + T39 **一起**红：一条说「有活口」，一条说「是哪个值」）。**两把尺子是升了层级而不是放宽**：`STALE` 的射程从三处产地扩到**整棵 `app/`**（认形状 —— 带不加号、补进当年漏收的「震撼+痛快」）；`D3` 的锚从「哪些文件出现『情绪优先』字样」升到「哪些文件**抄了判据本体**」（那张表 / 四感连串 / 「无效内容」那句三选一）—— 因为契约 18 要求的**指路**必然让字样多出来，按旧锚它会把这条刀想要的做法判成违规；另配一条镜像判据说清「指路的一方不许顺手把表抄下来」。证词处置照旧：`hooks-chapter.md` 里那句「每 3000 字…」被 T34 当场抓到（**本仓第五次**）⇒ 改成**不点字面**而不是放宽判据；`write_short_story` 那条**从 AST 取字面值**，好让「这里原先是什么」的证词留在注释里不触发尺子。代价：`rules` content 2072 → **2288**、13 份 `refs` 12037 → **12748**（全在**按需那一侧**），**常驻两支 ±0**（5677 / 4573 —— 这一口没动能力正文一个字，见 §3.2 第五笔与 §5.3 那两段定价）。**没做**：料的去留（10 份零读者 + `show-dont-tell` 双产地合并 + `deslop_tool` 其余五组词表）、`opening-design.md` 那处 500 字与产地 300 字的去留（只留了覆盖声明）、`short-story` 能力正文与那份料的重复段（注入侧必须自足，谁是产地还没定）、`hooks-suspense.md` 的「悬念强度五级 + 过渡章/关键章」（同族但更弱 —— 它没冒称系统给数，**登记不修**），以及最贵的 **E 条装载机制**（提醒只点名 `rules/`，`refs/` 十三份十份零读者被制度化） |
| N31 | **E 条·第一小口：`[写作参考]` 那句「按需 read_file」零背书，而那条「上线后 < 50% 再谈由代码替它读」的门槛没有分母产地**（装载机制的账只收了措辞那一半） | 两件事都实测：① `services/craft/loading.py::load_reminder` 的触发条件是「本轮读过 `rules/` 就闭嘴」、文案只列 `rules/` 三份 ⇒ `refs/` 十三份**没有任何一处统计它的装载**，而常驻能力正文那句「内置知识库，按需 read_file」听起来无害、却与那句「强制」同族 —— 模型说「已按写作参考检查过」时**系统里没有一处能否证**（读数侧反倒看得清：`rules_rate` 22.7% vs `any_craft_rate` 27.3%，差值只有 1 轮；refs 每份被读次数最高的也才 1 次）。② §E6 第二刀留的那句触发条件**缺的不是阈值，是分母的产地**：基线 22.7% 看着已低于 50%，可那全是提醒出现**之前**的行为（上线后样本 **0 轮**，`REMINDER_MARK` 在事件流里出现 0 次）⇒ 拿基线触发它 = **拿基线当疗效**，与「拿愿望当结论」是同一个错的镜像面 | **已收措辞那一半（2026-10-27，规格 [docs/harness-alignment.md](./docs/harness-alignment.md) §E6「E 条·第一小口」，契约 24–25）**：作者选定**只改措辞、不碰机制** —— 理由：机制改完同样无法验证（疗效仍是 0 样本），而"那句是不是真话"当场能验。① `[写作参考]` 补上「**refs 系统不数**、盘上没有凭据；真读了某份就**报出文件名**让作者去核」—— 把可核对的动作交给作者，而不是假装有一双眼睛在看。② 那条门槛**安上下家**：`craft_loading` 多打一行「重新评估门槛」，分母写死成 `first_reminder_ts` 切出的那一段，**没样本时输出"不具备评估资格"**并当句写清基线不许拿来触发；`--json` 里 `reassess_triggered` 无样本时是 `None` 而不是 `False`（**"不满足"与"没法判"是两件事**），有样本才给达/未达结论。判据 T42（认**渲染后的两支** system，另带一条对照断 `rules` 族那句"会数"不许被顺手删掉）+ T43 两条（没样本必须说没资格 / 有样本必须翻转成结论）；**五组变异各撤一次各红一条**。⚠️ 这笔账的形状特殊：那三行进的是**每轮都付的常驻前缀**，两支各 **+138 字**（5677 → **5815**、4573 → **4711**）—— **给"没人统计"说句真话，比补上那个统计更贵**（与 N30 那口"花的字全在按需侧"正好相反，见 §3.2 第五、六笔）。**机制那一半仍未做**：`load_reminder` 依然只认 `rules/`；要不要给 refs 装产地（点名"本轮一份 refs 也没读过"，或给 13 份料加适用声明）是下一个决定，且受 §E6 第二刀那条否决约束 —— "该读哪份"这个判断正是希望模型自己做的动作。E 条剩下的欠账（含 10 份零读者料的去留）仍排在内容判断之前 |
| N32 | **镜子读数：模型那句"我检查过了"以前只有它自己的说法；而这一口顺带推翻了 N29 记的一笔"已交付"**（§E6 镜子读数 —— 动「料的去留」之前先插的零副作用读数） | 全部现跑（`372bf698`，7 会话 / 61 轮 / 剔掉分叉复制 932 条 / 动笔 22 轮）：分析类工具名单**从注册表现拉**（`ToolCategory.INSPECT` 六值）—— 我上一轮凭记忆列的镜子里那个 `consistency_check` **根本不在 30 个注册工具里**，"别凭记忆列清单"又一次当场兑现。读数：稿级 `deslop_chapter` 动笔轮同轮 **11/22 = 50.0%**（全量 22 次全 ok；顺带订正 N29 那格 **36 → 22**，又是没剔分叉副本）；书级 `analyze_structure` **0/22**（**全量也 0 次**）；索引基建 `extract_chapter_l1` 35 + `index_status` 12 = **47 次**。⇒ ① **造料≠回看**：L1 被生产 35 次（每次一次真金白银的 LLM 调用）、被**聚合读回 0 次** —— 第一刀那层字段的消费端至今没人走。② 0 次的成因**当场翻出来而不是推测**：`analyze_structure` **确实已授予主 agent**（`chapter-dialogue.json` 的 `tools` 白名单），所以**不是"注册了≠挂载了"那一族**；差别在**指路住在哪一侧** —— `deslop` 写在**常驻**工作流（"续写: … → deslop_chapter → edit修复"），`analyze_structure` 的两处指路一份在 `rules/rhythm_control.json`（被读 **2** 次，那句正是 N29 第三刀·第一口写的，`git log -S` 指向 `b7de52ff5`）、一份在 `cross-chapter-audit` 能力正文里，而探针实测 **`use_capability` 61 轮只被调用 1 次**（那次是 `market-scan`，那条能力从未装载）⇒ **写在按需侧的指路，被走概率的上界就是那一页被展开的次数**。⚠️ 这直接作废 N29 那笔账：那一句"回看走势就调 `analyze_structure`"写进一份要 `read_file` 才被看见的料里，就被当成了"这条动作已交付" | **已落地读数那一半（2026-10-28，规格 [docs/harness-alignment.md](./docs/harness-alignment.md) §E6「镜子读数」，契约 26–27）**：`craft_loading.py` 加第四格 —— `TurnRecord.mirror_events` 存 `(工具名, 下落)`（**存事件不存计数**：调过但报错 ≠ 没调过，也不等于照过）、`MIRROR_TIERS` 四档的**并集必须等于注册表全集**（T44 核对 + 读盘时 `unclassified_tools` 再核一次并申报漏归档）、**只有回执 `ok` 算照过**、分母沿用动笔轮次、没调过的工具**恒占一格**且文案明说"从没调过"、**名单拉不到时那一格拒绝读数**（不产出整齐的 0）。护栏**当场兑现一次**：第一版脚本漏装注册表，输出的正是"无从谈起"那一支。判据 T44–T47 共 **8 条**（`test_craft_loading_stats.py` 现 28 条），**九组变异各撤一次各红一条、零存活**；`--json` 加 `mirror_roster` / `mirror_rates` / `mirror_calls` / `mirror_unclassified_tools`。⚠️ 代价形状与 N31 相反：**这一口常驻前缀一字未涨**（它是离线脚本的投影，不在每轮都付的那一侧）—— 同样是"补一双眼睛"，装在读数层比装在提示词层便宜得多。 **没做**：`use_capability` 那张账**仍是手工探针**，没做成读数（它是装载通道的账，不属镜子这一格；要不要单开一张"按需通道使用表"是下一个决定）；0 次只查到"住在没展开的页面上"这一层，再往下（为什么不装载能力）未查 —— 读数说形状不说动机；镜子没人照时系统**照旧不说话**（那属 E 条机制那一支，作者已定形押后）；②（料的去留）的证据已摆上桌，但逐份定去留是内容判断，不许我们替作者做 |
| N33 | **料路径是全仓最后一个没人核对的指针面；而"变异全被杀"这句话可以是假的**（§E6 第三刀·第三口·第一小口 —— 料的去留开工） | 三件事都当场实测：① **删料的那一刻撞上自己的病**：`refs/show-dont-tell.md`（63 行、1038 字、读数**从未被读过**）与 `rules/show_dont_tell.json` 是一对双产地，作者定形**整份删除不并内容**；而常驻能力正文 `chapter-dialogue.json` 里正好有一行「电影级微观视角(Show Don't Tell): `refs/show-dont-tell.md`」⇒ 删完它就成了**悬空指针**，模型照读只得到"文件不存在"，而它会汇报系统坏了（§E6 第三刀·第一口 D 条立的规矩）。为什么没人拦住：全仓那条同族封条只管**工具名**（`test_prompt_never_points_at_a_tool_that_does_not_exist`），**料路径这个面从来没被对过账** —— "料里指路"是唯一漏掉的一类指针。② **允许副本这件事第一次被写成契约**：短篇单曲线配比 `20/30/30/15/5` 住在三处（`short_story_tool.py` 的 `SINGLE_CURVE_RATIO` —— 它**真的用来切字数配额**、`short-story` 能力正文、`refs/short-writing-workflow.md`），三条节奏阈值（每 300 字 1 个小冲突 / 虐点间隔 ≤30% / 最大爽点落在 70-85%）住在两处；**目前逐字相等**（不是打脸，所以不是"必须立刻合一"），但三个消费者互不可见 ⇒ 抽走任何一侧的数字那一侧就当场不可执行。③ **两条我自己的洞**：把存在性核对改成恒真时**全线无感依旧全绿**（封条没有正例）；把副本声明"与本份同源"改成"与本份无关"照样绿（锚抓成了"文件里有没有 `write_short_story` 这几个字"）；⚠️ 最硬的一条是**方法论**：第一版变异脚本**没有在每个变异之间还原文件** ⇒ 从第二组起上一组残留的红被算成本组功劳，报告写着"九组全被杀"，其中**六组的归因是假的** | **已修（2026-10-28，规格 [docs/harness-alignment.md](./docs/harness-alignment.md) §E6「第三刀·第三口·第一小口」，契约 28–29）**：① 删料 + 摘掉那一行指路，并补**契约 29 / 判据 T48**：扫**模型可见面**（能力正文 + 12 份 refs + 3 份 rules `content`）里每个 `refs/x.md`、`rules/x.json`，要求盘上真有其文件；边界为什么不划成"整棵 `app/`"（本仓一贯打法）—— 源码注释里满是 `refs/xxx.md` 占位符，扫进去判据必红，而下一步一定是放宽它。同时给这把尺配**反向自核**（`test_the_dangling_pointer_check_itself_is_not_a_no_op`：人造悬空引用必须抓到）。② **契约 28 / 判据 T49**：三处配比从 AST 取值与两侧料比对，三条节奏阈值**按行锚**取值（那份 refs 里还住着对话占比 45-65%、伤人性对话 35-45% 等别的事的数，全文正则第一版就是被这个搞出假红的），并把数值本身钉死（300 / 30 / 70-85）—— 改数要过作者定形；两侧副本各补一句**当场承认自己是副本并指出执行者**（"调 `write_short_story` 取配额"）。③ 九组变异重跑（**每组之间还原**）：各红一条、零存活；两条存活的洞补完才算数。代价形状**头一回是负的**：两支各 **−51**（5815 → **5764**、4711 → **4660**，§3.2 第八笔），按需 `refs` 12748 → **11846**（13 → 12 份）、`rules` content **2288 不变**；内置知识库 16 → **15 份**，零读者 10/16 → **9/15**（删的那份本就在零读名单里）。⚠️ 另有一条老封条抓到我：新常量取名 `_PATH` 被 `test_global_paths.py` 当成进程相对路径常量 ⇒ **改名，不放宽判据**。**没做**：**分层认知库**（作者在本口反问"要不要通用 / 长篇专精 / 短篇专精 / 类型专精四层"）—— 方向未定形，这一口只做最小后悔动作；其余 **9 份零读者料**的逐份去留（删除的连锁反应现在由 T48 兜得住，判断仍要过作者）；`short-story` 正文与 `short-writing-workflow.md` 那一段重复**只钉了等值、没定谁是产地**；`deslop_tool.py` 其余五组词表与清单的对应关系 |


---

## 附录：关键代码索引

路径均相对 `backend/app/`。

| 文件 | 职责 |
|------|------|
| `langgraph_agent/runtime.py` | `AgentRuntime.run()`：建轮次状态 + 后台跑 agent_node + 前台透传 SSE |
| `langgraph_agent/nodes/agent_node.py` | Agent 主循环本体（工具选择、并行执行、锚点、分层退出常量） |
| `langgraph_agent/tool_runner.py` | 工具执行 + 结果格式化（超大内容兜底截断）+ `sanitize_messages_for_api` |
| `langgraph_agent/tool_schemas.py` | registry → OpenAI Schema，按 skill 启用状态过滤（E3 Consumer） |
| `langgraph_agent/message_compactor.py` | L1 滑出、L2 压缩、交接阈值 |
| `llm/prompt_cache_utils.py` | 缓存前缀友好的消息装配（`build_messages_for_deepseek`） |
| `prompt_registry/registry.py` | System Prompt 装配（取代旧 `context_assembler.py`）+ 能力面装配 |
| `prompt_registry/capabilities.py` | 能力单元对象与编译器（E4）：L1 目录、正文渲染、激活态 fold、挂载判据 `select_context_sections` |
| `prompt_registry/prompts/agent/agent_system.json` | Agent 系统提示词资产（JSON 头 + Jinja 正文，v3 起无手写工具清单） |
| `prompt_registry/prompts/capabilities/*.json` | 一条能力一个文件：frontmatter 是 L1（trigger / tools / context_sections），正文是 L2 |
| `prompt_registry/providers/__init__.py` | `BUILTIN_SECTIONS` 动态上下文段注册表（现为 **11 个注册项**，全部被能力认领——**注册 ≠ 挂载**，见 §3.2 注解） |
| `core/clock.py` | **本机时钟的唯一产地**（N25）：`now()` 只返 aware、`stamp()` 给人读、`file_stamp()` 给落盘，偏移写在每一行上。给人读的时刻一律走这里，不许各挑口径 |
| `tools/loader.py` | 唯一工具注册路径：扫目录 → 标注 skill → register |
| `tools/skills.py` | 能力包定义与启用状态（E3 Definition + Provider） |
| `tools/registry.py` | 工具注册表 + 前/后执行钩子 |
| `tools/base.py` | `Tool` / `ToolResult` / `ParameterType` / `ErrorCode` / `DataGrade` 契约 |
| `tools/atomic/file_tools.py` | read_file / write_file / edit_file / glob / grep / create_chapter（6 个）+ refs·rules 白名单（`REFS_DIRS`，只读通道）+ **审阅闸门 `_review_gate`**（其回执文案受 `docs/harness-alignment.md` §E5 契约约束）+ **`REFS_READONLY_REASON`**（「内置知识库只能读」这句话的唯一产地，三个写盘点共用；§E6 第二刀 / N27）+ `_craft_loading_reminder`（写正文回执尾部的装载提醒，四条出口） |
| `services/craft/loading.py` | **工艺料装载账本**（§E6 第二刀）：「本轮读过哪些 `refs/`·`rules/`」= 事件流的**纯投影**（不新建任何容器 —— `agent_node.py` 禁止第五份清单）；`load_reminder()` 稳态返回空串；"这一章适用哪几份"读 `activation.chapter_range`，形状读不懂就退回全部并 warning（不猜） |
| `tools/knowledge/l1_tools.py` | `extract_chapter_l1` 按需提取工具 |
| `services/summary/extraction_models.py` | L1 提取结果的 **schema 权威**（四道手里的第二道，见 §E6 不变量 1）：`StyleFeatures` / `EmotionalEngine` 的纪律是**全 `Optional` 且不给 plausible default** —— 判不准就留空，宁缺勿猜 |
| `services/summary/unified_extraction_prompts.py` | 提取提示词（四道手第一道）。⚠️ 这里声明的 `core_emotion` 取值**必须与能力正文 `[情绪优先]` 的四感逐字相等**（判断词表 == 观测词表，`tests/test_emotion_priority_doctrine.py` 钉三处产地） |
| `services/summary/unified_index_extractor.py` | 四道手的第三、四道：`_extract_l1_raw` 的返回 dict 与 `atomic_unit` 的落盘 dict 各有一道**白名单**，漏点一个键就静默吞一格（Pydantic v2 丢多余键不报错）。对账判据 `tests/test_l1_extraction_contract.py` |
| `tools/knowledge/structure_analysis_tool.py` | L1 的**读侧投影**（`analyze_structure`）：每一层读数先报**覆盖率**，零覆盖时明说"没落盘"而不印成 0（§E6 不变量 2）。`_analyze_opening_density` 只数开篇密度，**不判黄金三章铁律**（那铁律只住 `rules/golden_three_chapters.json`） |
| `tools/atomic/capability_tools.py` | `use_capability`：能力 L2 正文的**按需装载入口**（§E4 的 L2 那一级；激活态经 `capability/change` 落事件流，正文跨轮由动态上下文续） |
| `tools/atomic/proposal_landing_tool.py` | `land_pending_proposals`：**零参数**工具（§E5 第二半）。只认 `user/message` 上那份授权凭据；无凭据时回执说出两个入口并明令"不要重复提交来绕过它" |
| `services/chapter/proposal_landing.py` | 待审提案落地成正文的**唯一实现**（契约 1）：六态 `Landing`、冲突判据、`version_source="pre_accept"`、事务性（选中的一处定位不上就整体不写）。端点与工具都调它，各自把状态翻译成人话 |
| `services/chapter/pending_approval.py` | 一次性授权凭据的铸与读（§E5 不变量 1/2）：`mint()` 由传输层在会话锁内快照 proposal_id 清单，`read()` 只认最后一条作者消息。**这个事实只有这一个产地** |
| `tools/diff.py` | unified diff 计算（R3） |
| `events/bus.py` | EventBus，5 种分发模式（所有 harness 机制的基座） |
| `langgraph_agent/event_log.py` | 会话事件流 append-only JSONL（R1，唯一事实源） |
| `langgraph_agent/watch_service.py` | 项目目录轮询 → `fs/observed`（R2） |
| `langgraph_agent/notices.py` | 环境变化通知 + 消费游标（R2） |
| `novel_services/data/chapter_version_manager.py` | 章节版本库与 `read_diff`（R3）；**`source` 取值的注册表**（`SOURCE_CREATED` / `SOURCE_PRE_ROLLBACK` 定义在这里） |
| `services/chapter/change_task.py` | 把散在版本元数据与提案文件里的**归属**聚成"一次 AI 任务"，算出可整体撤回的计划（纯读投影，无新存储）。落点规则与它唯一的分支判据（`created` → 删章，否则 → 恢复）都在这个文件的头部 |
| `services/analytics/decisions.py` | 作者决策统计：把采纳（`pre_accept` 快照）/ 拒绝（`rej_*.json` 台账）/ 整体撤回（`turn/voided`）/ 播报（`notice`）/ 非章节写入（`nonchapter/write`）读成一份**可重算的投影**——不新增存储、不落盘、只读（读事件流走本地解析，不走会做崩溃修复的 `open_session_event_log`）。分类判据唯一在 `bucket_of`；读不出的那块申报进 `unreadable` 而不是静默补 0。读数下家在 `backend/scripts/report_author_decisions.py`。**`session_events()` 是统计层跨会话读事件流的唯一入口**（原私有 `_events_by_session`；`.novelai/agent/events` 这个目录此前在四处各拼过一遍，`craft_loading` 起复用这一处） |
| `services/analytics/craft_loading.py` | 工艺料装载读数（§E6 第二刀·补）：把「动笔的那些轮读没读 `rules/`」折成投影。原料是事件流 + `transcript.fold()` 的配对结果，**存一轮一行的 `TurnRecord`、所有计数与率现算**（分母为 0 时是 `None` 不是 `0%`）；分叉复制来的前缀按血缘头 `boundary_seq` 剔（不按内容签名猜）；动笔名单引用 `agent_node.CHAPTER_WRITE_TOOLS`，待审判据引用 `chapter_proposal.PROPOSAL_MARKER`。下家在 `backend/scripts/report_craft_loading.py`。⚠️ **两族的口径不对称**（E 条）：这里**读数两族都数**（`craft_reads` 含 `refs/`），而运行期那句提醒只认 `rules/` —— 别把"没被统计"与"没人提醒"混说。**那条决策阈值也有下家**（§E6 契约 25）：报告多打一行「重新评估门槛」，分母按 `first_reminder_ts` 切段，没样本时报"不具备评估资格"。**第四格是镜子（自我评估工具）**（§E6 镜子读数 / N32，契约 26–27）：`TurnRecord.mirror_events` 存 `(工具名, 下落)`，名单现拉自 `ToolCategory.INSPECT`（`inspect_tools()`），`MIRROR_TIERS` 四档的**并集必须等于全集**（`unclassified_tools` 在读盘时申报漏归档），**只有回执 `ok` 算照过**，名单拉不到时那一格**拒绝读数**（不产出整齐的 0）。判据 `tests/test_craft_loading_stats.py`（T22–T33 + T43 + T44–T47，共 28 条） |
| `llm/base.py` | provider 基类：响应统一后处理（净化 + 记账 + `llm/request`·`llm/response` 埋点） |
| `llm/deepseek.py` | LLM 流式调用、虚构 tool_call 恢复、前缀缓存 |
| `llm/response_cleaner.py` | 响应净化 + `extract_fake_tool_calls` |
| `llm/token_tracker.py` | Token 消费追踪（含 reasoning 细分） |

**已不存在、但文档曾长期引用**的文件：`context_assembler.py`、`writing_rule_engine.py`、
`tools_center.py`、`smart_context_loader.py`。在别处看到它们，说明那份文档也该更新了。

**死端点清理中删除的文件**（`api/endpoints/` 下，共 14 个）：`artifacts`、`auto_detection`、
`conflict_systems`、`deepseek`、`filesystem`、`graph_maintenance`、`materials`、`search`、`storage`、
`task`、`users`、`works`、`works_simple`、`ws_agent_skills`。另有 9 个文件修剪掉零消费者的路由。
`api/endpoints/conflicts_old_backup.py` 是历史备份、从未在 `router.py` 注册，保留原状。

---

**最后更新**: 2026-10-28（**v2.16：§E6 第三刀·第三口·第一小口——料的去留开工，删掉第一份零读者的料（N33）** ——
N33 新增；§3.2 加**第八笔（两支各 −51，现量 5764 / 4660）**并把那句"六笔里除第五笔外都涨在前缀上"
改成"八笔的净效果：五笔涨、两笔不动、一笔往回" —— **这是本仓第一次靠删东西省下常驻字节**；
§5.3 那两段定价后面接上这一笔。同批更新：refs 13 → **12 份**、内置知识库 16 → **15 份**、
零读者 10/16 → **9/15**（`scripts/report_craft_loading.py` 实测）。⚠️ 两条方法论登记在 N33 里：
变异脚本**必须每组之间还原文件**（否则红是上一组残留的，"全被杀"就成了假归因），
以及**尺子要有正例**（存在性核对改成恒真时全线无感，那份绿最像"核对过了"）。
**未做**：分层认知库（作者反问的那个方向，还没定形）、其余 9 份零读者料的逐份去留、
`short-story` 正文与那份料的重复段谁是产地。）
上一版 2026-10-28（**v2.15：§E6 镜子读数——自我评估到底有没有发生，顺带作废一笔"已交付"（N32）** ——
N32 新增、N29 那格 `deslop_chapter` 的 **36 → 22**（又是没剔分叉副本，与 N28 那四处虚高同族）；
§5.3 加一段"一句指路的被走概率，上界是它所在那一页被展开的次数"；§3.2 加**第七笔（±0）**并把
"六笔里除第五笔外"改成"七笔里除第五、第七笔外" —— 这一口是**定价下限**：同样是补一双眼睛，
装在读数层（离线脚本）比装在提示词层（每轮都付）便宜得多。判据 T44–T47 共 8 条（该文件现 28 条），
九组变异全被杀、零存活；护栏当场兑现一次（第一版脚本漏装注册表 ⇒ 那一格输出"无从谈起"而不是一个整齐的 0）。
**未做**：`use_capability` 那张账仍是手工探针（它是装载通道的账，不属镜子这一格）；
镜子没人照时系统照旧不说话（E 条机制那一支已定形押后）。
上一版 2026-10-27（**v2.14：§E6 E 条·第一小口——「按需」那句也改口，那条门槛安上分母** ——
N31 新增；§3.2 那格加**第六笔（两支各 +138，现量 5815 / 4711）**，并把"前四笔"那句改成
"六笔里除第五笔外都涨在前缀上" —— 因为这一口的账形状特殊：**花钱买到的只是一句诚实话，而它每轮都付**；头部段与文档状态同步。机制那一半（`load_reminder` 只认 `rules/`）**仍未做**。）
上一版 2026-10-27（**v2.13：§E6 第三刀·第二口——产地必须自足，词表与标尺的射程扩到全仓** ——
N30 新增、N29 末尾补上"这一口自己造了两处不可执行"的指针；§3.2 那格加**第五笔（±0）**，
因为这一口的钱全落在按需侧（`rules` content 2072 → **2288**、`refs` 12037 → **12748**），
常驻两支一字未涨；§5.3 补**第二段定价**：指路不是免费的，**契约 18 的完整形状是"一个产地 + 产地自足"**；
`injection` 那句反事实的字符数从 1603 改成现量两千余（2288）并写明**它还在涨**。
判据新增 7 条 T38–T41、五组变异验真；两把尺子（`STALE` 射程、`D3` 的锚）都是**升层级而不是放宽**。
这一口仍然不替作者决定任何一份料的去留。）
上一版 2026-10-27（**v2.12：§E6 第三刀·第一口——内容层不是"重复"，是互相打脸** —— N29 新增、
N27 那条"料的重组全在第三刀"补上指向 N29 的指针；§3.2 那格账目加第四笔（两支各 **+2**，
现量 **5677 / 4573**）；§5.3 里三条规则的合计从 1603 改为 **2072** 并当场给"单一产地"定价
（**产地变长是买断副本的价钱，不是回退那笔按需拉取的账**）；`deslop_tool.py` 那段注释里的
判据编号订正（label ⊆ 清单那条是 **T35**，不是 T37）。这一口只收口径，**不替作者决定任何一份料
的去留**，装载机制那条债（refs 十份零读者）原样留给下一口。）
同日更早 2026-10-27（**v2.11：§E6 第二刀·补——读数有了产地，顺手抓出三格虚高** —— N28 新增、
N27 那条"没有读数下家"改成指向 N28 的订正指针；关键代码索引补 `services/analytics/craft_loading.py`
并把 `decisions.py` 那行写明"`session_events()` 是统计层跨会话读事件流的唯一入口"；
开头那句"N1–N25"改成"N 系列"，因为**它自己就是一个会漂的副本数字**，而同一段注释正在警告这件事。
本刀不动常驻上下文（当时两支 5675 / 4571），也不新增存储与事件类型。）
再上一版 2026-10-26（**v2.10：§E6 第二刀** —— N27 新增；§3.2 那格账目加第三笔（两支各 +87，
现量 5675 / 4571）；§5.3 那段过期两代的引用整段订正（`writing_rules_text = ""` 全仓已零命中、
`REFS_DIRS` 与"什么时候该读什么"那份索引的归属都写错了文件）；N6 口径改为"接了 1/4 个维度"；
关键代码索引补 `services/craft/loading.py` 并把 `file_tools.py` 那行写全。
同日更早 v2.9：§E6 创作认知层第一刀 —— N26 + §3.2 那格字数账分成两笔
（§E5 只付主 Agent +724，§E6 两支各 +640，当时现量 5588 / 4484，v2.10 起 5675 / 4571）
+ 关键代码索引补 `services/summary/`
那三个文件与 `tools/knowledge/structure_analysis_tool.py`。上一版 v2.8：§E5 落地通道两半全落地 ——
关键代码索引补
`services/chapter/proposal_landing.py`／`pending_approval.py`／`tools/atomic/proposal_landing_tool.py`；
§1.2 的工具表、category 表与那份"完整清单"整组按实跑重排（30 个 = core 20 / knowledge 8 / web 2），
因为**它们都已经漂了**——同一条教训（副本必漂）本文 §3.2 早就记过一次，这次是犯了第二遍，
注解就地写在 §1.2；§3.2 静态 system 当时现量 4948）。上一版 v2.7 立本机时钟为唯一产地（N25），
v2.4 那版补 `services/analytics/decisions.py`、改掉过期两代的 "`BUILTIN_SECTIONS` 7 段"口径、
指向新增的 [docs/launch-checklist.md](./docs/launch-checklist.md)；
此前行号一直停在 v2.0/2026-08-29，而 §8.2 的 N21/N22/N23 处置实际发生在 2026-09 至 2026-10——
**这一行本身就是一个"派生数据不与事实源对账"的样本**，故在此注明：日期以本行为准，
逐条处置时间以 §8.2 与 [docs/creation-scenarios.md](./docs/creation-scenarios.md) 文末修订记录为准）
