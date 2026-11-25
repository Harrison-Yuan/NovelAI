"""人物关系与势力归属的查询工具 —— 关系图谱界面删掉之后，agent 的读接口。

为什么是"按需工具 + 常驻一行指路"，而不是把关系全量注入：关系条数随书写增长，
常驻前缀每轮都付；而这段代码自己量过一条 —— `use_capability` 61 轮只被调用 1 次，
说明"写在按需侧的东西，被走概率的上界就是它被展开的次数"。所以两件事都要做：
工具在（这里），指路进常驻段（`prompt_registry/providers/builtin.py:foundation_section`）。

数据只有三个产地，**不新增存储**：
· 作者手填的人名关系 `Character.relationships`（事实源）
· 势力名册 `Organization.leader / members / hierarchy`（事实源）
· 正文自动抽出的关系 `L1 graph_data.edges`（投影，经 `services/graph/projection.py` 现算）
手填覆盖同向抽取边的那条合并规则不再写第二遍，直接复用
`projection.merge_user_relationships`。

三档返回（不许折成同一句话，这是本仓反复付过账的那类病）：
· 参数不对 / 同名歧义 → `INVALID_INPUT`，把候选念出来让模型重调
· 书里没有这个人/势力 → `NOT_FOUND` + 近似名
· 人有、但没有一条关系 → `OK` + `DataGrade.EMPTY` + 说清"为什么空"
  （手填没写？还是章节还没提取？——这两种空对下一步动作的影响完全不同）
"""

from difflib import get_close_matches
from typing import Any, Dict, List, Sequence, Set, Tuple

from app.core.entitlements import check_feature
from app.core.logging_config import get_logger
from app.services.chapter.chapter_identity import format_id
from app.services.graph.projection import (
    RelationshipEdge,
    get_projection,
    merge_user_relationships,
)
from app.services.world_bible import WorldBibleManager
from app.services.world_bible.models import character_names, is_adopted
from app.tools.atomic.file_tools import _get_project_path
from app.tools.base import (
    DataGrade,
    ErrorCode,
    ParameterType,
    Tool,
    ToolCategory,
    ToolParameter,
    ToolResult,
    fail,
    ok,
)

logger = get_logger(__name__)

#: 每一格最多念多少条。关系是"看得见的少量事实"，不是账本；
#: 截断必须自己说出来（下面 `_more`），不许让模型把"没列出来"读成"不存在"。
_DEFAULT_LIMIT = 50


def _user_edges(wb) -> Tuple[RelationshipEdge, ...]:
    """作者手填的关系 → 统一边。只收**已采纳**的条目。

    `is_adopted` 是 agent 可见性的唯一产地（契约 40）：`adoption=pending` 的条目
    agent 读不到，这里也不许读 —— 否则"待打标的草稿"会以事实口吻进入上下文。
    """
    edges: List[RelationshipEdge] = []
    for char in wb.characters.characters:
        if not is_adopted(char):
            continue
        own = _names_of(char)
        for rel in char.relationships:
            target = (rel.target or "").strip()
            # 自指要按**所有叫法**认（判据 `models.character_names`）：只比正名的话，
            # 「陆沉 → 沉兄：师兄」这条边会留在图上，读的人以为书里另有一个叫沉兄的。
            # 写侧已经拦了（`characters_new` 的 PUT 与 `fill` 的两道闸），这里兜住
            # 那条规矩之前落盘的旧形状 —— 读口不许把脏数据原样念给模型。
            if not target or target in own:
                continue
            edges.append(RelationshipEdge(
                source=char.name,
                target=target,
                relation_type=(rel.type or "关系").strip(),
                sentiment=0.0,
                chapter_no=0,          # 手填关系没有章节坐标（作者没填，别编一个）
                origin="user",
            ))
    return tuple(edges)


def _names_of(char) -> Set[str]:
    """一个人对外的所有叫法：正名 + 别名。查关系时两边都要认。

    判据本体在 `models.character_names` —— 写侧（拦自己当自己的关系对象）与这里
    用的是同一把尺子，两支各数一遍别名的话，"写得进去、读得出来"就是两个答案。
    """
    return character_names(char)


def _edge_line(edge: RelationshipEdge) -> str:
    where = f"（{format_id(edge.chapter_no)}）" if edge.chapter_no > 0 else ""
    return f"- {edge.source} → {edge.target}：{edge.relation_type}{where}"


def _trunc(total: int, shown: int) -> str:
    """截断必须自己说 —— 模型不会数，它只会以为"只有这些"。

    计数取**未截断的总数**，不是 `len(展示用的那一列)`：后者恒等于 limit，
    这条提示就永远不会出现（第一版正是这么写错的）。
    """
    if total <= shown:
        return ""
    return f"\n…还有 {total - shown} 条没列出来（用 limit 调大，或换个更具体的主体）"


def _coverage_note(project_path, wb, projection) -> str:
    """两处缺口各说一句 —— "没读到"与"不存在"不是一件事。

    ① 待打标的条目：作者/agent 新建但还没认的，agent 读不到，必须说出来；
    ② 还没提取的章节：关系只能从**已有 L1 的章节**里抽，没提取的那几章在关系上
       是一片空白，不是"这几章没人际关系"。
    """
    lines: List[str] = []

    pending_chars = sum(1 for c in wb.characters.characters
                        if not is_adopted(c) and (c.relationships or c.name))
    pending_orgs = sum(1 for o in wb.worldbuilding.organizations if not is_adopted(o))
    if pending_chars or pending_orgs:
        bits = []
        if pending_chars:
            bits.append(f"人物 {pending_chars} 条")
        if pending_orgs:
            bits.append(f"势力 {pending_orgs} 条")
        lines.append(
            f"\n⚠️ 另有待作者打标的条目（{'、'.join(bits)}）本次**没有读**——"
            "它们是草稿，作者在面板上认了才算设定。不要把它们当事实引用。"
        )

    try:
        from app.novel_services import chapter_utils

        live = {ch.chapter_no for ch in chapter_utils.list_chapters(project_path)}
    except Exception:  # noqa: BLE001
        live = set()
    folded = {c for c in (projection.chapters or ()) if isinstance(c, int)}
    missing = sorted(live - folded)
    if missing:
        shown = "、".join(format_id(c) for c in missing[:10])
        more = f" 等 {len(missing)} 章" if len(missing) > 10 else ""
        lines.append(
            f"\n⚠️ 这些章还没提取过（{shown}{more}）：关系只能从已提取的章节里抽，"
            "没提取的章节在关系上是一片空白，不是「没有关系」。要先看缺口用 index_status。"
        )
    return "".join(lines)


def _suggest(subject: str, known: Sequence[str]) -> str:
    near = get_close_matches(subject, list(known), n=3, cutoff=0.5)
    return f"。近似名：{'、'.join(near)}" if near else ""


def _character_payload(char, merged, wb, limit: int) -> Dict[str, Any]:
    names = _names_of(char)
    outgoing = [e for e in merged.relationships if e.source in names]
    # 双向：别人把我写成 target 的那些边，查我时也必须看得到。
    # 只建出边的话，"A 说 B 是我师父"在查 B 时会整个消失 —— 那是最难发现的一类漏答。
    incoming = [e for e in merged.relationships if e.target in names]
    factions = [
        {"name": o.name, "role": ("首领" if o.leader in names else "成员"),
         "leader": o.leader or "", "members": list(o.members or [])}
        for o in wb.worldbuilding.organizations
        if is_adopted(o) and (o.leader in names or set(o.members or ()) & names)
    ]
    return {
        "subject": char.name,
        "kind": "character",
        "aliases": [a for a in (char.aliases or []) if a],
        "outgoing": [_edge_line(e) for e in outgoing[:limit]],
        "incoming": [_edge_line(e) for e in incoming[:limit]],
        "factions": factions,
        "counts": {
            "outgoing": len(outgoing),
            "incoming": len(incoming),
            "factions": len(factions),
            "user_edges": sum(1 for e in outgoing + incoming if e.origin == "user"),
            "extracted_edges": sum(1 for e in outgoing + incoming if e.origin == "l1"),
        },
        "truncated": len(outgoing) > limit or len(incoming) > limit,
    }


def _organization_payload(org, merged, wb, limit: int) -> Dict[str, Any]:
    members = [m for m in (org.members or []) if m]
    member_set = set(members)
    if org.leader:
        member_set.add(org.leader)
    # 与这个势力有关的边：一端是势力名本身（"陆沉 → 净化司：隶属"）
    touching = [e for e in merged.relationships
                if e.source == org.name or e.target == org.name]
    # 势力**内部**的成员之间关系：这才是"势力关系"真正想知道的那一层。
    internal = [e for e in merged.relationships
                if e.source in member_set and e.target in member_set]
    return {
        "subject": org.name,
        "kind": "organization",
        "type": org.type or "",
        "leader": org.leader or "",
        "members": members,
        "hierarchy": [h for h in (org.hierarchy or []) if h],
        "touching": [_edge_line(e) for e in touching[:limit]],
        "internal": [_edge_line(e) for e in internal[:limit]],
        "counts": {
            "members": len(members),
            "touching": len(touching),
            "internal": len(internal),
        },
        "truncated": len(touching) > limit or len(internal) > limit,
    }


def _referenced_payload(subject: str, merged, wb, limit: int) -> Dict[str, Any]:
    """关系里被提到、但**还没有建档**的名字。

    作者可以写"对方还没建档"的关系（旧的 AddRelationshipDialog 明确支持这种 ghost）。
    这类主体必须查得到：否则作者写下的「甲 → 乙（师父）」在查乙时会整个消失，
    而模型会据此断言"乙没有任何关系"—— 那是最难发现的一类漏答。
    """
    outgoing = [e for e in merged.relationships if e.source == subject]
    incoming = [e for e in merged.relationships if e.target == subject]
    factions = [
        {"name": o.name, "role": ("首领" if o.leader == subject else "成员"),
         "leader": o.leader or "", "members": list(o.members or [])}
        for o in wb.worldbuilding.organizations
        if is_adopted(o) and (o.leader == subject or subject in (o.members or ()))
    ]
    return {
        "subject": subject,
        "kind": "referenced",       # 只在关系/名册里出现，没有独立档案
        "aliases": [],
        "outgoing": [_edge_line(e) for e in outgoing[:limit]],
        "incoming": [_edge_line(e) for e in incoming[:limit]],
        "factions": factions,
        "counts": {
            "outgoing": len(outgoing),
            "incoming": len(incoming),
            "factions": len(factions),
            "user_edges": sum(1 for e in outgoing + incoming if e.origin == "user"),
            "extracted_edges": sum(1 for e in outgoing + incoming if e.origin == "l1"),
        },
        "truncated": len(outgoing) > limit or len(incoming) > limit,
    }


async def _read_relationships_fn(subject: str = "", limit: int = _DEFAULT_LIMIT) -> ToolResult:
    """查一个人或一个势力的关系。`subject` 必填（validation 层已挡缺失）。"""
    # 进程内挂点（L1-1）：这项能力没有独立 HTTP 端点，它由 agent 调用 —— 与
    # 「结构与节奏分析」同一种形状。放在 try 之外，被拦时不许落到兜底 except
    # 变成一句"读取关系失败"（那会把"档位没解锁"伪装成故障）。
    check_feature("人物关系与势力管理")
    project_path = _get_project_path()
    if not project_path:
        return fail("未打开任何作品项目", ErrorCode.PROJECT_CLOSED)

    subject = (subject or "").strip()
    if not subject:
        # 走到这里说明调用方绕过了参数校验。空不是"没查到"，是"没说要查谁"。
        return fail("subject 不能为空：要给一个人名或势力名", ErrorCode.INVALID_INPUT)

    try:
        limit = _DEFAULT_LIMIT if not limit or limit <= 0 else int(limit)
        wb = WorldBibleManager.get_instance(project_path)
        # ⚠️ 先问盘**读不读得懂**，再判"查无此人"。`WorldBibleManager` 对
        # `AuthorAssetUnreadable` 的处置是交回一份空模型（不 catch、不登记指纹），
        # 所以盘上那份 `characters.json` 结构坏掉时，在这里长得跟"这本书还没有角色"一模一样，
        # 而模型会把"作品里没有叫陆沉的人物"当成事实写进结论。
        # 同一个事实的另一个消费者（`readiness.py` 那一格）问的是 `storage.read_error`，
        # 判据不许有第二个产地：常驻段说真话、工具说假话同时在场才是最难查的那种。
        unreadable = wb.storage.read_error("characters") or wb.storage.read_error("worldbuilding")
        if unreadable is not None:
            return fail(
                f"角色或设定这两份文件我们读不懂（{unreadable.reason}），"
                "所以这里查不到任何关系。这**不等于**这本书没有角色、也没有关系 —— "
                "别把它当成「没有」写进结论，先让作者知道那份文件坏了。",
                ErrorCode.INTERNAL,
            )
        projection = merge_user_relationships(get_projection(project_path), _user_edges(wb))

        chars = [c for c in wb.characters.characters
                 if is_adopted(c) and subject in _names_of(c)]
        orgs = [o for o in wb.worldbuilding.organizations
                if is_adopted(o) and (o.name or "").strip() == subject]
        hits = len(chars) + len(orgs)

        if hits == 0:
            known: List[str] = []
            for c in wb.characters.characters:
                if is_adopted(c):
                    known.extend(n for n in _names_of(c))
            known.extend(o.name for o in wb.worldbuilding.organizations
                         if is_adopted(o) and o.name)

            # 没有独立档案，但名字出现在某条关系或某个势力名册里 —— 也查得到。
            # 这是"作者写过但还没建档"的那一类（ghost 关系），不许读成"不存在"。
            ref = _referenced_payload(subject, projection, wb, limit)
            if ref["counts"]["outgoing"] or ref["counts"]["incoming"] or ref["factions"]:
                note = _coverage_note(project_path, wb, projection)
                lines = [
                    f"「{subject}」还没有独立的人物/势力档案，但它在关系记录里出现过。",
                    "\n要把它变成正式设定，需要作者在世界圣经里建档；"
                    "在那之前，下面这些关系只按记录原样念，不替它补身份。",
                ]
                if ref["outgoing"]:
                    lines.append("\n他/她对外的关系：" + "".join("\n" + x for x in ref["outgoing"]))
                    lines.append(_trunc(ref["counts"]["outgoing"], len(ref["outgoing"])))
                if ref["incoming"]:
                    lines.append("\n别人对他/她的关系：" + "".join("\n" + x for x in ref["incoming"]))
                    lines.append(_trunc(ref["counts"]["incoming"], len(ref["incoming"])))
                if ref["factions"]:
                    lines.append("\n出现在这些势力名册里：" + "；".join(
                        f"{f['name']}（{f['role']}）" for f in ref["factions"]))
                return ok(data=ref, message="\n".join(lines).strip() + note)

            return fail(
                f"作品里没有叫「{subject}」的人物或势力{_suggest(subject, known)}。"
                "它可能还没建档（先看作者地基/设定），或者用了别的叫法。",
                ErrorCode.NOT_FOUND,
            )

        if hits > 1:
            cands = [f"{c.name}（人物）" for c in chars] + [f"{o.name}（势力）" for o in orgs]
            return fail(
                f"「{subject}」对应多条记录：{'、'.join(cands)}。"
                "换成唯一的名字再查一次（重名时用 role 或上下文区分）。",
                ErrorCode.INVALID_INPUT,
            )

        note = _coverage_note(project_path, wb, projection)

        if chars:
            char = chars[0]
            payload = _character_payload(char, projection, wb, limit)
            total = payload["counts"]["outgoing"] + payload["counts"]["incoming"]
            if total == 0 and not payload["factions"]:
                return ok(
                    data=payload,
                    message=(
                        f"「{char.name}」已在人物设定里，但没有任何关系记录。\n"
                        "两种可能，处理方式不同：\n"
                        "  · 作者还没手填关系 → 这份关系表是空的，不代表他没有关系\n"
                        "  · 相关章节还没提取（L1）→ 关系只能从已提取章节里抽\n"
                        "别据此断言「他和谁都没关系」。"
                        + note
                    ),
                    grade=DataGrade.EMPTY,
                )
            lines = [f"「{char.name}」的关系（发出 {payload['counts']['outgoing']} 条 / "
                     f"收到 {payload['counts']['incoming']} 条，"
                     f"手填 {payload['counts']['user_edges']} / 抽取 {payload['counts']['extracted_edges']}）"]
            if payload["outgoing"]:
                lines.append("\n他/她对外的关系：" + "".join("\n" + x for x in payload["outgoing"]))
                lines.append(_trunc(payload["counts"]["outgoing"], len(payload["outgoing"])))
            if payload["incoming"]:
                lines.append("\n别人对他/她的关系：" + "".join("\n" + x for x in payload["incoming"]))
                lines.append(_trunc(payload["counts"]["incoming"], len(payload["incoming"])))
            if payload["factions"]:
                lines.append("\n所属势力：" + "；".join(
                    f"{f['name']}（{f['role']}）" for f in payload["factions"]))
            return ok(data=payload, message="\n".join(lines).strip() + note)

        org = orgs[0]
        payload = _organization_payload(org, projection, wb, limit)
        if not payload["members"] and not payload["leader"] and not payload["touching"]:
            return ok(
                data=payload,
                message=(
                    f"「{org.name}」已在势力设定里，但首领、成员、层级都是空的，"
                    "也没有任何关系边指向它。\n"
                    "这不等于这个势力没有成员——可能只是名册还没填。别据此编造成员。"
                    + note
                ),
                grade=DataGrade.EMPTY,
            )
        lines = [f"「{org.name}」（势力）"]
        if payload["leader"]:
            lines.append(f"首领：{payload['leader']}")
        if payload["members"]:
            lines.append(f"成员（{len(payload['members'])}）：{'、'.join(payload['members'])}")
        if payload["hierarchy"]:
            lines.append(f"层级：{'；'.join(payload['hierarchy'])}")
        if payload["touching"]:
            lines.append("\n与外部的关系：" + "".join("\n" + x for x in payload["touching"]))
            lines.append(_trunc(payload["counts"]["touching"], len(payload["touching"])))
        if payload["internal"]:
            lines.append("\n成员之间的关系：" + "".join("\n" + x for x in payload["internal"]))
            lines.append(_trunc(payload["counts"]["internal"], len(payload["internal"])))
        if not payload["internal"]:
            lines.append("\n（成员之间暂无关系记录——要查某个成员的具体关系，换查那个人）")
        return ok(data=payload, message="\n".join(lines).strip() + note)

    except Exception as e:  # noqa: BLE001
        logger.error(f"读取关系失败: {e}")
        return fail(f"读取关系失败: {e}", ErrorCode.INTERNAL)


read_relationships_tool = Tool(
    name="read_relationships",
    description=(
        "查询人物关系与势力归属。给一个人名（或别名），返回他/她对外的关系、"
        "别人对他/她的关系、以及他/她属于哪些势力；给一个势力名，返回首领、成员、层级"
        "和成员之间的关系。"
        "数据来自作者手填的关系、势力名册，以及从已写正文自动抽出的关系。"
        "设计新冲突、安排对手戏、写多人场面之前都应该先查一次，避免把关系写矛盾。"
        "只读，没有副作用。"
    ),
    category=ToolCategory.READ,
    parameters=[
        ToolParameter(
            name="subject", type=ParameterType.STRING, required=True,
            description="人物名或别名，或势力名。必须是具体的一个名字，不能为空",
        ),
        ToolParameter(
            name="limit", type=ParameterType.INTEGER, required=False,
            description=f"每一格最多返回多少条，默认 {_DEFAULT_LIMIT}",
        ),
    ],
    function=_read_relationships_fn,
)
