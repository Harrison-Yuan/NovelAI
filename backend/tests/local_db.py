"""测试用的**一个真 session** 产地：本地库那两张表（`users` / `user_local_projects`）。

为什么需要一个产地（而不是继续写 `db=None`）：
`921a7144e`（本地形态未登录也绑定作品）之后，`/create`、`/open`、`/import-txt`、`/list`
在"未登录"这一支上**会碰数据库**——它要把作品落到镜像用户名下。而 `db=None` 是这个测试目录里
25 处的既有写法，它表达的是一句从来没写出来的话："这个端点不碰 db"。那句话以前成立，
现在不成立，所以它只能作为**一种被点名的形状**存在（见
`test_binding_failure_does_not_break_the_entry_points`），不能继续当默认值。

为什么放在独立模块而不是 `conftest.py`：与 `tests/target_read.py` 同一个坑——pytest 已经把
`conftest` 以 `conftest` 为名执行过一遍，再从别的模块名 import 它会把那份 `mkdtemp()`
重跑一次并把 `USER_DATA_DIR` 指到另一个目录（现场：所有往用户数据目录写的测试一起变红）。

库用 `StaticPool` 的内存 sqlite：同一个测试里 create 与 list 必须看见**同一份**绑定，
而 `tmp_path` 是每个测试一个 ⇒ 每次调用 `local_db()` 都是一座新库，互不污染。
"""

from __future__ import annotations

from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.api.deps import LOCAL_USER_EMAIL
from app.models import Base, User, UserLocalProject

_TABLES = [User.__table__, UserLocalProject.__table__]


def local_db() -> Session:
    """一座只建了那两张表的内存库会话（调用方不必在乎落点文件）。"""
    engine = create_engine(
        "sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool
    )
    Base.metadata.create_all(engine, tables=_TABLES)
    return sessionmaker(bind=engine)()


def mirror_user(db: Session):
    """镜像用户现在在不在库里（本地形态下它由 `ensure_local_user` 现场建出来）。"""
    return db.query(User).filter(User.email == LOCAL_USER_EMAIL).first()


def bindings_of(db: Session, user_id: int) -> list:
    return [(row.project_path, row.work_id, row.work_name)
            for row in db.query(UserLocalProject).filter(
                UserLocalProject.user_id == user_id).all()]
