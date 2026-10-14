"""把"本次运行递给网关的用户凭据"绑进当前执行段。

它只做一件事：读 `Authorization: Bearer …`，绑到 `app.core.gateway` 里的**那一个**
contextvar 上，请求结束就恢复。**不验证、不解析、不判断**这个串是什么——本地进程没有
验签所需的东西（`HS256` 的验签密钥就是签发密钥，把验签能力打进分发包等于把签发权交给
客户端，见 launch-checklist 3c 的⑤），"这个人是谁、还算不算数"由网关回答。
这里只要多做一步"看起来像校验"的事，鉴权就有了第二个产地。

为什么是中间件而不是在 `deps.get_current_user` 里顺手 set：那个依赖是**同步函数**，
FastAPI 会把它丢进 worker thread 执行，线程里 set 的 contextvar **带不回**事件循环那个任务
——写出来就是"有时能用、有时读到空"那种随调度变的错。中间件跑在请求自己的任务上下文里，
往下游（端点、SSE 生成器、`asyncio.create_task` 起的子运行）都可见。
"""

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.gateway import bearer_from_authorization, bind_credential, reset_credential


class CredentialBindingMiddleware(BaseHTTPMiddleware):
    """请求进来时绑，请求出去时恢复（异常与流式响应同样走 `finally`）。"""

    async def dispatch(self, request: Request, call_next) -> Response:
        token = bind_credential(
            bearer_from_authorization(request.headers.get("Authorization", ""))
        )
        try:
            return await call_next(request)
        finally:
            reset_credential(token)
