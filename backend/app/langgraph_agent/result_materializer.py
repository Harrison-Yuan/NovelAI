"""
结果物化器 - Agent Result Materializer

基于 Cursor Dynamic Context Discovery + Anthropic Just-In-Time Data Loading：
- 大结果（>200字符）自动写入文件
- 上下文中仅注入轻量文件索引
- LLM 通过 read_tool_output 按需读取全文
- 前端以可点击链接卡片展示

存储路径: .novelai/agent/results/{session_id}/{result_id}.md
"""

import json
from dataclasses import dataclass, asdict
from typing import Any, Dict, List, Optional
from pathlib import Path
from datetime import datetime, timedelta
from uuid import uuid4

from app.core.logging_config import get_logger
from app.services.summary.storage_config import StorageConfig

logger = get_logger(__name__)

# ==================== 配置 ====================

INLINE_THRESHOLD = 200          # 字符数阈值，超过则物化为文件
PREVIEW_LENGTH = 80             # 预览文本长度
EXPIRY_DAYS = 3                 # 中间结果过期天数


# ==================== 数据结构 ====================

@dataclass
class ResultRef:
    """结果引用 - 轻量索引条目"""
    result_id: str              # 唯一ID
    title: str                  # 显示标题
    result_type: str            # query_result / chapter_draft / analysis / outline
    preview: str                # 预览文本
    word_count: int             # 字数
    created_at: str             # ISO 时间
    session_id: str             # 关联会话
    file_name: str              # 文件名（用于 read_tool_output）

    def to_dict(self) -> Dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: Dict) -> "ResultRef":
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


# ==================== 类型映射 ====================

RESULT_TYPE_LABELS = {
    "query_result": "查询结果",
    "chapter_draft": "章节草稿",
    "analysis": "分析报告",
    "outline": "大纲",
    "consistency_check": "一致性检查",
}


# ==================== 物化器 ====================

class ResultMaterializer:
    """结果物化器
    
    职责：
    - 判断结果是否需要物化（>200字符）
    - 写入 .md 文件
    - 维护索引 index.json
    - 生成 ResultRef 供 SSE 和上下文使用
    - 过期清理（3天）
    """

    def __init__(self, project_path: Optional[Path] = None):
        # 未显式传入时取「本次运行所属的作品」，而不是"界面上开着哪本书"
        if project_path is None:
            from app.langgraph_agent.run_context import current_project_path
            project_path = current_project_path()
        self.project_path = project_path

    def _get_results_dir(self, session_id: str) -> Path:
        """获取会话结果目录"""
        base_dir = StorageConfig.get_agent_results_dir(self.project_path)
        session_dir = base_dir / session_id
        session_dir.mkdir(parents=True, exist_ok=True)
        return session_dir

    def _get_index_path(self) -> Path:
        """获取全局索引路径"""
        base_dir = StorageConfig.get_agent_results_dir(self.project_path)
        return base_dir / "index.json"

    # ========== 核心方法 ==========

    def should_materialize(self, content: str) -> bool:
        """判断是否需要物化"""
        if isinstance(content, str):
            return len(content) > INLINE_THRESHOLD
        if isinstance(content, (dict, list)):
            return len(json.dumps(content, ensure_ascii=False)) > INLINE_THRESHOLD
        return False

    def materialize(
        self,
        content: Any,
        result_type: str,
        title: str,
        session_id: str,
    ) -> ResultRef:
        """物化结果为文件并返回引用
        
        Args:
            content: 结果内容（str/dict/list）
            result_type: 结果类型
            title: 显示标题
            session_id: 会话ID
            
        Returns:
            ResultRef 引用对象
        """
        result_id = uuid4().hex[:8]
        file_name = f"result_{result_id}.md"
        
        # 将内容转为 Markdown
        md_content = self._to_markdown(content, title, result_type)
        
        # 写入文件
        session_dir = self._get_results_dir(session_id)
        file_path = session_dir / file_name
        file_path.write_text(md_content, encoding="utf-8")
        
        # 生成预览
        preview = self._generate_preview(content)
        
        # 创建引用
        ref = ResultRef(
            result_id=result_id,
            title=title,
            result_type=result_type,
            preview=preview,
            word_count=len(md_content),
            created_at=datetime.now().isoformat(),
            session_id=session_id,
            file_name=file_name,
        )
        
        # 写入元信息
        meta_path = session_dir / f"result_{result_id}.meta.json"
        meta_path.write_text(
            json.dumps(ref.to_dict(), ensure_ascii=False, indent=2),
            encoding="utf-8"
        )
        
        # 更新全局索引
        self._update_index(ref)
        
        logger.info(f"📄 结果已物化: {title} ({len(md_content)} 字) → {file_path}")
        
        return ref

    def get_result(self, result_id: str, session_id: str) -> Optional[str]:
        """读取完整结果内容"""
        session_dir = self._get_results_dir(session_id)
        file_path = session_dir / f"result_{result_id}.md"
        
        if not file_path.exists():
            logger.warning(f"⚠️ 结果文件不存在: {file_path}")
            return None
        
        return file_path.read_text(encoding="utf-8")

    def get_result_meta(self, result_id: str, session_id: str) -> Optional[ResultRef]:
        """获取结果元信息"""
        session_dir = self._get_results_dir(session_id)
        meta_path = session_dir / f"result_{result_id}.meta.json"
        
        if not meta_path.exists():
            return None
        
        data = json.loads(meta_path.read_text(encoding="utf-8"))
        return ResultRef.from_dict(data)

    def list_results(self, session_id: str) -> List[ResultRef]:
        """列出会话所有结果"""
        session_dir = self._get_results_dir(session_id)
        results = []
        
        for meta_file in sorted(session_dir.glob("*.meta.json")):
            try:
                data = json.loads(meta_file.read_text(encoding="utf-8"))
                results.append(ResultRef.from_dict(data))
            except Exception as e:
                logger.warning(f"⚠️ 读取元信息失败: {meta_file}: {e}")
        
        return results

    # ========== 上下文索引 ==========

    def generate_context_index(self, session_id: str) -> str:
        """生成用于 LLM 上下文的文件索引表
        
        Returns:
            Markdown 格式的索引表，可直接注入 system prompt
        """
        results = self.list_results(session_id)
        
        if not results:
            return ""
        
        # 过滤已过期的
        results = [r for r in results if not self._is_expired(r)]
        
        if not results:
            return ""
        
        lines = [
            "## 📋 可用参考文件",
            "以下是本次会话中产出的中间结果文件，如需查看详情请使用 read_tool_output 工具读取对应文件。",
            "",
            "| # | 标题 | 类型 | 字数 | 文件名 |",
            "|---|---|---|---|---|",
        ]
        
        for i, ref in enumerate(results, 1):
            type_label = RESULT_TYPE_LABELS.get(ref.result_type, ref.result_type)
            lines.append(
                f"| {i} | {ref.title} | {type_label} | {ref.word_count:,} | `{ref.file_name}` |"
            )
        
        lines.append("")
        lines.append("> 💡 使用 `read_tool_output(\"result_xxx.md\")` 读取完整内容")
        
        return "\n".join(lines)

    # ========== 过期清理 ==========

    def cleanup_expired(self) -> int:
        """清理过期结果文件
        
        Returns:
            清理的文件数量
        """
        index = self._load_index()
        cleaned = 0
        remaining = []
        
        for entry in index.get("results", []):
            ref = ResultRef.from_dict(entry)
            if self._is_expired(ref):
                # 删除文件
                session_dir = self._get_results_dir(ref.session_id)
                for suffix in [".md", ".meta.json"]:
                    f = session_dir / f"result_{ref.result_id}{suffix}"
                    if f.exists():
                        f.unlink()
                cleaned += 1
            else:
                remaining.append(entry)
        
        # 更新索引
        if cleaned > 0:
            index["results"] = remaining
            self._save_index(index)
            logger.info(f"🧹 清理过期结果: {cleaned} 个文件")
        
        return cleaned

    # ========== 内部方法 ==========

    def _to_markdown(self, content: Any, title: str, result_type: str) -> str:
        """将内容转为 Markdown"""
        type_label = RESULT_TYPE_LABELS.get(result_type, result_type)
        
        lines = [
            f"# {title}",
            f"",
            f"*类型: {type_label} | 生成时间: {datetime.now().strftime('%Y-%m-%d %H:%M')}*",
            f"",
            "---",
            "",
        ]
        
        if isinstance(content, str):
            lines.append(content)
        elif isinstance(content, list):
            for i, item in enumerate(content, 1):
                if isinstance(item, dict):
                    name = item.get("name") or item.get("title") or f"项目 {i}"
                    lines.append(f"## {i}. {name}")
                    for k, v in item.items():
                        if k not in ("name", "title") and v:
                            v_str = str(v)
                            if len(v_str) > 500:
                                v_str = v_str[:500] + "..."
                            lines.append(f"- **{k}**: {v_str}")
                    lines.append("")
                else:
                    lines.append(f"{i}. {item}")
        elif isinstance(content, dict):
            for k, v in content.items():
                if isinstance(v, list):
                    lines.append(f"## {k}")
                    for item in v:
                        lines.append(f"- {item}")
                    lines.append("")
                elif isinstance(v, dict):
                    lines.append(f"## {k}")
                    for sub_k, sub_v in v.items():
                        lines.append(f"- **{sub_k}**: {sub_v}")
                    lines.append("")
                else:
                    lines.append(f"**{k}**: {v}")
            lines.append("")
        
        return "\n".join(lines)

    def _generate_preview(self, content: Any) -> str:
        """生成预览文本"""
        if isinstance(content, str):
            return content[:PREVIEW_LENGTH].replace("\n", " ") + ("..." if len(content) > PREVIEW_LENGTH else "")
        elif isinstance(content, list):
            count = len(content)
            names = []
            for item in content[:3]:
                if isinstance(item, dict):
                    name = item.get("name") or item.get("title") or str(item)[:20]
                    names.append(str(name))
                else:
                    names.append(str(item)[:20])
            preview = "、".join(names)
            if count > 3:
                preview += f"…共 {count} 项"
            return preview
        elif isinstance(content, dict):
            keys = list(content.keys())[:3]
            return "包含: " + "、".join(keys)
        return str(content)[:PREVIEW_LENGTH]

    def _is_expired(self, ref: ResultRef) -> bool:
        """判断结果是否过期"""
        try:
            created = datetime.fromisoformat(ref.created_at)
            return datetime.now() - created > timedelta(days=EXPIRY_DAYS)
        except Exception:
            return False

    def _load_index(self) -> Dict:
        """加载全局索引"""
        index_path = self._get_index_path()
        if index_path.exists():
            try:
                return json.loads(index_path.read_text(encoding="utf-8"))
            except Exception:
                pass
        return {"results": []}

    def _save_index(self, index: Dict):
        """保存全局索引"""
        index_path = self._get_index_path()
        index_path.write_text(
            json.dumps(index, ensure_ascii=False, indent=2),
            encoding="utf-8"
        )

    def _update_index(self, ref: ResultRef):
        """更新全局索引"""
        index = self._load_index()
        index["results"].append(ref.to_dict())
        self._save_index(index)
