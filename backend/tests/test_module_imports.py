"""全模块导入烟测。

这些服务大多没有单测覆盖（要读盘、要跑 LLM），改坏了只能在后端启动那一刻才发现。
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
    "app.novel_services.query.chapter_search",
    "app.services.search.search_common",
    "app.services.search.search_result_grader",
    "app.services.summary.l1_index_store",
    "app.services.summary.l1_coverage",
    "app.services.summary.info_compressor",
    "app.services.summary.ln_recursive_builder",
    "app.services.summary.unified_index_extractor",
    "app.services.summary.storage_config",
    "app.services.graph.projection",
    "app.services.world_bible.candidates",
    "app.services.character_state_service",
    "app.services.project.project_manager",
    "app.services.project.project_context",
    "app.tools.knowledge.search_tools",
    "app.tools.knowledge.l1_tools",
    "app.tools.knowledge.deslop_tool",
    "app.tools.knowledge.reverse_import_tool",
    "app.tools.atomic.story_state_tools",
    "app.tools.atomic.file_tools",
    "app.api.endpoints.graph_relationships",
    "app.api.endpoints.characters_new",
    "app.api.endpoints.project",
    "app.api.endpoints.global_index",
    "app.api.endpoints.bible_candidates",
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


def test_no_dangling_reference_to_retired_channels():
    """已退役的通道，不许被重新接回来（除非先证明它写得进、读得出）。

    检索侧三条静默失效的通道：
    - 整章 faiss 向量索引：唯一写入方法零调用方，索引永远是空的
    - BM25 关键词检索：零 importer，落盘还写成进程相对路径
    - L1 实体向量库：有写入方，但喂的形态与索引器读的键不匹配，added 恒为 0
    写入侧两条：L1 提取完直接 append 进用户设定库，与"候选 → 采纳"并行双线。
    """
    gone = [
        "app.services.search.faiss_local_search",
        "app.services.search.bm25_search",
        "app.services.search.l1_entity_vector_store",
        "app.services.search.embedding_service",
        "app.services.search.openai_embedding_service",
        "app.novel_services.data.vector_reader",
        "app.novel_services.query.semantic_search",
        "app.tools.knowledge.entity_search_tool",
        "app.tools.atomic.search_tool",
        # 图谱：以前另存一份 Kuzu 图库，与 L1 之间没有对账 —— 一句写错的
        # CREATE TABLE 让整条写入链停摆，读端照常返回"成功 + 空图"。
        # 现在图谱是 L1 的只读投影（app/services/graph/projection.py）。
        "app.services.knowledge_graph",
        "app.services.knowledge_graph.kuzu_client",
        "app.services.knowledge_graph.kuzu_utils",
        "app.services.knowledge_graph.gardener_agent",
        "app.services.knowledge_graph.gardener_scheduler",
        # 绕过用户直接往世界圣经 append 的自动写入线：圣经是用户资产，
        # 派生数据只能走"候选 → 采纳"（app/services/world_bible/candidates.py）
        "app.services.worldbuilding.aggregator",
        "app.services.worldbuilding.llm_integrator",
        # "角色出现在哪些章节"的第二个事实源：现在只认条目的 origin_chapters
        "app.services.character_mention_detector",
        # 设定面板的 MD 视图：圣经 concepts 的第二处存储，且零读者
        # （category_order 白名单还跟 L1 实际分类对不上，多数设定会被静默丢掉）
        "app.services.worldbuilding.md_generator",
        "app.novel_services.data.worldbuilding_reader",
        # 手填角色关系的第二套存储（SQL 表）：图谱读不到它、圣经写不进它，
        # 两条线各自空转。现在只认角色条目上的 Character.relationships
        "app.api.endpoints.character_relationships",
        "app.schemas.character_relationship",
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
