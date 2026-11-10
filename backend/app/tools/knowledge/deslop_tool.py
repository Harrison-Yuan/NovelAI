"""
去AI味工具 — AI 味自检清单

定位：写作自检提示器（非 AI 来源判定器）。
扫描文本中的疑似 AI 味措辞/句式，给出可解释的修改建议，
帮助作者在交付前发现并修掉"AI 味"。不能作为"是否 AI 生成"的可靠判定依据。
"""

import re
from typing import Optional, Dict, Any
from app.tools.base import Tool, ToolParameter, ToolResult, ToolCategory, ParameterType, ErrorCode
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# ═══════════════════════════════════════════════════════════
# AI 指纹检测规则（对标 anti-ai-writing.md）
# ═══════════════════════════════════════════════════════════

# 一级高危词 — 必须替换
# 🔥 评估校准（2026-08，基于 ai_detection_samples 真实对照）：
# 移除人类文学/网文高频词「不禁/仿佛/宛如/只见/此时此刻/可谓是」——
# 鲁迅《故乡》"仿佛也就如此"、朱自清《背影》"不禁簌簌地流下眼泪"、
# 天下霸唱《鬼吹灯》"可谓是：九死南荒吾不恨"均命中，导致人类文本被误判 AI。
# 仅保留 AI 专属特征词（AI 味重、人类写作少用）。
BANNED_WORDS_L1 = [
    "映入眼帘", "心中暗道", "沉声道",
    "淡淡地说", "嘴角微扬", "不由自主",
    "目光如炬", "脸色一变", "说时迟那时快",
]

# 二级禁用词 — 根据上下文判断
BANNED_WORDS_L2 = [
    "缓缓", "轻轻", "微微", "淡淡",
]

# 弱化副词检测阈值（每千字）
# 🔥 评估校准：3 → 6（/千字）。天蚕土豆《斗破苍穹》"缓缓抬起头来""淡淡的妩媚"达 4/千字，
# 是 AI 时代前网文的正常文风，原阈值误报人类网文。
WEAK_ADVERB_THRESHOLD = 6
WEAK_ADVERBS = ["微微", "淡淡", "缓缓", "轻轻"]

# 章末总结体模式
# ⚠️ 这五条**不是这里发明的口径**。章尾禁项清单只有一个产地：
# `app/data/writing_rules/golden_three_chapters.json` 的「每章结尾铁律」（模型写之前读的那份）。
# 这里只是把其中可机器检的那五条落成正则，label 逐字对齐那份清单 ——
# 判据 `tests/test_craft_knowledge_single_source.py` T35 盯着这个集合（label ⊆ 清单），
# 改了清单不改这里，模型自检与 deslop 报告就会各说一套（§E6 不变量 3：同名两产地）。
# 那份清单里"平铺直叙（他睡着了/天亮了）"与"纯环境描写收尾"两条**故意没有对应正则**：
# 它们是叙事判断，正则抓不住，宁可少检也不假装检到了。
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
                "type": "疑似AI味用词",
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

    # ─── 汇总 ───
    high = [i for i in issues if i["severity"] == "high"]
    medium = [i for i in issues if i["severity"] == "medium"]
    low = [i for i in issues if i["severity"] == "low"]
    
    if not issues:
        summary = "✅ 未发现明显 AI 味"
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

async def deslop_chapter(
    chapter_id: Optional[str] = None,
    chapter_no: Optional[int] = None,
    text: Optional[str] = None,
    **kwargs
) -> ToolResult:
    """对章节文本进行 AI 味自检

    Args:
        chapter_id: 规范章节标识（chapter_00055），与 chapter_no 二选一
        chapter_no: 章节编号（正整数），与 chapter_id 二选一
        text: 直接传入文本（如果提供，跳过文件读取）
        **kwargs: 其他参数

    Returns:
        ToolResult.data = {
            "chapter_id": 检测对象是哪一章（提供了 text 时为 None）,
            "scan_result": {issues, summary, total_issues, severity_counts},
            "text_length": int,
            "pass": bool  # 是否通过自检
        }

    入参不再接受 chapter_order：它随插章/删章漂移，同一份报告会挂到别的章节上。
    """
    try:
        target_text = text
        checked_chapter_id: Optional[str] = None
        review_note = ""

        if not target_text:
            # 需要从文件读取
            from app.langgraph_agent.run_context import current_project_path
            from app.novel_services import chapter_utils

            project_path = current_project_path()
            if not project_path:
                return ToolResult(
                    success=False, error="未打开项目", error_code=ErrorCode.PROJECT_CLOSED
                )

            if chapter_id:
                chapter = chapter_utils.get_chapter_by_id(project_path, chapter_id)
                ref = chapter_id
            elif chapter_no is not None:
                chapter = chapter_utils.get_chapter(project_path, chapter_no)
                ref = f"chapter_no={chapter_no}"
            else:
                return ToolResult(
                    success=False,
                    error="必须提供 chapter_id（形如 chapter_00055）、chapter_no（整数）或 text 之一",
                    error_code=ErrorCode.INVALID_INPUT,
                )

            if not chapter:
                return ToolResult(
                    success=False, error=f"章节不存在: {ref}", error_code=ErrorCode.NOT_FOUND
                )

            checked_chapter_id = chapter.chapter_id
            target_text = chapter_utils.read_chapter(project_path, chapter.chapter_no)
            if not target_text:
                return ToolResult(
                    success=False,
                    error=f"章节文件不可读: {chapter.path.name}",
                    error_code=ErrorCode.NOT_FOUND,
                )

            # 下面这份报告评的是**磁盘上的正文**——而磁盘上此刻就是 AI 改过之后的那一版
            # （改动当场落盘，不再有"还没生效"这回事）。报告里因此包含了模型刚写进去的
            # 字，也包含了作者**尚未处置**的那些处：那几处随时可能被他退回原文。
            # 不说明这一点，它会照着报告去"修"一段自己没打算留下、而作者马上要撤走的文字。
            from app.services.chapter.chapter_proposal import (
                pending_review_note,
                rejected_review_note,
            )

            review_note = pending_review_note(
                project_path, chapter.chapter_no, target_text
            )
            # 被拒的那几处原话也还在正文里，于是它们正被这份报告逐字评一遍。
            # 不点出来，模型会照着"这里有 AI 味"去改一段作者已经明确不要的文字。
            review_note += rejected_review_note(
                project_path, chapter.chapter_no, target_text
            )

        # ─── 规则扫描 ───
        scan_result = _scan_ai_patterns(target_text)
        text_len = len(target_text)

        # ─── 构建报告 ───
        lines = [
            "## 🕵️ AI 味自检报告",
        ]
        if checked_chapter_id:
            lines.append(f"- 检测章节: {checked_chapter_id}")
        lines.append(f"- 文本长度: {text_len} 字")
        lines.append(f"- 自检结果: {scan_result['summary']}")
        lines.append("")
        if review_note:
            lines.append(review_note.strip())
            lines.append("")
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
                "chapter_id": checked_chapter_id,
                "scan_result": scan_result,
                "text_length": text_len,
                "pass": scan_result["total_issues"] == 0,
            },
            message="\n".join(lines),
        )

    except Exception as e:
        logger.error(f"❌ deslop_chapter 失败: {e}", exc_info=True)
        return ToolResult(success=False, error=f"检测失败: {str(e)}")


deslop_chapter_tool = Tool(
    name="deslop_chapter",
    description=(
        "AI 味自检清单：扫描文本中的疑似 AI 味措辞与句式"
        "（AI 味用词/弱化副词/章末总结体/叠加式描写/书面语/排比）。"
        "返回自检报告，包含问题类型、位置、严重程度与修改方向。"
        "适用于写完章节后自查去 AI 味；注意是改稿提示，不是 AI 来源判定。"
    ),
    category=ToolCategory.INSPECT,
    parameters=[
        ToolParameter(name="chapter_id", type=ParameterType.STRING,
                      description="规范章节标识（形如 chapter_00055，5 位零填充）。"
                                  "从 index_status / 章节列表 / 其它工具返回里取，不要自己拼。",
                      required=False),
        ToolParameter(name="chapter_no", type=ParameterType.INTEGER,
                      description="章节编号（正整数，与 chapter_id 同一个身份的另一种写法），"
                                  "与 chapter_id 二选一",
                      required=False),
        ToolParameter(name="text", type=ParameterType.STRING,
                      description="直接传入待检测文本（提供时跳过文件读取）", required=False),
    ],
    function=deslop_chapter,
)
