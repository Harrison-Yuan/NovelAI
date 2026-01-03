# 项目数据迁移指南

## 目标目录结构

项目应该保持简洁的目录结构，只在根目录显示用户可见文件，所有索引、缓存、历史数据都放入 `.novelai/` 隐藏文件夹：

### ✅ 正确的结构

```
我的小说/
├── chapters/              # 📁 用户可见：章节文件
│   ├── chapter_001.md
│   ├── chapter_002.md
│   └── ...
├── README.md             # 📄 用户可见：项目说明
├── .gitignore            # 📄 Git配置
└── .novelai/             # 📁 隐藏：所有索引和历史数据
    ├── project.json       # 项目配置
    ├── settings.json      # 用户设置
    ├── indexes/           # 索引数据目录
    │   ├── l1_index/      # L1 章节索引
    │   ├── l2_arcs/       # L2 剧情弧
    │   ├── l2_errors/     # L2 错误日志
    │   ├── l2_markdown/   # L2 Markdown数据
    │   ├── l2_raw_data/   # L2 原始数据
    │   └── l3_global/     # L3 全局大纲
    ├── cache/             # 缓存
    ├── backups/           # 备份
    ├── chat_history/      # 聊天历史
    ├── tasks/             # 任务记录
    ├── kuzu_graph/        # 图数据库
    ├── kuzu_graph.wal     # 图数据库WAL
    └── index_progress.json # 索引进度
```

### ❌ 错误的结构（如截图所示）

```
我的小说/
├── chapters/
├── backups/              # ❌ 应该在 .novelai/ 中
├── cache/                # ❌ 应该在 .novelai/ 中
├── chat_history/         # ❌ 应该在 .novelai/ 中
├── l1_index/             # ❌ 应该在 .novelai/indexes/ 中
├── l2_arcs/              # ❌ 应该在 .novelai/indexes/ 中
├── l2_errors/            # ❌ 应该在 .novelai/indexes/ 中
├── l2_markdown/          # ❌ 应该在 .novelai/indexes/ 中
├── l2_raw_data/          # ❌ 应该在 .novelai/indexes/ 中
├── l3_global/            # ❌ 应该在 .novelai/indexes/ 中
├── kuzu_graph/           # ❌ 应该在 .novelai/ 中
├── kuzu_graph.wal        # ❌ 应该在 .novelai/ 中
├── tasks/                # ❌ 应该在 .novelai/ 中
├── project.json          # ❌ 应该在 .novelai/ 中
├── settings.json         # ❌ 应该在 .novelai/ 中
└── index_progress.json   # ❌ 应该在 .novelai/ 中
```

## 迁移方法

### 方法一：使用自动迁移脚本（推荐）

#### 1. 模拟运行（查看将要执行的操作）

```bash
cd /Users/harrison/myDocument/novelai/backend

# 指定项目路径进行模拟运行
python3 migrate_project_data.py /path/to/your/project
```

#### 2. 确认无误后实际执行

```bash
# 实际执行迁移
python3 migrate_project_data.py /path/to/your/project --apply
```

#### 3. 自动搜索并迁移所有项目

```bash
# 搜索 ~/myDocument 下的所有项目并迁移
python3 migrate_project_data.py --apply
```

### 方法二：手动迁移

#### 1. 创建 `.novelai` 文件夹及子目录

```bash
cd /path/to/your/project

# 创建主目录
mkdir -p .novelai

# 创建索引子目录
mkdir -p .novelai/indexes
```

#### 2. 移动数据文件

```bash
# 移动配置文件
mv project.json .novelai/
mv settings.json .novelai/
mv index_progress.json .novelai/

# 移动索引数据到 indexes/ 子目录
mv l1_index .novelai/indexes/
mv l2_arcs .novelai/indexes/
mv l2_errors .novelai/indexes/
mv l2_markdown .novelai/indexes/
mv l2_raw_data .novelai/indexes/
mv l3_global .novelai/indexes/

# 移动缓存和历史数据
mv cache .novelai/
mv backups .novelai/
mv chat_history .novelai/
mv tasks .novelai/

# 移动图数据库
mv kuzu_graph .novelai/
mv kuzu_graph.wal .novelai/
```

#### 3. 验证迁移结果

```bash
# 检查主目录是否简洁
ls -la

# 应该只看到:
# - chapters/
# - README.md
# - .novelai/
# - .gitignore (如果有)

# 检查 .novelai 内容
ls -la .novelai/

# 应该看到所有索引、缓存、历史数据
```

## 迁移后的效果

迁移后，项目根目录将非常简洁：

```bash
$ ls -la 我的小说/
total 16
drwxr-xr-x  5 user  staff   160 Jan  3 16:00 .
drwxr-xr-x  8 user  staff   256 Jan  3 15:00 ..
drwxr-xr-x 15 user  staff   480 Jan  3 16:00 .novelai       # 隐藏文件夹
-rw-r--r--  1 user  staff    45 Jan  3 15:00 .gitignore
drwxr-xr-x 50 user  staff  1600 Jan  3 16:00 chapters       # 章节内容
-rw-r--r--  1 user  staff  1234 Jan  3 15:00 README.md
```

用户看到的文件夹视图非常清爽，只有 `chapters/` 和 `README.md`。

所有技术数据都安全地隐藏在 `.novelai/` 文件夹中，不会干扰用户的日常操作。

## 注意事项

1. **备份数据**：迁移前建议先备份整个项目文件夹
2. **关闭应用**：迁移时确保 NovelAI 应用已关闭
3. **权限检查**：确保有读写权限
4. **路径更新**：代码已经使用新的 `L1IndexStore`、`L2ArcStore`、`L3GlobalStore`，会自动使用 `.novelai/` 路径

## 常见问题

**Q: 迁移后应用找不到数据？**

A: 新版代码已经使用 `StorageConfig` 统一管理路径，会自动从 `.novelai/indexes/` 读取数据。如果遇到问题，检查：
- `.novelai/project.json` 是否存在
- `.novelai/indexes/l1_index/` 等目录是否存在

**Q: 可以只迁移部分数据吗？**

A: 可以，但建议完整迁移以保持一致性。如果只想迁移特定数据，手动移动即可。

**Q: 迁移脚本会删除原文件吗？**

A: 脚本使用 `shutil.move()`，会移动（剪切）文件，不会保留副本。建议先使用模拟运行模式查看操作。
