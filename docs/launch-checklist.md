# 上线待办（Launch Checklist）

> **这份文档回答另一个问题**。[creation-scenarios.md](./creation-scenarios.md) 排的是
> **"这套系统对作者有没有用"**（七条根因、施工顺序 1–10）；本文排的是
> **"这台机器能不能作为一门生意开起来"**。两件事的判据不同，完成度也不同——
> 前者大体完成，后者接近零。**不要用前者的完成度推断后者**（这是本文存在的主要理由）。

**版本**：v2.0 / 2026-10-14（v1.1–v1.4 落在 2026-10-13，v1.5–v2.0 落在本日）。
所有结论来自当日的三路只读调研 + 逐条读码复核，附文件与行号。
标注「推论」的地方是代码读出来但未实测的判断，不当事实用。

**v2.0 的变化**：**3b 落地**（可用性判断换边）——桌面侧从此不问本机表，问网关：
`services/model_inventory.py` 代问 + 缓存 + 按"上次成功的时间"分级（窗口 24 小时，用户定），
新端点 `GET /api/models` 只挂桌面侧；前端 `chat.store` 写死的 `ModelChoice` 与 `ChatPanel`
硬编码的两项一起拆掉，下拉改成消费清单，`selectedModel` 变成"清单里的别名或 null"。
三条形状上的收获记在项里：**分级判据只住一处**（前端连"多旧算旧"都不自己判，文案写死"一天"
就是第二个窗口产地）；**空清单有两种**（"我们不知道"与"平台一个都没配"，把后者写成前者
会把作者支去查网络）；**原因分五档各说各的话**（没凭据时一次都不出网，问了也是 401）。
第 6 格**做完了一半**（"还没确认就不能发"已写到界面上），剩下的"发出去之后断流"那一半单独记着。
☐ 3b 留下一条**已知的第二产地**并需要决定：出网点仍从本机 `MODEL_MAPPING` 取 `provider` 与静态事实，
清单里那两份没接到调用上 ⇒ 平台新增模型时旧版桌面端认不出。它不影响第一批用户，
按"不影响上线的记下来延后"的规矩挂在 3d / 第 5 格上，**不许由 3b 的 ☑ 盖过去**。
读数：后端 +21 条、前端 +13 条（`test:lib` 100 条全绿）、变异 17/17 全杀、后端全量 1426 passed。
那条"清单不许读本机表"的形状封条第一版又踩进**文本扫命中讲道理的那句 docstring** 这个坑，
已改成 AST 认动作不认提及——同一类错第二次出现，说明它该进规矩而不是留在备忘里。

**v1.9 的变化**：**3c 这一格整体 ☑**（3c-1 请求侧 + 3c-2 后台侧都落地），但那一格里没做完的半条
（`gateway + dev` 拒起闸门换成真验签、关掉"存在即信任"）**明确归 L0-3 记账**，不由 3c 的 ☑ 盖过去——
3c 只做"把凭据从请求带到出网点"，本机不解释凭据。两条决策也落了地：
① 外部改动（文件监听）排进来的索引刷新**接受现状**——留 notice、等下一次带登录态的对账补，
不为它再造第二类凭据；② **3b 的两个参数定死**（窗口默认 24 小时、超窗那一档"全灰 + 说清原因与补救动作"），
3b 从此没有待决项，可以直接施工。另：本地这一串未推送的提交按用户决定**继续在本地攒，不推 gitee**。

**v1.8 的变化**：**3c-2 落地**——三条后台起跑链（jobs 队列 / 逐章 L1 刷新 / 树对账）从此都是
"排任务那一刻捕获凭据快照、起跑那一刻在新执行段里重绑"，机制收成 `gateway.credential_segment()`。
三处只有读码才能发现的坑记在项里：jobs 的状态 JSON **就落在作品目录里**（最自然的"捕获到任务上"
的写法等于把作者的登录态印在作品上，还会让重启恢复的任务复活一个过期凭据）；`_recorded_hash`
记的是"试过"而不是"刷上了"（不修它就等于"失败之后永远不会自己跟上"）；**文件监听那条链永远没有凭据**
（外部编辑器改的章节在桌面角色下刷不动 L1，现在会响亮失败并留一条 notice，但要不要给它凭据是个新决策）。
一处与本文原话的偏差按规矩写在项里：本机**不判 token 过期**（判过期要的就是签发密钥），
"过期就响亮失败"兑现成"没有快照 ⇒ 出网点当场拒绝、有快照但过期 ⇒ 由网关拒绝"。
第二次遇到**行为等价的变异**（`create_task` 拷贝上下文把"没捕获"悄悄补上），
能用场景逼出来的用场景（跨执行段那条真能逼出来），逼不出来的用形状封条。
读数：新增 `test_background_credential.py` 14 条，全量 **1405 passed**，变异 40 条全杀——
其中一条（快照写进发给前端的进度字典）**第一次是活着的**：进度字典会被终态整份覆盖，
只在终态断言"没有凭据"必然测成绿灯，改成构建过程中取样才杀得掉。这类"验证工具自己的假阴性"
本轮是第四次遇到，形状各不相同（锚点静默失效、讲道理的那句被当作案现场、等价变异、终态看不见中间态）。

**v1.7 的变化**：**3c-1 落地**——用户凭据从此由请求自己带着走，`AINOVEL_GATEWAY_TOKEN` 这个
配置项删除（`backend/app/middlewares/auth_middleware.py` 那个**空文件**终于有了内容：把
`Authorization` 绑进唯一的 contextvar，出网点读它）。三处形状上的账都记在项里：绑定点必须在异步层
（同步依赖跑在 worker thread，线程内 set 的 contextvar 带不回来）、Provider 缓存键必须含凭据
（否则"第一个 token 一路用到底"）、没有凭据就不发而不兜底（否则刚删的后门换个名字回来）。
桌面侧那对**会按角色猜**的可用性谓词整对删除，换成只答网关立场的 `served_aliases()`；
这一删暴露出一条**行为等价、杀不掉**的变异（复述判据今天给同一个答案），于是补了一条**形状封条**——
这是本仓第一次遇到等价变异，值得单独记。
两件没做到的写在 3c-1 的 ☐ 里：jobs 仍没有凭据（3c-2），**开发机依然跑不通真模型调用**（要等 L0-3 的登录形态）。
按"实测推翻推论时先改本文"那条规矩，3c 形态段里"存进 `RunContext`"的旧措辞也改成了实现的实际形状
（绑点在异步中间件、`RunContext` 不参与凭据传递）——推论段与落地记录不许各说一套话。

**v1.6 的变化**：为做 3b 而摸底身份，结果**再次改写 3c 的前提**——桌面端本来就持有一个真云端 JWT，
而且它**每个请求都已经送到本地后端门口**（`client.ts:19-49` 统一带 `Authorization` 打本地 18888），
只是 `deps.py:112-113` 在 `decode_access_token` **之前**就 `return ensure_local_user(db)`，把它丢弃了。
三条连带结论写进 3c：① 本地后端**不该验这个签**——`HS256` 是对称算法，验签密钥等于签发密钥，
打进分发包就等于把签发权交给客户端（与决策①同族，也因此与 L0-6 的 `SECRET_KEY` 那条是同一个根）；
② 本地那个 `local@local.dev` 的 `user_id` 与云端 `users.id` **是两个各自自增的数字**（`users` 表没有迁移，
两边的库各建各的），可能同为 1 却指向两个人 ⇒ "哪个用户"只在网关侧成立，不去填这个坑而是绕开它；
③ 后端进程**不认识任何云端地址**（`AINOVEL_AUTH_SERVICE_URL` 零 Python 读者），"云端在哪"只有前端知道。
顺带一条生意事实：**订阅/支付链目前整体空转**（`get_active_subscription`、`get_subscription_plans`、
`PaymentRepository` 三个零读者，`payments` 端点在前端一次都没被调过）⇒ 3e 的真正前置是"付费路径先活着"。
代码侧补了 3a 的一处契约缺口：清单给 `provider`（实现名），使 3b 能把本机 `MODEL_MAPPING` 退役；
能力布尔刻意**不进**清单（唯一产地是 `LLMProvider` 类属性）。
另外修了验证工具自己：三个变异脚本原先把"锚点没匹配上"和"变异真存活"混在同一个存活数里报，
现在匹配 0 处或 >1 处都单列标注为失败——**锚点静默失效看起来像测试不严，其实是变异根本没打上**。

**v1.5 的变化**：L0-2 第 3 格被摸底**推翻原文**。它写的"按用户鉴权 → 配额 → 记账 → 才转发"隐含依赖
三样代码里**都不存在**的东西：① 账本 `deepseek_calls` 是零写入零读取的死表（还不在 alembic 里）；
② 全仓没有任何按用户的累计；③ 没有任何配额判定，也没有一处抛 429（而计划文案写着"每日有限 AI 生成"——
没人兑现它）。加上④桌面进程内**拿不到当前用户的 access token**（Bearer 是进程级静态配置），
"按用户"缺的是身份通路而不是代码量。据此：定下身份方案（**A 穿透既有登录态**，判据是不再造第二类凭据）、
把第 3 格拆成 3a–3e 五小格，并把 `AINOVEL_GATEWAY_TOKEN` 判成**该删的配置项**
（3c 落地时）——这不推翻第 4 格：断的是"退回厂商 key"，换的是"用户凭据从哪来"。

**v1.4 的变化**：L0-2 第 4 格（本地侧断根）落地（☑），并按"不做兼容"把第 2 格有意留下的
过渡腿**当场砍掉**。三处连带：`gateway_entry_is_configured` 断根后零读者 ⇒ 删；
`app/tools/web/providers.py` 现场回退读 `backend/.env` 的后门 ⇒ 同批收掉；
`get_context_length` 等静态事实原先也走角色解析 ⇒ 拆出 `get_model_static`。
一条施工次序被实测改写：**开发机现在跑不通真模型调用**（`test_run_context.py` 里那条
没 stub Provider 的测试一直在拿开发机的厂商 key 真发请求，砍掉退路后它当场变红——这是证据不是推论）。
⇒ 第 3 格（网关侧鉴权）从"上线前"升级为"本地开发的前置"。

**v1.3 的变化**：L0-2 前两格落地（角色开关 ☑ / 网关透传 ☑）。两处与预设不同，都记在项里：
① **不需要新写 Provider 类**——厂商 Provider 本来就只按 `base_url + api_key` 发 OpenAI 兼容请求，
"接网关"就是把这两个值换掉；② 顺出两条真缺陷/事实——`DeepSeekProvider` 硬编码 `base_url`
把工厂传入的值吃掉（⇒ `DEEPSEEK_API_BASE` 从来没有效过，接网关时会静默直连厂商），
以及桌面端接上网关后**再也没有能力**判断模型可用性（第 3 格必须补 `GET /inference/models`）。
新增一条临时闸门：`gateway + ENV=development` 拒绝启动（L0-3 真验签落地前的替代物）。

**v1.2 的变化**：钉下第 4 条前提决策（**网关落在同一代码库的 `gateway` 角色**，判据是"事实源不能有两个产地"）；
L0-2 据此拆成六格施工次序，并记下摸底结果——模型调用出口已经只有一处（`llm/factory.py:50`，
8 个调用点全走它，全仓构造 vendor client 只 1 处）⇒ 网关是"换一种 Provider 实现"，不是重写一层。

**v1.1 的变化**：`L0-1` 已实测并完成（☑）——推论"打包版跑不了模型调用"**证实**，
但它是最轻的一条：产物原先 100% 起不来，起来后还是个空壳（四条缺陷全部静默或半静默，
源码态一条照不出，读数见 L0-1 实测记录）。实测顺带炸出一条**主链真缺陷**，另立 `L0-7`；
并把 `L0-3`（发布面整个是开的：`/docs` + 116 条路径）与 `L0-6`（第二份在库凭据）补了实证。

---

## 〇、钉住的四个前提决策（2026-10-13）

这四条不是待办项，是**已定的前提**。后面每一项的重要度都是相对它们算出来的；
决策若推翻，先改本节，再重排清单。

| 决策 | 选定 | 连带后果（不可回避） |
|---|---|---|
| **LLM key 归属** | **平台出 key**（不提供"用户自带 key"入口） | key 绝不能进分发包 ⇒ 一切模型调用必须经过运营方控制的服务器 ⇒ **推理网关是功能前置，不是优化项**；烧的是运营方的钱 ⇒ 成本闸门从"卫生问题"升级为"生存问题" |
| **服务边界** | **本地作品 + 云端推理网关** | 正文 / 事件流 / 索引 / 版本快照只存用户本机，只有模型调用上云 ⇒ 多租户不是待办（明确不做）；但**作品备份从"锦上添花"变成"唯一防线"**——网关帮不上磁盘故障与误删 |
| **产品形态** | 桌面单机（Electron 拉起本地后端），**一进程 = 一用户 = 一部打开的作品** | [`ProjectContext`](../backend/app/services/project/project_context.py) 是进程单例（`:17-35` 单例 + 一份 `_current_project_path`），这是**既定约束而非缺陷**；内测者必须被告知 |
| **网关落在哪里**（v1.2 追加） | **同一个 `backend/` 代码库、两种运行角色**（`AINOVEL_ROLE = desktop \| gateway`），不新开服务 | 判据不是偏好，是**事实源**：账本表（`deepseek_calls`）、`PLAN_PRICES`、订阅 schema、JWT 签发与验签、`LLMProvider` 接口与 8 个调用点**已经全在这个库里**。新开服务只有两种下场——把这些定义复制一份（= 第二个产地，定价与成本的漂移从此无人守），或跨进程回扣本库（= 多一条凭据链与一类半死状态）。当前内测规模用不上独立扩缩。**触发重估的条件**：网关需要自己的发布节奏 / 自己的伸缩曲线 / 路由白名单再也压不住 |

### 四条决策照出的三个重要度变化

· **自动更新**从"方便"变成**阻塞**：网关协议一改，不能升级的老客户端全体失效——
那是运营方被自己的客户端版本锁死，比用户拿不到新功能严重得多。
· **成本闸门 / 限流**从"最佳实践"变成**阻塞**：钱从谁的账户出，闸门就必须在谁手上。
今天全后端只有一个全局 `DEEPSEEK_API_KEY`（`settings.py` 的定义 → `llm_config.MODEL_MAPPING`
的三条 deepseek 配置），**没有按用户取 key 的分支**，也就没有任何一道闸能落在"某个用户"头上。
· **决策④（网关与本库同源）换来的新风险**：同库双角色最坏的失败不是"网关没做好"，
而是**网关角色不小心挂上了碰作品目录的那批路由**——L0-1 实测到发布进程挂着 116 条路径，
所以"角色 ⇒ 路由白名单"必须是**测试封住的白名单**，不能靠 review 时记住。
它同时是给的好处：账本、定价、订阅、鉴权这些事实源**不必有第二个产地**。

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

**验证工具自己的四条规矩**（每条都是踩出来的，不是设计时想出来的）：
· **形状封条按 AST 认动作，不许文本扫**——文本扫第一条命中的永远是"讲道理的那句 docstring"
  （3c-1 的 `startswith("Bearer` 一次、3b 的 `MODEL_MAPPING` 一次，同一坑踩了两次）；
· **行为等价的变异要用形状钉住，不许因为它杀不掉就放弃那条判据**——"今天自己看一眼 api_key
  给的是同一个答案"不等于这条判据不需要产地唯一（3a 的 `served_aliases`、3c-2 的"入队捕获"
  两次都是这种；能靠场景逼出差别的先靠场景，逼不出来才上形状）；
· **变异锚点匹配 0 处或 >1 处一律单列判失败**——锚点静默失效看着像"测试不严"，其实是变异
  根本没打上，这个假阳性会直接毁掉对整套封条的信任；
· **断言要落在状态被覆盖之前**——"泄漏只在中间态"那一类，终态断言永远看不见
  （3c-2 的 G39 第一次就是这么活下来的）。

---

## 二、L0 · 阻塞上线

顺序有**因果依赖**，不是按主观重要度排的：
`L0-1` 决定后面所有判断准不准；`L0-2` 与 `L0-3` 是同一个网关的两半；
`L0-4` 让前三项的成果能到用户手里；`L0-5` / `L0-6` 是"平台出 key"这个决策新增的两块债。
`L0-7` 不在因果链上——它是 `L0-1` 实测时**顺带炸出来的主链缺陷**，按"静默错误"这条判据进 L0。

### L0-1 ☑ 打包产物端到端真跑一次（先证伪，再动工）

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

- [x] 后端产物构建 + 启动 + 端点探测（2026-10-13，见下方实测记录）
- [x] 记录四件事：能否启动 / 模型调用是否报缺凭据 / `/docs` 与 `/redoc` 是否开着 / `console=True` 是否弹窗
- [x] 实测结论写回本节；与推论不符的地方（`/docs` 的判据、"打包版跑不了模型调用"的**严重性**）已就地更正
- [ ] **仍未做**：装到一台干净机器（无 `.venv`、无 `backend/.env`、无 node）跑 Electron 全量包，
  并走一遍 Agent 主链（WS + 工具落盘）。本次只验到"后端产物 + REST 层的非模型主链"

**验收**：一份"打包产物真实行为"实测记录。✅ 已产出（下方）。

#### 实测记录（2026-10-13，`backend/dist/novelai-backend` 冻结产物真跑）

一句话结论：**推论"打包版跑不了模型调用"是对的，但它是最轻的一条。真正的形状是——
产物原先 100% 起不来，起来之后也曾是个空壳**。四条全是静默或半静默的，源码态一条都照不出。

**① 构建工具无处声明**（已修）
- `backend/scripts/build_backend.sh:9-11` 检查 PyInstaller，缺则报错——**失败是响亮的，这点做对了**；
- 但 `pyproject.toml` 里 `pyinstaller` 出现 **0 次**：既不在主依赖也不在 dev 组。
  后果比"要手工装一次"更糟：`start-dev.sh:107` 每次开发都跑 `uv sync`，而 **`uv sync` 会把未声明的包剪掉**
  ⇒ "能打包"变成一种依赖机器记忆的偶发属性，而它的失败通常在发布当天才暴露。
- 处置：声明进 dev 组（`pyinstaller>=6.0.0`），并把脚本里"手工 `uv pip install`"的错误提示改掉。

**② 构建押在用户目录上**（已修）
- 实测 `PermissionError: ~/Library/Application Support/pyinstaller`——PyInstaller 默认往家目录写缓存，
  不可写就整个构建失败。等价于"**CI 上不可复现**"，且任何 HOME 只读的机器都打不出包；
- 处置：`build_backend.sh` 内 `export PYINSTALLER_CONFIG_DIR=${…:-$PWD/.cache/pyinstaller}`，
  缓存收进仓库（`.cache/` 已被忽略）。此后**不带任何环境变量**也能构建成功。

**③ 冻结产物启动即崩（两处）**（已修）
- `ModuleNotFoundError: No module named 'passlib.handlers.argon2'`。
  passlib 的 handler 是按 `schemes=["argon2"]` 这个**字符串**在运行时 `__import__` 的，静态分析看不见；
  contrib 里的 `hook-passlib.py` 注释写着"collect all handlers"，**实际只列了两项、不含 argon2**。
  而 `security.py:19` 的 `CryptContext` 在 **import 期**就展开，链路
  `main.py → api/router → payments → deps → services/auth` 全是模块级 import ⇒ 整个后端一执行就死，
  连端口都不监听。这不是"登录坏了"，是"产品起不来"。
- `Error loading ASGI app. Could not import module "app.main"`。
  `main.py` 的 `__main__` 用 `uvicorn.run("app.main:app")` 的**字符串形式**，而 PyInstaller 把入口脚本编成
  `__main__`，归档里根本没有 `app.main` 这个模块名。uvicorn 还把真正的 `ImportError` 咽掉，只留一句
  "Could not import module"——排查成本全在这条错误信息上。改为传**对象**（顺带消掉源码态的重复初始化：
  原先 `python app/main.py` 会先在本进程建一份 app+engine，再让 uvicorn 按字符串又建一份，服务的是第二份）。

**④ 产物起来了，但里面是空的（两处）**（已修）
- **工具系统 0 个**：`auto_load_tools` 用 `Path(__file__).parent.iterdir()` 发现工具，而冻结态盘上没有
  `_internal/app/tools/`（实测 `FileNotFoundError`）；更糟的是 `main.py` 的 `startup_event` 把它
  `try/except` 成一句 error 日志，然后照样打"应用启动完成"、`/health` 照样 200。
  **一个没有工具的写作 Agent 会正常聊天、正常应答，只是每个落盘动作都失败**——最难查的那种形状。
  另有一半问题在包外：`importlib.import_module(动态名)` 静态分析看不见，实测归档里 `app.tools.*` 只有
  **11 个**（全量 30 个 .py）⇒ 就算枚举修好，三分之二工具也没打进包。
  处置：枚举按运行态取产地（源码态读目录 / 冻结态读 PyInstaller 的归档模块树 `get_pyz_toc_tree()`），
  spec 显式收集 `app/tools`，**两支都规定"读不到就抛"**，并删掉 `main.py` 里那个 try/except。
  两条产地指向同一件事（"这里有哪些模块"），所以没有多出一份需要人对齐的清单。
- **一方数据完全不随包**：`datas` 只收四个第三方库，产物里没有 `app/prompt_registry/prompts`（一个
  system prompt 都没有，Prompt Registry 只打一句 warning 就返回 0 个模板继续跑）、没有
  `assets/bpe/cl100k_base.tiktoken`（token 估算退化成字符数——而按元熔断读的就是这个估算）、
  `refs/` 与 `rules/` 两个内置知识库目录是空的（`read_file("refs/xxx.md")` 全失败）。
  处置：spec 加 `FIRST_PARTY_DATA`，按"包内相对路径 == `backend/` 下相对路径"随包（20 个文件）。
  ⚠️ 踩到一个 PyInstaller 的坑：`datas` 的第二元被当**目录**用，源是文件时写全名会产出
  `relation_types.json/relation_types.json`——随包了但读不到，且第一版封条没抓住它（封条自己也是被测对象）。

**四件事的读数**（修完之后，同一份产物）

| 探测 | 结果 |
|---|---|
| 能否启动 | ✅ `14:35:55` 首行 → `14:35:59.672` 启动完成（约 4.6s）；`/health` → `200 {"status":"ok","version":"1.0.0"}`；工具注册 **27 个**，分 6 类 |
| 模型调用 | ✅ 推论**证实**且**这条做对了**：`POST /api/name-generator/generate` → `500 生成名字失败: 模型 deepseek-v4-flash 的 API Key 未配置`。包内确无凭据，而失败是响亮的、指名道姓的。⇒ 这条不属于 L0-1 要修的缺陷，它就是 L0-2（网关）存在的理由 |
| `/docs` `/redoc` | 🔴 **都开着**：`/docs` 200、`/redoc` 200、`/openapi.json` 200 且暴露 **116 条路径**。原因不是配置写错，是 `backend-manager.js:61` 传 `ENV=dev` 而 `settings.py:149-150` 把 `dev` 归一化成 `development`——`main.py:152-153` 的"仅开发环境开文档"在发布包里**恒成立**。CORS 同理走 dev 分支（实测陌生 Origin 的预检未获放行，风险主要在文档与路由面） |
| `console=True` | ✅ 桌面形态不弹终端窗：产物是**裸可执行文件**（不是 `.app` bundle），由 Electron `spawn` 起来、stdout/stderr 被管道接走（`backend-manager.js:97-114`）。⚠️ 未实测：用户从 Finder 双击它应当会开一个 Terminal 窗口——正常路径碰不到它，但这意味着产物不该被单独交付 |

**主链非模型部分在冻结产物里真跑通**：`POST /api/project/create` → 建作品成功，
`POST /api/project/chapters/create` → 建章成功，盘上落
`projects/<work_id>/chapters/chapter_00002_起步.md`、`.novelai/chapters.json`、`README.md`、`.gitignore`、
`data/novelai.db`、`data/logs/app_*.log`。⇒ 冻结态的存储层与 sqlite 建表链是通的。

**顺带炸出一条主链真缺陷**（与本项无关，另立 L0-7）：创建章节时日志打了
`⚠️ L1 提取失败 chapter_no=2: UnifiedIndexExtractor.extract_chapter_l1() got an unexpected keyword argument …`。

**这一项的净结论**：L0-1 的价值不在于"验过了"，而在于它**改写了后面几项的性质**——
`/docs` 那条把 L0-3 从"鉴权宽松"升级成"发布面整个是开的"；打包链的静默形状把"封条必须能测冻结态"
变成一条长期要求（`tests/test_frozen_build_inputs.py`，14 条 + 13 条变异全杀）。

### L0-2 ☐ 云端推理网关（平台 key 唯一的家）

**先记一条好消息（L0-1 后摸底，已读码确认）**：模型调用的出口**已经只有一处**——
`app/llm/factory.py:50 get_llm_provider(model)`，全后端 8 个调用点全部走它
（`agent_node.py:760,1588`、`message_compactor.py:265,336`、`unified_index_extractor.py:150`、
`ln_recursive_builder.py:380`、`name_generator.py:233`），全仓构造 vendor client 的地方**只有 1 处**
（`factory.py:90-94`）。⇒ 网关不是"重写一层调用"，而是**给这一个 seam 换一种 Provider 实现**：
`LLMProvider`（`app/llm/base.py`，Seam Definition 层）已经是一个抽象接口，
加一个 `RemoteLLMProvider` 与现有的 `DeepSeekProvider` / `OpenAIProvider` 平级注册即可。

**施工次序（每一格一条 commit）**

- [x] **第 1 格 · 角色开关**（2026-10-13 落地）：`AINOVEL_ROLE = desktop | gateway`，默认 desktop，
  **拼错一律在 import 期抛**——`gatewau` 若静默退回 desktop，部署出来的"网关"
  就是一个能读写作品目录的单机后端，而且没人会注意到。
  判据下沉成两个纯函数（`main.routers_for_role` / `main.should_load_local_tools`）：
  网关角色拿到的是 `router.GATEWAY_ROUTERS` 展开的**白名单**（今天为空，第 2 格起逐条认领），
  `/device` 与作品目录路由都不在它里面；且**一个本地工具都不装**——互斥不能只裁路由，
  装上工具就等于"这个进程能读写作品目录"在代码里成了事实，只是暂时没有入口。
  封条 `tests/test_app_roles.py` 10 条 + 变异 8 条全杀。其中"认领表非空时"的方向是拿一张
  **合成认领表**走同一条展开路径验的：空表的对拍只能证明"没多挂"，证明不了"挂对了"。
- [x] **第 2 格 · `RemoteLLMProvider`**（2026-10-13 落地，形状与预设不同——更省）：
  实测发现**不需要新写一个 Provider 类**。厂商 Provider 本来就只按 `base_url + api_key`
  发 OpenAI 兼容请求，所以"接网关"= 把这两个值换成"网关地址 + 用户凭据"。
  落地的是三件：
  ① `llm_config.resolve_wire_config`——**角色解析只此一处**（`get_model_config` 与
     `is_model_available` 共用，分成两处就会漂成"列表说能用、调用说不能用"）；
  ② `app/api/endpoints/inference.py`——OpenAI 兼容的**逐帧透传**端点，
     职责严格限定为"认出别名 → 换成上游（厂商 key 与厂商模型 id）→ 原样搬运字节"；
  ③ `app/core/gateway.py`——路径拼法的唯一产地（桌面端拼 URL 与网关认领路由对拍，
     两处各写一遍的错法是"必 404"，而它只在真连上网关那一刻暴露）。
  **必须穿过去的三件事**已由测试逐条验到（假上游 `MockTransport`，不是读源码形状）：
  流式逐帧 + 最后一帧 `usage` 原样到达、`ContextOverflowError` 的判据（**两条分支各自**
  决定一次状态码，非流式那条绿着时流式那条可以吞掉 400——补测后才杀得住）、
  厂商 key 只在网关侧外发。封条 `tests/test_gateway_inference.py` 14 条 + 变异 11 条全杀。

  这一格顺出两条事实：

  🔴 **`DeepSeekProvider` 硬编码 `base_url`，把工厂传进来的值吃进了 `**kwargs`**
  （`llm/deepseek.py:57-59`）。⇒ `DEEPSEEK_API_BASE` 这个配置项对 DeepSeek 侧**从来没有效过**
  （又一个"零消费者的旋钮"）；更坏的是接网关时它会**静默指向厂商直连**——
  带着网关凭据去敲 DeepSeek 的门，401 之后没人看得出根因是这一行。已修（改成"传了就用，没传才用默认"）。
  ⚠️ 同形检查：`OpenAIProvider` 本来是正确的，说明这是单个 Provider 的疏漏而非约定。

  ⚠️ **桌面端接上网关后，再也没有能力判断"某个模型可用不可用"**——那件事的事实源在平台侧。
  已用测试把这个变化钉住（不是"应该这样"，是"已经这样"），下界是第 3 格必须补
  `GET /inference/models`。

  🔒 **新增一条临时闸门**：`gateway` 角色 + `ENV=development` **拒绝启动**
  （开发态是"Bearer 后面有东西就算登录"，而这个进程持有平台的厂商 key ⇒
  任何连得上端口的人都能白拿额度，账单落在运营方）。这是 L0-3 真验签落地前的替代物。

  ➕ **留下的过渡腿**：`desktop` 角色 + 未配网关 ⇒ 仍直连厂商，但每次构造 Provider
  都打一行 warning 明说"这不是网关已接通"。**第 4 格把它砍掉**，不是"以后再说"。
  ↩︎ 记（同日）：这条腿在第 4 格**当场砍除了**，而且没等到第 4 格排到——用户指令"避免双线开发、
  不做兼容"之后它就没有存在的余地。留着的每一天，"平台出 key"这条前提都只在前台成立。
- [ ] **第 3 格 · 网关侧闸门**：按用户鉴权（接 L0-3 的真实 token）→ 配额 → 记账 → 才转发。
  超额必须 429 且**留痕**（谁、哪部作品、烧了多少）
  ➕ **第 4 格把它的重要度改了**：断根之后**本项是开发机能否跑通模型调用的唯一挡路件**。
  桌面端递过来的 Bearer 是用户凭据，而 `/inference/chat/completions` 现在挂的是
  `Depends(get_current_user)`——`ENV=production` 下它要的是 JWT，于是桌面端递什么都会被 401。
  闸门（`gateway + ENV=development` 拒起）是**替代物不是长期件**：它替代的是"没人校验入站请求"，
  第 3 格的真校验一落地就该被替掉，两条机制并存等于又一次双线。
  ➕ 同批要改的文档：`README.md:54` / `README_CN.md:54` 还在教开发者"填 `DEEPSEEK_API_KEY` 就能跑"——
  断根之后那是**网关侧**的配置，桌面角色填了也不会生效。第 3 格能给出可照做的本地双进程步骤时一起改，
  现在改只会写出一段照着做跑不通的说明。
  ➕ **第 2 格带出来的一条**：网关必须回答 `GET /inference/models`（平台真配了 key 的模型清单）。
  桌面端接上网关后**再也没有能力**判断"某个模型可用不可用"——那件事的事实源在平台侧。
  当时用一条会"同时列出没有 key 的模型"的测试钉住这个变化；3c-1 之后它升级成了更强的形状封条：
  桌面侧那对会按角色猜的谓词（`is_model_available` / `get_available_models`）**整对删除并禁止回来**
  （`test_the_desktop_side_has_no_availability_predicate`）。不补这个端点，界面就会列出真调用必 500 的模型。

  🔴 **2026-10-14 摸底：这一格的原文在当前代码里没有立足点**，它隐含依赖三样**都不存在**的东西。
  四条实证（逐条 grep 过全仓）：
  ① **账本是一张死表**：`deepseek_calls`（[`models/__init__.py`](../backend/app/models/__init__.py) 的
  `DeepSeekCall`，含 `user_id`/`tokens_used`/`cost`）——**零写入点、零读取点**，且不在 alembic 里
  （只靠启动 `create_all`）。列也不够用：只有一个笼统 `tokens_used`，**没有** prompt/completion/cache_hit/cache_miss
  拆分（而这三档差价 50 倍，是成本判据的输入），没有作品标识，没有幂等键。
  ② **没有任何按用户的累计**：全 `app/` 里 `func.sum` / `group_by` 零命中。在跑的账只有两处——
  进程内存的 `TokenTracker`（`end_session` 每轮 pop 丢弃、重启归零），和每轮成本快照落在
  **用户本机的 JSONL 事件流**里。后者网关看不见（决策②"正文不上云"的直接后果），
  于是"记账"这件事**必须在网关侧另起一处**，不能指望现有的账。
  ③ **配额判定与 429 完全不存在**：`Subscription` 有 `plan` 但与用量零联动；`PLAN_PRICES` 只有两个读者
  （下单金额、计划列表文案）；而计划文案里写着"每日有限 AI 生成"——**没有任何代码兑现它**（L0-6 的假承诺家族）。
  ④ **桌面进程内拿不到"当前用户的 access token"**：`token` 是 `get_current_user` 的局部变量，返回 `User` 后即消亡；
  `RunContext` 与 agent `state` 的全部身份字段只有 `user_id` / `session_id` / `project_path`。
  发模型请求时用的 Bearer 是 `settings.py` 的 `AINOVEL_GATEWAY_TOKEN`——**同进程所有会话共用一个静态字符串**。
  ⇒ "按用户鉴权 → 记账"这一步缺的不是代码量，是**身份通路**。

  ⚖️ **身份通路的判据与结论**（两个候选，按"事实源唯一"选）：
  · **A 穿透既有登录态**：access token 由本库签发（`security.py` 的 `create_access_token`，payload 带 `sub`/`exp`），
  把它从请求穿到出网点（`ws_agent → runtime → RunContext → 出网调用`）。代价真实：Provider 实例现在
  **按模型名做进程级缓存**，而凭据随请求变——两者冲突必须正面解决（实例不再持有凭据快照，或缓存键含凭据）。
  · **B 进程级客户端凭据**：桌面后端启动时向平台换一个 token，与决策③"一进程=一用户"契合、改动小。
  **选 A。** 判据不是省事：B 会在登录 JWT 之外**再造一类凭据**（两种有效期、两套吊销路径、两个签发点），
  而 ④ 说明本库已经有唯一的那一个。B 省下的正是本项目反复付账的那笔（`DEEPSEEK_API_BASE`、`deepseek_calls`
  都是"另起一处结果没人接"）。
  ⇒ 连带后果：**`AINOVEL_GATEWAY_TOKEN` 这个配置项应当删除**——它是 B 的形态。第 4 格定的"两件套"里，
  网关地址是配置、凭据是运行态，两者本就不该同为配置。**这不推翻第 4 格**：断的是"退回厂商 key"，
  换的是"用户凭据从哪来"，出口依旧只有一个。

  🔨 **据此把第 3 格拆成五小格（每格一条 commit，依赖已标出）**：
  - [x] **3a · 网关回答 `GET /inference/models`**（2026-10-14 落地）：
    [`app/api/endpoints/inference.py`](../backend/app/api/endpoints/inference.py) 的 `model_inventory()`
    与 `GET /api/inference/models`。答的形状严格是**别名 + 静态事实**（`context_length` / `max_output_tokens`），
    判据**不复述**——直接复用 `get_available_models()`，它与真调用共用同一个 `resolve_wire_config`，
    另写一遍"有没有 key"就会漂成"列表说能用、调用说不能用"。
    三件刻意不给：厂商 id（翻译权独占，给了就是第二个模型 id 产地）、key/base_url（清单不是凭据）、
    定价（第 5 格还没做，在这里给出去等于默认它是网关的副产品，从此谁都可能拿它算钱）。
    ➕ 落地时逼出来的一条判据：**`default` 只在该别名也在清单里时才给，否则回 `None`**。
    本机 `DEFAULT_MODEL` 指着一个平台没配 key 的模型是完全可能的（开发机上 `DEEPSEEK_API_KEY`
    恰好有值才没暴露，发布包里它就是真的）。从清单里挑一个顶替 = 第二个"默认模型"产地，
    而界面会把顶替那项当成默认可用项，第一次调用就撞 500。
    与 `chat/completions` 挂**同一个入站依赖**（3c 换真验签时两处一起换，不留"转发有闸、清单没闸"）。
    ↩︎ 同日补录（v1.6）：清单每项**给 `provider`（实现名）**。原设计只给"别名 + 静态事实"，
    那样 3b 没法把本机 `MODEL_MAPPING` 退役——桌面端建 Provider 仍要回查本机那张表，"模型事实"
    就留着第二个产地。同时**刻意不给能力布尔**（`supports_tools` 等）：它们唯一产地是
    `LLMProvider` 的类属性，复制进清单就有第二份声明，一漂移是"agent 以为能发 tools"。
    封条 `test_every_offered_alias_names_a_provider_the_desktop_can_construct`（名字必须能在工厂注册表里
    取到类——清单不许答一个自己兑现不了的事实）。
    封条 6 条 + 变异 G18–G23（清单泄露厂商 id / 不看平台是否真配 key / 默认值顶替 / 清单不挂闸 /
    不给实现名 / 把别名当实现名）全杀，本项累计变异 **23/23**；全量 1385 passed，ruff 干净。
    ☐ 消费者是 **3b**——这一格不许悬空成"有端点没人用"。

    ⚠️ 过程记录一条（它本身是个坑的形状）：补 `provider` 时我把 `model_inventory()` 的构造
    抽成了 `_inventory_entry()`，缩进一变，**变异脚本里 G18/G22/G23 三条锚点静默失效**——
    脚本当时报"20/23 杀掉、三条存活"，看着像测试不严，其实是变异**根本没打上**。
    已在三个脚本里加两条硬约束：锚点匹配 0 处或 >1 处都算失败并单列标注（`锚点失效` / `锚点不唯一`），
    绝不再与"真存活"混在同一个数字里。封条会漏，锚点也会漏——**验证工具自己也要有假阳性的自觉**。

    🔬 **顺带补了一次真进程实测**（`AINOVEL_ROLE=gateway` + `ENV=production` 起在本机回环端口）：
    启动日志明写"gateway 角色：跳过本地工具装配"；`/openapi.json` 里只有 **4 条路径**
    （`/` · `/health` · `/api/inference/chat/completions` · `/api/inference/models`）——
    L0-1 在发布包里量到的是 **116 条**。这是决策④那条白名单**第一次在两进程之外被量到**，
    此前只有源码态的封条；`/docs` 与 `/redoc` 在 production 形态下 404；入站闸真的挡——
    不带凭据 401，带 `Bearer garbage` 也 401（`{"success":false,"code":401,…}`）。
  - [x] **3b · 可用性判断换边**（2026-10-14 落地：后端 `ccb5ffd2d` + 前端同批）：
    桌面侧改问网关（带缓存，不可达就是不可达，**不许静默回落到本机表**）、新增桌面侧清单端点
    `GET /api/models`、前端下拉改为消费它。越界的那两处都拆了：
    [`chat.store.ts`](../frontend-electron/src/stores/chat.store.ts) 里写死的 `ModelChoice` 类型与
    `ChatPanel` 里硬编码的两项 ⇒ `selectedModel` 现在是"**平台清单里的别名**"（`string | null`），
    清单里没有的那一项连出现在下拉里的资格都没有。
    🔨 落地时读出来的三件事：
    ① **分级只看"上次成功是什么时候"**，判据只住在
      [`services/model_inventory.py`](../backend/app/services/model_inventory.py) 的 `availability_for`
      一处；前端的 [`lib/modelCatalog.ts`](../frontend-electron/src/lib/modelCatalog.ts) 只做搬运与措辞，
      连"多旧算旧"都不自己判——窗口秒数来自后端。**这条不是洁癖**：文案里写死"一天"就是第二个窗口产地
      （`modelCatalog.test.ts` 专门钉了一条"那句话里的窗口长度取自后端"）。
    ② 超窗那一档给的是**空清单**，而空清单有两种：`unavailable`（我们不知道）与
      `fresh + models=[]`（问到了，平台一个都没配 key）。界面必须分开说——把后者写成"拿不到清单"
      会把作者支去查网络，而网络是好的。**"响亮失败"最容易做过头的地方就在这儿**。
    ③ 拿不到的原因分五档各说各的话（缺地址 / 没登录 / 连不上 / 网关非 2xx / 答的不是清单），
      继承第 4 格"缺哪个点哪个"。**没凭据时一次都不出网**：问了也是 401，而把它记成"网络失败"
      就会有人去查代理。缓存**只在内存**且只记两样（清单 + 最近一次成功的时间，一起换）——
      落盘就成了第二份"平台能服务什么"，而这份事实天然会过期。
    ☐ **3b 留下一条已知的第二产地，需要一个决定**：出网点（`llm/factory` → `resolve_wire_config`）
      仍然从**本机** `MODEL_MAPPING` 取 `provider` 与静态事实；清单里那两份是给"选哪个"用的，
      **没接到调用上**。后果很具体：平台新增一个模型（或改了某别名的实现名）时，
      旧版桌面端**认不出它**——清单里有、本机表里没有 ⇒ "不支持的模型"。
      要断就得让出网点只认清单（3a 给 `provider` 就是为了这一天），但那连着两件事：
      静态事实里"定价"不在清单内（第 5 格才给），以及分发包里那张表还留不留。
      **它不影响上线的第一批用户**（平台不加新模型就碰不到），按"不影响上线的记录延后处理"的规矩
      记在这里，等 3d / 第 5 格时一并定——不许由"3b ☑"盖过去。
    🔬 读数：后端 [`tests/test_desktop_inventory.py`](../backend/tests/test_desktop_inventory.py) 21 条
      （含一条真 HTTP 走完整链：前端带 Authorization → 中间件绑进执行段 → 本机端点问网关 → 答给界面）
      + 前端 `src/lib/modelCatalog.test.ts` 13 条（`npm run test:lib` 共 100 条全绿）；
      变异 `/tmp/mutate_inventory.py` **17/17 全杀**（I1 超窗仍当可用、I6 换清单不换时间、
      I7 静默回落本机表、I11 残缺项尽力解析、I17 把"问的一方"挂进网关白名单…）；
      后端全量 **1426 passed**，`tsc --noEmit` 与 eslint 对新改文件干净。
      一条自纠：那条"清单不许读本机表"的形状封条第一版用**文本扫**，第一条命中的是
      **讲道理的那句 docstring**——同一个坑上一轮踩过，这次改成 AST 认动作不认提及。
    ✅ **2026-10-14 决策（用户定）：按"上次成功的时间"分级。** 窗口内继续用缓存里那份旧清单，
    超过窗口就全灰 + 界面明说原因。⇒ 缓存必须记**两样**：清单本身 + 最近一次成功拉取的时间。
    第 6 格界面上那句话随之分两档："清单有点旧（仍在用）" 与 "已经拿不到清单（模型不可用，本地稿照常能写能看）"。
    ✅ **2026-10-14 两个参数已定（用户定），3b 没有待决项了**：
    · 窗口默认 **24 小时**（做成配置项，`AINOVEL_…` 一个旋钮；取向是"定价、下架、配额这类事实，
      旧一天就不该被当成真的"）；
    · 超窗那一档写 **全灰 + 说清原因与补救动作**，例："拿不到平台的模型清单（上次成功：3 天前），
      无法确认哪个模型能用——联网后会自己恢复"。**不许**只写"请检查网络"（作者分不清断网与
      被下架），也**不许**标"上次可用"（那读起来像 UI 锁住了，而真相是我们不知道）。
  - [x] **3c · 入站身份通路（方案 A）**（拆成 3c-1 / 3c-2，两半都已落地，见下）：access token 穿透到出网点，
    `resolve_wire_config` 的 desktop 凭据改自运行上下文，**删 `AINOVEL_GATEWAY_TOKEN`**。
    **与 L0-3 是同一条**（那边第 3 条"定义本地后端 → 网关的凭据链"就是这件事），不重复施工。
    ☐ **这一格里没做完的那半不许被 ☑ 盖过去**："把 `gateway + dev` 拒起闸门换成真验签、
    关掉'存在即信任'"**不在 3c 的射程里**——那是 L0-3 的第 1、3 条（本地授权与网关的信任模型），归 L0-3 记账。
    3c 只做一件事：**把凭据从请求带到出网点**，本机不解释它（⑤：验签要的就是签发密钥）。
    ➕ 3a 的真进程实测暴露了一条**没写过的拓扑前提**：网关角色只挂那 4 条路径，**没有注册也没有登录**，
    于是它无法自助产生用户；而 `_verify_token` 的 production 分支做两件事——`decode_access_token`
    （只要 `SECRET_KEY`）与 `db.get(User, sub)`（要读得到 `users` 表）。
    ⇒ 3c 必须先回答"**用户事实源在哪**"：网关与签发方共用一个库，还是网关只验签不查库
    （若只验签，"查无此人"与"签名无效"就得给出不同的失败，否则一个被删号的用户还能继续烧钱）。
    今天 `AINOVEL_DATABASE_URL` 指着哪，就是在替这件事作答，而这件事没有任何文档写过。

    🔴 **2026-10-14 二次摸底：上面那段的前提又要改一次——桌面端本来就有一个真云端 JWT，只是没人接。**
    六条实证：
    ① 桌面渲染进程真的通过设备授权 / 微信扫码拿到**云端签发的 access token**
    （`auth.py:63-80` → `security.py:35-46`，`authClient` 打 `VITE_API…` 之外的
    `VITE_AUTH_API_BASE_URL=https://auth.cosvast.com`，见 `frontend-electron/.env:4`）；
    ② 这个 token **每个业务请求都已经送到本地后端门口**——`client.ts:19-49` 给
    `VITE_API_BASE_URL=http://localhost:18888`（本地后端）统一带 `Authorization`；
    ③ 但本地后端**一个字都不验**：`deps.py:112-113` 在 `decode_access_token` **之前**
    `return ensure_local_user(db)`，token 就此丢弃（`backend-manager.js:61,81` 打包态与开发态都传 `ENV: 'dev'`，
    `settings.py:148-150` 归一化成 `development` ⇒ 这条短路在产品里是开着的）；
    ④ **本地 `user_id` 与云端 `user_id` 是两个数字**：`User.id` 两边各自自增（`models/__init__.py:46`；
    `users` 表没有任何迁移，两处的库都靠 `create_all`），桌面侧一律是 `local@local.dev` 在本机
    `~/.novelai/novelai.db` 里的 id，**可能同为 1 却指向两个人**；`User` 模型里没有任何指向云端账号的列，
    前端 store 里那个云端 `userId`（`auth.store.ts:53-60`）**全仓零读者**，从不进请求体或请求头；
    ⑤ **本地后端验不了这个签**：`security.py:16` 是 `HS256`——对称密钥，验签需要的 `SECRET_KEY`
    与签发用的是**同一个字符串**（`settings.py:183`，默认值 `dev-secret-key-123`）。
    把它打进分发包 = 任何拿到包的人都能伪造任意 `sub` 的合法 token，与决策①"key 绝不进分发包"同族。
    ⑥ 后端进程**不认识任何云端地址**：`AINOVEL_AUTH_SERVICE_URL` 只出现在 `.env:106` 与两份 docker 示例里，
    `settings.py` 未定义、零 Python 读者（又一个"配了没人读"的旋钮）；"云端在哪"这件事目前**只有前端知道**。
    ⑦（附带）sqlite 分支**完全忽略** `AINOVEL_DATABASE_URL`（`settings.py:223-226`）——`.env:38` 那条
    postgres 连接串在桌面形态下是零效果配置项。

    ⚖️ **据此定的 3c 形态**（比"新铺一条通路"省，也比原方案干净）：
    · 本地后端**不验签**，只做三件事：从已经到达的 `Authorization` 头**接住** token →
      绑进**当前执行段**（唯一的那个 contextvar，`gateway._current_credential`）→
      出网时原样递给网关。凭据的解析权与验签权**都在网关**，本机不复制第二个判据（避开 ⑤ 那个坑）。
      ↩︎ 3c-1 实现否掉了最初写在这里的"存进 `RunContext`"：`RunContext` 只覆盖 Agent 运行，
      而七个出网点里有三个根本不在运行上下文里（见下方缺口）。绑在**请求层**一处就全覆盖——
      `asyncio.create_task` 会自动拷贝上下文，SSE 生成器与子运行都读得到，`RunContext` 不必参与。
    · "哪个用户"这件事**只在网关侧成立**：网关 `decode_access_token` 拿 `sub` 记账与配额。
      本地那个 `local@local.dev` 继续只管"本机数据归属"（决策③：一进程=一用户=一部作品），
      **不与云端 id 混用**——这也顺手把 ④ 那个"两个 id 可能同为 1"的坑绕开，而不是去填它。
    · ⇒ 与 L0-3 的分工要说清：**"关掉存在即信任"是本地授权问题，"把 token 递到网关"是出网身份问题，
      两件事不互为前置**。3c 不需要等 L0-3 做完，L0-3 也不该被 3c 拖着。
    · 代价仍在原处：`llm/factory.py` 的 Provider **按模型名做进程级缓存**，凭据从此随请求变——
      这一对冲突必须正面解决（实例不再持有凭据快照，或缓存键含凭据），不许用"第一个请求的凭据一直用到底"糊过去。

    🔴 **动笔前读出的一个缺口（决定 3c 必须再拆一次）**：出网点不是一个人，是七个，
    而其中**三个不在任何运行上下文里**。逐个点名（`get_llm_provider(` 的全部调用点）：
    · [`agent_node.py:760`](../backend/app/langgraph_agent/nodes/agent_node.py) 与 `:1588`、
      [`message_compactor.py:265`](../backend/app/langgraph_agent/message_compactor.py) 与 `:336`
      —— 都在 Agent 运行里，`RunContext` 覆盖得到；
    · [`name_generator.py:233`](../backend/app/api/endpoints/name_generator.py) —— 在 **HTTP 请求内但没有 RunContext**；
    · [`unified_index_extractor.py:150`](../backend/app/services/summary/unified_index_extractor.py)、
      [`ln_recursive_builder.py:380`](../backend/app/services/summary/ln_recursive_builder.py)
      —— 索引构建，由**后台任务**触发，**连请求都没有**（`get_llm_provider()` 连模型名都不传，取默认模型）。
    ⇒ 两个后果，都要在实现里兑现，不许含糊：
    ① **凭据的产地只能有一个：一个 contextvar**，而不是"`RunContext.credential` + `request.state` 两处各读一下"。
      否则 `name_generator` 那条路要么读不到、要么逼出第二个来源。
      ↩︎ 这里原本的落点是错的（"HTTP 鉴权依赖设置它、`RunContext` 进入时捕获退出时恢复"）：
      `get_current_user` 是**同步依赖**，跑在 worker thread 里，线程内 set 的 contextvar 带不回事件循环那个任务。
      实现最终绑在异步中间件、在同一个 `finally` 里恢复，`RunContext` 不参与凭据传递（理由与封条见 3c-1 的 ①）。
    ② **后台任务天然没有活凭据**：token 60 分钟过期（`settings.py` 的 `ACCESS_TOKEN_EXPIRE_MINUTES`），
      而任务可能在很久之后才跑。正确形态是**入队时捕获、执行时重绑**，过期就响亮失败
      （"登录已过期，请重新登录后再触发索引构建"），**不许**为了让它跑通而留一个进程级兜底凭据——
      那正好把刚删掉的 `AINOVEL_GATEWAY_TOKEN` 从后门装回来。
      ↩︎ 3c-2 落地时这句改了一次：本机**判不了过期**——判过期要的就是签发密钥（与 ⑤ 同一个坑），
      所以"响亮失败"兑现成"**没有快照 ⇒ 出网点当场拒绝**、有快照但已过期 ⇒ 由网关拒绝"。
      不兜底那条一字未动。
    ⇒ 据此拆两格：
    - [x] **3c-1 · agent 与请求内的出网**（2026-10-14 落地）：凭据的通路建成一条，产地各一处。
      [`middlewares/auth_middleware.py`](../backend/app/middlewares/auth_middleware.py)（原先是个**空文件**）
      把 `Authorization` 绑进 [`gateway.py`](../backend/app/core/gateway.py) 里唯一的那个 contextvar，
      [`factory.py`](../backend/app/llm/factory.py) 在出网点读它、传进解析器，
      **`AINOVEL_GATEWAY_TOKEN` 配置项删除**。三个刻意的形状决定：
      ① **绑定点必须在异步层**。`get_current_user` 是同步依赖（跑在 worker thread 里），
      线程内 set 的 contextvar **带不回**事件循环那个任务——写在那儿会得到"有时能用、有时读到空"
      这种随调度飘的版本。封条拿真 HTTP 走完整通路，并验"不带请求头 ⇒ 读到空"，
      不许残留上一个请求的身份（那是"用别人的身份打网关"的形状）。
      ② **Provider 缓存键改成 `(模型, 凭据)`**，并丢掉同模型的旧凭据实例。只按模型名缓存
      = "第一个 token 一路用到底"，症状是过一阵子突然 401，根因藏在一张进程级 dict 里（变异 G24）。
      ③ **没有凭据就不发**，不兜底。这条拦的是最容易被"先让它跑通"绕过去的一步——
      留一个进程级兜底串等于把刚删掉的配置项从后门装回来（G25）。
      ➕ 顺带把 `Bearer ` 的剥法收成一处（`bearer_from_authorization`，**大小写不敏感**）：
      原先 `deps.py` 自己 `startswith("Bearer ")` + `[7:]`，中间件再来一遍就是两个产地，
      而那个检查大小写敏感、RFC 里 scheme 不区分——两处漂移的结局是"一处认一处不认"（G26）。
      ➕ 桌面侧那对会按角色猜的可用性谓词（`is_model_available` / `get_available_models`，
      生产代码**零读者**）整对删除，换成只答网关立场的 `served_aliases()`。
      这里暴露出一条**行为等价、杀不掉**的变异：把它复述成"自己看一眼 api_key"，今天给的是同一个答案；
      但解析器每多一条条件（配额、下架、灰度）两者立刻分叉。于是加了一条**形状封条**
      （`test_served_aliases_goes_through_the_resolver`）——会漂的复述要用形状钉，不能靠"现在恰好等价"侥幸。
      🔬 一条集成封条（`test_a_real_user_token_opens_the_forward_path`）：不 override 鉴权，
      真写一行 `User`、`create_access_token` 现签、打到 `ENV=production` 形态的网关 app，
      验签通过才转发、且外发的是厂商 key——"桌面递的凭据到底能不能被网关验通"第一次被测试走过。
      读数：`test_gateway_inference.py` 29 条用例（本格新增 7）+ `test_app_roles.py` 16 条，
      变异 **27/27 全杀**（新增 G13 缺凭据照发、G24 缓存丢凭据维度、G25 兜底凭据、
      G26 第二处剥 Bearer、G27 中间件不绑）；全量 **1391 passed**，ruff 对新改文件干净。
      ☐ **两件没做到的，记在别处不许含糊**：
      (a) 后台任务仍没有凭据 ⇒ **3c-2**（已落地，见下一条）。`background_tasks.py:180` 的 `create_task` 事实上会在
          入队那一刻继承上下文，但那是**运气不是设计**——3c-2 要把它变成显式的"入队捕获 + 执行重绑 +
          过期响亮失败"；
      (b) **开发机依然跑不通真模型调用**：通路建好了，可本机既起不来网关进程
          （`gateway + ENV=development` 拒起），也没有一个"能在本机签发给本地用户"的形态（属 L0-3）。
    - [x] **3c-2 · 后台任务的凭据**（2026-10-14 落地）：三条起跑链都改成同一个形状——
      **排任务那一刻捕获快照 → 起跑那一刻在新执行段里重绑 → 快照只待在内存**。
      三条链是 `services/background_tasks.py`（jobs 队列）、`novel_services/data/story_state.py`
      （逐章 L1 刷新）、`services/summary/understanding.py`（树对账）；机制收成
      `gateway.credential_segment(快照)` 一个上下文管理器，产地仍然只有那个 contextvar。
      🔬 动笔前没料到的三件事，都是"落点决定形状"的：
      ① **jobs 的状态 JSON 落在作品目录里**（`{project}/.novelai/agent/jobs/{job_id}.json`），
      而 `to_dict()` 同时是 API 响应体。"把凭据捕获到任务对象上"最自然的写法，
      等于**把作者的登录态印在作品上**（跟着备份、同步、"发给朋友看看"走出去），
      并且让重启后从盘上恢复的任务复活一个早已过期的凭据。⇒ 快照不进 `to_dict`、
      `from_dict` 也不读它；这两条各有一枚封条（含"把盘上的 JSON 逐个字扫一遍"那种验法）。
      ② **`_recorded_hash` 记的是"试过"而不是"刷上了"**：没凭据失败的那一轮照样把正文 hash 留下，
      于是作者重新登录后再存同一份正文会被"内容未变化"跳过。清单上一句"过期就让它失败"
      若不配这一处改动，说的其实是"失败之后永远不会自己跟上"。⇒ 只在真的拿到 L1 之后才记账。
      ③ **文件监听那条链永远没有凭据**：`watch_service` 的回调是 watcher 线程 dispatch 进 loop 的，
      不在任何请求里。⇒ 作者用外部编辑器改的章节，在桌面角色下**刷不动 L1**。
      这是方案 A + 决策③的直接后果，不是本轮的 bug；现在的行为是**响亮失败 + 一条 notice**
      （`op=index_blocked`，写在 `.novelai/agent/notices.jsonl`，agent 下一轮看得见），
      而不是静默不补。要不要给它一条合法的凭据来源，是个新的产品决策 ⇒ 记在下面 ☐。
      ⚖️ **与本文原话的一处偏差**（按"先改本文再动代码"的规矩写在这里）：原文写"过期就响亮失败"，
      实现里本机**不判过期**——判过期要的就是 `HS256` 的签发密钥，那正是 ⑤ 说桌面端不许持有的东西。
      兑现成的形状是：**没有快照 ⇒ 出网点当场拒绝**（`MissingEgressCredential`，仍继承 `ValueError`，
      让调用方分得清"没登录，重试也不会好"与"值得重试"）；**有快照但已过期 ⇒ 由网关拒绝**，
      错误落在 job 的 `error` / 构建的 `build_progress` 里。
      ➕ 第二次撞上**行为等价的变异**：`asyncio.create_task` 会把上下文拷贝给新任务，所以"删掉捕获"
      从提交段排队那条路看**今天照样能用**。jobs 队列只能靠"起跑段与快照无关"的场景（直接调
      `_run_task`）把差别逼出来；`story_state` 的"上一轮循环还活着、这一轮的正文是新排的"
      是真能逼出来的那种。逼不出来的部分用**形状封条**钉（三个起跑点必须同时出现"捕获"和"重绑"两个动作）。
      🔬 读数：新增 [`tests/test_background_credential.py`](../backend/tests/test_background_credential.py) 14 条，
      全量 **1405 passed**，变异 **40 条全杀**（新增 G28–G40：不捕获、就地读环境、不重绑、凭据落盘、
      盘上复活、失败记成已处理、拒绝不单独认领、快照进进度字典、抛成普通 ValueError）；
      ruff 对本轮新改文件干净（`story_state.py` 的 E402 与 `test_understanding_scheduler.py` 的 F401
      是改动前既有，不顺手修）。
      ⚠️ **G39 第一次是活着的**，而且红在测试身上不是实现身上：那条变异把凭据写进
      `build_progress` 的 `building` 那一份，而这一轮跑完后终态会**整份覆盖**那个字典——
      只断言"最后一份里没有凭据"就必然测成绿灯。改成**构建进行中取样**（在 `list_chapter_files`
      上装一个取样探针）才杀得掉。记在这里的理由与上一轮那三次一样：**验证工具自己也会造假阴性，
      而"泄漏只在中间态"这一类，终态断言永远看不见**。
      ☐ **三件没做到的，不许被"3c ☑"盖过去**：
      (a) ✅ **已决（2026-10-14 用户定）：接受现状**——外部编辑器改的章节先记为"索引缺这一章"并留 notice，
          等下一次带登录态的对账补上，**不**为它新增任何凭据形态（那正是方案 A 判掉的那类东西）。
          留下的要求只有一条诚实义务：那句 notice 与"缺这一章"的可见性必须说实话 ⇒ 归 ☐(b)。
      (b) `Coverage.author_line()` 那句"后台正在补齐"在这一轮 failed 之后**仍然是假的**——
          把失败与断网行为写到界面上是**第 6 格**的活，不在这里半途做掉。
      (c) `extract_chapter_l1` 的**签名漂移**（L0-7）会让这条链第一次真跑先撞 `TypeError`；
          本轮用例用 `**kwargs` 的桩绕开并写明理由，**没有**把它钉成任何一种签名。
  - [ ] **3d · 账本落地**：`DeepSeekCall` 补列（别名、prompt/completion/cache_hit/cache_miss、作品名、幂等键）
    并进 alembic（**依赖 L0-5 迁移链**——它现在只靠 `create_all`），网关在 usage 帧之后写、写失败不许吞。
  - [ ] **3e · 配额闸门**：`plan → 额度`的单一产地、超额 429 且留痕（谁、哪部作品、烧了多少）。
    **需要一个产品决策**：每用户每周期的上限是多少、free/pro 分别多少、超了是停还是降级。
    机制可以先建、数值必须先定——这一格的判据推不出数字。
- [x] **第 4 格 · 本地侧断根**（2026-10-13 落地，比第 3 格先做——用户指令"避免双线开发、不做兼容"）：
  `resolve_wire_config` 的 desktop 分支**没有第二条路**：缺 `AINOVEL_GATEWAY_URL` /
  `AINOVEL_GATEWAY_TOKEN` 直接抛，**缺哪个点哪个**（一句笼统的"配置有误"会让人去查错的那个旋钮）。
  ↩︎ 记（3c-1，2026-10-14）：两半里的**第二半换了产地**——`AINOVEL_GATEWAY_TOKEN` 这个配置项被删除，
  凭据改由当次运行携带（请求头 → 中间件 → 执行段 → 出网点）。"缺了就抛、绝不退回厂商 key"这条判据
  一字未动，动的只是"缺的那个东西从哪儿来"；两半现在也**分开报**（缺地址改配置，缺凭据是没登录）。
  连同第 2 格那条 warning 一起删掉的还有它的两个附件：`gateway_entry_is_configured`
  （断根后零读者）、`desktop_provider_base_url` 里"入参没传就自己去读全局"的第二来源。
  ⚠️ **同族同批收掉的后门**：`app/tools/web/providers.py` 那条"环境变量没有就现场
  `dotenv_values` 读 `backend/.env`"的回退。危险不在它读到了什么，在于配置从此**有两个产地**
  （`settings` 在 import 时读同一个文件，两处各有各的时机与解析细节）；而发布包里根本没有
  `backend/.env`，那条 `parents[3]` 在冻结态指向包内目录——留着它，"分发包不许碰原始配置文件"
  就有一个随时能走通的例外。
  ➕ **顺手纠正一处耦合**（断根之后才暴露）：`get_context_length` / `get_max_output_tokens` /
  `get_pricing` 原先都过 `get_model_config`，于是"没配网关"会让桌面端**连窗口多大都答不出来**，
  崩溃点从"发请求"漂进 `message_compactor` 的预算算术里。拆出 `get_model_static`（静态事实不看角色）；
  `get_pricing` 的 `except Exception → {}` 一并去掉——那等于让一个拼错的模型名把**成本闸静默关掉**。
  封条：`test_app_roles.py` §D 两条（厂商凭据只两个读者 / 原始 `.env` 只一个读者，按 AST 认动作不认提及）
  + `test_gateway_inference.py` 的角色解析组重写。共 17 + 16 条，**变异 17/17 全杀**
  （新增 G12 退路复活、G13 两件套只查一个、G14 成本静默归零、G15 静态事实又走角色解析、
  G16 厂商凭据多一个读者、G17 `.env` 回退复活）。

  🔴 **一条施工次序被实测改写**：断根之后**开发机跑不通真模型调用**了。
  证据不是推论——`test_run_context.py::test_agent_node_uses_runtime_context` 一直没 stub Provider，
  它过去是**拿开发机的厂商 key 往厂商接口真发了一次请求**才变绿的（测试把机器状态当前提）；
  砍掉退路后它当场变红。已补 stub。
  要重新跑通得先做第 3 格：桌面端递的是用户凭据，而 `/inference` 现在挂 `Depends(get_current_user)`，
  `ENV=production` 下它只认 JWT ⇒ 桌面端递什么都 401，`gateway + ENV=development` 又拒起。
- [ ] **第 5 格 · 定价权威回服务端**：`amount` 不接受客户端提交（见 L0-6 第 4 条），`PLAN_PRICES` 成为唯一产地
- [ ] **第 6 格 · 断网行为定案**：本地作品 + 云端推理 ⇒ 断网就是不能写作。
  实测已证实打包产物本来就"不能写作"（`500 …API Key 未配置`），所以这一格要做的不是补救，
  是**把这句话写到界面上**：明确告诉作者"现在离线，模型不可用，本地稿子照常能写能看"。
  **不许留成静默降级**
  ↩︎ 记（3b，2026-10-14）：**这一格做完了一半**，而且是先要做的那一半——
  "哪个模型还能用"不可信时那一行话已经上了界面（`lib/modelCatalog.ts` 的 `notice` 按五档原因
  各说各的话，发送前还会把它顶出来一次，而不是发一个必然失败的请求）。
  ☐ 剩下的是**"发出去之后"那一半**：一轮跑到中途断流，作者现在看到的是转圈还是错误条、
  有没有"这一轮的稿子还在不在"，那与 3c-2 那条"后台正在补齐"的假话是同一族，仍未做。

**验收**：
- ☐ 一次真实会话在"打包产物 + 网关"下跑通；网关侧查得到"人、量、钱"三件事（第 3、4 格）
- ☑ **第 4 格（源码侧已断根）**：厂商凭据在**可达路径内只有一个读者**——`resolve_wire_config`
  所在的 `llm_config.py`，而 desktop 分支永不返回它（变异 G1/G12 各杀一次）。
  这条从"grep 分发包"升级成了封条（`test_app_roles.py::test_only_the_role_resolver_ever_touches_vendor_credentials`）：
  grep 一次性验的是当天的包，封条验的是此后每一个 commit。
  ☐ **剩下的那一半**：L0-4 的 CI 里对**实际构建产物**再跑一次同样的 grep——产物归产物管。
- ☑ **封条 A**：桌面端配上网关之后，解析出的 `api_key` **必须是用户凭据**，
  即便同一份配置里就躺着厂商 key（`resolve_wire_config` 的分支只此一处，构造期就断言）。
  变异 G1「偷偷改用厂商 key」被杀 ⇒ 决策①没有后门。
- ☑ **封条 B**：`gateway` 角色的路由面是**白名单**，测试把"实际挂载的集合"与"认领表展开的集合"
  对拍（两边都算红），另用一张合成认领表证明"非空时也成立"——L0-1 实测到发布包暴露 116 条路径，
  这条封条是防它第二次发生的便宜办法。反向也封：桌面端不许挂出自己的转发入口。
- ☑ 超长错误经网关后仍能被 `looks_like_context_overflow` / `context_overflow_error` 判出
  （状态码与正文逐字不变）；**流式与非流式两条分支各测一次**——它们各自决定一次状态码，
  只测一条时另一条可以随便吞（变异 G7 第一次就是这样活下来的，教训记在第 2 格那一段）。

### L0-3 ☐ 真实鉴权（网关的另一半）

**现状**：桌面形态下鉴权被整体短路，共享形态下覆盖面是空的。

- [ ] 关掉"存在即信任"总闸：[`deps.py:112-113`](../backend/app/api/deps.py)
  `if ENV == "development": return ensure_local_user(db)`，而桌面端两处硬编码 `ENV: 'dev'`
  （`backend-manager.js:60,80`，注释原话"本地模式（宽松鉴权）"）。
  要的是**一条能验云端签发 token 的真实路径**，而不是靠 `ENV` 字符串猜
- [ ] 桌面发布态不再传 `dev`（连带关掉 `/docs`、`diagnose=True` 的变量级异常日志、开发版 CORS）。
  **L0-1 已实测到后果**：发布包 `/docs` 200、`/redoc` 200、`/openapi.json` 200 且一次性公布
  **116 条路径**——因为 `settings.py:149-150` 把 `dev` 归一化成 `development`，
  `main.py:152-153` 那句"仅开发环境启用文档"在发布包里恒真。
  ⚠️ 只在 127.0.0.1 上监听是目前的减压来源，但**"只监听回环"不等于"只有本机来打"**：
  同一台机器上的任意进程都能拿到这 116 条路径 + 无鉴权的写入原语（与 L0-6 那三个入口叠加）
- [ ] 定义本地后端 → 网关的凭据链：谁持有会话凭据、过期与刷新怎么走。
  ⚠️ **与 L0-2 第 3 格的 3c 是同一条**（身份方案已定为"穿透既有登录态"，判据见那边）——
  两边各做一半就是两套凭据机制并存，这里不重复施工，只保留"过期与刷新怎么走"作为验收口径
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
  ➕ **2026-10-14 摸底：配额要读的"订阅"这条链目前整体空转**——
  `get_active_subscription` / `get_subscription_plans` / `PaymentRepository` 三个函数**零读者**，
  `payments.py` 那两个端点在 `frontend-electron` 里**一次都没被调用过**（全仓搜 `payment|subscription`
  只命中无关词）；`get_subscription_plans` 还是个无参静态价目表（不查 user）。
  ⇒ "plan → 额度"不是"接上就能用"：**先要有活着的付费路径，再谈按 plan 限额**。
  所以 3e 的真实前置是"生意链跑通"，而不是配额代码本身——这一条把 L0-6 与 L0-2 第 5 格绑在了一起。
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
- [ ] `SECRET_KEY` 默认值即生产密钥：`settings.py` 里 `SECRET_KEY` 兜底 `"dev-secret-key-123"`，
  缺 `.env` 时**静默用它签 JWT 而不报错**（`deploy-auth.sh:69-74` 会生成强随机密钥，
  所以风险主要在"手工起服务"与"忘记注入"这条路上）
  ⚠️ 这条与 3c 的⑤是**同一个根**：`HS256` 是对称算法，"能验签"与"能签发"是同一个密钥——
  所以只要想让客户端验签，就等于把签发权发给客户端。要分开，得换非对称算法（云端私钥签、分发包只带公钥）。
- [ ] **凭据已在版本库里**（当日实测确认）：`backend/app/.env.py:16` 的 `DATABASE_URL`
  含个人用户名与同名口令，`:19` 是默认 JWT 密钥；该文件的唯一用途是导入 `dynaconf`，
  而 `dynaconf` **不在依赖里**（`grep -c dynaconf pyproject.toml` = 0）⇒ 整个文件不可导入、零读者。
  **同批实测新增第二份**：`backend/app/.secrets.toml` 同样**已被 git 跟踪**（`git ls-files` 命中），
  文件自己第一行就写着"这个文件不应该提交到版本控制系统"，内含 `OPENAI_API_KEY` / `SECRET_KEY`；
  全仓 grep 无任何代码读它 ⇒ 也是零读者的死文件，但口令是真的。
  处置：删两个文件 + **改掉那两个口令**（git 历史里删不干净）+ 若计划开源需单独评估历史清理。
  放在 L0 不是因为难，是因为**泄露不可逆**。
  ✅ 半边已做：`tests/test_frozen_build_inputs.py` 加了一条"随包目录里不许出现点文件"的封条，
  并验过"顺手把整个 `app/` 随包"这条变异会被它杀掉——**发布包**不会再带上它，
  但**版本库**里那份仍需要人来处置。

**验收**：一条"超配额即 429 且网关留痕"的测试；上述三个入口在鉴权开启后返回 401/403；
`grep` 在版本库工作区内不再有凭据字面量。

### L0-7 ☐ 章节写入后 L1 索引永不刷新（L0-1 实测炸出，非打包特有）

**为什么排 L0**：分档判据的第 3 条——**静默错误**。作者写完一章，账本与图谱"看起来在跑"
（日志里只有一行 warning），而那一章永远进不了索引；下游一切"投影没跟上"的可见性机制
因此从来没被触发过。它不阻断启动，也不报错，正是本项目判据最反对的那种缺陷。

**证据**（冻结产物实测日志）：`POST /api/project/chapters/create` 之后 ——
`story_state.py:593` 打 `⚠️ L1 提取失败 chapter_no=2: UnifiedIndexExtractor.extract_chapter_l1()
got an unexpected keyword argument 'chapter_num'`，随后 `:618` 打 `⚠️ L1 不可用，本章未进入索引`。

**形状**：`story_state.py:586-591` 传的形参是 `chapter_num / chapter_id / chapter_title / content`，
而 `unified_index_extractor.py:237-243` 的签名是 `chapter_id / chapter_text / chapter_title / chapter_order`
⇒ **每次调用必然 TypeError**，被 `except Exception` 收成一行 warning。另外两个调用点
（`l1_tools.py:159`、`global_index_builder.py:272,303`）用的是正确签名 ⇒ 漂移只在这一条边上。

**为什么一直没人知道**：`tests/test_downstream_chapter_keys.py:100` 直接调 extractor（签名对得上），
`tests/test_understanding_scheduler.py:132` 把 `refresh_chapter_index` 整个 monkeypatch 掉了
⇒ **"章节写入 → 索引跟上"这条边从来没有一条测试走过**。
按本项目自己的判据，没有测试走过的链就等于没有那条链——这里是字面意义上的成立。

- [ ] 修签名（`chapter_text=` / `chapter_order=`），并给这条边补一条**真调 extractor** 的测试
  （stub 掉 LLM 客户端即可，不许 stub `refresh_chapter_index` 自己）
- [ ] 把"失败退化成 warning"这一类收口：投影没跟上必须是**看得见**的（`computed_from_chapters`
  缺章已经是正确机制），所以这里要么让它可见，要么别声称自己在刷新
- [ ] 排查同形问题：其余 `except Exception` + warning 的调用点里，还有没有"必然抛"的边
  （L0-1 的教训是：**必然抛**和**偶尔抛**在日志里长得一模一样）

**验收**：写一章之后该章的 L1 真的存在；把 extractor 的签名改错会让测试变红。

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
但它下面缺整整一层——L0 七项里只关掉了一项（L0-1），且那一项关掉的代价是**新登记了一项**。

**按"可以开始攒上线所需的数据"**：**L0-1 已实测完**（2026-10-13）。它的读数值得单独抄一遍：
产物原先**一执行就崩**（passlib handler 没进包）、修到能起来之后**是个空壳**（0 个工具、0 个 prompt、
没有词表），四条缺陷在 1330 条全绿测试下**一条都照不出来**。
这正是把 L0-1 排第一的理由，也是"没有测试走过的链，就等于没有那条链"（§6.5 T3）的字面兑现——
而 L0-7 是同一把尺子量出来的第二条：**实测跑了一次建章，才发现索引那条边必然抛**。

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
| **已跑过冻结产物实测**（本文最硬的一档，2026-10-13） | L0-1 实测记录里的每一条读数：启动耗时与 `/health`、27 个工具注册、`/docs` `/redoc` `/openapi.json` 全 200 与 116 条路径、`deepseek-v4-flash 的 API Key 未配置` 这条 500、建作品/建章后盘上落的文件、`story_state` 那两行 warning（⇒ L0-7），以及四条打包链缺陷的原始异常文本 | 直接 `backend/dist/novelai-backend/novelai-backend` 起进程 + curl，非推演 |
| **已逐条读码复核**（可直接据此动工） | 第〇节四条决策的后果清单、L0 各项引用的行号，以及：模型调用出口唯一（`llm/factory.py:50`，8 个调用点、1 处构造 vendor client）/ 零调用方 / 零 importer / 无图标文件 / 无 `electron-updater` / 无限流 / `request.state.user` 无赋值点 / `.env.py` 凭据在库 / `.secrets.toml` 凭据在库（L0-1 当日新增）/ `uv.lock` 未跟踪 / 8 个迁移已跟踪 / `DEEPSEEK_API_KEY` 唯一来源 | 读码 + grep + `git ls-files` 实测 |
| **代码推论，未实测** | ① 从 Finder 双击裸产物会开一个 Terminal 窗口（`console=True` 的后果；正常交付路径碰不到）；② 装到一台**干净机器**上的表现（本机有 `.venv`、有 `backend/.env`，二者都可能兜住本会暴露的问题）；③ Electron 全量包（`scripts/build-electron.sh`）与 Agent WS 主链——L0-1 只验到后端产物 + REST 层 | 保持"推论"身份，不当事实用 |
| **三路调研给出、我未逐条复核** | 端点鉴权覆盖面计数（135 端点中 46 个业务端点裸奔、8 个文件里 `current_user` 是死变量）、支付 provider 横跨两套 SDK 的方法形状、`WeChatPay` 默认兜底成 `WeChatPayMock`、`is_admin` 无任何置位路径（⇒ 系统产生不出管理员）、`audit` 三处死锁中的正则失配那条、社区与内容上云通道的排查结论 | **动工到相关项时先复核再改** |
| **已更正的事实错误** | ① 上一轮口头汇报说"迁移文件与 `build_backend.spec` 不在版本库里"——**错了**，两者均已跟踪（先于忽略规则入库）；真实风险是忽略规则会吃掉**今后**新增的迁移。② "审计已挂中间件"的表述掩盖了它零产出。③ 本文 v1.0 把 L0-1 的验收写成"不产出代码"——实测第一天就改了四处代码；正确的形状是"**L0-1 是唯一能给 L0-2～L0-7 定性的项，所以它有权要求动代码**"，已按实测改写 | ①② 同形：**引用了一个看起来存在的机制，而没有去读它的消费者**（§6.11 起反复清理的那一类）；③ 是**预判不足**：把"测量"写成了不产代码的项，而测量本身就是为了动工 |
