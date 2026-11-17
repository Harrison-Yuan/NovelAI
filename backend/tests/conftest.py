"""测试会话的前置隔离。

必须在任何 app.* 模块被导入之前生效：app.core.settings 在 import 时就把
USER_DATA_DIR 定成了模块级常量（PROJECTS_ROOT / 各类索引目录都从它派生），
之后再改环境变量已经来不及。

不做这件事的后果是实测过的：导入 app.services.project.project_context 会触发
ProjectContext 单例的 _restore_last_project()，它会打开机器上"真正在写的那部作品"、
启动文件监听、往 ~/.novelai/projects/<作品>/.novelai/agent/events/ 追加事件。
一次单元测试跑完，用户的真实作品多了几条日志。
"""

import os
import tempfile

import pytest

_USER_DATA_DIR = tempfile.mkdtemp(prefix="novelai-tests-")
os.environ.setdefault("USER_DATA_DIR", _USER_DATA_DIR)
# settings 读的是环境变量；显式覆盖一次，避免继承到一个指向真实目录的残值
os.environ["USER_DATA_DIR"] = _USER_DATA_DIR


@pytest.fixture(autouse=True)
def isolated_model_config(tmp_path, monkeypatch):
    """每条测试都有**自己那份**模型配置目录（`USER_DATA_DIR/model_config.json` 的家）。

    两件事都必须由夹具保证，而不是靠"机器上恰好没有这个文件"：
    ① 某条测试写了 key，不能漏给下一条——否则"缺 key 必抛"那一类判据会随运行顺序变绿变红；
    ② 不能读到开发机上真实的那一把 key（本项目反复清理的病灶就是**测试把开发机的配置当前提**，
       `test_run_context.py` 那条真发过一次厂商请求的就是它）。
    """
    from app.core import model_config

    monkeypatch.setattr(model_config, "USER_DATA_DIR", str(tmp_path))


#: Windows 系统定时器 tick ≈15.625 ms —— 那台机器上 `datetime.now()` 的真实刷新粒度。
_WINDOWS_TICK_US = 15_625


@pytest.fixture
def windows_tick_clock(monkeypatch):
    """把**另一台机器的钟**搬进本机判一次：`datetime.now()` 换成 Windows runner 那个粗钟。

    为什么需要一个夹具：本机的钟是 ns 级，"µs 时间戳当身份"这类承诺在这里**永远不会红**
    （`%f` 那六位是格式，不是分辨率）。第七次真跑（Windows runner）一次念回两条这样的红：

        assert 200 == 2000                              # `new_session_id` 发 2000 个号只有 200 个不同
        AssertionError: ['characters_20261116_092028_…  # 基线撞名长出第二种名字，名额数出 1 份而不是 10 份

    这个夹具把读数**量化到 tick**：同一 tick 内的连续读数返回同一个值，正是那两条红的产地。
    用法是双向的 —— 调用方先拿它证明"这把钟真的粗"（假钟若没变粗，判据就是在量一个空集），
    再用它证明接上唯一产地之后不撞。返回的是那个假钟类本身。

    ⚠️ 换的是各模块里 `datetime` **这个名字**，不是在 `clock` 里留一个 `_wall_now()` 读数口。
    我第一版写的就是那个缝，然后拿它做了变异实测：把 `storage.py` 换回第七次真跑之前那行
    裸 `datetime.now().strftime(...)`，判据**照样绿** —— 因为缝只糊得住修好之后那条路，
    回退的代码根本不经过它。封条能被"改回原来的写法"打红，才叫在守那件事。
    所以这里逐个换掉读墙上钟的那三个模块的名字；`raising=True`（默认）是有意的：
    哪天它们不 import `datetime` 了，这里要当场报错，不许静默不换、退化成恒过。
    """
    from datetime import datetime

    from app.core import clock
    from app.langgraph_agent import event_log
    from app.services.world_bible import storage as world_bible_storage

    real_now = datetime.now

    class CoarseDatetime(datetime):
        """同一 tick 内每次 `now()` 都给出同一个读数的钟。"""

        @classmethod
        def now(cls, tz=None):
            dt = real_now()
            return cls(dt.year, dt.month, dt.day, dt.hour, dt.minute, dt.second,
                       dt.microsecond // _WINDOWS_TICK_US * _WINDOWS_TICK_US)

    for module in (clock, event_log, world_bible_storage):
        monkeypatch.setattr(module, "datetime", CoarseDatetime)
    # 发号状态归零：不许依赖"上一个测试恰好没在同一 tick 里发过号"
    monkeypatch.setattr(clock, "_LAST_STAMP", None)
    return CoarseDatetime

# ⚠️ 判据的"读不到靶子就红"那一族**不放这里**，放在 `tests/target_read.py`。
# 理由不是风格：conftest 由 pytest 以 `conftest` 为名导入，测试里再 `from tests.conftest import …`
# 会让这个文件**被执行第二遍**——而它模块级干的第一件事就是 `mkdtemp()` 并**显式覆盖**
# `USER_DATA_DIR`（见文件头那三行）。第二遍会把会话隔离换成另一个目录，
# 于是"每条测试都碰不到作者真作品"这句话只在其中一半成立。共享工具挪出去即可，
# 这一个坑值得留字：地基文件不许被当工具文件 import。
