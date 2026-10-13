"""推理网关的**入口形状**：路径段与 base_url 的拼法只有一个产地。

为什么单开一个模块：桌面端拼 provider 的 `base_url`、网关端认领路由、测试对拍三者
必须用同一个字符串。今天它在两处各写一遍，写歪一格的后果是"桌面端调网关必 404"——
而这个 404 只在真连上网关那一刻才出现，源码态的 1300 多条测试一条都碰不到它
（L0-1 已经把这类"只在两进程之间坏"的形状实测过一遍了）。
"""

from app.core.settings import API_V1_STR, GATEWAY_TOKEN, GATEWAY_URL

#: 网关上推理代理那一段路由的前缀（在 `API_V1_STR` 之下）
INFERENCE_PREFIX = "/inference"

#: OpenAI 兼容的对话补全路径（Provider 会往 base_url 后面拼这一段）
CHAT_COMPLETIONS_PATH = "/chat/completions"


def desktop_provider_base_url(gateway_url: str | None = None) -> str:
    """desktop 角色下 provider 应该指向的 base_url。

    Provider 内部拼的是 `f"{base_url}/chat/completions"`，所以这里给到 `…/inference` 为止，
    **不多不少**：多拼一段就 404，少拼一段会打到网关的根路由上去。
    """
    url = (gateway_url if gateway_url is not None else GATEWAY_URL).rstrip("/")
    return f"{url}{API_V1_STR}{INFERENCE_PREFIX}"


def gateway_entry_is_configured() -> bool:
    """桌面端是否拿到了"网关地址 + 我的凭据"两件套。

    判据只写这一处：`llm_config` 的解析、启动自检、测试都用它。
    """
    return bool(GATEWAY_URL) and bool(GATEWAY_TOKEN)
