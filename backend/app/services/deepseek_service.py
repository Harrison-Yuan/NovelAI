"""
DeepSeek API服务层
处理DeepSeek API调用、会话管理、提示词管理等功能
"""
import json
import logging
import asyncio
from typing import Dict, List, Optional, Tuple, Any
from datetime import datetime, timedelta
from sqlalchemy.orm import Session, selectinload
from sqlalchemy import func, and_, desc
import httpx
import os

from app.models import (
    PromptTemplate, DeepSeekSession, DeepSeekCall, 
    CallType, User
)
from app.schemas.deepseek import (
    DeepSeekCallRequest, DeepSeekCallResult, DeepSeekSessionResponse,
    PromptTemplateCreate, PromptTemplateUpdate, PromptTemplateResponse,
    DeepSeekStats, SessionCallHistory, DeepSeekCallHistory
)

logger = logging.getLogger(__name__)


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
        self.model_name = os.getenv("DEEPSEEK_MODEL_NAME", "deepseek-chat")
        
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
        max_tokens: int = 2048,
        temperature: float = 0.7
    ) -> Tuple[str, int, float]:
        """
        调用DeepSeek API
        
        Args:
            user_input: 用户输入
            system_prompt: 系统提示词
            max_tokens: 最大token数
            temperature: 温度参数
            
        Returns:
            Tuple[响应内容, 使用的token数, 成本]
            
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
            "stream": False
        }
        
        try:
            async with httpx.AsyncClient(timeout=60.0) as client:
                response = await client.post(
                    f"{self.api_base_url}/v1/chat/completions",
                    headers=headers,
                    json=payload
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
                
                # 计算成本
                cost = self._calculate_cost(prompt_tokens, completion_tokens)
                
                return content, total_tokens, cost
                
        except httpx.RequestError as e:
            error_msg = f"DeepSeek API请求错误: {str(e)}"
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
        max_tokens: int = 2048,
        temperature: float = 0.7
    ):
        """
        调用DeepSeek API流式返回
        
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
            async with httpx.AsyncClient(timeout=120.0) as client:
                async with client.stream(
                    "POST",
                    f"{self.api_base_url}/v1/chat/completions",
                    headers=headers,
                    json=payload
                ) as response:
                    
                    if response.status_code != 200:
                        error_msg = f"DeepSeek API调用失败: {response.status_code} - {await response.aread()}"
                        logger.error(error_msg)
                        raise DeepSeekAPIError(error_msg, str(response.status_code))
                    
                    accumulated_content = ""
                    total_tokens = 0
                    
                    async for line in response.aiter_lines():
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
                    yield {
                        "type": "complete",
                        "accumulated_content": accumulated_content,
                        "total_tokens": total_tokens,
                        "cost": cost
                    }
                                
        except httpx.RequestError as e:
            error_msg = f"DeepSeek API请求错误: {str(e)}"
            logger.error(error_msg)
            raise DeepSeekAPIError(error_msg)
        except Exception as e:
            error_msg = f"DeepSeek API调用异常: {str(e)}"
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
        获取或创建会话
        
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
                return session
        
        # 创建新会话
        session = DeepSeekSession(
            user_id=user_id,
            call_type=call_type,
            session_name=session_name or f"{call_type.value}会话_{datetime.now().strftime('%Y%m%d_%H%M%S')}",
            context_data={}
        )
        self.db.add(session)
        self.db.flush()  # 获取ID，但不提交事务
        
        logger.info(f"创建新会话: session_id={session.id}, user_id={user_id}, call_type={call_type}")
        return session
    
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
        
        if request.context_data and "prompt_template" in request.context_data:
            # 使用前端传递的自定义提示词
            custom_prompt_template = request.context_data["prompt_template"]
            system_prompt = custom_prompt_template
            logger.info(f"使用自定义提示词模板: {custom_prompt_template[:100]}...")
        else:
            # 使用数据库中的默认模板
            template = self.get_prompt_template(request.call_type)
            if not template:
                raise DeepSeekAPIError(f"未找到{request.call_type.value}类型的提示词模板")
            
            system_prompt = template.system_prompt
            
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
            content, tokens_used, cost = await self.call_deepseek_api(
                request.user_input,
                system_prompt,
                request.max_tokens,
                request.temperature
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

    async def process_call_stream(
        self, 
        user_id: int, 
        request: DeepSeekCallRequest
    ):
        """
        流式处理DeepSeek API调用请求
        
        Args:
            user_id: 用户ID
            request: 调用请求
            
        Yields:
            dict: 流式返回的数据片段
            
        Raises:
            DeepSeekAPIError: 调用失败
        """
        # 检查是否有自定义提示词模板
        custom_prompt_template = None
        system_prompt = None
        
        if request.context_data and "prompt_template" in request.context_data:
            # 使用前端传递的自定义提示词
            custom_prompt_template = request.context_data["prompt_template"]
            system_prompt = custom_prompt_template
            logger.info(f"使用自定义提示词模板: {custom_prompt_template[:100]}...")
        else:
            # 使用数据库中的默认模板
            template = self.get_prompt_template(request.call_type)
            if not template:
                raise DeepSeekAPIError(f"未找到{request.call_type.value}类型的提示词模板")
            
            system_prompt = template.system_prompt
            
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
        
        accumulated_content = ""
        total_tokens = 0
        cost = 0.0
        
        try:
            # 流式调用DeepSeek API
            async for chunk in self.call_deepseek_api_stream(
                request.user_input,
                system_prompt,
                request.max_tokens,
                request.temperature
            ):
                if isinstance(chunk, dict) and chunk.get("type") == "complete":
                    # 完成信息
                    accumulated_content = chunk["accumulated_content"]
                    total_tokens = chunk["total_tokens"]
                    cost = chunk["cost"]
                    
                    # 保存调用记录
                    call_record = DeepSeekCall(
                        session_id=session.id,
                        user_id=user_id,
                        call_type=request.call_type,
                        user_input=request.user_input,
                        system_prompt=system_prompt,
                        response=accumulated_content,
                        tokens_used=total_tokens,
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
                    
                    logger.info(f"DeepSeek流式调用成功: user_id={user_id}, tokens={total_tokens}, cost=${cost:.6f}")
                    
                    yield {
                        "type": "complete",
                        "session_id": session.id,
                        "call_id": call_record.id,
                        "content": accumulated_content,
                        "tokens_used": total_tokens,
                        "cost": cost,
                        "success": True
                    }
                else:
                    # 内容片段
                    yield {
                        "type": "chunk",
                        "content": chunk
                    }
            
        except DeepSeekAPIError as e:
            # 保存失败记录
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
                error_message=e.message
            )
            self.db.add(call_record)
            self.db.commit()
            
            logger.error(f"DeepSeek流式调用失败: user_id={user_id}, error={e.message}")
            
            yield {
                "type": "error",
                "message": e.message,
                "success": False
            }
    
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


def get_deepseek_service(db: Session) -> DeepSeekService:
    """获取DeepSeek服务实例"""
    return DeepSeekService(db) 