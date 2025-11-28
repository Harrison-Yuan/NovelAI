"""
项目文件系统管理器

负责：
1. 创建和管理项目文件结构
2. 导入 TXT 文件并自动识别结构
3. 读写章节文件
4. 管理项目元数据
"""

import os
import json
import re
import uuid
from pathlib import Path
from typing import Dict, List, Optional, Tuple
from datetime import datetime

from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ProjectManager:
    """项目文件系统管理器"""
    
    def __init__(self, projects_root: str = None):
        """
        初始化项目管理器
        
        Args:
            projects_root: 项目根目录，默认为 ~/Documents/NovelAI Projects
        """
        if projects_root is None:
            projects_root = os.path.join(
                os.path.expanduser("~"),
                "Documents",
                "NovelAI Projects"
            )
        
        self.projects_root = Path(projects_root)
        self.projects_root.mkdir(parents=True, exist_ok=True)
        
        logger.info(f"项目根目录: {self.projects_root}")
    
    def create_project(
        self,
        title: str,
        metadata: Dict = None
    ) -> str:
        """
        创建新项目
        
        Args:
            title: 项目标题
            metadata: 项目元数据
        
        Returns:
            项目路径
        """
        try:
            # 创建项目目录
            project_dir = self.projects_root / title
            project_dir.mkdir(exist_ok=True)
            
            # 创建元数据目录
            meta_dir = project_dir / ".novelai"
            meta_dir.mkdir(exist_ok=True)
            
            # 创建索引目录
            index_dir = meta_dir / "index"
            index_dir.mkdir(exist_ok=True)
            
            # 创建缓存目录
            cache_dir = meta_dir / "cache"
            cache_dir.mkdir(exist_ok=True)
            
            # 创建子目录
            (project_dir / "characters").mkdir(exist_ok=True)
            (project_dir / "worldbuilding").mkdir(exist_ok=True)
            (project_dir / "outline").mkdir(exist_ok=True)
            (project_dir / "assets").mkdir(exist_ok=True)
            
            # 创建项目配置
            project_id = self._generate_id()
            project_config = {
                "version": "1.0.0",
                "projectId": project_id,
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
                    "autoBackup": True,
                    "wordCountTarget": 1000000
                },
                "statistics": {
                    "totalWords": 0,
                    "totalChapters": 0,
                    "lastIndexed": None
                }
            }
            
            self._save_json(meta_dir / "project.json", project_config)
            
            # 创建 README
            readme_content = f"""# {title}

这是一个 NovelAI 项目。

## 项目信息
- **项目ID:** {project_id}
- **创建时间:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

## 目录结构
- `characters/` - 角色设定
- `worldbuilding/` - 世界观设定
- `outline/` - 大纲
- `assets/` - 资源文件
"""
            (project_dir / "README.md").write_text(readme_content, encoding='utf-8')
            
            logger.info(f"✅ 创建项目: {title} -> {project_dir}")
            return str(project_dir)
            
        except Exception as e:
            logger.error(f"创建项目失败: {e}")
            raise
    
    def create_volume(
        self,
        project_path: str,
        title: str,
        order: int,
        description: str = ""
    ) -> str:
        """
        创建卷
        
        Args:
            project_path: 项目路径
            title: 卷标题
            order: 卷序号
            description: 卷描述
        
        Returns:
            卷目录路径
        """
        try:
            project_dir = Path(project_path)
            volume_dir = project_dir / title
            volume_dir.mkdir(exist_ok=True)
            
            # 创建卷元数据
            volume_id = self._generate_id()
            volume_config = {
                "id": volume_id,
                "title": title,
                "order": order,
                "description": description,
                "chapters": [],
                "createdAt": datetime.now().isoformat(),
                "updatedAt": datetime.now().isoformat()
            }
            
            self._save_json(volume_dir / "volume.json", volume_config)
            
            # 更新项目配置
            self._add_volume_to_project(project_path, {
                "id": volume_id,
                "path": title,
                "order": order
            })
            
            logger.info(f"✅ 创建卷: {title} -> {volume_dir}")
            return str(volume_dir)
            
        except Exception as e:
            logger.error(f"创建卷失败: {e}")
            raise
    
    def create_chapter(
        self,
        volume_path: str,
        title: str,
        content: str = "",
        order: int = 1
    ) -> str:
        """
        创建章节
        
        Args:
            volume_path: 卷目录路径
            title: 章节标题
            content: 章节内容
            order: 章节序号
        
        Returns:
            章节文件路径
        """
        try:
            volume_dir = Path(volume_path)
            
            # 章节文件名（清理特殊字符）
            safe_title = self._sanitize_filename(title)
            filename = f"{safe_title}.md"
            chapter_file = volume_dir / filename
            
            # 章节元数据
            chapter_id = self._generate_id()
            word_count = len(content)
            
            # 生成 Front Matter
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
                "title": title,
                "order": order,
                "wordCount": word_count
            })
            
            logger.info(f"✅ 创建章节: {title} -> {chapter_file}")
            return str(chapter_file)
            
        except Exception as e:
            logger.error(f"创建章节失败: {e}")
            raise
    
    def read_chapter(self, chapter_path: str) -> Dict:
        """
        读取章节
        
        Args:
            chapter_path: 章节文件路径
        
        Returns:
            章节数据
        """
        try:
            chapter_file = Path(chapter_path)
            if not chapter_file.exists():
                raise FileNotFoundError(f"章节文件不存在: {chapter_path}")
            
            content = chapter_file.read_text(encoding='utf-8')
            
            # 解析 Front Matter
            metadata, body = self._parse_frontmatter(content)
            
            return {
                "metadata": metadata,
                "content": body,
                "path": str(chapter_file),
                "filename": chapter_file.name
            }
            
        except Exception as e:
            logger.error(f"读取章节失败: {e}")
            raise
    
    def update_chapter(self, chapter_path: str, content: str):
        """
        更新章节内容
        
        Args:
            chapter_path: 章节文件路径
            content: 新内容
        """
        try:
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
            
            logger.info(f"✅ 更新章节: {chapter_file.name}")
            
        except Exception as e:
            logger.error(f"更新章节失败: {e}")
            raise
    
    def import_txt_file(
        self,
        txt_path: str,
        project_title: str = None
    ) -> str:
        """
        导入 TXT 文件，自动创建项目结构
        
        Args:
            txt_path: TXT 文件路径
            project_title: 项目标题（可选，默认使用文件名）
        
        Returns:
            项目路径
        """
        try:
            txt_file = Path(txt_path)
            if not txt_file.exists():
                raise FileNotFoundError(f"文件不存在: {txt_path}")
            
            # 读取文件内容
            content = txt_file.read_text(encoding='utf-8')
            
            # 使用文件名作为项目标题
            if project_title is None:
                project_title = txt_file.stem
            
            logger.info(f"📥 开始导入: {txt_file.name}")
            
            # 创建项目
            project_path = self.create_project(project_title)
            
            # 解析内容，识别卷和章节
            volumes = self._parse_txt_content(content)
            
            logger.info(f"   识别到 {len(volumes)} 个卷")
            
            # 创建卷和章节
            for vol_idx, (vol_title, vol_chapters) in enumerate(volumes.items(), 1):
                volume_path = self.create_volume(
                    project_path,
                    vol_title,
                    vol_idx
                )
                
                logger.info(f"   创建卷: {vol_title} ({len(vol_chapters)} 章)")
                
                for ch_idx, (ch_title, ch_content) in enumerate(vol_chapters, 1):
                    self.create_chapter(
                        volume_path,
                        ch_title,
                        ch_content,
                        ch_idx
                    )
            
            logger.info(f"✅ 导入完成: {project_title}")
            return project_path
            
        except Exception as e:
            logger.error(f"导入 TXT 失败: {e}")
            raise
    
    def _parse_txt_content(self, content: str) -> Dict[str, List[Tuple[str, str]]]:
        """
        解析 TXT 内容，识别卷和章节
        
        Returns:
            {卷标题: [(章节标题, 章节内容), ...]}
        """
        volumes = {}
        current_volume = "默认卷"
        volumes[current_volume] = []
        
        # 按行分割
        lines = content.split('\n')
        
        current_chapter_title = None
        current_chapter_content = []
        
        for line in lines:
            line_stripped = line.strip()
            
            # 识别卷标题
            vol_match = re.match(
                r'第[一二三四五六七八九十百千万\d]+卷[：:](.*)',
                line_stripped
            )
            if vol_match:
                # 保存当前章节
                if current_chapter_title:
                    volumes[current_volume].append(
                        (current_chapter_title, '\n'.join(current_chapter_content))
                    )
                    current_chapter_content = []
                
                # 新卷
                current_volume = line_stripped
                if current_volume not in volumes:
                    volumes[current_volume] = []
                current_chapter_title = None
                continue
            
            # 识别章节标题
            ch_match = re.match(
                r'第[一二三四五六七八九十百千万\d]+章[：:](.*)',
                line_stripped
            )
            if ch_match:
                # 保存上一章节
                if current_chapter_title:
                    volumes[current_volume].append(
                        (current_chapter_title, '\n'.join(current_chapter_content))
                    )
                
                # 新章节
                current_chapter_title = line_stripped
                current_chapter_content = []
                continue
            
            # 章节内容
            if current_chapter_title and line_stripped:
                current_chapter_content.append(line)
        
        # 保存最后一章
        if current_chapter_title:
            volumes[current_volume].append(
                (current_chapter_title, '\n'.join(current_chapter_content))
            )
        
        return volumes
    
    def _parse_frontmatter(self, content: str) -> Tuple[Dict, str]:
        """解析 YAML Front Matter"""
        match = re.match(r'^---\n(.*?)\n---\n(.*)$', content, re.DOTALL)
        if match:
            metadata_str, body = match.groups()
            
            # 简单解析 YAML（避免依赖 PyYAML）
            metadata = {}
            for line in metadata_str.split('\n'):
                if ':' in line:
                    key, value = line.split(':', 1)
                    metadata[key.strip()] = value.strip()
            
            return metadata, body.strip()
        
        return {}, content
    
    def _generate_frontmatter(self, metadata: Dict) -> str:
        """生成 YAML Front Matter"""
        lines = ["---"]
        for key, value in metadata.items():
            lines.append(f"{key}: {value}")
        lines.append("---\n\n")
        return '\n'.join(lines)
    
    def _save_json(self, path: Path, data: Dict):
        """保存 JSON 文件"""
        path.write_text(
            json.dumps(data, ensure_ascii=False, indent=2),
            encoding='utf-8'
        )
    
    def _generate_id(self) -> str:
        """生成唯一 ID"""
        return str(uuid.uuid4())[:8]
    
    def _sanitize_filename(self, filename: str) -> str:
        """清理文件名中的特殊字符"""
        # 移除或替换不安全的字符
        unsafe_chars = '<>:"/\\|?*'
        for char in unsafe_chars:
            filename = filename.replace(char, '_')
        return filename
    
    def _add_volume_to_project(self, project_path: str, volume_info: Dict):
        """添加卷到项目配置"""
        project_dir = Path(project_path)
        config_file = project_dir / ".novelai" / "project.json"
        
        config = json.loads(config_file.read_text(encoding='utf-8'))
        config['structure']['volumes'].append(volume_info)
        config['metadata']['updatedAt'] = datetime.now().isoformat()
        
        self._save_json(config_file, config)
    
    def _add_chapter_to_volume(self, volume_path: str, chapter_info: Dict):
        """添加章节到卷配置"""
        volume_dir = Path(volume_path)
        config_file = volume_dir / "volume.json"
        
        config = json.loads(config_file.read_text(encoding='utf-8'))
        config['chapters'].append(chapter_info)
        config['updatedAt'] = datetime.now().isoformat()
        
        # 更新统计
        total_words = sum(ch.get('wordCount', 0) for ch in config['chapters'])
        config['statistics'] = {
            'totalChapters': len(config['chapters']),
            'totalWords': total_words
        }
        
        self._save_json(config_file, config)


# 全局单例
_project_manager: Optional[ProjectManager] = None


def get_project_manager(projects_root: str = None) -> ProjectManager:
    """获取项目管理器单例"""
    global _project_manager
    if _project_manager is None:
        _project_manager = ProjectManager(projects_root)
    return _project_manager
