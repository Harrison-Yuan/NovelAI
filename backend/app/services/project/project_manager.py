"""
项目管理器 —— 作品身份的读写口（创建 / 打开 / 改名 / 元数据）

TXT 导入不在这里：拆分是纯文本活（novel_splitter），落盘统一走 ChapterStore，
端点直接串这两件事即可，中间再套一层"导入方法"只会多出第二条建章路径。
"""

import json
import uuid
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict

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
    
    # 标准目录结构：只建"不建就不像一本书"的两个根，其余一律由各自的 owner 懒建。
    #
    # 这里曾有 15 项，其中 10 项全仓没有任何写入方（l1_atomic_units / l2_arcs / cache /
    # chat_history / backups / characters / worldbuilding / outline / assets / exports）：
    # 每新建一部作品就凭空 mkdir 十个空壳。空壳不是无害的——它让 `.novelai/` 看上去
    # 像一套数据源，于是有人进去找数据、找不到就以为"数据和界面对不上"。
    # 反证就在同一批目录里：world_bible / config / agent / chapter_versions 都不在这张表上，
    # 靠各自的 getter 现取现建，一直工作得很好。
    #
    # 守卫：tests/test_project_structure.py::test_standard_dirs_have_owners
    STANDARD_DIRS = [
        "chapters",   # 正文（用户可编辑，也是"这是一部作品"的最直观证据）
        ".novelai",   # 作品数据根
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
            logger.info("📁 创建项目目录结构...")
            for dir_name in ProjectManager.STANDARD_DIRS:
                (project_path / dir_name).mkdir(parents=True, exist_ok=True)
            
            # 创建项目配置
            logger.info("📝 创建项目配置...")
            ProjectManager._create_project_config(
                project_path, work_id, work_name, author
            )
            
            # 这里曾写过一份 `.novelai/config/settings.json`（editor / ai_assistant /
            # index / export 四组设置）。实测：全仓**零读者**——写它的只有这一行，
            # `StorageConfig.get_settings_path` 除了这里再无调用方，前端一次都没读过它。
            # 它比 project.json 里那两段"配置"更误导：那份文件里的 `theme: dark`、
            # `model: deepseek`、`export.include_metadata` 看着都像"改了这里就生效"，
            # 而主题、模型、导出各有各的真实去处。⇒ 整条删掉（不做兼容：零读者=无行为变化）。
            ProjectManager._create_readme(project_path, work_name)
            ProjectManager._create_gitignore(project_path)
            
            logger.info(f"✅ 项目创建成功: {project_path}")
            return True
        
        except Exception as e:
            logger.error(f"❌ 项目创建失败: {e}", exc_info=True)
            return False
    
    @staticmethod
    def is_novelai_project(project_path: Path) -> bool:
        """检查是否是NovelAI项目（纯判定，不建目录）"""
        config_path = StorageConfig.get_project_config_path(project_path, create=False)
        return config_path.exists()
    
    @staticmethod
    def get_project_config(project_path: Path) -> Optional[Dict]:
        """获取项目配置"""
        config_path = StorageConfig.get_project_config_path(project_path, create=False)
        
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

    # 备份目录的命名标记。见 app/core/paths.py::MIGRATION_BACKUP_ROOT 的说明。
    BACKUP_MARKER = ".migration-backup-"

    @staticmethod
    def is_library_entry(path: Path) -> bool:
        """作品库里的一个条目算不算"一部作品"（只看名字，不读内容）。

        备份目录里有 chapters/、也有一份 work_name 一模一样的 project.json，
        凡是"扫一遍作品库"的逻辑都会把它数成第二部书——迁移器会去改备份里的文件名，
        同名检查会在真作品和备份之间摇摆。所以这条判据只写一次，谁扫库谁用它。
        """
        name = path.name
        return path.is_dir() and not name.startswith(".") and ProjectManager.BACKUP_MARKER not in name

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
            if not ProjectManager.is_library_entry(child) or not ProjectManager.is_novelai_project(child):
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
        }
        # 这里曾有另外两段"配置"：structure（五个目录名）与 settings（四个开关）。
        # 实测：**九条键全仓零读者**——写它的只有这一处，读它的代码一个都没有（前端也一次没读）。
        # 真正在用的目录名是常量 `chapter_identity.CHAPTERS_DIR_NAME`；"自动保存"住在前端 store
        # 的 3 秒防抖里，"索引自动刷新"住在 `story_state.schedule_auto_update` 里，都不看这里。
        # 其中最坏的两条是 `auto_backup: True` 与 `backup_interval_minutes: 30`：
        # 它们对作者**明写了一个不存在的功能**（自动备份），而这份文件会被人当事实读。
        # 写了没人读的配置段不是"冗余"，是**第二套真相**——它会与真正干活的那处一点点漂开，
        # 漂开之后没人能判断哪边作数。判据与封条：tests/test_project_structure.py 的
        # RETIRED_CONFIG_SECTIONS / RETIRED_PROMISE_KEYS。
        
        config_path = StorageConfig.get_project_config_path(project_path)
        # 确保父目录存在
        config_path.parent.mkdir(parents=True, exist_ok=True)
        with open(config_path, 'w', encoding='utf-8') as f:
            json.dump(config, f, ensure_ascii=False, indent=2)
    
    @staticmethod
    def _create_readme(project_path: Path, work_name: str):
        """创建README——作者是照着它决定"怎么保住稿子"的，所以每一句都得是真话。

        原先最后三条注意事项里有一条只写着"定期备份项目"：既没说备份什么、也没说怎么备份，
        而同一批生成的 `.gitignore` 里还躺着三条排除不存在目录的空规则，读起来像在挡什么。
        实测（真 git init + 真写一章存一版）：稿子与版本历史快照**一个都不被排除**，
        全都能进版本库 ⇒ 于是这里不撤掉"可以用 Git"，而是把它**写实**：
        备份=拷走这个文件夹或做一次提交，保的是 `chapters/` 与 `.novelai/chapter_versions/`，
        带不走的是应用数据目录里的账号与统计（那本来也不属于这部作品）。
        守卫：tests/test_project_structure.py::test_git_backup_carries_the_manuscript
        """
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
            "## 备份：这部作品的全部内容都在这个文件夹里\n\n"
            "- `chapters/` 是正文，普通 Markdown 文件，用别的编辑器也打得开\n"
            "- `.novelai/chapter_versions/` 是每次覆盖之前存下的历史快照"
            "（软件里「版本历史」那一栏读的就是它）\n\n"
            "所以备份有两种做法，都真的管用：\n\n"
            "1. 把整个文件夹拷一份走（移动硬盘、网盘都行）\n"
            "2. 用 Git 提交一次（这个目录里的 `.gitignore` 只排除系统与临时垃圾文件，"
            "不会挡住稿子和版本历史）\n\n"
            "带不走的：账号、这部作品的归属关系、用量统计——它们住在应用数据目录"
            "（`~/.novelai/`）里，不属于这个文件夹，也不需要由它来备份。\n\n"
            "## 注意事项\n\n"
            "- 不要手动修改 `.novelai/` 里的文件：那是软件自己的账目，改坏了软件会读不懂；"
            "你的正文在 `chapters/`，不受它影响\n"
        )
        
        readme_path = project_path / "README.md"
        with open(readme_path, 'w', encoding='utf-8') as f:
            f.write(readme_content)
    @staticmethod
    def _create_gitignore(project_path: Path):
        """创建.gitignore——只挡系统与临时垃圾文件。

        这里曾有 `.novelai/cache/`、`.novelai/backups/`、`exports/` 三条排除。实测：
        那三个目录**根本不会被生成**（`get_cache_dir` / `get_backups_dir` / `get_exports_dir`
        三个 getter 当时全仓零调用方——v4.0 已把它们连同另四个无主定位器整条删掉；
        `STANDARD_DIRS` 也只 eager 建 `chapters/` 与 `.novelai/`），
        三条规则一条都没挡过任何东西（`git status --ignored` 里被排除的真实文件数 = 0）。
        它们的作用只有一个：让读到它的人以为"这些目录有东西、而且不该进 Git"——
        与本仓清掉的 `uv.lock`、`alembic/versions/*.py` 两条假规则完全同形。
        更要紧的是它埋着一颗雷：哪天真实现 `.novelai/backups/`，这条现成的排除会在
        没人注意的那一刻把备份挡在版本库外。⇒ 要加回来，得等到那个目录真的存在、
        并且是**有意识地**决定它不该进 Git 的那一天。
        守卫：tests/test_project_structure.py 的 RETIRED_IGNORE_RULES
        """
        gitignore_content = """# NovelAI 作品目录的 .gitignore
#
# 只排除系统与临时垃圾文件。稿子（chapters/）和版本历史
# （.novelai/chapter_versions/）都必须能进版本库——它们就是备份本身。

# 临时文件
*.tmp
*.bak
*~

# 系统文件
.DS_Store
Thumbs.db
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
