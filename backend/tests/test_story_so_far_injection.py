"""§6.5 T4 读侧接线：把建好的树喂回提示词（翻案 F2「树建了没人读」）。

验收判据是原话："一轮续写的提示词可证明含全书骨架 + 近期弧线 + 本章角色
当前状态"——测试断言，不靠肉眼。分组：

· S1–S4：story_so_far_section 往返（真构建器写盘 ⇒ 真读端取出）——
  写形与读形必须咬合，这是 F2 的另一半。含短书去重、预算截断、
  顶层歧义（构建中断留多单元时取覆盖到最后章的那个）、无树静默。
· C1–C2：character_state_section 的选择逻辑——交集筛选（含别名命中）与
  last_seen 降序兜底 + 上限 8（绝不按名字序，那会让退场角色常驻）。
· D1：六段经 _build_dynamic_context 同轮出现，且锚点仍只出现一次
  （test_dynamic_context.py 的不变量在新段落列表下继续成立）。
· G1：detect_gaps 大纲检查改读真实位置（§八.1 恒定误报的修复钉住）。
"""
import asyncio
import json
import sys

sys.path.insert(0, '.')

from app.langgraph_agent.nodes.agent_node import _build_dynamic_context
from app.langgraph_agent.tracking_state import TrackingStateService
from app.novel_services.data import story_state
from app.prompt_registry.providers.builtin import (
    STORY_SO_FAR_TOP_CHARS,
    character_state_section,
    story_so_far_section,
)
from app.services.chapter.chapter_identity import format_id
from app.services.chapter.chapter_manifest import ChapterManifest
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.ln_recursive_builder import LnRecursiveBuilder
from app.services.summary.storage_config import StorageConfig


# ==================== 小工具 ====================


def _patch_project(monkeypatch, project_path):
    from app.services.project.project_context import project_context

    monkeypatch.setattr(project_context, "get_project_path", lambda: project_path)


def _make_chapter(project, chapter_no, title=None):
    ChapterManifest(project).register(chapter_no)
    cid = format_id(chapter_no)
    title = title or f"第{chapter_no}章"
    (project / "chapters").mkdir(parents=True, exist_ok=True)
    (project / "chapters" / f"{cid}_{title}.md").write_text(
        f"# {title}\n\n正文。\n", encoding="utf-8"
    )
    return cid


def _make_l1(chapter_no, persons=(), detailed_summary=None):
    cid = format_id(chapter_no)
    return {
        "unit_id": cid,
        "layer": "L1",
        "metadata": {"chapter_id": cid, "text_hash": f"h{chapter_no}"},
        "tree_data": {"detailed_summary": detailed_summary or f"第{chapter_no}章梗概"},
        "graph_data": {
            "nodes": [
                {"label": "Person", "id": f"p:{name}", "properties": {"name": name}}
                for name in persons
            ],
            "edges": [],
        },
    }


def _write_chapters_and_l1(project, chapter_nos, persons_by_chapter=None):
    persons_by_chapter = persons_by_chapter or {}
    l1_list = []
    store = L1IndexStore(project)
    for no in chapter_nos:
        _make_chapter(project, no)
        l1 = _make_l1(no, persons=persons_by_chapter.get(no, ()))
        store.save_l1(l1)
        l1_list.append(l1)
    return l1_list


def _build_tree(project, l1_list):
    """真构建器 + 桩提取：产物里带可读的区间标记，读端断言才不依赖哈希 id"""

    builder = LnRecursiveBuilder(project)

    async def fake_extract(source_units, source_layer, spec):
        return {
            "unit_id": spec.unit_id,
            "layer": spec.layer,
            "tree_data": {
                "summary": {"plot_flow": f"FLOW-{spec.first_chapter}-{spec.last_chapter}"}
            },
        }

    builder._extract_single_unit = fake_extract
    asyncio.run(builder.build_all_layers(l1_list))


def _write_ln_unit(project, layer, unit_id, last_chapter, plot_flow):
    """绕过构建器直接落一个形状真实的 Ln 单元（预算/顶层歧义用例要精确控制内容）"""
    ln_dir = StorageConfig.get_ln_index_dir(project) / layer
    ln_dir.mkdir(parents=True, exist_ok=True)
    (ln_dir / f"{unit_id}.json").write_text(
        json.dumps(
            {
                "unit_id": unit_id,
                "layer": layer,
                "metadata": {"first_chapter": 1, "last_chapter": last_chapter},
                "tree_data": {"summary": {"plot_flow": plot_flow}},
            },
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )


# ==================== S：story_so_far 往返 ====================


def test_roundtrip_builder_tree_flows_into_section(monkeypatch, tmp_path):
    """真构建器写的树，读端必须原样取出——写形/读形咬合是 F2 的另一半。

    12 章 → L2×2 + L3×1：顶层骨架 + 两条弧都该出现在段里（桩产物带 FLOW 标记）。
    """
    l1_list = _write_chapters_and_l1(tmp_path, range(1, 13))
    _build_tree(tmp_path, l1_list)
    _patch_project(monkeypatch, tmp_path)

    text = story_so_far_section({})
    assert "## 全书骨架（分层摘要·顶层）" in text
    assert "FLOW-1-12" in text, "顶层 L3 的摘要内容没进段"
    assert "## 最近剧情线（弧级摘要）" in text
    assert "FLOW-1-10" in text and "FLOW-11-12" in text


def test_short_book_top_is_l2_and_not_repeated(monkeypatch, tmp_path):
    """5 章只有 1 个 L2，它既是顶层又是"最近的弧"——只许出现一次，且不另起弧标题。"""
    l1_list = _write_chapters_and_l1(tmp_path, range(1, 6))
    _build_tree(tmp_path, l1_list)
    _patch_project(monkeypatch, tmp_path)

    text = story_so_far_section({})
    assert "FLOW-1-5" in text
    assert text.count("FLOW-1-5") == 1, "短书顶层可能就是 L2，别重复给"
    assert "## 最近剧情线" not in text


def test_recent_arcs_take_last_two_by_chapter(monkeypatch, tmp_path):
    """21 章 = L2×3：只给按 last_chapter 最新的 2 条弧，最早那条不许挤占预算。"""
    l1_list = _write_chapters_and_l1(tmp_path, range(1, 22))
    _build_tree(tmp_path, l1_list)
    _patch_project(monkeypatch, tmp_path)

    text = story_so_far_section({})
    assert "FLOW-11-20" in text and "FLOW-21-21" in text
    assert "FLOW-1-10" not in text, "弧级只取最新 2 个"
    assert "FLOW-1-21" in text, "顶层骨架照常在场"


def test_digest_budget_truncates(monkeypatch, tmp_path):
    """预算是硬上限：5000 字的摘要进不了上下文，截到 STORY_SO_FAR_TOP_CHARS。"""
    _write_ln_unit(
        tmp_path, "L3", "L3_aaaaaaaa", 50,
        "甲" * (STORY_SO_FAR_TOP_CHARS + 3000) + "ENDMARK",
    )
    _patch_project(monkeypatch, tmp_path)

    text = story_so_far_section({})
    assert "甲" in text and "ENDMARK" not in text, "超长正文必须被预算截住"
    assert len(text) < STORY_SO_FAR_TOP_CHARS + 200


def test_top_unit_among_several_picks_furthest_cover(monkeypatch, tmp_path):
    """构建中断可能让顶层留了多个单元：取覆盖到最后章的那个——
    last_chapter 是不可变编号，"最靠后"与"最新"同义。"""
    _write_ln_unit(tmp_path, "L3", "L3_11111111", 10, "T-OLD")
    _write_ln_unit(tmp_path, "L3", "L3_22222222", 30, "T-NEW")
    _patch_project(monkeypatch, tmp_path)

    text = story_so_far_section({})
    assert "T-NEW" in text and "T-OLD" not in text


def test_silent_when_tree_absent(monkeypatch, tmp_path):
    """没树就整段静默：告知缺口是 T5 闸门的职责，本段"没骨架不假装"。"""
    _make_chapter(tmp_path, 1)
    _patch_project(monkeypatch, tmp_path)
    assert story_so_far_section({}) == ""


# ==================== C：character_state 选择 ====================


def _ledger(*rows):
    return {
        "characters": [
            {"name": name, "current_status": status,
             "last_seen_chapter": seen, "aliases": aliases}
            for name, status, seen, aliases in rows
        ]
    }


def test_intersection_with_alias_match_excludes_retired(monkeypatch, tmp_path):
    """「相关」= 最近 2 章 L1 的 Person ∩ 账本（名字或别名命中）；
    早已退场的角色不许常驻在每一轮上下文里。"""
    _write_chapters_and_l1(tmp_path, range(1, 4), persons_by_chapter={3: ("老六",)})
    _patch_project(monkeypatch, tmp_path)
    monkeypatch.setattr(story_state, "get_state", lambda p: _ledger(
        ("赵六", "手握令牌", 3, ["老六"]),
        ("张三", "已退场", 1, []),
    ))

    text = character_state_section({})
    assert "## 角色当前状态" in text
    assert "赵六" in text and "老六" in text and "手握令牌" in text, "别名命中要能认出人"
    assert "张三" not in text, "最近 2 章没出场又不曾命中的角色不许注入"
    assert "read_story_state" in text, "尾行提示完整账本走工具"


def test_fallback_orders_by_recency_and_caps_at_eight(monkeypatch, tmp_path):
    """交集为空（未索引的新书）⇒ 退回 last_seen 降序取 8：
    按名字序取前 8 会把退场角色常驻——这条就是被它咬过的形状。"""
    _write_chapters_and_l1(tmp_path, range(1, 4))  # 有章、有 L1，但 L1 里没有 Person
    _patch_project(monkeypatch, tmp_path)
    rows = [(f"角色{n:02d}", f"状态{n}", n, []) for n in range(1, 11)]
    monkeypatch.setattr(story_state, "get_state", lambda p: _ledger(*rows))

    text = character_state_section({})
    lines = [l for l in text.split("\n") if "〔第" in l]
    assert len(lines) == 8, "上限 8，多一个都不许占预算"
    assert lines[0].startswith("- 角色10"), "兜底必须最近出场的排最前"
    assert "角色01" not in text and "角色02" not in text


# ==================== D：六段同轮注入 ====================


def test_dynamic_context_carries_skeleton_arcs_characters_outline(monkeypatch, tmp_path):
    """T4 的验收判据原话：一轮续写的提示词可证明含
    "全书骨架 + 近期弧线 + 本章角色当前状态"（外加大纲与 L1 近因摘要）。

    同时钉住既有不变量：锚点"用户当前打开的章节"仍只出现一次——
    新段落不许把它挤成两份。
    """
    l1_list = _write_chapters_and_l1(
        tmp_path, range(1, 13), persons_by_chapter={11: ("主角",), 12: ("主角",)}
    )
    _build_tree(tmp_path, l1_list)
    outline = tmp_path / ".novelai" / "world_bible"
    outline.mkdir(parents=True, exist_ok=True)
    (outline / "outline.json").write_text(
        json.dumps({"volumes": [{
            "title": "第一卷",
            "arcs": [{"title": "入场", "plot_points": [
                {"title": "相遇", "description": "主角入场", "chapter_range": "1-12"}]}],
        }]}, ensure_ascii=False),
        encoding="utf-8",
    )
    _patch_project(monkeypatch, tmp_path)
    monkeypatch.setattr(story_state, "get_state", lambda p: _ledger(
        ("主角", "受伤未愈", 12, []),
        ("张三", "已退场", 1, []),
    ))

    text = _build_dynamic_context(
        {"core": {"novel_context": {"current_chapter": format_id(12)}}}
    )
    for marker in (
        "## 全书骨架（分层摘要·顶层）",
        "## 最近剧情线（弧级摘要）",
        "## 最近剧情（基于 L1 索引）",
        "## 角色当前状态",
        "## 创作大纲",
    ):
        assert marker in text, f"动态上下文缺段：{marker}"
    assert "FLOW-1-12" in text and "主角" in text and "受伤未愈" in text
    assert "张三" not in text
    assert text.count("用户当前打开的章节") == 1


# ==================== G：detect_gaps 大纲误报（§八.1） ====================


def test_detect_gaps_reads_real_outline_source(monkeypatch, tmp_path):
    """大纲的真实产地是 world_bible/outline.json 的 volumes。
    旧实现查 .novelai/outline/ 目录（零写入方）⇒ 有正文就恒定误报。"""
    _make_chapter(tmp_path, 1)
    _make_chapter(tmp_path, 2)
    svc = TrackingStateService(tmp_path)
    wb_dir = tmp_path / ".novelai" / "world_bible"
    wb_dir.mkdir(parents=True, exist_ok=True)
    outline_file = wb_dir / "outline.json"

    outline_file.write_text(
        json.dumps({"volumes": [{"title": "第一卷", "arcs": []}]}, ensure_ascii=False),
        encoding="utf-8",
    )
    assert "缺少大纲" not in svc.detect_gaps(), "有真实大纲还警告=假警报，每轮都在教模型怀疑作者"

    outline_file.write_text(json.dumps({"volumes": []}), encoding="utf-8")
    assert "缺少大纲" in svc.detect_gaps(), "文件在但 volumes 为空=确实没大纲，警告依旧成立"

    outline_file.write_text("{坏文件", encoding="utf-8")
    assert "缺少大纲" in svc.detect_gaps(), "读不出按没大纲处理，宁多勿漏"
