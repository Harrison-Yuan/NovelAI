"""账本是 L1 的投影 —— 可重算性契约。

以前这个文件分两组：A 组如实记下"就地增量合并今天是怎么脏的"，B 组用
`xfail(strict=True)` 声明投影必须满足的性质。**投影落地之后 A 组随旧路径一起删除**
（文件在、行为没了，留着只会挡住后来人的路），B 组摘掉标记、改站到真正的投影入口上。

摘标记这件事本身是个陷阱：旧实现里 `merge_updates` 已经不存在，B 组若继续调它，
会拿到一个 `AttributeError` —— 而**任何异常在 xfail 眼里都算"如期失败"**，
于是五条测试全体"通过"，测试文件一片绿，实际一条都没验证。
所以这里的每条都重写为直接对着 `fold_updates` / `compute_state` / `get_state` 断言。

要钉的性质（对应 docs/creation-scenarios.md §5.1 律一的三条）：
  可重算   → 回退/删章/重跑导入都不需要"通知账本"
  幂等     → 同一章喂两次不改变结果
  顺序无关 → 喂入顺序不改变结果
  不被直写 → 没有 update_story_state 这个工具了（在 test_module_imports 里钉）
"""

import copy
import json
import os

import pytest

from app.novel_services.data import story_state
from app.services.chapter.chapter_store import ChapterStore
from app.services.summary.storage_config import StorageConfig


def make_project(tmp_path, titles):
    store = ChapterStore(tmp_path)
    return [store.create(t, "正文内容。").chapter_no for t in titles]


def write_l1(project, chapter_no, block, events=None, extracted_at="2026-01-01T00:00:00"):
    """往 l1_index 里放一个最小可用的 L1 原子单元

    只写投影真正会读的字段：`unit_id`（规范身份）、`story_state` 区块、
    `metadata.extracted_at`。造一份"和提取器输出一样全"的 L1 不是本文件的职责，
    那样反而会把契约绑在提取器的字段细节上。

    ⚠️ 事件走 `events=` 而不是塞进 `block`：账本的 story_state 区块
    （`StoryStateExtraction`）**根本没有 events 字段** —— 时间线的来源是
    `graph_data` 里的 Event 节点。第一次写这版测试时把事件塞进了区块，
    结果是六条测试拿到空时间线：一个不合真型的夹具能同时骗过实现和测试，
    这就是把契约绑在真实产出形态上的理由。
    """
    from app.services.chapter.chapter_identity import format_id

    chapter_id = format_id(chapter_no)
    nodes = [
        {
            "label": "Event",
            "properties": {
                "summary": str(e.get("summary", "")).strip(),
                "persons": [p for p in (e.get("entities") or []) if isinstance(p, str)],
            },
        }
        for e in (events or [])
        if str(e.get("summary", "")).strip()
    ]
    path = StorageConfig.get_l1_index_file(project, chapter_id)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(
            {
                "unit_id": chapter_id,
                "metadata": {"chapter_id": chapter_id, "extracted_at": extracted_at},
                "story_state": block,
                "graph_data": {"nodes": nodes, "edges": []},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )
    return path


def ch(characters=None, foreshadowing=None, **extra):
    block = dict(extra)
    if characters is not None:
        block["characters"] = characters
    if foreshadowing is not None:
        block["foreshadowing"] = foreshadowing
    return block


EV_CH1 = [{"summary": "林九开棺", "entities": ["林九"]}]
EV_CH2 = [{"summary": "林九坠崖", "entities": ["林九"]}]

CH1 = ch(
    characters=[{"name": "林九", "status": "清醒", "aliases": ["九哥"]}],
    foreshadowing=[{"description": "玉佩里的残魂", "status": "planted"}],
)
CH2 = ch(
    characters=[{"name": "林九", "status": "重伤"}],
    foreshadowing=[{"description": "崖底的剑痕", "status": "planted"}],
)

# fold_updates 吃的是 **updates 形态**（updates_from_l1 的产出，不是 L1 原始区块）：
# entities + events + foreshadowing 三类。直接喂 CH1/CH2 会拿到一份没有事件的账，
# 于是"时间线幂等""时间线定序"两条断言悄悄退化成恒真。
U1 = {"characters": [{"name": "林九", "status": "清醒", "aliases": ["九哥"]}],
      "events": EV_CH1,
      "foreshadowing": [{"description": "玉佩里的残魂", "status": "planted"}]}
U2 = {"characters": [{"name": "林九", "status": "重伤"}],
      "events": EV_CH2,
      "foreshadowing": [{"description": "崖底的剑痕", "status": "planted"}]}


@pytest.fixture(autouse=True)
def _clean_cache():
    """投影带进程内缓存，测试之间必须互不可见

    不隔离的话会出现最难查的那种失败：单独跑通、按字母序一起跑就红，
    因为前一个测试写的 L1 还留在同一个 str(tmp_path) 键下。
    """
    story_state.clear_state_cache()
    yield
    story_state.clear_state_cache()


# ═══════════════════════════════════════════════════════════
# 输入侧：账本唯一依赖 L1
# ═══════════════════════════════════════════════════════════

def test_updates_from_l1_depends_on_nothing_but_the_l1_unit():
    """同一份 L1 → 同一份 updates，是投影成立的数据前提

    如果 `updates_from_l1` 偷偷读了现有账本做去重，"从 L1 重算"就不是等价替换，
    整个投影方案作废。
    """
    l1 = {
        "unit_id": "chapter_00001",
        "story_state": {
            "characters": [{"name": "林九", "status": "清醒", "aliases": ["九哥"]}],
            "foreshadowing": [{"description": "玉佩里的残魂", "status": "planted"}],
        },
    }

    assert story_state.updates_from_l1(l1) == story_state.updates_from_l1(l1)


def test_updates_from_l1_falls_back_to_graph_data_for_older_l1():
    """老书的 L1 没有 story_state 区块 —— 不能把它们的账算成空

    顺带钉住回填优先级：Person 自带描述时以描述为准，State 节点只填描述为空的实体。
    """
    l1 = {
        "graph_data": {
            "nodes": [
                {"label": "Person", "properties": {"name": "林九", "description": "少年剑客"}},
                {"label": "Person", "properties": {"name": "沈砚", "description": ""}},
                {"label": "State", "properties": {"entity": "沈砚", "attribute": "境界", "value": "炼气"}},
                {"label": "Event", "properties": {"summary": "林九开棺", "persons": ["林九"]}},
            ],
            "edges": [],
        },
        "tree_data": {},
    }

    updates = story_state.updates_from_l1(l1)
    by_name = {c["name"]: c for c in updates["characters"]}

    assert set(by_name) == {"林九", "沈砚"}
    assert by_name["林九"]["status"] == "少年剑客", "有描述却被 State 覆盖了"
    assert by_name["沈砚"]["status"] == "境界: 炼气", "空描述没被 State 节点回填"
    assert updates["events"][0]["summary"] == "林九开棺"


def test_compute_state_skips_l1_without_a_usable_identity(tmp_path):
    """认不出规范身份的 L1 跳过，但**不许**为它编一个章号

    拿文件名下标或"第N章"凑数，会把一章的内容记到另一章头上 —— 那比少一章糟得多。
    """
    p = tmp_path
    (p / "l1").mkdir()
    StorageConfig.get_l1_index_dir(p).mkdir(parents=True, exist_ok=True)
    (StorageConfig.get_l1_index_dir(p) / "chapter_00009.json").write_text(
        json.dumps({"unit_id": "", "story_state": {"characters": [{"name": "幽灵", "status": ""}]}}),
        encoding="utf-8",
    )
    write_l1(p, 9, ch(characters=[{"name": "林九", "status": "清醒"}]))

    state = story_state.compute_state(p)
    # 同一章号：坏文件被跳过，好文件照常进账
    assert state["computed_from_chapters"] == [9]
    assert [c["name"] for c in state["characters"]] == ["林九"]


# ═══════════════════════════════════════════════════════════
# 幂等与顺序无关
# ═══════════════════════════════════════════════════════════

def test_fold_is_idempotent_replaying_the_same_chapter():
    """同一章喂两遍，账本逐字段不变

    旧实现的时间线是无条件 `append`，重跑一次 `reverse_import` 就把整条时间线记两遍。
    幂等是"派生数据可以随便重算"的底线。
    """
    once = story_state.fold_updates([(1, U1), (2, U2)])
    twice = story_state.fold_updates([(1, U1), (2, U2), (1, U1), (2, U2)])

    assert once == twice
    assert len(once["timeline"]) == 2, "两份都没事件的话这条幂等是恒真的"


def test_fold_is_order_independent():
    """乱序喂同一批 updates，结果必须完全相同

    旧实现按调用顺序就地合并，于是"从第 1 章往后重跑"和"只补第 30 章"会算出
    两本不同的账，而两者都自称正确。投影版进来先按章号排序 ——
    顺序不该是输入的一部分。
    """
    forward = story_state.fold_updates([(1, U1), (2, U2)])
    backward = story_state.fold_updates([(2, U2), (1, U1)])

    assert forward == backward
    # 状态由章号大的那一章决定，而不是"谁最后到达"
    assert forward["characters"][0]["current_status"] == "重伤"
    assert forward["characters"][0]["last_seen_chapter"] == 2


def test_fold_sorts_the_timeline_by_chapter_not_by_arrival():
    """时间线按章号定序：先喂第 2 章时，它的事件不能排在第 1 章前面"""
    state = story_state.fold_updates([(2, U2), (1, U1)])

    assert [e["chapter"] for e in state["timeline"]] == [1, 2]


def test_last_chapter_is_the_highest_folded_not_the_last_merged():
    """`last_chapter` 是"账本算到第几章"，不是"最后一次合并的是哪章"

    旧语义下回退第 10 章会把游标**倒退**到 10，而第 11 章及以后的账其实还在 ——
    这个字段于是没法用来判断账本覆盖了哪些章。
    """
    state = story_state.fold_updates([(30, U1), (10, U2)])

    assert state["last_chapter"] == 30


def test_empty_status_never_erases_a_fact_written_by_an_earlier_chapter():
    """空 status 的意思是"这一章没提到该实体的状态"，不是"把状态清空"

    ⚠️ 两个方向都要测，而**晚到那一章交空值**才是会丢事实的那一半。
    变异验证就是这么抓出来的：只写"第 1 章空、第 2 章有值"时，
    把 `if status:` 改成 `if True:` 全量测试照样绿 —— 那条断言其实什么都没守。
    """
    # 空值来自更晚的章：不能把前面写下的事实擦掉
    later_is_silent = story_state.fold_updates([
        (1, ch(characters=[{"name": "林九", "status": "清醒"}])),
        (2, ch(characters=[{"name": "林九", "status": ""}])),
    ])
    assert later_is_silent["characters"][0]["current_status"] == "清醒"
    # 但出场章号仍要前进：它"出现过"，只是没报状态
    assert later_is_silent["characters"][0]["last_seen_chapter"] == 2

    # 空值来自更早的章：晚到的有值那一章说了算
    earlier_is_silent = story_state.fold_updates([
        (2, ch(characters=[{"name": "林九", "status": "重伤"}])),
        (1, ch(characters=[{"name": "林九", "status": ""}])),
    ])
    assert earlier_is_silent["characters"][0]["current_status"] == "重伤"
    assert earlier_is_silent["characters"][0]["last_seen_chapter"] == 2


def test_timeline_keeps_within_chapter_narrative_order():
    """同一章内的事件按 L1 数组顺序排，不该被按字面重排

    这是删掉 fold 末尾那句 `timeline.sort(by summary)` 之后真正在守的行为：
    叙事顺序是作者写的先后，字典序会把"先坠崖、后获救"倒过来。

    ⚠️ 夹具刻意让**输入顺序与字典序相反**（甲 U+7532 > 乙 U+4E59）。
    第一版这里写的是「乙、甲」，输入顺序恰好等于排序结果，
    于是把那句有害的 sort 塞回去、测试照样绿 —— 一条测不出反例的断言等于没有。
    """
    events = [
        {"summary": "甲：先手刃仇家", "entities": ["林九"]},
        {"summary": "乙：后自缚请罪", "entities": ["林九"]},
    ]

    state = story_state.fold_updates([(1, {"events": events})])

    assert [e["summary"] for e in state["timeline"]] == ["甲：先手刃仇家", "乙：后自缚请罪"]


# ═══════════════════════════════════════════════════════════
# 伏笔身份
# ═══════════════════════════════════════════════════════════

def test_foreshadowing_id_is_content_derived_and_stable_across_orders():
    """同一描述在任何顺序、任何插入下拿到同一个 id

    旧 id 是 `fs_{当前条数+1}`：重算一次，账本里所有"第 N 章回收了 fs_0002"
    之类的引用就全部指向另一条。位置派生的 id 与"可重算"在定义上互斥。
    """
    forward = story_state.fold_updates([(1, CH1), (2, CH2)])
    backward = story_state.fold_updates([(2, CH2), (1, CH1)])

    map_f = {fs["description"]: fs["id"] for fs in forward["foreshadowing"]}
    map_b = {fs["description"]: fs["id"] for fs in backward["foreshadowing"]}

    assert map_f == map_b
    assert len(map_f) == 2


def test_foreshadowing_never_swallows_an_entry_by_substring_similarity():
    """「玉佩」和「玉佩里的残魂」是两条伏笔

    旧实现按描述子串互相包含判同一条（双向 `in` 即命中），于是短的那条**埋不进去**，
    且 `stats` 里连计数都没有 —— 静默少一条伏笔。
    现在宁可作者看见重复、自己合一条，也不能系统悄悄少一条。
    """
    state = story_state.fold_updates([
        (1, ch(foreshadowing=[{"description": "玉佩里的残魂", "status": "planted"}])),
        (2, ch(foreshadowing=[{"description": "玉佩", "status": "planted"}])),
    ])

    assert len(state["foreshadowing"]) == 2
    assert {f["status"] for f in state["foreshadowing"]} == {"planted"}


def test_foreshadowing_resolution_records_both_chapters():
    """埋设章取最小、回收章取最小，两个字段都要在

    回收关系是长篇的"承诺清单"，只记"已回收"而丢掉"哪章埋的"就等于没了。
    """
    state = story_state.fold_updates([
        (3, ch(foreshadowing=[{"description": "玉佩里的残魂", "status": "planted"}])),
        (1, ch(foreshadowing=[{"description": "玉佩里的残魂", "status": "planted"}])),
        (9, ch(foreshadowing=[{"description": "玉佩里的残魂", "status": "resolved"}])),
    ])

    assert len(state["foreshadowing"]) == 1
    fs = state["foreshadowing"][0]
    assert fs["status"] == "resolved"
    assert fs["planted_chapter"] == 1
    assert fs["resolved_chapter"] == 9


def test_alias_resolves_to_the_same_character_across_chapters():
    """第 2 章用别名提到同一个人，不该多出一个新角色"""
    state = story_state.fold_updates([
        (1, ch(characters=[{"name": "林九", "status": "清醒", "aliases": ["九哥"]}])),
        (2, ch(characters=[{"name": "九哥", "status": "重伤"}])),
    ])

    assert len(state["characters"]) == 1
    assert state["characters"][0]["name"] == "林九"
    assert state["characters"][0]["current_status"] == "重伤"


# ═══════════════════════════════════════════════════════════
# 核心命题：派生层不需要"回退后重建"
# ═══════════════════════════════════════════════════════════

def test_deleting_a_chapter_removes_its_ledger_entries(tmp_path):
    """删一章 → 那一章的事件/伏笔自动从账里消失

    旧实现里 `ChapterStore.delete` 只删文件，账本不动 —— 被删章节的剧情永久留在账里，
    而 AI 下一章是**读账本**写的。投影版里账本是那批 L1 的 fold，章没了就是没了。
    这条与"回退后账本对不对"是同一条性质，只是触发方式不同。
    """
    make_project(tmp_path, ["一", "二"])
    write_l1(tmp_path, 1, CH1, events=EV_CH1)
    write_l1(tmp_path, 2, CH2, events=EV_CH2)
    assert len(story_state.compute_state(tmp_path)["timeline"]) == 2

    StorageConfig.get_l1_index_file(
        tmp_path, "chapter_00002"
    ).unlink()  # 删章时 _purge_chapter_derived 删的就是这个

    state = story_state.compute_state(tmp_path)
    assert [e["chapter"] for e in state["timeline"]] == [1]
    assert [f["planted_chapter"] for f in state["foreshadowing"]] == [1]
    assert state["computed_from_chapters"] == [1]


def test_a_rolled_back_chapter_leaves_no_stale_facts(tmp_path):
    """🔴 本步的核心命题：正文退回旧版 → L1 重提 → 账本自己就对了，全程没有任何"通知账本"

    这就是 docs/creation-scenarios.md 里那条最危险的静默错误（S11 / R2）：
    旧实现回退完只 fire-and-forget 再合并一次，而合并是就地覆盖 + 无条件追加 ——
    被废弃那一版记进去的事件**永远不删**，两版剧情在账里并存，AI 照着一条
    从没发生过的剧情往下推。现在只需要 `text_hash` 那套对账把 L1 换掉。
    """
    make_project(tmp_path, ["一"])
    write_l1(tmp_path, 1, CH1, events=EV_CH1)
    before = story_state.compute_state(tmp_path)
    assert [e["summary"] for e in before["timeline"]] == ["林九开棺"]

    # 模拟：作者回退到更早的一版 → 该章正文变了 → L1 按 text_hash 重提并覆盖落盘
    write_l1(tmp_path, 1, ch(
        characters=[{"name": "林九", "status": "清醒"}],
    ), events=[{"summary": "林九进门", "entities": ["林九"]}])

    after = story_state.compute_state(tmp_path)
    assert [e["summary"] for e in after["timeline"]] == ["林九进门"], "旧版的事件仍留在账里"
    assert after["foreshadowing"] == [], "已废弃版本的伏笔仍在账里"


def test_get_state_tracks_an_l1_change_without_explicit_invalidation(tmp_path):
    """缓存以 L1 的 `(name, size, mtime_ns)` 指纹为键：L1 动了，账本就得是新的

    这条是投影可用的前提。缓存失效判据写错，就会得到一个"看起来永远正确"的旧账 ——
    比没有缓存更糟。测试里把 mtime 显式往前推一格：同一纳秒内写完两个版本
    是文件系统精度允许的，而那样指纹不变、账本也不会变 —— 那不是 bug，
    是这套缓存**已知**的代价（提取器重写 L1 必然跨过一次 mtime 变化）。
    """
    make_project(tmp_path, ["一"])
    write_l1(tmp_path, 1, CH1, events=EV_CH1)
    assert story_state.get_state(tmp_path)["timeline"][0]["summary"] == "林九开棺"

    path = write_l1(tmp_path, 1, CH2, events=EV_CH2)
    st = path.stat()
    os.utime(path, ns=(st.st_atime_ns, st.st_mtime_ns + 1_000_000))

    assert story_state.get_state(tmp_path)["timeline"][0]["summary"] == "林九坠崖"


def test_get_state_returns_a_copy_so_a_caller_cannot_poison_the_cache(tmp_path):
    """调用方改**缓存命中那一次**的返回值，不能污染后续读者

    ⚠️ 必须先暖一次缓存再改。变异验证在这里抓出过一个假测试：
    原写法只改第一次拿到的结果，而第一次是 cache miss、返回的本来就是新算的对象，
    怎么改都伤不到缓存 —— 于是把 `deepcopy` 去掉，测试照样绿。
    只有第二次（命中）那份才真的握著缓存里的对象。
    """
    make_project(tmp_path, ["一"])
    write_l1(tmp_path, 1, CH1, events=EV_CH1)

    story_state.get_state(tmp_path)          # 暖缓存
    hit = story_state.get_state(tmp_path)    # 这一次才是从缓存里拿出来的
    hit["timeline"] = []
    hit["characters"].append({"name": "凭空多出来的人"})

    after = story_state.get_state(tmp_path)
    assert [e["summary"] for e in after["timeline"]] == ["林九开棺"]
    assert [c["name"] for c in after["characters"]] == ["林九"]
    assert hit is not after


def test_missing_l1_is_visible_as_a_gap_not_as_absence_of_content(tmp_path):
    """有正文、没索引：账本里没有这一章，且这个事实**看得见**

    投影只 fold 已有 L1。缺口不能变成"看起来像书里没这个内容"（旧实现最坏的读错方式），
    也不能靠账本自己猜一个 —— 它只报"我算了哪些章"，缺谁由调用方求差。
    """
    nos = make_project(tmp_path, ["一", "二", "三"])
    write_l1(tmp_path, nos[0], CH1)

    state = story_state.compute_state(tmp_path)
    assert state["computed_from_chapters"] == [nos[0]]
    assert state["last_chapter"] == nos[0]

    from app.novel_services import chapter_utils

    live = {c.chapter_no for c in chapter_utils.list_chapters(tmp_path)}
    assert sorted(live - set(state["computed_from_chapters"])) == [nos[1], nos[2]]


def test_updated_at_is_derived_so_recomputation_is_deterministic(tmp_path):
    """`updated_at` 是"最新那一章什么时候提的"，不是"这次什么时候算的"

    后者会让"两次重算结果相等"这条幂等判据永远不成立 —— 一个字段就能让整个
    可重算性测试变成噪声，所以单独钉一条。
    """
    write_l1(tmp_path, 1, CH1, extracted_at="2026-03-04T05:06:07")
    write_l1(tmp_path, 2, CH2, extracted_at="2026-03-05T00:00:00")

    a = story_state.compute_state(tmp_path)
    b = story_state.compute_state(tmp_path)

    assert a["updated_at"] == "2026-03-05T00:00:00"
    assert a == b


def test_projection_writes_no_file_anywhere(tmp_path):
    """投影不落盘：整本算完，账本不该在盘上留下一份副本

    留一份"顺手缓存下来的账本"就等于把第二处事实重新请回来 ——
    下一次它陈旧的时候，没人分得清它是缓存还是权威。
    """
    make_project(tmp_path, ["一"])
    write_l1(tmp_path, 1, CH1)
    story_state.get_state(tmp_path)
    story_state.compute_state(tmp_path)

    assert not (tmp_path / ".novelai" / "state" / "story_state.json").exists()


def test_fold_skips_updates_with_an_invalid_chapter_no():
    """章号非法的 updates 整条跳过，不记到别的章上

    旧实现是 `merge_updates` 直接 `raise ValueError`（记账记到不存在的章上等于污染账本）。
    投影里等价物是"这一条不进 fold" —— 硬失败会连累同一本里其余 399 章算不出来。
    """
    state = story_state.fold_updates([
        (0, U1),
        (None, U2),
        ("chapters/chapter_00001.md", U1),
        (7, U2),
    ])

    assert state["computed_from_chapters"] == [7]
    assert [e["chapter"] for e in state["timeline"]] == [7]


def test_to_chapter_no_normalizes_every_historical_shape():
    """账本里出现过的每一种章节引用形态都能归一回编号

    v1 存的是 `chapters/chapter_00035_开局.md` 这种带标题投影的文件名。
    归一不出来就返回 None —— 绝不为了好看编一个编号出来。
    """
    from app.services.chapter.chapter_identity import format_id

    assert story_state.to_chapter_no(35) == 35
    assert story_state.to_chapter_no(format_id(35)) == 35
    assert story_state.to_chapter_no("chapters/chapter_00035.md") == 35
    assert story_state.to_chapter_no("chapters/chapter_00035_开局.md") == 35
    assert story_state.to_chapter_no("chapters/unknown.md") is None
    assert story_state.to_chapter_no("") is None
    assert story_state.to_chapter_no(None) is None
    assert story_state.to_chapter_no(True) is None  # bool 不是编号
    assert story_state.to_chapter_no(0) is None


# ═══════════════════════════════════════════════════════════
# 形状与标签
# ═══════════════════════════════════════════════════════════


def test_chapter_label_adds_position_only_when_title_lacks_one(tmp_path):
    """标题自带"第一章"就不再冠位置序号，否则渲染成"第1章 第一章 …" """
    nos = make_project(tmp_path, ["开棺", "第二章 遗迹"])

    assert story_state.chapter_label(tmp_path, nos[0]) == "第1章 开棺"
    assert story_state.chapter_label(tmp_path, nos[1]) == "第二章 遗迹"

def test_state_shape_is_the_documented_schema(tmp_path):
    """锁住账本的对外形态

    `read_story_state` 把它整个返回给模型、`CharacterStateService.render_from_state`
    按这些键读。键名漂了不会报错，只会渲染出空账本 —— 那种失败最难查，所以钉在这。
    """
    write_l1(tmp_path, 1, CH1, events=EV_CH1)
    state = story_state.compute_state(tmp_path)

    assert state["schema_version"] == story_state.STORY_STATE_SCHEMA_VERSION
    assert set(state) == {
        "schema_version", "computed_from_chapters", "last_chapter", "updated_at",
        "characters", "locations", "items", "organizations",
        "timeline", "foreshadowing",
    }
    assert set(state["characters"][0]) == {
        "name", "current_status", "last_seen_chapter", "aliases",
    }
    assert set(state["timeline"][0]) == {"chapter", "summary", "entities"}
    assert set(state["foreshadowing"][0]) == {
        "id", "description", "status", "planted_chapter", "resolved_chapter",
    }


def test_rename_does_not_break_ledger_reference(tmp_path):
    """改标题之后账本仍能说出这一章是谁 —— 存编号而不是存路径的意义"""
    nos = make_project(tmp_path, ["第一章 开棺", "第二章 遗迹"])
    write_l1(tmp_path, nos[0], ch(characters=[{"name": "林九", "status": "清醒"}]))

    state = story_state.compute_state(tmp_path)
    ChapterStore(tmp_path).rename(nos[0], "第一章 开棺与玉佩")

    assert state["characters"][0]["last_seen_chapter"] == nos[0]
    label = story_state.chapter_label(tmp_path, state["characters"][0]["last_seen_chapter"])
    assert label == "第一章 开棺与玉佩"


def test_chapter_label_for_deleted_chapter_says_so(tmp_path):
    nos = make_project(tmp_path, ["开局", "遗迹"])
    write_l1(tmp_path, nos[1], CH2)
    ChapterStore(tmp_path).delete(nos[1])

    assert "已删除" in story_state.chapter_label(tmp_path, nos[1])
    assert story_state.chapter_label(tmp_path, None) == "（未知章节）"


def test_rendered_tracking_files_use_labels_not_paths(tmp_path):
    """追踪文件是账本的**渲染视图**：作者会直接看它，但没人再读它当状态"""
    from app.services.character_state_service import CharacterStateService

    nos = make_project(tmp_path, ["开局", "遗迹"])
    write_l1(tmp_path, nos[1], CH2)

    assert CharacterStateService(tmp_path).render_from_state(
        story_state.get_state(tmp_path)
    )

    tracking = tmp_path / ".novelai" / "tracking"
    chars = (tracking / "character_state.md").read_text(encoding="utf-8")
    foreshadow = (tracking / "foreshadowing.md").read_text(encoding="utf-8")

    assert "第2章 遗迹" in chars
    assert ".md" not in chars
    assert "第2章 遗迹" in foreshadow
    assert "chapter_00002.md" not in foreshadow


def test_copy_of_state_survives_independent_mutation():
    """`copy.deepcopy` 那道防污染的手术不能反过来把状态变得更难读"""
    state = story_state.fold_updates([(1, U1)])
    clone = copy.deepcopy(state)
    clone["characters"][0]["current_status"] = "被改过"

    assert state["characters"][0]["current_status"] == "清醒"
