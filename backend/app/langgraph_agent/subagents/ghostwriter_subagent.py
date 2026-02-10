"""
The Ghostwriter Subagent - 剧情写作专家（Reflection 子图）

LangGraph 子图模式：Reflection (写-评-改 循环)
拓扑：draft → critic → router(score ≥ 85 → END, else → refine → critic)

职责（网文创作第三阶段 - 主战场）：
1. 根据大纲 + 设定生成正文初稿
2. 内部自我审视（Critic Loop）
3. 迭代修改直到质量达标
4. 黄金三章特殊处理

设计铁律：子图输出写入主图 draft_scratchpad
"""

from typing import Dict, Any, Literal
from langgraph.graph import StateGraph, END, START

from app.langgraph_agent.subagents.states import GhostwriterState
from app.langgraph_agent.sse_helper import push_internal_thought
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== System Prompts ====================

DRAFT_SYSTEM_PROMPT = """你是顶级网文写手（Ghostwriter），擅长创作引人入胜的网文正文。

## 创作铁律
1. **严格按照大纲/细纲的情节节拍（Beat）顺序推进**，不要自行添加或跳过
2. 对话占比 30-40%，避免大段独白或大段描写
3. 每 500 字必须有一个"钩子"（悬念、反转、金句）
4. 人物言行必须符合人设（参考角色设定）
5. 网文节奏铁律：快节奏推进，少废话，多冲突
6. 场景描写要简洁有力，用动作和对话推动剧情
7. 结尾必须留悬念或钩子，让读者想看下一章

## 黄金三章原则（如果是前三章）
- 第一章第一段必须制造强冲突或悬念
- 每章结尾必须留下阅读钩子
- 避免大段世界观描写，融入剧情展示
- 前三章内必须让读者对主角产生认同感

## 文风要求
- 语言干练有力，不啰嗦
- 善用短句制造紧张感
- 对话要有个性，不同角色说话方式不同
- 适当使用网文常见修辞（但不要用烂梗）
"""

CRITIC_SYSTEM_PROMPT = """你是严格的网文编辑（Critic），负责审查初稿质量。

## 审查维度及权重
1. **大纲覆盖率**（30%）：是否覆盖了大纲中所有情节 Beat？有无遗漏？
2. **逻辑一致性**（25%）：前后是否矛盾？因果关系是否合理？
3. **人物 OOC**（20%）：角色言行是否符合人设？对话是否有个性？
4. **节奏感**（15%）：是否拖沓或过快？高潮和铺垫的比例是否合理？
5. **钩子密度**（10%）：每 500 字是否有吸引读者继续阅读的钩子？

## 评分标准
- 90-100：优秀，可以直接使用
- 85-89：良好，小瑕疵不影响阅读
- 70-84：合格，但有明显需要改进的地方
- 60-69：不合格，需要重大修改
- 60 以下：需要重写

## 输出要求
请严格按照以下格式输出（纯文本，不要 JSON）：

评分：XX/100

主要问题：
1. [问题描述]
2. [问题描述]

优点：
1. [优点描述]

修改建议：
1. [具体的修改建议]
2. [具体的修改建议]
"""


# ==================== 子图节点 ====================

async def draft_node(state: GhostwriterState) -> Dict[str, Any]:
    """
    Draft 节点：生成初稿
    
    输入：instruction + outline + lore_context
    输出：draft 文本
    """
    instruction = state.get("instruction", "")
    outline = state.get("outline", "")
    lore_context = state.get("lore_context", "")
    novel_context = state.get("novel_context", {})
    iteration = state.get("iteration", 0)
    
    logger.info(f"✍️ Ghostwriter [draft]: 第 {iteration + 1} 轮创作...")
    await push_internal_thought("ghostwriter", "drafting", f"正在创作初稿（第 {iteration + 1} 轮）...")
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    # 构建创作提示
    context_parts = []
    if outline:
        context_parts.append(f"## 大纲/细纲\n{outline}")
    if lore_context:
        context_parts.append(f"## 设定与前文资料\n{lore_context}")
    
    context_section = "\n\n".join(context_parts) if context_parts else "（无前置资料，请根据指令自由创作）"
    
    user_prompt = f"""## 创作指令
{instruction}

{context_section}

请根据以上信息创作正文。要求：
- 严格按照大纲节拍推进
- 字数控制在 2000-4000 字
- 确保有足够的对话和冲突
- 结尾留下悬念钩子"""

    messages = [
        Message(role="system", content=DRAFT_SYSTEM_PROMPT),
        Message(role="user", content=user_prompt)
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.8, max_tokens=6000)
        draft = response.content.strip()
        logger.info(f"✅ Ghostwriter [draft] 完成，{len(draft)} 字符")
        return {"draft": draft, "iteration": iteration + 1}
    except Exception as e:
        logger.error(f"❌ Ghostwriter [draft] 失败: {e}")
        return {"draft": f"创作失败: {str(e)}", "iteration": iteration + 1}


async def critic_node(state: GhostwriterState) -> Dict[str, Any]:
    """
    Critic 节点：自我审视，评分 + 反馈
    
    输入：draft + outline
    输出：critic_score + critic_feedback
    """
    draft = state.get("draft", "")
    outline = state.get("outline", "")
    instruction = state.get("instruction", "")
    novel_context = state.get("novel_context", {})
    iteration = state.get("iteration", 0)
    
    logger.info(f"🔍 Ghostwriter [critic]: 第 {iteration} 轮审视...")
    await push_internal_thought("ghostwriter", f"critic_round_{iteration}", f"第 {iteration} 轮自我审视...")
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    user_prompt = f"""请审查以下初稿的质量。

## 创作指令
{instruction}

## 大纲要求
{outline if outline else "（无特定大纲）"}

## 待审查初稿
{draft}

请按照审查维度进行评分和反馈。"""

    messages = [
        Message(role="system", content=CRITIC_SYSTEM_PROMPT),
        Message(role="user", content=user_prompt)
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.3, max_tokens=2000)
        feedback = response.content.strip()
        
        # 从反馈中提取评分
        score = _extract_score(feedback)
        
        logger.info(f"✅ Ghostwriter [critic] 完成，评分: {score}/100")
        await push_internal_thought(
            "ghostwriter", f"critic_result_{iteration}",
            f"第 {iteration} 轮审视完成，评分: {score}/100"
        )
        
        return {"critic_score": score, "critic_feedback": feedback}
    except Exception as e:
        logger.error(f"❌ Ghostwriter [critic] 失败: {e}")
        # 失败时给一个通过分数，避免死循环
        return {"critic_score": 85, "critic_feedback": f"审视失败: {str(e)}"}


async def refine_node(state: GhostwriterState) -> Dict[str, Any]:
    """
    Refine 节点：根据 Critic 反馈修改初稿
    
    输入：draft + critic_feedback
    输出：修改后的 draft
    """
    draft = state.get("draft", "")
    feedback = state.get("critic_feedback", "")
    novel_context = state.get("novel_context", {})
    iteration = state.get("iteration", 0)
    
    logger.info(f"✍️ Ghostwriter [refine]: 第 {iteration} 轮修改...")
    await push_internal_thought("ghostwriter", "refining", f"正在根据审视意见修改（第 {iteration} 轮）...")
    
    model = novel_context.get("model", "deepseek") if isinstance(novel_context, dict) else "deepseek"
    llm = get_llm_provider(model)
    
    user_prompt = f"""请根据编辑反馈修改以下初稿。

## 编辑反馈
{feedback}

## 当前初稿
{draft}

请修改初稿，重点解决编辑指出的问题。
注意：
- 保留原稿的优点
- 只修改有问题的部分，不要全部重写
- 修改后的字数与原稿保持一致（允许 ±10%）
- 确保修改后整体流畅，没有断裂感

请直接输出修改后的完整正文。"""

    messages = [
        Message(role="system", content=DRAFT_SYSTEM_PROMPT),
        Message(role="user", content=user_prompt)
    ]
    
    try:
        response = await llm.chat(messages, temperature=0.7, max_tokens=6000)
        refined = response.content.strip()
        logger.info(f"✅ Ghostwriter [refine] 完成，{len(refined)} 字符")
        return {"draft": refined}
    except Exception as e:
        logger.error(f"❌ Ghostwriter [refine] 失败: {e}")
        # 失败时保持原稿不变
        return {"draft": draft}


async def output_node(state: GhostwriterState) -> Dict[str, Any]:
    """
    Output 节点：整理最终输出
    """
    draft = state.get("draft", "")
    score = state.get("critic_score", 0)
    iteration = state.get("iteration", 0)
    
    logger.info(f"✅ Ghostwriter [output]: 最终评分 {score}/100，经过 {iteration} 轮迭代")
    await push_internal_thought(
        "ghostwriter", "result",
        f"创作完成，最终评分: {score}/100（{iteration} 轮迭代）"
    )
    
    return {"final_result": draft}


# ==================== 路由函数 ====================

def should_continue(state: GhostwriterState) -> Literal["refine", "output"]:
    """
    Reflection 路由：评分 ≥ 85 或迭代次数用完 → output，否则 → refine
    """
    score = state.get("critic_score", 0)
    iteration = state.get("iteration", 0)
    max_iterations = state.get("max_iterations", 3)
    
    if score >= 85:
        logger.info(f"✅ 评分达标 ({score} ≥ 85)，输出最终结果")
        return "output"
    
    if iteration >= max_iterations:
        logger.warning(f"⚠️ 迭代次数用完 ({iteration}/{max_iterations})，强制输出")
        return "output"
    
    logger.info(f"🔄 评分不足 ({score} < 85)，进入修改轮次")
    return "refine"


# ==================== 辅助函数 ====================

def _extract_score(feedback: str) -> int:
    """从 Critic 反馈中提取评分"""
    import re
    
    # 尝试多种格式匹配
    patterns = [
        r'评分[：:]\s*(\d+)',
        r'(\d+)\s*/\s*100',
        r'(\d+)\s*分',
        r'score[：:]\s*(\d+)',
    ]
    
    for pattern in patterns:
        match = re.search(pattern, feedback, re.IGNORECASE)
        if match:
            score = int(match.group(1))
            if 0 <= score <= 100:
                return score
    
    # 默认返回 75 分（需要修改但不至于太差）
    logger.warning("⚠️ 无法从 Critic 反馈中提取评分，默认 75 分")
    return 75


# ==================== 构建子图 ====================

def create_ghostwriter_graph():
    """
    创建 Ghostwriter 子图 - Reflection 模式
    
    拓扑：draft → critic → (score ≥ 85?) → output / refine → critic ↩
    """
    builder = StateGraph(GhostwriterState)
    
    # 添加节点
    builder.add_node("draft", draft_node)
    builder.add_node("critic", critic_node)
    builder.add_node("refine", refine_node)
    builder.add_node("output", output_node)
    
    # 设置边
    builder.add_edge(START, "draft")
    builder.add_edge("draft", "critic")
    
    # 🔥 Reflection 核心：条件路由
    builder.add_conditional_edges(
        "critic",
        should_continue,
        {
            "refine": "refine",
            "output": "output"
        }
    )
    
    # refine 完成后回到 critic 重新评审
    builder.add_edge("refine", "critic")
    
    # output → END
    builder.add_edge("output", END)
    
    compiled = builder.compile()
    
    logger.info("✅ Ghostwriter 子图创建完成 (Reflection: draft → critic ⇄ refine → output)")
    return compiled


# 全局子图实例
_ghostwriter_graph = None


def get_ghostwriter_graph():
    """获取 Ghostwriter 子图实例（单例）"""
    global _ghostwriter_graph
    if _ghostwriter_graph is None:
        _ghostwriter_graph = create_ghostwriter_graph()
    return _ghostwriter_graph
