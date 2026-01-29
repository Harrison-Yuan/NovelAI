"""
章节映射表验证器

验证映射表的完整性和一致性
"""

from pathlib import Path
from typing import List, Dict
from app.core.logging_config import get_logger
from app.services.chapter.chapter_registry import ChapterRegistry
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class ChapterRegistryValidator:
    """章节映射表验证器
    
    功能：
    1. 验证映射表的完整性
    2. 检查文件系统与映射表的一致性
    3. 检查数据库与映射表的一致性
    4. 生成验证报告
    """
    
    def __init__(self, project_path: Path):
        """初始化
        
        Args:
            project_path: 项目路径
        """
        if isinstance(project_path, str):
            project_path = Path(project_path)
        
        self.project_path = project_path
        self.chapters_dir = project_path / "chapters"
        self.l1_index_dir = StorageConfig.get_l1_index_dir(project_path)
        self.registry = ChapterRegistry(project_path)
    
    def validate_all(self) -> Dict:
        """执行完整验证
        
        Returns:
            验证报告
        """
        logger.info("🔍 开始验证章节映射表...")
        
        report = {
            "valid": True,
            "errors": [],
            "warnings": [],
            "statistics": {},
            "checks": {}
        }
        
        try:
            # 1. 检查映射表是否存在
            if not self.registry.exists():
                report["valid"] = False
                report["errors"].append("映射表文件不存在")
                return report
            
            # 2. 检查映射表结构
            structure_check = self._check_structure()
            report["checks"]["structure"] = structure_check
            if not structure_check["valid"]:
                report["valid"] = False
                report["errors"].extend(structure_check["errors"])
            
            # 3. 检查文件系统一致性
            filesystem_check = self._check_filesystem_consistency()
            report["checks"]["filesystem"] = filesystem_check
            if filesystem_check["errors"]:
                report["errors"].extend(filesystem_check["errors"])
            if filesystem_check["warnings"]:
                report["warnings"].extend(filesystem_check["warnings"])
            
            # 4. 检查L1索引
            l1_check = self._check_l1_indexes()
            report["checks"]["l1_indexes"] = l1_check
            if l1_check["warnings"]:
                report["warnings"].extend(l1_check["warnings"])
            
            # 5. 检查序号连续性
            order_check = self._check_order_continuity()
            report["checks"]["order"] = order_check
            if order_check["warnings"]:
                report["warnings"].extend(order_check["warnings"])
            
            # 6. 统计信息
            report["statistics"] = self._get_statistics()
            
            # 7. 判断整体有效性
            if report["errors"]:
                report["valid"] = False
            
            logger.info(f"✅ 验证完成: {'通过' if report['valid'] else '失败'}")
            logger.info(f"   错误: {len(report['errors'])} 个")
            logger.info(f"   警告: {len(report['warnings'])} 个")
            
            return report
        
        except Exception as e:
            logger.error(f"❌ 验证失败: {e}", exc_info=True)
            report["valid"] = False
            report["errors"].append(f"验证过程出错: {str(e)}")
            return report
    
    def check_missing_files(self) -> List[int]:
        """检查缺失的章节文件
        
        Returns:
            缺失文件的章节序号列表
        """
        missing = []
        
        all_chapters = self.registry.get_all_chapters()
        for chapter in all_chapters:
            file_path = self.project_path / chapter["file_path"]
            if not file_path.exists():
                missing.append(chapter["order"])
        
        return missing
    
    def check_missing_l1_indexes(self) -> List[int]:
        """检查缺失的L1索引
        
        Returns:
            缺失L1索引的章节序号列表
        """
        missing = []
        
        all_chapters = self.registry.get_all_chapters()
        for chapter in all_chapters:
            if not chapter.get("has_l1_index", False):
                missing.append(chapter["order"])
        
        return missing
    
    def check_orphan_files(self) -> List[str]:
        """检查孤立的章节文件（在文件系统中但不在映射表中）
        
        Returns:
            孤立文件列表
        """
        orphans = []
        
        if not self.chapters_dir.exists():
            return orphans
        
        # 获取所有章节文件
        chapter_files = list(self.chapters_dir.glob("chapter_*.md"))
        
        # 获取映射表中的所有文件路径
        all_chapters = self.registry.get_all_chapters()
        registered_files = {chapter["file_path"] for chapter in all_chapters}
        
        # 检查每个文件
        for file_path in chapter_files:
            relative_path = f"chapters/{file_path.name}"
            if relative_path not in registered_files:
                orphans.append(file_path.name)
        
        return orphans
    
    # ==================== 内部方法 ====================
    
    def _check_structure(self) -> Dict:
        """检查映射表结构"""
        result = {
            "valid": True,
            "errors": []
        }
        
        try:
            registry_data = self.registry._load_registry()
            if not registry_data:
                result["valid"] = False
                result["errors"].append("无法加载映射表")
                return result
            
            # 检查必需字段
            required_fields = ["version", "work_id", "work_name", "total_chapters", "chapters"]
            for field in required_fields:
                if field not in registry_data:
                    result["valid"] = False
                    result["errors"].append(f"缺少必需字段: {field}")
            
            # 检查版本
            if registry_data.get("version") != ChapterRegistry.VERSION:
                result["errors"].append(f"版本不匹配: {registry_data.get('version')} != {ChapterRegistry.VERSION}")
            
            # 检查章节数据
            chapters = registry_data.get("chapters", {})
            if not isinstance(chapters, dict):
                result["valid"] = False
                result["errors"].append("chapters 字段类型错误")
            
            # 检查总数是否匹配
            if len(chapters) != registry_data.get("total_chapters", 0):
                result["errors"].append(f"章节总数不匹配: {len(chapters)} != {registry_data.get('total_chapters')}")
            
        except Exception as e:
            result["valid"] = False
            result["errors"].append(f"结构检查失败: {str(e)}")
        
        return result
    
    def _check_filesystem_consistency(self) -> Dict:
        """检查文件系统一致性"""
        result = {
            "errors": [],
            "warnings": []
        }
        
        try:
            all_chapters = self.registry.get_all_chapters()
            
            for chapter in all_chapters:
                order = chapter["order"]
                file_path = self.project_path / chapter["file_path"]
                
                # 检查文件是否存在
                if not file_path.exists():
                    result["errors"].append(f"章节文件不存在: order={order}, path={chapter['file_path']}")
                    continue
                
                # 检查文件大小
                file_size = file_path.stat().st_size
                if file_size == 0:
                    result["warnings"].append(f"章节文件为空: order={order}")
                
                # 检查字数是否匹配
                if chapter.get("has_content") and chapter.get("word_count", 0) == 0:
                    result["warnings"].append(f"章节标记有内容但字数为0: order={order}")
            
            # 检查孤立文件
            orphans = self.check_orphan_files()
            if orphans:
                result["warnings"].append(f"发现 {len(orphans)} 个孤立文件（未在映射表中注册）")
        
        except Exception as e:
            result["errors"].append(f"文件系统检查失败: {str(e)}")
        
        return result
    
    def _check_l1_indexes(self) -> Dict:
        """检查L1索引"""
        result = {
            "warnings": []
        }
        
        try:
            all_chapters = self.registry.get_all_chapters()
            missing_count = 0
            
            for chapter in all_chapters:
                if not chapter.get("has_l1_index", False):
                    missing_count += 1
            
            if missing_count > 0:
                result["warnings"].append(f"有 {missing_count} 个章节缺少L1索引")
        
        except Exception as e:
            result["warnings"].append(f"L1索引检查失败: {str(e)}")
        
        return result
    
    def _check_order_continuity(self) -> Dict:
        """检查序号连续性"""
        result = {
            "warnings": []
        }
        
        try:
            all_chapters = self.registry.get_all_chapters(sort_by="order")
            
            if not all_chapters:
                return result
            
            # 检查序号是否从1开始
            first_order = all_chapters[0]["order"]
            if first_order != 1:
                result["warnings"].append(f"章节序号不从1开始: 第一章序号为 {first_order}")
            
            # 检查序号是否连续
            for i in range(len(all_chapters) - 1):
                current_order = all_chapters[i]["order"]
                next_order = all_chapters[i + 1]["order"]
                
                if next_order != current_order + 1:
                    result["warnings"].append(f"章节序号不连续: {current_order} -> {next_order}")
        
        except Exception as e:
            result["warnings"].append(f"序号连续性检查失败: {str(e)}")
        
        return result
    
    def _get_statistics(self) -> Dict:
        """获取统计信息"""
        try:
            all_chapters = self.registry.get_all_chapters()
            
            total_chapters = len(all_chapters)
            has_content = sum(1 for ch in all_chapters if ch.get("has_content", False))
            has_l1_index = sum(1 for ch in all_chapters if ch.get("has_l1_index", False))
            total_words = sum(ch.get("word_count", 0) for ch in all_chapters)
            
            return {
                "total_chapters": total_chapters,
                "has_content": has_content,
                "has_l1_index": has_l1_index,
                "total_words": total_words,
                "avg_words_per_chapter": total_words // total_chapters if total_chapters > 0 else 0
            }
        
        except Exception as e:
            logger.error(f"❌ 获取统计信息失败: {e}")
            return {}
    
    def generate_report(self) -> str:
        """生成可读的验证报告
        
        Returns:
            Markdown格式的报告
        """
        validation_result = self.validate_all()
        
        lines = []
        lines.append("# 章节映射表验证报告")
        lines.append("")
        lines.append(f"**验证时间**: {self._get_current_time()}")
        lines.append(f"**验证结果**: {'✅ 通过' if validation_result['valid'] else '❌ 失败'}")
        lines.append("")
        
        # 统计信息
        stats = validation_result.get("statistics", {})
        if stats:
            lines.append("## 📊 统计信息")
            lines.append("")
            lines.append(f"- **章节总数**: {stats.get('total_chapters', 0)}")
            lines.append(f"- **有内容的章节**: {stats.get('has_content', 0)}")
            lines.append(f"- **有L1索引的章节**: {stats.get('has_l1_index', 0)}")
            lines.append(f"- **总字数**: {stats.get('total_words', 0):,}")
            lines.append(f"- **平均字数**: {stats.get('avg_words_per_chapter', 0):,}")
            lines.append("")
        
        # 错误
        errors = validation_result.get("errors", [])
        if errors:
            lines.append("## ❌ 错误")
            lines.append("")
            for i, error in enumerate(errors, 1):
                lines.append(f"{i}. {error}")
            lines.append("")
        
        # 警告
        warnings = validation_result.get("warnings", [])
        if warnings:
            lines.append("## ⚠️ 警告")
            lines.append("")
            for i, warning in enumerate(warnings, 1):
                lines.append(f"{i}. {warning}")
            lines.append("")
        
        # 检查详情
        checks = validation_result.get("checks", {})
        if checks:
            lines.append("## 🔍 检查详情")
            lines.append("")
            
            for check_name, check_result in checks.items():
                lines.append(f"### {check_name}")
                lines.append("")
                
                if isinstance(check_result, dict):
                    if check_result.get("valid") is not None:
                        lines.append(f"- **状态**: {'✅ 通过' if check_result['valid'] else '❌ 失败'}")
                    
                    if check_result.get("errors"):
                        lines.append(f"- **错误数**: {len(check_result['errors'])}")
                    
                    if check_result.get("warnings"):
                        lines.append(f"- **警告数**: {len(check_result['warnings'])}")
                
                lines.append("")
        
        return "\n".join(lines)
    
    def _get_current_time(self) -> str:
        """获取当前时间字符串"""
        from datetime import datetime
        return datetime.now().strftime("%Y-%m-%d %H:%M:%S")

