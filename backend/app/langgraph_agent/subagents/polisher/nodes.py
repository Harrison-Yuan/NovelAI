"""
Polisher 子图节点 - Linear Chain

节点：
- analyze_style_node: 程序化统计（高频词/句式分布） + LLM 分析
- rewrite_node: 分段润色 + 保留对话风格 + 直接输出结果
"""

import re
import json
from typing import Dict, Any
from collections import Counter

from app.langgraph_agent.subagents.states import PolisherState
from app.langgraph_agent.subagents.polisher.prompts import (
    STYLE_ANALYSIS_PROMPT, REWRITE_PROMPT
)
from app.langgraph_agent.sse import push_content, push_metadata, push_log
from app.langgraph_agent.token_budget import (
    polisher_analyze_max_tokens,
    polisher_rewrite_max_tokens,
    get_worker_model,
)
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== 程序化文本分析工具 ====================

def _count_word_frequency(text: str, min_count: int = 3) -> list:
    """统计高频词（出现 >= min_count 次的词语）"""
    # 提取 2-4 字词语（简单的中文分词）
    words = re.findall(r'[\u4e00-\u9fff]{2,4}', text)
    counter = Counter(words)
    return [
        {"word": word, "count": count}
        for word, count in counter.most_common(20)
        if count >= min_count
    ]


def _analyze_sentence_structure(text: str) -> Dict[str, Any]:
    """分析句式结构"""
    # 按句号/感叹号/问号分句
    sentences = re.split(r'[。！？]', text)
    sentences = [s.strip() for s in sentences if s.strip()]

    if not sentences:
        return {"total": 0, "avg_length": 0, "short_ratio": 0, "long_ratio": 0}

    lengths = [len(s) for s in sentences]
    total = len(sentences)
    avg_length = sum(lengths) / total

    short_count = sum(1 for l in lengths if l < 15)
    long_count = sum(1 for l in lengths if l > 60)

    return {
        "total": total,
        "avg_length": round(avg_length, 1),
        "short_ratio": round(short_count / total, 2),
        "long_ratio": round(long_count / total, 2),
        "shortest": min(lengths) if lengths else 0,
        "longest": max(lengths) if lengths else 0
    }


# ==================== 子图节点 ====================

async def analyze_style_node(state: PolisherState) -> Dict[str, Any]:
    """
    风格分析节点

    增强：
    1. 程序化统计：高频词、句式分布
    2. LLM 分析：语病检测、文风识别
    3. 从 novel_context 读取目标文风
    4. 输出结构化风格报告
    """
    original_text = state.get("original_text", "")
    instruction = state.get("instruction", "")
    novel_context = state.get("novel_context", {})

    if not original_text:
        logger.warning("⚠️ Polisher [analyze]: 没有待润色文本")
        return {"style_analysis": "无待润色文本", "final_result": ""}

    logger.info(f"� Polisher [analyze]: 分析 {len(original_text)} 字文本...")
    await push_log(f"正在分析文本风格（{len(original_text)} 字）...", log_type="thought", internal_agent="Polisher")

    # 1. 程序化统计
    high_freq_words = _count_word_frequency(original_text)
    sentence_stats = _analyze_sentence_structure(original_text)

    programmatic_report = f"""### 程序化统计
- 总字数: {len(original_text)}
- 句子数量: {sentence_stats['total']}
- 平均句长: {sentence_stats['avg_length']} 字
- 短句占比: {sentence_stats['short_ratio']:.0%}（<15字）
- 长句占比: {sentence_stats['long_ratio']:.0%}（>60字）
- 最长句: {sentence_stats['longest']} 字
"""

    if high_freq_words:
        programmatic_report += "\n### 高频词（≥3次)\n"
        for item in high_freq_words[:10]:
            programmatic_report += f"- 「{item['word']}」出现 {item['count']} 次\n"

    # 2. LLM 分析
    llm = get_llm_provider(get_worker_model())  # Worker 层统一用 V4 Flash

    target_style = ""
    if isinstance(novel_context, dict):
        writing_style = novel_context.get("writing_style", "")
        if writing_style:
            target_style = f"\n## 目标文风参考\n{writing_style}\n"

    analysis_prompt = STYLE_ANALYSIS_PROMPT.format(
        text=original_text[:5000],
        target_style=target_style
    )

    messages = [
        Message(role="system", content="你是专业的文学编辑。"),
        Message(role="user", content=analysis_prompt)
    ]

    try:
        response = await llm.chat(messages, temperature=0.2, max_tokens=polisher_analyze_max_tokens())
        llm_analysis = response.content.strip()

        # 合并程序化 + LLM 分析
        full_analysis = f"{programmatic_report}\n### LLM 分析\n{llm_analysis}"

        logger.info(f"✅ Polisher [analyze] 完成")
        await push_log(f"风格分析完成，发现 {len(high_freq_words)} 个高频词", log_type="thought", internal_agent="Polisher")
        return {"style_analysis": full_analysis}
    except Exception as e:
        logger.error(f"❌ Polisher [analyze] LLM 分析失败: {e}")
        return {"style_analysis": programmatic_report}


async def rewrite_node(state: PolisherState) -> Dict[str, Any]:
    """
    润色节点
    
    🔥 简化：直接输出润色结果，不再回退原文
    1. 在 prompt 中注入风格分析结果
    2. 对话段落特殊处理：保留角色说话风格
    3. 保留原文的段落结构
    """
    from app.langgraph_agent.sse import push_content, push_metadata, push_log
    
    original_text = state.get("original_text", "")
    style_analysis = state.get("style_analysis", "")
    instruction = state.get("instruction", "")
    novel_context = state.get("novel_context", {})

    logger.info(f"✨ Polisher [rewrite]: 正在润色 {len(original_text)} 字...")
    await push_log("正在进行文本润色...", log_type="thought", internal_agent="Polisher")

    llm = get_llm_provider(get_worker_model())  # Worker 层统一用 V4 Flash

    rewrite_prompt = REWRITE_PROMPT.format(
        style_analysis=style_analysis[:2000],
        instruction=instruction,
        original_text=original_text[:8000]
    )

    messages = [
        Message(role="system", content=rewrite_prompt),
        Message(role="user", content="请输出润色后的完整文本。")
    ]

    try:
        response = await llm.chat(messages, temperature=0.5, max_tokens=polisher_rewrite_max_tokens())
        polished = response.content.strip()

        logger.info(f"✅ Polisher [rewrite] 完成，{len(polished)} 字（原 {len(original_text)}）")
        
        # 🔥 流式推送润色结果
        await push_content(f"\n\n✨ **润色完成**\n\n")
        await push_content(f"📊 原文: {len(original_text)} 字 → 润色后: {len(polished)} 字\n\n")
        await push_content(f"---\n\n{polished}\n\n")
        
        await push_log(f"润色完成，{len(polished)} 字", log_type="thought", internal_agent="Polisher")
        
        # 🔥 直接输出润色结果
        return {
            "polished_text": polished,
            "final_result": polished  # 直接设置为final_result
        }
    except Exception as e:
        logger.error(f"❌ Polisher [rewrite] 失败: {e}")
        # 失败时返回原文
        return {
            "polished_text": original_text,
            "final_result": original_text
        }


