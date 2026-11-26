"""Ln 树的对账口径（唯一真源）—— §6.5 施工分解 T2，律一在 Ln 层的落地。

与 `l1_coverage.py` 同构：**判定是纯函数，盘只用来对账，不用来修**。
执行重算与写盘的是 `LnRecursiveBuilder`；这里只回答三个问题——
树该长什么样（`plan_ln_layers`）、盘上差在哪（`reconcile`）、谁是无主文件（orphans）。

三条规矩各是 T1 钉住的一条欠账的反面（§6.5 F3/F4/F6）：

· **单元身份 = 成员集合派生**（`L{n}_{sha1(排序成员id)[:8]}`），章号区间降级为展示字段。
  旧的区间命名（`L2_00001-00010`）是"同名不同物"：10 章与删掉第 5 章后的 9 章
  首末章号相同，同一个 id 装过两批不同的章而盘上毫无痕迹。
· **每个单元记 `source_fingerprint`**（递归的上游内容指纹），指纹不匹配即陈旧——
  重建只重算差集，不再整树重打 LLM。
· **期望集 − 盘上集 = 孤儿，删**（单元 JSON 与中间 MD 一起对账）。

分批沿用"构建器不排序"的既有事实：按传入顺序切批。把章节按叙事顺序传对，
是调用方（T3 的调度器）的责任——这条在基线测试里钉着。
"""

import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional, Set, Tuple

from app.services.chapter.chapter_identity import parse_id
from app.services.summary.storage_config import StorageConfig

# 10:1 聚合 —— 唯一声明处（规划器与构建器都从这里取，别再抄第二份）
LN_BATCH_SIZE = 10

_LAYER_DIR_RE = re.compile(r"^L\d+$")


@dataclass(frozen=True)
class UnitSpec:
    """一个 Ln 单元"应该是什么"：身份、成员、上游指纹、展示区间"""
    layer: str
    unit_id: str
    members: Tuple[str, ...]          # 成员 unit_id，叙事顺序
    fingerprint: str                  # sha1(排序后的 (成员id, 成员指纹))
    first_chapter: int                # 仅展示；不参与身份
    last_chapter: int


@dataclass
class LnReconcile:
    """对账结果。to_build = 缺失 ∪ 陈旧（扁平、层序保持），其余成员可复用盘上文件"""
    to_build: List[UnitSpec] = field(default_factory=list)
    reusable: Set[str] = field(default_factory=set)      # 盘上指纹相符的 unit_id
    orphans: List[Path] = field(default_factory=list)    # 期望之外的单元 JSON 与中间 MD

    @property
    def needs_rebuild(self) -> bool:
        return bool(self.to_build or self.orphans)


@dataclass(frozen=True)
class TreeCoverage:
    """树这一层的覆盖度（F6 的 Ln 半边）——回答"骨架齐了没有"，与 L1 尺子同一口径"""

    expected: int
    fresh: int

    @property
    def complete(self) -> bool:
        # expected==0：一章以下的书本来就不需要树，"齐"是它的天然状态
        return self.fresh == self.expected


def _digest(payload: str, width: int) -> str:
    return hashlib.sha1(payload.encode("utf-8")).hexdigest()[:width]


def unit_id_for(layer: str, member_ids) -> str:
    """身份由成员集合派生：与顺序无关；成员集变一点，身份就换一个"""
    return f"{layer}_{_digest('|'.join(sorted(member_ids)), 8)}"


def _member_seed_from_l1(unit: Dict) -> Optional[Tuple[str, str, int, int]]:
    """L1 dict → (成员id, 指纹, first, last)；解不出身份就返回 None（调用方跳过）

    指纹缺失按空串：语义是"内容不明 ⇒ 一定算陈旧 ⇒ 重算"，
    宁可多算一次，不许拿着可能过期的摘要继续。
    """
    meta = unit.get("metadata") or {}
    uid = unit.get("unit_id") or meta.get("chapter_id") or ""
    if not uid:
        return None
    chapter_no = parse_id(uid) or parse_id(str(meta.get("chapter_id") or ""))
    fingerprint = str(meta.get("text_hash") or "")
    if chapter_no is None:
        return (str(uid), fingerprint, 0, 0)
    return (str(uid), fingerprint, chapter_no, chapter_no)


def plan_ln_layers(
    l1_units: List[Dict], batch_size: int = LN_BATCH_SIZE
) -> List[List[UnitSpec]]:
    """L1 列表（叙事顺序）→ L2 直到顶层的各层规格。0 或 1 章没有上层，返回 []。

    分批按传入顺序（构建器从不排序的既有语义，基线测试钉住）；
    身份与指纹只认成员集合，与切批时的位置无关。
    """
    current: List[Tuple[str, str, int, int]] = []
    for unit in l1_units:
        seed = _member_seed_from_l1(unit)
        if seed is not None:
            current.append(seed)

    layers: List[List[UnitSpec]] = []
    layer_num = 2
    while len(current) > 1:
        layer_name = f"L{layer_num}"
        specs: List[UnitSpec] = []
        for i in range(0, len(current), batch_size):
            batch = current[i:i + batch_size]
            member_ids = [m[0] for m in batch]
            numbers = [v for m in batch for v in (m[2], m[3]) if v]
            fingerprint = _digest(
                "\n".join(f"{mid}:{fp}" for mid, fp in sorted((m[0], m[1]) for m in batch)),
                16,
            )
            specs.append(UnitSpec(
                layer=layer_name,
                unit_id=unit_id_for(layer_name, member_ids),
                members=tuple(member_ids),
                fingerprint=fingerprint,
                first_chapter=min(numbers) if numbers else 0,
                last_chapter=max(numbers) if numbers else 0,
            ))
        layers.append(specs)
        current = [(s.unit_id, s.fingerprint, s.first_chapter, s.last_chapter) for s in specs]
        layer_num += 1

    return layers


def flatten_specs(layers: List[List[UnitSpec]]) -> List[UnitSpec]:
    return [spec for layer in layers for spec in layer]


# ==================== 盘上实况 ====================

def read_disk_fingerprints(project_path: Path) -> Dict[str, str]:
    """{unit_id: source_fingerprint}——只读单元 JSON 的指纹字段，不碰内容。

    只认 `ln_index/L<数字>/` 层目录；读不出指纹（旧格式、error 单元、坏文件）
    一律按空串 ⇒ 与期望比对必不相等 ⇒ 重算。
    """
    ln_dir = StorageConfig.get_ln_index_dir(project_path)
    out: Dict[str, str] = {}
    for layer_dir in ln_dir.iterdir() if ln_dir.exists() else []:
        if not layer_dir.is_dir() or not _LAYER_DIR_RE.match(layer_dir.name):
            continue
        for unit_file in layer_dir.glob("*.json"):
            try:
                data = json.loads(unit_file.read_text(encoding="utf-8"))
            except (json.JSONDecodeError, OSError):
                out[unit_file.stem] = ""
                continue
            meta = data.get("metadata") or {} if isinstance(data, dict) else {}
            out[unit_file.stem] = str(meta.get("source_fingerprint") or "")
    return out


def reconcile(project_path: Path, layers: List[List[UnitSpec]]) -> LnReconcile:
    """期望（纯函数算出）对实况（盘上扫出），产出差集。这里不写不删——执行归构建器"""
    disk = read_disk_fingerprints(project_path)
    expected_ids = {spec.unit_id for spec in flatten_specs(layers)}

    result = LnReconcile()
    for spec in flatten_specs(layers):
        if disk.get(spec.unit_id) == spec.fingerprint and spec.unit_id in disk:
            result.reusable.add(spec.unit_id)
        else:
            result.to_build.append(spec)

    # 单元 JSON：盘上有、期望里没有 ⇒ 无主，删
    ln_dir = StorageConfig.get_ln_index_dir(project_path)
    if ln_dir.exists():
        for layer_dir in ln_dir.iterdir():
            if not layer_dir.is_dir() or not _LAYER_DIR_RE.match(layer_dir.name):
                continue
            for unit_file in layer_dir.glob("*.json"):
                if unit_file.stem not in expected_ids:
                    result.orphans.append(unit_file)

    # 中间 MD 与单元同生命周期：身份换了，旧批次的调试文件同样是无主的
    intermediate_dir = StorageConfig.get_ln_intermediate_dir(project_path)
    if intermediate_dir.exists():
        for md_file in intermediate_dir.glob("*/*.md"):
            if md_file.stem not in expected_ids:
                result.orphans.append(md_file)

    return result


def compute_tree_coverage(project_path: Path, l1_units: List[Dict]) -> TreeCoverage:
    """树这一层的覆盖度（F6 的 Ln 半边）：拿盘上的 L1 列表与盘上的树对账。

    与构建器用的是同一把尺子（plan + reconcile）——闸门不许另造一套"齐了没"
    的定义，否则"侧栏显示已建好、续写判定还缺"就是 l1_coverage 文件头批过的
    那 5 套口径的 Ln 重演。
    """
    layers = plan_ln_layers(l1_units)
    rec = reconcile(project_path, layers)
    return TreeCoverage(
        expected=len(flatten_specs(layers)),
        fresh=len(rec.reusable),
    )
