"""数据层 - 纯IO操作

本模块只负责文件读写，不包含任何业务逻辑。
"""

from .l1_reader import L1IndexReader

__all__ = ['L1IndexReader']
