"""
文本切割工具

将长文本切割为多个片段，每个片段包含上下文重叠
"""
from typing import List, Dict


def split_into_chunks(text: str, num_chunks: int = 3, context_overlap: int = 200) -> List[Dict]:
    """
    将文本切割为指定数量的片段，每个片段包含上下文重叠
    
    Args:
        text: 原始文本
        num_chunks: 目标片段数量（默认3份）
        context_overlap: 上下文重叠字符数
    
    Returns:
        片段列表，每个片段包含：
        - chunk_id: 片段ID
        - content: 片段内容（包含上下文）
        - start_pos: 起始位置
        - end_pos: 结束位置
        - length: 片段长度
    """
    # 统一换行符
    normalized_text = text.replace('\r\n', '\n').replace('\r', '\n')
    
    # 计算每个片段的目标大小
    total_length = len(normalized_text)
    chunk_size = total_length // num_chunks
    
    # 按段落分割
    paragraphs = normalized_text.split('\n\n')
    
    chunks = []
    current_chunk = ""
    previous_context = ""
    chunk_id = 1
    current_start = 0
    
    for para in paragraphs:
        para_with_break = para + "\n\n"
        
        # 如果当前片段达到目标大小
        if len(current_chunk) >= chunk_size and current_chunk and chunk_id < num_chunks:
            # 保存当前片段（包含上下文）
            chunk_with_context = (previous_context + current_chunk).strip()
            chunks.append({
                "chunk_id": chunk_id,
                "content": chunk_with_context,
                "start_pos": current_start,
                "end_pos": current_start + len(current_chunk),
                "length": len(chunk_with_context)
            })
            
            # 提取上下文
            previous_context = current_chunk[-context_overlap:] if len(current_chunk) > context_overlap else current_chunk
            
            chunk_id += 1
            current_start += len(current_chunk)
            current_chunk = para_with_break
        else:
            current_chunk += para_with_break
    
    # 添加最后一个片段
    if current_chunk.strip():
        chunk_with_context = (previous_context + current_chunk).strip()
        chunks.append({
            "chunk_id": chunk_id,
            "content": chunk_with_context,
            "start_pos": current_start,
            "end_pos": current_start + len(current_chunk),
            "length": len(chunk_with_context)
        })
    
    return chunks
