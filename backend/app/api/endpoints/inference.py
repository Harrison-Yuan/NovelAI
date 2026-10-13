"""推理网关的对话补全入口（L0-2 第 2 格）：OpenAI 兼容协议，逐帧透传。

为什么是"透传"而不是"解析后重新组装"：

1. **上层唯一的自救判据活在状态码与错误正文里**。`ContextOverflowError`
   （`llm/base.py:looks_like_context_overflow`）是从 `HTTP 400 + 正文里的措辞`判出来的，
   客户端 Provider 拿到类型化错误才会去压缩消息链重试。网关只要改写状态码、
   或者把上游正文换成一句自己的"转发失败"，**自动压缩就地死掉**，
   而表现是"长对话偶发直接报错"——最难查的那种。
2. **流式的语义细节已经有唯一的解析地**：`#reasoning` 增量、按 index 聚合的
   `tool_calls` 分片、最后一帧的 `usage`（`llm/response.usage` 唯一来源）。
   网关重述一遍这套协议 = 第二个产地，两边一漂移，故障只会出现在两进程之间
   ——L0-1 实测过这类形状有多难查。

所以这一层的职责严格限定为三件：**认出模型别名 → 换成上游（厂商 key 与厂商模型 id）
→ 原样搬运字节**。配额与记账在第 3 格接进来，接的位置是"转发之前"与"usage 帧之后"，
不改协议、不改状态码。

别名 → 厂商 id 的翻译权在这里，不在桌面端：桌面端只知道自己那套产品别名
（`llm_config.MODEL_MAPPING` 的键）。两边都认识厂商 id 就会出现第二个模型 id 产地。
"""

import json
from typing import Any

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse

from app.api.deps import get_current_user
from app.core.llm_config import llm_config
from app.core.logging_config import get_logger

logger = get_logger(__name__)

router = APIRouter()

#: 非流式请求的上限。上游一次生成 384K 输出是能发生的，宁可让它长，
#: 也不要网关先超时——那会把"上游还在生成"变成"客户端看到 500"。
NON_STREAM_TIMEOUT_SECONDS = 600.0


def _make_client(timeout: float) -> httpx.AsyncClient:
    """发上游请求的客户端工厂——存在的唯一理由是**让透传可被测试**。

    直接把 `httpx.AsyncClient(...)` 写在调用点上，"4xx 的正文一个字都没被改写"
    这条最要紧的性质就得接一个真上游才能验；而它恰恰是最容易在重构中被"顺手
    包一层错误处理"毁掉的那条。
    """
    return httpx.AsyncClient(timeout=timeout)


def _stream_timeout(payload: dict[str, Any]) -> float:
    """流建立的超时按预期生成长度放大（与客户端 Provider 同一把算法）。

    为什么不复用 provider 的那个私有方法：它绑在 provider 实例上，而网关这一侧
    刻意不实例化 provider（实例化就等于在网关里再走一遍客户端的解析路径）。
    """
    max_tokens = payload.get("max_tokens") or 1000
    return min(max(float(max_tokens) / 1000 * 20, 120.0), 600.0)


def resolve_upstream(alias: str) -> dict[str, Any]:
    """别名 → 上游三元组（base_url / 厂商 key / 厂商模型 id）。

    走 `llm_config.get_model_config`，因为**角色解析只在它那一处**：本模块被加载时
    进程必然是 gateway 角色（路由白名单保证），于是它给出的是上游配置而不是网关配置。
    未配 key / 不认识的别名都在这里变成一次明确的 ValueError，由端点翻成 4xx。
    """
    return llm_config.get_model_config(alias)


@router.post("/chat/completions")
async def chat_completions(
    request: Request,
    current_user=Depends(get_current_user),
):
    """OpenAI 兼容的转发：请求体原样进、上游响应原样出（状态码与正文都不动）。"""
    try:
        payload = await request.json()
    except json.JSONDecodeError:
        raise _bad_request("请求体不是合法 JSON")

    if not isinstance(payload, dict):
        raise _bad_request("请求体必须是 JSON 对象")

    alias = payload.get("model")
    if not alias:
        raise _bad_request("缺少 model（用产品侧的模型别名）")

    try:
        upstream = resolve_upstream(alias)
    except ValueError as e:
        # 别名不认识是客户端的错（400），平台侧没配 key 是运营方的错（500）：
        # 分不开就会让人跑去查客户端。
        status = 400 if "不支持的模型" in str(e) else 500
        raise HTTPException(status_code=status, detail=str(e))

    body = {**payload, "model": upstream["model"]}
    url = f"{upstream['base_url'].rstrip('/')}/chat/completions"
    headers = {
        "Authorization": f"Bearer {upstream['api_key']}",
        "Content-Type": "application/json",
    }

    if payload.get("stream"):
        return await _forward_streaming(url, headers, body, current_user.id, alias)
    return await _forward_buffered(url, headers, body, current_user.id, alias)


async def _forward_buffered(
    url: str, headers: dict, body: dict, user_id: Any, alias: str
) -> Response:
    async with _make_client(NON_STREAM_TIMEOUT_SECONDS) as client:
        resp = await client.post(url, json=body, headers=headers)
    logger.info(f"🔀 网关转发（非流式）user={user_id} model={alias} upstream={resp.status_code}")
    return Response(
        content=resp.content,
        status_code=resp.status_code,
        media_type=resp.headers.get("content-type", "application/json"),
    )


async def _forward_streaming(
    url: str, headers: dict, body: dict, user_id: Any, alias: str
) -> StreamingResponse:
    client = _make_client(_stream_timeout(body))
    try:
        upstream_resp = await client.send(
            client.build_request("POST", url, json=body, headers=headers), stream=True
        )
    except Exception:
        await client.aclose()
        raise

    async def relay():
        try:
            # aiter_raw：不做任何解码/重组，上游发什么就转什么。
            # 4xx 也一样搬出去——超长的那句"reason"只存在于正文里。
            async for chunk in upstream_resp.aiter_raw():
                yield chunk
        finally:
            await upstream_resp.aclose()
            await client.aclose()

    logger.info(f"🔀 网关转发（流式）user={user_id} model={alias} upstream={upstream_resp.status_code}")
    return StreamingResponse(
        relay(),
        status_code=upstream_resp.status_code,
        media_type=upstream_resp.headers.get("content-type", "text/event-stream"),
    )


def _bad_request(detail: str) -> HTTPException:
    """网关**自己**的失败（请求不成形、缺 model）。

    刻意不新造异常类：`HTTPException` 走全局处理器，出参形状与其它端点一致。
    上游的失败不在这里——那是一条都不许动的透传（见模块 docstring 第 1 条）。
    """
    return HTTPException(status_code=400, detail=detail)
