"""
工具自动加载器

功能：
1. 自动扫描 app/tools/ 下的所有模块（递归）
2. 查找使用 @tool 装饰器的函数
3. 自动注册到 ToolRegistry
"""

import importlib
from pathlib import Path
from app.tools.registry import get_tool_registry
from app.tools.decorators import get_tool_from_function
from app.core.logging_config import get_logger

logger = get_logger(__name__)


def auto_load_tools() -> int:
    """自动扫描并加载所有工具
    
    递归扫描 app/tools/ 下的所有模块，自动注册工具
    
    Returns:
        加载的工具数量
    """
    registry = get_tool_registry()
    loaded_count = 0
    
    logger.info("🔧 开始自动加载工具...")
    
    # 扫描 app/tools/ 目录（递归）
    tools_dir = Path(__file__).parent
    
    # 🔥 递归扫描所有子目录
    def scan_directory(base_path: Path, prefix: str = ""):
        """递归扫描目录"""
        nonlocal loaded_count
        
        for item in sorted(base_path.iterdir()):
            if item.name.startswith('_') or item.name.startswith('.') or item.name == 'deprecated':
                continue
            
            if item.is_dir():
                # 递归扫描子目录
                subprefix = f"{prefix}.{item.name}" if prefix else item.name
                scan_directory(item, subprefix)
            elif item.suffix == '.py':
                # 加载 Python 文件
                modname = f"{prefix}.{item.stem}" if prefix else item.stem
                
                # 跳过基础模块
                if item.stem in ['base', 'registry', 'decorators', 'permissions', 'tracing', 'loader', 'examples', 'tools_center', '__init__']:
                    continue
                
                try:
                    # 导入模块
                    module_path = f"app.tools.{modname}"
                    module = importlib.import_module(module_path)
                    
                    module_loaded = 0
                    
                    # 方法1: 查找使用 @tool 装饰器的函数
                    for attr_name in dir(module):
                        if attr_name.startswith('_'):
                            continue
                        
                        attr = getattr(module, attr_name)
                        if callable(attr):
                            tool_obj = get_tool_from_function(attr)
                            if tool_obj:
                                registry.register(tool_obj)
                                module_loaded += 1
                                logger.debug(f"  ✅ 加载工具: {tool_obj.name} (from @tool decorator)")
                    
                    # 方法2: 查找模块级别的 Tool 对象
                    for attr_name in dir(module):
                        if attr_name.endswith('_tool') and not attr_name.startswith('_'):
                            attr = getattr(module, attr_name)
                            from app.tools.base import Tool
                            if isinstance(attr, Tool):
                                registry.register(attr)
                                module_loaded += 1
                                logger.debug(f"  ✅ 加载工具: {attr.name} (from Tool object)")
                    
                    # 方法3: 调用模块的注册函数（如 register_chapter_tools）
                    for attr_name in dir(module):
                        if attr_name.startswith('register_') and attr_name.endswith('_tools'):
                            register_func = getattr(module, attr_name)
                            if callable(register_func):
                                try:
                                    register_func()
                                    logger.debug(f"  ✅ 调用注册函数: {attr_name}")
                                except Exception as e:
                                    logger.warning(f"  ⚠️ 注册函数调用失败: {attr_name}, error: {e}")
                    
                    if module_loaded > 0:
                        logger.info(f"  📦 模块 {modname}: 加载 {module_loaded} 个工具")
                        loaded_count += module_loaded
                    
                except Exception as e:
                    logger.warning(f"⚠️ 加载模块失败: {modname}, error: {e}")
    
    # 开始递归扫描
    scan_directory(tools_dir)
    
    logger.info(f"🔧 自动加载工具完成，共 {loaded_count} 个工具")
    
    # 打印工具分类统计
    categories = registry.list_categories()
    if categories:
        logger.info(f"📊 工具分类: {', '.join(categories)}")
    
    return loaded_count


def load_tools_from_module(module_path: str) -> int:
    """从指定模块加载工具
    
    Args:
        module_path: 模块路径（如 "app.tools.chapter.chapter_tools"）
    
    Returns:
        加载的工具数量
    """
    registry = get_tool_registry()
    loaded_count = 0
    
    try:
        module = importlib.import_module(module_path)
        
        # 查找使用 @tool 装饰器的函数
        for attr_name in dir(module):
            if attr_name.startswith('_'):
                continue
            
            attr = getattr(module, attr_name)
            if callable(attr):
                tool_obj = get_tool_from_function(attr)
                if tool_obj:
                    registry.register(tool_obj)
                    loaded_count += 1
        
        logger.info(f"✅ 从 {module_path} 加载 {loaded_count} 个工具")
        
    except Exception as e:
        logger.error(f"❌ 从 {module_path} 加载工具失败: {e}")
    
    return loaded_count


def reload_tools():
    """重新加载所有工具（用于开发调试）"""
    logger.info("🔄 重新加载所有工具...")
    
    # 清空注册表
    registry = get_tool_registry()
    registry._tools.clear()
    registry._categories.clear()
    
    # 重新加载
    return auto_load_tools()
