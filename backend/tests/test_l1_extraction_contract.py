"""L1 提取链的契约对账（`docs/harness-alignment.md` §E6）。

钉的是**四道手必须交同一份东西**：

    提示词要求什么  →  schema 认什么  →  `_extract_l1_raw` 返回白名单  →  `atomic_unit` 落盘
                                                                        ↓
                                                              读侧 `.get("…")` 要的键

这条链断过一次、断了很久，而且**每次断得都不报错**：

- `entities` / `relations` 曾被第三道白名单吞掉，于是下游每次都走"自动构造"那条分支，
  而那条分支的日志写着「LLM 未返回 relations」—— 假话（事故记录见 `test_l1_relation_pipeline.py`）。
- `emotional_engine` 被**三道**一起吞：提示词第 7 节一直在要它，`L1ExtractionResult` 却不认它
  （`model_dump()` 于是静默丢），两份白名单又没点它。实测真实作品 2 部 / 11 份 L1
  **含这一格的 0 份**，而 `analyze_structure` 一直拿它算"高强度章节（情绪≥7）: 0 章"
  —— 把一件**从没发生过的观察**印成了一条关于这本书的统计。
- 同一条形状的第三次是那条 faiss 实体库："喂进去的形态与索引器读的键不匹配，`added` 恒为 0"
  （`ARCHITECTURE.md` N13），整条通道从来没写过一条记录却挂着工具名。

**三次同族失效说明缺的不是这一次的修复，是一次都不许再漏的对账。** 所以这里的判据全部是
"集合对集合"的机器检查（AST 认那个 dict 字面量），而不是"某个键名在文件里出现过"的字符串扫描
—— 后者会把注释、文档里的同名提及算成引用，误报一次就等着被放宽（§E5 立的纪律）。
"""
import ast
import asyncio
import json
import sys
from pathlib import Path
from types import SimpleNamespace

sys.path.insert(0, ".")

import pytest

from app.services.summary.extraction_models import EmotionalEngine, L1ExtractionResult
from app.services.summary.unified_extraction_prompts import build_unified_extraction_prompt

APP = Path(sys.modules["app"].__file__).resolve().parent
EXTRACTOR = APP / "services" / "summary" / "unified_index_extractor.py"
ANALYZER = APP / "tools" / "knowledge" / "structure_analysis_tool.py"

#: 提示词交付的 JSON 示例里由 **Python 侧补**的键（不是模型的交付项），所以 schema 不该有它们。
#: 例外只能在这里加，并附理由 —— 不许在断言里 `discard` 掉了事。
PYTHON_SIDE_KEYS = frozenset({"chapter_id", "chapter_order", "chapter_title",
                              "text_hash", "extracted_at", "tokens_used"})


def _parse(path: Path) -> ast.Module:
    source = path.read_text(encoding="utf-8")
    try:
        return ast.parse(source)
    except SyntaxError as e:  # noqa: BLE001
        # 尺子读不到东西时必须报，不许"跳过就通过" —— 否则判据会因为一次语法错而全绿。
        raise AssertionError(f"{path.name} 解析失败，判据无法执行: {e}") from e


def _find_fn(tree: ast.Module, name: str):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    raise AssertionError(
        f"找不到 {name}() —— 这条封条认的那个家变了。**封条必须红，不许改成跳过**："
        "认不出家就等于没有判据（§E5 契约 1 搬家时立的规矩）。"
    )


def _dict_keys(node: ast.Dict) -> set:
    return {k.value for k in node.keys if isinstance(k, ast.Constant)}


def _returned_dict(fn) -> ast.Dict:
    """函数里最后一条 `return {…}`（白名单就是它）。找不到即红，见 `_find_fn` 的同条理由。"""
    cands = [n for n in ast.walk(fn) if isinstance(n, ast.Return) and isinstance(n.value, ast.Dict)]
    assert cands, "这个函数没有 `return {…}` 字面量 —— 白名单的形状变了，判据要跟着重写而不是放宽"
    return cands[-1].value


def _assigned_dict(fn, target: str) -> ast.Dict:
    for node in ast.walk(fn):
        if isinstance(node, ast.Assign) and isinstance(node.value, ast.Dict):
            if any(getattr(t, "id", "") == target for t in node.targets):
                return node.value
    raise AssertionError(f"函数里没有 `{target} = {{…}}` 这份落盘白名单")


def _keys_read_from(fn, var: str) -> set:
    """某个函数里从**名为 `var` 的那个变量**上 `.get("X")` 取过的键。

    只认接收者，不认"这个键名在函数里出现过" —— 后者会把 `meta.get("title")`、
    `tree.get("conflicts")` 这些**嵌套层**的读取也算成对顶层原子单元的读取，
    判据第一次误报之后就会被放宽（§E5 立过：升尺子层级，不放宽判据）。
    """
    keys = set()
    for node in ast.walk(fn):
        if (isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute)
                and node.func.attr == "get"
                and isinstance(node.func.value, ast.Name) and node.func.value.id == var
                and node.args and isinstance(node.args[0], ast.Constant)
                and isinstance(node.args[0].value, str)):
            keys.add(node.args[0].value)
    return keys


# ═════════════════ T1｜提示词要的 == schema 认的 ═════════════════ T1

def test_prompt_example_keys_equal_schema_fields():
    """提示词末尾那份 JSON 示例是模型的交付合同；schema 是接住它的容器。两者必须同集合。

    改造前示例里有 `emotional_engine` 而 schema 没有 —— 于是模型每次交付它，Pydantic 每次
    静默丢一份，**双方都不报错**。这条判据断的就是这个缝：多一个键（要求了没人接）
    或少一个键（接了没人要求）都算漂。
    """
    prompt = build_unified_extraction_prompt("正文若干", "第一章")
    block = prompt[prompt.index("```json"):]
    block = block[block.index("{"):block.index("```", 3)]
    example = json.loads(block.replace("{{", "{").replace("}}", "}"))

    wanted = set(example) - PYTHON_SIDE_KEYS
    declared = set(L1ExtractionResult.model_fields)
    assert wanted == declared, (
        f"提示词要求而 schema 不认（会被 model_dump 静默丢）: {sorted(wanted - declared)}；"
        f"schema 认而没人要求（恒为空的字段）: {sorted(declared - wanted)}"
    )


# ═════════════ T2｜schema 认的都得过第三道白名单 ═════════════ T2

def test_every_schema_field_survives_the_raw_whitelist():
    """`_extract_l1_raw` 的返回值是一份**显式白名单**，漏一个键 = 上游全部工作归零。

    `entities`/`relations` 和 `emotional_engine` 都是在这里被吞的 —— 两次都"正常运行"，
    日志一句不响，因为丢键不是异常。
    """
    keys = _dict_keys(_returned_dict(_find_fn(_parse(EXTRACTOR), "_extract_l1_raw")))
    missing = set(L1ExtractionResult.model_fields) - keys
    assert not missing, f"这些字段被返回白名单吞掉了: {sorted(missing)}"


# ═════════════ T3｜读侧要的键，落盘那边必须给 ═════════════ T3

def test_read_side_keys_are_a_subset_of_the_written_keys():
    """`analyze_structure` 从**顶层原子单元**上取的键，必须是 `atomic_unit` 真写出去的键。

    这是最贴近事故的一条：**读侧要 `emotional_engine`，写侧从没写过它**。
    两边各自都"能跑"，于是这个洞活了很久 —— 直到有人去盘上数了一遍（0/11 有这一格）。

    射程只到顶层：`tree_data` / `graph_data` 各自内部还有一层键的对应关系，
    那一层今天不在本判据覆盖内（登记在 §E6「这一刀没做的事」），
    而不是"读侧的所有 get 都应该等于顶层"——那种写法第一次误报就会被放宽。
    """
    written = _dict_keys(_assigned_dict(
        _find_fn(_parse(EXTRACTOR), "extract_chapter_l1"), "atomic_unit"
    ))
    read = _keys_read_from(_find_fn(_parse(ANALYZER), "_load_l1_batch"), "l1")

    assert read, "读侧一个顶层键都没取到 —— 判据空转，先修判据再说代码"
    missing = read - written
    assert not missing, (
        f"读侧在要这些顶层键，而落盘白名单没点它们: {sorted(missing)}"
        " —— 模型会读到一份空统计，还会把它当成书的事实"
    )


# ═════════════════ T4｜情绪引擎没有 plausible default ═════════════ T4

def test_emotional_engine_has_no_plausible_default():
    """照 `test_style_features_have_no_plausible_default` 的钉法：判不准必须是 None。

    下游拿 `intensity` 算"高强度章节数""情绪平缓段""爽点间隔"。一个默认值 5 或
    一个默认情绪会**冒充一次真的观察**，而伪造的样本比少一个样本坏得多：
    少一个样本只是这条不判，多一个假样本会给作者一条系统编的结论。
    """
    empty = EmotionalEngine()
    assert empty.core_emotion is None and empty.intensity is None
    assert empty.trigger_pattern is None and empty.emotion_curve is None and empty.reader_hook is None

    source = EXTRACTOR.parent / "extraction_models.py"
    text = source.read_text(encoding="utf-8")
    block = text[text.index("class EmotionalEngine"):]
    block = block[:block.index("class L1ExtractionResult")]
    for planted in ('default="期待感"', 'default="爽感"', 'default="危机感"',
                    'default="代入感"', "default=5", "default=7"):
        assert planted not in block, f"伪测量又回来了：{planted}"


# ═════════════════ T5｜名字只有一个产地 ═════════════════ T5

def test_the_golden_three_rules_have_one_home():
    """「黄金三章」只能住在 `rules/golden_three_chapters.json` 那份铁律里。

    工具那格原名「黄金三章分析」，量的是"前三章冲突条数 ≥2、悬念 ≥1"，docstring 还宣称
    检查"第一章前 500 字有钩子 / 主角第一章出场 / 世界观不大量说明" —— **三条从未实现**。
    同名两产地的下游表现是模型按名字说话：它以为自己拿到了一次铁律体检。
    """
    analyzer = ANALYZER.read_text(encoding="utf-8")

    assert "### 黄金三章分析" not in analyzer, "那个名字回来了：它量的不是那条铁律"
    assert "黄金三章" in analyzer, "铁律的指路（rules/…）必须留着，不然这一格变成孤儿计数"
    for unimplemented in ("前500字有钩子", "主角第一章出场", "世界观不大量说明"):
        assert unimplemented not in analyzer, f"未实现的宣称又写回来了：{unimplemented}"

    rules = json.loads((APP / "data" / "writing_rules" / "golden_three_chapters.json")
                       .read_text(encoding="utf-8"))
    assert "核心痛点" in rules["content"], "铁律本体被改了：指路的那一句也就失效了"


def test_the_tool_stops_promising_an_auto_extraction():
    """description 是工具语义的唯一产地（§E4），它曾写着"如缺失会自动触发提取"。

    实际代码在 L1 为空时返回的是一句错误 + 让模型自己去调 `extract_chapter_l1`。
    ⇒ 一句广告让模型**白烧一轮**，然后把系统的沉默汇报成发现（§E5 那条病灶的同族）。

    ⚠️ 判据**认调用形状，不认字面**：这里不看"某句过期注释有没有回来"——
    本仓已经被同一条咬过五次（封条按文本扫会抓到记录事故的那句证词，于是为了变绿
    得删掉证据）。真正的契约是"这一格里没有任何提取调用"，它删不掉、也伪不出来。
    """
    from app.tools.knowledge.structure_analysis_tool import analyze_structure_tool as tool

    assert "自动触发提取" not in tool.description
    assert "extract_chapter_l1" in tool.description, "得说清该由谁去补索引"

    body = _find_fn(_parse(ANALYZER), "analyze_structure")
    callees = {
        (n.func.attr if isinstance(n.func, ast.Attribute) else getattr(n.func, "id", ""))
        for n in ast.walk(body) if isinstance(n, ast.Call)
    }
    assert not (callees & {"extract_chapter_l1", "UnifiedIndexExtractor"}), \
        f"它真的开始替作者调提取了（那是每次一条 LLM 花费）: {callees}"


# ═══════════════ T6/T7｜端到端 + 零覆盖如实（要真落盘）═══════════════

PAYLOAD = {
    "events": [
        {"id": "evt_001", "summary": "罗峰决定参加武者考核", "type": "Setup",
         "participants": ["罗峰", "林海"]},
    ],
    "entities": [{"name": "罗峰", "type": "Person", "description": "主角"}],
    "relations": [{"source": "罗峰", "target": "林海", "type": "冲突",
                   "event_id": "evt_001", "sentiment": -0.4}],
    "summary": {"core_conflict": "考核资格", "plot_flow": "被抢名额→决意参考",
                "keywords": ["考核"]},
    "open_loops": [{"id": "loop_001", "desc": "名额是谁动的手脚"}],
    "conflicts": [{"id": "conflict_001", "type": "Interpersonal", "desc": "名额被抢",
                   "participants": ["林海"]}],
    "concepts": [],
    "style_features": {"pov": "第三人称", "perspective": "限知视角",
                       "focus": ["心理描写"], "tone": "热血", "pace": "快节奏"},
    "emotional_engine": {"core_emotion": "期待感", "intensity": 8,
                         "trigger_pattern": "压制→不甘→立誓",
                         "emotion_curve": "上升", "reader_hook": "罗峰能否拿到考核资格"},
    "story_state": {"characters": [{"name": "罗峰", "status": "决意参考", "aliases": []}],
                    "locations": [], "items": [], "organizations": [], "foreshadowing": []},
}


class _StubLLM:
    def __init__(self, payload):
        self._content = json.dumps(payload, ensure_ascii=False)

    async def chat(self, **kwargs):
        return SimpleNamespace(content=self._content, tokens_used=50,
                               prompt_tokens=40, completion_tokens=10)


@pytest.fixture
def book(tmp_path, monkeypatch):
    """一本有三章正文的书（`_load_l1_batch` 要靠它把编号翻成显示位置）。"""
    from app.services.chapter.chapter_store import ChapterStore
    from app.services.project.project_context import project_context
    from app.services.project.project_manager import ProjectManager

    monkeypatch.setattr(ProjectManager, "get_work_id",
                        classmethod(lambda cls, path: "contractwork"), raising=False)
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: tmp_path)
    store = ChapterStore(tmp_path)
    for i in range(1, 4):
        store.create(f"第{i}章", f"他推开门，走进雨里。\n\n外{i}")
    return tmp_path


def _run(coro):
    return asyncio.run(coro)


def _write_l1(project_path: Path, chapter_no: int, payload: dict) -> None:
    """直接写一份 L1 文件 —— 用来复造**改造前**的盘上形状（那 11 份真实索引就是这个样子）。"""
    from app.services.chapter.chapter_identity import format_id
    from app.services.summary.storage_config import StorageConfig

    target = StorageConfig.get_l1_index_dir(project_path)
    target.mkdir(parents=True, exist_ok=True)
    (target / f"{format_id(chapter_no)}.json").write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )


def _old_shape(chapter_no: int) -> dict:
    """一份**没有** `emotional_engine` 的 L1：tree/graph 齐、情绪那一格整块缺席。"""
    return {
        "unit_id": f"chapter_{chapter_no:05d}",
        "metadata": {"chapter_no": chapter_no, "chapter_id": f"chapter_{chapter_no:05d}",
                     "chapter_title": f"第{chapter_no}章", "word_count": 12},
        "tree_data": {
            "detailed_summary": f"第{chapter_no}章的流程",
            "event_count": 1, "climax_count": 0,
            "conflicts": [{"id": f"c{chapter_no}", "type": "Interpersonal",
                           "desc": "名额之争", "participants": []}] if chapter_no % 2 else [],
            "open_loops": [{"id": "loop_001", "desc": "是谁动的手脚"}] if chapter_no == 1 else [],
            "concepts": [],
        },
        "graph_data": {"nodes": [], "edges": []},
        "style_features": {"pov": "第三人称", "tone": "热血", "pace": "快节奏"},
        "story_state": None,
    }


def test_extracted_l1_lands_the_emotion_engine_on_disk(book, monkeypatch):
    """端到端：模型交付的情绪引擎必须**真的在文件里**，五个键逐字对得上。

    这条是本文件的验收位 —— 前面几条断的都是形状，这条断"落没落下来"。
    改造前它必然红：三道白名单随便哪一道都能把它吞掉，而全流程一句 error 都不出。
    """
    from app.llm import factory as llm_factory
    from app.services.summary.unified_index_extractor import UnifiedIndexExtractor

    monkeypatch.setattr(llm_factory, "get_llm_provider", lambda model=None: _StubLLM(PAYLOAD))

    _run(UnifiedIndexExtractor(book).extract_chapter_l1(
        "chapter_00001", "他攥紧了考核通知书。", "参考", 1))

    files = list(((book / ".novelai") / "indexes" / "l1_index").glob("chapter_*.json"))
    assert files, "L1 没落盘"
    landed = json.loads(files[0].read_text(encoding="utf-8"))

    assert "emotional_engine" in landed, "又被吞了：落盘白名单没点这一格"
    ee = landed["emotional_engine"]
    assert set(ee) == {"core_emotion", "intensity", "trigger_pattern",
                       "emotion_curve", "reader_hook"}, f"落下来的不是那一格: {ee}"
    assert ee["core_emotion"] == "期待感" and ee["intensity"] == 8


def test_load_l1_batch_skips_an_index_whose_chapter_is_gone(book):
    """🔴 孤儿 L1 不进跨章统计：删掉的章节不该出现在节奏地图里

    这条判据以前住在 `_load_l1_batch` 自己的那个 `if order is None` 里，
    现在住在 `live_l1_files`（改造前六处数 `indexes/l1_index/` 的地方共用同一个产地，
    `docs/impact-surface.md` §八 P0-a）。**判据换了产地，测试就得跟着钉一次** ——
    否则下一次有人把它改回"各处自己 glob 完各自判断"，没有任何东西会挡住。

    ⚠️ 上一台（零覆盖那台）顺带也证明了"三份都在册的 L1 能全读出来"，
    所以这一台只补反方向：在册的一章都不能少，不在册的一章都不能多。
    """
    from app.tools.knowledge import structure_analysis_tool as sat

    for no in (1, 2):
        _write_l1(book, no, _old_shape(no))
    _write_l1(book, 77, _old_shape(77))  # 书里没有第 77 章，只有它留下的索引

    chapters = _run(sat._load_l1_batch(book))

    assert [c["chapter_no"] for c in chapters] == [1, 2], "已删章节混进了跨章统计"
    assert [c["order"] for c in chapters] == [1, 2], "显示位置是从册面算的，幽灵会把它挤乱"


def test_analyze_structure_declares_zero_instead_of_printing_zero(book):
    """零覆盖时报告必须说"没有数据"，**不许**输出 `0 章` 或一张空表。

    改造前重跑这份盘上形状，模型看到的是"高强度章节（情绪≥7）: 0 章"，于是它可以据此
    对作者说"你这本书没有情绪高潮"。那不是统计，是编造 —— 真相是系统从没测过这一层。
    """
    from app.tools.knowledge import structure_analysis_tool as sat

    for no in (1, 2, 3):
        _write_l1(book, no, _old_shape(no))

    chapters = _run(sat._load_l1_batch(book))
    assert len(chapters) == 3, "夹具坏了：三份 L1 没都读出来"
    for ch in chapters:
        assert not ch.get("emotional_engine"), "旧形状里这一格必须是空的，否则这条判据在断假事"

    rhythm = sat._analyze_rhythm(chapters)
    assert rhythm["emotion_coverage"] == {"have": 0, "total": 3}, "覆盖率算错，申报就是假话"
    assert "没有数据" in rhythm["trend"], f"趋势那行把无数据说成了结论: {rhythm['trend']}"
    assert "不代表" in rhythm["trend"], "无数据必须当场免责，否则「持平」会被读成对这本书的指控"

    curve = sat._analyze_emotional_curve(chapters)
    assert "没有数据" in curve, f"零覆盖还在只给一张空表: {curve}"
    assert "0 章" not in curve, "无覆盖被印成了「测到 0 章」这种假统计"

    opening = sat._analyze_opening_density(chapters)
    assert "没有数据" in opening, "开篇那格也得说清钩子与强度是无数据，而不是缺钩子"
