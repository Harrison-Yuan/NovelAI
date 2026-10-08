"""
Ln递归聚合构建器（对账驱动）

输入是 `ln_coverage.py` 的对账口径（§6.5 T2，律一落地）："构建"从此=「对账」：
`plan_ln_layers` 算出树该长什么样 → `reconcile` 找出与盘上的差集 →
只重算缺失/陈旧的单元（每单元一次 LLM），指纹相符的复用盘上文件，
期望之外的旧文件（含中间 MD）作为孤儿删掉。

因此这些旧行为不再存在（它们是被钉住的欠账 F3/F4，见 §6.5）：
· 内容没变也把整棵树重打一遍 LLM —— 现在稳态重跑是零调用；
· 删章后旧区间命名的单元永远留在盘上 —— 现在孤儿在一次对账里清掉；
· 同一个 `L2_00001-00010` 先后装着两批不同的章 —— 身份改由成员集合派生。

分批按**传入顺序**——构建器不排序（既有语义，基线测试钉着）；
把章节按叙事顺序传对，是 T3 调度器的责任。

输出 JSON 结构与 L1 一致（graph_data 为 nodes/edges，消费方统一解析）。
"""

import asyncio
import json
from datetime import datetime
from pathlib import Path
from typing import Dict, List

from app.core.logging_config import get_logger
from app.services.summary.info_compressor import InfoCompressor
from app.services.summary.ln_coverage import (
    LN_BATCH_SIZE,
    UnitSpec,
    plan_ln_layers,
    reconcile,
)

logger = get_logger(__name__)


# 统一Ln结构的Prompt模板
LN_EXTRACTION_PROMPT = '''你是专业的小说分析专家。请根据以下{source_layer}数据，提取并聚合成一个{target_layer}单元。

# 输入数据
{compressed_md}

# 输出要求
请以JSON格式输出，结构如下（严格遵守）：

```json
{{
  "summary": {{
    "plot_flow": "这{unit_count}个{source_layer}的整体剧情脉络描述",
    "core_conflict": "核心冲突",
    "turning_point": "关键转折点",
    "themes": ["主题1", "主题2"]
  }},
  "events": [
    {{
      "summary": "重要事件描述",
      "type": "事件类型",
      "importance": 8,
      "participants": ["人物1", "人物2"]
    }}
  ],
  "entities": [
    {{
      "name": "人物/组织/物品名",
      "type": "Person/Organization/Location/Item",
      "description": "实体描述（身份、作用、特点等）",
      "importance": 7
    }}
  ],
  "conflicts": [
    {{
      "description": "冲突描述",
      "type": "内心/外部/社会",
      "status": "进行中/已解决",
      "participants": ["人物1"]
    }}
  ],
  "open_loops": [
    {{
      "desc": "伏笔描述",
      "status": "Active/Resolved"
    }}
  ],
  "relationships": [
    {{
      "source": "人物A",
      "target": "人物B",
      "relation_type": "关系类型"
    }}
  ],
  "concepts": [
    {{
      "name": "概念名称",
      "category": "修炼体系/世界观/其他",
      "description": "概念说明"
    }}
  ],
  "state_changes": [
    {{
      "entity": "实体名",
      "attr": "属性",
      "old": "旧值",
      "new": "新值"
    }}
  ]
}}
```

注意：
1. 从{source_layer}数据中筛选最重要的内容（站在{target_layer}层级角度判断）
2. events最多保留10个最重要的
3. entities去重合并，保留核心角色
4. 伏笔只保留跨章节/弧的重要伏笔

请直接输出JSON，不要有额外说明。
'''


class LnRecursiveBuilder:
    """Ln递归聚合构建器（对账驱动，层内并发与旧实现一致）"""

    def __init__(self, project_path: Path, work_id: str = ""):
        self.project_path = Path(project_path)
        self.work_id = work_id
        self.batch_size = LN_BATCH_SIZE

    async def build_all_layers(
        self,
        l1_list: List[Dict],
        progress_callback: callable = None
    ) -> Dict:
        """把 Ln 树对账到"应当的样子"。返回 {"top_layer", "top_unit", "all_layers"}。

        稳态（没有东西变化）下这是一次纯读：零 LLM 调用、零写入。

        失败批的形状（T3，翻案 §6.5 F5）：**不落盘、不计入汇总**。
        缺口留在对账差集里，下一轮自动补；依赖它的上层本轮直接跳过——
        缺了成员还照算的顶层单元，是把"部分失败"伪装成"全书概览"，
        那是另一种静默错误。
        """
        layers_specs = plan_ln_layers(l1_list, self.batch_size)
        rec = reconcile(self.project_path, layers_specs)

        total_specs = sum(len(s) for s in layers_specs)
        skipped = total_specs - len(rec.to_build)
        if skipped:
            logger.info(f"♻️ Ln 对账：{skipped} 个单元指纹相符，直接复用")

        all_layers: Dict[str, List[Dict]] = {"L1": l1_list}
        built_counter = [0]
        # 本轮拿不到产物的单元 id（失败或失败被跳过），逐层向上传播
        missing_members: set = set()

        # 上一层的完整单元字典（供下一层做输入）。L1 按自己的身份键索引。
        prev_map: Dict[str, Dict] = {}
        for unit in l1_list:
            uid = unit.get("unit_id") or (unit.get("metadata") or {}).get("chapter_id")
            if uid:
                prev_map[str(uid)] = unit
        source_layer_name = "L1"

        for layer_specs in layers_specs:
            layer_name = layer_specs[0].layer
            to_build_ids = {s.unit_id for s in rec.to_build}
            built: Dict[str, Dict] = {}
            unavailable: set = set()

            # 先剔除成员不全的（阻塞检查排在最前：指纹变不变都一样——
            # 缺了成员的输入算出来的单元，是把"部分失败"伪装成"完整概览"）；
            # 再看复用；坏文件按陈旧处理（复用判定只认指纹字段，这里兜底）
            reusable: Dict[str, Dict] = {}
            for spec in layer_specs:
                if any(m in missing_members for m in spec.members):
                    unavailable.add(spec.unit_id)
                    continue
                if spec.unit_id in to_build_ids:
                    continue
                disk_unit = self._load_unit(spec)
                if disk_unit is not None:
                    reusable[spec.unit_id] = disk_unit
                else:
                    unavailable.add(spec.unit_id)

            pending = [
                s for s in layer_specs
                if s.unit_id not in reusable and s.unit_id not in unavailable
            ]
            if pending:
                results = await asyncio.gather(
                    *[
                        self._build_one(spec, prev_map, source_layer_name,
                                       built_counter, total_specs, progress_callback)
                        for spec in pending
                    ],
                    return_exceptions=True,
                )
                for spec, result in zip(pending, results):
                    if isinstance(result, BaseException):
                        # _build_one 自己吞掉提取异常返回 None；走到这里的是
                        # 落盘一类的环境故障——同样按"本轮无产物"处理，不留假文件
                        logger.error(f"❌ {spec.unit_id} 构建故障: {result}")
                        unavailable.add(spec.unit_id)
                    elif result is not None:
                        built[spec.unit_id] = result
                    else:
                        unavailable.add(spec.unit_id)

            units_in_order = []
            next_map: Dict[str, Dict] = {}
            for spec in layer_specs:
                unit = reusable.get(spec.unit_id) or built.get(spec.unit_id)
                if unit is None:
                    continue
                units_in_order.append(unit)
                next_map[spec.unit_id] = unit

            if units_in_order:
                all_layers[layer_name] = units_in_order
            missing_members = unavailable
            prev_map = next_map
            source_layer_name = layer_name

        self._remove_orphans(rec.orphans)
        self._write_layers_summary(all_layers)

        top_layer = "L1"
        for layer_name in all_layers:
            if layer_name != "L1" and int(layer_name[1:]) > int(top_layer[1:]):
                top_layer = layer_name
        top_units = all_layers.get(top_layer, [])
        top_unit = top_units[0] if top_units else {}

        logger.info(
            f"✅ Ln 对账完成: 顶层 {top_layer}，本次重算 {len(rec.to_build)} 个单元"
            + (f"，{len(missing_members)} 个本轮无产物（下轮对账自动补）" if missing_members else "")
        )
        return {"top_layer": top_layer, "top_unit": top_unit, "all_layers": all_layers}

    # ==================== 单单元的生命周期 ====================

    async def _build_one(
        self,
        spec: UnitSpec,
        prev_map: Dict[str, Dict],
        source_layer: str,
        built_counter: List[int],
        total: int,
        progress_callback: callable = None,
    ) -> Dict | None:
        """提取一个单元并立刻落盘（每单元一个保存点：中断后下一轮从盘上复用）。

        失败**不落盘**（T3 翻案 F5）：返回 None，缺口留在下一轮对账的差集里自动补。
        以前失败会写成 `error: true` 的"空单元"计入汇总——读端与统计都区分不了，
        而且它还占着单元 id，让下一轮看起来"有文件了"。
        """
        source_units = [prev_map[m] for m in spec.members if m in prev_map]
        try:
            unit = await self._extract_single_unit(source_units, source_layer, spec)
        except Exception as e:
            logger.error(f"❌ {spec.unit_id} 提取失败（本轮不落盘，下轮对账自动补）: {e}")
            return None
        self._stamp_provenance(unit, spec)
        self._save_unit(spec, unit)
        built_counter[0] += 1
        if progress_callback:
            progress_callback(f"完成{spec.unit_id}", built_counter[0], total)
        return unit

    def _unit_file(self, spec: UnitSpec) -> Path:
        return (
            self._ln_index_dir() / spec.layer / f"{spec.unit_id}.json"
        )

    def _ln_index_dir(self) -> Path:
        from app.services.summary.storage_config import StorageConfig
        return StorageConfig.get_ln_index_dir(self.project_path)

    def _load_unit(self, spec: UnitSpec) -> Dict | None:
        path = self._unit_file(spec)
        if not path.exists():
            return None
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except (json.JSONDecodeError, OSError) as e:
            logger.warning(f"⚠️ Ln 单元不可读，按陈旧重算: {path.name}: {e}")
            return None
        return data if isinstance(data, dict) else None

    def _save_unit(self, spec: UnitSpec, unit: Dict) -> None:
        path = self._unit_file(spec)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            json.dumps(unit, ensure_ascii=False, indent=2, default=str),
            encoding="utf-8",
        )

    def _stamp_provenance(self, unit: Dict, spec: UnitSpec) -> None:
        """把"这个单元是谁、由谁算出"盖进元数据。

        只有成功产物会走到这里（失败批不落盘，见 _build_one）——`source_fingerprint`
        因此永远意味着"这份内容由这批上游算出"，不存在"失败也盖指纹"的形状。
        """
        meta = unit.setdefault("metadata", {})
        meta["unit_id"] = spec.unit_id
        meta["layer"] = spec.layer
        meta["members"] = list(spec.members)
        meta["source_count"] = len(spec.members)
        meta["first_chapter"] = spec.first_chapter
        meta["last_chapter"] = spec.last_chapter
        meta["source_fingerprint"] = spec.fingerprint

    def _remove_orphans(self, orphans: List[Path]) -> None:
        for path in orphans:
            try:
                path.unlink()
            except OSError as e:
                logger.warning(f"⚠️ 孤儿文件删除失败（下轮对账会再试）: {path}: {e}")

    def _write_layers_summary(self, all_layers: Dict[str, List[Dict]]) -> None:
        """层级汇总从**最终盘上态**重生成：它也只许是投影，不许记事"""
        try:
            ln_dir = self._ln_index_dir()
            ln_dir.mkdir(parents=True, exist_ok=True)
            summary = {
                "layers": list(all_layers.keys()),
                "counts": {k: len(v) for k, v in all_layers.items()},
                "top_layer": max(
                    all_layers.keys(),
                    key=lambda x: int(x[1:]) if x[1:].isdigit() else 0,
                ),
                "generated_at": datetime.now().isoformat(),
            }
            (ln_dir / "layers_summary.json").write_text(
                json.dumps(summary, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        except Exception as e:
            logger.warning(f"⚠️ 保存层级汇总失败（不影响主流程）: {e}")

    # ==================== LLM 提取 ====================

    async def _extract_single_unit(
        self,
        source_units: List[Dict],
        source_layer: str,
        spec: UnitSpec,
    ) -> Dict:
        """提取单个目标单元"""

        # 1. 压缩为MD
        compressed_md = InfoCompressor.compress_ln_list_to_md(
            ln_list=source_units,
            source_layer=source_layer,
            target_layer=spec.layer,
            target_unit_id=spec.unit_id
        )

        # 1.1 保存中间过程的 MD 数据到作品目录
        self._save_intermediate_md(
            md_content=compressed_md,
            source_layer=source_layer,
            target_layer=spec.layer,
            unit_id=spec.unit_id
        )

        # 2. 构建prompt
        prompt = LN_EXTRACTION_PROMPT.format(
            source_layer=source_layer,
            target_layer=spec.layer,
            unit_count=len(source_units),
            compressed_md=compressed_md
        )

        # 3. 调用LLM（统一走 llm.factory 通道，与 L1 提取同源）
        # 🔥 JSON 提取必须关思考模式：V4 默认 thinking=enabled，reasoning 会
        # 占满输出预算导致 content 为空（官方文档：JSON+思考=空白直到 token 上限）。
        from app.llm.factory import get_llm_provider

        resp = await get_llm_provider().chat(
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,
            max_tokens=8192,
            thinking={"type": "disabled"},
            response_format={"type": "json_object"},
        )
        response = resp.content or ""

        # 4. 解析JSON。解析不出东西 = 这批失败（T3）：空摘要带着指纹落盘，
        #    对账会把它当"新鲜的好产物"，比失败更糟。
        extracted_data = self._parse_json_response(response)
        if not extracted_data:
            raise RuntimeError(f"{spec.unit_id}: LLM 返回无法解析的 JSON，按批次失败处理")

        # 5. 构建统一结构（元数据的身份/指纹字段由调用方统一盖章）
        return self._build_unified_structure(extracted_data, spec)

    def _build_unified_structure(self, extracted_data: Dict, spec: UnitSpec) -> Dict:
        """构建统一的Ln结构（与L1一致：graph_data 为 nodes/edges 图结构）"""

        # 用 ESMGraphBuilder 生成图结构（与 L1 原子单元完全同构，消费方统一从 nodes/edges 解析）
        from app.services.summary.esm_graph_builder import ESMGraphBuilder

        events = extracted_data.get("events", [])
        for i, ev in enumerate(events):
            if not ev.get("id"):
                ev["id"] = f"{spec.unit_id}_evt_{i + 1:04d}"
        relations = [
            {
                "source": rel.get("source", ""),
                "target": rel.get("target", ""),
                "type": rel.get("relation_type", rel.get("type", "")),
                "sentiment": rel.get("sentiment", 0.0),
                "event_id": rel.get("event_id", ""),
            }
            for rel in extracted_data.get("relationships", [])
            if rel.get("source") and rel.get("target")
        ]
        graph_data = ESMGraphBuilder.build_graph({
            "events": events,
            "entities": extracted_data.get("entities", []),
            "relations": relations,
        })

        return {
            "unit_id": spec.unit_id,
            "layer": spec.layer,
            "metadata": {
                "extracted_at": datetime.now().isoformat(),
            },
            "tree_data": {
                "summary": extracted_data.get("summary", {}),
                "conflicts": extracted_data.get("conflicts", []),
                "open_loops": extracted_data.get("open_loops", []),
                "concepts": extracted_data.get("concepts", []),
                "state_changes": extracted_data.get("state_changes", []),
            },
            "graph_data": graph_data,
        }

    def _parse_json_response(self, response: str) -> Dict:
        """解析LLM JSON响应"""
        try:
            # 提取JSON块
            if "```json" in response:
                start = response.find("```json") + 7
                end = response.find("```", start)
                response = response[start:end].strip()
            elif "```" in response:
                start = response.find("```") + 3
                end = response.find("```", start)
                response = response[start:end].strip()

            return json.loads(response)
        except json.JSONDecodeError as e:
            logger.error(f"JSON解析失败: {e}")
            return {}

    def _save_intermediate_md(
        self,
        md_content: str,
        source_layer: str,
        target_layer: str,
        unit_id: str
    ) -> None:
        """保存 Ln 聚合中间过程的 MD 数据到作品目录"""
        try:
            from app.services.summary.storage_config import StorageConfig

            # 获取中间过程 MD 存储目录
            intermediate_dir = StorageConfig.get_ln_intermediate_dir(self.project_path)

            # 创建层级子目录（如 L1_to_L2）
            layer_dir = intermediate_dir / f"{source_layer}_to_{target_layer}"
            layer_dir.mkdir(parents=True, exist_ok=True)

            # 保存 MD 文件
            md_file = layer_dir / f"{unit_id}.md"
            md_file.write_text(md_content, encoding="utf-8")

            logger.debug(f"📝 已保存中间过程 MD: {md_file}")

        except Exception as e:
            # 保存失败不影响主流程
            logger.warning(f"⚠️ 保存中间 MD 失败（不影响主流程）: {e}")
