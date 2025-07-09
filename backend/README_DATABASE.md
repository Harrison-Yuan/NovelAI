# 数据库配置指南

本项目支持SQLite（开发环境）和PostgreSQL（生产环境）的动态切换，通过环境变量进行配置。

## 配置方式

### 方式1: 通过数据库类型自动配置（推荐）

设置数据库类型，系统会自动构建对应的连接URL：

```bash
# SQLite（开发环境，默认）
export AINOVEL_DATABASE_TYPE=sqlite
export AINOVEL_SQLITE_DB_PATH="./sqlite_db.db"

# PostgreSQL（生产环境）
export AINOVEL_DATABASE_TYPE=postgresql
export AINOVEL_POSTGRES_SERVER="localhost"
export AINOVEL_POSTGRES_USER="ainovel"
export AINOVEL_POSTGRES_PASSWORD="password"
export AINOVEL_POSTGRES_DB="ainovel"
export AINOVEL_POSTGRES_PORT=5432
```

### 方式2: 直接指定数据库URL（优先级最高）

如果设置了`AINOVEL_DATABASE_URL`，将直接使用该URL，忽略其他配置：

```bash
# SQLite
export AINOVEL_DATABASE_URL="sqlite:///./sqlite_db.db"

# PostgreSQL
export AINOVEL_DATABASE_URL="postgresql://user:password@localhost:5432/ainovel"
```

## 环境配置示例

### 开发环境 (.env)

```bash
# 开发环境 - 使用SQLite
ENV=development
AINOVEL_DATABASE_TYPE=sqlite
AINOVEL_SQLITE_DB_PATH="./sqlite_db.db"
```

### 生产环境

```bash
# 生产环境 - 使用PostgreSQL
ENV=production
AINOVEL_DATABASE_TYPE=postgresql
AINOVEL_POSTGRES_SERVER="prod-db-server.com"
AINOVEL_POSTGRES_USER="ainovel_prod"
AINOVEL_POSTGRES_PASSWORD="secure_production_password"
AINOVEL_POSTGRES_DB="ainovel_production"
AINOVEL_POSTGRES_PORT=5432

# 或者直接使用URL
# AINOVEL_DATABASE_URL="postgresql://ainovel_prod:secure_password@prod-db-server.com:5432/ainovel_production"
```

### Docker环境

```bash
# Docker Compose - PostgreSQL服务
AINOVEL_DATABASE_TYPE=postgresql
AINOVEL_POSTGRES_SERVER=postgres
AINOVEL_POSTGRES_USER=ainovel
AINOVEL_POSTGRES_PASSWORD=ainovel_password
AINOVEL_POSTGRES_DB=ainovel
AINOVEL_POSTGRES_PORT=5432
```

## 数据库驱动

项目已在`requirements.txt`中包含了必要的数据库驱动：

- **SQLite**: 内置于Python，无需额外安装
- **PostgreSQL**: `psycopg2-binary` (Linux/macOS) 或 `psycopg2` (Windows)

## 连接池配置

### SQLite配置
- `check_same_thread=False`: 允许多线程访问

### PostgreSQL配置
- `pool_size=10`: 连接池大小
- `pool_recycle=3600`: 连接回收时间(1小时)
- `pool_pre_ping=True`: 连接前ping测试

## 数据库迁移

项目使用Alembic进行数据库迁移，支持SQLite和PostgreSQL：

```bash
# 生成迁移文件
python -m alembic revision --autogenerate -m "description"

# 应用迁移
python -m alembic upgrade head

# 回滚迁移
python -m alembic downgrade -1
```

## ORM强制使用

项目**强制使用SQLAlchemy ORM**进行所有数据库操作：

✅ **正确做法 - 使用ORM**:
```python
# 查询
works = session.query(Work).filter(Work.user_id == user_id).all()

# 创建
work = Work(work_name="测试", novel_genre="科幻", writing_style="第一人称", user_id=1)
session.add(work)
session.commit()

# 更新
work.work_name = "新名称"
session.commit()

# 删除
session.delete(work)
session.commit()
```

❌ **禁止做法 - 原生SQL**:
```python
# 不要使用
session.execute(text("SELECT * FROM works WHERE user_id = :user_id"), {"user_id": user_id})
```

## 测试数据库配置

使用提供的测试脚本验证配置：

```bash
cd backend
python test_db_config.py
```

该脚本会：
1. 验证环境变量配置
2. 测试数据库连接
3. 检查表结构
4. 验证ORM操作

## 环境切换示例

### 本地开发
```bash
# 使用SQLite
export AINOVEL_DATABASE_TYPE=sqlite
python run.py
```

### 生产部署
```bash
# 使用PostgreSQL
export AINOVEL_DATABASE_TYPE=postgresql
export AINOVEL_POSTGRES_SERVER="prod-server"
export AINOVEL_POSTGRES_USER="prod_user"
export AINOVEL_POSTGRES_PASSWORD="prod_password"
export AINOVEL_POSTGRES_DB="ainovel_prod"
python run.py
```

## 安全注意事项

1. **生产环境密码**: 使用强密码，不要在代码中硬编码
2. **连接加密**: 生产环境使用SSL连接
3. **权限控制**: 数据库用户只授予必要权限
4. **备份策略**: 定期备份生产数据库

## 故障排除

### 常见问题

1. **连接被拒绝**
   - 检查数据库服务是否启动
   - 检查网络连接和防火墙设置

2. **认证失败**
   - 验证用户名密码是否正确
   - 检查用户是否有访问权限

3. **表不存在**
   - 运行数据库迁移: `python -m alembic upgrade head`

4. **SQLite文件权限**
   - 确保应用有读写权限
   - 检查文件路径是否正确

### 调试方法

1. **启用SQL日志**:
   ```python
   # 在session.py中设置
   engine = create_engine(DATABASE_URL, echo=True)
   ```

2. **运行测试脚本**:
   ```bash
   python test_db_config.py
   ```

3. **检查环境变量**:
   ```bash
   env | grep AINOVEL
   ``` 