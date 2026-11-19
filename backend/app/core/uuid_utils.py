"""
工具函数：生成 6 位短 UUID
用于生成 user_id, work_id, session_id 等
"""
import uuid
import base64


def generate_short_uuid() -> str:
    """
    生成 6 位短 UUID
    
    使用 base64 编码 UUID 的前 4.5 字节，生成 6 个字符
    字符集：A-Z, a-z, 0-9, -, _
    
    Returns:
        6 位字符串，例如: "abc123"
    """
    # 生成 UUID
    uid = uuid.uuid4()
    
    # 取前 4.5 字节（36 bits），编码为 6 个 base64 字符
    # 4.5 字节 = 36 bits = 6 个 base64 字符（每个字符 6 bits）
    uid_bytes = uid.bytes[:5]  # 取前 5 字节（40 bits）
    
    # Base64 编码（URL 安全版本）
    encoded = base64.urlsafe_b64encode(uid_bytes).decode('ascii')
    
    # 取前 6 个字符
    short_id = encoded[:6]
    
    return short_id


def generate_session_id() -> str:
    """
    生成会话 ID（6 位短 UUID）
    
    Returns:
        6 位会话 ID
    """
    return generate_short_uuid()


if __name__ == "__main__":
    # 测试生成
    print("生成 10 个 session_id 示例:")
    for i in range(10):
        sid = generate_session_id()
        print(f"  {i+1}. {sid} (长度: {len(sid)})")
    
    # 验证唯一性
    ids = set(generate_session_id() for _ in range(10000))
    print(f"\n生成 10000 个 ID，唯一数量: {len(ids)}")
    print(f"碰撞率: {(10000 - len(ids)) / 10000 * 100:.2f}%")
