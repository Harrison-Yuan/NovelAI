"""全模块导入烟测。

这些服务大多没有单测覆盖（要读盘、要跑 LLM），改坏了只能在后端启动那一刻才发现。
一个 import 测试把它们全部拖进来，是成本最低的护栏——尤其是章节身份换线这种
"改一处、三十处引用"的重构。
"""

import ast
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
    "app.services.chapter.change_task",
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


def _code_string_literals(path: Path) -> list:
    """这个文件里**代码级**的字符串常量（跳过 docstring）。

    为什么要跳过 docstring：这些封条守的模块，文件头正是靠复述"那个已经不存在的东西"
    来解释为什么它不存在。用文本 grep 会把自己写的历史说明判成违规 ——
    一条分不清"提到"和"使用"的封条，第一次误报之后就会被人加白名单加到形同虚设。
    """
    try:
        tree = ast.parse(path.read_text(encoding="utf-8"))
    except (SyntaxError, OSError):
        return []
    doc_nodes = {
        # 存字面量节点本身（n.body[0] 是 Expr，常量是它的 .value）：
        # 记错一层就会漏排除，模块自己写的历史说明又被判成违规
        id(n.body[0].value)
        for n in ast.walk(tree)
        if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
        and n.body
        and isinstance(n.body[0], ast.Expr)
        and isinstance(n.body[0].value, ast.Constant)
        and isinstance(n.body[0].value.value, str)
    }
    return [
        node
        for node in ast.walk(tree)
        if isinstance(node, ast.Constant)
        and isinstance(node.value, str)
        and id(node) not in doc_nodes
    ]


def test_attribution_has_exactly_one_reader():
    """归属这个坐标只有一个解释模块：撤回落点这件事不许长出第二套判据。

    `turn_seq` 这个键只许出现在三类地方 —— 写它的（版本管理器、提案存储）与
    唯一读它做判定的（`change_task`）。新增一个读它的模块，意味着"哪一版属于哪轮"
    有了第二种算法；两处算法迟早给出两个答案，而答案不一致的时候没有报错，
    只有退错了稿子还回报成功。这正是本仓一路在根治的那类故障。

    `change_task` 内部现在分两个函数：`attribution_key`（读那一对字段）与
    `attribution_of`（判 OWN/FOREIGN/UNOWNED）。这没有放松本条封条 —— 它要防的是
    **跨模块**的第二套判据。而分两处的理由很实在：`later_turns_touching` 需要的是
    "这条记录上有谁"，不是"是不是我这几次点名的轮"，硬套 `attribution_of` 就得
    先把候选轮号枚举一遍，等于绕道猜。字段仍只被读一次。

    同理，`source="created"` 这个字面量只许定义在版本管理器那张 source 注册表里：
    抄一份到别处、改了一处，代价是本轮新建的章静默地退不掉。
    """
    app_root = Path(__file__).resolve().parents[1] / "app"
    allowed = {
        "novel_services/data/chapter_version_manager.py",  # 写进版本元数据
        "services/chapter/chapter_proposal.py",            # 写进提案文件
        "services/chapter/change_task.py",                 # 唯一的判定者
    }

    readers, sources = [], []
    for p in sorted(app_root.rglob("*.py")):
        rel = str(p.relative_to(app_root))
        for node in _code_string_literals(p):
            if node.value == "turn_seq" and rel not in allowed:
                readers.append(rel)
            if node.value == "created" and rel != "novel_services/data/chapter_version_manager.py":
                sources.append(f"{rel}:{node.lineno}")

    assert not readers, (
        f"又有模块自己解释归属了（落点判据必须只在 change_task 一处）：{readers}"
    )
    assert not sources, f'"created" 这个 source 被抄到注册表之外了：{sources}'


def test_story_state_stays_a_projection_with_no_write_path():
    """账本已经改成 L1 的投影。这条封条防它重新变回一份**可写的存储**。

    删掉的不是几个函数，是"账本自己是一份事实"这个前提：
    - `load_state` / `save_state` / `merge_updates`：读盘、写盘、就地增量合并三件套。
      合并是无条件的 `timeline.append` 加"最后写入者赢"，于是**不幂等、顺序相关** ——
      重跑一次导入把整条时间线记两遍，回退一章把游标倒回去。
    - `STORY_STATE_REL_PATH`：留着它就还会有人往 `.novelai/state/story_state.json` 写，
      然后那半旧的副本会在某次投影读取失败时被当成权威请回来。
    - `auto_update_from_chapter`：它的活现在只剩"刷新 L1"，改名 `refresh_chapter_index`
      是为了不让"update"这个词继续暗示"有一本账要被维护"。
    - `update_story_state` 工具：派生数据的**第二个写入方**。模型手写账本，
      下一次重算就把作者的修改抹掉。这与不变量 N1（派生条目永不写进圣经）是同一条纪律。
    - `notes` 字段：全仓零读零写。

    ⚠️ 复发时最可能的形态不是"把函数加回来"，而是"在回退/删章端点里补一句
    通知账本"。那种代码看起来是在修 bug —— 它其实是在承认投影没做完。
    判据是 `tests/test_story_state_fold.py`：投影必须幂等且顺序无关，
    而"回退一章之后不需要任何动作，账本就与正文一致"是它的核心命题。
    """
    from app.novel_services.data import story_state

    for gone in (
        "load_state", "save_state", "merge_updates",
        "auto_update_from_chapter", "STORY_STATE_REL_PATH",
    ):
        assert not hasattr(story_state, gone), f"账本又长出了写入方/落盘路径：{gone}"

    # 投影入口必须在，且只有一条读路径
    for present in ("compute_state", "get_state", "fold_updates", "updates_from_l1"):
        assert hasattr(story_state, present), f"投影入口缺失：{present}"

    # 那个工具不该再出现在注册表里（它出现 = 派生数据有了第二个写入方）。
    # 注册表要 loader 跑过才有内容，单测里不会自动装填 —— 显式走一遍真实注册路径，
    # 比只断言"模块里没有那个变量"强：后者漏掉"从别处又注册了一份"这种情况。
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry

    assert auto_load_tools() > 0, "工具没装填上，这条断言就成了恒真"
    names = {t.name for t in get_tool_registry().list_tools()}
    assert "update_story_state" not in names, "模型又能手写账本了"
    assert "read_story_state" in names

    # 死字段不许回来
    assert "notes" not in story_state.empty_state()

    # 盘上那份老账本不能再被任何**代码**引用（判据与理由见 `_code_string_literals`）
    app_root = Path(__file__).resolve().parents[1] / "app"
    echoes = [
        f"{p.relative_to(app_root)}:{node.lineno}"
        for p in sorted(app_root.rglob("*.py"))
        for node in _code_string_literals(p)
        if "state/story_state.json" in node.value
    ]
    assert not echoes, f"还有代码指向那份已经不存在的账本文件：{echoes}"
