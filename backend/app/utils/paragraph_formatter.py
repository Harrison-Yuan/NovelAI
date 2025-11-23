"""
智能分段工具（Markdown 格式）
根据小说写作规范，对生成的内容进行智能分段处理
统一使用 Markdown 格式存储和处理
"""

import re
from typing import List


class MarkdownParagraphFormatter:
    """段落格式化器"""
    
    # 对话标记
    DIALOGUE_MARKS = ['"', '"', '"', "'", "'", "「", "」", "『", '』']
    
    # 强调标记（用于识别需要单独成段的内容）
    EMPHASIS_PATTERNS = [
        r'^就这样.*了[。！？]$',  # "就这样结束了。"
        r'^它.*消失了[。！？]$',  # "它就这样消失了。"
        r'^连同.*一起[。！？]$',  # "连同她一起。"
        r'^终于[。！？]$',  # "终于。"
        r'^完了[。！？]$',  # "完了。"
        r'^结束了[。！？]$',  # "结束了。"
        r'^死了[。！？]$',  # "死了。"
        r'^[^。！？]{1,8}[！？]$',  # 极短句（8字以内）且结尾是！？
    ]
    
    # 时间/场景转换标记
    TRANSITION_PATTERNS = [
        r'^(第二天|次日|翌日|三天后|一周后|数月后|多年后)',
        r'^(与此同时|同一时间|此时此刻|这时|那时)',
        r'^(室内|室外|屋内|屋外|门外|窗外)',
    ]
    
    def __init__(self):
        pass
    
    def format(self, markdown: str) -> str:
        """
        对 Markdown 文本进行智能分段
        
        Args:
            markdown: 原始 Markdown 文本
            
        Returns:
            格式化后的 Markdown 文本
        """
        if not markdown or not markdown.strip():
            return markdown
        
        # 1. 预处理：统一换行符
        markdown = markdown.replace('\r\n', '\n').replace('\r', '\n')
        
        # 2. 先修复引号分离问题（无论是否有合理分段）
        markdown = self._fix_quote_separation(markdown)
        
        # 3. 如果已经有合理的分段，只做清理
        if self._has_reasonable_paragraphs(markdown):
            return self._clean_paragraphs(markdown)
        
        # 4. 智能分段（保留 Markdown 格式）
        paragraphs = self._smart_split(markdown)
        
        # 5. 后处理：合并过短的段落，拆分过长的段落
        paragraphs = self._post_process(paragraphs)
        
        # 6. 组合成最终 Markdown 文本（段落间用空行分隔）
        return '\n\n'.join(paragraphs)
    
    def _check_paired_symbols(self, text: str) -> str:
        """检查并修复成对符号的完整性"""
        # 定义成对符号（开始符号: 结束符号）
        paired_symbols = {
            '\u201c': '\u201d',  # 中文双引号 " "
            '\u2018': '\u2019',  # 中文单引号 ' '
            '\u300c': '\u300d',  # 日文引号 「 」
            '\u300e': '\u300f',  # 日文书名号 『 』
            '\uff08': '\uff09',  # 中文括号 （ ）
            '\u3010': '\u3011',  # 中文方括号 【 】
        }
        
        lines = text.split('\n')
        result = []
        
        for i, line in enumerate(lines):
            if not line.strip():
                result.append(line)
                continue
            
            # 检查每种成对符号
            for open_sym, close_sym in paired_symbols.items():
                open_count = line.count(open_sym)
                close_count = line.count(close_sym)
                
                # 如果开始符号多于结束符号，检查下一行是否有结束符号
                if open_count > close_count and i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    # 如果下一行以结束符号开头，合并
                    if next_line.startswith(close_sym):
                        line = line.rstrip() + next_line
                        lines[i + 1] = ''  # 清空下一行
                
                # 如果结束符号多于开始符号，检查上一行是否有开始符号
                elif close_count > open_count and result:
                    prev_line = result[-1]
                    # 如果前一行有未闭合的开始符号，合并到前一行
                    if prev_line and open_sym in prev_line:
                        result[-1] = prev_line.rstrip() + line
                        line = ''  # 当前行已合并，清空
                        break
            
            if line:  # 只添加非空行
                result.append(line)
        
        return '\n'.join(result)
    
    def _fix_quote_separation(self, text: str) -> str:
        """修复引号分离问题"""
        # 先检查成对符号
        text = self._check_paired_symbols(text)
        
        lines = text.split('\n')
        result = []
        
        i = 0
        while i < len(lines):
            line = lines[i].strip()
            
            # 跳过空行
            if not line:
                result.append('')
                i += 1
                continue
            
            # 检查是否是孤立的引号
            if line in ['"', '"', '"', "'", "'", "'"]:
                # 尝试与前一行合并
                if result and result[-1]:
                    result[-1] += line
                # 如果前一行是空行，尝试与下一行合并
                elif i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    if next_line:
                        lines[i + 1] = line + next_line
                i += 1
                continue
            
            # 检查是否以孤立引号开头（引号后只有空格或换行）
            if line in ['"', '"', '"', "'", "'", "'"]:
                # 与下一行合并
                if i + 1 < len(lines):
                    next_line = lines[i + 1].strip()
                    if next_line:
                        line = line + next_line
                        i += 1
            
            result.append(line)
            i += 1
        
        return '\n'.join(result)
    
    def _has_reasonable_paragraphs(self, text: str) -> bool:
        """检查文本是否已有合理的分段"""
        lines = text.split('\n')
        non_empty_lines = [l for l in lines if l.strip()]
        
        # 如果有多个非空行，且平均长度合理，认为已有分段
        if len(non_empty_lines) > 1:
            avg_length = sum(len(l) for l in non_empty_lines) / len(non_empty_lines)
            if 50 < avg_length < 300:  # 合理的段落长度
                return True
        
        return False
    
    def _clean_paragraphs(self, text: str) -> str:
        """清理段落：移除多余空行，保持合理分段"""
        lines = text.split('\n')
        paragraphs = []
        
        for line in lines:
            line = line.strip()
            if line:
                paragraphs.append(line)
        
        return '\n\n'.join(paragraphs)
    
    def _smart_split(self, text: str) -> List[str]:
        """智能分段"""
        # 移除多余的空白
        text = text.strip()
        
        # 按句子分割
        sentences = self._split_sentences(text)
        
        paragraphs = []
        current_paragraph = []
        current_length = 0
        
        i = 0
        while i < len(sentences):
            sentence = sentences[i]
            sentence_length = len(sentence)
            
            # 规则1：对话必须换行
            if self._is_dialogue(sentence):
                # 保存当前段落
                if current_paragraph:
                    paragraphs.append(''.join(current_paragraph))
                    current_paragraph = []
                    current_length = 0
                
                # 对话独立成段
                paragraphs.append(sentence)
                i += 1
                continue
            
            # 规则2：时间/场景转换换行
            if self._is_transition(sentence):
                # 保存当前段落
                if current_paragraph:
                    paragraphs.append(''.join(current_paragraph))
                    current_paragraph = []
                    current_length = 0
                
                # 转换句独立成段
                paragraphs.append(sentence)
                i += 1
                continue
            
            # 规则3：强调句独立成段
            if self._is_emphasis(sentence) and current_length > 50:
                # 保存当前段落
                if current_paragraph:
                    paragraphs.append(''.join(current_paragraph))
                    current_paragraph = []
                    current_length = 0
                
                # 强调句独立成段
                paragraphs.append(sentence)
                i += 1
                continue
            
            # 规则4：段落长度控制（100-200字为宜，网文最佳实践）
            if current_length + sentence_length > 200 and current_paragraph:
                # 保存当前段落
                paragraphs.append(''.join(current_paragraph))
                current_paragraph = [sentence]
                current_length = sentence_length
            else:
                # 添加到当前段落
                current_paragraph.append(sentence)
                current_length += sentence_length
            
            i += 1
        
        # 保存最后一个段落
        if current_paragraph:
            paragraphs.append(''.join(current_paragraph))
        
        return paragraphs
    
    def _split_sentences(self, text: str) -> List[str]:
        """按句子分割文本，保持对话和动作描写的完整性"""
        # 使用正则表达式分割句子（保留标点）
        pattern = r'([^。！？…]+[。！？…]+|[^。！？…]+$)'
        sentences = re.findall(pattern, text)
        
        # 合并对话和紧随的动作描写
        result = []
        i = 0
        while i < len(sentences):
            sentence = sentences[i].strip()
            if not sentence:
                i += 1
                continue
            
            # 如果是对话，检查下一句是否是动作描写
            if self._is_dialogue(sentence):
                # 合并后续的动作描写（如"他说道"、"她笑了"等）
                combined = sentence
                j = i + 1
                while j < len(sentences):
                    next_sentence = sentences[j].strip()
                    # 如果下一句是短句且不是对话，可能是动作描写
                    if not self._is_dialogue(next_sentence) and len(next_sentence) < 30:
                        combined += next_sentence
                        j += 1
                    else:
                        break
                result.append(combined)
                i = j
            else:
                result.append(sentence)
                i += 1
        
        return result
    
    def _is_dialogue(self, sentence: str) -> bool:
        """判断是否为纯对话（只有对话内容，没有动作描写）"""
        # 检查是否包含对话标记
        has_dialogue = False
        for mark in self.DIALOGUE_MARKS:
            if mark in sentence:
                has_dialogue = True
                break
        
        if not has_dialogue:
            return False
        
        # 检查是否为纯对话（引号后没有动作描写）
        # 如果引号后还有内容（除了标点），说明有动作描写，不应该独立成段
        stripped = sentence.strip()
        
        # 检查是否以引号结尾（可能有标点）
        if stripped.endswith('"') or stripped.endswith('"') or stripped.endswith('」') or stripped.endswith('』'):
            # 纯对话，应该独立成段
            return True
        
        # 引号后还有内容，说明有动作描写，不独立成段
        return False
    
    def _is_transition(self, sentence: str) -> bool:
        """判断是否为时间/场景转换"""
        for pattern in self.TRANSITION_PATTERNS:
            if re.match(pattern, sentence):
                return True
        return False
    
    def _is_emphasis(self, sentence: str) -> bool:
        """判断是否为强调句"""
        # 只有匹配强调模式的才是强调句
        # 不再简单地根据长度判断
        for pattern in self.EMPHASIS_PATTERNS:
            if re.match(pattern, sentence):
                return True
        
        return False
    
    def _post_process(self, paragraphs: List[str]) -> List[str]:
        """后处理：合并过短段落，拆分过长段落"""
        result = []
        
        i = 0
        while i < len(paragraphs):
            para = paragraphs[i]
            
            # 过短段落（<30字）且不是对话/强调，尝试合并
            if len(para) < 30 and not self._is_dialogue(para) and not self._is_emphasis(para):
                if i + 1 < len(paragraphs):
                    next_para = paragraphs[i + 1]
                    # 如果下一段也很短，合并
                    if len(next_para) < 100:
                        result.append(para + next_para)
                        i += 2
                        continue
            
            # 过长段落（>300字），拆分
            if len(para) > 300:
                sub_paras = self._split_long_paragraph(para)
                result.extend(sub_paras)
            else:
                result.append(para)
            
            i += 1
        
        return result
    
    def _split_long_paragraph(self, para: str) -> List[str]:
        """拆分过长的段落"""
        sentences = self._split_sentences(para)
        
        result = []
        current = []
        current_length = 0
        
        for sentence in sentences:
            if current_length + len(sentence) > 150 and current:
                result.append(''.join(current))
                current = [sentence]
                current_length = len(sentence)
            else:
                current.append(sentence)
                current_length += len(sentence)
        
        if current:
            result.append(''.join(current))
        
        return result


# 全局实例
_formatter = MarkdownParagraphFormatter()


def format_paragraphs(markdown: str) -> str:
    """
    格式化段落（全局函数）- Markdown 格式
    
    Args:
        markdown: 原始 Markdown 文本
        
    Returns:
        格式化后的 Markdown 文本
    """
    return _formatter.format(markdown)


def validate_content_format(markdown: str) -> dict:
    """
    验证内容格式是否符合规范
    
    Args:
        markdown: Markdown 文本
        
    Returns:
        验证结果字典，包含 is_valid 和 issues 列表
    """
    issues = []
    
    # 检查成对符号
    paired_symbols = {
        '"': '"',
        '（': '）',
        '《': '》',
        '【': '】',
        '「': '」',
        '『': '』',
    }
    
    paragraphs = markdown.split('\n\n')
    
    for i, para in enumerate(paragraphs):
        para_num = i + 1
        
        # 检查段落长度
        if len(para) > 200:
            issues.append(f"第 {para_num} 段超过 200 字（{len(para)} 字）")
        
        # 检查成对符号
        for open_sym, close_sym in paired_symbols.items():
            open_count = para.count(open_sym)
            close_count = para.count(close_sym)
            
            if open_count != close_count:
                issues.append(f"第 {para_num} 段符号不成对：{open_sym}{close_sym} (开:{open_count}, 闭:{close_count})")
        
        # 检查引号是否跨行
        lines = para.split('\n')
        if len(lines) > 1:
            for line_idx, line in enumerate(lines):
                if '"' in line and '"' not in line:
                    issues.append(f"第 {para_num} 段第 {line_idx + 1} 行引号可能跨行")
    
    return {
        'is_valid': len(issues) == 0,
        'issues': issues
    }


