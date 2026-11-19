"""一次性迁移：把本地库旧账号（user_id=2 harrison）的作品/社区数据迁移到本地用户（user_id=8）

微信登录后本地后端（ENV=development）统一映射为 local@local.dev（id=8），
旧账号数据挂在 id=2，因此迁移到 id=8 后微信扫码即可看到。
"""
import sys

sys.path.insert(0, ".")

from sqlalchemy import text

from app.db.session import engine

OLD, NEW = 2, 8

with engine.begin() as conn:
    for t in [
        "works",
        "user_local_projects",
        "community_posts",
        "community_comments",
        "community_post_likes",
    ]:
        r = conn.execute(
            text(f"UPDATE {t} SET user_id=:new WHERE user_id=:old"),
            {"new": NEW, "old": OLD},
        )
        print(f"{t}: 迁移 {r.rowcount} 行")
    for t in ["characters", "character_categories"]:
        r = conn.execute(
            text(f"UPDATE {t} SET user_id=:new WHERE work_id='45e56e01'"),
            {"new": NEW},
        )
        print(f"{t}: work 45e56e01 关联迁移 {r.rowcount} 行")

print("--- 验证 ---")
with engine.connect() as c:
    for t in [
        "works",
        "user_local_projects",
        "community_posts",
        "community_comments",
        "community_post_likes",
        "characters",
        "character_categories",
    ]:
        n8 = c.execute(text(f"SELECT count(*) FROM {t} WHERE user_id={NEW}")).scalar()
        n2 = c.execute(text(f"SELECT count(*) FROM {t} WHERE user_id={OLD}")).scalar()
        print(f"{t}: user_id=8 -> {n8}, user_id=2 -> {n2}")
