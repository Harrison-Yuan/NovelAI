"""第 5 步基线：L2/Ln 派生树的行为钉住（creation-scenarios.md v1.7 §6.5）

T1 写下本文件时钉的是"改造前的现状"；T2（把树纳入律一）按**预告**翻案了
F3/F4 那四组断言——翻案后的新期望同样钉在这里，因为它们是律一的要求，
不是实现细节。G5/G6/G7 继续钉着 T3/T4 才翻的欠账，docstring 各标去处。

分组：
· G1–G2：树的形状与"分批按传入顺序"——永久基线。
· G3–G4：T2 翻案区。钉的是**新不变量**：身份=成员集合派生、构建=对账
 （稳态零重算、只重算差集、删章不留孤儿）。
· G5：失败批落成 error 单元（F5，T3 翻案）。
· G6：导入路径不建理解（F1，T3 翻案）。
· G7：封条——Ln 树还没有读内容的消费者（F2，T4 翻案扩白名单）。
"""

import asyncio
import json
import re
from pathlib import Path

import pytest

from app.services.chapter.chapter_identity import format_id
from app.services.summary.ln_coverage import plan_ln_layers
from app.services.summary.ln_recursive_builder import LnRecursiveBuilder
from app.services.summary.storage_config import StorageConfig


def call(coro):
    return asyncio.run(coro)


def make_l1(chapter_no: int, text_hash: str = "h") -> dict:
    """最小 L1 原子单元：只要 unit_id 与 metadata 形态是真的，分组就按它算"""
    cid = format_id(chapter_no)
    return {
        "unit_id": cid,
        "layer": "L1",
        "metadata": {"chapter_id": cid, "text_hash": text_hash},
        "tree_data": {"detailed_summary": f"第{chapter_no}章梗概"},
        "graph_data": {"nodes": [], "edges": []},
    }


def l1s(*chapter_nos: int, text_hash: str = "h") -> list:
    return [make_l1(no, text_hash) for no in chapter_nos]


class Stubbed:
    """以桩替代 LLM：记录重算过的 unit_id；epoch 只用于产物标记（可断言复用与否）

    fail_if 给判定函数 ⇒ 精确制造"某一批失败"（G5 的上层阻塞用例）。
    """

    def __init__(self, project: Path, epoch: int = 1, fail_if=None):
        self.builder = LnRecursiveBuilder(project)
        self.calls: list[str] = []
        self.epoch = epoch

        async def fake_extract(source_units, source_layer, spec):
            self.calls.append(spec.unit_id)
            if fail_if is not None and fail_if(spec):
                raise RuntimeError("模拟 LLM 提取失败")
            return {
                "unit_id": spec.unit_id,
                "layer": spec.layer,
                "tree_data": {"summary": {"plot_flow": f"stub{epoch} {spec.unit_id}"}},
            }

        self.builder._extract_single_unit = fake_extract

    def build(self, l1_list: list) -> dict:
        return call(self.builder.build_all_layers(l1_list))


def expected_ids(l1_list: list) -> set:
    return {s.unit_id for layer in plan_ln_layers(l1_list) for s in layer}


def ln_unit_files(project: Path, layer: str) -> dict:
    """盘上某层的全部单元：{文件名干: 解析后的 JSON}"""
    layer_dir = StorageConfig.get_ln_index_dir(project) / layer
    if not layer_dir.exists():
        return {}
    return {
        fp.stem: json.loads(fp.read_text(encoding="utf-8"))
        for fp in sorted(layer_dir.glob("*.json"))
    }


def all_disk_unit_ids(project: Path) -> set:
    ids = set()
    for name in ("L2", "L3", "L4", "L5", "L6"):
        ids.update(ln_unit_files(project, name))
    return ids


# ==================== G1：树的形状（永久基线） ====================


def test_twelve_chapters_fold_to_two_l2_units_and_one_top(project):
    """12 章 → 2 个 L2 → 1 个 L3；各层落盘、layers_summary 汇总 —— 树的本体形状"""
    book = l1s(*range(1, 13))
    Stubbed(project).build(book)

    assert len(ln_unit_files(project, "L2")) == 2
    assert len(ln_unit_files(project, "L3")) == 1

    summary = json.loads(
        (StorageConfig.get_ln_index_dir(project) / "layers_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert summary["counts"]["L1"] == 12
    assert summary["top_layer"] == "L3"


def test_unit_ids_are_derived_from_membership_not_range(project):
    """T2 落地后的身份形态（翻案自 T1 的 L2_00001-00010 区间命名）：
    `L{n}_{sha1前8位}`。章号区间只活在 metadata 里当展示字段。"""
    Stubbed(project).build(l1s(*range(1, 13)))

    for unit_id in all_disk_unit_ids(project):
        assert re.match(r"^L[2-9]_[0-9a-f]{8}$", unit_id), unit_id
    l2 = ln_unit_files(project, "L2")
    assert l2, "有单元才谈得上身份"
    for unit in l2.values():
        assert unit["metadata"]["first_chapter"] >= 1, "区间仍在，但只是展示字段"


# ==================== G2：分批按传入顺序（对 T3 调度器的硬约束） ====================


def test_grouping_follows_the_given_order_and_never_sorts(project):
    """构建器不排序：谁调用谁负责按顺序传。乱序传入就乱序聚合（F1 调度器必须排序的依据）。

    T2 后 id 不再暴露分组，改钉元数据里的成员表：传入 12..1，
    第一个 L2 单元的成员就是**传入头 10 个**（12..3），而不是排序后的 1..10。
    """
    descending = l1s(*range(12, 0, -1))
    stub = Stubbed(project)
    stub.build(descending)

    first_batch_id = stub.calls[0]
    disk = ln_unit_files(project, "L2")
    assert disk[first_batch_id]["metadata"]["members"] == [
        format_id(no) for no in range(12, 2, -1)
    ], "现状如此：T3 的调度器若传错顺序，树就按错的顺序聚合"


# ==================== G3：身份=成员集合；删章不留孤儿（F3，T2 翻案✅） ====================


def test_deleting_a_chapter_rebuilds_and_leaves_no_orphans(project):
    """T1 钉的是"旧区间单元永远留在盘上"；T2 翻案：对账一次，盘上只剩期望集。"""
    Stubbed(project).build(l1s(*range(1, 13)))
    run1_ids = all_disk_unit_ids(project)

    after_delete = [no for no in range(1, 13) if no != 5]
    book = l1s(*after_delete)
    Stubbed(project, epoch=2).build(book)

    expected = expected_ids(book)
    on_disk = all_disk_unit_ids(project)
    assert on_disk == expected, "盘上=期望集，多一个都不行"
    assert run1_ids & on_disk == set(), (
        "12→11 章（删中段）：每个旧单元的成员集都变了，没有任何旧单元可以幸存"
    )


def test_same_range_different_membership_now_has_different_identity(project):
    """T1 钉的是"10 章与删一后的 9 章共用 L2_00001-00010 互相覆盖"；T2 翻案：
    成员集不同 ⇒ 身份不同 ⇒ 第二次构建直接**替换**（孤儿清理），不留同名不同物。"""
    ten = l1s(*range(1, 11))
    Stubbed(project).build(ten)
    ten_id = next(iter(all_disk_unit_ids(project)))

    nine = l1s(*[no for no in range(1, 11) if no != 5])
    Stubbed(project, epoch=2).build(nine)

    now = all_disk_unit_ids(project)
    assert len(now) == 1
    assert ten_id not in now, "旧身份的文件被对账删掉了，而不是被同名覆盖"

    nine_members = ln_unit_files(project, "L2")[next(iter(now))]["metadata"]["members"]
    assert nine_members == [format_id(no) for no in range(1, 11) if no != 5]


# ==================== G4：构建=对账（F4，T2 翻案✅） ====================


def test_steady_state_rebuild_makes_zero_llm_calls_and_touches_no_files(project):
    """T1 钉的是"同样的输入跑第二遍照样整树重打 LLM"；T2 翻案：稳态是纯读。"""
    book = l1s(*range(1, 13))
    Stubbed(project, epoch=1).build(book)
    before = {
        layer: {uid: fp.read_bytes() for uid, fp in _layer_files(project, layer).items()}
        for layer in ("L2", "L3")
    }

    second = Stubbed(project, epoch=2)
    second.build(book)
    assert second.calls == [], "指纹全部相符 ⇒ 一次 LLM 都不该打"

    after = {
        layer: {uid: fp.read_bytes() for uid, fp in _layer_files(project, layer).items()}
        for layer in ("L2", "L3")
    }
    assert after == before, "复用即不重写：单元文件逐字节不变"


def test_chapter_change_recomputes_only_the_affected_chain(project):
    """改一章的正文指纹：只重算含它的 L2 和它的上层链（21 章 = 3×L2 + 1×L3 ⇒ 2 次调用）。

    T1 里这条欠账叫"每次全树重算"（F4）；T2 的验收判据原话是
    "改一章正文：只重算受影响的 L2 及其上层链（LLM 调用数可断言）"。
    """
    book = l1s(*range(1, 22))
    Stubbed(project, epoch=1).build(book)  # L2×3 + L3×1

    layers = plan_ln_layers(book)
    changed = make_l1(15, text_hash="h2")  # 第 15 章在第 2 组 L2（11..20）
    affected_l2 = next(s for s in layers[0] if format_id(15) in s.members)
    top_l3 = layers[1][0]

    changed_book = [
        changed if u["unit_id"] == format_id(15) else u for u in l1s(*range(1, 22))
    ]
    second = Stubbed(project, epoch=2)
    second.build(changed_book)

    assert set(second.calls) == {affected_l2.unit_id, top_l3.unit_id}, (
        f"只许重算 {affected_l2.unit_id} 与顶层，实际打了 {second.calls}"
    )
    untouched = next(s for s in layers[0] if s.unit_id != affected_l2.unit_id)
    kept = ln_unit_files(project, "L2")[untouched.unit_id]
    assert "stub1" in kept["tree_data"]["summary"]["plot_flow"], "未受影响的单元保持第一次的产物"


def test_ln_units_carry_source_fingerprint(project):
    """T1 钉的是"单元不记上游指纹"；T2 翻案：每个成功单元必带 source_fingerprint"""
    book = l1s(*range(1, 13))
    Stubbed(project).build(book)

    for layer in ("L2", "L3"):
        for uid, unit in ln_unit_files(project, layer).items():
            assert unit["metadata"].get("source_fingerprint"), f"{uid} 缺上游指纹"


# ==================== G5：失败批不落盘（F5，T3 翻案✅） ====================


def test_failed_batches_leave_nothing_on_disk(project):
    """T1 钉的是"失败写成 error 真单元、计入汇总"；T3 翻案：失败什么也不留。

    全树失败这一轮：盘上没有任何单元文件，汇总只有 L1 —— 统计与未来的读端
    都拿不到"看起来存在"的空壳。缺口留在对账差集里，下一轮成功即全量补上。
    """
    book = l1s(*range(1, 13))
    Stubbed(project, fail_if=lambda spec: True).build(book)

    assert all_disk_unit_ids(project) == set(), "失败不落盘：连 error 壳都不许有"
    summary = json.loads(
        (StorageConfig.get_ln_index_dir(project) / "layers_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert summary["layers"] == ["L1"], "汇总不许把失败轮计成任何 Ln 进度"

    revive = Stubbed(project, epoch=2)
    revive.build(book)
    assert len(revive.calls) == 3, "下一轮对账把缺口全部补上"
    assert len(ln_unit_files(project, "L2")) == 2
    assert len(ln_unit_files(project, "L3")) == 1


def test_failed_unit_blocks_its_upper_layers_rather_than_faking_them(project):
    """成员缺一块，上层本轮跳过——不许用三个成员里的两个算"全书顶层"。

    21 章 = 3×L2 + 1×L3。含第 15 章的 L2 失败：另两组 L2 照常落盘，
    L3 本轮直接不算；下一轮全部成功时，只补 2 个（坏的那组 + 顶层）。
    """
    book = l1s(*range(1, 22))
    Stubbed(project, fail_if=lambda s: format_id(15) in s.members).build(book)

    assert len(ln_unit_files(project, "L2")) == 2
    assert ln_unit_files(project, "L3") == {}, "顶层不许基于残缺的成员集合产出"

    repair = Stubbed(project, epoch=2)
    repair.build(book)
    assert len(repair.calls) == 2, "只补缺的那组 L2 与顶层——两组好 L2 是指纹相符的复用"
    assert len(ln_unit_files(project, "L2")) == 3
    assert len(ln_unit_files(project, "L3")) == 1


def test_unparseable_llm_answer_is_a_failure_not_an_empty_unit(project, monkeypatch):
    """T3 的另一半：LLM 答不出 JSON ⇒ 按批次失败，**不许**落成带指纹的空壳。

    旧链路里 `_parse_json_response` 失败返回 {}，随后被当成功产物构建、盖章、落盘——
    对账从此认为它"新鲜"，空摘要会一直顶着全书概览的位置。这比失败更糟。
    LLM 通道换成"永远答不出 JSON"的桩，走真实提取路径验证。
    """
    from app.llm import factory

    class _Provider:
        async def chat(self, **kwargs):
            class _Resp:
                content = "对不起，我无法输出 JSON"
            return _Resp()

    monkeypatch.setattr(factory, "get_llm_provider", lambda *a, **k: _Provider())

    book = l1s(*range(1, 13))
    call(LnRecursiveBuilder(project).build_all_layers(book))

    assert all_disk_unit_ids(project) == set(), "解析失败不许产出任何单元文件"
    summary = json.loads(
        (StorageConfig.get_ln_index_dir(project) / "layers_summary.json").read_text(
            encoding="utf-8"
        )
    )
    assert summary["layers"] == ["L1"]

    revive = Stubbed(project, epoch=2)
    revive.build(book)
    assert len(revive.calls) == 3, "空壳没有被当成'新鲜'——下一轮照常重算"


# ==================== G6：写入漏斗保持纯净（原 F1 的设计面，调度归端点层） ====================


def test_create_many_stays_a_pure_store_scheduling_is_the_endpoints_job(project, monkeypatch):
    """T1 时这条钉的是欠账 F1（"导入不建理解"）；T3 把调度接在端点层
    （open/import/save/delete，见 test_understanding_scheduler.py）之后，
    **store 不调度**反而成了要长期守住的设计：ChapterStore 是纯写入漏斗，
    不掺后台调度，否则每一层都在排任务、谁也说不清谁最终会跑。
    """
    from app.novel_services.data import story_state
    from app.services.chapter.chapter_store import ChapterStore

    calls = []
    monkeypatch.setattr(
        story_state, "schedule_auto_update",
        lambda *a, **k: calls.append((a, k)),
    )

    ChapterStore(project).create_many(
        (f"第{n}章", f"第{n}章正文。") for n in range(1, 4)
    )

    assert calls == [], "store 保持纯写：调度是端点层的事"
    l1_dir = StorageConfig.get_l1_index_dir(project, create=False)
    assert not l1_dir.exists() or list(l1_dir.glob("*.json")) == []
    assert ln_unit_files(project, "L2") == {}


# ==================== G7：读侧已接线（F2，T4 翻案✅） ====================


def test_ln_units_readers_are_exactly_the_digest_store():
    """T1/T2 时这条封条钉的是"树建了没人读"（F2）；T4 读侧接线后翻案为：

    读内容的**唯一入口是 `ln_index_store.py`**（story_so_far_section 经它取骨架），
    段提供者不许各自打开单元 JSON 再拼一遍——口径一多，"顶层是哪个"就会长出第二个答案。
    白名单再扩一个文件之前，先想清楚它是不是又一个读侧真源的候选。
    """
    app_root = Path(__file__).resolve().parents[1] / "app"
    readers = set()
    for fp in app_root.rglob("*.py"):
        if "get_ln_index_dir" in fp.read_text(encoding="utf-8"):
            readers.add(fp.name)

    allowed = {
        "storage_config.py",           # 目录定义
        "ln_recursive_builder.py",     # 写侧
        "ln_coverage.py",              # 对账：只读指纹字段
        "global_index.py",             # 统计：只数文件数
        "ln_index_store.py",           # 读侧唯一入口（T4）
    }
    assert readers == allowed, (
        f"Ln 树出现了新的触达方：{readers - allowed or allowed - readers}。"
        "读内容请只通过 LnIndexStore；确需新开读者，先改 §6.5 F2 再扩白名单"
    )


# ==================== 小工具 ====================


def _layer_files(project: Path, layer: str) -> dict:
    layer_dir = StorageConfig.get_ln_index_dir(project) / layer
    return {fp.stem: fp for fp in sorted(layer_dir.glob("*.json"))} if layer_dir.exists() else {}


@pytest.fixture
def project(tmp_path):
    """Ln 的落盘不需要真作品：树只认路径"""
    return tmp_path
