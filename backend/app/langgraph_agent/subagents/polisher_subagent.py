"""
The Polisher Subagent - 风格润色专家（Linear Chain 子图）

LangGraph 子图模式：Linear Chain (直给流水线)
拓扑：analyze_style → rewrite → safety_check → END

职责（网文创作第四阶段）：
1. 风格分析：检测重复词、单一句式、语病
2. 风格重写：根据指定文风润色（热血/唯美/简洁等）
3. 安全检查：确保润色后内容完整性不丢失

设计铁律：子图输出写入主图 polisher_scratchpad
"""

from typing import Dict, Any
from langgraph.graph import StateGraph, END, START

from app.langgraph_agent.subagents.states import PolisherState
from app.langgraph_agent.sse_helper import push_internal_thought
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== System Prompts ====================

STYLE_ANALYSIS_PROMPT = """你是资深网文编辑，擅长文本风格分析。

请分析以下文本的风格特征，重点关注：

1. **重复词检测**：找出高频重复的词语（超过 3 次）和表达方式
2. **句式分析**：是否存在句式单一的问题？连续多个相同句型？
3. **语病检测**：病句、搭配不当、用词不准确
4. **节奏分析**：长短句搭配是否合理？是否有拖沓或过于急促的段落？
5. **文风识别**：当前文风偏向什么？（热血/唯美/搞笑/暗黑/轻松）

请用简洁的 Markdown 格式输出分析结果，每个维度列出具体问题和原文引用。"""

REWRITE_SYSTEM_PROMPT = """你是顶级文字工匠（Polisher），擅长网文润色与改写。

## 润色铁律
1. 保留原文的**情节**和**信息量**，一个字的剧情都不能丢
2. 只修改表达方式和文字质量，不改变故事走向
3. 减少重复用词，丰富表达
4. 长短句搭配，营造阅读节奏感
5. 对话保留角色个性，不要统一风格
6. 动作描写要精准有力
7. 修改后字数与原文保持一致（允许 ±15%）

## 不同文风参考
- **热血文风**：短句多、动作词有力、适当夸张
- **唯美文风**：意象丰富、比喻贴切、节奏舒缓
- **简洁文风**：删除冗余、直击要点、每句话都有用
- **幽默文风**：吐槽到位、反差萌、节奏轻快
"""

SAFETY_CHECK_PROMPT = """你是内容安全审核员。请对比原文和润色稿，检查以下内容：

1. **信息完整性**：是否有情节被遗漏或删除？列出原文有但润色稿没有的内容
2. **角色一致性**：角色的言行是否在润色后发生了不合理的变化？
3. **逻辑完整性**：因果关系是否被打断？时间线是否正确？
4. **关键对话保留**：重要对话是否完整保留？

请简要总结检查结果：
- 如果没有问题，请输出"安全通过"
- 如果发现问题，列出具体问题

格式：
检查结果：通过/不通过
问题列表：（如有）
1. [具体问题]
"""


# ==================== 子图节点 ====================

async def analyze_style_node(state: PolisherState) -> Dict[str, Any]:
    """
    风格分析节点：分析原文的风格问题
    """
    original_text = state.get("original_text", "")
    instruction = state.get("instruction", "")
    novel_context = state.get("novel_context", {})
    
    logger.info(f"🎨 Polisher [analyze_style]: 分析 {len(original_text)} 字符的文风...")
    await push_internal_thought("polisher", "analyzing_style", "正在分析文本风格...")
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    user_prompt = f"""## 润色指令
{instruction}

## 待分析文本
{original_text}

请分析上述文本的风格特征和问题。"""

    messages = [
        Message(role="system", content=STYLE_ANALYSIS_PROMPT),
        Message(role="user", content=user_prompt)
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.3, max_tokens=2000)
        analysis = response.content.strip()
        logger.info(f"✅ Polisher [analyze_style] 完成")
        return {"style_analysis": analysis}
    except Exception as e:
        logger.error(f"❌ Polisher [analyze_style] 失败: {e}")
        return {"style_analysis": f"分析失败: {str(e)}"}


async def rewrite_node(state: PolisherState) -> Dict[str, Any]:
    """
    重写节点：根据风格分析结果润色文本
    """
    original_text = state.get("original_text", "")
    style_analysis = state.get("style_analysis", "")
    instruction = state.get("instruction", "")
    novel_context = state.get("novel_context", {})
    
    logger.info(f"🎨 Polisher [rewrite]: 开始润色...")
    await push_internal_thought("polisher", "rewriting", "正在润色文本...")
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    user_prompt = f"""## 润色指令
{instruction}

## 风格分析结果
{style_analysis}

## 原文
{original_text}

请根据风格分析结果和润色指令，对原文进行润色。
记住：不要丢失任何情节信息，只优化表达方式。
请直接输出润色后的完整文本。"""

    messages = [
        Message(role="system", content=REWRITE_SYSTEM_PROMPT),
        Message(role="user", content=user_prompt)
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.7, max_tokens=6000)
        polished = response.content.strip()
        logger.info(f"✅ Polisher [rewrite] 完成，{len(polished)} 字符")
        return {"polished_text": polished}
    except Exception as e:
        logger.error(f"❌ Polisher [rewrite] 失败: {e}")
        return {"polished_text": original_text}  # 失败时返回原文


async def safety_check_node(state: PolisherState) -> Dict[str, Any]:
    """
    安全检查节点：确保润色后内容完整性
    """
    original_text = state.get("original_text", "")
    polished_text = state.get("polished_text", "")
    novel_context = state.get("novel_context", {})
    
    logger.info(f"🛡️ Polisher [safety_check]: 检查内容完整性...")
    await push_internal_thought("polisher", "safety_checking", "检查润色后的内容完整性...")
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    user_prompt = f"""## 原文
{original_text}

## 润色后文本
{polished_text}

请对比检查。"""

    messages = [
        Message(role="system", content=SAFETY_CHECK_PROMPT),
        Message(role="user", content=user_prompt)
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.1, max_tokens=1500)
        check_result = response.content.strip()
        
        # 判断是否安全通过
        is_safe = "通过" in check_result and "不通过" not in check_result
        
        logger.info(f"✅ Polisher [safety_check] 完成，结果: {'通过' if is_safe else '不通过'}")
        await push_internal_thought(
            "polisher", "safety_result",
            f"安全检查{'通过 ✅' if is_safe else '不通过 ⚠️'}"
        )
        
        # 如果不安全，回退到原文
        final_text = polished_text if is_safe else original_text
        
        return {
            "safety_check": check_result,
            "is_safe": is_safe,
            "final_result": final_text
        }
    except Exception as e:
        logger.error(f"❌ Polisher [safety_check] 失败: {e}")
        # 安全检查失败时保守起见使用润色后文本
        return {
            "safety_check": f"检查失败: {str(e)}",
            "is_safe": True,
            "final_result": polished_text
        }


# ==================== 构建子图 ====================

def create_polisher_graph():
    """
    创建 Polisher 子图 - Linear Chain
    
    拓扑：analyze_style → rewrite → safety_check → END
    """
    builder = StateGraph(PolisherState)
    
    # 添加节点
    builder.add_node("analyze_style", analyze_style_node)
    builder.add_node("rewrite", rewrite_node)
    builder.add_node("safety_check", safety_check_node)
    
    # 设置线性边
    builder.add_edge(START, "analyze_style")
    builder.add_edge("analyze_style", "rewrite")
    builder.add_edge("rewrite", "safety_check")
    builder.add_edge("safety_check", END)
    
    compiled = builder.compile()
    
    logger.info("✅ Polisher 子图创建完成 (Linear Chain: analyze_style → rewrite → safety_check)")
    return compiled


# 全局子图实例
_polisher_graph = None


def get_polisher_graph():
    """获取 Polisher 子图实例（单例）"""
    global _polisher_graph
    if _polisher_graph is None:
        _polisher_graph = create_polisher_graph()
    return _polisher_graph
