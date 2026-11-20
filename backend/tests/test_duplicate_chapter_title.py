"""建一章与书里已有的章同名时，回执要点名（不拦）。

这一族与 `test_tracking_after_delete.py` 是同一个现象的两半：
前者治的是"陈旧的位置账本把已删章的标题递给模型"，这一族治的是
"就算重名了，系统也一个字都不说"。

盘上的凭据（作品 372bf698 的 `timeline.md`，追加式事件日志所以三次都在）：

```
chapter_00002 | 第2章 | 清场夜   ← 后来被作者删了
chapter_00003 | 第3章 | 坠舰     ← 后来被作者删了
chapter_00010 | 第2章 | 清场夜   ← 复用
chapter_00011 | 第3章 | 坠舰     ← 复用
```

而今天**没有任何一层知道"重名"这件事**：`ChapterStore.create` 抛的
`ChapterNameCollision` 判的是**文件名**被别的编号占用（`chapter_store.py:50-51`），
文件名是 `编号+标题` 的投影、编号唯一 ⇒ 同名标题永远撞不上 ⇒ 建章静默成功。
"""

import asyncio
from pathlib import Path

import pytest

from app.novel_services.data import story_state
from app.services.chapter.chapter_store import ChapterStore
from app.services.project.project_context import project_context
from app.tools import presentation
from app.tools.atomic import file_tools
from app.tools.atomic.file_tools import (
    _duplicate_title_peers,
    _duplicate_title_sentence,
)

DUPLICATE_HEAD = "重名："
MARK = "也叫这个名"


@pytest.fixture
def work(tmp_path, monkeypatch):
    """把工具指向这一时目录里的一部书（与 `test_craft_loading_reminder` 同一套绑法）。"""
    (tmp_path / "chapters").mkdir(parents=True, exist_ok=True)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_get_project_path", lambda: tmp_path)
    monkeypatch.setattr(file_tools, "_current_attribution", lambda: ("sess_dup", 1))
    monkeypatch.setattr(
        story_state, "schedule_auto_update", lambda project, chapter_no, content: None
    )
    return tmp_path


def create(title, body="正文一段"):
    return asyncio.run(file_tools._create_chapter_fn(title=title, content=body))


# ═══════════════ 点名 ═══════════════


def test_creating_a_chapter_named_like_a_live_one_names_it(work):
    first = create("清场夜")
    again = create("清场夜")

    assert again.success is True, "这一条判据不许变成闸门：重名照建，只是要说出来"
    assert again.data["chapter_no"] != first.data["chapter_no"]
    assert DUPLICATE_HEAD in again.message, f"重名却什么都没点名：{again.message}"
    assert "第1章「清场夜」" in again.message and first.data["chapter_id"] in again.message, \
        "点名要点到**哪一章**（位置+标题+身份），只说「有重名」等于没说"


def test_a_unique_title_says_nothing_about_duplicates(work):
    """正例：没有重名时那一句一个字都不出现。

    每建一章都提"注意重名"，第三条章就会让模型以为这本书一直在重名。
    """
    msg = create("采季").message
    assert DUPLICATE_HEAD not in msg and MARK not in msg
    assert create("采季下").message.count(DUPLICATE_HEAD) == 0


def test_the_notice_names_every_live_twin(work):
    create("坠舰")
    create("坠舰")
    third = create("坠舰")

    assert "chapter_00001" in third.message and "chapter_00002" in third.message, \
        "三章同名时只点前两章里的一个，读的人仍然不知道有几章撞了"
    assert len(_duplicate_title_peers(work, ChapterStore(work).create("坠舰"))) == 3


# ═══════════════ 边界：射程只有在册面 ═══════════════


def test_the_boundary_is_the_live_surface_not_the_whole_history(work):
    """**已知边界**，不是漏写：已删章节的同名不判。

    把这条钉住有两个理由。① 它决定作者能不能把"重名不再静默"当成已经修完的东西 ——
    今天治住的是"两章同时在书里叫一个名"，作者报的那个现象（捡回**已删**章的旧名）
    由 `test_tracking_after_delete.py` 那一族治；② 已删章的标题没有任何便宜又诚实的事实源
    （`chapters.json` 按设计只放编号与顺序，`timeline.md` 是渲染出去的视图，
    版本快照里有 H1 但那要在每次建章时扫全书目录）。
    将来真要把射程扩到历史面，**必须先把这条改成新的读数**，不许让它悄悄变绿。

    ⚠️ 这条返过一次工：第一版只 create → delete → create，`timeline.md` 里一个字都没有
    （建章工具不写时间线，那是 `agent_node` 记账那一步写的），于是"拿 timeline.md 当状态读回"
    那种实现也能原样通过 —— 一条在两种相反实现下同绿的判据等于没有这条（变异 r10 实测）。
    所以现在**把已删章的那一行真铺进时间线**，让两种射程在这里必须分道。
    """
    from app.langgraph_agent.tracking_state import TrackingStateService
    from app.services.chapter.chapter_identity import format_id

    first = create("清场夜")
    ChapterStore(work).delete(first.data["chapter_no"])
    # 作者报的那个现象就长这样：章没了，可它那一行还留在模型被教着去读的文件里。
    TrackingStateService(work).append_timeline(
        first.data["chapter_no"], "清场夜", 100, f"[Agent写入] {format_id(1)}"
    )
    assert "清场夜" in TrackingStateService(work).timeline_file.read_text(encoding="utf-8"), \
        "夹具坏了：已删章的标题本来就该还在时间线里，否则这条没有对立面可比"

    again = create("清场夜")

    assert again.success is True
    assert DUPLICATE_HEAD not in again.message, \
        "读数变了：已删章也开始被点名 —— 先去把本条的边界说明改掉，再谈这个实现"


# ═══════════════ 一个家 ═══════════════


def test_the_twin_judgement_has_one_home(work):
    """判重名只有一处写法（`_duplicate_title_peers`），作者侧那一行只端不算。

    `presentation.py` 里出现 `list_chapters` 就是第二个家：两处各自数一遍，
    迟早一处说"重名了"、另一处说"没有"，而读的人只会信自己看到的那一行。
    """
    assert "list_chapters" not in Path(presentation.__file__).read_text(encoding="utf-8")
    assert "duplicate_titles" in Path(presentation.__file__).read_text(encoding="utf-8")

    assert _duplicate_title_sentence([]) == "", "没重名时措辞函数必须回空串，不是回一句「没有重名」"


def test_the_author_side_line_carries_it(work):
    """作者看的那一行（过程面板）也带上重名，且只在真重名时多字。"""
    create("甲")
    result = create("甲")
    shown = presentation._create_chapter({"title": "甲"}, result)

    assert MARK in shown.headline, f"模型收到了点名，作者那一行却没有：{shown.headline}"

    clean = create("乙")
    assert presentation._create_chapter({"title": "乙"}, clean).headline == "新建了章节《乙》"
