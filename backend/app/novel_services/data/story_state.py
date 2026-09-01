"""故事状态账本（Story State）— 长篇一致性引擎核心

单一事实源：<project>/.novelai/state/story_state.json
记录作品推进过程中的实体状态（角色/地点/物品/势力）、关键事件时间线与伏笔埋设/回收。
Agent 每完成一章写入后自动记账，创作新内容前读取账本，保证前后不矛盾。

Schema（schema_version=1）:
{
  "schema_version": 1,
  "updated_at": "ISO8601 UTC",
  "last_chapter": "chapters/chapter_01440.md",
  "characters":  [{"name", "aliases", "current_status", "last_seen_chapter"}],
  "locations":   [{"name", "status", "last_seen_chapter"}],
  "items":       [{"name", "status", "last_seen_chapter"}],
  "organizations":[{"name", "status", "last_seen_chapter"}],
  "timeline":    [{"chapter", "summary", "entities"}],
  "foreshadowing":[{"id", "description", "status": "planted|open|resolved",
                     "planted_chapter", "resolved_chapter"}],
  "notes": ""
}
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, List, Optional

from app.core.logging_config import get_logger
from app.core.timezone import isoformat

logger = get_logger(__name__)

# 账本文件位置（作品项目内）
STORY_STATE_REL_PATH = Path(".novelai") / "state" / "story_state.json"

# 参与一致性追踪的实体类型（与 update_story_state 工具参数对齐）
ENTITY_KEYS = ["characters", "locations", "items", "organizations"]

# 伏笔状态
_FS_PLANTED = "planted"
_FS_OPEN = "open"
_FS_RESOLVED = "resolved"
_FS_STATES = {_FS_PLANTED, _FS_OPEN, _FS_RESOLVED}


# ═══════════════════════════════════════════════════════════
# 存取
# ═══════════════════════════════════════════════════════════

def story_state_path(project_path: Path) -> Path:
    """账本文件绝对路径"""
    return project_path / STORY_STATE_REL_PATH


def empty_state() -> Dict[str, Any]:
    """空账本"""
    return {
        "schema_version": 1,
        "updated_at": "",
        "last_chapter": "",
        "characters": [],
        "locations": [],
        "items": [],
        "organizations": [],
        "timeline": [],
        "foreshadowing": [],
        "notes": "",
    }


def load_state(project_path: Path) -> Dict[str, Any]:
    """读取账本；不存在或损坏时返回空账本（不抛错）"""
    path = story_state_path(project_path)
    if not path.exists():
        return empty_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and data.get("schema_version"):
            return data
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"⚠️ 账本解析失败，使用空账本: {path} ({e})")
    return empty_state()


def save_state(project_path: Path, state: Dict[str, Any]) -> None:
    """写回账本（原子写：临时文件 + os.replace）"""
    import os
    import tempfile

    path = story_state_path(project_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_path = tempfile.mkstemp(suffix=".tmp", dir=path.parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, ensure_ascii=False, indent=2)
        os.replace(tmp_path, path)
    except Exception:
        if os.path.exists(tmp_path):
            os.unlink(tmp_path)
        raise


# ═══════════════════════════════════════════════════════════
# 名称归一化与匹配
# ═══════════════════════════════════════════════════════════

def _norm(name: str) -> str:
    """归一化名称：去除首尾空白/全角空格，用于去重匹配"""
    return re.sub(r"[\s\u3000]", "", str(name or "")).strip()


def _find_entity(state: Dict[str, Any], key: str, name: str) -> Optional[Dict[str, Any]]:
    """按名称（含别名）在实体列表中查找"""
    target = _norm(name)
    if not target:
        return None
    for ent in state.get(key, []):
        if _norm(ent.get("name", "")) == target:
            return ent
        for alias in ent.get("aliases", []):
            if _norm(alias) == target:
                return ent
    return None


# ═══════════════════════════════════════════════════════════
# 合并更新（update_story_state 工具 + 自动记账共用）
# ═══════════════════════════════════════════════════════════

def merge_updates(
    project_path: Path,
    chapter: str,
    updates: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """将一章的提取结果合并进账本，返回合并后的统计信息

    Args:
        project_path: 作品项目路径
        chapter: 章节相对路径（如 chapters/chapter_01440.md）
        updates: 提取结果（characters/locations/items/organizations/events/foreshadowing）
    """
    state = load_state(project_path)
    updates = updates or {}

    stats = {"added": 0, "updated": 0, "removed": 0, "events": 0, "foreshadowing": 0}

    # ── 实体（characters/locations/items/organizations）──
    for key in ENTITY_KEYS:
        entries = updates.get(key)
        if not isinstance(entries, list):
            continue
        for ent in entries:
            if not isinstance(ent, dict):
                continue
            name = str(ent.get("name", "")).strip()
            if not name:
                continue
            action = str(ent.get("action", "update")).lower()
            status = str(ent.get("status", "")).strip()
            aliases = [a for a in ent.get("aliases", []) if isinstance(a, str) and a]

            existing = _find_entity(state, key, name)
            if action == "remove":
                if existing:
                    state[key].remove(existing)
                    stats["removed"] += 1
                continue

            if existing:
                existing["current_status" if key == "characters" else "status"] = (
                    status or existing.get(
                        "current_status" if key == "characters" else "status", ""
                    )
                )
                existing["last_seen_chapter"] = chapter
                if aliases:
                    merged = list(existing.get("aliases", []))
                    for a in aliases:
                        if a not in merged:
                            merged.append(a)
                    existing["aliases"] = merged
                stats["updated"] += 1
            else:
                status_key = "current_status" if key == "characters" else "status"
                new_ent: Dict[str, Any] = {"name": name, status_key: status}
                if key == "characters":
                    new_ent["aliases"] = aliases
                new_ent["last_seen_chapter"] = chapter
                state[key].append(new_ent)
                stats["added"] += 1

    # ── 时间线事件 ──
    events = updates.get("events")
    if isinstance(events, list):
        for ev in events:
            if not isinstance(ev, dict):
                continue
            summary = str(ev.get("summary", "")).strip()
            if not summary:
                continue
            entities = [e for e in ev.get("entities", []) if isinstance(e, str) and e]
            state["timeline"].append(
                {"chapter": chapter, "summary": summary, "entities": entities}
            )
            stats["events"] += 1

    # ── 伏笔（planted → 新增；resolved → 匹配置回收）──
    fs_items = updates.get("foreshadowing")
    if isinstance(fs_items, list):
        for fs in fs_items:
            if not isinstance(fs, dict):
                continue
            desc = str(fs.get("description", "")).strip()
            status = str(fs.get("status", "planted")).lower()
            if not desc:
                continue

            if status in (_FS_PLANTED, _FS_OPEN):
                # 去重：已有相同描述的不重复埋设
                if not _find_foreshadowing(state, desc, match_resolved=False):
                    state["foreshadowing"].append(
                        {
                            "id": f"fs_{len(state['foreshadowing']) + 1:04d}",
                            "description": desc,
                            "status": status,
                            "planted_chapter": chapter,
                            "resolved_chapter": None,
                        }
                    )
                    stats["foreshadowing"] += 1
            elif status == _FS_RESOLVED:
                target = _find_foreshadowing(state, desc, match_resolved=False)
                if target:
                    target["status"] = _FS_RESOLVED
                    target["resolved_chapter"] = chapter
                    stats["foreshadowing"] += 1

    # ── 元信息 ──
    state["last_chapter"] = chapter
    state["updated_at"] = isoformat()

    save_state(project_path, state)
    return stats


def _find_foreshadowing(
    state: Dict[str, Any], desc: str, match_resolved: bool = True
) -> Optional[Dict[str, Any]]:
    """按描述（归一化后子串匹配）查找伏笔；默认跳过已回收项"""
    target = _norm(desc)
    if not target:
        return None
    for fs in state.get("foreshadowing", []):
        if not match_resolved and fs.get("status") == _FS_RESOLVED:
            continue
        if target in _norm(fs.get("description", "")) or _norm(
            fs.get("description", "")
        ) in target:
            return fs
    return None


# ═══════════════════════════════════════════════════════════
# 自动记账：消费 L1 提取结果 + 合并账本（一次提取两处消费）
# ═══════════════════════════════════════════════════════════

# L1 entities 类型 → 账本实体类别
_TYPE_TO_ENTITY_KEY = {
    "Person": "characters",
    "Item": "items",
    "Location": "locations",
    "Organization": "organizations",
    "人物": "characters",
    "道具": "items",
    "地点": "locations",
    "组织": "organizations",
}


def _chapter_id_from_path(chapter: str) -> Optional[str]:
    """从章节相对路径解析规范 chapter_id（chapters/chapter_00031_开局.md → chapter_00031）

    返回的是身份，不是文件名：账本里存的、L1 取的、后续按章回溯的必须是同一个键。
    以前这里用 re.fullmatch(r"chapter_\\d+") 直接拿 stem 当身份，
    带标题投影的文件名一律解析失败 → 这一章的记账被整段跳过。
    """
    from app.services.chapter.chapter_identity import chapter_no_from_file_name, format_id

    chapter_no = chapter_no_from_file_name(Path(chapter).name)
    return format_id(chapter_no) if chapter_no is not None else None


def updates_from_l1(l1_data: Dict[str, Any]) -> Dict[str, Any]:
    """从 L1 原子单元组装账本 updates（一次提取两处消费）

    优先消费 L1 的 story_state 区块（精确的状态变化）；
    存量 L1 无该区块时，回退从 graph_data.entities / events / open_loops 派生。
    """
    updates: Dict[str, Any] = {key: [] for key in ENTITY_KEYS}
    updates["events"] = []
    updates["foreshadowing"] = []

    if not isinstance(l1_data, dict):
        return updates

    # ── 1. 优先消费 story_state 区块 ──
    ss = l1_data.get("story_state")
    if isinstance(ss, str):
        try:
            ss = json.loads(ss)
        except json.JSONDecodeError:
            ss = None
    if isinstance(ss, dict):
        for key in ENTITY_KEYS:
            items = ss.get(key)
            if not isinstance(items, list):
                continue
            for it in items:
                if not isinstance(it, dict):
                    continue
                name = str(it.get("name", "")).strip()
                if not name:
                    continue
                updates[key].append(
                    {
                        "name": name,
                        "aliases": (
                            [a for a in it.get("aliases", []) if isinstance(a, str) and a]
                            if key == "characters"
                            else []
                        ),
                        "status": str(it.get("status", "")).strip(),
                    }
                )
        fs_items = ss.get("foreshadowing")
        if isinstance(fs_items, list):
            for f in fs_items:
                if not isinstance(f, dict):
                    continue
                desc = str(f.get("description", "")).strip()
                if not desc:
                    continue
                updates["foreshadowing"].append(
                    {"description": desc, "status": str(f.get("status", "planted")).lower()}
                )

    # ── 2. 回退/补充：从 graph_data（nodes/edges 图结构）派生 ──
    graph = l1_data.get("graph_data", {})
    tree = l1_data.get("tree_data", {})
    nodes = graph.get("nodes", []) if isinstance(graph, dict) else []

    def _push_entity(key: str, name: str, status: str) -> None:
        """实体去重追加（status 非空且目标为空时才写入状态）"""
        if not any(_norm(e.get("name", "")) == _norm(name) for e in updates[key]):
            updates[key].append({"name": name, "aliases": [], "status": status[:200]})

    # 2a. 实体节点（label = 实体类型）
    for node in nodes:
        if not isinstance(node, dict):
            continue
        key = _TYPE_TO_ENTITY_KEY.get(str(node.get("label", "")))
        if not key:
            continue
        props = node.get("properties", {})
        if not isinstance(props, dict):
            continue
        name = str(props.get("name", "")).strip()
        if name:
            _push_entity(key, name, str(props.get("description", "")))

    # 2b. 状态节点（State：entity + attribute/value，比综合描述更接近"当前状态"）
    for node in nodes:
        if not isinstance(node, dict) or str(node.get("label", "")) != "State":
            continue
        props = node.get("properties", {})
        if not isinstance(props, dict):
            continue
        entity = str(props.get("entity", "")).strip()
        value = str(props.get("value", "")).strip()
        if not entity or not value:
            continue
        attr = str(props.get("attribute", "")).strip()
        for key in ENTITY_KEYS:
            for ent in updates[key]:
                if _norm(ent.get("name", "")) == _norm(entity) and not str(
                    ent.get("status", "")
                ).strip():
                    ent["status"] = f"{attr}: {value}" if attr and attr != value else value

    # 2c. 事件（Event 节点）
    seen_events = {e.get("summary", "") for e in updates["events"]}
    for node in nodes:
        if not isinstance(node, dict) or str(node.get("label", "")) != "Event":
            continue
        props = node.get("properties", {})
        if not isinstance(props, dict):
            continue
        summary = str(props.get("summary", "")).strip()
        if not summary or summary in seen_events:
            continue
        updates["events"].append(
            {
                "summary": summary,
                "entities": [p for p in props.get("persons", []) if isinstance(p, str)],
            }
        )
        seen_events.add(summary)

    # 2e. 伏笔（open_loops：tree_data 或顶层）
    if not updates["foreshadowing"]:
        for loop in (tree.get("open_loops") or l1_data.get("open_loops") or []):
            if not isinstance(loop, dict):
                continue
            desc = str(loop.get("desc", "")).strip()
            if not desc:
                continue
            status = "resolved" if str(loop.get("status", "")).lower() == "resolved" else "planted"
            updates["foreshadowing"].append({"description": desc, "status": status})

    return updates


async def _ensure_l1(
    project_path: Path, chapter_id: str, chapter_content: str
) -> Optional[Dict[str, Any]]:
    """确保 L1 索引存在且新鲜（text_hash 一致），返回 L1 原子单元；失败返回 None

    与检索链路共用同一提取器：一次 LLM 提取，L1 索引与账本两处消费。
    """
    import hashlib

    from app.services.summary.l1_index_store import L1IndexStore

    store = L1IndexStore(project_path)
    existing = store.get_l1(chapter_id)
    digest = hashlib.md5(chapter_content.encode("utf-8")).hexdigest()
    if existing and existing.get("metadata", {}).get("text_hash") == digest:
        return existing

    # 需要重新提取（一次 LLM）
    try:
        from app.services.summary.unified_index_extractor import UnifiedIndexExtractor

        order = int(chapter_id.rsplit("_", 1)[1])
        extractor = UnifiedIndexExtractor(project_path, max_concurrency=1)
        return await extractor.extract_chapter_l1(
            chapter_id=chapter_id,
            chapter_text=chapter_content,
            chapter_title=f"第{order}章",
            chapter_order=order,
        )
    except Exception as e:
        logger.warning(f"⚠️ L1 提取失败（自动记账降级跳过）: {e}")
        return None


async def auto_update_from_chapter(
    project_path: Path, chapter: str, chapter_content: str
) -> Optional[Dict[str, Any]]:
    """自动记账入口：消费 L1 提取结果 → 合并账本（一次提取两处消费）

    章节写入后后台调用。若 L1 不存在/过期，先触发统一提取器（与检索链路共用一次 LLM），
    再消费合并。失败静默，不阻塞写作。
    Returns:
        合并统计；失败返回 None
    """
    try:
        chapter_id = _chapter_id_from_path(chapter)
        if not chapter_id:
            logger.warning(f"⚠️ 无法解析章节 ID，跳过自动记账: {chapter}")
            return None

        l1 = await _ensure_l1(project_path, chapter_id, chapter_content)
        if not l1:
            logger.warning(f"⚠️ L1 不可用，跳过自动记账: {chapter}")
            return None

        updates = updates_from_l1(l1)
        if not any(updates.values()):
            return None

        stats = merge_updates(project_path, chapter, updates)
        logger.info(
            f"📒 自动记账完成 {chapter}: "
            f"+{stats['added']} 新增 {stats['updated']} 更新 "
            f"{stats['events']} 事件 {stats['foreshadowing']} 伏笔"
        )

        # 🔥 渲染角色状态 markdown（账本驱动，无 LLM；一次提取多处消费）
        try:
            from app.services.character_state_service import CharacterStateService

            CharacterStateService(project_path).render_from_state(load_state(project_path))
        except Exception as e:
            logger.warning(f"⚠️ 角色状态渲染失败（不影响记账）: {e}")

        return stats
    except Exception as e:
        logger.warning(f"⚠️ 自动记账失败 {chapter}: {e}")
        return None


# ═══════════════════════════════════════════════════════════
# 自动记账调度（章节写入后 fire-and-forget）
# ═══════════════════════════════════════════════════════════

import asyncio
import hashlib

# 待记账内容（key=f"{project}:{chapter}" → 最新内容）；任务消费时置 None
_pending: Dict[str, Optional[str]] = {}
# 是否已有消费任务在跑（同一章节合并节流：连续写入只串行处理最新内容）
_pending_task: Dict[str, bool] = {}
# 上次实际记账的内容 hash（避免重复记账相同内容）
_recorded_hash: Dict[str, str] = {}


def _pending_key(project_path: Path, chapter: str) -> str:
    return f"{project_path}:{chapter}"


def _content_hash(content: str) -> str:
    return hashlib.md5(content.encode("utf-8")).hexdigest()


async def _consume_pending(key: str) -> None:
    """后台消费循环：处理最新内容（同一章节合并节流）"""
    try:
        while True:
            content = _pending.get(key)
            if not content:
                break
            _pending[key] = None
            project_str, chapter = key.split(":", 1)
            digest = _content_hash(content)
            if _recorded_hash.get(key) == digest:
                continue  # 内容未变化，跳过
            await auto_update_from_chapter(
                Path(project_str), chapter, content
            )
            _recorded_hash[key] = digest
    except Exception as e:
        logger.warning(f"⚠️ 自动记账消费任务异常: {e}")
    finally:
        _pending_task[key] = False


def schedule_auto_update(project_path: Path, chapter: str, content: str) -> None:
    """章节写入后调度自动记账（不阻塞写文件）

    同章节连续写入时，只保留最新内容，由单个后台任务串行消费。
    """
    if not content:
        return
    key = _pending_key(project_path, chapter)
    _pending[key] = content

    # 已有任务在跑 → 更新内容后由现有任务消费
    if _pending_task.get(key):
        return

    try:
        loop = asyncio.get_running_loop()
    except RuntimeError:
        return
    _pending_task[key] = True
    loop.create_task(_consume_pending(key))
