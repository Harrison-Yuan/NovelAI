"""
L1 提取数据存储服务

Agent/L1 提取流程专用存储，与用户的世界圣经（world_bible/）完全隔离。

目录结构：
  .novelai/
  ├── world_bible/          ← 用户维护（WorldBibleStorage 负责）
  │   ├── characters.json
  │   ├── conflicts.json
  │   ├── foreshadowing.json
  │   └── worldbuilding.json
  └── l1_extracted/         ← Agent 维护（本文件负责，绝不写入 world_bible/）
      ├── characters.json
      ├── conflicts.json
      ├── foreshadowing.json
      └── worldbuilding.json

合并层（DataMergeService）负责读取两个目录并按优先级合并：
  用户数据（world_bible） > L1 提取数据（l1_extracted）
"""

from pathlib import Path
import json
from typing import Optional, List, Dict, Any
from datetime import datetime

from pydantic import BaseModel, Field

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


# ==================== L1 提取数据模型 ====================
# 这些模型与 world_bible/models.py 刻意分开，
# 避免混淆"用户数据模型"和"提取数据模型"

class L1Character(BaseModel):
    """L1 提取的角色数据"""
    name: str
    aliases: List[str] = Field(default_factory=list)
    description: str = ""
    age: Optional[int] = None
    gender: Optional[str] = None
    occupation: Optional[str] = None
    first_appearance: Optional[int] = None   # 首次出现章节
    last_appearance: Optional[int] = None    # 最后出现章节
    appeared_chapters: List[int] = Field(default_factory=list)  # 出现过的章节
    confidence: float = 0.8                  # 置信度 0-1
    extracted_at: datetime = Field(default_factory=datetime.now)
    source_chapters: List[str] = Field(default_factory=list)    # 来源章节 ID


class L1Conflict(BaseModel):
    """L1 提取的矛盾数据"""
    name: str
    description: str
    conflict_type: str = "external"          # internal/external/...
    status: str = "ongoing"                  # ongoing/resolved
    involved_characters: List[str] = Field(default_factory=list)
    appeared_chapters: List[int] = Field(default_factory=list)
    confidence: float = 0.8
    extracted_at: datetime = Field(default_factory=datetime.now)
    source_chapters: List[str] = Field(default_factory=list)


class L1Foreshadowing(BaseModel):
    """L1 提取的伏笔数据"""
    title: str
    description: str
    planted_chapter: Optional[int] = None    # 埋下章节
    hint_chapters: List[int] = Field(default_factory=list)   # 提示章节
    resolved_chapter: Optional[int] = None  # 解决章节
    status: str = "active"                   # active/resolved
    confidence: float = 0.8
    extracted_at: datetime = Field(default_factory=datetime.now)
    source_chapters: List[str] = Field(default_factory=list)


class L1WorldbuildingItem(BaseModel):
    """L1 提取的世界设定条目"""
    name: str
    category: str                            # Location/Organization/Concept/PowerSystem
    description: str = ""
    appeared_chapters: List[int] = Field(default_factory=list)
    confidence: float = 0.8
    extracted_at: datetime = Field(default_factory=datetime.now)
    source_chapters: List[str] = Field(default_factory=list)


class L1ExtractedData(BaseModel):
    """L1 提取数据集合（对应一个项目）"""
    version: str = "1.0.0"
    updated_at: datetime = Field(default_factory=datetime.now)
    characters: List[L1Character] = Field(default_factory=list)
    conflicts: List[L1Conflict] = Field(default_factory=list)
    foreshadowing: List[L1Foreshadowing] = Field(default_factory=list)
    worldbuilding: List[L1WorldbuildingItem] = Field(default_factory=list)


# ==================== 存储服务 ====================

class L1ExtractedStorage:
    """
    L1 提取数据存储服务

    只读写 .novelai/l1_extracted/ 目录，
    绝对不会触碰 .novelai/world_bible/ 目录。
    """

    def __init__(self, project_path: Path):
        self.project_path = Path(project_path)
        self.extracted_dir = StorageConfig.get_l1_extracted_dir(project_path)

    # ==================== 完整数据读写 ====================

    def load_all(self) -> L1ExtractedData:
        """加载全部 L1 提取数据"""
        return L1ExtractedData(
            characters=self._load_json("characters", []),
            conflicts=self._load_json("conflicts", []),
            foreshadowing=self._load_json("foreshadowing", []),
            worldbuilding=self._load_json("worldbuilding", []),
        )

    def save_all(self, data: L1ExtractedData):
        """保存全部 L1 提取数据"""
        data.updated_at = datetime.now()
        self._save_json("characters", [c.dict() for c in data.characters])
        self._save_json("conflicts", [c.dict() for c in data.conflicts])
        self._save_json("foreshadowing", [f.dict() for f in data.foreshadowing])
        self._save_json("worldbuilding", [w.dict() for w in data.worldbuilding])

    # ==================== 按模块读写 ====================

    def load_characters(self) -> List[L1Character]:
        return [L1Character(**c) for c in self._load_json("characters", [])]

    def save_characters(self, characters: List[L1Character]):
        self._save_json("characters", [c.dict() for c in characters])
        logger.info(f"保存 L1 角色数据: {len(characters)} 条 → {self.extracted_dir}/characters.json")

    def load_conflicts(self) -> List[L1Conflict]:
        return [L1Conflict(**c) for c in self._load_json("conflicts", [])]

    def save_conflicts(self, conflicts: List[L1Conflict]):
        self._save_json("conflicts", [c.dict() for c in conflicts])
        logger.info(f"保存 L1 矛盾数据: {len(conflicts)} 条 → {self.extracted_dir}/conflicts.json")

    def load_foreshadowing(self) -> List[L1Foreshadowing]:
        return [L1Foreshadowing(**f) for f in self._load_json("foreshadowing", [])]

    def save_foreshadowing(self, foreshadowing: List[L1Foreshadowing]):
        self._save_json("foreshadowing", [f.dict() for f in foreshadowing])
        logger.info(f"保存 L1 伏笔数据: {len(foreshadowing)} 条 → {self.extracted_dir}/foreshadowing.json")

    def load_worldbuilding(self) -> List[L1WorldbuildingItem]:
        return [L1WorldbuildingItem(**w) for w in self._load_json("worldbuilding", [])]

    def save_worldbuilding(self, worldbuilding: List[L1WorldbuildingItem]):
        self._save_json("worldbuilding", [w.dict() for w in worldbuilding])
        logger.info(f"保存 L1 世界设定数据: {len(worldbuilding)} 条 → {self.extracted_dir}/worldbuilding.json")

    # ==================== 追加写入（常用于增量提取）====================

    def upsert_character(self, chapter: L1Character):
        """新增或更新角色（按名称去重）"""
        chars = self.load_characters()
        existing = next((c for c in chars if c.name == chapter.name), None)
        if existing:
            # 合并出现章节
            existing.appeared_chapters = sorted(
                set(existing.appeared_chapters + chapter.appeared_chapters)
            )
            existing.last_appearance = max(
                filter(None, [existing.last_appearance, chapter.last_appearance]),
                default=None
            )
            if chapter.description and not existing.description:
                existing.description = chapter.description
            existing.extracted_at = datetime.now()
        else:
            chars.append(chapter)
        self.save_characters(chars)

    def upsert_conflict(self, conflict: L1Conflict):
        """新增或更新矛盾（按名称去重）"""
        conflicts = self.load_conflicts()
        existing = next((c for c in conflicts if c.name == conflict.name), None)
        if existing:
            existing.appeared_chapters = sorted(
                set(existing.appeared_chapters + conflict.appeared_chapters)
            )
            existing.extracted_at = datetime.now()
        else:
            conflicts.append(conflict)
        self.save_conflicts(conflicts)

    def upsert_foreshadowing(self, foreshadowing: L1Foreshadowing):
        """新增或更新伏笔（按标题去重）"""
        items = self.load_foreshadowing()
        existing = next((f for f in items if f.title == foreshadowing.title), None)
        if existing:
            existing.hint_chapters = sorted(
                set(existing.hint_chapters + foreshadowing.hint_chapters)
            )
            if foreshadowing.resolved_chapter:
                existing.resolved_chapter = foreshadowing.resolved_chapter
                existing.status = "resolved"
            existing.extracted_at = datetime.now()
        else:
            items.append(foreshadowing)
        self.save_foreshadowing(items)

    def upsert_worldbuilding(self, item: L1WorldbuildingItem):
        """新增或更新世界设定（按名称去重）"""
        items = self.load_worldbuilding()
        existing = next((w for w in items if w.name == item.name), None)
        if existing:
            existing.appeared_chapters = sorted(
                set(existing.appeared_chapters + item.appeared_chapters)
            )
            if item.description and not existing.description:
                existing.description = item.description
            existing.extracted_at = datetime.now()
        else:
            items.append(item)
        self.save_worldbuilding(items)

    # ==================== 文风特征 ====================

    def save_style_features(self, features: Dict[str, Any], chapter_order: int):
        """增量保存文风特征（追加到数组中）"""
        styles = self._load_json("style", [])
        styles.append({
            "chapter_order": chapter_order,
            "features": features,
            "extracted_at": datetime.now().isoformat(),
        })
        if len(styles) > 20:
            styles = styles[-20:]
        self._save_json("style", styles)

    # ==================== 内部工具 ====================

    def _load_json(self, name: str, default: Any) -> Any:
        """从 l1_extracted/ 目录读取 JSON 文件"""
        file = self.extracted_dir / f"{name}.json"
        if not file.exists():
            return default
        try:
            with open(file, "r", encoding="utf-8") as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"读取 L1 提取数据失败 [{name}]: {e}")
            return default

    def _save_json(self, name: str, data: Any):
        """写入 l1_extracted/ 目录（绝不写入 world_bible/）"""
        file = self.extracted_dir / f"{name}.json"
        try:
            with open(file, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2, default=str)
        except Exception as e:
            logger.error(f"保存 L1 提取数据失败 [{name}]: {e}")
            raise
