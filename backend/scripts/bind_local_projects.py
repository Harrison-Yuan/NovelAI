"""绑定本地作品到当前账号（harrison / user_id=2）

按现有 bind_local_project 逻辑执行：
1. 迷踪谍影txt下载 (740a3239) — 原误绑到 user_id=6（测试账号）→ 迁移到 user_id=2
2. 《吞噬星空》 (45e56e01) — 无绑定 → 新建绑定到 user_id=2

保持幂等：已存在绑定则只更新元数据与 last_opened_at。
"""
from datetime import datetime

from app.db.session import SessionLocal
from app.models import UserLocalProject

USER_ID = 2  # harrison / ybqin7777@gmail.com（当前登录账号，localStorage 确认）

PROJECTS = [
    {
        "project_path": "/Users/harrison/Documents/NovelAI/迷踪谍影txt下载",
        "work_id": "740a3239",
        "work_name": "迷踪谍影txt下载",
    },
    {
        "project_path": "/Users/harrison/Documents/NovelAI/《吞噬星空》 _qinkan.net",
        "work_id": "45e56e01",
        "work_name": "《吞噬星空》",
    },
]


def main():
    db = SessionLocal()
    try:
        # 1. 迁移误绑记录：迷踪谍影从 user_id=6 → user_id=2
        misplaced = db.query(UserLocalProject).filter(
            UserLocalProject.work_id == "740a3239",
            UserLocalProject.user_id != USER_ID,
        ).all()
        for b in misplaced:
            print(f"迁移: user_id={b.user_id} → {USER_ID} ({b.work_name})")
            b.user_id = USER_ID
            b.work_name = "迷踪谍影txt下载"
            b.last_opened_at = datetime.utcnow()

        # 2. 幂等绑定两个项目到 user_id=2
        for p in PROJECTS:
            binding = db.query(UserLocalProject).filter(
                UserLocalProject.user_id == USER_ID,
                UserLocalProject.project_path == p["project_path"],
            ).first()
            if binding:
                binding.work_id = p["work_id"]
                binding.work_name = p["work_name"]
                binding.last_opened_at = datetime.utcnow()
                print(f"更新: {p['work_name']}（已存在绑定）")
            else:
                db.add(UserLocalProject(
                    user_id=USER_ID,
                    project_path=p["project_path"],
                    work_id=p["work_id"],
                    work_name=p["work_name"],
                    last_opened_at=datetime.utcnow(),
                ))
                print(f"绑定: {p['work_name']}")

        db.commit()

        # 3. 验证
        bindings = db.query(UserLocalProject).filter(
            UserLocalProject.user_id == USER_ID
        ).all()
        print(f"\n✅ user_id={USER_ID} 最终绑定 {len(bindings)} 个本地项目:")
        for b in bindings:
            print(f"  - {b.work_name} (work_id={b.work_id})")
            print(f"    path: {b.project_path}")
    finally:
        db.close()


if __name__ == "__main__":
    main()
