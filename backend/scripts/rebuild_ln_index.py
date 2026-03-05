#!/usr/bin/env python3
"""
重建 L2+ 索引脚本

使用新的命名规则重建 L2 及以上层级的索引
"""

import sys
import asyncio
from pathlib import Path

# 添加项目路径
sys.path.insert(0, str(Path(__file__).parent.parent))

from app.services.summary.global_index_builder import GlobalIndexBuilder
from app.services.summary.storage_config import StorageConfig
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
    
    # 2. 加载章节数据
    logger.info(f"\n{'='*60}")
    logger.info(f"步骤 2: 加载章节数据")
    logger.info(f"{'='*60}")
    
    # 从章节注册表加载
    from app.services.chapter.chapter_registry import ChapterRegistry
    
    registry = ChapterRegistry(project_path)
    chapters_data = registry.get_all_chapters()
    
    if not chapters_data:
        logger.error("❌ 没有找到章节数据")
        return
    
    logger.info(f"  📚 加载了 {len(chapters_data)} 个章节")
    
    # 3. 构建索引
    logger.info(f"\n{'='*60}")
    logger.info(f"步骤 3: 重建 L2+ 索引（使用新命名规则）")
    logger.info(f"{'='*60}")
    
    builder = GlobalIndexBuilder(project_path, max_concurrency=50)
    
    # 准备章节数据
    chapters = []
    for ch_data in chapters_data:
        # 兼容不同的数据格式
        chapter_id = ch_data.get('chapter_id') or ch_data.get('id', '')
        if not chapter_id:
            logger.warning(f"  ⚠️  章节数据缺少 ID: {ch_data}")
            continue
        
        # 读取章节内容（支持 .txt 和 .md）
        chapter_file_txt = project_path / "chapters" / f"{chapter_id}.txt"
        chapter_file_md = project_path / "chapters" / f"{chapter_id}.md"
        
        # 尝试从 file_path 读取
        if 'file_path' in ch_data:
            chapter_file = project_path / ch_data['file_path']
            if not chapter_file.exists():
                # 尝试去掉文件名中的标题部分
                import re
                base_name = re.sub(r'_.*', '', chapter_file.stem)
                chapter_file = chapter_file.parent / f"{base_name}{chapter_file.suffix}"
        elif chapter_file_txt.exists():
            chapter_file = chapter_file_txt
        elif chapter_file_md.exists():
            chapter_file = chapter_file_md
        else:
            logger.warning(f"  ⚠️  章节文件不存在: {chapter_id}")
            continue
        
        if not chapter_file.exists():
            logger.warning(f"  ⚠️  章节文件不存在: {chapter_file}")
            continue
        
        content = chapter_file.read_text(encoding='utf-8')
        
        chapters.append({
            "id": chapter_id,
            "title": ch_data.get("title", ""),
            "content": content,
            "order": ch_data.get("order", 0)
        })
    
    logger.info(f"  📖 准备构建 {len(chapters)} 个章节的索引")
    
    # 进度回调
    def progress_callback(current, total, phase, tokens_used=0):
        percentage = (current / total * 100) if total > 0 else 0
        logger.info(f"  [{phase}] {current}/{total} ({percentage:.1f}%) | Tokens: {tokens_used}")
    
    # 执行构建
    try:
        stats = await builder.build_complete_index(
            chapters=chapters,
            arc_size=10,
            progress_callback=progress_callback
        )
        
        logger.info(f"\n{'='*60}")
        logger.info(f"✅ 索引重建完成！")
        logger.info(f"{'='*60}")
        logger.info(f"  总章节数: {stats['total_chapters']}")
        logger.info(f"  层级: {' → '.join(stats['layers'])}")
        logger.info(f"  顶层: {stats['top_layer']}")
        logger.info(f"  耗时: {stats['duration_minutes']:.2f} 分钟")
        
        # 4. 验证新索引
        logger.info(f"\n{'='*60}")
        logger.info(f"步骤 4: 验证新索引文件")
        logger.info(f"{'='*60}")
        
        for layer in ["L2", "L3", "L4", "L5"]:
            layer_dir = ln_index_dir / layer
            if layer_dir.exists():
                files = list(layer_dir.glob("*.json"))
                logger.info(f"  {layer}: {len(files)} 个文件")
                if files:
                    # 显示前3个文件名
                    for f in files[:3]:
                        logger.info(f"    - {f.name}")
                    if len(files) > 3:
                        logger.info(f"    - ... 还有 {len(files) - 3} 个文件")
        
    except Exception as e:
        logger.error(f"❌ 索引构建失败: {e}", exc_info=True)
        return


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("用法: python rebuild_ln_index.py <项目路径>")
        print("示例: python rebuild_ln_index.py '/Users/harrison/Documents/NovelAI/《吞噬星空》 _qinkan.net'")
        sys.exit(1)
    
    project_path = sys.argv[1]
    
    asyncio.run(rebuild_ln_index(project_path))
