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
