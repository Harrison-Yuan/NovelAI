"""故事状态账本（Story State）— 长篇一致性引擎核心

单一事实源：<project>/.novelai/state/story_state.json
记录作品推进过程中的实体状态（角色/地点/物品/势力）、关键事件时间线与伏笔埋设/回收。
Agent 每完成一章写入后自动记账，创作新内容前读取账本，保证前后不矛盾。

Schema（schema_version=2）:
{
  "schema_version": 2,
  "updated_at": "ISO8601 UTC",
  "last_chapter": 1440,
  "characters":  [{"name", "aliases", "current_status", "last_seen_chapter"}],
  "locations":   [{"name", "status", "last_seen_chapter"}],
  "items":       [{"name", "status", "last_seen_chapter"}],
  "organizations":[{"name", "status", "last_seen_chapter"}],
  "timeline":    [{"chapter", "summary", "entities"}],
  "foreshadowing":[{"id", "description", "status": "planted|open|resolved",
                     "planted_chapter", "resolved_chapter"}],
  "notes": ""
}

所有 *_chapter / chapter 字段存的都是**不可变章节编号**（chapter_no，整数）。
v1 存的是相对路径 "chapters/chapter_01440.md"：文件名一旦改名（标题投影也算改名）
那一行账就指向不存在的文件，伏笔的埋设章从此无法回溯。路径不是身份，编号才是。
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any, Dict, Optional

from app.core.logging_config import get_logger
from app.core.timezone import isoformat

logger = get_logger(__name__)

# 账本文件位置（作品项目内）
STORY_STATE_REL_PATH = Path(".novelai") / "state" / "story_state.json"

# 账本结构版本：1 = 章节引用是相对路径；2 = 章节引用是不可变编号
STORY_STATE_SCHEMA_VERSION = 2

# 参与一致性追踪的实体类型（与 update_story_state 工具参数对齐）
ENTITY_KEYS = ["characters", "locations", "items", "organizations"]

# 伏笔状态
_FS_PLANTED = "planted"
_FS_OPEN = "open"
_FS_RESOLVED = "resolved"
_FS_STATES = {_FS_PLANTED, _FS_OPEN, _FS_RESOLVED}


# ═══════════════════════════════════════════════════════════
# 章节引用：账本里只允许出现 chapter_no（整数）
# ═══════════════════════════════════════════════════════════

def to_chapter_no(value: Any) -> Optional[int]:
    """把账本里的章节引用归一成不可变编号

    这只用于**读历史账本**：v1 的 story_state.json 里存的是
    "chapters/chapter_00035_开局.md" 这种路径，用户作品不迁移，
    所以读的时候要能把旧形态反解回编号；归一之后就再也回不到字符串形态。

    新代码一律直接传 int 编号，不要经过这里（见 schedule_auto_update）。
    """
    from app.services.chapter.chapter_identity import (
        chapter_no_from_file_name,
        parse_id,
    )

    if isinstance(value, bool) or value is None:
        return None
    if isinstance(value, int):
        return value if value >= 1 else None
    if not isinstance(value, str):
        return None

    text = value.strip()
    if not text:
        return None
    chapter_no = parse_id(text)
    if chapter_no is not None:
        return chapter_no
    return chapter_no_from_file_name(Path(text).name)


# ═══════════════════════════════════════════════════════════
# 存取
# ═══════════════════════════════════════════════════════════

def chapter_label(project_path: Path, chapter_no: Any) -> str:
    """把账本里的章节编号渲染成章节标签（见 ChapterEntry.display_label）

    编号是身份，标签是投影：只在给人/LLM 看的那一刻算，账本里不存标签。
    章节已被删除时明说，不拿一个空标题冒充。
    """
    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_identity import format_id

    no = to_chapter_no(chapter_no)
    if no is None:
        return "（未知章节）"
    entry = chapter_utils.get_chapter(project_path, no)
    if entry is None:
        return f"{format_id(no)}（已删除）"
    return entry.display_label


def story_state_path(project_path: Path) -> Path:
    """账本文件绝对路径"""
    return project_path / STORY_STATE_REL_PATH


def empty_state() -> Dict[str, Any]:
    """空账本"""
    return {
        "schema_version": STORY_STATE_SCHEMA_VERSION,
        "updated_at": "",
        "last_chapter": None,
        "characters": [],
        "locations": [],
        "items": [],
        "organizations": [],
        "timeline": [],
        "foreshadowing": [],
        "notes": "",
    }


def _migrate(state: Dict[str, Any]) -> Dict[str, Any]:
    """把 v1 账本就地升形：所有章节引用从相对路径改成不可变编号

    解析不出编号的旧引用置 None（渲染层会显示"未知章节"），
    绝不为了好看而编一个编号出来。
    """
    for ent_key in ENTITY_KEYS:
        for ent in state.get(ent_key, []) or []:
            if isinstance(ent, dict):
                ent["last_seen_chapter"] = to_chapter_no(ent.get("last_seen_chapter"))

    for ev in state.get("timeline", []) or []:
        if isinstance(ev, dict):
            ev["chapter"] = to_chapter_no(ev.get("chapter"))

    for fs in state.get("foreshadowing", []) or []:
        if isinstance(fs, dict):
            fs["planted_chapter"] = to_chapter_no(fs.get("planted_chapter"))
            fs["resolved_chapter"] = to_chapter_no(fs.get("resolved_chapter"))

    state["last_chapter"] = to_chapter_no(state.get("last_chapter"))
    state["schema_version"] = STORY_STATE_SCHEMA_VERSION
    return state


def load_state(project_path: Path) -> Dict[str, Any]:
    """读取账本；不存在或损坏时返回空账本（不抛错）

    读到 v1（章节引用是路径字符串）时自动升形到 v2 并写回：
    留着旧格式，下一次渲染就又会把 "chapters/chapter_x.md" 显示给 agent。
    """
    path = story_state_path(project_path)
    if not path.exists():
        return empty_state()
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError) as e:
        logger.warning(f"⚠️ 账本解析失败，使用空账本: {path} ({e})")
        return empty_state()

    if not (isinstance(data, dict) and data.get("schema_version")):
        return empty_state()

    if data["schema_version"] < STORY_STATE_SCHEMA_VERSION:
        logger.info(f"📒 账本从 schema v{data['schema_version']} 升级到 v{STORY_STATE_SCHEMA_VERSION}")
        data = _migrate(data)
        try:
            save_state(project_path, data)
        except OSError as e:
            logger.warning(f"⚠️ 账本升级写回失败（本次仍按新格式使用）: {e}")

    return data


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
    chapter_no: int,
    updates: Optional[Dict[str, Any]],
) -> Dict[str, Any]:
    """将一章的提取结果合并进账本，返回合并后的统计信息

    Args:
        project_path: 作品项目路径
        chapter_no: 这一章的不可变编号（不是文件名、不是显示序号）
        updates: 提取结果（characters/locations/items/organizations/events/foreshadowing）

    Raises:
        ValueError: chapter_no 不是正整数（记账记到不存在的章上等于污染账本）
    """
    if not isinstance(chapter_no, int) or isinstance(chapter_no, bool) or chapter_no < 1:
        raise ValueError(f"chapter_no 必须是 >= 1 的整数，收到 {chapter_no!r}")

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
                existing["last_seen_chapter"] = chapter_no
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
                new_ent["last_seen_chapter"] = chapter_no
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
                {"chapter": chapter_no, "summary": summary, "entities": entities}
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
                            "planted_chapter": chapter_no,
                            "resolved_chapter": None,
                        }
                    )
                    stats["foreshadowing"] += 1
            elif status == _FS_RESOLVED:
                target = _find_foreshadowing(state, desc, match_resolved=False)
                if target:
                    target["status"] = _FS_RESOLVED
                    target["resolved_chapter"] = chapter_no
                    stats["foreshadowing"] += 1

    # ── 元信息 ──
    state["last_chapter"] = chapter_no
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
    project_path: Path, chapter_no: int, chapter_content: str
) -> Optional[Dict[str, Any]]:
    """确保 L1 索引存在且新鲜（text_hash 一致），返回 L1 原子单元；失败返回 None

    与检索链路共用同一提取器：一次 LLM 提取，L1 索引与账本两处消费。
    标题与显示序号都从章节索引现取——以前这里把 chapter_no 当 order 用，
    给提取器塞了个 f"第{chapter_no}章" 当标题，删过章的书会把章节标题写错。
    """
    import hashlib

    from app.novel_services import chapter_utils
    from app.services.chapter.chapter_identity import format_id
    from app.services.summary.l1_index_store import L1IndexStore

    chapter_id = format_id(chapter_no)
    store = L1IndexStore(project_path)
    existing = store.get_l1(chapter_id)
    digest = hashlib.md5(chapter_content.encode("utf-8")).hexdigest()
    if existing and existing.get("metadata", {}).get("text_hash") == digest:
        return existing

    # 需要重新提取（一次 LLM）
    try:
        from app.services.summary.unified_index_extractor import UnifiedIndexExtractor

        entry = chapter_utils.get_chapter(project_path, chapter_no)
        extractor = UnifiedIndexExtractor(project_path, max_concurrency=1)
        return await extractor.extract_chapter_l1(
            chapter_id=chapter_id,
            chapter_text=chapter_content,
            chapter_title=entry.title if entry else "",
            chapter_order=entry.order if entry else 0,
        )
    except Exception as e:
        logger.warning(f"⚠️ L1 提取失败（自动记账降级跳过）: {chapter_id} ({e})")
        return None


async def auto_update_from_chapter(
    project_path: Path, chapter_no: int, chapter_content: str
) -> Optional[Dict[str, Any]]:
    """自动记账入口：消费 L1 提取结果 → 合并账本（一次提取两处消费）

    章节写入后后台调用。若 L1 不存在/过期，先触发统一提取器（与检索链路共用一次 LLM），
    再消费合并。失败静默，不阻塞写作。

    Args:
        chapter_no: 章节不可变编号（整数）。这里不接受路径/文件名形态 ——
                    所有写入方手里都有编号，容忍字符串只会让"路径当身份"复用这条入口。

    Returns:
        合并统计；失败返回 None
    """
    try:
        from app.services.chapter.chapter_identity import is_valid_chapter_no

        if not is_valid_chapter_no(chapter_no):
            logger.warning(f"⚠️ 自动记账的章节引用不是编号，已跳过: {chapter_no!r}")
            return None

        l1 = await _ensure_l1(project_path, chapter_no, chapter_content)
        if not l1:
            logger.warning(f"⚠️ L1 不可用，跳过自动记账: chapter_no={chapter_no}")
            return None

        updates = updates_from_l1(l1)
        if not any(updates.values()):
            return None

        stats = merge_updates(project_path, chapter_no, updates)
        logger.info(
            f"📒 自动记账完成 chapter_no={chapter_no}: "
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
        logger.warning(f"⚠️ 自动记账失败 chapter_no={chapter_no}: {e}")
        return None


# ═══════════════════════════════════════════════════════════
# 自动记账调度（章节写入后 fire-and-forget）
# ═══════════════════════════════════════════════════════════

import asyncio
import hashlib

# 待记账内容（key=f"{project}:{chapter_no}" → 最新内容）；任务消费时置 None
_pending: Dict[str, Optional[str]] = {}
# 是否已有消费任务在跑（同一章节合并节流：连续写入只串行处理最新内容）
_pending_task: Dict[str, bool] = {}
# 上次实际记账的内容 hash（避免重复记账相同内容）
_recorded_hash: Dict[str, str] = {}


def _pending_key(project_path: Path, chapter_no: int) -> str:
    return f"{project_path}:{chapter_no}"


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
            project_str, chapter_ref = key.rsplit(":", 1)
            digest = _content_hash(content)
            if _recorded_hash.get(key) == digest:
                continue  # 内容未变化，跳过
            await auto_update_from_chapter(
                Path(project_str), int(chapter_ref), content
            )
            _recorded_hash[key] = digest
    except Exception as e:
        logger.warning(f"⚠️ 自动记账消费任务异常: {e}")
    finally:
        _pending_task[key] = False


def schedule_auto_update(project_path: Path, chapter_no: int, content: str) -> None:
    """章节写入后调度自动记账（不阻塞写文件）

    同章节连续写入时，只保留最新内容，由单个后台任务串行消费。

    chapter_no 必须是不可变编号：写入方（file_tools / watcher）手里都有编号，
    这里不再接受路径或文件名 —— 一旦容忍，"路径当身份"就会从这条边路重新渗进来。
    """
    if not content:
        return
    from app.services.chapter.chapter_identity import is_valid_chapter_no

    if not is_valid_chapter_no(chapter_no):
        logger.warning(f"⚠️ 记账调度的章节引用不是编号，已跳过: {chapter_no!r}")
        return

    key = _pending_key(project_path, chapter_no)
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
