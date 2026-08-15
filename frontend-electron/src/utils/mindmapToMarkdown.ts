/**
 * 思维导图节点接口（扩展版）
 */
interface MindmapNode {
  content?: string
  text?: string
  label?: string
  title?: string
  topic?: string  // 思维导图的主题字段
  description?: string
  detail?: string
  note?: string
  children?: MindmapNode[]
  [key: string]: any  // 允许其他字段
}

/**
 * 将思维导图数据转换为 Markdown 格式
 * @param data 思维导图数据（可能是对象或数组）
 * @returns Markdown 字符串
 */
export function mindmapToMarkdown(data: any): string {
  if (!data) {
    return '# 暂无数据\n\n请选择一个大纲模板查看详情。'
  }

  // 如果是字符串，直接返回
  if (typeof data === 'string') {
    return data
  }

  // 如果已经是 markdown 格式
  if (data.markdown) {
    return data.markdown
  }

  // 如果有 data 字段，提取实际数据
  if (data.data) {
    return mindmapToMarkdown(data.data)
  }

  // 优先使用 mindMap 字段（后端接口返回的标准字段）
  if (data.mindMap) {
    return mindmapToMarkdown(data.mindMap)
  }

  // 兼容旧的 mindmap 字段
  if (data.mindmap) {
    return mindmapToMarkdown(data.mindmap)
  }

  // 如果是思维导图节点结构（content + children）
  if (data.content || data.children) {
    return convertNodeToMarkdown(data, 0)
  }

  // 如果是数组，转换第一个元素
  if (Array.isArray(data) && data.length > 0) {
    return convertNodeToMarkdown(data[0], 0)
  }

  // 尝试从对象中提取有用信息转换为 Markdown
  if (typeof data === 'object') {
    return convertObjectToMarkdown(data)
  }

  // 最后的兜底
  return '# 数据格式不支持\n\n该大纲模板的数据格式暂不支持预览。'
}

/**
 * 将普通对象转换为 Markdown
 * @param obj 对象数据
 * @returns Markdown 字符串
 */
function convertObjectToMarkdown(obj: any): string {
  let markdown = '# 大纲内容\n\n'
  
  // 尝试提取标题
  const title = obj.title || obj.name || obj.label || '大纲模板'
  markdown = `# ${title}\n\n`
  
  // 遍历对象的键值对
  Object.keys(obj).forEach(key => {
    // 跳过一些元数据字段
    if (['id', '_id', 'createdAt', 'updatedAt', 'userId'].includes(key)) {
      return
    }
    
    const value = obj[key]
    
    // 处理不同类型的值
    if (typeof value === 'string' && value.trim()) {
      markdown += `## ${formatKey(key)}\n\n${value}\n\n`
    } else if (Array.isArray(value) && value.length > 0) {
      markdown += `## ${formatKey(key)}\n\n`
      value.forEach((item, index) => {
        if (typeof item === 'string') {
          markdown += `${index + 1}. ${item}\n`
        } else if (typeof item === 'object' && item.content) {
          markdown += `${index + 1}. ${item.content}\n`
        } else if (typeof item === 'object') {
          markdown += `${index + 1}. ${JSON.stringify(item)}\n`
        }
      })
      markdown += '\n'
    } else if (typeof value === 'object' && value !== null) {
      // 递归处理嵌套对象
      if (value.content || value.children) {
        markdown += `## ${formatKey(key)}\n\n`
        markdown += convertNodeToMarkdown(value, 0)
      }
    }
  })
  
  return markdown
}

/**
 * 格式化键名为可读标题
 */
function formatKey(key: string): string {
  // 将驼峰命名转换为空格分隔
  const formatted = key
    .replace(/([A-Z])/g, ' $1')
    .replace(/^./, str => str.toUpperCase())
    .trim()
  
  // 中文键名直接返回
  if (/[\u4e00-\u9fa5]/.test(key)) {
    return key
  }
  
  return formatted
}

/**
 * 递归转换节点为 Markdown（使用标题层级）
 * @param node 思维导图节点
 * @param level 层级（0 为根节点）
 * @returns Markdown 字符串
 */
function convertNodeToMarkdown(node: MindmapNode, level: number): string {
  if (!node) {
    return ''
  }

  // 提取节点的主要文本内容（优先级顺序）
  const mainText = node.topic || node.content || node.text || node.label || node.title || ''
  
  if (!mainText) {
    return ''
  }

  let markdown = ''

  // 使用对应层级的标题（Markdown 最多支持 6 级标题）
  if (level === 0) {
    markdown += `# ${mainText}\n\n`
  } else if (level === 1) {
    markdown += `## ${mainText}\n\n`
  } else if (level === 2) {
    markdown += `### ${mainText}\n\n`
  } else if (level === 3) {
    markdown += `#### ${mainText}\n\n`
  } else if (level === 4) {
    markdown += `##### ${mainText}\n\n`
  } else if (level === 5) {
    markdown += `###### ${mainText}\n\n`
  } else {
    // 超过 6 级的使用列表
    const indent = '  '.repeat(level - 6)
    markdown += `${indent}- ${mainText}\n`
  }

  // 递归处理子节点
  if (node.children && node.children.length > 0) {
    node.children.forEach(child => {
      markdown += convertNodeToMarkdown(child, level + 1)
    })
  }

  return markdown
}

/**
 * 示例数据格式：
 * {
 *   content: "小说大纲",
 *   children: [
 *     {
 *       content: "第一章",
 *       children: [
 *         { content: "开场" },
 *         { content: "冲突" }
 *       ]
 *     }
 *   ]
 * }
 * 
 * 转换结果：
 * # 小说大纲
 * 
 * ## 第一章
 * 
 * ### 开场
 * 
 * ### 冲突
 */
