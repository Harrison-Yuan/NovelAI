"""
智能分段工具
根据小说写作规范，对生成的内容进行智能分段处理
"""

import re
from typing import List


class ParagraphFormatter:
    """段落格式化器"""
    
    # 对话标记
    DIALOGUE_MARKS = ['"', '"', '"', "'", "'", "「", "」", "『", '』']
    
    # 强调标记（用于识别需要单独成段的内容）
    EMPHASIS_PATTERNS = [
        r'^就这样.*了[。！？]$',  # "就这样结束了。"
        r'^它.*消失了[。！？]$',  # "它就这样消失了。"
        r'^连同.*一起[。！？]$',  # "连同她一起。"
        r'^[^。！？]{1,20}[。！？]$',  # 短句（20字以内）
    ]
    
    # 时间/场景转换标记
    TRANSITION_PATTERNS = [
        r'^(第二天|次日|翌日|三天后|一周后|数月后|多年后)',
        r'^(与此同时|同一时间|此时此刻|这时|那时)',
        r'^(室内|室外|屋内|屋外|门外|窗外)',
    ]
    
    def __init__(self):
        pass
    
    def format(self, text: str) -> str:
        """
        对文本进行智能分段
        
        Args:
            text: 原始文本
            
        Returns:
            格式化后的文本
        """
        if not text or not text.strip():
            return text
        
        # 1. 预处理：统一换行符
        text = text.replace('\r\n', '\n').replace('\r', '\n')
        
        # 2. 如果已经有合理的分段，保留原有分段
        if self._has_reasonable_paragraphs(text):
            return self._clean_paragraphs(text)
        
        # 3. 智能分段
        paragraphs = self._smart_split(text)
        
        # 4. 后处理：合并过短的段落，拆分过长的段落
        paragraphs = self._post_process(paragraphs)
        
        # 5. 组合成最终文本
        return '\n\n'.join(paragraphs)
    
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
        """清理已有的段落格式"""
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
            
            # 规则4：段落长度控制（150-300字为宜）
            if current_length + sentence_length > 300 and current_paragraph:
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
        """按句子分割文本"""
        # 使用正则表达式分割句子（保留标点）
        pattern = r'([^。！？…]+[。！？…]+|[^。！？…]+$)'
        sentences = re.findall(pattern, text)
        return [s.strip() for s in sentences if s.strip()]
    
    def _is_dialogue(self, sentence: str) -> bool:
        """判断是否为对话"""
        # 检查是否包含对话标记
        for mark in self.DIALOGUE_MARKS:
            if mark in sentence:
                return True
        return False
    
    def _is_transition(self, sentence: str) -> bool:
        """判断是否为时间/场景转换"""
        for pattern in self.TRANSITION_PATTERNS:
            if re.match(pattern, sentence):
                return True
        return False
    
    def _is_emphasis(self, sentence: str) -> bool:
        """判断是否为强调句"""
        # 短句（20字以内）
        if len(sentence) <= 20:
            return True
        
        # 匹配强调模式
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
            
            # 过长段落（>400字），拆分
            if len(para) > 400:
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
            if current_length + len(sentence) > 250 and current:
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
_formatter = ParagraphFormatter()


def format_paragraphs(text: str) -> str:
    """
    格式化段落（全局函数）
    
    Args:
        text: 原始文本
        
    Returns:
        格式化后的文本
    """
    return _formatter.format(text)


def text_to_html(text: str) -> str:
    """
    将纯文本转换为 HTML 格式（用于前端 TipTap 编辑器）
    
    Args:
        text: 纯文本（段落用 \n\n 分隔）
        
    Returns:
        HTML 格式文本
    """
    if not text or not text.strip():
        return '<p></p>'
    
    # 分割段落
    paragraphs = text.split('\n\n')
    
    # 转换为 HTML
    html_parts = []
    for para in paragraphs:
        para = para.strip()
        if para:
            # 将单个换行符转换为 <br>
            para = para.replace('\n', '<br>')
            html_parts.append(f'<p>{para}</p>')
    
    return ''.join(html_parts) if html_parts else '<p></p>'


def html_to_text(html: str) -> str:
    """
    将 HTML 格式转换为纯文本（用于保存到数据库）
    
    Args:
        html: HTML 格式文本
        
    Returns:
        纯文本（段落用 \n\n 分隔）
    """
    if not html or not html.strip():
        return ''
    
    import re
    
    # 移除 HTML 标签，保留内容
    # 将 </p> 转换为 \n\n（段落分隔）
    text = re.sub(r'</p>\s*<p>', '\n\n', html)
    # 将 <br> 转换为 \n
    text = re.sub(r'<br\s*/?>', '\n', text)
    # 移除所有其他 HTML 标签
    text = re.sub(r'<[^>]+>', '', text)
    # 解码 HTML 实体
    import html as html_module
    text = html_module.unescape(text)
    
    return text.strip()
