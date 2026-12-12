"""文件系统原子工具 - 单核Agent的"手"和"眼"

对标 Cursor 的 read_file / glob_file_search / grep_search / edit_file。
每个工具只做一件事，参数精确，不包含自然语言解析。
"""

import re
import json
import os
import tempfile
from pathlib import Path
from typing import Optional, Tuple

from app.tools.base import Tool, ToolParameter, ToolResult, ParameterType, ToolCategory, RiskLevel
from app.core.logging_config import get_logger
from app.services.world_bible.assets import ASSET_WRITE_NOTE

logger = get_logger(__name__)


class BaselineUnavailable(RuntimeError):
    """作者资产的「改前那一份」存不下来 —— 这次覆盖必须中止。

    为什么不把它吞成一句 warning 然后照样写：那样"有备份"这件事在失败时与成功时
    长得一模一样，而丢掉的是不可逆的损失（上线三问第一条）。模型收到一句实话、
    这次改动没发生，好过改动成功而历史没了。定义放在这里（不是 `assets.py`），
    因为它是**写盘工具之间**的约定：`json_edit` 也抛同一个类型，三处写盘点一套话术。
    """


class AdoptionRejected(RuntimeError):
    """agent 经通用写盘口把**未经作者打标**的条目写成已采纳 —— 这次落盘必须中止。

    与 `BaselineUnavailable` 同一套约定（同一个文件、同一处捕获），因为它是同一族的
    事：三处写盘点（`write_file` / `edit_file` / `json_edit`）共用一条判据，
    一处拦得住而两处拦不住，等于给 agent 留了一个入口。
    判据本体在 `services/world_bible/assets.py::adoption_flip_reason`。
    """


def _chapter_no_of(resolved: Path) -> Optional[int]:
    """是章节文件就返回它的 chapter_no，否则返回 None。

    判据全系统只有一处实现（chapter_identity.chapter_no_from_path）：
    "直接位于 chapters/ 下的 chapter_NNNNN[_标题].md"。
    """
    from app.services.chapter.chapter_identity import chapter_no_from_path

    return chapter_no_from_path(resolved)


def _chapter_twin_path(project_path: Path, resolved: Path, chapter_no: int) -> Optional[Path]:
    """该编号是否已经被**另一个**文件占着。是就返回那个文件，否返回 None。"""
    from app.services.chapter.chapter_identity import CHAPTER_FILE_GLOB, CHAPTERS_DIR_NAME

    chapters_dir = project_path / CHAPTERS_DIR_NAME
    if not chapters_dir.is_dir():
        return None
    for p in sorted(chapters_dir.glob(CHAPTER_FILE_GLOB)):
        if not p.is_file() or p.resolve() == resolved:
            continue
        if _chapter_no_of(p) == chapter_no:
            return p
    return None


def _chapter_write_gate(project_path: Path, resolved: Path, existed: bool) -> Optional[int]:
    """落盘前的章节身份校验：合法返回 chapter_no（非章节文件返回 None），非法抛 ValueError。

    为什么必须有这道闸：写入方（模型尤其）会自己拼章节文件名。曾经真实发生的是
    它为"排在第 1 章之前的序章"写了 chapters/chapter_00000.md —— 索引按 glob 抓到这个
    文件却解析不出编号（编号从 1 起），于是它既不在列表、也不在检索/L1/图谱里，
    而工具当场回报"写入成功"。内容 3299 字，静默丢了两天。

    三条规则各堵一类静默失效：
    1. 名字像章节（chapters/chapter_*.md）却解析不出合法编号 → 拒。这类文件写下去就是孤儿。
    2. 凭空写一章未登记的编号 → 拒。编号由 chapters.json 发放，自己数号既会数出 0，
       也会数出与已有章撞号的名称，后者会把别人那一章的正文整篇覆盖掉。
       新建一律走 create_chapter：它发号、按标题投影命名、并把章放到指定顺序位置。
    3. 给**已登记**的编号另开第二个文件 → 拒。编号合法但门户不对，一样是孪生：
       一个编号两处正文，写进去的那份未必是读得到的那份（真实事故见下）。
    """
    from app.services.chapter.chapter_identity import (
        MIN_CHAPTER_NO,
        format_id,
        is_chapter_shaped,
    )
    from app.services.chapter.chapter_manifest import ChapterManifest

    if not is_chapter_shaped(resolved):
        return None

    no = _chapter_no_of(resolved)
    if no is None:
        raise ValueError(
            f"非法章节文件名: {resolved.name}。chapters/ 下的 chapter_*.md 必须带一个"
            f">= {MIN_CHAPTER_NO} 的整数编号，否则索引扫得到名字却认不出它是哪一章 —— "
            f"写进去的正文在章节列表、检索、L1、图谱里全都看不见。"
            f"新建一章请改用 create_chapter(title, content[, at_order])，"
            f"它会发号并按标题生成文件名。"
        )

    if not existed and ChapterManifest(project_path).order_of(no) is None:
        raise ValueError(
            f"{format_id(no)} 没有登记在章节顺序表里，不能凭空写出来：编号只能由 "
            f"chapters.json 发放（自己数号会数出 0，也会撞上已有章节把别人的正文整篇覆盖）。"
            f"新建一章请用 create_chapter(title, content[, at_order])；"
            f"想改已有章节，先用 index_status / 章节列表拿到 chapter_id 再拼路径。"
        )

    # 规则 3：编号合法、也确实登记过，但这一章的正文在**另一个文件**里。
    # 真实事故（2026-09-07）：模型猜裸名 edit_file chapters/chapter_00002.md 报"文件不存在"，
    # glob 学到真名之后却又改用 write_file 写裸名 —— write 不要求文件先存在，于是闸门放行，
    # 凭空多出第二个文件。索引按编号认章、一个编号只留一份，两份里被读到的是哪份
    # 全靠文件名排序（`.` 恰好排在 `_` 前面 ⇒ 赢的永远是手写那份）。
    if not existed:
        twin = _chapter_twin_path(project_path, resolved, no)
        if twin is not None:
            raise ValueError(
                f"{format_id(no)} 的正文已经在 `{twin.name}` 里了，不能再为同一个编号开第二个文件："
                f"索引一个编号只认一份，多出来的那份对章节列表、检索、L1、版本全都隐身。"
                f"要改这一章就往 `{twin.name}` 写（先 glob('chapters/chapter_*.md') 按编号取真名，"
                f"别拿编号拼文件名）。"
            )

    return no


def _chapter_identity_fields(chapter_no: Optional[int]) -> dict:
    """工具出参里的章节身份字段（非章节文件返回空 dict）。

    以前 write_file / edit_file 的成功出参只有 file_path，模型下一步要么拿路径、
    要么自己从文件名里数编号去调 extract_chapter_l1 —— 那正是"路径当身份"的源头。
    写完直接回传规范 id，模型就不必再做任何一次换算。
    """
    if chapter_no is None:
        return {}
    from app.services.chapter.chapter_identity import format_id

    return {"chapter_id": format_id(chapter_no), "chapter_no": chapter_no}


def _is_l1_index_file(resolved: Path, project_path: Path) -> bool:
    """是不是 L1 索引文件（派生工件）。

    判据是"落在本书的 l1_index 目录下"，不是路径字符串里含不含某个片段 ——
    后者在项目根路径本身带那段文字时会误判，而且目录一改这里就静默失效。
    """
    if resolved.suffix != ".json":
        return False
    from app.services.summary.storage_config import StorageConfig

    l1_dir = StorageConfig.get_l1_index_dir(project_path, create=False).resolve()
    return resolved.parent == l1_dir


def _register_chapter(project_path: Path, resolved: Path, chapter_no: int) -> None:
    """新章节落盘后登记进顺序表。

    顺序是真数据（磁盘上没有任何地方存着它），必须显式维护 —— 这与旧实现里
    "把字数/标题/路径同步进映射表"是两回事：那些磁盘上本来就有，复制一份就成了
    第二套真相，会漂移、会漏更新（漏更新的那次就让 agent 报「章节不存在」而中断）。
    """
    from app.services.chapter.chapter_manifest import ChapterManifest

    try:
        if ChapterManifest(project_path).register(chapter_no):
            logger.info(f"📝 章节已登记进顺序表: {resolved.name} (chapter_no={chapter_no})")
    except Exception as e:
        logger.warning(f"⚠️ 章节登记失败（正文已写入）: {resolved.name}, {e}")


def _asset_baseline_before_overwrite(
    project_path: Path, resolved: Path, display: str
) -> str:
    """AI 要覆盖**作者资产**（大纲/人物/矛盾/伏笔/设定）时，先把盘上那一份存成基线。

    返回基线文件名；不是作者资产、或没有"改前"可言（新建）→ 空串，调用方照常落盘。
    存不下 → 抛 `BaselineUnavailable`，这次覆盖必须中止。

    为什么这条防线只圈作者资产，而章节另有两道（审阅闸门 + 版本快照）：非章节文件
    今天根本不进闸门，改就是改了；一旦盖掉，作者既看不出改了什么也退不回去。
    "什么算作者资产"的判据不在这里（`services/world_bible/assets.py` 是唯一产地），
    三个写盘点共用一条判据，才不会有一处认得 outline.json 而另一处不认得。
    """
    from app.services.world_bible.assets import (
        ORIGIN_AGENT_WRITE,
        baseline_before_overwrite,
    )

    try:
        name = baseline_before_overwrite(
            project_path, resolved, origin=ORIGIN_AGENT_WRITE
        )
    except OSError as e:
        raise BaselineUnavailable(
            f"未改动 {display}：它是作者资产，而覆盖之前那一份基线存不下（{e}）。"
            "作者的原稿只有一次，不能在没有退路时被整份盖掉 —— "
            "请先确认磁盘可写，再重试这次修改。"
        ) from e
    return name or ""


def _asset_adoption_guard(
    project_path: Path, resolved: Path, old_text: str, new_text: str, display: str
) -> None:
    """通用写盘口改作者资产时，**不许顺手把未打标的条目写成已采纳**。会就抛。

    为什么这道防线在这儿而不是只在 `edit_world_bible` 里：那个工具有自己的字段白名单
    （`fill.SYSTEM_FIELDS` 把 `adoption` 挡在门外），而 `write_file` / `edit_file` /
    `json_edit` 是**整份文本级**的口子 —— 它们能写盘上任何一格。只封一条路，
    模型换一条路就绕过去了；而且模型真的会去走那些口子（2026-10-30 现跑：作者那 3 条
    主会话的 282 次读写调用里，15 次打在 `.novelai/.../l1_index` 上且全部 `success=True`
    —— 射程内没有一条资产，但那个伸手的方向是清楚的）。

    位置在**任何副作用之前**（契约 35）：被拒的这次写入连基线都不该留 —— 留一份基线
    等于在 `.history` 里记一笔"AI 改过这一格"，而它一个字都没改；那种假记录会让
    改动卡上多出一条没人做过的事，比不拦更糟。
    """
    from app.services.world_bible.assets import adoption_flip_reason

    reason = adoption_flip_reason(project_path, resolved, old_text, new_text)
    if reason:
        raise AdoptionRejected(f"未改动 {display}：{reason}")


def _note_nonchapter_change(
    project_path: Path,
    target: Path,
    chapter_no: Optional[int],
    existed: bool,
    old_content: str,
    new_content: str,
    source_tool: str,
    baseline: str = "",
) -> None:
    """**落盘成功之后**记一笔「AI 改了非章节的记账文件」（护栏的前置数据，§6.6 R5）。

    与 `_note_chapter_change` 是一对按对象分叉的账：作品正文进改动账本（作者逐处可退回），
    Agent 自己的记账文件进事件流（没有"退回"这一说，只有基线可复原）。两条都写在这里
    而不是散在两个写盘流程里，判据同源。

    - 章节正文不记 —— 它走另一本账；
    - 已有文件却一字未改的重写不记 —— 那不是"AI 动了设定"，是空转，会把统计灌满。

    为什么不在写盘之前记：埋点跑一次管不了"落没落盘"，那要到 `os.replace` 成功才知道。
    一次失败的写入留下一条"AI 改过设定"，比什么都不记更糟 —— 护栏将来会依据
    一条根本没发生的变化去拦人（`json_edit` 的 `_save_json` 同理，埋点也在写盘之后）。
    """
    if chapter_no is not None:
        return
    if existed and old_content == new_content:
        return
    from app.langgraph_agent.event_log import note_nonchapter_write

    note_nonchapter_write(project_path, target, source_tool, baseline=baseline)


def _punctuation_only_guard(
    chapter_no: Optional[int],
    existed: bool,
    old_content: str,
    new_content: str,
) -> Optional[str]:
    """整次改动只是在换标点形状 ⇒ 交回拒写的那句话；否则 None（放行）。

    作者定形（2026-11-11）：「我更希望 agent 不要用来处理标点符号这种浪费资源的事情，
    标点符号的格式交给编辑器来」。取证见 `punctuation.py` 模块头 —— 一轮里 agent 先用弯引号
    插入一段对话，十六秒后自己发现"与本章不一致"，再发一次 `edit_file` 把十行改回直引号：
    两次落盘加一段推理，换来 10 处"只差引号"的未处置改动。那是拿模型做一次确定性遍历。

    **射程与记账完全一致**：章节文件、已存在、两侧都过 `body_of`。三处判据只要有一处
    与 `_note_chapter_change` 漂开，就会出现"这道闸门管的文件那本账不管"（或反过来）
    这类没人能解释的组合。

    **判在留底之前** —— 与 v1.27 那道粒度闸门同一条纪律：被拒的这次写入不该在
    `chapter_versions/` 里多出一份"改前那一版"，也不该进账本、不该进事件流。
    留了底就等于宣布"有一次改动发生过"，而盘上什么都没有。

    **只拒"整次都在换标点"**：混合改动照落。闸门不许去"替模型把标点还原"—— 那是机器
    替作者决定模型写了什么，顺带把"落盘的差异精确等于它盖掉的那几段"这条不变量弄坏
    （记账单位见 `chapter_proposal.record_landed_change`）。
    """
    if chapter_no is None or not existed:
        return None

    from app.services.chapter.chapter_text import body_of
    from app.services.chapter.punctuation import (
        PUNCTUATION_ONLY_REFUSAL,
        change_is_punctuation_only,
    )

    if not change_is_punctuation_only(body_of(old_content), body_of(new_content)):
        return None
    logger.info(f"🚫 {chapter_no} 这一次只是换标点形状，闸门拒写（标点归编辑器管）")
    return PUNCTUATION_ONLY_REFUSAL


def _backup_before_landing(
    project_path: Path, chapter_no: int, old_content: str, source: str
) -> None:
    """AI 落盘前保下"它要盖掉的那一版"——**同一轮同一章只保第一次**。

    为什么要这一层：agent 的自检循环会在一轮里把同一章重写几次到十几次（实测 108 秒
    落 12 版），每次都先存一份"被盖掉的旧稿"，而那些中间版**没有读者** ——
    整任务撤回的落点取本轮最早那一版，逐处退回读改动账本里的 hunk，两条路都不碰它们。
    可它们每版都占一个里程碑名额（那一档不做时间衰减），挤掉的恰恰是
    "作者某次处置之前的保护版"。

    为什么判据不住在这里而在版本管理器：归属那对字段是它写的
    （`has_pre_landing_backup_for_turn`），而"哪一版属于哪一轮"全仓只许有一个解释者
    （`tests/test_module_imports.py::test_attribution_has_exactly_one_reader`）。
    这里只决定**什么时候不去打扰它**，不自己读那两个键。

    为什么两个写盘点共用这一个函数：`write_file`（整章覆盖）与 `edit_file`（局部替换）
    存的是同一种东西。各自写一遍"先查再存"就会漂开，漏掉一种的表现是
    "那一族的去重悄悄不生效" —— 没有报错，只是名额继续被灌。
    """
    from app.novel_services.data.chapter_version_manager import ChapterVersionManager
    from app.services.chapter.chapter_identity import format_id

    session_id, turn_seq = _current_attribution()
    chapter_id = format_id(chapter_no)
    manager = ChapterVersionManager(project_path)
    if manager.has_pre_landing_backup_for_turn(chapter_id, session_id, turn_seq):
        logger.debug(f"♻️ {chapter_id} 本轮已保过动手前那一版，跳过这次重复快照")
        return
    manager.save_version(
        chapter_id=chapter_id,
        content=old_content,
        source=source,
        session_id=session_id,
        turn_seq=turn_seq,
    )


# ==================== 已落盘改动的记账（原审阅闸门） ====================


def _note_chapter_change(
    project_path: Path,
    chapter_no: Optional[int],
    existed: bool,
    old_content: str,
    new_content: str,
    source_tool: str,
) -> str:
    """**落盘成功之后**记一笔「AI 把这一章的正文改成了现在这样」——改动账本唯一的数据源。

    返回该追加到**写正文回执尾部**的那句话（无事可说时是空串）：这一轮写进去的改动里
    有几句正是作者退回过的那一处（`revert_recurrence_note`）。为什么这句必须挂在写这一侧
    而不是只住在每轮都在的台账段里，写在 `chapter_proposal.py` 那段的开头 —— 一句话:
    **重提的那一刻，读侧那三处信号恰好全部静音**。

    这里原先是一道**拦截**的闸门：改动登记成提案、磁盘一字不动，返回 ToolResult 让调用方
    原地退出。2026-11-10 翻面 —— 改动照常落盘，本函数只记账。翻的理由，以及"账上的 hunk
    方向为什么现在是反的（`old` 装 AI 改成的、`new` 装退回目标）"，都写在
    `chapter_proposal.py` 模块头，那里才是判据的产地；本函数不重复解释，只负责时机与射程。

    三种情形不记：
      - 不是章节文件（`chapter_no is None`）—— 那是 Agent 的账本，走 `_note_nonchapter_change`；
      - 新建的一章 —— 没有"改前的那一版"，记一条"从无到有"是假账。新章的存在由章节列表、
        版本快照的 `created` 与任务改动卡（`kind = new_chapter`）说话，作者看得见，不需要账。
      - 剥掉 H1 之后正文一字未变 —— 动的只是标题行或空行，那是结构不是内容。
        旧语义在这里必须拦，否则"write_file 漏了 # 标题 → 用 edit_file 补"这条护栏会原地
        打转；新语义不拦了，但也**不该记账** —— 作者会看到一处"AI 改了正文"而正文一个字
        没变。标题本身要改走 PUT /chapters/rename，永远不进这本账（两侧都过 `body_of`）。

    归属必须在调用处（工具调用内、还在轮次之中）现取，不能等作者点"退回"时现读：
    处置是一次独立的 HTTP 请求，那一刻不在任何轮次里，现读要么空、要么撞上另一个正在跑的
    Agent 的轮次 —— 把作者的点击记到别人那轮头上。这份归属随后由处置端点透传给版本快照。

    ⚠️ 记账失败**绝不许影响这次写入**。改动已经在盘上了，那是既成事实；一次写账的异常
    （目录权限、磁盘满）若把工具结果翻成"写入失败"，模型会去重试一次根本没必要的整章覆盖。
    少一条账的代价只是"作者少看一处可退回的提示"，多一次覆盖写的代价是盖掉作者刚敲的字。
    """
    if chapter_no is None or not existed:
        return ""

    from app.services.chapter.chapter_proposal import (
        ChapterProposalStore,
        revert_recurrence_note,
    )
    from app.services.chapter.chapter_text import body_of

    old_body, new_body = body_of(old_content), body_of(new_content)
    if old_body == new_body:
        return ""

    session_id, turn_seq = _current_attribution()
    try:
        proposal = ChapterProposalStore(project_path).record_landed_change(
            chapter_no,
            prev_body=old_body,
            landed_body=new_body,
            source_tool=source_tool,
            session_id=session_id,
            turn_seq=turn_seq,
        )
        # 那句话跟记账同一条 try：它是这次写入的**附言**，不是第二道闸门。
        # 算不出来就安静地过去 —— 一次失败的附言把已经落盘的整章改写翻成"写入失败"，
        # 代价是模型去重试一次根本没必要的整章覆盖（上面那条纪律同一个理由）。
        return revert_recurrence_note(project_path, chapter_no, proposal)
    except Exception as e:  # noqa: BLE001 — 既成事实不许被一次记账失败推翻
        logger.warning(f"⚠️ 章节改动记账失败（正文已落盘，不受影响）: {chapter_no} ({e})")
        return ""

def _get_project_path() -> Optional[Path]:
    """本次工具调用所属作品的路径（运行中取 RunContext，否则取当前打开的项目）"""
    try:
        from app.langgraph_agent.run_context import current_project_path
        return current_project_path()
    except Exception as e:
        logger.error(f"获取项目路径失败: {e}")
    return None


def _current_attribution() -> Tuple[Optional[str], Optional[int]]:
    """本次工具调用的归属 (session_id, turn_seq)；不在 Agent 运行内则 (None, None)。

    惰性 import 与 `_get_project_path` 同一条理由：工具层是底座，运行上下文建在它之上，
    模块级互相引用会成环。轮号的权威也不在这里 —— 见 `run_context.current_attribution`
    的说明，那一个入口同时供提案层与版本层，避免同一件事长出两种口径。
    """
    try:
        from app.langgraph_agent.run_context import current_attribution
        return current_attribution()
    except Exception:  # noqa: BLE001
        # 归属只是少一份元数据，不该让一次正常的写入失败
        return None, None


# ═══════════════════════════════════════════════════════════
# refs/ 白名单映射 — Agent 只读访问后端知识库
# ═══════════════════════════════════════════════════════════
# 设计（对齐 Claude Code skills 机制）：
#   refs/<file>  → backend/app/langgraph_agent/data/writing_references/  (MD 写作参考)
#   rules/<file> → backend/app/data/writing_rules/                     (JSON 写作规则)
# 两个目录为后端内置知识库（只读），不进入作品目录，单一事实源、更新即生效。
# LLM 通过 read_file("refs/xxx.md") / read_file("rules/xxx.json") 按需拉取。

# 后端代码根目录（app/tools/atomic/ → backend/app/）
_BACKEND_APP_DIR = Path(__file__).resolve().parent.parent.parent

REFS_DIRS = {
    "refs": _BACKEND_APP_DIR / "langgraph_agent" / "data" / "writing_references",
    "rules": _BACKEND_APP_DIR / "data" / "writing_rules",
}


def _resolve_refs_path(file_path: str) -> Optional[Path]:
    """解析 refs/ 或 rules/ 前缀路径为后端知识库文件路径

    Args:
        file_path: 如 "refs/hooks-chapter.md" 或 "rules/show_dont_tell.json"

    Returns:
        解析后的绝对路径；前缀不匹配或越界返回 None
    """
    for prefix, base_dir in REFS_DIRS.items():
        if file_path.startswith(prefix + "/"):
            rel = file_path[len(prefix) + 1:]
            resolved = (base_dir / rel).resolve()
            try:
                resolved.relative_to(base_dir.resolve())
            except ValueError:
                logger.warning(f"refs 路径越界: {file_path}")
                return None
            return resolved
    return None


def _resolve_safe_path(project_path: Path, file_path: str) -> Path:
    """解析文件路径并验证在可访问范围内

    优先匹配 refs/rules 白名单（后端知识库，只读）；
    否则解析到作品目录内。
    """
    refs_path = _resolve_refs_path(file_path)
    if refs_path is not None:
        return refs_path

    resolved = (project_path / file_path).resolve()
    try:
        resolved.relative_to(project_path.resolve())
    except ValueError:
        raise ValueError(f"路径越界: {file_path} → {resolved} 超出项目目录 {project_path.resolve()}")
    return resolved


#: 「refs/rules 只读」这句话的唯一产地。三个写盘点共用它（`write_file`、`edit_file`、
#: `json_edit`）—— 以前只有 `json_edit` 拦得住，另两个直接改得动安装目录里的内置知识库，
#: 而 `_resolve_safe_path` 的头注释和 `json_edit_tool.py:44` 都写着"只读白名单"：
#: 注释声称的约束没有代码背书，一次工具调用就能改掉所有作品共用的写作规则。
REFS_READONLY_REASON = (
    "refs/rules 是后端内置知识库，对所有作品共享，工具只能读不能改。"
    "要调整写作规则请改这套代码里的文件（那是发版动作，不是运行时的作者资产）；"
    "作者自己的设定与笔记写在作品目录里（如 .novelai/world_bible/**、tracking/**）。"
)


def _refs_write_guard(file_path: str) -> Optional[str]:
    """这个路径落在 refs/ 或 rules/ 白名单里 ⇒ 返回拒写的理由，否则 None。

    判据只看前缀（与 `_resolve_refs_path` 同一套名字），**不看文件是否存在**：
    `write_file` 允许写新文件，若在解析之后再判，`resolved.parent.mkdir(parents=True)`
    已经先在安装目录里把空目录建出来了。
    """
    if _resolve_refs_path(file_path) is not None:
        return REFS_READONLY_REASON
    return None


#: 「派生层只可由正文重算」这句话的产地。以前只有 `json_edit` 拦得住
#: （`json_edit_tool._protected_write_reason`），`write_file`/`edit_file` 实测改得动
#: `.novelai/indexes/l1_index/*.json` 与 `.novelai/chapters.json`，都回 success=True。
#: 危害不是"盘上多了脏文件"：账本、图谱、圣经候选都是 L1 的投影，
#: 手改那一格 `story_state.characters`，`read_story_state` 立刻把它当真（实测角色 10→11）
#: —— **一次工具调用就能造出一条作者从没写过的剧情**，而模型接下来是照着它写的。
#: 与 `REFS_READONLY_REASON` 同一条律：一句话三个写盘点共用，不许有两套话术。
INDEXES_READONLY_REASON = (
    "indexes/ 下全是**派生索引**，只能由章节正文重新提取生成，工具不能直接改。"
    "要改剧情请改章节正文，然后调 extract_chapter_l1 重建这一章的索引"
    "（正文写盘本身就会自动调度一次刷新）。"
)
CHAPTERS_MANIFEST_READONLY_REASON = (
    "chapters.json 是章节顺序与编号发放的唯一入口，工具不许直接写。"
    "新建用 create_chapter（它发号）、调整顺序用 move_chapter、删除走章节删除接口 —— "
    "绕过它写文件能把已用过的编号塞回去，「编号永不复用」这条身份前提就破了。"
)


def _derived_write_guard(resolved: Path, project_path: Path) -> Optional[str]:
    """这个文件是派生工件 / 章节清单吗？是 ⇒ 返回拒写的理由，否则 None。

    判据是"落在哪个目录下 / 是不是那个文件"（与 `StorageConfig.get_indexes_dir`、
    `get_chapters_manifest_path` 比），不是路径字符串里含不含 `indexes` —— 后者在作品名
    本身带这几个字时会误判，也与 `_chapter_write_gate` 那套"按身份判、不按名字猜"的立场相反。

    ⚠️ 必须在 `mkdir` 与任何写盘动作**之前**判（与 `_refs_write_guard` 同一位置理由）；
    两个锚都取 `create=False` —— 一道拦写的闸门自己不许先把目录建出来。
    """
    from app.services.summary.storage_config import StorageConfig

    root = Path(project_path).resolve()
    indexes_dir = StorageConfig.get_indexes_dir(root, create=False).resolve()
    try:
        resolved.relative_to(indexes_dir)
    except ValueError:
        pass
    else:
        return INDEXES_READONLY_REASON

    manifest = StorageConfig.get_chapters_manifest_path(root, create=False).resolve()
    if resolved == manifest:
        return CHAPTERS_MANIFEST_READONLY_REASON
    return None


#: 作者地基里那**五份结构化 JSON**：工具不许整份覆盖，也不许当纯文本替换。
#: 这条判据不是新规矩 —— `edit_world_bible` 的自述里早就写着"这是改这几格的唯一正道：
#: 不要再用 write_file / json_edit 直接改那几个 JSON"，只是**一句话没人执行**（§E6 契约 35
#: 反复处理的那类病）。今天把它变成拦得住的判据，依据是真实流量：这台机器上
#: `nonchapter/write` 落在 world_bible 的 21 次里，**12 次走的是 `write_file`/`edit_file`
#: 整份覆盖**（57%），比两条条目级通路加起来（`edit_world_bible` 8 + `json_edit` 1）还多。
#:
#: 为什么要收：整份覆盖把「哪几条是这次动的」这件事**从数据上抹掉**了。
#: 条目上没有轮次坐标、基线只有整份文件副本、事件里只有落点名 —— 于是作者那条规则
#: 「AI 可以改设定，但要我采纳了才算生效」根本无从执行：一次覆盖同时卷走作者已采纳的
#: 条目与 AI 自建的条目，面板上没有一个对象可以点"采纳"。
#: 而 `edit_world_bible` 那条路认识 schema、会盖 `source=agent` + `adoption=pending`
#: （作者采纳之前 agent 读不到这一条）、会在编造不存在的键时整次拒掉。
#: **粒度收到条目级之后，"撤回这次任务的设定改动"才退化成一个平凡动作**
#: （删掉/停用本轮 AI 建的那几条），不需要整份还原、也不受基线名额赛跑的影响。
#:
#: ⚠️ `.md` 手稿**不在这一刀里**：它没有条目级通路（`json_edit` 只收 `.json`，
#: `edit_world_bible` 只写那五个模块），禁掉等于禁绝 AI 写手稿 —— 那是个未定形的产品决定
#: （手稿压根没有"采纳"这一格，实测被写了 5 次）。登记为缺口，不动判据。
#: ⚠️ `json_edit` 这一刀**也没动它**：它是那条自述里同样被点名不要用的工具，但它今天仍是
#: 某些非条目字段（比如画布的色签）唯一的通路。收它之前要先确认收完不留死路。
ASSET_JSON_ENTRY_LEVEL_ONLY_REASON = (
    "world_bible 那五份 JSON（outline / characters / conflicts / foreshadowing / worldbuilding）"
    "是**作者的地基**，工具不许整份覆盖，也不许当纯文本替换。\n"
    "   改它们请走条目级通路 `edit_world_bible`："
    "`module` 点分区、`action` ∈ create（新建条目）/ fill（只往空着的位置补内容）/ "
    "propose（对作者已经填过的格子提一条**待采纳的改法**）/ "
    "delete（删掉 agent 自己建过的条目）、`entries` 带条目数组；"
    "worldbuilding 与 outline 有两类以上条目，必须点名 `collection`"
    "（outline 是 events / edges / groups / threads）。\n"
    "   为什么只许这条路：它才认识 schema（你编的键系统读不回来时它会整次拒掉），"
    "也才给新建的条目盖 `source=agent` + `adoption=pending` —— 那一条**在作者采纳之前"
    "agent 读不到**，这正是「作者不采纳就是无效设定」的兑现方式。\n"
    "   要改作者填过的内容：用 `action=propose`。它**当场不改条目的字** —— 改法寄存在那条上"
    "等作者定夺，他采纳才替换，他不采纳就等于你没提过（你下一次读到的仍是作者那一版）。"
    "别为了绕开这条判据去用 `json_edit` 改原文：那一格的内容作者一眼就看到，"
    "而它套不进身份字段与系统登记的字段。"
)


def _asset_json_write_guard(project_path: Path, resolved: Path) -> Optional[str]:
    """落点是作者地基那五份结构化 JSON 吗？是 ⇒ 返回拒写理由（指路条目级通路）。

    判据不自己拼路径、不比对文件名字符串 —— 用 `assets.asset_module_for`，那是**写侧防线
    本来就在用的那个绝对路径入口**（与留底、采纳态、读回口问的是同一条问题），
    它往下走射程的唯一判据本体。在这里另起一条 `module_from_relative_path` 会当场撞上
    `test_asset_changes` 那条"射程只有一个判据"的封条，而那不是封条的问题。
    判在 `exists()` 之前，理由与 `_derived_write_guard` 同一句：
    对受保护的路径回一句"文件不存在"，模型会当成"那我先建一个"再试一次。

    ⚠️ 认的是**模块**而不是"world_bible 目录下的一切"：`.md` 手稿与 `meta.json`
    都不在这条判据里（前者无条目级通路、后者不是 agent 的素材），
    误收的代价是把 AI 逼进一条无路可走的死角，而那比不拦更糟。
    """
    from app.services.world_bible.assets import asset_module_for

    if asset_module_for(project_path, resolved) is None:
        return None
    return ASSET_JSON_ENTRY_LEVEL_ONLY_REASON


def _write_boundary_guard(project_path: Path, file_path: str, resolved: Path) -> Optional[str]:
    """每个写盘动作都要问一次的那道边界：这个路径工具写得吗？写不得 ⇒ 返回理由。

    分成三支是三件不同的事，共用同一个入口才只有一个产地：
    · `refs/`·`rules/` 是**所有作品共享的安装目录**（判前缀，判在 mkdir 之前）；
    · `.novelai/indexes/**` 与 `chapters.json` 是**这一本书的派生层与身份表**
      （判目录归属，必须判在 exists() 之前 —— 对受保护的路径回一句"文件不存在"，
       模型会当成"那我先建一个"或换个名字再试，而"只能由正文重算"这句话才终结这个问题）。
    · `world_bible/` 那五份结构化 JSON 是**作者的地基**，只许条目级改法
      （判模块归属，见 `_asset_json_write_guard`；那条自述早就存在，这一支把它变成判据）。

    ⚠️ 一句话只有一个产地：`write_file` / `edit_file` 直接调这一处，`json_edit` 经
    `_protected_write_reason` 复用前两支的理由（同一批函数，不是抄一份话术）。
    上一口刚立的那条律在这里同样成立：一句话分给两个人说，就会有第三个人忘了说
    —— 实测改造前 `json_edit` 拦得住而另两个直接改得动，且改了之后账本当真。

    ⚠️ **第三支刻意只圈住两个点**：`json_edit` 今天仍是"往画布色签那一类非条目字段写一笔"
    的唯一通路（真实流量里它对 world_bible 只出现过 1 次，而整份覆盖那 7 次全在
    `write_file`/`edit_file` 手上）。把它一起关掉等于封掉那条唯一的活路，
    而这一刀的射程是**整份覆盖**，不是"通用 JSON 编辑"。
    """
    return (
        _refs_write_guard(file_path)
        or _derived_write_guard(resolved, project_path)
        or _asset_json_write_guard(project_path, resolved)
    )


def _craft_loading_reminder(chapter_no: Optional[int], *, writing_chapter: bool) -> str:
    """写正文回执尾部该追加的「本轮读没读过写作规则」提醒；不需要提醒时为空串。

    状态不新建 —— 从当前运行的事件流现折（理由见
    `app/services/craft/loading.py` 文件头，与 `capability_tools._active_capability_ids()`
    同形）。拿不到事件流或折不出轮次边界时返回空串：**不知道就不说**，
    不把"读不出的那块"静默补成"没读过"（`services/analytics/decisions.py` 的同一纪律）。
    """
    if not writing_chapter:
        return ""
    try:
        from app.langgraph_agent.event_log import get_current_event_log
        from app.services.craft.loading import load_reminder

        log = get_current_event_log()
        if log is None:
            return ""
        # 只扫尾部（有界 2 MB）：会话事件流是单个 append-only 文件，实测最大 12 MB，
        # 而这句话每一次写正文都要问一遍 —— 全量扫的代价随会话长度单调涨。
        return load_reminder(
            log.tail_events(), REFS_DIRS["rules"], chapter_no,
            writing_chapter=True,
        )
    except Exception as e:  # noqa: BLE001
        logger.warning(f"⚠️ 工艺料装载提醒取不到（这次不提，不猜）: {e}")
        return ""


def _display_rel_path(project_path: Path, resolved: Path) -> str:
    """显示用相对路径：项目内相对项目根，refs/rules 后端文件相对自身"""
    try:
        return resolved.relative_to(project_path).as_posix()
    except ValueError:
        return str(resolved)


# ==================== glob / grep 共用的搜索根 ====================


def _search_base(project_path: Path, resolved: Path) -> Path:
    """resolved 归属于哪个根：某个后端知识库目录，否则作品根。"""
    for base_dir in REFS_DIRS.values():
        root = base_dir.resolve()
        try:
            resolved.relative_to(root)
            return root
        except ValueError:
            continue
    return project_path


def _resolve_search_dir(project_path: Path, path: str) -> Tuple[Path, Path]:
    """解析搜索目录，并连带返回它的**归属根**。

    归属根是给"屏蔽隐藏路径"和"换算相对路径"这两处判据用的：它们的基准都必须从
    这个根起算，不能从绝对路径的祖级起算（见 _is_visible）。

    裸的 "refs" / "rules" 也认成搜索目录。_resolve_refs_path 服务于 read_file、
    要求带上子路径，所以 glob(path="refs") 在旧实现里会落到作品目录下并不存在的
    refs/，模型规规矩矩照着白名单查一次，拿到的却是一句"这里没有文件"。
    """
    stripped = (path or ".").strip() or "."
    if stripped in (".", "./"):
        return project_path, project_path

    for name, base_dir in REFS_DIRS.items():
        if stripped == name:
            root = base_dir.resolve()
            return root, root

    resolved = _resolve_safe_path(project_path, stripped)  # 越界仍抛 ValueError
    return resolved, _search_base(project_path, resolved)


def _is_visible(base: Path, target: Path) -> bool:
    """target 是否在 base 之下、且那一段相对路径里没有隐藏项。

    旧写法是 `any(p.startswith('.') for p in target.parts)`，拿的是整条**绝对**路径。
    作品根目录本身就住在 ~/.novelai/projects/ 下（app/core/paths.py::PROJECTS_ROOT），
    祖路径里的 .novelai 会被一起数进来，于是任何一次查找都"命中隐藏路径"、结果整批
    丢弃 —— glob 与 grep 在每一部真实作品里都只回 0 条，而且回的是 success=True
    加一句"找到 0 个匹配文件"，模型便据此断定"作者没写过这一章"。

    要屏蔽的从来是作品目录**内部**的 .novelai/ 记账区。意图没变，只是基准挪对了。
    """
    try:
        rel = target.relative_to(base)
    except ValueError:
        return False
    return not any(part.startswith(".") for part in rel.parts)


# ==================== glob ====================

async def _glob_fn(
    pattern: str = "",
    path: str = ".",
) -> ToolResult:
    """按 glob 模式查找文件

    Args:
        pattern: glob 模式（如 "**/*.md", "chapters/chapter_*.md"）
        path: 搜索起始目录（相对于项目根目录）
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    pat = (pattern or "").strip()
    if not pat:
        return ToolResult(
            success=False,
            error="pattern 不能为空。找全部章节用 pattern='chapters/chapter_*.md'。",
        )
    if pat.startswith("/") or pat.startswith("~"):
        # pathlib 对绝对模式直接抛 NotImplementedError，那句话是写给开发者的、
        # 模型看了不知道该怎么改；这里换成可执行的指令。
        return ToolResult(
            success=False,
            error=f"pattern 是相对 path 的模式，不能是绝对路径（收到 '{pat}'）。把目录挪到 path 参数里。",
        )

    try:
        search_dir, base = _resolve_search_dir(project_path, path)
    except ValueError as e:
        return ToolResult(success=False, error=str(e))

    if not search_dir.is_dir():
        # 与"没有匹配"分开报：前者是路径写错了，后者才需要换 pattern。
        # 混成一句"找到 0 个"，模型会以为那目录下真的没东西。
        return ToolResult(
            success=False,
            error=f"搜索目录不存在: {path}。作品正文在 chapters/ 下。",
        )

    try:
        matches = sorted(search_dir.glob(pat))
    except (NotImplementedError, ValueError) as e:
        return ToolResult(success=False, error=f"glob 模式无效: {pat} → {e}")

    files = [m for m in matches if m.is_file() and _is_visible(base, m)]
    rel_paths = [_display_rel_path(project_path, f) for f in files]

    if not rel_paths:
        return ToolResult(
            success=True,
            data={"matches": [], "count": 0},
            message=(
                f"没有文件匹配 '{pat}'（该目录下共扫到 {len(matches)} 个路径）。"
                "章节文件名形如 chapters/chapter_00005_标题.md —— 编号五位补零、"
                "后面还接标题，所以 chapter_5.md、chapter_00005.md 都匹配不上。"
                "这只代表没匹配上，不代表作品里没有相应内容。"
            ),
        )

    return ToolResult(
        success=True,
        data={"matches": rel_paths, "count": len(rel_paths)},
        # message 只报数，路径由 `tool_runner` 从 data.matches 整条渲染。
        # 以前这里还枚举前 20 条，于是**同一批路径在同一段文本里出现两遍**、
        # 第 21 条之后又只出现一遍 —— 模型得自己去重，还得推断"重复的那 20 条
        # 和后面那些是不是同一个东西"。grep 一直是"在 N 处找到" + 明细只走 data，
        # 这条与它对齐：一份数据一条通道。
        message=f"找到 {len(rel_paths)} 个匹配文件",
    )


# ==================== grep ====================

async def _grep_fn(
    pattern: str = "",
    path: str = ".",
    glob_pattern: str = "**/*.md",
    max_matches: int = 50,
    case_sensitive: bool = False,
) -> ToolResult:
    """在文件中搜索文本模式

    Args:
        pattern: 搜索模式（支持正则表达式）
        path: 搜索起始目录
        glob_pattern: 文件名过滤
        max_matches: 最大返回结果数
        case_sensitive: 是否区分大小写
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    if not pattern:
        return ToolResult(success=False, error="pattern 参数为必需")

    if max_matches < 1:
        # 传 0 或负数不会报错，只会让内层循环在第一条命中上就 break：返回 1 条、
        # 却回报 success=True + "在 1 处找到匹配"。那是一个看起来完整的假答案。
        return ToolResult(
            success=False,
            error=f"max_matches 至少为 1（收到 {max_matches}）。想要更少结果就传 1，不要用 0。",
        )

    file_pat = (glob_pattern or "").strip()
    if not file_pat:
        return ToolResult(success=False, error="glob_pattern 不能为空。全部章节用 '**/*.md'。")
    if file_pat.startswith("/") or file_pat.startswith("~"):
        return ToolResult(
            success=False,
            error=f"glob_pattern 是相对 path 的模式，不能是绝对路径（收到 '{file_pat}'）。把目录挪到 path 参数里。",
        )

    try:
        import re as _re
        search_dir, base = _resolve_search_dir(project_path, path)
    except ValueError as e:
        return ToolResult(success=False, error=str(e))

    if not search_dir.is_dir():
        return ToolResult(
            success=False,
            error=f"搜索目录不存在: {path}。作品正文在 chapters/ 下。",
        )

    try:
        flags = 0 if case_sensitive else _re.IGNORECASE
        try:
            regex = _re.compile(pattern, flags)
        except _re.error as e:
            return ToolResult(success=False, error=f"正则表达式无效: {e}")

        try:
            candidates = sorted(search_dir.glob(file_pat))
        except (NotImplementedError, ValueError) as e:
            return ToolResult(success=False, error=f"glob_pattern 无效: {file_pat} → {e}")

        results = []
        scanned = 0
        for file_path in candidates:
            if not (file_path.is_file() and _is_visible(base, file_path)):
                continue
            scanned += 1
            try:
                content = file_path.read_text(encoding="utf-8")
            except Exception:
                continue

            for line_no, line in enumerate(content.splitlines(), 1):
                if regex.search(line):
                    results.append({
                        "file": _display_rel_path(project_path, file_path),
                        "line": line_no,
                        "content": line.strip()[:200],
                    })
                    if len(results) >= max_matches:
                        break
            if len(results) >= max_matches:
                break

        if not results:
            # 说清"扫了 N 个文件都没这句"和"一个文件都没扫到"是两回事：
            # 只有前者才能让模型放心地断定正文里确实没有该内容。
            if not scanned:
                detail = (
                    f"没有任何文件匹配 glob_pattern='{file_pat}'，本次一个字都没读。"
                )
            else:
                detail = f"已完整搜索 {scanned} 个文件。"
                # 这里曾经补过一句「另有 N 份待审提案尚未写入正文，搜不到不等于书里没有」。
                # 改动现在当场落盘、正文即全部真相，那句话只剩误导：它会让模型对一次
                # 干净的"全书都没有"再多绕一圈。
            return ToolResult(
                success=True,
                data={"matches": [], "count": 0},
                message=f"'{pattern}' 无匹配。{detail}",
            )

        # 撞上上限时**必须自我申报**。`count` 是"我收集到多少条"，不是"全书有多少处"：
        # 不写这一句，"在 50 处找到"会被读成"一共就 50 处"，而真实命中可能上百。
        # 这与 glob 曾经"返回 0 条 + success=True"是同一类病 —— 对不完整的结果
        # 给出完整的口吻。
        hit_cap = len(results) >= max_matches
        cap_note = (
            f"（已达 max_matches={max_matches} 上限并停止扫描，后面还有文件没看过，"
            f"这不是全部。要更全就调大 max_matches，要更省就收窄 pattern 或把 path 指到具体目录。）"
            if hit_cap
            else ""
        )
        return ToolResult(
            success=True,
            data={"matches": results, "count": len(results)},
            message=f"在 {len(results)} 处找到 '{pattern}' 的匹配{cap_note}",
        )
    except ValueError as e:
        return ToolResult(success=False, error=str(e))
    except Exception as e:
        logger.error(f"grep 执行失败: {e}")
        return ToolResult(success=False, error=f"grep 失败: {e}")


# ==================== read_file ====================

async def _read_file_fn(
    file_path: str = "",
    offset: int = 1,
    limit: int = 500,
) -> ToolResult:
    """读取文件内容

    对章节文件（chapters/chapter_*.md）自动提取标题和字数。
    对 L1 索引文件（.novelai/indexes/l1_index/*.json）直接返回解析后的内容。

    Args:
        file_path: 相对于项目根目录的文件路径
        offset: 起始行号（1-based）
        limit: 最大读取行数
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    if not file_path:
        return ToolResult(success=False, error="file_path 参数为必需")

    try:
        resolved = _resolve_safe_path(project_path, file_path)

        if not resolved.exists():
            return ToolResult(success=False, error=f"文件不存在: {file_path}")

        if resolved.is_dir():
            # 目录：列出内容
            items = sorted(resolved.iterdir())
            try:
                visible = [i.relative_to(project_path).as_posix() for i in items
                           if not i.name.startswith('.')]
            except ValueError:
                # refs/rules 后端目录：相对于自身显示
                visible = [i.name for i in items if not i.name.startswith('.')]
            file_list = "\n".join(f"  {v}" for v in visible[:50])
            if len(visible) > 50:
                file_list += f"\n  ... 还有 {len(visible) - 50} 项"
            return ToolResult(
                success=True,
                data={"type": "directory", "items": visible, "count": len(visible)},
                message=f"目录 {file_path}，共 {len(visible)} 项:\n{file_list}",
            )

        # 文件：读取内容
        content = resolved.read_text(encoding="utf-8")
        lines = content.splitlines()

        # 行范围处理
        total_lines = len(lines)
        start = max(0, offset - 1)
        end = min(total_lines, start + limit)
        selected = lines[start:end]

        result_text = "\n".join(selected)
        truncated = end < total_lines

        # 对章节文件自动提取元数据
        extra = {}
        review_note = ""
        # 判据与写入侧同一个：位于 chapters/ 下且文件名能反解出编号。
        # 原先用 `"chapters/chapter_" in str(resolved)`，会把 mychapters/chapter_x.md、
        # chapters/chapter_backup/… 也算成章节，给非章节文件加段落号、注入假标题。
        chapter_no = _chapter_no_of(resolved)
        if chapter_no is not None:
            from app.novel_services import chapter_utils
            from app.services.chapter.chapter_identity import format_id
            from app.services.chapter.chapter_proposal import (
                pending_review_note,
                rejected_review_note,
            )
            from app.services.chapter.chapter_text import count_words

            entry = chapter_utils.get_chapter(project_path, chapter_no)
            title_match = re.match(r'^#\s+(.+)$', content.strip())
            extra["chapter_id"] = format_id(chapter_no)
            extra["chapter_no"] = chapter_no
            # order 现算：它是"这本现在第几章"，不是身份，删过章就和编号不相等
            extra["display_order"] = entry.order if entry else None
            extra["title"] = title_match.group(1).strip() if title_match else "(无标题)"
            extra["word_count"] = count_words(content)
            extra["line_count"] = total_lines
            extra["is_chapter"] = True

            # 这一章还压着**未处置**的 AI 改动时要说一句：改动此刻已经在正文里，
            # 但作者随时可能逐处退回原文。不说明这一点，模型会把自己刚写进去的文字
            # 当成定稿接着往上盖，而作者一退就把它这一轮的依据抽掉了。
            # 只报状态、不把账目内容混进 content：那条数一旦落成"合并稿"，模型就会
            # 把还没被作者收下的文字当作已经谈定的事实（见 pending_review_note）。
            review_note = pending_review_note(project_path, chapter_no, content)
            # 对称的另一半：**已被作者拒过**的那些处也得说一句，否则"拒过"和"没提过"
            # 在磁盘上完全同形，模型只会原地重提、作者原地再拒（R3）。
            review_note += rejected_review_note(project_path, chapter_no, content)

            # L1 段落坐标：每个段落块首行加 ¶N 前缀（段落号按全文计算，不受行切片影响）
            para_map = _chapter_line_paragraph_map(content)
            annotated = []
            for idx, line in enumerate(selected):
                abs_idx = start + idx
                if abs_idx in para_map:
                    annotated.append(f"¶{para_map[abs_idx]} {line}")
                else:
                    annotated.append(line)
            result_text = "\n".join(annotated)

        # 对 rules/ 写作规则 JSON：提取 content 字段（规则正文），跳过 frontmatter
        if _resolve_refs_path(file_path) is not None and resolved.suffix == ".json":
            try:
                parsed = json.loads(content)
                if isinstance(parsed, dict) and parsed.get("content"):
                    result_text = parsed["content"]
                    truncated = False
            except json.JSONDecodeError:
                pass

        # 对 L1 索引文件：解析 JSON，提取可读摘要
        if _is_l1_index_file(resolved, project_path):
            try:
                parsed = json.loads(content)
                extra["l1_data"] = parsed
                extra["is_l1_index"] = True

                l1_lines = []
                if isinstance(parsed, dict):
                    # 优先从 metadata/tree_data 中提取（L1索引的真实结构）
                    meta = parsed.get("metadata", {})
                    tree = parsed.get("tree_data", {})
                    title = meta.get("chapter_title", parsed.get("title", ""))
                    if title:
                        l1_lines.append(f"章节: {title}")
                    wc = meta.get("word_count")
                    if wc:
                        l1_lines.append(f"字数: {wc}")
                    summary = tree.get("detailed_summary", parsed.get("summary", ""))
                    if summary:
                        l1_lines.append(f"概要: {summary}")
                    events = tree.get("events", parsed.get("events", parsed.get("plot_points", [])))
                    if events:
                        # 这个数对模型念「动作数」，不念「事件数」：大纲里的「一场戏」在 agent 面
                        # 曾被叫作事件，而每章 L1 还有一堆更小的东西（口径见 docs/outline-canvas-guide.md §〇）。
                        l1_lines.append(f"动作数: {len(events)}")
                        for ev in (events if isinstance(events, list) else [])[:5]:
                            if isinstance(ev, dict):
                                l1_lines.append(f"  • {ev.get('description', ev.get('desc', str(ev)))}")
                    conflicts = tree.get("conflicts", parsed.get("conflicts", []))
                    if conflicts:
                        l1_lines.append(f"冲突数: {len(conflicts)}")
                        for c in (conflicts if isinstance(conflicts, list) else [])[:3]:
                            if isinstance(c, dict):
                                l1_lines.append(f"  • [{c.get('type','')}] {c.get('desc','')}")
                    loops = tree.get("open_loops", [])
                    if loops:
                        l1_lines.append(f"活跃伏笔: {len(loops)}条")
                    concepts = tree.get("concepts", [])
                    if concepts:
                        l1_lines.append(f"概念/设定: {len(concepts)}条")

                result_text = "\n".join(l1_lines) if l1_lines else result_text[:3000]
            except json.JSONDecodeError:
                pass

        msg_parts = [f"读取 {file_path}"]
        if truncated:
            msg_parts.append(f"（第{offset}-{end}行/{total_lines}行）")
        else:
            msg_parts.append(f"（共{total_lines}行）")
        if extra.get("title"):
            msg_parts.append(f" | 标题: {extra['title']}")
        if extra.get("word_count"):
            msg_parts.append(f" | {extra['word_count']}字")
        if extra.get("is_l1_index") and result_text:
            msg_parts.append(f"\n{result_text}")
        if review_note:
            msg_parts.append(review_note)

        return ToolResult(
            success=True,
            data={
                "file_path": _display_rel_path(project_path, resolved),
                "content": result_text,
                "line_range": [offset, end],
                "total_lines": total_lines,
                "truncated": truncated,
                **extra,
            },
            message="".join(msg_parts),
        )
    except ValueError as e:
        return ToolResult(success=False, error=str(e))
    except Exception as e:
        logger.error(f"read_file 执行失败: {e}")
        return ToolResult(success=False, error=f"读取文件失败: {e}")


# ==================== write_file ====================

async def _write_file_fn(
    file_path: str = "",
    content: str = "",
    mode: str = "replace",
) -> ToolResult:
    """写入或编辑文件

    Args:
        file_path: 相对于项目根目录的文件路径
        content: 要写入的内容
        mode: "replace"（覆盖）或 "append"（追加）
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    if not file_path:
        return ToolResult(success=False, error="file_path 参数为必需")

    try:
        resolved = _resolve_safe_path(project_path, file_path)

        # 🔥 写边界（知识库只读 + 派生层只可由正文重算）：必须在这之后第一件事
        #    —— 下面的 mkdir 会先在安装目录/派生目录里建出目录来
        reason = _write_boundary_guard(project_path, file_path, resolved)
        if reason is not None:
            return ToolResult(success=False, error=reason)

        existed = resolved.exists()

        # 🔥 章节身份闸门：非法名字 / 凭空造号一律拒写，必须在建目录与写盘之前
        chapter_no = _chapter_write_gate(project_path, resolved, existed)
        from app.services.chapter.chapter_text import count_words

        # 确保父目录存在
        resolved.parent.mkdir(parents=True, exist_ok=True)

        if mode == "append" and existed:
            existing = resolved.read_text(encoding="utf-8")
            content = existing + "\n" + content

        # 🔥 写入边界净化：剥离 read_file 输出的 ¶N 段落坐标（防 LLM 回写污染正文）
        content = _strip_paragraph_markers(content)

        old_content = resolved.read_text(encoding="utf-8") if existed else ""

        # 🔥 标点闸门：整次改动只是在换标点形状 ⇒ 拒写。判在留底之前（理由见函数 docstring）。
        punct_refusal = _punctuation_only_guard(chapter_no, existed, old_content, content)
        if punct_refusal is not None:
            return ToolResult(success=False, error=punct_refusal)

        # 审阅闸门在这里取消了：整章重写照常落盘，改动由下面的 `_note_chapter_change`
        # 记进账本（作者逐处「收下」或「退回原文」）。翻面的理由见 chapter_proposal 模块头。
        # 顺序规矩不变：**改前的那一版必须先落成快照**，账本才能只存差异、不存第二份真相。

        # 🔥 自动备份（章节文件）—— 版本目录按 chapter_id 命名，与文件名里的标题投影无关
        if existed and chapter_no is not None:
            _backup_before_landing(
                project_path, chapter_no, old_content, "pre_write_backup"
            )

        # 🔥 采纳态防线：agent 不能经这个口子把自己提的建议改成"作者已采纳"。
        # 判在基线之前 —— 被拒的这次写入不该在 `.history` 里留下一笔"AI 改过这一格"。
        # 🔥 作者资产基线：AI 整份盖掉大纲/设定之前，盘上那一份先变成可复原的基线。
        # 位置在审阅闸门之后（被拒绝的改动不该吃掉一个基线名额）、原子写入之前
        # （存不下就中止这次覆盖 —— 与章节侧对 save_version 同一立场）。
        try:
            _asset_adoption_guard(
                project_path, resolved, old_content, content, file_path
            )
            baseline = _asset_baseline_before_overwrite(
                project_path, resolved, file_path
            )
        except (AdoptionRejected, BaselineUnavailable) as e:
            return ToolResult(success=False, error=str(e))

        # 🔥 原子写入：先写临时文件再 os.replace，防止写一半崩溃损坏文件
        fd, tmp_path = tempfile.mkstemp(suffix=".tmp", dir=resolved.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(content)
            os.replace(tmp_path, resolved)
        except Exception:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
            raise

        # 落盘成功之后才记账。两本账按对象分叉，判据同源，都收在这对函数里：
        # 章节正文进改动账本（作者逐处可退回），非章节的记账文件进事件流。
        recurrence_note = _note_chapter_change(
            project_path, chapter_no, existed, old_content, content, "write_file"
        )
        _note_nonchapter_change(
            project_path, resolved, chapter_no, existed, old_content, content,
            "write_file", baseline=baseline,
        )

        if chapter_no is not None:
            _register_chapter(project_path, resolved, chapter_no)

        # 🔥 章节写入后调度一次 L1 刷新（fire-and-forget，不阻塞写入）
        # 账本/图谱/圣经候选都是 L1 的投影，索引跟上它们就跟上，没有"记账"这一步
        try:
            if chapter_no is not None:
                from app.novel_services.data.story_state import schedule_auto_update
                schedule_auto_update(project_path, chapter_no, content)
        except Exception as e:
            logger.warning(f"⚠️ 索引刷新调度失败（不影响写入）: {e}")

        # 不在这里产出 diff：改前的原文已经落成快照（章节走 save_version，
        # 作者资产走上面的基线），差异是"两份快照的派生值"，谁要看谁现算
        # （章节侧见 chapter_version_manager.read_diff）。
        # 曾经这里算一份 unified diff 塞进 ToolResult.metadata 再写进会话事件流，
        # 全仓零读者 —— 只写不读的派生物正是我们一直在清理的那一类东西。
        return ToolResult(
            success=True,
            data={
                "file_path": resolved.relative_to(project_path).as_posix(),
                "size": len(content),
                "word_count": count_words(content),
                "mode": mode,
                "action": "update" if existed else "create",
                **_chapter_identity_fields(chapter_no),
            },
            message=(
                f"✅ 已写入 {file_path}（{len(content)}字，{mode}模式）"
                # 重提那句排在装载提醒**之前**：装载提醒的契约是"只许尾部追加"
                # （`test_craft_loading_reminder` 那组钉的就是它一直在那条回执的尾巴上），
                # 新句子往它后面插就等于改了那条契约的形状。
                + recurrence_note
                + _craft_loading_reminder(
                    chapter_no, writing_chapter=chapter_no is not None
                )
            ),
        )
    except ValueError as e:
        return ToolResult(success=False, error=str(e))
    except Exception as e:
        logger.error(f"write_file 执行失败: {e}")
        return ToolResult(success=False, error=f"写入文件失败: {e}")


# ==================== 工具定义 ====================

glob_tool = Tool(
    name="glob",
    description=(
        "按 glob 模式查找文件，返回匹配的文件路径列表。"
        "pattern 是相对 path 的模式（不能带绝对路径），path 是相对作品根目录的起始目录。"
        "典型用法: glob(pattern='chapters/chapter_*.md') 取全部章节文件。"
        "章节文件名形如 chapter_00005_标题.md（编号五位补零 + 标题），"
        "凭章节号猜完整文件名必然落空 —— 用 chapter_*.md 再按编号挑。"
    ),
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(name="pattern", type=ParameterType.STRING,
                      description="glob 模式，如 '**/*.md', 'chapters/chapter_*.md'", required=True),
        ToolParameter(name="path", type=ParameterType.STRING,
                      description="搜索起始目录，相对于项目根目录，默认 '.'", required=False),
    ],
    function=_glob_fn,
)

grep_tool = Tool(
    name="grep",
    description=(
        "在项目文件中搜索文本模式（支持正则），返回匹配的文件、行号和内容。"
        "默认递归搜索全部 .md（含 chapters/ 下的正文）。"
    ),
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(name="pattern", type=ParameterType.STRING,
                      description="搜索模式，支持正则表达式", required=True),
        ToolParameter(name="path", type=ParameterType.STRING,
                      description="搜索目录，默认 '.'", required=False),
        ToolParameter(name="glob_pattern", type=ParameterType.STRING,
                      description="文件名过滤，默认 '**/*.md'", required=False),
        ToolParameter(name="max_matches", type=ParameterType.INTEGER,
                      description="最多收集多少条命中，默认 50；凑满就停止扫描，"
                                  "此时返回的是上限而非全书总数", required=False),
        ToolParameter(name="case_sensitive", type=ParameterType.BOOLEAN,
                      description="区分大小写，默认 false", required=False),
    ],
    function=_grep_fn,
)

read_file_tool = Tool(
    name="read_file",
    description=(
        "读取文件内容。章节文件自动提取标题/字数，L1索引文件自动解析JSON。"
        "目录路径返回文件列表。\n"
        "章节正文的每个段落首行带 ¶N 段号（数的是正文，¶1 = 正文第一段，标题不算段），"
        "它是 edit_file 的 paragraph_index 坐标；改哪一段就顺手从那段抄一句原文当 "
        "paragraph_quote——段号会漂，引文才证明它还是你要改的那一段。"
    ),
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(name="file_path", type=ParameterType.STRING,
                      description="文件路径，相对于项目根目录", required=True),
        ToolParameter(name="offset", type=ParameterType.INTEGER,
                      description="起始行号（1-based），默认 1", required=False),
        ToolParameter(name="limit", type=ParameterType.INTEGER,
                      description="最大读取行数，默认 500", required=False),
    ],
    function=_read_file_fn,
)

write_file_tool = Tool(
    name="write_file",
    description=(
        "写入/编辑文件。章节文件会自动备份旧版本。支持 replace 和 append 模式。\n"
        "**新建章节不要用本工具**：chapters/ 下只能写已登记的章节，新章一律用 "
        "create_chapter —— 编号由 chapters.json 发放，文件名由「编号+标题」投影，"
        "自己拼名字要么写出索引认不出的孤儿文件，要么撞掉别人那一章的正文。"
        "\n" + ASSET_WRITE_NOTE
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.MEDIUM,
    parameters=[
        ToolParameter(name="file_path", type=ParameterType.STRING,
                      description="文件路径，相对于项目根目录", required=True),
        ToolParameter(name="content", type=ParameterType.STRING,
                      description="要写入的内容", required=True),
        ToolParameter(name="mode", type=ParameterType.STRING,
                      description="写入模式: 'replace'(覆盖) 或 'append'(追加)，默认 'replace'", required=False),
    ],
    function=_write_file_fn,
)


# ==================== edit_file ====================

_WS_RUN = re.compile(r"\s+")


def _fuzzy_spans(content: str, old_string: str) -> list:
    """空白归一化模糊匹配：LLM 给的 old_string 中空格/空行/全角空格与磁盘不一致时仍可命中。

    将 old_string 按空白切分为 token 流，token 之间用 \\s+ 连接成正则，
    在原文上匹配后返回 [(start, end, original_text)] —— original_text 是磁盘上的
    真实子串（保留真实空白），替换时以它为锚点，保证写回内容不破坏原排版。
    """
    tokens = [t for t in _WS_RUN.split(old_string.strip()) if t]
    if not tokens:
        return []
    pattern = r"\s+".join(re.escape(t) for t in tokens)
    try:
        rx = re.compile(pattern)
    except re.error:
        return []
    return [(m.start(), m.end(), m.group(0)) for m in rx.finditer(content)]


# 方案B：引导 LLM 使用短锚点（匹配失败时的统一修正建议）
_ANCHOR_HINT = "建议使用包含独特标点的 1-2 句短锚点（如某句对话或关键动作描写）作为 old_string 重试。"


# ─────────────────────────────────────────────
# L1 段落坐标系统：¶N 寻址
# 章节正文 = 空行分隔的段落块序列。¶N 数的是**正文**（¶1 = 正文第一段，标题块不算段），
# 与提案层的段级 diff 同一个尺子、同一个 N。
# read_file 输出带 ¶N 前缀，edit_file 用 paragraph_index 把匹配域缩到单段落；
# 坐标对自己指的是什么毫无证据（前文插删一段，¶7 就换了内容），所以免检路径
# 必须另带一句 `paragraph_quote` —— 引文才是判据，坐标只是加速器。
# ─────────────────────────────────────────────

def _paragraph_frame(content: str) -> tuple:
    """¶N 寻址的准备三步：剥标题块 → 按正文切段 → （供拼回用的）正文。

    返回 `(head, body, spans)`，spans 即 `chapter_text.addressable_paragraphs` 的
    `(start, end, text)` 表，**字符区间相对正文** —— 所以改完必须 `head + new_body`
    拼回。标题因此结构上碰不到：段号寻址只活在正文里，改标题走它自己的 rename 语义。

    尺子只有一把（addressable_paragraphs），且与提案层的段级 diff 同源：两套切法会切出
    两套段号 —— 模型按 ¶7 定位、审阅界面却认定第 6 段，这种错位比直接报错更难发现。
    此前 read_file/edit_file 数的是整份文件（¶1 = H1），审阅层数的是正文，恒差一格。
    """
    from app.services.chapter.chapter_text import addressable_paragraphs, split_title

    head, body = split_title(content)
    return head, body, addressable_paragraphs(content)


def _quote_confirms_paragraph(spans: list, paragraph_index: int, quote: str) -> str:
    """引文能不能证明 ¶N 就是模型所指的那一段 —— 成立返回空串，否则返回错误文案。

    四种下落必须分开说，因为它们要求模型做的动作不一样：证据成立 / 没给证据 /
    引文在别段（坐标漂了，直接把新的 N 报回去）/ 引文命中多处（这句话不能同时当两处用）。
    文案写成自我纠正的形状：能一步改对的事，不该让模型先重读整章再猜。
    """
    from app.services.chapter.chapter_text import paragraphs_holding_quote

    texts = [t for _, _, t in spans]
    para_text = spans[paragraph_index - 1][2]
    if not quote:
        return (
            f"¶{paragraph_index} 的整段操作没有给出证据：省略 old_string 时必须带 "
            "paragraph_quote（从 read_file 里抄这段的任意一句原文，10-30 字即可）。\n"
            f"该段当前开头：{para_text[:60]}\n"
            "段号只说得出第几段，说不出它现在装的还是不是你读到的那段。"
        )
    hits = paragraphs_holding_quote(texts, quote)
    if paragraph_index in hits and len(hits) == 1:
        return ""
    if not hits:
        return (
            f"引文「{quote[:40]}」在当前正文里找不到，¶{paragraph_index} 无法确认为目标段落。\n"
            f"该段现在的开头：{para_text[:60]}\n"
            "请用 read_file 重读这一章后再改。"
        )
    if len(hits) > 1:
        listed = "、".join(f"¶{n}" for n in hits[:5])
        return (
            f"引文「{quote[:40]}」出现在 {len(hits)} 段里（{listed}），"
            "它证明不了 ¶N 是你要的那一段。请换成只在该段出现的一次性短句，"
            "或带上 old_string 做段内精确匹配。"
        )
    return (
        f"¶{paragraph_index} 已经不是你读到的那一段了：引文「{quote[:40]}」现在在 ¶{hits[0]}"
        f"（本章正文共 {len(texts)} 段）。请按 ¶{hits[0]} 重新提交，"
        "或先 read_file 核对最新段号。"
    )


def _paragraph_out_of_range(paragraph_index: int, total: int) -> str:
    """段号越界的说法：报出正文段数，并把"正文还没有段落"这一种分开说。

    ¶0 只在 insert 模式合法（正文最前），其余模式的合法区间是 ¶1..¶N。
    """
    if total == 0:
        return (
            "这一章的正文还没有任何段落，没有段号可用。"
            "要写第一段：write_file(mode=append) 追加，或 insert 传 paragraph_index=0。"
        )
    return (
        f"段落号 ¶{paragraph_index} 越界：本章正文共 {total} 段（¶1 = 正文第一段，"
        "标题不算段）。请用 read_file 查看章节段落编号。"
    )


def _chapter_line_paragraph_map(content: str) -> dict:
    """{全文行号(0-based): 段落号} —— 每个段落块首行的映射，用于 read_file 加 ¶N 前缀。

    标题行不进这张表：¶1 是正文第一段（与 `compute_hunks` 的段落序同一个 N）。
    """
    from app.services.chapter.chapter_text import split_title

    head, body = split_title(content)
    offset = head.count("\n")
    mapping = {}
    para_no = 0
    in_block = False
    for i, line in enumerate(body.split("\n")):
        if line.strip():
            if not in_block:
                para_no += 1
                mapping[i + offset] = para_no
                in_block = True
        else:
            in_block = False
    return mapping


def _strip_paragraph_markers(content: str) -> str:
    """剥离 read_file 输出的 ¶N 段落坐标前缀（写入边界净化）

    背景：read_file 对章节输出带 ¶N 前缀（供 LLM 定位段落），但 LLM 续写
    时可能把带标注的文本原样回写进 write_file/edit_file → ¶N 污染正文。
    最佳实践：坐标是工具→LLM 的输出装饰，绝不进入文件内容。所有写入路径
    （write_file / edit_file）落盘前统一剥离。

    Args:
        content: 待写入的内容

    Returns:
        剥离行首 ¶N 前缀后的内容（非 ¶N 行原样保留）
    """
    if not content or "¶" not in content:
        return content
    return "\n".join(
        re.sub(r"^\s*¶\d+\s", "", line) for line in content.split("\n")
    )


def _match_unique(text: str, old_string: str) -> tuple:
    """两级匹配（精确 → 空白归一化），要求唯一。

    Returns:
        ("ok", (start, end, original)) / ("none", 0) / ("multi", 匹配数)
    """
    cnt = text.count(old_string)
    if cnt == 1:
        s = text.find(old_string)
        return ("ok", (s, s + len(old_string), old_string))
    if cnt > 1:
        return ("multi", cnt)
    spans = _fuzzy_spans(text, old_string)
    if len(spans) == 1:
        return ("ok", spans[0])
    return ("multi", len(spans)) if len(spans) > 1 else ("none", 0)


async def _apply_edit(
    resolved: Path, original_content: str, new_content: str,
    file_path: str, project_path: Path, applied: int = 1, context_line: str = "",
) -> ToolResult:
    """编辑写盘公共流程：章节身份闸门 → 章节备份 → 原子写入（replace/insert/multi 共用）"""
    # 🔥 章节身份闸门：三种模式都汇到这一处写盘，闸只有这一道
    try:
        chapter_no = _chapter_write_gate(project_path, resolved, True)
    except ValueError as e:
        return ToolResult(success=False, error=str(e))

    # 🔥 写入边界净化：剥离 read_file 输出的 ¶N 段落坐标（防 LLM 回写污染正文）
    new_content = _strip_paragraph_markers(new_content)

    # 🔥 标点闸门：整次改动只是在换标点形状 ⇒ 拒写。判在留底之前，
    #    也判在 `_strip_paragraph_markers` 之后 —— 剥掉的 ¶N 前缀不是内容，
    #    拿剥之前的文本比较会把"净化后其实一字未动"的调用误判成一次改动。
    punct_refusal = _punctuation_only_guard(chapter_no, True, original_content, new_content)
    if punct_refusal is not None:
        return ToolResult(success=False, error=punct_refusal)

    # 审阅闸门在这里取消了：局部编辑照常落盘，改动由下面的 `_note_chapter_change`
    # 记进账本。改前的那一版仍必须先落成快照 —— 顺序规矩与 `write_file` 一致。

    # 自动备份（章节文件）—— 版本目录按 chapter_id 命名，不受文件名标题投影影响
    if chapter_no is not None:
        _backup_before_landing(
            project_path, chapter_no, original_content, "pre_edit_backup"
        )

    # 🔥 采纳态防线：局部编辑同样能改到那一格（往回收 `approved` → `pending` 不算越权，
    # 反过来把未打标的写成已采纳才是）。判在基线之前，理由同 `write_file`。
    # 🔥 作者资产基线：局部编辑同样会把盘上那一份换掉，落盘前先存基线。
    # 存不下就中止这次编辑（与 write_file、章节侧对 save_version 同一立场）。
    try:
        _asset_adoption_guard(
            project_path, resolved, original_content, new_content, file_path
        )
        baseline = _asset_baseline_before_overwrite(
            project_path, resolved, file_path
        )
    except (AdoptionRejected, BaselineUnavailable) as e:
        return ToolResult(success=False, error=str(e))

    # 原子写入
    fd, tmp_path = tempfile.mkstemp(suffix=".tmp", dir=resolved.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(new_content)
        os.replace(tmp_path, resolved)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise

    # 落盘成功之后才记账（这里改的都是已存在的文件，内容没变就不算一次改动）。
    # 两本账的分叉与 `write_file` 完全一致：正文进账本，其余进事件流。
    recurrence_note = _note_chapter_change(
        project_path, chapter_no, True, original_content, new_content, "edit_file"
    )
    _note_nonchapter_change(
        project_path, resolved, chapter_no, True, original_content, new_content,
        "edit_file", baseline=baseline,
    )

    if chapter_no is not None:
        _register_chapter(project_path, resolved, chapter_no)

    msg = f"✅ 已编辑 {file_path}"
    if applied > 1:
        msg += f"（{applied} 处改动）"
    msg += f"\n   文件大小: {len(original_content)} → {len(new_content)} 字"
    if context_line:
        msg += f"\n   位置: ...{context_line.strip()[:80]}..."
    msg += recurrence_note
    msg += _craft_loading_reminder(chapter_no, writing_chapter=chapter_no is not None)

    # 🔥 章节编辑后调度一次 L1 刷新（fire-and-forget，不阻塞编辑）
    # 不再往任何"映射表"回写字数/标题：那些是派生值，读的时候现算，算完就准。
    try:
        if chapter_no is not None:
            from app.novel_services.data.story_state import schedule_auto_update
            schedule_auto_update(project_path, chapter_no, new_content)
    except Exception as e:
        logger.warning(f"⚠️ 索引刷新调度失败（不影响编辑）: {e}")

    # 差异不在此产出：改前的那份已经落成快照（章节是 pre_edit_backup，作者资产是基线），
    # 要看改动就去读两份快照现算（章节侧：read_chapter_version_diff / version-diff 端点）。
    return ToolResult(
        success=True,
        data={
            "file_path": resolved.relative_to(project_path).as_posix(),
            "old_size": len(original_content),
            "new_size": len(new_content),
            "applied": applied,
            **_chapter_identity_fields(chapter_no),
        },
        message=msg,
    )


async def _edit_file_fn(
    file_path: str = "",
    old_string: str = "",
    new_string: str = "",
    mode: str = "replace",
    replacements: Optional[list] = None,
    paragraph_index: Optional[int] = None,
    paragraph_quote: str = "",
) -> ToolResult:
    """精准编辑文件（对标 Cursor 的 edit_file / trae-agent edit_tool）

    三种模式（mode 参数）：
    - replace（默认）：old_string 唯一匹配后替换为 new_string
    - insert：在唯一锚点 old_string 之后插入 new_string（补段落/伏笔，免整章重写）
    - multi：replacements 批量替换（每对 old_string 必须唯一匹配，任一失败则全部不写）

    段落定位（paragraph_index = read_file 输出的 ¶N，数的是正文，¶1 = 正文第一段）：
    - replace：匹配域从全文缩小到 ¶N 段内 → 短锚点在段内几乎必然唯一
    - replace 省略 old_string：整段替换（new_string 为空 = 删除该段）
    - insert：免锚点直接在 ¶N 段后插入新段落；¶0 = 插到正文最前
    后两条都**不靠段内的文字自证**，必须带 paragraph_quote（该段里的一句原文）：
    ¶N 只说得出第几段，说不出它现在装的还是不是你读到的那段——前文插删一段，
    ¶7 就换了内容，而"改错段"这件事不会报错。带引文才能把静默错改变成响亮拒绝。

    Args:
        file_path: 相对于项目根目录的文件路径
        old_string: replace=被替换文本 / insert=插入位置锚点
        new_string: replace=替换文本 / insert=要插入的内容
        mode: 编辑模式 replace / insert / multi
        replacements: multi 模式用，[{"old_string": "...", "new_string": "..."}, ...]
        paragraph_index: 段落号（¶N，1-based；insert 可用 ¶0 表示正文最前）
        paragraph_quote: 该段里的一句原文，用来确认这个段号还是你要改的那一段
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    if not file_path:
        return ToolResult(success=False, error="file_path 参数为必需")

    try:
        resolved = _resolve_safe_path(project_path, file_path)

        # 🔥 写边界（与 write_file 同一句产地）。判在 exists() **之前**：
        # 对受保护的路径回一句"文件不存在"，模型会当成"那我先建一个"或换个名字再试，
        # 而"只能读不能改 / 只能由正文重算"这句话才终结这个问题。
        reason = _write_boundary_guard(project_path, file_path, resolved)
        if reason is not None:
            return ToolResult(success=False, error=reason)

        if not resolved.exists():
            return ToolResult(success=False, error=f"文件不存在: {file_path}")

        content = resolved.read_text(encoding="utf-8")
    except ValueError as e:
        return ToolResult(success=False, error=str(e))
    except Exception as e:
        return ToolResult(success=False, error=f"读取文件失败: {e}")

    # ── insert：在唯一锚点后插入 ──
    if mode == "insert":
        if not new_string:
            return ToolResult(success=False, error="insert 模式需要 new_string（要插入的内容）")

        # ¶N 段落定位：直接在 ¶N 段后插入新段落（免锚点，自动补空行）
        if paragraph_index is not None:
            head, body, spans = _paragraph_frame(content)
            if paragraph_index == 0:
                # 正文最前：没有"那一段"可供引证，也不覆盖任何旧内容 —— 免检的那一条
                block = new_string.strip("\n")
                new_body = f"{block}\n\n{body}" if body.strip() else block
                return await _apply_edit(
                    resolved, content, head + new_body, file_path, project_path,
                    context_line=f"正文最前 | {block.splitlines()[0][:60]}",
                )
            if not (1 <= paragraph_index <= len(spans)):
                return ToolResult(
                    success=False,
                    error=_paragraph_out_of_range(paragraph_index, len(spans)),
                )
            p_start, p_end, p_text = spans[paragraph_index - 1]
            # 插在哪一段之后 = 一次没有内容自证的寻址，必须有引文
            err = _quote_confirms_paragraph(spans, paragraph_index, paragraph_quote)
            if err:
                return ToolResult(success=False, error=err)
            new_body = body[:p_end] + "\n\n" + new_string.strip("\n") + body[p_end:]
            return await _apply_edit(
                resolved, content, head + new_body, file_path, project_path,
                context_line=f"¶{paragraph_index} 段后 | {p_text.splitlines()[-1][:60]}",
            )

        if not old_string:
            return ToolResult(success=False, error="insert 模式需要 old_string（作为插入位置锚点），或提供 paragraph_index 在指定段落后插入")
        count = content.count(old_string)
        if count == 0:
            return ToolResult(success=False, error="未找到锚点文本。请用 read_file 确认文件内容后重试。")
        if count > 1:
            return ToolResult(success=False, error=f"找到 {count} 处锚点，必须唯一。请扩大锚点使匹配唯一，或用 paragraph_index 指定段落。")
        new_content = content.replace(old_string, old_string + "\n" + new_string, 1)
        return await _apply_edit(
            resolved, content, new_content, file_path, project_path,
            context_line=old_string,
        )

    # ── multi：批量替换（事务性——任一失败全部不写，防半成品落盘）──
    if mode == "multi":
        if not replacements or not isinstance(replacements, list):
            return ToolResult(
                success=False,
                error="multi 模式需要 replacements 数组: [{'old_string': '...', 'new_string': '...'}, ...]",
            )
        new_content = content
        for i, repl in enumerate(replacements):
            if not isinstance(repl, dict):
                return ToolResult(success=False, error=f"replacements[{i}] 不是对象（未写入，全部取消）")
            old = repl.get("old_string", "")
            new = repl.get("new_string", "")
            if not old:
                return ToolResult(success=False, error=f"replacements[{i}].old_string 为空（未写入，全部取消）")
            cnt = new_content.count(old)
            if cnt == 0:
                # 降级：空白归一化匹配（LLM 给的空行/空格与磁盘不一致时仍可命中）
                spans = _fuzzy_spans(new_content, old)
                if len(spans) == 1:
                    start, end, orig = spans[0]
                    logger.info(f"🔧 multi[{i + 1}] 空白归一化匹配命中: {file_path}")
                    new_content = new_content[:start] + new + new_content[end:]
                    continue
                if len(spans) > 1:
                    return ToolResult(success=False, error=f"第 {i + 1} 项 old_string 忽略空白后有 {len(spans)} 处匹配，须唯一: {old[:60]}...（未写入，全部取消）")
                return ToolResult(success=False, error=f"第 {i + 1} 项 old_string 未找到匹配（已尝试忽略空白差异）: {old[:60]}...（未写入，全部取消）。{_ANCHOR_HINT}")
            if cnt > 1:
                return ToolResult(success=False, error=f"第 {i + 1} 项 old_string 有 {cnt} 处匹配，须唯一: {old[:60]}...（未写入，全部取消）")
            new_content = new_content.replace(old, new, 1)
        return await _apply_edit(
            resolved, content, new_content, file_path, project_path,
            applied=len(replacements),
        )

    # ── replace（默认）：精准替换 ──

    # ¶N 段落定位：匹配域从全文缩小到单段落（短锚点在段内几乎必然唯一）；
    # 省略 old_string = 整段替换（new_string 为空 = 删除该段），此时没有任何段内
    # 文字自证，必须另给 paragraph_quote —— 段号会漂，漂了不报错，只是改错一段。
    if paragraph_index is not None:
        head, body, spans = _paragraph_frame(content)
        if not (1 <= paragraph_index <= len(spans)):
            return ToolResult(
                success=False,
                error=_paragraph_out_of_range(paragraph_index, len(spans)),
            )
        p_start, p_end, p_text = spans[paragraph_index - 1]

        # 整段替换 / 删除：唯一一条"坐标免检"的老路，从这里开始必须有证据
        if not old_string:
            err = _quote_confirms_paragraph(spans, paragraph_index, paragraph_quote)
            if err:
                return ToolResult(success=False, error=err)
            block = new_string.strip("\n")
            if block:
                new_body = body[:p_start] + block + body[p_end:]
                op = "替换"
            else:
                # 删除该段：一并清掉段落间的分隔空行，避免残留空行
                prefix = body[:p_start].rstrip("\n")
                suffix = body[p_end:].lstrip("\n")
                new_body = prefix + ("\n\n" + suffix if prefix and suffix else suffix)
                op = "删除"
            return await _apply_edit(
                resolved, content, head + new_body, file_path, project_path,
                context_line=f"¶{paragraph_index} 段{op} | {p_text.splitlines()[0][:40]}",
            )

        # old_string 本身就是内容证据；此时再给一句引文也一并验（传了就要成立）
        if paragraph_quote:
            err = _quote_confirms_paragraph(spans, paragraph_index, paragraph_quote)
            if err:
                return ToolResult(success=False, error=err)

        status, result = _match_unique(p_text, old_string)
        if status == "ok":
            rel_s, rel_e, orig = result
            abs_s, abs_e = p_start + rel_s, p_start + rel_e
            new_body = body[:abs_s] + new_string + body[abs_e:]
            line_start = body.rfind('\n', 0, abs_s) + 1
            line_end = body.find('\n', abs_e)
            if line_end == -1:
                line_end = len(body)
            return await _apply_edit(
                resolved, content, head + new_body, file_path, project_path,
                context_line=f"¶{paragraph_index} | {body[line_start:line_end]}",
            )
        if status == "multi":
            return ToolResult(
                success=False,
                error=f"¶{paragraph_index} 段内找到 {result} 处匹配，old_string 在该段内必须唯一。请扩大 old_string（带上前后文）使匹配唯一。",
            )
        return ToolResult(
            success=False,
            error=f"¶{paragraph_index} 段内未找到匹配（已尝试忽略空白差异）。段落原文：\n{p_text[:300]}\n请核对后用段内原文重试。",
        )

    if not old_string:
        return ToolResult(success=False, error="old_string 参数为必需（或传 paragraph_index 省略 old_string 整段替换该段）")

    # 🔥 防无效替换：old == new 说明 LLM 参数重复/占位复制
    if old_string == new_string:
        return ToolResult(
            success=False,
            error="old_string 与 new_string 内容完全相同，修改无效果。"
                  "请提供不同的 new_string；若文本无需修改，请不要调用本工具。",
        )

    # 查找 old_string
    count = content.count(old_string)
    if count == 0:
        # 方案A：空白归一化降级匹配——LLM 给的 old_string 中空行/空格/全角空格
        # 与磁盘不一致（read_file 截断记忆/脑补）时，按 token 流重新匹配原文。
        spans = _fuzzy_spans(content, old_string)
        if len(spans) == 1:
            start, end, orig = spans[0]
            logger.info(f"🔧 edit_file 空白归一化匹配命中: {file_path}（old_string 空白与磁盘不一致）")
            new_content = content[:start] + new_string + content[end:]
            line_start = content.rfind('\n', 0, start) + 1
            line_end = content.find('\n', end)
            if line_end == -1:
                line_end = len(content)
            return await _apply_edit(
                resolved, content, new_content, file_path, project_path,
                context_line=content[line_start:line_end],
            )
        if len(spans) > 1:
            return ToolResult(
                success=False,
                error=f"忽略空白差异后找到 {len(spans)} 处匹配，old_string 必须唯一。请扩大 old_string 使匹配唯一，或改用含独特标点的 1-2 句短锚点。",
            )
        return ToolResult(
            success=False,
            error=f"未找到匹配的文本（已尝试忽略空白差异）。请用 read_file 确认文件内容；{_ANCHOR_HINT}",
        )

    if count > 1:
        # 找到所有匹配位置的行号范围
        lines = content.splitlines()
        positions = []
        idx = 0
        for line_no, line in enumerate(lines, 1):
            pos = line.find(old_string.split('\n')[0])
            if pos >= 0:
                positions.append(f"  第{line_no}行: ...{line[max(0,pos-20):pos+len(old_string)+20]}...")
            if len(positions) >= 5:
                break
        return ToolResult(
            success=False,
            error=f"找到 {count} 处匹配，old_string 必须唯一。请扩大 old_string 使匹配唯一。匹配位置：\n" + "\n".join(positions[:5])
        )

    # 唯一匹配 → 替换
    new_content = content.replace(old_string, new_string, 1)

    # 上下文摘要：替换处的上下文
    idx = content.find(old_string)
    line_start = content.rfind('\n', 0, idx) + 1
    line_end = content.find('\n', idx + len(old_string))
    if line_end == -1:
        line_end = len(content)
    context_line = content[line_start:line_end]

    return await _apply_edit(
        resolved, content, new_content, file_path, project_path,
        context_line=context_line,
    )


edit_file_tool = Tool(
    name="edit_file",
    description=(
        "精准编辑文件，三种模式（mode 参数）：\n"
        "1. replace（默认）: old_string 唯一匹配后替换为 new_string——适合改称呼/润色一句/修正错误\n"
        "2. insert: 在唯一锚点 old_string 之后插入 new_string——适合中间补段落/插伏笔，免整章重写\n"
        "3. multi: replacements 批量替换多处（每对 old_string 须唯一；任一失败则全部不写）——适合多段润色一次完成\n"
        "段落定位（编辑章节正文优先用）：read_file 输出章节时带 ¶N 段落号（数的是正文，¶1 = 正文第一段，标题不算段），传 paragraph_index=N 后——\n"
        "replace 的匹配域缩小到该段内（段内短锚点即唯一）；省略 old_string 整段替换该段（new_string 为空则删除该段）；\n"
        "insert 免锚点直接在该段后插入新段落（paragraph_index=0 插到正文最前）。\n"
        "段号会漂：前文插一段或删一段，¶7 就换成了别的内容，而按段号整段替换/插入不会报错、只会改错段。\n"
        "所以省略 old_string 的整段替换、删除、按段插入都必须带 paragraph_quote——从 read_file 里抄这句改动所在段落的任意一句原文（10-30 字），"
        "它证明这个段号现在装的还是你要改的那一段；对不上会直接告诉你它现在在第几段。"
        "old_string 必须唯一匹配；空白字符（空格/空行）与磁盘不完全一致时会自动归一化匹配，"
        "但 old_string 越长越容易多处匹配，建议用含独特标点（句号/逗号/引号）的 1-2 句短锚点。"
        "new_string 必须与 old_string 不同；若文本无需修改，请不要调用本工具。比 write_file 更高效、更安全。"
        "\n" + ASSET_WRITE_NOTE
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.MEDIUM,
    parameters=[
        ToolParameter(name="file_path", type=ParameterType.STRING,
                      description="文件路径，相对于项目根目录", required=True),
        ToolParameter(name="old_string", type=ParameterType.STRING,
                      description="replace=被替换的原始文本（精确匹配，配合 paragraph_index 可省略以整段替换）；insert=插入位置锚点", required=False),
        ToolParameter(name="new_string", type=ParameterType.STRING,
                      description="replace=替换后的新文本；insert=要插入的内容", required=False),
        ToolParameter(name="mode", type=ParameterType.STRING,
                      description="编辑模式: replace / insert / multi，默认 replace", required=False,
                      enum=["replace", "insert", "multi"]),
        ToolParameter(name="replacements", type=ParameterType.ARRAY,
                      description="multi 模式用：替换对列表 [{'old_string':'...','new_string':'...'}, ...]",
                      required=False, items={"type": "object"}),
        ToolParameter(name="paragraph_index", type=ParameterType.INTEGER,
                      description="段落号 ¶N（read_file 章节输出中标注，数的是正文，¶1 = 正文第一段）。replace=匹配域缩小到该段内；insert=免锚点在该段后插入新段落，0=插到正文最前",
                      required=False),
        ToolParameter(name="paragraph_quote", type=ParameterType.STRING,
                      description="该段里的一句原文（从 read_file 抄，10-30 字）。省略 old_string 的整段替换/删除、以及按段插入必需：段号会漂，引文才证明这个段号还是你要改的那一段",
                      required=False),
    ],
    function=_edit_file_fn,
)


# ==================== create_chapter ====================


def _duplicate_title_peers(project_path, entry) -> list:
    """书里**在册**且与新建这一章同名的那些章（不含它自己）。

    判的是"这本书现在有两章叫同一个名字"这一件事，只有一处写法：
    `create_chapter` 的回执与作者侧那一行都问它，不许各自 `split("|")` 拼一遍。

    ⚠️ **只判在册面，已删章节的同名不判** —— 这是已知边界，不是漏写：
    已删章的标题今天没有任何便宜又诚实的事实源（`chapters.json` 按设计只放编号与顺序，
    `timeline.md` 是渲染出去的视图、拿它当状态读回正是本仓在清的那类错，
    版本快照里有 H1 但那要在每次建章时扫全书目录）。
    已删章名会被模型捡回来当新章名这件事，由删章时的
    `TrackingStateService.reconcile_after_delete` 在那两只文件上如实标注来治。
    """
    from app.novel_services import chapter_utils

    want = (entry.title or "").strip()
    if not want:
        return []
    return [
        c
        for c in chapter_utils.list_chapters(project_path)
        if c.chapter_no != entry.chapter_no and (c.title or "").strip() == want
    ]


def _duplicate_title_sentence(peers) -> str:
    """重名点名的**唯一**措辞。空名单回空串 —— 没重名就一个字都不提，不制造假警报。"""
    if not peers:
        return ""
    who = "、".join(f"第{c.order}章「{c.title}」（{c.chapter_id}）" for c in peers)
    return (
        f"；⚠️ 重名：这本书里已经有 {who} 与新建这一章**同名**。"
        f"本章照你说的建好了，我没有拦你 —— 这是你要的重名，还是该换个名字，你确认一下。"
    )


async def _create_chapter_fn(
    title: str = "",
    content: str = "",
    at_order: Optional[int] = None,
) -> ToolResult:
    """新建章节：领编号 → 按「编号+标题」投影文件名 → 落进顺序表，三个动作一次做完。

    为什么要有这个工具（而不是 write_file 直接写文件）：章节的三件事都不在正文里 ——
    编号由 chapters.json 单调发放（永不复用）、文件名是 (编号, 标题) 的投影、
    显示顺序是顺序表的数组位置。让写入方自己拼，历史上真出过两种事故：
    为"排在第 1 章之前的序章"写 chapter_00000.md（编号非法 → 索引认不出 → 内容永久隐身），
    以及数号数到已有章节上（write_file 的 replace 模式会把那一章整篇覆盖）。
    """
    project_path = _get_project_path()
    if not project_path:
        return ToolResult(success=False, error="未打开任何作品项目")

    if not title or not title.strip():
        return ToolResult(success=False, error="title 参数为必需（会成为 H1 与文件名投影）")

    order: Optional[int] = None
    if at_order is not None:
        try:
            order = int(at_order)
        except (TypeError, ValueError):
            return ToolResult(success=False, error=f"at_order 必须是整数（1-based 显示位置）: {at_order!r}")

    body = content or ""
    first_line = body.lstrip("\n").split("\n", 1)[0].strip() if body.strip() else ""
    if first_line.startswith("# "):
        return ToolResult(
            success=False,
            error="content 只要正文，标题行由 title 参数生成（这里不收两个 H1）。"
                  "请去掉正文开头的 `# ...` 行后重试。",
        )

    from app.services.chapter.chapter_store import ChapterNameCollision, ChapterStore

    session_id, turn_seq = _current_attribution()
    try:
        entry = ChapterStore(project_path).create(
            title.strip(), body, at_order=order, created_attribution=(session_id, turn_seq)
        )
    except ChapterNameCollision as e:
        return ToolResult(success=False, error=f"建章失败：{e}")
    except Exception as e:
        logger.error(f"create_chapter 执行失败: {e}")
        return ToolResult(success=False, error=f"建章失败: {e}")

    if body.strip():
        try:
            from app.novel_services.data.story_state import schedule_auto_update

            schedule_auto_update(project_path, entry.chapter_no, entry.path.read_text(encoding="utf-8"))
        except Exception as e:
            logger.warning(f"⚠️ 索引刷新调度失败（不影响建章）: {e}")

    peers = _duplicate_title_peers(project_path, entry)
    return ToolResult(
        success=True,
        data={
            "chapter_id": entry.chapter_id,
            "chapter_no": entry.chapter_no,
            "order": entry.order,
            "file_path": entry.path.relative_to(project_path).as_posix(),
            "word_count": entry.word_count,
            "duplicate_titles": [
                {"chapter_id": c.chapter_id, "order": c.order, "title": c.title}
                for c in peers
            ],
        },
        message=(
            f"✅ 已创建 {entry.chapter_id}（第{entry.order}章「{entry.title}」，"
            f"{entry.word_count}字）；改正文用 write_file/edit_file 配这个路径"
            # 重名点名紧挨着"建成了"那一句（放在工艺料提醒**之前**：那条的判据钉的是
            # 它挂在回执尾部，这里插到它后面会把那条判据踩红 —— 踩红的是位置，不是对错）
            + _duplicate_title_sentence(peers)
            # 建章就是动笔的开始，所以这里也提：不等它写完第一版正文才说
            + _craft_loading_reminder(entry.chapter_no, writing_chapter=True)
        ),
    )


create_chapter_tool = Tool(
    name="create_chapter",
    description=(
        "新建章节的唯一入口。发号、生成文件名、进顺序表三件事都在这里做完，"
        "所以**不要**用 write_file 在 chapters/ 下凭空造一个 chapter_xxxxx.md —— "
        "编号得自己数（会数出 0，也会撞上已有章节被整篇覆盖），文件名得自己拼（投影规则你拿不到）。\n"
        "at_order 是 1-based 的显示位置：不传就追加到末尾；传 1 就插到最前面（写序章/楔子用）。"
        "返回的 chapter_id 从此固定，改名挪序都不变，后续 read_file / extract_chapter_l1 都用它。"
    ),
    category=ToolCategory.MUTATE,
    risk_level=RiskLevel.LOW,
    parameters=[
        ToolParameter(name="title", type=ParameterType.STRING,
                      description="章节标题（会成为正文 H1 与文件名里的投影）", required=True),
        ToolParameter(name="content", type=ParameterType.STRING,
                      description="正文（不含标题行）。留空则建一章空壳，之后用 edit_file 填", required=False),
        ToolParameter(name="at_order", type=ParameterType.INTEGER,
                      description="插入到第几章（1-based）；不传追加到末尾。越界按首/尾夹取", required=False),
    ],
    function=_create_chapter_fn,
)
