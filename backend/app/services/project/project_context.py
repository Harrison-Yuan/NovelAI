"""
项目上下文管理器
管理当前打开的项目，提供全局访问
"""

import json
from pathlib import Path
from typing import Optional, Dict
from datetime import datetime

from app.core.logging_config import get_logger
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
            self._state_file = Path.home() / ".novelai" / "project_state.json"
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
            success = self.open_project(project_path)
            
            if success:
                logger.info(f"✅ 项目状态已恢复: {state.get('work_name')}")
            else:
                logger.warning(f"⚠️ 无法恢复项目: {project_path}")
                # 清理无效的状态文件
                self._state_file.unlink(missing_ok=True)
        except Exception as e:
            logger.warning(f"恢复项目状态失败: {e}")
    
    def open_project(self, project_path: str) -> bool:
        """
        打开项目
        
        Args:
            project_path: 项目路径
            
        Returns:
            是否成功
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
                logger.error(f"   提示: 项目目录必须包含 .novelai/project.json 文件")
                logger.error(f"   请确保选择的是正确的项目目录，而不是父目录")
                return False
            
            # 加载配置
            config = self._load_config(project_path)
            if not config:
                logger.error(f"❌ 无法加载项目配置: {project_path}")
                return False
            
            # 设置当前项目
            self._current_project_path = project_path
            self._project_config = config
            
            # 🔥 保存状态到文件
            self._save_state()
            
            # 🔥 自动同步章节映射表
            try:
                from app.services.chapter.chapter_registry_sync import ChapterRegistrySync
                
                sync = ChapterRegistrySync(project_path)
                result = sync.auto_sync(
                    work_id=config.get("work_id", ""),
                    work_name=config.get("work_name", "")
                )
                
                if result["success"]:
                    logger.info(f"✅ 章节映射表同步完成: {result.get('total_chapters', 0)} 章")
                else:
                    logger.warning(f"⚠️ 章节映射表同步失败: {result.get('error', 'unknown')}")
            except Exception as e:
                logger.warning(f"⚠️ 章节映射表同步异常: {e}")
            
            logger.info(f"📂 项目已打开: {config['work_name']}")
            logger.info(f"   路径: {project_path}")
            logger.info(f"   work_id: {config['work_id']}")
            
            return True
        
        except Exception as e:
            logger.error(f"❌ 打开项目失败: {e}", exc_info=True)
            return False
    
    def close_project(self):
        """关闭当前项目"""
        if self._current_project_path:
            work_name = self.get_work_name()
            self._current_project_path = None
            self._project_config = None
            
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
        if not self._project_config:
            return None
        return self._project_config.get('work_id')
    
    def get_work_name(self) -> Optional[str]:
        """获取当前作品名称"""
        if not self._project_config:
            return None
        return self._project_config.get('work_name')
    
    def get_config(self) -> Optional[Dict]:
        """获取项目配置"""
        return self._project_config
    
    def is_project_open(self) -> bool:
        """是否有打开的项目"""
        return self._current_project_path is not None
    

    
    def get_chapters_dir(self) -> Optional[Path]:
        """获取章节目录"""
        if not self._current_project_path:
            return None
        return self._current_project_path / "chapters"
    
    def get_chat_history_dir(self) -> Path:
        """获取聊天历史目录"""
        if not self._current_project_path:
            raise ValueError("当前没有打开的项目")
        return StorageConfig.get_chat_history_dir(self._current_project_path)
    
    def get_tasks_dir(self) -> Path:
        """获取任务目录"""
        if not self._current_project_path:
            raise ValueError("当前没有打开的项目")
        return StorageConfig.get_tasks_dir(self._current_project_path)
    
    def save_chat_message(self, session_id: str, message: Dict):
        """
        保存对话消息（按会话ID）
        
        支持保存结构化数据（计划、子代理日志、工具调用等）
        
        Args:
            session_id: 会话ID
            message: 消息内容，支持以下字段：
                - role: "user" | "assistant"
                - content: 文本内容
                - metadata: 元数据（Token统计、缓存命中率等）
                - logs: 执行日志（阶段切换、思考过程、工具调用）
                - debug: 调试信息（可选）
                - inline_results: 结果文件链接（可选）
                - taskReviewRequest: 任务审核请求（可选）
        """
        logger.info(f"📝 save_chat_message 被调用: session_id={session_id}, role={message.get('role')}")
        
        if not self.is_project_open():
            logger.warning(f"⚠️ 项目未打开,无法保存消息")
            return
        
        chat_dir = self.get_chat_history_dir()
        if not chat_dir:
            logger.warning(f"⚠️ 无法获取chat_history目录")
            return
        
        logger.info(f"📂 chat_history目录: {chat_dir}")
        
        # 确保目录存在
        chat_dir.mkdir(parents=True, exist_ok=True)
        
        # 按会话ID保存
        session_file = chat_dir / f"{session_id}.json"
        logger.info(f"💾 会话文件路径: {session_file}")
        
        # 读取已有消息
        is_new_session = not session_file.exists()
        session_data = {
            "session_id": session_id,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "messages": []
        }
        
        if not is_new_session:
            with open(session_file, 'r', encoding='utf-8') as f:
                session_data = json.load(f)
            logger.info(f"📖 读取已有会话,当前消息数: {len(session_data.get('messages', []))}")
        else:
            logger.info(f"🆕 创建新会话")
        
        # 🔥 添加新消息（保留所有结构化数据）
        full_message = {
            **message,
            "timestamp": datetime.now().isoformat()
        }
        
        session_data["messages"].append(full_message)
        session_data["updated_at"] = datetime.now().isoformat()
        
        # 如果是第一条用户消息且没有标题，生成标题
        if is_new_session and message.get("role") == "user" and not session_data.get("title"):
            title = self._generate_simple_title(message.get("content", ""))
            session_data["title"] = title
            logger.info(f"📝 为新会话生成标题: {title}")
        
        # 保存
        with open(session_file, 'w', encoding='utf-8') as f:
            json.dump(session_data, f, ensure_ascii=False, indent=2)
        
        # 🔥 记录保存的数据结构
        saved_keys = list(full_message.keys())
        logger.info(f"✅ 消息已保存: {session_file}, 总消息数: {len(session_data['messages'])}")
        logger.info(f"   保存的字段: {saved_keys}")
    
    
    def get_chat_history(self, session_id: str) -> Dict:
        """
        获取对话历史（按会话ID）
        
        Args:
            session_id: 会话ID
            
        Returns:
            会话数据（包含messages列表）
        """
        if not self.is_project_open():
            return {"session_id": session_id, "messages": []}
        
        chat_dir = self.get_chat_history_dir()
        if not chat_dir:
            return {"session_id": session_id, "messages": []}
        
        session_file = chat_dir / f"{session_id}.json"
        
        if not session_file.exists():
            return {"session_id": session_id, "messages": []}
        
        try:
            with open(session_file, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"❌ 读取对话历史失败: {e}")
            return {"session_id": session_id, "messages": []}
    
    def save_chat_history_full(self, session_id: str, messages: list):
        """
        完整覆盖会话历史（用于压缩后重写）
        
        Args:
            session_id: 会话ID
            messages: 完整的消息列表
        """
        if not self.is_project_open():
            logger.warning(f"⚠️ 项目未打开,无法保存消息")
            return
        
        chat_dir = self.get_chat_history_dir()
        if not chat_dir:
            logger.warning(f"⚠️ 无法获取chat_history目录")
            return
        
        # 确保目录存在
        chat_dir.mkdir(parents=True, exist_ok=True)
        
        session_file = chat_dir / f"{session_id}.json"
        
        # 读取已有会话元数据
        session_data = {
            "session_id": session_id,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            "messages": []
        }
        
        if session_file.exists():
            try:
                with open(session_file, 'r', encoding='utf-8') as f:
                    old_data = json.load(f)
                    session_data["created_at"] = old_data.get("created_at", session_data["created_at"])
                    session_data["title"] = old_data.get("title")
            except Exception:
                pass
        
        # 覆盖消息列表
        session_data["messages"] = messages
        session_data["updated_at"] = datetime.now().isoformat()
        
        # 保存
        with open(session_file, 'w', encoding='utf-8') as f:
            json.dump(session_data, f, ensure_ascii=False, indent=2)
        
        logger.info(f"💾 会话历史已完整覆盖: {session_id}, 消息数: {len(messages)}")
    
    def list_chat_sessions(self) -> list:
        """
        列出所有会话
        
        Returns:
            会话列表（包含session_id, title, created_at, updated_at, message_count）
        """
        if not self.is_project_open():
            return []
        
        chat_dir = self.get_chat_history_dir()
        if not chat_dir or not chat_dir.exists():
            return []
        
        sessions = []
        for session_file in chat_dir.glob("*.json"):
            try:
                with open(session_file, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    sessions.append({
                        "session_id": data.get("session_id", session_file.stem),
                        "title": data.get("title", "新对话"),  # 添加标题字段
                        "created_at": data.get("created_at", ""),
                        "updated_at": data.get("updated_at", ""),
                        "message_count": len(data.get("messages", []))
                    })
            except Exception as e:
                logger.error(f"❌ 读取会话失败: {session_file}, {e}")
        
        # 按更新时间倒序排列
        sessions.sort(key=lambda x: x["updated_at"], reverse=True)
        
        # 🔥 去重：确保session_id唯一
        seen_ids = set()
        unique_sessions = []
        for session in sessions:
            session_id = session["session_id"]
            if session_id not in seen_ids:
                seen_ids.add(session_id)
                unique_sessions.append(session)
            else:
                logger.warning(f"⚠️ 发现重复的session_id: {session_id}，已跳过")
        
        return unique_sessions
    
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
            with open(config_path, 'r', encoding='utf-8') as f:
                config = json.load(f)
            
            # 向后兼容：如果配置中没有 volumes 字段，自动添加
            if "volumes" not in config:
                config["volumes"] = []
                logger.info(f"📝 为旧项目添加 volumes 字段")
                # 保存更新后的配置
                try:
                    with open(config_path, 'w', encoding='utf-8') as f:
                        json.dump(config, f, ensure_ascii=False, indent=4)
                except Exception as e:
                    logger.warning(f"⚠️ 保存更新后的配置失败: {e}")
            
            return config
        except Exception as e:
            logger.error(f"❌ 加载配置失败: {e}")
            return None
    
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
