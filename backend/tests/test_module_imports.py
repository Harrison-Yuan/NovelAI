"""全模块导入烟测。

这些服务大多没有单测覆盖（要起 Kuzu、要读盘），改坏了只能在后端启动那一刻才发现。
一个 import 测试把它们全部拖进来，是成本最低的护栏——尤其是章节身份换线这种
"改一处、三十处引用"的重构。
"""

import importlib

import pytest

# 章节内核 + 所有直接或间接消费章节身份的模块
MODULES = [
    "app.services.chapter.chapter_identity",
    "app.services.chapter.chapter_manifest",
    "app.services.chapter.chapter_index",
    "app.services.chapter.chapter_text",
    "app.services.chapter.chapter_store",
    "app.services.chapter.chapter_migrate",
    "app.novel_services.chapter_utils",
    "app.novel_services.data.story_state",
    "app.novel_services.data.l1_reader",
    "app.novel_services.data.vector_reader",
    "app.novel_services.query.semantic_search",
    "app.services.search.search_common",
    "app.services.search.search_result_grader",
    "app.services.search.l1_entity_vector_store",
    "app.services.summary.l1_index_store",
    "app.services.summary.l1_coverage",
    "app.services.summary.info_compressor",
    "app.services.summary.ln_recursive_builder",
    "app.services.summary.unified_index_extractor",
    "app.services.summary.storage_config",
    "app.services.knowledge_graph.kuzu_client",
    "app.services.worldbuilding.aggregator",
    "app.services.character_state_service",
    "app.services.project.project_manager",
    "app.services.project.project_context",
    "app.tools.knowledge.entity_search_tool",
    "app.tools.knowledge.search_tools",
    "app.tools.knowledge.l1_tools",
    "app.tools.knowledge.deslop_tool",
    "app.tools.knowledge.reverse_import_tool",
    "app.tools.atomic.story_state_tools",
    "app.tools.atomic.file_tools",
    "app.api.endpoints.graph_relationships",
    "app.api.endpoints.project",
    "app.api.endpoints.global_index",
    "app.langgraph_agent.tool_runner",
    "app.prompt_registry.providers.builtin",
]


@pytest.mark.parametrize("module_name", MODULES)
def test_module_imports(module_name: str):
    importlib.import_module(module_name)


def test_no_dangling_reference_to_deleted_chapter_registry():
    """换线时删掉的模块/函数，不许再有 import 残留（残留 = 运行到才炸）"""
    gone = [
        "app.services.chapter.chapter_registry",
        "app.services.chapter._builder",
        "app.services.chapter._sync",
        "app.services.chapter._validator",
        "app.novel_services.data.chapter_reader",
        "app.novel_services.data.chapter_writer",
        "app.novel_services.query.chapter_query",
        "app.novel_services.query.chapter_management",
        "app.novel_services.query.graph_query",
        "app.novel_services.data.graph_reader",
    ]
    for name in gone:
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(name)


def test_chapter_utils_exposes_no_write_api():
    """读门面里不许出现"维护事实"的函数——那是 ChapterRegistry 病灶的复发点"""
    from app.novel_services import chapter_utils

    public = {n for n in dir(chapter_utils) if not n.startswith("_")}
    write_verbs = ("register", "add_", "update_", "save_", "create_", "delete_", "set_", "sync_")
    offenders = {
        n for n in public
        if n.startswith(write_verbs) and n not in set(chapter_utils.__all__)
    }
    assert not offenders
    forbidden = {"register_chapter", "update_chapter", "add_chapter", "sync_single_chapter",
                 "reorder_chapters", "rebuild_registry"}
    assert not (public & forbidden)
