"""OpenAI LLM 提供商（Seam Provider 层）。

协议实现只有一份：`openai_compatible.OpenAICompatibleProvider`（工具调用、思考解析、
兼容开关都在那里）。本模块保留类名与模块名，因为注册表与既有导入按这两个名字找它。

⚠️ 与上一版的差别不只是"搬了个家"：上一版这个类**没有实现工具调用**，`supports_tools`
也是 `False`。也就是说接进来的 OpenAI 模型只能聊天、不能写稿（写作链全靠工具）。
现在它与自定义端点共用同一份完整实现。
"""
from app.llm.openai_compatible import OpenAICompatibleProvider


class OpenAIProvider(OpenAICompatibleProvider):
    """内置 OpenAI 别名用的 Provider：没有自定义兼容开关，走类级默认。"""
