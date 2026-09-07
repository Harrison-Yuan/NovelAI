"""全模块导入烟测。

这些服务大多没有单测覆盖（要读盘、要跑 LLM），改坏了只能在后端启动那一刻才发现。
一个 import 测试把它们全部拖进来，是成本最低的护栏——尤其是章节身份换线这种
"改一处、三十处引用"的重构。
"""

import importlib
from pathlib import Path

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


def test_no_dangling_reference_to_zero_reader_modules():
    """这一批不是"改架构时顺手删的"，是**从头到尾没有任何读者**的模块。

    它们各自的死法（逐个 grep 过全仓 importer，文档命中不算）：
    - `artifacts` / `streaming.*` / `utils.api` / `utils.recaptcha` /
      `middlewares.response_formatter` / `novel_services.schemas`：零 importer，
      其中 `utils.api` 与 `app.api.*` 只是名字像，从来没被 import 过。
    - `services.deepseek_service` + `schemas.deepseek` + 根目录的
      `init_deepseek_templates.py`：一条孤岛 —— 脚本往 prompt_templates 表灌模板，
      全仓只有这个 service 会读，而这个 service 没有任何调用方
      （连 start-dev.sh 里那步"启动时灌模板"也一并撤了）。
    - `services.{preview,verification,email,minio,conflict_system}_service`：同上，零 importer。
    - `services.outline`（只有一句"已迁移到 world_bible"的壳）、`services.task`。
    - `utils.{paragraph_formatter,word_counter}`、`core.log_utils`：零 importer；
      `log_utils` 唯一的"引用"是 agent_node 里一句提到它的注释。

    封条的意义不在重复"它们没了"，在于**下一个想用这些名字的人**必须先去翻
    为什么没了：那些能力现在分别住在 tool 返回值、投影、token_tracker 与
    chapter 内核里，再建一份就是第二份事实源。

    ⚠️ 一个真的踩过的坑：删完文件如果**留下空目录**，Python 会把它当
    namespace package 照样 import 成功（`app.streaming` 当场就是这样骗过这条封条的）。
    删包要把目录一起删掉 —— 空目录 git 不记，所以只在这台机器上红，最难查。
    """
    gone = [
        "app.langgraph_agent.artifacts",
        "app.services.preview_manager",
        "app.services.verification_service",
        "app.services.email_service",
        "app.services.minio_service",
        "app.services.conflict_system_service",
        "app.services.deepseek_service",
        "app.schemas.deepseek",
        "app.services.outline",
        "app.services.task",
        "app.services.task.task_manager",
        "app.streaming",
        "app.streaming.websocket_manager",
        "app.streaming.protocols",
        "app.utils.api",
        "app.utils.paragraph_formatter",
        "app.utils.word_counter",
        "app.utils.recaptcha",
        "app.core.log_utils",
        "app.middlewares.response_formatter",
        "app.novel_services.schemas",
        # 结果卡片链：唯一写入方 `materialize()` 零调用 → 两张只读端点永远返回空，
        # 前端零调用，`StorageConfig.get_agent_results_dir` 也随之没了读者。
        "app.langgraph_agent.result_materializer",
        "app.api.endpoints.agent_results",
    ]
    for name in gone:
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(name)

    # 同一条链的落盘定位函数：留着它就还会有人往那个目录写第二份"成果"
    from app.services.summary.storage_config import StorageConfig

    assert not hasattr(StorageConfig, "get_agent_results_dir")


def test_session_back_compat_layer_stays_gone():
    """为"改造前的历史会话"服务的那一层已经整条删除，这条封条防它长回来。

    删的判据不是"看着碍眼"：盘上四条 8 月的会话已按用户要求全部删除，而生产路径
    上 `registry.execute` 保证每条 `tool/call` 都带 `call_id`（缺省自己造一个）。
    于是"事件里没有配对凭据"这件事再也不会发生 —— 那层兼容代码从此零读者。

    留着它的代价不是几十行，是它可以**把错的那条判成已配对**：
    按到达顺序 + 同名猜配，猜对猜错在界面上长得一模一样（§2.4 的机理）。
    所以这里的断言不是"函数在不在"，而是"缺凭据时它必须喊、不许猜"
    （行为侧的化身在 `test_transcript_projection.py::test_a_call_without_credentials_shouts_instead_of_being_guessed`）。
    """
    from app.langgraph_agent.event_log import EventType, SessionEventLog
    from app.langgraph_agent.transcript import Projector, ToolNode

    # 只读常量与写入方：老格式的事件类型整个没了
    assert not hasattr(EventType, "STEP_START")
    assert not hasattr(EventType, "STEP_END")
    assert not hasattr(SessionEventLog, "record_step")
    # 猜配旁路与它的三个零件
    assert not hasattr(Projector, "_adopt_legacy_call")
    assert not hasattr(Projector, "_note_legacy_format")
    assert "legacy_pairing" not in ToolNode.__dataclass_fields__
    # 前端那份镜像也不能再提它（`ToolNode.legacy_pairing` 一删，
    # `transcript.types.ts` 与渲染处留着就是"界面里一个永远为假的标记"）
    fe = Path(__file__).resolve().parents[2] / "frontend-electron/src"
    echoes = [
        str(p.relative_to(fe))
        for p in list(fe.rglob("*.ts")) + list(fe.rglob("*.tsx"))
        if "legacy_pairing" in p.read_text(encoding="utf-8", errors="replace")
        or "legacy_format" in p.read_text(encoding="utf-8", errors="replace")
    ]
    assert not echoes, f"前端还留着旧格式的痕迹：{echoes}"


def test_session_id_has_exactly_one_minter_in_the_frontend():
    """前端不许自己造会话号 —— 号是后端发的，前端只是采纳。

    为什么专门封这条：前端曾写 `session-${Date.now()}`，坏在两处。
    一是 `Date.now()` 只到毫秒，两个窗口同毫秒开新会话会撞进同一个文件，
    两条对话的过程交错成一谈（本仓 N20 那条"可变状态挂错粒度"的又一副样子）；
    二是刚造出来的号在磁盘上还不存在，而 UI 立刻去读它的投影 ⇒ 404。
    """
    src = Path(__file__).resolve().parents[2] / "frontend-electron/src"
    offenders = []
    for f in sorted(src.rglob("*.ts")) + sorted(src.rglob("*.tsx")):
        if "node_modules" in f.parts:
            continue
        text = f.read_text(encoding="utf-8", errors="replace")
        for lineno, line in enumerate(text.splitlines(), 1):
            if line.lstrip().startswith("*") or line.lstrip().startswith("//"):
                continue      # 注释里可以提这件事（正是在讲它不该做）
            if "session-" in line and "Date.now()" in line:
                offenders.append(f"{f.relative_to(src)}:{lineno}: {line.strip()}")
            if "session_id" in line and "Date.now()" in line:
                offenders.append(f"{f.relative_to(src)}:{lineno}: {line.strip()}")
    assert not offenders, (
        "前端又出现了凭空造会话号的地方（号应由 `event_log.new_session_id` 发，"
        "第一帧带回来后走 store 的 adoptSession）：\n" + "\n".join(offenders)
    )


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
