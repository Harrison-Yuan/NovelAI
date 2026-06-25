"""Prompt Registry 验证测试"""
import sys
sys.path.insert(0, '.')
sys.path.insert(0, '..')

from app.prompt_registry import (
    get_prompt_registry,
    validate_template,
    build_context_sections,
)

def main():
    # 1. 获取注册中心（自动从 prompts/ 加载）
    registry = get_prompt_registry()
    assets = registry.list_assets()
    print(f"已注册 PromptAssets: {len(assets)}")
    for a in assets:
        print(f"  - {a.id}@{a.version} ({a.task_type})")

    if not assets:
        print("❌ 没有加载任何 PromptAssets")
        return 1

    # 2. 验证模板语法
    asset = registry.get("agent.system")
    if not asset:
        print("❌ agent.system 未注册")
        return 1

    errors = validate_template(asset.template)
    if errors:
        print(f"❌ 模板语法错误: {errors}")
        return 1
    print(f"✅ 模板语法验证通过")
    print(f"  模板长度: {len(asset.template)} 字符")
    if asset.context_policy:
        print(f"  上下文策略: required={asset.context_policy.required_sections}")
        print(f"  上下文策略: optional={asset.context_policy.optional_sections}")

    # 3. 测试渲染
    state = {
        "core": {
            "novel_context": {"novel_genre": "玄幻"},
            "current_phase": "execution_loop",
            "plot_phase": "exposition",
            "tension_level": 3,
        }
    }

    result = registry.render("agent.system", state)
    print(f"✅ 渲染成功")
    print(f"  版本: {result.prompt_version}")
    print(f"  内容长度: {len(result.content)} 字符")
    print(f"  上下文段注入: {len(result.context_sections)} 个")
    print(f"  被跳过的段: {result.dropped_sections}")

    # 4. 验证 content 非空
    if not result.content:
        print("❌ 渲染结果为空")
        return 1

    # 5. 验证关键内容存在
    checks = [
        ("角色定义", "写网文的 AI 助手"),
        ("工具列表", "read_file"),
        ("数据优先级", "L1"),
        ("最短路径", "轮次数"),
        ("推荐流程", "续写"),
    ]
    for name, keyword in checks:
        if keyword in result.content:
            print(f"  ✅ 包含「{name}」: {keyword}")
        else:
            print(f"  ⚠️ 缺少「{name}」: {keyword}")

    # 6. 测试 Writing Rules 注入（设置 phase 使规则生效）
    state_with_phase = {
        "core": {
            "novel_context": {"novel_genre": "玄幻"},
            "current_phase": "execution_loop",
            "plot_phase": "suppression",
            "tension_level": 7,
        }
    }
    result2 = registry.render("agent.system", state_with_phase)
    has_rules = "# 网文写作规则" in result2.content
    print(f"{'✅' if has_rules else 'ℹ️'} Writing Rules 注入: {'有' if has_rules else '无（可能无激活规则）'}")

    # 7. 测试 build_context_sections
    context_text, section_map, dropped = build_context_sections(
        state=state,
        optional_sections=[
            "chapter_context",
            "character_state",
            "plot_phase",
        ],
    )
    print(f"✅ 上下文段构建成功: {len(section_map)} 段, {len(context_text)} 字符")
    for sid, text in section_map.items():
        print(f"  - {sid}: {len(text)} 字符")

    print("\n🎉 Prompt Registry 验证通过！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
