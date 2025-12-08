# Cursor 桌面应用架构深度分析

## 🎯 Cursor 项目概述

**Cursor** 是一个基于 VS Code 的 AI 代码编辑器，完全本地化的桌面应用。

### 核心特点
- ✅ 完全离线可用（除 AI 功能）
- ✅ 数据完全本地存储
- ✅ 零配置启动
- ✅ 跨平台（Windows/macOS/Linux）
- ✅ 高性能本地索引

---

## 🏗️ Cursor 的技术架构

### 1. 基础架构

```
Cursor 桌面应用
├─ Electron (主进程)
│   ├─ 窗口管理
│   ├─ 文件系统访问
│   └─ 本地服务管理
│
├─ VS Code Core (渲染进程)
│   ├─ 编辑器 UI
│   ├─ 插件系统
│   └─ 语言服务
│
├─ 本地索引服务 (独立进程)
│   ├─ Faiss 向量索引
│   ├─ SQLite 元数据
│   └─ 文件监听器
│
└─ AI 服务 (远程 API)
    ├─ GPT-4 调用
    ├─ Embedding 生成
    └─ 代码补全
```

---

## 📦 数据存储策略

### 1. 用户数据目录

Cursor 使用标准的用户数据目录：

```javascript
// macOS
~/Library/Application Support/Cursor/

// Windows
%APPDATA%/Cursor/

// Linux
~/.config/Cursor/
```

**目录结构：**
```
Cursor/
├─ User/                    # 用户配置
│   ├─ settings.json       # 设置
│   ├─ keybindings.json    # 快捷键
│   └─ snippets/           # 代码片段
│
├─ Cache/                   # 缓存数据
│   ├─ embeddings/         # 向量缓存
│   └─ completions/        # 补全缓存
│
├─ Index/                   # 索引数据
│   ├─ faiss.index         # Faiss 向量索引
│   ├─ metadata.db         # SQLite 元数据
│   └─ file_hashes.db      # 文件哈希
│
└─ Logs/                    # 日志
    ├─ main.log
    └─ renderer.log
```

### 2. 项目级数据

每个项目有独立的索引：

```
项目目录/
└─ .cursor/                 # 项目索引（隐藏目录）
    ├─ index.faiss         # 项目向量索引
    ├─ metadata.db         # 项目元数据
    └─ cache/              # 项目缓存
```

---

## 🔍 索引系统设计

### 1. 本地优先索引

**Cursor 的索引策略：**

```typescript
// 索引服务（独立进程）
class IndexService {
  private faissIndex: FaissIndex;
  private metadataDB: SQLiteDB;
  private fileWatcher: FileWatcher;
  
  constructor() {
    // 初始化 Faiss 索引
    this.faissIndex = new FaissIndex({
      dimension: 1536,  // OpenAI embedding 维度
      indexType: 'HNSW',  // 高性能图索引
      metric: 'cosine'
    });
    
    // 初始化 SQLite 元数据库
    this.metadataDB = new SQLiteDB({
      path: path.join(getUserDataDir(), 'Index/metadata.db')
    });
    
    // 文件监听器
    this.fileWatcher = new FileWatcher({
      onChange: (file) => this.indexFile(file),
      onDelete: (file) => this.removeFromIndex(file)
    });
  }
  
  async indexFile(filePath: string) {
    // 1. 读取文件内容
    const content = await fs.readFile(filePath, 'utf-8');
    
    // 2. 计算文件哈希（检测变更）
    const hash = crypto.createHash('sha256').update(content).digest('hex');
    
    // 3. 检查是否需要重新索引
    const existingHash = await this.metadataDB.getFileHash(filePath);
    if (existingHash === hash) {
      return; // 文件未变更，跳过
    }
    
    // 4. 分块处理（大文件）
    const chunks = this.splitIntoChunks(content, {
      maxChunkSize: 1000,  // 最大 1000 字符
      overlap: 100         // 重叠 100 字符
    });
    
    // 5. 生成向量（本地缓存或远程 API）
    const embeddings = await this.getEmbeddings(chunks);
    
    // 6. 添加到 Faiss 索引
    await this.faissIndex.addVectors(embeddings, {
      filePath,
      chunks,
      hash
    });
    
    // 7. 更新元数据
    await this.metadataDB.updateFileMetadata(filePath, {
      hash,
      indexedAt: Date.now(),
      chunkCount: chunks.length
    });
  }
  
  async search(query: string, options: SearchOptions) {
    // 1. 生成查询向量
    const queryEmbedding = await this.getEmbedding(query);
    
    // 2. Faiss 向量搜索
    const results = await this.faissIndex.search(queryEmbedding, {
      k: options.limit || 10,
      threshold: options.threshold || 0.7
    });
    
    // 3. 从元数据库获取详细信息
    const enrichedResults = await Promise.all(
      results.map(async (result) => {
        const metadata = await this.metadataDB.getMetadata(result.id);
        return {
          ...result,
          ...metadata
        };
      })
    );
    
    return enrichedResults;
  }
}
```

### 2. 增量索引策略

**Cursor 的增量索引：**

```typescript
// 文件保存时
onFileSave(filePath: string) {
  // 立即触发索引（异步，不阻塞）
  this.indexQueue.add({
    filePath,
    priority: 'high'  // 高优先级
  });
}

// 项目打开时
onProjectOpen(projectPath: string) {
  // 检查索引新鲜度
  const indexStatus = await this.checkIndexFreshness(projectPath);
  
  if (indexStatus.needsRebuild) {
    // 后台重建索引
    this.rebuildIndex(projectPath, { background: true });
  } else if (indexStatus.hasChanges) {
    // 增量更新
    this.incrementalUpdate(projectPath, indexStatus.changedFiles);
  }
}

// 空闲时优化
onIdle() {
  // 30秒无操作后
  setTimeout(() => {
    this.optimizeIndex();  // 压缩、清理
    this.preloadFrequentFiles();  // 预加载常用文件
  }, 30000);
}
```

---

## 🗄️ 数据库设计

### SQLite Schema

```sql
-- 文件元数据表
CREATE TABLE files (
  id INTEGER PRIMARY KEY,
  path TEXT UNIQUE NOT NULL,
  hash TEXT NOT NULL,
  size INTEGER,
  indexed_at INTEGER,
  modified_at INTEGER,
  language TEXT,
  chunk_count INTEGER
);

-- 向量索引映射表
CREATE TABLE vector_index (
  id INTEGER PRIMARY KEY,
  file_id INTEGER,
  chunk_index INTEGER,
  vector_id INTEGER,  -- Faiss 中的向量 ID
  content TEXT,
  start_pos INTEGER,
  end_pos INTEGER,
  FOREIGN KEY (file_id) REFERENCES files(id)
);

-- 用户查询历史（用于学习）
CREATE TABLE query_history (
  id INTEGER PRIMARY KEY,
  query TEXT,
  timestamp INTEGER,
  results_count INTEGER,
  clicked_result_id INTEGER
);

-- 索引统计
CREATE TABLE index_stats (
  key TEXT PRIMARY KEY,
  value TEXT
);
```

---

## 🚀 启动流程

### Cursor 的启动序列

```typescript
// main.ts (Electron 主进程)
app.on('ready', async () => {
  // 1. 初始化用户数据目录
  await initUserDataDir();
  
  // 2. 启动本地索引服务（独立进程）
  const indexService = await startIndexService({
    port: 0,  // 随机端口
    dataDir: getUserDataDir()
  });
  
  // 3. 加载用户配置
  const config = await loadUserConfig();
  
  // 4. 创建主窗口
  const mainWindow = new BrowserWindow({
    width: 1200,
    height: 800,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js')
    }
  });
  
  // 5. 加载编辑器 UI
  mainWindow.loadFile('index.html');
  
  // 6. 建立 IPC 通信
  setupIPC(mainWindow, indexService);
  
  // 7. 启动文件监听器
  startFileWatcher();
});
```

---

## 🔌 进程间通信

### IPC 架构

```typescript
// 主进程 → 索引服务
ipcMain.handle('index:search', async (event, query) => {
  const results = await indexService.search(query);
  return results;
});

ipcMain.handle('index:addFile', async (event, filePath) => {
  await indexService.indexFile(filePath);
});

// 渲染进程 → 主进程
// preload.js
contextBridge.exposeInMainWorld('cursor', {
  search: (query) => ipcRenderer.invoke('index:search', query),
  indexFile: (path) => ipcRenderer.invoke('index:addFile', path)
});

// 编辑器中使用
const results = await window.cursor.search('function definition');
```

---

## 🎨 UI 集成

### 编辑器集成

```typescript
// VS Code Extension API
class CursorExtension {
  async activate(context: vscode.ExtensionContext) {
    // 注册命令
    context.subscriptions.push(
      vscode.commands.registerCommand('cursor.search', async () => {
        const query = await vscode.window.showInputBox({
          prompt: 'Search in codebase'
        });
        
        if (query) {
          const results = await window.cursor.search(query);
          this.showResults(results);
        }
      })
    );
    
    // 注册文件保存监听
    vscode.workspace.onDidSaveTextDocument(async (document) => {
      await window.cursor.indexFile(document.uri.fsPath);
    });
  }
  
  showResults(results: SearchResult[]) {
    // 在侧边栏显示搜索结果
    const panel = vscode.window.createWebviewPanel(
      'cursorSearch',
      'Search Results',
      vscode.ViewColumn.Two,
      {}
    );
    
    panel.webview.html = this.renderResults(results);
  }
}
```

---

## 🔐 数据隐私

### Cursor 的隐私策略

1. **本地优先**
   - 所有代码和索引完全本地存储
   - 不上传到服务器

2. **AI 调用**
   - 只在用户明确请求时调用 AI
   - 只发送必要的上下文（不是整个项目）
   - 支持自定义 API endpoint

3. **用户控制**
   - 用户可以选择禁用 AI 功能
   - 完全离线模式可用

---

## 📊 性能优化

### Cursor 的优化策略

1. **懒加载**
```typescript
// 只索引打开的文件
onFileOpen(filePath: string) {
  if (!this.isIndexed(filePath)) {
    this.indexFile(filePath);
  }
}

// 后台索引其他文件
onIdle() {
  const unindexedFiles = this.getUnindexedFiles();
  this.indexFilesInBackground(unindexedFiles);
}
```

2. **缓存策略**
```typescript
// 多层缓存
class CacheManager {
  private memoryCache: LRUCache;  // 内存缓存（最近使用）
  private diskCache: DiskCache;   // 磁盘缓存
  
  async get(key: string) {
    // 1. 检查内存缓存
    let value = this.memoryCache.get(key);
    if (value) return value;
    
    // 2. 检查磁盘缓存
    value = await this.diskCache.get(key);
    if (value) {
      this.memoryCache.set(key, value);
      return value;
    }
    
    // 3. 从源获取
    value = await this.fetchFromSource(key);
    this.memoryCache.set(key, value);
    await this.diskCache.set(key, value);
    return value;
  }
}
```

3. **增量更新**
```typescript
// 只更新变更的部分
async updateFile(filePath: string, changes: TextChange[]) {
  // 1. 获取旧的向量
  const oldVectors = await this.getFileVectors(filePath);
  
  // 2. 只重新索引变更的块
  const affectedChunks = this.getAffectedChunks(changes);
  
  // 3. 更新向量
  for (const chunk of affectedChunks) {
    const newEmbedding = await this.getEmbedding(chunk.content);
    await this.faissIndex.updateVector(chunk.vectorId, newEmbedding);
  }
}
```

---

## 🎯 应用到你的项目

### 推荐架构

```
NovelAI 桌面应用
├─ Electron (主进程)
│   ├─ 窗口管理
│   ├─ 本地 FastAPI 服务管理
│   └─ 文件系统访问
│
├─ React UI (渲染进程)
│   ├─ 编辑器组件
│   ├─ 章节管理
│   └─ 角色/世界观管理
│
├─ FastAPI 服务 (子进程)
│   ├─ SQLite 数据库
│   ├─ Faiss 索引
│   └─ 本地搜索
│
└─ AI 服务 (远程 API)
    ├─ DeepSeek API
    └─ OpenAI API
```

### 数据存储

```
用户数据目录/
├─ novelai.db              # SQLite 主数据库
├─ index/
│   ├─ faiss.index        # Faiss 向量索引
│   └─ metadata.db        # 索引元数据
├─ cache/
│   ├─ embeddings/        # 向量缓存
│   └─ analysis/          # 分析结果缓存
└─ config/
    ├─ settings.json      # 用户设置
    └─ accounts.json      # 本地账号
```

### 启动流程

```javascript
// main.js
app.on('ready', async () => {
  // 1. 初始化用户数据目录
  const userDataDir = initUserDataDir();
  
  // 2. 启动 FastAPI 后端（子进程）
  const backend = spawn('python', [
    '-m', 'uvicorn',
    'app.main:app',
    '--host', '127.0.0.1',
    '--port', '8888'
  ], {
    cwd: path.join(__dirname, 'backend'),
    env: {
      ...process.env,
      USER_DATA_DIR: userDataDir,
      DATABASE_URL: `sqlite:///${userDataDir}/novelai.db`
    }
  });
  
  // 3. 等待后端启动
  await waitForBackend('http://127.0.0.1:8888');
  
  // 4. 创建主窗口
  const mainWindow = new BrowserWindow({
    width: 1400,
    height: 900,
    webPreferences: {
      nodeIntegration: false,
      contextIsolation: true,
      preload: path.join(__dirname, 'preload.js')
    }
  });
  
  // 5. 加载前端
  mainWindow.loadURL('http://localhost:5173');
});
```

---

## 📝 关键要点

### Cursor 的成功经验

1. ✅ **完全本地化**
   - 数据存储在用户目录
   - 零配置启动
   - 离线可用

2. ✅ **高性能索引**
   - Faiss HNSW 索引
   - SQLite 元数据
   - 增量更新

3. ✅ **智能优化**
   - 文件哈希检测变更
   - 懒加载 + 预加载
   - 多层缓存

4. ✅ **用户隐私**
   - 数据完全本地
   - AI 调用可控
   - 支持离线模式

5. ✅ **进程隔离**
   - 主进程（UI）
   - 索引服务（独立进程）
   - 清晰的职责分离

---

## 🎊 总结

Cursor 的架构完美适用于你的项目：

- **数据本地化**：用户数据目录 + SQLite
- **高性能索引**：Faiss + 增量更新
- **Electron 集成**：子进程运行后端
- **隐私保护**：数据完全本地
- **离线可用**：基础功能不依赖网络

这正是你的 NovelAI 项目应该采用的架构！
