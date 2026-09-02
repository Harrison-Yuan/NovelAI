"""
项目管理器
负责项目的创建、打开、导入、导出
"""

import json
import shutil
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, List

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)


class ProjectManager:
    """项目管理器：作品身份的读写口（创建/打开/改名/元数据）

    作品有两层身份，绝不混用：
      work_id    —— 不可变，同时是项目目录名、派生索引分片键、账号绑定键
      work_name  —— 可变的展示标签，只存在于 project.json，不参与任何键
    曾经 work_name 就是目录名，所以"改作品名"等于搬目录，改名这件事根本做不了；
    拆成两层之后改名只是一次 JSON 写入。
    """
    
    # 标准目录结构
    # 只有 chapters/ 在外面可见，其他数据都在 .novelai/ 隐藏目录下
    STANDARD_DIRS = [
        # 用户可见目录
        "chapters",                           # 章节文件（用户可编辑）
        
        # 隐藏目录（.novelai/）
        ".novelai",
        ".novelai/indexes",                   # 索引数据
        ".novelai/indexes/l1_atomic_units",   # L1 原子单元
        ".novelai/indexes/l2_arcs",           # L2 剧情弧
        ".novelai/indexes/ln_index",          # Ln 递归聚合结果（L2/L3/.../顶层）
        ".novelai/cache",                     # 缓存
        ".novelai/chat_history",              # 聊天历史
        ".novelai/tasks",                     # 任务规划记录
        ".novelai/backups",                   # 备份
        ".novelai/characters",                # 人物设定
        ".novelai/worldbuilding",             # 世界观设定
        ".novelai/outline",                   # 大纲
        ".novelai/assets",                    # 资源文件
        ".novelai/exports",                   # 导出文件
    ]
    
    @staticmethod
    def create_project(
        project_path: str,
        work_id: str,
        work_name: str,
        author: str = "",
        force: bool = False
    ) -> bool:
        """
        创建新项目
        
        Args:
            project_path: 项目路径
            work_id: 作品ID
            work_name: 作品名称
            author: 作者
            force: 是否强制创建(覆盖已存在的)
            
        Returns:
            是否成功
        """
        try:
            project_path = Path(project_path)
            
            # 检查目录是否已存在
            if project_path.exists() and not force:
                if ProjectManager.is_novelai_project(project_path):
                    logger.warning(f"⚠️  项目已存在: {project_path}")
                    return False
            
            # 创建标准目录结构
            logger.info(f"📁 创建项目目录结构...")
            for dir_name in ProjectManager.STANDARD_DIRS:
                (project_path / dir_name).mkdir(parents=True, exist_ok=True)
            
            # 创建项目配置
            logger.info(f"📝 创建项目配置...")
            ProjectManager._create_project_config(
                project_path, work_id, work_name, author
            )
            
            # 创建用户设置
            ProjectManager._create_settings(project_path)
            
            # 创建README
            ProjectManager._create_readme(project_path, work_name)
            
            # 创建.gitignore
            ProjectManager._create_gitignore(project_path)
            
            logger.info(f"✅ 项目创建成功: {project_path}")
            return True
        
        except Exception as e:
            logger.error(f"❌ 项目创建失败: {e}", exc_info=True)
            return False
    
    @staticmethod
    def is_novelai_project(project_path: Path) -> bool:
        """检查是否是NovelAI项目"""
        config_path = StorageConfig.get_project_config_path(project_path)
        return config_path.exists()
    
    @staticmethod
    def get_project_config(project_path: Path) -> Optional[Dict]:
        """获取项目配置"""
        config_path = StorageConfig.get_project_config_path(project_path)
        
        if not config_path.exists():
            return None
        
        try:
            with open(config_path, 'r', encoding='utf-8') as f:
                return json.load(f)
        except Exception as e:
            logger.error(f"❌ 读取项目配置失败: {e}")
            return None
    
    @staticmethod
    def get_work_id(project_path: Path) -> str:
        """读取作品稳定标识（config.json 的 work_id），缺失时返回空串。

        此前这个读取散在 api/endpoints/global_index.py 里叫 _get_work_id_from_project，
        被三个 service 反向 import——service 层依赖 endpoint 层是倒置的分层。
        收到这里：config.json 的唯一读者就是 ProjectManager。
        """
        config = ProjectManager.get_project_config(project_path) or {}
        work_id = config.get("work_id")
        return str(work_id).strip() if work_id else ""

    @staticmethod
    def get_work_name(project_path: Path) -> str:
        """读取作品名（可变的展示字段），缺失时返回空串。

        与 work_id 的分工：work_id 是身份，决定目录名、派生索引分片、账号绑定；
        work_name 只是作者随时能改的标签，除了给人看，不参与任何键。
        """
        config = ProjectManager.get_project_config(project_path) or {}
        work_name = config.get("work_name")
        return str(work_name).strip() if work_name else ""

    @staticmethod
    def rename_work(project_path: Path, work_name: str) -> Dict:
        """改作品名：只动 config.json 里的 work_name，绝不动目录。

        目录名以前就是作品名，改名等于搬目录——账号绑定里的 project_path、
        前端 localStorage 里的 lastOpenedProjectPath、派生索引分片全部失效，
        所以旧版只能靠"重新打开一遍"碰运气同步。现在目录名是 work_id，
        改名退化成一次 JSON 字段写入，没有任何东西会跟着漂。

        Returns:
            更新后的完整配置
        """
        name = (work_name or "").strip()
        if not name:
            raise ValueError("作品名称不能为空")

        config_path = StorageConfig.get_project_config_path(project_path)
        config = ProjectManager.get_project_config(project_path)
        if config is None:
            raise FileNotFoundError(f"不是有效的 NovelAI 作品: {project_path}")

        config["work_name"] = name
        config["updated_at"] = datetime.now().isoformat()
        with open(config_path, "w", encoding="utf-8") as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
        return config

    @staticmethod
    def new_work_id() -> str:
        """发放作品身份。8 位十六进制，只含文件名字符，可直接当目录名。"""
        return uuid.uuid4().hex[:8]

    @staticmethod
    def find_work_by_name(projects_root: Path, work_name: str) -> Optional[Path]:
        """按作品名找已有作品目录；没有则 None。

        目录名不再承载作品名之后，"同名作品"这件事只能靠读配置来判断。
        作品数量是"一个人写的书"的量级（几十本），整目录扫一遍的成本可忽略，
        换来的是不必再维护一份名字→路径的索引（那份索引迟早和目录漂移）。
        """
        name = (work_name or "").strip()
        if not name or not projects_root.exists():
            return None
        for child in sorted(projects_root.iterdir()):
            if not child.is_dir() or not ProjectManager.is_novelai_project(child):
                continue
            if ProjectManager.get_work_name(child) == name:
                return child
        return None

    @staticmethod
    def _create_project_config(
        project_path: Path,
        work_id: str,
        work_name: str,
        author: str
    ):
        """创建项目配置"""
        config = {
            "project_version": "1.0",
            "work_id": work_id,
            "work_name": work_name,
            "author": author,
            "created_at": datetime.now().isoformat(),
            "updated_at": datetime.now().isoformat(),
            
            "metadata": {
                "genre": "",
                "tags": [],
                "status": "创作中",
                "word_count": 0,
                "chapter_count": 0
            },
            
            "structure": {
                "chapters_dir": "chapters",
                "characters_dir": "characters",
                "worldbuilding_dir": "worldbuilding",
                "outline_dir": "outline",
                "assets_dir": "assets"
            },
            
            "settings": {
                "auto_save": True,
                "auto_backup": True,
                "backup_interval_minutes": 30,
                "index_auto_build": True
            }
        }
        
        config_path = StorageConfig.get_project_config_path(project_path)
        # 确保父目录存在
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
    
    @staticmethod
    def _create_settings(project_path: Path):
        """创建用户设置"""
        settings = {
            "editor": {
                "theme": "dark",
                "font_size": 14,
                "font_family": "Monaco",
                "auto_save_interval": 5,
                "show_line_numbers": True,
                "word_wrap": True
            },
            
            "ai_assistant": {
                "model": "deepseek",
                "temperature": 0.7,
                "max_tokens": 2000,
                "context_window": 10
            },
            
            "index": {
                "auto_build": True,
                "cache_max_memory_mb": 30,
                "enable_memory_monitor": True
            },
            
            "export": {
                "default_format": "txt",
                "include_metadata": True,
                "chapter_separator": "\n\n---\n\n"
            }
        }
        
        settings_path = StorageConfig.get_settings_path(project_path)
        # 确保父目录存在
        settings_path.parent.mkdir(parents=True, exist_ok=True)
        with open(settings_path, 'w', encoding='utf-8') as f:
            json.dump(settings, f, ensure_ascii=False, indent=2)
    
    @staticmethod
    def _create_readme(project_path: Path, work_name: str):
        """创建README"""
        readme_content = (
            f"# {work_name}\n\n"
            "## 项目说明\n\n"
            "这是一个NovelAI项目，包含小说的所有内容和设定。\n\n"
            "## 目录结构\n\n"
            "- `chapters/` - 章节文件（可编辑）\n"
            "- `.novelai/` - 项目数据（隐藏目录，请勿手动修改）\n\n"
            "## 使用方法\n\n"
            "1. 使用NovelAI打开此项目目录\n"
            "2. 开始创作或编辑章节\n"
            "3. 使用AI助手进行对话和查询\n\n"
            "## 注意事项\n\n"
            "- 不要手动修改`.novelai/`目录下的文件\n"
            "- 定期备份项目\n"
            "- 可以使用Git进行版本控制\n"
        )
        
        readme_path = project_path / "README.md"
        with open(readme_path, 'w', encoding='utf-8') as f:
            f.write(readme_content)
    @staticmethod
    def _create_gitignore(project_path: Path):
        """创建.gitignore"""
        gitignore_content = """# NovelAI缓存
.novelai/cache/
.novelai/backups/

# 临时文件
*.tmp
*.bak
*~

# 系统文件
.DS_Store
Thumbs.db

# 导出文件(可选)
exports/
"""
        
        gitignore_path = project_path / ".gitignore"
        with open(gitignore_path, 'w', encoding='utf-8') as f:
            f.write(gitignore_content)
    
    @staticmethod
    def _update_project_metadata(project_path: Path, metadata: Dict):
        """更新项目元数据"""
        config = ProjectManager.get_project_config(project_path)
        if not config:
            return

        # setdefault 而不是 config['metadata'].update(...)：老作品的 project.json
        # 可能压根没有 metadata 子树，直接下标会让一次导入抛 KeyError。
        config.setdefault("metadata", {}).update(metadata)
        config['updated_at'] = datetime.now().isoformat()
        
        config_path = StorageConfig.get_project_config_path(project_path)
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)

    @staticmethod
    def import_from_txt(
        txt_path: str,
        target_path: str,
        work_name: str,
        author: str = "",
        target_chapter_length: int = 3000,
        min_chapter_length: int = 1000,
        auto_extract_characters: bool = False,
        auto_extract_conflicts: bool = False
    ) -> bool:
        """
        从TXT文件导入项目(使用完整的原始拆分逻辑)
        
        Args:
            txt_path: TXT文件路径
            target_path: 目标项目路径
            work_name: 作品名称
            author: 作者
            target_chapter_length: 目标章节长度
            min_chapter_length: 最小章节长度
            auto_extract_characters: 是否自动提取角色
            auto_extract_conflicts: 是否自动识别矛盾
            
        Returns:
            是否成功
        """
        try:
            from app.services.project.novel_splitter_adapter import split_novel_content
            
            logger.info(f"📥 开始从TXT导入: {txt_path}")
            
            # 1. 读取TXT文件（自动检测编码）
            import chardet
            
            # 先读取原始字节
            with open(txt_path, 'rb') as f:
                raw_data = f.read()
            
            # 检测编码
            detected = chardet.detect(raw_data)
            detected_encoding = detected['encoding'] or 'utf-8'
            confidence = detected['confidence']
            
            logger.info(f"📄 文件编码检测: {detected_encoding} (置信度: {confidence:.2%})")
            
            # 如果检测到GB2312，优先尝试GBK（GBK是GB2312的超集，兼容性更好）
            if detected_encoding and 'GB2312' in detected_encoding.upper():
                encoding_list = ['gbk', 'gb18030', 'gb2312', 'utf-8', 'big5']
                logger.info("   检测到GB2312，优先尝试GBK编码")
            elif detected_encoding:
                encoding_list = [detected_encoding, 'gbk', 'utf-8', 'gb2312', 'big5']
            else:
                encoding_list = ['utf-8', 'gbk', 'gb2312', 'big5']
            
            # 尝试解码
            content = None
            used_encoding = None
            
            for enc in encoding_list:
                try:
                    content = raw_data.decode(enc)
                    used_encoding = enc
                    logger.info(f"✅ 成功使用 {enc} 编码读取文件")
                    break
                except (UnicodeDecodeError, LookupError):
                    continue
            
            # 如果所有编码都失败，最后尝试latin1（不会失败但可能乱码）
            if content is None:
                logger.warning("⚠️  所有常见编码均失败，使用latin1（可能乱码）")
                content = raw_data.decode('latin1', errors='replace')
                used_encoding = 'latin1' 
            
            # 2. 生成work_id
            work_id = ProjectManager.new_work_id()
            
            # 3. 创建项目结构（如果已存在则覆盖）
            target_path = Path(target_path)
            if not ProjectManager.create_project(
                str(target_path),
                work_id,
                work_name,
                author,
                force=True  # 导入时自动覆盖已存在的项目
            ):
                return False
            
            # 4. 使用完整的原始拆分逻辑

            
            chapters = split_novel_content(
                content=content,
                target_chapter_length=target_chapter_length,
                min_chapter_length=min_chapter_length,
                auto_extract_characters=auto_extract_characters,
                auto_extract_conflicts=auto_extract_conflicts
            )
            
            # 5. 保存章节文件（统一走 ChapterStore：领编号 + 投影命名 + 登记顺序表）
            logger.info(f"💾 保存{len(chapters)}章...")

            from app.services.chapter.chapter_store import ChapterStore
            from app.services.project.novel_splitter import normalize_txt_paragraphs

            entries = ChapterStore(target_path).create_many(
                (chapter["title"], normalize_txt_paragraphs(chapter["content"]))
                for chapter in chapters
            )
            total_words = sum(e.word_count for e in entries)

            # 6. 更新项目元数据
            ProjectManager._update_project_metadata(target_path, {
                "chapter_count": len(chapters),
                "word_count": total_words,
            })

            logger.info(f"✅ TXT导入成功: {target_path}")
            logger.info(f"   - 章节数: {len(chapters)}")
            logger.info(f"   - 总字数: {total_words}")
            logger.info(f"   - 平均章节长度: {total_words // len(chapters) if chapters else 0}字")
            
            return True
        
        except Exception as e:
            logger.error(f"❌ TXT导入失败: {e}", exc_info=True)
            return False

    @staticmethod
    def import_from_txt_with_chapters(
        txt_path: str,
        target_path: str,
        work_name: str,
        author: str = "",
        chapters: list = None,
    ) -> bool:
        """
        使用用户确认的章节列表导入TXT文件

        Args:
            txt_path: TXT文件路径
            target_path: 目标项目路径
            work_name: 作品名称
            author: 作者
            chapters: 用户确认的章节列表 [{title, content, length}]

        Returns:
            是否成功
        """
        try:
            work_id = ProjectManager.new_work_id()

            logger.info(f"📥 按用户确认方案导入: {txt_path}")

            # 创建项目结构
            target_path = Path(target_path)
            if not ProjectManager.create_project(
                str(target_path), work_id, work_name, author, force=True
            ):
                return False

            if not chapters:
                logger.warning("⚠️  无章节列表，跳过导入")
                return True

            # 保存章节文件（统一走 ChapterStore：领编号 + 投影命名 + 登记顺序表）
            from app.services.chapter.chapter_store import ChapterStore
            from app.services.project.novel_splitter import normalize_txt_paragraphs

            entries = ChapterStore(target_path).create_many(
                (chapter["title"], normalize_txt_paragraphs(chapter["content"]))
                for chapter in chapters
            )

            # 更新元数据：字数按唯一口径现算，不用调用方带进来的 length
            total_words = sum(e.word_count for e in entries)
            ProjectManager._update_project_metadata(target_path, {
                "chapter_count": len(chapters),
                "word_count": total_words,
            })

            logger.info(f"✅ 导入完成: {target_path} ({len(chapters)} 章)")
            return True

        except Exception as e:
            logger.error(f"❌ 导入失败: {e}", exc_info=True)
            return False

