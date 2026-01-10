"""
一致性检查 Subagent

负责检查生成内容与已有设定的一致性：
1. 角色设定一致性（性格、能力、外貌）
2. 物品使用一致性（类型、功能）
3. 时间线一致性
4. 地点/场景一致性
5. 伏笔使用一致性
"""

import json
import asyncio
from typing import Dict, List, Optional, Any
from dataclasses import dataclass, field, asdict
from enum import Enum

from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.services.project.project_context import project_context
from app.services.world_bible import WorldBibleStore

logger = get_logger(__name__)


class IssueSeverity(Enum):
    """问题严重程度"""
    ERROR = "error"      # 严重冲突，必须修复
    WARNING = "warning"  # 潜在问题，建议修复
    INFO = "info"        # 轻微问题，可忽略


class IssueCategory(Enum):
    """问题分类"""
    CHARACTER = "character"     # 角色设定
    ITEM = "item"               # 物品使用
    TIMELINE = "timeline"       # 时间线
    LOCATION = "location"       # 地点场景
    ABILITY = "ability"         # 能力技能
    HOOK = "hook"               # 伏笔使用
    STYLE = "style"             # 文风一致性


@dataclass
class ConsistencyIssue:
    """一致性问题"""
    severity: str  # error/warning/info
    category: str  # character/item/timeline/location/ability/hook/style
    description: str
    source: str  # 问题来源（如"第15章"或"World Bible"）
    suggestion: str  # 修复建议
    original_text: str = ""  # 原文
    corrected_text: str = ""  # 修正后的文本（如可自动修复）
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class ConsistencyReport:
    """一致性检查报告"""
    content_checked: str  # 被检查的内容摘要
    chapter_order: Optional[int] = None
    issues: List[ConsistencyIssue] = field(default_factory=list)
    checked_at: str = ""
    duration_ms: int = 0
    
    @property
    def has_errors(self) -> bool:
        return any(i.severity == "error" for i in self.issues)
    
    @property
    def error_count(self) -> int:
        return len([i for i in self.issues if i.severity == "error"])
    
    @property
    def warning_count(self) -> int:
        return len([i for i in self.issues if i.severity == "warning"])
    
    def to_markdown(self) -> str:
        """转换为 Markdown 格式"""
        if not self.issues:
            return "✅ 未发现设定冲突"
        
        lines = [
            f"### 一致性检查报告",
            f"发现 **{len(self.issues)}** 个问题（{self.error_count} 错误，{self.warning_count} 警告）",
            ""
        ]
        
        for issue in self.issues:
            icon = "🔴" if issue.severity == "error" else ("🟡" if issue.severity == "warning" else "🔵")
            lines.append(f"{icon} **[{issue.category}]** {issue.description}")
            lines.append(f"   📍 来源: {issue.source}")
            lines.append(f"   💡 建议: {issue.suggestion}")
            lines.append("")
        
        return "\n".join(lines)
    
    def to_dict(self) -> Dict:
        return {
            "content_checked": self.content_checked[:100] + "..." if len(self.content_checked) > 100 else self.content_checked,
            "chapter_order": self.chapter_order,
            "issues": [i.to_dict() for i in self.issues],
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "has_errors": self.has_errors
        }


class ConsistencySubagent:
    """一致性检查子Agent"""
    
    def __init__(self, project_path: str = None, model: str = "deepseek"):
        self.project_path = project_path or str(project_context.get_project_path())
        self.llm = get_llm_provider(model)
        
        # 缓存 World Bible
        self._world_bible = None
        self._world_bible_cache_time = None
    
    def _load_world_bible(self) -> Optional[Any]:
        """加载 World Bible（带缓存）"""
        try:
            store = WorldBibleStore(self.project_path)
            return store.load()
        except Exception as e:
            logger.warning(f"加载 World Bible 失败: {e}")
            return None
    
    async def check_content(
        self,
        content: str,
        chapter_order: Optional[int] = None,
        check_categories: List[str] = None
    ) -> ConsistencyReport:
        """
        检查内容一致性
        
        Args:
            content: 要检查的内容
            chapter_order: 章节序号（用于上下文）
            check_categories: 要检查的类别，默认全部
            
        Returns:
            ConsistencyReport
        """
        import time
        start_time = time.time()
        
        logger.info(f"🔍 开始一致性检查: 内容长度={len(content)}, 章节={chapter_order}")
        
        report = ConsistencyReport(
            content_checked=content,
            chapter_order=chapter_order
        )
        
        # 加载 World Bible
        world_bible = self._load_world_bible()
        if not world_bible:
            logger.warning("⚠️ 无法加载 World Bible，跳过一致性检查")
            return report
        
        # 并行检查各类别
        categories = check_categories or ["character", "item", "ability", "timeline"]
        
        check_tasks = []
        for category in categories:
            if category == "character":
                check_tasks.append(self._check_character_consistency(content, world_bible))
            elif category == "item":
                check_tasks.append(self._check_item_consistency(content, world_bible))
            elif category == "ability":
                check_tasks.append(self._check_ability_consistency(content, world_bible))
            elif category == "timeline":
                check_tasks.append(self._check_timeline_consistency(content, chapter_order))
        
        results = await asyncio.gather(*check_tasks, return_exceptions=True)
        
        for result in results:
            if isinstance(result, Exception):
                logger.error(f"检查失败: {result}")
            elif isinstance(result, list):
                report.issues.extend(result)
        
        report.duration_ms = int((time.time() - start_time) * 1000)
        report.checked_at = time.strftime("%Y-%m-%d %H:%M:%S")
        
        logger.info(f"✅ 一致性检查完成: {len(report.issues)} 个问题, 耗时 {report.duration_ms}ms")
        return report
    
    async def _check_character_consistency(
        self,
        content: str,
        world_bible: Any
    ) -> List[ConsistencyIssue]:
        """检查角色一致性"""
        issues = []
        
        # 获取 World Bible 中的角色
        characters = {}
        if world_bible.entities:
            for entity in world_bible.entities:
                if entity.type in ["主要角色", "次要角色", "Character"]:
                    characters[entity.name] = {
                        "description": entity.description,
                        "traits": entity.attributes
                    }
        
        if not characters:
            return issues
        
        # 使用 LLM 检查
        prompt = f"""检查以下文本中的角色描写是否与已有设定一致。

【已有角色设定】
{json.dumps(characters, ensure_ascii=False, indent=2)}

【待检查文本】
{content[:2000]}

请检查：
1. 角色性格是否一致
2. 角色外貌是否一致
3. 角色称呼是否正确
4. 角色关系是否正确

如发现不一致，返回JSON数组：
[{{"severity": "error/warning", "description": "问题描述", "source": "World Bible", "suggestion": "修复建议", "original_text": "原文", "corrected_text": "修正文本"}}]
如无问题返回：[]
"""
        
        try:
            response = await self.llm.chat([Message(role="user", content=prompt)])
            result = self._extract_json_array(response)
            
            for item in result:
                issues.append(ConsistencyIssue(
                    severity=item.get("severity", "warning"),
                    category="character",
                    description=item.get("description", ""),
                    source=item.get("source", "World Bible"),
                    suggestion=item.get("suggestion", ""),
                    original_text=item.get("original_text", ""),
                    corrected_text=item.get("corrected_text", "")
                ))
        except Exception as e:
            logger.error(f"角色一致性检查失败: {e}")
        
        return issues
    
    async def _check_item_consistency(
        self,
        content: str,
        world_bible: Any
    ) -> List[ConsistencyIssue]:
        """检查物品一致性"""
        issues = []
        
        # 获取 World Bible 中的物品
        items = {}
        if world_bible.entities:
            for entity in world_bible.entities:
                if entity.type in ["物品", "武器", "道具", "Item"]:
                    items[entity.name] = {
                        "description": entity.description,
                        "type": entity.type
                    }
        
        if not items:
            return issues
        
        prompt = f"""检查以下文本中的物品使用是否与已有设定一致。

【已有物品设定】
{json.dumps(items, ensure_ascii=False, indent=2)}

【待检查文本】
{content[:2000]}

请检查：
1. 物品类型是否正确（如飞刀不应描述为剑）
2. 物品功能是否正确
3. 物品名称是否正确

如发现不一致，返回JSON数组：
[{{"severity": "error/warning", "description": "问题描述", "source": "World Bible", "suggestion": "修复建议"}}]
如无问题返回：[]
"""
        
        try:
            response = await self.llm.chat([Message(role="user", content=prompt)])
            result = self._extract_json_array(response)
            
            for item in result:
                issues.append(ConsistencyIssue(
                    severity=item.get("severity", "warning"),
                    category="item",
                    description=item.get("description", ""),
                    source=item.get("source", "World Bible"),
                    suggestion=item.get("suggestion", "")
                ))
        except Exception as e:
            logger.error(f"物品一致性检查失败: {e}")
        
        return issues
    
    async def _check_ability_consistency(
        self,
        content: str,
        world_bible: Any
    ) -> List[ConsistencyIssue]:
        """检查能力/技能一致性"""
        issues = []
        
        # 获取能力相关设定
        abilities = {}
        if world_bible.entities:
            for entity in world_bible.entities:
                if entity.type in ["技能", "能力", "Ability"]:
                    abilities[entity.name] = entity.description
        
        # 也从角色属性中提取能力
        if world_bible.entities:
            for entity in world_bible.entities:
                if entity.type in ["主要角色", "次要角色"]:
                    if entity.attributes:
                        for key, value in entity.attributes.items():
                            if "能力" in key or "技能" in key:
                                abilities[f"{entity.name}的{key}"] = value
        
        if not abilities:
            return issues
        
        prompt = f"""检查以下文本中的能力/技能描写是否与已有设定一致。

【已有能力设定】
{json.dumps(abilities, ensure_ascii=False, indent=2)}

【待检查文本】
{content[:2000]}

请检查：
1. 角色使用的能力是否在其能力范围内
2. 能力效果是否与设定一致
3. 能力名称是否正确

如发现不一致，返回JSON数组：
[{{"severity": "error/warning", "description": "问题描述", "source": "World Bible", "suggestion": "修复建议"}}]
如无问题返回：[]
"""
        
        try:
            response = await self.llm.chat([Message(role="user", content=prompt)])
            result = self._extract_json_array(response)
            
            for item in result:
                issues.append(ConsistencyIssue(
                    severity=item.get("severity", "warning"),
                    category="ability",
                    description=item.get("description", ""),
                    source=item.get("source", "World Bible"),
                    suggestion=item.get("suggestion", "")
                ))
        except Exception as e:
            logger.error(f"能力一致性检查失败: {e}")
        
        return issues
    
    async def _check_timeline_consistency(
        self,
        content: str,
        chapter_order: Optional[int]
    ) -> List[ConsistencyIssue]:
        """检查时间线一致性"""
        issues = []
        
        # 获取最近章节的时间线信息
        try:
            from app.novel_tools.query.chapter_query import ChapterQueryService
            
            service = ChapterQueryService(self.project_path)
            timeline_context = []
            
            # 获取前3章的时间相关信息
            if chapter_order:
                for order in range(max(1, chapter_order - 3), chapter_order):
                    chapter = await service.get_chapter_by_order(order)
                    if chapter:
                        # 提取时间相关信息
                        chapter_content = chapter.get("content", "")[-500:]
                        timeline_context.append(f"第{order}章: {chapter_content}")
            
            if not timeline_context:
                return issues
            
            prompt = f"""检查以下新内容的时间线是否与前文一致。

【前文时间线】
{chr(10).join(timeline_context)}

【待检查内容】
{content[:1500]}

请检查：
1. 时间顺序是否正确（如白天/夜晚、季节等）
2. 事件发生的时间间隔是否合理
3. 是否存在时间矛盾（如角色同时出现在两个地方）

如发现不一致，返回JSON数组：
[{{"severity": "warning", "description": "问题描述", "source": "第X章", "suggestion": "修复建议"}}]
如无问题返回：[]
"""
            
            response = await self.llm.chat([Message(role="user", content=prompt)])
            result = self._extract_json_array(response)
            
            for item in result:
                issues.append(ConsistencyIssue(
                    severity=item.get("severity", "warning"),
                    category="timeline",
                    description=item.get("description", ""),
                    source=item.get("source", "前文"),
                    suggestion=item.get("suggestion", "")
                ))
        except Exception as e:
            logger.error(f"时间线一致性检查失败: {e}")
        
        return issues
    
    def _extract_json_array(self, text: str) -> List[Dict]:
        """从文本中提取 JSON 数组"""
        import re
        
        # 尝试直接解析
        try:
            result = json.loads(text)
            if isinstance(result, list):
                return result
        except:
            pass
        
        # 尝试找 [] 块
        match = re.search(r'\[[\s\S]*\]', text)
        if match:
            try:
                return json.loads(match.group())
            except:
                pass
        
        # 尝试找 ``` 代码块
        match = re.search(r'```(?:json)?\s*([\s\S]*?)```', text)
        if match:
            try:
                return json.loads(match.group(1))
            except:
                pass
        
        return []
    
    async def auto_fix(
        self,
        content: str,
        issues: List[ConsistencyIssue]
    ) -> tuple[str, List[ConsistencyIssue]]:
        """
        自动修复设定冲突
        
        只修复 severity=warning 的问题，error 需要人工处理
        
        Returns:
            (修复后的内容, 未能修复的问题列表)
        """
        fixed_content = content
        unfixed_issues = []
        
        for issue in issues:
            if issue.severity == "error":
                # 严重问题不自动修复
                unfixed_issues.append(issue)
                continue
            
            if issue.corrected_text and issue.original_text:
                # 有修正文本，直接替换
                if issue.original_text in fixed_content:
                    fixed_content = fixed_content.replace(
                        issue.original_text,
                        issue.corrected_text,
                        1  # 只替换一次
                    )
                    logger.info(f"✅ 自动修复: {issue.description}")
                else:
                    unfixed_issues.append(issue)
            else:
                # 没有明确的修正文本，需要人工处理
                unfixed_issues.append(issue)
        
        return fixed_content, unfixed_issues
