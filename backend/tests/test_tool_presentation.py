"""呈现层测试：注册表里每个工具都必须被覆盖，且措辞规则不许破。

第 1 条是这张中心表的存在理由 —— 集中表唯一的失效方式是"新工具忘了登记"，
那就把它变成会红的东西，而不是靠人记得。
"""
import sys

sys.path.insert(0, '.')

from app.tools.loader import auto_load_tools
from app.tools.registry import get_tool_registry
from app.tools.presentation import (
    KIND_EDIT, KIND_PLAN, KIND_READ, PRESENTATIONS, Presentation, chapter_from_path, present,
)


def _registered():
    auto_load_tools()
    return {t.name for t in get_tool_registry().list_tools()}


def test_every_registered_tool_has_a_presentation():
    """注册表里的每个工具都在呈现表里 —— 漏登记必须红。"""
    names = _registered()
    missing = sorted(names - set(PRESENTATIONS))
    assert not missing, f"这些工具没有面向作品的说法：{missing}（新增工具请登记呈现句）"


def test_presentation_table_has_no_orphan():
    """反向也要成立：表里不能留着已删工具的句子（否则措辞表在骗人）。"""
    orphans = sorted(set(PRESENTATIONS) - _registered())
    assert not orphans, f"呈现表里有注册表不存在的工具：{orphans}"


def test_chapter_paths_read_as_work_language():
    """工具语言 → 作品语言：念**标题 + 身份号**，不念"第N章"。

    ⚠️ 这条断言以前钉的是「第5章《雨夜》」，而那个 5 是从文件名抠出来的**身份号**。
    `chapter_no` 与作者眼里的"第几章"（`order`）是两套号：编号单调发放、永不复用，
    删过章就一定错开（实测《第九条》：身份号 12/13/14 就是作者的第 1/2/3 章）。
    作者让 agent 改第3章、agent 找对了章，面板却报"读了 第13章《四人份》"。
    这里不换算真序数（呈现层是纯函数，换算要读索引），所以只许说不会说谎的那两件。
    """
    p = present("read_file", {"file_path": "chapters/chapter_00005_雨夜.md"}, None)
    assert p.kind == KIND_READ
    assert p.headline == "读了 《雨夜》（chapter_00005）"
    assert p.locations == ("chapters/chapter_00005_雨夜.md",)

    e = present("edit_file", {"file_path": "chapters/chapter_00012_归途.md"}, None)
    assert e.kind == KIND_EDIT
    assert e.headline == "改了 《归途》（chapter_00012）"
    assert "第12章" not in e.headline, "身份号不许穿序数的衣服"


def test_non_chapter_path_falls_back_loudly_not_wrongly():
    """文件名不合规范时退回原路径：宁土不错 —— 猜一个章号比显示路径糟糕得多。"""
    p = present("read_file", {"file_path": "notes/随手记.md"}, None)
    assert "notes/随手记.md" in p.headline
    assert "第" not in p.headline


def test_chapter_no_without_title_does_not_invent_a_title():
    """只有身份号时念身份号本身。

    这条以前断的是「自检了 第7章 的水位」—— 一个可能是假的序数，读起来却完全正常。
    """
    p = present("deslop_chapter", {"chapter_no": 7}, None)
    assert p.headline == "自检了 chapter_00007 的水位"
    assert "《" not in p.headline
    assert "第" not in p.headline


def test_goal_tools_are_plan_kind():
    """goal 三件套归 next 车道，不能混进"做了什么"的清单。"""
    for name in ("create_goal", "update_goal", "read_goal"):
        assert present(name, {}, None).kind == KIND_PLAN, name


def test_search_reports_hit_count_declared_by_the_tool():
    class _R:
        data = {"matches": [{"file": "a", "line": 1}] * 3, "total": 50}

    p = present("grep", {"pattern": "星纹"}, _R())
    assert p.count == 3 and p.total == 50
    assert "命中 3 处" in p.headline
    # count != total 就是局部呈现：这两个数必须都在，UI 才敢写"3/50"
    assert (p.count < p.total) is True


def test_unregistered_tool_names_itself_instead_of_blanking_out():
    """漏登记时把工具名如实写出来：呈现不能拖垮主流程，也不能留空白让作者猜。"""
    p = present("brand_new_tool", {}, None)
    assert p.headline == "调用了 brand_new_tool"
    assert p.kind == "other"


def test_presentation_never_raises_on_garbage_args():
    """参数缺成什么样都不该抛 —— 它跑在每一帧投影里。"""
    for name in PRESENTATIONS:
        for args in ({}, {"file_path": None}, {"pattern": 123}, {"chapter_no": "x"}):
            got = present(name, args, None)
            assert isinstance(got, Presentation) and got.headline


def test_chapter_from_path_only_matches_the_real_naming():
    assert chapter_from_path("chapters/chapter_00005_雨夜.md") == (5, "雨夜")
    assert chapter_from_path("chapter_00005.md") is None
    assert chapter_from_path(None) is None
    assert chapter_from_path(7) is None


if __name__ == "__main__":
    fns = [v for k, v in sorted(globals().items()) if k.startswith("test_")]
    for fn in fns:
        fn()
        print(f"✅ {fn.__name__}")
    print(f"🎉 呈现层测试全部通过（{len(fns)} 条）")
