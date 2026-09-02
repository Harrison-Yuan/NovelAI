"""下游派生工件的章节键位契约（Slice 4）。

身份收敛之后，"章节"在下游只能以两种形态存在：
    L1 / 版本目录 / Ln / Kuzu / 向量库   →  chapter_no（整数）或 format_id(no)
    给人看的标签                        →  现算，绝不落盘

这一组测试锁的是"不许再出现第三种形态"：显示序号 order、文件名 stem、
相对路径 chapters/chapter_x.md、复合序号 chapter_no*100+idx。
每一种都曾在系统里当过键，也都曾因为改名或插章而静默错位。
"""

import json
import re
from pathlib import Path

import pytest

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_store import ChapterStore

BACKEND = Path(__file__).resolve().parents[1]


def seed(tmp_path, titles):
    store = ChapterStore(tmp_path)
    return [store.create(t, "正文若干。").chapter_no for t in titles]


# ==================== L1 原子单元的键 ====================


def test_event_and_loop_ids_are_prefixed_by_identity_not_position():
    """事件主键前缀必须是身份。

    用显示序号拼出来的键会在插一章之后全体漂移：同一章重新提取一次，
    主键从 chapter_00003_evt_001 变成 chapter_00004_evt_001，
    Kuzu 的 MERGE 认不出它是同一个事件，图谱里就留下两份历史事件。
    """
    from app.services.summary.unified_index_extractor import prefix_ids_with_chapter

    result = {
        "events": [
            {"id": "evt_001", "summary": "甲", "preconditions": [{"event_id": "evt_002"}]},
            {"id": "evt_002", "summary": "乙", "motivations": [{"source_event": "evt_001"}]},
        ],
        "open_loops": [{"id": "loop_001", "desc": "伏笔"}],
        "conflicts": [{"id": "conflict_001", "name": "冲突"}],
    }
    prefix_ids_with_chapter("chapter_00042", result)

    assert [e["id"] for e in result["events"]] == [
        "chapter_00042_evt_001",
        "chapter_00042_evt_002",
    ]
    assert result["events"][0]["preconditions"][0]["event_id"] == "chapter_00042_evt_002"
    assert result["events"][1]["motivations"][0]["source_event"] == "chapter_00042_evt_001"
    assert result["open_loops"][0]["id"] == "chapter_00042_loop_001"
    assert result["conflicts"][0]["id"] == "chapter_00042_conflict_001"


def test_prefix_is_idempotent_for_already_prefixed_refs():
    """LLM 有时会直接吐出带前缀的 id，二次加前缀会让引用指向不存在的节点"""
    from app.services.summary.unified_index_extractor import prefix_ids_with_chapter

    result = {"events": [{"id": "chapter_00042_evt_001", "summary": "甲",
                          "preconditions": [{"event_id": "chapter_00042_evt_002"}]}],
              "open_loops": [], "conflicts": []}
    prefix_ids_with_chapter("chapter_00042", result)

    assert result["events"][0]["id"] == "chapter_00042_evt_001"
    assert result["events"][0]["preconditions"][0]["event_id"] == "chapter_00042_evt_002"


def test_extract_chapter_l1_refuses_non_canonical_id(tmp_path):
    """入口收口：非规范标识硬失败，不放行一个"看起来像"的键进下游"""
    from app.services.summary.unified_index_extractor import UnifiedIndexExtractor

    for bad in ("chapter_00042_大清洗", "42", "", "chapters/chapter_00042.md"):
        with pytest.raises(ValueError):
            _run(UnifiedIndexExtractor(tmp_path).extract_chapter_l1(
                chapter_id=bad, chapter_text="正文", chapter_title="T", chapter_order=1,
            ))


# ==================== 派生库里的章节列 ====================


def test_kuzu_chapter_columns_are_integer_typed():
    """图里不许再有 STRING 形态的章节列：字典序比较迟早会错位"""
    schema = _kuzu_schema()

    bad = re.findall(r"(\w*chapter\w*)\s+STRING", schema)
    assert bad == [], f"Kuzu 里仍有字符串章节列: {bad}"
    assert set(re.findall(r"(\w*(?:chapter_no|appearance_no))\s+INT64", schema)) == {
        "chapter_no", "start_chapter_no", "end_chapter_no",
        "created_chapter_no", "first_appearance_no",
    }


def test_kuzu_event_order_is_not_a_composite_number():
    """不许把章节编号二次编码进 chronological_order = no*100+idx"""
    assert "chronological_order" not in _kuzu_schema()
    assert "temporal_order" not in _kuzu_schema()
    assert "chapter_no * 100" not in _read("app/services/summary/unified_index_extractor.py")


def test_kuzu_graph_is_cleared_when_chapter_deleted():
    """删章必须同时清图：否则图里永远留着指向已删章节的事件"""
    code = _read("app/services/knowledge_graph/kuzu_client.py")
    assert "async def clear_chapter_data(self, chapter_no: int)" in code
    assert "async def delete_chapter_data" not in code
    # 而且真被接上了：删章端点要调用它
    assert "clear_chapter_data" in _read("app/api/endpoints/project.py")


def _kuzu_schema() -> str:
    """只取 CREATE TABLE 的 DDL 字符串，绕开解释历史的注释"""
    src = _read("app/services/knowledge_graph/kuzu_client.py")
    body = src.split("async def _create_schema", 1)[1].split("# 执行节点表创建", 1)[0]
    return "\n".join(
        line for line in body.splitlines() if not line.strip().startswith("#")
    )


def test_l1_entity_vector_store_schema_uses_chapter_no():
    src = _read("app/services/search/l1_entity_vector_store.py")
    assert "chapter_order INTEGER" not in src
    assert "chapter_no INTEGER NOT NULL" in src
    # 向量文本里不许烘进"第N章"：那是显示派生值，改名/插章会污染向量
    assert 'f"第{chapter' not in src


def test_l1_entity_store_is_sharded_per_work():
    """chapter_id 只在单部作品内唯一，全局共用一份库会让两本书互相覆盖"""
    src = _read("app/services/search/l1_entity_vector_store.py")
    assert "l1_entities_{self.work_scope}" in src
    assert 'self.db_path = data_dir / "l1_entities.db"' not in src
    # 单实例全局缓存会在切换作品后继续返回上一部作品的索引
    assert "_l1_entity_stores" in src and "global _l1_entity_store" not in src


def _write_work_id(tmp_path, work_id):
    from app.services.summary.storage_config import StorageConfig

    config_file = StorageConfig.get_project_config_path(tmp_path)
    config_file.parent.mkdir(parents=True, exist_ok=True)
    config_file.write_text(json.dumps({"work_id": work_id}), encoding="utf-8")


def test_work_scope_prefers_work_id_and_falls_back_to_path_hash(tmp_path):
    from app.services.search.search_common import resolve_work_scope

    (tmp_path / ".novelai").mkdir()
    hashed = resolve_work_scope(tmp_path)
    assert hashed.startswith("p") and len(hashed) == 13

    _write_work_id(tmp_path, "ab12cd34")
    assert resolve_work_scope(tmp_path) == "ab12cd34"

    # 同一部作品：路径哈希与 work_id 两条路都得稳定
    _write_work_id(tmp_path, "../../etc/passwd")
    unsafe = resolve_work_scope(tmp_path)
    assert "/" not in unsafe and unsafe != "ab12cd34"


# ==================== 搜索结果的章节口径 ====================


def test_result_grading_uses_position_and_never_guesses_from_id():
    """分级要的是读取位置。

    旧实现会 re.search(r"(\\d+)", chapter_id) 从标识里抠数字当位置——那是不变编号，
    删过章的书里"第 3 章"的编号可能是 42，距离算出来方向整个反过来。
    """
    from app.services.search.search_result_grader import Grade, grade_search_results

    graded = grade_search_results(
        [{"chapter_no": 42, "order": 3}, {"chapter_no": 1, "order": 40}, {"chapter_no": 9}],
        current_order=42,
    )
    assert graded[0]["grade"] == Grade.OK        # 位置 3，距当前 39 章 → 可自由引用
    assert graded[1]["grade"] == Grade.WARN      # 位置 40，距当前 2 章 → 别照抄
    assert graded[2]["grade"] == Grade.OK        # 没有 order ⇒ 不猜，原样放行
    assert graded[2]["grade_label"] == ""


def test_info_compressor_reads_chapter_no_key():
    src = _read("app/services/summary/info_compressor.py")
    assert 'metadata.get("chapter_num"' not in src
    assert 'metadata.get("chapter_no"' in src


def test_ln_builder_range_from_metadata_not_unit_id_regex():
    """Ln 的章节区间从 metadata 汇总，不再正则解 unit_id 字符串"""
    src = _read("app/services/summary/ln_recursive_builder.py")
    assert re.search(r"re\.match\(\s*[rR]?['\"]L\\d", src) is None
    assert "parse_id" in src


def test_worldbuilding_aggregator_skips_units_without_canonical_id(tmp_path, monkeypatch):
    """世界观聚合不再从文件名兜底反推章节"""
    from app.services.summary.storage_config import StorageConfig
    from app.services.worldbuilding.aggregator import ConceptAggregator

    l1_dir = StorageConfig.get_l1_index_dir(tmp_path)
    (l1_dir / "chapter_00007.json").write_text(
        json.dumps({"unit_id": "chapter_00007",
                    "tree_data": {"concepts": [{"name": "灵脉", "importance": 8}]}}),
        encoding="utf-8",
    )
    # 文件名看着像，但没有规范 unit_id：必须跳过
    (l1_dir / "chapter_00009.json").write_text(
        json.dumps({"tree_data": {"concepts": [{"name": "禁地", "importance": 9}]}}),
        encoding="utf-8",
    )

    concepts = ConceptAggregator(tmp_path).collect_all_concepts()

    assert [c["name"] for c in concepts] == ["灵脉"]
    assert concepts[0]["source_chapters"] == [7]


# ==================== helpers ====================


def _read(rel: str) -> str:
    return (BACKEND / rel).read_text(encoding="utf-8")


def _run(coro):
    import asyncio

    return asyncio.run(coro)
