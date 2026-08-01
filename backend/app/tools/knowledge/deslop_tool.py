"""
去AI味工具 — 检测并报告写作中的 AI 痕迹

双模引擎：
1. 规则模式（零 LLM 调用）：正则匹配 + 计数统计，检测 AI 高频词/弱化副词/排比等
2. LLM 模式（可选）：调用 Flash LLM 检测最难识别的"解释腔/上帝视角"

对标 oh-story-claudecode 的 /story-deslop skill 和 anti-ai-writing.md 参考文档
"""

import re
from typing import Optional, Dict, Any, List
from app.tools.base import ToolResult, ToolCategory
from app.tools.decorators import tool
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# ═══════════════════════════════════════════════════════════
# AI 指纹检测规则（对标 anti-ai-writing.md）
# ═══════════════════════════════════════════════════════════

# 一级高危词 — 必须替换
BANNED_WORDS_L1 = [
    "不禁", "仿佛", "宛如", "映入眼帘", "心中暗道", "沉声道",
    "淡淡地说", "嘴角微扬", "不由自主", "只见", "此时此刻",
    "目光如炬", "脸色一变", "说时迟那时快", "可谓是",
]

# 二级禁用词 — 根据上下文判断
BANNED_WORDS_L2 = [
    "缓缓", "轻轻", "微微", "淡淡",
]

# 弱化副词检测阈值（每千字）
WEAK_ADVERB_THRESHOLD = 3
WEAK_ADVERBS = ["微微", "淡淡", "缓缓", "轻轻"]

# 章末总结体模式
CHAPTER_END_PATTERNS = [
    (r"他终于明[白悟]了", "总结式感悟"),
    (r"这一[夜日刻].*注定", "升华式感叹"),
    (r"人生就[是像]这[样般]", "哲理式收尾"),
    (r"他不知道的[是，]", "伏笔式预告"),
    (r"更大的(风暴|危险|挑战).*即将", "预告腔"),
]

# 叠加式描写检测（发生层→感知层→反应层）
OVERLAP_PATTERNS = [
    (r"(手|肩膀|腿|身体|全身).*(抖|颤|僵硬)", "身体反应"),
    (r"(感到|觉得|意识|察觉|发现)", "感知层告知"),
    (r"(心[里头中]|脑海|胸口|心底)", "心理描写告知"),
]

# 论文体/书面语模式
ESSAY_PATTERNS = [
    (r"\b(由此可见|不难看出|事实上|综上所述|换言之)\b", "论文体"),
    (r"\b(于是乎|与此同时|从而|进而|因而|诚然)\b", "书面语连词"),
    (r"\b(机制|结构|逻辑|体系|框架)\b", "分析性用词"),
]

# 三连排比检测 — 连续 3 行以上以"他/她"开头
TRIPLET_PATTERN = re.compile(r'^[他她].*[。！？]$', re.MULTILINE)


def _scan_ai_patterns(text: str) -> Dict[str, Any]:
    """规则模式扫描 — 零 LLM 调用
    
    Returns:
        {
            "issues": [{"type": "...", "detail": "...", "count": int, "severity": "high|medium"}],
            "summary": "3 个高危问题，5 个中危问题",
            "total_issues": 8,
        }
    """
    issues = []
    word_count = len(text.strip())
    # 忽略 frontmatter（# 标题行）
    body = text
    if body.startswith('#') and '\n\n' in body:
        body = body[body.index('\n\n')+2:]
    
    # ─── 一级高危词 ───
    for word in BANNED_WORDS_L1:
        count = body.count(word)
        if count > 0:
            issues.append({
                "type": "AI高频词",
                "detail": f"「{word}」出现 {count} 次",
                "count": count,
                "severity": "high",
            })
    
    # ─── 二级禁用词(弱化副词) ───
    weak_count = 0
    for adv in WEAK_ADVERBS:
        weak_count += body.count(adv)
    per_k = (weak_count / max(word_count, 1)) * 1000
    if per_k > WEAK_ADVERB_THRESHOLD:
        issues.append({
            "type": "弱化副词",
            "detail": f"弱化副词密度 {per_k:.1f}/千字（阈值 {WEAK_ADVERB_THRESHOLD}），共 {weak_count} 次",
            "count": weak_count,
            "severity": "medium",
        })
    
    # ─── 章末总结体 ───
    for pattern, desc in CHAPTER_END_PATTERNS:
        m = re.search(pattern, body)
        if m:
            issues.append({
                "type": "章末总结体",
                "detail": f"{desc}: 「{m.group(0)[:30]}...」",
                "count": 1,
                "severity": "high",
            })
    
    # ─── 叠加式描写 ───
    for pattern, desc in OVERLAP_PATTERNS:
        matches = re.findall(pattern, body)
        if len(matches) > 0:
            issues.append({
                "type": "叠加式描写",
                "detail": f"{desc} 出现 {len(matches)} 次",
                "count": len(matches),
                "severity": "medium",
            })
    
    # ─── 论文体/书面语 ───
    for pattern, desc in ESSAY_PATTERNS:
        matches = re.findall(pattern, body)
        if len(matches) > 0:
            issues.append({
                "type": "书面语/论文体",
                "detail": f"{desc}: {matches}",
                "count": len(matches),
                "severity": "medium",
            })
    
    # ─── 三连排比 ───
    lines = body.split('\n')
    triplet_count = 0
    i = 0
    while i < len(lines) - 2:
        if (TRIPLET_PATTERN.match(lines[i].strip()) and 
            TRIPLET_PATTERN.match(lines[i+1].strip()) and
            TRIPLET_PATTERN.match(lines[i+2].strip())):
            triplet_count += 1
            i += 3
        else:
            i += 1
    if triplet_count > 0:
        issues.append({
            "type": "三连排比",
            "detail": f"发现 {triplet_count} 处连续排比段落",
            "count": triplet_count,
            "severity": "low",
        })

    # ─── 高频 AI 对比句式（对标 oh-story check-ai-patterns.js）───
    # 检测 "不是A而是B" / "不是A，而是B" 等高频 AI 对比结构
    not_is_pattern = re.compile(r'不是.{1,40}(而是|是)', re.DOTALL)
    not_is_count = len(not_is_pattern.findall(body))
    if not_is_count > 0:
        issues.append({
            "type": "AI对比句式",
            "detail": f"「不是X而是Y」对比结构出现 {not_is_count} 次（高频AI指纹，建议删掉否定铺垫直接写后项）",
            "count": not_is_count,
            "severity": "medium",
        })
    
    # ─── 汇总 ───
    high = [i for i in issues if i["severity"] == "high"]
    medium = [i for i in issues if i["severity"] == "medium"]
    low = [i for i in issues if i["severity"] == "low"]
    
    if not issues:
        summary = "✅ 未检测到 AI 痕迹"
    else:
        parts = []
        if high: parts.append(f"{len(high)} 个高危问题")
        if medium: parts.append(f"{len(medium)} 个中危问题")
        if low: parts.append(f"{len(low)} 个低危问题")
        summary = "，".join(parts)
    
    return {
        "issues": issues,
        "summary": summary,
        "total_issues": len(issues),
        "severity_counts": {"high": len(high), "medium": len(medium), "low": len(low)},
    }


# ═══════════════════════════════════════════════════════════
# 工具定义
# ═══════════════════════════════════════════════════════════

@tool(
    name="deslop_chapter",
    description=(
        "检测章节文本中的 AI 写作痕迹（AI 高频词/弱化副词/章末总结体/叠加式描写/书面语/排比）。"
        "返回检测报告，包含问题类型、位置、严重程度。"
        "适用于写完章节后进行质量自检。"
    ),
    category=ToolCategory.INSPECT,
    parameters=[
        {"name": "chapter_order", "type": "integer",
         "description": "章节序号（如 55），与 chapter_id 二选一，优先使用", "required": False},
        {"name": "chapter_id", "type": "string",
         "description": "章节 ID（如 chapter_00055），与 chapter_order 二选一", "required": False},
        {"name": "text", "type": "string",
         "description": "直接传入待检测文本（提供时跳过文件读取）", "required": False},
    ],
)
async def deslop_chapter(
    chapter_id: Optional[str] = None,
    chapter_order: Optional[int] = None,
    text: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """对章节文本进行 AI 痕迹检测

    Args:
        chapter_id: 章节 ID（如 chapter_00001），与 chapter_order 二选一
        chapter_order: 章节序号（如 201），优先使用
        text: 直接传入文本（如果提供，跳过文件读取）
        **kwargs: 其他参数

    Returns:
        ToolResult.data = {
            "scan_result": {issues, summary, total_issues, severity_counts},
            "text_length": int,
            "pass": bool  # 是否通过检测
        }
    """
    try:
        target_text = text
        
        if not target_text:
            # 需要从文件读取
            from app.services.project.project_context import project_context
            from app.novel_services.chapter_utils import get_chapter_by_order, get_chapter_by_id
            from app.novel_services.data.chapter_reader import ChapterFileReader

            project_path = project_context.get_project_path()
            if not project_path:
                return ToolResult(success=False, error="未打开项目")

            chapter_info = None
            if chapter_order is not None:
                chapter_info = get_chapter_by_order(project_path, chapter_order)
            elif chapter_id:
                chapter_info = get_chapter_by_id(project_path, chapter_id)

            if not chapter_info:
                return ToolResult(success=False, error="章节不存在")

            cid = chapter_info["chapter_id"]
            target_text = ChapterFileReader.read_chapter(project_path, cid)
            if not target_text:
                return ToolResult(success=False, error=f"章节文件不存在: {cid}")

        # ─── 规则扫描 ───
        scan_result = _scan_ai_patterns(target_text)
        text_len = len(target_text)

        # ─── 构建报告 ───
        lines = [
            f"## 🕵️ AI 痕迹检测报告",
            f"- 文本长度: {text_len} 字",
            f"- 检测结果: {scan_result['summary']}",
            "",
        ]
        if scan_result["issues"]:
            lines.append("### 发现的问题")
            for issue in scan_result["issues"]:
                icon = "🔴" if issue["severity"] == "high" else ("🟡" if issue["severity"] == "medium" else "⚪")
                lines.append(f"- {icon} [{issue['type']}] {issue['detail']}")

            lines.append("")
            lines.append("### 修复建议")
            if scan_result["severity_counts"]["high"] > 0:
                lines.append("1. **优先修复高危问题** — 用具体动作/细节替换禁用词")
            if scan_result["severity_counts"]["medium"] > 0:
                lines.append("2. **调整弱化副词密度** — 删掉一半，用具体描写替代")
            lines.append("3. **用 edit_file 逐个修复** — 不要重写整章，精准替换问题段落")

        return ToolResult(
            success=True,
            data={
                "scan_result": scan_result,
                "text_length": text_len,
                "pass": scan_result["total_issues"] == 0,
            },
            message="\n".join(lines),
        )

    except Exception as e:
        logger.error(f"❌ deslop_chapter 失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"检测失败: {str(e)}")
