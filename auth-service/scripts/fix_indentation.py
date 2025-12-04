#!/usr/bin/env python3
"""
自动修复 Python 文件缩进的工具
"""
import re
import sys
from pathlib import Path


def fix_indentation(content: str) -> str:
    """修复 Python 代码的缩进问题"""
    lines = content.split('\n')
    new_lines = []
    i = 0
    indent_stack = [0]  # 缩进栈，记录每层的缩进级别
    
    while i < len(lines):
        line = lines[i]
        stripped = line.lstrip()
        
        # 跳过空行
        if not stripped:
            new_lines.append('')
            i += 1
            continue
        
        # 计算当前行的缩进级别（以4个空格为单位）
        current_indent = len(line) - len(stripped)
        expected_indent = indent_stack[-1]
        
        # 检查是否是减少缩进的关键字
        if stripped.startswith(('elif ', 'else:', 'except ', 'finally:', 'except:', 'except\n')):
            # 这些关键字应该与对应的 if/try/for/while 对齐
            if len(indent_stack) > 1:
                indent_stack.pop()
                expected_indent = indent_stack[-1]
        
        # 检查是否是增加缩进的关键字
        increase_indent_keywords = [
            'if ', 'elif ', 'else:', 'for ', 'while ', 'try:', 'except ', 'finally:',
            'def ', 'async def ', 'class ', 'with ', 'match ', 'case '
        ]
        
        should_increase = False
        for keyword in increase_indent_keywords:
            if stripped.startswith(keyword):
                # 检查是否是函数/类定义（需要特殊处理）
                if keyword in ('def ', 'async def ', 'class '):
                    # 函数/类定义后的代码应该增加缩进
                    should_increase = True
                elif keyword in ('if ', 'elif ', 'else:', 'for ', 'while ', 'try:', 'except ', 'finally:', 'with '):
                    # 控制流语句后的代码应该增加缩进
                    should_increase = True
                break
        
        # 检查是否是装饰器
        if stripped.startswith('@'):
            # 装饰器应该与函数定义对齐（通常是4个空格）
            expected_indent = 4 if len(indent_stack) == 1 else indent_stack[-1]
        
        # 检查是否是函数/类定义的参数行
        if i > 0 and ('def ' in lines[i-1] or 'class ' in lines[i-1]):
            # 参数行应该增加4个空格
            if '(' in stripped and not stripped.startswith('('):
                expected_indent = indent_stack[-1] + 4
        
        # 检查是否是函数/类定义的结束
        if stripped == ')' or stripped == '):' or (stripped.startswith(') ->') and ':' in stripped):
            # 函数参数结束，下一行应该回到函数定义的缩进级别
            if len(indent_stack) > 1:
                expected_indent = indent_stack[-2] if len(indent_stack) > 1 else indent_stack[-1]
        
        # 修复缩进
        if current_indent != expected_indent:
            fixed_line = ' ' * expected_indent + stripped
            new_lines.append(fixed_line)
        else:
            new_lines.append(line)
        
        # 更新缩进栈
        if should_increase:
            indent_stack.append(expected_indent + 4)
        elif stripped.endswith(':') and not stripped.startswith('#'):
            # 以冒号结尾的语句通常需要增加缩进
            if not any(stripped.startswith(kw) for kw in ['if ', 'elif ', 'else:', 'for ', 'while ', 'try:', 'except ', 'finally:', 'def ', 'async def ', 'class ', 'with ', 'match ', 'case ']):
                indent_stack.append(expected_indent + 4)
        
        # 如果遇到减少缩进的情况（新的一行比当前缩进少）
        if i + 1 < len(lines):
            next_line = lines[i + 1]
            next_stripped = next_line.lstrip()
            if next_stripped:
                next_indent = len(next_line) - len(next_stripped)
                # 如果下一行的缩进明显少于当前行，可能需要减少缩进栈
                if next_indent < expected_indent and next_indent < current_indent:
                    # 清理缩进栈，移除比下一行缩进大的级别
                    while len(indent_stack) > 1 and indent_stack[-1] > next_indent:
                        indent_stack.pop()
        
        i += 1
    
    return '\n'.join(new_lines)


def fix_file(file_path: Path):
    """修复单个文件的缩进"""
    try:
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        # 备份原文件
        backup_path = file_path.with_suffix(file_path.suffix + '.bak')
        with open(backup_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        # 修复缩进
        fixed_content = fix_indentation(content)
        
        # 写回文件
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(fixed_content)
        
        print(f"✅ 已修复: {file_path} (备份: {backup_path})")
        return True
    except Exception as e:
        print(f"❌ 修复失败 {file_path}: {e}")
        return False


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print("用法: python fix_indentation.py <文件路径>")
        print("示例: python fix_indentation.py app/api/endpoints/users.py")
        sys.exit(1)
    
    file_path = Path(sys.argv[1])
    if not file_path.exists():
        print(f"❌ 文件不存在: {file_path}")
        sys.exit(1)
    
    if fix_file(file_path):
        # 验证语法
        import subprocess
        result = subprocess.run(
            ['python3', '-m', 'py_compile', str(file_path)],
            capture_output=True,
            text=True
        )
        if result.returncode == 0:
            print("✅ 语法检查通过")
        else:
            print("⚠️  语法检查失败:")
            print(result.stderr)
    else:
        sys.exit(1)


if __name__ == '__main__':
    main()

