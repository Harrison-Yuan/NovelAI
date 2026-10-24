"""Prompt Registry 验证测试"""
import sys
sys.path.insert(0, '.')
sys.path.insert(0, '..')

from app.prompt_registry import (
    get_prompt_registry,
    validate_template,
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
    print("✅ 模板语法验证通过")
    print(f"  模板长度: {len(asset.template)} 字符")
    if asset.context_policy:
        print(f"  上下文策略: required={asset.context_policy.required_sections}")
        print(f"  上下文策略: optional={asset.context_policy.optional_sections}")

    # 3. 测试渲染
    #    ⚠️ 这里的键必须是 `CoreState` 上真实存在的字段。曾经塞过
    #    `plot_phase`/`tension_level`，那两个字段的**生产者**早已随
    #    `plot_phase_section` 一并删除，留在测试里等于用一个假状态去验真路径。
    state = {
        "core": {
            "novel_context": {"novel_genre": "玄幻"},
            "current_phase": "execution_loop",
        }
    }

    result = registry.render("agent.system", state)
    print("✅ 渲染成功")
    print(f"  版本: {result.prompt_version}")
    print(f"  内容长度: {len(result.content)} 字符")
    print(f"  上下文段注入: {len(result.context_sections)} 个")
    print(f"  被跳过的段: {result.dropped_sections}")

    # 4. 验证 content 非空
    if not result.content:
        print("❌ 渲染结果为空")
        return 1

    # 5. 验证关键内容存在
    #    ⚠️ v3 起不再检查"工具清单"：工具的用法只在 `Tool.description` 里写一次，
    #    随 tools 数组递达模型，system 里那份手抄清单已经删掉了（见 capability_registry）。
    checks = [
        ("身份", "创作 Agent"),
        ("能力目录", "[能力目录]"),
        ("收尾协议", "task_done"),
        ("数据优先级", "L1"),
        ("写作流程", "续写"),
        ("作者准则", "确认即执行"),
    ]
    for name, keyword in checks:
        if keyword in result.content:
            print(f"  ✅ 包含「{name}」: {keyword}")
        else:
            print(f"  ⚠️ 缺少「{name}」: {keyword}")

    print("\n🎉 Prompt Registry 验证通过！")
    return 0


if __name__ == "__main__":
    sys.exit(main())
