"""
World Bible 同步服务（精简版）

重构后，只有 style.json 仍由 WB 持有。
其余派生数据（entities / relations / timeline / foreshadowing / conflicts）
均已废弃，由 NovelContextService 直读 L1/Ln 获取。

保留的唯一职责：收集文风样本 → 写入 style.json
"""

from typing import List, Dict
from collections import Counter

from app.core.logging_config import get_logger
from app.services.world_bible.models import StyleFeatures, Style
from app.services.world_bible.world_bible_store import WorldBibleStore

logger = get_logger(__name__)


class WorldBibleSyncService:
    """World Bible 同步服务（只保留 style 同步）"""

    def __init__(self, project_path: str):
        self.store = WorldBibleStore(project_path)
        self._style_samples: List[Dict] = []

    # ==================== 唯一保留：文风同步 ====================

    def sync_style_only(self, l1_data: Dict, chapter_num: int) -> bool:
        """
        仅同步文风特征到 WB style.json

        其余派生数据通过 NovelContextService 直读 L1/Ln 获取，不再写入 WB。

        Args:
            l1_data: 包含 style_features 字段的 L1 数据
            chapter_num: 章节号（仅用于日志）
        """
        try:
            self._collect_style(l1_data.get("style_features", {}))
            logger.debug(f"✅ WB style 样本收集: 第{chapter_num}章")
            return True
        except Exception as e:
            logger.warning(f"⚠️ WB style 同步失败: {e}")
            return False

    def _collect_style(self, style_data: Dict):
        """收集文风样本（用于统计众数）"""
        if style_data:
            self._style_samples.append(style_data)

    def finalize_style(self) -> bool:
        """完成文风统计（在所有 L1 处理完后调用），统计众数并写入 style.json"""
        if not self._style_samples:
            return True

        try:
            pov_counter = Counter(s.get("pov", "第三人称") for s in self._style_samples)
            perspective_counter = Counter(s.get("perspective", "限知视角") for s in self._style_samples)
            tone_counter = Counter(s.get("tone", "热血") for s in self._style_samples)
            pace_counter = Counter(s.get("pace", "中节奏") for s in self._style_samples)

            all_focus = []
            for s in self._style_samples:
                all_focus.extend(s.get("focus", []))
            focus_counter = Counter(all_focus)
            top_focus = [f for f, _ in focus_counter.most_common(5)]

            style = Style(
                features=StyleFeatures(
                    pov=pov_counter.most_common(1)[0][0] if pov_counter else "第三人称",
                    perspective=perspective_counter.most_common(1)[0][0] if perspective_counter else "限知视角",
                    focus=top_focus,
                    tone=tone_counter.most_common(1)[0][0] if tone_counter else "热血",
                    pace=pace_counter.most_common(1)[0][0] if pace_counter else "中节奏",
                ),
                samples=len(self._style_samples),
            )

            self.store.save_style(style)
            logger.info(f"✅ 文风统计完成: {len(self._style_samples)} 个样本")
            return True

        except Exception as e:
            logger.error(f"❌ 文风统计失败: {e}")
            return False
