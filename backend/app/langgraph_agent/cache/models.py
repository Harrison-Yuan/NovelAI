"""
Agent 中间状态持久化 - 数据模型

基于业界最佳实践：
- LangGraph Checkpointer 模式
- 分层 TTL 策略
- 版本化失效机制
"""

from datetime import datetime
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class StepMetadata(BaseModel):
    """步骤/节点元数据"""
    step_id: str = Field(..., description="步骤ID（如 'node_analyze_and_plan' 或 'planner_step_02'）")
    name: str = Field(..., description="步骤名称（人类可读）")
    file: str = Field(..., description="存储文件名")
    summary: str = Field("", description="步骤输出摘要（用于索引）")
    keywords: List[str] = Field(default_factory=list, description="关键词（用于语义匹配）")
    token_count: int = Field(0, description="估算的 token 数")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    expires_at: Optional[datetime] = Field(None, description="过期时间（None=永不过期）")
    ttl_seconds: int = Field(3600, description="TTL 秒数")
    invalidation_triggers: List[str] = Field(
        default_factory=list, 
        description="触发失效的条件列表（如 'user_input', 'world_bible_update'）"
    )
    version: str = Field("1.0.0", description="数据版本（用于迁移）")


class SessionManifest(BaseModel):
    """会话中间状态索引清单"""
    session_id: str = Field(..., description="会话ID")
    project_path: Optional[str] = Field(None, description="项目路径")
    work_id: Optional[str] = Field(None, description="作品ID")
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    last_updated: datetime = Field(default_factory=datetime.now, description="最后更新时间")
    current_step: Optional[str] = Field(None, description="当前步骤ID")
    status: str = Field("idle", description="会话状态：idle, planning, executing, completed, failed")
    task_type: Optional[str] = Field(None, description="任务类型：generation, query, editing, etc.")
    version: str = Field("1.0.0", description="Schema 版本")
    steps: List[StepMetadata] = Field(default_factory=list, description="步骤列表")
    
    def get_step(self, step_id: str) -> Optional[StepMetadata]:
        """获取指定步骤的元数据"""
        for step in self.steps:
            if step.step_id == step_id:
                return step
        return None
    
    def add_or_update_step(self, step: StepMetadata) -> None:
        """添加或更新步骤"""
        for i, existing in enumerate(self.steps):
            if existing.step_id == step.step_id:
                self.steps[i] = step
                self.last_updated = datetime.now()
                return
        self.steps.append(step)
        self.last_updated = datetime.now()
    
    def remove_step(self, step_id: str) -> bool:
        """移除步骤"""
        for i, step in enumerate(self.steps):
            if step.step_id == step_id:
                del self.steps[i]
                self.last_updated = datetime.now()
                return True
        return False


class StepOutput(BaseModel):
    """步骤输出数据（存储在独立 JSON 文件中）"""
    step_id: str = Field(..., description="步骤ID")
    name: str = Field(..., description="步骤名称")
    data: Dict[str, Any] = Field(default_factory=dict, description="步骤输出数据")
    metadata: Dict[str, Any] = Field(
        default_factory=dict, 
        description="额外元数据（如来源、依赖等）"
    )
    created_at: datetime = Field(default_factory=datetime.now, description="创建时间")
    version: str = Field("1.0.0", description="数据版本")


# TTL 预设（秒）
class TTLPresets:
    """TTL 预设值"""
    EPHEMERAL = 300          # 5 分钟（意图分析等临时数据）
    SHORT = 1800             # 30 分钟（快速变化的数据）
    MEDIUM = 3600            # 1 小时（上下文收集）
    LONG = 86400             # 24 小时（规划结果）
    EXTENDED = 604800        # 7 天（压缩摘要）
    PERMANENT = 0            # 永不过期（0 表示无 TTL）


# 节点/步骤 ID 常量
class StepIds:
    """步骤 ID 常量"""
    # LangGraph 节点
    NODE_UNDERSTAND_CONTEXT = "node_understand_context"
    NODE_ANALYZE_AND_PLAN = "node_analyze_and_plan"
    NODE_EXECUTE_TOOLS = "node_execute_tools"
    NODE_VALIDATE_AND_REVIEW = "node_validate_and_review"
    NODE_STREAM_OUTPUT = "node_stream_output"
    NODE_REFLECT_AND_IMPROVE = "node_reflect_and_improve"
    
    # Planner 步骤
    PLANNER_INTENT = "planner_step_01_intent"
    PLANNER_CONTEXT = "planner_step_02_context"
    PLANNER_CONFLICTS = "planner_step_03_conflicts"
    PLANNER_STRUCTURE = "planner_step_04_structure"
    PLANNER_TASKS = "planner_step_05_tasks"
    PLANNER_VALIDATION = "planner_step_06_validation"
