"""Ln 树的只读入口（§6.5 T4 读侧接线）

写侧只有一处（`LnRecursiveBuilder`，只写期望集），读侧也只有这一处：
上下文段从这里取"全书骨架"（顶层单元）与"最近剧情线"（最新的 L2 弧单元）。

层级清单主要信 `layers_summary.json`（它是对账的投影）；目录扫描是兜底——
构建进行到一半时两者可能不一致，读侧要能容忍任何时刻被问。
单元 JSON 读不出（坏文件）就跳过该条：读侧的职责是"有什么给什么"，
缺口由 T5 的闸门负责告知。
"""

import json
from pathlib import Path
from typing import Dict, List, Optional

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class LnIndexStore:
    def __init__(self, project_path: Path):
        self.project_path = Path(project_path)
        self.root = StorageConfig.get_ln_index_dir(self.project_path)

    # ==================== 层级 ====================

    def layers(self) -> List[str]:
        """升序层级名（["L2", "L3"]）。summary 坏了退回目录扫描。"""
        try:
            summary = json.loads(
                (self.root / "layers_summary.json").read_text(encoding="utf-8")
            )
            nums = {
                int(k[1:])
                for k in summary.get("layers", [])
                if isinstance(k, str) and k.startswith("L") and k[1:].isdigit()
            }
            if nums:
                return [f"L{n}" for n in sorted(nums)]
        except (OSError, json.JSONDecodeError):
            pass
        if not self.root.exists():
            return []
        dirs = [
            d.name for d in self.root.iterdir()
            if d.is_dir() and d.name.startswith("L") and d.name[1:].isdigit()
        ]
        return sorted(dirs, key=lambda name: int(name[1:]))

    # ==================== 单元 ====================

    def layer_units(self, layer: str) -> List[Dict]:
        layer_dir = self.root / layer
        if not layer_dir.is_dir():
            return []
        units: List[Dict] = []
        for fp in sorted(layer_dir.glob("*.json")):
            try:
                data = json.loads(fp.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                continue
            if isinstance(data, dict):
                units.append(data)
        return units

    def top_unit(self) -> Optional[Dict]:
        """顶层（全书骨架）。顶层若因构建中断留了多个单元，取覆盖到最后章的那个——
        last_chapter 是不可变编号，"最靠后"与"最新"在这里同义。"""
        layers = self.layers()
        if not layers:
            return None
        units = self.layer_units(layers[-1])
        if not units:
            return None
        return max(units, key=lambda u: (u.get("metadata") or {}).get("last_chapter") or 0)

    def latest_units(self, layer: str = "L2", n: int = 2) -> List[Dict]:
        """某层按 last_chapter 升序的最后 n 个（"最近的弧"）。"""
        units = self.layer_units(layer)
        units.sort(key=lambda u: (u.get("metadata") or {}).get("last_chapter") or 0)
        return units[-n:] if n > 0 else []
