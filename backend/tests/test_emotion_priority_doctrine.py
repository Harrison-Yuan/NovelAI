"""「情绪优先于文笔」这条创作认知，以及它与观测层**必须共用一套词**的对账。

作者给的口径（本文件判据的来源，原话）：
> 白金作家清楚，读者追更的动力是「情绪体验的连续性」，而非辞藻。任何描写、设定、人物对话，
> 如果不能在当下章节推动「期待感、爽感、危机感、代入感」中的至少一项，就是无效内容。

为什么这条需要判据，而不是写完就算落地（三件实测出来的事）：

1. **它是下一次 prompt 压缩的第一批牺牲品。** 常驻正文每个字都贵 —— 这一节实测 +640 字
   （主 Agent 4948 → 5588、子 Agent 3843 → 4484），而"合并几节散文"是本仓真做过的事
   （`ARCHITECTURE.md` §3.2）。判据断的是**渲染后的 system**，与 §E5「注册 ≠ 挂载」同族：
   写在某个文件里的一句话，模型可能一个字都读不到。
2. **落地前，判断词表和观测词表是两套。** 这条认知进来之前，逐章观测 `core_emotion` 的取值是
   "爽感释放/紧张好奇/意难平/治愈满足/愤怒复仇"，与创作判断用的"期待感/爽感/危机感/代入感"
   **没有一个字相同**。后果不是不好看：模型对作者说"这段不推任何一感"，而系统给出的情绪曲线
   按另一套词统计 ⇒ 判断与读数永远对不上账。所以本文件最要紧的一条不是"这句话在不在"，
   而是**三处产地（能力正文 / 提取提示词 / 校验 schema）的词表逐字相等**。
3. **换词表只有这次是免费的。** 实测真实作品 11 份 L1 **没有一份**带着 `emotional_engine`
   （`docs/harness-alignment.md` §E6 那条断链），所以不存在"历史数据算哪套词"的混存问题。
   断链补上之后再改，就得背上那份账 —— 所以两件事的顺序是定死的，不是顺手。

三处词表的**权威是作者的这句话**；其余两处必须等于它，因此下面的判据都朝同一个集合对账，
而不是各断一句"这段话在不在"。
"""
import re
import sys
from pathlib import Path

sys.path.insert(0, ".")

from app.prompt_registry.registry import get_prompt_registry
from app.services.summary.extraction_models import EmotionalEngine
from app.services.summary.unified_extraction_prompts import build_unified_extraction_prompt

#: 判据词表（作者原话给的四感）。除本行之外，任何地方都不许给它加减成员。
CANONICAL = ("期待感", "爽感", "危机感", "代入感")

#: 改造前观测层那套旧词。它回来 = 两套词复活，本文件的核心判据当场失效。
STALE = ("爽感释放", "紧张好奇", "意难平", "治愈满足", "愤怒复仇")

#: **旧词的形状**，供 T38 全仓扫用。它比上面那个元组宽：
#: ① 带不带加号都算（`紧张好奇` 写歪成 `紧张+好奇` 仍是同一套词，元组按字面匹配会漏）；
#: ② 收进当年没进 STALE 的那几个（`震撼+痛快`）—— 它们同样不属于四感，
#:    判据要拦的是"另一套情绪名字"，不是那五个特定字符串。
STALE_SHAPE = re.compile("爽感释放|治愈满足|愤怒复仇|意难平|紧张\\+?好奇|震撼\\+?痛快")

#: 词表在文本里的书写形状：`**期待感**（解释…）`。认这个形状，不认"任何以感结尾的词" ——
#: 后者会把「质感/美感/节奏感」这类普通词也算成词表成员，判据第一次误报之后就会被放宽。
ENUM_SHAPE = re.compile(r"\*\*([\u4e00-\u9fa5]{1,4})\*\*（")


def _system(delegated: bool) -> str:
    return get_prompt_registry().render(
        "agent.system", {"core": {}}, extra_vars={"delegated": delegated}
    ).content


def _doctrine_section(text: str) -> str:
    """从 `[情绪优先]` 到下一个 `[某节]` 为止 —— 只在**这一节**里数词表。"""
    start = text.index("[情绪优先]")
    nxt = re.search(r"\n\[", text[start + 1:])
    return text[start:start + 1 + nxt.start()] if nxt else text[start:]


def _core_emotion_line(prompt: str) -> str:
    """提取提示词里声明 `core_emotion` 取值那一句（不是末尾的 JSON 示例）。"""
    m = re.search(r"- core_emotion:.*?(?=\n- |\n⚠️|\n\n)", prompt, re.S)
    assert m, "提取提示词里找不到 core_emotion 的取值声明 —— 词表没了产地"
    return m.group(0)


# ═════════════════ D1｜这条认知真的进了两支 system ═════════════════

def test_the_doctrine_is_in_both_branches_of_the_rendered_system():
    """两支都要有：子 Agent 同样在写正文。

    把它塞进 `{% if not delegated %}` 最省字，也最坏 —— 那等于"主 Agent 按情绪判、
    被派出去写的那支按文笔写"，同一本书两种口径。反向对照用 `[改动怎么落地]`
    （讲作者那条通道，子 Agent 没有作者可指路）：它必须**只在作者那一支**。
    有这条反向，前面那几个断言才不是"整份 system 里恰好有这些字"。
    """
    author, delegated = _system(False), _system(True)

    for tag, text in (("作者支", author), ("子 Agent 支", delegated)):
        assert "[情绪优先]" in text, f"{tag}读不到这一节 = 这条认知对它是空话"
        for word in CANONICAL:
            assert word in text, f"{tag}缺了四感里的「{word}」"
        assert "无效内容" in text, f"{tag}没把「不推动任何一感 = 无效内容」这条判据说出口"

    assert "[改动怎么落地]" in author
    assert "[改动怎么落地]" not in delegated, "子 Agent 没有作者可指路，念按钮名会教它以为自己能落地"


def test_the_reason_survives_next_to_the_rule():
    """只留口号会让它被下一次改写悄悄降级成一句"文笔不重要"，所以断它给的**依据**与**尺度**：

    - 依据是"读者追更靠情绪体验的连续性" —— 作者问"凭什么删我这段"时，模型必须答得出这句；
    - 尺度是"**当下这一章**" —— 跨章有用的铺陈，当章仍然不推任何一感，这正是最常见的误判处。
    """
    section = _doctrine_section(_system(False))
    assert "情绪体验的连续性" in section, "判据的依据丢了，剩下的就是一条不许质疑的规矩"
    assert "当下这一章" in section, "没有这个限定，任何慢热铺垫都能自称「跨章有用」"


def test_it_does_not_become_a_license_to_flatten_prose():
    """这条认知有两个明显的写歪方向，两个都拦：

    ① 读成"文笔无用" ⇒ 开始交粗稿。所以"文笔不是不重要，是**不优先**"那句必须在。
    ② 读成"四项都点一遍" ⇒ 判据退化成装饰，什么都不推动也能自称推动了两项。
       所以"判不准就说判不准、不要凑数"那句必须在。
    """
    section = _doctrine_section(_system(False))
    assert "不优先" in section, "把「情绪优先」写成「文笔不重要」，这条认知就成了负资产"
    assert "凑数" in section, "缺了这句，四项全打勾比承认判不准容易得多"


def test_the_opposite_wording_is_not_allowed_back():
    """墓碑判据（§E5 的先例）：与这条认知相反的措辞不许回来 —— 旧口径本身就是病灶。"""
    for banned in ("文笔优先", "文学性优先", "质量优先于情绪", "文笔是第一位"):
        for branch in (_system(False), _system(True)):
            assert banned not in branch, f"相反口径回来了：{banned}"


# ═════════════ D2｜判断词表 == 观测词表（本文件的核心）═════════════

def test_the_capability_body_declares_exactly_the_canonical_four():
    """正文那一节里的词表成员必须**恰好**是四个：多一个是词表自己长大了，少一个是被压缩掉了。"""
    found = tuple(ENUM_SHAPE.findall(_doctrine_section(_system(False))))
    assert set(found) == set(CANONICAL), f"正文的词表 ≠ 判据词表：{set(found) ^ set(CANONICAL)}"


def test_the_extraction_prompt_offers_exactly_the_canonical_four():
    """模型被要求交付的取值必须等于判据词表。

    改造前这里是"爽感释放/紧张好奇/意难平/治愈满足/愤怒复仇" —— 与四感**没有一个字相同**，
    于是"agent 怎么判"与"系统怎么量"是两条永不相交的流水线。
    """
    line = _core_emotion_line(build_unified_extraction_prompt("正文若干", "第一章"))

    assert set(ENUM_SHAPE.findall(line)) == set(CANONICAL), \
        f"提示词的取值 ≠ 判据词表：{ENUM_SHAPE.findall(line)}"
    assert not [w for w in STALE if w in line], "旧枚举回来了：判断与观测将再次各说一套"


def test_the_validating_schema_declares_the_same_four():
    """三处产地逐字一致，schema 是最后一道。

    ⚠️ 它**不做**枚举校验（`Optional[str]` + description），所以脏值不会被拒 ——
    模型交付"意难平"时 Pydantic 照收，落盘后曲线分布里就多出一类幽灵情绪。
    唯一的拦法是让声明本身参与对账：词表改了而这里没改，本文件当场红。
    """
    declared = EmotionalEngine.model_fields["core_emotion"].description
    for word in CANONICAL:
        assert word in declared, f"schema 的取值说明缺「{word}」：它与被要求的不是同一套词"
    assert not [w for w in STALE if w in declared], f"旧枚举写进了校验模型：{declared}"


def test_the_json_example_does_not_hint_a_fifth_emotion():
    """提示词末尾那份 JSON 示例才是模型真正照抄的东西。

    说明文字换成四感、示例还留着"紧张好奇"，赢的一定是示例 ——
    本仓登记过的同族形状：**口径写在正文里，行为跟着例子走**（§E5 的"注释不是界面"）。
    """
    prompt = build_unified_extraction_prompt("正文若干", "第一章")
    block = prompt[prompt.index('"emotional_engine"'):]
    sample = re.search(r'"core_emotion":\s*"([^"]*)"', block)
    assert sample, "JSON 示例里没有 core_emotion 这一行"
    assert sample.group(1) in CANONICAL, f"示例给的是「{sample.group(1)}」，模型会照它交付"


# ═════════════════ D3｜这条认知只住一处 ═════════════════

#: 四感被**连成一张表**抄下来的那个形状（指路不算，重抄才算）。
LADDER = "期待感/爽感/危机感/代入感"


def _declares_the_doctrine(text: str) -> bool:
    """这一份有没有把**判据本体**抄下来 —— 而不是只提到它的名字。

    ⚠️ 这条判据的锚在第三刀·第二口**升了一层**（原来认的是「情绪优先」这个字样出现在哪些文件）。
    升级不是因为判据误报了好玩：那之后，料与工具里开始出现**指路**
    （"那张词表只住在那一节，这里不重抄"）—— 而契约 18 要求的正确做法**必然**让字样多出来。
    按旧锚，它会把"引用产地"判成"另开产地"，也就是把这条刀想要的东西判成违规；
    按本仓纪律，此时改的是**尺子的层级**，不是把判据放宽或删掉引用。
    ⇒ 认三个"本体被抄下来"的形状：① `**期待感**（解释…）` 那张表；② 四感连成一串；
      ③「无效内容」那句判据。三选一即算产地。
    """
    if LADDER in text or "无效内容" in text:
        return True
    return set(CANONICAL) <= set(ENUM_SHAPE.findall(text))


def test_the_doctrine_lives_in_exactly_these_places():
    """「情绪优先」这套话的本体只许长在三处：能力正文（判据本体）+ 观测层两份声明（取值域）。

    抄进 `agent_system.json` 就是又开一份手抄副本（§E4 立过禁令）；
    抄进 `refs/*.md` 则会出现"命中才读到的那份"与"常驻那份"两种口径。
    产地集合钉成显式清单：**多一个要解释，少一个是某处被删了**（§E5 的同一条反向判据）。

    与它配套的是 T38：**指路不增加产地，旧词表却会漏在指路之外** —— 那一条扫全仓，
    这一条只数"谁抄了本体"，两条合起来才是"词表只有一个家，而家里不许藏旧词"。
    """
    app = Path(sys.modules["app"].__file__).resolve().parent
    owners = sorted(
        p.relative_to(app).as_posix()
        for p in app.rglob("*")
        if p.is_file() and p.suffix in {".py", ".json", ".md"}
        and _declares_the_doctrine(p.read_text(encoding="utf-8", errors="ignore"))
    )
    assert owners == [
        "prompt_registry/prompts/capabilities/chapter-dialogue.json",
        "services/summary/extraction_models.py",
        "services/summary/unified_extraction_prompts.py",
    ], f"这条认知的产地变了：{owners}"


def test_a_reference_to_the_doctrine_does_not_recopy_the_table():
    """反向配套：允许指路，但指路的一方**不许顺手把四个词抄下来**。

    这条是上一句的镜像 —— 只断"恰好三处"，下一次料里出现"四感：期待感/爽感/…"时
    它会红，但红的是产地清单变了这种**模糊**结论；这里直接说出该改什么。
    """
    app = Path(sys.modules["app"].__file__).resolve().parent
    ref_dir = app / "langgraph_agent" / "data" / "writing_references"
    for p in sorted(ref_dir.glob("*.md")):
        text = p.read_text(encoding="utf-8")
        if "情绪优先" not in text:
            continue
        assert LADDER not in text and "无效内容" not in text, (
            f"{p.name} 一边说「不重抄」一边把表抄了一遍 —— 那就是第二个产地"
        )


# ══════════ D4｜词表与标尺的**射程**：从三处产地扩到整棵 app/（T38/T39）══════════


def _app_dir() -> Path:
    return Path(sys.modules["app"].__file__).resolve().parent


def test_the_stale_enumeration_has_no_live_home_anywhere_in_app():
    """旧词表在 `app/` 整棵树里**零活口** —— 第三刀·第二口补的就是这条射程。

    第一刀的封条只在那三处产地的**局部**扫旧词（那一句、那一段、那一节），于是它在真病灶上
    一直绿：`tools/knowledge/short_story_tool.py` 那张类型表存的就是旧词，而它是
    **每次调用都把值送回模型眼前的活代码**；`refs/writing-workflow.md` 另写了一套五词的
    「核心情绪」清单 —— 而那份料是**被读过**的（实测 1 次）。
    ⇒ 教训与「注册了 ≠ 挂载了」同族，只是换了对象：**换了词表 ≠ 清了词表**。
    只扫「我认为该有词表的地方」，等于假设自己已经找全了产地。

    ⚠️ 抓到自家证词时的处置照旧：`extraction_models.py` 里那句事故说明改成**不点字面**
    （它说"曾有五个旧词"，不复述那五个）。本仓被这一格咬过三次，每次都是**升尺子层级**
    而不是放宽判据 —— 这次是第四次，也一样。
    """
    app = _app_dir()
    hits = []
    for p in sorted(app.rglob("*")):
        if not p.is_file() or p.suffix not in {".py", ".json", ".md"}:
            continue
        found = sorted(set(STALE_SHAPE.findall(p.read_text(encoding="utf-8", errors="ignore"))))
        if found:
            hits.append((p.relative_to(app).as_posix(), found))
    assert hits == [], f"旧词表又有活口了（模型说一套、系统量另一套）：{hits}"


def _story_type_guide() -> dict:
    """从 AST 取 `STORY_TYPE_GUIDE` 的字面值 —— 不扫文件文本，
    好让「这里原先是什么」那句证词留在注释里而不触发判据。"""
    import ast

    src = (_app_dir() / "tools" / "knowledge" / "short_story_tool.py").read_text(encoding="utf-8")
    tree = ast.parse(src)
    for node in tree.body:
        if isinstance(node, ast.Assign) and any(
            isinstance(t, ast.Name) and t.id == "STORY_TYPE_GUIDE" for t in node.targets
        ):
            return ast.literal_eval(node.value)
    raise AssertionError("STORY_TYPE_GUIDE 不在了 —— 那份类型规格被删，这条判据该跟着改")


def test_the_short_story_tool_speaks_the_canonical_four():
    """工具返回值也是词表的一个产地：`write_short_story` 每被调一次，就当着模型的面说出
    「情绪目标」—— 那个值必须落在四感里，否则模型照它对作者说话、系统按另一套词量曲线。

    同一条判据顺手钉**结尾基调不许带分数**（原值「虐≥8 / 爽≥7 / 甜≥6」）：盘上没有任何一把
    能给"结尾该多强"打分的尺，而 `intensity` 记的是 1-10 的**强度**、不带极性 —— 一个数两种读法。
    **数只许住在有观测的那一侧**（§E6 那条「没测到不许说成 0」的同一纪律）。
    """
    guide = _story_type_guide()
    assert set(guide) == {"abuse", "revenge", "suspense", "romance"}, (
        "短篇的四种类型变了：这条判据与能力正文那条分界都要复核"
    )
    for key, spec in guide.items():
        assert spec["emotion_target"] in CANONICAL, (
            f"{key} 的情绪目标又自造词了：{spec['emotion_target']!r} 不在四感里"
        )
        assert not any(w in spec["ending_tone"] for w in STALE), (
            f"{key} 的结尾基调里还留着旧枚举：{spec['ending_tone']!r}"
        )
        assert not re.search(r"\d", spec["ending_tone"]), (
            f"{key} 的结尾基调带回了分数：{spec['ending_tone']!r} —— 那个数没有标尺产地"
        )

    metadata = EmotionalEngine.model_fields["intensity"].metadata
    ge = [getattr(m, "ge", None) for m in metadata if getattr(m, "ge", None) is not None]
    le = [getattr(m, "le", None) for m in metadata if getattr(m, "le", None) is not None]
    assert ge == [1] and le == [10], (
        "强度这把尺变了量纲：料里那句 1-10 与 `analyze_structure` 的 ≥7 都要一起改，别只改一处"
    )
