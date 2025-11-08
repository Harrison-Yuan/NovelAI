import openai
import os

from app.core.logging_config import get_logger

logger = get_logger(__name__)

# 尝试从环境变量获取API密钥
openai.api_key = os.getenv("OPENAI_API_KEY", "")

if not openai.api_key:
    logger.warning("未设置OpenAI API密钥，AI功能将不可用")

def generate_outline(concept: str, novel_type: str, style: str) -> str:
    """生成小说大纲"""
    if not openai.api_key:
        return "未配置OpenAI API密钥，无法生成大纲"
        
    prompt = f"""
    请根据以下信息生成一个详细的小说大纲：
    
    类型：{novel_type}
    写作风格：{style}
    核心创意：{concept}
    
    要求：
    1. 使用三幕式结构
    2. 包含主要情节点
    3. 设定关键人物及其动机
    4. 明确冲突和矛盾
    5. 规划故事发展节奏
    """

    try:
        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "你是一个专业的小说策划师，擅长故事结构设计和情节规划。"},
                {"role": "user", "content": prompt}
            ],
            temperature=0.7,
            max_tokens=2000
        )
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"OpenAI API Error: {str(e)}")
        return "大纲生成失败，请稍后重试"

def generate_content(outline: str, novel_type: str, style: str) -> str:
    """根据大纲生成小说内容"""
    if not openai.api_key:
        return "未配置OpenAI API密钥，无法生成内容"
        
    prompt = f"""
    请根据以下大纲生成小说开篇章节：
    
    类型：{novel_type}
    写作风格：{style}
    大纲：
    {outline}
    
    要求：
    1. 符合类型特征和写作风格
    2. 注重开篇的吸引力
    3. 合理展现人物性格
    4. 为后续情节做铺垫
    5. 字数在2000字左右
    """

    try:
        response = openai.ChatCompletion.create(
            model="gpt-3.5-turbo",
            messages=[
                {"role": "system", "content": "你是一个专业的小说写手，擅长各种类型和风格的写作。"},
                {"role": "user", "content": prompt}
            ],
            temperature=0.8,
            max_tokens=3000
        )
        return response.choices[0].message.content
    except Exception as e:
        logger.error(f"OpenAI API Error: {str(e)}")
        return "内容生成失败，请稍后重试"