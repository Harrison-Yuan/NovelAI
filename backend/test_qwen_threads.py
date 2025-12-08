#!/usr/bin/env python3
"""
测试 Qwen 动态线程配置
"""
import sys
sys.path.insert(0, '/Users/harrison/myDocument/novelai/backend')

from app.services.qwen_service import QwenModelService

# 测试动态线程配置
service = QwenModelService()
print(f"系统 CPU 核心数: {service._get_optimal_threads() + 2}")
print(f"Qwen 使用线程数: {service.n_threads}")
print(f"保留给系统: 2 个核心")
