"""
角色状态维护服务 — 滚动更新的角色档案

借鉴 AI_NovelGenerator 的 character_state.txt 机制：
- 每章写完后，用 LLM 将新章节的 entities/events/relations 融合到角色状态表
- 格式为人类可读的 Markdown 树形文本，直接注入 Agent 上下文
- 状态维度：物品、能力、身体状态、心理状态、关系网、关键事件

存储: {project_path}/.novelai/character_state.md
"""

from pathlib import Path
from typing import Optional, Dict, List
from app.core.logging_config import get_logger

logger = get_logger(__name__)

# ─── 更新 Prompt ───
_UPDATE_PROMPT = """你是小说角色档案管理员。请根据最新章节的角色数据，更新角色状态表。

## 当前角色状态表
{old_state}

## 最新章节 L1 提取数据

### 角色（Entities）
{entities}

### 事件（Events）
{events}

### 关系（Relations）
{relations}

## 更新要求
1. 保持现有角色状态表的结构不变：
   角色名：
   ├──物品: 持有物列表
   ├──能力: 技能与特殊能力
   ├──身体状态: 当前身体状况
   ├──心理状态: 情绪与心理变化
   ├──关系网: 与其他角色的关系及变化
   └──关键事件: 本章发生的对该角色有影响的事件

2. 新出场角色：如果 entities 中有新角色，请在末尾追加其状态条目
3. 淡出角色：如果某个角色已连续多章未出现（本章也未提及），可删除
4. 增量更新：在已有条目的基础上增删改，不重写全部内容
5. 语言简洁，每条 5-20 字

仅返回更新后的完整角色状态文本，不要任何解释或前言。"""


class CharacterStateService:
    """角色状态维护服务"""
    
    def __init__(self, project_path: Path):
        self.project_path = project_path
        self.state_file = project_path / ".novelai" / "character_state.md"
    
    # ═══════════════════════════════════════════════
    # 读取
    # ═══════════════════════════════════════════════
    
    def get_state(self) -> str:
        """读取当前角色状态"""
        if self.state_file.exists():
            content = self.state_file.read_text(encoding="utf-8").strip()
            if content:
                return content
        return ""
    
    # ═══════════════════════════════════════════════
    # 更新（递增合并）
    # ═══════════════════════════════════════════════
    
    async def update_after_chapter(self, l1_data: Dict, chapter_order: int) -> bool:
        """新章节 L1 提取后更新角色状态
        
        Args:
            l1_data: 原子单元格式的 L1 数据
            chapter_order: 章节序号
            
        Returns:
            是否更新成功
        """
        try:
            old_state = self.get_state()
            
            # 从 L1 数据提取新版角色/事件/关系
            entities_text = self._format_entities(l1_data)
            events_text = self._format_events(l1_data)
            relations_text = self._format_relations(l1_data)
            
            # 没有角色数据则跳过
            if not entities_text.strip() and not events_text.strip():
                logger.debug(f"第{chapter_order}章无角色数据，跳过状态更新")
                return False
            
            # 如果还没有旧状态表，直接用 L1 数据创建
            if not old_state:
                new_state = await self._build_initial_state(
                    entities_text, events_text, relations_text, chapter_order
                )
            else:
                # 增量更新
                new_state = await self._merge_state(
                    old_state, entities_text, events_text, relations_text
                )
            
            if new_state and new_state.strip():
                self.state_file.parent.mkdir(parents=True, exist_ok=True)
                self.state_file.write_text(new_state.strip(), encoding="utf-8")
                logger.info(f"✅ 角色状态已更新: 第{chapter_order}章 → {len(new_state)} 字符")
                return True
            
            return False
            
        except Exception as e:
            logger.warning(f"⚠️ 角色状态更新失败（不影响主流程）: {e}")
            return False
    
    # ═══════════════════════════════════════════════
    # 内部：格式化 + LLM 合并
    # ═══════════════════════════════════════════════
    
    def _format_entities(self, l1_data: Dict) -> str:
        """格式化 entities 列表"""
        entities = l1_data.get("entities", [])
        if not entities:
            # 兼容 graph_data
            graph = l1_data.get("graph_data", {})
            entities = graph.get("entities", [])
        
        if not entities:
            return ""
        
        lines = []
        for ent in entities:
            if isinstance(ent, dict):
                name = ent.get("name", "")
                ent_type = ent.get("type", "")
                desc = ent.get("description", "")
                label = f"{name}"
                if ent_type:
                    label += f" [{ent_type}]"
                lines.append(f"- {label}: {desc}")
        
        return "\n".join(lines) if lines else ""
    
    def _format_events(self, l1_data: Dict) -> str:
        """格式化 events 列表"""
        events = l1_data.get("events", [])
        if not events:
            tree = l1_data.get("tree_data", {})
            events = tree.get("events", [])
        
        if not events:
            return ""
        
        lines = []
        for evt in events:
            if isinstance(evt, dict):
                summary = evt.get("summary", "")
                participants = evt.get("participants", [])
                participants_str = ", ".join(participants) if participants else ""
                label = f"事件: {summary}"
                if participants_str:
                    label += f"（参与: {participants_str}）"
                lines.append(f"- {label}")
        
        return "\n".join(lines[:15])  # 最多 15 条事件
    
    def _format_relations(self, l1_data: Dict) -> str:
        """格式化 relations 列表"""
        relations = l1_data.get("relations", [])
        if not relations:
            graph = l1_data.get("graph_data", {})
            relations = graph.get("relations", [])
        
        if not relations:
            return ""
        
        lines = []
        for rel in relations:
            if isinstance(rel, dict):
                src = rel.get("source", "")
                tgt = rel.get("target", "")
                rtype = rel.get("type", "")
                lines.append(f"- {src} --[{rtype}]--> {tgt}")
        
        return "\n".join(lines[:10])  # 最多 10 条关系
    
    async def _merge_state(
        self,
        old_state: str,
        entities_text: str,
        events_text: str,
        relations_text: str,
    ) -> str:
        """调用 LLM 合并旧状态 + 新数据"""
        prompt = _UPDATE_PROMPT.format(
            old_state=old_state[:3000],
            entities=entities_text[:1500],
            events=events_text[:2000],
            relations=relations_text[:800],
        )
        
        return await self._call_llm(prompt)
    
    async def _build_initial_state(
        self,
        entities_text: str,
        events_text: str,
        relations_text: str,
        chapter_order: int,
    ) -> str:
        """从 L1 数据创建初始状态表"""
        prompt = f"""你是小说角色档案管理员。请根据以下 L1 提取数据，创建角色状态表。

## 第{chapter_order}章的数据

### 角色
{entities_text}

### 事件
{events_text}

### 关系
{relations_text}

## 格式要求
按以下树形结构创建每个角色的状态条目：

角色名：
├──物品: 列出持有的物品
├──能力: 列出技能与特殊能力
├──身体状态: 描述当前身体状况
├──心理状态: 描述情绪与心理
├──关系网: 列出与其他角色的关系
└──关键事件: 列出对该角色有影响的事件

语言简洁，每条 5-20 字。仅返回角色状态文本，不要解释。"""
        
        return await self._call_llm(prompt)
    
    async def _call_llm(self, prompt: str) -> str:
        """调用 LLM（用 Flash 模型，成本最低）"""
        try:
            from app.llm.factory import get_llm_provider
            from app.llm.base import Message as LLMMessage
            
            llm = get_llm_provider("deepseek-v4-flash")
            response = await llm.chat(
                messages=[LLMMessage(role="user", content=prompt)],
                temperature=0.3,
                max_tokens=2000,
            )
            from app.llm.response_cleaner import clean as clean_response
            raw = response.content.strip() if response.content else ""
            return clean_response(raw)
            
        except Exception as e:
            logger.error(f"角色状态 LLM 调用失败: {e}")
            return ""
