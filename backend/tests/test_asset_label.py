"""格名统一（2026-10-30 作者定名：「前端角色和后端角色应该统一，不要有歧义」）的复发防护。

改造前的现场（全部实测，不是我读码推演）：同一个 `characters` 那一格——

· 后端唯一产地 `assets.py::ASSET_LABELS` 写「人物」（409 文案、改动卡、常驻段都说它）；
· 前端 `CharacterPanel.tsx` 叫「**角色**管理面板」、候选区 `KIND_LABEL.characters = '角色'`；
· `schemas/work.py::StepCharacterConfig` **文档串写「人物塑造配置」，它自己的字段说明写「角色列表」**
  —— 同一个类里两个词；
· 起名器 `QuickNameDialog.config.ts` 那条 `id: 'character'` 的 `name` 又写「人物」。

⇒ 本文件钉三件事：① 模型可见面里紧挨着 `characters` 的那个中文词必须等于产地；
② 产地仍然只有一处；③ **作者的引语一个字不许改**（统一格名时最容易顺手改掉）。

⚠️ 原来还有第 ④ 条：权益功能名「人物关系图谱」不许被这次统一扫掉。
2026-11 图谱界面连端点一起删除之后，那个权益项也撤了（`FEATURE_PLAN` 里不再有它），
所以那条判据的靶子没了 —— 跟着撤，而不是改成一句恒真的断言。
"""
import re
from pathlib import Path

import pytest

from app.services.world_bible.assets import ASSET_LABELS

APP = Path(__file__).resolve().parents[1] / "app"
FRONTEND = Path(__file__).resolve().parents[2] / "frontend-electron" / "src"
LABEL = ASSET_LABELS["characters"]

# 模型可见面：能力正文 + 工具描述（这两族是逐请求递到模型眼前的）
VISIBLE = sorted((APP / "prompt_registry" / "prompts").rglob("*.json")) + sorted(
    (APP / "tools").rglob("*.py")
)

# 紧挨着 `characters` 的那个双字中文词，且必须是**枚举里的一项**（名字与模块名之间是空格）：
# `角色 characters`、`角色 .novelai/world_bible/characters.json`。
# ⚠️ 第一版这里放开了 0-3 个任意分隔符，于是 `身份字段（characters/conflicts 用 name…`
# 被误伤成"把 characters 叫成字段"—— 那不是格名枚举，是行文。**分隔符只认空格**，
# 括号属于"名字的前置"而不是"名字与模块名之间"，所以它天然落在判据外面。
ADJACENT = re.compile(r"([一-鿿]{2})[ \u3000]+(?:\.novelai/world_bible/)?characters\b")


def adjacent_words(text: str) -> list[str]:
    return ADJACENT.findall(text)


def test_the_model_facing_surfaces_name_this_partition_the_producer_word():
    """产地改了名，模型可见面那份手抄必须跟着 —— 否则模型眼前就是两个词指同一格。"""
    assert VISIBLE, "扫不到任何模型可见文件 —— 这条封条就成了恒真的"
    assert LABEL == "角色", f"产地现在该是「角色」，实测 {LABEL!r}"
    strays = {}
    for path in VISIBLE:
        hits = [w for w in adjacent_words(path.read_text(encoding="utf-8")) if w != LABEL]
        if hits:
            strays[path.relative_to(APP).as_posix()] = sorted(set(hits))
    assert not strays, f"这些地方把 characters 那一格叫成了别的词：{strays}"

    # ⚠️ 尺子自己要有正例：把旧措辞喂给同一个判据，它必须抓得到（否则上面那三条断言是恒真的）
    assert adjacent_words("在作者资产（人物 characters / 矛盾 conflicts）上写") == ["人物"]
    assert adjacent_words("角色 .novelai/world_bible/characters.json") == ["角色"]
    # 不误伤：`main_characters` 前面是 ASCII（不该算），"人物视角"没挨着 characters（也不该算），
    # 而 `身份字段（characters/conflicts 用 name…` 是行文里的括号，不是格名枚举 —— 第一版就是被它误伤的
    assert adjacent_words("main_characters: 主要角色列表") == []
    assert adjacent_words("把开篇两段改成人物视角带出") == []
    assert adjacent_words("身份字段（characters/conflicts 用 name") == []


def test_the_producer_of_the_partition_name_is_still_one_place():
    """名字只有一个产地（契约 40 那一族的又一格）：全 `app/` 里 `"characters": "<格名>"`
    这个字面只许出现在 `assets.py`。别处抄一份，改一处就漂一处。"""
    pattern = re.compile(r'"characters"\s*:\s*"[^"]+"')
    found = [
        p.relative_to(APP).as_posix()
        for p in sorted(APP.rglob("*.py"))
        if pattern.search(p.read_text(encoding="utf-8"))
    ]
    assert found == ["services/world_bible/assets.py"], f"格名出现了第二个产地：{found}"
    # 正例：抄一份进来必须被点到名
    fake = 'LABELS = {"characters": "角色"}'
    assert pattern.search(fake)


def test_the_quoted_author_words_stay_verbatim():
    """统一格名**不等于**改引语。`readiness.py` 里那句是作者的原话（地基四格的由来），
    把它顺手改成"角色"就是伪造证据 —— 而这条最容易在一次措辞重构里被蹭掉。"""
    text = (APP / "services" / "world_bible" / "readiness.py").read_text(encoding="utf-8")
    assert "设定，人物，矛盾，三者是相互依赖并行设计" in text, "作者的引语被改写了"
    assert "根据设定，人物，矛盾，设计大纲" in text, "作者的引语被改写了（第二句）"
    # 正例：这段引语确实含"人物"，所以上面两条不是恒真 —— 抽掉引语就红
    assert "人物" not in "设定，角色，矛盾，三者是相互依赖并行设计"


def test_the_entitlement_feature_name_is_not_swept_in():
    """「人物关系图谱」这条权益项撤了，撤的理由必须留在能查到的地方。

    2026-11 删掉图谱界面与两个读端点之后，`FEATURE_PLAN` 里那一项没有 HTTP 挂点，
    而 `test_entitlement_gate.py` 要求每一项能力都有一条"关档位即不可用"的链可走。
    ⇒ 撤项，而不是留一条无人执行的承诺。这条判据钉"它真的撤干净了"：
    名字不许回来（回来就意味着又有一条对外承诺没有执行方）。
    """
    from app.core.entitlements import FEATURE_PLAN

    assert "人物关系图谱" not in FEATURE_PLAN, (
        "图谱已删除，这个权益项却回来了：它会变成一条没有执行方的对外承诺"
    )


def test_the_frontend_uses_the_same_word_for_the_same_partition():
    """跨端对账：后端产地说什么，前端候选区与起名器那一格就说同一个词。
    文件读不到就红（**不许用 skip 把"看不见"造成"通过"** —— 契约 37 那句"读不到被测对象的尺子恒真"）。"""
    candidates = FRONTEND / "components" / "bible" / "BibleCandidates.tsx"
    quick = FRONTEND / "components" / "dialogs" / "QuickNameDialog.config.ts"
    for path in (candidates, quick):
        if not path.exists():
            pytest.fail(f"跨端对账读不到 {path} —— 这条判据此时没有资格说自己通过")
    body = candidates.read_text(encoding="utf-8")
    assert re.search(r"characters:\s*'角色'", body), "候选区那一格仍写着别的词"
    name = quick.read_text(encoding="utf-8")
    assert re.search(r"id:\s*'character',\s*\n\s*name:\s*'角色'", name), "起名器那一格仍写着别的词"
