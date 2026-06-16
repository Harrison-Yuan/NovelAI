
"""
LangGraph Agent Main Graph - Supervisor 架构（激进改造版）

🔥 架构升级：从流水线到指挥官
- 核心：Supervisor 作为唯一的大脑
- 拓扑：星形结构（Supervisor 居中，Workers 环绕）


"""

from typing import Dict, Any, Literal
from pathlib import Path, PosixPath, WindowsPath
from langgraph.graph import StateGraph, END
from langgraph.graph.state import CompiledStateGraph
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver
from langgraph.checkpoint.serde.jsonplus import JsonPlusSerializer

from app.langgraph_agent.state import AgentState, update_core, update_runtime
from app.langgraph_agent.context import AgentContext
from langsmith import traceable
from app.langgraph_agent.nodes import (
    # 入口层
    intent_router_node,
    get_next_node,
    
    # 核心层（唯一大脑）
    supervisor_node,
    route_supervisor,
    
    # 交互层
    human_review_node,
    applier_node,
    
    # 输出层
    output_node,
)
# 🔥 子图工厂函数（从子目录导入）
from app.langgraph_agent.subagents import (
    get_lore_keeper_graph,
    get_ghostwriter_graph,
    get_architect_graph,
    get_polisher_graph,
    get_ide_editor_graph,
)
from app.langgraph_agent.subagents.context_prefiller import (
    prefill_context, format_categorized_context, merge_with_existing_context,
)
from app.langgraph_agent.result_materializer import ResultMaterializer
from app.langgraph_agent.sse import push_content, push_metadata, push_log
from app.langgraph_agent.task_state_manager import get_task_state_manager
# 🔥 token 参数统一来源
from app.langgraph_agent.token_budget import (
    GHOSTWRITER_MAX_ITERATIONS,
    LOREKEEPER_MAX_ITERATIONS,
)
# 🔥 子图隔离工具
from app.langgraph_agent.subagents.isolation_utils import (
    sanitize_novel_context_for_subagent,
    truncate_lore_context,
    trim_subagent_result_for_checkpoint,
    wrap_with_timeout,
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 全局状态图实例
_agent_graph = None
# 全局 checkpointer 实例和连接
_checkpointer = None
_checkpointer_conn = None


async def initialize_checkpointer():
    """
    初始化 checkpointer（应用启动时调用）
    
    创建异步数据库连接并初始化 AsyncSqliteSaver
    """
    global _checkpointer, _checkpointer_conn
    
    if _checkpointer is not None:
        logger.warning("Checkpointer 已经初始化")
        return
    
    import aiosqlite
    
    conn_string = get_checkpoint_conn_string()
    
    # 创建异步连接
    _checkpointer_conn = await aiosqlite.connect(conn_string)
    
    # 🔥 使用 JsonPlusSerializer 替代默认的 msgpack
    # JsonPlusSerializer 可以处理 Path、datetime 等常见类型
    serializer = JsonPlusSerializer()
    
    # 创建 checkpointer
    _checkpointer = AsyncSqliteSaver(_checkpointer_conn, serde=serializer)
    
    # 初始化数据库表
    await _checkpointer.setup()
    
    logger.info(f"✅ AsyncSqliteSaver 初始化完成: {conn_string} (使用 JsonPlusSerializer)")


async def cleanup_checkpointer():
    """
    清理 checkpointer（应用关闭时调用）
    
    关闭数据库连接
    """
    global _checkpointer, _checkpointer_conn
    
    if _checkpointer_conn:
        await _checkpointer_conn.close()
        _checkpointer_conn = None
        _checkpointer = None
        logger.info("✅ AsyncSqliteSaver 已清理")


def get_checkpoint_conn_string() -> str:
    """
    获取 checkpoint 数据库连接字符串
    
    使用统一配置获取路径
    """
    from app.services.project.project_context import project_context
    from app.services.summary.storage_config import StorageConfig
    
    # 🔥 使用统一配置获取 checkpoint 数据库路径
    if project_context.is_project_open():
        project_path = project_context.get_project_path()
        checkpoint_db_path = StorageConfig.get_checkpoint_db_path(project_path)
        logger.info(f"🔧 Checkpoint 数据库路径: {checkpoint_db_path}")
    else:
        # 如果项目未打开，使用临时路径（不应该发生，但作为后备）
        from pathlib import Path
        temp_path = Path.home() / ".novelai" / "temp" / "checkpoints"
        temp_path.mkdir(parents=True, exist_ok=True)
        checkpoint_db_path = temp_path / "agent.db"
        logger.warning(f"⚠️ 项目未打开，使用临时 checkpoint 路径: {checkpoint_db_path}")
    
    return str(checkpoint_db_path)


def get_checkpointer_sync():
    """
    获取全局 checkpointer 实例（同步版本）
    
    返回已初始化的 AsyncSqliteSaver 实例
    
    注意：必须先调用 initialize_checkpointer() 初始化
    """
    global _checkpointer
    
    if _checkpointer is None:
        raise RuntimeError(
            "Checkpointer 未初始化。"
            "请确保在应用启动时调用了 initialize_checkpointer()。"
        )
    
    return _checkpointer


async def get_checkpointer() -> AsyncSqliteSaver:
    """
    获取全局 checkpointer 实例（异步版本）
    
    这是一个便捷的异步包装器
    """
    return get_checkpointer_sync()


def reset_checkpointer():
    """重置全局 checkpointer 实例"""
    global _checkpointer
    _checkpointer = None
    logger.info("🔄 Checkpointer 已重置")


# ==================== 路由函数 ====================

def route_after_review(state: AgentState) -> str:
    """审核后的路由
    
    🔥 简化：只有 approved 和 rejected 两种情况
    """
    core = state["core"]
    review_status = core.get("review_status", "pending")
    
    logger.info(f"📋 审核结果: {review_status}")
    
    if review_status == "approved":
        return "applier"
    else:
        # 拒绝后回到 Supervisor 重新决策
        return "supervisor"


# ==================== 🔥 子图 State Transform 包装器 ====================
# 设计铁律：子图输出必须回到主图 State 的 scratchpad
# Supervisor 读取 scratchpad，自然地将资料递给下一个 Worker

@traceable(name="sub_lore_keeper", run_type="chain", metadata={"component": "lore_keeper"})
async def sub_lore_keeper_node(state: AgentState, runtime) -> Dict[str, Any]:
    """LoreKeeper 子图包装器 - ReAct 模式
    
    主图 → 子图状态转换 → invoke 子图 → 子图结果回写主图 scratchpad
    
    🔥 升级：传递 scenario 和 chapter_meta 给子图
    """
    core = state["core"]
    runtime_state = state.get("runtime", {})
    instruction = core.get("worker_instruction", "") or core.get("user_input", "")
    scenario = runtime_state.get("scenario")
    chapter_meta = runtime_state.get("chapter_meta")
    
    logger.info(f"📚 LoreKeeper 子图执行: {instruction[:80]}...")
    if scenario:
        logger.info(f"   场景: {scenario}, 章节: {chapter_meta}")
    
    # 🔥 更新进度元数据
    state = update_core(state,
        current_worker="LoreKeeper",
        current_phase="gathering_context",
        progress_percent=20,
        scenario=scenario,
    )
    
    # 🔥 新章节短路：consistency_check 的目标章节不存在 → 直接通过
    if scenario == "consistency_check" and chapter_meta:
        chapter_order = chapter_meta.get("chapter_order")
        if chapter_order:
            try:
                from app.services.chapter.chapter_registry import get_chapter_registry
                registry = get_chapter_registry()
                if not registry.chapter_exists(chapter_order):
                    logger.info(f"⏭️ 新章节 {chapter_order}：跳过 consistency_check（章节尚不存在，自动通过）")
                    return update_core(state,
                        outline_approved=True,
                        consistency_feedback="",
                        worker_instruction="",
                    )
            except Exception as e:
                logger.warning(f"⚠️ 章节存在性检查失败: {e}，继续执行 consistency_check")
    
    try:
        # 🔥 雔离防护 1：净化 novel_context，只保留 LoreKeeper 真正需要的字段
        safe_novel_context = sanitize_novel_context_for_subagent(
            core.get("novel_context", {}), "LoreKeeper"
        )

        # 主图 → 子图状态转换
        subgraph_input = {
            "instruction": instruction,
            "work_id": core.get("work_id", ""),
            "user_id": core.get("user_id", ""),
            "novel_context": safe_novel_context,   # 🔥 净化后的小 dict
            "scenario": scenario,
            "chapter_meta": chapter_meta,
            "query_plan": [],
            "current_step": 0,
            "tool_results": [],
            "needs_more": False,
            "iteration": 0,
            "max_iterations": LOREKEEPER_MAX_ITERATIONS,
            "max_tool_calls": 9,    # 🔥 硬上限：最多 9 次工具调用
            "final_result": ""
        }
        
        # 🔥 雔离防护 2：超时硬上限包装
        graph = get_lore_keeper_graph()
        result = await wrap_with_timeout(
            graph.with_config(
                run_name=f"LoreKeeper - {instruction[:50]}",
                tags=["subagent", "lore_keeper", "query", f"work_{core.get('work_id', 'unknown')}"],
                metadata={
                    "subagent_type": "query",
                    "work_id": core.get("work_id", ""),
                    "user_id": core.get("user_id", ""),
                    "instruction": instruction[:200],
                    "scenario": scenario,
                }
            ).ainvoke(subgraph_input),
            subagent_name="LoreKeeper",
        )
        
        final_result = result.get("final_result", "")
        success = bool(final_result and "未找到" not in final_result)
        
        logger.info(f"   {'✅' if success else '❌'} LoreKeeper 子图完成，{len(final_result)} 字符")
        
        # 🔥 子图结果回写主图 scratchpad
        subagent_results = list(core.get("subagent_results", []))
        raw_entry = {
            "worker": "LoreKeeper",
            "type": "query",
            "success": success,
            "result": final_result,
            "summary": final_result[:200]
        }
        # 🔥 雔离防护 3：出口截断大 result，防止 checkpoint 膌胀
        subagent_results.append(trim_subagent_result_for_checkpoint(raw_entry))
        
        # 🔥 File Index: 只对 consistency_check 物化（普通查询由 output_node 物化，避免重复）
        if scenario == "consistency_check" and final_result and ResultMaterializer().should_materialize(final_result):
            session_id = core.get("session_id", "default")
            ref = ResultMaterializer().materialize(final_result, "consistency_check", "一致性校验报告", session_id)
            await push_metadata(result_ref=ref.to_dict(), file_written=ref.file_name)
        
        # 🔥 一致性校验 Gate：如果是 consistency_check 场景
        update_kwargs = {
            "lore_scratchpad": final_result,
            "subagent_results": subagent_results,
            "worker_instruction": "",
        }
        if scenario == "consistency_check":
            # 解析校验结果：检查是否包含通过/拒绝关键词
            result_lower = final_result.lower() if final_result else ""
            is_pass = any(kw in result_lower for kw in [
                "通过", "pass", "一致", "没有发现", "没有矛盾", "没有问题",
                "未发现", "无矛盾", "无问题", "符合", "吻合"
            ])
            is_reject = any(kw in result_lower for kw in [
                "不一致", "矛盾", "冲突", "错误", "问题", "reject",
                "不符", "需要修改", "建议修改"
            ])
            
            if is_pass and not is_reject:
                logger.info("✅ 一致性校验通过 → outline_approved = True")
                update_kwargs["outline_approved"] = True
                update_kwargs["consistency_feedback"] = ""
            else:
                logger.info(f"❌ 一致性校验未通过 → 反馈: {final_result[:100]}")
                update_kwargs["outline_approved"] = False
                update_kwargs["consistency_feedback"] = final_result
        
        return update_core(state, **update_kwargs)
    except Exception as e:
        logger.error(f"❌ LoreKeeper 子图失败: {e}", exc_info=True)
        subagent_results = list(core.get("subagent_results", []))
        subagent_results.append({
            "worker": "LoreKeeper", "type": "query",
            "success": False, "error": str(e)
        })
        return update_core(state, subagent_results=subagent_results, worker_instruction="")


@traceable(name="sub_ghostwriter", run_type="chain", metadata={"component": "ghostwriter"})
async def sub_ghostwriter_node(state: AgentState, runtime) -> Dict[str, Any]:
    """Ghostwriter 子图包装器 - Reflection 模式
    
    🔥 升级：上下文预填充 + 场景感知 + 结构化 chapter_meta
    
    核心改动：
    - 检测 context_needs，若 lore_scratchpad 为空则自动并发预填充上下文
    - 从 chapter_meta 直接读取章节ID（替代正则提取）
    - 传递 scenario 给子图节点
    """
    import re
    
    core = state["core"]
    runtime_state = state.get("runtime", {})
    instruction = core.get("worker_instruction", "") or core.get("user_input", "")
    user_input = core.get("user_input", "")
    scenario = runtime_state.get("scenario")
    chapter_meta = runtime_state.get("chapter_meta") or {}
    context_needs = runtime_state.get("context_needs", [])
    content_type = runtime_state.get("content_type")  # 🔥 新增：获取内容类型
    
    logger.info(f"✍️ Ghostwriter 子图执行: {instruction[:80]}...")
    if scenario:
        logger.info(f"   场景: {scenario}, 章节: {chapter_meta}, 上下文需求: {context_needs}, 内容类型: {content_type}")
    
    # 🔥 更新进度元数据到 AgentState.core（唯一真相源）
    session_id = core.get("session_id", "")
    is_outline_instruction = "细纲" in instruction
    phase_str = "generating_outline" if is_outline_instruction else "generating_draft"
    progress = 30 if is_outline_instruction else 50
    
    # 通过 update_core 更新状态（会自动写入 checkpoint）
    state = update_core(state,
        current_worker="Ghostwriter",
        current_phase=phase_str,
        progress_percent=progress,
        scenario=scenario,
        chapter_id=chapter_meta.get("chapter_id") if chapter_meta else None,
    )
    
    # 🔥 提取 chapter_id：优先从 chapter_meta 读取
    chapter_id = chapter_meta.get("chapter_id")
    chapter_order = chapter_meta.get("chapter_order")
    
    # 降级：正则提取（向后兼容）
    if not chapter_id:
        chapter_match = re.search(r'(\d{1,4})章', user_input)
        if chapter_match:
            chapter_num = int(chapter_match.group(1))
            chapter_id = f"chapter_{chapter_num:05d}"
            chapter_order = chapter_num
            logger.info(f"📖 降级：从用户输入正则提取章节ID: {chapter_id}")
    
    if not chapter_id:
        novel_context = core.get("novel_context", {})
        if isinstance(novel_context, dict):
            current_chapter = novel_context.get("current_chapter")
            if current_chapter:
                try:
                    current_chapter = int(current_chapter)
                    chapter_id = f"chapter_{current_chapter:05d}"
                    chapter_order = current_chapter
                except (TypeError, ValueError):
                    pass
    
    if not chapter_id:
        instruction_match = re.search(r'chapter[_\s]*(\d{1,5})', instruction, re.IGNORECASE)
        if instruction_match:
            chapter_num = int(instruction_match.group(1))
            chapter_id = f"chapter_{chapter_num:05d}"
            chapter_order = chapter_num
    
    # 重新组装 chapter_meta（确保完整）
    if chapter_id:
        chapter_meta = {"chapter_id": chapter_id, "chapter_order": chapter_order}
    
    if not chapter_id:
        logger.warning("⚠️ 无法提取章节ID，生成的内容可能无法写入文件")
    
    try:
        # 🔥 雔离防护 1：净化 novel_context
        safe_novel_context = sanitize_novel_context_for_subagent(
            core.get("novel_context", {}), "Ghostwriter"
        )

        # 🔥 雔离防护 2：上下文预填充（如需）
        lore_context = core.get("lore_scratchpad", "")
        if context_needs and not lore_context.strip():
            logger.info(f"🔄 触发上下文预填充: {context_needs}")
            prefill_result = await prefill_context(
                context_needs=context_needs,
                chapter_meta=chapter_meta if chapter_id else None,
                core=core,
            )
            lore_context = prefill_result.get("formatted", "")
            logger.info(
                f"📦 预填充完成: {prefill_result['success_count']}/{prefill_result['total_count']} 成功"
                f"，{len(lore_context)} 字符"
            )
        elif lore_context.strip():
            logger.info(f"📦 使用已有 lore_scratchpad: {len(lore_context)} 字符")

        # 🔥 雔离防护 2b：截断过大的 lore_context
        lore_context = truncate_lore_context(lore_context)

        # 🔥 PreFlight：结构化预检（WritingSpec + 三级 BLOCK/WARN/AUTO）
        writing_spec_dict = runtime_state.get("writing_spec")
        writing_spec = None
        if writing_spec_dict and chapter_id:
            try:
                from app.langgraph_agent.subagents.writing_spec import WritingSpec
                from app.langgraph_agent.subagents.preflight import preflight_check, filter_lore_for_spec

                writing_spec = WritingSpec(
                    chapter_id=chapter_id,
                    chapter_order=chapter_order or 0,
                    content_type=content_type or "draft",
                    **{k: v for k, v in writing_spec_dict.items()
                       if k not in ("chapter_id", "chapter_order", "content_type")},
                )

                # 执行预检
                preflight_result = await preflight_check(
                    spec=writing_spec,
                    state=state,
                    chapter_meta=chapter_meta if chapter_id else None,
                    core=core,
                )

                if not preflight_result.passed:
                    logger.warning(f"⚠️ PreFlight 阻断: {preflight_result.block_reason}")
                    # 可恢复性阻断：记录失败给 Supervisor，不直接抛出
                    return update_core(state,
                        subagent_results=core.get("subagent_results", []) + [{
                            "worker": "Ghostwriter",
                            "success": False,
                            "error": f"PreFlight 阻断: {preflight_result.block_reason}",
                            "type": content_type,
                        }]
                    )

                if preflight_result.warnings:
                    logger.warning(f"⚠️ PreFlight 警告: {preflight_result.warnings}")

                # 精确角色过滤（只注入锁定角色的档案）
                locked_chars = writing_spec.anchors.locked_characters
                if locked_chars and lore_context:
                    lore_context = filter_lore_for_spec(lore_context, locked_chars)

            except Exception as pf_err:
                logger.warning(f"⚠️ PreFlight / WritingSpec 异常（非致命，继续）: {pf_err}")
                writing_spec = None

        # 🔥 使用 content_type 判断模式（不再使用关键词匹配）
        is_outline_mode = (content_type == "outline")
        
        # 🔥 确定 outline 来源：
        # - 正文模式 + 有已审核细纲 → 用 outline_scratchpad 作为 Guardrails
        # - 其他 → 用 architect_scratchpad
        outline_content = core.get("architect_scratchpad", "")
        if not is_outline_mode and core.get("outline_approved") and core.get("outline_scratchpad", ""):
            outline_content = core.get("outline_scratchpad", "")
            logger.info(f"📋 正文模式：注入已审核细纲 ({len(outline_content)} 字) 作为 Guardrails")
        elif not is_outline_mode and not outline_content:
            # 🔥 降级：从 subagent_results 中查找 Ghostwriter 的细纲输出
            for r in reversed(core.get("subagent_results", [])):
                if r.get("worker") == "Ghostwriter" and r.get("type") == "outline":
                    result = r.get("result", {})
                    if isinstance(result, dict):
                        outline_content = result.get("content", "")
                    elif isinstance(result, str):
                        outline_content = result
                    if outline_content:
                        logger.info(f"📋 正文模式：从 subagent_results 提取细纲 ({len(outline_content)} 字)")
                        break
        
        # 构建子图输入
        subgraph_input = {
            "instruction": instruction,
            "work_id": core.get("work_id", ""),
            "user_id": core.get("user_id", ""),
            "novel_context": safe_novel_context,  # 🔥 净化后的小 dict
            "lore_context": lore_context,
            "outline": outline_content,
            "scenario": scenario,
            "chapter_meta": chapter_meta if chapter_id else None,
            "content_type": content_type,
            "writing_spec": writing_spec.to_dict() if writing_spec else None,  # 🔥 WritingSpec
            "draft": "",
            "critic_score": 0,
            "critic_feedback": "",
            "iteration": 0,
            "max_iterations": GHOSTWRITER_MAX_ITERATIONS,
            "final_result": ""
        }

        
        # 🔥 雔离防护 3：超时硬上限包装
        graph = get_ghostwriter_graph()
        result = await wrap_with_timeout(
            graph.with_config(
                run_name=f"Ghostwriter - {instruction[:50]}",
                tags=["subagent", "ghostwriter", "generation", f"work_{core.get('work_id', 'unknown')}"],
                metadata={
                    "subagent_type": "generation",
                    "work_id": core.get("work_id", ""),
                    "user_id": core.get("user_id", ""),
                    "instruction": instruction[:200],
                    "scenario": scenario,
                    "has_lore_context": bool(lore_context),
                    "has_outline": bool(core.get("architect_scratchpad")),
                    "prefilled": bool(context_needs and not core.get("lore_scratchpad", "").strip()),
                }
            ).ainvoke(subgraph_input),
            subagent_name="Ghostwriter",
        )
        
        final_result = result.get("final_result", "")
        score = result.get("critic_score", 0)
        success = bool(final_result)
        
        # 🔥 使用 content_type 判断模式（不再使用关键词匹配）
        is_outline_mode = (content_type == "outline")
        target_scratchpad = "outline_scratchpad" if is_outline_mode else "draft_scratchpad"
        mode_label = "细纲" if is_outline_mode else "正文"
        
        logger.info(f"   {'✅' if success else '❌'} Ghostwriter [{mode_label}] 完成，{len(final_result)} 字符，评分: {score}")
        
        subagent_results = list(core.get("subagent_results", []))
        raw_entry = {
            "worker": "Ghostwriter",
            "type": "outline" if is_outline_mode else "generation",
            "success": success,
            "result": {
                "content": final_result,
                "chapter_id": chapter_id,
                "score": score,
                "word_count": len(final_result),
                "mode": mode_label,
            },
            "summary": f"{mode_label}完成，{len(final_result)}字{f'，评分:{score}' if not is_outline_mode else ''}{f', 章节: {chapter_id}' if chapter_id else ''}"
        }
        # 🔥 雔离防护 4：出口截断大 result
        subagent_results.append(trim_subagent_result_for_checkpoint(raw_entry))
        
        # 🔥 File Index: 物化大结果
        if final_result and ResultMaterializer().should_materialize(final_result):
            session_id = core.get("session_id", "default")
            r_type = "outline" if is_outline_mode else "chapter_draft"
            r_title = f"{mode_label}: {instruction[:20]}"
            ref = ResultMaterializer().materialize(final_result, r_type, r_title, session_id)
            await push_metadata(result_ref=ref.to_dict(), file_written=ref.file_name)
        
        # 🔥 写入对应的 scratchpad
        update_kwargs = {
            target_scratchpad: final_result,
            "subagent_results": subagent_results,
            "worker_instruction": "",
        }
        
        # 🔥 细纲模式：重置 outline_approved（需要重新校验）
        if is_outline_mode:
            update_kwargs["outline_approved"] = False
            update_kwargs["consistency_feedback"] = ""
            # 细纲推送和审核提示已移至 human_review_node（interrupt() 模式）

        if context_needs and not core.get("lore_scratchpad", "").strip() and lore_context:
            update_kwargs["lore_scratchpad"] = lore_context
        
        return update_core(state, **update_kwargs)
    except Exception as e:
        logger.error(f"❌ Ghostwriter 子图失败: {e}", exc_info=True)
        subagent_results = list(core.get("subagent_results", []))
        subagent_results.append({
            "worker": "Ghostwriter", "type": "generation",
            "success": False, "error": str(e)
        })
        return update_core(state, subagent_results=subagent_results, worker_instruction="")


@traceable(name="sub_architect", run_type="chain", metadata={"component": "architect"})
async def sub_architect_node(state: AgentState, runtime) -> Dict[str, Any]:
    """Architect 子图包装器 - Linear Chain 模式
    
    🔥 升级：上下文预填充 + 场景感知 + chapter_meta
    """
    core = state["core"]
    runtime_state = state.get("runtime", {})
    instruction = core.get("worker_instruction", "") or core.get("user_input", "")
    scenario = runtime_state.get("scenario")
    chapter_meta = runtime_state.get("chapter_meta") or {}
    context_needs = runtime_state.get("context_needs", [])
    
    logger.info(f"🏗️ Architect 子图执行: {instruction[:80]}...")
    if scenario:
        logger.info(f"   场景: {scenario}, 上下文需求: {context_needs}")
    
    # 🔥 更新进度元数据
    state = update_core(state,
        current_worker="Architect",
        current_phase="designing",
        progress_percent=40,
        scenario=scenario,
    )
    
    try:
        # 🔥 雔离防护 1：净化 novel_context
        safe_novel_context = sanitize_novel_context_for_subagent(
            core.get("novel_context", {}), "Architect"
        )

        # 🔥 雔离防护 2：上下文预填充
        lore_context = core.get("lore_scratchpad", "")
        if context_needs and not lore_context.strip():
            logger.info(f"🔄 Architect 触发上下文预填充: {context_needs}")
            prefill_result = await prefill_context(
                context_needs=context_needs,
                chapter_meta=chapter_meta if chapter_meta else None,
                core=core,
            )
            lore_context = prefill_result.get("formatted", "")
            logger.info(f"📦 预填充完成: {prefill_result['success_count']}/{prefill_result['total_count']}")

        lore_context = truncate_lore_context(lore_context)  # 🔥 截断

        subgraph_input = {
            "instruction": instruction,
            "work_id": core.get("work_id", ""),
            "user_id": core.get("user_id", ""),
            "novel_context": safe_novel_context,   # 🔥 净化后的小 dict
            "lore_context": lore_context,
            "scenario": scenario,
            "chapter_meta": chapter_meta if chapter_meta else None,
            "analysis": "",
            "final_result": ""
        }
        
        # 🔥 超时包装
        graph = get_architect_graph()
        result = await wrap_with_timeout(
            graph.with_config(
                run_name=f"Architect - {instruction[:50]}",
                tags=["subagent", "architect", "editing", f"work_{core.get('work_id', 'unknown')}"],
                metadata={
                    "subagent_type": "editing",
                    "work_id": core.get("work_id", ""),
                    "user_id": core.get("user_id", ""),
                    "instruction": instruction[:200],
                    "scenario": scenario,
                    "has_lore_context": bool(lore_context),
                }
            ).ainvoke(subgraph_input),
            subagent_name="Architect",
        )
        
        final_result = result.get("final_result", "")
        success = bool(final_result)
        
        logger.info(f"   {'✅' if success else '❌'} Architect 子图完成，{len(final_result)} 字符")
        
        subagent_results = list(core.get("subagent_results", []))
        raw_entry = {
            "worker": "Architect",
            "type": "editing",
            "success": success,
            "result": final_result,
            "summary": final_result[:200]
        }
        subagent_results.append(trim_subagent_result_for_checkpoint(raw_entry))  # 🔥 截断
        
        # 🔥 File Index: 物化大结果
        if final_result and ResultMaterializer().should_materialize(final_result):
            session_id = core.get("session_id", "default")
            ref = ResultMaterializer().materialize(final_result, "outline", f"大纲: {instruction[:20]}", session_id)
            await push_metadata(result_ref=ref.to_dict(), file_written=ref.file_name)
        
        update_kwargs = {
            "architect_scratchpad": final_result,
            "subagent_results": subagent_results,
            "worker_instruction": "",
        }
        if context_needs and not core.get("lore_scratchpad", "").strip() and lore_context:
            update_kwargs["lore_scratchpad"] = lore_context
        
        return update_core(state, **update_kwargs)
    except Exception as e:
        logger.error(f"❌ Architect 子图失败: {e}", exc_info=True)
        subagent_results = list(core.get("subagent_results", []))
        subagent_results.append({
            "worker": "Architect", "type": "editing",
            "success": False, "error": str(e)
        })
        return update_core(state, subagent_results=subagent_results, worker_instruction="")


@traceable(name="sub_polisher", run_type="chain", metadata={"component": "polisher"})
async def sub_polisher_node(state: AgentState, runtime) -> Dict[str, Any]:
    """Polisher 子图包装器 - Linear Chain 模式
    
    🔥 升级：从 chapter_meta 直接读取章节ID + 场景传递
    """
    import re
    
    core = state["core"]
    runtime_state = state.get("runtime", {})
    instruction = core.get("worker_instruction", "") or core.get("user_input", "")
    user_input = core.get("user_input", "")
    scenario = runtime_state.get("scenario")
    chapter_meta = runtime_state.get("chapter_meta") or {}
    
    logger.info(f"✨ Polisher 子图执行: {instruction[:80]}...")
    
    # 🔥 更新进度元数据
    state = update_core(state,
        current_worker="Polisher",
        current_phase="polishing",
        progress_percent=60,
        scenario=scenario,
    )
    
    # 🔥 提取 chapter_id：优先从 chapter_meta
    chapter_id = chapter_meta.get("chapter_id")
    
    # 降级：正则提取
    if not chapter_id:
        chapter_match = re.search(r'(\d{1,4})章', user_input)
        if chapter_match:
            chapter_num = int(chapter_match.group(1))
            chapter_id = f"chapter_{chapter_num:05d}"
    
    if not chapter_id:
        novel_context = core.get("novel_context", {})
        if isinstance(novel_context, dict):
            current_chapter = novel_context.get("current_chapter")
            if current_chapter:
                try:
                    chapter_id = f"chapter_{int(current_chapter):05d}"
                except (TypeError, ValueError):
                    pass
    
    if not chapter_id:
        instruction_match = re.search(r'chapter[_\s]*(\d{1,5})', instruction, re.IGNORECASE)
        if instruction_match:
            chapter_num = int(instruction_match.group(1))
            chapter_id = f"chapter_{chapter_num:05d}"
    
    if not chapter_id:
        logger.warning("⚠️ 无法提取章节ID，润色的内容可能无法写入文件")
    
    try:
        # 🔥 雔离防护：净化 novel_context + 超时包装
        safe_novel_context = sanitize_novel_context_for_subagent(
            core.get("novel_context", {}), "Polisher"
        )

        subgraph_input = {
            "instruction": instruction,
            "work_id": core.get("work_id", ""),
            "user_id": core.get("user_id", ""),
            "novel_context": safe_novel_context,   # 🔥 净化后的小 dict
            "original_text": core.get("draft_scratchpad", ""),
            "scenario": scenario,
            "chapter_meta": chapter_meta if chapter_id else None,
            "style_analysis": "",
            "polished_text": "",
            "final_result": ""
        }
        
        graph = get_polisher_graph()
        result = await wrap_with_timeout(
            graph.with_config(
                run_name=f"Polisher - {instruction[:50]}",
                tags=["subagent", "polisher", "consistency", f"work_{core.get('work_id', 'unknown')}"],
                metadata={
                    "subagent_type": "consistency",
                    "work_id": core.get("work_id", ""),
                    "user_id": core.get("user_id", ""),
                    "instruction": instruction[:200],
                    "scenario": scenario,
                    "original_text_length": len(core.get("draft_scratchpad", ""))
                }
            ).ainvoke(subgraph_input),
            subagent_name="Polisher",
        )
        
        final_result = result.get("final_result", "")
        success = bool(final_result)
        
        logger.info(f"   {'✅' if success else '❌'} Polisher 子图完成，{len(final_result)} 字符")
        
        subagent_results = list(core.get("subagent_results", []))
        subagent_results.append({
            "worker": "Polisher",
            "type": "generation",
            "success": success,
            "result": {
                "content": final_result,
                "chapter_id": chapter_id,
                "word_count": len(final_result)
            },
            "summary": f"润色完成，{len(final_result)} 字{f', 章节: {chapter_id}' if chapter_id else ''}"
        })
        
        logger.info(f"🔍 准备写入 polisher_scratchpad: {len(final_result)} 字")
        
        # 🔥 File Index: 物化大结果
        if final_result and ResultMaterializer().should_materialize(final_result):
            session_id = core.get("session_id", "default")
            ref = ResultMaterializer().materialize(final_result, "chapter_draft", f"润色稿: {instruction[:20]}", session_id)
            await push_metadata(result_ref=ref.to_dict(), file_written=ref.file_name)
        
        updated_state = update_core(state,
            polisher_scratchpad=final_result,
            subagent_results=subagent_results,
            worker_instruction=""
        )
        
        logger.info(f"🔍 写入后 polisher_scratchpad: {len(updated_state['core'].get('polisher_scratchpad', ''))} 字")
        
        return updated_state
    except Exception as e:
        logger.error(f"❌ Polisher 子图失败: {e}", exc_info=True)
        subagent_results = list(core.get("subagent_results", []))
        subagent_results.append({
            "worker": "Polisher", "type": "consistency",
            "success": False, "error": str(e)
        })
        return update_core(state, subagent_results=subagent_results, worker_instruction="")


@traceable(name="sub_ide_editor", run_type="chain", metadata={"component": "ide_editor"})
async def sub_ide_editor_node(state: AgentState, runtime) -> Dict[str, Any]:
    """唐 IDEEditor 子图包装器 - Pure Python 执行层

    主图 → 子图状态转换 → invoke 子图 → 子图结果回写主图 ide_editor_scratchpad

    输入来源：
      - 优先 polisher_scratchpad，其次 draft_scratchpad
      - runtime.chapter_meta 确定目标章节
      - project_context 获取项目路径
    """
    core = state["core"]
    runtime_state = state.get("runtime", {})
    chapter_meta = runtime_state.get("chapter_meta") or {}

    logger.info("💾 IDEEditor 子图包装器启动...")
    
    # 🔥 更新进度元数据
    state = update_core(state,
        current_worker="IDEEditor",
        current_phase="applying",
        progress_percent=80,
    )

    # 1. 确定内容源
    content = core.get("polisher_scratchpad", "").strip()
    content_source = "polisher"
    if not content:
        content = core.get("draft_scratchpad", "").strip()
        content_source = "ghostwriter"

    # 2. 确定 chapter_id
    chapter_id = chapter_meta.get("chapter_id")
    chapter_order = chapter_meta.get("chapter_order")
    if not chapter_id:
        # 从 subagent_results 降级查找
        for r in reversed(core.get("subagent_results", [])):
            result = r.get("result", {})
            if isinstance(result, dict) and result.get("chapter_id"):
                chapter_id = result["chapter_id"]
                break

    if not content or not chapter_id:
        warn = f"无效输入: content={bool(content)}, chapter_id={chapter_id}"
        logger.warning(f"⚠️ IDEEditor 子图跳过: {warn}")
        subagent_results = list(core.get("subagent_results", []))
        subagent_results.append({
            "worker": "IDEEditor", "type": "write",
            "success": False, "error": warn
        })
        return update_core(state,
            ide_editor_scratchpad={"success": False, "error": warn},
            subagent_results=subagent_results,
        )

    # 3. 获取项目路径
    try:
        from app.services.project.project_context import project_context
        project_path_obj = project_context.get_project_path()
        project_path_str = str(project_path_obj)
    except Exception as e:
        logger.error(f"❌无法获取项目路径: {e}")
        return update_core(state,
            ide_editor_scratchpad={"success": False, "error": f"项目路径获取失败: {e}"}
        )

    # 4. 判断是否新建
    from pathlib import Path as _Path
    chapter_file = _Path(project_path_str) / "chapters" / f"{chapter_id}.md"
    is_new = not chapter_file.exists()
    logger.info(f"   content_source={content_source}, chapter_id={chapter_id}, is_new={is_new}, {len(content)}字")

    # 5. 构建子图输入
    subgraph_input = {
        "instruction": f"{'create' if is_new else 'update'} chapter {chapter_id} ({len(content)}字)",
        "content": content,
        "chapter_id": chapter_id,
        "chapter_title": "",
        "is_new": is_new,
        "project_path": project_path_str,
        "edit_plan": {},
        "attempt": 0,
        "max_attempts": 3,
        "error_log": [],
        "success": False,
        "written_chapter_id": "",
        "written_word_count": 0,
        "error_message": "",
    }

    try:
        graph = get_ide_editor_graph()
        result = await graph.with_config(
            run_name=f"IDEEditor - {chapter_id}",
            tags=["subagent", "ide_editor", "write", f"chapter_{chapter_id}"],
            metadata={
                "subagent_type": "ide_editor",
                "chapter_id": chapter_id,
                "is_new": is_new,
                "content_source": content_source,
                "word_count": len(content),
            }
        ).ainvoke(subgraph_input)

        success = result.get("success", False)
        written_id = result.get("written_chapter_id", "")
        word_count = result.get("written_word_count", 0)
        error_message = result.get("error_message", "")

        logger.info(f"   {'✅' if success else '❌'} IDEEditor 子图完成: success={success}, {word_count}字")

        subagent_results = list(core.get("subagent_results", []))
        subagent_results.append({
            "worker": "IDEEditor",
            "type": "write",
            "success": success,
            "result": {
                "chapter_id": written_id or chapter_id,
                "is_new": is_new,
                "word_count": word_count,
            },
            "summary": (
                f"{'新建' if is_new else '更新'}章节 {chapter_id} 成功 ({word_count}字)"
                if success else f"写入失败: {error_message}"
            )
        })

        # 🔥 更新 phase：写入完成
        return update_core(state,
            ide_editor_scratchpad={
                "success": success,
                "chapter_id": written_id or chapter_id,
                "is_new": is_new,
                "word_count": word_count,
                "error": error_message if not success else "",
            },
            subagent_results=subagent_results,
            current_phase="completed" if success else "error",
            progress_percent=100 if success else 80,
        )

    except Exception as e:
        logger.error(f"❌ IDEEditor 子图异常: {e}", exc_info=True)
        subagent_results = list(core.get("subagent_results", []))
        subagent_results.append({
            "worker": "IDEEditor", "type": "write",
            "success": False, "error": str(e)
        })
        return update_core(state,
            ide_editor_scratchpad={"success": False, "error": str(e)},
            subagent_results=subagent_results,
            current_phase="error",
        )


# ==================== 两个 Human Review 节点 ====================

async def human_review_plan_node(state: AgentState, runtime) -> Dict[str, Any]:
    """计划审核节点 - Planner 后的第一次审核"""
    logger.info("👤 Human Review (Plan): 等待用户审核计划...")
    
    # 使用原有的 human_review_node 逻辑
    return await human_review_node(state, runtime)


def _detect_review_intent(user_input: str) -> str:
    """检测用户输入是否是审核指令
    
    Returns:
        "approve" | "reject" | "modify" | "new_conversation"
    """
    if not user_input:
        return "new_conversation"
    
    text = user_input.lower().strip()
    
    # 短消息 + 关键词 才算审核指令
    approve_keywords = ["确认", "同意", "批准", "通过", "好的", "可以", "没问题", "approve", "yes", "ok"]
    reject_keywords = ["拒绝", "不要", "取消", "重来", "不行", "reject", "no", "cancel"]
    modify_keywords = ["修改", "调整", "改一下", "modify"]
    
    # 只有短消息才认为是审核指令
    if len(text) < 30:
        for kw in approve_keywords:
            if kw in text:
                return "approve"
        for kw in reject_keywords:
            if kw in text:
                return "reject"
        for kw in modify_keywords:
            if kw in text:
                return "modify"
    
    return "new_conversation"


async def human_review_result_node(state: AgentState, runtime) -> Dict[str, Any]:
    """结果审核节点 - 🔥 智能处理用户输入
    
    检测用户输入是审核指令还是新对话：
    - 审核指令 → 执行审核操作
    - 新对话 → 自动 approve + 保存新对话内容
    """
    logger.info("👤 Human Review (Result): 处理用户输入...")
    
    core = state["core"]
    user_input = core.get("user_input", "")
    review_status = core.get("review_status", "pending")
    
    # 如果已经审核过，直接返回
    if review_status in ["approved", "rejected", "modified"]:
        logger.info(f"✅ 审核已完成: {review_status}")
        return state
    
    # 🔥 检测用户输入意图
    review_intent = _detect_review_intent(user_input)
    logger.info(f"📝 检测到用户意图: {review_intent}")
    
    if review_intent == "approve":
        return update_core(state, review_status="approved")
    
    elif review_intent == "reject":
        return update_core(state, review_status="rejected")
    
    elif review_intent == "modify":
        return update_core(state, 
            review_status="modified",
            review_feedback=user_input
        )
    
    else:
        # 🔥 新对话：自动 approve + 标记新对话
        logger.info("💬 用户发送新对话，自动确认当前任务")
        
        # 生成任务完成摘要
        subagent_results = core.get("subagent_results", [])
        success_count = sum(1 for r in subagent_results if r.get("success"))
        task_summary = f"✨ 已完成 {success_count}/{len(subagent_results)} 个步骤"
        
        return update_core(state,
            review_status="approved",
            has_new_conversation=True,
            new_user_input=user_input,
            task_completion_summary=task_summary
        )


# ==================== 两个 Loop Manager 节点 ====================

async def loop_manager_plan_node(state: AgentState, runtime) -> Dict[str, Any]:
    """计划回滚节点"""
    logger.info("🔄 Loop Manager (Plan): 用户拒绝计划，准备重新规划...")
    return await loop_manager_node(state, runtime)


async def loop_manager_result_node(state: AgentState, runtime) -> Dict[str, Any]:
    """结果回滚节点"""
    logger.info("🔄 Loop Manager (Result): 用户拒绝结果，准备重新执行...")
    
    core = state["core"]
    metrics = state.get("metrics", {})
    retry_count = metrics.get("retry_count", 0)
    
    # 重置执行状态，但不重置计划
    return {
        **state,
        "core": {
            **core,
            "subagent_results": [],
            "review_status": "pending",
            # 🔥 清空 scratchpad
            "lore_scratchpad": "",
            "architect_scratchpad": "",
            "draft_scratchpad": "",
            "polisher_scratchpad": "",
            "ide_editor_scratchpad": {},      # 🔥 新增
            # 🔥 清空 Plan-and-Execute 状态
            "outline_scratchpad": "",
            "outline_approved": False,
            "consistency_feedback": "",
        },
        "metrics": {
            **metrics,
            "retry_count": retry_count + 1
        }
    }


async def applier_then_output_node(state: AgentState, runtime) -> Dict[str, Any]:
    """🔥 应用结果后处理新对话
    
    场景：用户在等待审核时发送了新对话
    处理：
    1. 先执行 applier 应用结果
    2. 重置状态为新对话
    3. 路由到 output 处理新对话
    """
    logger.info("🔀 Applier Then Output: 应用结果后处理新对话...")
    
    # 1. 先执行 applier 逻辑
    state = await applier_node(state, runtime)
    
    # 2. 获取新对话信息
    core = state["core"]
    new_user_input = core.get("new_user_input", "")
    task_summary = core.get("task_completion_summary", "")
    
    if new_user_input:
        logger.info(f"💬 准备处理新对话: {new_user_input[:50]}...")
        
        # 重置状态为新对话
        return update_core(state,
            user_input=new_user_input,
            has_new_conversation=False,
            new_user_input="",
            task_completion_summary=task_summary,
            mode="completed",
            subagent_results=[],
            review_status="pending",
            # 🔥 清空 scratchpad
            lore_scratchpad="",
            architect_scratchpad="",
            draft_scratchpad="",
            polisher_scratchpad="",
            ide_editor_scratchpad={},     # 🔥 新增
            # 🔥 清空 Plan-and-Execute 状态
            outline_scratchpad="",
            outline_approved=False,
            consistency_feedback="",
        )
    
    return state


# ==================== 主图构建 ====================

def create_agent_graph() -> CompiledStateGraph:
    """
    创建 Agent Graph - Supervisor 架构（激进改造版）
    
    🔥 架构升级：从流水线到指挥官
    - 删除：Planner、Executor、Loop_Manager
    - 保留：Supervisor 作为唯一的大脑
    - 拓扑：星形结构（Supervisor 居中，Workers 环绕）
    """
    logger.info("🔧 创建 Agent Graph（Supervisor 架构）...")
    
    workflow = StateGraph(
        state_schema=AgentState,
        context_schema=AgentContext
    )
    
    # ==================== 添加节点 ====================
    
    # 入口层
    workflow.add_node("intent_router", intent_router_node)
    
    # 核心层（唯一大脑）
    workflow.add_node("supervisor", supervisor_node)
    
    # 专家层（5个 Workers - 🔥 子图 State Transform 包装器）
    workflow.add_node("sub_lore_keeper", sub_lore_keeper_node)
    workflow.add_node("sub_ghostwriter", sub_ghostwriter_node)
    workflow.add_node("sub_architect", sub_architect_node)
    workflow.add_node("sub_polisher", sub_polisher_node)
    workflow.add_node("sub_ide_editor", sub_ide_editor_node)  # 🔥 新增
    
    # 交互层
    workflow.add_node("human_review", human_review_node)
    workflow.add_node("applier", applier_node)
    
    # 输出层
    workflow.add_node("output", output_node)
    
    # ==================== 设置入口 ====================
    workflow.set_entry_point("intent_router")
    
    # ==================== 添加边 ====================
    
    # 1. Intent Router 分流
    # - chat: 直接输出
    # - query: 简单查询 → sub_lore_keeper → output
    # - creation: 复杂创作 → supervisor（动态决策）
    workflow.add_conditional_edges(
        "intent_router",
        get_next_node,
        {
            "output": "output",
            "sub_lore_keeper": "sub_lore_keeper",
            "supervisor": "supervisor"
        }
    )
    
    # 2. Supervisor → 动态路由到 Worker 或结束
    # 🔥 Supervisor 架构核心：LLM 决定下一个 Worker
    workflow.add_conditional_edges(
        "supervisor",
        route_supervisor,
        {
            "sub_lore_keeper": "sub_lore_keeper",
            "sub_ghostwriter": "sub_ghostwriter",
            "sub_architect": "sub_architect",
            "sub_polisher": "sub_polisher",
            "sub_ide_editor": "sub_ide_editor",   # 🔥 新增
            "output": "output",  # 🔥 FINISH → output 节点
            "human_review": "human_review"
        }
    )
    
    # 3. 4 个 Worker → 回到 Supervisor 汇报
    # 🔥 Supervisor 架构：Workers 干完活必须回到 Supervisor
    workflow.add_edge("sub_lore_keeper", "supervisor")
    # 🔥 Ghostwriter 特殊：细纲完成后路由到 human_review，其他情况回 Supervisor
    def route_after_ghostwriter(state: AgentState) -> str:
        """判断 Ghostwriter 完成后的路由
        
        细纲写完且未审核 → human_review（触发 interrupt_before 暂停）
        正文/其他  → supervisor（继续决策）
        """
        core = state["core"]
        outline = core.get("outline_scratchpad", "")
        outline_approved = core.get("outline_approved", False)
        if outline and not outline_approved:
            logger.info("📋 Ghostwriter 细纲已完成且未审核 → 路由到 human_review")
            # 🔥 更新进度元数据：标记等待细纲审核
            # 注意：这里只是路由决策，实际状态更新在 human_review_node 中完成
            return "human_review"
        logger.info("✍️ Ghostwriter 非细纲或已审核 → 路由回 supervisor")
        return "supervisor"
    
    workflow.add_conditional_edges(
        "sub_ghostwriter",
        route_after_ghostwriter,
        {
            "human_review": "human_review",
            "supervisor": "supervisor",
        }
    )
    workflow.add_edge("sub_architect", "supervisor")
    workflow.add_edge("sub_polisher", "supervisor")
    workflow.add_edge("sub_ide_editor", "applier")  # 🔥 ide_editor 完成后→ applier 只做SSE推送
    
    # 4. Human Review → Applier / Supervisor
    # - approved: 应用结果 → output
    # - rejected: 回到 Supervisor 重新决策
    def route_after_human_review(state: AgentState) -> Literal["sub_ide_editor", "supervisor"]:
        """人工审核后的路由
        
        🔥 区分细纲审核 vs 普通审核：
        - 细纲审核通过（无正文）→ 回 Supervisor 写正文
        - 普通审核通过（有正文）→ IDEEditor 写入文件
        - 拒绝/修改 → 回 Supervisor 重新决策
        """
        core = state.get("core", {})
        review_status = core.get("review_status", "pending")
        outline_approved = core.get("outline_approved", False)
        draft = core.get("draft_scratchpad", "")
        
        logger.info(f"🔀 Human Review 路由: review_status={review_status}, outline_approved={outline_approved}, has_draft={bool(draft)}")
        
        # 🔥 细纲审核通过，但还没有正文 → 回到 Supervisor 写正文
        if review_status == "approved" and outline_approved and not draft.strip():
            logger.info("📋 细纲审核通过，路由回 Supervisor 写正文")
            return "supervisor"
        
        if review_status == "approved":
            logger.info("✅ 审核通过，路由到 IDEEditor 写入文件")
            return "sub_ide_editor"
        elif review_status in ["rejected", "modified"]:
            logger.info(f"🔄 审核{review_status}，路由回 supervisor")
            return "supervisor"
        else:
            # pending 或其他 → 默认回 supervisor
            logger.info(f"📝 review_status={review_status}，默认路由到 supervisor")
            return "supervisor"
    
    workflow.add_conditional_edges(
        "human_review",
        route_after_human_review,
        {
            "sub_ide_editor": "sub_ide_editor",  # 🔥 审核通过→ IDEEditor 执行写入
            "supervisor": "supervisor"
        }
    )
    
    # 5. Applier → Output → END
    workflow.add_edge("applier", "output")
    workflow.add_edge("output", END)
    
    # ==================== 编译 ====================
    checkpointer = get_checkpointer_sync()
    
    compiled_graph = workflow.compile(
        checkpointer=checkpointer,
        # 🔥 Tier2: 不再使用 interrupt_before
        # human_review_node 内部主动调用 interrupt() 暂停
        debug=True
    )
    
    logger.info("✅ LangGraph Agent 状态图创建完成（Supervisor + 子图架构）")
    logger.info("   入口层: intent_router")
    logger.info("   核心层: supervisor (唯一大脑)")
    logger.info("   专家层 (独立子图):")
    logger.info("     - sub_lore_keeper  (ReAct: plan → execute → observe)")
    logger.info("     - sub_ghostwriter  (Reflection: draft → critic ⇄ refine)")
    logger.info("     - sub_architect    (Linear: analyze → design)")
    logger.info("     - sub_polisher     (Linear: analyze → rewrite → safety)")
    logger.info("     - sub_ide_editor   (Pure-Python: plan → execute → verify)")
    logger.info("   交互层: human_review, applier (pure-SSE)")
    logger.info("   输出层: output")
    logger.info(f"   Checkpointer: AsyncSqliteSaver (持久化)")
    logger.info(f"   中断点: 无（自动执行到底）")
    
    return compiled_graph


def get_agent_graph():
    """获取全局状态图实例"""
    global _agent_graph
    if _agent_graph is None:
        _agent_graph = create_agent_graph()
    return _agent_graph


def reset_agent_graph():
    """重置全局状态图实例和 checkpointer"""
    global _agent_graph
    _agent_graph = None
    reset_checkpointer()
    logger.info("🔄 Agent Graph 和 Checkpointer 已重置")
