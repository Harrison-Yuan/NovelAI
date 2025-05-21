# AINovel 后端服务

## 开发环境配置

### 系统要求
- Python 3.12 (推荐)
- SQLite (开发环境)
- PostgreSQL (生产环境)

### 依赖管理

本项目使用 `pg8000` 作为 PostgreSQL 的连接驱动，而不是 `psycopg2-binary`，主要出于以下考虑：
- `pg8000` 是纯 Python 实现，无需编译，兼容性更好
- 在 M1/M2/M4 等 Apple Silicon 芯片上更容易安装
- 在 Windows/macOS/Linux 上表现一致

### 环境变量

设置 `.env` 文件：

```
ENV=development    # development 或 production
DATABASE_URL=postgresql+pg8000://username:password@host:port/database  # 生产环境使用
PORT=8080          # API 服务端口
```

### 虚拟环境设置

```bash
# 创建虚拟环境
python -m venv venv

# 激活虚拟环境
# Windows
venv\Scripts\activate
# macOS/Linux
source venv/bin/activate

# 安装依赖
pip install -r requirements.txt

# 启动服务
python run.py
```

## 开发注意事项

### 依赖兼容性

在 M4 芯片和其他新型硬件上，某些涉及原生编译的 Python 包会导致安装问题。请遵循以下原则：

1. **优先使用纯 Python 实现**：
   - 选择纯 Python 实现的库，如 `pg8000` 而非 `psycopg2-binary`

2. **避免版本锁定**：
   - 对于快速迭代的库，如 `greenlet`，不要锁定具体版本，使用 `>=x.y.z` 格式

3. **数据库连接**：
   - 开发时默认使用 SQLite
   - 生产环境使用 PostgreSQL + pg8000

4. **Python 版本兼容**：
   - 目前最稳定的版本是 Python 3.12
   - 如果遇到兼容性问题，检查 requirements.txt 中的版本约束

### 常见问题解决

1. **SQLAlchemy 相关错误**：
   - 检查数据库连接字符串格式
   - 确保数据库用户权限正确

2. **依赖安装失败**：
   - 升级 pip: `pip install --upgrade pip`
   - 对于难以安装的库，寻找替代品或预编译的轮子

3. **FastAPI 路由错误**：
   - 确保导入的模块存在
   - 检查路由注册顺序

4. **pydantic 错误**：
   - 确保 pydantic 和 pydantic-core 版本兼容
   - Python 3.12+ 建议使用 pydantic 2.x 版本

## API 访问

默认访问地址：http://localhost:8080

- API 文档：http://localhost:8080/docs
- 健康检查：http://localhost:8080/ping
- 数据库测试：http://localhost:8080/db-test

## MinIO存储服务

本项目集成了MinIO对象存储服务，用于存储和管理与小说创作相关的文件，如参考图片、素材资料等。

### 配置方法

1. 复制`.env.example`为`.env`并配置MinIO参数：
   ```
   AINOVEL_MINIO_ENDPOINT=img.cosvast.cn
   AINOVEL_MINIO_PORT=9000
   AINOVEL_MINIO_ACCESS_KEY=harrison
   AINOVEL_MINIO_SECRET_KEY=您的密码
   AINOVEL_MINIO_SECURE=True
   AINOVEL_MINIO_PUBLIC_BUCKET=ainovel-public
   AINOVEL_MINIO_PRIVATE_BUCKET=ainovel-private
   ```

2. 确保安装了依赖：
   ```bash
   pip install minio==7.2.15 python-dotenv==1.1.0
   ```

详细说明请参考 [README.MinIO.md](README.MinIO.md) 