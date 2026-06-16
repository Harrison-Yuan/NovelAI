"""
SSE 推送服务 - 基于 astream_events 的统一推送层

整合 LangGraph 事件流和手动推送，提供统一的 SSE 接口。

架构：
1. 自动推送：基于 astream_events 自动映射事件
2. 手动推送：提供便捷函数供节点内部调用
3. 队列管理：统一管理所有 SSE 事件
"""

import asyncio
from typing import Optional, AsyncGenerator, Dict, Any, Literal
from app.langgraph_agent.sse.schema import (
    SSEEvent, SSEEventBuilder, AgentType, format_sse_message
)
from app.langgraph_agent.sse.event_mapper import SSEEventMapper
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== 全局 SSE 队列 ====================

_sse_queue: Optional[asyncio.Queue] = None


def initialize_sse_queue() -> asyncio.Queue:
    """初始化 SSE 队列"""
    global _sse_queue
    _sse_queue = asyncio.Queue()
    logger.info("✅ SSE 队列已初始化")
    return _sse_queue


def get_sse_queue() -> Optional[asyncio.Queue]:
    """获取当前 SSE 队列"""
    return _sse_queue


def reset_sse_queue():
    """重置 SSE 队列"""
    global _sse_queue
    _sse_queue = None
    logger.info("🔄 SSE 队列已重置")


# ==================== 手动推送函数 ====================

async def push_sse_event(event: SSEEvent):
    """
    推送 SSE 事件到队列
    
    Args:
        event: SSE 事件对象
    """
    global _sse_queue
    
    if _sse_queue is None:
        logger.warning("⚠️ SSE 队列未初始化，跳过事件推送")
        return
    
    try:
        sse_msg = format_sse_message(event)
        await _sse_queue.put(sse_msg)
        logger.debug(f"📤 [SSE] 推送事件: {event.type} from {event.agent}")
    except Exception as e:
        logger.error(f"❌ 推送 SSE 事件失败: {e}")


# ==================== 新版推送函数（2026 最佳实践）====================

async def push_content(
    content: str,
    agent: AgentType = "Assistant",
    word_count: Optional[int] = None,
    is_streaming: bool = True,
    is_final: bool = False,
    content_type: str = "text"
):
    """
    推送核心内容（L0：默认展示）
    
    用于推送章节、代码、回答等核心内容
    
    Args:
        content: 内容文本
        agent: Agent 名称（默认 "Assistant"）
        word_count: 字数
        is_streaming: 是否流式推送
        is_final: 是否为最后一块
        content_type: 内容类型
    """
    event = SSEEventBuilder.content(
        content=content,
        agent=agent,
        word_count=word_count,
        is_streaming=is_streaming,
        is_final=is_final,
        content_type=content_type
    )
    await push_sse_event(event)


async def push_metadata(
    agent: AgentType = "Assistant",
    tokens: Optional[int] = None,
    prompt_tokens: Optional[int] = None,
    completion_tokens: Optional[int] = None,
    cache_hit_rate: Optional[float] = None,
    duration: Optional[float] = None,
    file_written: Optional[str] = None,
    chapter_id: Optional[str] = None,
    **extra
):
    """
    推送元数据（L1：底部折叠）
    
    用于推送 Token 统计、耗时、文件保存等信息
    
    Args:
        agent: Agent 名称
        tokens: 总 Token 数
        prompt_tokens: 输入 Token 数
        completion_tokens: 输出 Token 数
        cache_hit_rate: 缓存命中率
        duration: 耗时（秒）
        file_written: 写入的文件路径
        chapter_id: 章节 ID
        **extra: 额外的元数据
    """
    event = SSEEventBuilder.metadata_info(
        agent=agent,
        tokens=tokens,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        cache_hit_rate=cache_hit_rate,
        duration=duration,
        file_written=file_written,
        chapter_id=chapter_id,
        extra=extra if extra else None
    )
    await push_sse_event(event)


async def push_log(
    content: str,
    log_type: Literal["dispatch", "tool_call", "thought", "phase_change"],
    agent: AgentType = "Assistant",
    internal_agent: Optional[str] = None,
    tool_name: Optional[str] = None,
    phase: Optional[str] = None
):
    """
    推送执行日志（L2：可选展开）
    
    用于记录调度决策、工具调用、思考过程等
    
    Args:
        content: 日志内容
        log_type: 日志类型
        agent: Agent 名称
        internal_agent: 内部 Agent 名称
        tool_name: 工具名称
        phase: 阶段
    """
    event = SSEEventBuilder.log(
        content=content,
        log_type=log_type,
        agent=agent,
        internal_agent=internal_agent,
        tool_name=tool_name,
        phase=phase
    )
    await push_sse_event(event)


async def push_debug(
    content: str,
    agent: AgentType = "Assistant",
    event_type: Optional[str] = None,
    node_id: Optional[str] = None,
    state_snapshot: Optional[Dict[str, Any]] = None
):
    """
    推送调试信息（L3：开发者模式）
    
    用于记录完整事件流、状态快照等调试信息
    
    Args:
        content: 调试信息
        agent: Agent 名称
        event_type: 原始事件类型
        node_id: 节点 ID
        state_snapshot: 状态快照
    """
    event = SSEEventBuilder.debug_info(
        content=content,
        agent=agent,
        event_type=event_type,
        node_id=node_id,
        state_snapshot=state_snapshot
    )
    await push_sse_event(event)


# ==================== 特殊事件推送函数 ====================

async def push_interrupt(
    agent: AgentType,
    content: str,
    reason: str,
    requires_input: bool = True,
    options: Optional[list] = None
):
    """推送中断事件"""
    event = SSEEventBuilder.interrupt(
        agent=agent,
        content=content,
        reason=reason,
        requires_input=requires_input,
        options=options
    )
    await push_sse_event(event)


async def push_error(
    agent: AgentType,
    content: str,
    error_type: Optional[str] = None,
    traceback: Optional[str] = None
):
    """推送错误事件"""
    event = SSEEventBuilder.error(
        agent=agent,
        content=content,
        error_type=error_type,
        traceback=traceback
    )
    await push_sse_event(event)


# ==================== SSE 流生成器 ====================

class SSEStreamService:
    """
    SSE 流服务
    
    整合自动事件映射和手动推送，提供统一的 SSE 流。
    """
    
    def __init__(self):
        self.queue: asyncio.Queue = initialize_sse_queue()
        self.mapper = SSEEventMapper()
        self.graph_done = False
        self._tasks = []
    
    async def start_graph_stream(
        self,
        graph,
        initial_state: Optional[Dict],
        context,
        config: Dict
    ):
        """
        启动图执行并自动映射事件
        
        Args:
            graph: LangGraph 图实例
            initial_state: 初始状态
            context: 上下文
            config: 配置
        """
        # 启动后台任务：执行图并映射事件
        task = asyncio.create_task(
            self._run_graph_with_event_mapping(graph, initial_state, context, config)
        )
        self._tasks.append(task)
    
    async def _run_graph_with_event_mapping(
        self,
        graph,
        initial_state: Optional[Dict],
        context,
        config: Dict
    ):
        """后台任务：执行图并映射事件"""
        try:
            # 🔥 注入 LangSmith trace URL，方便前端一键跳转排查
            try:
                from app.core.langsmith_config import get_current_trace_info
                trace_info = get_current_trace_info()
                if trace_info:
                    await push_log(
                        content="Agent 任务开始",
                        log_type="thought",
                        agent="Supervisor",
                        internal_agent="Supervisor",
                        phase="start",
                    )
                    await push_metadata(
                        agent="Supervisor",
                        langsmith_trace_url=trace_info.get("trace_url"),
                    )
            except ImportError:
                pass
            
            # 🔥 使用 astream_events 获取底层事件流
            async for event in graph.astream_events(
                initial_state,
                context=context,
                config=config,
                version="v2"  # 使用 v2 版本
            ):
                # 通过 mapper 转换为 SSE 事件
                async for sse_msg in self.mapper.map_events([event]):
                    await self.queue.put(sse_msg)
        
        except Exception as e:
            logger.error(f"❌ 图执行失败: {e}", exc_info=True)
            
            # 推送错误事件
            error_event = SSEEventBuilder.error(
                agent="Supervisor",
                content=f"执行失败: {str(e)}",
                error_type=type(e).__name__
            )
            await self.queue.put(format_sse_message(error_event))
        
        finally:
            self.graph_done = True
            # 🔥 推送 trace URL（流结束时，确保前端总能拿到）
            try:
                from app.core.langsmith_config import get_current_trace_info
                trace_info = get_current_trace_info()
                if trace_info:
                    await push_metadata(
                        agent="Supervisor",
                        langsmith_trace_url=trace_info.get("trace_url"),
                    )
            except Exception:
                pass
            await self.queue.put(None)  # 结束标记
    
    async def stream(self) -> AsyncGenerator[str, None]:
        """
        生成 SSE 流
        
        Yields:
            格式化的 SSE 消息字符串
        """
        while True:
            try:
                # 从队列获取事件
                sse_msg = await asyncio.wait_for(
                    self.queue.get(),
                    timeout=0.5
                )
                
                # None 表示结束
                if sse_msg is None:
                    break
                
                yield sse_msg
            
            except asyncio.TimeoutError:
                # 超时检查是否完成
                if self.graph_done and self.queue.empty():
                    break
                continue
            
            except Exception as e:
                logger.error(f"❌ SSE 流生成失败: {e}")
                break
    
    async def stream_graph_events(
        self,
        graph,
        input_data: Optional[Dict],
        config: Dict
    ) -> AsyncGenerator[str, None]:
        """
        流式执行图并返回 SSE 事件
        
        整合自动映射和手动推送的事件
        
        Args:
            graph: LangGraph 图实例
            input_data: 输入数据
            config: 配置
            
        Yields:
            格式化的 SSE 消息字符串
        """
        try:
            # 🔥 启动后台任务执行图
            graph_task = asyncio.create_task(
                self._execute_graph_with_mapping(graph, input_data, config)
            )
            
            # 🔥 从队列中读取事件（包含自动映射和手动推送的事件）
            while True:
                try:
                    # 从队列获取事件
                    sse_msg = await asyncio.wait_for(
                        self.queue.get(),
                        timeout=0.5
                    )
                    
                    # None 表示结束
                    if sse_msg is None:
                        break
                    
                    yield sse_msg
                
                except asyncio.TimeoutError:
                    # 超时检查是否完成
                    if self.graph_done and self.queue.empty():
                        break
                    continue
            
            # 等待图执行完成
            await graph_task
            
            # 🔥 推送元数据：任务完成
            await push_metadata(
                agent="Assistant",
                success=True,
                summary="任务完成"
            )
            
        except Exception as e:
            logger.error(f"❌ 图执行失败: {e}", exc_info=True)
            
            # 推送错误事件
            error_event = SSEEventBuilder.error(
                agent="Supervisor",
                content=f"执行失败: {str(e)}",
                error_type=type(e).__name__
            )
            yield format_sse_message(error_event)
        
        finally:
            # 清理队列
            reset_sse_queue()
    
    async def _execute_graph_with_mapping(
        self,
        graph,
        input_data: Optional[Dict],
        config: Dict
    ):
        """
        后台任务：执行图并映射事件
        
        将 LangGraph 事件和手动推送的事件都放入队列
        """
        try:
            # 🔥 创建事件流生成器
            async def event_stream():
                async for event in graph.astream_events(
                    input_data,
                    config=config,
                    version="v2"
                ):
                    yield event
            
            # 🔥 通过 mapper 转换为 SSE 事件并放入队列
            async for sse_msg in self.mapper.map_events(event_stream()):
                await self.queue.put(sse_msg)
            
        except Exception as e:
            logger.error(f"❌ 图执行失败: {e}", exc_info=True)
            
            # 推送错误事件到队列
            error_event = SSEEventBuilder.error(
                agent="Supervisor",
                content=f"执行失败: {str(e)}",
                error_type=type(e).__name__
            )
            await self.queue.put(format_sse_message(error_event))
        
        finally:
            self.graph_done = True
            # 🔥 推送 trace URL（流结束时，确保前端总能拿到）
            try:
                from app.core.langsmith_config import get_current_trace_info
                trace_info = get_current_trace_info()
                if trace_info:
                    await push_metadata(
                        agent="Supervisor",
                        langsmith_trace_url=trace_info.get("trace_url"),
                    )
            except Exception:
                pass
            await self.queue.put(None)  # 结束标记
    
    async def cleanup(self):
        """清理资源"""
        for task in self._tasks:
            if not task.done():
                task.cancel()
                try:
                    await task
                except asyncio.CancelledError:
                    pass
        
        reset_sse_queue()


# ==================== FastAPI 集成 ====================

async def create_sse_stream(
    graph,
    initial_state: Optional[Dict],
    context,
    config: Dict
) -> AsyncGenerator[str, None]:
    """
    创建 SSE 流（FastAPI 使用）
    
    Args:
        graph: LangGraph 图实例
        initial_state: 初始状态
        context: 上下文
        config: 配置
        
    Yields:
        SSE 消息字符串
    """
    service = SSEStreamService()
    
    try:
        # 启动图执行
        await service.start_graph_stream(graph, initial_state, context, config)
        
        # 流式返回事件
        async for sse_msg in service.stream():
            yield sse_msg
    
    finally:
        await service.cleanup()

