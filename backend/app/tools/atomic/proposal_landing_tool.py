"""`land_pending_proposals` —— 把作者刚授权的那一批待审改动落进正文。

§E5 第二半的"接通"那一半。它买掉的东西很具体：作者每说一句「确认」，
模型手上原本**没有任何一个动作**能把已经挂在审阅闸门里的改动落地
（实测：闸门射程内 90 次成功写入章节正文，81 次（90%）停在待审，29 个工具零采纳入口），
于是它只能烧 15–27 次工具去核盘，再把"我让你改的东西没落盘"这件系统自己造成的矛盾
当发现汇报回去。

三条不变量在这个文件里的形状（原文见 `docs/harness-alignment.md` §E5）：

1. **授权由代码可核对的事实承载**：只读 `user/message` 的 metadata（传输层在锁内快照的
   那份 proposal_id 清单）。工具**没有**"作者说了什么"的参数，也没有"我认为他批准了"的
   通道 —— 让模型能转述授权，就等于把裁决权交回给它：它挑一句作者确实说过、
   意思却无关的话（「把第 3 章再顺一遍」），存在性核对为真而"这句在批准这一批"为假。
2. **一次性 + 绑轮次**：靠的是快照只覆盖"作者按下发送那一刻已经悬着的提案"，
   而落地会把这些提案从 store 消费掉。本轮里模型新提的改动不在清单上 ⇒ 落不了地；
   同一批调第二次 ⇒ 报"这批已不在待审"（契约 5 的幂等）。**不需要再造一张"已消费"表**，
   那是第二份事实。
3. **范围不由模型指定**：参数面是**零**，连章节号都不收 —— 章节从凭据里读，
   也就是作者按下发送时他打开的那一章。`tests/test_pending_landing.py` 用 AST 钉住
   "schema 里没有 proposal_id / chapter / hunk 这三个名字"（§E5 不变量 3 / T4）。
   这一条同时是 §6.7「批量保留不做」的前提：那条判据是"作者当时对着什么"，
   射程锁死当前章之后，那些红绿块就渲染在他眼前，"对着那一段"从风险项变成前提。
   ⚠️ 任何把它扩成"这一轮改过的所有章一起落"的改法都会把前提拆掉，那不在本规格内。

刻意做的取舍：
· **落地复用 HTTP 那条服务函数**（`proposal_landing.land_proposal`，契约 1）。
  两份采纳实现迟早一份改了冲突判据另一份没改 ⇒ 同一个提案点按钮成功、走对话半写。
· **不自算闸门**（契约 3）：这里没有 `gated` 判据，只消费 store 的事实 ——
  已有的封条 `test_rejection_ledger.py::…` 盯着"判据只有一个产地"。
· **三态如实回**（契约 4）：一处 conflict 不阻断其余各份（它们落在不同段落上），
  但绝不把半成功报成全成功，也不报"已落地"当没落地。
"""
from typing import Any, Dict, List

from app.core.logging_config import get_logger
from app.tools.base import (
    Tool, ToolResult,
    ToolCategory, RiskLevel, ok, fail, ErrorCode,
)

logger = get_logger(__name__)


def _project_path():
    """本次工具调用所属作品（运行中取 RunContext，否则取当前打开的那本）。

    与 `file_tools._get_project_path` 同一个理由：全局单例只表示「界面上开着哪本书」。
    """
    from app.langgraph_agent.run_context import current_project_path

    return current_project_path()


def _approval():
    """本轮作者消息上那份授权凭据（没有则 None）。"""
    from app.langgraph_agent.event_log import get_current_event_log
    from app.services.chapter.pending_approval import read

    try:
        return read(get_current_event_log())
    except Exception as e:  # noqa: BLE001 读不到一律按未授权，绝不反过来
        logger.warning(f"⚠️ 授权凭据读取异常（按未授权处理）: {e}")
        return None


async def _land_pending_proposals_fn() -> ToolResult:
    """落地作者这一轮亲口授权的那一批待审改动。零参数 —— 参数面越宽，可求情的面越宽。"""
    from app.services.chapter.chapter_proposal import ChapterProposalStore
    from app.services.chapter.pending_approval import approved_proposal_ids, describe
    from app.services.chapter.proposal_landing import (
        STATUS_APPLIED,
        land_proposal,
    )

    project_path = _project_path()
    if not project_path:
        return fail("没有打开的作品，这次落地无处可落。", ErrorCode.PROJECT_CLOSED)

    record = _approval()
    if not record:
        # 这一句是这个工具最重要的输出。作者没授权 ⇒ 不许找别的路子（重提改动、
        # 绕开闸门、去改 tracking/ 里的账本冒充正文），也**不许替作者猜他的意思**。
        return fail(
            "作者这一轮没有授权保留本章的待审改动，所以一个字都没写。"
            "这不是故障，也不代表改动丢了 —— 它们仍照原样挂在那一章的待审里。"
            "你现在能做的是：把这一轮改了什么照实说清楚，然后告诉作者两个入口"
            "（那一章编辑器顶部点「全保留」，或下一次发消息时勾上"
            "「同时保留本章 N 处待审改动」那一格，N 是他当下看到的处数）。"
            "不要重复提交同一处改动来「绕过」它。",
            ErrorCode.PERMISSION_DENIED,
        )

    chapter_no = record.get("chapter_no")
    ids = approved_proposal_ids(record)
    store = ChapterProposalStore(project_path)
    if chapter_no is None or not ids:
        # 授权成立但那一章当时就没有东西可落：照实说空，不报成功也不报错
        pending_now = store.list_pending(chapter_no) if chapter_no is not None else []
        return ok(
            message=(
                f"作者授权了，但他按下发送那一刻第 {chapter_no} 章没有在审的改动"
                f"（现在挂着 {len(pending_now)} 份，都不在他授权的那一批里 —— "
                "本轮新提的改动不在授权范围内）。要落它们，请让他再看一次。"
            ),
            data={"applied": 0, "authorized_hunks": record.get("hunks", 0)},
        )

    results: List[Dict[str, Any]] = []
    applied = 0
    for pid in ids:
        if store.get(chapter_no, pid) is None:
            results.append({"proposal_id": pid, "status": "not_found", "applied": 0})
            continue
        landing = land_proposal(project_path, chapter_no, pid)
        applied += landing.applied
        results.append({
            "proposal_id": pid,
            "status": landing.status,
            "applied": landing.applied,
            **({"hunk_id": landing.hunk_id, "anchor": landing.anchor}
               if landing.status != STATUS_APPLIED else {}),
        })

    blocked = [r for r in results if r["status"] not in (STATUS_APPLIED, "not_found")]
    landed = [r for r in results if r["status"] == STATUS_APPLIED]
    remaining = len(store.list_pending(chapter_no))

    # 一句"已经不在待审里了"而不是报错：模型重试是常态（契约 5）。
    # 报错误导它"换个方式再试一次"，而这里正确动作就是别再试。
    if not landed and not blocked:
        return ok(
            message=(
                f"这批已不在待审里了（第 {chapter_no} 章授权的那 {len(ids)} 份"
                "都已处理过：落地的进了正文，被作者改掉的被摘走）。"
                f"当前该章待审 {remaining} 份。不要再重复提交同一处改动。"
            ),
            data={"applied": 0, "already_gone": len(ids), "remaining": remaining},
        )

    head = f"已落地 {applied} 处改动（第 {chapter_no} 章，{len(landed)} 份提案）。"
    if blocked:
        detail = "；".join(
            f"{r['status']}"
            + (f" @{r.get('anchor')}" if r.get("anchor") else "")
            for r in blocked
        )
        body = (
            f"另有 {len(blocked)} 份落不了地：{detail}。"
            "那些地方作者在你提交之后动过原文，改动仍挂在待审里 —— 不要重提，"
            "请把这一处原样讲给作者，让他重新审阅后再决定。"
        )
    else:
        body = f"该章还剩 {remaining} 份待审（不在作者这次授权的那一批里）。"
    logger.info(f"📥 对话通道落地：{head} {body}｜凭据：{describe(record)}")
    return ok(
        message=f"{head} {body}",
        data={
            "applied": applied,
            "remaining": remaining,
            "landed": len(landed),
            "blocked": len(blocked),
            "results": results,
        },
    )


land_pending_proposals_tool = Tool(
    name="land_pending_proposals",
    description=(
        "把**作者这一轮明确授权过**的那些待审改动写进正文（等价于他自己在编辑器顶部点"
        "「全保留」，只是由他在发消息时勾一下开关）。"
        "什么时候用：作者说「确认 / 我批了 / 全部放行」，而你的改动还挂在该章的审阅闸门里。"
        "本工具不接受任何参数：落地范围只认作者按下发送那一刻后端快照下来的那一批 —— "
        "你不能指定章节、不能挑提案、也不能替作者点头。"
        "他没授权时会返回一句「没有授权」，那时照实转述，不要试图换别的方式落盘。"
        "新建章与非章节文件本来就不经闸门，不需要用它。"
    ),
    category=ToolCategory.MUTATE,
    # 风险等级 MEDIUM 而不是 HIGH：它能改作者的手稿，但**必须有作者显式授权才动得起来**，
    # 而授权那条通道默认关闭、绑本轮、锁当前章。真正的高危动作（无凭据落盘）它做不到。
    risk_level=RiskLevel.MEDIUM,
    parameters=[],
    function=_land_pending_proposals_fn,
)
