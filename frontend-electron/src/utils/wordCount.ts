/**
 * 字数统计工具函数
 * 统一处理 HTML 内容的字数计算
 */

/**
 * 从 HTML 内容中提取纯文本
 */
export function extractTextFromHtml(html: string): string {
  if (!html) return ''
  
  // 去除 HTML 标签
  let text = html.replace(/<[^>]+>/g, '')
  
  // 解码 HTML 实体
  const textarea = document.createElement('textarea')
  textarea.innerHTML = text
  text = textarea.value
  
  return text.trim()
}

/**
 * 计算字数（中文字符 + 英文单词）
 */
export function countWords(html: string): number {
  const text = extractTextFromHtml(html)
  
  if (!text) return 0
  
  // 统计中文字符
  const chineseChars = text.match(/[\u4e00-\u9fff]/g) || []
  
  // 统计英文单词
  const englishWords = text.match(/[a-zA-Z]+/g) || []
  
  return chineseChars.length + englishWords.length
}

/**
 * 检查内容是否为空（只有空 HTML 标签）
 */
export function isEmptyContent(html: string): boolean {
  if (!html) return true
  
  const text = extractTextFromHtml(html)
  return text.length === 0
}
