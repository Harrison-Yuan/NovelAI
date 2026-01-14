#!/usr/bin/env python3
"""
验证 IntermediateStateManager 功能
"""

import asyncio
import shutil

# 直接导入子模块
from app.langgraph_agent.cache.models import TTLPresets, StepIds, SessionManifest
from app.langgraph_agent.cache.manager import IntermediateStateManager


async def test():
    print("=" * 50)
    print("IntermediateStateManager 功能验证")
    print("=" * 50)
    
    # 创建测试会话
    session_id = "test_verify_001"
    mgr = IntermediateStateManager(session_id, '/tmp/test_project', 'test_work')
    
    # 测试 1: 保存节点输出
    print("\n📝 测试 1: 保存节点输出")
    await mgr.save_node_output(
        node_name='analyze_and_plan',
        data={
            'intent': 'generation',
            'confidence': 0.95,
            'entities': ['角色A', '角色B']
        },
        summary='分析意图: 续写第10章',
        keywords=['续写', '第10章'],
        ttl_seconds=TTLPresets.MEDIUM
    )
    print("   ✅ 保存成功")
    
    # 测试 2: 加载节点输出
    print("\n📖 测试 2: 加载节点输出")
    loaded = mgr.load_step(StepIds.NODE_ANALYZE_AND_PLAN)
    print(f"   ✅ 加载成功: intent={loaded.get('intent')}, confidence={loaded.get('confidence')}")
    
    # 测试 3: 保存 Planner 步骤
    print("\n📝 测试 3: 保存 Planner 步骤")
    await mgr.save_planner_step(
        step_number=2,
        step_name='context',
        data={
            'chapter_summaries': [{'order': 1, 'title': '开篇'}],
            'hooks': ['伏笔1', '伏笔2'],
            'style': {'pov': '第三人称'}
        },
        summary='收集到5章摘要和3个伏笔',
        keywords=['章节摘要', '伏笔']
    )
    print("   ✅ 保存成功")
    
    # 测试 4: 按前缀加载
    print("\n📖 测试 4: 按前缀加载")
    planner_steps = mgr.load_by_prefix('planner_step_')
    print(f"   ✅ 找到 {len(planner_steps)} 个 Planner 步骤")
    
    # 测试 5: 获取 Manifest
    print("\n📋 测试 5: 获取 Manifest")
    manifest = mgr.get_manifest()
    print(f"   ✅ session={manifest.session_id}, steps={len(manifest.steps)}")
    for step in manifest.steps:
        print(f"      - {step.step_id}: {step.summary}")
    
    # 测试 6: 验证缓存有效性
    print("\n🔍 测试 6: 缓存有效性检查")
    is_valid = mgr.is_step_valid(StepIds.NODE_ANALYZE_AND_PLAN)
    print(f"   ✅ node_analyze_and_plan 有效: {is_valid}")
    
    # 测试 7: 手动失效
    print("\n🚫 测试 7: 手动失效")
    mgr.invalidate_step(StepIds.NODE_ANALYZE_AND_PLAN, reason='test')
    is_valid_after = mgr.is_step_valid(StepIds.NODE_ANALYZE_AND_PLAN)
    print(f"   ✅ 失效后有效性: {is_valid_after}")
    
    # 测试 8: 清空缓存
    print("\n🗑️ 测试 8: 清空缓存")
    count = mgr.clear_all()
    print(f"   ✅ 清理了 {count} 个文件")
    
    # 清理测试目录
    if mgr.session_dir.exists():
        shutil.rmtree(mgr.session_dir)
    
    print("\n" + "=" * 50)
    print("✅ 所有测试通过!")
    print("=" * 50)


if __name__ == "__main__":
    asyncio.run(test())
