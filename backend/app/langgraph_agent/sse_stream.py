"""
SSE 流管理器 - 实现实时 SSE 推送

使用后台任务并发模式，确保 SSE 事件能够实时推送而不是积压。
"""

import asyncio
from typing import Dict, Any, Optional, AsyncGenerator
from datetime import datetime

from app.core.logging_config import get_logger
from app.langgraph_agent.sse_helper import sse_event

logger = get_logger(__name__)


class SSEStreamManager:
    """SSE 流管理器 - 管理后台任务和统一输出队列"""
    
    def __init__(self):
        self.output_queue: asyncio.Queue = asyncio.Queue()
        self.graph_done: bool = False
        self.final_output: str = ""
        self._tasks: list = []
    
    async def start(
        self,
        graph,
        initial_state: Optional[Dict],  # 🔥 允许 None
        context,
        config: Dict,
        sse_queue: asyncio.Queue,
        content_queue: asyncio.Queue
    ):
        """
        启动所有后台任务
        
        Args:
            graph: LangGraph 图实例
            initial_state: 初始状态（如果为 None，表示从已有状态恢复）
            context: AgentContext 上下文
            config: 图执行配置
            sse_queue: SSE 事件队列
            content_queue: 内容流队列
        """
        # 启动后台任务
        self._tasks = [
            asyncio.create_task(self._run_graph(graph, initial_state, context, config)),
            asyncio.create_task(self._consume_sse_queue(sse_queue)),
            asyncio.create_task(self._consume_content_queue(content_queue)),
        ]
    
    async def _run_graph(self, graph, initial_state: Optional[Dict], context, config: Dict):
        """后台任务：执行图并将事件放入输出队列"""
        # 🔥 集成错误恢复机制
        from app.langgraph_agent.error_recovery_manager import get_error_recovery_manager, RecoveryStrategy
        recovery_mgr = get_error_recovery_manager()
        
        session_id = config.get("configurable", {}).get("thread_id")
        
        try:
            # 🔥 关键修改：如果 initial_state 为 None，表示从已有状态继续
            if initial_state is None:
                logger.info("🔄 从已有状态继续执行（断点续传）")
                # 传入 None，LangGraph 会自动从 checkpointer 恢复状态
                async for event in graph.astream(None, context=context, config=config):
                    # 收集 final_output
                    for node_output in event.values():
                        if isinstance(node_output, dict):
                            if "final_output" in node_output:
                                self.final_output = node_output["final_output"] or ""
                            elif "core" in node_output:
                                core = node_output.get("core", {})
                                if isinstance(core, dict) and "final_output" in core:
                                    self.final_output = core["final_output"] or ""
                    
                    # 将图事件放入输出队列
                    await self.output_queue.put(("graph_event", event))
            else:
                logger.info("🆕 使用新状态开始执行")
                async for event in graph.astream(initial_state, context=context, config=config):
                    # 收集 final_output
                    for node_output in event.values():
                        if isinstance(node_output, dict):
                            if "final_output" in node_output:
                                self.final_output = node_output["final_output"] or ""
                            elif "core" in node_output:
                                core = node_output.get("core", {})
                                if isinstance(core, dict) and "final_output" in core:
                                    self.final_output = core["final_output"] or ""
                    
                    # 将图事件放入输出队列
                    await self.output_queue.put(("graph_event", event))
        except Exception as e:
            logger.error(f"❌ Graph execution error: {e}", exc_info=True)
            
            # 🔥 记录错误
            if session_id:
                node_name = "unknown"
                try:
                    # 尝试从错误堆栈中提取节点名称
                    import traceback
                    tb_str = traceback.format_exc()
                    # 简单的节点名称提取（可以改进）
                    for line in tb_str.split('\n'):
                        if '_node' in line or 'node' in line:
                            node_name = line.split('_node')[0].split()[-1] if '_node' in line else 'unknown'
                            break
                except:
                    pass
                
                await recovery_mgr.record_error(session_id, node_name, e)
                
                # 🔥 选择恢复策略
                strategy = recovery_mgr.choose_recovery_strategy(session_id, e, node_name)
                logger.info(f"🔧 选择恢复策略: {strategy.value}")
                
                # 🔥 尝试恢复
                recovery_result = await recovery_mgr.recover_from_error(session_id, e, strategy)
                
                if recovery_result:
                    logger.info(f"✅ 错误恢复成功: {recovery_result['strategy']}")
                    # 推送恢复通知
                    await self.output_queue.put(("sse", sse_event(
                        "error_recovered",
                        strategy=recovery_result['strategy'],
                        message=f"已从错误中恢复（策略：{recovery_result['strategy']}）"
                    )))
                else:
                    logger.error(f"❌ 错误恢复失败")
            
            await self.output_queue.put(("error", str(e)))
        finally:
            self.graph_done = True
            await self.output_queue.put(("done", None))
    
    async def _consume_sse_queue(self, sse_queue: asyncio.Queue):
        """后台任务：持续消费 SSE 队列并放入输出队列"""
        while not self.graph_done:
            try:
                # 使用短超时避免永久阻塞
                sse_event_str = await asyncio.wait_for(sse_queue.get(), timeout=0.1)
                
                # 🔥 解析 SSE 事件，提取 content 事件中的 delta 字段
                try:
                    if sse_event_str.startswith("event: content\n"):
                        # 提取 data 行
                        lines = sse_event_str.split("\n")
                        for line in lines:
                            if line.startswith("data: "):
                                import json
                                data = json.loads(line[6:])  # 去掉 "data: " 前缀
                                if "delta" in data:
                                    delta_content = data["delta"]
                                    self.final_output += delta_content
                                    logger.debug(f"📝 累积 content delta: +{len(delta_content)} 字符, 总长度={len(self.final_output)}")
                                break
                except Exception as parse_error:
                    logger.warning(f"⚠️ 解析 SSE content 事件失败: {parse_error}")
                
                await self.output_queue.put(("sse", sse_event_str))
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.warning(f"SSE consumer error: {e}")
                break
        
        # 清空剩余事件
        while not sse_queue.empty():
            try:
                sse_event_str = sse_queue.get_nowait()
                
                # 🔥 同样处理剩余事件中的 content
                try:
                    if sse_event_str.startswith("event: content\n"):
                        lines = sse_event_str.split("\n")
                        for line in lines:
                            if line.startswith("data: "):
                                import json
                                data = json.loads(line[6:])
                                if "delta" in data:
                                    delta_content = data["delta"]
                                    self.final_output += delta_content
                                    logger.debug(f"📝 累积剩余 content delta: +{len(delta_content)} 字符, 总长度={len(self.final_output)}")
                                break
                except Exception as parse_error:
                    logger.warning(f"⚠️ 解析剩余 SSE content 事件失败: {parse_error}")
                
                await self.output_queue.put(("sse", sse_event_str))
            except asyncio.QueueEmpty:
                break
        
        logger.info(f"✅ SSE 队列消费完成，final_output 总长度: {len(self.final_output)}")
    
    async def _consume_content_queue(self, content_queue: asyncio.Queue):
        """后台任务：持续消费内容流队列"""
        while not self.graph_done:
            try:
                content_event = await asyncio.wait_for(content_queue.get(), timeout=0.1)
                
                # 🔥 累积内容到 final_output
                if content_event.get("type") == "content" and content_event.get("content"):
                    self.final_output += content_event["content"]
                
                await self.output_queue.put(("content", content_event))
            except asyncio.TimeoutError:
                continue
            except Exception as e:
                logger.warning(f"Content consumer error: {e}")
                break
    
    async def stream(self) -> AsyncGenerator[str, None]:
        """
        从输出队列消费并 yield SSE 事件
        
        Yields:
            格式化的 SSE 事件字符串
        """
        while True:
            try:
                event_type, event_data = await asyncio.wait_for(
                    self.output_queue.get(), timeout=0.5
                )
            except asyncio.TimeoutError:
                if self.graph_done and self.output_queue.empty():
                    break
                continue
            
            if event_type == "done":
                break
            elif event_type == "error":
                yield sse_event("error", error=event_data)
                break
            elif event_type == "sse":
                # SSE 事件已格式化，直接 yield
                yield event_data
            elif event_type == "content":
                # 内容流事件
                content_event = event_data
                yield sse_event(
                    content_event["type"],
                    chapter_id=content_event.get("chapter_id"),
                    chapter_title=content_event.get("chapter_title"),
                    target_word_count=content_event.get("target_word_count"),
                    content=content_event.get("content"),
                    total_length=content_event.get("total_length"),
                    word_count=content_event.get("word_count"),
                    error=content_event.get("error"),
                    category="user_facing"
                )
            elif event_type == "graph_event":
                # 图事件需要进一步处理
                async for processed_event in self._process_graph_event(event_data):
                    yield processed_event
    
    async def _process_graph_event(self, event: Dict) -> AsyncGenerator[str, None]:
        """处理图节点事件并生成 SSE 事件"""
        from app.api.endpoints.ws_agent import (
            get_phase_from_node, get_phase_display
        )
        
        node_name = list(event.keys())[0]
        node_output = event[node_name]
        
        # 确保 node_output 是字典类型
        if not isinstance(node_output, dict):
            return
        
        # 任务列表更新
        if "tasks" in node_output and node_output.get("tasks"):
            tasks_data = []
            for i, task in enumerate(node_output["tasks"]):
                tasks_data.append({
                    "id": f"task_{i}",
                    "description": str(task.get("description", "")),
                    "tool_name": str(task.get("tool_name", "")),
                    "status": str(task.get("status", "pending"))
                })
            if tasks_data:
                yield sse_event("task_list_update", tasks=tasks_data, category="user_facing")
        
        # 注意：推理链/思考步骤 已通过 SSE 队列 (push_thinking_step) 实时推送
        # 这里不再处理 reasoning_chain，避免重复
        
        # 流式文本块
        if "output_chunks" in node_output and node_output.get("output_chunks"):
            chunks = node_output["output_chunks"]
            
            if node_name == "analyze_intent":
                event_type_name = "thinking_chunk"
                category = "internal_analysis"
            elif node_name == "plan_tasks":
                event_type_name = "planning_chunk"
                category = "internal_analysis"
            elif node_name == "stream_output":
                event_type_name = "final_summary_chunk"
                category = "user_facing"
            else:
                event_type_name = "text_chunk"
                category = "internal_analysis"
            
            for chunk in chunks:
                yield sse_event(event_type_name, content=chunk, category=category)
                await asyncio.sleep(0.01)
        
        # 工具执行结果
        current_results = node_output.get("current_tool_result") or node_output.get("tool_results")
        if current_results:
            for result in current_results:
                tool_name = str(result.get("tool_name", "unknown"))
                success = bool(result.get("success", False))
                
                if success:
                    status = "completed"
                elif result.get("correction"):
                    status = "failed_then_corrected"
                else:
                    status = "failed"
                
                observation = str(result.get("observation", "")) if result.get("observation") else ""
                
                data = result.get("data")
                summary_text = ""
                if data and isinstance(data, dict):
                    if "deleted_volumes" in data:
                        deleted_vols = len(data.get("deleted_volumes", []))
                        deleted_chs = len(data.get("deleted_chapters", []))
                        summary_text = f"删除了 {deleted_vols} 个卷，{deleted_chs} 个章节"
                    elif "total_volumes" in data:
                        summary_text = f"找到 {data.get('total_volumes', 0)} 个卷"
                    else:
                        summary_text = str(data)[:200]
                
                await asyncio.sleep(0.1)  # 确保数据库事务提交
                
                yield sse_event(
                    "tool_complete",
                    tool_name=tool_name,
                    tool_display=tool_name,
                    status=status,
                    observation=observation,
                    summary=summary_text,
                    step=int(result.get("step", 0)),
                    category="tool_execution"
                )
    
    async def cleanup(self):
        """清理后台任务"""
        for task in self._tasks:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
    
    def get_final_output(self) -> str:
        """获取最终输出"""
        return self.final_output
