"""
测试文件系统功能
"""

import asyncio
from app.services.filesystem import get_project_manager


async def test_filesystem():
    """测试文件系统功能"""
    
    print("🧪 测试文件系统功能\n")
    
    # 1. 创建项目管理器
    pm = get_project_manager()
    print(f"✅ 项目根目录: {pm.projects_root}\n")
    
    # 2. 创建测试项目
    print("📝 创建测试项目...")
    project_path = pm.create_project(
        title="测试小说",
        metadata={
            "author": "测试作者",
            "genre": "玄幻"
        }
    )
    print(f"✅ 项目路径: {project_path}\n")
    
    # 3. 创建卷
    print("📚 创建第一卷...")
    volume1_path = pm.create_volume(
        project_path=project_path,
        title="第一卷：起源",
        order=1,
        description="主角觉醒"
    )
    print(f"✅ 卷路径: {volume1_path}\n")
    
    # 4. 创建章节
    print("📄 创建章节...")
    chapter1_path = pm.create_chapter(
        volume_path=volume1_path,
        title="第1章：觉醒",
        content="清晨的阳光透过窗户洒进房间...\n\n这是测试内容。",
        order=1
    )
    print(f"✅ 章节路径: {chapter1_path}\n")
    
    # 5. 读取章节
    print("📖 读取章节...")
    chapter_data = pm.read_chapter(chapter1_path)
    print(f"✅ 章节标题: {chapter_data['metadata']['title']}")
    print(f"✅ 字数: {chapter_data['metadata']['wordCount']}")
    print(f"✅ 内容预览: {chapter_data['content'][:50]}...\n")
    
    # 6. 更新章节
    print("✏️  更新章节...")
    new_content = "这是更新后的内容。\n\n主角开始了他的修炼之路。"
    pm.update_chapter(chapter1_path, new_content)
    print(f"✅ 章节已更新\n")
    
    # 7. 再次读取验证
    print("📖 验证更新...")
    updated_chapter = pm.read_chapter(chapter1_path)
    print(f"✅ 新字数: {updated_chapter['metadata']['wordCount']}")
    print(f"✅ 新内容: {updated_chapter['content'][:50]}...\n")
    
    print("🎉 所有测试通过！")
    print(f"\n📁 项目位置: {project_path}")
    print("   你可以在文件管理器中查看生成的文件结构")


if __name__ == "__main__":
    asyncio.run(test_filesystem())
