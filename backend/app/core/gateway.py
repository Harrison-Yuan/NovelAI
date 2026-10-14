"""推理网关的**入口形状**：路径拼法、Bearer 的读法、以及"递给网关的用户凭据"的存放处。

为什么单开一个模块：桌面端拼 provider 的 `base_url`、网关端认领路由、测试对拍三者
必须用同一个字符串。今天它在两处各写一遍，写歪一格的后果是"桌面端调网关必 404"——
而这个 404 只在真连上网关那一刻才出现，源码态的 1300 多条测试一条都碰不到它
（L0-1 已经把这类"只在两进程之间坏"的形状实测过一遍了）。

凭据也住在这里，理由与拼法同源：它必须只有**一个**产地。绑在 Provider 实例上不行
（实例是进程级缓存的，凭据属于一次运行而不是一个对象），当参数往七处出网点一路传也不行
（每一层签名都留一个"谁都可能填错"的口）。contextvar 让"这次运行是谁在打网关"跟着执行段走：
请求由 auth 中间件绑，后台活儿由 `credential_segment` 在**执行那一刻**绑它入队时捕获的快照。
"""

from contextlib import contextmanager
from contextvars import ContextVar, Token
from typing import Iterator

from app.core.settings import API_V1_STR

#: 网关上推理代理那一段路由的前缀（在 `API_V1_STR` 之下）
INFERENCE_PREFIX = "/inference"

#: OpenAI 兼容的对话补全路径（Provider 会往 base_url 后面拼这一段）
CHAT_COMPLETIONS_PATH = "/chat/completions"

#: 平台侧模型清单的路径（桌面端问"哪些模型真能服务"就打这一段，见 3b）
INVENTORY_PATH = "/models"

#: `Authorization` 方案名（大小写不敏感地剥掉它）
BEARER_PREFIX = "bearer "

_current_credential: ContextVar[str] = ContextVar("ainovel_gateway_credential", default="")


def bearer_from_authorization(header_value: str) -> str:
    """从 `Authorization` 头里取凭据；不是 `Bearer …` 就是空串。

    这条小规则也只写一处（`deps.py` 的鉴权与中间件的绑定共用它）。之前两处各写一遍
    `startswith("Bearer ")`，而那是**大小写敏感**的——RFC 里 scheme 不区分大小写，
    两处漂移的结局是"一处认一处不认"，比写错更难查。
    """
    value = (header_value or "").strip()
    if not value.lower().startswith(BEARER_PREFIX):
        return ""
    return value[len(BEARER_PREFIX):].strip()


def bind_credential(credential: str) -> Token[str]:
    """把凭据绑到当前执行段上，返回恢复用的 token（调用方必须 reset）。"""
    return _current_credential.set((credential or "").strip())


def current_credential() -> str:
    """当前执行段的凭据。不在任何请求/运行里就是空串——由解析器响亮拒绝，不许兜底。"""
    return _current_credential.get()


def reset_credential(token: Token[str]) -> None:
    """恢复上一层的绑定（嵌套与并发各跑各的执行段，靠这个互不覆盖）。"""
    _current_credential.reset(token)


@contextmanager
def credential_segment(credential: str) -> Iterator[None]:
    """开一段**新的执行段**，把它绑到某个凭据快照上（后台任务用）。

    `asyncio.create_task` 会把当下的上下文拷贝给新任务，所以"什么都不写也常常能用上"——
    那是运气不是设计。拷贝只发生在**排任务那一刻**，而排任务的地点随时可能已经离开登录态：
    20 秒的防抖定时器、同章节上一轮仍在消费排队的循环、进程重启后从盘上恢复的任务。
    把"带凭据"写成一条看得见的动作，"这个后台活儿以谁的身份跑"才是**任务的事实**，
    不是调度时机的副产品。快照为空就绑空——由出网点响亮拒绝，不在这里兜底。
    """
    token = bind_credential(credential)
    try:
        yield
    finally:
        reset_credential(token)


class MissingEgressCredential(ValueError):
    """这一段执行没有可递给网关的用户凭据，因此**不发**这个请求。

    单独一个类型（仍然继承 `ValueError`，原有的 `except ValueError` 一律照旧）只为让调用方
    分得清"没登录，重试也不会好"与"模型/网络出错，值得重试"。索引刷新那条路原先把所有异常
    `except Exception` 收成一行 warning，于是作者只看到"后台正在补齐"，而那个后台永远补不齐——
    响亮失败得有一个可以认领的类型。
    """


def desktop_provider_base_url(gateway_url: str) -> str:
    """desktop 角色下 provider 应该指向的 base_url。

    Provider 内部拼的是 `f"{base_url}/chat/completions"`，所以这里给到 `…/inference` 为止，
    **不多不少**：多拼一段就 404，少拼一段会打到网关的根路由上去。

    入参必填、不读全局：`llm_config` 的解析器已经把配置当参数收进来（纯函数），
    这里再偷偷读一份环境变量就成了第二个来源，测试也会跟着变得不确定。
    """
    url = gateway_url.rstrip("/")
    return f"{url}{API_V1_STR}{INFERENCE_PREFIX}"


def desktop_inventory_url(gateway_url: str) -> str:
    """桌面端问"平台现在能服务哪些模型"的完整 URL。

    它必须由这里拼，不能由调用点写一遍 `f"{GATEWAY_URL}/api/inference/models"`：
    网关那侧挂这条路由用的是**同一个** `API_V1_STR + INFERENCE_PREFIX + INVENTORY_PATH`
    （`api/router.py:GATEWAY_ROUTERS`），两处各写一遍的错法依旧是"必 404"，
    而它只在真连上网关那一刻才暴露。封条拿网关实际挂载的路径集合对拍这一段。
    """
    return f"{desktop_provider_base_url(gateway_url)}{INVENTORY_PATH}"
