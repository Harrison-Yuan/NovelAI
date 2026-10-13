# 上线待办（Launch Checklist）

> **这份文档回答另一个问题**。[creation-scenarios.md](./creation-scenarios.md) 排的是
> **"这套系统对作者有没有用"**（七条根因、施工顺序 1–10）；本文排的是
> **"这台机器能不能作为一门生意开起来"**。两件事的判据不同，完成度也不同——
> 前者大体完成，后者接近零。**不要用前者的完成度推断后者**（这是本文存在的主要理由）。

**版本**：v1.0 / 2026-10-13。所有结论来自当日的三路只读调研 + 逐条读码复核，附文件与行号。
标注「推论」的地方是代码读出来但未实测的判断，不当事实用。

---

## 〇、钉住的三个前提决策（2026-10-13）

这三条不是待办项，是**已定的前提**。后面每一项的重要度都是相对它们算出来的；
决策若推翻，先改本节，再重排清单。

| 决策 | 选定 | 连带后果（不可回避） |
|---|---|---|
| **LLM key 归属** | **平台出 key**（不提供"用户自带 key"入口） | key 绝不能进分发包 ⇒ 一切模型调用必须经过运营方控制的服务器 ⇒ **推理网关是功能前置，不是优化项**；烧的是运营方的钱 ⇒ 成本闸门从"卫生问题"升级为"生存问题" |
| **服务边界** | **本地作品 + 云端推理网关** | 正文 / 事件流 / 索引 / 版本快照只存用户本机，只有模型调用上云 ⇒ 多租户不是待办（明确不做）；但**作品备份从"锦上添花"变成"唯一防线"**——网关帮不上磁盘故障与误删 |
| **产品形态** | 桌面单机（Electron 拉起本地后端），**一进程 = 一用户 = 一部打开的作品** | [`ProjectContext`](../backend/app/services/project/project_context.py) 是进程单例（`:17-35` 单例 + 一份 `_current_project_path`），这是**既定约束而非缺陷**；内测者必须被告知 |

### 三条决策照出的两个重要度变化

· **自动更新**从"方便"变成**阻塞**：网关协议一改，不能升级的老客户端全体失效——
那是运营方被自己的客户端版本锁死，比用户拿不到新功能严重得多。
· **成本闸门 / 限流**从"最佳实践"变成**阻塞**：钱从谁的账户出，闸门就必须在谁手上。
今天全后端只有一个全局 `DEEPSEEK_API_KEY`（`settings.py:317` → `llm_config.py:35/45/54`），
**没有按用户取 key 的分支**，也就没有任何一道闸能落在"某个用户"头上。

---

## 一、分档判据（为什么这样分档，而不是按观感）

沿用 §5.1 两条律与 §6.1 的排序判据，落到"上线"语境只剩三问：

1. **不可逆损失**——丢稿、丢钱、凭据泄露。错了没法用时间换回来的，一律阻塞。
2. **上线是否成立**——装不上 / 装上了跑不了 / 跑起来但运营方看不见它在干什么。
3. **是否静默错误**——界面一切正常而底下没发生（本项目七条根因反复出现的形状）。

| 档 | 定义 |
|---|---|
| **L0** | 阻塞上线：不做完不进内测 |
| **L1** | 可带着内测，公测 / 收费前必须：有已知的用户可见代价，但要拿内测数据才能定形状 |
| **L2** | 延后并登记：明确不做，附触发条件；条件到了才升档 |

### 执行规则（"完成一项勾选一项"）

· **一项 = 一条 commit**（律二：每次改动都要有归属），勾选与代码同批提交；
· 每项的**验收判据就是它的测试**：判据测试先写 → 实现 → 跑变异；
· **实测推翻推论时先改本文再动代码**，不许把不符留成静默偏差；
· 行号会漂，以符号为准。

---

## 二、L0 · 阻塞上线

顺序有**因果依赖**，不是按主观重要度排的：
`L0-1` 决定后面所有判断准不准；`L0-2` 与 `L0-3` 是同一个网关的两半；
`L0-4` 让前三项的成果能到用户手里；`L0-5` / `L0-6` 是"平台出 key"这个决策新增的两块债。

### L0-1 ☐ 打包产物端到端真跑一次（先证伪，再动工）

**为什么排第一**：项目自己的教训在册——"判据全绿，主链第一次真跑就炸"（§6.5 T3，
`creation-scenarios.md:1047-1078`）。今天 1330 条测试全绿，**没有一条跑过 `dist/` 里的产物**。
这一项几乎不产出代码，但它可能把 L0-2～L0-6 的顺序整个改掉。

**读码得到的推论（待实测）**：桌面发布包没有任何模型凭据来源——
[`backend-manager.js`](../frontend-electron/electron/backend-manager.js) 打包分支只注入
`USER_DATA_DIR / AINOVEL_DATABASE_TYPE / ENV`（`:54-61`）不含 key；
[`build_backend.spec`](../backend/build_backend.spec) 的 `datas` 只有四个第三方库的数据文件（`:14-18`），
`extraResources` 也只搬 `dist/novelai-backend`；而 [`settings.py:10`](../backend/app/core/settings.py)
用 `__file__` 上溯三级找 `.env`，冻结态那三级落在随包解开的资源目录里。
⇒ 打包版跑不了模型调用。

- [ ] 跑 `scripts/build-electron.sh`，装到一台干净机器（无 `.venv`、无 `backend/.env`、无 node）
- [ ] 记录四件事：能否启动 / 模型调用是否报缺凭据 / `/docs` 与 `/redoc` 是否开着
  （`main.py:152-153` 在 `ENV=development` 下全开，而桌面态恰好是 development）/
  `console=True`（`build_backend.spec:60`）是否给用户弹一个终端窗
- [ ] 实测结论写回本节下方；与推论不符则改本文再改代码

**验收**：一份"打包产物真实行为"实测记录。不产出代码。

#### 实测记录

**2026-10-13（进行中，第一条已坐实）**：构建工具本身无处声明。

- `backend/scripts/build_backend.sh:9-11` 检查 PyInstaller，缺则报错并提示"安装: `uv pip install pyinstaller`"——
  **失败是响亮的，这点做对了**；
- 但 `grep -c pyinstaller backend/pyproject.toml` = **0**：这个构建工具**不在任何依赖清单里**（既不在主依赖也不在 dev 组）。
  后果比"要手工装一次"更糟：`start-dev.sh:107` 每次开发都跑 `uv sync`，而 **`uv sync` 会把未声明的包剪掉**——
  手工装进去的 PyInstaller 会在下一次同步后消失，于是"能打包"变成一种依赖机器记忆的偶发属性；
- 仓库内既无 `backend/dist/` 也无 `frontend-electron/dist-electron/`（今日实测 `ls` 均不存在）
  ⇒ **本机从未产出过一份可检验的发布产物**，上面那条"打包版没有模型凭据"因此仍只是推论。

待办：把 PyInstaller 声明进 dev 依赖组，然后真的跑一次 `scripts/build-electron.sh`
（图标缺失大概率让 electron-builder 那一步先失败——那也是有价值的结论，记在这里）。

### L0-2 ☐ 云端推理网关（平台 key 唯一的家）

- [ ] 网关：模型调用代理 + 按用户鉴权 + 用量记账 + 配额闸。先做最小面（单模型、流式转发）
- [ ] 本地后端**删除对 `DEEPSEEK_API_KEY` 的读取路径**，配置改成"网关地址 + 用户凭据"两件套
- [ ] 定价权威回服务端：`amount` 不接受客户端提交（见 L0-6 第 4 条），`PLAN_PRICES` 成为唯一产地
- [ ] **流式与取消语义必须穿过网关**：Agent 的按元熔断读的是实时 `cost_rmb`
  （`agent_node.py` 帽 3 元 / 80% 软提醒）；网关若吞掉或延后用量，熔断就地失效——
  这一条是本项目已有的正确设计（N20 把子运行的账并回父会话，防"委派绕开熔断"）在网关侧的对应物
- [ ] 断网行为定案：本地作品 + 云端推理 ⇒ 断网就是不能写作。**不许留成静默降级**

**验收**：一次真实会话在"打包产物 + 网关"下跑通；网关侧查得到"人、量、钱"三件事；
`grep DEEPSEEK_API_KEY` 在分发包可达路径内零命中。

### L0-3 ☐ 真实鉴权（网关的另一半）

**现状**：桌面形态下鉴权被整体短路，共享形态下覆盖面是空的。

- [ ] 关掉"存在即信任"总闸：[`deps.py:112-113`](../backend/app/api/deps.py)
  `if ENV == "development": return ensure_local_user(db)`，而桌面端两处硬编码 `ENV: 'dev'`
  （`backend-manager.js:60,80`，注释原话"本地模式（宽松鉴权）"）。
  要的是**一条能验云端签发 token 的真实路径**，而不是靠 `ENV` 字符串猜
- [ ] 桌面发布态不再传 `dev`（连带关掉 `/docs`、`diagnose=True` 的变量级异常日志、开发版 CORS）
- [ ] 定义本地后端 → 网关的凭据链：谁持有会话凭据、过期与刷新怎么走
- [ ] 端点只判"有 token"不判"资源归谁"：`characters_new` / `outline` / `worldbuilding` /
  `foreshadowing` / `conflicts_new` / `graph_relationships` / `bible_candidates` / `name_generator`
  这批文件里 `current_user` 是**死变量**（函数体内一次都没读它）。
  ⚠️ 在"本地作品"形态下这不必变成多租户工程，但**必须变成"本机单用户"的显式约定**并写进文档
- [ ] 登出即失效：access token 60 分钟内不可吊销（payload 无 `jti`，`security.py:40-45`）；
  `wechat_login.py:351-357` 的 `/status/{state}` 判据含 `"used"` 却**每次都新签一对 token**，
  5 分钟窗口内可反复领取，且没有"轮询者 == 发起者"绑定——对照设备授权那条链的一次性实现
  （`auth.py:235-236` 命中 `used` 直接 410）改齐

**验收**：一条测试证明"过期 / 登出的凭据打网关必失败"；`/status` 二次领取必失败。

### L0-4 ☐ 交付通道：图标 → 签名/公证 → 自动更新 → CI 门禁 → 依赖可复现

按**可完成顺序**排（图标最便宜，先做能立刻看到产物变化）。

#### 2026-10-13 进展：图标管线已就位，缺真实品牌图

- ✅ **撞出一个真 bug 并绕开**：图标原本指向 `build/icon.icns`，而 `git check-ignore` 实测证明
  `build/` 被**两层** .gitignore 忽略（`frontend-electron/.gitignore:36` 的 `build` +
  根 `.gitignore:16,207`）⇒ **就算补了图标也永远进不了版本库**。这正是本清单 L0-5 里
  "忽略规则吃掉今后新增文件"的同一形状，这次吃掉的是图标。
  处置：源资产搬到 `frontend-electron/resources/`（已验证不被忽略），`package.json` 的
  mac/win `icon` 改指 `resources/icon.{icns,ico}`。
- ✅ 新增 `scripts/make_icons.py`：一条命令重出全套尺寸（1024 画布 → `iconset` → `iconutil` 出 icns，
  Pillow 出含 7 个尺寸的 ico）。**为什么是脚本而不是一次性手工导出**：图标迟早会换，
  手工导出的结果是一份"来源不明的二进制"，下次没人知道它怎么来的，也就没人敢改。
  依赖只用 Pillow + macOS 自带 `iconutil`（仓里没有 rsvg/imagemagick，所以形状用代码画）。
  进版本库的只有两个交付物 `resources/icon.icns` / `icon.ico`；预览图落 `resources/previews/`
  并加进 `frontend-electron/.gitignore`——**可再生成的东西不该占版本库的位置**。
- ☐ **真实品牌图待提供**：把透明底、边长 ≥ 1024 的 logo 放成
  `frontend-electron/resources/logo-source.png` 再跑一次脚本即可（脚本会优先用它，
  白底源图也会自动把近白像素压成透明——白底 logo 直接铺进画布会在深色 Dock 上留一块白方）。
  当前产出的是**代码画的占位 V**：照参考图手调折线顶点，左臂顶端往右拐的钩做对了，
  右臂那处不准——参考图是向内凹的书签口，占位图画成了向上伸的短旗。
  脚本在缺源文件时会向 stderr 打一条"不可用于发布"的警告——**占位图标最坏的地方是
  它不会报错**，装到用户机器上就是一个不像本产品的图标，而界面上一切看起来正常。

#### 剩余项

- [ ] 代码签名 / 公证：`package.json` mac 段无 `notarize`、win 段无 `signtoolOptions`；
  `build_backend.spec:64` `codesign_identity=None` ⇒ macOS Gatekeeper 直接拒跑
  （`scripts/README.md:45` 自己写着"需要开发者证书才能签名（可选）"——这一步从未做过，且**不可能是可选的**）
- [ ] 自动更新：`electron-updater` 在 `package.json` 出现 **0 次**，`main.js` 的 IPC 清单里
  没有任何 update handler，build 段无 `publish`（无更新源）⇒ 装上 1.0.0 就再也拿不到修复。
  `frontend-web/src/pages/DownloadPage.tsx:21` 的版本是硬编码常量，靠人肉同步
- [ ] 发布门禁：`.github/` 下只有 `ISSUE_TEMPLATE`，无 workflow；
  `scripts/build-electron.sh` 不跑测试不跑 lint ⇒ 上面每一项每次发布都可能静默退化。
  测试资产本身不缺（后端 73 个测试文件、前端 `lint --max-warnings 0` + `tsc`），**缺的是强制它通过的地方**
- [ ] 依赖可复现：`uv.lock` 在磁盘上但被 [.gitignore:231](../.gitignore) 排除且未跟踪
  （`git ls-files` = 0），`pyproject.toml:7-74` 几乎全是 `>=` 开区间 ⇒ 镜像与桌面包不可复现，
  故障无法回溯到"哪天的依赖"（`Dockerfile:23` 注释还写着"项目未固化 uv.lock，首次自动生成"）
- [ ] 顺手修 `.gitignore`：`build/` 这条全局忽略规则今天吃掉了图标目录，明天会吃掉别的源资产
  （同类：`alembic/versions/*.py` 会吃掉今后新写的迁移）

**验收**：一条 CI 跑 `pytest` + `ruff` + `tsc --noEmit` + 出签名产物；任何人 clone 能复现同一依赖树。

### L0-5 ☐ 不可逆损失防线：作品备份与容量（本地作品形态下的唯一防线）

网关帮不了磁盘故障与误删。现状更难看一点：**对外承诺了一个不存在的功能**。

- [ ] 整本导出 / 恢复到某时刻：`get_backups_dir` / `get_exports_dir`
  （`storage_config.py:151,183`）**零调用方**；`app/api/` 里没有任何"导出整本书 / 备份作品"的端点
- [ ] 撤谎或兑现：`project_manager.py:244-245` 往 `project.json` 写
  `auto_backup: True / backup_interval_minutes: 30`（全仓无读取方），`:323` 的用户 README 模板
  还向作者承诺"定期备份项目 / `.novelai/backups/`"。**承诺未实现的功能比不承诺更坏**
- [ ] 版本历史两处容量缺口（`chapter_version_manager.py` 的保留曲线本身做得很好）：
  ① 淘汰只在 `save_version` 里发生 ⇒ 一章不再编辑，它的快照就永远停在盘上（无后台 GC）；
  ② 删章不删版本目录（`chapter_store.py:236-249` 明确保留）⇒ 永久孤儿；
  ③ 阈值全是"版数"（80 / 300 / 30），没有字节级上限，也没有磁盘可用空间检查
- [ ] 迁移链可用：根迁移 `afae0169b433` **不建业务表**（第一句是 `DROP TABLE IF EXISTS
  outlines_backup`），另有 `add_task_lists_table` / `add_abstract_tables` 两个
  `down_revision = None` 的孤儿（注释写着"请根据实际情况修改"），而 `add_abstract_tables`
  引用了任何迁移都没建过的 `users` 表 ⇒ 全新库上 `alembic upgrade head` 必失败。
  实际建表靠 [`main.py:45`](../backend/app/main.py) 的 `create_all`，且整段包在
  `try/except → logger.warning`（`:71-72`）里 ⇒ **建表失败服务照样起**。
  ⚠️ **更正一处我先前说错的事实**：现有 8 个迁移文件**是跟踪的**（`git ls-files` = 8，先于忽略规则入库）；
  [.gitignore:266](../.gitignore) 的 `alembic/versions/*.py` 真正会吃掉的是**今后新写的迁移**——
  同样是坑，但不是"现在没有"

**验收**：从一台机器导出的作品，能在另一台空机器上完整打开并读到版本历史。

### L0-6 ☐ 成本与滥用闸门（"平台出 key"新增的债）

- [ ] 网关侧按用户配额：日 / 月成本上限 + 用尽后的**明确告知**（不许静默降级）。
  今天只有单次会话内的 3 元熔断，且判据读的是 session 粒度内存值
- [ ] 限流：全后端 grep `slowapi|Limiter|RateLimit` **零命中**；`exceptions.py:138` 那条
  `"429": "请求过于频繁"` 只是文案映射表，**没有任何代码抛出过 429**
- [ ] 请求体上限：TXT 导入与预览把整个上传文件读进内存（`project.py:2119 / :2158` 的
  `await file.read()`，无 `max_size`），而 `RequestBodyMiddleware` 在
  `main.py:162-164` 被注释停用（原因："会导致 Unexpected message received"）
- [ ] 三个未授权入口（已逐条读码确认）：
  · `POST /api/project/ingest`（`project.py:138-196`）**整条链没有身份依赖**，接受
    `Path(request.project_path).expanduser()` 给的任意路径，只要里面有
    `.novelai/config/project.json` 就 `shutil.move` 搬进作品库并改写账号绑定表——
    本机任意进程可驱动的一次**移动原语**；
  · `/api/global-index/build?project_path=…`（`global_index.py:83-125`）零校验、不收口，
    会**向该目录写索引并发起真实 LLM 调用**（配在上面那条之后即构成"探测 → 搬入 → 烧钱"整链）；
  · `GET /api/global-index/coverage`（`:297-328`）未授权返回逐章 id / order / title 清单。
  ⚠️ `_resolve_safe_path`（`file_tools.py:362`）实现是正确的，但它**只覆盖 Agent 工具层的
  5 个调用点，REST 层一处都没用**——别以为收口已经存在
- [ ] `SECRET_KEY` 默认值即生产密钥：`settings.py:166` 兜底 `"dev-secret-key-123"`，
  缺 `.env` 时**静默用它签 JWT 而不报错**（`deploy-auth.sh:69-74` 会生成强随机密钥，
  所以风险主要在"手工起服务"与"忘记注入"这条路上）
- [ ] **凭据已在版本库里**（当日实测确认）：`backend/app/.env.py:16` 的 `DATABASE_URL`
  含个人用户名与同名口令，`:19` 是默认 JWT 密钥；该文件的唯一用途是导入 `dynaconf`，
  而 `dynaconf` **不在依赖里**（`grep -c dynaconf pyproject.toml` = 0）⇒ 整个文件不可导入、零读者。
  处置：删文件 + **改掉那个口令**（git 历史里删不干净）+ 若计划开源需单独评估历史清理。
  放在 L0 不是因为难，是因为**泄露不可逆**

**验收**：一条"超配额即 429 且网关留痕"的测试；上述三个入口在鉴权开启后返回 401/403；
`grep` 在版本库工作区内不再有凭据字面量。

---

## 三、L1 · 内测可带，公测 / 收费前必须

| # | 项 | 为什么能带着内测 | 升档触发条件 |
|---|---|---|---|
| L1-1 ☐ | **权益判定点**（付费到底解锁什么） | 内测免费，不需要门槛 | 决定收费即升 L0。现状：`get_active_subscription` / `get_subscription_plans` **零调用方**，全后端无一处 quota / entitlement 判定点；"每日有限AI生成""无限大纲与角色"（`unified_payment.py:383,391`）是纯字符串——**收了钱什么也不解锁，收费在语义上不成立** |
| L1-2 ☐ | **金额由客户端决定**：`PaymentCreate.amount: float` 必填无校验，`unified_payment.py:90-92` 只在 `amount == 0` 时才用价目表 ⇒ 可 0.01 元订 enterprise | 内测不收费 | 任何一次真实收款之前 |
| L1-3 ☐ | **按用户成本落库**：账本在进程内存、按 `session_id` 分桶、`end_session` 即 `pop`；`cost_rmb` 只作为数字落进**用户本机**事件流；`deepseek_calls` 表（有 `user_id/tokens_used/cost`）**零写入方** | 用户数个位数，手工看账单撑得住 | 用户数 > 10，或要算毛利 |
| L1-4 ☐ | **幂等实现是错的**：`unified_payment.py:74` 用 `order_id.like(f"%{key}%")`，而订单号是 `AINovel_{key}_{timestamp}` ⇒ 命中的是"任意一次同 key 的历史订单"，且 key 被拼进订单号本身。这不是幂等，是模糊去重 | 内测无并发下单 | 收费前 |
| L1-5 ☐ | **错误上报 / 崩溃遥测**：grep Sentry/OTel/Prometheus 只命中占位与一句注释（`ErrorBoundary.tsx:58`"这里可以集成"）；Electron 无 `crashReporter`，后端 `on('exit')` 不重启不告知（`backend-manager.js:121-124`），连 `requestSingleInstanceLock` 都没有 | 内测期可靠用户回传本地日志 | 公测：否则"线上到底坏了什么"只能等用户复述 |
| L1-6 ☐ | **审计日志零产出**：`request.state.user` 全仓**只有 1 个读取点、0 个赋值点** ⇒ `audit_middleware.py:103-105` 每个请求都早退 ⇒ `audit_logs` 表恒空。三重死锁另加两条：正则写 `/api/v1/*` 而真实前缀是 `/api`；依赖的 `RequestBodyMiddleware` 已被停用 | 内测无纠纷 | 出纠纷时才发现没有取证面，代价不可逆 ⇒ **建议不要拖** |
| L1-7 ☐ | **配置模板失真**：`backend/.env.example` 六个键名与代码所读不一致（`DATABASE_URL`↔`AINOVEL_SECRET_KEY` 一类）⇒ 照抄即静默降级；`docker/.env.auth.example:29` 填的是**真实微信 AppID**、`:43` 是真实个人邮箱（还被 `deploy-auth.sh:152` 写成默认值）；`docker-compose.prod.yml` 指向不存在的 `frontend/` 与 `nginx/`、并把零消费者的 MinIO 健康检查设成后端启动前置（`pyproject.toml:45` 仍锁 `minio==7.2.15`，`app/` 内 grep minio **零命中**） | 内测走现成的 `deploy-auth.sh` | 任何一次"照文档部署"都会踩 |
| L1-8 ☐ | **S23 外部编辑器改动不产生快照**（`watch_service.py` 只广播不 `save_version`）⇒ 作者在 VSCode 改的那一版不在历史里，回退时消失 | 已登记 P4，桌面单机低频 | **内测者里有人用外部编辑器 ⇒ 立即升档**（这是静默丢稿，正是本项目判据第 1 条的形状） |
| L1-9 ☐ | 前端三个"知情不报"的小钉：`UserMenu.tsx:112` "设置"按钮按下只关菜单（`// TODO: 打开设置页面`，是**全仓唯一一个死按钮**）；`VersionHistoryBar.tsx:450` 的 `pre_polish` 标签后端无产地；`ForeshadowingPanel.tsx:287` 把不可变 `chapter_no` 渲染成"第 N 章"（删过章的书里是错的） | 不阻断主链 | 有非技术内测者时（设置入口尤其：他要配网关地址） |
| L1-10 ☐ | **对外门面文档错位**：根 `README.md` 宣传 8 atomic tools / LangGraph 2 nodes / `ask_user` via `interrupt()` / Writing Rule Engine / `context_assembler.py`——这些全在 `backend-guardrails.md` 的"已消失机制（禁止再写入代码与文档）"清单里 | 内测用户不看 README | 官网或发布页对外可见时 |

---

## 四、L2 · 延后并登记（明确不做，附触发条件）

| 项 | 为什么不做 | 触发条件 |
|---|---|---|
| 多租户 / 作品上云 / `ProjectContext` 去单例 / `gunicorn --workers` | 前提已选"本地作品 + 桌面单机"。**这一整块不是缺口，是不做的决定** | 决定脱离桌面形态 |
| 非章节文件写侧护栏（R5 本体） | 先记不拦已落地（v1.13，`nonchapter/write` + `services/analytics/decisions.py`） | 攒到真实分桶读数 → Q4 |
| 一致性巡检三族 + `locate`（Q3） | P4 登记项，判据要等真实反馈 | 有第二位作者之后 |
| 去味自动化 | §6.6 已写明形状与前置 | 先落 `deslop_hit` 事件 |
| `style_drift` 命中率事件 | §6.12 四阈值的前置 | **条件其实已到**（`style` 提示 v1.12 就摆上界面了）⇒ 可插在 L0 之后顺手做，很便宜 |
| 文风四阈值 / 交接质量 | 全是拍的；`ARCHITECTURE.md:834` 自陈"80–120K token 范围内对话质量**未测试底线**" | 见 §6.13 的读数 |
| N3 事件流跨会话归档、`notices.jsonl` 无清理（游标丢失 = 全量重注入）、待审提案无 TTL | 内测规模下增长可接受 | 需要一个**手动清理 runbook**（`DELETE /sessions/{id}` 已实装可用），并写明"事件流只增不减" |
| `docs/data-sources.md:254` 仍列已删除的 `GET /sessions/{id}/events`；`harness-alignment.md:143` 同 | 纯文档 | 顺手清 |
| 分叉 id 两个产地（`ws_agent_sessions.py:272` 自拼 `session_{uid}_{ts}_fork`，而 `event_log` 自称唯一产地） | §八.12 未修 | **建议随第一条功能 commit 清掉**：它与 N23 刚收口的纪律直接冲突，是活体回归，会污染内测期间的排错 |
| `operation-history.store.ts` + `PreviewDialog` 零挂载 | §6.7 明令"不要复活" | 不触发 |
| 支付侧死码：`PaymentRepository`（260 行零 importer）、退款（provider 里各约 100 行、**无端点无 service 方法无调用方**）、`StripeProvider`（`PaymentMethod` 枚举里没有 stripe ⇒ 不可达分支）、`get_current_user_from_token_param`（SSE 专用，零调用方）、`middlewares/resource_ownership.py`（141 行完整实现，零调用方）、`middlewares/auth_middleware.py`（**文件存在，内容为 1 个空行**） | 与 L1-1/L1-4 同源，收费那一批一起做时再处置 | 决定收费 |
| `worldbuilding_search.py:46-56` 的业务 TODO（返回 `source:"none"` + "尚未实现"，且除 re-export 外零调用方） | 挂着名字的未实现能力，N13 清理的正是这个形状，这条漏网 | 顺手删或接线 |

---

## 五、"算完成了吗"

**按"可以交给真实作者日常写作并收费"**：**没有**。创作主链确实完成了，且工程纪律罕见地诚实，
但它下面缺整整一层——L0 六项全开、L1 十项挂着。

**按"可以开始攒上线所需的数据"**：**接近，但差 L0-1 一次实测**。在打包产物真跑过之前，
"能不能跑"这个问题只有代码推论、没有事实。按本项目自己的规矩：
**没有测试走过的链，就等于没有那条链**（§6.5 T3 的原文教训），而打包产物一条测试都没走过。

还有一条必须写在明面上：**这套东西至今只被一个人用过**。全部可考的真实运行痕迹是作者本人的
4 条会话、24 个 turn（`transcript-projection.md:49-50`），且那 4 条样本已按要求删除。
文档里三处自陈"排序判据全是代码事实、没有一条来自真实作者"——这句话到本文写作这天仍然成立。
所以"L0 做完"不等于"上线"，它只等于**可以开始拿到第一批作者事实**。

一句话：**这不是收尾阶段，是另一件产品的开头。** 前 10 步做的是"作者敢不敢信这套系统"，
L0 要补的是"这家店开不开得起来"。两件事不能互相冒充完成度。

---

## 附：本文的事实来源与置信度

| 类别 | 范围 | 备注 |
|---|---|---|
| **已逐条读码复核**（可直接据此动工） | 第〇节三条事实、L0 各项引用的行号，以及：零调用方 / 零 importer / 无图标文件 / 无 `electron-updater` / 无限流 / `request.state.user` 无赋值点 / `.env.py` 凭据在库 / `uv.lock` 未跟踪 / 8 个迁移已跟踪 / `DEEPSEEK_API_KEY` 唯一来源 | 当日实测 |
| **代码推论，未实测** | "打包产物没有模型凭据"（L0-1 的任务就是证伪它） | 标为推论，不当事实用 |
| **三路调研给出、我未逐条复核** | 端点鉴权覆盖面计数（135 端点中 46 个业务端点裸奔、8 个文件里 `current_user` 是死变量）、支付 provider 横跨两套 SDK 的方法形状、`WeChatPay` 默认兜底成 `WeChatPayMock`、`is_admin` 无任何置位路径（⇒ 系统产生不出管理员）、`audit` 三处死锁中的正则失配那条、社区与内容上云通道的排查结论 | **动工到相关项时先复核再改** |
| **已更正的事实错误** | 上一轮口头汇报说"迁移文件与 `build_backend.spec` 不在版本库里"——**错了**，两者均已跟踪（先于忽略规则入库）；真实风险是忽略规则会吃掉**今后**新增的迁移。另一处："审计已挂中间件"的表述掩盖了它零产出 | 两处同形：**引用了一个看起来存在的机制，而没有去读它的消费者**——正是 §6.11 起反复清理的那一类 |
