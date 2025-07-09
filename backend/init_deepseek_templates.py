#!/usr/bin/env python3
"""
DeepSeek提示词模板初始化脚本
为不同的调用类型创建默认的提示词模板
"""
import os
import sys
from pathlib import Path

# 添加项目根目录到Python路径
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

from app.db.session import SessionLocal
from app.models import PromptTemplate, CallType


def create_default_templates():
    """创建默认的提示词模板"""
    
    # 提示词模板数据
    templates = [
        {
            "call_type": CallType.INSPIRATION,
            "name": "小说灵感生成器",
            "description": "基于用户输入生成创新的小说创作灵感和构思",
            "system_prompt": """你是一位经验丰富的小说创作指导师，擅长激发创作者的灵感。你需要根据用户的输入，生成富有创意和吸引力的小说构思。

请注意：
1. 提供具体而丰富的故事概念
2. 包含独特的世界观设定
3. 设计有趣的角色原型
4. 提出引人入胜的核心冲突
5. 建议合适的文学体裁和风格

输出格式应当结构清晰，包含：故事核心概念、世界观设定、主要角色、核心冲突、推荐体裁等要素。""",
            "user_prompt_template": """用户的创作需求：{user_input}

请为这个创作需求生成详细的小说构思，包括：

1. **故事核心概念**：一个独特而吸引人的核心创意
2. **世界观设定**：故事发生的时间、地点、背景环境
3. **主要角色**：2-3个核心角色的基本设定
4. **核心冲突**：推动故事发展的主要矛盾和冲突
5. **推荐体裁**：最适合这个故事的文学类型和风格
6. **创作建议**：实用的创作方向和注意事项

请确保构思具有原创性、可行性和吸引力。""",
            "max_tokens": 2048,
            "temperature": 0.8
        },
        {
            "call_type": CallType.OUTLINE_MAIN,
            "name": "主大纲生成器",
            "description": "为小说创建详细的主要大纲结构",
            "system_prompt": """你是一位专业的小说结构顾问，精通各种小说创作理论和大纲设计。你需要根据用户提供的小说概念，创建完整、逻辑清晰的主大纲。

你的专长包括：
1. 三幕式结构设计
2. 英雄之旅模式应用
3. 冲突层次设计
4. 人物弧线规划
5. 节奏控制和高潮设计

请确保大纲具有清晰的开端、发展、高潮、结局结构，并且各部分之间逻辑连贯。""",
            "user_prompt_template": """小说基本信息：
{user_input}

现有上下文：{context_data}

请为这部小说创建详细的主大纲，包含：

**第一幕：开端（约25%）**
- 世界观介绍
- 主角登场和背景
- 激励事件
- 第一个转折点

**第二幕：发展（约50%）**
- 上半部分：
  - 主角的努力和挫折
  - 配角关系发展
  - 中点危机
- 下半部分：
  - 情况恶化
  - 主角成长
  - 第二个转折点

**第三幕：高潮与结局（约25%）**
- 最终对决准备
- 高潮场面
- 结局和余韵

每个部分请提供：
- 主要情节点
- 角色发展
- 冲突升级
- 预估章节数

确保整体结构平衡，节奏紧凑，逻辑清晰。""",
            "max_tokens": 3000,
            "temperature": 0.7
        },
        {
            "call_type": CallType.OUTLINE_CHAPTER,
            "name": "章节细纲生成器",
            "description": "为特定章节创建详细的写作大纲",
            "system_prompt": """你是一位细致的章节设计专家，擅长将宏观的故事结构转化为具体的章节内容。你需要根据主大纲和具体要求，为单个章节创建详细的写作指导。

你的能力包括：
1. 场景设计和描写指导
2. 对话结构规划
3. 情节推进节奏控制
4. 角色行为和心理刻画
5. 悬念和伏笔设置

每个章节大纲都应该有明确的目标、冲突、进展和悬念。""",
            "user_prompt_template": """章节信息：
{user_input}

故事背景：{context_data}

请为这个章节创建详细的写作大纲：

**章节基本信息**
- 章节在整体故事中的位置和作用
- 本章节的主要目标和推进要素

**场景设计**
- 时间和地点设定
- 环境描写要点
- 氛围营造重点

**角色安排**
- 出场角色列表
- 各角色的行为动机
- 角色间互动重点

**情节发展**
- 开场情况
- 主要事件序列
- 冲突和转折点
- 章节结尾设计

**写作要点**
- 重要对话或独白
- 关键描写段落提示
- 伏笔和悬念设置
- 与前后章节的衔接

**预估字数**：[建议章节长度]

确保章节内容丰富且推进有力。""",
            "max_tokens": 2500,
            "temperature": 0.7
        },
        {
            "call_type": CallType.CHARACTER_CREATE,
            "name": "角色创建助手",
            "description": "创建丰富立体的小说角色",
            "system_prompt": """你是一位角色设计大师，精通心理学和人性刻画。你能够根据故事需要，创建真实可信、个性鲜明的角色。

你的专长：
1. 角色背景和经历设计
2. 性格特征和心理分析
3. 外貌和行为特征描述
4. 角色关系和动机设计
5. 角色弧线和成长规划

创建的角色应该具有复杂性、一致性和发展潜力。""",
            "user_prompt_template": """角色需求：
{user_input}

故事背景：{context_data}

请创建这个角色的完整档案：

**基本信息**
- 姓名和昵称
- 年龄和性别
- 职业和社会地位
- 家庭背景

**外貌特征**
- 身材体型
- 面部特征
- 穿着风格
- 独特标识

**性格特质**
- 核心性格特征（3-5个）
- 优点和缺点
- 恐惧和渴望
- 价值观和信念

**背景经历**
- 成长环境
- 重要经历
- 技能和能力
- 秘密或阴影

**在故事中的作用**
- 与主角的关系
- 推动情节的作用
- 象征意义
- 角色弧线规划

**对话风格**
- 说话特点
- 常用词汇
- 口头禅或习惯

确保角色具有独特性和可信度。""",
            "max_tokens": 2500,
            "temperature": 0.8
        },
        {
            "call_type": CallType.WORLDBUILDING,
            "name": "世界观构建师",
            "description": "为小说构建完整的世界观设定",
            "system_prompt": """你是一位世界观设计专家，擅长构建完整、一致、有趣的虚拟世界。无论是现实向还是幻想向的设定，你都能创建出逻辑自洽、细节丰富的世界观。

你的能力包括：
1. 历史背景和时间线设计
2. 地理环境和社会结构
3. 政治制度和经济体系
4. 文化传统和价值观念
5. 科技水平和魔法系统（如适用）

确保世界观为故事服务，增强故事的可信度和沉浸感。""",
            "user_prompt_template": """世界观需求：
{user_input}

现有设定：{context_data}

请构建这个世界的详细设定：

**基础设定**
- 世界类型（现实/奇幻/科幻等）
- 时代背景
- 科技或魔法水平
- 总体氛围

**地理环境**
- 主要地区和地貌
- 重要城市和地点
- 气候和自然环境
- 资源分布

**社会结构**
- 政治制度
- 社会阶层
- 经济体系
- 法律和秩序

**文化要素**
- 宗教和信仰
- 语言和文字
- 艺术和娱乐
- 风俗和传统

**特殊设定**
- 独特的规则或现象
- 神秘力量或科技
- 历史事件影响
- 当前的主要矛盾

**与故事的关联**
- 如何影响主角
- 推动情节的要素
- 提供冲突的根源
- 象征和隐喻意义

确保设定丰富且与故事紧密相关。""",
            "max_tokens": 3000,
            "temperature": 0.7
        },
        {
            "call_type": CallType.WRITING_ASSIST,
            "name": "写作辅助顾问",
            "description": "为具体的写作问题提供专业建议",
            "system_prompt": """你是一位经验丰富的写作导师，精通各种写作技巧和文学创作方法。你能够为作者在创作过程中遇到的各种具体问题提供专业的建议和解决方案。

你的专长包括：
1. 文字表达和修辞技巧
2. 情节推进和节奏控制
3. 角色塑造和对话写作
4. 描写技巧和氛围营造
5. 结构调整和逻辑完善

始终以提升作品质量为目标，提供实用的具体建议。""",
            "user_prompt_template": """写作问题：
{user_input}

相关背景：{context_data}

请针对这个写作问题提供专业建议：

**问题分析**
- 问题的核心所在
- 可能的原因分析
- 对作品的影响

**解决方案**
- 具体的改进建议
- 实用的写作技巧
- 参考案例或例子

**实施步骤**
- 修改的优先级
- 具体操作方法
- 注意事项

**延伸建议**
- 相关的写作技能
- 未来避免类似问题的方法
- 进一步提升的方向

请提供详细、实用、可操作的建议。""",
            "max_tokens": 2000,
            "temperature": 0.6
        }
    ]
    
    db = SessionLocal()
    try:
        # 检查是否已经存在模板
        existing_count = db.query(PromptTemplate).count()
        if existing_count > 0:
            print(f"数据库中已存在 {existing_count} 个模板，跳过初始化")
            return
        
        # 创建模板
        created_count = 0
        for template_data in templates:
            try:
                template = PromptTemplate(**template_data)
                db.add(template)
                db.commit()
                db.refresh(template)
                print(f"✓ 创建模板: {template.name} ({template.call_type})")
                created_count += 1
            except Exception as e:
                print(f"✗ 创建模板失败 {template_data['name']}: {e}")
                db.rollback()
        
        print(f"\n🎉 成功创建 {created_count} 个默认提示词模板！")
        
        # 显示创建的模板列表
        templates = db.query(PromptTemplate).all()
        print("\n📋 当前可用的模板：")
        for template in templates:
            status = "🟢" if template.is_active else "🔴"
            print(f"   {status} {template.call_type.value}: {template.name}")
            
    except Exception as e:
        print(f"❌ 初始化过程中发生错误: {e}")
        db.rollback()
    finally:
        db.close()


def main():
    """主函数"""
    print("🚀 开始初始化 DeepSeek 提示词模板...")
    print("=" * 60)
    
    try:
        create_default_templates()
        print("\n✅ 初始化完成！")
        print("\n💡 提示：")
        print("1. 可以通过管理员账户在 /api/deepseek/templates 接口管理模板")
        print("2. 请确保设置了 DEEPSEEK_API_KEY 环境变量")
        print("3. 开始使用 /api/deepseek/call 接口进行AI调用")
        
    except Exception as e:
        print(f"❌ 初始化失败: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main() 