# 大纲模板数据导出导入指南

## 步骤 1: 导出浏览器中的模板数据

1. 打开前端应用（http://localhost:5173）
2. 按 `F12` 打开开发者工具
3. 切换到 `Console` 标签
4. 复制并执行以下代码：

```javascript
// 导出 localStorage 中的模板数据
const data = JSON.parse(localStorage.getItem('novel-storage'))
const templates = data?.state?.importedTemplates || []

console.log('找到模板数量:', templates.length)

// 转换为 JSON 格式并下载
const jsonData = JSON.stringify(templates, null, 2)
const blob = new Blob([jsonData], { type: 'application/json' })
const url = URL.createObjectURL(blob)
const a = document.createElement('a')
a.href = url
a.download = 'outline_templates_export.json'
a.click()
URL.revokeObjectURL(url)

console.log('✅ 模板数据已导出到 outline_templates_export.json')
```

5. 文件会自动下载到你的下载文件夹

## 步骤 2: 移动文件到 backend 目录

```bash
# 将下载的文件移动到 backend 目录
mv ~/Downloads/outline_templates_export.json /Users/harrison/myDocument/novelai/backend/
```

## 步骤 3: 导入到数据库

```bash
cd /Users/harrison/myDocument/novelai/backend
uv run python import_templates_to_db.py
```

## 验证导入结果

```bash
# 查看数据库中的模板数量
uv run python -c "
from sqlalchemy import create_engine, text
from app.core.settings import DATABASE_URL

engine = create_engine(DATABASE_URL)
with engine.connect() as conn:
    result = conn.execute(text('SELECT COUNT(*) FROM outlines'))
    count = result.scalar()
    print(f'数据库中的大纲模板数量: {count}')
"
```

## 注意事项

- 导入脚本会自动跳过已存在的模板（根据标题判断）
- 所有模板会关联到一个名为"大纲模板库"的特殊作品
- 模板的思维导图数据会保存在 `generation_context.mindmap` 字段中
- 原始的分类、作者、使用次数等元数据也会保存
