"""
Chunk工具函数

提供chunk_ids和chunk_map的辅助功能，用于动态构造chunk_hashes等信息
"""

from typing import List, Dict
import hashlib


def get_chunk_hashes(chunk_ids: List[int], chunk_map: List[Dict]) -> List[str]:
    """
    从chunk_map动态构造chunk_hashes
    
    Args:
        chunk_ids: 段落索引列表
        chunk_map: 段落映射表
        
    Returns:
        哈希列表
        
    Example:
        >>> chunk_map = [
        ...     {"index": 0, "hash": "850437d4", "preview": "...", "length": 234},
        ...     {"index": 1, "hash": "e9715150", "preview": "...", "length": 156}
        ... ]
        >>> get_chunk_hashes([0, 1], chunk_map)
        ['850437d4', 'e9715150']
    """
    hashes = []
    for chunk_id in chunk_ids:
        if chunk_id < len(chunk_map):
            hashes.append(chunk_map[chunk_id]["hash"])
        else:
            hashes.append("")  # 索引越界返回空字符串
    return hashes


def get_chunk_info(chunk_ids: List[int], chunk_map: List[Dict]) -> List[Dict]:
    """
    获取chunk的完整信息
    
    Args:
        chunk_ids: 段落索引列表
        chunk_map: 段落映射表
        
    Returns:
        chunk信息列表
        
    Example:
        >>> chunks = get_chunk_info([0, 1], chunk_map)
        >>> chunks[0]
        {'index': 0, 'hash': '850437d4', 'preview': '...', 'length': 234}
    """
    chunks = []
    for chunk_id in chunk_ids:
        if chunk_id < len(chunk_map):
            chunks.append(chunk_map[chunk_id])
    return chunks


def verify_chunks_unchanged(
    chunk_ids: List[int], 
    chunk_map: List[Dict], 
    chapter_text: str
) -> Dict:
    """
    验证chunk内容是否改变
    
    Args:
        chunk_ids: 段落索引列表
        chunk_map: 段落映射表
        chapter_text: 当前章节文本
        
    Returns:
        验证结果 {"changed": bool, "details": List}
        
    Example:
        >>> result = verify_chunks_unchanged([0, 1], chunk_map, chapter_text)
        >>> result['changed']
        False
    """
    from app.services.summary.unified_extraction_prompts import normalize_and_split
    
    # 分段
    paragraphs = normalize_and_split(chapter_text)
    
    changes = []
    for chunk_id in chunk_ids:
        if chunk_id >= len(chunk_map):
            changes.append({
                "chunk_id": chunk_id,
                "error": "chunk_id超出chunk_map范围"
            })
            continue
            
        if chunk_id >= len(paragraphs):
            changes.append({
                "chunk_id": chunk_id,
                "error": "chunk_id超出当前文本段落范围"
            })
            continue
        
        # 计算当前哈希
        current_hash = hashlib.md5(paragraphs[chunk_id].encode()).hexdigest()[:8]
        expected_hash = chunk_map[chunk_id]["hash"]
        
        if current_hash != expected_hash:
            changes.append({
                "chunk_id": chunk_id,
                "expected_hash": expected_hash,
                "current_hash": current_hash,
                "preview": paragraphs[chunk_id][:50]
            })
    
    return {
        "changed": len(changes) > 0,
        "details": changes
    }


def get_event_text(
    chunk_ids: List[int],
    chapter_text: str
) -> str:
    """
    获取事件对应的原文
    
    Args:
        chunk_ids: 段落索引列表
        chapter_text: 章节文本
        
    Returns:
        事件原文（段落用双换行连接）
        
    Example:
        >>> text = get_event_text([0, 1], chapter_text)
        >>> print(text)
        当天中午教官江年拖着罗峰...
        
        "爸，妈，我回来了。"...
    """
    from app.services.summary.unified_extraction_prompts import normalize_and_split
    
    paragraphs = normalize_and_split(chapter_text)
    
    event_paras = []
    for chunk_id in chunk_ids:
        if chunk_id < len(paragraphs):
            event_paras.append(paragraphs[chunk_id])
    
    return "\n\n".join(event_paras)


class EventLocator:
    """事件定位器 - 用于定位事件到原文"""
    
    def __init__(self, l1_data: Dict):
        """
        初始化定位器
        
        Args:
            l1_data: L1层数据（包含events和chunk_map）
        """
        self.l1_data = l1_data
        self.chunk_map = l1_data.get("chunk_map", [])
    
    def get_event_chunks(self, event: Dict) -> List[Dict]:
        """获取事件对应的chunk信息"""
        chunk_ids = event.get("chunk_ids", [])
        return get_chunk_info(chunk_ids, self.chunk_map)
    
    def get_event_hashes(self, event: Dict) -> List[str]:
        """获取事件对应的chunk哈希"""
        chunk_ids = event.get("chunk_ids", [])
        return get_chunk_hashes(chunk_ids, self.chunk_map)
    
    def get_event_text(self, event: Dict, chapter_text: str) -> str:
        """获取事件的原文"""
        chunk_ids = event.get("chunk_ids", [])
        return get_event_text(chunk_ids, chapter_text)
    
    def verify_event_unchanged(self, event: Dict, chapter_text: str) -> Dict:
        """验证事件内容是否改变"""
        chunk_ids = event.get("chunk_ids", [])
        return verify_chunks_unchanged(chunk_ids, self.chunk_map, chapter_text)
    
    def locate_event(self, event_id: str, chapter_text: str = None) -> Dict:
        """
        定位事件到原文
        
        Args:
            event_id: 事件ID
            chapter_text: 章节文本（可选，如果需要获取原文）
            
        Returns:
            定位结果
        """
        # 查找事件
        event = None
        for e in self.l1_data.get("events", []):
            if e.get("id") == event_id:
                event = e
                break
        
        if not event:
            return {"error": f"事件 {event_id} 不存在"}
        
        # 获取chunk信息
        chunks = self.get_event_chunks(event)
        
        result = {
            "event_id": event_id,
            "event_summary": event.get("summary", ""),
            "chunk_ids": event.get("chunk_ids", []),
            "chunks": chunks
        }
        
        # 如果提供了章节文本，获取原文
        if chapter_text:
            result["text"] = self.get_event_text(event, chapter_text)
            result["verification"] = self.verify_event_unchanged(event, chapter_text)
        
        return result
