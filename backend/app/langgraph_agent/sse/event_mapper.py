"""
SSE 事件映射器 - 将 LangGraph 底层事件映射为业务事件

基于 astream_events(version="v2") API，实现智能事件过滤和转换。

核心原则：
1. 只推送用户可理解的业务事件
2. 过滤掉底层技术细节（on_llm_start 等）
3. 区分 Supervisor 的路由决策和 Sub-agent 的内容生成
"""

from typing import Dict, Any, Optional, AsyncGenerator
from app.langgraph_agent.sse.schema import (
    SSEEvent, SSEEventBuilder, AgentType, format_sse_message
)
from app.core.logging_config import get_logger

logger = get_logger(__name__)


# ==================== 节点到 Agent 的映射 ====================

NODE_TO_AGENT: Dict[str, AgentType] = {
    "supervisor": "Supervisor",
    "intent_router": "Supervisor",
    "human_review": "Supervisor",
    "applier": "Supervisor",
    "output": "Supervisor",
    
    "sub_ghostwriter": "Ghostwriter",
    "sub_lore_keeper": "LoreKeeper",
    "sub_architect": "Architect",
    "sub_polisher": "Polisher",
}


# ==================== 工具名称映射 ====================

TOOL_DISPLAY_NAMES = {
    "query_entities": "查询实体信息",
    "query_relationships": "查询关系网络",
    "query_chapter_content": "查询章节内容",
    "get_chapter_id_by_order": "解析章节引用",
    "web_search": "网络搜索",
}


# ==================== 事件映射器 ====================

class SSEEventMapper:
    """
    SSE 事件映射器
    
    将 LangGraph 的 astream_events 转换为统一的 SSEEvent
    """
    
    def __init__(self):
        self.current_agent: Optional[AgentType] = None
        self.current_node: Optional[str] = None
        self.supervisor_buffer: str = ""  # 用于缓存 Supervisor 的 JSON 输出
        self.is_supervisor_routing: bool = False
    
    async def map_events(
        self,
        event_stream: AsyncGenerator[Dict[str, Any], None]
    ) -> AsyncGenerator[str, None]:
        """
        映射事件流
        
        Args:
            event_stream: LangGraph 的 astream_events 流
            
        Yields:
            格式化的 SSE 消息字符串
        """
        async for event in event_stream:
            event_type = event.get("event")
            name = event.get("name", "")
            data = event.get("data", {})
            
            # 根据事件类型分发
            if event_type == "on_chain_start":
                async for sse_msg in self._handle_chain_start(name, data):
                    yield sse_msg
            
            elif event_type == "on_chain_end":
                async for sse_msg in self._handle_chain_end(name, data):
                    yield sse_msg
            
            elif event_type == "on_chat_model_stream":
                async for sse_msg in self._handle_chat_model_stream(name, data):
                    yield sse_msg
            
            elif event_type == "on_tool_start":
                async for sse_msg in self._handle_tool_start(name, data):
                    yield sse_msg
            
            elif event_type == "on_tool_end":
                async for sse_msg in self._handle_tool_end(name, data):
                    yield sse_msg
    
    async def _handle_chain_start(
        self,
        name: str,
        data: Dict[str, Any]
    ) -> AsyncGenerator[str, None]:
        """处理 chain_start 事件"""
        
        # 检测核心节点启动
        if name in NODE_TO_AGENT:
            self.current_node = name
            self.current_agent = NODE_TO_AGENT[name]
            
            # 🚦 推送状态切换事件（使用 log 事件）
            if name == "supervisor":
                event = SSEEventBuilder.log(
                    content="正在调度任务...",
                    log_type="phase_change",
                    agent="Supervisor",
                    phase="dispatching"
                )
                yield format_sse_message(event)
                logger.info("🚦 [LOG] Supervisor 开始调度")
            
            elif name == "sub_ghostwriter":
                event = SSEEventBuilder.log(
                    content="正在创作内容...",
                    log_type="phase_change",
                    agent="Ghostwriter",
                    phase="writing"
                )
                yield format_sse_message(event)
                logger.info("🚦 [LOG] Ghostwriter 开始创作")
            
            elif name == "sub_lore_keeper":
                event = SSEEventBuilder.log(
                    content="正在查询知识库...",
                    log_type="phase_change",
                    agent="LoreKeeper",
                    phase="querying"
                )
                yield format_sse_message(event)
                logger.info("🚦 [LOG] LoreKeeper 开始查询")
            
            elif name == "sub_architect":
                event = SSEEventBuilder.log(
                    content="正在设计结构...",
                    log_type="phase_change",
                    agent="Architect",
                    phase="designing"
                )
                yield format_sse_message(event)
                logger.info("🚦 [LOG] Architect 开始设计")
            
            elif name == "sub_polisher":
                event = SSEEventBuilder.log(
                    content="正在润色文本...",
                    log_type="phase_change",
                    agent="Polisher",
                    phase="polishing"
                )
                yield format_sse_message(event)
                logger.info("🚦 [LOG] Polisher 开始润色")
        
        # 检测 Supervisor 内部的 LLM 调用（路由决策）
        elif "supervisor" in name.lower() and "chat_model" in name.lower():
            self.is_supervisor_routing = True
            self.supervisor_buffer = ""
            logger.debug("🔍 检测到 Supervisor 路由决策开始")
    
    async def _handle_chain_end(
        self,
        name: str,
        data: Dict[str, Any]
    ) -> AsyncGenerator[str, None]:
        """处理 chain_end 事件"""
        
        # Sub-agent 完成
        if name in NODE_TO_AGENT and name.startswith("sub_"):
            agent = NODE_TO_AGENT[name]
            
            # 🧠 推送思考完成事件（使用 log 事件）
            event = SSEEventBuilder.log(
                content=f"{agent} 执行完成",
                log_type="phase_change",
                agent=agent,
                phase="completed"
            )
            yield format_sse_message(event)
            logger.info(f"🧠 [LOG] {agent} 完成")
        
        # Architect 产出大纲
        if name == "sub_architect":
            output = data.get("output", {})
            if isinstance(output, dict):
                final_result = output.get("final_result", "")
                if final_result:
                    # 📄 推送产物事件（使用 content 事件）
                    event = SSEEventBuilder.content(
                        content=final_result,
                        agent="Architect",
                        is_streaming=False,
                        is_final=True,
                        content_type="markdown"
                    )
                    yield format_sse_message(event)
                    logger.info(f"📄 [CONTENT] Architect 产出大纲，{len(final_result)} 字符")
        
        # Supervisor 路由决策完成
        if self.is_supervisor_routing and "supervisor" in name.lower():
            self.is_supervisor_routing = False
            # 不推送 Supervisor 的 JSON 决策内容
            logger.debug("🔍 Supervisor 路由决策完成（已过滤）")
    
    async def _handle_chat_model_stream(
        self,
        name: str,
        data: Dict[str, Any]
    ) -> AsyncGenerator[str, None]:
        """处理 chat_model_stream 事件"""
        
        chunk = data.get("chunk", {})
        
        # 提取内容
        if hasattr(chunk, "content"):
            content = chunk.content
        elif isinstance(chunk, dict):
            content = chunk.get("content", "")
        else:
            content = str(chunk)
        
        if not content:
            return
        
        # 🔥 关键过滤：区分 Supervisor 的 JSON 和 Sub-agent 的内容
        if self.is_supervisor_routing:
            # Supervisor 的路由决策 JSON，不推送
            self.supervisor_buffer += content
            logger.debug(f"🔍 [FILTER] Supervisor JSON 片段: {content[:20]}...")
            return
        
        # 检测当前是否在 Sub-agent 内部
        if self.current_agent in ["Ghostwriter", "Polisher"]:
            # 🌊 推送正文流（使用 content 事件）
            event = SSEEventBuilder.content(
                content=content,
                agent=self.current_agent,
                is_streaming=True,
                is_final=False
            )
            yield format_sse_message(event)
            logger.debug(f"🌊 [CONTENT] {self.current_agent} 流式输出: {len(content)} 字符")
        
        elif self.current_agent in ["LoreKeeper", "Architect"]:
            # 🧠 推送思考过程（使用 log 事件）
            event = SSEEventBuilder.log(
                content=content,
                log_type="thought",
                agent=self.current_agent
            )
            yield format_sse_message(event)
            logger.debug(f"🧠 [LOG] {self.current_agent} 思考流: {len(content)} 字符")
    
    async def _handle_tool_start(
        self,
        name: str,
        data: Dict[str, Any]
    ) -> AsyncGenerator[str, None]:
        """处理 tool_start 事件"""
        
        if not self.current_agent:
            return
        
        # 获取工具名称
        tool_name = name.split(".")[-1] if "." in name else name
        display_name = TOOL_DISPLAY_NAMES.get(tool_name, tool_name)
        
        # 🧠 推送工具调用开始（使用 log 事件）
        event = SSEEventBuilder.log(
            content=f"正在调用工具：{display_name}",
            log_type="tool_call",
            agent=self.current_agent,
            tool_name=tool_name
        )
        yield format_sse_message(event)
        logger.info(f"🧠 [LOG] {self.current_agent} 调用工具: {display_name}")
    
    async def _handle_tool_end(
        self,
        name: str,
        data: Dict[str, Any]
    ) -> AsyncGenerator[str, None]:
        """处理 tool_end 事件"""
        
        if not self.current_agent:
            return
        
        tool_name = name.split(".")[-1] if "." in name else name
        display_name = TOOL_DISPLAY_NAMES.get(tool_name, tool_name)
        
        # 提取结果摘要
        output = data.get("output", {})
        summary = self._extract_tool_result_summary(output)
        
        # 🧠 推送工具调用结果（使用 log 事件）
        event = SSEEventBuilder.log(
            content=f"工具 {display_name} 完成：{summary}",
            log_type="tool_call",
            agent=self.current_agent,
            tool_name=tool_name
        )
        yield format_sse_message(event)
        logger.info(f"🧠 [LOG] {self.current_agent} 工具完成: {display_name} - {summary}")
    
    def _extract_tool_result_summary(self, output: Any) -> str:
        """提取工具结果摘要"""
        if isinstance(output, dict):
            if "entities" in output:
                count = len(output["entities"])
                return f"找到 {count} 个实体"
            elif "relationships" in output:
                count = len(output["relationships"])
                return f"找到 {count} 个关系"
            elif "content" in output:
                content = output["content"]
                return f"获取内容，{len(content)} 字符"
            else:
                return "执行成功"
        elif isinstance(output, list):
            return f"返回 {len(output)} 项结果"
        elif isinstance(output, str):
            return output[:50] + "..." if len(output) > 50 else output
        else:
            return "完成"


# ==================== 便捷函数 ====================

async def stream_sse_events(
    event_stream: AsyncGenerator[Dict[str, Any], None]
) -> AsyncGenerator[str, None]:
    """
    便捷函数：将 LangGraph 事件流转换为 SSE 消息流
    
    Args:
        event_stream: LangGraph 的 astream_events 流
        
    Yields:
        格式化的 SSE 消息字符串
    """
    mapper = SSEEventMapper()
    async for sse_msg in mapper.map_events(event_stream):
        yield sse_msg

