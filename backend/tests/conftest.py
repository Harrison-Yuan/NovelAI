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

_USER_DATA_DIR = tempfile.mkdtemp(prefix="novelai-tests-")
os.environ.setdefault("USER_DATA_DIR", _USER_DATA_DIR)
# settings 读的是环境变量；显式覆盖一次，避免继承到一个指向真实目录的残值
os.environ["USER_DATA_DIR"] = _USER_DATA_DIR
