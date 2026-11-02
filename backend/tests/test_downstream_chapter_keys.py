"""下游派生工件的章节键位契约（Slice 4）。

身份收敛之后，"章节"在下游只能以两种形态存在：
    L1 / 版本目录 / Ln / 图谱投影   →  chapter_no（整数）或 format_id(no)
    给人看的标签                    →  现算，绝不落盘

这一组测试锁的是"不许再出现第三种形态"：显示序号 order、文件名 stem、
相对路径 chapters/chapter_x.md、复合序号 chapter_no*100+idx。
每一种都曾在系统里当过键，也都曾因为改名或插章而静默错位。
"""

import importlib
import json
import re
from pathlib import Path

import pytest

from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_store import ChapterStore
from app.services.graph.projection import build_projection
from app.services.summary.esm_graph_builder import ESMGraphBuilder
from app.services.summary.storage_config import StorageConfig

BACKEND = Path(__file__).resolve().parents[1]


def seed(tmp_path, titles):
    store = ChapterStore(tmp_path)
    return [store.create(t, "正文若干。").chapter_no for t in titles]


def write_l1_graph(project, chapter_no, events=(), entities=(), relations=()):
    """落一个带 graph_data 的 L1 单元（图由真实的 ESMGraphBuilder 现算）"""
    unit_id = format_id(chapter_no)
    payload = {"events": [dict(e) for e in events], "open_loops": [], "conflicts": []}
    graph_data = ESMGraphBuilder.build_graph({
        "events": payload["events"],
        "entities": [dict(x) for x in entities],
        "relations": [dict(r) for r in relations],
    })
    l1_dir = StorageConfig.get_l1_index_dir(project)
    (l1_dir / f"{unit_id}.json").write_text(
        json.dumps({"unit_id": unit_id, "graph_data": graph_data}, ensure_ascii=False),
        encoding="utf-8",
    )


# ==================== L1 原子单元的键 ====================


def test_event_and_loop_ids_are_prefixed_by_identity_not_position():
    """事件主键前缀必须是身份。

    用显示序号拼出来的键会在插一章之后全体漂移：同一章重新提取一次，
    主键从 chapter_00003_evt_001 变成 chapter_00004_evt_001，
    跨章引用（后一章的动机指向前一章的事件）就此指到一个不存在的节点。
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


# ==================== 图谱投影的章节键 ====================


def test_projection_chapter_keys_are_integers(tmp_path):
    """投影里章节只能是整数：字符串键迟早按字典序比较错位"""
    write_l1_graph(tmp_path, 10, events=[{
        "id": "evt_0001", "summary": "甲", "type": "Setup", "importance": 5,
        "participants": ["陆沉"],
    }])

    p = build_projection(tmp_path)

    assert all(isinstance(e.chapter_no, int) for e in p.events)
    assert all(isinstance(s.chapter_no, int) for s in p.states)
    assert all(isinstance(r.chapter_no, int) for r in p.relationships)
    assert all(isinstance(no, int) for no in p.chapters)


def test_event_seq_is_position_within_chapter_only(tmp_path):
    """章内序号就是数组位置：绝不乘上章节号拼成一个"全局序"。

    复合序（chapter_no*100+idx）曾在三处各拼各的，插一章之后新旧序同时存在，
    时间轴按哪个排全看运气。

    用第 10 章正是为了暴露"乘以 100"那类写法；夹具连建 10 章正文，
    因为投影只折叠在册章（`live_l1_files`）。
    """
    seed(tmp_path, [f"第{i}章" for i in range(1, 11)])
    write_l1_graph(tmp_path, 10, events=[
        {"id": "evt_0001", "summary": "甲", "type": "Setup", "importance": 5, "participants": []},
        {"id": "evt_0002", "summary": "乙", "type": "Climax", "importance": 5, "participants": []},
    ])

    p = build_projection(tmp_path)

    assert [e.seq for e in p.events] == [0, 1]
    src = _read("app/services/summary/unified_index_extractor.py")
    assert "chapter_no * 100" not in src and "LOOP_SEQ_BASE" not in src


def test_graph_has_no_store_of_its_own():
    """图谱不许再有自己的存储。

    曾经它是 L1 + Kuzu 两份事实，而 Kuzu 那份因为一句写错的 Cypher 停摆了
    很久都没人发现：写端报错被吞、读端返回空图。删掉这层存储，
    "两处不对账"这一整类故障就没有了寄主 —— 这条测试是它的墓碑。
    """
    with pytest.raises(ModuleNotFoundError):
        importlib.import_module("app.services.knowledge_graph")

    # 注释里还可以讲"kuzu 为什么被拆"，代码里不许再引它
    for rel in ("app/api/endpoints/project.py",
                "app/services/summary/unified_index_extractor.py",
                "app/services/summary/ln_recursive_builder.py",
                "app/api/endpoints/graph_relationships.py"):
        src = _read(rel)
        assert "knowledge_graph" not in src, rel
        assert "get_kuzu_client" not in src, rel
    assert not hasattr(StorageConfig, "get_kuzu_graph_dir")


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
    """Ln 的章节区间从 metadata/parse_id 汇总，绝不正则解 unit_id 字符串。

    T2 后"区间怎么算"搬进了规划器 ln_coverage（构建器不再自己算区间，
    盘上文件的身份由成员集合派生）——封条跟着规则的产地走。
    规划器里的 `^L\\d+$` 只认**层目录名**（L2/L3 标签），不是章节身份，不在本规则射程。
    """
    planner = _read("app/services/summary/ln_coverage.py")
    assert re.search(r"re\.match\(\s*[rR]?['\"]L\\d", planner) is None
    assert "parse_id" in planner

    builder = _read("app/services/summary/ln_recursive_builder.py")
    assert re.search(r"re\.match\(\s*[rR]?['\"]L\\d", builder) is None


def test_bible_candidates_skip_units_without_canonical_id(tmp_path, monkeypatch):
    """候选聚合不从文件名兜底反推章节

    ⚠️ 两份 L1 **都必须在册**（这里连建 9 章正文）：若第 9 章不在册，它会被
    册面过滤（`live_l1_files`）先拦掉，"缺规范 unit_id 就跳过"这条判据根本没被执行 ——
    把那段跳过逻辑删掉测试照样绿，那是一条假测试。
    """
    from app.services.summary.storage_config import StorageConfig
    from app.services.world_bible.candidates import collect_candidates

    seed(tmp_path, [f"第{i}章" for i in range(1, 10)])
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
    concepts = collect_candidates(tmp_path, kind="concepts")

    assert [c.name for c in concepts] == ["灵脉"]
    assert concepts[0].origin_chapters == [7]


# ==================== helpers ====================


def _read(rel: str) -> str:
    return (BACKEND / rel).read_text(encoding="utf-8")


def _run(coro):
    import asyncio

    return asyncio.run(coro)
