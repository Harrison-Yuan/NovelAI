"""工具调用的领域语言（docs/transcript-projection.md §4.3）

UI 输出 `→ read_file chapter_00005_雨夜.md` 是**工具语言**；作者要读的是**作品语言**：
「读了第5章《雨夜》」。本模块把一次工具调用翻译成一句话 + 一个动作意图，
供 `done` 车道渲染。

为什么是一张中心表而不是 27 个工具各自实现一个方法：
1. 措辞必须并排看才一致（"读了 / 改了 / 找了 / 自检了" 这套动词），分散到 27 个文件
   里一定会长成三种说法；
2. 表是纯函数（只吃 args + 结果，不碰磁盘），能脱开运行环境单测；
3. "有没有漏"由 `test_tool_presentation.py` 钉住 —— 注册表里每个工具都必须在表里，
   新增工具没写句子就红。集中表的静默漏项风险正是靠这条测试消掉的。

kind 是**动作意图**不是工具名：前端按 kind 决定图标与展开方式，按工具名决定不了任何事。
`plan` 类（goal 三件套）不进 `done` 车道 —— 它是 `next` 车道的内容，见 §6.5。
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, Optional, Tuple

from app.services.chapter.chapter_identity import format_id

# 动作意图（借 harness ToolCallKind 的分法，收敛成本项目用得上的 7 档）
KIND_READ = "read"        # 读作品内的东西
KIND_SEARCH = "search"    # 在全书找东西
KIND_EDIT = "edit"        # 改动了作品（作者最该看清的一档）
KIND_FETCH = "fetch"      # 取站外资料
KIND_CHECK = "check"      # 自检 / 分析，不改盘
KIND_PLAN = "plan"        # 目标变更 → 汇入 next 车道
KIND_OTHER = "other"


@dataclass(frozen=True)
class Presentation:
    """一次工具调用面向作者的呈现"""
    kind: str
    headline: str
    # 命中的作品对象（章节 id / 文件相对路径），供"点了能跳过去"
    locations: Tuple[str, ...] = ()
    # 命中数与总数：count 是"这一条讲了多少"，total 是"实际有多少"。
    # 两者不等即局部呈现，UI 必须说出来，不得把局部画成全部（P11）。
    count: Optional[int] = None
    total: Optional[int] = None


# ── 入参侧的小工具（纯字符串，不碰磁盘） ──

_CHAPTER_FILE = re.compile(r"chapter_(\d{5})_(.+?)\.md$")


def chapter_from_path(path: Any) -> Optional[Tuple[int, str]]:
    """从 `chapters/chapter_00005_雨夜.md` 解析出 (5, "雨夜")；解析不出返回 None。

    只吃文件名，不查索引：呈现层不该为了写一句话去读盘 —— 那会让 fold 的
    每一次调用都带上磁盘 I/O，而它是要在每帧增量里跑的。
    文件名不合规范时退回原始路径，宁可土一点，也不猜一个错的章号。
    """
    if not isinstance(path, str):
        return None
    m = _CHAPTER_FILE.search(path)
    if not m:
        return None
    return int(m.group(1)), m.group(2)


def _subject(args: Dict[str, Any]) -> Tuple[str, Tuple[str, ...]]:
    """把一次调用指向的**作品对象**说成中文短语，并给出可跳转的位置。

    依次认 `file_path` / `chapter_id` / `chapter_no` / `path`。
    返回的短语要么是"《雨夜》（chapter_00005）"，要么退回文件名。

    ⚠️ 这里**不念"第N章"**，一条坐标系的规矩（判据：`tests/test_chapter_numbering.py`）：
    文件名里那五位数字是**身份号**（`chapters.json` 单调发放、永不复用），而"第N章"在作者
    那里是**顺序**（侧栏与页签显示的那个数）。删过章的两套号必然错开 —— 实测《第九条》
    身份号 12/13/14 对应作者的第 1/2/3 章，作者让 agent 改第3章、agent 找对了章，
    面板却因为这一句报成"读了 第13章《四人份》"。
    曾经这里就是拿 `chapter_from_path` 抠出的数字直接拼"第{}章"，读起来完全正常、
    没有任何一处会报错，代价由作者付（他照着一个不存在的章号去找稿子）。

    为什么不在这里换算成真序数：呈现层是纯函数，换算要读章节索引 —— 那会让每一次
    fold 增量都带上磁盘 I/O（`chapter_from_path` 的 docstring 早写过这条理由）。
    真序数在侧栏、页签、改动卡上都有（那些拿的是 `order`），这一格给**身份号 + 标题**
    已经足够认出是哪一章，而且不会说谎。
    """
    locs: Tuple[str, ...] = ()

    label = _subject_from_chapter_no(args.get("chapter_no"))
    if label:
        return label, locs

    for key in ("file_path", "chapter_id", "path"):
        raw = args.get(key)
        if not raw:
            continue
        parsed = chapter_from_path(raw)
        if parsed:
            no, title = parsed
            return f"《{title}》（{format_id(no)}）", (str(raw),)
        if key == "chapter_id":
            return str(raw), (str(raw),)
        return f"`{raw}`", (str(raw),)
    return "（未指明对象）", locs


def _subject_from_chapter_no(no: Any) -> Optional[str]:
    """只有身份号时念身份号本身 —— 没有标题就不编标题，更没有真序数就不编序数。"""
    if isinstance(no, int):
        return format_id(no)
    return None


def _result_data(result: Any) -> Dict[str, Any]:
    data = getattr(result, "data", None)
    return data if isinstance(data, dict) else {}


def _count_pairs(args: Dict[str, Any], result: Any) -> Tuple[Optional[int], Optional[int]]:
    """(呈现条数, 工具申报的总数)。取不到就都是 None —— 不猜。

    两个数分开是有原因的：grep 的 data 里有 `count`（命中总数）也有 `matches`
    （受 max_matches 限制的实际返回条数），只报一个就等于把"局部"画成"全部"（P11）。
    工具没申报总数时两者相等，那是"我不知道还有更多"，不是"我保证没有更多"。
    """
    data = _result_data(result)
    listed = None
    for key in ("matches", "results", "chapters", "items"):
        val = data.get(key)
        if isinstance(val, list):
            listed = len(val)
            break

    def _int(key: str) -> Optional[int]:
        val = data.get(key)
        return val if isinstance(val, int) else None

    if listed is None:
        declared = _int("total") if _int("total") is not None else _int("count")
        return declared, declared
    declared = _int("total")
    total = declared if declared is not None and declared >= listed else listed
    return listed, total


def _q(text: Any) -> str:
    """把用户/模型给的字词包成「」并截断，防止一句话被超长 query 撑爆。"""
    s = str(text or "").strip().replace("\n", " ")
    if not s:
        return "（空）"
    return f"「{s[:40]}{'…' if len(s) > 40 else ''}」"


# ── 每个工具一句 ──

def _read_file(args, result):
    what, locs = _subject(args)
    return Presentation(KIND_READ, f"读了 {what}", locs)


def _read_story_state(args, result):
    # 这只工具读的是**状态账本**（角色/地点/物品/势力现状、时间线、未回收伏笔），
    # 里面没有人物关系 —— 关系是隔壁 `read_relationships`（下面那枚卡片），
    # 两件事合上一句就成了"过程"里冒充读过一次关系：作者据此以为 agent 查过。
    return Presentation(KIND_READ, "读了故事状态")


def _read_relationships(args, result):
    """查某个人或某个势力的关系。主体就是作者嘴里的那个名字，原样念出去。"""
    subject = str(args.get("subject") or "").strip()
    return Presentation(KIND_READ, f"查了 {_q(subject)} 的关系" if subject
                        else "查了人物与势力关系")


def _read_goal(args, result):
    return Presentation(KIND_PLAN, "回看了当前目标")


def _read_version_diff(args, result):
    what, locs = _subject(args)
    return Presentation(KIND_READ, f"比对了 {what} 的历史版本差异", locs)


def _read_asset_diff(args, result):
    """作者资产的历史差异：那五份文件没有章号也没有文件名可跳，说对**它是什么**就行。

    名字取 `ASSET_LABELS`（对作者说话的名字只有一个产地），不在这里再拼一遍中文；
    取不到（模型给了个陌生 module）就说"作者资产"，不猜是大纲还是设定。
    """
    from app.services.world_bible.assets import ASSET_LABELS

    label = ASSET_LABELS.get(str(args.get("module") or "")) or "作者资产"
    return Presentation(KIND_READ, f"比对了 {label} 的历史版本差异")


def _query_job(args, result):
    return Presentation(KIND_READ, "查了后台任务的进度")


def _grep(args, result):
    count, total = _count_pairs(args, result)
    suffix = f"，命中 {count} 处" if count is not None else ""
    return Presentation(KIND_SEARCH, f"在全书搜了 {_q(args.get('pattern'))}{suffix}",
                        count=count, total=total)


def _glob(args, result):
    count, total = _count_pairs(args, result)
    suffix = f"，找到 {count} 个" if count is not None else ""
    return Presentation(KIND_SEARCH, f"按 {_q(args.get('pattern'))} 找文件{suffix}",
                        count=count, total=total)


def _search_chapters(args, result):
    count, total = _count_pairs(args, result)
    suffix = f"，命中 {count} 处" if count is not None else ""
    return Presentation(KIND_SEARCH, f"在正文里检索了 {_q(args.get('query'))}{suffix}",
                        count=count, total=total)


def _web_search(args, result):
    count, total = _count_pairs(args, result)
    suffix = f"，拿到 {count} 条" if count is not None else ""
    return Presentation(KIND_FETCH, f"上网搜了 {_q(args.get('query'))}{suffix}",
                        count=count, total=total)


def _web_fetch(args, result):
    url = str(args.get("url") or "")
    host = re.sub(r"^https?://", "", url).split("/")[0]
    return Presentation(KIND_FETCH, f"抓取了 {host or '外部页面'}")


def _scan_market(args, result):
    return Presentation(KIND_FETCH, "扫了站外同类作品的数据")


def _write_file(args, result):
    what, locs = _subject(args)
    return Presentation(KIND_EDIT, f"写了 {what}", locs)


def _edit_file(args, result):
    what, locs = _subject(args)
    return Presentation(KIND_EDIT, f"改了 {what}", locs)


def _json_edit(args, result):
    what, locs = _subject(args)
    return Presentation(KIND_EDIT, f"改了 {what} 的结构化字段", locs)


def _edit_world_bible(args, result):
    """作者资产的条目级写入：措辞必须跟着**有没有真的落盘**走。

    `KIND_EDIT` 那一句会对作者说"改动了作品"，而这一条有三条不回盘的路
    （撞见作者填过的字段整次拒绝 / 没找到那个条目 / 那一条没有空格可补）。
    把它们也画成 edit，就是过程面板替 AI 作保 —— 判据与「这一行说了改动了作品，
    就必须真的改动了才配叫 KIND_EDIT」是同一条规矩。
    """
    from app.services.world_bible.assets import ASSET_LABELS

    module = str(args.get("module") or "")
    label = ASSET_LABELS.get(module, "作者资产")
    data = getattr(result, "data", None)
    written = isinstance(data, dict) and bool(data.get("written"))
    if not getattr(result, "success", False) or not written:
        return Presentation(KIND_OTHER, f"{label}：这一次没有改动落地")
    return Presentation(KIND_EDIT, f"改了{label}的条目")


def _create_chapter(args, result):
    """新建章节这一行说了"改动了作品"，也要把**重名**说出来。

    工具回执是给模型看的，这一行是给作者看的（过程面板上他就读这一句）。
    判据只有一个家（`file_tools._duplicate_title_peers`），这里只负责把它端上来；
    名单为空时这一行**一个字都不多**——稳态零噪音，与其余每一段注入同一条纪律。
    """
    title = str(args.get("title") or "").strip()
    head = f"新建了章节《{title}》" if title else "新建了一个章节"
    twins = _result_data(result).get("duplicate_titles")
    twins = twins if isinstance(twins, list) else []
    if twins:
        who = "、".join(
            f"第{t.get('order')}章" for t in twins if isinstance(t, dict)
        )
        return Presentation(KIND_EDIT, f"{head}（这本书里{who}也叫这个名）")
    return Presentation(KIND_EDIT, head)


def _deslop(args, result):
    what, locs = _subject(args)
    return Presentation(KIND_CHECK, f"自检了 {what} 的水位", locs)


def _index_status(args, result):
    return Presentation(KIND_CHECK, "查了索引的覆盖情况")


def _analyze_structure(args, result):
    return Presentation(KIND_CHECK, "分析了章节结构与节奏")


def _extract_l1(args, result):
    what, locs = _subject(args)
    return Presentation(KIND_CHECK, f"抽取了 {what} 的一级索引", locs)


def _reverse_import(args, result):
    return Presentation(KIND_CHECK, "把已有正文反向导入索引")


def _write_short_story(args, result):
    """它给的是**类型规格与逐段字数**，不是草稿。

    这句原本写"生成了一篇样章草稿" —— 而该函数一次模型都不调、只拼字符串，
    从来没有产出过任何正文。作者看到"已生成草稿"却翻不到稿子，
    是本仓清点过的那类失效（呈现替系统下了一个它没做过的结论）。
    """
    label = str((getattr(result, "data", None) or {}).get("story_type") or "").strip()
    return Presentation(KIND_CHECK, f"定了短篇的类型规格{f'（{label}）' if label else ''}")


def _use_capability(args, result):
    """装载/卸下某条能力的说明书。

    画成一档"读"，因为它真的只是把一段说明取进上下文，不动盘。
    `release=true` 那条走另一句：作者看见"卸下"才知道调子为什么会变。
    """
    cid = str(args.get("capability_id") or "").strip() or "某条能力"
    if args.get("release"):
        return Presentation(KIND_READ, f"收起了「{cid}」的说明书")
    return Presentation(KIND_READ, f"取来「{cid}」的说明书")


def _goal_change(args, result):
    return Presentation(KIND_PLAN, "更新了下一步计划")


def _sequential_thinking(args, result):
    n = args.get("thought_number")
    tail = f"（第 {n} 步）" if isinstance(n, int) else ""
    return Presentation(KIND_OTHER, f"往下想了一步{tail}")


def _submit_job(args, result):
    return Presentation(KIND_OTHER, f"派了个后台任务：{args.get('job_type') or '未命名'}")


def _spawn_subagent(args, result):
    """委派：一句话讲清"另外派了一个人去做什么"。

    `job` 与 `subagent` 的分别也在这句里：后台任务是"排一个批处理"，
    委派是"再找一个人"——作者对后者的期待是"它写的东西我也能翻"，
    所以这里不写"提交了个任务"，写"另派了一个助手"。

    这句话**不分成败**：成败是那一站的 `state`（running / ok / error / lost），
    由事件流派生，不是措辞里再写一遍 —— 而且结果要等子跑完才有，
    那句话因此在最重要的那段时间里说不出来。
    """
    task = str(args.get("task") or "").strip()
    tail = f"：{_q(task)}" if task else ""
    return Presentation(KIND_OTHER, f"另派了一个助手去做{tail}" if tail
                        else "另派了一个助手去做一件事")


def _task_done(args, result):
    return Presentation(KIND_OTHER, "声明本轮任务完成")


#: 工具名 → 呈现函数。**注册表里的每个工具都必须在这里出现**，
#: 由 tests/test_tool_presentation.py 守住（漏一个就红）。
PRESENTATIONS: Dict[str, Callable[[Dict[str, Any], Any], Presentation]] = {
    "read_file": _read_file,
    "read_story_state": _read_story_state,
    "read_relationships": _read_relationships,
    "read_goal": _read_goal,
    "read_chapter_version_diff": _read_version_diff,
    "read_asset_version_diff": _read_asset_diff,
    "use_capability": _use_capability,
    "query_job": _query_job,
    "grep": _grep,
    "glob": _glob,
    "search_chapters": _search_chapters,
    "web_search": _web_search,
    "web_fetch": _web_fetch,
    "scan_market": _scan_market,
    "write_file": _write_file,
    "edit_file": _edit_file,
    "json_edit": _json_edit,
    "edit_world_bible": _edit_world_bible,
    "create_chapter": _create_chapter,
    "deslop_chapter": _deslop,
    "index_status": _index_status,
    "analyze_structure": _analyze_structure,
    "extract_chapter_l1": _extract_l1,
    "reverse_import": _reverse_import,
    "write_short_story": _write_short_story,
    "create_goal": _goal_change,
    "update_goal": _goal_change,
    "sequential_thinking": _sequential_thinking,
    "submit_job": _submit_job,
    "spawn_subagent": _spawn_subagent,
    "task_done": _task_done,
}


def present(tool_name: str, args: Optional[Dict[str, Any]], result: Any = None) -> Presentation:
    """把一次工具调用翻译成作者看得懂的话。

    未登记的工具**不静默兜底成 other**：抛不出来（呈现不能拖垮主流程），
    但会把工具名如实写在句子里，让"漏登记"在 UI 上就看得见 ——
    测试负责在 CI 里拦住它，这条负责在漏网时不让作者对着空白猜。
    """
    fn = PRESENTATIONS.get(tool_name)
    if fn is None:
        return Presentation(KIND_OTHER, f"调用了 {tool_name}")
    try:
        return fn(args or {}, result)
    except Exception:  # 呈现失败绝不影响事实：退回工具名本身
        return Presentation(KIND_OTHER, f"调用了 {tool_name}")
