"""
工具自动加载器

功能：
1. 自动扫描 app/tools/ 下的所有模块（递归）
2. 查找模块级 Tool 对象（`xxx_tool = Tool(...)`，统一注册方式）
3. 自动注册到 ToolRegistry
4. 注册完顺手装配内建策略（pre-execute 审批/审计），宿主同为该注册表实例

注册方式唯一：模块级 `xxx_tool` 对象（2026 收敛，无第二套注册路径）。
"""

import importlib
from pathlib import Path
from app.tools.base import Tool
from app.tools.registry import get_tool_registry
from app.tools.skills import skill_for_module_prefix, get_skill_manager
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
                    
                    # 方法2: 查找模块级别的 Tool 对象
                    for attr_name in dir(module):
                        if attr_name.endswith('_tool') and not attr_name.startswith('_'):
                            attr = getattr(module, attr_name)
                            from app.tools.base import Tool
                            if isinstance(attr, Tool):
                                # 🔥 E3 Skill（Provider）：按目录标注能力包归属
                                attr.skill = skill_for_module_prefix(modname)
                                registry.register(attr)
                                get_skill_manager().register_tool(attr)
                                module_loaded += 1
                                logger.debug(f"  ✅ 加载工具: {attr.name} (from Tool object, skill={attr.skill})")

                    if module_loaded > 0:
                        logger.info(f"  📦 模块 {modname}: 加载 {module_loaded} 个工具")
                        loaded_count += module_loaded
                    
                except Exception as e:
                    logger.warning(f"⚠️ 加载模块失败: {modname}, error: {e}")
    
    # 开始递归扫描
    scan_directory(tools_dir)

    # 工具装完顺手装配策略：策略的宿主和工具一样是注册表实例，
    # 分两处注册只会多一个"忘了调"的失败模式。
    registry.install_builtin_policies()

    logger.info(f"🔧 自动加载工具完成，共 {loaded_count} 个工具")
    
    # 打印工具分类统计
    categories = registry.list_categories()
    if categories:
        logger.info(f"📊 工具分类: {', '.join(categories)}")
    
    return loaded_count
