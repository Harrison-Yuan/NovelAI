"""L1 里的 entities/relations 到底有没有走到图上。

触发它的是盘上的一个统计：全部 2 个作品、14 份 L1、69 条人物↔人物关系边，
**sentiment 无一例外是 0**。往下查出的不是"模型没抽好"，而是一条从来没接通的数据通道：

`_extract_l1_raw` 的返回值是一份**显式白名单**，里面没有 `entities` 和 `relations`。
下游 `extract_chapter_l1` 拿 `l1_data.get('relations')` 判空，于是**每次**必然走
`_auto_construct_relations`，而那条分支的日志写着
「⚠️ LLM未返回relations，Python自动构造」—— 这句话一直是假的。

三个连带缺陷让症状互相掩盖，所以它活了很久：
1. 提示词内部自相矛盾：一处教 `relation_type` + 英文枚举（TALKS_TO…），
   一处教 `type` + 中文，而校验模型要的是 `type` ⇒ 13 次 ValidationError，
   而校验的正是那份马上要被丢掉的数据。
2. `ESMGraphBuilder` 缺 `type` 时兜底成 `label="INTERACTS"` / `relation_type=""`，
   于是"键名不一致"这件事即使发生也不会露出来（实测：relation_type 进 → 类型被静默擦掉）。
3. `_infer_sentiment` 拿**中文**类型去比**英文**字面量，八个分支一个都命中不了，
   永远 return 0.0 —— 即使兜底构造生效，情感维度也从来没被实现过。

规格：图谱是 L1 的只读投影（docs / app/services/graph/projection.py）。
"""
import asyncio
import json
import sys
from types import SimpleNamespace

sys.path.insert(0, '.')

import pytest

from app.services.summary.esm_graph_builder import ESMGraphBuilder
from app.services.summary.unified_extraction_prompts import build_unified_extraction_prompt
from app.services.summary.unified_index_extractor import (
    UnifiedIndexExtractor, prefix_ids_with_chapter,
)


def call(coro):
    return asyncio.run(coro)


# 一份"模型正常交付"的响应：relations 用的是校验模型要求的键名 type
VALID_PAYLOAD = {
    "events": [
        {"id": "evt_001", "summary": "季杳带裴照求医", "type": "Setup", "participants": ["季杳", "裴照"]},
        {"id": "evt_002", "summary": "裴照讲述联盟真相", "type": "Climax", "participants": ["季杳", "裴照"]},
    ],
    "entities": [
        {"name": "季杳", "type": "Person", "description": "主角"},
        {"name": "裴照", "type": "Person", "description": "档案室副室长"},
    ],
    "relations": [
        {"source": "季杳", "target": "裴照", "type": "帮助",
         "event_id": "evt_001", "sentiment": 0.8},
    ],
    "summary": {"core_conflict": "身份与追查", "plot_flow": "求医→揭底", "keywords": ["矿道"]},
    "open_loops": [{"id": "loop_001", "desc": "表B是什么"}],
    "conflicts": [],
    "concepts": [],
}


class _StubLLM:
    def __init__(self, content):
        self._content = content

    async def chat(self, **kwargs):
        return SimpleNamespace(
            content=self._content, tokens_used=123, prompt_tokens=100, completion_tokens=23,
        )


@pytest.fixture
def extractor(tmp_path, monkeypatch):
    monkeypatch.setattr("app.services.project.project_manager.ProjectManager.get_work_id",
                        classmethod(lambda cls, path: "testwork"), raising=False)
    return UnifiedIndexExtractor(tmp_path)


def _patch_llm(monkeypatch, payload):
    monkeypatch.setattr("app.llm.factory.get_llm_provider",
                        lambda model=None: _StubLLM(json.dumps(payload, ensure_ascii=False)))


# ═════════════════════ 1. 白名单不许再吞掉 entities/relations ═════════════════════


def test_raw_extraction_returns_entities_and_relations(extractor, monkeypatch):
    """这条就是本次事故的本体：它们曾被算出来了，却在返回值那一步被丢掉。"""
    _patch_llm(monkeypatch, VALID_PAYLOAD)

    out = call(extractor._extract_l1_raw("chapter_00002", "正文若干", "清场夜", 2))

    assert out["relations"], "relations 又没出现在返回值里 —— 下游会把它当成 LLM 没返回"
    assert out["entities"], "entities 同上"
    assert out["relations"][0]["type"] == "帮助"
    assert out["relations"][0]["sentiment"] == 0.8, "模型给的情感被抹掉了"


def test_the_auto_construct_branch_now_actually_means_what_it_says(extractor, monkeypatch):
    """那条 "LLM未返回relations" 的日志必须重新成为真话。

    给它一份**确实没有** relations 的响应，兜底才该生效；有 relations 时不许进兜底。
    """
    _patch_llm(monkeypatch, VALID_PAYLOAD)
    out = call(extractor._extract_l1_raw("chapter_00002", "正文", "清场夜", 2))

    rel = out["relations"][0]
    # event_id 被加了章节前缀，这是**应该**变的（见本文件第 2 节）；其余字段必须原样是模型那份
    assert rel["event_id"] == "chapter_00002_evt_001"
    assert {k: v for k, v in rel.items() if k != "event_id"} == {
        k: v for k, v in VALID_PAYLOAD["relations"][0].items() if k != "event_id"
    }, "模型那份关系被换掉了"

    no_rel = {k: v for k, v in VALID_PAYLOAD.items() if k != "relations"}
    _patch_llm(monkeypatch, no_rel)
    out2 = call(extractor._extract_l1_raw("chapter_00003", "正文", "坠舰", 3))
    assert out2["relations"] == [], "这里才该是「LLM 没返回」的样子：交白卷时拿到空"


# ═════════════════════ 2. 关系引用的事件主键要跟着换 ═════════════════════


def test_relation_event_id_follows_the_prefixed_event():
    """事件刚被换成 chapter_00042_evt_002，关系里的引用不许还留着 evt_002。

    漏改不报错，只会让一条关系挂在不存在的事件上 —— 而这正是本函数 docstring
    警告的那件事，它此前只改了 events/open_loops/conflicts。
    """
    result = {
        "events": [{"id": "evt_001", "summary": "甲"}, {"id": "evt_002", "summary": "乙"}],
        "open_loops": [], "conflicts": [],
        "relations": [
            {"source": "甲", "target": "乙", "type": "对话", "event_id": "evt_002", "sentiment": 0.5},
            {"source": "甲", "target": "乙", "type": "冲突", "event_id": "chapter_00042_evt_001",
             "sentiment": -0.6},   # 已带前缀：不许二次加
        ],
    }

    prefix_ids_with_chapter("chapter_00042", result)

    assert result["relations"][0]["event_id"] == "chapter_00042_evt_002"
    assert result["relations"][1]["event_id"] == "chapter_00042_evt_001", "二次加前缀会指向不存在的节点"


# ═════════════════════ 3. 提示词内部不许对同一件事有两种说法 ═════════════════════


def test_prompt_uses_one_relation_key_name():
    """同一个 prompt 里教两种键名，模型就会两头各听一部分。"""
    text = build_unified_extraction_prompt("正文若干", "测试章")

    assert "relation_type" not in text, "提示词里还在教 `relation_type` 这个键名"
    for english in ("TALKS_TO", "CONFLICTS_WITH", "HELPS:", "LOVES:"):
        assert english not in text, f"提示词里还留着英文枚举 {english}"
    assert '"type": "对话"' in text, "JSON 示例是模型最主要的依据，必须给中文 type"


def test_prompt_agrees_with_the_validation_model():
    """提示词写的键，必须就是 `Relation` 要求的键。"""
    from app.services.summary.extraction_models import Relation

    fields = set(Relation.model_fields)
    text = build_unified_extraction_prompt("正文", "测试章")
    for required in ({"source", "target", "type", "event_id"} & fields):
        assert required in text, f"校验模型要 {required}，提示词却没提"


# ═════════════════════ 4. 图侧不许兜底造出一条没类型的边 ═════════════════════


def _rel_edges(tree):
    g = ESMGraphBuilder.build_graph(tree)
    return [e for e in g["edges"] if (e.get("properties") or {}).get("type") == "relationship"]


def test_missing_type_drops_the_edge_and_says_so():
    """旧行为：兜成 label="INTERACTS" + relation_type="" —— 有边、没信息、不报错。

    只断言"不建边"还不够：那正是这条通道哑了三个月的原因。它必须**说出来**。
    """
    from loguru import logger

    tree = {"events": [], "entities": [], "relations": [
        {"source": "季杳", "target": "裴照", "relation_type": "对话", "sentiment": 0.8},
    ]}
    warnings = []
    sink_id = logger.add(lambda m: warnings.append(str(m)), level="WARNING")
    try:
        edges = _rel_edges(tree)
    finally:
        logger.remove(sink_id)

    assert edges == [], "缺 type 的关系照样建了边（多半是那个 INTERACTS 兜底）"
    text = "\n".join(warnings)
    assert "没有建成边" in text, "少画了边却一声不吭 —— 这条通道下次哑掉仍然没人知道"
    assert "季杳→裴照" in text, "要报出是哪一条关系"
    assert "收到的键" in text, "要报出实际收到的键名，否则查不到是模型没给还是键名不对"


def test_valid_relation_becomes_an_edge_with_its_type_and_sentiment():
    tree = {"events": [], "entities": [], "relations": [
        {"source": "季杳", "target": "裴照", "type": "对话",
         "event_id": "chapter_00002_evt_001", "sentiment": 0.8},
    ]}

    edges = _rel_edges(tree)

    assert len(edges) == 1
    e = edges[0]
    assert (e["label"], e["properties"]["relation_type"]) == ("对话", "对话")
    assert e["properties"]["sentiment"] == 0.8


def test_relation_missing_endpoints_does_not_raise():
    """第一次吃未经 Pydantic 校验的模型输出：缺端点不能把整次提取炸掉。"""
    tree = {"events": [], "entities": [], "relations": [
        {"target": "裴照", "type": "对话"},
        {"source": "季杳", "type": "对话"},
    ]}

    assert _rel_edges(tree) == []


# ═════════════════════ 5. 兜底构造的情感必须真的存在 ═════════════════════


def test_sentiment_table_covers_every_type_the_inferrer_can_emit():
    """这条是防再犯的锚：两个函数的取值集合必须对得上。

    旧实现拿中文类型去比 'FIGHTS'/'TALKS_TO' 这类英文字面量，八个分支全落空，
    sentiment 恒为 0 —— 而这件事在盘上表现为"69 条边全是 0"，看了三个月没人怀疑。
    """
    e = object.__new__(UnifiedIndexExtractor)

    probes = [
        {"summary": "他击杀了对手", "type": "Climax"},
        {"summary": "他帮助了路人", "type": "Setup"},
        {"summary": "两人交谈片刻", "type": "Setup"},
        {"summary": "他们初次见面", "type": "Setup"},
        {"summary": "她暗恋着他", "type": "Setup"},
        {"summary": "师父教导弟子", "type": "Setup"},
        {"summary": "双方对峙", "type": "Setup"},
        {"summary": "什么都没发生", "type": "Setup"},
        {"summary": "还是一什么都没发生", "type": "Climax"},
    ]
    produced = {e._infer_relation_type(p) for p in probes}

    assert produced, "推导不出任何类型，本用例失去意义"
    assert produced <= set(UnifiedIndexExtractor._SENTIMENT_BY_TYPE), (
        f"这些类型不在情感表里，sentiment 会静默变 0：{produced - set(UnifiedIndexExtractor._SENTIMENT_BY_TYPE)}"
    )

    # ⚠️ 只查"表覆盖了类型"是不够的（一次变异验证暴露的）：函数完全可以不看这张表，
    # 表照样齐全。所以逐型问一次函数本身 —— 这才真正钉住"中文类型能拿到非零情感"。
    for rel_type, expected in UnifiedIndexExtractor._SENTIMENT_BY_TYPE.items():
        got = e._infer_sentiment({"summary": "", "type": ""}, rel_type)
        assert got == expected, f"{rel_type} 的情感应当是 {expected}，实得 {got}"


def test_auto_constructed_relations_carry_nonzero_sentiment():
    """整条兜底链走完，情感不该还是恒 0。"""
    e = object.__new__(UnifiedIndexExtractor)
    events = [
        {"id": "chapter_00002_evt_001", "summary": "季杳救了裴照", "participants": ["季杳", "裴照"]},
        {"id": "chapter_00002_evt_002", "summary": "两人与追兵对峙", "participants": ["追兵", "季杳"]},
    ]

    rels = e._auto_construct_relations(events)

    assert rels, "兜底没造出关系"
    assert all("type" in r for r in rels), "兜底产物的键名必须就是 type（图侧只认这个）"
    assert any(r["sentiment"] != 0.0 for r in rels), (
        f"兜底构造的情感仍是恒 0（这才是盘上 69/69 的成因）: {[r['sentiment'] for r in rels]}"
    )
