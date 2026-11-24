"""
日志配置模块 - 使用 loguru 的最佳实践

特性：
- 彩色控制台输出
- 文件日志轮转
- 结构化日志（JSON格式）
- 异常追踪
- 性能优化
"""

import functools
import os
import sys
from pathlib import Path
from loguru import logger
from app.core.paths import LOG_DIR
from app.core.settings import ENV

# 移除默认的 handler
logger.remove()

# 日志目录由 app/core/paths.py 统一给出（{USER_DATA_DIR}/logs），这里只负责建出来。
# 以前是本模块自己 Path("logs")：跟着进程 CWD 漂移，桌面端从哪儿启动日志就落在哪儿，
# 跑一次测试还会往 backend/logs 追加一份。
_LOG_DIR = Path(LOG_DIR)
try:
    _LOG_DIR.mkdir(parents=True, exist_ok=True)
except OSError as exc:
    # 建不出来也不能让 import 直接死：控制台日志是最后的可观测性，
    # 文件 sink 由 _file_sinks_usable() 统一跳过并给出提示。
    print(f"[novelai] 日志目录不可建：{_LOG_DIR}（{exc}）", file=sys.stderr)

# 日志格式
CONSOLE_FORMAT = (
    "<green>{time:YYYY-MM-DD HH:mm:ss.SSS}</green> | "
    "<level>{level: <8}</level> | "
    "<cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> | "
    "<level>{message}</level>"
)

FILE_FORMAT = (
    "{time:YYYY-MM-DD HH:mm:ss.SSS} | "
    "{level: <8} | "
    "{name}:{function}:{line} | "
    "{message}"
)

JSON_FORMAT = "{message}"  # 使用 serialize=True 自动生成 JSON


def _should_log(record) -> bool:
    """日志过滤器 - 过滤超长日志"""
    message = record["message"]
    
    # 过滤超长日志（超过2000字符）
    if len(message) > 2000:
        # 只保留前200字符作为摘要
        record["message"] = message[:200] + f"... (日志过长，已截断，总长度: {len(message)} 字符)"
        return True
    
    return True


def _file_sinks_usable() -> bool:
    """文件日志能不能写：先写一个探针，不能写就只留控制台。

    为什么必须探：目录被安全软件/沙箱拦下时，`logger.add()` 打开文件能成功，
    之后每次写入都抛 `OSError: [Errno 9] Bad file descriptor`。loguru 不会崩，
    但每条日志都会多打一段 "Logging error in Loguru Handler"，而
    `logger.error(traceback.format_exc())` 这种"把异常念出来"的调用连自己的写入
    都失败 —— 真实异常就此被吞掉（实测日志里只剩 401 那几条）。
    """
    probe = _LOG_DIR / f".write-probe-{os.getpid()}"
    try:
        with open(probe, "w", encoding="utf-8") as fh:
            fh.write("ok")
        probe.unlink()
        return True
    except OSError as exc:
        print(f"[novelai] 日志目录不可写，文件日志已关闭：{_LOG_DIR}（{exc}）", file=sys.stderr)
        return False


def setup_logging():
    """配置日志系统"""
    
    # 1. 控制台输出 - 开发环境彩色，生产环境简洁
    if ENV == "development":
        logger.add(
            sys.stdout,
            format=CONSOLE_FORMAT,
            level="INFO",  # 改为 INFO，减少调试日志
            colorize=True,
            backtrace=True,  # 显示完整的异常堆栈
            diagnose=True,   # 显示变量值
            filter=_should_log  # 添加过滤器
        )
    else:
        logger.add(
            sys.stdout,
            format=FILE_FORMAT,
            level="INFO",
            colorize=False,
            filter=_should_log
        )

    # 文件 sink 只在目录真能写时才挂：挂上去写不动，反而会把真实异常吞掉。
    if not _file_sinks_usable():
        return
    
    # 2. 文件输出 - 普通日志（带轮转）
    #   retention 从 30 天收到 14 天：桌面端是作者自己的机器，日志只在"上一次出问题"时有用；
    #   更久的留着只会在他的 C 盘里一直躺着（压缩后单份不大，但每天三份 × 一年也是几千个文件）。
    logger.add(
        _LOG_DIR / "app_{time:YYYY-MM-DD}.log",
        format=FILE_FORMAT,
        level="INFO",
        rotation="00:00",      # 每天午夜轮转
        retention="14 days",   # 保留14天
        compression="zip",     # 压缩旧日志
        encoding="utf-8",
        backtrace=True,
        diagnose=True,
    )
    
    # 3. 错误日志 - 单独文件
    logger.add(
        _LOG_DIR / "error_{time:YYYY-MM-DD}.log",
        format=FILE_FORMAT,
        level="ERROR",
        rotation="100 MB",     # 100MB 轮转
        retention="30 days",   # 保留30天（比普通日志长一档：它是排查的起点）
        compression="zip",
        encoding="utf-8",
        backtrace=True,
        diagnose=True,
    )
    
    # 4. 导入日志 - 单独文件（用于调试导入接口）
    logger.add(
        _LOG_DIR / "import_{time:YYYY-MM-DD}.log",
        format=FILE_FORMAT,
        level="DEBUG",
        filter=lambda record: "import" in record["name"].lower() or "📤" in record["message"] or "💾" in record["message"] or "🚀" in record["message"],
        rotation="10 MB",
        retention="7 days",
        encoding="utf-8",
    )
    
    # 5. JSON 格式日志 - 用于日志分析工具
    if ENV == "production":
        logger.add(
            _LOG_DIR / "app_json_{time:YYYY-MM-DD}.log",
            format=JSON_FORMAT,
            level="INFO",
            rotation="00:00",
            retention="14 days",
            compression="zip",
            encoding="utf-8",
            serialize=True,  # 自动序列化为 JSON
        )
    
    # 日志系统初始化完成（静默）


# loguru 不认标准库的 exc_info kwarg：它会被原样塞进 record["extra"]，
# 异常堆栈就此静默丢失。全仓 66 处 logger.error(..., exc_info=True) 都经
# get_logger 拿到 logger，所以在这一处收口翻译，调用点一律不动。
_LOG_METHODS = frozenset(
    {"trace", "debug", "info", "warn", "warning", "error", "exception", "critical", "fatal", "log"}
)


class _ExcInfoLogger:
    """薄代理：把 stdlib 的 exc_info 写法翻译成 loguru 的 opt(exception=...)。

    语义与标准库对齐 —— exc_info=True 用当前 except 上下文，
    exc_info=<异常实例> 用那个实例。其余属性透传；
    bind()/opt() 这类返回新 logger 的方法继续用代理包一层，链式调用不脱壳。
    """

    __slots__ = ("_logger",)

    def __init__(self, logger):
        self._logger = logger

    def __getattr__(self, name):
        attr = getattr(self._logger, name)

        if name in _LOG_METHODS and callable(attr):
            def _log(*args, **kwargs):
                info = kwargs.pop("exc_info", None)
                # depth=1：代理自己那一帧不能算进调用点。少了它，日志里的
                # {function}:{line} 会全变成 "logging_config:_log:165" ——
                # 修 exc_info 却把定位能力弄丢，是拿一个可观测性缺陷换另一个。
                #
                # ⚠️ 必须**一次** opt() 把两个选项一起给：opt() 不累加，
                # `.opt(depth=1).opt(exception=True)` 会把 depth 顶回 0（实测过）。
                opts = {"depth": 1}
                if info:
                    opts["exception"] = info if isinstance(info, BaseException) else True
                return getattr(self._logger.opt(**opts), name)(*args, **kwargs)

            return _log

        if callable(attr):
            @functools.wraps(attr)
            def _passthrough(*args, **kwargs):
                out = attr(*args, **kwargs)
                return _ExcInfoLogger(out) if isinstance(out, type(self._logger)) else out

            return _passthrough

        return attr


def get_logger(name: str = None):
    """
    获取 logger 实例
    
    Args:
        name: logger 名称，通常使用 __name__
        
    Returns:
        logger 实例（支持 stdlib 的 exc_info=True 写法，见 _ExcInfoLogger）
        
    使用示例：
        from app.core.logging_config import get_logger
        logger = get_logger(__name__)
        logger.info("这是一条日志")
        logger.error(f"失败了: {e}", exc_info=True)  # 会带完整堆栈
    """
    bound = logger.bind(name=name) if name else logger
    return _ExcInfoLogger(bound)


# 拦截标准库 logging 的日志
class InterceptHandler:
    """
    拦截标准库 logging 的日志，转发到 loguru
    用于捕获第三方库（如 uvicorn）的日志
    """
    
    def emit(self, record):
        # 获取对应的 loguru level
        try:
            level = logger.level(record.levelname).name
        except ValueError:
            level = record.levelno
        
        # 查找调用者
        frame, depth = sys._getframe(6), 6
        while frame and frame.f_code.co_filename == __file__:
            frame = frame.f_back
            depth += 1
        
        logger.opt(depth=depth, exception=record.exc_info).log(
            level, record.getMessage()
        )


def setup_uvicorn_logging():
    """配置 uvicorn 日志，使其使用 loguru"""
    import logging
    
    # 拦截 uvicorn 的日志
    logging.getLogger("uvicorn").handlers = [InterceptHandler()]
    logging.getLogger("uvicorn.access").handlers = [InterceptHandler()]
    logging.getLogger("uvicorn.error").handlers = [InterceptHandler()]
    
    # 设置日志级别
    logging.getLogger("uvicorn").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.access").setLevel(logging.WARNING)
    logging.getLogger("uvicorn.error").setLevel(logging.WARNING)
    
    # 过滤第三方库的警告
    logging.getLogger("wechatpay").setLevel(logging.ERROR)
    logging.getLogger("alipay").setLevel(logging.ERROR)


# 导出常用的日志方法（可选，方便直接导入）
debug = logger.debug
info = logger.info
warning = logger.warning
error = logger.error
critical = logger.critical
exception = logger.exception  # 自动记录异常堆栈

