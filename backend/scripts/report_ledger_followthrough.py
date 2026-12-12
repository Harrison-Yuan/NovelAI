#!/usr/bin/env python3
"""台账段疗效读数 —— 把「段在场时，动有账的章之前到底读没读现文」打成一份能重算的报告。

**为什么读者是造这套系统的人，不是作者**：这张表回答的是 `ARCHITECTURE.md` N64 自己
登记的那条「没做①」—— 那句"**动这几章之前先读现文**"到底有没有变成行为。作者界面上
没有这一格，也不该有（那是一条工程疗效读数，不是一部作品的进度）。

**为什么必须现算**：留痕 → 注入 → 归因，缺一不装。这一段今天只装了前两段，
于是"加了这段 agent 就更聪明"既不能证实也不能证伪 —— 而本仓已经为这条律点过两次名
（注册了没挂载的 `quality_debt`、算了没人读的 `SequenceMatcher.ratio()`）。
本脚本是那第三段：换个人跑得到同一个数，改一次口径立刻能重算。

**为什么是脚本而不是每轮注入**：这条路径要读**全部会话**的事件流 + 盘上账本，
贵的读数不该上热路径（与 `report_craft_loading.py` 同一条理由）。

用法：
    python scripts/report_ledger_followthrough.py <作品根目录> [--json]
"""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

# 让脚本可在仓库任意位置运行
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.analytics.ledger_followthrough import (  # noqa: E402
    LEDGER_RECORDS_SINCE,
    STAMP_SINCE,
    absent_rate,
    compute_ledger_followthrough,
    coverage_rate,
    eligible,
    first_in_view_ts,
    followthrough_rate,
    in_scope,
    ledger_followthrough_to_text,
    off_scope_rate,
    split_by_section,
    totals,
)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="台账段疗效读数（现算，不落盘）")
    parser.add_argument("project_path", help="作品根目录")
    parser.add_argument("--json", action="store_true", help="输出结构化数据而不是文案")
    args = parser.parse_args(argv)

    root = Path(args.project_path)
    if not root.is_dir():
        print(f"作品目录不存在：{root}", file=sys.stderr)
        return 2

    stats = compute_ledger_followthrough(root)
    if args.json:
        eps = list(stats.episodes)
        scope = in_scope(eps)
        before, after = split_by_section(eps)
        hit = followthrough_rate(eps)
        miss = absent_rate(eps)
        payload = asdict(stats)
        payload["derived"] = {
            "totals": totals(eps),
            "coverage_rate": coverage_rate(eps),
            "followthrough_rate": hit,
            "absent_rate": miss,
            "off_scope_rate": off_scope_rate(eps),
            # 差值是这条读数唯一想说的话。任一半没样本 ⇒ None（"没法判"），
            # 不是 0.0（"没有差别"）—— 缺格与零必须能分开，同 `read_rate` 那条律。
            "lift": None if hit is None or miss is None else hit - miss,
            "first_in_view_ts": first_in_view_ts(eps),
            "episodes_after_section": len(after),
            "episodes_before_section": len(before),
            "eligible_after_section": len(eligible(after)),
            "in_scope": len(scope),
            "scope_is_upper_bound": True,
            "provenance": {
                "prompt_stamp_since": STAMP_SINCE,
                "author_records_since": LEDGER_RECORDS_SINCE,
            },
            "ledger_error": stats.ledger_error or None,
        }
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(ledger_followthrough_to_text(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
