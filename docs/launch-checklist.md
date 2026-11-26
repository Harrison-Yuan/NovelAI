# 上线待办（Launch Checklist）

> **这份文档回答另一个问题**。[creation-scenarios.md](./creation-scenarios.md) 排的是
> **"这套系统对作者有没有用"**（七条根因、施工顺序 1–10）；本文排的是
> **"这台机器能不能作为一门生意开起来"**。两件事的判据不同，完成度也不同——
> 前者大体完成，后者接近零。**不要用前者的完成度推断后者**（这是本文存在的主要理由）。

**版本**：v6.2 / 2026-11-13（v1.1–v1.4 落在 10-13，v1.5–v3.1 落在 10-14，v3.2–v3.5 落在 10-15，
v3.6–v3.8 落在 10-16，v3.9 落在 10-19，v4.0–v4.4 落在 10-20，v4.5–v4.13 落在 10-21，
v5.0–v5.9 落在 10-22（同一自然日内的连续轮次），v6.0 落在 10-23，v6.1–v6.2 落在 11-13。
日期以 commit 上的为准：`ca6c40547`(v4.4)=10-20 17:47，`ec3e90089`(v4.5)=10-21 09:33 ⇒ 已过零点）。
⚠️ **头部之后正文里已有四处 `2026-11-03` 的就地批注，而头部没跟着升版**：L0-8 那条
 「刀 3 岔路 ① 已被作者推翻」的订正块（大纲本体那一口，N48 / v2.35）、同一块之后加的
 画布那一刀订正块（N50 / v2.37）、那块里**同日续写的弹窗改口注 + 组件化与独立窗口两块订正**
 （N51 / v2.38 → N52 / v2.39 → N53 / v2.40 —— ⚠️ 其中点名的 `OutlineCanvasDialog.tsx` 与
 `canvas/viewStorage.ts` **都已删除**，那是历史读数不是现在的产地）、
 以及 L0-2 那条「同族又多一条写路」的现跑注 ——
 这正是 [data-sources.md](./data-sources.md) 头部自己批过的病（"一份规范的头部与自己的正文对不上账"）。
 这里**声明而不静默**：那几处都带日期与 N 账编号，读正文时按块上的日期为准；
 版本号等下一次成口施工再一并抬，不在本口顺手改（改了就要重排全文版本叙事）。
 ⚠️ **v6.1 只把头部那一行抬了，上面这条债没有因此还掉**：那四处 `2026-11-03` 就地批注仍在原块里，
 全文版本叙事（v5.x 段里那些没跟着改口的句子）也照旧——抬头部只到"多加一行日期"这一格，
 重排叙事是另一件事，别把"版本行到 v6.1"读成"头部与正文已经对上账"。
所有结论来自当日的三路只读调研 + 逐条读码复核，附文件与行号。
标注「推论」的地方是代码读出来但未实测的判断，不当事实用。

**v6.2 的变化**：作者选了 Windows 那条出路的形状（**mirror 到 GitHub，照 HGhub 的 job 写**）。这条路的第一步不是写 yml，
是回答"**这棵树里有什么**"——因为推仓这个动作的不可逆程度比打不出包高。用 git 自己的口径量了一遍整份 index
（`git ls-files | git check-ignore --no-index --stdin`），抓出两份"**规则说该挡、库里却躺着**"的文件。

· `backend/app/.secrets.toml`：1135 字节，念出键名与长度（不念值）是 `SECRET_KEY(44位)`、`SMTP_PASSWORD(21位)`、
  `DEEPSEEK_API_KEY(23位)`、`ALIPAY_APP_PRIVATE_KEY` / `WECHAT_APIV3_KEY` 等 **15 项**；文件第一行自己写着
  "这个文件不应该提交到版本控制系统"；而 `app/` 里**没有任何代码读它**（真配置只有一个产地：
  `core/settings.py` 在 import 时读 `backend/.env`，读的是 `AINOVEL_*` 前缀的名字——**连键名都对不上**）。
  ⇒ 它既不是"开发必需"也不是"历史包袱"：一具还带着钥匙的尸体。
· `backend/build_backend.spec`：**打包链的输入**（`pyinstaller build_backend.spec`）被
  `backend/.gitignore:18` 那条 `*.spec` 命中。它不是凭据，是"模板规则吃掉源码"那一族——
  与 v4.1 那两条（`lib/` 吃掉 `src/lib/utils.ts`、`build/` 吃掉图标）同根，只是这次吃掉的是发布链自己依赖的文件。
  它今天照常工作，**只因为它是被跟踪的**（git 不对已跟踪文件应用忽略规则）；下一个人重加它（改名、
  拆第二个 spec、在另一台机器上补一份）会撞上一句一声不响的"这个文件不存在"。

**这一格为什么能"一直没被管"**：不是因为没人想到，是因为**两句注释互相指对方**——
`ignored_source_gaps` 的 docstring 写着"已跟踪的那一半归 L0-6 处置，已有 `test_model_key_leak.py` 钉着"，
而实测那一头只查 `backend/.env`（确实没被跟踪）与 `*model_config.json`（零命中），**根本不看这份**。
⇒ 一条律的两半各自被声明由对方覆盖。本仓罚过无数次"两个家抢同一件事"，这次是它的反向形状：**不是重复，是缝**。
两处假话都就地改了（`test_release_gate.py` 与 `test_model_key_leak.py` 的 docstring），没有另立一份规范。

处置（三件，各有一条判据）：
① `git rm --cached backend/app/.secrets.toml`（**盘上文件不删**，本地开发照常读；根 `.gitignore:295` 那条本来就在）；
② `backend/.gitignore` 给 `build_backend.spec` 加**反选** `!build_backend.spec`——形状照本仓已有的正确写法
   `frontend-web/.gitignore:33`（那里注释写着"不含密钥，提交以支持生产构建"，是同一条律的对口例子）；
③ 新判据 `tracked_but_ignored_paths` + `tracked_ignore_gaps` 挂进门禁（第十一步之后，与"被吃掉的源码"成对）：
   对**整份 index** 核一次，红 ⇒ 一个包都不产出、也不该推给任何远端。

判据：`test_release_gate.py` **V 组 8 条**。三条口径是实测出来钉死的，各有一条专门判据：
· **`--no-index`**：不带它时 git 对已跟踪文件一声不响 ⇒ 判据**恒绿**而绿的东西恰是它存在的理由（专门一条把两种问法并排跑）；
· **`!` 反选不算命中**：`--verbose` 对被反选回来的文件**也**输出一行，不滤就会把 `frontend-web/.env.production`
  那种正当例外念成违规——误报三次之后人关掉的是整条判据。所以判定**只认 git 的权威输出**（不带 `--verbose` 那次），
  规则串只用来念给人听；
· **豁免不许成口袋**：`.secrets.toml` 免，同一目录里被 `lib/` 吃掉的 `.py` 不免（一条 fixture 同时验正反）。
外加一条"两条判据不许重叠也不许留缝"（同一 fixture 里两种形状各归一头）与一条 `main` 接线（红 ⇒ 1；摘出跟踪后 ⇒ 0）。

⚠️ 顺手抓到的一处**我自己写的假口径**：`tracked_but_ignored_paths` 第一版按 `-z --verbose` 的输出
解析"`规则串`\t`路径`"，实测 git 在 `-z` 下是把四个字段各用一个 NUL 分开，形状完全不同 ⇒ 那次解析恒空。
按冒号切规则串在 Windows 上还会被全局忽略文件的盘符路径切错。现在是"两次调用、各取所需"，注释把这条写在了判据本体上。

**没做（登记，不是遗漏）**：
· **口令轮换仍然欠**：摘出跟踪只让它从此不再被推走，**已经在库里的这一份和 1199 个 commit 的历史都留着它**。
  git 历史里删不干净这件事本条早写过；要真闭合得改那几把 key（尤其 `SECRET_KEY` 与 `SMTP_PASSWORD`），
  那是用户自己在服务商后台的动作，我不能代做。今天 gitee 那份实测私有（未登录取到 403），所以现状是"在一个私有远端里"，
  而不是"公开了"——这正是**不能顺手建一个 public 仓**的理由。
· **mirror 当时还没发生**：`gh` 装了（2.103.3）但**未登录**；SSH 到 github.com 认证为 `Harrison-Yuan`（与 SuperHG 同账号）。
  **这一口没有动任何远端**。（下半口：作者建好了仓，脚本写好并 **dry-run 走通**，真推仍欠一次点头。）
· Windows 那一侧的四处平台形状（门禁/打包脚本硬编码 mac 布局、`npx` 在 Windows 上找不着、`_pick_python`
  找不到 venv 时静默退回 `sys.executable`）与 `.github/workflows/*.yml` 当时**都还没写**，排在下一口
  ⇒ 即下面的**下半口**，四处已全部修掉、yml 已写、封条在 W 组。

**验证**：`test_release_gate.py` 全文件 **127 条绿**（既有 119 + V 组 8），
后端全量 **2407 passed**；ruff 对本次三个文件 0 条；`release_gate --lint-only` 台账 **171 不变**。
两条打脸判据在真树上**当场都绿**（①②修完之后）。

四次变异（每一发都重跑过最终代码，不是设计时想象的数字）：

| 变异 | 结果 |
|---|---|
| 摘掉判定那一次调用的 `--no-index` | **6 红，全部落在 V 组**：主判据、反选那条、口径封条（它自己念出「判据必须用后者那一种问法」）、两条判据互补那条、口径边界那条、`main` 接线 ⇒ **不加这个旗标，判据恒绿而绿的东西恰是它存在的理由** |
| 把 `--verbose` 的输出当命中清单（正反面并集） | **4 红**：`test_a_negated_rule_is_not_a_hit`（把 `!.env.production` 念成违规）、真树那条（`*.spec` 又被算进去）、以及两条 `main`——误报会连带把"门禁必须能绿"拖红 |
| 摘掉凭据豁免（`is_credential_shaped`） | **5 红**，其中一条是**既有**判据 `test_no_source_file_is_eaten_by_gitignore_right_now` ⇒ 我预判的那个碰撞是真的：不写豁免，摘出跟踪的下一步就会红在"别人 clone 出来就缺这个文件"这句**假话**上 |
| `main` 里把那一步短路掉 | **恰好 1 红**：`test_main_refuses_a_tracked_credential_file` 的 `assert 0 == 1`——又是"假成功"那个形状 |

**v6.2 的下半口（同一版本内，作者两次「继续」）**：Windows 那四处平台形状修完、`.github/workflows/build-windows.yml`
与 `scripts/mirror_to_github.sh` 写好、镜像 **dry-run 走通**（真推仍等作者点头）。这一口长出的东西里有一条新律和一处
我自己的判据盲区，都记在下面。

· **bash 的"吞字"这一族**（本口新发现，判据 `_SHELL_SWALLOW_RE`）：`$name` 紧跟**任何非 ASCII 字符**时，那个字符会被
  吃进变量名。本仓脚本的说明文字全是中文，于是 `echo "产物目录: $out（本次）"` 念出来是 `产物目录: `——
  找的是名为 `x（` 的变量，而脚本**没开 `set -u`**，所以既不崩也不报错。实测全仓 **10 处**
  （`build-electron.sh` 3、`deploy-auth.sh` 5、其余 2），其中一条正好落在 P 组"产物要有产地"自己念出来的那行上：
  报告里那一格空白看起来完全正常。修法只有一个：写成 `${name}`。
  ⚠️ 判据正则必须带**两个捕获组**：把整段匹配当变量名，念出来的"修法"是 `${x（}` 这种根本不存在的写法
  （变异实测 1 红，红的正是这条 fixture）。
  ⚠️ **这一族是判据自己现眼的地方**：`shell_variable_swallow_gaps` 第一版只扫**已跟踪**的 `*.sh`，
  而带着这个 bug 的恰好是刚写完、还没 `git add` 的 `mirror_to_github.sh` ——它带着自己的 bug 跑了两轮，判据一声不响。
  ⇒ 扫描面改成 `git ls-files --cached --others --exclude-standard`（也就是**镜像与打包真正交出去的那份清单**，同一个产地），
  并专门加一条判据把"清单比 HEAD 的树大"这件事钉成显式事实（不是当成 bug 抹平）。
· **平台形状四处**（v6.2 上半登记的那份清单，本轮逐条修）：`venv_python()`（win32 → `.venv/Scripts/python.exe`）、
  `tool_command()`（win32 → `uv.cmd` / `npm.cmd`…，这是"npm 系工具在 Windows 上是 .cmd 垫片"那一族）、
  `build-electron.sh` 顶部按 `uname -s` 的 `HOST_OS` / `VENV_PYTHON` / `BACKEND_BINARY_NAME` / `BACKEND_DIST` 四元组
  （**名字的唯一产地**，后端二进制在 Windows 上叫 `novelai-backend.exe`，而 `backend-manager.js:172-181` 就找这个名）、
  `_pick_python()` **不再退回 `sys.executable`**——venv 不在就当场红，并把这台机器真正会去找的那个路径念出来。
  最后这一处原先是**静默**的：找不到 venv 时沿用当前解释器照样跑完、照样绿，而它对着的是作者那条"Python 只从 .venv 起"。
  ⚠️ 改形之后**既有判据跟着改形**（不是判据坏了）：`_gate_checks_table` 的 AST 提取要**摊平** `tool_command("uv") + [...]`
  这种拼接，且把 `tool_command('uv')` 保留成**表达式串**而不是念成 `uv`（念成 `uv` 等于把"这一格经过 tool_command"
  那半条封条自己吃掉）；`build-electron.sh` 那两行调用也用同样的办法跟着变量回它**在同一份文件里的产地**核。
  未改形前实测 7 红（其中 4 条是 `'BinOp' object has no attribute 'elts'`——判据读不到新形状的直接形状）。
· **门禁第十二步之后加第十三步：交付通路形状**（`shell_variable_swallow_gaps` + `windows_workflow_gaps`）。
  这一条不判"有没有 workflow"（那属"没人走的通路等于没有"那一族），它只判三种**看起来照样能出包**的假路：
  非 Windows runner 上请求 `--win`、用 wine/mono 顶替那台机器、Windows job 绕开 `scripts/build-electron.sh` 另拼一套。
  ⚠️ 两条口径是撞出来的：**yml 切段只在 `runs-on:` 处切**（按"以冒号结尾的行"切会被 `jobs:` / `steps:` / `with:`
  这些中间键打死，报出一个**根本不存在的 job**，变异实测 5 红）；**注释行不进判据**（本仓的 yml 必须能在文件里解释
  "为什么不用 wine"，把说明文字当命令扫，判据就会红在它自己写的道理上——那种红的下场是道理被删掉）。
· `.github/workflows/build-windows.yml`：`runs-on: windows-latest`，setup-uv / setup-node(pnpm) / `uv sync --locked` /
  `pnpm install --frozen-lockfile`，打包**只有一句 `bash scripts/build-electron.sh`**（不在 yml 里另拼一套 = 两个家），
  收产物那段找不到 `*.exe` 就 `::error::` + exit 1，`upload-artifact` 带 `if-no-files-found: error`。
  ⚠️ 诚实边界：**这条通路今天没有被验证过**——本机是 mac，`gh` 未登录，连 runner 的日志都读不到。
  本口能验的只有 yml 的形状（W 组），真产物要等 Windows runner 真跑完那一次。
· `scripts/mirror_to_github.sh`：默认 **dry-run**，`--push` 才推（把一个仓交给另一个云是不可逆动作）；
  `--remote` 必填，**不许有默认远端**；内容清单来自 git，不自带第二套 `--exclude`；顺序是**先造 commit 再预检**，
  预检对象是**将要推出去的那棵树**（对本仓 index 核等于没核——"摘出跟踪"恰恰只改了 index），且**空清单不算通过**。
  ⚠️ 本口撞出的新一条：搬运取的是**工作区**（`rsync ./`），既不是 `git archive HEAD` 也不是 index 快照。
  当时实测 **24 个文件已改未 commit + 12 个未跟踪的新文件**会一并推出去，而 HEAD 是 `9b1f28314`。
  ⇒ 只写「单 commit 镜像：源仓 9b1f283」的那颗 commit **是假的**（照着它 checkout 拿不到构建用的那棵树），
  所以脚本必须数出这两个差、把它们**写进 commit 说明**（镜像没有历史，那句话是它唯一的出处）。
  这也是 v3.3 那笔老债（"产物对应哪个 commit，今天没有任何地方写着"）在镜像这一侧的现在式。
  真推之前作者选了"先把这两笔差补成 commit 再推"，所以推出去的那棵树与源仓 HEAD 逐字节相同；
  **判据留下的意义不变**：下一次有人带着脏工作区推，它必须把差念出来，而不是假装等于 HEAD。

判据：新增 `backend/tests/test_windows_delivery.py` **W 组 15 条**（吞字正反、真树全清 + 扫描面、win32 换读数、
缺 venv 当场红、yml 三种假路各一条、注释不是违规、中间键不造幻影 job、镜像预检、镜像清单是 HEAD 的超集、
commit 说明带源 HEAD 与两处差、**推完回读远端 ref**）。

**镜像已经推出去了（本口的最后一步，作者点头之后）**：`git@github.com:Harrison-Yuan/NovelAI` 的
`refs/heads/main = 96ce6f4d5`，那颗单 commit 的说明写着「源仓 fd2bc9c57」，而推之前工作区是干净的
（先补了两个 commit：`2618e67cf` 矛盾面板那一刀、`43cfe7371` 交付通路这一口），
所以这次镜像与源仓 HEAD **逐字节相同**——脚本自己念出来的那句「🧼 可以直接对上」。
⚠️ **第一次 `--push` 是失败的**：`Read from remote host ssh.github.com: Connection reset by peer`
+ `send-pack: unexpected disconnect`，`ls-remote` 回读确认远端**一个 ref 都没有**。
而当时我的调用写成 `... --push 2>&1 | tail -20` —— **管道把 shell 看到的退出码换成了 `tail` 的 0**，
一次彻底失败在终端上长得和成功一模一样。⇒ 本仓那条「退出码 0 不等于真落了文件」第三次兑现，
对象换成了远端：脚本现在自己核（记下刚造的那颗 → 推 → `git ls-remote` 回读 `refs/heads/main` → 对不上 exit 1），
另加 `ServerAliveInterval` 让长连接别被中途掐；第二次就是这么推成功的。
⚠️ **这一句写于推 `main` 之后、打 tag 之前**：当时 workflow 还没有被触发过，它只认
`workflow_dispatch` 与 `v*` tag。已经补上 Release 那一步并**打了 `v1.0.0`**（见下面"扳机已经扣下去了"那一段）；
这条通路的"绿"到今天为止仍然只能由作者那边确认——本机 `gh` 未登录，我读不到 runner 的日志。

本口这几发变异（对最终代码重跑；不写条数）：

| 变异 | 结果 |
|---|---|
| 吞字正则把整段匹配当变量名（摘掉两个捕获组的用意） | **1 红**：`test_the_shell_swallow_check_fires_on_the_real_shape`——它念出的"修法"是 `${x（}` 这种不存在的写法 |
| 吞字判据不跳注释行 | **1 红**（同一条 fixture 的 `comment.sh` 那一半）。⚠️ 真树那一条**没红**：今天本仓的 `.sh` 注释里恰好没有 `$name（` 这种写法 ⇒ 这一半只在 fixture 里活着 |
| yml 切段退回"以冒号结尾的行" | **5 红**：幻影 job 那条、真 yml 三条读数、以及两条走 `main` 的（门禁红 ⇒ 退出码 1）⇒ 判据一旦报出不存在的东西，连带把"门禁必须能绿"拖红 |
| `windows_workflow_gaps` 不跳注释行 | **第一次跑：0 红**——判据的洞。原因是我那条 fixture 把 `--win` 那句注释写在 `runs-on:` **之前**，而切段以 `runs-on:` 为界 ⇒ 那一行根本不在任何段里，等于没测。⇒ 已把注释挪进段内重跑，现在是 **1 红** |
| 把「未跟踪而一并推出的 N 个文件」从 commit 说明里摘掉 | **1 红**：`test_the_mirror_commit_message_states_how_far_the_tree_is_from_head`（它先撞在"算完没念给任何人"那一半上）|

**验证**（下半口之后）：`test_release_gate.py` 仍 **127 条绿**（改形 6 条，未增减条数），`test_windows_delivery.py` **15 条绿**，
后端全量 **2422 passed**；ruff 对本次文件 0 条（新文件里清掉 3 条未用 import）；`release_gate --lint-only` 台账 **171 不变**；
`frontend-electron` 310 条纯函数测试绿 + 两个前端的 `build` 都出得了产物（提交前跑的那一条门禁命令）。

**v6.2 的最后一口（作者问「GitHub 上怎么没看到打包成功的 release」之后）**：那句问话里其实叠着**两个不同的事实**，
分开答才有意义——把它们混成"CI 失败了"就是又一次凭症状下结论。

· **① 从未触发**（实测读数：远端只有 `refs/heads/main` 一个 ref，`git tag` 本地也是空的）。
  这个 workflow 只认两种扳机：手动 `workflow_dispatch` 与 **`v*` tag**。推 `main` 不是扳机。
  ⇒ 所以今天 Actions 里既没有红的也没有绿的，是**空的**。
· **② 就算跑绿也不会出现在 Releases**：那一版 yml 的收尾只有 `upload-artifact`（带时效的 zip），
  **没有任何建 Release 的步骤**。HGhub 的 Release 是另一条 `release.yml` 在做的事，
  我照抄的是它的 **Windows job 形状**，没抄它的发布形状——而我说"通路建好了"的时候，
  没有说清"通路建好"与"你在 Releases 里能看到东西"是两句话。这条是我的边界没交代，不是配置坏了。

作者定形：**跑一次 + 把 Release 补上**（一次 tag 触发同时验两件事，省一半 Windows 分钟）。动手之前先静态读，
读出**一条会让这次跑必红的缺步**：`build-electron.sh` 第一件事是门禁，而门禁检查表里有**两条**前端构建
（桌面端与官网各一条 `pnpm run build`），yml 却只装了桌面端那份依赖 ⇒ runner 会在"官网产物构建"撞
`node_modules` 不存在 ⇒ 门禁红 ⇒ 一个安装包都不产出，**而红的原因是 CI 少一行安装，不是代码坏了**。
⇒ 补 `frontend-web` 的 `pnpm install --frozen-lockfile`，并把它加进 pnpm 的 `cache-dependency-path`；
判据不写死目录名：它从 `gate_test_suites` 的表里读出"要在哪些前端目录跑命令"，再问 yml 装没装那些目录。

这一口新登记的东西：
· **Release 那一步的四个形状**（`test_the_release_step_only_fires_on_a_tag_and_says_it_is_unsigned`）：
  只在 tag 上跑（手动 dispatch 是"看看红不红"，每次点都挂出一个带版本号的对外 release 等于把验证说成发布）/
  必须有 `permissions: contents: write`（默认 GITHUB_TOKEN 只读 ⇒ 那一步只会 403，而前面每步都绿，
  看起来像"打包成功、发布失败"）/ 正文必须写**未签名**（这台 runner 上没有代码签名证书，
  产物必然撞 SmartScreen；不写这句，release 页面本身就是"下载即可用"那句假话——
  与 mac 侧 `spctl -a` 判死是**同一条债的两个方向**）/ 版本号只有一个产地（标题里的号取自 tag 名，
  tag 名取自 `package.json` 的 `version`，与产物名里那个号同源）。
· **`--release` 模式**：tag 名从 `VERSION_SOURCE` 读，**拒绝脏树**——tag 说的比分支 push 硬一级
  （"这一棵树就是 v1.0.0"），带着未提交改动打 tag，别人按 tag checkout 到的是另一棵树，
  而产物名里写的还是这个号 ⇒ v3.3 那笔"包对应哪次 commit"的债换个远端重签一张。tag 推完也回读远端。
· **吞字判据的射程扩到 workflow**：yml 里的 `run:` 跑的是真 bash（`shell: bash`），同一个坑一字不差照用；
  `${{ }}` 那种 GitHub 表达式不会被命中（`$` 后面是 `{`）。反面一起钉：改成 `run: >-` 之类**切不出正文**
  不算通过。另加一条本机唯一能执行的 yml 判据：那两段 inline bash 必须过 `bash -n`。
· **一条我今天无法证伪、因此换成可观察的形状**：`build.win.target = ["nsis", "portable"]` 两个目标，
  而 `build.artifactName` 是**一个全局模板** `AINovelEditor-${version}-${arch}.${ext}` ⇒ 两个 target
  有可能落到**同一个文件名**上，后写的把前写的覆盖掉。读了 electron-builder 的取名代码
  （`NsisTarget.installerFilenamePattern`：默认模板里 `portable` 才带 "Setup "）却没有决定性结论，
  而本机是 mac、产不出这两个文件 ⇒ **不猜**：收产物那一步改成按 `win.target.length` 做**数量对账**，
  少一个就红并把怀疑的形状念出来。与 P 组那条同族（`dmg` 在 target 里躺了 11 个月那次）。
· **`mirror_to_github.sh` 里也修掉一处 mac 写死**：`PY=...backend/.venv/bin/python` → 按 `uname -s` 分支。
  这一处原先的症状不是崩，是那句**假话**：Windows 上真正该找的是 `Scripts/python.exe`，
  而报出来的会是"缺 backend/.venv，先去跑 uv sync"——照着做的人白跑一趟。

**验证**（最后一口之后）：`test_windows_delivery.py` **21 条**、`test_release_gate.py` **127 条**（合计 148 绿）、
后端全量 **2428 passed**、ruff 0 条、台账 **171 不变**。⚠️ 新加的"扫描面不许为空"那条把既有夹具照出了一处形：
`_git_repo_with_source_roots` 那棵假树里**一个 `.sh` 也没有** ⇒ `main` 的第十三步红在它上面
（红得对：看不见东西不等于没问题），已给假树补一个干净脚本，判据口径没动。

**扳机已经扣下去了（这一口最后的读数）**：`v1.0.0` 打在源仓 `2ea1d5bc5` 并推到 gitee（回读一致），
同一个号推到 GitHub 镜像 ⇒ 镜像 `refs/heads/main` 与 `refs/tags/v1.0.0` 都 = `73e2c47`（那颗 commit 的
说明写着源仓 `2ea1d5bc5`），Actions 应被这次 tag 触发。**红绿我今天读不到**（`gh` 未登录、私有仓的
匿名 API 是 404），所以这一段留的是"下一次谁来读、读到什么算哪一种病"：

| 红在哪一步 | 那是什么病 |
|---|---|
| 官网产物构建 | 我这一口补的 `frontend-web` 安装没生效（yml 形状问题，不是代码问题） |
| 后端测试全套 | Windows 上撞出 mac-only 的测试/路径 ⇒ **一笔新债**，且是本口无法在本机预防的那一类 |
| 收产物（数量对账） | `nsis` 与 `portable` 共用一个 artifactName 互相覆盖那个假设成立 ⇒ 修法是给 `build.nsis.artifactName` 单独一个模板，**不是把 target 删到一个** |
| 建 Release（403） | `permissions: contents: write` 没生效 / Actions 未启用 |
| 全绿 | Releases 页应出现 **两个** `.exe`（Setup 与 portable），正文第一句是"未签名、未公证" |

⚠️ 无论哪一种，**"通路存在"到"通路跑过"之间今天仍然只多了一次触发**：产物能不能装、装得上以后后端起不起得来，
都要等有人真的在 Windows 上双击一次才算。

**v6.3 的这一口（作者总体要求：桌面打包用最佳实践、方便 GitHub 自动打包 release、用户直接下载使用）**：
把"打完包"改成"打完包就有一条对外可用的 Release"，逐条对上"下载即用"这句，撞出的读数分四族。

① **自动 release 是形状问题，不是运气问题**。`build-windows.yml` 里只有一个 `upload-artifact`，
那是"给维护者下载的临时件"（默认 90 天过期、要登录才看得懂），不是 Release。
新形状：一条 `release.yml`（windows + macos 两个 build job + 一个正文 job），`build-windows.yml` **已撤**——
两条都监听 `v*` ⇒ 打一次 tag 起两份构建，两份 `publish` 抢同一个 Release，**后写的覆盖前写的而它不红**。
门禁长出第十三步的第二格（`release_tag_trigger_gaps`）钉这件事，判据本体三种形状各撞一次
（两条 v* 红／一条都没有红／一条正好绿），外加一格"今天真仓的读数"。

② **Release 交给 electron-builder 的 `publish`，不由 CI 手拼**（这一条**改掉了我上一口给作者的建议**）。
`latest.yml`/`latest-mac.yml` 里写着文件名与 sha512，那才是 electron-updater 认的东西；
`gh release create` 手传产物 = 在第二个地方重新决定"这一发对外叫什么"，症状是"检测到新版本、下载失败"。
CI 只补 `publish` 不会写的正文：签名读数、校验和、源仓出处。⇒ 判据直接钉"**不许出现 `gh release create`**"。
⚠️ 而这一格第一次跑就红在**它自己写的道理**上（文件头注释里必须出现 `gh release create` 才能解释为什么不用它）
⇒ 判据改成只看去掉注释之后的可执行部分。这条律本口一共兑现了**三次**（yml 注释、`updater.js` 注释、`ci-preflight.sh` 注释）。

③ **"用户直接下载"与"自动更新"是同一件事的两面，而它们要的是公开仓**：匿名下载私有仓的 Release 资产 = **404**。
这条与"不许建 public 仓"（凭据还在历史里）正面相撞，摊开给作者决策 ⇒ **另开纯产物公开仓**
`Harrison-Yuan/NovelAI-releases`（无源码无历史），源码镜像仓继续私有。登记表在 L0-4 那一格。
⚠️ 这里有一条**本机判不了的债**要写明白：镜像仓地址是 `--remote` 传进去的、**不在仓里**
（`mirror_to_github.sh:31` 实测 `REMOTE_URL=""`）⇒ 没有任何产地能与 `build.publish` 对账。
真正兜住"发布面写成构建仓"的只有 runner 上 `ci-preflight.sh` 那一步（它手里有 `GITHUB_REPOSITORY`）。
变异检验（把那行对账换成 `if false`）实测**当场红**，所以这条不是虚设——但红的位置在 CI 第一格，不在本机。

④ **本项目特有的那个坑：包内那个后端二进制没人签**。`extraResources` 把整个 PyInstaller 目录塞进包，
而 electron-builder 只签它认识的文件 ⇒ `novelai-backend.exe` 从未被签过；macOS 的公证要求包内**每个**二进制都有签名，
漏一个整包被拒。⇒ `sign_backend_binary()` 显式签它，并把"签了/没签"**写成读数** `dist-electron/SIGNING.json`，
Release 正文的措辞由这份读数决定。配了证书却签不上 ⇒ 红；没证书 ⇒ 降级但明说（不许把沉默当通过）。
⚠️ `Set-AuthenticodeSignature` 是**返回状态而不抛错**（`NotSigned`/`HashMismatch` 照样返回），第一版只判"cmdlet 没抛"就漏了。

**顺带修掉的两个"看起来正常"**：
· 产物名的**全局** `artifactName` 删掉，改成每个 target 一段——它让 `nsis` 与 `portable` 可能落到同一个文件名上；
  对账逻辑也从"手抄扩展名白名单"换成"按 `build.<平台>.target` 现算期望清单 + 数量与扩展名两条各判"，
  并且**真跑那段 bash** 撞四种读数（少一个红／两个同种红／认不出的 target 宁可崩／过了才落 `ARTIFACTS.txt`）。
· `backend-manager.js` 的 `stopAndWait()`：监听器原先挂在 `stop()` **之前**，而 `stop()` 里那句
  `removeAllListeners()`（为防 EPIPE 加的）会把先挂的 exit 监听吃掉 ⇒ `exited` 永不 resolve ⇒
  **每次**都走超时 ⇒ 自动更新永远停在"后端没退出，所以我不装"，看起来像网络问题。
  这一格是**挂上判据当天靠真 node 跑出来的**（假子进程 + 真 Promise + 真超时，四种读数），
  把两行换回去，`exits` 那一发立刻从 `stopped: true` 变 `false` —— 变异实测。

**本机实跑打出来的那一格（v6.3 收尾，作者批准 commit 之后真跑 `bash scripts/build-electron.sh`）**：
我以为"配了 `build.publish` 而没给 `--publish` 时，electron-builder 会按 `onTagOrDraft` 自己判、非 tag 不发"。
**这一格要按因果记，别记成"本机也会踩"**：这个 agent 的 shell 里 `CI=true`（实测 `echo $CI`），
而 `onTagOrDraft` 在"CI 已检测到"时就会走发布那条路 ⇒ 那次跑死在
`GitHub Personal Access Token is not set`（栈顶正是 `artifactCreatedWithoutExplicitPublishConfig`），
而**包已经全打出来了**——179M 的 `.zip` 与它的 `.blockmap` 躺在 `dist-electron/` 里，一个都拿不到。
⇒ 作者自己开的终端**不一定复现**（那里没有 CI），但 GitHub Actions 上 `CI` 恒为 true ⇒
**`workflow_dispatch` 那一次"我就看看红不红"的点击会真的尝试对外发布**。这个形状才是本格的病根。
⇒ `--publish` 从此**显式说定**：脚本里默认 `never`，`release.yml` 两个 build job 各自按
`startsWith(github.ref,'refs/tags/v') && 'always' || 'never'` 给。封条：`test_the_publish_decision_is_made_explicitly_not_inherited_from_a_default`。
⚠️ 顺手又抓到一条**同族的"不报错的形状"**：`--publish never` 要通过 pnpm 传下去，中间**不许夹一个 `--`**。
第一次补这个参数时写成 `pnpm run build:electron -- --publish never`，实测那样子进程读到的是
`["--","--publish","never"]`（那个 `--` 原样进 argv），而 electron-builder **不会抱怨**，只会把那条参数读成别的东西；
去掉 `--` 之后读到 `["--publish","never"]` ✓。
**"参数真的生效了"的读数不是我把那行写完，而是两次实跑日志的对账**：修之前日志里有
`artifacts will be published if draft release exists  reason=CI detected`，修之后**这一行 0 命中**。
判据把"不许夹 `--`"也钉住了（`test_the_publish_decision_is_made_explicitly_not_inherited_from_a_default`）。

顺带这次实跑还证伪/证实了四条读数的产地：
· **新命名生效**：`AINovelEditor-1.0.0-x64.dmg` / `AINovelEditor-1.0.0-x64.zip`（旧残留是 `AINovel Editor-...-mac.zip`
  带空格那种）⇒ "产品名里的空格混进文件名"这一族在本机闭掉；
· **`SIGNING.json` 真落**：`{"platform":"macos","backend_signing":"unsigned","note":"cert not configured"}`；
  而 electron-builder 自己那一行 `skipped macOS application code signing reason=cannot find valid "Developer ID Application" identity`
  ——**它确实是安静地跳过的**，这条从推断升级成实测；
· **`ARTIFACTS.txt` 是 0 字节**：因为 electron-builder 先红了 ⇒ `reconcile_artifacts` 根本没跑到，
  而清单是它**通过之后**才写的。"空清单 = CI 不许往外发"这条设计在真事故上先兑现了一次；
· **dmg 真出，而且是张有效的镜像**：第一次实跑产出了 `AINovelEditor-1.0.0-x64.dmg`（185M）与它的 `.blockmap`，
  `hdiutil verify` 念的是 `checksum ... is VALID`；
· **对账拿真产物名再跑一次也过**：把那两个**实际产出的文件名**喂回 `reconcile_artifacts`（假树、真函数）
  ⇒ `✅ 产物与声明的 target 对账通过（2 个目标：zip dmg）`，清单落的正是这两个名字。
⚠️ **但"一次进程里从头绿到底"这一格今天还没拿到**：第二、三次实跑死在
`open /Volumes/AINovel Editor 1.0.0/.VolumeIcon.icns: permission denied` —— 那是**我这台执行环境的沙箱**
拦住了挂载 `/Volumes`（`requires_approval` 也绕不过），不是打包链的毛病。
于是 `reconcile_artifacts` 与 `ARTIFACTS.txt` 的落盘**没在同一次进程里被走到**（上面那条是把真文件名喂进同一段代码补的验）。
⇒ 留给下一个人一句话：在作者自己的终端里跑一次 `bash scripts/build-electron.sh`，
若它一路绿并念出"产物与声明的 target 对账通过"，本格就闭账。
⚠️ 这次实跑还念出一个**架构读数**：本机产的是 **x64**（`dist-electron/mac/`，不是 `mac-arm64/`；
`Platform: macOS-26.5.2-x86_64`），而 10-15 那两份残留是 arm64 ⇒ L0-4 那条"发布机必须是 Apple Silicon"的旧债**今天还在**
（本格不扩射程，只记读数）。顺带说一句它对交付的影响：mac runner 是 arm64，而本机是 x64 ⇒ **同一份源码在两台机器上产出的包不是同一个架构**。

**runner 那一次真跑念回来的第一句（作者读的 Actions 日志，job 名 `Windows（nsis 安装包 + 便携包）` ⇒ 那是上一口的 `build-windows.yml`，已被本口撤掉）**：
`Caching for 'uv' is not supported`。
这一句的形状是**本仓最恨的那一类**：它不是红。那一步绿、`uv sync --locked` 照常把包装完、退出码 0，
而 `actions/setup-python` 上那两行 `cache: uv` + `cache-dependency-path: backend/uv.lock`
**一个字节都没缓存过**——那个 action 实现的缓存后端是 `pip / pipenv / poetry` 三种，
`uv` 不在里面（这一句今天的产地是 v5 与 v7 的 `action.yml` 里那句 `Supported values`，
加上日志里那句 `Caching for 'uv' is not supported`；**上一版这里写的是 `pip/pipenv/npm/yarn/pnpm`
= 文档印象**，下面「顺手抓到两处我自己的病」那一格记的就是这次改口）。
于是盘上同时躺着两句都"看起来正常"的话："我们缓存了 uv"（yml 写的）与"从来没缓存过"（那次运行的耗时说的），
而下一个人只会去读 yml，不会去量缓存命中。
⇒ 修法只有一处：缓存的产地交给 `astral-sh/setup-uv` 的 `enable-cache`（它认 `uv.lock`），
`setup-python` 那两行**删掉**。两个 job 各一处，同时改。
封条：`workflow_dead_cache_gaps`（门禁第十三步的第四格）+ R 组
`test_the_workflow_has_no_cache_config_that_does_nothing`——正反两半一起钉，
`cache: pip`（那 action 真认识的）与 `setup-node` 的 `cache: pnpm` 不许被误报，否则第二天的下场是有人把这条关掉。
变异实测：把 `cache: uv` 加回 yml ⇒ 当场红，且红话把出路（"uv 的缓存该由 setup-uv 管"）念出来。
⚠️ 顺带记一次**我自己的操作事故**：做这个变异检验时我用 `git checkout` 恢复 yml，
而那一版修复**还没 commit** ⇒ 恢复的是"带病的那一版"，等于把修复冲掉了。
是 `grep -c` 的读数（期望 0、读到 1）把它抓回来的——**"改过了"要用读数证明，不要用记忆证明**（本仓那条老律，这次兑现的对象是我自己的动作）。
📌 这一句也说明：**那条通路今天确实跑过**（v1.0.0 那一次 tag 触发）。但这一句之外
那一次的红绿仍然只在作者的眼睛里——收产物那一步（数量对账）过没过、`nsis` 与 `portable`
会不会落到同一个文件名、Release 有没有建出来，今天仍然**没有读数**。

**发布面这颗仓落地了（作者建的，本口最后一次改形）**：
作者给回来的不是"我按你写的名字建了一个"，而是一个**改名的读数**——`NovelAI-public`（public、`size: 0` 空仓、`default_branch: main`）。
名字与用途都按作者定形走：**就用这颗，只做纯产物发布面**，源码镜像仓继续私有。
⇒ `build.publish.repo` 改成 `NovelAI-public`（产地只有 package.json 与上面那张登记表两处，
`release.yml` 里那句仓名**已从注释里删掉**，因为"改了配置不会跟着改注释"正是这一族漂开的形状）。

**顺带把"发布面是 public"这一句换成一次匿名读**（这是本口真正新增的能力，不是改名字带来的）：
上面那条"发布面不许指回当前仓"的判据**管不到 public/private**——当前仓也可能本身是 public 的。
而"用户点下载是 404 还是下得动"的分界恰恰就是 public/private。
⇒ `ci-preflight.sh` 长出 2b：用**不带任何 token** 的一次 `GET /repos/{owner}/{repo}` 读 `private` 字段，
四种读数分别处置（公开放行／`private:true` 红／`404` 红并念两条出路／`000` 红且明说"读不到不等于没问题，也不等于它是私有"）。
⚠️ 这一格最容易被"修好"修死：看到 404 之后加个 token 就读得到了——那时请求不再是匿名的，
而**用户下载用的正是匿名身份**，判据会继续绿而病照旧。所以 R 组有一条不看源码字符串、
**看那次真发出去的 argv**（`STUB_ARGV_DUMP` 打桩假 curl 抄参数）：既不许有 `-H/--header/-u/--user/--netrc`，
也不许让 token 的值漏进去。变异实测：把 `-H "Authorization: Bearer ..."` 加回那一行 ⇒ 当场红。
另有一条把"红在夹具的临时文件命名上"的坑先堵了：鉴权参数按**整个参数**比，不做 substring 扫。
📌 本机拿**真配置**跑通了这一次读：`🔓 发布面匿名可读（public）：Harrison-Yuan/NovelAI-public`，退出码 0。
⇒ "用户直接下载"从今天起有一个**读数**，不再是我对 GitHub 行为的推断（它仍然是推断的话，我就该把这句话删掉而不是留着）。

**推完之后远端的读数（这一口最后一次动作，作者配好 `RELEASE_PAT` 之后）**：
`bash scripts/mirror_to_github.sh --remote git@github.com:Harrison-Yuan/NovelAI.git --push` ⇒
811 个文件 / 15M、与源仓 HEAD `7f97d83bd` **逐字节相同**、预检绿、推完回读一致：
`main = d5a08cb2d…`；远端 `main` 的 `.github/workflows/` 里**只有 `release.yml`**（`build-windows.yml` 确实没了）。
⚠️ 同一次回读还念出一件我没有安排的事：`tags/v1.0.0 = 73e2c47` —— 上一口推的旧 tag **还指着那颗含 `build-windows.yml` 的树**。
它不影响 dispatch 那一发（走 `main`），而 `--release` 会把 tag **强推**到新树，所以发第一发时它自己会挪过来；
真要发之前先记住这件事，别让"tag 还在旧树上"变成一次无法解释的旧形状构建。
私有仓的 releases 列表我**匿名读不到**（404），所以"旧 tag 有没有留下过 Release"这一格仍只有作者的眼睛能验；
按那一版 yml 的形状应该没有（它只有 `upload-artifact`）。

**第二次真跑（这一回是 `release.yml`，`workflow_dispatch` 点的那一发）念回来两句读数**——作者按上一口约定的三样念回来：job 名、红的那一步、日志原文。

**第一句是红的**（job `Windows（Setup + 便携包）`）：

    Error: No pnpm version is specified. Please specify it by one of the following ways:
    - in the GitHub Action config with the key "version"
    - in the package.json with the key "packageManager"

根因**不是 pnpm，是地址**：`pnpm/action-setup` 默认读的是 `<仓根>/package.json` 的 `packageManager`，
而本仓根**没有 package.json**（backend 与两个前端各自独立、也没有 pnpm workspace）⇒ 它什么都读不到，
而那一段 yml 在 mac 上**永远执行不到**：写它的人看不见，跑它的人不在。
⚠️ 最贵的是这一句：上一版那一格里我写的注释是"版本取自 `frontend-electron/package.json` 的
`packageManager` 字段"——**那不是我声称的那个 action 的行为，是我以为的行为**。注释里那句话今天仍然
"看起来是对的"（产地确实只有那个字段），错的是它描述的是**默认读法读不到的东西**。
⇒ 修法只有一处，且产地不增：两个 build job 各加 `package_json_file: frontend-electron/package.json`，
即"把地址给它"，而不是在这里再 pin 一个 pnpm 版本号（那是第二个家，改 `packageManager` 那天没人会想起它）。
封条：`workflow_config_path_gaps`（门禁第十三步第五格）——它同时判"CI 配置里指向仓内文件的地址必须有落点"
（`package_json_file` / `cache-dependency-path` / `python-version-file` / `cache-dependency-glob`）
与"pnpm 的版本不许有两个家"。夹具六个形状（含今天这个裸写法），正路形状不许误报。

**第二句不红**：`Node.js 20 is deprecated. The following actions target Node.js 20 but are being
forced to run on Node.js 24: actions/checkout@v4, actions/setup-python@v5, pnpm/action-setup@v4`。
本仓对"今天不红的读数"只有一种处置：**在它变红之前把它变成一条判据**。三层读数撑着这句话：
· 官方 changelog（2025-09-19，2026-02-25 更新过迁移日期）写的移除点是 **2026 年秋**，今天（11-16）已过；
· 它给的退路（`ACTIONS_ALLOW_USE_UNSECURE_NODE_VERSION=true`）自己注明只撑到 runner 删掉 Node 20 那天；
· **上一代（node16 / node12）今天的形状是硬失败，不是 warning**——同一条路走到尽头就是这样。
⇒ 不修的代价不是"日志多一行字"，是某一发**跑到一半的发布**红在 setup 那一步：那种红与代码无关，
看起来却像交付通路坏了，而这条通路本机验证不到（与前两格同一个道理）。
⚠️ 那份名单**只列到那次真跑到的步骤为止**（它死在 pnpm 那一步，后面的步骤根本没被加载），
所以 `setup-node` / `upload-artifact` / `download-artifact` 的 v4 当时没被点名——它们同样绑 Node 20。
补齐的办法不是猜：逐个 major tag 拉一次 `action.yml` 读 `runs.using`（今天拉了 14 个 tag）。

| action | 改后用的号 | 实测第一个 `node24` 的 major（判据里的下限） | 来源 |
|---|---|---|---|
| `actions/checkout` | v4 → **v7** | v5（v4=node20） | runner 点名 + `runs.using` |
| `actions/setup-python` | v5 → **v7** | v6（v5=node20） | runner 点名 + `runs.using` |
| `pnpm/action-setup` | v4 → **v6** | v5（v4=node20） | runner 点名 + `runs.using` |
| `actions/setup-node` | v4 → **v7** | v5（v4=node20） | 只有 `runs.using`（那次没念到它） |
| `actions/upload-artifact` | v4 → **v7** | v6（v4·v5=node20） | 只有 `runs.using` |
| `actions/download-artifact` | v4 → **v8** | v7（v4·v5·v6=node20） | 只有 `runs.using` |
| `astral-sh/setup-uv` | **不动，留 v7** | v7（v5·v6=node20） | 见下面那句 |

`astral-sh/setup-uv` 停在 v7 是有意的，两条读数：① v7 实测已经 `runs.using: node24` ⇒ 它不在这次射程里；
② v10 那一边 `enable-cache` 的默认变成 `auto`，而 `auto` **明写不缓存 tag push**（正是发布那一发），
且它**没有 `v10` 这个浮动 major tag**（实测 `refs/tags` 只到 `v7.6`，10.x 只有完整号）
⇒ 升它等于把后端安装面挪到一个本机验证不了的写法上。**不在这次的读数里，就不在这里动**。
封条：`workflow_action_runtime_gaps`（门禁第十三步第六格），台账里记的是**实测下限**而不是"必须是这个号"
——记恰好号的那天（人家发 v8）这条会红在一条好配置上，而那种红的下场是那句道理被人删掉。
每条 action 的下限**各自不同**（一张表全填同一个号会同时犯两种错：放绿 `download-artifact@v6`，
或冤枉红 `setup-uv@v7`）。读不出 major 的写法（钉 commit／分支）会**念出来**而不是静默跳过。

**顺手抓到两处我自己的病**（这两条比上面那两句更值得记，因为它们不会被 runner 念回来）：
· `workflow_dead_cache_gaps` 里那张"setup-python 认识哪些缓存后端"的表，上一版写的是
`pip/pipenv/npm/yarn/pnpm`——**文档印象**。实测读数（v5 与 v7 的 `action.yml` 里
`inputs.cache.description` 那句 `Supported values: pip, pipenv, poetry`，两个 major 一模一样）
说明它**双向错**：`cache: poetry` 会被冤枉成死配置，而 `cache: pnpm` 会被放绿——
后者恰恰是这条判据生下来要抓的那个形状。改成 `pip/pipenv/poetry`，两个方向各钉一次夹具。
· `test_the_release_is_published_by...` 里取 `notes:` 那一段用的是 `notes_at + 40` 的**定长窗口**：
本轮往那一格加了两行**注释**，`github.ref_name` 就被挤出窗外 ⇒ 一条没动的配置红在别人的笔上。
定长窗口的红没人看得出来（它的下场是被改成 `+ 200`，然后照样漂）。
⇒ 这条律进注释：**判"最后一段"就取到末尾，判"某一段"要按缩进切，别按行数**。

**变异实测**：把 `actions/setup-python@v7` 降回 `@v5` ⇒ 门禁当场念一条 gap（红话里带着 runner 那句原文
与出路"实测第一个跑在 Node 24 的 major 是 `@v6`"），`test_today_ci_actions_are_all_off_the_node20_generation`
跟着红；恢复后 `gaps: []`。⚠️ 这次恢复用的是编辑工具逐字改回 + 重跑读数，**不是 `git checkout`**
（上一口那起"用 git checkout 把未 commit 的修复冲掉"的事故，这次是明知故犯的边缘，所以把动作记在这里）。

**第三次真跑念回来的是**：`Run bash scripts/build-electron.sh` → `Process completed with exit code 1.`，
正文两段 traceback：

    Exception in thread Thread-3 (_readerthread): ... Lib\encodings\cp1252.py, line 23, in decode
    UnicodeDecodeError: 'charmap' codec can't decode byte 0x81 in position 3252
    File "D:\a\NovelAI\NovelAI\scripts\release_gate.py", line 194, in current_lint_counts
      if not out2.strip():
    AttributeError: 'NoneType' object has no attribute 'strip'

**这次红的是"该说话的那个工具"**，所以它比前两次更贵：门禁死在自己的 `_run` 上，
念出来的是一句 Python 栈，而它本来要报的病灶（哪一条 lint、哪一次构建）**一个字都没出来**。
形状是"报错报错了"——上一口那两条"不报错的错误"是同族反面，处置一样：**变成一条判据**。

根因一句话：`subprocess.run(..., text=True)` **不写 `encoding=`** 时，用的是**这台机器的默认编码**。
mac 上那个默认恒是 UTF-8 ⇒ 同一段代码在本机跑一万次都不会红；Windows runner 上是 **cp1252**
（traceback 里点的就是这个模块）⇒ ruff / eslint 把源码那一行原样印进 JSON（本仓源码里满是中文），
读线程当场炸，炸完 `proc.stdout` 是 **None**，下一行 `.strip()` 再崩一次。两段 traceback 是同一个病的两段。

⇒ 三层修法（缺一层，下一次红只是换一个字节位置）：
· `scripts/release_gate.py` 长出**唯一的 subprocess 出口** `_capture()`：`encoding="utf-8"` +
  `errors="replace"`（宁可坏字节念成 U+FFFD，也不许在"读别人的输出"这一步崩），
  并把那 7 处 `subprocess.run` 都收过去；
· `_need_text()`：读出 `None` 时**当场崩并说人话**——不许把"没接上"当成"空输出"往下走，
  那正是这次第二条 traceback 干的事（`if not out2.strip()` 把 None 当一个空串用）；
· `_force_utf8_stdio()`：门禁**自己往外写**也用同一个默认编码，`print("❌ …")` 在 cp1252 下是
  `UnicodeEncodeError`。这一层是本口顺手补的（同一族的下一颗雷），并且**本机就复现得出来**：
  `PYTHONIOENCODING=cp1252 python scripts/release_gate.py --lint-only` 在 mac 上也生效 ⇒
  修前炸 `can't encode character '\u274c'`，修后照常念台账。

封条：门禁第十三步第七格 `subprocess_locale_decoding_gaps`（AST 扫全仓 tracked `.py`：
把输出当文字读却没写 `encoding=`/`errors=` 的调用逐个点名）。为什么只能这么判：
**它判的是形状不是运行时**——本机那个默认编码永远不会暴露它，所以"跑一遍看看"在这里等于没看。
夹具七个形状（裸写／只给 encoding／正路／bytes 模式不判／`text=False` 不判／`text=读不出的东西`
按偏严判／扫描面为空不算通过），另外三条实测：
`test_the_gate_still_talks_on_a_cp1252_console`（把 Windows 的编码条件搬到 mac 上跑真门禁）、
`test_undecodable_bytes_in_a_childs_output_do_not_kill_the_reader`（坏字节要变 U+FFFD 而不是丢读数，
真 UTF-8 中文必须原样回来）、`test_a_text_capture_without_an_explicit_encoding_is_a_shape_not_a_runtime`
末尾还钉一次"本仓 0 处 + 扫描面 > 100 个文件"。
变异实测两次：把 `_capture` 的两个关键字摘掉 ⇒ 判据点名 `scripts/release_gate.py:165`，
而那条行为测试在本机直接复现出 `UnicodeDecodeError`（mac 的默认是 UTF-8 + strict，坏字节同样是非法字节）；
把 `_force_utf8_stdio()` 那行注掉 ⇒ cp1252 那格红在 `UnicodeEncodeError`。两处都按读数改回。

⚠️ 这一族**不止门禁**：同一次扫描在全仓另外 18 处也照出来了（`backend/app/core/license.py` 一处随安装包
给 Windows 用户跑，其余在测试里——而测试是门禁在 runner 上跑的，所以它们同样在交付通路上）。
一处一处补了同样的两个关键字，没有留下"只修门禁那一处"的半新半旧。
📌 顺带说一句 `license.py` 那处：它上面本来就按 `darwin` 分过岔，今天走不到那条路——
仍然补了，因为**形状判据不看运行时**；留一处不写的，下一个写的人就多一个可以抄的错形状。

**第四次真跑念回来的是一句中文读数**——这一句本身是上一格修复的验收：门禁现在**说得出话了**
（它没有死在 traceback 上，而是念出了"❌ lint 台账被突破（只减不增）"+ 64 行明细）。
而这一次的红**不是债变多了**：

    eslint:frontend-electron\src\api\client.ts|@typescript-eslint/no-explicit-any: 台账 0 → 现在 6（多了 6 条）
    ruff:backend\app\core\settings.py|E721: 台账 0 → 现在 5（多了 5 条）
    …（共 64 行）

对着 `scripts/lint_baseline.json` 逐条核过：**计数一字不差**（6、15、2、5、4、1 全都对得上），
唯一的差别是键里的分隔符——`str(Windows 的 Path)` 出来是 `frontend-electron\src\...`，
而台账在 mac 上写的是 `frontend-electron/src/...` ⇒ **一条都对不上**，棘轮把每一条都读成"新增"。
根因一句话：**台账的键是跨机器比对的唯一身份，而它的生产代码用了这台机器的分隔符**
（`repo_relative()` 里那句 `str(p.resolve().relative_to(ROOT))`）。

⇒ 这一条比前三条更值得记的地方在于**它引来的修法才是病**：对着"台账被突破"最自然的动作是
`--update`，而那一次会把 Windows 形状的键**固化进台账**，从此 mac 这一侧每一条真债都读成"新增"
而没人再看——棘轮就被一次看起来很合理的操作掏空了（与"台账不许手工加条目"防的是同一件事）。
所以两层一起落：
· `repo_relative()` 生产端改 `as_posix()`（`OUTSIDE_REPO/<文件名>` 那一头同一条律）；
· 门禁第十三步第八格 `ledger_key_shape_gaps` **站在台账这一头**拦：每条键必须是
  `<工具>:<相对路径，`/` 分隔>|<规则码>`，反斜杠／绝对路径／盘符／`..`／读不出的前缀都红，
  而 `OUTSIDE_REPO/...` 这个合法例外不许被自己的判据判死。

⚠️ 又一处"本机照不出来"：这台 mac 上 `str(Path(...))` **永远不会**产生反斜杠 ⇒ 把它改回 `str(...)`
在本机也不会红。所以另一台机器的形状要**搬进来判**：`repo_relative(absolute_path, *, root, path_cls)`
（与 `venv_python(system=...)`、`tool_command(system=...)` 同一个办法）——
`test_a_ledger_key_is_the_same_string_on_either_machine` 用 `PureWindowsPath` 把
`D:\a\NovelAI\NovelAI\frontend-electron\src\api\client.ts` 喂进来，断言它与 mac 那侧产出**同一个键**。
变异实测：把 `as_posix()` 改回 `str(...)` ⇒ 这条测试当场复现出 runner 那句
`'frontend-electron\\src\\api\\client.ts' ≠ 'frontend-electron/src/api/client.ts'`；改回后绿（按读数核）。

另两条顺手钉住的：`subprocess`/`eslint` 两侧的键形状（`ruff_counts` 的夹具）与"扫描面为空不算通过"
（台账不存在／`lint` 是空的都红）。夹具那侧照例**补夹具不动判据**：`_isolate_ledger` 现在可以带
`seed=`（给"期望 `main` 走到绿"的两条测试一份形状合法的台账），而默认仍然不建文件——
`test_update_creates_the_ledger_the_first_time` 要的正是"文件不存在"那个首次建台账的形状，
把默认改成有文件会把它判死。

**第五次真跑念回来的是一段 traceback，而它在 ✅ 中间**：门禁把第十三步一路念到绿
（那一句里能看到"**这台机器是 windows**"——平台分支第一次在真 Windows 上被走到，
`台账键与机器无关` 那半句也在），然后死在套件那一步：

    File "D:\a\NovelAI\NovelAI\scripts\release_gate.py", line 335, in gate_test_suites
      rc, out, err = _run(cmd, cwd)
    ...
    FileNotFoundError: [WinError 2] The system cannot find the file specified

病在 `tool_command()` 那张表：它写的是"`npm` / `pnpm` / `npx` / `uv` 在 Windows 上发的是 `.cmd` 垫片"，
于是门禁的第一条套件命令是 `uv.cmd lock --check`。前三个确实对（Node 装的确实是 `.cmd` 垫片），
`uv` **不对**——astral-sh/setup-uv 放的是原生 `uv.exe`。这条与上一口 pnpm 那处同族：
**代码里那张"某个工具在某台机器上长什么样"的表，出处必须是那台机器的读数，不是文档印象**。

⇒ 修法不是把 `uv` 挪进另一张表，而是**不再有这样一张表**：
`tool_command(name, system=None, locate=shutil.which)` 在 win32 上问这台机器（`PATH` + `PATHEXT`），
它答什么用什么；问不到就把名字原样交出去。mac/linux 那一侧行为一字不变（读数：`['uv']`、`['npx']`）。
`locate` 这个参数只为"把另一台机器的答案搬进来判一次"存在——mac 上 `shutil.which("uv")` 说的是 mac 的事，
拿它冒充 Windows 的 PATH 就是把假读数写进测试（`_win32_readings` 现在注入的是夹具，注释里交底了：
它不是对 runner 的声称）。

⚠️ 这一条读数还暴露了**另一件**该修的事，而且它比病本身更容易被忽略：
那段 traceback 里**没有说哪一条命令找不到**。`gate_test_suites` 是五条命令的循环，
红了只念得到一个行号——下一次照样要再来一轮。⇒ `_capture` 现在把 `FileNotFoundError`
转成 **rc=127 + 一句点名到人话**（命令、cwd、"这是这台机器的读数不是代码的"、两条出路），
其余四条套件照样跑完各自念自己的红。这是本口第 N 次兑现同一句话：
**红要红在能被读到的地方**；工具死了不许只留下一句栈。
封条：`test_a_tool_that_is_not_installed_names_itself_instead_of_throwing_a_traceback`
——mac 上拿一个不存在的可执行名就能真跑出这条分支，所以它是行为判不是字符串扫。

变异实测：把 `tool_command` 改回 `return [f"{name}.cmd"]` ⇒ 两条测试当场红，
念出来的正是 runner 那句 `uv.cmd`（`'C:\\tools\\uv\\0.9.9\\uv.exe' ≠ 'uv.cmd'` 与
`uv 与 Node 那几个垫片**不是一种形状**：uv.cmd`）；按读数改回后 177 绿。
📌 顺手把那条**旧断言的口径**也改了：`test_the_venv_and_tool_names_switch_on_the_platform...`
原先断言"win32 上一律 `.cmd`"——那半条正是这次的红源。现在它断的是"分支换了一套值"，
扩展名归 `locate=` 那条判据管（判据不许红在自己写的道理上，这一族第四次兑现）。

**第六次真跑念回来的是整套件的分布**（上一轮那句"命令在这台机器上不存在"没有再出现 ⇒
`uv.exe` 那个读数修对了；`✅ 依赖锁与声明同步（uv lock --check）（退出码 0）` 就是它的验收），
红在两套测试上：

    ❌ 后端测试全套（退出码 1）：… ValueError: 不是受保护的作者资产落点，不该走这条防线: 'conflicts' …
        156 failed, 2281 passed, 390 warnings, 20 errors in 231.84s
    ❌ 前端纯函数测试（退出码 1）：# skipped 0 / # todo 0 / # duration_ms 3772.8668

这里有两个病，**第二个是第一个的放大器**，所以两个都修：

**① 病：`PurePosixPath(str(relative))` 读的是这台机器的路径形状。**
Windows 上 `str(Path)` 出来是 `.novelai\world_bible\conflicts.json`，而 `PurePosixPath`
**不认反斜杠是分隔符** ⇒ 整串变成一段 ⇒ 前缀比对恒假 ⇒ `assets.target_from_relative_path`
在这台机器上**每一次都认不出落点**。落在产品上是什么：`baseline_before_overwrite`
（"AI 整份盖掉 `outline.json` 之前先把盘上那份存成有坐标的基线"，L0-8 那条防线）
要么抛那句 `ValueError` 要么静默不留底——**装在 Windows 上的那份应用里，作者退不回去**。
mac 上 `str(Path)` 恒是 `/`，所以这 2457 条测试在本机全绿。
⇒ 修法两层：生产端两处 `str(_RELATIVE_WB / x)` 改 `as_posix()`（与门禁台账键 `repo_relative`
同一条律），边界 `_relative_parts()` 显式把两种分隔符都折开——**因为账本里已经写下的路径**
（`changes.py` / `transcript.py` 读的是 session events 里的 `path` 字符串）在 Windows 用户机器上
就是反斜杠形状，读回不认=那张改动卡静默空。代价写在注释里：mac 上一个文件名里真写了反斜杠会被
折成两段而认不出；换掉的是"整个 Windows 用户的作者资产没有基线"。

**② 病：红了不点名。** 后端那 156 条经过 `splitlines()[-3:]` 只剩**两条**，还是同一个原因的两遍
（散在哪些文件、有几种病，一个字没有）；node 那一侧更彻底——最后三行是三个**计数器**
（`# skipped 0` / `# todo 0` / `# duration_ms`），连"哪一条挂了"都不说。
⇒ `suite_tail()`：绿 = 最后三行不变；红 = 把 `FAILED|ERROR|not ok|# fail` 那些行捞出来
**按文件归并**（`tests/x.py×14｜第一条原文`），带上总量那行 summary；
捞不到可点名的行时退回最后十二行，**绝不退回空串**（空串读起来像"没问题"）。
这是本口那条老律的第 N 次兑现，只不过这次的读者是下一次的我：读数不够，下一轮就还是"改一条、再跑一轮"。

封条：`test_the_asset_guard_recognizes_the_same_target_on_a_windows_shaped_prefix`
（把 `_RELATIVE_WB` 换成 `PureWindowsPath` 那一种形状，断言 Windows 形状下 `target_from_name("conflicts")`
仍然是 `conflicts.json`，并且**账本里已写下的反斜杠路径**也认得；末尾把 mac 那一侧也钉一次——
只钉新形状的话，第二天就有人把 mac 改坏）、
`test_a_posix_read_of_an_os_path_is_a_shape_not_a_runtime`（门禁第九格
`path_key_separator_gaps`：AST 扫全仓 `.py` 里 `PurePosixPath(str(...))` 这种写法；
两种正路——`p.as_posix()` 与"显式 replace 两种分隔符"——都不许误报；扫描面为空不算通过）、
`test_the_gate_names_which_tests_failed_instead_of_the_last_three_lines`（pytest 那种、node 那种、
绿的那种、捞不到名字时退回那十二行、空输出）。
变异实测：把 `_relative_parts` 改回 `PurePosixPath(str(value))` ⇒ 两条封条当场红，
判据点名 `backend/app/services/world_bible/assets.py:115`；按读数改回。
📌 顺手抓到一处自己的小毛病：新写的注释里 `` `\` `` 那个反斜杠加反引号是**非法转义**，
`ast.parse` 扫全仓时念出 `SyntaxWarning: invalid escape sequence '\`'` ⇒ 改成文字写法，
并把"全仓 `.py` 里不许有 SyntaxWarning"顺手验了一次读数（现在 0 处）。

📌 `release.yml` 的红绿对照表（取代上面 v6.2 那张——那张的对象是已删除的 `build-windows.yml`）：

| 红在哪一步 | 那是什么病 |
|---|---|
| `交付前提预检` | 不属于代码的那一类：tag 与 version 不等／`build.publish` 不是 generic+https+带 path／下载源匿名读不到（403＝没开公开读，连不上＝域名没指过来）／tag 触发而下载源的写凭据没配／签名参数给了一半。**红在这里是好事**——它拦的是"全绿而用户下不到" |
| `装后端依赖` / `装前端依赖` / `装官网依赖` | 锁与 runner 不匹配（`--frozen-lockfile` 拒绝现场解析），或 yml 少装一个目录（R 组有一条从门禁表倒推它） |
| **各家 `Setup …` 那一步**（`pnpm/action-setup` 等） | 两种病：① `No pnpm version is specified`＝**地址没给**（那个 action 默认读仓根，而本仓根没有 package.json）；② action 的 major 还绑在 Node 20 上——**今天只是一句 warning**，GitHub 把 Node 20 从 runner 移除之后红在这里，而那种红与代码无关（两条封条见上面那一格） |
| `打包（与本机同一条命令，含发布门禁）` 里的**门禁**念的是 `❌ …`（中文读数） | 代码/文档/资产真的坏了——与 CI 无关的那一类红，值得认真读 |
| 同一步里的**门禁**念的是 `Traceback`／`UnicodeDecodeError`／`'NoneType' object has no attribute` | **不是病灶，是该说话的工具自己死了**（第三次真跑就是这样：默认编码 cp1252 读不动 ruff/eslint 输出里的中文，`stdout` 变 None 再崩一次）。先修工具再谈红——那种栈把真正的病灶整个盖住，而它一个字节都不指向病 |
| 同一步里的**门禁**念的是 `❌ lint 台账被突破（只减不增）` + 一大片 `台账 0 → 现在 N` | 先别 `--update`！对着 `lint_baseline.json` 核**计数**：如果每条数字都对得上、只有键里的分隔符不一样（`\` vs `/`），那是一次跨机器的**假红**，病在 `repo_relative()` 的生产，不在代码（第四次真跑就是这个形状，64 条全是）。`--update` 会把另一台机器的键固化进台账，从此两侧的债都读不出来 |
| 同一步里的**门禁**念的是 `❌ …（退出码 127）：命令在这台机器上不存在：\`uv\`` | 不是代码坏了，也不是"这工具没装"就一定对：那条红话点名的就是那条命令本身。两种病各自修法不同——**少装一步** ⇒ 补 CI；**名字按错误的形状写的** ⇒ `tool_command()` 会问这台机器（PATH/PATHEXT），别再往代码里加一张"某工具在某机器上叫什么"的表 |
| `后端测试全套` 里成片同名原因的失败（这次是 `不是受保护的作者资产落点，不该走这条防线`） | 先按**数量级**读：一台机器上"某条判据恒假"会一次打倒几十条。这一类的产地是分隔符——`str(Path)` 与 `PurePosixPath` 在 Windows 上不是一种语言（第六次真跑那 156 条）。现在红会自己点名成 `点名 N 组：tests/x.py×14｜…`，按文件读分布，不要一条一条猜 |
| `前端纯函数测试` 红而读数只有 `# skipped 0 / # todo 0 / # duration_ms…` | 那是**旧写法**的读数（三个计数器不指向任何一条测试）。现在同样的红会先列出 `not ok …` 与 `# fail N`；如果仍然只看到计数器，说明 `suite_tail` 被改回去了——那是病，不是测试的问题 |
| 同一步里的 **后端 PyInstaller** | Windows/mac 上的运行时差异（本口验不到的那一类新债：mac-only 路径或测试） |
| 同一步里的 **publish 那一段** | 发布面的写权限：401/403＝PAT 权限或范围不对；404＝那个仓不存在或指错了 |
| `读交付证据`（`ci-signing-verdict.sh`） | `SIGNING.json` 不在／字段不是 signed 也不是 unsigned／**配了证书却读成 unsigned**（第三种最贵，那是"静默不签"） |
| `收调试产物` | 清单为空（中途崩过）／清单与盘上文件名漂开／**tag 那一发没有 `latest*.yml`**＝自动更新是空话 |
| `两个平台的产物都到了吗` | 两个 build job 都绿却少一份 ⇒ 那一格的 upload 没落到文件 |
| `交付` 那一格的红 | 三种：① 索引点名的文件（含 `.blockmap`）没在产物里 ⇒ 收集那一步漏搬了；② 同名索引有两份不同内容 ⇒ mac 那两个架构该先合并；③ 传完之后匿名读回 403/404 ⇒ 桶的公开读或域名绑定没到位。**别改成"跳过回读"**：那正是"传上去了而用户下不到"的形状 |
| 全绿 | 去 `https://dl.cosvast.cn/novel/`：应看到 Setup + Portable + dmg×2 + zip×2 + AppImage + deb、`latest.yml`/`latest-mac.yml`/`latest-linux.yml`、`.blockmap`，以及 `manifest.json`——清单里那些行念的是**产物读数**（大小、sha256、签名状态），不是我写的保证 |

**验证**（都是实测计数，不写"应该有多少条"）：`test_windows_delivery.py` **53 条**（本轮 pnpm、action major、
子进程编码、台账键、工具名/缺失工具、路径分隔符与套件读数各长出一格）、`test_release_gate.py` **127 条**
（合计 180 绿）、后端全量 **2460 passed**、ruff 对本次改动文件 0 条、台账 **171 不变**、
`release_gate.py --lint-only` 绿、全仓 `.py` 的 SyntaxWarning **0 处**。
☐ **本口结束时还欠的外部前提**（都不是代码能解决的）：① ~~发布面公开仓~~ ⇒ ✅ **作者已建** `NovelAI-public`，
且预检已匿名读到它是 public；② ~~配 `RELEASE_PAT`~~ ⇒ ✅ **作者已配**；⚠️ 但它**今天还没有过一次
真写成功的读数**——预检那一格只判"tag 触发了而它为空"这一种红，"给了 token 却范围不对/已过期"要等
第一发 tag 的 publish 那一步才念得出来（这是今天唯一还挡在"打个 tag 就出 Release"前面的未知数）；
③ 代码签名证书（缺了就出内测包，Release 正文会自己说清后果——这一条是**设计**，不是债）；
④ `NovelAI-public` 今天**空着**：只放产物这件事目前靠"没有任何东西往里推源码"保证，而不是靠一条判据
（要钉它得往发布面仓里放一个 CI 或 hook，而那一侧今天没有凭据，也不该有）；
⑤ ~~**第七次 dispatch 还没跑**~~ ⇒ ✅ 已跑，读数是**点名 21 组 + 前端 5 组**（`suite_tail()` 第一次兑现），
四族根因与它们的本机复现见下面那一格「第七次真跑」。前六次各念回一条红，六条都已修好并有封条
（pnpm 地址、action major、子进程编码、台账键的分隔符、`uv` 的工具名形状、
路径分隔符读成"不是作者资产"）。
📌 进度：第六次已经跑到**五套套件**（依赖锁绿、后端红、前端构建两处绿、前端纯函数红）。
⚠️ 诚实说一句：**那 156 条我只证明了其中一类**（`不是受保护的作者资产落点` 那一族，
`PurePosixPath(str(...))` 是唯一有出处的一根因），其余的分布今天仍然只是猜测——
这轮把 `suite_tail()` 改成"按文件归并点名"就是为了下一次不再猜。
点法不变：`Run workflow`（`workflow_dispatch` 不发对外任何东西），
回来念三样——哪个 job、红在哪一步、日志原文（现在红会自己点名成
`点名 N 组：tests/x.py×14｜…`，那一整段就是我要的读数，越完整越省轮次）。
📌 排在后面还没读数的：`PyInstaller 在 Windows 上`、`electron-builder 的 nsis/portable 产物名对账`、
以及前端纯函数那一套在 Windows 上挂的是哪几条。
本机 `bash scripts/build-electron.sh` 实跑**已跑过一次**（先被门禁挡在脏树——那是它在工作，
不是它坏了；commit 之后才拿到读数）。第一次读数的收获与那处被打的脸，见上面
「本机实跑打出来的那一格」。

**第七次真跑念回来的是"点名"这件事本身兑现了**：上一轮写的 `suite_tail()` 第一次被用上，
一段读数里同时有二十一个可下手的地点，而不是"156 failed"加一个问号。原文（节选）：

    后端测试全套（退出码 1）：点名 21 组：
      tests/test_app_roles.py×4｜assert 'AINOVEL_ROLE' in 'Traceback (most recent call l…
      tests/test_asset_baseline.py×2｜AssertionError: ['characters_20261116_092028_3377…
      tests/test_event_log.py×1｜AssertionError: 200
      tests/test_conflict_delete.py×3｜UnicodeDecodeError: 'charmap' codec can't decode byt…
      tests/test_asset_changes.py×1｜AssertionError: {'langgraph_agent\\transcript.py': 1…
      tests/test_asset_label.py×1｜… ｜test_asset_proposal×1｜test_author_decisions×1｜test_chapter_numbering×2｜…
    前端纯函数测试（退出码 1）：点名 5 组：
      not ok 1 - `chapter_` 那个补零形状只在 lib/chapterRef.ts 里拼
      not ok 11 - 封条：身份号→念法只有一个产地
      not ok 1 - /api/project/normalize-punctuation 在 src 下只住在 api/project.api.ts
      not ok 47 - 封条：路径只有一个构造点、回执键逐字对后端
    （另有两条产物构建 ✅：`前端产物构建`、`官网产物构建`）

二十一组归成**四族**，每一族都不是"测试太严"：

**A 族：`%f` 是格式，不是分辨率。** `AssertionError: 200`（对 2000）与那句
`['characters_20261116_092028_3377…` 量的是同一件事——Windows 上 `datetime.now()` 读的是
系统时钟快照，刷新粒度是定时器 tick（默认 ≈15.6 ms）。⇒ `new_session_id` 发 2000 个号只有
200 个不同串，而"µs 时间戳所以同进程内不可能撞"这句话在 `event_log.py` 的注释里写了两年——
**它不是推断来的，是从 mac 那把 ns 级钟上"看"来的**。撞号的后果不是测试红：
两个窗口把两条对话写进**同一个** `{session_id}.jsonl`，两条过程交错成一谈而界面每一格都正常；
基线撞名的后果是落盘长出 `_1/_2` 这种第二种名字，而下游（`_cleanup_old_versions`、
`baseline_diff`）排的是**文件名的字典序** ⇒ "保留最近 10 份"与"读最近那一版"都可能取错。
⇒ `clock.unique_stamp(pattern)`：进程内单调（墙上钟往前走就用墙上钟，`<=` 上一个就 +1µs），
两个调用点（会话号、基线名）都接上，格式仍是定宽所以"字典序=时间序"这个下游依赖原样保留；
序号顺手补零到三位（`_001`，不补零时 `_10 < _9`）。代价写在 docstring 里：
同一 tick 内连发上万次时串里的 µs 会略微超前墙上钟——顺序仍然真，绝对值仍然可读。
封条：`conftest.windows_tick_clock`（把那台机器的 tick 量化成假钟）+
`test_new_session_ids_do_not_collide_on_a_coarse_wall_clock` +
`test_a_coarse_wall_clock_still_lands_ten_baselines_of_one_shape` +
`test_the_one_producer_stays_unique_under_a_windows_tick_clock` +
`test_a_microsecond_identity_has_exactly_one_producer`（AST 拦住第三个自拼 µs 身份的地方）。
**每一把假钟都先断言它真的粗**（`len(raw) < 2000`）——假钟若没变粗，这些判据就是恒过。
变异实测：① `storage` 那行换回裸 `datetime.now().strftime(…)` ⇒ 基线那条红，读数就是原文那个形状
（`2 份而不是 10 份`）；② `event_log` 同样换回 ⇒ 会话号那条 + 静态封条一起红
（点名 `langgraph_agent/event_log.py:1392`）；③ `unique_stamp` 里去掉单调那一步 ⇒ 三条粗钟封条一起红。

**B 族：读那半边修过之后，红换到了写那半边。** `assert 'AINOVEL_ROLE' in 'Traceback…'`
念的是"角色拼错那条报错里没有 AINOVEL_ROLE 这五个字"——因为进程根本没走到角色校验：
`settings.py` import 期那句 `INFO: 创建应用配置单例` 走的是裸 `print`
（`_get_settings_logger()` 因循环导入**必然**退到 SimpleLogger 那一条），写进 cp1252 的管道
当场 `UnicodeEncodeError` ⇒ **整个 import 死在校验之前**。本机一行就复现：
`PYTHONIOENCODING=cp1252 .venv/bin/python -c "import app.core.settings"`。
症状不是"日志少了几个字"，是那台机器上的**后端起不来**。
⇒ `settings._utf8_stdio()`（与门禁的 `_force_utf8_stdio()` 同一个形状：只给真有 `reconfigure`
的流做）。顺手量的两条读数决定了取舍：loguru 在 cp1252 上自己是安全的（它用 backslashreplace，
只是念成转义），会死的只有裸 `print` 那一族；而 `backend-manager.js` 是 `data.toString()`
按 UTF-8 解的 ⇒ 桌面端从"一串 `\u` 转义"变回中文。
封条：`test_the_role_still_answers_on_a_console_that_cannot_encode_chinese`
（`_boot_settings` 多一个 `stdio=` 参数，把那台机器的默认编码搬进本机；除"没炸"之外还断言
那句中文**真的到了**——悄悄不写了同样叫"没炸"）。变异实测：摘掉 `_utf8_stdio()` 那一行 ⇒
本机红回三条，读数与原文逐字同形（`UnicodeEncodeError…position 6-13`）。
⚠️ **读数里那一大片 `\u683c\u540d…` 也是这一族**：子进程写自己的 stdout 用的是**它的**默认编码，
于是一句中文红话被折成六个 ASCII 字符一行，`suite_tail` 那 1600 字的点名窗口被吃掉六倍。
⇒ `_CHILD_ENV = {"PYTHONIOENCODING": "utf-8"}`——**只钉 stdio，故意不开 PEP 540 的 UTF-8 模式**：
后者会连 `locale.getpreferredencoding()` 一起改掉，于是 C 族那三条 `UnicodeDecodeError`
在这台机器上的症状被顺手抹掉。封条把这两半各钉一次：
`test_the_gate_hands_its_children_a_utf8_stdio_without_switching_utf8_mode`
（判的是**门禁注入了哪两个环境变量**，不是这台机器的 locale 恰好让 `utf8_mode` 是几——
第一版就是判后者，当场红在自己机器上：mac 的 locale 是 C ⇒ 解释器自己开了 UTF-8 模式）。

**C 族：文字读写不写 `encoding=`。** `test_conflict_delete.py` 那三条红只有一个产地：
`disk_ids()` 里那句 `(book / CONF_FILE).read_text()`，而盘上那一份是**作者资产**（满是中文）。
⇒ 新判据 `text_io_without_encoding_gaps`：AST 找 `open()`（文字模式）/`read_text()`/`write_text()`
不带 `encoding=`（`encoding=None` 与不写是同一件事；bytes 那一族不解码所以不在射程）。
**扫描面含 `.sh` 里内嵌的那几段 python**（`_py_units` 把它们折成 AST 单元）——加这一步之后
当场抓到 `scripts/mirror_to_github.sh` 里三处：两处 `json.load(open(sys.argv[1]))`
与一处 `subprocess.run(…, text=True)`，而它跑的正是"把要构建的那棵树推给 CI"。
只扫 `.py` 时这几处对判据整个是瞎的：**没人扫的射程等于没有那条判据**。
全仓 376 个 python 单元读数：修前 9 处、修后 0 处、解不出 AST 的 0 处。
封条 `test_reading_or_writing_text_without_an_encoding_is_a_shape_not_a_runtime`
（红：三种出口 + `encoding=None`；绿：bytes、关键字正路、位置参数正路、`zipfile.open`；
⑥ 那半单独钉"行号要折回 `.sh` 的那一行"；⑦ 扫描面为空不算通过）。

**D 族：封条的那个「键」是这台机器造的。** 这是这一轮最不像 bug 的一族，六条后端红
（五个读数：`{'langgraph_agent\transcript.py': 1}`、`格式名出现了第二个产地`、
`改法的形状长出第二个…`、`埋点入口长出了第…`、`拿身份证号…`×2）与四条前端红
念的都是"**长出了第二个产地**"，而产地一处都没多。病在尺子：`found[str(py.relative_to(APP))] = n`——
键在 mac 上是 `langgraph_agent/transcript.py`，在 Windows 上是 `langgraph_agent\transcript.py`，
与那些 posix 字面量永远对不上。前端同一件事的形状是 `.slice(SRC_ROOT.length)`：
`fileURLToPath` 给的是这台机器的分隔符，于是 `rel !== 'lib/chapterRef.ts'` 这个
"排除产地自己"的条件**一次都不会命中**，产地混进扫描集。
⇒ 全仓 `str(x.relative_to(y))` **54 处**一律改 `.as_posix()`（产品侧：`file_tools` 交给模型再读回来的
`file_path`、`readiness` 的 `rel_path`、`job_handlers` 的报告路径、`message_compactor` 的溢出路径、
`watch_service` 的快照键、门禁喂 `git check-ignore --stdin` 的那一份；测试侧：所有封条的键）；
前端三处（`chapterRef` / `punctuationNotice` / `conflictDelete`）收成 `relFrom(root, abs)` +
`relOf(abs)`，第三个是**照着红过的两处顺手也修的**——它本轮没被叫到，同一把尺子坏的地方不必等它红过。
⇒ `path_key_separator_gaps` 从一条长成三条（① `PurePosixPath(str(...))`、② `str(….relative_to(…))`、
③ `.slice(<带 ROOT 的锚>.length)` 之后没紧跟折符），三条的出路是同一条：路径串一律 posix。
封条：`test_a_posix_read_of_an_os_path_is_a_shape_not_a_runtime` 加了②③两段的正反夹具
（含"嵌套一层括号"和"换成三行写法"两种形状——**我用一把正则做那 54 处机械改写时恰好漏掉的就是这两种**，
判据按 AST 走把它们捞了回来，漏网的那三处是它念出来的，不是我看出来的）
+ 前端 `describe('封条的尺子本身…')` ×3（把 Windows 那一形的绝对路径喂进真的 `relFrom`）。

**这一轮我自己的病，四条，都是同一族：**
① 时钟那格我第一版留的是 `clock._wall_now()` 这个私有读数口，然后拿它做变异实测——
把 `storage.py` 改回裸 `datetime.now().strftime(…)` 判据**照样绿**，因为回退的代码根本不经过那道缝。
⇒ 缝拆掉，夹具改成 monkeypatch 各模块里 `datetime` **这个名字**（`raising=True`：哪天不 import 它就当场报错，
不许静默不换、退化成恒过）。**"能被改回原来的写法打红"才叫在守那件事。**
② 前端那条判据第一版按 `[A-Za-z_$]\w*\.length` 扫，当场红在两处与路径无关的产品代码上
（`CharacterRelationshipGraph.tsx:116` 剥 `GHOST_PREFIX`、`select.tsx:366` 切数组）——
`x.slice(PREFIX.length)` 在 TS 里是"剥前缀"的常规写法。⇒ 收窄到名字里带 `ROOT` 的那个锚，
并把"这两处不许误报"钉成夹具。**误报的下一步一定是放宽判据，这条律第三次兑现。**
③ 在编辑 `release_gate.py` 的同时跑全量测试，判据读到半份文件 ⇒
一条假的"解不出 AST"红，而且报的是 `release_gate.py(第 1 行起的那一段)`——那是给 `.sh` 用的说法。
⇒ 尾巴只给 `.sh` 带，并写下这条经历。
④ SearchReplace 时又把 ASCII 双引号嵌进中文串里两次（`那"唯一"是…`），本口第三、四次犯同一个错；
中文串里要引号就用「」。
另记一条量出来的事实：**判据扫自己**是对的——变异 `_capture` 的关键字时红话点名
`release_gate.py` 自己那一行，那不是判据坏了。

红绿对照表补四行（都来自这一次的真实读数）：

| 红在哪一格 | 那是什么病 |
|---|---|
| `AssertionError: 200`（对 2000）、或基线/快照名数出来比预期少 | **那台机器的钟没有那个精度**：`datetime.now()` 每 ≈15.6 ms 才动一次，`%f` 是格式不是分辨率。µs 时间戳当身份 ⇒ 必然撞。本机永远照不出来（ns 级钟）⇒ 判据是"把粗钟搬进来判一次"（`conftest.windows_tick_clock`） |
| 某条测试断言"AINOVEL_ROLE / 某个关键字在 stderr 里"，读回来的却是一句与它无关的 `Traceback` | 进程**死在这句话之前**了。这一族的原产地是 import 期的中文 `print` 撞上 cp1252 的 stdio（B 族）——先确认后端在这台机器上起得来，再谈那条断言 |
| 读数里一整片 `\u683c\u540d\u51fa\u73b0…` 反斜杠 u 转义 | 子进程写自己的 stdout 用的是**它的**默认编码。门禁读的那半边早就修了，写这半边由 `_CHILD_ENV` 钉 stdio；它**只**钉 stdio，所以 C 族那类红仍然会红出来（抹读数不是修病灶） |
| 封条念"长出了第二个产地 / 第二个形状 / 只有一处却没匹配上"，而去代码里数只有一处 | **先怀疑尺子，再改代码。** 这一轮十条这种红（后端六条 + 前端四条）全部来自"键里带着这台机器的分隔符"（`str(relative_to)` 与 `.slice(ROOT.length)`）。最贵的不是那次假红，是它引来的修法：对着假红放宽判据或 `--update`，就是把棘轮掏空 |

**验证**（本轮实测计数）：后端全量 **2467 passed / 0 failed**（上轮 2460，本轮 +7 条新封条）、
`test_windows_delivery.py` **57 条**、`test_release_gate.py` **127 条**（合计 184 绿）、
`npm run test:lib` **315 pass / 0 fail**（上轮 310，本轮 +5）、`tsc --noEmit` 干净、
ruff 对本次改动文件 0 条、**台账 171 不变**（既没还掉一条，也没新增一条）、
`release_gate.py --lint-only` 绿、门禁第十三步**十格**各自 0 条（`channel_gaps` 全绿：
文字读写那一格是第十格）、全仓 python 单元 376 处解不出 AST 的 0 处。
⚠️ 本机 `test_green_gate_needs_both_the_ledger_and_the_suites` 是拿真仓跑 `main()` 的，
它绿 ⇒ 除"五套套件"以外的每一格都真绿过一遍。
📌 推镜像的读数（第八次那一发的输入）：本轮为这一行字自己又推了一次之后放弃了记录具体号——
现在推出去的这棵树与它对应的源仓 commit **逐字节相同**（脚本自己报这一句），
且每一次都**回读远端**核对过 `main` ⇒ 镜像那一发对得上一次真实的 commit；只推 main、**不打 tag**，
所以对外仍然什么都没有。
⚠️ 这里故意不写"镜像 main = X"：这一行本身会再产生一次 commit，写死的号下一秒就漂
（v6.2 记过一次这种漂）。要看当前那个号，`git ls-remote git@github.com:Harrison-Yuan/NovelAI.git main`
一秒就有。

⑤ **第八次 dispatch 还没跑**：前七次各念回一族红，七族都已修好并有封条（pnpm 地址、action major、
子进程**读**侧编码、台账键的分隔符、`uv` 的工具名形状、`PurePosixPath` 读 OS 形状、
这一轮的时钟假精度／子进程**写**侧编码／文字读写缺 encoding／封条的键与机器有关）。
📌 进度：第七次已经跑到"红会自己点名"，四族根因**全部**有本机复现的读数（不再只有猜测）。
⚠️ 诚实说一句：那 21 组我核到的是**上面写名的这十四组**（`test_app_roles×4`、`test_asset_baseline×2`、
`test_event_log×1`、`test_conflict_delete×3`、`test_asset_changes×1`、`test_asset_label×1`、
`test_asset_proposal×1`、`test_author_decisions×1`、`test_chapter_numbering×2`——原文被截断，
剩下那七组的读数我**没有**看到）。四族之外若还藏着第五族，只有第八次能念出来。
点法不变：`Run workflow`（`workflow_dispatch` 不发对外任何东西），
回来念三样——哪个 job、红在哪一步、日志原文（**这次请把"点名 N 组"那一段整段贴全**，
上一轮它截断在第十六组，剩下五组我只能猜）。

### 第八次真跑（Windows runner，2026-11-17）：29 条红里无一条是产品坏了——除了一条真的

原文（节选，作者念回）：

    ❌ 后端测试全套（退出码 1）：点名 4 组：
      tests/test_model_config.py×1｜FAILED …test_the_file_is_owner_only - AssertionError: 权限是 0o666，应该是 0o600
      tests/test_module_imports.py×2｜…test_no_hardcoded_foreign_home_path_as_a_write_target - AssertionError:
                                       这些代码把别人机器的路径当成写入/连接落点：['backend\\tests\\t
      tests/test_release_gate.py×10｜FAILED …test_the_gate_uses_the_venv_interpreter_for_ruff -
                                     AssertionError: assert WindowsPath('D:/a/NovelAI/NovelAI/backend
      tests/test_windows_delivery.py×16｜FAILED …test_a_non_ascii_character_after_a_variable_is_swallowed_into_its_name
                                     - AssertionError: 这台 bash 不再吞变量名了：本组判据的前…
      收尾 assert 1 == 0 / + where 1 = CompletedProcess(args=['bash', 'C:\\Users\\runneradmin\\…\x00s\x00t\x00r\x00>'…
      29 failed, 2438 passed, 591 warnings in 236.46s
    ✅ 前端产物构建（0）  ✅ 官网产物构建（0）  ✅ 前端纯函数测试（0）

先记两笔账：

① **`suite_tail()` 只兑现了三面之一**。`×16` 说了数量、第一条原文说了性质，**名字没说位置**——
29 条里我只拿到 4 条的名字，其余 25 条又回到猜（还派了个子代理去那两个文件里推断名单）。
这正是上一轮立这条判据要终结的"改一条、再跑一轮"循环，所以它缺一维就还没成立。
⇒ `suite_tail` 从"每组带第一条原文"长成"每组把名字列全"（`_failure_name()` + 每组 20 名 +
行宽 110 + 总窗 2600），夹具两处：12 条 `tests/big.py::test_number_i` 必须**逐个**点得出名、
node 那两条 `not ok` 的名字都要在。第九次念回来的读数应当一条都不用猜。

② **作者的一句问**："test 文件应剔除出打包环节吧？"——实测对一半。
`frontend-electron/package.json` 的 `files` 只有 `dist/electron/package.json`，
`build_backend.spec` 的入口是 `app/main.py`、`datas`/`hiddenimports` 只含 `app/**` 与三方库，
本机 `backend/dist` 里搜不到 tests ⇒ **把 tests 剔出打包是个空操作**，产物一个字节都不会少。
红挡住产物不是因为测试被打进包里，而是**门禁就设在打包通路的第一步跑这些测试**。
所以真正要回答的是另一问：这 29 条红，每一条的**性质**是什么。作者定的处置（本次照此执行）：
**逐条判性质，修尺子，打包照旧阻断**——每条只允许三种结论之一：
① 判据的前提在这台机器上不存在 ⇒ 判据自己说"判不了"并写原因（不报病灶、也不报通过）；
② 豁免/键用了这台机器的分隔符 ⇒ 改形状判／注入判；③ 真是产品坏了 ⇒ 修产品。

**六处的性质与处置**

| 红在哪 | 性质 | 做了什么 |
|---|---|---|
| `test_module_imports.py×2` | ② **豁免条件**带了分隔符 | 那一格写的是 `rel = str(p)` + `if "/tests/" in rel`：Windows 上 `str(p)` 全是 `\` ⇒ 豁免**当场失效** ⇒ 测试里的输入样本（`/Users/harrison/**`）被当病灶抓。豁免也是判据的一部分，它瞎了就是整格瞎了。⇒ 提成 `_is_exempt_from_repo_scan(p)` 走 `p.as_posix()`，封条 `test_the_exemption_judges_a_path_by_its_shape_not_its_separator` 用 `PureWindowsPath` 把那台的形状搬进本机判一次（**不能用真 `Path`**：mac 上 `Path("D:\\a\\b")` 是一整段文件名，造不出那一形）；门禁 `path_key_separator_gaps` 从三条长成**四条**，第④条判"带段边界的 `/` 字面量 × `str(路径)`／它在本作用域喂出来的名字" |
| `test_release_gate.py:534/545` | ① **测试**写死了 mac 落点 | `assert Path(seen[0][0]) == BACKEND/".venv"/"bin"/"python"`——产品 `venv_python(system=)` 的 win32 分支是对的，尺子把一台机器的布局当成了规矩。⇒ 改判**形状**（往上两格是 `.venv`、文件名是这台机器的那个解释器）。⚠️ 不写成 `== gate.venv_python()`：`_pick_python()` 的产地就是它，那是拿尺子量尺子，落点整个改错都不会红 |
| `test_release_gate.py` 的 Mach-O 那格 | ① 夹具的平台前提 | 固定写 Mach-O 后端 + `.exe`，那只在 mac host 上后半段成立；Windows host 下 Mach-O 是**跨机器产物**，"删掉 .exe 应该 0"永远拿不到 0。⇒ 两边一起换（`_BACKEND_BINARY_FOR[host]` + 另一台的安装包 + "产不出"里那个平台名也跟着 host 走） |
| `test_windows_delivery.py:234` | ① 同一族的第三条 | "两台的值不一样"的判据里，mac 那一行没传 `system=` ⇒ 读的是**这台机器**。⇒ 两台都用假平台读；任何一行沿用本机，那一行就只在一台机器上成立 |
| `test_windows_delivery.py` 的 bash 吞字那格 | ① 前提在那台 bash 上不存在 | 红话自己念"这台 bash 不再吞变量名了"。它原本的作用是"不是我以为，是这台机器上的 bash 真这么干"——**"这台"从来不等于"那台"**。⇒ 与机器无关的两格（正确写法必须念对、形状判据 `shell_variable_swallow_gaps`）挪到前面真跑真断；"旧写法吞不吞"按读数分岔，不吞 ⇒ `skip` 并带上那台 bash 的版本号。⚠️ 反过来那条更贵：**Git Bash 上这个吞字仍然成立**，所以 mac 这一头的绿是**假绿**——形状判据才是挡住交付的那一格，本次把它留在原位没动 |
| `test_windows_delivery.py` 那十几条 preflight | ① 前提没被自证 | `_run_script` 的假 `curl` 桩靠 `chmod(0o755)` + `os.pathsep` 挂进 PATH；NTFS 上 `chmod` 是空操作，那里的问题多半出在"那台 bash 认不认这个桩"。⇒ 不再假设：**跑之前先问 `bash -c 'command -v curl'` 说 curl 住在哪**，它说不是这个桩 ⇒ 整组 `skip` 并写清"出路是让桩在那台机器上真能被认出来，改的是那两行注入，不是放宽判据"。（第九次的读数会告诉我到底是"判不了"还是真红在别处——我不猜。） |
| `test_model_config.py:82` | ③ **产品坏了**（本轮唯一一条） | `os.chmod(0o600)` 在 NTFS 上没有对应语义：Python 在 Windows 上的 `chmod` 只切「只读」一位，`stat()` 恒读回 `0o666` ⇒ 那三刀**砍在空处**，作者的个人 key 实际由"那个用户登录后跑的任意进程"可读。GitHub runner 上这条红是它的**第一次真读数**。⇒ 没有把判据改成"通过"（那会把一次漏报洗成"已验证"），也没有把它留在"数字不对"（那台机器的空操作与真有人 `chmod 0644` 会长得一模一样）。新增 `model_config.owner_only_verdict(path)`：**三态读数**——POSIX 真是 0600 ⇒ `""`；POSIX 被改宽 ⇒ 点名多开了哪几位；这台机器不认 POSIX mode ⇒ 明说没有那套语义 + 现在的保护只剩哪一层 + 出路（`icacls` / DPAPI / 凭据管理器），写盘时那句话进 `logger.warning`。封条 `test_the_owner_only_claim_says_which_machine_it_is_on` 三态各判一次（`os.name` 注入 = 把另一台搬进来判） |

**这一轮我自己的病，四条：**
① 新判据第④条第一版按"任何 `str(x)`"判，**全仓当场抓到 3 条与分隔符无关的误报**
（`"pro/monthly" in str(exc.value.detail)` 这类**读异常消息**的断言）。⇒ 收窄成"另一半**证得出**与路径有关"
（路径族调用／名字说着交文件的函数／这两者喂出来的名字），并把那 3 条原样钉成夹具。
**误报的下一步一定是放宽判据——这条律第四次兑现。**
② 第④条的调用我一开始挂进了**逐节点**的循环里 ⇒ 每个 AST 节点重扫一遍整棵树，
全仓扫十几分钟不返回（`time` 实测修完 5.9 秒）。⇒ 按文件一次。
**慢到没人跑的判据等于没有那条判据**，这一族以前只在"射程"上犯过，这次犯在复杂度上。
③ docstring 里写 Windows 路径 `D:\a\NovelAI\…` 是**语法错误**（`\N` 在 Python 里是 named escape，
要 `{...}`），报错的位置还指着下面一行。⇒ 中文说明里凡是反斜杠路径一律写双份；这是本口第一次栽在
"把 Windows 的形状写进 docstring"这件事上——修尺子的轮子转到自己身上了。
④ SearchReplace 一次误删了夹具里那两行 `script.write_text(...)`（把"重写脚本内容"的动作删掉了），
一次留下一行 `if False else None` 的垃圾；两次都靠**读回整段**才发现。
⇒ 本轮起：改完判据本体必须把整段读一遍再跑，不靠 diff 视图。

红绿对照表补三行（都来自这一次的真实读数）：

| 红在哪一格 | 那是什么病 |
|---|---|
| 一条判据红在"它豁免/过滤的那一类东西"上，而射程里根本没有该类代码 | **豁免条件也是判据的一部分**。`"/tests/" in str(p)` 在 Windows 上恒假 ⇒ 豁免失效 ⇒ 测试里的输入样本被当病灶。本轮起门禁第④条专门量这个形状 |
| 断言里写死了 `bin/python`、`.venv/bin`、`Mach-O + .exe`、"mac 那一行" | **测试自己的平台前提**（本轮四条）。产品没错，是尺子把一台机器的布局当成了规矩。出路不是加分支，是判形状 + 用 `system=` / `PureWindowsPath` 把另一台搬进来各判一次 |
| `权限是 0o666，应该是 0o600` | 这一条**是产品的**：NTFS 没有 POSIX mode 语义，那三刀砍在空处。区分"这台机器不报这个"与"这台机器上报出来的就是 0666"要一个**三态读数**，不是一句更宽的 assert |

**验证**（本轮实测计数）：后端全量 **2469 passed / 0 failed**（上轮 2467，本轮 +2 条新封条）、
`test_windows_delivery.py` **57 条**、`test_module_imports.py` **58 条**、`test_model_config.py` **30 条**、
`npm run test:lib` **315 pass / 0 fail**（本轮没加 TS 判据）、ruff 对本次改动文件 0 条、
**台账 171 不变**（既没还掉一条，也没新增一条）、`release_gate.py --lint-only` 绿、
门禁第十三步十格（第②格 `path_key_separator_gaps` 现在量**四条**形状）全仓读数 **0 条**、
`text_io_without_encoding_gaps` **0 条**。
变异实测三条（每条都是"改回原来的写法必须打红"）：
① `_is_exempt_from_repo_scan` 退回 `rel = str(p)` ⇒ 本机那条封条红，
而**门禁第④条读数 0 条**——这条漏的形状（字面量存进常量表、比对的两半都成了名字）
写在 `_separator_literal_gaps_in_tree` 的 docstring 里，不假装它守住了；
② `owner_only_verdict` 的 Windows 那一格改成"权限是 0o666，应该是 0o600"（＝把空操作洗成数字不对）
⇒ 三态封条当场红，红话里念出来的正是本轮原文那一句；
③ `suite_tail` 退回"每组只带第一条" ⇒ 那 12 条点名夹具红（`test_number_2` 起就没了名字）。

⑥ **第九次 dispatch 待跑**：本轮把 29 条按性质分完，**没有一条是靠放宽判据消掉的**；
除 `0600` 那一处产品缺陷（已让它说真话，真正的 Windows 交付形态待定）之外，其余全是尺子的机器前提。
点法不变：`Run workflow`（`workflow_dispatch` 不发对外任何东西）。
这次请把"点名 N 组"那一段**整段**贴回——读数现在带名字，我需要知道
`test_release_gate.py×10` 与 `test_windows_delivery.py×16` 到底是哪十条、哪十六条（上一轮我只能猜）。

### 第九次真跑（Windows runner）：名字维度兑现了，14 条全部有位置；根因换到了**写侧行尾**

原文（作者念回，节选）：

    ❌ 后端测试全套（退出码 1）：点名 3 组：
      tests/test_model_config.py×1｜test_the_owner_only_claim_says_which_machine_it_is_on｜
        AssertionError: 本机明…
      tests/test_release_gate.py×7｜test_the_policy_date_moves_with_the_policy_text,
        test_a_tracked_file_hit_by_an_ignoring_rule_is_reported, test_a_negated_rule_is_not_a_hit,
        test_the_question_is_about_the_rule_not_about_what_git_now_watches,
        test_the_two_seals_cover_the_same_fact_from_opposite_sides,
        test_the_index_scope_is_not_a_claim_that_the_history_is_clean,
        test_main_refuses_a_tracked_credential_file｜… AssertionError: 对外文本最后一次改…
      tests/test_windows_delivery.py×6｜test_a_non_ascii_character_after_a_variable_is_swallowed_into_its_name,
        test_tool_command_asks_the_machine_for_the_extension_instead_of_guessing_it,
        test_the_artifact_reconciliation_is_judged_by_running_it,
        test_every_bash_step_in_the_workflow_parses_as_bash,
        test_every_ci_script_in_scripts_dir_parses_as_bash,
        test_the_mirror_preflight_refuses_a_tree_that_still_carries_credentials｜…
      收尾 -     'app/.secrets.toml', / - ] / 14 failed, 2445 passed, 10 skipped in 278.67s

`1 + 7 + 6 = 14` 与总数逐条对上——**上一轮补的那一维生效了**：这一轮我没有派子代理去猜名单，
每一条都是拿着名字去读代码判的性质。收尾那两行 `- 'app/.secrets.toml',` / `- ]` 也第一次能用：
本机实测 pytest 的 `-` 是**实际那一边**（写了两个反向夹具量出来），所以那是"实际多出一条路径"，
指到的正是镜像预检那一格喂给 git 的清单。

**这一轮浮出来的是同一个老病根的第三条通路**：前两次修的是子进程的**读**侧编码与**写**侧编码，
这次红的是**把文字交给子进程 stdin 时的那一半**。
`subprocess.run(..., text=True, input=<str>)` 与 `write_text(...)` 默认都是 `newline=None`，
而 `newline=None` 在**写**那一头的语义是"把 `\n` 换成 `os.linesep`"：mac 上两者同一个字节，
所以本机一万次绿都不算数；Windows 上 `git check-ignore --stdin` 收到的是
`backend/app/.secrets.toml\r` ⇒ git 拿它当一个带 CR 的文件名去比规则 ⇒ **一条都不命中** ⇒
判据读成"没有文件与规则打脸"。门禁 `tracked_but_ignored_paths` 就是靠这份 stdin 判的，
V 组那 6 条与镜像预检那条红的都是它。**这条通路以前没有任何判据看着**——
上一轮的 `text_io_without_encoding_gaps` 只管读那半边。

| 红 | 性质 | 处置 |
|---|---|---|
| `test_model_config×1` | ① 尺子的机器前提，而且是**我上一轮自己写下的** | 那条封条 ① 写的是 `assert verdict == ""` 不加条件——Windows 上 `verdict` 恰恰是那句"这台机器不报这个"，于是它念出「本机明明是 0600 却念出了原因」：**红在自己写的道理上**。⇒ ①③ 都收进"这台机器报得出 POSIX 位"的条件里，那台机器的读数仍归 ② 管（不放宽成"两种都算过"） |
| `test_release_gate×7` 里的 6 条 | ② 喂给 git 的文字带上了这台机器的行尾 | `_capture` 改成**自己编码成 bytes 再交**（交出去的就是那串字节）；测试侧 `_git_at` 同改；夹具写 `.gitignore` / 脚本一律 `_write_lf(...)`（写完**当场读字节**，`b"\r"` 在场就点名机器）。⇒ 新形状判：`text`/`encoding` 模式的 `subprocess` 调用带 str 的 `input=` ⇒ 红。全仓扫出 **3 处，正是这三处**，零误报 |
| 上面那 7 条里的 `test_the_policy_date…` | ① **前提换成了"仓"而不是"机器"** | 这条判据要的是"正文最后一次改在哪天"，而 CI 跑的是**单 commit 的镜像仓**（`mirror_to_github.sh` 每次造一个全新 commit）⇒ 每个文件的"最后一次改动"都等于镜像那一刻，与页首日期不同口径，必红。⇒ 先数 `git rev-list --count HEAD`，只有 1 个 commit 就明说"这一天在这棵树上不存在 ⇒ 判不了"并写原因（源仓才是核对的地方）。这是本口第一次出现"**这个仓**没有那个前提"，不只是"那台机器" |
| `test_windows_delivery×6` 里的 bash 吞字那条 | ①（上一轮的分岔没兜住） | 它仍在红，说明分岔走的是**前面那条与机器无关的断言**（`${name}` 该念回 `[AINovel（tail）]`）——夹具写脚本时那半个 `\r` 会让 `set -euo pipefail` 变成 `set -euo pipefail\r`，bash 报"invalid option"。⇒ 改走 `_write_lf`，红话带上 `_machine_note()`（行尾 / `os.name` / 那台 bash 的版本 / 盘上前 48 字节） |
| 另外 5 条（`parses_as_bash` 两条、`tool_command`、产物对账、镜像预检） | **性质我没有证到** | 它们跑的是**仓里的脚本与真 git**，不是夹具写的文件 ⇒ 同一个 CRLF 解释**不能顺手套上去**（那正是"改一条算全部"的老错）。⇒ 这一轮做的是让读数自己回来：`bash -n` 前先判"盘上这棵树是不是带 CR 的"，红话分头念"checkout 换了行尾"与"脚本真坏了"；`_run_script` 的假 curl 桩那条 skip 的理由也补上同一份机器读数。**第十次会告诉我是哪一种，我不猜** |

**读数侧补的第二笔账（这一轮的真正收获）**：`14 failed, 2445 passed, **10 skipped**`——
那 10 条 skipped 是**上一轮我亲手改出来的**（前提不存在的红 ⇒ `skip` + 原因），
而读数只给了我一个计数器。这与第七次那三个 `# skipped 0 / # todo 0 / # duration_ms` 是**同一个病**：
这一族的"判不了"本来就**只有那句理由是读数**，念不出来等于那一格白改。
⇒ `suite_tail` 加了「判不了 N 条（skipped ≠ passed）」那一栏，每条带名字 + 理由前 170 字；
夹具钉三条（含"一条都没跳过时不许凭空多出这一栏"）。

**这一轮我自己的病，三条：**
① 上一轮写的三态封条自己带了未加条件的 POSIX 前提——**修尺子的人第二次在同一件事上犯错**，
说明"分岔要写在全部分支上"不是显而易见的，得靠"那台机器也跑一遍"来撞。
② `tracked_but_ignored_paths` 里有三个 `return []` 把"git 没答话"与"没有文件打脸"读成同一件事——
本仓那条"扫描面为空不算通过"只管了射程，**没管错误处理**。⇒ 现在 `blind` 通道把"问不到"
单独念出来（带 `os.linesep`、`os.name`、git 版本、喂进去几条路径与第一条是什么），并写进 gaps。
③ 我在文档里想插一段，SearchReplace 误把另一段的两行合成了一行（靠 diff 视图发现后已还原）。
⇒ 插入类改动一律先读回上下文再改，不靠"锚点唯一"的假设。

**验证**：后端全量 **2469 passed / 0 failed**（与上一轮同数——本轮改的是判据本体与夹具，
只新增了一栏读数、没有新增测试条数）、`test_windows_delivery + test_release_gate + test_model_config`
**214 条绿**、ruff 0 条、台账 **171 不变**、门禁十格全 0
（`text_io_without_encoding_gaps` 现在量**三条**形状：读、写、交给子进程 stdin）。
变异实测两条：① `_capture` 退回 `text=True, input=<str>` ⇒ 新形状判**当场点名 `release_gate.py:213`**
（判据扫自己，红得对）；而行为测试在本机**照样绿**——这条恰好证明"本机照不出来"是真的，
形状判在这一族里是唯一能挡住回退的那一半。② `suite_tail` 去掉 `判不了` 那一栏 ⇒ 新夹具红。

⑦ **第十次 dispatch 待跑**。这次我需要三样读数，缺一样就要再猜一轮：
① 每条红的**原文**（尤其 `test_windows_delivery.py×6` 里除吞字那条之外的五条）；
② 「判不了 N 条」那一栏的**整段**（现在它会自己出现，别截断）；
③ `bash -n` 那两条的红话里 `_machine_note()` 念出来的 `linesep` / `os.name` / bash 版本。
点法不变：`Run workflow`（`workflow_dispatch` 不发对外任何东西）。

### 第十次真跑（Windows runner，2026-11-17 03:38）：7 条——两族根因换到了"钟"与"机器的 git 配置"

原文（作者念回，节选）：

    ❌ 后端测试全套（退出码 1）：点名 2 组：
      tests/test_windows_delivery.py×5｜test_a_non_ascii_character_after_a_variable_is_swallowed_into_its_name,
        test_tool_command_asks_the_machine_for_the_extension_instead_of_guessing_it,
        test_the_artifact_reconciliation_is_judged_by_running_it,
        test_every_bash_step_in_the_workflow_parses_as_bash,
        test_every_ci_script_in_scripts_dir_parses_as_bash｜FAILED tests/test_windows_delivery.py::test_a_non_ascii…
      tests/test_work_identity.py×2｜test_config_cache_reflects_external_edit,
        test_config_cache_reloads_only_when_file_changes｜FAILED … - AssertionError: assert '宇宙文明' = …
      收尾 +  where {'author': '', 'created_at': '2026-11-17T03:38:48.529839', 'metadata': {…}, 'project_version': '1.0', …} = get_config()
            +    where get_config = <app.services.project.project_context.ProjectContext object at 0x…>.get_config
      7 failed, 2451 passed, 11 skipped, 591 warnings in 182.35s (0:03:02)

**先记一笔对上的账**：`29 → 14 → 7`。第九次那一族（写侧 stdin 的 CRLF）**整族消失**——
V 组 6 条、镜像预检、政策日期，一条没回来。这条很重要：它说明上一轮的根因是**判对的**，
不是猜对的（同一个解释如果只对了一半，剩下的那一半会在这一轮继续红，而它没有）。

#### ① `test_work_identity×2`：这一轮第一次落在**产品自己**身上（缺陷 ②）

`AssertionError: assert '宇宙文明' == '深空纪元'`——念法是"改了名，读回来还是旧值"。
病在 `ProjectContext._refresh_if_stale`：它用 `st_mtime_ns` 判配置**变没变**，
而**时间戳的分辨率是那台机器的钟**（Windows 的 tick ≈15.6 ms）。写完立刻读落在同一个 tick 里 ⇒
戳没变、内容变了 ⇒ 缓存永不失效 ⇒ 改名**永久隐形**（不是慢一次，是一直读到旧值）。
这与 `%f` 那个 µs 身份是**同族第三个受害者**（前两个：`%f` 当唯一身份、粗钟下撞时间戳），
而它的指纹是**带随机性**：第九次没红、第十次红——依赖钟的粒度的东西就是这样，
同一份代码在同一台机器上也会换个日子变脸。

处置（`backend/app/services/project/project_context.py`）：新鲜度戳从 `st_mtime_ns` 换成**字节**
（`_config_mtime` → `_config_raw`），比较比内容；`_load_config` 在 volumes 兼容写**之后**再取戳
（否则取到的戳对应的是写之前那份）。比字节之后这件事就**与钟的粒度无关**了。

夹具 `test_the_config_freshness_does_not_trust_the_clock_granularity`：`os.utime` 把 mtime **钉住**，
冒充那台机器的粗 tick，再改名、再读缓存。两条自证钉住注入不是空转：
钉完 `st_mtime_ns` 必须**真的**没变（否则夹具在骗人）、字节必须**真的**变了（否则测的不是新鲜度）。

变异实测：忠实版（只把戳与比较退回 `mtime`、读侧仍走 bytes）在 mac 上复现出与 runner
**逐字同形**的红 `assert '宇宙文明' == '深空纪元'`。
⚠️ 第一次变异我打偏了——整体退回 `mtime` 把**读侧**也改坏，红出 4 条（含一条与本判据无关的
`test_reload_config_refreshes_state_snapshot`），那证明不了钟的粒度。⇒ 记进本仓那条老账：
**变异要改到"我以为的那个唯一病因"那一格，改多了就等于没做实验**。

#### ② `test_tool_command…`：同一律**第三次**犯，而且注释里写着我知道

`assert gate.tool_command("npm")[0] == "npm"` 没传 `system=` ⇒ 这一行读的是**这台机器**的
PATH/PATHEXT；Windows 上 npm 答 `npm.cmd` ⇒ **恒红**。第八次红在 `venv_python()` 不传 `system=`、
第九次红在同类、第十次还红在同类。⇒ 结论已经写进代码旁边：**跨机判据里每一次调用都必须显式
带 `system=`**，不许留"默认就是这台机器"的调用；这条不是"下次注意"，是那一格从此有名字。

#### ③ `test_the_artifact_reconciliation…`：我漏改的**一个** bash 夹具写入点

`_run_reconcile` 的 harness 用 `write_text` 默认行尾 ⇒ Windows 上喂给 bash 的脚本带 CRLF ⇒
`set -uo pipefail\r`。⇒ 改 `_write_lf`；并把 `PROJECT_ROOT` 折成 `/` 形状
（`PurePosixPath(str(tree).replace(chr(92), "/"))`）。
⚠️ 后一半是**待第十一次证实的假设**（Git Bash 对 `C:\…` 双引号路径的处理），本机照不出来，
所以我把它记成假设而不是结论——它不影响前一半（CRLF）这笔账已经还掉。

#### ④ 另外两条 `parses_as_bash`：这一轮我**拿不到性质**——窗口被我自己的名字挤掉了

`×N` 给了数量、名单给了位置，但"代表原文"那一格被 108 个字符的测试名**吃干**，
我上一轮特意加进去的 `_machine_note()`（`linesep` / `os.name` / bash 版本 / 盘上 48 字节）
**一个字都没回来**。这是**我自己造的回归**：补一维把另一维挤掉，等于没补。
⇒ `suite_tail` 加 `_failure_body()`：名字既已单独成列，原文那一截就只放**性质**（三维各占一格），
夹具用那条长名字钉住两头都在。

#### ⑤ 顺带浮出的第三族根因：行尾由**那台机器的 git 配置**决定，不由仓决定

第九次我给 `parses_as_bash` 写的红话说"这一条不是脚本坏了，先修 checkout（`.gitattributes`）"，
而仓里**没有**那个文件——红话告诉人怎么修、修的东西不存在，这归本仓"存在即信任"那一族。
本机把那台机器的形状搬进来判了一次（`git -c core.autocrlf=true clone` 在 mac 上**同样**把 LF
换成 CRLF，实测）：

| 实测到的形状 | 读数 |
|---|---|
| 无 `.gitattributes` + `autocrlf=true` | `set -euo pipefail` 落地成 `…fail\r\n`（`xxd` 里 `0d 0a`） |
| 带 CR 的脚本跑 `bash -n` | **退出码 0**（语法不报！） |
| 带 CR 的脚本**真跑** | `set: pipefail\r: invalid option name`，rc=1 |
| 有 `.gitattributes`（`eol=lf`）+ `autocrlf=true` | 落地仍是 LF（`eol=lf` **压过**机器配置） |

第二行才是重点：**"语法检查全绿 + 红在别处"正是这个形状的现场指纹**，
它解释了为什么第九、十两次都在"`parses_as_bash`"这一格上打转却改不动——那一格本来就不会因 CRLF 红，
会红的是跑它的那一步。
⇒ 建 `.gitattributes`（只放会被 bash / 本口 yml 解析器消费的四类：`*.sh`、`*.bash`、`*.yml`、`*.yaml`；
Python/JSON/Markdown 带不带 `\r` 都不改变行为，一起规范化只会制造一次全仓 diff）。
判据 `test_the_repo_not_that_machines_git_config_decides_line_endings`：三格合一——
属性文本、真克隆实验（含"**不带属性文件时 CR 必须真的出现**"的空转自证，转不出来就 `skip` 并说原因）、
真仓 `git check-attr` 两个真消费者。本机变异实测：把 `.gitattributes` 挪走 ⇒ 该格当场红。
**同一条律第四次换主体**（分隔符 → 编码 → stdin 行尾 → checkout 行尾）：一个交付属性
只要由机器配置决定，本机一万次绿都不算数。

#### ⑥ 读数侧第三笔账：「判不了 N 条」那一栏**一次也没出现**

第十次读数写着 `11 skipped`，却没有那一栏。原因不在 `suite_tail`，在**产生读数的命令**：
pytest 的 `-q` 默认不把 SKIPPED 行写进 stdout。⇒ 上一轮我写的判据念的是一段**根本不会存在**的文本，
而它的夹具喂的是**我手写的** SKIPPED 行——两头都绿，中间空转。
更难看的一笔：手写的样本形状还是**编的**。pytest 真吐的是

    SKIPPED [1] tests/test_windows_delivery.py:160: 理由……

**没有 `::测试名`**（FAILED 行才有）。⇒ 位置那一维只能落在 `文件:行号` 上；
手写夹具已按真形状订正，并在注释里写明"上一轮绿在一段 pytest 永远不会吐出的文本上"。
处置：门禁 pytest 命令补 `-rs`；新判据 `test_the_gate_pytest_command_actually_produces_skipped_lines`
不扫字符串——它拿**门禁表里那一串参数**去跑一个真会 skip 的探针文件，把**真输出**喂给 `suite_tail`。
实测两半：带 `-rs` ⇒ SKIPPED 行在；去掉 `-rs` ⇒ **零行**（所以这一格不是空转，删旗标当场红）。

#### ⑦ 这一轮我自己的病（四条）

1. `suite_tail` 的窗口被标识符吃干——上一轮"补维度"补出来的**自回归**。
2. 跨机判据里留未注入的调用（**第三次**）。
3. 手写夹具按想象中的输出形状写，从没问过那个工具真怎么说。
4. 新加的两格自己踩了本仓两条既有判据：`subprocess.run(text=True, encoding=…)` 少 `errors=`
   （被 `交付通路形状` 那一格当场点名到行号）、`run = lambda …` 撞 ruff E731（被台账棘轮拦住）。
   这两条红**都是对的**——判据扫到自己人写的新代码，说明它真的在看东西。

**验证**：后端全量 **2472 passed / 0 failed / 0 skipped**（2469 → 2472，新增三条：粗钟夹具、
SKIPPED 探针、行尾归属）、`test_windows_delivery + test_work_identity + test_release_gate`
**209 条绿**、`ruff check` 本次改动文件 0 条、lint 台账 **171 不变**。
⑧ **第十一次 dispatch 待跑**。这一次我要的读数变了——不再是"哪几条红"，而是"红成什么样"：
① `test_windows_delivery.py` 若仍有红，**断言正文**（窗口修好后 `_machine_note()` 的
`linesep` / `os.name` / bash 版本 / 盘上 48 字节应该能念出来）；
② 那一栏「判不了 N 条（skipped ≠ passed）」现在应当**真的出现**——它出现的条数与理由就是我
第九轮改的那几条 skip 在那台机器上的自述；
③ CRLF 那一族是否随 `.gitattributes` 整族消失（这既是对 ⑤ 的证实，也是对"机器配置决定行尾"
这条根因的第一次真机读数）。点法不变：`Run workflow`（`workflow_dispatch` 不发对外任何东西）。

**提交后的本机读数**（对 `095fce0e1` 那棵干净的树跑，本节正文之后只多这一格）：
门禁**十格全 0**、五套套件全部退出码 0（`uv lock --check` / 后端全套 / 前端 build / 官网 build /
`test:lib`），台账 171。镜像：813 个文件、与源仓 HEAD 逐字节相同、预检"没有规则与库打脸的东西"、
远端回读 `main = a538a5b`。
⚠️ 这一条是我这轮新判据要防的那种"看起来完全正常"：`eol=lf` 到底在不在那 813 个文件里、
在那台 runner 上生效不生效，本机说的只是**清单里有**（实测 `git ls-files … | grep gitattributes`
命中、`git check-attr` 对 `scripts/ci-preflight.sh` 念 `text: set / eol: lf`）；
"runner 上 checkout 出来不带 CR"仍然只有第十一次能证——我不把前者写成后者。

## v6.3 尾巴：一次「这些测试还拦得住什么」的审计（作者问的是"tests 为什么还留着"）

作者的原问题是"很少有可能重新使用，留着有什么用"。这个问题问错了对象——**测试的用途不是被复用，
是被重复执行**（门禁五步的第二步就是整套 pytest，它红就不许打包）。所以我把口径换成四问，
并按这四问做了一遍真审计：

1. 它现在扫不扫得到**活靶子**？ 2. 它拦的是"做错"还是"**回来**"？ 3. 同一台机器上有没有**第二遍**？
4. 它报绿的时候是**真扫到东西**，还是**零命中**？

数据来源都是实测，不是印象：130 个 `test_*.py` / 55810 行 / 2472 条；全套 **302 秒**，
其中最贵的是那五格真跑 lint 与门禁的（约 38 秒）。子代理给的名单**我没有照抄**：
它按"靶子不存在"建议删的条目里，4 条我判为**不删**——它把"阴性判据（拦复活）"当成了废测试。

### 档 0 · 看着最没用、其实要留（这一档是审计最容易误删的一类）

`app/services/knowledge_graph` 实测已不存在（图存储整块撤稿），而
`test_downstream_chapter_keys.py::test_graph_has_no_store_of_its_own` 恰恰是**唯一**拦它复活的东西；
同族还有七个零读者启动件、四个撤掉的路径定位器、`get_subscription_plans`、`notice` 帧型、
README 里那 17 个已删入口名。**"扫不到东西"与"没有东西可扫"是两件事**：
后一种情况下判据的存在理由就是"它回来时我要响"。
`test_release_gate.py:1987-1993` 那个 `if flags == ["true"]` 同理：子代理列成"删掉零损失"，
它其实是"哪天把 `RELEASE_STATUS.available` 翻成 true"那天的闸门——实测那一位今天确实是 `false`。

### 档 1 · 删掉一个文件（证据是硬的）

`backend/tests/test_prompt_registry.py`：`--collect-only` 实测**收到 0 条**——
里面是 `def main()` + `if __name__ == "__main__"`，它两年没跑过一句话。
比"没用的测试"更坏的是两件事：① 名字叫 test，于是"prompt_registry 有判据"这句**假话**在仓里长期成立；
② 另一条判据的注释指着它说"这个事实**也钉着**"（`test_craft_knowledge_single_source.py:198`），
而那个文件里只有注释、没有断言。⇒ 删文件、把指针改到真有断言的
`test_capability_registry.py::test_plot_phase_is_not_coming_back`，并新立一条判据：

> `test_every_test_module_is_actually_collected_by_pytest`——每个 `test_*.py` 至少要有
> **一条 pytest 收得到的测试**；扫描面自证（>100 个文件）+ 谓词自证（`main()` 数出 0、
> async 与类方法各数得出）。**这一族的形状与 `app/.env.py` 是同一条律的两侧**：
> 一个永远 import 不到，一个永远收集不到，而名字都在声称它是代码/是测试。

本机变异实测：拿被删文件那个形状造一个探针（只有 `main()`）放进 `tests/` ⇒ 该格当场红并点名文件名。

### 档 2 · 合并（7 处同机重复）——**本轮不做**

`windows_workflow_gaps` 之外又对同一份 yml 做 substring（`test_windows_delivery.py:349-350`）、
`repo_relative`/`ruff_counts` 在两处各判一遍、venv 落点判三次、非 win32 不改名判两次。
都真实存在，但**刚立的判据还没过真机**：第十一次读数一旦回来，哪几条在 Windows 上其实是同一件事
才有证据。这一档记在名下，等读数落定再动（先删合就又是"改一条算全部"那个老循环）。

### 档 3-a · 零命中的绿：`扫描面为空不算通过`没覆盖到的那一半

实测：真仓 `frontend-web/src` 63 个源文件、非注释里的站点链接命中 **0 条**（下载区 v4.1 撤、
团队头像 v4.2 撤），而 `web_artifact_link_gaps` 返回 `[]` ⇒ 门禁每天念一句
✅「链接与图片都真有产地」。那句 ✅ 当时**不承载任何证据**。
已有的自证只数**源文件数**（`len(pages) < 20` 才报）——它防"扫错地方"，防不住
"扫对地方却什么都没看到"。**分母自证 ≠ 命中自证**。

处置（`scripts/release_gate.py`）：扫描器改成 `web_artifact_link_scan` 交出
`(gaps, 源文件数, 命中数)`，原 `…_gaps` 保留成薄壳（调用点与既有夹具不许跟着改）；
新增 `web_artifact_link_note`，零命中时念一句 ⚠️、**不红**。
为什么不红：0 条链接是作者定形后的正确状态，红在它头上就是"红在自己写的道理上"，
第二天就会有人把整条判据关掉。夹具四格：零命中/一条有产地/一条没产地/**真仓不变量**
（"有靶子"与"念那句 ⚠️"不许同时成立、也不许同时为空）。
变异实测：把 `web_artifact_link_note` 改成恒回 `""`（假装安静地绿）⇒ 该格当场红。

### 档 3-b · 改名即**静默消失**：15 处 skip 换成红

这批是审计里影响最大的一处。五个文件里 15 处写的是

```python
if not PANEL.exists():
    pytest.skip(f"读不到面板（{PANEL}）——这条 skip 不是通过")
```

话是对的，**形状是错的**：条件不是"那台机器没有这个前提"，而是"**仓里这个路径在不在**"，
今天恒假 ⇒ 本机从不触发；而它真触发的那一天，恰恰是前端改名/搬目录的那一天——
那天 30+ 条判据**集体变成 skip**，而 `-q` 下 skip 连一行读数都不产生（这正是第十次刚吃过的账：
`11 skipped` 而"判不了"那一栏一次也没出现），套件照样念绿。那种安静比一次红贵得多。

⇒ 收成一处地基：`backend/tests/target_read.py`（`require_frontend_text` / `require_frontend_dir`），
读不到靶子 = `AssertionError`，红话里只给两种出路：跟到新名字，或连判据一起撤并在这里记一笔。
逐个改完 15 处（`test_outline_view.py` 5、`test_frontend_bible_routes.py` 5、
`test_outline_canvas.py` 那个被整个文件复用的 `_skip_if_absent`、`test_transcript_projection.py` 2、
`test_punctuation_boundary.py` 1），顺带把三处 `rglob` 空扫描面补了自证，
并改掉 `test_frontend_bible_routes.py` 文件头那句"后端单独检出时会 skip"的说明——
**本仓是单仓三面，用一条不支持的检出形态给判据开后门本身就是病根**。
函数名也改了：留着 `_skip_if_absent` 这个名字，等于把"这条判据会安静地失声"继续写在名字里。

⚠️ 一个坑记下来：这个共享工具**不能放 `conftest.py`**。pytest 以 `conftest` 为名导入它，
测试里再 `from tests.conftest import …` 会让它**被执行第二遍**，
而它模块级干的第一件事就是 `mkdtemp()` 并显式覆盖 `USER_DATA_DIR`——第二遍会把会话隔离换成另一个目录，
"每条测试都碰不到作者真作品"那句话就只在其中一半成立。

护栏本身实测：对"本轮真删掉的那个文件路径"与一个不存在的目录分别调用 ⇒ 抛的是
`AssertionError`（红），不是 `Skipped`。

### 这一轮我自己的病（三条）

1. **SearchReplace 又把相邻函数吃掉了**：改 `_skip_if_absent` 时连 `_code_only` 一起替换掉，
   六个调用点当场 Undefined name。⇒ 同一文件内多处相邻定义要**分两次改**，改完立刻读回。
2. **嵌双引号的字符串/文档写了两次**（`web_artifact_link_note`、`conftest` 那版），都是语法错。
   ⇒ 中文句子里要引用一句话，一律用「」，不用英文双引号（本仓文档早就是这个约定）。
3. 删测试的理由我一度接受成"省时间"：合并那 7 处能省十几秒，但**清单的依据不是省时间**——
   按这个删，等于把"能不能发布"改成"打包快不快"。

**本机验证**：全量与门禁读数见下一次提交那一节；本轮改动文件的定向跑是
`test_outline_view + test_outline_canvas + test_frontend_bible_routes + test_transcript_projection +
test_punctuation_boundary + test_module_imports + test_release_gate` **337 条绿、0 skip**。
后端全量 **2474 passed / 0 failed / 0 skipped**（2472 + 新立的两条），提交 `38ed626d0` 之后
门禁在干净树上跑：**十格全 0、五套套件全部退出码 0、台账 171 不变**（删掉那个文件没有动到台账——
它在 lint 里本来就没有条目，这本身也是一格证据：**它一年没被 lint 与 pytest 任何一边看过**）。
那句新的 ⚠️ 在门禁读数里活着的形状：

    ✅ 官网链接与静态资产对账（安装包链接与页面引用的图片都真有产地）
    ⚠️ 这一格今天**没有靶子**：63 个源文件里扫到 0 条安装包/静态资产链接 ⇒
       「链接都真有产地」这句 ✅ 此刻不承载任何证据……页面哪天再放站点路径，它自动开始管

两行**同时出现**就是这一格想要的形状：绿继续管"放了链接却没产地"，
而"今天没链接"不再被读成"每条都核对过了"。
⑧ **第十一次 dispatch 待跑**（不变，还是那三样读数），本轮这三格改动**一并带上**：
它们全是判据侧的，不改产品行为，所以第十一次的红若落在这些文件上，
先按本轮的口径判（"红在零靶子上"与"红在改名上"是两种新形状，别去改产品代码）。


### 第一次 tag 触发（v1.0.1，2026-11-18）：门禁根本没跑，凭据那一格先红

`638dc10b2` 之后从另一头推上来 6 条真修复（`05528da24` 交付夹具清单行尾钉 LF——**同一族根因的
第四条通路**：`ci-collect-artifacts.sh` 按行读清单，Windows 上每个文件名尾随一个 `\r` ⇒
`[ -f "$out_dir/$name" ]` 恒假，症状是"清单里写着 X，盘上却没有"；`f749edb98` node_modules 改
hoisted 布局治 NSIS 的 265 字符路径；`62d3db9e6` 版本号 → 1.0.1；`8615e6ebd`/`12e6c6c9d`/`97431a85a`
仓根一键入口、复用已构建前端、MSYS2 rsync）。合并后本机重跑门禁：**十格全 0、五套全部退出码 0**。

于是打 tag：`v1.0.1 → d70729e`（镜像单 commit，源仓 `1f9250998`，817 文件逐字节相同，预检通过，
远端回读一致）。Actions 念回来的只有一段：

    Error: tag 触发要发 Release，而 GH_TOKEN / GITHUB_TOKEN 都是空的。
      这一步需要的是发布面那个仓（Harrison-Yuan/NovelAI-public）的 Contents: Write 权限，
      而自带 token 只管当前仓 ⇒ 请在本仓的 secrets 里配 RELEASE_PAT。
    Error: 没有它，electron-builder 报的是 GitHub API 的 401/404，读起来像仓不存在——所以在这里先说清。

**这一发记三笔账**：

1. **那条判据第一次在真机上兑现，而且兑现得对**。产地 `scripts/ci-preflight.sh:104-113`。
   它拦的是"带着空 token 去撞 401/404"——那两种病的现场指纹是一样的（都念"仓不存在"），
   而修法完全不同；先把话说清比让 API 猜便宜得多。**这是 v6.3 立的凭据格第一次有读数**。
2. **这一发不算第十一次读数**。preflight 第 3 格在打包之前退出 ⇒ 门禁那格（后端全套 2474 条）
   **一次也没跑**，本轮的 `.gitattributes`、`-rs`、`_failure_body`、粗钟修复**仍然没有真机凭据**。
   配好 `RELEASE_PAT` 后 Re-run 这一发，一次能同时拿到"发布链路"与"第十一次"两份账。
3. **签名那几组 secret 现在仍然不用配**（`ci-preflight.sh:118-120`）：没证书只是出未签名内测包，
   措辞由 `SIGNING.json` 那份读数决定；危险的是**只配一半**（本体与口令缺一，electron-builder
   会静默跳过签名）。

**下一发最可能红的地方（预告，不是断言）**：跨仓 publish 时 electron-builder 会把
`target_commitish` 取自本地 git——那个 sha 属于**镜像仓**，`NovelAI-public` 里没有它，
API 有可能回 422。这一格从没成功跑过，所以我**没有**凭据说它会或不会；红了就把原文念回来。
若真红，也不许改成 `gh release create` 兜底（`release.yml:320-321` 的理由原文就在：那等于在第二个
地方重新决定"这一发对外叫什么"，而产物名与哈希才是真发出去的东西）。

📌 排在后面还没读数的：`PyInstaller 在 Windows 上`、`electron-builder 的 nsis/portable 产物名对账`、
`RELEASE_PAT` 那一次真写（本次红了在打包之前，仍未真写过）、mac runner 那一发、
`target_commitish` 跨仓那一跳。

### 配了 secret 还是同一句红：尺子没接线（v1.0.1 第二发，2026-11-18）

作者照上一条的操作流程配完 `RELEASE_PAT`、重跑，tag 那一发的读数**一字未变**：

    Run bash scripts/ci-preflight.sh
    ✅ tag 与版本产地一致：1.0.1
    Error: tag 触发要发 Release，而 GH_TOKEN / GITHUB_TOKEN 都是空的。… exit code 1

同一时间另一发 `workflow_dispatch`（`GITHUB_REF=refs/heads/main`）念的是 `✅ 交付前提预检通过`——
非 tag 时那一格根本不判，所以这一句**不构成**"配成功了"的证据，两发读数放一起才把范围缩到一处：
脚本没问题、tag 判定没问题、**那个变量在 tag 那一发里根本没进到这一步**。

**判定（先怀疑尺子，第 5 次兑现）**：`run:` 步骤**不会**自动拿到任何 secret——不写 `env:` 时脚本
读到的是空串。`release.yml` 两个 job 的预检步骤（`:97-100`、`:193-196`）只有 `shell: bash` + `run:`，
而 `ci-preflight.sh:106` 读 `${GH_TOKEN:-${GITHUB_TOKEN:-}}` ⇒ 这一格**无论谁去配都不可能过**。
同文件的打包步（`:161-166`、`:236-244`）与贴正文那步（`:312-313`）**都**规规矩矩写了
`GH_TOKEN: ${{ secrets.RELEASE_PAT }}`——漏的恰好只有预检这两处，所以这不是"忘了 secret 存在"，
是"忘了预检也要读它"。

⚠️ **这一发我的第一笔账记在自己头上**：上一轮给作者的"去配 RELEASE_PAT"那套操作流程，
建立在**一个我没验过的假设**上（secrets 会自动流到那一步）。纪律是"改过了要用读数证明"，
它对"我让人去做的动作"同样成立：**给操作步骤之前，先在尺子上确认这个动作能改变读数**。
一句够不着的出路比漏判贵——它把照做的人挡在门外，而第二天就会有人嫌这一格碍事把它关掉。

**同时也要记一笔正分**：那条凭据判据本身是对的。非 tag 念"跳过"、tag 念"token 恒空"，
两半都按设计在工作；坏的不在判据，在它射程里那根没接的线。

修法三处：

1. `release.yml` 两个预检步骤补 `env:`。签名那一组（`CSC_LINK`/`CSC_KEY_PASSWORD`/`APPLE_*`）**一并**
   按打包步的同一映射接上——它们"未配"是合法态、不拦路，但不接的话 `ci-preflight.sh:144` 那句
   "签名前提：未配"就**永远为真**，`:140-142` 那三行 `require_together` 也永远看不见事实。
   两处映射必须逐项一致，否则同一个 secret 会在一个读数里"已配"、在另一个里"未配"。
2. 新判据 `workflow_secret_delivery_gaps`（`scripts/release_gate.py`，挂在"交付通路形状自洽"那一格）：
   某一步跑了 `scripts/*.sh`、那个脚本读了凭据变量，而**这一步与它所属 job 的 `env:` 里都没有它** ⇒ 红。
   射程**只有发布面 token 这一族**（`GH_TOKEN|GITHUB_TOKEN|*_PAT`），签名组刻意不收——
   收了就会红在自己写的道理上（本仓那条律：不许让判据红在一条好配置上）。
   `GH_TOKEN` 与 `GITHUB_TOKEN` 按**同一条通道**归堆，一步只念一条。
3. 新判据被**既有**夹具照出两个真盲区（都不是我给自己写的形状）：
   · 分母定义错过一次：按"引用的脚本文件在不在盘上"计数 ⇒ `_git_repo_with_source_roots` 那棵假树
     引用 `scripts/build-electron.sh` 而没有那个文件，于是别人的好夹具红在我这句话上。
     **扫描面的分母是步骤里的引用**；路径真写错由 runner 自己报（`No such file`），不在这一格。
   · `- run: bash scripts/x.sh` 这种单行简写的正文在**那一行本身**，第一版整条读成 `name`、
     `run` 恒空 ⇒ 这种最常见写法在这一格里是**静默盲区**。两条都已各钉一次测试。

**自证两半（本机读数）**：修前 `GAP COUNT 2`（windows/macos 各一条，通道 `release_face_token`）
⇒ 修后 `GAPS = []`，且简易解析器看到的 env 与 `yaml.safe_load` **逐项一致**（证明转绿不是漏判）。
夹具三条：`test_a_step_that_runs_a_credential_script_but_never_gets_the_secret_is_red`
（红 / 两个别名各绿 / job 级 env 绿 / 多行 `run:` / 单行 `- run:` / 不读凭据的脚本不受牵连 / 真仓封条）、
`test_the_credential_scope_deliberately_excludes_the_signing_family`（注释不算读取、脚本自赋值不算、
签名组不收、`*_PAT` 收）、`test_a_credential_check_with_nothing_to_look_at_says_so`
（**命中自证**：一个引用都扫不到必须红一句"扫描面不对"，外加两个反面对照）。
调用点封条 `test_the_gate_actually_runs_the_ignored_source_check` 也加上了这个名字。

📌 与"分母自证"并立新口径：**分母自证 ≠ 命中自证**；以及**红话给的出路也要有产地**
——那句"请去配 X"必须真的能改变读数，否则它不叫出路，叫第二次故障。

**下一发的前提变了**：workflow 是钉在 commit 上的，已打的 `v1.0.1` 用的仍是没接线的 yml ⇒
这次修复**不会**被 Re-run 吃到，必须重打 tag（删远端 tag 后 `mirror_to_github.sh --push --release`
沿用 1.0.1，或升版本号）。不可逆动作，等作者选。
另：作者贴的那发 **main 触发**若继续往下走到了打包步，它本身就是一份第十一次读数
（`.gitattributes` 的 CRLF 族、`-rs` 的"判不了 N 条"栏、`_failure_body` 的断言正文）——
`workflow_dispatch` 不受 tag 那一格的阻断，所以那份账可以**先于**重打 tag 拿到。
✅ 这句话这次是**先核过再说**的（上一条那笔账的教训）：`:65-68` 的 `workflow_dispatch` 没有分支过滤，
三个 job 里只有 `notes` 被 `if: startsWith(github.ref, 'refs/tags/v')`（`:291`）挡住，
windows/macos 两个 build job 在 main 上照跑，而 `ELECTRON_BUILDER_PUBLISH` 在非 tag 上是 `never`
⇒ 这一发既走得**到**打包步（门禁那格因此会真跑），也**不会**对外发出任何东西。
作者选定：先不重打 tag，先在 main 上点一发。（`v1.0.1` 仍钉在没接线的 `d70729e`，Re-run 它没有意义。）

### 第十一次真跑（main 触发，2026-11-18）：判不了栏第一次活在读数里；根因换到"配置钉死安装布局"

三格读数，一格与上一发相同、两格红。先说相同的那格：预检念的还是 `ℹ️ 非 tag 触发…版本号对账跳过` +
`✅ 交付前提预检通过` ⇒ 我这轮往预检里接 `env:` 的那几行没把它带坏（非 tag 那一格本来也不判 token）。

**读数二 · `后端测试全套（退出码 1）`——`-rs` 兑现了，"判不了 4 条"这一栏第一次出现在真机读数里**
（第十次那轮的账在这里结清：那 15 处静默 skip 换成红之后，读数必须能说出"哪些条今天判不了"）：

1. `tests\test_model_config.py:95` 这台机器的文件系统不报 POSIX 权限位（`stat` 恒 `0o666`）⇒ **合法的判不了**；
2. `tests\test_release_gate.py:1836` 这棵树只有 1 个 commit（镜像仓的形状）⇒ **合法的判不了**，
   页首日期只能在源仓核；
3+4. `tests\test_windows_delivery.py:624` ×2 —— 这台 bash 把 `curl` 认成了
   `w\x00i\x00n\x00d\x00o\x00w\x00s\x00 \x00s\x00u\x00b\x00s\x00y\x00s\x00t\x00e\x00m\x00…`（WSL 那句 UTF-16 输出），
   而不是 `_stubbin/curl` 那个桩 ⇒ **不合法的判不了**：病在"桩在那台机器上认不出来"，
   而 skip 的理由文本已经把出路写好了（名字 / 扩展名 / PATH 形状）。这条排在欠账里。

   ⚠️ 两笔形状上的正分：位置用的是 `文件:行号`（**没有** `::测试名`）——上一轮我手写夹具时编的那个
   形状今天自己兑现了；路径是反斜杠 `tests\test_…` ⇒ Windows 上的读数照样可点读。
   ⚠️ 这一格还欠一次读数：作者粘贴截断在 UTF-16 那一段，**FAILED 正文没拿到**（数量与性质两维还空着）。

**读数三 · `前端产物构建（退出码 1）`——这条不是尺子病，是代码病，而且是上一轮那次改动的一半没做**

    [vite:load-fallback] Could not load D:\a\NovelAI\NovelAI\frontend-electron\node_modules\
      .pnpm\prosemirror-state@1.4.4\node_modules\prosemirror-state
      (imported by node_modules/@tiptap/pm/state/dist/index.js): ENOENT: no such file or directory

诊断链三段，每段都有读数：

1. 先怀疑尺子（本机 0 skipped、Windows 4 skipped，方向像"新格红在自己的新格上"）⇒
   读 `release_gate.py:502-511` 坐实 `skips` 只**念**不判、退出码来自真失败 ⇒ 这条洗清。
2. 前端这条本机跑不出来，我第一反应是"Windows 的 link 语义特殊"——**这个推断收回**：
   在 `/tmp` 用同一把锁干净装一份（读数是 `nodeLinker: hoisted`），mac 上**一模一样地红**，
   而且点名的是我们自己的源码：`(imported by src/components/editor/SearchBar.tsx)`。
3. 那本机为什么一直绿？`node_modules/.modules.yaml` 念的是 `nodeLinker: isolated` ⇒
   **本机那份 node_modules 是 hoisted 改动之前装的，从没按新声明重算过**。
   于是门禁那句"前端产物构建 ✅"检验的是上一代布局，而交付面用的是新一代。

根因：`vite.config.ts:13-20` 与 `tsconfig.json:27-32` 把 `prosemirror-state` / `prosemirror-view`
alias / paths 到 `./node_modules/.pnpm/<包>@<版本>/node_modules/<包>`。**一行同时钉死三件事**：
① pnpm 的安装布局（只有 isolated 才有那棵树），② 具体版本号（1.4.4 / 1.41.3 写死在字符串里），
③ "这两个包不必声明"这件事（`SearchBar.tsx:14-15`、`proposalDecorations.ts:44-46` import 的是
tiptap 的传递依赖 = 隐式依赖）。上一轮为治 NSIS 的 265 字符把布局改成 `node-linker=hoisted`
（`frontend-electron/.npmrc:6`）的那天，这四行必然断——而 hoisted 下 `node_modules/.pnpm/` 里
**只有 `lock.yaml`**。坏的方式还不是"少一个包"：vite 拿一个**目录路径**去 `fs.readFile`，
报出来是 ENOENT，读起来像依赖装坏了。

修法（改代码，不放宽判据）：

· `frontend-electron/package.json` 声明 `prosemirror-state: ^1.4.4`、`prosemirror-view: ^1.41.3`
  ——源码 import 的东西要有产地，三种布局都能解析，不必指路径；
· 撤掉 vite 的两条 alias 与 tsconfig 的两条 paths，各留一段"为什么撤"的注释；
· 锁文件跟着更新（`pnpm install --no-frozen-lockfile`）。⚠️ 顺带记一笔：本机 `CI=true`
  让 pnpm **默认走 frozen**，第一次 `pnpm install` 直接以 `ERR_PNPM_OUTDATED_LOCKFILE` 拒绝——
  这条环境差异本身就是这一族的亲戚（同一份命令在终端里与在 CI 里行为不同）；
· 本机 `rm -rf node_modules && pnpm install --frozen-lockfile` 对齐布局。中途还抓到一次
  **半新半旧**：就地转换装完，`.pnpm` 里残留 1086 条旧布局目录（干净装只有 1 条 `lock.yaml`）
  ——这正是本仓那句"半新半旧比没更新上贵"的现场。

自证两半（本机读数）：

| 判据 | 修前 | 修后 |
|---|---|---|
| `install_layout_hardcode_gaps`（新） | **4 条**：`tsconfig.json:28/31`、`vite.config.ts:15/19`（从 `HEAD` 那一版取的文件喂进去） | **0**，而撤稿注释里仍写着那个路径 ⇒ 不误报这一半也是读数 |
| `node_linker_layout_scan`（新） | **1 条**：声明 `hoisted` 而 `.modules.yaml` 记 `isolated`（`checked=1`） | **0**（本机对齐后 `checked=1`） |
| 干净安装 + 构建 | `/tmp/hoist-repro`：红，与 Windows 同一条 | `/tmp/hoist-verify`（新锁 + `--frozen-lockfile`）`✓ built in 20.78s`；本机 `✓ built in 26.28s` |

两条新判据的口径：

· **本机绿 ≠ 声明生效**——与"在盘上 ≠ 在库里"同一枚硬币的另一面。改了安装/构建配置的账，
  必须同时问一句"这台机器上装的那棵树是按新声明装的吗"，否则门禁那句 ✅ 检验的是上一代。
  读数口径与 `web_artifact_link_scan` 同族：**声明了而没装依赖**不红，但那句话必须念出来
  （`skipped ≠ passed` 的机器版：没证据 ≠ 一致）。
· **判据的射程必须遮注释**——解释撤稿的那段注释里就写着被撤掉的路径（这条律的先例是
  `_LINK_SUFFIXES` 那格的"行首是注释的一行不算链接"），今天是第二次兑现；行注释、块注释的
  **续行**、行尾注释三种形状各钉一次。

**并树复验（作者指定 rebase）**：推 gitee/dev 时被拒（非 fast-forward）——远端躺着别人那 2 条
（`26f0c02fb` 本地启动链路、`0382e4f96` `process.defaultApp` + `--no-sandbox`）。
先数差再决定：两边各 2 条、交点 `1489ccd02` ⇒ 用 `reset --hard` 退到并树前 + `git rebase gitee/dev`，
**并且用一条读数证明换法不改交付物**：`git diff --stat <并树那一发> HEAD` 为空。
他们的改动里有两件与本节直接相关：

· `frontend-electron/pnpm-workspace.yaml` 把 `electron` 从 `ignoredBuiltDependencies` 里**放回去**
  （它的 postinstall 负责下载 `dist/electron.exe`，跳过之后 `pnpm install` 看起来成功、
  `electron .` 报 "Electron failed to install correctly"）；
· 这会让锁文件的 settings 面变动 ⇒ 本机跑 `CI=true pnpm install --frozen-lockfile` 复验，
  念回来的是 **`Lockfile is up to date, resolution step is skipped`**（零解析、零版本漂移）。
  ⚠️ 这一条不是可选项：runner 那一步用的正是 `--frozen-lockfile`，settings 对不上它是**直接拒装**，
  而红会红在"装依赖"那一格，读起来像仓坏了。

并树后在干净树上重跑门禁：**十一格全 0、五套全部退出码 0、台账 171 不变**
（第十一格 = 本轮新加的 `✅ 前端安装面与声明对账（核过 1 个包的实际布局）`）。

欠账（下一发要拿的）：

1. `后端测试全套` 的 **FAILED 正文**（这次只贴回判不了栏）；
2. `curl` 桩那一格：本轮已把**能定位的现场**（`type -a curl` / `uname` / PATH 前三段 / 桩在不在 `-x`）
   取进 skip 理由里，并把语序换成"现场在前"——上一发那段 UTF-16 垃圾顶在最前，
   门禁每条 SKIPPED 只留 170 字，结果最没用的占满了预算、最有用的一个字没读到。
   ⇒ 下一次那一发应是一条就能定形的读数，而不是再猜一轮；
3. Windows 那 265 字符到底有没有被 hoisted 治好——这次红在构建，**还没走到 makensis**；
4. `PyInstaller 在 Windows 上`、mac runner 那一发、`target_commitish` 跨仓那一跳（原样欠着）。

### 第十二次拉取（2026-11-18）：三条别人代码进来，两条被既有判据当场抓住，一条留下 30 条红

作者定形：**拉取默认用 rebase**（本轮实际是 fast-forward——本地不多，无需换形状）。
进来三条：`ad6470e35`（Windows 数据目录改 `LOCALAPPDATA` + 启动期校验可写）、
`921a7144e`（本地形态未登录也绑定作品）、`6f255de90`（认证地址走 `.env.production` 构建期内联）。

**第一条被既有判据抓住，红话逐字点名**：`6f255de90` 为了让 `frontend-electron/.env.production`
能提交，在**根** `.gitignore` 加了一条 `!frontend-electron/.env.production` ⇒
`test_the_gitignore_holds_no_local_negations` 红：`又有人用反向豁免盖住病根而不是改它`。
病根是它上面那族**无前导斜杠**的裸模式（`.env.production` 在任意深度命中——与吃掉 `src/lib/` 的
`lib/`/`public`/`downloads/` 同一家族，见 v4.1 那条）。修法：这一族全部锚到仓根 + 撤掉豁免；
`/list` 那类"深层该挡的"本来就在下面按目录逐条列着。

影响面是**数出来的**（不靠印象）：全仓 8 个 `.env*` 逐条问"现在谁在挡它"——
`backend/.env`、`frontend-electron/.env`、`frontend-web/.env` 仍各自被**自己目录**的规则挡着；
`deepseek-harness/**` 被 `.gitignore:396` 那条目录规则挡着；`frontend-web/.env.production`
由它自己那条**带注释**的反选放行（先例形状，不在根文件里）；
`frontend-electron/.env.production` 从此不需要豁免就自然可提交；跟踪清单 4 个文件不变；
`git status` 没有新冒出来的未跟踪文件。两半自证：修前那条测试红 ⇒ 修后 2 passed。

**第二条是 30 条红，而且既不是尺子病也不是"新功能写坏了"**：`921a7144e` 在四个端点前加了
`_owner_or_local(db, current_user)`，其中三处写在 `try` **外面**——而那三处的注释写的恰恰是
"不影响打开 / 不影响创建 / 不影响导入"；`/import-txt` 那一处更写在参数校验**前面**，
于是"作品名称不能为空"那句 400 被一次 owner 查询抢走（本文件另一头写着那条规矩：
"有效性检查排在前面，不让新规则抢走更基础的那个错误信息"）。
本机全量读数：**12 failed + 18 errors**，指纹全是 `500: 'NoneType' object has no attribute 'query'`
（errors 全在夹具——那些夹具直接调端点协程，用 `db=None` 表示"未登录"）。

测试调用点**一个都没改**（25 处 `db=None` 原地留着）：改的是代码里那三处归位，`/list` 的 401
语义是正当的、没跟着放宽。⚠️ 这里有一条新口径：

> **注释写着"不影响 X"的代码，它的失败必须落在 `try` 里面。** 那句注释不是文档，是那条路径的契约；
> 把取 owner 写在外面，注释就在骗下一个读它的人。

配套的还有半条：`db=None` 这种占位参数表达的**前提必须写出来**——它这次没写，
所以它变假的那天 30 条一起红，而红话念的是 `'NoneType' object has no attribute 'query'`，离病灶很远。

**最贵的一笔账**：那 40 行产品语义进来时**没带任何测试**——"未登录也绑定到镜像用户"这件事
在全仓没有读者。补了两条产地（新模块 `backend/tests/local_db.py`：一座每次调用独立的内存库；
放独立模块而不进 `conftest.py` 是上一轮那个双执行坑，见 `target_read.py` 的理由）：

· `test_unauthenticated_local_create_binds_the_work_to_the_mirror_user`：未登录新建 ⇒ 绑定行落在
  镜像用户名下，且 `/list` 能把这部作品念回来（不再 401、不再空列表）；
· `test_binding_without_a_session_is_a_warning_not_a_failure`：没有会话 ⇒ 入口照成功**且必须留下
  那一行 warning**（把 `except` 改成 `pass` 会红在这里——不许拿沉默当通过）。

两次变异各杀在它自己的点上（读数）：

| 变异 | 结果 |
|---|---|
| 绑定条件改回 `owner = current_user`（= 撤掉新功能） | **2 红**：新语义那条（`development 形态未登录该落回镜像用户`）+ warning 那条（会话在、绑定成功 ⇒ 没有那行） |
| `except … : logger.warning(...)` 改成 `except Exception: pass` | **恰 1 红**：`绑定失败要么被静默了，要么喊了两遍：[]` |
| （第一版原样 = 取 owner 在 try 外） | 已经红过：**12 failed + 18 errors**，不必再造 |

**顺带第三条既有判据也兑现了**：`921a7144e` 留下一个未用 import（F401），而门禁的**台账格排在套件之前**，
所以本机先念到的是 `ruff:backend/app/api/endpoints/project.py|F401: 台账 0 → 现在 1`，不是那 30 条。
修的是代码（删那一行），不是台账——棘轮这一族的第三次兑现。

并树后的本机读数：门禁**十一格全 0、五套全部退出码 0、台账 171 不变**，全量 **2484** 收条目
（拉进来净 +3、本轮补 +2）、0 failed / 0 skipped；ruff 对本次四个文件 0 条。
📌 `test_global_paths.py` 那 7 条用的全是硬断言（含一句 `assert constants, "解析不到模块级常量，测试本身需要重写"`
的自证），没踩"读不到靶子就 skip"那一族——这条记为对方的正分。

欠账（在这一发之后新增的）：

5. 拉进来的 `ad6470e35` 把 Windows 数据目录改到 `LOCALAPPDATA` 并加了启动期可写校验：
   **这条今天只有 mac 读数**，`LOCALAPPDATA` 那一支与"目录不可用时说清是哪一个"都还没在真 Windows 上证过；
6. `6f255de90` 的 `.env.production` 构建期内联——**这一条本机已经结掉**（读数）：
   `dist/assets` 里 `auth.cosvast.com`、`www.cosvast.com`、`localhost:18888` 各命中 **1** 个 bundle，
   而 `src/api/auth-client.ts:19` 写的是 `import.meta.env.VITE_AUTH_API_BASE_URL || API_BASE_URL`
   ⇒ 生产构建里那个 `||` 兜底是被替换掉的死支，"发布机上没有 `.env` 就登录不了"这个形状不存在。
   还欠的只剩：**打包后**（electron-builder 把 `dist/` 装进包）那份 bundle 与本机这份是否逐字节相同——
   那要等一次真跑产出的 `.exe`/`.zip` 才能验，与"包里的后端二进制是哪个平台"同一格。

📌 另记一笔正分与一条待办：`.env.production` 里只有公开 URL、无密钥（逐行看过），
   所以它进公开发布面的构建产物不泄露凭据；但 `VITE_COMMUNITY_API_BASE_URL` 与
   `VITE_AUTH_API_BASE_URL` 现在是**同一个域名**（`auth.cosvast.com`），
   社区接口真是这个家还是临时借用，需要在下一次改认证面时说清——否则"社区"与"认证"两个名字
   指着同一个 host，下一个人会不知道哪个才是产地。

### 第十三次拉取（2026-11-18）：又一次 rebase；顺手把"发布面到底发出去没有"数成了读数

作者定形第二条：**拉取代码默认使用 rebase**。这一发它不是形式——本地那 3 条重放在别人的
`2293cb7f3` 之上，而**门禁跑到一半**再 fetch，又冒出第 4 条 `c7a41b2ad`。
按上一轮立下的顺序（变异验完 → commit → 干净树整跑），那一发读数**直接作废**：
`StopCommand` 停掉，rebase 完再整跑一次——不在一棵中途被改过的树上留任何数字。

**这条纪律本轮兑现了一次代价可见的自查**：中途停掉的不是"等它跑完再看"，因为那一发读数的
标题会是"并树后的本机读数"，而它脚下那棵树已经不是并树后的了。

进来第 4 条：`c7a41b2ad fix(auth)` —— 本地形态（`ENV=development`）**没有 token 也算本地用户**，
`get_current_user` 的无 token 分支由 401 改成 `ensure_local_user(db)`，症状是
"作品接口修好了，大纲/世界书又各报一次 401"（`POST /api/outline/entry` 那次画布拖动丢了）。
它自带 2 条测试（`test_local_auth_bootstrap.py`），复验读数：门禁**十一格全 0、五套全部退出码 0**，
全量 **2486 passed / 0 failed / 0 skipped**（2484 + 它带来的 2 条）。
下面那条封条进来之后，干净树整跑再念一遍：**门禁十一格全 0、五套全部退出码 0、台账 171、
2487 collected、0 failed / 0 skipped**（`efab792bb` 那一发）。

**但它留下的一处形状正是本仓反复记账的那个**：那句注释写着"这与 `_verify_token` 是同一档信任"，
而这"同一档"今天由**两处各写一遍**的 `if ENV == "development"` 维持。于是补一条封条把它们**对上**：
`test_local_mode_maps_no_token_and_a_stale_token_to_the_same_user`——本地形态下"无 token"与
"带一个旧的/无效 token"必须落在**同一个**用户、库里只有**一行**镜像用户。
症状写死在理由里：桌面端一登录就带上旧 token ⇒ 漂开之后是"**登录过的客户端反而 401、
没登录的照样能写稿**"，比这次还难查。

两次变异（本机实跑，退出码之外只念这一支）：

| 变异 | 读数 |
|---|---|
| 撤掉 `_verify_token` 的本地分支 | **2 failed**：新这条 + 作者那条 `..._ignores_the_token` |
| 只让**带 token 那一条**收紧（对某个 token 单独 401） | **恰 1 failed**：只有新这条；上面三条照绿 |

第二发是它存在的理由——各测一半的测试已经有了，把两半对上的只有这一条。⇒ 新口径：

> **注释里写着"这与 X 是同一档 / 同一处"的两份代码，必须有一条测试把它们的输出对上。**
> 两处各测各的绿灯不等于那条契约有读者；`bearer_from_authorization` 那条律说的是同一件事，
> 只是那里做的是"收进一处"，这里做的是"两处之间不许漂"。

顺带记一条**风险账（没改代码，因为不是这一发引入的宽度）**：`ENV` 的缺省就是 `development`
（`backend/app/core/settings.py:183`：`settings.get("ENV", "development", str)`），
所以这条放宽对"没显式设 ENV 的后端"默认生效。它没有把门开得更大——dev 形态下**带任意假 token
本来就能进**（`_verify_token` 那个分支一直如此），现在只是承认"不带 token 是同一个人"。
但由此多一条交付面前提：**云端部署必须显式设 `ENV=production`**，而这条今天只写在这个人的记忆里。
记为欠账 8。

**我上一发自记的那笔"三个 release commit 的 tag/Release 真实状态"结掉了**（三个远端逐个数过，
不靠印象；⚠️ 文档里的**欠账 2 是 curl 那一格，仍然欠着**）：

| 远端 | tag 事实 | 说明 |
|---|---|---|
| `gitee`（cosvast/novelai） | 当时有 `v1.0.0`、`v1.0.2`（annotated，peel→`244bae1e4`）、`v1.0.3`、`v1.0.4`（→`2293cb7f3`）；**没有 `v1.0.1`** ⇒ **那三个已作废，见下面那段** | 别人那三连跳只是版本号 commit + tag |
| `mirror`（Harrison-Yuan/NovelAI，跑 Actions 的那个） | 只有 `v1.0.0`、`v1.0.1`（→`d70729e`，坏 yml 那一发）；`main` = `03c0788`（旧镜像） | 三连跳**从未触发过 workflow**：workflow 听的是这个仓的 `v*` |
| `public`（Harrison-Yuan/NovelAI-public，产物发布面） | 仓本身 HTTP **200**；`releases/tags/v1.0.0…v1.0.4` 与 `tags/v1.0.0…v1.0.4` 共 10 次查询**全部 404** | ⇒ 到今天**一个对外发布都没发生过**，也没有残留要清 |

**因此冒出一条新的口径冲突，要作者点头才能往下走（欠账 7）**：`--release` 的 tag 名产地是
`frontend-electron/package.json` 的 `version`，现在是 **1.0.4**——而 gitee 上已经有一个 `v1.0.4`
指着 `2293cb7f3`。镜像那棵树里还多了本轮的四项修复（凭据接线、prosemirror/安装布局、
`.gitignore` 锚定、取 owner 归位）⇒ 若沿用 1.0.4 打 tag，**同一个数字就有两套内容**，
而 tag 说的恰恰是"这一棵树就是 vX.Y.Z"。两个选项：① 先把 version 推到 **1.0.5** 再发（推荐，
成本只是别人那两个 tag 变成历史噪音）；② 让 gitee 的 `v1.0.2/v1.0.3/v1.0.4` 作废（删远端 tag，
不可逆且影响别人本地）。**根因是版本号有两个产地**：别人的 `chore(release)` 三连跳与我们这条
`--release`。下一次真发之前需要定一个：**谁写 `package.json` 的 version，谁就是唯一的 tag 产地**。

**欠账 7 当场结掉（作者定形第三条：选 ② —— 作废 gitee 那三个 tag）**：

> **版本号与 tag 只有一个产地**：数字的家是 `frontend-electron/package.json` 的 `version`，
> 而把它变成 tag 的通路只有 `scripts/mirror_to_github.sh --release` 一条。手打 tag 从此不再打。

动手**之前**先证"这一步除了那句歧义之外伤不到别的东西"（与上一轮那条同族：给操作步骤之前
先验它能改变什么读数）——全仓（排除 `docs/`）grep `gitee`：命中的**只有注释与判据理由里的文字**，
没有任何脚本或 workflow 读 gitee 的 tag（`release.yml` 监听的是**镜像仓**的 `v*`）；
`release_gate.py` 里与 tag 有关的那一格（`release_tag_trigger_gaps`）读的是 **workflow yml 的 `on:` 段**
而不是 `git tag` ⇒ 删这三个 tag **不改变任何本机或 CI 读数**，它唯一能改的就是那个数字的归属。

三个对象**先留下找回的把手**（不可逆动作必须写清怎么回去）：`v1.0.2` = annotated 对象 `3aae41c8e`
（peel → `244bae1e4`）、`v1.0.3` = `5543b9612`、`v1.0.4` = `2293cb7f3`（后两个是 lightweight）。
`git for-each-ref --points-at` 的读数：三个 commit **都没有分支 tip 指着**，但它们都是
`c7a41b2ad` 的**祖先**（在 dev 的历史里）⇒ 删 tag 一个 commit 都不丢，找回只要
`git tag v1.0.4 2293cb7f3 && git push gitee v1.0.4`。

执行读数：push 回显 `- [deleted] v1.0.2 / v1.0.3 / v1.0.4`；回读 `git ls-remote --tags gitee`
**只剩 `v1.0.0`**；本地那三个同名 tag 一并 `git tag -d` 清掉（远端已无、本地留着就是第二个家）。

⚠️ **一条本机验不了的边界**：gitee 开放 API 匿名查 `repos/cosvast/novelai/releases` 与 `/tags`
都是 `{"message":"Not Found Project"}`，网页 `…/releases` 是 403「你的访问受限」⇒
**无法证明 gitee 网页端没有残留的 Release 条目**。谁若在那儿手工建过 Release，它挂的 tag 现在没了，
需要登录网页扫一眼（这一条我只能在"我看不见的地方"打勾之外留着）。

由此下一发的形状定了：`version = 1.0.4` 现在**没人占**，`--release` 打出去的 `v1.0.4`
将是这个数字唯一的内容声明，而且它是四项修复（凭据接线、prosemirror/安装布局、`.gitignore` 锚定、
取 owner 归位）进来之后的那一棵树。仍然开放的是**镜像那个 `v1.0.1`**（→ `d70729e`，坏 yml 那一发）
怎么处置——它是失败读数的路标、不是一句版本号声明，我倾向留着，但那是你的仓。

**仍然欠着的读数**（下一发要作者贴的；编号继续用上面的 7、8，这三条不另立账）：

· 那发 main 触发的 Actions 里 `后端测试全套` 的 **FAILED 正文**（第十一次只贴回 4 条 SKIPPED，
  UTF-16 垃圾把正文挤断了）——Windows 上那 12 条红与本机已修的 `db=None` 那族是否同因，今天未证；
  这条就是**欠账 1**，还压着；
  ⇒ **第十五次结**：正文第一次整串拿回来（`总量：4 failed … ;; 点名 1 组：…×4｜四个名字`）。
  而念出来的不是当年那 12 条——是 W 组那四条"真跑 bash"的，根因是**拿错工具**（见第十五次那节）。
· curl 桩那 2 条"判不了"（= **欠账 2**）：本轮把可定位现场（`type -a curl` / `uname` /
  PATH 前三段 / `-x` / `ls`）取进了 skip 理由并排在最前，下一发那一栏应当够定形；
  ⇒ **第十五次结（定形完成）**：那一栏念出的是 `Windows Subsystem for Linux has no installed distrib…`
  ⇒ 病定在 bash 上而不是 curl 上；换用真 bash 之后这一族下一发应当从"判不了"变**真跑**（届时才算真结）。
· 修完 yml 之后 `RELEASE_PAT` 的**真写入**与 tag 触发的整链（本机只能验形状）。

### 第十四次（2026-11-19）：第一次 tag 真发出去了；红**仍然没点名**——这一回的锅是自家读数窗口

**发射读数**（`3a37ba7c0` 那棵树，含别人今早进来的菜单跟随语言那一改）：

| 项 | 读数 |
|---|---|
| 发射前门禁 | 十一格全 0、五套全部退出码 0；`main.js`/`locale.js` 各过 `node --check` |
| `--release` 取的 tag 产地 | `frontend-electron/package.json` 的 `version = 1.0.4` ⇒ `v1.0.4`（与产物名同源，脚本没有手打第二个号） |
| 镜像仓 | `main`：`6dcc164 → 98e3f9a`；tag `refs/tags/v1.0.4 = 98e3f9a`（我另跑一次 `ls-remote` 独立回读，不只信脚本那句） |
| 发布面 `NovelAI-public` | 发射瞬间 `releases/tags/v1.0.4` 与 `tags/v1.0.4` 仍 **404**（两台 runner 刚起跑，还没往外写） |
| 附带发现 | 推之前镜像仓的 `v1.0.0`/`v1.0.1` **已不在远端**（别人清的，我这一发只新增）⇒ 挂着那笔"`v1.0.1` 处置"自动结掉 |

**作者贴回来的读数**（`后端测试全套（退出码 1）`）露出的是这些：
`json.dump(foreshadowing.dict(), …)` / `tests/test_project_flows.py::test_reimport_same_name_reuses_identity` /
`watch_service.py:144: RuntimeWarning: coroutine … was never awaited` / 三条 `SKIPPED` 理由 /
`SKIPPED [9] tests\test_windows_delivery.p…`（又断在这里）。

**定性：这一次读不到正文不是粘贴的锅，是我们自己那把尺子的锅。** 证据就在读数里——
整串用 ` / ` 分隔，那是 `suite_tail` 的**兜底分支**（"捞不到可点名的行 ⇒ 最后十二行"），
也就是说 `_NAMED_FAILURE_RE` **一条都没捞到**。根因和第十次那笔账一模一样，只是换了个面：

> `-q -rs` 的 short summary 只列 `SKIPPED …`，**不会**产生 `FAILED 文件::测试 - 原因` 这种行；
> 而点名那一族行只认 `FAILED/ERROR/not ok` 开头 ⇒ 一轮真红退回"最后十二行"，
> 里面全是 warning 与 SKIPPED。**上一轮我给 SKIPPED 补了产地（`-rs`），却没给 FAILED 补——同一枚硬币只翻了一面。**

修法三处（`scripts/release_gate.py`）+ 一条新判据：

| 改动 | 为什么 |
|---|---|
| 命令 `-rs` → **`-rsf`** | 给 `FAILED ` 行造产地。⚠️ 必须是**一个** `-r`：先写 `-rs` 再补 `-rf` 会**覆盖**（`-r` 收的是字符集，不是开关），那样 SKIPPED 那一栏反而永远消失 |
| 红读数最前加**总量**那一维（`总量：1 failed, …`） | 它以前混在 `收尾` 三行里，一旦被 `_NAMED_TAIL_CHARS` 截掉就等于没说；而"一共红了几条"恰是决定下一轮要不要动尺子的那个数 |
| `suite_tail` 认 **FAILURES 段标题**（`___ 测试名 ___`）作为第二层产地 | `f` 哪天不生效（旧 pytest、别处 addopts）时还能点名，而不是退回全是 warning 的十二行 |
| 新格 `test_a_real_failure_gets_named_by_the_gate_reading` | **不喂手写样本**：拿门禁表里那串真参数去跑一个真会红+真会跳的探针，再验 `FAILED ` 行有没有、名字有没有被点到、总量在不在最前、以及抠掉 `FAILED ` 行之后第二层产地还在不在 |

**这一发我自己踩了四个坑，全部记在这里**（都是同一族：按想象中的形状写，而不是先拿真输出）：

| 坑 | 怎么暴露的 |
|---|---|
| 写成 `-rs -rf`（以为两面旗叠加） | **被新格子当场念红**——它报"stdout 里没有一行 SKIPPED"，把上一轮那格也带红 |
| 总量行写成"必须带 `=+` 装饰" | 新格子红在 `没数到总量那一行`：`-q` 打的是裸的 `1 failed, 1 passed in 0.04s`，**不带装饰**（我拿非 `-q` 的形状当了通用形状） |
| 第二层产地只断"名字在读数里" | 撤掉段标题那一层后**它仍然通过**——兜底的最后十二行里恰好印着 `def test_the_one_that_is_red():` 那行源码 ⇒ 假绿。改成断**来路**（读数必须自报"取自 FAILURES 段标题"）才咬得住 |
| 撤销变异用 `git checkout -- scripts/release_gate.py` | 把同一文件里**三处未提交改动一起冲掉**（我花了一轮才发现文件回到 HEAD）。口径：**变异之前先 commit**，或精确补丁撤销；不许对整文件 checkout |

三次变异读数（本机实跑）：拆成 `-rs -rf` ⇒ 本格 + 上一轮那格**一起红**；撤段标题兜底 ⇒ 红在那条断来路的断言上；
把总量写回"带 `=+`"⇒ 红在 `总量：没数到…`。改完的读数：`ruff` 0 条，`test_windows_delivery.py` +
`test_release_gate.py` **193 passed**。

**另一件事：桌面端"mac 不弹"定性完了，跟签名没关系。**

| 那条门 | 里面做什么 | 弹不弹桌面端 |
|---|---|---|
| `bash backend/start-dev.sh` | 清端口 →（有 `auth-service/` 才起）→ **只有 uvicorn** | ❌ 从来不启动 Electron（脚本第 150-151 行自己就写着"前端开发：cd ../frontend-electron && npm run dev"） |
| `pnpm dev`（仓根，README 第 53 行的正门） | `concurrently "dev:vite" "dev:electron"`，`dev:electron = wait-on http://localhost:5888 && electron .` | ✅ 实测弹（进程 38998/39611，DevTools 连上） |
| `pnpm dev:frontend` | 同上但 `ENABLE_AUTO_BACKEND=false`，后端自己管 | ✅ 现在这副能用的就是它 |

对照读数（同机、同 shell、同用户）：我从 shell 直接起 uvicorn ⇒ `Application startup complete`（`ensure_user_data_dirs()` 那个写探针过了）；
Electron 通过 `uv run` 拉的子孙进程 ⇒ `用户数据目录不可写：~/.novelai/projects（[Errno 13] Permission denied: '.write-probe-39026'）`。
**边界**：这条只在 agent shell 里成立，没在作者的终端复现 ⇒ 更像**尺子的上下文**（无 GUI 会话归属），不是机器的病。

两条我写下又收回的嫌疑（记着，免得下一个人再捡）：
· `localhost`→`::1` 而 vite 只听 127.0.0.1 导致 `wait-on` 干等 ⇒ **收回**（实测 vite 听 `127.0.0.1:5888`、Node 22 首选 `127.0.0.1`、`wait-on` 过了）；
· `node_modules/electron` 未签名 ⇒ **收回为病灶**：这台是 **x64 mac**，@electron/get 的 ad-hoc 重签只对 Apple Silicon 做，**x64 的 dev 壳本来就不签名**；签名是打包期由 electron-builder 用 `CSC_*` 在 runner 上做的事。同一条 `node_modules` 还被 `frontend-electron/.gitignore:11` 挡着、镜像清单来自 `git ls-files`（821 个文件）⇒ **本机那份 electron 与 release 产物无关**。

> ⇒ 又一枚本口的律：**读数为真不等于归因为真**。三条同向的噪音（写缓存失败、钥匙串 `userCanceledErr`、EACCES）
> 撑不起一个结论——撑得起的只有"同一台机器上换个上下文再量一次"。

新增欠账：

9. `frontend-electron/.npmrc` 里那行 `ELECTRON_MIRROR=http://npm.taobao.org/mirrors/electron/`：**跟着仓库上 runner**，
   而今天**实测不生效**（`.modules.yaml` 的 `pendingBuilds: []` ⇒ electron 的 postinstall 跑完了；那个域名今天 `HTTP 404`，
   真按它下载必装不上）。所以它是"写了不生效"的死配置 + 一个埋在 release 通路上的陷阱（哪天键名被认，runner 就去 404 的域名下载）。
   删它要连着复验一次 `CI=true pnpm install --frozen-lockfile`。
10. **由语言驱动的原生菜单在全仓没有读者**：`appMenu` / `buildMenuTemplate` / `installMenu` 在 `backend/tests` 里零命中
    ⇒ `3a37ba7c0` 那行 `label: locale.dict().appName` 写错了不会有任何判据红。
11. `pnpm dev` 那条 `wait-on http://localhost:5888` **没有超时也不报错**（vite 不在就永远干等），而它的 `killPort(18888)`
    会**静默吃掉使用者自己起的后端**（本轮作者的 `start-dev.sh` 后端就这么没了，日志里只有一句"已清理"）；
    还有一个现场：停掉 `pnpm dev` 之后有一个 Electron **被 launchd 收养没死**（PID 39321，PPID 1），要手工 kill。

**下一发要拿的**：这一发的正文已经拿不回来了（跑的是旧尺子）。要么①作者去 Actions 把那一步的 `FAILURES` 段
与末尾 `N failed, M passed` 人肉念回来，要么②**在新镜像上 `workflow_dispatch` 一次**（main 触发、`publish=never`，
不对外）——新尺子会把红点到名。

### 第十四次的第二口（2026-11-19）：官网与桌面交付**彻底剥离**——以及这笔移交到底变窄了什么

起因是作者一句追问：**「我看打包还装官网依赖是什么意思？我们的官网单独部署前端，不需要打包在软件中吧？」**
他是对的，而且四条读数都站在他那一边：

| 取证 | 读数 |
|---|---|
| 官网有没有被打进安装包 | `build.files = ['dist/**/*', 'electron/**/*', 'package.json']`、`extraResources = ['../backend/dist/novelai-backend']`，整个 `build` 配置里 `frontend-web` 字样 **0 次** ⇒ 从来没打进包，也以后不该 |
| 那两步安装存在的唯一理由 | `scripts/release_gate.py:405` 那一格 `("官网产物构建…", pnpm run build, FRONTEND_WEB)`——门禁的检查表里有两条 `pnpm run build`，runner 少装一边就一个包都不出 |
| 门禁还在官网树里跑别的吗 | 没了：eslint 只在 `FRONTEND`（`:326-330`），其余全是不起子进程的静态对账 ⇒ **拆干净是可证的**，不是"大概不依赖" |
| 除了桌面门禁，还有谁构建官网 | `.github/workflows/` **只有 `release.yml` 一条**；`backend/docker/docker-compose.prod.yml:198` 那个 `frontend` 服务写的是 `context: ./frontend`——**该目录不存在**（老名，已改 `frontend-web`）⇒ 那条"服务器形态的官网部署"今天是死的 |

**改动四处**（作者定口径：官网前端直接部署在服务器上，与打包无关）：

| 落点 | 改了什么 |
|---|---|
| `scripts/release_gate.py` | 撤掉「官网产物构建」那一格；原位留下死因与今天谁 owns（历史那笔 2026-10-19 的账**就地标注**、不改写） |
| `.github/workflows/release.yml` | `windows` / `macos` 各删一步「装官网依赖（按锁）」；`cache-dependency-path` 从两行块收成 `frontend-electron/pnpm-lock.yaml` 一行 |
| `test_release_gate.py:654` 那条封条 | **翻了个面**：原先要求 `>= {"FRONTEND", "FRONTEND_WEB"}`，现在要求 `== {"FRONTEND"}` 且**任何一格都不许 `cwd=FRONTEND_WEB`** |
| `test_windows_delivery.py` 新增 | `test_the_desktop_build_jobs_do_not_install_website_dependencies`——反面钉"不许再装官网"、正面钉"桌面端自己的 install 每台都在且按锁" |

三发变异（本机实跑，各咬在各的点）：

| 变异 | 读数 |
|---|---|
| 把官网那一格塞回门禁表 | **2 红**：翻面的那条（`多一条就是把官网的故障域并回来`）+ 倒推的那条（`frontend-web 只在 0 台构建机上装了`）⇒ 两条互补，不是重复 |
| 把「装官网依赖」加回 yml | **恰新封条红**，`test_ci_installs…` 保持绿（它只管"门禁要的你必须装"，不管"多装"）——这个不对称正是第二封条存在的理由：**没有它，加回来的那一行没人拦** |
| 反向：抹掉 windows job 自己的 `frontend-electron` install | **2 红**（新封条的正面那半 `不许把『没装官网』读成『什么都没装』` + 倒推那条）⇒ 封条不会因为靶子消失而假绿 |

⚠️ **新封条只看非注释行**：`release.yml` 现在满纸都在讲"原先有一步装官网依赖"，那是必须留下的道理；
拿全文判 substring 就会**红在自己写的道理上**（本仓那条律的又一次兑现，形状与 `windows_workflow_gaps` 同一族）。

**这笔移交变窄了什么，写在脸上**：从今天起，**在官网被真正部署那一刻之前，没有任何自动通路会跑官网的构建**。
昨天它是桌面交付的一环（每次 tag 都验一遍，代价是官网坏了挡安装包）；今天它只在部署侧的 `docker build`
里验——**比昨天晚一步，但它落在真正要发布官网的那个动作上**。作者承担这笔账，我不假装它没变窄。

⇒ 新增欠账 **12**（比看起来要紧）：`docker-compose.prod.yml` 那个 `frontend` 服务的坏 context 现在成了
"官网构建唯一可能的自动读者"缺位的原因。要么把 context 指到 `frontend-web`、要么删掉那段服务声明，
两者都是**部署面判断**，等作者定；定完之后，欠账 12 才有结法（顺手还能把官网构建放回一条**自己的**通路上，
而不是放回桌面交付里）。

复验：三条封条 + `ruff` 全绿；`grep frontend-web` 在 yml 执行面 **0 命中**（只剩注释）。

### 第十四次的第三口（2026-11-19）：新尺子第一发就逮到我自己的漏改；外加两条读数口径的折价

**逮到什么**：`12010f9bb` 提交后在干净树整跑门禁，exit=1，用的正是刚修好的那面读数窗口——

```
❌ 后端测试全套（退出码 1）：总量：1 failed, 2488 passed, 600 warnings in 405.47s ;;
点名 1 组：tests/test_release_gate.py×1｜test_the_gate_builds_the_website_too｜
AssertionError: 门禁没有构建官网这一步：['依赖锁与声明同步…','后端测试全套','前端产物构建…','前端纯函数测试']
```

我上一轮改剥离时只做了"删掉那一格"，**没有把要求它存在的那条封条一起删/翻**——而这条封条的函数名里
不含"官网构建"四个字，我 grep 时找的是断言文本，于是把它当成夹具放过了。
这条红是**修尺子的直接回报**：上一版的兜底十二行只会捞到一堆 warning，这一版点名到函数、还带上总量那一维。

**改法**：`test_the_gate_builds_the_website_too`（`test_release_gate.py:788`）**整条重写并改名**为
`test_the_website_build_is_owned_by_its_dockerfile_not_by_the_desktop_gate`，钉三件事而不是"门禁里有这一格"：
① `frontend-web/Dockerfile` 里那条 `RUN pnpm run build` 仍在（官网构建仍有人 owns）；
② `frontend-web` 的 `build` 脚本必含 `tsc` 与 `vite build`——**这一条是病灶本体**：2026-10-19 那次
官网 23 个 import 悬空、`tsc -b` 退出码 1 而照样"绿着过去"，靠的正是构建里没有类型检查；
③ 门禁侧零格 `cwd=FRONTEND_WEB`。
⇒ 剥离之后这条判据没有失声，只是换了产地：从"桌面门禁"挪到"官网自己的 Dockerfile + 自己的脚本"。

**顺手订正三处现在时假话**（`五套/五步`→`四套/四步`）：`scripts/release_gate.py:363` 的 docstring（并写明
数量写在这里就是为了让下一次剥离的人一起改倒推封条）、`backend/tests/target_read.py:52`、
`backend/tests/test_frontend_bible_routes.py:26`。另把 `release_gate.py:197` 那句
"`gate_test_suites` 五条命令"改成"那几条命令"——它是嵌在历史事故叙述里的一个计数，改成不带数字就不必伪造历史。
**历史读数行一律不动**（`test_release_gate.py:29/659/793`、`test_windows_delivery.py:453`、
`release_gate.py:398/404` 与台账里所有"门禁五步全绿"都是那一刻的真读数，改它们等于毁证据）。

**两条读数口径的折价（写给下一个我，别当新事实引）**：

· **pnpm 版本**：仓库声明是 `frontend-electron/package.json` 的 `packageManager = pnpm@9.7.0+sha1.8f12c476…`
  （`frontend-web` 同），runner 走 `pnpm/action-setup@v6` + `package_json_file` ⇒ **作者本机的 9.7.0 才是对的**；
  我的 shell 里那个 10.15.0 是 corepack 在**仓根**（根 `package.json` 没有 `packageManager`）自己挑的。
  ⇒ 本轮凡是经 `pnpm install` / `.modules.yaml`（含那句 `pendingBuilds: []`）取得的本机读数，**折一半看**，
  不得用作 release 结论。⇒ 记为**欠账 13**：在 `frontend-electron` 里让 corepack 按 `packageManager` 真起 9.7.0，
  把 `pnpm -v` 与一次 `CI=true pnpm install --frozen-lockfile` 的读数重取一遍（这一条与欠账 9 是同一次动作）。
· **corepack 擅自改文件**：`pnpm -v` 会往根 `package.json` 写一行 `packageManager`。本轮真发生过一次，
  我用 `git checkout --` 撤了（当时未提交、无其他改动，所以安全）；此后我这一侧所有 pnpm 调用都带
  `COREPACK_ENABLE_AUTO_PIN=0`。**这条与"变异前先 commit"是同一族**：工具会替你改工作区，未提交的改动经不起一次撤销。

**整跑读数**：第一次整跑（`f6a290cb5`）exit=1，点名的就是上面那条漏改的封条；改完提交后**那一发不算数**——
我在它跑到后端套件的过程中还在编辑本文件，"✅ 工作区干净（要打包的这棵树对应一次真实的 commit）"那句
在跑完之后已经不成立。所以重跑一发：**树 = `6b84c7665`，门禁十一格全 0、四套全部退出码 0（`uv lock --check` /
后端全套 / 前端 build / 前端纯函数），全量 2488 passed、本机 0 skipped，台账 171 不变**。
（这一段本身是 docs-only 的补记，不再重跑整条门禁——写明白是为了不假装它对应一次新的整跑。）

### 第十五次（2026-11-19）：v1.0.4 的 Windows 正文回来了——那四条红的是"拿错工具"，不是脚本坏了

作者贴回的读数（**新尺子第一次在真机上兑现**，三维全在）：

```
后端测试全套（退出码 1）：总量：4 failed, 2473 passed, 11 skipped, 599 warnings in 387.72s (0:06:27) ;;
点名 1 组：tests/test_windows_delivery.py×4｜test_a_non_ascii_character_after_a_variable_is_swallowed_into_its_name,
test_the_artifact_reconciliation_is_judged_by_running_it, test_every_bash_step_in_the_workflow_parses_as_bash,
test_every_ci_script_in_scripts_dir_parses_as_bash｜
AssertionError: 修好的写法在那台 bash 上没念对：stdout="W\x00i\x00n\x00d\x00o\x00w\x00s\x00 \x00S\x00u\x00b\x00s\x00y\x00s\
…;; 判不了 3 条（skipped ≠ passed）：… SKIPPED [9] tests\test_windows_delivery.py:639:
curl 桩没被这台 bash 认出：Windows Subsystem for Linux has no installed distrib…
```

**两笔账当场结掉**：

· **欠账 1 结**——正文第一次拿得回来，"总量 / 点名到名字 / 收尾"三维各占一格，谁也没替谁。
  上一轮那两处修（`-rsf` 的 `f`、把总量前置）就是为了这一刻，兑现了；
· **欠账 2 结**——curl 那 9 条"判不了"第一次念出**可定位现场**：那句 `Windows Subsystem for Linux
  has no installed distributions`。上一轮我把现场（`type -a curl` / PATH 前三段 / `-x` / `ls`）
  挤进 skip 理由最前面的做法是对的，这一发正是它把病定住的。

**定性**（四条红 + 那 9 条 skip 是**同一件事**）：

| 现象 | 判读 | 强度 |
|---|---|---|
| 四条全在 `test_windows_delivery.py`，且断言原文一律是"真跑 bash 的结果不像预期" | 不是四种病，是一个共同前提没了 | 读数 |
| `stdout` 是 `W\x00i\x00n\x00…`（UTF-16LE 的 ASCII 串按 utf-8 解码的形状），内容是一句 WSL 消息 | 那台机器 PATH 上**第一个** `bash` = `C:\Windows\System32\bash.exe`（WSL 启动器），镜像里没装发行版 ⇒ 它不执行任何脚本，只打这一句话 | 读数 + 一处形状推断 |
| `curl 桩没被这台 bash 认出` 的 `command -v curl` 也念出同一句话 | 同一个桩，另一族判据撞的同一面墙 | 读数 |
| 但**打包那一步的 bash 是真的**：`后端测试全套` 这一格本身是 `build-electron.sh` 第一步叫起来的，它叫起来了才有上面这串读数 | `shell: bash` 里 `bash scripts/*.sh` 解析到的是 MSYS 自己的 `/usr/bin/bash`（子进程 PATH 里它排在前面），与 Python `subprocess(["bash"])` 走 Windows PATH 命中的不是同一把 | **推断**，但产地是读数，不是想象 |

⇒ 所以病灶是"**判据拿错了工具**"，四条红全打在环境上而脚本一个字没错。按本仓那条律：
判据不许红在自己拿错工具上——但也不许因此读成通过。改法分两头：

| 落点 | 改了什么 |
|---|---|
| `scripts/release_gate.py` | 新增 `gnu_bash_from`（按 PATH 顺序取第一把真 GNU bash，问不到 ⇒ None，**不退回桩**）与 `bash_lane_gaps`（"PATH 第一个是谁"单独成格，是诊断不是出路）；`collapse_nuls` 两种 NUL 形状都折；单组时正文宽度放宽（`_NAMED_SINGLE_GROUP_CHARS`） |
| `backend/tests/test_windows_delivery.py` | 八个真跑 bash 的执行点全部改走 `_bash_or_skip()`；问不到 GNU bash 的那台机器 ⇒ **skip 且念出候选清单**，环境缺前提由 `test_the_bash_this_lane_runs_is_a_real_gnu_bash` 红（那条不 skip）；`_machine_note` 从三维加到五维（行尾 / 版本 / PATH 第一个 / 候选数 / 选用哪把） |
| 封条 | `test_no_judgment_borrows_the_first_bash_on_path_anymore`：本文件里不许再出现"直接向 PATH 要 bash"的写法。**这条本机永远绿**，它存在的理由恰恰是"本机绿看不见接线被改回去" |

**本轮我自己欠的两笔（都记下来，别再捡）**：

1. **夹具按想象中的输出形状写**——第一版 `collapse_nuls` 只折真 NUL 字节，于是
   `assert "\x00" not in 读数` **恒真**，变异 M2（把折叠整个撤掉）杀不掉。真读数里的 NUL 是
   pytest **repr 过**之后的 `\x00` 四个字符（作者贴回的原文正是这种形状）。
   ⇒ 修成两路都折 + 三个产地（点名 / 判不了 / 收尾）各喂一份真形状 + 一条"普通文本一字不许动"的止。
   这是同一格第二次念到那条律：**手写夹具必须抄真输出，不许抄我想象中的输出**。
2. **变异撤销又用了 `git checkout -- 整文件`**（同一条律第三次踩），把刚写好、**还没提交**的那条封条一起冲掉。
   ⇒ 顺序只能是：写完 → 提交 → 变异 → `git checkout` 回到那颗 commit。

**变异读数**（各咬各的点）：M1 撤正文折叠 1 红 / M2 只折字节不折 repr 2 红 / M3b closing 不折 1 红 /
M7 判不了那栏不折 1 红 / M9-M11 三个兜底产地各 1 红 / M4 宽度恒窄 1 红 / M5-M6 `bash_lane_gaps` 两个方向各 1 红 /
W3 一处执行点退回裸 bash 1 红。
⚠️ **一处杀不掉，记为边界不假装全杀**：W5（把执行点下限从 7 改成 0）不红——那是人工阈值，不是读数。
真正咬人的是 `offenders == []` 那半条（W3 杀得掉）。

⇒ 新增**欠账 14**：`release.yml` 里 `run: bash scripts/*.sh` 那几步用的是哪一把 bash，今天仍是**推断**
（上表第三行）。结法不需要新代码——下一发 tag 的 `_machine_note` 会把候选清单与选用念出来，那一发才算证。

**下一发 Windows 应当读成什么**（写在这里，读回来对账）：那四条不再红；变量吞字节那一格按第八次的读数仍会
skip（Git Bash 不吞 ⇒ "这台机器判不了"，理由带着版本与选用）；curl 那 9 条应从"判不了"变成**真跑**；
于是 Windows 才第一次走到 `makensis` / electron-builder——那正是还压着的**欠账 3**。

**第三发的号（作者定：升 `v1.0.5`）**：`v1.0.4` 这个号今天已经对应过**两颗**镜像 commit
（`98e3f9a` 与 `7ec71f8`），再原地打第三次，"这发对应哪棵树"就只能靠 reflog 查。发布面 `releases` 是 `[]`
⇒ 升级号对外没有任何人构成断裂（没人装着 1.0.4）。版本号只有一个产地
（`frontend-electron/package.json` 的 `version`，tag 名、产物名、Release 标题都从它算出来，
封条在 `test_windows_delivery.py` 的 mirror 那一组：脚本里出现手打的 `v\d` 就红）。
本次读数：`version = 1.0.5 ⇒ tag 将是 v1.0.5`。

### 第十五次的第二口（2026-11-19）：第三发出去了，号与 commit 第一次一对一

| 项 | 读数 |
|---|---|
| 发射前门禁 | 树 `76b1f2c06` 干净树整跑：**13 ✅ / 0 ❌ / 2 ⚠️，GATE_EXIT=0**（上一发 `dd4befae6` 同样全绿，两发的差别只有版本号那一行） |
| 号与 commit | `frontend-electron/package.json` `version=1.0.5` ⇒ tag `v1.0.5`；镜像 `main` 由 `7ec71f8` → **`f325ed1`**（forced update：单 commit 镜像本来就没有 fast-forward 可言），`refs/tags/v1.0.5 = f325ed1` ⇒ **一个号第一次只指着一颗 commit** |
| 源仓落地的间接→直接读数 | `git ls-remote gitee refs/heads/dev` = **`76b1f2c065…`**（这一回是**直接**读远端，不再只靠 reflog 那句 `update by push`） |
| 交出去的内容 | `821 个文件 / 16M`，脚本原话：`🧼 这份内容与源仓 HEAD 逐字节相同：镜像可以直接对上 76b1f2c06 那次 commit` |
| 发布面 `NovelAI-public` | 发射瞬间、+8 分钟、+18 分钟三次匿名回读：`releases` 恒 **`[]`**，`releases/tags/v1.0.5` **404** ⇒ 还没有产物落对外面（两台 runner 仍在跑，或又红了——本机读不到私有仓的 Actions，`/actions/runs` 匿名 404） |
| 预检那一步 | `✅ 预检通过：821 个文件，没有规则与库打脸的东西，也没有凭据形状的文件`——**这是文件形状预检，不是门禁**：别把它读成"门禁在推之前跑过了"（门禁跑在 runner 上 `build-electron.sh` 的第一步） |

⚠️ **旧号 `v1.0.4` 仍然挂在镜像上**（指向 `7ec71f8`）。今天它的害处只有一个：
谁再推 `v1.0.4` 会又触发一次那条 workflow，产出一包与"1.0.4 的正文"对不上的东西。
删远端 tag 是**不可逆且对外**的动作，所以这里不动，等作者定；定完之后本行才有结法。

⚠️ **别把 gitee 那笔"删 tag 不丢 commit"的结论搬到镜像上来——两边形状不同**（现查的读数）：
`ls-remote` 上镜像只有三个 ref（`main=f325ed1`、`v1.0.4=7ec71f8`、`v1.0.5=f325ed1`），
而第一次那发 `98e3f9a` **已经没有任何 ref 指向**（main 两次强推之后）；镜像 commit 又是在临时 staging 树里造的，
**本地仓里根本没有这些对象**（`git cat-file -t 98e3f9a / 7ec71f8 / f325ed1` 三个都念 `Not a valid object name`）。
⇒ 所以在这里，tag **就是**唯一的出处：删 `v1.0.4` 就等于让 `7ec71f8` 那棵树只剩 GitHub 未 GC 的物件。
"这一发对应哪棵源仓 commit"倒是安全的——那句写在镜像 commit 的说明里（`源仓 76b1f2c06…`），
而源仓的历史在 gitee，不在这里。

### 第十六次（2026-11-19）：v1.0.5 第一次跑到「发布」那一步，红在发布面是个空仓上

作者贴回的 Windows job 读数（`步骤 3/3: 打包 Electron 应用` 那一段，`electron-builder 25.1.8`）：

| 读数 | 它证明了什么 |
|---|---|
| 这一发的位置是**步骤 3/3**，而 3/3 之前是「发布门禁」（`build-electron.sh` 的第一件事） | **门禁第一次在真 Windows runner 上 exit 0** ⇒ 上一轮那个"PATH 第一个 bash 是 WSL 启动器"的修法兑现了。`欠账 14` 的这一半也被顺带证掉：脚本真在执行（它念出了 `产物目录: /d/a/…` 与 `publish: always（产地 ELECTRON_BUILDER_PUBLISH）`——`echo` 出来的，不是配置里读的） |
| `packaging platform=win32 arch=x64 electron=33.4.11` → `building target=nsis file=dist-electron\AINovelEditor-Setup-1.0.5-x64.exe` → 现场下载 `nsis-3.0.4.1.7z` | **欠账 3 结**：`makensis` 那一族今天第一次真的被执行（不再是"本机产不出、只能推断"）。文件名里的 `1.0.5` 与版本号同源 |
| `signing with signtool.exe … no signing info identified, signing is skipped signHook=false cscInfo=null`（后端 exe、主 exe、elevate.exe 三处） | 未签名 = 作者定形过的合法态（出内测包）。这一维从此有读数，不用我再说"大概是未签名的" |
| `publish: always` ⇒ `ELIFECYCLE Command failed with exit code 1`，栈顶是 `PublishManager.awaitTasks` / `builder-util-runtime/src/httpExecutor.ts:30 createHttpError`，dump 的是一段 **GitHub API 响应头**（`server: github.com`、`x-ratelimit-limit: 5000`、`remaining: 4999`、`used: 1`） | 红**不在构建**，在最后那一步"发布"。而 `limit=5000 / used=1` 说明这次请求**带着一个被接受的认证 token**（匿名是 60/小时）⇒ **不是"没配 token"**，也不是限流 |

**定性（不靠那行被截掉的 statusCode，靠独立读数）**：

```
GET /repos/Harrison-Yuan/NovelAI-public/git/refs   → 409 {"message": "Git Repository is empty."}
GET /repos/Harrison-Yuan/NovelAI-public/tags       → 200 []
仓本身：private=False, size=0, default_branch="main", created_at=2026-11-16
```

发布面那个仓**连一颗 commit 都没有**。GitHub 的 Release 必须挂在一个指向**该仓内 commit** 的 ref 上，
而 `v1.0.5` 那颗 tag 只存在于源码镜像仓（`f325ed1`）——**所以 `POST /repos/…/releases` 永远建不出来，
这条跨仓发布的形状一次都不可能被跑通**。它此前一直藏在"通路存在，但没人走过"那一族里：
每一发都红在更早的门禁上，这是第一次走到 publish。
而 `test_windows_delivery.py` 里那条"**不许用 `gh release create`**"的判据（产地是 `latest.yml` 的
文件名 + sha512 + blockmap 必须由打包那一次产出，手拼就是第二套真相）把"改用 gh 手发"这条路**关掉了**
——这条限制今天第一次付出了代价，也第一次被验证是真限制。

⇒ 于是缺口只有两个，都在**发布面那一侧**，都不需要动源码仓的形状：
① 发布面必须至少有一颗 commit（它今天是空仓，`409`）；
② 每一发的 tag 必须在发布面也存在（指向①的那颗 commit），且这件事要在两台 runner **之前**做完一次——
两台并行建同一个 ref 会撞（第二个拿到 422，而它读起来又像"仓坏了"）。

**结法（等作者点头，我不自己动对外那一侧）**：①是作者的一次性动作（往发布面推一份只说明"这里只放产物"的
README）；②我这边加一个**独立的 prepare job**（两个 build job `needs` 它），脚本幂等地把 `vX.Y.Z` 建到发布面，
再把「发布面能不能挂 Release」写进 `ci-preflight.sh`——它今天会**故意红**，红话点名
"空仓 / tag 不在 ⇒ Release 建不出来，这不是 token 的锅"，比 `builder-util` dump 一段响应头有用得多。

### 第十六次的第二口（2026-11-19）：②已经写完（作者定形：先自动化，再打 v1.0.6）

| 落点 | 内容 |
|---|---|
| `scripts/ci-ensure-publish-tag.sh`（新） | 五次出门：仓本身 → `heads/{default_branch}` → `tags/{号}` → `POST git/refs` → **回读**。四个出口都有读数：建成功、号已在（**不动它**，挪 tag 等于换掉别人已下载那一发的目标）、发布面空仓（一次性出路：推一颗 README commit）、回读 sha 不一致（那个号另有其树 ⇒ 不许继续） |
| `.github/workflows/release.yml` | 新增 `prepare` job（`ubuntu-latest`，建 ref 用不着贵分钟），`windows` / `macos` 各写 `needs`（macos 从 `needs: windows` 改成 `[prepare, windows]`：那条边今天靠传递成立，但"对外动作只发生一次"不许押在别人的顺序上） |
| `scripts/ci-preflight.sh` 新 2c | 匿名读 `GET /repos/{发布面}/git/ref/tags/{号}`：200 放行、404/409 红、**其它码也红**（"读不到"不等于"不在"，也不等于"在"）。红话第一句就把"去配 secret"这条错路堵住 |
| 假 curl 桩 | 加**按序回放**（`seq="200:{…}|404:|201:{…}"`）：一个脚本出门五次，单一 `http_code` 会把五次请求混成一件事；序列用完回 599 并念第几次，不悄悄复用最后一条。`STUB_ARGV_DUMP` 从覆盖写改成**逐次追加**（覆盖写等于只证明"最后一次没带 token"） |
| 三条新判据 | 两个 build job 都等 prepare（**接线本身没有读数**：撤掉 `needs` 本机全绿、下一发只是变看运气）；预检 2c 三向；ensure 脚本四向真跑。`ci-*.sh` 的条数封条按它自己的说法从 4 改 5 |

**变异读数**：N1 撤 `needs: prepare` 红 / N2 预检那格放行红 / N3 号已在也 POST 红（序列被多消耗一条 ⇒ 599）/
N4 回读不一致放行红 / N5 prepare 不递 token 红。
🎉 **N5b 白捡一次兑现**：同一个"prepare 不递 token"的变异，**门禁自己的** `workflow_secret_delivery_gaps`
也念红了，而且红话指的名字就是 `scripts/ci-ensure-publish-tag.sh`——那条 v1.0.1 学的判据
对新加的 job **自动有射程**，我一行代码没多写。这是"判据写成扫全仓形状而不是写死清单"的第一次回报。

**我自己这两笔也记着**：
① 假 curl 的序列游标落在 `tree/_stubseq`，同一个 `tmp_path` 里连跑"绿一头 + 红一头"时游标延续，
第二次从第 3 条开始 ⇒ 红在夹具游标上（`第 6 次请求没有对应读数`）。改成每次调用重置。
② 三次用**不存在的锚点**做插入，其中两次把相邻的 `def` 行吞掉（一次吞掉 preflight 夹具的 docstring 头）。
⇒ 插入的锚点必须是文件里刚读到的一段原文，且改完立刻 `bash -n` / `ruff check`——这两次都是被它们逮的。

**下一发（v1.0.6）的预期，先写下来再读回来对账**：
· 若发布面**还没**初始化 ⇒ `prepare` job 在**第一分钟**红，红话是"空仓 ⇒ 往它推一颗 commit（README）"，
  Windows / macOS 两个 build job **不跑**（`needs` 挡住了）⇒ 不烧贵分钟，也不再 dump 响应头。这是设计成这样的。
· 初始化之后 ⇒ prepare 绿、两个 build 绿、发布面出现 `v1.0.6` 那条 Release，
  资产里应有 `AINovelEditor-Setup-1.0.6-x64.exe` / portable / `latest.yml`（+ mac 那两个），
  而欠账 3 剩下的那一半（dmg/zip 与 `latest-mac.yml`）由 macOS job 念。

### 第十六次的第三口（2026-11-19 晚）：发布面初始化由我做了，`prepare` 在真 runner 上兑现

作者说"初始化好了"，而**读数不支持**（`git/refs` 全表仍 409、`branches` 是 `[]`、`size: 0`）
⇒ 那次操作没落到远端。他改让我来做，所以我做了，然后两边都用读数验：

| 动作 | 读数 |
|---|---|
| 我造那颗 commit（临时目录里 `git init` + 一份 14 行 README，零源码零历史，身份用本机已配的，不动任何 git config） | `6e9416df4`，`README.md \| 14 ++++++++++++++`，`push -u origin main` ⇒ `[new branch] main -> main` |
| 发布面从此不是空仓 | `GET .../git/refs`：`409 Git Repository is empty` → **`200 ['refs/heads/main', 'refs/tags/v1.0.6']`** |
| `prepare` 那一格在真 runner 上做了什么 | tag 发出后**一分钟内**发布面多出 `refs/tags/v1.0.6 → 6e9416df4` ⇒ 三件事同时被证：`ci-ensure-publish-tag.sh` 的形状推对了、`RELEASE_PAT` 对发布面**有 Contents: Write**（能建 ref）、ubuntu runner 那侧 curl/node 都在 |
| 镜像与号 | `main = 2691067`（说明写着"源仓 `a4d025505`"）、`refs/tags/v1.0.6 = 2691067`，推后独立 `ls-remote` 回读一致；交出去 `822 个文件 / 16M` |

**本轮我自己的第三笔同族错**：commit message 用**双引号**包住带反引号的正文，zsh 把
`` `POST /releases…` `` 与 `` `GET …/git/refs` `` 当命令替换执行了（终端当场念回
`command not found: POST` / `GET`），推上去的说明里留下两个洞。
⇒ 规则：正文里有反引号就一律 heredoc（`<<'EOF'`）或单引号，别用双引号。
我没有 amend——那要 `push --force`，而这条作者没授权；这条 commit 今天只有我一个人推上去的，
没有任何引用，要补一次说一声即可。

⇒ 新增**欠账 15**（这条今天差点白等）：`.github/workflows/*.yml` 的**语法**今天没有任何本地读者——
门禁切 yml 用的是按行的文本工具（`_run_blocks`、`windows_workflow_gaps` 按 `runs-on:` 切），
`PyYAML` 也不是本仓声明的依赖。语法错在 Actions 上的表现是**整条 workflow 不跑**，
那是一种**没有读数的红**：本地全绿、远端什么红都看不到，只有发布面永远 `releases: []`。
今天靠 `python -c "import yaml"` 发现 venv 里其实**有** PyYAML（传递依赖），但我**不**打算用它写判据——
判据依赖一个没声明的包，哪天那个包不再被带进来，判据就静默失声（比现在更糟）。
出路是给 yml 加一条"能解析且 job 拓扑是这四个"的判据并**同时**把解析器声明进依赖，两件事一起做才有意义。

### 第十六次的第四口（2026-11-19 19:05）：第一次有对外可下载的 Release——逐条验穿

`v1.0.6` 发出约 25 分钟后，发布面第一次出现非草稿的 Release：

| 验的是哪句话 | 读数 |
|---|---|
| Release 存在且不是草稿 | `releases` 条数 `[] → 1`；`tag_name=v1.0.6`、`name="1.0.6"`、`draft=False` |
| 资产真落了、不是"通路存在" | `AINovelEditor-Setup-1.0.6-x64.exe` **149,755,926** B、`AINovelEditor-Portable-1.0.6-x64.exe` **149,536,658** B、`…Setup….blockmap` 157,082 B、`latest.yml` 363 B，四个都是 `state=uploaded` |
| **"用户能匿名直接下载"**（本仓写的成功定义，不是 CI 绿） | 不带任何 token：`HEAD → 200`（一次重定向）；再带 `Range: 0-1023` **真取字节** → `http=206 实到 1024`（两个包都是）；取回头部 `4d5a 9000…` = **`MZ`**，是 PE 而不是 HTML 错误页 |
| 自动更新元数据与产物**同源**（P 组那条律的第一次真机兑现） | `latest.yml`：`version: 1.0.6`（与 tag 同一个号）、`files[0].url = AINovelEditor-Setup-1.0.6-x64.exe`、`size: 149755926` **==** API 报的同一资产 size；`sha512` 是 88 字符 base64 ✓；`releaseDate: 2026-11-19T11:05:20Z` |
| `prepare` 那一格（今天新写的） | 一分钟内建出 `refs/tags/v1.0.6`，见上一节 |

两点如实记下：
· `latest.yml` 里只有 **Setup** 那一个目标——portable 不进更新元数据（electron-builder 的 nsis 才是
  自动更新的那个 target）。所以"装了 portable 的人收不到更新"是**今天的事实**，不是缺陷被忽略；
  要不要给 portable 也做更新通路是另一个决定，没在这发里。
· `正文长度= 0`：`notes` 那个 job 要等 **macOS** 也跑完才写正文 ⇒ 此刻只有 Windows 半边。
  macOS 那两样（dmg/zip 与 `latest-mac.yml`）与正文是这一发剩下的部分，不假装已经全绿。

**欠账 3 至此真结**（原话是"Windows 到底有没有走到 `makensis`"）：走到了、产出了、匿名下得动。
剩下的都是**新的**那一族：签名（`signHook=false cscInfo=null`，未签名内测包）、macOS 半边、
以及"用户装上报什么错"——那些只有真装过才知道，不在这条通路的读数里。

### 第十六次第五口（2026-11-19 深夜）：macOS 那一红——"空串被当成证书文件"，且把推断换成了读数

作者贴回的 v1.0.6 **macOS** job（`步骤 3/3`）原文：

```
• packaging  platform=darwin arch=arm64 electron=33.4.11 appOutDir=dist-electron/mac-arm64
• empty password will be used for code signing  reason=CSC_KEY_PASSWORD is not defined
⨯ /Users/runner/work/NovelAI/NovelAI/frontend-electron not a file
ELIFECYCLE  Command failed with exit code 1.
```

**第一版我给的是道理，第二版才是读数。**道理版：「Actions 在 secret 没配时递空串，electron-builder
判证书用 `!= null`」。这句话本身没错，但它**没被验过**——而本机就躺着那个库，没有去读是我偷懒。
读数版（`node_modules/app-builder-lib/out`，版本 25.1.8，逐格可查）：

| 那一格 | 原文 | 于是 |
|---|---|---|
| `platformPackager.js:604` | `chooseNotNull(v1, v2) => v1 == null ? v2 : v1` | 空串**不是** null，会被当成一个"值"往下传 |
| `platformPackager.js:79` | `getCscLink()` = `chooseNotNull(…, process.env.CSC_LINK)` | `CSC_LINK=""` ⇒ 返回 `""` |
| `macPackager.js:27` | `if (cscLink == null \|\| process.platform !== "darwin") return null` | mac 这道闸**只判 null** ⇒ 空串过关 = "给了一份证书文件" |
| `codesign.js:36-44` | `file = cscLink; file = path.resolve(currentDir, file)`；`stat != null && !stat.isFile()` ⇒ `throw \`${file} not a file\`` | `path.resolve(项目目录, "")` **就是项目目录本身** ⇒ 报错里的路径是 `frontend-electron`（一个目录），与读数逐字对上 |
| `windowsSignToolManager.js:85` | `if (cscLink == null \|\| cscLink === "") return null` | **同一个库，Windows 那边多判了空串** ⇒ v1.0.5 念回 `cscInfo=null` 而 mac 红 |

⇒ 结论不是"electron-builder 有 bug"，是**同一件事有三种口径**：库里 mac 一套、win 一套、
本脚本 `-z` 又一套。而"另一个平台今天绿过"完全不能替这个平台作证——v6.1 那条平台封条
（`release_gate.py` 的 `binary_platform` / `delivery_platform_gaps`：本机产不出 windows 的**可用**包）
说的是同一件事的新形状：那回是"这台机器的产物不能替那台机器作证"，这回是"**同一次 CI 里绿着的那个
job 不能替红着的那个 job 作证**"——同一发 workflow、同一个 token、同一份配置，一个绿一个红。

⚠️ 两个方向的诚实：
· **硬的那个是反过来的**：若 `CSC_LINK` 真的没定义，`== null` 就 `return null`，走不到签名那步，
  也就念不出 `not a file`。所以"`not a file` + 一个目录路径"本身是**空串的指纹**，不必依赖
  "Actions 递空串"这条我没直接读过的假设；
· 那句 `reason=CSC_KEY_PASSWORD is not defined` **不区分**未定义与空串——`platformPackager.js:69`
  判的是 `isEmptyOrSpaces()`（`s == null || s.trim().length === 0`）。别把它当证据用。

修法（`scripts/build-electron.sh`，在 `pnpm run pack` **之前**）：`normalize_signing_env` 把
`SIGNING_ENV_NAMES` 里那些**值为空串**的变量 `unset` 掉（"空串"归一成"这个变量不存在"，
于是两个平台、三种口径统一成一种），并在没有任何证书时 `export CSC_IDENTITY_AUTO_DISCOVERY=false`。
后半条不是装饰：`macCodeSign.js:256-264` 在没给 identity 时，若自动发现**没关**，会
`security find-identity` 翻机器自带的 Apple 证书来签——**退出码 0、包发了、签名是别人的**。
那正是本仓最恨的形状。⚠️ 库里判的是 `!== "false"`（`flags.js:14`），所以值必须是字符串 `false`。

判据三条（`test_windows_delivery.py`）+ 八发变异全杀（每发只撤一个动作，跑 `-k "signing or normalizer"`）：

| 变异 | 红了哪条 / 原话 |
|---|---|
| M1 撤掉 `unset "$name"` | 空串那条：`assert 'CSC_LINK:set=no' in …CSC_LINK:set=yes…` |
| M2 撤掉 `export CSC_IDENTITY_AUTO_DISCOVERY` | 同上：`autodiscovery=（未设）` |
| M3 归一了却不吭声 | `assert '签名环境归一' in …` |
| M4 清单少一个 yml 映射进来的名字（`APPLE_TEAM_ID`） | 封条：`CI 把这些签名变量递进了打包步骤，却在归一清单外：['APPLE_TEAM_ID']` |
| M5 清单里躺一个没出处的名字 | 封条反向：`归一清单里躺着没出处的名字：['TOTALLY_MADE_UP_CSC']` |
| M6 把调用挪到 `pnpm run pack` **之后** | 接线封条：`归一在第 561 行、打包调用在第 560 行：调用在后面` |
| M7 块写好了但**没接线** | 接线封条：`归一在真脚本里被调用 0 次` |
| M8 归一变清洗（配好的证书也 unset） | 反向那一半：`assert ('CSC_LINK:set=yes' in …CSC_LINK:set=no…)` |

M6/M7 是这次新长出来的那条律的第三次兑现（前两次是八处 bash 站点与 `prepare` job）：
**判据跑的是从脚本里切出来的块，不等于块被接上了。**

我自己这一轮三处错，都记：
· 清单第一版多写了 `WIN_CSC_KEY_PASSWORD`——yml 实际把它映射成 `CSC_KEY_PASSWORD`，被自己的封条逮出；
· 封条反向那半第一版拿 **secret 名**去比 **env 名**（问错了命名空间），于是三个明明在射程里的
  `APPLE_*` 被判成"没出处"（判据红在自己的解析上，本仓第四次）；
· 新写的 `subprocess.run` 给了 `encoding` 没给 `errors`，被门禁「交付通路形状自洽」那格当场点名——
  那格是上一轮立的，这次轮到它管我：**门禁反咬写门禁的人，是它在工作**。

⇒ 新增**欠账 16**：macOS 这一发**从未走到过产物**（今天所有 mac 读数止步于 `步骤 3/3` 的签名那一步），
所以 dmg/zip 两个目标、`latest-mac.yml`、以及 `notes` 那格的正文，全是**没跑过的路**。
签名这一格修完之后那一发**会红在别处**的概率不低——照旧：红一次修一次，不许提前宣布 macOS 已通。

### 第十七次（2026-11-20）：第一次用**不对外**的那条触发照 macOS——两个 job 都绿，而 Release 上"没有 dmg"

这一发走的不是 tag，是 `workflow_dispatch`（分支 `main`，镜像 `d2cceb2`，树 = 源仓 `d1d085a50`）。
目的就是欠账 16 那句话：**先把 macOS 照一遍，再谈对外**。作者跑完给的读数是一句
「windows 和 macos 打包成功了，但是 public 仓库 release 没看到 macos 的打包 dmg 文件」。

后半句**不是缺陷，是这一发的定义**，而它看起来太像缺陷，所以在这里把两条独立理由写死，
免得下一个人去"修发布通路"：

· **非 tag ⇒ 不对外**：`release.yml` 里"发不发"读的是 `startsWith(github.ref,'refs/tags/v') && 'always' || 'never'`。
  dispatch 那一发 `publish=never`，electron-builder 一个 API 请求都不发；包只进那次 run 的
  **Artifacts**（`macos-run` 里躺 dmg/zip 与 `SIGNING.json`，`windows-run` 同理）。
  这个形状不是洁癖，产地是 v1.0.6 之前那一次"我就看看红不红"的点击**差点真的发布出去**（文件头第 ③ 条）；
· **v1.0.6 那个 Release 上本来就没有 mac 的东西**：那次 tag 触发里 mac job 死在签名（第十六次第五口），
  只有 Windows 半边 publish 成功 ⇒ 对外四个资产全是 `.exe`/`latest.yml`/blockmap。没丢，是没产出过。

⚠️ 前半句我**不签收成"macOS 已通"**，理由有两格要说清：
· 硬的那一格是**推断而不是原话**：作者说绿，而 `build-electron.sh` 的成功判定不是退出码，是
  "本次跑把 `package.json` 声明的 target **逐个**落成文件"（那条对账就是为 dmg 躺了 11 个月没人喊而写的）
  ⇒ 若 mac job 真绿，`zip` 与 `dmg` 必然都在。但**我没有 mac 那一步的原话**，而本仓的律是"读数说话"；
· 打包过 ≠ publish 过：macOS 的 `publish` 那半边**从没跑过一次**，`latest-mac.yml` 第一次落对外面
  会发生什么，今天没人知道。⇒ **欠账 16 改写而不结**：前半（mac 产不出包）大概率已经不存在，
  后半（mac 的对外面）是这一发剩下的全部。

**定形（作者选）**：升 **v1.0.7** 打 tag，一次 tag 触发同时换两样——mac 的资产真上 Release，
和 `notes` 那一格**第一次真跑**（v1.0.6 至今 `正文长度=0`，因为它 `needs: [windows, macos]` 而 macos 红）。
撤掉的另一条路也记在这里（它更省事，所以更要写下为什么不）：给 dispatch 加一个 `publish` 输入项，
把 mac 的包补挂到 v1.0.6 上。不这么做的原因：那样 v1.0.6 那一发的 **Windows 与 mac 来自两棵不同的树**，
而 `notes` 只在 tag 触发才跑 ⇒ 资产上去了、正文仍然是空，"这一发对应源仓哪次 commit"变成两个答案。
本仓为这句话立过债目（v3.3），不换。

⇒ 由此又多一条要如实写下的事实（**欠账 17**，不是待修）：v1.0.6 会永久停在"只有 Windows 半边 + 正文空"
那个号上，而它在发布面上就是**已存在的对外一发**。读的人要分清：那一发的 Windows 包是真能下载的
（匿名 `Range` 取回过 206 + `MZ`），缺的是 mac 那半边与那段话——不是整发是假的。

v1.0.7 这一发要读回来的（缺一律不结欠账 16）：
① `prepare` 在发布面落 `refs/tags/v1.0.7` 并回读一致；② mac 的 `步骤 3/3` 里那句「签名环境归一：…（unset）：…」
与「没配证书 ⇒ CSC_IDENTITY_AUTO_DISCOVERY=false」（修法在真 runner 上兑现的唯一凭据）；
③ `building target=dmg` / `target=zip` 两行与两个产物名；④ publish 有没有把 4 个 mac 资产
（dmg、zip、`.blockmap`、`latest-mac.yml`）挂进同一个 Release；⑤ `notes` 写出的正文里
两个平台的"签没签"是不是各念各的（那份 `SIGNING.json` 一物一目录，就是为了这一格）；
⑥ Windows 半边仍绿且 `latest.yml` 与产物仍同源（它不能替 mac 作证，也不能被这次改动无声弄红）。

### 第十七次的第二口（2026-11-20 上午）：v1.0.7 全绿（欠账 16 结）＋发布面 README＋我漏拉代码这一课

**v1.0.7 的读数**（六件事里五件由我这侧匿名独立读到，不依赖作者贴）：

| 那一格 | 读数 |
|---|---|
| `prepare` 落号 | 匿名 `git/ref/tags/v1.0.7` → **200**，指向发布面唯一那颗 commit `6e9416df4` |
| mac 的产物 | `AINovelEditor-1.0.7-arm64.dmg` **187,768,960** B、`…-arm64.zip` **181,272,335** B（+ 两份 blockmap）；Release 共 **9 个资产 `state=uploaded`**、`draft=False` |
| mac 的 publish | `latest-mac.yml`（515 B）`version: 1.0.7`，dmg 与 zip 的 `size` **与 API 报的同一资产逐字节对上**，sha512 是 88 字符 base64 |
| 用户能不能匿名下到 | 不带 token：dmg 与 zip 各 `Range: 0-15` → **206**，头两部分是 `50 4b 03 04`（`PK`，真 zip）与 `78 da`（zlib 块，不是 HTML 错误页） |
| `notes` 第一次真跑 | 正文 **长度 0 → 2090**；两行签名各念各的（`Windows … unsigned` / `macOS … unsigned`，来自两份 `SIGNING.json`）；四条 sha256 真算；出处段贴的是镜像 commit 自己的说明（写明源仓 `c39b489d4`） |
| Windows 半边 | 仍绿：Setup 149,755,872 / Portable 149,536,614；`latest.yml` 仍 363 B（只登记 Setup） |

⇒ **欠账 16 结**（mac 的打包、publish、匿名可下、元数据同源四格都有读数）。macOS 那一红的修法在真 runner 上兑现的**间接**证据是这两条：它走过了 v1.0.6 死掉的那一步，且自己写下 `unsigned`。
那两句原话（「签名环境归一：…（unset）…」）仍未贴回——它区分的是"按设计生效"与"因为别的原因过去了"，还欠着。

**发布面 README 两推**：`f9a409e`（第一版）→ `e4c1bec`（按最新代码重做），都是 `main` 上**追加**的 fast-forward，
`refs/tags/v1.0.6` 与 `v1.0.7` 原样指着 `6e9416df4`（对外那一发的挂点没动过）。
对外那份与源仓 `docs/publish-face-readme.md` 逐字节 `cmp` 相同 ⇒ 文案只有一个产地。

**我自己这一轮的错，记下来（这是本仓那条律的第五次兑现）**：作者 10:08 已经推上两颗 commit
（`212d0ea3f` 四平台发布通路、`5ba41a73e` 产品名统一为 神作/NovelAI + Release 页按机器引导），
而我 **10:15 之后才动手写 README，却没有先 fetch**。结果第一版对外文案一落地就是三处假话：
名字（`AINovel Editor` 已经不是 `productName`，产物名全变 `NovelAI-*`）、平台面（少了 Linux）、
以及"Intel 的 Mac 没有包"这句在新通路下不再成立。作者的指示只有一句「先拉取最新代码在最新代码基础上改」，
它指的就是这件事。**改对外文案之前先 fetch**——文案比代码更容易踩，因为它没有编译报错兜着。
rebase 让我那颗未推的 commit 换了号（`81f9ec0d8` → `dbacf2f7f`），而 `f9a409e` 的说明里引的是旧号
⇒ 不 force push 改历史，用后一颗（`e4c1bec`）的说明把映射写清楚。

**作者那两颗顺手修掉了我上一轮抓到的三处里的两处**（`pick_file` 让"下载哪个"从**真产出的文件名**生成；
校验和去掉 `dl/windows-run/` 那层 CI 落点）。剩下没修的与新抓到的，记成欠账：

· **欠账 18（旧账未修）**：官网隐私页第 2 条仍写 Windows 数据目录是 `%APPDATA%` 下的同名目录，
  而 `backend/app/core/settings.py:261-265` 用的是 `%LOCALAPPDATA%` 并写明**为什么不能用 APPDATA**
  （实测被拒绝访问）。照官网找目录的人会找错地方。
· **欠账 19（我写错了，撤回；保留这段是因为它记录的是我的尺子怎么错的）**：我上一版在这里断言
  "mac 矩阵的 runner 标签与 arch 反了，而 `macos-15-intel` 那个标签可能根本不存在"。**这是错的**，
  作者的矩阵两头都对。杀掉它的读数来自 `actions/runner-images` 的 README 那张 label 表：

  | Image | Architecture | YAML Label |
  |---|---|---|
  | macOS 15 | **x64** | `macos-15-large`，或 **`macos-15-intel`** |
  | macOS 15 Arm64 | **arm64** | **`macos-15`**，或 `macos-15-xlarge` |

  我错在哪一格：我用的是**文件名**——`images/macos` 目录下有 `macos-15-Readme.md` 与
  `macos-15-arm64-Readme.md`，前者正文里是 `chromedriver-mac-x64`、`JAVA_HOME_*_X64`，后者是
  `-mac-arm64`、`_arm64`。这两条读数**都是真的**，我把它们接成了一个不存在的推论：
  **"readme 文件名的后缀 ⇒ label 的后缀"**。实际上 GitHub 的命名是反的——**无后缀的 label `macos-15`
  指向 arm64 那份镜像**，而 x64 那份镜像（`macos-15-Readme.md`）对应的 label 是 `macos-15-intel` / `-large`。
  ⇒ 教训与本仓那条律同一形：**"扫到了什么"不等于"能推出什么"**；判架构要去读**那张 label 表**，
  而不是读文件名后缀的形状（文件名是给仓库自己组织文档用的，不是对外的接口）。
  顺带这条也被证实是真的：macOS 14 的镜像 2026-11-02 从 Actions 退役（Intel 那份在 ADO 延到 11-23），
  所以作者注释里"最后一代 x86_64 镜像"那句不是抄来的安慰话。
  ⚠️ 保留一个仍然成立的观察：`matrix.arch` 只喂给 job 名与产物目录名（`macos-<arch>-run`），
  **没有递给 electron-builder**——每台 runner 出的是自己那一个原生 arch，所以产物与索引都对
  （`pick_file` 读的正是真实文件名）。今天它对，但它靠的是"runner 与 arch 恰好一对一"这件事**没有被写下来**；
  哪天有人加一行 `arch: arm64` 配 `runner: macos-15-intel`，就会产出"壳 arm64 + PyInstaller 现场那份 x86_64 后端"
  的包——而那正是下面欠账 21 那格今天照不见的形状。
· **欠账 20（新，会红也不会错得静默）**：`notes` 那一格的 mac 签名读数走 `needs.macos.outputs.signing`，
  而 `macos` 现在是**矩阵 job**；同时 `dl/` 里会躺着**两份 `platform` 都是 `macos` 的 `SIGNING.json`**。
  两种可能症状，都不对：(a) 那个注入非空 ⇒ 正文里那行念成多实例的集合（不是 `signed`/`unsigned` 任何一个词）；
  (b) 它为空 ⇒ 落到 `read_verdict macos`，撞上脚本自己那条「有两份 SIGNING.json——两个家」判据 ⇒ **notes 红**。
  哪一种是今天的真形状，要一次 tag 触发才念得出来（我没有 GitHub 对矩阵 job 输出的读码，不猜）。
  修法与它的形状无关：**撤掉三个 `needs.*.outputs` 注入**，让正文只由 `dl/` 里的文件决定，
  并给 `SIGNING.json` 加一个 `arch`（产地是 `uname -m`），mac 两行分开念。
· **欠账 21（新射程，目前没有靶子）**：门禁的 `binary_platform()` 判的是**操作系统**（MZ / ELF / Mach-O 头），
  不判 CPU 架构。⇒ 万一哪天真出现"壳是 arm64、后端是 x86_64"那种包（`scripts/README.md:76-78` 警告过的那一种），
  **今天没有任何判据会红**。Mach-O 的 cpu type 就在头后面几个字节，扩一格读得出来——但那要有靶子才写。

发布面事实（截至本口）：`main=e4c1bec`，`v1.0.6`/`v1.0.7` → `6e9416df4`；v1.0.7 的 Release 九个资产、
非草稿、正文 2090 字符。dev 上还有**两颗未推**的 docs commit（`dbacf2f7f`、`7e672ff5d`）等作者推 gitee。

### 第十七次的第三口（2026-11-20 中午）：结欠账 20——四平台之后，正文里 mac 那两行必须是两份读数

**先说一句我没读到的东西**：`needs.<job>.outputs.<name>` 在**矩阵 job** 上到底念成什么，
我没有读数（GitHub 的文档页那一段我没取到，代码搜索要认证）。这格之所以能结，恰恰是因为修法
**不依赖那件事**——把那条接线整个撤掉，两种可能的症状就都不存在了。判据也不去断"它会变成一个数组"，
只断"正文不许从 job 输出拿签名读数"。⇒ 这是一条**不押注平台行为**的修法，而不是我赌对了。

病形状（四平台通路并进来之后才成立，v1.0.7 之前它是对的）：`notes` 那一步的 env 写着
`MAC_SIGNING: ${{ needs.macos.outputs.signing }}`，而 `macos` 现在是矩阵 job（两个架构两台 runner）；
`dl/` 里同时躺 `macos-arm64-run/SIGNING.json` 与 `macos-x64-run/SIGNING.json`，
**两份的 `platform` 都是 `macos`**（`uname -s` 在 Intel 与 Apple 芯片上都念 Darwin）。
三个下场，最坏的是第三个：
① 撞脚本自己那条「同一个键有两份 = 两个家」判据 ⇒ 正文红（响的那种，能接受）；
② 那一行念出一段集合形状的东西 ⇒ 绿着把非事实写进对外正文；
③ 有人为了消掉 ① 改成"取第一份" ⇒ **Intel 那一行念的是 Apple 芯片那台的签名状态**——
   退出码 0、文件在、话是别人的。这正是本仓最恨的那一族。

修法（四处 + 两头钉）：

· `build-electron.sh`：新增 `host_arch_from`，把 `uname -m` 在四台机器上的四个名字归一成**产物文件名里
  那两个词**（arm64/aarch64→`arm64`；x86_64/amd64/AMD64→`x64`），认不出来 `return 1` 并由调用处
  `if !` 守卫**当场红**（不补默认值：补了就是把一台没跑过的 runner 的读数挂到别人名下）；
  `SIGNING.json` 多写一个 `arch`。
· `ci-release-notes.sh`：`read_verdict <平台> [架构]`；mac 两行分开念，**且只有真产出了那个架构的包才念那一行**
  （"这台 runner 今天没跑" ≠ "读数丢了"，把前者念成后者，下一个人会去查一条并不存在的通路）；
  包在而读数不在 ⇒ 念「读不到」并照样进"这一发没证书"那段警告。
· `release.yml`：撤掉 `*_SIGNING` 三个注入，**并且**撤掉三个 build job 的 `outputs: signing`
  （导出而没人读就是死配置，有人读就回到上面的形状）。
· 判据两条（`test_the_signing_reading_records_the_arch`、
  `test_the_release_notes_never_read_a_verdict_from_a_job_output`）+ 原正文那一条重做夹具。

七发变异全杀（每发只撤一个动作，跑 `-k "notes or arch or signing"`）：

| 变异 | 红了哪条 / 原话 |
|---|---|
| M1 producer 不写 `arch` | `SIGNING.json 里没有 arch 字段：正文按 (平台, 架构) 挑 mac 两份读数会两份都挑不到` |
| M2 匹配器不按架构区分（`wantArch = true`） | 行为：`assert 1 == 0`（撞"两个家"当场红）+ 键名那条 `assert 'j.arch' in …` |
| M3 调用点不传架构 | 同上两条，其中静态那条念出「被念成『两个架构同一个答案』」 |
| M4 认不出的架构补 `x64` | `认不出的架构「riscv64」被归一成了某个值——那等于把一台没跑过的 runner 的读数挂到别人名下` |
| M5 `MAC_SIGNING` 注入回来 | `正文那一步又从 job 输出里拿签名读数：['MAC_SIGNING']——矩阵 job 的输出不是一个字符串` |
| M6 没有 x64 的包也无条件念那一行 | `没有 x64 的包却念了 x64 那一行（连「读不到」都不该有）` |
| M7 警告只看 windows | `有一个架构没签，正文却不提后果：那一句「下载即可用」是半真半假` |

**这一口另一件值得记的事**：原夹具把 CI 的四个产物目录**拍成了一个 `macos-run`** 还往里塞两个架构的包
——于是"两份读数"这件事在判据里根本不存在过，正文那两行怎么写都能绿。那是第十五次立的律
（**夹具必须抄真输出，不许抄我想象中的输出**）第一次落在**别人写的夹具**上：律不是只对我有效。
现在 `make_tree` 照 release.yml 的真实形状建目录（`macos-${matrix.arch}-run` 那套名字与 notes 里
"四份产物都到了吗"那一步一致），并带一个 `archs` 参数专门演"只跑了一台 mac runner"。

⇒ 版本升 **1.0.8**（作者定形：修完就发）。这一发是**四平台通路的第一次真发布**，
下面几格今天全都没有读数，红一次修一次：
· `macos-15-intel` 那台 runner 能不能真领到（label 表说它是 x64，可我们没用过）；
· Linux job 第一次跑（`fpm`/deb 依赖、AppImage 打包、`sign_backend_binary` 的 `*)` 支）；
· `mac-update-index` 合并两份索引 + 贴回 Release（跨仓 PAT 的又一次写操作）；
· 正文里 mac 那**两行**各自念自己那台的读数（这一口的成果第一次在真 runner 上兑现的地方）。
记为**欠账 22**：v1.0.8 之前，四平台通路一行都没跑过——今天能说的只有"形状对、判据绿"。

### 第十七次的第四口（2026-11-20 午后）：v1.0.8 红在 Windows 门禁——不是"又被改坏了"，是那条快路径一直在赌时序

作者贴回来的读数：

```
❌ 后端测试全套（退出码 1）：总量：1 failed, 2505 passed, 3 skipped …
点名 1 组：tests/test_l1_coverage.py×1｜test_title_change_keeps_index_findable｜IndexError: list index out of range
```

作者的问法是「windows 打包怎么又改坏了？」——**先纠正归因**，用的不是道理是 diff：

```
git diff --stat c39b489d4..HEAD -- backend/app  →  backend/app/api/endpoints/project.py | 107 +++++
```

自 v1.0.7（Windows 那次绿的那棵树）以来，`backend/app` 里只有作品列表自愈那一处变化，
而这条红的判据与它测的路径（`test_l1_coverage.py`、`services/summary/l1_coverage.py`）**一字未变**。
⇒ 变的不是代码，是**它第一次真碰上同一个时钟 tick**。
⚠️ 更诚实的一句：为什么 v1.0.7 那次时序刚好、这次不刚好，我**没有读数**能指到具体是哪一处
（套件从 2491 涨到 2505 条，跑的间隔与顺序都动过）。我有的读数是别的，见下面那条复现。

病在 `l1_coverage.py` 的 mtime 快路径（原话）：`if ch["path"].stat().st_mtime <= l1_path.stat().st_mtime`。
**"相等"在这一判据里不是"旧"，是"不知道"**：文件时间戳的分辨率是这台机器的钟，不是 0；
Windows runner 的系统 tick ≈15.6 ms，"改标题（写盘）"与"紧接着查覆盖度"落在同一个 tick 里
⇒ 两个 `st_mtime` 相等 ⇒ `<=` 成立 ⇒ 免了哈希 ⇒ `pending` 是空的 ⇒ 那条测试取 `pending[0]` 就 IndexError。
⚠️ **这是产品行为，不是测试不稳**：Windows 上用户改完标题马上看侧栏"待索引 N"，那个 N 会少 1，
而它不会自己好（下一次查还是同一个 tick 里的戳）。
本仓第二次记同一件事：`project_context._config_raw` 头上那段——第十次真跑（Windows）时
`test_work_identity.py` 两条红，当时的修法是把"比时间戳"换成"比字节"。
所以这里也堵掉一条误读：**换成 `st_mtime_ns` 不解决问题**，两次写在同一个 tick 里就是同一个值。

修法（一处 + 两句声明）：`<=` → `<`（相等就退回哈希对账）；模块头那句
「mtime 不后退时该推断成立」与行内注释一起改掉——**判据不许红在自己写的道理上**。
代价说清：相等的那一章多读一次全文算哈希，稳态下 2000 章仍然是 N 次 stat。

判据 `test_same_tick_mtime_does_not_claim_indexed`：**主动把两个 mtime 设成同一个值**（不靠运气，也不靠
一台 Windows 机器），红一头绿一头。读数：

| 动作 | 念出来的 |
|---|---|
| 撤掉修法（改回 `<=`） | `两个 mtime 相等就判成已索引：这台机器上改完标题紧接着查，缺口就看不见了（indexed=1，正是 Windows 那一发念出来的形状）`——本机当场复现，对象就是 `L1Coverage(total=1, indexed=1, pending=[])` |
| 装回修法 | `tests/test_l1_coverage.py` + `test_module_imports/test_quality_debt/test_style_baseline/test_understanding_gate` 合计 **151 passed** |

**v1.0.8 这一发的状态（如实）**：Windows job 红在门禁那一格（门禁是 `build-electron.sh` 的第一件事），
所以后面 `macos×2 / linux / mac-update-index / notes` **按 needs 应当全是 skipped**
——这一句是我按 GitHub 文档那条"job 失败 ⇒ 依赖它的都跳过"推的，不是读来的（我这侧读不到 Actions）。
我读得到的是发布面：`refs/tags/v1.0.8` → **200**（prepare 兑现，指向 `e4c1bec`），
`releases/tags/v1.0.8` → 12:40 与 12:44 两次匿名读都是 **404** ⇒ 没有 Release、没有资产。
⇒ 号已烧：不挪 tag、不重跑同一号 ⇒ 下一发是 **v1.0.9**。
⚠️ 也不许手工给 v1.0.8 建一个空 Release"把面补上"：那会造出一发对外存在而没有任何产物的号，
而 `prepare` 的幂等逻辑会把它当成"这一发已经发过"。

**这一发顺带兑现的两件好消息**（都在作者贴的读数里）：

· **欠账 14 结**：Windows 那台机器上的 bash 通路今天念的是
  `候选 4 个、选用=C:\Program Files\Git\usr\bin\bash.exe（GNU bash 5.3.15(2)-release x86_64-pc-cygwin）`，
  而且**门禁在真 Windows 上跑完了整个后端套件**（1 failed / 2505 passed / 3 skipped）——
  不再是"环境缺前提 ⇒ 这一族 skip 掉"。那条 WSL 启动器的坑至此没有再出现；
· 那三条 skipped 各念各的理由，与口径一致（POSIX 权限位在这台机器判不了、镜像只有一颗 commit 判不了日期、
  "旧写法会炸"那一半在这台机器判不了但有形状判据 `shell_variable_swallow_gaps` 挡着）
  ⇒ `skipped ≠ passed` 第一次落在**产品测试**上被念出来，而不只是判据自己。

⇒ 新增**欠账 23**（同一族，今天**只修了被点名的那一处**）：还有六处在拿 `(size, st_mtime_ns)` 当"变没变"的戳——
`chapter/chapter_index.py:290`（缓存标题与字数）、`world_bible/storage.py:340`、`graph/projection.py:138`、
`novel_services/data/story_state.py:470`、`langgraph_agent/watch_service.py:120`（文件快照 ⇒ 同 tick 的改动隐形）、
以及风险最低的 `langgraph_agent/event_log.py:1444`（`>= boundary` 的"新鲜"过滤）。
不在这一条红里顺手全改：那些是**同一形状的风险**，不是一条已被证实的红；改每一格都要配"同 tick 也要看得见"的判据，
那是六件事，不是半件事。谁要结，一格一结。


**v6.1 的变化**：作者一句「我没有 Windows 电脑，如果让你打 windows 安装文件你能打出来吗」——答案是**打不出可用的**，
而本轮做的不是去打，是把这句答复从一次对话变成发布门禁里的一条机器检查（`backend/tests/test_release_gate.py` U 组 10 条）。

取证链四条读数（前两条本轮实测，后两条读码）：

· `frontend-electron/package.json:110-116` 声明着 `win.target = ["nsis", "portable"]`，而 `:94-102` 的 `extraResources`
  把 `../backend/dist/novelai-backend` **整个目录**塞进安装包——它按目录打包，**不看里面是谁的**；
· 那个目录由 `backend/scripts/build_backend.sh:26-31` 的 PyInstaller 现场产出，而它打包的是"当前这台解释器"，
  **不能交叉编译**（本轮 `file` 读数：`Mach-O 64-bit executable x86_64`；脚本里也没有任何平台/架构分支）；
· `electron/backend-manager.js:172-181` 在 `win32` 下找的文件名是 `resources/backend/novelai-backend.exe`；
· 本机 `which wine` 为空，docker 有但 mac 上只能起 Linux 容器 ⇒ 连"外壳"那一半今天也走不到。
  ⚠️「nsis 这一步在 mac 上历来需要 wine/mono」是**推论**（本轮没走到那一步，所以不引官方原文当出处）。

⇒ 最坏的形状不是"报错"，而是 **electron-builder 退出码 0、真的产出一个 `.exe`**，里面躺着 Mach-O 后端：
**装得上、后端永远起不动**。这比"打不出"贵得多——作者会以为已经有了，而我们的对外那句话就这么变成假话。
与本格已有的两条同族：P 组那条"退出码 0 不等于 target 真落了文件"，与"存在 ≠ 本次产出"。

用户定形：**先补那条平台封条**（不动交付形状、不做 `build-electron.ps1`、不开 Windows CI）。落点 `scripts/release_gate.py`，
挂在工作区检查之后、官网链接检查之前，四个函数各钉一次：

· `binary_platform()` **认文件头四个字节不认名字**（MZ / `\x7fELF` / Mach-O 三种头）。名字与扩展名正是"造错的人也会
  顺手改的那一格"：一个**叫** `novelai-backend.exe` 的 Mach-O 必须判成 macos；
· `declared_build_targets()` 读 `build.<平台>.target` 那一格。⚠️ **第一版在这里读错过**：`build.mac` 是一个对象，
  直接 `list(build["mac"])` 读出来是 `['category', 'target', 'icon']`——键名被当成打包目标，于是"这台机器产不出哪些平台"
  那句话的来源是一堆垃圾，而它看起来完全正常、不会在任何一处报错。判据专门钉这一次事故（连 electron-builder 另一种
  `[{target, arch}]` 写法与"读不懂的形状宁可崩"一起钉）；
· `electron_output_dir()` 与 `build_backend.sh` 读同一个产地（`build.directories.output`），读不出**宁可崩**，
  不可静默地扫错目录（扫错目录 = 一个安装包都不在射程内而门禁念"✅"）；
· `delivery_platform_gaps()` 三个方向：**越界的安装包**（`.exe` 后端不是 Windows 二进制）/
  **跨机器的后端**（后端平台 ≠ 这台机器，**哪怕这次根本不打包也红**——那份只能是拷来的或残留，而下一个人会当本次产物）/
  **包里没有后端**。⚠️ 后端目录为空**既不算 gap 也不算通过**：门禁跑在 PyInstaller **之前**，此刻目录空是正常形状。
  这条不许被读成"验过了"。

**这台机器（Intel mac）今天的真实读数**：`host macos`、`declared {'macos': ['zip'], 'windows': ['nsis', 'portable']}`、
`blocked ['windows']`、`gaps []` ⇒ 绿。绿的同时念一句 ⚠️「这台机器产不出 windows 的**可用**版本」——
这一族最怕的是**没人说**，而不是说错；而它不红，因为默认构建不请求 windows。红的是"不知情的情况下产出一个装得上、
后端起不动的包"。

验证：**后端全量 2399 passed**（v1.33 那轮 2389 + U 组 10 条）。四次变异全杀，且每次都红在它该抓的那条：

| 变异 | 结果 |
|---|---|
| 摘掉 `if platform in present: continue`（同平台不再放行） | **3 红**：`test_the_same_platform_installer_is_not_a_gap`（正向的一半）、`test_the_real_tree_is_not_in_that_state_right_now`（真路径）、**以及既有那条总闸** `test_green_gate_needs_both_the_ledger_and_the_suites` ⇒ 误报不会只红在它自己那一组，它会连带把"门禁必须能绿"那条拖红——这正是"误报会让机制被无视"的代价被既有判据钉住 |
| 用文件名后缀代替 magic 判平台 | **2 红**：`test_binary_platform_reads_the_magic_not_the_name`（那个叫 `.exe` 的 Mach-O 被念成 windows）、`test_a_foreign_backend_binary_is_a_gap_whether_or_not_you_ship`（win 主机上那份 `.exe` 名的 Mach-O 不再报） |
| `declared_build_targets` 退回第一版（键名当目标） | **恰好 1 红**，红的正是钉这次事故的那条 |
| `main` 里把 `return 1` 换成 `pass` | **1 红**：`test_main_refuses_a_mismatched_bundle…` 的 `assert 0 == 1`——**正是"假成功"那个形状** |

`ruff` 对本次两个文件 0 条；`release_gate --lint-only` 通过，台账 **171 不变**。
☐ **本格新增一条外部前提（与"发布机必须是 Apple Silicon"同族）**：**Windows 交付需要一台 Windows 机器或 Windows CI**，
不是在 mac 上加一个 `--win`、也不是把别处拷来的产物放进 `backend/dist`。明细见 L0-4 那一格。
⚠️ **这条封条只管"哪个操作系统"，不管"哪个 CPU 架构"**：arm64 包里躺 x86_64 后端那条（v3.6 实测、L0-4 那条待办）
今天仍只有散文，没有机器检查——`extraResources` 那一步认的是文件名，而 mac 上 `getBackendExecutable` 不带架构。
登记为射程边界，不在本口顺手扩。

**v6.0 的变化**：**L1-12 阶段 2 的前半（B｜三份地基内容进常驻上下文）落地——agent 第一次读到作者写的设计本身，而不只是"有几条"**。

先记账：本轮**先量了七把只读探测才动代码**（`/tmp/probe_foundation_sizes|render|rank|leaf_census|source_values|two_homes|section_render.py`，
每把都在 import 前设 `USER_DATA_DIR`、快照含 `mtime_ns`，跑完一律 **新增 0 / 删除 0 / 变化 0**）。
不量就设计注入形状，等于再造一台 `detect_gaps`。四条读数直接改写了设计：

· **预算只能按"渲染后字符"定，不能按 JSON 序列化量**：《吞噬星空》5 个角色序列化 **3325 字符**，
  真内容渲染出来 **87 字符**（空字段与字段名占九成）。按序列化定预算会放大一个数量级。
· **`importance` 27/27 全是 5**（`candidates.py` 里那句 `or 5`）⇒ "有值"≠"能排序"。
  拿一个全同的字段筛掉一半内容再写"此处只列重要的"，是说谎。所以顺序**就是盘上原有顺序**，
  有一条测试专门钉"不许按重要性排"（`test_no_relevance_coordinate_means_no_sorting`）。
· **`origin_chapters` 人物 5/5、矛盾 1/1 有真章号，设定 0/27 全空** ⇒ `character_state_section`
  那套"按最近出场章筛相关子集"对设定这一格**走不通**，硬做就会渲染出一段空。
· **嵌套模型的对象永远非空**：探测 ② 把 `BasicInfo(age=None, gender=None, race=None, occupation=None)`
  记成"有值 5/5"。所以取值必须取到**叶子**，全空一个标签都不印（`- 罗华（性格：；背景：）`
  那种就是把空壳演成内容，与阶段 1 的"空壳不算内容"是同一条纪律，只是发生在字段层）。

**本轮最重要的一条实测**（它决定了我本来要写的东西不能写）：
资产 `characters.json` 里 `description` 与状态账本 `current_status` **字面完全相同（5/5），连章号都一样**
（`current_state.last_appearance=1443` vs 账本 `last_seen_chapter=1443`）。产地查清了：
采纳圣经候选那条路（`candidates.py::_to_character`）把账本那句搬进资产；而 `CharacterEditPanel.tsx`
**没有任何控件写这一栏**（面板给作者的是 背景/性格/外貌/其他/与主角关系/当前状态）。
⇒ 那句话在上下文里**已经有一个家**（`character_state_section`，那份还按章筛过、每章刷新），
地基段再念一遍就是两个家抢同一件事 —— 长跑的书里会出现两条互相矛盾的"罗峰现在的状态"，
而模型不知道信哪个。所以**这一栏在地基段闭嘴**，角色那一格只念名字/别名/背景/性格/外貌/关系。
（`characters_new.py` 的 PATCH 支持改 `description` 却**不更新 `source`**，
所以 `source` 不能当"这句话是谁写的"的坐标 —— 这是本轮登记的债，没顺手改。）

落地形状：
① `readiness.py` 加**内容投影**（判据本体仍只有一个产地）：`DESIGN_SPECS`（哪几栏算作者的设计）、
   `design_line/design_lines`（纯函数）、`take_within_budget`。**少念几条不许由两处各算一遍**：
   纯函数只返回留下的行，差额由调用方按「条目数 − 列出的行数」算 —— 那个差里既有预算放下的、
   也有拼不出行的（一条连名字都没有的条目拼不出行），两种都得如实披露。
② `foundation_section` 从"报现状"扩成"报现状 + 念内容"，预算 `FOUNDATION_CONTENT_BUDGET`
   = 设定 1200 / 人物 600 / 矛盾 800（与既有三格 1200+800+1200 同一量级）。**大纲那一格让路**：
   内容归 `outline_context_section`，这里只报有几卷并指路（两个家迟早分叉）。
③ `read_foundations` 判态时把条目本体一起带出来，渲染**一次都不额外读盘**（有一条测试数 `_read_partition`
   的调用次数，整段渲染 == 光判态）。
④ `[数据文件]` 那句改口：现状与内容都已常驻，**被截断时段里自己说清没列几条**，要全部才 `read_file`。

真实作品上的最终渲染（同一批只读探测）：`372bf698` **305 字符**（设定 absent／人物空壳／矛盾 1 条念出来／
大纲仍读不懂并给 `read_file` 下一步）；《吞噬星空》 **1334 字符**，27 个概念**一条不少**、5 个角色只剩名字
—— 一本 1443 章的书的全部地基，比一段章节摘要还短。

验证：后端 **1858 passed**（`tests/test_readiness.py` 17→28 条，新增 **C 组：内容投影**），
**变异 12 条全杀且全部命中目标判据**（`/tmp/mutate_stage2_v60.py`）。
其中 **v07 第一版存活**：那条预算测试只写了"30 字符 / 每行 26 ⇒ 留 1 行"，而这恰好是
"第一行之后就停"的 mutant 也能过的形状 —— **没钉住"预算够放两条时必须放两条"**。补强后才打中。
⇒ 第十条的另一半在这里应验：变异先暴露的是**测量工具**（第八条），不是判据。
lint 台账 **184 不变**。

**仍欠**：阶段 2 的下半（设计矛盾检测：agent 检测、给方向、作者决策）；
`characters.description` 那条镜像本身的语义债（资产的这一栏到底是"设计"还是"状态快照"，
现在只有"谁别念它"的判据，没有作者能改的入口）；`read_foundations` 每格读两次盘
（`read_error` 一次 + `load_*` 一次，本轮没并成一次）；界面那张地基清单（作者明确推后）；
`outline_context_section` 仍自己 `json.loads` 而不问存储层（判态没并）。

**v5.9 的变化**：**L1-12 阶段 1 落地——agent 第一次知道有"作者地基"这四份文件，并拿到一张"此刻缺什么"的读数**。

先答作者问的那句"设定人物矛盾没进上下文，在哪个阶段处理"：**那是两件事，分别落在阶段 1 与阶段 2**。
· **A｜agent 不知道它们存在** —— 本轮修（阶段 1）。`[数据文件]` 清单里从来没列过
  `characters.json` / `conflicts.json` / `worldbuilding.json`，所以它不是"没去读"，
  是**不知道有东西可读**；不补这一条，`readiness` 会叫它去问作者要**盘上已经有了的东西**，
  那正是刚删掉的 `detect_gaps` 的形状（每轮教模型怀疑作者）。
· **B｜内容常驻上下文**（三份 JSON 的正文进提示词，要预算与截断策略）—— **阶段 2 的硬前置**，
  本轮刻意不做：跨份引用才有意义（设计矛盾检测），且要先定死"读不懂时注入什么"与无损投影④。

落地三件：
① `services/world_bible/readiness.py`：四态 `absent / unreadable / empty / filled`，
   **判态全部出自 `partition_state` 这一个纯函数**（IO 只喂 `counts / reason`）。三条纪律：
   · **"读不懂"排在"缺不缺"之前** —— 那一刻条目数是**未知**而不是零，说"你还没写大纲"就是假警报；
   · **空壳不算内容**（`CONTENT_FIELDS` 逐模块点名主体字段）：实测那部书 `characters` 有
     **2 个分类、0 个角色**，当内容就会说"作者有人物了"，而面板上一个人也没有；
   · **伏笔不在地基四格里**（有意不是漏）：它是写作过程中登记的账（`planted_at` 必填章号），
     算进"缺什么"就会在一本没开写的书上说"你缺伏笔"。有测试钉住这条，防"补全"。
   射程边界：**这一格不回答"能不能动笔"** —— 那条判据的依据（作者的念头、这一轮想写哪章）
   **不在盘上**。造一个 `writing_ready` 布尔就是把 `detect_gaps` 换件衣服请回来，
   所以有一条 AST 封条钉住"不许长出闸门"（`test_this_judgement_never_claims_writing_readiness`）。
② `foundation_section`（`## 作者地基`）**注册进 `BUILTIN_SECTIONS` 且被某条能力的
   `context_sections` 认领**（能力面 P1/P3 后挂载地不在 `agent_node`，而在
   `prompts/capabilities/*.json`；认领它的是 resident 那条 `chapter-dialogue`）。
   两条一起断（这段已经栽过两次：`quality_debt`、`plot_phase` 注册了没挂载），
   另加一条真链测试断"模型这一轮真收到了"（清单里有名字 ≠ 段进了上下文）。
   段里带三句**行动边界**（并行无先后 / 不替作者编设定 / 会改故事走向的取舍归作者决策）——
   边界不写进段里就等于没生效，只写在文档里没人执行。
③ `[数据文件]` 清单补上那三份路径，并写明"现状已常驻注入，要看内容才 `read_file`"。

**真实作品上的读数**（`/tmp/probe_readiness.py`，只读探测：`USER_DATA_DIR` 在 import 前设、
快照含目录项与 `mtime_ns`，跑完 **新增 0 / 删除 0 / 变化 0**）：
· `372bf698`：设定 **absent** ／ 人物 **empty**（2 个分类、0 个角色）／ 矛盾 **filled** 1 条 ／
  大纲 **unreadable**（结构对不上 12 处）⇒ 缺口 2、**障碍 1**、已有 1。
  这一段第一次把那部书的真相摆到模型眼前：它的大纲不是没写，是我们读不懂。
· 《吞噬星空》：设定 **filled** 27（只有 concepts）／ 人物 **filled** 5 ／ 矛盾 **absent** ／ 大纲 **absent**
  ⇒ 一本 1443 章的书没有大纲也没有矛盾表 —— 这正是"导入续写"那条路的真实形状，
  也证明这张读数**不能**做成闸门（做了就把这位作者挡在门外）。

**一次存活变异抓出的测试缺陷（第九条又长一寸）**：w05（在 `read_foundations` 里插一句
`_ensure_wb_dir()`）**全绿存活** —— 因为只读封条的 fixture 先 `mkdir` 了 `world_bible/`，
`mkdir(exist_ok=True)` 成了空操作，**那条测试测的是空气**。拆出一条独立的封条、用一部
**连 `world_bible/` 都还没有**的新书来测（并先断"这部书本来就该是空目录"，否则再次空转），
w05 才杀掉。⇒ **只读封条的 fixture 不许比被测代码先做过它要做的事**。
顺带修掉两处判据自身的洞：`read_foundations` 原先自己硬编码 `STATE_ABSENT`（判据第二个家，
w03 实测能红）；`Partition.content_count` 原先自己求和一次（与 `content_count_of` 两份实现）。

验证：后端 **1847 passed**（新增 `tests/test_readiness.py` 17 条，P/R/S/B 四组），
**变异 13 条全杀且全部命中目标判据**（`/tmp/mutate_stage1_v59.py`，无一条过度红），
lint 台账不变（35 条既有债一条没新增）。
**仍欠**：B（三份 JSON 的内容常驻上下文，阶段 2 前置）、界面那张地基清单、
`outline_context_section` 仍自己 `json.loads` 而不问存储层（本轮只统一了路径产地，判态没并）。

**v5.8 的变化**：**作者提了新需求（agent 该引导作者设计地基），据此停掉刀 3、新开 `L1-12` 那一格，并先清掉挡在它前面的一个假判据**。

作者的原话要点：正常写作是「念头 → 设定/人物/矛盾（三者并行、互相依赖）→ 大纲 → 正文」；
agent 的职责应当是**引导**——判断此刻缺什么、什么时候该向作者收集、什么时候该让作者决策走向、
什么时候能动笔，并检测设计矛盾给出方向。以前是"直接让 agent 写、让它读大纲读设定"，
而新手作者根本不知道如何入手。

三路只读调研的结论（证据都在下面这格里，不在本文的推测里）：**方向没偏离，是缺一层**。

· **agent 今天读不到地基**：`[数据文件]` 清单只列 `tracking/*.md` 与 `outline.json`
 （`prompt_registry/prompts/agent/agent_system.json`），设定/人物/矛盾三份**从不进上下文**；
 `manager.py` 的注释自己记着「把整部圣经渲染成 prompt 片段的 `to_context()` 因零调用方被删 ⇒
 Agent 的上下文里至今只从 outline.json 取过 L0 大纲」。
 ⇒ "让 agent 检测设计矛盾"今天是**物理上不可能**，不是 prompt 没写好。
· **方法论几乎全住在文本里**：`agent_system.json` + `writing_references/writing-workflow.md`
 写了新书 Phase1-5 与产物（题材定位.md／卷纲／细纲），而这三样在 `app/**` **零写入方、零 schema、
 零校验**；`writing_references/*.md` 13 篇正文教的加载路径是 `data/writing_references/xxx.md`，
 而白名单只认 `refs/`（`file_tools.REFS_DIRS`）——模型照 md 自己的话去读会读不到（推论，待实测）。
· **唯一的"缺什么"判据 `tracking_state.detect_gaps` 三条全有病**（本轮删掉，见下）。
· **子 agent 不构成分工**：`spawn_subagent` 与主 agent 同一套工具、prompt 只差 4 条交互规则，
  且**除测试外零代码主动派发**（只有模型自己决定用不用）。
· **前端没有任何流程状态机**：新建作品只要一个名字，界面原话「创建一个空白作品，含一个空第一章，
  **可直接开始写作**」（`CreateWorkDialog.tsx`）；十个面板全 CRUD、无顺序、无门禁。
  ⇒ "新手不知如何入手"不是文案缺失。

本轮据此做三件事：

① **停掉刀 3 的两格**（大纲三层显示、作者资产历史面板）。不是它们错了，是它们的**读者还不存在**：
 面板该长成什么样，取决于流程层最后决定让作者在哪一步看什么。已拍定的三条定形（三层显示／
 整份退到某一版／护栏不拦）**继续有效**，只是排到流程层之后（新阶段 4）。
② **新开 `L1-12` 那一格**（创作流程层：`readiness` 判据 + 收集/决策/动笔三个动作，五个阶段写在那一格）。
 **为什么不是 L0**（与批准的计划里那句"L0-9"不同，理由记在这里）：按本文 §一 的三问逐条对，
 这一格一问都不命中——没有不可逆损失（丢字那条由 `L0-8` 的三道防线管）、不阻塞安装与运行、
 也不是静默错误（**界面没在说谎，它是没在说话**）。它问的是"这套系统对新手作者有没有用"，
 那是 `creation-scenarios.md` 的射程；拿它的完成度去推上线就绪，正是本文开头警告过的那件事。`v5.7` 的防线是它的前提，不是它的竞争者——流程层一旦让 agent 大量写
 设定/人物/矛盾，"读不懂不许落盘"和"基线可复原"就从加分项变成必需。
③ **阶段 0 落地：删掉 `detect_gaps`**。它原本被计划当作新判据的宿主，读数证明不能带它进下一阶段
 （三条都在作者真实作品上报错，`/tmp/probe_detect_gaps.py`，只读成立 新增0/删除0/变化0）：
 · "正文多设定少"数设定文件用 `world_bible.rglob("*.json")`，**把 `.history/` 的基线也算进去**
  （`372bf698` 数出 20 个，其中 15 个是基线、真分区 5 个）。刀 1 之后每次覆盖都多落一份基线
  ⇒ 这个分母只会更虚高，警告永不触发。**一份数据的用途变了，它当年的取巧要重审**：
  `.history` 当年是"只写不读的备份"，被一个结构判据当资产数读时就成了污染源。
 · "有正文但缺大纲"与 `v5.7` 抢同一件事而量的是另一个东西：那部书 `outline.json` 有 6 个 volumes，
  它判"有大纲"，而模型读不懂、面板显示空态。**两个判据不许抢同一件事**。
 · "伏笔状态异常"在一本**零章**新书上也报（grep markdown 表格行，header 与空行都算异常），
  而同一个文件的 `build_context_summary` docstring 早就把"从派生视图反解状态"批评过一遍——
  **docstring 承认这是病，代码还在这么干**。
 唯一读者是压缩/交接路径那一格 ⇒ 三条都有病 + 零调用方 = 整条删掉，不留空壳、不留 TODO。
 随它删掉的还有那条测试（**没有**改成"断言它不再报错"：它其中一条断言的正是
 "读不出按没大纲处理，宁多勿漏"，而那是 `v5.7` 刚判死的形状）。
 防复活的两条封条在 `test_project_structure.py`：名字不许回来；「大纲在哪儿」只有一个产地。
 顺手补掉一条实测出来的洞：只钉"文件名常量在哪些文件 + 该文件提过 getter"时，变异 v06 把路径
 改成 `.novelai/creation/outline.json`（认得 getter 却不用）两条判据全绿 ⇒ 改成看**那条除法
 表达式本身**：左枝里不许出现任何路径段常量。反向变异 v05 证明它不误报（散文里再写十次
 `"outline.json"` 也不算命中——判据只数代码里真拿去用的那个值）。

**一次工具误用（必须记下来）**：本轮我用"整文件写入"去改一个既有测试文件的开头文档字符串，
**把 285 行测试覆盖没了**，`git checkout` 才救回来。教训与 `v5.7` 那族的"半角引号"同一条形状：
**改局部就用局部编辑工具，整文件写入只用于新建**——这条已经栽过三次（误删一行、误用引号、这次误删整文件）。
验证：后端 **1829 passed + 2 条新封条**（`test_project_structure.py` 20 条），
**变异 6 条全按预期**（`/tmp/mutate_stage0_v58.py`：四条杀掉目标判据、一条反向不误报、
一条杀掉封条 + 真链两条），lint 台账 185 → 184（删掉的代码里带一个 E741，`--update` 后 diff 只有一行）。

**没做的（阶段 1 起）**：`readiness` 判据本体、"缺什么→问谁"的两级拆分、设计矛盾检测、
子 agent 的分工（按"要不要与作者对话"分，不按角色分）。

⚠️ 一条**本段前一版写过、被实测证伪**的话：我原本写"prompt 教模型读一份不存在的
`tracking/context.md`"（那是刀 3 摸底时子代理的报告 + 我的早期印象）。本轮为了核它列了真实作品的
`.novelai/tracking/` 目录：两部书上 `context.md` / `character_state.md` / `foreshadowing.md` /
`timeline.md` **四个都在**，`372bf698` 那份 `context.md` 里就是作者此刻的写作现场
（「重写第 1 章「采季」完成」）⇒ prompt 那句指向是真的，撤掉那条"缺陷"。
同一次核对还顺手暴露只读探测自己的洞：`tree_digest` 原先只记 `(类型, size)`，
**证明不了"没被原地重写"**（长度不变的改写完全隐形）⇒ 已加强为含 `mtime_ns`，重跑两遍仍然
新增 0 / 删除 0 / 变化 0（覆盖那部 1443 章的书）。第九条的形状又长了一寸：
**只读的指纹要含时间与目录项，只含长度等于什么都没证**。

**v5.7 的变化**：**读不懂的作者资产分区不许落盘**——`L0-8` 的第三道防线，由 v5.6 那轮摸底的实测撞出来。

起因不是设计而是读数：给刀 3 动工之前，先拿只读探测量了一次"六个分区在真实作品上各读回什么"
（`/tmp/probe_worldbible_read.py`，`USER_DATA_DIR` 在 import 之前指向临时目录、快照含目录项、
只调 `load_*`；修完之后复跑：**新增 0 删除 0 变化 0 ⇒ 只读成立**）。读数：

· `372bf698` 的 `outline.json`：盘上 **17997 字节 / 6 个 volumes**，是 AI 按**自己发明的一套结构**写的
  （这个数字本段前一版写的是 8205 —— 那是 `json.dumps` **不带缩进的序列化长度**，我把它当成了盘上字节数；
  阶段 0 的只读探测用 `st_size` 复量才露出来。**量一个文件的大小要问文件系统，不要问自己刚序列化出来的串**。）
  （顶层 `logline/theme/reveal_ladder/…` 13 个模型里没有的键，卷条目用 `no/name/what_happens/end_bet/…`，
  `version: "4.0"`）。`Outline(**raw)` 抛 **12 个 ValidationError**（6 卷 × 缺 `id`+`title`），
  而旧实现是 `except Exception: logger.error(...); return Outline()`。
  ⇒ 面板显示「点击新建篇章开始规划你的故事结构」，作者以为那 6 卷没了；
  ⇒ **他在这个空态上点一次保存就把 6 卷整份抹掉，界面报"保存成功"**。
  陈旧副本那道 409（v5.3）**拦不住它**：盘上确实没人动过，是我们自己没读进来 ——
  这正是 `save_module` 的 docstring 自己承认的盲区（"从没读过该分区就没有可比来源"）。
· 同书的 `foreshadowing.json` 读回来也是全空，但盘上只有 85 字节、`foreshadowing: []` ——
  **那是真的没有**。"没有"与"读不懂"并成一格就是这次事故的成因，所以三条下落必须分开。
· 《吞噬星空》的 `worldbuilding.json`：27 个 concepts **load 成功**，条目里带着模型没有的
  `properties` / `synced_from_l1` ⇒ 它是**另一条判据**（无损投影，见下面"没做的"），
  这一刀不许把它也算成"读不懂"（否则那部书从现在起任何一次保存都会被拒）。

判据落成三格：

① **`storage._read_partition`（六个分区共用一份）**：不存在→空模型；读不出来 / 非法 JSON /
   顶层不是对象 / 字段对不上→抛 `AuthorAssetUnreadable`（**RuntimeError，不是 HTTPException**，
   存储层只报事实）；`except Exception` **一律不接** —— 未知的错要比"这一份读不懂"更显眼，
   收进同一个类等于把 bug 洗成"作者的文件坏了"。
   分区→模型 的表只有一张（`_PARTITION_MODELS`），"造一份空的"由 `empty_partition` 答，
   缓存层不另抄一张（`assets.py::_RELATIVE_WB` 那条老病：两处表迟早认两个地方）。
② **`save_module` 覆盖之前问盘**（`storage.read_error`）：读不懂 → 抛 409 `reason=asset_unreadable`。
   它问的是**盘**而不是"这个实例记不记得读过"，所以后端重启、面板换实例也拦得住（v5.5 那条盲区）。
   顺序上它在指纹检查**之前**：两条同时成立时（实例读过一次好的、之后 AI 把文件写坏了），
   按指纹走会把作者支去做错的事 —— "刷新后重做"拿到的正是那份读不懂的空态。
③ **读侧今天仍是故意的降级**：`_load` 接住这个事实、记一条 WARNING、交回空模型，
   且**不登记指纹**（空态不是盘上内容的投影；副作用是文件被修好后下一次读自愈）。
   为什么不顺手改成"读侧也报错"：读端点会把它揉成一句 500，而面板对失败的处置是
   `console.error` + 头部照显示「✓ 已保存」——**把一个错消息换成另一个错消息不叫修好**，
   那一格要和界面一起做（见下面"没做的"）。

那句拒绝（`unreadable_refusal`，唯一产地）三样都必须有，少一条作者就没有可执行的下一步：
内容一个字没动 + 还在盘上哪儿 / 为什么不写（拿读不懂的东西覆盖它＝替他清空）/ **不许说"再试一次"**
（同一个文件再存一次还会撞上同一堵墙，那是假指引）。经 v5.6 那条通道量了一次：`message` 上屏、
`reason`+`module` 进 `data`，与"刷新重做"那一族**经通道之后仍是两句不同的话**（有封条钉）。

验证：后端 **1829 passed**（新增 `tests/test_asset_unreadable.py` 16 条，S/R/W/C 四层），
**变异 11 条全杀**（`/tmp/mutate_unreadable_v57.py`：退回吞成空对象 / 把"没有"也说成"读不懂" /
撤顶层闸门 / `read_error` 永远说读得出来 / 未知错被洗成读不懂 / 降级读登记指纹 /
两条 409 换顺序 / 少一句"反复按保存没用" / 409 报成 500 / 多一个产地 / 分区表少一格）。
两条测量教训（都是先怀疑工具）：`failing()` 没切 parametrize 的 id ⇒ 两条变异报"打偏"，
实际是判据名对不上；u01/u02 的 `expect` 集我第一版写宽了（把不受该分支影响的三条算进去），
按读数收窄之后才对齐 —— **expect 集也是判据，写宽了等于没钉**。

**没做的（本轮实测坐实，各归各的格）**：
① `settings.py::_get_wb` 每请求 `WorldBible(project_path)` 新实例 ⇒ 设定面板**永不触发**陈旧指纹 409
（这一刀的 `read_error` 恰好与实例无关，所以那一路的读不懂是被拦住的；被旁路的只有指纹那条）。
② 四个面板 `handleFieldChange` 的 catch 只 `console.error`，本地 state 照更新 ⇒
"✓ 已保存"与 toast 的"没存上"同屏矛盾（v5.6 诚实边界里记的那格，需要持久状态通道，
参照章侧 `noteSaveOutcome`）。**这是 v5.7 那句拒绝目前唯一的出口是一条 5 秒 toast 的原因。**
③ `client.ts` / `auth-client.ts` / `community-client.ts` 里 `errorData?.detail ||` 那一半是死分支。
④ **无损投影**：pydantic 静默丢未知键 ⇒ `load 成功 ≠ 无损`。复跑的只读探测
 （`/tmp/probe_lossless_projection.py`，只 `load_*` + 纯内存投影，**新增 0 删除 0 变化 0**）量到的读数：
 《吞噬星空》的 `worldbuilding.concepts` **27 条全部**带模型没有的 `properties` 与 `synced_from_l1`
 （丢的键逐个对账出来 54 项），其余四个分区丢的键为"无" ⇒ 作者从设定面板保存一次，
 这 54 个键就从盘上消失了，而这次保存**读得出来、也没有陈旧副本**，v5.7 这道防线管不着它。
 它要的是"模型容得下"或"迁移作者数据"。
 ⚠️ **2026-10-29 订正这两句押后的理由**：原句写的是"这两条都要求先回答**数据形状分歧**
 （AI 发明的 `no/name/what_happens` vs 模型的三层 `volumes/arcs/plot_points`）⇒ 归刀 3 一起做" ——
 **这个耦合被实测推翻**：第 0 刀落的 `extra='allow'` 底座（契约 39）**不改变判态**
 （`counts` 只看 `model_fields`，实测仍是 `filled / concepts: 27`）、也**救不了必填缺失**
 （真书 `372bf698` 那份 outline 加 allow 之后依旧 12 处读不懂），也就是说 allow 与形状分歧是**正交**的，
 不必等刀 3。**"模型容得下"这一半已落地** ⇒ 上面那 54 个键不再被吃掉，作者真填的
 `properties.importance = 10` 也不再被模型默认值 5 冒充。
 **仍欠的是"迁移作者数据"那一半**：`outline.json` 与 schema 的分歧（合法键 6 个 / 作者那份 19 个 /
 schema 不认 13 个 = 76.6%，一次往返吃掉 85.6%）要等大纲整格退出代码（作者定形「卷只作为作者
 维护的概念，代码不维护」）才谈得上，那一刀必须**整格退、不能留格去字段**（见 §十四 仍未做 ①）。

**v5.6 的变化**：**错误到人话的那条通道量了一次，两侧都在说谎**（刀 3 摸底时撞出来的）。

起因不是猜：给作者资产加"读不懂就不许落盘"这道防线之前，先拿 TestClient 量了一次
"端点写的那句 detail 到浏览器变成什么"（`/tmp/probe_error_shape.py`）。两处结论都推翻了我的既有信念：

· **后端**：`http_exception_handler` 做的是 `str(exc.detail)`，而章侧那族 409 的 detail 是**字典**
  （`project.py::_backup_refusal` 写 `{reason, chapter_id, message}`）。于是作者屏幕上一直是
  `{'reason': 'version_backup_failed', 'chapter_id': ..., 'message': '…'}` 这样一个 Python 字面量。
  `_backup_refusal_text` **特意分开的两档被拒**（"磁盘满/权限 → 腾出空间再存一次" vs
  "快照撞号 → 别再按 ⌘S，先把作品整体备份"）在最后一公里并成了一团乱码 ——
  分开说的判据没人能读，而它分开说的全部理由就是把作者支使到**对的那件**下一步动作上。
· **前端**：`lib/saveRejection.ts` 读的是 `response.data.detail`，而响应里**根本没有这个键**
  （处理器早把它换成 `message` 了）⇒ 这个"搬运后端那句人话"的函数**每一次**都落进调用方的兜底句，
  后端那句为作者写的话一次也没到过眼前。

🔴 最该记的一条：**它的测试当时是绿的**。`saveRejection.test.ts` 自带一个
`httpError(detail)` 造出 `{data: {detail}}` 的形状，注释还写着"后端 409 的真形状"——
那是测试自己造的假事实源，从来没跟盘上/线上对过账。而 `tests/test_chapter_backup_gate.py`
断的是 `exc.detail["reason"]`：那是**被处理器转换之前的中间对象**，不是送达客户端的那一份
（`test_entitlement_gate.py::denied_text` 早就写对了姿势，但它只覆盖字符串 detail 那一族）。
⇒ 判据加一条：**化身测试的输入必须是量出来的那份送达物，不许自带形状定义**。
这条比"没有走过的链等于没有那条链"更狠——走过一条**假的**链，比没走过更危险，因为它已经发过绿。

修法四条：
① `exceptions.py::humanize_detail`（新）：字符串原样；字典取 `message` 上屏、其余键进 `data`
   供客户端分支且**永不上屏**；读不懂的形状（没有 message 的字典、列表、空白串）返回 None，
   由处理器换成该状态码的默认句子 —— 宁可泛泛一句，也不许把 repr 当人话。
② 前端只读 `message`，删掉那个从不存在的 `detail` 分支（不做兼容、不留开关）。
③ 跨语言键对账（`tests/test_error_message_channel.py`）：处理器实际输出的键集合
   ↔ `saveRejection.ts` 里读的键集合，两边一起改才算过；顺手钉一条
   "app 注册的处理器就是这里测的那个"，否则测的是一条平行小路。
④ 真生产者过通道：拿 `_backup_refusal` 的**两档**被拒各走一次真 HTTP，断它们在通道尽头
   **仍是两句不同的话** —— 这条是本次修复的全部理由，抽象断言代替不了它。

验证：后端 **1813 passed**（新增 `tests/test_error_message_channel.py` 6 条），前端 `test:lib`
**173 pass**（`saveRejection.test.ts` 按量出来的形状重写，16 条兜底/不炸的分支），
**变异 7 条全杀**（`/tmp/mutate_error_channel.py`：退回 `str(detail)` / 代码名不回传 /
空白 message 也算人话 / 前端改回读 detail / 前端把 reason 当话说 / 前端不兜底 /
产品 app 没注册这个处理器）。最后一条变异杀 10 条，其中 9 条是 entitlement 那族
`denied_text` —— 它们同样依赖这个处理器，说明"通道没接上"的影响面确实是一等风险。

诚实边界：`client.ts` / `auth-client.ts` / `community-client.ts` 里那句
`errorData?.detail || errorData?.message` 的**前一半同样是死分支**，这一版没动它
（改它要连着看三个客户端的重放与 toast 策略，不属这一刀）。界面上"这次没存成"仍然是
一条 5 秒 toast，**不是**持久状态 —— 那一格与面板的"✓ 已保存"矛盾一起在下一刀（v5.7）处理。

**v5.5 的变化**：**刀 2 的最后一格机械债——409 出了防线之后，不许在端点层被换个码**（`L0-8` 那个 ☐ 闭合一半）。

文档登记的三个调用点（`create_power_system` / `create_location` / `adopt`）确实是缺陷，
但"三个"这个数字是**推论**。用 AST 只读探测按**可达性**量一遍才看见真实射程：
调用图能走到 `save_module`（409 的唯一产地）的端点 `try` 容器共 **30 个**，其中 **27 个已经放行**
（刀 1 那批 PUT 顺带做对了），**3 个把它揉成 500** —— 数字与登记的那三个吻合，
但这次是量出来的，不是数出来的。

这一格为什么值得单独一刀：409 那句话的内容是"先刷新再重做"，而 500 的惯例是"服务器坏了，重试一次"。
揉成 500 之后**动作方向正好相反** —— 客户端按 5xx 重试只会再撞一次，或者作者以为已经存好了；
那句实话死在包装层里，而后端一切正常、没有任何一条既有测试会红（最贵的一种静默）。

形状三条：
① **真链一条**（`update_worldbuilding`，一环不 mock）：面板读过一次设定 → AI 直接改掉盘上那份 →
   作者点保存 → 端点必须抛 409 且盘上保持 AI 那一版。刀 1 只在函数层验过这次拒绝，
   **"它出不出得了端点"这一格今天第一次有人走**。
② **包装层三条**（那三个新修的点）：把防线**真抛的那一个类**摆到端点面前，问它出去时还是不是 409。
   不重验防线本身；而这两个 POST 造不出"改盘正好落在读完与保存之间"那个交错时机
   （造时机要 mock 的恰恰是被验的那一格），所以这一条如实标为包装层测试。
③ **可达性封条**（防这一族再长出来）：`try` 体内能走到 `save_module` **且有接得住一切的分支**
   的端点，必须有一条**原样透传**的 `except HTTPException`（只认"接的类型对不对"有个洞：
   `except HTTPException as e: raise HTTPException(500, str(e))` 也写着 HTTPException）。
   成员数被钉成 30：数字一动 = 有人新开或关掉了一条能整份盖写作者资产的路，逼人来确认。

两条判据不抢同一件事（各打一次变异验过）：静态封条管**结构**（忘了写 / 写成换码 / 接住不抛），
动态那条管**语义**（真故障仍要报 500 —— 撤掉 catch-all 只红那一条，封条不许跟着红；
"只有真接得住一切的 try 才算掩蔽"这条限制就是为它加的，否则 47 处 broad catch 全被要求放行 = 误报）。
另钉一条**种子唯一性**：`save_module` 的定义与 `AuthorAssetOutOfDate` 的 raise 各只许有一处
（多一个入口，可达性判据就得重画）。

探测自己犯的错（第八条，第三条同形教训）：第一版把 `except Exception as e: raise HTTPException(500, …)`
的**handler 身体**也算成"认得 HTTPException"，于是 30 个揉掉 409 的端点被读成 30 个已放行、
A 档报 0 —— 一句真缺陷被测量工具整个抹平。只查 `handler.type` 之后才报出正确的 3 个。
第二个错在封条的图上：种子 `save_module` 自己是产地、不在"调用者"集合里，忘了并进去时
闭包只认到一跳的那个 `adopt`（30 → 1）。**两次都是判据看起来更绿而不是更红**，这正是最危险的方向。

验证：后端全套 **1807 passed**（`tests/test_asset_baseline.py` 19 → 24 条），
**变异 7 条全杀**（`/tmp/mutate_409_wrapper.py`：撤放行 / 放行换成 500 / 接住不抛 /
撤掉已做对的那条 / 多出第二个产地 / 新增一条对的路也逼数字动 / 撤掉 catch-all）。

诚实边界：**面板今天仍然只把 409 显示成一句错误文案**，没有"刷新并重做"这个动作
（读回最新那份、把作者刚才那次修改还给他）——那是刀 3 的一半，与"一键回退"同批定形。
`update_worldbuilding` 那条 PUT 还有一个已知盲区（`save_module` 的 docstring 里写着）：
实例从没读过该分区时没有可比来源，那次整体覆盖只靠基线兜住。

**v5.4 的变化**：**刀 2——作者资产改动卡，给刀 1 落下的坐标补上生产读者**（`L0-8` 那一格再勾两笔）。

刀 1 之后每次 AI 覆盖大纲/设定都留下一份可复原的基线，但**能复原不等于看得见**：那个坐标躺在
`nonchapter/write` 里，唯一读者是统计桶的计数。作者报的那件事（"看不出改了什么、新的是什么"）
到这一步**还没有被答复**——这一刀才是答复。

形状（章侧改动卡的同族，三处刻意不同）：
① **投影只带一个数**：`counts["asset_writes"]`（本轮改了几次作者资产）。
   判射程的那条本体仍在 `world_bible/assets.py`，投影只是它的消费方——
   界面**一律不判射程**（前端再拼一遍 `world_bible/xxx.json` 就是第二把尺子，
   而两处判错方向相反：一处漏画卡=静默，一处凭空画卡=说谎，有静态封条钉住源码里不许出现那个目录名）。
   为什么只数作者资产而不数所有非章节写入：`tracking/*.md` 几乎每轮都写，都算会让每张卡都出现、
   又多数是空的——**空卡教会人的是"这格不用看"，比没有这格更坏**。
② **清单按轮聚合、点开才查**：`/world-bible/changes/by-task` 答"动了哪几份、从哪一版起算"，
   `/world-bible/changes/diff` 现算逐行差异（`WorldBibleStorage.baseline_diff` 一个取数口，
   界面与模型侧 `read_asset_version_diff` 共用 ⇒ 两份答案不可能不一致）。
   **净基准是本轮第一次落下的那份**，不跟着后续写入换：作者要的是"这一轮把我改成了什么"，
   不是"第二次改了点什么"。
③ **没有撤回按钮**：章侧那张卡能"整体撤回"是因为落点、提案、对话三层都有确定的退路；
   作者资产的回退本身就是一次覆盖，得先回答"退到哪、算不算作者的本意"——那是刀 3。
   画一个语义未定形的按钮比缺一个更坏（有封条钉住这张卡不许出现"撤回"）。

三条实测把两个我以为不存在的洞挖了出来：
· **`SessionEventLog.__init__` 会 `mkdir`** —— 我第一版的只读口用了它，于是"看一眼改动卡"会在
  作品里建出 `agent/events/`。`test_a_missing_stream_reads_empty` 当场抓住，只读口改成
  直接解析文件（不实例化写口、不修复、不建目录）。**"只读"要证明的是整条进程**，与 v5.3 那条同形。
· **`"created"` 这个词在章侧已经有主**（`VERSION_SOURCES` 里的"本章是本任务新建的"，
  `test_attribution_has_exactly_one_reader` 封着它只许住在一处）。我的卡原本也用 `"created"`
  表示"这份文件是本轮新建的"——一条既有封条把这次撞名打红了。改值是 `no_before`，
  **不是给旧封条开例外**：一个词服务两种判定，正是它要防的病，而两侧修法确实不同
  （章侧 created=撤回即删整章，资产侧连撤回的对象都不存在）。
· **两个 URL 的产地在两层挂载之外**：只比 `project.router` 内的相对路径会放过"注册了但前缀接错"，
  所以对账打在**装好的 app** 上（`app.main.app.routes`）——拼错一个字母的表现是界面 404
  而没有任何一条 Python 测试会红，那是最贵的一种静默。

新增判据一条（既有判据的边界，不是新道理）：**"两个判据不许抢同一件事"也适用于同一个字面量**——
一个词在系统里有两种判定含义时，红的那条封条说的不是"改名太麻烦"，而是"这两件事迟早被混成一件"。
修法永远是**给后者换名字**，而不是给前者加例外名单。

验证：后端全套 **1802 passed**（`tests/test_asset_changes.py` 24 条：J 判据两侧同答案 /
 C 按轮聚合 / D 读回与四种"没有" / Z 只读 / R 同源与跨语言对账 / 增量那条路的计数），
 前端 `test:lib` **170 pass**（含三条静态封条：界面不判射程、这张卡不承诺撤回、取值域两侧对账）；
 **变异 25 条全杀**（`/tmp/mutate_card_v54.py`，后端 15 条 + 前端 10 条）；
 lint 台账不破、`tsc --noEmit` 干净。

### 只读终验（v5.4 收尾）：这张卡在作者真实作品上会说什么

交付之后拿真实作品的事件流跑了一遍这张卡（`/tmp/verify_card_readonly_v54.py`，纯读）。
**读数**：作品 `372bf698` 有 7 条会话流、`nonchapter/write` 共 16 条 —— 进卡 8 条
（全是 `world_bible/outline.json`）／不进卡 8 条（`tracking/context.md`、`world_bible/*.md`）；
无轮号的 0 条；**两条判据入口（相对路径本体 ↔ 绝对路径换算入口）不一致 0 条**；
另一部作品没有会话事件流（这张卡对它无话可说，也不谎报）。
真实 `~/.novelai`（1711 项）整条进程跑完前后对照：新增 0／删除 0／内容变化 0 ⇒ **只读成立**。

这次终验挖出的两条，比前面任何一条测试都值钱——**两条都是"真实数据与我的推论不一致"**：

🔴 **① 这张卡会说假话**：那 8 条资产写入**全部没有 `baseline` 这个键**（它们落下来那天刀 1 还没开工）。
`describe_asset_changes` 把"键缺失"与"键在而值为空串"并成了一格，界面上就是一句
「大纲 · 本轮新建，没有改前可比」——**在一份作者攒了多年、被覆盖过 6 次的大纲上替 AI 领功**，
而这一格存在的理由正是"作者分不清哪份是新东西"。
修法是加第三档 `unrecorded`（三种下落：`modified` / `no_before` / `unrecorded`），界面与模型侧
各说各的话，并补一条**取值域**的跨语言对账封条（字段名对得上不代表值对得上：值只改一边时
界面落进 fallback 那句，而那句恰好是最不该说的话）。
⇒ 老判据的新边界：**写侧对空串的承诺只覆盖写侧自己产出的事件**，而读侧的输入是**整个盘上的历史** ——
历史不会跟着新版本一起重写。（同一族的第三条：一份数据的用途变了，它当年的取巧要重审。）

🔴 **② 一次"读"会改变作品的形状**：`WorldBibleStorage.__init__` 无条件 mkdir `world_bible/` 与 `.history/`，
于是作者每点一次"看改了什么"、模型每被问一次"你改了什么"，都在一部从没被盖写过设定的书里
凭空建出那两个目录。**既有那条只读封条抓不到它**：它的 fixture 恰好先落过一版基线，
真实作品又恰好都已经有 `.history` —— 两侧都隐形（没有测试走过的链，就等于没有那条链）。
mkdir 下沉到六个 `save_*` 与 `baseline_before_overwrite`（谁落盘谁建），
补一条"什么都没建过的一部书"的封条；`candidates._save_ignored` 原本靠这个构造副作用建目录，一并自己建。

顺带改掉一句**过度断言**：`no_baselines` 原来对作者与模型都说"这份资产从没被整份盖写过 / 谁都没盖过它"，
而盘上的事件流正好反得回来（真实作品被盖过 8 次，只是那些没留档）。现在只说**机制之内**的事：
「留档机制启用以来它没被整份盖写过（更早的改动不留档，不等于没改过）」。
⇒ 判据：**一句话的射程不许超过它手上的数据能作证的范围**——这条对文案也成立。

测量工具自己也是不合格品，三处都在这次修掉（第八条又一次兑现）：
· 脚本 docstring 写着"全程 `USER_DATA_DIR` 指向临时目录"，代码却从没设过那个变量 ——
  于是第一跑那次"只读探测"**真的**写了 `novelai.db`、`project_state.json` 与两类日志。
  **声明不是实现**；而且快照必须在 import **之前**拍，才盖得住导入期副作用。
· 事件目录我手拼成 `_RELATIVE_WB.parent.parent/agent/events`（这个路径不存在），
  两台作品都被误报成"没有会话事件流"。落点只有一个产地：`session_event_log_path(...).parent`。
· 指纹原来只数文件——**一个新增的空目录看不见**，而那正是这次要抓的东西。含目录项重拍才算数。

诚实边界：这张卡**还没有真机验收**（打包产物里点开的样子、慢盘上的手感），
它由测试与封条保证形状；`.history` 的"列版本 / 读更早那一版的原文"仍不提供——
`baseline` 省略时只给"最近落下的那一版"，作者要往回看第三版还没有入口（读者=历史面板，刀 3）；
面板上 409（陈旧副本）仍只是一句错误文案，没有"刷新并重做"的动作；
 **真实作品里那 8 条旧事件永远只能是 `unrecorded`** —— 卡会说"这一轮改了大纲，但系统里
 没有动手前那一版"，不会假装能对照（刀 1 之前发生的覆盖，谁都退不回去）。

🔴 终验还登记了一条**射程的真实缺口**（不是 bug，是待定的范围）：那位作者把设定写成
`world_bible/tech_base_v3.md`（这一轮被写过 4 次）与 `world_bible/story_outline.md`（1 次）——
五个 json 之外的文件**不进这张卡**，而有一轮（`session_1_179151` 轮 26）只动了这一类文件，
于是 `counts.asset_writes=0`，**整张卡不出现**：作者问"你改了设定吗"，这一格无话可说。
射程为什么仍只圈五个 json：那些 md 没有结构、没有面板、也没有"模块"这个坐标，
把它们抓进来就要先在界面上回答"什么算一份设定"——那是**第二把尺子**，与步 A
（大纲/细纲/章纲三层定义，至今待作者书面确认）是同一件事。刀 3 定形射程时一起回答。

**v5.3 的变化**：**刀 1——非章节作者资产的写侧防线**（新开 `L0-8` 那一格；作者报的"让 AI 重设大纲和设定，
看不出改了什么、新的是什么"的第一刀）。

先记这一刀挖出来的东西，因为它比"补个备份"值钱：**作者看不见非章节改动，根因不是 UI 少一个按钮，
而是整个系统的记账单位只有"章"**。提案闸门、版本快照、整体撤回、改动卡、采纳/拒绝统计五件事
全部以章为坐标；`nonchapter/write` 那条事件里连旧值新值都没有，投影还把它登记成 `_SILENT_EVENTS`
刻意不摊开 ⇒ 全链路没有任何一处知道"这里发生过一次整份覆盖"。八处断点逐条列在 `L0-8`。

🔴 顺带炸出的第二条真缺陷（这条最贵，也是"看不出新的是什么"的另一半）：**`WorldBible` 实例缓存
不做陈旧检测**。`WorldBibleManager._instances` 按项目长期持有实例、六分区懒加载；AI 直接写盘之后
面板读到的还是内存里那份旧对象，作者一保存就把 AI 的成果整份盖回去——**而且是双向静默**：
prompt 明令"过程由系统展示、不必复述"，系统恰在此沉默。`manager.py` 里那段注释记着
"曾有一整套 mtime 变更检测 + `to_context()` 因零调用方被删"；**这次它有了真读者**，
接回来的形状是指纹而不是渲染。

形状（三道，各管一件事）：
① **基线**——判据只有一个产地（`services/world_bible/assets.py`：五个模块 + 对作者说话的名字 +
两种来源），`write_file` / `edit_file` / `json_edit` 三个写盘点共用它。**各写一遍"什么算大纲文件"，
迟早有一处认得 `outline.json` 而另一处不认得**，那种漏法不报错、只让覆盖继续静默。
射程只圈 `.novelai/world_bible/<module>.json` 这一层：不做模糊包含（误抓会让作者看见一堆根本没发生的
"改动防线"）、不顺手建目录、`.history` 里的副本不算本体。**存不下就抛、这次覆盖中止** ——
旧 `_create_version` 把失败吞在 `except` 里，于是"有备份"在失败时与成功时长得一模一样；
中止时回给模型的是一句实话，不是"写入成功"。清理按**文件名**而不是 `st_mtime`
（`copy2` 带来源 mtime ⇒ 作者从外部恢复一份旧版那一次，刚落的基线排在最旧、被删掉，而覆盖照样成功），
而且**只算这套机制自己落下的那些**：只读终验在真实作品的 `.history` 里看见旧格式的备份
（名字里没有 origin 那一段，2026-10-22 实测一部作品 8+2 个、另一部 6 个），而这条防线每次覆盖
都落一份，名额很快就会轮到它们 ⇒ **防线不许成为删掉作者既有历史的起因**（它防的正是不可逆损失）。
② **不盖回去**——`storage.fingerprint`（`size + st_mtime_ns`，**禁止加缓存**）：分区每次被读都登记来源，
指纹对不上先重读（作者因此看得见 AI 的新版），`save_module` 落盘前再对一次，对不上抛
`AuthorAssetOutOfDate`（409："你手上这一份是旧的，这次保存没有执行，请刷新后重做"）。
③ **坐标进事实源**——`nonchapter/write` 加 `baseline`（改前那一份的文件名）。仍然只有原始事实：
不存分类、不存 diff（diff 是两份快照的派生值，谁要展示谁现算，与章侧同一条规矩）。

新增一条判据（是既有条目的细化，不是新道理）：**"两个判据不许抢同一件事"允许同一件事的两面并存** ——
基线管"覆盖了也能复原"，409 管"覆盖根本不发生"，它们回答的是两个不同的问题，所以两条都要；
反过来，若为它们再写第三条"改动是否值得保留"，那一格今天无人判定，就是抢话筒。

验证：全套 **1778 passed**；`tests/test_asset_baseline.py` 19 条（J 射程 / W 三条工具链真调盘 /
中止那一格 / E 坐标 / C 陈旧副本），**变异 11 条全杀**（`/tmp/mutate_asset_v53.py`）；
另有一条**反向**判据（读完就保存绝不自冲突）与一条**配对**封条（埋点与基线必须成对出现在同一批文件里，
多一个写盘点漏配基线当场红）；lint 台账不破。
**只读终验在真实作品上推翻了一条推论**（读数与两条测量教训记在 `L0-8` 末）：
一道防不可逆损失的防线，自己差点成了删掉作者既有历史的起因。

诚实边界四条：**"可复原"今天只是运维可复原**——`.history` 的读回入口与模型侧同族工具（刀 1d）
故意推迟到刀 2 与交付卡一起进来，零读者的 API 是本项目的复发病；
**作者报的那件事还没正面答复**——"看得改了什么"要等刀 2 的交付卡（由事实源生成的 `change_report` 节点，
并把 prompt 那句"不必复述"改成有条件）；面板对 409 只到今天那句错误文案，没有"刷新并重做"的按钮；
三个调用点（`create_power_system` / `create_location` / `adopt_candidates`）所在函数没写
`except HTTPException: raise`，那里真撞上会呈 500——消息仍是对作者说话的那句，码子不对，如实登记在格内。

**v5.2 的变化**：**「没有任何一轮接住的话」从诊断行升成一等输出，并给一个原地出口**（②那一刀；三层形状的第二层）。

先记这一刀真正挖出来的东西，因为它比改动本身值钱：**那条诊断一直在指错事件**。
`unattached_user_message` 的 `seq` 取的是"当前这条事件"（覆盖路径）或"折叠走到哪儿"（流末路径），
而 `detail` 是"被丢掉的那句"——于是盘上那条 #1210 说的话被报成 `#1212`，
我自己第一天读它就被那个号骗了一次。`detail` 还为了塞进那一行裁到 80 字。
**两个取巧在"留个痕"这个用途下都无害**：一行摘要、一个大致位置，读的人能明白就行。
可这一刀的用途是**让作者拿这句话去重发**——用途一变，裁字就是丢字，错号就是指到别处去。
判据一条：**一份数据的用途变了，它当年的取巧要重审**（"不裁原文"这条投影里早就有，
`user_text` 就为了同一件事拒绝过 `turn/start.user_input` 那份 500 字摘要）。

形状（为什么是**移出**而不是并存）：
`Transcript.unclaimed_user_messages = ({seq, ts, text})`，条目带**那句话自己的**坐标与**不裁的原文**；
`unattached_user_message` 这条 kind 整个撤掉，两处产地（`USER_MESSAGE` 覆盖、`flush` 收尾）都改成交出一等条目；
界面上它列在时间线之后、**刻意不声称位置**（每格带着 `#seq · 时间`，所以"当时没人接住"不会被读成"这是最新的一句"），
虚线灰字而不是琥珀色警报 —— 给它出口，不给音量；出口是「放回输入框」，
判据复用 `planUnsentRestore`（输入框里有作者正在打的字时**一个字都不盖**）：
两件事实不同（一条从未送出去、一条送出但没被接住），**尺子同一条**，所以共用一份而不是各写一遍。
不并存的理由与 v5.0 那条同形：同一件事在两处各说一遍，作者学不会该信哪一处。

验证四条链：① 投影两份测试 52 passed（新增 4 条：原文不裁、坐标指对自己、三句各带自己的号、
一等条目且不进诊断账）；② **双路等值**（逐条喂 + 合并 == 全量重放）现在覆盖悬句——
顺带补上一个一直没被看住的空档：**前端那份翻译里"只追加"的账没有对过账**
（字段清单那条对账只管轮次级标量），现在诊断与悬句两份都在 `test_the_frontend_merge...` 里对；
③ 形状对账（后端序列化 ↔ `transcript.types.ts` 镜像）加了一格 `UnclaimedUserMessage`，
并再比一次**产地**：折叠真产出的那个 dict 的键必须与登记的一致——两边清单一起漏登记也算绿的空档堵上了；
④ 变异 9 条全杀（`/tmp/mutate_unclaim_v52.py`）：裁字 / 坐标退回"折叠走到哪" / 流末那句既不记账也不出补丁 /
增量那侧把追加挪到 `turn=None` 早退之后 / SSE 那份序列化漏字段 / 端点那份漏字段 /
挂新句忘更新坐标 / info 也认领 / 前端翻译不并悬句。
三条一开始"存活"是因为**期望集合写窄了**（额外红的几条逐条核过输出，都是在比同一件事的坐标），
不是判据打偏——这也是"报存活之前先看它打歪的是不是那条"的另一面。
⑤ **盘上真实数据只读终验**（`/tmp/verify_unclaim_v52.py`，7 条真实会话重折）：
`unattached_user_message` 彻底消失、案发现场 turn 25 仍挂着那句话且诊断零条、
**且当前真实数据里悬句 0 条**（认领规则已把唯一一例接走了）。

诚实边界两条：**界面上那一格还没有真实样本**——它由单测与双路等值保证形状，
措辞与手感要等下一次真的发生（进程在 `turn/start` 前被杀）时才见得到；
撤掉的判据不留空转（`test_subagent_spawn.py` 里那句按 kind 找的断言改成了查 `unclaimed_user_messages == ()`，
留着它永远为真）。剩下的 ③（诊断条说人话、代码名不上屏）现在目标更清楚了：
能行动的那一半搬走之后，还挂在那条横幅里的**全是"过程记录缺格"这一类**。

**v5.1 的变化**：**输入框的卡顿——拆掉"打字牵动会话投影那棵树"这条边**（作者实测报上来的手感问题，问的是"是不是渲染问题"）。

定性先说清：**是渲染问题，但不是"某个组件画得重"，是订阅挂错了树**。四步，每步都有产地：
① `ChatPanel` 整份 `useChatStore()`（不带 selector），而输入框的 `value`/`onChange` 就挂在它身上
⇒ 每敲一个字，整个面板 re-render；② `listTurns(transcript)` 在 hook 里**裸调**（无 memo）
⇒ 每次 render 重排一遍并交出一个新数组身份；③ 全仓 `src/components/` 里 `React.memo` **零命中**
⇒ 每一轮卡片、每一个工具格、每一张任务改动卡跟着 reconcile（那条真实 fork 会话：28 轮、turn 26 单轮 26 格）；
④ 两个 effect 各带一次**强制同步布局**：自适应高度那次 `height='auto'` 再读 `scrollHeight`（依赖 `currentInput`），
与「滚到底」那次 `scrollIntoView`（依赖那个每次都是新身份的 `turns`）——后者还会把作者往上翻的视线拽回底部。

排除过的三个嫌疑都验过，不是推论：打字期间没有任何网络与折叠；委派格那条 `loadChild` 的依赖是稳的
（`hydrate` deps `[putOther]`）而 `requestChild` 在 `loading/ready` 直接返回 `read:false` ⇒ 不是一键一次 GET；
`JobsStrip` 的轮询（3s/20s）state 只在自己那一格 ⇒ 不牵动 ChatPanel。

交付的形状：新格 `ChatInputBar.tsx` 自己用 selector 订阅 `currentInput`，`ChatPanel` 一条都不读它
（要把原文退回输入框那两处走 `getState()` / `setCurrentInput`——**事实源仍是那一份 store**，
「没送出去退回原文」与将来②「把悬句放回输入框」两处写手都找得到它，不许长出第二个产地）。
`JobsStrip` 作为 children 交进去，**版式一寸没动**；`handleSend` 换成同步的 `dispatchMessage(text) -> boolean`
（返回受理与否，"字留在框里"还是"清空"由它决定；`send` 自己把错误收进 `onError`/`onUnsent`/`onStreamBreak`，
这里不该 await 一条流）。依据不是性能技巧而是归属：**作者正在打的这几个字从来不是会话投影的一部分**。

封条：门禁测试 **T 组 3 条**（`backend/tests/test_release_gate.py`）——投影树里不许出现整份订阅 /
`s.currentInput` / `<textarea`，反向钉 `ChatInputBar` 真在订阅那几个字且真被挂上屏（否则"把输入框删掉"也算绿），
整仓不许任何组件整份订阅 chat store。变异 6 条全杀（`/tmp/mutate_render_v51.py`，各打一种真实退化，
且要求红在**预期的那条断言消息**上）。测量教训再记一次：**t02 第一次是存活的**——我写的
`useChatStore\([^)]*s\.currentInput` 被 `(s)` 里那个右括号截断，于是这条判据连自己的样本都抓不住，
**绿着而什么都没看**（第十条又一次兑现：报绿之前先确认锚点与射程）。

现成的封条也抓到了这次搬家：`src/lib/modelCatalog.test.ts` 那条「两处屏幕都得有『去配置』入口」
扫的是 `ChatPanel.tsx` 的源码，按钮随输入区一起搬进 `ChatInputBar` 之后它当场红。
**判据没坏，是锚点随归属迁了**——随迁的方式是"那一屏 = 面板 + 它渲染的输入区"两个文件合起来判，
并补两条：`<ChatInputBar` 必须真被挂着（否则入口搬成一个没人渲染的孤儿，而"删掉输入框"也能让原判据绿）、
拆出去那一格的入口仍要受 `needsKey` 门控（配好 key 之后那一屏得回到安静）。两条各做了一次变异确认
（改名 / 去掉门控 ⇒ 各自红在预期的消息上）。

诚实边界三条：① 这条钉的是**形状**，不是毫秒——手感要真机确认（与"真机打包验收"并成同一次）；
② 射程认这两个文件名与 selector 那种写法，改用 `useShallow` / `subscribeWithSelector` 绕过它看不见；
③ 同族还留着两处**没动**：`ChatPanel` 对 `useNovelStore()` 也是整份订阅（流式期间作品状态一变就重算投影树），
`listTurns` 仍然没有 memo（打字不再触发它，但流式每帧都重排一次）。它们都不在"打字"这条路径上，
等真机读数决定动不动——没有读数就改，等于把 v5.0 那条"真而不值"的病换了一个方向犯。

**v5.0 的变化**：**投影补上「失败 notice 认领悬句」这一格——作者报的那条诊断整条消失，而不是被压掉**。

起因是用户贴来的一条前端提示：`事件流有 1 处对不上 … unattached_user_message #1212：总结一下当前的大钢和世界观`。
查下来的定性很重要：**数据没坏、投影没算错、提示也不是误报**——那句话确实悬着。缺的是投影的一条认领规则：
`user/message` 只由 `turn/start` 认领，而轮在 `turn/start` **之前**就死掉时（盘上实测：`desktop` 角色缺
`AINOVEL_GATEWAY_URL`），下场落的是一条**带盖章轮号的 `notice(kind=failure)`**（seq 1210 → 1211 相隔 1.1 秒）。
系统当时已经回答了她，只是那个回答不长成轮次的形状，于是投影认不出它是回答——那句话就在 7 天后以全局诊断弹回来。

判据两条，值得留档：
1. **提示的分配尺子是「接收人 × 现场 × 时效」三件齐**。本案三件全缺（作者对"缺环境变量"无从行动、不在现场、
   迟了两天），所以修的是代码，不是劳烦作者。这条尺子不否定 [transcript-projection.md §7.1 第 3 条](./transcript-projection.md)
   ——「`diagnostics` 是输出的一等字段，不是日志」，因为账本静默截断是全场唯一系统内发现不了的错，唯一证人是作者。
2. 它的镜像才是本案真正的病灶：**「真而不值」的提示比假警报更阴险**——它一个字都不骗人，它消耗的是**所有真警报的可信度**。
   误报会让机制被无视，这条已经钉过；一个又真又不值的提示会让作者学会"看都不看就划掉"，而那一下正好把真警报也划掉。

交付的形状（改动只有 `transcript.py` 的 NOTICE 分支一处 + 4 条测试）：带盖章轮号的 `failure` notice 把悬句挂进
它死掉的那一轮并标 `status="failed"`，同时清掉悬句——不清就是时间线与全局通知**双表达**（两个判据不许抢同一件事）。
边界两条都朝保守侧：① **只认 `failure`**（`info` 不是下场，真回答随后就到，提前认领等于把话从回答者手里偷走）；
② **只认事件自带 `turn` 盖章的**（缺 `turn` 时坐标回退成"当前轮"，拿别人的轮次认领悬句就是把话钉错地方）。

验证三条链都走了：① 投影的两份测试 49 passed（`tests/test_transcript_projection.py` 37 条 +
`tests/test_projection_out.py` 12 条）；② 行为变异 5 条全杀（`/tmp/mutate_claim_v50.py`：退回只认 `turn/start`、
info 也认领、无盖章也认领、不写 `failed`、不清悬句——各打一条真实回归）；③ **盘上真实数据终验**
（`/tmp/verify_claim_v50.py`，只读：`~/.novelai` 全部 6 条真实会话事件流重折，`unattached_user_message` 归零，
那条 fork 会话的 turn 25 = `failed` 挂着"总结一下当前的大钢和世界观"、turn 26 = `completed` 挂着 `retry`；
跑前后对 1654 个文件拍 (mtime_ns, size) 快照逐字节相同，证明这趟探测不写盘）。
**前端零改动**：`ChatPanel.tsx` 的 `SETTLED` 早已含 `failed`、`turn.user_text` 气泡现成——认领一落地，那句话自己就回时间线了。

剩下的两刀（已定形，登记在 `L1-9` 那行的"仍开着"里，本轮**不动**）：
**②出口刀**——真无人认领的消息（连 failure notice 都没有）进时间线并给原地「重新发送」，光有提示没有出口等于把锅甩给作者；
**③降噪刀**——全局诊断条只留"事件流本身坏了"那一类，且今天把 `d.kind` 代码名（`unattached_user_message`）直接上屏，作者读不懂。
实测教训照记：断言又一次凭记忆写错（`TurnProcess.user_text` 默认是 `''` 不是 `None`）；变异锚点必须先核对代码原文；
**并发跑两个变异实例会互相打歪**（第八条用在操作自己身上）——`finally` 还原确实生效，但收结果前必须 `git diff --stat` 核盘面。

**v4.13 的变化**：**第 3 步——离线许可换非对称（Ed25519），"撤 HS256 自签通路"从散文变成机器检查**（用户定形：本地签发 CLI + 硬件序列号）。

交付的形状：`app/core/license.py`（provider：读 `USER_DATA_DIR/license.json` → Ed25519 验签 →
校**本机硬件序列号** `IOPlatformSerialNumber` → 校到期 → **任何一步不过都落回 FREE 并附一句原因**，
`GET /api/license` 把原因递到界面）；`entitlements.current_plan()` 从此读这个 provider——
第 2 步留的插槽闭合，R4/S4 两条判据合起来才让"恒等 FREE"与"没接线"在测试上分得开。
运营侧两把 CLI（`scripts/gen_license_keys.py` 生成密钥对：私钥 PEM 落仓库外 + 打印公钥贴进
`LICENSE_PUBLIC_KEY_B64` 唯一常量；`scripts/sign_license.py` 按 邮箱+序列号+档位 签发）。
**公钥今天刻意留空**：私钥必须由运营者本人生成保管，空 = 机制未启用，provider 明说
"公钥未配置"（不是"没有许可证文件"——两句分开，指对的才是能修的地方）。

三条验收全有测试（`tests/test_license_provider.py` 11 条）：① 验签失败（改一个字节、换一把钥匙）；
② 设备漂移（别人机器的序列号）；③ **重装后同账号重新激活**=同一份文件放回原位即恢复 PRO，
离线可用、零联网、不求人。签发端真加载 `sign_license.sign()` 走完整往返——`canonical_payload_bytes`
全仓只许一个产地（S3），两边各算字节 = 一张证两台机器各认各的，那种 bug 只在作者电脑上发生。

诚实边界两条：**`email` 今天不参与桌面验签**（桌面没有外发账号体系，`local@local.dev` 是单机镜像；
它是运营侧签发/吊销的记录字段——账号做强等第 4 步）；**公钥贴进代码是运营者的手动一步**，
我不替任何人生成生产密钥，也不在仓里放任何能签发的东西。

S 组判据三条 + 行为变异 7 条全杀（`/tmp/mutate_s_v413.py`：对称 import 回来、公钥第二产地、
canonical 复制、拔线退常量、公钥贴歪、设备检查删、验签失败吞成放行——后两条打的是验收测试本身）。
测量教训继续记：s07/s08 的 expect 关键词**第三次**凭记忆写错，加上 harness 自身的 replace 模式
没落上还连跑两轮"没变"——**patch 脚本必须断言"落上了"**（assert old in text），否则修的是空气。
一处真 bug 是测试抓出来的，修代码不修测试：没配公钥时任何文件先报"公钥未配置"，
**这个检查必须放在读文件之前**（第一版放在验签深处，坏文件先撞"读不出形状"，指错要修的地方）。

**v4.12 的变化**：**第 2 步——L1-1 权益判定点 `feature_allowed` 做出来并挂满**（决策⑥后果①的判定点那一格）。

形状（全部按既定定形，不留第二处判断）：判定点住在 `backend/app/core/entitlements.py` 单点——
`FEATURE_PLAN`（能力中文名 → 最低档位）＋ `current_plan()`（provider）＋
`feature_allowed` 纯函数＋ `require_feature`/`check_feature` 两种挂点；挂点实测 **66 处**
（64 个 HTTP 端点依赖 + 2 处进程内：agent 工具 `analyze_structure`、`style_snapshot`），
每项能力的读与写端点都过闸。**生产语义 = `FEATURE_PLAN` 全 FREE**：付费通路（第 4 步）与
离线许可（第 3 步）都还不存在，今天翻任何一行 = 从免费作者手里夺走已在用的东西；
第 2 步交付的是**"放开收费 = 改那一行，而那一行下面已有真闸"**——
`tests/test_entitlement_gate.py` 24 条里每项能力的 (a) FREE 放行与 (b) 关档位即 403
**打的是同一个挂点**（两头不同边 = 测出两条不存在的通路）。
R 组判据 4 条：登记表 ↔ `PRICING_CAPABILITIES` ↔ 挂点 ↔ 官网清单**四方同名**，多一少一都红；
每项登记的能力必须有真挂点（`get_active_subscription` 零调用方躺半年的复发病）；
非 FREE 的能力不许仍躺在"所有账号共用"那份对外清单里（**为放开那天预先钉死**：翻一行不动文案=红）；
`current_plan` 零参数且不摸 request/env（`/payment?amount=0.01` 同族的"档位客户端说了算"）。

三条实测读数（都改了原本的推测）：
· `ws_agent.py` 里**没有 WebSocket**——案头入口是 `POST /chat`（SSE）+ `GET /chat/history`，两条普通 HTTP 路由；
· "文风基线测量"**没有独立端点**：产地链是 L1 落盘 → `style_snapshot()` 现量 → 注入段/notice 两个出口，
  挂点落在这个共同取数点；真降档时它对 agent 轮次的影响（静默缺席还是整轮失败）留给第 3/4 步定形，登记未扩射程；
· 403 的 `detail` 会被 `http_exception_handler` 改名成 `message`——测试断的是送达客户端那一份。
5 处"跨能力没挂"的边界如实记在测试文件与本格（章节正文读写、提案任务链、案头会话列表等——
挂上就是判定点管没登记的事）。

三条测量教训：判据第一版读 `FEATURE_PLAN` 只认 `ast.Assign`，**带类型注解的赋值是 `AnnAssign`**——
 登记册读空、4 条判据一起红在自伤（首跑就兑现"读不出登记册 ⇒ 报红不报绿"）；
 provider 对账体若用 `ast.dump` 会把 docstring 卷进关键词比对，改 `ast.unparse` 去 docstring；
 harness 第一版把**收集期中断读成了绿色**——r01/r06 的变异让 `test_entitlement_gate` 在收集期就
 `KeyError`、整套测试站不起来（连 `test_release_gate` 都没跑），"一个 FAILED 都没有"被误报成
 SURVIVED。手工落同一个变异直接看 pytest 原始输出才撞破：收集期红是**最硬的被抓住**，不是存活
 ——第八条用在测量工具身上，这一轮的形状是"harness 只认 FAILED 不认 ERROR"。
 变异 6 条全杀（`/tmp/mutate_r_v412.py`：r01/r06 收集期拦下、r02-r05 断言击中），
 含 r05"用环境变量当档位来源"——第 3 步许可文件的合法形状（验签过的许可证）与这条非法形状
 （env 自选 pro）由同一条判据的报错文案分清楚。

**v4.11 的变化**：**第 0 步第二刀——L0-4 依赖格：每个直接依赖声明都要有一个读者**（用户定形"按定形清单全删"）。

对 :227 那条"28 个零 import"的登记做了逐条实测复验（42→43→现存 23 条声明的账全部重对），删掉 **19 条声明**：
· **14 条从此不再装进环境**（minio、transformers、onnxruntime、numpy、llama-cpp-python、huggingface-hub、
  networkx、qrcode、e2b-code-interpreter、python-socketio、pytz、aiofiles、ujson、email-validator）；
· **5 条收敛为传递依赖/extras**（requests→stripe/alipay/wechatpay 的 SDK；cryptography→`python-jose[cryptography]`；
  uvloop/httptools/websockets→`uvicorn[standard]`）——包还在环境里，撤的是"直接声明"这第二产地。
site-packages 实测 **630M → 324M**。🔴 **修正本文一条被实测推翻的归因**：:230 曾写这格连着
"产物体积（现测 193MB 那个数）"——**PyInstaller 按 import graph 收包**，零 import 的大件从来没进过产物，
193MB 的主体是 Electron；真正省下的是环境体积、镜像、安装时间与攻击面（第八条：先怀疑测量与归因）。

两条判据（Q 组）各钉一个方向，**两次"差点误删真通路"的实测都长在了形状里**：
· `test_the_withdrawn_dependencies_do_not_grow_back`：19 条点名禁令（同 v4.5 撤通路的钉法）。
  真要接本地模型/对象存储那天：**声明、代码、映射表、撤名单一次做齐**，不许"先装上再说"。
· `test_every_direct_dependency_declares_a_reader`：现存每条声明的读者要可对账——
  ① import 映射表（**缺项报"这张表不全"，不报绿**——jsonpath-ng 的 import 名是 `jsonpath_ng`，
  探测第一版按包名猜，把它错报成零读者）；② 机制豁免各带 (机制说明, 证据文件, 证据正则)——
  证据是盘上的字符串形状（`postgresql://`、`schemes=["argon2"]`、`File(...)`），不是注释散文
  （**python-multipart 是全套测试抓回来的**：fastapi 在解析 `UploadFile = File(...)` 依赖那一刻
  就要它，仓内没有一行 import——"读者 ≠ import 行"）；③ extras 宿主对账打在**解析后的声明行**上——
  q05 变异当场抓出我 grep 整个 pyproject 会被**自己文件头注释里的宿主名**蒙混（N03 的产地蒙混同族、方向相反）。
**变异 6 条全杀 + 1 条射程边界如实登记**（`/tmp/mutate_q_v411.py`；q06：把 psycopg2-binary 的声明**删掉**
判据不红——Q 组管"声明要有读者"，不管"该在的声明别丢"，后者属 docker 部署链的实测格，不伪装覆盖）。

**v4.10 的变化**：**按决策⑥次序动第 0 步的第一刀——交付通道的"产物名/目录/版本要有产地"**（`L0-4` 那一格 ☑）。
摸底不是读代码读出来的，是拿 `ls -laR dist-electron` 与 `git log -S` 对出来的四个事实：
① `build_electron` 判成功用 `[ -d 输出目录 ]`——目录被历次残留撑着，**判定恒真**；
② `show_results` 对输出目录做按扩展名的无条件 glob——盘上躺着 10-15（189,288,860B）与
10-16（193,957,953B）两个 zip，**报告把陈年残留一起念成"本次打包结果"**；
③ `dmg` 自 `489353ed5`（2025-11-11）起就在 `mac.target` 里，而它在本通路**从未跑通过一次**
（每次崩在 IDE 沙箱对 `/Volumes` 的拦截上，:2156 记着原文）——配置替一条没人走得通的通路背书了 11 个月；
④ `build.artifactName` 没声明 ⇒ 产物名的产地是 electron-builder 的**默认模板（仓外行为）**，
产品名带着空格混进文件名（`AINovel Editor-1.0.0-mac.zip`）。

交付的形状：打包脚本立一个 `mktemp` 时间基准，**成功=本次产出了安装包**（安装包 `find … -newer`、
后端二进制 `-nt`——同一条通路两种口径一起改，否则下一个人还是拿残留念成新产物）；
`artifactName` 在仓内声明（含 `${version}`/`${arch}`/`${ext}`、无空格），脚本用 `node -e` 从
package.json **读**输出目录与版本，bash 里不许写第二遍字面量；`dmg` 从通道撤出（zip 交付已定形，
真机放开沙箱再验证一次才能加回来）；`.AppImage/.deb` 报告分支随 `096103de6` 的 Linux 撤除决定删净。
判据三条（P 组）：判定/报告**同源**消费同一份新鲜清单、名与目录与版本**有仓内产地且从产地读**、
报告射程与 target 声明**两个方向对账**（N01 那条洞——两个方向都从一侧出发就看不见另一侧的孤儿——
在打包通路的即时兑现）。**8 条变异全杀**（`/tmp/mutate_v410.py`），另有两条测量教训：
· p01b 变异落盘后先撞断的是「后端用了另一套新旧口径」那条**正向**断言——同一条判据、打的偏不到别处，
  但 expect 写死"该红的那句消息"就得跟着实测改；
· 本轮 harness 初版 **3 处 expect 关键词记错**（把 docstring 里的话当成断言消息），`m04` 的教训原样重演——
  **expect 要照抄盘上断言消息，不能凭记忆**（第八条第二次用在测量工具身上）。

本格仍差的半句：**"未签名包怎么打开"那句话要等真有包可交时写**（页面今天没有产物链接，先写就是
替不存在的通路背书）；跨机实测（第二个人 clone 出来跑同一条门禁）也仍在本格外。

**v4.9 的变化**：**按决策⑥的次序动第一刀——修「章节写入 → 索引跟上」这条边**（`L0-7` 主链 ☑）。
它不是"顺手修个 bug"：决策⑥把收费点定在"可核验的连贯性与人机分工"，而这条边坏了之后
账本、图谱、圣经候选全都少一章 ⇒ 任何一份体检报告都在替不存在的完整性背书。
细节、验收与两条测量教训（等价变异 + expect 名字写错）都记在 `L0-7` 那一格里。

同一版还换掉一个**借来的名字**：AI 助手对外叫「妙笔」（面板标题甚至写着「妙笔生花」），
而这两个名字在 2026 都是别人已在用的 ⇒ 产品内外统一改叫**案头**，并加一条判据：
借来的机制名不许回来，而新名字必须真在界面上（两个方向都钉）。变异 4 条全杀
（`/tmp/mutate_naming_v49.py`：两棵树各放回一次旧名、换新名失败一次、撤注释豁免一次）。
⚠️ 第四变异第一版写成 `if False and any(...)`——那**关掉了整条判据**，于是"什么都不会红"被误报成
"封条无牙"。撤守卫的正确形状是删掉那半句守卫本身。⇒ **报存活之前先确认变异打的是那半句，
而不是整条**（第八条用在测量工具身上，形状又新了一种）。

第 1 步的后半也在这版里闭合：`L1-9` 的**标签那一半**——来源取值从"两侧各列一遍"收成一份登记册
（`chapter_version_manager.VERSION_SOURCES`），界面上补 `created`、删零产地的 `pre_polish`，
判据做**三头对账**（谁产出 ↔ 登记册 ↔ 界面那句人话）。变异 6 条全杀（`/tmp/mutate_labels_v49.py`），
其中 o04 必须两段串联才打得到"攒尸体"那一条：只加登记不配标签，先被方向一拦住，
那条红不属于第三方向。

**v4.8 的变化**：**钉下第 6 条前提决策——盈利模式：卖「可核验性」，不卖产能**。

这一条不是从我们想要什么出发，是从两边的实测出发：

· **渠道端把"堆量"定价成负值**（2026 年内）：番茄 5 月把"AI 粗制滥造"列为四类严禁低质之一、
  7 月单月拒签 AI 生成/空洞水文类 **16 万本**、处置违规账号 5621 个；9 月三份新规把全勤从
  "日更 4000"抬到"月更 20 万 + 听读 ≥1500"，结算口径从**多更**改成**读完率**。
  ⇒ "每月 N 字额度"这种卖点不只是我们没实现（v4.7 撤掉的那批），它在渠道那一侧**正在贬值**。
· **平台检测认的是文本特征**（困惑度/爆发度、词频异常、句式对称、模型叙事指纹），
  不是"有没有调 API"。⇒ 作者的刚需从"写得快"换成"**投稿前知道自己险在哪，并且能向编辑出示人机分工**"。
· **agent 定价偏好一年内的迁移**（G2 对 1019 位 B2B 决策者的 2026-07 调研）：认为按席位公平的仅 **9%**，
  pay-as-you-go **38%→57%**，按结果 **11%→19%**，固定价 **35%→21%**；46% 说运行成本超预期，
  接受变动支出前要的东西依次是**实时用量看板 → 月度硬上限 → 每结果成本 → 路由到更便宜的模型**。
  74% 愿意在续约时换供应商。
· **垂域那一档真正跑通的收费结构**（蛙蛙写作：注册 50 万、MAU 25 万、付费率 11.4%、付费次留 95%）
  是"作品级字段结构 + Agent 规划 + 记忆机制 + 平台变现闭环"四件一起卖，
  而**不是**编辑器；国内码字工具存在 ¥76 终身买断，阅文/番茄作家助手基础版**免费**
  ⇒ "编辑器 + 云同步 + AI 续写 + 一键发布"已被打成零价。

⇒ 于是能收钱的只剩一样东西：**这份稿子的连贯性与人机分工是可以被核验、被出示的**。
它同时满足三件我们一直在钉的事：有产地（版本快照与逐行 diff、章节来源标签、状态账本、伏笔回收、
文风漂移、AI 味清单）、不破隐私叙事（报告在作者本机生成，正文不过我们的服务器）、
不靠转售算力（与决策①的 BYOK 结构同向，毛利 60–75% 那一族）。

**四条连带后果（都是不可回避的，不是愿景）**：
① **档位解锁的是功能开关，不是额度** ⇒ `L1-1` 的判定点形状定了：一个 `feature_allowed(...)` 单点 +
   每个解锁项一条"关掉档位则该功能不可用"的测试。**字数/token 配额整条移出射程**；
   唯一可能的计量是"**体检报告按份**"，那计的是报告次数，与模型账单无关。
② **本地解锁必须非对称离线许可**：今天 `SECRET_KEY` 是 `HS256`（对称），"客户端能验签"与"能签发"
   是同一把钥匙 ⇒ L0-6 与 3c⑤ 那条同根债**从安全债升级为收费前提**：私钥只在运营侧、公钥随包、
   许可证绑 (账号, 设备, 档位)。没有这一步，第①条做出来的判定点就是给人白送的开关。
   ✅ **v4.13 交付**：Ed25519 离线许可（`app/core/license.py` + 运营侧两把 CLI + 硬件序列号绑定），
   "撤 HS256 自签通路"钉成机器检查（判据 S2：许可通路里 import jose / 读 SECRET_KEY / 值 "HS256"
   当场红）；"账号"维度今天为签发记录字段（桌面没有外发账号体系——强绑定等第 4 步，见文首段）。
③ **卖点的地基正处在静默错误状态**：`L0-7`（章节写完索引永不刷新）与 `L1-9`（来源标签两侧不对账、
   `pre_polish` 无产地、`created` 缺档）。它们没修之前，任何一份"体检报告"都是在替不存在的东西背书
   ——与 v4.7 撤掉的那批同形。⇒ 这两格从"缺陷修复"**升为商业前置**。
④ **不做**：云端多租户、转售模型额度、按结果（稿费/签约）定价、企业协作席位、自动更新（决策⑤）。
   按结果定价是 2026 最被追捧的形状，但它要求归因在我们手里——写作的结果归因在平台编辑与读者手里，
   所以它不适配；席位不适配决策③（一进程=一用户=一部作品）。

**本轮撞出的命名债（顺手登记，属 v4.7 那一族）**：产品内外都叫 AI 助手为 **"妙笔"**
（`RightToolbar.tsx:38` 面板 label、`ChatPanel.tsx:354` 标题写的是 **"妙笔生花"**、`DESIGN_STANDARD.md` 三处、
`PricingPage.tsx` 对外能力清单一项）。而"妙笔"在 2026 是**阅文作家助手已公开的 AI 功能名**，
"妙笔生花"是另一家在推荐投稿工作流的第三方工具名 ⇒ 对外借别人的机制名，读者会以为我们接的是别人的模型。
改名需要品牌决定 ⇒ **v4.9 已定名「案头」并整条换掉**（两棵 src 树 + 设计文档 + 对外能力清单），
 另加一条判据钉住"借来的名字不许回来、新名字必须真在界面上"（`RETIRED_PRODUCT_NAMES`）。
 「案头」当日检索未命中已知同名写作工具（**不当保证用**：只检索了一轮，商标与产品名要另查）。

**v4.7 的变化**：**对外文案在卖代码里不存在的东西**（用户定形「定价页不再卖不存在的能力」；
中途撞出两件，同一刀内定形：**撤掉支付引导**、**可用性文案全站统一改口**）。

🔴 **这一刀的起点不是我认为定价页有问题，而是判据首跑就外溢**：
N 组两条判据写下去、路径 bug 修好之后第一次跑，`test_the_website_no_longer_sells_unbacked_capabilities`
（扫描面是整个 `frontend-web/src`，不只定价页）当场报出两处——`DownloadPage.tsx` 与
`FeaturesPage.tsx` 还在宣传「一致性检查」。于是顺页逐项读码，得到这张表（**左列是页面上写的，
右列是实测结果**）：

| 页面原话 | 实测 |
| --- | --- |
| 「每月5000字AI写作额度」「无限角色」「场景管理」 | 后端零 entitlement 判定点、零字数闸门 ⇒ v4.6 之前已撤 |
| 「AI 一致性检查」「角色一致性检测」「逻辑校验」 | `services/quality/types.py` 与 `debt.py` 里**自证着**那条链已删（判据把模型的沉默当有问题）⇒ 从来没有过一个检查函数 |
| 「章节细纲自动生成」 | 后端**零生成端点**；`schemas/outline.py` 里 `OutlineGenerationRequest/Response/ApiResponse` 三个类**只有彼此引用、零消费者** ⇒ 那句卖点信的就是这份"看起来存在的机制"（入 L0-4 一格） |
| 「分析报告」 | `analyze_structure` 是 agent 调的工具，产出进对话；没有任何报告产物与页面 |
| 「七步角色塑造框架」 | 内置《角色设计方法论》写的是**角色设计三步**（`writing_references/character-design.md:38`） |
| 「多风格、多语言」 | 全站没有 i18n；输出语言不是产品能力 |
| 「数据不出本机」「离线开箱即用」 | 与隐私政策第 3 节直接打脸：正文与设定要发给模型厂商才生成得出来 |
| 「免费注册，即刻体验完整的 AI 创作工作流」「立即注册，体验…」「现在可以享受全部高级功能了」 | 网页端没有任何作品功能（`HomePage` 那句注释自己写着）、桌面端 0 个安装包 ⇒ 这句原先在**四处各写一次** |
| 两个付费档的按钮「升级专业版/升级企业版」直连 `/payment` | 付费不解锁任何东西 ⇒ 收钱买一个今天兑现不了的差异（**不可逆损失 + 静默错误**，上线三问第一条） |

**改的是文案与通路**（有产地的留下、没产地的撤掉或改写成"已实现的那一件事"）：
· **定价页**：三张卡的 `features` 与整块 FAQ 撤掉，能力清单收成**全站一份**
  `IMPLEMENTED_CAPABILITIES`（不按档分配，因为今天什么都不按档分配）；
· **支付引导撤掉**：`action: "pay"` 整条删掉，两张付费卡的按钮换成一句状态
  （`pricing-card.tsx::UPGRADE_UNAVAILABLE`）。`/payment`、`/payment/callback` 路由与后端支付
  通路**保留**——将来 L0-6 那个判定点做出来，接回来的是按钮，不是这句话；
· **可用性那句话收到一个产地**：新增 `siteLegal.ts::RELEASE_STATUS`（`available: false` +
  `downloadNote` + `createNote`），Home/Features/Download 三页只引用它。下载页那一句话原本
  有**两份硬写**（v4.2 撤下载按钮时改了平台卡片那处，hero 那句没跟着改）——这正是四处各写一次的病；
· **FeaturesPage 六张卡逐项重写**：世界观圣经（设定候选由 AI 提炼、你确认后入库——
  `bible_candidates.py` 的 adopt/ignore 是真通路）、大纲与画布（模板套进空大纲 + 只读预览）、
  AI 成文与改稿（`create_chapter` + 版本快照 + 逐行 diff）、故事状态账本（`read_story_state`，
  角色/地点/物品/势力现状与未回收伏笔从章节索引现算）；「七步」「细纲自动生成」「一致性检查」「多语言」撤掉；
· **HomePage**「开始创作」按钮：已登录分支原来是 `navigate("/")`——**停在本页的空转按钮**，
  与 v4.5 撤掉的 `/contact` 同形，改成注册/看桌面端状态两条真通路；
· **PaymentCallbackPage** 三句状态语改口（不再说"享受全部高级功能"、不再指一条不存在的客服通路、
  按钮从「开始创作」改成「回到首页」）。

**封条**：`test_release_gate.py` 新增 N 组 **3 条**（全文件 **92 条收集**），**变异 11 条全杀**
（`/tmp/mutate_v47.py`）：
· `test_every_pricing_capability_has_a_code_origin`：页面每一项 ↔ 产地表 ↔ 前后端源码符号，
  **三个方向**都钉。⚠️ **n01 打的是判据自己的洞**（第十条 (c)：变异先验它打歪的确实是那条判据）——
  我原先两个方向都**从表出发**去查页面，于是"往页面加一条表里没有的新卖点"打得是空气。
  补了方向三（页面列了而表里认领不上 ⇒ 红）之后 n01 才红。
· `test_the_website_no_longer_sells_unbacked_capabilities`：撤掉的措辞逐条进黑名单，扫整个官网源码
  （n05 复原「一致性检查」卡片、n06 在 **HomePage** 写「5000 字写作额度」各红一次 ⇒ 扫描面自证）。
  ⚠️ 整行注释豁免是真的在起作用：n07 把豁免摘掉，那些原样记着"撤掉了什么"的历史注释全被判成在售卖点
  ——误报会让整条判据被人无视，所以这条豁免本身也要有一条变异钉住。
· `test_the_availability_story_has_exactly_one_origin`：别处不许自己写那句话（n08 复原原句 ⇒ 红）、
  三页必须从产地取（n09 页面绕开产地硬写一句不撞黑名单的话 ⇒ 红）、
  **状态位与交付物对齐**（n10 把 `available` 翻成 true 而 `public/` 连目录都不存在 ⇒ 红；
  n11 删掉字段 ⇒ 报"取到的个数不对"，不许"读不到 true 就当成 false 通过"）。
  n11 顺带纠了个测量工具的错：第一版用全文 `in` 判断，而产地那段说明文字里也写着
  `available: false`——字段被删掉时照样"读得到"。改成行首锚定的正则才真取得到字段（第八条）。

⚠️ **射程边界**（写下来，不假装覆盖）：黑名单认**字面**。把「一致性检查」改写成
「AI 帮你把关逻辑」它看不见——语义错配静态判据抓不住，这一层靠人读。
可用性那条同理（「现在就能开始写」不撞任何字面），但它至少把改口收成了一处：一处改口与四处各自改口，可控性不是一个量级。

☐ **本轮撞出来但没动的**：
① `/payment` 与 `PaymentPage` 现在**官网没有任何入口**（只能深链进入）⇒ 零读者候选，与
  api 层那 9 个零读者同族（L0-4）。要不要连着 `PaymentPage` 一起撤，等 L0-6 判定点定形时一并判。
② `schemas/outline.py` 那三个零消费者的 `OutlineGeneration*` 类 = 死码，等 L0-4「每个直接依赖都要有一个读者」
  那一格的判据形状定了再删（先有能认出"零消费者"的链，再谈删干净）。
③ **恢复支付引导的前置**：L0-6 的额度闸门 + 「按档位解锁」那个判定点 + L1-1 卖点定真。
  三者都不在，`action` 这一位就不该有 `"pay"`——**先有判定点，再写文案**，这一刀整轮都在钉这一句。

**v4.6 的变化**：**隐私政策里列了一个代码里不存在的第三方**（用户定形"LangSmith 没发挥什么作用，清理掉更好"）。

🔴 **实测（三句话，一句比一句难看）**：
```
全仓 `from langchain… / import langgraph…` 的 import 数：0 个
  （app/langgraph_agent/ 是自研 agent，第三方只 import 了 httpx 与 pydantic）
锁里 require langsmith 的包：只有 ainovel-backend 自己
langsmith 的唯一读者：app/core/langsmith_config.py —— 而它靠 get_current_run_tree() 取值，
  没有 LangChain 运行时的进程里这个函数恒为 None
```
⇒ 这条通路**从没追踪到过任何东西**：它每次启动打印一句"✅ LangSmith 追踪已启用"，
   然后什么都没有。它不是"一条开着的出境通路"，是**一条纯装饰的通路**。
⇒ 而 v4.4 我把它写进了对外正文（隐私政策第 10 节）："部署方可以启用一套外部调用追踪服务……
   一旦启用，模型的完整请求与响应会被送到该服务留存"——**一句对外谎**，
   病因与 §6.11 起反复清的那一类完全同形：**引用了一个看起来存在的机制，而没有去读它的消费者**。
   这次不同的是：谎不在代码里，在我写的对外文本里；而它红不了任何判据（政策正文没人对着代码核）。
⇒ 还有一个次生发现：`.env.example` 里写着 `LANGCHAIN_TRACING_V2=true`。
   **"默认关闭"这句承诺的真正产地是这份模板，不是代码里那句 `.get(..., 'false')`**——
   每个照模板配环境的人（包括发布机）都会以为自己开着追踪。

**改的是通路**（用户定形"清理掉"，与 v4.1–v4.5 同一律：撤掉，不是加校验）：
· 删 `app/core/langsmith_config.py`（5 个函数里 4 个零读者，唯一读者 `init_langsmith` 只被 `main.py` 调了一次）；
· `main.py` 去掉 import 与调用，原地留下"为什么删"（**不是**留一个待接的定位器）；
· `pyproject.toml` 去掉 `langsmith>=0.1.0` ⇒ `uv lock` 重解：**135 包 → 132 包**
  （连带去掉 `requests-toolbelt`、`zstandard`），锁 −89 行——产物里从此不装这三个没人用的包；
· `.env.example` 去掉那一段（含 key 位与 `=true`）；本机 `backend/.env:82-85` 那四行**不由我代删**：
  那是凭据文件、不入库，代码与依赖都没了之后它不再被任何东西读到，要不要连 key 一起清由你定；
· 隐私政策第 10 节改写：清单里不再有追踪服务，第二段改成只讲现状的实话
  （**也不留"原先列过 LangSmith"这种历史记述**——读者看到一个服务名只会怀疑它还在，
  历史留在代码注释与本文里，不留在对用户生效的那页上）。

**封条**：`test_release_gate.py` 新增 M 组 **3 条**（全文件 **89 条收集**），**变异 8 条全杀**
（`/tmp/mutate_v46.py`）——两头都钉，因为这两件事是同一个错的两个方向：
· `test_every_third_party_named_in_the_policy_has_a_code_origin`（正向）：政策点名的每家第三方
  （支付宝 / 微信支付 / DeepSeek / OpenAI / 微信开放平台 / DuckDuckGo / Tavily）
  逐个要求"代码里真存在一个出网符号"，产地表与政策清单**双向对账**（谁漂开都红）。
  ⚠️ 后端源码只取**代码行**：`llm/deepseek.py` 的注释里也写着 `https://api.deepseek.com/v1`，
  连注释一起算就会把"通路删了而政策还列着"判成绿。
  ⚠️ 微信支付的产地是 SDK 模块名 `wechatpay` 而不是域名——域名在那个 SDK 里面，不在我们代码里。
· `test_retired_tracking_pathway_is_not_in_the_public_text_or_the_tree`（反向）：已撤掉的通路
  四处都不许留半条——对外正文不许出现服务名、后端不许 `import langsmith`（AST 查，不按文本搜：
  `main.py` 注释里原样写着被删掉的 `init_langsmith()`）、`pyproject` 不许再声明它、
  模板里不许有默认开启的 `*TRACING*=true`。
· n04/n05 两条打的是反方向与扫描面：把 `api.tavily.com` 从代码里挪走而政策不改 ⇒ 红；
  清单换了开头（`"支付：…"` 不再成段）⇒ 报**可读的红**，不许"解析不到东西所以全绿"。
· 第三条 `test_the_policy_date_moves_with_the_policy_text`：页首那句"更新日期"**不许落后于**
  这四个文件在版本库里的最后一次改动（`git log -1 --date=%Y-%m-%d`）。
  政策第 6 节写的是"当前版本的真实缺口"——一份过期日期的缺口清单等于谎，而正文里那句
  "每次改动都会更新上面的日期"本身也是一句承诺，**同样要有链走过**（n07 改日期、n08 改字段名，各红一次）。
  方向取"日期 ≥ 改动日"：提前 bump 不算违规，落后才红——红的时候永远指向那个漏改日期的人。
· ☑ **顺带钉住一个新的引入**：后端若哪天真的 `import langchain/langgraph`，这条会红并要求
  先改对外清单——真接上运行时是好事，偷偷接上才是谎。

☐ **本轮撞出来但没动的**：
① ~~**43 个直接依赖里 28 个在后端零 import**（实测；含 `minio`、`qrcode`、`networkx`、`requests`、
  `websockets`、`python-socketio`、`e2b-code-interpreter`、`transformers`、`numpy`、`onnxruntime`、
  `huggingface-hub`、`llama-cpp-python` 这些大件）。⇒ 这不是 LangSmith 一条的问题，而是一整格：
  **产物体积（现测 193MB 那个数）与攻击面的一整块来源**~~
  ⇒ **v4.11 交付（归因修正见文首 v4.11 段：体积账记在环境与镜像，不在产物）**：
  逐条复验后删 19 条声明（14 条不再装进环境 + 5 条收敛为传递依赖/extras），
  site-packages 630M → 324M；"每个直接依赖要有读者"照当时的判断长成了 Q 组——
  **映射表缺项报"这张表不全"而不报绿**这一条尺子，被 jsonpath-ng（import 名 ≠ 包名）与
  python-multipart（读者是 fastapi 的 `File(...)` 机制，不是 import 行）两次实测证明不是洁癖。
  判据与变异明细见文首 v4.11 段。
② 政策第 10 节那份清单**今天仍是我手抄进测试表的**（`POLICY_THIRD_PARTIES`）——
  它能抓住"清单与代码漂开"，抓不住"我一开始就把产地抄错了"。要真闭合得从代码侧生成清单，
  那是 L0-2/L0-6 网关那一格的射程。


**v4.5 的变化**：**撤掉两条"点了会谎报"的通路**（v4.2 扫出的 ① 与 ④ 闭合）。用户定形：
① 找回密码 = **撤掉入口**（不做成真的）；④ `/auth/oauth/*` = **只删死通路**（不新增跨树判据）。

🔴 **实测（这一次不是读码，是把后端的活路由表整份 dump 出来对）**：
```
python -c "from app.main import app; print({r.path for r in app.routes})"
  存在：/api/auth/{login,register,me,refresh,logout,device,device/authorize,device/token}
        /api/auth/wechat/{qrcode,status/{session_id},bind/qrcode,callback}
  不存在：/api/users/…            ← 整组前缀一条都没有
          /api/auth/oauth/…       ← 五条一条都没有
前端写出去的后端地址 14 条，其中 6 条打向空气（本轮全删）
```
⇒ 两条通路的真形状：
① **找回密码是假表单**：`ForgotPasswordPage` 填邮箱 → `POST /users/forgot-password`（404）
  → 界面上照样念出"我们已向您的邮箱发送重置链接，请查收邮件"。**这句话是唯一产出**。
  `ResetPasswordPage` 是同一条谎的下半段（它等的那封邮件永远不来），`authStore.resetPass`
  与 `useResetPassword` 是它的第三、四层——**四层里每一层都只在往上转述下一层，零条被走到**。
④ **第三方回调页是一条通向 404 的路**：`/auth/callback/:provider` → `handleThirdPartyCallback`
  → `/auth/oauth/login`（不存在）⇒ 页面永远停在错误态；而它**打算**说的"🎉 账号创建成功"
  读起来像已经交付的能力（存在即信任）。真在跑的微信登录走的是**另一套**（二维码 + 轮询
  `/auth/wechat/status/{sid}`，后端确实存在），完全不需要这条前端路由。

**改的是通路**（与 v4.1/v4.2/v4.3 同一律：撤掉，不是加校验）：
· 删 3 个页面文件、3 条路由、2 个 api 函数、8 个 oauth 相关函数与类型、1 个 atom + 1 个 hook；
· 登录页那个链接换成一句**告知现状**："当前版本不支持找回密码"——不是入口、不可点、不承诺任何东西；
· `api/auth.ts` 里保留的三个微信函数对应实测存在的端点；`getWechatBindStatus` 与
  `getWechatLoginStatus` **打同一个端点**（差别只在注释），本轮没删它（它不是对外谎），登记进零读者清单。
· 两份对外文本同步改口（政策第 6 节（二）、条款第 2 节与第 8 节首条）：
  原先写的是"我们会要么做成真的、要么撤掉入口"——**这句话在撤完之后就成了新的不实陈述**，
  现在写的是"入口与页面已一并撤掉，密码丢了账号就回不来"。

🔴 **本轮抓到的一处自伤（v4.4 我写的正文有渲染缺陷）**：`LegalShell` 把段落当**纯文本**渲染
（一个段落一个 `<p>`，没有 markdown 解析器），而我在对外正文里用了 `**不写做不到的承诺**` 这类记号
⇒ 浏览器显示的就是字面星号。**页面存在、路由存在、构建通过、门禁十步全绿，正文里全是渲染不出来的记号**
——这正是"没有测试走过的链，就等于没有那条链"的字面形状，只不过这次缺的链是**渲染面**。

**封条**：`test_release_gate.py` 新增 L 组 **3 条**（全文件 83 → **86 条收集**），**变异 6 条全杀**
（`/tmp/mutate_v45.py`，另 2 条如实记为射程边界）：
· `test_legal_pages_render_as_plain_prose` 钉 markdown 记号不进正文；
  配一条扫描面自证（`_rendered_paragraphs` 解析不到 `paragraphs` 形状就报可读的红，
  不抛 ValueError——扫描面坏了报绿是最贵的那种假，实测读数：政策 31 段 / 条款 32 段）。
· `test_the_withdrawn_fake_paths_are_not_coming_back` 钉三层形状：页面文件名、`declared_routes`
  算出来的绝对路径、以及**代码行里不许出现 `/users/`、`/auth/oauth/` 这两个后端没有的前缀**
  （钉前缀而不是钉整条路径：新写一条 `/users/change-email` 同样是打向空气）。
· **m08 是本轮最该验的一条**：把登录页那句链接加回去（路由已删）⇒
  `test_the_shipped_site_has_no_unrouted_internal_links` 当场红。
  ⇒ **v4.4 长出的第十步第一次在真仓上兑现**：撤页面漏撤入口这一类，不需要新判据就抓得住。
· **两条射程边界（实测，不假装覆盖）**：给路由表加一条**指向活页面**的假路由
  （`pwd-recover`、`oauth-return/:provider`）→ **全绿**。点名清单只认今天的名字，
  第十步只问"地址有没有落点"，而语义错配（一个叫回调的路由渲染登录页）静态判据廉价抓不到。
  真兜得住的是"前端写出去的后端地址必须在后端路由表里存在"那条跨树对账——
  **本轮用户定形为不做**，所以这条边界写在明面上：①④ 这两格今天靠"撤干净"闭合，
  不靠判据；下一处 `/api/xxx` 打错，仍然是静默的（登记见下）。

☐ **本轮撞出来但没动的**（都记着，不装作已覆盖）：
① **跨前后端的地址对账没做**（用户定形：只删死通路）。⇒ 上面那条射程边界今天仍然开着。
② **`frontend-web/src/api/` 里 25 个 export 有 9 个零读者**（实测；**本轮删除之后**的读数——
   删除前是 37 个 export / 18 个零读者，本轮撤掉的那批 oauth 占了 9 个）：
   `api/auth.ts` 三个（`WechatQRCodeData`、`getWechatBindStatus`——它与 `getWechatLoginStatus` 打同一端点、
   `refreshToken`——后端有 `/auth/refresh`，但拦截器自己实现了一遍刷新，这个函数没人调）、
   `api/payment.ts` 六个（五个响应类型 + `getActiveSubscription`）。
   死码不是谎，但它是"看起来有这条能力"的来源；本轮没动它们（不在用户定的两格里）。
   ⚠️ **这条读数的第一版是错的**：探针拿 `Path` 与 `str` 比较源文件（`p != where` 恒真），
   于是每个 export 都被**自己那份定义**算成读者，报出"零读者 0 个"——一个看起来太干净的数。
   验证工具第八条（先怀疑测量工具）当场兑现：键统一成 `str` 之后才是上面这组数。
③ **LangSmith 这条通路今天不外流任何数据——因为它没有可追踪的东西**（v4.6 实测，**推翻 v4.5 段的登记**）：
   全仓 `from langchain…/langgraph…` 的 import **一个都没有**（`app/langgraph_agent/` 是自研 agent，
   第三方只 import 了 `httpx` 与 `pydantic`）；锁里 `require langsmith` 的**只有本项目自己**；
   `langsmith` 的唯一读者是 `core/langsmith_config.py`，而它靠 `get_current_run_tree()` 取值——
   没有 LangChain 运行时的进程里这个函数**恒为 None**。⇒ 它不是"一条开着的出境通路"，
   是**一条纯装饰的通路**：启动时打印"✅ 追踪已启用"、`.env.example` 里写着 `LANGCHAIN_TRACING_V2=true`、
   `pyproject.toml` 挂着依赖，而没有任何东西被追踪，也永远不会有任何东西被追踪。
   ⚠️ **它已经造成过一次真实的对外谎**：v4.4 我据此在隐私政策第 10 节写了"一旦启用，模型的完整请求与
   响应会被送到该服务留存"——把一条不存在的通路写成了第三方数据出境声明。⇒ 用户定形"清理掉"（v4.6 整条删）。
   本机 `backend/.env:82-85` 那四行（含一个真 key）**不由我代删**：那是凭据文件、不入库；
   代码与依赖删掉之后它不再被任何东西读到，要不要连 key 一起清掉由你决定。


**v4.4 的变化**：**注册页那句"同意用户协议和隐私政策"背后没有正文**（v4.2 扫出的 ② 与 ③ 闭合）——
用户定形："隐私政策/用户协议是**真写**，备案号参考项目中 cosvast 项目"。

🔴 **实测（v4.2 扫出、本轮读到行）**：
```
RegisterPage.tsx:145,149 / LoginPage.tsx:235,239 : <Link to="/terms"> <Link to="/privacy">
router/index.tsx（改前）                          : 这两条路由不存在
全站                                               : 没有任何隐私政策/服务条款正文
MainLayout.tsx（改前）                             : 页脚"蜀ICP备2024080778号-1 / 星图无疆"是裸字符串
PricingPage / pricing-card / AboutPage（改前）      : 三处 /contact 入口，而那条路由从来不存在
```
⇒ 一句**对外法律承诺**（"注册即表示同意…"）连着两个不存在的地址：同意了一份读不到的协议。
Vite 与 tsc 都不解析字符串链接的目标 ⇒ **构建全绿而作者点下去是空白页**（与 v4.1 那三个下载
链接、v4.2 那四张头像同一族：写出去的东西没有产地）。

**这一轮做的三件事**：
① **正文真写**：`pages/PrivacyPage.tsx`（10 节）与 `pages/TermsPage.tsx`（12 节）+ 共用的
  `legal/LegalShell.tsx`（两份**必须长得一样**：更新日期与主体署名是承诺的一部分，两处手写迟早漂开）。
  正文按代码的实际状况写，其中**隐私政策第 6 节"当前版本的真实缺口"三条**与**服务条款第 6/8 节**
  （档位不与功能绑定、无自动续费、无发票入口、找回密码不可用）直接对着读码结果写——
  **不写做不到的承诺**（写了就是一条新的对外谎）。邮箱 + argon2、无手机/邮件验证、BYOK 且 key 只存
  本机 `~/.novelai/model_config.json`（0600）、桌面版正文不出本机、`payments.callback_data` 存厂商
  回调整包、服务端日志记明文邮箱、`audit_logs` 恒空——这些是正文的依据。
  ~~LangSmith 默认关但一旦开启整包外流~~ ⇒ **这一条是 v4.4 的推论，v4.6 实测推翻并整条删除**
  （见"已更正的事实错误"第 ⑥ 条）：它追踪不到任何东西，而那句已写进政策的第三方清单也已改掉。
② **对外标识只有一个产地**：`legal/siteLegal.ts`（主体名、ICP 号、查询地址、更新日期、两份文本的
  站内路径）。备案号**取自同主体的另一处已公开使用**（`cosvast` 官网页脚 `src/components/Footer/index.jsx:75,83`）
  ⇒ 两处一致才有产地。⚠️ **故意没照抄它旁边那条公安备案链接**：那条的 `recordcode=11000002002068`
  是**别人的**备案号、图标来自字节跳动官网的 CDN——那是从第三方站点复制留下的痕迹，照抄等于对外
  写进一个不属于我们的编号。要补公安备案，得拿我们自己那份号来。
③ **入口撤净 + 跳转不再靠文案**：`/contact` 三处（含企业版唯一的那条"购买通路"）撤掉，
  企业版按钮改成 `升级企业版` 走真支付；`pricing-card.tsx` 原先用 `buttonText === "联系我们"`
  决定跳哪（**文案当路由**：改一个字就换一个去处，而且没有任何东西会红）⇒ 改成 `plan.action`
  （`"register" | "pay"`，类型系统钉住）。页脚两个 `<a href>` 改 `<Link to>`（同源 SPA 用 `<a>`
  会整页重载）。

**门禁从九步长到十步**：`web_route_link_gaps`（站内地址必须有真路由）。与产物那条的分工是硬的——
**两个判据不许抢同一件事**：带扩展名的归产物那条（要求精确到文件），这条只管指向页面的地址；
抢了同一段射程，同一个人会在两处看到同一个链接被报红、却拿到两种相反的修法。
路由清单由 `declared_routes()` 从嵌套路由表算绝对路径（括号平衡扫描；引一套 TS 解析等于再造
一台构建工具 = 第二套真相）；解析结果必须**自证**（少于 3 条或缺根路径就报"解析器空转"）。
🔴 本轮**新增第三条反向口径**（与产物那条故意不一样）：模板串只验"静态那一截"——
`/auth/callback/${provider}` 是正当动态段就放行，`/nope/${x}` 红。安装包必须精确到文件名才有产地，
页面只要那一段路径是真的就有落点。

**封条**：`tests/test_release_gate.py` K 组 **15 条**（全文件 83 条收集），**10 条变异全杀**
（`/tmp/mutate_gate_v44.py`）。四条值得单独记：
· **m01（正则引号类里去掉反引号）能被杀，但这条判据的第一版就是因为缺反引号而**整条假绿****——
  `/nope/${x}` 判成没问题。"假绿"只能靠**主动造阳性对照**发现（`test_a_template_link_with_a_fake_prefix_is_a_gap`）。
· **m09 第一版是存活的**（等价变异不许凑数，第三次兑现）：把 `_strip_query` 末尾那个 `or "/"` 删掉，
  十个形状一个都不红。实测原因是 `_route_matcher` 把 `/` 与 `""` 都切成零段 ⇒ 判据结论不变，
  那个兜底**唯一**的用处是不让报错文案打印出"静态部分  不在路由表里"。
  ⇒ **不补一条凑数的判据**，而是撤掉文案那处重复兜底，把"交出来的永远是绝对路径"这条约定
  **直接钉在纯函数上**（`test_the_root_path_is_a_path_not_an_empty_string`）——同一个约定原先住在两处，
  而两处都靠 `or "/"` 各自补，等于没有约定。
· **m04（撤掉整行注释豁免）证明了两条链的差别**：产物那条在**真仓**上红——
  `AboutPage.tsx:36` 那句撤稿注释里用反引号包着的 `/images/team/*.jpg`、`DownloadPage.tsx:21`
  注释里那个 dmg 文件名，两条都是"解释为什么撤掉"的话（实测：豁免撤掉后 `web_artifact_link_gaps`
  正好报这两条，恢复豁免则为空）；而路由那条在真仓**不红**——`PricingPage.tsx:74` 的撤稿注释写的
  是裸 `/contact`，既没有引号也没有 `to=`/`navigate(` 前缀，正则本来就匹配不到。
  ⇒ 如实记下：路由这条的豁免今天只有**合成用例**走过（`test_a_comment_line_link_is_not_a_link`）。
· **m06（main() 不再调用这条判据）只被一条测试杀**：`test_the_gate_actually_runs_the_route_link_check`
  （AST 查 `main()` 里有没有这个调用）。规矩第十条 (c) "落盘了不等于会被执行"第四次兑现。

**顺手收的两处同族债**：
· 测试与门禁**各带一张整行注释前缀表**（`_COMMENT_PREFIXES` / `_COMMENT_LINE_PREFIXES`）⇒ 提成
  `is_comment_line()` 一处，两个测试文件都读它。同一个约定住两处，改一处漏一处，而漏掉的那一处
  照样在判，判出的是各自想象中的规则。
· 撤掉整段之后 `tsc` 当场报**三个未用 import**（`LegalShell` 的 `ReactNode`、`PricingPage` 的
  `Button`/`scaleIn`）⇒ "撤干净"这句话以前只能靠人眼数，现在编译器替你数（v4.1 把官网构建请进门禁
  时它报的是 23 条 TS2307，这次报的是残骸——同一个价值的两种形态）。

☐ **这一格撞出来但没动的**：
① `<Link to={某个变量}>` 这类**整个是表达式**的地址，字面量扫描看不见（本轮把页脚改成 `<Link to={LEGAL_ROUTES.privacy}>`
  之后，这个盲区**多了一处**）。今天由 `LEGAL_ROUTES ⊆ 路由表` 那条封条补一半；真补要做 TS 侧的常量传播，
  不值得为它引一套解析器。
② 登录/注册两页写的是**字面量** `/privacy`、`/terms`，页脚写的是**常量**——两种形状并存是事实，
  今天由两条独立判据分别覆盖（字面量归路由判据、常量归封条），没有合并：合并的收益是假想的漂开风险，
  代价是把可读的地址变成表达式（①的盲区变大）。


**v4.3 的变化**：**幂等从来没有生效过**（L1-4 闭合）——登记原文只说它"是模糊去重"，实测比那更糟。

🔴 **实测（读码到行）**：
```
端点（改前）  : if not idempotency_key: idempotency_key = uuid.uuid4().hex[:16]
服务层（改前）: order_id LIKE '%key%' 命中 → return {..., "payment_url": ""}
官网（改前）  : api/payment.ts 从来没设过这个 header；catch (err) 只认 err instanceof Error
fetchClient   : 错误正文只读 message，而 FastAPI 的 HTTPException 正文是 detail
```
⇒ 三条叠起来是**同一种病**：
① 真实流量一个键都没带 ⇒ 服务端"贴心地"伪造一个 ⇒ 造出来的键下次不会再出现 ⇒ **幂等检查永远 miss**
  ⇒ 用户在付款页双击/网络重试就是**两张可支付的 PENDING 订单**，重复扣款在账面上完全静默；
  它比"没有幂等检查"更坏，因为读代码的人以为已经有了（本仓那条"存在即信任"）；
② 真带了键、命中已有订单时，返回的是**空支付链接**，而前端把它念成"无法获取支付链接，请稍后再试"
  ——订单其实存在，该做的是查状态，**指引方向正好相反**；
③ 后端就算说人话，`err instanceof Error`（fetchClient 抛的是普通对象）+ 只读 `message` 的取值
  也会把每一句人话换成"支付过程中出现错误/请求失败"。

**改的是通路**（与 L1-2 同一条律，不是加日志）：
· 键**必填**且服务端不代生成（缺键或形状不对当场 400，说清为什么）；形状钉死 `[A-Za-z0-9_-]{8,32}`
  ——它会被编进对外单号 `order_id`（`String(128)`），不校验等于把任意字符串拼进支付单号与查询条件；
· 查找改**等值**（`order_id == 算出来的单号`），模糊子串匹配整条删：改前 `BBBBBBBB1` 与 `BBBBBBBB`
  两个不同意图会被判成同一单（这是"幂等"做成"误拒"的方向，同样静默）；
· 订单号由 `(user, key)` **确定性**导出，**去掉请求时刻**——时间戳正是"一个 key 对多张订单"的成因，
  去掉之后 `payments.order_id` 那条既有唯一约束才第一次真的成为幂等的并发兜底；
· 命中 ⇒ 409 且 detail 里带订单号与状态（不再返回空链接）；并发撞唯一约束 ⇒ **归到同一个 409**，
  不许落到端点那个 `except Exception` 变成 500"创建支付失败"（那会给用户"再试一次"的错误指引）；
· `PaymentCreate.amount` 那格删掉的 `**payment_data.dict(exclude=…)` 同族垃圾一并没回来；
  `user_id` 的注解与注释原本写着"6 位 UUID 字符串"，而 deps 返回的是 `users.id`（Integer）——
  这条误导顺手改掉，因为订单号的长度预算就是按它算的。
· 前端：`createPayment(data, idempotencyKey)` 第二参数**必填**（少传 tsc 当场红——判据是编译器不是注释）、
  键在**页面加载时**取一次整页复用（写成每次点击现生成＝幂等当场失效且没有任何东西会红）、
  `fetchClient` 读 `detail`、付款页不再用 `err instanceof Error` 判断。

**封条**：新 `tests/test_payment_idempotency.py` **20 条**（真 sqlite + 假支付渠道，走真 HTTP 端点），
**12 条变异全杀**（`/tmp/mutate_idempotency.py`）。几条值得单独记：
· **q07（去掉唯一约束）同时打到两条**判据——"约束还在"那条与并发那条。⇒ 前者不是空转：它给的是
  更早、更明确的红，而后者给的是"约束没了以后会发生什么"。两条都要。
· q01（端点又伪造键）由 AST 抓：钉的是"端点里不许出现给 `idempotency_key` 赋值"这个形状，
  不是钉某一行文本——换成别的随机串生成方式一样红。
· q09/q10/q11/q12 打的是**前端**，封条住在后端测试里（跨树，先例是 release_gate 读前端源码）。
  q10 特别说明问题：`useState(createIdempotencyKey)` 改成 `createIdempotencyKey()` 之后
  接口调用完全合法、类型检查全过，只有这条形状判据看得见。
· 测量侧自己也踩了一次：`TestClient` 在**另一个线程**里跑端点，内存 sqlite 默认绑死创建线程 ⇒
  第一次 HTTP 测试直接 500，看着像被测代码坏了。验证工具第八条（先怀疑测量工具）当场兑现，
  修法是 `check_same_thread=False` + `StaticPool`（后者还保证所有连接看到同一个库）。

☐ **这一格撞出来但没动的**：付款链路里的"错误被吞"是**全局**的——`fetchClient` 那句只读 `message`
影响所有页面（不止支付）。本轮只把取值补上（`message || detail || 套话`），没有做"每一处 catch 都
检查是否真的把后端的话显示出来"的对账：那是界面层的一整格，属"错误也说人话"的射程，等 L0-3 一起做。

**v4.2 的变化**：**官网扫了一遍"对外承诺"，撞出一条涉钱且静默的真通路——成交价由 URL 说了算。**
本轮两刀：① 钱只有一个产地；② AboutPage 那四个虚构成员整段撤掉（用户定形）。

🔴 **实测（读码到行，不是推演）**：
```
unified_payment.create_payment : amount = payment_data.amount; if amount == 0 才查档位价
PaymentPage.tsx（改前）          : amount = searchParams.get("amount") || planPrices[...] || "0"
PricingPage.tsx（改前）          : 自己硬编码 49/39、199/159
get_subscription_plans（改前）    : 又一份 {"monthly": 39.99, "yearly": 399.99} 兜底（且零读者）
settings.PLAN_PRICES            : 39.99 / 399.99 / 99.99 / 999.99
```
⇒ **四个产地，最后说话的是客户端**：`/payment?plan=pro&cycle=yearly&amount=0.01`
今天就能按 1 分钱买到年费专业版，而订单、支付回调、账目全都"正常"——按上线三问，
这是**静默错误**且**上线即成立**，还直接涉钱。`_get_plan_amount` 里那个 `.get(cycle, 0)` 是同一件事的另一半：
配置漂了不报错，静默生成 0 元订单。

**改的是通路，不是校验**（"不做兼容、不留开关、确定没用的整条删掉"）：
· `PaymentCreate` 里**没有 `amount` 字段**——不是"传了不信"，是根本没有这条通路；
· 金额只能由 `_get_plan_amount` 从 `plan_prices()` 这一处取，取不到正数**拒单并说人话**，不回落 0；
  免费版也不许进支付链路（原先它返回 0，而 0 正是"没传金额"的哨兵值，两个 0 撞在一起就能下 0 元单）；
· 新公开端点 `GET /payment/plans`：**只出数字，不出功能清单**——官网显示价与成交价从此同一产地；
· 删掉 `get_subscription_plans`（零读者 + 自带第二份价格 + features 写着"批量导出""多用户协作"这种零实现卖点）；
· `create_payment` 里那行 `**payment_data.dict(exclude={...})` 一并删：它今天转发不出任何东西，
  但会把你将来加进 schema 的任何字段静默塞进支付 SDK（"存在即信任"不许用在钱上）；
· 前端：`planPrices` 撤、URL 取金额撤、`|| "0"` 这类**用字面量兜底价**的写法整族禁掉
  （取不到价就显示"价格暂时取不到"，宁可空着）；`pricing-card` 原先靠
  `plan.title === "专业版" ? "pro" : "enterprise"` 猜档位 id——文案一改就下错单，改成显式 `id`；
· 年付那个"省20%"徽章原先是一句没有产地的话（真档位算出来是 16.7%），改成从服务端那两个数**算出来**。

**封条**：新 `tests/test_payment_amount_origin.py` **20 条**（后端全套 1629 ⇒ **1651 passed**），
**11 条变异全杀**（`/tmp/mutate_money.py`）。三段各有一条打得死的变异：请求体（p01 把 amount 作为
"可选字段"加回来）、服务层（p02 用 `getattr(...) or 档位价` 把通路偷偷接回、p03 撤掉拒单守卫、
p04 免费版返回 0、p07/p08 在取价处写死兜底）、前端（p09 `?? 49`、p10 从 URL 取金额、p11 定价页自带一份）。
其中 p07/p08 同时被"价格数字只许出现在 `core/settings.py`"那条 AST 产地封条抓到——
**多产地是这次的病名，所以判据钉的是"产地数量"，不是某个数值对不对**。
一条**故意不做**：把 `.get(cycle, 0)` 的 `0` 加回去是**行为等价变异**（`price <= 0 就拒`会先拦住它），
按第十条不许用等价变异凑数；管住那件事的是 p03（整道守卫撤掉）。

**第二刀（AboutPage，用户定形：整段撤掉）**：四个虚构成员（张明/李华/王芳/陈杰）与履历
（"前Google AI研究员""斯坦福大学计算机科学博士""著名作家，出版过多部畅销小说"）连同四张
`/images/team/*.jpg`（仓库里连 `frontend-web/public/` 都不存在 ⇒ 四个破图）一起撤。
这比坏图严重：**对外虚构事实**。顺带把同页两处"我们是谁"的说法改成对产品的描述
（"我们的团队由AI专家和文学创作者组成"——撤了花名册却留着这支团队，等于没改）。
⚠️ **没有钉名字**（不把"张明/李华"写进封条：这些是人名，将来在正文或测试里出现是正常的），
钉的是**形状**：门禁的静态资产射程（下面那条）已经把"页面引用一张不存在的图"管住了。

**门禁射程加一类**（`web_artifact_link_gaps` 现在管两类）：安装包链接 **＋ 页面直接引用的静态资产**
（`.png/.jpg/.jpeg/.webp/.gif/.ico/.pdf`）。头像与安装包在判据眼里是同一件事——
页面上写了一个站点路径，仓库里就得有它的产地。**先定内容再定判据**：v4.1 我把图片扩展名刻意留在射程之外，
就是因为那时候"团队要不要真有其人"还没定形；现在定了，判据才进来。`.svg` 仍不在内
（官网的 svg 走 Vite 的 `/src/` 源码路径，不是站点静态目录）。测试 66 ⇒ **68 条**，正反各一例。

**v4.1 的变化**：**L0-4 交付面第一刀——动手前先实测"官网到底能不能开起来"，结果比要修的那条谎更糟：
官网当时根本构建不出来，而门禁五步全绿。**

🔴 **实测**（`cd frontend-web && npx tsc -b`，退出码单独取，不接管道——第九条规矩）：
```
tsc -b 退出码                 : 1
错误条数                       : 23 条，全是 TS2307: Cannot find module '@/lib/utils'
frontend-web/src/lib 里实际有 : 只有 motion.ts
git log --diff-filter=D 该文件 : 无记录 ⇒ 它**从来没有存在过**（不是被删的）
补上之后 pnpm run build        : 退出码 0（dist/ 里 index.html + 639KB JS + 62.8KB CSS）
```
23 个模块（含 `button.tsx`、`HeaderBar.tsx`、`PricingPage.tsx` 等 UI 底座）import 一个不存在的文件，
`Dockerfile:21` 那条 `RUN pnpm run build` 在镜像里必挂。而它没红过任何判据——**门禁当时只构建
`frontend-electron`，官网从来没人构建过**。这是本仓那条老律（"没人走的通路等于没有那条通路"）
的第 N 次兑现，形状是新的：**没人构建过，所以"引用写了 23 次"也可以一声不响**。
⇒ 补 `frontend-web/src/lib/utils.ts`（唯一的 `cn`：clsx + tailwind-merge，两个依赖本来就在 `package.json`
里躺着——又一个"声明了没人用"的同族），并把**官网构建**加进门禁：跑 Dockerfile 里那条，不是它的子集
（v3.3 那条律的原话："门禁跑便宜子集会假绿"）。

🔴 **病根不在"没人写"，在"写了进不了库"（同一条律换个方向：在盘上 ≠ 在库里）**。
补完文件之后 `git add` 它，顺着查下去：根 `.gitignore` 是一整套 kitchen-sink 模板，
里面三条**没有前导斜杠**的规则会在**任意深度**命中同名目录，而这个仓库的源码正好叫这些名字。
实测（在 `/tmp` 造一棵同结构树、把 `git show HEAD:.gitignore` 原样喂给 `git check-ignore -v`，
再在那个树里跑三种 add）：
```
.gitignore:22:lib/     → frontend-web/src/lib/utils.ts      ← 就是这个
.gitignore:159:public  → frontend-web/public/images/team/a.jpg
.gitignore:159:public  → public/downloads/app-1.0.dmg

git status --short     : 只有 `?? .gitignore`（utils.ts 连"未跟踪"都不显示）
git add .              : 退出 0，**一声不响地把它留在外面**
git add <那个文件>      : 退出 1，但报的是目录 `frontend-web/src/lib`、且 hint `Use -f`
```
⇒ 三条都得记：默认那条 add 路径（`git add .`）**完全不说**；肯说的唯一一条把矛头指到**目录**上
并教人 `-f`——而 `-f` 正是错的那一个：它只救这一个文件，规则原地留着吃下一个。
⇒ 正确的修法是**把规则锚到仓根或删掉**：`downloads/`→`/downloads/`、`lib/`→`/lib/`、
Gatsby 那块那行 `public` 整行删（本仓没有 Gatsby）。
⚠️ **同一族已经咬过一次，而上次就是按错的那一种修的**：`4f3f69ade fix(repo): frontend-electron/src/lib
不再被 .gitignore 吞掉`——那次是在 `.gitignore` 末尾加两行 `!frontend-electron/src/lib/**` **反向豁免**，
病根原样留着 ⇒ 下一个受害者就是这个官网。**局部补丁的代价就是"没人回头改病根"**，所以 v4.1 把
那两行豁免一起删了（`/lib/` 锚定之后它们本来就是空转；留着会让下一个人照着再给新目录加一条）。
这件事不会以"提示"的形式找到任何人，只会以"别人 clone 出来构建必挂"的形式找到下一个人
⇒ 判据见下面第 ③ 条。
⚠️ 同族第三次发生在更早：v3.6 实测 `build/` 被**两层**规则吃掉（图标补了也进不了库），
当时的处置是**把源资产搬到 `frontend-electron/resources/` 躲开规则**。搬是有效的，但它不改变
"任何新目录都可能被某条模板规则吃掉"这件事 ⇒ 图标那一对也进"点名探规则"的射程
（`resources/` 整个目录不进门禁的源码根，因为它里面刻意放着一个可再生成、该被忽略的 `previews/`）。

**四条新判据**（门禁 5 步 ⇒ **9 步**；`tests/test_release_gate.py` 39 ⇒ **66 条**）：
① 官网产物构建（与 Dockerfile 同一条命令）；
② `web_artifact_link_gaps`：**页面上每个安装包链接都必须有产地**，`${}` 拼出来的链接**算没有产地**
（静态检查说不出它指向哪个文件，而"要么真有文件、要么别放"这条判据一旦允许"运行时才知道"，
就等于允许任何断链）。`ARTIFACT_SUFFIXES` 那张表钉的是**内容**（v4.0 第五条守卫同形），扫描面自己也要自证非空。
③ `ignored_source_gaps`：**六个源码根里不许存在"被忽略且未被跟踪"的文件**——上面那个事故唯一的一般化写法。
用真 `git check-ignore --no-index --stdin` 判，不自己实现匹配器（那是第二套真相，会与真 git 漂开）；
例外表点名且极小（`.pyc/.pyo`、四个工具缓存目录、`.DS_Store`），**清空它 = 门禁当天红在一片缓存上，
第二天就有人把整条判据关掉**（宁缺勿假是同一条律的另一面）。
🔴 首版它报出 `backend/app/.secrets.toml`——那是"**被忽略却已经提交进去了**"的凭据，与"被忽略所以进不了库"
是**两种相反的病**，共用一处红会让下一个人修错那一个 ⇒ 先 `git ls-files` 取已跟踪集再过滤，L0-6 那头
已有 `test_model_key_leak.py` 钉着。
④ `uncommitted_changes`：**不带参数跑门禁（= 打包那条路）时工作区必须干净**。它答的是一个一直没被答的问题：
**这个包对应哪一次 commit**（实测 `build-electron.sh` 里没有任何 `rev-parse`/`status` 字样）。
④ 与"官网 `@/xxx` 别名测试"的**口径分工**写在测试 docstring 里：别名测试查**索引**（钉 HEAD 会让
"新组件 + 引用它的页面"这种正常提交当场红），门禁查**工作区干净** ⇒ 门禁绿的那一刻 index == HEAD，
两条拼起来才闭合，不会出现"`git add` 了就以为别人拿得到"（v3.4 的 worktree 假通过就是这么来的）。
`--lint-only` / `--update` 两种开发动作**豁免**这一条（调台账天然发生在还没 commit 的时候），这条豁免有测试钉着。

🔴 **原来那三个下载链接**（v3.6/v3.9 两次登记过）：`/downloads/AINovelEditor-${VERSION}-{arm64,x64}.dmg`
与 `AINovelEditor-Setup-${VERSION}.exe`，而 `frontend-web/public/` 目录不存在、版本库里 0 个产物
⇒ 三个按钮**全是 404**。这一刀**撤掉链接本身**而不是"把包放进去"，理由是决策⑤（不买 Developer ID、
不公证）：未签名未公证的包本来就不该由官网自助分发（macOS 会被 Gatekeeper 拦），
真要开放自助下载，先定的是签名与托管，不是往 `public/` 里塞文件。
⇒ 页面改成如实状态（不编造分发渠道、不承诺时间），架构选择器一并撤掉（没有包可下，
就不给一个点下去什么都不改的选择器），`VERSION` 那个硬编码常量撤掉（它声明的是"没有产物的东西的版本"，
且与 `frontend-electron/package.json` 是并排的**第二处真相**）。
顺带同一页面上另外三处"下载即…"的措辞一起改成与状态一致——**同一句谎改一半等于没改**。

⚠️ **下载链接那条判据第一版把自己的注释判成了违规**（假红）：解释"当初撤了哪三个链接"的注释里就写着那些路径。
⇒ 加"整行注释不算链接"（判据管的是作者**点得出去**的东西），正反各一例钉住；
但**只跳整行注释**，行尾注释仍算——这是刻意选的保守方向：宁可假红一次（改写法就绿），
不可假绿（断链躺在代码里没人知道）。

**验证读数**：`tests/test_release_gate.py` 39 条长到 **66 条**，**17 条变异全杀**；后端全套 **1629 passed**、
lint 台账 185 未涨。其中几条是**反向**钉的：
m03 把"整行注释也判成违规"这个方向杀一次（不杀，判据就会逼下一段真实的历史注释改口）；
m05/m10/m11 清空射程表、少一根源码根、把例外表塞成口袋——三种"判据还在但什么都不查"的拆法；
m06 删掉官网那一步、m07 换成 `tsc --noEmit` 便宜子集；
m14 用反向豁免盖住病根（`4f3f69ade` 那个形状回来）由"不许再有 `!`"那条抓到。
🔴 **m12 是最该记的一条**：把 `/lib/` 原样写回 `lib/`（病根复活），"真仓里被吃的文件"那条判据**不红**——
因为 `utils.ts` 一进库就从它的报表里消失了；抓到这件事的只有"点名探规则"那条。
⇒ 文首那段"两条判据的口径分工"不是设计出来的，是这一条变异测出来的。
还有一条**故意不做**：把 `utils.ts` 掏成空文件，或把 `!…src/lib/**` 那两行豁免加回去。
前者：别名测试只验"import 指向的文件在不在"，不验"它导出的名字对不对"（那是第二套 TypeScript 解析器），
后者是**行为等价变异**（`/lib/` 锚定之后它命中不到任何文件）——管住这件事的是形状封条，不是变异凑数。

☐ ~~**撞出来但需要用户定形，本轮不动**（下一格）：`AboutPage.tsx:35-60` 的"团队"是**四个虚构的人与履历**~~
—— **v4.2 已定形并撤掉**（用户选"整段撤掉"）：四个成员与履历 + 四张不存在的头像一起删，
判据也随着补上（静态资产进射程）。原文留在下面，因为它记着"为什么先定内容再定判据"：
（张明/李华/王芳/陈杰；"前Google AI研究员"、"斯坦福大学计算机科学博士"、"著名作家，出版过多部畅销小说"），
而四张头像 `/images/team/*.jpg` 与 `public/` 一样不存在（页面上必然是四个破图）。
它比坏图更严重：**这是对外虚构事实，且挂在官网上**；但"团队是否真有这么些人"不是我该替你写的，
所以本轮既不撤也不补，只登记，并把头像那一类扩展名留在判据射程**之外**
（先定内容再定判据，否则判据会把一个待定形的东西判成既成事实）。

**v4.0 的变化**：**L0-5 第三格（导出/恢复）按实测拆开——登记成缺口的东西，一半早就交付了，另一半不该待在 L0**。
这一格没写新功能，写的是一条**半个对账**的封条（v3.8 那次只钉了朝向的一边）。

🔴 **实测（AST 可达性，含同文件内传递引用；扫描面 = `app` + `tests` + `scripts`）**：
```
「恢复到某时刻」            : 已存在且已被测试走过 —— POST /chapter/rollback
                             先把当前正文存成 pre_rollback 再写回目标版、目标版不删、
                             退回那一版没保住 → 409（test_chapter_rollback.py 16 条、
                             test_change_task_rollback.py 也验了这个来源）
「整本导出」的链路          : 后端零实现（app/api/ 里没有任何导出端点）
「整本导出」的界面入口      : 前端也**没有**导出按钮（grep 全 src：只有支付档位文案里有这三个字）
StorageConfig 的 23 个定位器: 7 个无主 —— get_exports_dir / get_backups_dir / get_cache_dir /
                             get_outline_dir / get_assets_dir / get_agent_plans_dir / get_l2_errors_dir
                             （既无外部调用，也不被任何有主方法引用；纯死码）
```
⇒ 三条结论，都按"作者的心智"定形：
① **恢复到某时刻不是缺口**，是本清单自己登记错了。它连同"回撤不许是不可回撤的动作"那条顺序约束
  早就在代码里，而且真被测试走过 ⇒ 从 L0-5 的 ☐ 撤下（改成"已交付 + 判据在哪"）。
② **整本导出不属于"不可逆损失防线"**：作者保住稿子的路已被 v3.8 实测证明（拷走作品目录 / 一次 Git 提交
  带走正文、顺序表与版本历史）；导出缺的是"**把稿子交出去**"（发给编辑、留一份人质），那是产品功能不是防线。
  它也不满足"静默错误"那条——界面上没有按钮，所以没有"看着有其实没有"。⇒ **降 L1**，触发判据写死：
  作者提出"我要一份能直接交给别人的成品"或做对外发布流程时再做。
③ **v3.8 那条"两个 getter 是未接线的内部能力，保留待接"撤销**（原文已划掉并在原地留了理由）：
  `get_exports_dir` 的形状本身就错——导出物若落在 `.novelai/exports/`，它会被作者的 Git 提交带上、
  被"拷走整个文件夹"带上，而作者要的是**自己选落点**；`get_backups_dir` 管的"备份"真路子也已被实测否定。
  ⇒ "留着待接的定位器"不等于留着能力，只等于**诱导下一个人往错位置接**。七个一起删（不做兼容：零调用方）。

⚠️ **这一格真正值得单独记的是那条封条的形状**：v3.8 建的 `test_standard_dirs_have_owners` 钉的是
"**表里每一个目录**都得有一个被人调用的 getter 算出来"——它管住了"凭空 mkdir 空壳"，却**没管反向**：
getter 自己没人用时，表里根本没有它（`cache/backups/exports/outline/assets` 早在 `RETIRED_SHELLS` 里），
于是 7 个死定位器全绿躺着。同一文件里 `get_tool_outputs_dir` 的注释明写着
"一个只在文档里存在的落盘位置，比没有这个位置更糟"——**这句道理住在同一个模块里，却没管住旁边的五个**。
⇒ 补上反向判据（可达性 fixpoint：外部有调用，或被某个"有主"的方法在同文件内调用，才算有主），
 并把 7 个名字钉进 `RETIRED_PATH_GETTERS` 不许回来。

**第五条"守卫自己的守卫"**（v4.0，来自变异 m06）：**清单要钉内容，不许只钉非空**。
`test_the_retired_lists_are_not_emptied` 原先写的是 `assert RETIRED_*`——只验"非空"，
而**塞一个占位符进去照样非空**，后面每条按名字验的断言同时变成真空。这种拆法比清空更省事、
也更像"看起来还在维护"。⇒ 五张清单全部改成**集合相等**（要改清单必须连断言一起改，
那正是想让人看见的那一下）。

**交付读数**：`tests/test_project_structure.py` 13 条长到 **18 条**（反向封条 4 条 + 文本不算调用方 1 条），
全量 **1604 passed**、门禁五步全绿（台账仍 185 条）；**9 条变异全杀**
——含两条打在封条自身的（`hasattr` 那种"等价变异"没进列表，理由写在 harness 开头：
盘上没有回来的名字时它与真代码造不出可观测差别，管住这件事的是"真加回一个死 getter"那条）。

🔴 **顺带撞出一条更大的（本轮只登记，不动手，见 L0-4 交付面）**：**对作者的卖点有两个产地，而且已经漂开**。
后端 `unified_payment.get_subscription_plans` 写的是 `pro 39.99/399.99`、企业版 features 里含
**"批量导出"**（而那条链路的实现正是刚删掉的 `get_exports_dir` ⇒ 零实现）；
公开网页 `frontend-web/src/pages/PricingPage.tsx:8-63` 又**硬编码了一份自己的三档**
（`专业版 49/39`、企业版 features 里没有"批量导出"，却有"每月 200000 字 AI 写作额度""知识图谱"
"AI 一致性检查""深度数据分析报告"等条目）。⇒ 两条账都要还：
① 后端那份**零读者**（前端不消费它）⇒ 它是第二套真相的尸体，要么接上、要么删；
② 网页那份是**真到作者眼前、且涉钱**的对外承诺 ⇒ 每一条都得与实现对账（BYOK 之后"每月 X 字额度"
这一族尤其可疑——平台不再出 token，额度由作者的 key 决定）。这正是 v3.8 那一族（`auto_backup`）的对外版，
只是它挂在定价页上。

**v3.9 的变化**：**L0-5 第三格第一刀又是实测撞出来的第二条静默丢稿**——
它比第一条更隐蔽，因为吞异常的那一行**自带一句看起来合理的注释**："将重新创建"。

🔴 **实测**（临时作品，存到三版之后把 `manifest.json` 截断成非法 JSON，再按一次 ⌘S）：
```
读一遍历史（作者打开版本面板）          : []
再存一次（force_version=True）          : 没有抛异常
manifest 现在的版本                     : [(1, 'manual_save')]
盘上的快照文件                          : v001_…md  v002_…md  v003_…md（三个都还在）
被改写的快照文件                        : ['v001_…md']     ← 这一行才是事故
```
链条在 `chapter_version_manager._load_manifest`：读不懂就返回一份 `versions: []`
的空账本 ⇒ 下一次 `save_version` 把 `new_version` **算回 1**，而快照文件名是
`v{版本:03d}_{秒级时间戳}.md` ⇒ 同一秒内就撞上原来那一版的名字 ⇒ `write_text`
**把作者的第一版初稿原样覆盖掉**。`v002`/`v003` 侥幸保住**只是因为它们的名字没撞**，
不是这套东西有防线。全程零异常、零提示，面板显示"从来没有过历史"。

⇒ 这不是"账本没了、文件还在（还能手工捞）"那种降级，而是**唯一那份初稿被踩**。
它与 v3.7 那条同族（**用容错掩盖读不懂，再把损失转嫁给作者**），但更该先修：
第一条需要一个外部条件（版本目录写不进），这一条**只需要一次坏文件**——
而半截 JSON 的产地恰恰是**我们自己**：`_save_manifest` 与快照写入用的都是
`write_text` 直接覆盖，不走本仓那条"落盘要原子"的约定。
这条约定在同一个 `services/chapter/` 目录里已经写了四遍，其中
[`chapter_manifest.py:100-109`](../backend/app/services/chapter/chapter_manifest.py)
的注释连后果都写明白了：**"非原子写一次崩溃就会留下半截 JSON，然后 load 永久报错"**——
`chapters.json` 治好了，版本库这两处漏了，而它们管的正是作者写过的字。

四条腿（第 ③ 条是第 ① 条的产地治理，第 ② 条是兜底，第 ④ 条是这次被拒走到作者眼前时说的话）：
① **账本读不懂 ⇒ 从盘上重建，而不是当没历史**：快照文件名本身就带着版本号与时间戳，
  那才是这份账本的事实源。`snapshot_versions_from_names` 据此重造清单，只认文件名、
  **不读任何快照内容**（读函数不许有 IO 之外的开销，更不许有写副作用），来源标成空
  （`source=""` ⇒ `_tier_of` 判成里程碑档、不参与时间衰减；`attribution_of` 报"无归属"
  ⇒ 整任务撤回会把它当无主历史如实报出来，而不是猜一个轮次）。⇒ 版本号接着往上涨，
  **永不倒退、永不撞名**。字数（`word_count`）重建不出来就**缺着**：前端那一栏本来就是
  `v.word_count !== undefined && …`，宁可少显示一个数字，不假装知道。
  这不是新规矩，是本仓那条老话的又一次兑现：**派生索引读不懂时从事实重算，不许清空事实**。
② **写快照前若目标文件已存在 ⇒ 抛 `VersionSnapshotCollision`**：它顺着 v3.7 那条
  `_backup → VersionBackupFailed → 409 人话`的通路走到作者眼前——**正文不被覆盖、这次保存被拒**。
  账本与盘对不上账时宁可拒绝写，也绝不踩掉作者写过的字。
③ **manifest 与快照文件都改成原子落盘**（写临时文件 + `os.replace`），关掉半截 JSON 的产地。
④ **两种被拒分别说人话**（动手时补的，因为第一版共用了一句而那句是**错的指引**）：
  盘满/权限那句叫作者"确认磁盘没满再试一次"，而撞号时**同一个号还会再撞**——按那句话做只会反复被拒。
  撞号那句改成给得出下一步的动作：先把整个作品文件夹拷一份（或用 Git 提交一次）保住现有历史，
  反复被拒就把手上这稿另存一份到别处。分岔按 `e.cause` 的**类型**判（`VersionSnapshotCollision`），
  不按消息文字猜——`VersionBackupFailed` 因此多带一个 `cause` 属性（真因原来只塞在 `__cause__` 里，
  接口层拿不到）。

⚠️ **本格另外三项按实测降级**——"阈值只有版数没有字节上限""无后台 GC""删章留孤儿"这三条
我一直挂在 L0，但真实量级是 `du -sk` 读出来的、不是估算出来的：
这台机器 `~/.novelai` 整目录 **58M**；两部在写的作品里版本历史分别 **756KB / 292KB**
（正文则是 80KB / **17.9M**——正文比历史大两个数量级，而正文的容量没人担心）。
`PINNED_MAX = 30` 那行注释自己的估算（每章 <200KB）与实测同量级。
⇒ 字节级上限、磁盘可用空间检查、后台 GC **都不是上线前的真问题**；把它们留在 L0 既挤掉真问题，
也会诱导下一个人去写一套用不上的容量管理。而"删章保留版本目录"从来不是缺口，
是 `chapter_store.delete` 里写明的**有意取舍**（编号不复用 ⇒ 历史不可能被冒名，留着比销毁可挽回）。
⇒ 三条一起挪到 L2，触发条件写死：**单部作品的版本历史超过 200MB，或作者开始反映
`.novelai/` 被同步盘反复冲突**，才回头做容量。

**v3.8 的变化**：**L0-5 第二格（撤三处谎）落地**，而动手前的实测**推翻了我自己 v3.5 写下的两条**——
按本仓规矩先改本文，再动代码：

🔴 ~~"README 教作者用 Git 备份，同批生成的 `.gitignore` 却把 `.novelai/backups/` 与 `exports/` 排除在外
⇒ 作者照着做，**备份根本进不了版本控制**"~~ —— **这句不成立**。实测（真 `git init` + 真生成物 + 真写一章存一版）：
`git status --porcelain --ignored` 里被排除的真实文件数 = **0**，8 个文件全部进了版本库，
**含 `.novelai/chapter_versions/` 里那份历史快照**。原因很简单：那两个目录**压根不会被生成**
（`get_backups_dir` / `get_exports_dir` / `get_cache_dir` 三个 getter 全仓零调用方，
`STANDARD_DIRS` 早在 v 之前那轮就缩成 `chapters/` + `.novelai/` 两个根）。
⇒ 所以真实的病灶不是"挡住了作者的备份"，而是**三条排除不存在的目录的死规则**——
与本仓刚清掉的 `uv.lock` / `alembic/versions/*.py` 那两条同形：**它不挡任何东西，只误导读它的人，
并且埋一颗雷**：哪天真实现 `.novelai/backups/`，那条规则会在没人注意的那一刻把备份排除掉。
好消息也被实测钉住了：**README 教的那句"可以用 Git 进行版本控制"今天真的管用** ⇒ 它不该被撤掉，
该被**写实**（拷走目录/一次提交保住的是稿子与版本历史；带不走的是应用数据目录里的账号与跨作品账目）。

🔴 ~~"正文是普通文件（`project.json` 的 `structure.chapters_dir = "chapters"`）"~~ —— 结论对，**依据取错了**：
那个键全仓零读者，代码用的是常量 `chapter_identity.CHAPTERS_DIR_NAME`。
⇒ 顺手撞出 `project.json` 里 `settings` 与 `structure` **两段共 9 个键全是写了没人读**
（写它的只有 `_create_project_config` 一处，读它的代码一个都没有，前端也一次都没读过）。
其中 `auto_backup: true` / `backup_interval_minutes: 30` 是本格的靶心——**对作者明写一个不存在的功能**；
而 `auto_save` / `index_auto_build` 是另一种害：它们**碰巧**说的是真话（自动保存与索引刷新确实存在），
但不由这两个键承载，留着就是让下一个人以为"改这个键能关掉它"。

撤的四处（都按"确定没用的整条删掉"，不做兼容、不留开关）：
① `project.json` 的 `settings` 与 `structure` 两段**整段删掉**；
② 项目 `.gitignore` 模板里 `.novelai/cache/`、`.novelai/backups/`、`exports/` 三条死规则删掉
  （`*.tmp` / `*.bak` / `.DS_Store` / `Thumbs.db` 这些管的是真会出现的垃圾文件，留着）；
③ README 模板把"定期备份项目"这句空话换成**可操作的事实**（备份=拷走这个文件夹/一次 Git 提交，
  保的是 `chapters/` 与 `.novelai/chapter_versions/`，带不走的是 `~/.novelai/` 里的账号与账目）；
④ `background_tasks.py:80` 那句"作品的备份/导出/随手分享都不会把它带出去"（它约束一条不存在的链路）
  改成它想说的真事实：模型 key 存在 `~/.novelai/model_config.json`，**在作品目录之外**，
  所以拷走/分享作品目录天然带不走它。
🔎 **动手时又撞出同一族的第五处**（判据相同，所以一并撤）：`.novelai/config/settings.json`
——建作品时写的一份"用户设置"（editor / ai_assistant / index / export 四组），实测**全仓零读者**：
`StorageConfig.get_settings_path` 除了写它这一行再无调用方，前端一次都没读过。
它比 `project.json` 里那两个键更会误导：文件里写着 `theme: dark`、`model: deepseek`、
`export.include_metadata`，每一行都像"改了这里就生效"，而主题在 Electron 侧、模型 key 在
`~/.novelai/model_config.json`、导出根本没有链路。⇒ 写它的那一步与那个 getter **整条删掉**；
老作品盘上那份文件不动（零读者 ⇒ 无行为变化，不做兼容）。
⚠️ 但**搬运它的东西要留着**：`backend/scripts/migrate_storage.py` 仍会搬这份既有文件，
`tests/test_author_decisions.py` 仍拿它当"作品里一个非章节文件"来写——那都是既有事实，不是承诺。

**封条的形状**（仿本仓已有的 `test_project_structure.py::test_standard_dirs_have_owners`——
"每一项都得有人用"是同一把尺子）：`RETIRED_CONFIG_SECTIONS` / `RETIRED_PROMISE_KEYS` /
`RETIRED_IGNORE_RULES` / `RETIRED_ARTIFACT_FILES` 四张"已经撤掉的东西"清单钉死不许回来；
`.gitignore` 那三条不许回来，而垃圾文件那几条**必须留着**（防"删过头"）；
README 用两条判据钉形状而不是措辞：**讲备份的那一节必须同时给出"保什么"（点名 `chapters/` 与
`chapter_versions`）与"怎么做"（拷走 / Git）**——将来重写文案不该红，退化成"记得常备份哦"必须红；
**README 那句"用 Git 提交一次也算备份"用真 git 验**（稿子、顺序表、版本历史快照都必须
出现在"会被带进版本库"那一半里，且没有任何真实文件被排除）。
为什么不自己写一份 `.gitignore` 匹配器：那等于第二套真相，它会与真 git 漂开。

四条**守卫自己的守卫**（每条都对应一次真摔过的坑，见"验证工具"那十条；v4.0 又补了第五条——
**清单要钉内容而不是钉非空**，理由见文首 v4.0）：
· **阳性对照**：往 `.gitignore` 里临时加一条真能挡住 `chapters/` 的规则，同一段读法**必须**报出被挡的文件
  ——否则"没有文件被排除"的全绿可能只是读不懂 `git status` 的 `!! ` 前缀；
· **扫描面不许缩小**：假承诺键既可能住在后端也可能被前端读，`PROMISE_SCAN_ROOTS` 钉成
  `{后端 app, 前端 src}` 的**集合相等**，而不是"遍历它验存在"（后者少一项照样绿）；
· **判据形状不许漂**：只认引号里的键形状（`"auto_backup"`），注释里提到这个名字不算违规——
  这条也配了反向用例（塞进去的假键必须被抓、写成注释的必须不抓）；
· **清单不许清空**：`test_the_retired_lists_are_not_emptied`——把基线清零、把扫描根减一项，
  测试都会立刻全绿，而它守的东西已经没人守了。
⚠️ 顺带更正一条**测试自己在骗人**的写法：`test_work_identity.py` 原先用
`config["settings"]["auto_save"]` 来验"改名不会顺手重写别的段"——拿一段**死数据**当"别的段"，
验的其实是空气。已换成 `created_at`（改名不许动它）。

⚠️ ~~**一条判据上的区分，记下来免得下一格搞混**：`get_backups_dir` / `get_exports_dir` 这两个 getter
是**未接线的内部能力**（第三格"导出/恢复"要接的就是它们），不是**对外承诺** ⇒ 本格不删它们；
要删的是"README/`.gitignore`/`project.json` 里对作者明写出来的那部分"。~~
⇒ **v4.0 撤销这条判断**（它挡下了一次该删的死码）：到了"接"的时刻实测，`get_exports_dir` 的**形状本身就是错的**
——导出物不该住在作品目录里（它会被作者的 Git 提交带上、被"拷走整个文件夹"带上，而作者要的是自己选落点）；
`get_backups_dir` 管的"备份"已被 v3.8 实测证明真路子是拷走目录/一次提交，不是应用替作者造的第二份盘。
⇒ 留着"待接的定位器"不等于留着能力，只等于**诱导下一个人往错位置接**。两个 getter 连同另五个同族一起删（见 v4.0）。

**验证**：`tests/test_project_structure.py` 从 9 条长到 **13 条**（新增的正是上面那一族），
`tests/test_work_identity.py` 里那条假探针已换掉；**13 条变异全杀**（读数记在 L0-5 那一格）；
后端全套 **1568 passed**、发布门禁**五步全绿**、lint 台账仍是 185 条（本轮没引一条新债）。

**v3.7 的变化**：**L0-5 第一格（静默丢稿）实测成立并修掉**。形状是"当场拒 + 说人话"，
不是"记一条没人看的日志"——这条传统本仓早有（`test_chapter_write_gate.py`、`PinnedLimitReached`），
这次只是把它接到写盘链的另一半上。

🔴 **缺陷本体（不是推论，临时作品实测）**：`chapter_store._backup` 在版本备份失败时
`except Exception: logger.warning("⚠️ 版本备份失败（不影响保存）…")` 就返回，而 `save_content`
的顺序是"先备份旧版 → 再原子写新稿"，**备份没成照样覆盖**。把版本目录做成存不下东西再存一次 ⌘S：
`调用结果：没有抛异常，返回 chapter_00001`／`正文现在是：这次要覆盖上去的新稿`／
`版本目录：空的（一版都没留下）` ⇒ 界面说"章节已保存"，先前那一版永久不可回退，
唯一痕迹是一条作者看不见的日志。

修五处（每一处都仿本仓已有形状，没新造机制）：
① `_backup` 改成抛出专用类型 `VersionBackupFailed(chapter_id, cause)` —— 仿 `PinnedLimitReached`
  那条理由：单独一个类型是为了让接口能原样回一句人话，不许混进 `ValueError` 靠字符串猜；
  原始异常留在 `__cause__`（没了它，运维只知道"没存下"，分不清盘满、权限还是路径坏了）。
② 四个写盘端点共用**一处**措辞 `_backup_refusal()` → `409 {"reason":"version_backup_failed","message":…}`
  （`/chapters/save`、`/chapters/rename`、`/chapter/rollback`、`/chapter/proposals/apply`）。
  名字在 `project.py` **模块顶层**导入 —— 那正是 `annotate`/`finalize` 里注释过的坑：
  `except` 子句求值时函数内的局部名可能还没绑定 ⇒ `UnboundLocalError`。
③ `change_task.rollback_task` 里被拒的那一章进 `result.blocked`（沿用"落点快照已丢失"那一类如实报出），
  **不进 `restored`** —— 否则"点了撤回但一字未动、界面回报成功"就是这格要修的同一类。
④ 采纳提案被拒时**提案不被消费**（拒绝发生在 `replace_hunks`/`delete` 之前）。这条配了测试，
  因为它是"作者腾出磁盘后可以原样再采纳一次"的全部依据。
⑤ **前端两条保存通路都必须让作者看见"没存成"**：原先 ⌘S 与 3 秒防抖都只 `console.error`，
  对作者等于不存在——闸门把"静默丢稿"换成"静默没保存"是不够的。
  新增纯函数 `src/lib/saveRejection.ts`（后端 `detail` 有两种形状：字符串 / `{reason, message}` 结构体，
  **只许读 message**；把整个对象当文字显示就是 `[object Object]`，指引全废），
  收口在 store 的一处 `noteSaveOutcome(text, announce)`：防抖只在"由顺变不顺"那一帧提示一次
  （每 3 秒刷一次的下场是作者把它当噪声，那时它才真的等于没有），⌘S 是主动按的 ⇒ 每回都得有回音。
  标题栏那个"未保存"照旧是事实，但它没回答"我写的字还在不在、该怎么办"。

**取舍记在代码里，也记在这里：拒绝保存付得出代价，静默覆盖付不出** —— 新稿还在编辑器里，
作者腾出磁盘再存一次就复原；旧稿一旦覆盖，除了日志再无痕迹、不可回撤。
所以闸门对**最常走的那一路（防抖 `user_edit`）同样生效**：只拦 ⌘S 等于把缺陷留给日常路径。
`_record_creation`（"这一章是哪轮 AI 建的"那条归属）**仍然只告警不抛**，这不是遗漏而是时序不同：
它失败时章已经落盘，抛出去既撤不回那一章、又让作者以为"没建成"而再建一次；
代价只是"这一章无法归属到那轮任务"（撤回时会被当无主历史如实报出来），不是丢稿。

**验证**：`tests/test_chapter_backup_gate.py` 16 条（判据本身／顺序与"不许吞异常"的 AST 封条／
接口层人话／整任务撤回的 blocked，另配一条**反向对照**——正常保存必须照样过得去，
否则"永远拒绝"这种实现能让所有断言全绿）+ `src/lib/saveRejection.test.ts` 16 条；
后端全套 **1559 passed**；**14 条变异全杀**：把 `raise` 改回 `logger.warning`（缺陷本体）、
两处 `_backup`/`_atomic_write` **顺序漂移**（save_content 与 rename 各一条）、`except Exception`→`except ValueError` 窄化、
`from e`→`from None`、只在 `force_version` 时才拒、端点不认这个拒绝（→500）、
人话里删掉"一个字没动"、409→500、change_task 挂错异常类型、前端三种搬运错法。
发布门禁**五步全绿**，lint 台账仍是 185 条（新增文件一条债都没引）。

**顺手更正两处假话**（都是读到自己写的句子才发现的）：
· `change_task.py` 文件头那句"落点规则是**全套设计里唯一会静默丢稿的一处**"不实——刚实测的这处
  就在同一份设计里。已改成"判据写错就会静默丢稿的一处"。**"唯一"这种词一旦写下，
  下一个同类缺陷就会因为这句话而被放过**，这条教训比这句更正值钱。
· `_record_creation` 原来写着"失败只告警不抛：**与 `_backup` 同规矩**"——修完之后两者规矩相反，
  那句话留着就是在指一条不存在的规矩。

⚠️ **同族病灶又登记两处**（本次没动，读数先钉住免得漂；归第二／第三格）：
· `world_bible/storage.py:270-290` `_create_version` 是**完全同形**的吞异常
  （`except Exception: logger.warning("创建版本备份失败")`），而 5 个 `save_*` 都在它之后
  直接 `open(…, "w")` 覆盖 JSON。危害比章节小一档（那处 `.history` 文件头自己写着
  "只写不读的手工救命稻草"，连 rollback 都当假功能删过），但形状一模一样。
· `chapter_version_manager._load_manifest:636-650`：manifest 读坏了（`JSONDecodeError` 或任何异常）就
  **返回一份空 `versions` 并"重新创建"** ⇒ 下一次 `save_version` 把 `new_version` 算回 **1**、
  `v001_*.md` 被同名覆盖、manifest 只剩一版 ⇒ **历史从界面上整段消失，而这次写入"成功"**。
  本次这道闸**抓不到它**（`save_version` 一路不抛），是独立的一处静默失效。

**v3.6 的变化**：**用户定了两件事**（→ 记为决策⑤）：**不买签名证书**、**Apple Silicon 发布机不急**，
目标是"**先保证当前这台机器能正确打包**"。照这个目标跑真实那条路径，当场撞出一个**打包链的真断裂**：

🔴 `frontend-electron/pnpm-workspace.yaml` 里只有 `ignoredBuiltDependencies`、**没有 `packages:`**
⇒ pnpm 只要看见这个文件就把这里当 workspace 根，而 `packageManager` 钉的 **pnpm 9.7.0** 遇到空/缺
`packages` 会让**任何** `pnpm run …` 直接失败（`ERROR packages field missing or empty`）
⇒ `build-electron.sh` 第二步（前端构建）必挂。而**门禁当时五步全绿**——因为它前端那一格跑的是
`npx tsc --noEmit`，一个**便宜子集**，恰好绕过唯一会失败的那条命令。
⇒ 修三处：① 补 `packages: ["."]`（并解释为什么单包项目也得写）；② 门禁前端那格改成
**跑打包脚本将要跑的同一条命令** `pnpm run build`（它本来就是 `tsc && vite build`，类型检查一分不少，
还顺带把"产物造得出来"覆盖了）；③ 加一条**不依赖跑 pnpm** 的静态封条（`packages:` 必须非空），
这样根因会先红，报的不是"vite 没起来"而是那句自相矛盾的 workspace。
封条两侧都钉死：打包脚本改用 `npm` 也算红（漂移要各自抓得住）。7 个变异全杀。

✅ **本机 x64 端到端实测跑通**（这才是"能正确打包"的定义，也是昨天 arm64 包在这台 Intel 机器上
做不到的那一步）：门禁五步全绿 → PyInstaller 后端 → `pnpm run build` → electron-builder
`packaging platform=darwin arch=x64` → 产物 `AINovel Editor-1.0.0-mac.zip` **193,957,953 字节** + blockmap；
`open` 那个 `.app` ⇒ Electron 起来了、**并且用包内那份后端**（`Contents/Resources/backend/novelai-backend`
`--host 127.0.0.1 --port 18888`）应答 `/health` = `{"status":"ok","version":"1.0.0"}`；退出后无孤儿后端。
`file` 指着同一个包：主程序 x86_64、后端 x86_64 ⇒ **架构自洽**（昨天那个 arm64 包缺的正是这一点）。

⛔ **仍然只剩 dmg**：`open /Volumes/AINovel Editor 1.0.0/.VolumeIcon.icns: permission denied`，
根因还是我这侧的沙箱（`TRAE Sandbox Error: Not allow operate files: /Volumes/…`），与 workspace 那个洞无关。
⇒ 需要你**在终端跑一次** `bash scripts/build-electron.sh` 才算这条闭环。
按决策⑤，**zip 才是主交付物**（少了 dmg 这个会失败的步骤，且 zip 恰好是 Squirrel.Mac 需要的形态）。

⚠️ **我这一天里第二次被自己的测量工具骗**：为了"确认改动没弄坏 install"而跑 `pnpm install --offline`
——它**不是只读探测**，它决定重建链接（`Packages: +1079`）后在中途因离线拿不到 tarball 失败，
把 `node_modules` 顶层链接清掉了，`pnpm run build` 随即报找不到 axios。已用 `--frozen-lockfile` 完整修复
（4 分 25 秒、锁文件未变）。⇒ 记为验证工具**第九条规矩**。

🔴 **顺手撞出交付面的第二个"承诺不存在"**：`frontend-web/src/pages/DownloadPage.tsx:27-35` 的三个下载
链接（mac arm64 / mac x64 / win）指向 `/downloads/AINovelEditor-…`，而实测
`frontend-web/public/` **目录根本不存在**、仓里没有任何 `.dmg`/`.exe`；且页面写的文件名
（`AINovelEditor-1.0.0-arm64.dmg`，无空格）与 electron-builder 实际产出
（`AINovel Editor-1.0.0.dmg`，**带空格**）**对不上** ⇒ 就算把文件放进去，链接也是 404。这条入 L0-4 待办。

**v3.5 的变化**：**打包实验跑到底**（回答"没有证书是不是不能打包"），结论是——
**能打包**：`zip` 产出 193MB（189,288,860 字节）且里面确实带着后端；**但发出去的包今天跑不起来**，而且是两个独立原因，
其中一个**比证书更靠前**：
🔴 **开发机是 Intel，而后端由 PyInstaller 现场产出、不能交叉编译** ⇒ `--arm64` 包里的后端是 `x86_64`
（`file` 指着同一个包：主程序 arm64、后端 x86_64）。Apple Silicon 用户要么靠 Rosetta 2 要么起不来。
⇒ **发布机必须是一台 Apple Silicon Mac**，这条卡在证书前面：签名签得再对，架构错了照样白搭。
🔴 另一个才是签名：产物只有 Electron 自带的 `adhoc` 签名、`Sealed Resources=none`、`Info.plist=not bound`，
`spctl -a` 判死（`code has no resources but signature indicates they must be present`）
⇒ "下载→双击"这条路不通。签名跳过的**原文**也拿到了（`cannot find valid "Developer ID Application" identity`）。
⛔ `dmg` 这一步**在我这侧验不了**：症状是 `open /Volumes/…/.VolumeIcon.icns: permission denied`，
 看着像 macOS 权限或 electron-builder 的毛病，但日志最后一行写着
 `TRAE Sandbox Error: hit restricted / Not allow operate files: /Volumes/…`
 ⇒ **根因是我的执行环境不允许写挂载卷**，两次跑（第二次专门申请跳出沙箱）都卡在同一处。
 机器和挂载权限本身没问题（手工 `hdiutil` 造 UDRW 卷 + `touch` 隐藏文件成功、无残留挂载）——
 这条要**用户在终端跑一次**才有答案，记的是**观测环境的边界**，不是产品缺陷。
↔️ v3.3 留的那条**推论**已查证：官方文档明写 macOS 自动更新**必须签名**、且 `zip` 是 Squirrel.Mac 的硬要求
⇒ "没证书的代价"确认是"发出去再也更新不了"，不是"装不上"；本机侧补一个读数：
`dist-electron/` 里**没有 `latest-mac.yml`**（`publish` 为 `null`）⇒ 更新元数据这一环今天压根不存在。
⚠️ 边界：自动更新那条是**文档确证**，不是本机端到端实测（本机连 `electron-updater` 都没装）。

**v3.4 的变化**：**L0-4 第二格（依赖可复现）落地**，并**再次用实测推翻本文自己的一句话**。
被推翻的那句在 L0-5：~~"`.gitignore` 的 `alembic/versions/*.py` 真正会吃掉的是今后新写的迁移"~~——
那条规则是**根锚定**的，本仓迁移在 `backend/alembic/versions/`，实测 `git check-ignore` 探针退出 **1**
（从来没被吃过，8 个迁移好好在库里）。⇒ 规则**整条删掉**（"确定没用的整条删掉"是本仓规矩），
L0-5 的真实风险回到那条已爆的债上，而不是一个想象中的预防性提醒。
同形的第三处错误是 `uv.lock`：这次**不是推论**——盘上 606KB / 3189 行 / 解析出 135 个包，
`git ls-files` 却是 **0**，被 `.gitignore` 的 `# uv` 段吃掉；而 39 条依赖有 **37 条是 `>=`** 开区间
⇒ "这天装的到底是哪些版本"没有任何东西能回答。交付四件、每件一条测试（8 个变异全杀）：
删规则 + 锁入库 + 镜像 `COPY uv.lock` 且 `uv sync --locked` + 门禁表加 `uv lock --check`。
本轮四条只有动手才会有的读数：
① **`uv lock --check` 到底抓不抓得住分叉**，我用真锁做了漂移探针（删掉一个 `[[package]]` 块）
⇒ 退出 **1** 并明说 "The lockfile needs to be updated"；还原 ⇒ 退出 **0**。
（第一次探针是无效的：我把假依赖塞进 pyproject，测到的其实是 TOML 语法坏；
 而 `$?` 接在管道后面取到的是 `tail` 的码——**测量方式本身要先被验**。）
② **`git check-ignore` 默认跳过已跟踪的文件**：所以"文件在库里"会让"规则被重新加回来"这件事
**永远看不见**。变异 n04 就是这么假存活了一次，加 `--no-index` 才是"只看规则"。
③ 门禁现在五步全绿、2 分 30 秒：lint 台账 + 依赖锁 + 后端全套 + `tsc --noEmit` + 前端纯函数测试。
④ **worktree 干净检出把一次"假通过"抓了出来**：第一次检出里**没有锁**——我只 `git add` 了它、
还没 commit，而两条封条查的是**索引**，当时全绿。⇒ "进了索引"不等于"别人 clone 得到"；
commit 后重跑才真成立（锁 606343 字节逐字节相同、`uv lock --check` 退出 0、
`uv sync --locked --dry-run` 说 "Would install 129 packages"）。

**v3.3 的变化**：**L0-4 第一格（发布门禁）落地**，同时**推翻本格先前写的一句前提**。
先记那句被推翻的话——原文是"测试资产本身不缺（后端 73 个测试文件、前端 `lint --max-warnings 0` + `tsc`），
**缺的是强制它通过的地方**"。实测：**检查本身就是红的**（`ruff check .` 233 条、`npm run lint` 150 项含 5 errors
⇒ 退出码 1），所以缺的不止"强制的地方"，连"能通过的基线"都没有。用 `git worktree` 把本周起点
`e76f174bc` 单独 checkout 对照：ruff **234** / eslint 同样 150 ⇒ 这批债是**既有的**，本周一条没造、也没还。
"门禁第一天必须绿"这条前提在原地不成立，于是本轮的真实交付是**台账棘轮**（详见 L0-4 本格实测块）：
机械可修的先自动修（ruff 190/233 → 40、eslint 5 errors → 0），剩余 185 条按 `(文件, 规则)` 进
`scripts/lint_baseline.json`，此后**只减不增**。
另记三条只有动手才会遇到的读数：
① **`.github/workflows` 加了也没东西执行**（`git remote -v` 实测远端只有 gitee）⇒ 门禁挂在
`scripts/build-electron.sh` 这个**必经动作**上，而不是挂在平台身上——"没人走的通路等于没有那条通路"
这条老判据第 N 次兑现；
② **打包链在这台机器上从未完整跑通过**（`dist-electron/` 目录此前不存在）。三连败各是不同根因，
其中一条**根本不在仓库里**：`~/.npmrc` 的 `ELECTRON_MIRROR=http://npm.taobao.org/…` 域名已停服
⇒ electron 运行时下载 404。这是机器配置，**不该由我悄悄改用户的文件**，故只入档并给出改法；
③ **0 个有效签名身份时 `electron-builder` 静默跳过签名**——它不拦打包。所以"没证书能不能打包"的答案是
**能出 `.app`**（实测产出 `dist-electron/mac/Electron.app`），真正可能付掉的代价是**自动更新**（推论，待查证）。
④ 顺带给**验证工具加了第七条规矩**，来源是变异跑分器自己造假：多段变异的锚点必须在上一次改完的文本上
**串联**应用，我第一版每次都从原文重写 ⇒ 只有最后一段生效，于是"门禁挪到打包之后"这个变异**假存活**了。
假存活比假红更贵——它会让下一步去补一条本不需要的判据，从而把封条越拧越松。

**v3.2 的变化**：**b2 落地**（界面上那一个输入框），于是 v3.1 末尾那条"b1 交付后作者还用不了"当场兑现——
从这一刻起，本机跑通这件事**不再需要手工编辑任何文件**。三处入口：作者第一次打开那一屏（`EmptyEditor`）、
AI 面板那句"还没有配置模型 key"旁边、右上角用户菜单。后端三个口 + 一个只收 provider 的重验口，
保存即验真、验真失败也保留那把 key，厂商的拒绝按**八档**各说一句话（第六格剩下的那一半"断流怎么说"
与本格同批定形并落地）。
另加一条**通用**收口：审计中间件从此**按字段名脱敏**（不是按路径登记），理由是"新端点默认被保护"
比"每加一个端点有人记得登记"可靠——而这条链**今天还是死的**（`request.state.user` 全仓零赋值点），
所以测试是**把链接通了再测**的，验的是通电以后的形状。
本轮最值得单独看的三条读数：
① **真 key 验真撞上 25 秒不回话**（b1 那天同样的 prompt 几秒就回）⇒ 厂商侧超时下限 120 秒、
渲染进程 30 秒就掐，中间那段夹缝**必须由验真自己钉上限**，新增第七档 `timeout`；
② 变异第一轮**活下来两条**（`_is_model_unknown` 的同现判据、`costPreviewLine` 的 null 分岔）
——都是"我以为有测试"那类，量出来才发现**没有任何测试走过**（这条老病又从别的方向冒出来了）；
③ 推翻了一条**本格自己刚写下的判据**：前端第一版把 axios 的 `timeout of 30000ms exceeded`
 当人话保留上屏并配了测试，按这一轮的尺子（作者的上手难度）改成"axios 那三句英文一律不上屏"；
 ④ 顺带把**验证工具的规矩从五条加到第六条**：文本型封条（没有 AST 可依赖那种）钉"名字出现过"
 挡不住改名、挡不住把守卫换成常量假、挡不住把延迟改成 0——要钉**调用形状与取值范围**；
 ⑤ 分档从六档长成**八档**，两处都是"合成一句就会把人支去做错的那件事"：
 `timeout`（连上了但厂商没回话）与 `no_local_key`（本机这一侧根本没存上）。
 后者尤其说明问题——b2 第一版把它借用了 `model_unavailable` 那一档，而那档的文案叫作者**换个别名**，
 于是"盘上没有 key"会被翻译成"去动一份压根没配上的东西"。**这一条是写文档时读自己代码读出来的**，
 不是实测撞出来的：`verify_provider` 里那个 `except MissingModelKey` 分支在今天的链路上近乎不可达
 （`PUT` 先存后验、`DELETE` 不验），所以它没有症状、测试也没管过它——**近乎不可达的分支也要按档归位**，
 因为它哪天可达时说的就是那句错话。
 读数：后端 **1504 passed**（本格 +46）、前端 `test:lib` **137 passed**、`tsc` 干净、`npm run build` 通过、
  变异 40 次改法**补强之后全杀**（其中 5 次先活后杀，逐笔记在 L0-2 的 b2 块里）。
☐ **b2 没做的事**（不许由 b2 的 ☑ 盖过去）："添加自定义模型"（按换尺子降到以后的订阅档）、
 打包态的界面实测（L0-1/L0-4 那两格）。
 ✅ ④ 那半句"生成完给一句这一轮大约花了多少"**不用做**——它本来就在界面上：每一轮下方的
 `TokenStats` 里有 `≈ ¥{cost_rmb}`（`AgentTurnCard.tsx` 传 `showCost`，数字由后端
 `token_tracker.cost_rmb()` 按内置定价换算含缓存折扣）。本轮列 b2 待办时我按"BYOK 之后才需要加"
 把它记成了欠项，读码才发现既有链路已经把它供出来了——**改判的那一侧是文档，不是代码**。
 于是 b2 的 ④ 是两半都有产地：粘之前那一句（`cost_preview`，只按输出估的下限）在设置页，
 跑完之后那一句（真实用量的钱）在每一轮底下。

**v3.1 的变化**：**b1 落地**（后端换腿：桌面出网改认本机 `model_config.json`，网关那条腿连同 3c 的
入站凭据通路整条删除，外泄面封条同批建起）。后端 1458 passed（删 35 条随退役链作废的旧用例、
新增 71 条），前端 97 条 + `tsc` 干净，变异 22/22 全杀。
真跑一遍的读数记在 L0-2 的 b1 实测块里，其中三条最值得单独看：
**清空 `.env` 那个全局 key 之后照样能发**（回落腿真的没了）、**后端起着的时候现场写配置立刻生效**
（作者粘完 key 不必重启）、**坏 JSON 答 `config_unreadable` 而不是"还没配"**（免得作者重做已做过的那步）。
顺带抓到并修掉一条通用病：**测试把真实的 `~/.novelai/` 当工作目录写，且全程绿着**
——它不在测试输出里露症状，验证工具的规矩因此从四条加到第五条（新增落盘产物第一条测试就得自带隔离夹具）。
☐ **b1 交付后作者还用不了**（配置只能手写）：`set_api_key/clear_api_key/mask` 在生产代码里零读者。
⇒ **b2 是紧接着的一格，且 b2 未完不要发布任何包**。
   ↪︎ **这条 ☐ 由 v3.2 关掉**（b2 落地，实测三处入口 + 保存即验真）——见上面 v3.2 与本格 b2 的实测块。

**v3.0 的变化（前提改判，不是进度）**：**决策①"平台出 key"被推翻，换成 BYOK**（用户自带 key，
界面给"添加模型"的配置入口；平台代付降级为以后的一档）。按"决策若推翻，先改本节再重排清单"的规矩，
本轮**没动一行代码**，只做重排。改判的账（详细判据见 §〇 与 L0-2 的改判块）：
· **失去理由**：桌面侧那条"问网关"的链——`AINOVEL_GATEWAY_URL`、3b 后端的代问/缓存/分级/节流、
  3c 的入站凭据通路（它搬的是"用户的登录态"，BYOK 下出网点要的是"用户配的 key"，两件事不再同源）。
· **保住**：第 1 格的角色白名单封条（网关角色的隔离仍是事实，只是暂时没人连它）、第 2/3a 格的**网关侧**
  实现（未来订阅档直接接回）、3b **前端**那半（清单驱动下拉 + `canSend` 拦截 + 不可用时那句人话——
  形状一模一样，只是产地从网关的应答换成本机配置）、`DeepSeekProvider` 吃 `base_url` 那个真 bug 的修复。
· **降级**：3d 账本 → 可选的"我自己烧了多少"展示；3e 配额 → 移出上线射程；L0-4 自动更新 → 高优先不挡上线。
· **新增（这是 BYOK 真正的净工作量，且全仓目前**零产地**）**：模型配置的存放与读取、界面上的
  那**一个**输入框与验真、以及**用户 key 不外泄**的那组封条——位置就是原来"平台 key 绝不进分发包"那条，
  判据一字不改，主体从运营方换成了用户。读码确认：`Setting` / `SettingCategory` 是**小说设定**
  （`work_id` + 6 位哈希 id），不是应用配置，别拿它当 key 的家。存储选型已定：**机器级 JSON**
  （`USER_DATA_DIR/model_config.json`），三条理由连同被否掉的两个候选都记在 b1 里。
· **同轮换尺子（用户指令）**：上面那些取舍原本全按"事实源/工程纯度"排，之后一律按
  **"作者的上手难度与心智"**重排——它当场改掉了三件形状：默认路径只问用户要一个 key
  （`base_url`/别名/静态事实内置，"添加自定义模型"降到高级区）、**开发机与用户走同一个框**
  （于是"先起第二个进程再改认证口"那种文档复杂度根本不该存在——它出现过，见 v2.1/v2.2 那两条被推翻的推论）、
  **惊吓不许转嫁**（成本预告 + 失败说人话）。施工次序因此从五格压成 **b1/b2 两格且必须挨着交付**：
  原次序里前四格做完，作者**还用不了**（配置得手工编辑文件）。
· **连带解决**：用户此刻卡的那条"本机没有配置推理网关地址"在 BYOK 形态下**不再存在**
  （没有第二个进程要起、没有登录态要递给谁、`frontend-electron/.env` 也不用把认证口指回本机）。

**v2.2 的变化**：v2.1 末尾那句"仍然不通的只剩云端 token 打不进本机网关"也被**开发形态的走法**关掉了
（3c-1 的 ☐ 转 ✅，实测）：`frontend-electron/.env` 把认证口与页面口都指到本机后端，
登录窗走"浏览器授权"——设备授权三个口本机全挂着，`GET /device` 实测 200，
走完拿到的是本机网关认得的 token。两份 README 补了这段步骤与它的边界
（只解决开发形态；生产是云端登录 + 云端网关同一套签发）。
➕ 顺带抓到"读了没人配"：错误信息让你配 `AINOVEL_GATEWAY_URL`，而 `.env.example` 里没这个键。
🪞 顺带实测了"本地能不能分辨出两个人"，结果**把我自己刚写下的话推翻了**（原话：开发态鉴权一律落回
镜像用户，所以 3d/3e 在本地测不出来）。实测的形状是**一侧分得出、一侧分不出**：
同一台机器两个进程、注册 alice/bob 两个账号、各拿一个本机签发的 token——
· **网关侧**（按文档以 `production` 起）：`alice` 的 token 转发日志记 `user=2`、`bob` 记 `user=3`，
  垃圾 token `401` ⇒ **按人记账 / 按人限流在本地测得出来**，不用等 L0-3。
· **桌面侧**（`backend-manager.js` 硬编码 `ENV:'dev'`）：两个 token 打 `/api/auth/me` 都答
  `id=1 / local@local.dev`，垃圾 token 也 `200` ⇒ 被抹平的是**这一侧**，
  受它牵制的只有"挂在桌面后端 `current_user.id` 上的按人逻辑"（本机作品目录那批死变量，见 L0-3 第 4 条）。
⇒ 那句推论错在**把桌面进程的短路当成了全链路的短路**；3d/3e 的验收口径不需要因此挪走。

**v2.1 的变化**：**"开发机跑不通真模型调用"这条被实测推翻了**（3c-1 的 ☐(b) 关掉）。
一台机器、两个进程、隔离的 `USER_DATA_DIR`，走完：本机注册口拿 token →
桌面后端 `GET /api/models` 答 `fresh` + 6 项 → 出网点解析出 `base_url=…/api/inference`
且 `api_key` 是那个用户 token（不是厂商 key）→ `get_llm_provider().chat()` 经网关真发一次。
原来那两句前提是错的：起不来的只是 `gateway + development`（`production` 在本机跑得好好的）；
"能在本机签发给本地用户的形态"**一直就有**——桌面后端自己的 `/api/auth/register|login`
配上决策④那个同库同 `SECRET_KEY`，"解签 + 查得到人"同时成立。
⇒ 第 3 格挂着的那条"能给出可照做的本地双进程步骤时再改 README"当场兑现：
两份 README 的 Quick Start 重写，删掉"填 `DEEPSEEK_API_KEY` 就能跑"那段断根后已失效的指导。
☐ 当时认为仍然不通的只剩一条：**云端登录那个 token 打不进本机网关**（对称密钥不是同一把），属 L0-3。
   ↪︎ **这条 ☐ 当天就被 v2.2 关掉了**（开发形态的走法，实测）——见上面 v2.2 的变化与本项 3c-1。
➕ 顺手记下两处"配了没人读"的形状（不是本轮的活，但都是同一个病灶）：
桌面进程读 `AINOVEL_DATABASE_URL` 里的 postgres 串是**零效果**的（sqlite 分支根本不读它）；
而 `gateway` 与桌面后端必须共用 sqlite 文件这件事，此前**没有任何文档写过**。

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
   ↪︎ 后一条是**当时的推论**，同日被实测推翻（3c-1 里已按实测改写），jobs 那条由 3c-2 落地。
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

## 〇、钉住的六个前提决策（① 于 2026-10-14 改判，⑤ 于 2026-10-16 新增，⑥ 于 2026-10-21 新增，其余 2026-10-13）

这六条不是待办项，是**已定的前提**。后面每一项的重要度都是相对它们算出来的；
决策若推翻，先改本节，再重排清单。

| 决策 | 选定 | 连带后果（不可回避） |
|---|---|---|
| **LLM key 归属** | ~~平台出 key~~ ⇒ **改判：用户自带 key（BYOK）**，界面给"添加模型"的配置入口（对齐 Trae 的形状）；平台代付（订阅模型）**降级为以后的一档**，不在本次上线射程内（2026-10-14 用户决定） | 反过来的那一半也跟着翻：key 就在用户本机 ⇒ 模型调用**不必经过运营方的服务器** ⇒ 网关从"功能前置"变成"未来订阅档的实现"；烧的是用户自己的钱 ⇒ **成本闸门从"生存问题"降回"卫生问题"**（但"按人记账/限流"随之失去商业理由，见 3d/3e）。新增的阻塞项换成了另一件事：**用户 key 的存放与不外泄**（日志 / 清单出参 / 作品备份 / 分发包都不得带上它） |
| **服务边界** | **本地作品 + 用户自己直连厂商**（~~+ 云端推理网关~~） | 正文 / 事件流 / 索引 / 版本快照只存用户本机；模型调用**连我们这一侧都不经过**了 ⇒ 隐私叙事变干净（"你的正文不经过我们的服务器"这句现在是真的），多租户仍是明确不做；但**作品备份从"锦上添花"变成"唯一防线"**这条**不变**——没有任何服务端会替用户兜住磁盘故障与误删 |
| **产品形态** | 桌面单机（Electron 拉起本地后端），**一进程 = 一用户 = 一部打开的作品** | [`ProjectContext`](../backend/app/services/project/project_context.py) 是进程单例（`:17-35` 单例 + 一份 `_current_project_path`），这是**既定约束而非缺陷**；内测者必须被告知 |
| **网关落在哪里**（v1.2 追加；**① 改判后本条只管"以后那一档"**） | **同一个 `backend/` 代码库、两种运行角色**（`AINOVEL_ROLE = desktop \| gateway`），不新开服务 | 判据不是偏好，是**事实源**：账本表（`deepseek_calls`）、`PLAN_PRICES`、订阅 schema、JWT 签发与验签、`LLMProvider` 接口与 8 个调用点**已经全在这个库里**。新开服务只有两种下场——把这些定义复制一份（= 第二个产地，定价与成本的漂移从此无人守），或跨进程回扣本库（= 多一条凭据链与一类半死状态）。当前内测规模用不上独立扩缩。**触发重估的条件**：网关需要自己的发布节奏 / 自己的伸缩曲线 / 路由白名单再也压不住 |
| **签名与发布机**（⑤ 2026-10-16 用户决定） | **不买 Apple 开发者证书、不公证**；Apple Silicon 发布机**暂不解决**，先保证**当前这台机器能正确打包** | 三条硬后果，都要当事实活着：① **没有自动更新**（官方要求签名）⇒ 每次修复靠作者**手动下载重装** ⇒ "重装绝不丢稿"从 L0-5 的一条待办**升级成发版机制的前提**（这条决策反过来把 L0-5 推到更前面）；② Gatekeeper 会拦下载来的包 ⇒ **"怎么把包装开"是产品的一部分**，必须写在你给作者的那句话里（右键打开 / 去隔离属性），不能藏在文档深处；③ 本机是 Intel ⇒ 今天**唯一实测能产的包是 x86_64**（v3.6 端到端实测：这台机器打出的包，本机 `open` 得起、包内后端应答 `/health` ok、退出无孤儿 ⇒ "当前机器能正确打包"成立）；本周运营的真实射程 = **你自己 + Intel 的用户**，给 Apple Silicon 投递**卡在发布机而不是卡在代码**——这条记为**已知射程边界**，不是待修 bug。交付形态随之定为 **zip 为主**（dmg 只是外壳更好看，两者被 Gatekeeper 拦的程度一样，而 zip 少一个会失败的构建步骤，且 zip 恰好是 Squirrel.Mac 要求的形态） |
| **盈利模式**（⑥ 2026-10-21 用户决定） | **卖「可核验性」，不卖产能**：收费点 = ①**工位**（离线许可解锁的功能集合：图谱 / 状态账本 / 模板全量 / 版本历史 / AI 味自查）+ ②**作品体检报告**（逐章人机来源占比、AI 参与的真实 diff 轨迹、伏笔回收缺口、文风漂移、结构节奏，**按份收**）。**不卖**字数额度、token、席位、结果分成 | 四条硬后果：① 档位解锁的是**功能开关**，所以 `L1-1` 的形状定了（`feature_allowed` 单点 + 一条"关档位即不可用"的测试），**配额闸门整条移出射程**；② 本地解锁必须**非对称离线许可**（Ed25519：私钥只在运营侧、公钥随包、绑 账号+设备+档位）——`HS256` 是对称的，"客户端能验签"="客户端能自签"，这条债因此**从安全债升级为收费前提**；③ 卖点的地基现在是**静默错误**（`L0-7` 索引永不刷新、`L1-9` 来源标签两侧不对账），不修好就上报告 = 重演 v4.7 撤掉的那批谎 ⇒ 两格升为**商业前置**；④ 报告必须在**作者本机**生成、由作者自愿出示 ⇒ "正文不经过我们的服务器"这句对外承诺在收费路径上不许被破坏（要它就得有可验证导出，而不是服务端汇聚）。**触发重估的条件**：渠道端把"人机分工留痕"变成签约硬要求（届时按份收可升为按作品收），或我们真的开始自担推理（决策① 改判回来） |

### 四条决策照出的三个重要度变化（① 改判后**已重排**，原文留在每条的"改判前"里）

· **自动更新**：~~从"方便"变成阻塞~~ ⇒ **重要度回落，但没有回到"方便"**。
改判前的理由是"网关协议一改，不能升级的老客户端全体失效"——那是服务端绑死客户端；
现在桌面直连厂商，**我们这边没有那个服务端协议了**，绑死关系解除。
仍然不能砍的原因换成了另外两条：厂商接口自己会变（别名、参数、错误形状），
以及"本地后端 + Electron"这套东西出 bug 时，用户不会手动重装——
静默更新仍是唯一现实的修复通道。**结论：L0-4 那一格从阻塞降为高优先，不再挡上线。**
· **成本闸门 / 限流**：~~从"最佳实践"变成**阻塞**~~ ⇒ **降回卫生问题**（BYOK 下烧的是用户自己的账户，
平台没有成本敞口）。但这条**不要读成"闸门不用做"**：限流、请求体上限、三个未授权入口
（L0-6 后三条）治的是"本机任意进程能驱动你的后端"，与钱从谁的账户出**无关**；
而 BYOK 新增了一件同族的新债——**用户 key 的外泄面**（日志 / 清单出参 / 作品备份 / 分发包），
它替代了原来"平台 key 绝不能进分发包"那条，位置一模一样、判据一模一样。
· **按人记账 / 配额**：改判前是"钱从谁的账户出，闸门就必须在谁手上"的必然配套；
BYOK 之后**失去商业理由**（3d 降级为"给用户看他自己烧了多少"的可选展示，3e 整项移出上线射程）。
连带一条更早的事实：全仓**没有按用户取 key 的分支**（只有一个全局 `DEEPSEEK_API_KEY`），
所以"按人"这套本来就还没长出来——现在要长的是**按配置取 key**，同一批代码的位置。
· **决策④（网关与本库同源）换来的新风险**：同库双角色最坏的失败不是"网关没做好"，
而是**网关角色不小心挂上了碰作品目录的那批路由**——L0-1 实测到发布进程挂着 116 条路径，
所以"角色 ⇒ 路由白名单"必须是**测试封住的白名单**，不能靠 review 时记住。
它同时是给的好处：账本、定价、订阅、鉴权这些事实源**不必有第二个产地**。

### 决策⑥照出的上线次序（0→6，不重排 L 档编号，排的是"收费语义成立之前必须先闭合的边"）

| 步 | 干什么 | 归在哪格 | 验收（一句话） |
|---|---|---|---|
| **0** | 装得上、不丢稿：zip 交付 + 把"怎么绕过 Gatekeeper"写在你给作者的那句话里 + 重装绝不丢稿 | `L0-4` / `L0-5` | 一台干净机器照页面说明 20 分钟跑起来；重装前后正文 + 顺序表 + 版本历史全在 |
| **1** | 修**卖点的地基**：章节写完索引必须跟上；来源标签两侧对账 | `L0-7` / `L1-9` | 写完一章该章真在索引里；把 extractor 签名改错会让测试红 |
| **2** | `feature_allowed(...)` 单点 + 每个解锁项一条"关档位即不可用" | `L1-1` | ✅ **v4.12 闭合**：判定点单点 + 66 挂点 + 24 测试（(a)(b) 同挂点）+ R 组 4 判据；"升级按钮不许出现"仍由 v4.7 那条判据继续钉着 |
| **3** | 离线许可换非对称（Ed25519；私钥只在运营侧、公钥随包、绑 账号+设备+档位；撤掉 `HS256` 那条自签通路） | `L0-6` 与 3c⑤ 同根 | ✅ **v4.13 闭合**：三条测试都有（验签失败 / 设备漂移 / 重装后同档放回即恢复），另加 S 组 3 判据 + 7 变异全杀；账号强绑定随第 4 步 |
| **4** | 第一档收钱：工位买断或年费（解锁功能集合，**不解锁额度**）；改档位同批改三份对外文本 | `L1-1` 后半 | 定价页能力表、条款第 6 节、政策日期一起走——一处没改就是重演 v4.7 撤掉的那类打脸 |
| **5** | 作品体检报告（可出示的凭证，按作品/按份收，在本机生成） | 新增一格（暂记 `L1-12`） | 报告里每一个数字都能指回产地（版本 diff、标签、账本、索引）；抽不到产地的那一项不许出现在报告里 |
| **6** | 触发式：token 经济（看板 + 硬上限 + 便宜模型路由），四条**一次给全** | `L0-6` 卫生项 + `L1-3` | 缺任一条就不上任何按量形态；它是留存卖点，不是收入项 |

次序里的因果只有一条：**0 决定后面所有判断准不准**（沿用 `L0-1` 那条），
而 **1 决定第 5 步是不是又在卖不存在的东西**——这条是新决策加进来的边。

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

**验证工具自己的十条规矩**（每条都是踩出来的，不是设计时想出来的）：
· **形状封条按 AST 认动作，不许文本扫**——文本扫第一条命中的永远是"讲道理的那句 docstring"
  （3c-1 的 `startswith("Bearer` 一次、3b 的 `MODEL_MAPPING` 一次，同一坑踩了两次）；
  ⚠️ **b2 又给出一个新变体**：没有 AST 可用时（读 TS/TSX 源码那种封条），光把注释剥掉、
  再拿"那个名字出现过"当命中，**照样挡不住三种改法**——把回调改名（`onStreamBreak` →
  `onStreamBreakDisabled`）、把守卫改成常量假（`if (false) void hydrate(...)`，文本里 `hydrate(` 还在）、
  把延迟改成 `0`。⇒ 文本封条必须钉**调用形状与守卫条件本身**（`if (streamGenRef.current === brokenGen) void hydrate(`、
  `onStreamBreak: () =>`、常量的**取值范围**），而不是钉名字；能落到数值/形状上的判据就别停在"存在性"。
· **行为等价的变异要用形状钉住，不许因为它杀不掉就放弃那条判据**——"今天自己看一眼 api_key
  给的是同一个答案"不等于这条判据不需要产地唯一（3a 的 `served_aliases`、3c-2 的"入队捕获"
  两次都是这种；能靠场景逼出差别的先靠场景，逼不出来才上形状）；
· **变异锚点匹配 0 处或 >1 处一律单列判失败**——锚点静默失效看着像"测试不严"，其实是变异
  根本没打上，这个假阳性会直接毁掉对整套封条的信任；
  ⚠️ **v3.3 给出这条规矩的反面**：多段改动组成的变异必须**串联**应用（每段都在上一段改完的文本上替换）。
  跑分器第一版每段都从原文重写后覆盖 ⇒ 只有最后一段落到盘上，于是"门禁挪到打包动作之后"这个变异
  **假存活**。存活与红是同一台秤的两端：锚点没打上会假红，改动没打上会**假存活**——后者更贵，
  因为它指示你去补一条本不需要的判据，把封条越拧越松。⇒ 报出 SURVIVED 之前先确认那处改动真的在文件里；
· **断言要落在状态被覆盖之前**——"泄漏只在中间态"那一类，终态断言永远看不见
  （3c-2 的 G39 第一次就是这么活下来的）；
· **新增任何落盘产物，第一条测试就得自带隔离夹具**——b1 的测试一度把真实的 `~/.novelai/`
  当工作目录写（留下一份空配置）。它**全程绿着**，却改了用户机器上的东西：这类坏最难归因，
  因为症状不在测试输出里，而在下一次真跑时"为什么我家目录多了个文件"里。夹具补上后
  用"全套跑完再看一次那个路径存不存在"复验，才算这条真的关掉。
· **归因之前先排除"我自己这侧的测量与环境"**（v3.5 一天内连撞三次，每次都差点把测量问题写成产品缺陷）：
  ① `$?` 接在管道后面拿到的是**最后一个命令**（`tail`）的码，不是被测程序的码；
  ② 大文件**还在写就读大小**会读到一个中间态（zip 先读到 122MB、跑完才是 193MB）⇒ 读数要落在写入完成之后；
  ③ 最贵的一次：`dmg` 打包报 `permission denied`，症状长得像"macOS 权限问题"或"electron-builder 的毛病"，
  我还为此实测排除了两条假设（手工挂载卷能写、无残留挂载）——**真因写在日志最后一行**：
  `TRAE Sandbox Error: hit restricted / Not allow operate files: /Volumes/…`，是**执行环境的沙箱**拦的。
  ⇒ 规矩：**跨进程/跨工具的失败，先把"观测工具本身"列进候选**，看完整 stderr（尤其是尾部），
  再决定去改代码还是去改环境；把环境限制当成产品缺陷去修，会造出一堆根本不该存在的改动。
· **"只读探测"必须先证明它真的只读**（v3.6，同一天第二次撞第八条）：我想确认"改 workspace 文件没弄坏
  安装"，于是跑了 `pnpm install --frozen-lockfile --offline`——**install 从来不是只读命令**：它决定重建
  整个链接树（日志里 `Packages: +1079`），再在离线拿不到某个 tarball 时**中途失败**，把 `node_modules`
  顶层链接清空，于是"验证改动"这一步自己把被测对象弄坏了（`pnpm run build` 随即报找不到 `axios`）。
  ⇒ 判据：**任何会写依赖树/写盘/改状态的动作，不作为探测手段**；要验证就 (a) 直接读文件与锁，
  (b) 在副本/worktree 里跑，(c) 明确接受"这一步可能改状态"并准备好回滚。
  顺带一条同源的：`open`/`&` 起的长进程会被短命令回收，"秒退 + 空日志"**不等于程序起不来**
  ——这次打包产物的后端就是这么被我误判了一次，换成长驻会话后它跑得好好的。
· **变异要先验它"打歪的确实是那一条判据"**（v3.8，动手前自查出来的）：第一版 harness 里
  "README 备份段退化成空话"那条变异只替换了**标题行**，而判据读的是整节内容 ⇒ 段里其余行还在，
  测试照样全绿。**若当时直接把"没红"报成"封条无牙"，下一步就会去改一条本来正确的封条**——
  这是第八条（先怀疑测量工具本身）在变异环节的 reproducing。⇒ 三条规矩：
  (a) 每条变异要写明它模拟哪一种**真实回归**，并优先做整段替换而不是只碰外壳；
  (b) 删除型变异（替换成空串）的"改动确实落盘"校验要**反过来**验 `old not in after`，
      因为 `"" in text` 恒真，照抄插入型的校验就等于没校验；
  (c) **落盘了不等于会被执行**（v3.9 又踩一次，形状不同）：把"重建顺手落盘"这条变异装在
      `_rebuild_manifest` 的 `return {...}` **之后**，文本改动确实写进了文件、`new in after`
      也过了，但那段代码永远跑不到 ⇒ 报出来的是**假存活**。⇒ 跑分器从此加一道机器判据：
      装上变异后用 AST 找"排在 `return`/`raise`/`break`/`continue` 之后的语句"，命中就判
      **变异未生效**（不计入存活，也不许拿它去补判据）；比较的是**新增**的死代码行数，
      且两个被测文件动手前的读数都是 `[]`（否则这条判据会把自己的封条全判成假）。
      ⚠️ 同一条变异列表里还有一条"最后一项 + 1"是**行为等价变异**（不是 bug）：读侧已经统一按版本号
      升序排序，`[-1]` 恒等于 `max(...)`，两种写法造不出任何可观测差别 ⇒ 它杀不掉**不说明封条无牙**，
      管着那条排序的是另一条变异（撤掉排序 ⇒ 红）。按老规矩（等价变异不许用来放弃判据），
      把这一条换成**真会出事**的方向：按数组长度算号——淘汰会留洞，`len + 1` 会让号退回去踩活着的快照。
  v3.8 那一格最终的 13 条里，同一条判据的三个方向（整节不见／只有空话／点名路径却不给做法）各杀一次，
   才敢说那条 README 封条读得懂自己在读什么。

---

## 二、L0 · 阻塞上线

顺序有**因果依赖**，不是按主观重要度排的（~~原文~~ ⇒ **v3.0 按 BYOK 重排**）：
`L0-1` 决定后面所有判断准不准；~~`L0-2` 与 `L0-3` 是同一个网关的两半~~
⇒ **BYOK 形态下这两项解耦了**：`L0-2` 的网关那半整体退到"以后那一档"（新次序见其 b1/b2 两格），
`L0-3` 不再被网关拖着，它剩下的真实欠账是**发布面**那几条（`/docs` 在发布包里 200、
一次性公布 116 条路径；`ENV:'dev'` 被桌面发布态带着走；登出不可吊销），与出网模型**无关**。
⇒ 于是**新的依赖边**是：`L0-2` 只剩 b1（后端换腿，含配置产地与外泄封条）与 b2（界面那一个输入框）
两格，**而且它们必须挨着交付**——按"作者能不能用上"排，中间不许插别的项。
`L0-5`（迁移链 + 备份）与 b1 抢的那一件事**已经定了**：b1 存**机器级 JSON 文件**、不进 sqlite
⇒ 不占 alembic 的位置，也不进作品备份的射程（三个候选的取舍与 UX 判据见 L0-2 的 b1）。
`L0-4` 让成果能到用户手里（自动更新降为高优先，理由见那边）；
`L0-6` ~~是"平台出 key"新增的债~~ ⇒ **换主体后条目几乎没少**（本机未授权入口那几条照旧）。
`L0-7` 不在因果链上——它是 `L0-1` 实测时**顺带炸出来的主链缺陷**，按"静默错误"这条判据进 L0。
`L0-8` 同形：它由作者一句"看不出改了什么"炸出来，读码实证的是**不可逆损失 + 静默错误**两条一起命中，
而它也不在因果链上（没有哪一项以它为前提，但第 6 条决策卖的那个"可核验性"以它为地基——
一份连"AI 改过什么"都答不出来的报告，与 v4.7 撤掉的那批同形）。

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

⛔ **v3.0 给这段换了读法**：当年它是**缺陷**（"平台出 key"的前提下，包里没有 key 的来源就是断链）；
BYOK 之后"包里没有 key"**是正确设计**——key 本来就该由用户在界面上填、存在他本机。
⇒ 这条实测发现因此从"要补的洞"变成"**新形态的前置条件已经天然满足**"：
`backend-manager.js` 不注入 key 这件事，在 BYOK 下不再是债。
**但它换出了一个同位置的新问题**：用户在界面填的 key 怎么进到那个由 Electron 拉起的后端进程里？
原路（环境变量注入）是**最不该走的**——`process.env` 会出现在崩溃报告、子进程列表与日志里。
⇒ 记进 L0-2 新次序 b1 的射程：**key 的传递走进程内的配置读取，不走环境变量**。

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

> ### ⛔ 本节的射程于 2026-10-14 改了（决策① → BYOK，v3.0）
>
> 本节下面那些 `☑` 的读法必须换：**它们记的是"这条链在代码里已经成立"，不再记"上线要走这条路"**。
> 改判后本节剩下的是**网关侧**那几格（第 1 格角色封条、第 2 格转发端点、3a 清单端点）——
> 它们是"以后那一档"的实现，本机不连它们，**不算双线**；
> 真正与 BYOK 冲突的是**桌面侧那条出网腿只认网关**这个形状（第 4 格断根换来的），它要反过来。
>
> **决策的尺子换了（用户指令，2026-10-14）**：以下每一格都按**"作者的上手难度与心智"**定形，
> 不按工程纯度定形。三条直接推论，它们各自否掉了一个我原本准备采用的形状：
>
> 1. **默认路径只有一个输入框：粘贴 key。** 网文作者不是 Trae 的用户——他不认识
>    `base_url`、不认识"模型别名"、不知道 `context_length` 是干什么的。所以
>    provider / `base_url` / 厂商模型 id / 静态事实**全部内置**，界面只问他要一件东西：DeepSeek 的 key。
>    "添加自定义模型"（自由填 base_url/模型 id）**降到高级区**，服务少数人，
>    同时是以后订阅档的接入位——它不该出现在第一屏。
> 2. **开发机和用户走同一个框。** 判据"绝不回落 `backend/.env` 里那个全局 `DEEPSEEK_API_KEY`"
>    因此不是洁癖而是**UX 件**：一回落，开发机测的就不是用户走的那条路，
>    于是会出现我上一轮真的写进 README 的那种东西——"要跑通模型调用请先起第二个进程、
>    再把认证口指回本机"。那套复杂度对用户不存在，但它骗过了我（详见 v2.1/v2.2 那两条被推翻的推论）。
>    **一份文档需要解释"为什么有两个进程"，就是路线错了的症状。**
> 3. **惊吓不许转嫁给作者。** BYOK 把账单从运营方挪到用户手上，界面就必须当场把代价说清：
>    配置时给"生成一章大约花多少钱"的**成本预告**（`MODEL_MAPPING` 里那组 `pricing` 在改判后
>    的去处，正是从"计费依据"变成"给用户看的预告"），失败时给**人话**而不是 401。
>
> **施工次序（按"每一格交付后作者能多走完一段路"排；取代原第 5/6 格与 3d/3e 的位置）**
>
> - [x] **b1 · 后端换腿（一格做完四件事，因为分开做会留下自相矛盾的中间态）**（2026-10-14 落地）：
>   ① **模型配置的产地** = 一份**机器级**配置文件（`USER_DATA_DIR/model_config.json`，`0600`），
>      存的是"**哪个 provider 用了哪把 key**"——按 provider 存而不是按别名存
>      （deepseek 的 flash/pro 本来就是同一把 key，让用户粘两次就有两个产地，
>      而第二次失败会被读成"我刚才那一下没生效"）。**不存 base_url/静态事实**（那些内置，
>      见上面第 1 条——让用户能改一份他看不懂的数据，比不给他改更糟）；
>      也不存"最近一次成败"——那一份的事实源是**真调用与验真的结果**，属于 b2，
>      在 b1 里先建一张没人写的表就是留一个永远为空的字段。
>      🔒 选型已定（不再待决），三条理由：与作品库**刻意不同命**，导出/备份作品不带 key；
>      **alembic 链本轮实测已不可信**（`alembic_version` 为空、29 个迁移源码被 `9c14225e6` 删了，
>      见 L0-5）⇒ 存进 sqlite 等于让 b1 顺带替 L0-5 还债；
>      Keychain 在 UX 上**也有代价**（首次访问的系统弹窗会让作者以为程序坏了 + 一次 L0-1 式的
>      打包态实测），不是纯收益项。代价"换机器要重填一次"落在我们这一侧写成一句人话即可。
>   ② **`resolve_wire_config` 的 desktop 分支**改读这份配置，缺 key 就抛、**点名叫它**，
>      并且**绝不回落全局 `DEEPSEEK_API_KEY`**（它降级成"网关角色自己的上游配置"，桌面角色一律不读）。
>   ③ **撤桌面侧那条网关腿**：`AINOVEL_GATEWAY_URL`、`desktop_provider_base_url` 的桌面用法、
>      3b 后端 `model_inventory.py` 的代问/缓存/节流，一并**直接删、不留开关**（"不做兼容"）。
>      ⚠️ 它与 ①② 必须同批：分批就有一段"两条腿并存"或"一条都没有"的中间态。
>   ④ **外泄面封条**：key 不进日志、不进任何接口出参、不进作品导出与备份、不进分发包、
>      不进版本库。**形状封条 + 变异验证**（第 1 格那条白名单封条的理由在这里一字不差地复用）。
>      ⚠️ 它必须在 b1 而不是单独一格：**key 能被存下来的那一刻起，"不外泄"就得已经封住**，
>      留一周空窗就是在留一批会泄露用户凭据的中间版本。
>   ➳ 顺带兑现一条原待决项（d20）：BYOK 下"清单"就是本机这份配置，两个产地的问题不再是
>      "清单 vs 网关"，而是"**用户配的 key vs `.env` 里那个全局 key**"——② 断的就是后者。
> - [x] **b2 · 界面：一个输入框，作者第一次打开就能走完**（2026-10-15 落地，见下面实测块）
>   ① 没配 key 时不是灰掉下拉，而是给一条**上手引导**（去哪拿、大约多少钱、粘贴进来），
>      一分钟内能走完；② 粘贴后**立刻验真**（一次最小代价的真请求），
>      别等作者写完一段 prompt 点生成才发现 key 错——这是 BYOK 最容易砸口碑的一下；
>   ③ 错误**分档说人话**：`key 被拒（可能复制时漏了字符）` / `余额不足` / `被限流，等一会再试` /
>      `这个模型名 DeepSeek 不认识`，合成一句"配置有误"会让人去查错的地方
>      （同 3b 那句"缺地址与缺凭据必须分开报"，判据一字未变，只是主体从我们自己换成用户）；
>   ④ **成本预告** + 生成完给一句"这一轮大约花了多少"；
>   ⑤ 清单的形状**不动**：3b 那套 `pickerFor` / `canSend` / notice 全留，喂它的数据从"网关的应答"
>      换成"本机配置 + 每个别名最近一次成败"；`no_gateway_url` / `no_credential` 两档换成
>      `no_model_key` / `key_rejected`，而 `fresh / stale / unavailable` 的**分级判据仍只住一处**
>      （这条是 3b 攒下的，不因改判作废；但"多久算旧"在 BYOK 下要重新问一句：
>      配置是本机的，不存在"对面改了"这回事 ⇒ 旧化的语义只剩"最近一次调用失败"，别把 24 小时窗口当遗产硬留）。
>   ⚠️ 与第 6 格那一半（一轮跑到中途断流界面怎么说）**同批定形**，别分两次猜。
>
> 🔬 **b2 的实测记录（2026-10-15，另起 uvicorn 进程 + 隔离 `USER_DATA_DIR`，全程只印掩码）**：
> · 三处入口都到位，而**第三处是本轮补出来的**：`UserMenu`（要登录后可见）、`ChatPanel`
>   （**只在有作品时挂载**）、`EmptyEditor`（作者**第一次打开应用**那一屏）。子代理交付的前两处
>   对目标人群不成立——"新作者 5 分钟内能用"这句话，缺第三处就是假的。
>   判据与措辞仍只有一份：两处都走同一个 `useModelInventory` + `needsModelKeySetup` + `pickerFor` 的 notice。
> · 没配 key：`GET /api/model-config` 给**一张**卡片（`offers_setup` 门把 openai 挡在第一屏之外），
>   `cost_preview = {known: true, 3000 字 ≈ ¥0.006, scope: 只按输出估}`；`config_path` 指隔离目录。
> · **粘一把假 key**：HTTP 200、`saved: true`、`verified: false`、`reason: key_rejected`，
>   那句人话点名"漏字符 / 已停用"，`detail` 是厂商原文带 request_id；紧接着 GET 答
>   `configured: true / masked: sk-…0000` ⇒ **验真失败也保留那把 key**（不丢掉他的粘贴）。
> · `POST /model-config/verify` 的请求体**只有 provider**，重验的是盘上那把（同一句 key_rejected）。
> · **粘真 key：撞上了本轮新加的那一档**——25 秒内厂商没回话 ⇒
>   `saved: true / verified: false / reason: timeout`，那句说的是"厂商慢，配置不用动，稍后再验一次"，
>   而**不是**"配置有误"。这一档不是推论加出来的：b1 那天同样的 prompt 几秒就回（正文 `好`），
>   今天连着几次挂到 90 秒以上——**验真不自带上限，界面上就是一句 axios 的英文 + 作者重粘一次**。
>   夹缝的形状：厂商侧那条腿的超时下限是 120 秒（`DeepSeekProvider`），渲染进程 30 秒就掐
>   （`api/client.ts`），所以上限必须由验真自己钉（`VERIFY_TIMEOUT_SECONDS = 25`，有测试钉住它 < 30）。
> · 真 key 存下之后清单**当场**变 `ready` + 三个别名 + `default=deepseek-v4-flash`（不必重启，b1 那条继续成立）；
> · 未知 provider 与"内置但没开放设置"的那家：都 400，且那两句是写给人的
>   （`这个应用目前只支持在设置页里给出的那几家的 key。`——上一版这里印的是 Python 的 repr 列表）；
>   空 key 与只有空格的 key：400，那句点名"复制或粘贴时没带上内容"并告诉他点「清除」；
> · `DELETE` 幂等：连着两次都 200，之后清单回 `no_model_key`；
> · **外泄面**：四个口的出参合计** 0 次**出现真 key 原文；落盘文件权限 `0600`；
>   服务器整份日志 grep key 尾串命中 **0 次**。审计那条链**今天仍是死的**（`request.state.user` 零赋值点），
>   所以脱敏测试是**把链接通了再测**的（monkeypatch `_get_user_id` + 捕获 `log_action`），
>   再加一条 AST 封条：写进 `details["body"] / ["response"]` 的值必须由那两个脱敏函数包过。
>
> 🧪 测试与变异读数：后端 **1504 passed**（b1 基线 1458，本格 +46：`test_model_key_setup.py` 44 条
> + 外泄封条追加 2 个模块），前端 `test:lib` **137 passed**、`tsc --noEmit` 干净、`npm run build` 通过，
> eslint 对改动文件只剩一条**改动前既有**的 warning（`useChatStream.ts` 里 `context: Record<string, any>`）。
> 变异五个脚本共 **40 次改法**（`/tmp/mutate_b2.py` 15 + `mutate_b2b.py` 3 + `mutate_b2c.py` 11 +
> `mutate_b2d.py` 7 + `mutate_b2e.py` 4），最终全杀，但**有 5 次是先活后杀**，每一笔都是同一类错：
> · `_is_model_unknown` 去掉"model 与 does not exist 同现"—— **没有任何测试走过这条判据**
>   （它是上一轮"被前端测试抓到"之后改的代码，改完只在文档里记了一笔，测试没补）；
> · `costPreviewLine` 不再按 `approx_cost_rmb === null` 分岔—— 只测了 `known:false` 那一半，
>   `known:true 但金额是 null`（契约破了）那一半没人管；
> · 断流的三条封条**第一版太宽**：`/onStreamBreak/` 把回调改名成 `onStreamBreakDisabled` 也算命中；
>   `/onStreamBreak…hydrate(/` 把守卫改成 `if (false)` 也算命中；延迟改成 `0` 毫秒没人管。
>   ⇒ 改强之后钉的是**形状本身**（`if (streamGenRef.current === brokenGen) void hydrate(`、
>   `onStreamBreak: () =>`、以及那个常量的取值范围 0 < ms ≤ 2000）。
> ⇒ 补了 5 条判据测试（模型档同现、null 金额、档名跨仓对账、验真上限 < 30 秒、
> 本机缺 key 不许借"厂商不认识模型"那一档）+ 3 条断流封条。
> **同一类错第四次出现**（"我以为判据有测试"与"判据有测试"之间的距离，只有变异验证量得出来），
> 而本轮多出一个新变体：**封条钉"附近出现过"不等于钉住了那个动作**——改名、把守卫换成常量假，
> 都能穿过只认存在性的正则。写封条时要钉到**调用形状与守卫条件**，不是钉到名字。
>
> 📌 本格另推翻了一条**自己刚写下的判据**：前端第一版把 axios 的 `timeout of 30000ms exceeded`
> 当"至少说清了是没连上"的人话**保留**上屏，还配了测试。按这一轮的尺子（作者的上手难度）这是错的：
> 那一刻 key 其实已经存下了，一句英文会让他以为整步失败、于是再粘一次。
> ⇒ `apiFailureText` 改成**axios 那三句英文一律不上屏**，只留我们自己那句中文兜底；
> 测试连同注释一起改，并记下原判据与被推翻的理由（改判要留痕，否则下一轮会当新想法再翻回来）。
>
> ☑ **第 6 格那一半（一轮跑到中途断流界面怎么说）与 b2 同批定形并落地**：
> 判据 `isUnsentFailure`（一帧都没收到才算没送出去）原本只有正面那一半有话，反面（收到过帧之后断了）
> 走的是 `onError` 里那句原始 `error.message`。现在两档各说一句：`streamBreakNotice()` 明说
> "改过的稿子在盘上、那段没说完的回答没留下（它从未进事件流）、这一句没退回输入框所以别照着重发"；
> 并且断流那条分支会**隔 600ms 复核一次投影**——后端在"有人打开这条事件流"时才把未闭合的轮补成
> `turn/end(interrupted)`，不主动去打开它，屏幕上那一轮就永远没有终态、也没有那张"查看改动 / 撤回"卡。
> 读源码核对的现状（只读调研，未改）：硬取消**不写** `assistant/message`，所以那半段回答确实不在事实源里
> ——那句文案因此不许写成"回答已保存"。
>
> 🔬 **b1 的实测记录（2026-10-14，隔离 `USER_DATA_DIR` + 开发机那把真 key，全程不回显 key 原文）**：
> 读数不是从测试里抄的，是另起进程真跑了一遍：
> · 出网点解析出的 `base_url = https://api.deepseek.com/v1` ⇒ **桌面直连厂商**，那条网关腿确实断了；
> · 把 `settings.DEEPSEEK_API_KEY` 与 `MODEL_MAPPING` 里那条值**当场清空**，仍解析出同一把 key
>   ⇒ 唯一的产地是 `model_config.json`，**没有回落腿**（变异 B1-01 是它的代码级对照）；
> · 另有一个进程**没设** `USER_DATA_DIR`，它读的是 `~/.novelai/model_config.json`（那里没有 key），
>   于是抛 `MissingModelKey` 并点名真实路径——**明明 `.env` 里有 key 也没去拿**，这一条最直白；
> · 真发一次补全：正文 `好`，`prompt 35 / completion 74`；
> · **后端进程已经起着、配置文件还不存在**的情况下现场写出 key：
>   清单从 `unconfigured / no_model_key` 立刻变 `ready` + 三个别名 + `default` ⇒ **改完不用重启**；
> · 把那份文件改成坏 JSON：清单答 `unconfigured / config_unreadable`——与"还没配"**两句不同的话**，
>   否则作者会去重做已经做过的那一步；
> · 服务器整份日志里 grep key 的尾串命中 **0 次**，清单出参里 `real_key in body` 为 **False**。
> 测试侧：后端 **1458 passed**（基线 1426，随退役链删掉 35 条旧用例 + 新增 71 条），
> 前端 `test:lib` **97 passed**、`tsc --noEmit` 干净；变异 `/tmp/mutate_b1.py` **22/22 全杀、锚点问题 0**。
> ⚠️ 过程里抓到一条与本格无关但形状相同的漏：**测试曾把真实的 `~/.novelai/` 当工作目录写**
> （留下一份 `{"providers": {}}` 的空文件，无 key）。加了一条 autouse 夹具把每条测试的
> `USER_DATA_DIR` 指向自己的 tmp 之后，全套 1458 条跑完真实目录不再被碰（实测复核过）。
> ⇒ 记一条通用规矩：**任何新增的落盘产物，第一条测试就必须带隔离夹具**，
> 而不是等它写进用户主目录之后再事后清理——"测试绿着但改了用户机器上的东西"是最难归因的一类坏。
> ☑ **b1 交付后作者仍然用不了**那条已由 b2 关掉：`set_api_key / clear_api_key / mask` 现在有生产读者
>   （`api/endpoints/model_config.py` 三个口 + 界面那一个输入框），那份配置不再需要手写。
>   ⇒ "**b2 未完之前不要发布任何包**"这条禁令随 b2 落地解除；但 L0-1 的打包实测与 L0-4 的交付通道
>   仍未做，**能发布 ≠ 该发布**，那两格才是放包的闸门。
> ☑ **两份 README 已按 BYOK 重写**（一个进程 + 界面里粘贴 key + 两句原因的分野）；
>   上一轮写进去的那句"这份文件目前**只能手写**"随 b2 落地成了假话，两份都已改成"界面上粘就行，
>   手写也生效但不必"。
>   `AINOVEL_GATEWAY_URL` 与 `AINOVEL_GATEWAY_INVENTORY_STALE_HOURS` 这两个旋钮已从代码与示例里删除，
>   留一条提醒：以后订阅档若要"桌面递用户凭据"，**3c 那条通路（contextvar + 中间件 + 后台快照 +
>   `desktop_provider_base_url`）在本格是整条删除的，要重建而不是翻开关**——按"不留兼容腿"的规矩，
>   留着一条没人走的通路只会让下一次改判更难看清谁还依赖它。
>
> **b1+b2 交付后，"新装作者 5 分钟内能用"这条从推论变成了可执行的检查点**（2026-10-15 两格都落地）
> ——这是本轮换尺子带来的最大形状变化：原 b1–b5 那五格里，前四格做完用户**还用不了**
> （配置得手工编辑文件）。按上手难度排，后端换腿与界面必须挨着交付，中间不许插别的项。
> ☐ **但"5 分钟"这句话本身仍未对着真人验过**：本轮测的是接口与形状（三处入口都在、粘完不用重启、
> 失败也说人话），**没有**找一个没配过 API key 的作者走一遍。它属 L0-1/L0-4 那一格的实测，
> 不许由 b1/b2 的两个 ☑ 顶替。
>
> **一句话账**：净工作量 ≈ **两格**（b1 后端换腿含封条、b2 界面），
> 弃掉的是 3b 后端 + 3c 那约 1.5 格，**省下的是 3d/3e/第 5 格 + L0-6 配额那一大块**。
> 转向的时机之所以还便宜：省下的那几项**一项都还没开工**，且 17 条提交全在本地未推送（实测
> `git log @{u}..HEAD` 的条数，改判这一刻的数），没有任何外部消费者依赖"桌面问网关"这份契约。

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
  ↪︎ **已兑（2026-10-14，v2.1）**：本地双进程步骤实测跑通之后，两份 README 的 Quick Start 已重写
  （网关按 `production` 起、桌面后端配 `AINOVEL_GATEWAY_URL`、本机注册口签 token、
  用 `GET /api/models` 一条命令验链路）。"照着做跑不通"这个顾虑被实测取消了——
  判据见 3c-1 的 ☐(b)：那两条前提都被证伪。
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
      ⚠️ [`services/model_inventory.py`](../backend/app/services/model_inventory.py) 的 `availability_for`（该产地文件现已不在仓里，这一行是当时那次施工的读数，不改写）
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
    🔬 读数：后端 ⚠️ [`tests/test_desktop_inventory.py`](../backend/tests/test_desktop_inventory.py) 21 条（该测试文件现已不在仓里，这里留的是当时的读数）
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
    ✅ **v4.13 就"收费通路"这半闭合**：离线许可另起 Ed25519 通路（`app/core/license.py`），
    判据 S2 机器拦"许可通路借对称钥匙"（import jose / 读 SECRET_KEY / 值 "HS256" 当场红）。
    **登录 JWT 仍是 HS256 本地自签自验**——那条通路的安全债（默认值即生产密钥、`sub` 可伪造）
    还欠着：默认值那格在 `L0-6` 卫生项清单里，`sub` 可伪造在桌面单机形态下不构成对外谎
    （没有可冒充的多租户），它升档的时机是第 4 步把"账号"接强之后。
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
      ⚠️ [`middlewares/auth_middleware.py`](../backend/app/middlewares/auth_middleware.py)（原先是个**空文件**；该文件现已不在仓里，这一行留的是当时的读数）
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
      (b) ↪︎ **已由实测关掉（同日，v2.1）**：~~开发机依然跑不通真模型调用~~。
          原判断的两条前提**都被证伪了**：
          ① "本机起不来网关进程"——起不来的是 `gateway + ENV=development`，而 `gateway + production`
             在本机回环端口跑得好好的（4 条路径、入站闸真挡）；
          ② "没有能在本机签发给本地用户的形态"——**形态一直就有**：桌面后端自己的
             `/api/auth/register|login` 就签发给 `users` 表里的人，而网关与它同库同 `SECRET_KEY`
             （决策④），于是"解签 + 查得到这个人"两件事同时成立。
          实测过的完整链（一台机器、两个进程、隔离的 `USER_DATA_DIR`）：
          注册拿到 token → 桌面后端 `GET /api/models` 答 `fresh` + 6 项 →
          出网点解析出的 `base_url = http://127.0.0.1:18889/api/inference` 且
          `api_key` 就是那个用户 token（不是厂商 key）→ `get_llm_provider().chat()` 经网关
          真发一次，回 `"好"`，usage 9/1。**"开发机跑不通"从这一句起不再是事实**。
          可照做的步骤已经写进 [`README.md`](../README.md) 与 [`README_CN.md`](../README_CN.md)
          （第 3 格挂着的那条"同批要改的文档"一并兑了：原文教的是"填 `DEEPSEEK_API_KEY` 就能跑"，
          断根之后那只是网关侧的配置）。
          ☐→✅ 那条"仍然不通的只剩前端走云端登录的 token"当天就被补上了**开发形态的走法**（实测）：
              `frontend-electron/.env` 把 `VITE_AUTH_API_BASE_URL` 与 `VITE_WEB_BASE_URL` 都指到
              本机后端，登录窗里走"浏览器授权"——设备授权那三个口（`/api/auth/device`、
              `/device/authorize`、`/device/token`）本机全挂着，`GET /device` 实测 200，
              走完拿到的就是本机网关认得的 token（清单 `fresh` + 真发一次补全 200）。
              ⇒ 生产形态不因此改变：云端登录与云端网关共用一套签发，"云端 token 打不开本机网关"
              是两个形态该分开的证据，不是 bug。L0-3 真正还欠的是**关掉本机那句"存在即信任"**。
          ➕ 顺带抓到一处"读了没人配"：错误信息让你配 `AINOVEL_GATEWAY_URL`，而
              [`backend/.env.example`](../backend/.env.example) 里**根本没有这个键**
              （`AINOVEL_ROLE` 也没有）——照着示例文件走的人拿不到任何一个旋钮名。已补齐三条
              网关旋钮，并按"哪个角色读它"写清注释（`DEEPSEEK_*` 只对 gateway 生效这条尤其容易误会）。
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
      🔬 读数：新增 ⚠️ [`tests/test_background_credential.py`](../backend/tests/test_background_credential.py) 14 条（该测试文件现已不在仓里，只在 `__pycache__` 里留着 `.pyc`；这一行留的是当时的读数），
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
  - [ ] ~~**3d · 账本落地**~~ ➳ **v3.0 降级，不再是 3c 的后续件**：`DeepSeekCall` 补列 + 进 alembic
    这件事原来的存在理由是"平台替用户付钱，所以要知道谁烧了多少"。BYOK 之后**这个理由没了**
    （钱从用户自己的账户出，账不在我们手上）。剩下的唯一价值是**给作者看他自己烧了多少**——
    那是一件有用的事，但它是"用量展示"而不是"计费依据"，**不该再阻塞任何东西**。
    ⚠️ 有一条**不受改判影响**的技术债留在原地：`deepseek_calls` 表的迁移源码**已被 commit `9c14225e6`
    删掉**（盘上那张表是 `create_all` 建的，`alembic_version` 至今为空——实测记在 L0-5），
    那是 L0-5 迁移链的活，无论谁出 key 都欠着。
  - [ ] ~~**3e · 配额闸门**~~ ➳ **v3.0 移出上线射程**（平台没有成本敞口 ⇒ 没有要闸的东西）。
    如果以后那档"订阅模型"回来，这一格连同数值决策一起回来——**它当时欠的数字仍然欠着**，
    不要以为改判把它解决了。（与 3d 不同：3d 有残留价值，3e 是整项悬空。）
- [x] **第 4 格 · 本地侧断根**（2026-10-13 落地，比第 3 格先做——用户指令"避免双线开发、不做兼容"）：
  ⛔ **v3.0：这条 ☑ 的"方向"被改判反过来了，但它的"形状"原样值钱。**
  当时断的是"桌面端不许直连厂商"；BYOK 之后桌面端**就是**要直连厂商（带着用户自己配的 key）。
  ⇒ **不要把它读成"那这格白做了"**：这格真正立住的是**一个角色只有一条路、绝不静默回落第二条路**
  这条不变式（以及"缺哪个点哪个"的分开的报错）。BYOK 形态下它换个方向重新成立：
  desktop 只认"用户配的模型配置"这一条腿，**绝不回落到 `backend/.env` 那个全局 key**——
  回落一次就有两个产地，而开发机上恰好有这个 key，于是这台机器永远看不出自己在退。
  那句原话连同它针对的对象一起留在下面，作为改判的对照。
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
  ⛔ **v3.0 拆成两半**：**token 定价**那一半随网关那一档一起悬空（不再有按量卖的东西，`MODEL_MAPPING`
  里那组 `pricing` 暂时只是"给用户算他自己花了多少"的展示系数）；
  但**"`amount` 不接受客户端提交"与出网模型无关**——只要还卖订阅（软件本身的订阅也卖），
  这条支付安全就仍然欠着，**不许因为改判把它一起划掉**。
- [ ] **第 6 格 · 断网行为定案**：本地作品 + 云端推理 ⇒ 断网就是不能写作。
  实测已证实打包产物本来就"不能写作"（`500 …API Key 未配置`），所以这一格要做的不是补救，
  是**把这句话写到界面上**：明确告诉作者"现在离线，模型不可用，本地稿子照常能写能看"。
  **不许留成静默降级**
  ↩︎ 记（3b，2026-10-14）：**这一格做完了一半**，而且是先要做的那一半——
  "哪个模型还能用"不可信时那一行话已经上了界面（`lib/modelCatalog.ts` 的 `notice` 按五档原因
  各说各的话，发送前还会把它顶出来一次，而不是发一个必然失败的请求）。
  ☐ 剩下的是**"发出去之后"那一半**：一轮跑到中途断流，作者现在看到的是转圈还是错误条、
  有没有"这一轮的稿子还在不在"，那与 3c-2 那条"后台正在补齐"的假话是同一族，仍未做。
  ↪︎ **2026-10-15 随 b2 关掉**（同批定形，见上面 b2 那一块最后那条 ☑）：断流那一半现在有自己的一句话
  （`streamBreakNotice()`：改过的稿子在盘上、没说完的回答没留下、这句没退回输入框所以别照着重发），
  并且断流之后会主动复核一次投影——不复核，那一轮永远停在"没有终态"的样子（转圈 + 没有改动卡）。
  ⚠️ 这一半的**读数是读码 + 只读调研得到的，没有跑过一整轮真对话再掐断**：那需要先能让厂商稳定回话
  （本轮连验真都 25 秒不回），属 L0-1 打包实测那一格一起做。
  ⛔ **v3.0：这一格不但没作废，重要度还升了。** 原来作者的失败有一大半被网关隔在对面（401/429/余额
  都是网关的事，界面只需要说"平台那边不行"）；BYOK 之后**厂商的错误直接落到界面上**——
  key 失效、余额为零、被限流、模型名写错，全是要当场翻译成人话的东西，而且翻译错了就是"用户以为
  是我们坏了"。⇒ 它与新次序里的 b2（验真 + 错误分档）是**同一条判据的两个时刻**（配置时 / 跑到一半时），
  做 b2 时一并把"发出去之后"那一半的形状定下来，别分两次猜。

**验收**：
- ☐ 一次真实会话在"打包产物 + 网关"下跑通；网关侧查得到"人、量、钱"三件事（第 3、4 格）
- ☑ **第 4 格（源码侧已断根）**：厂商凭据在**可达路径内只有一个读者**——`resolve_wire_config`
  所在的 `llm_config.py`，而 desktop 分支永不返回它（变异 G1/G12 各杀一次）。
  这条从"grep 分发包"升级成了封条（`test_app_roles.py::test_only_the_role_resolver_ever_touches_vendor_credentials`）：
  grep 一次性验的是当天的包，封条验的是此后每一个 commit。
  ☐ **剩下的那一半**：对**实际构建产物**再跑一次同样的 grep——产物归产物管。
  ⛔ **v3.3 改的是落点，不是这条**：原文写的"L0-4 的 CI 里"不存在（远端只有 gitee，
  workflow 加了没东西执行）⇒ 这一半应当挂在 `scripts/build-electron.sh` 的**产物目录**上
  （打包完成后 grep `Electron.app/Contents/Resources`），门禁已经接上，缺的就是这一段。
- ☑ **封条 A**：桌面端配上网关之后，解析出的 `api_key` **必须是用户凭据**，
  即便同一份配置里就躺着厂商 key（`resolve_wire_config` 的分支只此一处，构造期就断言）。
  变异 G1「偷偷改用厂商 key」被杀 ⇒ 决策①没有后门。
- ☑ **封条 B**：`gateway` 角色的路由面是**白名单**，测试把"实际挂载的集合"与"认领表展开的集合"
  对拍（两边都算红），另用一张合成认领表证明"非空时也成立"——L0-1 实测到发布包暴露 116 条路径，
  这条封条是防它第二次发生的便宜办法。反向也封：桌面端不许挂出自己的转发入口。
- ☑ 超长错误经网关后仍能被 `looks_like_context_overflow` / `context_overflow_error` 判出
  （状态码与正文逐字不变）；**流式与非流式两条分支各测一次**——它们各自决定一次状态码，
  只测一条时另一条可以随便吞（变异 G7 第一次就是这样活下来的，教训记在第 2 格那一段）。

### L0-3 ☐ 真实鉴权（~~网关的另一半~~ ⇒ v3.0：网关解耦后剩下的真实欠账）

**现状**：桌面形态下鉴权被整体短路，共享形态下覆盖面是空的。

⛔ **v3.0 换了挂靠对象**：本节原来挂在"网关的另一半"上（桌面递上来的凭据要被真验），BYOK 之后
**那条绑定消失了**（没有"递凭据给出网点"这件事 ⇒ 3c 那条通路不再需要真验签来收尾）。
**但不要读成"鉴权不用做了"**——剩下这几条与出网模型无关，且都是发布包的真实暴露面：
`/docs` 在发布态 200 并一次公布 116 条路径、`ENV:'dev'` 被 `backend-manager.js` 硬编码带进发布包、
登出不可吊销、以及那批 `current_user` 是死变量的端点（"本机单用户"这条约定必须写明）。
其中**"存在即信任"那句短路现在有了第二个理由**：它抹平的是桌面侧的身份，
而 BYOK 下"谁能用哪份 key"恰恰是**桌面侧**的事实 ⇒ 若以后要做多账号/多配置，短路挡路。

- [ ] 关掉"存在即信任"总闸：[`deps.py:112-113`](../backend/app/api/deps.py)
  `if ENV == "development": return ensure_local_user(db)`，而桌面端两处硬编码 `ENV: 'dev'`
  （`backend-manager.js:60,80`，注释原话"本地模式（宽松鉴权）"）。
  要的是**一条能验云端签发 token 的真实路径**，而不是靠 `ENV` 字符串猜
  ⚠️ **这句短路的作用域要说准（本轮实测过，别扩大它）**：它只抹平**跑它的那个进程**。
  Electron 硬编码 `ENV:'dev'`，所以**桌面后端**里所有请求都落回 `ensure_local_user(db)`
  那个**镜像用户**（`LOCAL_USER_EMAIL = "local@local.dev"`，`deps.py:25`，首次请求时惰性建行）：
  实测 alice / bob 两个 token 打桌面侧 `/api/auth/me` 都答 `id=1`，垃圾 token 也 `200`。
  而**网关进程按文档必须以 `production` 起**（`gateway + development` 是拒起的组合），
  它走的是真验签：同一个 alice / bob 的 token，转发日志里分别记 `user=2`、`user=3`，垃圾 token `401`。
  ⇒ 受这条短路牵制的只有"**挂在桌面后端 `current_user.id` 上的按人逻辑**"——就是下面第 4 条那批死变量；
  **3d 记账 / 3e 配额住在网关侧，本地双进程测得出来**，不必等这一条关掉才验收。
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
  ⚠️ **这一格的范围会随写路增长，不会自己收窄**（2026-11-03 现跑）：画布那一刀在 `outline.py`
  同族里**又加了一条** `POST /api/outline/entry`（同样 `current_user` 死变量、同样挂
  `require_feature("大纲管理与模板导入")`）⇒ 收口那天要数的路由比这张清单上次记的**多一条**，
  别按本文的条数当分母
- [ ] 登出即失效：access token 60 分钟内不可吊销（payload 无 `jti`，`security.py:40-45`）；
  `wechat_login.py:351-357` 的 `/status/{state}` 判据含 `"used"` 却**每次都新签一对 token**，
  5 分钟窗口内可反复领取，且没有"轮询者 == 发起者"绑定——对照设备授权那条链的一次性实现
  （`auth.py:235-236` 命中 `used` 直接 410）改齐

**验收**：一条测试证明"过期 / 登出的凭据打网关必失败"；`/status` 二次领取必失败。

### L0-4 ◐ 交付通道：图标 → 签名/公证 → 自动更新 → CI 门禁 → 依赖可复现

按**可完成顺序**排（图标最便宜，先做能立刻看到产物变化）。
**v3.6 进度**：图标 ☑（占位图待真品牌）、门禁 ☑（第一格，且**改成跑打包脚本的同一条前端命令**）、
依赖可复现 ☑（第二格）、`.gitignore` 吃源资产 ☑（第三格）、打包态实测 ☑（第四格）。
**v4.1–v4.5 交付面**：官网下载承诺 ☑（撤链接）、官网构建进门禁 + 源码被吃 ☑（v4.1）、
 成交金额只有一个产地 ☑（v4.2，同时闭合 L1-2）、AboutPage 虚构团队 ☑（v4.2）、
 幂等从来没有生效过 ☑（v4.3，闭合 L1-4）、**隐私政策/用户协议真写 + 备案号只有一个产地 +
 `/contact` 三处入口撤净 ☑（v4.4，门禁长出第十步）**、**假找回密码表单 + `/auth/oauth/*` 死通路 ☑（v4.5）**。
⇒ **v4.2 扫出的那一整条对外承诺（五项）今天全部闭合**；v4.5 撞出两条新的（LangSmith 本机处于开启态、
 api 层 9 个零读者 export），登记在本格末尾。
**本机（Intel/x64）端到端已跑通**：打包 ⇒ 产物 ⇒ `.app` 起得来 ⇒ 包内后端应答 `/health`。
⚠️ **这句话的射程到"这台机器"为止**（v6.1 补）：作者问「没有 Windows 电脑能不能打 Windows 包」⇒ **打不出可用的**，
而"本机端到端跑通"从来不含别的平台。这一格今天长出的是**拦得住假成功的那一步**（门禁第十一步 + U 组 10 条判据），
不是 Windows 交付本身。见文首 v6.1 段与下面"发布机必须是目标平台那一台机器"那一条。
剩下的格都因决策⑤改了形状：**发布通道（产物名/目录/版本要有产地）☑（v4.10，见下文那一格）**、
**依赖格（每个直接依赖声明要有读者）☑（v4.11，19 条声明撤掉、site-packages 630M→324M，见文首段）**、
**dmg 已从通道撤出**——经本沙箱它从未跑通过一次（原文在上），要加回来须由用户在终端放开
`/Volumes` 跑一次 `bash scripts/build-electron.sh` 验证；
**签名/自动更新按"不做"处理**（"怎么把未签名包装开"那句**等有真包可交时**写到位——页面今天没有产物链接，先写就是替不存在的通路背书）。
~~外加 v4.2 刚扫出的那一整条 ☐（假找回密码表单、读不到的隐私政策/用户协议、`/contact` 断链、`/auth/oauth/*`）~~
⇒ **v4.4 + v4.5 把这一整条五项全部闭合**（明细见本格末尾"官网剩余对外承诺"）。

#### 2026-10-13 进展：图标管线已就位（真实品牌图是可选项）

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
  进版本库的交付物是 `resources/icon.png` / `icon.icns` / `icon.ico` 三个
  （⚠️ 2026-11-23 改口：原文只写 icns/ico 两个，而 `package.json` 的 linux 段一直引用 `icon.png`）；
  预览图落 `resources/previews/` 并加进 `frontend-electron/.gitignore`——**可再生成的东西不该占版本库的位置**。
- ☐ **真实品牌图待提供**（现为可选项，不再是缺口）：把透明底、边长 ≥ 1024 的 logo 放成
  `frontend-electron/resources/logo-source.png` 再跑一次脚本即可（脚本会优先用它，
  白底源图也会自动把近白像素压成透明——白底 logo 直接铺进画布会在深色 Dock 上留一块白方）。
  ⚠️ **2026-11-23 改口：缺源图时画的已经不是"占位 V"**。~~当前产出的是代码画的占位 V：
  照参考图手调折线顶点，左臂顶端往右拐的钩做对了，右臂那处不准——参考图是向内凹的书签口，
  占位图画成了向上伸的短旗。脚本在缺源文件时会向 stderr 打一条"不可用于发布"的警告~~
  ——那两句描述的是旧脚本；现版本（脚本头注释标 v5.1）缺源图时画的是
  **圆角方形渐变底板 + 居中的产品首字母 N**：底板四周留白 8%、圆角半径取底板边长的 22.4%
  （4× 超采样后降采样，边缘不起阶梯），渐变是 indigo-600 → violet-600 → purple-500 的对角线性
  渐变（与官网 logo 同族），左上压一层柔光、边缘一圈极淡内描边、字面带极轻投影，圆角之外全部透明
  （实测 1024×1024 RGBA，四角与四边中点的 alpha 均为 0）。首字母按**字面墨迹**而不是行高居中
  （实测墨迹包围盒 360,340–663,684，中心与画布中心齐平）。
  **"动态"落在哪**：icns / ico / png 都只能是静态位图，动效进不了安装包，所以动效做成预览
  `resources/previews/icon-anim.gif`（一道高光斜扫：42 帧 × 60ms，2.52 秒无缝循环）＋静态预览
  `icon-tile.png`，给人眼过一遍用，发布物仍是静态图。
  同一次改动补上了旧 `spec` 缺的 **512@2x（1024px）** 那一档——缺它 Dock 里会发虚。
  仍然成立的那半句：**占位图标最坏的地方是它不会报错**——所以这里认的是"脚本一条命令可重出全套"，
  不是某一次导出的二进制。
  ⚠️ **2026-11-23 又一处改口：官网那枚标记不再手绘**。同一脚本现在多写一份
  `frontend-web/src/assets/logo.png`（512px，1024 画布的 LANCZOS 降采样），导航栏、登录页与
  favicon 都用它；原来的手绘 `frontend-web/src/assets/logo.svg` 已删除。理由与上面同根：
  两份图形分开维护就是两个产地，产品图标换版后官网会继续挂着旧图，而构建不会报错。
  同一天，安装包层面的显示名也改了口径：`build.mac.extendInfo.CFBundleDisplayName = 神作`
  （Dock 悬停 / Finder 显示名）、`build.nsis.shortcutName = 神作`（Windows 快捷方式名）、
  `build.linux.desktop.Name = 神作`（Linux 启动器名）。`productName` 仍是 `NovelAI`：
  它决定 `userData` 目录与产物命名，改了会搬走已有用户的登录态，所以只改**显示名**这一层。
  ⚠️ 这几个键只作用于**打包产物**。`pnpm dev` 跑的是 `node_modules/electron/dist/Electron.app`，
  系统读它包里的 `CFBundleName / CFBundleDisplayName`，Electron 没有改这个的 API
  （`app.setName()` 只改进程内部）。所以开发态另走一条路：`scripts/dev-app-bundle.js`
  把那只包复制到 `.dev-app/神作.app` 并改写两个键，`scripts/launch-electron.js` 从复制品启动；
  复制品被 `.gitignore` 挡着，可按 stamp（Electron 版本 + 显示名）复用或重建，
  **不改 node_modules**（pnpm store 是硬链接共享的）。


#### 剩余项

- [ ] 代码签名 / 公证：`package.json` mac 段无 `notarize`、win 段无 `signtoolOptions`；
  `build_backend.spec:64` `codesign_identity=None` ⇒ macOS Gatekeeper 直接拒跑
  （`scripts/README.md` 原先自己写着"需要开发者证书才能签名（可选）"——**这句已于 v3.5 按实测改掉**，
  这一步从未做过，且**不可能是可选的**）
  🔴 **v3.3 实测补一句更难受的**：0 个有效签名身份时 `electron-builder` **静默跳过签名**、不报错、
  照样出 `.app`。⇒ 这条**不会在打包时暴露**，只会在作者把包发给别人那天暴露。
  "可选"那句话的真正危害不是"省略了一步"，而是**没有任何一步会替它喊**（见下面打包态实测）
- [ ] 自动更新：`electron-updater` 在 `package.json` 出现 **0 次**，`main.js` 的 IPC 清单里
  没有任何 update handler，build 段无 `publish`（无更新源）⇒ 装上 1.0.0 就再也拿不到修复。
  ⛔ **v3.0 改的是理由，不是结论**：~~"网关协议一改老客户端全体失效"~~ 那条绑死关系随 BYOK 解除，
  重要度从阻塞降为高优先；仍要做的两条理由是**厂商接口自己会变**（别名/参数/错误形状——BYOK 下
  这层变化直接砸在用户界面上，见第 6 格）与**用户不会手动重装**。
  `frontend-web/src/pages/DownloadPage.tsx:21` 的版本是硬编码常量，靠人肉同步
  🔬 **v3.5 补两个读数**：① 官方文档确证"macOS 自动更新必须签名"、`zip` 是 Squirrel.Mac 的硬要求
  （⇒ 上面那句"再也不能拿修复"现在有了出处，不是我的推论）；② 本机跑一次打包，
  `dist-electron/` 里**只有 `builder-debug.yml`、没有 `latest-mac.yml`** ⇒ 更新元数据这一环今天压根不存在。
  ⛔ **但这条现在不是第一位的**：v3.5 实测发现**发布机架构**这条卡在它前面（Intel 机器产出的 arm64 包里
  躺着 x86_64 后端）。先解决"包能不能在用户机器上跑起来"，再谈"能不能自己更新"。
- [x] **发布门禁（v3.3 交付）**：~~"测试资产本身不缺，缺的是强制它通过的地方"~~
  **这句话被实测推翻**——检查本身就是红的：`ruff check .` **233** 条、`npm run lint` **150** 项含 **5 errors**
  ⇒ 退出码 1。用 `git worktree` 单 checkout 本周起点 `e76f174bc` 对照得 **234 / 150**，
  所以这是**既有债**（本周既没造也没还），不是这一周弄坏的。
  🔧 **交付的形状**（`scripts/release_gate.py` + `scripts/lint_baseline.json`，30 条测试全绿、19 个变异全杀）：
  · **先自动修**：`ruff --fix` 打掉 190/233（F401 147、F541 40、F811 3），`eslint --fix` 打掉 5 个 errors
    （全是失效的 `disable` 指令）。修完复验：后端 **1504 passed** / 前端 **137 passed** / `tsc` 干净
    ⇒ 证明这批自动修**没有改变行为**，而不是"看起来没坏"。
  · **剩余 185 条进台账**（ruff 40 + eslint 145，共 **69 个 `(文件, 规则)` 键**）；按键记数而**不按总数**，
    因为只看总数时"修掉一条 + 引入一条"计数不变就能混过去。台账里只允许相对路径——
    它进版本库，绝对路径既泄用户名又让每台机器算出的键不同（当天作废）。
  · **只减不增**：新增键或某键计数上升 ⇒ 门禁红；计数下降 ⇒ 绿并提示跑 `--update` 下调。
    `--update` 是**唯一**合法的改台账路径，而它**只许收紧**——变多时直接拒绝写入（这条有测试，
    且三种"绕过拒绝"的改法各被测到：翻 `elif`、翻首建分支、把 `return 1` 换成 `pass`）。
  · **挂在必经动作上**：`scripts/build-electron.sh` 一开头（顶层、第一个打包动作之前）裸调门禁，
    由 `set -e` 保证红 ⇒ 一个安装包都不产出。**不留任何 skip 开关**——门禁的价值恰恰只在赶工时，
    有开关就等于没有（这条也有封条：`SKIP_GATE` 之类的字样出现在打包脚本里就红）。
  · **门禁自己也守本仓规矩**：一律用 `backend/.venv/bin/python`（不是"沿用当前解释器"），
    且**拒绝在 pytest 进程内跑测试套件**——它会再嵌套一层整套跑（实测把机器挂住十几分钟）。
  ⚠️ **门禁不含签名/公证/产物检查**：那属本性格其余三格，不是这一格的内容。
- [x] **打包态实测（v3.3 起、v3.5 跑到底，为回答"没有证书是不是不能打包"）**：三连败**根因各不相同**，
  其中一条根本不在仓库里——
  ① 原样 `electron-builder --mac` 崩在 `@electron/rebuild`：pnpm 目录里
    `node_modules/.pnpm/node_modules/@esbuild/*` 有 **48 条悬空软链**；`-c.npmRebuild=false` 可绕过（**这是债，不是解决**）；
  ② 绕过后卡在 electron 运行时下载 **404**：`~/.npmrc` 里 `ELECTRON_MIRROR=http://npm.taobao.org/…`
    该域名已停服 ⇒ **属机器配置、不在仓里**，所以本文只记录并给出改法（换 `npmmirror.com`），
    **不由我悄悄改用户文件**；
  ③ 换掉镜像后（直调 `cli.js`）下载 104MB 成功、进 packaging、**产出 `dist-electron/mac/Electron.app`**。
  🔴 **关键读数：`0 valid signing identities` 时签名被静默跳过，`electron-builder` 不拦打包。**
  ⇒ "没证书不能打包"是**假的**；能出 `.app`。剩下没验完的是 dmg/zip 两步（`.app` 已产出，被 ② 卡住的是网络与产物格式）。
  ↔️ 由此得到的**推论（尚未实测，不当事实用）**：macOS 上 `electron-updater` 自动更新通常要求签名包
  ⇒ "没证书"的真实代价可能不是"装不上"，而是"发出去就再也更新不了"。下一格查证这条，
  因为它直接决定 L0-4 自动更新那一格的**优先级是不是被低估了**。

#### v3.5 补完：打包实验跑到底了，结论比"有没有证书"更硬

上面那格留了两件事没做完（dmg/zip 到底出不来、那条自动更新的推论）。这次都拿到了读数，
外加一条**没在计划里、只有跑到底才会撞见**的缺陷。开发机是 **Intel**（`i7-9750H`、
`hw.optional.arm64=0`、macOS 26.5.2），而这次显式带了 `--arm64` 去交叉打包。

- ✅ **`zip` 出来了**：`AINovel Editor-1.0.0-arm64-mac.zip` **189,288,860 字节（193MB）** + 一份
  `.zip.blockmap`（197,794 字节，自动更新做增量用的），里面**确实带着后端**
  （`AINovel Editor.app/Contents/Resources/backend/_internal/…`）
  ⇒ 回答用户那句"没证书是不是不能打包"：**能打包**，`electron-builder` 不拦。
  ⚠️ **这里我先读错过一次数**：第一次报的是 127,926,272（≈122MB），那是**打包还在写文件时读到的**；
  等进程退出再读才是 189,288,860。⇒ 读数要落在写入完成**之后**，否则报出去的是一个中间态。
- ⛔ **`dmg` 这一步在我这侧验不了**——而且**根因不是产品、不是这台 macOS，是我自己的执行环境**：
  表面症状是 `⨯ open /Volumes/AINovel Editor 1.0.0-arm64/.VolumeIcon.icns: permission denied`
  （崩在 `app-builder BuildDmg` → `CopyDirOrFile`），看着像 macOS 权限或 electron-builder 的毛病；
  日志**最后一行**才是真相：`TRAE Sandbox Error: hit restricted / Not allow operate files: /Volumes/…`。
  两次跑（第二次专门申请跳出沙箱）都被同一处拦住 ⇒ **dmg 的成败今天无法从这里判定**。
  ⇒ **v4.10 定形：`dmg` 撤出交付通道**——`mac.target` 只剩 `zip`，且"报告射程 ↔ target 声明"
  两向对账判据已经钉上（配置里放回 dmg 而报告不认识它，当天红）。
  将来要加回：先由**用户在终端直接跑** `bash scripts/build-electron.sh`（或把 IDE 的 Sandbox
  自定义配置放开 `/Volumes/**` 再由我重跑）确认它真出得来，再同批改 `mac.target` 与 `INSTALLER_SUFFIXES`。
  ⚠️ 排除掉的两条假设仍留档（省得下次重走）：手工 `hdiutil create -format UDRW` + 挂载 +
  `touch .VolumeIcon.icns` **成功**；`hdiutil info` 没有残留挂载。⇒ 机器和挂载权限都没问题。
- 🔴 **签名跳过的原文拿到了**（不再是推断）：
  `skipped macOS application code signing reason=cannot find valid "Developer ID Application" identity …`
  且 `codesign -dv` 指着产物说：`Signature=adhoc`、`flags=0x20002(adhoc,linker-signed)`、
  `TeamIdentifier=not set`、`Sealed Resources=none`、`Info.plist=not bound`、`Identifier=Electron`
  ⇒ 也就是说**包只带着 Electron 自己那层 linker 生成的 adhoc 签名，我们加进去的资源没有被重新签名**。
  `spctl -a` 直接判死：`code has no resources but signature indicates they must be present`
  ⇒ "从网上下载→双击"这条路今天走不通（不是"提示一下"，是评估不通过）。
- 🔴 **最硬的一条：架构错配，而且它不是 bug 是物理约束。**
  `file` 指着同一个包：主程序 `Mach-O arm64`、塞进去的后端 `Mach-O x86_64`（本机 PyInstaller 产出那份被
  `extraResources` 原样拷贝）。⇒ 发到这代用户的 Apple Silicon 机器上，后端只能靠 **Rosetta 2** 跑，
  没装就起不来。而**PyInstaller 不能交叉编译**（它打包的是"当前这台解释器"），所以
  **"发 arm64 包"必须在 arm64 的 Mac 上打后端**；`npm run build:electron` 默认不带 `--arch` 时
  产出与本机同架构的包、自洽，但那就是一台 **Intel 专属**的包——而目标用户几乎不可能还在用 Intel。
  ☐ ⇒ 本格新增一条外部前提：**需要一台 Apple Silicon 机器（或 universal2 的后端方案）做发布机**。
  这条比证书更靠前：**没有它，签名签得再对，发出去的包也跑不起来。**
- ✅ **v3.3 留的那条推论已查证（官方文档确证，非本机实测）**：electron-builder 的 Auto Update 页原文
  "Code signing is required on macOS — macOS application must be signed in order for auto updating to work"，
  并另有 "`zip` target for macOS is **required** for Squirrel.Mac, otherwise `latest-mac.yml` cannot be created"。
  ⇒ "没证书的真实代价"确认是**没有自动更新**，而不是装不上。本机侧还补了一个读数：
  `dist-electron/` 里只有 `builder-debug.yml`，**没有 `latest-mac.yml`** ⇒ 更新元数据这一环今天根本不存在
  （`publish` 是 `null`，与上面那条 `electron-updater` 出现 0 次同因）。
  ⚠️ 诚实边界：这是**文档确证**，不是我这台机器上的端到端实测——本机连 `electron-updater` 都没装。

由此新增的待办（都在"能不能把成果交到用户手上"这条线上，按**卡得最死**排。
⚠️ 这句原文写的是"三条"而下面列了四项——那个数字从来没有产地、也没人对过账，v6.1 起**改成不计数**，
别再往这条列表里加一项却留着"三条"）：

- [ ] **发布机必须是"目标平台那一台机器"**（CPU 架构那一轴 + 操作系统那一轴，同一个根因）：
  这条**排在证书前面**。两条轴不是两条待办——**Windows 那一轴是这同一条的另一半**
  （写成两条就会有两处"发布机"要各改一遍，而这正是本仓反复罚过的那种形状）。
  · **架构轴**：现在这台是 Intel，交叉产出的 arm64 包里躺着一个 x86_64 后端，发出去要么靠 Rosetta 要么起不来。
    需要的是一台 arm64 Mac 上重跑 `build_backend.sh` + `electron-builder`，不是在代码里改什么。
    ⚠️ 这一轴**今天仍只有散文、没有机器检查**（本机 `dist-electron/` 里那份 `arm64-mac.zip` 就是它登记的那个形状）。
  · **操作系统轴（v6.1）**：作者问「我没有 Windows 电脑，让你打 windows 安装文件你能打出来吗」⇒ **打不出可用的**：
    `backend/dist/novelai-backend` 由 PyInstaller 现场产、**不能交叉编译**，而 `extraResources` 按目录打包不看内容、
    运行时 `backend-manager.js:172-181` 在 `win32` 下找 `novelai-backend.exe` ⇒ 在 mac 上产出的 `.exe`
    **装得上、后端永远起不动**，而 electron-builder 退出码 0。这一轴**已经有机器检查拦着**：
    `scripts/release_gate.py` 那一步（`delivery_platform_gaps` 三个方向 + 判平台认 magic 不认名字），
    判据 `backend/tests/test_release_gate.py` U 组 10 条、四次变异全杀，明细见文首 v6.1 段。
    ⇒ 要这条交付，得有一台 **Windows 机器或 Windows CI**；不是加一个 `--win`，也不是把别处拷来的产物放进 `backend/dist`
    （后者正是那条封条专门拦的形状：跨机器的后端**哪怕这次不打包也红**）。
- [ ] **把仓 mirror 到 GitHub 才能开 Windows CI**（v6.2 定形，作者选的路：**照 HGhub 的 job 形状**）：
  HGhub 的答案是**根本不在 mac 上交叉编译**——`runs-on: windows-latest` 是一台真 Windows 机器，
  原生 `tauri build --bundles nsis`；全仓 `wine`/`mingw`/`cross-compile` **零命中**。
  我们能借的是**形状**（每平台一台 runner、产物缺文件就红、版本号有产地、未签名那句话说在下载页里），
  借不来的是它的一次成型：Tauri 的 `.exe` 就是 Rust 编出来的那一个二进制，我们多一份 Python 后端。
  前提两条，都不在代码里：
  ① **建仓**：✅ 作者已建好 `github.com/Harrison-Yuan/NovelAI`（实测存在、**空**、**私有**：`ls-remote` 空输出 rc=0，
    公开 API 取到 404）；`gh` 装了但**未登录**，SSH 认证为 `Harrison-Yuan` ⇒ 推走 SSH；
  ② **推之前必须先过第十二步**（`tracked_but_ignored_paths`）：✅ `scripts/mirror_to_github.sh` 的预检就是它，
    且核的是**将要推出去的那棵树**而不是本仓 index。
  ⚠️ 定形：**只推一份单 commit 镜像，不推 1199 个 commit 的历史**（`.git` 331M，历史里除
  `frontend/.env` 还躺着当年误提交的 `backend/venv/` 整棵树）；且**不许建 public 仓**——
  `SECRET_KEY` 那一份虽已摘出跟踪，HEAD 与历史里都还在（L0-6 同条）。
  **现状（v6.2 下半口末尾）**：✅ **已推成**。`github.com/Harrison-Yuan/NovelAI` 的 `main = 96ce6f4d5`（单 commit，
  说明写着源仓 `fd2bc9c57`；推之前工作区干净 ⇒ 那棵树与 HEAD 逐字节相同）。806 个文件 / 15M，预检绿。
  ⚠️ 第一次 `--push` 失败在线路上（`Connection reset by peer`，远端一个 ref 都没有），而我当时用 `| tail` 看输出
  ⇒ 管道把退出码换成 0，失败长得像成功。脚本现在推完**回读远端 ref** 自核（W 组有一条钉它）。
  ⏳ **现在差的是"读到那一次跑的红绿"**：`v1.0.0` 已推到镜像（`refs/tags/v1.0.0` = `refs/heads/main` = `73e2c47`，
  源仓那颗是 `2ea1d5bc5`，同一个号也推到了 gitee）⇒ Actions 已被触发。但本机 `gh` **未登录**、私有仓匿名 API 取到 404
  ⇒ **我读不到日志**，只能由作者去 `github.com/Harrison-Yuan/NovelAI/actions` 看那一条，或先 `gh auth login` 让我读。
  读到什么算哪一种病，对照表在文首 v6.2 最后一段。
- [ ] **桌面交付改成"打个 tag 就自动出可下载的 Release"（v6.3，作者总体要求：使用最佳实践、方便 GitHub 自动打包 release、用户直接下载使用）**：
  作者先问「我在 github 上怎么没看到打包成功的 release？」⇒ 量出来是**两件不同的事实叠在一起**，不是"CI 失败了"：
  ① `build-windows.yml` **从未被触发**（远端实测只有 `refs/heads/main` 一个 ref、本地零 tag，而它只认 `workflow_dispatch` 与 `v*`）；
  ② 那一版 yml 的收尾**只有 `upload-artifact`，没有任何建 Release 的步骤**（照抄 HGhub 时抄的是它的 Windows job 形状，没抄发布形状）。
  我上一条说"通路建好了"时没把这两句分开说 ⇒ 这是我的边界没交代，不是读数变了。

  **作者定形（四问一次答）**：平台矩阵 **Windows + macOS**／mac 包形 **zip + dmg 都要**／**连 electron-updater 一起上**／签名 **secrets 驱动，缺证书降级**。
  实施中撞出一条**硬冲突**并摊开决策：`electron-updater` 与"用户直接下载"走的都是**匿名**下载，而**私有仓的 Release 资产对匿名请求返回 404**
  ⇒ 这两件事要求发布面**必须公开**，与本仓那条"不许建 public 仓"（`backend/app/.secrets.toml` 15 项凭据仍在历史里）正面相撞。
  新事实站在我们这边：**GitHub 那面是单 commit 镜像、它没有历史**，拦路的一直是 gitee。
  ⇒ 作者定形：**另开一个纯产物公开仓** `Harrison-Yuan/NovelAI-releases`（只放产物、无源码无历史），源码镜像仓继续私有。

  **下载源登记表**（这一格就是它的家，别处不许再抄一遍。2026-11-25 换介质，见本节末尾）：
  | 项 | 值 |
  |---|---|
  | 介质 | Cloudflare R2 桶 + 自定义域。此前是 `Harrison-Yuan/NovelAI-public` 的 GitHub Release（**因私有仓 `NovelAI` 的 Release 存储到上限而撤**；2026-11-26 实测：私有仓已 **0 发**（作者清过），公开面仍挂 **5 发 / 约 4.3 GB** 且**不占私有仓额度** ⇒ 那 5 发是旧装机目前唯一还读得到的更新来源，见本节末尾"半套 v1.2.0"） |
  | 对外地址 | `https://dl.cosvast.cn/novel`。产地只有 `frontend-electron/package.json` 的 `build.publish.url` 一处；官网 `siteLegal.ts::DESKTOP_FEED` 必须与它逐字相同，由 R 组 `test_the_download_page_and_the_installer_point_at_the_same_feed` 对账（这笔债在旧形状里挂了十几发：仓名在 package.json 与 `siteLegal.ts` 各写一遍，没人核过） |
  | 里面放什么 | 平铺：安装包 + `latest*.yml`（mac 那份是两架构合并的）+ `*.blockmap` + `manifest.json`（对外清单） |
  | 目录形状 | **一个扁平通道目录**，不按 tag 分：`latest.yml` 每发覆盖一次，而安装包名里恒带 `${version}`。按 tag 分目录 = 老用户身上的更新源永远指向自己那一发的目录，从此收不到新版 |
  | 绝对不许出现 | 源码、`docs/`、任何 `.env`／`*.toml` 凭据；也不许在 CI 的可执行部分里硬写域名或桶名（`vars.R2_BUCKET` 与 `build.publish.url` 是它们唯一的家） |
  | 需要配的 secrets（配在**源码镜像仓**） | `R2_ACCESS_KEY_ID`／`R2_SECRET_ACCESS_KEY`／`R2_ENDPOINT`（形如 `https://<账号>.r2.cloudflarestorage.com`）；vars：`R2_BUCKET`。旧的 `RELEASE_PAT` 已无用——这条通路一个字节都不往 GitHub 上写 |
  | 作者给的读数（2026-11-25，**不是产地**） | 桶名 `novel-release`；账号 `7c63b8baff1c5fc187d8ce3124c73eb5`；S3 endpoint `https://7c63b8baff1c5fc187d8ce3124c73eb5.r2.cloudflarestorage.com`。运行时值住在 vars/secrets 里，这一格只登记"该填哪一个"（面板：R2 → default → `novel-release`） |
  | 将来签名用（缺了就出内测包，不红） | Win：`WIN_CSC_LINK`／`WIN_CSC_KEY_PASSWORD`；mac：`MAC_CSC_LINK`／`MAC_CSC_KEY_PASSWORD`／`MAC_CSC_NAME`／`MAC_APPLE_ID`／`MAC_APPLE_APP_SPECIFIC_PASSWORD`／`MAC_APPLE_TEAM_ID` |
  | 公开读 | 必须在桶与自定义域上设（R2 不支持对象级 ACL，所以 `aws s3 cp` 那里刻意**不带** `--acl`）。两处匿名读数兜着：动手前预检问一次 `${feed}/latest.yml`，传完之后再问一次清单与索引 |

  **形状（逐条对上"最佳实践"那句；不写条数——那条律见上面 v6.1 段）**：
  · `.github/workflows/release.yml` 一条通路（`build-windows.yml` 已 `git rm`：两条都监听 `v*` ⇒ 打一次 tag 起两份构建、
    两份 publish 抢同一个 Release，后写的覆盖前写的**而它不红**）；
  · **两个平台的 job 串行**（`macos needs: windows`）：两边 publish 的是同一个 tag，而"electron-builder 两个 runner 同时建同一个 Release
    会怎样"这件事**本机验证不了**（这台是 mac）⇒ 不拿不可知的并发行为赌交付，多花几分钟换一个"该形状不存在"；
  · `concurrency.cancel-in-progress: false`：取消点落在 `publish` 中间会留下一发**对外的半成品**（包在、元数据不全，页面看着是成功的）；
  · **发布面的可见性是预检里唯一一次匿名网络读**（`ci-preflight.sh` 2b）：`setup-python` 那条"不等于当前仓"判据管不到 public/private，
    而**私有仓的 Release 资产匿名下载是 404** ⇒ 发上去时 CI 全绿、Release 也建得出来，只有用户点下载那一刻才是假话。
    这次请求**不许带任何 token**（带了就不是用户的匿名视图，判据会被"加个权限就好"这种修法掏空——R 组有一条按真发出去的 argv 钉它）；
    四种读数各撞一次：`private:false` 放行／`private:true` 红／`404` 红并念出两条出路／`000`（出不了网、限流）红且**不折进任何一边**；
  · **Release 由 electron-builder 的 `publish` 发，不由 CI 手拼**（这一条**改掉了**我上一条给作者的建议）：
    `latest.yml`/`latest-mac.yml` 里的文件名与 sha512 必须与包出自**同一次产出**；`gh release create` 手传 = 第二套真相，
    症状是"检测到新版本，下载失败"。CI 只补 publish 不会写的正文（签名读数、校验和、源仓出处）；
  · **打包只有一条命令**：CI 里跑的仍是本机那条 `bash scripts/build-electron.sh`（第一件事是发布门禁）；
  · 产物名**按 target 分开**（`nsis`/`portable`/`dmg`/`mac`/`win` 各自的 `artifactName`），**全局那一条删掉**——
    它让 nsis 与 portable 两个 target 可能落到同一个文件名上，后写覆盖前写；
  · **uv 的缓存只有一个产地**：`astral-sh/setup-uv` 的 `enable-cache`。`setup-python` 上原先那两行
    `cache: uv` + `cache-dependency-path` 是**死配置**（那个 action 只实现 pip/pipenv/npm/yarn/pnpm），
    runner 日志念的是 `Caching for 'uv' is not supported`——它不是红，那一步照样绿，
    而那两行承诺的事情一次都没发生过。封条：门禁 `workflow_dead_cache_gaps`；
  · **mac 加 dmg**：本机实测 `dmg` 曾在 target 里躺了 11 个月、盘上 0 个实测产物没人喊，这一格是同一条债的续账。

  **本项目特有的那个坑（照抄任何模板都会漏）**：`extraResources` 把整个 PyInstaller 目录塞进包里，
  而 electron-builder **只签它自己认识的那些文件** ⇒ `novelai-backend.exe` 躺在包里没被签过。
  后果不是"提示不好看"：macOS 的公证要求包内**每一个**二进制都签名，漏一个整包被拒。
  ⇒ `build-electron.sh` 新增 `sign_backend_binary()`：显式签那一个文件，并把"签了/没签"**写成读数**
  （`dist-electron/SIGNING.json`），Release 正文的措辞由这份读数决定，而不是由某个人记得去改一句话。
  两条规矩：① 配了证书就必须签成（签不上 ⇒ 红，不许改成"跳过"）；② 没证书也不许把沉默当通过。
  ⚠️ `Set-AuthenticodeSignature` **返回状态而不抛错**（`NotSigned`/`HashMismatch` 照样返回），所以判的是 `$r.Status` 并再用 `Get-AuthenticodeSignature` 复读一遍。
- [x] **Windows 那一侧的四处平台形状**（v6.2 实测逐条读过；**下半口已全部修掉**，封条在 `test_windows_delivery.py` W 组）：
  · ✅ `build-electron.sh:62` 要求 `backend/.venv/bin/python` **可执行** —— Windows 的 venv 是 `Scripts\python.exe`
    ⇒ 现在按 `uname -s` 选 `VENV_PYTHON`，缺 venv 时报的是**这台机器真正会去找的那个路径**；
  · ✅ `build-electron.sh:211` 后端成功判定读的文件名**没有 `.exe`** ⇒ 改读 `BACKEND_BINARY_NAME`（名字的唯一产地）；
  · ✅ `release_gate.py::_pick_python()` 找不到 venv 就退回 `sys.executable` —— 那半截**静默**已消除：
    现在只点名不退回，`main()` 第一格就是"这台机器有没有那个 venv"，缺 ⇒ 当场红并念出人话；
  · ✅ `release_gate.py` 用 `subprocess.run(["npx", ...])` 不带 `shell` —— 改走 `tool_command()`（win32 → `npx.cmd`）。
  ⚠️ 这一处修形让**既有判据跟着改形**（6 条）：AST 提取要摊平 `tool_command("uv") + [...]` 并把头保留成表达式串，
  shell 那两行要跟着变量回它在同一份文件里的产地。改形前实测 7 红（4 条 `'BinOp' object has no attribute 'elts'`）。
  好消息一处：`build:electron` = `npm run build && electron-builder`，**不带 `--mac/--win`**
  ⇒ electron-builder 默认打本机平台，Windows runner 上会自己出 nsis + portable，
  不需要 `--win`，也就不需要 wine。
- [ ] **签名 + 公证**：产物今天只有 Electron 自带的 adhoc 签名、`Sealed Resources=none`，
   `spctl -a` 判死 ⇒ 下载后双击这条路走不通。要 Developer ID Application 证书 + `notarize`（Apple 账号是要花钱的，属外部前提）。
- [x] **`dmg` 到底能不能出——不再阻塞通道（v4.10 定形）**：这条待办的答案是**把问题拆了**：
  交付通道改为 zip-only（`dmg` 撤出 `mac.target`），"能不能出 dmg"从"发布前必须回答的问题"
  降为"将来要加回时的前置验证"（用户终端跑一次，或放开沙箱 `/Volumes/**` 由我重跑）。
  事实留档：IDE 沙箱两次拦在同一行；"机器不能写挂载卷"与"残留挂载"两条假设均已实测排除。
  ⚠️ 这条记的从来不是产品缺陷——把它写成"打包链有 bug"就是又一次凭症状下结论。
- [x] **依赖可复现（v3.4 交付）**：实测读数——`backend/uv.lock` 在盘上 **606KB / 3189 行 / 解析出 135 个包**，
  却被 `.gitignore` 里 `# uv` 那一段的 `uv.lock` 一行吃掉 ⇒ `git ls-files` = **0**（库里一份都没有）；
  而 `pyproject.toml` 的 39 条依赖里 **37 条是 `>=` 开区间**（只有 2 条钉死）
  ⇒ "这一天装的到底是哪些版本"这个问题**没有任何东西能回答**，故障回溯不到依赖树。
  🔧 交付四件，缺一不可（每件各有一条测试钉着，8 个变异全杀）：
  · `.gitignore` 删掉那条规则并**就地写明为什么不许加回来**（锁是发布物的一部分，不是构建缓存）；
  · `backend/uv.lock` 入版本库；
  · `backend/docker/Dockerfile`：~~"项目未固化 uv.lock，首次自动生成"~~ 那句过期注释改掉，
    改成 `COPY uv.lock .` + `RUN uv sync --locked`——**只把锁放进库里而镜像不用它，锁就只是一份 606KB 的装饰**；
  · 门禁表里加一格 `uv lock --check`（放在最前面：它最便宜，而它红意味着"装出来的东西根本不一样"，
    后面三套跑通也不代表发布的是同一个东西）。
  🔬 **这条链靠的是实测，不是我相信 `--check` 会抓**：拿真锁做漂移探针——从 `uv.lock` 里删掉一个
  `[[package]]` 块 ⇒ `uv lock --check` 退出 **1** 且明说 "The lockfile at `uv.lock` needs to be updated"；
  `git checkout` 还原 ⇒ 退出 **0**（同一次实验还纠正了我的测量方式：把假依赖塞进 pyproject 只会让 TOML
  解析失败，测的是"语法坏"而不是"锁分叉"；而 `$?` 接在管道后面取到的是 `tail` 的码）。
  ⚠️ **顺带钉住一个 git 的坑**：`git check-ignore` **默认跳过已跟踪的文件**。所以"文件在库里"会让
  这条封条永远看不见被重新加回来的忽略规则——变异 n04 实测就是这么**假存活**的，加 `--no-index` 才是"只看规则"。
  桌面包那一头不需要再加 `--locked`：`uv sync` 会读库里这份锁，而发布路径上"锁与声明是否同步"
  正由门禁那一格核对（开发机想让锁跟着声明走，就让它显式跑一次 `uv lock`，diff 进 review）。
- [x] **顺手修 `.gitignore` 里的"吃源资产"规则（v3.4）**：**实测把这条改窄了，原先举的两个例子有一半是假的**
  · ✅ **真的在吃**：`build/` 命中两处（`backend/.gitignore:11`、`frontend-electron/.gitignore:36`），
    `git check-ignore backend/build/logo.png` 与 `frontend-electron/build/icon.icns` 实测都被吃掉
    ——图标那一格当初就是因此把源资产搬去 `resources/` 的。
    ⇒ 处置是**已经做对的那件**：`build/` 名正言顺装产物，源资产不放它下面（不需要放宽规则，
    放宽反而会开始跟踪构建输出）。这条记为"由形状约束解决"，不再是个待办。
  · ❌ **不成立（原文凭形状推断，未实测）**：~~"`alembic/versions/*.py` 会吃掉今后新写的迁移"~~。
    这条规则是**根锚定**的，只匹配仓库根的 `alembic/versions/`；本仓根本没有那个目录，迁移在
    `backend/alembic/versions/`，实测 `git check-ignore backend/alembic/versions/<新文件>.py` 退出 **1**
    （没被忽略），且已有 **8 个**迁移被跟踪。
    🔧 **处置：整条删掉**（不留"以后可能有用"的规则）。它唯一的效果是让读它的人以为迁移会被吃掉——
    本文就是受害者；而"确定没用的整条删掉"是本仓的既有规矩。

- [ ] **门禁自己的射程缺口（v3.4 实测发现，故意留在本格之外）**：`scripts/` 那 6 个文件
  **不在 lint 射程内**——门禁只在 `backend/` 跑 ruff、只在 `frontend-electron/` 跑 eslint，
  而那条决定"能不能打包"的逻辑就住在 `scripts/release_gate.py` 里。实测 `ruff check scripts`
  现在能抓出 1 条（`fetch_cl100k_bpe.py:56` 的 F541）。
  ⇒ 要动它得先把 ruff 的**发现根**换成仓根（`--config backend/pyproject.toml` + 从 ROOT 跑），
  这是一次真实的口径变更（台账键会变、扫描面会碰 node_modules 边界），不该塞进"依赖可复现"这一格里顺手做。

- [x] **下载页承诺了不存在的交付物**（v3.6 实测，**v4.1 撤掉承诺本身**）：`DownloadPage.tsx` 里
  mac arm64 / mac x64 / Windows 三个按钮指向 `/downloads/AINovelEditor-<版本>.{dmg,exe}`，而
  `frontend-web/public/` **目录不存在**、全仓没有任何 `.dmg` / `.exe` ⇒ 三个按钮**全是 404**。
  命名也对不上：页面写 `AINovelEditor-1.0.0-arm64.dmg`（无空格），electron-builder 实际产出
  `AINovel Editor-1.0.0.dmg`（**带空格**）——就算把文件拷进去，链接仍然是 404。
  ⇒ v4.1 的做法是**撤链接而不是拷文件**（决策⑤：未签名未公证的包不该由官网自助分发），
  页面改成如实状态；`VERSION` 那个与 `package.json` 并排的第二处真相一并撤掉。
  封条：门禁 `web_artifact_link_gaps`（页面上每个安装包链接必须有产地，`${}` 拼出来的算没有）
  ＋ 官网构建进门禁（补 `src/lib/utils.ts` 之前它是 23 条 TS2307、根本跑不出产物）
- [x] **官网的源码被根 `.gitignore` 吃掉**（v4.1；根因、实测与"上次为什么修错了地方"见文首 v4.1 那一整段）：
  三条无前导斜杠的模板规则（`lib/`、`public`、`downloads/`）在任意深度命中源码目录。
  ⇒ 修的是**规则形状**：`/lib/`、`/downloads/`、删掉 `public`；同时**删掉 `4f3f69ade` 留下的那两行
  `!frontend-electron/src/lib/**` 反向豁免**（病根锚对之后它们是空转，而"局部豁免"这个形状正是这次事故的起点）。
  封条四条：`ignored_source_gaps`（源码根里不许有"被忽略且未跟踪"的文件）、
  点名探规则（`test_the_paths_that_were_eaten_have_no_ignoring_rule_left`——补上"文件一 commit 就从报表里消失"那一半）、
  不许再有 `!` 豁免（钉形状，不钉名字）、以及官网 `@/xxx` 别名测试改查**版本库**而不是查盘。
- [x] **打包的这棵树答不出对应哪一次 commit**（v4.1 新撞出）：`build-electron.sh` 里没有任何
  `git rev-parse` / `git status` 字样（实测），门禁也不查工作区——装了未提交改动的包既说不清是什么、
  也复现不出来。⇒ 门禁 `uncommitted_changes`：发布那条路必须工作区干净（两个开发模式豁免）。
- [x] **发布通道：产物名/目录/版本要有产地（v4.10 交付）**：~~"页面现在不再声明版本，
  所以产地冲突已消失"~~ 那半句是真的，但**打包通路自己的产地当时一件都没有**（四个摸底事实
  见文首 v4.10 段：判定恒真、报告含残留、dmg 背书 11 个月、产物名产地在仓外）。
  🔧 交付的形状（判据 `backend/tests/test_release_gate.py` P 组三条，**8 条变异全杀**）：
  · **成功=本次产出了安装包**：`mktemp` 时间基准，安装包 `find … -newer`、后端二进制 `-nt`，
    本次没产出 ⇒ 红着退出；报告与判定**同源**消费同一份清单（`ELECTRON_ARTIFACTS`），
    五段按扩展名的无条件 glob 分支删净（`.AppImage/.deb` 两段在 `096103de6` 撤 Linux 后连产地都没有）；
  · **名字与目录与版本从产地读**：`build.artifactName = AINovelEditor-${version}-${arch}.${ext}`
    （无空格、三段插值都有判据点名），脚本用 `node -e` 从 package.json 读 `directories.output` 与
    `version`——bash 里再写一遍字面量当天红（p02c 变异实测）；
  · **报告射程 ↔ target 声明两向对账**：`INSTALLER_SUFFIXES` 必须恰等于 mac/win target 映射出的
    扩展名集合，配置加 dmg 而白名单不认识 ⇒ 红（那正是 dmg 躺了 11 个月的形状），
    白名单加 deb 而配置没有 ⇒ 红（Linux 撤除后的形状）。
  ◐ 本格**剩下的半句**：页面上**"未签名包怎么打开"**（右键打开 / 去隔离属性）那句话，
  等第一次真交包时写——今天没有产物链接，先写就是替不存在的通路背书。
  ~~☐ 同一条待决的还有 `AboutPage.tsx:35-60` 那四个虚构成员与四张不存在的头像~~
  ⇒ **v4.2 已按用户决定整段撤掉**（见文首 v4.2 第二刀）。

- [x] **成交价由客户端说了算**（v4.2 实测，涉钱且静默）：`PaymentCreate.amount` 一路从
  `PaymentPage.tsx` 的 `searchParams.get("amount")` 流到订单，后端只在 `amount == 0` 时才查档位价
  ⇒ `/payment?plan=pro&cycle=yearly&amount=0.01` 就能 1 分钱买年费；而价格本身有**四个产地**
  （PricingPage 一份、PaymentPage 一份、`get_subscription_plans` 兜底一份、`PLAN_PRICES` 一份）。
  ⇒ 通路整个拆掉：请求体没有 `amount` 字段、金额只从 `plan_prices()` 取、取不到正数就拒单（不回落 0）、
  免费版不进支付链路、`GET /payment/plans` 只出数字、`get_subscription_plans` 与
  `**payment_data.dict(exclude=...)` 一并删。封条 `tests/test_payment_amount_origin.py` 20 条 + 11 条变异全杀，
  其中"价格数字只许出现在 `core/settings.py`"那条 AST 产地封条是判据的正面（钉**产地数量**，不是某个数值）。
- [x] **幂等从来没有生效过**（v4.3，闭合 L1-4）：端点在没带 `X-Idempotency-Key` 时自己 `uuid4()` 造一个，
  而官网从来没设过这个 header ⇒ 每次请求都是一个新键 ⇒ 幂等检查永远 miss ⇒ 付款页双击就是
  两张可支付的 PENDING 订单（重复扣款静默）；真带键命中时又返回空 `payment_url`，界面上念成
  "无法获取支付链接，请稍后再试"（订单其实存在）。⇒ 键必填、服务端不代生成、查找等值、
  订单号由 (user, key) 确定性导出、命中与并发撞唯一约束都归到 409 并带订单号与状态。
  封条 20 条 + 12 条变异全杀（含 q07：去掉 `order_id` 唯一约束同时打到"约束还在"与并发两条判据）。
- [x] **AboutPage 的四个虚构成员**（v4.2，用户定形"整段撤掉"）：姓名 + 履历 + 四张不存在的头像一起删，
  同页"我们的团队由AI专家和文学创作者组成""我们是一群…科技极客"改成对产品的描述。
  封条不钉人名，钉形状：门禁 `web_artifact_link_gaps` 的射程加第二类（页面引用的静态资产必须有产地）。
- [ ] **官网剩余对外承诺（v4.2 扫出，按上线三问都属"静默/涉法"）**：
  ① ~~找回密码是**假表单**~~ ⇒ **v4.5 闭合（用户定形"撤掉入口"）**：两个页面 + 两条路由 +
    两个 api 函数 + `authStore.resetPass`/`useResetPassword` 这条四层空转链一起删；
    登录页换成一句不可点的"当前版本不支持找回密码"。后端侧事实没变（仍然零发信、SMTP 默认值还是
    `user@example.com`）——**要做成真的**需要先有 users 路由 + 令牌落库 + 真发信配置，那是另一格。
  ② ~~注册页要求"同意用户协议和隐私政策"而两条路由不存在；页脚备案号硬编码~~ ⇒ **v4.4 闭合**
    （两份正文 + `legal/siteLegal.ts` 一个产地 + 两条路由挂上）。封条：
    `test_the_legal_promise_now_points_at_pages_that_exist`、`test_the_filing_number_has_one_origin`。
  ③ ~~/contact 三处断链~~ ⇒ **v4.4 闭合**（三处入口撤净，企业版按钮改走真支付；
    `pricing-card` 不再用文案匹配决定跳哪）。
  ④ ~~`api/auth.ts` 里 `/auth/oauth/*` 五条端点后端不存在，而 `/auth/callback/:provider` 路由是活的、
    还会显示"账号创建成功"~~ ⇒ **v4.5 闭合（用户定形"只删死通路"）**：五个端点相关的 8 个函数与类型 +
    回调页 + 那条路由一起删；真在跑的微信登录（二维码 + 轮询 `/auth/wechat/*`，端点实测存在）保留不动。
    ⚠️ 那条**跨前后端地址对账的判据没做**（本轮定形）⇒ m03/m07 两条射程边界今天仍然开着。
  ⑤ ~~favicon 指向 `/src/assets/logo.svg` 取不到~~ ⇒ **v4.4 实测证伪**（登记错的推论）：Vite 构建期
    会把它改写成 `dist/assets/logo-DwSJqo9i.svg` ⇒ 图标一直有产地。
  ⑥ ~~本机 LangSmith 处于开启态 ⇒ 整包外流~~ ⇒ **v4.6 实测推翻并整条撤掉**：
    这条通路**追踪不到任何东西**（全仓零 langchain/langgraph import ⇒ `get_current_run_tree()` 恒为 None），
    它唯一的产出是启动时那一句"✅ 追踪已启用"。真正的危害是它**已经被我写进过隐私政策**当第三方列出。
    ⇒ 模块、依赖、模板那一段、政策里那句全部删掉（`uv lock` 从 135 包降到 132 包）。
    遗留：本机 `backend/.env` 里那四行（含真 key）不代删，代码与依赖没了之后不再被任何东西读到。
  ⑦ **新登记（v4.5 撞出，v4.6 扩大）**：`frontend-web/src/api/` 25 个 export 里 9 个零读者（含 `refreshToken`——
    拦截器自己实现了一遍刷新，这个函数没人调）；**后端侧同族更大：43 个直接依赖里 28 个在后端零 import**
    （`minio`/`qrcode`/`networkx`/`requests`/`transformers`/`numpy`/`onnxruntime` 等，直接吃产物体积与攻击面）。
    本轮只删了构成对外谎的那批（langsmith），剩下的死码与死依赖登记为 L0-4 的一格。

**验收**：~~一条 CI 跑 `pytest` + `ruff` + `tsc --noEmit` + 出签名产物~~ —— **v3.3 按实测改形**：
本仓没有会执行 workflow 的远端，所以验收落在**同一条必经路径**上：
`scripts/build-electron.sh` ⇒ 先过门禁（lint 台账对账 + **工作区干净** + **盘上的安装包与将被打进包里的后端二进制
平台自洽** + **官网链接与静态资产有产地** +
**站内地址有真路由** + **源码没被 .gitignore 吃掉** + **没有「规则说该挡、库里却躺着」的文件** +
**交付通路形状自洽**（脚本变量插值读得出值、Windows 那一步落在真 Windows 机器上且走同一条命令） + 依赖锁 + 后端全套 + **前端产物构建** +
**官网产物构建** + 前端纯函数测试），红则不产出任何文件。
🔴 **v4.1 把门禁从五步长到九步**（四条新判据全部来自"这一步/这一格从来没被验过"：官网构建——补
`src/lib/utils.ts` 之前是 23 条 TS2307、根本跑不出产物；下载链接产地对账；源码被 `.gitignore` 吃掉
（见文首 v4.1 那条根因）；以及"这个包对应哪一次 commit"）。同一条律（跑便宜子集会假绿）第三次兑现。
🔴 **v4.4 长出第十步**：**站内地址必须有真路由**（`web_route_link_gaps`）。它不是"再加一条检查"，
而是 v4.1/v4.2 那两条链接判据**剩下的那一半射程**：指向文件的地址有产物判据管，
指向页面的地址此前**谁也不管**——所以 `/terms`、`/privacy`、`/contact` 能一句红都没有地躺了很久。
⚠️ 两条判据的射程**按最后一段带不带扩展名分家**，不许重叠（重叠=同一个人收到两种相反的修法）。
🔴 **v6.1 长出第十一步**：**交付形状自洽**（`delivery_platform_gaps`）。这一步管的不是"地址有没有落点"，
是**"这个包交到用户手上以后能不能起来"**——而它是这一族里唯一一条 electron-builder **自己不会喊**的：
它退出码 0 就是把整个 `backend/dist` 目录原样塞进包里，不看里面的二进制是谁的。
起点是作者一句「我没有 Windows 电脑，让你打 windows 安装文件你能打出来吗」（明细见文首 v6.1 段）。
它与 P 组那条同族（**退出码 0 不等于 target 真落了文件**），也与本仓那条**存在 ≠ 本次产出**同族。
⚠️ 上面那句"新增的两条文件/仓库级判据放在测试套件之前"同样适用于这一步：它红的时候后面那几步再绿也没有意义——
**测试套件绿不绿都不会让一个错平台的后端起得来**。
🔴 **v6.2 长出第十二步**：**没有「规则说该挡、库里却躺着」的文件**（`tracked_but_ignored_paths`）。
它与上一条（`ignored_source_gaps`，"规则挡住了本该提交的源码"）是同一枚硬币的两面，口径**故意相反**：
那条只看未跟踪的，这条只看已跟踪的。V 组有一条专门钉这个分工——同一批文件不许两处都报
（"同一处红两种病 = 下一个人修错那一个"），也不许两处都不报（那正是当年那条缝）。
这一步的红不只是给打包用的：**把仓推给任何一个远端之前**，这里念出来的每一份凭据都跟着上去，
而私有仓不等于加密。明细与那两份真货见文首 v6.2 段。
🔴 **v6.2 又长出第十三步**：**交付通路形状自洽**（`shell_variable_swallow_gaps` + `windows_workflow_gaps`）。
前十二步都在问"**这台机器**上对不对"，这一步一步问的是"**交给另一台机器去做的那条路**对不对"：
`*.sh` 里 `$name` 紧跟非 ASCII 会被 bash 吃进变量名（**没开 `set -u` 就静默念空**，实测全仓 10 处），
以及凡是要交 Windows 包的那一步必须落在 Windows runner 上、不借 wine/mono、不绕开 `scripts/build-electron.sh`。
⚠️ 它的扫描面是 `git ls-files --cached --others --exclude-standard`——**与镜像、打包真正交出去的那份清单同一个产地**；
只看 index 会漏掉"刚写完还没 add 的那个脚本"，而本口踩的正是这个（脚本带着自己的 bug 跑了两轮，判据一声不响）。
明细、四处平台形状与本口四次变异见文首 v6.2 下半段。
🔴 **v6.3 把第十三步从两格长到九格**：`release_tag_trigger_gaps`（一个 `v*` tag 只能有一条通路接着）+
`workflow_dead_cache_gaps`（写了却不生效的缓存配置）+ `workflow_config_path_gaps`（CI 配置里指向仓内文件的
地址必须有落点）+ `workflow_action_runtime_gaps`（引用的 action 不许停在**实测绑 Node 20** 的那一代）+
`subprocess_locale_decoding_gaps`（把子进程输出当文字读却不写 `encoding=`/`errors=`——它用的是
**这台机器的默认编码**，mac 恒 UTF-8 所以本机照不出，Windows 上是 cp1252）+
`path_key_separator_gaps`（`PurePosixPath(str(...))`：把这台机器的路径形状当 posix 读，
Windows 上的反斜杠会让整串变成一段，"是不是作者资产"当场恒假）+
`ledger_key_shape_gaps`（台账的键必须与机器无关：`str(Windows 的 Path)` 出来的反斜杠会让 64 条债
全读成"新增"，而对着它 `--update` 就把棘轮掏空了）。
七格说的是同一句话：**这一段只在另一台机器上成立**——写它的人看不见，跑它的人不在，
所以它错了也不会在本机留下任何痕迹（连"门禁自己"也算这一段：它自己也是会被换机器的那段代码）。
⇒ 本机唯一能做的，是把它的**地址、形状与写它的人所依据的读数**核一遍（而不是相信配置，也不是相信"我跑过了"）；
而当那个形状在本机**根本产生不出来**时（反斜杠、cp1252），就把另一台机器的条件**搬进来判一次**
（`path_cls=` / `locate=` / `system=` 这类参数只为这件事存在）。
🔴 同一轮还长出一条**读数的规矩**：套件红了不许只念最后三行（`suite_tail()` 按文件归并点名），
因为"156 条压成 2 条"与"三个计数器"这两种读数都让下一次仍然不知道病有几种——
**读数不够 = 轮次不够**。明细与六次 runner 读数见文首 v6.3 段。
⚠️ 新增的两条**文件/仓库级**判据刻意放在测试套件**之前**：它们红的时候，后面那五步绿不绿已经没有意义
（答不出"打包的是哪棵树"、或"别人 clone 出来根本没有这棵树"）。`--lint-only` / `--update`
两种开发动作不受"工作区干净"这条约束（理由与测试都写在 `test_the_two_ledger_modes_are_not_blocked_by_a_dirty_tree`）。
☐ **仍差的一半**：门禁只在**本机**跑过；发布机不急（决策⑤），但"第二个人 clone 出来跑同一条门禁"
还没真做过——本轮的四条判据里有三条正是为那个场景写的，值得在下一次动交付面时补一次跨机实测。
⚠️ **v6.1 之后这一条的形状变硬了一点**：新增那一步读的是**这台机器**（`sys.platform`），
所以同一份门禁在 Windows 机器上会念出相反的读数（那边 `blocked=['macos']`、这边 `blocked=['windows']`）。
这不是缺陷，正是它的用途；但它也意味着**本机那次绿灯不能替另一台机器担保**——
跨机实测时要看的是"两边各自绿在自己的交付上"，不是"两边读数一样"。
✅ **已达成并实测（v3.6）**：门禁**五步全绿**，且整条打包路径在本机跑到底——
`zip` 产出（193,957,953 字节）、`.app` 本机 `open` 得起、**包内后端**应答 `/health`、退出无孤儿。
✅ **"任何人 clone 能复现同一依赖树"（v3.4）**：锁在库里、镜像 `--locked` 用它、门禁核对它与声明同步。
🔬 **干净检出实测过（`git worktree` 从 HEAD 单独检一份，用完即删）**：
  · 锁**在 clone 里**（606343 字节，与工作区那份 `cmp` 逐字节相同）；
  · 在 clone 里 `uv lock --check` ⇒ 退出 **0**（135 个包、44ms，不联网重解析）；
  · 在 clone 里 `uv sync --locked --dry-run` ⇒ 退出 **0**、**"Would install 129 packages"**
    ⇒ 装的集合由锁决定，不是现场解析出来的。
  ⚠️ **这条实测本身还抓出一次假通过**：第一次跑 worktree 时锁**根本不在检出里**——因为我只是
  `git add` 了它、还没 commit，而两条封条（`git ls-files` / `check-ignore --no-index`）查的是**索引**，
  当时全都绿着。⇒ "文件进了索引"与"别人 clone 得到"是两件事；commit 之后重跑才成立（就是上面那组读数）。
  ☐ **仍然差的一半**：以上都在**同一台机器**上做（共享 `~/.cache/uv`）。真正的第二台机器/干净网络
  还没验过——缓存会替我们把"锁里有的包本地拿不到"这类故障兜住。

### L0-5 ☑ 不可逆损失防线：作品备份与容量（本地作品形态下的唯一防线）

**进度（v4.0）**：第一格**静默丢稿**（v3.7）、第二格**撤五处谎**（v3.8）、第三格第一刀**账本读不懂⇒覆盖初稿**
（v3.9）都已交付；v4.0 把第三格剩下的那条 ☐ 拆开实测之后**本格收尾**（☑）：
"退回到某一版"实测**早已交付**（本清单把它错登记成缺口），"整本导出"按三问降 L1，
剩下的真欠账是 7 个无主路径定位器（撤掉 + 补反向封条）。
⇒ 本格从此不再是"功能有没有"，而是"防线有没有被实测钉住"。
（下一格 v4.1 回到 L0-4 交付面：`DownloadPage.tsx` 那三个指向不存在文件的链接，
外加 v4.0 撞出的定价页两个产地——动手前实测又撞出"官网当时根本构建不出来"。）
前两格留下一个共同的读数值得单独记：**作者今天靠自己就能保住稿子**——拷走项目文件夹或
对它做一次 Git 提交，都能把正文、顺序表与版本历史快照一起带走（实测被排除的真实文件数 = 0）。

网关帮不了磁盘故障与误删。而这一格开局的状况更难看一点：**对外承诺了一个不存在的功能**
（v3.8 已全部撤掉，撤的过程见下面那段实测与文首的 v3.8 变化）。

#### v3.5 追加实测（开真人前的下一格，读数先钉住）

- ✅ 三处承诺**全都核实为不存在**（grep 全仓，不是读码印象）：
  `project_manager.py:244-245` 往 `project.json` 写 `auto_backup: True / backup_interval_minutes: 30`
  ——**只有这两处写、全仓零读取方**；`get_backups_dir`（`storage_config.py:150`）与
  `get_exports_dir`（`:182`）——**只有定义、零调用方**（`app/api/` 里也没有任何导出/备份端点）。
  ⚠️ v3.8 补一条同形读数：`get_cache_dir`（`:142`）**也零调用方** ⇒ `.gitignore` 里连
  `.novelai/cache/` 那条都是死规则（三条一起撤）。
- 🔴 ~~**新撞出一条自相矛盾**（比"没实现"更具体）：同一批代码生成的项目里，
  用户 README（`project_manager.py:311-312`）教作者"**定期备份项目**"+"可以使用 Git 进行版本控制"，
  而它同时生成的 `.gitignore`（`:322-323,335`）把 **`.novelai/backups/` 和 `exports/` 排除在 Git 之外**
  ⇒ 作者照着自己写的说明去做，**备份根本进不了版本控制**。~~
  ⇒ **v3.8 实测推翻**：那两条排除的是**根本不会被生成的目录**，真实被排除的文件数 = **0**，
  稿子与版本历史快照都进得了版本库（读数见文首 v3.8 那段）。病灶降级为"**死规则 + 埋雷 + 误导读者**"，
  仍然是要撤的谎，但**不是**"作者的备份会落空"那一种。
- 🔴 还有一处注释**把不存在的链路当成事实来划边界**：`background_tasks.py:80`
  "作品的备份/导出/随手分享都不会把它带出去"——它在约束一个还没有的功能。
  记下来是因为这类句子会诱导下一个人以为那条链存在（本仓反复清的就是这一类）。✅ v3.8 已改成它想说的真事实。
- ✅ **决定这一格形状的好消息**：正文是**普通文件**（~~`project.json` 的 `structure.chapters_dir = "chapters"`~~
  ——v3.8 更正依据：那个键**零读者**，代码用的是常量 `chapter_identity.CHAPTERS_DIR_NAME`；
  实测新建作品盘上就是 `chapters/` + `.novelai/config/`），在项目根、不在 `.novelai/` 里
  ⇒ 作者今天用 Finder 拷走项目文件夹，就等于保住了**稿子本身**
  （版本历史快照也在 `.novelai/chapter_versions/` 下，一并被拷走，且实测**它也进得了 Git**）。
- ⚠️ 但"拷文件夹"**不是全量还原**：跨作品的东西在 SQLite（`~/.novelai/novelai.db`，L0-1 实测过它装着
  `works` / `payments` / `deepseek_calls`）——那部分**带不走也不该由作品目录带**。
  ⇒ 所以本格的次序是：**① 撤掉那三处谎并把"拷走项目目录保的是什么"写清楚**（几乎纯文本，当天能完），
  **② 再谈导出/恢复的功能形状**，**③ 最后才是容量与 GC**（无后台 GC、删章留孤儿、阈值全是"版数"没有字节上限）。
- ✅ **v3.6 留的那条"待实测"已经实测，结论是坏的，并且已经修掉**（读数与修法见文首 v3.7 那段）：
  版本目录写不进时（盘满、权限、路径被挡），`_backup` 那层 `except` 把异常吞成一行 warning，
  `save_content` 照旧覆盖正文 ⇒ **静默丢稿成立**。现在 `_backup` 抛 `VersionBackupFailed`：
  正文一字不写、接口回 409 人话、前端 ⌘S 与防抖都把那句摊到作者眼前。
  判据与封条在 `tests/test_chapter_backup_gate.py`（16 条，14 条变异全杀，含缺陷本体那一条）。

- ✅ **v3.8 交付读数**（同一支探针跑改前/改后各一次：临时作品 + 真 `git init`）：
  改前 `project.json` 的 `settings` = `{"auto_save": true, "auto_backup": true, "backup_interval_minutes": 30, "index_auto_build": true}`，
  改后 = 这一段不存在；`.gitignore` 模板里三条死规则消失。而 `git status --porcelain --ignored`
  两边都是**被排除的真实文件数 = 0**，`chapters/chapter_00001_*.md`、`.novelai/chapters.json`、
  `.novelai/chapter_versions/chapter_00001/{manifest.json, v001_*.md}` 全在"会被带进版本库"那一半里
  ⇒ 撤掉的是死规则，**没有顺手把作者真正能用的那条备份路挡掉**（这一条是"删过头"的反向对照）。
  13 条变异全杀：把 `settings` 段加回来、把 `structure` 段加回来、三条死规则加回来、
  **加一条真能挡住 `chapters/` 的排除**、README 备份段整节不见、退化成"定期备份项目"空话、
  点名路径却不给做法、`.gitignore` 删过头、`settings.json` 又生成出来、扫描面缩小、
  键形状判据放宽、git 的 `!! ` 读法失效、`RETIRED_CONFIG_SECTIONS` 被清空。
- [x] **旧版没保住就不许覆盖正文**（v3.7 交付）：`chapter_store._backup` 抛专用类型
  `VersionBackupFailed`；`/chapters/save`、`/chapters/rename`、`/chapter/rollback`、
  `/chapter/proposals/apply` 共用一处措辞回 `409 reason=version_backup_failed`；
  整任务撤回把它报进 `result.blocked`（不进 `restored`）；采纳被拒时**提案不被消费**；
  前端 `src/lib/saveRejection.ts` + `noteSaveOutcome` 保证"没存成"看得见
- [x] **撤三处谎**（v3.8 交付，动手时又清掉同族第五处）：`project.json` 的 `settings` + `structure` 两段整段删掉
  （9 个键全仓零读者，其中 `auto_backup` / `backup_interval_minutes` 是明写的假承诺）；
  项目 `.gitignore` 模板里 `.novelai/cache/`、`.novelai/backups/`、`exports/` 三条死规则删掉；
  用户 README 把"定期备份项目"换成可操作的事实（拷走这个文件夹 / 一次 Git 提交 = 稿子 + 版本历史，
  带不走的是 `~/.novelai/` 里的账号与跨作品账目）；`background_tasks.py` 那句约束不存在链路的注释改成真事实；
  外加只写不读的 `.novelai/config/settings.json` 整条停掉（连 `StorageConfig.get_settings_path`）。
  封条在 `tests/test_project_structure.py`（四张 `RETIRED_*` 清单 + `.gitignore` 三条死规则 +
  **用真 git 验 README 那句话管不管用** + 四条"守卫自己的守卫"）
- [x] **退回到某一版**（v4.0 实测：这条**早就交付了**，被本清单错登记成缺口）：
  `POST /chapter/rollback` 先把当前正文存成 `pre_rollback` 再写回目标版（顺序就是全部要点——
  反过来做，点错一次就把手上这稿永久丢了）、目标版不删、退回那一版没保住 → 409 人话；
  整任务撤回另有 `rollback-task`（`result.blocked` 那一条见 v3.7）。判据在
  `tests/test_chapter_rollback.py`（16 条）与 `tests/test_change_task_rollback.py`
- [x] **撤掉 7 个无主的路径定位器**（v4.0 交付）：`get_exports_dir` / `get_backups_dir` / `get_cache_dir` /
  `get_outline_dir` / `get_assets_dir` / `get_agent_plans_dir` / `get_l2_errors_dir`——AST 可达性实测
  既无外部调用、也不被任何有主方法引用（`chapter_migrate.py` 搬老目录用的是自己的字面量常量，不受影响）。
  ⚠️ 这里**撤销 v3.8 那条"保留待接"**：`get_exports_dir` 的形状本身就错（导出物落在作品目录里会被作者的
  Git 提交与"拷走文件夹"带上，而作者要的是自己选落点），留着只会诱导下一个人往错位置接。
  封条 `tests/test_project_structure.py::test_every_path_getter_has_an_owner`（反向判据：可达性——
  外部有人调，或被某个有主的方法在本文件内调，才算有主；**注释与字符串里提到名字不算**）
  ＋ `test_the_ownership_rule_itself_is_verified`（合成源码一次验五种形状，含阳性对照）
- [ ] 整本导出 ➳ **v4.0 按"三问"降级到 L1**（不再算不可逆损失防线）：作者保住稿子的路已由 v3.8 实测证明
  （拷走作品目录 / 一次 Git 提交带走正文 + 顺序表 + 版本历史）；导出缺的是"**把稿子交出去**"
  （发给编辑、留一份人质），那是产品功能。界面上也没有导出按钮 ⇒ 不属于"静默错误"。
  触发判据：**作者提出"我要一份能直接交给别人的成品"**，或做对外发布流程时再做；
  届时的形状 = 作者选落点（Electron 保存对话框），不是 `.novelai/exports/`
- [ ] 版本历史两处容量缺口 ➳ **v3.9 按实测降级到 L2**（读数与触发条件见文首 v3.9 那段与 §四）：
  这台机器整份 `~/.novelai` 才 58M，两部在写的作品的版本历史是 **756KB / 292KB**
  （而正文是 80KB / **17.9M**）。字节上限、磁盘空间检查、后台 GC 在这个量级上都不是上线前的真问题；
  "删章不删版本目录"则是 `chapter_store.delete` 里写明的**有意取舍**，从来不是缺口
- [x] **账本坏了不许当没历史**（v3.9 交付）：`_load_manifest` 读不懂时**从快照文件名重建账本**
  （`snapshot_versions_from_names`），版本号不再倒退 ⇒ 不再同名覆盖作者的第一版初稿；
  写快照前若目标文件已存在 ⇒ 抛 `VersionSnapshotCollision`，顺着 v3.7 那条
  `_backup → VersionBackupFailed → 409 人话`的通路拒绝这次保存（**绝不踩掉已有的快照**）；
  manifest 与快照文件都改成**原子落盘**，关掉半截 JSON 这个产地
  （同一目录里的 `chapter_manifest.py:100-109` 早就为此写过注释："非原子写一次崩溃就会留下半截 JSON"）；
  `_backup_refusal_text` 按真因分两句说人话——撞号那句不再叫作者"确认磁盘没满再试一次"
  （同一个号还会再撞，那是错的指引），改成"先把作品文件夹整体拷一份/提交一次"
- ✅ **v3.9 交付读数**（同一支探针跑修前/修后各一次：临时作品存到三版 ⇒ 把 `manifest.json` 截断 ⇒ 再存一次）：
  修前 `读历史=[] ／再存不抛异常／manifest=[(1, 'manual_save')]／被改写的快照文件=['v001_1792397409.md']`；
  修后 `读历史=[(1,''),(2,''),(3,'')] ／再存不抛／manifest=[(1,''),(2,''),(3,''),(4,'manual_save')]
  ／消失的快照=（无）／被改写的快照=（无）` ⇒ **初稿一字未动，且版本面板把捞回来的三版照常列出来**
  （来源显示"未知"，因为重建只认文件名、不读快照内容）。
  封条在 `tests/test_chapter_version_ledger.py`（31 条：纯函数／真盘重建／撞号拒绝／人话分岔／原子落盘形状），
  与 backup_gate、retention、diff 三个既有文件合跑 **84 passed**；全量 **1599 passed**、
  门禁五步全绿（台账仍 185 条）；**15 条变异全杀**
  （m14/m15 打在接口层那句人话上 ⇒ 跑分器这一格起支持多目标文件）。
  ⚠️ 这 15 条里有**两条第一版是"假存活"**，都出自跑分器自己（读数与教训见"验证工具"第十条 (c)）：
  m06 装在 `return` 之后 ⇒ 落了盘却永远不会执行；m11「最后一项 + 1」是**行为等价变异**（读侧已统一升序）
  ⇒ 换成"按数组长度算号"（淘汰留洞时号会退回去踩活着的快照）才被杀掉。
- [ ] 迁移链可用：根迁移 `afae0169b433` **不建业务表**（第一句是 `DROP TABLE IF EXISTS
  outlines_backup`），另有 `add_task_lists_table` / `add_abstract_tables` 两个
  `down_revision = None` 的孤儿（注释写着"请根据实际情况修改"），而 `add_abstract_tables`
  引用了任何迁移都没建过的 `users` 表 ⇒ 全新库上 `alembic upgrade head` 必失败。
  实际建表靠 [`main.py:45`](../backend/app/main.py) 的 `create_all`，且整段包在
  `try/except → logger.warning`（`:71-72`）里 ⇒ **建表失败服务照样起**。
  🔬 **v3.0 追加实测（比上面那句更硬）**：真实开发库 `~/.novelai/novelai.db` 里
  `alembic_version` 表**存在但为空** ⇒ 这台机器上的库**从来没有走过一次 alembic**，
  而 `deepseek_calls` / `payments` / `works` 三张表都在——它们是谁建的？
  答案在版本库里：**commit `9c14225e6`（"合并迁移，角色和分类功能开发"）一次删掉 29 个迁移源码、
  共 1909 行**（`--numstat` 只算 `.py`；那次提交整体是 63 files / -13029，别拿那个数当迁移数），
  其中包括 `create_deepseek_tables.py` / `create_payment_tables.py` /
  `cb40a5e50621_rebuild_works_table….py`，而 `alembic/versions/__pycache__/` 里
  还躺着 **12 个没有对应 `.py` 源码的孤儿 `.pyc`**——那是那次删除留下的痕迹，
  也是"盘上的 schema 与版本库里的迁移链**已经不同源**"的物证。
  ⇒ 这条把 L0-5 从"迁移链不好用"升级成**"盘上的库和仓库里的迁移是两个世界的东西"**：
  任何"照着迁移重建一台空机器"的验收，今天都会在 `create_all` 那一步而不是 alembic 那一步成功，
  而 `create_all` **不建索引之外的历史修补**（`main.py:47-58` 那段手写 `ALTER` 就是补丁的补丁）。
  ⚠️ **两处更正（v3.4 实测）**：现有 8 个迁移文件**是跟踪的**（`git ls-files` = 8）；
  而先前补的那句"~~`.gitignore` 的 `alembic/versions/*.py` 真正会吃掉的是今后新写的迁移~~"**也是错的**——
  那条规则是**根锚定**的，只匹配仓库根的 `alembic/versions/`，本仓迁移在 `backend/alembic/versions/`，
  实测 `git check-ignore backend/alembic/versions/<新文件>.py` 退出 **1**（压根没被忽略）。
  ⇒ 那条规则已于 v3.4 **整条删掉**（它不挡任何东西，只误导读它的人——见 L0-4 那一格）。
  所以本格的真实风险**从来不是"新迁移被吃掉"**，而是上面那句：盘上的库与仓库里的迁移链**不同源**。

**验收**：从一台机器导出的作品，能在另一台空机器上完整打开并读到版本历史。

### L0-6 ☐ 成本与滥用闸门（~~"平台出 key"新增的债~~ ⇒ v3.0：债换了主体，**条目没变少**）

> ⛔ **改判后的读法**：本节标题里"平台出 key"那半不再成立，但**这一节几乎没缩水**——
> 因为后四条治的是"本机任意进程能白拿你的后端"，那与钱从谁的账户出**无关**。
> 真正消失的只有第一条（按用户配额）；**新增的第一条**是"用户 key 的外泄面"（见下面的 b4 与新第 1 条），
> 它与原来那条"平台 key 绝不进分发包"占的是同一个位置、用的是同一组判据。

- [ ] ~~网关侧按用户配额~~ ➳ **v3.0 移出**（平台无成本敞口）。
  ➕ **取而代之的第 1 条：用户自带 key 的外泄面**——它不进日志、不进任何接口出参（含清单）、
  不进作品导出与备份、不进分发包、不进版本库。判据与下面 L0-6 那条"凭据已在版本库里"完全同形，
  只是这次是**用户的东西**，泄露的代价由我们承担成"信任"而不是"账单"。封条做法见 L0-2 新次序的 b4。
- [ ] （原第一条的史料，服务于以后那档订阅模型：日 / 月成本上限 + 用尽后的**明确告知**，不许静默降级）
  今天只有单次会话内的 3 元熔断，且判据读的是 session 粒度内存值
  ➕ **2026-10-14 摸底：配额要读的"订阅"这条链目前整体空转**——
  `get_active_subscription` / `get_subscription_plans` / `PaymentRepository` 三个函数**零读者**，
  `payments.py` 那两个端点在 `frontend-electron` 里**一次都没被调用过**（全仓搜 `payment|subscription`
  只命中无关词）；`get_subscription_plans` 还是个无参静态价目表（不查 user）。
  ⇒ "plan → 额度"不是"接上就能用"：**先要有活着的付费路径，再谈按 plan 限额**。
  所以 3e 的真实前置是"生意链跑通"，而不是配额代码本身——这一条把 L0-6 与 L0-2 第 5 格绑在了一起。
  ⚠️ **v4.2 更新这条读数的三个名字里有一个已经不存在**：`get_subscription_plans` 整条删掉
  （零读者 + 自带第二份价格 + features 写着零实现卖点），价格对外改走 `GET /payment/plans`（只出数字）。
  `get_active_subscription` 与 `PaymentRepository` 仍是零读者 ⇒ **"收了钱解锁什么"这一半还没闭合**（L1-1）。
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
  而 `dynaconf` **不在依赖里**（`grep -c dynaconf pyproject.toml = 0`）⇒ 整个文件不可导入、零读者。
  ⚠️ **v6.2 复核这一份的现状**：盘上不存在、`git ls-files` 零命中、`HEAD` 的树里也没有
  （`git cat-file -e HEAD:backend/app/.env.py` 失败）⇒ **它已经从"当前树"里出去了，只剩历史**。
  上面那句"当日实测确认"读的是当时那棵树，不是今天这棵——别按现在的事实读它。
  **同批实测新增第二份**：`backend/app/.secrets.toml` 同样**已被 git 跟踪**（`git ls-files` 命中），
  文件自己第一行就写着"这个文件不应该提交到版本控制系统"，内含 `OPENAI_API_KEY` / `SECRET_KEY`；
  全仓 grep 无任何代码读它 ⇒ 也是零读者的死文件，但口令是真的。
  处置：删两个文件 + **改掉那两个口令**（git 历史里删不干净）+ 若计划开源需单独评估历史清理。
  放在 L0 不是因为难，是因为**泄露不可逆**。
  ✅ 半边已做：`tests/test_frozen_build_inputs.py` 加了一条"随包目录里不许出现点文件"的封条，
  并验过"顺手把整个 `app/` 随包"这条变异会被它杀掉——**发布包**不会再带上它。
  ✅ **v6.2 把"版本库里那份"这一半也闭掉了**（起因是作者选了 mirror 到 GitHub 这条 Windows 出路，
  推仓之前必须先回答"这棵树里有什么"）：`git rm --cached backend/app/.secrets.toml`（盘上留着，
  本地照常读；根 `.gitignore:295` 那条本来就在，所以从此 `git add -A` 带不走它），并且不再靠点名——
  门禁多了一条对**整份 index** 的判据（`tracked_but_ignored_paths`，V 组 8 条），
  同批还抓出 `backend/build_backend.spec` 被 `*.spec` 命中并已反选修好。
  ⚠️ **仍然欠的两件，这条不许被读成已闭合**：① 那几把 key 的**轮换**（`SECRET_KEY`、`SMTP_PASSWORD`
  是服务商后台的动作，我不能代做）；② 1199 个 commit 的历史里那份**还在**（git 历史删不干净是本条原话）。
  今天实测 gitee 那份是私有的（未登录 403），所以现状是"在一个私有远端里"，不是"公开了"——
  这正是**不能顺手把 mirror 建成 public 仓**的理由。

**验收**：一条"超配额即 429 且网关留痕"的测试；上述三个入口在鉴权开启后返回 401/403；
`grep` 在版本库工作区内不再有凭据字面量。

### L0-7 ◐ 章节写入后 L1 索引永不刷新（L0-1 实测炸出，非打包特有）⇒ v4.9 修完主链，只剩"排查同形问题"那格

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

- [x] ✅ **v4.9 修签名**（`chapter_text=` / `chapter_order=`），并给这条边补了一条**真调 extractor**
  的测试（`tests/test_chapter_index_landing.py`：只 stub LLM 客户端那一层，`refresh_chapter_index`
  → `_ensure_l1` → 真提取器 → 真 L1 落盘全走）。同时钉住**新鲜度**那半边：同一份正文重复保存
  只许提一次，改了正文必须重提（两层 hash 缓存的取舍记在测试里）。
- [x] ✅ **v4.9 把"失败退化成 warning"这一类收口**：通用异常那一支现在也留一条 `index_failed`
  notice（带异常类型名）。理由就是本格的症状本身——"必然抛"与"偶尔抛"在日志里长得一模一样，
  而日志不是作者能看见的通道。**没配 key 仍是另一条**（`index_blocked`）：两支共用一个 op，
  作者会以为再保存一次就好，而再存一百次也不会好。这条归因判据住在 `test_desktop_egress.py`
  （它的主题是凭据归因），新文件不重复钉——两个判据抢同一件事，迟早各判各的。
- [ ] 排查同形问题：其余 `except Exception` + warning 的调用点里，还有没有"必然抛"的边
  （L0-1 的教训是：**必然抛**和**偶尔抛**在日志里长得一模一样）
  ⇒ v4.9 只把**这一条边**变成可见的；其余调用点仍是"坏了只有日志知道"的形状。

**验收**：写一章之后该章的 L1 真的存在；把 extractor 的签名改错会让测试变红。
✅ **v4.9 实测达成**，并跑变异 7 条全杀（`/tmp/mutate_v48.py`）。两条测量教训值得留档：
· **m07 第一版是行为等价变异**：只拆 `_ensure_l1` 那层缓存时，extractor 自己那层照样命中 ⇒ 全绿。
  真回归是"每次保存都重烧一次模型"，它要求**两层一起没**，于是这条改成两段**串联**变异才红
  （等价变异不许用来放弃判据，也不许用来凑数——换的是形状，不是那条判据）。
· **m04 的 expect 名字第一版写错**：我把"两支不许混用"记在 egress 的一条测试上，实测红的是另一条
  （数 `index_blocked` 恰有一句的那条）。变异确实打了红，只是打歪了哪一条我没核实——
  这正是第十条 (c) 要防的："报存活之前先确认它打歪的是哪一条判据"。

### L0-8 ☐ AI 改掉作者资产（大纲/人物/矛盾/伏笔/设定）：看不见、不可复原、还会被陈旧副本盖回去 ⇒ v5.3 两道 + v5.7 第三道防线；v5.8 起只剩一格（读侧说人话），刀 3 两格并入 L1-12

**作者报的原话**：让 AI 重新设计大纲和设定，返回的结果是——**不知道改了什么、新的大纲是什么**。

**为什么排 L0**：分档判据的第 1 条与第 3 条同时命中。**不可逆损失**：非章节文件被整份盖掉之后，
改前那一份在任何地方都不存在；**静默错误**：全链路没有一处会说"这里发生过一次覆盖"。

**证据（读码八处断点，按数据流排）**：
1. **记账单位只有"章"**：提案闸门（`file_tools._review_gate`）第一道就是 `chapter_no is None → return None`，
   既不拦也不记；版本快照 `ChapterVersionManager.save_version` 只在 `chapter_no is not None` 那一支被调用；
   整体撤回、改动卡、采纳/拒绝统计全部以章为坐标。
2. `nonchapter/write` 事件只有 `path/tool/operation/turn/step`——**没有旧值也没有新值**，
   所以它今天唯一能回答的是"AI 一共动过几次设定"（`services/analytics/decisions.py` 的桶计数）。
3. 投影把这一类事件登记成 `_SILENT_EVENTS`（`transcript.py`）——刻意不摊开。
4. 前端唯一的读者是 CLI 统计那条路，界面上没有一处读它。
5. `DRAFT_TOOLS = {write_file, edit_file, create_chapter}` 不含 `json_edit`（AI 改设定最常用的那只手）。
6. `world_bible/.history` **只写不读**：`list_versions/rollback/backup/restore` 四个方法因零调用方被删过，
   而**AI 的路径整个绕过它**——只有作者从面板点保存时才会写一份。
7. prompt 明令"改动过程由系统展示，你不必复述"（`writing-workflow`），而系统恰在此沉默 ⇒ 双向静默。
8. 🔴 附带炸出的第二条真缺陷（这条最贵）：**`WorldBible` 实例缓存不做陈旧检测**。
   `WorldBibleManager._instances` 按项目长期持有实例，六个分区懒加载；AI 直接写盘之后，
   面板下一次 GET 读到的还是内存里那份**旧对象**，作者保存时按它整份盖回去 ⇒
   "AI 改了却看不见"与"我保存了一下 AI 的成果没了"是同一件事的两个面。
   `manager.py` 里那段注释记着"曾有一整套 mtime 变更检测 + `to_context()` 因零调用方被删"——
   **这次它有了真读者**，重新接回来的形状是指纹（见下）。

- [x] ✅ **v5.3 基线：覆盖之前那一份先变成有坐标的落点**。判据只有一个产地
  （`services/world_bible/assets.py`：五个模块 + 对作者说话的名字 + 两种来源），
  三个写盘点（`write_file` / `edit_file` / `json_edit`）共用它——**各写一遍"什么算大纲文件"，
  迟早有一处认得 `outline.json` 而另一处不认得**，那种漏法不报错，只让"改了却连基线都没留"继续静默。
  射程只圈 `.novelai/world_bible/<module>.json` 这一层的五个 JSON，不做模糊包含、不顺手建目录；
   名字带微秒时间戳与 origin，撞名加序号；清理按**文件名**排而不是 `st_mtime`
   （`copy2` 会把来源文件的 mtime 一起带过来 ⇒ 按它排，"作者从外部恢复一份旧版"那一次
   刚落的基线排在最旧、被删掉，而覆盖照样成功）；并且**只清这套机制自己落下的那些**
   （名字里没有 origin 那一段的一律不动 —— 见下面那条只读终验）。
  **存不下就抛、这次覆盖中止**：旧 `_create_version` 把失败吞在 `except` 里，于是"有备份"这件事
  在失败时与成功时长得一模一样——正是本项目判据第 1 条要的形状。中止时回给模型的是一句实话
  （"未改动 X：它是作者资产，而覆盖之前那一份基线存不下…"），不是"写入成功"。
- [x] ✅ **v5.3 陈旧副本：缓存必须是盘上内容的投影**。`WorldBibleStorage.fingerprint(module)`
  （`size + st_mtime_ns`，**禁止在这上面加缓存**）；分区每次被读都登记来源指纹，
  指纹对不上先重读（作者因此能看见 AI 的新版本），`save_module` 落盘前再对一次，
  对不上抛 `AuthorAssetOutOfDate`（**409**，文案是"你手上这一份是旧的，这次保存没有执行，请刷新后重做"），
  写成功之后把自己刚写出去的那一版登记成新来源（否则第二次保存自己跟自己冲突——
  这条"误报会让机制被无视"的反向测试是 `test_a_normal_save_is_never_flagged_as_stale`）。
  **两道各管一件事，不互相替代**：基线管"覆盖了也能复原"，409 管"覆盖根本不发生"。
- [x] ✅ **v5.3 坐标进事实源**：`nonchapter/write` 加 `baseline` 字段（改前那一份的文件名）。
  仍然只有原始事实——不存分类、不存 diff（diff 是两份快照的派生值，谁要展示谁现算）。
  空串把"这个文件不是作者资产"与"新建、没有改前"并成一格，因为对读者二者同义；
  而它**永远不会**以"该有却没有"的形态出现：那种覆盖在落盘前就被中止了，根本没有事件。
  ⚠️ **这句承诺在 v5.4 被实测缩了射程**（原文不改，因为它对**写侧**仍然成立）：
  写侧产出的事件里确实不会出现"该有却没有"，但**读侧要吃的还有刀 1 之前那批没有这个键的事件**
  （真实作品 8/8 条如此）。读口因此分三档而不是两档（`modified` / `no_before` / `unrecorded`），
  详见本文开头 v5.4 那段"只读终验"的第①条。
- [x] ◐ **v5.4 读回入口的一半 + 改动卡（刀 2）**：`WorldBibleStorage.baseline_diff(module, name=None)`
  现算"某一版 ↔ 现在这一版"的逐行差异（复用全仓唯一的 `app/tools/diff.py`，差异从不落盘），
  两个读者共用这一个取数口：界面的作者资产改动卡（`/world-bible/changes/by-task` +
  `/changes/diff`）与模型侧的 `read_asset_version_diff`。
  **还缺的那一半**：`列版本 / 读更早那一版的原文`——`baseline` 省略只给"最近落下的那一版"，
  作者要往回看第三版仍没有入口。留给历史面板（与刀 3 同批），因为它的读者还不存在，
  而"零读者的 API"是本项目反复清点的病灶（`conversation_history` 那四个视图）。
- [x] ✅ **v5.4 交付卡（刀 2）**：作者报的那件事的正面答复是"看得改了什么"。
  形状 = 投影只带 `counts.asset_writes`（射程判据仍住 `assets.py` 一处，界面一律不判射程），
  清单按轮聚合、逐行差异点开才查（与章侧 `by-task`/`flow` 同一族分工）；
  **净基准取本轮第一次落下的那份**，不跟着后续写入换。
  prompt 那句"过程由系统展示、不必复述"也补了条件：作者被追问改动时用
  `read_asset_version_diff` / `read_chapter_version_diff` 取真 diff，不许凭记忆复述。
  **刻意没有的**：撤回按钮。回退一次资产覆盖本身是一次覆盖，要等刀 3 定形（有封条钉住）。
- [x] ◐ **v5.5 409 出得了端点**（原文记的是"三个调用点没写 `except HTTPException: raise`"，
  那是推论；v5.5 按可达性量过：能走到 `save_module` 的端点 `try` 容器 30 个，27 个本来就放行，
  确实只有 `create_power_system` / `create_location` / `adopt` 三个揉成 500）。
  三条都补了原样透传，并加**可达性封条**（成员数钉成 30 + 只认原样透传 + 种子唯一性）：
  新开一条能整份盖写作者资产的路而忘了放行，当场红，而不是等作者拿到一句 500。
  **还欠的那一半**：面板把 409 显示成一句错误文案之后没有动作 —— 作者得自己刷新、
  自己记住刚才改了什么。"刷新并重做"归刀 3（与一键回退同批，因为它要先回答"最新那份读回来之后，
  作者手上那次修改放哪儿"）。
- [x] ✅ **v5.7 第三道防线：读不懂的那一份不许被换掉**。前两道各管"覆盖了能复原"与"陈旧副本不许多写"，
  对**我们自己没读进来**那一种都没有反应（实测读数与三条下落见本文开头 v5.7 那段）。
  这一道的形状与另两道不同：它不在覆盖之后补救，而是让存储层只报事实
  （`AuthorAssetUnreadable`：哪个分区、为什么、文件在哪儿），由唯一的写入口
  `save_module` 在**落盘之前**问盘并拒写。问盘而不是问实例，是因为它要管的就是
  "这个实例从没读过该分区"那一格 —— 上一道防线的盲区正是它的射程。
  误报侧同样钉死：文件不存在（新书第一次落盘）与"读得出来但模型没有那些键"**都不许触发这句拒绝**
  （后者是"无损投影"那一格，两个判据不许抢同一件事）。
  **v5.8 起这一格只剩最后一格：读侧要说人话**（面板此刻把读不懂演成空态，见 v5.7 的"没做的②"，
   那句拒绝目前唯一出口是一条 5 秒 toast）。另一半——**盘上那份数据本身怎么办**
   （`372bf698` 那 6 卷是 AI 发明的结构，模型的三层装不下）——**并入 `L1-12` 的阶段 3**：
   它要先有流程层决定"大纲是谁产出的、该长什么样"，面板才谈得上显示它。

**刀 3 的三个岔路已由作者拍定（2026-10-22，实现依据以这三条为准；v5.8 起排到 `L1-12` 的阶段 3/4）**：
① 大纲面板**按现有模型三层显示**（卷→篇章→情节点，面板补 `volume_id`，**不动数据模型**）；
② 作者资产的回退粒度 = **整份退到某一版**（选时间点写回，写回前先把当前那份也存成基线
 ⇒ 回退本身可再回退；只做"列版本 + 读某一版原文 + 一个回退写端点"，**不引入 JSON 结构化 diff**）；
③ 护栏**维持不拦**：AI 改作者资产先记不拦，先把回退做顺，护栏等真实读数出来再定。
⇒ ① 与上面那半句"盘上那份数据本身怎么办"是同一件事：先解决数据形状分歧，三层显示才有东西可显示。

> ⚠️ **① 那条已被作者本人在 2026-11-03 推翻，上面原文不改写（它是 10-22 当天的拍定记录）**：
> 作者那句是「**旧大纲清理丢弃，不做兼容直接使用新版本**」，数据模型跟着换了 ——
> 三层树 `Volume → Arc → PlotPoint` 连同两个兼容别名整条撤除，换成
> **一条事件队列 + 一张卷的平表**（五格 接/因/写/果/递，只有「写」必填；卷表两格）。
> 所以"面板补 `volume_id`"这个动作**不存在了**（`volume_id` 这一格没了，归属改成事件身上的
> `in_volumes` 标签，可空可多）；而"不动数据模型"那半句正好反了 —— 这一刀动的就是模型。
> ② ③ 两条不受影响（回退粒度与护栏那条与本刀无关，`save_module` 那三道防线一字未动）。
> 落地的形状与判据见 [docs/impact-surface.md](./impact-surface.md) §二十七 与
> `ARCHITECTURE.md` N48 / v2.35；面板那一格**仍只读**（作者定的射程是"本体 + agent 能写"）⇒
> 台账第 29 格：agent 建的大纲待批条目在界面上看得见、点不动。
>
> ⚠️ **同日又被作者的新决定订正一次（画布那一刀，`ARCHITECTURE.md` N50 / v2.37，回执
> [docs/impact-surface.md](./impact-surface.md) §二十八）**：上面那句"面板仍只读 ⇒ 看得见点不动"
> 当日过期。作者把这一格的展示层要成画布（「**用可视化形式展示我们的大纲结构，而不是用大纲适配可视化**」），
> 于是主区新增视图 `outline-canvas`（逐条新建 / 改格 / 拖顺序 / 改归属 / 删除 / 撤销重做），
> ⚠️ **同日又改口一次**（作者：「**画布使用弹窗形式，这样方便用户操作**」）：那一档 `currentView`
> **整条撤掉**、旧容器文件删掉，画布改由面板那枚「画布」按钮开成一扇盖在正文上的窗
> （`OutlineCanvasDialog.tsx`）—— 上面"主区新增视图"那句是当时的记录，留着不改写；
> 判据与四条落法见 [docs/impact-surface.md](./impact-surface.md) §二十九 与 `ARCHITECTURE.md` N51。
> 写侧新开作者面 `POST /api/outline/entry`（四动作，判据产地 `world_bible/outline_edit.py`），
> **第 29 格同日结**（`BibleGrid` 四格→五格，画布节点卡与另四格共用同一枚打标按钮）。
> ⚠️ 三处边界不许读过头：① 作者定的是**加一个视图**，那块 docked 只读面板**仍是只读**（只多一枚「画布」指路）；
> ② 画布的坐标 / 折叠 / 缩放**只进 localStorage，一个字节不进 `outline.json`**（写侧 `_reject_invented`
> 当场拒这类键）；③ 上面 ② ③ 两条拍定（回退粒度、护栏不拦）**不受影响**，`save_module` 那三道防线
> 一字未动 —— 新的条目级通路正是**经过**那三道防线落盘，而不是另开一条绕开它的口。
>
> ⚠️ **同日第三、四次改口（组件化 `ARCHITECTURE.md` N52 / v2.39 + 独立窗口 N53 / v2.40，回执
> [docs/impact-surface.md](./impact-surface.md) §三十 / §三十一）—— 上面那句"开成一扇盖在正文上的窗
> （`OutlineCanvasDialog.tsx`）"当日也过期，且那只文件**已删除**，去找它会扑空**：
> ① **组件化**：`canvas/` 现跑**零项目 import、零本体字面量**，17 只文件重排成 33 只
> （`engine/ store/ nodes/ chrome/ hooks/ styles/` + 根 7），公共 API 按 antd 那一形状
> （受控/非受控两轨 + `classNames` 七槽 + 五个插槽 + `messages`），样式自带一份 CSS + `--oc-*`；
> **视图态落点因此搬家**：产地从组件里的 `canvas/viewStorage.ts`（已删）变成项目侧
> `components/outline/canvasViewStorage.ts`（仍按作品分键、仍只住 `localStorage`）——
> 上面那条 ② 一字未改，改的是"谁去写它"。
> ② **版面第三次改口**：作者「**我预期应该是以一个新窗口来展示大纲画布。这样才有更大更灵活的空间
> 编辑大纲画布**」⇒ 弹窗整条撤，画布住进一只真的 `BrowserWindow`（`src/OutlineCanvasWindow.tsx`，
> 与 `App.tsx` 平级；`main.js` 里 `canvasWindows` 是与 `editorWindows` **分开的第二张表**，
> 一书一画布窗、再点把已有的调到前台；`main.tsx` 在加载那一次读 hash 分叉）。
> ⚠️ 这一扇窗**不认领作品归属、不调 `/api/project/open`**，只取那本书的路径 ⇒
> 后端"当前作品"仍由正文那一侧决定（它若顺手"打开"一次，正文窗口下一次报归属会收到
> `ownedElsewhere`，而它明明一直开着那本书）。
> ③ **两处新边界要说在前面**：撤销栈只活在这扇窗里 —— **窗一关 ⌘Z 撤不到关窗之前的动作**
> （内容不丢，每次编辑逐条落盘；坐标也不丢，卸载那一下追报一次）；`canvas/` 还**没有自己的
> `package.json`**（作者定的是"先留在组件目录做到零 import"，**开源发版那一步照约没动**），
> 而 `.dark .oc-root` 那段接法今天**恒不生效**（全仓没有切 `.dark` class 的代码）——
> 那是插座不是功能，别读成"深色已支持"。
> ⚠️ **同日再续一口（`ARCHITECTURE.md` v2.41 / N54，回执 §三十二）：上面说的"独立窗口"只做到了窗口对象那一半。**
> 作者一句「**画布窗口应该是独立可拖动的**」指出漏的另一半：本应用所有窗口用
> `titleBarStyle: 'hiddenInset'`（系统标题栏被藏掉），而这类应用**必须**自己用 `app-region: drag`
> 声明可拖区域 —— 画布窗口不挂 `App`，拿不到编辑台那条带子（`layout/TabBar.tsx`），于是**开出来推不走**。
> 现在头部那条 `TitleBar` 自己声明 drag（动作组 `no-drag`、给红绿灯让位 70px，那个数与 `TabBar.tsx`
> 由判据对账），`WindowShell` 那两种下落也带着它。⚠️ **这一条没有实测**：作者那两个 `--reload`
> 正听着 18888，我没擅自启动桌面壳 ⇒ "能不能真拖走"请作者亲手拖一把再认账。

**验收**：AI 改过 `outline.json` 之后能读出改前原文（基线内容 == 作者那一版）；
 把基线存失败时三条工具链都必须中止覆盖、盘上不许变；作者拿陈旧副本保存必须 409 且盘上保持 AI 的版本；
 读完就保存（没人动过盘）绝不自冲突；旧格式的备份不许被这条防线清掉；
 **这次 409 必须出得了端点**（v5.5 第六条：不是只在函数层拒绝一次，而是作者真的收到那句"先刷新"）；
 **盘上读不懂的那一份必须一个字节也不动**（v5.7 第七条：包括后端重启之后、以及新书第一次落盘不受影响）。
 ✅ 七条都有测试（`tests/test_asset_baseline.py` 24 条 = v5.3 那 19 条 + v5.5 新增 5 条；
 `tests/test_asset_unreadable.py` 16 条 = v5.7），
 **11 条变异全杀**（`/tmp/mutate_asset_v53.py`：三个写盘点各撤一次基线 / 失败吞成没事 / 清理按 st_mtime /
 清理把旧格式也算进名额 / 读侧退回纯懒加载 / 保存不比对指纹 / 保存后不登记新指纹 /
 事件漏 `baseline` / 判据改模糊包含）。m05 与 m11 各打一条、互不遮盖（撤掉"只清自己落的"那一层时
 只有新加的这条红，按名字排那条照旧绿）——两条判据确实各管一件事，不是同一件事说两遍。
 后两轮的变异各自记在本文开头的版本段里（v5.5 的 7 条 `/tmp/mutate_409_wrapper.py`、
 v5.7 的 11 条 `/tmp/mutate_unreadable_v57.py`），这里不重复展开。
三条测量教训（都是实测，不是推论）：
 · **只读终验推翻了一条推论**：我原以为"名额与清理范围是旧代码就有的行为，不归这一刀管"——
   盘上一看才知道真实作品里躺着 8+2 与 6 个**旧格式**备份（`characters_20260907_103226.json`
   这种没有 origin 的名字），而这条防线每次 AI 覆盖都会落一份，`keep=10` 很快就会把它们挤出去
   （其中一部**恰好已经躺在 10 这个数上**——下一条新基线就会删掉最旧那一份历史）。
   **一道防不可逆损失的防线，自己成了删历史的起因**——这是本项目"实测先怀疑测量与归因"的又一次兑现。
 · **那条探测自己不是只读的**：脚本里我只证明了"我调的函数不写盘"（`asset_module_for` 走
   `create=False`、只 `stat`/`glob`/`read_text`），漏了**导入被测模块本身就有副作用**——
   `app.core.settings` 落 `~/.novelai/project_state.json`、logging 配置写当日日志。
   第一跑之后 `find ~/.novelai -newermt '-10 minutes'` 抓到这两个改动项，改回 `USER_DATA_DIR=$(mktemp -d)`
   （正是 `tests/conftest.py` 干的那件事）再跑，改动项归零才算"只读成立"。
   ⇒ 第九条的完整形状：**只读要证明的是整条进程，不是我以为会写的那几个调用**。
 · 我第一版列举 lookalike 用例时按形状列了 `.history/`、`.bak`、子目录、`creation/` ——
   **那些全被前两道检查（父目录、后缀）先拦住**，模糊包含那条变异打不红它们
   （`/tmp/verify_m09_lesson.py` 实测：撤掉新增那两格后，m09 只红"五个模块认得全"那一条，
   lookalike 那条绿着）。补一个"同目录里的 `outline_v2.json`"才真的打中判据本身。
   ⇒ **变异打不红时先怀疑用例射程，再怀疑判据**（第八条又换了一种形状）。

---

## 三、L1 · 内测可带，公测 / 收费前必须

| # | 项 | 为什么能带着内测 | 升档触发条件 |
|---|---|---|---|
| L1-1 ◐ | **权益判定点**（付费到底解锁什么）——**判定点一半已闭合（v4.12）**：`app/core/entitlements.py` 单点（`FEATURE_PLAN`＋`current_plan()`＋`require_feature`/`check_feature`），66 处挂点覆盖 11 项能力的读写端点；每项能力有 (a) FREE 放行 / (b) 关档位即 403 两条测试且**打同一挂点**（`tests/test_entitlement_gate.py` 24 条）；R 组 4 条判据把"登记表 ↔ `PRICING_CAPABILITIES` ↔ 挂点 ↔ 官网清单"四方同名钉死，并为**放开那天**预钉"翻档位行不动文案=红"。生产语义今天 = 全 FREE（不伤人：付费与许可通路都不存在，见 v4.12 段）。~~现状：`get_active_subscription` 零调用方，全后端无一处 quota/entitlement 判定点~~ ⇒ `get_active_subscription` 这条死查询仍在（判定点没用它——它的去留与 `/payment` 零读者同格，等第 4 步一并判）。**仍开着的后半 = 第 4 步**：第一档收钱（工位买断/年费解锁功能集合）＋定价页能力表按档重列＋条款第 6 节、政策日期同批改 | 内测免费闸门已由机制保证（全 FREE 登记） | 第 3/4 步（Ed25519 许可 + 开收）执行时；改档位不同批改三份对外文本即红（R3） |
| L1-2 ☑ | ~~**金额由客户端决定**：`PaymentCreate.amount: float` 必填无校验，`unified_payment.py:90-92` 只在 `amount == 0` 时才用价目表 ⇒ 可 0.01 元订 enterprise~~ —— **v4.2 闭合**（用户选的下一刀，理由：这条登记时的尺子是"内测不收费"，但它同时是**涉钱 + 静默 + 上线即成立**，而且修法不需要任何产品决策）。拆的是通路不是校验：请求体没有 `amount` 字段、金额只从 `plan_prices()` 取、取不到正数**拒单说人话**（不回落 0）、免费版不进支付链路。封条 `tests/test_payment_amount_origin.py` 20 条、11 条变异全杀，含一条 AST"价格数字只许出现在 `core/settings.py`"（钉**产地数量**） | 已闭合 | — |
| L1-3 ☐ | **按用户成本落库**：账本在进程内存、按 `session_id` 分桶、`end_session` 即 `pop`；`cost_rmb` 只作为数字落进**用户本机**事件流；`deepseek_calls` 表（有 `user_id/tokens_used/cost`）**零写入方** | 用户数个位数，手工看账单撑得住 | 用户数 > 10，或要算毛利 |
| L1-4 ☑ | ~~**幂等实现是错的**：`unified_payment.py:74` 用 `order_id.like(f"%{key}%")`，而订单号是 `AINovel_{key}_{timestamp}` ⇒ 命中的是"任意一次同 key 的历史订单"，且 key 被拼进订单号本身。这不是幂等，是模糊去重~~ —— **v4.3 闭合，且实测比登记时更糟**：官网从来没带这个键，而端点在没带时**自己伪造一个** ⇒ 幂等检查**永远 miss** ⇒ "看起来有防重复，一次也没防住"（双击就是两张可支付订单，重复扣款静默）；命中时又返回空 `payment_url`，前端念成"请稍后再试"（订单其实在，方向相反）。⇒ 键必填且服务端不代生成、形状 `[A-Za-z0-9_-]{8,32}`、查找等值、订单号由 (user,key) 确定性导出（时间戳正是"一键多单"的成因）、命中与并发撞约束都归到 409 并带订单号与状态。封条 `tests/test_payment_idempotency.py` 20 条、12 条变异全杀 | 已闭合 | — |
| L1-5 ☐ | **错误上报 / 崩溃遥测**：grep Sentry/OTel/Prometheus 只命中占位与一句注释（`ErrorBoundary.tsx:58`"这里可以集成"）；Electron 无 `crashReporter`，后端 `on('exit')` 不重启不告知（`backend-manager.js:121-124`），连 `requestSingleInstanceLock` 都没有 | 内测期可靠用户回传本地日志 | 公测：否则"线上到底坏了什么"只能等用户复述 |
| L1-6 ☐ | **审计日志零产出**：`request.state.user` 全仓**只有 1 个读取点、0 个赋值点** ⇒ `audit_middleware.py:103-105` 每个请求都早退 ⇒ `audit_logs` 表恒空。三重死锁另加两条：正则写 `/api/v1/*` 而真实前缀是 `/api`；依赖的 `RequestBodyMiddleware` 已被停用 | 内测无纠纷 | 出纠纷时才发现没有取证面，代价不可逆 ⇒ **建议不要拖** |
| L1-7 ☐ | **配置模板失真**：`backend/.env.example` 六个键名与代码所读不一致（`DATABASE_URL`↔`AINOVEL_SECRET_KEY` 一类）⇒ 照抄即静默降级；`docker/.env.auth.example:29` 填的是**真实微信 AppID**、`:43` 是真实个人邮箱（还被 `deploy-auth.sh:152` 写成默认值）；`docker-compose.prod.yml` 指向不存在的 `frontend/` 与 `nginx/`、并把零消费者的 MinIO 健康检查设成后端启动前置（`pyproject.toml:45` 仍锁 `minio==7.2.15`，`app/` 内 grep minio **零命中**） | 内测走现成的 `deploy-auth.sh` | 任何一次"照文档部署"都会踩 |
| L1-8 ☐ | **S23 外部编辑器改动不产生快照**（`watch_service.py` 只广播不 `save_version`）⇒ 作者在 VSCode 改的那一版不在历史里，回退时消失 | 已登记 P4，桌面单机低频 | **内测者里有人用外部编辑器 ⇒ 立即升档**（这是静默丢稿，正是本项目判据第 1 条的形状） |
| L1-9 ◐ | 前端五颗"呈现与知情"的小钉，**标签那一半已闭合**：✅ `VersionHistoryBar.tsx` 的 `pre_polish`（后端零产地的死标签）已删、缺的 `created` 已补，来源取值从此有一个登记册（`chapter_version_manager.VERSION_SOURCES`）并由 `test_release_gate.py::test_the_chapter_version_source_labels_reconcile_both_ways` **三头对账**——谁产出 ↔ 登记册 ↔ 界面那句人话，多一少一都红，登记册攒尸体也红（变异 6 条全杀，`/tmp/mutate_labels_v49.py`）。⚠️ 边界：第二方向只认**关键字**传参，把 `source` 用位置参数塞进 `save_version` 会绕过它（那是评审/ruff 的射程，不是这条的）。仍开着的三颗：`UserMenu.tsx:112` "设置"按钮按下只关菜单（`// TODO: 打开设置页面`，**全仓唯一一个死按钮**）；`ForeshadowingPanel.tsx:287` 把不可变 `chapter_no` 渲染成"第 N 章"（删过章的书里是错的）；**③全局诊断条降噪**（`ChatPanel.tsx:505` 把 `d.kind` 代码名直接上屏，作者读不懂；且"投影结构缺口"这类作者无从行动的条目也照样弹横幅——v5.0 修好认领、v5.2 把能行动那半搬走之后，剩在里面的全是"过程记录缺格"这一类，但那条横幅仍然以代码名说话）。✅ **②悬句的原地出口 v5.2 闭合**：`unclaimed_user_messages` 一等字段（原文不裁 + 自己的 seq/ts）+ 时间线之后那一格 + 「放回输入框」（判据复用 `planUnsentRestore`，不盖作者正在打的字）。（`source=""` 有兜底显示"未知"，v3.9 账本重建那条路靠的就是它，这一档是对的） | 不阻断主链 | 有非技术内测者时（设置入口尤其：他要配网关地址） |
| L1-10 ☐ | **对外门面文档错位**：根 `README.md` 宣传 8 atomic tools / LangGraph 2 nodes / `ask_user` via `interrupt()` / Writing Rule Engine / `context_assembler.py`——这些全在 `backend-guardrails.md` 的"已消失机制（禁止再写入代码与文档）"清单里 | 内测用户不看 README | 官网或发布页对外可见时 |
| L1-11 ☐ | **整本导出**（把稿子交出去：发给编辑、留一份人质、投稿格式）——原 L0-5 第三条的一半，v4.0 按"三问"降档。实测：后端零链路、`app/api/` 无端点、**界面上也没有导出按钮** ⇒ 它不是"静默错误"，也没有不可逆损失（保住稿子的路已实测：拷走作品目录 / 一次 Git 提交带走正文 + 顺序表 + 版本历史）| 作者自己拷目录就能保住字，交付需求内测期可手工（Markdown 本来就是普通文件） | **作者提出"我要一份能直接交给别人的成品"**，或做对外发布/投稿流程时。届时的形状 = **作者选落点**（Electron 保存对话框），不是 `.novelai/exports/`——那个预留目录连同另六个无主定位器已在 v4.0 撤掉 |
| L1-12 ◐ | **创作流程层缺失：agent 是写手，不是引导者**（v5.8 新开；作者提的新需求，**刀 3 的两格并入本格的阶段 4**）。**为什么不进 L0**：按 §一 三问逐条对——①不可逆损失：没有（地基没引导不会丢字，`L0-8` 的三道防线管的就是这个）；②上线是否成立：装得上跑得起来；③是否静默错误：界面没在说谎，它是**没在说话**。⇒ 它是"这套系统对新手作者有没有用"（`creation-scenarios.md` 的射程），不是"这台机器能不能开起来"。**实测的缺口**（三路只读调研，2026-10-22）：①设定/人物/矛盾**从不进上下文**（`agent_system.json` 的 `[数据文件]` 只列 `tracking/*.md` + `outline.json`；`to_context()` 因零调用方删掉的注释还在 `manager.py`）⇒ "检测设计矛盾"今天物理上不可能；②新书 Phase1-5 的产物（题材定位.md／卷纲／细纲）在 `app/**` **零写入方零 schema 零校验**；③唯一的"缺什么"判据 `detect_gaps` 三条全有病 ⇒ **v5.8 阶段 0 已删**（读数与两条防复活封条见本节末）；④`spawn_subagent` 与主 agent 同工具集、prompt 只差 4 条交互规则、**除测试外零代码主动派发** ⇒ 今天不存在"子 agent 分工"；⑤前端零流程状态机（`CreateWorkDialog.tsx` 原话"可直接开始写作"）。**判据形状（作者已认可的方向）**：不是线性门禁——作者原话"三者相互依赖并行设计"，所以 `readiness` 必须是**一张"此刻缺什么"的读数**，能同时服务"开新书"与"导入续写"（后者地基是反推的），做成 Phase1→2→3 的卡口会把新手卡在第一步。**分五阶段**：**0 ☑** 删 `detect_gaps`（v5.8）；**1 ◐**（v5.9 落了一半）= ✅ `readiness` 纯函数（住 `services/`，**盘上不存这份新状态**，与 `story_state` 是 L1 投影同先例）+ ✅ 真挂进 `_build_dynamic_context` 清单的段（注意 `BUILTIN_SECTIONS` 里 `chapter_context`/`plot_phase` 是注册了没挂载的先例）+ ✅ `[数据文件]` 清单补上那三份路径；**仍欠**：界面那张地基清单（作者 2026-10-23 明确推后："先不做界面"）；**2 ◐**（v6.0 落了一半）= ✅ **三份 JSON 的内容常驻上下文**（这是"设计矛盾检测"的硬前置，已补齐）——预算 设定 1200／人物 600／矛盾 800 按**渲染后字符**标定、截断**如实披露少念几条**、顺序就是盘上原有顺序（`importance` 实测全是默认值，不许假装按重要性筛）、角色的状态镜像那一栏**不念**（那句话的家是 `character_state_section`）、大纲那一格**让路**给 `outline_context_section`；判据住 `readiness.py::DESIGN_SPECS`（变异 12 条全杀，`/tmp/mutate_stage2_v60.py`）。**仍欠**：**设计矛盾检测**（agent 检测、给方向、作者决策）——前置已经在了，下一刀就轮到它；**3 ☐** 大纲层：形状分歧按已拍定的"界面说人话 + 由作者发起一次重写"处理，再谈三层显示；**4 ☐** 作者资产历史面板（列版本 + 读某一版原文 + 整份退到某一版）——原刀 3 那一格**排最后但不取消**：agent 开始大量写设定/人物/矛盾之后，可回退从加分项变成必需；**5 ☐** 解耦三条边（判据出 agent 包 / 14 条正文写入入口 × 3 套防线做成封条 / 那 2 处顶层 `services→tools.diff` 硬环靠下沉 `core/` 断）。**收集信息的通道已定死不许改**：agent 输出问题文本、作者下一轮回话（`runtime.py` 明写"无 interrupt 机制"；`interrupt()`/`ask_user` 在 `backend-guardrails.md` 的"已消失机制，禁止再写入代码与文档"清单里）| 单机作者自己摸索时不阻断任何链路（今天的形状就是"直接让 agent 写"） | **第一个非技术内测者进来**（`L1-9` 的"设置入口"同一触发点）。届时先取读数：他在第一步卡在哪、问了什么、agent 有没有反问 |

---

## 四、L2 · 延后并登记（明确不做，附触发条件）

| 项 | 为什么不做 | 触发条件 |
|---|---|---|
| **版本历史的容量管理**（字节级上限 / 磁盘可用空间检查 / 后台 GC / 删章清版本目录）—— 原 L0-5 第三条，v3.9 降级 | **实测量级**决定，不是印象：这台机器整份 `~/.novelai` 才 **58M**，两部在写的作品的版本历史 **756KB / 292KB**，而正文 **80KB / 17.9M**（正文比历史大两个数量级却没人为它写过上限）。保留曲线本身（分档 + 时间衰减 + 钉住不衰减）已经做对了；再加一套容量管理只会多一处会撒谎的地方。"删章保留版本目录"更是 `chapter_store.delete` 里写明的有意取舍（编号不复用 ⇒ 历史不会被冒名，留着比销毁可挽回） | 单部作品的版本历史 **超过 200MB**，或作者反映 `.novelai/` 被同步盘反复冲突（半截文件的外部产地出现时） |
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

## 桌面交付换介质：GitHub Release → R2 下载源（2026-11-25，作者总体要求）

作者给的因由是一句运维事实：**源码镜像仓是私有仓，它的 Release 存储到了上限**，
所以「打包后传到 release」这条路今天走不通了 ⇒ 定形：**不再发 Release，Actions 打完包直接传到 R2**
（自定义域匿名可读），发布面那个仓从此不再被这条通路写。

### 换的不只是最后一步

`build.publish` 从 `{provider: github, owner, repo, releaseType}` 换成 `{provider: generic, url}`，
连带塌掉了四处：

| 旧的那格 | 现在 |
|---|---|
| `prepare`（在发布面建 tag ref，产地 `ci-ensure-publish-tag.sh`） | **整格删**：对象存储上没有"Release 必须挂在指向该仓 commit 的 ref 上"这回事 |
| 三个 build job 各带 `ELECTRON_BUILDER_PUBLISH: tag ? always : never` + `GH_TOKEN` | **都删**：provider 是 generic 时 electron-builder 只生成索引、不上传（`PublishManager.js` 的 `scheduleUpload` 对 generic 直接 return） |
| `mac-update-index` 独立 job + `gh release upload --clobber` | **并进交付那一格**：合并照旧（`ci-merge-mac-update-yml.mjs`），贴的对象换成下载源 |
| `notes`（`ci-release-notes.sh` 写 Release 正文 + `gh release edit`） | **整格删**，换成 `scripts/ci-r2-publish.mjs` 产 `manifest.json` |

三个 build job 的串行链（`macos needs: windows`、`linux needs: macos`）也拆了。
它当初唯一的理由是"两个 publish 抢同一个 tag、同一个 Release"（v1.0.5 那笔账），
而今天 build job **一个字节都不对外写** ⇒ 该形状不存在了，链子只是白等。
v1.0.9 那笔"mac 的索引格因为一条与它无关的 linux 边被挡掉"的账，也不再可能有：
合并、核对、上传都在同一格，输入与动作在一起。

### 换介质新增的那一格，以及它为什么要单独一格

`ci-r2-publish.mjs` 干四件事，顺序不能换：

1. **从 `latest*.yml` 反推该交出去哪些文件**：`files[].url` 是包，带 `blockMapSize` 的条目旁边还有 `<url>.blockmap`。
   这一步是换介质**新引出来的**——旧形状里 electron-builder 一边写索引一边把它点名的东西都传了，
   两者不会漂；现在"传什么"由我们决定，就需要一个产地。
   ⚠️ 实测漏点：`scripts/build-electron.sh` 写的 `ARTIFACTS.txt` 按**打包目标的扩展名**列产物
   （exe/dmg/zip/AppImage/deb），而 `.blockmap` 不在那个集合里 ⇒ 照旧名单收工会**静默少传全部 blockmap**，
   症状是增量下载红在用户机器上、发布全绿。已把 blockmap 按「包名 + `.blockmap`」补进
   `ci-collect-artifacts.sh` 的搬运，并由 `ci-r2-publish.mjs` 逐个对账（缺 ⇒ 红）。
2. **同名索引只许一份**：两台 mac runner 各写一份是已知的，走合并；别的同名两**都红**——
   下载源上每个名字只有一个位置，"取第一份"正是本仓那条律点过名的错法。
3. **产 `manifest.json`**：文件名 / 大小 / sha256 / 签名读数（按 平台×架构 两维）/ 版本 / tag / 镜像 commit 说明。
   地址是从 `build.publish.url` 推的，不是这里再写一遍。
4. **`--push` 之前先确认这一发有号可记**（tag 必须是 `v<数字>` 形状）。旧形状里这件事由
   GitHub 白送（Release 本身就是把产物挂到某次发布上的挂载点），对象存储上没有那一层，
   `manifest.json` 的 `tag` 就是唯一的记录；空着它 ⇒ 通道上写了一批事后对不上任何发布的东西。
   这里只判形状，号与 `package.json` 对不对仍由 `ci-preflight.sh` 判（不是第二个家）。
5. **传完匿名回读**（不带任何凭据）。为什么还要回读一次：写权限与公开读是两件事，
   桶没开公开读时带签名的请求读起来完全正常，而 `aws s3 cp` 会一路绿。
   ⚠️ 传的时候**不许加 `--acl public-read`**：R2 不支持对象级 ACL，加了只会让人以为权限已经设过。

### 官网那两侧跟着换

- `frontend-web/src/lib/githubRelease.ts` → **`desktopRelease.ts`**：不再问 GitHub API
  （那个 API 的匿名配额 60 次/小时/IP 是旧缓存 TTL 的理由，现在换成清单本身的形状校验 + 换 key 的缓存）。
- `siteLegal.ts::RELEASE_STATUS`：`repo` / `downloadUrl` 两格删掉，换 `manifestUrl`。
  读不到清单时按钮**收成"暂时读不到安装包"**而不是退回一个发布页外链——
  下载源上没有那样一个页面可退，而点下去 404 的按钮比一句实话坏得多。
- 新增一条对账：`test_the_download_page_and_the_installer_point_at_the_same_feed`。
  这笔债在旧形状里挂了很久（仓名在 `package.json` 与 `siteLegal.ts` 各写一遍，没有任何判据核过，
  本文 v6.3 那节自己记着"镜像仓地址不在仓里，本机没有产地可对账"）；
  换介质时两处都变成了同一个 URL，正好补上。

### 判据与门禁的读数（本机）

- R 组 `backend/tests/test_windows_delivery.py`：**83 passed**。
  其中随介质删掉的旧格：`test_ensure_publish_tag_*`、`test_the_preflight_git_fallback_*`（两条，
  git 传输复核问的是 `github.com/<发布面>.git`，R2 侧没有对应物）、`test_the_release_face_*`（三条，
  换成 `test_the_feed_probe_carries_no_credentials` 等）、`test_the_release_notes_*`（三条，换成 manifest 那几条）、
  `test_both_build_jobs_wait_for_the_publish_prep`（换成 `test_the_build_jobs_never_upload_themselves`）、
  `test_the_mac_update_index_waits_for_macos_only`（换成 `test_the_mac_index_merge_lives_where_its_inputs_are`）。
  新增格都做了"在旧代码上会红"的核对（例：只递密钥不递桶名必须红、blockmap 缺席必须红、
  `--push` 缺 tag 必须红——最后这条实测去掉判据后 `aws s3 cp` 真的开始动了）。
- `scripts/release_gate.py`：凭据射程从 `GH_TOKEN|GITHUB_TOKEN|*_PAT` 换成
  `R2_BUCKET|AWS_ACCESS_KEY_ID|AWS_SECRET_ACCESS_KEY|AWS_ENDPOINT_URL`，并且**不再归成一个通道**
  （桶名与密钥不是彼此的 fallback，只配一样时另一样仍是空串）；
  扫描面同时扩到 `*.mjs`（`process.env.X` 这种读法原先一个都看不见）。
  ⚠️ 这两处不改的后果不是红，是**静默空转**：判据还在，射程里已经没有任何东西。
- 门禁全跑（提交之后）：**全绿**；两条 ⚠️ 是既有读数（本机产不出 linux/windows 的可用包、
  下载页已无站点相对链接可核），lint 台账仍是 132。
- `bash -n` / `node --check`：三个 `ci-*.sh` 与三个 `ci-*.mjs` 全过。
- 2026-11-25 作者给了桶与账号之后，预检**在本机对真地址跑了一次**（`bash scripts/ci-preflight.sh`）：
  读到 `https://dl.cosvast.cn/novel/latest.yml` → **HTTP 404**，回话正文是 R2 自己那页
  「Object not found … does not exist **or is not publicly accessible**」
  ⇒ 这一眼同时改掉了一条判据：原先 404 分支只念"域名指到了桶"，可**指错地方的 404 长得一样**
  （隔壁 `cosvast.cn/<野路径>` 回的是 403，同一个 zone 下两种形状都撞见过），
  所以现在认的是那句话而不是状态码（`test_the_preflight_reads_the_feed_anonymously` 加了这一格，
  去掉判据后它会红）。

### 还欠的外部前提（都不是代码能解决的）

- [x] ~~在 Cloudflare 上建桶~~ ⇒ 作者已建 **`novel-release`**（账号 `7c63b8ba…3eb5`）；
- [x] ~~绑自定义域~~ ⇒ `dl.cosvast.cn` 已接到 R2：**2026-11-25 匿名读到的是 R2 自己的 404 页**，
      而不是 Cloudflare 的边缘错误页（这是"域名接对了地方"的证据）；
- [ ] **公开读是否开到位**：今天这一眼**证不了** —— R2 那句 404 原话同时涵盖"对象不存在"与
      "不公开"两种可能，桶名到底是不是 `novel-release` 匿名也读不出来。它由传完那一次回读定；
      在此之前可以在面板上核两件事：桶的 Settings → Public R2 自定义域列着 `dl.cosvast.cn`，
      且"公开访问"是 Allowed；
- [x] ~~在本仓配 secrets 与 vars~~ ⇒ 2026-11-26 用 `gh variable list` / `gh secret list` 读到：
      repository 层的 **Variables** 有 `R2_BUCKET=novel-release`（变量的值 GitHub 是明文给的，
      所以核对到的是**值**而不只是名字 —— 与 `build.publish.url` 指的是同一个桶），
      **Secrets** 有 `R2_ACCESS_KEY_ID`／`R2_SECRET_ACCESS_KEY`／`R2_ENDPOINT`（值不可读）。
      这颗仓的 environments 是空数组 ⇒ "配到 environment 层"那一档在这儿不可能发生。
      ⚠️ 仍欠两格：`R2_ENDPOINT` 的**值**对不对（账号 ID 错一位就写到别处去）与"公开读开没开"，
      都只有 runner 上那一发能定 —— 而它今天起不来（下面两条）；
- [ ] 删旧的 Release 资产（作者原决定：**腾上限，不留兼容**）。⚠️ 2026-11-26 真读回来之后这条**要改**：
      到上限的是**私有仓 `Harrison-Yuan/NovelAI`**，而它现在 `releases` 已经是 **0 发**（作者删过了）；
      还挂着 **5 发（约 4.3 GB）的是公开产物面 `Harrison-Yuan/NovelAI-public`**，那一份**不计入私有仓额度**。
      ⇒ 腾上限这个动因已经满足，**整面删掉换不来空间**，只会把老用户最后一处更新来源也拆掉。
      反建议（与下面"半套 v1.2.0"那一格合起来看）：**留 4 删 1** —— 只删 `v1.2.0` 那一发，
      因为它是半套（mac 索引缺 arm64、linux 整个不在），而其余 4 发的索引是齐的。
- [ ] ⚠️ 对外沟通的名单比原先写的更大（2026-11-26 实测）：收不到下一次自动更新的**不只是 1.0.x**，
      还包括**已经升上 1.2.0 的 Windows 用户与 mac-x64 用户** —— 他们身上的 `app-update.yml`
      指着 GitHub 面，而新内容只会上 R2 ⇒ 这批人同样要手动重装一次；
- [ ] **GitHub Actions 的 hosted runner 现在一个都起不来**（2026-11-26 实测：`workflow_dispatch`
      那一发四个 build job 全在 5 秒内 `failure`、**steps 为空**，annotation 原文是
      「The job was not started because recent account payments have failed or your spending
      limit needs to be increased. Please check the 'Billing & plans' section」）⇒ 病因在账户
      付费/消费限额，不在这棵树；**这条不修，本节所有"只有 runner 上那次匿名回读兜得住"的对账
      都还没有落点**。作者给的 billing 面板读数：Free 计划，**Compute `$12.00/$12.00`（2000 分钟）、
      Actions storage `0.5 GB/0.5 GB`，两条都 100%**，`Billable usage $0`（被折扣盖住），
      下一个重置在 5 天后 ⇒ 定形为**等 2026-12-01 额度重置**，不充值。
      ⚠️ 顺带给 `v1.2.0` 那一发（2026-11-23，mac-arm64 两秒红、后面三格 skipped、
      6 秒整发失败）记一笔：它的 runner 日志今天已读不到（GitHub 回 `BlobNotFound`），
      而形状与今天这一发一模一样 ⇒ **高度疑似同因，但没有 annotation 原文作证，所以算未证**；
- [x] ~~清 artifact 与加保留期~~ ⇒ 2026-11-26 做完：那颗仓上 **14 个旧 artifact（4.76 GB）
      全部删除**（成品都在发行面，中间产物删了不影响任何东西；删后 `total_count=0`），
      并给 windows / macos / linux 三处 `upload-artifact` 加 **`retention-days: 1`**
      （默认 90 天 ⇒ 一发两三百 MB，几发就把 0.5 GB 配额顶满；`published-manifest` 只有几 KB
      且是给人事后核的，不收）。判据：`test_the_big_artifacts_do_not_outlive_the_run`
      （按 job 段找 `retention-days`，必须在 1..3；去掉实测会红）。
- [ ] ⚠️ **GitHub 面上现在躺着一发"半套 v1.2.0"**（2026-11-26 匿名读到，不是推论）：
      `published_at=2026-11-23T09:18:55Z`、5 个 Release 里它占 649 MB，其中
      `latest.yml` 只列 `NovelAI-Setup-1.2.0-win-x64.exe`，`latest-mac.yml` 只列 mac-**x64** 的 zip/dmg，
      而**没有 `latest-linux.yml`** —— 那一发的 arm64 与 Linux 两格都没跑完（旧形状里每个平台各自 publish，
      于是"半套索引"照样能贴出去。这正是新形状把对外动作收成最后一格要根除的东西，它有活样本了）。
      两个后果：① mac 的 **arm64** 用户读到的那份 `latest-mac.yml` 里**没有 arm64 的文件**，
       而 1.2.0 号又比他们手上的大 —— 症状取决于 updater 选文件那一步（报"找不到文件"，
       还是按名字挑到 x64），**本机没有实测，所以只登记这个洞**；
       ② **"挪 `v1.2.0` 那颗 tag 再发一次"作废** —— 挪完之后 `1.2.0` 这个号在两处对应两批不同的文件
       （GitHub 面那半套 + R2 面那套完整），是"两个家"律点名的形状 ⇒ 第一发 R2 要抬号（`1.2.1` 起）。
       **已抬**：2026-11-26 `frontend-electron/package.json` = `1.2.1`（版本号的产地只有这一处），
       GitHub 面上那发 `v1.2.0` 与镜像仓上那颗 tag 都**原样不动**。
       最小修法（作者点头才做）：**只删 GitHub 面上的 `v1.2.0` 那一发**，让 `latest` 退回 `v1.1.0`
       （那一发的 mac 索引两架构齐全、linux 也在）；其余 4 发留着当旧装机的更新来源。
      📌 **这一条同时是本口的一句更正**：我在定形那一问里写过"v1.2.0 从没发出去过"，
       那是从"6 秒红的那一发 run"**推**出来的，没去读公开面；作者据这句错话点了"挪 tag"这个选项。
       "没有"与"读不到"要分两档这条律对本口自己同样生效 —— 读不到日志不等于没有发过。
- [ ] 真 runner 上跑一次 `workflow_dispatch`（不 `--push`，只验核对、清单，以及第 3 段那四行
      凭据读数），再打 tag 发第一发；
- [x] ~~`RELEASE_PAT` 这个 secret 可以删了~~ ⇒ 作者已删（2026-11-26 `gh secret list` 里已无此名；
      R 组有一条判据钉着"CI 的可执行部分里不许出现这个名字"）。同一份列表也确认了：
      **签名那几样（`WIN_CSC_LINK` / `MAC_CSC_*`）都没配** ⇒ 第一发是未签名内测包，
      `manifest.json` 里签名读数会写"未签"，官网那句措辞由这份读数决定（不是我们替它写的）；

### 边界：哪些是我本机验到的，哪些只是推论

- 验到的：`ci-r2-publish.mjs` 对一棵造出来的四平台产物树跑通（13 个文件、sha256 与真文件逐一对得上、
  三种索引都在清单里、签名读数按两维分开）；合并脚本换用共享解析器后行为不变（原判据全绿）；
  预检的匿名读数六种出口各撞一次（R 组：200 是索引／200 不是索引／403／404 且是 R2 的话／
  404 但不是 R2 的话／连不上）。
- 也验到了：**新通路已经在镜像仓上**（2026-11-26 `main = 89a210937` ↔ 源仓 `76c06386a`，
  dry-run 先核过 836 个文件逐字节相同），tag 未动（`v1.2.0` 仍指着 11-23 那棵树）。
  所以下一次 dispatch 跑的就是这份新形状 —— 而它今天起不来，因为 runner 起不来（见上面的前提）。
- **没验到的**：真 R2 桶的公开读行为（`dl.cosvast.cn` 已接到 R2 这一点今天有了读数，
  可"接到的是不是 `novel-release` 这个桶"与"公开读开没开"匿名都读不出来 —— 那句 404 自己就把
  两种可能写在一句话里）、`aws s3 cp` 对 R2 endpoint 的实际表现、
  以及 `--publish never` 之下 electron-builder 到底写不写 `latest*.yml`
  —— 那一条我读的是 25.1.8 的源码（`artifactCreatedWithoutExplicitPublishConfig` 里
  生成索引只看产物自己的 `isWriteUpdateInfo`，不看 publish 模式），**是读码不是实测**。
  万一读错，红的落点是 `ci-collect-artifacts.sh` 那句「tag 触发却没有 latest*.yml」，
  所以它不会长成"静静少一份元数据"；但第一发 tag 之前这一条仍应算推论。

## 附：本文的事实来源与置信度

| 类别 | 范围 | 备注 |
|---|---|---|
| **已跑过冻结产物实测**（本文最硬的一档，2026-10-13） | L0-1 实测记录里的每一条读数：启动耗时与 `/health`、27 个工具注册、`/docs` `/redoc` `/openapi.json` 全 200 与 116 条路径、`deepseek-v4-flash 的 API Key 未配置` 这条 500、建作品/建章后盘上落的文件、`story_state` 那两行 warning（⇒ L0-7），以及四条打包链缺陷的原始异常文本 | 直接 `backend/dist/novelai-backend/novelai-backend` 起进程 + curl，非推演 |
| **已把后端活路由表整份 dump 出来对过**（v4.5，本文最硬的一档之二） | `/api/users/*` 与 `/api/auth/oauth/*` **一条都不存在**（前端却有 6 条地址打向它们）；`/api/auth/wechat/{qrcode,status/{session_id},bind/qrcode,callback}` 四条都在 ⇒ 微信轮询那条是活的、回调页那条是死的；本机环境里 `LANGCHAIN_TRACING_V2=true` 且 key 非空（v4.6 复核：这条通路追踪不到任何东西，已整条删除） | 直接 `from app.main import app; {r.path for r in app.routes}`，不是读 `router.py` 猜的 |
| **已逐条读码复核**（可直接据此动工） | 第〇节四条决策的后果清单、L0 各项引用的行号，以及：模型调用出口唯一（`llm/factory.py:50`，8 个调用点、1 处构造 vendor client）/ 零调用方 / 零 importer / 无图标文件 / 无 `electron-updater` / 无限流 / `request.state.user` 无赋值点 / `.env.py` 凭据在库 / `.secrets.toml` 凭据在库（L0-1 当日新增）/ `uv.lock` 曾未跟踪（v3.4 已入库并进门禁核对）/ 8 个迁移已跟踪 / `DEEPSEEK_API_KEY` 唯一来源 / **本地双进程里"谁在调用"两侧的不同**（桌面抹平成镜像用户、网关真分辨 `user=2`/`user=3`）/ **真实库 `alembic_version` 为空 + 12 个孤儿 `.pyc` + `9c14225e6` 删掉 29 个迁移源码** | 读码 + grep + `git ls-files` 实测 |
| **代码推论，未实测** | ① 从 Finder 双击裸产物会开一个 Terminal 窗口（`console=True` 的后果；正常交付路径碰不到）；② 装到一台**干净机器**上的表现（本机有 `.venv`、有 `backend/.env`，二者都可能兜住本会暴露的问题）；③ Electron 全量包（`scripts/build-electron.sh`）与 Agent WS 主链——L0-1 只验到后端产物 + REST 层 | 保持"推论"身份，不当事实用 |
| **三路调研给出、我未逐条复核** | 端点鉴权覆盖面计数（135 端点中 46 个业务端点裸奔、8 个文件里 `current_user` 是死变量）、支付 provider 横跨两套 SDK 的方法形状、`WeChatPay` 默认兜底成 `WeChatPayMock`、`is_admin` 无任何置位路径（⇒ 系统产生不出管理员）、`audit` 三处死锁中的正则失配那条、社区与内容上云通道的排查结论 | **动工到相关项时先复核再改** |
| **已更正的事实错误** | ① 上一轮口头汇报说"迁移文件与 `build_backend.spec` 不在版本库里"——**错了**，两者均已跟踪；当时补的"真实风险是忽略规则会吃掉**今后**新增的迁移"**这句于 v3.4 实测也错了**（见 ①-c），一句错话补两次才补对。①-b **但那条表述仍然只说中了一半**（v3.0 实测补上）：链子的破损**不是将来的风险，是已经发生的事实**——`9c14225e6` 一次删掉 31 个迁移文件，真实库的 `alembic_version` 是空表。"今后会被吃掉"读起来像预防性提醒，实际是补记一条已经爆过的债。①-c **v3.4 实测**：那条 `.gitignore` 规则是**根锚定**的，本仓迁移在 `backend/alembic/versions/`，从来没被它吃过（`git check-ignore` 探针退出 1、8 个迁移在库）⇒ 规则已整条删除。同形错误第三次出现在 `uv.lock` 上：它**真的**被 `.gitignore` 吃掉了（`git ls-files` = 0），这次不是推论而是实测，v3.4 已入库 + 进门禁。② "审计已挂中间件"的表述掩盖了它零产出。③ 本文 v1.0 把 L0-1 的验收写成"不产出代码"——实测第一天就改了四处代码；正确的形状是"**L0-1 是唯一能给 L0-2～L0-7 定性的项，所以它有权要求动代码**"，已按实测改写。④ **v3.3**：本格写着"测试资产不缺，缺的是强制它通过的地方"——实测**检查本身就是红的**（ruff 233 / eslint 150 含 5 errors），所以缺的还包括一条能过的基线；已按"台账棘轮"重写 L0-4。⑤ **v4.4**：v4.2 扫出的"favicon 指向 `/src/assets/logo.svg` ⇒ 生产构建取不到图标"是**推论冒充事实**——真跑一次 `pnpm run build` 看到 `dist/assets/logo-DwSJqo9i.svg` 与改写后的 `<link rel="icon">` ⇒ 图标一直有产地。同形错误第四次，这次错在**把"门禁看不见"读成"没有"**（与"没人走的通路等于没有那条通路"是同一句话的反面：判据射程之外不等于不存在，动手之前先跑一次真的构建）。⑥ **v4.6**：v4.4 我在**隐私政策正文**里写"部署方可以启用 LangSmith，一旦启用模型的完整请求与响应会被送到该服务留存"——实测证明这条通路**追踪不到任何东西**（全仓零 `langchain`/`langgraph` import，`get_current_run_tree()` 恒为 None ⇒ 它只打印一句"已启用"）。同形错误第五次，也是**最贵的一次**：前四次都写在本文里，这次写在**对用户生效的那页**上；病根仍是同一条——**引用了一个看起来存在的机制，而没有去读它的消费者**，只是这次"机制"在依赖里、"消费者"是零。已整条删除（模块 + 依赖 + 模板 + 政策那句），并补上 M 组两条判据把"对外清单 ↔ 代码产地"钉成双向对账 | ①② 同形：**引用了一个看起来存在的机制，而没有去读它的消费者**（§6.11 起反复清理的那一类）；③ 是**预判不足**：把"测量"写成了不产代码的项，而测量本身就是为了动工 |
