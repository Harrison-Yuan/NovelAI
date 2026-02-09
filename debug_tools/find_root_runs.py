"""查找根运行"""
import os
import sys
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv
from langsmith import Client

# 加载环境变量
env_path = Path(__file__).parent.parent / "backend" / ".env"
if env_path.exists():
    load_dotenv(env_path)

# 初始化客户端
api_key = os.getenv("LANGCHAIN_API_KEY")
client = Client(api_key=api_key)
project_name = os.getenv("LANGCHAIN_PROJECT", "novelai-agent")

# 获取最近的运行
runs = list(client.list_runs(
    project_name=project_name,
    start_time=datetime.now() - timedelta(hours=24),
    limit=50
))

# 找到没有 parent_run_id 的根运行
root_runs = [r for r in runs if not r.parent_run_id]

print('🔍 找到的根运行:')
for i, run in enumerate(root_runs[:5], 1):
    status = "✅" if run.status == "success" else "❌" if run.error else "⏳"
    print(f'{i}. {status} {run.name}')
    print(f'   ID: {run.id}')
    print(f'   时间: {run.start_time}')
    if run.inputs:
        user_input = run.inputs.get('input', {}).get('messages', [{}])[-1].get('content', '')
        if user_input:
            print(f'   输入: {user_input[:50]}...')
    print()

# 输出最新的根运行ID
if root_runs:
    print(f'\n最新的根运行ID: {root_runs[0].id}')

