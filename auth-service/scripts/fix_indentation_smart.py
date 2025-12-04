#!/usr/bin/env python3
"""
智能缩进修复工具 - 可以处理有语法错误的文件
"""
import re
import sys
from pathlib import Path
from typing import List, Tuple, Optional


class SmartIndentationFixer:
    """智能缩进修复器"""
    
    def __init__(self, lines: List[str]):
        self.lines = lines
        self.fixed_lines = []
        self.indent_stack = [0]  # 缩进栈
        
    def fix(self) -> List[str]:
        """修复所有行的缩进"""
        i = 0
        while i < len(self.lines):
            i = self._fix_line(i)
        return self.fixed_lines
    
    def _fix_line(self, i: int) -> int:
        """修复单行并返回下一行的索引"""
        line = self.lines[i]
        stripped = line.lstrip()
        
        # 空行
        if not stripped:
            self.fixed_lines.append('')
            return i + 1
        
        current_indent = len(line) - len(stripped)
        
        # 计算期望的缩进
        expected_indent = self._calculate_expected_indent(i, stripped)
        
        # 修复缩进
        fixed_line = ' ' * expected_indent + stripped
        self.fixed_lines.append(fixed_line)
        
        # 更新缩进栈
        self._update_indent_stack(i, stripped, expected_indent)
        
        return i + 1
    
    def _calculate_expected_indent(self, line_num: int, stripped: str) -> int:
        """计算期望的缩进级别"""
        if line_num == 0:
            return 0
        
        # 装饰器：与函数定义对齐
        if stripped.startswith('@'):
            return self._find_function_indent(line_num)
        
        # 函数/类定义的参数行
        if self._is_parameter_line(line_num):
            prev_indent = self._get_previous_non_empty_indent(line_num)
            return prev_indent + 4
        
        # 函数/类定义的结束行
        if stripped in (')', '):') or stripped.startswith(') ->'):
            return self._find_function_indent(line_num)
        
        # 检查前一行是否是增加缩进的关键字
        prev_line_num = self._find_previous_non_empty_line(line_num)
        if prev_line_num is None:
            return 0
        
        prev_stripped = self.lines[prev_line_num].lstrip()
        prev_indent = len(self.lines[prev_line_num]) - len(prev_stripped)
        
        # 前一行以冒号结尾，且是控制流关键字
        if prev_stripped.endswith(':') and not prev_stripped.startswith('#'):
            if self._is_indent_increasing_keyword(prev_stripped):
                return prev_indent + 4
        
        # 检查是否是 elif/else/except/finally（应该与对应的 if/try 对齐）
        if stripped.startswith(('elif ', 'else:', 'except ', 'finally:')):
            # 向上查找对应的 if/try/for/while
            matching_indent = self._find_matching_control_flow_indent(line_num)
            if matching_indent is not None:
                return matching_indent
        
        # 默认：与前一行对齐
        return prev_indent
    
    def _is_parameter_line(self, line_num: int) -> bool:
        """检查是否是函数/类定义的参数行"""
        if line_num == 0:
            return False
        
        prev_line = self.lines[line_num - 1]
        current_line = self.lines[line_num]
        
        # 前一行包含 def 或 class，且包含未闭合的括号
        if ('def ' in prev_line or 'class ' in prev_line) and '(' in prev_line:
            if ')' not in prev_line or prev_line.count('(') > prev_line.count(')'):
                return True
        
        return False
    
    def _is_indent_increasing_keyword(self, stripped: str) -> bool:
        """检查是否是增加缩进的关键字"""
        keywords = [
            'if ', 'elif ', 'else:', 'for ', 'while ', 'try:', 
            'except ', 'finally:', 'with ', 'def ', 'async def ', 
            'class ', 'match ', 'case '
        ]
        return any(stripped.startswith(kw) for kw in keywords)
    
    def _find_function_indent(self, line_num: int) -> int:
        """查找函数/类定义的缩进"""
        for i in range(line_num - 1, -1, -1):
            stripped = self.lines[i].lstrip()
            if stripped.startswith(('def ', 'async def ', 'class ')):
                return len(self.lines[i]) - len(stripped)
        return 4  # 默认
    
    def _find_matching_control_flow_indent(self, line_num: int) -> Optional[int]:
        """查找匹配的控制流语句的缩进"""
        # 查找对应的 if/try/for/while
        for i in range(line_num - 1, -1, -1):
            stripped = self.lines[i].lstrip()
            if any(stripped.startswith(kw) for kw in ['if ', 'try:', 'for ', 'while ', 'with ']):
                return len(self.lines[i]) - len(stripped)
        return None
    
    def _get_previous_non_empty_indent(self, line_num: int) -> int:
        """获取前一个非空行的缩进"""
        for i in range(line_num - 1, -1, -1):
            if self.lines[i].strip():
                return len(self.lines[i]) - len(self.lines[i].lstrip())
        return 0
    
    def _find_previous_non_empty_line(self, line_num: int) -> Optional[int]:
        """查找前一个非空行的行号"""
        for i in range(line_num - 1, -1, -1):
            if self.lines[i].strip():
                return i
        return None
    
    def _update_indent_stack(self, line_num: int, stripped: str, current_indent: int):
        """更新缩进栈"""
        # 如果是减少缩进的关键字，从栈中弹出
        if stripped.startswith(('elif ', 'else:', 'except ', 'finally:')):
            if len(self.indent_stack) > 1:
                self.indent_stack.pop()
        
        # 如果是增加缩进的关键字，推入栈
        if stripped.endswith(':') and not stripped.startswith('#'):
            if self._is_indent_increasing_keyword(stripped):
                self.indent_stack.append(current_indent + 4)


def fix_file(file_path: Path) -> bool:
    """修复文件的缩进"""
    try:
        # 读取文件
        with open(file_path, 'r', encoding='utf-8') as f:
            lines = f.read().split('\n')
        
        # 备份
        backup_path = file_path.with_suffix(file_path.suffix + '.bak')
        with open(backup_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(lines))
        
        # 修复缩进
        fixer = SmartIndentationFixer(lines)
        fixed_lines = fixer.fix()
        
        # 写回
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write('\n'.join(fixed_lines))
        
        print(f"✅ 已修复: {file_path}")
        print(f"📦 备份: {backup_path}")
        return True
    except Exception as e:
        print(f"❌ 修复失败: {e}")
        import traceback
        traceback.print_exc()
        return False


def verify_syntax(file_path: Path) -> bool:
    """验证语法"""
    import subprocess
    result = subprocess.run(
        ['python3', '-m', 'py_compile', str(file_path)],
        capture_output=True,
        text=True
    )
    return result.returncode == 0


def main():
    """主函数"""
    if len(sys.argv) < 2:
        print("用法: python fix_indentation_smart.py <文件路径>")
        print("示例: python fix_indentation_smart.py app/api/endpoints/users.py")
        sys.exit(1)
    
    file_path = Path(sys.argv[1])
    if not file_path.exists():
        print(f"❌ 文件不存在: {file_path}")
        sys.exit(1)
    
    print(f"🔧 开始修复缩进: {file_path}")
    
    if fix_file(file_path):
        print("\n🔍 验证语法...")
        if verify_syntax(file_path):
            print("✅ 语法检查通过！")
        else:
            print("⚠️  语法检查失败，但缩进已修复")
            print("💡 提示: 可能需要手动修复剩余的语法错误")
    else:
        sys.exit(1)


if __name__ == '__main__':
    main()

