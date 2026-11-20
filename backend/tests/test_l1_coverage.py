"""L1 索引覆盖度（单一真源）测试

覆盖：
1. 从未提取 → 全部 missing
2. 索引与正文一致 → 全部 indexed（mtime 快路径）
3. 正文改写、索引未跟上 → stale（而不是"文件存在即已索引"）
4. 改写后重新提取（hash 一致）→ 回到 indexed
5. 章节身份是 chapter_no 的规范形态，不是文件名 stem —— 索引按身份寻址，
   文件名只是标题的投影
"""
import asyncio
import json
import os
import ast as _ast
import hashlib
import sys
from pathlib import Path

import pytest

sys.path.insert(0, '.')

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.summary.l1_coverage import (
    compute_l1_coverage,
    list_chapter_files,
    REASON_MISSING,
    REASON_STALE,
)
from app.services.summary.storage_config import StorageConfig


def _write_chapter(project, chapter_no, title, body):
    """按新规范写一章：登记进顺序清单 + 落盘（文件名带标题投影）。

    返回 (规范 chapter_id, 全文)。规范 id 不含标题，因此 L1 索引文件名也不含标题。
    """
    ChapterManifest(project).register(chapter_no)
    content = f"# {title}\n\n{body}\n"
    chapter_id = format_id(chapter_no)
    (project / "chapters").mkdir(parents=True, exist_ok=True)
    (project / "chapters" / f"{chapter_id}_{title}.md").write_text(content, encoding="utf-8")
    return chapter_id, content


def _write_l1(project, chapter_id, content):
    """按当前正文写一份 L1 索引（模拟提取完成：L1 比章节新）"""
    l1_dir = StorageConfig.get_l1_index_dir(project)
    (l1_dir / f"{chapter_id}.json").write_text(
        json.dumps(
            {
                "unit_id": chapter_id,
                "metadata": {
                    "chapter_id": chapter_id,
                    "text_hash": hashlib.md5(content.encode("utf-8")).hexdigest(),
                },
                "tree_data": {"detailed_summary": "摘要"},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


def _chapter_file(project, chapter_id, title):
    """章节文件在磁盘上的路径（文件名 = 身份 + 标题投影）"""
    return project / "chapters" / f"{chapter_id}_{title}.md"


def _touch_newer(path, ts):
    """显式设置 mtime，避免依赖文件系统时间精度"""
    os.utime(path, (ts, ts))


# ═══════════════════════ 文件名身份 ═══════════════════════

def test_chapter_id_is_identity_not_file_name(tmp_path):
    """身份 = chapter_no 的规范形态。文件名带标题投影，但它不是身份。

    旧契约把文件名 stem 当身份（chapter_00001_开局），于是改一次标题就换一个身份，
    L1 索引按旧身份命名的文件立刻变成"从未提取"。
    """
    _write_chapter(tmp_path, 1, "开局", "正文")
    _write_chapter(tmp_path, 2, "龙渊城", "正文")

    chapters = list_chapter_files(tmp_path)
    assert [c["id"] for c in chapters] == ["chapter_00001", "chapter_00002"]
    assert [c["chapter_no"] for c in chapters] == [1, 2]
    assert [c["order"] for c in chapters] == [1, 2]
    # 标题取自 H1，不是从文件名里 split 出来的
    assert chapters[0]["title"] == "开局"
    assert chapters[0]["path"].name == "chapter_00001_开局.md"


def test_title_change_keeps_index_findable(tmp_path):
    """改标题后，已有摘要必须还找得到（判 stale 重提，而不是判 missing 全丢）。"""
    cid, text = _write_chapter(tmp_path, 1, "开局", "正文")
    _write_l1(tmp_path, cid, text)
    assert compute_l1_coverage(tmp_path).indexed == 1

    old_file = _chapter_file(tmp_path, cid, "开局")
    new_body = "# 开棺之后\n\n正文\n"  # 正文一字未动，只改标题
    old_file.write_text(new_body, encoding="utf-8")
    old_file.rename(_chapter_file(tmp_path, cid, "开棺之后"))

    cov = compute_l1_coverage(tmp_path)
    assert cov.total == 1
    # H1 属于正文的一部分，改了标题 text_hash 必然变 → 需要重提取一次。
    # 关键是它走 stale 分支：索引文件按身份仍能找到，摘要不会凭空消失。
    assert cov.pending[0]["reason"] == REASON_STALE
    assert cov.pending[0]["chapter_id"] == cid


def test_same_tick_mtime_does_not_claim_indexed(tmp_path):
    """章节与索引的 mtime **相等**时，快路径不许判"已索引"——这一条是替 Windows 站住的。

    产地：v1.0.8 那一发的 Windows runner，`test_title_change_keeps_index_findable` 红了
    （`IndexError: list index out of range`，`cov.pending` 是空的），而本机（mac）同一棵树上
    整跑几千次都没红过。病的不是那一条测试，是快路径那句 `ch_mtime <= l1_mtime`：
    Windows runner 的系统钟 tick ≈15.6 ms，改标题那次写盘与紧随其后的这次查覆盖度落在**同一个 tick**
    里 ⇒ 两个 `st_mtime` 相等 ⇒ `<=` 成立 ⇒ 免了哈希 ⇒ 摘要被当成还在，缺口凭空消失。
    ⚠️ 与本仓记过一次的是同一件事：`project_context._config_raw` 头上那段——
    **"文件时间戳的分辨率是这台机器的钟，不是 0"**（第十次真跑，Windows 那两条 `test_work_identity.py`）。

    判据不押运气：这里**主动把两个 mtime 设成同一个值**，于是不管这台机器的钟多细，
    走的都是那台 Windows 机器上真出现过的形状（上面那条测试在 mac 上是靠"时间刚好分开"才绿的，
    那正是它没挡住这件事的原因）。
    """
    cid, text = _write_chapter(tmp_path, 1, "开局", "正文")
    _write_l1(tmp_path, cid, text)
    chapter_file = _chapter_file(tmp_path, cid, "开局")
    l1_file = StorageConfig.get_l1_index_file(tmp_path, cid)

    chapter_file.write_text("# 开棺之后\n\n正文\n", encoding="utf-8")   # 正文一字未动，只改标题
    same = 1_700_000_000.0
    _touch_newer(chapter_file, same)
    _touch_newer(l1_file, same)

    cov = compute_l1_coverage(tmp_path)
    assert cov.total == 1
    assert cov.pending, (
        "两个 mtime 相等就判成已索引：这台机器上改完标题紧接着查，缺口就看不见了"
        f"（indexed={cov.indexed}，正是 Windows 那一发念出来的形状）"
    )
    assert cov.pending[0]["reason"] == REASON_STALE
    assert cov.pending[0]["chapter_id"] == cid

    # 另一半（防止修法退化成"相等一律算缺口"）：同一个 tick 里而正文**确实**没改 ⇒ 仍须判已索引。
    # 差别只在于此时是**哈希对账**给出的答案，不是钟给出的。
    _write_l1(tmp_path, cid, "# 开棺之后\n\n正文\n")
    _touch_newer(chapter_file, same)
    _touch_newer(l1_file, same)
    fresh = compute_l1_coverage(tmp_path)
    assert (fresh.total, fresh.indexed, fresh.pending) == (1, 1, []), (
        f"内容真一致时同 tick 也必须回到 indexed（否则这条快路径的替代品在撒谎）：{fresh}"
    )


def test_list_chapter_files_empty(tmp_path):
    """没有 chapters/ 目录 → 空清单（不抛异常）"""
    assert list_chapter_files(tmp_path) == []


# ═══════════════════════ 覆盖度判定 ═══════════════════════

def test_coverage_all_missing(tmp_path):
    """有章节无索引 → 全算缺口的 missing"""
    _write_chapter(tmp_path, 1, "开局", "a")
    _write_chapter(tmp_path, 2, "转折", "b")

    cov = compute_l1_coverage(tmp_path)
    assert (cov.total, cov.indexed) == (2, 0)
    assert cov.complete is False
    assert [g["reason"] for g in cov.pending] == [REASON_MISSING, REASON_MISSING]


def test_coverage_all_indexed(tmp_path):
    """索引与正文一致 → 全 indexed，无缺口"""
    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    c2, t2 = _write_chapter(tmp_path, 2, "转折", "b")
    _write_l1(tmp_path, c1, t1)
    _write_l1(tmp_path, c2, t2)

    cov = compute_l1_coverage(tmp_path)
    assert (cov.total, cov.indexed, cov.pending) == (2, 2, [])
    assert cov.complete is True


def test_coverage_detects_stale_content(tmp_path):
    """正文改写、索引未跟上 → 判 stale

    这是本模块存在的理由：只判"文件是否存在"的旧口径会把它报成已索引。
    """
    cid, old = _write_chapter(tmp_path, 1, "开局", "旧正文")
    _write_l1(tmp_path, cid, old)

    # 作者改了正文，并把章节时间推到索引之后（模拟保存后的真实 mtime 关系）
    new = old.replace("旧正文", "新正文，加了一段")
    ch_file = _chapter_file(tmp_path, cid, "开局")
    ch_file.write_text(new, encoding="utf-8")
    l1_file = StorageConfig.get_l1_index_dir(tmp_path) / f"{cid}.json"
    _touch_newer(l1_file, 1_000_000)
    _touch_newer(ch_file, 2_000_000)

    cov = compute_l1_coverage(tmp_path)
    assert (cov.total, cov.indexed) == (1, 0)
    assert cov.stale_count == 1
    assert cov.pending[0]["reason"] == REASON_STALE
    assert cov.pending[0]["chapter_id"] == cid


def test_coverage_stale_cleared_after_reindex(tmp_path):
    """改写后重新提取（hash 对齐）→ 回到 indexed"""
    cid, old = _write_chapter(tmp_path, 1, "开局", "旧正文")
    _write_l1(tmp_path, cid, old)

    new = old + "又补了一段。"
    ch_file = _chapter_file(tmp_path, cid, "开局")
    ch_file.write_text(new, encoding="utf-8")
    _write_l1(tmp_path, cid, new)  # 重新提取，L1 mtime 更新

    cov = compute_l1_coverage(tmp_path)
    assert (cov.indexed, cov.pending) == (1, [])


def test_coverage_mixed(tmp_path):
    """部分缺索引：只有缺口章进 pending，order 升序"""
    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_chapter(tmp_path, 2, "转折", "b")
    c3, t3 = _write_chapter(tmp_path, 3, "终局", "c")
    _write_l1(tmp_path, c1, t1)
    _write_l1(tmp_path, c3, t3)

    cov = compute_l1_coverage(tmp_path)
    assert (cov.total, cov.indexed) == (3, 2)
    assert [g["order"] for g in cov.pending] == [2]


# ═══════════════════════ 反方向的差：孤儿 L1 ═══════════════════════
#
# 本模块曾经只有正向（在册章 → 有没有 L1）。少的那个方向是"盘上有 L1、书里没这一章"，
# 它是删章没清 L1 时**唯一的事实来源**，而正向的视野结构上看不到它 ——
# 实测作者真书：`chapters.json` 只剩 `[9]`、`l1_index/` 里还有 `chapter_00007.json`，
# 当时这里报的是「1/1 全部可用，无缺口」（`docs/impact-surface.md` §三）。

def test_coverage_reports_an_l1_whose_chapter_is_gone(tmp_path):
    """删了正文、L1 还在 → 报成孤儿，而不是"齐了" """
    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    c2, t2 = _write_chapter(tmp_path, 2, "转折", "b")
    _write_l1(tmp_path, c1, t1)
    _write_l1(tmp_path, c2, t2)

    # 只删正文，留着 L1 —— 这正是 `change_task.py` 撤回那条链留下的形状
    _chapter_file(tmp_path, c2, "转折").unlink()

    cov = compute_l1_coverage(tmp_path)
    assert (cov.total, cov.indexed) == (1, 1)
    assert [o["chapter_id"] for o in cov.orphans] == [c2], "看不见残留"
    assert cov.orphans[0]["chapter_no"] == 2
    # pending 里**不许**出现孤儿：那条名单是"要调 extract_chapter_l1 补的"，
    # 补已删章节的剧情恰好是这套清理要消掉的动作
    assert [g["chapter_id"] for g in cov.pending] == []


def test_complete_only_answers_the_pending_direction(tmp_path):
    """`complete` 只管"该补的补齐了没有"，不许顺手把孤儿吞进去

    这一条钉的是**为什么不吞**：`index_coverage_section` 每轮只读这一个布尔，
    把它扩成"两个方向都干净"就等于让每轮注入的文案去描述一个模型无能为力的事实。
    孤儿改由 `index_status` 与账本读侧各自明说（下面那条测试是前者的口）。
    """
    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_l1(tmp_path, c1, t1)
    orphan = StorageConfig.get_l1_index_dir(tmp_path) / "chapter_00007.json"
    orphan.write_text(json.dumps({"unit_id": "chapter_00007"}), encoding="utf-8")

    cov = compute_l1_coverage(tmp_path)
    assert cov.complete is True and len(cov.orphans) == 1, "两个方向被并进了一个布尔"


def test_an_emptied_book_with_leftover_indexes_is_still_reported(tmp_path):
    """整本删空而索引还在：`total == 0` 那条早退**不许**顺带把孤儿也跳过

    早退是为了省下一次遍历，但它当时退在孤儿统计之前 —— 于是最刺眼的那种残留
    （一本书一本正经地"还没有章节文件"）反而一个字都不报。
    """
    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_l1(tmp_path, c1, t1)
    _chapter_file(tmp_path, c1, "开局").unlink()

    cov = compute_l1_coverage(tmp_path)
    assert cov.total == 0
    assert [o["chapter_id"] for o in cov.orphans] == [c1]


def test_indexed_count_does_not_count_the_residue_as_a_chapter(tmp_path):
    """🔴 `get_indexed_count` 数的是**章节**，不是目录里的文件数 —— 本轮补上的那一处

    这个数是侧栏"L1 进度"的分子，也是 `global_index.py:170` 那句 `> 0` 的唯一凭据：
    实测作者真书 `chapters.json` 只登记 1 章而目录里有两份 L1 —— 按文件数会得到 2，
    于是"1 章的书已索引 2 章"；而一本**删空了而留着残留**的书会被报成
    `status="completed"`。**残留不是章节。**

    ⚠️ 这一处是我上一轮**凭记忆列清单**漏掉的那个：当时写的是"五处 glob（账本、图谱、
    圣经候选、`analyze_structure`、覆盖度）"，而 `git show HEAD` 数出来是 6 条分布在 5 个文件 ——
    覆盖度当时根本不 glob（它正向按章节查文件存在），这一个文件反倒占了两条。
    **清单要从产地数，不许背。**
    """
    from app.services.summary.l1_index_store import L1IndexStore

    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_l1(tmp_path, c1, t1)
    (StorageConfig.get_l1_index_dir(tmp_path) / f"{format_id(7)}.json").write_text(
        json.dumps({"unit_id": format_id(7)}), encoding="utf-8"
    )

    assert L1IndexStore(tmp_path).get_indexed_count() == 1, "把残留数成了一章"

    _chapter_file(tmp_path, c1, "开局").unlink()  # 整本删空，L1 都还留着

    assert L1IndexStore(tmp_path).get_indexed_count() == 0, "一本空书被报成「已经建过索引」"


def test_only_one_place_in_the_app_globs_the_l1_directory():
    """契约 31 的封条：整个 `app/` 里 `glob("chapter_*.json")` 这个**调用**只准有一个产地

    为什么用 AST 而不是文本搜索：注释与 docstring 里提到这个 pattern 是正当的
    （本仓的规矩是把理由写在代码旁边），文本封条会把人逼成"为了过测去删注释"。
    而"六处各数一遍"这件事靠约定守不住 —— 上一轮的漏点正是这一条。
    """
    import ast as _ast
    from pathlib import Path

    root = Path(__file__).resolve().parents[1] / "app"
    hits = []
    for p in sorted(root.rglob("*.py")):
        for node in _ast.walk(_ast.parse(p.read_text(encoding="utf-8"))):
            if (isinstance(node, _ast.Call) and isinstance(node.func, _ast.Attribute)
                    and node.func.attr == "glob" and len(node.args) == 1
                    and isinstance(node.args[0], _ast.Constant)
                    and node.args[0].value == "chapter_*.json"):
                hits.append(p.relative_to(root.parent).as_posix())

    assert hits == ["app/services/summary/l1_coverage.py"], (
        f"有人又开始自己数这个目录了（判据留两个产地就会 drift 回两套答案）: {hits}"
    )


def test_index_status_says_the_residue_instead_of_a_clean_bill(tmp_path, monkeypatch):
    """模型自查那一格必须说得出残留，而且不许把方向说成"去补索引" """
    from app.tools.knowledge.index_status_tool import index_status

    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_l1(tmp_path, c1, t1)
    orphan_id = format_id(7)
    (StorageConfig.get_l1_index_dir(tmp_path) / f"{orphan_id}.json").write_text(
        json.dumps({"unit_id": orphan_id}), encoding="utf-8"
    )
    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: tmp_path
    )

    res = asyncio.run(index_status())
    # pending 是空的 → 旧实现走的就是那句「无缺口，可直接使用跨章分析类工具」
    assert res.data["pending_count"] == 0 and res.data["orphan_count"] == 1
    assert "无缺口，可直接使用" not in res.message, "带着残留仍然报了齐了"
    assert orphan_id in res.message
    # ⚠️ 单向断言不够：只钉"说了不许 extract"，挡不住同一格里**又**加一句"去 extract 补齐"
    #    —— 那正是把清理说成补齐的形状，两句话互相作废而两条断言都是绿的。
    #    所以要看的是**孤儿那一段里**不许出现补齐的指示（正向缺口那段在 👻 之前，不受此限）。
    tail = res.message.split("👻", 1)[1]
    assert "别对它们调 extract_chapter_l1" in tail, "把清理说成了补齐"
    assert "extract_chapter_l1 补齐" not in tail, "同一格里一边说不许提、一边说去提"


# ═══════════ P0-a3：残留由系统自动清（作者定形 2026-10-28）═══════════
#
# 作者原话：「残留应该是系统自动清理，而不是让我手动清」。同意 —— 但**清扫器比读侧过滤
# 危险得多**：读侧错了是"少看一章"，写侧错了是把**还活着的章**的索引删了，
# 而删掉的 L1 要一次真金白银的 LLM 提取才回得来。所以这里的判据一条比一条硬：
# 在册的不许碰、ghost 不许碰、读不出册面时一条都不许碰，而每一次删除都要留下一份账。


def _residue_l1(project, chapter_no):
    """直接落一份"书里已经没有这一章"的 L1（模拟删章没清干净）"""
    cid = format_id(chapter_no)
    path = StorageConfig.get_l1_index_dir(project) / f"{cid}.json"
    path.write_text(json.dumps({"unit_id": cid}), encoding="utf-8")
    return cid, path


def test_the_sweeper_deletes_an_l1_whose_chapter_is_really_gone(tmp_path):
    """删章没清干净的残留：系统自己清掉，并留下一份能读的账 """
    from app.services.summary.l1_coverage import purge_orphan_l1

    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_l1(tmp_path, c1, t1)
    cid7, file7 = _residue_l1(tmp_path, 7)

    account = purge_orphan_l1(tmp_path)

    assert [o["chapter_id"] for o in account["purged"]] == [cid7], "残留没清掉"
    assert not file7.exists(), "账上写着清了，盘上还在"
    assert account["kept_ghost"] == [] and account["failed"] == []
    # 在册那一章一个字没动
    assert (StorageConfig.get_l1_index_dir(tmp_path) / f"{c1}.json").exists()


def test_the_sweeper_never_touches_a_ghost_chapter_s_index(tmp_path):
    """**这一条是这一口的本体**：清单仍登记、只是正文文件不见了 ⇒ 不是残留，不许清

    `live_l1_files` 说的"不在册"是**磁盘上没有该编号的正文**，而正文不见有两种原因：
    作者删了那一章（清单也不再登记），或者那一章还在书里、只是文件暂时不见了。
    后者被清掉 = 把一次**可恢复**的文件失踪变成一次**不可恢复**的索引损失 ——
    作者把正文放回去之后，那一章的剧情要重新提一次 LLM 才回得来。

    ⚠️ 我上一口把这条判据写成「`chapters/` 里也没有该编号的正文」—— 实测那句**等于没写**：
    `ChapterIndex.entries()` 本来就跳过"清单有、磁盘没有"的条目，所以按那句实现，
    ghost 章的 L1 会被判成孤儿并删掉。判据必须说的是**清单**，不是磁盘。
    """
    from app.services.summary.l1_coverage import purge_orphan_l1

    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    c2, t2 = _write_chapter(tmp_path, 2, "转折", "b")
    _write_l1(tmp_path, c1, t1)
    _write_l1(tmp_path, c2, t2)

    _chapter_file(tmp_path, c2, "转折").unlink()   # 正文没了，清单仍登记 2

    account = purge_orphan_l1(tmp_path)

    assert account["purged"] == [], "把 ghost 章的索引当残留删了"
    assert (StorageConfig.get_l1_index_dir(tmp_path) / f"{c2}.json").exists(), "盘上被删了"
    assert [o["chapter_id"] for o in account["kept_ghost"]] == [c2]
    assert "清单仍登记" in account["kept_ghost"][0]["why"], "保留了却没说出为什么"


def test_the_sweeper_deletes_nothing_when_the_chapter_face_cannot_be_read(tmp_path, monkeypatch):
    """读不出册面 ⇒ 一条都不许删。而且**不许用 monkeypatch 塞返回值**

    ⚠️ P0-a 那一口栽过的形状：只断"读不出时返回 None"却直接把返回值塞成 None，
    `try/except` 一行都没跑，实现里写 `return set()` 照样绿。这里制造**真故障** ——
    让 `list_chapters` 自己抛，分岔由那条 `except` 走一遍。
    """
    from app.novel_services import chapter_utils
    from app.services.summary.l1_coverage import purge_orphan_l1

    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_l1(tmp_path, c1, t1)
    cid7, file7 = _residue_l1(tmp_path, 7)

    def _boom(_path):
        raise OSError("目录读不动")

    monkeypatch.setattr(chapter_utils, "list_chapters", _boom)

    account = purge_orphan_l1(tmp_path)

    assert account["purged"] == [], "册面都没读到，凭什么判定这一章被删了"
    assert file7.exists() and (StorageConfig.get_l1_index_dir(tmp_path) / f"{c1}.json").exists()
    assert account["unreadable"] is True, (
        "什么都没清却没说**为什么**没清：「读不出册面」与「真没残留」是两句不同的话"
    )


def test_a_live_chapter_s_index_is_never_swept(tmp_path):
    """正例：在册章的 L1 一份都不许少 —— 含"磁盘有正文、清单还没登记"那种

    没有这一条，"见 L1 就删"（把判据②整个撤掉）这种变异照样全绿，尺子自己要有正例。
    而未登记章这一格不是凑数：`entries()` 会把磁盘上有、清单没登记的章以
    `registered=False` 追加回册面，所以它**不算孤儿** —— 那一章是作者真写出来的内容，
    动它的索引就是损坏内容（§十 造不出孤儿的那条实测，在这里是同一条律的反面）。
    """
    from app.services.summary.l1_coverage import purge_orphan_l1

    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_l1(tmp_path, c1, t1)

    c9, t9 = _write_chapter(tmp_path, 9, "未登记", "c")
    ChapterManifest(tmp_path).remove(9)      # 正文留着，清单撤掉 ⇒ 在册（registered=False）
    _write_l1(tmp_path, c9, t9)

    account = purge_orphan_l1(tmp_path)

    assert account["purged"] == [], "把在册章的索引清掉了"
    d = StorageConfig.get_l1_index_dir(tmp_path)
    assert (d / f"{c1}.json").exists() and (d / f"{c9}.json").exists()


def test_one_unremovable_residue_never_blocks_the_others(tmp_path, monkeypatch):
    """两份残留，第一份删不动：第二份仍要被清，而失败那份要进账

    契约 33 同一条律（清理的各步、各份互不阻断）。这里两份都要真的走到 `unlink`：
    只留一份在循环里、或第一份压根没进循环，"循环里整个没有 try"这种变异就测不出来。
    """
    from app.services.summary.l1_coverage import purge_orphan_l1

    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_l1(tmp_path, c1, t1)
    _cid7, file7 = _residue_l1(tmp_path, 7)
    _cid8, file8 = _residue_l1(tmp_path, 8)

    real_unlink = Path.unlink

    def _flaky(self, *args, **kwargs):
        if self.name == "chapter_00007.json":
            raise OSError("文件系统拒绝")
        return real_unlink(self, *args, **kwargs)

    monkeypatch.setattr(Path, "unlink", _flaky)

    account = purge_orphan_l1(tmp_path)

    assert [o["file"] for o in account["purged"]] == ["chapter_00008.json"]
    assert not file8.exists(), "另一份该清的没清"
    assert [o["file"] for o in account["failed"]] == ["chapter_00007.json"], "失败没说"
    assert file7.exists(), "报 failed 却把文件当没了处理"


@pytest.fixture
def fresh_project_context():
    """`project_context` 是进程单例，开过的书会漏给下一条测试

    不还原的后果是**顺序依赖**：下一条判据拿到的"当前作品"是上一本，
    于是它绿是因为它的夹具恰好也开了一本书，而不是因为被测代码对。
    """
    from app.services.project.project_context import project_context

    before = (project_context._current_project_path, project_context._project_config)
    yield project_context
    project_context._current_project_path, project_context._project_config = before


def test_opening_a_project_sweeps_the_residue(tmp_path, monkeypatch, fresh_project_context):
    """接线判据：清理**住在作者主动开书那条路径里**，不是写了一个没人调的函数

    契约 27 那一族（注册了≠挂载了）：这一条不复现整个应用，直接调 `open_project`，
    因此"函数写好了但没人调"这个形状只有它能抓到。
    """
    root = _make_project(tmp_path, "书")
    _cid7, file7 = _residue_l1(root, 7)

    monkeypatch.setattr(fresh_project_context, "_save_state", lambda: None)

    assert fresh_project_context.open_project(str(root)) is True
    assert not file7.exists(), "开书对账没有顺手清残留（作者还得手动删）"
    assert (StorageConfig.get_l1_index_dir(root) / f"{format_id(1)}.json").exists()


def test_the_startup_restore_path_deletes_nothing(tmp_path, monkeypatch, fresh_project_context):
    """⚠️ 进程启动时"恢复上次项目"这条路径**一个文件都不许删** —— 这是一次实伤换来的

    2026-10-28 16:51：`_restore_last_project()` 在单例 **import 期**就调 `open_project`，
    而开发机上那个 `uvicorn --reload` 后端一直在跑。我把清理逻辑存盘的那一刻，
    重载进程 import → 恢复上次项目 → 执行新写的删除，**一秒之内删掉了作者真书里的
    `chapter_00007.json`**。那次删的内容上没错（那一章确实早就不在书里，也正是作者
    要求自动清的东西），但机制不可接受：**存一次盘 = 拿真实作品跑一遍新写的写侧逻辑**，
    下一次判据写错，删的就是还活着的章，而且没有任何人会去看那个终端的日志。
    ⇒ 删除只许发生在作者主动开书（HTTP 打开作品）那一条路径上。
    """
    root = _make_project(tmp_path, "上次打开的书")
    _cid7, file7 = _residue_l1(root, 7)

    state = tmp_path / "state.json"
    state.write_text(
        json.dumps({"project_path": str(root), "work_id": "w1", "work_name": "上次打开的书"}),
        encoding="utf-8",
    )
    monkeypatch.setattr(fresh_project_context, "_state_file", state)
    monkeypatch.setattr(fresh_project_context, "_save_state", lambda: None)

    fresh_project_context._restore_last_project()

    assert file7.exists(), "启动恢复就把作者的索引删了 —— 那一次事故就是这么发生的"
    assert fresh_project_context.is_project_open(), (
        "恢复本身要成立，否则上面那条断言在验一个根本没打开的空路径（假通过）"
    )
    # 反证：同一本、同一份残留，走"作者主动开书"那条路径就要被清 ——
    # 证明"sweep=False 不清"是**选择**，不是这条判据恰好没触发到删除代码
    from app.services.summary.l1_coverage import purge_orphan_l1

    assert [o["file"] for o in purge_orphan_l1(root)["purged"]] == ["chapter_00007.json"]


def _make_project(tmp_path, name):
    """一本可被 `open_project` 接受的作品：有 project.json、一章正文、一份对应 L1"""
    root = tmp_path / name
    (root / "chapters").mkdir(parents=True)
    StorageConfig.get_project_config_path(root).write_text(
        json.dumps({"work_name": name, "work_id": "w1", "volumes": []}), encoding="utf-8"
    )
    c1, t1 = _write_chapter(root, 1, "开局", "a")
    _write_l1(root, c1, t1)
    return root


def test_index_status_names_a_ghost_differently_from_residue(tmp_path, monkeypatch):
    """措辞也要分开：对 ghost 说"已不在书里"是假话，那一章作者还认着"""
    from app.tools.knowledge.index_status_tool import index_status

    c1, t1 = _write_chapter(tmp_path, 1, "开局", "a")
    _write_l1(tmp_path, c1, t1)
    c2, t2 = _write_chapter(tmp_path, 2, "转折", "b")
    _write_l1(tmp_path, c2, t2)
    _chapter_file(tmp_path, c2, "转折").unlink()          # ghost：清单仍登记 2
    _cid7, _f7 = _residue_l1(tmp_path, 7)                 # 残留

    monkeypatch.setattr(
        "app.langgraph_agent.run_context.current_project_path", lambda: tmp_path
    )

    res = asyncio.run(index_status())
    assert "🫥" in res.message and c2 in res.message, "ghost 那一格没说话"
    ghost_tail = res.message.split("🫥", 1)[1]
    # 锚不取带 `**` 的整句：那是排版，改一个星号就该红的是样式而不是意思
    assert "仍在清单上" in ghost_tail and "作者还认" in ghost_tail
    assert "不会" in ghost_tail and "清掉" in ghost_tail, "没说 ghost 不被清"
    assert "已不在书里" not in ghost_tail, "把 ghost 说成了删除"
    residue_tail = res.message.split("👻", 1)[1].split("🫥", 1)[0]
    assert format_id(7) in residue_tail and "已不在书里" in residue_tail


def test_the_ghost_split_has_one_origin_and_every_reporter_uses_it():
    """封条：残留 / ghost 这个切分只有一个产地，而**每个**申报点都经它

    为什么值得钉：这个切分今天有三个消费方（清理器、`index_status`、侧栏计数）。
    上一口刚立过同一条律（契约 31 枚举 / 35 边界），病根每次都一样 ——
    **一句话几个人各自说，就只会有一个人说得对，而界面上看不出是哪个人。**
    这一条还有正例：变异「让 `l1_index_store` 自己比清单」当场红（见 §十二 的变异表）。
    """
    root = Path(__file__).resolve().parents[1] / "app"
    definers, sites = set(), []
    for p in sorted(root.rglob("*.py")):
        tree = _ast.parse(p.read_text(encoding="utf-8"))
        rel = p.relative_to(root.parent).as_posix()
        for node in _ast.walk(tree):
            if isinstance(node, (_ast.FunctionDef, _ast.AsyncFunctionDef)) and node.name == "classify_orphans":
                definers.add(rel)
            if isinstance(node, _ast.Call):
                f = node.func
                name = f.id if isinstance(f, _ast.Name) else getattr(f, "attr", "")
                if name == "classify_orphans":
                    sites.append(rel)

    assert definers == {"app/services/summary/l1_coverage.py"}, f"切分有了第二个产地: {definers}"
    assert len(sites) >= 3, f"切分只有一个产地却只挂了 {len(sites)} 处: {sites}"
    assert set(sites) == {
        "app/services/summary/l1_coverage.py",
        "app/services/summary/l1_index_store.py",
    }, f"挂载点不对: {sorted(set(sites))}"

    # 两个申报点都不许绕过它自己读清单（那就会各自 drift 回一套答案）
    for rel in ("tools/knowledge/index_status_tool.py", "services/summary/l1_index_store.py"):
        src = (root / rel).read_text(encoding="utf-8")
        assert "ChapterManifest" not in src, f"{rel} 在自己重算 ghost 的判据"

