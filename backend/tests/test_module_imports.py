"""全模块导入烟测。

这些服务大多没有单测覆盖（要读盘、要跑 LLM），改坏了只能在后端启动那一刻才发现。
一个 import 测试把它们全部拖进来，是成本最低的护栏——尤其是章节身份换线这种
"改一处、三十处引用"的重构。
"""

import ast
import importlib
import re
from pathlib import Path, PurePath, PurePosixPath, PureWindowsPath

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
    "app.tools.atomic.relationship_tools",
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
        # 关系图谱界面（2026-11-24 下线）：它读的是那份图库，而图库本身已因
        # "写端一句 CREATE TABLE 就让整条链停摆"被删（N14）。关系现在由 agent 的
        # `read_relationships` 工具按需查，常驻段只留一行指路。
        "app.api.endpoints.graph_relationships",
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
        p.relative_to(fe).as_posix()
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

    ⚠️ 名单里最后那个 `services/world_bible/models.py` 是**另一把坐标**（v1.28）：
    `ProposedEdit.turn_seq` 说的是"这条待采纳的设定改法是哪一轮提的"，它由那一格自己写、
    自己随回执读出，**从不参与**"哪一版正文属于哪一轮"那件判定。它出现在这里不是因为
    放松了本条封条，而是因为字符串比对分不出这两把坐标 —— 所以以后**谁要在正文撤回的
    落点算法里读它，这条封条必须重新确认**，不是把名单再扩一格就过去。
    """
    app_root = Path(__file__).resolve().parents[1] / "app"
    allowed = {
        "novel_services/data/chapter_version_manager.py",  # 写进版本元数据
        "services/chapter/chapter_proposal.py",            # 写进提案文件
        "services/chapter/change_task.py",                 # 唯一的判定者
        "services/world_bible/models.py",                  # 设定改法自带的那把坐标（见上）
    }

    readers, sources = [], []
    for p in sorted(app_root.rglob("*.py")):
        rel = p.relative_to(app_root).as_posix()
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


# ===================== 死 schema：读者早删了，被读的对象还住在 metadata =====================

#: 这 15 张表今天没有任何 `app/` 代码读写。归因必须做到符号级 ——
#: `Character` / `Conflict` / `Outline` / `Volume` / `CharacterCategory` / `CharacterRelationship`
#: 这些名字在 app/ 里的命中**全部落在 `app.services.world_bible.models` 的同名 Pydantic 模型上**，
#: 按文本 grep 数引用会把死的判成活、把活的删成死的（我第一版就是这么数的，报出来的"引用方"
#: 有一半其实读的是 json 那一套）。
#: 它们的读者是在 `973f5120e`（2026-08-29 清死端点）与 `017147b91`（2026-09-07 零读者清理，删 48 个文件）
#: 那两批里一个个没的，而**那两次清理都没碰 `backend/app/models`**（现跑对照：`git show --stat <sha> --
#: backend/app/models` 输出 0 行，同命令去掉路径过滤时分别有 26 / 35 个文件）⇒ 删读者删不到被读的对象，
#: 于是 `setup_db()` 每启动一次就靠 metadata 把这 15 张表再建一遍。
DEAD_TABLES = [
    "character_relationships",
    "conflict_moments",
    "conflict_relationships",
    "conflicts",
    "deepseek_calls",
    "deepseek_sessions",
    "materials",
    "plot_conflict_associations",
    "plot_events",
    "plots",
    "prompt_templates",
    "setting_categories",
    "settings",
    "task_lists",
    "work_conflict_systems",
]
#: 类名比表名多一个 `CallType`：它只被 `PromptTemplate` / `DeepSeekSession` / `DeepSeekCall` 用，
#: 那三张表死了它就是死的（`ActionType` / `ResourceType` 不同 —— 它们被审计中间件真在用，别一起删）。
DEAD_ORM_CLASSES = [
    "CallType",
    "CharacterRelationship",
    "Conflict",
    "ConflictMoment",
    "ConflictRelationship",
    "DeepSeekCall",
    "DeepSeekSession",
    "Material",
    "Plot",
    "PlotConflictAssociation",
    "PlotEvent",
    "PromptTemplate",
    "Setting",
    "SettingCategory",
    "TaskList",
    "WorkConflictSystem",
]
#: 留下的 20 张：账号与鉴权 5 张、作品绑定 1 张、支付 2 张、审计 1 张、圈子 3 张，
#: 那 8 张是"僵尸"不是"垃圾"：被保留侧的 FK / relationship 牵着（works / volumes / chapters /
#: chapter_characters / characters / character_categories / outlines / work_worldbuilding）。
#: `outlines` 的最后一个写入方（越风模板导入端点）已随大纲模板改造下线，这张表今天没有活写入；
#: 但它仍挂在 work 关系链上，删表要走一次迁移 —— 这一刀不碰。
KEPT_TABLES = [
    "audit_logs",
    "chapter_characters",
    "chapters",
    "character_categories",
    "characters",
    "community_comments",
    "community_post_likes",
    "community_posts",
    "device_auth_sessions",
    "outlines",
    "payments",
    "refresh_tokens",
    "subscriptions",
    "user_local_projects",
    "user_oauth_bindings",
    "users",
    "volumes",
    "wechat_login_sessions",
    "work_worldbuilding",
    "works",
]


def test_the_two_lists_cover_exactly_the_tables_this_repo_declared():
    """清单不许漏项 —— 这条是给上面那两条封条当**正例**的。

    漏写一张死表的后果不是"少删了一张"（它已经在 metadata 里没了，另一条判据照样绿），
    而是**以后有人把它当活表加回来时，没有一条尺子正看着它**。所以这里钉一个完全不依赖
    metadata 的对账：本仓在动手之前一共声明 35 张表（现跑 `len(Base.metadata.tables)` 当时 = 35），
    这一刀把它们分成"留下 20 / 删掉 15"两份，两份必须不相交、并起来必须正好 35。
    少写一项 ⇒ 并集 34 ⇒ 当场红。
    """
    dead, kept = set(DEAD_TABLES), set(KEPT_TABLES)
    assert len(DEAD_TABLES) == len(dead) == 15, "死表清单有重复或数目不对"
    assert len(KEPT_TABLES) == len(kept) == 20, "保留表清单有重复或数目不对"
    assert not (dead & kept), f"同一张表既算死又算留：{sorted(dead & kept)}"
    assert len(dead | kept) == 35, f"两份清单并起来是 {len(dead | kept)} 张，不等于本仓声明过的 35 张"
    # 类清单与表清单的差只有那一个枚举（CallType 只服务死表，ActionType/ResourceType 是活的）
    assert len(DEAD_ORM_CLASSES) == 16


def test_dead_sql_content_tables_are_gone_from_the_metadata():
    """`create_all` 建什么表只由 metadata 决定，所以封条要钉 metadata，不是钉源码文本。

    那句等值断言是这条判据的**正例**：光断言"15 张死表不在"，在 `import app.models` 整个失败
    或被跳过时也会绿（空集合跟谁都不相交）—— 上一口 m-g13 就是这个形状，一次空转的封条
    比没有封条更糟，因为它让人以为这条防线验过。
    """
    from app.models import Base

    live = set(Base.metadata.tables)
    assert not (live & set(DEAD_TABLES)), f"死表又回来了：{sorted(live & set(DEAD_TABLES))}"
    assert live == set(KEPT_TABLES), (
        f"metadata 与清单对不上：多 {sorted(live - set(KEPT_TABLES))} / 少 {sorted(set(KEPT_TABLES) - live)}"
    )
    assert len(live) == 20


def test_the_dead_orm_classes_stay_out_of_app_models():
    """死类不许"只是加回来一个 model"—— 加回来就是又一次 `create_all` 建一张没人读的表。"""
    import app.models as m

    back = [n for n in DEAD_ORM_CLASSES if hasattr(m, n)]
    assert not back, f"这些 ORM 类又住在 app.models 里了：{back}"
    # 正例：活的枚举不许被这把刀伤到（`import enum` 那行就是它们的生命线）
    for alive in ("ActionType", "ResourceType", "PaymentStatus", "User", "Outline"):
        assert hasattr(m, alive), f"保留侧被误伤：{alive} 没了"


def test_the_kept_side_no_longer_reaches_for_the_dead_side():
    """删掉一个 ORM 类，只要有别的类还 `relationship()` / `ForeignKey()` 指着它，
    `configure_mappers()` 就当场炸 —— 也就是整个后端起不来。这条判据把"不许再长回去"钉在**边**上。
    """
    models_src = Path(__file__).resolve().parents[1] / "app/models/__init__.py"
    tree = ast.parse(models_src.read_text(encoding="utf-8"))
    dead_tables = set(DEAD_TABLES)
    dead_cls = set(DEAD_ORM_CLASSES)

    edges = []
    for node in ast.walk(tree):
        if not isinstance(node, ast.ClassDef):
            continue
        for sub in ast.walk(node):
            if not isinstance(sub, ast.Call) or not isinstance(sub.func, ast.Name):
                continue
            if sub.func.id == "ForeignKey" and sub.args and isinstance(sub.args[0], ast.Constant):
                target = str(sub.args[0].value).split(".")[0]
                if target in dead_tables:
                    edges.append(f"{node.name} ForeignKey->{target}")
            if sub.func.id == "relationship" and sub.args and isinstance(sub.args[0], ast.Constant):
                target = str(sub.args[0].value)
                if target in dead_cls:
                    edges.append(f"{node.name} relationship->{target}")

    # 正例：这个遍历必须真扫得到边。扫不到任何东西 = 这条判据恒真（空转）。
    total = sum(
        1
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in {"ForeignKey", "relationship"}
    )
    assert total >= 10, f"只扫到 {total} 条 FK/relationship 边，遍历或模型结构变了，这条判据不可信"
    assert not edges, f"保留侧又长出指向死表的边（`configure_mappers` 会当场炸）：{edges}"

    from sqlalchemy.orm import configure_mappers

    configure_mappers()  # 双保险：静态判据之外，真配一次 mapper


def test_the_zero_reader_helpers_stay_gone():
    """四件配套件是这批表"看起来还有人用"的唯一原因，它们自己零读者：

    - `app.models.task_list`：`TaskList` 的住宅，`services.task` 早已不在（见上面的 gone 清单）
    - `app.novel_services.query.worldbuilding_search`：全仓唯一的 `WorkWorldBuilding` 查询方，
      而它自己的 `WorldbuildingSearchService` 只有包 `__init__` re-export、没有任何调用方
      （世界观现在住 `world_bible/*.json`）
    - `app.middlewares.resource_ownership`：按 model_class 反射的归属校验器，没有一个路由用它
    - `app.db.query_filters` + `session.get_user_db`：自动带 user_id 的那套 Session，零调用；
      本机是单人桌面端，鉴权走 `app.api.deps`
    """
    gone = [
        "app.models.task_list",
        "app.novel_services.query.worldbuilding_search",
        "app.middlewares.resource_ownership",
        "app.db.query_filters",
    ]
    for name in gone:
        with pytest.raises(ModuleNotFoundError):
            importlib.import_module(name)

    # re-export 那一侧也不能留：留着 import 就是留着一次启动期的崩
    import app.middlewares as mw

    assert not hasattr(mw, "validate_resource_ownership")
    assert not hasattr(mw, "ResourceOwnershipValidator")

    import app.novel_services.query as q

    assert q.__all__ == ["ChapterSearchService"], f"查询层又导出死服务了：{q.__all__}"

    import app.db.session as s

    assert not hasattr(s, "get_user_db")

    # 正例：被删的那些包本身必须还能 import（否则上面的"import 不上"是被整包炸掉的假绿）
    import app.models
    import app.middlewares.audit_middleware  # noqa: F401
    import app.services.chapter.chapter_store  # noqa: F401


def test_no_code_reflects_or_hardcodes_sql_against_the_dead_tables():
    """死表不许换成"字符串方式"复活。

    ⚠️ 这里**不能**用"代码里出现了 `conflicts` 这个字符串"当判据 —— 现跑第一版就是这么写的，
    当场抓到 57 处，然后逐处看过去**全是假阳**：`conflicts` / `settings` / `plots` / `materials`
    同时也是**json 世界圣经那一侧的模块名**（`ASSET_MODULES` 的键、`conflicts.json` 那个文件名、
    `edit_world_bible(module="settings")` 的参数）。表名与 json 模块名同名，是这批死表最深的坑：
    一刀切扫字符串，第一次误报之后就有人加白名单，加到形同虚设（`_code_string_literals` 的
    docstring 记的就是同一类病）。所以这里只钉两个真能表达"我要读那张 SQL 表"的形态。
    """
    import re

    app_root = Path(__file__).resolve().parents[1] / "app"
    dead = set(DEAD_TABLES)
    echoes = []
    for p in sorted(app_root.rglob("*.py")):
        try:
            tree = ast.parse(p.read_text(encoding="utf-8"))
        except (SyntaxError, OSError):
            continue
        for node in ast.walk(tree):
            if not isinstance(node, ast.Call) or not node.args:
                continue
            fn = node.func
            fname = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
            first = node.args[0]
            if not isinstance(first, ast.Constant) or not isinstance(first.value, str):
                continue
            if fname == "Table" and first.value in dead:
                echoes.append(f"{p.relative_to(app_root)}:{node.lineno} Table({first.value!r})")
            elif fname == "text" and any(
                re.search(rf"\b{re.escape(t)}\b", first.value) for t in dead
            ):
                echoes.append(f"{p.relative_to(app_root)}:{node.lineno} text(...) 里点了死表")

    assert not echoes, f"又有代码用 SQL 形态指向死表：{echoes}"

    # 正例（尺子自己要有正例）：把两个形态各造一次，必须被抓到 ——
    # 否则"零命中"可能只是解析器没跑起来（契约 37 那一族的第九次）
    probe = ast.parse(
        "from sqlalchemy import Table, text\n"
        "t = Table('settings', Base.metadata)\n"
        "q = text('select id from conflicts where 1=1')\n"
    )
    caught = []
    for node in ast.walk(probe):
        if not isinstance(node, ast.Call) or not node.args:
            continue
        fn = node.func
        fname = fn.id if isinstance(fn, ast.Name) else getattr(fn, "attr", "")
        first = node.args[0]
        if isinstance(first, ast.Constant) and isinstance(first.value, str):
            if fname == "Table" and first.value in dead:
                caught.append("Table")
            elif fname == "text" and re.search(r"\bconflicts\b", first.value):
                caught.append("text")
    assert caught == ["Table", "text"], f"这条判据的扫描器抓不到人为造的两个形态：{caught}"


def test_the_pydantic_same_names_are_not_collateral_damage():
    """这一刀最容易做错的地方：死 ORM 类里有一半与 json 世界圣经的模型**同名**。

    被删的是 `app.models.Character`（SQL 表），活着的是 `app.services.world_bible.models.Character`
    （面板、常驻段、candidates、readiness 真读的那一套）。名字撞车意味着：
    任何按类名 grep 的判据都可能把"活的 Pydantic"算成"死的 ORM"，反之亦然。
    """
    from app.services.world_bible import models as wb

    for name in ("Character", "CharacterCategory", "CharacterRelationship",
                 "Conflict", "Outline"):
        assert hasattr(wb, name), f"同名 Pydantic 模型被误伤：world_bible.models.{name} 没了"

    # ⚠️ 2026-11-03 第 2 刀：`Volume` 从这份名单里**移出去了**，而且移出去的方向是反的。
    # 它原来在这里，是因为 json 世界圣经那三层有一个同名的 `Volume`，删死 ORM 时容易连坐。
    # 本体换成「一条事件队列 + 一张卷的平表」之后，那三层里的 `Volume` / `Arc` / `PlotPoint`
    # 被作者定形「旧大纲清理丢弃、不做兼容」撤掉，于是 `world_bible.models.Volume` 不该再有 ——
    # 而 `app/models/__init__.py` 里那个 SQL 的 `Volume` 仍然活着。今天这里钉的是**另一半**：
    # 同名撞车这件事还多了一种新犯法形状 —— 有人写着 `from ...world_bible.models import Volume`，
    # 那不是误伤，是**把一个已经不存在的东西当成还在**（会当场 ImportError，所以判据要提前红）。
    for gone in ("Volume", "Arc", "PlotPoint", "Act", "PlotThread"):
        assert not hasattr(wb, gone), (
            f"world_bible.models.{gone} 回来了：那三层是作者定形撤掉的，不保留兼容壳"
        )

    import app.models as m

    assert hasattr(m, "Volume"), "SQL 那个 Volume 这一刀不在射程（大纲面板另案），不许顺手删"
    # `Character` 两边都有、这次不许动（characters 那张表被保留侧的 FK 牵着）；
    # `Conflict` 只有死的 ORM 那份 + 活的 Pydantic 那份，前者必须已经不在。
    assert hasattr(m, "Character"), "characters 这一格不在本刀射程，别顺手把它删了"
    assert not hasattr(m, "Conflict"), "SQL 那个 Conflict 不许回来（conflicts 表零行零读者）"
    assert wb.Conflict is not m.Character, "名字一样不等于东西一样 —— 两个家必须是两个类"


# ===================== 第 3 刀续口：零读者的启动件、别人机器的路径、射程外的建表脚本 =====================

BACKEND_ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_ROOT.parent

#: 七个文件全仓零引用，且各自带一条**跑不起来**的硬凭据（不是"看着没用"）：
#: - `app/.env.py`：dynaconf 早被 v4.11 撤出环境；文件名以点开头 ⇒ 作为模块**永远 import 不到**；
#:   里面还硬编码着一份开发库口令与 `SECRET_KEY`（那是 settings 那个家的第二处拼法，且已过期）
#: - `fix_tool_executor.py`：改写 `app/langgraph_agent/nodes/tool_executor.py` —— **那个文件已不存在**，
#:   而路径写死成 `/Users/harrison/…`（另一台机器）
#: - `download_qwen_model.py`：`huggingface-hub` 在 v4.11 撤出 19 条依赖的名单里（环境里没有），
#:   它下载的 GGUF 只服务 `test_three_stage_extraction.py`（**仓里没这个文件**），
#:   app/ 也没有任何 GGUF/本地推理消费者（`qwen` 那个名字今天是 API provider）
#: - `import_templates_to_db.py`：上游 `export_templates_from_localstorage.py` 与输入
#:   `outline_templates_export.json` 都不在仓里（现跑 glob 为零）⇒ 断头的迁移工具
#: - `init_outline_templates.py`：把一份硬编码的「莲花地图总纲」灌进 `outlines` —— 那张表今天
#:   只有 N10 那条"写了没人读"的通路会碰它，而 `outlines` 全库 0 行 ⇒ 这脚本从没在这台机跑过
#: - `init_desktop_db.py`：`create_all` + 集中 mkdir，与服务启动的 `app.main.setup_db()` 完全重复，
#:   打包 spec / 前端 / docker / README 都没引用它（现跑：仓内只有注释里那一处提到）
#: - `scripts/create_task_lists_table.py`：裸 SQL `CREATE TABLE IF NOT EXISTS task_lists` ——
#:   建的正是本刀判死的那张表；而它的 `db_path` 写死成 `/Users/harrison/…/ainovel.db`
#:   （**连本仓现在的库名都不是**），跑起来只会打印"数据库文件不存在"然后 return
GONE_FILES = [
    "backend/app/.env.py",
    "backend/fix_tool_executor.py",
    "backend/download_qwen_model.py",
    "backend/import_templates_to_db.py",
    "backend/init_outline_templates.py",
    "backend/init_desktop_db.py",
    "backend/scripts/create_task_lists_table.py",
]


def test_the_zero_consumer_bootstrap_scripts_stay_gone():
    """七个"看起来是初始化入口"的文件：零调用方 + 各自的硬凭据（见上面那张注释清单）。

    正例：`paths.py` 必须还在、`setup_db` 必须还在 —— 否则这一条会被"把整棵 app/ 删了"骗绿。
    """
    here = [rel for rel in GONE_FILES if (REPO_ROOT / rel).exists()]
    assert not here, f"这些零读者的启动件又回仓里了：{here}"

    # 正例（尺子要有正例）：真正的初始化通路必须还在
    from app.main import setup_db
    from app.core import paths

    assert callable(setup_db)
    assert paths.LOG_DIR and paths.PROJECTS_ROOT
    # 被删的那个集中建目录的函数不许单独长回来（它一旦回来，就得再有一个零调用方的入口来调它）
    assert not hasattr(paths, "ensure_all_dirs")

    # 再一条正例：仓里 .py 的数量级要正常（扫描根写错会让上面那句"不存在"变成永真）。
    # 阈值只防空转、不充精度：本口之后实测 backend 357 个 + 顶层 scripts 3 个 = 360
    # （本口删掉那 7 个之前是 364 + 3 = 367；影子树同样 360 —— 这个口径两边一致，
    #   所以阈值取 300 只为兜住"扫描根写错 ⇒ 上面那句'不存在'变成永真"这一种空转）
    n = sum(1 for _ in _own_py_files())
    assert n > 300, f"只扫到 {n} 个自有代码 .py，扫描根不对，这条封条不可信"


#: 本仓**自有代码**的扫描根：`backend/**` + 顶层 `scripts/**`。
#: 不含工作区里那些被 `.gitignore` 忽略的外来目录（本机 `deepseek-harness/` 就不在 git 里，
#: 它是另一个项目的落地目录，拿它当射程既慢又会造出我清不掉的假阳）。
def _own_py_files():
    roots = [BACKEND_ROOT, REPO_ROOT / "scripts"]
    for root in roots:
        for p in root.rglob("*.py"):
            s = str(p)
            if ".venv" in s or "__pycache__" in s or "node_modules" in s:
                continue
            yield p


#: 豁免那两类的形状：以 `/` 为段边界的**片段**，比对前先把路径折成这个形状（见
#: `_is_exempt_from_repo_scan`）——不许改回"拿这台机器的 `str(p)` 去含它"。
_EXEMPT_PATH_SEGMENTS = ("/tests/", "/alembic/versions/")


def _own_code_files():
    """**会跑的**自有代码：`app/**`、backend 根脚本、`backend/scripts/**`、顶层 `scripts/**`。

    比 `_own_py_files()` 少两类，理由都要写清：
    - `tests/**`：测试里的绝对路径与反例 SQL 字符串是**输入样本**（`test_file_tools_glob.py`
      就拿 `/Users/harrison/**` 测"路径不存在时的行为"），不是产品代码里的落点
    - `backend/alembic/versions/**`：**历史迁移记录**。改写它等于伪造证据；这条链今天不可信
      （`alembic_version` 实测空表，本机从没跑过 `upgrade`），要治的是"别把它当事实源"，不是删历史
    """
    for p in _own_py_files():
        if _is_exempt_from_repo_scan(p):
            continue
        yield p


def _is_exempt_from_repo_scan(p: PurePath) -> bool:
    """豁免判的是**这段路径的形状**，不是这台机器的分隔符。

    产地：第八次真跑（Windows runner）`tests/test_module_imports.py×2`，原文念回的是
    `这些代码把别人机器的路径当成写入/连接落点：['backend\\tests\\t…`。那一版这里写的是
    `rel = str(p)` + `if "/tests/" in rel`：`str()` 交出的是**这台机器**的分隔符，
    Windows 上 `str(p)` 是 `D:\\a\\NovelAI\\NovelAI\\backend\\tests\\test_x.py` ⇒ 字面量里那两个
    `/` 一个都对不上 ⇒ **豁免当场失效**，测试里那些「输入样本」（`/Users/harrison/**`，
    本文件 `test_no_hardcoded_foreign_home_path_as_a_write_target` 自己就在造）被当成落点抓走。
    mac 上分隔符恒是 `/`，所以这一格在本机永远照不出自己写错了；封条见
    `test_the_exemption_judges_a_path_by_its_shape_not_its_separator`（把另一台的形状搬进来判）。
    """
    return any(seg in p.as_posix() for seg in _EXEMPT_PATH_SEGMENTS)


def test_the_exemption_judges_a_path_by_its_shape_not_its_separator():
    """上一条豁免要在**两台机器上都成立**，所以把 Windows 那台的形状搬到本机判一次。

    ⚠️ 这里不能用真 `Path`：在 mac 上 `Path("D:\\a\\backend\\tests\\x.py")` 是**一整段文件名**
    （反斜杠不是 mac 的分隔符），造不出那台的形状，判一次只会绿在自己写的道理上。
    `PureWindowsPath` 的价值正在这儿：它的 `str()` 在任何主机上都交反斜杠、
    `as_posix()` 在任何主机上都交正斜杠 ⇒ 同一个输入能把两台的读法各跑一遍。
    （与 `test_windows_delivery.py` 那些 `locate=` / `path_cls=` 的注入同一条律：
    本机执行不到的东西，把另一台机器的形状搬进本机判。）
    """
    win_tests = PureWindowsPath("D:/a/NovelAI/NovelAI/backend/tests/test_file_tools_glob.py")
    win_versions = PureWindowsPath("D:/a/NovelAI/NovelAI/backend/alembic/versions/0007_x.py")
    win_product = PureWindowsPath("D:/a/NovelAI/NovelAI/backend/app/tools/atomic/file_tools.py")
    # 前提自证：这次注入真的造出了两种形状，否则整条封条是空转
    assert "\\" in str(win_tests), f"注入失效：`str()` 没交出 Windows 形状：{win_tests!s}"
    assert "/" in win_tests.parts[0] or win_tests.drive, "注入失效：这不是 Windows 的绝对路径"

    assert _is_exempt_from_repo_scan(win_tests), "Windows 形状下 tests 的豁免失效（第八次那两条红的病根）"
    assert _is_exempt_from_repo_scan(win_versions), "Windows 形状下 alembic/versions 的豁免失效"
    assert not _is_exempt_from_repo_scan(win_product), "豁免过头：产品代码被放过了，那条判据在空转"

    # 本机那一头也要判一次：只验没跑过的那台，等于把尺子从 mac 上摘掉
    assert _is_exempt_from_repo_scan(PurePosixPath("/Users/x/novel/backend/tests/a.py"))
    assert not _is_exempt_from_repo_scan(PurePosixPath("/Users/x/novel/backend/app/main.py"))

    # 豁免与射程都得真有东西：扫描面为空不算通过（本仓老律）
    exempt = [p for p in _own_py_files() if _is_exempt_from_repo_scan(p)]
    in_scope = list(_own_code_files())
    assert exempt, "没有任何文件走豁免 ⇒ 上面那两条豁免形同虚设"
    assert in_scope, "射程是空的 ⇒ 豁免吞掉了整条判据"
    assert any("tests" in p.parts for p in exempt), f"豁免到的不是 tests：{exempt[:5]}"


def test_no_dot_prefixed_python_files_in_the_repo():
    """文件名以点开头的 `.py` 是**永远 import 不到**的载体（`app/.env.py` 就是靠这个藏了两年）。

    `importlib` 不会碰到它、`rglob` 的读者统计也看不见它的死法，只有目录里一眼看过去像配置文件。
    """
    dots = sorted(p.relative_to(REPO_ROOT).as_posix() for p in _own_py_files() if p.name.startswith("."))
    assert not dots, f"这些 .py 文件名以点开头，作为模块永远 import 不到：{dots}"
    # 正例：谓词要真的认得出这种文件名（拿一个真实文件合成一个点开头名字来验）
    sample = next(p for p in _own_code_files())
    fake = str(sample.parent / ("." + sample.name))
    assert Path(fake).name.startswith("."), "谓词失效：合成的点开头文件名不被认出来"


def _collected_test_count(source: str) -> int:
    """一个源码字符串里 pytest **会收到**的测试条数（顶层 `test_*` / `async def test_*` / `Test*` 类）。

    口径刻意与 pytest 一致而不是"数有几个 `assert`"：这一格要抓的正是"名字叫 test 而它收不到"，
    数错东西就等于把假绿搬进判据里。解析不了的（语法错）按 0 条算——它同样收不到东西。
    """
    try:
        tree = ast.parse(source)
    except SyntaxError:
        return 0
    n = 0
    for node in tree.body:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            n += node.name.startswith("test_")
        elif isinstance(node, ast.ClassDef) and node.name.startswith("Test"):
            n += sum(1 for m in node.body
                     if isinstance(m, (ast.FunctionDef, ast.AsyncFunctionDef))
                     and m.name.startswith("test_"))
    return n


def test_every_test_module_is_actually_collected_by_pytest():
    """文件名是 `test_*.py` 而 pytest **一条也收不到** = 那里没有判据，而读的人会以为有。

    产地：本轮（v6.3 尾巴）做测试审计时机械扫出来的 `tests/test_prompt_registry.py`——
    里面是 `def main()` + `if __name__ == "__main__"`，`--collect-only` 实测收到 **0 条**，
    于是它挂了两年没人碰过它一句话；更糟的是**另一条判据的注释指着它说"这个事实也钉着"**
    （`test_craft_knowledge_single_source.py` 原 198 行，指针现已改到真有断言的那条）。
    ⇒ 这一族的形状与 `app/.env.py`（上一格）是同一件事的两侧：
      一个永远 import 不到，一个永远收集不到，而**名字**都在声称它是代码/是测试。
    这不是"洁癖"：一个收不到测试的文件会让"prompt_registry 有测试"这句**假话**在仓里长期成立——
    而本仓反复钉的就是"看起来完全正常的两句同时成立的话"。
    """
    modules = sorted((BACKEND_ROOT / "tests").glob("test_*.py"))
    # 扫描面自证：扫错目录时的"全绿"是最贵的那种假（本口那条律，此处第二次兑现）
    assert len(modules) > 100, (
        f"只找到 {len(modules)} 个 test_*.py，这不像本仓的 tests/（今天 129 个）⇒ 扫错地方了")
    empty = [p.name for p in modules if _collected_test_count(
        p.read_text(encoding="utf-8", errors="replace")) == 0]
    assert not empty, (
        f"这些文件叫 test_ 而 pytest 一条也收不到（里面是脚本，不是判据）：{empty}"
        "——要么改成真断言，要么挪出 tests/ 换个不叫 test 的名字；留着它就是让"
        "「这块有测试覆盖」这句话继续当假话讲")

    # 谓词自证：合成的"只有 main() 的文件"必须数出 0，"有一条测试的"必须数出 1
    assert _collected_test_count("def main():\n    return 0\n") == 0, "谓词失效：脚本被当成测试"
    assert _collected_test_count("def test_a():\n    assert 1\n"
                                 "async def test_b():\n    assert 1\n") == 2, "谓词漏了 async"
    assert _collected_test_count("class TestThing:\n    def test_inner():\n        pass\n") == 1, \
        "谓词漏了类方法"


def test_no_hardcoded_foreign_home_path_as_a_write_target():
    """把**别人机器的绝对路径**当写入/连接落点的代码不许存在。

    病根不是"路径不好看"：这类脚本在这台机器上只会打印一句失败然后 return（或直接
    `FileNotFoundError`），于是它声称的那件"初始化 / 迁移 / 修复"从来没发生过，
    而读代码的人会以为那件事有人做了 —— `create_task_lists_table.py` 与 `fix_tool_executor.py`
    两个都是这种形状（后者写的还是已经不存在的文件）。

    豁免：`/Users/bq_yuan`（本机）、以及 tests 里**作为字符串样本**出现的（那里正是
    在测"路径不存在时的行为"，`test_file_tools_glob.py:130` 就是一例）。
    """
    foreign = re.compile(r"^/Users/(?!bq_yuan)[A-Za-z0-9_.-]+/")
    offenders = []
    for py in _own_code_files():
        try:
            tree = ast.parse(py.read_text(encoding="utf-8", errors="replace"))
        except (SyntaxError, OSError):
            continue
        for node in ast.walk(tree):
            strings = []
            if isinstance(node, ast.Assign):
                for sub in ast.walk(node.value):
                    if isinstance(sub, ast.Constant) and isinstance(sub.value, str):
                        strings.append(sub.value)
            elif isinstance(node, ast.Call):  # sqlite3.connect(...) / Path(...) / open(...)
                for a in node.args:
                    if isinstance(a, ast.Constant) and isinstance(a.value, str):
                        strings.append(a.value)
            else:
                continue
            for v in strings:
                if foreign.match(v):
                    offenders.append(f"{py.relative_to(REPO_ROOT)}:{node.lineno} {v[:60]}")
    assert not offenders, f"这些代码把别人机器的路径当成写入/连接落点：{offenders}"

    # 正例：这条规则的扫描器必须抓得住两种形态（赋值 + connect 实参）。
    # ⚠️ 样本路径**运行时拼出来**，不落字面量 —— 否则这条判据会先抓到自己的反例
    # （射程既然豁免了 tests，写死字面量的样本就变成"豁免区里的空转"，什么都验不出来）。
    victim = "/Users/" + "harrison" + "/x/ainovel.db"
    victim2 = "/Users/" + "someone" + "/novelai.db"
    probe = ast.parse(
        f'db_path = "{victim}"\n'
        f'sqlite3.connect("{victim2}")\n'
    )
    caught = []
    for node in ast.walk(probe):
        vals = []
        if isinstance(node, ast.Assign):
            vals = [n.value for n in ast.walk(node.value) if isinstance(n, ast.Constant)]
        elif isinstance(node, ast.Call):
            vals = [a.value for a in node.args if isinstance(a, ast.Constant)]
        caught += [v for v in vals if isinstance(v, str) and foreign.match(v)]
    assert len(caught) == 2, f"扫描器抓不到造出来的两个形态：{caught}"


def test_dead_tables_are_not_built_by_any_sql_in_the_repo():
    """上一口那条 SQL 形态判据只扫了 `app/`，**射程少了一格** —— 现跑就翻出证据：
    `backend/scripts/create_task_lists_table.py` 里躺着一句裸 SQL
    `CREATE TABLE IF NOT EXISTS task_lists (...)`，建的正是刚判死的那张表。

    所以这一条把射程铺到整个 backend（含根目录脚本与 `scripts/`），形态补上 DDL。
    唯一豁免是 `backend/alembic/versions/**`：那是**历史迁移记录**，改写历史等于伪造证据
    （而 `alembic_version` 实测为空表、这条链从没在本机跑过 —— 它是"别当事实源"，不是"要删"）。
    """
    dead = set(DEAD_TABLES)
    ddl = re.compile(r"\b(?:CREATE|DROP|ALTER)\s+TABLE\b[^;]*", re.IGNORECASE)
    hits = []
    for py in _own_code_files():
        try:
            text = py.read_text(encoding="utf-8", errors="replace")
            tree = ast.parse(text)
        except (SyntaxError, OSError):
            continue
        # docstring 里"提到"那张表不算违规（本文件自己就在写历史）—— 与 `_code_string_literals` 同一条律
        skip = {
            id(n.body[0].value)
            for n in ast.walk(tree)
            if isinstance(n, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and n.body and isinstance(n.body[0], ast.Expr)
            and isinstance(n.body[0].value, ast.Constant)
        }
        for node in ast.walk(tree):
            if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in skip:
                for stmt in ddl.findall(node.value):
                    if set(re.findall(r"[a-z_]+", stmt.lower())) & dead:
                        hits.append(f"{py.relative_to(REPO_ROOT)}:{node.lineno} {stmt[:50]}")
            elif isinstance(node, ast.Call) and node.args:
                fn = node.func.id if isinstance(node.func, ast.Name) else getattr(node.func, "attr", "")
                first = node.args[0]
                if isinstance(first, ast.Constant) and isinstance(first.value, str):
                    if fn == "Table" and first.value in dead:
                        hits.append(f"{py.relative_to(REPO_ROOT)}:{node.lineno} Table({first.value!r})")
    assert not hits, f"这些代码还在用 SQL 建/删那张已判死的表：{hits}"

    # 正例：拿刚删掉那句原文来验扫描器（它抓不到就说明这条恒真）
    probe = ast.parse('cursor.execute("""\nCREATE TABLE IF NOT EXISTS task_lists (\n id TEXT PRIMARY KEY\n)\n""")\n')
    caught = []
    for node in ast.walk(probe):
        if not (isinstance(node, ast.Constant) and isinstance(node.value, str)):
            continue
        for stmt in ddl.findall(node.value):
            if set(re.findall(r"[a-z_]+", stmt.lower())) & dead:
                caught.append(node.lineno)
    assert caught, "扫描器抓不到刚删掉的那句 `CREATE TABLE task_lists` —— 这条判据是空转的"


def test_novel_context_keeps_only_the_field_anyone_reads():
    """`NovelContext` 不许再长出"每轮搬运一个没人读的字段"。

    摘掉的八个（`current_position` / `selected_text` / `characters` / `outline` /
    `worldbuilding` / `writing_style` / `novel_genre` / `model`）曾经由 `runtime.py`
    从 `context_data` 逐轮赋值，看上去像一条通着的通路，而两头都是空的：
    · 读者：`novel_context` 全仓只在 `providers/builtin.py` 被取过两次，取的都是
      `current_chapter`；模型选择走 `get_worker_model()`，不是这条链。
    · 产地：前端每轮只发 `session_id` / `work_id` / `current_chapter` / `model`；
      `writing_style` 那一族住在 `Work` SQL 表上，而 `api/router.py` 从没挂过 works
      路由，`WorkCreate` / `WorkResponse` 在 `app/` 内零 import ⇒ 作者没有任何地方能填。
    ⇒ 与已删的 `plot_phase` 段同族（挂载等于每轮对每本书宣称一件没有产地的事）。

    这条断言故意写成**等集**而不是"这几个不许回来"：新增一个字段必须当场回答
    "谁读它、它从哪来"，否则它一个月后就是第九个死人。
    ⚠️ 本条只管 agent 侧那条链。`Work.writing_style` 那列与 `schemas/work.py` 整族
    schema 仍在库里（拆它们要过 SQL 迁移那道判断），账见 `ARCHITECTURE.md` N61。
    """
    from app.langgraph_agent.state import NovelContext

    assert set(NovelContext.model_fields) == {"user_id", "current_chapter"}, (
        f"上下文层又长字段了：{sorted(NovelContext.model_fields)} —— "
        "先答得出谁读它、它从哪盘上产地来，再把它加进来"
    )
