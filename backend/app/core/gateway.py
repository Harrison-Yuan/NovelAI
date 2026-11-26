"""推理网关的**入口形状**：路径拼法与 `Bearer` 的读法。

为什么单开一个模块：网关端认领路由、`deps.py` 剥 Authorization、测试对拍三者必须用同一个字符串。
两处各写一遍的错法是"必 404 / 一处认一处不认"，而它只在真连上网关那一刻才暴露
（L0-1 已经把这类"只在两进程之间坏"的形状实测过一遍了）。

这里**不再有凭据的通路**。桌面侧那条"把登录态递给网关"的链（contextvar + bind/reset +
`credential_segment` + `MissingEgressCredential`）随决策①改判为 BYOK 一并删除：
桌面出网点要的是"用户自己配的模型 key"（`app/core/model_config.py`），
不是"这次运行是谁"。留着它就有第二条腿，而第二条腿一旦存在，这台机器就测不出用户走的那条路。

剩下的这几条只服务 **gateway 角色**（以后订阅档的实现）：桌面端不连它们。
"""

#: 网关上推理代理那一段路由的前缀（在 `API_V1_STR` 之下）
INFERENCE_PREFIX = "/inference"

#: OpenAI 兼容的对话补全路径（Provider 会往 base_url 后面拼这一段）
CHAT_COMPLETIONS_PATH = "/chat/completions"

#: `Authorization` 方案名（大小写不敏感地剥掉它）
BEARER_PREFIX = "bearer "


def bearer_from_authorization(header_value: str) -> str:
    """从 `Authorization` 头里取凭据；不是 `Bearer …` 就是空串。

    这条小规则也只写一处（`deps.py` 的鉴权读它）。以前这里还有一条 `startswith("Bearer ")`
    的写法与它并存，而那是**大小写敏感**的——RFC 里 scheme 不区分大小写，
    两处漂移的结局是"一处认一处不认"，比写错更难查。
    """
    value = (header_value or "").strip()
    if not value.lower().startswith(BEARER_PREFIX):
        return ""
    return value[len(BEARER_PREFIX):].strip()
