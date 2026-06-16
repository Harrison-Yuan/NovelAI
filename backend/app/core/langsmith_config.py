"""
LangSmith 配置和初始化
"""

import os
from typing import Optional


def init_langsmith() -> None:
    """
    初始化 LangSmith 追踪
    
    通过设置环境变量来启用 LangSmith 追踪。
    这些环境变量会被 LangChain/LangGraph 自动识别。
    """
    # 直接从环境变量获取 LangSmith 设置
    langchain_api_key = os.getenv('LANGCHAIN_API_KEY')
    langchain_tracing = os.getenv('LANGCHAIN_TRACING_V2', 'false')
    langchain_project = os.getenv('LANGCHAIN_PROJECT', 'ainovel-backend')
    langchain_endpoint = os.getenv('LANGCHAIN_ENDPOINT', 'https://api.smith.langchain.com')
    
    # 确保环境变量已设置（LangChain 会自动读取这些环境变量）
    if langchain_api_key:
        os.environ['LANGCHAIN_API_KEY'] = langchain_api_key
        os.environ['LANGCHAIN_TRACING_V2'] = str(langchain_tracing).lower()
        os.environ['LANGCHAIN_PROJECT'] = langchain_project
        os.environ['LANGCHAIN_ENDPOINT'] = langchain_endpoint
        
        print(f"✅ LangSmith 追踪已启用")
        print(f"   - 项目名称: {langchain_project}")
        print(f"   - 追踪状态: {langchain_tracing}")
    else:
        print("⚠️  LangSmith API Key 未配置，追踪功能未启用")


def get_current_trace_info() -> Optional[dict]:
    """
    获取当前 LangSmith trace 信息（run_id + trace_url）。
    
    用于 SSE 事件注入，让前端可以一键跳转到 LangSmith 查看完整追踪。
    仅在 LANGCHAIN_TRACING_V2=true 时有效。
    
    Returns:
        {"run_id": "...", "trace_url": "..."} 或 None
    """
    try:
        from langsmith.run_helpers import get_current_run_tree
        run_tree = get_current_run_tree()
        if run_tree:
            run_id = str(run_tree.id)
            trace_id = str(run_tree.trace_id) if hasattr(run_tree, 'trace_id') else run_id
            return {
                "run_id": run_id,
                "trace_url": f"https://smith.langchain.com/trace/{trace_id}",
            }
    except Exception:
        pass
    return None


def get_langsmith_config() -> dict:
    """
    获取当前 LangSmith 配置
    
    Returns:
        dict: LangSmith 配置信息
    """
    return {
        'enabled': os.environ.get('LANGCHAIN_TRACING_V2', 'false').lower() == 'true',
        'project': os.environ.get('LANGCHAIN_PROJECT', 'ainovel-backend'),
        'endpoint': os.environ.get('LANGCHAIN_ENDPOINT', 'https://api.smith.langchain.com'),
        'api_key_configured': bool(os.environ.get('LANGCHAIN_API_KEY'))
    }


def disable_langsmith() -> None:
    """
    临时禁用 LangSmith 追踪
    """
    os.environ['LANGCHAIN_TRACING_V2'] = 'false'
    print("⚠️  LangSmith 追踪已禁用")


def enable_langsmith() -> None:
    """
    启用 LangSmith 追踪
    """
    if os.environ.get('LANGCHAIN_API_KEY'):
        os.environ['LANGCHAIN_TRACING_V2'] = 'true'
        print("✅ LangSmith 追踪已启用")
    else:
        print("❌ 无法启用 LangSmith：API Key 未配置")
