"""
World Bible 存储服务

负责读写 World Bible 数据到文件系统
"""

import json
from pathlib import Path
from datetime import datetime
from typing import Optional

from app.core.logging_config import get_logger
from app.services.world_bible.models import (
    WorldBible,
    WorldBibleMeta,
    World,
    Entities,
    Relations,
    Timeline,
    Outline,
    State,
    Foreshadowing,
    Conflicts,
    Style,
    DataSource,
)
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class WorldBibleStore:
    """
    World Bible 存储服务
    
    存储结构：
    .novelai/
    └── world_bible/
        ├── meta.json
        ├── world.json
        ├── entities.json
        ├── relations.json
        ├── timeline.json
        ├── foreshadowing.json
        ├── conflicts.json
        └── style.json
    """
    
    def __init__(self, project_path: str):
        """
        初始化
        
        Args:
            project_path: 项目根目录路径
        """
        self.project_path = Path(project_path)
        self.world_bible_dir = self._get_world_bible_dir()
        
    def _get_world_bible_dir(self) -> Path:
        """获取 World Bible 目录"""
        storage_dir = StorageConfig.get_project_storage_dir(self.project_path)
        wb_dir = storage_dir / "world_bible"
        wb_dir.mkdir(parents=True, exist_ok=True)
        return wb_dir
    
    # ==================== 读取方法 ====================
    
    def load(self) -> Optional[WorldBible]:
        """加载完整的 World Bible"""
        try:
            meta = self.load_meta()
            if not meta:
                logger.info("World Bible 不存在，返回 None")
                return None
            
            return WorldBible(
                meta=meta,
                world=self.load_world() or World(),
                entities=self.load_entities() or Entities(),
                relations=self.load_relations() or Relations(),
                timeline=self.load_timeline() or Timeline(),
                outline=self.load_outline() or Outline(),
                state=self.load_state() or State(),
                foreshadowing=self.load_foreshadowing() or Foreshadowing(),
                conflicts=self.load_conflicts() or Conflicts(),
                style=self.load_style() or Style(),
            )
        except Exception as e:
            logger.error(f"加载 World Bible 失败: {e}")
            return None
    
    def load_meta(self) -> Optional[WorldBibleMeta]:
        """加载元数据"""
        return self._load_json("meta.json", WorldBibleMeta)
    
    def load_world(self) -> Optional[World]:
        """加载世界设定"""
        return self._load_json("world.json", World)
    
    def load_entities(self) -> Optional[Entities]:
        """加载实体库"""
        return self._load_json("entities.json", Entities)
    
    def load_relations(self) -> Optional[Relations]:
        """加载关系图谱"""
        return self._load_json("relations.json", Relations)
    
    def load_timeline(self) -> Optional[Timeline]:
        """加载时间线"""
        return self._load_json("timeline.json", Timeline)
    
    def load_outline(self) -> Optional[Outline]:
        """加载大纲"""
        return self._load_json("outline.json", Outline)
    
    def load_state(self) -> Optional[State]:
        """加载当前状态"""
        return self._load_json("state.json", State)
    
    def load_foreshadowing(self) -> Optional[Foreshadowing]:
        """加载伏笔追踪"""
        return self._load_json("foreshadowing.json", Foreshadowing)
    
    def load_conflicts(self) -> Optional[Conflicts]:
        """加载冲突追踪"""
        return self._load_json("conflicts.json", Conflicts)
    
    def load_style(self) -> Optional[Style]:
        """加载文风配置"""
        return self._load_json("style.json", Style)
    
    def _load_json(self, filename: str, model_class):
        """加载单个 JSON 文件"""
        file_path = self.world_bible_dir / filename
        if not file_path.exists():
            return None
        
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            return model_class(**data)
        except Exception as e:
            logger.warning(f"加载 {filename} 失败: {e}")
            return None
    
    # ==================== 写入方法 ====================
    
    def save(self, world_bible: WorldBible) -> bool:
        """保存完整的 World Bible"""
        try:
            # 更新时间戳
            world_bible.meta.updated_at = datetime.now()
            
            self.save_meta(world_bible.meta)
            self.save_world(world_bible.world)
            self.save_entities(world_bible.entities)
            self.save_relations(world_bible.relations)
            self.save_timeline(world_bible.timeline)
            self.save_outline(world_bible.outline)
            self.save_state(world_bible.state)
            self.save_foreshadowing(world_bible.foreshadowing)
            self.save_conflicts(world_bible.conflicts)
            self.save_style(world_bible.style)
            
            logger.info(f"✅ World Bible 保存成功: {self.world_bible_dir}")
            return True
        except Exception as e:
            logger.error(f"保存 World Bible 失败: {e}")
            return False
    
    def _trigger_vector_sync(self, sync_type: str) -> None:
        """异步触发向量同步（不阻塞保存）
        
        Args:
            sync_type: 同步类型，可选值：
                - entities, concepts, relations, foreshadowing, conflicts
                - timeline (同步 arcs, sections, events)
                - outline (同步 volumes, chapters)
        """
        import asyncio
        from pathlib import Path
        
        try:
            from app.services.world_bible.vectorizer import WorldBibleVectorizer
            
            vectorizer = WorldBibleVectorizer(Path(self.project_path))
            
            # 定义同步任务
            async def do_sync():
                try:
                    if sync_type == "entities":
                        await vectorizer.sync_entities()
                    elif sync_type == "concepts":
                        await vectorizer.sync_concepts()
                    elif sync_type == "relations":
                        await vectorizer.sync_relations()
                    elif sync_type == "foreshadowing":
                        await vectorizer.sync_foreshadowing()
                    elif sync_type == "conflicts":
                        await vectorizer.sync_conflicts()
                    elif sync_type == "timeline":
                        # 同步所有时间线相关数据
                        await vectorizer.sync_arcs()
                        await vectorizer.sync_sections()
                        await vectorizer.sync_timeline_events()
                    elif sync_type == "outline":
                        # 同步所有大纲相关数据
                        await vectorizer.sync_volumes()
                        await vectorizer.sync_chapter_outlines()
                except Exception as e:
                    logger.warning(f"⚠️ 向量同步失败 ({sync_type}): {e}")
            
            # 尝试在现有事件循环中运行
            try:
                loop = asyncio.get_event_loop()
                if loop.is_running():
                    asyncio.create_task(do_sync())
                else:
                    loop.run_until_complete(do_sync())
            except RuntimeError:
                # 没有事件循环，创建新的
                asyncio.run(do_sync())
                
        except Exception as e:
            logger.warning(f"⚠️ 触发向量同步失败: {e}")
    
    def save_meta(self, meta: WorldBibleMeta) -> bool:
        """保存元数据"""
        return self._save_json("meta.json", meta)
    
    def save_world(self, world: World, auto_sync: bool = False) -> bool:
        """保存世界设定
        
        Args:
            world: 世界设定数据
            auto_sync: 是否自动同步到向量索引
        """
        result = self._save_json("world.json", world)
        if result and auto_sync:
            self._trigger_vector_sync("concepts")
        return result
    
    def save_entities(self, entities: Entities, auto_sync: bool = False) -> bool:
        """保存实体库
        
        Args:
            entities: 实体数据
            auto_sync: 是否自动同步到向量索引
        """
        result = self._save_json("entities.json", entities)
        if result and auto_sync:
            self._trigger_vector_sync("entities")
        return result
    
    def save_relations(self, relations: Relations, auto_sync: bool = False) -> bool:
        """保存关系图谱
        
        Args:
            relations: 关系数据
            auto_sync: 是否自动同步到向量索引
        """
        result = self._save_json("relations.json", relations)
        if result and auto_sync:
            self._trigger_vector_sync("relations")
        return result
    
    def save_timeline(self, timeline: Timeline, auto_sync: bool = False) -> bool:
        """保存时间线
        
        Args:
            timeline: 时间线数据
            auto_sync: 是否自动同步到向量索引（包括 arcs, sections, events）
        """
        result = self._save_json("timeline.json", timeline)
        if result and auto_sync:
            self._trigger_vector_sync("timeline")
        return result
    
    def save_outline(self, outline: Outline, auto_sync: bool = False) -> bool:
        """保存大纲
        
        Args:
            outline: 大纲数据
            auto_sync: 是否自动同步到向量索引（包括 volumes, chapters）
        """
        result = self._save_json("outline.json", outline)
        if result and auto_sync:
            self._trigger_vector_sync("outline")
        return result
    
    def save_state(self, state: State) -> bool:
        """保存当前状态（不需要向量化）"""
        return self._save_json("state.json", state)
    
    def save_foreshadowing(self, foreshadowing: Foreshadowing, auto_sync: bool = False) -> bool:
        """保存伏笔追踪
        
        Args:
            foreshadowing: 伏笔数据
            auto_sync: 是否自动同步到向量索引
        """
        result = self._save_json("foreshadowing.json", foreshadowing)
        if result and auto_sync:
            self._trigger_vector_sync("foreshadowing")
        return result
    
    def save_conflicts(self, conflicts: Conflicts, auto_sync: bool = False) -> bool:
        """保存冲突追踪
        
        Args:
            conflicts: 冲突数据
            auto_sync: 是否自动同步到向量索引
        """
        result = self._save_json("conflicts.json", conflicts)
        if result and auto_sync:
            self._trigger_vector_sync("conflicts")
        return result
    
    def save_style(self, style: Style) -> bool:
        """保存文风配置"""
        return self._save_json("style.json", style)
    
    def _save_json(self, filename: str, model) -> bool:
        """保存单个 JSON 文件"""
        file_path = self.world_bible_dir / filename
        
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                json.dump(model.model_dump(mode='json'), f, ensure_ascii=False, indent=2, default=str)
            return True
        except Exception as e:
            logger.warning(f"保存 {filename} 失败: {e}")
            return False
    
    # ==================== 工具方法 ====================
    
    def exists(self) -> bool:
        """检查 World Bible 是否存在"""
        return (self.world_bible_dir / "meta.json").exists()
    
    def create_empty(self, project_id: str, source: DataSource = DataSource.EXTRACTION) -> WorldBible:
        """创建并保存空的 World Bible"""
        world_bible = WorldBible.create_empty(project_id, source)
        self.save(world_bible)
        logger.info(f"✅ 创建空 World Bible: project_id={project_id}")
        return world_bible
    
    def get_summary(self) -> dict:
        """获取 World Bible 摘要信息"""
        meta = self.load_meta()
        if not meta:
            return {"exists": False}
        
        entities = self.load_entities()
        relations = self.load_relations()
        timeline = self.load_timeline()
        foreshadowing = self.load_foreshadowing()
        conflicts = self.load_conflicts()
        
        return {
            "exists": True,
            "project_id": meta.project_id,
            "source": meta.source.value,
            "latest_chapter": meta.latest_chapter,
            "updated_at": meta.updated_at.isoformat() if meta.updated_at else None,
            "stats": {
                "entities": len(entities.items) if entities else 0,
                "relations": len(relations.edges) if relations else 0,
                "arcs": len(timeline.arcs) if timeline else 0,
                "events": len(timeline.events) if timeline else 0,
                "foreshadowing": len(foreshadowing.items) if foreshadowing else 0,
                "conflicts": len(conflicts.items) if conflicts else 0,
            }
        }
