"""
项目上下文管理器
管理当前打开的项目，提供全局访问
"""

import json
from pathlib import Path
from typing import Optional, Dict
from datetime import datetime

from app.core.logging_config import get_logger
from app.core.settings import USER_DATA_DIR
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class ProjectContext:
    """项目上下文（单例）"""
    
    _instance = None
    
    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance
    
    def __init__(self):
        # 只在第一次创建时初始化
        if not hasattr(self, '_initialized'):
            self._current_project_path: Optional[Path] = None
            self._project_config: Optional[Dict] = None
            # 上一次解析进内存的那份 project.json 的**原始字节**，用于判断内存缓存是否落后于磁盘。
            # ⚠️ 第十次真跑（Windows runner）之前这里存的是 `st_mtime_ns`，而那个口径在那台机器上
            # 判不出改动：系统钟的 tick ≈15.6 ms，改名与紧随其后的读落在同一个 tick 里，
            # `st_mtime_ns` 一模一样 ⇒ 那次改名**永久隐形**（不是"晚一点才看得见"）。
            # 详见 `_config_raw` 与 `docs/launch-checklist.md` 第十次那一节。
            self._config_stamp: Optional[bytes] = None
            self._state_file = Path(USER_DATA_DIR) / "project_state.json"
            self._initialized = True
            
            # 🔥 启动时自动恢复上次打开的项目
            self._restore_last_project()
    
    def _save_state(self):
        """保存当前项目状态到文件"""
        try:
            self._state_file.parent.mkdir(parents=True, exist_ok=True)
            
            state = {
                "project_path": str(self._current_project_path) if self._current_project_path else None,
                "work_id": self.get_work_id(),
                "work_name": self.get_work_name(),
                "saved_at": datetime.now().isoformat()
            }
            
            with open(self._state_file, 'w', encoding='utf-8') as f:
                json.dump(state, f, ensure_ascii=False, indent=2)
            
            logger.debug(f"💾 项目状态已保存: {state['work_name']}")
        except Exception as e:
            logger.warning(f"保存项目状态失败: {e}")
    
    def _restore_last_project(self):
        """恢复上次打开的项目"""
        try:
            if not self._state_file.exists():
                logger.debug("📂 没有保存的项目状态")
                return
            
            with open(self._state_file, 'r', encoding='utf-8') as f:
                state = json.load(f)
            
            project_path = state.get("project_path")
            if not project_path:
                return
            
            # 尝试重新打开项目
            logger.info(f"🔄 检测到上次打开的项目，尝试恢复: {project_path}")
            # sweep=False：进程启动时的"恢复上次项目"不是作者点了打开，
            # 不该在这种没人看日志的时刻删他的文件（理由见 open_project 的 docstring）
            success = self.open_project(project_path, sweep=False)
            
            if success:
                logger.info(f"✅ 项目状态已恢复: {state.get('work_name')}")
            else:
                logger.warning(f"⚠️ 无法恢复项目: {project_path}")
                # 清理无效的状态文件
                self._state_file.unlink(missing_ok=True)
        except Exception as e:
            logger.warning(f"恢复项目状态失败: {e}")
    
    def open_project(self, project_path: str, sweep: bool = True) -> bool:
        """
        打开项目

        Args:
            project_path: 项目路径
            sweep: 要不要顺手清 L1 残留（见下面那条 ⚠️）

        Returns:
            是否成功

        ⚠️ `sweep` 默认 True，但**只有作者真的在开书时才该是 True**。
        这条不是谨慎过剩，是 2026-10-28 的一次实伤：`_restore_last_project()` 在
        单例 **import 期**就调 `open_project()`，而开发机上那个
        `uvicorn --reload` 后端**一直在跑** —— 我把清理逻辑存盘的那一刻（16:51:01），
        重载进程 import、恢复上次项目、执行新代码，**一秒之内就把作者真书里的
        `chapter_00007.json` 删了**（那条 L1 对应的章节确实早就不在书里，
        内容上正是作者要求自动清的东西；但"存一次盘 = 对真实作品执行一次写侧新逻辑"
        这件事本身不可接受：下一次写侧改动如果判据写错，删的就是还活着的章）。
        ⇒ 启动恢复这条路径不许带写侧副作用；删除只发生在作者主动开书（HTTP 打开作品）时。
        """
        try:
            project_path = Path(project_path)
            
            # 检查目录是否存在
            if not project_path.exists():
                logger.error(f"❌ 项目目录不存在: {project_path}")
                return False
            
            if not project_path.is_dir():
                logger.error(f"❌ 路径不是目录: {project_path}")
                return False
            
            # 验证项目
            validation_result = self._validate_project(project_path)
            if not validation_result:
                logger.error(f"❌ 无效的NovelAI项目: {project_path}")
                logger.error(f"   提示: 项目目录必须包含 "
                             f"{StorageConfig.get_project_config_path(project_path)}")
                logger.error("   请确保选择的是正确的项目目录，而不是父目录")
                return False
            
            # 加载配置
            config = self._load_config(project_path)
            if not config:
                logger.error(f"❌ 无法加载项目配置: {project_path}")
                return False
            
            # 🔥 设置当前项目
            self._current_project_path = project_path
            self._project_config = config
            
            # 🔥 保存状态到文件
            self._save_state()
            
            # 🔥 启动项目监听（实时扫描：章节/追踪/世界观变化 → EventBus 广播 → 刷新 L1 / notice）
            try:
                import asyncio

                from app.langgraph_agent.watch_service import ensure_watcher

                loop = asyncio.get_running_loop()
                ensure_watcher(self._current_project_path, loop)
            except RuntimeError:
                pass  # 同步上下文无运行 loop：跳过监听（降级为无感知）
            except Exception as e:
                logger.warning(f"⚠️ 启动项目监听失败（不影响项目打开）: {e}")

            # 🔥 加载 Skill 能力包配置（E3：配置化装载，{project}/.novelai/agent/skills.json）
            try:
                from app.tools.skills import get_skill_manager

                get_skill_manager().reload_from_project(project_path)
            except Exception as e:
                logger.warning(f"⚠️ 加载 Skill 配置失败（保持默认全启用）: {e}")
            
            # 🔥 章节顺序表与磁盘对账（首次打开的老作品会在此自动建立 chapters.json：
            #    磁盘上的 chapter_NNNNN 按编号升序追加，等价于它原本的显示顺序）
            try:
                from app.novel_services import chapter_utils

                problems = chapter_utils.chapter_problems(project_path)
                if problems["orphan"]:
                    result = chapter_utils.reconcile_chapters(project_path)
                    logger.info(f"✅ 章节清单已补齐: 新增登记 {len(result['added'])} 章")

                # 异常状态一律在打开时就报出来，不留到 agent 取章节时才静默失败
                if problems["ghost"]:
                    logger.warning(f"⚠️ 清单里有 {len(problems['ghost'])} 章找不到文件: {problems['ghost'][:10]}")
                if problems["conflicts"]:
                    logger.warning(f"⚠️ 同一章节编号存在多个文件: {problems['conflicts']}")
                if problems["unresolved"]:
                    # 比 ghost 更糟：ghost 至少还在清单里，这类文件连身份都没有，
                    # 列表/检索/L1/图谱全看不见，作者以为写完了其实没写。必须在打开时就报出来。
                    logger.warning(
                        f"⚠️ {len(problems['unresolved'])} 个文件名字像章节但解析不出编号，"
                        f"内容对整个应用不可见: {problems['unresolved'][:5]}。"
                        f"要保留请用 create_chapter 重建（编号由 chapters.json 发放）"
                    )
                if problems["drift"]:
                    logger.info(
                        f"ℹ️ {len(problems['drift'])} 章文件名与标题不符（可修复），"
                        f"例: {problems['drift'][:3]}"
                    )

                # 🔥 L1 残留自动清理（作者定形 2026-10-28：不该让作者手动清）。
                # 必须排在 reconcile 之后：那条刚把"磁盘有正文、清单没登记"的章补进清单，
                # 先清后补会拿着一张还不完整的册面做删除决定。
                # 判据与"为什么 ghost 不许清"住在 `l1_coverage.purge_orphan_l1`，这里只发起与申报。
                # ⚠️ 只在 `sweep=True`（作者主动开书）时做 —— 见本函数 docstring 里那次实伤。
                if sweep:
                    from app.services.summary.l1_coverage import purge_orphan_l1

                    account = purge_orphan_l1(project_path)
                    if account["purged"]:
                        # 申报是这条的一半：清掉的 L1 只能靠一次 LLM 重提回得来，
                        # 系统动了作者的书而不说，与静默失败同级。
                        logger.info(
                            f"🧹 开书对账清掉 {len(account['purged'])} 份 L1 残留: "
                            f"{[o['file'] for o in account['purged']]}"
                        )
                    if account["kept_ghost"]:
                        logger.warning(
                            f"⚠️ {len(account['kept_ghost'])} 份 L1 未清（清单仍登记那一章，"
                            "属于『正文暂时不见了』而不是『删掉了』）"
                        )
                    if account["failed"]:
                        logger.warning(f"⚠️ {len(account['failed'])} 份 L1 残留清理失败")
            except Exception as e:
                logger.warning(f"⚠️ 章节清单对账失败（不影响打开）: {e}")
            
            logger.info(f"📂 项目已打开: {config.get('work_name') or project_path}")
            logger.info(f"   路径: {project_path}")
            logger.info(f"   work_id: {config.get('work_id')}")
            
            return True
        
        except Exception as e:
            logger.error(f"❌ 打开项目失败: {e}", exc_info=True)
            return False
    
    def close_project(self):
        """关闭当前项目"""
        if self._current_project_path:
            work_name = self.get_work_name()
            
            # 🔥 停止项目监听
            try:
                from app.langgraph_agent.watch_service import stop_watcher

                stop_watcher()
            except Exception as e:
                logger.warning(f"停止项目监听失败: {e}")
            
            self._current_project_path = None
            self._project_config = None
            self._config_stamp = None
            
            # 🔥 清理持久化状态
            try:
                if self._state_file.exists():
                    self._state_file.unlink()
                logger.info(f"📂 项目已关闭: {work_name}")
            except Exception as e:
                logger.warning(f"清理项目状态失败: {e}")
                logger.info(f"📂 项目已关闭: {work_name} (但状态文件清理失败)")
    
    def get_project_path(self) -> Optional[Path]:
        """获取当前项目路径"""
        return self._current_project_path
    
    def get_work_id(self) -> Optional[str]:
        """获取当前work_id"""
        self._refresh_if_stale()
        if not self._project_config:
            return None
        return self._project_config.get('work_id')
    
    def get_work_name(self) -> Optional[str]:
        """获取当前作品名称"""
        self._refresh_if_stale()
        if not self._project_config:
            return None
        return self._project_config.get('work_name')
    
    def get_config(self) -> Optional[Dict]:
        """获取项目配置"""
        self._refresh_if_stale()
        return self._project_config
    
    def is_project_open(self) -> bool:
        """是否有打开的项目"""
        return self._current_project_path is not None
    

    
    def get_chapters_dir(self) -> Optional[Path]:
        """获取章节目录"""
        if not self._current_project_path:
            return None
        return self._current_project_path / "chapters"
    
    def get_tasks_dir(self) -> Path:
        """获取任务目录"""
        if not self._current_project_path:
            raise ValueError("当前没有打开的项目")
        return StorageConfig.get_tasks_dir(self._current_project_path)
    
    def _event_log_project_path(self) -> Optional[Path]:
        """事件流应当落在哪个作品下。

        直接委托 current_project_path()：它已经内置了"运行内取运行、运行外取全局"的分流。
        这里**不再**补一次回落到 `self._current_project_path` —— 运行显式声明
        project_path=None 意思是"这次执行不属于任何作品"，再回落一次就等于把它
        的对话塞进界面上恰好开着的那本书里。
        """
        from app.langgraph_agent.run_context import current_project_path

        return current_project_path()

    def save_chat_message(self, session_id: str, message: Dict):
        """
        保存对话消息（按会话ID）→ 会话事件流（append-only，唯一事实源）

        Args:
            session_id: 会话ID
            message: 消息内容，支持的字段：
                - role: "user" | "assistant"
                - content: 文本内容
                - metadata: 本次运行的 token / 成本记账（仅 assistant 有）

        只认这三个键。以前这里把除 role/content/timestamp 之外的键**全部**透传给
        `record_chat_message`，所以 `logs`、`reasoning_steps`、`debug`、
        `inline_results` 这些"调用方临时想到的附件"能一路写进事实源 ——
        而它们记录的过程在事件流里早就有了（`tool/*` / `notice` /
        `assistant/attempt`），且形态更差、还没人负责对齐。过程是**事件**，
        不是消息的附件。透传关掉，未知键显式告警，不静默丢。
        """
        logger.info(f"📝 save_chat_message 被调用: session_id={session_id}, role={message.get('role')}")

        # 作品路径以「本次运行」为权威，而不是全局单例。事件流是 append-only 的唯一事实源，
        # 一旦写错目录就无法事后纠正（纠正等于改写已落盘的事件，违反 R1）。
        # 全局单例只表示「界面上开着哪本书」；子运行在另一本书上工作时，它的 user/assistant
        # 消息必须落在自己那本书的 jsonl 里。
        project_path = self._event_log_project_path()
        if not project_path:
            logger.warning("⚠️ 既无运行上下文也未打开项目,无法保存消息")
            return

        from app.langgraph_agent.event_log import open_session_event_log
        event_log = open_session_event_log(project_path, session_id)

        role = message.get("role", "user")
        content = message.get("content", "")
        metadata = message.get("metadata")
        unknown = set(message) - {"role", "content", "timestamp", "metadata"}
        if unknown:
            logger.warning(
                f"⚠️ 消息附件被忽略 {sorted(unknown)}：过程请写成事件，"
                f"不要再往 assistant/message 里塞副本（见 docs/transcript-projection.md §2.1）"
            )
        event_log.record_chat_message(role, content, metadata=metadata)

        # 🔥 标题：第一条 user 消息时生成（事件流派生 session_meta 判断）
        meta = event_log.session_meta()
        if role == "user" and not meta.get("title"):
            title = self._generate_simple_title(content)
            if title:
                event_log.record_session_title(title)
                logger.info(f"📝 为新会话生成标题: {title}")

        logger.info(f"✅ 消息已写入事件流: {event_log.path}, role={role}")

    def get_chat_history(self, session_id: str) -> Dict:
        """
        获取对话历史（按会话ID）→ 事件流派生（唯一事实源）

        Args:
            session_id: 会话ID

        Returns:
            会话数据（包含messages列表）
        """
        if not self.is_project_open():
            return {"session_id": session_id, "messages": []}

        from app.langgraph_agent.event_log import open_session_event_log
        event_log = open_session_event_log(self._current_project_path, session_id)

        if not event_log.path.exists():
            return {"session_id": session_id, "messages": []}

        meta = event_log.session_meta()
        return {
            "session_id": session_id,
            "created_at": meta["created_at"],
            "updated_at": meta["updated_at"],
            "title": meta["title"],
            "messages": event_log.conversation(),
        }

    def get_context_messages(self, session_id: str) -> list:
        """喂给模型的跨轮上下文（**不是**给人看的那份历史）。

        与 `get_chat_history()` 的分别是本方法存在的全部理由：作者撤回过的那些轮次
        在这里已经被剔掉，而那里原样保留。一份事实、两个读者、两个具名视图 ——
        不是一句"过滤一下"，因为过滤条件是**读者**的属性（见 `context_messages`）。

        少一个文件读：与 `get_chat_history` 一样开一次事件流，不套那层会话元数据
        （标题/时间戳是给人画的，模型不需要，而 `session_meta` 会全量读两遍文件）。
        """
        if not self.is_project_open():
            return []

        from app.langgraph_agent.event_log import open_session_event_log

        event_log = open_session_event_log(self._current_project_path, session_id)
        if not event_log.path.exists():
            return []
        return event_log.context_messages()

    def list_chat_sessions(
        self,
        include_delegated: bool = False,
        parent_session: Optional[str] = None,
    ) -> list:
        """
        列出会话 → 扫描事件流目录（唯一事实源）

        默认只列**用户自己发起的**会话。委派出来的子运行不进水会话清单：
        它是某一次 `spawn_subagent` 的产物，作者要看到的是父那一格，而不是
        一条平级的"新对话"（实测过一次真实委派就冒出 1/3 的灌入）。
        想看子，走 `parent_session=` 按需捞 —— 那是"这条会话派了哪几个子"的入口。

        Args:
            include_delegated: True = 连子运行一起返回
            parent_session:    只返回这条会话派出来的子（委派的与存量分叉的都要）

        Returns:
            会话列表（session_id, title, created_at, updated_at, message_count,
            以及血缘的 parent_session / delegation_depth / delegated / descendant_count）
        """
        if not self.is_project_open():
            return []

        from app.langgraph_agent.event_log import SessionEventLog
        events_dir = StorageConfig.get_project_storage_dir(self._current_project_path) / "agent" / "events"

        scanned = []
        if events_dir.exists():
            for session_file in events_dir.glob("*.jsonl"):
                try:
                    event_log = SessionEventLog(session_file, session_file.stem)
                    meta = event_log.session_meta()
                    if not meta.get("created_at"):
                        continue
                    scanned.append({
                        "session_id": meta["session_id"],
                        "title": meta["title"] or "新对话",
                        "created_at": meta["created_at"],
                        "updated_at": meta["updated_at"],
                        "message_count": meta["message_count"],
                        "parent_session": meta.get("parent_session"),
                        "delegation_depth": meta.get("delegation_depth", 0),
                        "delegated": bool(meta.get("delegated")),
                        "descendant_count": 0,
                    })
                except Exception as e:
                    logger.error(f"❌ 读取事件流会话失败: {session_file}, {e}")

        # 连带数：删掉这条会话会一起带走**几条没出现在清单里的**下属。
        # 先按全部扫到的血缘建映射，再筛可见性 —— 顺序反了就数不到那些被收起来的
        # 委派子，而它们恰恰是"连带"这个词指的东西。血缘的唯一读口仍是
        # `read_lineage`（经 `session_meta`），这里只是拿它已经给出的父子关系数个数，
        # 不另立第二套判据（删侧 `_session_and_descendants` 数的是同一棵树）。
        children: dict = {}
        for row in scanned:
            if row["parent_session"]:
                children.setdefault(row["parent_session"], []).append(row["session_id"])

        def descendants_of(session_id: str) -> int:
            # 起点算进 visited：坏血缘里自指的一环不该被数成一条下属
            seen = {session_id}
            frontier = [session_id]
            while frontier:
                for child in children.get(frontier.pop(), ()):
                    if child in seen:
                        continue
                    seen.add(child)
                    frontier.append(child)
            return len(seen) - 1

        sessions = []
        for row in scanned:
            if parent_session is not None:
                if row["parent_session"] != parent_session:
                    continue
            elif row["delegated"] and not include_delegated:
                continue
            row["descendant_count"] = descendants_of(row["session_id"])
            sessions.append(row)

        # 按更新时间倒序排列
        sessions.sort(key=lambda x: x["updated_at"], reverse=True)

        return sessions

    def _generate_simple_title(self, first_message: str) -> str:
        """
        根据第一条消息生成简单标题
        
        Args:
            first_message: 第一条用户消息
            
        Returns:
            生成的标题（最多20个字）
        """
        if not first_message:
            return "新对话"
        
        # 清理消息内容
        content = first_message.strip()
        
        # 如果消息很短，直接使用
        if len(content) <= 20:
            return content
        
        # 否则截取前20个字并添加省略号
        return content[:20] + "..."
    
    def _validate_project(self, project_path: Path) -> bool:
        """验证项目"""
        config_path = StorageConfig.get_project_config_path(project_path)
        return config_path.exists()
    
    def _load_config(self, project_path: Path) -> Optional[Dict]:
        """加载配置"""
        config_path = StorageConfig.get_project_config_path(project_path)
        
        try:
            raw = self._config_raw(config_path)
            if raw is None:
                raise FileNotFoundError(config_path)
            config = json.loads(raw.decode("utf-8"))

            # 向后兼容：如果配置中没有 volumes 字段，自动添加
            if "volumes" not in config:
                config["volumes"] = []
                logger.info("📝 为旧项目添加 volumes 字段")
                # 保存更新后的配置
                try:
                    with open(config_path, 'w', encoding='utf-8') as f:
                        json.dump(config, f, ensure_ascii=False, indent=4)
                except Exception as e:
                    logger.warning(f"⚠️ 保存更新后的配置失败: {e}")

            # ⚠️ 戳要在**这次写之后**重新取：上面那句兼容写改了盘上的字节，
            # 沿用 `raw` 会让下一次 `_refresh_if_stale` 把"我们自己刚写的那一份"读成外部改动，
            # 于是每轮都白白重解析一次。
            self._config_stamp = self._config_raw(config_path)
            return config
        except Exception as e:
            logger.error(f"❌ 加载配置失败: {e}")
            return None

    @staticmethod
    def _config_raw(config_path: Path) -> Optional[bytes]:
        """这份配置**现在的字节**。读字节，不解析。

        为什么不用 `stat` 的时间戳判"变没变"：文件时间戳的**分辨率是这台机器的钟**，
        不是 0。Windows runner 上系统 tick ≈15.6 ms，一次改名（写 JSON）与紧接着的
        一次读落在同一个 tick 里 ⇒ `st_mtime_ns` 完全相等 ⇒ 内存里那份旧配置
        永远不会被换掉，而磁盘上已经是新的了 —— 表现就是"改了作品名，agent 还当没改"，
        而且**不会自己好**（下一次读还是同一个 tick 里的旧戳）。
        第十次真跑（Windows runner）那两条 `test_work_identity.py` 红的就是这个。
        换成比字节之后，这个判据与钟的粒度无关：两台机器同真。
        代价说清楚：每次 `get_config()` 多一次小文件读（`project.json` 是百字节级），
        换来的是**不重跑 `json.loads`** ——内容没变就直接复用解析好的那份 dict。
        """
        try:
            return config_path.read_bytes()
        except OSError:
            return None

    def reload_config(self) -> Optional[Dict]:
        """丢掉内存缓存，从磁盘重读当前作品的 project.json。

        缓存此前一旦建立就永不失效（只有 close/open 能刷新），于是任何绕过
        project_context 的写入——改名、别的进程编辑、脚本回填——都读不到，
        表现为"改了作品名称，agent 还当没改"。写完配置的地方显式调一次。
        """
        if not self._current_project_path:
            return None
        config = self._load_config(self._current_project_path)
        if config is not None:
            self._project_config = config
            self._save_state()
        return config

    def _refresh_if_stale(self) -> None:
        """project.json 的**字节**变了就重读——覆盖"外部直接改文件"这条我们管不着的路径。

        判的是内容而不是时间戳，理由见 `_config_raw`：时间戳的分辨率是那台机器的钟，
        在 Windows runner 上它判不出"写完立刻读"这一种最常见的次序，而这条路的存在理由
        恰恰是"改了必须看得见"。
        """
        if not self._current_project_path or self._project_config is None:
            return
        current = self._config_raw(
            StorageConfig.get_project_config_path(self._current_project_path)
        )
        if current is not None and current != self._config_stamp:
            logger.info("📂 检测到 project.json 已变化，重新加载配置")
            self.reload_config()
    
    # ==================== 索引进度管理 ====================
    
    def get_index_progress_path(self) -> Path:
        """获取索引进度文件路径"""
        if not self._current_project_path:
            raise ValueError("当前没有打开的项目")
        return StorageConfig.get_index_progress_path(self._current_project_path)
    
    def get_index_progress_file(self) -> Optional[Path]:
        """获取索引进度文件路径（别名，返回 Optional）"""
        if not self._current_project_path:
            return None
        return StorageConfig.get_index_progress_path(self._current_project_path)
    
    def save_index_progress(self, progress: Dict) -> None:
        """
        保存索引进度
        
        Args:
            progress: 进度数据
        """
        try:
            progress_file = self.get_index_progress_file()
            if not progress_file:
                logger.error("项目未打开，无法保存索引进度")
                return
            
            # 确保目录存在
            progress_file.parent.mkdir(parents=True, exist_ok=True)
            
            # 添加时间戳
            progress["last_updated"] = datetime.now().isoformat()
            
            # 保存到文件
            with open(progress_file, 'w', encoding='utf-8') as f:
                json.dump(progress, f, indent=2, ensure_ascii=False)
            
            logger.debug(f"索引进度已保存: {progress_file}")
        
        except Exception as e:
            logger.error(f"保存索引进度失败: {e}", exc_info=True)
            raise
    
    def load_index_progress(self) -> Optional[Dict]:
        """
        加载索引进度
        
        Returns:
            进度数据，如果不存在返回 None
        """
        try:
            progress_file = self.get_index_progress_file()
            if not progress_file or not progress_file.exists():
                return None
            
            with open(progress_file, 'r', encoding='utf-8') as f:
                progress = json.load(f)
            
            logger.debug(f"索引进度已加载: {progress_file}")
            return progress
        
        except Exception as e:
            logger.error(f"加载索引进度失败: {e}", exc_info=True)
            return None
    
    def clear_index_progress(self) -> None:
        """清除索引进度文件"""
        try:
            progress_file = self.get_index_progress_file()
            if progress_file and progress_file.exists():
                progress_file.unlink()
                logger.info(f"索引进度已清除: {progress_file}")
        
        except Exception as e:
            logger.error(f"清除索引进度失败: {e}", exc_info=True)


# 全局单例
project_context = ProjectContext()
