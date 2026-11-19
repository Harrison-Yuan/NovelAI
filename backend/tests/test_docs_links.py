"""**文档不许指向不存在的东西**（§二十一 / N42）。

为什么单开一族而不是并进 `test_module_imports.py`：那一族钉的是"某个模块必须 import 不上"，
判据本体在 **Python 的 import 系统**上；这一族钉的是"一条链接点过去有没有东西"，
判据本体在 **md 文本的链接语法**上。两类空转的形状不同（前者怕"整包炸掉冒充 import 不上"，
后者怕"扫描根没覆盖 / 正则抓不到链接"），合在一起会让其中一类的正例替另一类空转说谎。

产地凭据（全部现跑，2026-11-02）：
- `git ls-files '*.md'` 现数 **30** 个自有 md；同一时刻不带排除清单地 `rglob` 会扫到 **4791** 个 ——
  差额几乎全是 `deepseek-harness/`（另一个项目的落地目录，被 `.gitignore` 忽略）；打包产物
  （`frontend-electron/dist-electron/**/AINovel Editor.app/…/_internal/**`、`backend/dist/**`）
  另由 `dist-electron` 与 `_internal` 两条排除项**互为兜底**挡住（实测只摘掉其中任一项，集合仍是 30）。
  ⇒ 扫描根必须带排除清单，而 30 / 4791 这两个数就是它失效时的报警下界与上界。
- 订正前全仓 md 的内联相对链接：**活 125 条、外链 60 条、死 21 条**（分布在 3 个文件：
  `backend/README.md` 14、`docs/launch-checklist.md` 4、`backend/scripts/README.md` 3）。
  形态只有这三种（无目录链接、无相对图片、无引用式 `[x]: url`、无页内锚点、代码块内 0 处）
  ⇒ 所以这条判据**不实现**任何今天用不上的跳过分支（无实测的豁免 = 契约 37 那条"断言放行其实什么都没断言"）。

豁免只有一种，且必须**同行就地声明**：历史流水账（`docs/launch-checklist.md`）里那些链接指的是
**当时**的产地，文件后来没了。按本仓规矩历史读数不许改写、也不许删（删掉就没人知道它曾存在），
所以合法形状是「链接留着 + 同一行一句 ⚠️ 说明它已不在」。⚠️ 这条豁免不是"带 ⚠️ 就行"的空话：
`test_the_marked_exception_is_the_only_way_to_be_exempt` 会验"没带 ⚠️ 的必红、带 ⚠️ 的必不红"两头。
"""
import os
import re
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

#: 打包产物与外来目录（凭据见模块文档串：不排除它们会扫到 4832 个 md 而不是 30 个）
SKIP_PARTS = {
    ".git", ".venv", "node_modules", "__pycache__", ".pytest_cache", ".history",
    ".novelai", ".trae", "dist", "dist-electron", "build", "deepseek-harness",
    "_internal", "ai_detection_samples",
}

#: 内联链接 `[text](target)`，允许 `!` 前缀（图片）。锚点部分剥掉再判存在性。
INLINE_LINK = re.compile(r"!?\[[^\]]*\]\(\s*<?([^)\s>]+)>?(?:#[^)]*)?\)")
EXTERNAL = ("http://", "https://", "mailto:", "file://", "data:")


def _own_md_files():
    """从仓库根走一遍，**进目录之前先剪枝**（不是 rglob 完再过滤）。

    ⚠️ 第一版写成 `REPO_ROOT.rglob("*.md")` 再按 `SKIP_PARTS` 筛 —— 读数一样是 30，
    但它要把 `deepseek-harness/` 那四千多个文件全遍历一遍，单这一条判据实测 **27 秒**
    （判据慢不是小事：慢到没人愿意跑，就等于这条尺子不在场）。剪枝后同一集合 <1 秒。
    """
    out = []
    for dirpath, dirnames, filenames in os.walk(REPO_ROOT):
        dirnames[:] = sorted(d for d in dirnames if d not in SKIP_PARTS)
        for name in filenames:
            if name.endswith(".md"):
                out.append(Path(dirpath) / name)
    return sorted(out)


def _dead_links(text: str, base: Path):
    """纯函数：一份 md 的内容 + 它所在的目录 → 指向不存在目标的相对链接（行号，目标）。

    抽成纯函数是为了能让判据**喂人造样本**（扫描器自己要有正例，不然"零死链"
    可能只是"一条链接都没抓到"）。
    """
    dead = []
    for lineno, line in enumerate(text.splitlines(), 1):
        for m in INLINE_LINK.finditer(line):
            tgt = m.group(1)
            if tgt.startswith(EXTERNAL) or tgt.startswith("#"):
                continue
            if not (base / tgt).resolve().exists():
                dead.append((lineno, tgt))
    return dead


def test_the_markdown_root_is_the_one_we_think_it_is():
    """尺子要有正例（第一条）：扫描根必须真扫到自有文档，且数量落在实测那一档。

    三个现跑读数（2026-11-02，别改成本仓没有的漂亮数字）：
    - 排除清单生效：**30** 个自有 md（含 12 份写作料 `writing_references/*.md` —— 它们是给模型读的，
      长出一条死链同样要红，所以留在射程内）；
    - 只摘掉 `deepseek-harness` 一项：**4791** 个（另一个项目落地在这里的目录，被 `.gitignore` 忽略）；
    - 只摘掉 `dist-electron` 或只摘掉 `_internal`：**仍是 30** —— 打包产物那两条排除项**互为兜底**
      （`.app/Contents/Resources/backend/_internal/**` 同时带着两个路径段），这不是冗余错误，
      而是这一族目录的形状，别指望"摘掉一项就会撞界"。
    ⇒ 下界 25 兜"扫描根指错 ⇒ 集合空转"，上界 45 兜"外来目录/产物混进来"；
      中间 15 个的空隙是给新增文档留的，超过就该重数一次产地而不是放宽尺子。
    """
    files = _own_md_files()
    assert 25 <= len(files) <= 45, (
        f"扫到 {len(files)} 个 md：少于 25 说明扫描根指错了（这条判据会空转），"
        f"多于 45 说明外来目录或打包产物混进来了（实测自有 30、少排 deepseek-harness 是 4791）"
    )
    # 再钉一条真产地在清单里，防止"数量对但集合不对"
    for must in ["ARCHITECTURE.md", "backend/README.md", "backend/scripts/README.md", "docs/impact-surface.md"]:
        assert (REPO_ROOT / must) in files, f"{must} 不在扫描集合里，判据覆盖不到它"


def test_no_relative_markdown_link_points_at_nothing():
    """全仓自有 md 的内联相对链接：目标不存在就红 —— 除非同一行带 ⚠️ 就地声明。"""
    offenders = []
    live = 0
    for p in _own_md_files():
        text = p.read_text(encoding="utf-8", errors="ignore")
        for lineno, tgt in _dead_links(text, p.parent):
            line = text.splitlines()[lineno - 1]
            if "⚠️" not in line:
                offenders.append(f"{p.relative_to(REPO_ROOT)}:{lineno} -> {tgt}")
        live += sum(1 for m in INLINE_LINK.finditer(text)
                    if not m.group(1).startswith(EXTERNAL) and not m.group(1).startswith("#"))
    # 正例（第二条）：链接确实抓到了东西。抓到 0 条时上面那句"没有违规"是分母为零的谎。
    # 现跑：订正前 125 条活链，本口给两份 README 补了真实产地链接之后是 164 条 ⇒ 阈值取 100。
    assert live >= 100, f"只抓到 {live} 条相对链接，正则八成没生效（订正前 125、本口后 164）"
    assert not offenders, "这些链接点过去什么都没有：\n  " + "\n  ".join(offenders)


def test_the_two_readmes_do_not_advertise_removed_entrypoints():
    """两份 README 不许再点名那批**已被删除**的入口与文档。

    为什么死链判据不够：`backend/README.md` 的项目结构图里那行 `├── start_backend.sh` 是**裸文本**
    （不是链接），死链判据抓不到它，而读者会照着它敲 —— 这一条补的就是那一档。
    豁免同一条律：出现这些名字必须同行带 ⚠️ 说明它已不在（讲历史是合法的，当现状教不合法）。
    """
    gone = [
        "start_backend.sh", "start-services.sh", "docker-compose.services.yml",
        "SERVICES_SETUP.md", "DATABASE_SETUP.md", "BACKEND_STARTUP.md",
        "LANGGRAPH_COMPLETE_SUMMARY.md", "LANGGRAPH_ARCHITECTURE.md",
        "LANGGRAPH_IMPLEMENTATION_GUIDE.md", "QUICK_START_AGENT.md", "AGENT_USAGE_GUIDE.md",
        "UV_DEPLOYMENT.md", "PAYMENT_SYSTEM_BEST_PRACTICES.md", "PERFORMANCE_OPTIMIZATION.md",
        "LOGGING_USAGE.md", "README.MinIO.md", "SEARCH_SERVICES_SETUP.md",
    ]
    bad = []
    for rel in ["backend/README.md", "backend/scripts/README.md"]:
        p = REPO_ROOT / rel
        for lineno, line in enumerate(p.read_text(encoding="utf-8", errors="ignore").splitlines(), 1):
            hit = [g for g in gone if g in line]
            if hit and "⚠️" not in line:
                bad.append(f"{rel}:{lineno} 点名 {hit}：{line.strip()[:70]}")
    assert not bad, "把不存在的东西当现状教给读者：\n  " + "\n  ".join(bad)


def test_the_marked_exception_is_the_only_way_to_be_exempt(tmp_path):
    """豁免本身要验真（契约 37 第十一次）：同一个扫描器喂两头 —— 没带 ⚠️ 的必抓到、带 ⚠️ 的不算违规。

    这条不这么写的话，"⚠️ 就豁免"那半截分支从来没有输入走过它：今天仓里带注的死链只有 4 条
    （launch-checklist），而判据对它们的调用路径是"存在性=False 且行里有 ⚠️"，
    一旦我把那个条件写反（`if "⚠️" in line: append`），全套判据照样绿。
    """
    base = tmp_path / "docs"
    (base / "sub").mkdir(parents=True)
    (base / "sub" / "real.md").write_text("# 真存在的目标\n", encoding="utf-8")
    text = "\n".join([
        "[活链](sub/real.md)",                                   # 不该抓
        "[外链](https://example.com/nope.md)",                   # 不该抓
        "[锚点](#section)",                                      # 不该抓
        "[死链没注](gone/a.md)",                                  # 该抓
        "[死链带注](gone/b.md) ⚠️ 该产地已于某次清理移除，保留当时那句指向",   # 该豁免
    ])
    dead = _dead_links(text, base)
    assert [t for _, t in dead] == ["gone/a.md", "gone/b.md"], f"扫描器抓到的死链集合不对：{dead}"
    # 判据侧的豁免逻辑走同一份文本：只有没带 ⚠️ 的那条算违规
    lines = text.splitlines()
    offenders = [t for (ln, t) in dead if "⚠️" not in lines[ln - 1]]
    assert offenders == ["gone/a.md"], f"豁免生效错了：{offenders}"
