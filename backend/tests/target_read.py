"""判据的**地基**：读不到靶子要红，不许 skip（v6.3 尾巴上测试审计改的那一族）。

产地：本轮审计数出来的 15 处 `if not path.exists(): pytest.skip(...)`——
`test_outline_view.py` 5 处、`test_frontend_bible_routes.py` 5 处、`test_outline_canvas.py`
1 处 `_skip_if_absent`（被整个文件复用）、`test_transcript_projection.py` 2 处、
`test_punctuation_boundary.py` 1 处。那些 skip 的理由都写着"这条 skip 不是通过"，
**话是对的，形状是错的**：

· 条件不是"那台机器没有这个前提"，而是"**仓里这个路径在不在**"——它今天恒假，
  所以本机从不触发；而它真正会触发的第一天，恰恰是前端改名/搬目录的那天。
· 那一天到来时，30+ 条判据**集体变成 skip**，读数里只多一个计数器；套件照样念"全绿"。
  这正是本口第十次真跑刚吃过的那种账：`11 skipped` 而"判不了"那一栏一次也没出现——
  判不了要**自己说出来**才算数，而 skip 在默认 `-q` 下连一行文本都不产生。

⇒ 所以这一族不在每条测试里各自"skip 得诚实"，而是收成一处硬规矩：
  **判据不许读一个不存在的靶子**（`扫描面为空不算通过` 的测试侧对应物）。
  红话里给出路只有两种，且都要当场选：跟到新名字，或者连判据一起撤并记进 checklist。

为什么不放 `conftest.py`：那个文件由 pytest 以 `conftest` 为名导入，测试里再
`from tests.conftest import …` 会把它**执行第二遍**，而它模块级第一件干的事就是
`mkdtemp()` 并显式覆盖 `USER_DATA_DIR`——第二遍会把会话隔离换成另一个目录。
地基文件不许被当工具文件 import（这个坑留在这里，别再踩）。
"""

from pathlib import Path

__all__ = ["require_frontend_text", "require_frontend_dir"]


def _missing(path: Path, what: str, want: str) -> AssertionError:
    return AssertionError(
        f"{what} 的靶子读不到：{path}（{want}）\n"
        "⇒ 这一族的判据今天**什么都没看**。射程空了不许念成通过，也不许用 skip 混过去：\n"
        "   skip 在 `-q` 下连一行读数都不产生，等它真触发（改名/搬目录）时，\n"
        "   一片判据集体失声而套件照念绿——那种安静比一次红贵得多。\n"
        "两种出路必须当场选一种：\n"
        "  ① 那个文件/目录改名或搬走 ⇒ 把判据指针跟到新位置（判据正文不许顺手放宽）；\n"
        "  ② 那块功能整块撤掉 ⇒ 连同这条判据一起撤，并在 docs/launch-checklist.md 记一笔为什么撤。"
    )


def require_frontend_text(path: Path, what: str) -> str:
    """读一份前端/官网源码；文件不在 ⇒ **红**（并给出那两种出路）。"""
    if not path.is_file():
        raise _missing(path, what, "要一个文件")
    return path.read_text(encoding="utf-8")


def require_frontend_dir(path: Path, what: str) -> Path:
    """整棵前端树同理：目录不在 ⇒ **红**，不是"这台机器只有后端"的 skip。

    ⚠️ 这一格特别要红：仓是**单仓三面**（backend + 两个前端），门禁四步里有两步就在那两棵前端树上，
    镜像推出去的 813 个文件也含它们。"后端单独检出所以跳过对账"不是本仓支持的形状——
    把它写成 skip，等于用一条不存在的开发形态给判据开后门。
    （2026-11-19 官网构建那一格随桌面交付剥离撤掉，那"两步"从此都在 `frontend-electron` 一棵树上；
    这一族仍要红，因为**读**官网源码的判据一条没少，只是不再**构建**它。）
    """
    if not path.is_dir():
        raise _missing(path, what, "要一个目录")
    return path
