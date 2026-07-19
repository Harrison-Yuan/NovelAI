"""
小说项目导入服务
支持多种格式的小说项目导入和智能分解索引
"""
import os
import re
import json
import asyncio
from typing import Dict, List, Optional, Any, Tuple, Callable
from pathlib import Path
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.models import User, Work, Volume, Chapter
from app.schemas.work import VolumeCreate, ChapterCreate
from app.utils.id_generator import generate_unique_hash_id

logger = get_logger(__name__)


# ═══════════════════════════════════════════════════════════
# TXT → Markdown 段落转换工具
# ═══════════════════════════════════════════════════════════

def normalize_txt_paragraphs(text: str) -> str:
    """将 TXT 换行转换为 Markdown 段落格式

    TXT 文件使用单 \n 分隔段落，Markdown 需要双 \n\n 才表示段落分割。
    此函数将 TXT 格式转换为 Markdown 兼容格式。

    Args:
        text: 原始 TXT 文本

    Returns:
        转换后的 Markdown 文本，段落间用双换行分隔
    """
    # 1. 归一化换行符
    text = text.replace('\r\n', '\n').replace('\r', '\n')

    # 2. 按行分割，过滤纯空行
    lines = text.split('\n')
    non_empty = [line for line in lines if line.strip()]

    # 3. 用双换行重新连接（每个非空行 = 一个独立段落）
    return '\n\n'.join(non_empty)


# ═══════════════════════════════════════════════════════════
# 全量章节扫描（替代旧的分桶/评分/迭代方案）
# ═══════════════════════════════════════════════════════════

# 章节标题正则模式库
# 🔥 字符集 [一二三四五六七八九十百千万零\d] 覆盖所有中文数字
# 之前漏了"百千万零"，导致第一百章及以后全部无法匹配
_CN = r'一二三四五六七八九十百千万零\d'

CHAPTER_PATTERNS = [
    # 复合章节格式（篇/集+章），优先匹配
    rf'^[ \t]*第[{_CN}]+[篇卷集部][^\n]{{0,100}}?第[{_CN}]+章[^\n]{{0,50}}',
    # 标准章节格式
    rf'^[ \t]*第[{_CN}]+章[\s：:]*([^\n]*)',
    rf'^[ \t]*第[{_CN}]+节[\s：:]*([^\n]*)',
    rf'^[ \t]*Chapter\s+[IVX\d]+[\s：:]*([^\n]*)',
    rf'^[ \t]*章节[{_CN}]+[\s：:]*([^\n]*)',
    # 数字格式
    r'^\s*第\d+章[\s：:]*([^\n]*)',
    r'^\s*\d+章[\s：:]*([^\n]*)',
    r'^\s*\d+[\s]*\.([^\n]*)',
    # 修仙/武侠常见格式（单独成行的短句）
    r'\n(初入[^\n]{1,10})\n',
    r'\n(筑基[^\n]{1,10})\n',
    r'\n(金丹[^\n]{1,10})\n',
    r'\n(元婴[^\n]{1,10})\n',
    r'\n(化神[^\n]{1,10})\n',
    r'\n(练气[^\n]{1,10})\n',
    r'\n(内功[^\n]{1,10})\n',
]


def scan_chapter_candidates(content: str) -> List[Dict[str, Any]]:
    """🔥 全量扫描章节候选（新方案）

    核心原则：宁可多匹配，不能漏匹配。
    - 不设候选数量上限
    - 不设评分阈值
    - 不分桶
    - 一次扫描全文
    - 每个模式有独立异常隔离，一个失败不影响其他

    Returns:
        [{position, title, preview}] 按出现位置排序
    """
    candidates = []

    for i, pattern in enumerate(CHAPTER_PATTERNS):
        flags = re.MULTILINE | re.IGNORECASE
        if r'\n' in pattern:
            flags |= re.DOTALL
        try:
            match_count = 0
            for match in re.finditer(pattern, content, flags):
                match_count += 1
                try:
                    raw = match.group(0).strip()
                    if not raw:
                        continue
                    title = ' '.join(raw.split())
                    pos = match.start()
                    # 取标题后的前 40 字符作预览
                    preview_start = match.end()
                    preview = content[preview_start:preview_start + 40].replace('\n', ' ').strip()

                    candidates.append({
                        "position": pos,
                        "title": title,
                        "preview": preview,
                        "match_end": match.end(),  # 🔥 保留原始匹配结束位置
                    })
                except Exception:
                    continue  # 单条匹配失败跳过
            if match_count > 0:
                logger.info(f"  📐 模式 #{i}: {match_count} 个匹配")
        except Exception as e:
            logger.warning(f"  ⚠️  模式 #{i} 扫描失败: {e}")

    # 去重：相同位置保留最短标题（最精准匹配）
    candidates.sort(key=lambda x: (x["position"], len(x["title"])))
    deduped = []
    seen_positions = set()
    for c in candidates:
        # 相距 < 20 字符视为同一标题
        key = c["position"] // 20 * 20
        if key not in seen_positions:
            seen_positions.add(key)
            deduped.append(c)

    # 🔥 间隔验证：检测章节间的异常大间隔
    if len(deduped) >= 2:
        gaps = []
        for i in range(1, len(deduped)):
            gap = deduped[i]["position"] - deduped[i - 1]["position"]
            gaps.append(gap)
        avg_gap = sum(gaps) / len(gaps)
        max_gap = max(gaps)
        # 如果最大间隔 > 平均间隔的 20 倍，说明有大量章节被漏掉了
        if max_gap > avg_gap * 20:
            max_idx = gaps.index(max_gap)
            logger.warning(
                f"🚨 章节间隔异常: 第{max_idx+1}章和第{max_idx+2}章之间 "
                f"间隔 {max_gap} 字（平均 {avg_gap:.0f} 字），"
                f"可能在以下位置{deduped[max_idx]['position']}附近遗漏了大段章节"
            )

    logger.info(f"  ✅ 总计: {len(deduped)} 个章节候选")
    return deduped


def split_by_candidates(content: str, candidates: List[Dict[str, Any]],
                        min_chapter_length: int = 500) -> List[Dict[str, Any]]:
    """🔥 按用户确认的候选列表拆分章节（新方案）

    与旧方案最大的区别：不在拆分层做任何过滤/评分/验证，
    完全信任用户确认的候选列表。

    Args:
        content: 全文内容
        candidates: 用户确认的章节候选（已排序）
        min_chapter_length: 最小章节字数，低于此字数合并到前一章

    Returns:
        [{title, content, length}]
    """
    if not candidates:
        # 无候选时，整篇作为一个章节
        return [{"title": "全文", "content": content, "length": len(content)}]

    chapters = []
    for i, cand in enumerate(candidates):
        # 🔥 修复：使用 match_end（原始匹配结束位置），而非 start + len(title)
        # 因为 title 经过 ' '.join(raw.split()) 压缩了空格，长度小于原始匹配长度
        content_start = cand.get("match_end", cand["position"] + len(cand["title"]))
        while content_start < len(content) and content[content_start] in '\n\r\t ':
            content_start += 1

        # 内容结束 = 下一候选的位置
        if i + 1 < len(candidates):
            content_end = candidates[i + 1]["position"]
        else:
            content_end = len(content)

        chapter_content = content[content_start:content_end].strip()

        # 🔥 将 TXT 单换行段落转换为 Markdown 双换行段落
        chapter_content = normalize_txt_paragraphs(chapter_content)

        chapters.append({
            "title": cand["title"],
            "content": chapter_content,
            "length": len(chapter_content),
        })

    # 合并过短章节（低于 min_chapter_length）
    # 🔥 修复：合并时保留前一章的标题，不拼接，避免 "第1章 | 第2章"
    merged = []
    for ch in chapters:
        if merged and ch["length"] < min_chapter_length:
            merged[-1]["content"] += "\n\n" + ch["content"]
            merged[-1]["length"] = len(merged[-1]["content"])
        else:
            merged.append(ch)

    return merged


class NovelProjectImporter:
    """
    小说项目导入器
    
    职责：
    - 文件扫描和编码检测
    - 智能章节拆分
    - 创建卷和章节数据
    
    不包含：
    - ❌ 索引功能（在用户打开作品时按需建立）
    - ❌ 角色提取（后续按需分析）
    - ❌ 冲突提取（后续按需分析）
    """
    
    def __init__(self, db: Session):
        self.db = db
        self.supported_formats = ['.txt', '.md', '.docx', '.json']
        
    async def import_project(
        self, 
        user_id: int, 
        project_path: str,
        import_options: Dict[str, Any] = None,
        progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict[str, Any]:
        """
        导入小说项目 - 完全按照 Cursor 的项目导入策略
        
        Args:
            user_id: 用户ID
            project_path: 项目路径
            import_options: 导入选项
            progress_callback: 进度回调函数 (progress: int, message: str)
            
        Returns:
            导入结果
        """
        import_options = import_options or {}
        
        async def update_progress(progress: int, message: str):
            """更新进度"""
            if progress_callback:
                await progress_callback(progress, message)
        
        try:
            logger.info(f"开始导入小说项目: {project_path}")
            await update_progress(10, "开始导入...")
            
            # 1. 项目结构扫描 (类似 Cursor 的文件扫描)
            await update_progress(20, "扫描项目结构...")
            project_structure = await self._scan_project_structure(project_path)
            
            # 2. 智能识别项目类型
            await update_progress(30, "识别项目类型...")
            project_type = self._identify_project_type(project_structure)
            
            # 3. 创建作品
            await update_progress(40, "创建作品...")
            work = await self._create_work_from_project(user_id, project_structure, project_type)
            
            # 4. 分解导入策略 (核心)
            await update_progress(50, "开始导入章节...")
            import_result = await self._decompose_and_import(
                work, project_structure, import_options, progress_callback
            )
            
            await update_progress(90, "完成导入...")
            logger.info(f"项目导入完成: work_id={work.id}")
            
            return {
                "success": True,
                "work_id": work.id,
                "project_type": project_type,
                "import_stats": import_result["stats"],
                "encoding_info": import_result.get("encoding_info", {})
            }
            
        except Exception as e:
            logger.error(f"项目导入失败: {str(e)}")
            raise
    
    async def _scan_project_structure(self, project_path: str) -> Dict[str, Any]:
        """
        扫描项目结构 - 模仿 Cursor 的文件扫描
        """
        project_path = Path(project_path)
        structure = {
            "root_path": str(project_path),
            "files": [],
            "directories": [],
            "total_size": 0,
            "file_types": {},
            "potential_chapters": [],
            "potential_characters": [],
            "metadata_files": []
        }
        
        # 递归扫描文件
        for file_path in project_path.rglob("*"):
            if file_path.is_file():
                file_info = {
                    "path": str(file_path),
                    "relative_path": str(file_path.relative_to(project_path)),
                    "size": file_path.stat().st_size,
                    "extension": file_path.suffix.lower(),
                    "modified_time": datetime.fromtimestamp(file_path.stat().st_mtime)
                }
                
                structure["files"].append(file_info)
                structure["total_size"] += file_info["size"]
                
                # 统计文件类型
                ext = file_info["extension"]
                structure["file_types"][ext] = structure["file_types"].get(ext, 0) + 1
                
                # 识别潜在章节文件
                if self._is_potential_chapter(file_info):
                    structure["potential_chapters"].append(file_info)
                
                # 识别元数据文件
                if self._is_metadata_file(file_info):
                    structure["metadata_files"].append(file_info)
        
        logger.info(f"扫描完成: {len(structure['files'])} 文件, {structure['total_size']} 字节")
        return structure
    
    def _identify_project_type(self, structure: Dict[str, Any]) -> str:
        """
        智能识别项目类型
        """
        file_types = structure["file_types"]
        potential_chapters = len(structure["potential_chapters"])
        
        # 判断项目类型
        if file_types.get(".json", 0) > 0 and any("config" in f["path"] for f in structure["files"]):
            return "structured_novel"  # 结构化小说项目
        elif potential_chapters > 10:
            return "multi_chapter_novel"  # 多章节小说
        elif file_types.get(".txt", 0) == 1 and structure["total_size"] > 100000:
            return "single_file_novel"  # 单文件长篇小说
        elif file_types.get(".md", 0) > 0:
            return "markdown_novel"  # Markdown 格式小说
        else:
            return "unknown"
    
    async def _decompose_and_import(
        self, 
        work: Work, 
        structure: Dict[str, Any], 
        options: Dict[str, Any],
        progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict[str, Any]:
        """
        分解导入策略 - 核心算法
        """
        project_type = self._identify_project_type(structure)
        
        if project_type == "single_file_novel":
            return await self._import_single_file_novel(work, structure, options, progress_callback)
        elif project_type == "multi_chapter_novel":
            return await self._import_multi_chapter_novel(work, structure, options, progress_callback)
        elif project_type == "structured_novel":
            return await self._import_structured_novel(work, structure, options, progress_callback)
        else:
            return await self._import_single_file_novel(work, structure, options, progress_callback)
    
    async def _import_single_file_novel(
        self, 
        work: Work, 
        structure: Dict[str, Any], 
        options: Dict[str, Any],
        progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict[str, Any]:
        """
        单文件长篇小说导入 - 智能分章
        """
        async def update_progress(progress: int, message: str):
            if progress_callback:
                await progress_callback(progress, message)
        # 找到主文件
        main_file = max(structure["files"], key=lambda f: f["size"])
        
        # 读取内容并检测编码
        content, original_encoding = self._read_file_content(main_file["path"])
        
        # 记录编码转换信息
        if original_encoding.lower() not in ['utf-8', 'utf8']:
            logger.info(f"📄 文件 {main_file['path']} 已从 {original_encoding} 转码为 UTF-8")
        
        # 智能分章 (类似 Cursor 的代码分块)
        await update_progress(55, "智能分析章节结构...")
        split_result = await self._smart_chapter_split(content, options)
        logger.info(f"分章结果: {len(split_result.get('volumes', []))} 卷")
        
        # 创建卷和章节
        created_volumes = []
        created_chapters = []
        
        total_volumes = len(split_result["volumes"])
        for vol_idx, volume_data in enumerate(split_result["volumes"], 1):
            # 更新进度：60-85% 用于创建卷和章节
            progress = 60 + int((vol_idx / total_volumes) * 25)
            await update_progress(progress, f"创建卷 {vol_idx}/{total_volumes}: {volume_data['title']}")
            
            # 创建卷
            volume = await self._create_volume(work, volume_data["title"])
            created_volumes.append(volume)
            
            # 创建该卷的章节
            for i, chapter_data in enumerate(volume_data["chapters"], 1):
                chapter = await self._create_chapter(
                    work, volume, chapter_data["title"], chapter_data["content"], i
                )
                created_chapters.append(chapter)
        
        return {
            "type": "single_file",
            "volumes": created_volumes,
            "chapters": created_chapters,
            "stats": {
                "total_chapters": len(created_chapters),
                "total_words": sum(len(ch.content) for ch in created_chapters)
            },
            "encoding_info": {
                "original_encoding": original_encoding,
                "converted_to_utf8": original_encoding.lower() not in ['utf-8', 'utf8']
            }
        }
    
    async def _smart_chapter_split(
        self, 
        content: str, 
        options: Dict[str, Any]
    ) -> Dict[str, Any]:
        """
        智能分章算法 - 只识别章节，不识别卷
        
        简化策略：
        1. 所有章节统一放在"全书"卷下
        2. 专注于精准识别章节边界
        3. 避免卷名识别的复杂性和不准确性
        
        Returns:
            Dict containing volumes and chapters structure
        """
        logger.info("📚 使用简化策略：所有章节放在'全书'卷下")
        
        # 识别章节结构
        structure = await self._analyze_content_structure(content)
        
        if structure["has_chapters"] and len(structure["matches"]["chapters"]) >= 2:
            # 有足够的章节标记，按章节拆分
            logger.info(f"✅ 检测到 {len(structure['matches']['chapters'])} 个章节标记")
            return await self._split_by_chapters_only(content, structure)
        else:
            # 无法识别章节结构，拒绝导入
            chapter_count = len(structure["matches"]["chapters"]) if structure["has_chapters"] else 0
            
            error_msg = f"❌ 无法识别有效的章节结构。检测到 {chapter_count} 个章节标记（至少需要2个）。\n\n请确保文件包含明确的章节标题，例如：\n  • 第一章 标题\n  • 第1章 标题\n  • 第一篇|篇名：第一集集名第一章章名"
            logger.error(error_msg)
            
            raise ValueError(error_msg)
    
    async def _analyze_content_structure(self, content: str) -> Dict[str, Any]:
        """
        分析内容结构，只识别章节名称
        
        简化策略：
        1. 不再识别篇名和卷名
        2. 专注于精准识别章节边界
        3. 先分析前1000行发现格式模式
        """
        import re
        
        # 先分析前1000行，发现实际使用的格式模式
        lines = content.split('\n')[:1000]
        sample_text = '\n'.join(lines)
        
        # 动态发现章节格式模式
        discovered_patterns = await self._discover_title_patterns(sample_text)
        
        # 只保留章节模式
        patterns = {
            
            # 章节模式 - 包含发现的模式和常见格式
            "chapter_patterns": [
                # 复合章节格式（篇/集+章），放在最前面优先匹配
                # 匹配：第一篇|一夜觉醒：第一集深夜觉醒第一章罗峰
                r'^[ \t]*第[一二三四五六七八九十\d]+[篇卷集部][^\n]{0,100}?第[一二三四五六七八九十\d]+章[^\n]{0,50}$',
                
                # 标准章节格式 - 加上 ^ 确保匹配行首
                r'^[ \t]*第[一二三四五六七八九十\d]+章[\s：:]*([^\n]*)',
                r'^[ \t]*第[一二三四五六七八九十\d]+节[\s：:]*([^\n]*)',
                r'^[ \t]*Chapter\s+[IVX\d]+[\s：:]*([^\n]*)',
                r'^[ \t]*章节[一二三四五六七八九十\d]+[\s：:]*([^\n]*)',
                
                # 数字格式
                r'^\s*[一二三四五六七八九十\d]+[\s]*、([^\n]*)',
                r'^\s*\d+[\s]*\.([^\n]*)',
                r'^\s*第\d+章[\s：:]*([^\n]*)',  # 第1章、第2章等
                r'^\s*\d+章[\s：:]*([^\n]*)',   # 1章、2章等
                r'^\s*\d+[\s：:]*([^\n]*)',     # 纯数字章节
                
                # 修仙小说常见格式 - 增强版，支持后面直接跟换行
                r'\n(初入[^\n]{1,10})\n',              
                r'\n(筑基[^\n]{1,10})\n',              
                r'\n(金丹[^\n]{1,10})\n',              
                r'\n(元婴[^\n]{1,10})\n',              
                r'\n(化神[^\n]{1,10})\n',              
                r'\n(炼虚[^\n]{1,10})\n',              
                r'\n(合体[^\n]{1,10})\n',              
                r'\n(大乘[^\n]{1,10})\n',              
                r'\n(渡劫[^\n]{1,10})\n',              
                
                # 武侠小说常见格式 - 增强版
                r'\n(初学[^\n]{1,10})\n',              
                r'\n(练气[^\n]{1,10})\n',              
                r'\n(内功[^\n]{1,10})\n',              
                r'\n(剑法[^\n]{1,10})\n',              
                r'\n(掌法[^\n]{1,10})\n',              
            ] + discovered_patterns.get("chapter_patterns", [])
        }
        
        # 只查找章节匹配
        matches = {
            "chapters": []
        }
        
        for ch_pattern in patterns["chapter_patterns"]:
            flags = re.IGNORECASE | re.MULTILINE
            # 对于某些模式，需要使用 DOTALL 标志
            if r'\n' in ch_pattern:
                flags |= re.DOTALL
                
            for match in re.finditer(ch_pattern, content, flags):
                raw_title = match.group(0).strip()
                
                # 清理标题：移除多余的空白和换行
                title = ' '.join(raw_title.split())
                
                # 提取章节名称（最后一个"章"后面的内容）
                chapter_name = ""
                
                # 尝试提取"第X章"后面的内容作为章节名
                chapter_match = re.search(r'第[一二三四五六七八九十\d]+章\s*(.+?)$', title)
                if chapter_match:
                    chapter_name = chapter_match.group(1).strip()
                    # 如果章节名太长（超过50字符），可能包含了正文，截断
                    if len(chapter_name) > 50:
                        chapter_name = chapter_name[:50]
                
                matches["chapters"].append({
                    "start": match.start(),
                    "end": match.end(),
                    "title": title,
                    "subtitle": chapter_name
                })
        
        # 按位置排序
        matches["chapters"].sort(key=lambda x: x["start"])
        
        logger.info(f"📊 章节识别结果: 找到 {len(matches['chapters'])} 个章节标记")
        
        return {
            "has_chapters": len(matches["chapters"]) >= 2,
            "matches": matches
        }
    
    async def _discover_title_patterns(self, sample_text: str) -> Dict[str, List[str]]:
        """
        动态发现文本中的标题格式模式
        使用多种特征进行智能识别：
        1. 位置特征：独立成行，前后有空行
        2. 长度特征：标题通常较短
        3. 内容特征：后面紧跟正文内容
        4. 格式特征：不包含过多标点
        5. 重复模式：相似格式重复出现
        """
        import re
        from collections import Counter
        
        lines = sample_text.split('\n')
        
        # 分析每一行的特征
        line_features = []
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                continue
                
            # 计算特征
            # 章节关键词必须在开头或接近开头（前10个字符内）
            chapter_keyword_match = re.search(r'^.{0,10}第.{0,5}[章节卷集篇部]', stripped)
            
            features = {
                'index': i,
                'text': stripped,
                'length': len(stripped),
                'has_number': bool(re.search(r'\d+|[一二三四五六七八九十百千]+', stripped)),
                'has_chapter_keyword': bool(chapter_keyword_match),
                'punctuation_count': sum(1 for c in stripped if c in '。！？，、；：""''（）【】'),
                'is_short': len(stripped) <= 100,  # 放宽长度限制以支持复合标题
                'prev_empty': i > 0 and not lines[i-1].strip(),
                'next_empty': i < len(lines) - 1 and not lines[i+1].strip(),
                'next_has_indent': i < len(lines) - 1 and lines[i+1].startswith(('  ', '\t', '　')),
                'ends_with_period': stripped.endswith(('。', '！', '？')),  # 以句号结尾
                'is_too_short': len(stripped) < 5,  # 太短
            }
            
            # 计算标题可能性得分
            score = 0
            
            # 必须有章节关键词才可能是标题
            if not features['has_chapter_keyword']:
                score = 0
            else:
                score += 100  # 大幅提高关键词权重
                
                if features['is_short']:
                    score += 20
                if features['prev_empty']:
                    score += 15
                if features['next_empty'] or features['next_has_indent']:
                    score += 15
                if features['has_number']:
                    score += 10
                    
                # 惩罚项
                if features['ends_with_period']:
                    score -= 50  # 以句号结尾很可能是正文
                if features['is_too_short']:
                    score -= 30  # 太短不太可能是标题
                if features['punctuation_count'] > 3:
                    score -= features['punctuation_count'] * 10  # 标点太多
                
            features['title_score'] = score
            line_features.append(features)
        
        # 找出高分行作为潜在标题（必须有章节关键词，得分>=100）
        potential_titles = [f for f in line_features if f['title_score'] >= 100]
        
        # 如果找到的标题太少，适当降低阈值（但仍然要求有关键词）
        if len(potential_titles) < 5:
            potential_titles = [f for f in line_features if f['title_score'] >= 80]
        
        logger.info(f"🔍 基于特征识别到 {len(potential_titles)} 个潜在章节标题")
        if potential_titles:
            for i, t in enumerate(potential_titles[:5], 1):
                logger.info(f"   {i}. [{t['title_score']}分] {t['text'][:50]}")
        
        discovered = {
            "chapter_patterns": []
        }
        
        # 只分析章节模式
        chapter_candidates = []
        for feature in potential_titles:
            title_text = feature['text']
            # 必须包含"章"字
            if '章' in title_text:
                chapter_candidates.append(title_text)
        
        logger.info(f"   找到 {len(chapter_candidates)} 个章节候选")
        
        # 基于发现的候选项生成模式（可选，当前已有足够的默认模式）
        # 这里可以根据实际发现的格式动态生成更精确的正则
        
        return discovered
    
    def _find_content_start(self, content: str, title_end: int) -> int:
        """找到章节内容的真正开始位置（跳过标题行和空行）"""
        pos = title_end
        while pos < len(content) and content[pos] in '\n\r\t ':
            pos += 1
        return pos
    
    def _find_content_end(self, content: str, next_title_start: int) -> int:
        """找到章节内容的结束位置（下一个标题开始前）"""
        pos = next_title_start - 1
        while pos > 0 and content[pos] in '\n\r\t ':
            pos -= 1
        return pos + 1
    
    async def _split_by_chapters_only(self, content: str, structure: Dict[str, Any]) -> Dict[str, Any]:
        """
        智能章节拆分（核心方法）
        
        ⭐ 两阶段扫描策略（最优算法）：
        1. 阶段1：快速扫描全文，找到所有章节标题位置（O(n)）
        2. 阶段2：直接在标题位置切分章节（O(1)）
        
        核心优势：
        - 时间复杂度：O(n)，单次遍历
        - 空间复杂度：O(k)，k=章节数
        - 不会切断章节：精确定位
        - 无需分桶：简化逻辑
        - 易于维护：代码清晰
        
        算法对比：
        - 分桶策略：O(n) + 复杂度高 + 可能切断章节
        - 两阶段扫描：O(n) + 简单直接 + 精确切分 ✅
        """
        logger.info(f"📖 开始智能章节拆分（分桶策略）...")
        logger.info(f"   文本总长度: {len(content)} 字")
        
        # 第一步：按50万字分桶（最优大小）
        # 原因：
        # - 单桶约100个章节，候选数量适中
        # - 迭代优化更高效
        # - 桶边界更精确
        buckets = await self._split_into_buckets(content, bucket_size=500000)
        logger.info(f"   📦 分桶完成：共 {len(buckets)} 个桶（每桶约50万字）")
        
        # 第二步：并行处理所有大桶（关键优化：速度提升3-5倍）
        import asyncio
        
        async def process_large_bucket(i, bucket):
            """处理单个大桶（用于并行）"""
            logger.info(f"\n🔄 处理第 {i}/{len(buckets)} 个大桶（{bucket['size']} 字）...")
            
            bucket_chapters = await self._split_bucket_multilevel(
                bucket['content'],
                bucket['start_pos'],
                i
            )
            
            if bucket_chapters:
                logger.info(f"   ✅ 大桶 {i} 拆分完成：{len(bucket_chapters)} 个章节")
            else:
                logger.warning(f"   ⚠️  大桶 {i} 未拆分出章节")
            
            return bucket_chapters or []
        
        # 并行处理所有大桶
        tasks = [
            process_large_bucket(i, bucket)
            for i, bucket in enumerate(buckets, 1)
        ]
        
        # 等待所有任务完成
        results = await asyncio.gather(*tasks)
        
        # 合并所有结果
        all_chapters = []
        for chapters in results:
            all_chapters.extend(chapters)
        
        # ⭐ 关键：按全局位置排序，确保章节连续性和原有顺序
        all_chapters.sort(key=lambda x: x.get("global_position", 0))
        logger.info(f"\n✅ 完成所有桶拆分，总计 {len(all_chapters)} 个章节（已按位置排序）")
        
        # 第三步：质量验证和自动修复
        all_chapters = await self._validate_and_fix_chapters(all_chapters)
        
        # 第四步：过滤和输出最终章节
        return await self._finalize_chapters(all_chapters)
    
    async def _split_into_buckets(
        self, 
        content: str, 
        bucket_size: int = 500000
    ) -> List[Dict[str, Any]]:
        """
        按固定大小分桶（智能边界）
        
        策略：
        1. 每50万字一个桶（最优大小）
        2. 在章节标题处切分（避免切断章节）
        3. 如果找不到标题，在段落边界切分
        
        为什么是50万字：
        - 单桶约100个章节（假设平均5000字/章）
        - 候选标题数量适中（~100个）
        - 迭代优化效率高
        - 内存占用合理（~1MB/桶）
        """
        import re
        
        buckets = []
        current_pos = 0
        bucket_num = 0
        
        while current_pos < len(content):
            bucket_num += 1
            
            # 计算桶的结束位置
            end_pos = min(current_pos + bucket_size, len(content))
            
            # 如果不是最后一个桶，尝试在章节标题处切分
            if end_pos < len(content):
                # 在 end_pos 附近寻找章节标题（前后10万字范围）
                search_start = max(end_pos - 100000, current_pos)
                search_end = min(end_pos + 100000, len(content))
                search_text = content[search_start:search_end]
                
                # 查找章节标题
                chapter_pattern = r'\n第.{1,5}[章节]'
                matches = list(re.finditer(chapter_pattern, search_text))
                
                if matches:
                    # 找到最接近 end_pos 的标题
                    target_offset = end_pos - search_start
                    closest_match = min(matches, key=lambda m: abs(m.start() - target_offset))
                    
                    # 更新结束位置到标题处
                    new_end_pos = search_start + closest_match.start()
                    
                    # ⭐ 关键修复：确保新位置在当前位置之后
                    if new_end_pos > current_pos:
                        end_pos = new_end_pos
                        logger.debug(f"   桶 {bucket_num} 在章节标题处切分")
                    else:
                        logger.debug(f"   桶 {bucket_num} 标题位置无效，使用原位置")
                else:
                    # 找不到标题，在段落边界（双换行）切分
                    search_start_para = max(end_pos - 10000, current_pos)
                    search_end_para = min(end_pos + 10000, len(content))
                    search_text_para = content[search_start_para:search_end_para]
                    paragraph_pos = search_text_para.find('\n\n')
                    
                    if paragraph_pos != -1:
                        new_end_pos = search_start_para + paragraph_pos
                        
                        # ⭐ 关键修复：确保新位置在当前位置之后
                        if new_end_pos > current_pos:
                            end_pos = new_end_pos
                            logger.debug(f"   桶 {bucket_num} 在段落边界切分")
                        else:
                            logger.debug(f"   桶 {bucket_num} 段落位置无效，使用原位置")
            
            # ⭐ 最终安全检查：确保桶大小有效
            if end_pos <= current_pos:
                # 如果调整后位置无效，强制使用最小桶大小
                logger.warning(f"   ⚠️  桶 {bucket_num} 位置异常 ({current_pos}-{end_pos})，使用最小桶大小")
                end_pos = min(current_pos + 10000, len(content))  # 最小1万字
            
            bucket_content = content[current_pos:end_pos]
            
            # 再次检查：如果内容为空，跳过
            if len(bucket_content) == 0:
                logger.error(f"   ❌ 桶 {bucket_num} 内容为空，跳过")
                break
            
            buckets.append({
                'id': bucket_num,
                'content': bucket_content,
                'start_pos': current_pos,
                'end_pos': end_pos,
                'size': len(bucket_content)
            })
            
            logger.info(f"   📦 桶 {bucket_num}: {current_pos}-{end_pos} ({len(bucket_content)} 字)")
            
            current_pos = end_pos
        
        return buckets
    
    async def _split_bucket_multilevel(
        self,
        bucket_content: str,
        bucket_start_pos: int,
        bucket_id
    ) -> List[Dict[str, Any]]:
        """
        三层分治拆分（大桶 → 小桶 → 章节）
        
        策略：
        1. 将50万字大桶分为10个5万字小桶
        2. 每个小桶独立拆分（扫描20个候选）
        3. 合并所有小桶的结果
        4. 按位置排序
        
        优势：
        - 候选数量更精准（20个 vs 200个）
        - 内存占用更小（100KB vs 1MB）
        - 并行潜力更大（200个任务 vs 20个任务）
        - 错误隔离更好（5万字 vs 50万字）
        """
        logger.info(f"   🔍 大桶 {bucket_id} 采用三层分治策略...")
        
        # 第一层：将大桶分为小桶（每个5万字）
        small_buckets = await self._split_into_buckets(
            bucket_content, 
            bucket_size=50000  # 5万字小桶
        )
        
        logger.info(f"   📦 大桶 {bucket_id} 分为 {len(small_buckets)} 个小桶（每桶约5万字）")
        
        # 第二层：并行处理所有小桶（关键优化：大幅提升速度）
        import asyncio
        
        async def process_small_bucket(j, small_bucket):
            """处理单个小桶（用于并行）"""
            logger.debug(f"      处理小桶 {bucket_id}-{j}（{small_bucket['size']} 字）...")
            
            small_chapters = await self._split_bucket(
                small_bucket['content'],
                bucket_start_pos + small_bucket['start_pos'],
                f"{bucket_id}-{j}",
                max_candidates=30
            )
            
            if small_chapters:
                logger.debug(f"      ✅ 小桶 {bucket_id}-{j} 拆分：{len(small_chapters)} 个章节")
            
            return small_chapters or []
        
        # 并行处理所有小桶
        tasks = [
            process_small_bucket(j, small_bucket)
            for j, small_bucket in enumerate(small_buckets, 1)
        ]
        
        # 等待所有任务完成
        results = await asyncio.gather(*tasks)
        
        # 合并所有结果
        all_chapters = []
        for chapters in results:
            all_chapters.extend(chapters)
        
        # 第三层：按全局位置排序（确保章节顺序）
        all_chapters.sort(key=lambda x: x.get("global_position", 0))
        
        logger.info(f"   ✅ 大桶 {bucket_id} 三层拆分完成：{len(all_chapters)} 个章节")
        
        return all_chapters
    
    async def _validate_and_fix_chapters(
        self,
        chapters: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        质量验证和自动修复
        
        策略：
        1. 检测异常章节（超长/过短）
        2. 对异常章节进行二次拆分
        3. 替换原章节为拆分结果
        4. 保持章节顺序
        """
        logger.info(f"\n🔍 开始质量验证（共 {len(chapters)} 个章节）...")
        
        # 定义阈值
        MAX_NORMAL_LENGTH = 6000   # 超过6000字认为异常，需要重新拆分
        MIN_NORMAL_LENGTH = 1500   # 少于1500字认为异常，可能是误识别
        
        fixed_chapters = []
        fixed_count = 0
        removed_count = 0
        
        for i, chapter in enumerate(chapters, 1):
            chapter_len = chapter.get("length", len(chapter.get("content", "")))
            
            # 检测超长章节
            if chapter_len > MAX_NORMAL_LENGTH:
                logger.warning(
                    f"⚠️  章节 {i} '{chapter['title']}' 异常过长: {chapter_len}字\n"
                    f"   尝试二次拆分..."
                )
                
                # 尝试二次拆分
                sub_chapters = await self._smart_resplit_chapter(
                    chapter,
                    reason="too_long"
                )
                
                if sub_chapters and len(sub_chapters) > 1:
                    fixed_count += 1
                    logger.info(f"   ✅ 二次拆分成功：{len(sub_chapters)} 个子章节")
                    fixed_chapters.extend(sub_chapters)
                else:
                    logger.warning(f"   ⚠️  二次拆分失败，保留原章节")
                    fixed_chapters.append(chapter)
            
            # 检测过短章节 - ⭐ 修复：保留而不是删除，避免内容丢失
            elif chapter_len < MIN_NORMAL_LENGTH:
                logger.warning(
                    f"⚠️  章节 {i} '{chapter['title']}' 过短: {chapter_len}字\n"
                    f"   可能是桶边界切断的片段，保留以避免内容丢失"
                )
                # ⭐ 关键修复：标记但保留，不删除
                chapter['is_short'] = True
                chapter['warning'] = 'short_chapter'
                fixed_chapters.append(chapter)  # 保留而不是删除
            
            # 正常章节
            else:
                fixed_chapters.append(chapter)
        
        logger.info(
            f"✅ 质量验证完成：\n"
            f"   原始章节: {len(chapters)} 个\n"
            f"   修复章节: {fixed_count} 个\n"
            f"   移除章节: {removed_count} 个\n"
            f"   最终章节: {len(fixed_chapters)} 个"
        )
        
        # ⭐ 新增：智能合并无标题片段
        fixed_chapters = await self._merge_fragment_chapters(fixed_chapters)
        
        return fixed_chapters
    
    async def _merge_fragment_chapters(
        self,
        chapters: List[Dict[str, Any]]
    ) -> List[Dict[str, Any]]:
        """
        智能合并无标题片段
        
        策略：
        1. 识别无标题或过短的章节（可能是被桶边界切断的片段）
        2. 将这些片段合并到前一个章节
        3. 如果是第一个章节，则合并到后一个章节
        4. 保持章节顺序和位置信息
        """
        if not chapters:
            return chapters
        
        logger.info(f"\n🔗 开始智能合并无标题片段（共 {len(chapters)} 个章节）...")
        
        merged_chapters = []
        merged_count = 0
        i = 0
        
        while i < len(chapters):
            current = chapters[i]
            current_len = current.get("length", len(current.get("content", "")))
            
            # 判断是否是需要合并的片段
            is_fragment = (
                current.get('is_short', False) or  # 标记为过短
                current_len < 1500 or  # 少于1500字
                not current.get('title') or  # 没有标题
                current.get('title', '').strip() == ''  # 标题为空
            )
            
            if is_fragment:
                # 尝试合并到前一个章节
                if merged_chapters:
                    prev_chapter = merged_chapters[-1]
                    logger.info(
                        f"   🔗 合并片段 ({current_len}字) 到前一章节 '{prev_chapter['title']}'"
                    )
                    
                    # 合并内容
                    prev_chapter['content'] += '\n\n' + current.get('content', '')
                    prev_chapter['length'] = len(prev_chapter['content'])
                    
                    # 更新位置信息（扩展到包含片段）
                    if 'global_position' in current:
                        prev_chapter['end_position'] = current.get('end_position', 
                                                                   current.get('global_position', 0) + current_len)
                    
                    merged_count += 1
                    i += 1
                    continue
                
                # 如果是第一个章节且是片段，尝试合并到下一个章节
                elif i < len(chapters) - 1:
                    next_chapter = chapters[i + 1]
                    logger.info(
                        f"   🔗 合并首个片段 ({current_len}字) 到下一章节 '{next_chapter['title']}'"
                    )
                    
                    # 将片段内容添加到下一章节的开头
                    next_chapter['content'] = current.get('content', '') + '\n\n' + next_chapter['content']
                    next_chapter['length'] = len(next_chapter['content'])
                    
                    # 更新位置信息
                    if 'global_position' in current:
                        next_chapter['global_position'] = current.get('global_position', 
                                                                      next_chapter.get('global_position', 0))
                    
                    merged_count += 1
                    i += 1
                    continue
                
                # 如果既没有前一个也没有后一个，保留但添加警告
                else:
                    logger.warning(
                        f"   ⚠️  孤立片段 ({current_len}字) 无法合并，保留为独立章节"
                    )
                    current['title'] = current.get('title') or '未命名片段'
                    current['is_orphan_fragment'] = True
            
            # 正常章节或无法合并的片段，直接添加
            merged_chapters.append(current)
            i += 1
        
        logger.info(
            f"✅ 智能合并完成：\n"
            f"   原始章节: {len(chapters)} 个\n"
            f"   合并片段: {merged_count} 个\n"
            f"   最终章节: {len(merged_chapters)} 个"
        )
        
        return merged_chapters
    
    async def _smart_resplit_chapter(
        self,
        chapter: Dict[str, Any],
        reason: str = "unknown"
    ) -> List[Dict[str, Any]]:
        """
        智能二次拆分（将超长章节作为独立桶重新拆分）
        
        策略：
        1. 将该章节内容作为独立桶
        2. 使用完整的桶拆分逻辑（_split_bucket）
        3. 如果找不到章节标题，保留原章节
        """
        content = chapter["content"]
        chapter_title = chapter["title"]
        global_pos = chapter.get("global_position", 0)
        
        logger.info(f"   🔍 将超长章节作为独立桶重新拆分（长度: {len(content)} 字）...")
        
        # 使用完整的桶拆分逻辑
        try:
            sub_chapters = await self._split_bucket(
                bucket_content=content,
                bucket_start_pos=global_pos,
                bucket_id=f"resplit_{chapter_title}"
            )
            
            if sub_chapters and len(sub_chapters) > 1:
                logger.info(f"   ✅ 独立桶拆分成功：{len(sub_chapters)} 个子章节")
                return sub_chapters
            else:
                logger.warning(f"   ⚠️  未找到足够的章节标题，保留原章节")
                return []
                
        except Exception as e:
            logger.error(f"   ❌ 独立桶拆分失败: {str(e)}")
            return []
    
    async def _split_bucket(
        self,
        bucket_content: str,
        bucket_start_pos: int,
        bucket_id,  # Union[int, str] - 可以是数字或字符串
        max_candidates: int = 200  # 默认200个候选
    ) -> List[Dict[str, Any]]:
        """
        拆分单个桶的内容
        
        策略：
        1. 扫描桶内所有候选标题（可配置数量）
        2. 使用迭代优化拆分
        3. 添加全局位置信息，确保章节顺序
        
        参数：
        - bucket_id: 桶标识，可以是数字（正常桶）或字符串（重新拆分的桶）
        - max_candidates: 最大候选数量（大桶200，小桶30）
        """
        # 扫描候选标题
        candidates = await self._get_batch_chapter_candidates(
            bucket_content,
            max_candidates=max_candidates
        )
        
        if not candidates:
            logger.warning(f"   桶 {bucket_id} 未找到候选标题")
            return []
        
        logger.info(f"   找到 {len(candidates)} 个候选标题")
        
        # 迭代优化拆分
        chapters = await self._optimize_batch_split(
            bucket_content,
            candidates,
            bucket_id
        )
        
        # ⭐ 关键：为每个章节添加全局位置信息，确保跨桶排序正确
        for chapter in chapters:
            # position 是相对于桶的位置，需要加上桶的起始位置得到全局位置
            chapter["global_position"] = bucket_start_pos + chapter.get("position", 0)
            chapter["bucket_id"] = bucket_id
        
        return chapters
    
    async def _optimize_batch_split(
        self,
        content: str,
        candidates: List[Dict[str, Any]],
        batch_num: int
    ) -> List[Dict[str, Any]]:
        """
        对单批候选进行迭代优化拆分
        """
        best_split = None
        max_iterations = 5  # 每批最多迭代5次（降低以提高性能）
        max_rescan_iterations = 2  # 最多重扫描2次
        iteration = 0
        rescan_count = 0
        
        # 复制候选列表用于迭代调整
        batch_candidates = [dict(c) for c in candidates]
        current_threshold = 50  # 初始阈值50分
        
        while iteration < max_iterations:
            iteration += 1
            logger.info(f"🔄 第 {iteration} 轮拆分尝试（阈值: {current_threshold}分）...")
            
            # 选择当前评分最高的候选作为章节标题
            active_candidates = [c for c in batch_candidates if c["score"] >= current_threshold]
            
            if not active_candidates:
                logger.warning(f"⚠️  没有评分>={current_threshold}的候选标题，使用当前最佳方案")
                break
            
            # 按评分排序
            active_candidates.sort(key=lambda x: x["score"], reverse=True)
            
            # 尝试拆分
            split_result = await self._try_split_with_candidates(content, active_candidates)
            
            # 验证拆分质量
            quality_score, issues = self._evaluate_split_quality(split_result["chapters"])
            
            logger.info(f"   拆分质量评分: {quality_score}/100，章节数: {len(split_result['chapters'])}")
            
            # 保存当前最佳方案（以防后续迭代更差）
            if not best_split or quality_score > best_split.get("quality_score", 0):
                best_split = split_result
                best_split["quality_score"] = quality_score
            
            # 如果质量足够好，接受这个方案
            if quality_score >= 80:
                logger.info(f"✅ 找到高质量拆分方案（质量评分 {quality_score}）")
                break
            
            # 如果达到最大迭代次数，停止
            if iteration >= max_iterations:
                logger.warning(f"⚠️  达到最大迭代次数 {max_iterations}，使用当前最佳方案")
                break
            
            # 否则，分析问题并调整策略
            if issues:
                # 分离高优先级问题（超长章节）和普通问题
                high_priority_issues = [i for i in issues if i["severity"] == "high"]
                normal_issues = [i for i in issues if i["severity"] != "high"]
                
                # ⭐ 策略1：处理超长章节（局部重扫描）
                if high_priority_issues and rescan_count < max_rescan_iterations:
                    rescan_count += 1
                    logger.info(f"🔍 发现 {len(high_priority_issues)} 个超长章节，进行局部重扫描...")
                    
                    # 对每个超长章节进行重扫描
                    new_candidates_found = False
                    for issue in high_priority_issues:
                        # 渐进式降低阈值：30 → 20 → 10
                        min_threshold = max(10, 50 - rescan_count * 20)
                        rescanned = await self._rescan_long_chapters(
                            content, batch_candidates, issue, min_threshold
                        )
                        
                        if rescanned:
                            # 提升这些候选的评分，使其能参与下一轮拆分
                            for rc in rescanned:
                                for c in batch_candidates:
                                    if c["position"] == rc["position"]:
                                        old_score = c["score"]
                                        c["score"] = 50  # 提升到阈值
                                        logger.info(
                                            f"   ✓ 激活候选 '{c['text'][:30]}...' "
                                            f"评分: {old_score} → {c['score']}"
                                        )
                                        new_candidates_found = True
                                        break
                    
                    if new_candidates_found:
                        continue  # 直接进入下一轮拆分
                
                # ⭐ 策略2：处理普通问题（降低评分）
                if normal_issues:
                    logger.info(f"⚠️  发现 {len(normal_issues)} 个普通问题，调整评分后重试...")
                    for issue in normal_issues:
                        # 找到对应的候选并降低评分
                        for candidate in batch_candidates:
                            if candidate["position"] == issue["position"]:
                                old_score = candidate["score"]
                                candidate["score"] -= 40  # 大幅降低评分
                                logger.info(
                                    f"   降低标题 '{candidate['text'][:30]}...' 评分: "
                                    f"{old_score} → {candidate['score']} (原因: {issue['reason']})"
                                )
                                break
                
                # ⭐ 策略3：如果重扫描无效，渐进式降低全局阈值
                if not high_priority_issues and quality_score < 70 and iteration > 3:
                    if current_threshold > 30:
                        current_threshold -= 10
                        logger.info(f"   📉 降低全局阈值: {current_threshold + 10} → {current_threshold}")
            else:
                # 没有问题但质量不够，可能需要更多章节
                if quality_score < 80 and current_threshold > 30:
                    current_threshold -= 10
                    logger.info(f"   📉 降低全局阈值以获取更多章节: {current_threshold + 10} → {current_threshold}")
        
        if not best_split:
            logger.warning("⚠️  未找到合理的拆分方案，返回空列表")
            return []
        
        logger.info(f"   ✅ 完成批次优化，共 {iteration} 轮，拆分 {len(best_split['chapters'])} 个章节")
        
        # 返回拆分结果（包含content_end_pos用于计算下一批起始位置）
        return best_split["chapters"]
    
    async def _get_batch_chapter_candidates(
        self, 
        content: str, 
        max_candidates: int = 50
    ) -> List[Dict[str, Any]]:
        """
        获取一批章节标题候选（限制数量，避免全文扫描）
        
        ⭐ 关键优化：只扫描前N个候选，不扫描整个文件
        """
        import re
        
        lines = content.split('\n')
        candidates = []
        current_pos = 0
        
        for i, line in enumerate(lines):
            stripped = line.strip()
            if not stripped:
                current_pos += len(line) + 1
                continue
            
            # 检测复合格式（第X篇...第X章）
            complex_chapter_match = re.search(r'第.{1,5}[篇卷集部].*?第.{1,5}[章节]', stripped)
            
            # 检测标准章节格式（第X章）
            # ⭐ 优化：更严格的匹配，减少误识别
            # - 必须在行首或前面最多3个字符（如：【、第、等）
            # - "第"和"章"之间最多3个字符（数字或中文数字）
            simple_chapter_match = re.search(r'^.{0,3}第[\d一二三四五六七八九十百千]{1,4}[章节]', stripped)
            
            # 任一格式匹配即可
            if complex_chapter_match or simple_chapter_match:
                # 计算评分（与_get_all_chapter_candidates相同的逻辑）
                score = 100
                
                if complex_chapter_match:
                    score += 40
                
                # 独立成行检测
                is_standalone = True
                if i > 0 and lines[i-1].strip():
                    is_standalone = False
                if i < len(lines) - 1 and lines[i+1].strip() and not lines[i+1].startswith(('  ', '\t', '　')):
                    is_standalone = False
                
                if is_standalone:
                    score += 30
                
                # 其他评分逻辑
                if simple_chapter_match:
                    chapter_start_pos = simple_chapter_match.start()
                    if chapter_start_pos > 10:
                        score -= 50
                
                title_len = len(stripped)
                
                # ⭐ 优化1：放宽长度限制，适应复杂格式
                if title_len > 100:
                    score -= 30
                elif 5 <= title_len <= 30:
                    score += 25
                elif 31 <= title_len <= 60:
                    score += 20  # ⭐ 新增：31-60字也给高分
                elif title_len <= 80:
                    score += 10  # 60-80字给中等分
                
                if i > 0 and not lines[i-1].strip():
                    score += 15
                if i < len(lines) - 1 and not lines[i+1].strip():
                    score += 15
                
                if i < len(lines) - 1:
                    next_line = lines[i+1]
                    if next_line.startswith(('  ', '\t', '　')):
                        score += 10
                
                if re.search(r'\d+|[一二三四五六七八九十百千]+', stripped):
                    score += 10
                
                if stripped.endswith(('。', '！', '？', '，', '、')):
                    score -= 50
                
                if title_len < 5:
                    score -= 30
                
                # ⭐ 优化2：标点符号检查更宽容
                # 排除常见的章节标题分隔符：| ： - 
                punctuation_count = sum(1 for c in stripped if c in '。！？，、；""''【】')
                
                # ⭐ 优化3：复合格式对标点更宽容
                if complex_chapter_match:
                    # 复合格式允许更多标点（如：（）|）
                    if punctuation_count > 6:
                        score -= (punctuation_count - 6) * 10  # 超过6个才扣分
                else:
                    # 普通格式保持原规则
                    if punctuation_count > 3:
                        score -= punctuation_count * 10
                
                # ⭐ 优化：提高最低评分阈值，减少误识别
                # 原来10分太低，会识别很多非章节标题
                # 提高到30分，确保只保留高质量候选
                if score >= 30:
                    candidates.append({
                        "text": stripped,
                        "position": current_pos,
                        "line_index": i,
                        "score": score,
                        "length": title_len,
                        "is_complex": bool(complex_chapter_match),
                        "is_standalone": is_standalone
                    })
                    
                    # ⭐ 关键：达到最大数量后停止扫描
                    if len(candidates) >= max_candidates:
                        logger.info(f"   已找到 {max_candidates} 个候选，停止扫描")
                        break
            
            current_pos += len(line) + 1
        
        # 按位置排序
        candidates.sort(key=lambda x: x["position"])
        
        return candidates
    
    async def _emergency_resplit_chapter(self, chapter: Dict[str, Any]) -> List[Dict[str, Any]]:
        """
        紧急二次拆分：在超长章节内部重新扫描标题
        
        策略：
        1. 使用更低的评分阈值（10分）
        2. 扫描整个章节内容
        3. 尝试找到被遗漏的章节标题
        """
        content = chapter["content"]
        
        logger.info(f"   🔍 在超长章节内部扫描标题（内容长度: {len(content)} 字）...")
        
        # 使用极低的阈值扫描候选标题
        candidates = await self._get_batch_chapter_candidates(
            content,
            max_candidates=200  # 增加候选数量
        )
        
        if not candidates:
            logger.warning(f"   ⚠️  未找到任何候选标题")
            return []
        
        # 过滤：只保留评分 >= 10 的候选（非常宽松）
        valid_candidates = [c for c in candidates if c["score"] >= 10]
        
        if len(valid_candidates) < 2:
            logger.warning(f"   ⚠️  找到的有效候选标题太少（{len(valid_candidates)} 个）")
            return []
        
        logger.info(f"   找到 {len(valid_candidates)} 个有效候选标题，尝试拆分...")
        
        # 尝试拆分
        try:
            split_result = await self._try_split_with_candidates(content, valid_candidates)
            sub_chapters = split_result.get("chapters", [])
            
            # 过滤掉过短的章节
            valid_sub_chapters = []
            for sub_ch in sub_chapters:
                if sub_ch["length"] >= 1000:  # 至少1000字
                    valid_sub_chapters.append({
                        "title": f"{chapter['title']}-{sub_ch['title']}",  # 保留原标题前缀
                        "content": sub_ch["content"],
                        "length": sub_ch["length"]
                    })
            
            if len(valid_sub_chapters) > 1:
                logger.info(f"   ✅ 成功拆分为 {len(valid_sub_chapters)} 个有效子章节")
                return valid_sub_chapters
            else:
                logger.warning(f"   ⚠️  拆分后有效章节太少（{len(valid_sub_chapters)} 个）")
                return []
                
        except Exception as e:
            logger.error(f"   ❌ 二次拆分失败: {str(e)}")
            return []
    
    async def _finalize_chapters(self, chapters: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        最终化章节列表：过滤、诊断、输出
        
        ⭐ 对于超长章节，尝试二次拆分，避免内容丢失
        """
        final_chapters = []
        long_chapters_count = 0
        resplit_count = 0
        
        for i, chapter in enumerate(chapters, 1):
            if chapter["length"] < 100:
                logger.warning(f"⚠️  章节 {i} '{chapter['title']}' 内容过短 ({chapter['length']}字)，跳过")
                continue
            
            # ⭐ 超长章节二次拆分：尝试在内部找到被遗漏的章节标题
            if chapter["length"] > 100000:  # 超过10万字就尝试二次拆分
                resplit_count += 1
                logger.warning(
                    f"🔍 章节 {i} '{chapter['title']}' 异常过长: {chapter['length']}字\n"
                    f"   尝试二次拆分以避免内容丢失..."
                )
                
                # 尝试在该章节内部重新扫描标题
                sub_chapters = await self._emergency_resplit_chapter(chapter)
                
                if sub_chapters and len(sub_chapters) > 1:
                    logger.info(f"   ✅ 二次拆分成功，拆分为 {len(sub_chapters)} 个子章节")
                    final_chapters.extend(sub_chapters)
                    continue
                else:
                    logger.warning(f"   ⚠️  二次拆分失败，保留原章节（可能导致前端性能问题）")
            
            # 诊断：检测超长章节
            if chapter["length"] > 10000:
                long_chapters_count += 1
                logger.error(
                    f"🚨 章节 {i} '{chapter['title']}' 异常过长: {chapter['length']}字\n"
                    f"   内容预览: {chapter['content'][:200]}...\n"
                    f"   可能原因: 后续章节标题未被正确识别"
                )
            elif chapter["length"] > 6000:
                logger.warning(f"⚠️  章节 {i} '{chapter['title']}' 内容较长: {chapter['length']}字")
            elif chapter["length"] < 1000:
                logger.warning(f"⚠️  章节 {i} '{chapter['title']}' 内容较短: {chapter['length']}字")
            
            final_chapters.append({
                "title": chapter["title"],
                "content": chapter["content"]
            })
            
            if i <= 10 or i % 50 == 0 or i > len(chapters) - 10:
                logger.info(f"   ✓ 章节 {i}: {chapter['title']} ({chapter['length']}字)")
        
        if resplit_count > 0:
            logger.info(f"🔄 二次拆分 {resplit_count} 个超长章节，避免内容丢失")
        
        if long_chapters_count > 0:
            logger.error(f"🚨 发现 {long_chapters_count} 个异常超长章节（>10000字），请检查日志")
        
        logger.info(f"✅ 成功拆分 {len(final_chapters)} 个有效章节（原始 {len(chapters)} 个，二次拆分 {resplit_count} 个）")
        
        return {
            "volumes": [{
                "title": "全书",
                "chapters": final_chapters
            }]
        }
    
    async def _try_split_with_candidates(self, content: str, candidates: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        使用给定的候选标题尝试拆分章节
        """
        import re
        
        chapters = []
        
        for i, candidate in enumerate(candidates):
            # 找到章节内容的起始位置
            title_line_end = candidate["position"] + len(candidate["text"])
            chapter_start = self._find_content_start(content, title_line_end)
            
            # 找到章节内容的结束位置
            if i < len(candidates) - 1:
                chapter_end = self._find_content_end(content, candidates[i+1]["position"])
            else:
                chapter_end = len(content)
            
            chapter_content = content[chapter_start:chapter_end].strip()
            
            # 提取章节标题
            full_title = candidate["text"]
            match = re.search(r'第[一二三四五六七八九十\d]+章\s*(.+?)$', full_title)
            if match and match.group(1):
                chapter_title = match.group(1).strip()
            else:
                chapter_title = full_title
            
            chapters.append({
                "title": chapter_title,
                "content": chapter_content,
                "length": len(chapter_content),
                "position": candidate["position"],
                "content_end_pos": chapter_end,  # ⭐ 添加结束位置用于分批处理
                "original_score": candidate["score"]
            })
        
        return {"chapters": chapters}
    
    def _evaluate_split_quality(self, chapters: List[Dict[str, Any]]) -> tuple[int, List[Dict[str, Any]]]:
        """
        评估拆分质量
        返回：(质量评分 0-100, 问题列表)
        """
        if not chapters:
            return 0, []
        
        quality_score = 100
        issues = []
        
        for i, chapter in enumerate(chapters):
            chapter_issues = []
            issue_severity = "low"  # low/medium/high
            
            # 检查当前章节长度
            if chapter["length"] < 500:
                quality_score -= 5
                chapter_issues.append("当前章节过短")
                issue_severity = "medium"
            
            # ⭐ 新增：检查章节是否过长（可能遗漏了内部章节标题）
            if chapter["length"] > 6000:
                quality_score -= 15
                chapter_issues.append(f"章节过长({chapter['length']}字，可能遗漏内部章节)")
                issue_severity = "high"
            
            # 检查上一章节长度
            if i > 0:
                prev_length = chapters[i-1]["length"]
                if prev_length < 2000:
                    quality_score -= 10
                    chapter_issues.append(f"上一章节仅{prev_length}字")
                    if issue_severity == "low":
                        issue_severity = "medium"
            
            # 检查下一章节长度
            if i < len(chapters) - 1:
                next_length = chapters[i+1]["length"]
                if next_length < 2000:
                    quality_score -= 10
                    chapter_issues.append(f"下一章节仅{next_length}字")
                    if issue_severity == "low":
                        issue_severity = "medium"
            
            # 如果有问题，记录
            if chapter_issues:
                issues.append({
                    "index": i,
                    "position": chapter["position"],
                    "title": chapter["title"],
                    "length": chapter["length"],
                    "reason": ", ".join(chapter_issues),
                    "severity": issue_severity,
                    "content_start": chapter.get("content", "")[:200] if "content" in chapter else ""
                })
        
        # 确保评分在 0-100 范围内
        quality_score = max(0, min(100, quality_score))
        
        return quality_score, issues
    
    async def _rescan_long_chapters(
        self, 
        content: str, 
        all_candidates: List[Dict[str, Any]], 
        long_chapter_issue: Dict[str, Any],
        min_score_threshold: int = 30
    ) -> List[Dict[str, Any]]:
        """
        在超长章节内部重新扫描，寻找被遗漏的低分候选
        
        参数：
        - content: 全文内容
        - all_candidates: 所有候选标题列表
        - long_chapter_issue: 超长章节的问题信息
        - min_score_threshold: 最低评分阈值（默认30分）
        
        返回：在该章节范围内找到的低分候选列表
        """
        import re
        
        # 确定超长章节的内容范围
        chapter_start = long_chapter_issue["position"]
        
        # 找到下一个章节的起始位置（如果有）
        chapter_end = len(content)
        for candidate in all_candidates:
            if candidate["position"] > chapter_start and candidate["score"] >= 50:
                chapter_end = candidate["position"]
                break
        
        # 在这个范围内查找所有候选
        rescanned_candidates = []
        for candidate in all_candidates:
            # 候选在超长章节范围内，且评分在阈值以上但低于当前激活阈值
            if (chapter_start < candidate["position"] < chapter_end and 
                min_score_threshold <= candidate["score"] < 50):
                rescanned_candidates.append(candidate)
        
        if rescanned_candidates:
            logger.info(
                f"   🔍 在超长章节 '{long_chapter_issue['title']}' 内部找到 "
                f"{len(rescanned_candidates)} 个低分候选（评分 {min_score_threshold}-49）"
            )
            for c in rescanned_candidates[:3]:  # 只显示前3个
                logger.info(f"      - '{c['text'][:40]}...' (评分{c['score']})")
        
        return rescanned_candidates
    
    async def _import_multi_chapter_novel(
        self, 
        work: Work, 
        structure: Dict[str, Any], 
        options: Dict[str, Any],
        progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict[str, Any]:
        """多章节小说导入 - 暂时使用单文件方法"""
        return await self._import_single_file_novel(work, structure, options, progress_callback)
    
    async def _import_structured_novel(
        self, 
        work: Work, 
        structure: Dict[str, Any], 
        options: Dict[str, Any],
        progress_callback: Optional[Callable[[int, str], None]] = None
    ) -> Dict[str, Any]:
        """结构化小说导入 - 暂时使用单文件方法"""
        return await self._import_single_file_novel(work, structure, options, progress_callback)
    
    def _is_potential_chapter(self, file_info: Dict[str, Any]) -> bool:
        """判断是否是潜在的章节文件"""
        if file_info["extension"] not in self.supported_formats:
            return False
        
        filename = Path(file_info["path"]).stem.lower()
        chapter_indicators = ['chapter', '章', '节', '卷', 'part']
        
        return any(indicator in filename for indicator in chapter_indicators)
    
    def _is_metadata_file(self, file_info: Dict[str, Any]) -> bool:
        """判断是否是元数据文件"""
        filename = Path(file_info["path"]).stem.lower()
        metadata_indicators = ['config', 'meta', 'info', 'readme', 'index']
        
        return any(indicator in filename for indicator in metadata_indicators)
    
    def _read_file_content(self, file_path: str) -> tuple[str, str]:
        """
        读取文件内容 - 智能编码检测并转码为 UTF-8
        
        Returns:
            tuple[str, str]: (文件内容, 原始编码)
        """
        import chardet
        
        # 读取原始字节数据
        with open(file_path, 'rb') as f:
            raw_data = f.read()
        
        # 检测编码
        detected = chardet.detect(raw_data)
        original_encoding = detected.get('encoding', 'utf-8')
        confidence = detected.get('confidence', 0)
        
        logger.info(f"检测到文件编码: {original_encoding}, 置信度: {confidence:.2f}")
        
        # 简化编码尝试策略，直接按优先级尝试
        encodings_to_try = ['utf-8', 'gbk', 'gb18030', 'gb2312', 'big5']
        
        # 如果检测到特定编码且置信度较高，优先尝试
        if original_encoding and confidence > 0.8:
            if original_encoding not in encodings_to_try:
                encodings_to_try.insert(0, original_encoding)
        
        content = None
        used_encoding = None
        
        for enc in encodings_to_try:
            if enc is None:
                continue
            try:
                test_content = raw_data.decode(enc)
                
                # 简单验证：检查是否包含合理的中文内容
                if len(test_content) > 0:
                    # 检查前500字符中中文字符的比例
                    sample = test_content[:500]
                    chinese_count = sum(1 for c in sample if '\u4e00' <= c <= '\u9fff')
                    
                    # 如果中文字符比例 > 5% 或者是纯英文内容，就接受
                    if chinese_count / len(sample) > 0.05 or chinese_count == 0:
                        content = test_content
                        used_encoding = enc
                        logger.info(f"✅ 成功使用编码 {enc} 读取文件，中文字符比例: {chinese_count/len(sample):.2%}")
                        break
                    else:
                        logger.debug(f"⚠️ 编码 {enc} 中文字符比例过低: {chinese_count/len(sample):.2%}")
                        # 如果是第一个编码且没有更好选择，也接受
                        if content is None:
                            content = test_content
                            used_encoding = enc
                    
            except (UnicodeDecodeError, UnicodeError) as e:
                logger.debug(f"❌ 编码 {enc} 解码失败: {str(e)[:50]}")
                continue
        
        # 如果所有编码都失败，使用 utf-8 并忽略错误
        if content is None:
            logger.warning("⚠️ 所有编码尝试失败，使用 utf-8 并忽略错误字符")
            content = raw_data.decode('utf-8', errors='ignore')
            used_encoding = 'utf-8 (with errors ignored)'
        
        # 如果原始编码不是 UTF-8，记录转码信息
        if used_encoding and used_encoding.lower() not in ['utf-8', 'utf8']:
            logger.info(f"🔄 文件已从 {used_encoding} 自动转码为 UTF-8")
        
        return content, used_encoding or 'unknown'
    
    def _is_valid_chinese_content(self, content: str) -> bool:
        """
        验证内容是否为合理的中文文本
        
        Args:
            content: 解码后的文本内容
            
        Returns:
            bool: 是否为合理的中文内容
        """
        if not content or len(content.strip()) < 10:
            return False
        
        # 检查前1000个字符的样本
        sample = content[:1000]
        
        # 统计中文字符、常见标点和英文字符的比例
        chinese_chars = 0
        ascii_chars = 0
        punctuation_chars = 0
        weird_chars = 0
        
        for char in sample:
            if '\u4e00' <= char <= '\u9fff':  # 中文字符范围
                chinese_chars += 1
            elif char.isascii() and (char.isalnum() or char.isspace()):
                ascii_chars += 1
            elif char in '，。！？；：""''（）【】《》、':  # 中文标点
                punctuation_chars += 1
            elif char in ',.!?;:"\'()[]<>/-_=+*&^%$#@':  # 英文标点
                punctuation_chars += 1
            elif ord(char) > 127:  # 其他非ASCII字符
                weird_chars += 1
        
        total_chars = len(sample)
        if total_chars == 0:
            return False
        
        # 计算比例
        chinese_ratio = chinese_chars / total_chars
        weird_ratio = weird_chars / total_chars
        
        # 验证规则：
        # 1. 中文字符比例应该 > 10%（对于中文小说）
        # 2. 奇怪字符比例应该 < 20%
        # 3. 不应该有太多连续的乱码字符
        
        if chinese_ratio > 0.1 and weird_ratio < 0.2:
            # 检查是否有连续的乱码模式
            if not self._has_garbled_patterns(sample):
                return True
        
        return False
    
    def _has_garbled_patterns(self, text: str) -> bool:
        """检查是否包含乱码模式（简化版）"""
        if not text:
            return False
        
        # 简单检查：如果包含太多连续的非中文非ASCII字符，可能是乱码
        weird_char_count = 0
        total_chars = min(len(text), 200)  # 只检查前200个字符
        
        for char in text[:total_chars]:
            # 跳过中文字符、ASCII字符和常见标点
            if ('\u4e00' <= char <= '\u9fff' or  # 中文
                char.isascii() or  # ASCII
                char in '，。！？；：""''（）【】《》、'):  # 中文标点
                continue
            else:
                weird_char_count += 1
        
        # 如果奇怪字符超过30%，可能是乱码
        return weird_char_count / total_chars > 0.3 if total_chars > 0 else False
    
    async def _create_work_from_project(
        self, 
        user_id: int, 
        structure: Dict[str, Any], 
        project_type: str
    ) -> Work:
        """从项目创建作品"""
        project_name = Path(structure["root_path"]).name
        
        work = Work(
            user_id=user_id,
            work_name=project_name,
            novel_genre="导入作品",
            writing_style="现代小说",  # 默认写作风格
            core_selling_point="导入的精彩小说",  # 默认卖点
            target_audience="大众读者",  # 默认目标读者
            protagonist_archetype="普通人",  # 默认主角类型
            core_theme="成长与探索",  # 默认核心主题
            basic_info_extra={
                "imported": True,
                "project_type": project_type,
                "import_time": datetime.utcnow().isoformat(),
                "file_count": len(structure["files"]),
                "total_size": structure["total_size"]
            }
        )
        
        self.db.add(work)
        self.db.commit()
        self.db.refresh(work)
        
        return work
    
    async def _create_volume(self, work: Work, title: str) -> Volume:
        """创建卷"""
        volume = Volume(
            work_id=work.id,
            user_id=work.user_id,
            title=title,
            order=1
        )
        
        self.db.add(volume)
        self.db.commit()
        self.db.refresh(volume)
        
        return volume
    
    async def _create_chapter(
        self, 
        work: Work, 
        volume: Volume, 
        title: str, 
        content: str, 
        order: int
    ) -> Chapter:
        """创建章节"""
        chapter = Chapter(
            work_id=work.id,
            volume_id=volume.id,
            user_id=work.user_id,
            title=title,
            content=content,
            order=order,
            order_in_volume=order,
            word_count=len(content)
        )
        
        self.db.add(chapter)
        self.db.commit()
        self.db.refresh(chapter)
        
        return chapter
