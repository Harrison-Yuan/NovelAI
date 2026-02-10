#!/usr/bin/env python3
"""
SSE API 自动迁移脚本

自动将旧的 sse_helper API 替换为新的 sse API
"""

import re
from pathlib import Path
from typing import List, Tuple

# 旧 API 到新 API 的映射
API_MAPPINGS = [
    # 导入语句替换
    (
        r'from app\.langgraph_agent\.sse_helper import (.+)',
        r'from app.langgraph_agent.sse import \1'
    ),
    
    # push_status 调用（需要添加 agent 参数）
    (
        r'await push_status\("([^"]+)",\s*"([^"]+)"',
        r'await push_status("Supervisor", "\2", phase="\1"'
    ),
    (
        r'await push_status\(([^,]+),\s*([^)]+)\)',
        r'await push_status("Supervisor", \2, phase=\1)'
    ),
    
    # push_content -> push_stream
    (
        r'await push_content\(([^)]+)\)',
        r'await push_stream("Supervisor", \1)'
    ),
    
    # push_internal_thought -> push_thought
    (
        r'await push_internal_thought\("([^"]+)",\s*"([^"]+)",\s*([^)]+)\)',
        r'await push_thought("\1".title(), \3, step_name="\2")'
    ),
    
    # push_subagent_start (删除，由 astream_events 自动处理)
    (
        r'await push_subagent_start\([^)]+\)\n',
        r'# 已由 astream_events 自动处理\n'
    ),
    
    # push_subagent_end (删除，由 astream_events 自动处理)
    (
        r'await push_subagent_end\([^)]+\)\n',
        r'# 已由 astream_events 自动处理\n'
    ),
    
    # push_task_complete -> push_complete
    (
        r'await push_task_complete\(([^)]+)\)',
        r'await push_complete("Supervisor", \1)'
    ),
    
    # push_result_review_request -> push_interrupt
    (
        r'await push_result_review_request\([^)]+\)',
        r'await push_interrupt("Supervisor", "请审核执行结果", reason="需要用户确认")'
    ),
    
    # set_sse_queue (删除，不再需要)
    (
        r'from app\.langgraph_agent\.sse_helper import set_sse_queue\n',
        r'# set_sse_queue 已废弃，不再需要\n'
    ),
    (
        r'set_sse_queue\([^)]+\)\n',
        r'# set_sse_queue 已废弃\n'
    ),
    
    # sse_event (使用新的 format_sse_message)
    (
        r'from app\.langgraph_agent\.sse_helper import sse_event',
        r'from app.langgraph_agent.sse import format_sse_message, SSEEventBuilder'
    ),
]

def migrate_file(file_path: Path) -> Tuple[bool, List[str]]:
    """
    迁移单个文件
    
    Returns:
        (是否修改, 修改说明列表)
    """
    try:
        content = file_path.read_text(encoding='utf-8')
        original_content = content
        changes = []
        
        # 应用所有替换规则
        for pattern, replacement in API_MAPPINGS:
            matches = re.findall(pattern, content)
            if matches:
                content = re.sub(pattern, replacement, content)
                changes.append(f"替换 {len(matches)} 处: {pattern[:50]}...")
        
        # 如果有修改，写回文件
        if content != original_content:
            file_path.write_text(content, encoding='utf-8')
            return True, changes
        
        return False, []
    
    except Exception as e:
        print(f"❌ 处理文件失败 {file_path}: {e}")
        return False, []


def main():
    """主函数"""
    backend_dir = Path(__file__).parent.parent
    
    # 查找所有 Python 文件
    py_files = list(backend_dir.rglob("*.py"))
    
    print(f"🔍 找到 {len(py_files)} 个 Python 文件")
    print("🔄 开始迁移...\n")
    
    modified_count = 0
    skipped_count = 0
    
    for py_file in py_files:
        # 跳过新的 sse 模块
        if "langgraph_agent/sse/" in str(py_file):
            continue
        
        # 跳过 deprecated 目录（已废弃的代码）
        if "/deprecated/" in str(py_file):
            skipped_count += 1
            continue
        
        modified, changes = migrate_file(py_file)
        
        if modified:
            modified_count += 1
            print(f"✅ {py_file.relative_to(backend_dir)}")
            for change in changes:
                print(f"   - {change}")
            print()
    
    print(f"\n📊 迁移完成:")
    print(f"   - 修改文件: {modified_count}")
    print(f"   - 跳过文件: {skipped_count}")
    print(f"   - 总文件数: {len(py_files)}")
    
    print("\n⚠️  注意:")
    print("   1. 请手动检查修改的文件，确保逻辑正确")
    print("   2. 某些复杂的 API 调用可能需要手动调整")
    print("   3. 运行测试确保功能正常")


if __name__ == "__main__":
    main()

