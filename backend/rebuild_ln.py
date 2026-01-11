#!/usr/bin/env python3
"""
仅执行 Ln 聚合（跳过 L1 提取）

用于已有 L1 数据时，重新执行 L2+ 聚合并更新 World Bible Timeline
"""

import asyncio
import sys
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent))

from app.core.logging_config import get_logger
from app.services.summary.l1_index_store import L1IndexStore
from app.services.summary.ln_recursive_builder import LnRecursiveBuilder

logger = get_logger(__name__)


async def rebuild_ln_from_l1(project_path: str):
    """
    基于现有 L1 数据重新执行 Ln 聚合
    
    Args:
        project_path: 项目路径
    """
    path = Path(project_path)
    
    if not path.exists():
        print(f"❌ 项目路径不存在: {project_path}")
        return
    
    # 1. 读取所有 L1 数据
    l1_store = L1IndexStore(path)
    l1_list = l1_store.get_all_l1()
    
    if not l1_list:
        print(f"❌ 没有找到 L1 数据")
        return
    
    # 按 chapter_num 排序
    l1_list.sort(key=lambda x: x.get("metadata", {}).get("chapter_num", 0))
    
    print(f"📚 加载了 {len(l1_list)} 个 L1 单元")
    
    # 2. 执行 Ln 聚合
    builder = LnRecursiveBuilder(path)
    await builder.initialize()
    
    def progress_callback(msg, current, total):
        print(f"   {msg} ({current}/{total})")
    
    result = await builder.build_all_layers(
        l1_list=l1_list,
        progress_callback=progress_callback
    )
    
    print(f"\n✅ Ln 聚合完成!")
    print(f"   顶层: {result.get('top_layer')}")
    print(f"   层级: {list(result.get('all_layers', {}).keys())}")


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python rebuild_ln.py <project_path>")
        print("示例: python rebuild_ln.py '/Users/harrison/Documents/NovelAI/《吞噬星空》 _qinkan.net'")
        sys.exit(1)
    
    project_path = sys.argv[1]
    asyncio.run(rebuild_ln_from_l1(project_path))
