# 基于文件系统的小说项目存储方案

## 🎯 设计理念

**核心思想：** 像 Cursor 一样，使用文件系统作为主要存储，数据库只存储元数据和索引。

### 优势
- ✅ 用户可以直接在文件管理器中查看和编辑
- ✅ 方便版本控制（Git）
- ✅ 易于备份和迁移
- ✅ 支持外部编辑器
- ✅ 数据结构清晰可见

---

## 📁 文件系统结构

### 1. 项目根目录

```
~/Documents/NovelAI Projects/     # 用户选择的项目根目录
│
├─ 我的第一部小说/                 # 作品目录
│   ├─ .novelai/                  # 项目元数据（隐藏目录）
│   │   ├─ project.json          # 项目配置
│   │   ├─ index/                # 本地索引
│   │   │   ├─ faiss.index      # Faiss 向量索引
│   │   │   └─ metadata.db      # 索引元数据
│   │   └─ cache/                # 缓存
│   │       ├─ characters.json  # 角色缓存
│   │       └─ analysis.json    # 分析结果缓存
│   │
│   ├─ 第一卷：起源/              # 卷目录
│   │   ├─ volume.json          # 卷元数据
│   │   ├─ 第1章：觉醒.md        # 章节文件（Markdown）
│   │   ├─ 第2章：修炼.md
│   │   └─ 第3章：突破.md
│   │
│   ├─ 第二卷：成长/
│   │   ├─ volume.json
│   │   ├─ 第4章：试炼.md
│   │   └─ 第5章：战斗.md
│   │
│   ├─ characters/               # 角色设定目录
│   │   ├─ 罗峰.md
│   │   ├─ 罗华.md
│   │   └─ relationships.json   # 角色关系
│   │
│   ├─ worldbuilding/            # 世界观设定目录
│   │   ├─ 力量体系.md
│   │   ├─ 地理设定.md
│   │   └─ 历史背景.md
│   │
│   ├─ outline/                  # 大纲目录
│   │   ├─ main.md              # 主线大纲
│   │   └─ subplots.md          # 支线大纲
│   │
│   ├─ assets/                   # 资源文件
│   │   ├─ images/              # 图片
│   │   └─ references/          # 参考资料
│   │
│   └─ README.md                 # 作品说明
│
└─ 另一部小说/
    └─ ...
```

---

## 📄 文件格式设计

### 1. 项目配置文件 (.novelai/project.json)

```json
{
  "version": "1.0.0",
  "projectId": "abc123",
  "metadata": {
    "title": "我的第一部小说",
    "author": "作者名",
    "genre": "玄幻",
    "style": "第三人称",
    "createdAt": "2025-11-28T10:00:00Z",
    "updatedAt": "2025-11-28T17:00:00Z"
  },
  "structure": {
    "volumes": [
      {
        "id": "vol1",
        "path": "第一卷：起源",
        "order": 1
      },
      {
        "id": "vol2",
        "path": "第二卷：成长",
        "order": 2
      }
    ]
  },
  "settings": {
    "autoIndex": true,
    "autoBackup": true,
    "wordCountTarget": 1000000
  },
  "statistics": {
    "totalWords": 50000,
    "totalChapters": 5,
    "lastIndexed": "2025-11-28T16:00:00Z"
  }
}
```

### 2. 卷元数据 (volume.json)

```json
{
  "id": "vol1",
  "title": "第一卷：起源",
  "order": 1,
  "description": "主角觉醒，开始修炼之路",
  "chapters": [
    {
      "id": "ch1",
      "filename": "第1章：觉醒.md",
      "order": 1
    },
    {
      "id": "ch2",
      "filename": "第2章：修炼.md",
      "order": 2
    }
  ],
  "createdAt": "2025-11-28T10:00:00Z",
  "updatedAt": "2025-11-28T16:00:00Z"
}
```

### 3. 章节文件 (第1章：觉醒.md)

```markdown
---
id: ch1
title: 第1章：觉醒
volumeId: vol1
order: 1
wordCount: 3000
createdAt: 2025-11-28T10:00:00Z
updatedAt: 2025-11-28T16:00:00Z
tags: [觉醒, 修炼, 突破]
---

# 第1章：觉醒

清晨的阳光透过窗户洒进房间...

（章节内容）
```

### 4. 角色设定 (characters/罗峰.md)

```markdown
---
id: char1
name: 罗峰
role: protagonist
age: 18
description: 主角，天赋异禀
---

# 罗峰

## 基本信息
- **年龄：** 18岁
- **身份：** 武者
- **性格：** 坚韧不拔

## 能力
- 精神念力
- 武者修炼

## 关系
- 罗华（兄弟）
- 徐欣（恋人）

## 经历
- 第1章：觉醒精神念力
- 第3章：突破武者等级
```

---

## 🔧 技术实现

### 1. 文件系统服务

```python
# app/services/filesystem/project_manager.py

import os
import json
from pathlib import Path
from typing import Dict, List, Optional
from datetime import datetime

class ProjectManager:
    """项目文件系统管理器"""
    
    def __init__(self, projects_root: str = None):
        if projects_root is None:
            # 默认项目根目录
            projects_root = os.path.join(
                os.path.expanduser("~"),
                "Documents",
                "NovelAI Projects"
            )
        self.projects_root = Path(projects_root)
        self.projects_root.mkdir(parents=True, exist_ok=True)
    
    def create_project(self, title: str, metadata: Dict = None) -> str:
        """
        创建新项目
        
        Returns:
            项目路径
        """
        # 创建项目目录
        project_dir = self.projects_root / title
        project_dir.mkdir(exist_ok=True)
        
        # 创建元数据目录
        meta_dir = project_dir / ".novelai"
        meta_dir.mkdir(exist_ok=True)
        
        # 创建子目录
        (project_dir / "characters").mkdir(exist_ok=True)
        (project_dir / "worldbuilding").mkdir(exist_ok=True)
        (project_dir / "outline").mkdir(exist_ok=True)
        (project_dir / "assets").mkdir(exist_ok=True)
        
        # 创建项目配置
        project_config = {
            "version": "1.0.0",
            "projectId": self._generate_id(),
            "metadata": {
                "title": title,
                "createdAt": datetime.now().isoformat(),
                "updatedAt": datetime.now().isoformat(),
                **(metadata or {})
            },
            "structure": {
                "volumes": []
            },
            "settings": {
                "autoIndex": True,
                "autoBackup": True
            },
            "statistics": {
                "totalWords": 0,
                "totalChapters": 0
            }
        }
        
        self._save_json(meta_dir / "project.json", project_config)
        
        # 创建 README
        readme_content = f"# {title}\n\n这是一个 NovelAI 项目。\n"
        (project_dir / "README.md").write_text(readme_content, encoding='utf-8')
        
        return str(project_dir)
    
    def create_volume(self, project_path: str, title: str, order: int) -> str:
        """
        创建卷
        
        Returns:
            卷目录路径
        """
        project_dir = Path(project_path)
        volume_dir = project_dir / title
        volume_dir.mkdir(exist_ok=True)
        
        # 创建卷元数据
        volume_config = {
            "id": self._generate_id(),
            "title": title,
            "order": order,
            "chapters": [],
            "createdAt": datetime.now().isoformat(),
            "updatedAt": datetime.now().isoformat()
        }
        
        self._save_json(volume_dir / "volume.json", volume_config)
        
        # 更新项目配置
        self._add_volume_to_project(project_path, volume_config)
        
        return str(volume_dir)
    
    def create_chapter(
        self,
        volume_path: str,
        title: str,
        content: str = "",
        order: int = 1
    ) -> str:
        """
        创建章节
        
        Returns:
            章节文件路径
        """
        volume_dir = Path(volume_path)
        
        # 章节文件名
        filename = f"{title}.md"
        chapter_file = volume_dir / filename
        
        # 章节元数据（YAML Front Matter）
        chapter_id = self._generate_id()
        word_count = len(content)
        
        frontmatter = f"""---
id: {chapter_id}
title: {title}
order: {order}
wordCount: {word_count}
createdAt: {datetime.now().isoformat()}
updatedAt: {datetime.now().isoformat()}
---

"""
        
        # 写入章节文件
        chapter_content = frontmatter + f"# {title}\n\n{content}"
        chapter_file.write_text(chapter_content, encoding='utf-8')
        
        # 更新卷配置
        self._add_chapter_to_volume(volume_path, {
            "id": chapter_id,
            "filename": filename,
            "order": order
        })
        
        return str(chapter_file)
    
    def read_chapter(self, chapter_path: str) -> Dict:
        """读取章节"""
        chapter_file = Path(chapter_path)
        content = chapter_file.read_text(encoding='utf-8')
        
        # 解析 Front Matter
        metadata, body = self._parse_frontmatter(content)
        
        return {
            "metadata": metadata,
            "content": body,
            "path": str(chapter_file)
        }
    
    def update_chapter(self, chapter_path: str, content: str):
        """更新章节内容"""
        chapter_file = Path(chapter_path)
        
        # 读取现有元数据
        existing_content = chapter_file.read_text(encoding='utf-8')
        metadata, _ = self._parse_frontmatter(existing_content)
        
        # 更新字数和时间
        metadata['wordCount'] = len(content)
        metadata['updatedAt'] = datetime.now().isoformat()
        
        # 重新生成内容
        frontmatter = self._generate_frontmatter(metadata)
        new_content = frontmatter + f"# {metadata['title']}\n\n{content}"
        
        chapter_file.write_text(new_content, encoding='utf-8')
    
    def import_txt_file(self, txt_path: str, project_title: str = None) -> str:
        """
        导入 TXT 文件，自动创建项目结构
        
        Returns:
            项目路径
        """
        txt_file = Path(txt_path)
        content = txt_file.read_text(encoding='utf-8')
        
        # 使用文件名作为项目标题
        if project_title is None:
            project_title = txt_file.stem
        
        # 创建项目
        project_path = self.create_project(project_title)
        
        # 解析内容，识别卷和章节
        volumes, chapters = self._parse_txt_content(content)
        
        # 创建卷和章节
        for vol_idx, (vol_title, vol_chapters) in enumerate(volumes.items(), 1):
            volume_path = self.create_volume(project_path, vol_title, vol_idx)
            
            for ch_idx, (ch_title, ch_content) in enumerate(vol_chapters, 1):
                self.create_chapter(volume_path, ch_title, ch_content, ch_idx)
        
        return project_path
    
    def _parse_txt_content(self, content: str) -> tuple:
        """
        解析 TXT 内容，识别卷和章节
        
        Returns:
            (volumes, chapters)
        """
        import re
        
        volumes = {}
        current_volume = "默认卷"
        volumes[current_volume] = []
        
        # 按行分割
        lines = content.split('\n')
        
        current_chapter_title = None
        current_chapter_content = []
        
        for line in lines:
            line = line.strip()
            
            # 识别卷标题（第X卷、卷X）
            vol_match = re.match(r'第[一二三四五六七八九十\d]+卷[：:](.*)', line)
            if vol_match:
                # 保存当前章节
                if current_chapter_title:
                    volumes[current_volume].append(
                        (current_chapter_title, '\n'.join(current_chapter_content))
                    )
                    current_chapter_content = []
                
                # 新卷
                current_volume = line
                volumes[current_volume] = []
                current_chapter_title = None
                continue
            
            # 识别章节标题（第X章、章X）
            ch_match = re.match(r'第[一二三四五六七八九十\d]+章[：:](.*)', line)
            if ch_match:
                # 保存上一章节
                if current_chapter_title:
                    volumes[current_volume].append(
                        (current_chapter_title, '\n'.join(current_chapter_content))
                    )
                
                # 新章节
                current_chapter_title = line
                current_chapter_content = []
                continue
            
            # 章节内容
            if current_chapter_title:
                current_chapter_content.append(line)
        
        # 保存最后一章
        if current_chapter_title:
            volumes[current_volume].append(
                (current_chapter_title, '\n'.join(current_chapter_content))
            )
        
        return volumes, []
    
    def _parse_frontmatter(self, content: str) -> tuple:
        """解析 YAML Front Matter"""
        import re
        import yaml
        
        match = re.match(r'^---\n(.*?)\n---\n(.*)$', content, re.DOTALL)
        if match:
            metadata_str, body = match.groups()
            metadata = yaml.safe_load(metadata_str)
            return metadata, body.strip()
        
        return {}, content
    
    def _generate_frontmatter(self, metadata: Dict) -> str:
        """生成 YAML Front Matter"""
        import yaml
        
        yaml_str = yaml.dump(metadata, allow_unicode=True, default_flow_style=False)
        return f"---\n{yaml_str}---\n\n"
    
    def _save_json(self, path: Path, data: Dict):
        """保存 JSON 文件"""
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )
    
    def _generate_id(self) -> str:
        """生成唯一 ID"""
        import uuid
        return str(uuid.uuid4())[:8]
    
    def _add_volume_to_project(self, project_path: str, volume_config: Dict):
        """添加卷到项目配置"""
        project_dir = Path(project_path)
        config_file = project_dir / ".novelai" / "project.json"
        
        config = json.loads(config_file.read_text(encoding='utf-8'))
        config['structure']['volumes'].append({
            "id": volume_config['id'],
            "path": volume_config['title'],
            "order": volume_config['order']
        })
        config['metadata']['updatedAt'] = datetime.now().isoformat()
        
        self._save_json(config_file, config)
    
    def _add_chapter_to_volume(self, volume_path: str, chapter_info: Dict):
        """添加章节到卷配置"""
        volume_dir = Path(volume_path)
        config_file = volume_dir / "volume.json"
        
        config = json.loads(config_file.read_text(encoding='utf-8'))
        config['chapters'].append(chapter_info)
        config['updatedAt'] = datetime.now().isoformat()
        
        self._save_json(config_file, config)
```

---

## 🔄 数据库角色

### SQLite 只存储索引和缓存

```python
# 数据库只存储：
# 1. 项目列表（快速访问）
# 2. 索引数据（Faiss 元数据）
# 3. 缓存数据（分析结果）

CREATE TABLE projects (
  id TEXT PRIMARY KEY,
  path TEXT UNIQUE NOT NULL,
  title TEXT,
  last_opened TIMESTAMP,
  indexed_at TIMESTAMP
);

CREATE TABLE file_index (
  id INTEGER PRIMARY KEY,
  project_id TEXT,
  file_path TEXT,
  file_hash TEXT,
  indexed_at TIMESTAMP,
  FOREIGN KEY (project_id) REFERENCES projects(id)
);
```

---

## 🎯 工作流程

### 1. 导入 TXT 文件

```python
# 用户选择 TXT 文件
txt_path = "/Users/harrison/Downloads/我的小说.txt"

# 导入并创建项目
project_manager = ProjectManager()
project_path = project_manager.import_txt_file(txt_path)

# 结果：
# ~/Documents/NovelAI Projects/我的小说/
#   ├─ .novelai/project.json
#   ├─ 第一卷：起源/
#   │   ├─ volume.json
#   │   ├─ 第1章：觉醒.md
#   │   └─ 第2章：修炼.md
#   └─ README.md
```

### 2. 编辑章节

```python
# 读取章节
chapter = project_manager.read_chapter(
    "~/Documents/NovelAI Projects/我的小说/第一卷：起源/第1章：觉醒.md"
)

# 用户编辑
new_content = "修改后的内容..."

# 保存章节
project_manager.update_chapter(chapter['path'], new_content)

# 自动触发索引更新
await index_service.index_file(chapter['path'])
```

### 3. 外部编辑支持

用户可以直接在 VS Code、Typora 等编辑器中编辑 `.md` 文件，应用会自动检测变更并更新索引。

---

## 🎊 优势总结

1. ✅ **用户友好**
   - 文件结构清晰可见
   - 支持外部编辑器
   - 方便备份和迁移

2. ✅ **版本控制**
   - 可以使用 Git 管理
   - 支持协作编辑

3. ✅ **数据安全**
   - 文件直接存储，不依赖数据库
   - 即使应用损坏，数据仍然可读

4. ✅ **性能优化**
   - 数据库只存索引，减少负担
   - 文件系统天然支持增量更新

5. ✅ **灵活性**
   - 用户可以自由组织文件
   - 支持自定义目录结构

这正是 Cursor 的做法！
