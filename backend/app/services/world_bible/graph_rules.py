"""大纲因果图的**不变量**（唯一产地）：无环 + 主线单一路径。

为什么单独一只文件：这两条不是"画布的手感"，而是**文件能不能读**的形状约束 ——
`Edge` 的文档写着「图必须无环」「main 边构成单一路径」，而写侧（作者面与 agent 面）
两条通路都得用同一套判断。放在任何一侧都会长出第二份，改一处忘一处。

两条不变量各自的理由：

· **无环**：因果绕回自己就不是因果，而且布局（拓扑排序）与"主线顺序"都会失去意义。
· **主线单一路径**：读者只能按顺序读 —— 每个事件至多一个主线后继、至多一个主线前驱，
  否则"第 3 章之后读哪一场"就没有唯一答案。分叉 / 合入仍然允许，但那些边是**支线**。

⚠️ 这里只说**结构事实**（哪条边不成、为什么），不说"你应该怎么写"：
文案由调用方交给作者 / 模型，这一层不替人做决定。
"""
from __future__ import annotations

from typing import Any, Dict, Iterable, List, Optional, Set


def _s(value: Any) -> str:
    return str(value or "")


def edge_problem(
    event_ids: Iterable[str],
    edges: Iterable[Any],
    from_id: str,
    to_id: str,
    main: bool,
    *,
    skip_id: Optional[str] = None,
) -> Optional[str]:
    """这条边能不能加；能就交回 `None`，不能就交回**一句说得清**的理由。

    `skip_id` = 正在改的那一条（update 时它自己不算"已存在"）。`edges` 里只用到
    `id` / `from_id` / `to_id` / `main` 四个属性，所以调用方交模型列表或 dict 都行。
    """
    src, dst = _s(from_id), _s(to_id)
    known: Set[str] = {_s(e) for e in event_ids}
    for side, value in (("from_id", src), ("to_id", dst)):
        if value not in known:
            return f"「{value}」不是一场戏：edges 的 {side} 必须指向大纲里已有的一场戏"
    if src == dst:
        return "一场戏不能引出它自己（from_id 与 to_id 相同）"

    others: List[Any] = [e for e in edges if _s(_field(e, "id")) != _s(skip_id)]
    for edge in others:
        if _s(_field(edge, "from_id")) == src and _s(_field(edge, "to_id")) == dst:
            return f"这两场戏之间已经有一条边了（{src} → {dst}）"

    # 成环：在**其它边**上，从终点能不能走回起点
    adjacency: Dict[str, List[str]] = {}
    for edge in others:
        adjacency.setdefault(_s(_field(edge, "from_id")), []).append(_s(_field(edge, "to_id")))
    stack: List[str] = [dst]
    seen: Set[str] = {dst}
    while stack:
        at = stack.pop()
        if at == src:
            return f"这样连会成环：{dst} 已经能走回 {src}"
        for nxt in adjacency.get(at, []):
            if nxt not in seen:
                seen.add(nxt)
                stack.append(nxt)

    if main:
        for edge in others:
            if bool(_field(edge, "main")) and _s(_field(edge, "from_id")) == src:
                eid = _s(_field(edge, "id"))
                return (
                    f"「{src}」已经有一条主线后继（{eid}）：主线是读者读的顺序，只能有一条。"
                    "要换主线请先删掉那条；分叉请把这条建成支线（main=false）"
                )
        for edge in others:
            if bool(_field(edge, "main")) and _s(_field(edge, "to_id")) == dst:
                eid = _s(_field(edge, "id"))
                return (
                    f"「{dst}」已经有一条主线前驱（{eid}）：主线是读者读的顺序，只能有一条。"
                    "要换主线请先删掉那条；合入请把这条建成支线（main=false）"
                )
    return None


def _field(item: Any, name: str) -> Any:
    """模型或 dict 都读得出同一格（`getattr` 对 dict 不成立）。"""
    if isinstance(item, dict):
        return item.get(name)
    return getattr(item, name, None)
