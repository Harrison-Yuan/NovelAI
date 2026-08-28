"""R3 消费端后端验证：read_diff 三态 + 工具加载"""
import tempfile
from pathlib import Path

with tempfile.TemporaryDirectory() as tmp:
    proj = Path(tmp)
    from app.novel_services.data.chapter_version_manager import ChapterVersionManager

    mgr = ChapterVersionManager(proj)

    # 保存三个版本
    mgr.save_version("chapter_001", "第一章 开始\n", source="user_edit")
    mgr.save_version("chapter_001", "第一章 开始（修订）\n新增段落\n", source="ghostwriter_rewrite")
    mgr.save_version("chapter_001", "第一章 开始（修订二）\n新增段落\n更多内容\n", source="user_edit")

    # 三态 1: v1 初始版本 → present=False, diff 空, from_version=None
    r1 = mgr.read_diff("chapter_001", 1)
    assert r1 is not None, "v1 应存在"
    assert r1["present"] is False and r1["diff"] == "" and r1["from_version"] is None, f"v1 三态错误: {r1}"

    # 三态 2: v2 有 patch → present=True, diff 含 +/-
    r2 = mgr.read_diff("chapter_001", 2)
    assert r2 is not None, "v2 应存在"
    assert r2["present"] is True and r2["diff"] and r2["from_version"] == 1, f"v2 三态错误: {r2}"
    assert "+" in r2["diff"] and "-" in r2["diff"], f"diff 应含 +/− 行: {r2['diff']}"
    print("v2 diff 片段:\n" + r2["diff"][:300])

    # 三态 3: 不存在版本 → None
    r3 = mgr.read_diff("chapter_001", 99)
    assert r3 is None, f"v99 应返回 None: {r3}"

    # 工具加载
    from app.tools.loader import auto_load_tools
    from app.tools.registry import get_tool_registry

    auto_load_tools()
    registry = get_tool_registry()
    tool = registry.get("read_chapter_version_diff")
    assert tool is not None, "read_chapter_version_diff 工具应已注册"
    assert tool.name == "read_chapter_version_diff" and tool.category == "read"
    print(f"✅ 工具已注册: {tool.name} (category={tool.category}, skill={tool.skill})")

    # Agent 工具函数级验证
    import asyncio

    async def call_tool():
        from app.langgraph_agent.run_context import AgentRunContext
        from app.tools.atomic.chapter_diff_tool import _read_chapter_version_diff_fn

        async with AgentRunContext(session_id="verify", project_path=proj):
            res = await _read_chapter_version_diff_fn("chapter_001", 2)
        assert res.success and res.data["diff"], "工具调用 v2 应成功且有 diff"
        print("✅ 工具调用 v2:", res.message.splitlines()[0])
        return res

    asyncio.run(call_tool())

print("✅ 全部通过：read_diff 三态 + 工具注册 + 工具函数调用")
