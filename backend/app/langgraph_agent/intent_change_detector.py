"""
Intent Change Detector - 检测用户意图变化

在任务执行过程中，如果用户输入了与当前任务无关的内容，
应该中断当前任务，响应新的输入。

核心思路：
1. 使用 Intent Router（LLM）识别新输入的意图
2. 与当前任务的意图对比
3. 使用 LLM 判断新输入是否与当前任务相关
"""

from typing import Dict, Any, Optional
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class IntentChangeDetector:
    """检测用户意图是否发生变化"""
    
    @staticmethod
    async def detect_intent_change(
        current_state: Dict[str, Any],
        new_user_input: str,
        novel_context: Dict[str, Any] = None
    ) -> Dict[str, Any]:
        """
        检测用户意图是否发生变化
        
        Args:
            current_state: 当前 Graph 状态
            new_user_input: 新的用户输入
            novel_context: 小说上下文
            
        Returns:
            {
                "intent_changed": bool,  # 意图是否变化
                "should_interrupt": bool,  # 是否应该中断
                "reason": str,  # 原因
                "new_intent": str,  # 新输入的意图
                "current_intent": str  # 当前任务的意图
            }
        """
        if not current_state or not current_state.values:
            return {
                "intent_changed": False,
                "should_interrupt": False,
                "reason": "无当前状态",
                "new_intent": None,
                "current_intent": None
            }
        
        core = current_state.values.get("core", {})
        runtime_state = current_state.values.get("runtime", {})
        mode = core.get("mode", "")
        original_input = core.get("user_input", "")
        current_intent = runtime_state.get("intent", "")
        
        logger.info(f"🔍 检测意图变化:")
        logger.info(f"   - 当前模式: {mode}")
        logger.info(f"   - 当前意图: {current_intent}")
        logger.info(f"   - 原始输入: {original_input[:50]}...")
        logger.info(f"   - 新输入: {new_user_input[:50]}...")
        
        # 1. 如果正在等待审核，不算意图变化（用户可能在回复审核）
        if mode in ["awaiting_approval", "awaiting_task_review"]:
            logger.info(f"   → 正在等待审核，不检测意图变化")
            return {
                "intent_changed": False,
                "should_interrupt": False,
                "reason": "等待审核中",
                "new_intent": None,
                "current_intent": current_intent
            }
        
        # 2. 如果正在执行任务，使用 LLM 判断
        if mode in ["executing", "planning", "analyzing"]:
            # 🔥 使用 Intent Router 识别新输入的意图
            from app.langgraph_agent.nodes.intent_router_node import classify_intent_with_llm
            
            new_intent = await classify_intent_with_llm(new_user_input, novel_context or {})
            logger.info(f"   - 新输入意图: {new_intent}")
            
            # 🔥 判断是否应该中断
            should_interrupt = await IntentChangeDetector._should_interrupt_task(
                current_intent=current_intent,
                new_intent=new_intent,
                original_input=original_input,
                new_user_input=new_user_input,
                novel_context=novel_context or {}
            )
            
            if should_interrupt:
                logger.info(f"   → 应该中断当前任务")
                return {
                    "intent_changed": True,
                    "should_interrupt": True,
                    "reason": f"用户意图从 {current_intent} 变为 {new_intent}",
                    "new_intent": new_intent,
                    "current_intent": current_intent
                }
        
        # 3. 默认：不中断
        return {
            "intent_changed": False,
            "should_interrupt": False,
            "reason": "意图未变化",
            "new_intent": None,
            "current_intent": current_intent
        }
    
    @staticmethod
    async def _should_interrupt_task(
        current_intent: str,
        new_intent: str,
        original_input: str,
        new_user_input: str,
        novel_context: Dict[str, Any]
    ) -> bool:
        """
        判断是否应该中断当前任务
        
        使用 LLM 判断新输入是否与当前任务相关
        
        Args:
            current_intent: 当前任务的意图
            new_intent: 新输入的意图
            original_input: 原始输入
            new_user_input: 新输入
            novel_context: 小说上下文
            
        Returns:
            True 如果应该中断
        """
        # 1. 如果意图类型完全不同，很可能需要中断
        if current_intent == "creation" and new_intent == "chat":
            # 创作任务 → 闲聊，很可能需要中断
            logger.info(f"   - 意图类型变化: creation → chat")
        elif current_intent == "creation" and new_intent == "query":
            # 创作任务 → 查询，可能是相关的（例如："查一下第200章"）
            # 需要进一步判断
            logger.info(f"   - 意图类型变化: creation → query (需要进一步判断)")
        
        # 2. 使用 LLM 判断新输入是否与当前任务相关
        from app.llm.factory import get_llm_provider
        from app.llm.base import Message
        from app.langgraph_agent.token_budget import get_supervisor_model
        
        llm = get_llm_provider(get_supervisor_model())  # Supervisor 层统一用 V4 Pro
        
        prompt = f"""你是 AI 助手。判断用户的新输入是否与当前正在执行的任务相关。

**当前任务**: {original_input}
**当前任务意图**: {current_intent}

**用户新输入**: {new_user_input}
**新输入意图**: {new_intent}

**判断标准**:
1. 如果新输入是对当前任务的补充、修改、询问 → 相关（不中断）
2. 如果新输入是完全不同的话题、问候、闲聊 → 不相关（中断）
3. 如果新输入是取消、停止命令 → 不相关（中断）

**示例**:
- 当前任务："重写201章"，新输入："要不要加点动作场面" → 相关（不中断）
- 当前任务："重写201章"，新输入："你好" → 不相关（中断）
- 当前任务："重写201章"，新输入："停止" → 不相关（中断）
- 当前任务："重写201章"，新输入："查一下第200章结尾" → 相关（不中断）

**输出格式**（只输出一个单词）:
相关 或 不相关

现在请判断，只输出一个词。"""

        try:
            messages = [Message(role="user", content=prompt)]
            response = await llm.chat(messages)
            
            # 提取响应
            if hasattr(response, 'content'):
                response_text = response.content.strip()
            else:
                response_text = str(response).strip()
            
            logger.info(f"   - LLM 判断: {response_text}")
            
            # 解析结果
            if "不相关" in response_text:
                return True  # 应该中断
            elif "相关" in response_text:
                return False  # 不中断
            else:
                # 解析失败，使用降级方案
                logger.warning(f"   - LLM 响应无法解析: {response_text}")
                return IntentChangeDetector._fallback_should_interrupt(
                    current_intent, new_intent, new_user_input
                )
        
        except Exception as e:
            logger.error(f"   - LLM 判断失败: {e}")
            # 降级到简单规则
            return IntentChangeDetector._fallback_should_interrupt(
                current_intent, new_intent, new_user_input
            )
    
    @staticmethod
    def _fallback_should_interrupt(
        current_intent: str,
        new_intent: str,
        new_user_input: str
    ) -> bool:
        """
        降级方案：使用简单规则判断是否应该中断
        
        Args:
            current_intent: 当前意图
            new_intent: 新意图
            new_user_input: 新输入
            
        Returns:
            True 如果应该中断
        """
        logger.info(f"   - 使用降级方案判断")
        
        # 1. 创作任务 → 闲聊，中断
        if current_intent == "creation" and new_intent == "chat":
            return True
        
        # 2. 检查取消命令
        cancel_keywords = ["停止", "取消", "不要", "算了", "停下", "暂停", "中断"]
        if any(k in new_user_input.lower() for k in cancel_keywords):
            return True
        
        # 3. 默认不中断
        return False


# 全局实例
_intent_change_detector = IntentChangeDetector()


def get_intent_change_detector() -> IntentChangeDetector:
    """获取全局意图变化检测器"""
    return _intent_change_detector

