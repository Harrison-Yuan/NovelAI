"""MessageStore 消息链仓库测试：统一 dict + 配对原子化

覆盖：
1. reset / get_all / append / extend / len
2. append_assistant_tool_round：assistant 声明 tool_calls（reasoning_content 可选回传）
3. append_tool_result：tool 响应配对 tool_call_id
4. 原子化配对链：assistant(tool_calls) → tool 结果严格相邻（防 400 结构）
5. _to_dict：Message 对象与 dict 统一转换
"""
import sys

sys.path.insert(0, '.')

from app.langgraph_agent.message_store import MessageStore
from app.llm.base import Message


def test_reset_get_all_append_len():
    store = MessageStore()
    assert len(store) == 0
    store.reset([
        {"role": "system", "content": "s"},
        {"role": "user", "content": "u"},
    ])
    assert len(store) == 2
    store.append({"role": "assistant", "content": "回答"})
    assert len(store) == 3
    assert store.get_all()[-1] == {"role": "assistant", "content": "回答"}


def test_append_assistant_tool_round():
    store = MessageStore()
    store.append_assistant_tool_round(
        "思考中",
        [{"id": "c1", "type": "function", "function": {"name": "read_file", "arguments": "{}"}}],
        reasoning_content="推理内容",
    )
    msg = store.get_all()[-1]
    assert msg["role"] == "assistant"
    assert msg["tool_calls"][0]["id"] == "c1"
    assert msg["reasoning_content"] == "推理内容"  # 工具轮回传（DeepSeek 要求）


def test_reasoning_content_omitted_when_empty():
    store = MessageStore()
    store.append_assistant_tool_round("内容", [{"id": "c1"}], reasoning_content="")
    msg = store.get_all()[-1]
    assert "reasoning_content" not in msg  # 空时不回传


def test_pairing_chain_is_atomic():
    """原子化配对：assistant(tool_calls) 与 tool 结果严格相邻，中间不可插入其他角色"""
    store = MessageStore()
    store.append_assistant_tool_round(
        "",
        [{"id": "c1", "function": {"name": "glob", "arguments": "{}"}}],
    )
    store.append_tool_result("c1", "匹配 3 个文件")
    msgs = store.get_all()
    assert msgs[-2]["role"] == "assistant" and msgs[-2].get("tool_calls")
    assert msgs[-1]["role"] == "tool" and msgs[-1]["tool_call_id"] == "c1"


def test_to_dict_converts_message_object():
    store = MessageStore()
    store.append(Message(role="tool", content="结果", tool_call_id="c1"))
    msg = store.get_all()[-1]
    assert msg == {"role": "tool", "content": "结果", "tool_call_id": "c1"}


def test_extend_batch_append():
    store = MessageStore()
    store.append({"role": "user", "content": "u"})
    store.extend([
        {"role": "assistant", "content": "反思"},
        {"role": "user", "content": "警告"},
    ])
    msgs = store.get_all()
    assert len(msgs) == 3
    assert msgs[1]["content"] == "反思"


if __name__ == "__main__":
    tests = [
        test_reset_get_all_append_len,
        test_append_assistant_tool_round,
        test_reasoning_content_omitted_when_empty,
        test_pairing_chain_is_atomic,
        test_to_dict_converts_message_object,
        test_extend_batch_append,
    ]
    for fn in tests:
        fn()
        print(f"✅ {fn.__name__}")
    print("🎉 MessageStore 测试全部通过！")
