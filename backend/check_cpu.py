#!/usr/bin/env python
import psutil
import os
import time
import json
import subprocess
import signal
import sys

def get_cpu_usage(pid):
    """获取进程的CPU使用率"""
    try:
        process = psutil.Process(pid)
        return process.cpu_percent(interval=1)
    except:
        return 0

def monitor_server():
    """启动服务器并监控CPU使用情况"""
    print("启动服务器...")
    
    # 启动服务器作为子进程
    server_process = subprocess.Popen(
        ["python", "run.py"], 
        env=dict(os.environ, PORT="8097")
    )
    
    print(f"服务器进程ID: {server_process.pid}")
    
    # 等待服务器启动
    time.sleep(3)
    
    # 初始化数据收集
    cpu_data = []
    
    try:
        # 收集10秒数据
        for i in range(10):
            # 获取主进程CPU使用情况
            cpu_percent = get_cpu_usage(server_process.pid)
            
            # 尝试获取子进程
            children = []
            try:
                process = psutil.Process(server_process.pid)
                for child in process.children(recursive=True):
                    children.append({
                        "pid": child.pid,
                        "cpu": child.cpu_percent(interval=0)
                    })
            except:
                pass
                
            # 记录数据
            data_point = {
                "timestamp": time.time(),
                "main_process_cpu": cpu_percent,
                "children": children
            }
            cpu_data.append(data_point)
            
            print(f"主进程 CPU: {cpu_percent}%")
            
            # 暂停1秒
            time.sleep(1)
            
        # 保存收集的数据
        with open("cpu_metrics.json", "w") as f:
            json.dump(cpu_data, f, indent=2)
            
        print("\n性能数据已保存到 cpu_metrics.json")
        
    finally:
        # 终止服务器
        print("停止服务器...")
        server_process.terminate()
        try:
            server_process.wait(timeout=5)
        except subprocess.TimeoutExpired:
            server_process.kill()
        
        # 计算平均CPU使用率
        if cpu_data:
            avg_cpu = sum(point["main_process_cpu"] for point in cpu_data) / len(cpu_data)
            print(f"\n平均CPU使用率: {avg_cpu:.2f}%")
            
            # 评估优化效果
            if avg_cpu < 15:
                print("优化非常成功！CPU使用率较低")
            elif avg_cpu < 30:
                print("优化成功，CPU使用率适中")
            else:
                print("CPU使用率仍然较高，可能需要进一步优化")

if __name__ == "__main__":
    try:
        monitor_server()
    except KeyboardInterrupt:
        print("\n监控已中断")
        sys.exit(0)