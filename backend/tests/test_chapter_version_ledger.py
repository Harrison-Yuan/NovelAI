"""版本账本与盘上事实对不对得上 —— 账本坏了不许当没历史，撞号不许踩掉旧快照。

真缺陷（2026-10-16 实测，读数记在 docs/launch-checklist.md 文首 v3.9 那段）：
`_load_manifest` 把读不懂的 manifest 用 `except → 返回 versions: []` 容错掉
（注释还写着"将重新创建"，看着完全合理）。于是下一次保存把版本号**算回 1**，
而快照文件名是 `v{版本号:03d}_{秒级时间戳}.md` ⇒ 同一秒内正好撞上原来 v001 的名字
⇒ `write_text` **把作者的第一版初稿原样覆盖掉**。实测读数：

    读一遍历史（作者打开版本面板）: []
    再存一次（⌘S）                : 没有抛异常
    manifest 现在的版本           : [(1, 'manual_save')]
    被改写的快照文件              : ['v001_1792397409.md']   ← 这一行才是事故

v002 / v003 侥幸保住**只是因为它们的名字没撞**，不是这套东西有防线。
所以这里的判据只有两条：**索引读不懂就回事实重算**（不许清空事实）、
**要写的快照名字已经被占用就拒绝**（宁可这次保存被拒，绝不踩掉作者写过的一版）。
"""

import ast
import inspect
import json
import textwrap
import time
from pathlib import Path

import pytest

from app.api.endpoints import project as api
from app.novel_services.data import chapter_version_manager as cvm
from app.novel_services.data.chapter_version_manager import (
    ChapterVersionManager,
    VersionSnapshotCollision,
    snapshot_versions_from_names,
)
from app.services.chapter.chapter_store import ChapterStore, VersionBackupFailed
from app.services.chapter.chapter_text import body_of
from app.services.summary.storage_config import StorageConfig

CID = "chapter_00001"
FIRST_DRAFT = "# 开局\n\n他推开门，走进雨里。\n"


# ==================== A. 纯函数：从文件名重造账本 ====================


def test_names_become_ascending_ledger_entries():
    versions = snapshot_versions_from_names(["v002_2000.md", "v001_1000.md", "v003_3000.md"])
    assert [v["version"] for v in versions] == [1, 2, 3]
    assert [v["file"] for v in versions] == ["v001_1000.md", "v002_2000.md", "v003_3000.md"]
    assert [v["timestamp"] for v in versions] == [1000, 2000, 3000]


def test_rebuilt_entries_admit_they_do_not_know_the_source():
    """来源标空串而不是编一个：空来源落在里程碑档（不随时间衰减），
    撤回侧则报"无归属"。假装知道来源才是最坏的（会把初稿当成一次普通手改衰减掉）。"""
    versions = snapshot_versions_from_names(["v007_1000.md"])
    assert versions[0]["source"] == ""
    assert "word_count" not in versions[0], "字数算不出来就缺着，不许填 0（0 是一个具体的假数字）"
    assert "pinned" not in versions[0], "不许假装这一版被钉过"


def test_duplicate_version_numbers_keep_the_earliest_snapshot():
    """重号只可能来自"账本坏了 ⇒ 版本号算回 1 ⇒ 同一秒写出同名文件"这类事故。

    留**时间戳最早**那一份 = 留作者更早写下的字，也正是今天会被静默覆盖掉的那一份。
    这条判据是整个模块里最容易写反的一处（"新的覆盖旧的"在别处都是对的），所以单独钉。
    """
    versions = snapshot_versions_from_names(["v001_5000.md", "v001_1000.md", "v001_9000.md"])
    assert len(versions) == 1
    assert versions[0]["file"] == "v001_1000.md"
    assert versions[0]["timestamp"] == 1000


@pytest.mark.parametrize(
    "junk",
    ["manifest.json", "notes.md", "v004_nots.md", "v00_1000.md", "x001_1000.md", "v001_1000.md.tmp"],
)
def test_non_snapshot_names_are_ignored(junk):
    assert snapshot_versions_from_names([junk]) == []


def test_empty_input_is_empty_ledger():
    assert snapshot_versions_from_names([]) == []


def test_four_digit_version_numbers_survive_the_three_digit_writer():
    """文件名用 `%03d` 写，但读的时候不许假定它只有三位（超 999 版之后会漂）。"""
    assert snapshot_versions_from_names(["v1200_1000.md"])[0]["version"] == 1200


# ==================== B. 真盘：账本坏了之后历史还在不在 ====================


@pytest.fixture
def book_with_history(tmp_path):
    """一部写过四版的作品：盘上有 3 个快照（v001 就是我们要保住的那份初稿）"""
    (tmp_path / "chapters").mkdir(parents=True)
    store = ChapterStore(tmp_path)
    entry = store.create("开局", "他推开门，走进雨里。")
    for body in ("第二稿。", "第三稿。", "第四稿。"):
        store.save_content(entry.chapter_no, body, force_version=True)
    return tmp_path, entry.chapter_no


def _manifest_path(project: Path) -> Path:
    versions_dir = StorageConfig.get_chapter_versions_dir(project, create=False)
    return versions_dir / CID / ChapterVersionManager.MANIFEST_FILE


def _snapshot_files(project: Path) -> list:
    versions_dir = StorageConfig.get_chapter_versions_dir(project, create=False)
    return sorted(p.name for p in (versions_dir / CID).glob("v*.md"))


def test_corrupt_ledger_still_lists_every_snapshot(book_with_history):
    """判据本身：账本读不懂 ⇒ 历史**不许**变成空列表。"""
    project, _ = book_with_history
    mgr = ChapterVersionManager(project)
    manifest = _manifest_path(project)
    before = [(v["version"], v["source"]) for v in mgr.list_versions(CID)]
    assert len(before) == 3, "前提：三版历史好好在账上"

    raw = manifest.read_text(encoding="utf-8")
    manifest.write_text(raw[: len(raw) // 2], encoding="utf-8")  # 截断成非法 JSON

    after = ChapterVersionManager(project).list_versions(CID)
    assert [v["version"] for v in after] == [1, 2, 3]
    assert all(v["source"] == "" for v in after), "重建出来的来源要如实标未知"


def test_the_first_draft_survives_a_corrupt_ledger(book_with_history):
    """这一条是 v3.9 事故的另一半：初稿的**内容**不许被下一次保存踩掉。"""
    project, _ = book_with_history
    mgr = ChapterVersionManager(project)
    first_name = mgr.list_versions(CID)[0]["file"]
    first_body = mgr.get_version_content(CID, 1)
    assert first_body and "他推开门" in first_body, "前提：v001 里是初稿"

    manifest = _manifest_path(project)
    manifest.write_text("{ 这不是 JSON", encoding="utf-8")

    # 作者接着写、接着按 ⌘S —— 这一步在修之前就够把 v001 覆盖掉
    ChapterStore(project).save_content(1, "第五稿。", force_version=True)

    kept = (manifest.parent / first_name).read_text(encoding="utf-8")
    assert kept == first_body, "第一版初稿必须一字不改地还在"
    assert ChapterVersionManager(project).get_version_content(CID, 1) == first_body, "还捞得回来"


def test_the_next_version_number_never_goes_backwards(book_with_history):
    """版本号倒退 = 撞名 = 覆盖。重建之后接着存，号只许往上走。"""
    project, _ = book_with_history
    manifest = _manifest_path(project)
    manifest.write_text("[]", encoding="utf-8")  # 合法 JSON，但形状不是账本

    mgr = ChapterVersionManager(project)
    entry = mgr.save_version(CID, "# 开局\n\n新写的一版。", source="manual_save")

    assert entry["version"] == 4, f"盘上已有 v001..v003，下一版必须是 4，实际 {entry['version']}"
    assert len(_snapshot_files(project)) == 4


def test_rebuilt_entries_land_in_the_tier_that_never_decays(book_with_history):
    """重建出来的条目必须落在**里程碑档**，而不是跟着作者的键盘被衰减掉。

    这是 `source=""` 真正买到的东西：`_tier_of` 判的是"不是编辑器产出的就算里程碑"，
    所以来源未知的那一版不会被时间衰减曲线吃掉。
    把它填成 `manual_save`（看起来更"正常"）就等于把捞回来的初稿重新放回会被丢的那一档。
    """
    project, _ = book_with_history
    _manifest_path(project).write_text("{ 坏", encoding="utf-8")

    mgr = ChapterVersionManager(project)
    rebuilt = mgr.list_versions(CID)
    assert rebuilt, "前提：重建出了历史"
    assert {mgr._tier_of(v["source"]) for v in rebuilt} == {"milestone"}


def test_the_next_number_follows_the_largest_entry_not_the_last_one(book_with_history):
    """账本合法但**顺序乱**（被别的工具改写过）时：读出来要升序，下一号接在最大号之后。

    两件事都靠"顺序由读侧统一保证"才成立：`list_versions` 对外承诺升序，
    `_decay_doomed` 的入参前提也是升序（它按"每桶最后一个 = 该时段最新"留版），
    而"数组末尾就是最大号"不是盘上的事实——猜错的后果就是撞名覆盖。
    """
    project, _ = book_with_history
    manifest = _manifest_path(project)
    data = json.loads(manifest.read_text(encoding="utf-8"))
    data["versions"] = list(reversed(data["versions"]))
    manifest.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")

    mgr = ChapterVersionManager(project)
    entry = mgr.save_version(CID, "# 开局\n\n乱序之后新的一版。")

    assert entry["version"] == 4, f"下一号应是 4，实际 {entry['version']}"
    assert [v["version"] for v in mgr.list_versions(CID)] == [1, 2, 3, 4]


@pytest.mark.parametrize("bad_json", ['{"versions": null}', "[]", '{"versions": "nope"}', "{}"])
def test_each_unusable_shape_is_rebuilt_not_emptied(book_with_history, bad_json):
    """`json.loads` 成功不等于读得懂：形状不对的账本走的是同一条出路——按盘上的快照重建。

    来源不止一种：被别的工具改写、同步盘合并出一个 `{}`、将来加字段加错。
    把它们交给 `save_version` 的结果与读失败一模一样（版本号算回 1 ⇒ 撞名 ⇒ 覆盖初稿），
    所以不分情形，一律回事实重算。
    `{"versions": []}` **不在这里** —— 它是一个说得通的声明（"这一章还没存过版本"），
    与"账本读不懂"是两件事，混在一起处理就会把作者的"确实没历史"也当成事故。
    """
    project, _ = book_with_history
    _manifest_path(project).write_text(bad_json, encoding="utf-8")

    versions = ChapterVersionManager(project).list_versions(CID)
    assert [v["version"] for v in versions] == [1, 2, 3], f"{bad_json} 之后历史不该变成空"


def test_rebuilding_the_ledger_writes_nothing(book_with_history):
    """读函数不许有写副作用：重建只发生在内存里，落盘交给下一次真保存。

    否则"作者打开版本面板看了一眼"就会改写历史账本 —— 而那次查看可能正因为盘要满了。
    """
    project, _ = book_with_history
    manifest = _manifest_path(project)
    broken = "{ 坏掉的账本"
    manifest.write_text(broken, encoding="utf-8")

    ChapterVersionManager(project).list_versions(CID)

    assert manifest.read_text(encoding="utf-8") == broken, "读一遍不许把坏账本改掉"
    assert not list(manifest.parent.glob("*.tmp*")), "原子写也不许留下临时文件"


def test_a_chapter_that_never_had_history_still_reads_empty(tmp_path):
    """反向对照：① "确实没历史" 与 ② "账本读不懂" 必须是两条路。

    把这条也当成"重建"，就等于每次读一个没历史的章都喷一条事故日志，
    而告警一旦天天响就没有人再看它（本仓的原话：误报会让机制被无视）。
    """
    (tmp_path / "chapters").mkdir(parents=True)
    versions_dir = StorageConfig.get_chapter_versions_dir(tmp_path, create=False)

    assert ChapterVersionManager(tmp_path).list_versions(CID) == []
    assert not (versions_dir / CID).exists(), "读一个没历史的章，不许为它建出目录与账本"


def test_the_rebuild_leaves_a_trace_in_the_log(book_with_history, monkeypatch):
    """坏过这件事要留下痕迹，否则运维只知道"历史突然少了两版"。

    为什么不用 caplog：本项目的 logger 来自 `logging_config.get_logger`，
    它不经过 pytest 的 root handler 捕获（caplog.text 恒空）——同一件事在
    `test_answer_writer.py:247-253` 已经踩过一次，那就自己接住。
    """
    project, _ = book_with_history
    _manifest_path(project).write_text("{ 坏", encoding="utf-8")

    seen: list = []

    class _Recorder:
        def warning(self, msg, *args, **kwargs):
            seen.append(str(msg))

        def __getattr__(self, name):
            return lambda *args, **kwargs: None

    monkeypatch.setattr(cvm, "logger", _Recorder())

    ChapterVersionManager(project).list_versions(CID)

    assert len(seen) == 1, f"重建没喊出声，或喊了两次：{seen}"
    text = seen[0]
    assert "读不懂" in text and "重建" in text, text
    assert "3 版" in text, f"痕迹里要说清重建成几版：{text}"


# ==================== C. 撞号就拒绝，绝不覆盖 ====================


def test_a_taken_snapshot_name_is_refused_rather_than_overwritten(tmp_path):
    """账本说"下一版是 v001"，而盘上 v001 已经存在 ⇒ 必须拒。

    这条不靠"账本正好坏了"来触发：直接摆出"账本与盘不对账"这个状态，
    于是它挡的是**任何**让版本号倒退的东西（手改账本、将来的 bug、同步盘合并出的旧文件）。
    """
    (tmp_path / "chapters").mkdir(parents=True)
    versions_dir = StorageConfig.get_chapter_versions_dir(tmp_path)
    chapter_dir = versions_dir / CID
    chapter_dir.mkdir(parents=True)

    now = int(time.time())
    # 把"下一版可能叫什么"的所有名字都先占住（跨秒也要能撞），里面是作者写过的一版
    taken = {}
    for ts in (now, now + 1, now + 2):
        name = f"v001_{ts}.md"
        (chapter_dir / name).write_text("# 开局\n\n不能被踩掉的那一版。\n", encoding="utf-8")
        taken[name] = (chapter_dir / name).read_text(encoding="utf-8")

    # 账本合法但为空 ⇒ new_version = 1 ⇒ 一定撞上上面那些名字
    (chapter_dir / ChapterVersionManager.MANIFEST_FILE).write_text(
        json.dumps({"chapter_id": CID, "versions": []}), encoding="utf-8"
    )

    with pytest.raises(VersionSnapshotCollision) as got:
        ChapterVersionManager(tmp_path).save_version(CID, "新写的一版", source="manual_save")
    assert got.value.chapter_id == CID

    for name, text in taken.items():
        assert (chapter_dir / name).read_text(encoding="utf-8") == text, f"{name} 被覆盖了"


def test_the_collision_refusal_reaches_the_author_as_backup_failed(tmp_path):
    """两条闸门要串起来才算数：快照撞号 ⇒ `_backup` 包成 `VersionBackupFailed`
    ⇒ 正文一字不写 ⇒ 接口回那句"磁盘上的正文一个字没动"。

    少了这一条，撞号就只是另一个地方的一个 500，而作者以为存好了。
    """
    (tmp_path / "chapters").mkdir(parents=True)
    store = ChapterStore(tmp_path)
    entry = store.create("开局", "他推开门，走进雨里。")
    chapter_path = entry.path

    versions_dir = StorageConfig.get_chapter_versions_dir(tmp_path)
    chapter_dir = versions_dir / CID
    chapter_dir.mkdir(parents=True, exist_ok=True)
    now = int(time.time())
    for ts in (now, now + 1, now + 2):
        (chapter_dir / f"v001_{ts}.md").write_text(FIRST_DRAFT, encoding="utf-8")
    (chapter_dir / ChapterVersionManager.MANIFEST_FILE).write_text(
        json.dumps({"chapter_id": CID, "versions": []}), encoding="utf-8"
    )

    before = chapter_path.read_text(encoding="utf-8")
    with pytest.raises(VersionBackupFailed):
        store.save_content(entry.chapter_no, "这次要覆盖上去的新稿。", force_version=True)

    assert chapter_path.read_text(encoding="utf-8") == before, "正文必须一字未动"
    assert body_of(chapter_path.read_text(encoding="utf-8")) == "他推开门，走进雨里。"
    for ts in (now, now + 1, now + 2):
        assert (chapter_dir / f"v001_{ts}.md").read_text(encoding="utf-8") == FIRST_DRAFT


def test_the_collision_type_carries_what_a_human_message_needs():
    err = VersionSnapshotCollision(CID, 7, "v007_1000.md")
    assert (err.chapter_id, err.version, err.file_name) == (CID, 7, "v007_1000.md")
    assert "v007" in str(err) and CID in str(err)


def _refusal_text_of(cause: Exception) -> str:
    return api._backup_refusal_text(VersionBackupFailed(CID, cause))


def test_the_collision_refusal_tells_a_different_next_step_than_the_disk_full_one():
    """两种被拒共用一句 = 把作者支去做错的那件事。

    · 版本目录写不进（盘满/权限）：照话做就能继续——腾出空间再存一次；
    · 快照撞号：同一个号**还会再撞**，"再试一次"是错的指引，此刻要紧的是先把已有历史备份一份。
    判据取"两句必须不同"加上"撞号那句不许复述与真因无关的那条指令"，不逐字钉措辞。
    """
    disk_full = _refusal_text_of(OSError(28, "No space left on device"))
    collision = _refusal_text_of(VersionSnapshotCollision(CID, 1, "v001_1000.md"))

    assert disk_full != collision, "两种被拒付的是同一个指引 = 其中一种一定是错的"
    assert "磁盘没有满" not in collision
    assert "再试一次" not in collision
    assert ("拷一份" in collision) or ("提交" in collision), "撞号时必须给出保住现有历史的那个动作"


def test_both_refusal_texts_lead_with_the_thing_the_author_cares_about():
    """被拒的那一刻作者唯一关心的是手上这稿还在不在 ⇒ 两句都得先讲这个，且不喷代码名。"""
    for cause in (OSError(28, "No space left on device"),
                  VersionSnapshotCollision(CID, 1, "v001_1000.md")):
        text = _refusal_text_of(cause)
        assert "一个字没动" in text
        assert "version_backup_failed" not in text
        assert type(cause).__name__ not in text, "异常类型名是代码名，不该上屏"


def _tree_of(fn) -> ast.AST:
    """把一个函数的源码解析成 AST。

    `inspect.getsource` 对**类里的方法**会带上类体缩进，直接 `ast.parse` 必 IndentationError
    （本仓真摔过一次）⇒ 先 `textwrap.dedent`。
    """
    return ast.parse(textwrap.dedent(inspect.getsource(fn)))


def test_the_branch_is_made_by_type_not_by_guessing_at_text():
    """分岔的判据必须是**类型**（`isinstance(e.cause, VersionSnapshotCollision)`）。

    按 `str(e.cause)` 里有没有某个词来猜，今天恰好也能分对，但它会在任何一次
    改文案/改异常消息时静默失效——而失效的后果是作者又被指去做错的那件事。
    本仓的老规矩：能落到形状上的判据就别停在文字上。
    """
    tree = _tree_of(api._backup_refusal_text)
    guards = [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "isinstance"
    ]
    assert guards, "这句人话的分岔不再按类型判 ⇒ 它是在靠字符串猜真因"
    typed = any(
        isinstance(g.args[1], ast.Name) and g.args[1].id == "VersionSnapshotCollision"
        for g in guards
    )
    assert typed, "分岔要认的是 VersionSnapshotCollision 这个类型，不是它消息里的字"


# ==================== D. 落盘要原子（半截文件的产地） ====================


def _calls_named(tree: ast.AST, name: str) -> list:
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == name
    ]


def test_no_direct_write_text_left_in_the_version_manager():
    """本模块不许再有 `路径.write_text(...)`：落盘一律走 `_atomic_write_text`。

    钉形状而不是钉"我测了崩溃"——崩溃测不出来，而 `write_text` 就是半截文件的产地。
    同一目录里的 `chapter_manifest.py:101-104` 早就把这条后果写进注释了
    （"非原子写一次崩溃就会留下半截 JSON，然后 load 永久报错"），版本库是这一族的漏网者。
    """
    tree = ast.parse(Path(cvm.__file__).read_text(encoding="utf-8"))
    offenders = [node.lineno for node in _calls_named(tree, "write_text")]
    assert not offenders, f"这些行还在直接覆写文件（崩溃会留半截）：{offenders}"


def test_atomic_write_leaves_no_temp_file_behind(book_with_history):
    project, _ = book_with_history
    manifest = _manifest_path(project)
    ChapterVersionManager(project)._save_manifest(
        CID, {"chapter_id": CID, "versions": []}
    )
    assert json.loads(manifest.read_text(encoding="utf-8"))["versions"] == []
    assert not list(manifest.parent.glob("*.tmp")), "原子写失败路径之外不该留下临时文件"
