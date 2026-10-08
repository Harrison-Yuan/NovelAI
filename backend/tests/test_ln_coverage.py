"""ln_coverage 的判据测试（§6.5 T2 的纯函数半边）

构建=对账：`plan_ln_layers` 从 L1 列表算出"树该长什么样"（纯函数），
`reconcile` 拿它与盘上对差集。这里钉的是判据本身的规矩——
身份只认成员集合、指纹只认内容、孤儿只认期望集。
构建器层的端到端行为在 test_ln_projection_baseline.py 钉。
"""

import json
from pathlib import Path

import pytest

from app.services.chapter.chapter_identity import format_id
from app.services.summary.ln_coverage import (
    UnitSpec,
    plan_ln_layers,
    read_disk_fingerprints,
    reconcile,
    unit_id_for,
)
from app.services.summary.storage_config import StorageConfig


def make_l1(chapter_no: int, text_hash: str = "h") -> dict:
    cid = format_id(chapter_no)
    return {
        "unit_id": cid,
        "metadata": {"chapter_id": cid, "text_hash": text_hash},
    }


def l1s(*chapter_nos: int, text_hash: str = "h") -> list:
    return [make_l1(no, text_hash) for no in chapter_nos]


# ==================== 规划器：形状与确定性 ====================


def test_zero_or_one_chapter_has_no_upper_layers():
    assert plan_ln_layers([]) == []
    assert plan_ln_layers(l1s(1)) == []


def test_shapes_for_representative_sizes():
    """批大小 10：N 章的树是 ⌈N/10⌉ 个 L2，逐层收敛到 1"""
    assert [len(layer) for layer in plan_ln_layers(l1s(*range(1, 11)))] == [1]
    assert [len(layer) for layer in plan_ln_layers(l1s(*range(1, 12)))] == [2, 1]
    assert [len(layer) for layer in plan_ln_layers(l1s(*range(1, 26)))] == [3, 1]
    assert [len(layer) for layer in plan_ln_layers(l1s(*range(1, 101)))] == [10, 1]


def test_identity_is_a_function_of_member_set_only():
    """同一批成员，无论来自哪本书、排在哪个位置 ⇒ 同一个 id 与同一个指纹。

    这是"同名不同物"（F3）的正面解药：id 不再可能装着两批不同的章。
    """
    a = plan_ln_layers(l1s(*range(1, 11)))
    b = plan_ln_layers(l1s(*[no for no in range(1, 11) if no != 5]))
    assert a[0][0].unit_id != b[0][0].unit_id, "成员集不同 ⇒ 身份必须不同"
    assert a[0][0].unit_id == plan_ln_layers(l1s(*range(1, 11)))[0][0].unit_id, (
        "成员集相同 ⇒ 身份必须相同（确定性）"
    )


def test_fingerprint_follows_content_not_position():
    """某章正文改了（text_hash 变）：含它的 L2 指纹变、身份不变；其余 L2 纹丝不动"""
    book = l1s(*range(1, 13))
    touched = [
        make_l1(3, "h2") if u["unit_id"] == format_id(3) else u for u in book
    ]
    before = plan_ln_layers(book)[0]
    after = plan_ln_layers(touched)[0]

    assert [s.unit_id for s in before] == [s.unit_id for s in after], "身份不随内容变"
    assert before[0].fingerprint != after[0].fingerprint, "第 3 章在第 1 组，它的指纹必须变"
    assert before[1].fingerprint == after[1].fingerprint, "另一组没碰到"


def test_fingerprint_is_invariant_to_order_inside_each_batch():
    """组内换序（批的成员集不变）：身份与指纹都必须纹丝不动。

    这条防的是把 sorted 抠掉的变异体——若指纹按传入顺序算，
    同一批章换个位置就会"看起来全树都陈旧"，对账退化成全量重算。
    """
    book = l1s(*range(1, 13))
    shuffled = l1s(*[2, 1, 4, 3, 6, 5, 8, 7, 10, 9, 12, 11])
    before = plan_ln_layers(book)
    after = plan_ln_layers(shuffled)

    assert [(s.unit_id, s.fingerprint) for s in before[0]] == [
        (s.unit_id, s.fingerprint) for s in after[0]
    ]
    assert before[1][0].fingerprint == after[1][0].fingerprint


def test_upper_layer_fingerprint_is_recursive():
    """L3 的指纹由成员 L2 的指纹算出——下层变一点，上层必然判陈旧"""
    book = l1s(*range(1, 22))  # 3×L2 + 1×L3
    touched = [
        make_l1(21, "h2") if u["unit_id"] == format_id(21) else u for u in book
    ]
    l3_before = plan_ln_layers(book)[1][0]
    l3_after = plan_ln_layers(touched)[1][0]
    assert l3_before.unit_id == l3_after.unit_id
    assert l3_before.fingerprint != l3_after.fingerprint


def test_specs_carry_display_range_independently_of_identity():
    first = plan_ln_layers(l1s(*range(1, 11)))[0][0]
    assert (first.first_chapter, first.last_chapter) == (1, 10)
    # 删中段：区间显示会重复出现（1-10 与 1-10），但身份不同——展示字段不参与身份
    second = plan_ln_layers(l1s(*[no for no in range(1, 11) if no != 5]))[0][0]
    assert (second.first_chapter, second.last_chapter) == (1, 10)
    assert second.unit_id != first.unit_id


def test_unit_id_for_ignores_member_order():
    ids = [format_id(n) for n in range(1, 11)]
    assert unit_id_for("L2", ids) == unit_id_for("L2", list(reversed(ids)))
    assert unit_id_for("L2", ids) != unit_id_for("L3", ids)


# ==================== 对账：只认盘上实况 ====================


@pytest.fixture
def project(tmp_path):
    return tmp_path


def _write_unit(project, spec: UnitSpec, fingerprint: str | None, extra: dict | None = None):
    layer_dir = StorageConfig.get_ln_index_dir(project) / spec.layer
    layer_dir.mkdir(parents=True, exist_ok=True)
    meta = {"extracted_at": "2026-10-08T00:00:00"}
    if fingerprint is not None:
        meta["source_fingerprint"] = fingerprint
    data = {"unit_id": spec.unit_id, "layer": spec.layer, "metadata": meta}
    data.update(extra or {})
    (layer_dir / f"{spec.unit_id}.json").write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8"
    )


def test_empty_disk_everything_to_build_no_orphans(project):
    layers = plan_ln_layers(l1s(*range(1, 13)))
    rec = reconcile(project, layers)
    total = sum(len(l) for l in layers)
    assert len(rec.to_build) == total
    assert rec.reusable == set()
    assert rec.orphans == []
    assert rec.needs_rebuild


def test_matching_fingerprints_are_reusable(project):
    layers = plan_ln_layers(l1s(*range(1, 13)))
    for layer in layers:
        for spec in layer:
            _write_unit(project, spec, spec.fingerprint)

    rec = reconcile(project, layers)
    assert rec.to_build == []
    assert len(rec.reusable) == 3
    assert not rec.needs_rebuild, "稳态：对账 = 零动作"


def test_stale_and_error_units_all_fall_to_build(project):
    """陈旧（指纹不符）与失败单元（无指纹）都判重算，不判孤儿"""
    layers = plan_ln_layers(l1s(*range(1, 13)))
    a, b, top = layers[0][0], layers[0][1], layers[1][0]
    _write_unit(project, a, "deadbeefdeadbeef")          # 指纹不符
    _write_unit(project, b, None, {"metadata": {"error": True, "extracted_at": "x"}})
    _write_unit(project, top, top.fingerprint)

    rec = reconcile(project, layers)
    assert {s.unit_id for s in rec.to_build} == {a.unit_id, b.unit_id}
    assert top.unit_id in rec.reusable


def test_corrupt_json_counts_as_stale_not_reusable(project):
    layers = plan_ln_layers(l1s(*range(1, 13)))
    spec = layers[0][0]
    _write_unit(project, spec, spec.fingerprint)
    bad = StorageConfig.get_ln_index_dir(project) / spec.layer / f"{spec.unit_id}.json"
    bad.write_text("{ 这不是合法 JSON", encoding="utf-8")

    rec = reconcile(project, layers)
    assert spec.unit_id in {s.unit_id for s in rec.to_build}, "读不出指纹=重算，宁可多算不许拿坏的"


def test_stray_units_are_orphans(project):
    layers = plan_ln_layers(l1s(*range(1, 13)))
    stray_spec = layers[0][0]
    # 模拟旧区间命名的孤儿
    old_dir = StorageConfig.get_ln_index_dir(project) / "L2"
    old_dir.mkdir(parents=True, exist_ok=True)
    stray = old_dir / "L2_00001-00010.json"
    stray.write_text("{}", encoding="utf-8")
    _write_unit(project, layers[0][1], layers[0][1].fingerprint)

    rec = reconcile(project, layers)
    assert rec.orphans == [stray], "期望之外的旧单元必须进孤儿清单"
    assert stray_spec.unit_id in {s.unit_id for s in rec.to_build}


def test_intermediate_md_follows_the_same_orphan_rule(project):
    layers = plan_ln_layers(l1s(*range(1, 13)))
    inter = StorageConfig.get_ln_intermediate_dir(project) / "L1_to_L2"
    inter.mkdir(parents=True, exist_ok=True)
    kept = inter / f"{layers[0][0].unit_id}.md"
    stray = inter / "L2_00011-00012.md"
    kept.write_text("x", encoding="utf-8")
    stray.write_text("x", encoding="utf-8")

    rec = reconcile(project, layers)
    assert rec.orphans == [stray], "中间 MD 与单元同生命周期"
    assert kept.exists()


def test_non_layer_directories_are_untouched(project):
    """对账只认 `L<数字>/` 目录；别的目录（比如手放的 notes/）不碰也不当孤儿"""
    layers = plan_ln_layers(l1s(*range(1, 13)))
    notes = StorageConfig.get_ln_index_dir(project) / "notes"
    notes.mkdir(parents=True, exist_ok=True)
    (notes / "anything.json").write_text("{}", encoding="utf-8")

    rec = reconcile(project, layers)
    assert rec.orphans == []


def test_read_disk_fingerprints_skips_the_summary_file(project):
    layers = plan_ln_layers(l1s(*range(1, 13)))
    StorageConfig.get_ln_index_dir(project).mkdir(parents=True, exist_ok=True)
    (StorageConfig.get_ln_index_dir(project) / "layers_summary.json").write_text(
        "{}", encoding="utf-8"
    )
    assert read_disk_fingerprints(project) == {}, "根上的汇总文件不是单元"
