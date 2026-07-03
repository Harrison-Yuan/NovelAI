"""Intent Parser 测试"""
import sys
sys.path.insert(0, '.')
import asyncio
from app.langgraph_agent.intent_parser import _heuristic_parse


def test_heuristic_parse():
    # 测试续写
    intent = _heuristic_parse("续写第5章，主角开始反击")
    assert intent.task_type == "chapter_continue", f"应为 chapter_continue，实际: {intent.task_type}"
    assert intent.target_chapter == 5, f"目标章节应为 5"
    assert "recent_summaries" in intent.context_needs
    assert "chapter_latest" in intent.context_needs
    assert "writing_rules" in intent.context_needs
    assert intent.tone == "反击"
    print(f"✅ 续写: {intent.task_type} | 目标={intent.target_chapter} | 基={intent.tone} | 需={intent.context_needs}")

    # 测试写新章
    intent2 = _heuristic_parse("写第10章")
    assert intent2.task_type == "chapter_write", f"应为 chapter_write"
    assert intent2.target_chapter == 10
    print(f"✅ 写新章: {intent2.task_type} | 目标={intent2.target_chapter}")

    # 测试搜索
    intent3 = _heuristic_parse("搜索一下主角在第几章出现")
    assert intent3.task_type == "knowledge_query", f"应为 knowledge_query"
    print(f"✅ 搜索: {intent3.task_type}")

    # 测试简单查询（启发式降级）
    intent4 = _heuristic_parse("第50章讲了什么")
    assert intent4.task_type == "general_chat"
    assert intent4.target_chapter == 50
    print(f"✅ 查询: {intent4.task_type} | 目标={intent4.target_chapter}")

    # 测试重写
    intent5 = _heuristic_parse("重写第3章，写的太差了")
    assert intent5.task_type == "chapter_rewrite"
    assert intent5.target_chapter == 3
    print(f"✅ 重写: {intent5.task_type} | 目标={intent5.target_chapter}")

    # 测试角色查询
    intent6 = _heuristic_parse("叶凡是主角还是配角")
    assert intent6.task_type == "character_query"
    print(f"✅ 角色: {intent6.task_type}")

    # 测试预检警告（章节跳跃）
    intent7 = _heuristic_parse("写第100章", total_chapters=5)
    if intent7.warnings:
        print(f"✅ 预检: {intent7.warnings}")

    print(f"\n🎉 Intent Parser 启发式解析全部通过！")


if __name__ == "__main__":
    test_heuristic_parse()
