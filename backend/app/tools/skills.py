"""Skill 能力包 — 工具按能力包组织 + 配置化装载

对齐 DeepSeek Harness 的能力三段式（Seam）：
- **Definition**（Skill 类 + Tool.skill 字段）：能力的元数据与归属
- **Provider**（loader）：工具注册时按目录标注所属能力包
- **Consumer**（agent_node / registry）：按启用状态过滤工具注入与执行

配置化装载：
- 启用状态持久化到 {project}/.novelai/agent/skills.json
- 未打开项目 / 无配置 → 全部默认启用（向后兼容，行为不变）
- 新增能力包只需在 SKILLS 注册 + 新建工具目录，无需改 agent 代码

设计约束：
- 单一路径：skill 是工具的唯一分组维度（不再维护第二套工具清单）
- 默认全启用：配置缺失时与旧行为完全一致
"""
from __future__ import annotations

import json
import threading
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional, Set

from app.core.logging_config import get_logger

logger = get_logger(__name__)


@dataclass
class Skill:
    """能力包定义（Definition）"""
    name: str
    description: str
    default_enabled: bool = True


# ═══════════════════════════════════════════════════════════
# 内置能力包
# ═══════════════════════════════════════════════════════════

SKILLS: Dict[str, Skill] = {
    skill.name: skill
    for skill in [
        Skill(
            name="core",
            description="核心能力：文件读写、目标管理、任务完成、推理思考等基础工具",
        ),
        Skill(
            name="knowledge",
            description="知识库：检索、导入、市场扫描、篇章结构分析等",
        ),
        Skill(
            name="web",
            description="联网能力：搜索等（依赖外网，可关闭）",
        ),
    ]
}

# 工具目录 → 能力包映射（Provider 标注用）
_DIR_TO_SKILL: Dict[str, str] = {
    "atomic": "core",
    "knowledge": "knowledge",
    "web": "web",
}


def skill_for_module_prefix(prefix: str) -> str:
    """按模块前缀推断能力包（loader 注册时标注 Tool.skill）"""
    first = prefix.split(".")[0] if prefix else ""
    return _DIR_TO_SKILL.get(first, "core")


# ═══════════════════════════════════════════════════════════
# SkillManager
# ═══════════════════════════════════════════════════════════

class SkillManager:
    """能力包管理器（配置化装载）

    - 维护工具 → 能力包归属（注册时标注）
    - 维护启用状态：默认全部启用；open_project 时从项目配置加载
    - enabled_tool_names() 供 Consumer 过滤（注入/执行）
    """

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._tool_skills: Dict[str, str] = {}          # tool_name -> skill
        self._enabled: Optional[Set[str]] = None        # None = 未初始化（全启用）
        self._config_path: Optional[Path] = None

    # ── 注册（Provider 调用） ──

    def register_tool(self, tool) -> None:
        """记录工具归属（tool.skill 由 loader 标注）"""
        with self._lock:
            self._tool_skills[tool.name] = tool.skill or "core"

    # ── 配置加载 / 持久化 ──

    def reload_from_project(self, project_path: Path) -> None:
        """从项目配置加载启用状态（open_project 时调用）

        {project}/.novelai/agent/skills.json → {"skills": {"core": true, "web": false}}
        配置缺失/损坏 → 全部默认启用。
        """
        try:
            from app.services.summary.storage_config import StorageConfig
            config_path = (
                StorageConfig.get_project_storage_dir(Path(project_path))
                / "agent" / "skills.json"
            )
            with self._lock:
                self._config_path = config_path
                self._enabled = self._load_enabled(config_path)
        except Exception as e:
            logger.warning(f"Skill 配置加载失败（保持默认全启用）: {e}")
            with self._lock:
                self._enabled = None

    def _load_enabled(self, config_path: Path) -> Set[str]:
        """读取配置文件 → 启用集合（默认全启用）"""
        if not config_path.exists():
            return None
        try:
            data = json.loads(config_path.read_text(encoding="utf-8"))
            raw = data.get("skills", {})
            enabled = set()
            for name, skill in SKILLS.items():
                if raw.get(name, skill.default_enabled):
                    enabled.add(name)
            return enabled
        except Exception as e:
            logger.warning(f"Skill 配置文件解析失败（默认全启用）: {e}")
            return None

    def set_skill_enabled(self, skill: str, enabled: bool) -> bool:
        """切换能力包启用状态并持久化到项目配置

        Args:
            skill: 能力包名（不存在返回 False）
            enabled: 是否启用

        Returns:
            是否成功
        """
        if skill not in SKILLS:
            return False
        with self._lock:
            if self._enabled is None:
                self._enabled = {
                    name for name, s in SKILLS.items() if s.default_enabled
                }
            if enabled:
                self._enabled.add(skill)
            else:
                self._enabled.discard(skill)
            if not self._persist_enabled(self._config_path, self._enabled):
                return False
        logger.info(f"🧩 能力包 {skill} 已{'启用' if enabled else '禁用'}")
        return True

    def _persist_enabled(self, config_path: Optional[Path], enabled: Set[str]) -> bool:
        """持久化启用状态（无项目打开时仅内存生效，返回 True）"""
        if config_path is None:
            return True
        try:
            config_path.parent.mkdir(parents=True, exist_ok=True)
            config_path.write_text(
                json.dumps(
                    {"skills": {name: (name in enabled) for name in SKILLS}},
                    ensure_ascii=False,
                    indent=2,
                ),
                encoding="utf-8",
            )
            return True
        except Exception as e:
            logger.error(f"Skill 配置持久化失败: {e}")
            return False

    # ── 查询（Consumer 调用） ──

    def enabled_tool_names(self) -> Set[str]:
        """当前启用的工具名集合（未初始化/无配置 = 全启用）"""
        with self._lock:
            if self._enabled is None:
                return set(self._tool_skills.keys())
            return {
                name for name, skill in self._tool_skills.items()
                if skill in self._enabled
            }

    def is_tool_enabled(self, tool_name: str) -> bool:
        """工具是否可用（所属能力包启用）"""
        with self._lock:
            if self._enabled is None:
                return True
            skill = self._tool_skills.get(tool_name, "core")
            return skill in self._enabled

    def tool_skill(self, tool_name: str) -> str:
        """工具所属能力包"""
        with self._lock:
            return self._tool_skills.get(tool_name, "core")

    def list_skills(self) -> list:
        """列出全部能力包与启用状态（供管理 API）"""
        with self._lock:
            enabled = self._enabled
        default = {name: s.default_enabled for name, s in SKILLS.items()}
        return [
            {
                "name": name,
                "description": skill.description,
                "default_enabled": skill.default_enabled,
                "enabled": (name in enabled) if enabled is not None else default[name],
                "tool_count": sum(
                    1 for s in self._tool_skills.values() if s == name
                ),
            }
            for name, skill in SKILLS.items()
        ]


# ═══════════════════════════════════════════════════════════
# 全局单例
# ═══════════════════════════════════════════════════════════

_manager: Optional[SkillManager] = None
_manager_lock = threading.Lock()


def get_skill_manager() -> SkillManager:
    """获取全局 SkillManager 单例"""
    global _manager
    if _manager is None:
        with _manager_lock:
            if _manager is None:
                _manager = SkillManager()
    return _manager


def reset_skill_manager() -> None:
    """重置管理器（测试用）"""
    global _manager
    with _manager_lock:
        _manager = None
