"""
Agent 执行器 - 封装 Agent 执行逻辑

将 Agent 执行逻辑从 API 端点中分离，便于后台任务调用
"""

import asyncio
from typing import Dict, Any, Optional
from datetime import datetime
from sqlalchemy.orm import Session

from app.core.logging_config import get_logger
from app.langgraph_agent.graph import get_agent_graph
from app.langgraph_agent.state import create_initial_state, NovelContext
from app.langgraph_agent.context_store import context_store
from app.services.project.project_context import project_context
from app.tools.loader import auto_load_tools as register_all_tools
from app.api.deps import TokenUser
from app.core.timezone import isoformat
from langsmith import traceable
import traceback
import json
from pathlib import Path

logger = get_logger(__name__)

# 🔥 Agent 崩溃日志（供 diagnose_last_run.py 读取）
_CRASH_LOG_PATH = Path("/tmp/ainovel_agent_crash.json")


def _record_crash(session_id: str, error: str, stage: str):
    """记录 Agent 初始化/执行阶段的崩溃"""
    try:
        _CRASH_LOG_PATH.write_text(json.dumps({
            "session_id": session_id,
            "error": error,
            "stage": stage,
            "timestamp": isoformat(),
        }, ensure_ascii=False))
    except Exception:
        pass



class AgentExecutor:
    """Agent 执行器"""
    
    def __init__(self):
        self._tools_registered = False
    
    def _ensure_tools_registered(self):
        """确保工具已注册"""
        if not self._tools_registered:
            register_all_tools()
            self._tools_registered = True
            logger.info("✅ 工具已注册")
    
    @traceable(name="agent_conversation", run_type="chain")
    async def execute(
        self,
        user_input: str,
        user_id: str,
        session_id: str,
        context_data: Dict[str, Any],
        db: Session,
        event_callback: Optional[callable] = None
    ) -> Dict[str, Any]:
        """
        执行 Agent
        
        Args:
            user_input: 用户输入
            user_id: 用户 ID
            session_id: 会话 ID
            context_data: 上下文数据
            db: 数据库会话
            event_callback: 事件回调函数 async def callback(event_type: str, event_data: dict)
            
        Returns:
            执行结果字典
        """
        try:
            logger.info(f"🚀 开始执行 Agent: session={session_id}, user={user_id}")
            
            # 确保工具已注册
            self._ensure_tools_registered()
            
            # 🔥 设置当前session用于token统计
            from app.llm.token_tracker import get_token_tracker, set_current_session, clear_current_session
            set_current_session(session_id)
            get_token_tracker().start_session(session_id)
            
            # 🔥 集成取消机制
            from app.langgraph_agent.cancellation_manager import get_cancellation_manager
            cancel_mgr = get_cancellation_manager()
            cancel_token = cancel_mgr.create_token(session_id)
            logger.info(f"🔥 取消令牌已创建: {session_id}")
            
            # 构建小说上下文
            novel_context = NovelContext(
                work_id=context_data.get('work_id', ''),
                user_id=user_id,
                current_chapter=context_data.get('current_chapter'),
                current_position=context_data.get('current_position'),
                selected_text=context_data.get('selected_text'),
                characters=context_data.get('characters', []),
                outline=context_data.get('outline'),
                worldbuilding=context_data.get('worldbuilding'),
                writing_style=context_data.get('writing_style'),
                novel_genre=context_data.get('novel_genre'),
                model=context_data.get('model')
            )
            
            # 创建轻量级用户对象
            user = TokenUser(id=user_id, email=None, name=None)
            
            # ✅ 保存用户消息到项目本地文件
            work_id = project_context.get_work_id()
            if work_id:
                try:
                    logger.info(f"💾 保存用户消息: user_id={user_id}, work_id={work_id}, session_id={session_id}")
                    project_context.save_chat_message(
                        session_id=session_id,
                        message={
                            "role": "user",
                            "content": user_input
                        }
                    )
                    logger.info(f"✅ 用户消息已保存到项目本地")
                except Exception as save_error:
                    logger.error(f"❌ 保存用户消息失败: {save_error}", exc_info=True)
            
            # 🔥 加载会话上下文（历史消息 + 压缩摘要）
            from app.langgraph_agent.context_loader import load_session_context
            session_context_data = await load_session_context(session_id, max_messages=10)
            logger.info(f"📚 已加载会话上下文: {len(session_context_data.recent_messages)} 条消息")
            
            # 获取 Agent 图
            graph = get_agent_graph()
            config = {"configurable": {"thread_id": session_id}, "recursion_limit": 100}
            
            # 🔥 检查是否有未完成的状态
            state = await graph.aget_state(config)
            
            # 🔥 检测意图变化
            from app.langgraph_agent.intent_change_detector import get_intent_change_detector
            intent_detector = get_intent_change_detector()
            intent_change_result = await intent_detector.detect_intent_change(
                state, 
                user_input,
                novel_context=context_data
            )
            
            # 🔥 如果检测到意图变化，强制创建新对话
            force_new_conversation = intent_change_result["should_interrupt"]
            
            if force_new_conversation:
                logger.info(f"⚠️ 检测到意图变化，将中断当前任务并创建新对话")
                logger.info(f"   原因: {intent_change_result['reason']}")
                
                # 推送中断通知
                if event_callback:
                    await event_callback("task_interrupted", {
                        "reason": intent_change_result["reason"],
                        "message": "已中断当前任务，开始处理新请求"
                    })
                
                should_resume = False
                should_create_new = True
                response_gen = None
            else:
                # 🔥 使用统一的 checkpoint 决策逻辑
                should_resume = False
                should_create_new = True
                response_gen = None
                
                # 简单判断：如果有未完成的状态，询问用户是否继续
                if state and state.next:
                    logger.info("🔄 检测到未完成的任务，创建新对话")
                    should_resume = False
                    should_create_new = True
                else:
                    logger.info("🆕 没有未完成的任务，创建新对话")
                    should_resume = False
                    should_create_new = True
            
            # 🔥 根据决策结果执行
            initial_state = None
            existing_plan = None
            
            if should_resume:
                # 读档：恢复执行
                logger.info("🔄 读档：从 Checkpoint 恢复执行")
                
                # 🔥 如果有响应生成器，推送确认消息
                if response_gen and event_callback:
                    async for event_str in response_gen:
                        # 解析 SSE 事件并转换为回调
                        await self._parse_and_callback(event_str, event_callback)
                
                # 🔥 保存现有计划数据
                if state and state.values:
                    existing_plan = state.values.get("core", {}).get("high_level_plan", [])
                    if existing_plan:
                        logger.info(f"📋 使用已有计划数据: {len(existing_plan)} 步骤")
            
            elif should_create_new:
                # 新建：创建新对话
                logger.info("🆕 新建：创建新对话")
                
                # 创建初始状态
                initial_state = create_initial_state(
                    user_input=user_input,
                    user_id=user_id,
                    session_id=session_id,
                    context=novel_context,
                    max_iterations=10
                )
                
                # 🔥 将会话上下文放入 state
                initial_state["core"]["context_data"] = session_context_data.to_dict()
            
            else:
                # 不执行（已推送响应）
                logger.info("⏸️ 不执行：已推送响应给用户")
                
                # 🔥 推送响应生成器的内容
                if response_gen and event_callback:
                    async for event_str in response_gen:
                        await self._parse_and_callback(event_str, event_callback)
                
                return {
                    "success": True,
                    "final_output": "",
                    "no_execution": True
                }
            
            # 🔥 使用新的统一 SSE 架构
            from app.langgraph_agent.sse import SSEStreamService
            
            sse_service = SSEStreamService()
            
            # 收集结构化数据
            structured_data = {
                "plan": existing_plan if existing_plan else None,
                "subagent_logs": [],
                "tool_calls": [],
                "internal_thoughts": []
            }
            
            final_output = ""
            
            try:
                # 🔥 流式执行并推送事件
                async for sse_message in sse_service.stream_graph_events(
                    graph=graph,
                    input_data=initial_state,
                    config=config
                ):
                    # 🔥 检查取消状态
                    if cancel_mgr.is_cancelled(session_id):
                        reason = cancel_mgr.get_cancel_reason(session_id)
                        logger.info(f"⚠️ 请求已取消: {session_id}, 原因: {reason}")
                        if event_callback:
                            await event_callback("cancelled", {"reason": reason or "用户取消"})
                        break
                    
                    # 🔥 解析事件并回调
                    if event_callback:
                        await self._parse_and_callback(sse_message, event_callback)
                    
                    # 🔥 收集结构化数据
                    await self._collect_structured_data(sse_message, structured_data)
                    
                    # 🔥 收集流式内容
                    if "event: stream" in sse_message:
                        lines = sse_message.split("\n")
                        data_line = next((l for l in lines if l.startswith("data: ")), None)
                        if data_line:
                            import json
                            event_data = json.loads(data_line.replace("data: ", ""))
                            delta = event_data.get("delta", "")
                            if delta:
                                final_output += delta
                    
            except Exception as stream_error:
                logger.error(f"❌ 流式执行失败: {stream_error}", exc_info=True)
                raise
            
            logger.info(f"📊 收集到 final_output: 长度={len(final_output)}, 预览={final_output[:100] if final_output else '(空)'}")
            
            # 🔥 获取token统计
            token_stats = get_token_tracker().get_stats(session_id)
            
            # ✅ 保存AI回复到项目本地文件
            work_id = project_context.get_work_id()
            saved_message_id = None
            
            if work_id:
                try:
                    # 构建完整的消息数据
                    message_data = {
                        "role": "assistant",
                        "content": final_output or "",
                        "tokens_used": token_stats.total_tokens,
                        "prompt_tokens": token_stats.prompt_tokens,
                        "completion_tokens": token_stats.completion_tokens,
                        "cache_hit_tokens": token_stats.cache_hit_tokens,
                        "cache_miss_tokens": token_stats.cache_miss_tokens,
                        "cache_hit_rate": round(token_stats.cache_hit_rate, 1),
                        "tokens_saved": token_stats.tokens_saved
                    }
                    
                    # 添加结构化数据
                    has_structured_data = False
                    
                    if structured_data["plan"]:
                        message_data["plan"] = structured_data["plan"]
                        has_structured_data = True
                    
                    if structured_data["subagent_logs"]:
                        message_data["subagent_logs"] = structured_data["subagent_logs"]
                        has_structured_data = True
                    
                    if structured_data["tool_calls"]:
                        message_data["tool_calls"] = structured_data["tool_calls"]
                        has_structured_data = True
                    
                    if structured_data["internal_thoughts"]:
                        message_data["internal_thoughts"] = structured_data["internal_thoughts"]
                        has_structured_data = True
                    
                    # 只有当有内容或有结构化数据时才保存
                    if final_output or has_structured_data:
                        logger.info(f"💾 保存AI回复: session_id={session_id}, 内容长度={len(final_output)}")
                        
                        project_context.save_chat_message(
                            session_id=session_id,
                            message=message_data
                        )
                        logger.info(f"✅ AI回复已保存（包含结构化数据）")
                        
                        saved_message_id = message_data.get("timestamp", isoformat(datetime.now()))
                        
                        # 推送 message_saved 事件
                        if event_callback:
                            await event_callback("message_saved", {
                                "message_id": saved_message_id,
                                "session_id": session_id,
                                "has_plan": bool(structured_data["plan"]),
                                "has_subagent_logs": bool(structured_data["subagent_logs"]),
                                "has_tool_calls": bool(structured_data["tool_calls"])
                            })
                except Exception as save_error:
                    logger.error(f"❌ 保存AI回复失败: {save_error}", exc_info=True)
            
            # 推送 session_end 事件
            if event_callback:
                await event_callback("session_end", {
                    "tokens_used": token_stats.total_tokens,
                    "prompt_tokens": token_stats.prompt_tokens,
                    "completion_tokens": token_stats.completion_tokens,
                    "cache_hit_tokens": token_stats.cache_hit_tokens,
                    "cache_miss_tokens": token_stats.cache_miss_tokens,
                    "cache_hit_rate": round(token_stats.cache_hit_rate, 1),
                    "tokens_saved": token_stats.tokens_saved
                })
            
            logger.info(f"✅ Agent 执行完成: session={session_id}")
            
            return {
                "success": True,
                "final_output": final_output,
                "token_stats": {
                    "total_tokens": token_stats.total_tokens,
                    "prompt_tokens": token_stats.prompt_tokens,
                    "completion_tokens": token_stats.completion_tokens,
                    "cache_hit_tokens": token_stats.cache_hit_tokens,
                    "cache_miss_tokens": token_stats.cache_miss_tokens,
                    "cache_hit_rate": round(token_stats.cache_hit_rate, 1),
                    "tokens_saved": token_stats.tokens_saved
                },
                "structured_data": structured_data
            }
            
        except Exception as e:
            _record_crash(session_id, f"{type(e).__name__}: {e}", "agent_execution")
            logger.error(f"❌ Agent 执行失败: {e}", exc_info=True)
            
            if event_callback:
                await event_callback("error", {"error": str(e)})
            
            return {
                "success": False,
                "error": str(e)
            }
        
        finally:
            # 清理
            context_store.remove(session_id)
            try:
                get_token_tracker().end_session(session_id)
                clear_current_session()
            except Exception as cleanup_error:
                logger.warning(f"Token tracker cleanup error: {cleanup_error}")
            cancel_mgr.cleanup(session_id)

            # 🔥 跨会话记忆：记录会话快照 + 触发后台整合
            try:
                from app.services.agent_memory.session_recorder import record_session_snapshot
                from app.services.agent_memory.consolidator import try_consolidate

                # 获取最终 state 用于快照提取
                _final_state = {}
                try:
                    _final_state = (await graph.aget_state(config)).values or {}
                except Exception:
                    pass

                _token_stats_dict = {}
                try:
                    _ts = get_token_tracker().get_stats(session_id)
                    _token_stats_dict = {
                        "total_tokens": _ts.total_tokens,
                        "completion_tokens": _ts.completion_tokens,
                    }
                except Exception:
                    pass

                # 同步写快照（轻量，不阻塞）
                record_session_snapshot(
                    session_id=session_id,
                    state=_final_state,
                    token_stats=_token_stats_dict,
                )

                # 后台触发整合（不阻塞主流程）
                asyncio.create_task(try_consolidate())
            except Exception as mem_err:
                logger.debug(f"记忆钩子执行失败（非致命）: {mem_err}")
    
    async def _parse_and_callback(self, event_str: str, callback: callable):
        """解析 SSE 事件字符串并调用回调"""
        try:
            if not event_str.startswith("event: "):
                return
            
            lines = event_str.split("\n")
            event_type = lines[0].replace("event: ", "").strip()
            data_line = next((l for l in lines if l.startswith("data: ")), None)
            
            if data_line:
                import json
                event_data = json.loads(data_line.replace("data: ", ""))
                await callback(event_type, event_data)
        except Exception as e:
            logger.warning(f"解析事件失败: {e}")
    
    async def _collect_structured_data(self, event_str: str, structured_data: dict):
        """收集结构化数据"""
        try:
            if not event_str.startswith("event: "):
                return
            
            lines = event_str.split("\n")
            event_type = lines[0].replace("event: ", "").strip()
            data_line = next((l for l in lines if l.startswith("data: ")), None)
            
            if data_line:
                import json
                event_data = json.loads(data_line.replace("data: ", ""))
                
                # 收集不同类型的结构化数据
                if event_type == "plan_generated":
                    structured_data["plan"] = event_data.get("plan", [])
                
                elif event_type == "subagent_start":
                    structured_data["subagent_logs"].append({
                        "type": "start",
                        "subagent_type": event_data.get("subagent_type"),
                        "subagent_display": event_data.get("subagent_display"),
                        "objective": event_data.get("objective"),
                        "step_id": event_data.get("step_id"),
                        "timestamp": event_data.get("timestamp")
                    })
                
                elif event_type == "subagent_end":
                    structured_data["subagent_logs"].append({
                        "type": "end",
                        "subagent_type": event_data.get("subagent_type"),
                        "success": event_data.get("success"),
                        "summary": event_data.get("summary"),
                        "timestamp": event_data.get("timestamp")
                    })
                
                elif event_type == "sub:tool_start":
                    structured_data["tool_calls"].append({
                        "type": "start",
                        "tool_name": event_data.get("tool_name"),
                        "tool_display_name": event_data.get("tool_display_name"),
                        "args": event_data.get("args"),
                        "timestamp": event_data.get("timestamp")
                    })
                
                elif event_type == "sub:tool_result":
                    structured_data["tool_calls"].append({
                        "type": "result",
                        "tool_name": event_data.get("tool_name"),
                        "success": event_data.get("success"),
                        "result_summary": event_data.get("result_summary"),
                        "duration_ms": event_data.get("duration_ms"),
                        "timestamp": event_data.get("timestamp")
                    })
                
                elif event_type == "internal_thought":
                    structured_data["internal_thoughts"].append({
                        "subagent": event_data.get("subagent"),
                        "thought_type": event_data.get("thought_type"),
                        "content": event_data.get("content") or event_data.get("delta"),
                        "timestamp": event_data.get("timestamp")
                    })
        except Exception as e:
            logger.warning(f"收集结构化数据失败: {e}")


# 全局单例
_agent_executor: Optional[AgentExecutor] = None


def get_agent_executor() -> AgentExecutor:
    """获取全局 Agent 执行器"""
    global _agent_executor
    if _agent_executor is None:
        _agent_executor = AgentExecutor()
    return _agent_executor

