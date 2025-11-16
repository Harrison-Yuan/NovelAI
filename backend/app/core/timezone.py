"""
时区工具
统一使用上海时区（Asia/Shanghai）
"""

from datetime import datetime
from zoneinfo import ZoneInfo

# 上海时区
SHANGHAI_TZ = ZoneInfo("Asia/Shanghai")


def now() -> datetime:
    """
    获取当前上海时间
    
    Returns:
        datetime: 带时区信息的当前时间
    """
    return datetime.now(SHANGHAI_TZ)


def utc_to_shanghai(dt: datetime) -> datetime:
    """
    将 UTC 时间转换为上海时间
    
    Args:
        dt: UTC 时间
        
    Returns:
        datetime: 上海时间
    """
    if dt.tzinfo is None:
        # 如果没有时区信息，假设是 UTC
        dt = dt.replace(tzinfo=ZoneInfo("UTC"))
    return dt.astimezone(SHANGHAI_TZ)


def to_shanghai(dt: datetime) -> datetime:
    """
    将任意时区的时间转换为上海时间
    
    Args:
        dt: 任意时区的时间
        
    Returns:
        datetime: 上海时间
    """
    if dt.tzinfo is None:
        # 如果没有时区信息，假设是本地时间
        return dt.replace(tzinfo=SHANGHAI_TZ)
    return dt.astimezone(SHANGHAI_TZ)


def format_datetime(dt: datetime, fmt: str = "%Y-%m-%d %H:%M:%S") -> str:
    """
    格式化时间为字符串
    
    Args:
        dt: 时间对象
        fmt: 格式字符串
        
    Returns:
        str: 格式化后的时间字符串
    """
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=SHANGHAI_TZ)
    else:
        dt = dt.astimezone(SHANGHAI_TZ)
    return dt.strftime(fmt)


def isoformat(dt: datetime = None) -> str:
    """
    返回 ISO 格式的时间字符串（上海时区）
    
    Args:
        dt: 时间对象，如果为 None 则使用当前时间
        
    Returns:
        str: ISO 格式的时间字符串
    """
    if dt is None:
        dt = now()
    elif dt.tzinfo is None:
        dt = dt.replace(tzinfo=SHANGHAI_TZ)
    else:
        dt = dt.astimezone(SHANGHAI_TZ)
    return dt.isoformat()
