"""
DeepSeek API服务层
处理DeepSeek API调用、会话管理、提示词管理等功能
优化版本：使用连接池和异步非阻塞机制
"""
import json
import asyncio
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timedelta
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import func, and_, desc
import httpx
import os

from app.core.http_client import get_http_manager
from app.core.logging_config import get_logger
from app.models import (
    PromptTemplate, DeepSeekSession, DeepSeekCall, 
    CallType, User
)
from app.schemas.deepseek import (
    DeepSeekCallRequest, DeepSeekCallResult, DeepSeekSessionResponse,
    PromptTemplateCreate, PromptTemplateUpdate, PromptTemplateResponse,
    DeepSeekStats, SessionCallHistory, DeepSeekCallHistory
)
from app.db.session import get_db
from app.services.background_tasks import task_manager

logger = get_logger(__name__)


# ═══════════════ DeepSeek 后台写任务（统一走 jobs 队列，不维护第二套异步机制） ═══════════════

def _queue_deepseek_call(call_data: Dict[str, Any]) -> None:
    """异步保存 DeepSeek 调用记录（jobs 队列，不阻塞流式响应）"""
    asyncio.create_task(task_manager.create_task(
        "save_deepseek_call",
        int(call_data.get("user_id") or 0),
        _save_deepseek_call,
        call_data,
    ))


def _queue_session_context(session_id: int, context_data: Dict[str, Any]) -> None:
    """异步更新 DeepSeek 会话上下文（jobs 队列，不阻塞流式响应）"""
    asyncio.create_task(task_manager.create_task(
        "update_session_context",
        0,
        _update_session_context,
        session_id,
        context_data,
    ))


async def _save_deepseek_call(task, call_data: Dict[str, Any]) -> None:
    """保存 DeepSeek 调用记录（DB 写）"""
    db = next(get_db())
    try:
        record = DeepSeekCall(**call_data)
        db.add(record)
        db.commit()
        logger.info(f"异步保存DeepSeek调用记录成功: session_id={call_data.get('session_id')}")
    except Exception as e:
        db.rollback()
        logger.error(f"异步保存DeepSeek调用记录失败: {e}")
    finally:
        db.close()


async def _update_session_context(task, session_id: int, context_data: Dict[str, Any]) -> None:
    """更新 DeepSeek 会话上下文（DB 写）"""
    db = next(get_db())
    try:
        session = db.query(DeepSeekSession).filter(
            DeepSeekSession.id == session_id
        ).first()
        if session:
            if context_data:
                session.context_data.update(context_data)
            session.updated_at = datetime.now()
            db.commit()
            logger.info(f"异步更新会话上下文成功: session_id={session_id}")
        else:
            logger.warning(f"会话不存在: session_id={session_id}")
    except Exception as e:
        db.rollback()
        logger.error(f"异步更新会话上下文失败: {e}")
    finally:
        db.close()



class DeepSeekAPIError(Exception):
    """DeepSeek API调用异常"""
    def __init__(self, message: str, error_code: Optional[str] = None):
        self.message = message
        self.error_code = error_code
        super().__init__(self.message)


class DeepSeekService:
    """DeepSeek API服务"""
    
    def __init__(self, db: Session):
        self.db = db
        
        # 从环境变量获取DeepSeek API配置
        # 支持多种环境变量名称格式
        self.api_key = (
            os.getenv("DEEPSEEK_API_KEY") or 
            os.getenv("VITE_DEEPSEEK_API_KEY") or 
            ""
        )
        self.api_base_url = (
            os.getenv("DEEPSEEK_API_BASE_URL") or 
            os.getenv("VITE_DEEPSEEK_API_URL") or 
            os.getenv("DEEPSEEK_API_URL") or
            "https://api.deepseek.com"
        )
        self.model_name = os.getenv("DEEPSEEK_MODEL_NAME", "deepseek-v4-flash")
        
        # 验证API配置
        if not self.api_key:
            logger.warning("DeepSeek API密钥未配置，请设置DEEPSEEK_API_KEY或VITE_DEEPSEEK_API_KEY环境变量")
        else:
            logger.info(f"DeepSeek API配置加载成功: base_url={self.api_base_url}, model={self.model_name}")
        
        # 价格配置（每1K tokens的价格，单位：美元）
        self.input_price_per_1k = float(os.getenv("DEEPSEEK_INPUT_PRICE_1K", "0.00014"))  # $0.14/1M tokens
        self.output_price_per_1k = float(os.getenv("DEEPSEEK_OUTPUT_PRICE_1K", "0.00028"))  # $0.28/1M tokens
    
    async def call_deepseek_api(
        self, 
        user_input: str, 
        system_prompt: str,
        max_tokens: int = 8192,  # DeepSeek-V3 最大限制
        temperature: float = 0.7,
        thinking: bool = True,
    ) -> Tuple[str, int, float, Dict[str, Any]]:
        """
        调用DeepSeek API (优化版本：使用连接池)
        
        Args:
            user_input: 用户输入
            system_prompt: 系统提示词
            max_tokens: 最大token数
            temperature: 温度参数
            thinking: 是否启用思考模式（V4 默认 enabled）。
                🔥 结构化 JSON 提取必须传 False（disabled）——官方文档明确：
                JSON 模式 + 思考模式会先输出大段 reasoning_content 占满输出预算，
                导致 content 为空/空白直到 token 上限，JSON 解析必然失败。
            
        Returns:
            Tuple[响应内容, 使用的token数, 成本, 缓存统计]
            缓存统计包含: cache_hit_tokens, cache_miss_tokens, hit_rate, saved_cost
            
        Raises:
            DeepSeekAPIError: API调用失败
        """
        if not self.api_key:
            raise DeepSeekAPIError("DeepSeek API密钥未配置")
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_input}
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": False,
            "response_format": {"type": "json_object"},  # 强制返回 JSON
            "thinking": {"type": "enabled" if thinking else "disabled"},
        }
        
        try:
            # 使用全局HTTP客户端管理器，自动重试和连接池
            http_manager = get_http_manager()
            response = await http_manager.post_json(
                f"{self.api_base_url}/v1/chat/completions",
                json_data=payload,
                headers=headers,
                max_retries=3,  # 重试3次
                retry_delay=1.0  # 重试间隔1秒
            )
            
            if response.status_code != 200:
                error_msg = f"DeepSeek API调用失败: {response.status_code} - {response.text}"
                logger.error(error_msg)
                raise DeepSeekAPIError(error_msg, str(response.status_code))
            
            result = response.json()
            
            # 解析响应
            content = result["choices"][0]["message"]["content"]
            usage = result.get("usage", {})
            prompt_tokens = usage.get("prompt_tokens", 0)
            completion_tokens = usage.get("completion_tokens", 0)
            total_tokens = usage.get("total_tokens", prompt_tokens + completion_tokens)
            
            # ========== DeepSeek Prompt Cache 监测 ==========
            # DeepSeek 返回的缓存字段
            cache_hit_tokens = usage.get("prompt_cache_hit_tokens", 0)
            cache_miss_tokens = usage.get("prompt_cache_miss_tokens", 0)
            
            # 初始化缓存统计
            cache_stats = {
                "cache_hit_tokens": cache_hit_tokens,
                "cache_miss_tokens": cache_miss_tokens,
                "hit_rate": 0.0,
                "saved_cost": 0.0
            }
            
            # 如果有缓存数据，记录详细信息
            if cache_hit_tokens > 0 or cache_miss_tokens > 0:
                total_prompt_tokens = cache_hit_tokens + cache_miss_tokens
                hit_rate = (cache_hit_tokens / total_prompt_tokens * 100) if total_prompt_tokens > 0 else 0
                
                # 计算成本节省
                # 缓存命中：0.1元/百万token，未命中：1元/百万token
                normal_cost = total_prompt_tokens * 1.0 / 1_000_000  # 正常价格
                actual_cache_cost = (cache_hit_tokens * 0.1 + cache_miss_tokens * 1.0) / 1_000_000  # 实际价格
                saved_cost = normal_cost - actual_cache_cost
                
                # 更新缓存统计
                cache_stats["hit_rate"] = round(hit_rate, 2)
                cache_stats["saved_cost"] = round(saved_cost, 6)
                
                logger.info(
                    f"📊 Prompt Cache 统计 | "
                    f"命中: {cache_hit_tokens} tokens ({hit_rate:.1f}%) | "
                    f"未命中: {cache_miss_tokens} tokens | "
                    f"节省: ¥{saved_cost:.4f} (${saved_cost/7:.6f})"
                )
            # ================================================
            
            # 计算成本
            cost = self._calculate_cost(prompt_tokens, completion_tokens)
            
            logger.info(f"DeepSeek API调用成功: tokens={total_tokens}, cost=${cost:.6f}")
            return content, total_tokens, cost, cache_stats
                
        except httpx.HTTPStatusError as e:
            error_msg = f"DeepSeek API HTTP错误: {e.response.status_code} - {e.response.text}"
            logger.error(error_msg)
            raise DeepSeekAPIError(error_msg, str(e.response.status_code))
        except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as e:
            error_msg = f"DeepSeek API网络错误: {str(e)}"
            logger.error(error_msg)
            raise DeepSeekAPIError(error_msg)
        except Exception as e:
            error_msg = f"DeepSeek API调用异常: {str(e)}"
            logger.error(error_msg)
            raise DeepSeekAPIError(error_msg)

    async def call_deepseek_api_stream(
        self, 
        user_input: str, 
        system_prompt: str,
        max_tokens: int = 8192,  # DeepSeek-V3 最大限制
        temperature: float = 0.7
    ):
        """
        调用DeepSeek API流式返回 (修复版本：使用全局HTTP客户端管理器，避免资源泄漏)
        
        Args:
            user_input: 用户输入
            system_prompt: 系统提示词
            max_tokens: 最大token数
            temperature: 温度参数
            
        Yields:
            str: 流式返回的内容片段
            
        Raises:
            DeepSeekAPIError: API调用失败
        """
        if not self.api_key:
            raise DeepSeekAPIError("DeepSeek API密钥未配置")
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_input}
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True
        }
        
        try:
            # 使用全局HTTP客户端管理器，避免资源泄漏
            http_manager = get_http_manager()
            client = await http_manager.get_client()
            
            accumulated_content = ""
            total_tokens = 0
            
            async with client.stream(
                'POST',
                f"{self.api_base_url}/v1/chat/completions",
                json=payload,
                headers=headers,
                timeout=httpx.Timeout(120.0)
            ) as response:
                
                if response.status_code != 200:
                    error_text = await response.aread()
                    error_msg = f"DeepSeek API流式调用失败: {response.status_code} - {error_text}"
                    logger.error(error_msg)
                    raise DeepSeekAPIError(error_msg, str(response.status_code))
                
                async for line in response.aiter_lines():
                    if line.startswith("data: "):
                        data = line[6:]
                        if data == "[DONE]":
                            break
                        
                        try:
                            chunk = json.loads(data)
                            if "choices" in chunk and len(chunk["choices"]) > 0:
                                choice = chunk["choices"][0]
                                delta = choice.get("delta", {})
                                content = delta.get("content", "")
                                
                                # 检查 finish_reason
                                finish_reason = choice.get("finish_reason")
                                if finish_reason:
                                    logger.warning(f"⚠️  流式输出结束: finish_reason={finish_reason}")
                                    if finish_reason == "length":
                                        logger.error(f"❌ 内容被截断！达到 max_tokens 限制: {max_tokens}")
                                
                                if content:
                                    accumulated_content += content
                                    yield content
                                    
                                # 检查是否有usage信息
                                if "usage" in chunk:
                                    usage = chunk["usage"]
                                    total_tokens = usage.get("total_tokens", 0)
                                    
                        except json.JSONDecodeError:
                            continue
                
                # 返回最终的统计信息
                cost = self._calculate_cost(total_tokens // 2, total_tokens // 2)  # 简化估算
                logger.info(f"DeepSeek 流式API调用成功: tokens={total_tokens}, cost=${cost:.6f}")
                yield {
                    "type": "complete",
                    "accumulated_content": accumulated_content,
                    "total_tokens": total_tokens,
                    "cost": cost
                }
                            
        except httpx.HTTPStatusError as e:
            error_msg = f"DeepSeek API流式HTTP错误: {e.response.status_code} - {e.response.text}"
            logger.error(error_msg)
            raise DeepSeekAPIError(error_msg, str(e.response.status_code))
        except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as e:
            error_msg = f"DeepSeek API流式网络错误: {str(e)}"
            logger.error(error_msg)
            raise DeepSeekAPIError(error_msg)
        except Exception as e:
            error_msg = f"DeepSeek API流式调用异常: {str(e)}"
            logger.error(error_msg)
            raise DeepSeekAPIError(error_msg)

    async def call_deepseek_api_stream_with_id(
        self, 
        user_input: str, 
        system_prompt: str,
        request_id: str,
        max_tokens: int = 8192,  # DeepSeek-V3 最大限制
        temperature: float = 0.7
    ):
        """
        调用DeepSeek API流式返回（带请求ID的版本，支持更好的取消控制）
        修复版本：使用全局HTTP客户端管理器，避免资源泄漏
        
        Args:
            user_input: 用户输入
            system_prompt: 系统提示词
            request_id: 请求唯一标识符
            max_tokens: 最大token数
            temperature: 温度参数
            
        Yields:
            str or dict: 流式返回的内容片段或完成信息
            
        Raises:
            DeepSeekAPIError: API调用失败
        """
        if not self.api_key:
            raise DeepSeekAPIError("DeepSeek API密钥未配置")
        
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json",
            "X-Request-ID": request_id,  # 传递请求ID到远程API
        }
        
        payload = {
            "model": self.model_name,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_input}
            ],
            "max_tokens": max_tokens,
            "temperature": temperature,
            "stream": True
        }
        
        logger.info(f"开始DeepSeek API流式调用 [{request_id}]: model={self.model_name}")
        
        try:
            # 使用全局HTTP客户端管理器，避免资源泄漏
            http_manager = get_http_manager()
            client = await http_manager.get_client()
            
            accumulated_content = ""
            total_tokens = 0
            
            async with client.stream(
                'POST',
                f"{self.api_base_url}/v1/chat/completions",
                json=payload,
                headers=headers,
                timeout=httpx.Timeout(120.0)
            ) as response:
                
                if response.status_code != 200:
                    error_text = await response.aread()
                    error_msg = f"DeepSeek API流式调用失败 [{request_id}]: {response.status_code} - {error_text}"
                    logger.error(error_msg)
                    raise DeepSeekAPIError(error_msg, str(response.status_code))
                
                async for line in response.aiter_lines():
                    # 检查是否被取消（通过抛出异常来中断）
                    task = asyncio.current_task()
                    if task and task.cancelled():
                        logger.info(f"检测到任务取消信号 [{request_id}]")
                        raise asyncio.CancelledError()
                    
                    if line.startswith("data: "):
                        data = line[6:]
                        if data == "[DONE]":
                            break
                        
                        try:
                            chunk = json.loads(data)
                            if "choices" in chunk and len(chunk["choices"]) > 0:
                                delta = chunk["choices"][0].get("delta", {})
                                content = delta.get("content", "")
                                
                                if content:
                                    accumulated_content += content
                                    yield content
                                    
                                # 检查是否有usage信息
                                if "usage" in chunk:
                                    usage = chunk["usage"]
                                    total_tokens = usage.get("total_tokens", 0)
                                    
                        except json.JSONDecodeError:
                            continue
                
                # 返回最终的统计信息
                cost = self._calculate_cost(total_tokens // 2, total_tokens // 2)  # 简化估算
                logger.info(f"DeepSeek 流式API调用成功 [{request_id}]: tokens={total_tokens}, cost=${cost:.6f}")
                yield {
                    "type": "complete",
                    "accumulated_content": accumulated_content,
                    "total_tokens": total_tokens,
                    "cost": cost,
                    "request_id": request_id
                }
                            
        except asyncio.CancelledError:
            logger.info(f"DeepSeek API流式调用被取消 [{request_id}]")
            raise  # 重新抛出以确保取消信号传播
        except httpx.HTTPStatusError as e:
            error_msg = f"DeepSeek API流式HTTP错误 [{request_id}]: {e.response.status_code} - {e.response.text}"
            logger.error(error_msg)
            raise DeepSeekAPIError(error_msg, str(e.response.status_code))
        except (httpx.ConnectError, httpx.TimeoutException, httpx.NetworkError) as e:
            error_msg = f"DeepSeek API流式网络错误 [{request_id}]: {str(e)}"
            logger.error(error_msg)
            raise DeepSeekAPIError(error_msg)
        except Exception as e:
            error_msg = f"DeepSeek API流式调用异常: {str(e)}"
            logger.error(error_msg)
            raise DeepSeekAPIError(error_msg)

    def _calculate_cost(self, prompt_tokens: int, completion_tokens: int) -> float:
        """计算API调用成本"""
        input_cost = (prompt_tokens / 1000) * self.input_price_per_1k
        output_cost = (completion_tokens / 1000) * self.output_price_per_1k
        return round(input_cost + output_cost, 6)
    
    def _parse_json_content(self, content: str) -> Optional[Dict[str, Any]]:
        """
        解析AI返回的JSON内容
        
        Args:
            content: AI返回的原始内容
            
        Returns:
            解析后的JSON数据，如果解析失败则返回None
        """
        if not content.strip():
            return None
            
        try:
            # 尝试直接解析JSON
            return json.loads(content.strip())
        except json.JSONDecodeError:
            pass
        
        try:
            # 尝试从Markdown代码块中提取JSON
            import re
            
            # 查找```json...```或```...```格式的代码块
            json_pattern = r'```(?:json)?\s*\n(.*?)\n```'
            match = re.search(json_pattern, content, re.DOTALL | re.IGNORECASE)
            
            if match:
                json_str = match.group(1).strip()
                return json.loads(json_str)
        except (json.JSONDecodeError, AttributeError):
            pass
        
        try:
            # 尝试查找JSON对象的开始和结束位置
            import re
            
            # 查找第一个{和最后一个}之间的内容
            start_idx = content.find('{')
            end_idx = content.rfind('}')
            
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                json_str = content[start_idx:end_idx + 1]
                return json.loads(json_str)
        except (json.JSONDecodeError, ValueError):
            pass
        
        # 如果所有方法都失败，记录警告并返回None
        logger.warning(f"无法解析JSON内容: {content[:200]}...")
        return None

    def _transform_response_format(
        self, 
        parsed_content: Dict[str, Any], 
        response_format: str = "full",
        custom_format_config: Optional[Dict[str, Any]] = None
    ) -> Dict[str, Any]:
        """
        根据指定格式转换响应内容
        
        Args:
            parsed_content: 原始解析的JSON内容
            response_format: 响应格式类型
            custom_format_config: 自定义格式配置
            
        Returns:
            转换后的JSON数据
        """
        if not parsed_content:
            return parsed_content
            
        try:
            if response_format == "detail_only":
                # 只返回 detail 部分
                if "details" in parsed_content:
                    return {"detail": parsed_content["details"]}
                elif "detail" in parsed_content:
                    return {"detail": parsed_content["detail"]}
                else:
                    # 如果没有 details 字段，将整个内容作为 detail
                    return {"detail": parsed_content}
            
            elif response_format == "custom" and custom_format_config:
                # 自定义格式转换
                result = {}
                
                # 支持字段映射
                if "field_mapping" in custom_format_config:
                    field_mapping = custom_format_config["field_mapping"]
                    for source_field, target_field in field_mapping.items():
                        if source_field in parsed_content:
                            result[target_field] = parsed_content[source_field]
                
                # 支持嵌套结构
                if "nested_structure" in custom_format_config:
                    nested_config = custom_format_config["nested_structure"]
                    for nested_key, fields in nested_config.items():
                        nested_data = {}
                        for field in fields:
                            if field in parsed_content:
                                nested_data[field] = parsed_content[field]
                        if nested_data:
                            result[nested_key] = nested_data
                
                # 支持过滤字段
                if "include_fields" in custom_format_config:
                    include_fields = custom_format_config["include_fields"]
                    for field in include_fields:
                        if field in parsed_content:
                            result[field] = parsed_content[field]
                
                # 支持排除字段
                if "exclude_fields" in custom_format_config:
                    exclude_fields = custom_format_config["exclude_fields"]
                    result = {k: v for k, v in parsed_content.items() if k not in exclude_fields}
                
                return result if result else parsed_content
            
            else:  # response_format == "full" 或其他
                # 返回完整内容
                return parsed_content
                
        except Exception as e:
            logger.warning(f"响应格式转换失败: {e}")
            return parsed_content
    
    def get_or_create_session(
        self, 
        user_id: int, 
        call_type: CallType,
        session_id: Optional[str] = None,
        session_name: Optional[str] = None
    ) -> DeepSeekSession:
        """
        获取或创建会话（修复并发问题版本）
        
        Args:
            user_id: 用户ID
            call_type: 调用类型
            session_id: 会话ID（可选）
            session_name: 会话名称（可选）
            
        Returns:
            DeepSeekSession: 会话对象
        """
        if session_id:
            # 尝试获取现有会话
            session = self.db.query(DeepSeekSession).filter(
                and_(
                    DeepSeekSession.id == session_id,
                    DeepSeekSession.user_id == user_id,
                    DeepSeekSession.is_active == True
                )
            ).first()
            
            if session:
                # 更新会话的最后活跃时间
                session.updated_at = datetime.now()
                try:
                    self.db.commit()  # 立即提交更新
                except Exception as e:
                    self.db.rollback()
                    logger.warning(f"更新会话时间失败: {e}")
                return session
        
        # 创建新会话 - 使用重试机制避免并发冲突
        max_retries = 3
        for attempt in range(max_retries):
            try:
                session = DeepSeekSession(
                    user_id=user_id,
                    call_type=call_type,
                    session_name=session_name or f"{call_type.value}会话_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
                    context_data={}
                )
                self.db.add(session)
                self.db.commit()  # 立即提交新会话，避免并发冲突
                
                logger.info(f"创建新会话: session_id={session.id}, user_id={user_id}, call_type={call_type}")
                return session
                
            except Exception as e:
                self.db.rollback()
                logger.warning(f"创建会话失败 (尝试 {attempt + 1}/{max_retries}): {e}")
                if attempt < max_retries - 1:
                    # 短暂等待后重试
                    import time
                    time.sleep(0.1 * (attempt + 1))  # 递增等待时间
                else:
                    # 最后一次尝试失败，重新抛出异常
                    raise DeepSeekAPIError(f"创建会话失败: {e}")
        
        # 这里不应该执行到，但为了类型检查
        raise DeepSeekAPIError("创建会话失败：未知错误")
    
    def get_prompt_template(self, call_type: CallType) -> Optional[PromptTemplate]:
        """获取指定类型的提示词模板"""
        return self.db.query(PromptTemplate).filter(
            and_(
                PromptTemplate.call_type == call_type,
                PromptTemplate.is_active == True
            )
        ).first()
    
    def build_final_prompt(
        self, 
        template: PromptTemplate, 
        user_input: str,
        context_data: Optional[Dict[str, Any]] = None
    ) -> str:
        """
        构建最终的用户提示词
        
        Args:
            template: 提示词模板
            user_input: 用户输入
            context_data: 上下文数据
            
        Returns:
            str: 最终的用户提示词
        """
        # 准备模板变量
        template_vars = {
            "user_input": user_input,
            **(context_data or {})
        }
        
        try:
            # 使用字符串格式化
            final_prompt = template.user_prompt_template.format(**template_vars)
            return final_prompt
        except KeyError as e:
            logger.warning(f"提示词模板变量缺失: {e}")
            # 如果模板变量缺失，返回简单格式
            return f"{template.user_prompt_template}\n\n用户输入：{user_input}"
    
    async def process_call(
        self, 
        user_id: int, 
        request: DeepSeekCallRequest
    ) -> DeepSeekCallResult:
        """
        处理DeepSeek API调用请求
        
        Args:
            user_id: 用户ID
            request: 调用请求
            
        Returns:
            DeepSeekCallResult: 调用结果
            
        Raises:
            DeepSeekAPIError: 调用失败
        """
        # 检查是否有自定义提示词模板
        custom_prompt_template = None
        system_prompt = None
        max_tokens = request.max_tokens
        temperature = request.temperature
        
        if request.context_data and "prompt_template" in request.context_data:
            # 使用前端传递的自定义提示词
            custom_prompt_template = request.context_data["prompt_template"]
            
            # 处理不同类型的提示词模板
            if isinstance(custom_prompt_template, dict):
                # 如果是字典格式，提取systemPrompt
                system_prompt = custom_prompt_template.get("systemPrompt", "")
                logger.info(f"使用自定义提示词模板: {str(custom_prompt_template)[:100]}...")
            else:
                # 如果是字符串格式
                system_prompt = str(custom_prompt_template)
                logger.info(f"使用自定义提示词模板: {system_prompt[:100]}...")
        else:
            # 使用数据库中的用户模板（优先）或默认模板
            template = self.get_user_prompt_template(user_id, request.call_type)
            if not template:
                raise DeepSeekAPIError(f"未找到{request.call_type.value}类型的提示词模板")
            
            system_prompt = template.system_prompt
            # 使用模板中的参数，如果模板中没有设置则使用请求中的参数
            max_tokens = template.max_tokens if template.max_tokens is not None else request.max_tokens
            temperature = template.temperature if template.temperature is not None else request.temperature
            
            # 使用模板构建最终提示词
            final_user_prompt = self.build_final_prompt(
                template, 
                request.user_input, 
                request.context_data
            )
            
            # 为了保持一致性，我们将构建的提示词赋给user_input
            request.user_input = final_user_prompt
        
        # 获取或创建会话
        session = self.get_or_create_session(
            user_id, 
            request.call_type,
            request.session_id,
            request.session_name
        )
        
        try:
            # 调用DeepSeek API
            content, tokens_used, cost, cache_stats = await self.call_deepseek_api(
                request.user_input,
                system_prompt,
                max_tokens,
                temperature
            )
            
            # 尝试解析JSON内容
            parsed_content = self._parse_json_content(content)
            
            # 根据请求的格式转换响应内容
            if parsed_content:
                parsed_content = self._transform_response_format(
                    parsed_content,
                    request.response_format or "full",
                    request.custom_format_config
                )
            
            # 保存调用记录
            call_record = DeepSeekCall(
                session_id=session.id,
                user_id=user_id,
                call_type=request.call_type,
                user_input=request.user_input,
                system_prompt=system_prompt,
                response=content,
                tokens_used=tokens_used,
                cost=cost,
                is_success=True
            )
            self.db.add(call_record)
            
            # 更新会话的上下文数据
            if request.context_data:
                session.context_data.update(request.context_data)
                session.updated_at = datetime.now()
            
            # 提交事务
            self.db.commit()
            
            logger.info(f"DeepSeek调用成功: user_id={user_id}, tokens={tokens_used}, cost=${cost:.6f}")
            if parsed_content:
                logger.info(f"JSON解析成功: {list(parsed_content.keys())}")
            
            return DeepSeekCallResult(
                session_id=session.id,
                call_id=call_record.id,
                content=content,
                parsed_content=parsed_content,
                tokens_used=tokens_used,
                cost=cost,
                success=True
            )
            
        except DeepSeekAPIError as e:
            # 保存失败记录
            call_record = DeepSeekCall(
                session_id=session.id,
                user_id=user_id,
                call_type=request.call_type,
                user_input=request.user_input,
                system_prompt=system_prompt,
                response="",
                tokens_used=0,
                cost=0.0,
                is_success=False,
                error_message=e.message
            )
            self.db.add(call_record)
            self.db.commit()
            
            logger.error(f"DeepSeek调用失败: user_id={user_id}, error={e.message}")
            raise e

    async def process_call_stream_with_id(
        self, 
        user_id: int, 
        request: DeepSeekCallRequest,
        request_id: str
    ):
        """
        流式处理DeepSeek API调用请求（修复并发问题版本）
        
        Args:
            user_id: 用户ID
            request: 调用请求
            request_id: 请求唯一标识符
            
        Yields:
            dict: 流式返回的数据片段
            
        Raises:
            DeepSeekAPIError: 调用失败
        """
        logger.info(f"开始流式处理: request_id={request_id}, user_id={user_id}, call_type={request.call_type}")
        
        # 检查是否有自定义提示词模板
        custom_prompt_template = None
        system_prompt = None
        max_tokens = request.max_tokens
        temperature = request.temperature
        
        if request.context_data and "prompt_template" in request.context_data:
            # 使用前端传递的自定义提示词
            custom_prompt_template = request.context_data["prompt_template"]
            
            # 处理不同类型的提示词模板
            if isinstance(custom_prompt_template, dict):
                # 如果是字典格式，提取systemPrompt
                system_prompt = custom_prompt_template.get("systemPrompt", "")
                logger.info(f"使用自定义提示词模板 [{request_id}]: {str(custom_prompt_template)[:100]}...")
            else:
                # 如果是字符串格式
                system_prompt = str(custom_prompt_template)
                logger.info(f"使用自定义提示词模板 [{request_id}]: {system_prompt[:100]}...")
        else:
            # 使用数据库中的用户模板（优先）或默认模板
            template = self.get_user_prompt_template(user_id, request.call_type)
            if not template:
                raise DeepSeekAPIError(f"未找到{request.call_type.value}类型的提示词模板")
            
            system_prompt = template.system_prompt
            # 使用模板中的参数，如果模板中没有设置则使用请求中的参数
            max_tokens = template.max_tokens if template.max_tokens is not None else request.max_tokens
            temperature = template.temperature if template.temperature is not None else request.temperature
            
            # 使用模板构建最终提示词
            final_user_prompt = self.build_final_prompt(
                template, 
                request.user_input, 
                request.context_data
            )
            
            # 为了保持一致性，我们将构建的提示词赋给user_input
            request.user_input = final_user_prompt
        
        # 获取或创建会话（已经包含了并发处理）
        session = self.get_or_create_session(
            user_id, 
            request.call_type,
            request.session_id,
            request.session_name
        )
        
        # 初始化变量，避免作用域问题
        accumulated_content = ""
        total_tokens = 0
        cost = 0.0
        
        try:
            # 流式调用DeepSeek API
            async for chunk in self.call_deepseek_api_stream_with_id(
                request.user_input,
                system_prompt,
                request_id,
                max_tokens,
                temperature
            ):
                if isinstance(chunk, dict) and chunk.get("type") == "complete":
                    # 完成信息
                    accumulated_content = chunk["accumulated_content"]
                    total_tokens = chunk["total_tokens"]
                    cost = chunk["cost"]
                    
                    # 异步保存调用记录 - 不阻塞流式响应
                    call_data = {
                        "session_id": session.id,
                        "user_id": user_id,
                        "call_type": request.call_type,
                        "user_input": request.user_input,
                        "system_prompt": system_prompt,
                        "response": accumulated_content,
                        "tokens_used": total_tokens,
                        "cost": cost,
                        "is_success": True
                    }
                    _queue_deepseek_call(call_data)

                    # 异步更新会话上下文
                    if request.context_data:
                        _queue_session_context(session.id, request.context_data)
                    
                    logger.info(f"DeepSeek流式调用成功 [{request_id}]: user_id={user_id}, tokens={total_tokens}, cost=${cost:.6f}")
                    
                    # 立即返回完成信息，不等待数据库操作
                    yield {
                        "type": "complete",
                        "session_id": session.id,
                        "call_id": None,  # 异步保存，暂时不返回call_id
                        "content": accumulated_content,
                        "tokens_used": total_tokens,
                        "cost": cost,
                        "success": True,
                        "request_id": request_id
                    }
                else:
                    # 内容片段
                    yield {
                        "type": "chunk",
                        "content": chunk,
                        "request_id": request_id
                    }
            
        except DeepSeekAPIError as e:
            logger.error(f"DeepSeek流式调用失败 [{request_id}]: user_id={user_id}, error={e.message}")
            
            # 异步保存失败记录
            call_data = {
                "session_id": session.id,
                "user_id": user_id,
                "call_type": request.call_type,
                "user_input": request.user_input,
                "system_prompt": system_prompt,
                "response": accumulated_content,
                "tokens_used": total_tokens,
                "cost": cost,
                "is_success": False,
                "error_message": e.message
            }
            _queue_deepseek_call(call_data)
            
            yield {
                "type": "error",
                "message": e.message,
                "success": False,
                "request_id": request_id
            }
        except asyncio.CancelledError:
            logger.info(f"DeepSeek流式调用被取消 [{request_id}]: user_id={user_id}")
            
            # 异步保存取消记录
            call_data = {
                "session_id": session.id,
                "user_id": user_id,
                "call_type": request.call_type,
                "user_input": request.user_input,
                "system_prompt": system_prompt,
                "response": accumulated_content,
                "tokens_used": total_tokens,
                "cost": cost,
                "is_success": False,
                "error_message": "请求被用户取消"
            }
            _queue_deepseek_call(call_data)
            
            yield {
                "type": "cancelled",
                "message": "请求被用户取消",
                "success": False,
                "request_id": request_id
            }
            raise  # 重新抛出以确保任务真正被取消
        except Exception as e:
            logger.error(f"DeepSeek流式调用异常 [{request_id}]: user_id={user_id}, error={str(e)}")
            
            # 保存异常记录
            try:
                call_record = DeepSeekCall(
                    session_id=session.id,
                    user_id=user_id,
                    call_type=request.call_type,
                    user_input=request.user_input,
                    system_prompt=system_prompt,
                    response=accumulated_content,
                    tokens_used=total_tokens,
                    cost=cost,
                    is_success=False,
                    error_message=f"未知错误: {str(e)}"
                )
                self.db.add(call_record)
                self.db.commit()
            except Exception as db_error:
                self.db.rollback()
                logger.error(f"保存异常记录失败 [{request_id}]: {db_error}")
            
            yield {
                "type": "error",
                "message": f"处理调用时发生异常: {str(e)}",
                "success": False,
                "request_id": request_id
            }

    async def process_call_stream(
        self, 
        user_id: int, 
        request: DeepSeekCallRequest
    ):
        """
        流式处理DeepSeek API调用请求（兼容性方法）
        
        Args:
            user_id: 用户ID
            request: 调用请求
            
        Yields:
            dict: 流式返回的数据片段
            
        Raises:
            DeepSeekAPIError: 调用失败
        """
        # 生成默认请求ID
        request_id = f"legacy_{user_id}_{int(asyncio.get_event_loop().time() * 1000)}"
        
        async for chunk in self.process_call_stream_with_id(user_id, request, request_id):
            yield chunk
    
    def get_user_sessions(
        self, 
        user_id: int, 
        call_type: Optional[CallType] = None,
        is_active: Optional[bool] = None,
        limit: int = 20,
        offset: int = 0
    ) -> List[DeepSeekSession]:
        """获取用户的会话列表"""
        query = self.db.query(DeepSeekSession).filter(
            DeepSeekSession.user_id == user_id
        )
        
        if call_type:
            query = query.filter(DeepSeekSession.call_type == call_type)
        
        if is_active is not None:
            query = query.filter(DeepSeekSession.is_active == is_active)
        
        return query.order_by(desc(DeepSeekSession.updated_at)).offset(offset).limit(limit).all()
    
    def get_session_history(self, user_id: int, session_id: str) -> Optional[SessionCallHistory]:
        """获取会话的调用历史"""
        session = self.db.query(DeepSeekSession).filter(
            and_(
                DeepSeekSession.id == session_id,
                DeepSeekSession.user_id == user_id
            )
        ).options(selectinload(DeepSeekSession.calls)).first()
        
        if not session:
            return None
        
        # 构建响应
        calls = [
            DeepSeekCallHistory(
                id=call.id,
                call_type=call.call_type,
                user_input=call.user_input,
                response=call.response,
                is_success=call.is_success,
                created_at=call.created_at,
                tokens_used=call.tokens_used,
                cost=call.cost
            )
            for call in session.calls
        ]
        
        total_tokens = sum(call.tokens_used or 0 for call in session.calls)
        total_cost = sum(call.cost or 0 for call in session.calls)
        
        session_response = DeepSeekSessionResponse(
            id=session.id,
            user_id=session.user_id,
            call_type=session.call_type,
            session_name=session.session_name,
            context_data=session.context_data,
            is_active=session.is_active,
            created_at=session.created_at,
            updated_at=session.updated_at,
            call_count=len(calls)
        )
        
        return SessionCallHistory(
            session=session_response,
            calls=calls,
            total_calls=len(calls),
            total_tokens=total_tokens,
            total_cost=total_cost
        )
    
    def get_user_stats(self, user_id: int, days: int = 30) -> DeepSeekStats:
        """获取用户的使用统计"""
        start_date = datetime.now() - timedelta(days=days)
        
        # 总调用统计
        total_calls = self.db.query(func.count(DeepSeekCall.id)).filter(
            and_(
                DeepSeekCall.user_id == user_id,
                DeepSeekCall.created_at >= start_date
            )
        ).scalar()
        
        # 成功调用统计
        successful_calls = self.db.query(func.count(DeepSeekCall.id)).filter(
            and_(
                DeepSeekCall.user_id == user_id,
                DeepSeekCall.created_at >= start_date,
                DeepSeekCall.is_success == True
            )
        ).scalar()
        
        # token和成本统计
        stats_result = self.db.query(
            func.sum(DeepSeekCall.tokens_used).label('total_tokens'),
            func.sum(DeepSeekCall.cost).label('total_cost')
        ).filter(
            and_(
                DeepSeekCall.user_id == user_id,
                DeepSeekCall.created_at >= start_date,
                DeepSeekCall.is_success == True
            )
        ).first()
        
        total_tokens = stats_result.total_tokens or 0
        total_cost = stats_result.total_cost or 0.0
        
        # 活跃会话数
        active_sessions = self.db.query(func.count(DeepSeekSession.id)).filter(
            and_(
                DeepSeekSession.user_id == user_id,
                DeepSeekSession.is_active == True
            )
        ).scalar()
        
        # 调用类型分布
        type_distribution = self.db.query(
            DeepSeekCall.call_type,
            func.count(DeepSeekCall.id).label('count')
        ).filter(
            and_(
                DeepSeekCall.user_id == user_id,
                DeepSeekCall.created_at >= start_date
            )
        ).group_by(DeepSeekCall.call_type).all()
        
        call_type_distribution = {item.call_type.value: item.count for item in type_distribution}
        
        return DeepSeekStats(
            total_calls=total_calls,
            successful_calls=successful_calls,
            total_tokens=total_tokens,
            total_cost=round(total_cost, 4),
            active_sessions=active_sessions,
            call_type_distribution=call_type_distribution
        )
    
    # ===================== 提示词模板管理 =====================
    
    def create_prompt_template(self, template_data: PromptTemplateCreate) -> PromptTemplate:
        """创建提示词模板"""
        # 检查是否已存在相同类型的模板
        existing = self.db.query(PromptTemplate).filter(
            PromptTemplate.call_type == template_data.call_type
        ).first()
        
        if existing:
            raise ValueError(f"类型为 {template_data.call_type} 的模板已存在")
        
        template = PromptTemplate(**template_data.model_dump())
        self.db.add(template)
        self.db.commit()
        self.db.refresh(template)
        
        logger.info(f"创建提示词模板: type={template.call_type}, name={template.name}")
        return template
    
    def update_prompt_template(
        self, 
        call_type: CallType, 
        template_data: PromptTemplateUpdate
    ) -> Optional[PromptTemplate]:
        """更新提示词模板"""
        template = self.db.query(PromptTemplate).filter(
            PromptTemplate.call_type == call_type
        ).first()
        
        if not template:
            return None
        
        # 更新字段
        update_data = template_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(template, field, value)
        
        self.db.commit()
        self.db.refresh(template)
        
        logger.info(f"更新提示词模板: type={template.call_type}, name={template.name}")
        return template
    
    def get_all_prompt_templates(self, is_active: Optional[bool] = None) -> List[PromptTemplate]:
        """获取所有提示词模板"""
        query = self.db.query(PromptTemplate)
        
        if is_active is not None:
            query = query.filter(PromptTemplate.is_active == is_active)
        
        return query.order_by(PromptTemplate.call_type).all()
    
    def delete_prompt_template(self, call_type: CallType) -> bool:
        """删除提示词模板"""
        template = self.db.query(PromptTemplate).filter(
            PromptTemplate.call_type == call_type
        ).first()
        
        if not template:
            return False
        
        self.db.delete(template)
        self.db.commit()
        
        logger.info(f"删除提示词模板: type={call_type}")
        return True
    
    # ===================== 用户级提示词模板管理 =====================
    
    def create_user_prompt_template(self, user_id: int, template_data: PromptTemplateCreate) -> PromptTemplate:
        """创建用户提示词模板"""
        # 检查用户是否已存在相同类型的模板
        existing = self.db.query(PromptTemplate).filter(
            and_(
                PromptTemplate.call_type == template_data.call_type,
                PromptTemplate.user_id == user_id
            )
        ).first()
        
        if existing:
            raise ValueError(f"用户已存在类型为 {template_data.call_type} 的模板")
        
        # 创建用户模板
        template_dict = template_data.model_dump()
        template_dict['user_id'] = user_id
        template = PromptTemplate(**template_dict)
        
        self.db.add(template)
        self.db.commit()
        self.db.refresh(template)
        
        logger.info(f"创建用户提示词模板: user_id={user_id}, type={template.call_type}, name={template.name}")
        return template
    
    def update_user_prompt_template(
        self, 
        user_id: int,
        call_type: CallType, 
        template_data: PromptTemplateUpdate
    ) -> Optional[PromptTemplate]:
        """更新用户提示词模板"""
        # 查找用户的模板
        template = self.db.query(PromptTemplate).filter(
            and_(
                PromptTemplate.call_type == call_type,
                PromptTemplate.user_id == user_id
            )
        ).first()
        
        if not template:
            # 如果用户没有自定义模板，基于系统默认模板创建一个
            system_template = self.db.query(PromptTemplate).filter(
                and_(
                    PromptTemplate.call_type == call_type,
                    PromptTemplate.user_id.is_(None)
                )
            ).first()
            
            if not system_template:
                return None
            
            # 基于系统模板创建用户模板
            template_dict = {
                'call_type': system_template.call_type,
                'name': system_template.name,
                'description': system_template.description,
                'system_prompt': system_template.system_prompt,
                'user_prompt_template': system_template.user_prompt_template,
                'max_tokens': system_template.max_tokens,
                'temperature': system_template.temperature,
                'is_active': system_template.is_active,
                'user_id': user_id
            }
            template = PromptTemplate(**template_dict)
            self.db.add(template)
        
        # 更新字段
        update_data = template_data.model_dump(exclude_unset=True)
        for field, value in update_data.items():
            setattr(template, field, value)
        
        self.db.commit()
        self.db.refresh(template)
        
        logger.info(f"更新用户提示词模板: user_id={user_id}, type={template.call_type}, name={template.name}")
        return template
    
    def get_user_prompt_templates(self, user_id: int, is_active: Optional[bool] = None) -> List[PromptTemplate]:
        """获取用户的提示词模板（优先用户自定义，回退到系统默认）"""
        # 获取所有可用的call_type
        all_call_types = [call_type for call_type in CallType]
        
        result_templates = []
        
        for call_type in all_call_types:
            # 优先查找用户自定义模板
            user_template = self.db.query(PromptTemplate).filter(
                and_(
                    PromptTemplate.call_type == call_type,
                    PromptTemplate.user_id == user_id
                )
            ).first()
            
            if user_template:
                # 如果有用户模板，检查是否符合活跃状态筛选
                if is_active is None or user_template.is_active == is_active:
                    result_templates.append(user_template)
            else:
                # 如果没有用户模板，查找系统默认模板
                system_template = self.db.query(PromptTemplate).filter(
                    and_(
                        PromptTemplate.call_type == call_type,
                        PromptTemplate.user_id.is_(None)
                    )
                ).first()
                
                if system_template and (is_active is None or system_template.is_active == is_active):
                    result_templates.append(system_template)
        
        return sorted(result_templates, key=lambda x: x.call_type.value)
    
    def get_user_prompt_template(self, user_id: int, call_type: CallType) -> Optional[PromptTemplate]:
        """获取用户的特定类型提示词模板（优先用户自定义，回退到系统默认）"""
        # 优先查找用户自定义模板
        user_template = self.db.query(PromptTemplate).filter(
            and_(
                PromptTemplate.call_type == call_type,
                PromptTemplate.user_id == user_id,
                PromptTemplate.is_active == True
            )
        ).first()
        
        if user_template:
            return user_template
        
        # 如果没有用户模板，查找系统默认模板
        system_template = self.db.query(PromptTemplate).filter(
            and_(
                PromptTemplate.call_type == call_type,
                PromptTemplate.user_id.is_(None),
                PromptTemplate.is_active == True
            )
        ).first()
        
        return system_template
    
    async def call_deepseek_async(
        self,
        messages: List[Dict[str, str]],
        temperature: float = 0.7,
        max_tokens: int = 8192,  # DeepSeek-V3 最大限制
        return_tokens: bool = False,  # 🔥 新增：是否返回tokens数
        thinking: bool = True,  # 🔥 思考模式开关（JSON 提取任务传 False）
    ) -> str:
        """
        简化的异步DeepSeek API调用方法
        
        Args:
            messages: 消息列表,格式: [{"role": "user", "content": "..."}]
            temperature: 温度参数
            max_tokens: 最大token数
            return_tokens: 是否返回tokens消耗（返回元组）
            thinking: 是否启用思考模式（V4 默认 enabled；JSON 提取传 False）
            
        Returns:
            str: API响应内容
            或 Tuple[str, int]: (响应内容, tokens消耗) 当 return_tokens=True
            
        Raises:
            DeepSeekAPIError: API调用失败
        """
        if not self.api_key:
            raise DeepSeekAPIError("DeepSeek API密钥未配置")
        
        # 从messages中提取system和user内容
        system_prompt = ""
        user_input = ""
        
        for msg in messages:
            if msg.get("role") == "system":
                system_prompt = msg.get("content", "")
            elif msg.get("role") == "user":
                user_input = msg.get("content", "")
        
        # 使用现有的call_deepseek_api方法
        content, tokens, cost, cache_stats = await self.call_deepseek_api(
            user_input=user_input,
            system_prompt=system_prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            thinking=thinking,
        )
        
        # 🔥 根据参数决定返回格式
        if return_tokens:
            return content, tokens
        return content


def get_deepseek_service(db: Session) -> DeepSeekService:
    """获取DeepSeek服务实例"""
    return DeepSeekService(db)
