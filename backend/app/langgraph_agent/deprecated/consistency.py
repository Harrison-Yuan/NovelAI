"""
一致性检查 Subagent - 重构版

基于 World Bible 结构化数据做规则匹配检查：
1. State.characters → 角色等级、位置、持有物品
2. Relations.edges → 人物关系
3. Hooks.hooks → 伏笔状态
4. Hooks.conflicts → 冲突状态
5. World.concepts → 能力系统、等级体系
6. Style.features → 文风一致性
"""

import json
import asyncio
import re
from typing import Dict, List, Optional, Any, Set
from dataclasses import dataclass, field, asdict
from enum import Enum

from app.core.logging_config import get_logger
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.services.project.project_context import project_context
from app.services.world_bible import WorldBibleStore, WorldBible

logger = get_logger(__name__)


class IssueSeverity(Enum):
    """问题严重程度"""
    ERROR = "error"      # 严重冲突，必须修复
    WARNING = "warning"  # 潜在问题，建议修复
    INFO = "info"        # 轻微问题，可忽略


class IssueCategory(Enum):
    """问题分类"""
    CHARACTER_LEVEL = "character_level"     # 角色等级
    CHARACTER_LOCATION = "character_location"  # 角色位置
    CHARACTER_INVENTORY = "character_inventory"  # 角色物品
    RELATION = "relation"           # 人物关系
    HOOK = "hook"                   # 伏笔状态
    CONFLICT = "conflict"           # 冲突状态
    ABILITY = "ability"             # 能力系统
    STYLE = "style"                 # 文风


@dataclass
class ConsistencyIssue:
    """一致性问题"""
    severity: str  # error/warning/info
    category: str  # character_level/relation/hook/...
    description: str
    source: str  # 问题来源（如 "State.characters" 或 "World Bible"）
    suggestion: str  # 修复建议
    world_bible_value: str = ""  # World Bible 中的值
    content_value: str = ""  # 内容中检测到的值
    original_text: str = ""  # 原文片段
    corrected_text: str = ""  # 修正后的文本
    
    def to_dict(self) -> Dict:
        return asdict(self)


@dataclass
class ConsistencyReport:
    """一致性检查报告"""
    content_checked: str
    chapter_order: Optional[int] = None
    issues: List[ConsistencyIssue] = field(default_factory=list)
    checked_at: str = ""
    duration_ms: int = 0
    
    # 统计
    entities_checked: int = 0
    relations_checked: int = 0
    hooks_checked: int = 0
    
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
            return "✅ 未发现设定冲突\n\n" + \
                   f"已检查: {self.entities_checked} 个实体, {self.relations_checked} 个关系, {self.hooks_checked} 个伏笔"
        
        lines = [
            f"### 一致性检查报告",
            f"发现 **{len(self.issues)}** 个问题（{self.error_count} 错误，{self.warning_count} 警告）",
            ""
        ]
        
        for issue in self.issues:
            icon = "🔴" if issue.severity == "error" else ("🟡" if issue.severity == "warning" else "🔵")
            lines.append(f"{icon} **[{issue.category}]** {issue.description}")
            if issue.world_bible_value:
                lines.append(f"   📖 World Bible: `{issue.world_bible_value}`")
            if issue.content_value:
                lines.append(f"   📝 内容中: `{issue.content_value}`")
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
            "has_errors": self.has_errors,
            "stats": {
                "entities_checked": self.entities_checked,
                "relations_checked": self.relations_checked,
                "hooks_checked": self.hooks_checked
            }
        }


class ConsistencySubagent:
    """一致性检查子Agent - 基于 World Bible 结构化数据"""
    
    def __init__(self, project_path: str = None, model: str = "deepseek"):
        self.project_path = project_path or str(project_context.get_project_path())
        self.llm = get_llm_provider(model)
        self._world_bible: Optional[WorldBible] = None
    
    def _load_world_bible(self) -> Optional[WorldBible]:
        """加载 World Bible"""
        if self._world_bible:
            return self._world_bible
        
        try:
            store = WorldBibleStore(self.project_path)
            self._world_bible = store.load()
            return self._world_bible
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
        
        基于 World Bible 结构化数据做规则匹配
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
        
        # 第一步：从内容中提取关键信息（LLM）
        extracted_info = await self._extract_content_info(content)
        
        # 第二步：基于 World Bible 结构化数据做规则匹配
        categories = check_categories or [
            "character_state", "relation", "hook", "ability", "style"
        ]
        
        if "character_state" in categories:
            issues = self._check_character_state(extracted_info, world_bible)
            report.issues.extend(issues)
            report.entities_checked = len(world_bible.state.characters) if world_bible.state else 0
        
        if "relation" in categories:
            issues = self._check_relations(extracted_info, world_bible)
            report.issues.extend(issues)
            report.relations_checked = len(world_bible.relations.edges) if world_bible.relations else 0
        
        if "hook" in categories:
            issues = self._check_hooks(extracted_info, world_bible)
            report.issues.extend(issues)
            report.hooks_checked = len(world_bible.hooks.hooks) if world_bible.hooks else 0
        
        if "ability" in categories:
            issues = self._check_abilities(extracted_info, world_bible)
            report.issues.extend(issues)
        
        if "style" in categories:
            issues = await self._check_style(content, world_bible)
            report.issues.extend(issues)
        
        report.duration_ms = int((time.time() - start_time) * 1000)
        report.checked_at = time.strftime("%Y-%m-%d %H:%M:%S")
        
        logger.info(f"✅ 一致性检查完成: {len(report.issues)} 个问题, 耗时 {report.duration_ms}ms")
        return report
    
    async def _extract_content_info(self, content: str) -> Dict[str, Any]:
        """
        从内容中提取关键信息（LLM）
        
        提取结构化信息供后续规则匹配
        """
        prompt = f"""从以下小说内容中提取关键信息，返回 JSON 格式。

【内容】
{content[:3000]}

请提取：
1. mentioned_characters: 提到的角色名称列表
2. character_levels: 角色等级信息 {{"角色名": "等级描述"}}
3. character_locations: 角色位置 {{"角色名": "位置"}}
4. used_items: 使用的物品 {{"角色名": ["物品1", "物品2"]}}
5. mentioned_relations: 关系描述 [{{"source": "A", "target": "B", "type": "关系类型"}}]
6. mentioned_hooks: 提到的伏笔/悬念
7. used_abilities: 使用的能力/技能 {{"角色名": ["能力1"]}}
8. pov: 叙事人称（第一人称/第三人称）

返回 JSON：
```json
{{
  "mentioned_characters": [],
  "character_levels": {{}},
  "character_locations": {{}},
  "used_items": {{}},
  "mentioned_relations": [],
  "mentioned_hooks": [],
  "used_abilities": {{}},
  "pov": ""
}}
```
"""
        
        try:
            response = await self.llm.chat([Message(role="user", content=prompt)])
            return self._extract_json(response)
        except Exception as e:
            logger.error(f"提取内容信息失败: {e}")
            return {}
    
    def _check_character_state(
        self,
        extracted_info: Dict,
        world_bible: WorldBible
    ) -> List[ConsistencyIssue]:
        """
        基于 State.characters 检查角色状态一致性
        """
        issues = []
        
        if not world_bible.state or not world_bible.state.characters:
            return issues
        
        # 构建角色状态索引
        state_index: Dict[str, Any] = {}
        for char_state in world_bible.state.characters:
            state_index[char_state.name] = char_state
        
        # 检查等级
        for char_name, content_level in extracted_info.get("character_levels", {}).items():
            if char_name in state_index:
                wb_level = state_index[char_name].level
                if wb_level and content_level and not self._level_match(content_level, wb_level):
                    issues.append(ConsistencyIssue(
                        severity="error",
                        category="character_level",
                        description=f"角色 {char_name} 的等级与 World Bible 不一致",
                        source="State.characters",
                        world_bible_value=wb_level,
                        content_value=content_level,
                        suggestion=f"将等级修改为 {wb_level}，或更新 World Bible"
                    ))
        
        # 检查位置
        for char_name, content_location in extracted_info.get("character_locations", {}).items():
            if char_name in state_index:
                wb_location = state_index[char_name].location
                if wb_location and content_location:
                    # 位置检查相对宽松，只有明显冲突才报错
                    if not self._location_compatible(content_location, wb_location):
                        issues.append(ConsistencyIssue(
                            severity="warning",
                            category="character_location",
                            description=f"角色 {char_name} 的位置可能有冲突",
                            source="State.characters",
                            world_bible_value=wb_location,
                            content_value=content_location,
                            suggestion=f"确认角色是否已移动到新位置"
                        ))
        
        # 检查物品
        for char_name, used_items in extracted_info.get("used_items", {}).items():
            if char_name in state_index:
                wb_inventory = set(state_index[char_name].inventory or [])
                for item in used_items:
                    if wb_inventory and not self._item_in_inventory(item, wb_inventory):
                        issues.append(ConsistencyIssue(
                            severity="warning",
                            category="character_inventory",
                            description=f"角色 {char_name} 使用了未记录的物品: {item}",
                            source="State.characters.inventory",
                            world_bible_value=", ".join(wb_inventory),
                            content_value=item,
                            suggestion=f"将 {item} 添加到角色持有物品，或移除此物品的使用"
                        ))
        
        return issues
    
    def _check_relations(
        self,
        extracted_info: Dict,
        world_bible: WorldBible
    ) -> List[ConsistencyIssue]:
        """
        基于 Relations.edges 检查人物关系一致性
        """
        issues = []
        
        if not world_bible.relations or not world_bible.relations.edges:
            return issues
        
        # 构建关系索引：(source, target) -> Relation
        relation_index: Dict[tuple, Any] = {}
        for rel in world_bible.relations.edges:
            relation_index[(rel.source, rel.target)] = rel
            relation_index[(rel.target, rel.source)] = rel  # 双向索引
        
        for mentioned_rel in extracted_info.get("mentioned_relations", []):
            source = mentioned_rel.get("source", "")
            target = mentioned_rel.get("target", "")
            rel_type = mentioned_rel.get("type", "")
            
            key = (source, target)
            if key in relation_index:
                wb_rel = relation_index[key]
                # 检查关系类型是否冲突
                if rel_type and wb_rel.type and not self._relation_compatible(rel_type, wb_rel.type):
                    issues.append(ConsistencyIssue(
                        severity="warning",
                        category="relation",
                        description=f"{source} 和 {target} 的关系描述与 World Bible 不同",
                        source="Relations.edges",
                        world_bible_value=wb_rel.type,
                        content_value=rel_type,
                        suggestion=f"保持关系描述一致，或更新 World Bible"
                    ))
        
        return issues
    
    def _check_hooks(
        self,
        extracted_info: Dict,
        world_bible: WorldBible
    ) -> List[ConsistencyIssue]:
        """
        基于 Hooks.hooks 检查伏笔状态一致性
        """
        issues = []
        
        if not world_bible.hooks:
            return issues
        
        # 构建伏笔索引
        resolved_hooks: Set[str] = set()
        active_hooks: Dict[str, str] = {}
        
        for hook in world_bible.hooks.hooks:
            if hook.status == "Resolved":
                resolved_hooks.add(hook.desc.lower())
                if hook.id:
                    resolved_hooks.add(hook.id.lower())
            else:
                active_hooks[hook.desc.lower()] = hook.desc
        
        # 检查内容中提到的伏笔
        for mentioned_hook in extracted_info.get("mentioned_hooks", []):
            hook_lower = mentioned_hook.lower() if isinstance(mentioned_hook, str) else ""
            
            # 检查是否使用了已解决的伏笔
            for resolved in resolved_hooks:
                if resolved in hook_lower or hook_lower in resolved:
                    issues.append(ConsistencyIssue(
                        severity="warning",
                        category="hook",
                        description=f"提到了已解决的伏笔: {mentioned_hook}",
                        source="Hooks.hooks",
                        world_bible_value="状态: Resolved",
                        content_value=mentioned_hook,
                        suggestion="该伏笔已在之前章节解决，请检查是否需要移除此引用"
                    ))
                    break
        
        return issues
    
    def _check_abilities(
        self,
        extracted_info: Dict,
        world_bible: WorldBible
    ) -> List[ConsistencyIssue]:
        """
        基于 World.concepts (category=能力系统) + Entities 检查能力一致性
        """
        issues = []
        
        # 收集角色能力（从 entities.items 的 attributes）
        char_abilities: Dict[str, Set[str]] = {}
        if world_bible.entities and world_bible.entities.items:
            for entity in world_bible.entities.items:
                if entity.type in ["主要角色", "次要角色", "Character", "人物"]:
                    abilities = set()
                    if hasattr(entity, 'attributes') and entity.attributes:
                        for key, value in entity.attributes.items():
                            if "能力" in key or "技能" in key:
                                abilities.add(value)
                    if entity.description:
                        # 从描述中提取能力关键词
                        abilities.add(entity.description)
                    char_abilities[entity.name] = abilities
        
        # 收集能力系统设定
        ability_concepts: Set[str] = set()
        if world_bible.world and world_bible.world.concepts:
            for concept in world_bible.world.concepts:
                if concept.category == "能力系统":
                    ability_concepts.add(concept.name.lower())
                    ability_concepts.add(concept.description.lower())
        
        # 检查内容中使用的能力
        for char_name, used_abilities in extracted_info.get("used_abilities", {}).items():
            if char_name in char_abilities:
                known_abilities = char_abilities[char_name]
                for ability in used_abilities:
                    # 检查是否是已知能力
                    if not self._ability_known(ability, known_abilities, ability_concepts):
                        issues.append(ConsistencyIssue(
                            severity="warning",
                            category="ability",
                            description=f"角色 {char_name} 使用了未记录的能力: {ability}",
                            source="Entities + World.concepts",
                            world_bible_value="未找到匹配",
                            content_value=ability,
                            suggestion=f"将此能力添加到角色设定，或检查是否为新技能"
                        ))
        
        return issues
    
    async def _check_style(
        self,
        content: str,
        world_bible: WorldBible
    ) -> List[ConsistencyIssue]:
        """
        基于 Style.features 检查文风一致性
        """
        issues = []
        
        if not world_bible.style or not world_bible.style.features:
            return issues
        
        style = world_bible.style.features
        
        # 检查叙事人称（简单规则匹配）
        first_person_markers = ["我", "我的", "我们"]
        has_first_person = any(marker in content[:500] for marker in first_person_markers)
        
        if style.pov == "第三人称" and has_first_person:
            # 需要确认是否是角色对话
            dialogue_check = re.search(r'[""「].*?[""」]', content[:500])
            if not dialogue_check:
                issues.append(ConsistencyIssue(
                    severity="info",
                    category="style",
                    description="检测到第一人称叙述，但 World Bible 设定为第三人称",
                    source="Style.features.pov",
                    world_bible_value=style.pov,
                    content_value="第一人称",
                    suggestion="确认是否为角色对话，或调整叙事人称"
                ))
        
        return issues
    
    # ==================== 辅助方法 ====================
    
    def _level_match(self, content_level: str, wb_level: str) -> bool:
        """检查等级是否匹配"""
        content_level = content_level.lower().strip()
        wb_level = wb_level.lower().strip()
        return content_level in wb_level or wb_level in content_level
    
    def _location_compatible(self, content_loc: str, wb_loc: str) -> bool:
        """检查位置是否兼容"""
        # 简单包含检查
        content_loc = content_loc.lower()
        wb_loc = wb_loc.lower()
        return content_loc in wb_loc or wb_loc in content_loc or content_loc == wb_loc
    
    def _item_in_inventory(self, item: str, inventory: Set[str]) -> bool:
        """检查物品是否在库存中"""
        item_lower = item.lower()
        for inv_item in inventory:
            if item_lower in inv_item.lower() or inv_item.lower() in item_lower:
                return True
        return False
    
    def _relation_compatible(self, content_type: str, wb_type: str) -> bool:
        """检查关系类型是否兼容"""
        content_type = content_type.lower()
        wb_type = wb_type.lower()
        
        # 同义词映射
        synonyms = {
            "师徒": ["师父", "徒弟", "老师", "学生"],
            "父子": ["父亲", "儿子", "爸爸"],
            "朋友": ["好友", "挚友", "朋友"],
            "敌人": ["对手", "仇人", "敌对"],
        }
        
        if content_type == wb_type:
            return True
        
        for key, values in synonyms.items():
            if (content_type in values or content_type == key) and \
               (wb_type in values or wb_type == key):
                return True
        
        return False
    
    def _ability_known(self, ability: str, known_abilities: Set[str], ability_concepts: Set[str]) -> bool:
        """检查能力是否已知"""
        ability_lower = ability.lower()
        
        for known in known_abilities:
            if ability_lower in known.lower() or known.lower() in ability_lower:
                return True
        
        for concept in ability_concepts:
            if ability_lower in concept or concept in ability_lower:
                return True
        
        return False
    
    def _extract_json(self, text: str) -> Dict:
        """从文本中提取 JSON"""
        try:
            return json.loads(text)
        except:
            pass
        
        # 尝试找 ``` 代码块
        match = re.search(r'```(?:json)?\s*([\s\S]*?)```', text)
        if match:
            try:
                return json.loads(match.group(1))
            except:
                pass
        
        # 尝试找 {} 块
        match = re.search(r'\{[\s\S]*\}', text)
        if match:
            try:
                return json.loads(match.group())
            except:
                pass
        
        return {}
    
    async def auto_fix(
        self,
        content: str,
        issues: List[ConsistencyIssue]
    ) -> tuple[str, List[ConsistencyIssue]]:
        """
        自动修复设定冲突（P3 自愈闭环）
        
        - warning/info: 尝试自动修复
        - error: 返回供人工处理
        """
        fixed_content = content
        unfixed_issues = []
        fixed_count = 0
        
        for issue in issues:
            if issue.severity == "error":
                # 严重问题不自动修复
                unfixed_issues.append(issue)
                continue
            
            # 如果已有修正文本，直接替换
            if issue.corrected_text and issue.original_text:
                if issue.original_text in fixed_content:
                    fixed_content = fixed_content.replace(
                        issue.original_text,
                        issue.corrected_text,
                        1
                    )
                    fixed_count += 1
                    logger.info(f"✅ 自动修复（直接替换）: {issue.description}")
                    continue
            
            # 尝试使用 LLM 生成修正
            try:
                corrected = await self._llm_fix_issue(fixed_content, issue)
                if corrected and corrected != fixed_content:
                    fixed_content = corrected
                    fixed_count += 1
                    logger.info(f"✅ 自动修复（LLM）: {issue.description}")
                else:
                    unfixed_issues.append(issue)
            except Exception as e:
                logger.warning(f"自动修复失败: {e}")
                unfixed_issues.append(issue)
        
        logger.info(f"🔧 自愈完成: 修复 {fixed_count} 个, 剩余 {len(unfixed_issues)} 个")
        return fixed_content, unfixed_issues
    
    async def _llm_fix_issue(
        self,
        content: str,
        issue: ConsistencyIssue
    ) -> Optional[str]:
        """
        使用 LLM 修复单个问题
        """
        # 找到问题相关的上下文（前后各50字）
        search_term = issue.content_value or issue.description[:20]
        
        # 构建修复提示
        prompt = f"""请修复以下小说内容中的设定冲突问题。

【问题】
类型: {issue.category}
描述: {issue.description}
正确设定: {issue.world_bible_value}
当前错误: {issue.content_value}
建议: {issue.suggestion}

【原文】
{content[:2000]}

请直接输出修复后的完整内容（只输出修复后的文本，不要解释）：
"""
        
        try:
            response = await self.llm.chat([Message(role="user", content=prompt)])
            
            # 验证修复结果
            if response and len(response) > len(content) * 0.5:
                return response.strip()
            return None
        except Exception as e:
            logger.warning(f"LLM 修复失败: {e}")
            return None
    
    async def check_and_fix(
        self,
        content: str,
        chapter_order: Optional[int] = None
    ) -> tuple[str, ConsistencyReport]:
        """
        检查并自动修复（一站式接口）
        
        Returns:
            (修复后的内容, 检查报告)
        """
        # 检查
        report = await self.check_content(content, chapter_order)
        
        # 自动修复
        if report.issues:
            fixed_content, remaining_issues = await self.auto_fix(content, report.issues)
            report.issues = remaining_issues
            return fixed_content, report
        
        return content, report

