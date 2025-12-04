#!/usr/bin/env python3
"""
使用 AST 自动修复 Python 文件缩进的工具
"""
import ast
import sys
from pathlib import Path
from typing import List, Tuple


class IndentationFixer(ast.NodeVisitor):
    """使用 AST 修复缩进的访问器"""
    
    def __init__(self, lines: List[str]):
        self.lines = lines
        self.fixed_lines = lines.copy()
        self.node_positions = {}  # 记录每个节点的行号范围
        
    def visit(self, node):
        """访问节点并记录位置"""
        if hasattr(node, 'lineno') and hasattr(node, 'end_lineno'):
            self.node_positions[node] = (node.lineno - 1, node.end_lineno - 1)
        return super().visit(node)
    
    def fix_indentation(self) -> List[str]:
        """修复缩进"""
        # 首先遍历 AST 收集所有节点位置
        for node in ast.walk(self):
            if hasattr(node, 'lineno'):
                pass  # 节点位置已记录
        
        # 修复缩进
        fixed = []
        for i, line in enumerate(self.lines):
            if not line.strip():
                fixed.append('')
                continue
            
            # 计算应该的缩进级别
            indent = self._calculate_indent(i)
            stripped = line.lstrip()
            current_indent = len(line) - len(stripped)
            
            if current_indent != indent:
                fixed.append(' ' * indent + stripped)
            else:
                fixed.append(line)
        
        return fixed
    
    def _calculate_indent(self, line_num: int) -> int:
        """计算指定行应该的缩进级别"""
        if line_num == 0:
            return 0
        
        line = self.lines[line_num]
        stripped = line.lstrip()
        
        if not stripped:
            return 0
        
        # 检查是否是装饰器
        if stripped.startswith('@'):
            # 装饰器应该与函数定义对齐
            for i in range(line_num - 1, -1, -1):
                if self.lines[i].strip().startswith(('def ', 'async def ', 'class ')):
                    return len(self.lines[i]) - len(self.lines[i].lstrip())
            return 4
        
        # 检查是否是函数/类定义的参数
        prev_line = self.lines[line_num - 1]
        if 'def ' in prev_line or 'class ' in prev_line:
            if '(' in prev_line and ')' not in prev_line:
                # 参数行，增加4个空格
                base_indent = len(prev_line) - len(prev_line.lstrip())
                return base_indent + 4
        
        # 检查是否是函数/类定义的结束
        if stripped == ')' or stripped.startswith(') ->') or stripped == '):':
            # 查找对应的函数定义
            for i in range(line_num - 1, -1, -1):
                if 'def ' in self.lines[i] or 'class ' in self.lines[i]:
                    return len(self.lines[i]) - len(self.lines[i].lstrip())
        
        # 检查前一行是否是增加缩进的关键字
        prev_stripped = prev_line.lstrip()
        if prev_stripped.endswith(':') and not prev_stripped.startswith('#'):
            # 检查是否是特殊关键字
            if any(prev_stripped.startswith(kw) for kw in ['if ', 'elif ', 'else:', 'for ', 'while ', 'try:', 'except ', 'finally:', 'with ', 'match ', 'case ']):
                base_indent = len(prev_line) - len(prev_stripped)
                return base_indent + 4
            elif 'def ' in prev_line or 'class ' in prev_line:
                base_indent = len(prev_line) - len(prev_stripped)
                return base_indent + 4
        
        # 默认：与前一行对齐
        if prev_line.strip():
            return len(prev_line) - len(prev_line.lstrip())
        else:
            # 前一行是空行，查找上一个非空行
            for i in range(line_num - 1, -1, -1):
                if self.lines[i].strip():
                    return len(self.lines[i]) - len(self.lines[i].lstrip())
        
        return 0


def fix_file_ast(file_path: Path) -> bool:
    """使用 AST 修复文件缩进"""
    try:
        # 读取文件
        with open(file_path, 'r', encoding='utf-8') as f:
            content = f.read()
            lines = content.split('\n')
        
        # 尝试解析 AST
        try:
            tree = ast.parse(content)
            fixer = IndentationFixer(lines)
            fixer.visit(tree)
            fixed_lines = fixer.fix_indentation()
        except SyntaxError:
            # 如果无法解析，使用简单方法
            print("⚠️  无法解析 AST，使用简单方法修复...")
            fixed_lines = _simple_fix_indentation(lines)
        
        # 备份原文件
        backup_path = file_path.with_suffix(file_path.suffix + '.bak')
        with open(backup_path, 'w', encoding='utf-8') as f:
            f.write(content)
        
        # 写回修复后的内容
        fixed_content = '\n'.join(fixed_lines)
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(fixed_content)
        
        print(f"✅ 已修复: {file_path} (备份: {backup_path})")
        return True
    except Exception as e:
        print(f"❌ 修复失败 {file_path}: {e}")
        import traceback
        traceback.print_exc()
        return False


def _simple_fix_indentation(lines: List[str]) -> List[str]:
    """简单的缩进修复方法（当 AST 解析失败时使用）"""
    fixed = []
    indent_level = 0
    
    for i, line in enumerate(lines):
        stripped = line.lstrip()
        
        if not stripped:
            fixed.append('')
            continue
        
        # 检查是否是减少缩进的关键字
        if stripped.startswith(('elif ', 'else:', 'except ', 'finally:')):
            indent_level = max(0, indent_level - 1)
        
        # 应用缩进
        fixed.append(' ' * (indent_level * 4) + stripped)
        
        # 检查是否是增加缩进的关键字
        if stripped.endswith(':') and not stripped.startswith('#'):
            if any(stripped.startswith(kw) for kw in ['if ', 'elif ', 'else:', 'for ', 'while ', 'try:', 'except ', 'finally:', 'def ', 'async def ', 'class ', 'with ', 'match ', 'case ']):
                indent_level += 1
    
    return fixed


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print("用法: python fix_indentation_ast.py <文件路径>")
        print("示例: python fix_indentation_ast.py app/api/endpoints/users.py")
        sys.exit(1)
    
    file_path = Path(sys.argv[1])
    if not file_path.exists():
        print(f"❌ 文件不存在: {file_path}")
        sys.exit(1)
    
    if fix_file_ast(file_path):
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
            print("\n💡 提示: 如果语法错误仍然存在，可能需要手动修复")
    else:
        sys.exit(1)


if __name__ == '__main__':
    main()

