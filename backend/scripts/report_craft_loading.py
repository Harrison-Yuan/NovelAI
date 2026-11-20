#!/usr/bin/env python3
"""工艺料装载读数 —— 把「动笔之前到底读没读写作规则」打成一份能重算的报告。

**为什么读者是造这套系统的人，不是作者**：这张表回答的是 `docs/harness-alignment.md`
§E6 第二刀留下的那个问题 —— 那条挂在写正文回执尾部的提醒，到底有没有把实测的
**27.3%** 抬起来。作者界面上没有这一格，也不该有（那是一条工程疗效读数，
不是一部作品的进度）。

**为什么是脚本而不是每轮注入的上下文段**：这条路径要读**全部会话**的事件流
（真实作品实测单条会话 12 MB / 一个作品 7 条会话），而运行期那句提醒刻意只看
尾部 2 MB 窗口（`event_log.tail_events`）。把贵的读数放上每一次写正文的热路径，
等于用作者的等待时间换一张统计表 —— 那是 §6.13 那条老次序的反面。

**为什么现算不落盘**：数字是事件流的投影。写出一份"上一次的读数"就长出了第二份事实
（律一）；换一个数重算，永远一致。

用法：
    python scripts/report_craft_loading.py <作品根目录> [--json]
"""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

# 让脚本可在仓库任意位置运行
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.analytics import (  # noqa: E402
    compute_craft_loading,
    craft_loading_to_text,
)
from app.services.analytics.craft_loading import (  # noqa: E402
    MIRROR_TIERS,
    MIRROR_TIERS_USED,
    REASSESS_BELOW,
    first_reminder_ts,
    mirror_calls,
    mirror_rate,
    outcomes_by_tool,
    reminder_response_rate,
    rules_rate,
    split_by_reminder,
    totals,
    unclassified_tools,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="工艺料装载读数（现算，不落盘）")
    parser.add_argument("project_path", help="作品根目录")
    parser.add_argument("--json", action="store_true", help="输出结构化数据而不是文案")
    args = parser.parse_args(argv)

    root = Path(args.project_path)
    if not root.is_dir():
        print(f"作品目录不存在：{root}", file=sys.stderr)
        return 2

    # 镜子的分母来自注册表（`ToolCategory.INSPECT` 现拉），而注册表是启动时装载的 ——
    # 脚本这条路径没走启动流程，不装载就会拿到空名单，读数只能报"无从谈起"。
    # 这不是可省的样板：少这一步只会让镜子那一格静默变成 0，而那正是这一层要防的错。
    from app.tools.loader import auto_load_tools

    auto_load_tools()

    stats = compute_craft_loading(root)
    if args.json:
        turns = list(stats.turns)
        _before, after = split_by_reminder(turns)
        rate_after = rules_rate(after)
        payload = asdict(stats)
        payload["derived"] = {
            "totals": totals(turns),
            "rules_rate": rules_rate(turns),
            "reminder_response_rate": reminder_response_rate(turns),
            "outcomes_by_tool": outcomes_by_tool(turns),
            # 那条「再谈由代码替它读」的触发条件也要有机器可读的形状：分母只许是上线后的
            # 动笔轮次，而**没有样本时给 None 而不是 False**（"不满足"与"没法判"是两件事）。
            "first_reminder_ts": first_reminder_ts(turns),
            "reassess_below": REASSESS_BELOW,
            "after_reminder_prose_turns": totals(after)["prose_turns"],
            "after_reminder_rules_rate": rate_after,
            "reassess_eligible": bool(after),
            "reassess_triggered": None if not after else rate_after < REASSESS_BELOW,
            # 镜子（自我评估）的读数。名单产地空着时必须报 `None` 而不是空表：
            # "拉不到有几个镜子"与"一个都没被调过"在 JSON 里长成一样就是这一层自己的失效模式。
            "mirror_roster": list(stats.mirror_roster) or None,
            "mirror_rates": {
                tier: mirror_rate(turns, tier) if stats.mirror_roster else None
                for tier in MIRROR_TIERS
            },
            "mirror_counts_as_self_check": list(MIRROR_TIERS_USED),
            "mirror_calls": mirror_calls(turns, stats.mirror_roster),
            "mirror_prose_turns": totals(turns)["prose_turns"],
            "mirror_unclassified_tools": list(unclassified_tools(stats.mirror_roster)),
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(craft_loading_to_text(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
