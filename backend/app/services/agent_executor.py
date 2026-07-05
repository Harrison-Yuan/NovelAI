"""
Agent 执行器 v3 - 单核 Agent 架构

简化自 v2 多 Agent 架构:
- 删除 intent_router 分类逻辑
- 删除 Supervisor resume/create_new 决策
- 删除 subagent_logs/tool_calls 结构化数据收集（由 agent_node 自行管理）
- 保留: SSE 流式推送、token 统计、消息持久化、取消机制
"""

import json
from typing import Dict, Any, Optional
from pathlib import Path

from app.core.logging_config import get_logger
from app.langgraph_agent.runtime import get_runtime
from app.langgraph_agent.state import create_initial_state, NovelContext
from app.langgraph_agent.context_store import context_store
from app.services.project.project_context import project_context
from app.tools.loader import auto_load_tools as register_all_tools
from langsmith import traceable

logger = get_logger(__name__)

# Agent 崩溃日志
_CRASH_LOG_PATH = Path("/tmp/ainovel_agent_crash.json")


def _record_crash(session_id: str, error: str, stage: str):
    try:
        _CRASH_LOG_PATH.write_text(json.dumps({
            "session_id": session_id,
            "error": error,
            "stage": stage,
        }, ensure_ascii=False))
    except Exception:
        pass


class AgentExecutor:
    """Agent 执行器"""

    def __init__(self):
        self._tools_registered = False

    def _ensure_tools_registered(self):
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
        db,
        event_callback: Optional[callable] = None,
    ) -> Dict[str, Any]:
        """执行 Agent

        Args:
            user_input: 用户输入
            user_id: 用户 ID
            session_id: 会话 ID
            context_data: 上下文数据
            db: 数据库会话
            event_callback: 事件回调 async def callback(event_type, event_data)
        """
        try:
            logger.info(f"🚀 开始执行 Agent v3: session={session_id}")

            self._ensure_tools_registered()

            # Token 统计
            from app.llm.token_tracker import get_token_tracker, set_current_session, clear_current_session
            set_current_session(session_id)
            get_token_tracker().start_session(session_id)

            # 取消机制
            from app.langgraph_agent.cancellation_manager import get_cancellation_manager
            cancel_mgr = get_cancellation_manager()
            cancel_token = cancel_mgr.create_token(session_id)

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
                model=context_data.get('model'),
            )

            # 保存用户消息
            work_id = project_context.get_work_id()
            if work_id:
                try:
                    project_context.save_chat_message(
                        session_id=session_id,
                        message={"role": "user", "content": user_input},
                    )
                except Exception as e:
                    logger.error(f"保存用户消息失败: {e}")

            # 加载会话上下文
            from app.langgraph_agent.context_loader import load_session_context
            session_context_data = await load_session_context(session_id, max_messages=10)
            logger.info(f"📚 会话上下文: {len(session_context_data.recent_messages)} 条消息")

            # 获取图
            graph = get_agent_graph()
            config = {
                "configurable": {"thread_id": session_id},
                "recursion_limit": 100,
            }

            # 创建初始状态
            initial_state = create_initial_state(
                user_input=user_input,
                user_id=user_id,
                session_id=session_id,
                context=novel_context,
                max_iterations=10,
            )
            initial_state["core"]["context_data"] = session_context_data.to_dict()

            # 流式执行
            from app.langgraph_agent.runtime import get_runtime
            runtime = get_runtime()
            # 注: agent_executor 是旧版 v2 执行器，建议改用 runtime.run()

            final_output = ""
            tool_calls_count = 0

            try:
                async for sse_message in sse_service.stream_graph_events(
                    graph=graph,
                    input_data=initial_state,
                    config=config,
                ):
                    # 检查取消
                    if cancel_mgr.is_cancelled(session_id):
                        reason = cancel_mgr.get_cancel_reason(session_id)
                        logger.info(f"⚠️ 请求已取消: {reason}")
                        if event_callback:
                            await event_callback("cancelled", {"reason": reason or "用户取消"})
                        break

                    # 回调事件
                    if event_callback:
                        await self._parse_and_callback(sse_message, event_callback)

                    # 收集流式内容
                    if "event: stream" in sse_message:
                        lines = sse_message.split("\n")
                        data_line = next((l for l in lines if l.startswith("data: ")), None)
                        if data_line:
                            event_data = json.loads(data_line.replace("data: ", ""))
                            delta = event_data.get("delta", "")
                            if delta:
                                final_output += delta

            except Exception as stream_error:
                logger.error(f"流式执行失败: {stream_error}", exc_info=True)
                raise

            # Token 统计
            token_stats = get_token_tracker().get_stats(session_id)

            # 保存 AI 回复
            if work_id and final_output:
                try:
                    project_context.save_chat_message(
                        session_id=session_id,
                        message={
                            "role": "assistant",
                            "content": final_output,
                            "tokens_used": token_stats.total_tokens,
                            "prompt_tokens": token_stats.prompt_tokens,
                            "completion_tokens": token_stats.completion_tokens,
                            "cache_hit_tokens": token_stats.cache_hit_tokens,
                            "cache_hit_rate": round(token_stats.cache_hit_rate, 1),
                        },
                    )
                    if event_callback:
                        await event_callback("message_saved", {"session_id": session_id})
                except Exception as e:
                    logger.error(f"保存AI回复失败: {e}")

            # 推送 session_end
            if event_callback:
                await event_callback("session_end", {
                    "tokens_used": token_stats.total_tokens,
                    "prompt_tokens": token_stats.prompt_tokens,
                    "completion_tokens": token_stats.completion_tokens,
                    "cache_hit_rate": round(token_stats.cache_hit_rate, 1),
                })

            logger.info(f"✅ Agent 执行完成: {len(final_output)} 字")

            return {
                "success": True,
                "final_output": final_output,
                "token_stats": {
                    "total_tokens": token_stats.total_tokens,
                    "prompt_tokens": token_stats.prompt_tokens,
                    "completion_tokens": token_stats.completion_tokens,
                    "cache_hit_rate": round(token_stats.cache_hit_rate, 1),
                },
            }

        except Exception as e:
            _record_crash(session_id, f"{type(e).__name__}: {e}", "agent_execution")
            logger.error(f"Agent 执行失败: {e}", exc_info=True)
            if event_callback:
                await event_callback("error", {"error": str(e)})
            return {"success": False, "error": str(e)}

        finally:
            context_store.remove(session_id)
            try:
                get_token_tracker().end_session(session_id)
                clear_current_session()
            except Exception:
                pass
            cancel_mgr.cleanup(session_id)

    async def _parse_and_callback(self, event_str: str, callback: callable):
        """解析 SSE 事件并回调"""
        try:
            if not event_str.startswith("event: "):
                return
            lines = event_str.split("\n")
            event_type = lines[0].replace("event: ", "").strip()
            data_line = next((l for l in lines if l.startswith("data: ")), None)
            if data_line:
                event_data = json.loads(data_line.replace("data: ", ""))
                await callback(event_type, event_data)
        except Exception as e:
            logger.warning(f"解析事件失败: {e}")


# 全局单例
_agent_executor: Optional[AgentExecutor] = None


def get_agent_executor() -> AgentExecutor:
    global _agent_executor
    if _agent_executor is None:
        _agent_executor = AgentExecutor()
    return _agent_executor
