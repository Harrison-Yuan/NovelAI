import os
import sys
import json
from pathlib import Path
from functools import lru_cache
from typing import Any, Dict, List, Optional, TypeVar, cast
from dotenv import load_dotenv


def _utf8_stdio() -> None:
    """把 stdout/stderr 定成 UTF-8。**唯一的理由**：日志不许把进程打死。

    产地是第七次真跑（Windows runner，英文区域 = cp1252）念回来的四条同根红
    （`tests/test_app_roles.py` ×4：`assert 'AINOVEL_ROLE' in 'Traceback (most recent call l…'`）。
    本机复现得到，一行就够（`backend$ PYTHONIOENCODING=cp1252 .venv/bin/python -c
    "import app.core.settings"`）：本模块 import 期那句 `INFO: 创建应用配置单例`
    是中文，而那个出口走的是下面 `SimpleLogger` 的裸 `print` ⇒
    `UnicodeEncodeError: 'charmap' codec can't encode characters` ⇒ **整个 import 死在这里**。
    症状不是"日志少了几个字"，是那台机器上的后端**根本起不来**：
    角色拼错的那条 ValueError 还没走到，念回来的只有一句跟角色无关的栈（这正是那四条红的形状）。

    四条取舍，都写在明处：
    · **只改 stdio，不开 PEP 540 的 UTF-8 模式**（`PYTHONUTF8=1` 那种）：
      后者会连 `locale.getpreferredencoding()` 一起改掉，于是"读文件不写 encoding"这一族
      （第七次真跑里 `test_conflict_delete` 的 `UnicodeDecodeError: 'charmap'`）
      在这台机器上的症状被顺手抹掉。**抹读数不是修病灶。**
    · `errors="backslashreplace"` 而不是 `"replace"`：这条路上真会出错的只有
      坏字节换来的孤立代理对（文件名从盘上读回来的那一种），`?` 把它变成一条**看起来正常**的
      路径，写成 `\\udcff` 那六个字符至少还认得出那里塌了。Python 自己给 stderr 选的也是这一个。
    · 真 Windows 控制台上（`_WindowsConsoleIO`）本来就走 WriteConsoleW，这一次 reconfigure
      在那条路上是空转；有作用的是**管道**那一种，而桌面端正是 Electron 用管道收着后端
      （`backend-manager.js` 里 `data.toString()` 按 UTF-8 解 ⇒ 中文从一串 `\\u` 转义变回中文）。
    · 只给真有 `reconfigure` 的流做：被换成 `StringIO` / 捕获对象的（测试里就是）不动它。
      与 `scripts/release_gate.py` 的 `_force_utf8_stdio()` 同一个形状、同一个理由。
    """
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="backslashreplace")


_utf8_stdio()

# 在开始之前加载.env文件
# 使用绝对路径定位 .env，确保无论 CWD 如何都能找到
_env_path = Path(__file__).resolve().parent.parent.parent / '.env'
if _env_path.exists():
    load_dotenv(_env_path)
else:
    # 兼容旧行为：尝试 CWD 的 .env
    load_dotenv('.env')

# 延迟导入 logger 以避免循环导入
def _get_settings_logger():
    """延迟获取logger，避免循环导入"""
    try:
        from app.core.logging_config import get_logger
        return get_logger(__name__)
    except ImportError:
        # 如果logging_config还未初始化，使用简单的print
        class SimpleLogger:
            def warning(self, msg): print(f"WARNING: {msg}")
            def info(self, msg): print(f"INFO: {msg}")
        return SimpleLogger()

# 泛型类型变量，用于类型安全的配置获取
T = TypeVar('T')

class AppSettings:
    """应用配置类，提供类型安全的配置访问方式"""
    
    def __init__(self):
        """初始化配置，直接从环境变量加载，保持原始变量名"""
        self._settings: Dict[str, Any] = {}
        self._cache: Dict[str, Any] = {}
        
        # 从环境变量加载配置
        self._load_from_env()
        
    def _load_from_env(self) -> None:
        """直接从环境变量加载配置，保持原始变量名，处理字符串值中的引号"""
        for key, value in os.environ.items():
            # 如果是字符串且包含引号，去除引号
            if isinstance(value, str):
                value = value.strip('"\'')
            self._settings[key] = value
            self._cache[key] = value
    
    def _parse_value(self, value: Any, type_hint: type) -> Any:
        """将值按指定类型解析"""
        if value is None:
            return None
            
        if type_hint == bool:
            if isinstance(value, bool):
                return value
            if isinstance(value, str):
                return value.lower() in ("true", "1", "yes", "y", "t")
            return bool(value)
            
        if type_hint == int:
            if isinstance(value, int):
                return value
            try:
                return int(value)
            except (ValueError, TypeError):
                _get_settings_logger().warning(f"无法将值 '{value}' 转换为整数")
                return 0
                
        if type_hint == float:
            if isinstance(value, float):
                return value
            try:
                return float(value)
            except (ValueError, TypeError):
                _get_settings_logger().warning(f"无法将值 '{value}' 转换为浮点数")
                return 0.0
                
        if type_hint == list or type_hint == List:
            if isinstance(value, list):
                return value
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    _get_settings_logger().warning(f"无法将值 '{value}' 解析为JSON列表")
                    return []
            return []
            
        if type_hint == Dict or type_hint == dict:
            if isinstance(value, dict):
                return value
            if isinstance(value, str):
                try:
                    return json.loads(value)
                except json.JSONDecodeError:
                    _get_settings_logger().warning(f"无法将值 '{value}' 解析为JSON对象")
                    return {}
            return {}
            
        # 默认返回原值
        return value
    
    def get(self, key: str, default: Optional[T] = None, type_hint: Optional[type] = None) -> T:
        """
        获取配置值，支持类型指定
        :param key: 配置键名
        :param default: 默认值
        :param type_hint: 期望的类型
        :return: 配置值，按指定类型转换
        """
        # 从缓存获取
        if key in self._cache:
            value = self._cache[key]
        else:
            # 从设置获取
            value = self._settings.get(key)
            # 缓存结果
            self._cache[key] = value
            
        # 如果值不存在，返回默认值
        if value is None:
            return cast(T, default)
            
        # 如果指定了类型，尝试转换
        if type_hint is not None:
            value = self._parse_value(value, type_hint)
            # 更新缓存
            self._cache[key] = value
            
        return cast(T, value if value is not None else default)

# 创建单例
@lru_cache(maxsize=1)
def get_settings():
    """获取设置单例"""
    _get_settings_logger().info("创建应用配置单例")
    return AppSettings()

settings = get_settings()

# 直接使用原始环境变量名
# 环境相关常量
ENV = settings.get("ENV", "development", str)
if ENV == "dev":
    ENV = "development"
DEBUG = settings.get("AINOVEL_DEBUG", ENV == "development", bool)

# 运行角色（上线清单决策④：网关与桌面端共用本库、共用事实源，但**路由面与凭据面必须互斥**）
#
# 为什么这是个开关而不是一份配置：网关进程持有平台的模型 key，而本库的路由历来是
# "默认全挂"——L0-1 实测到发布进程挂着 116 条路径、`/docs` 全开。
# 角色决定挂哪一组路由（白名单在 `app/api/router.py:GATEWAY_ROUTERS`）。
#
# 未知值一律抛，绝不静默退回 desktop：`AINOVEL_ROLE=gatewau` 拼错如果当成桌面端跑，
# 部署出来的"网关"就是一个能读写作品目录的单机后端，而且没人会注意到——
# 这正是本项目反复清理的"看起来在跑，其实跑错了东西"的形状。
ROLE = (settings.get("AINOVEL_ROLE", "desktop", str) or "desktop").strip()
VALID_ROLES = ("desktop", "gateway")
if ROLE not in VALID_ROLES:
    raise ValueError(
        f"AINOVEL_ROLE 只能是 {VALID_ROLES} 之一，收到 {ROLE!r}"
        f"（留空或不设 = desktop）"
    )

# 项目基本信息
PROJECT_NAME = settings.get("AINOVEL_PROJECT_NAME", "Novel Creation Assistant", str)
VERSION = settings.get("AINOVEL_VERSION", "1.0.0", str)
DESCRIPTION = settings.get("AINOVEL_DESCRIPTION", "An AI-powered novel creation platform", str)
API_V1_STR = settings.get("AINOVEL_API_V1_STR", "/api", str)

# 服务端口 —— 全仓唯一定义处，其余地方一律从这里取或用环境变量对齐。
# 默认 18888：原值 8888 既是 Jupyter 的默认端口，也是本机另一个项目的后端端口，
# 启动脚本会清理占用进程，撞上了就会把别人的服务挤掉。
# 落在 49152 以下，避开 macOS 临时端口区间，不会被出站连接随机占用。
SERVER_PORT = settings.get("AINOVEL_PORT", 18888, int)

# 安全配置（本地 JWT 认证：HS256 对称密钥）
SECRET_KEY = settings.get("AINOVEL_SECRET_KEY", "dev-secret-key-123", str)

ACCESS_TOKEN_EXPIRE_MINUTES = settings.get("AINOVEL_ACCESS_TOKEN_EXPIRE_MINUTES", 60, int)  # 短期 access token（默认 1 小时）
REFRESH_TOKEN_EXPIRE_DAYS = settings.get("AINOVEL_REFRESH_TOKEN_EXPIRE_DAYS", 30, int)  # 长期 refresh token（默认 30 天）
SECURITY_PASSWORD_SALT = settings.get("SECURITY_PASSWORD_SALT", "dev-password-salt", str)

# 数据库配置 - 默认使用 PostgreSQL
# ==================== 用户数据目录配置 ====================

def _legacy_windows_data_dir() -> str:
    """旧版 Windows 数据目录：`%APPDATA%\\.novelai`（Roaming）。"""
    base_dir = os.environ.get('APPDATA') or os.path.expanduser('~')
    return os.path.join(base_dir, '.novelai')


def _migrate_legacy_windows_dir(data_dir: str) -> str:
    """把旧版 `%APPDATA%\\.novelai` 改名到新目录；改不动就继续用旧目录。

    为什么不用 `shutil.move`：跨卷时它是"复制完再删源"，复制到一半失败会留下半份
    新目录 + 完整旧目录，下一次启动就会把半份当成全部。`os.rename` 是原子操作，
    同卷瞬时完成（APPDATA / LOCALAPPDATA 正常就在同一个用户目录下）。
    """
    legacy_dir = _legacy_windows_data_dir()
    if (os.path.isdir(data_dir) or not os.path.isdir(legacy_dir)
            or os.path.normcase(legacy_dir) == os.path.normcase(data_dir)):
        return data_dir
    try:
        os.rename(legacy_dir, data_dir)
    except OSError as exc:
        print(
            f"[novelai] 旧数据目录迁移失败（{exc}），继续使用 {legacy_dir}；"
            "如需换到新目录，请手动移动它或设置 AINOVEL_USER_DATA_DIR",
            file=sys.stderr,
        )
        return legacy_dir
    print(f"[novelai] 数据目录已迁移：{legacy_dir} -> {data_dir}", file=sys.stderr)
    return data_dir


def get_user_data_dir() -> str:
    """获取用户数据目录（跨平台唯一事实源）。

    优先级：
      1. `AINOVEL_USER_DATA_DIR` —— 统一配置项
      2. `USER_DATA_DIR` —— 旧名字，继续认
      3. 平台默认：Windows `%LOCALAPPDATA%\\.novelai`；macOS/Linux `~/.novelai`

    Windows 为什么不用 `%APPDATA%`（Roaming）：那里在域策略、漫游配置或安全软件
    接管后经常变成只读/被重定向，建作品目录时直接 `[WinError 5] 拒绝访问`
    （实测同一台机器：`%APPDATA%\\.novelai` 被拦，`%LOCALAPPDATA%` 可写）。
    """
    override = os.environ.get('AINOVEL_USER_DATA_DIR') or os.environ.get('USER_DATA_DIR')
    if override:
        data_dir = os.path.expanduser(override)
    elif os.name == 'nt':
        base_dir = os.environ.get('LOCALAPPDATA') or os.path.expanduser('~')
        data_dir = _migrate_legacy_windows_dir(os.path.join(base_dir, '.novelai'))
    else:
        data_dir = os.path.join(os.path.expanduser('~'), '.novelai')

    data_dir = os.path.abspath(data_dir)

    # 确保目录存在
    Path(data_dir).mkdir(parents=True, exist_ok=True)
    return data_dir

USER_DATA_DIR = get_user_data_dir()

# ==================== 数据库配置 ====================

# 数据库类型：sqlite（桌面端） 或 postgresql（服务器端）
DATABASE_TYPE = settings.get("AINOVEL_DATABASE_TYPE", "sqlite", str)

# SQLite 配置（桌面端默认）
if DATABASE_TYPE == "sqlite":
    DATABASE_PATH = os.path.join(USER_DATA_DIR, "novelai.db")
    DATABASE_URL = f"sqlite:///{DATABASE_PATH}"
else:
    # PostgreSQL 配置（服务器端）
    POSTGRES_SERVER = settings.get("AINOVEL_POSTGRES_SERVER", "localhost", str)
    POSTGRES_USER = settings.get("AINOVEL_POSTGRES_USER", "ainovel", str)
    POSTGRES_PASSWORD = settings.get("AINOVEL_POSTGRES_PASSWORD", "password", str)
    POSTGRES_DB = settings.get("AINOVEL_POSTGRES_DB", "ainovel", str)
    POSTGRES_PORT = settings.get("AINOVEL_POSTGRES_PORT", 5432, int)
    
    # 自动构建数据库URL
    DATABASE_URL = settings.get(
        "AINOVEL_DATABASE_URL",
        f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_SERVER}:{POSTGRES_PORT}/{POSTGRES_DB}",
        str
    )

# CORS配置
CORS_ORIGINS = settings.get("AINOVEL_CORS_ORIGINS", [
    "http://localhost:5888", 
    "http://127.0.0.1:5888", 
    "http://localhost:5173", 
    "http://127.0.0.1:5173", 
    f"http://localhost:{SERVER_PORT}", 
    f"http://127.0.0.1:{SERVER_PORT}", 
    "app://.",
    "file://"
], list)
CORS_ALLOW_CREDENTIALS = settings.get("AINOVEL_CORS_ALLOW_CREDENTIALS", True, bool)
CORS_ALLOW_METHODS = settings.get("AINOVEL_CORS_ALLOW_METHODS", ["*"], list)
CORS_ALLOW_HEADERS = settings.get("AINOVEL_CORS_ALLOW_HEADERS", ["*"], list)
CORS_EXPOSE_HEADERS = settings.get("AINOVEL_CORS_EXPOSE_HEADERS", ["X-Request-ID"], list)

# CORS配置 - 生产环境
PROD_CORS_ORIGINS = settings.get("PROD_CORS_ORIGINS", ["https://yourdomain.com"], list)
PROD_CORS_ALLOW_CREDENTIALS = settings.get("PROD_CORS_ALLOW_CREDENTIALS", False, bool)
PROD_CORS_ALLOW_METHODS = settings.get("PROD_CORS_ALLOW_METHODS", ["GET", "POST", "PUT", "DELETE"], list)
PROD_CORS_ALLOW_HEADERS = settings.get("PROD_CORS_ALLOW_HEADERS", ["Authorization", "Content-Type"], list)
PROD_CORS_EXPOSE_HEADERS = settings.get("PROD_CORS_EXPOSE_HEADERS", ["X-Request-ID"], list)

# 当前环境的CORS配置
CORS_ORIGINS = CORS_ORIGINS if ENV == "development" else PROD_CORS_ORIGINS
CORS_ALLOW_CREDENTIALS = CORS_ALLOW_CREDENTIALS if ENV == "development" else PROD_CORS_ALLOW_CREDENTIALS
CORS_ALLOW_METHODS = CORS_ALLOW_METHODS if ENV == "development" else PROD_CORS_ALLOW_METHODS
CORS_ALLOW_HEADERS = CORS_ALLOW_HEADERS if ENV == "development" else PROD_CORS_ALLOW_HEADERS
CORS_EXPOSE_HEADERS = CORS_EXPOSE_HEADERS if ENV == "development" else PROD_CORS_EXPOSE_HEADERS

# 邮件配置
SMTP_SERVER = settings.get("AINOVEL_SMTP_SERVER", "smtp.gmail.com", str)
SMTP_PORT = settings.get("AINOVEL_SMTP_PORT", 587, int)
SMTP_USERNAME = settings.get("AINOVEL_SMTP_USERNAME", "user@example.com", str)
SMTP_PASSWORD = settings.get("AINOVEL_SMTP_PASSWORD", "password", str)
EMAIL_FROM = settings.get("AINOVEL_MAIL_FROM", "noreply@email.cosvast.cn", str)
EMAIL_FROM_NAME = settings.get("AINOVEL_EMAIL_FROM_NAME", "Novel AI", str)
MOCK_EMAIL = settings.get("AINOVEL_MOCK_EMAIL", False, bool)

# 日志配置
LOG_LEVEL = settings.get("AINOVEL_LOG_LEVEL", "WARNING", str)
LOG_FORMAT = settings.get("AINOVEL_LOG_FORMAT", "%(asctime)s - %(name)s - %(levelname)s - %(message)s", str)
LOG_FILE = settings.get("AINOVEL_LOG_FILE", "logs/app.log", str)

# 缓存配置
CACHE_TTL = settings.get("CACHE_TTL", 300, int)  # 缓存有效期5分钟

# 前端URL配置
FRONTEND_URL = settings.get("AINOVEL_FRONTEND_URL", "http://localhost:5888", str)

# 支付宝配置
ALIPAY_APP_ID = settings.get("AINOVEL_ALIPAY_APP_ID", "", str)
ALIPAY_APP_PRIVATE_KEY = settings.get("AINOVEL_ALIPAY_APP_PRIVATE_KEY", "", str)
ALIPAY_ALIPAY_PUBLIC_KEY = settings.get("AINOVEL_ALIPAY_ALIPAY_PUBLIC_KEY", "", str)
ALIPAY_NOTIFY_URL = settings.get("AINOVEL_ALIPAY_NOTIFY_URL", "", str)
ALIPAY_RETURN_URL = settings.get("AINOVEL_ALIPAY_RETURN_URL", "", str)
ALIPAY_SANDBOX = settings.get("AINOVEL_ALIPAY_SANDBOX", True, bool)

# 微信开放平台配置（用于扫码登录）
WECHAT_APP_ID = settings.get("AINOVEL_WECHAT_APP_ID", "", str)
WECHAT_APP_SECRET = settings.get("AINOVEL_WECHAT_APP_SECRET", "", str)

# 微信支付配置
WECHAT_MCH_ID = settings.get("AINOVEL_WECHAT_MCH_ID", "", str)
WECHAT_MCH_PRIVATE_KEY = settings.get("AINOVEL_WECHAT_MCH_PRIVATE_KEY", "", str)
WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER = settings.get("AINOVEL_WECHAT_MCH_CERTIFICATE_SERIAL_NUMBER", "", str)
WECHAT_API_V3_KEY = settings.get("AINOVEL_WECHAT_API_V3_KEY", "", str)
WECHAT_NOTIFY_URL = settings.get("AINOVEL_WECHAT_NOTIFY_URL", "", str)
WECHAT_RETURN_URL = settings.get("AINOVEL_WECHAT_RETURN_URL", "", str)
WECHAT_SANDBOX = settings.get("AINOVEL_WECHAT_SANDBOX", True, bool)
WECHAT_DEBUG = settings.get("AINOVEL_WECHAT_DEBUG", True, bool)

# 订阅计划价格配置
PLAN_PRICES = settings.get("AINOVEL_PLAN_PRICES", {
    "free": {"monthly": 0, "yearly": 0},
    "pro": {"monthly": 39.99, "yearly": 399.99},
    "enterprise": {"monthly": 99.99, "yearly": 999.99}
}, dict)

# Elasticsearch 配置
ELASTICSEARCH_URL = settings.get("ELASTICSEARCH_URL", "http://localhost:9200", str)
ELASTICSEARCH_INDEX_PREFIX = settings.get("ELASTICSEARCH_INDEX_PREFIX", "ainovel", str)
ELASTICSEARCH_ENABLED = settings.get("ELASTICSEARCH_ENABLED", True, bool)  # 是否启用索引

# Qdrant 配置
QDRANT_HOST = settings.get("QDRANT_HOST", "localhost", str)
QDRANT_PORT = settings.get("QDRANT_PORT", 6333, int)
QDRANT_COLLECTION_PREFIX = settings.get("QDRANT_COLLECTION_PREFIX", "ainovel", str)
QDRANT_ENABLED = settings.get("QDRANT_ENABLED", True, bool)  # 是否启用向量索引

# DeepSeek API 配置（2026 年 V4 模型矩阵，来源 api-docs.deepseek.com）
# deepseek-v4-flash  = V4 Flash, 1M ctx, 384K max out, $0.14/$0.28
# deepseek-v4-pro    = V4 Pro,   1M ctx, 384K max out, $0.435/$0.87（限时 2.5 折至 2026/05/31）
DEEPSEEK_API_KEY = settings.get("DEEPSEEK_API_KEY", "", str)
DEEPSEEK_API_BASE = settings.get("DEEPSEEK_API_BASE", "https://api.deepseek.com/v1", str)
DEEPSEEK_V4_FLASH_MODEL = settings.get("DEEPSEEK_V4_FLASH_MODEL", "deepseek-v4-flash", str)
DEEPSEEK_V4_PRO_MODEL = settings.get("DEEPSEEK_V4_PRO_MODEL", "deepseek-v4-pro", str)
DEEPSEEK_ENABLED = settings.get("DEEPSEEK_ENABLED", True, bool)

# OpenAI 配置
OPENAI_API_KEY = settings.get("OPENAI_API_KEY", "", str)
OPENAI_BASE_URL = settings.get("OPENAI_BASE_URL", "https://api.openai.com/v1", str)

# 推理网关（**只对 gateway 角色生效**——那是以后订阅档的实现，桌面端不连它）
#
# 决策①改判为 BYOK（清单 v3.0 / 2026-10-14）之后，桌面角色的模型 key **不在这里**：
# 它是用户自己配的，住在 `USER_DATA_DIR/model_config.json`（`app/core/model_config.py`）。
# 上面那组 `DEEPSEEK_*` / `OPENAI_*` 从此只是**网关角色自己的上游配置**，
# 桌面角色一律不读它——回落一次就有两个产地，开发机就永远测不出用户走的那条路。
# 原来这里那两条 `AINOVEL_GATEWAY_URL` / `AINOVEL_GATEWAY_INVENTORY_STALE_HOURS`
# 随桌面侧那条网关腿一并删除（不留开关、不做兼容）。

# Embedding 相关配置（OPENAI_EMBEDDING_* / EMBEDDING_PROVIDER / DEEPSEEK_EMBEDDING_MODEL）
# 已随 L1 实体向量库一起删除：那套库一条数据都没写进过，配置也就没人读。
# 要恢复语义检索，先有一个"确实写得进、验证读得出"的索引，再回来加配置。