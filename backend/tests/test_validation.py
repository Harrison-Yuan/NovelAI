"""工具参数运行时校验层测试

覆盖：
1. 缺必填参数 → 可操作错误
2. 类型转换（整数文本/布尔文本 → 强类型）
3. enum 越界 → 错误
4. 复杂类型（ARRAY/OBJECT JSON 文本 → 结构化）
5. 未知参数透传（向后兼容）
"""
import sys
import asyncio

sys.path.insert(0, '.')

from app.tools.base import Tool, ToolParameter, ParameterType, ok
from app.tools.validation import validate_and_coerce


async def _noop_fn(**kwargs):
    return ok(data={"echo": kwargs}, message="demo")


def _make_tool(params):
    return Tool(name="demo_tool", description="演示工具", parameters=params, function=_noop_fn)


DEMO_PARAMS = [
    ToolParameter(name="text", type=ParameterType.STRING, description="文本", required=True),
    ToolParameter(name="count", type=ParameterType.INTEGER, description="数量", required=False),
    ToolParameter(name="enabled", type=ParameterType.BOOLEAN, description="开关", required=False),
    ToolParameter(name="choice", type=ParameterType.STRING, description="选项", required=False,
                  enum=["a", "b"]),
    ToolParameter(name="items", type=ParameterType.ARRAY, description="列表", required=False),
    ToolParameter(name="meta", type=ParameterType.OBJECT, description="元数据", required=False),
]


def test_missing_required():
    tool = _make_tool(DEMO_PARAMS)
    params, err = validate_and_coerce(tool, {})
    assert params == {}
    assert err is not None and "text" in err


def test_type_coercion():
    tool = _make_tool(DEMO_PARAMS)
    params, err = validate_and_coerce(tool, {
        "text": "hi", "count": "123", "enabled": "true",
    })
    assert err is None
    assert params["text"] == "hi"
    assert params["count"] == 123
    assert params["enabled"] is True


def test_enum_violation():
    tool = _make_tool(DEMO_PARAMS)
    params, err = validate_and_coerce(tool, {"text": "hi", "choice": "z"})
    assert params == {}
    assert err is not None and "choice" in err and "z" in err


def test_complex_types():
    tool = _make_tool(DEMO_PARAMS)
    params, err = validate_and_coerce(tool, {
        "text": "hi",
        "items": '[{"a": 1}]',
        "meta": '{"level": 3}',
    })
    assert err is None
    assert params["items"] == [{"a": 1}]
    assert params["meta"] == {"level": 3}


def test_unknown_param_dropped():
    """未知参数（schema 之外）不传给工具函数——保持函数签名干净"""
    tool = _make_tool(DEMO_PARAMS)
    params, err = validate_and_coerce(tool, {"text": "hi", "extra": "ignored"})
    assert err is None
    assert "extra" not in params
    assert params["text"] == "hi"


def test_string_value_passthrough():
    """复杂值转 JSON 字符串（DeepSeek 可能直接传结构化值给字符串参数）"""
    tool = _make_tool(DEMO_PARAMS)
    params, err = validate_and_coerce(tool, {"text": {"a": 1}})
    assert err is None
    assert params["text"] == '{"a": 1}'


def test_missing_required_names_what_actually_arrived():
    """化身：缺必填时报错必须说清「实际收到了什么」。

    现场是 `update_story_state` 那句 "缺少必填参数 'updates'"。模型最爱犯的两种错
    在这里长得一模一样：一种是真漏了，另一种是**把嵌套对象摊平到顶层**
    （`{chapter_no, characters...}` 而不是 `{updates: {...}}`）—— 而后一种未知参数
    在下面被静默忽略（向后兼容），于是回给模型的话里一个字都没提到它其实传了东西。
    它以为自己传了，就照原样再传一遍；界面上则是一圈又一圈的红色。
    """
    tool = _make_tool([
        ToolParameter(name="updates", type=ParameterType.OBJECT,
                      description="状态变化对象", required=True),
    ])
    params, err = validate_and_coerce(tool, {"chapter_no": 5, "characters": []})
    assert params == {}
    assert err is not None
    assert "实际收到的参数" in err, "报错必须带上收到了什么，否则模型分不清漏传与摊平"
    assert "chapter_no" in err and "characters" in err


def test_missing_required_with_nothing_at_all_says_so():
    """一个参数都没收到时要明说，别留个空括号让人猜。"""
    tool = _make_tool([
        ToolParameter(name="updates", type=ParameterType.OBJECT,
                      description="状态变化对象", required=True),
    ])
    _, err = validate_and_coerce(tool, {})
    assert "一个参数都没有" in err


if __name__ == "__main__":
    tests = [
        test_missing_required, test_type_coercion, test_enum_violation,
        test_complex_types, test_unknown_param_dropped, test_string_value_passthrough,
        test_missing_required_names_what_actually_arrived,
        test_missing_required_with_nothing_at_all_says_so,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 校验层测试全部通过！")
