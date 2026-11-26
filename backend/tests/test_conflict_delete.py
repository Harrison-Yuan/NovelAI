"""删掉一条矛盾：这条路必须一次到位，不许长出"内存里没了、盘上还在"的第二种事实。

起点是作者的一句「现在矛盾面板数据无法删除」。取证（拿《第九条》那份世界圣经的**副本**实跑
GET → DELETE → 再 GET）的结论是**后端这条路本身是通的** —— 于是这一族测试钉的不是"能不能删"，
而是那条路上会造出第二种事实的那个位置：

· **写盘没成时，内存里那一条已经摘掉了**。`WorldBibleManager` 按项目长期缓存，
  而 `conflicts` 这个 property 只在**指纹变了**时才重读 —— 写盘没成 ⇒ 指纹没变 ⇒ 它不重读。
  于是下一次 GET 对着盘上活得好好的那一条报"已经删掉了"，作者看到的是"我删了它，它还在"，
  而后端一重启那一条又回来了。
  ⚠️ **这一条不在端点里实现**（v1.31 我曾在那里手工记下原样再放回，v1.32 已删）：
  它住在产地 `WorldBible.save_module` 的影子里，六个分区、30 个调用点同改，
  判据是 `tests/test_asset_baseline.py` 的 **G 组**（append / remove / 改字段三种形状 +
  两道闸门各验一次）。这里只留一条真链上的证据：端点自己**不**处理这次失败。

前端那半边（两个入口共用一句措辞、删完刷候选区）见
`frontend-electron/src/lib/conflictDelete.test.ts`。
"""

import asyncio
import json
from pathlib import Path

import pytest
from fastapi import HTTPException

from app.api.endpoints import conflicts_new
from app.services.world_bible.manager import WorldBibleManager
from app.services.world_bible.models import (
    Conflict,
    ConflictStatus,
    ConflictType,
    Conflicts,
    DataSource,
)

CONF_FILE = ".novelai/world_bible/conflicts.json"


def call(coro):
    return asyncio.run(coro)


def seed(book: Path) -> None:
    """两条矛盾：一条作者手填、一条由 L1 候选采纳而来（面板上删的就是这两种来源）。"""
    wb = WorldBibleManager.get_instance(book)
    wb.storage.save_conflicts(
        Conflicts(
            conflicts=[
                Conflict(
                    id="cf_hand",
                    name="核证权之争",
                    type=ConflictType.PERSON_VS_PERSON,
                    description="谁有权把事实定下来",
                    status=ConflictStatus.PLANNING,
                    source=DataSource.USER,
                ),
                Conflict(
                    id="cf_l1",
                    name="季杳与猎手的追捕对抗",
                    type=ConflictType.PERSON_VS_NATURE,
                    description="季杳与猎手的追捕对抗",
                    status=ConflictStatus.ONGOING,
                    source=DataSource.L1_EXTRACTED,
                    origin_chapters=[6],
                ),
            ]
        )
    )


@pytest.fixture
def book(tmp_path):
    seed(tmp_path)
    return tmp_path


def disk_ids(book: Path):
    # `encoding="utf-8"` 不许省：省了用的是**这台机器**的默认编码，
    # 而盘上那一份是作者资产（中文）。第七次真跑（Windows runner = cp1252）在这一行炸出三条红：
    # `UnicodeDecodeError: 'charmap' codec can't decode byt…`。判据：`text_io_without_encoding_gaps`。
    disk = (book / CONF_FILE).read_text(encoding="utf-8")
    return [c["id"] for c in json.loads(disk)["conflicts"]]


def listed_ids(book: Path):
    res = call(conflicts_new.get_conflicts(project_path=str(book), status_filter=None, current_user=None))
    return [c["id"] for c in res.data["conflicts"]]


def test_a_delete_takes_it_off_the_disk_and_off_the_read_path(book):
    """删掉 ⇒ 盘上没这条了，读路也没这条了。两条一起成立才叫"删掉了"。"""
    res = call(conflicts_new.delete_conflict(conflict_id="cf_l1", project_path=str(book), current_user=None))
    assert res.success is True
    assert disk_ids(book) == ["cf_hand"], "盘上必须真的少了这一条"
    assert listed_ids(book) == ["cf_hand"], "盘上没了而读路还念着它，是同一件事的另一半"


def test_a_refused_write_leaves_the_conflict_list_untouched(book, monkeypatch):
    """🔴 写盘没成 ⇒ 这次删除**整体没有发生过**（内存里也不许先摘）。

    ⚠️ 注入的是**磁盘**那一下（`storage.save_conflicts`），不是 `save_module` 本身：
    回滚现在住在产地里面（`test_asset_baseline.py` 的 G 组），把整个方法换掉就等于把要验的
    那一格一起换掉 —— 判据会绿，而它验的是我自己写的那个假 `save_module`。
    旧版正是那样写的，v1.32 把原子性搬回产地之后它当场红，改这里。

    挑"**盘没变**"的那一种坏法也是有讲究的：指纹没变 ⇒ property 不重读 ⇒ 没有回滚的话
    这份假象一路活到重启（作者下次打开又看见它）。闸门拦下的那两种（陈旧 / 读不懂）
    由 G 组验，端点这一层只保证一件事：**它自己不处理这次失败**。
    """
    wb = WorldBibleManager.get_instance(book)

    def boom(*a, **kw):
        raise OSError(28, "No space left on device")

    monkeypatch.setattr(wb.storage, "save_conflicts", boom)

    with pytest.raises(HTTPException) as caught:
        call(conflicts_new.delete_conflict(conflict_id="cf_l1", project_path=str(book), current_user=None))
    assert caught.value.status_code == 500

    assert disk_ids(book) == ["cf_hand", "cf_l1"], "写盘没成，盘上当然一个字都不该少"
    assert listed_ids(book) == ["cf_hand", "cf_l1"], (
        "读路也不许先把它念没了 —— 这一次删除没有发生，界面就不能演成它发生了"
    )


def test_an_unknown_id_says_so_and_changes_nothing(book):
    """id 对不上（面板手里那份是旧的）⇒ 404，而不是"删好了"。

    这一条不是装饰：作者删的那一条如果早被别的通路改掉了名字，静默成功会让他以为
    屏幕上还在的那一条已经被删了 —— 而它跟没被删过一样。
    """
    with pytest.raises(HTTPException) as caught:
        call(conflicts_new.delete_conflict(conflict_id="cf_gone", project_path=str(book), current_user=None))
    assert caught.value.status_code == 404
    assert disk_ids(book) == ["cf_hand", "cf_l1"]
    assert listed_ids(book) == ["cf_hand", "cf_l1"]
