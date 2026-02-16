"""上下文工程化引擎

分层上下文管理系统，提供智能的上下文加载和验证。
"""

from typing import List, Dict, Any, Optional
from pathlib import Path
from app.core.logging_config import get_logger

logger = get_logger(__name__)


class ContextEngine:
    """上下文工程化引擎
    
    职责：
    - 分层上下文管理（L0-L3）
    - 智能按需加载
    - 上下文验证
    """
    
    def __init__(self, memory_bank_dir: Optional[Path] = None):
        """初始化
        
        Args:
            memory_bank_dir: memory-bank 目录路径
        """
        if memory_bank_dir is None:
            # 默认路径：backend/memory-bank
            backend_root = Path(__file__).parent.parent.parent
            memory_bank_dir = backend_root / 'memory-bank'
        
        self.memory_bank_dir = memory_bank_dir
        self.cache: Dict[str, str] = {}  # 上下文缓存
        
        logger.info(f"📚 ContextEngine 初始化: {memory_bank_dir}")
    
    def load_context(
        self,
        task_type: Optional[str] = None,
        work_id: Optional[str] = None,
        session_id: Optional[str] = None,
        layers: Optional[List[str]] = None
    ) -> str:
        """智能加载上下文
        
        根据任务类型和上下文层次，智能选择需要加载的上下文。
        
        Args:
            task_type: 任务类型（如 'chapter_writing', 'character_query'）
            work_id: 作品ID
            session_id: 会话ID
            layers: 指定要加载的层次（默认加载所有）
                   可选值：['core', 'domain', 'project', 'session']
        
        Returns:
            组合后的上下文文本
        """
        context_parts = []
        
        # 默认加载所有层次
        if layers is None:
            layers = ['core', 'domain', 'project', 'session']
        
        # L0: 核心规则（总是加载）
        if 'core' in layers:
            core_context = self._load_core_rules()
            if core_context:
                context_parts.append("# 核心规则\n\n" + core_context)
        
        # L1: 领域知识（根据任务类型加载）
        if 'domain' in layers and task_type:
            domain_context = self._load_domain_knowledge(task_type)
            if domain_context:
                context_parts.append("# 领域知识\n\n" + domain_context)
        
        # L2: 项目特定（如果提供了 work_id）
        if 'project' in layers and work_id:
            project_context = self._load_project_context(work_id)
            if project_context:
                context_parts.append("# 项目上下文\n\n" + project_context)
        
        # L3: 会话上下文（如果提供了 session_id）
        if 'session' in layers and session_id:
            session_context = self._load_session_context(session_id)
            if session_context:
                context_parts.append("# 会话上下文\n\n" + session_context)
        
        full_context = "\n\n---\n\n".join(context_parts)
        
        logger.info(
            f"📊 上下文加载完成: "
            f"layers={layers}, "
            f"task_type={task_type}, "
            f"size={len(full_context)} bytes"
        )
        
        return full_context
    
    def _load_core_rules(self) -> str:
        """加载核心规则（L0）
        
        包含：
        - @agent-rules.md     - Agent行为规则
        - @data-sources.md    - 数据来源规范
        - @tool-contracts.md  - 工具契约
        - @task-planning.md   - 任务规划规则(含OODA)
        """
        core_docs = [
            '@agent-rules.md',
            '@data-sources.md',
            '@tool-contracts.md',
            '@task-planning.md',
        ]
        
        parts = []
        for doc_name in core_docs:
            content = self._load_document(f'core/{doc_name}')
            if content:
                parts.append(f"## {doc_name}\n\n{content}")
        
        return "\n\n".join(parts)
    
    def _load_domain_knowledge(self, task_type: str) -> str:
        """加载领域知识（L1）
        
        根据任务类型加载相应的领域知识：
        - chapter_writing → writing/
        - character_query → characters/
        - semantic_search → analysis/
        """
        # 任务类型到领域的映射
        task_to_domain = {
            'chapter_writing': 'writing',
            'content_generation': 'writing',
            'character_query': 'characters',
            'relationship_analysis': 'characters',
            'semantic_search': 'analysis',
            'graph_query': 'analysis'
        }
        
        domain = task_to_domain.get(task_type)
        if not domain:
            logger.debug(f"未知任务类型: {task_type}")
            return ""
        
        # 加载领域文档
        domain_dir = self.memory_bank_dir / 'domains' / domain
        if not domain_dir.exists():
            logger.debug(f"领域目录不存在: {domain_dir}")
            return ""
        
        parts = []
        for doc_path in domain_dir.glob('*.md'):
            content = self._load_file(doc_path)
            if content:
                parts.append(f"## {doc_path.name}\n\n{content}")
        
        return "\n\n".join(parts)
    
    def _load_project_context(self, work_id: str) -> str:
        """加载项目特定上下文（L2）
        
        从 World Bible 读取：
        - 文风特征
        - 主要人物
        - 活跃伏笔
        - 活跃冲突
        """
        try:
            # 使用 DynamicContextGenerator 从 World Bible 生成上下文
            from app.langgraph_agent.dynamic_context_generator import DynamicContextGenerator
            from app.services.project.project_context import project_context
            import asyncio
            
            # 获取项目路径
            project_path = project_context.get_project_path()
            
            # 使用 project_path 初始化（优先）
            generator = DynamicContextGenerator(project_path=str(project_path) if project_path else None, work_id=work_id)
            
            # 在同步函数中运行异步代码
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            
            context = loop.run_until_complete(generator.generate_full_context())
            
            logger.debug(f"项目上下文生成完成: project_path={project_path}, size={len(context)}")
            return context
        
        except Exception as e:
            logger.error(f"项目上下文生成失败: {e}")
            return ""
    
    def _load_session_context(self, session_id: str) -> str:
        """加载会话上下文（L3）
        
        🔥 使用 SlidingWindowManager 加载对话历史
        🔥 注入 ResultMaterializer 的文件索引（File Index + Selective Read）
        
        包含：
        - 压缩摘要（历史对话的精简版）
        - 最近 K 条消息
        - 工具调用结果（在消息中）
        - 📋 可用参考文件索引
        """
        if not session_id:
            return ""
        
        parts = []
        
        # 1. 加载对话历史
        try:
            from app.langgraph_agent.sliding_window import get_sliding_window_manager
            import asyncio
            
            manager = get_sliding_window_manager()
            
            # 在同步函数中运行异步方法
            try:
                loop = asyncio.get_event_loop()
            except RuntimeError:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
            
            context_messages = loop.run_until_complete(
                manager.get_context_messages(session_id)
            )
            
            if context_messages:
                msg_parts = []
                for msg in context_messages:
                    role = msg.get("role", "unknown")
                    content = msg.get("content", "")
                    
                    if role == "summary":
                        msg_parts.append(f"## 历史对话摘要\n{content}")
                    elif role == "user":
                        preview = content[:200] + "..." if len(content) > 200 else content
                        msg_parts.append(f"**用户**: {preview}")
                    elif role == "assistant":
                        preview = content[:300] + "..." if len(content) > 300 else content
                        msg_parts.append(f"**助手**: {preview}")
                
                parts.extend(msg_parts)
                
                logger.info(
                    f"📚 L3 会话上下文加载: session={session_id[:8]}..., "
                    f"消息数={len(context_messages)}"
                )
            else:
                logger.debug(f"会话无历史消息: {session_id}")
        
        except Exception as e:
            logger.warning(f"⚠️ 会话上下文加载失败: {e}")
        
        # 2. 🔥 注入结果文件索引（File Index + Selective Read）
        try:
            from app.langgraph_agent.result_materializer import ResultMaterializer
            
            materializer = ResultMaterializer()
            file_index = materializer.generate_context_index(session_id)
            
            if file_index:
                parts.append(file_index)
                logger.info(f"📋 结果文件索引已注入上下文: session={session_id[:8]}...")
        
        except Exception as e:
            logger.warning(f"⚠️ 结果文件索引注入失败: {e}")
        
        return "\n\n".join(parts)
    
    def _load_document(self, doc_path: str) -> str:
        """加载文档（支持缓存）
        
        Args:
            doc_path: 相对于 memory-bank 的路径
            
        Returns:
            文档内容
        """
        # 检查缓存
        if doc_path in self.cache:
            return self.cache[doc_path]
        
        # 加载文件
        full_path = self.memory_bank_dir / doc_path
        content = self._load_file(full_path)
        
        # 缓存
        if content:
            self.cache[doc_path] = content
        
        return content
    
    def _load_file(self, file_path: Path) -> str:
        """加载文件
        
        Args:
            file_path: 文件路径
            
        Returns:
            文件内容，失败返回空字符串
        """
        try:
            if not file_path.exists():
                logger.debug(f"文件不存在: {file_path}")
                return ""
            
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            logger.debug(f"✅ 加载文件: {file_path.name}")
            return content
        
        except Exception as e:
            logger.error(f"❌ 加载文件失败: {file_path}, {e}")
            return ""
    
    def clear_cache(self):
        """清空缓存"""
        self.cache.clear()
        logger.info("🗑️ 上下文缓存已清空")


class ContextValidator:
    """上下文验证器
    
    职责：
    - 验证上下文质量
    - 检查完整性
    - 评估相关性
    """
    
    @staticmethod
    def validate(context: str) -> Dict[str, Any]:
        """验证上下文质量
        
        Args:
            context: 上下文文本
            
        Returns:
            {
                'is_valid': bool,
                'completeness_score': float,  # 0-1
                'relevance_score': float,     # 0-1
                'size_bytes': int,
                'warnings': List[str]
            }
        """
        warnings = []
        
        # 检查大小
        size_bytes = len(context.encode('utf-8'))
        if size_bytes == 0:
            warnings.append("上下文为空")
        elif size_bytes > 100000:  # 100KB
            warnings.append(f"上下文过大: {size_bytes / 1024:.1f}KB")
        
        # 检查必需部分
        required_sections = ['核心规则', 'agent-rules', 'data-sources']
        completeness_score = 0.0
        for section in required_sections:
            if section.lower() in context.lower():
                completeness_score += 1.0 / len(required_sections)
        
        if completeness_score < 0.5:
            warnings.append("缺少必需的核心规则")
        
        # 相关性评分（简单实现）
        relevance_score = 1.0 if size_bytes > 0 else 0.0
        
        is_valid = len(warnings) == 0 and completeness_score >= 0.5
        
        return {
            'is_valid': is_valid,
            'completeness_score': completeness_score,
            'relevance_score': relevance_score,
            'size_bytes': size_bytes,
            'warnings': warnings
        }


# 全局实例
_context_engine = None

def get_context_engine() -> ContextEngine:
    """获取全局 ContextEngine 实例"""
    global _context_engine
    if _context_engine is None:
        _context_engine = ContextEngine()
    return _context_engine
