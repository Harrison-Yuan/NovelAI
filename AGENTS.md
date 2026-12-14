# AGENTS.md

NovelAI：单核 Agent + 原子工具的网文创作引擎（FastAPI + React + Electron + PyInstaller 后端）。

这份文件写**必须这样做**。为什么这样做，在台账里：`ARCHITECTURE.md` §8.2（每条都带现跑读数）；
产品内 agent（写小说那个）的行为约定在 [docs/agent-rules.md](./docs/agent-rules.md)；
开发者分层与契约在 [docs/backend-guardrails.md](./docs/backend-guardrails.md)。
**三份分工不许混**：这里只放禁令与射程，不放推导。

## Hard rules

- **凭据不落盘、不进日志、不入仓。** 只在 env 或镜像仓的 secrets/vars；不许在 CI 可执行部分硬写域名或桶名
  （`build.publish.url` 是地址的唯一产地）。产地：[docs/launch-checklist.md](./docs/launch-checklist.md)、`scripts/publish-local.sh` 文件头。

- **Python 一律用 `backend/.venv` 的解释器。** 系统 python 没有本仓依赖，跑起来的绿是假的。
  产地：`scripts/release_gate.py::venv_python`、`scripts/build-electron.sh` 第 59–66 行。

- **一次产出只有一个产地。** 价格只由 `plan_prices()` 回答、更新地址只由 `build.publish.url` 回答、
  架构期望值只由 `SIGNING.json` 回答；任何"第二个家"都要先删掉旧的那个。
  判据：`test_the_download_page_and_the_installer_point_at_the_same_feed`（2026-12-14 起官网源码
  不在本仓，这条要 `NOVELAI_WEB_ROOT=<官网 checkout>` 才跑得起来，否则 skip 并写明"判不了"）。

- **派生层只可由正文重算，工具不许直写。** `indexes/**`、`chapters.json` 是投影；手改一格，
  `read_story_state` 立刻当真，模型会照着一条作者没写过的剧情往下写。
  产地：`app/tools/atomic/file_tools.py` 的 `INDEXES_READONLY_REASON` + `_write_boundary_guard`（三个写盘点共用一句话）。

- **作者的书只读；写侧试验走系统临时目录。** 不代笔改他项目里的任何文件，也不"顺手清理"他的空壳卡。
  产地：台账 N48 / N49 / N72⑥ / N73⑦；写边界表见 [docs/impact-surface.md](./docs/impact-surface.md) §五。

- **不许对模型或作者说没有凭据的话。** 三档归因里没有一档能证明"作者动过手"，就不许那样措辞；
  要动作的那一句可以留，归属断言必须删。产地：台账 N65；判据：`tests/test_rejection_ledger_section.py`。

- **发布门禁没有跳过开关。** 红了就修，不许加 `--skip`、不许注释掉、不许换便宜子集。
  产地：`scripts/build-electron.sh` 第 110 行（原文："门禁的价值恰恰只在赶工的时候，有开关就等于没有"）。

- **推出去的那一发不许 amend，只许新起一发。** 门禁要的只是工作区干净，新起一发同样满足。
  触发形状：`behind 1` + `ahead N` + 两发同标题同父 = 自己 amend 过。收法 `git push --force-with-lease`，不用 `pull`。
  产地：台账 N75。

- **台账每行恰好 5 枚未转义竖线、`**` 成对；不写"判据 N 条"这类计数。**
  插行走一次性脚本自检（现算竖线与粗体数再落笔），别用编辑工具硬撞几千字的长行。
  产地：[docs/outline-v3-spec.md](./docs/outline-v3-spec.md) §十五 第 4 条。

- **环境事实不进判据。** 沙箱边界、这台机器缺什么、盘上有没有 aws —— 写进台账的带日期读数里，
  不写成测试。硬判会红在每台正常机器上。产地：台账 N74「同日续 2」。

## 命令

```bash
# 后端（唯一入口：backend/.venv）
cd backend && .venv/bin/python -m pytest -q -rsf -p no:randomly

# 发布门禁（会自己跑后端全套 + 前端构建 + lint 台账 + 交付通路形状；不需要手动再跑一遍）
python scripts/release_gate.py

# 本机打包交付（默认 dry-run，一个字节都不发；--push 才真传，且要在作者自己的终端跑）
bash scripts/publish-local.sh

# 界面快照（离屏渲染成 PNG，不碰作者的书；有 Electron 的机器都能跑，CI 上只要一块软件光栅）
cd frontend-electron && pnpm build && pnpm snapshot /tmp/novelai-shots --demo
```

## 改文档时

- **结清一条台账**：把全文搬进 [docs/architecture-ledger-archive.md](./docs/architecture-ledger-archive.md) 的主表只留一行，
  原话不改写，新增读数用【日期 + 续】往后挂。
- **推翻先前的判断**：不要改写原话，在后面挂一句"当日推翻/订正"并写清新读数 —— 历史本身就是证据。
- **文档里的数字（版本号、端口、路径）会过期**：能指向产地就指路，不复制第二份。
