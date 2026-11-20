# `backend/scripts/` 目录说明

这一页只写**今天真实存在**的东西。清单是 2026-11-02 从目录里现拉的（`ls backend/scripts/`），
不是抄自记忆 —— 上一版这份 README 整篇在教三个早已不存在的入口，订正过程记在
[docs/impact-surface.md](../../docs/impact-surface.md) §二十一。

## 一、这个目录里有什么

| 文件 | 是什么 | 谁在用 |
|---|---|---|
| [check-services.sh](check-services.sh) | 检查 Docker 基础服务是否起着（容器名 + 端口 + 健康探测） | 手工。它查的 `ainovel-postgres / -minio / -redis / -mailhog / -pgadmin` 五个名字与 [../docker/docker-compose.local.yml](../docker/docker-compose.local.yml) 里声明的 `container_name` 逐个对得上（现跑对账） |
| [build_backend.sh](build_backend.sh) | PyInstaller 打包后端为独立可执行文件（桌面端构建的一环） | 被 [../../scripts/build-electron.sh](../../scripts/build-electron.sh) 调用；它自己把 `PYINSTALLER_CONFIG_DIR` 指到仓内 `.cache/`（默认那个 `~/Library/Application Support/pyinstaller` 在受限环境里不可写，当日实测 `PermissionError`） |
| [report_author_decisions.py](report_author_decisions.py) | 「作者到底点了什么」的读数报告 | 手工（影响面台账那一族要用它取数） |
| [report_craft_loading.py](report_craft_loading.py) | 「动笔之前到底读没读写作规则」的读数报告 | 手工 |
| [gen_license_keys.py](gen_license_keys.py) · [sign_license.py](sign_license.py) | Ed25519 许可密钥对生成 / 给一台设备签离线许可 | **只在运营侧机器上跑**（上线次序第 3 步），不该出现在开发机流程里 |
| [verify_secret_key.py](verify_secret_key.py) | 打印校验 `SECRET_KEY` 是否能正常签验 JWT | 手工排查用 |
| [analyze_trajectory.py](analyze_trajectory.py) | 轨迹分析（Lakeview 轻量版，对齐语义标签那套思路） | 手工 |
| [analyze_yuewen_api.py](analyze_yuewen_api.py) | 用浏览器抓「创作模板」页面的网络请求 | 手工；⚠️ 它依赖 `playwright`，本机环境里没有这个包 ⇒ 现在跑不起来 |
| [evaluate_ai_detection.py](evaluate_ai_detection.py) | AI 检测的评估基准（人类写作 vs AI 续写，算精确率/召回率/F1），样例住 `ai_detection_samples/` | 手工 |
| [rebuild_ln_index.py](rebuild_ln_index.py) | 重建某本书的 Ln 索引（要传项目路径参数） | 手工 |
| [migrate_storage.py](migrate_storage.py) · [migrate_hooks_to_split.py](migrate_hooks_to_split.py) · [migrate_wechat_user.py](migrate_wechat_user.py) | 一次性数据迁移工具（存储目录 / 伏笔拆成两文件 / 旧账号数据并到本地用户） | **已过时的一次性工具**：跑过一次就不该再跑，`migrate_wechat_user.py` 里那个「旧账号」还是另一台机器上的账号 |

## 二、今天怎么起后端（只有一条路）

```bash
cd backend
./start-dev.sh
```

它做的事：检查 `uv` → `uv sync` → 按 `AINOVEL_PORT`（默认 18888）起 `uvicorn app.main:app --reload`
（外加一个嵌入式的认证服务）。

⚠️ 这里曾有一步 `alembic upgrade head`（打印成「📊 执行数据库迁移」），**2026-11-02 撤掉了**。撤的理由：
`alembic_version` 是空表 ⇒ alembic 认为一个迁移都没跑过、要从 `<base>` 全量重放，第一个迁移
`afae0169b433_initial_schema.py:26` 就 `rc=1`（`SQLiteDDLCompiler` 渲染不了 `ColumnComment`），
而当时那句 `if … else` 把失败打印成「可能已是最新」⇒ **每次启动静默失败**；实测在**副本**上做
（`alembic upgrade` 会写库，不许对活库试）。⇒ 这张库的形状由 `app/models` 那份 metadata 决定
（服务启动时 `setup_db()` 的 `create_all`，新增列走它下面那段幂等 ALTER 补列），**不由迁移决定**；
要改表结构请改 metadata，照 `backend/alembic/versions/` 加迁移不会生效。

## 三、基础服务（PostgreSQL / MinIO / Redis / Elasticsearch / Qdrant）住哪

不在本目录，在 [../docker/](../docker/)：

```bash
cd backend/docker
./start-search-services.sh                                    # ES + Qdrant（读 .env.local，模板见 env.local.example）
docker compose -f docker-compose.local.yml up -d              # 全家桶（postgres / minio / redis / mailhog / pgadmin / es / qdrant）
docker compose -f docker-compose.local.yml up -d elasticsearch
cd ../ && ./scripts/check-services.sh                         # 回到这里查状态
```

服务器侧另有 `docker-compose.auth.yml`（`docker/deploy-auth.sh` 用它）与 `docker-compose.prod.yml`；
桌面端今天**不依赖任何 Docker 服务** —— 单人本地形态走 SQLite + 文件，所以上面这些只在服务器部署时才需要。

## 四、历史一句（为什么这一节留着）

⚠️ 本目录曾有 `start_backend.sh` 与 `start-services.sh`，仓根曾有 `docker-compose.services.yml`，另有 `SERVICES_SETUP.md`、`DATABASE_SETUP.md`、`BACKEND_STARTUP.md` 三份文档 —— 它们都在 `489353ed5`「重构后端，新增桌面端」那一次被删了，而这一页直到 2026-11-02 之前还在教它们。
现在起后端请只看第二节那一条路。
