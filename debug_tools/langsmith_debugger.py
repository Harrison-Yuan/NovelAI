"""
LangSmith 调试工具
用于快速排查 Agent 执行问题
"""

import os
from datetime import datetime, timedelta
from pathlib import Path
from dotenv import load_dotenv
from langsmith import Client

# 加载环境变量
env_path = Path(__file__).parent.parent / "backend" / ".env"
if env_path.exists():
    load_dotenv(env_path)

class LangSmithDebugger:
    def __init__(self):
        # 从环境变量读取 API Key
        api_key = os.getenv("LANGCHAIN_API_KEY")
        if not api_key:
            raise ValueError("❌ 未配置 LANGCHAIN_API_KEY，请在 backend/.env 文件中设置")
        
        self.client = Client(api_key=api_key)
        self.project_name = os.getenv("LANGCHAIN_PROJECT", "novelai-agent")
    
    def get_latest_runs(self, limit: int = 5, hours: int = 1):
        """获取最近的运行记录"""
        print(f"\n🔍 获取最近 {hours} 小时内的 {limit} 条运行记录...\n")
        
        # 计算时间范围
        end_time = datetime.now()
        start_time = end_time - timedelta(hours=hours)
        
        # 获取运行记录
        runs = list(self.client.list_runs(
            project_name=self.project_name,
            start_time=start_time,
            limit=limit
        ))
        
        if not runs:
            print("❌ 没有找到运行记录")
            return []
        
        print(f"✅ 找到 {len(runs)} 条记录:\n")
        for i, run in enumerate(runs, 1):
            status = "✅" if run.status == "success" else "❌" if run.error else "⏳"
            print(f"{i}. {status} {run.name}")
            print(f"   ID: {run.id}")
            print(f"   时间: {run.start_time}")
            if run.error:
                print(f"   错误: {run.error}")
            print()
        
        return runs
    
    def analyze_run(self, run_id: str):
        """分析特定运行记录"""
        print(f"\n🔍 分析运行记录: {run_id}\n")
        
        try:
            # 获取运行详情
            run = self.client.read_run(run_id)
            
            print("=" * 80)
            print(f"运行名称: {run.name}")
            print(f"状态: {run.status}")
            print(f"开始时间: {run.start_time}")
            print(f"结束时间: {run.end_time}")
            print("=" * 80)
            
            # 输入
            if run.inputs:
                print("\n📥 输入:")
                for key, value in run.inputs.items():
                    if isinstance(value, str) and len(value) > 200:
                        print(f"  {key}: {value[:200]}...")
                    else:
                        print(f"  {key}: {value}")
            
            # 输出
            if run.outputs:
                print("\n📤 输出:")
                for key, value in run.outputs.items():
                    if isinstance(value, str) and len(value) > 200:
                        print(f"  {key}: {value[:200]}...")
                    else:
                        print(f"  {key}: {value}")
            
            # 错误
            if run.error:
                print("\n❌ 错误:")
                print(f"  {run.error}")
            
            # 获取子运行 (使用 parent_run 参数避免 filter 转义问题)
            try:
                child_runs = list(self.client.list_runs(
                    project_name=self.project_name,
                    parent_run=run_id
                ))
            except Exception as e:
                print(f"⚠️ 无法获取子运行: {e}")
                child_runs = []
            
            if child_runs:
                print(f"\n📊 子运行 ({len(child_runs)} 个):")
                for i, child in enumerate(child_runs, 1):
                    status = "✅" if child.status == "success" else "❌" if child.error else "⏳"
                    print(f"\n  {i}. {status} {child.name}")
                    print(f"     ID: {child.id}")
                    
                    if child.inputs:
                        print(f"     输入: {str(child.inputs)[:100]}...")
                    
                    if child.outputs:
                        print(f"     输出: {str(child.outputs)[:100]}...")
                    
                    if child.error:
                        print(f"     错误: {child.error}")
            
            print("\n" + "=" * 80)
            
            return run
            
        except Exception as e:
            print(f"❌ 分析失败: {e}")
            import traceback
            traceback.print_exc()
            return None
    
    def find_issue(self, run_id: str):
        """智能分析问题"""
        print(f"\n🤖 智能分析运行记录: {run_id}\n")
        
        run = self.client.read_run(run_id)
        issues = []
        
        # 检查错误
        if run.error:
            issues.append(f"❌ 发现错误: {run.error}")
        
        # 检查执行时间
        if run.end_time and run.start_time:
            duration = (run.end_time - run.start_time).total_seconds()
            if duration > 60:
                issues.append(f"⏱️ 执行时间过长: {duration:.1f}秒")
        
        # 检查子运行 (使用 parent_run 参数避免 filter 转义问题)
        try:
            child_runs = list(self.client.list_runs(
                project_name=self.project_name,
                parent_run=run_id
            ))
        except Exception as e:
            print(f"⚠️ 无法获取子运行: {e}")
            child_runs = []
        
        # 检查重复调用
        node_calls = {}
        for child in child_runs:
            node_name = child.name
            if node_name not in node_calls:
                node_calls[node_name] = 0
            node_calls[node_name] += 1
        
        for node_name, count in node_calls.items():
            if count > 3:
                issues.append(f"🔄 节点重复调用: {node_name} 被调用了 {count} 次")
        
        # 检查是否有失败的子运行
        failed_children = [c for c in child_runs if c.error]
        if failed_children:
            issues.append(f"❌ 有 {len(failed_children)} 个子运行失败")
            for child in failed_children[:3]:  # 只显示前3个
                issues.append(f"   - {child.name}: {child.error}")
        
        # 输出结果
        if issues:
            print("🚨 发现以下问题:\n")
            for issue in issues:
                print(f"  {issue}")
        else:
            print("✅ 未发现明显问题")
        
        print()
        return issues


def main():
    """命令行入口"""
    import sys
    
    debugger = LangSmithDebugger()
    
    if len(sys.argv) < 2:
        print("用法:")
        print("  python langsmith_debugger.py list [limit] [hours]  - 列出最近的运行")
        print("  python langsmith_debugger.py analyze <run_id>      - 分析特定运行")
        print("  python langsmith_debugger.py find <run_id>         - 智能查找问题")
        return
    
    command = sys.argv[1]
    
    if command == "list":
        limit = int(sys.argv[2]) if len(sys.argv) > 2 else 5
        hours = int(sys.argv[3]) if len(sys.argv) > 3 else 1
        debugger.get_latest_runs(limit=limit, hours=hours)
    
    elif command == "analyze":
        if len(sys.argv) < 3:
            print("❌ 请提供 run_id")
            return
        run_id = sys.argv[2]
        debugger.analyze_run(run_id)
    
    elif command == "find":
        if len(sys.argv) < 3:
            print("❌ 请提供 run_id")
            return
        run_id = sys.argv[2]
        debugger.find_issue(run_id)
    
    else:
        print(f"❌ 未知命令: {command}")


if __name__ == "__main__":
    main()

