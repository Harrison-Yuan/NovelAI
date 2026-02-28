"""
SSE 推送服务 - 基于 astream_events 的统一推送层

整合 LangGraph 事件流和手动推送，提供统一的 SSE 接口。

架构：
1. 自动推送：基于 astream_events 自动映射事件
2. 手动推送：提供便捷函数供节点内部调用
3. 队列管理：统一管理所有 SSE 事件
"""

import asyncio
from typing import Optional, AsyncGenerator, Dict, Any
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


# ==================== 便捷推送函数 ====================

async def push_status(
    agent: AgentType,
    content: str,
    progress: Optional[int] = None,
    phase: Optional[str] = None,
    content_type: str = "text"
):
    """推送状态事件"""
    event = SSEEventBuilder.status(
        agent=agent,
        content=content,
        progress=progress,
        phase=phase,
        content_type=content_type
    )
    await push_sse_event(event)


async def push_status_json(
    agent: AgentType,
    data: Any,
    label: Optional[str] = None,
    phase: Optional[str] = None
):
    """推送 JSON 结构化数据状态事件

    专门用于推送工具返回的结构化数据，自动序列化为 JSON 并标记 content_type="json"
    以便前端识别并递进折叠展示。

    Args:
        agent: 发送方 Agent
        data: 数据（dict / list / any JSON-serializable）
        label: 可选标签，作为 content 内容的人可读前缀
        phase: 阶段标记
    """
    import json as _json
    try:
        json_str = _json.dumps(data, ensure_ascii=False)
    except Exception:
        json_str = str(data)

    content = f"{label}: {json_str}" if label else json_str
    event = SSEEventBuilder.status(
        agent=agent,
        content=content,
        phase=phase,
        content_type="json"
    )
    await push_sse_event(event)


async def push_thought(
    agent: AgentType,
    content: str,
    step_name: Optional[str] = None,
    is_streaming: bool = False,
    tool_name: Optional[str] = None
):
    """推送思考事件"""
    event = SSEEventBuilder.thought(
        agent=agent,
        content=content,
        step_name=step_name,
        is_streaming=is_streaming,
        tool_name=tool_name
    )
    await push_sse_event(event)


async def push_stream(
    agent: AgentType,
    content: str,
    chunk_id: Optional[str] = None,
    is_final: bool = False,
    word_count: Optional[int] = None
):
    """推送流式内容"""
    event = SSEEventBuilder.stream(
        agent=agent,
        content=content,
        chunk_id=chunk_id,
        is_final=is_final,
        word_count=word_count
    )
    await push_sse_event(event)


async def push_artifact(
    agent: AgentType,
    content: str,
    artifact_type: str,
    artifact_id: Optional[str] = None,
    format: str = "markdown"
):
    """推送产物事件"""
    event = SSEEventBuilder.artifact(
        agent=agent,
        content=content,
        artifact_type=artifact_type,
        artifact_id=artifact_id,
        format=format
    )
    await push_sse_event(event)


async def push_result_ref(
    agent: AgentType,
    content: str,
    result_ref: dict
):
    """推送结果文件链接事件
    
    Args:
        agent: 发送方 Agent
        content: 描述文本（如 "人物查询结果（12 个角色）"）
        result_ref: ResultRef 字典
    """
    event = SSEEventBuilder.artifact(
        agent=agent,
        content=content,
        artifact_type="result_ref",
        artifact_id=result_ref.get("result_id"),
        format="markdown",
        extra_metadata={"result_ref": result_ref}
    )
    await push_sse_event(event)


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


async def push_complete(
    agent: AgentType,
    content: str,
    success: bool = True,
    summary: Optional[str] = None,
    chapter_written: Optional[Dict[str, Any]] = None
):
    """推送完成事件"""
    event = SSEEventBuilder.complete(
        agent=agent,
        content=content,
        success=success,
        summary=summary,
        chapter_written=chapter_written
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
            
            # 🔥 推送完成事件
            complete_event = SSEEventBuilder.complete(
                agent="Supervisor",
                content="任务完成",
                success=True
            )
            yield format_sse_message(complete_event)
            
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

