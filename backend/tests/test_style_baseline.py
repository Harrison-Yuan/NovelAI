"""文风基线 = 最近几章 vs 前面若干章**量出来的那条带**（投影，不落盘、不改稿）。

改造前的形状（读码实证）：`style_features` 有生产者、**零消费者** ——
`structure_analysis_tool.py:73` 把它取出来塞进每章 dict，`:90` 之后四个分析函数没有一个碰它。
S12「这十章的调子变了」今天唯一的处理是 `writing-workflow.md:45` 那句「读上一章尾部 50 行」，
没有任何代码验证模型是否真做了（§S12）。

这一层钉四件事：

· **基线是投影**：每次从盘上正文现量。作者改回那几章，漂移自动消失；没有
  `style_baseline.json` 这种账（S 组封条直接断不许写盘）。
· **宁缺勿假**：一条漂移要同时过三道门 —— 样本够（基线 ≥ 8 章）、连续 3 章同侧越界、
  越界幅度 ≥ 外沿的 25%。单章起伏（打戏、回忆章、视角切换）本来就不该来说话。
· **基线不许与它检查的章重叠**：拿自己当自己的参照，漂移要么恒成立要么永不成立，
  后者尤其阴 —— 它看起来一切正常。
· **只提示不改稿**：文风是品味判断，而品味判断今天没有误报率数据；误报三次的代价是
  作者不再相信系统对稿子做过的任何事（§6.10 那条教训在这里更贵）。

钉四层：P 判据（纯函数）、R 产地与注册表、W 接线、S 不许改稿/不许落盘。
"""

from pathlib import Path

import pytest

from app.services.style import (
    METRICS,
    ChapterStyle,
    baseline_to_prompt,
    chapter_metrics,
    compute_style_baseline_from_chapters,
    drift_phrase,
    drifts_for_chapter,
    style_snapshot,
)
from app.services.chapter.chapter_store import ChapterStore
from app.services.summary.extraction_models import StyleFeatures

APP = Path(__file__).resolve().parents[1] / "app"
STYLE_DIR = APP / "services" / "style"
FRONTEND_TRANSCRIPT_TYPES = (
    Path(__file__).resolve().parents[2] / "frontend-electron/src/types/transcript.types.ts"
)

_SENT = "他推门进来，屋里很暗。"
_SENT_CHARS = len(_SENT)  # 11；一句 10 字（不含句末标点），刚好不过短句门限


def _body(sentences: int, paragraphs: int = 4) -> str:
    """造一章：paragraphs 段、共 sentences 句（每句 10 字，无引号，不触发质量检查）。"""
    per = [sentences // paragraphs] * paragraphs
    for i in range(sentences % paragraphs):
        per[i] += 1
    return "\n\n".join(_SENT * max(1, n) for n in per)


def _steady(no: int, order: int) -> ChapterStyle:
    """样本正常范围内的一章（40–48 句）。"""
    return ChapterStyle(
        chapter_no=no,
        order=order,
        metrics=chapter_metrics(_body(40 + (no % 5) * 2)),
        steps={"pov": "第三人称", "tone": "紧张", "pace": "中节奏"},
    )


def _long(no: int, order: int) -> ChapterStyle:
    """明显超出那条带的一章（120 句）。"""
    return ChapterStyle(
        chapter_no=no,
        order=order,
        metrics=chapter_metrics(_body(120)),
        steps={"pov": "第三人称", "tone": "紧张", "pace": "中节奏"},
    )


def _book(tail=None, size=20):
    """前 size 章 steady，尾巴按 tail 给的构造器换掉（默认全 steady）。"""
    base = [_steady(no, no) for no in range(1, size + 1)]
    if tail is None:
        tail = [_steady(no, no + size) for no in range(size + 1, size + 4)]
    return base + tail


def _keys(drifts):
    return {(d.kind, d.key) for d in drifts}


# ═══════════════════════ P：判据（纯函数） ═══════════════════════


def test_a_steady_book_has_a_baseline_but_no_drift():
    baseline = compute_style_baseline_from_chapters(_book())
    assert baseline.ready
    assert not baseline.drifts
    assert baseline.centers, "有样本却没量出中心值，那条带是空的"
    assert "章长" in baseline_to_prompt(baseline)


def test_one_long_chapter_is_not_a_drift():
    """单章越界多半是作者有意为之（大场面、加更），不是漂移。这是三道门里第二道。"""
    tail = [_steady(21, 21), _steady(22, 22), _long(23, 23)]
    assert not compute_style_baseline_from_chapters(_book(tail=tail)).drifts


def test_three_consecutive_long_chapters_are_a_drift():
    baseline = compute_style_baseline_from_chapters(_book(tail=[_long(21, 21), _long(22, 22), _long(23, 23)]))
    assert ("metric", "chapter_length") in _keys(baseline.drifts)
    drift = next(d for d in baseline.drifts if d.key == "chapter_length")
    assert set(drift.chapters) == {21, 22, 23}


def test_alternating_lengths_is_ripple_not_drift():
    """长—常—长是起伏。同侧这道门不是装饰：忽长忽短的书没有"调子变了"这回事。"""
    tail = [_long(21, 21), _steady(22, 22), _long(23, 23)]
    assert not compute_style_baseline_from_chapters(_book(tail=tail)).drifts


def test_touching_the_band_is_not_a_drift():
    """越界幅度不够（50 句 vs 上沿 48 句那档）不算偏离 —— 第三道门。"""
    tail = [
        ChapterStyle(no, no + 20, chapter_metrics(_body(50)), {"pov": "第三人称", "tone": "紧张", "pace": "中节奏"})
        for no in (21, 22, 23)
    ]
    assert not compute_style_baseline_from_chapters(_book(tail=tail)).drifts


def test_recompute_is_idempotent_and_order_free():
    samples = _book(tail=[_long(21, 21), _long(22, 22), _long(23, 23)])
    once = compute_style_baseline_from_chapters(samples)
    twice = compute_style_baseline_from_chapters(list(reversed(samples)))
    assert [(d.kind, d.key, d.current_center) for d in once.drifts] == [
        (d.kind, d.key, d.current_center) for d in twice.drifts
    ]
    assert _keys(twice.drifts) == _keys(once.drifts)


def test_fixing_those_chapters_clears_the_drift():
    """投影的分水岭测试：把越界那几章改回正常，这一条漂移自动消失，无 TTL、无人销账。"""
    drifted = compute_style_baseline_from_chapters(
        _book(tail=[_long(21, 21), _long(22, 22), _long(23, 23)])
    )
    assert drifted.drifts
    fixed = compute_style_baseline_from_chapters(_book())
    assert not fixed.drifts


def test_the_whole_book_moving_is_not_a_drift():
    """基线不许与它检查的章重叠：全书一起变长时没有参照物，报漂移是假话，
    而"永不成立"这一侧更阴 —— 它看起来一切正常。"""
    all_long = [_long(no, no) for no in range(1, 24)]
    baseline = compute_style_baseline_from_chapters(all_long)
    assert baseline.ready
    assert not [d for d in baseline.drifts if d.kind == "metric"]


def test_degenerate_band_needs_a_doubled_margin():
    """样本恰好等长（带宽为零）时没有"越界"这回事：只能相对中线量，且门槛加倍。"""
    flat = _body(44)
    base = [ChapterStyle(no, no, chapter_metrics(flat)) for no in range(1, 21)]
    mild = [_body(52), _body(52), _body(52)]
    hard = [_body(84), _body(84), _body(84)]

    def tail(styles, start):
        return [ChapterStyle(no, no, chapter_metrics(b)) for b, no in zip(styles, range(start, start + 3))]

    assert not compute_style_baseline_from_chapters(base + tail(mild, 21)).drifts
    assert compute_style_baseline_from_chapters(base + tail(hard, 21)).drifts


def test_drift_follows_narrative_position_not_chapter_number():
    """order 是位置、chapter_no 是身份。"最后三章"必须是位置上的最后三章 ——
    插过序章的书里两者不同向，拿编号排会把序章当成全书最新。"""
    base = [ChapterStyle(100 + i, i, *_metrics_of(40 + (i % 5) * 2)) for i in range(1, 21)]
    tail = [ChapterStyle(no, 20 + k, *_metrics_of(120)) for k, no in enumerate((5, 6, 7), start=1)]
    baseline = compute_style_baseline_from_chapters(base + tail)
    length_drift = next(d for d in baseline.drifts if d.key == "chapter_length")
    assert set(length_drift.chapters) == {5, 6, 7}, "按编号排了尾巴，报的是没变的章"


def _metrics_of(sentences):
    return chapter_metrics(_body(sentences)), {"pov": "第三人称", "tone": "紧张", "pace": "中节奏"}


def test_sample_too_small_says_nothing():
    """3 章的书里"章长突然翻倍"通常就是作者刚写了一场大场面：不谈基线、不注入。"""
    samples = [_steady(no, no) for no in range(1, 4)] + [_long(4, 4), _long(5, 5), _long(6, 6)]
    baseline = compute_style_baseline_from_chapters(samples)
    assert not baseline.ready
    assert baseline.reason
    assert baseline_to_prompt(baseline) == ""


def test_a_step_drift_needs_the_tail_to_agree():
    """人称/节奏这一族：尾巴三章各说各话时不报（可能是多视角结构本来就该变）。"""
    base = [_steady(no, no) for no in range(1, 21)]
    tail = [
        ChapterStyle(no, no, chapter_metrics(_body(42)), steps)
        for no, steps in (
            (21, {"pov": "第三人称", "tone": "紧张", "pace": "快节奏"}),
            (22, {"pov": "第三人称", "tone": "紧张", "pace": "快节奏"}),
            (23, {"pov": "第三人称", "tone": "紧张", "pace": "慢节奏"}),
        )
    ]
    baseline = compute_style_baseline_from_chapters(base + tail)
    assert not [d for d in baseline.drifts if d.kind == "step"]


def test_a_step_mode_below_majority_is_not_a_baseline():
    """众数不过半 ⇒ 这本书本来就在几种调子之间摆，据它报警必然是误报。"""
    votes = ["快节奏"] * 7 + ["中节奏"] * 7 + ["慢节奏"] * 6
    base = [
        ChapterStyle(no, no, chapter_metrics(_body(42)), {"pace": pace})
        for no, pace in enumerate(votes, start=1)
    ]
    tail = [
        ChapterStyle(no, no, chapter_metrics(_body(42)), {"pace": "慢节奏"}) for no in (21, 22, 23)
    ]
    baseline = compute_style_baseline_from_chapters(base + tail)
    assert "pace" not in baseline.modes
    assert not [d for d in baseline.drifts if d.kind == "step"]


def test_unmeasured_style_is_not_a_reading():
    """`style_features` 没提取到（None / 缺键）的章**不许**被当成一种调子 —— 两个方向都不许：
    参照集里没测到就没有基线，尾巴里没测到就不是"换了调子"。
    这正是旧模型字段默认值（pov=第三人称、tone=热血、pace=中节奏）伪造测量的地方。"""
    base = [ChapterStyle(no, no, chapter_metrics(_body(42))) for no in range(1, 21)]
    tail = [
        ChapterStyle(no, no, chapter_metrics(_body(42)), {"pace": "快节奏"}) for no in (21, 22, 23)
    ]
    baseline = compute_style_baseline_from_chapters(base + tail)
    assert baseline.modes == {}
    assert not [d for d in baseline.drifts if d.kind == "step"]

    measured_base = [_steady(no, no) for no in range(1, 21)]
    blind_tail = [ChapterStyle(no, no, chapter_metrics(_body(42))) for no in (21, 22, 23)]
    reverse = compute_style_baseline_from_chapters(measured_base + blind_tail)
    assert "pace" in reverse.modes, "参照集测到了，众数就该在"
    assert not [d for d in reverse.drifts if d.kind == "step"], "把三章没测到读成了『调子变了』"


def test_every_drift_says_where_the_band_was():
    """只说"偏离了"没法定位该收多少：一行必须带原来的带与现在的读数。"""
    baseline = compute_style_baseline_from_chapters(
        _book(tail=[_long(21, 21), _long(22, 22), _long(23, 23)])
    )
    drift = next(d for d in baseline.drifts if d.key == "chapter_length")
    phrase = drift_phrase(drift)
    assert "章长" in phrase and "基线" in phrase
    assert f"{drift.band_high:.0f}" in phrase, "没把原来那条带报出来，模型只能猜该收多少"
    assert f"{drift.current_center:.0f}" in phrase, "没把现在的读数报出来，那句话没有落点"


def test_prompt_names_how_many_are_left_out():
    """注入有预算上限，但被压掉的量要说出口。"""
    base = [_steady(no, no) for no in range(1, 21)]
    tail = [
        ChapterStyle(no, no, chapter_metrics(_body(120)), {"pov": "第一人称", "tone": "幽默", "pace": "快节奏"})
        for no in (21, 22, 23)
    ]
    baseline = compute_style_baseline_from_chapters(base + tail)
    assert len(baseline.drifts) > 3, "夹具没造出够多的偏离，这条测试是空的"
    prompt = baseline_to_prompt(baseline, limit=3)
    assert "另有" in prompt and prompt.count("\n- ") >= 3


# ═══════════════════════ R：产地与注册表 ═══════════════════════


def test_every_registered_metric_is_actually_measured():
    """METRICS 是注册表，不是装饰：每个登记的特征都必须真的被量出来（与 CHECKS 同一条纪律）。"""
    measured = set(chapter_metrics(_body(42)))
    assert measured == {m.key for m in METRICS}, f"注册与测量不一致：{measured ^ {m.key for m in METRICS}}"


def test_style_features_have_no_plausible_default():
    """旧版每个字段都有一个"看起来总不会错"的默认值，于是"没测到"会被下游读成
    "这本书是第三人称 / 热血 / 中节奏"。文风基线拿它算众数，一个伪造的样本比少一个样本坏得多。"""
    empty = StyleFeatures()
    assert empty.pov is None and empty.tone is None and empty.pace is None
    assert empty.perspective is None and empty.focus is None

    source = (APP / "services" / "summary" / "extraction_models.py").read_text(encoding="utf-8")
    for planted in ('default="第三人称"', 'default="限知视角"', 'default="热血"', 'default="中节奏"'):
        assert planted not in source, f"伪测量又回来了：{planted}"


# ═══════════════════════ W：接线 ═══════════════════════

WORK = "stylework"


def _write_book(root: Path, specs):
    """specs = [(title, body)]，按顺序落盘。"""
    store = ChapterStore(root)
    for title, body in specs:
        store.create(title, body)
    return root


@pytest.fixture
def steady_book(tmp_path, monkeypatch):
    from app.services.project.project_context import project_context
    from app.services.project.project_manager import ProjectManager

    root = tmp_path / "steady"
    root.mkdir()
    specs = [(f"第{i}章 平稳", _body(42 + (i % 5) * 2)) for i in range(1, 24)]
    _write_book(root, specs)

    monkeypatch.setattr(
        ProjectManager, "get_work_id", classmethod(lambda cls, path: WORK), raising=False
    )
    monkeypatch.setattr(project_context, "is_project_open", lambda: True)
    monkeypatch.setattr(project_context, "get_project_path", lambda: root)
    return root


def _last_three(root: Path):
    from app.services.summary.l1_coverage import list_chapter_files

    chapters = sorted(list_chapter_files(root), key=lambda c: c["order"])
    return chapters[-3:]


def _lengthen(root: Path, sentences: int = 150):
    """把位置上的最后三章写长（盘上改，不动内存里的任何东西）。"""
    for chapter in _last_three(root):
        head, _, _ = chapter["path"].read_text(encoding="utf-8").partition("\n")
        chapter["path"].write_text(f"{head}\n\n{_body(sentences)}", encoding="utf-8")


def test_snapshot_reads_the_manuscript_from_disk(steady_book):
    assert not style_snapshot(steady_book).drifts, "平稳的书不该有偏离（夹具本身要能证伪）"

    _lengthen(steady_book)

    baseline = style_snapshot(steady_book)
    assert baseline.drifts, "改掉尾巴三章之后基线没跟上：它不是投影就是没在读盘"
    assert any(d.key == "chapter_length" for d in baseline.drifts)


def test_snapshot_is_scoped_per_work(steady_book, tmp_path):
    """A 书的调子不许端给 B 书（与质量债同一条纪律）：同一进程里两部书各自现量。"""
    other = tmp_path / "other"
    other.mkdir()
    _write_book(other, [(f"第{i}章 别的", _body(42)) for i in range(1, 24)])

    _lengthen(steady_book)
    assert style_snapshot(steady_book).drifts, "A 书自己都不报偏离，这条测试是空的"
    assert not style_snapshot(other).drifts, "B 书被端上了 A 书的偏离"


def test_injection_is_zero_token_before_the_sample_grows(tmp_path):
    """新书前几章：整段缺席，而不是"样本不足"四个字常驻烧 token。"""
    root = tmp_path / "new"
    root.mkdir()
    _write_book(root, [(f"第{i}章 开局", _body(42)) for i in range(1, 5)])
    assert baseline_to_prompt(style_snapshot(root)) == ""


def test_a_broken_l1_does_not_silence_the_ruler(steady_book):
    """乙族读 L1；读不出只影响枚举族，甲族（正文现量）照算 —— 基线不许因为一份坏索引
    对整个作者失声。"""
    from app.services.summary.storage_config import StorageConfig

    for chapter in _last_three(steady_book)[:1]:
        l1_path = StorageConfig.get_l1_index_file(steady_book, chapter["id"])
        l1_path.parent.mkdir(parents=True, exist_ok=True)
        l1_path.write_text("{这不是 JSON", encoding="utf-8")

    baseline = style_snapshot(steady_book)
    assert baseline.centers, "甲族被一份坏 L1 拖死了"


def test_the_style_section_is_mounted_where_the_model_will_see_it():
    """**注册 ≠ 挂载**（㊖ 那条教训）：`quality_debt` 曾注册在 BUILTIN_SECTIONS 里
    却没挂进注入清单，断了两代版本没人发现。新增一段必须同时动两处，这里两条一起断。

    挂载清单现在的产地是 resident 能力的 `context_sections`（v3），判据因此走
    `mounted_context_sections()` 而不是 grep `agent_node` 的源码 —— 要断的是
    运行时真正递给模型的那份清单，不是某个函数里恰好出现过的一行字。
    """
    from app.prompt_registry import get_prompt_registry
    from app.prompt_registry.providers import BUILTIN_SECTIONS

    registered = {sid for sid, _ in BUILTIN_SECTIONS}
    assert "style_baseline" in registered, "只注册不挂载：量得再准模型也一个字看不到"

    assert "style_baseline" in get_prompt_registry().mounted_context_sections(), (
        "注入清单里没有它 —— 这段永远进不了上下文"
    )


def test_the_injection_forbids_rewriting_for_the_baseline():
    """行动边界是文案的一部分：没有这句，模型会去把作者有意变调的那几章"修回"基线 ——
    那才是真正丢稿子的地方。断只可能出现在那句里的串，别断恰好也在别处出现的词。"""
    baseline = compute_style_baseline_from_chapters(
        _book(tail=[_long(21, 21), _long(22, 22), _long(23, 23)])
    )
    prompt = baseline_to_prompt(baseline)
    assert "已经落盘的章节不要为对齐基线去重写" in prompt


def test_hot_path_presents_only_when_the_tail_drifts(steady_book):
    """作者可见的那条 notice：判据要求连续三章同侧越界，所以它天然低频；
    且它只摊开来龙去脉，不动稿子。"""
    _lengthen(steady_book)
    baseline = style_snapshot(steady_book)
    chapter_no = baseline.drifts[0].chapters[0]
    assert drifts_for_chapter(baseline, chapter_no)
    assert not drifts_for_chapter(baseline, 1), "参照范围内的章不该被点名"

    source = (APP / "langgraph_agent" / "nodes" / "agent_node.py").read_text(encoding="utf-8")
    assert 'kind="style"' in source, "写盘热路径没接作者可见的那一条"


def test_notice_kind_is_registered_in_the_frontend():
    """跨语言封条：后端用的 notice 主题必须在 `NoticeKind` 里登记过。
    漏登记的后果是掉回默认语气 —— 而语气是主题派生的，这一步就是语义丢失。"""
    kinds = {"quality", "style"}
    union = FRONTEND_TRANSCRIPT_TYPES.read_text(encoding="utf-8")
    for kind in kinds:
        assert f'"{kind}"' in union, f"notice 主题 {kind} 没在前端登记"


# ═══════════════════════ S：不许复活的两样东西 ═══════════════════════


def _style_scan():
    """扫 AST，不扫注释 —— 文档里写着"不许落成 style_baseline.json"不该把封条弄红。

    返回 (这一层调用过的方法/函数名, 这一层 import 的模块)。
    """
    import ast

    called: set = set()
    imported: set = set()
    for path in sorted(STYLE_DIR.glob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Attribute):
                    called.add(node.func.attr)
                elif isinstance(node.func, ast.Name):
                    called.add(node.func.id)
            elif isinstance(node, (ast.Import, ast.ImportFrom)):
                if getattr(node, "module", None):
                    imported.add(node.module)
                for alias in node.names:
                    imported.add(alias.name)
    return called, imported


def test_no_baseline_is_written_to_disk():
    """基线是投影。落成 `style_baseline.json` 就是第二处事实：作者用外部编辑器改一次
    正文就对不上，而它不可重算（律一）。"""
    called, _ = _style_scan()
    for planted in ("write_text", "open", "mkdir", "dump", "save", "unlink"):
        assert planted not in called, f"文风层出现了写盘动作：{planted}"


def test_the_style_layer_never_edits_the_manuscript():
    """只提示、不改稿（§6.12）：这一层的依赖面必须小到"读正文 + 读 L1 + 算"为止 ——
    叫模型、写稿、发提案都得先长出一个看得见的依赖，而这里一个都不许有。
    想升级成自动改稿，先按 §6.6 那条去攒误报率数据。"""
    _, imported = _style_scan()
    allowed_prefixes = ("app.core", "app.services.chapter", "app.services.summary", "app.services.style")
    for module in imported:
        if module.startswith("app."):
            assert module.startswith(allowed_prefixes), f"文风层伸出了新依赖：{module}"

    joined = " ".join(sorted(imported))
    for forbidden in ("quality", "repair", "tools", "langgraph_agent", "prompt_registry"):
        assert forbidden not in joined, f"文风层依赖了 {forbidden}：它开始改稿或叫模型了"
