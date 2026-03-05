#!/usr/bin/env python3
"""
简化版 L2+ 索引重建脚本

直接使用 GlobalIndexBuilder 的 API 重建索引
"""

import sys
import asyncio
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.core.logging_config import get_logger

logger = get_logger(__name__)


async def rebuild_ln_index(project_path: str):
    """重建 Ln 索引"""
    
    project_path = Path(project_path)
    
    if not project_path.exists():
        logger.error(f"❌ 项目路径不存在: {project_path}")
        return
    
    logger.info(f"📂 项目路径: {project_path}")
    
    # 1. 删除旧的 L2+ 索引
    from app.services.summary.storage_config import StorageConfig
    
    ln_index_dir = StorageConfig.get_ln_index_dir(project_path)
    
    logger.info(f"\n{'='*60}")
    logger.info(f"步骤 1: 删除旧的 L2+ 索引")
    logger.info(f"{'='*60}")
    
    for layer in ["L2", "L3", "L4", "L5", "L6"]:
        layer_dir = ln_index_dir / layer
        if layer_dir.exists():
            import shutil
            shutil.rmtree(layer_dir)
            logger.info(f"  🗑️  已删除: {layer_dir}")
    
    # 删除汇总文件
    summary_file = ln_index_dir / "layers_summary.json"
    if summary_file.exists():
        summary_file.unlink()
        logger.info(f"  🗑️  已删除: {summary_file}")
    
    # 2. 使用 API 触发重建
    logger.info(f"\n{'='*60}")
    logger.info(f"步骤 2: 触发索引重建（通过 API）")
    logger.info(f"{'='*60}")
    
    from app.api.endpoints.global_index import _build_index_task
    
    try:
        await _build_index_task(
            project_path=str(project_path),
            arc_size=10,
            max_concurrency=50
        )
        
        logger.info(f"\n{'='*60}")
        logger.info(f"✅ 索引重建完成！")
        logger.info(f"{'='*60}")
        
        # 3. 验证新索引
        logger.info(f"\n{'='*60}")
        logger.info(f"步骤 3: 验证新索引文件")
        logger.info(f"{'='*60}")
        
        for layer in ["L2", "L3", "L4", "L5"]:
            layer_dir = ln_index_dir / layer
            if layer_dir.exists():
                files = list(layer_dir.glob("*.json"))
                logger.info(f"  {layer}: {len(files)} 个文件")
                if files:
                    # 显示前3个文件名
                    for f in sorted(files)[:3]:
                        logger.info(f"    - {f.name}")
                    if len(files) > 3:
                        logger.info(f"    - ... 还有 {len(files) - 3} 个文件")
        
    except Exception as e:
        logger.error(f"❌ 索引构建失败: {e}", exc_info=True)
        return


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python rebuild_ln_simple.py <项目路径>")
        print("示例: python rebuild_ln_simple.py '/Users/harrison/Documents/NovelAI/《吞噬星空》 _qinkan.net'")
        sys.exit(1)
    
    project_path = sys.argv[1]
    
    asyncio.run(rebuild_ln_index(project_path))
