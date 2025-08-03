import sys
import os
import logging
import json
from sqlalchemy.orm import sessionmaker

# 设置日志
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# 添加项目根目录到路径
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

# 导入需要的模块
from app.models import Work, Character, User
from app.db.session import SessionLocal

def debug_character_data():
    """调试角色数据存储"""
    
    # 获取数据库会话
    db = SessionLocal()
    
    try:
        # 查找测试角色
        test_character = db.query(Character).filter(Character.id == "jYdvTg").first()
        
        if not test_character:
            logger.error("没有找到测试角色")
            return
        
        logger.info(f"找到角色: {test_character.name} (ID: {test_character.id})")
        
        # 检查character_extra的完整结构
        logger.info("\n=== character_extra 完整结构 ===")
        if test_character.character_extra:
            logger.info(json.dumps(test_character.character_extra, indent=2, ensure_ascii=False))
        else:
            logger.warning("character_extra 为空")
        
        # 检查character_profile结构
        logger.info("\n=== character_profile 结构 ===")
        if test_character.character_extra and "character_profile" in test_character.character_extra:
            profile = test_character.character_extra["character_profile"]
            logger.info(json.dumps(profile, indent=2, ensure_ascii=False))
            
            # 检查特定部分
            logger.info("\n=== 检查特定部分 ===")
            
            if "highs_and_lows" in profile:
                highs_lows = profile["highs_and_lows"]
                logger.info(f"highs_and_lows 类型: {type(highs_lows)}")
                logger.info(f"highs_and_lows 内容: {highs_lows}")
                
                if isinstance(highs_lows, dict):
                    for key, value in highs_lows.items():
                        logger.info(f"  {key}: {type(value)} = {value}")
            else:
                logger.warning("没有找到 highs_and_lows 部分")
            
            if "transformation" in profile:
                transformation = profile["transformation"]
                logger.info(f"transformation 类型: {type(transformation)}")
                logger.info(f"transformation 内容: {transformation}")
                
                if isinstance(transformation, dict):
                    for key, value in transformation.items():
                        logger.info(f"  {key}: {type(value)} = {value}")
            else:
                logger.warning("没有找到 transformation 部分")
        else:
            logger.warning("没有找到 character_profile")
        
        # 检查元数据
        logger.info("\n=== 元数据 ===")
        if test_character.character_extra and "metadata" in test_character.character_extra:
            metadata = test_character.character_extra["metadata"]
            logger.info(json.dumps(metadata, indent=2, ensure_ascii=False))
        else:
            logger.warning("没有找到元数据")
        
    except Exception as e:
        logger.exception(f"调试过程中发生错误: {str(e)}")
    finally:
        db.close()

if __name__ == "__main__":
    logger.info("开始调试角色数据")
    debug_character_data()
    logger.info("调试完成")