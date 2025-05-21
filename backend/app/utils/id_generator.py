"""
ID生成器工具
提供生成短哈希ID的功能
"""
import random
import string
import time

def generate_hash_id(length=6):
    """
    生成指定长度的数字和字母组合的哈希ID
    
    Args:
        length: 生成的ID长度，默认为6
        
    Returns:
        生成的哈希ID字符串
    """
    chars = string.ascii_letters + string.digits  # 所有字母和数字
    return ''.join(random.choice(chars) for _ in range(length))

def generate_unique_hash_id(existing_ids=None, length=6):
    """
    生成唯一的哈希ID，确保不与已存在的ID冲突
    
    Args:
        existing_ids: 已存在的ID列表或集合，用于检查唯一性
        length: 生成的ID长度，默认为6
        
    Returns:
        唯一的哈希ID字符串
    """
    if existing_ids is None:
        existing_ids = set()
        
    # 为了增加随机性，在每次调用时使用当前时间初始化随机种子
    random.seed(time.time())
    
    while True:
        hash_id = generate_hash_id(length)
        if hash_id not in existing_ids:
            return hash_id
            
    # 可能会遇到死循环的风险，但当length=6时，有62^6=56,800,235,584种可能，几乎不会发生 