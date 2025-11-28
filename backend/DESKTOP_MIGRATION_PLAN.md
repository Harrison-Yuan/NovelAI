# 桌面端本地化改造计划

## 📋 改造目标

将当前的服务器架构改造为桌面端本地架构：
- 数据库：PostgreSQL → SQLite
- 数据存储：服务器目录 → 用户本地目录
- 用户系统：多用户 → 单用户（可选多账号）
- 部署方式：独立服务器 → Electron 内嵌

---

## 🔧 改造步骤

### 阶段1：数据库本地化（核心）

#### 1.1 修改数据库配置

**文件：** `app/core/settings.py`

```python
# 当前（PostgreSQL）
DATABASE_URL = settings.get(
    "AINOVEL_DATABASE_URL",
    f"postgresql://{POSTGRES_USER}:{POSTGRES_PASSWORD}@{POSTGRES_SERVER}:{POSTGRES_PORT}/{POSTGRES_DB}",
    str
)

# 改为（SQLite）
import os
from pathlib import Path

# 获取用户数据目录
def get_user_data_dir():
    """获取用户数据目录（跨平台）"""
    if os.name == 'nt':  # Windows
        base_dir = os.environ.get('APPDATA')
    elif os.name == 'posix':  # macOS/Linux
        base_dir = os.path.expanduser('~')
    else:
        base_dir = os.path.expanduser('~')
    
    data_dir = os.path.join(base_dir, '.novelai')
    os.makedirs(data_dir, exist_ok=True)
    return data_dir

USER_DATA_DIR = get_user_data_dir()
DATABASE_PATH = os.path.join(USER_DATA_DIR, 'novelai.db')

# SQLite 数据库 URL
DATABASE_URL = f"sqlite:///{DATABASE_PATH}"
DATABASE_TYPE = "sqlite"
```

#### 1.2 修改数据库引擎配置

**文件：** `app/db/session.py`

```python
# 当前
engine_kwargs = {
    "pool_size": 10,
    "max_overflow": 20,
    "pool_pre_ping": True,
    "pool_recycle": 3600,
    "echo": False,
}

# 改为（SQLite 优化）
if DATABASE_TYPE == "sqlite":
    engine_kwargs = {
        "connect_args": {"check_same_thread": False},  # 允许多线程
        "poolclass": StaticPool,  # 使用静态连接池
        "echo": False,
    }
else:
    # PostgreSQL 配置保持不变（用于开发/测试）
    engine_kwargs = {
        "pool_size": 10,
        "max_overflow": 20,
        "pool_pre_ping": True,
        "pool_recycle": 3600,
        "echo": False,
    }
```

#### 1.3 数据迁移

**创建迁移脚本：** `scripts/migrate_to_sqlite.py`

```python
"""
PostgreSQL → SQLite 数据迁移脚本
"""
import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from app.models import Base, Work, Chapter, Character, etc.

# 源数据库（PostgreSQL）
SOURCE_URL = "postgresql://user:pass@localhost:5432/ainovel"
source_engine = create_engine(SOURCE_URL)
SourceSession = sessionmaker(bind=source_engine)

# 目标数据库（SQLite）
TARGET_URL = "sqlite:///./data/novelai.db"
target_engine = create_engine(TARGET_URL)
TargetSession = sessionmaker(bind=target_engine)

# 创建表
Base.metadata.create_all(target_engine)

# 迁移数据
def migrate_data():
    source_db = SourceSession()
    target_db = TargetSession()
    
    try:
        # 迁移作品
        works = source_db.query(Work).all()
        for work in works:
            target_db.merge(work)
        
        # 迁移章节
        chapters = source_db.query(Chapter).all()
        for chapter in chapters:
            target_db.merge(chapter)
        
        # ... 迁移其他表
        
        target_db.commit()
        print(f"✅ 迁移完成：{len(works)} 个作品，{len(chapters)} 个章节")
        
    except Exception as e:
        target_db.rollback()
        print(f"❌ 迁移失败: {e}")
    finally:
        source_db.close()
        target_db.close()

if __name__ == "__main__":
    migrate_data()
```

---

### 阶段2：索引数据本地化

#### 2.1 修改 Faiss 索引路径

**文件：** `app/services/search/faiss_local_search.py`

```python
# 当前
def __init__(self, index_dir: str = "./data/faiss"):
    self.index_dir = index_dir

# 改为
from app.core.settings import USER_DATA_DIR

def __init__(self, index_dir: str = None):
    if index_dir is None:
        index_dir = os.path.join(USER_DATA_DIR, "index", "faiss")
    self.index_dir = index_dir
    os.makedirs(self.index_dir, exist_ok=True)
```

#### 2.2 修改所有索引服务的路径

需要修改的文件：
- `character_index_service.py`
- `worldbuilding_index_service.py`
- `character_relationship_index_service.py`
- `bm25_search.py`

统一使用 `USER_DATA_DIR` 作为基础路径。

---

### 阶段3：简化用户系统

#### 3.1 单用户模式（可选）

**方案A：完全移除用户系统**
```python
# 所有查询移除 user_id 过滤
# 当前
chapters = db.query(Chapter).filter(
    Chapter.work_id == work_id,
    Chapter.user_id == user_id  # 移除这行
).all()

# 改为
chapters = db.query(Chapter).filter(
    Chapter.work_id == work_id
).all()
```

**方案B：本地多账号切换（推荐）**
```python
# 保留 user_id，但改为本地账号
# 前端选择账号 → 设置当前 user_id → 所有操作使用该 user_id

# 添加账号管理
class LocalAccount:
    def __init__(self, username: str):
        self.username = username
        self.user_id = self._get_or_create_user_id(username)
    
    def _get_or_create_user_id(self, username: str) -> int:
        # 从本地配置文件获取或创建
        pass
```

---

### 阶段4：Electron 集成

#### 4.1 创建后端启动脚本

**文件：** `electron/backend-manager.js`

```javascript
const { spawn } = require('child_process');
const path = require('path');
const { app } = require('electron');

class BackendManager {
  constructor() {
    this.process = null;
    this.port = 8888;
  }

  start() {
    // Python 可执行文件路径
    const pythonPath = this.getPythonPath();
    
    // 后端代码路径
    const backendPath = path.join(app.getAppPath(), 'backend');
    
    // 启动 FastAPI
    this.process = spawn(pythonPath, [
      '-m', 'uvicorn',
      'app.main:app',
      '--host', '127.0.0.1',
      '--port', this.port.toString(),
      '--log-level', 'warning'
    ], {
      cwd: backendPath,
      env: {
        ...process.env,
        PYTHONUNBUFFERED: '1'
      }
    });

    this.process.stdout.on('data', (data) => {
      console.log(`[Backend] ${data}`);
    });

    this.process.stderr.on('data', (data) => {
      console.error(`[Backend Error] ${data}`);
    });

    console.log(`✅ 后端服务已启动: http://127.0.0.1:${this.port}`);
  }

  stop() {
    if (this.process) {
      this.process.kill();
      console.log('✅ 后端服务已停止');
    }
  }

  getPythonPath() {
    // 根据平台返回 Python 路径
    if (process.platform === 'win32') {
      return path.join(app.getAppPath(), 'backend', 'python', 'python.exe');
    } else {
      return path.join(app.getAppPath(), 'backend', 'python', 'bin', 'python3');
    }
  }
}

module.exports = BackendManager;
```

#### 4.2 修改 Electron main.js

```javascript
const { app, BrowserWindow } = require('electron');
const BackendManager = require('./backend-manager');

const backendManager = new BackendManager();

app.on('ready', async () => {
  // 启动后端
  backendManager.start();
  
  // 等待后端启动
  await new Promise(resolve => setTimeout(resolve, 3000));
  
  // 创建窗口
  const mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    webPreferences: {
      nodeIntegration: true,
      contextIsolation: false
    }
  });

  mainWindow.loadURL('http://localhost:5173');
});

app.on('before-quit', () => {
  // 停止后端
  backendManager.stop();
});
```

---

### 阶段5：打包配置

#### 5.1 打包 Python 环境

使用 PyInstaller 或 Nuitka 打包 Python 环境：

```bash
# 安装 PyInstaller
pip install pyinstaller

# 打包后端
pyinstaller --onefile \
  --add-data "app:app" \
  --hidden-import uvicorn \
  --hidden-import fastapi \
  app/main.py
```

#### 5.2 Electron Builder 配置

**文件：** `electron-builder.yml`

```yaml
appId: com.novelai.app
productName: NovelAI
directories:
  output: dist
  buildResources: build

files:
  - "**/*"
  - "!**/*.ts"
  - "backend/**/*"  # 包含后端代码

extraResources:
  - from: "backend/dist"
    to: "backend"
  - from: "backend/python"
    to: "backend/python"

mac:
  target: dmg
  category: public.app-category.productivity

win:
  target: nsis

linux:
  target: AppImage
```

---

## 📊 改造对比

| 项目 | 改造前 | 改造后 |
|------|--------|--------|
| 数据库 | PostgreSQL（服务器） | SQLite（本地文件） |
| 数据位置 | 服务器目录 | 用户数据目录 |
| 索引存储 | 服务器 ./data | ~/.novelai/index |
| 用户系统 | 多用户（JWT） | 单用户/本地账号 |
| 部署方式 | 独立服务器 | Electron 内嵌 |
| 离线功能 | 不支持 | 完全支持 |
| 数据隐私 | 存储在服务器 | 完全本地 |

---

## ✅ 改造检查清单

### 数据库
- [ ] 修改 `settings.py` 数据库配置
- [ ] 修改 `session.py` 引擎配置
- [ ] 创建数据迁移脚本
- [ ] 测试 SQLite 数据库功能

### 索引
- [ ] 修改 Faiss 索引路径
- [ ] 修改 BM25 索引路径
- [ ] 修改所有索引服务路径
- [ ] 测试索引功能

### 用户系统
- [ ] 决定使用单用户还是多账号
- [ ] 修改用户验证逻辑
- [ ] 简化或移除 JWT 认证
- [ ] 测试用户功能

### Electron 集成
- [ ] 创建后端管理器
- [ ] 修改 main.js
- [ ] 配置打包脚本
- [ ] 测试启动和关闭

### 打包
- [ ] 打包 Python 环境
- [ ] 配置 Electron Builder
- [ ] 测试各平台打包
- [ ] 测试安装和运行

---

## 🚀 实施顺序

1. **第一周：数据库本地化**
   - 修改配置
   - 创建迁移脚本
   - 测试功能

2. **第二周：索引本地化**
   - 修改路径配置
   - 测试索引功能

3. **第三周：Electron 集成**
   - 创建后端管理器
   - 测试集成

4. **第四周：打包和测试**
   - 配置打包
   - 全面测试

---

## ⚠️ 注意事项

1. **数据备份**
   - 改造前备份所有数据
   - 测试数据迁移脚本

2. **兼容性**
   - SQLite 不支持某些 PostgreSQL 特性
   - 需要修改部分 SQL 查询

3. **性能**
   - SQLite 并发性能较低
   - 需要优化查询和索引

4. **用户数据目录**
   - 确保有写权限
   - 处理路径中的特殊字符

5. **跨平台**
   - 测试 Windows、macOS、Linux
   - 处理路径分隔符差异
