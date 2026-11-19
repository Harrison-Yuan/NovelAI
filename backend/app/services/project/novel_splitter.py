"""TXT 拆分器 —— 从整本 TXT 里找出章节切点、切出各章正文。

职责边界：纯文本进、纯文本出。不碰数据库、不写文件。
导入落盘的唯一入口是 ChapterStore（领编号 + 标题投影命名 + 登记 chapters.json），
所以这里也不存在"另一套导入流程"。
"""
import re
from typing import Any, Dict, List

from app.core.logging_config import get_logger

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
    r'^[ \t]*Chapter\s+[IVX\d]+[\s：:]*([^\n]*)',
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
                f"🚨 章节间隔异常: 第{max_idx+1}个候选与第{max_idx+2}个候选之间 "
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
