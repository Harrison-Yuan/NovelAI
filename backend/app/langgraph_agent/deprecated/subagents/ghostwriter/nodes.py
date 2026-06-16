"""
Ghostwriter 子图节点 - Reflection 模式

增强版节点：
- draft_node: 注入角色说话方式 + 前文衔接 + 文风设定
- critic_node: 5 维度结构化评分
- refine_node: 精准引用问题段落修改
- output_node: 汇总输出

🔥 缓存优化：使用 prompt_cache_utils.build_messages_for_deepseek()
   token 参数统一来源: app.langgraph_agent.token_budget
"""

from typing import Dict, Any, Literal

from app.langgraph_agent.subagents.states import GhostwriterState
from app.langgraph_agent.subagents.ghostwriter.prompts import (
    DRAFT_STATIC_RULES, DRAFT_DYNAMIC_CONTEXT_TPL,
    CRITIC_SYSTEM_PROMPT,
    REFINE_STATIC_RULES, REFINE_DYNAMIC_CONTEXT_TPL,
    DRAFT_SYSTEM_PROMPT, REFINE_SYSTEM_PROMPT,
)
from app.langgraph_agent.subagents.ghostwriter.utils import (
    extract_critic_score, format_issues_for_refine, format_strengths_for_refine
)
from app.langgraph_agent.sse import push_content, push_metadata, push_log
from app.langgraph_agent.token_budget import (
    ghostwriter_draft_max_tokens,
    ghostwriter_refine_max_tokens,
    ghostwriter_critic_max_tokens,
    GHOSTWRITER_MAX_ITERATIONS,
    GHOSTWRITER_WORDCOUNT_MIN_RATIO,
    GHOSTWRITER_WORDCOUNT_EXPAND_RATIO,
    GHOSTWRITER_WORDCOUNT_TARGET_TOLERANCE,
    get_worker_model,
)
from langsmith import traceable
from app.llm.factory import get_llm_provider
from app.llm.base import Message
from app.llm.prompt_cache_utils import (
    build_messages_for_deepseek,
    register_static_block,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 启动时注册静态块，让内容变化时能输出警告
_draft_static_block = register_static_block("ghostwriter:draft", DRAFT_STATIC_RULES)
_refine_static_block = register_static_block("ghostwriter:refine", REFINE_STATIC_RULES)
_critic_static_block = register_static_block("ghostwriter:critic", CRITIC_SYSTEM_PROMPT)


@traceable(name="ghostwriter_draft", run_type="chain", metadata={"component": "ghostwriter"})
async def draft_node(state: GhostwriterState) -> Dict[str, Any]:
    """
    Draft 节点：生成初稿

    增强：
    1. 从 lore_context 提取角色信息注入 prompt
    2. 从 outline（architect_scratchpad）作为 Beat 参照
    3. 动态注入文风设定（从 novel_context）
    4. 如果有前文内容，添加续写衔接段
    5. 🔥 从 instruction 中提取用户指定的字数要求
    """
    import re
    
    instruction = state.get("instruction", "")
    lore_context = state.get("lore_context", "")
    outline = state.get("outline", "")
    novel_context = state.get("novel_context", {})
    iteration = state.get("iteration", 0)
    content_type = state.get("content_type", "draft")  # 🔥 从状态获取内容类型，默认为 draft

    # 🔥 根据 content_type 确定模式（不再使用关键词匹配）
    is_outline_mode = (content_type == "outline")
    mode_label = "细纲" if is_outline_mode else "初稿"
    
    logger.info(f"✍️ Ghostwriter [draft]: 第 {iteration + 1} 轮，正在生成{mode_label}（content_type={content_type}）...")
    await push_log(f"第 {iteration + 1} 轮：正在创作{mode_label}...", log_type="thought", internal_agent="Ghostwriter")

    llm = get_llm_provider(get_worker_model())  # Worker 层统一用 V4 Flash

    # 构建上下文片段
    lore_section = lore_context[:4000] if lore_context else "（暂无角色设定资料，请按指令自由创作）"
    outline_section = outline[:3000] if outline else "（暂无大纲，请按指令自由创作）"

    # 文风设定
    style_context = ""
    if isinstance(novel_context, dict):
        writing_style = novel_context.get("writing_style", "")
        if writing_style:
            style_context = f"\n## 本作品文风参考\n{writing_style}\n"

    # 续写衔接
    continuation_context = ""
    if isinstance(novel_context, dict):
        prev_tail = novel_context.get("previous_chapter_tail", "")
        if prev_tail:
            continuation_context = f"\n## 前文衔接（续写请自然衔接以下内容）\n...{prev_tail[-500:]}\n"

    # 🔥 提取用户指定的字数要求
    target_word_count = None
    word_count_patterns = [
        r'(\d+)\s*字',  # "2000字"
        r'字数[：:]\s*(\d+)',  # "字数：2000"
        r'控制在\s*(\d+)\s*字',  # "控制在2000字"
        r'(\d+)\s*words?',  # "2000 words"
    ]
    
    for pattern in word_count_patterns:
        match = re.search(pattern, instruction, re.IGNORECASE)
        if match:
            target_word_count = int(match.group(1))
            logger.info(f"📏 从指令中提取字数要求: {target_word_count} 字")
            break

    # 🔥 读取 WritingSpec，生成结构化约束区块
    writing_spec_constraint = ""
    writing_spec_raw = state.get("writing_spec")
    if writing_spec_raw and isinstance(writing_spec_raw, dict):
        try:
            from app.langgraph_agent.subagents.writing_spec import WritingSpec
            _spec = WritingSpec(**writing_spec_raw)
            writing_spec_constraint = _spec.to_prompt_block()
            # WritingSpec.target_word_count 优先级高于正则提取
            if target_word_count is None:
                target_word_count = _spec.target_word_count
            logger.info(
                f"📝 WritingSpec 已加载: "
                f"locked={_spec.anchors.locked_characters}, "
                f"must={_spec.anchors.must_events}, "
                f"climax={_spec.style.climax_type}"
            )
        except Exception as spec_err:
            logger.warning(f"⚠️ WritingSpec 解析失败（非致命）: {spec_err}")

    # 🔥 细纲模式：默认 100-300 字，正文模式：默认 3000 字
    if target_word_count is None:
        target_word_count = 200 if is_outline_mode else 3000
        logger.info(f"📏 使用默认字数: {target_word_count} 字 (模式: {mode_label})")

    # ─── 构建 API 消息（🔥 缓存优化版）───────────────────────────────
    # 原则：静态规则永远放 system message（保持字节不变→命中 DeepSeek prefix cache）
    #       动态上下文（任务/大纲/设定）放 user message（build_messages_for_deepseek 自动处理）
    if is_outline_mode:
        # 细纲模式：静态规则部分（字数无关的原则）
        outline_static = """你是顶级网文策划（Ghostwriter），擅长规划引人入胜的章节细纲。

## 细纲创作要求
1. 列出本章的主要情节发展（3-5 个关键事件）
2. 标注主要角色出场和互动
3. 指出关键转折点和悬念设置
4. 说明与前文的衔接和对后文的铺垫

## 格式要求
- 使用简洁的叙述性语言
- 不要写成对话或场景描写
- 重点突出情节推进和冲突设置

## 输出要求
- 直接输出细纲内容（事件梗概），不要输出完整正文"""

        dynamic_ctx = (
            f"{writing_spec_constraint + chr(10) + chr(10) if writing_spec_constraint else ''}"
            f"## 创作任务\n{instruction}\n\n"
            f"## 目标字数\n{target_word_count} 字左右（误差不超过±20%）\n\n"
            f"## 大纲参考\n{outline_section}\n\n"
            f"## 角色与设定参考\n{lore_section}\n"
            f"{style_context}{continuation_context}"
        )
        api_messages = build_messages_for_deepseek(
            static_system=outline_static,
            dynamic_user_context=dynamic_ctx,
            user_input="请开始创作细纲。",
        )
    else:
        # 正文模式：DRAFT_STATIC_RULES 完全固定，动态内容通过 DRAFT_DYNAMIC_CONTEXT_TPL 注入
        dynamic_ctx = DRAFT_DYNAMIC_CONTEXT_TPL.format(
            instruction=instruction,
            target_word_count=target_word_count,
            outline=outline_section,
            lore_context=lore_section,
            style_context=style_context,
            continuation_context=continuation_context,
        )
        # 🔥 在 dynamic_ctx 头部追加 WritingSpec 结构化约束区块
        if writing_spec_constraint:
            dynamic_ctx = writing_spec_constraint + "\n\n" + dynamic_ctx
        api_messages = build_messages_for_deepseek(
            static_system=DRAFT_STATIC_RULES,
            dynamic_user_context=dynamic_ctx,
            user_input="请开始创作。直接输出小说正文内容，不要输出分析。",
        )


    try:
        # 🔥 根据目标字数动态调整 max_tokens（来自 token_budget）
        max_tokens = ghostwriter_draft_max_tokens(target_word_count, is_outline_mode)
        
        # 🔥 使用结构化输出，明确区分细纲和正文
        if is_outline_mode:
            # 细纲模式：使用 JSON 结构化输出
            outline_tool = {
                "type": "function",
                "function": {
                    "name": "submit_outline",
                    "description": "提交章节细纲（事件梗概）",
                    "parameters": {
                        "type": "object",
                        "properties": {
                            "content_type": {
                                "type": "string",
                                "enum": ["outline"],
                                "description": "内容类型：细纲"
                            },
                            "content": {
                                "type": "string",
                                "description": f"细纲内容（{target_word_count}字左右的事件梗概）"
                            },
                            "key_events": {
                                "type": "array",
                                "items": {"type": "string"},
                                "description": "关键事件列表（3-5个）"
                            }
                        },
                        "required": ["content_type", "content", "key_events"]
                    }
                }
            }
            
            response = await llm.chat_with_tools(api_messages, tools=[outline_tool], temperature=0.7, max_tokens=max_tokens)
            
            # 解析结构化输出
            if response.tool_calls and len(response.tool_calls) > 0:
                tool_call = response.tool_calls[0]
                if tool_call.name == "submit_outline":
                    args = tool_call.arguments
                    draft = args.get("content", "")
                    content_type = args.get("content_type", "outline")
                    logger.info(f"✅ 结构化输出: content_type={content_type}, {len(draft)} 字符")
                else:
                    # 降级：直接使用 response.content
                    draft = response.content.strip()
                    logger.warning("⚠️ 未使用工具调用，降级使用 content")
            else:
                # 降级：直接使用 response.content
                draft = response.content.strip()
                logger.warning("⚠️ 未使用工具调用，降级使用 content")
        else:
            # 正文模式：直接生成文本
            response = await llm.chat(api_messages, temperature=0.8, max_tokens=max_tokens)
            draft = response.content.strip()
        
        # 统计中文字数（更准确）
        import re
        chinese_chars = re.findall(r'[\u4e00-\u9fff]', draft)
        word_count = len(chinese_chars)
        total_chars = len(draft)
        
        # 检查字数是否符合要求
        deviation = abs(word_count - target_word_count) / target_word_count
        if deviation > GHOSTWRITER_WORDCOUNT_TARGET_TOLERANCE:
            logger.warning(f"⚠️ 字数偏差较大: 目标 {target_word_count} 字，实际 {word_count} 字（偏差 {deviation:.0%}）")
            # 如果字数严重不足，标记需要重写
            if word_count < target_word_count * GHOSTWRITER_WORDCOUNT_MIN_RATIO:
                logger.error(f"❌ 字数严重不足: {word_count}/{target_word_count}，需要重新生成")
                await push_log(f"⚠️ 字数不足（{word_count}/{target_word_count}），需要扩写", log_type="thought", internal_agent="Ghostwriter")

        logger.info(f"✅ Ghostwriter [draft] 完成，{word_count} 中文字（总字符 {total_chars}，目标 {target_word_count}）")
        await push_log(f"初稿完成，{word_count} 字（目标 {target_word_count}）", log_type="thought", internal_agent="Ghostwriter")
        return {"draft": draft, "iteration": iteration + 1, "target_word_count": target_word_count}
    except Exception as e:
        logger.error(f"❌ Ghostwriter [draft] 失败: {e}")
        return {"draft": f"创作失败: {str(e)}", "iteration": iteration + 1}


async def critic_node(state: GhostwriterState) -> Dict[str, Any]:
    """
    Critic 节点：5 维度结构化评分

    增强：
    1. 用结构化 JSON 输出替代纯文本
    2. 5 维度评分：大纲覆盖率、逻辑一致性、人物还原度、节奏感、钩子密度
    3. 明确指出具体问题段落和优点段落
    """
    draft = state.get("draft", "")
    outline = state.get("outline", "")
    instruction = state.get("instruction", "")
    lore_context = state.get("lore_context", "")  # 🔥 角色与设定参考
    novel_context = state.get("novel_context", {})
    iteration = state.get("iteration", 0)
    target_word_count = state.get("target_word_count", 3000)  # 🔥 获取目标字数

    logger.info(f"🔍 Ghostwriter [critic]: 第 {iteration} 轮审稿...")
    await push_log(f"第 {iteration} 轮：正在审视初稿质量...", log_type="thought", internal_agent="Ghostwriter")

    # 🔥 统计实际中文字数
    import re
    chinese_chars = re.findall(r'[\u4e00-\u9fff]', draft)
    actual_word_count = len(chinese_chars)
    
    # 🔥 字数检查：如果严重不足，直接要求重写
    word_count_ratio = actual_word_count / target_word_count
    if word_count_ratio < 0.6:  # 少于60%
        logger.warning(f"⚠️ 字数严重不足: {actual_word_count}/{target_word_count} ({word_count_ratio:.0%})")
        await push_log(f"字数不足（{actual_word_count}/{target_word_count}），需要扩写", log_type="thought", internal_agent="Ghostwriter")
        
        # 返回低分，强制进入refine
        return {
            "critic_score": 50,
            "critic_feedback": f"## 问题\n- 字数严重不足：实际 {actual_word_count} 字，目标 {target_word_count} 字，仅完成 {word_count_ratio:.0%}\n- 需要大幅扩写内容，补充更多细节、对话和场景描写",
            "_critic_issues": [f"字数不足：{actual_word_count}/{target_word_count}，需要扩写至目标字数"],
            "_critic_strengths": []
        }

    llm = get_llm_provider(get_worker_model())  # Worker 层统一用 V4 Flash

    # 构建审稿 prompt
    outline_ref = f"\n## 参考大纲\n{outline[:2000]}" if outline else ""
    # 🔥 注入 lore_context 供 Critic 对比设定
    lore_ref = (
        f"\n## 角色与设定参考（用于核查第 6 维度：设定一致性）\n{lore_context[:5000]}"
        if lore_context else ""
    )
    user_prompt = f"""请对以下初稿进行审稿评分。

## 创作指令
{instruction}
{outline_ref}
{lore_ref}

## 待审稿内容（{len(draft)} 字）
{draft[:8000]}

请严格按照 JSON 格式输出 6 维度评分和问题列表（新增 setting_consistency 维度）。"""

    messages = [
        Message(role="system", content=CRITIC_SYSTEM_PROMPT),
        Message(role="user", content=user_prompt)
    ]

    try:
        response = await llm.chat(messages, temperature=0.2, max_tokens=ghostwriter_critic_max_tokens())
        content = response.content.strip()

        # 使用增强的评分提取
        score_data = extract_critic_score(content)
        overall = score_data["overall"]
        issues = score_data.get("issues", [])
        strengths = score_data.get("strengths", [])

        # 构建简洁的反馈
        feedback_parts = []
        if issues:
            feedback_parts.append("## 问题\n" + "\n".join(f"- {issue}" for issue in issues))
        if strengths:
            feedback_parts.append("## 优点\n" + "\n".join(f"- {s}" for s in strengths))

        scores_line = (
            f"大纲覆盖:{score_data.get('outline_coverage', 0)} | "
            f"逻辑:{score_data.get('logic_consistency', 0)} | "
            f"人物:{score_data.get('character_fidelity', 0)} | "
            f"节奏:{score_data.get('pacing', 0)} | "
            f"钩子:{score_data.get('hook_density', 0)} | "
            f"设定:{score_data.get('setting_consistency', 0)} | "
            f"**综合:{overall}**"
        )
        feedback_parts.insert(0, f"## 评分\n{scores_line}")

        critic_feedback = "\n\n".join(feedback_parts)

        logger.info(f"✅ Ghostwriter [critic] 评分: {overall}/100")
        await push_log(f"评分: {overall}/100 | {'通过 ✅' if overall >= 85 else '需修改 ✏️'}", log_type="thought", internal_agent="Ghostwriter")

        return {
            "critic_score": overall,
            "critic_feedback": critic_feedback,
            "_critic_issues": issues,     # 内部字段，供 refine 使用
            "_critic_strengths": strengths
        }
    except Exception as e:
        logger.error(f"❌ Ghostwriter [critic] 失败: {e}")
        return {"critic_score": 75, "critic_feedback": f"审稿异常: {str(e)}"}


async def refine_node(state: GhostwriterState) -> Dict[str, Any]:
    """
    Refine 节点：根据 Critic 反馈精准修改

    增强：
    1. 将 Critic 的 issues 逐条转为修改指令
    2. 保留 strengths 中的优点段落不动
    3. 修改后检查字数变化不超过 ±15%
    """
    draft = state.get("draft", "")
    outline = state.get("outline", "")
    critic_feedback = state.get("critic_feedback", "")
    novel_context = state.get("novel_context", {})
    iteration = state.get("iteration", 0)
    target_word_count = state.get("target_word_count", 3000)  # 🔥 获取目标字数

    # 提取 issues 和 strengths（从内部字段或从 feedback 中）
    issues = state.get("_critic_issues", [])
    strengths = state.get("_critic_strengths", [])

    logger.info(f"✏️ Ghostwriter [refine]: 第 {iteration} 轮修改，{len(issues)} 个问题...")
    await push_log(f"第 {iteration} 轮：正在修改 {len(issues)} 个问题...", log_type="thought", internal_agent="Ghostwriter")

    # 🔥 检查是否需要扩写
    import re
    chinese_chars = re.findall(r'[\u4e00-\u9fff]', draft)
    current_word_count = len(chinese_chars)
    needs_expansion = current_word_count < target_word_count * GHOSTWRITER_WORDCOUNT_EXPAND_RATIO
    
    if needs_expansion:
        logger.info(f"📝 需要扩写: {current_word_count} → {target_word_count} 字")
        expansion_instruction = f"\n\n⚠️ **重要**: 当前字数 {current_word_count} 字，需要扩写至 {target_word_count} 字左右。请通过以下方式扩充内容：\n- 增加更多对话和人物互动\n- 补充场景细节和环境描写\n- 展开人物内心活动\n- 添加更多动作和情节推进\n"
    else:
        expansion_instruction = ""

    llm = get_llm_provider(get_worker_model())  # Worker 层统一用 V4 Flash

    refine_ctx = REFINE_DYNAMIC_CONTEXT_TPL.format(
        issues=format_issues_for_refine(issues) if issues else critic_feedback,
        strengths=format_strengths_for_refine(strengths),
        outline=outline[:2000] if outline else "（无大纲参照）",
        draft=draft[:8000],
    )
    if needs_expansion:
        refine_ctx += expansion_instruction

    api_messages = build_messages_for_deepseek(
        static_system=REFINE_STATIC_RULES,
        dynamic_user_context=refine_ctx,
        user_input=f"请输出修改后的完整正文。{f'目标字数: {target_word_count} 字' if needs_expansion else ''}",
    )

    try:
        # 🔥 refine max_tokens（来自 token_budget）
        max_tokens = ghostwriter_refine_max_tokens(target_word_count, needs_expansion)
        
        response = await llm.chat(api_messages, temperature=0.6, max_tokens=max_tokens)
        refined = response.content.strip()

        # 字数统计
        refined_chinese = re.findall(r'[\u4e00-\u9fff]', refined)
        refined_word_count = len(refined_chinese)
        original_len = len(draft)
        refined_len = len(refined)
        change_ratio = abs(refined_len - original_len) / max(original_len, 1)

        if change_ratio > 0.50:
            logger.warning(f"⚠️ 字数变化过大: {current_word_count} → {refined_word_count} 字 ({change_ratio:.0%})")

        logger.info(f"✅ Ghostwriter [refine] 完成，{refined_word_count} 字（原 {current_word_count}，目标 {target_word_count}）")
        await push_log(f"修改完成，{refined_word_count} 字（目标 {target_word_count}）", log_type="thought", internal_agent="Ghostwriter")
        
        # 🔥 关键修复：递增 iteration，防止死循环
        return {"draft": refined, "iteration": iteration + 1}
    except Exception as e:
        logger.error(f"❌ Ghostwriter [refine] 失败: {e}")
        # 失败时也要递增 iteration，避免无限重试
        return {"iteration": iteration + 1}


async def output_node(state: GhostwriterState) -> Dict[str, Any]:
    """Output 节点：输出最终结果"""
    from app.langgraph_agent.sse import push_content, push_log
    import re
    
    draft = state.get("draft", "")
    iteration = state.get("iteration", 0)
    target_word_count = state.get("target_word_count", 3000)
    content_type = state.get("content_type", "draft")  # 🔥 从状态获取内容类型
    
    # 统计中文字数
    chinese_chars = re.findall(r'[\u4e00-\u9fff]', draft)
    actual_word_count = len(chinese_chars)

    logger.info(f"✅ Ghostwriter [output]: 输出最终结果，{actual_word_count} 字（目标 {target_word_count}），{iteration} 轮")
    
    # 🔥 根据 content_type 确定模式（不再使用关键词匹配）
    is_outline_mode = (content_type == "outline")
    mode_label = "细纲" if is_outline_mode else "正文"
    
    # 🔥 推送创作结果（细纲和正文都推送，让用户看到）
    await push_content(f"\n\n✍️ **{mode_label}创作完成**\n\n")
    await push_content(f"📊 字数: {actual_word_count}/{target_word_count} | 尝试: {iteration} 次\n\n")
    await push_content(f"---\n\n{draft}\n\n")
    
    await push_log(f"{mode_label}创作完成：{actual_word_count} 字（目标 {target_word_count}），尝试 {iteration} 次", log_type="thought", internal_agent="Ghostwriter")
    
    return {"final_result": draft}


def should_refine(state: GhostwriterState) -> Literal["refine", "output"]:
    """Reflection 路由：评分 < 85 且未达最大迭代次数 → refine"""
    score = state.get("critic_score", 0)
    iteration = state.get("iteration", 0)
    max_iterations = state.get("max_iterations", GHOSTWRITER_MAX_ITERATIONS)

    if score >= 85:
        logger.info(f"✅ 评分 {score} >= 85，通过审核")
        return "output"
    elif iteration >= max_iterations:
        logger.warning(f"⚠️ 已达最大迭代 {iteration}/{max_iterations}，强制输出")
        return "output"
    else:
        logger.info(f"✏️ 评分 {score} < 85，需要修改（第 {iteration}/{max_iterations} 轮）")
        return "refine"
