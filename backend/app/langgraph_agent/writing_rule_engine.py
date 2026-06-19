"""
Writing Rule Engine — 可插拔的网文写作规则引擎

对标 oh-story-claudecode 的 references/ 机制：
- 规则 = JSON 文件，新增规则 = 新增 JSON 文件
- 按 CreationPhase + 章节号 + 作品类型自动激活/停用
- 优先级排序，冲突时高优先级靠前
- 新增规则无需改代码、无需重新部署

架构原则：
- 引擎是纯函数式的，不依赖外部状态
- 规则目录可热加载（开发环境）/ 启动时加载（生产环境）
- 与现有 agent_node 的 System Prompt 构建无缝集成
"""

import json
from pathlib import Path
from typing import List, Optional, Dict, Any
from dataclasses import dataclass, field
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 规则文件目录（相对于 backend/）
DEFAULT_RULES_DIR = Path(__file__).parent.parent / "data" / "writing_rules"


@dataclass
class WritingRule:
    """单条写作规则"""
    id: str
    name: str
    version: str
    priority: int                           # 权重，冲突时高优先靠前
    activation: Dict[str, Any] = field(default_factory=dict)
    content: str = ""

    @classmethod
    def from_dict(cls, data: dict) -> "WritingRule":
        return cls(
            id=data.get("id", ""),
            name=data.get("name", ""),
            version=data.get("version", "0.0"),
            priority=data.get("priority", 50),
            activation=data.get("activation", {}),
            content=data.get("content", ""),
        )


class WritingRuleEngine:
    """
    写作规则引擎：扫描 → 过滤 → 聚合

    使用方式：
        engine = WritingRuleEngine()
        rules_text = engine.get_active_rules(
            phase="execution_loop",
            chapter_num=2,
            genre="玄幻",
        )
        system_prompt = base_prompt + rules_text
    """

    def __init__(self, rules_dir: Optional[Path] = None):
        self.rules_dir = rules_dir or DEFAULT_RULES_DIR
        self._rules: List[WritingRule] = []
        self._loaded = False

    def _reload(self) -> None:
        """加载/重新加载所有规则文件"""
        self._rules.clear()
        if not self.rules_dir.exists():
            logger.warning(f"规则目录不存在: {self.rules_dir}")
            return

        for json_file in sorted(self.rules_dir.glob("*.json")):
            try:
                data = json.loads(json_file.read_text(encoding="utf-8"))
                rule = WritingRule.from_dict(data)
                if rule.id and rule.content:
                    self._rules.append(rule)
                    logger.debug(f"加载写作规则: {rule.id} (priority={rule.priority})")
                else:
                    logger.warning(f"规则文件无效（缺少 id 或 content）: {json_file.name}")
            except Exception as e:
                logger.warning(f"规则文件加载失败 {json_file.name}: {e}")

        self._rules.sort(key=lambda r: r.priority, reverse=True)
        self._loaded = True
        logger.info(f"WritingRuleEngine 加载完成: {len(self._rules)} 条规则")

    def _ensure_loaded(self) -> None:
        """确保规则已加载"""
        if not self._loaded:
            self._reload()

    def get_active_rules(
        self,
        phase: str = "",
        chapter_num: int = 0,
        genre: str = "",
        tension_level: int = 0,
        reload: bool = False,
    ) -> str:
        """
        获取当前应激活的所有规则的聚合 Prompt 文本

        Args:
            phase: CreationPhase 枚举值（foundation/structure/execution_loop/polish）
            chapter_num: 当前章节序号（用于 chapter_range 过滤）
            genre: 作品类型（如"玄幻""都市"，用于 genres 过滤）
            tension_level: 当前情绪张力值 1-10
            reload: 是否重新加载规则文件（开发环境可设为 True）

        Returns:
            所有激活规则的 content 以 \n\n 拼接的字符串
        """
        if reload:
            self._reload()
        else:
            self._ensure_loaded()

        active: List[WritingRule] = []
        for rule in self._rules:
            if self._is_active(rule, phase, chapter_num, genre, tension_level):
                active.append(rule)
                logger.debug(f"激活规则: {rule.id} (phase={phase}, ch={chapter_num})")

        if not active:
            return ""

        return "\n\n".join(r.content for r in active)

    def _is_active(
        self,
        rule: WritingRule,
        phase: str,
        chapter_num: int,
        genre: str,
        tension: int,
    ) -> bool:
        """判断规则是否在当前条件下激活"""
        act = rule.activation

        # 1. Phase 过滤
        phases: list = act.get("phases", [])
        if phases and phase not in phases:
            return False

        # 2. 章节范围过滤（如 "1-3"）
        chapter_range: str = act.get("chapter_range", "")
        if chapter_range:
            if not self._in_range(chapter_num, chapter_range):
                return False

        # 3. 作品类型过滤
        genres: list = act.get("genres", [])
        if genres and genre and genre not in genres:
            return False

        # 4. 张力阈值过滤
        min_tension: int = act.get("min_tension", 0)
        if min_tension > 0 and tension < min_tension:
            return False

        return True

    @staticmethod
    def _in_range(num: int, range_str: str) -> bool:
        """判断章节号是否在范围内（如 "1-3" 或 "5"）"""
        try:
            parts = range_str.replace("~", "-").split("-")
            start = int(parts[0].strip())
            end = int(parts[-1].strip()) if len(parts) > 1 else start
            return start <= num <= end
        except (ValueError, IndexError):
            return False

    @property
    def rule_count(self) -> int:
        """已加载的规则数量"""
        self._ensure_loaded()
        return len(self._rules)

    def list_rules(self) -> List[Dict[str, Any]]:
        """列出所有规则元信息（不含 content）"""
        self._ensure_loaded()
        return [
            {
                "id": r.id,
                "name": r.name,
                "version": r.version,
                "priority": r.priority,
                "activation": r.activation,
            }
            for r in self._rules
        ]


# 全局单例
_engine: Optional[WritingRuleEngine] = None


def get_writing_rule_engine(rules_dir: Optional[Path] = None) -> WritingRuleEngine:
    """获取 WritingRuleEngine 全局单例"""
    global _engine
    if _engine is None:
        _engine = WritingRuleEngine(rules_dir)
    return _engine


def reset_writing_rule_engine() -> None:
    """重置引擎（主要用于测试）"""
    global _engine
    _engine = None
