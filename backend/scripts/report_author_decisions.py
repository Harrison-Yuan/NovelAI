#!/usr/bin/env python3
"""作者决策读数 —— 把「作者到底点了什么、没点什么」打成一份能看的报告。

**为什么读数是脚本而不是界面**：今天这份数的读者是造这套系统的人，不是作者。
要回答的是三个只有拿真实流量才能答的问题 —— 非章节写入的护栏该不该上、该圈住哪几个
目录（`docs/creation-scenarios.md` §6.6 R5「先记不拦」），那份 MVP 排序里的
S11「静默改动设定」到底是不是头号痛点（§6.1 自陈：排序判据至今全是代码事实），
以及**AI 写进去的稿子后来被作者改掉多少**（`inv_` 那一族，2026-12-01 才留下痕）。
作者界面上那一格属于已登记的「独立面板」欠账，有它自己的触发条件，不该由埋点顺手替它决定。

**为什么现算不落盘**：数字是事件流与台账的投影，写出一份"上一次的统计"就是第二份事实源
（律一）。跑一次算一次，永远一致。

用法：
    python scripts/report_author_decisions.py <作品根目录> [--json]
"""
import argparse
import json
import sys
from dataclasses import asdict
from pathlib import Path

# 让脚本可在仓库任意位置运行
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.services.analytics import compute_author_decisions, decisions_to_text  # noqa: E402


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="作者决策统计读数（现算，不落盘）")
    parser.add_argument("project_path", help="作品根目录")
    parser.add_argument("--json", action="store_true", help="输出结构化数据而不是文案")
    args = parser.parse_args(argv)

    root = Path(args.project_path)
    if not root.is_dir():
        print(f"作品目录不存在：{root}", file=sys.stderr)
        return 2

    stats = compute_author_decisions(root)
    if args.json:
        payload = asdict(stats)
        # 现算的属性不落进 `asdict`，但它们才是这份读数真正要回答的那格
        payload["edited_away"] = stats.edited_away
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(decisions_to_text(stats))
    return 0


if __name__ == "__main__":
    sys.exit(main())
