"""删章之后，追踪文件里那两份"agent 自己记的流水"必须跟上。

钉的是作者那次报的行为：手删一章 → 让 agent 建新章 → **沿用了上次创建的章节名称**。
凭据不是推测，是盘上读数（2026-11-02，作品 372bf698，只读探针 `/tmp/ch_probe.py`）：

```
chapters.json    next_chapter_no=12, chapter_nos=[9]      ← 第 10、11 章已被作者删掉
context.md       mtime 14:34（删除之前）  当前章节：chapter_00011（第3章「坠舰」）
timeline.md      mtime 14:34（删除之前）  | chapter_00011 | 第3章 | 坠舰 | … |
character_state.md 15:21（删除那一刻）    ← 这两只跟上了
foreshadowing.md   15:21（删除那一刻）
```

四只追踪文件里只有两只是账本的渲染视图，删章时会被重渲；另两只是本模块自己写的流水，
**没有任何一步回头改它们** —— 而 `chapter-dialogue` 能力正文第 47/71/74 行**明着教模型去读**
那两只漏掉的，压缩时 `build_context_summary` 也真把 `context.md` 的位置段端回给模型。
于是陈旧指针不是难看，它会被当成事实续写：那部书连着三次建新章，第二次复用「清场夜」
（已删的 chapter_00002 的标题）、第三次复用「坠舰」（已删的 chapter_00003 的标题）。

⇒ 这一族判据要同时钉住五件事，缺一件就会回到盘上那个状态：
① 指针不许指着一本里不存在的章；② 已删章的行如实标注，其余历史**逐字不动**；
③ 那句标注**只在真有已删行时**才出现（假说明比没说明坏）；
④ **教模型读的每只文件都必须在删章那一步的射程里**（第 8 条，两侧名单现拉求包含）；
⑤ 两只文件的对账**互不阻断**（第 ⑤ 组）—— 否则"射程覆盖两只"会退化回"只覆盖一只"，
   而这次是运行时少的，读 mtime 都读不出差别。
"""

import ast
import re
from pathlib import Path

from app.langgraph_agent.tracking_state import (
    DELETED_MARK,
    TrackingStateService,
    _row_is_marked_deleted,
)
from app.services.chapter.chapter_store import ChapterStore
from app.services.chapter.chapter_identity import format_id

APP_ROOT = Path(__file__).resolve().parent.parent
TRACKING_SOURCE = APP_ROOT / "app/langgraph_agent/tracking_state.py"
CAPABILITY_TEXT = (
    APP_ROOT / "app/prompt_registry/prompts/capabilities/chapter-dialogue.json"
)
_ROW = re.compile(r"^\|\s*(chapter_\d+|[^(|\s][^|]*)\s*\|\s*([^|]*)\|(.*)$")


def seed(project, titles):
    """铺几章真正文（走唯一的建章漏斗，不手拼文件名）。"""
    store = ChapterStore(project)
    return [store.create(t).chapter_no for t in titles]


def write_chapter(project, chapter_no, title):
    """复刻"agent 写完一章之后系统做的那两步记账"。

    这两步就是漏格的产地（`agent_node._on_chapter_written`）：一次覆盖 `context.md`、
    一次往 `timeline.md` 追加一行。这里不 import agent_node —— 那要拖进整条图运行时，
    而这一格里要钉的是**这两个文件的内容**，不是调用链。
    """
    tracker = TrackingStateService(project)
    tracker.update_context(
        chapter_no, "已写入（100字）", f"[Agent写入] {format_id(chapter_no)}"
    )
    tracker.append_timeline(chapter_no, title, 100, f"[Agent写入] {format_id(chapter_no)}")


def pointer_of(project) -> str:
    """`context.md` 里那句「当前章节」的原文（位置账本只有一个地方承载位置）。

    这里**故意不借用**实现里那把 `_CONTEXT_REF_RE`：尺子与被量的那把不能同源，
    否则正则写错时两边一起错，读数照样绿。
    """
    text = TrackingStateService(project).context_file.read_text(encoding="utf-8")
    line = next(ln for ln in text.splitlines() if ln.startswith("> 当前章节："))
    return line


def timeline_rows(project) -> list[str]:
    return TrackingStateService(project)._entry_rows(
        TrackingStateService(project).timeline_file.read_text(encoding="utf-8")
    )


def taught_tracking_files() -> set[str]:
    """名单 A：能力正文**教模型去读**的那几只追踪文件（从产地现拉，不手抄）。"""
    return set(re.findall(r"tracking/([A-Za-z_]+\.md)", CAPABILITY_TEXT.read_text("utf-8")))


# ═══════════════ ① 位置指针：不许指着一本里不存在的章 ═══════════════


def test_deleting_a_chapter_moves_the_position_pointer_off_it(tmp_path):
    seed(tmp_path, ["甲", "乙"])
    write_chapter(tmp_path, 2, "乙")

    assert format_id(2) in pointer_of(tmp_path), "夹具坏了：指针本来就该指着刚写完的 2"

    ChapterStore(tmp_path).delete(2)

    line = pointer_of(tmp_path)
    assert format_id(2) not in line, f"删掉的章还挂在「当前章节」上：{line}"
    assert format_id(1) in line, f"指针没挪到书里现存的最后一章：{line}"
    ctx = TrackingStateService(tmp_path).context_file.read_text(encoding="utf-8")
    assert "乙" not in ctx, "已删章的**章名**整份文件里一个字都不许再出现——那正是被捡回去当新章名的东西"
    assert "已删除" in ctx, "要如实说明这一行为什么不再是「刚写完的那一章」"


def test_a_pointer_that_is_still_true_is_not_touched(tmp_path):
    """指针指的是还活着的章 ⇒ 一个字都不动。

    没有这条正例，"删章就重写 context.md"也能骗过上面那几条：那样每删一章都会把作者
    真实的位置账本盖成"系统不替你猜"，把还在的话抹掉了。
    """
    seed(tmp_path, ["甲", "乙", "丙"])
    write_chapter(tmp_path, 3, "丙")
    before = TrackingStateService(tmp_path).context_file.read_text(encoding="utf-8")

    ChapterStore(tmp_path).delete(2)

    assert TrackingStateService(tmp_path).context_file.read_text(encoding="utf-8") == before


def test_the_empty_book_says_so_instead_of_naming_a_ghost(tmp_path):
    seed(tmp_path, ["甲"])
    write_chapter(tmp_path, 1, "甲")

    ChapterStore(tmp_path).delete(1)

    line = pointer_of(tmp_path)
    assert not re.search(r"chapter_\d+", line), f"书已经空了，位置那一行还在报编号：{line}"
    assert "没有任何章节" in line


# ═══════════════ ② 时间线：逐行标注，其余历史逐字不动 ═══════════════


def test_the_deleted_rows_are_marked_and_the_history_stays_verbatim(tmp_path):
    seed(tmp_path, ["甲", "乙"])
    write_chapter(tmp_path, 1, "甲")
    write_chapter(tmp_path, 1, "甲")  # 同一章保存两次 ⇒ 两行事件，这是事件日志的本性
    write_chapter(tmp_path, 2, "乙")
    before = timeline_rows(tmp_path)

    ChapterStore(tmp_path).delete(2)

    after = timeline_rows(tmp_path)
    assert len(after) == len(before), "行被删了：那一章确实写过、也确实被作者删掉，这段历史是账"

    for old, new in zip(before, after):
        old_id, old_pos, old_tail = _ROW.match(old).groups()
        new_id, new_pos, new_tail = _ROW.match(new).groups()
        assert old_id == new_id, "身份列被改了"
        assert old_tail == new_tail, f"除位置列以外动了字：{old!r} → {new!r}"
        if old_id == format_id(2):
            assert new_pos.strip() == DELETED_MARK, f"已删章的行没标注：{new!r}"
        else:
            assert new_pos == old_pos, f"还在书里的章被说成没了：{old!r} → {new!r}"


def test_legacy_rows_without_an_identity_are_left_alone(tmp_path):
    """第一列不是 `chapter_xxxxx` 的旧行：判不了身份就不标。

    作品《吞噬星空》里整份时间线都是这个形状（`| 第1438章 | 标题 | 字数 | …`）。
    标错比不标更坏 —— 那会把一章还在的进度说成没了。
    """
    legacy = (
        "| 第1438章 | 第三十篇 第八章 诸神域 | 3457 | [Agent写入] 第1438章 | 2026-07-30 09:29 |"
    )
    seed(tmp_path, ["甲", "乙"])
    tracker = TrackingStateService(tmp_path)
    write_chapter(tmp_path, 2, "乙")
    rows = timeline_rows(tmp_path)
    tracker.timeline_file.write_text(
        tracker.timeline_file.read_text(encoding="utf-8").replace(
            rows[0], legacy + "\n" + rows[0]
        ),
        encoding="utf-8",
    )

    ChapterStore(tmp_path).delete(2)

    still = [ln for ln in tracker.timeline_file.read_text("utf-8").splitlines() if ln == legacy]
    assert still, "旧格式行被改了 —— 判不了它指哪一章，就没有资格动它"


def test_reconcile_is_idempotent(tmp_path):
    seed(tmp_path, ["甲", "乙", "丙"])
    for no, title in [(1, "甲"), (2, "乙"), (3, "丙")]:
        write_chapter(tmp_path, no, title)

    ChapterStore(tmp_path).delete(3)
    once = tracker_text(tmp_path)
    ChapterStore(tmp_path).delete(2)
    twice = tracker_text(tmp_path)

    # 数的是**条目行**里的那个标记，不是整份文件：那句说明本身也带着「（已删除）」这个串，
    # 按整份文件数会把"说明挂了一次"算成"标了一行"，两个不同的东西就混在一个读数里了。
    marked = [r for r in twice["timeline_rows"] if _row_is_marked_deleted(r)]
    assert [_ROW.match(row).group(1) for row in marked] == [
        format_id(2), format_id(3)
    ], f"该标两行的时候标成了 {len(marked)} 行"
    assert twice["timeline"].count("已经不在书里") == 1, "说明句被叠加了：一页只说一次"
    assert _row_is_marked_deleted(once["timeline_rows"][2])
    assert "chapter_00003" in twice["timeline"], "第二次对账把第一次的标注抹掉了"


def tracker_text(project) -> dict:
    svc = TrackingStateService(project)
    text = svc.timeline_file.read_text(encoding="utf-8")
    return {"timeline": text, "timeline_rows": svc._entry_rows(text)}


def render_projections(project):
    """用**生产那一步本身**铺出另两只投影文件（`character_state.md`/`foreshadowing.md`）。

    这里不手写占位内容：那两只文件由 `CharacterStateService.render_from_state` 产出，
    在夹具里自己拼一份，就变成"我造的状态被我自己写的清理步认了"，第 8 条量到的
    mtime 变化不再是生产链路给的读数。
    """
    from app.novel_services.data.story_state import get_state
    from app.services.character_state_service import CharacterStateService

    CharacterStateService(project).render_from_state(get_state(project))


# ═══════════════ ③ 那句说明：只在真有已删行时才挂 ═══════════════


def test_the_deleted_row_note_is_absent_until_a_row_is_actually_marked(tmp_path):
    """正例：一本从没删过章的书，时间线里不许有那句"已删除"说明。

    这条是第 ② 族那条律的镜像 —— 假警告教读者去怀疑一份本来清清楚楚的文件，
    比不写更坏（`test_clock_authority.test_no_legacy_note` 钉的是同一件事的另一半）。
    """
    seed(tmp_path, ["甲"])
    write_chapter(tmp_path, 1, "甲")
    svc = TrackingStateService(tmp_path)
    assert "已经不在书里" not in svc.timeline_file.read_text(encoding="utf-8")

    seed(tmp_path, ["乙"])  # 再造一章，然后删掉它
    write_chapter(tmp_path, 2, "乙")
    ChapterStore(tmp_path).delete(2)
    assert "已经不在书里" in svc.timeline_file.read_text(encoding="utf-8"), \
        "真删了章却不说明，读的人只能把已删章当进度"


def test_a_chapter_literally_named_like_the_mark_does_not_trigger_the_note(tmp_path):
    """一章真叫「（已删除）」时，不许因为标题里撞见那个串就挂上假说明。

    判"这一行是不是已删除"问的是**位置那一列**，不是整行里有没有那个子串。
    """
    seed(tmp_path, ["甲"])
    TrackingStateService(tmp_path).append_timeline(1, DELETED_MARK, 100, "建章")
    assert "已经不在书里" not in TrackingStateService(tmp_path).timeline_file.read_text("utf-8")


# ═══════════════ ④ 射程封条：教模型读的每只文件都要被删章那一步碰到 ═══════════════


def test_every_tracking_file_the_capability_tells_the_agent_to_read_is_covered_on_delete(tmp_path):
    """这次漏格的**直接封条**：两侧名单都从产地现拉，不许手抄。

    名单 A：能力正文里教模型去读的文件（`tracking/*.md` 全部出现）；
    名单 B：删章那一步**实际重写了**的文件（按 mtime 现测，不是读 docstring 推的）。
    断 A ⊆ B。以前 B 只有 `character_state.md` / `foreshadowing.md` 两只，而 A 有四只 ——
    这个缺口就是作者报的那个现象，而 `_purge_derived` 的 docstring 当时写着
    「`tracking/*.md` 是账本的渲染视图，清法是把账本重新渲染一遍」：一句过强的话，
    把不是投影的两只也算进去了。

    ⚠️ 夹具必须铺成"删的正是指针所指、且时间线里有的那一章"：对账是**先读后判**的，
    没什么要修时它正确地不动文件，那时这条会假红（假红也是红，别把它当成"这条没用"）。
    """
    taught = taught_tracking_files()
    assert taught == {"context.md", "character_state.md", "foreshadowing.md", "timeline.md"}, (
        f"能力正文教读的清单变了（{sorted(taught)}）—— 先看清是哪只文件被加/撤，再改这条"
    )

    seed(tmp_path, ["甲", "乙"])
    write_chapter(tmp_path, 1, "甲")
    write_chapter(tmp_path, 2, "乙")
    render_projections(tmp_path)
    tracking_dir = tmp_path / ".novelai" / "tracking"
    for name in taught:
        assert (tracking_dir / name).exists(), f"夹具坏了：{name} 这一步没把它写出来"
    before = {p.name: p.stat().st_mtime_ns for p in tracking_dir.glob("*.md")}

    ChapterStore(tmp_path).delete(2)

    touched = {
        p.name for p in tracking_dir.glob("*.md")
        if p.stat().st_mtime_ns != before.get(p.name)
    }
    missing = taught - touched
    assert not missing, (
        f"删章那一步没碰这些文件：{sorted(missing)} —— 它们会带着已删章节的信息"
        f"留在模型被教着去读的那只文件里（名单 B 实测={sorted(touched)}）"
    )


def test_the_deleted_mark_has_one_home():
    """「已删除」这个写法在源码里只许有一个产地（字符串常量那一级现数，不看注释）。

    两份文件、三处判定各写一遍同一种串，迟早出现"这里标了那里没标"——
    而读的人只能看见一份文件里两种说法并存。
    """
    tree = ast.parse(TRACKING_SOURCE.read_text(encoding="utf-8"))
    literals = [
        node.value
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant) and isinstance(node.value, str)
        and node.value == DELETED_MARK
    ]
    assert len(literals) == 1, f"「已删除」有 {len(literals)} 处字面量，应当只有 DELETED_MARK 那一处"

    src = TRACKING_SOURCE.read_text(encoding="utf-8")
    assert "f\"第{entry.order}章\" if entry else DELETED_MARK" in src, "append_timeline 没在问这个常量"


# ═══════════════ ⑤ 两半互不阻断（这一口自己的病长在同一处最容易复发的地方）═══════════════


def _boom(*_args, **_kwargs):
    raise OSError("夹具造的写盘失败")


def test_the_two_halves_are_guarded_separately():
    """`reconcile_after_delete` 里必须有**两个** try —— 一只文件一个。

    这条钉的是结构而不是行为，因为行为受顺序影响：时间线那一半先跑，
    所以"context 失败不影响时间线"那种测试只在今天成立，改一下顺序就静默失效。
    ⚠️ 而"共用一个 try"恰恰是本口在治的那个病的形状：一只文件卡住，另一只就整个跳过，
    外面那层 `_purge_derived` 的 try 只能证"没把删章搞崩"，证不了两只都被对过。
    """
    tree = ast.parse(TRACKING_SOURCE.read_text(encoding="utf-8"))
    method = next(
        node for node in ast.walk(tree)
        if isinstance(node, ast.FunctionDef) and node.name == "reconcile_after_delete"
    )
    guards = [stmt for stmt in method.body if isinstance(stmt, ast.Try)]
    assert len(guards) == 2, f"两半各自 try 变成了 {len(guards)} 个 try（应当正好 2）"


def test_a_timeline_write_failure_does_not_skip_the_position_pointer(tmp_path, monkeypatch):
    """时间线写不进去时，`context.md` 的指针**仍然必须**跟上。

    这一条是上一那句结构封条的**行为面**：只断言"代码里有两个 try"不够，
    还要证明真的互不阻断 —— 让第一半真的抛，看第二半有没有落成。
    """
    seed(tmp_path, ["甲", "乙"])
    write_chapter(tmp_path, 1, "甲")
    write_chapter(tmp_path, 2, "乙")
    monkeypatch.setattr(TrackingStateService, "_write_timeline", _boom)

    ChapterStore(tmp_path).delete(2)

    line = pointer_of(tmp_path)
    assert format_id(2) not in line, f"时间线卡住把位置指针也一起带走了：{line}"
    assert format_id(1) in line


def test_a_pointer_failure_does_not_skip_the_timeline(tmp_path, monkeypatch):
    """反方向：位置指针那半炸了，时间线的标注也不许跟着没。

    ⚠️ 今天时间线先跑，所以这条看着是白写的 —— 它防的是**有人把顺序调过来**
    （"先修指针再修时间线"读起来完全合理）。结构封条 + 这两条行为判据一起，
    才让"互不阻断"不依赖谁先谁后。
    """
    seed(tmp_path, ["甲", "乙"])
    write_chapter(tmp_path, 1, "甲")
    write_chapter(tmp_path, 2, "乙")
    monkeypatch.setattr(TrackingStateService, "_reconcile_context", _boom)

    ChapterStore(tmp_path).delete(2)

    marked = [r for r in timeline_rows(tmp_path) if _row_is_marked_deleted(r)]
    assert [_ROW.match(r).group(1) for r in marked] == [format_id(2)], \
        "指针那半炸了，时间线的标注也没了 ⇒ 两半其实是一个整体"
